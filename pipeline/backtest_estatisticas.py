"""Backtesting de remates, remates à baliza e cartões (P3), como o dos cantos: para cada semana das
épocas de teste treina só com jogos anteriores (football-data.co.uk) e prevê essa semana.
Sem odds gratuitas destes mercados: a referência é um modelo só com a média da liga.

Uso:  uv run python -m pipeline.backtest_estatisticas [--grelha]
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime

import numpy as np
import pandas as pd

from . import config, estatisticas
from .backtest import metricas
from .cache import Cache
from .fontes import fdcouk
from .mercados import p_1x2, p_eq, p_total

EPOCAS_TESTE = ["2425", "2526", "2627"]
LINHA = {"remates": (24.5, 12.5), "remates_baliza": (8.5, 4.5), "cartoes": (4.5, 1.5)}


def correr(hist: dict, stat: str, params=None) -> list[dict]:
    linhas = []
    c1, c2 = estatisticas.ESTATS[stat]["colunas"]
    lt, le = LINHA[stat]
    for liga, h in hist.items():
        h = estatisticas.preparar(h)
        if c1 not in h:
            continue
        hc = h.dropna(subset=[c1, c2])
        teste = hc[hc["epoca"].isin(EPOCAS_TESTE)]
        for _, bloco in teste.groupby(teste["data"].dt.tz_localize(None).dt.to_period("W-MON")):
            try:
                m = estatisticas.ajustar(hc, liga, bloco["data"].min().normalize(), stat, params)
            except ValueError:
                continue
            for _, r in bloco.iterrows():
                M = estatisticas.matriz(m, r["casa"], r["fora"], stat)
                y = (int(r[c1]), int(r[c2]))
                i, j = np.indices(M.shape)
                linhas.append({"liga": liga, "esp": float((M * (i + j)).sum()), "real": sum(y),
                               "mais": (list(p_1x2(M)), 0 if y[0] > y[1] else (1 if y[0] == y[1] else 2)),
                               "total": ([p_total(M, lt), 1 - p_total(M, lt)], 0 if sum(y) > lt else 1),
                               "casa": ([p_eq(M, le, "casa"), 1 - p_eq(M, le, "casa")], 0 if y[0] > le else 1)})
    return linhas


def resumo(linhas) -> dict:
    out = {}
    for k in ("mais", "total", "casa"):
        P = np.array([l[k][0] for l in linhas])
        y = np.array([l[k][1] for l in linhas])
        m = metricas(P, y)
        m.pop("calibracao")
        out[k] = m
    out["esperado_medio"] = round(float(np.mean([l["esp"] for l in linhas])), 3)
    out["real_medio"] = round(float(np.mean([l["real"] for l in linhas])), 3)
    out["jogos"] = len(linhas)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grelha", action="store_true")
    a = ap.parse_args()
    cache = Cache()
    ep = config.epoca_de(config.agora().date())
    todas = sorted(set(sum([config.epocas_ate(e, config.EPOCAS_TREINO) for e in EPOCAS_TESTE], [])))
    hist = {liga: fdcouk.historico(cache, liga, todas, ep)[0] for liga in config.LIGAS}
    cache.fechar()
    res = {"gerado_em": datetime.now().isoformat(timespec="seconds"), "epocas": EPOCAS_TESTE, "linhas": LINHA,
           "parametros": estatisticas.PARAMS, "estatisticas": {}}
    for stat in estatisticas.ESTATS:
        if a.grelha:
            for reg in (5.0, 10.0, 20.0, 50.0):
                r = resumo(correr(hist, stat, {"reg": reg}))
                print(stat, "reg", reg, {k: r[k]["log_loss"] for k in ("mais", "total", "casa")}, flush=True)
            continue
        modelo = resumo(correr(hist, stat))
        ref = resumo(correr(hist, stat, {"reg": 1e6}))   # todas as equipas iguais = média da liga
        res["estatisticas"][stat] = {"modelo": modelo, "referencia_media_liga": ref}
        print(stat, {k: (modelo[k]["log_loss"], ref[k]["log_loss"]) for k in ("mais", "total", "casa")},
              "esperado", modelo["esperado_medio"], "real", modelo["real_medio"], flush=True)
    if a.grelha:
        return
    (config.PASTA_RELATORIOS / "backtest_estatisticas.json").write_text(json.dumps(res, ensure_ascii=False, indent=1),
                                                                      encoding="utf-8")
    L = ["# Backtesting — remates, remates à baliza e cartões", "",
         f"Gerado em {res['gerado_em'][:16]}. Épocas de teste: {', '.join(EPOCAS_TESTE)} (8 ligas, football-data.co.uk).", "",
         "Método: em cada semana o modelo é treinado só com jogos anteriores. Sem odds gratuitas destes mercados; "
         "a referência é um modelo só com a média da liga. Log loss: quanto mais baixo, melhor.", "",
         "| Estatística | Mercado | Jogos | Log loss modelo | Log loss média da liga | Erro calib. |", "|---|---|---|---|---|---|"]
    for stat, v in res["estatisticas"].items():
        lt, le = LINHA[stat]
        nomes = {"mais": "Equipa com mais", "total": f"Total {lt}", "casa": f"Casa {le}"}
        for k, n in nomes.items():
            L.append(f"| {estatisticas.ESTATS[stat]['nome']} | {n} | {v['modelo'][k]['n']} | {v['modelo'][k]['log_loss']:.4f} | "
                     f"{v['referencia_media_liga'][k]['log_loss']:.4f} | {v['modelo'][k]['erro_calibracao']:.4f} |")
    L += ["", "| Estatística | Esperado por jogo | Real por jogo |", "|---|---|---|"]
    for stat, v in res["estatisticas"].items():
        L.append(f"| {estatisticas.ESTATS[stat]['nome']} | {v['modelo']['esperado_medio']} | {v['modelo']['real_medio']} |")
    (config.PASTA_RELATORIOS / "backtest_estatisticas.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("Relatório: reports/backtest_estatisticas.md")


if __name__ == "__main__":
    main()
