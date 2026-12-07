# Backtesting dos fatores de contexto

Gerado em 2026-12-07T14:04. 9075 jogos das 8 ligas, épocas 2324, 2425, 2526, 2627.

Método: as previsões de base são as do modelo de golos treinado só com jogos anteriores (semana a semana). O efeito de cada fator é estimado nas outras épocas e medido na época que ficou de fora (validação cruzada por época). Log loss: quanto mais baixo, melhor.

| Fator | Penalização | % de equipas-jogo | 1X2 base | 1X2 com fator | Mais/menos 2,5 base | com fator |
|---|---|---|---|---|---|---|
| Descanso curto (≤ 3 dias e meio desde o último jogo) | 20.0 | 10.2% | 0.97389 | 0.97412 | 0.67130 | 0.67135 |
| Descanso curto (≤ 3 dias e meio desde o último jogo) | 100.0 | 10.2% | 0.97389 | 0.97410 | 0.67130 | 0.67135 |
| Jogou na Europa nos 4 dias anteriores | 20.0 | 8.8% | 0.97389 | 0.97416 | 0.67130 | 0.67152 |
| Jogou na Europa nos 4 dias anteriores | 100.0 | 8.8% | 0.97389 | 0.97413 | 0.67130 | 0.67151 |
| Joga na Europa nos 4 dias seguintes (rotação) | 20.0 | 3.9% | 0.97389 | 0.97395 | 0.67130 | 0.67141 |
| Joga na Europa nos 4 dias seguintes (rotação) | 100.0 | 3.9% | 0.97389 | 0.97394 | 0.67130 | 0.67139 |
| Luta pela permanência (a ≤ 4 pontos da linha de descida, últimas 12 jornadas) | 20.0 | 5.5% | 0.97389 | 0.97370 | 0.67130 | 0.67136 |
| Luta pela permanência (a ≤ 4 pontos da linha de descida, últimas 12 jornadas) | 100.0 | 5.5% | 0.97389 | 0.97366 | 0.67130 | 0.67132 |
| Luta pelo título ou pela Europa (a ≤ 4 pontos, últimas 12 jornadas) | 20.0 | 6.4% | 0.97389 | 0.97397 | 0.67130 | 0.67118 |
| Luta pelo título ou pela Europa (a ≤ 4 pontos, últimas 12 jornadas) | 100.0 | 6.4% | 0.97389 | 0.97395 | 0.67130 | 0.67118 |
| Sem objetivos (salva e sem hipótese de subir, últimas 8 jornadas) | 20.0 | 6.8% | 0.97389 | 0.97325 | 0.67130 | 0.67107 |
| Sem objetivos (salva e sem hipótese de subir, últimas 8 jornadas) | 100.0 | 6.8% | 0.97389 | 0.97331 | 0.67130 | 0.67106 |
| Fator casa próprio da equipa | 20.0 |  | 0.97389 | 0.97908 | 0.67130 | 0.67196 |
| Fator casa próprio da equipa | 50.0 |  | 0.97389 | 0.97664 | 0.67130 | 0.67172 |
| Fator casa próprio da equipa | 200.0 |  | 0.97389 | 0.97441 | 0.67130 | 0.67144 |

## Escolha

Entram nas previsões: Luta pela permanência (a ≤ 4 pontos da linha de descida, últimas 12 jornadas), Sem objetivos (salva e sem hipótese de subir, últimas 8 jornadas) (penalização 20.0).

Validação cruzada: 1X2 0.97389 → 0.97322; mais/menos 2,5 0.67130 → 0.67091; 1X2 1.ª parte 1.03335 → 1.03243.

| Fator | Efeito nos golos marcados | Efeito nos golos sofridos |
|---|---|---|
| Luta pela permanência (a ≤ 4 pontos da linha de descida, últimas 12 jornadas) | +1.9% | -9.4% |
| Sem objetivos (salva e sem hipótese de subir, últimas 8 jornadas) | -2.7% | +11.5% |

O fator casa médio de cada liga já faz parte do modelo de golos (estimado por liga e por parte).
Limitações: o calendário inclui liga e competições europeias, mas não as taças nacionais (sem dados gratuitos completos); jogos de seleções não contam.
