"""Coerência matemática dos mercados (dados fictícios, só para teste)."""
import numpy as np
import pytest

from pipeline import mercados

CASOS = [
    {"l1": 0.6, "m1": 0.45, "l2": 0.85, "m2": 0.6, "rho1": -0.05, "rho2": -0.08},
    {"l1": 1.4, "m1": 0.2, "l2": 1.9, "m2": 0.3, "rho1": 0.03, "rho2": -0.02},
    {"l1": 0.3, "m1": 0.9, "l2": 0.4, "m2": 1.2, "rho1": 0.0, "rho2": 0.1},
]


@pytest.fixture(params=CASOS)
def mats(request):
    return request.param, mercados.matrizes(request.param)


def test_matrizes_somam_1(mats):
    _, m = mats
    for M in m.values():
        assert abs(M.sum() - 1) < 1e-9
        assert (M >= 0).all()


def test_jogo_e_soma_das_partes(mats):
    t, m = mats
    e1, e2, ej = (mercados.esperados(m[k]) for k in ("1p", "2p", "jogo"))
    assert ej[0] == pytest.approx(e1[0] + e2[0], abs=1e-6)
    assert ej[1] == pytest.approx(e1[1] + e2[1], abs=1e-6)
    # 0-0 no jogo = 0-0 nas duas partes
    assert m["jogo"][0, 0] == pytest.approx(m["1p"][0, 0] * m["2p"][0, 0], abs=1e-12)
    # mais de 0,5 golos no jogo
    assert mercados.p_total(m["jogo"], 0.5) == pytest.approx(1 - m["1p"][0, 0] * m["2p"][0, 0], abs=1e-12)


def test_mercados_particao_somam_1(mats):
    _, m = mats
    for mk in mercados.todos(m, "Casa", "Fora"):
        ps = [p for _, p in mk["opcoes"]]
        assert all(0 <= p <= 1 for p in ps), mk["id"]
        if mk["particao"]:
            assert sum(ps) == pytest.approx(1, abs=5e-5), (mk["id"], mk["escopo"], sum(ps))


def test_dupla_hipotese_coerente(mats):
    _, m = mats
    todos = mercados.todos(m, "Casa", "Fora")
    for e in mercados.ESCOPOS:
        p1, px, p2 = (p for _, p in next(x for x in todos if x["id"] == "1x2" and x["escopo"] == e)["opcoes"])
        d = dict(next(x for x in todos if x["id"] == "dupla" and x["escopo"] == e)["opcoes"])
        assert d["1X"] == pytest.approx(p1 + px, abs=2e-5)
        assert d["X2"] == pytest.approx(px + p2, abs=2e-5)


def test_htft_coerente_com_partes_e_jogo(mats):
    _, m = mats
    todos = mercados.todos(m, "Casa", "Fora")
    ht = dict(next(x for x in todos if x["id"] == "htft")["opcoes"])
    ft = [p for _, p in next(x for x in todos if x["id"] == "1x2" and x["escopo"] == "jogo")["opcoes"]]
    h1 = [p for _, p in next(x for x in todos if x["id"] == "1x2" and x["escopo"] == "1p")["opcoes"]]
    for i, r in enumerate("1X2"):
        assert sum(ht[f"{a}/{r}"] for a in "1X2") == pytest.approx(ft[i], abs=1e-4)
        assert sum(ht[f"{r}/{b}"] for b in "1X2") == pytest.approx(h1[i], abs=1e-4)


def test_combinacoes_batem_com_mercados_simples(mats):
    _, m = mats
    todos = mercados.todos(m, "Casa", "Fora")
    c = dict(next(x for x in todos if x["id"] == "c_1x2_ou2.5" and x["escopo"] == "jogo")["opcoes"])
    ou = dict(next(x for x in todos if x["id"] == "ou2.5" and x["escopo"] == "jogo")["opcoes"])
    assert sum(c[f"{r} e mais de 2.5"] for r in "1X2") == pytest.approx(ou["Mais de 2.5"], abs=1e-4)


def test_resultado_exato(mats):
    _, m = mats
    for e in mercados.ESCOPOS:
        x = mercados.resultado_exato(m[e])
        assert sum(map(sum, x["matriz"])) + x["outros"] == pytest.approx(1, abs=1e-3)
