"""Fatores de contexto de cada jogo, para além das forças das equipas (pedido de 2026-12-07).

- Fator casa: já está no modelo de golos (estimado por liga e por parte; finais em campo neutro).
  O backtesting testa também um fator casa próprio de cada equipa (estádio, adeptos).
- Cansaço e rotação: dias desde o último jogo (liga + competições europeias) e jogo europeu nos
  4 dias seguintes (os treinadores poupam jogadores).
- Motivação pela classificação (só nas últimas 12 jornadas): luta pela permanência, luta pelo
  título/Europa, ou equipa sem objetivos (já salva e sem hipótese de subir).

Cada fator só altera as previsões se melhorar o backtesting (reports/backtest_fatores.md); os
efeitos estimados estão em config.FATORES. O ajuste total a uma equipa é limitado a ±MAX_AJUSTE
(em log, ≈ ±16% dos golos esperados): os fatores afinam, não substituem as forças das equipas.
Limitação: as taças nacionais e os jogos das seleções não entram no calendário (sem dados gratuitos
completos), por isso o descanso pode estar sobrestimado em semanas de taça.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import config, equipas
from .cache import Cache
from .fontes import apifootball as af

MAX_AJUSTE = 0.15
NOMES = ["descanso_curto", "europa_antes", "europa_depois", "luta_descida", "luta_cima", "sem_objetivos"]
DESCRICAO = {
    "descanso_curto": "Descanso curto (≤ 3 dias e meio desde o último jogo)",
    "europa_antes": "Jogou na Europa nos 4 dias anteriores",
    "europa_depois": "Joga na Europa nos 4 dias seguintes (rotação)",
    "luta_descida": "Luta pela permanência (a ≤ 4 pontos da linha de descida, últimas 12 jornadas)",
    "luta_cima": "Luta pelo título ou pela Europa (a ≤ 4 pontos, últimas 12 jornadas)",
    "sem_objetivos": "Sem objetivos (salva e sem hipótese de subir, últimas 8 jornadas)",
    "casa_equipa": "Fator casa próprio da equipa",
}
# (posição da última vaga europeia, nº de lugares de descida incluindo o play-off) — aproximado:
# as vagas mudam de época para época (taças, coeficientes UEFA).
CLASSIFICACAO = {"P1": (5, 3), "E0": (7, 3), "SP1": (7, 3), "I1": (7, 3), "D1": (7, 3), "F1": (6, 3),
                 "N1": (5, 3), "T1": (5, 4), "SAU": (4, 3)}
JANELA_FIM = 12
PERTO = 4
EUROPA_IDS = (2, 3, 848)


# ---------------------------------------------------------------- calendário de cada equipa

def _epoca_guardada(cache: Cache, id_liga: int, ano: int) -> pd.DataFrame:
    """Época da API-Football SÓ se já estiver na cache (nunca gasta quota)."""
    b = cache.ler(af.EPOCA.format(liga=id_liga, ano=ano))
    if b is None or af._erros(b):
        return pd.DataFrame()
    return af.tabela(json.loads(b))


class Agenda:
    """Datas dos jogos (liga e europeus) de cada equipa, com a chave (liga, nome do football-data.co.uk)."""

    def __init__(self, cache: Cache, hist: dict[str, pd.DataFrame], anos: list[int]):
        self.datas: dict[tuple, list] = {}
        self.por_id: dict[int, tuple] = {}
        # jogos agendados na API-Football: (equipa, adversário) → data. A API dá datas provisórias
        # (ex.: domingo 16:00) a jogos sem hora marcada; o calendário dos próximos dias corrige-as.
        self.agendados: dict[tuple, pd.Timestamp] = {}
        for liga, h in hist.items():
            if h is None or h.empty or liga not in config.LIGAS:
                continue
            for c, f, d in zip(h["casa"], h["fora"], h["data"]):
                self._add((liga, c), d, "liga")
                self._add((liga, f), d, "liga")
            for ano in anos:
                api = _epoca_guardada(cache, af.IDS[liga], ano)
                if api.empty:
                    continue
                mapa = {**equipas.carregar_manual().get(liga, {}), **equipas.aprender(api, h)}
                for _, r in api.iterrows():
                    nomes = {lado: mapa.get(r[f"{lado}_ext"]) for lado in ("casa", "fora")}
                    for lado, outro in (("casa", "fora"), ("fora", "casa")):
                        fd = nomes[lado]
                        if fd:
                            self.por_id[int(r[f"{lado}_id"])] = (liga, fd)
                            if r["estado"] != "TERMINADO":   # jogos agendados (os terminados já vêm do histórico)
                                self._add((liga, fd), r["data"], "liga")
                                if nomes[outro]:
                                    self.agendados[((liga, fd), nomes[outro], lado)] = pd.Timestamp(r["data"])
        for comp in EUROPA_IDS:
            for ano in [min(anos) - 1, *anos]:
                eu = _epoca_guardada(cache, comp, ano)
                for _, r in eu.iterrows():
                    for lado in ("casa", "fora"):
                        k = self.por_id.get(int(r[f"{lado}_id"]))
                        if k:
                            self._add(k, r["data"], "europa")
        for k in self.datas:
            self.datas[k] = sorted(set(self.datas[k]))

    def _add(self, k, data, tipo):
        self.datas.setdefault(k, []).append((pd.Timestamp(data), tipo))
        self.__dict__.get("_ord", {}).pop(k, None)   # a série ordenada desta equipa tem de ser refeita

    def confirmar(self, liga: str, casa: str, fora: str, data) -> None:
        """Jogo do calendário dos próximos dias (data certa): substitui a data provisória que a
        API-Football tenha para o mesmo jogo (mesmas equipas e mesmo campo, até 10 dias de diferença)."""
        data = pd.Timestamp(data)
        for k, adv, lado in (((liga, casa), fora, "casa"), ((liga, fora), casa, "fora")):
            prov = self.agendados.get((k, adv, lado))
            if prov is not None and prov != data and abs(prov - data) < pd.Timedelta(days=10):
                lst = self.datas.get(k, [])
                if (prov, "liga") in lst:
                    lst.remove((prov, "liga"))
            self._add(k, data, "liga")

    def _serie(self, k):
        """(instantes em ns, tipos) ordenados de uma equipa, guardados para pesquisa binária."""
        lst = self.datas.get(k)
        if not lst:
            return None
        memo = self.__dict__.setdefault("_ord", {})
        s = memo.get(k)
        if s is None:
            orden = sorted(set(lst))
            s = (np.array([x[0].value for x in orden], dtype=np.int64), [x[1] for x in orden])
            memo[k] = s
        return s

    def fatores(self, k, data) -> dict:
        """Fatores de calendário de uma equipa num jogo (0/1; 0 também quando não se sabe)."""
        out = {"descanso_curto": 0, "europa_antes": 0, "europa_depois": 0, "dias_descanso": None,
               "europa_em_dias": None, "ultimo_jogo": None, "proximo_europa": None}
        s = self._serie(k)
        if s is None:
            return out
        t, tipos = s
        v = pd.Timestamp(data).value
        h12, dia = 12 * 3600 * 10 ** 9, 86400 * 10 ** 9
        i = int(np.searchsorted(t, v - h12, side="left"))    # jogos anteriores: t[:i]
        j = int(np.searchsorted(t, v + h12, side="right"))   # jogos seguintes: t[j:]
        if i > 0:
            d = (v - t[i - 1]) / dia
            if d < 30:
                out["dias_descanso"] = round(float(d), 1)
                out["ultimo_jogo"] = tipos[i - 1]
                out["descanso_curto"] = int(d <= 3.5)
                out["europa_antes"] = int(tipos[i - 1] == "europa" and d <= 4.0)
        if j < len(t) and tipos[j] == "europa":
            d = (t[j] - v) / dia
            out["proximo_europa"] = round(float(d), 1)
            if d <= 4.0:
                out["europa_depois"] = 1
                out["europa_em_dias"] = round(float(d), 1)
        return out


# ---------------------------------------------------------------- classificação

def _somar(acum: dict, casa, fora, gc: int, gf: int) -> None:
    pc, pf = (3, 0) if gc > gf else ((1, 1) if gc == gf else (0, 3))
    for eq, p, m, s in ((casa, pc, gc, gf), (fora, pf, gf, gc)):
        v = acum.setdefault(eq, [0, 0, 0, 0])
        v[0] += p
        v[1] += 1
        v[2] += m - s
        v[3] += m


def _ordenar(acum: dict, equipas_epoca) -> pd.DataFrame:
    linhas = {e: acum.get(e, [0, 0, 0, 0]) for e in sorted(equipas_epoca)}
    t = pd.DataFrame.from_dict(linhas, orient="index", columns=["pts", "j", "dg", "gm"])
    return t.sort_values(["pts", "dg", "gm"], ascending=False, kind="stable")


def _tabela(jogos: pd.DataFrame, equipas_epoca) -> pd.DataFrame:
    """Classificação (pontos, jogos, diferença de golos, golos marcados) com os jogos terminados."""
    acum: dict = {}
    for c, f, gc, gf in zip(jogos["casa"], jogos["fora"], jogos["golos_casa"], jogos["golos_fora"]):
        _somar(acum, c, f, int(gc), int(gf))
    return _ordenar(acum, equipas_epoca)


def motivacao(t: pd.DataFrame, equipa: str, liga: str) -> dict:
    """Situação de uma equipa numa classificação (antes do jogo)."""
    out = {"luta_descida": 0, "luta_cima": 0, "sem_objetivos": 0, "posicao": None, "jornadas_restantes": None,
           "pontos": None, "equipas": None}
    if equipa not in t.index or liga not in CLASSIFICACAO:
        return out
    n = len(t)
    pos_eur, ndesc = CLASSIFICACAO[liga]
    P = t["pts"].to_numpy()
    i = list(t.index).index(equipa)
    p = P[i]
    R = 2 * (n - 1) - int(t.loc[equipa, "j"])
    out.update(posicao=i + 1, jornadas_restantes=R, pontos=int(p), equipas=n)
    if R > JANELA_FIM or n < 2 * ndesc + 2:
        return out
    d_tit = p - P[1] if i == 0 else p - P[0]
    d_eur = p - P[pos_eur] if i < pos_eur else p - P[pos_eur - 1]
    d_desc = p - P[n - ndesc] if i < n - ndesc else p - P[n - ndesc - 1]
    out["luta_descida"] = int(abs(d_desc) <= PERTO)
    out["luta_cima"] = int(not out["luta_descida"] and (abs(d_tit) <= PERTO or abs(d_eur) <= PERTO))
    folga = 1.5 * R + 2
    out["sem_objetivos"] = int(R <= 8 and all(abs(d) > folga for d in (d_tit, d_eur, d_desc)))
    return out


def motivacao_epoca(h: pd.DataFrame, liga: str) -> dict[int, tuple[dict, dict]]:
    """{índice da linha: (situação da casa, situação de fora)} para todos os jogos de uma época,
    com a classificação antes de cada dia de jogos."""
    h = h.sort_values("data")
    eqs = set(h["casa"]) | set(h["fora"])
    out = {}
    acum: dict = {}
    for _, bloco in h.groupby(h["data"].dt.date, sort=True):
        t = _ordenar(acum, eqs)
        for idx, c, f in zip(bloco.index, bloco["casa"], bloco["fora"]):
            out[idx] = (motivacao(t, c, liga), motivacao(t, f, liga))
        for c, f, gc, gf in zip(bloco["casa"], bloco["fora"], bloco["golos_casa"], bloco["golos_fora"]):
            if pd.notna(gc) and pd.notna(gf):
                _somar(acum, c, f, int(gc), int(gf))
    return out


# ---------------------------------------------------------------- backtesting e previsão

def juntar_fatores(cache: Cache, bases: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta as colunas <fator>_casa e <fator>_fora às previsões de base do backtesting."""
    from .fontes import fdcouk
    partes = []
    anos = [2000 + int(e[:2]) for e in sorted(bases["epoca"].unique())]
    for liga, b in bases.groupby("liga"):
        epocas = sorted(b["epoca"].unique())
        hist, _ = fdcouk.historico(cache, liga, epocas, "----")
        hist = hist.dropna(subset=["golos_casa", "golos_fora"]).reset_index(drop=True)
        ag = Agenda(cache, {liga: hist}, anos)
        mot = {}
        for ep in epocas:
            he = hist[hist["epoca"] == ep]
            m = motivacao_epoca(he, liga)
            chaves = dict(zip(he.index, zip(he["data"], he["casa"], he["fora"])))
            for idx, v in m.items():
                mot[chaves[idx]] = v
        b = b.copy()
        linhas = list(zip(b["data"], b["casa"], b["fora"]))
        for i, lado in enumerate(("casa", "fora")):
            cal = [ag.fatores((liga, x[1 + i]), x[0]) for x in linhas]
            mv = [mot.get(x, ({}, {}))[i] for x in linhas]
            for n in NOMES:
                src = cal if n in ("descanso_curto", "europa_antes", "europa_depois") else mv
                b[f"{n}_{lado}"] = [x.get(n, 0) or 0 for x in src]
        partes.append(b)
        print(f"  fatores {liga}: {len(b)} jogos", flush=True)
    return pd.concat(partes, ignore_index=True)


def texto(n: str) -> str:
    from .historial import DESCRICAO as DH
    return DESCRICAO.get(n) or DH.get(n, n)


def ajustar_taxas(t: dict, fc: dict, ff: dict, ef: dict | None = None,
                  chave_casa: str | None = None) -> tuple[dict, dict]:
    """Taxas do modelo ajustadas pelos fatores escolhidos (config.FATORES ou config.HISTORIAL) e a
    explicação. "marca"/"sofre": efeito (proporção) de cada fator presente, já multiplicado pelo
    seu valor; "golos_casa"/"golos_fora": efeito total nos golos esperados, depois do limite.
    `chave_casa` ("liga|equipa", None em campo neutro): fator casa próprio da equipa, se escolhido."""
    ef = config.FATORES if ef is None else ef
    sc = sf = 0.0
    efeitos = []
    for n in ef.get("nomes", []):
        a, d = ef["ataque"][n], ef["defesa"][n]
        xc, xf = float(fc.get(n, 0) or 0), float(ff.get(n, 0) or 0)
        sc += a * xc + d * xf
        sf += a * xf + d * xc
        for lado, x in (("casa", xc), ("fora", xf)):
            if x:
                efeitos.append({"lado": lado, "fator": n, "texto": texto(n), "valor": round(x, 3),
                                "marca": round(float(np.expm1(a * x)), 4), "sofre": round(float(np.expm1(d * x)), 4)})
    u = float(ef.get("casa_equipa", {}).get(chave_casa, 0.0)) if chave_casa else 0.0
    if u:
        sc, sf = sc + u, sf - u
        efeitos.append({"lado": "casa", "fator": "casa_equipa", "texto": texto("casa_equipa"), "valor": 1,
                        "marca": round(float(np.expm1(u)), 4), "sofre": round(float(np.expm1(-u)), 4)})
    sc, sf = float(np.clip(sc, -MAX_AJUSTE, MAX_AJUSTE)), float(np.clip(sf, -MAX_AJUSTE, MAX_AJUSTE))
    out = dict(t)
    for k in ("l1", "l2"):
        out[k] = t[k] * np.exp(sc)
    for k in ("m1", "m2"):
        out[k] = t[k] * np.exp(sf)
    return out, {"efeitos": efeitos, "golos_casa": round(float(np.expm1(sc)), 4), "golos_fora": round(float(np.expm1(sf)), 4)}


# ---------------------------------------------------------------- previsões (atualizar.py)

NOTA_CALENDARIO = ("Calendário com liga e provas europeias: as taças nacionais e os jogos das seleções não "
                   "entram (sem dados gratuitos completos).")
_SEM_CAL = {"descanso_curto": 0, "europa_antes": 0, "europa_depois": 0, "dias_descanso": None,
            "europa_em_dias": None, "ultimo_jogo": None, "proximo_europa": None}


class Contexto:
    """Fatores de contexto dos jogos a prever: calendário e classificação (8 ligas) e, nos jogos
    europeus, a força da liga nacional e o historial europeu de cada clube."""

    def __init__(self, cache: Cache, hist: dict[str, pd.DataFrame], cal: pd.DataFrame, ep: str, ano: int):
        ligas = {l: h for l, h in hist.items() if l in config.LIGAS and h is not None and not h.empty}
        self.agenda = Agenda(cache, ligas, [ano])
        for liga, c, f, d in zip(cal["liga"], cal["casa"], cal["fora"], cal["data"]):
            if liga in config.LIGAS:   # jogos dos próximos dias (ainda sem resultado)
                self.agenda.confirmar(liga, c, f, d)
        self.tabelas = {}
        for liga, h in ligas.items():
            he = h[h["epoca"] == ep].dropna(subset=["golos_casa", "golos_fora"])
            cl = cal[cal["liga"] == liga]
            eqs = set(he["casa"]) | set(he["fora"]) | set(cl["casa"]) | set(cl["fora"])
            if len(eqs) >= 2:
                self.tabelas[liga] = _tabela(he, eqs)
        self.ano = ano
        self.eu: dict | None = None

    def liga(self, liga: str, casa: str, fora: str, data, mod, neutro: bool = False) -> dict:
        t = self.tabelas.get(liga)
        lados = {}
        for lado, eq in (("casa", casa), ("fora", fora)):
            mot = motivacao(t, eq, liga) if t is not None else {}
            lados[lado] = {**self.agenda.fatores((liga, eq), data), **mot}
        return {"tipo": "liga", "fc": lados["casa"], "ff": lados["fora"], "ef": config.FATORES,
                "chave_casa": None if neutro else f"{liga}|{casa}", "casa": lados["casa"], "fora": lados["fora"],
                "fator_casa_liga": None if neutro else [round(float(np.expm1(g)), 4) for g in mod.gama],
                "notas": [NOTA_CALENDARIO]}

    def preparar_europa(self, cache: Cache, de: dict, mod, ano: int) -> None:
        """Historial europeu (10 épocas; as passadas ficam guardadas) e ranking das ligas nacionais."""
        from . import historial
        h = historial.Historial(historial.jogos_europeus(cache, ano, pedir=True))
        fg = mod.forca_grupo
        ranking = sorted((g for g in fg if g.startswith("L")), key=lambda g: -fg[g])
        self.eu = {"hist": h, "completo": h.completo(ano), "grupos": de["grupos"], "forca": fg,
                   "pos": {g: i + 1 for i, g in enumerate(ranking)}, "n_ligas": len(ranking),
                   "ligas": de.get("ligas_info", {}), "ano": ano,
                   "fator_casa": [round(float(np.expm1(g)), 4) for g in mod.gama]}

    def europa(self, r, neutro: bool = False) -> dict | None:
        if not self.eu:
            return None
        from . import historial
        e = self.eu
        lados, fx = {}, {}
        for lado in ("casa", "fora"):
            i = int(r[f"{lado}_id"])
            hs = e["hist"].de(i, e["ano"])
            g = e["grupos"].get(r[lado])
            li = e["ligas"].get(g, {})
            k = self.agenda.por_id.get(i)
            cal = self.agenda.fatores(k, r["data"]) if k else dict(_SEM_CAL)
            lados[lado] = {"liga_nacional": li.get("nome"), "pais": li.get("pais"),
                           "forca_liga": round(float(e["forca"][g]), 3) if g in e["forca"] else None,
                           "posicao_liga": e["pos"].get(g), "n_ligas": e["n_ligas"],
                           "epocas_cl": hs["epocas_cl"], "epocas_cl_elim": hs["epocas_cl_elim"],
                           "epocas_europa": hs["epocas_europa"],
                           "dias_descanso": cal["dias_descanso"], "ultimo_jogo": cal["ultimo_jogo"]}
            fx[lado] = {n: hs[n] for n in historial.NOMES}
        notas = ["A força de cada liga nacional é estimada pelo modelo com os jogos europeus das últimas "
                 f"{config.EPOCAS_EUROPA} épocas (como o ranking UEFA) e já está nas probabilidades."]
        if not e["completo"]:
            notas.append("Historial europeu incompleto (faltam épocas na fonte): só informação, não altera as previsões.")
        return {"tipo": "europa", "fc": fx["casa"], "ff": fx["fora"],
                "ef": config.HISTORIAL if e["completo"] else {"nomes": []}, "chave_casa": None,
                "casa": lados["casa"], "fora": lados["fora"], "fator_casa_liga": None if neutro else e["fator_casa"],
                "notas": notas + [NOTA_CALENDARIO]}
