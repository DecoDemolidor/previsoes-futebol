"""Competições só com dados da API-Football.

- Europeias (Liga dos Campeões, Liga Europa, Liga Conferência): um modelo comum treinado com os
  jogos europeus das últimas épocas e com os campeonatos nacionais de TODAS as equipas que jogam
  nas provas europeias desta época (descobertos automaticamente: cada equipa → a sua liga).
  Cada liga nacional tem uma força própria (ver modelo.ajustar com `grupos`); são os jogos
  europeus que permitem comparar ligas diferentes.
- Ligas isoladas (Liga Saudita): modelo próprio, como as ligas do football-data.co.uk.

Novas jornadas, sorteios e fases a eliminar aparecem sozinhos: cada atualização pede a época
inteira da competição e usa os jogos marcados que lá estiverem.
"""
from __future__ import annotations

from collections import Counter
from datetime import date

import pandas as pd

from . import config
from .fontes import apifootball as af

FASES = {
    "League Stage": "Fase de liga",
    "Round of 32": "Play-off dos oitavos",
    "Knockout Round Play-offs": "Play-off dos oitavos",
    "Round of 16": "Oitavos de final",
    "Quarter-finals": "Quartos de final",
    "Semi-finals": "Meias-finais",
    "Final": "Final",
    "Play-offs": "Play-off de acesso",
    "Playoff round": "Play-off de acesso",
    "1st Qualifying Round": "1.ª pré-eliminatória",
    "2nd Qualifying Round": "2.ª pré-eliminatória",
    "3rd Qualifying Round": "3.ª pré-eliminatória",
    "Preliminary Round": "Ronda preliminar",
}
COLUNAS = ["id_ext", "liga", "data", "estado", "jornada", "ronda", "casa_id", "fora_id",
           "golos_casa", "golos_fora", "int_casa", "int_fora"]


def fase(ronda: str) -> str | None:
    base = (ronda or "").rsplit(" - ", 1)[0]
    return FASES.get(base)


def neutro(ronda: str) -> bool:
    """Só as finais europeias são em campo neutro."""
    return (ronda or "").strip() == "Final"


def cod_epoca(ano: int) -> str:
    return f"{ano % 100:02d}{(ano + 1) % 100:02d}"


def _nomes(jogos: pd.DataFrame, pais_de: dict[int, str]) -> dict[int, str]:
    """id da equipa → nome único. Quando dois clubes têm o mesmo nome, o que joga nas provas
    europeias desta época (os de `pais_de`) fica com o nome simples e o outro leva o id."""
    nome = {}
    for col_id, col_n in (("casa_id", "casa_ext"), ("fora_id", "fora_ext")):
        for i, n in zip(jogos[col_id], jogos[col_n]):
            nome[int(i)] = n
    por_nome: dict[str, list[int]] = {}
    for i, n in nome.items():
        por_nome.setdefault(n, []).append(i)
    out = dict(nome)
    for n, ids in por_nome.items():
        if len(ids) < 2:
            continue
        europeus = [i for i in ids if i in pais_de]
        for i in ids:
            if len(europeus) == 1 and i == europeus[0]:
                continue
            out[i] = f"{n} ({pais_de[i]})" if i in pais_de else f"{n} (#{i})"
    return out


def dados_europa(cache, ano: int, hoje: date, epocas: int | None = None) -> dict:
    """Recolhe tudo o que o modelo europeu precisa para a época `ano` (ex.: 2026 = 2026/27).

    Devolve {"treino": jogos terminados (europeus + nacionais), "grupos": equipa → liga nacional,
    "europa": jogos europeus da época `ano` (com nomes), "ligas": nº de ligas nacionais,
    "erros": [...], "desatualizado": bool}."""
    epocas = epocas or config.EPOCAS_EUROPA
    erros, desat = [], False
    euro = []
    for cod, c in config.COMPETICOES_API.items():
        if c["tipo"] != "europa":
            continue
        for a in range(ano - epocas + 1, ano + 1):
            idade = af.IDADE if a == ano else af.IDADE_PASSADO
            try:
                df, d = af.epoca(cache, c["api"], a, idade)
            except Exception as e:  # noqa: BLE001
                erros.append(f"{cod} {a}: {e}")
                continue
            desat |= d
            if not df.empty:
                euro.append(df.assign(liga=cod, ano=a))
    if not euro:
        raise RuntimeError("sem dados das competições europeias: " + "; ".join(erros))
    euro = pd.concat(euro, ignore_index=True)

    # Descoberta automática: cada equipa europeia desta época → o seu campeonato nacional.
    atual = euro[euro["ano"] == ano]
    ids = sorted(set(atual["casa_id"]) | set(atual["fora_id"]))
    liga_de: dict[int, dict] = {}
    for i in ids:
        try:
            info = af.liga_da_equipa(cache, int(i), ano)
        except Exception as e:  # noqa: BLE001
            erros.append(f"liga da equipa {i}: {e}")
            continue
        if info:
            liga_de[int(i)] = info
    ligas_nac = {v["id"]: v for v in liga_de.values()}

    anos_nac = [ano - 1, ano] + ([ano + 1] if hoje.year > ano else [])  # ligas de ano civil (ex.: Noruega)
    nac = []
    for lid in sorted(ligas_nac):
        for a in anos_nac:
            idade = af.IDADE_EPOCA_ATUAL if a >= ano else af.IDADE_PASSADO
            try:
                df, d = af.epoca(cache, lid, a, idade)
            except Exception as e:  # noqa: BLE001
                erros.append(f"liga {lid} ({ligas_nac[lid]['nome']}) {a}: {e}")
                continue
            desat |= d
            if not df.empty:
                nac.append(df.assign(liga=f"L{lid}", ano=a))
    nac = pd.concat(nac, ignore_index=True) if nac else pd.DataFrame(columns=COLUNAS + ["casa_ext", "fora_ext"])

    # Grupo (liga nacional) de cada equipa: a descoberta acima; para as outras, a liga onde
    # jogou mais jogos nacionais; sem jogos nacionais → "outros".
    contagem: dict[int, Counter] = {}
    for _, r in nac[["casa_id", "fora_id", "liga"]].iterrows():
        for i in (r["casa_id"], r["fora_id"]):
            contagem.setdefault(int(i), Counter())[r["liga"]] += 1
    todos = pd.concat([euro, nac], ignore_index=True)
    pais_de = {i: v["pais"] for i, v in liga_de.items()}
    nomes = _nomes(todos, pais_de)
    grupos = {}
    for i, n in nomes.items():
        if i in liga_de:
            grupos[n] = f"L{liga_de[i]['id']}"
        elif i in contagem:
            grupos[n] = contagem[i].most_common(1)[0][0]
        else:
            grupos[n] = "outros"

    todos["casa"] = todos["casa_id"].astype(int).map(nomes)
    todos["fora"] = todos["fora_id"].astype(int).map(nomes)
    todos["neutro"] = todos["ronda"].map(neutro)
    treino = (todos[todos["estado"] == "TERMINADO"]
              .dropna(subset=["golos_casa", "golos_fora", "int_casa", "int_fora"])
              .drop_duplicates(subset=["id_ext"]).sort_values("data").reset_index(drop=True))
    europa = todos[todos["liga"].isin([k for k, c in config.COMPETICOES_API.items() if c["tipo"] == "europa"])
                   & (todos["ano"] == ano)].copy()
    europa["epoca"] = cod_epoca(ano)
    return {"treino": treino, "grupos": grupos, "europa": europa, "ligas": len(ligas_nac),
            "ligas_nomes": sorted(f"{v['nome']} ({v['pais']})" for v in ligas_nac.values()),
            "ligas_info": {f"L{v['id']}": {"nome": v["nome"], "pais": v["pais"]} for v in ligas_nac.values()},
            "erros": erros, "desatualizado": desat}


def dados_liga(cache, cod: str, ano: int, epocas: int | None = None) -> tuple[pd.DataFrame, list[str], bool]:
    """Liga isolada (ex.: Liga Saudita): as últimas épocas, com nomes e código de época."""
    epocas = epocas or config.EPOCAS_TREINO
    c = config.COMPETICOES_API[cod]
    partes, erros, desat = [], [], False
    for a in range(ano - epocas + 1, ano + 1):
        idade = af.IDADE if a == ano else af.IDADE_PASSADO
        try:
            df, d = af.epoca(cache, c["api"], a, idade)
        except Exception as e:  # noqa: BLE001
            erros.append(f"{cod} {a}: {e}")
            continue
        desat |= d
        if not df.empty:
            partes.append(df.assign(liga=cod, ano=a, epoca=cod_epoca(a)))
    if not partes:
        return pd.DataFrame(), erros, desat
    df = pd.concat(partes, ignore_index=True)
    df["casa"], df["fora"] = df["casa_ext"], df["fora_ext"]
    df["neutro"] = False
    return df.sort_values("data").reset_index(drop=True), erros, desat
