"""football-data.org (API v4, plano gratuito): calendário e resultados recentes com intervalo.

A chave vem da variável de ambiente FOOTBALL_DATA_ORG_KEY (ficheiro .env local ou secret do
GitHub). Nunca é escrita em logs nem em ficheiros.
"""
from __future__ import annotations

import json
import os

import pandas as pd

from .. import config
from ..cache import Cache

BASE = "https://api.football-data.org/v4/competitions/{codigo}/matches?season={ano}"
IDADE = 3 * 3600 - 600  # 3 atualizações por dia → no máximo 1 pedido por competição em cada


def chave() -> str | None:
    return os.environ.get("FOOTBALL_DATA_ORG_KEY") or None


def jogos_epoca(cache: Cache, codigo: str, cod_epoca: str) -> tuple[pd.DataFrame, bool]:
    """Todos os jogos da época (agendados e terminados) de uma competição."""
    k = chave()
    if not k:
        raise RuntimeError("sem chave do football-data.org")
    ano = 2000 + int(cod_epoca[:2])
    r = cache.obter(BASE.format(codigo=codigo, ano=ano), IDADE, cabecalhos={"X-Auth-Token": k})
    dados = json.loads(r.corpo)
    linhas = []
    for m in dados.get("matches", []):
        ft = (m.get("score") or {}).get("fullTime") or {}
        ht = (m.get("score") or {}).get("halfTime") or {}
        est = m.get("status")
        linhas.append({
            "id_ext": m.get("id"),
            "data": pd.Timestamp(m["utcDate"]).tz_convert(config.FUSO),
            "estado": "AGENDADO" if est in ("SCHEDULED", "TIMED") else ("TERMINADO" if est == "FINISHED" else est),
            "jornada": m.get("matchday"),
            "fase": m.get("stage"),
            "casa_ext": (m.get("homeTeam") or {}).get("name"),
            "fora_ext": (m.get("awayTeam") or {}).get("name"),
            "golos_casa": ft.get("home"), "golos_fora": ft.get("away"),
            "int_casa": ht.get("home"), "int_fora": ht.get("away"),
        })
    df = pd.DataFrame(linhas)
    if not df.empty:
        for c in ("golos_casa", "golos_fora", "int_casa", "int_fora"):
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df, r.desatualizado
