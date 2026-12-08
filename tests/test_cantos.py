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


def test_cantos_com_forca_por_liga():
    a, b = liga_cantos(seed=1), liga_cantos(seed=2)
    b = b.assign(casa="B" + b["casa"], fora="B" + b["fora"], cantos_casa=b["cantos_casa"] + 2, cantos_fora=b["cantos_fora"] + 2)
    df = pd.concat([a, b], ignore_index=True)
    grupos = {**{e: "A" for e in set(a["casa"])}, **{e: "B" for e in set(b["casa"])}}
    m = cantos.ajustar_cantos(df, "XX", df["data"].max() + pd.Timedelta(days=1), {"xi": 0.0}, grupos=grupos)
    # a liga B tem mais cantos: a equipa média de B tem média maior do que a de A
    assert sum(m.medias("BE5", "BE6")) > sum(m.medias("E5", "E6")) + 2
    assert m.poucos_dados("Desconhecida") and not m.poucos_dados("E5")


def test_recolha_por_lotes(monkeypatch, tmp_path):
    from pipeline.cache import Cache
    from pipeline.fontes import apifootball as af
    pedidos = []

    def falso(cache, ids):
        pedidos.append(list(ids))
        return {i: {"cantos": (float(i % 7), 3.0),
                    "extra": {"remates": [12.0, 9.0], "remates_baliza": [4.0, 3.0], "cartoes": [2.0, float(i % 3)]}}
                for i in ids}
    monkeypatch.setattr(af, "estat_lote", falso)
    c = Cache(tmp_path / "c.sqlite")
    d = pd.date_range("2025-01-01", periods=50, freq="D", tz=config.FUSO)
    jogos = pd.DataFrame({"id_ext": range(1, 51), "data": d, "estado": ["TERMINADO"] * 45 + ["AGENDADO"] * 5})
    j, info = cantos.recolher_estat(c, jogos, limite=2)
    assert len(pedidos) == 2 and all(len(p) == 20 for p in pedidos) and info["em_falta"] == 5
    assert j["cantos_casa"].notna().sum() == 40 and j["remates_casa"].notna().sum() == 40
    assert j.loc[j["id_ext"] == 50 - 5, "cartoes_fora"].item() == float(45 % 3)
    j, info = cantos.recolher_estat(c, jogos, limite=5)   # só pede o que falta
    assert len(pedidos) == 3 and len(pedidos[-1]) == 5 and info["em_falta"] == 0
    # 0-0 guardado antes da correção dos null: volta a ser pedido (uma vez); depois já não
    c.db.execute("UPDATE estat SET casa=0, fora=0, obtido_em=? WHERE id=7", (cantos.CORRECAO_NULOS - 10,))
    j, info = cantos.recolher_estat(c, jogos, limite=5)
    assert len(pedidos) == 4 and pedidos[-1] == [7]
    j, info = cantos.recolher_estat(c, jogos, limite=5)
    assert len(pedidos) == 4
    # cantos guardados antes de existir a tabela extra: pedidos de novo para ter remates e cartões
    c.db.execute("DELETE FROM extra WHERE id IN (3, 4)")
    j, info = cantos.recolher_estat(c, jogos, limite=5)
    assert pedidos[-1] == [4, 3] and j["remates_casa"].notna().sum() == 45
    c.fechar()


def test_cantos_null_sem_estatisticas():
    """A API usa null para 0 e para "sem dados": só é 0 se o jogo tiver outras estatísticas."""
    from pipeline.fontes import apifootball as af

    def st(c, posse, remates):
        return [{"type": "Corner Kicks", "value": c}, {"type": "Ball Possession", "value": posse},
                {"type": "Total Shots", "value": remates}]
    assert af.cantos_estat(st(None, "60%", 12)) == 0.0
    assert af.cantos_estat(st(5, "40%", 3)) == 5.0
    assert af.cantos_estat(st(None, None, None)) is None       # jogo sem estatísticas: indisponível
    assert af.cantos_estat([]) is None and af.cantos_estat(None) is None
    f = {"fixture": {"id": 1, "date": "2025-07-10T18:00:00+00:00", "status": {"short": "FT"}},
         "teams": {"home": {"id": 10}, "away": {"id": 20}},
         "statistics": [{"team": {"id": 10}, "statistics": st(None, None, None)},
                        {"team": {"id": 20}, "statistics": st(None, None, None)}]}
    assert af._eventos(f)["cantos"] is None
    f["statistics"] = [{"team": {"id": 10}, "statistics": st(7, "70%", 20)}, {"team": {"id": 20}, "statistics": st(None, "30%", 2)}]
    assert af._eventos(f)["cantos"] == [7.0, 0.0]
    assert af._eventos(f)["extra"] == {"remates": [20.0, 2.0]}   # sem remates à baliza/cartões na lista


def test_estatisticas_do_jogo_null():
    """null = 0 se o jogo tiver essa estatística (a outra equipa) ou posse/remates; senão indisponível."""
    from pipeline.fontes import apifootball as af

    def st(cantos, remates, baliza, am, verm, posse="50%"):
        return [{"type": "Corner Kicks", "value": cantos}, {"type": "Total Shots", "value": remates},
                {"type": "Shots on Goal", "value": baliza}, {"type": "Yellow Cards", "value": am},
                {"type": "Red Cards", "value": verm}, {"type": "Ball Possession", "value": posse}]
    e = af.estat_jogo(st(5, 14, 5, 2, None), st(None, 9, None, 3, 1))
    assert e == {"cantos": (5.0, 0.0), "remates": (14.0, 9.0), "remates_baliza": (5.0, 0.0), "cartoes": (2.0, 4.0)}
    # jogo sem posse nem remates, mas com cantos (ex.: 747939, cantos 1 e 7): os cantos contam
    e = af.estat_jogo(st(1, None, None, None, None, None), st(7, None, None, None, None, None))
    assert e["cantos"] == (1.0, 7.0) and e["remates"] is None and e["cartoes"] is None
    # tudo a null: sem cobertura
    assert all(v is None for v in af.estat_jogo(st(None, None, None, None, None, None),
                                                 st(None, None, None, None, None, None)).values())
    assert all(v is None for v in af.estat_jogo([], st(3, 9, 2, 1, 0)).values())
    f = {"fixture": {"id": 1, "date": "2025-07-10T18:00:00+00:00", "status": {"short": "FT"}},
         "teams": {"home": {"id": 10}, "away": {"id": 20}},
         "statistics": [{"team": {"id": 20}, "statistics": st(2, 8, 2, 4, 1)}, {"team": {"id": 10}, "statistics": st(6, 15, 6, 1, None)}]}
    ev = af._eventos(f)
    assert ev["cantos"] == [6.0, 2.0]
    assert ev["extra"] == {"remates": [15.0, 8.0], "remates_baliza": [6.0, 2.0], "cartoes": [1.0, 5.0]}


def test_recolha_nao_apaga_valores(monkeypatch, tmp_path):
    """Uma resposta sem estatísticas não apaga cantos já obtidos com a regra atual."""
    from pipeline.cache import Cache
    from pipeline.fontes import apifootball as af
    monkeypatch.setattr(af, "estat_lote", lambda cache, ids: {i: {"cantos": (None, None), "extra": None} for i in ids})
    c = Cache(tmp_path / "c.sqlite")
    c.estat_guardar([(1, 4.0, 6.0), (2, 3.0, 3.0)])
    c.db.execute("UPDATE estat SET obtido_em=? WHERE id=1", (cantos.CORRECAO_COBERTURA + 10,))  # regra atual
    c.db.execute("UPDATE estat SET obtido_em=? WHERE id=2", (cantos.CORRECAO_COBERTURA - 10,))  # regra antiga
    d = pd.date_range("2025-01-01", periods=2, freq="D", tz=config.FUSO)
    j, _ = cantos.recolher_estat(c, pd.DataFrame({"id_ext": [1, 2], "data": d, "estado": "TERMINADO"}), limite=5)
    cc = j.set_index("id_ext")["cantos_casa"]
    assert cc[1] == 4.0 and pd.isna(cc[2])
    c.fechar()


def test_fracao_sem_dados_futuros():
    d = pd.date_range("2026-08-01", periods=60, freq="D", tz=config.FUSO)
    partes = pd.DataFrame({"liga": "XX", "data": d, "c1_casa": [2] * 60, "c1_fora": [2] * 60,
                           "c_casa": [4] * 60, "c_fora": [5] * 60})
    fr, n = cantos.fracao_1p(partes, "XX", ate=d[40])
    assert n == 40 and abs(fr[0] - 0.5) < 1e-9 and abs(fr[1] - 0.4) < 1e-9


def test_fracao_propria_ou_de_todas():
    """Competição com >= 30 jogos por parte: fração própria; com menos, a de todas (assinalado)."""
    d = pd.date_range("2026-08-01", periods=60, freq="D", tz=config.FUSO)
    oito = pd.DataFrame({"liga": "E0", "data": d, "c1_casa": [2] * 60, "c1_fora": [2] * 60,
                         "c_casa": [4] * 60, "c_fora": [5] * 60})
    eu = pd.DataFrame({"liga": "europa", "data": d[:35], "c1_casa": [3] * 35, "c1_fora": [1] * 35,
                       "c_casa": [5] * 35, "c_fora": [4] * 35})
    df = liga_cantos()
    m = cantos.ajustar_cantos(df, "XX", df["data"].max() + pd.Timedelta(days=1))
    cantos.definir_partes(m, pd.concat([oito, eu]), "europa")
    assert m.partes_proprias and m.n_jogos_partes == 35 and abs(m.fracao_1p[0] - 0.6) < 1e-9
    cantos.definir_partes(m, pd.concat([oito, eu[:10]]), "europa")
    assert not m.partes_proprias and m.n_jogos_partes == 70 and m.fracao_1p is not None
    cantos.definir_partes(m, pd.DataFrame(), "europa")
    assert m.fracao_1p is None and not m.partes_proprias
