"""Backtesting do modelo das competições europeias (Liga dos Campeões, Liga Europa, Conferência).

Para cada semana da época de teste, treina só com jogos anteriores (europeus e nacionais) e prevê
os jogos europeus dessa semana. Não há odds de fecho gratuitas para estas provas, por isso a
comparação é com um modelo de referência sem forças por liga (todas as ligas ao mesmo nível).

Uso:  uv run python -m pipeline.backtest_europa [--ano 2025] [--grelha]
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import date, datetime

import numpy as np
import pandas as pd

from . import config, europa, mercados
from .atualizar import carregar_env
from .backtest import _probs, _resultado, resumir
from .cache import Cache
from .modelo import ajustar

PRINCIPAL = {"Fase de liga", "Play-off dos oitavos", "Oitavos de final", "Quartos de final", "Meias-finais", "Final"}


def correr(d: dict, ano: int, params: dict, com_grupos: bool = True, verbose: bool = False) -> list[dict]:
    treino_total = d["treino"]
    teste = treino_total[treino_total["liga"].isin(["CL", "EL", "ECL"]) & (treino_total["ano"] == ano)]
    semanas = teste["data"].dt.tz_localize(None).dt.to_period("W-MON")
    linhas = []
    for _, bloco in teste.groupby(semanas):
        inicio = bloco["data"].min().normalize()
        try:
            mod = ajustar(treino_total, "europa", inicio, params=params,
                          grupos=d["grupos"] if com_grupos else None)
        except ValueError:
            continue
        for _, r in bloco.iterrows():
            t = mod.taxas(r["casa"], r["fora"], bool(r["neutro"]))
            mat = mercados.matrizes(t)
            fs = europa.fase(r["ronda"])
            linhas.append({
                "liga": r["liga"], "fase": "principal" if fs in PRINCIPAL else "qualificação",
                "probs": _probs(mat),
                "res": _resultado(r["golos_casa"], r["golos_fora"], r["int_casa"], r["int_fora"]),
                "esp": {e: mercados.esperados(mat[e]) for e in mercados.ESCOPOS},
                "golos": {"1p": (r["int_casa"], r["int_fora"]),
                          "2p": (r["golos_casa"] - r["int_casa"], r["golos_fora"] - r["int_fora"]),
                          "jogo": (r["golos_casa"], r["golos_fora"])}})
        if verbose:
            print(f"  semana de {inicio.date()}: {len(bloco)} jogos", flush=True)
    return linhas


class CacheSemRede(Cache):
    """Só usa cópias guardadas (nunca gasta quota da API): o que faltar fica de fora."""

    def obter(self, url, idade_max, **k):
        from .cache import ErroFonte, Resposta
        g = self._guardado(url)
        if g is None:
            raise ErroFonte(f"sem cópia guardada: {url.split('?')[0].rsplit('/', 1)[-1]}")
        return Resposta(g[1], g[0], True, False)


def bases(d: dict, ano: int, params: dict) -> pd.DataFrame:
    """Taxas previstas (sem fatores) de cada jogo europeu da época `ano`, semana a semana."""
    treino_total = d["treino"]
    teste = treino_total[treino_total["liga"].isin(["CL", "EL", "ECL"]) & (treino_total["ano"] == ano)]
    linhas = []
    for _, bloco in teste.groupby(teste["data"].dt.tz_localize(None).dt.to_period("W-MON")):
        try:
            mod = ajustar(treino_total, "europa", bloco["data"].min().normalize(), params=params, grupos=d["grupos"])
        except ValueError:
            continue
        for _, r in bloco.iterrows():
            t = mod.taxas(r["casa"], r["fora"], bool(r["neutro"]))
            fs = europa.fase(r["ronda"])
            linhas.append({"liga": r["liga"], "epoca": str(ano), "ano": ano, "data": r["data"], "casa": r["casa"],
                           "fora": r["fora"], "casa_id": int(r["casa_id"]), "fora_id": int(r["fora_id"]),
                           "principal": fs in PRINCIPAL, **{k: t[k] for k in ("l1", "m1", "l2", "m2", "rho1", "rho2")},
                           "int_casa": r["int_casa"], "int_fora": r["int_fora"],
                           "golos_casa": r["golos_casa"], "golos_fora": r["golos_fora"]})
    return pd.DataFrame(linhas)


def teste_historial_final(cache: Cache, nomes=("exp_cl",), regs=(5.0, 20.0), anos=(2025, 2026)) -> dict:
    """Conjunto escolhido: resultados época a época e efeitos finais (estimados com todas as épocas)."""
    from . import historial
    from .backtest_fatores import ajustar_efeitos, validacao_cruzada
    partes = []
    for ano in anos:
        hoje = date(ano + 1, 6, 30) if ano < 2026 else date.today()
        d = europa.dados_europa(cache, ano, hoje)
        partes.append(bases(d, ano, config.MODELO_EUROPA))
    df = pd.concat(partes, ignore_index=True)
    h = historial.Historial(historial.jogos_europeus(cache, max(anos), pedir=False))
    for lado in ("casa", "fora"):
        v = [h.de(i, a) for i, a in zip(df[f"{lado}_id"], df["ano"])]
        for n in historial.NOMES:
            df[f"{n}_{lado}"] = [x[n] for x in v]
    out = {"epocas_europeias": config.EPOCAS_EUROPA, "resultados": {}}
    for reg in regs:
        for sub, dd in (("todos", df), ("principal", df[df["principal"]])):
            cv = validacao_cruzada(dd.reset_index(drop=True), list(nomes), reg)
            out["resultados"][f"{reg}|{sub}"] = cv
            print(f"reg {reg} {sub}: 1X2 {cv['base']['1x2_jogo']:.5f} → {cv['fatores']['1x2_jogo']:.5f} | "
                  f"O/U {cv['base']['ou2.5_jogo']:.5f} → {cv['fatores']['ou2.5_jogo']:.5f} | 1.ª parte "
                  f"{cv['base']['1x2_1p']:.5f} → {cv['fatores']['1x2_1p']:.5f}", flush=True)
            for ep, v in cv["por_epoca"].items():
                print(f"     época {ep}: {v['jogos']} jogos, 1X2 {v['base']['1x2_jogo']:.5f} → {v['fatores']['1x2_jogo']:.5f}")
    for reg in regs:
        ef = ajustar_efeitos(df, list(nomes), reg)
        out[f"efeitos_{reg}"] = ef
        print("efeitos", reg, ef["ataque"], ef["defesa"])
    return out


def relatorio_historial() -> dict:
    """Resumo legível (JSON para a app + reports/backtest_historial.md) dos testes já corridos."""
    from . import historial
    p = config.PASTA_RELATORIOS / "backtest_historial.json"
    tudo = json.loads(p.read_text(encoding="utf-8"))
    fin, reg = tudo["final"], config.HISTORIAL["reg"]
    res = {sub: fin["resultados"][f"{reg}|{sub}"] for sub in ("todos", "principal")}
    tudo["resumo"] = {
        "jogos": res["todos"]["jogos"], "jogos_principal": res["principal"]["jogos"],
        "epocas": sorted(res["todos"]["por_epoca"]),
        "todos": {"base": res["todos"]["base"], "historial": res["todos"]["fatores"]},
        "principal": {"base": res["principal"]["base"], "historial": res["principal"]["fatores"]},
        "efeitos": {n: {"ataque": config.HISTORIAL["ataque"][n], "defesa": config.HISTORIAL["defesa"][n],
                        "texto": historial.DESCRICAO[n]} for n in config.HISTORIAL["nomes"]},
        "epocas_europeias": tudo.get("epocas_europeias"),
        "testados": [{"teste": k, "base": v["base"]["1x2_jogo"], "com": v["fatores"]["1x2_jogo"], "jogos": v["jogos"]}
                     for k, v in tudo.get("historial", {}).get("testes", {}).items()],
    }
    p.write_text(json.dumps(tudo, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    r = tudo["resumo"]
    L = ["# Backtesting — historial europeu dos clubes", "",
         f"Épocas de teste: {', '.join(f'{e}/{(int(e) + 1) % 100:02d}' for e in r['epocas'])} "
         f"({r['jogos']} jogos europeus; {r['jogos_principal']} na fase de liga e eliminatórias).", "",
         "Método: as previsões de base são as do modelo europeu (forças das equipas + força de cada liga nacional), "
         "treinado só com jogos anteriores. O efeito do historial é estimado numa época e medido na outra "
         "(validação cruzada por época). Log loss: quanto mais baixo, melhor.", "",
         "| Conjunto | 1X2 base | 1X2 com historial | Mais/menos 2,5 base | com historial |", "|---|---|---|---|---|"]
    for k, nome in (("todos", "Todos os jogos"), ("principal", "Fase de liga e eliminatórias")):
        b, h = r[k]["base"], r[k]["historial"]
        L.append(f"| {nome} | {b['1x2_jogo']:.5f} | {h['1x2_jogo']:.5f} | {b['ou2.5_jogo']:.5f} | {h['ou2.5_jogo']:.5f} |")
    L += ["", "## Efeito escolhido", "", "| Historial | Golos marcados (10 de 10 épocas) | Golos sofridos |", "|---|---|---|"]
    for n, e in r["efeitos"].items():
        L.append(f"| {e['texto']} | {np.expm1(e['ataque']) * 100:+.1f}% | {np.expm1(e['defesa']) * 100:+.1f}% |")
    L += ["", "Testados e não escolhidos (mais fracos): épocas nos oitavos ou mais da Liga dos Campeões e épocas na fase "
          "principal de qualquer prova europeia (sozinhos ou em conjunto).", "",
          "O ajuste total de cada equipa está limitado a ±0,15 em log (≈ ±16% dos golos esperados).", ""]
    if r["epocas_europeias"]:
        e3, e5 = r["epocas_europeias"].get("3"), r["epocas_europeias"].get("5")
        if e3 and e5:
            L += ["## Épocas de jogos europeus no treino (época de teste 2025/26)", "",
                  "| Épocas | Log loss 1X2 (todos) | 1X2 fase principal | Mais/menos 2,5 fase principal |", "|---|---|---|---|",
                  f"| 3 | {e3['ll_1x2']:.5f} | {e3['principal_ll_1x2']:.5f} | {e3['principal_ll_ou25']:.5f} |",
                  f"| 5 (escolhido) | {e5['ll_1x2']:.5f} | {e5['principal_ll_1x2']:.5f} | {e5['principal_ll_ou25']:.5f} |", ""]
    (config.PASTA_RELATORIOS / "backtest_historial.md").write_text("\n".join(L), encoding="utf-8")
    return r


def teste_historial(cache: Cache, anos=(2025, 2026)) -> dict:
    """Historial europeu de cada clube: ajuda a prever os jogos europeus? (validação cruzada por época)"""
    from . import historial
    from .backtest_fatores import validacao_cruzada
    partes = []
    for ano in anos:
        hoje = date(ano + 1, 6, 30) if ano < 2026 else date.today()
        d = europa.dados_europa(cache, ano, hoje)
        partes.append(bases(d, ano, config.MODELO_EUROPA))
        print(f"  bases {ano}: {len(partes[-1])} jogos ({len(d['erros'])} fontes em falta)", flush=True)
    df = pd.concat(partes, ignore_index=True)
    h = historial.Historial(historial.jogos_europeus(cache, max(anos), pedir=False))
    for lado in ("casa", "fora"):
        v = [h.de(i, a) for i, a in zip(df[f"{lado}_id"], df["ano"])]
        for n in historial.NOMES:
            df[f"{n}_{lado}"] = [x[n] for x in v]
    out = {"jogos": len(df), "principal": int(df["principal"].sum()), "testes": {}}
    for nomes in [[n] for n in historial.NOMES] + [historial.NOMES]:
        for reg in (5.0, 20.0, 100.0):
            for sub, dd in (("todos", df), ("principal", df[df["principal"]])):
                cv = validacao_cruzada(dd.reset_index(drop=True), nomes, reg)
                k = f"{'+'.join(nomes)}|{reg}|{sub}"
                out["testes"][k] = {"base": cv["base"], "fatores": cv["fatores"], "jogos": cv["jogos"]}
                print(f"{k:<45} 1X2 {cv['base']['1x2_jogo']:.5f} → {cv['fatores']['1x2_jogo']:.5f} | "
                      f"O/U2.5 {cv['base']['ou2.5_jogo']:.5f} → {cv['fatores']['ou2.5_jogo']:.5f}", flush=True)
    return out


def teste_epocas(cache: Cache, ano: int = 2025, opcoes=(3, 5)) -> dict:
    """Força das ligas estimada com 3 ou 5 épocas de jogos europeus (mais história vs mais atual)."""
    out = {}
    for n in opcoes:
        d = europa.dados_europa(cache, ano, date(ano + 1, 6, 30), epocas=n)
        ls = correr(d, ano, config.MODELO_EUROPA, True)
        pr = [l for l in ls if l["fase"] == "principal"]
        out[n] = {"jogos": len(ls), "ll_1x2": _ll(ls), "principal": len(pr), "principal_ll_1x2": _ll(pr),
                  "principal_ll_ou25": _ll(pr, "ou2.5_jogo")}
        print(f"  {n} épocas europeias: {out[n]}", flush=True)
    return out


def _ll(linhas, m="1x2_jogo"):
    P = np.array([l["probs"][m] for l in linhas])
    y = np.array([l["res"][m] for l in linhas])
    return float(-np.mean(np.log(np.clip(P[np.arange(len(y)), y], 1e-12, 1))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ano", type=int, default=2025, help="época de teste (2025 = 2025/26)")
    ap.add_argument("--grelha", action="store_true", help="experimentar vários parâmetros")
    ap.add_argument("--historial", action="store_true", help="testar o historial europeu e 3 vs 5 épocas (só cache)")
    ap.add_argument("--historial-final", action="store_true", help="efeitos finais do historial (só cache)")
    ap.add_argument("--historial-relatorio", action="store_true", help="só reescrever o relatório do historial")
    a = ap.parse_args()
    carregar_env()
    if a.historial_relatorio:
        relatorio_historial()
        return
    if a.historial_final:
        res = teste_historial_final(CacheSemRede())
        p = config.PASTA_RELATORIOS / "backtest_historial.json"
        tudo = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        tudo["final"] = res
        p.write_text(json.dumps(tudo, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
        return
    if a.historial:
        cache = CacheSemRede()
        res = {"gerado_em": datetime.now().isoformat(timespec="seconds"),
               "historial": teste_historial(cache), "epocas_europeias": teste_epocas(cache)}
        (config.PASTA_RELATORIOS / "backtest_historial.json").write_text(
            json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
        print("Resultados: reports/backtest_historial.json")
        return
    cache = Cache()
    t0 = time.time()
    d = europa.dados_europa(cache, a.ano, date(a.ano + 1, 6, 30))
    print(f"Dados: {len(d['treino'])} jogos, {d['ligas']} ligas nacionais ({time.time() - t0:.0f}s). Erros: {d['erros'][:3]}")
    base = dict(config.MODELO_EUROPA)
    if a.grelha:
        grelha = [({}, True), ({}, False), ({"esticar": 1.0}, True), ({"esticar": 1.1}, True),
                  ({"esticar": 1.3}, True), ({"xi": 0.0012}, True), ({"xi": 0.003}, True),
                  ({"reg_forca": 3.0}, True), ({"reg_forca": 10.0}, True)]
        for extra, g in grelha:
            ls = correr(d, a.ano, {**base, **extra}, g)
            pr = [l for l in ls if l["fase"] == "principal"]
            print(f"{extra or 'base'} grupos={g}: n={len(ls)} LL 1X2 {_ll(ls):.4f} | fase principal n={len(pr)} "
                  f"LL 1X2 {_ll(pr):.4f}, O/U2.5 {_ll(pr, 'ou2.5_jogo'):.4f}, 1X2 1.ª parte {_ll(pr, '1x2_1p'):.4f}",
                  flush=True)
        return
    ls = correr(d, a.ano, base, True)
    ref = correr(d, a.ano, base, False)
    pr = [l for l in ls if l["fase"] == "principal"]
    pr_ref = [l for l in ref if l["fase"] == "principal"]
    res = {"gerado_em": datetime.now().isoformat(timespec="seconds"), "epoca_teste": europa.cod_epoca(a.ano),
           "parametros": base, "todos": resumir(ls, por_liga=False), "fase_principal": resumir(pr, por_liga=False),
           "referencia_sem_ligas": {"todos_ll_1x2": _ll(ref), "principal_ll_1x2": _ll(pr_ref),
                                    "principal_ll_ou25": _ll(pr_ref, "ou2.5_jogo")}}
    for k in ("todos", "fase_principal"):
        res[k].pop("ligas", None)
    out = config.PASTA_RELATORIOS / "backtest_europa.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    L = ["# Backtesting — competições europeias", "",
         f"Gerado em {datetime.now():%Y-%m-%d %H:%M}. Época de teste: {a.ano}/{(a.ano + 1) % 100:02d} "
         f"(Liga dos Campeões, Liga Europa, Conferência). Treino: {config.EPOCAS_EUROPA} épocas de jogos europeus + "
         f"campeonatos nacionais de {d['ligas']} ligas (API-Football).", "",
         "Método: em cada semana o modelo é treinado só com jogos anteriores e prevê os jogos europeus dessa semana. "
         "Não há odds de fecho gratuitas destas provas; a referência é o mesmo modelo SEM força por liga.", "",
         "| Conjunto | Jogos | Log loss 1X2 | Referência sem ligas | Log loss O/U 2,5 | Referência |", "|---|---|---|---|---|---|"]
    L.append(f"| Todos (incl. pré-eliminatórias) | {len(ls)} | {_ll(ls):.4f} | {_ll(ref):.4f} | "
             f"{_ll(ls, 'ou2.5_jogo'):.4f} | {_ll(ref, 'ou2.5_jogo'):.4f} |")
    L.append(f"| Fase de liga e eliminatórias | {len(pr)} | {_ll(pr):.4f} | {_ll(pr_ref):.4f} | "
             f"{_ll(pr, 'ou2.5_jogo'):.4f} | {_ll(pr_ref, 'ou2.5_jogo'):.4f} |")
    L += ["", "## Fase de liga e eliminatórias — todos os mercados", "", "| Mercado | Jogos | Log loss | Brier | Erro calib. |",
          "|---|---|---|---|---|"]
    from .backtest import NOMES
    for m, v in res["fase_principal"]["mercados"].items():
        L.append(f"| {NOMES.get(m, m)} | {v['n']} | {v['log_loss']:.4f} | {v['brier']:.4f} | {v['erro_calibracao']:.4f} |")
    L += ["", "## Golos esperados vs reais (fase principal, média por jogo)", "", "| Parte | Esperado | Real |", "|---|---|---|"]
    for e, v in res["fase_principal"]["golos_esperados"].items():
        L.append(f"| {mercados.NOME_ESCOPO[e]} | {v['esperado_medio']} | {v['real_medio']} |")
    L += ["", "## Calibração do 1X2 (fase principal)", "", "| Intervalo | Nº | Previsto | Observado |", "|---|---|---|---|"]
    for c in res["fase_principal"]["mercados"]["1x2_jogo"]["calibracao"]:
        L.append(f"| {c['intervalo']} | {c['n']} | {c['previsto']:.3f} | {c['observado']:.3f} |")
    (config.PASTA_RELATORIOS / "backtest_europa.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:12]))


if __name__ == "__main__":
    main()
