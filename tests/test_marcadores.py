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


def test_nomes_sem_entidades_html():
    assert jogadores.nome_limpo("M. O&apos;Riley") == "M. O'Riley"
    assert jogadores.nome_limpo("N&#39;Golo Kanté ") == "N'Golo Kanté"
    assert jogadores.nome_limpo(None) is None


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


def test_ligas_nacionais_dos_clubes_europeus(tmp_path, monkeypatch):
    """Campeonatos fora das 9 ligas: só os que têm estatísticas de jogadores; as 9 têm prioridade."""
    from pipeline import cache as cache_mod
    monkeypatch.setenv("API_FOOTBALL_KEY", "chave-de-teste")
    monkeypatch.setitem(cache_mod.RITMO, "v3.football.api-sports.io", 0.0)
    c = Cache(tmp_path / "c.sqlite")

    def get(url, **k):
        if "/leagues?season=" in url:
            return Resp({"errors": [], "response": [
                {"league": {"id": 119}, "seasons": [{"year": 2026, "coverage": {"players": True}}]},
                {"league": {"id": 999}, "seasons": [{"year": 2026, "coverage": {"players": False}}]}]})
        lid, pg = int(url.split("league=")[1].split("&")[0]), int(url.split("page=")[1])
        eq = 1 if lid == 94 else 7
        jog = [{"player": {"id": lid * 100 + pg * 10 + i, "name": f"P{pg}{i}"},
                "statistics": [{"league": {"id": lid}, "team": {"id": eq, "name": f"E{eq}"},
                                "games": {"position": "Attacker", "appearences": 5, "lineups": 5, "minutes": 450},
                                "goals": {"total": 2}, "penalty": {"scored": 0}, "shots": {"on": 4}}]}
               for i in range(2)]
        return Resp({"errors": [], "paging": {"current": pg, "total": 2}, "response": jog})

    monkeypatch.setattr(c.sessao, "get", get)
    monkeypatch.setattr(jogadores, "MIN_JOGADORES_EQUIPA", 4)
    ctx = jogadores.Contexto(c, 2026, jogadores.Orcamento(100), {"P1": 94})
    novas = ctx.adicionar_ligas({"L119": {"nome": "Superliga", "pais": "Denmark"},
                                 "L999": {"nome": "Sem dados", "pais": "X"}, "L94": {"nome": "Liga Portugal", "pais": "Portugal"}})
    assert novas == ["L119"] and "L119" in ctx.completas
    assert ctx.equipa_liga[7] == "L119" and ctx.equipa_liga[1] == "P1"
    assert ctx.nomes_ligas["L119"] == "Superliga (Denmark)" and len(ctx.df[ctx.df["liga"] == "L119"]) == 4
    # cobertura parcial: equipa com menos jogadores do que o mínimo fica sem marcadores
    monkeypatch.setattr(jogadores, "MIN_JOGADORES_EQUIPA", 5)
    ctx2 = jogadores.Contexto(c, 2026, jogadores.Orcamento(0), {"P1": 94})
    ctx2.adicionar_ligas({"L119": {"nome": "Superliga", "pais": "Denmark"}})
    assert 7 not in ctx2.equipa_liga and ctx2.equipa_liga[1] == "P1"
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
    assert all(len(x) == 4 and 0.05 <= x[3] <= 1 for x in reg["marcadores"]["casa"])   # [id, λ1, λ2, presença]
    assert math.isclose(m["p00"][0] * m["p00"][1], m["primeiro_outros"]["sem_golos"], rel_tol=1e-3)


def test_ajuste_por_ausencias():
    j = jogo_exemplo({100: ("fora", "lesão"), 101: ("duvida", "lesão")})
    jog = {"casa": j["casa"]["jogadores"], "fora": j["fora"]["jogadores"]}
    x = marcadores.fracao_ausente(jog["casa"])
    pesos = {p["id"]: p["peso"] for p in jog["casa"]}
    assert x == pytest.approx(pesos[100] / sum(pesos.values()))      # a dúvida não conta
    assert marcadores.fracao_ausente(jog["fora"]) == 0
    t0 = {"l1": 0.7, "l2": 0.9, "m1": 0.5, "m2": 0.7, "rho1": 0.0, "rho2": 0.0}
    t, info = marcadores.ajustar_por_ausencias(t0, jog, -0.185, 0.15)
    f = math.exp(-0.185 * x)
    assert t["l1"] == pytest.approx(0.7 * f) and t["l2"] == pytest.approx(0.9 * f)
    assert t["m1"] == 0.5 and info["fora"]["ajuste"] == 0 and info["casa"]["ausentes"] == 1
    # limite: nunca mais do que e^(±0,15)
    t, _ = marcadores.ajustar_por_ausencias(t0, jog, -50.0, 0.15)
    assert t["l1"] == pytest.approx(0.7 * math.exp(-0.15))


def test_prever_ajusta_pelas_ausencias(monkeypatch):
    from tests.test_modelo import liga_simulada
    from pipeline.modelo import ajustar
    from pipeline.prever import prever
    df, eqs = liga_simulada()
    mod = ajustar(df, "P1", df["data"].max() + pd.Timedelta(days=1))
    d = df["data"].max() + pd.Timedelta(days=3)
    j = jogo_exemplo({100: ("fora", "lesão")})
    jog = {"casa": j["casa"]["jogadores"], "fora": j["fora"]["jogadores"], "ausencias": [], "notas": [],
           "fonte_ausencias": "API-Football (lista de lesões e castigos)"}
    _, sem, _ = prever(mod, "P1", eqs[0], eqs[1], d)
    _, det, reg = prever(mod, "P1", eqs[0], eqs[1], d, jogadores=jog)
    assert det["esperados"]["jogo"][0] < sem["esperados"]["jogo"][0]            # casa sem o melhor marcador
    assert det["esperados"]["jogo"][1] == pytest.approx(sem["esperados"]["jogo"][1], abs=1e-3)
    assert det["marcadores"]["ajuste_equipa"]["casa"]["ajuste"] < 0 and reg["ausencias"]["casa"][1] < 0
    # sem lista oficial (só marcações à mão) ou fora das 8 ligas: nada muda
    _, det2, _ = prever(mod, "P1", eqs[0], eqs[1], d, jogadores={**jog, "fonte_ausencias": None})
    assert det2["esperados"]["jogo"] == sem["esperados"]["jogo"]
    monkeypatch.setattr(config, "AUSENCIAS", None)
    _, det3, reg3 = prever(mod, "P1", eqs[0], eqs[1], d, jogadores=jog)
    assert det3["esperados"]["jogo"] == sem["esperados"]["jogo"] and "ausencias" not in reg3


def test_se_jogar():
    df = equipa(1)
    df.loc[df["jogador_id"] == 100, "jogos"] = 5          # entrou em metade dos jogos
    eqs = {"casa": {"lam": [0.7, 0.9], "jogadores": marcadores.lista_equipa(marcadores.pesos_equipa(df, 1), {})},
           "fora": jogo_exemplo()["fora"]}
    c = marcadores.calcular(eqs, (0.3, 0.25), 0.03)
    pres = {j["id"]: j["pres"] for j in eqs["casa"]["jogadores"]}
    for j in c["casa"]:
        assert j["se_jogar"] >= j["jogo"] - 1e-12
        assert 1 - j["se_jogar"] == pytest.approx((1 - j["jogo"]) ** (1 / pres[j["id"]]))
    j = next(x for x in c["casa"] if x["id"] == 100)
    assert j["se_jogar"] > j["jogo"]
    assert pres[100] < pres[101] <= 1


def test_eventos_guardam_jogadores():
    f = {"fixture": {"id": 1, "date": "2026-09-01T19:00:00+00:00", "status": {"short": "FT"}},
         "teams": {"home": {"id": 10}, "away": {"id": 20}},
         "events": [{"type": "Goal", "detail": "Normal Goal", "player": {"id": 7}, "team": {"id": 10}, "time": {"elapsed": 30}}],
         "players": [{"team": {"id": 10}, "players": [
             {"player": {"id": 7}, "statistics": [{"games": {"minutes": 90, "position": "F"}, "shots": {"on": 3}}]},
             {"player": {"id": 8}, "statistics": [{"games": {"minutes": None, "position": "M"}, "shots": {"on": None}}]}]}]}
    e = af._eventos(f)
    assert e["jogadores"] == {"7": [10, 90, 3, "F"]}          # quem não entrou não aparece
    assert e["golos"] == [[7, 10, 30, "N"]]


def test_avaliar_marcadores():
    from pipeline.avaliar import avaliar_marcadores
    reg = {"liga": "P1", "casa": "A", "fora": "B", "data": "2026-09-01T20:00:00+01:00", "_final": [2, 1],
           "marcadores": {"casa": [[7, 0.2, 0.3, 1.0], [8, 0.1, 0.1, 0.5]], "fora": [[9, 0.1, 0.2]]}}
    ev = {555: {"tem_eventos": True, "golos": [[7, 10, 12.0, "N"], [7, 10, 80.0, "P"], [3, 20, 50.0, "A"],
                                               [9, 20, 105.0, "N"]],            # prolongamento: não conta
                "jogadores": {"7": [10, 90, 3, "F"], "9": [20, 90, 1, "F"]}}}
    m = avaliar_marcadores([reg], lambda ids: {i: ev[i] for i in ids if i in ev},
                           {("P1", "A", "B", pd.Timestamp("2026-09-01").date()): 555})
    assert m["jogos"] == 1 and m["jogador_jogo"] == 3
    assert m["marcadores_reais"] == 1                    # só o 7 (autogolo e prolongamento não contam)
    assert m["1p"]["observado"] == pytest.approx(1 / 3, abs=1e-4)
    assert m["se_jogar"]["n"] == 1                       # só quem jogou e tem presença registada (o 7)
    assert m["golos_jogadores"] == 2 and m["golos_fora_da_lista"] == 0
    ev[555]["golos"] = ev[555]["golos"][:1]              # eventos incompletos: não se avalia
    assert avaliar_marcadores([reg], lambda ids: ev, {("P1", "A", "B", pd.Timestamp("2026-09-01").date()): 555})["jogos"] == 0
    assert avaliar_marcadores([reg], lambda ids: ev, {}) is None   # sem id do jogo


def test_backtest_cartoes_igual_a_castigos():
    from pipeline.backtest_marcadores import Cartoes
    ep = _ep([(1, "TERMINADO", 10, 20), (2, "TERMINADO", 20, 10), (3, "TERMINADO", 10, 20),
              (4, "TERMINADO", 20, 10), (5, "TERMINADO", 10, 20), (6, "AGENDADO", 20, 10)])
    ev = {i: {"casa_id": c, "fora_id": f, "cartoes": [[7, 10, "Y"]], "golos": [], "tem_eventos": True}
          for i, c, f in ((1, 10, 20), (2, 20, 10), (3, 10, 20), (4, 20, 10), (5, 10, 20))}
    ev[5]["cartoes"] += [[9, 20, "R"], [11, 20, "Y"], [11, 20, "YR"]]
    cart = Cartoes(jogadores.REGRAS_CASTIGO["P1"])
    for i in range(1, 6):
        cart.juntar(ev[i])
    ref = jogadores.castigos(ep, ev, jogadores.REGRAS_CASTIGO["P1"])
    assert {e: set(v) for e, v in ref.items()} == cart.proximo
