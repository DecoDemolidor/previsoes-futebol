"""Modelo de cantos: dados fictícios, só para teste."""
import numpy as np
import pandas as pd

from pipeline import cantos, config


def liga_cantos(seed=5, n_eq=12, epocas=2, k=8.0):
    rng = np.random.default_rng(seed)
    eqs = [f"E{i}" for i in range(n_eq)]
    A = np.linspace(0.3, -0.3, n_eq)
    D = np.linspace(0.2, -0.2, n_eq)
    linhas, dia = [], pd.Timestamp("2024-08-01", tz=config.FUSO)
    for _ in range(epocas):
        for h in range(n_eq):
            for a in range(n_eq):
                if h == a:
                    continue
                dia += pd.Timedelta(hours=6)
                mh, ma = np.exp(np.log(5.0) + 0.1 + A[h] - D[a]), np.exp(np.log(5.0) + A[a] - D[h])
                ch = rng.poisson(mh * rng.gamma(k, 1 / k))
                ca = rng.poisson(ma * rng.gamma(k, 1 / k))
                linhas.append({"data": dia, "casa": eqs[h], "fora": eqs[a], "cantos_casa": ch, "cantos_fora": ca})
    return pd.DataFrame(linhas)


def test_recupera_forcas_e_sobredispersao():
    df = liga_cantos()
    m = cantos.ajustar_cantos(df, "XX", df["data"].max() + pd.Timedelta(days=1), {"xi": 0.0})
    mh, ma = m.medias("E0", "E11")
    assert mh > ma
    assert 3 < m.k < 30   # simulado com k = 8 (não é Poisson)
    assert abs(np.mean(df["cantos_casa"] + df["cantos_fora"]) - np.mean(
        [sum(m.medias(c, f)) for c, f in zip(df["casa"], df["fora"])])) < 0.3


def test_mercados_coerentes():
    df = liga_cantos()
    m = cantos.ajustar_cantos(df, "XX", df["data"].max() + pd.Timedelta(days=1))
    m.fracao_1p = (0.47, 0.45)
    mat = cantos.matrizes(m, "E1", "E5")
    esp = cantos.esperados(mat)
    for k in (0, 1):  # média da 1.ª + 2.ª parte = média do jogo
        assert abs(esp["1p"][k] + esp["2p"][k] - esp["jogo"][k]) < 0.02
    for mk in cantos.mercados(mat, "E1", "E5"):
        ps = [p for _, p in mk["opcoes"]]
        assert abs(sum(ps) - 1) < 1e-4, mk["id"]
        assert (mk.get("nota") is not None) == (mk["escopo"] != "jogo")  # partes assinaladas como estimativa
    # handicap +1,5 da casa = 1 − handicap −1,5 da fora: P(casa + 1,5 > fora)
    hc = next(x for x in cantos.mercados(mat, "E1", "E5") if x["id"] == "c_hc1.5" and x["escopo"] == "jogo")
    i, j = np.indices(mat["jogo"].shape)
    assert abs(hc["opcoes"][0][1] - mat["jogo"][i + 1.5 > j].sum()) < 1e-5  # publicado com 5 casas decimais


def test_sem_dados_por_parte_nao_inventa():
    df = liga_cantos()
    m = cantos.ajustar_cantos(df, "XX", df["data"].max() + pd.Timedelta(days=1))
    poucos = pd.DataFrame({"liga": ["XX"] * 5, "data": df["data"][:5], "c1_casa": [2] * 5, "c1_fora": [1] * 5,
                           "c_casa": [5] * 5, "c_fora": [3] * 5})
    fr, n = cantos.fracao_1p(poucos, "XX")
    assert fr is None and n == 5
    m.fracao_1p = fr
    mat = cantos.matrizes(m, "E1", "E2")
    assert set(mat) == {"jogo"}   # só o jogo completo; as partes ficam indisponíveis


def test_fracao_sem_dados_futuros():
    d = pd.date_range("2026-08-01", periods=60, freq="D", tz=config.FUSO)
    partes = pd.DataFrame({"liga": "XX", "data": d, "c1_casa": [2] * 60, "c1_fora": [2] * 60,
                           "c_casa": [4] * 60, "c_fora": [5] * 60})
    fr, n = cantos.fracao_1p(partes, "XX", ate=d[40])
    assert n == 40 and abs(fr[0] - 0.5) < 1e-9 and abs(fr[1] - 0.4) < 1e-9
