"""Modelo de cantos (fase 6).

Jogo completo — dados reais do football-data.co.uk (cantos de cada equipa, 5 épocas):
    log μ_casa = α + γ + A_casa − D_fora        log μ_fora = α + A_fora − D_casa
  A = força em cantos a favor, D = capacidade de evitar cantos contra; penalização L2 e
  decaimento temporal como no modelo de golos. Os cantos variam mais do que um Poisson, por isso
  cada equipa segue uma binomial negativa (Poisson com média gama) com forma k da liga.

Por parte — cantos reais por parte da API-Football (/fixtures/statistics?half=true, 1 pedido por
  jogo, recolhidos aos poucos): estima-se a fração dos cantos de cada equipa (casa / fora) que
  acontece na 1.ª parte. A média de cada parte = fração × média do jogo (binomial negativa com a
  mesma forma k, que é exatamente o que dá dividir um Poisson-gama). Não há forças por parte
  para cada equipa, por isso os mercados por parte são ESTIMATIVAS assinaladas na app.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import minimize, minimize_scalar
from scipy.special import gammaln

from . import config
from .mercados import ESCOPOS, _mercado, p_1x2, p_eq, p_total

PARAMS = {"xi": 0.0019, "reg": 20.0, "max_cantos": 30}   # afinados no backtesting (backtest_cantos --grelha)
MIN_JOGOS_PARTES = 30   # jogos com cantos por parte para estimar a fração da liga
LIMITE_PEDIDOS = 40     # novos pedidos de cantos por parte em cada atualização (0 com PF_POUPAR=1)

LINHAS_TOTAL = {"jogo": [7.5, 8.5, 9.5, 10.5, 11.5, 12.5], "1p": [3.5, 4.5, 5.5], "2p": [3.5, 4.5, 5.5, 6.5]}
LINHAS_EQUIPA = {"jogo": [2.5, 3.5, 4.5, 5.5, 6.5], "1p": [1.5, 2.5, 3.5], "2p": [1.5, 2.5, 3.5]}
HANDICAPS = {"jogo": [-2.5, -1.5, 1.5, 2.5], "1p": [-1.5, 1.5], "2p": [-1.5, 1.5]}
NOTA_PARTE = "estimativa*"


@dataclass
class ModeloCantos:
    liga: str
    equipas: list[str]
    A: np.ndarray
    D: np.ndarray
    alfa: float
    gama: float
    k: float                       # forma da binomial negativa (maior = menos variação)
    data_treino: str = ""
    n_jogos: int = 0
    fracao_1p: tuple[float, float] | None = None   # (casa, fora): fração dos cantos na 1.ª parte
    n_jogos_partes: int = 0
    partes_proprias: bool = False                   # fração medida na própria competição (não em todas)
    peso_equipa: dict[str, float] = field(default_factory=dict)

    def medias(self, casa: str, fora: str, neutro: bool = False) -> tuple[float, float]:
        def f(e):
            i = self.equipas.index(e) if e in self.equipas else None
            return (0.0, 0.0) if i is None else (self.A[i], self.D[i])
        Ac, Dc = f(casa)
        Af, Df = f(fora)
        g = 0.0 if neutro else self.gama
        return float(np.exp(self.alfa + g + Ac - Df)), float(np.exp(self.alfa + Af - Dc))

    def poucos_dados(self, eq: str, minimo: float = 5.0) -> bool:
        """Menos de `minimo` jogos recentes (ponderados) com cantos: sem previsão de cantos."""
        return self.peso_equipa.get(eq, 0.0) < minimo


def ajustar_cantos(jogos: pd.DataFrame, liga: str, ate: pd.Timestamp, params: dict | None = None,
                   grupos: dict[str, str] | None = None) -> ModeloCantos:
    """Com `grupos` (equipa → liga nacional), cada liga tem força de cantos própria e cada equipa é
    um desvio em relação à sua liga (como no modelo europeu de golos)."""
    p = {**PARAMS, **(params or {})}
    j = jogos[jogos["data"] < ate].dropna(subset=["cantos_casa", "cantos_fora"])
    if len(j) < 30:
        raise ValueError(f"{liga}: poucos jogos com cantos ({len(j)})")
    equipas = sorted(set(j["casa"]) | set(j["fora"]))
    n = len(equipas)
    pos = {e: i for i, e in enumerate(equipas)}
    hi, ai = j["casa"].map(pos).to_numpy(), j["fora"].map(pos).to_numpy()
    w = np.exp(-p["xi"] * (ate - j["data"]).dt.total_seconds().to_numpy() / 86400.0)
    yh, ya = j["cantos_casa"].to_numpy(float), j["cantos_fora"].to_numpy(float)
    hw = 1.0 - (j["neutro"].fillna(False).astype(float).to_numpy() if "neutro" in j else np.zeros(len(j)))
    r, rg = p["reg"], p.get("reg_grupo", 0.5)
    if grupos:
        gpos = {g: i for i, g in enumerate(sorted({grupos.get(e, "?") for e in equipas}))}
        gi = np.array([gpos[grupos.get(e, "?")] for e in equipas])
        ng = len(gpos)
    else:
        gpos, gi, ng = {}, np.zeros(n, dtype=int), 0
    ghi, gai, b = gi[hi], gi[ai], 2 * n + 2

    def f(x):
        A, D, al, ga = x[:n], x[n:2 * n], x[2 * n], x[2 * n + 1]
        GA, GD = x[b:b + ng], x[b + ng:]
        lh = al + ga * hw + A[hi] - D[ai] + (GA[ghi] - GD[gai] if ng else 0.0)
        la = al + A[ai] - D[hi] + (GA[gai] - GD[ghi] if ng else 0.0)
        eh, ea = np.exp(lh), np.exp(la)
        nll = np.sum(w * (eh - yh * lh)) + np.sum(w * (ea - ya * la)) + r * (A @ A + D @ D)
        rh, ra = w * (eh - yh), w * (ea - ya)
        g = np.zeros_like(x)
        g[:n] = np.bincount(hi, rh, n) + np.bincount(ai, ra, n) + 2 * r * A
        g[n:2 * n] = -np.bincount(ai, rh, n) - np.bincount(hi, ra, n) + 2 * r * D
        g[2 * n] = rh.sum() + ra.sum()
        g[2 * n + 1] = np.sum(rh * hw)
        if ng:
            nll += rg * (GA @ GA + GD @ GD)
            g[b:b + ng] = np.bincount(ghi, rh, ng) + np.bincount(gai, ra, ng) + 2 * rg * GA
            g[b + ng:] = -np.bincount(gai, rh, ng) - np.bincount(ghi, ra, ng) + 2 * rg * GD
        return nll, g

    x0 = np.zeros(b + 2 * ng)
    x0[2 * n] = np.log(max(np.average((yh + ya) / 2, weights=w), 0.5))
    res = minimize(f, x0, jac=True, method="L-BFGS-B", options={"maxiter": 3000})
    A, D, al, ga = res.x[:n], res.x[n:2 * n], res.x[2 * n], res.x[2 * n + 1]
    if ng:
        A, D = A + res.x[b:b + ng][gi], D + res.x[b + ng:][gi]
    mh = np.exp(al + ga * hw + A[hi] - D[ai])
    ma = np.exp(al + A[ai] - D[hi])
    y, mu, ww = np.concatenate([yh, ya]), np.concatenate([mh, ma]), np.concatenate([w, w])

    def nll_k(lk):
        k = np.exp(lk)
        return -np.sum(ww * (gammaln(y + k) - gammaln(k) - gammaln(y + 1)
                             + k * np.log(k / (k + mu)) + y * np.log(mu / (k + mu))))

    k = float(np.exp(minimize_scalar(nll_k, bounds=(np.log(1.0), np.log(1000.0)), method="bounded").x))
    peso = {e: float(w[hi == i].sum() + w[ai == i].sum()) for e, i in pos.items()}
    return ModeloCantos(liga, equipas, A, D, float(al), float(ga), k, str(pd.Timestamp(ate).date()), len(j),
                        peso_equipa=peso)


def binneg(mu: float, k: float, maxc: int) -> np.ndarray:
    """P(X = 0..maxc) de uma binomial negativa com média mu e forma k (o resto vai para maxc)."""
    x = np.arange(maxc + 1)
    lp = gammaln(x + k) - gammaln(k) - gammaln(x + 1) + k * np.log(k / (k + mu)) + x * np.log(mu / (k + mu))
    pmf = np.exp(lp)
    pmf[-1] += max(0.0, 1.0 - pmf.sum())
    return pmf


def matrizes(m: ModeloCantos, casa: str, fora: str, neutro: bool = False) -> dict[str, np.ndarray]:
    """Matrizes (cantos casa × cantos fora) do jogo e, se houver fração por parte, de cada parte."""
    mc, mf = m.medias(casa, fora, neutro)
    mx = PARAMS["max_cantos"]
    out = {"jogo": np.outer(binneg(mc, m.k, mx), binneg(mf, m.k, mx))}
    if m.fracao_1p:
        fc, ff = m.fracao_1p
        out["1p"] = np.outer(binneg(mc * fc, m.k, mx), binneg(mf * ff, m.k, mx))
        out["2p"] = np.outer(binneg(mc * (1 - fc), m.k, mx), binneg(mf * (1 - ff), m.k, mx))
    return out


def _handicap(M, h):
    """P(cantos casa + h > cantos fora) com h = ±x.5."""
    i, j = np.indices(M.shape)
    return float(M[(i + h) > j].sum())


def mercados(mat: dict[str, np.ndarray], casa: str, fora: str) -> list[dict]:
    out = []
    for e in ESCOPOS:
        if e not in mat:
            continue
        M, nota = mat[e], (NOTA_PARTE if e != "jogo" else None)
        p1, px, p2 = p_1x2(M)
        out.append(_mercado("c_mais", "cantos", "Equipa com mais cantos", e,
                            [(casa, p1), ("Igual", px), (fora, p2)], nota=nota))
        for L in LINHAS_TOTAL[e]:
            ov = p_total(M, L)
            out.append(_mercado(f"c_ou{L}", "cantos", f"Total de cantos {L}", e,
                                [(f"Mais de {L}", ov), (f"Menos de {L}", 1 - ov)], nota=nota))
        for lado, eq in (("casa", casa), ("fora", fora)):
            for L in LINHAS_EQUIPA[e]:
                ov = p_eq(M, L, lado)
                out.append(_mercado(f"c_eq_{lado}_{L}", "cantos", f"Cantos de {eq} {L}", e,
                                    [(f"Mais de {L}", ov), (f"Menos de {L}", 1 - ov)], nota=nota))
        for h in HANDICAPS[e]:
            ph = _handicap(M, h)
            s = f"{h:+.1f}"   # linhas com ponto, como nos mercados de golos
            out.append(_mercado(f"c_hc{h}", "cantos", f"Handicap de cantos {casa} {s}", e,
                                [(f"{casa} {s}", ph), (f"{fora} {-h:+.1f}", 1 - ph)], nota=nota))
    return out


def esperados(mat: dict[str, np.ndarray]) -> dict[str, list[float]]:
    out = {}
    for e, M in mat.items():
        i, j = np.indices(M.shape)
        out[e] = [round(float((M * i).sum()), 2), round(float((M * j).sum()), 2)]
    return out


# ---------- cantos do jogo completo (API-Football), para europeias e Liga Saudita ----------

LIMITE_LOTES = 130   # pedidos por atualização (20 jogos cada) quando não se sabe a quota do dia
MAX_LOTES = 600      # com quota de sobra: ~12 000 jogos por atualização (uns 4 minutos)
CORRECAO_NULOS = 1796670658.0   # 2026-12-07: até aqui, jogos sem estatísticas ficavam guardados como 0-0
# 2026-12-07 20:40 UTC: até aqui, um jogo com cantos (ou remates/cartões) mas sem posse nem remates
# totais ficava "sem estatísticas" (regra por equipa); agora decide-se por jogo (af.estat_jogo).
CORRECAO_COBERTURA = 1796676000.0


def limite_lotes(cache) -> int:
    """Pedidos de cantos que esta atualização pode fazer: nunca deixa a quota do dia abaixo da
    reserva das recolhas graduais (jogadores.RESERVA); 0 a poupar ou sem chave."""
    from .fontes import apifootball as af
    from .jogadores import RESERVA
    if config.POUPAR or not af.chave():
        return 0
    r = af.restantes(cache)
    return LIMITE_LOTES if r is None else max(0, min(MAX_LOTES, r - RESERVA))


COLUNAS_EXTRA = {"remates": ("remates_casa", "remates_fora"), "remates_baliza": ("rb_casa", "rb_fora"),
                 "cartoes": ("cartoes_casa", "cartoes_fora")}   # nomes das colunas de estatisticas.ESTATS


def recolher_estat(cache, jogos: pd.DataFrame, limite: int = LIMITE_LOTES) -> tuple[pd.DataFrame, dict]:
    """Junta aos jogos terminados (colunas id_ext, data, estado e, opcional, prioridade: 0 primeiro)
    os cantos (cantos_casa/cantos_fora) e os remates, remates à baliza e cartões (COLUNAS_EXTRA) do
    jogo completo. O que já foi obtido fica guardado na cache (tabelas estat e extra); faltando,
    pede-o em lotes de 20, no máximo `limite` pedidos, por ordem de prioridade e do mais recente."""
    import time

    from .fontes import apifootball as af
    j = jogos.copy()
    fim = j[j["estado"] == "TERMINADO"].copy()
    if "prioridade" not in fim:
        fim["prioridade"] = 0
    fim = fim.sort_values(["prioridade", "data"], ascending=[True, False]).drop_duplicates("id_ext")
    guard = cache.estat_obter(fim["id_ext"])
    extra = cache.extra_obter(fim["id_ext"])
    agora, recente = time.time(), pd.Timestamp.now(tz=config.FUSO) - pd.Timedelta(days=7)
    falta = []
    for i, d in zip(fim["id_ext"].astype(int), fim["data"]):
        g = guard.get(i)
        # sem cantos num jogo recente: a API pode ainda não os ter; tentar de novo (no máximo de 6 em 6 h);
        # 0-0 guardado antes da correção dos null (podia ser um jogo sem estatísticas): pedir de novo;
        # com cantos mas sem remates/cartões (guardados antes de existir a tabela extra): pedir de novo;
        # sem dados guardados com a regra antiga (por equipa, antes de CORRECAO_COBERTURA): pedir de novo
        x = extra.get(i)
        if (g is None or (g[0] is None and d >= recente and agora - g[2] > 6 * 3600)
                or (g[0] == 0 and g[1] == 0 and g[2] < CORRECAO_NULOS)
                or (g[0] is not None and x is None)
                or (g[0] is None and g[2] < CORRECAO_COBERTURA)
                or (x is not None and x[0] is None and x[1] < CORRECAO_COBERTURA)):
            falta.append(i)
    pedidos, erro = 0, None
    for k in range(0, len(falta), 20):
        if pedidos >= limite:
            break
        lote = falta[k:k + 20]
        try:
            res = af.estat_lote(cache, lote)
        except Exception as e:  # noqa: BLE001  (ex.: limite diário) → para e usa o que já tem
            erro = f"{type(e).__name__}: {e}"
            break
        pedidos += 1
        # uma resposta sem estatísticas não apaga valores obtidos com a regra atual (os guardados com
        # regras antigas, como os 0-0 falsos, são substituídos)
        for i, r in res.items():
            g, x = guard.get(i), extra.get(i)
            if r["cantos"][0] is None and g and g[0] is not None and g[2] >= CORRECAO_COBERTURA:
                r["cantos"] = g[:2]
            if r["extra"] is None and x and x[0] is not None and x[1] >= CORRECAO_COBERTURA:
                r["extra"] = x[0]
        cache.estat_guardar([(i, *r["cantos"]) for i, r in res.items()])
        cache.extra_guardar({i: r["extra"] for i, r in res.items()})
        guard.update({i: (*r["cantos"], agora) for i, r in res.items()})
        extra.update({i: (r["extra"], agora) for i, r in res.items()})
    ids = j["id_ext"].astype(int)
    j["cantos_casa"] = [guard.get(i, (None,))[0] for i in ids]
    j["cantos_fora"] = [guard.get(i, (None, None))[1] for i in ids]
    for stat, (cc, cf) in COLUNAS_EXTRA.items():
        x = [((extra.get(i) or (None,))[0] or {}).get(stat) for i in ids]
        j[cc] = [v[0] if v else None for v in x]
        j[cf] = [v[1] if v else None for v in x]
    for c in ("cantos_casa", "cantos_fora", *sum(COLUNAS_EXTRA.values(), ())):
        j[c] = pd.to_numeric(j[c], errors="coerce")
    conhecidos = int(fim["id_ext"].astype(int).map(lambda i: i in guard).sum())
    info = {"pedidos": pedidos, "jogos_terminados": len(fim), "jogos_consultados": conhecidos,
            "com_cantos": int(j["cantos_casa"].notna().sum()), "com_remates": int(j["remates_casa"].notna().sum()),
            "em_falta": len(falta) - min(len(falta), pedidos * 20), "erro": erro}
    return j, info


# ---------- cantos por parte (API-Football) ----------

URL_STATS = "https://v3.football.api-sports.io/fixtures/statistics?fixture={id}&half=true"


def cantos_partes(cache, fixtures: pd.DataFrame, limite: int | None = None) -> tuple[pd.DataFrame, int]:
    """Cantos por parte dos jogos terminados em `fixtures` (colunas id_ext, liga, data, casa_id).

    Usa a cache (jogos terminados não mudam: guardados 1 ano) e faz no máximo `limite` pedidos
    novos, começando pelos jogos mais recentes. Devolve (tabela, nº de pedidos feitos)."""
    from .fontes import apifootball as af
    if limite is None:
        limite = 0 if config.POUPAR else LIMITE_PEDIDOS
    linhas, novos = [], 0
    for _, r in fixtures.sort_values("data", ascending=False).iterrows():
        url = URL_STATS.format(id=int(r["id_ext"]))
        if not cache.tem(url, 365 * 86400):
            if novos >= limite:
                continue
            novos += 1
        try:
            dados, _ = af.pedir(cache, url, 365 * 86400)
        except Exception:  # noqa: BLE001
            continue
        eqs = dados.get("response") or []
        if len(eqs) != 2:
            continue
        casa = next((t for t in eqs if t["team"]["id"] == r["casa_id"]), None)
        fora = next((t for t in eqs if t["team"]["id"] != r["casa_id"]), None)
        if casa is None or fora is None:
            continue
        c1 = af.estat_jogo(casa.get("statistics_1h"), fora.get("statistics_1h"))["cantos"]
        cj = af.estat_jogo(casa.get("statistics"), fora.get("statistics"))["cantos"]
        if c1 is None or cj is None:
            continue
        v = [*c1, *cj]
        linhas.append({"id_ext": int(r["id_ext"]), "liga": r["liga"], "data": r["data"],
                       "casa_ext": r.get("casa_ext"), "fora_ext": r.get("fora_ext"),
                       "c1_casa": v[0], "c1_fora": v[1], "c_casa": v[2], "c_fora": v[3]})
    return pd.DataFrame(linhas), novos


def _fracao(partes: pd.DataFrame, liga: str, ate=None) -> tuple[tuple[float, float] | None, int, bool]:
    if partes is None or partes.empty:
        return None, 0, False
    p = partes if ate is None else partes[partes["data"] < ate]
    p = p[(p["c_casa"] >= p["c1_casa"]) & (p["c_fora"] >= p["c1_fora"])]
    sel = p[p["liga"] == liga]
    propria = len(sel) >= MIN_JOGOS_PARTES
    if not propria:
        sel = p
    if len(sel) < MIN_JOGOS_PARTES or sel["c_casa"].sum() == 0 or sel["c_fora"].sum() == 0:
        return None, len(sel), False
    return ((float(sel["c1_casa"].sum() / sel["c_casa"].sum()), float(sel["c1_fora"].sum() / sel["c_fora"].sum())),
            len(sel), propria)


def fracao_1p(partes: pd.DataFrame, liga: str, ate=None) -> tuple[tuple[float, float] | None, int]:
    """Fração dos cantos da casa e de fora na 1.ª parte, para a liga (ou todas as ligas, se a
    liga tiver poucos jogos). None se não houver dados reais suficientes."""
    return _fracao(partes, liga, ate)[:2]


def definir_partes(m: ModeloCantos, partes: pd.DataFrame, liga: str) -> None:
    """Põe no modelo a fração da 1.ª parte e se foi medida na própria competição."""
    m.fracao_1p, m.n_jogos_partes, m.partes_proprias = _fracao(partes, liga)


MAX_PEDIDOS_PARTES = 800   # pedidos de cantos por parte por atualização com quota de sobra (uns 4 minutos)


def limite_partes(cache) -> int:
    """Pedidos de cantos por parte que esta atualização pode fazer (como limite_lotes):
    LIMITE_PEDIDOS se não se souber a quota; nunca abaixo da reserva; 0 a poupar ou sem chave."""
    from .fontes import apifootball as af
    from .jogadores import RESERVA
    if config.POUPAR or not af.chave():
        return 0
    r = af.restantes(cache)
    return LIMITE_PEDIDOS if r is None else max(0, min(MAX_PEDIDOS_PARTES, r - RESERVA))
