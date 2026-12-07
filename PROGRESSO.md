# PROGRESSO

## Fase atual: fase 8 publicada → a seguir, fase 5 (competições europeias)
App em uso: https://decodemolidor.github.io/previsoes-futebol/ (instalada no Chrome do Android a 2026-12-06).

### Pendentes que dependem do utilizador
- [ ] Enviar a chave da API-Football para os *secrets* do GitHub:
      `powershell -ExecutionPolicy Bypass -File C:\Users\pelle\Projetos\previsoes-futebol\definir-segredos.ps1`
      Sem isto, as atualizações no GitHub usam só o `fixtures.csv` (poucos dias de calendário).
      Confirmar com `gh secret list -R DecoDemolidor/previsoes-futebol`.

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
5 (Liga dos Campeões, Liga Europa, Conference e Liga Saudita pela API-Football) → 6 (cantos) →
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
