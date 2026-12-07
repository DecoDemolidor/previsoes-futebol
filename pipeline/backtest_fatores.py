"""Backtesting dos fatores de contexto (descanso, jogos europeus, classificação, fator casa por equipa).

Passo 1 (`--bases`, demorado): para cada semana das épocas de teste, treina o modelo de golos só com
jogos anteriores e guarda as taxas previstas de cada jogo (sem fatores) em cache/bases_fatores.pkl.
Passo 2 (rápido): calcula os fatores de cada jogo (pipeline/fatores.py), estima o efeito de cada
um por máxima verosimilhança com penalização, em validação cruzada por época (estima-se nas
outras épocas e mede-se na que ficou de fora), e escreve reports/backtest_fatores.md/.json.
Só os fatores que melhoram a época de fora entram nas previsões (config.FATORES).

Uso:  uv run python -m pipeline.backtest_fatores --bases      (uma vez, ~30 min)
      uv run python -m pipeline.backtest_fatores
"""
from __future__ import annotations

import argparse
import json
import pickle
import time
from datetime import datetime

import numpy as np
import pandas as pd

from . import config, fatores, mercados
from .backtest import EPS
from .cache import Cache
from .fontes import fdcouk
from .modelo import ajustar, equipas_novas

EPOCAS = ["2324", "2425", "2526", "2627"]
FICHEIRO_BASES = config.PASTA_CACHE / "bases_fatores.pkl"


def gerar_bases(ligas, epocas) -> pd.DataFrame:
    cache = Cache()
    linhas = []
    for liga in ligas:
        t0 = time.time()
        todas = sorted(set(sum([config.epocas_ate(e, config.EPOCAS_TREINO) for e in epocas], [])))
        hist, _ = fdcouk.historico(cache, liga, todas, "----")
        for ep in epocas:
            teste = hist[hist["epoca"] == ep].dropna(subset=["int_casa", "int_fora", "golos_casa", "golos_fora"])
            if teste.empty:
                continue
            novas = equipas_novas(hist, ep)
            treino = hist[hist["epoca"].isin(config.epocas_ate(ep, config.EPOCAS_TREINO))]
            for _, bloco in teste.groupby(teste["data"].dt.tz_localize(None).dt.to_period("W-MON")):
                try:
                    mod = ajustar(treino, liga, bloco["data"].min().normalize(), novas=novas)
                except ValueError:
                    continue
                for _, r in bloco.iterrows():
                    t = mod.taxas(r["casa"], r["fora"])
                    linhas.append({"liga": liga, "epoca": ep, "data": r["data"], "casa": r["casa"], "fora": r["fora"],
                                   **{k: t[k] for k in ("l1", "m1", "l2", "m2", "rho1", "rho2")},
                                   "int_casa": r["int_casa"], "int_fora": r["int_fora"],
                                   "golos_casa": r["golos_casa"], "golos_fora": r["golos_fora"],
                                   "fecho_1": r.get("fecho_1"), "fecho_x": r.get("fecho_x"), "fecho_2": r.get("fecho_2")})
        print(f"  {liga}: {sum(1 for l in linhas if l['liga'] == liga)} jogos em {time.time() - t0:.0f}s", flush=True)
    cache.fechar()
    df = pd.DataFrame(linhas)
    FICHEIRO_BASES.parent.mkdir(parents=True, exist_ok=True)
    df.to_pickle(FICHEIRO_BASES)
    return df


# ---------------------------------------------------------------- estimação

def _matriz_x(df: pd.DataFrame, nomes: list[str], lado: str) -> np.ndarray:
    return np.column_stack([df[f"{n}_{lado}"].to_numpy(float) for n in nomes]) if nomes else np.zeros((len(df), 0))


def ajustar_efeitos(df: pd.DataFrame, nomes: list[str], reg: float, casa_equipa: bool = False,
                    reg_casa: float = 50.0) -> dict:
    """θ (efeito no próprio ataque) e δ (efeito na própria defesa, i.e. golos sofridos) de cada fator
    e, se pedido, um desvio do fator casa por equipa. Poisson nas golos de cada parte."""
    from scipy.optimize import minimize
    Xc, Xf = _matriz_x(df, nomes, "casa"), _matriz_x(df, nomes, "fora")
    k = len(nomes)
    equipas = sorted(set(df["liga"] + "|" + df["casa"])) if casa_equipa else []
    idx = {e: i for i, e in enumerate(equipas)}
    ic = np.array([idx[x] for x in df["liga"] + "|" + df["casa"]]) if casa_equipa else None
    base = np.log(df[["l1", "m1", "l2", "m2"]].to_numpy(float))
    g = np.column_stack([df["int_casa"], df["int_fora"], df["golos_casa"] - df["int_casa"],
                         df["golos_fora"] - df["int_fora"]]).astype(float)

    def nll(p):
        th, de = p[:k], p[k:2 * k]
        u = p[2 * k:]
        sc = Xc @ th + Xf @ de    # golos da casa: ataque da casa + defesa de fora
        sf = Xf @ th + Xc @ de
        if casa_equipa:
            sc = sc + u[ic]
            sf = sf - u[ic]
        eta = base + np.column_stack([sc, sf, sc, sf])
        lam = np.exp(eta)
        f = float(np.sum(lam - g * eta))
        r = lam - g
        gs_c, gs_f = r[:, 0] + r[:, 2], r[:, 1] + r[:, 3]
        grad = np.concatenate([Xc.T @ gs_c + Xf.T @ gs_f, Xf.T @ gs_c + Xc.T @ gs_f])
        pen = reg * float(np.sum(p[:2 * k] ** 2))
        grad = grad + 2 * reg * p[:2 * k]
        if casa_equipa:
            gu = np.bincount(ic, weights=gs_c - gs_f, minlength=len(equipas))
            pen += reg_casa * float(np.sum(u ** 2))
            grad = np.concatenate([grad, gu + 2 * reg_casa * u])
        return f + pen, grad

    x0 = np.zeros(2 * k + len(equipas))
    res = minimize(nll, x0, jac=True, method="L-BFGS-B")
    p = res.x
    return {"nomes": nomes, "ataque": dict(zip(nomes, p[:k].round(4))), "defesa": dict(zip(nomes, p[k:2 * k].round(4))),
            "casa_equipa": {e: round(float(v), 4) for e, v in zip(equipas, p[2 * k:])} if casa_equipa else {}}


def aplicar(df: pd.DataFrame, ef: dict) -> pd.DataFrame:
    """Taxas ajustadas (mesmas fórmulas que fatores.ajustar_taxas)."""
    out = df.copy()
    sc = np.zeros(len(df))
    sf = np.zeros(len(df))
    for n in ef["nomes"]:
        a, d = ef["ataque"][n], ef["defesa"][n]
        sc += a * df[f"{n}_casa"].to_numpy(float) + d * df[f"{n}_fora"].to_numpy(float)
        sf += a * df[f"{n}_fora"].to_numpy(float) + d * df[f"{n}_casa"].to_numpy(float)
    if ef.get("casa_equipa"):
        u = (df["liga"] + "|" + df["casa"]).map(ef["casa_equipa"]).fillna(0).to_numpy(float)
        sc, sf = sc + u, sf - u
    sc, sf = np.clip(sc, -fatores.MAX_AJUSTE, fatores.MAX_AJUSTE), np.clip(sf, -fatores.MAX_AJUSTE, fatores.MAX_AJUSTE)
    for c in ("l1", "l2"):
        out[c] = df[c] * np.exp(sc)
    for c in ("m1", "m2"):
        out[c] = df[c] * np.exp(sf)
    return out


def avaliar_ll(df: pd.DataFrame) -> dict:
    """Log loss do 1X2 (jogo e partes) e mais/menos 2,5 com as matrizes Dixon-Coles completas."""
    ll = {"1x2_jogo": [], "ou2.5_jogo": [], "1x2_1p": [], "1x2_2p": []}
    for r in df.itertuples():
        mat = mercados.matrizes({"l1": r.l1, "m1": r.m1, "l2": r.l2, "m2": r.m2, "rho1": r.rho1, "rho2": r.rho2})
        for e, (x, y) in (("jogo", (r.golos_casa, r.golos_fora)), ("1p", (r.int_casa, r.int_fora)),
                          ("2p", (r.golos_casa - r.int_casa, r.golos_fora - r.int_fora))):
            p = mercados.p_1x2(mat[e])
            ll[f"1x2_{e}"].append(-np.log(max(p[0 if x > y else (1 if x == y else 2)], EPS)))
        po = mercados.p_total(mat["jogo"], 2.5)
        ll["ou2.5_jogo"].append(-np.log(max(po if r.golos_casa + r.golos_fora > 2.5 else 1 - po, EPS)))
    return {k: float(np.mean(v)) for k, v in ll.items()}


def validacao_cruzada(df: pd.DataFrame, nomes: list[str], reg: float, casa_equipa=False, reg_casa=50.0) -> dict:
    """Para cada época: estima nas outras, mede nesta. Devolve log loss base vs com fatores."""
    tot_b, tot_f, n = {}, {}, 0
    por_epoca = {}
    for ep in sorted(df["epoca"].unique()):
        tr, te = df[df["epoca"] != ep], df[df["epoca"] == ep]
        ef = ajustar_efeitos(tr, nomes, reg, casa_equipa, reg_casa)
        b, f = avaliar_ll(te), avaliar_ll(aplicar(te, ef))
        por_epoca[ep] = {"jogos": len(te), "base": b, "fatores": f}
        for k in b:
            tot_b[k] = tot_b.get(k, 0) + b[k] * len(te)
            tot_f[k] = tot_f.get(k, 0) + f[k] * len(te)
        n += len(te)
    return {"base": {k: round(v / n, 5) for k, v in tot_b.items()},
            "fatores": {k: round(v / n, 5) for k, v in tot_f.items()}, "por_epoca": por_epoca, "jogos": n}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bases", action="store_true")
    ap.add_argument("--ligas", default=",".join(config.LIGAS))
    a = ap.parse_args()
    if a.bases or not FICHEIRO_BASES.exists():
        t = time.time()
        gerar_bases(a.ligas.split(","), EPOCAS)
        print(f"Bases: {time.time() - t:.0f}s")
        if a.bases:
            return
    bases = pd.read_pickle(FICHEIRO_BASES)
    cache = Cache()
    t = time.time()
    df = fatores.juntar_fatores(cache, bases)
    cache.fechar()
    print(f"Fatores calculados em {time.time() - t:.0f}s", flush=True)
    df.to_pickle(config.PASTA_CACHE / "fatores_jogos.pkl")
    relatorio(df)


def relatorio(df: pd.DataFrame) -> dict:
    out = {"gerado_em": datetime.now().isoformat(timespec="seconds"), "jogos": len(df),
           "epocas": sorted(df["epoca"].unique()), "frequencia": {}, "testes": {}, "descricao": fatores.DESCRICAO}
    for n in fatores.NOMES:
        out["frequencia"][n] = round(float((df[f"{n}_casa"] != 0).mean() + (df[f"{n}_fora"] != 0).mean()) / 2, 4)
    candidatos = {n: [n] for n in fatores.NOMES}
    resultados = {}
    for nome, ns in candidatos.items():
        for reg in (20.0, 100.0):
            cv = validacao_cruzada(df, ns, reg)
            resultados[f"{nome}|{reg}"] = cv
            print(f"{nome:<16} reg {reg:>5}: 1X2 {cv['base']['1x2_jogo']:.5f} → {cv['fatores']['1x2_jogo']:.5f} | "
                  f"OU2.5 {cv['base']['ou2.5_jogo']:.5f} → {cv['fatores']['ou2.5_jogo']:.5f}", flush=True)
    for reg_casa in (20.0, 50.0, 200.0):
        cv = validacao_cruzada(df, [], 1.0, casa_equipa=True, reg_casa=reg_casa)
        resultados[f"casa_equipa|{reg_casa}"] = cv
        print(f"casa por equipa reg {reg_casa}: 1X2 {cv['base']['1x2_jogo']:.5f} → {cv['fatores']['1x2_jogo']:.5f} | "
              f"OU2.5 {cv['base']['ou2.5_jogo']:.5f} → {cv['fatores']['ou2.5_jogo']:.5f}", flush=True)
    out["testes"] = resultados
    # escolha: fatores que melhoram o 1X2 e não pioram o mais/menos na época de fora
    escolhidos = []
    for n in fatores.NOMES:
        melhor = min((resultados[f"{n}|{r}"] for r in (20.0, 100.0)), key=lambda c: c["fatores"]["1x2_jogo"])
        if (melhor["fatores"]["1x2_jogo"] < melhor["base"]["1x2_jogo"] - 2e-4
                and melhor["fatores"]["ou2.5_jogo"] <= melhor["base"]["ou2.5_jogo"] + 1e-4):
            escolhidos.append(n)
    final = {"nomes": escolhidos, "reg": 20.0}
    if escolhidos:
        cv = validacao_cruzada(df, escolhidos, 20.0)
        cv100 = validacao_cruzada(df, escolhidos, 100.0)
        if cv100["fatores"]["1x2_jogo"] < cv["fatores"]["1x2_jogo"]:
            cv, final["reg"] = cv100, 100.0
        out["conjunto_final"] = cv
        ef = ajustar_efeitos(df, escolhidos, final["reg"])
        final.update({"ataque": ef["ataque"], "defesa": ef["defesa"]})
        print("Conjunto final:", escolhidos, cv["base"], "→", cv["fatores"])
    out["escolha"] = final
    config.PASTA_RELATORIOS.mkdir(exist_ok=True)
    (config.PASTA_RELATORIOS / "backtest_fatores.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str),
                                                                 encoding="utf-8")
    (config.PASTA_RELATORIOS / "backtest_fatores.md").write_text(_md(out), encoding="utf-8")
    print("Relatório: reports/backtest_fatores.md")
    return out


def _md(o: dict) -> str:
    L = ["# Backtesting dos fatores de contexto", "",
         f"Gerado em {o['gerado_em'][:16]}. {o['jogos']} jogos das 8 ligas, épocas {', '.join(o['epocas'])}.", "",
         "Método: as previsões de base são as do modelo de golos treinado só com jogos anteriores (semana a "
         "semana). O efeito de cada fator é estimado nas outras épocas e medido na época que ficou de fora "
         "(validação cruzada por época). Log loss: quanto mais baixo, melhor.", "",
         "| Fator | Penalização | % de equipas-jogo | 1X2 base | 1X2 com fator | Mais/menos 2,5 base | com fator |",
         "|---|---|---|---|---|---|---|"]
    for k, cv in o["testes"].items():
        n, reg = k.split("|")
        fr = o["frequencia"].get(n)
        L.append(f"| {fatores.DESCRICAO.get(n, n)} | {reg} | {'' if fr is None else f'{fr * 100:.1f}%'} | "
                 f"{cv['base']['1x2_jogo']:.5f} | {cv['fatores']['1x2_jogo']:.5f} | "
                 f"{cv['base']['ou2.5_jogo']:.5f} | {cv['fatores']['ou2.5_jogo']:.5f} |")
    e = o["escolha"]
    L += ["", "## Escolha", ""]
    if e["nomes"]:
        cv = o["conjunto_final"]
        L += [f"Entram nas previsões: {', '.join(fatores.DESCRICAO[n] for n in e['nomes'])} (penalização {e['reg']}).", "",
              f"Validação cruzada: 1X2 {cv['base']['1x2_jogo']:.5f} → {cv['fatores']['1x2_jogo']:.5f}; "
              f"mais/menos 2,5 {cv['base']['ou2.5_jogo']:.5f} → {cv['fatores']['ou2.5_jogo']:.5f}; "
              f"1X2 1.ª parte {cv['base']['1x2_1p']:.5f} → {cv['fatores']['1x2_1p']:.5f}.", "",
              "| Fator | Efeito nos golos marcados | Efeito nos golos sofridos |", "|---|---|---|"]
        for n in e["nomes"]:
            L.append(f"| {fatores.DESCRICAO[n]} | {np.expm1(e['ataque'][n]) * 100:+.1f}% | {np.expm1(e['defesa'][n]) * 100:+.1f}% |")
    else:
        L.append("Nenhum fator melhorou as previsões na época de fora: ficam só como informação na app.")
    L += ["", "O fator casa médio de cada liga já faz parte do modelo de golos (estimado por liga e por parte).",
          "Limitações: o calendário inclui liga e competições europeias, mas não as taças nacionais "
          "(sem dados gratuitos completos); jogos de seleções não contam."]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
