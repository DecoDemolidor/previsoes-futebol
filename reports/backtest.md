# Relatório de backtesting

Gerado em 2026-12-06 21:16. Ligas: P1, E0, SP1, I1, D1, F1, N1, T1. Épocas de teste: 2324, 2425, 2526. Modelo: dc-partes-1.0, parâmetros: {'xi': 0.0019, 'reg_forca': 6.0, 'reg_parte': 15.0, 'peso_remates': 0.3, 'esticar': 1.2}.

Método: para cada semana, o modelo é treinado só com jogos anteriores e prevê os jogos dessa semana.
Log loss e Brier: quanto mais baixo, melhor. Erro de calibração: diferença média entre a probabilidade prevista e a frequência observada (0 = perfeito).

## Todas as ligas

| Mercado | Jogos | Log loss | Brier | Erro calib. | Log loss odds fecho | Brier odds fecho |
|---|---|---|---|---|---|---|
| 1X2 — 1.ª parte | 8117 | 1.0335 | 0.6254 | 0.0030 | — | — |
| Mais/menos 0,5 — 1.ª parte | 8117 | 0.5860 | 0.3977 | 0.0104 | — | — |
| Mais/menos 1,5 — 1.ª parte | 8117 | 0.6431 | 0.4512 | 0.0099 | — | — |
| Ambas marcam — 1.ª parte | 8117 | 0.5030 | 0.3224 | 0.0226 | — | — |
| 1X2 — 2.ª parte | 8117 | 1.0418 | 0.6287 | 0.0047 | — | — |
| Mais/menos 0,5 — 2.ª parte | 8117 | 0.4888 | 0.3112 | 0.0161 | — | — |
| Mais/menos 1,5 — 2.ª parte | 8117 | 0.6873 | 0.4940 | 0.0209 | — | — |
| Ambas marcam — 2.ª parte | 8117 | 0.5921 | 0.4021 | 0.0212 | — | — |
| 1X2 — jogo | 8117 | 0.9744 | 0.5796 | 0.0127 | 0.9513 (modelo: 0.9744) | 0.5645 (modelo: 0.5796) |
| Mais/menos 2,5 — jogo | 8117 | 0.6726 | 0.4800 | 0.0107 | 0.6633 (modelo: 0.6725) | 0.4710 (modelo: 0.4800) |
| Ambas marcam — jogo | 8117 | 0.6859 | 0.4928 | 0.0069 | — | — |
| Mais/menos 1,5 — jogo | 8117 | 0.5166 | 0.3367 | 0.0144 | — | — |
| Mais/menos 3,5 — jogo | 8117 | 0.6097 | 0.4201 | 0.0054 | — | — |

As odds de fecho só existem para o 1X2 e para mais/menos 2,5 do jogo completo (Pinnacle quando disponível; senão Betfair ou média do mercado), com a margem removida.

## Golos esperados vs reais (média por jogo)

| Parte | Esperado | Real | Erro médio absoluto |
|---|---|---|---|
| 1.ª parte | 1.27 | 1.253 | 0.864 |
| 2.ª parte | 1.585 | 1.591 | 0.979 |
| Jogo completo | 2.855 | 2.844 | 1.307 |

## Por liga (1X2 do jogo)

| Liga | Jogos | Log loss modelo | Log loss odds fecho | Brier modelo | Brier odds fecho |
|---|---|---|---|---|---|
| Bundesliga | 917 | 0.9889 | 0.9600 | 0.5881 | 0.5693 |
| Premier League | 1140 | 0.9788 | 0.9604 | 0.5831 | 0.5704 |
| Ligue 1 | 918 | 0.9994 | 0.9819 | 0.5974 | 0.5859 |
| Serie A | 1140 | 0.9864 | 0.9643 | 0.5888 | 0.5748 |
| Eredivisie | 918 | 0.9590 | 0.9364 | 0.5695 | 0.5550 |
| Liga Portugal | 918 | 0.9311 | 0.9084 | 0.5497 | 0.5358 |
| La Liga | 1140 | 0.9684 | 0.9539 | 0.5748 | 0.5654 |
| Süper Lig | 1026 | 0.9796 | 0.9401 | 0.5827 | 0.5565 |

## Calibração do 1X2 (jogo completo)

| Intervalo | Nº | Previsto | Observado |
|---|---|---|---|
| 0-10% | 769 | 0.072 | 0.045 |
| 10-20% | 3590 | 0.160 | 0.155 |
| 20-30% | 9370 | 0.249 | 0.259 |
| 30-40% | 3568 | 0.348 | 0.325 |
| 40-50% | 2853 | 0.448 | 0.437 |
| 50-60% | 1985 | 0.546 | 0.553 |
| 60-70% | 1246 | 0.645 | 0.666 |
| 70-80% | 666 | 0.745 | 0.754 |
| 80-90% | 275 | 0.838 | 0.858 |
| 90-100% | 29 | 0.920 | 0.828 |
