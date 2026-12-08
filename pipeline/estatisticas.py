"""Outras estatísticas (P3 do SPEC): remates, remates à baliza e cartões — jogo completo.

Mesmo modelo dos cantos (pipeline/cantos.py): forças a favor/contra por equipa, vantagem caseira,
decaimento temporal, penalização L2 e binomial negativa com forma por liga, treinado com os dados
reais por jogo do football-data.co.uk (8 ligas, 5 épocas). Cartões = amarelos + vermelhos (cada
cartão conta 1; um segundo amarelo conta como amarelo + vermelho, como no football-data.co.uk).
Europeias e Liga Saudita: os mesmos dados da API-Football (cantos.recolher_estat), ligados por
estatística só se validados no backtesting (config.ESTAT_API, backtest_estatisticas_api). Só jogo
completo (sem forças por parte).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import cantos
from .mercados import _mercado, p_1x2, p_eq, p_total

ESTATS = {
    "remates": {"nome": "Remates", "colunas": ("remates_casa", "remates_fora"), "max": 60,
                "total": [20.5, 22.5, 24.5, 26.5, 28.5], "equipa": [8.5, 10.5, 12.5, 14.5, 16.5]},
    "remates_baliza": {"nome": "Remates à baliza", "colunas": ("rb_casa", "rb_fora"), "max": 30,
                       "total": [6.5, 7.5, 8.5, 9.5, 10.5], "equipa": [2.5, 3.5, 4.5, 5.5, 6.5]},
    "cartoes": {"nome": "Cartões", "colunas": ("cartoes_casa", "cartoes_fora"), "max": 20,
                "total": [2.5, 3.5, 4.5, 5.5, 6.5], "equipa": [0.5, 1.5, 2.5, 3.5]},
}
PARAMS = {"xi": 0.0019, "reg": 20.0}   # afinados no backtesting (backtest_estatisticas --grelha)


def preparar(hist: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta a coluna de cartões (amarelos + vermelhos)."""
    h = hist.copy()
    if {"amarelos_casa", "amarelos_fora"} <= set(h.columns):
        vc = h["verm_casa"] if "verm_casa" in h else 0
        vf = h["verm_fora"] if "verm_fora" in h else 0
        h["cartoes_casa"] = h["amarelos_casa"] + pd.Series(vc, index=h.index).fillna(0)
        h["cartoes_fora"] = h["amarelos_fora"] + pd.Series(vf, index=h.index).fillna(0)
    return h


def ajustar(hist: pd.DataFrame, liga: str, ate: pd.Timestamp, stat: str, params: dict | None = None,
            grupos: dict | None = None):
    """Modelo de contagem (classe ModeloCantos) para uma estatística (`grupos`: força por liga
    nacional nas europeias, como nos cantos)."""
    c1, c2 = ESTATS[stat]["colunas"]
    if c1 not in hist or c2 not in hist:
        raise ValueError(f"{liga}: sem dados de {stat}")
    j = hist.rename(columns={"cantos_casa": "_cc", "cantos_fora": "_cf"}).rename(columns={c1: "cantos_casa", c2: "cantos_fora"})
    return cantos.ajustar_cantos(j, liga, ate, {**cantos.PARAMS, **PARAMS, **(params or {})}, grupos=grupos)


def matriz(m, casa: str, fora: str, stat: str, neutro: bool = False) -> np.ndarray:
    mc, mf = m.medias(casa, fora, neutro)
    mx = ESTATS[stat]["max"]
    return np.outer(cantos.binneg(mc, m.k, mx), cantos.binneg(mf, m.k, mx))


def mercados(M: np.ndarray, casa: str, fora: str, stat: str) -> list[dict]:
    e = ESTATS[stat]
    nome = e["nome"]
    p1, px, p2 = p_1x2(M)
    out = [_mercado(f"{stat}_mais", stat, f"Equipa com mais {nome.lower()}", "jogo",
                    [(casa, p1), ("Igual", px), (fora, p2)])]
    for L in e["total"]:
        ov = p_total(M, L)
        out.append(_mercado(f"{stat}_ou{L}", stat, f"Total de {nome.lower()} {L}", "jogo",
                            [(f"Mais de {L}", ov), (f"Menos de {L}", 1 - ov)]))
    for lado, eq in (("casa", casa), ("fora", fora)):
        for L in e["equipa"]:
            ov = p_eq(M, L, lado)
            out.append(_mercado(f"{stat}_eq_{lado}_{L}", stat, f"{nome} de {eq} {L}", "jogo",
                                [(f"Mais de {L}", ov), (f"Menos de {L}", 1 - ov)]))
    return out


def esperados(M: np.ndarray) -> list[float]:
    i, j = np.indices(M.shape)
    return [round(float((M * i).sum()), 2), round(float((M * j).sum()), 2)]
