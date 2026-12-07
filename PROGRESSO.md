# PROGRESSO

## Fase atual: fase 6 publicada → a seguir, fase 7 (marcadores, lesões e castigos)
App em uso: https://decodemolidor.github.io/previsoes-futebol/ (instalada no Chrome do Android a 2026-12-06).
Chave da API-Football nos *secrets* do GitHub desde 2026-12-07 (80 jogos das 8 ligas confirmados online).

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

### Cantos nas europeias e na Liga Saudita — EM PAUSA (pedido do utilizador, 2026-12-07)
- Feito (desligado com `config.CANTOS_API_ATIVO = False`, sem pedidos nem publicação):
  recolha gradual de cantos por lotes de 20 jogos (`/fixtures?ids=`, ~130 pedidos por atualização,
  guardados na tabela `estat` da cache), modelo de cantos com força por liga (`ajustar_cantos(grupos=)`),
  ligação no `atualizar.py`, testes.
- Falta: ligar a flag, deixar a recolha correr 2–3 dias no GitHub (~1200 pedidos no total), backtesting
  da Liga Saudita e das europeias (em `backtest_cantos.py`), só depois publicar.
- Quota: 2026-12-07 a chave chegou a ~6000 dos 7500 pedidos diários (sobretudo backtests desta noite).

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
- [ ] Primeira execução **agendada** (07:00 UTC de 2026-12-07) com sucesso → fecha o critério da fase 3.
- [ ] Fase 4: depois da primeira jornada real, a página "Fiabilidade" mostra métricas das previsões registadas.

### MVP (fases 1–3) — feito a 2026-12-06
- [x] Ferramentas: uv, Python 3.13 (via uv), Git portátil e GitHub CLI em `C:\Users\pelle\.local`.
- [x] **Fase 1:** dados reais de 8 ligas × 5 épocas (football-data.co.uk) para a cache SQLite.
- [x] **Fase 2:** Dixon-Coles por partes + mercados (resultado, golos, resultado exato, combinações,
      HT/FT); backtesting em `reports/backtest.md`.
- [x] **Fase 3:** PWA publicada no GitHub Pages; workflow 3x/dia; alertas por *issue* testados;
      nova tentativa automática quando a publicação no Pages falha; app instalada no Android.

### API-Football (2026-12-07)
- [x] Chave Pro **do próprio utilizador** no `.env` (7500 pedidos/dia; usamos ~25 por atualização).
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

### A seguir (ordem aprovada)
7 (marcadores, lesões e castigos, pela API-Football) → 9 (robustez, mudança de época, recalibração).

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
- Cantos, marcadores e ausências: ainda "indisponível" na app.
- A app do Claude no Windows virtualiza o `AppData`: as ferramentas estão em `C:\Users\pelle\.local` e `C:\Users\pelle\.uv`.
- clubelo.com sem resposta (2026-12-06).
