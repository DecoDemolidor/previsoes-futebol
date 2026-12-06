"""Registo imutável das previsões pré-jogo.

Cada jogo tem um ficheiro estado/registo/<época>/<liga>/<id>.json. Enquanto o jogo não
começa, o ficheiro é atualizado a cada execução (fica sempre a última previsão antes do
apito). Depois da hora de início, nunca mais é alterado. No GitHub, o ramo "dados" guarda o
histórico do Git, que permite verificar que nenhuma previsão foi mexida depois do jogo.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from . import config


def caminho(reg: dict, raiz: Path | None = None) -> Path:
    raiz = raiz or config.PASTA_ESTADO
    d = datetime.fromisoformat(reg["data"])
    ep = config.epoca_de(d.date())
    return raiz / "registo" / ep / reg["liga"] / f"{reg['id']}.json"


def guardar(reg: dict, agora: datetime, raiz: Path | None = None) -> str:
    """Grava o registo se o jogo ainda não começou. Devolve 'novo', 'atualizado' ou 'congelado'."""
    p = caminho(reg, raiz)
    inicio = datetime.fromisoformat(reg["data"])
    if agora >= inicio:
        return "congelado"
    estado = "atualizado" if p.exists() else "novo"
    p.parent.mkdir(parents=True, exist_ok=True)
    reg = {**reg, "registado_em": agora.isoformat(timespec="seconds")}
    p.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
    return estado
