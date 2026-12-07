"""API-Football (v3): calendários, resultados com intervalo e ligas de cada equipa.

A chave vem da variável de ambiente API_FOOTBALL_KEY (ficheiro .env local ou secret do GitHub)
e nunca é escrita em logs nem em ficheiros. As respostas ficam na cache SQLite; as respostas
com erro (limite diário, chave inválida) nunca ficam guardadas.
"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta

import pandas as pd

from .. import config
from ..cache import Cache, ErroFonte

API = "https://v3.football.api-sports.io"
BASE = (API + "/fixtures?league={liga}&season={ano}&from={de}&to={ate}&timezone=Europe/Lisbon")
EPOCA = API + "/fixtures?league={liga}&season={ano}&timezone=Europe/Lisbon"
LIGAS_EQUIPA = API + "/leagues?team={equipa}&season={ano}&type=league"
IDADE = 3 * 3600 - 600          # dados que mudam (jogos desta semana)
IDADE_EPOCA_ATUAL = 24 * 3600   # épocas em curso das ligas nacionais (só para treino)
IDADE_PASSADO = 30 * 86400      # épocas terminadas

# Identificadores das ligas do football-data.co.uk na API-Football.
IDS = {"P1": 94, "E0": 39, "SP1": 140, "I1": 135, "D1": 78, "F1": 61, "N1": 88, "T1": 203}

AGENDADO = {"NS", "TBD"}
TERMINADO = {"FT", "AET", "PEN"}


def chave() -> str | None:
    return os.environ.get("API_FOOTBALL_KEY") or None


class ErroAPI(Exception):
    pass


def ano_api(cod_epoca: str) -> int:
    """'2627' → 2026 (a API-Football identifica a época pelo ano em que começa)."""
    return 2000 + int(cod_epoca[:2])


def _erros(corpo: bytes) -> str | None:
    """A API devolve HTTP 200 com uma lista de erros (ex.: limite diário, chave inválida)."""
    try:
        erros = json.loads(corpo).get("errors")
    except (ValueError, AttributeError):
        return "resposta inválida"
    if erros:
        return f"API-Football: {list(erros.values()) if isinstance(erros, dict) else erros}"
    return None


def pedir(cache: Cache, url: str, idade: float, guardar: bool = True) -> tuple[dict, bool]:
    """Pedido à API com cache. Se a API falhar (ex.: limite diário), usa a última cópia guardada
    e assinala-a como desatualizada; sem cópia, levanta ErroAPI."""
    k = chave()
    if not k:
        raise RuntimeError("sem chave da API-Football")
    try:
        r = cache.obter(url, idade, cabecalhos={"x-apisports-key": k}, guardar=guardar, validar=_erros)
    except ErroFonte as e:
        raise ErroAPI(str(e)) from e
    dados = json.loads(r.corpo)
    msg = _erros(r.corpo)
    if msg:  # cópia antiga com erro (versões anteriores guardavam-nas)
        cache.esquecer(url)
        raise ErroAPI(msg)
    return dados, r.desatualizado


def _jornada(ronda: str):
    fim = ronda.split(" - ")[-1]
    return int(fim) if fim.isdigit() else None


def tabela(dados: dict) -> pd.DataFrame:
    """Converte a resposta de /fixtures numa tabela (golos aos 90 minutos e ao intervalo)."""
    linhas = []
    for f in dados.get("response", []):
        est = f["fixture"]["status"]["short"]
        ht = f["score"].get("halftime") or {}
        ft = f["score"].get("fulltime") or {}   # aos 90 minutos (sem prolongamento)
        ronda = (f.get("league") or {}).get("round") or ""
        linhas.append({
            "id_ext": f["fixture"]["id"],
            "data": pd.Timestamp(f["fixture"]["date"]).tz_convert(config.FUSO),
            "estado": "AGENDADO" if est in AGENDADO else ("TERMINADO" if est in TERMINADO else est),
            "jornada": _jornada(ronda),
            "ronda": ronda,
            "casa_ext": f["teams"]["home"]["name"], "fora_ext": f["teams"]["away"]["name"],
            "casa_id": f["teams"]["home"]["id"], "fora_id": f["teams"]["away"]["id"],
            "golos_casa": ft.get("home"), "golos_fora": ft.get("away"),
            "int_casa": ht.get("home"), "int_fora": ht.get("away"),
        })
    df = pd.DataFrame(linhas)
    if not df.empty:
        for c in ("golos_casa", "golos_fora", "int_casa", "int_fora"):
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def jogos(cache: Cache, liga: str, cod_epoca: str, hoje: date) -> tuple[pd.DataFrame, bool]:
    """Jogos de uma liga do football-data.co.uk entre há 21 dias e o fim do horizonte."""
    url = BASE.format(liga=IDS[liga], ano=ano_api(cod_epoca), de=hoje - timedelta(days=21),
                      ate=hoje + timedelta(days=config.DIAS_HORIZONTE + 1))
    dados, desat = pedir(cache, url, IDADE)
    return tabela(dados), desat


def epoca(cache: Cache, id_liga: int, ano: int, idade: float) -> tuple[pd.DataFrame, bool]:
    """Todos os jogos de uma competição numa época (um pedido)."""
    dados, desat = pedir(cache, EPOCA.format(liga=id_liga, ano=ano), idade)
    return tabela(dados), desat


def cantos_lote(cache: Cache, ids: list[int]) -> dict[int, tuple[float | None, float | None]]:
    """Cantos (casa, fora) do jogo completo de até 20 jogos num só pedido (/fixtures?ids=).
    A resposta (grande: inclui eventos, onzes e jogadores) não fica guardada; só os cantos."""
    if not ids or len(ids) > 20:
        raise ValueError("entre 1 e 20 jogos por pedido")
    dados, _ = pedir(cache, API + "/fixtures?ids=" + "-".join(str(int(i)) for i in ids), 0, guardar=False)
    out = {int(i): (None, None) for i in ids}
    for f in dados.get("response", []):
        casa_id = f["teams"]["home"]["id"]
        v = {}
        for t in f.get("statistics") or []:
            c = next((s.get("value") for s in t.get("statistics") or [] if s.get("type") == "Corner Kicks"), "x")
            if c != "x":
                v["casa" if t["team"]["id"] == casa_id else "fora"] = float(c or 0)
        if "casa" in v and "fora" in v:
            out[int(f["fixture"]["id"])] = (v["casa"], v["fora"])
    return out


def liga_da_equipa(cache: Cache, id_equipa: int, ano: int) -> dict | None:
    """Liga nacional (campeonato) em que a equipa joga nessa época: {id, nome, pais}."""
    dados, _ = pedir(cache, LIGAS_EQUIPA.format(equipa=id_equipa, ano=ano), 60 * 86400)
    for x in dados.get("response", []):
        if (x.get("league") or {}).get("type") == "League":
            return {"id": x["league"]["id"], "nome": x["league"]["name"], "pais": (x.get("country") or {}).get("name")}
    return None
