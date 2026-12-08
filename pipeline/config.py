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

# PF_POUPAR=1 (corridas no PC): não faz pedidos "de acumulação" à API-Football (cantos por
# parte, jogadores), para não gastar a quota diária partilhada com as atualizações do GitHub.
POUPAR = os.environ.get("PF_POUPAR") == "1"

# Previsões para hoje + N dias (inclusive).
DIAS_HORIZONTE = 7

# Ligas com dados completos no football-data.co.uk.
# fdorg = código no football-data.org (None se não estiver no plano gratuito)
LIGAS: dict[str, dict] = {
    "P1": {"nome": "Liga Portugal", "pais": "Portugal", "fdorg": "PPL", "ordem": 1},
    "E0": {"nome": "Premier League", "pais": "Inglaterra", "fdorg": "PL", "ordem": 5},
    "SP1": {"nome": "La Liga", "pais": "Espanha", "fdorg": "PD", "ordem": 6},
    "I1": {"nome": "Serie A", "pais": "Itália", "fdorg": "SA", "ordem": 7},
    "D1": {"nome": "Bundesliga", "pais": "Alemanha", "fdorg": "BL1", "ordem": 8},
    "F1": {"nome": "Ligue 1", "pais": "França", "fdorg": "FL1", "ordem": 9},
    "N1": {"nome": "Eredivisie", "pais": "Países Baixos", "fdorg": "DED", "ordem": 10},
    "T1": {"nome": "Süper Lig", "pais": "Turquia", "fdorg": None, "ordem": 11},
}

# Competições só com dados da API-Football (precisam da chave).
# tipo "europa": modelo comum a todas as ligas nacionais das equipas participantes;
# tipo "liga": modelo próprio, como as ligas acima.
COMPETICOES_API: dict[str, dict] = {
    "CL": {"nome": "Liga dos Campeões", "pais": "Europa", "api": 2, "tipo": "europa", "ordem": 2},
    "EL": {"nome": "Liga Europa", "pais": "Europa", "api": 3, "tipo": "europa", "ordem": 3},
    "ECL": {"nome": "Liga Conferência", "pais": "Europa", "api": 848, "tipo": "europa", "ordem": 4},
    "SAU": {"nome": "Liga Saudita", "pais": "Arábia Saudita", "api": 307, "tipo": "liga", "ordem": 12},
}
TODAS = {**LIGAS, **COMPETICOES_API}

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
VERSAO_MODELO = "dc-partes-1.3"   # 1.2: fatores de contexto e historial europeu; 1.3: ausências

# Modelo comum das competições europeias (ver CLAUDE.md, decisão 14).
MODELO_EUROPA = {
    **MODELO,
    "peso_remates": 0.0,   # a API-Football não dá xG/remates por jogo no pedido de calendário
    "esticar": 1.0,        # backtesting 2025/26: 1.0 melhor do que 1.1, 1.2 e 1.3
    "reg_grupo": 0.5,      # penalização (fraca) da força de cada liga nacional
}
# Cantos nas competições europeias e na Liga Saudita (jogo completo da API-Football; as partes usam a
# divisão medida nas 8 ligas, como estimativa). Validados no backtesting (reports/backtest_cantos_api.md):
# melhores do que só a média nos 4 mercados testados, na Saudita (695 jogos) e nas europeias (1059).
CANTOS_API_ATIVO = True
# Remates, remates à baliza e cartões nas europeias ("europa") e na Liga Saudita, por estatística: só as
# validadas no backtesting (python -m pipeline.backtest_estatisticas_api: melhores do que só a média
# nos três mercados testados). As outras ficam "indisponíveis". 2026-12-07 (reports/backtest_estatisticas_api.md):
# as três validadas nas duas (Saudita 695 jogos, europeias ~1050); nos cartões o ganho é pequeno.
ESTAT_API: dict[str, list[str]] = {"SAU": ["remates", "remates_baliza", "cartoes"],
                                   "europa": ["remates", "remates_baliza", "cartoes"]}
EPOCAS_EUROPA = 5         # épocas de jogos europeus no treino (as ligas nacionais: 2); 5 > 3 no backtesting
                          # (como os coeficientes UEFA, que também usam 5 épocas)

# Fatores de contexto (descanso, jogos europeus, classificação) nas 8 ligas: só os que melhoraram a
# época de fora no backtesting (reports/backtest_fatores.md). Efeitos em log dos golos esperados:
# "ataque" = nos golos que a equipa marca, "defesa" = nos golos que sofre. Validação cruzada por
# época (9075 jogos, 2023/24–2026/27): log loss 1X2 0,97389 → 0,97322; mais/menos 2,5 0,67130 → 0,67091;
# melhora em todas as épocas completas. Descanso curto, jogo europeu antes/depois, luta pelo título/
# Europa e fator casa por equipa pioraram a época de fora: ficam só como informação na app.
FATORES: dict = {"nomes": ["luta_descida", "sem_objetivos"],
                 "ataque": {"luta_descida": 0.0188, "sem_objetivos": -0.0277},
                 "defesa": {"luta_descida": -0.0983, "sem_objetivos": 0.1092}, "reg": 20.0}

# Historial europeu de cada clube nas competições europeias (reports/backtest_historial.md):
# épocas na fase principal da Liga dos Campeões nas últimas 10, em 0–1. Validação cruzada
# 2025/26 + 2026/27 (1641 jogos): log loss 1X2 0,9468 → 0,9438; mais/menos 2,5 0,6790 → 0,6785.
# Ajuste à força da equipa pelos lesionados e castigados conhecidos (reports/backtest_marcadores.md):
# golos esperados × e^(β·x), x = parte do contributo de golo (Σ pesos dos marcadores) em falta, só
# com a lista oficial da API (castigos calculados na Liga Portugal). Validação cruzada por época,
# 8 ligas, 5571 jogos (2024/25–2026/27): log loss 1X2 0,98062 → 0,98000, mais/menos 2,5 igual;
# melhora as 3 épocas de fora. β estável (−0,16 a −0,21). Só nas 8 ligas.
AUSENCIAS: dict | None = {"beta": -0.188, "limite": 0.15}
HISTORIAL: dict = {"nomes": ["exp_cl"], "ataque": {"exp_cl": 0.1943}, "defesa": {"exp_cl": -0.0958}, "reg": 20.0}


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
