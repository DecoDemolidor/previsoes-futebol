"""Historial europeu de cada clube (pedido de 2026-12-07: "a história de cada clube na competição
também pode pesar em certos confrontos").

Para cada clube e época, conta nas 10 épocas anteriores (dados da API-Football desde 2015):
- cl: épocas na fase principal da Liga dos Campeões (fase de grupos/liga ou eliminatórias);
- cl_elim: épocas em que chegou às eliminatórias da Liga dos Campeões (oitavos ou mais);
- europa: épocas na fase principal de qualquer prova europeia.
O backtesting (`python -m pipeline.backtest_europa --historial`) mede se estes números ajudam a
prever os jogos europeus para além da força atual das equipas (que já usa 3 épocas de jogos
europeus e a força de cada liga nacional). Só entram nas previsões se melhorarem a época de fora.
"""
from __future__ import annotations

import pandas as pd

from .cache import Cache
from .fontes import apifootball as af

COMPETICOES = {"CL": 2, "EL": 3, "ECL": 848}
PRIMEIRO_ANO = 2015
JANELA = 10
QUALIFICACAO = {"1st Qualifying Round", "2nd Qualifying Round", "3rd Qualifying Round", "Play-offs",
                "Preliminary Round", "Playoff round", "Qualifying Round"}
ELIMINATORIAS_CL = {"8th Finals", "Round of 16", "Quarter-finals", "Semi-finals", "Final"}
NOMES = ["exp_cl", "exp_cl_elim", "exp_europa"]
DESCRICAO = {"exp_cl": "Épocas na Liga dos Campeões (últimas 10)",
             "exp_cl_elim": "Épocas nos oitavos ou mais da Liga dos Campeões (últimas 10)",
             "exp_europa": "Épocas na fase principal de uma prova europeia (últimas 10)"}


def _ronda_base(r: str) -> str:
    return (r or "").rsplit(" - ", 1)[0].strip()


def jogos_europeus(cache: Cache, ate_ano: int, pedir: bool = True) -> pd.DataFrame:
    """Todos os jogos europeus de PRIMEIRO_ANO até ate_ano (épocas passadas: 1 pedido cada, guardado
    30 dias). Com pedir=False só usa o que estiver na cache."""
    partes = []
    for cod, cid in COMPETICOES.items():
        for ano in range(PRIMEIRO_ANO, ate_ano + 1):
            if cod == "ECL" and ano < 2021:
                continue
            url = af.EPOCA.format(liga=cid, ano=ano)
            try:
                if pedir:
                    df, _ = af.epoca(cache, cid, ano, af.IDADE_PASSADO if ano < ate_ano else af.IDADE)
                else:
                    import json
                    b = cache.ler(url)
                    if b is None or af._erros(b):
                        continue
                    df = af.tabela(json.loads(b))
            except af.ErroAPI:
                continue
            if not df.empty:
                partes.append(df.assign(comp=cod, ano=ano))
    if not partes:
        return pd.DataFrame()
    return pd.concat(partes, ignore_index=True)


class Historial:
    def __init__(self, jogos: pd.DataFrame):
        self.part: dict[tuple[int, int], set] = {}   # (equipa, ano) → {"cl", "cl_elim", "europa"}
        self.anos = set()
        if jogos.empty:
            return
        for r in jogos.itertuples():
            base = _ronda_base(r.ronda)
            if base in QUALIFICACAO:
                continue
            self.anos.add(int(r.ano))
            for e in (r.casa_id, r.fora_id):
                s = self.part.setdefault((int(e), int(r.ano)), set())
                s.add("europa")
                if r.comp == "CL":
                    s.add("cl")
                    if base in ELIMINATORIAS_CL:
                        s.add("cl_elim")

    def completo(self, ano: int) -> bool:
        """Há dados das 10 épocas anteriores a `ano`?"""
        return all(a in self.anos for a in range(ano - JANELA, ano))

    def de(self, equipa_id: int, ano: int) -> dict:
        """Contagens nas 10 épocas anteriores a `ano` (escala 0–1 para o modelo; contagem para mostrar)."""
        c = {"cl": 0, "cl_elim": 0, "europa": 0}
        for a in range(ano - JANELA, ano):
            for k in self.part.get((int(equipa_id), a), ()):
                c[k] += 1
        return {"exp_cl": c["cl"] / JANELA, "exp_cl_elim": c["cl_elim"] / JANELA, "exp_europa": c["europa"] / JANELA,
                "epocas_cl": c["cl"], "epocas_cl_elim": c["cl_elim"], "epocas_europa": c["europa"]}
