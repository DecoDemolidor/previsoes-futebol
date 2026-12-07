"""Modelo de golos Dixon-Coles por partes do jogo.

Cada parte (1.ª e 2.ª) tem o seu próprio modelo de Poisson:

    log λ_p (golos da casa) = α_p + γ_p + A_casa + s_p·a_casa − D_fora − s_p·d_fora
    log μ_p (golos de fora) = α_p        + A_fora + s_p·a_fora − D_casa − s_p·d_casa

  α_p   nível de golos da liga nessa parte        γ_p   vantagem de jogar em casa nessa parte
  A, D  força de ataque e de defesa da equipa      s_p   +1 na 1.ª parte, −1 na 2.ª
  a, d  desvio da equipa entre partes (equipas que rendem mais numa das partes), encolhido
        para zero por penalização, para não reagir ao ruído.

Os jogos são ponderados por exp(−ξ·dias) (mais peso aos recentes). Depois do ajuste de
Poisson, estima-se a correção de Dixon-Coles (ρ) para os resultados baixos de cada parte.
O jogo completo é a soma das duas partes, por isso parte + parte = jogo por construção.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import minimize, minimize_scalar

from . import config


@dataclass
class ModeloLiga:
    liga: str
    equipas: list[str]
    A: np.ndarray
    D: np.ndarray
    a: np.ndarray
    d: np.ndarray
    alfa: np.ndarray      # [α_1, α_2]
    gama: np.ndarray      # [γ_1, γ_2]
    rho: np.ndarray       # [ρ_1, ρ_2]
    peso_equipa: dict[str, float] = field(default_factory=dict)  # nº de jogos ponderado
    novas: set[str] = field(default_factory=set)
    data_treino: str = ""
    n_jogos: int = 0
    esticar: float = 1.0
    convergiu: bool = True
    forca_grupo: dict[str, float] = field(default_factory=dict)  # força de cada liga (modelo europeu)

    def _idx(self, eq: str):
        return self.equipas.index(eq) if eq in self.equipas else None

    def _forca(self, eq: str):
        """(A, D, a, d) da equipa; uma equipa desconhecida recebe a força de uma promovida."""
        i = self._idx(eq)
        if i is None:
            p = config.MODELO
            return p["prior_novo_ataque"], p["prior_novo_defesa"], 0.0, 0.0
        return self.A[i], self.D[i], self.a[i], self.d[i]

    def taxas(self, casa: str, fora: str, neutro: bool = False) -> dict:
        """Golos esperados por parte: {'l1','m1','l2','m2','rho1','rho2'}.
        Com neutro=True (ex.: final europeia) não há vantagem de jogar em casa."""
        Ac, Dc, ac, dc = self._forca(casa)
        Af, Df, af, df = self._forca(fora)
        e = self.esticar  # corrige o encolhimento das forças pela regularização (afinado no backtesting)
        out = {}
        for p, s in ((1, 1.0), (2, -1.0)):
            k = p - 1
            g = 0.0 if neutro else self.gama[k]
            out[f"l{p}"] = float(np.exp(self.alfa[k] + g + e * (Ac + s * ac - Df - s * df)))
            out[f"m{p}"] = float(np.exp(self.alfa[k] + e * (Af + s * af - Dc - s * dc)))
            out[f"rho{p}"] = float(self.rho[k])
        return out

    def poucos_dados(self, eq: str) -> bool:
        return self.peso_equipa.get(eq, 0.0) < 5.0


def _tau(x, y, l, m, rho):
    t = np.ones_like(l)
    t = np.where((x == 0) & (y == 0), 1 - l * m * rho, t)
    t = np.where((x == 0) & (y == 1), 1 + l * rho, t)
    t = np.where((x == 1) & (y == 0), 1 + m * rho, t)
    t = np.where((x == 1) & (y == 1), 1 - rho, t)
    return t


def ajustar(jogos: pd.DataFrame, liga: str, ate: pd.Timestamp, params: dict | None = None,
            novas: set[str] | None = None, grupos: dict[str, str] | None = None) -> ModeloLiga:
    """Ajusta o modelo com os jogos anteriores a `ate` (colunas: data, casa, fora,
    golos_casa, golos_fora, int_casa, int_fora; opcional: neutro).

    `grupos` (equipa → liga nacional) ativa o modelo entre ligas das competições europeias:
    cada liga tem uma força própria (ataque e defesa), estimada sobretudo pelos jogos europeus,
    e cada equipa é um desvio em relação à sua liga. Assim a penalização das equipas puxa-as
    para a média da SUA liga e não para a média geral (que inflacionaria as ligas fracas)."""
    p = {**config.MODELO, **(params or {})}
    j = jogos[(jogos["data"] < ate)].dropna(subset=["int_casa", "int_fora", "golos_casa", "golos_fora"])
    if len(j) < 30:
        raise ValueError(f"{liga}: poucos jogos para treinar ({len(j)})")
    equipas = sorted(set(j["casa"]) | set(j["fora"]))
    n = len(equipas)
    pos = {e: i for i, e in enumerate(equipas)}
    hi = j["casa"].map(pos).to_numpy()
    ai = j["fora"].map(pos).to_numpy()
    dias = (ate - j["data"]).dt.total_seconds().to_numpy() / 86400.0
    w = np.exp(-p["xi"] * dias)
    hw = 1.0 - (j["neutro"].fillna(False).astype(float).to_numpy() if "neutro" in j else np.zeros(len(j)))
    if grupos:
        nomes_g = sorted({grupos.get(e, "?") for e in equipas})
        gpos = {g: i for i, g in enumerate(nomes_g)}
        gi = np.array([gpos[grupos.get(e, "?")] for e in equipas])
    else:
        gi = np.zeros(n, dtype=int)
    ng = int(gi.max()) + 1 if grupos else 0   # sem grupos: não há parâmetros de liga
    rg = p.get("reg_grupo", 0.5)

    yh1 = j["int_casa"].to_numpy(float)
    ya1 = j["int_fora"].to_numpy(float)
    yh2 = np.clip(j["golos_casa"].to_numpy(float) - yh1, 0, None)
    ya2 = np.clip(j["golos_fora"].to_numpy(float) - ya1, 0, None)
    golos_reais = (yh1, ya1, yh2, ya2)  # a correção de Dixon-Coles usa sempre os golos reais

    # Alvo "suavizado": mistura os golos com uma medida menos aleatória da qualidade das
    # oportunidades (xG quando existe; senão remates à baliza × taxa de conversão da liga).
    ws = p.get("peso_remates", 0.0)
    if ws > 0 and {"rb_casa", "rb_fora"} <= set(j.columns):
        gh, ga = yh1 + yh2, ya1 + ya2
        sh, sa = j["rb_casa"].to_numpy(float), j["rb_fora"].to_numpy(float)
        ok = np.isfinite(sh) & np.isfinite(sa)
        if ok.sum() > 50:
            conv = np.sum(w[ok] * (gh[ok] + ga[ok])) / max(np.sum(w[ok] * (sh[ok] + sa[ok])), 1e-9)
            xh = j["xg_casa"].to_numpy(float) if "xg_casa" in j else np.full(len(j), np.nan)
            xa = j["xg_fora"].to_numpy(float) if "xg_fora" in j else np.full(len(j), np.nan)
            ph = np.where(np.isfinite(xh), xh, conv * sh)
            pa = np.where(np.isfinite(xa), xa, conv * sa)
            val = np.isfinite(ph) & np.isfinite(pa)
            f1 = np.sum(w * (yh1 + ya1)) / max(np.sum(w * (gh + ga)), 1e-9)  # fração dos golos na 1.ª parte
            mix = lambda y, prox, fr: np.where(val, (1 - ws) * y + ws * np.nan_to_num(prox) * fr, y)
            yh1, ya1 = mix(yh1, ph, f1), mix(ya1, pa, f1)
            yh2, ya2 = mix(yh2, ph, 1 - f1), mix(ya2, pa, 1 - f1)

    novas = set(novas or ())
    mA = np.array([p["prior_novo_ataque"] if e in novas else 0.0 for e in equipas])
    mD = np.array([p["prior_novo_defesa"] if e in novas else 0.0 for e in equipas])
    rf, rp = p["reg_forca"], p["reg_parte"]

    # vetor: A(n) D(n) a(n) d(n) α1 α2 γ1 γ2 GA(ng) GD(ng)
    b = 4 * n + 4

    def desemp(x):
        return (x[:n], x[n:2 * n], x[2 * n:3 * n], x[3 * n:4 * n], x[4 * n:4 * n + 2], x[4 * n + 2:b],
                x[b:b + ng], x[b + ng:b + 2 * ng])

    ghi, gai = gi[hi], gi[ai]

    def f(x):
        A, D, a, d, al, ga, GA, GD = desemp(x)
        if ng:
            oh, oa = GA[ghi] - GD[gai], GA[gai] - GD[ghi]   # força da liga de cada equipa
        else:
            oh = oa = 0.0
        nll = 0.0
        g = np.zeros_like(x)
        for k, s, yh, ya in ((0, 1.0, yh1, ya1), (1, -1.0, yh2, ya2)):
            ll = al[k] + ga[k] * hw + A[hi] + s * a[hi] - D[ai] - s * d[ai] + oh
            lm = al[k] + A[ai] + s * a[ai] - D[hi] - s * d[hi] + oa
            el, em = np.exp(ll), np.exp(lm)
            nll += np.sum(w * (el - yh * ll)) + np.sum(w * (em - ya * lm))
            rl = w * (el - yh)   # derivada em ordem a log λ
            rm = w * (em - ya)
            g[:n] += np.bincount(hi, rl, n) + np.bincount(ai, rm, n)
            g[n:2 * n] += -np.bincount(ai, rl, n) - np.bincount(hi, rm, n)
            g[2 * n:3 * n] += s * (np.bincount(hi, rl, n) + np.bincount(ai, rm, n))
            g[3 * n:4 * n] += -s * (np.bincount(ai, rl, n) + np.bincount(hi, rm, n))
            g[4 * n + k] += rl.sum() + rm.sum()
            g[4 * n + 2 + k] += np.sum(rl * hw)
            if ng:
                g[b:b + ng] += np.bincount(ghi, rl, ng) + np.bincount(gai, rm, ng)
                g[b + ng:] += -np.bincount(gai, rl, ng) - np.bincount(ghi, rm, ng)
        nll += rf * (np.sum((A - mA) ** 2) + np.sum((D - mD) ** 2)) + rp * (np.sum(a ** 2) + np.sum(d ** 2))
        g[:n] += 2 * rf * (A - mA)
        g[n:2 * n] += 2 * rf * (D - mD)
        g[2 * n:3 * n] += 2 * rp * a
        g[3 * n:4 * n] += 2 * rp * d
        if ng:
            nll += rg * (np.sum(GA ** 2) + np.sum(GD ** 2))
            g[b:] += 2 * rg * x[b:]
        return nll, g

    x0 = np.zeros(b + 2 * ng)
    media = max(np.average(yh1 + ya1, weights=w) / 2, 0.1)
    x0[4 * n:4 * n + 2] = np.log([media, max(np.average(yh2 + ya2, weights=w) / 2, 0.1)])
    x0[4 * n + 2:b] = 0.2
    res = minimize(f, x0, jac=True, method="L-BFGS-B", options={"maxiter": 3000})
    A, D, a, d, al, ga, GA, GD = desemp(res.x)
    if ng:  # a força final de cada equipa = força da liga + desvio da equipa
        A, D = A + GA[gi], D + GD[gi]

    # Correção de Dixon-Coles para cada parte, com as taxas já ajustadas.
    rho = np.zeros(2)
    r_h1, r_a1, r_h2, r_a2 = golos_reais
    for k, s, yh, ya in ((0, 1.0, r_h1, r_a1), (1, -1.0, r_h2, r_a2)):
        l = np.exp(al[k] + ga[k] * hw + A[hi] + s * a[hi] - D[ai] - s * d[ai])
        m = np.exp(al[k] + A[ai] + s * a[ai] - D[hi] - s * d[hi])
        baixo = (yh <= 1) & (ya <= 1)

        def nll_rho(r):
            t = _tau(yh[baixo], ya[baixo], l[baixo], m[baixo], r)
            if np.any(t <= 0):
                return 1e12
            return -np.sum(w[baixo] * np.log(t))

        lim = min(0.3, 0.99 / max(np.max(l * m), 1e-9))
        rho[k] = minimize_scalar(nll_rho, bounds=(-lim, lim), method="bounded").x

    peso = {}
    for e, i in pos.items():
        peso[e] = float(w[hi == i].sum() + w[ai == i].sum())
    fg = {g: float(GA[i] + GD[i]) for g, i in gpos.items()} if ng else {}  # ataque + defesa
    return ModeloLiga(liga, equipas, A, D, a, d, al, ga, rho, peso, novas,
                      str(pd.Timestamp(ate).date()), len(j), p.get("esticar", 1.0), bool(res.success), fg)


def equipas_novas(jogos: pd.DataFrame, epoca_atual: str) -> set[str]:
    """Equipas que jogam esta época mas não jogaram na anterior (promovidas)."""
    atual = jogos[jogos["epoca"] == epoca_atual]
    ant = jogos[jogos["epoca"] == config.epoca_anterior(epoca_atual)]
    if ant.empty:
        return set()
    eq_ant = set(ant["casa"]) | set(ant["fora"])
    return (set(atual["casa"]) | set(atual["fora"])) - eq_ant
