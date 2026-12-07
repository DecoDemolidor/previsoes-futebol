# PROGRESSO

## Fase atual: MVP (fases 1–3 juntas) — app publicada, à espera da instalação no Android
Objetivo: app instalada no Chrome do Android até quinta-feira, 10 de dezembro de 2026.

### Publicação (2026-12-06, noite)
- [x] Repositório público https://github.com/DecoDemolidor/previsoes-futebol
- [x] GitHub Pages ativo: https://decodemolidor.github.io/previsoes-futebol/
- [x] Workflow a correr no GitHub (dados → treino → testes → registo no ramo `dados` → publicação).
- [x] Alertas testados a sério: uma falha criou uma *issue*, que se fechou sozinha na execução seguinte.
- [x] Nova tentativa automática quando a publicação no Pages falha (aconteceu e funcionou).
- [ ] Primeira execução **agendada** (07:00 UTC de 2026-12-07) — confirmar.

### Feito (2026-12-06)
- [x] Perguntas e plano aprovados.
- [x] Ferramentas: uv, Python 3.13 (via uv), Git portátil e GitHub CLI em `C:\Users\pelle\.local`.
- [x] **Fase 1:** recolha de dados reais de 8 ligas × 5 épocas (football-data.co.uk) para a cache
      SQLite; `uv run python -m pipeline.atualizar` corre em ~50 s. Testes passam.
- [x] **Fase 2:** modelo Dixon-Coles por partes + mercados de resultado, golos, resultado exato,
      combinações, HT/FT; backtesting (`reports/backtest.md`) com log loss, Brier e calibração vs odds de
      fecho; 35 testes de coerência passam.
- [x] **Fase 3 (parte local):** PWA a funcionar (lista, jogo, estado, fiabilidade), testada no browser
      em modo telemóvel; workflow do GitHub Actions escrito.

### Como verificar
```powershell
cd C:\Users\pelle\Projetos\previsoes-futebol
.\atualizar.bat local
```
Abre http://localhost:8000 com as previsões reais.

### Falta (MVP)
- [x] Conta GitHub (`DecoDemolidor`), repositório, Pages, primeira execução.
- [ ] Utilizador: chave do football-data.org no `.env` e como secret do GitHub (calendário de 7 dias).
- [ ] Utilizador: instalar a app no Chrome do Android.
- [ ] Confirmar uma atualização automática agendada.

### Fase 4 — código publicado (2026-12-07), à espera da primeira jornada real
- [x] `pipeline/avaliar.py`: compara cada previsão registada (congelada no início do jogo) com o
      resultado real (intervalo e final); log loss, Brier, calibração, golos esperados vs reais, por parte
      e no total; comparação com as odds de fecho. Corre em cada atualização → `avaliacao.json`.
- [x] Página "Fiabilidade" mostra estas métricas e os últimos jogos avaliados.
- [ ] Critério: depois de uma jornada real, métricas calculadas automaticamente. Sem a chave do
      football-data.org, os resultados só chegam quando o football-data.co.uk atualiza (~2x/semana).

### Chaves de API
- 2026-12-07: a chave colada no `.env` era uma API-Football **Pro de outra pessoa** (3597 pedidos
  gastos nesse dia por terceiros). Confirmado pelo utilizador que não é dele → apagada do `.env`, nunca
  usada nem enviada para o GitHub. Falta o utilizador criar as suas próprias contas gratuitas.

### Depois do MVP
Fase 4 (avaliação automática das previsões registadas) → fase 8 (odds manuais) → 5 (europeias) →
6 (cantos) → 7 (marcadores, lesões) → 9 (robustez).

### Limitações conhecidas
- O modelo é pior do que as odds de fecho (log loss 1X2 0,974 vs 0,951), como é normal num modelo só
  com dados públicos de resultados.
- Os parâmetros foram afinados nas mesmas épocas do relatório (ligeiro otimismo).
- Sem a chave do football-data.org, o calendário fica limitado ao `fixtures.csv` (só os próximos dias).
- Süper Lig: calendário só pelo `fixtures.csv` (não está no plano gratuito do football-data.org).
- Cantos, marcadores, ausências e odds manuais: ainda "indisponível" na app.
- A app do Claude no Windows virtualiza o `AppData`: as ferramentas estão em `C:\Users\pelle\.local` e `C:\Users\pelle\.uv`.
- clubelo.com sem resposta (2026-12-06).
