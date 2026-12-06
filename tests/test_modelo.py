"""O modelo recupera parâmetros conhecidos de uma liga simulada (dados fictícios, só teste)."""
import numpy as np
import pandas as pd
import pytest

from pipeline import config
from pipeline.modelo import ajustar, equipas_novas


def liga_simulada(seed=1, n_eq=12, epocas=3):
    rng = np.random.default_rng(seed)
    eqs = [f"Equipa {i}" for i in range(n_eq)]
    A = np.linspace(0.4, -0.4, n_eq)
    D = np.linspace(0.3, -0.3, n_eq)
    linhas = []
    dia = pd.Timestamp("2022-08-01", tz=config.FUSO)
    for ep in range(epocas):
        for h in range(n_eq):
            for a in range(n_eq):
                if h == a:
                    continue
                dia += pd.Timedelta(hours=7)
                l1 = np.exp(np.log(0.55) + 0.12 + A[h] - D[a]); m1 = np.exp(np.log(0.55) + A[a] - D[h])
                l2 = np.exp(np.log(0.75) + 0.12 + A[h] - D[a]); m2 = np.exp(np.log(0.75) + A[a] - D[h])
                g = rng.poisson([l1, m1, l2, m2])
                linhas.append({"data": dia, "casa": eqs[h], "fora": eqs[a], "int_casa": g[0], "int_fora": g[1],
                               "golos_casa": g[0] + g[2], "golos_fora": g[1] + g[3], "epoca": f"{22 + ep}{23 + ep}"})
    return pd.DataFrame(linhas), eqs


def test_recupera_forcas():
    df, eqs = liga_simulada()
    mod = ajustar(df, "XX", df["data"].max() + pd.Timedelta(days=1), params={"xi": 0.0})
    # a melhor equipa no ataque deve ter A maior que a pior
    assert mod.A[mod.equipas.index("Equipa 0")] > mod.A[mod.equipas.index("Equipa 11")] + 0.3
    t = mod.taxas("Equipa 0", "Equipa 11")
    assert t["l1"] + t["l2"] > t["m1"] + t["m2"]
    # 2.ª parte tem mais golos do que a 1.ª (como na simulação)
    tm = mod.taxas("Equipa 5", "Equipa 6")
    assert tm["l2"] > tm["l1"]
    assert abs(mod.rho[0]) < 0.3 and abs(mod.rho[1]) < 0.3


def test_equipa_desconhecida_usa_prior():
    df, _ = liga_simulada()
    mod = ajustar(df, "XX", df["data"].max() + pd.Timedelta(days=1))
    t = mod.taxas("Equipa Nova", "Equipa 0")
    assert t["l1"] > 0 and t["m1"] > 0
    assert mod.poucos_dados("Equipa Nova")


def test_nao_usa_jogos_futuros():
    df, _ = liga_simulada()
    corte = df["data"].iloc[200]
    mod = ajustar(df, "XX", corte)
    assert mod.n_jogos == 200


def test_equipas_novas():
    df = pd.DataFrame({"casa": ["A", "B", "C"], "fora": ["B", "A", "A"], "epoca": ["2425", "2425", "2526"]})
    assert equipas_novas(df, "2526") == {"C"}


def test_epocas():
    from datetime import date
    assert config.epoca_de(date(2026, 12, 6)) == "2627"
    assert config.epoca_de(date(2027, 6, 30)) == "2627"
    assert config.epoca_de(date(2027, 7, 1)) == "2728"
    assert config.epocas_ate("2627", 3) == ["2425", "2526", "2627"]
    assert config.epoca_anterior("0001") == "9900"
