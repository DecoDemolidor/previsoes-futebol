# PROGRESSO

## Fase atual: MVP (fases 1–3 juntas) — em curso
Objetivo: app instalada no Chrome do Android até quinta-feira, 10 de dezembro de 2026.

### Feito
- [x] Perguntas e plano aprovados (2026-12-06).
- [x] Ferramentas: uv, Python 3.13 (via uv), Git portátil e GitHub CLI em `C:\Users\pelle\.local`.
- [x] Estrutura do projeto, cache HTTP, fontes football-data.co.uk e football-data.org (código).
- [x] Modelo Dixon-Coles por partes + todos os mercados de resultado, golos, resultado exato e combinações.
- [x] Backtesting com relatório (código).
- [x] PWA: lista de jogos, página do jogo com quadro de golos esperados e separadores, estado do sistema, fiabilidade.
- [x] Workflow do GitHub Actions (3x/dia, testes, registo, publicação, alertas, manter agendamento ativo).

### Falta
- [ ] Correr o pipeline e o backtesting com dados reais; afinar parâmetros.
- [ ] Conta GitHub (utilizador), repositório público, GitHub Pages, secrets.
- [ ] Chaves football-data.org e API-Football (utilizador).
- [ ] Instalar a app no Android e confirmar uma atualização automática.

### Problemas conhecidos
- A app do Claude no Windows virtualiza o `AppData`: as ferramentas foram instaladas em `C:\Users\pelle\.local` e `C:\Users\pelle\.uv`.
- Internet do PC instável (downloads cortados); resolvido com downloads retomáveis.
- clubelo.com sem resposta (2026-12-06).
- Sem a chave do football-data.org, o calendário fica limitado ao `fixtures.csv` (só próximos dias).
- Süper Lig: calendário só pelo `fixtures.csv` (não está no plano gratuito do football-data.org).
