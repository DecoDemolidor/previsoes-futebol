"""Backtesting de remates, remates à baliza e cartões nas competições só com a API-Football: Liga
Saudita e europeias (Liga dos Campeões, Liga Europa, Conferência).

Igual ao das 8 ligas (backtest_estatisticas) e ao dos cantos destas competições
(backtest_cantos_api): em cada semana das épocas de teste o modelo é treinado só com os jogos
anteriores e prevê os jogos dessa semana. Sem odds gratuitas destes mercados: a referência é um
modelo só com a média (sem forças das equipas). Nas europeias testa-se também o modelo sem força
própria de cada liga nacional. Só se ligam na app as estatísticas em que o modelo é melhor do que
a referência nos três mercados testados (config.ESTAT_API).

Os valores vêm da tabela `extra` da cache (cantos.recolher_estat, 20 jogos por pedido).

Uso:  uv run python -m pipeline.backtest_estatisticas_api [--pedir]
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import date, datetime

import numpy as np
import pandas as pd

from . import cantos, config, estatisticas, europa
from .atualizar import carregar_env
from .backtest import metricas
from .backtest_cantos_api import ANOS_EUROPA, ANOS_SAU, _comuns
from .backtest_estatisticas import LINHA
from .cache import Cache
from .mercados import p_1x2, p_eq, p_total

REFERENCIA = {"reg": 1e6}     # todas as equipas iguais = só a média
MERCADOS_T = ("mais", "total", "casa")


def _com_estat(cache: Cache, df: pd.DataFrame, pedir: bool) -> pd.DataFrame:
    j, info = cantos.recolher_estat(cache, df, limite=5000 if pedir else 0)
    print(f"    estatísticas: {info}", flush=True)
    return j


def correr(df: pd.DataFrame, teste: pd.DataFrame, variantes: dict[str, dict], nome: str, stat: str) -> dict[str, list]:
    c1, c2 = estatisticas.ESTATS[stat]["colunas"]
    lt, le = LINHA[stat]
    hc = df.dropna(subset=[c1, c2])
    teste = teste.dropna(subset=[c1, c2]).drop_duplicates("id_ext")
    out = {v: [] for v in variantes}
    for _, bloco in teste.groupby(teste["data"].dt.tz_localize(None).dt.to_period("W-MON")):
        inicio = bloco["data"].min().normalize()
        for v, cfg in variantes.items():
            try:
                m = estatisticas.ajustar(hc, nome, inicio, stat, cfg.get("params"), grupos=cfg.get("grupos"))
            except ValueError:
                continue
            for _, r in bloco.iterrows():
                if m.poucos_dados(r["casa"]) or m.poucos_dados(r["fora"]):
                    continue          # na app: "indisponível para este jogo"
                M = estatisticas.matriz(m, r["casa"], r["fora"], stat, bool(r.get("neutro", False)))
                y = (int(r[c1]), int(r[c2]))
                i, j = np.indices(M.shape)
                out[v].append({"id": int(r["id_ext"]), "ano": int(r["ano"]), "esp": float((M * (i + j)).sum()),
                               "real": sum(y),
                               "mais": (list(p_1x2(M)), 0 if y[0] > y[1] else (1 if y[0] == y[1] else 2)),
                               "total": ([p_total(M, lt), 1 - p_total(M, lt)], 0 if sum(y) > lt else 1),
                               "casa": ([p_eq(M, le, "casa"), 1 - p_eq(M, le, "casa")], 0 if y[0] > le else 1)})
    return out


def resumo(linhas: list[dict]) -> dict:
    if not linhas:
        return {"n": 0}
    out = {"n": len(linhas), "esperado_medio": round(float(np.mean([l["esp"] for l in linhas])), 3),
           "real_medio": round(float(np.mean([l["real"] for l in linhas])), 3)}
    for k in MERCADOS_T:
        m = metricas(np.array([l[k][0] for l in linhas]), np.array([l[k][1] for l in linhas]))
        m.pop("calibracao")
        out[k] = m
    return out


def validado(r: dict) -> bool:
    """O modelo é melhor do que só a média nos três mercados."""
    return bool(r["modelo"].get("n")) and all(r["modelo"][k]["log_loss"] < r["referencia"][k]["log_loss"] for k in MERCADOS_T)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pedir", action="store_true", help="pede as estatísticas que faltam (gasta quota)")
    a = ap.parse_args()
    carregar_env()
    cache = Cache()
    t0 = time.time()
    out = {"gerado_em": datetime.now().isoformat(timespec="seconds"), "linhas": LINHA, "SAU": {}, "europa": {}}

    print("Liga Saudita", flush=True)
    sau, _, _ = europa.dados_liga(cache, "SAU", max(ANOS_SAU), config.EPOCAS_TREINO + 1)
    sau = _com_estat(cache, sau[sau["estado"] == "TERMINADO"].copy(), a.pedir)
    for stat in estatisticas.ESTATS:
        res = _comuns(correr(sau, sau[sau["ano"].isin(ANOS_SAU)], {"modelo": {}, "referencia": {"params": REFERENCIA}},
                             "SAU", stat))
        out["SAU"][stat] = {v: resumo(ls) for v, ls in res.items()}
        out["SAU"][stat]["validado"] = validado(out["SAU"][stat])
        print(f"  {stat}: {_linha(out['SAU'][stat])}; {time.time() - t0:.0f}s", flush=True)

    print("Europeias", flush=True)
    dados = []
    for ano in ANOS_EUROPA:
        hoje = date(ano + 1, 6, 30) if ano < date.today().year else date.today()
        d = europa.dados_europa(cache, ano, hoje)
        t = _com_estat(cache, d["treino"], a.pedir)
        dados.append((t, t[t["liga"].isin(["CL", "EL", "ECL"]) & (t["ano"] == ano)], d["grupos"]))
    for stat in estatisticas.ESTATS:
        todas: dict[str, list] = {}
        for t, teste, grupos in dados:
            r = correr(t, teste, {"modelo": {"grupos": grupos}, "sem_ligas": {}, "referencia": {"params": REFERENCIA}},
                       "europa", stat)
            for v, ls in r.items():
                todas.setdefault(v, []).extend(ls)
        res = _comuns(todas)
        out["europa"][stat] = {v: resumo(ls) for v, ls in res.items()}
        out["europa"][stat]["validado"] = validado(out["europa"][stat])
        print(f"  {stat}: {_linha(out['europa'][stat])}; {time.time() - t0:.0f}s", flush=True)
    cache.fechar()
    (config.PASTA_RELATORIOS / "backtest_estatisticas_api.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    (config.PASTA_RELATORIOS / "backtest_estatisticas_api.md").write_text(_md(out), encoding="utf-8")
    print(_md(out))


def _linha(r: dict) -> str:
    return ", ".join(f"{k} {r['modelo'][k]['log_loss']:.4f}/{r['referencia'][k]['log_loss']:.4f}"
                     for k in MERCADOS_T if r["modelo"].get("n")) + f" (n={r['modelo'].get('n')})"


def _md(o: dict) -> str:
    L = ["# Backtesting — remates, remates à baliza e cartões na Liga Saudita e nas europeias", "",
         f"Gerado em {o['gerado_em'][:16]}. Dados da API-Football (jogo completo; cartões = amarelos + vermelhos). "
         "Em cada semana o modelo é treinado só com jogos anteriores. Sem odds gratuitas destes mercados: a referência "
         "é só a média. Só entram os jogos que todas as variantes conseguem prever. **Ligado na app** só se o modelo "
         "for melhor do que a média nos três mercados.", ""]
    for comp, nome, anos in (("SAU", "Liga Saudita", ANOS_SAU), ("europa", "Europeias (CL, LE, LC)", ANOS_EUROPA)):
        variantes = [("modelo", "modelo"), ("referencia", "só média")]
        if comp == "europa":
            variantes.insert(1, ("sem_ligas", "sem ligas"))
        L += [f"## {nome} (épocas {', '.join(f'{a}/{(a + 1) % 100:02d}' for a in anos)})", "",
              "| Estatística | Mercado | Jogos | " + " | ".join(f"Log loss {n}" for _, n in variantes)
              + " | Erro calib. | Ligado |", "|---|---|---|" + "---|" * (len(variantes) + 2)]
        for stat, r in o[comp].items():
            if not r["modelo"].get("n"):
                L.append(f"| {estatisticas.ESTATS[stat]['nome']} | sem dados | 0 |" + " |" * (len(variantes) + 2))
                continue
            lt, le = LINHA[stat]
            for k, n in (("mais", "Equipa com mais"), ("total", f"Total {lt}"), ("casa", f"Casa {le}")):
                L.append(f"| {estatisticas.ESTATS[stat]['nome']} | {n} | {r['modelo'][k]['n']} | "
                         + " | ".join(f"{r[v][k]['log_loss']:.4f}" for v, _ in variantes)
                         + f" | {r['modelo'][k]['erro_calibracao']:.4f} | {'sim' if r['validado'] else 'não'} |")
            L.append(f"| {estatisticas.ESTATS[stat]['nome']} | Por jogo (esperado / real) | | "
                     f"{r['modelo']['esperado_medio']} / {r['modelo']['real_medio']} |" + " |" * (len(variantes) + 1))
        L.append("")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
