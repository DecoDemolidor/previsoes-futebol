"""Correspondência entre os nomes das equipas em fontes diferentes.

O football-data.co.uk escreve "Sp Lisbon", o football-data.org escreve "Sporting Clube de
Portugal". A correspondência aprende-se sozinha: os jogos já terminados aparecem nas duas
fontes com a mesma data e o mesmo resultado, por isso cada jogo é um "voto" para o par de
nomes. Isto trata automaticamente equipas promovidas. Há também correções manuais e, como
último recurso, comparação aproximada de nomes.
"""
from __future__ import annotations

import difflib
import json
import unicodedata
from collections import Counter
from pathlib import Path

import pandas as pd

from . import config

FICHEIRO_MANUAL = config.RAIZ / "pipeline" / "equipas_manual.json"

PALAVRAS_IGNORAR = {"fc", "cf", "sc", "ac", "afc", "sv", "ssc", "as", "ud", "cd", "rc", "ogc", "club",
                    "clube", "de", "del", "da", "do", "futebol", "football", "calcio", "sad", "1",
                    "vfb", "vfl", "tsg", "fk", "sk", "jk", "bk", "aas", "stade", "rcd", "ca", "sd",
                    "bv", "us", "hellas", "real", "cp", "and", "e", "1899", "1846", "1848", "1910",
                    "1909", "1900", "1913", "1907", "04", "05", "spor", "kulubu", "as"}


def normalizar(nome: str) -> str:
    s = unicodedata.normalize("NFKD", str(nome)).encode("ascii", "ignore").decode().lower()
    for ch in ".'-&/()":
        s = s.replace(ch, " ")
    return " ".join(p for p in s.split() if p not in PALAVRAS_IGNORAR)


def carregar_manual() -> dict:
    if FICHEIRO_MANUAL.exists():
        return json.loads(FICHEIRO_MANUAL.read_text(encoding="utf-8"))
    return {}


def aprender(ext: pd.DataFrame, fdcouk: pd.DataFrame) -> dict[str, str]:
    """Aprende {nome_na_fonte_externa: nome_fdcouk} a partir de jogos terminados comuns."""
    votos: dict[str, Counter] = {}
    if ext.empty or fdcouk.empty:
        return {}
    fim = ext.dropna(subset=["golos_casa", "golos_fora"]).copy()
    fim["dia"] = fim["data"].dt.date
    ref = fdcouk.copy()
    ref["dia"] = ref["data"].dt.date
    chave = ["dia", "golos_casa", "golos_fora", "int_casa", "int_fora"]
    junta = fim.merge(ref[chave + ["casa", "fora"]], on=chave, how="inner")
    for _, r in junta.iterrows():
        votos.setdefault(r["casa_ext"], Counter())[r["casa"]] += 1
        votos.setdefault(r["fora_ext"], Counter())[r["fora"]] += 1
    out = {}
    for nome, c in votos.items():
        (melhor, n), *resto = c.most_common()
        segundo = resto[0][1] if resto else 0
        # basta 1 jogo comum (mesma data, intervalo e final) se não houver votos contraditórios
        if n > segundo and n >= 2 * segundo:
            out[nome] = melhor
    return out


def resolver(nome: str, liga: str, conhecidos: dict[str, str], candidatos: set[str]) -> str | None:
    """Nome no formato do football-data.co.uk, ou None se não houver correspondência segura."""
    manual = carregar_manual().get(liga, {})
    if nome in manual:
        return manual[nome]
    if nome in conhecidos:
        return conhecidos[nome]
    if nome in candidatos:
        return nome
    alvo = normalizar(nome)
    mapa = {normalizar(c): c for c in candidatos}
    if alvo in mapa:
        return mapa[alvo]
    # contido (ex.: "porto" em "fc porto")
    contem = [c for n, c in mapa.items() if n and (n in alvo or alvo in n)]
    if len(contem) == 1:
        return contem[0]
    prox = difflib.get_close_matches(alvo, list(mapa), n=2, cutoff=0.8)
    if len(prox) == 1:
        return mapa[prox[0]]
    return None
