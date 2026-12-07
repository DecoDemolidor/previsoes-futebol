# Backtesting — remates, remates à baliza e cartões

Gerado em 2026-12-07T13:59. Épocas de teste: 2425, 2526, 2627 (8 ligas, football-data.co.uk).

Método: em cada semana o modelo é treinado só com jogos anteriores. Sem odds gratuitas destes mercados; a referência é um modelo só com a média da liga. Log loss: quanto mais baixo, melhor.

| Estatística | Mercado | Jogos | Log loss modelo | Log loss média da liga | Erro calib. |
|---|---|---|---|---|---|
| Remates | Equipa com mais | 6332 | 0.7027 | 0.8140 | 0.0110 |
| Remates | Total 24.5 | 6332 | 0.6604 | 0.6806 | 0.0018 |
| Remates | Casa 12.5 | 6332 | 0.5968 | 0.6806 | 0.0097 |
| Remates à baliza | Equipa com mais | 6332 | 0.8454 | 0.9462 | 0.0088 |
| Remates à baliza | Total 8.5 | 6332 | 0.6717 | 0.6865 | 0.0188 |
| Remates à baliza | Casa 4.5 | 6332 | 0.6261 | 0.6885 | 0.0114 |
| Cartões | Equipa com mais | 6332 | 1.0546 | 1.0698 | 0.0174 |
| Cartões | Total 4.5 | 6332 | 0.6541 | 0.6627 | 0.0106 |
| Cartões | Casa 1.5 | 6332 | 0.6544 | 0.6660 | 0.0052 |

| Estatística | Esperado por jogo | Real por jogo |
|---|---|---|
| Remates | 25.193 | 25.585 |
| Remates à baliza | 8.835 | 8.873 |
| Cartões | 4.308 | 4.204 |
