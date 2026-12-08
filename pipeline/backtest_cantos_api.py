"""Backtesting dos cantos nas competições só com a API-Football: Liga Saudita e europeias.

Igual ao das 8 ligas (backtest_cantos): em cada semana das épocas de teste, o modelo é treinado só
com os jogos anteriores com cantos e prevê os jogos dessa semana. Sem odds de cantos gratuitas, a
referência é um modelo só com a média de cantos (sem forças das equipas). Nas europeias testa-se
também o modelo sem força própria de cada liga nacional (todas as ligas ao mesmo nível).

Os cantos vêm da tabela `estat` da cache (recolhidos por cantos.recolher_estat). Sem pedidos novos
por omissão: os jogos sem cantos guardados ficam de fora.

Uso:  uv run python -m pipeline.backtest_cantos_api [--pedir]
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import date, datetime

import numpy as np
import pandas as pd

from . import cantos, config, europa
from .atualizar import carregar_env
from .backtest import metricas
from .backtest_cantos import MERCADOS, MERCADOS_PARTE, NOMES
from .backtest_europa import PRINCIPAL
from .cache import Cache
from .fontes import apifootball as af

ANOS_SAU = (2024, 2025, 2026)
ANOS_EUROPA = (2025, 2026)
REFERENCIA = {"reg": 1e5}     # forças das equipas encolhidas a zero: só a média


def _com_cantos(cache: Cache, df: pd.DataFrame, pedir: bool) -> pd.DataFrame:
    j, info = cantos.recolher_estat(cache, df, limite=5000 if pedir else 0)
    print(f"    cantos: {info}", flush=True)
    return j


def correr(df: pd.DataFrame, teste: pd.DataFrame, variantes: dict[str, dict], nome: str) -> dict[str, list]:
    """{variante: linhas}; cada variante = {"params": ..., "grupos": ...}."""
    hc = df.dropna(subset=["cantos_casa", "cantos_fora"])
    teste = teste.dropna(subset=["cantos_casa", "cantos_fora"])
    out = {v: [] for v in variantes}
    semanas = teste["data"].dt.tz_localize(None).dt.to_period("W-MON")
    for _, bloco in teste.groupby(semanas):
        inicio = bloco["data"].min().normalize()
        for v, cfg in variantes.items():
            try:
                m = cantos.ajustar_cantos(hc, nome, inicio, cfg.get("params"), grupos=cfg.get("grupos"))
            except ValueError:
                continue
            for _, r in bloco.iterrows():
                if m.poucos_dados(r["casa"]) or m.poucos_dados(r["fora"]):
                    continue          # na app: cantos "indisponíveis" para este jogo
                M = cantos.matrizes(m, r["casa"], r["fora"], bool(r.get("neutro", False)))["jogo"]
                i, j = np.indices(M.shape)
                y = (int(r["cantos_casa"]), int(r["cantos_fora"]))
                fs = europa.fase(r.get("ronda") or "")
                out[v].append({"id": int(r["id_ext"]), "comp": r["liga"], "ano": int(r["ano"]),
                               "fase": "principal" if fs in PRINCIPAL else "outra",
                               "esp": float((M * i).sum() + (M * j).sum()), "real": sum(y),
                               **{k: (f(M), c(*y)) for k, (f, c) in MERCADOS.items()}})
    return out


def partes_de(cache: Cache, df: pd.DataFrame, nome: str, limite: int) -> pd.DataFrame:
    """Cantos reais por parte (1 pedido por jogo, guardado 1 ano) dos jogos com cantos do jogo
    completo (sem esses, a API também não tem estatísticas por parte)."""
    fx = df.dropna(subset=["cantos_casa", "cantos_fora"]).drop_duplicates("id_ext").assign(liga=nome)
    t, novos = cantos.cantos_partes(cache, fx, limite=limite)
    print(f"    cantos por parte: {len(t)} de {len(fx)} jogos ({novos} pedidos novos)", flush=True)
    return t


def correr_partes(df: pd.DataFrame, teste: pd.DataFrame, partes: pd.DataFrame, cfg: dict, nome: str,
                  fracoes: dict) -> dict[str, list]:
    """Por parte: em cada semana treina o modelo do jogo completo (só jogos anteriores) e divide-o
    por parte com cada fração da 1.ª parte ({variante: função(início da semana) → (casa, fora)})."""
    hc = df.dropna(subset=["cantos_casa", "cantos_fora"])
    pp = partes.drop_duplicates("id_ext").set_index("id_ext")
    teste = teste[teste["id_ext"].astype(int).isin(pp.index)].drop_duplicates("id_ext")
    out = {v: [] for v in fracoes}
    for _, bloco in teste.groupby(teste["data"].dt.tz_localize(None).dt.to_period("W-MON")):
        inicio = bloco["data"].min().normalize()
        try:
            m = cantos.ajustar_cantos(hc, nome, inicio, cfg.get("params"), grupos=cfg.get("grupos"))
        except ValueError:
            continue
        for v, fr in fracoes.items():
            m.fracao_1p = fr(inicio)
            for _, r in bloco.iterrows():
                if not m.fracao_1p or m.poucos_dados(r["casa"]) or m.poucos_dados(r["fora"]):
                    continue
                x = pp.loc[int(r["id_ext"])]
                reais = {"1p": (x["c1_casa"], x["c1_fora"]), "2p": (x["c_casa"] - x["c1_casa"], x["c_fora"] - x["c1_fora"])}
                if min(reais["2p"]) < 0:
                    continue
                mat = cantos.matrizes(m, r["casa"], r["fora"], bool(r.get("neutro", False)))
                for e, (yh, ya) in reais.items():
                    M = mat[e]
                    i, j = np.indices(M.shape)
                    out[v].append({"id": f"{int(r['id_ext'])}-{e}", "escopo": e, "comp": r["liga"],
                                   "esp": float((M * i).sum() + (M * j).sum()), "real": yh + ya,
                                   **{k: (fn(M), cr(int(yh), int(ya))) for k, (fn, cr) in MERCADOS_PARTE.items()}})
    return out


def resumo(linhas: list[dict], mercados_: dict | None = None) -> dict:
    mercados_ = mercados_ or MERCADOS
    if not linhas:
        return {"n": 0}
    out = {"n": len(linhas), "esperado_medio": round(float(np.mean([l["esp"] for l in linhas])), 3),
           "real_medio": round(float(np.mean([l["real"] for l in linhas])), 3)}
    for k in mercados_:
        out[k] = metricas(np.array([l[k][0] for l in linhas]), np.array([l[k][1] for l in linhas]))
    return out


def resumo_partes(res: dict[str, list]) -> dict:
    res = _comuns(res)
    return {e: {v: resumo([l for l in ls if l["escopo"] == e], MERCADOS_PARTE) for v, ls in res.items()}
            for e in ("1p", "2p")}


def partes_8_ligas(cache: Cache) -> pd.DataFrame:
    """Cantos por parte já guardados das 8 ligas (época atual), a divisão usada até aqui."""
    ep = config.epoca_de(config.agora().date())
    t = []
    for liga in config.LIGAS:
        fx, _ = af.epoca(cache, af.IDS[liga], af.ano_api(ep), af.IDADE_EPOCA_ATUAL)
        p, _ = cantos.cantos_partes(cache, fx[fx["estado"] == "TERMINADO"].assign(liga=liga), limite=0)
        t.append(p)
    return pd.concat(t, ignore_index=True)


def _comuns(res: dict[str, list]) -> dict[str, list]:
    """Só os jogos previstos por todas as variantes (comparação justa)."""
    ids = set.intersection(*[{l["id"] for l in ls} for ls in res.values()]) if res else set()
    return {v: [l for l in ls if l["id"] in ids] for v, ls in res.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pedir", action="store_true", help="pede os cantos que faltam (gasta quota)")
    ap.add_argument("--partes", type=int, default=0, help="máximo de pedidos novos de cantos por parte")
    a = ap.parse_args()
    carregar_env()
    cache = Cache()
    t0 = time.time()
    out = {"gerado_em": datetime.now().isoformat(timespec="seconds"), "mercados": NOMES}
    p8 = partes_8_ligas(cache)
    fr8 = cantos.fracao_1p(p8, "")[0]
    out["fracao_8_ligas"] = {"jogos": len(p8), "fracao": fr8}

    def fracoes(ps: pd.DataFrame, nome: str) -> dict:
        """"8 ligas": a divisão fixa usada até aqui; "própria": só jogos desta competição anteriores
        à semana (com menos de 30, a das 8 ligas)."""
        return {"oito": lambda ini: fr8, "propria": lambda ini: cantos.fracao_1p(ps, nome, ini)[0] or fr8}

    print("Liga Saudita", flush=True)
    sau, _, _ = europa.dados_liga(cache, "SAU", max(ANOS_SAU), config.EPOCAS_TREINO + 1)
    sau = _com_cantos(cache, sau[sau["estado"] == "TERMINADO"].copy(), a.pedir)
    teste_sau = sau[sau["ano"].isin(ANOS_SAU)]
    res = _comuns(correr(sau, teste_sau, {"modelo": {}, "referencia": {"params": REFERENCIA}}, "SAU"))
    out["SAU"] = {"anos": list(ANOS_SAU), **{v: resumo(ls) for v, ls in res.items()},
                  "por_ano": {str(an): {v: resumo([l for l in ls if l["ano"] == an]) for v, ls in res.items()}
                              for an in ANOS_SAU}}
    ps = partes_de(cache, teste_sau, "SAU", a.partes)
    if len(ps):
        out["SAU"]["partes"] = {"jogos": len(ps), "fracao": cantos.fracao_1p(ps, "SAU")[0],
                                **resumo_partes(correr_partes(sau, teste_sau, ps, {}, "SAU", fracoes(ps, "SAU")))}
    print(f"  {time.time() - t0:.0f}s", flush=True)

    print("Europeias", flush=True)
    todas: dict[str, list] = {}
    todas_p: dict[str, list] = {}
    ps_eu, comp = [], {}
    for ano in ANOS_EUROPA:
        hoje = date(ano + 1, 6, 30) if ano < date.today().year else date.today()
        d = europa.dados_europa(cache, ano, hoje)
        t = _com_cantos(cache, d["treino"], a.pedir)
        teste = t[t["liga"].isin(["CL", "EL", "ECL"]) & (t["ano"] == ano)]
        r = correr(t, teste, {"modelo": {"grupos": d["grupos"]}, "sem_ligas": {},
                              "referencia": {"params": REFERENCIA}}, "europa")
        for v, ls in r.items():
            todas.setdefault(v, []).extend(ls)
        ps_eu.append(partes_de(cache, teste, "europa", a.partes))
        comp.update(zip(teste["id_ext"].astype(int), teste["liga"]))
        pe = pd.concat(ps_eu, ignore_index=True)
        if len(pe):
            rp = correr_partes(t, teste, pe, {"grupos": d["grupos"]}, "europa", fracoes(pe, "europa"))
            for v, ls in rp.items():
                todas_p.setdefault(v, []).extend(ls)
        print(f"  {ano}: {len(teste)} jogos europeus; {time.time() - t0:.0f}s", flush=True)
    res = _comuns(todas)
    out["europa"] = {"anos": list(ANOS_EUROPA), **{v: resumo(ls) for v, ls in res.items()},
                     "principal": {v: resumo([l for l in ls if l["fase"] == "principal"]) for v, ls in res.items()},
                     "por_ano": {str(an): {v: resumo([l for l in ls if l["ano"] == an]) for v, ls in res.items()}
                                 for an in ANOS_EUROPA}}
    pe = pd.concat(ps_eu, ignore_index=True)
    if len(pe):
        pe["comp"] = pe["id_ext"].map(comp)
        out["europa"]["partes"] = {"jogos": len(pe), "fracao": cantos.fracao_1p(pe, "europa")[0],
                                   "por_competicao": {c: cantos.fracao_1p(pe[pe["comp"] == c].assign(liga=c), c)
                                                      for c in ("CL", "EL", "ECL")},
                                   **resumo_partes(todas_p)}
    cache.fechar()
    (config.PASTA_RELATORIOS / "backtest_cantos_api.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    (config.PASTA_RELATORIOS / "backtest_cantos_api.md").write_text(_md(out), encoding="utf-8")
    print(_md(out))


def _md(o: dict) -> str:
    def tabela(r: dict, variantes: list[tuple[str, str]]) -> list[str]:
        cab = "| Mercado | " + " | ".join(f"Log loss {n}" for _, n in variantes) + " | Erro calib. (modelo) |"
        L = [cab, "|---|" + "---|" * (len(variantes) + 1)]
        for k in MERCADOS:
            L.append(f"| {NOMES[k]} | " + " | ".join(f"{r[v][k]['log_loss']:.4f}" for v, _ in variantes)
                     + f" | {r['modelo'][k]['erro_calibracao']:.4f} |")
        L.append(f"| Cantos por jogo (esperado / real) | {r['modelo']['esperado_medio']} / {r['modelo']['real_medio']} |"
                 + " |" * len(variantes))
        return L

    s, e = o["SAU"], o["europa"]
    L = ["# Backtesting — cantos na Liga Saudita e nas europeias", "",
         f"Gerado em {o['gerado_em'][:16]}. Em cada semana o modelo é treinado só com jogos anteriores com cantos "
         "(API-Football, jogo completo). Sem odds de cantos gratuitas: a referência é só a média de cantos. "
         "Só entram os jogos que todas as variantes conseguem prever (equipas com pelo menos 5 jogos recentes com cantos).", "",
         f"## Liga Saudita ({s['modelo']['n']} jogos, épocas {', '.join(f'{a}/{(a + 1) % 100:02d}' for a in s['anos'])})", ""]
    L += tabela(s, [("modelo", "modelo"), ("referencia", "só média")])
    L += ["", "Por época (log loss total de cantos 9,5, modelo / só média): "
          + "; ".join(f"{an}: {v['modelo']['ou9.5']['log_loss']:.4f} / {v['referencia']['ou9.5']['log_loss']:.4f} ({v['modelo']['n']} jogos)"
                      for an, v in s["por_ano"].items() if v["modelo"].get("n")), "",
          f"## Europeias — Liga dos Campeões, Liga Europa, Conferência ({e['modelo']['n']} jogos, épocas "
          f"{', '.join(f'{a}/{(a + 1) % 100:02d}' for a in e['anos'])})", "",
          "Treino com os jogos europeus e os campeonatos nacionais das equipas; \"modelo\" tem força de cantos "
          "própria para cada liga nacional, \"sem ligas\" põe todas as ligas ao mesmo nível.", ""]
    L += tabela(e, [("modelo", "modelo"), ("sem_ligas", "sem ligas"), ("referencia", "só média")])
    p = e["principal"]
    L += ["", f"Fase principal (fase de liga e eliminatórias, {p['modelo']['n']} jogos):", ""]
    L += tabela(p, [("modelo", "modelo"), ("sem_ligas", "sem ligas"), ("referencia", "só média")])
    L += ["", "Por época (log loss total de cantos 9,5, modelo / sem ligas / só média): "
          + "; ".join(f"{an}: {v['modelo']['ou9.5']['log_loss']:.4f} / {v['sem_ligas']['ou9.5']['log_loss']:.4f} / "
                      f"{v['referencia']['ou9.5']['log_loss']:.4f} ({v['modelo']['n']} jogos)"
                      for an, v in e["por_ano"].items() if v["modelo"].get("n")), "",
          "## Calibração — total de cantos 9,5", "", "| Competição | Intervalo | Nº | Previsto | Observado |", "|---|---|---|---|---|"]
    for nome, r in (("Saudita", s), ("Europeias", e)):
        for c in r["modelo"]["ou9.5"]["calibracao"]:
            L.append(f"| {nome} | {c['intervalo']} | {c['n']} | {c['previsto']:.3f} | {c['observado']:.3f} |")

    def fr(x) -> str:
        return f"{x[0]:.1%} da casa, {x[1]:.1%} de fora" if x else "—"

    f8 = o.get("fracao_8_ligas") or {}
    for nome, r in (("Liga Saudita", s), ("Europeias", e)):
        p = r.get("partes")
        if not p:
            continue
        L += ["", f"## Por parte — {nome} ({p['jogos']} jogos com cantos reais por parte da API-Football)", "",
              f"Fração dos cantos na 1.ª parte: nesta competição {fr(p['fracao'])}; nas 8 ligas "
              f"{fr(f8.get('fracao'))} ({f8.get('jogos')} jogos)."]
        if p.get("por_competicao"):
            L += ["Por competição: " + "; ".join(f"{c} {fr(v[0])} ({v[1]} jogos)" for c, v in p["por_competicao"].items()) + "."]
        L += ["", "Em cada semana, o modelo do jogo completo (só jogos anteriores) é dividido por parte com a fração "
              "das 8 ligas ou com a desta competição medida só em jogos anteriores (com menos de 30, a das 8 ligas).", "",
              "| Parte | Mercado | Jogos | Log loss 8 ligas | Log loss própria | Erro calib. (própria) |", "|---|---|---|---|---|---|"]
        for esc, nm in (("1p", "1.ª parte"), ("2p", "2.ª parte")):
            v = p[esc]
            if not v["propria"].get("n"):
                continue
            for k in MERCADOS_PARTE:
                L.append(f"| {nm} | {NOMES[k]} | {v['propria'][k]['n']} | {v['oito'][k]['log_loss']:.4f} | "
                         f"{v['propria'][k]['log_loss']:.4f} | {v['propria'][k]['erro_calibracao']:.4f} |")
            L.append(f"| {nm} | Cantos (esperado 8 ligas / própria / real) | | {v['oito']['esperado_medio']} | "
                     f"{v['propria']['esperado_medio']} | {v['propria']['real_medio']} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
