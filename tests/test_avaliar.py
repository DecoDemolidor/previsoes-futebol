"""Autoavaliação das previsões registadas (dados fictícios, só teste)."""
import json
from datetime import datetime, timedelta

import pandas as pd

from pipeline import config, registo
from pipeline.avaliar import avaliar, resultados_recentes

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


def test_resultados_recentes_com_a_previsao_registada(tmp_path):
    """Página Resultados: cada resultado leva a previsão que estava no registo antes do jogo (nunca
    uma recalculada depois); sem registo, só o resultado; fora dos últimos dias ou sem intervalo, nada."""
    tz = config.FUSO
    inicio = datetime(2026, 12, 12, 20, 0, tzinfo=tz)
    agora = inicio + timedelta(hours=3)
    reg = {**_reg(0, inicio), "p1x2": {"1p": [0.4, 0.4, 0.2], "2p": [0.45, 0.35, 0.2], "jogo": [0.5, 0.25, 0.25]},
           "esperados": {"1p": [0.7, 0.4], "2p": [0.9, 0.5], "jogo": [1.6, 0.9]}, "over25": 0.48, "btts": 0.45,
           "cantos": {"medias": [5.5, 4.0], "k": 12.0}, "versao": "teste"}
    registo.guardar(reg, inicio - timedelta(hours=3), tmp_path)
    registo.guardar({**reg, "p1x2": {e: [0.0, 0.0, 1.0] for e in ("1p", "2p", "jogo")}}, agora, tmp_path)  # congelado
    hist = {"P1": pd.DataFrame({
        "data": [pd.Timestamp(inicio), pd.Timestamp(inicio - timedelta(days=2)), pd.Timestamp(inicio - timedelta(days=40)),
                 pd.Timestamp(inicio)],
        "casa": ["Casa0", "Outra", "Antiga", "SemInt"], "fora": ["Fora0", "Mais", "Velha", "Fora9"],
        "golos_casa": [2.0, 1.0, 0.0, 1.0], "golos_fora": [1.0, 1.0, 0.0, 0.0],
        "int_casa": [1.0, 0.0, 0.0, None], "int_fora": [0.0, 1.0, 0.0, None],
        "cantos_casa": [7.0, None, None, None], "cantos_fora": [3.0, None, None, None],
    })}
    out = resultados_recentes(hist, tmp_path, agora=agora, dias=30)
    j = {x["casa"]: x for x in out["jogos"]}
    assert set(j) == {"Casa0", "Outra"}                  # 40 dias atrás e jogo sem intervalo ficam de fora
    assert [x["casa"] for x in out["jogos"]] == ["Casa0", "Outra"]   # mais recente primeiro
    a = j["Casa0"]
    assert a["final"] == [2, 1] and a["int"] == [1, 0] and a["cantos"] == [7, 3]
    assert a["previsao"]["p1x2"]["jogo"] == [0.5, 0.25, 0.25]    # a do registo antes do jogo
    assert a["previsao"]["esperados"]["1p"] == [0.7, 0.4]
    assert a["previsao"]["over25"] == 0.48 and a["previsao"]["cantos"] == 9.5
    assert "previsao" not in j["Outra"] and "cantos" not in j["Outra"]
    json.dumps(out)


def test_sem_registos(tmp_path):
    out = avaliar({}, tmp_path, agora=datetime(2026, 12, 12, tzinfo=config.FUSO))
    assert out["n_jogos"] == 0
