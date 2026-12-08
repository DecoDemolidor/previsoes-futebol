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

import numpy as np
import pandas as pd

from . import cantos, config, equipas, estatisticas, europa, fatores, jogadores, odds_api, recalibrar, registo
from .avaliar import avaliar, resultados_recentes
from .cache import Cache, ErroFonte
from .fontes import apifootball, fdcouk, fdorg
from .modelo import ajustar, equipas_novas
from .prever import id_jogo, prever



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


def juntar_calendarios(partes: list[pd.DataFrame], inicio, fim) -> pd.DataFrame:
    """Junta os calendários das fontes (por ordem de prioridade) na janela [inicio, fim].

    Uma fonte em baixo chega aqui como tabela vazia (sem datas): é ignorada, para que a falha de
    uma fonte nunca impeça as previsões das outras (fase 9, teste com PF_SIMULAR_FALHA)."""
    partes = [p for p in partes if p is not None and len(p)]
    if not partes:
        vazio = pd.Series(dtype="datetime64[ns, UTC]").dt.tz_convert(config.FUSO)
        return pd.DataFrame({"liga": pd.Series(dtype=object), "casa": pd.Series(dtype=object),
                             "fora": pd.Series(dtype=object), "data": vazio, "dia": pd.Series(dtype=object)})
    cal = pd.concat(partes, ignore_index=True)
    cal["data"] = pd.to_datetime(cal["data"], utc=True).dt.tz_convert(config.FUSO)
    cal = cal[(cal["data"] >= inicio) & (cal["data"] <= fim)].copy()
    cal["dia"] = cal["data"].dt.date
    return cal.drop_duplicates(subset=["liga", "casa", "fora", "dia"], keep="first")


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

    # 3) Fontes externas de calendário e resultados recentes (API-Football; football-data.org)
    mapa_path = config.PASTA_ESTADO / "equipas_aprendidas.json"
    aprendidas = json.loads(mapa_path.read_text(encoding="utf-8")) if mapa_path.exists() else {}
    fx_ext = []
    ids_api: dict[tuple, int] = {}   # (liga, casa, fora, dia) → id do jogo na API-Football (avaliar marcadores)

    def integrar(liga: str, df: pd.DataFrame, api: bool = False) -> None:
        """Converte os nomes para os do football-data.co.uk, junta resultados recentes ao histórico
        e guarda os jogos agendados."""
        if df.empty:
            return
        conhecidas = {**aprendidas.get(liga, {}), **equipas.aprender(df, hist[liga])}
        aprendidas[liga] = conhecidas
        cand = set()
        if not hist[liga].empty:
            atual = hist[liga][hist[liga]["epoca"] == ep]
            cand = set(atual["casa"]) | set(atual["fora"]) or set(hist[liga]["casa"])
        nomes = set(df["casa_ext"]) | set(df["fora_ext"])
        mapa = {n: equipas.resolver(n, liga, conhecidas, cand) for n in nomes}
        # salvaguarda: dois nomes externos diferentes nunca podem dar a mesma equipa
        seguros = {**equipas.carregar_manual().get(liga, {}), **conhecidas}
        destinos: dict[str, list[str]] = {}
        for n, alvo in mapa.items():
            if alvo:
                destinos.setdefault(alvo, []).append(n)
        for alvo, ns in destinos.items():
            if len(ns) > 1:
                certos = [n for n in ns if seguros.get(n) == alvo or n == alvo]
                for n in ns:
                    if n not in certos[:1]:
                        mapa[n] = None
        df["casa"] = df["casa_ext"].map(mapa)
        df["fora"] = df["fora_ext"].map(mapa)
        df["liga"] = liga
        for _, r in df[df["casa"].isna() | df["fora"].isna()].iterrows():
            if r["estado"] == "AGENDADO" and inicio_janela <= r["data"] <= fim_janela:
                problemas.append(f"Equipa sem correspondência ({liga}): "
                                 f"{r['casa_ext'] if pd.isna(r['casa']) else r['fora_ext']}")
        df = df.dropna(subset=["casa", "fora"])
        if api:
            for r in df[df["estado"] == "TERMINADO"].itertuples():
                ids_api[(liga, r.casa, r.fora, r.data.date())] = int(r.id_ext)
        # resultados recentes ainda não publicados no football-data.co.uk
        fim = df[df["estado"] == "TERMINADO"].dropna(subset=["int_casa", "int_fora", "golos_casa", "golos_fora"])
        if not fim.empty and not hist[liga].empty:
            h = hist[liga]
            chave_h = set(zip(h["casa"], h["fora"], h["data"].dt.date))
            novos = fim[[(c, f, d.date()) not in chave_h for c, f, d in zip(fim["casa"], fim["fora"], fim["data"])]]
            if len(novos):
                add = novos[["liga", "data", "casa", "fora", "golos_casa", "golos_fora", "int_casa", "int_fora"]].copy()
                add["epoca"] = ep
                hist[liga] = pd.concat([h, add], ignore_index=True).sort_values("data").reset_index(drop=True)
        fx_ext.append(df[df["estado"] == "AGENDADO"])

    for nome, ativa, obter in (
        ("API-Football", apifootball.chave(),
         lambda liga: apifootball.jogos(cache, liga, ep, t0.date()) if liga in apifootball.IDS else None),
        ("football-data.org", fdorg.chave(),
         lambda liga: fdorg.jogos_epoca(cache, config.LIGAS[liga]["fdorg"], ep) if config.LIGAS[liga]["fdorg"] else None),
    ):
        if not ativa:
            fonte(nome, True, "não configurada (sem chave de API; opcional)")
            continue
        erros, desat = [], False
        for liga in config.LIGAS:
            try:
                res = obter(liga)
            except (ErroFonte, apifootball.ErroAPI) as e:
                erros.append(f"{liga}: {e}")
                continue
            if res is None:
                continue
            df, d = res
            desat |= d
            integrar(liga, df, api=nome == "API-Football")
        fonte(nome, not erros, "; ".join(erros), desat)
        problemas.extend(f"{nome} {e}" for e in erros)
    mapa_path.parent.mkdir(parents=True, exist_ok=True)
    mapa_path.write_text(json.dumps(aprendidas, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    if not (apifootball.chave() or fdorg.chave()):
        avisos.append("Calendário limitado aos próximos dias: falta uma chave de API (API-Football ou football-data.org).")

    # 4) Juntar calendários (API-Football > football-data.org > fixtures.csv)
    cal = juntar_calendarios([*fx_ext, fx_couk.assign(origem="fixtures")], inicio_janela, fim_janela)
    # odds de referência a partir do fixtures.csv
    odds_ref = {}
    for _, r in fx_couk.iterrows():
        o = {k: r[k] for k in ("media_1", "media_x", "media_2", "max_1", "max_x", "max_2",
                               "media_over25", "media_under25") if k in r and pd.notna(r[k])}
        if o:
            odds_ref[(r["liga"], r["casa"], r["fora"], r["data"].date())] = o

    # 4b) Cantos reais por parte (API-Football): recolhidos aos poucos, guardados na cache
    partes = pd.DataFrame()
    epocas_api: dict[str, pd.DataFrame] = {}   # época atual de cada competição (ids da API-Football)
    if apifootball.chave():
        try:
            fx = []
            for liga, lid in apifootball.IDS.items():
                df, _ = apifootball.epoca(cache, lid, apifootball.ano_api(ep), apifootball.IDADE_EPOCA_ATUAL)
                epocas_api[liga] = df
                fx.append(df[df["estado"] == "TERMINADO"].assign(liga=liga))
            partes, n_novos = cantos.cantos_partes(cache, pd.concat(fx, ignore_index=True))
            print(f"Cantos por parte: {len(partes)} jogos ({n_novos} pedidos novos).")
        except Exception as e:  # noqa: BLE001
            avisos.append(f"Cantos por parte: {type(e).__name__}: {e} (só o jogo completo fica disponível).")

    # 4c) Jogadores (marcadores), lesões e castigos: recolha gradual com a quota que sobra
    ctx_jog, info_jog = None, None
    if apifootball.chave():
        try:
            orc = jogadores.orcamento(cache)
            ctx_jog = jogadores.Contexto(cache, apifootball.ano_api(ep), orc)
            info_jog = {"ligas": ctx_jog.info, "pedidos_disponiveis": orc.n + orc.gastos}
            print(f"Jogadores: {len(ctx_jog.completas)} ligas completas; {orc.gastos} pedidos.")
        except Exception as e:  # noqa: BLE001
            avisos.append(f"Marcadores: {type(e).__name__}: {e} (marcadores indisponíveis).")

    def dados_jogadores(liga, r, epoca_df=None):
        if ctx_jog is None:
            return None
        try:
            return ctx_jog.para_jogo(liga, r, epoca_df)
        except Exception as e:  # noqa: BLE001
            msg = f"Marcadores ({liga}): {type(e).__name__}: {e}"
            if msg not in avisos:
                avisos.append(msg)
            return None

    # 4d) Fatores de contexto: calendário (descanso, jogos europeus) e classificação de cada equipa
    ctx_fat = None
    try:
        ctx_fat = fatores.Contexto(cache, hist, cal, ep, apifootball.ano_api(ep))
    except Exception as e:  # noqa: BLE001
        avisos.append(f"Fatores de contexto: {type(e).__name__}: {e} (previsões sem ajuste de contexto).")

    def contexto_de(fn, liga):
        """Chama fn(r, neutro) sem deixar que uma falha nos fatores impeça a previsão."""
        def f(r, neutro):
            if ctx_fat is None:
                return None
            try:
                return fn(r, neutro)
            except Exception as e:  # noqa: BLE001
                msg = f"Fatores de contexto ({liga}): {type(e).__name__}: {e}"
                if msg not in avisos:
                    avisos.append(msg)
                return None
        return f

    # 5) Treinar e prever
    resumos, n_reg = [], {"novo": 0, "atualizado": 0, "congelado": 0}
    pasta_dados = config.PASTA_SITE / "dados"
    if pasta_dados.exists():
        shutil.rmtree(pasta_dados)
    modelos_info = {}

    recolha_odds: dict = {}

    def odds_da_api(jogos_cal: pd.DataFrame, liga: str) -> dict:
        """Odds das casas (API-Football) dos jogos ainda por começar; uma falha só as deixa de fora."""
        if not apifootball.chave() or "id_ext" not in jogos_cal:
            return {}
        fut = jogos_cal[(jogos_cal["data"] > pd.Timestamp(t0)) & jogos_cal["id_ext"].notna()]
        if fut.empty:
            return {}
        try:
            o, info = odds_api.recolher(cache, fut["id_ext"].astype(int))
            recolha_odds[liga] = info
            return o
        except Exception as e:  # noqa: BLE001
            avisos.append(f"Odds das casas ({liga}): {type(e).__name__}: {e}")
            return {}

    def publicar(liga: str, mod, jogos_cal: pd.DataFrame, cantos_mod=None, epoca_df=None, ctx_fn=None,
                 estat_mods=None) -> None:
        odds_jogos = odds_da_api(jogos_cal, liga)
        for _, r in jogos_cal.sort_values("data").iterrows():
            ref = odds_ref.get((liga, r["casa"], r["fora"], r["data"].date()))
            id_ext = r.get("id_ext")
            oj = odds_jogos.get(int(id_ext)) if id_ext is not None and pd.notna(id_ext) else None
            jor = r.get("jornada")
            extra = {"jornada": int(jor) if jor is not None and pd.notna(jor) else None}
            ronda = r.get("ronda")
            if isinstance(ronda, str) and europa.fase(ronda):
                extra["fase"] = europa.fase(ronda)
            neutro = isinstance(ronda, str) and europa.neutro(ronda)
            res, det, reg = prever(mod, liga, r["casa"], r["fora"], r["data"],
                                   {"fonte": "football-data.co.uk (média e máximo do mercado)", **ref} if ref else None,
                                   extra, neutro=neutro, cantos_mod=cantos_mod,
                                   jogadores=dados_jogadores(liga, r, epoca_df),
                                   contexto=ctx_fn(r, neutro) if ctx_fn else None, estat_mods=estat_mods,
                                   odds_api=oj)
            resumos.append(res)
            _escrever(pasta_dados / "jogo" / f"{res['id']}.json", det)
            # id do jogo na API-Football (só esta fonte traz casa_id): cruzar com quem marcou
            casa_id = r.get("casa_id")
            if reg.get("marcadores") and id_ext is not None and pd.notna(id_ext) and casa_id is not None and pd.notna(casa_id):
                reg["id_ext"] = int(id_ext)
            n_reg[registo.guardar(reg, t0)] += 1

    params_auto = recalibrar.parametros_ativos()   # alterados pela recalibração automática (fase 9)
    for liga in config.LIGAS:
        jogos_liga = cal[cal["liga"] == liga]
        if hist[liga].empty:
            if len(jogos_liga):
                problemas.append(f"{liga}: sem histórico, {len(jogos_liga)} jogos sem previsão")
            continue
        try:
            novas = equipas_novas(hist[liga], ep)
            mod = ajustar(hist[liga], liga, pd.Timestamp(t0), params=params_auto, novas=novas)
        except Exception as e:  # noqa: BLE001
            problemas.append(f"{liga}: falha no treino ({type(e).__name__}: {e})")
            continue
        modelos_info[liga] = {"treinado_ate": mod.data_treino, "jogos": mod.n_jogos,
                              "rho": [round(x, 4) for x in mod.rho]}
        mod_c = None
        try:
            mod_c = cantos.ajustar_cantos(hist[liga], liga, pd.Timestamp(t0))
            cantos.definir_partes(mod_c, partes, liga)
            modelos_info[liga]["cantos"] = {"jogos": mod_c.n_jogos, "k": round(mod_c.k, 2),
                                            "jogos_com_partes": mod_c.n_jogos_partes,
                                            "partes_proprias": mod_c.partes_proprias}
        except Exception as e:  # noqa: BLE001
            problemas.append(f"{liga}: falha no modelo de cantos ({type(e).__name__}: {e})")
        # P3: remates, remates à baliza e cartões (só jogo completo; uma falha só os torna indisponíveis)
        estat_m = {}
        if len(jogos_liga):
            h_est = estatisticas.preparar(hist[liga])
            for stat in estatisticas.ESTATS:
                try:
                    estat_m[stat] = estatisticas.ajustar(h_est, liga, pd.Timestamp(t0), stat)
                except Exception as e:  # noqa: BLE001
                    avisos.append(f"{liga}: {estatisticas.ESTATS[stat]['nome'].lower()} indisponíveis ({type(e).__name__}: {e})")
            if estat_m:
                modelos_info[liga]["estatisticas"] = {s: m.n_jogos for s, m in estat_m.items()}
        ctx_fn = contexto_de(lambda r, neutro, liga=liga, mod=mod: ctx_fat.liga(liga, r["casa"], r["fora"], r["data"], mod, neutro), liga)
        publicar(liga, mod, jogos_liga, mod_c, epocas_api.get(liga), ctx_fn, estat_m)

    # 5') Competições só com dados da API-Football: europeias (modelo entre ligas) e Liga Saudita
    recolha_cantos: dict = {}
    if apifootball.chave():
        ano = apifootball.ano_api(ep)
        erros_api, desat_api = [], False
        na_janela = lambda df: df[(df["estado"] == "AGENDADO") & (df["data"] >= inicio_janela)  # noqa: E731
                                  & (df["data"] <= fim_janela)]
        de, ligas_api = None, {}
        try:
            de = europa.dados_europa(cache, ano, t0.date())
            desat_api |= de["desatualizado"]
            for e in de["erros"]:  # uma liga nacional em falta só torna o modelo um pouco menos preciso
                (avisos if e.startswith("liga ") else erros_api).append(f"API-Football {e}")
        except Exception as e:  # noqa: BLE001
            erros_api.append(f"competições europeias: {type(e).__name__}: {e}")
        for cod, c in config.COMPETICOES_API.items():
            if c["tipo"] != "liga":
                continue
            try:
                h, errs, d = europa.dados_liga(cache, cod, ano)
                erros_api += [f"API-Football {x}" for x in errs]
                desat_api |= d
                if h.empty:
                    raise RuntimeError("sem jogos")
                ligas_api[cod] = h
            except Exception as e:  # noqa: BLE001
                erros_api.append(f"{c['nome']}: {type(e).__name__}: {e}")

        # Cantos do jogo completo (API-Football), recolhidos aos poucos e guardados na cache.
        # Prioridade: Liga Saudita, jogos europeus desta época, das anteriores, ligas nacionais.
        partes_rec = [h.assign(prioridade=0) for h in ligas_api.values()]
        if de is not None:
            t = de["treino"]
            eu_lig = t["liga"].isin(["CL", "EL", "ECL"])
            partes_rec.append(t.assign(prioridade=np.where(eu_lig, np.where(t["ano"] == ano, 1, 2),
                                                           np.where(t["ano"] >= ano, 3, 4))))
        com_cantos = {}
        cols_estat = ["cantos_casa", "cantos_fora", *sum(cantos.COLUNAS_EXTRA.values(), ())]
        estat_df = pd.DataFrame(columns=cols_estat, dtype=float)
        if partes_rec and config.CANTOS_API_ATIVO:
            todos_rec = pd.concat(partes_rec, ignore_index=True)
            todos_rec, info_rec = cantos.recolher_estat(cache, todos_rec, cantos.limite_lotes(cache))
            print(f"Cantos, remates e cartões (API-Football): {info_rec}")
            recolha_cantos.update(info_rec)
            com_cantos = dict(zip(todos_rec["id_ext"].astype(int), zip(todos_rec["cantos_casa"], todos_rec["cantos_fora"])))
            estat_df = todos_rec.assign(id_ext=todos_rec["id_ext"].astype(int)).drop_duplicates("id_ext").set_index("id_ext")[cols_estat]

        # Cantos reais por parte (1 pedido por jogo, guardados 1 ano) → fração da 1.ª parte medida em
        # cada competição: Saudita (3 épocas) e europeias juntas (2 épocas), só jogos com cantos do jogo.
        partes_todas = partes
        if com_cantos:
            try:
                fx_p = [h[(h["estado"] == "TERMINADO") & (h["ano"] >= ano - 2)].assign(liga=cod)
                        for cod, h in ligas_api.items()]
                if de is not None:
                    t = de["treino"]
                    fx_p.append(t[t["liga"].isin(["CL", "EL", "ECL"]) & (t["ano"] >= ano - 1)
                                  & (t["estado"] == "TERMINADO")].assign(liga="europa"))
                fx_p = pd.concat(fx_p, ignore_index=True)
                fx_p = fx_p[[pd.notna(com_cantos.get(int(i), (np.nan,))[0]) for i in fx_p["id_ext"]]]
                partes_api, n_p = cantos.cantos_partes(cache, fx_p, cantos.limite_partes(cache))
                print(f"Cantos por parte (europeias e Saudita): {len(partes_api)} jogos ({n_p} pedidos novos).")
                recolha_cantos["partes"] = {"jogos": len(partes_api), "pedidos": n_p}
                if len(partes_api):
                    partes_todas = pd.concat([partes, partes_api], ignore_index=True)
            except Exception as e:  # noqa: BLE001
                avisos.append(f"Cantos por parte (europeias e Saudita): {type(e).__name__}: {e}")

        def juntar_cantos(df):
            """Cantos, remates, remates à baliza e cartões do jogo completo (NaN onde não há)."""
            x = estat_df.reindex(df["id_ext"].astype(int)).to_numpy(dtype=float)
            return df.assign(**{c: x[:, k] for k, c in enumerate(cols_estat)})

        def modelos_estat(df, nome, grupos=None):
            """Remates, remates à baliza e cartões validados para esta competição (config.ESTAT_API)."""
            out = {}
            for stat in config.ESTAT_API.get(nome, []):
                try:
                    out[stat] = estatisticas.ajustar(juntar_cantos(df), nome, pd.Timestamp(t0), stat, grupos=grupos)
                except ValueError:
                    continue   # poucos jogos com dados: fica "indisponível"
            if out:
                modelos_info.setdefault(nome, {})["estatisticas"] = {s: m.n_jogos for s, m in out.items()}
            return out

        def modelo_cantos(df, nome, grupos=None):
            if not config.CANTOS_API_ATIVO:
                return None
            try:
                m = cantos.ajustar_cantos(juntar_cantos(df), nome, pd.Timestamp(t0), grupos=grupos)
            except ValueError:
                return None  # ainda poucos jogos com cantos: fica "indisponível"
            cantos.definir_partes(m, partes_todas, nome)
            modelos_info.setdefault(nome, {})["cantos"] = {"jogos": m.n_jogos, "k": round(m.k, 2),
                                                           "jogos_com_partes": m.n_jogos_partes,
                                                           "partes_proprias": m.partes_proprias}
            return m

        # Marcadores dos clubes europeus de outros campeonatos (os que têm estatísticas de jogadores)
        if de is not None and ctx_jog is not None:
            try:
                novas = ctx_jog.adicionar_ligas(de.get("ligas_info") or {})
                print(f"Jogadores dos campeonatos dos clubes europeus: {len(novas)} ligas completas a mais; "
                      f"{ctx_jog.orc.gastos} pedidos no total.")
            except Exception as e:  # noqa: BLE001
                avisos.append(f"Jogadores das ligas nacionais dos clubes europeus: {type(e).__name__}: {e}")
        if de is not None:
            try:
                mod = ajustar(de["treino"], "europa", pd.Timestamp(t0), params=config.MODELO_EUROPA,
                              grupos=de["grupos"])
                modelos_info["europa"] = {"treinado_ate": mod.data_treino, "jogos": mod.n_jogos,
                                          "ligas_nacionais": de["ligas"], "equipas": len(mod.equipas),
                                          "rho": [round(x, 4) for x in mod.rho]}
                mod_c = modelo_cantos(de["treino"], "europa", de["grupos"])
                estat_eu = modelos_estat(de["treino"], "europa", de["grupos"])
                eu = de["europa"]
                ctx_eu = None
                if ctx_fat is not None:
                    try:   # historial europeu de 10 épocas (as passadas ficam guardadas 30 dias)
                        ctx_fat.preparar_europa(cache, de, mod, ano)
                        ctx_eu = contexto_de(lambda r, neutro: ctx_fat.europa(r, neutro), "europeias")
                        modelos_info["europa"]["historial_completo"] = ctx_fat.eu["completo"]
                    except Exception as e:  # noqa: BLE001
                        avisos.append(f"Historial europeu: {type(e).__name__}: {e} (sem ajuste pelo historial).")
                for cod, c in config.COMPETICOES_API.items():
                    if c["tipo"] != "europa":
                        continue
                    df = eu[eu["liga"] == cod]
                    hist[cod] = juntar_cantos(df[df["estado"] == "TERMINADO"])   # (cantos para a autoavaliação)
                    publicar(cod, mod, na_janela(df), mod_c, df, ctx_eu, estat_eu)
            except Exception as e:  # noqa: BLE001
                erros_api.append(f"competições europeias: {type(e).__name__}: {e}")
        for cod, h in ligas_api.items():
            try:
                treino = h[h["estado"] == "TERMINADO"]
                mod = ajustar(treino, cod, pd.Timestamp(t0), novas=equipas_novas(treino, ep))
                modelos_info[cod] = {**modelos_info.get(cod, {}), "treinado_ate": mod.data_treino,
                                     "jogos": mod.n_jogos, "rho": [round(x, 4) for x in mod.rho]}
                hist[cod] = juntar_cantos(treino)
                publicar(cod, mod, na_janela(h), modelo_cantos(treino, cod), h, None, modelos_estat(treino, cod))
            except Exception as e:  # noqa: BLE001
                erros_api.append(f"{config.COMPETICOES_API[cod]['nome']}: {type(e).__name__}: {e}")
        fonte("API-Football (europeias e Liga Saudita)", not erros_api, "; ".join(erros_api[:5]), desat_api)
        problemas.extend(erros_api)
    else:
        avisos.append("Competições europeias e Liga Saudita indisponíveis: precisam da chave da API-Football.")

    # 5a) Resultados dos últimos 60 dias (a app cruza-os com as odds guardadas no telemóvel)
    resultados = {}
    limite = t0 - timedelta(days=60)
    for liga, h in hist.items():
        if h.empty:
            continue
        rec = h[h["data"] >= limite].dropna(subset=["golos_casa", "golos_fora", "int_casa", "int_fora"])
        for _, r in rec.iterrows():
            resultados[id_jogo(liga, r["data"], r["casa"], r["fora"])] = {
                "int": [int(r["int_casa"]), int(r["int_fora"])], "final": [int(r["golos_casa"]), int(r["golos_fora"])]}
    _escrever(pasta_dados / "resultados.json", resultados)
    try:   # página "Resultados": cada resultado com a previsão registada antes do jogo
        _escrever(pasta_dados / "resultados_recentes.json", resultados_recentes(hist, agora=t0))
    except Exception as e:  # noqa: BLE001
        avisos.append(f"Página Resultados: {type(e).__name__}: {e}")

    # 5b) Autoavaliação das previsões registadas antes de cada jogo
    def eventos_fn(ids):
        """Golos por jogador dos jogos registados (guardados para sempre; pede os que faltam)."""
        if ctx_jog is not None:
            return jogadores.recolher_eventos(cache, ids, ctx_jog.orc)
        return cache.eventos_obter(ids)

    try:
        aval = avaliar(hist, agora=t0, eventos_fn=eventos_fn, ids_cal=ids_api)
        avaliacao_info = {"jogos_avaliados": aval["n_jogos"], "a_espera_de_resultado": aval["pendentes"]}
        if aval.get("marcadores"):
            avaliacao_info["marcadores_jogos_avaliados"] = aval["marcadores"].get("jogos")
    except Exception as e:  # noqa: BLE001
        problemas.append(f"Avaliação: {type(e).__name__}: {e}")
        avaliacao_info, aval = None, None

    # 5c) Auto-recalibração: só se a calibração piorar de forma consistente (vale a partir da próxima atualização)
    recal_info = {"parametros": {**{k: config.MODELO[k] for k in recalibrar.PERMITIDOS}, **params_auto}}
    try:
        precisa, motivo = recalibrar.verificar(aval, t0)
        recal_info["verificacao"] = motivo
        if precisa:
            entrada = recalibrar.recalibrar({k: v for k, v in hist.items() if k in config.LIGAS}, t0, motivo)
            recal_info["ultima"] = entrada
            if entrada["mudou"]:
                avisos.append(f"Recalibração automática: {entrada['antes']} → {entrada['melhor']} ({motivo}).")
    except Exception as e:  # noqa: BLE001
        avisos.append(f"Recalibração: {type(e).__name__}: {e}")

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
        "recolha_cantos": recolha_cantos or None,
        "recolha_odds": recolha_odds or None,
        "jogadores": info_jog,
        "registo": n_reg,
        "avaliacao": avaliacao_info,
        "recalibracao": recal_info,
        "fatores": {"ligas": config.FATORES.get("nomes", []), "europa": config.HISTORIAL.get("nomes", []),
                    "contexto_disponivel": ctx_fat is not None},
        "versao_modelo": config.VERSAO_MODELO,
    }
    ligas = {k: {"nome": v["nome"], "pais": v["pais"], "ordem": v["ordem"]} for k, v in config.TODAS.items()}
    _escrever(pasta_dados / "jogos.json", {"gerado_em": estado["atualizado_em"], "ligas": ligas,
                                           "jogos": sorted(resumos, key=lambda x: (x["data"], x["liga"]))})
    _escrever(pasta_dados / "estado.json", estado)
    for nome in ("backtest.json", "backtest_europa.json", "backtest_cantos.json", "backtest_cantos_api.json",
                 "backtest_estatisticas.json", "backtest_estatisticas_api.json", "backtest_fatores.json",
                 "backtest_historial.json",
                 "backtest_marcadores.json"):
        bt = config.PASTA_RELATORIOS / nome
        if bt.exists():
            shutil.copy(bt, pasta_dados / nome)
    for nome in ("avaliacao.json", "recalibracoes.json"):
        f = config.PASTA_ESTADO / nome
        if f.exists():
            shutil.copy(f, pasta_dados / nome)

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
