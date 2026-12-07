"""Constrói a previsão completa de um jogo (o JSON que a app mostra)."""
from __future__ import annotations

import re
import unicodedata

import pandas as pd

from . import config, mercados
from .modelo import ModeloLiga


def slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def id_jogo(liga: str, data: pd.Timestamp, casa: str, fora: str) -> str:
    return f"{liga}-{data:%Y%m%d}-{slug(casa)}-{slug(fora)}"


def prever(modelo: ModeloLiga, liga: str, casa: str, fora: str, data: pd.Timestamp,
           odds_ref: dict | None = None, extra: dict | None = None, neutro: bool = False,
           avisos: list[str] | None = None, cantos_mod=None) -> tuple[dict, dict, dict]:
    """Devolve (resumo para a lista, detalhe para a página do jogo, registo pré-jogo)."""
    t = modelo.taxas(casa, fora, neutro)
    mat = mercados.matrizes(t, config.MODELO["max_golos_parte"])
    esp = {e: [round(x, 3) for x in mercados.esperados(mat[e])] for e in mercados.ESCOPOS}
    lista = mercados.todos(mat, casa, fora)
    esp_cantos, info_cantos, reg_cantos = None, None, None
    if cantos_mod is not None and not (cantos_mod.poucos_dados(casa) or cantos_mod.poucos_dados(fora)):
        from . import cantos
        mc = cantos.matrizes(cantos_mod, casa, fora, neutro)
        esp_cantos = cantos.esperados(mc)
        lista += cantos.mercados(mc, casa, fora)
        info_cantos = {"forma_k": round(cantos_mod.k, 2), "jogos_treino": cantos_mod.n_jogos,
                       "jogos_com_partes": cantos_mod.n_jogos_partes,
                       "fracao_1p": [round(x, 4) for x in cantos_mod.fracao_1p] if cantos_mod.fracao_1p else None}
        reg_cantos = {"medias": [round(x, 4) for x in cantos_mod.medias(casa, fora, neutro)], "k": round(cantos_mod.k, 4),
                      "fracao_1p": info_cantos["fracao_1p"]}
    avisos = list(avisos or [])
    for eq in (casa, fora):
        if eq not in modelo.equipas:
            avisos.append(f"{eq}: sem jogos nas últimas épocas; usada a força típica de uma "
                          f"equipa promovida (estimativa).")
        elif modelo.poucos_dados(eq):
            avisos.append(f"{eq}: poucos jogos recentes; previsão menos fiável.")
    if neutro:
        avisos.append("Campo neutro: sem vantagem de jogar em casa.")
    jid = id_jogo(liga, data, casa, fora)
    p1x2 = {e: [o[1] for o in next(m for m in lista if m["id"] == "1x2" and m["escopo"] == e)["opcoes"]]
            for e in mercados.ESCOPOS}
    o25 = next(m for m in lista if m["id"] == "ou2.5" and m["escopo"] == "jogo")["opcoes"][0][1]
    btts = next(m for m in lista if m["id"] == "btts" and m["escopo"] == "jogo")["opcoes"][0][1]
    base = {
        "id": jid, "liga": liga, "liga_nome": config.TODAS[liga]["nome"],
        "data": data.isoformat(), "casa": casa, "fora": fora,
    }
    resumo = {**base, "esperados": esp["jogo"], "p1x2": p1x2["jogo"], "over25": o25, "btts": btts,
              "avisos": len(avisos)}
    detalhe = {
        **base,
        "esperados": esp,
        "cantos": esp_cantos,
        "cantos_info": info_cantos,
        "mercados": lista,
        "exato": {e: mercados.resultado_exato(mat[e]) for e in mercados.ESCOPOS},
        "avisos": avisos,
        "odds_ref": odds_ref,
        "modelo": {"versao": config.VERSAO_MODELO, "treinado_ate": modelo.data_treino,
                   "jogos_treino": modelo.n_jogos, "taxas": {k: round(v, 5) for k, v in t.items()}},
        **(extra or {}),
    }
    registo = {
        **base, "versao": config.VERSAO_MODELO, "treinado_ate": modelo.data_treino,
        "taxas": {k: round(v, 6) for k, v in t.items()},
        "esperados": esp,
        "p1x2": p1x2, "over25": o25, "btts": btts,
    }
    if reg_cantos:
        registo["cantos"] = reg_cantos
    return resumo, detalhe, registo
