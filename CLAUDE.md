# CLAUDE.md — Previsões de futebol (PWA)

> Quando o utilizador disser "continua": ler o `SPEC.md` (cópia original em
> `C:\Users\pelle\OneDrive\Ambiente de Trabalho\SPEC.md`), este ficheiro e o `PROGRESSO.md`, e retomar.
> Falar sempre em português de Portugal, passo a passo, com comandos exatos.

## Resumo
App instalável (PWA) com previsões estatísticas para as ligas de futebol dos próximos 7 dias
(hoje + 7). Para cada mercado mostra a probabilidade do modelo e a odd justa (1/p). Um pipeline
em Python corre no GitHub Actions 3 vezes por dia, gera JSON estáticos e publica no GitHub Pages.

## Endereços
- App: https://decodemolidor.github.io/previsoes-futebol/
- Repositório (público): https://github.com/DecoDemolidor/previsoes-futebol (conta GitHub `DecoDemolidor`)
- Commits com o email privado `365744535+DecoDemolidor@users.noreply.github.com`.
- GitHub CLI: login guardado em `C:\Users\pelle\.config\gh` → definir sempre
  `$env:GH_CONFIG_DIR = "C:\Users\pelle\.config\gh"` antes de usar o `gh`.

## Como correr (Windows / PowerShell)
Ferramentas instaladas em pastas reais do utilizador (a app do Claude virtualiza o `AppData`):
- uv: `C:\Users\pelle\.local\bin\uv.exe`; Pythons do uv: `C:\Users\pelle\.uv\python`
  (definir `UV_PYTHON_INSTALL_DIR=C:\Users\pelle\.uv\python` e `UV_CACHE_DIR=C:\Users\pelle\.uv\cache`)
- Git portátil: `C:\Users\pelle\.local\git\cmd`; GitHub CLI: `C:\Users\pelle\.local\gh\bin`

```powershell
uv sync                                   # instalar dependências (versões fixas no uv.lock)
uv run python -m pipeline.atualizar       # dados → treino → previsões → pasta site/
uv run pytest -q                          # testes (incluem verificação do site gerado)
uv run python -m pipeline.backtest        # backtesting → reports/backtest.md e .json
.\atualizar.bat                           # pede ao GitHub uma atualização agora
.\atualizar.bat local                     # corre tudo no PC e abre http://localhost:8000
```
Chaves de API: ficheiro `.env` (modelo em `.env.example`), nunca no repositório. No GitHub são
*secrets* `FOOTBALL_DATA_ORG_KEY` e `API_FOOTBALL_KEY`.

## Estrutura
```
pipeline/
  config.py        ligas, épocas (mudança automática a 1 de julho), parâmetros do modelo
  cache.py         cache SQLite de pedidos HTTP, novas tentativas, ritmo por servidor
  fontes/fdcouk.py football-data.co.uk (histórico, intervalo, xG, cantos, odds de fecho, fixtures.csv)
  fontes/apifootball.py API-Football (calendário 7 dias + resultados recentes; fonte principal)
  fontes/fdorg.py  football-data.org (opcional, igual mas sem Süper Lig)
  avaliar.py       autoavaliação das previsões registadas (fase 4)
  equipas.py       correspondência automática de nomes entre fontes (por jogos comuns)
  modelo.py        Dixon-Coles por partes (1.ª e 2.ª parte) com decaimento temporal
  mercados.py      matrizes de resultados → todos os mercados
  prever.py        JSON de cada jogo
  registo.py       registo imutável da última previsão antes de cada jogo
  atualizar.py     orquestração completa
  backtest.py      backtesting semana a semana + relatório
  icones.py        gera os ícones PNG
web/               PWA (HTML/CSS/JS sem frameworks, service worker); odds.js = fase 8
tests/             pytest
reports/           relatório de backtesting (publicado na página de fiabilidade)
.github/workflows/atualizar.yml   atualização 3x/dia + publicação + alertas
```
No GitHub: ramo `main` = código; ramo `dados` = registo de previsões e estado (montado em `estado/`
durante a execução). A cache HTTP vive no `actions/cache` (é reconstruível).

## Decisões e porquê
1. **Ordem das fases alterada (aprovada pelo utilizador):** MVP = fases 1–3 juntas com as 8 ligas
   do football-data.co.uk (mesma fonte, custo marginal quase nulo), para a app estar utilizável
   na primeira semana. Depois: fase 4, fase 8 (odds manuais, útil para quem aposta), 5, 6, 7, 9.
2. **Horizonte:** hoje + 7 dias (ex.: de domingo a domingo). 3 atualizações por dia.
3. **Fonte principal: football-data.co.uk** — gratuita, CSV, resultado ao intervalo, xG (só desde
   2026/27), cantos (só jogo completo), cartões, remates, odds de fecho. Atualiza ~2x por semana, por
   isso o calendário de 7 dias e os resultados recentes vêm da **API-Football** (chave Pro do próprio
   utilizador, 7500 pedidos/dia). Sem chave, cai para o `fixtures.csv`; o football-data.org fica
   como fonte opcional.
4. **Modelo por partes em vez de fração fixa:** dois modelos de Poisson (1.ª e 2.ª parte) com forças
   comuns e um desvio por equipa entre partes, encolhido por penalização L2 (`reg_parte`). O jogo é
   a convolução das duas partes → coerência parte+parte=jogo garantida por construção. Correção
   Dixon-Coles (ρ) estimada para cada parte. Pressuposto: as partes são independentes dado o
   modelo (verificado no backtesting).
5. **Modelo independente das odds:** nunca usa odds como entrada, para a comparação de "valor"
   ser honesta.
6. **Promovidas:** força inicial fixa (`prior_novo_*`); equipas sem dados recebem essa força e um
   aviso na app.
7. **Frontend sem frameworks:** sem Node nem compilação; menos peças para avariar; leve no telemóvel.
8. **Service worker "rede primeiro":** dados frescos quando há internet, cópia guardada offline.
9. **Registo pré-jogo:** um ficheiro por jogo, reescrito até à hora de início e depois congelado;
   o histórico Git do ramo `dados` prova a imutabilidade.
10. **Afinação (backtesting 2023/24–2025/26, 8117 jogos, 8 ligas):** `xi=0.0019`, `reg_forca=6`,
    `reg_parte=15`, `peso_remates=0.3` (o alvo do treino mistura 70% golos + 30% xG, ou remates à
    baliza × conversão da liga quando não há xG: menos ruído → melhor em todos os mercados),
    `esticar=1.2` (compensa o encolhimento das forças; antes, os favoritos ganhavam mais vezes do que o
    previsto). Resultado: log loss 1X2 0,9744 (odds de fecho: 0,9513); mais/menos 2,5: 0,6726 (fecho:
    0,6633). Atenção: os parâmetros foram escolhidos nas mesmas épocas do relatório (ligeiro otimismo);
    a avaliação honesta é a das previsões registadas (fase 4).
11. **clubelo.com** não respondeu nos testes de 2026-12-06; para as competições europeias o plano B
    é um Elo próprio calculado a partir dos resultados.
12. **Nomes de equipas entre fontes:** aprendidos pelos jogos terminados comuns (mesma data, intervalo
    e final) → `estado/equipas_aprendidas.json`; correções em `pipeline/equipas_manual.json`; nunca
    dois nomes externos para a mesma equipa (evita "Atletico Madrid" → "Real Madrid").
13. **Odds das casas (fase 8) só no telemóvel:** IndexedDB, sem servidor nem contas; exportar/importar
    em JSON para cópia de segurança. Nada de recolha automática nas casas de apostas (regra do SPEC).

## Tabela de cobertura (atualizar sempre)
| Competição | Resultados + intervalo | Calendário 7 dias | xG equipa | Cantos | Odds fecho | Lesões | Jogadores |
|---|---|---|---|---|---|---|---|
"API-F" = API-Football (id da liga entre parênteses). Recentes = resultados dos últimos 21 dias.
| Competição | Resultados + intervalo | Calendário 7 dias | xG equipa | Cantos | Odds fecho | Lesões | Jogadores |
|---|---|---|---|---|---|---|---|
| Liga Portugal (P1) | fd.co.uk ✅ + API-F recentes | API-F (94) ✅ / fixtures.csv | 26/27 ✅ | jogo ✅, partes ❌ | ✅ | API-F (fase 7) | API-F (fase 7) |
| Premier League (E0) | ✅ + API-F | API-F (39) ✅ | 26/27 ✅ | jogo ✅ | ✅ | API-F | API-F |
| La Liga (SP1) | ✅ + API-F | API-F (140) ✅ | 26/27 | jogo ✅ | ✅ | API-F | API-F |
| Serie A (I1) | ✅ + API-F | API-F (135) ✅ | 26/27 | jogo ✅ | ✅ | API-F | API-F |
| Bundesliga (D1) | ✅ + API-F | API-F (78) ✅ | 26/27 | jogo ✅ | ✅ | API-F | API-F |
| Ligue 1 (F1) | ✅ + API-F | API-F (61) ✅ | 26/27 | jogo ✅ | ✅ | API-F | API-F |
| Eredivisie (N1) | ✅ + API-F | API-F (88) ✅ | 26/27 ✅ | jogo ✅ | ✅ | API-F | API-F |
| Süper Lig (T1) | ✅ + API-F | API-F (203) ✅ | 26/27 ✅ | jogo ✅ | ✅ | API-F | API-F |
| Champions League | API-F (2) — fase 5 | API-F | ❌ | ❌ | ❌ | API-F | API-F |
| Liga Europa / Conference | API-F (3 / 848) — fase 5 | API-F | ❌ | ❌ | ❌ | API-F | API-F |
| Liga Saudita | API-F (307) — fase 5 | API-F | ❌ | ❌ | ❌ | API-F | API-F |

Cantos por parte: nenhuma fonte gratuita encontrada → serão estimativas assinaladas (fase 6).
