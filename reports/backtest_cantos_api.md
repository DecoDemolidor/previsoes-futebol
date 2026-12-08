# Backtesting — cantos na Liga Saudita e nas europeias

Gerado em 2026-12-07T20:47. Em cada semana o modelo é treinado só com jogos anteriores com cantos (API-Football, jogo completo). Sem odds de cantos gratuitas: a referência é só a média de cantos. Só entram os jogos que todas as variantes conseguem prever (equipas com pelo menos 5 jogos recentes com cantos).

## Liga Saudita (695 jogos, épocas 2024/25, 2025/26, 2026/27)

| Mercado | Log loss modelo | Log loss só média | Erro calib. (modelo) |
|---|---|---|---|
| Total de cantos 9,5 | 0.6865 | 0.6947 | 0.0167 |
| Total de cantos 10,5 | 0.6672 | 0.6736 | 0.0207 |
| Equipa com mais cantos | 0.8399 | 0.9210 | 0.0153 |
| Cantos da casa 4,5 | 0.6416 | 0.6923 | 0.0214 |
| Cantos por jogo (esperado / real) | 9.676 / 9.922 | | |

Por época (log loss total de cantos 9,5, modelo / só média): 2024: 0.6909 / 0.6942 (289 jogos); 2025: 0.6830 / 0.6954 (293 jogos); 2026: 0.6840 / 0.6945 (113 jogos)

## Europeias — Liga dos Campeões, Liga Europa, Conferência (1060 jogos, épocas 2025/26, 2026/27)

Treino com os jogos europeus e os campeonatos nacionais das equipas; "modelo" tem força de cantos própria para cada liga nacional, "sem ligas" põe todas as ligas ao mesmo nível.

| Mercado | Log loss modelo | Log loss sem ligas | Log loss só média | Erro calib. (modelo) |
|---|---|---|---|---|
| Total de cantos 9,5 | 0.6860 | 0.6853 | 0.6908 | 0.0429 |
| Total de cantos 10,5 | 0.6429 | 0.6432 | 0.6512 | 0.0425 |
| Equipa com mais cantos | 0.8070 | 0.8514 | 0.8843 | 0.0200 |
| Cantos da casa 4,5 | 0.6463 | 0.6711 | 0.6888 | 0.0332 |
| Cantos por jogo (esperado / real) | 9.615 / 9.398 | | | |

Fase principal (fase de liga e eliminatórias, 768 jogos):

| Mercado | Log loss modelo | Log loss sem ligas | Log loss só média | Erro calib. (modelo) |
|---|---|---|---|---|
| Total de cantos 9,5 | 0.6796 | 0.6800 | 0.6898 | 0.0423 |
| Total de cantos 10,5 | 0.6247 | 0.6280 | 0.6417 | 0.0465 |
| Equipa com mais cantos | 0.7967 | 0.8542 | 0.8979 | 0.0219 |
| Cantos da casa 4,5 | 0.6330 | 0.6701 | 0.6918 | 0.0266 |
| Cantos por jogo (esperado / real) | 9.624 / 9.299 | | | |

Por época (log loss total de cantos 9,5, modelo / sem ligas / só média): 2025: 0.6852 / 0.6875 / 0.6911 (618 jogos); 2026: 0.6871 / 0.6822 / 0.6905 (442 jogos)

## Calibração — total de cantos 9,5

| Competição | Intervalo | Nº | Previsto | Observado |
|---|---|---|---|---|
| Saudita | 20-30% | 6 | 0.266 | 0.667 |
| Saudita | 30-40% | 138 | 0.368 | 0.399 |
| Saudita | 40-50% | 551 | 0.459 | 0.450 |
| Saudita | 50-60% | 551 | 0.541 | 0.550 |
| Saudita | 60-70% | 138 | 0.632 | 0.601 |
| Saudita | 70-80% | 6 | 0.734 | 0.333 |
| Europeias | 20-30% | 44 | 0.274 | 0.523 |
| Europeias | 30-40% | 313 | 0.362 | 0.412 |
| Europeias | 40-50% | 703 | 0.454 | 0.427 |
| Europeias | 50-60% | 703 | 0.546 | 0.573 |
| Europeias | 60-70% | 313 | 0.638 | 0.588 |
| Europeias | 70-80% | 44 | 0.726 | 0.477 |

## Por parte — Liga Saudita (735 jogos com cantos reais por parte da API-Football)

Fração dos cantos na 1.ª parte: nesta competição 48.3% da casa, 47.4% de fora; nas 8 ligas 45.4% da casa, 46.7% de fora (825 jogos).

Em cada semana, o modelo do jogo completo (só jogos anteriores) é dividido por parte com a fração das 8 ligas ou com a desta competição medida só em jogos anteriores (com menos de 30, a das 8 ligas).

| Parte | Mercado | Jogos | Log loss 8 ligas | Log loss própria | Erro calib. (própria) |
|---|---|---|---|---|---|
| 1.ª parte | Total de cantos 4,5 | 695 | 0.6987 | 0.6949 | 0.0184 |
| 1.ª parte | Equipa com mais cantos | 695 | 0.9597 | 0.9611 | 0.0124 |
| 1.ª parte | Cantos da casa 2,5 | 695 | 0.6582 | 0.6504 | 0.0081 |
| 1.ª parte | Cantos (esperado 8 ligas / própria / real) | | 4.453 | 4.628 | 4.747 |
| 2.ª parte | Total de cantos 4,5 | 695 | 0.6800 | 0.6824 | 0.0381 |
| 2.ª parte | Equipa com mais cantos | 695 | 0.9836 | 0.9818 | 0.0156 |
| 2.ª parte | Cantos da casa 2,5 | 695 | 0.6738 | 0.6743 | 0.0321 |
| 2.ª parte | Cantos (esperado 8 ligas / própria / real) | | 5.223 | 5.047 | 5.176 |

## Por parte — Europeias (1056 jogos com cantos reais por parte da API-Football)

Fração dos cantos na 1.ª parte: nesta competição 47.7% da casa, 46.4% de fora; nas 8 ligas 45.4% da casa, 46.7% de fora (825 jogos).
Por competição: CL 47.9% da casa, 46.5% de fora (399 jogos); EL 47.1% da casa, 46.9% de fora (285 jogos); ECL 47.9% da casa, 46.0% de fora (372 jogos).

Em cada semana, o modelo do jogo completo (só jogos anteriores) é dividido por parte com a fração das 8 ligas ou com a desta competição medida só em jogos anteriores (com menos de 30, a das 8 ligas).

| Parte | Mercado | Jogos | Log loss 8 ligas | Log loss própria | Erro calib. (própria) |
|---|---|---|---|---|---|
| 1.ª parte | Total de cantos 4,5 | 964 | 0.6858 | 0.6873 | 0.0440 |
| 1.ª parte | Equipa com mais cantos | 964 | 0.9247 | 0.9194 | 0.0183 |
| 1.ª parte | Cantos da casa 2,5 | 964 | 0.6562 | 0.6536 | 0.0360 |
| 1.ª parte | Cantos (esperado 8 ligas / própria / real) | | 4.424 | 4.568 | 4.442 |
| 2.ª parte | Total de cantos 4,5 | 964 | 0.6902 | 0.6881 | 0.0445 |
| 2.ª parte | Equipa com mais cantos | 964 | 0.9703 | 0.9733 | 0.0298 |
| 2.ª parte | Cantos da casa 2,5 | 964 | 0.6798 | 0.6756 | 0.0429 |
| 2.ª parte | Cantos (esperado 8 ligas / própria / real) | | 5.197 | 5.052 | 4.948 |
