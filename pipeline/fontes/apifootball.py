"""API-Football (v3): calendários, resultados com intervalo e ligas de cada equipa.

A chave vem da variável de ambiente API_FOOTBALL_KEY (ficheiro .env local ou secret do GitHub)
e nunca é escrita em logs nem em ficheiros. As respostas ficam na cache SQLite; as respostas
com erro (limite diário, chave inválida) nunca ficam guardadas.
"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta

import pandas as pd

from .. import config
from ..cache import Cache, ErroFonte

API = "https://v3.football.api-sports.io"
BASE = (API + "/fixtures?league={liga}&season={ano}&from={de}&to={ate}&timezone=Europe/Lisbon")
EPOCA = API + "/fixtures?league={liga}&season={ano}&timezone=Europe/Lisbon"
LIGAS_EQUIPA = API + "/leagues?team={equipa}&season={ano}&type=league"
IDADE = 3 * 3600 - 600          # dados que mudam (jogos desta semana)
IDADE_EPOCA_ATUAL = 24 * 3600   # épocas em curso das ligas nacionais (só para treino)
IDADE_PASSADO = 30 * 86400      # épocas terminadas

# Identificadores das ligas do football-data.co.uk na API-Football.
IDS = {"P1": 94, "E0": 39, "SP1": 140, "I1": 135, "D1": 78, "F1": 61, "N1": 88, "T1": 203}

AGENDADO = {"NS", "TBD"}
TERMINADO = {"FT", "AET", "PEN"}


def chave() -> str | None:
    return os.environ.get("API_FOOTBALL_KEY") or None


class ErroAPI(Exception):
    pass


def ano_api(cod_epoca: str) -> int:
    """'2627' → 2026 (a API-Football identifica a época pelo ano em que começa)."""
    return 2000 + int(cod_epoca[:2])


def _erros(corpo: bytes) -> str | None:
    """A API devolve HTTP 200 com uma lista de erros (ex.: limite diário, chave inválida)."""
    try:
        erros = json.loads(corpo).get("errors")
    except (ValueError, AttributeError):
        return "resposta inválida"
    if erros:
        return f"API-Football: {list(erros.values()) if isinstance(erros, dict) else erros}"
    return None


def pedir(cache: Cache, url: str, idade: float, guardar: bool = True) -> tuple[dict, bool]:
    """Pedido à API com cache. Se a API falhar (ex.: limite diário), usa a última cópia guardada
    e assinala-a como desatualizada; sem cópia, levanta ErroAPI."""
    k = chave()
    if not k:
        raise RuntimeError("sem chave da API-Football")
    try:
        r = cache.obter(url, idade, cabecalhos={"x-apisports-key": k}, guardar=guardar, validar=_erros)
    except ErroFonte as e:
        raise ErroAPI(str(e)) from e
    dados = json.loads(r.corpo)
    msg = _erros(r.corpo)
    if msg:  # cópia antiga com erro (versões anteriores guardavam-nas)
        cache.esquecer(url)
        raise ErroAPI(msg)
    return dados, r.desatualizado


def _jornada(ronda: str):
    fim = ronda.split(" - ")[-1]
    return int(fim) if fim.isdigit() else None


def tabela(dados: dict) -> pd.DataFrame:
    """Converte a resposta de /fixtures numa tabela (golos aos 90 minutos e ao intervalo)."""
    linhas = []
    for f in dados.get("response", []):
        est = f["fixture"]["status"]["short"]
        ht = f["score"].get("halftime") or {}
        ft = f["score"].get("fulltime") or {}   # aos 90 minutos (sem prolongamento)
        ronda = (f.get("league") or {}).get("round") or ""
        linhas.append({
            "id_ext": f["fixture"]["id"],
            "data": pd.Timestamp(f["fixture"]["date"]).tz_convert(config.FUSO),
            "estado": "AGENDADO" if est in AGENDADO else ("TERMINADO" if est in TERMINADO else est),
            "jornada": _jornada(ronda),
            "ronda": ronda,
            "casa_ext": f["teams"]["home"]["name"], "fora_ext": f["teams"]["away"]["name"],
            "casa_id": f["teams"]["home"]["id"], "fora_id": f["teams"]["away"]["id"],
            "golos_casa": ft.get("home"), "golos_fora": ft.get("away"),
            "int_casa": ht.get("home"), "int_fora": ht.get("away"),
        })
    df = pd.DataFrame(linhas)
    if not df.empty:
        for c in ("golos_casa", "golos_fora", "int_casa", "int_fora"):
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def jogos(cache: Cache, liga: str, cod_epoca: str, hoje: date) -> tuple[pd.DataFrame, bool]:
    """Jogos de uma liga do football-data.co.uk entre há 21 dias e o fim do horizonte."""
    url = BASE.format(liga=IDS[liga], ano=ano_api(cod_epoca), de=hoje - timedelta(days=21),
                      ate=hoje + timedelta(days=config.DIAS_HORIZONTE + 1))
    dados, desat = pedir(cache, url, IDADE)
    return tabela(dados), desat


def epoca(cache: Cache, id_liga: int, ano: int, idade: float) -> tuple[pd.DataFrame, bool]:
    """Todos os jogos de uma competição numa época (um pedido)."""
    dados, desat = pedir(cache, EPOCA.format(liga=id_liga, ano=ano), idade)
    return tabela(dados), desat


def cantos_estat(lista) -> float | None:
    """Cantos de UMA equipa (regra conservadora, sem ver a outra equipa): null só conta como 0 se
    houver posse ou remates. Para um jogo, usar estat_jogo (que também olha para a outra equipa)."""
    st = {s.get("type"): s.get("value") for s in lista or []}
    if "Corner Kicks" not in st or (st.get("Ball Possession") is None and st.get("Total Shots") is None):
        return None
    return float(st["Corner Kicks"] or 0)


EXTRA = {"remates": ("Total Shots",), "remates_baliza": ("Shots on Goal",), "cartoes": ("Yellow Cards", "Red Cards")}
ESTAT_JOGO = {"cantos": ("Corner Kicks",), **EXTRA}


def estat_jogo(casa, fora) -> dict[str, tuple[float, float] | None]:
    """Estatísticas (casa, fora) de um jogo, a partir das listas de cada equipa da API.

    A API usa null tanto para 0 como para "sem dados". Decide-se ao nível do jogo, para cada
    estatística: null conta como 0 se o jogo tiver essa estatística (a outra equipa tem valor) ou
    outras estatísticas (posse ou remates de alguma equipa); senão fica None (sem cobertura, ex.:
    pré-eliminatórias). Assim um jogo com cantos 1 e 7 mas sem posse nem remates conta."""
    sts = [{s.get("type"): s.get("value") for s in lista or []} for lista in (casa, fora)]
    if not all(sts):
        return {k: None for k in ESTAT_JOGO}
    geral = any(s.get("Ball Possession") is not None or s.get("Total Shots") is not None for s in sts)
    out = {}
    for k, tipos in ESTAT_JOGO.items():
        if not all(t in s for s in sts for t in tipos):
            out[k] = None
            continue
        vals = [[s[t] for t in tipos] for s in sts]
        tem = geral or any(v is not None for vv in vals for v in vv)
        out[k] = tuple(float(sum(int(v or 0) for v in vv)) for vv in vals) if tem else None
    return out


def _eventos(f: dict) -> dict:
    """Golos, cartões e minutos jogados de um jogo (resposta de /fixtures?ids=), em forma compacta.
    golos: [jogador, equipa, minuto, tipo] com tipo N (normal), P (penálti) ou A (autogolo, atribuído
    à equipa que beneficia); cartoes: [jogador, equipa, tipo] com tipo Y (amarelo), R (vermelho
    direto) ou YR (segundo amarelo)."""
    casa_id, fora_id = f["teams"]["home"]["id"], f["teams"]["away"]["id"]
    golos, cartoes = [], []
    for e in f.get("events") or []:
        tipo, det = (e.get("type") or ""), (e.get("detail") or "")
        jog = (e.get("player") or {}).get("id")
        eq = (e.get("team") or {}).get("id")
        t = e.get("time") or {}
        minuto = (t.get("elapsed") or 0) + (t.get("extra") or 0) / 100   # 45+2 → 45.02 (ainda 1.ª parte)
        if tipo == "Goal" and det != "Missed Penalty":
            golos.append([jog, eq, round(minuto, 2), "A" if det == "Own Goal" else ("P" if det == "Penalty" else "N")])
        elif tipo == "Card":
            cartoes.append([jog, eq, "YR" if "Second" in det else ("R" if "Red" in det else "Y")])
    minutos, jogadores = {}, {}
    for t in f.get("players") or []:
        for p in t.get("players") or []:
            s = (p.get("statistics") or [{}])[0]
            m = (s.get("games") or {}).get("minutes")
            if m:
                minutos[str(p["player"]["id"])] = int(m)
                # [equipa, minutos, remates à baliza, posição G/D/M/F] (backtesting dos marcadores)
                jogadores[str(p["player"]["id"])] = [(t.get("team") or {}).get("id"), int(m),
                                                     int((s.get("shots") or {}).get("on") or 0),
                                                     (s.get("games") or {}).get("position")]
    listas = {}
    for t in f.get("statistics") or []:
        listas["casa" if t["team"]["id"] == casa_id else "fora"] = t.get("statistics")
    est = estat_jogo(listas.get("casa"), listas.get("fora"))
    extra = {k: list(est[k]) for k in EXTRA if est[k] is not None}
    return {"casa_id": casa_id, "fora_id": fora_id, "data": f["fixture"]["date"],
            "estado": f["fixture"]["status"]["short"], "golos": golos, "cartoes": cartoes, "minutos": minutos,
            "jogadores": jogadores,
            "cantos": list(est["cantos"]) if est["cantos"] else None,
            "extra": extra or None,
            "tem_eventos": bool(f.get("events"))}


def detalhes_lote(cache: Cache, ids: list[int]) -> dict[int, dict | None]:
    """Detalhes (eventos, minutos, cantos) de até 20 jogos num só pedido (/fixtures?ids=).
    A resposta (grande) não fica guardada; só o que se extrai dela."""
    if not ids or len(ids) > 20:
        raise ValueError("entre 1 e 20 jogos por pedido")
    dados, _ = pedir(cache, API + "/fixtures?ids=" + "-".join(str(int(i)) for i in ids), 0, guardar=False)
    out: dict[int, dict | None] = {int(i): None for i in ids}
    for f in dados.get("response", []):
        out[int(f["fixture"]["id"])] = _eventos(f)
    return out


def estat_lote(cache: Cache, ids: list[int]) -> dict[int, dict]:
    """Estatísticas do jogo completo de até 20 jogos num só pedido (/fixtures?ids=):
    {id: {"cantos": (casa, fora) ou (None, None), "extra": {remates/remates_baliza/cartoes: [casa, fora]} ou None}}."""
    out = {}
    for i, d in detalhes_lote(cache, ids).items():
        out[i] = {"cantos": tuple(d["cantos"]) if d and d["cantos"] else (None, None),
                  "extra": d.get("extra") if d else None}
    return out


def restantes(cache: Cache) -> int | None:
    """Pedidos que ainda restam hoje (o pedido /status não conta para a quota)."""
    try:
        dados, _ = pedir(cache, API + "/status", 0, guardar=False)
        r = dados["response"]["requests"]
        return int(r["limit_day"]) - int(r["current"])
    except Exception:  # noqa: BLE001
        return None


def liga_da_equipa(cache: Cache, id_equipa: int, ano: int) -> dict | None:
    """Liga nacional (campeonato) em que a equipa joga nessa época: {id, nome, pais}."""
    dados, _ = pedir(cache, LIGAS_EQUIPA.format(equipa=id_equipa, ano=ano), 60 * 86400)
    for x in dados.get("response", []):
        if (x.get("league") or {}).get("type") == "League":
            return {"id": x["league"]["id"], "nome": x["league"]["name"], "pais": (x.get("country") or {}).get("name")}
    return None
