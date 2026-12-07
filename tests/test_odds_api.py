"""Odds das casas (API-Football): correspondência com os mercados da app, margem e recolha."""
import time

import pytest

from pipeline import mercados, odds_api


def _aposta(bid, valores):
    return {"id": bid, "values": [{"value": v, "odd": str(o)} for v, o in valores]}


CASA_A = [
    _aposta(1, [("Home", 2.0), ("Draw", 3.4), ("Away", 3.9)]),
    _aposta(5, [("Over 2.5", 1.9), ("Under 2.5", 1.95), ("Over 2.25", 1.8), ("Under 2.25", 2.0), ("Over 3.5", 3.1)]),
    _aposta(12, [("Home/Draw", 1.25), ("Home/Away", 1.35), ("Draw/Away", 1.8)]),
    _aposta(56, [("Home -1.5", 1.9), ("Away +1.5", 1.9), ("Home -2", 2.2), ("Away +2", 1.6)]),
    _aposta(25, [(f"{r}/{s} 2.5", 4.0 + k) for k, (r, s) in enumerate((r, s) for s in ("Over", "Under") for r in ("Home", "Draw", "Away"))]),
    _aposta(49, [("o/yes 2.5", 2.2), ("u/yes 2.5", 6.0), ("o/no 2.5", 4.5), ("u/no 2.5", 2.4)]),
    _aposta(8, [("Yes", 1.8)]),                      # incompleto: fica de fora
]
CASA_B = [_aposta(1, [("Home", 2.1), ("Draw", 3.3), ("Away", 3.7)])]


def test_correspondencia_dos_mercados():
    m = odds_api.mercados_casa(CASA_A)
    assert m["1x2|jogo"] == [2.0, 3.4, 3.9]
    assert m["ou2.5|jogo"] == [1.9, 1.95]
    assert "ou2.25|jogo" not in m and "ou3.5|jogo" not in m      # linha asiática e linha incompleta
    assert m["dupla|jogo"] == [1.25, 1.35, 1.8]
    assert m["c_hc-1.5|jogo"] == [1.9, 1.9] and not any(k.startswith("c_hc-2") for k in m)
    assert m["c_1x2_ou2.5|jogo"] == [4.0, 5.0, 6.0, 7.0, 8.0, 9.0]   # 1/X/2 e mais, depois 1/X/2 e menos
    assert m["c_btts_ou2.5|jogo"] == [2.2, 6.0, 4.5, 2.4]           # sim+mais, sim+menos, não+mais, não+menos
    assert "btts|jogo" not in m


def test_resumo_sem_margem_e_media_das_casas():
    r = odds_api.resumir({"update": "2026-12-07T16:00:00+00:00", "bookmakers": [
        {"id": 32, "name": "Betano", "bets": CASA_A}, {"id": 4, "name": "Pinnacle", "bets": CASA_B}]})
    d = r["mercados"]["1x2|jogo"]
    assert d["n"] == 2 and d["max"] == [2.1, 3.4, 3.9] and d["betano"] == [2.0, 3.4, 3.9]
    assert sum(d["p"]) == pytest.approx(1, abs=1e-3)
    inv_a = [1 / 2.0, 1 / 3.4, 1 / 3.9]
    inv_b = [1 / 2.1, 1 / 3.3, 1 / 3.7]
    esperado = (inv_a[0] / sum(inv_a) + inv_b[0] / sum(inv_b)) / 2
    assert d["p"][0] == pytest.approx(esperado, abs=1e-4)
    assert sum(r["mercados"]["dupla|jogo"]["p"]) == pytest.approx(2, abs=1e-3)   # dupla hipótese soma 2
    assert r["casas"] == ["Betano", "Pinnacle"]


def test_aplicar_aos_mercados_da_app():
    mat = mercados.matrizes({"l1": 0.6, "m1": 0.5, "l2": 0.8, "m2": 0.6, "rho1": 0.0, "rho2": 0.0})
    lista = mercados.todos(mat, "A", "B")
    r = odds_api.resumir({"bookmakers": [{"name": "Betano", "bets": CASA_A}]})
    reg = odds_api.aplicar(lista, r)
    m1x2 = next(m for m in lista if m["id"] == "1x2" and m["escopo"] == "jogo")
    assert m1x2["mercado"]["betano"] == [2.0, 3.4, 3.9]
    assert set(reg) >= {"1x2_jogo", "ou2.5_jogo", "dupla_jogo"} and len(reg["1x2_jogo"]) == 3
    assert not any("mercado" in m for m in lista if m["escopo"] == "1p")
    assert odds_api.aplicar(lista, None) == {}


def test_recolha_usa_leitura_recente_e_respeita_poupar(monkeypatch, tmp_path):
    from pipeline import config
    from pipeline.cache import Cache
    from pipeline.fontes import apifootball as af
    pedidos = []

    def falso(cache, url, idade, guardar=True):
        pedidos.append(url)
        return {"response": [{"update": "x", "bookmakers": [{"name": "Betano", "bets": CASA_B}]}]}, False
    monkeypatch.setattr(af, "pedir", falso)
    monkeypatch.setattr(af, "chave", lambda: "teste")
    monkeypatch.setattr(af, "restantes", lambda cache: 100000)
    monkeypatch.setattr(config, "POUPAR", False)
    c = Cache(tmp_path / "c.sqlite")
    o, info = odds_api.recolher(c, [11, 12])
    assert len(pedidos) == 2 and info["com_odds"] == 2 and o[11]["mercados"]["1x2|jogo"]["n"] == 1
    o, info = odds_api.recolher(c, [11, 12, 13])          # leituras com menos de 2 h: só pede a nova
    assert len(pedidos) == 3 and info["pedidos"] == 1
    c.db.execute("UPDATE odds SET obtido_em=? WHERE id=11", (time.time() - odds_api.IDADE - 1,))
    monkeypatch.setattr(config, "POUPAR", True)            # a poupar: nenhum pedido, usa o guardado
    o, info = odds_api.recolher(c, [11, 12, 13])
    assert len(pedidos) == 3 and info["com_odds"] == 3
    monkeypatch.setattr(config, "POUPAR", False)
    monkeypatch.setattr(af, "restantes", lambda cache: 1000)   # quota baixa: não pede
    o, info = odds_api.recolher(c, [11])
    assert len(pedidos) == 3 and "quota" in info["erro"]
    c.fechar()
