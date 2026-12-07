"""Backtesting do modelo das competições europeias (Liga dos Campeões, Liga Europa, Conferência).

Para cada semana da época de teste, treina só com jogos anteriores (europeus e nacionais) e prevê
os jogos europeus dessa semana. Não há odds de fecho gratuitas para estas provas, por isso a
comparação é com um modelo de referência sem forças por liga (todas as ligas ao mesmo nível).

Uso:  uv run python -m pipeline.backtest_europa [--ano 2025] [--grelha]
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import date, datetime

import numpy as np
import pandas as pd

from . import config, europa, mercados
from .atualizar import carregar_env
from .backtest import _probs, _resultado, resumir
from .cache import Cache
from .modelo import ajustar

PRINCIPAL = {"Fase de liga", "Play-off dos oitavos", "Oitavos de final", "Quartos de final", "Meias-finais", "Final"}


def correr(d: dict, ano: int, params: dict, com_grupos: bool = True, verbose: bool = False) -> list[dict]:
    treino_total = d["treino"]
    teste = treino_total[treino_total["liga"].isin(["CL", "EL", "ECL"]) & (treino_total["ano"] == ano)]
    semanas = teste["data"].dt.tz_localize(None).dt.to_period("W-MON")
    linhas = []
    for _, bloco in teste.groupby(semanas):
        inicio = bloco["data"].min().normalize()
        try:
            mod = ajustar(treino_total, "europa", inicio, params=params,
                          grupos=d["grupos"] if com_grupos else None)
        except ValueError:
            continue
        for _, r in bloco.iterrows():
            t = mod.taxas(r["casa"], r["fora"], bool(r["neutro"]))
            mat = mercados.matrizes(t)
            fs = europa.fase(r["ronda"])
            linhas.append({
                "liga": r["liga"], "fase": "principal" if fs in PRINCIPAL else "qualificação",
                "probs": _probs(mat),
                "res": _resultado(r["golos_casa"], r["golos_fora"], r["int_casa"], r["int_fora"]),
                "esp": {e: mercados.esperados(mat[e]) for e in mercados.ESCOPOS},
                "golos": {"1p": (r["int_casa"], r["int_fora"]),
                          "2p": (r["golos_casa"] - r["int_casa"], r["golos_fora"] - r["int_fora"]),
                          "jogo": (r["golos_casa"], r["golos_fora"])}})
        if verbose:
            print(f"  semana de {inicio.date()}: {len(bloco)} jogos", flush=True)
    return linhas


def _ll(linhas, m="1x2_jogo"):
    P = np.array([l["probs"][m] for l in linhas])
    y = np.array([l["res"][m] for l in linhas])
    return float(-np.mean(np.log(np.clip(P[np.arange(len(y)), y], 1e-12, 1))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ano", type=int, default=2025, help="época de teste (2025 = 2025/26)")
    ap.add_argument("--grelha", action="store_true", help="experimentar vários parâmetros")
    a = ap.parse_args()
    carregar_env()
    cache = Cache()
    t0 = time.time()
    d = europa.dados_europa(cache, a.ano, date(a.ano + 1, 6, 30))
    print(f"Dados: {len(d['treino'])} jogos, {d['ligas']} ligas nacionais ({time.time() - t0:.0f}s). Erros: {d['erros'][:3]}")
    base = dict(config.MODELO_EUROPA)
    if a.grelha:
        grelha = [({}, True), ({}, False), ({"esticar": 1.0}, True), ({"esticar": 1.1}, True),
                  ({"esticar": 1.3}, True), ({"xi": 0.0012}, True), ({"xi": 0.003}, True),
                  ({"reg_forca": 3.0}, True), ({"reg_forca": 10.0}, True)]
        for extra, g in grelha:
            ls = correr(d, a.ano, {**base, **extra}, g)
            pr = [l for l in ls if l["fase"] == "principal"]
            print(f"{extra or 'base'} grupos={g}: n={len(ls)} LL 1X2 {_ll(ls):.4f} | fase principal n={len(pr)} "
                  f"LL 1X2 {_ll(pr):.4f}, O/U2.5 {_ll(pr, 'ou2.5_jogo'):.4f}, 1X2 1.ª parte {_ll(pr, '1x2_1p'):.4f}",
                  flush=True)
        return
    ls = correr(d, a.ano, base, True)
    ref = correr(d, a.ano, base, False)
    pr = [l for l in ls if l["fase"] == "principal"]
    pr_ref = [l for l in ref if l["fase"] == "principal"]
    res = {"gerado_em": datetime.now().isoformat(timespec="seconds"), "epoca_teste": europa.cod_epoca(a.ano),
           "parametros": base, "todos": resumir(ls, por_liga=False), "fase_principal": resumir(pr, por_liga=False),
           "referencia_sem_ligas": {"todos_ll_1x2": _ll(ref), "principal_ll_1x2": _ll(pr_ref),
                                    "principal_ll_ou25": _ll(pr_ref, "ou2.5_jogo")}}
    for k in ("todos", "fase_principal"):
        res[k].pop("ligas", None)
    out = config.PASTA_RELATORIOS / "backtest_europa.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    L = ["# Backtesting — competições europeias", "",
         f"Gerado em {datetime.now():%Y-%m-%d %H:%M}. Época de teste: {a.ano}/{(a.ano + 1) % 100:02d} "
         f"(Liga dos Campeões, Liga Europa, Conferência). Treino: {config.EPOCAS_EUROPA} épocas de jogos europeus + "
         f"campeonatos nacionais de {d['ligas']} ligas (API-Football).", "",
         "Método: em cada semana o modelo é treinado só com jogos anteriores e prevê os jogos europeus dessa semana. "
         "Não há odds de fecho gratuitas destas provas; a referência é o mesmo modelo SEM força por liga.", "",
         "| Conjunto | Jogos | Log loss 1X2 | Referência sem ligas | Log loss O/U 2,5 | Referência |", "|---|---|---|---|---|---|"]
    L.append(f"| Todos (incl. pré-eliminatórias) | {len(ls)} | {_ll(ls):.4f} | {_ll(ref):.4f} | "
             f"{_ll(ls, 'ou2.5_jogo'):.4f} | {_ll(ref, 'ou2.5_jogo'):.4f} |")
    L.append(f"| Fase de liga e eliminatórias | {len(pr)} | {_ll(pr):.4f} | {_ll(pr_ref):.4f} | "
             f"{_ll(pr, 'ou2.5_jogo'):.4f} | {_ll(pr_ref, 'ou2.5_jogo'):.4f} |")
    L += ["", "## Fase de liga e eliminatórias — todos os mercados", "", "| Mercado | Jogos | Log loss | Brier | Erro calib. |",
          "|---|---|---|---|---|"]
    from .backtest import NOMES
    for m, v in res["fase_principal"]["mercados"].items():
        L.append(f"| {NOMES.get(m, m)} | {v['n']} | {v['log_loss']:.4f} | {v['brier']:.4f} | {v['erro_calibracao']:.4f} |")
    L += ["", "## Golos esperados vs reais (fase principal, média por jogo)", "", "| Parte | Esperado | Real |", "|---|---|---|"]
    for e, v in res["fase_principal"]["golos_esperados"].items():
        L.append(f"| {mercados.NOME_ESCOPO[e]} | {v['esperado_medio']} | {v['real_medio']} |")
    L += ["", "## Calibração do 1X2 (fase principal)", "", "| Intervalo | Nº | Previsto | Observado |", "|---|---|---|---|"]
    for c in res["fase_principal"]["mercados"]["1x2_jogo"]["calibracao"]:
        L.append(f"| {c['intervalo']} | {c['n']} | {c['previsto']:.3f} | {c['observado']:.3f} |")
    (config.PASTA_RELATORIOS / "backtest_europa.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:12]))


if __name__ == "__main__":
    main()
