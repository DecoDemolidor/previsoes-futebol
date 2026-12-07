"""Fatores de contexto, historial europeu, estatísticas P3 e auto-recalibração. Dados fictícios."""
import json
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from pipeline import config, estatisticas, fatores, historial, recalibrar


def _jogo(d, c, f, gc, gf):
    return {"data": pd.Timestamp(d, tz=config.FUSO), "casa": c, "fora": f, "golos_casa": gc, "golos_fora": gf,
            "int_casa": 0, "int_fora": 0, "epoca": "2627"}


def test_motivacao_ultimas_jornadas():
    # liga de 8 equipas (14 jornadas), 1 descida + play-off: tabela com pontos conhecidos
    eqs = [f"E{i}" for i in range(8)]
    t = pd.DataFrame({"pts": [30, 29, 20, 18, 17, 10, 9, 8], "j": [12] * 8, "dg": 0, "gm": 0}, index=eqs)
    fatores.CLASSIFICACAO["XX"] = (3, 2)
    m = fatores.motivacao(t, "E0", "XX")
    assert m["luta_cima"] == 1 and m["jornadas_restantes"] == 2
    assert fatores.motivacao(t, "E6", "XX")["luta_descida"] == 1
    t2 = t.assign(j=[1] * 8)          # faltam 13 jornadas (> 12): nada conta
    assert all(fatores.motivacao(t2, e, "XX")[k] == 0 for e in eqs for k in ("luta_cima", "luta_descida", "sem_objetivos"))
    # última jornada: a 10 pontos da Europa e a 17 da descida → sem objetivos; a 1 do título → luta
    t3 = pd.DataFrame({"pts": [40, 39, 30, 20, 19, 18, 3, 2], "j": [13] * 8, "dg": 0, "gm": 0}, index=eqs)
    assert fatores.motivacao(t3, "E3", "XX")["sem_objetivos"] == 1
    m1 = fatores.motivacao(t3, "E1", "XX")
    assert m1["luta_cima"] == 1 and m1["sem_objetivos"] == 0 and m1["pontos"] == 39 and m1["posicao"] == 2
    del fatores.CLASSIFICACAO["XX"]


def test_tabela_e_motivacao_epoca():
    eqs = ["A", "B", "C", "D"]
    jogos = pd.DataFrame([_jogo("2026-08-01 16:00", "A", "B", 2, 0), _jogo("2026-08-01 18:00", "C", "D", 1, 1),
                          _jogo("2026-08-08 16:00", "B", "C", 0, 3), _jogo("2026-08-08 18:00", "D", "A", None, None)])
    t = fatores._tabela(jogos.iloc[:3], eqs)
    assert list(t.index[:2]) == ["C", "A"] and t.loc["C", "pts"] == 4 and t.loc["B", "j"] == 2
    m = fatores.motivacao_epoca(jogos, "XX")
    # a classificação usada é a de ANTES do dia do jogo: na 1.ª jornada ninguém tem pontos
    assert m[0][0]["pontos"] is None or m[0][0]["pontos"] == 0
    assert set(m) == {0, 1, 2, 3}


def test_agenda_descanso_e_europa():
    ag = fatores.Agenda.__new__(fatores.Agenda)
    ag.datas, ag.por_id, ag.agendados = {}, {}, {}
    k = ("E0", "A")
    for d, tipo in (("2026-11-01 16:00", "liga"), ("2026-11-05 20:00", "europa"), ("2026-11-08 16:00", "liga"),
                    ("2026-11-11 20:00", "europa")):
        ag._add(k, pd.Timestamp(d, tz=config.FUSO), tipo)
    f = ag.fatores(k, pd.Timestamp("2026-11-08 16:00", tz=config.FUSO))
    assert f["descanso_curto"] == 1 and f["europa_antes"] == 1 and f["europa_depois"] == 1
    assert f["dias_descanso"] == pytest.approx(2.8, abs=0.05)
    f = ag.fatores(k, pd.Timestamp("2026-11-01 16:00", tz=config.FUSO))
    assert f["descanso_curto"] == 0 and f["dias_descanso"] is None
    assert ag.fatores(("E0", "?"), pd.Timestamp("2026-11-01", tz=config.FUSO))["descanso_curto"] == 0
    # data provisória da API (domingo 16:00) substituída pela data certa do calendário (segunda 20:00)
    prov, certa = pd.Timestamp("2026-11-15 16:00", tz=config.FUSO), pd.Timestamp("2026-11-16 20:00", tz=config.FUSO)
    ag._add(k, prov, "liga")
    ag.agendados[(k, "B", "casa")] = prov
    assert ag.fatores(k, certa)["dias_descanso"] == pytest.approx(1.2, abs=0.05)   # antes: "1,2 dias"
    ag.confirmar("E0", "A", "B", certa)
    datas = [d for d, _ in ag.datas[k]]
    assert prov not in datas and certa in datas
    assert ag.fatores(k, certa)["dias_descanso"] == pytest.approx(5.0, abs=0.05)


def test_ajuste_limitado_e_coerente():
    t = {"l1": 0.6, "m1": 0.5, "l2": 0.8, "m2": 0.6, "rho1": -0.05, "rho2": -0.03}
    ef = {"nomes": ["descanso_curto"], "ataque": {"descanso_curto": -0.5}, "defesa": {"descanso_curto": 0.5}}
    novo, info = fatores.ajustar_taxas(t, {"descanso_curto": 1}, {"descanso_curto": 0}, ef)
    # o ajuste nunca passa ±MAX_AJUSTE (em log)
    assert novo["l1"] / t["l1"] == pytest.approx(np.exp(-fatores.MAX_AJUSTE))
    assert novo["m1"] / t["m1"] == pytest.approx(np.exp(fatores.MAX_AJUSTE))
    assert novo["rho1"] == t["rho1"] and info["efeitos"]
    igual, info = fatores.ajustar_taxas(t, {}, {}, ef)
    assert igual == t and not info["efeitos"]


def test_historial_conta_epocas():
    linhas = []
    for ano in range(2015, 2025):
        linhas.append({"comp": "CL", "ano": ano, "ronda": "Group Stage - 1", "casa_id": 1, "fora_id": 2})
    linhas.append({"comp": "CL", "ano": 2020, "ronda": "Round of 16", "casa_id": 1, "fora_id": 3})
    linhas.append({"comp": "EL", "ano": 2023, "ronda": "Group Stage - 2", "casa_id": 4, "fora_id": 5})
    linhas.append({"comp": "CL", "ano": 2024, "ronda": "2nd Qualifying Round", "casa_id": 6, "fora_id": 7})
    h = historial.Historial(pd.DataFrame(linhas))
    assert h.de(1, 2025)["epocas_cl"] == 10 and h.de(1, 2025)["epocas_cl_elim"] == 1
    assert h.de(4, 2025)["epocas_cl"] == 0 and h.de(4, 2025)["epocas_europa"] == 1
    assert h.de(6, 2025)["epocas_europa"] == 0          # pré-eliminatórias não contam
    assert h.de(1, 2016)["epocas_cl"] == 1              # só as épocas ANTERIORES


def test_estatisticas_modelo_e_mercados():
    rng = np.random.default_rng(3)
    linhas = []
    eqs = [f"T{i}" for i in range(10)]
    dia = pd.Timestamp("2025-08-01", tz=config.FUSO)
    for rep in range(3):
        for a in eqs:
            for b in eqs:
                if a != b:
                    dia += pd.Timedelta(hours=10)
                    linhas.append({"data": dia, "casa": a, "fora": b, "epoca": "2526",
                                   "remates_casa": rng.poisson(14 if a == "T0" else 11), "remates_fora": rng.poisson(10),
                                   "rb_casa": rng.poisson(4), "rb_fora": rng.poisson(3.5),
                                   "amarelos_casa": rng.poisson(1.8), "amarelos_fora": rng.poisson(2.1),
                                   "verm_casa": 0, "verm_fora": rng.binomial(1, 0.05)})
    h = estatisticas.preparar(pd.DataFrame(linhas))
    for stat in estatisticas.ESTATS:
        m = estatisticas.ajustar(h, "XX", dia + pd.Timedelta(days=1), stat)
        M = estatisticas.matriz(m, "T0", "T1", stat)
        assert M.sum() == pytest.approx(1.0, abs=1e-9)
        for mk in estatisticas.mercados(M, "T0", "T1", stat):
            ps = [p for _, p in mk["opcoes"]]
            assert all(0 <= p <= 1 for p in ps) and sum(ps) == pytest.approx(1, abs=1e-4)
    m = estatisticas.ajustar(h, "XX", dia + pd.Timedelta(days=1), "remates")
    assert m.medias("T0", "T5")[0] > m.medias("T3", "T5")[0]   # T0 remata mais


def test_prever_com_contexto():
    from pipeline.modelo import ajustar
    from pipeline.prever import prever
    from tests.test_modelo import liga_simulada
    df, _ = liga_simulada(seed=2, epocas=2)
    mod = ajustar(df, "P1", df["data"].max() + pd.Timedelta(days=1))
    casa, fora = mod.equipas[0], mod.equipas[1]
    data = df["data"].max() + pd.Timedelta(days=3)
    _, d0, _ = prever(mod, "P1", casa, fora, data)
    ef = {"nomes": ["luta_descida"], "ataque": {"luta_descida": 0.08}, "defesa": {"luta_descida": -0.05}}
    ctx = {"tipo": "liga", "fc": {"luta_descida": 1}, "ff": {}, "ef": ef, "chave_casa": f"P1|{casa}",
           "casa": {"posicao": 17}, "fora": {"posicao": 3}, "fator_casa_liga": [0.2, 0.1], "notas": []}
    _, d1, reg = prever(mod, "P1", casa, fora, data, contexto=ctx)
    c = d1["contexto"]
    assert c["ajuste"]["casa"] == pytest.approx(np.expm1(0.08), abs=1e-4)
    assert c["ajuste"]["fora"] == pytest.approx(np.expm1(-0.05), abs=1e-4)
    assert d1["esperados"]["jogo"][0] == pytest.approx(d0["esperados"]["jogo"][0] * np.exp(0.08), abs=0.002)
    assert c["esperados_sem_ajuste"][0] == pytest.approx(d0["esperados"]["jogo"][0], abs=0.002)
    assert reg["contexto"]["efeitos"] == [["casa", "luta_descida"]]
    # as probabilidades continuam coerentes e a casa fica mais favorita
    p0 = next(m for m in d0["mercados"] if m["id"] == "1x2" and m["escopo"] == "jogo")["opcoes"][0][1]
    p1 = next(m for m in d1["mercados"] if m["id"] == "1x2" and m["escopo"] == "jogo")["opcoes"][0][1]
    assert p1 > p0
    # sem fatores ativos: nada muda (só informação)
    _, d2, _ = prever(mod, "P1", casa, fora, data, contexto={**ctx, "ef": {"nomes": []}})
    assert d2["esperados"] == d0["esperados"] and d2["contexto"]["efeitos"] == []


def test_mudanca_de_epoca(monkeypatch):
    """1 de julho: a época nova ainda não tem ficheiro (404) nem jogos. Tudo tem de continuar a
    funcionar com as épocas anteriores; uma equipa promovida usa a força típica de uma promovida."""
    from pipeline.fontes import fdcouk
    from pipeline.modelo import ajustar, equipas_novas
    from pipeline.prever import prever
    from tests.test_modelo import liga_simulada
    df, eqs = liga_simulada(seed=4, epocas=3)          # épocas 2223, 2324, 2425
    por_epoca = {e: g for e, g in df.groupby("epoca")}
    monkeypatch.setattr(fdcouk, "epoca", lambda cache, liga, e, atual: (por_epoca.get(e), False))
    nova = "2526"                                        # ficheiro ainda inexistente
    hist, desat = fdcouk.historico(None, "P1", config.epocas_ate(nova, config.EPOCAS_TREINO), nova)
    assert len(hist) == len(df) and not desat
    assert equipas_novas(hist, nova) == set()
    ate = hist["data"].max() + pd.Timedelta(days=60)
    mod = ajustar(hist, "P1", ate)
    _, d, _ = prever(mod, "P1", "Promovida FC", eqs[0], ate + pd.Timedelta(days=40))
    assert any("promovida" in a for a in d["avisos"])
    p = next(m for m in d["mercados"] if m["id"] == "1x2" and m["escopo"] == "jogo")["opcoes"]
    assert abs(sum(x[1] for x in p) - 1) < 1e-4 and p[2][1] > p[0][1]   # a equipa forte, de fora, é favorita
    # classificação da época nova: ninguém jogou → nenhum fator da tabela
    t = fatores._tabela(hist.iloc[0:0], set(eqs) | {"Promovida FC"})
    assert (t["pts"] == 0).all()
    assert all(fatores.motivacao(t, e, "P1")[k] == 0 for e in t.index for k in ("luta_descida", "luta_cima", "sem_objetivos"))


def test_calendario_com_fonte_em_baixo():
    """Falha simulada do fixtures.csv no GitHub (2026-12-07): a tabela vazia da fonte em baixo
    tirava o tipo de data à coluna e a atualização parava. Agora é ignorada."""
    from pipeline.atualizar import juntar_calendarios
    t = pd.Timestamp("2026-12-08 20:00", tz=config.FUSO)
    api = pd.DataFrame({"liga": ["P1", "P1"], "casa": ["A", "C"], "fora": ["B", "D"], "data": [t, t + pd.Timedelta(days=30)],
                        "origem": "api"})
    em_baixo = pd.DataFrame(columns=["liga", "casa", "fora", "data"]).assign(origem="fixtures")
    cal = juntar_calendarios([api, em_baixo], t - pd.Timedelta(days=1), t + pd.Timedelta(days=7))
    assert list(cal["casa"]) == ["A"] and cal["dia"].iloc[0] == t.date()
    # a mesma fonte noutra ordem e repetida: fica a primeira (prioridade)
    fx = api.iloc[:1].assign(origem="fixtures", data=t + pd.Timedelta(hours=1))
    cal = juntar_calendarios([api, fx], t - pd.Timedelta(days=1), t + pd.Timedelta(days=7))
    assert len(cal) == 1 and cal["origem"].iloc[0] == "api"
    # todas em baixo: calendário vazio mas utilizável
    vazio = juntar_calendarios([em_baixo], t, t + pd.Timedelta(days=7))
    assert vazio.empty and str(vazio["data"].dtype).startswith("datetime64")
    assert vazio[vazio["liga"] == "P1"].empty


def test_recalibracao(tmp_path, monkeypatch):
    from tests.test_modelo import liga_simulada
    monkeypatch.setattr(config, "PASTA_ESTADO", tmp_path)
    df, _ = liga_simulada(seed=5, epocas=3)
    agora = df["data"].max().to_pydatetime() + pd.Timedelta(days=1)
    # poucos jogos avaliados: não mexe
    assert recalibrar.verificar({"n_jogos": 20}, agora)[0] is False
    aval = {"n_jogos": 400, "mercados": {"1x2_jogo": {"log_loss": 0.99, "erro_calibracao": 0.09},
                                         "ou2.5_jogo": {"log_loss": 0.68, "erro_calibracao": 0.02}}}
    precisa, motivo = recalibrar.verificar(aval, agora)
    assert precisa and "calibração" in motivo
    e = recalibrar.recalibrar({"P1": df}, agora, motivo)
    h = json.loads((tmp_path / "recalibracoes.json").read_text(encoding="utf-8"))
    assert h[-1]["motivo"] == motivo and e["jogos_janela"] > 0
    if e["mudou"]:
        assert recalibrar.parametros_ativos()["esticar"] == e["melhor"]["esticar"]
        assert e["ll_melhor"] <= e["ll_antes"] - recalibrar.MELHORIA_MIN
    else:
        assert recalibrar.parametros_ativos() == {}
    # logo a seguir não volta a correr (intervalo mínimo)
    assert recalibrar.verificar(aval, agora)[0] is False
