"use strict";
/* Previsões Futebol — app (sem frameworks). Lê os JSON estáticos gerados pelo pipeline. */

const app = document.getElementById("app");
const FUSO = "Europe/Lisbon";
const LIMIARES = { alta: 0.70, muitoAlta: 0.85 };
const ESCOPOS = [["1p", "1.ª parte"], ["2p", "2.ª parte"], ["jogo", "Jogo"]];
const TABS = [["resultado", "Resultado"], ["golos", "Golos"], ["exato", "Resultado exato"],
  ["combinacoes", "Combinações"], ["marcadores", "Marcadores"], ["cantos", "Cantos"],
  ["ausencias", "Ausências"], ["odds", "Comparar odds"]];
const ui = { liga: localStorage.getItem("liga") || "todas", tab: "resultado", escopo: "jogo",
  oddsCasa: localStorage.getItem("oddsCasa") || "Betclic", oddsMercado: "1x2" };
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
    <tr><td>Cantos esperados</td>${!c ? '<td colspan="3" class="suave">indisponível para esta competição</td>'
      : c["1p"] ? `<td>${linha(c["1p"])}<span class="est">*</span></td><td>${linha(c["2p"])}<span class="est">*</span></td><td><b>${linha(c.jogo)}</b></td>`
      : `<td class="suave">—</td><td class="suave">—</td><td><b>${linha(c.jogo)}</b></td>`}</tr></tbody></table>
    <p class="explica">Os golos esperados são a média de golos que o modelo prevê para cada equipa (casa – fora), em cada parte
    e no jogo completo. Ex.: 1,6 – 0,9 significa que, se este jogo se repetisse muitas vezes, a casa marcaria em média 1,6 golos.
    ${c && c["1p"] ? `<span class="est">*</span> Cantos por parte: estimativa (divisão do jogo pela fração real de cantos em cada parte).` : ""}</p>`;
}

function cartaoMercado(m) {
  const ops = m.opcoes.map(([n, p]) => `<div class="op ${classeProb(p)}"><div class="n">${esc(n)}</div>
    <div class="p">${fPct(p)}</div><div class="o">odd justa ${fOdd(p)}</div></div>`).join("");
  return `<div class="mercado"><h3>${esc(m.nome)}${m.nota ? ` <span class="est">${esc(m.nota)}</span>` : ""}</h3><div class="opcoes">${ops}</div></div>`;
}

function seletorEscopo() {
  return `<div class="escopos">${ESCOPOS.map(([k, n]) => `<button data-escopo="${k}" class="${ui.escopo === k ? "ativo" : ""}">${n}</button>`).join("")}</div>`;
}

function conteudoTab(j, st) {
  const t = ui.tab;
  if (t === "marcadores") return conteudoMarcadores(j, st.manuais, st.verTodos);
  if (t === "ausencias") return conteudoAusencias(j, st.manuais);
  if (t === "cantos" && !j.cantos) {
    return `<p class="indisp">Cantos indisponíveis para esta competição: não há dados de cantos gratuitos suficientes para treinar o modelo.</p>`;
  }
  if (["resultado", "golos", "combinacoes", "cantos"].includes(t)) {
    const ms = j.mercados.filter((m) => m.grupo === t && m.escopo === ui.escopo);
    let h = seletorEscopo() + (ms.length ? ms.map(cartaoMercado).join("") : `<p class="indisp">Sem mercados para esta parte
      ${t === "cantos" ? "(ainda não há jogos suficientes com cantos por parte para estimar a divisão)" : ""}.</p>`);
    if (t === "cantos" && j.cantos_info) {
      const ci = j.cantos_info;
      h += `<p class="suave peq">Modelo de cantos treinado com ${ci.jogos_treino} jogos (cantos reais do jogo completo).
        ${ci.fracao_1p ? `<span class="est">estimativa*</span>: por parte, a média do jogo é dividida pela fração real de cantos na 1.ª parte
        (${fPct(ci.fracao_1p[0])} da casa, ${fPct(ci.fracao_1p[1])} de fora), medida em ${ci.jogos_com_partes} jogos com cantos por parte.
        Não há forças por parte para cada equipa.` : ""}</p>`;
    }
    return h;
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
  return `<p class="indisp">Indisponível.</p>`;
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
  const ms = j.mercados.filter((m) => m.escopo === ui.escopo);
  if (!ms.some((m) => m.id === ui.oddsMercado)) ui.oddsMercado = ms[0].id;
  h += seletorEscopo() + `<div class="mercado"><h3>As tuas odds</h3>
    <div class="form-odds">
      <label>Casa <select id="o-casa">${["Betclic", "Betano"].map((c) => `<option ${ui.oddsCasa === c ? "selected" : ""}>${c}</option>`).join("")}</select></label>
      <label>Mercado <select id="o-mercado">${ms.map((m) => `<option value="${esc(m.id)}" ${m.id === ui.oddsMercado ? "selected" : ""}>${esc(m.nome)}</option>`).join("")}</select></label>
    </div>
    <div id="o-entradas"></div><div id="o-calc"></div>
    <button id="o-guardar" class="botao">Guardar no telemóvel</button> <span id="o-msg" class="suave peq"></span></div>
    <h2>Odds guardadas para este jogo</h2><div id="o-guardadas" class="suave peq">…</div>
    <p class="suave peq"><a href="#/odds">Ver o histórico de todas as odds guardadas, exportar e importar ›</a></p>`;
  return h;
}

function mercadoAtual(j) {
  return j.mercados.find((m) => m.id === ui.oddsMercado && m.escopo === ui.escopo);
}

async function ligarOdds(j) {
  const selCasa = document.getElementById("o-casa"), selMerc = document.getElementById("o-mercado");
  const chave = () => `${j.id}|${ui.oddsCasa}|${ui.oddsMercado}|${ui.escopo}`;
  const todas = await OddsDB.todas().catch(() => []);
  const doJogo = todas.filter((c) => c.jogo.id === j.id);

  function desenharEntradas() {
    const m = mercadoAtual(j);
    const guardada = doJogo.find((c) => c.chave === chave());
    document.getElementById("o-entradas").innerHTML = `<div class="opcoes">${m.opcoes.map(([n], i) => {
      const v = guardada ? guardada.opcoes[i]?.odd ?? "" : "";
      return `<label class="op">${esc(n)}<input class="odd" type="text" inputmode="decimal" data-i="${i}" placeholder="odd" value="${v ? String(v).replace(".", ",") : ""}"></label>`;
    }).join("")}</div>`;
    document.querySelectorAll("input.odd").forEach((inp) => inp.addEventListener("input", calcular));
    calcular();
  }
  function lerOdds() {
    return [...document.querySelectorAll("input.odd")].map((inp) => {
      const v = parseFloat(inp.value.replace(",", "."));
      return isFinite(v) && v > 1 ? v : null;
    });
  }
  function calcular() {
    const m = mercadoAtual(j), odds = lerOdds();
    if (odds.every((o) => o == null)) { document.getElementById("o-calc").innerHTML = ""; return; }
    const imp = implicitas(m, odds);
    let h = `<table class="ref"><tr><th>Opção</th><th>Odd</th><th>Prob. casa${imp.semMargem ? "*" : "**"}</th><th>Modelo</th><th>Odd justa</th><th>Valor</th></tr>`;
    m.opcoes.forEach(([n, p], i) => {
      const v = valorEsperado(p, odds[i]);
      h += `<tr><td>${esc(n)}</td><td>${odds[i] ? fN(odds[i]) : "—"}</td><td>${imp.probs[i] != null ? fPct(imp.probs[i]) : "—"}</td>
        <td>${fPct(p)}</td><td>${fOdd(p)}</td><td class="${v == null ? "" : v > 0 ? "pos" : "neg"}">${v == null ? "—" : (v > 0 ? "+" : "") + nf(1).format(v * 100) + "%"}</td></tr>`;
    });
    h += `</table><p class="suave peq">${imp.semMargem ? `* Sem a margem da casa (margem: ${nf(1).format(imp.margem * 100)}%).` : "** Com a margem da casa (preenche todas as opções para a remover)."}
      Valor = probabilidade do modelo × odd − 1: o ganho médio por cada 1 € apostado <b>se o modelo estivesse certo</b>.
      Como o modelo é menos preciso do que o mercado (ver Fiabilidade), um valor positivo é muitas vezes erro do modelo.</p>`;
    document.getElementById("o-calc").innerHTML = h;
  }
  function desenharGuardadas() {
    document.getElementById("o-guardadas").innerHTML = doJogo.length ? doJogo.map((c) =>
      `<div class="estado-fonte">${esc(c.casa_apostas)} · ${esc(c.mercado.nome)} (${esc(NOME_ESC[c.mercado.escopo])})<br>
      ${c.opcoes.filter((o) => o.odd).map((o) => `${esc(o.nome)}: <b>${fN(o.odd)}</b>`).join(" · ")}</div>`).join("") : "Nenhuma.";
  }

  selCasa.addEventListener("change", () => { ui.oddsCasa = selCasa.value; desenharEntradas(); });
  selMerc.addEventListener("change", () => { ui.oddsMercado = selMerc.value; desenharEntradas(); });
  document.getElementById("o-guardar").addEventListener("click", async () => {
    const m = mercadoAtual(j), odds = lerOdds(), msg = document.getElementById("o-msg");
    if (odds.every((o) => o == null)) { msg.textContent = "Introduz pelo menos uma odd."; return; }
    const reg = {
      chave: chave(), guardado_em: new Date().toISOString(), casa_apostas: ui.oddsCasa,
      jogo: { id: j.id, liga_nome: j.liga_nome, casa: j.casa, fora: j.fora, data: j.data },
      mercado: { id: m.id, nome: m.nome, escopo: m.escopo, particao: m.particao },
      opcoes: m.opcoes.map(([n, p], i) => ({ nome: n, odd: odds[i], p_modelo: p })),
    };
    try {
      await OddsDB.guardar(reg);
      const i = doJogo.findIndex((c) => c.chave === reg.chave);
      if (i >= 0) doJogo[i] = reg; else doJogo.push(reg);
      msg.textContent = "Guardado ✔";
      desenharGuardadas();
    } catch (e) { msg.textContent = "Erro ao guardar: " + e.message; }
  });
  desenharEntradas();
  desenharGuardadas();
}

// ---------- histórico das odds guardadas ----------
const NOME_ESC = { "1p": "1.ª parte", "2p": "2.ª parte", jogo: "jogo" };

async function vistaHistoricoOdds() {
  const lista = (await OddsDB.todas().catch(() => [])).sort((a, b) => b.jogo.data.localeCompare(a.jogo.data));
  let resultados = {};
  try { resultados = await getJSON("dados/resultados.json"); } catch { /* offline */ }
  let n = 0, lucro = 0, linhasHtml = "";
  for (const c of lista) {
    const r = resultados[c.jogo.id];
    const ops = c.opcoes.map((o) => {
      const v = valorEsperado(o.p_modelo, o.odd);
      let est = "", cls = "";
      if (r && o.odd) {
        const g = ganha(c.mercado.id, c.mercado.escopo, o.nome, r);
        est = g === true ? " ✔" : g === false ? " ✖" : g === null ? " ↺" : "";
        cls = g === true ? "pos" : g === false ? "neg" : "";
        if (v != null && v > 0 && g !== undefined) { n++; lucro += g === true ? o.odd - 1 : g === false ? -1 : 0; }
      }
      return o.odd ? `<span class="${cls}">${esc(o.nome)} ${fN(o.odd)}${v != null && v > 0 ? ` <b>(+${nf(1).format(v * 100)}%)</b>` : ""}${est}</span>` : "";
    }).filter(Boolean).join(" · ");
    linhasHtml += `<div class="estado-fonte"><b>${esc(c.jogo.casa)} – ${esc(c.jogo.fora)}</b> <span class="suave">${dataHora(c.jogo.data)}</span>
      ${r ? `<span class="suave"> · resultado ${r.final.join("-")} (int. ${r.int.join("-")})</span>` : `<span class="suave"> · à espera do resultado</span>`}
      <div class="peq">${esc(c.casa_apostas)} · ${esc(c.mercado.nome)} (${esc(NOME_ESC[c.mercado.escopo])})</div><div class="peq">${ops}</div>
      <button class="ligacao" data-apagar="${esc(c.chave)}">apagar</button></div>`;
  }
  app.innerHTML = `<h1>As minhas odds</h1>
    <p class="suave peq">Guardadas só neste telemóvel. ✔ ganhou · ✖ perdeu · ↺ devolvida. Entre parênteses: valor esperado segundo o modelo.</p>
    ${n ? `<div class="alertas">Se tivesses apostado 1 € em cada uma das ${n} opções com valor positivo (já com resultado):
      <b class="${lucro >= 0 ? "pos" : "neg"}">${lucro >= 0 ? "+" : ""}${fN(lucro)} €</b>. Com poucos jogos, isto é sobretudo sorte.</div>` : ""}
    <div class="form-odds"><button id="exp" class="botao">Exportar</button>
    <label class="botao">Importar<input id="imp" type="file" accept="application/json,.json" hidden></label>
    <span id="imp-msg" class="suave peq"></span></div>
    ${lista.length ? linhasHtml : `<p class="indisp">Ainda não guardaste odds. Abre um jogo → separador "Comparar odds".</p>`}`;
  document.getElementById("exp").addEventListener("click", () => exportarOdds(lista));
  document.getElementById("imp").addEventListener("change", async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    try {
      const k = await importarOdds(f);
      document.getElementById("imp-msg").textContent = `${k} registos importados.`;
      setTimeout(vistaHistoricoOdds, 800);
    } catch (err) { document.getElementById("imp-msg").textContent = "Erro: " + err.message; }
  });
  app.querySelectorAll("[data-apagar]").forEach((b) => b.addEventListener("click", async () => {
    if (confirm("Apagar estas odds?")) { await OddsDB.apagar(b.dataset.apagar); vistaHistoricoOdds(); }
  }));
}

async function vistaJogo(id) {
  const j = await getJSON(`dados/jogo/${encodeURIComponent(id)}.json`);
  const st = { verTodos: false,
    manuais: new Set((j.marcadores ? await AusDB.doJogo(j.id).catch(() => []) : []).map((a) => a.jogador_id)) };
  const render = () => {
    const avisos = j.avisos?.length ? `<div class="alertas">${j.avisos.map(esc).join("<br>")}</div>` : "";
    app.innerHTML = `<a class="voltar" href="#/">‹ Jogos</a>
      <div class="cab"><div class="meta">${esc(j.liga_nome)}${j.fase ? ` · ${esc(j.fase)}` : ""}${j.jornada ? ` · Jornada ${j.jornada}` : ""}</div>
      <div class="eq">${esc(j.casa)} – ${esc(j.fora)}</div><div class="meta">${dataLonga(j.data)}, ${hora(j.data)}</div></div>
      ${quadroEsperados(j)}${avisos}
      <div class="tabs">${TABS.map(([k, n]) => `<button class="tab ${ui.tab === k ? "ativo" : ""}" data-tab="${k}">${n}</button>`).join("")}</div>
      <div id="conteudo">${conteudoTab(j, st)}</div>
      <p class="suave peq">Probabilidades do modelo e odd justa (= 1 / probabilidade, sem margem). Fundo verde: probabilidade ≥ ${LIMIARES.alta * 100}%;
      verde forte: ≥ ${LIMIARES.muitoAlta * 100}%. Modelo ${esc(j.modelo.versao)}, treinado com ${j.modelo.jogos_treino} jogos até ${esc(j.modelo.treinado_ate)}.</p>`;
    app.querySelectorAll(".tab").forEach((b) => b.addEventListener("click", () => { ui.tab = b.dataset.tab; render(); }));
    app.querySelectorAll("[data-escopo]").forEach((b) => b.addEventListener("click", () => { ui.escopo = b.dataset.escopo; render(); }));
    if (ui.tab === "odds") ligarOdds(j);
    app.querySelectorAll("[data-aus]").forEach((b) => b.addEventListener(b.type === "checkbox" ? "change" : "click", async () => {
      const id = Number(b.dataset.aus), ausente = !st.manuais.has(id);
      try {
        await alternarAusencia(j, id, b.dataset.lado, ausente);
        if (ausente) st.manuais.add(id); else st.manuais.delete(id);
      } catch (e) { alert("Não foi possível guardar: " + e.message); }
      const y = window.scrollY;
      render();
      window.scrollTo(0, y);
    }));
    app.querySelectorAll("[data-vertodos]").forEach((b) => b.addEventListener("click", () => { st.verTodos = true; render(); }));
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
      + (a.cantos_esperados ? `<h2>Cantos esperados vs reais</h2><table class="metricas"><tr><th></th><th>Jogos</th><th>Esperado</th><th>Real</th><th>Erro médio</th></tr>
        <tr><td>Jogo</td><td>${a.cantos_esperados.jogo.n}</td><td>${fN(a.cantos_esperados.jogo.esperado_medio)}</td><td>${fN(a.cantos_esperados.jogo.real_medio)}</td>
        <td>${fN(a.cantos_esperados.jogo.erro_medio_absoluto)}</td></tr></table>` : "")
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
  try {
    const b = await getJSON("dados/backtest_europa.json");
    const p = b.fase_principal, r = b.referencia_sem_ligas;
    h += `<h2>Backtesting — competições europeias (época ${esc(b.epoca_teste.slice(0, 2))}/${esc(b.epoca_teste.slice(2))})</h2>
      <p class="suave peq">Liga dos Campeões, Liga Europa e Conferência: fase de liga e eliminatórias. Não há odds de fecho gratuitas destas
      provas; a referência é o mesmo modelo sem a força de cada liga nacional (log loss 1X2: ${fN(r.principal_ll_1x2, 3)}).</p>`
      + tabelaMetricas(p.mercados) + golosEsperados(p.golos_esperados) + calibracao(p.mercados["1x2_jogo"].calibracao);
  } catch { /* ainda sem relatório europeu */ }
  try {
    const b = await getJSON("dados/backtest_cantos.json");
    const nm = { "ou9.5": "Total de cantos 9,5", "ou10.5": "Total de cantos 10,5", mais: "Equipa com mais cantos", "casa4.5": "Cantos da casa 4,5",
      "ou4.5": "Total de cantos 4,5", "casa2.5": "Cantos da casa 2,5" };
    const linhas = (r, ref) => Object.keys(nm).filter((k) => r[k]).map((k) => `<tr><td>${nm[k]}</td><td>${r[k].n}</td><td>${fN(r[k].log_loss, 3)}</td>
      <td>${fN(r[k].erro_calibracao, 3)}</td><td>${ref && ref[k] ? fN(ref[k].log_loss, 3) : "—"}</td></tr>`).join("");
    const cab = `<table class="metricas"><tr><th>Mercado</th><th>Jogos</th><th>Log loss</th><th>Erro calib.</th><th>Log loss só média da liga</th></tr>`;
    h += `<h2>Backtesting — cantos (épocas ${esc(b.epocas.join(", "))})</h2>
      <p class="suave peq">Não há odds de cantos gratuitas; a referência é um modelo só com a média de cantos da liga.
      Cantos por jogo: esperado ${fN(b.jogo.esperado_medio)}, real ${fN(b.jogo.real_medio)}.</p>${cab}${linhas(b.jogo, b.referencia_media_liga)}</table>`;
    for (const [e, r] of Object.entries(b.partes || {})) {
      h += `<h2>Cantos — ${e === "1p" ? "1.ª" : "2.ª"} parte <span class="est">estimativa</span></h2>
        <p class="suave peq">${b.jogos_com_partes} jogos com cantos reais por parte. Cantos por jogo nesta parte: esperado ${fN(r.esperado_medio)}, real ${fN(r.real_medio)}.</p>
        ${cab}${linhas(r)}</table>`;
    }
  } catch { /* ainda sem relatório de cantos */ }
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
    else if (h === "#/odds") await vistaHistoricoOdds();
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
