"""Verificações sobre os ficheiros que vão ser publicados (pasta site/).

Corre depois de `python -m pipeline.atualizar`. Se a pasta não existir, os testes são ignorados.
"""
import json
import math
import os
import re
from datetime import datetime

import pytest

from pipeline import config

SITE = config.PASTA_SITE
DADOS = SITE / "dados"
pytestmark = pytest.mark.skipif(not (DADOS / "jogos.json").exists(), reason="site ainda não gerado")


def _ler(p):
    return json.loads(p.read_text(encoding="utf-8"))


def test_json_validos():
    for p in DADOS.rglob("*.json"):
        _ler(p)  # falha se algum JSON for inválido


def test_todos_os_jogos_tem_previsao():
    idx = _ler(DADOS / "jogos.json")
    for j in idx["jogos"]:
        f = DADOS / "jogo" / f"{j['id']}.json"
        assert f.exists(), f"jogo sem previsão: {j['id']}"
        d = _ler(f)
        assert d["mercados"], j["id"]
        assert len(d["esperados"]["jogo"]) == 2


def test_probabilidades_publicadas_coerentes():
    for f in (DADOS / "jogo").glob("*.json"):
        d = _ler(f)
        for m in d["mercados"]:
            ps = [p for _, p in m["opcoes"]]
            assert all(0 <= p <= 1 for p in ps), (f.name, m["id"])
            if m["particao"]:
                assert abs(sum(ps) - 1) < 1e-4, (f.name, m["id"], m["escopo"], sum(ps))
            mk = m.get("mercado")   # odds das casas (API-Football): sem margem, coerentes com as opções
            if mk:
                assert len(mk["p"]) == len(m["opcoes"]) == len(mk["max"]) and mk["n"] >= 1, (f.name, m["id"])
                assert all(0 < p < 1 for p in mk["p"]) and all(o > 1 for o in mk["max"]), (f.name, m["id"])
                assert abs(sum(mk["p"]) - (2 if m["id"] == "dupla" else 1)) < 2e-3, (f.name, m["id"], m["escopo"])
        e = d["esperados"]
        for k in (0, 1):
            assert abs(e["1p"][k] + e["2p"][k] - e["jogo"][k]) < 0.01, f.name
        c = d.get("cantos")
        if c and "1p" in c:
            for k in (0, 1):
                assert abs(c["1p"][k] + c["2p"][k] - c["jogo"][k]) < 0.05, f.name


def test_marcadores_publicados_coerentes():
    """Lesionados/castigados com 0%; Σ golos dos jogadores = golos da equipa sem autogolos;
    primeiro marcador (todos) + autogolo + sem golos = 100 % quando há jogadores das duas equipas."""
    for f in (DADOS / "jogo").glob("*.json"):
        m = _ler(f).get("marcadores")
        if not m:
            continue
        soma_prim = sum(m["primeiro_outros"].values())
        for lado, e in m["equipas"].items():
            disp = [j for j in e["jogadores"] if j["estado"] != "fora"]
            for j in e["jogadores"]:
                assert 0 <= j["p"]["mais2"] <= j["p"]["jogo"] <= 1, f.name
                assert not re.search(r"&[#a-zA-Z0-9]+;", j["nome"]), (f.name, j["nome"])   # entidades HTML da API
                if "se_jogar" in j["p"]:
                    assert j["p"]["jogo"] - 1e-5 <= j["p"]["se_jogar"] <= 1, (f.name, j["nome"])
                    assert 0.05 <= j["pres"] <= 1, (f.name, j["nome"])
                if j["estado"] == "fora":
                    assert j["p"]["jogo"] == 0 and j["p"]["primeiro"] == 0, (f.name, j["nome"])
            aj = (m.get("ajuste_equipa") or {}).get(lado)
            if aj:   # ajuste pelas ausências: dentro do limite e coerente com a parte em falta
                assert math.exp(-0.15) - 1 - 1e-4 <= aj["ajuste"] <= 1e-9, (f.name, lado)
                assert aj["fracao"] == 0 or aj["ausentes"] > 0, (f.name, lado)   # (peso ínfimo arredonda a 0)
                assert 0 <= aj["fracao"] <= 1, (f.name, lado)
            if disp:
                lam = sum(-math.log(1 - j["p"]["jogo"]) for j in disp)
                assert abs(lam - sum(e["lam"]) * (1 - m["autogolos"])) < 0.01, (f.name, lado)
            soma_prim += sum(j["p"]["primeiro"] for j in e["jogadores"])
        if len(m["equipas"]) == 2:
            assert abs(soma_prim - 1) < 1e-3, (f.name, soma_prim)


def test_contexto_e_estatisticas_publicados_coerentes():
    """O ajuste de contexto respeita o limite e bate certo com os golos esperados publicados;
    os fatores ativos são os de config; remates/cartões esperados batem com os mercados."""
    lim = math.expm1(0.15) + 1e-3
    for f in (DADOS / "jogo").glob("*.json"):
        d = _ler(f)
        c = d.get("contexto")
        if c:
            ef = config.HISTORIAL if c["tipo"] == "europa" else config.FATORES
            assert set(c["fatores_ativos"]) <= set(ef.get("nomes", [])) | {"casa_equipa"}, f.name
            aus = (d.get("marcadores") or {}).get("ajuste_equipa") or {}
            for k, i in (("casa", 0), ("fora", 1)):
                a = c["ajuste"][k]
                b = (aus.get(k) or {}).get("ajuste", 0.0)     # lesionados e castigados (decisão 26)
                assert -lim <= a <= lim, (f.name, a)
                # golos esperados publicados = sem ajuste × (1 + contexto) × (1 + ausências)
                assert abs(c["esperados_sem_ajuste"][i] * (1 + a) * (1 + b) - d["esperados"]["jogo"][i]) < 0.01, f.name
            if not c["efeitos"]:
                assert c["ajuste"] == {"casa": 0.0, "fora": 0.0}, f.name
        s = d.get("estatisticas")
        if s:
            # 8 ligas: todas; europeias e Saudita: só as validadas no backtesting (decisão 31)
            grupo = "europa" if d["liga"] in ("CL", "EL", "ECL") else d["liga"]
            assert d["liga"] in config.LIGAS or set(s) <= set(config.ESTAT_API.get(grupo, [])), f.name
            for stat, (ec, efo) in s.items():
                ms = [m for m in d["mercados"] if m["grupo"] == stat]
                assert ms and all(m["escopo"] == "jogo" for m in ms), (f.name, stat)
                assert 0 < ec < 60 and 0 < efo < 60, (f.name, stat)


def test_resultados_publicados_coerentes():
    """Página Resultados: só jogos já jogados dos últimos dias; a previsão mostrada foi registada antes
    do início e é coerente (1X2 soma 1, golos esperados do jogo = 1.ª + 2.ª parte)."""
    r = _ler(DADOS / "resultados_recentes.json")
    gerado = datetime.fromisoformat(r["gerado_em"])
    ids = [j["id"] for j in r["jogos"]]
    assert len(ids) == len(set(ids))
    for j in r["jogos"]:
        d = datetime.fromisoformat(j["data"])
        assert d <= gerado and (gerado - d).days <= r["dias"], j["id"]
        assert all(f >= i >= 0 for f, i in zip(j["final"], j["int"])), j["id"]
        p = j.get("previsao")
        if not p:
            continue
        if p.get("registado_em"):
            assert datetime.fromisoformat(p["registado_em"]) < d, f"previsão registada depois do início: {j['id']}"
        for e in ("1p", "2p", "jogo"):
            assert math.isclose(sum(p["p1x2"][e]), 1, abs_tol=2e-3), (j["id"], e)
        for k in range(2):
            assert math.isclose(p["esperados"]["jogo"][k], p["esperados"]["1p"][k] + p["esperados"]["2p"][k],
                                abs_tol=0.02), j["id"]


def test_estado_valido():
    e = _ler(DADOS / "estado.json")
    assert e["estado"] in ("ok", "desatualizado", "falha")
    datetime.fromisoformat(e["atualizado_em"])


def test_ficheiros_da_app_existem():
    """Tudo o que o service worker guarda e o index.html carrega tem de existir (senão a instalação falha)."""
    sw = (SITE / "sw.js").read_text(encoding="utf-8")
    base = re.search(r"const BASE = \[(.*?)\];", sw, re.S).group(1)
    for nome in re.findall(r'"([^"]+)"', base):
        if nome != "./":
            assert (SITE / nome).exists(), f"sw.js refere {nome}, que não existe"
    html = (SITE / "index.html").read_text(encoding="utf-8")
    for nome in re.findall(r'(?:src|href)="([^"#:]+)"', html):
        assert (SITE / nome).exists(), f"index.html refere {nome}, que não existe"


def test_nenhum_segredo_publicado():
    segredos = []
    env = config.RAIZ / ".env"
    if env.exists():
        for linha in env.read_text(encoding="utf-8").splitlines():
            if "=" in linha and not linha.strip().startswith("#"):
                v = linha.split("=", 1)[1].strip().strip('"').strip("'")
                if len(v) >= 8:
                    segredos.append(v)
    for k in ("FOOTBALL_DATA_ORG_KEY", "API_FOOTBALL_KEY"):
        if len(os.environ.get(k, "")) >= 8:
            segredos.append(os.environ[k])
    padroes = [re.compile(r"X-Auth-Token", re.I), re.compile(r"x-apisports-key", re.I)]
    for p in SITE.rglob("*"):
        if not p.is_file():
            continue
        assert p.name != ".env"
        texto = p.read_bytes().decode("utf-8", "ignore")
        for s in segredos:
            assert s not in texto, f"segredo encontrado em {p}"
        for pat in padroes:
            assert not pat.search(texto), f"cabeçalho de autenticação em {p}"
