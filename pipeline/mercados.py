"""Matrizes de resultados e todos os mercados de golos derivados delas.

As probabilidades vêm sempre das matrizes: 1.ª parte (M1), 2.ª parte (M2) e jogo (M = M1 ⊛ M2,
a soma das duas partes). Por isso cada mercado soma 1 e as partes batem certo com o jogo.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import convolve2d
from scipy.stats import poisson

ESCOPOS = ("1p", "2p", "jogo")
NOME_ESCOPO = {"1p": "1.ª parte", "2p": "2.ª parte", "jogo": "Jogo completo"}


def matriz_parte(l: float, m: float, rho: float, maxg: int = 10) -> np.ndarray:
    k = np.arange(maxg + 1)
    M = np.outer(poisson.pmf(k, l), poisson.pmf(k, m))
    M[0, 0] *= 1 - l * m * rho
    M[0, 1] *= 1 + l * rho
    M[1, 0] *= 1 + m * rho
    M[1, 1] *= 1 - rho
    M = np.clip(M, 0, None)
    return M / M.sum()


def matrizes(t: dict, maxg: int = 10) -> dict[str, np.ndarray]:
    M1 = matriz_parte(t["l1"], t["m1"], t["rho1"], maxg)
    M2 = matriz_parte(t["l2"], t["m2"], t["rho2"], maxg)
    M = convolve2d(M1, M2)
    return {"1p": M1, "2p": M2, "jogo": M / M.sum()}


# ---------- funções auxiliares sobre uma matriz ----------

def _grelha(M):
    i, j = np.indices(M.shape)
    return i, j


def p_1x2(M):
    i, j = _grelha(M)
    return M[i > j].sum(), M[i == j].sum(), M[i < j].sum()


def p_total(M, linha):
    i, j = _grelha(M)
    return M[i + j > linha].sum()


def p_eq(M, linha, equipa):
    i, j = _grelha(M)
    g = i if equipa == "casa" else j
    return M[g > linha].sum()


def p_btts(M):
    return M[1:, 1:].sum()


def esperados(M):
    i, j = _grelha(M)
    return float((M * i).sum()), float((M * j).sum())


def _r(x, n=5):
    return round(float(x), n)


def _mercado(mid, grupo, nome, escopo, opcoes, particao=True, nota=None):
    d = {"id": mid, "grupo": grupo, "nome": nome, "escopo": escopo,
         "opcoes": [[o, _r(p)] for o, p in opcoes], "particao": particao}
    if nota:
        d["nota"] = nota
    return d


# ---------- todos os mercados ----------

LINHAS_TOTAL = {"jogo": [0.5, 1.5, 2.5, 3.5, 4.5, 5.5], "1p": [0.5, 1.5, 2.5], "2p": [0.5, 1.5, 2.5]}
LINHAS_EQUIPA = {"jogo": [0.5, 1.5, 2.5, 3.5], "1p": [0.5, 1.5], "2p": [0.5, 1.5]}
LINHAS_COMBO = {"jogo": [1.5, 2.5, 3.5], "1p": [0.5, 1.5], "2p": [0.5, 1.5]}


def todos(mat: dict[str, np.ndarray], casa: str, fora: str) -> list[dict]:
    out: list[dict] = []
    for e in ESCOPOS:
        M = mat[e]
        p1, px, p2 = p_1x2(M)
        # --- Resultado ---
        out.append(_mercado("1x2", "resultado", "Resultado (1X2)", e, [("1", p1), ("X", px), ("2", p2)]))
        out.append(_mercado("dupla", "resultado", "Dupla hipótese", e,
                            [("1X", p1 + px), ("12", p1 + p2), ("X2", px + p2)], particao=False))
        if p1 + p2 > 0:
            out.append(_mercado("dnb", "resultado", "Empate anula aposta", e,
                                [("1", p1 / (p1 + p2)), ("2", p2 / (p1 + p2))]))
        # --- Golos ---
        for L in LINHAS_TOTAL[e]:
            po = p_total(M, L)
            out.append(_mercado(f"ou{L}", "golos", f"Total de golos {L}", e,
                                [(f"Mais de {L}", po), (f"Menos de {L}", 1 - po)]))
        for eq, nome_eq in (("casa", casa), ("fora", fora)):
            for L in LINHAS_EQUIPA[e]:
                po = p_eq(M, L, eq)
                out.append(_mercado(f"eq_{eq}_{L}", "golos", f"Golos de {nome_eq} {L}", e,
                                    [(f"Mais de {L}", po), (f"Menos de {L}", 1 - po)]))
        pb = p_btts(M)
        out.append(_mercado("btts", "golos", "Ambas marcam", e, [("Sim", pb), ("Não", 1 - pb)]))
        out.append(_mercado("zeros_casa", "golos", f"{casa} sem sofrer golos", e,
                            [("Sim", M[:, 0].sum()), ("Não", 1 - M[:, 0].sum())]))
        out.append(_mercado("zeros_fora", "golos", f"{fora} sem sofrer golos", e,
                            [("Sim", M[0, :].sum()), ("Não", 1 - M[0, :].sum())]))
        # par/ímpar
        i, j = _grelha(M)
        pimpar = M[(i + j) % 2 == 1].sum()
        out.append(_mercado("parimpar", "golos", "Total de golos par/ímpar", e,
                            [("Ímpar", pimpar), ("Par", 1 - pimpar)]))
        # --- Combinações ---
        res = {"1": i > j, "X": i == j, "2": i < j}
        btts = (i > 0) & (j > 0)
        for L in LINHAS_COMBO[e]:
            ov = (i + j) > L
            out.append(_mercado(f"c_1x2_ou{L}", "combinacoes", f"Resultado + total {L}", e,
                                [(f"{r} e mais de {L}", M[res[r] & ov].sum()) for r in "1X2"] +
                                [(f"{r} e menos de {L}", M[res[r] & ~ov].sum()) for r in "1X2"]))
            dup = {"1X": res["1"] | res["X"], "12": res["1"] | res["2"], "X2": res["X"] | res["2"]}
            out.append(_mercado(f"c_dupla_ou{L}", "combinacoes", f"Dupla hipótese + total {L}", e,
                                [(f"{k} e mais de {L}", M[v & ov].sum()) for k, v in dup.items()] +
                                [(f"{k} e menos de {L}", M[v & ~ov].sum()) for k, v in dup.items()],
                                particao=False))
        out.append(_mercado("c_1x2_btts", "combinacoes", "Resultado + ambas marcam", e,
                            [(f"{r} e ambas marcam", M[res[r] & btts].sum()) for r in "1X2"] +
                            [(f"{r} e não ambas marcam", M[res[r] & ~btts].sum()) for r in "1X2"]))
        if e == "jogo":
            for L in (2.5, 3.5):
                ov = (i + j) > L
                out.append(_mercado(f"c_btts_ou{L}", "combinacoes", f"Ambas marcam + total {L}", e,
                                    [(f"Sim e mais de {L}", M[btts & ov].sum()),
                                     (f"Sim e menos de {L}", M[btts & ~ov].sum()),
                                     (f"Não e mais de {L}", M[~btts & ov].sum()),
                                     (f"Não e menos de {L}", M[~btts & ~ov].sum())]))

    out.extend(_mercados_entre_partes(mat, casa, fora))
    return out


def _mercados_entre_partes(mat, casa, fora) -> list[dict]:
    """Mercados que cruzam as duas partes (as partes são independentes no modelo)."""
    M1, M2 = mat["1p"], mat["2p"]
    out = []
    # Intervalo/final (HT/FT)
    n = M1.shape[0]
    dif2 = {}
    i2, j2 = _grelha(M2)
    for dd in range(-(n - 1), n):
        dif2[dd] = M2[(i2 - j2) == dd].sum()
    difs = np.array(sorted(dif2))
    probs = np.array([dif2[k] for k in difs])
    htft = {}
    for a in range(n):
        for b in range(n):
            p = M1[a, b]
            ht = "1" if a > b else ("X" if a == b else "2")
            d1 = a - b
            pf1 = probs[difs + d1 > 0].sum()
            pfx = probs[difs + d1 == 0].sum()
            pf2 = probs[difs + d1 < 0].sum()
            for ft, pf in (("1", pf1), ("X", pfx), ("2", pf2)):
                htft[f"{ht}/{ft}"] = htft.get(f"{ht}/{ft}", 0) + p * pf
    ordem = [f"{a}/{b}" for a in "1X2" for b in "1X2"]
    out.append(_mercado("htft", "resultado", "Intervalo/final", "jogo", [(k, htft[k]) for k in ordem]))

    # Parte com mais golos
    t1 = np.array([M1[_grelha(M1)[0] + _grelha(M1)[1] == k].sum() for k in range(2 * n - 1)])
    t2 = np.array([M2[_grelha(M2)[0] + _grelha(M2)[1] == k].sum() for k in range(2 * n - 1)])
    J = np.outer(t1, t2)
    a, b = np.indices(J.shape)
    out.append(_mercado("parte_mais", "golos", "Parte com mais golos", "jogo",
                        [("1.ª parte", J[a > b].sum()), ("Igual", J[a == b].sum()), ("2.ª parte", J[a < b].sum())]))

    # Marcar nas duas partes / golo nas duas partes
    for eq, nome, eixo in (("casa", casa, 1), ("fora", fora, 0)):
        z1 = M1.sum(axis=eixo)[0]
        z2 = M2.sum(axis=eixo)[0]
        p = (1 - z1) * (1 - z2)
        out.append(_mercado(f"duas_partes_{eq}", "golos", f"{nome} marca nas duas partes", "jogo",
                            [("Sim", p), ("Não", 1 - p)]))
    p_ambas = (1 - M1[0, 0]) * (1 - M2[0, 0])
    out.append(_mercado("golo_duas_partes", "golos", "Golo nas duas partes", "jogo",
                        [("Sim", p_ambas), ("Não", 1 - p_ambas)]))
    return out


def resultado_exato(M: np.ndarray, maxg: int = 5) -> dict:
    """Matriz até maxg-maxg + probabilidade de 'outro resultado'."""
    sub = M[: maxg + 1, : maxg + 1]
    return {"max": maxg, "matriz": [[_r(x) for x in linha] for linha in sub],
            "outros": _r(1 - sub.sum())}
