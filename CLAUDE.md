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
uv run python -m pipeline.backtest_europa # backtesting das europeias (--grelha para afinar)
uv run python -m pipeline.backtest_cantos # backtesting dos cantos (--grelha; --partes N pedidos por parte)
uv run python -m pipeline.backtest_cantos_api # cantos na Saudita e nas europeias (--pedir: pede os que faltam)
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
  avaliar.py       autoavaliação das previsões registadas (fase 4) + dados da página Resultados
  europa.py        competições europeias (modelo entre ligas) e Liga Saudita, só API-Football
  backtest_europa.py  backtesting das europeias → reports/backtest_europa.md/.json
  cantos.py        modelo de cantos (jogo + divisão por parte) e cantos por parte da API-Football
  backtest_cantos.py  backtesting dos cantos → reports/backtest_cantos.md/.json
  backtest_cantos_api.py  cantos na Saudita e nas europeias → reports/backtest_cantos_api.md/.json
  jogadores.py     estatísticas de jogadores, planteis, lesões e castigos (recolha gradual, quota)
  marcadores.py    golos esperados de cada jogador e mercados de marcadores
  equipas.py       correspondência automática de nomes entre fontes (por jogos comuns)
  modelo.py        Dixon-Coles por partes (1.ª e 2.ª parte) com decaimento temporal
  mercados.py      matrizes de resultados → todos os mercados
  prever.py        JSON de cada jogo
  registo.py       registo imutável da última previsão antes de cada jogo
  atualizar.py     orquestração completa
  backtest.py      backtesting semana a semana + relatório
  icones.py        gera os ícones PNG
web/               PWA (HTML/CSS/JS sem frameworks, service worker); odds.js = fase 8; marcadores.js = fase 7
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
   utilizador; plano "Custom300" desde dezembro de 2026, 300 000 pedidos/dia — confirmar sempre com
   `/status`, que não gasta quota). Sem chave, cai para o `fixtures.csv`; o football-data.org fica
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
    em JSON para cópia de segurança. Nada de recolha automática nos sites das casas de apostas (regra
    do SPEC); as odds de referência vêm da API-Football (decisão 28), nunca de scraping.
14. **Competições europeias — força por liga estimada pelos próprios dados** (em vez de Elo do
    clubelo.com, que não respondia, ou de coeficientes UEFA, que medem 5 épocas e não a força atual):
    um único Dixon-Coles por partes com ~900 equipas e ~22 000 jogos: 3 épocas de jogos europeus +
    2 épocas dos campeonatos nacionais de todas as equipas das provas desta época (55 ligas,
    descobertas sozinhas via `/leagues?team=`). Cada liga tem força de ataque e defesa própria
    (pouco penalizada) e cada equipa é um desvio penalizado em relação à sua liga. Sem a força por
    liga, a penalização puxava as ligas fracas para a média geral. Backtesting 2025/26, fase de liga
    e eliminatórias (531 jogos): log loss 1X2 0,945 vs 1,005 sem força por liga. `esticar=1.0` aqui
    (1.1–1.3 pior). Finais em campo neutro. Mercados sempre aos 90 minutos (sem prolongamento).
    Sem odds de fecho gratuitas para estas provas.
16. **Cantos (fase 6, `pipeline/cantos.py`):** jogo completo com forças de cantos a favor/contra por
    equipa (dados reais do football-data.co.uk, 5 épocas) e binomial negativa (os cantos variam mais do
    que um Poisson; melhor no backtesting). `reg=20` (menos sobreconfiança no total). Por parte: a
    API-Football dá cantos reais por parte (`/fixtures/statistics?half=true`, 1 pedido por jogo; até 120
    novos por atualização, guardados na cache) → fração real dos cantos da casa/fora na 1.ª parte, por
    liga (todas as ligas juntas se a liga tiver < 30 jogos; sem dados → partes indisponíveis). Os
    mercados por parte são marcados como estimativa (não há forças por parte para cada equipa).
    Europeias e Saudita: sem cantos (não há dados gratuitos suficientes para treinar). Backtesting em
    `reports/backtest_cantos.md`; sem odds de cantos gratuitas, a referência é a média da liga.
15. **Liga Saudita:** modelo próprio com 5 épocas da API-Football (sem xG/remates, `peso_remates`
    não se aplica). Sem odds de fecho gratuitas.
17. **Marcadores (fase 7, `pipeline/marcadores.py` + `web/marcadores.js`):** os golos esperados de cada
    equipa por parte (modelo de golos) são repartidos pelos jogadores: peso = taxa por 90' (50% golos +
    50% remates à baliza × conversão da liga, encolhida para a média da posição com k = 10 jogos,
    `prior_minutos` 900 desde a decisão 26) ×
    quota de minutos (minutos / 90 × jogos da equipa). 3% dos golos são autogolos. Golos de cada
    jogador ~ Poisson → marcar (jogo/1.ª/2.ª parte), 2+ golos, 1.º marcador (com P(0-0) de cada parte
    do modelo, para 1.º marcador + autogolo + sem golos = 100%). Estatísticas da época de
    `/players?league=` (8 ligas + Saudita, ~28 páginas/liga, 3 dias de validade); clubes das europeias
    usam a sua liga nacional (se for uma destas 9). Plantel atual (`/players/squads`, 7 dias) exclui
    quem saiu. A app repete as contas no telemóvel (mesmo resultado que o Python, < 0,001 pp).
18. **Lesões e castigos:** lista oficial da API (`/injuries?league=`, 3 h) onde há cobertura (E0, SP1,
    I1, D1, F1, N1, T1, CL, EL): "Missing Fixture" = fora (0%, redistribuído), "Questionable" =
    dúvida (conta). Sem cobertura (P1, ECL, SAU): castigos calculados dos cartões de todos os jogos da
    época (`/fixtures?ids=`, 20 por pedido, guardados na tabela `eventos`): expulsão no último jogo →
    fora; P1: 5.º amarelo; ECL (UEFA): 3.º, 5.º, 7.º…; SAU: só expulsões (regras de amarelos por
    confirmar). Ausências marcadas à mão: IndexedDB (`ausencias`), por jogo, só mudam os marcadores.
    O **ajuste à força da equipa** quando falta um jogador importante está ligado desde a decisão 26.
19. **Quota da API-Football:** recolhas graduais (jogadores, planteis, lesões, cartões) só gastam
    quando restam mais de 1500 pedidos no dia (`/status`, que não conta) e no máximo 150 por
    atualização (60% para páginas de jogadores, o resto para planteis/lesões/cartões). `PF_POUPAR=1`
    no PC = zero pedidos destes.
20. **Fatores de contexto (fase 9, `pipeline/fatores.py`):** pedido do utilizador (fator casa, pressão
    da tabela, cansaço/rotação). Regra: um fator só altera as probabilidades se melhorar o log loss do
    1X2 na época de fora sem piorar o mais/menos 2,5 (validação cruzada por época sobre as previsões
    semanais do modelo, 9075 jogos, `python -m pipeline.backtest_fatores`; efeitos θ/δ por
    verosimilhança de Poisson penalizada nos golos de cada parte). Entram: **luta pela permanência**
    e **sem objetivos** (`config.FATORES`). Ficam só como informação (pioraram): descanso ≤ 3,5 dias,
    jogo europeu nos 4 dias antes/depois, luta pelo título/Europa, fator casa próprio de cada equipa
    (sobreajusta: o fator casa médio por liga e por parte já está no modelo de golos). Ajuste total
    por equipa limitado a ±0,15 em log. O calendário não tem taças nacionais nem seleções. A tabela
    usa vagas aproximadas (`CLASSIFICACAO`), que mudam de época para época. Separador "Contexto".
21. **Historial europeu (`pipeline/historial.py`):** épocas na fase principal da Liga dos Campeões nas
    últimas 10 (API-Football desde 2015, épocas passadas guardadas 30 dias) ajustam os golos esperados
    nas europeias (`config.HISTORIAL`; 1X2 0,9468 → 0,9438). Oitavos+ e "qualquer prova europeia"
    testados e mais fracos. Só se aplica se as 10 épocas estiverem completas na fonte.
22. **5 épocas de jogos europeus** (em vez de 3, decisão 14): melhor no backtesting 2025/26 e igual ao
    horizonte dos coeficientes UEFA. A força de cada liga (ranking) aparece no separador Contexto.
23. **Remates, remates à baliza e cartões (P3, `pipeline/estatisticas.py`):** mesmo modelo dos cantos
    (`reg=20`, grelha 5/10/20/50), jogo completo, 8 ligas (fd.co.uk; europeias/Saudita: decisão 31). Cartões = amarelos +
    vermelhos. Sem odds gratuitas: referência = média da liga (`reports/backtest_estatisticas.md`).
24. **Auto-recalibração (`pipeline/recalibrar.py`):** depois de cada avaliação, se ≥ 150 jogos e a
    calibração piorar (erro > 0,05 ou log loss 1X2 > 1,03), testa `esticar`/`xi` nos últimos 120 dias;
    só muda com melhoria ≥ 0,002 e sem piorar a época anterior; no máximo a cada 14 dias. Registo em
    `estado/parametros.json` + `estado/recalibracoes.json` (CHANGELOG automático, página Fiabilidade).
25. **Teste de alertas:** `PF_SIMULAR_FALHA=<parte do endereço>` (input `simular_falha` do workflow)
    faz essa fonte "falhar" sem cópia → issue de alerta; a corrida normal seguinte fecha-a.
26. **Backtesting dos marcadores (`python -m pipeline.backtest_marcadores`, `reports/backtest_marcadores.md`):**
    8 ligas, 2024/25–2026/27, golos/minutos/remates/posição de cada jogador por jogo (`/fixtures?ids=`,
    campo `jogadores` dos eventos, guardado na tabela `eventos`, nunca a resposta bruta). Semana a
    semana, só com dados anteriores; golos esperados de `cache/bases_fatores.pkl` (5654 jogos, 289 mil
    previsões jogador-jogo). Conclusões:
    (a) o modelo bate a referência "só minutos" (log loss 0,165 vs 0,185); (b) **"se jogar"**
    = 1 − e^(−λ/presença) está muito bem calibrado (8,2% previsto vs 8,2% real) → coluna própria
    na app, porque as casas anulam "marca a qualquer momento" se o jogador não jogar; (c) `prior_minutos`
    450 → 900 (escolhido em 2024/25, confirmado nas outras); (d) **ajuste à força da equipa** pelas
    ausências conhecidas (lista da API / castigos calculados): golos esperados × e^(β·x), x = Σ pesos
    dos ausentes ÷ Σ pesos, β = −0,188, limite ±0,15 (`config.AUSENCIAS`; 1X2 0,98062 → 0,98000,
    melhor nas 3 épocas de fora e nas 8 ligas, mais/menos igual), só nas 8 ligas e só com
    lista oficial (as marcações à mão no telemóvel não mudam a força). "Sabendo quem jogou" e
    "acima do habitual da equipa" testados e piores no 1X2. Avaliação contínua: o registo guarda
    `id_ext` e `[id, λ1, λ2, presença]` por jogador; `avaliar.avaliar_marcadores` cruza com os golos
    de cada jogador (sem autogolos nem prolongamento) → `avaliacao.json` → página Fiabilidade.
27. **Cantos nas europeias e na Liga Saudita (`config.CANTOS_API_ATIVO`, `python -m
    pipeline.backtest_cantos_api`, `reports/backtest_cantos_api.md`):** cantos do jogo completo da
    API-Football (`/fixtures?ids=`, 20 jogos por pedido, só `(casa, fora)` na tabela `estat`). Mesmo
    modelo e parâmetros das 8 ligas (reg 20, xi 0,0019); nas europeias com força de cantos por liga
    nacional (`grupos`, como os golos) e treino com os campeonatos nacionais das equipas. Backtesting
    semanal: Saudita 695 jogos, europeias 1059 — melhor do que só a média nos 4 mercados; a força
    por liga ganha muito na equipa com mais cantos e nos cantos da casa, empata nos totais. Grelha
    reg 10/40, reg_grupo 5, xi 0,004: só ruído. Por parte: ver decisão 30.
    **A API usa `null` para 0 e para "sem estatísticas"**: decide-se por jogo e por estatística
    (`af.estat_jogo`): `null` = 0 se a outra equipa tiver valor nessa estatística ou se houver posse ou
    remates; senão indisponível. (A primeira regra, por equipa e só com posse/remates, deitava fora
    jogos com cantos 1-7 sem posse: 341 jogos; os `null` guardados antes de
    `cantos.CORRECAO_COBERTURA` são pedidos de novo uma vez, e os 0-0 antes de `CORRECAO_NULOS` também.)
    Uma resposta sem estatísticas nunca apaga valores obtidos com a regra atual. Recolha por atualização: `cantos.limite_lotes` (até `MAX_LOTES` 600, sem
    baixar a quota abaixo da `RESERVA` 1500; 130 se o `/status` falhar; 0 com `PF_POUPAR=1`). Equipa
    com < 5 jogos (ponderados) com cantos → "indisponível para este jogo" (`cantos_info.sem_dados`).
28. **Odds das casas pela API-Football (`pipeline/odds_api.py`):** `/odds?fixture=` (1 pedido por jogo,
    só existe 1–14 dias antes do jogo e é apagado depois → não há odds históricas). Reaproveita a
    leitura se tiver < 2 h (tabela `odds` da cache); zero pedidos com `PF_POUPAR=1`, sem chave, ou se
    a quota ficar abaixo de 1500. Cada mercado é traduzido para as opções da app (ids das apostas em
    `SIMPLES`/`LINHAS`; só linhas x.5) e resumido: **probabilidade do mercado** = média das casas com o
    mercado completo, cada uma sem margem (normalização proporcional; soma 2 na dupla hipótese),
    melhor odd e odd da Betano. Publicado só este resumo (nunca a resposta bruta). Só para comparar:
    **não entra no modelo** (decisão 5). Na app: linha "mercado X% · Betano odd" em cada cartão,
    tabela de referência em "Comparar odds" quando não há odds de fecho, e a Betano vem pré-preenchida
    (a confirmar na app da casa; a Betclic não está na API). O registo guarda `mercado` (última
    leitura antes do jogo) → Fiabilidade compara com o modelo onde não há odds de fecho do
    football-data.co.uk ("Log loss mercado†"). A hora mostrada é a da atualização das odds na API.
29. **Marcadores dos clubes europeus de outros campeonatos (`jogadores.Contexto.adicionar_ligas`):**
    além das 9 ligas, os campeonatos nacionais dos clubes europeus desta época (`europa.dados_europa`,
    `ligas_info`) que têm estatísticas de jogadores na API (`/leagues?season=`, `coverage.players`).
    Mesmo método (decisão 17) com as taxas de cada campeonato; uma liga só entra com todas as páginas;
    as 9 ligas têm prioridade. Recolha gradual: `MAX_POR_CORRIDA` 150 → 600 (plano atual: 300 000
    pedidos/dia, 1 200/minuto). O backtesting dos marcadores (decisão 26) é das 8 ligas; nestes
    campeonatos a avaliação é a contínua (Fiabilidade).
30. **Cantos por parte nas europeias e na Saudita com a fração da própria competição
    (`cantos.definir_partes`, `python -m pipeline.backtest_cantos_api --partes N`):** cantos reais por
    parte (`/fixtures/statistics?half=true`, 1 pedido por jogo, só jogos com cantos do jogo completo):
    Saudita 3 épocas, europeias (CL+LE+LC juntas, frações quase iguais) 2 épocas. Fração da 1.ª parte:
    Saudita 48,3% casa / 47,4% fora, europeias 47,7% / 46,4% (8 ligas: 45,4% / 46,7%). Backtesting
    semanal (fração só com jogos anteriores; < 30 → a das 8 ligas): soma do log loss dos 6 mercados por
    parte −0,009 (Saudita, 695 jogos) e −0,010 (europeias, 964; 4 de 6 melhores) → usa-se a própria.
    Continua estimativa* (não há forças por parte por equipa). Com < 30 jogos, a de todas as
    competições (`partes_proprias` = false, dito na app). Recolha: `cantos.limite_partes` (até 800 por
    atualização, sem baixar a quota da reserva; 40 se o `/status` falhar).
31. **Remates, remates à baliza e cartões nas europeias e na Saudita (`config.ESTAT_API`, `python -m
    pipeline.backtest_estatisticas_api`, `reports/backtest_estatisticas_api.md`):** do mesmo pedido
    dos cantos (`/fixtures?ids=`, tabela `extra` da cache, `cantos.recolher_estat`); cartões =
    amarelos + vermelhos. Mesmo modelo das 8 ligas (decisão 23), nas europeias com força por liga
    nacional (`grupos`). Regra para ligar: melhor do que só a média nos três mercados (equipa com mais,
    total, casa). Log loss modelo / só média — Saudita (695): remates 0,686/0,843, 0,696/0,699,
    0,596/0,697; à baliza 0,805/0,973, 0,686/0,694, 0,591/0,697; cartões 1,050/1,068, 0,678/0,683,
    0,655/0,659. Europeias (~1050): remates 0,797/0,940, 0,665/0,687, 0,598/0,679; à baliza
    0,766/0,910, 0,662/0,692, 0,607/0,693; cartões 1,031/1,041, 0,674/0,682, 0,671/0,687 → as três
    ligadas nas duas. Remates à baliza esperados ~4% abaixo do real. Sem odds gratuitas destes
    mercados. Equipa com < 5 jogos (ponderados) com a estatística → indisponível nesse jogo.
32. **Página "Resultados" (`avaliar.resultados_recentes` → `dados/resultados_recentes.json`):** os
    resultados dos últimos 30 dias de todas as competições (intervalo, final, cantos reais), cada um
    com a previsão que estava no registo antes do início (1X2 por parte, golos esperados, mais de 2,5,
    ambas marcam, cantos esperados). **Nunca se recalcula uma previsão depois do jogo:** sem registo
    (o registo começa nos jogos de 7 de dezembro de 2026), o jogo aparece só com o resultado. O
    "mais provável aconteceu" é só um resumo; as métricas a sério continuam na Fiabilidade.

## Tabela de cobertura (atualizar sempre)
"API-F" = API-Football (id da liga entre parênteses). Recentes = resultados dos últimos 21 dias.
| Competição | Resultados + intervalo | Calendário 7 dias | xG equipa | Cantos | Odds fecho (todas: odds antes do jogo API-F) | Lesões | Jogadores |
|---|---|---|---|---|---|---|---|
| Liga Portugal (P1) | fd.co.uk ✅ + API-F recentes | API-F (94) ✅ / fixtures.csv | 26/27 ✅ | jogo ✅; partes: amostra real API-F | ✅ | ❌ (castigos calculados dos cartões) | API-F |
| Premier League (E0) | ✅ + API-F | API-F (39) ✅ | 26/27 ✅ | jogo ✅ | ✅ | API-F | API-F |
| La Liga (SP1) | ✅ + API-F | API-F (140) ✅ | 26/27 | jogo ✅ | ✅ | API-F | API-F |
| Serie A (I1) | ✅ + API-F | API-F (135) ✅ | 26/27 | jogo ✅ | ✅ | API-F | API-F |
| Bundesliga (D1) | ✅ + API-F | API-F (78) ✅ | 26/27 | jogo ✅ | ✅ | API-F | API-F |
| Ligue 1 (F1) | ✅ + API-F | API-F (61) ✅ | 26/27 | jogo ✅ | ✅ | API-F | API-F |
| Eredivisie (N1) | ✅ + API-F | API-F (88) ✅ | 26/27 ✅ | jogo ✅ | ✅ | API-F | API-F |
| Süper Lig (T1) | ✅ + API-F | API-F (203) ✅ | 26/27 ✅ | jogo ✅ | ✅ | API-F | API-F |
| Liga dos Campeões | API-F (2) ✅ 5 épocas | API-F ✅ | ❌ | jogo API-F ✅ (sem estatísticas em parte das pré-eliminatórias) | ❌ | API-F | da liga nacional (9 ligas + campeonatos com jogadores na API) |
| Liga Europa / Conferência | API-F (3 / 848) ✅ | API-F ✅ | ❌ | jogo API-F ✅ (idem) | ❌ | LE: API-F; LC: castigos dos cartões | idem |
| Ligas nacionais das equipas europeias (55) | API-F ✅ 2 épocas (só treino) | — | ❌ | API-F (só treino; ~2/3 dos jogos têm) | ❌ | — | — |
| Liga Saudita | API-F (307) ✅ 5 épocas | API-F ✅ | ❌ | jogo API-F ✅ | ❌ | ❌ (só expulsões) | API-F |

As competições só com API-Football ficam indisponíveis se a chave deixar de funcionar (aviso na app).

Cantos: jogo completo com dados reais (fd.co.uk) nas 8 ligas; por parte, cantos reais da API-Football
(`/fixtures/statistics?half=true`, 1 pedido por jogo, recolhidos aos poucos) só para medir a fração em
cada parte → mercados por parte assinalados como estimativa. Europeias e Saudita: jogo completo da
API-Football (decisão 27); por parte, a fração medida na própria competição (decisão 30, estimativa).

Remates, remates à baliza e cartões: jogo completo nas 8 ligas (fd.co.uk); nas europeias e na
Saudita, jogo completo da API-Football (decisão 31). Fatores de contexto: classificação e calendário nas 8 ligas (ajuste só pela
classificação); nas europeias, liga nacional, ranking de força das ligas e historial na Liga dos
Campeões (ajuste pelo historial); na Saudita, nenhum.
