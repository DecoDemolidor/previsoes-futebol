"""Cache local (SQLite) de pedidos HTTP, com novas tentativas e limites de ritmo.

- Não repete pedidos enquanto a cópia guardada for recente (respeita os limites das fontes).
- Se a fonte falhar, devolve a última cópia guardada e assinala que pode estar desatualizada.
- Os cabeçalhos (onde vivem as chaves de API) nunca são guardados nem escritos em logs.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import requests

from . import config

AGENTE = "previsoes-futebol/0.1 (projeto pessoal, sem fins comerciais)"

# Intervalo mínimo entre pedidos ao mesmo servidor (segundos).
RITMO = {
    "api.football-data.org": 6.5,   # plano gratuito: 10 pedidos/minuto
    "v3.football.api-sports.io": 0.4,   # plano Pro: 300 pedidos/minuto
    "www.football-data.co.uk": 1.0,
}


class ErroFonte(Exception):
    """A fonte falhou e não há cópia em cache."""


@dataclass
class Resposta:
    corpo: bytes
    obtido_em: float
    da_cache: bool
    desatualizado: bool  # True se a fonte falhou e usámos uma cópia antiga


class Cache:
    def __init__(self, caminho: Path | None = None):
        caminho = caminho or (config.PASTA_CACHE / "http.sqlite")
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(caminho)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS http (url TEXT PRIMARY KEY, obtido_em REAL, corpo BLOB)"
        )
        # estatísticas já extraídas por jogo (ex.: cantos), para não guardar respostas enormes
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS estat (id INTEGER PRIMARY KEY, casa REAL, fora REAL, obtido_em REAL)"
        )
        # golos e cartões de cada jogo terminado (marcadores e castigos)
        self.db.execute("CREATE TABLE IF NOT EXISTS eventos (id INTEGER PRIMARY KEY, dados TEXT, obtido_em REAL)")
        # odds de cada jogo antes do início (resumo por mercado; a API apaga-as depois do jogo)
        self.db.execute("CREATE TABLE IF NOT EXISTS odds (id INTEGER PRIMARY KEY, dados TEXT, obtido_em REAL)")
        # remates, remates à baliza e cartões de cada jogo (API-Football; NULL = jogo sem estatísticas)
        self.db.execute("CREATE TABLE IF NOT EXISTS extra (id INTEGER PRIMARY KEY, dados TEXT, obtido_em REAL)")
        self.sessao = requests.Session()
        self.sessao.headers["User-Agent"] = AGENTE
        self._ultimo: dict[str, float] = {}

    def _guardado(self, url: str):
        return self.db.execute("SELECT obtido_em, corpo FROM http WHERE url=?", (url,)).fetchone()

    def _esperar(self, url: str) -> None:
        host = urlparse(url).netloc
        minimo = RITMO.get(host, 1.0)
        falta = self._ultimo.get(host, 0) + minimo - time.time()
        if falta > 0:
            time.sleep(falta)
        self._ultimo[host] = time.time()

    def obter(self, url: str, idade_max: float, cabecalhos: dict | None = None,
              tentativas: int = 3, aceitar_404: bool = False, guardar: bool = True,
              validar=None) -> Resposta | None:
        """Devolve o conteúdo de `url`, usando a cache se tiver menos de `idade_max` segundos.

        Com aceitar_404=True, um 404 devolve None (ex.: época que ainda não começou).
        Com guardar=False a resposta não fica na cache (respostas grandes de que só se extrai pouco).
        `validar(corpo) -> str | None` devolve uma mensagem de erro se a resposta (HTTP 200) não
        servir (ex.: "limite diário atingido"): não é guardada e usa-se a cópia antiga, se houver.
        """
        simular = os.environ.get("PF_SIMULAR_FALHA")
        if simular and simular in url:   # teste de alertas (fase 9): esta fonte "está em baixo" e sem cópia
            raise ErroFonte(f"{urlparse(url).netloc}: falha simulada (PF_SIMULAR_FALHA)")
        guardado = self._guardado(url)
        if guardado and time.time() - guardado[0] < idade_max:
            return Resposta(guardado[1], guardado[0], True, False)

        erro = ""
        for i in range(tentativas):
            self._esperar(url)
            try:
                r = self.sessao.get(url, headers=cabecalhos or {}, timeout=40)
                if r.status_code == 404 and aceitar_404:
                    return None
                if r.status_code == 429:  # limite de pedidos: esperar mais
                    erro = "limite de pedidos (429)"
                    time.sleep(30 * (i + 1))
                    continue
                r.raise_for_status()
                invalida = validar(r.content) if validar else None
                if invalida:  # ex.: limite diário da API; tentar de novo não adianta
                    erro = invalida
                    break
                agora = time.time()
                if guardar:
                    self.db.execute("INSERT OR REPLACE INTO http VALUES (?,?,?)", (url, agora, r.content))
                    self.db.commit()
                return Resposta(r.content, agora, False, False)
            except requests.RequestException as e:
                # Só o tipo de erro e o código: nunca os cabeçalhos do pedido.
                codigo = getattr(getattr(e, "response", None), "status_code", None)
                erro = f"{type(e).__name__}" + (f" (HTTP {codigo})" if codigo else "")
                time.sleep(3 * (i + 1))
        if guardado:
            return Resposta(guardado[1], guardado[0], True, True)
        raise ErroFonte(f"{urlparse(url).netloc}: {erro}")

    def tem(self, url: str, idade_max: float) -> bool:
        """Há uma cópia guardada com menos de `idade_max` segundos?"""
        g = self._guardado(url)
        return bool(g and time.time() - g[0] < idade_max)

    def estat_obter(self, ids) -> dict[int, tuple[float | None, float | None, float]]:
        """{id: (casa, fora, obtido_em)} das estatísticas já guardadas."""
        out = {}
        ids = [int(i) for i in ids]
        for k in range(0, len(ids), 500):
            parte = ids[k:k + 500]
            q = f"SELECT id, casa, fora, obtido_em FROM estat WHERE id IN ({','.join('?' * len(parte))})"
            for i, c, f, t in self.db.execute(q, parte):
                out[int(i)] = (c, f, t)
        return out

    def estat_guardar(self, linhas: list[tuple[int, float | None, float | None]]) -> None:
        agora = time.time()
        self.db.executemany("INSERT OR REPLACE INTO estat VALUES (?,?,?,?)", [(i, c, f, agora) for i, c, f in linhas])
        self.db.commit()

    def idade(self, url: str) -> float | None:
        """Idade (segundos) da cópia guardada, ou None se não houver."""
        g = self.db.execute("SELECT obtido_em FROM http WHERE url=?", (url,)).fetchone()
        return None if g is None else time.time() - g[0]

    def ler(self, url: str) -> bytes | None:
        """A cópia guardada, sem ir à rede (qualquer idade)."""
        g = self._guardado(url)
        return None if g is None else g[1]

    def eventos_obter(self, ids) -> dict[int, dict]:
        """{id: eventos extraídos} dos jogos já guardados (golos e cartões)."""
        out = {}
        ids = [int(i) for i in ids]
        for k in range(0, len(ids), 500):
            parte = ids[k:k + 500]
            q = f"SELECT id, dados FROM eventos WHERE id IN ({','.join('?' * len(parte))})"
            for i, d in self.db.execute(q, parte):
                out[int(i)] = json.loads(d)
        return out

    def eventos_guardar(self, linhas: dict[int, dict]) -> None:
        agora = time.time()
        self.db.executemany("INSERT OR REPLACE INTO eventos VALUES (?,?,?)",
                            [(int(i), json.dumps(d, separators=(",", ":")), agora) for i, d in linhas.items()])
        self.db.commit()

    def odds_obter(self, ids) -> dict[int, tuple[dict, float]]:
        """{id: (resumo das odds, obtido_em)} dos jogos já guardados."""
        out = {}
        ids = [int(i) for i in ids]
        for k in range(0, len(ids), 500):
            parte = ids[k:k + 500]
            q = f"SELECT id, dados, obtido_em FROM odds WHERE id IN ({','.join('?' * len(parte))})"
            for i, d, t in self.db.execute(q, parte):
                out[int(i)] = (json.loads(d), t)
        return out

    def odds_guardar(self, linhas: dict[int, dict]) -> None:
        agora = time.time()
        self.db.executemany("INSERT OR REPLACE INTO odds VALUES (?,?,?)",
                            [(int(i), json.dumps(d, separators=(",", ":")), agora) for i, d in linhas.items()])
        self.db.commit()

    def extra_obter(self, ids) -> dict[int, tuple[dict | None, float]]:
        """{id: ({estatística: [casa, fora]} ou None se o jogo não tem estatísticas, obtido_em)}."""
        out = {}
        ids = [int(i) for i in ids]
        for k in range(0, len(ids), 500):
            parte = ids[k:k + 500]
            q = f"SELECT id, dados, obtido_em FROM extra WHERE id IN ({','.join('?' * len(parte))})"
            for i, d, t in self.db.execute(q, parte):
                out[int(i)] = (json.loads(d) if d else None, t)
        return out

    def extra_guardar(self, linhas: dict[int, dict | None]) -> None:
        agora = time.time()
        self.db.executemany("INSERT OR REPLACE INTO extra VALUES (?,?,?)",
                            [(int(i), json.dumps(d, separators=(",", ":")) if d else None, agora)
                             for i, d in linhas.items()])
        self.db.commit()

    def esquecer(self, url: str) -> None:
        """Apaga a cópia guardada (ex.: a resposta era uma mensagem de erro)."""
        self.db.execute("DELETE FROM http WHERE url=?", (url,))
        self.db.commit()

    def fechar(self) -> None:
        self.db.close()
