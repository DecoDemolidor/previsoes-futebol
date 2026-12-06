"""football-data.co.uk: resultados históricos (com intervalo), estatísticas e odds.

Ficheiros CSV públicos e gratuitos: https://www.football-data.co.uk/data.php
A hora ("Time") é a hora do Reino Unido, que coincide sempre com a hora de Lisboa.
"""
from __future__ import annotations

import io

import numpy as np
import pandas as pd

from .. import config
from ..cache import Cache

BASE = "https://www.football-data.co.uk/mmz4281/{epoca}/{liga}.csv"
URL_FIXTURES = "https://www.football-data.co.uk/fixtures.csv"

UM_DIA = 86400
IDADE_EPOCA_PASSADA = 30 * UM_DIA     # épocas terminadas quase nunca mudam
IDADE_EPOCA_ATUAL = 6 * 3600
IDADE_FIXTURES = 3 * 3600

# Odds de fecho por ordem de preferência (a Pinnacle é a referência mais "afiada").
FECHO_1X2 = [("PSCH", "PSCD", "PSCA", "Pinnacle"), ("BFECH", "BFECD", "BFECA", "Betfair"),
             ("AvgCH", "AvgCD", "AvgCA", "Média")]
FECHO_OU = [("PC>2.5", "PC<2.5", "Pinnacle"), ("BFEC>2.5", "BFEC<2.5", "Betfair"),
            ("AvgC>2.5", "AvgC<2.5", "Média")]

COLUNAS = {
    "Div": "liga", "HomeTeam": "casa", "AwayTeam": "fora",
    "FTHG": "golos_casa", "FTAG": "golos_fora", "HTHG": "int_casa", "HTAG": "int_fora",
    "HC": "cantos_casa", "AC": "cantos_fora", "HxG": "xg_casa", "AxG": "xg_fora",
    "HS": "remates_casa", "AS": "remates_fora", "HST": "rb_casa", "AST": "rb_fora",
    "HY": "amarelos_casa", "AY": "amarelos_fora", "HR": "verm_casa", "AR": "verm_fora",
}


def _ler_csv(corpo: bytes) -> pd.DataFrame:
    for cod in ("utf-8-sig", "latin-1"):
        try:
            texto = corpo.decode(cod)
            break
        except UnicodeDecodeError:
            continue
    return pd.read_csv(io.StringIO(texto), on_bad_lines="skip", low_memory=False)


def _datas(df: pd.DataFrame) -> pd.Series:
    hora = df["Time"].fillna("15:00") if "Time" in df else pd.Series("15:00", index=df.index)
    s = pd.to_datetime(df["Date"].astype(str) + " " + hora.astype(str), dayfirst=True, format="mixed",
                       errors="coerce")
    return s.dt.tz_localize(config.FUSO, ambiguous="NaT", nonexistent="shift_forward")


def _escolher_odds(df: pd.DataFrame, grupos, n: int) -> tuple[np.ndarray, pd.Series]:
    """Para cada jogo, as primeiras odds disponíveis segundo a ordem de preferência."""
    vals = np.full((len(df), n), np.nan)
    fonte = pd.Series([None] * len(df), index=df.index, dtype=object)
    for g in grupos:
        cols, nome = g[:n], g[n]
        if not all(c in df for c in cols):
            continue
        bloco = df[list(cols)].apply(pd.to_numeric, errors="coerce").to_numpy()
        falta = np.isnan(vals).any(axis=1) & ~np.isnan(bloco).any(axis=1)
        vals[falta] = bloco[falta]
        fonte[falta] = nome
    return vals, fonte


def normalizar(df: pd.DataFrame, epoca: str) -> pd.DataFrame:
    df = df.dropna(subset=["HomeTeam", "AwayTeam"]).copy()
    out = pd.DataFrame(index=df.index)
    out["data"] = _datas(df)
    for orig, novo in COLUNAS.items():
        if orig in df:
            out[novo] = df[orig] if orig in ("Div", "HomeTeam", "AwayTeam") else pd.to_numeric(df[orig], errors="coerce")
        else:
            out[novo] = np.nan
    out["casa"] = out["casa"].astype(str).str.strip()
    out["fora"] = out["fora"].astype(str).str.strip()
    out["epoca"] = epoca
    o1x2, f1 = _escolher_odds(df, FECHO_1X2, 3)
    out[["fecho_1", "fecho_x", "fecho_2"]] = o1x2
    out["fecho_1x2_fonte"] = f1
    oou, f2 = _escolher_odds(df, FECHO_OU, 2)
    out[["fecho_over25", "fecho_under25"]] = oou
    out["fecho_ou_fonte"] = f2
    out = out.dropna(subset=["data", "golos_casa", "golos_fora"])
    return out.reset_index(drop=True)


def epoca(cache: Cache, liga: str, cod_epoca: str, atual: bool) -> tuple[pd.DataFrame | None, bool]:
    """Jogos de uma época. Devolve (dados ou None se ainda não existir, desatualizado?)."""
    r = cache.obter(BASE.format(epoca=cod_epoca, liga=liga),
                    IDADE_EPOCA_ATUAL if atual else IDADE_EPOCA_PASSADA, aceitar_404=True)
    if r is None:
        return None, False
    return normalizar(_ler_csv(r.corpo), cod_epoca), r.desatualizado


def historico(cache: Cache, liga: str, epocas: list[str], epoca_atual: str) -> tuple[pd.DataFrame, bool]:
    partes, desat = [], False
    for e in epocas:
        df, d = epoca(cache, liga, e, atual=(e == epoca_atual))
        desat |= d
        if df is not None and len(df):
            partes.append(df)
    if not partes:
        return pd.DataFrame(), desat
    return pd.concat(partes, ignore_index=True).sort_values("data").reset_index(drop=True), desat


def proximos_jogos(cache: Cache) -> tuple[pd.DataFrame, bool]:
    """Próximos jogos (geralmente só os próximos dias) com odds pré-jogo de referência."""
    r = cache.obter(URL_FIXTURES, IDADE_FIXTURES)
    df = _ler_csv(r.corpo)
    df = df[df["Div"].isin(list(config.LIGAS))].copy()
    out = pd.DataFrame({
        "liga": df["Div"], "casa": df["HomeTeam"].astype(str).str.strip(),
        "fora": df["AwayTeam"].astype(str).str.strip(), "data": _datas(df),
    })
    for c_orig, c_novo in [("AvgH", "media_1"), ("AvgD", "media_x"), ("AvgA", "media_2"),
                           ("MaxH", "max_1"), ("MaxD", "max_x"), ("MaxA", "max_2"),
                           ("Avg>2.5", "media_over25"), ("Avg<2.5", "media_under25")]:
        out[c_novo] = pd.to_numeric(df[c_orig], errors="coerce") if c_orig in df else np.nan
    return out.dropna(subset=["data"]).reset_index(drop=True), r.desatualizado
