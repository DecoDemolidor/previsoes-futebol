"""Configuração central: competições, épocas, caminhos e parâmetros."""
from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
PASTA_CACHE = Path(os.environ.get("PF_CACHE", RAIZ / "cache"))
PASTA_ESTADO = Path(os.environ.get("PF_ESTADO", RAIZ / "estado"))  # ramo "dados" no GitHub
PASTA_SITE = Path(os.environ.get("PF_SITE", RAIZ / "site"))
PASTA_WEB = RAIZ / "web"
PASTA_RELATORIOS = RAIZ / "reports"

FUSO = ZoneInfo("Europe/Lisbon")  # igual à hora do Reino Unido (football-data.co.uk)

# Previsões para hoje + N dias (inclusive).
DIAS_HORIZONTE = 7

# Ligas com dados completos no football-data.co.uk.
# fdorg = código no football-data.org (None se não estiver no plano gratuito)
LIGAS: dict[str, dict] = {
    "P1": {"nome": "Liga Portugal", "pais": "Portugal", "fdorg": "PPL", "ordem": 1},
    "E0": {"nome": "Premier League", "pais": "Inglaterra", "fdorg": "PL", "ordem": 2},
    "SP1": {"nome": "La Liga", "pais": "Espanha", "fdorg": "PD", "ordem": 3},
    "I1": {"nome": "Serie A", "pais": "Itália", "fdorg": "SA", "ordem": 4},
    "D1": {"nome": "Bundesliga", "pais": "Alemanha", "fdorg": "BL1", "ordem": 5},
    "F1": {"nome": "Ligue 1", "pais": "França", "fdorg": "FL1", "ordem": 6},
    "N1": {"nome": "Eredivisie", "pais": "Países Baixos", "fdorg": "DED", "ordem": 7},
    "T1": {"nome": "Süper Lig", "pais": "Turquia", "fdorg": None, "ordem": 8},
}

# Número de épocas (incluindo a atual) usadas no treino.
EPOCAS_TREINO = 5

# Parâmetros do modelo de golos (afinados no backtesting; ver CLAUDE.md).
MODELO = {
    "xi": 0.0019,          # decaimento temporal por dia (meia-vida ≈ 1 ano)
    "reg_forca": 6.0,      # penalização L2 das forças de ataque/defesa
    "esticar": 1.2,        # compensa o encolhimento das forças (calibração dos favoritos)
    "reg_parte": 15.0,     # penalização L2 dos desvios por parte (encolhe para a média da liga)
    "peso_remates": 0.3,   # peso do xG / remates à baliza no alvo do treino (0 = só golos)
    "prior_novo_ataque": -0.20,   # força inicial de equipas promovidas
    "prior_novo_defesa": -0.15,
    "max_golos_parte": 10,
}
VERSAO_MODELO = "dc-partes-1.0"


def agora() -> datetime:
    return datetime.now(FUSO)


def epoca_de(d: date) -> str:
    """Código de época do football-data.co.uk (ex.: 2026-12-06 -> '2627').

    A época muda a 1 de julho: é assim que a mudança de época é detetada automaticamente.
    """
    ano = d.year if d.month >= 7 else d.year - 1
    return f"{ano % 100:02d}{(ano + 1) % 100:02d}"


def epoca_anterior(codigo: str) -> str:
    a = int(codigo[:2]) - 1
    return f"{a % 100:02d}{(a + 1) % 100:02d}"


def epocas_ate(codigo: str, n: int) -> list[str]:
    """As n épocas que terminam em `codigo`, da mais antiga para a mais recente."""
    out = [codigo]
    while len(out) < n:
        out.append(epoca_anterior(out[-1]))
    return list(reversed(out))
