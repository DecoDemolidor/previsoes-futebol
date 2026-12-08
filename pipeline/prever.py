"""Constrói a previsão completa de um jogo (o JSON que a app mostra)."""
from __future__ import annotations

import re
import unicodedata

import pandas as pd

from . import config, mercados
from .modelo import ModeloLiga


def slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def id_jogo(liga: str, data: pd.Timestamp, casa: str, fora: str) -> str:
    return f"{liga}-{data:%Y%m%d}-{slug(casa)}-{slug(fora)}"


def prever(modelo: ModeloLiga, liga: str, casa: str, fora: str, data: pd.Timestamp,
           odds_ref: dict | None = None, extra: dict | None = None, neutro: bool = False,
           avisos: list[str] | None = None, cantos_mod=None,
           jogadores: dict | None = None, contexto: dict | None = None,
           estat_mods: dict | None = None, odds_api: dict | None = None) -> tuple[dict, dict, dict]:
    """Devolve (resumo para a lista, detalhe para a página do jogo, registo pré-jogo).

    `odds_api` (odds_api.resumir): odds das casas antes do jogo; só informação ao lado de cada
    mercado e no registo (comparação com o mercado depois do jogo), nunca mudam as probabilidades.

    `contexto` (fatores.Contexto.liga/.europa): fatores do jogo; os validados no backtesting
    ajustam as taxas ANTES de todos os mercados (golos, marcadores), os outros são só informação.
    `estat_mods`: {"remates"|"remates_baliza"|"cartoes": modelo} (P3, só jogo completo)."""
    t = modelo.taxas(casa, fora, neutro)
    ctx_out, reg_ctx = None, None
    if contexto:
        from . import fatores
        t_base = t
        t, aj = fatores.ajustar_taxas(t, contexto["fc"], contexto["ff"], contexto["ef"], contexto.get("chave_casa"))
        usados = list(contexto["ef"].get("nomes", [])) + (["casa_equipa"] if contexto["ef"].get("casa_equipa") else [])
        ctx_out = {"tipo": contexto["tipo"], "casa": contexto["casa"], "fora": contexto["fora"],
                   "fator_casa_liga": contexto.get("fator_casa_liga"), "efeitos": aj["efeitos"],
                   "ajuste": {"casa": aj["golos_casa"], "fora": aj["golos_fora"]}, "fatores_ativos": usados,
                   "notas": contexto.get("notas", []),
                   "esperados_sem_ajuste": [round(t_base["l1"] + t_base["l2"], 3), round(t_base["m1"] + t_base["m2"], 3)]}
        reg_ctx = {"ajuste": [aj["golos_casa"], aj["golos_fora"]], "efeitos": [[e["lado"], e["fator"]] for e in aj["efeitos"]]}
    aus_info = None
    if jogadores and config.AUSENCIAS and liga in config.LIGAS and jogadores.get("fonte_ausencias"):
        # lesionados e castigados conhecidos tiram força à equipa (validado só nas 8 ligas)
        from . import marcadores
        t, aus_info = marcadores.ajustar_por_ausencias(t, jogadores, config.AUSENCIAS["beta"], config.AUSENCIAS["limite"])
    mat = mercados.matrizes(t, config.MODELO["max_golos_parte"])
    esp = {e: [round(x, 3) for x in mercados.esperados(mat[e])] for e in mercados.ESCOPOS}
    marc, reg_marc = None, None
    if jogadores and (jogadores.get("casa") or jogadores.get("fora")):
        from . import marcadores
        e1, e2 = mercados.esperados(mat["1p"]), mercados.esperados(mat["2p"])
        eqs = {lado: {"lam": [round(e1[i], 5), round(e2[i], 5)], "jogadores": jogadores[lado]}
               for i, lado in enumerate(("casa", "fora")) if jogadores.get(lado)}
        p00 = (float(mat["1p"][0, 0]), float(mat["2p"][0, 0]))
        og = marcadores.PARAMS["autogolos"]
        # a app usa as taxas das duas equipas para o primeiro marcador, mesmo sem jogadores de uma
        lam_tot = [round(e1[0] + e1[1], 5), round(e2[0] + e2[1], 5)]
        calc = marcadores.calcular({**{l: {"lam": [e1[i], e2[i]], "jogadores": []} for i, l in enumerate(("casa", "fora"))},
                                    **eqs}, p00, og)
        reg_marc = {}
        for lado, e in eqs.items():
            for j, c in zip(e["jogadores"], calc[lado]):
                j["p"] = {k: round(c[k], 5) for k in ("jogo", "se_jogar", "p1", "p2", "mais2", "primeiro")}
            # [id, λ 1.ª parte, λ 2.ª parte, presença] (avaliação contínua: marcar e "se jogar")
            reg_marc[lado] = [[j["id"], round(c["l1"], 5), round(c["l2"], 5), j.get("pres")]
                              for j, c in zip(e["jogadores"], calc[lado]) if c["jogo"] >= 0.02]
        marc = {"equipas": eqs, "lam_total": lam_tot, "p00": [round(x, 6) for x in p00], "autogolos": og,
                "ajuste_equipa": aus_info,
                "primeiro_outros": {k: round(v, 5) for k, v in calc["primeiro_outros"].items()},
                "ausencias": jogadores.get("ausencias") or [], "notas": jogadores.get("notas") or [],
                "fonte_ausencias": jogadores.get("fonte_ausencias")}
    lista = mercados.todos(mat, casa, fora)
    esp_cantos, info_cantos, reg_cantos = None, None, None
    if cantos_mod is not None and not (cantos_mod.poucos_dados(casa) or cantos_mod.poucos_dados(fora)):
        from . import cantos
        mc = cantos.matrizes(cantos_mod, casa, fora, neutro)
        esp_cantos = cantos.esperados(mc)
        lista += cantos.mercados(mc, casa, fora)
        info_cantos = {"forma_k": round(cantos_mod.k, 2), "jogos_treino": cantos_mod.n_jogos,
                       "jogos_com_partes": cantos_mod.n_jogos_partes, "partes_proprias": getattr(cantos_mod, "partes_proprias", False),
                       "fracao_1p": [round(x, 4) for x in cantos_mod.fracao_1p] if cantos_mod.fracao_1p else None}
        reg_cantos = {"medias": [round(x, 4) for x in cantos_mod.medias(casa, fora, neutro)], "k": round(cantos_mod.k, 4),
                      "fracao_1p": info_cantos["fracao_1p"]}
    elif cantos_mod is not None:   # a competição tem cantos, mas uma equipa tem poucos jogos com cantos
        info_cantos = {"sem_dados": [e for e in (casa, fora) if cantos_mod.poucos_dados(e)]}
    esp_estat, reg_estat = {}, {}
    for stat, m in (estat_mods or {}).items():
        if m is None or m.poucos_dados(casa) or m.poucos_dados(fora):
            continue
        from . import estatisticas
        M = estatisticas.matriz(m, casa, fora, stat, neutro)
        esp_estat[stat] = estatisticas.esperados(M)
        lista += estatisticas.mercados(M, casa, fora, stat)
        reg_estat[stat] = {"medias": [round(x, 4) for x in m.medias(casa, fora, neutro)], "k": round(m.k, 4)}
    from . import odds_api as oapi
    reg_mercado = oapi.aplicar(lista, odds_api)
    avisos = list(avisos or [])
    for eq in (casa, fora):
        if eq not in modelo.equipas:
            avisos.append(f"{eq}: sem jogos nas últimas épocas; usada a força típica de uma "
                          f"equipa promovida (estimativa).")
        elif modelo.poucos_dados(eq):
            avisos.append(f"{eq}: poucos jogos recentes; previsão menos fiável.")
    if neutro:
        avisos.append("Campo neutro: sem vantagem de jogar em casa.")
    jid = id_jogo(liga, data, casa, fora)
    p1x2 = {e: [o[1] for o in next(m for m in lista if m["id"] == "1x2" and m["escopo"] == e)["opcoes"]]
            for e in mercados.ESCOPOS}
    o25 = next(m for m in lista if m["id"] == "ou2.5" and m["escopo"] == "jogo")["opcoes"][0][1]
    btts = next(m for m in lista if m["id"] == "btts" and m["escopo"] == "jogo")["opcoes"][0][1]
    base = {
        "id": jid, "liga": liga, "liga_nome": config.TODAS[liga]["nome"],
        "data": data.isoformat(), "casa": casa, "fora": fora,
    }
    resumo = {**base, "esperados": esp["jogo"], "p1x2": p1x2["jogo"], "over25": o25, "btts": btts,
              "avisos": len(avisos)}
    detalhe = {
        **base,
        "esperados": esp,
        "cantos": esp_cantos,
        "cantos_info": info_cantos,
        "estatisticas": esp_estat or None,
        "contexto": ctx_out,
        "marcadores": marc,
        "mercados": lista,
        "exato": {e: mercados.resultado_exato(mat[e]) for e in mercados.ESCOPOS},
        "avisos": avisos,
        "odds_ref": odds_ref,
        "odds_api": ({"fonte": "API-Football", "atualizado": odds_api.get("atualizado"), "casas": odds_api.get("casas"),
                      "destaque": oapi.DESTAQUE} if reg_mercado else None),
        "modelo": {"versao": config.VERSAO_MODELO, "treinado_ate": modelo.data_treino,
                   "jogos_treino": modelo.n_jogos, "taxas": {k: round(v, 5) for k, v in t.items()}},
        **(extra or {}),
    }
    registo = {
        **base, "versao": config.VERSAO_MODELO, "treinado_ate": modelo.data_treino,
        "taxas": {k: round(v, 6) for k, v in t.items()},
        "esperados": esp,
        "p1x2": p1x2, "over25": o25, "btts": btts,
    }
    if reg_cantos:
        registo["cantos"] = reg_cantos
    if reg_marc:
        registo["marcadores"] = reg_marc
    if reg_estat:
        registo["estatisticas"] = reg_estat
    if reg_mercado:   # última leitura das odds antes do jogo (sem margem, média das casas)
        registo["mercado"] = reg_mercado
    if reg_ctx:
        registo["contexto"] = reg_ctx
    if aus_info:
        registo["ausencias"] = {lado: [v["fracao"], v["ajuste"]] for lado, v in aus_info.items()}
    return resumo, detalhe, registo
