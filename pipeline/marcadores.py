"""Marcadores (fase 7): reparte os golos esperados de cada equipa pelos seus jogadores.

Para cada jogador (estatísticas da época na liga nacional, plantel atual):
  golos efetivos = (1 − w)·golos + w·remates à baliza·conversão da liga   (w = peso_remates;
                   os remates à baliza estabilizam a amostra pequena, como um xG simples)
  taxa por 90'   = (golos efetivos + k·taxa média da posição) / (minutos/90 + k)   (encolhimento)
  quota de minutos = minutos / (90 × jogos da equipa)            → minutos esperados no jogo
  peso = taxa por 90' × quota de minutos

Num jogo, com os golos esperados da equipa em cada parte (λ1, λ2, do modelo de golos):
  λ_jogador,parte = λ_parte × (1 − autogolos) × peso / Σ pesos dos jogadores disponíveis
Os jogadores lesionados ou castigados (e os marcados à mão como ausentes) ficam com 0 e o seu peso
é redistribuído pelos restantes. Golos de cada jogador ~ Poisson:
  marcar (jogo / 1.ª / 2.ª parte) = 1 − e^(−λ);   2+ golos = 1 − e^(−λ)(1 + λ)
  se jogar = 1 − e^(−λ/presença)   (presença = fração dos jogos da equipa em que entrou em campo;
     é a probabilidade que interessa para "marca a qualquer momento": aposta anulada se não jogar)
  primeiro marcador = (λ1/Λ1)(1 − P0₁) + P0₁(λ2/Λ2)(1 − P0₂)
     Λ = golos esperados das duas equipas na parte; P0 = P(0-0 na parte) do modelo de golos.
  Assim primeiro marcador (todos) + autogolo + "sem golos" = 100 %.
A app repete estas contas no telemóvel quando se marcam ausências à mão (web/app.js).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

PARAMS = {
    # força do encolhimento para a média da posição (10 jogos completos): grelha 200/450/900 ×
    # remates 0/0,5/0,75 escolhida em 2024/25 e confirmada em 2025/26 e 2026/27 (backtest_marcadores)
    "prior_minutos": 900.0,
    "peso_remates": 0.5,
    "autogolos": 0.03,        # fração típica dos golos que são autogolos nas ligas europeias
    "min_jogos_equipa": 3,    # antes disto a época tem poucos dados: marcadores indisponíveis
}
POSICOES = {"Goalkeeper": "GR", "Defender": "DEF", "Midfielder": "MED", "Attacker": "AV"}
PRESENCA_MIN = 0.05
FAIXAS = [0, 0.05, 0.10, 0.15, 0.20, 0.30, 0.40, 1.01]   # calibração das probabilidades de marcar


def metricas(p, y, min_faixa: int = 30) -> dict:
    """Log loss, Brier e calibração de probabilidades de marcar (p) contra o que aconteceu (y = 0/1)."""
    p = np.clip(np.asarray(p, float), 1e-12, 1 - 1e-12)
    y = np.asarray(y, float)
    cal = []
    for a, b in zip(FAIXAS[:-1], FAIXAS[1:]):
        m = (p >= a) & (p < b)
        if m.sum() >= min_faixa:
            cal.append({"intervalo": f"{a * 100:.0f}–{min(b, 1) * 100:.0f}%", "n": int(m.sum()),
                        "previsto": round(float(p[m].mean()), 4), "observado": round(float(y[m].mean()), 4)})
    erro = sum(c["n"] * abs(c["previsto"] - c["observado"]) for c in cal) / max(1, sum(c["n"] for c in cal))
    return {"n": int(len(p)), "log_loss": round(float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))), 5),
            "brier": round(float(np.mean((p - y) ** 2)), 5), "previsto_medio": round(float(p.mean()), 4),
            "observado": round(float(y.mean()), 4), "erro_calibracao": round(float(erro), 4), "calibracao": cal}


def taxas_liga(df: pd.DataFrame, params: dict | None = None) -> tuple[float, dict[str, float]]:
    """(conversão remates à baliza → golos, taxa média por 90' de cada posição) de uma liga."""
    p = {**PARAMS, **(params or {})}
    conv = df["golos"].sum() / max(1.0, df["remates_baliza"].sum())
    ef = (1 - p["peso_remates"]) * df["golos"] + p["peso_remates"] * df["remates_baliza"] * conv
    t = pd.DataFrame({"pos": df["posicao"], "ef": ef, "n90": df["minutos"] / 90})
    g = t.groupby("pos")[["ef", "n90"]].sum()
    return float(conv), {k: float(v.ef / v.n90) for k, v in g.iterrows() if v.n90 > 0}


def pesos_equipa(df_liga: pd.DataFrame, equipa_id: int, plantel: set[int] | None = None,
                 params: dict | None = None, taxas: tuple | None = None) -> pd.DataFrame | None:
    """Peso de golo de cada jogador da equipa (ver o topo do ficheiro). None se houver poucos dados."""
    p = {**PARAMS, **(params or {})}
    d = df_liga[df_liga["equipa_id"] == int(equipa_id)].copy()
    if d.empty:
        return None
    jogos_eq = d["minutos"].sum() / 990.0   # 11 jogadores × 90' por jogo (inclui quem já saiu)
    if jogos_eq < p["min_jogos_equipa"]:
        return None
    if plantel:
        d = d[d["jogador_id"].isin(plantel)]
    if d.empty:
        return None
    conv, prior = taxas or taxas_liga(df_liga, p)
    media = sum(prior.values()) / max(1, len(prior))
    k = p["prior_minutos"] / 90
    ef = (1 - p["peso_remates"]) * d["golos"] + p["peso_remates"] * d["remates_baliza"] * conv
    pr = d["posicao"].map(prior).fillna(media)
    d["taxa90"] = (ef + k * pr) / (d["minutos"] / 90 + k)
    d["quota"] = (d["minutos"] / (90 * jogos_eq)).clip(0, 1)
    d["peso"] = d["taxa90"] * d["quota"]
    # fração dos jogos da equipa em que entrou em campo: "se jogar" = 1 − e^(−λ/presença)
    d["presenca"] = (d["jogos"] / jogos_eq).clip(PRESENCA_MIN, 1)
    d["pos"] = d["posicao"].map(POSICOES).fillna("?")
    return d.sort_values("peso", ascending=False).reset_index(drop=True)


def fracao_ausente(jogadores: list[dict] | None) -> float | None:
    """Parte do contributo de golo esperado da equipa (Σ pesos) que está lesionada ou castigada."""
    if not jogadores:
        return None
    w = sum(j["peso"] for j in jogadores)
    return sum(j["peso"] for j in jogadores if j["estado"] == "fora") / w if w > 0 else None


def ajustar_por_ausencias(t: dict, jogadores: dict, beta: float, limite: float) -> tuple[dict, dict]:
    """Golos esperados de cada equipa × e^(β·x), x = fracao_ausente (validado em backtest_marcadores).
    Só as ausências da lista oficial / castigos calculados; as marcadas à mão no telemóvel não contam."""
    t = dict(t)
    info = {}
    for lado, ks in (("casa", ("l1", "l2")), ("fora", ("m1", "m2"))):
        x = fracao_ausente(jogadores.get(lado))
        if x is None:
            continue
        f = math.exp(max(-limite, min(limite, beta * x)))
        for k in ks:
            t[k] *= f
        info[lado] = {"fracao": round(x, 4), "ajuste": round(f - 1, 4),
                      "ausentes": sum(1 for j in jogadores[lado] if j["estado"] == "fora")}
    return t, info


def lista_equipa(pesos: pd.DataFrame, ausencias: dict[int, tuple[str, str]]) -> list[dict]:
    """Jogadores para o JSON do jogo (a app recalcula a partir daqui com ausências manuais)."""
    out = []
    for _, r in pesos.iterrows():
        est, mot = ausencias.get(int(r["jogador_id"]), (None, None))
        out.append({"id": int(r["jogador_id"]), "nome": r["nome"], "pos": r["pos"],
                    "peso": round(float(r["peso"]), 6), "min": int(round(90 * r["quota"])),
                    "pres": round(float(r["presenca"]), 3),
                    "golos": int(r["golos"]), "jogos": int(r["jogos"]),
                    "estado": est, "motivo": mot})
    return out


def calcular(equipas: dict, p00: tuple[float, float], autogolos: float,
             fora_manual: set[int] | None = None) -> dict:
    """Probabilidades de cada jogador. equipas = {"casa"|"fora": {"lam": [λ1, λ2], "jogadores": [...]}}.
    Devolve {lado: [ {id, l1, l2, jogo, p1, p2, mais2, primeiro} ]} + "primeiro_outros"."""
    fora_manual = fora_manual or set()
    lam_tot = [sum(equipas[s]["lam"][h] for s in equipas) for h in (0, 1)]
    out: dict = {}
    for lado, e in equipas.items():
        disp = {j["id"] for j in e["jogadores"] if j["estado"] != "fora" and j["id"] not in fora_manual}
        W = sum(j["peso"] for j in e["jogadores"] if j["id"] in disp)
        res = []
        for j in e["jogadores"]:
            ok = j["id"] in disp and W > 0
            l1 = e["lam"][0] * (1 - autogolos) * j["peso"] / W if ok else 0.0
            l2 = e["lam"][1] * (1 - autogolos) * j["peso"] / W if ok else 0.0
            lt = l1 + l2
            prim = ((l1 / lam_tot[0]) * (1 - p00[0]) if lam_tot[0] > 0 else 0.0) \
                + p00[0] * ((l2 / lam_tot[1]) * (1 - p00[1]) if lam_tot[1] > 0 else 0.0)
            pres = min(1.0, max(PRESENCA_MIN, j.get("pres") or 1.0))
            res.append({"id": j["id"], "l1": l1, "l2": l2, "jogo": 1 - math.exp(-lt),
                        "se_jogar": 1 - math.exp(-lt / pres),
                        "p1": 1 - math.exp(-l1), "p2": 1 - math.exp(-l2),
                        "mais2": 1 - math.exp(-lt) * (1 + lt), "primeiro": prim})
        out[lado] = res
    sem = p00[0] * p00[1]
    out["primeiro_outros"] = {"autogolo": autogolos * (1 - sem), "sem_golos": sem}
    return out
