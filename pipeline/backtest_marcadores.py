"""Backtesting dos marcadores (fase 7) com jogos reais, jogador a jogador.

Dados: para cada jogo terminado das 8 ligas (épocas 2024/25, 2025/26 e a atual), golos, minutos,
remates à baliza e posição de cada jogador (/fixtures?ids=, 20 jogos por pedido, guardados na
tabela `eventos` da cache — só o que se extrai, nunca a resposta inteira).

Método (o mesmo que a app faz antes de cada jogo): semana a semana, as estatísticas de cada jogador
são as da época ATÉ à semana anterior; os golos esperados de cada equipa por parte são os do modelo
de golos treinado só com jogos anteriores (cache/bases_fatores.pkl, de backtest_fatores --bases).
Mede-se a probabilidade de marcar de cada jogador contra o que aconteceu (log loss, Brier,
calibração):
  A) sem saber quem joga (como na app quando não há lesões nem castigos);
  B) sabendo quem jogou (limite superior: ausências perfeitas);
  "se jogar") a probabilidade condicionada a o jogador entrar em campo — é assim que as casas de
     apostas tratam o mercado "marca a qualquer momento" (aposta anulada se não jogar).
Testa também o ajuste à força da equipa quando faltam jogadores importantes (golos da equipa).

Uso:  uv run python -m pipeline.backtest_marcadores [--sem-recolha]
"""
from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from datetime import datetime

import numpy as np
import pandas as pd

from . import config, equipas, fatores, jogadores, marcadores
from .backtest_fatores import avaliar_ll
from .atualizar import carregar_env
from .cache import Cache
from .fontes import apifootball as af

ANOS = (2024, 2025, 2026)
POS = {"G": "Goalkeeper", "D": "Defender", "M": "Midfielder", "F": "Attacker"}
GRELHA = [{"prior_minutos": pm, "peso_remates": pr} for pm in (200.0, 450.0, 900.0) for pr in (0.0, 0.5, 0.75)]
EPS = 1e-12


def cod_epoca(ano: int) -> str:
    return f"{ano % 100:02d}{(ano + 1) % 100:02d}"


# ---------------------------------------------------------------- dados

def recolher(cache: Cache, ligas, anos, pedir: bool = True) -> dict:
    """{(liga, ano): (jogos terminados da API, eventos por id)}; pede o que falta (20 por pedido)."""
    out = {}
    atual = max(anos)
    for liga in ligas:
        for ano in anos:
            try:
                df, _ = af.epoca(cache, af.IDS[liga], ano, af.IDADE_PASSADO if ano < atual else af.IDADE_EPOCA_ATUAL)
            except af.ErroAPI as e:
                print(f"  {liga} {ano}: sem calendário ({e})")
                continue
            fim = df[df["estado"] == "TERMINADO"].sort_values("data")
            ids = [int(i) for i in fim["id_ext"]]
            tem = cache.eventos_obter(ids)
            falta = [i for i in ids if i not in tem or "jogadores" not in tem[i]]
            if pedir:
                for k in range(0, len(falta), 20):
                    try:
                        det = af.detalhes_lote(cache, falta[k:k + 20])
                    except af.ErroAPI as e:
                        print(f"  {liga} {ano}: pedido falhou ({e})")
                        break
                    novos = {i: d for i, d in det.items() if d is not None and d["estado"] in af.TERMINADO}
                    cache.eventos_guardar(novos)
                    tem.update(novos)
            ok = sum(1 for i in ids if i in tem and "jogadores" in tem[i])
            print(f"  {liga} {ano}: {len(ids)} jogos, {ok} com dados por jogador ({len(falta)} pedidos de jogo)", flush=True)
            out[(liga, ano)] = (fim, tem)
    return out


class Acumulador:
    """Estatísticas da época de cada jogador (por equipa) até à data, como /players?league= dá."""

    def __init__(self, liga: str):
        self.liga = liga
        self.j: dict[tuple, list] = {}       # (jogador, equipa) → [minutos, golos, penáltis, remates, jogos]
        self.pos: dict[tuple, Counter] = {}

    def juntar(self, ev: dict) -> None:
        for pid, (eq, m, rb, pos) in ev["jogadores"].items():
            if eq is None:
                continue
            k = (int(pid), int(eq))
            v = self.j.setdefault(k, [0, 0, 0, 0, 0])
            v[0] += m
            v[3] += rb
            v[4] += 1
            if pos:
                self.pos.setdefault(k, Counter())[pos] += 1
        for jog, eq, _m, tipo in ev["golos"]:
            if tipo == "A" or jog is None or eq is None:
                continue
            v = self.j.setdefault((int(jog), int(eq)), [0, 0, 0, 0, 0])
            v[1] += 1
            v[2] += tipo == "P"

    def tabela(self) -> pd.DataFrame:
        linhas = []
        for (pid, eq), (m, g, pen, rb, n) in self.j.items():
            if m <= 0:
                continue
            p = self.pos.get((pid, eq))
            linhas.append({"liga": self.liga, "jogador_id": pid, "nome": str(pid), "equipa_id": eq,
                           "posicao": POS.get(p.most_common(1)[0][0]) if p else None, "jogos": n, "titular": 0,
                           "minutos": m, "golos": g, "penaltis": pen, "remates_baliza": rb})
        return pd.DataFrame(linhas)


COLS_BASE = ["l1", "m1", "l2", "m2", "rho1", "rho2", "golos_casa", "golos_fora", "int_casa", "int_fora"]


def _mapa_bases(liga: str, fim: pd.DataFrame, bases: pd.DataFrame, ano: int) -> dict[int, dict]:
    """{id do jogo na API: taxas do modelo de golos e resultado} pelos nomes do football-data.co.uk."""
    ep = cod_epoca(ano)
    b = bases[(bases["liga"] == liga) & (bases["epoca"] == ep)]
    if b.empty:
        return {}
    mapa = {**equipas.carregar_manual().get(liga, {}), **equipas.aprender(fim, b)}
    taxas = {(r["casa"], r["fora"]): {c: float(r[c]) for c in COLS_BASE} for r in b.to_dict("records")}
    out = {}
    for r in fim.itertuples():
        c, f = mapa.get(r.casa_ext), mapa.get(r.fora_ext)
        if c and f and (c, f) in taxas:
            out[int(r.id_ext)] = taxas[(c, f)]
    return out


def lesoes_epoca(cache: Cache, liga: str, ano: int, atual: int) -> dict[int, dict[int, set]] | None:
    """Lista de lesões e castigos da API (a que a app usa antes de cada jogo): {jogo: {equipa: {jogador}}}
    só com "Missing Fixture" (as dúvidas contam como disponíveis, como na app). None sem lista."""
    url = af.API + f"/injuries?league={af.IDS[liga]}&season={ano}"
    try:
        d, _ = af.pedir(cache, url, af.IDADE_PASSADO if ano < atual else af.IDADE_EPOCA_ATUAL)
    except af.ErroAPI:
        return None
    out: dict[int, dict[int, set]] = {}
    for x in d.get("response") or []:
        p, t = x.get("player") or {}, x.get("team") or {}
        if p.get("id") is None or t.get("id") is None:
            continue
        if jogadores.motivo_pt(p.get("type"), p.get("reason"))[0] != "fora":
            continue
        out.setdefault(int(x["fixture"]["id"]), {}).setdefault(int(t["id"]), set()).add(int(p["id"]))
    return out or None


class Cartoes:
    """Castigos calculados a partir dos cartões (como jogadores.castigos), jogo a jogo."""

    def __init__(self, regras: dict):
        self.regras = regras
        self.amarelos: Counter = Counter()
        self.proximo: dict[int, set] = {}     # equipa → castigados no próximo jogo

    def juntar(self, ev: dict) -> None:
        eqs = (int(ev["casa_id"]), int(ev["fora_id"]))
        yr = {c[0] for c in ev["cartoes"] if c[2] == "YR"}
        for jog, e, tipo in ev["cartoes"]:
            if tipo == "Y" and jog is not None and jog not in yr:
                self.amarelos[int(jog)] += 1
        if not ev.get("tem_eventos"):
            for e in eqs:
                self.proximo.pop(e, None)
            return
        cast = {e: set() for e in eqs}
        for jog, e, tipo in ev["cartoes"]:
            if jog is None or e not in cast:
                continue
            if tipo in ("R", "YR") or (tipo == "Y" and self.amarelos.get(int(jog)) in self.regras["amarelos"]):
                cast[e].add(int(jog))
        self.proximo.update(cast)


# ---------------------------------------------------------------- previsões jogo a jogo

def linhas_jogo(agg: pd.DataFrame, ev: dict, t: dict, variantes: list[dict], taxas_v: list,
                conhecidos: dict[int, set] | None) -> tuple:
    """Linhas jogador-jogo (probabilidades de cada variante) e linhas equipa-jogo (ausências).
    conhecidos: {equipa: jogadores que a app daria como ausentes antes do jogo} (None = sem lista)."""
    og = marcadores.PARAMS["autogolos"]
    marcou = Counter((int(j), int(e)) for j, e, _m, tipo in ev["golos"] if tipo != "A" and j is not None and e is not None)
    golos_eq = {int(ev["casa_id"]): int(t["golos_casa"]), int(ev["fora_id"]): int(t["golos_fora"])}   # aos 90'
    jogou = {(int(p), int(v[0])) for p, v in ev["jogadores"].items() if v[0] is not None}
    jog_rows, eq_rows = [], []
    for lado, eq, lam in (("casa", int(ev["casa_id"]), t["l1"] + t["l2"]), ("fora", int(ev["fora_id"]), t["m1"] + t["m2"])):
        res = {}
        for vi, (par, tx) in enumerate(zip(variantes, taxas_v)):
            pes = marcadores.pesos_equipa(agg, eq, None, par, tx)
            if pes is None:
                break
            res[vi] = pes
        if len(res) < len(variantes):
            continue
        base = res[0]
        ids = base["jogador_id"].astype(int).to_numpy()
        joga = np.array([(i, eq) in jogou for i in ids])
        y = np.array([marcou.get((i, eq), 0) > 0 for i in ids])
        aprox = base["presenca"].to_numpy(float)    # fração dos jogos em que entrou (a mesma conta da app)
        row = {"jogador": ids, "equipa": eq, "joga": joga, "marcou": y, "presenca": aprox,
               "com_lista": conhecidos is not None}
        for vi, pes in res.items():
            pes = pes.set_index("jogador_id").loc[ids]
            w = pes["peso"].to_numpy(float)
            lam_i = lam * (1 - og) * w / w.sum()
            row[f"p{vi}"] = 1 - np.exp(-lam_i)
            if vi == 0:
                row["se_jogar"] = 1 - np.exp(-lam_i / aprox)
                wb = np.where(joga, w, 0.0)
                row["pB"] = 1 - np.exp(-lam * (1 - og) * wb / max(wb.sum(), EPS))
                # ausências conhecidas antes do jogo (lista da API ou castigos calculados): como na app,
                # esses jogadores ficam com 0 e o peso deles passa para os restantes
                fora = np.array([i in (conhecidos or {}).get(eq, set()) for i in ids])
                wl = np.where(fora, 0.0, w)
                row["p_live"] = 1 - np.exp(-lam * (1 - og) * wl / max(wl.sum(), EPS))
                # contributo esperado em falta (fração de Σ pesos; o peso já inclui a taxa de presença):
                #   sabendo quem jogou: 1 − Σ_jogou peso/presença ÷ Σ peso   (média ≈ 0)
                #   só com as ausências conhecidas: Σ_ausentes peso ÷ Σ peso
                x_perf = 1 - (w[joga] / aprox[joga]).sum() / w.sum()
                x_live = w[fora].sum() / w.sum()
                fora_marcou = sum(v for (j, e), v in marcou.items() if e == eq and j not in set(ids))
                eq_rows.append({"lado": lado, "equipa": eq, "lam": lam, "golos": golos_eq[eq], "x_perf": x_perf,
                                "x_live": x_live, "n_fora": int(fora.sum()), "com_lista": conhecidos is not None,
                                "golos_sem_historico": fora_marcou})
        # uniforme por minutos: todos os jogadores com a mesma taxa (referência ingénua)
        q = base["quota"].to_numpy(float)
        row["p_minutos"] = 1 - np.exp(-lam * (1 - og) * q / q.sum())
        jog_rows.append(pd.DataFrame(row))
    return jog_rows, eq_rows


def correr(dados: dict, bases: pd.DataFrame, cache: Cache, variantes: list[dict]) -> tuple:
    todos_j, todos_e, todos_g = [], [], []
    atual = max(a for _l, a in dados)
    for (liga, ano), (fim, ev) in dados.items():
        t0 = time.time()
        lam = _mapa_bases(liga, fim, bases, ano)
        les = None if liga in jogadores.REGRAS_CASTIGO else lesoes_epoca(cache, liga, ano, atual)
        cart = Cartoes(jogadores.REGRAS_CASTIGO[liga]) if liga in jogadores.REGRAS_CASTIGO else None
        acc = Acumulador(liga)
        semanas = fim["data"].dt.tz_localize(None).dt.to_period("W-MON")
        n = 0
        for _, bloco in fim.groupby(semanas):
            agg = acc.tabela()
            taxas_v = [marcadores.taxas_liga(agg, v) if not agg.empty else None for v in variantes]
            for r in bloco.itertuples():
                jid = int(r.id_ext)
                e = ev.get(jid)
                if not agg.empty and e and e.get("jogadores") and jid in lam:
                    if cart is not None:
                        conh = {int(x): cart.proximo.get(int(x), set()) for x in (e["casa_id"], e["fora_id"])}
                    else:
                        conh = None if les is None else les.get(jid, {})
                    js, es = linhas_jogo(agg, e, lam[jid], variantes, taxas_v, conh)
                    for x in js:
                        todos_j.append(x.assign(liga=liga, ano=ano, jogo=jid))
                    for x in es:
                        todos_e.append({**x, "liga": liga, "ano": ano, "jogo": jid})
                    if len(es) == 2:
                        todos_g.append({**lam[jid], "liga": liga, "ano": ano, "jogo": jid, "com_lista": conh is not None,
                                        **{f"{k}_{x['lado']}": x[k] for x in es for k in ("x_perf", "x_live")}})
                    n += bool(js)
                if cart is not None and e:
                    cart.juntar(e)
            for r in bloco.itertuples():
                e = ev.get(int(r.id_ext))
                if e and e.get("jogadores"):
                    acc.juntar(e)
        lista = "castigos calculados" if cart is not None else ("lista de lesões" if les else "sem lista de ausências")
        print(f"  {liga} {ano}: {n} jogos avaliados ({len(lam)} com golos esperados; {lista}) em {time.time() - t0:.0f}s",
              flush=True)
    return pd.concat(todos_j, ignore_index=True), pd.DataFrame(todos_e), pd.DataFrame(todos_g)


# ---------------------------------------------------------------- métricas

metricas = marcadores.metricas


# ---------------------------------------------------------------- ajuste à força da equipa

LIMITE = fatores.MAX_AJUSTE      # o mesmo limite dos fatores de contexto (±0,15 em log)
MIN_MELHORIA_1X2 = 2e-4          # a mesma regra dos fatores de contexto
MAX_PIORA_OU = 1e-4


def _nll(b: float, d: pd.DataFrame, col: str) -> float:
    """−log-verosimilhança de golos da equipa ~ Poisson(λ·e^(β·x)) (sem a constante)."""
    eta = np.log(d["lam"].to_numpy(float)) + np.clip(b * d[col].to_numpy(float), -LIMITE, LIMITE)
    return float(np.sum(np.exp(eta) - d["golos"].to_numpy(float) * eta))


def _beta(d: pd.DataFrame, col: str) -> float:
    from scipy.optimize import minimize_scalar
    return float(minimize_scalar(lambda x: _nll(x, d, col), bounds=(-3, 3), method="bounded").x)


def _aplicar(g: pd.DataFrame, b: float, col: str) -> pd.DataFrame:
    out = g.copy()
    sc = np.exp(np.clip(b * g[f"{col}_casa"].to_numpy(float), -LIMITE, LIMITE))
    sf = np.exp(np.clip(b * g[f"{col}_fora"].to_numpy(float), -LIMITE, LIMITE))
    for c in ("l1", "l2"):
        out[c] = g[c] * sc
    for c in ("m1", "m2"):
        out[c] = g[c] * sf
    return out


def ajuste_ausencias(eq: pd.DataFrame, jogos: pd.DataFrame, col: str) -> dict:
    """β estimado nas outras épocas e medido na que ficou de fora: golos da equipa (Poisson) e log loss
    do 1X2 (jogo e partes) e mais/menos 2,5 com as matrizes Dixon-Coles completas."""
    out = {"medida": col, "por_epoca": {}, "jogos_equipa": len(eq), "jogos": len(jogos)}
    n0 = n1 = 0.0
    llb: dict[str, float] = {}
    lla: dict[str, float] = {}
    por_liga: dict[str, list] = {}
    for ano in sorted(eq["ano"].unique()):
        tr, te = eq[eq["ano"] != ano], eq[eq["ano"] == ano]
        g = jogos[jogos["ano"] == ano]
        b = _beta(tr, col)
        l0, l1 = _nll(0.0, te, col) / len(te), _nll(b, te, col) / len(te)
        base, aj = avaliar_ll(g), avaliar_ll(_aplicar(g, b, col))
        for liga, gl in g.groupby("liga"):
            v = por_liga.setdefault(liga, [0, 0.0, 0.0])
            v[0] += len(gl)
            v[1] += avaliar_ll(gl)["1x2_jogo"] * len(gl)
            v[2] += avaliar_ll(_aplicar(gl, b, col))["1x2_jogo"] * len(gl)
        out["por_epoca"][str(ano)] = {"beta": round(b, 4), "nll_base": round(l0, 5), "nll_ajuste": round(l1, 5),
                                      "jogos_equipa": len(te), "jogos": len(g),
                                      "ll_base": {k: round(v, 5) for k, v in base.items()},
                                      "ll_ajuste": {k: round(v, 5) for k, v in aj.items()}}
        n0 += l0 * len(te)
        n1 += l1 * len(te)
        for k in base:
            llb[k] = llb.get(k, 0.0) + base[k] * len(g)
            lla[k] = lla.get(k, 0.0) + aj[k] * len(g)
    out["beta_total"] = round(_beta(eq, col), 4)
    out["nll_base"], out["nll_ajuste"] = round(n0 / len(eq), 5), round(n1 / len(eq), 5)
    out["ll_base"] = {k: round(v / len(jogos), 5) for k, v in llb.items()}
    out["ll_ajuste"] = {k: round(v / len(jogos), 5) for k, v in lla.items()}
    out["por_liga_1x2"] = {l: {"jogos": n, "base": round(a / n, 5), "ajuste": round(b / n, 5)}
                           for l, (n, a, b) in sorted(por_liga.items())}
    x = eq[col].to_numpy(float)
    out["distribuicao"] = {"media": round(float(x.mean()), 4), "p10": round(float(np.quantile(x, 0.1)), 4),
                           "p90": round(float(np.quantile(x, 0.9)), 4), "max": round(float(x.max()), 4),
                           "com_ausentes": round(float((x > 0).mean()), 4)}
    d1 = out["ll_base"]["1x2_jogo"] - out["ll_ajuste"]["1x2_jogo"]
    dou = out["ll_ajuste"]["ou2.5_jogo"] - out["ll_base"]["ou2.5_jogo"]
    out["melhoria_1x2"], out["piora_ou"] = round(d1, 5), round(dou, 5)
    out["aprovado"] = bool(d1 > MIN_MELHORIA_1X2 and dou <= MAX_PIORA_OU and out["nll_ajuste"] < out["nll_base"])
    return out


GRELHA_USADA: list[dict] = []


def centrar(eq: pd.DataFrame, col: str = "x_live", k: float = 5.0) -> np.ndarray:
    """x menos o nível habitual de ausências da equipa nessa época até ao jogo (média dos jogos anteriores,
    encolhida para a média da liga com k jogos): o modelo de golos já reflete as ausências típicas."""
    out = pd.Series(0.0, index=eq.index)
    for _, g in eq.groupby(["liga", "ano"], sort=False):
        soma_l = n_l = 0.0
        soma_t: Counter = Counter()
        n_t: Counter = Counter()
        for _, jg in g.groupby("jogo", sort=False):
            m_l = soma_l / n_l if n_l else 0.0
            for idx, r in zip(jg.index, jg.itertuples()):
                out[idx] = getattr(r, col) - (soma_t[r.equipa] + k * m_l) / (n_t[r.equipa] + k)
            for r in jg.itertuples():
                x = getattr(r, col)
                soma_t[r.equipa] += x
                n_t[r.equipa] += 1
                soma_l += x
                n_l += 1
    return out.to_numpy()


def relatorio(jog: pd.DataFrame, eq: pd.DataFrame, jogos: pd.DataFrame) -> dict:
    y = jog["marcou"].to_numpy(float)
    joga = jog["joga"].to_numpy(bool)
    out = {"gerado_em": datetime.now().isoformat(timespec="seconds"), "jogos": int(jog["jogo"].nunique()),
           "jogador_jogo": len(jog), "ligas": sorted(jog["liga"].unique()), "anos": [int(a) for a in sorted(jog["ano"].unique())],
           "parametros": {k: marcadores.PARAMS[k] for k in ("prior_minutos", "peso_remates", "autogolos")},
           "golos_sem_historico": round(float(eq["golos_sem_historico"].sum() / max(1, eq["golos"].sum())), 4)}
    out["A_sem_ausencias"] = metricas(jog["p0"].to_numpy(), y)
    out["referencia_minutos"] = metricas(jog["p_minutos"].to_numpy(), y)
    out["A_jogadores_que_jogaram"] = metricas(jog["p0"].to_numpy()[joga], y[joga])
    out["se_jogar"] = metricas(jog["se_jogar"].to_numpy()[joga], y[joga])
    out["B_ausencias_perfeitas"] = metricas(jog["pB"].to_numpy()[joga], y[joga])
    cl = jog["com_lista"].to_numpy(bool)
    out["ausencias_conhecidas"] = {"sem": metricas(jog["p0"].to_numpy()[cl], y[cl]),
                                   "com": metricas(jog["p_live"].to_numpy()[cl], y[cl])}
    out["grelha"] = []
    for vi, v in enumerate(GRELHA_USADA):
        por_ano = {str(a): metricas(jog.loc[jog["ano"] == a, f"p{vi}"].to_numpy(),
                                    jog.loc[jog["ano"] == a, "marcou"].to_numpy(float))["log_loss"] for a in out["anos"]}
        out["grelha"].append({**v, "log_loss": metricas(jog[f"p{vi}"].to_numpy(), y)["log_loss"], "por_epoca": por_ano})
    out["por_liga"] = {}
    for l, d in jog.groupby("liga"):
        yl = d["marcou"].to_numpy(float)
        out["por_liga"][l] = {"n": len(d), "modelo": metricas(d["p0"].to_numpy(), yl)["log_loss"],
                              "referencia": metricas(d["p_minutos"].to_numpy(), yl)["log_loss"]}
    eq = eq.copy()
    eq["x_livec"] = centrar(eq)
    m = eq.set_index(["jogo", "lado"])["x_livec"].to_dict()
    ok = jogos.dropna(subset=["int_casa", "int_fora"]).copy()
    for lado in ("casa", "fora"):
        ok[f"x_livec_{lado}"] = [m.get((j, lado), 0.0) for j in ok["jogo"]]
    out["forca_equipa"] = {
        "sabendo_quem_jogou": ajuste_ausencias(eq, ok, "x_perf"),
        "ausencias_conhecidas": ajuste_ausencias(eq[eq["com_lista"]], ok[ok["com_lista"]], "x_live"),
        "ausencias_conhecidas_centradas": ajuste_ausencias(eq[eq["com_lista"]], ok[ok["com_lista"]], "x_livec")}
    return out


def _md(o: dict) -> str:
    def lin(nome, m):
        return (f"| {nome} | {m['n']} | {m['log_loss']:.5f} | {m['brier']:.5f} | {m['previsto_medio'] * 100:.1f}% | "
                f"{m['observado'] * 100:.1f}% | {m['erro_calibracao']:.4f} |")

    def cal(m):
        return ["| Probabilidade | Nº | Prevista | Real |", "|---|---|---|---|"] + [
            f"| {c['intervalo']} | {c['n']} | {c['previsto'] * 100:.1f}% | {c['observado'] * 100:.1f}% |" for c in m["calibracao"]]

    ac = o["ausencias_conhecidas"]
    L = ["# Backtesting — marcadores", "",
         f"Gerado em {o['gerado_em'][:16]}. {o['jogos']} jogos ({', '.join(o['ligas'])}; épocas "
         f"{', '.join(f'{a}/{(a + 1) % 100:02d}' for a in o['anos'])}), {o['jogador_jogo']} previsões jogador-jogo.", "",
         "Método: semana a semana, as estatísticas de cada jogador são só as dos jogos anteriores da época e os "
         "golos esperados de cada equipa vêm do modelo de golos treinado só com jogos anteriores — exatamente o "
         "que a app sabia antes do jogo. \"Marcou\" = pelo menos um golo (autogolos não contam). Log loss e Brier: "
         "mais baixo = melhor.", "",
         "| Conjunto | Previsões | Log loss | Brier | Previsto (média) | Real | Erro calib. |", "|---|---|---|---|---|---|---|",
         lin("Modelo (todos os jogadores do plantel com jogos)", o["A_sem_ausencias"]),
         lin("Referência: só minutos (mesma taxa de golo para todos)", o["referencia_minutos"]),
         lin("Modelo, só os jogadores que jogaram", o["A_jogadores_que_jogaram"]),
         lin("\"Se jogar\" (condicionado a entrar em campo)", o["se_jogar"]),
         lin("Onze conhecido (só quem jogou, peso redistribuído)", o["B_ausencias_perfeitas"]),
         lin("Ligas com ausências conhecidas: sem as usar", ac["sem"]),
         lin("Ligas com ausências conhecidas: a usá-las (como na app)", ac["com"]), "",
         f"Golos de jogadores sem jogos anteriores na época (estreias, reforços): {o['golos_sem_historico'] * 100:.1f}% "
         "dos golos — a app não os pode prever.", "",
         "## Calibração (todos os jogadores)", ""] + cal(o["A_sem_ausencias"]) + [
         "", "## Calibração \"se jogar\" (jogadores que entraram)", ""] + cal(o["se_jogar"]) + [
         "", "## Por liga (log loss)", "", "| Liga | Previsões | Modelo | Referência (minutos) |", "|---|---|---|---|"]
    for l, v in o["por_liga"].items():
        L.append(f"| {l} | {v['n']} | {v['modelo']:.5f} | {v['referencia']:.5f} |")
    L += ["", "## Parâmetros (log loss, todos os jogadores)", "",
          "| Encolhimento (minutos) | Peso dos remates | Log loss | Por época |", "|---|---|---|---|"]
    for g in o["grelha"]:
        L.append(f"| {g['prior_minutos']:.0f} | {g['peso_remates']} | {g['log_loss']:.5f} | "
                 f"{', '.join(f'{a}: {v:.5f}' for a, v in g['por_epoca'].items())} |")
    L += ["", "## Ajuste à força da equipa quando faltam jogadores", "",
          "Golos esperados da equipa × e^(β × x), com x = fração do contributo esperado (Σ pesos dos marcadores) "
          f"que falta, limitado a ±{LIMITE:.2f} em log como os fatores de contexto. β estimado nas outras épocas e "
          "medido na que ficou de fora. Só entra na app se melhorar o 1X2 em mais de "
          f"{MIN_MELHORIA_1X2:g} sem piorar o mais/menos 2,5 mais de {MAX_PIORA_OU:g}.", ""]
    for nome, chave in (("Sabendo quem jogou (impossível antes do jogo; inclui os suplentes que entraram, o que "
                         "depende do próprio resultado — serve só de comparação)", "sabendo_quem_jogou"),
                        ("Ausências conhecidas antes do jogo (lista da API / castigos calculados)", "ausencias_conhecidas"),
                        ("Ausências conhecidas, acima do habitual da equipa nessa época", "ausencias_conhecidas_centradas")):
        a = o["forca_equipa"][chave]
        d = a["distribuicao"]
        L += [f"### {nome}", "", "| Época de fora | β | Golos (Poisson) sem → com | 1X2 jogo sem → com | Mais/menos 2,5 sem → com | Jogos |",
              "|---|---|---|---|---|---|"]
        for ano, v in a["por_epoca"].items():
            L.append(f"| {ano} | {v['beta']:+.3f} | {v['nll_base']:.5f} → {v['nll_ajuste']:.5f} | "
                     f"{v['ll_base']['1x2_jogo']:.5f} → {v['ll_ajuste']['1x2_jogo']:.5f} | "
                     f"{v['ll_base']['ou2.5_jogo']:.5f} → {v['ll_ajuste']['ou2.5_jogo']:.5f} | {v['jogos']} |")
        L += ["", f"Total: 1X2 {a['ll_base']['1x2_jogo']:.5f} → {a['ll_ajuste']['1x2_jogo']:.5f} (melhoria {a['melhoria_1x2']:+.5f}); "
              f"mais/menos 2,5 {a['ll_base']['ou2.5_jogo']:.5f} → {a['ll_ajuste']['ou2.5_jogo']:.5f}; β com todas as épocas "
              f"{a['beta_total']:+.3f}. x: média {d['media']:+.3f}, 90% abaixo de {d['p90']:.3f}, "
              f"{d['com_ausentes'] * 100:.0f}% dos jogos com x > 0. **{'Aprovado' if a['aprovado'] else 'Não aprovado'}.**", "",
              "| Liga | Jogos | 1X2 sem | 1X2 com |", "|---|---|---|---|"]
        L += [f"| {l} | {v['jogos']} | {v['base']:.5f} | {v['ajuste']:.5f} |" for l, v in a["por_liga_1x2"].items()]
        L.append("")
    return "\n".join(L)


def main():
    global GRELHA_USADA
    ap = argparse.ArgumentParser()
    ap.add_argument("--sem-recolha", action="store_true", help="só os jogos já guardados (sem pedidos)")
    ap.add_argument("--so-relatorio", action="store_true", help="refaz só o relatório (cache/marcadores_*.pkl)")
    ap.add_argument("--ligas", default=",".join(af.IDS))
    a = ap.parse_args()
    atual = {k: marcadores.PARAMS[k] for k in ("prior_minutos", "peso_remates")}
    GRELHA_USADA = [atual] + [g for g in GRELHA if g != atual]
    ficheiros = [config.PASTA_CACHE / f"marcadores_{n}.pkl" for n in ("jogadores", "equipas", "jogos")]
    if a.so_relatorio:
        jog, eq, jogos = (pd.read_pickle(f) for f in ficheiros)
    else:
        carregar_env()
        cache = Cache()
        t = time.time()
        dados = recolher(cache, a.ligas.split(","), ANOS, pedir=not a.sem_recolha)
        print(f"Dados: {time.time() - t:.0f}s", flush=True)
        bases = pd.read_pickle(config.PASTA_CACHE / "bases_fatores.pkl")
        jog, eq, jogos = correr(dados, bases, cache, GRELHA_USADA)
        cache.fechar()
        for df, f in zip((jog, eq, jogos), ficheiros):
            df.to_pickle(f)
    t = time.time()
    out = relatorio(jog, eq, jogos)
    print(f"Relatório: {time.time() - t:.0f}s")
    (config.PASTA_RELATORIOS / "backtest_marcadores.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    (config.PASTA_RELATORIOS / "backtest_marcadores.md").write_text(_md(out), encoding="utf-8")
    for k in ("A_sem_ausencias", "referencia_minutos", "A_jogadores_que_jogaram", "se_jogar", "B_ausencias_perfeitas"):
        m = out[k]
        print(f"{k:<26} n={m['n']:>7} LL {m['log_loss']:.5f} Brier {m['brier']:.5f} prev {m['previsto_medio']:.4f} "
              f"real {m['observado']:.4f} calib {m['erro_calibracao']:.4f}")
    for k, m in out["ausencias_conhecidas"].items():
        print(f"conhecidas_{k:<15} n={m['n']:>7} LL {m['log_loss']:.5f} Brier {m['brier']:.5f} calib {m['erro_calibracao']:.4f}")
    for g in out["grelha"]:
        print("grelha", g)
    for k, v in out["forca_equipa"].items():
        print(k, {x: v[x] for x in ("beta_total", "nll_base", "nll_ajuste", "ll_base", "ll_ajuste", "melhoria_1x2",
                                    "piora_ou", "aprovado", "distribuicao")})
        for ano, p in v["por_epoca"].items():
            print("   ", ano, p["beta"], p["ll_base"]["1x2_jogo"], "→", p["ll_ajuste"]["1x2_jogo"])
    print("Relatório: reports/backtest_marcadores.md")


if __name__ == "__main__":
    main()

