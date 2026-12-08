# PROGRESSO

## Fase atual: fase 9 (robustez + fatores de contexto) — em fecho
App em uso: https://decodemolidor.github.io/previsoes-futebol/ (instalada no Chrome do Android a 2026-12-06).
Chave da API-Football nos *secrets* do GitHub desde 2026-12-07 (80 jogos das 8 ligas confirmados online).

### Fase 9 + pedidos de 2026-12-07 (fator casa, tabela, cansaço, ligas europeias, historial)
- [x] **Fatores de contexto** (`pipeline/fatores.py`, CLAUDE.md 20): descanso, jogo europeu antes/
      depois, luta pela permanência, luta pelo título/Europa, sem objetivos, fator casa por equipa.
      Testados um a um em validação cruzada por época (9075 jogos, `reports/backtest_fatores.md`).
      **Entram:** luta pela permanência e sem objetivos (só nas últimas 12/8 jornadas). **Só
      informação:** os outros (pioraram as previsões na época de fora). Ajuste máx. ±16% por equipa.
- [x] **Ligas europeias:** a força de cada campeonato nacional já estava no modelo europeu; agora com
      5 épocas de jogos europeus (melhor do que 3) e o ranking de força das 55 ligas no separador
      Contexto. **Historial europeu** (épocas na Liga dos Campeões nas últimas 10) entra nas
      europeias (CLAUDE.md 21, `reports/backtest_historial.md`).
- [x] **Remates, remates à baliza e cartões** (P3): separador "Remates e cartões" + quadro do topo,
      8 ligas (`reports/backtest_estatisticas.md`).
- [x] **Auto-recalibração** (`pipeline/recalibrar.py`, CLAUDE.md 24) + registo na Fiabilidade.
- [x] **Teste de alertas** com `simular_falha` no workflow (CLAUDE.md 25).
- [x] App: separador "Contexto" (situação de cada equipa, o que conta e o que é só informação, efeito
      nos golos esperados) e aviso "Ajuste de contexto já incluído" no topo do jogo; Fiabilidade com
      os 3 relatórios novos.
- [x] Revisão dos 144 jogos publicados (2026-12-07): 41 jogos europeus com ajuste pelo historial;
      nas ligas nenhum ajuste ainda (faltam 21–22 jornadas: a tabela só conta no fim da época).
      Corrigido: datas provisórias da API (jogos sem hora marcada) contavam como jogo extra.
- [x] Falha simulada no GitHub (`simular_falha=fixtures.csv`, 2026-12-07): a 1.ª tentativa
      **encontrou um erro real** — com o fixtures.csv em baixo a atualização parava toda (a tabela
      vazia tirava o tipo de data ao calendário). Corrigido (`juntar_calendarios` + teste). 2.ª
      tentativa: app publicada com os outros dados, issue "⚠️ Falha numa fonte de dados" (#3) aberta
      e fechada sozinha pela corrida normal seguinte. A nova tentativa de publicação no Pages também
      funcionou (erro temporário do GitHub na mesma tarde).
- [x] Mudança de época (1 de julho): teste automático com a época nova ainda sem ficheiro (404),
      promovida com força de equipa promovida e tabela sem fatores (`tests/test_fase9.py`).
- [ ] 7 dias seguidos sem intervenção (critério de tempo: a partir de 2026-12-07).

### Fase 7 — fechada (2026-12-07)
- [x] Marcadores (`pipeline/marcadores.py`): marcar no jogo / 1.ª parte / 2.ª parte, 2+ golos, 1.º
      marcador, com odd justa; golos esperados da equipa repartidos pelos jogadores (CLAUDE.md, 17).
- [x] Lesões e castigos (`pipeline/jogadores.py`): lista oficial da API onde existe; castigos
      calculados dos cartões na Liga Portugal, Conferência e Saudita (CLAUDE.md, 18). Fora = 0% e
      a sua parte passa para os colegas; "dúvida" conta normalmente.
- [x] App: separadores "Marcadores" (✕ marca ausente neste jogo) e "Ausências" (lista oficial +
      caixas para marcar à mão). Guardado no telemóvel (IndexedDB) e recalculado lá.
- [x] Testado no PC com a Premier League completa (28 páginas + 20 planteis + lesões): 19 jogos com
      marcadores (E0 + clubes ingleses nas europeias); lesionados com 0%; marcação manual guarda,
      recalcula e sobrevive a recarregar a página; contas JS = Python (< 0,001 pp). 58 testes passam.
- Online: a quota de 2026-12-07 já estava gasta (testes desta noite), por isso a recolha começa
  a 2026-12-08 (07:00 UTC): ~1–2 dias até as 9 ligas, planteis e lesões estarem completos.
  Até lá: "Marcadores indisponíveis" (nada inventado).
- [x] Online confirmado (2026-12-07): marcadores em 128 de 144 jogos; as 9 ligas com páginas de
      jogadores completas; os 16 sem marcadores são clubes europeus de ligas fora das 9 (previsto).
- [x] **Backtesting dos marcadores** (`reports/backtest_marcadores.md`, CLAUDE.md decisão 26): 8 ligas,
      2024/25–2026/27, 5654 jogos avaliados (289 mil previsões jogador-jogo; ~460 pedidos, uma vez).
      O modelo bate a referência "só minutos"; "se jogar" muito bem calibrado → nova coluna na app.
      Encolhimento 450 → 900 minutos (escolhido numa época, confirmado nas outras).
- [x] **Ajuste à força da equipa pelas ausências conhecidas:** validado (1X2 melhor nas 3 épocas de
      fora e nas 8 ligas, mais/menos igual) → ligado nas 8 ligas (`config.AUSENCIAS`, versão
      dc-partes-1.3). Aparece no topo do jogo e no separador Ausências.
- [x] **Avaliação contínua dos marcadores:** cada previsão registada guarda o id do jogo e as taxas de
      cada jogador; depois do jogo cruza com quem marcou → `avaliacao.json` → página Fiabilidade
      (a partir dos primeiros jogos com marcadores registados).

### Fase 6 — publicada (2026-12-07)
- [x] Modelo de cantos (`pipeline/cantos.py`): jogo completo com dados reais do football-data.co.uk,
      binomial negativa; por parte, fração real medida em jogos com cantos por parte da API-Football.
- [x] Mercados: equipa com mais cantos, total (7,5–12,5 no jogo; 3,5–6,5 por parte), cantos de cada
      equipa, handicap; quadro "Cantos esperados" no topo do jogo; partes assinaladas com *.
- [x] Backtesting próprio (`reports/backtest_cantos.md`, 6332 jogos de 2024/25 a 2026/27): melhor do
      que a média da liga em todos os mercados (ex.: equipa com mais cantos 0,871 vs 0,931); por parte,
      ~340 jogos com cantos reais por parte. Na app: página "Fiabilidade".
- [x] Autoavaliação: cantos esperados vs reais das previsões registadas.
- [x] Testes: 46 passam (inclui coerência parte + parte = jogo nos cantos).
- Os cantos por parte acumulam-se sozinhos: até 120 jogos novos por atualização.

### Cantos nas europeias e na Liga Saudita — ligados (2026-12-07)
- [x] Recolha dos cantos do jogo completo (`/fixtures?ids=`, 20 jogos por pedido, tabela `estat` da
      cache): 38 548 jogos no PC (~2000 pedidos, uma vez) — europeus de 5 épocas, campeonatos
      nacionais das equipas europeias e Saudita 2021–2026.
- [x] **Erro dos dados encontrado e corrigido:** a API manda `null` tanto para "0 cantos" como para
      "jogo sem estatísticas" (pré-eliminatórias da Liga Europa, algumas ligas pequenas); o código
      contava tudo como 0 → 1059 jogos falsos com 0-0 cantos. Agora `null` só é 0 se o jogo tiver
      posse ou remates; senão os cantos ficam indisponíveis (`af.cantos_estat`). Os 0-0 antigos voltam
      a ser pedidos uma vez (`cantos.CORRECAO_NULOS`).
- [x] **Backtesting** (`reports/backtest_cantos_api.md`, CLAUDE.md decisão 27): Saudita 695 jogos
      (2024/25–2026/27) e europeias 1059 jogos (2025/26–2026/27). Melhor do que só a média nos 4
      mercados nas duas; nas europeias a força por liga nacional ajuda muito na equipa com mais
      cantos (0,808 vs 0,852 sem ligas). Variantes de parâmetros: diferenças de ruído → os das 8 ligas.
- [x] Ligado (`config.CANTOS_API_ATIVO = True`): 144 de 144 jogos com cantos no PC. Por parte: a
      divisão das 8 ligas (estimativa*, assinalada). Página Fiabilidade com as duas tabelas.
- [x] Recolha online à medida da quota (`cantos.limite_lotes`: até 600 pedidos por atualização sem
      baixar a quota do dia abaixo de 1500) → a cache do GitHub enche-se em 3–4 atualizações; até lá,
      os jogos com equipas ainda sem 5 jogos com cantos mostram "indisponível para este jogo".

### Fase 5 — publicada (2026-12-07)
- [x] Liga dos Campeões, Liga Europa e Liga Conferência: modelo comum com força por liga nacional
      (`pipeline/europa.py`; CLAUDE.md, decisão 14). 55 ligas nacionais descobertas sozinhas.
- [x] Backtesting 2025/26 (`reports/backtest_europa.md`): fase de liga e eliminatórias, 531 jogos,
      log loss 1X2 0,945 (referência sem força por liga: 1,005). Na app: página "Fiabilidade".
- [x] Liga Saudita (P3): modelo próprio, 5 épocas.
- [x] Descoberta automática: cada atualização pede a época inteira de cada prova; novas jornadas,
      sorteios e eliminatórias entram sozinhos. Fase e jornada aparecem na página do jogo.
- [x] Localmente: 144 jogos (80 ligas + 54 europeias + 10 sauditas), estado OK, 42 testes passam.
- Todas as competições P1, P2 e P3 do SPEC estão na app. Limitação: sem odds de fecho para
  europeias e Saudita (sem fonte gratuita), por isso sem comparação com o mercado nelas.

### Por confirmar (automático)
- [x] Primeira execução **agendada** com sucesso (2026-12-07, 08:42 UTC) → critério da fase 3 fechado.
- [ ] Fase 4: depois da primeira jornada real, a página "Fiabilidade" mostra métricas das previsões registadas.

### MVP (fases 1–3) — feito a 2026-12-06
- [x] Ferramentas: uv, Python 3.13 (via uv), Git portátil e GitHub CLI em `C:\Users\pelle\.local`.
- [x] **Fase 1:** dados reais de 8 ligas × 5 épocas (football-data.co.uk) para a cache SQLite.
- [x] **Fase 2:** Dixon-Coles por partes + mercados (resultado, golos, resultado exato, combinações,
      HT/FT); backtesting em `reports/backtest.md`.
- [x] **Fase 3:** PWA publicada no GitHub Pages; workflow 3x/dia; alertas por *issue* testados;
      nova tentativa automática quando a publicação no Pages falha; app instalada no Android.

### API-Football (2026-12-07)
- [x] Chave **do próprio utilizador** no `.env` (inicialmente Pro, 7500 pedidos/dia; desde dezembro de
      2026 plano "Custom300", 300 000 pedidos/dia segundo o `/status`). A recolha gradual mantém os
      limites prudentes (`RESERVA` 1500, `MAX_POR_CORRIDA` 150).
- [x] `pipeline/fontes/apifootball.py`: calendário de −21 a +8 dias por liga (hora de Lisboa) e
      resultados recentes (intervalo + final), sem esperar pelo football-data.co.uk.
- [x] Nomes de equipas aprendidos automaticamente pelos jogos comuns (com correções manuais em
      `pipeline/equipas_manual.json` e proteção contra duas equipas mapeadas para o mesmo nome).
- [x] Localmente: 80 jogos em 7 dias, todas as equipas reconhecidas.
- Se a chave deixar de funcionar, a app continua com o `fixtures.csv` e mostra o aviso no estado.

### Fase 4 — publicada (2026-12-07)
- [x] `pipeline/avaliar.py`: compara cada previsão registada (congelada no início do jogo) com o
      resultado real; log loss, Brier, calibração, golos esperados vs reais, por parte e no total;
      comparação com as odds de fecho. Corre em cada atualização → `avaliacao.json`.
- [x] Página "Fiabilidade" mostra estas métricas e os últimos jogos avaliados.

### Fase 8 — publicada (2026-12-07)
- [x] Separador "Comparar odds" em cada jogo: escolhe a casa (Betclic, Betano, …) e o mercado, escreve
      as odds → probabilidade implícita sem margem, modelo, odd justa e valor esperado.
- [x] Guardadas só no telemóvel (IndexedDB), com a probabilidade do modelo no momento.
- [x] Página "Odds": histórico, ✔/✖/↺ com os resultados reais, lucro simulado de 1 € nas opções com
      valor positivo, exportar/importar ficheiro JSON, apagar.
- [x] Testado no browser (modo telemóvel): 18 688 verificações de mercados/resultados sem erros;
      guardar, histórico, exportar, importar e apagar a funcionar. Novo teste: todos os ficheiros que o
      service worker guarda existem no site.

### Dados extra da API-Football (plano aprovado a 2026-12-07)
- [x] Odds das casas (`pipeline/odds_api.py`, decisão 28): ~75 mercados por jogo, 33 casas na API
      (Betano incluída, Betclic não). Na app: "mercado X% · Betano odd" em cada cartão, tabela de
      referência em "Comparar odds", Betano pré-preenchida. Guardadas no registo → Fiabilidade compara
      modelo vs mercado onde não há odds de fecho. Primeira recolha local: 136 de 142 jogos com odds.
- [x] Cantos reais por parte nas europeias e na Saudita (decisão 30): 735 + 1056 jogos; a fração da
      própria competição é um pouco melhor do que a das 8 ligas → usada (continua estimativa*).
- [x] Remates, remates à baliza e cartões nas europeias e na Saudita (decisão 31): as três melhores
      do que a média nos três mercados, nas duas → ligadas (nos cartões o ganho é pequeno).
- [x] Corrigida a regra dos `null` da API (por jogo, não por equipa): recuperados 341 jogos com
      cantos que a regra anterior deitava fora; uma resposta vazia já não apaga valores.
- [x] Marcadores dos clubes europeus de mais ligas nacionais (as que têm estatísticas de jogadores
      na API; decisão 29). Recolha gradual: completa ao fim de algumas atualizações.
- Não é possível: lesões na Liga Portugal/Conferência/Saudita (a API devolve 0 registos) e odds
  históricas (a API apaga-as depois do jogo → a avaliação começa agora).

### Página "Resultados" (pedido de 2026-12-08)
- [x] Resultados dos últimos 30 dias de todas as competições (intervalo e final; cantos reais onde há),
      com a previsão 1X2 publicada antes do jogo (do registo, nunca recalculada) e, ao tocar, as
      partes, os golos esperados, mais de 2,5, ambas marcam e cantos esperados vs reais. Filtro por
      competição; link no topo da app e na Fiabilidade (CLAUDE.md decisão 32).

### A seguir (ordem aprovada)
Fecho da fase 9 (7 dias sem intervenção, só tempo) → fase 7 fechada a 2026-12-07 (falta só ver a
avaliação contínua dos marcadores encher-se com as próximas jornadas) → cantos nas europeias/Saudita
ligados a 2026-12-07 (ver a autoavaliação dos cantos com os próximos jogos). Reavaliar os fatores de
contexto no fim da época 2026/27 (as últimas jornadas trazem os primeiros casos desta época).

### Chaves de API
- 2026-12-07: a primeira chave colada no `.env` era uma API-Football Pro **de outra pessoa**.
  Apagada, nunca usada nem enviada para o GitHub. A chave atual é do utilizador (confirmado por ele).
- football-data.org: sem chave (opcional; a API-Football cobre o mesmo).

### Como verificar
```powershell
cd C:\Users\pelle\Projetos\previsoes-futebol
.\atualizar.bat local
```
Abre http://localhost:8000 com as previsões reais.

### Limitações conhecidas
- O modelo é pior do que as odds de fecho (log loss 1X2 0,974 vs 0,951), como é normal num modelo só
  com dados públicos de resultados.
- Os parâmetros foram afinados nas mesmas épocas do relatório (ligeiro otimismo).
- Cantos nas europeias: o total esperado fica ~0,2 acima do real e os totais extremos (≥ 70%) estão
  sobre-confiantes (`reports/backtest_cantos_api.md`); por parte, só uma fração por competição
  (sem forças por parte de cada equipa; erro de calibração 0,03–0,04 nas europeias).
  Lesões na Liga Portugal/Conferência/Saudita: sem fonte
  gratuita (só castigos calculados; o resto à mão). Marcadores dos clubes europeus de campeonatos
  sem estatísticas de jogadores na API: indisponíveis.
- A lista de lesões da API para um jogo só aparece perto da data (atualizada 3x/dia).
- A app do Claude no Windows virtualiza o `AppData`: as ferramentas estão em `C:\Users\pelle\.local` e `C:\Users\pelle\.uv`.
- clubelo.com sem resposta (2026-12-06).
- Fatores de contexto: o calendário não tem taças nacionais nem jogos de seleções; as vagas
  europeias/descida da tabela são aproximadas (mudam de época para época).
