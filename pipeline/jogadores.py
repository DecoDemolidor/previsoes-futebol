"""Jogadores (fase 7): estatísticas da época, planteis atuais, lesões e castigos (API-Football).

Recolha gradual e frugal (a quota diária da API é partilhada por todas as atualizações):
- só se gasta quota "de acumulação" quando sobram mais de RESERVA pedidos hoje (o pedido
  /status, que diz quantos restam, não conta) e nunca mais de MAX_POR_CORRIDA por atualização;
- primeiro o que falta, depois o que está mais desatualizado; sem orçamento usa-se a cópia
  guardada (de qualquer idade) e, sem cópia, os marcadores ficam "indisponíveis".

Lesões e castigos:
- competições com cobertura de lesões na API (Premier League, La Liga, Serie A, Bundesliga,
  Ligue 1, Eredivisie, Süper Lig, Liga dos Campeões, Liga Europa): lista oficial da API por jogo
  ("Missing Fixture" = fora; "Questionable" = dúvida);
- sem cobertura (Liga Portugal, Liga Conferência, Liga Saudita): castigos CALCULADOS a partir dos
  cartões de cada jogo, com as regras em REGRAS_CASTIGO; lesões indisponíveis (marcação manual).
"""
from __future__ import annotations

import html
import json

import pandas as pd

from . import config
from .cache import Cache
from .fontes import apifootball as af

JOGADORES = af.API + "/players?league={liga}&season={ano}&page={pagina}"
PLANTEL = af.API + "/players/squads?team={equipa}"
COBERTURA = af.API + "/leagues?season={ano}"
IDADE_JOGADORES = 3 * 86400
IDADE_PLANTEL = 7 * 86400
IDADE_COBERTURA = 7 * 86400
RESERVA = 1500          # nunca baixar a quota do dia abaixo disto em recolhas graduais
MAX_POR_CORRIDA = 600   # pedidos de acumulação por atualização (~4 min; 150 até haver 32 ligas nacionais a mais)

# Ligas cujas estatísticas de jogadores se recolhem (os clubes das europeias usam as da sua liga).
LIGAS_JOGADORES = {**af.IDS, "SAU": 307}
MIN_JOGADORES_EQUIPA = 14   # campeonatos acrescentados (adicionar_ligas): jogadores com minutos por equipa

# Castigos calculados a partir dos cartões (só competições sem lista oficial na API).
# amarelos: totais de amarelos na competição que dão 1 jogo de castigo; expulsão: ≥ 1 jogo.
REGRAS_CASTIGO = {
    "P1": {"amarelos": [5], "texto": "Liga Portugal: 5.º cartão amarelo → 1 jogo; expulsão → pelo menos "
                                     "1 jogo (as acumulações seguintes ao 5.º amarelo não são calculadas)."},
    "ECL": {"amarelos": [3, 5, 7, 9, 11], "texto": "UEFA: 3.º cartão amarelo e depois cada 2 amarelos → 1 jogo; "
                                                   "expulsão → pelo menos 1 jogo."},
    "SAU": {"amarelos": [], "texto": "Liga Saudita: só as expulsões (pelo menos 1 jogo); as regras de "
                                     "acumulação de amarelos não estão confirmadas."},
}


def nome_limpo(nome: str | None) -> str | None:
    """A API devolve alguns nomes com entidades HTML ("O&apos;Riley"); a app escapa o texto ela própria."""
    return html.unescape(nome).strip() if nome else nome


class Orcamento:
    """Número de pedidos de acumulação que esta atualização ainda pode fazer."""

    def __init__(self, n: int):
        self.n = max(0, int(n))
        self.gastos = 0

    def gastar(self) -> bool:
        if self.n <= 0:
            return False
        self.n -= 1
        self.gastos += 1
        return True


def orcamento(cache: Cache) -> Orcamento:
    if config.POUPAR or not af.chave():
        return Orcamento(0)
    r = af.restantes(cache)
    return Orcamento(0 if r is None else min(MAX_POR_CORRIDA, r - RESERVA))


def _json_guardado(cache: Cache, url: str) -> dict | None:
    b = cache.ler(url)
    if b is None or af._erros(b):
        return None
    return json.loads(b)


def obter(cache: Cache, url: str, idade: float, orc: Orcamento) -> dict | None:
    """Cópia recente; senão pede (se houver orçamento); senão a cópia antiga; senão None."""
    if cache.tem(url, idade):
        d = _json_guardado(cache, url)
        if d is not None:
            return d
    if orc.gastar():
        try:
            return af.pedir(cache, url, idade)[0]
        except af.ErroAPI:
            pass
    return _json_guardado(cache, url)


# ---------------------------------------------------------------- estatísticas por liga

def _linhas(dados: dict, cod: str, id_liga: int) -> list[dict]:
    out = []
    for p in dados.get("response", []):
        pl = p.get("player") or {}
        for s in p.get("statistics") or []:
            if (s.get("league") or {}).get("id") != id_liga:
                continue
            g = s.get("games") or {}
            minutos = g.get("minutes") or 0
            if not minutos:
                continue
            out.append({
                "liga": cod, "jogador_id": int(pl["id"]), "nome": nome_limpo(pl.get("name")) or "?",
                "equipa_id": int(s["team"]["id"]), "equipa": s["team"].get("name"),
                "posicao": g.get("position"), "jogos": g.get("appearences") or 0,
                "titular": g.get("lineups") or 0, "minutos": int(minutos),
                "golos": (s.get("goals") or {}).get("total") or 0,
                "penaltis": (s.get("penalty") or {}).get("scored") or 0,
                "remates_baliza": (s.get("shots") or {}).get("on") or 0,
            })
    return out


def recolher_ligas(cache: Cache, ano: int, orc: Orcamento, ligas: dict | None = None) -> tuple[pd.DataFrame, dict]:
    """Estatísticas da época de todos os jogadores das ligas (20 por página, ~28 páginas por liga).
    Devolve (tabela, info por liga). Uma liga só conta como completa com todas as páginas."""
    ligas = ligas or LIGAS_JOGADORES
    paginas: dict[str, int | None] = {}
    for cod, lid in ligas.items():   # página 1 de cada liga primeiro (diz quantas páginas há)
        d = obter(cache, JOGADORES.format(liga=lid, ano=ano, pagina=1), IDADE_JOGADORES, orc)
        paginas[cod] = None if d is None else int((d.get("paging") or {}).get("total") or 1)
    # o que falta (por liga) e depois o mais antigo
    falta, velhas = [], []
    for cod, total in paginas.items():
        for pg in range(2, (total or 1) + 1):
            url = JOGADORES.format(liga=ligas[cod], ano=ano, pagina=pg)
            idade = cache.idade(url)
            if idade is None:
                falta.append(url)
            elif idade >= IDADE_JOGADORES:
                velhas.append((-idade, url))
    guardar = int(orc.n * 0.4)   # o resto fica para planteis, lesões e cartões (pedidos mais urgentes)
    for url in falta + [u for _, u in sorted(velhas)]:
        if orc.n <= guardar:
            break
        obter(cache, url, IDADE_JOGADORES, orc)
    linhas, info = [], {}
    for cod, total in paginas.items():
        if total is None:
            info[cod] = {"paginas": 0, "total": None, "completa": False}
            continue
        ok = 0
        for pg in range(1, total + 1):
            d = _json_guardado(cache, JOGADORES.format(liga=ligas[cod], ano=ano, pagina=pg))
            if d is not None:
                ok += 1
                linhas += _linhas(d, cod, ligas[cod])
        info[cod] = {"paginas": ok, "total": total, "completa": ok == total}
    df = pd.DataFrame(linhas)
    if not df.empty:
        df = df.drop_duplicates(subset=["jogador_id", "equipa_id"], keep="last").reset_index(drop=True)
    return df, info


def plantel(cache: Cache, equipa_id: int, orc: Orcamento) -> set[int] | None:
    """Jogadores do plantel atual (exclui quem saiu do clube a meio da época)."""
    d = obter(cache, PLANTEL.format(equipa=int(equipa_id)), IDADE_PLANTEL, orc)
    if not d or not d.get("response"):
        return None
    return {int(p["id"]) for x in d["response"] for p in x.get("players") or []}


def _cobertura(cache: Cache, ano: int, campo: str) -> set[int]:
    """Competições (id da API) com `campo` (ex.: injuries, players) na cobertura desta época."""
    try:
        d, _ = af.pedir(cache, COBERTURA.format(ano=ano), IDADE_COBERTURA)
    except af.ErroAPI:
        d = _json_guardado(cache, COBERTURA.format(ano=ano)) or {}
    out = set()
    for x in d.get("response", []):
        for s in x.get("seasons") or []:
            if s.get("year") == ano and (s.get("coverage") or {}).get(campo):
                out.add(int(x["league"]["id"]))
    return out


def cobertura_lesoes(cache: Cache, ano: int) -> set[int]:
    """Competições (id da API) com lista de lesões e castigos nesta época."""
    return _cobertura(cache, ano, "injuries")


def cobertura_jogadores(cache: Cache, ano: int) -> set[int]:
    """Competições (id da API) com estatísticas de jogadores nesta época."""
    return _cobertura(cache, ano, "players")


# ---------------------------------------------------------------- eventos e castigos

def recolher_eventos(cache: Cache, ids, orc: Orcamento) -> dict[int, dict]:
    """Golos, cartões e minutos de jogos terminados (20 por pedido; guardados para sempre)."""
    ids = sorted({int(i) for i in ids})
    tem = cache.eventos_obter(ids)
    falta = [i for i in ids if i not in tem]
    for k in range(0, len(falta), 20):
        if not orc.gastar():
            break
        lote = falta[k:k + 20]
        try:
            det = af.detalhes_lote(cache, lote)
        except af.ErroAPI:
            break
        novos = {i: d for i, d in det.items() if d is not None and d["estado"] in af.TERMINADO}
        cache.eventos_guardar(novos)
        tem.update(novos)
    return tem


def castigos(epoca: pd.DataFrame, eventos: dict[int, dict], regras: dict) -> dict[int, dict[int, str]]:
    """Castigos calculados para o PRÓXIMO jogo de cada equipa na competição:
    {equipa_id: {jogador_id: motivo}}. Só se o último jogo da equipa tiver eventos."""
    fim = epoca[epoca["estado"] == "TERMINADO"].sort_values("data")
    amarelos: dict[int, int] = {}
    ultimo: dict[int, int] = {}          # equipa → id do último jogo terminado
    for _, r in fim.iterrows():
        i = int(r["id_ext"])
        ultimo[int(r["casa_id"])] = i
        ultimo[int(r["fora_id"])] = i
        ev = eventos.get(i)
        if not ev:
            continue
        expulsos_2a = {c[0] for c in ev["cartoes"] if c[2] == "YR"}
        for jog, _eq, tipo in ev["cartoes"]:
            if tipo == "Y" and jog is not None and jog not in expulsos_2a:
                amarelos[jog] = amarelos.get(jog, 0) + 1
    out: dict[int, dict[int, str]] = {}
    for eq, i in ultimo.items():
        ev = eventos.get(i)
        if not ev or not ev.get("tem_eventos"):
            continue
        cast = {}
        for jog, e, tipo in ev["cartoes"]:
            if e != eq or jog is None:
                continue
            if tipo in ("R", "YR"):
                cast[jog] = "castigo (expulsão no último jogo)"
            elif tipo == "Y" and amarelos.get(jog) in regras["amarelos"] and jog not in cast:
                cast[jog] = f"castigo ({amarelos[jog]}.º amarelo)"
        out[eq] = cast
    return out


class Contexto:
    """Tudo o que é preciso para os marcadores de cada jogo de uma atualização."""

    def __init__(self, cache: Cache, ano: int, orc: Orcamento, ligas: dict | None = None):
        from . import marcadores
        self.cache, self.ano, self.orc = cache, ano, orc
        self.df, self.info = recolher_ligas(cache, ano, orc, ligas)
        self.completas = {c for c, i in self.info.items() if i["completa"]}
        self.taxas, self.equipa_liga = {}, {}
        for cod in self.completas:
            d = self.df[self.df["liga"] == cod]
            self.taxas[cod] = marcadores.taxas_liga(d)
            for e in d["equipa_id"].unique():
                self.equipa_liga[int(e)] = cod
        self.cobertura = cobertura_lesoes(cache, ano) if af.chave() else set()
        self.nomes_ligas: dict[str, str] = {}
        self._lesoes: dict[int, dict | None] = {}
        self._castigos: dict[str, dict | None] = {}
        self._planteis: dict[int, set | None] = {}

    def adicionar_ligas(self, ligas: dict[str, dict]) -> list[str]:
        """Campeonatos nacionais dos clubes europeus fora das 9 ligas ({"L<id>": {"nome", "pais"}}),
        só os que têm estatísticas de jogadores na API. Recolha gradual como a das 9 ligas: uma liga
        só é usada com todas as páginas. Devolve as ligas completas acrescentadas."""
        from . import marcadores
        cob = cobertura_jogadores(self.cache, self.ano) if af.chave() else set()
        ja = set(LIGAS_JOGADORES.values())
        novas = {c: int(c[1:]) for c in ligas if c[1:].isdigit() and int(c[1:]) in cob and int(c[1:]) not in ja}
        if not novas:
            return []
        df, info = recolher_ligas(self.cache, self.ano, self.orc, novas)
        self.info.update(info)
        feitas = []
        for cod in sorted(c for c, i in info.items() if i["completa"]):
            d = df[df["liga"] == cod]
            if d.empty:
                continue
            self.df = pd.concat([self.df, d], ignore_index=True)
            self.taxas[cod] = marcadores.taxas_liga(d)
            self.completas.add(cod)
            self.nomes_ligas[cod] = f"{ligas[cod]['nome']} ({ligas[cod]['pais']})"
            n_eq = d.groupby("equipa_id").size()
            # cobertura parcial da API (poucos jogadores numa equipa) concentraria os golos em poucos
            # nomes: essas equipas ficam sem marcadores
            for e in n_eq[n_eq >= MIN_JOGADORES_EQUIPA].index:
                self.equipa_liga.setdefault(int(e), cod)   # as 9 ligas têm prioridade
            feitas.append(cod)
        return feitas

    def plantel(self, equipa_id: int) -> set | None:
        if equipa_id not in self._planteis:
            self._planteis[equipa_id] = plantel(self.cache, equipa_id, self.orc)
        return self._planteis[equipa_id]

    def lesoes(self, id_api: int) -> dict | None:
        if id_api not in self._lesoes:
            url = af.API + f"/injuries?league={id_api}&season={self.ano}"
            d = obter(self.cache, url, af.IDADE, self.orc)
            por_jogo: dict[int, list] = {}
            for x in (d or {}).get("response", []):
                p = x.get("player") or {}
                por_jogo.setdefault(int(x["fixture"]["id"]), []).append({
                    "id": p.get("id"), "nome": nome_limpo(p.get("name")), "equipa_id": (x.get("team") or {}).get("id"),
                    "tipo": p.get("type"), "motivo": p.get("reason")})
            self._lesoes[id_api] = por_jogo if d is not None else None
        return self._lesoes[id_api]

    def castigos(self, cod: str, epoca: pd.DataFrame | None) -> dict | None:
        if cod not in self._castigos:
            res = None
            if epoca is not None and not epoca.empty and "casa_id" in epoca:
                fim = epoca[epoca["estado"] == "TERMINADO"]
                ev = recolher_eventos(self.cache, fim["id_ext"], self.orc)
                if fim["id_ext"].astype(int).isin(list(ev)).all():   # só com todos os jogos (contagem de amarelos)
                    res = castigos(epoca, ev, REGRAS_CASTIGO[cod])
            self._castigos[cod] = res
        return self._castigos[cod]

    def para_jogo(self, cod: str, r, epoca: pd.DataFrame | None = None) -> dict | None:
        """Jogadores de cada equipa (com ausências) para prever(); None se não houver dados."""
        from . import marcadores
        try:
            jid, ids = int(r["id_ext"]), (int(r["casa_id"]), int(r["fora_id"]))
        except (KeyError, TypeError, ValueError):
            return None   # jogo que só veio do fixtures.csv (sem identificadores da API)
        id_api = af.IDS.get(cod) or config.TODAS[cod].get("api")
        aus_eq: dict[int, dict[int, tuple[str, str]]] = {ids[0]: {}, ids[1]: {}}
        lista_aus, notas = [], []
        fonte = None
        if id_api in self.cobertura:
            les = self.lesoes(id_api)
            if les is None:
                notas.append("Lesões e castigos: lista da API-Football ainda não recolhida.")
            else:
                fonte = "API-Football (lista de lesões e castigos)"
                for x in les.get(jid, []):
                    if x["id"] is None or x["equipa_id"] not in aus_eq:
                        continue
                    est, txt = motivo_pt(x["tipo"], x["motivo"])
                    aus_eq[x["equipa_id"]][int(x["id"])] = (est, txt)
                    lista_aus.append({"lado": "casa" if x["equipa_id"] == ids[0] else "fora", "id": int(x["id"]),
                                      "nome": x["nome"], "estado": est, "motivo": txt})
        elif cod in REGRAS_CASTIGO:
            notas.append("Lesões: a API-Football não tem a lista para esta competição — marque as ausências à mão.")
            cast = self.castigos(cod, epoca)
            if cast is None:
                notas.append("Castigos: cartões dos jogos anteriores ainda não recolhidos.")
            else:
                fonte = "castigos calculados a partir dos cartões (estimativa)"
                notas.append("Castigos calculados — " + REGRAS_CASTIGO[cod]["texto"])
                ag = epoca[epoca["estado"] == "AGENDADO"] if epoca is not None else pd.DataFrame()
                for lado, e in zip(("casa", "fora"), ids):
                    antes = ag[((ag["casa_id"] == e) | (ag["fora_id"] == e)) & (ag["data"] < r["data"])] if len(ag) else ag
                    if len(antes):
                        continue   # o castigo é cumprido num jogo anterior a este
                    for jog, mot in (cast.get(e) or {}).items():
                        aus_eq[e][int(jog)] = ("fora", mot)
                        lista_aus.append({"lado": lado, "id": int(jog), "nome": None, "estado": "fora", "motivo": mot})
        else:
            notas.append("Lesões e castigos indisponíveis para esta competição — marque as ausências à mão.")
        lados = {}
        for lado, e in zip(("casa", "fora"), ids):
            liga_j = self.equipa_liga.get(e)
            if liga_j is None:
                lados[lado] = None
                continue
            pes = marcadores.pesos_equipa(self.df[self.df["liga"] == liga_j], e, self.plantel(e),
                                          taxas=self.taxas[liga_j])
            lados[lado] = None if pes is None else marcadores.lista_equipa(pes, aus_eq[e])
            if lados[lado] and self._planteis.get(e) is None:
                notas.append(f"{lado.capitalize()}: plantel atual ainda não confirmado (pode incluir "
                             f"jogadores que já saíram do clube).")
            if liga_j != cod and lados[lado]:
                nome_l = config.TODAS[liga_j]["nome"] if liga_j in config.TODAS else self.nomes_ligas.get(liga_j, liga_j)
                notas.append(f"{lado.capitalize()}: quotas de golo do campeonato nacional ({nome_l}).")
        if not any(lados.values()):
            return None
        nomes = {j["id"]: j["nome"] for v in lados.values() if v for j in v}
        for a in lista_aus:
            a["nome"] = a["nome"] or nomes.get(a["id"], f"jogador {a['id']}")
        return {**lados, "ausencias": lista_aus, "notas": notas, "fonte_ausencias": fonte}


def motivo_pt(tipo: str | None, motivo: str | None) -> tuple[str, str]:
    """('fora' | 'duvida', texto em português) de uma entrada da lista de lesões da API."""
    m = motivo or ""
    ml = m.lower()
    if "card" in ml or "suspen" in ml:
        txt = "castigo"
    elif "illness" in ml or "virus" in ml:
        txt = "doença"
    elif any(x in ml for x in ("coach", "inactive", "national", "personal", "loan", "rest", "leave")):
        txt = "ausente"
    else:
        txt = "lesão"
    if m:
        txt += f" ({m})"
    return ("duvida" if (tipo or "").lower().startswith("question") else "fora"), txt
