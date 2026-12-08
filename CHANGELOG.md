# CHANGELOG

Alterações ao modelo e aos parâmetros (incluindo as recalibrações automáticas, a partir da fase 9).
As recalibrações automáticas ficam registadas em `estado/recalibracoes.json` (ramo `dados`) e na
página Fiabilidade da app; o modelo nunca é alterado sem esse registo.

## página "Resultados" — 2026-12-08
- **Novo (só app, o modelo não muda):** página com os resultados dos últimos 30 dias de todas as
  competições e, ao lado, a previsão publicada antes do jogo (tirada do registo, nunca recalculada).

## remates, remates à baliza e cartões nas europeias e na Saudita — 2026-12-07
- **Novo:** mercados de remates, remates à baliza e cartões (jogo completo) na Liga dos Campeões,
  Liga Europa, Conferência e Liga Saudita, com o modelo das 8 ligas (nas europeias, força por liga
  nacional). Validados no backtesting (`reports/backtest_estatisticas_api.md`): melhores do que só a
  média nos três mercados testados, nas duas competições.
- **Correção dos dados da API-Football:** o `null` passa a decidir-se por jogo (a outra equipa tem a
  estatística, ou há posse/remates); a regra por equipa deitava fora jogos com cantos sem posse
  (341 jogos recuperados). O modelo de cantos não muda.
- **Marcadores:** clubes europeus de outros campeonatos com estatísticas de jogadores na API.

## cantos por parte nas europeias e na Saudita — 2026-12-07
- **Mudou:** a divisão dos cantos por parte nas europeias e na Liga Saudita passa a usar a fração
  medida na própria competição (cantos reais por parte da API-Football) em vez da das 8 ligas:
  1.ª parte 48,3% / 47,4% (Saudita) e 47,7% / 46,4% (europeias), antes 45,4% / 46,7%. Backtesting
  (`reports/backtest_cantos_api.md`): soma do log loss dos 6 mercados por parte −0,009 e −0,010.
  Os mercados por parte continuam assinalados como estimativa.

## odds das casas como referência — 2026-12-07
- **Novo (só informação, não muda o modelo dc-partes-1.3):** probabilidade do mercado (média das
  casas da API-Football sem margem), melhor odd e odd da Betano em cada mercado, 1–14 dias antes do
  jogo. A última leitura antes do início fica no registo e a página Fiabilidade passa a comparar o
  modelo com o mercado ("Log loss mercado†") onde não há odds de fecho do football-data.co.uk.

## cantos nas europeias e na Liga Saudita — 2026-12-07
- **Novo:** mercados de cantos (jogo; partes como estimativa) na Liga dos Campeões, Liga Europa,
  Conferência e Liga Saudita, com o mesmo modelo das 8 ligas (binomial negativa, reg 20, xi 0,0019);
  nas europeias, força de cantos por liga nacional. O modelo de golos não muda (dc-partes-1.3).
- **Backtesting** (`reports/backtest_cantos_api.md`), log loss modelo / só média: Saudita (695 jogos)
  total 9,5 0,687 / 0,695, equipa com mais cantos 0,840 / 0,921; europeias (1059 jogos) total 9,5
  0,686 / 0,691, equipa com mais cantos 0,808 / 0,885 (sem força por liga: 0,852).
- **Correção dos dados da API-Football:** `null` nos cantos de jogos sem estatísticas contava como 0
  (1059 jogos 0-0 falsos, sobretudo pré-eliminatórias da Liga Europa). Agora ficam indisponíveis. Os
  cantos por parte das 8 ligas não foram afetados (cobertura completa).

## dc-partes-1.3 + marcadores-1.1 — 2026-12-07
- **Backtesting dos marcadores** (`reports/backtest_marcadores.md`): 8 ligas, 2024/25–2026/27, 5654
  jogos, 289 197 previsões jogador-jogo, semana a semana só com dados anteriores. Log loss 0,1647
  (referência "só minutos": 0,1848); erro de calibração 0,004.
- **Encolhimento dos marcadores:** `prior_minutos` 450 → 900 (grelha 200/450/900 × peso dos remates
  0/0,5/0,75; escolhido em 2024/25 — 0,16231 vs 0,16257 — e confirmado em 2025/26 e 2026/27).
- **"Se jogar":** nova probabilidade 1 − e^(−λ/presença), condicionada a o jogador entrar em campo
  (como as casas tratam "marca a qualquer momento"). Backtesting: 8,2% previsto, 8,2% real.
- **Ajuste à força da equipa pelas ausências conhecidas (8 ligas):** golos esperados × e^(−0,188·x),
  x = parte do contributo de golo da equipa lesionada ou castigada (lista oficial da API; castigos
  calculados na Liga Portugal), limite ±0,15 em log. Validação cruzada por época, 5571 jogos: log
  loss 1X2 0,98062 → 0,98000 (melhor nas 3 épocas e nas 8 ligas), mais/menos 2,5 igual. Testadas e
  rejeitadas: "sabendo quem jogou" (pior, depende do resultado) e "acima do habitual da equipa"
  (pior no 1X2). As ausências marcadas à mão no telemóvel continuam a mudar só os marcadores.
- **Avaliação contínua dos marcadores:** registo com o id do jogo e `[id, λ1, λ2, presença]` por
  jogador; métricas (jogo, 1.ª parte, "se jogar") na página Fiabilidade.

## dc-partes-1.2 + estatisticas-1.0 — 2026-12-07
- **Fatores de contexto (8 ligas):** ajuste aos golos esperados de cada equipa pela situação na
  tabela, só nas últimas jornadas: luta pela permanência (a ≤ 4 pontos da linha de descida, últimas
  12 jornadas: golos sofridos −9,4%, marcados +1,9%) e sem objetivos (salva e sem hipótese de subir,
  últimas 8 jornadas: sofridos +11,5%, marcados −2,7%). Ajuste total limitado a ±0,15 em log.
  Validação cruzada por época, 9075 jogos: log loss 1X2 0,97389 → 0,97322; mais/menos 2,5
  0,67130 → 0,67091. Testados e rejeitados (pioraram a época de fora): descanso ≤ 3,5 dias, jogo
  europeu nos 4 dias antes/depois, luta pelo título/Europa, fator casa próprio de cada equipa.
- **Historial europeu (Liga dos Campeões, Liga Europa, Conferência):** épocas na fase principal da
  Liga dos Campeões nas últimas 10 (0–1): golos marcados +21,4% e sofridos −9,1% para 10 de 10, antes
  do limite. Validação cruzada 2025/26 + 2026/27, 1641 jogos: log loss 1X2 0,94682 → 0,94380.
  Só se aplica com as 10 épocas completas na fonte.
- **Modelo europeu:** 5 épocas de jogos europeus no treino em vez de 3 (log loss 1X2 2025/26
  0,96185 → 0,95974).
- **Remates, remates à baliza e cartões (P3):** modelo igual ao dos cantos (penalização 20, escolhida
  numa grelha 5/10/20/50), só jogo completo e só nas 8 ligas. Melhor do que a média da liga em todos
  os mercados testados (ex.: total de remates 24,5: 0,660 vs 0,681).
- **Auto-recalibração:** se a calibração das previsões registadas piorar de forma consistente
  (≥ 150 jogos, erro de calibração > 0,05 ou log loss 1X2 > referência + 0,03), testa `esticar` e
  `xi` nos últimos 120 dias e só muda com melhoria ≥ 0,002 sem piorar a época anterior; no máximo
  uma vez a cada 14 dias.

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
