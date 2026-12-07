# Backtesting — historial europeu dos clubes

Épocas de teste: 2025/26, 2026/27 (1641 jogos europeus; 783 na fase de liga e eliminatórias).

Método: as previsões de base são as do modelo europeu (forças das equipas + força de cada liga nacional), treinado só com jogos anteriores. O efeito do historial é estimado numa época e medido na outra (validação cruzada por época). Log loss: quanto mais baixo, melhor.

| Conjunto | 1X2 base | 1X2 com historial | Mais/menos 2,5 base | com historial |
|---|---|---|---|---|
| Todos os jogos | 0.94682 | 0.94380 | 0.67901 | 0.67850 |
| Fase de liga e eliminatórias | 0.92771 | 0.92314 | 0.66481 | 0.66241 |

## Efeito escolhido

| Historial | Golos marcados (10 de 10 épocas) | Golos sofridos |
|---|---|---|
| Épocas na Liga dos Campeões (últimas 10) | +21.4% | -9.1% |

Testados e não escolhidos (mais fracos): épocas nos oitavos ou mais da Liga dos Campeões e épocas na fase principal de qualquer prova europeia (sozinhos ou em conjunto).

O ajuste total de cada equipa está limitado a ±0,15 em log (≈ ±16% dos golos esperados).

## Épocas de jogos europeus no treino (época de teste 2025/26)

| Épocas | Log loss 1X2 (todos) | 1X2 fase principal | Mais/menos 2,5 fase principal |
|---|---|---|---|
| 3 | 0.96185 | 0.94494 | 0.66725 |
| 5 (escolhido) | 0.95974 | 0.94429 | 0.66742 |
