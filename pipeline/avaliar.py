"""Autoavaliação: compara as previsões registadas antes de cada jogo com os resultados reais.

Lê estado/registo/**.json (previsões congeladas no início de cada jogo), procura o resultado
(intervalo e final) nos dados históricos já carregados e calcula as mesmas métricas do
backtesting (log loss, Brier, calibração, golos esperados vs reais), por parte e no total.
Comparação com o mercado: odds de fecho do football-data.co.uk (1X2 e mais/menos 2,5 das 8 ligas)
ou, sem elas, a última leitura das odds das casas antes do jogo (API-Football, no registo).
Resultado: estado/avaliacao.json, publicado na página "Fiabilidade".
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, mercados
from .backtest import _odds_validas, _probs, _resultado, _sem_margem, resumir


def _carregar_registos(raiz: Path) -> list[dict]:
    out = []
    for p in sorted((raiz / "registo").rglob("*.json")):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            continue
    return out


def _procurar(hist: pd.DataFrame, reg: dict):
    """Linha do resultado real do jogo registado (mesmas equipas, data ±1 dia)."""
    if hist is None or hist.empty:
        return None
    d = datetime.fromisoformat(reg["data"])
    c = hist[(hist["casa"] == reg["casa"]) & (hist["fora"] == reg["fora"])]
    c = c[(c["data"] >= pd.Timestamp(d - timedelta(days=1))) & (c["data"] <= pd.Timestamp(d + timedelta(days=1)))]
    c = c.dropna(subset=["golos_casa", "golos_fora", "int_casa", "int_fora"])
    return None if c.empty else c.iloc[0]


MIN_MARCADORES = 30   # jogos com marcadores avaliados antes de mostrar a calibração


def _chave(liga: str, casa: str, fora: str, data) -> tuple:
    return liga, casa, fora, pd.Timestamp(data).date()


def avaliar_marcadores(regs: list[dict], eventos_fn, ids_cal: dict | None = None) -> dict | None:
    """Probabilidades de marcar registadas antes do jogo vs quem marcou (golos de cada jogador nos
    eventos do jogo; autogolos não contam). Só os jogadores com pelo menos 2 % ficam no registo."""
    ids_cal = ids_cal or {}
    alvo = {}
    for reg in regs:
        i = reg.get("id_ext") or ids_cal.get(_chave(reg["liga"], reg["casa"], reg["fora"], reg["data"]))
        if i is not None:
            alvo[int(i)] = reg
    if not alvo:
        return None
    ev = eventos_fn(list(alvo))
    p_jogo, y_jogo, p_1p, y_1p, p_sej, y_sej = [], [], [], [], [], []
    n_jogos, sem_eventos, fora_lista, golos_tot = 0, 0, 0, 0
    for i, reg in alvo.items():
        e = ev.get(i)
        golos = (reg.get("_final") or [None, None])
        if not e or not e.get("tem_eventos"):
            sem_eventos += 1
            continue
        g90 = [g for g in e["golos"] if g[2] < 91]    # 90+5 fica 90.05; o prolongamento não conta
        if golos[0] is not None and len(g90) != golos[0] + golos[1]:
            sem_eventos += 1          # eventos incompletos (ex.: golo sem autor): não se avalia
            continue
        n_jogos += 1
        marc = {}
        marc1 = {}
        for jog, _eq, minuto, tipo in g90:
            if tipo == "A" or jog is None:
                continue
            golos_tot += 1
            marc[int(jog)] = marc.get(int(jog), 0) + 1
            if minuto < 46:          # 45+2 fica 45.02 (ainda 1.ª parte)
                marc1[int(jog)] = 1
        listados = set()
        jogou = set(e.get("jogadores") or e.get("minutos") or {})   # quem entrou em campo
        for lado in ("casa", "fora"):
            for x in reg["marcadores"].get(lado, []):
                jid, l1, l2 = int(x[0]), x[1], x[2]
                pres = x[3] if len(x) > 3 else None
                listados.add(jid)
                y = 1.0 if marc.get(jid) else 0.0
                p_jogo.append(1 - np.exp(-(l1 + l2)))
                y_jogo.append(y)
                p_1p.append(1 - np.exp(-l1))
                y_1p.append(1.0 if marc1.get(jid) else 0.0)
                if pres and str(jid) in jogou:
                    p_sej.append(1 - np.exp(-(l1 + l2) / min(1.0, max(0.05, pres))))
                    y_sej.append(y)
        fora_lista += sum(v for j, v in marc.items() if j not in listados)
    if not n_jogos:
        return {"jogos": 0, "sem_eventos": sem_eventos}
    from . import marcadores
    out = {"jogos": n_jogos, "sem_eventos": sem_eventos, "jogador_jogo": len(p_jogo),
           "marcadores_esperados": round(float(np.sum(p_jogo)), 1), "marcadores_reais": int(np.sum(y_jogo)),
           "golos_jogadores": golos_tot, "golos_fora_da_lista": fora_lista,
           "jogo": marcadores.metricas(p_jogo, y_jogo, min_faixa=20),
           "1p": marcadores.metricas(p_1p, y_1p, min_faixa=20),
           "suficiente": n_jogos >= MIN_MARCADORES}
    if p_sej:
        out["se_jogar"] = marcadores.metricas(p_sej, y_sej, min_faixa=20)
    return out


DIAS_RESULTADOS = 30   # página "Resultados" da app


def resultados_recentes(hist: dict[str, pd.DataFrame], raiz: Path | None = None, agora: datetime | None = None,
                        dias: int = DIAS_RESULTADOS) -> dict:
    """Resultados dos últimos `dias` dias de todas as competições, cada um com a previsão que a app
    publicou antes do jogo, se existir no registo (congelada no início do jogo). Nada é recalculado
    depois do jogo: sem registo, o jogo aparece só com o resultado."""
    from .prever import id_jogo
    raiz = raiz or config.PASTA_ESTADO
    agora = agora or config.agora()
    limite = pd.Timestamp(agora - timedelta(days=dias))
    regs: dict[tuple, list[dict]] = {}
    for reg in _carregar_registos(raiz):
        regs.setdefault((reg["liga"], reg["casa"], reg["fora"]), []).append(reg)
    jogos: dict[str, dict] = {}
    for liga, h in hist.items():
        if h is None or h.empty:
            continue
        rec = h[(h["data"] >= limite) & (h["data"] <= pd.Timestamp(agora))]
        rec = rec.dropna(subset=["golos_casa", "golos_fora", "int_casa", "int_fora"])
        for _, r in rec.iterrows():
            d = pd.Timestamp(r["data"])
            j = {"id": id_jogo(liga, d, r["casa"], r["fora"]), "liga": liga, "data": d.isoformat(),
                 "casa": r["casa"], "fora": r["fora"],
                 "int": [int(r["int_casa"]), int(r["int_fora"])], "final": [int(r["golos_casa"]), int(r["golos_fora"])]}
            cr = [r.get("cantos_casa"), r.get("cantos_fora")]
            if all(x is not None and pd.notna(x) for x in cr):
                j["cantos"] = [int(cr[0]), int(cr[1])]
            cand = [g for g in regs.get((liga, r["casa"], r["fora"]), [])
                    if abs(pd.Timestamp(datetime.fromisoformat(g["data"])) - d) <= pd.Timedelta(days=1)]
            if cand:
                g = cand[0]
                p = {"registado_em": g.get("registado_em"), "versao": g.get("versao"),
                     "p1x2": {e: [round(float(x), 4) for x in g["p1x2"][e]] for e in mercados.ESCOPOS},
                     "esperados": {e: [round(float(x), 2) for x in g["esperados"][e]] for e in mercados.ESCOPOS}}
                for k in ("over25", "btts"):
                    if g.get(k) is not None:
                        p[k] = round(float(g[k]), 4)
                if g.get("cantos"):
                    p["cantos"] = round(float(sum(g["cantos"]["medias"])), 1)
                j["previsao"] = p
            jogos[j["id"]] = j
    lista = sorted(jogos.values(), key=lambda j: j["data"], reverse=True)
    return {"gerado_em": agora.isoformat(timespec="seconds"), "dias": dias, "jogos": lista}


def avaliar(hist: dict[str, pd.DataFrame], raiz: Path | None = None, agora: datetime | None = None,
            eventos_fn=None, ids_cal: dict | None = None) -> dict | None:
    """eventos_fn(ids) → {id: eventos do jogo} (golos por jogador) para avaliar os marcadores;
    ids_cal: {(liga, casa, fora, dia): id do jogo na API} para registos antigos sem id_ext."""
    raiz = raiz or config.PASTA_ESTADO
    agora = agora or config.agora()
    linhas, jogos, pendentes = [], [], 0
    cantos_esp, cantos_real = [], []
    regs_marc = []
    for reg in _carregar_registos(raiz):
        if datetime.fromisoformat(reg["data"]) > agora:
            continue
        r = _procurar(hist.get(reg["liga"]), reg)
        if r is None:
            pendentes += 1
            continue
        mat = mercados.matrizes(reg["taxas"], config.MODELO["max_golos_parte"])
        res = _resultado(r["golos_casa"], r["golos_fora"], r["int_casa"], r["int_fora"])
        linha = {"liga": reg["liga"], "probs": _probs(mat), "res": res,
                 "esp": {e: mercados.esperados(mat[e]) for e in mercados.ESCOPOS},
                 "golos": {"1p": (r["int_casa"], r["int_fora"]),
                           "2p": (r["golos_casa"] - r["int_casa"], r["golos_fora"] - r["int_fora"]),
                           "jogo": (r["golos_casa"], r["golos_fora"])}}
        f1x2 = [r.get("fecho_1"), r.get("fecho_x"), r.get("fecho_2")]
        if _odds_validas(f1x2):
            linha["mercado_1x2_jogo"] = _sem_margem(f1x2)
        fou = [r.get("fecho_over25"), r.get("fecho_under25")]
        if _odds_validas(fou):
            linha["mercado_ou2.5_jogo"] = _sem_margem(fou)
        # sem odds de fecho (europeias, Saudita, mercados por parte): a última leitura das odds das
        # casas antes do jogo, guardada no registo (odds_api; média sem margem)
        for k, p in (reg.get("mercado") or {}).items():
            if k in linha["probs"] and f"mercado_{k}" not in linha and len(p) == len(linha["probs"][k]):
                linha[f"mercado_{k}"] = np.asarray(p, float)
        linhas.append(linha)
        cr = [r.get("cantos_casa"), r.get("cantos_fora")]
        if reg.get("cantos") and all(x is not None and pd.notna(x) for x in cr):
            cantos_esp.append(sum(reg["cantos"]["medias"]))
            cantos_real.append(float(cr[0]) + float(cr[1]))
        if reg.get("marcadores"):
            regs_marc.append({**reg, "_final": [int(r["golos_casa"]), int(r["golos_fora"])]})
        p = linha["probs"]
        jogos.append({
            "id": reg["id"], "liga": reg["liga"], "data": reg["data"], "casa": reg["casa"], "fora": reg["fora"],
            "intervalo": [int(r["int_casa"]), int(r["int_fora"])], "final": [int(r["golos_casa"]), int(r["golos_fora"])],
            "esperados": [round(x, 2) for x in linha["esp"]["jogo"]],
            "p1x2": [round(float(x), 4) for x in p["1x2_jogo"]],
            "acertou_1x2": bool(int(p["1x2_jogo"].argmax()) == res["1x2_jogo"]),
            "p_resultado_real": round(float(p["1x2_jogo"][res["1x2_jogo"]]), 4),
        })
    if not linhas:
        out = {"gerado_em": agora.isoformat(timespec="seconds"), "n_jogos": 0, "pendentes": pendentes}
    else:
        out = {"gerado_em": agora.isoformat(timespec="seconds"), "n_jogos": len(linhas), "pendentes": pendentes,
               **resumir(linhas, por_liga=False),
               "jogos": sorted(jogos, key=lambda j: j["data"], reverse=True)[:60]}
        out.pop("ligas", None)
        if cantos_esp:
            e, r_ = np.array(cantos_esp), np.array(cantos_real)
            out["cantos_esperados"] = {"jogo": {"n": len(e), "esperado_medio": round(float(e.mean()), 3),
                                                "real_medio": round(float(r_.mean()), 3),
                                                "erro_medio_absoluto": round(float(np.mean(np.abs(e - r_))), 3)}}
    if regs_marc and eventos_fn is not None:
        try:
            m = avaliar_marcadores(regs_marc, eventos_fn, ids_cal)
        except Exception as e:  # noqa: BLE001  (a avaliação dos golos não depende desta)
            m = {"erro": f"{type(e).__name__}: {e}"}
        if m:
            out["marcadores"] = m
    raiz.mkdir(parents=True, exist_ok=True)
    (raiz / "avaliacao.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float),
                                         encoding="utf-8")
    return out
