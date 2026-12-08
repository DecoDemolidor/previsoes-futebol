# Backtesting — remates, remates à baliza e cartões na Liga Saudita e nas europeias

Gerado em 2026-12-07T20:41. Dados da API-Football (jogo completo; cartões = amarelos + vermelhos). Em cada semana o modelo é treinado só com jogos anteriores. Sem odds gratuitas destes mercados: a referência é só a média. Só entram os jogos que todas as variantes conseguem prever. **Ligado na app** só se o modelo for melhor do que a média nos três mercados.

## Liga Saudita (épocas 2024/25, 2025/26, 2026/27)

| Estatística | Mercado | Jogos | Log loss modelo | Log loss só média | Erro calib. | Ligado |
|---|---|---|---|---|---|---|
| Remates | Equipa com mais | 695 | 0.6863 | 0.8432 | 0.0177 | sim |
| Remates | Total 24.5 | 695 | 0.6961 | 0.6993 | 0.0386 | sim |
| Remates | Casa 12.5 | 695 | 0.5958 | 0.6966 | 0.0092 | sim |
| Remates | Por jogo (esperado / real) | | 24.291 / 25.124 | | | |
| Remates à baliza | Equipa com mais | 695 | 0.8046 | 0.9733 | 0.0228 | sim |
| Remates à baliza | Total 8.5 | 695 | 0.6856 | 0.6935 | 0.0445 | sim |
| Remates à baliza | Casa 4.5 | 695 | 0.5909 | 0.6972 | 0.0472 | sim |
| Remates à baliza | Por jogo (esperado / real) | | 8.85 / 9.176 | | | |
| Cartões | Equipa com mais | 695 | 1.0500 | 1.0680 | 0.0148 | sim |
| Cartões | Total 4.5 | 695 | 0.6781 | 0.6829 | 0.0374 | sim |
| Cartões | Casa 1.5 | 695 | 0.6548 | 0.6591 | 0.0529 | sim |
| Cartões | Por jogo (esperado / real) | | 4.284 / 4.276 | | | |

## Europeias (CL, LE, LC) (épocas 2025/26, 2026/27)

| Estatística | Mercado | Jogos | Log loss modelo | Log loss sem ligas | Log loss só média | Erro calib. | Ligado |
|---|---|---|---|---|---|---|---|
| Remates | Equipa com mais | 1048 | 0.7971 | 0.8328 | 0.9397 | 0.0346 | sim |
| Remates | Total 24.5 | 1048 | 0.6653 | 0.6671 | 0.6871 | 0.0224 | sim |
| Remates | Casa 12.5 | 1048 | 0.5982 | 0.6179 | 0.6791 | 0.0275 | sim |
| Remates | Por jogo (esperado / real) | | 25.444 / 25.041 | | | | |
| Remates à baliza | Equipa com mais | 1051 | 0.7663 | 0.8448 | 0.9102 | 0.0190 | sim |
| Remates à baliza | Total 8.5 | 1051 | 0.6616 | 0.6675 | 0.6915 | 0.0246 | sim |
| Remates à baliza | Casa 4.5 | 1051 | 0.6072 | 0.6525 | 0.6932 | 0.0273 | sim |
| Remates à baliza | Por jogo (esperado / real) | | 9.224 / 9.593 | | | | |
| Cartões | Equipa com mais | 1152 | 1.0314 | 1.0394 | 1.0410 | 0.0187 | sim |
| Cartões | Total 4.5 | 1152 | 0.6737 | 0.6723 | 0.6816 | 0.0221 | sim |
| Cartões | Casa 1.5 | 1152 | 0.6713 | 0.6798 | 0.6871 | 0.0224 | sim |
| Cartões | Por jogo (esperado / real) | | 4.339 / 4.218 | | | | |

