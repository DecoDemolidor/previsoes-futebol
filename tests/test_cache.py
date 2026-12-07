"""Resistência a falhas da cache: uma resposta de erro da API nunca apaga a cópia boa."""
import json

import pytest

from pipeline.cache import Cache
from pipeline.fontes import apifootball as af


class RespostaFalsa:
    def __init__(self, corpo, codigo=200):
        self.content = json.dumps(corpo).encode()
        self.status_code = codigo

    def raise_for_status(self):
        pass


def test_limite_diario_usa_copia_antiga(tmp_path, monkeypatch):
    monkeypatch.setenv("API_FOOTBALL_KEY", "chave-de-teste")
    c = Cache(tmp_path / "c.sqlite")
    url = "https://v3.football.api-sports.io/fixtures?teste=1"
    respostas = [RespostaFalsa({"errors": [], "response": [1, 2]}),
                 RespostaFalsa({"errors": {"requests": "You have reached the request limit for the day"}, "response": []})]
    monkeypatch.setattr(c.sessao, "get", lambda *a, **k: respostas.pop(0))
    d, desat = af.pedir(c, url, 0)
    assert d["response"] == [1, 2] and not desat
    d, desat = af.pedir(c, url, 0)          # a API agora diz "limite atingido"
    assert d["response"] == [1, 2] and desat  # usa a cópia boa, assinalada como desatualizada
    c.fechar()


def test_limite_sem_copia_levanta_erro(tmp_path, monkeypatch):
    monkeypatch.setenv("API_FOOTBALL_KEY", "chave-de-teste")
    c = Cache(tmp_path / "c.sqlite")
    monkeypatch.setattr(c.sessao, "get", lambda *a, **k: RespostaFalsa({"errors": {"token": "invalid"}}))
    with pytest.raises(af.ErroAPI):
        af.pedir(c, "https://v3.football.api-sports.io/x", 0)
    assert not c.tem("https://v3.football.api-sports.io/x", 1e9)  # o erro não ficou guardado
    c.fechar()
