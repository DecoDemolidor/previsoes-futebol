"""API-Football (v3): calendário dos próximos dias e resultados recentes com intervalo.

A chave vem da variável de ambiente API_FOOTBALL_KEY (ficheiro .env local ou secret do GitHub)
e nunca é escrita em logs nem em ficheiros. Um pedido por liga em cada atualização
(janela de −10 a +8 dias), ou seja, cerca de 24 pedidos por dia.
"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta

import pandas as pd

from .. import config
from ..cache import Cache

BASE = ("https://v3.football.api-sports.io/fixtures?league={liga}&season={ano}"
        "&from={de}&to={ate}&timezone=Europe/Lisbon")
IDADE = 3 * 3600 - 600

# Identificadores das ligas na API-Football.
IDS = {"P1": 94, "E0": 39, "SP1": 140, "I1": 135, "D1": 78, "F1": 61, "N1": 88, "T1": 203}

AGENDADO = {"NS", "TBD"}
TERMINADO = {"FT", "AET", "PEN"}


def chave() -> str | None:
    return os.environ.get("API_FOOTBALL_KEY") or None


class ErroAPI(Exception):
    pass


def jogos(cache: Cache, liga: str, cod_epoca: str, hoje: date) -> tuple[pd.DataFrame, bool]:
    k = chave()
    if not k:
        raise RuntimeError("sem chave da API-Football")
    ano = 2000 + int(cod_epoca[:2])
    url = BASE.format(liga=IDS[liga], ano=ano, de=hoje - timedelta(days=21),
                      ate=hoje + timedelta(days=config.DIAS_HORIZONTE + 1))
    r = cache.obter(url, IDADE, cabecalhos={"x-apisports-key": k})
    dados = json.loads(r.corpo)
    erros = dados.get("errors")
    if erros:  # a API devolve 200 com a lista de erros (ex.: limite diário, chave inválida)
        raise ErroAPI(f"API-Football: {list(erros.values()) if isinstance(erros, dict) else erros}")
    linhas = []
    for f in dados.get("response", []):
        est = f["fixture"]["status"]["short"]
        ht = f["score"].get("halftime") or {}
        ft = f["score"].get("fulltime") or {}
        jornada = None
        rnd = (f.get("league") or {}).get("round") or ""
        if rnd.split(" - ")[-1].isdigit():
            jornada = int(rnd.split(" - ")[-1])
        linhas.append({
            "id_ext": f["fixture"]["id"],
            "data": pd.Timestamp(f["fixture"]["date"]).tz_convert(config.FUSO),
            "estado": "AGENDADO" if est in AGENDADO else ("TERMINADO" if est in TERMINADO else est),
            "jornada": jornada,
            "casa_ext": f["teams"]["home"]["name"], "fora_ext": f["teams"]["away"]["name"],
            "golos_casa": ft.get("home"), "golos_fora": ft.get("away"),
            "int_casa": ht.get("home"), "int_fora": ht.get("away"),
        })
    df = pd.DataFrame(linhas)
    if not df.empty:
        for c in ("golos_casa", "golos_fora", "int_casa", "int_fora"):
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df, r.desatualizado
