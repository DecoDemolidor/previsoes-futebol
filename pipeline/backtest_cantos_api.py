"""Backtesting dos cantos nas competições só com a API-Football: Liga Saudita e europeias.

Igual ao das 8 ligas (backtest_cantos): em cada semana das épocas de teste, o modelo é treinado só
com os jogos anteriores com cantos e prevê os jogos dessa semana. Sem odds de cantos gratuitas, a
referência é um modelo só com a média de cantos (sem forças das equipas). Nas europeias testa-se
também o modelo sem força própria de cada liga nacional (todas as ligas ao mesmo nível).

Os cantos vêm da tabela `estat` da cache (recolhidos por cantos.recolher_cantos). Sem pedidos novos
por omissão: os jogos sem cantos guardados ficam de fora.

Uso:  uv run python -m pipeline.backtest_cantos_api [--pedir]
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import date, datetime

import numpy as np
import pandas as pd

from . import cantos, config, europa
from .atualizar import carregar_env
from .backtest import metricas
from .backtest_cantos import MERCADOS, NOMES
from .backtest_europa import PRINCIPAL
from .cache import Cache

ANOS_SAU = (2024, 2025, 2026)
ANOS_EUROPA = (2025, 2026)
REFERENCIA = {"reg": 1e5}     # forças das equipas encolhidas a zero: só a média


def _com_cantos(cache: Cache, df: pd.DataFrame, pedir: bool) -> pd.DataFrame:
    j, info = cantos.recolher_cantos(cache, df, limite=5000 if pedir else 0)
    print(f"    cantos: {info}", flush=True)
    return j


def correr(df: pd.DataFrame, teste: pd.DataFrame, variantes: dict[str, dict], nome: str) -> dict[str, list]:
    """{variante: linhas}; cada variante = {"params": ..., "grupos": ...}."""
    hc = df.dropna(subset=["cantos_casa", "cantos_fora"])
    teste = teste.dropna(subset=["cantos_casa", "cantos_fora"])
    out = {v: [] for v in variantes}
    semanas = teste["data"].dt.tz_localize(None).dt.to_period("W-MON")
    for _, bloco in teste.groupby(semanas):
        inicio = bloco["data"].min().normalize()
        for v, cfg in variantes.items():
            try:
                m = cantos.ajustar_cantos(hc, nome, inicio, cfg.get("params"), grupos=cfg.get("grupos"))
            except ValueError:
                continue
            for _, r in bloco.iterrows():
                if m.poucos_dados(r["casa"]) or m.poucos_dados(r["fora"]):
                    continue          # na app: cantos "indisponíveis" para este jogo
                M = cantos.matrizes(m, r["casa"], r["fora"], bool(r.get("neutro", False)))["jogo"]
                i, j = np.indices(M.shape)
                y = (int(r["cantos_casa"]), int(r["cantos_fora"]))
                fs = europa.fase(r.get("ronda") or "")
                out[v].append({"id": int(r["id_ext"]), "comp": r["liga"], "ano": int(r["ano"]),
                               "fase": "principal" if fs in PRINCIPAL else "outra",
                               "esp": float((M * i).sum() + (M * j).sum()), "real": sum(y),
                               **{k: (f(M), c(*y)) for k, (f, c) in MERCADOS.items()}})
    return out


def resumo(linhas: list[dict]) -> dict:
    if not linhas:
        return {"n": 0}
    out = {"n": len(linhas), "esperado_medio": round(float(np.mean([l["esp"] for l in linhas])), 3),
           "real_medio": round(float(np.mean([l["real"] for l in linhas])), 3)}
    for k in MERCADOS:
        out[k] = metricas(np.array([l[k][0] for l in linhas]), np.array([l[k][1] for l in linhas]))
    return out


def _comuns(res: dict[str, list]) -> dict[str, list]:
    """Só os jogos previstos por todas as variantes (comparação justa)."""
    ids = set.intersection(*[{l["id"] for l in ls} for ls in res.values()]) if res else set()
    return {v: [l for l in ls if l["id"] in ids] for v, ls in res.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pedir", action="store_true", help="pede os cantos que faltam (gasta quota)")
    a = ap.parse_args()
    carregar_env()
    cache = Cache()
    t0 = time.time()
    out = {"gerado_em": datetime.now().isoformat(timespec="seconds"), "mercados": NOMES}

    print("Liga Saudita", flush=True)
    sau, _, _ = europa.dados_liga(cache, "SAU", max(ANOS_SAU), config.EPOCAS_TREINO + 1)
    sau = _com_cantos(cache, sau[sau["estado"] == "TERMINADO"].copy(), a.pedir)
    res = _comuns(correr(sau, sau[sau["ano"].isin(ANOS_SAU)],
                         {"modelo": {}, "referencia": {"params": REFERENCIA}}, "SAU"))
    out["SAU"] = {"anos": list(ANOS_SAU), **{v: resumo(ls) for v, ls in res.items()},
                  "por_ano": {str(an): {v: resumo([l for l in ls if l["ano"] == an]) for v, ls in res.items()}
                              for an in ANOS_SAU}}
    print(f"  {time.time() - t0:.0f}s", flush=True)

    print("Europeias", flush=True)
    todas: dict[str, list] = {}
    for ano in ANOS_EUROPA:
        hoje = date(ano + 1, 6, 30) if ano < date.today().year else date.today()
        d = europa.dados_europa(cache, ano, hoje)
        t = _com_cantos(cache, d["treino"], a.pedir)
        teste = t[t["liga"].isin(["CL", "EL", "ECL"]) & (t["ano"] == ano)]
        r = correr(t, teste, {"modelo": {"grupos": d["grupos"]}, "sem_ligas": {},
                              "referencia": {"params": REFERENCIA}}, "europa")
        for v, ls in r.items():
            todas.setdefault(v, []).extend(ls)
        print(f"  {ano}: {len(teste)} jogos europeus; {time.time() - t0:.0f}s", flush=True)
    res = _comuns(todas)
    out["europa"] = {"anos": list(ANOS_EUROPA), **{v: resumo(ls) for v, ls in res.items()},
                     "principal": {v: resumo([l for l in ls if l["fase"] == "principal"]) for v, ls in res.items()},
                     "por_ano": {str(an): {v: resumo([l for l in ls if l["ano"] == an]) for v, ls in res.items()}
                                 for an in ANOS_EUROPA}}
    cache.fechar()
    (config.PASTA_RELATORIOS / "backtest_cantos_api.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    (config.PASTA_RELATORIOS / "backtest_cantos_api.md").write_text(_md(out), encoding="utf-8")
    print(_md(out))


def _md(o: dict) -> str:
    def tabela(r: dict, variantes: list[tuple[str, str]]) -> list[str]:
        cab = "| Mercado | " + " | ".join(f"Log loss {n}" for _, n in variantes) + " | Erro calib. (modelo) |"
        L = [cab, "|---|" + "---|" * (len(variantes) + 1)]
        for k in MERCADOS:
            L.append(f"| {NOMES[k]} | " + " | ".join(f"{r[v][k]['log_loss']:.4f}" for v, _ in variantes)
                     + f" | {r['modelo'][k]['erro_calibracao']:.4f} |")
        L.append(f"| Cantos por jogo (esperado / real) | {r['modelo']['esperado_medio']} / {r['modelo']['real_medio']} |"
                 + " |" * len(variantes))
        return L

    s, e = o["SAU"], o["europa"]
    L = ["# Backtesting — cantos na Liga Saudita e nas europeias", "",
         f"Gerado em {o['gerado_em'][:16]}. Em cada semana o modelo é treinado só com jogos anteriores com cantos "
         "(API-Football, jogo completo). Sem odds de cantos gratuitas: a referência é só a média de cantos. "
         "Só entram os jogos que todas as variantes conseguem prever (equipas com pelo menos 5 jogos recentes com cantos).", "",
         f"## Liga Saudita ({s['modelo']['n']} jogos, épocas {', '.join(f'{a}/{(a + 1) % 100:02d}' for a in s['anos'])})", ""]
    L += tabela(s, [("modelo", "modelo"), ("referencia", "só média")])
    L += ["", "Por época (log loss total de cantos 9,5, modelo / só média): "
          + "; ".join(f"{an}: {v['modelo']['ou9.5']['log_loss']:.4f} / {v['referencia']['ou9.5']['log_loss']:.4f} ({v['modelo']['n']} jogos)"
                      for an, v in s["por_ano"].items() if v["modelo"].get("n")), "",
          f"## Europeias — Liga dos Campeões, Liga Europa, Conferência ({e['modelo']['n']} jogos, épocas "
          f"{', '.join(f'{a}/{(a + 1) % 100:02d}' for a in e['anos'])})", "",
          "Treino com os jogos europeus e os campeonatos nacionais das equipas; \"modelo\" tem força de cantos "
          "própria para cada liga nacional, \"sem ligas\" põe todas as ligas ao mesmo nível.", ""]
    L += tabela(e, [("modelo", "modelo"), ("sem_ligas", "sem ligas"), ("referencia", "só média")])
    p = e["principal"]
    L += ["", f"Fase principal (fase de liga e eliminatórias, {p['modelo']['n']} jogos):", ""]
    L += tabela(p, [("modelo", "modelo"), ("sem_ligas", "sem ligas"), ("referencia", "só média")])
    L += ["", "Por época (log loss total de cantos 9,5, modelo / sem ligas / só média): "
          + "; ".join(f"{an}: {v['modelo']['ou9.5']['log_loss']:.4f} / {v['sem_ligas']['ou9.5']['log_loss']:.4f} / "
                      f"{v['referencia']['ou9.5']['log_loss']:.4f} ({v['modelo']['n']} jogos)"
                      for an, v in e["por_ano"].items() if v["modelo"].get("n")), "",
          "## Calibração — total de cantos 9,5", "", "| Competição | Intervalo | Nº | Previsto | Observado |", "|---|---|---|---|---|"]
    for nome, r in (("Saudita", s), ("Europeias", e)):
        for c in r["modelo"]["ou9.5"]["calibracao"]:
            L.append(f"| {nome} | {c['intervalo']} | {c['n']} | {c['previsto']:.3f} | {c['observado']:.3f} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
