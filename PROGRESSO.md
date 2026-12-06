# PROGRESSO

## Fase atual: MVP (fases 1–3 juntas) — à espera da conta GitHub
Objetivo: app instalada no Chrome do Android até quinta-feira, 10 de dezembro de 2026.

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
- [ ] Utilizador: criar a conta GitHub `Deco-Demolidor`.
- [ ] Utilizador: chave do football-data.org no `.env` (calendário completo de 7 dias).
- [ ] Criar o repositório público, ativar o GitHub Pages, colocar os secrets, primeira execução.
- [ ] Utilizador: instalar a app no Chrome do Android.
- [ ] Confirmar uma atualização automática agendada.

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
