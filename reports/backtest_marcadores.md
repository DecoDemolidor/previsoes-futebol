# Backtesting — marcadores

Gerado em 2026-12-07T15:15. 5654 jogos (D1, E0, F1, I1, N1, P1, SP1, T1; épocas 2024/25, 2025/26, 2026/27), 289197 previsões jogador-jogo.

Método: semana a semana, as estatísticas de cada jogador são só as dos jogos anteriores da época e os golos esperados de cada equipa vêm do modelo de golos treinado só com jogos anteriores — exatamente o que a app sabia antes do jogo. "Marcou" = pelo menos um golo (autogolos não contam). Log loss e Brier: mais baixo = melhor.

| Conjunto | Previsões | Log loss | Brier | Previsto (média) | Real | Erro calib. |
|---|---|---|---|---|---|---|
| Modelo (todos os jogadores do plantel com jogos) | 289197 | 0.16474 | 0.04226 | 5.0% | 4.8% | 0.0043 |
| Referência: só minutos (mesma taxa de golo para todos) | 289197 | 0.18480 | 0.04516 | 5.1% | 4.8% | 0.0103 |
| Modelo, só os jogadores que jogaram | 170190 | 0.25917 | 0.06989 | 6.5% | 8.2% | 0.0167 |
| "Se jogar" (condicionado a entrar em campo) | 170190 | 0.25109 | 0.06926 | 8.2% | 8.2% | 0.0040 |
| Onze conhecido (só quem jogou, peso redistribuído) | 170190 | 0.25626 | 0.06976 | 8.2% | 8.2% | 0.0119 |
| Ligas com ausências conhecidas: sem as usar | 289197 | 0.16474 | 0.04226 | 5.0% | 4.8% | 0.0043 |
| Ligas com ausências conhecidas: a usá-las (como na app) | 289197 | 0.16040 | 0.04175 | 5.0% | 4.8% | 0.0046 |

Golos de jogadores sem jogos anteriores na época (estreias, reforços): 0.9% dos golos — a app não os pode prever.

## Calibração (todos os jogadores)

| Probabilidade | Nº | Prevista | Real |
|---|---|---|---|
| 0–5% | 194174 | 1.6% | 1.8% |
| 5–10% | 51328 | 7.1% | 6.3% |
| 10–15% | 21928 | 12.2% | 11.2% |
| 15–20% | 10474 | 17.2% | 16.2% |
| 20–30% | 8268 | 23.9% | 22.7% |
| 30–40% | 2183 | 33.9% | 32.8% |
| 40–100% | 842 | 47.7% | 43.8% |

## Calibração "se jogar" (jogadores que entraram)

| Probabilidade | Nº | Prevista | Real |
|---|---|---|---|
| 0–5% | 74641 | 2.4% | 2.8% |
| 5–10% | 46437 | 7.2% | 6.8% |
| 10–15% | 23225 | 12.2% | 11.9% |
| 15–20% | 12119 | 17.2% | 17.2% |
| 20–30% | 10016 | 23.9% | 23.9% |
| 30–40% | 2729 | 33.9% | 35.6% |
| 40–100% | 1023 | 47.4% | 45.4% |

## Por liga (log loss)

| Liga | Previsões | Modelo | Referência (minutos) |
|---|---|---|---|
| D1 | 30410 | 0.18692 | 0.20898 |
| E0 | 38964 | 0.16922 | 0.19103 |
| F1 | 33122 | 0.16429 | 0.18642 |
| I1 | 42150 | 0.15472 | 0.17159 |
| N1 | 33651 | 0.18309 | 0.20183 |
| P1 | 33834 | 0.15048 | 0.16721 |
| SP1 | 41343 | 0.15635 | 0.17827 |
| T1 | 35723 | 0.15917 | 0.17969 |

## Parâmetros (log loss, todos os jogadores)

| Encolhimento (minutos) | Peso dos remates | Log loss | Por época |
|---|---|---|---|
| 900 | 0.5 | 0.16474 | 2024: 0.16231, 2025: 0.16113, 2026: 0.18806 |
| 200 | 0.0 | 0.17126 | 2024: 0.16867, 2025: 0.16766, 2026: 0.19514 |
| 200 | 0.5 | 0.16607 | 2024: 0.16371, 2025: 0.16237, 2026: 0.18946 |
| 200 | 0.75 | 0.16562 | 2024: 0.16335, 2025: 0.16183, 2026: 0.18894 |
| 450 | 0.0 | 0.16751 | 2024: 0.16503, 2025: 0.16401, 2026: 0.19054 |
| 450 | 0.5 | 0.16495 | 2024: 0.16257, 2025: 0.16133, 2026: 0.18807 |
| 450 | 0.75 | 0.16478 | 2024: 0.16247, 2025: 0.16108, 2026: 0.18795 |
| 900 | 0.0 | 0.16593 | 2024: 0.16344, 2025: 0.16242, 2026: 0.18902 |
| 900 | 0.75 | 0.16476 | 2024: 0.16237, 2025: 0.16107, 2026: 0.18816 |

## Ajuste à força da equipa quando faltam jogadores

Golos esperados da equipa × e^(β × x), com x = fração do contributo esperado (Σ pesos dos marcadores) que falta, limitado a ±0.15 em log como os fatores de contexto. β estimado nas outras épocas e medido na que ficou de fora. Só entra na app se melhorar o 1X2 em mais de 0.0002 sem piorar o mais/menos 2,5 mais de 0.0001.

### Sabendo quem jogou (impossível antes do jogo; inclui os suplentes que entraram, o que depende do próprio resultado — serve só de comparação)

| Época de fora | β | Golos (Poisson) sem → com | 1X2 jogo sem → com | Mais/menos 2,5 sem → com | Jogos |
|---|---|---|---|---|---|
| 2024 | +0.044 | 0.84736 → 0.84754 | 0.97528 → 0.97511 | 0.67162 → 0.67193 | 2443 |
| 2025 | -0.125 | 0.86464 → 0.86489 | 0.99061 → 0.99137 | 0.67907 → 0.67890 | 2418 |
| 2026 | -0.068 | 0.78694 → 0.78705 | 0.96500 → 0.96506 | 0.66700 → 0.66723 | 710 |

Total: 1X2 0.98062 → 0.98089 (melhoria -0.00027); mais/menos 2,5 0.67426 → 0.67436; β com todas as épocas -0.053. x: média +0.023, 90% abaixo de 0.172, 55% dos jogos com x > 0. **Não aprovado.**

| Liga | Jogos | 1X2 sem | 1X2 com |
|---|---|---|---|
| D1 | 620 | 1.00018 | 1.00041 |
| E0 | 795 | 1.01637 | 1.01692 |
| F1 | 626 | 0.98414 | 0.98522 |
| I1 | 796 | 0.96641 | 0.96693 |
| N1 | 648 | 0.99764 | 0.99768 |
| P1 | 627 | 0.94104 | 0.94105 |
| SP1 | 793 | 0.96844 | 0.96867 |
| T1 | 666 | 0.96863 | 0.96804 |

### Ausências conhecidas antes do jogo (lista da API / castigos calculados)

| Época de fora | β | Golos (Poisson) sem → com | 1X2 jogo sem → com | Mais/menos 2,5 sem → com | Jogos |
|---|---|---|---|---|---|
| 2024 | -0.185 | 0.84736 → 0.84698 | 0.97528 → 0.97444 | 0.67162 → 0.67129 | 2443 |
| 2025 | -0.160 | 0.86464 → 0.86410 | 0.99061 → 0.99034 | 0.67907 → 0.67922 | 2418 |
| 2026 | -0.206 | 0.78694 → 0.78721 | 0.96500 → 0.96391 | 0.66700 → 0.66757 | 710 |

Total: 1X2 0.98062 → 0.98000 (melhoria +0.00062); mais/menos 2,5 0.67426 → 0.67426; β com todas as épocas -0.188. x: média +0.083, 90% abaixo de 0.213, 79% dos jogos com x > 0. **Aprovado.**

| Liga | Jogos | 1X2 sem | 1X2 com |
|---|---|---|---|
| D1 | 620 | 1.00018 | 0.99954 |
| E0 | 795 | 1.01637 | 1.01482 |
| F1 | 626 | 0.98414 | 0.98348 |
| I1 | 796 | 0.96641 | 0.96601 |
| N1 | 648 | 0.99764 | 0.99662 |
| P1 | 627 | 0.94104 | 0.94080 |
| SP1 | 793 | 0.96844 | 0.96837 |
| T1 | 666 | 0.96863 | 0.96830 |

### Ausências conhecidas, acima do habitual da equipa nessa época

| Época de fora | β | Golos (Poisson) sem → com | 1X2 jogo sem → com | Mais/menos 2,5 sem → com | Jogos |
|---|---|---|---|---|---|
| 2024 | -0.291 | 0.84736 → 0.84705 | 0.97528 → 0.97451 | 0.67162 → 0.67136 | 2443 |
| 2025 | -0.292 | 0.86464 → 0.86430 | 0.99061 → 0.99077 | 0.67907 → 0.67882 | 2418 |
| 2026 | -0.250 | 0.78694 → 0.78623 | 0.96500 → 0.96368 | 0.66700 → 0.66634 | 710 |

Total: 1X2 0.98062 → 0.98019 (melhoria +0.00043); mais/menos 2,5 0.67426 → 0.67396; β com todas as épocas -0.273. x: média +0.018, 90% abaixo de 0.130, 44% dos jogos com x > 0. **Aprovado.**

| Liga | Jogos | 1X2 sem | 1X2 com |
|---|---|---|---|
| D1 | 620 | 1.00018 | 1.00073 |
| E0 | 795 | 1.01637 | 1.01475 |
| F1 | 626 | 0.98414 | 0.98362 |
| I1 | 796 | 0.96641 | 0.96596 |
| N1 | 648 | 0.99764 | 0.99717 |
| P1 | 627 | 0.94104 | 0.94079 |
| SP1 | 793 | 0.96844 | 0.96856 |
| T1 | 666 | 0.96863 | 0.96798 |
