# Backtesting — competições europeias

Gerado em 2026-12-07 00:48. Época de teste: 2025/26 (Liga dos Campeões, Liga Europa, Conferência). Treino: 3 épocas de jogos europeus + campeonatos nacionais de 54 ligas (API-Football).

Método: em cada semana o modelo é treinado só com jogos anteriores e prevê os jogos europeus dessa semana. Não há odds de fecho gratuitas destas provas; a referência é o mesmo modelo SEM força por liga.

| Conjunto | Jogos | Log loss 1X2 | Referência sem ligas | Log loss O/U 2,5 | Referência |
|---|---|---|---|---|---|
| Todos (incl. pré-eliminatórias) | 961 | 0.9619 | 1.0291 | 0.6807 | 0.6879 |
| Fase de liga e eliminatórias | 531 | 0.9449 | 1.0048 | 0.6673 | 0.6704 |

## Fase de liga e eliminatórias — todos os mercados

| Mercado | Jogos | Log loss | Brier | Erro calib. |
|---|---|---|---|---|
| 1X2 — 1.ª parte | 531 | 1.0280 | 0.6230 | 0.0269 |
| Mais/menos 0,5 — 1.ª parte | 531 | 0.5830 | 0.3943 | 0.0129 |
| Mais/menos 1,5 — 1.ª parte | 531 | 0.6692 | 0.4764 | 0.0320 |
| Ambas marcam — 1.ª parte | 531 | 0.5058 | 0.3251 | 0.0176 |
| 1X2 — 2.ª parte | 531 | 1.0500 | 0.6310 | 0.0100 |
| Mais/menos 0,5 — 2.ª parte | 531 | 0.4950 | 0.3170 | 0.0087 |
| Mais/menos 1,5 — 2.ª parte | 531 | 0.6821 | 0.4890 | 0.0240 |
| Ambas marcam — 2.ª parte | 531 | 0.5584 | 0.3725 | 0.0336 |
| 1X2 — jogo | 531 | 0.9449 | 0.5583 | 0.0258 |
| Mais/menos 2,5 — jogo | 531 | 0.6673 | 0.4751 | 0.0262 |
| Ambas marcam — jogo | 531 | 0.6905 | 0.4975 | 0.0425 |
| Mais/menos 1,5 — jogo | 531 | 0.5233 | 0.3429 | 0.0223 |
| Mais/menos 3,5 — jogo | 531 | 0.6197 | 0.4285 | 0.0224 |

## Golos esperados vs reais (fase principal, média por jogo)

| Parte | Esperado | Real |
|---|---|---|
| 1.ª parte | 1.312 | 1.318 |
| 2.ª parte | 1.64 | 1.571 |
| Jogo completo | 2.951 | 2.889 |

## Calibração do 1X2 (fase principal)

| Intervalo | Nº | Previsto | Observado |
|---|---|---|---|
| 0-10% | 46 | 0.070 | 0.087 |
| 10-20% | 244 | 0.162 | 0.160 |
| 20-30% | 619 | 0.244 | 0.216 |
| 30-40% | 205 | 0.350 | 0.346 |
| 40-50% | 193 | 0.447 | 0.477 |
| 50-60% | 139 | 0.550 | 0.647 |
| 60-70% | 91 | 0.647 | 0.626 |
| 70-80% | 39 | 0.746 | 0.744 |
| 80-90% | 15 | 0.841 | 0.867 |
| 90-100% | 2 | 0.929 | 1.000 |
