# CHANGELOG

Alterações ao modelo e aos parâmetros (incluindo as recalibrações automáticas, a partir da fase 9).

## marcadores-1.0 — 2026-12-07
- Marcadores: golos esperados da equipa por parte repartidos pelos jogadores (taxa por 90' com 50%
  golos + 50% remates à baliza × conversão, encolhida para a média da posição com 450 minutos;
  × quota de minutos); autogolos 3%; Poisson por jogador; 1.º marcador coerente com P(0-0).
- Ausências: lesionados/castigados (API ou cartões) e marcados à mão = 0%, redistribuído.
  Sem ajuste à força da equipa (por validar no backtesting).
- Parâmetros escolhidos a priori (sem backtesting de marcadores ainda): ver PROGRESSO.md.

## cantos-1.0 — 2026-12-07
- Modelo de cantos: forças de cantos a favor/contra por equipa, vantagem caseira, decaimento temporal
  (xi 0.0019), penalização L2 (reg 20, afinada no backtesting), binomial negativa com forma por liga.
- Por parte: fração real dos cantos na 1.ª parte (casa e fora) a partir de cantos por parte da
  API-Football; mercados por parte marcados como estimativa.

## dc-partes-1.1 — 2026-12-07
- Competições europeias (Liga dos Campeões, Liga Europa, Liga Conferência): modelo comum com uma força
  por liga nacional (ataque e defesa), estimada pelos jogos europeus; cada equipa é um desvio em relação
  à sua liga. Treino: 3 épocas de jogos europeus + 2 épocas dos campeonatos nacionais de todas as
  equipas participantes (API-Football). Finais em campo neutro (sem vantagem caseira).
- Liga Saudita: modelo próprio com 5 épocas da API-Football.
- Ligas do football-data.co.uk: sem alterações (só o limite de iterações do otimizador subiu de 2000 para 3000).

## dc-partes-1.0 — 2026-12-06
- Primeira versão: Dixon-Coles por partes (1.ª e 2.ª), decaimento temporal, vantagem caseira por parte,
  desvios por equipa entre partes com penalização L2. Jogo completo = soma das partes.
