# Backtesting — cantos

Gerado em 2026-12-07 01:08. Ligas: P1, E0, SP1, I1, D1, F1, N1, T1. Épocas de teste: 2425, 2526, 2627.

Método: em cada semana o modelo é treinado só com jogos anteriores. Não há odds de cantos gratuitas; a referência é um modelo só com a média de cantos da liga (sem forças das equipas).

## Jogo completo

| Mercado | Jogos | Log loss | Brier | Erro calib. | Log loss referência |
|---|---|---|---|---|---|
| Total de cantos 9,5 | 6332 | 0.6851 | 0.4920 | 0.0105 | 0.6906 |
| Total de cantos 10,5 | 6332 | 0.6585 | 0.4659 | 0.0119 | 0.6625 |
| Equipa com mais cantos | 6332 | 0.8711 | 0.5200 | 0.0042 | 0.9306 |
| Cantos da casa 4,5 | 6332 | 0.6486 | 0.4575 | 0.0067 | 0.6862 |

Cantos por jogo: esperado 9.674, real 9.651.

## Por parte (estimativa; 425 jogos com cantos reais por parte da API-Football)

| Parte | Mercado | Jogos | Log loss | Brier | Erro calib. |
|---|---|---|---|---|---|
| 1.ª parte | Total de cantos 4,5 | 339 | 0.6831 | 0.4903 | 0.0360 |
| 1.ª parte | Equipa com mais cantos | 339 | 0.9460 | 0.5631 | 0.0390 |
| 1.ª parte | Cantos da casa 2,5 | 339 | 0.6524 | 0.4610 | 0.0343 |
| 1.ª parte | Cantos por jogo: esperado 4.546, real 4.543 | | | | |
| 2.ª parte | Total de cantos 4,5 | 339 | 0.6762 | 0.4833 | 0.0121 |
| 2.ª parte | Equipa com mais cantos | 339 | 0.9873 | 0.5908 | 0.0283 |
| 2.ª parte | Cantos da casa 2,5 | 339 | 0.6534 | 0.4616 | 0.0406 |
| 2.ª parte | Cantos por jogo: esperado 5.149, real 5.23 | | | | |

## Calibração — total de cantos 9,5 (jogo)

| Intervalo | Nº | Previsto | Observado |
|---|---|---|---|
| 10-20% | 1 | 0.194 | 0.000 |
| 20-30% | 92 | 0.277 | 0.337 |
| 30-40% | 1405 | 0.365 | 0.406 |
| 40-50% | 4834 | 0.456 | 0.457 |
| 50-60% | 4834 | 0.544 | 0.543 |
| 60-70% | 1405 | 0.634 | 0.594 |
| 70-80% | 92 | 0.723 | 0.663 |
| 80-90% | 1 | 0.806 | 1.000 |
