"""Marcadores, lesões e castigos (fase 7). Dados fictícios, só para teste."""
import json
import math

import pandas as pd
import pytest

from pipeline import config, jogadores, marcadores
from pipeline.cache import Cache
from pipeline.fontes import apifootball as af


def equipa(eid, n=14, golos=None, minutos=None):
    golos = golos or [8, 5, 3, 2, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0][:n]
    minutos = minutos or [900, 850, 800, 900, 900, 700, 900, 900, 600, 400, 300, 200, 100, 900][:n]
    pos = ["Attacker", "Attacker", "Midfielder", "Midfielder", "Midfielder", "Attacker", "Defender",
           "Defender", "Defender", "Midfielder", "Attacker", "Defender", "Midfielder", "Goalkeeper"][:n]
    return pd.DataFrame({"liga": "XX", "jogador_id": [eid * 100 + i for i in range(n)],
                         "nome": [f"J{eid}-{i}" for i in range(n)], "equipa_id": eid, "equipa": f"E{eid}",
                         "posicao": pos, "jogos": 10, "titular": 9, "minutos": minutos, "golos": golos,
                         "penaltis": 0, "remates_baliza": [g * 3 for g in golos]})


def jogo_exemplo(aus=None):
    df = pd.concat([equipa(1), equipa(2)], ignore_index=True)
    eqs = {}
    for lado, e, lam in (("casa", 1, [0.7, 0.9]), ("fora", 2, [0.5, 0.7])):
        p = marcadores.pesos_equipa(df, e)
        eqs[lado] = {"lam": lam, "jogadores": marcadores.lista_equipa(p, aus or {})}
    return eqs


def test_soma_dos_jogadores_igual_a_equipa():
    eqs = jogo_exemplo()
    c = marcadores.calcular(eqs, (0.3, 0.25), 0.03)
    for lado in ("casa", "fora"):
        for h, k in ((0, "l1"), (1, "l2")):
            assert sum(j[k] for j in c[lado]) == pytest.approx(eqs[lado]["lam"][h] * 0.97)
    # primeiro marcador (todos) + autogolo + sem golos = 100 %
    tot = sum(j["primeiro"] for l in ("casa", "fora") for j in c[l]) + sum(c["primeiro_outros"].values())
    assert tot == pytest.approx(1.0)
    for l in ("casa", "fora"):
        for j in c[l]:
            assert 0 <= j["mais2"] <= j["jogo"] <= 1
            assert j["jogo"] >= max(j["p1"], j["p2"])
            assert 1 - j["jogo"] == pytest.approx((1 - j["p1"]) * (1 - j["p2"]))


def test_ausente_fica_com_zero_e_redistribui():
    base = marcadores.calcular(jogo_exemplo(), (0.3, 0.25), 0.03)
    melhor = 100   # o melhor marcador da equipa 1
    for modo in ("api", "manual"):
        if modo == "api":
            c = marcadores.calcular(jogo_exemplo({melhor: ("fora", "lesão")}), (0.3, 0.25), 0.03)
        else:
            c = marcadores.calcular(jogo_exemplo(), (0.3, 0.25), 0.03, fora_manual={melhor})
        j = next(x for x in c["casa"] if x["id"] == melhor)
        assert j["jogo"] == 0 and j["primeiro"] == 0
        assert sum(x["l1"] + x["l2"] for x in c["casa"]) == pytest.approx(1.6 * 0.97)   # redistribuído
        outro = next(x for x in c["casa"] if x["id"] == 101)
        outro0 = next(x for x in base["casa"] if x["id"] == 101)
        assert outro["jogo"] > outro0["jogo"]
    # "dúvida" não tira o jogador
    c = marcadores.calcular(jogo_exemplo({melhor: ("duvida", "lesão")}), (0.3, 0.25), 0.03)
    assert next(x for x in c["casa"] if x["id"] == melhor)["jogo"] > 0


def test_pesos_encolhem_e_respeitam_plantel():
    df = equipa(1, golos=[3, 9, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                minutos=[180, 1800, 900, 900, 900, 900, 900, 900, 900, 900, 900, 900, 900, 900])
    p = marcadores.pesos_equipa(df, 1)
    t = dict(zip(p["jogador_id"], p["taxa90"]))
    assert t[100] < 3 / 2          # 3 golos em 2 jogos: encolhido para a média da posição
    assert t[100] > t[102]         # mas ainda acima de um médio sem golos
    q = dict(zip(p["jogador_id"], p["quota"]))
    assert all(0 <= x <= 1 for x in q.values())
    p2 = marcadores.pesos_equipa(df, 1, plantel={101, 102, 103})
    assert set(p2["jogador_id"]) == {101, 102, 103}
    assert marcadores.pesos_equipa(df.assign(minutos=df["minutos"] // 10), 1) is None   # poucos jogos


def _ep(jogos):
    return pd.DataFrame([{"id_ext": i, "data": pd.Timestamp("2026-09-01", tz=config.FUSO) + pd.Timedelta(days=7 * k),
                          "estado": est, "casa_id": c, "fora_id": f} for k, (i, est, c, f) in enumerate(jogos)])


def test_castigos_por_cartoes():
    ep = _ep([(1, "TERMINADO", 10, 20), (2, "TERMINADO", 20, 10), (3, "TERMINADO", 10, 20),
              (4, "TERMINADO", 20, 10), (5, "TERMINADO", 10, 20), (6, "AGENDADO", 20, 10)])
    ev = {i: {"cartoes": [], "golos": [], "tem_eventos": True} for i in range(1, 6)}
    for i in range(1, 6):
        ev[i]["cartoes"].append([7, 10, "Y"])           # jogador 7: 5.º amarelo no último jogo
    for i in range(2, 6):
        ev[i]["cartoes"].append([8, 10, "Y"])           # jogador 8: só 4
    ev[5]["cartoes"] += [[9, 20, "R"], [11, 20, "Y"], [11, 20, "YR"]]
    ev[2]["cartoes"].append([12, 10, "R"])              # expulsão antiga: já cumprida
    c = jogadores.castigos(ep, ev, jogadores.REGRAS_CASTIGO["P1"])
    assert set(c[10]) == {7}
    assert set(c[20]) == {9, 11}
    c = jogadores.castigos(ep, ev, jogadores.REGRAS_CASTIGO["SAU"])   # só expulsões
    assert set(c[10]) == set()


def test_motivos():
    assert jogadores.motivo_pt("Missing Fixture", "Red Card") == ("fora", "castigo (Red Card)")
    assert jogadores.motivo_pt("Missing Fixture", "Hamstring Injury")[1].startswith("lesão")
    assert jogadores.motivo_pt("Questionable", "Knock")[0] == "duvida"


class Resp:
    def __init__(self, corpo):
        self.content = json.dumps(corpo).encode()
        self.status_code = 200

    def raise_for_status(self):
        pass


def test_recolha_gradual_respeita_orcamento(tmp_path, monkeypatch):
    monkeypatch.setenv("API_FOOTBALL_KEY", "chave-de-teste")
    c = Cache(tmp_path / "c.sqlite")
    pedidos = []

    def get(url, **k):
        pedidos.append(url)
        pg = int(url.split("page=")[1])
        jog = [{"player": {"id": pg * 10 + i, "name": f"P{pg}{i}"},
                "statistics": [{"league": {"id": 94}, "team": {"id": 1, "name": "E"},
                                "games": {"position": "Attacker", "appearences": 5, "lineups": 5, "minutes": 450},
                                "goals": {"total": 1}, "penalty": {"scored": 0}, "shots": {"on": 3}}]}
               for i in range(2)]
        return Resp({"errors": [], "paging": {"current": pg, "total": 5}, "response": jog})

    monkeypatch.setattr(c.sessao, "get", get)
    monkeypatch.setattr(af, "IDS", {"P1": 94})
    df, info = jogadores.recolher_ligas(c, 2026, jogadores.Orcamento(3), {"P1": 94})
    assert len(pedidos) == 3 and not info["P1"]["completa"]       # nunca mais do que o orçamento
    assert info["P1"]["paginas"] == 3
    df, info = jogadores.recolher_ligas(c, 2026, jogadores.Orcamento(100), {"P1": 94})
    assert info["P1"]["completa"] and len(df) == 10
    n = len(pedidos)
    jogadores.recolher_ligas(c, 2026, jogadores.Orcamento(100), {"P1": 94})
    assert len(pedidos) == n                                       # tudo recente: nenhum pedido
    df, info = jogadores.recolher_ligas(c, 2026, jogadores.Orcamento(0), {"P1": 94})
    assert info["P1"]["completa"]                                  # sem orçamento usa o que tem
    c.fechar()


def test_prever_com_marcadores():
    from tests.test_modelo import liga_simulada
    from pipeline.modelo import ajustar
    from pipeline.prever import prever
    df, eqs = liga_simulada()
    mod = ajustar(df, "P1", df["data"].max() + pd.Timedelta(days=1))
    j = jogo_exemplo()
    _, det, reg = prever(mod, "P1", eqs[0], eqs[1], df["data"].max() + pd.Timedelta(days=3),
                         jogadores={"casa": j["casa"]["jogadores"], "fora": j["fora"]["jogadores"],
                                    "ausencias": [], "notas": []})
    m = det["marcadores"]
    for lado, i in (("casa", 0), ("fora", 1)):
        assert sum(m["equipas"][lado]["lam"]) == pytest.approx(det["esperados"]["jogo"][i], abs=2e-3)
    tot = sum(x["p"]["primeiro"] for l in ("casa", "fora") for x in m["equipas"][l]["jogadores"])
    assert tot + sum(m["primeiro_outros"].values()) == pytest.approx(1.0, abs=1e-3)
    assert "marcadores" in reg and reg["marcadores"]["casa"]
    assert math.isclose(m["p00"][0] * m["p00"][1], m["primeiro_outros"]["sem_golos"], rel_tol=1e-3)
