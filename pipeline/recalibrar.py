"""Auto-recalibração (fase 9 do SPEC): "se a calibração de um mercado piorar de forma consistente,
reajusta os parâmetros e regista a alteração num CHANGELOG".

Em cada atualização, `verificar` olha para a autoavaliação das previsões registadas (fase 4):
- deriva = há pelo menos MIN_JOGOS jogos avaliados e o log loss do 1X2 está mais de LIMIAR_LL acima
  do backtesting de referência OU o erro de calibração do 1X2 / mais-menos 2,5 passa LIMIAR_CALIB;
- e passaram pelo menos INTERVALO_DIAS desde a última recalibração.
Se houver deriva, `recalibrar` refaz as previsões semana a semana dos últimos JANELA_DIAS (8 ligas,
só com jogos anteriores a cada semana) para vários valores de `esticar` (calibração dos favoritos)
e `xi` (rapidez com que o modelo esquece jogos antigos). Só muda se:
  1) a melhor combinação melhorar a média do log loss (1X2 e mais/menos 2,5) em ≥ MELHORIA_MIN; e
  2) não piorar a época anterior completa (proteção contra ajustar ao acaso de poucas semanas).
Os parâmetros em vigor ficam em estado/parametros.json (ramo "dados") e cada decisão, mudando ou
não, fica em estado/recalibracoes.json — o CHANGELOG automático, mostrado na página Fiabilidade.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from . import config, mercados
from .backtest import EPS
from .modelo import ajustar, equipas_novas

MIN_JOGOS = 150
LIMIAR_LL = 0.03
LIMIAR_CALIB = 0.05
INTERVALO_DIAS = 14
JANELA_DIAS = 120
MELHORIA_MIN = 0.002
PERMITIDOS = ("esticar", "xi")
LIMITES = {"esticar": (0.9, 1.6), "xi": (0.0008, 0.004)}


def _ler(nome, defeito):
    p = config.PASTA_ESTADO / nome
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            return defeito
    return defeito


def parametros_ativos() -> dict:
    """Parâmetros do modelo de golos (8 ligas) alterados pela recalibração automática."""
    d = _ler("parametros.json", {})
    return {k: float(v) for k, v in (d.get("parametros") or {}).items() if k in PERMITIDOS}


def historico() -> list[dict]:
    return _ler("recalibracoes.json", [])


def verificar(aval: dict | None, agora: datetime) -> tuple[bool, str]:
    """Há deriva consistente da calibração? Devolve (recalibrar?, motivo)."""
    if not aval or aval.get("n_jogos", 0) < MIN_JOGOS:
        return False, f"poucos jogos avaliados ({(aval or {}).get('n_jogos', 0)} < {MIN_JOGOS})"
    h = historico()
    if h:
        ultima = datetime.fromisoformat(h[-1]["data"])
        if agora - ultima < timedelta(days=INTERVALO_DIAS):
            return False, f"última verificação a {ultima.date()} (intervalo mínimo {INTERVALO_DIAS} dias)"
    ref_p = config.PASTA_RELATORIOS / "backtest.json"
    ref = json.loads(ref_p.read_text(encoding="utf-8"))["mercados"] if ref_p.exists() else {}
    m = aval.get("mercados", {})
    motivos = []
    x = m.get("1x2_jogo")
    if x and "1x2_jogo" in ref and x["log_loss"] > ref["1x2_jogo"]["log_loss"] + LIMIAR_LL:
        motivos.append(f"log loss 1X2 {x['log_loss']:.4f} > backtesting {ref['1x2_jogo']['log_loss']:.4f} + {LIMIAR_LL}")
    for k in ("1x2_jogo", "ou2.5_jogo"):
        if m.get(k) and m[k]["erro_calibracao"] > LIMIAR_CALIB:
            motivos.append(f"erro de calibração {k} {m[k]['erro_calibracao']:.3f} > {LIMIAR_CALIB}")
    return (bool(motivos), "; ".join(motivos) or "calibração dentro dos limites")


def _ll_janela(hist: dict[str, pd.DataFrame], de: pd.Timestamp, ate: pd.Timestamp, base: dict,
               esticares: list[float], xis: list[float]) -> dict[tuple, float]:
    """Log loss médio (1X2 e mais/menos 2,5 do jogo) de cada (xi, esticar), semana a semana."""
    soma = {(x, e): 0.0 for x in xis for e in esticares}
    n = 0
    for liga, h in hist.items():
        if h is None or h.empty or liga not in config.LIGAS:
            continue
        teste = h[(h["data"] >= de) & (h["data"] < ate)].dropna(subset=["golos_casa", "golos_fora", "int_casa", "int_fora"])
        if teste.empty:
            continue
        for _, bloco in teste.groupby(teste["data"].dt.tz_localize(None).dt.to_period("W-MON")):
            inicio = bloco["data"].min().normalize()
            ep = bloco["epoca"].iloc[0] if "epoca" in bloco else config.epoca_de(inicio.date())
            treino = h[h["epoca"].isin(config.epocas_ate(ep, config.EPOCAS_TREINO))] if "epoca" in h else h
            for x in xis:
                try:
                    mod = ajustar(treino, liga, inicio, params={**base, "xi": x}, novas=equipas_novas(h, ep))
                except ValueError:
                    continue
                for e in esticares:
                    mod.esticar = e
                    for _, r in bloco.iterrows():
                        mat = mercados.matrizes(mod.taxas(r["casa"], r["fora"]))
                        gc, gf = r["golos_casa"], r["golos_fora"]
                        p = mercados.p_1x2(mat["jogo"])
                        po = mercados.p_total(mat["jogo"], 2.5)
                        ll = -np.log(max(p[0 if gc > gf else (1 if gc == gf else 2)], EPS))
                        ll += -np.log(max(po if gc + gf > 2.5 else 1 - po, EPS))
                        soma[(x, e)] += ll / 2
            n += len(bloco)
    return {k: v / max(n, 1) for k, v in soma.items()} | {"_n": n}


def recalibrar(hist: dict[str, pd.DataFrame], agora: datetime, motivo: str) -> dict:
    """Procura melhores `esticar`/`xi`; muda só com melhoria clara e sem piorar a época anterior."""
    base = {**config.MODELO, **parametros_ativos()}
    e0, x0 = base["esticar"], base["xi"]
    lo, hi = LIMITES["esticar"]
    esticares = sorted({round(min(hi, max(lo, e0 + d)), 2) for d in (-0.2, -0.1, 0.0, 0.1, 0.2)})
    lo, hi = LIMITES["xi"]
    xis = sorted({round(min(hi, max(lo, x0 * f)), 5) for f in (0.7, 1.0, 1.4)})
    ate = pd.Timestamp(agora)
    ll = _ll_janela(hist, ate - pd.Timedelta(days=JANELA_DIAS), ate, base, esticares, xis)
    n = ll.pop("_n")
    atual = ll[(round(x0, 5), round(e0, 2))]
    melhor = min(ll, key=ll.get)
    entrada = {"data": agora.isoformat(timespec="seconds"), "motivo": motivo, "jogos_janela": n,
               "antes": {"xi": x0, "esticar": e0}, "ll_antes": round(atual, 5),
               "melhor": {"xi": melhor[0], "esticar": melhor[1]}, "ll_melhor": round(ll[melhor], 5), "mudou": False}
    if n >= 100 and ll[melhor] <= atual - MELHORIA_MIN:
        # proteção: a época anterior completa não pode piorar
        ep_ant = config.epoca_anterior(config.epoca_de(agora.date()))
        datas = [h[h["epoca"] == ep_ant]["data"] for h in hist.values() if h is not None and not h.empty and "epoca" in h]
        datas = pd.concat(datas) if datas else pd.Series(dtype="datetime64[ns]")
        if len(datas):
            ant = _ll_janela(hist, datas.min(), datas.max() + pd.Timedelta(days=1), base, sorted({e0, melhor[1]}),
                             sorted({x0, melhor[0]}))
            ant.pop("_n")
            entrada["epoca_anterior"] = {"ll_antes": round(ant[(x0, e0)], 5), "ll_depois": round(ant[melhor], 5)}
            ok = ant[melhor] <= ant[(x0, e0)] + 0.001
        else:
            ok = True
        if ok:
            entrada["mudou"] = True
            novos = {**parametros_ativos(), "xi": melhor[0], "esticar": melhor[1]}
            (config.PASTA_ESTADO / "parametros.json").write_text(json.dumps(
                {"parametros": novos, "desde": entrada["data"], "motivo": motivo}, ensure_ascii=False, indent=1),
                encoding="utf-8")
    h = historico()
    h.append(entrada)
    config.PASTA_ESTADO.mkdir(parents=True, exist_ok=True)
    (config.PASTA_ESTADO / "recalibracoes.json").write_text(json.dumps(h, ensure_ascii=False, indent=1), encoding="utf-8")
    return entrada
