"""Registo imutável e correspondência de nomes (dados fictícios, só teste)."""
from datetime import datetime, timedelta

import pandas as pd

from pipeline import config, equipas, registo


def test_registo_congela_apos_inicio(tmp_path):
    inicio = datetime(2026, 12, 12, 20, 0, tzinfo=config.FUSO)
    reg = {"id": "P1-x", "liga": "P1", "data": inicio.isoformat(), "p": 0.5}
    assert registo.guardar(reg, inicio - timedelta(hours=5), tmp_path) == "novo"
    assert registo.guardar({**reg, "p": 0.6}, inicio - timedelta(hours=1), tmp_path) == "atualizado"
    p = registo.caminho(reg, tmp_path)
    antes = p.read_text(encoding="utf-8")
    assert registo.guardar({**reg, "p": 0.9}, inicio + timedelta(minutes=1), tmp_path) == "congelado"
    assert p.read_text(encoding="utf-8") == antes
    assert '"p": 0.6' in antes


def test_normalizar():
    assert equipas.normalizar("Sporting Clube de Braga") == "sporting braga"
    assert equipas.normalizar("FC Porto") == "porto"


def test_aprender_por_resultados():
    tz = config.FUSO
    org = pd.DataFrame({
        "data": [pd.Timestamp("2026-11-01 20:00", tz=tz), pd.Timestamp("2026-11-08 18:00", tz=tz)],
        "casa_fdorg": ["Sporting Clube de Portugal", "Clube Alfa"],
        "fora_fdorg": ["Clube Alfa", "Sporting Clube de Portugal"],
        "golos_casa": [2.0, 1.0], "golos_fora": [1.0, 1.0], "int_casa": [1.0, 0.0], "int_fora": [0.0, 1.0],
    })
    couk = pd.DataFrame({
        "data": [pd.Timestamp("2026-11-01 20:00", tz=tz), pd.Timestamp("2026-11-08 18:00", tz=tz)],
        "casa": ["Sp Lisbon", "Alfa"], "fora": ["Alfa", "Sp Lisbon"],
        "golos_casa": [2.0, 1.0], "golos_fora": [1.0, 1.0], "int_casa": [1.0, 0.0], "int_fora": [0.0, 1.0],
    })
    m = equipas.aprender(org, couk)
    assert m["Sporting Clube de Portugal"] == "Sp Lisbon"
    assert m["Clube Alfa"] == "Alfa"


def test_resolver_aproximado():
    cand = {"Porto", "Benfica", "Sp Braga", "Guimaraes"}
    assert equipas.resolver("FC Porto", "P1", {}, cand) == "Porto"
    assert equipas.resolver("Sport Lisboa e Benfica", "P1", {}, cand) == "Benfica"
    assert equipas.resolver("Clube Inexistente XYZ", "P1", {}, cand) is None
