"""Backtesting do modelo de cantos.

Jogo completo: para cada semana das épocas de teste, treina só com jogos anteriores
(football-data.co.uk) e prevê os cantos dessa semana. Por parte: nos jogos com cantos reais por
parte (API-Football, amostra da época atual), compara as previsões por parte com o que aconteceu.
Não há odds de cantos gratuitas; a referência é um modelo só com a média da liga.

Uso:  uv run python -m pipeline.backtest_cantos [--grelha]
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime

import numpy as np
import pandas as pd

from . import cantos, config, equipas
from .atualizar import carregar_env
from .backtest import metricas
from .cache import Cache
from .fontes import apifootball as af
from .fontes import fdcouk

EPOCAS_TESTE = ["2425", "2526", "2627"]
MERCADOS = {  # id → (função que dá as probabilidades das opções, função que dá a opção certa)
    "ou9.5": (lambda M: [cantos.p_total(M, 9.5), 1 - cantos.p_total(M, 9.5)], lambda h, a: 0 if h + a > 9.5 else 1),
    "ou10.5": (lambda M: [cantos.p_total(M, 10.5), 1 - cantos.p_total(M, 10.5)], lambda h, a: 0 if h + a > 10.5 else 1),
    "mais": (lambda M: list(cantos.p_1x2(M)), lambda h, a: 0 if h > a else (1 if h == a else 2)),
    "casa4.5": (lambda M: [cantos.p_eq(M, 4.5, "casa"), 1 - cantos.p_eq(M, 4.5, "casa")], lambda h, a: 0 if h > 4.5 else 1),
}
MERCADOS_PARTE = {
    "ou4.5": (lambda M: [cantos.p_total(M, 4.5), 1 - cantos.p_total(M, 4.5)], lambda h, a: 0 if h + a > 4.5 else 1),
    "mais": MERCADOS["mais"],
    "casa2.5": (lambda M: [cantos.p_eq(M, 2.5, "casa"), 1 - cantos.p_eq(M, 2.5, "casa")], lambda h, a: 0 if h > 2.5 else 1),
}
NOMES = {"ou9.5": "Total de cantos 9,5", "ou10.5": "Total de cantos 10,5", "mais": "Equipa com mais cantos",
         "casa4.5": "Cantos da casa 4,5", "ou4.5": "Total de cantos 4,5", "casa2.5": "Cantos da casa 2,5"}


def _mapa_nomes(hist: dict[str, pd.DataFrame]) -> dict:
    p = config.PASTA_ESTADO / "equipas_aprendidas.json"
    aprendidas = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    manual = equipas.carregar_manual()
    return {liga: {**aprendidas.get(liga, {}), **manual.get(liga, {})} for liga in hist}


def dados(cache, limite_partes: int) -> tuple[dict, pd.DataFrame]:
    ep = config.epoca_de(config.agora().date())
    hist = {}
    for liga in config.LIGAS:
        todas = sorted(set(sum([config.epocas_ate(e, config.EPOCAS_TREINO) for e in EPOCAS_TESTE], [])))
        hist[liga], _ = fdcouk.historico(cache, liga, todas, ep)
    partes = []
    if af.chave():
        por_liga = max(1, limite_partes // len(config.LIGAS))
        for liga in config.LIGAS:
            fx, _ = af.epoca(cache, af.IDS[liga], af.ano_api(ep), af.IDADE_EPOCA_ATUAL)
            fx = fx[fx["estado"] == "TERMINADO"].assign(liga=liga)
            t, _ = cantos.cantos_partes(cache, fx, limite=por_liga)
            partes.append(t)
    partes = pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()
    return hist, partes


def correr(hist, partes, params=None, k_fixo=None):
    linhas, linhas_parte = [], []
    mapa = _mapa_nomes(hist)
    for liga, h in hist.items():
        hc = h.dropna(subset=["cantos_casa", "cantos_fora"])
        teste = hc[hc["epoca"].isin(EPOCAS_TESTE)]
        pl = partes[partes["liga"] == liga] if not partes.empty else partes
        for _, bloco in teste.groupby(teste["data"].dt.tz_localize(None).dt.to_period("W-MON")):
            inicio = bloco["data"].min().normalize()
            try:
                m = cantos.ajustar_cantos(hc, liga, inicio, params)
            except ValueError:
                continue
            if k_fixo:
                m.k = k_fixo
            m.fracao_1p, _ = cantos.fracao_1p(partes, liga, inicio)
            mats = {}
            for _, r in bloco.iterrows():
                mat = cantos.matrizes(m, r["casa"], r["fora"])
                mats[(r["casa"], r["fora"], r["data"].date())] = mat
                M = mat["jogo"]
                y = (int(r["cantos_casa"]), int(r["cantos_fora"]))
                linhas.append({"liga": liga, "esp": float((M * np.indices(M.shape)[0]).sum() + (M * np.indices(M.shape)[1]).sum()),
                               "real": sum(y), **{k: (f(M), c(*y)) for k, (f, c) in MERCADOS.items()}})
            # jogos desta semana com cantos reais por parte
            if pl is None or pl.empty or not m.fracao_1p:
                continue
            sem = pl[(pl["data"] >= inicio) & (pl["data"] < inicio + pd.Timedelta(days=7))]
            for _, r in sem.iterrows():
                c, f = mapa[liga].get(r["casa_ext"], r["casa_ext"]), mapa[liga].get(r["fora_ext"], r["fora_ext"])
                mat = mats.get((c, f, r["data"].date())) or cantos.matrizes(m, c, f)
                if c not in m.equipas or f not in m.equipas:
                    continue
                for e, (yh, ya) in (("1p", (r["c1_casa"], r["c1_fora"])),
                                    ("2p", (r["c_casa"] - r["c1_casa"], r["c_fora"] - r["c1_fora"]))):
                    M = mat[e]
                    i, j = np.indices(M.shape)
                    linhas_parte.append({"escopo": e, "esp": float((M * i).sum() + (M * j).sum()), "real": yh + ya,
                                         **{k: (fn(M), cr(int(yh), int(ya))) for k, (fn, cr) in MERCADOS_PARTE.items()}})
    return linhas, linhas_parte


def resumo(linhas, mercados_):
    out = {}
    for k in mercados_:
        P = np.array([l[k][0] for l in linhas])
        y = np.array([l[k][1] for l in linhas])
        out[k] = metricas(P, y)
    out["esperado_medio"] = round(float(np.mean([l["esp"] for l in linhas])), 3)
    out["real_medio"] = round(float(np.mean([l["real"] for l in linhas])), 3)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grelha", action="store_true")
    ap.add_argument("--partes", type=int, default=400, help="máximo de pedidos novos de cantos por parte")
    a = ap.parse_args()
    carregar_env()
    cache = Cache()
    hist, partes = dados(cache, a.partes)
    print(f"Jogos com cantos por parte (API-Football): {len(partes)}")
    if a.grelha:
        for nome, params, k in (("base", None, None), ("Poisson (sem sobredispersão)", None, 1000.0),
                                ("só média da liga", {"reg": 1e5}, None), ("reg 3", {"reg": 3.0}, None),
                                ("reg 12", {"reg": 12.0}, None), ("xi 0.001", {"xi": 0.001}, None),
                                ("xi 0.004", {"xi": 0.004}, None)):
            ls, _ = correr(hist, partes, params, k)
            r = resumo(ls, MERCADOS)
            print(f"{nome}: n={r['ou9.5']['n']} LL O/U9.5 {r['ou9.5']['log_loss']:.4f} O/U10.5 {r['ou10.5']['log_loss']:.4f} "
                  f"mais {r['mais']['log_loss']:.4f} casa4.5 {r['casa4.5']['log_loss']:.4f}", flush=True)
        return
    ls, lp = correr(hist, partes)
    ref, _ = correr(hist, partes, {"reg": 1e5})
    rj, rr = resumo(ls, MERCADOS), resumo(ref, MERCADOS)
    rp = {e: resumo([l for l in lp if l["escopo"] == e], MERCADOS_PARTE) for e in ("1p", "2p") if any(l["escopo"] == e for l in lp)}
    res = {"gerado_em": datetime.now().isoformat(timespec="seconds"), "epocas": EPOCAS_TESTE, "jogo": rj,
           "referencia_media_liga": rr, "partes": rp, "jogos_com_partes": len(partes)}
    (config.PASTA_RELATORIOS / "backtest_cantos.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float),
                                                                  encoding="utf-8")
    L = ["# Backtesting — cantos", "", f"Gerado em {datetime.now():%Y-%m-%d %H:%M}. Ligas: {', '.join(config.LIGAS)}. "
         f"Épocas de teste: {', '.join(EPOCAS_TESTE)}.", "",
         "Método: em cada semana o modelo é treinado só com jogos anteriores. Não há odds de cantos gratuitas; "
         "a referência é um modelo só com a média de cantos da liga (sem forças das equipas).", "",
         "## Jogo completo", "", "| Mercado | Jogos | Log loss | Brier | Erro calib. | Log loss referência |", "|---|---|---|---|---|---|"]
    for k in MERCADOS:
        L.append(f"| {NOMES[k]} | {rj[k]['n']} | {rj[k]['log_loss']:.4f} | {rj[k]['brier']:.4f} | "
                 f"{rj[k]['erro_calibracao']:.4f} | {rr[k]['log_loss']:.4f} |")
    L += ["", f"Cantos por jogo: esperado {rj['esperado_medio']}, real {rj['real_medio']}.", "",
          f"## Por parte (estimativa; {len(partes)} jogos com cantos reais por parte da API-Football)", "",
          "| Parte | Mercado | Jogos | Log loss | Brier | Erro calib. |", "|---|---|---|---|---|---|"]
    nomes_e = {"1p": "1.ª parte", "2p": "2.ª parte"}
    for e, v in rp.items():
        for k in MERCADOS_PARTE:
            L.append(f"| {nomes_e[e]} | {NOMES[k]} | {v[k]['n']} | "
                     f"{v[k]['log_loss']:.4f} | {v[k]['brier']:.4f} | {v[k]['erro_calibracao']:.4f} |")
        L.append(f"| {nomes_e[e]} | Cantos por jogo: esperado {v['esperado_medio']}, real {v['real_medio']} | | | | |")
    L += ["", "## Calibração — total de cantos 9,5 (jogo)", "", "| Intervalo | Nº | Previsto | Observado |", "|---|---|---|---|"]
    for c in rj["ou9.5"]["calibracao"]:
        L.append(f"| {c['intervalo']} | {c['n']} | {c['previsto']:.3f} | {c['observado']:.3f} |")
    (config.PASTA_RELATORIOS / "backtest_cantos.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
