"""Atualização completa: dados → treino → previsões → ficheiros da app.

Uso:  uv run python -m pipeline.atualizar
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
import traceback
from datetime import datetime, timedelta

import pandas as pd

from . import config, equipas, registo
from .avaliar import avaliar
from .cache import Cache, ErroFonte
from .fontes import fdcouk, fdorg
from .modelo import ajustar, equipas_novas
from .prever import id_jogo, prever

ESTADOS_AGENDADOS = {"SCHEDULED", "TIMED"}


def carregar_env() -> None:
    """Lê o ficheiro .env local (se existir) para as variáveis de ambiente."""
    p = config.RAIZ / ".env"
    if not p.exists():
        return
    for linha in p.read_text(encoding="utf-8-sig").splitlines():
        linha = linha.strip()
        if linha and not linha.startswith("#") and "=" in linha:
            k, v = linha.split("=", 1)
            if v.strip():
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _escrever(p, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main() -> int:
    carregar_env()
    t0 = config.agora()
    ep = config.epoca_de(t0.date())
    epocas = config.epocas_ate(ep, config.EPOCAS_TREINO)
    inicio_janela = t0 - timedelta(hours=2, minutes=30)
    fim_janela = (t0 + timedelta(days=config.DIAS_HORIZONTE)).replace(hour=23, minute=59, second=59)
    cache = Cache()
    fontes: dict[str, dict] = {}
    avisos: list[str] = []
    problemas: list[str] = []

    def fonte(nome, ok, msg="", desat=False):
        fontes[nome] = {"ok": ok, "mensagem": msg, "desatualizado": desat}

    # 1) Histórico (football-data.co.uk)
    hist: dict[str, pd.DataFrame] = {}
    desat_total = False
    for liga in config.LIGAS:
        try:
            hist[liga], d = fdcouk.historico(cache, liga, epocas, ep)
            desat_total |= d
        except ErroFonte as e:
            problemas.append(f"Histórico {liga}: {e}")
            hist[liga] = pd.DataFrame()
    fonte("football-data.co.uk (resultados)", not any(p.startswith("Histórico") for p in problemas),
          "; ".join(p for p in problemas if p.startswith("Histórico")), desat_total)

    # 2) Calendário de referência e odds (fixtures.csv)
    try:
        fx_couk, d = fdcouk.proximos_jogos(cache)
        fonte("football-data.co.uk (próximos jogos)", True, "", d)
    except ErroFonte as e:
        fx_couk = pd.DataFrame(columns=["liga", "casa", "fora", "data"])
        fonte("football-data.co.uk (próximos jogos)", False, str(e))
        problemas.append(f"fixtures.csv: {e}")

    # 3) football-data.org: calendário completo + resultados recentes
    mapa_path = config.PASTA_ESTADO / "equipas_aprendidas.json"
    aprendidas = json.loads(mapa_path.read_text(encoding="utf-8")) if mapa_path.exists() else {}
    fx_org = []
    if fdorg.chave():
        erros_org, desat_org = [], False
        for liga, info in config.LIGAS.items():
            if not info["fdorg"]:
                continue
            try:
                df, d = fdorg.jogos_epoca(cache, info["fdorg"], ep)
                desat_org |= d
            except ErroFonte as e:
                erros_org.append(f"{liga}: {e}")
                continue
            if df.empty:
                continue
            conhecidas = {**aprendidas.get(liga, {}), **equipas.aprender(df, hist[liga])}
            aprendidas[liga] = conhecidas
            cand = set()
            if not hist[liga].empty:
                atual = hist[liga][hist[liga]["epoca"] == ep]
                cand = set(atual["casa"]) | set(atual["fora"]) or set(hist[liga]["casa"])
            df["casa"] = [equipas.resolver(n, liga, conhecidas, cand) for n in df["casa_fdorg"]]
            df["fora"] = [equipas.resolver(n, liga, conhecidas, cand) for n in df["fora_fdorg"]]
            df["liga"] = liga
            for _, r in df[df["casa"].isna() | df["fora"].isna()].iterrows():
                if r["estado"] in ESTADOS_AGENDADOS and inicio_janela <= r["data"] <= fim_janela:
                    problemas.append(f"Equipa sem correspondência ({liga}): "
                                     f"{r['casa_fdorg'] if pd.isna(r['casa']) else r['fora_fdorg']}")
            df = df.dropna(subset=["casa", "fora"])
            # resultados recentes ainda não publicados no football-data.co.uk
            fim = df[(df["estado"] == "FINISHED")].dropna(subset=["int_casa", "int_fora"])
            if not fim.empty and not hist[liga].empty:
                h = hist[liga]
                chave_h = set(zip(h["casa"], h["fora"], h["data"].dt.date))
                novos = fim[[(c, f, d.date()) not in chave_h for c, f, d in zip(fim["casa"], fim["fora"], fim["data"])]]
                if len(novos):
                    add = novos[["liga", "data", "casa", "fora", "golos_casa", "golos_fora", "int_casa", "int_fora"]].copy()
                    add["epoca"] = ep
                    hist[liga] = pd.concat([h, add], ignore_index=True).sort_values("data").reset_index(drop=True)
            fx_org.append(df[df["estado"].isin(ESTADOS_AGENDADOS)])
        fonte("football-data.org", not erros_org, "; ".join(erros_org), desat_org)
        if erros_org:
            problemas.extend(f"football-data.org {e}" for e in erros_org)
        mapa_path.parent.mkdir(parents=True, exist_ok=True)
        mapa_path.write_text(json.dumps(aprendidas, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    else:
        fonte("football-data.org", False, "sem chave de API: calendário limitado aos próximos dias")
        avisos.append("Calendário limitado: falta a chave do football-data.org.")

    # 4) Juntar calendários (o football-data.org tem prioridade; fixtures.csv completa)
    cal = pd.concat([*fx_org, fx_couk.assign(origem="fixtures")] if fx_org else [fx_couk], ignore_index=True)
    cal = cal[(cal["data"] >= inicio_janela) & (cal["data"] <= fim_janela)].copy()
    cal["dia"] = cal["data"].dt.date
    cal = cal.drop_duplicates(subset=["liga", "casa", "fora", "dia"], keep="first")
    # odds de referência a partir do fixtures.csv
    odds_ref = {}
    for _, r in fx_couk.iterrows():
        o = {k: r[k] for k in ("media_1", "media_x", "media_2", "max_1", "max_x", "max_2",
                               "media_over25", "media_under25") if k in r and pd.notna(r[k])}
        if o:
            odds_ref[(r["liga"], r["casa"], r["fora"], r["data"].date())] = o

    # 5) Treinar e prever
    resumos, n_reg = [], {"novo": 0, "atualizado": 0, "congelado": 0}
    pasta_dados = config.PASTA_SITE / "dados"
    if pasta_dados.exists():
        shutil.rmtree(pasta_dados)
    modelos_info = {}
    for liga in config.LIGAS:
        jogos_liga = cal[cal["liga"] == liga]
        if hist[liga].empty:
            if len(jogos_liga):
                problemas.append(f"{liga}: sem histórico, {len(jogos_liga)} jogos sem previsão")
            continue
        try:
            novas = equipas_novas(hist[liga], ep)
            mod = ajustar(hist[liga], liga, pd.Timestamp(t0), novas=novas)
        except Exception as e:  # noqa: BLE001
            problemas.append(f"{liga}: falha no treino ({type(e).__name__}: {e})")
            continue
        modelos_info[liga] = {"treinado_ate": mod.data_treino, "jogos": mod.n_jogos,
                              "rho": [round(x, 4) for x in mod.rho]}
        for _, r in jogos_liga.sort_values("data").iterrows():
            ref = odds_ref.get((liga, r["casa"], r["fora"], r["data"].date()))
            extra = {"jornada": int(r["jornada"]) if "jornada" in r and pd.notna(r.get("jornada")) else None}
            res, det, reg = prever(mod, liga, r["casa"], r["fora"], r["data"],
                                   {"fonte": "football-data.co.uk (média e máximo do mercado)", **ref} if ref else None,
                                   extra)
            resumos.append(res)
            _escrever(pasta_dados / "jogo" / f"{res['id']}.json", det)
            n_reg[registo.guardar(reg, t0)] += 1

    # 5b) Autoavaliação das previsões registadas antes de cada jogo
    try:
        aval = avaliar(hist, agora=t0)
        avaliacao_info = {"jogos_avaliados": aval["n_jogos"], "a_espera_de_resultado": aval["pendentes"]}
    except Exception as e:  # noqa: BLE001
        problemas.append(f"Avaliação: {type(e).__name__}: {e}")
        avaliacao_info = None

    # 6) Estado do sistema
    if problemas:
        estado_geral = "falha"
    elif any(f.get("desatualizado") for f in fontes.values()):
        estado_geral = "desatualizado"
    else:
        estado_geral = "ok"
    estado = {
        "atualizado_em": t0.isoformat(timespec="seconds"),
        "estado": estado_geral,
        "fontes": fontes,
        "avisos": avisos,
        "problemas": problemas,
        "janela": [inicio_janela.date().isoformat(), fim_janela.date().isoformat()],
        "modelos": modelos_info,
        "registo": n_reg,
        "avaliacao": avaliacao_info,
        "versao_modelo": config.VERSAO_MODELO,
    }
    ligas = {k: {"nome": v["nome"], "pais": v["pais"], "ordem": v["ordem"]} for k, v in config.LIGAS.items()}
    _escrever(pasta_dados / "jogos.json", {"gerado_em": estado["atualizado_em"], "ligas": ligas,
                                           "jogos": sorted(resumos, key=lambda x: (x["data"], x["liga"]))})
    _escrever(pasta_dados / "estado.json", estado)
    bt = config.PASTA_RELATORIOS / "backtest.json"
    if bt.exists():
        shutil.copy(bt, pasta_dados / "backtest.json")
    aval = config.PASTA_ESTADO / "avaliacao.json"
    if aval.exists():
        shutil.copy(aval, pasta_dados / "avaliacao.json")

    # 7) Copiar a app (web/) para o site
    for f in config.PASTA_WEB.rglob("*"):
        if f.is_file():
            destino = config.PASTA_SITE / f.relative_to(config.PASTA_WEB)
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f, destino)
    # versão dos dados para o service worker saber que há novidades
    (config.PASTA_SITE / "versao.txt").write_text(estado["atualizado_em"], encoding="utf-8")

    cache.fechar()
    print(f"Estado: {estado_geral}. Jogos com previsão: {len(resumos)}. Registo: {n_reg}.")
    for p in problemas:
        print(f"  PROBLEMA: {p}")
    for a in avisos:
        print(f"  aviso: {a}")
    (config.PASTA_ESTADO).mkdir(parents=True, exist_ok=True)
    (config.PASTA_ESTADO / "ultimo_estado.json").write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(1)
