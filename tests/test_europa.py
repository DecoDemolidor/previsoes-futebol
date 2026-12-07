"""Modelo entre ligas (competições europeias): dados fictícios, só para teste."""
import numpy as np
import pandas as pd

from pipeline import config, europa
from pipeline.modelo import ajustar


def duas_ligas(seed=3, n_eq=10, desnivel=0.8):
    """Liga forte e liga fraca (diferença de força `desnivel`) com jogos 'europeus' entre elas."""
    rng = np.random.default_rng(seed)
    eqs = {"forte": [f"F{i}" for i in range(n_eq)], "fraca": [f"W{i}" for i in range(n_eq)]}
    forca = {}
    for liga, nomes in eqs.items():
        base = desnivel / 2 if liga == "forte" else -desnivel / 2
        for i, n in enumerate(nomes):
            forca[n] = base + np.linspace(0.25, -0.25, n_eq)[i]
    linhas, dia = [], pd.Timestamp("2024-08-01", tz=config.FUSO)

    def jogo(h, a, liga, neutro=False):
        nonlocal dia
        dia += pd.Timedelta(hours=5)
        hv = 0.0 if neutro else 0.3
        l1 = np.exp(np.log(0.6) + hv + (forca[h] - forca[a]) / 2); m1 = np.exp(np.log(0.6) + (forca[a] - forca[h]) / 2)
        g = rng.poisson([l1, m1, l1 * 1.3, m1 * 1.3])
        linhas.append({"data": dia, "casa": h, "fora": a, "liga": liga, "neutro": neutro, "int_casa": g[0],
                       "int_fora": g[1], "golos_casa": g[0] + g[2], "golos_fora": g[1] + g[3]})

    for _ in range(2):
        for liga, nomes in eqs.items():
            for h in nomes:
                for a in nomes:
                    if h != a:
                        jogo(h, a, liga)
        for i in range(n_eq):  # jogos europeus entre as duas ligas
            for j in range(0, n_eq, 2):
                jogo(eqs["forte"][i], eqs["fraca"][j], "EU")
                jogo(eqs["fraca"][j], eqs["forte"][i], "EU")
    grupos = {n: liga for liga, ns in eqs.items() for n in ns}
    return pd.DataFrame(linhas), grupos


def test_forca_da_liga_recuperada():
    df, grupos = duas_ligas()
    ate = df["data"].max() + pd.Timedelta(days=1)
    mod = ajustar(df, "europa", ate, params={**config.MODELO_EUROPA, "xi": 0.0}, grupos=grupos)
    assert mod.convergiu
    dif = mod.forca_grupo["forte"] - mod.forca_grupo["fraca"]
    assert 0.5 < dif < 1.1, dif
    # a melhor equipa da liga fraca é pior do que a equipa média da liga forte
    t = mod.taxas("F5", "W0", neutro=True)
    assert t["l1"] + t["l2"] > t["m1"] + t["m2"]


def test_sem_ligas_subestima_o_desnivel():
    """Sem força por liga, a penalização puxa as duas ligas para a mesma média."""
    df, grupos = duas_ligas()
    ate = df["data"].max() + pd.Timedelta(days=1)
    com = ajustar(df, "europa", ate, params={**config.MODELO_EUROPA, "xi": 0.0}, grupos=grupos)
    sem = ajustar(df, "europa", ate, params={**config.MODELO_EUROPA, "xi": 0.0})

    def gap(m):
        f = dict(zip(m.equipas, m.A + m.D))
        return np.mean([f[n] for n in f if n.startswith("F")]) - np.mean([f[n] for n in f if n.startswith("W")])
    assert gap(com) > gap(sem)


def test_campo_neutro_sem_vantagem():
    df, grupos = duas_ligas()
    mod = ajustar(df, "europa", df["data"].max() + pd.Timedelta(days=1), params=config.MODELO_EUROPA, grupos=grupos)
    casa, neutro = mod.taxas("F1", "F2"), mod.taxas("F1", "F2", neutro=True)
    assert casa["l1"] > neutro["l1"] and abs(casa["m1"] - neutro["m1"]) < 1e-12


def test_fases_e_nomes():
    assert europa.fase("League Stage - 6") == "Fase de liga"
    assert europa.fase("Round of 16") == "Oitavos de final"
    assert europa.fase("Regular Season - 13") is None
    assert europa.neutro("Final") and not europa.neutro("Semi-finals")
    assert europa.cod_epoca(2026) == "2627"
    jogos = pd.DataFrame({"casa_id": [1, 3], "fora_id": [2, 4], "casa_ext": ["Arsenal", "Nacional"],
                          "fora_ext": ["Arsenal", "Porto"]})
    nomes = europa._nomes(jogos, {1: "England"})
    assert nomes[1] == "Arsenal" and nomes[2] == "Arsenal (#2)" and nomes[3] == "Nacional"
