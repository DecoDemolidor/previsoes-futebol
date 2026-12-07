"""Autoavaliação: compara as previsões registadas antes de cada jogo com os resultados reais.

Lê estado/registo/**.json (previsões congeladas no início de cada jogo), procura o resultado
(intervalo e final) nos dados históricos já carregados e calcula as mesmas métricas do
backtesting (log loss, Brier, calibração, golos esperados vs reais), por parte e no total.
Resultado: estado/avaliacao.json, publicado na página "Fiabilidade".
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, mercados
from .backtest import _odds_validas, _probs, _resultado, _sem_margem, resumir


def _carregar_registos(raiz: Path) -> list[dict]:
    out = []
    for p in sorted((raiz / "registo").rglob("*.json")):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            continue
    return out


def _procurar(hist: pd.DataFrame, reg: dict):
    """Linha do resultado real do jogo registado (mesmas equipas, data ±1 dia)."""
    if hist is None or hist.empty:
        return None
    d = datetime.fromisoformat(reg["data"])
    c = hist[(hist["casa"] == reg["casa"]) & (hist["fora"] == reg["fora"])]
    c = c[(c["data"] >= pd.Timestamp(d - timedelta(days=1))) & (c["data"] <= pd.Timestamp(d + timedelta(days=1)))]
    c = c.dropna(subset=["golos_casa", "golos_fora", "int_casa", "int_fora"])
    return None if c.empty else c.iloc[0]


def avaliar(hist: dict[str, pd.DataFrame], raiz: Path | None = None, agora: datetime | None = None) -> dict | None:
    raiz = raiz or config.PASTA_ESTADO
    agora = agora or config.agora()
    linhas, jogos, pendentes = [], [], 0
    cantos_esp, cantos_real = [], []
    for reg in _carregar_registos(raiz):
        if datetime.fromisoformat(reg["data"]) > agora:
            continue
        r = _procurar(hist.get(reg["liga"]), reg)
        if r is None:
            pendentes += 1
            continue
        mat = mercados.matrizes(reg["taxas"], config.MODELO["max_golos_parte"])
        res = _resultado(r["golos_casa"], r["golos_fora"], r["int_casa"], r["int_fora"])
        linha = {"liga": reg["liga"], "probs": _probs(mat), "res": res,
                 "esp": {e: mercados.esperados(mat[e]) for e in mercados.ESCOPOS},
                 "golos": {"1p": (r["int_casa"], r["int_fora"]),
                           "2p": (r["golos_casa"] - r["int_casa"], r["golos_fora"] - r["int_fora"]),
                           "jogo": (r["golos_casa"], r["golos_fora"])}}
        f1x2 = [r.get("fecho_1"), r.get("fecho_x"), r.get("fecho_2")]
        if _odds_validas(f1x2):
            linha["mercado_1x2_jogo"] = _sem_margem(f1x2)
        fou = [r.get("fecho_over25"), r.get("fecho_under25")]
        if _odds_validas(fou):
            linha["mercado_ou2.5_jogo"] = _sem_margem(fou)
        linhas.append(linha)
        cr = [r.get("cantos_casa"), r.get("cantos_fora")]
        if reg.get("cantos") and all(x is not None and pd.notna(x) for x in cr):
            cantos_esp.append(sum(reg["cantos"]["medias"]))
            cantos_real.append(float(cr[0]) + float(cr[1]))
        p = linha["probs"]
        jogos.append({
            "id": reg["id"], "liga": reg["liga"], "data": reg["data"], "casa": reg["casa"], "fora": reg["fora"],
            "intervalo": [int(r["int_casa"]), int(r["int_fora"])], "final": [int(r["golos_casa"]), int(r["golos_fora"])],
            "esperados": [round(x, 2) for x in linha["esp"]["jogo"]],
            "p1x2": [round(float(x), 4) for x in p["1x2_jogo"]],
            "acertou_1x2": bool(int(p["1x2_jogo"].argmax()) == res["1x2_jogo"]),
            "p_resultado_real": round(float(p["1x2_jogo"][res["1x2_jogo"]]), 4),
        })
    if not linhas:
        out = {"gerado_em": agora.isoformat(timespec="seconds"), "n_jogos": 0, "pendentes": pendentes}
    else:
        out = {"gerado_em": agora.isoformat(timespec="seconds"), "n_jogos": len(linhas), "pendentes": pendentes,
               **resumir(linhas, por_liga=False),
               "jogos": sorted(jogos, key=lambda j: j["data"], reverse=True)[:60]}
        out.pop("ligas", None)
        if cantos_esp:
            e, r_ = np.array(cantos_esp), np.array(cantos_real)
            out["cantos_esperados"] = {"jogo": {"n": len(e), "esperado_medio": round(float(e.mean()), 3),
                                                "real_medio": round(float(r_.mean()), 3),
                                                "erro_medio_absoluto": round(float(np.mean(np.abs(e - r_))), 3)}}
    raiz.mkdir(parents=True, exist_ok=True)
    (raiz / "avaliacao.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float),
                                         encoding="utf-8")
    return out
