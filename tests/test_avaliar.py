"""Autoavaliação das previsões registadas (dados fictícios, só teste)."""
import json
from datetime import datetime, timedelta

import pandas as pd

from pipeline import config, registo
from pipeline.avaliar import avaliar

TAXAS = {"l1": 0.7, "m1": 0.4, "l2": 0.9, "m2": 0.5, "rho1": -0.05, "rho2": -0.03}


def _reg(i, inicio):
    return {"id": f"P1-t{i}", "liga": "P1", "data": inicio.isoformat(), "casa": f"Casa{i}", "fora": f"Fora{i}",
            "taxas": TAXAS}


def test_avalia_so_jogos_com_resultado(tmp_path):
    tz = config.FUSO
    inicio = datetime(2026, 12, 12, 20, 0, tzinfo=tz)
    for i in range(3):
        registo.guardar(_reg(i, inicio), inicio - timedelta(hours=3), tmp_path)
    hist = {"P1": pd.DataFrame({
        "data": [pd.Timestamp(inicio)] * 2,
        "casa": ["Casa0", "Casa1"], "fora": ["Fora0", "Fora1"],
        "golos_casa": [2.0, 0.0], "golos_fora": [1.0, 0.0], "int_casa": [1.0, 0.0], "int_fora": [0.0, 0.0],
        "fecho_1": [1.8, 2.0], "fecho_x": [3.5, 3.3], "fecho_2": [4.5, 3.9],
        "fecho_over25": [1.9, 2.0], "fecho_under25": [1.95, 1.85],
    })}
    out = avaliar(hist, tmp_path, agora=inicio + timedelta(hours=3))
    assert out["n_jogos"] == 2 and out["pendentes"] == 1
    assert out["mercados"]["1x2_jogo"]["n"] == 2
    assert "odds_fecho" in out["mercados"]["1x2_jogo"]
    j = {x["id"]: x for x in out["jogos"]}
    assert j["P1-t0"]["final"] == [2, 1] and j["P1-t0"]["intervalo"] == [1, 0]
    json.loads((tmp_path / "avaliacao.json").read_text(encoding="utf-8"))


def test_sem_registos(tmp_path):
    out = avaliar({}, tmp_path, agora=datetime(2026, 12, 12, tzinfo=config.FUSO))
    assert out["n_jogos"] == 0
