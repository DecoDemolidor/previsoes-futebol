"""Odds de várias casas de apostas antes de cada jogo (API-Football, /odds?fixture=).

A API só tem odds de 1 a 14 dias antes do jogo e apaga-as depois. Cada atualização lê as odds dos
jogos da janela e guarda um resumo por mercado (tabela `odds` da cache); o registo de cada previsão
guarda a última leitura antes do início, para comparar o modelo com o mercado depois do jogo.

Para cada mercado da app com correspondência na API: probabilidade do mercado sem margem (média das
casas com o mercado completo), melhor odd de cada opção e a odd da Betano. São dados das casas, não
do modelo: nunca mudam as probabilidades do modelo.
"""
from __future__ import annotations

import re
import time

import numpy as np

from . import config
from .fontes import apifootball as af

URL = af.API + "/odds?fixture={id}"
IDADE = 2 * 3600        # entre duas atualizações (3 por dia) lê sempre de novo
DESTAQUE = "Betano"     # casa cujas odds a app mostra e põe em "Comparar odds"
MIN_RESERVA = 1500      # como nas recolhas graduais: nunca deixar a quota do dia abaixo disto

R3 = ("Home", "Draw", "Away")
SN = ("Yes", "No")
DUPLA = ("Home/Draw", "Home/Away", "Draw/Away")
# id da aposta na API → (id do mercado na app, escopo, valores da API pela ordem das opções da app)
SIMPLES = {
    1: ("1x2", "jogo", R3), 13: ("1x2", "1p", R3), 3: ("1x2", "2p", R3),
    12: ("dupla", "jogo", DUPLA), 20: ("dupla", "1p", DUPLA), 33: ("dupla", "2p", DUPLA),
    2: ("dnb", "jogo", ("Home", "Away")), 109: ("dnb", "1p", ("Home", "Away")), 182: ("dnb", "2p", ("Home", "Away")),
    8: ("btts", "jogo", SN), 34: ("btts", "1p", SN), 35: ("btts", "2p", SN),
    27: ("zeros_casa", "jogo", SN), 28: ("zeros_fora", "jogo", SN),
    21: ("parimpar", "jogo", ("Odd", "Even")), 22: ("parimpar", "1p", ("Odd", "Even")),
    63: ("parimpar", "2p", ("Odd", "Even")),
    7: ("htft", "jogo", tuple(f"{a}/{b}" for a in R3 for b in R3)),
    11: ("parte_mais", "jogo", ("1st Half", "Draw", "2nd Half")),
    24: ("c_1x2_btts", "jogo", tuple(f"{r}/{s}" for s in SN for r in R3)),
    111: ("duas_partes_casa", "jogo", SN), 112: ("duas_partes_fora", "jogo", SN),
    55: ("c_mais", "jogo", R3),
    340: ("remates_mais", "jogo", R3), 176: ("remates_baliza_mais", "jogo", R3),
}
# apostas com linhas "Over L" / "Under L" → (id do mercado com {L}, escopo)
LINHAS = {
    5: ("ou{L}", "jogo"), 6: ("ou{L}", "1p"), 26: ("ou{L}", "2p"),
    16: ("eq_casa_{L}", "jogo"), 17: ("eq_fora_{L}", "jogo"),
    105: ("eq_casa_{L}", "1p"), 106: ("eq_fora_{L}", "1p"), 107: ("eq_casa_{L}", "2p"), 108: ("eq_fora_{L}", "2p"),
    45: ("c_ou{L}", "jogo"), 77: ("c_ou{L}", "1p"),
    57: ("c_eq_casa_{L}", "jogo"), 58: ("c_eq_fora_{L}", "jogo"),
    80: ("cartoes_ou{L}", "jogo"), 82: ("cartoes_eq_casa_{L}", "jogo"), 83: ("cartoes_eq_fora_{L}", "jogo"),
    211: ("remates_ou{L}", "jogo"), 87: ("remates_baliza_ou{L}", "jogo"),
}
RE_LINHA = re.compile(r"^(Over|Under)\s+([0-9]+(?:\.[0-9]+)?)$")
RE_RES_TOTAL = re.compile(r"^(Home|Draw|Away)/(Over|Under)\s+([0-9]+(?:\.[0-9]+)?)$")
RE_TOTAL_BTTS = re.compile(r"^(o|u)/(yes|no)\s+([0-9]+(?:\.[0-9]+)?)$")
RE_HANDICAP = re.compile(r"^(Home|Away)\s+([+-]?[0-9]+(?:\.[0-9]+)?)$")


def _meia(x: float) -> bool:
    """Só linhas x,5 (as outras podem dar reembolso, que os mercados da app não têm)."""
    return abs(x * 2 - round(x * 2)) < 1e-9 and round(x * 2) % 2 == 1


def _odd(v) -> float | None:
    try:
        o = float(v)
    except (TypeError, ValueError):
        return None
    return o if o > 1.0 else None


def mercados_casa(bets: list[dict]) -> dict[str, list[float]]:
    """Apostas de uma casa → {"mercado|escopo": odds pela ordem das opções da app} (só mercados completos)."""
    out: dict[str, list[float]] = {}
    for b in bets or []:
        bid = b.get("id")
        vals: dict[str, float] = {}
        for v in b.get("values") or []:
            o = _odd(v.get("odd"))
            if o:
                vals.setdefault(str(v.get("value")).strip(), o)
        if bid in SIMPLES:
            mid, e, ops = SIMPLES[bid]
            if all(o in vals for o in ops):
                out.setdefault(f"{mid}|{e}", [vals[o] for o in ops])
        elif bid in LINHAS:
            pref, e = LINHAS[bid]
            lados: dict[float, dict[str, float]] = {}
            for t, o in vals.items():
                m = RE_LINHA.match(t)
                if m:
                    lados.setdefault(float(m.group(2)), {})[m.group(1)] = o
            for L, d in lados.items():
                if _meia(L) and "Over" in d and "Under" in d:
                    out.setdefault(f"{pref.format(L=L)}|{e}", [d["Over"], d["Under"]])
        elif bid == 25:   # resultado + total de golos
            g: dict[float, dict[tuple, float]] = {}
            for t, o in vals.items():
                m = RE_RES_TOTAL.match(t)
                if m:
                    g.setdefault(float(m.group(3)), {})[(m.group(1), m.group(2))] = o
            for L, d in g.items():
                ordem = [(r, "Over") for r in R3] + [(r, "Under") for r in R3]
                if _meia(L) and all(k in d for k in ordem):
                    out.setdefault(f"c_1x2_ou{L}|jogo", [d[k] for k in ordem])
        elif bid == 49:   # total de golos + ambas marcam
            g = {}
            for t, o in vals.items():
                m = RE_TOTAL_BTTS.match(t)
                if m:
                    g.setdefault(float(m.group(3)), {})[(m.group(1), m.group(2))] = o
            for L, d in g.items():
                ordem = [("o", "yes"), ("u", "yes"), ("o", "no"), ("u", "no")]
                if _meia(L) and all(k in d for k in ordem):
                    out.setdefault(f"c_btts_ou{L}|jogo", [d[k] for k in ordem])
        elif bid == 56:   # handicap de cantos (asiático; só linhas x,5 = sem reembolso)
            d: dict[tuple, float] = {}
            for t, o in vals.items():
                m = RE_HANDICAP.match(t)
                if m:
                    d[(m.group(1), float(m.group(2)))] = o
            for (lado, h), o in d.items():
                if lado == "Home" and _meia(h) and ("Away", -h) in d:
                    out.setdefault(f"c_hc{h}|jogo", [o, d[("Away", -h)]])
    return out


def resumir(resp: dict) -> dict:
    """Um jogo da resposta de /odds → {"atualizado", "casas", "mercados": {chave: {p, n, max, betano?}}}.
    p = média das probabilidades sem margem (normalização proporcional) das casas com o mercado completo."""
    por_mercado: dict[str, list[tuple[str, list[float]]]] = {}
    casas = set()
    for bk in resp.get("bookmakers") or []:
        nome = str(bk.get("name"))
        casas.add(nome)
        for k, odds in mercados_casa(bk.get("bets") or []).items():
            por_mercado.setdefault(k, []).append((nome, odds))
    out = {}
    for k, lst in por_mercado.items():
        alvo = 2.0 if k.startswith("dupla|") else 1.0     # dupla hipótese: as opções somam 2
        P = [(1 / np.array(o)) * alvo / (1 / np.array(o)).sum() for _, o in lst]
        d = {"p": [round(float(x), 4) for x in np.mean(P, axis=0)], "n": len(lst),
             "max": [round(float(x), 2) for x in np.max([o for _, o in lst], axis=0)]}
        bet = next((o for nm, o in lst if nm == DESTAQUE), None)
        if bet:
            d["betano"] = [round(float(x), 2) for x in bet]
        out[k] = d
    return {"atualizado": resp.get("update"), "casas": sorted(casas), "mercados": out}


def recolher(cache, ids) -> tuple[dict[int, dict], dict]:
    """Odds dos jogos `ids` (id da API, só jogos ainda por começar). Lê de novo o que tiver mais de
    2 h; sem chave, a poupar ou com pouca quota, usa só o que está guardado."""
    ids = sorted({int(i) for i in ids})
    guard = cache.odds_obter(ids)
    agora = time.time()
    falta = [i for i in ids if i not in guard or agora - guard[i][1] >= IDADE]
    novos, pedidos, erro = {}, 0, None
    if falta and not config.POUPAR and af.chave():
        r = af.restantes(cache)
        if r is not None and r - len(falta) < MIN_RESERVA:
            erro = f"quota baixa ({r} pedidos)"
            falta = []
        for i in falta:
            try:
                d, _ = af.pedir(cache, URL.format(id=i), 0, guardar=False)
            except Exception as e:  # noqa: BLE001  (fica com a leitura anterior, se houver)
                erro = f"{type(e).__name__}: {e}"
                break
            pedidos += 1
            resp = d.get("response") or []
            if resp:
                novos[i] = resumir(resp[0])
        cache.odds_guardar(novos)
    out = {i: g[0] for i, g in guard.items()}
    out.update(novos)
    return out, {"jogos": len(ids), "com_odds": len(out), "pedidos": pedidos, "erro": erro}


def aplicar(lista: list[dict], resumo: dict | None) -> dict[str, list[float]]:
    """Junta o mercado da API a cada mercado da app com correspondência (campo "mercado") e devolve
    {"<mercado>_<escopo>": p} para o registo da previsão."""
    reg = {}
    if not resumo:
        return reg
    ms = resumo.get("mercados") or {}
    for m in lista:
        d = ms.get(f"{m['id']}|{m['escopo']}")
        if d and len(d["p"]) == len(m["opcoes"]):
            m["mercado"] = d
            reg[f"{m['id']}_{m['escopo']}"] = d["p"]
    return reg
