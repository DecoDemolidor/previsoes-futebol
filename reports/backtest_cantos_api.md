# Backtesting — cantos na Liga Saudita e nas europeias

Gerado em 2026-12-07T19:14. Em cada semana o modelo é treinado só com jogos anteriores com cantos (API-Football, jogo completo). Sem odds de cantos gratuitas: a referência é só a média de cantos. Só entram os jogos que todas as variantes conseguem prever (equipas com pelo menos 5 jogos recentes com cantos).

## Liga Saudita (695 jogos, épocas 2024/25, 2025/26, 2026/27)

| Mercado | Log loss modelo | Log loss só média | Erro calib. (modelo) |
|---|---|---|---|
| Total de cantos 9,5 | 0.6865 | 0.6947 | 0.0167 |
| Total de cantos 10,5 | 0.6672 | 0.6736 | 0.0207 |
| Equipa com mais cantos | 0.8399 | 0.9210 | 0.0153 |
| Cantos da casa 4,5 | 0.6416 | 0.6923 | 0.0214 |
| Cantos por jogo (esperado / real) | 9.676 / 9.922 | | |

Por época (log loss total de cantos 9,5, modelo / só média): 2024: 0.6909 / 0.6942 (289 jogos); 2025: 0.6830 / 0.6954 (293 jogos); 2026: 0.6840 / 0.6945 (113 jogos)

## Europeias — Liga dos Campeões, Liga Europa, Conferência (1059 jogos, épocas 2025/26, 2026/27)

Treino com os jogos europeus e os campeonatos nacionais das equipas; "modelo" tem força de cantos própria para cada liga nacional, "sem ligas" põe todas as ligas ao mesmo nível.

| Mercado | Log loss modelo | Log loss sem ligas | Log loss só média | Erro calib. (modelo) |
|---|---|---|---|---|
| Total de cantos 9,5 | 0.6856 | 0.6850 | 0.6908 | 0.0467 |
| Total de cantos 10,5 | 0.6425 | 0.6428 | 0.6510 | 0.0406 |
| Equipa com mais cantos | 0.8076 | 0.8518 | 0.8846 | 0.0201 |
| Cantos da casa 4,5 | 0.6464 | 0.6712 | 0.6889 | 0.0345 |
| Cantos por jogo (esperado / real) | 9.617 / 9.392 | | | |

Fase principal (fase de liga e eliminatórias, 767 jogos):

| Mercado | Log loss modelo | Log loss sem ligas | Log loss só média | Erro calib. (modelo) |
|---|---|---|---|---|
| Total de cantos 9,5 | 0.6791 | 0.6796 | 0.6898 | 0.0466 |
| Total de cantos 10,5 | 0.6241 | 0.6273 | 0.6413 | 0.0465 |
| Equipa com mais cantos | 0.7975 | 0.8548 | 0.8982 | 0.0215 |
| Cantos da casa 4,5 | 0.6332 | 0.6701 | 0.6919 | 0.0277 |
| Cantos por jogo (esperado / real) | 9.626 / 9.291 | | | |

Por época (log loss total de cantos 9,5, modelo / sem ligas / só média): 2025: 0.6846 / 0.6870 / 0.6910 (617 jogos); 2026: 0.6870 / 0.6822 / 0.6905 (442 jogos)

## Calibração — total de cantos 9,5

| Competição | Intervalo | Nº | Previsto | Observado |
|---|---|---|---|---|
| Saudita | 20-30% | 6 | 0.266 | 0.667 |
| Saudita | 30-40% | 138 | 0.368 | 0.399 |
| Saudita | 40-50% | 551 | 0.459 | 0.450 |
| Saudita | 50-60% | 551 | 0.541 | 0.550 |
| Saudita | 60-70% | 138 | 0.632 | 0.601 |
| Saudita | 70-80% | 6 | 0.734 | 0.333 |
| Europeias | 20-30% | 45 | 0.275 | 0.533 |
| Europeias | 30-40% | 309 | 0.362 | 0.411 |
| Europeias | 40-50% | 705 | 0.454 | 0.421 |
| Europeias | 50-60% | 705 | 0.546 | 0.579 |
| Europeias | 60-70% | 309 | 0.638 | 0.589 |
| Europeias | 70-80% | 45 | 0.725 | 0.467 |
