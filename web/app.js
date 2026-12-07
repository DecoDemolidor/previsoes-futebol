"use strict";
/* Previsões Futebol — app (sem frameworks). Lê os JSON estáticos gerados pelo pipeline. */

const app = document.getElementById("app");
const FUSO = "Europe/Lisbon";
const LIMIARES = { alta: 0.70, muitoAlta: 0.85 };
const ESCOPOS = [["1p", "1.ª parte"], ["2p", "2.ª parte"], ["jogo", "Jogo"]];
const TABS = [["resultado", "Resultado"], ["golos", "Golos"], ["exato", "Resultado exato"],
  ["combinacoes", "Combinações"], ["marcadores", "Marcadores"], ["cantos", "Cantos"],
  ["ausencias", "Ausências"], ["odds", "Comparar odds"]];
const ui = { liga: localStorage.getItem("liga") || "todas", tab: "resultado", escopo: "jogo" };
let cacheJogos = null;

// ---------- formatação ----------
const nf = (d) => new Intl.NumberFormat("pt-PT", { minimumFractionDigits: d, maximumFractionDigits: d });
const fN = (x, d = 2) => (x == null || isNaN(x) ? "—" : nf(d).format(x));
const fPct = (p) => (p == null ? "—" : nf(1).format(p * 100) + "%");
const fOdd = (p) => (p > 0.0005 ? nf(2).format(1 / p) : "—");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const dataLonga = (iso) => {
  const s = new Date(iso).toLocaleDateString("pt-PT", { timeZone: FUSO, weekday: "long", day: "numeric", month: "long" });
  return s.charAt(0).toUpperCase() + s.slice(1);
};
const hora = (iso) => new Date(iso).toLocaleTimeString("pt-PT", { timeZone: FUSO, hour: "2-digit", minute: "2-digit" });
const dataHora = (iso) => new Date(iso).toLocaleString("pt-PT", { timeZone: FUSO, day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const classeProb = (p) => (p >= LIMIARES.muitoAlta ? "muito-alta" : p >= LIMIARES.alta ? "alta" : "");

async function getJSON(url) {
  const r = await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json();
}

// ---------- estado do sistema ----------
async function atualizarPill() {
  const pill = document.getElementById("estado-pill");
  try {
    const e = await getJSON("dados/estado.json");
    let est = e.estado;
    const horas = (Date.now() - new Date(e.atualizado_em)) / 3.6e6;
    if (est === "ok" && horas > 14) est = "desatualizado";
    pill.className = "pill " + est;
    pill.textContent = { ok: "● Tudo OK", desatualizado: "● Desatualizado", falha: "● Falha numa fonte" }[est] || est;
    return e;
  } catch {
    pill.className = "pill desatualizado";
    pill.textContent = "● Offline";
    return null;
  }
}

// ---------- lista de jogos ----------
async function vistaLista() {
  const d = cacheJogos || (cacheJogos = await getJSON("dados/jogos.json"));
  const ligasComJogos = [...new Set(d.jogos.map((j) => j.liga))].sort((a, b) => d.ligas[a].ordem - d.ligas[b].ordem);
  if (ui.liga !== "todas" && !ligasComJogos.includes(ui.liga)) ui.liga = "todas";
  const chips = [["todas", "Todas"], ...ligasComJogos.map((l) => [l, d.ligas[l].nome])]
    .map(([k, n]) => `<button class="chip ${ui.liga === k ? "ativo" : ""}" data-liga="${k}">${esc(n)}</button>`).join("");
  const jogos = d.jogos.filter((j) => ui.liga === "todas" || j.liga === ui.liga);
  let html = `<div class="chips">${chips}</div>`;
  if (!jogos.length) html += `<p class="vazio">Sem jogos nos próximos dias.</p>`;
  let diaAtual = "", ligaAtual = "";
  for (const j of jogos) {
    const dia = dataLonga(j.data);
    if (dia !== diaAtual) { html += `<div class="dia">${esc(dia)}</div>`; diaAtual = dia; ligaAtual = ""; }
    if (ui.liga === "todas" && j.liga !== ligaAtual) { html += `<div class="liga-tit">${esc(j.liga_nome)}</div>`; ligaAtual = j.liga; }
    const [p1, px, p2] = j.p1x2;
    const comecou = new Date(j.data) < new Date();
    html += `<a class="jogo" href="#/jogo/${encodeURIComponent(j.id)}">
      <div class="hora">${hora(j.data)}${comecou ? '<br><span class="peq">iniciado</span>' : ""}</div>
      <div class="equipas"><div>${esc(j.casa)}</div><div>${esc(j.fora)}</div>
        <div class="barra" title="1: ${fPct(p1)} · X: ${fPct(px)} · 2: ${fPct(p2)}">
          <span style="width:${p1 * 100}%"></span><span style="width:${px * 100}%"></span><span style="width:${p2 * 100}%"></span></div></div>
      <div class="xg"><b>${fN(j.esperados[0])} – ${fN(j.esperados[1])}</b><small>golos esperados</small></div></a>`;
  }
  html += `<p class="suave peq">Atualizado: ${dataHora(d.gerado_em)}. Barra: probabilidade de vitória da casa (azul), empate (cinzento) e vitória de fora (laranja).</p>`;
  app.innerHTML = html;
  app.querySelectorAll(".chip").forEach((b) => b.addEventListener("click", () => {
    ui.liga = b.dataset.liga; localStorage.setItem("liga", ui.liga); vistaLista();
  }));
}

// ---------- página do jogo ----------
function quadroEsperados(j) {
  const e = j.esperados;
  const c = j.cantos;
  const linha = (v) => `${fN(v[0], 1)} – ${fN(v[1], 1)}`;
  return `<table class="quadro"><thead><tr><th></th><th>1.ª parte</th><th>2.ª parte</th><th>Jogo</th></tr></thead><tbody>
    <tr><td>Golos esperados</td><td>${linha(e["1p"])}</td><td>${linha(e["2p"])}</td><td><b>${linha(e.jogo)}</b></td></tr>
    <tr><td>Cantos esperados</td>${c ? `<td>${linha(c["1p"])}<span class="est">*</span></td><td>${linha(c["2p"])}<span class="est">*</span></td><td><b>${linha(c.jogo)}</b></td>`
      : '<td colspan="3" class="suave">indisponível nesta versão</td>'}</tr></tbody></table>
    <p class="explica">Os golos esperados são a média de golos que o modelo prevê para cada equipa (casa – fora), em cada parte
    e no jogo completo. Ex.: 1,6 – 0,9 significa que, se este jogo se repetisse muitas vezes, a casa marcaria em média 1,6 golos.</p>`;
}

function cartaoMercado(m) {
  const ops = m.opcoes.map(([n, p]) => `<div class="op ${classeProb(p)}"><div class="n">${esc(n)}</div>
    <div class="p">${fPct(p)}</div><div class="o">odd justa ${fOdd(p)}</div></div>`).join("");
  return `<div class="mercado"><h3>${esc(m.nome)}${m.nota ? ` <span class="est">${esc(m.nota)}</span>` : ""}</h3><div class="opcoes">${ops}</div></div>`;
}

function seletorEscopo() {
  return `<div class="escopos">${ESCOPOS.map(([k, n]) => `<button data-escopo="${k}" class="${ui.escopo === k ? "ativo" : ""}">${n}</button>`).join("")}</div>`;
}

function conteudoTab(j) {
  const t = ui.tab;
  if (["resultado", "golos", "combinacoes"].includes(t)) {
    const ms = j.mercados.filter((m) => m.grupo === t && m.escopo === ui.escopo);
    return seletorEscopo() + (ms.length ? ms.map(cartaoMercado).join("") : `<p class="indisp">Sem mercados para esta parte.</p>`);
  }
  if (t === "exato") {
    const x = j.exato[ui.escopo];
    let h = `<table class="exato"><tr><th>${esc(j.casa)} ↓ / ${esc(j.fora)} →</th>${x.matriz[0].map((_, b) => `<th>${b}</th>`).join("")}</tr>`;
    const mx = Math.max(...x.matriz.flat());
    x.matriz.forEach((linha, a) => {
      h += `<tr><th>${a}</th>${linha.map((p, b) => {
        const alfa = Math.min(0.85, (p / mx) * 0.85);
        return `<td style="background:rgba(79,179,255,${alfa.toFixed(2)})" title="${a}-${b}">${fPct(p)}<br><span class="suave">${fOdd(p)}</span></td>`;
      }).join("")}</tr>`;
    });
    h += `</table><p class="suave peq">Cada célula: probabilidade e odd justa. Outros resultados: ${fPct(x.outros)}.</p>`;
    return seletorEscopo() + `<div class="mercado">${h}</div>`;
  }
  if (t === "odds") return conteudoOdds(j);
  const fase = { marcadores: "fase 7", cantos: "fase 6", ausencias: "fase 7" }[t];
  return `<p class="indisp">Indisponível nesta versão (chega na ${fase}).</p>`;
}

function conteudoOdds(j) {
  const r = j.odds_ref;
  let h = "";
  if (r && r.media_1) {
    const inv = [1 / r.media_1, 1 / r.media_x, 1 / r.media_2];
    const s = inv.reduce((a, b) => a + b, 0);
    const mod = j.mercados.find((m) => m.id === "1x2" && m.escopo === "jogo").opcoes;
    h += `<div class="mercado"><h3>1X2 — odds de referência</h3><table class="ref"><tr><th></th><th>Odd média</th><th>Odd máx.</th><th>Prob. mercado*</th><th>Modelo</th><th>Diferença</th></tr>`;
    ["1", "X", "2"].forEach((k, i) => {
      const pm = inv[i] / s, pmod = mod[i][1], d = pmod - pm;
      const mx = [r.max_1, r.max_x, r.max_2][i];
      h += `<tr><td>${k}</td><td>${fN([r.media_1, r.media_x, r.media_2][i])}</td><td>${fN(mx)}</td><td>${fPct(pm)}</td><td>${fPct(pmod)}</td>
        <td class="${d > 0 ? "pos" : "neg"}">${d > 0 ? "+" : ""}${nf(1).format(d * 100)} pp</td></tr>`;
    });
    h += `</table>`;
    if (r.media_over25 && r.media_under25) {
      const io = 1 / r.media_over25, iu = 1 / r.media_under25, ss = io + iu;
      const po = j.mercados.find((m) => m.id === "ou2.5" && m.escopo === "jogo").opcoes[0][1];
      h += `<table class="ref" style="margin-top:8px"><tr><th></th><th>Odd média</th><th>Prob. mercado*</th><th>Modelo</th></tr>
        <tr><td>Mais 2,5</td><td>${fN(r.media_over25)}</td><td>${fPct(io / ss)}</td><td>${fPct(po)}</td></tr>
        <tr><td>Menos 2,5</td><td>${fN(r.media_under25)}</td><td>${fPct(iu / ss)}</td><td>${fPct(1 - po)}</td></tr></table>`;
    }
    h += `<p class="suave peq">* Probabilidade implícita na odd média, sem a margem da casa. Fonte: ${esc(r.fonte)}.
      Uma diferença positiva NÃO garante valor: o mercado costuma ser mais preciso do que qualquer modelo público.</p></div>`;
  } else {
    h += `<p class="indisp">Sem odds de referência para este jogo (o football-data.co.uk só as publica perto da jornada).</p>`;
  }
  h += `<p class="indisp">Introduzir as tuas odds da Betclic/Betano: chega numa próxima fase.</p>`;
  return h;
}

async function vistaJogo(id) {
  const j = await getJSON(`dados/jogo/${encodeURIComponent(id)}.json`);
  const render = () => {
    const avisos = j.avisos?.length ? `<div class="alertas">${j.avisos.map(esc).join("<br>")}</div>` : "";
    app.innerHTML = `<a class="voltar" href="#/">‹ Jogos</a>
      <div class="cab"><div class="meta">${esc(j.liga_nome)}${j.jornada ? ` · Jornada ${j.jornada}` : ""}</div>
      <div class="eq">${esc(j.casa)} – ${esc(j.fora)}</div><div class="meta">${dataLonga(j.data)}, ${hora(j.data)}</div></div>
      ${quadroEsperados(j)}${avisos}
      <div class="tabs">${TABS.map(([k, n]) => `<button class="tab ${ui.tab === k ? "ativo" : ""}" data-tab="${k}">${n}</button>`).join("")}</div>
      <div id="conteudo">${conteudoTab(j)}</div>
      <p class="suave peq">Probabilidades do modelo e odd justa (= 1 / probabilidade, sem margem). Fundo verde: probabilidade ≥ ${LIMIARES.alta * 100}%;
      verde forte: ≥ ${LIMIARES.muitoAlta * 100}%. Modelo ${esc(j.modelo.versao)}, treinado com ${j.modelo.jogos_treino} jogos até ${esc(j.modelo.treinado_ate)}.</p>`;
    app.querySelectorAll(".tab").forEach((b) => b.addEventListener("click", () => { ui.tab = b.dataset.tab; render(); }));
    app.querySelectorAll("[data-escopo]").forEach((b) => b.addEventListener("click", () => { ui.escopo = b.dataset.escopo; render(); }));
  };
  render();
}

// ---------- estado ----------
async function vistaEstado() {
  const e = await atualizarPill();
  if (!e) { app.innerHTML = `<p class="vazio">Sem ligação. A app mostra os últimos dados guardados.</p>`; return; }
  const horas = (Date.now() - new Date(e.atualizado_em)) / 3.6e6;
  let h = `<h1>Estado do sistema</h1><p>Última atualização: <b>${dataHora(e.atualizado_em)}</b> (há ${fN(horas, 1)} h).</p>`;
  if (horas > 14) h += `<div class="alertas">Os dados têm mais de 14 horas: a atualização automática pode ter falhado.</div>`;
  if (e.problemas.length) h += `<div class="alertas"><b>Problemas:</b><br>${e.problemas.map(esc).join("<br>")}</div>`;
  if (e.avisos.length) h += `<div class="alertas">${e.avisos.map(esc).join("<br>")}</div>`;
  h += `<h2>Fontes de dados</h2>`;
  for (const [n, f] of Object.entries(e.fontes)) {
    h += `<div class="estado-fonte"><b class="${f.ok ? "pos" : "neg"}">${f.ok ? "✔" : "✖"}</b> ${esc(n)}
      ${f.desatualizado ? ' <span class="est">(a usar cópia guardada — pode estar desatualizada)</span>' : ""}
      ${f.mensagem ? `<div class="suave peq">${esc(f.mensagem)}</div>` : ""}</div>`;
  }
  h += `<h2>Modelos</h2><table class="metricas"><tr><th>Liga</th><th>Treinado até</th><th>Jogos</th></tr>`;
  for (const [l, m] of Object.entries(e.modelos)) h += `<tr><td>${esc(l)}</td><td>${esc(m.treinado_ate)}</td><td>${m.jogos}</td></tr>`;
  h += `</table><p class="suave peq">Previsões registadas nesta atualização: ${e.registo.novo} novas, ${e.registo.atualizado} atualizadas.</p>`;
  app.innerHTML = h;
}

// ---------- fiabilidade ----------
const NOMES_M = { "1x2_jogo": "1X2 — jogo", "1x2_1p": "1X2 — 1.ª parte", "1x2_2p": "1X2 — 2.ª parte", "ou2.5_jogo": "Mais/menos 2,5 — jogo",
  "ou1.5_jogo": "Mais/menos 1,5 — jogo", "ou3.5_jogo": "Mais/menos 3,5 — jogo", "ou0.5_1p": "Mais/menos 0,5 — 1.ª parte", "ou1.5_1p": "Mais/menos 1,5 — 1.ª parte",
  "ou0.5_2p": "Mais/menos 0,5 — 2.ª parte", "ou1.5_2p": "Mais/menos 1,5 — 2.ª parte", "btts_jogo": "Ambas marcam — jogo", "btts_1p": "Ambas marcam — 1.ª parte", "btts_2p": "Ambas marcam — 2.ª parte" };

async function vistaFiabilidade() {
  let h = `<h1>Fiabilidade do modelo</h1>`;
  try {
    const a = await getJSON("dados/avaliacao.json");
    if (!a.n_jogos) throw new Error("sem jogos");
    const acertos = a.jogos.filter((j) => j.acertou_1x2).length;
    h += `<h2>Previsões registadas vs jogos reais</h2>
      <p class="suave peq">Previsões guardadas antes do início de cada jogo e nunca alteradas depois. ${a.n_jogos} jogos avaliados
      ${a.pendentes ? `(${a.pendentes} à espera do resultado)` : ""}. Calculado automaticamente em ${dataHora(a.gerado_em)}.</p>`
      + tabelaMetricas(a.mercados) + golosEsperados(a.golos_esperados)
      + `<h2>Últimos jogos avaliados</h2><p class="suave peq">O resultado mais provável no 1X2 aconteceu em ${acertos} de ${a.jogos.length}.
        "Prob. do resultado": a probabilidade que o modelo deu ao que aconteceu.</p>
      <table class="metricas"><tr><th>Jogo</th><th>Int.</th><th>Final</th><th>Esperado</th><th>Prob. do resultado</th></tr>`
      + a.jogos.map((j) => `<tr><td>${esc(j.casa)} – ${esc(j.fora)}<div class="suave peq">${dataHora(j.data)}</div></td>
        <td>${j.intervalo.join("-")}</td><td><b>${j.final.join("-")}</b></td><td>${fN(j.esperados[0], 1)}–${fN(j.esperados[1], 1)}</td>
        <td class="${j.acertou_1x2 ? "pos" : ""}">${fPct(j.p_resultado_real)}</td></tr>`).join("") + `</table>`;
  } catch {
    h += `<p class="indisp">Ainda não há jogos avaliados: as métricas com previsões registadas antes de cada jogo aparecem depois da primeira jornada.</p>`;
  }
  try {
    const b = await getJSON("dados/backtest.json");
    h += `<h2>Backtesting (épocas ${esc(b.epocas.join(", "))})</h2>
      <p class="suave peq">Para cada semana dessas épocas, o modelo foi treinado só com jogos anteriores. Log loss e Brier: quanto mais baixo, melhor.
      "Odds fecho": as mesmas métricas para as probabilidades das odds de fecho (sem margem), nos mesmos jogos.</p>`
      + tabelaMetricas(b.mercados) + golosEsperados(b.golos_esperados) + calibracao(b.mercados["1x2_jogo"].calibracao);
  } catch {
    h += `<p class="indisp">Relatório de backtesting indisponível.</p>`;
  }
  app.innerHTML = h;
}

function tabelaMetricas(ms) {
  let h = `<table class="metricas"><tr><th>Mercado</th><th>Jogos</th><th>Log loss</th><th>Brier</th><th>Erro calib.</th><th>Log loss odds fecho</th></tr>`;
  for (const [k, v] of Object.entries(ms)) {
    const of = v.odds_fecho, mm = v.modelo_mesmos_jogos;
    h += `<tr><td>${esc(NOMES_M[k] || k)}</td><td>${v.n}</td><td>${fN(v.log_loss, 3)}</td><td>${fN(v.brier, 3)}</td><td>${fN(v.erro_calibracao, 3)}</td>
      <td>${of ? `${fN(of.log_loss, 3)} <span class="suave">(modelo ${fN(mm.log_loss, 3)})</span>` : "—"}</td></tr>`;
  }
  return h + `</table>`;
}

function golosEsperados(g) {
  const n = { "1p": "1.ª parte", "2p": "2.ª parte", jogo: "Jogo" };
  let h = `<h2>Golos esperados vs reais (média por jogo)</h2><table class="metricas"><tr><th></th><th>Esperado</th><th>Real</th><th>Erro médio</th></tr>`;
  for (const [k, v] of Object.entries(g)) h += `<tr><td>${n[k]}</td><td>${fN(v.esperado_medio)}</td><td>${fN(v.real_medio)}</td><td>${fN(v.erro_medio_absoluto)}</td></tr>`;
  return h + `</table>`;
}

function calibracao(c) {
  let h = `<h2>Calibração (1X2, jogo)</h2><p class="suave peq">Quando o modelo diz X%, quantas vezes acontece? Num modelo bem calibrado, as duas colunas são parecidas.</p>
    <table class="metricas"><tr><th>Probabilidade prevista</th><th>Nº</th><th>Média prevista</th><th>Frequência real</th></tr>`;
  for (const x of c) h += `<tr><td>${x.intervalo}</td><td>${x.n}</td><td>${fPct(x.previsto)}</td><td>${fPct(x.observado)}</td></tr>`;
  return h + `</table>`;
}

// ---------- router ----------
async function router() {
  const h = location.hash || "#/";
  window.scrollTo(0, 0);
  try {
    if (h.startsWith("#/jogo/")) await vistaJogo(decodeURIComponent(h.slice(7)));
    else if (h === "#/estado") await vistaEstado();
    else if (h === "#/fiabilidade") await vistaFiabilidade();
    else await vistaLista();
  } catch (e) {
    app.innerHTML = `<p class="vazio">Não foi possível carregar os dados (${esc(e.message)}).<br>Se estiveres sem internet, abre a app uma vez com ligação.</p>`;
  }
}
window.addEventListener("hashchange", router);
atualizarPill();
router();

// Botão "Instalar app": o Chrome avisa quando a app pode ser instalada.
let pedidoInstalar = null;
const botaoInstalar = document.getElementById("instalar");
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  pedidoInstalar = e;
  botaoInstalar.hidden = false;
});
botaoInstalar.addEventListener("click", async () => {
  if (!pedidoInstalar) return;
  pedidoInstalar.prompt();
  await pedidoInstalar.userChoice;
  pedidoInstalar = null;
  botaoInstalar.hidden = true;
});
window.addEventListener("appinstalled", () => { botaoInstalar.hidden = true; });

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("sw.js").catch(() => {});
}
