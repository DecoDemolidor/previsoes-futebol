"""Backtesting: para cada semana de épocas passadas, treina só com os jogos anteriores e
prevê os jogos dessa semana. Compara com as odds de fecho (sem margem).

Uso:  uv run python -m pipeline.backtest [--ligas P1,E0] [--epocas 2324,2425,2526] [--xi 0.0019]
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime

import numpy as np
import pandas as pd

from . import config, mercados
from .cache import Cache
from .fontes import fdcouk
from .modelo import ajustar, equipas_novas

EPS = 1e-12

# Mercados avaliados: (nome, escopo, função que devolve vetor de probabilidades, função do resultado)
def _probs(mat):
    out = {}
    for e in mercados.ESCOPOS:
        M = mat[e]
        out[f"1x2_{e}"] = np.array(mercados.p_1x2(M))
        lin = [2.5] if e == "jogo" else [0.5, 1.5]
        for L in lin:
            po = mercados.p_total(M, L)
            out[f"ou{L}_{e}"] = np.array([po, 1 - po])
        pb = mercados.p_btts(M)
        out[f"btts_{e}"] = np.array([pb, 1 - pb])
    po = mercados.p_total(mat["jogo"], 1.5)
    out["ou1.5_jogo"] = np.array([po, 1 - po])
    po = mercados.p_total(mat["jogo"], 3.5)
    out["ou3.5_jogo"] = np.array([po, 1 - po])
    return out


def _resultado(hg, ag, hh, ah):
    sh, sa = hg - hh, ag - ah
    golos = {"1p": (hh, ah), "2p": (sh, sa), "jogo": (hg, ag)}
    out = {}
    for e, (x, y) in golos.items():
        out[f"1x2_{e}"] = 0 if x > y else (1 if x == y else 2)
        lin = [2.5] if e == "jogo" else [0.5, 1.5]
        for L in lin:
            out[f"ou{L}_{e}"] = 0 if x + y > L else 1
        out[f"btts_{e}"] = 0 if (x > 0 and y > 0) else 1
    out["ou1.5_jogo"] = 0 if hg + ag > 1.5 else 1
    out["ou3.5_jogo"] = 0 if hg + ag > 3.5 else 1
    return out


def _odds_validas(odds) -> bool:
    o = np.asarray(odds, float)
    return bool(np.all(np.isfinite(o)) and np.all(o > 1.0))


def _sem_margem(odds):
    """Probabilidades implícitas sem margem (normalização proporcional)."""
    inv = 1.0 / np.asarray(odds, float)
    return inv / inv.sum()


def metricas(P: np.ndarray, y: np.ndarray) -> dict:
    """Log loss, Brier e calibração (para mercados de 2 ou 3 resultados)."""
    n, k = P.shape
    Y = np.zeros_like(P)
    Y[np.arange(n), y] = 1
    ll = float(-np.mean(np.log(np.clip(P[np.arange(n), y], EPS, 1))))
    brier = float(np.mean(np.sum((P - Y) ** 2, axis=1)))
    # calibração: todas as opções, em 10 intervalos
    p, o = P.ravel(), Y.ravel()
    bins = np.clip((p * 10).astype(int), 0, 9)
    cal = []
    ece = 0.0
    for b in range(10):
        s = bins == b
        if s.sum() == 0:
            continue
        mp, mo = float(p[s].mean()), float(o[s].mean())
        cal.append({"intervalo": f"{b * 10}-{b * 10 + 10}%", "n": int(s.sum()),
                    "previsto": round(mp, 4), "observado": round(mo, 4)})
        ece += s.sum() / len(p) * abs(mp - mo)
    return {"n": int(n), "log_loss": round(ll, 5), "brier": round(brier, 5),
            "erro_calibracao": round(float(ece), 5), "calibracao": cal}


def correr(ligas, epocas_teste, params=None, verbose=True):
    cache = Cache()
    linhas = []
    for liga in ligas:
        t_liga = time.time()
        todas = sorted(set(sum([config.epocas_ate(e, config.EPOCAS_TREINO) for e in epocas_teste], [])))
        hist, _ = fdcouk.historico(cache, liga, todas, "----")
        if hist.empty:
            continue
        for ep in epocas_teste:
            teste = hist[(hist["epoca"] == ep)].dropna(subset=["int_casa", "int_fora"])
            if teste.empty:
                continue
            novas = equipas_novas(hist, ep)
            semanas = teste["data"].dt.tz_localize(None).dt.to_period("W-MON")
            for sem, bloco in teste.groupby(semanas):
                inicio = bloco["data"].min().normalize()
                treino = hist[hist["epoca"].isin(config.epocas_ate(ep, config.EPOCAS_TREINO))]
                try:
                    mod = ajustar(treino, liga, inicio, params=params, novas=novas)
                except ValueError:
                    continue
                for _, r in bloco.iterrows():
                    t = mod.taxas(r["casa"], r["fora"])
                    mat = mercados.matrizes(t)
                    pr = _probs(mat)
                    res = _resultado(r["golos_casa"], r["golos_fora"], r["int_casa"], r["int_fora"])
                    linha = {"liga": liga, "epoca": ep, "probs": pr, "res": res,
                             "esp": {e: mercados.esperados(mat[e]) for e in mercados.ESCOPOS},
                             "golos": {"1p": (r["int_casa"], r["int_fora"]),
                                       "2p": (r["golos_casa"] - r["int_casa"], r["golos_fora"] - r["int_fora"]),
                                       "jogo": (r["golos_casa"], r["golos_fora"])}}
                    if _odds_validas([r["fecho_1"], r["fecho_x"], r["fecho_2"]]):
                        linha["mercado_1x2_jogo"] = _sem_margem([r["fecho_1"], r["fecho_x"], r["fecho_2"]])
                    if _odds_validas([r["fecho_over25"], r["fecho_under25"]]):
                        linha["mercado_ou2.5_jogo"] = _sem_margem([r["fecho_over25"], r["fecho_under25"]])
                    linhas.append(linha)
        if verbose:
            print(f"  {liga}: {sum(1 for l in linhas if l['liga'] == liga)} jogos em {time.time() - t_liga:.0f}s",
                  flush=True)
    cache.fechar()
    return linhas


def resumir(linhas, por_liga=True) -> dict:
    nomes = list(linhas[0]["probs"].keys()) if linhas else []
    out = {"mercados": {}, "ligas": {}, "golos_esperados": {}}

    def bloco(ls):
        r = {}
        for m in nomes:
            P = np.array([l["probs"][m] for l in ls])
            y = np.array([l["res"][m] for l in ls])
            r[m] = metricas(P, y)
            chave_mercado = f"mercado_{m}"
            com = [l for l in ls if chave_mercado in l]
            if com:
                Pm = np.array([l[chave_mercado] for l in com])
                Pmod = np.array([l["probs"][m] for l in com])
                ym = np.array([l["res"][m] for l in com])
                r[m]["odds_fecho"] = metricas(Pm, ym)
                r[m]["modelo_mesmos_jogos"] = metricas(Pmod, ym)
        return r

    out["mercados"] = bloco(linhas)
    if por_liga:
        for liga in sorted({l["liga"] for l in linhas}):
            ls = [l for l in linhas if l["liga"] == liga]
            b = bloco(ls)
            out["ligas"][liga] = {m: {k: v for k, v in b[m].items() if k != "calibracao"} for m in
                                  ("1x2_jogo", "ou2.5_jogo", "btts_jogo", "1x2_1p", "ou0.5_1p", "1x2_2p")}
    for e in mercados.ESCOPOS:
        esp = np.array([sum(l["esp"][e]) for l in linhas])
        real = np.array([sum(l["golos"][e]) for l in linhas])
        out["golos_esperados"][e] = {"esperado_medio": round(float(esp.mean()), 3),
                                     "real_medio": round(float(real.mean()), 3),
                                     "erro_medio_absoluto": round(float(np.mean(np.abs(esp - real))), 3)}
    return out


NOMES = {"1x2_jogo": "1X2 — jogo", "1x2_1p": "1X2 — 1.ª parte", "1x2_2p": "1X2 — 2.ª parte",
         "ou2.5_jogo": "Mais/menos 2,5 — jogo", "ou1.5_jogo": "Mais/menos 1,5 — jogo",
         "ou3.5_jogo": "Mais/menos 3,5 — jogo", "ou0.5_1p": "Mais/menos 0,5 — 1.ª parte",
         "ou1.5_1p": "Mais/menos 1,5 — 1.ª parte", "ou0.5_2p": "Mais/menos 0,5 — 2.ª parte",
         "ou1.5_2p": "Mais/menos 1,5 — 2.ª parte", "btts_jogo": "Ambas marcam — jogo",
         "btts_1p": "Ambas marcam — 1.ª parte", "btts_2p": "Ambas marcam — 2.ª parte"}


def relatorio_md(res: dict, ligas, epocas, params) -> str:
    L = [f"# Relatório de backtesting", "",
         f"Gerado em {datetime.now():%Y-%m-%d %H:%M}. Ligas: {', '.join(ligas)}. "
         f"Épocas de teste: {', '.join(epocas)}. Modelo: {config.VERSAO_MODELO}, parâmetros: {params}.", "",
         "Método: para cada semana, o modelo é treinado só com jogos anteriores e prevê os jogos dessa semana.",
         "Log loss e Brier: quanto mais baixo, melhor. Erro de calibração: diferença média entre a "
         "probabilidade prevista e a frequência observada (0 = perfeito).", "",
         "## Todas as ligas", "",
         "| Mercado | Jogos | Log loss | Brier | Erro calib. | Log loss odds fecho | Brier odds fecho |",
         "|---|---|---|---|---|---|---|"]
    for m, v in res["mercados"].items():
        of = v.get("odds_fecho")
        mm = v.get("modelo_mesmos_jogos")
        extra = (f"{of['log_loss']:.4f} (modelo: {mm['log_loss']:.4f}) | {of['brier']:.4f} (modelo: {mm['brier']:.4f})"
                 if of else "— | —")
        L.append(f"| {NOMES.get(m, m)} | {v['n']} | {v['log_loss']:.4f} | {v['brier']:.4f} | "
                 f"{v['erro_calibracao']:.4f} | {extra} |")
    L += ["", "As odds de fecho só existem para o 1X2 e para mais/menos 2,5 do jogo completo "
              "(Pinnacle quando disponível; senão Betfair ou média do mercado), com a margem removida.", "",
          "## Golos esperados vs reais (média por jogo)", "", "| Parte | Esperado | Real | Erro médio absoluto |",
          "|---|---|---|---|"]
    for e, v in res["golos_esperados"].items():
        L.append(f"| {mercados.NOME_ESCOPO[e]} | {v['esperado_medio']} | {v['real_medio']} | {v['erro_medio_absoluto']} |")
    L += ["", "## Por liga (1X2 do jogo)", "", "| Liga | Jogos | Log loss modelo | Log loss odds fecho | Brier modelo | Brier odds fecho |",
          "|---|---|---|---|---|---|"]
    for liga, v in res["ligas"].items():
        x = v["1x2_jogo"]
        of = x.get("odds_fecho")
        mm = x.get("modelo_mesmos_jogos", x)
        L.append(f"| {config.LIGAS[liga]['nome']} | {x['n']} | {mm['log_loss']:.4f} | "
                 f"{of['log_loss']:.4f} | {mm['brier']:.4f} | {of['brier']:.4f} |" if of else
                 f"| {config.LIGAS[liga]['nome']} | {x['n']} | {x['log_loss']:.4f} | — | {x['brier']:.4f} | — |")
    L += ["", "## Calibração do 1X2 (jogo completo)", "", "| Intervalo | Nº | Previsto | Observado |", "|---|---|---|---|"]
    for c in res["mercados"]["1x2_jogo"]["calibracao"]:
        L.append(f"| {c['intervalo']} | {c['n']} | {c['previsto']:.3f} | {c['observado']:.3f} |")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ligas", default=",".join(config.LIGAS))
    ap.add_argument("--epocas", default="2324,2425,2526")
    ap.add_argument("--xi", type=float, default=None)
    ap.add_argument("--reg_parte", type=float, default=None)
    ap.add_argument("--reg_forca", type=float, default=None)
    ap.add_argument("--sem_relatorio", action="store_true")
    a = ap.parse_args()
    params = {k: v for k, v in (("xi", a.xi), ("reg_parte", a.reg_parte), ("reg_forca", a.reg_forca)) if v is not None}
    ligas, epocas = a.ligas.split(","), a.epocas.split(",")
    t = time.time()
    linhas = correr(ligas, epocas, params)
    res = resumir(linhas)
    m = res["mercados"]
    print(f"Jogos: {m['1x2_jogo']['n']} em {time.time() - t:.0f}s | "
          + " | ".join(f"{k}: LL {v['log_loss']:.4f}" for k, v in m.items() if k in ("1x2_jogo", "ou2.5_jogo", "1x2_1p", "1x2_2p")))
    if "odds_fecho" in m["1x2_jogo"]:
        print(f"  1X2 jogo vs odds de fecho: modelo {m['1x2_jogo']['modelo_mesmos_jogos']['log_loss']:.4f} "
              f"| mercado {m['1x2_jogo']['odds_fecho']['log_loss']:.4f}")
    if not a.sem_relatorio:
        config.PASTA_RELATORIOS.mkdir(exist_ok=True)
        params_tot = {**{k: config.MODELO[k] for k in ("xi", "reg_forca", "reg_parte", "peso_remates", "esticar")},
                      **params}
        (config.PASTA_RELATORIOS / "backtest.json").write_text(
            json.dumps({"gerado_em": datetime.now().isoformat(timespec="seconds"), "ligas": ligas,
                        "epocas": epocas, "parametros": params_tot, **res}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        (config.PASTA_RELATORIOS / "backtest.md").write_text(relatorio_md(res, ligas, epocas, params_tot),
                                                              encoding="utf-8")
        print("Relatório: reports/backtest.md")


if __name__ == "__main__":
    main()
