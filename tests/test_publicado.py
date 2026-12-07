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
                if j["estado"] == "fora":
                    assert j["p"]["jogo"] == 0 and j["p"]["primeiro"] == 0, (f.name, j["nome"])
            if disp:
                lam = sum(-math.log(1 - j["p"]["jogo"]) for j in disp)
                assert abs(lam - sum(e["lam"]) * (1 - m["autogolos"])) < 0.01, (f.name, lado)
            soma_prim += sum(j["p"]["primeiro"] for j in e["jogadores"])
        if len(m["equipas"]) == 2:
            assert abs(soma_prim - 1) < 1e-3, (f.name, soma_prim)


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
