"use strict";
/* Previsões Futebol — app (sem frameworks). Lê os JSON estáticos gerados pelo pipeline. */

const app = document.getElementById("app");
const FUSO = "Europe/Lisbon";
const LIMIARES = { alta: 0.70, muitoAlta: 0.85 };
const ESCOPOS = [["1p", "1.ª parte"], ["2p", "2.ª parte"], ["jogo", "Jogo"]];
const TABS = [["resultado", "Resultado"], ["golos", "Golos"], ["exato", "Resultado exato"],
  ["combinacoes", "Combinações"], ["marcadores", "Marcadores"], ["cantos", "Cantos"],
  ["estatisticas", "Remates e cartões"], ["contexto", "Contexto"], ["ausencias", "Ausências"], ["odds", "Comparar odds"]];
const ESTATS = [["remates", "Remates"], ["remates_baliza", "Remates à baliza"], ["cartoes", "Cartões"]];
const ui = { liga: localStorage.getItem("liga") || "todas", ligaRes: "todas", tab: "resultado", escopo: "jogo",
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
const horaOdds = (iso) => (iso ? dataHora(iso) : "hora desconhecida");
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
    <tr><td>Cantos esperados</td>${!c ? `<td colspan="3" class="suave">indisponível para ${j.cantos_info?.sem_dados ? "este jogo" : "esta competição"}</td>`
      : c["1p"] ? `<td>${linha(c["1p"])}<span class="est">*</span></td><td>${linha(c["2p"])}<span class="est">*</span></td><td><b>${linha(c.jogo)}</b></td>`
      : `<td class="suave">—</td><td class="suave">—</td><td><b>${linha(c.jogo)}</b></td>`}</tr>
    ${j.estatisticas ? ESTATS.filter(([k]) => j.estatisticas[k]).map(([k, n]) => `<tr><td>${n} esperados</td>
      <td class="suave">—</td><td class="suave">—</td><td><b>${linha(j.estatisticas[k])}</b></td></tr>`).join("") : ""}</tbody></table>
    ${linhaContexto(j)}
    <p class="explica">Os golos esperados são a média de golos que o modelo prevê para cada equipa (casa – fora), em cada parte
    e no jogo completo. Ex.: 1,6 – 0,9 significa que, se este jogo se repetisse muitas vezes, a casa marcaria em média 1,6 golos.
    ${c && c["1p"] ? `<span class="est">*</span> Cantos por parte: estimativa (divisão do jogo pela fração real de cantos em cada parte).` : ""}</p>`;
}

// ---------- fatores de contexto ----------
const sinalPct = (x) => (x > 0 ? "+" : x < 0 ? "−" : "") + nf(1).format(Math.abs(x) * 100) + "%";

/* Ajuste pelos lesionados e castigados conhecidos (só nas 8 ligas, se validado no backtesting dos marcadores). */
function ajusteAusencias(j) {
  const a = j.marcadores?.ajuste_equipa || {};
  return [["casa", j.casa], ["fora", j.fora]].filter(([l]) => a[l] && a[l].ajuste).map(([l, n]) => ({ lado: l, nome: n, ...a[l] }));
}

function linhaContexto(j) {
  const c = j.contexto, aus = ajusteAusencias(j).filter((a) => Math.abs(a.ajuste) >= 0.005);   // detalhe no separador Ausências
  let h = "";
  if (c && (c.ajuste.casa || c.ajuste.fora)) {
    h += `<p class="ajuste">Ajuste de contexto já incluído: golos esperados de ${esc(j.casa)} ${sinalPct(c.ajuste.casa)},
      de ${esc(j.fora)} ${sinalPct(c.ajuste.fora)}. <a href="#" data-tabir="contexto">Porquê?</a></p>`;
  }
  if (aus.length) {
    h += `<p class="ajuste">Lesionados e castigados já incluídos: ${aus.map((a) => `golos esperados de ${esc(a.nome)} ${sinalPct(a.ajuste)}`).join(", ")}.
      <a href="#" data-tabir="ausencias">Quem falta?</a></p>`;
  }
  return h;
}

function conteudoContexto(j) {
  const c = j.contexto;
  if (!c) return `<p class="indisp">Fatores de contexto indisponíveis para este jogo (falta o calendário ou a classificação desta competição).</p>`;
  const ativos = new Set(c.fatores_ativos || []);
  const conta = (...ns) => (ns.some((n) => ativos.has(n))
    ? ` <span class="conta" title="Validado no backtesting: altera as probabilidades">conta</span>` : "");
  const dias = (x) => (x == null ? `<span class="suave">indisponível</span>`
    : `${nf(1).format(x.dias_descanso)} dias${x.ultimo_jogo === "europa" ? " (após jogo europeu)" : ""}`);
  const eqs = [c.casa, c.fora];
  const linha = (nome, f) => `<tr><td>${nome}</td>${eqs.map((x) => `<td>${f(x)}</td>`).join("")}</tr>`;
  const aus = ajusteAusencias(j);
  const txtAus = aus.length ? ` Lesionados e castigados: ${aus.map((a) => `${esc(a.nome)} ${sinalPct(a.ajuste)}`).join(", ")}
    (<a href="#" data-tabir="ausencias">ver Ausências</a>).` : "";
  let h = `<div class="mercado"><h3>Efeito nas probabilidades</h3>`;
  if (c.ajuste.casa || c.ajuste.fora) {
    h += `<p>Golos esperados (jogo): sem ajuste ${fN(c.esperados_sem_ajuste[0])} – ${fN(c.esperados_sem_ajuste[1])};
      com ajuste <b>${fN(j.esperados.jogo[0])} – ${fN(j.esperados.jogo[1])}</b>
      (contexto: ${esc(j.casa)} ${sinalPct(c.ajuste.casa)}, ${esc(j.fora)} ${sinalPct(c.ajuste.fora)}).${txtAus}
      Todas as probabilidades e odds justas desta página já incluem o ajuste.</p>`;
    h += `<ul class="efeitos">${c.efeitos.map((e) => `<li><b>${esc(e.lado === "casa" ? j.casa : j.fora)}</b>: ${esc(e.texto)}
      ${e.fator.startsWith("exp_") ? `(${nf(0).format(e.valor * 10)} de 10)` : ""} → golos que marca ${sinalPct(e.marca)},
      golos que sofre ${sinalPct(e.sofre)}</li>`).join("")}</ul>
      <p class="suave peq">O ajuste total de cada equipa está limitado a ±16%: os fatores afinam, não substituem a força das equipas.</p>`;
  } else {
    h += `<p>${ativos.size ? "Nenhum dos fatores validados no backtesting se aplica a este jogo"
      : "Nenhum destes fatores melhorou as previsões no backtesting para esta competição"}: as probabilidades são as do modelo de
      forças das equipas, e a tabela abaixo fica como informação.</p>`;
    if (txtAus) h += `<p>${txtAus.trim()} Já incluído em todas as probabilidades desta página.</p>`;
  }
  h += `</div><div class="mercado"><h3>Situação de cada equipa</h3><table class="metricas"><tr><th></th><th>${esc(j.casa)}</th><th>${esc(j.fora)}</th></tr>`;
  if (c.tipo === "europa") {
    h += linha("Liga nacional", (x) => (x.liga_nacional ? `${esc(x.liga_nacional)} (${esc(x.pais)})` : `<span class="suave">indisponível</span>`));
    h += linha("Força da liga (modelo)", (x) => (x.posicao_liga ? `${x.posicao_liga}.ª de ${x.n_ligas}` : `<span class="suave">indisponível</span>`));
    h += linha(`Épocas na Liga dos Campeões (últimas 10)${conta("exp_cl")}`, (x) => x.epocas_cl);
    h += linha("Épocas nos oitavos ou mais da Liga dos Campeões", (x) => x.epocas_cl_elim);
    h += linha("Épocas na fase principal de uma prova europeia", (x) => x.epocas_europa);
    h += linha("Descanso desde o último jogo", (x) => dias(x.dias_descanso == null ? null : x));
  } else {
    const sit = (x) => (x.posicao == null ? `<span class="suave">indisponível</span>`
      : x.jornadas_restantes > 12 ? `<span class="suave">só conta nas últimas 12 jornadas</span>`
      : x.luta_descida ? "<b>Luta pela permanência</b>" : x.luta_cima ? "<b>Luta pelo título ou pela Europa</b>"
      : x.sem_objetivos ? "<b>Sem objetivos</b>" : "Sem pressão especial");
    h += linha("Classificação", (x) => (x.posicao == null ? `<span class="suave">indisponível</span>` : `${x.posicao}.º de ${x.equipas}, ${x.pontos} pts`));
    h += linha("Jornadas por jogar", (x) => x.jornadas_restantes ?? "—");
    h += linha(`Motivação pela tabela${conta("luta_descida", "luta_cima", "sem_objetivos")}`, sit);
    h += linha(`Descanso desde o último jogo${conta("descanso_curto", "europa_antes")}`, (x) => dias(x.dias_descanso == null ? null : x));
    h += linha(`O jogo seguinte é europeu (rotação?)${conta("europa_depois")}`, (x) => (x.proximo_europa != null
      ? `<b>Sim</b>, ${nf(1).format(x.proximo_europa)} dias depois` : "Não"));
  }
  h += `</table></div>`;
  const fc = c.fator_casa_liga;
  h += `<div class="mercado"><h3>Fator casa</h3><p>${fc ? `Jogar em casa (estádio e adeptos) já está no modelo de golos: em média, a equipa da casa
    marca ${sinalPct(fc[0])} golos na 1.ª parte e ${sinalPct(fc[1])} na 2.ª parte do que marcaria em campo neutro
    (estimado ${c.tipo === "europa" ? "com os jogos europeus e nacionais" : "com os jogos desta liga"}).${conta("casa_equipa")}`
    : "Campo neutro: nenhuma equipa tem vantagem de jogar em casa."}</p></div>`;
  h += `<p class="suave peq">${(c.notas || []).map(esc).join(" ")} Cada fator só altera as probabilidades se melhorou as previsões
    na época de fora do backtesting (ver <a href="#/fiabilidade">Fiabilidade</a>); os outros ficam só como informação.</p>`;
  return h;
}

function conteudoEstatisticas(j) {
  const api = ["CL", "EL", "ECL", "SAU"].includes(j.liga);
  const porque = api ? "com os dados da API-Football, o modelo não foi melhor do que a simples média no backtesting desta competição, "
    + "ou uma das equipas ainda tem poucos jogos com estas estatísticas (ver Fiabilidade)" : "uma das equipas tem poucos jogos com estas estatísticas";
  if (!j.estatisticas) return `<p class="indisp">Remates e cartões indisponíveis para este jogo: ${porque}.</p>`;
  let h = `<p class="suave peq">Só jogo completo. Cartões: amarelos + vermelhos, cada cartão conta 1${
    api ? "; dados da API-Football" : "; dados do football-data.co.uk"}.</p>`;
  for (const [g, n] of ESTATS) {
    const ms = j.mercados.filter((m) => m.grupo === g);
    if (ms.length) h += `<h2>${n}</h2>${ms.map(cartaoMercado).join("")}`;
  }
  const falta = ESTATS.filter(([g]) => !j.mercados.some((m) => m.grupo === g)).map(([, n]) => n.toLowerCase());
  if (falta.length) h += `<p class="indisp">Indisponíveis: ${falta.join(", ")} — ${porque}.</p>`;
  return h;
}

function cartaoMercado(m) {
  const mk = m.mercado;   // odds das casas (API-Football): só comparação, não mudam o modelo
  const ops = m.opcoes.map(([n, p], i) => `<div class="op ${classeProb(p)}"><div class="n">${esc(n)}</div>
    <div class="p">${fPct(p)}</div><div class="o">odd justa ${fOdd(p)}</div>${mk ? `<div class="mk">mercado ${fPct(mk.p[i])}
    · ${mk.betano ? `Betano ${fN(mk.betano[i])}` : `máx. ${fN(mk.max[i])}`}</div>` : ""}</div>`).join("");
  return `<div class="mercado"><h3>${esc(m.nome)}${m.nota ? ` <span class="est">${esc(m.nota)}</span>` : ""}${mk
    ? ` <span class="suave peq">· mercado: ${mk.n} ${mk.n === 1 ? "casa" : "casas"}</span>` : ""}</h3><div class="opcoes">${ops}</div></div>`;
}

function seletorEscopo() {
  return `<div class="escopos">${ESCOPOS.map(([k, n]) => `<button data-escopo="${k}" class="${ui.escopo === k ? "ativo" : ""}">${n}</button>`).join("")}</div>`;
}

function conteudoTab(j, st) {
  const t = ui.tab;
  if (t === "marcadores") return conteudoMarcadores(j, st.manuais, st.verTodos);
  if (t === "ausencias") return conteudoAusencias(j, st.manuais);
  if (t === "contexto") return conteudoContexto(j);
  if (t === "estatisticas") return conteudoEstatisticas(j);
  if (t === "cantos" && !j.cantos) {
    const sd = j.cantos_info?.sem_dados;
    return sd ? `<p class="indisp">Cantos indisponíveis para este jogo: ${sd.map(esc).join(" e ")} ${sd.length > 1 ? "têm" : "tem"} menos de 5 jogos
      recentes com cantos nos dados (a API-Football não tem estatísticas de alguns campeonatos e pré-eliminatórias).</p>`
      : `<p class="indisp">Cantos indisponíveis para esta competição: não há dados de cantos gratuitos suficientes para treinar o modelo.</p>`;
  }
  if (["resultado", "golos", "combinacoes", "cantos"].includes(t)) {
    const ms = j.mercados.filter((m) => m.grupo === t && m.escopo === ui.escopo);
    let h = seletorEscopo() + (ms.length ? ms.map(cartaoMercado).join("") : `<p class="indisp">Sem mercados para esta parte
      ${t === "cantos" ? "(ainda não há jogos suficientes com cantos por parte para estimar a divisão)" : ""}.</p>`);
    if (t === "cantos" && j.cantos_info) {
      const ci = j.cantos_info;
      h += `<p class="suave peq">Modelo de cantos treinado com ${ci.jogos_treino} jogos (cantos reais do jogo completo).
        ${ci.fracao_1p ? `<span class="est">estimativa*</span>: por parte, a média do jogo é dividida pela fração real de cantos na 1.ª parte
        (${fPct(ci.fracao_1p[0])} da casa, ${fPct(ci.fracao_1p[1])} de fora), medida em ${ci.jogos_com_partes} jogos com cantos reais por parte${
        ci.partes_proprias ? (["CL", "EL", "ECL"].includes(j.liga) ? " das três competições europeias"
          : j.liga === "SAU" ? " da Liga Saudita" : " desta liga")
          : " de todas as competições (ainda não há jogos suficientes desta)"}.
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
  const refsApi = !j.odds_api ? [] : ["1x2", "ou2.5", "btts"].map((id) => j.mercados.find((m) => m.id === id && m.escopo === "jogo"))
    .filter((m) => m && m.mercado);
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
  } else if (refsApi.length) {
    const refs = refsApi;
    h +=`<div class="mercado"><h3>Odds de referência — mercado</h3>` + refs.map((m) => `<table class="ref" style="margin-top:6px">
      <tr><th>${esc(m.nome)}</th><th>Melhor odd</th><th>Betano</th><th>Prob. mercado*</th><th>Modelo</th><th>Diferença</th></tr>`
      + m.opcoes.map(([n, p], i) => {
        const pm = m.mercado.p[i], d = p - pm;
        return `<tr><td>${esc(n)}</td><td>${fN(m.mercado.max[i])}</td><td>${m.mercado.betano ? fN(m.mercado.betano[i]) : "—"}</td>
          <td>${fPct(pm)}</td><td>${fPct(p)}</td><td class="${d > 0 ? "pos" : "neg"}">${d > 0 ? "+" : ""}${nf(1).format(d * 100)} pp</td></tr>`;
      }).join("") + `</table>`).join("")
      + `<p class="suave peq">* Média de ${j.odds_api.casas.length} casas sem a margem (API-Football, odds de ${horaOdds(j.odds_api.atualizado)}).
      Os outros mercados mostram o "mercado" em cada cartão. Uma diferença positiva NÃO garante valor: o mercado costuma ser mais
      preciso do que qualquer modelo público.</p></div>`;
  } else {
    h += `<p class="indisp">Sem odds de referência para este jogo (as casas só publicam odds 1 a 14 dias antes do jogo).</p>`;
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
    // sem odds guardadas: a Betano vem preenchida com a última leitura da API-Football (a confirmar)
    const daApi = !guardada && ui.oddsCasa === "Betano" && m.mercado?.betano ? m.mercado.betano : null;
    document.getElementById("o-entradas").innerHTML = `<div class="opcoes">${m.opcoes.map(([n], i) => {
      const v = guardada ? guardada.opcoes[i]?.odd ?? "" : daApi ? daApi[i] : "";
      return `<label class="op">${esc(n)}<input class="odd" type="text" inputmode="decimal" data-i="${i}" placeholder="odd" value="${v ? String(v).replace(".", ",") : ""}"></label>`;
    }).join("")}</div>${daApi ? `<p class="suave peq">Preenchido com as odds da Betano na API-Football
      (de ${horaOdds(j.odds_api?.atualizado)}). Confirma na app da Betano antes de guardar: podem ter mudado.</p>` : ""}`;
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

// ---------- resultados: o que aconteceu vs a previsão publicada antes do jogo ----------
const DIAS_POR_PAGINA = 4;
const sentido = (c, f) => (c > f ? 0 : c === f ? 1 : 2);          // 1, X ou 2
const maisProvavel = (p) => p.indexOf(Math.max(...p));
const diaChave = (iso) => new Date(iso).toLocaleDateString("sv-SE", { timeZone: FUSO });   // AAAA-MM-DD em Lisboa
const pct0 = (p) => nf(0).format(p * 100) + "%";
const classeReal = (i, real, mx) => (i === real ? (i === mx ? "real certo" : "real") : "");

function linhaResultado(j) {
  const [fc, ff] = j.final, [ic, iff] = j.int, p = j.previsao;
  const eqs = `<div class="hora">${hora(j.data)}</div>
    <div class="equipas"><div class="lin"><span>${esc(j.casa)}</span><b>${fc}</b></div><div class="lin"><span>${esc(j.fora)}</span><b>${ff}</b></div>
      <div class="peq suave">intervalo ${ic}-${iff}</div></div>`;
  if (!p) return `<div class="jogo res">${eqs}<div class="peq suave sem-prev">sem previsão<br>registada</div></div>`;
  const pj = p.p1x2.jogo, real = sentido(fc, ff), mx = maisProvavel(pj);
  const caixas = ["1", "X", "2"].map((n, i) => `<span class="cx ${classeReal(i, real, mx)}"><small>${n}</small>${pct0(pj[i])}</span>`).join("");
  const partes = [["1p", "1.ª parte", [ic, iff]], ["2p", "2.ª parte", [fc - ic, ff - iff]], ["jogo", "Jogo", [fc, ff]]];
  const tabela = `<table class="quadro res-tab"><thead><tr><th></th><th>Result.</th><th>1</th><th>X</th><th>2</th><th>Golos esp.</th></tr></thead><tbody>`
    + partes.map(([e, n, g]) => {
      const pr = p.p1x2[e], re = sentido(g[0], g[1]), m = maisProvavel(pr);
      return `<tr><td>${n}</td><td><b>${g[0]}-${g[1]}</b></td>${pr.map((x, i) => `<td class="${classeReal(i, re, m)}">${fPct(x)}</td>`).join("")}
        <td>${fN(p.esperados[e][0], 1)}–${fN(p.esperados[e][1], 1)}</td></tr>`;
    }).join("") + `</tbody></table>`;
  const tot = fc + ff, extra = [];
  if (p.over25 != null) extra.push(`Mais de 2,5 golos: ${fPct(p.over25)} → ${tot > 2 ? "sim" : "não"} (${tot} golo${tot === 1 ? "" : "s"})`);
  if (p.btts != null) extra.push(`Ambas marcam: ${fPct(p.btts)} → ${fc > 0 && ff > 0 ? "sim" : "não"}`);
  if (p.cantos != null && j.cantos) extra.push(`Cantos: ${fN(p.cantos, 1)} esperados → ${j.cantos[0] + j.cantos[1]} (${j.cantos[0]}-${j.cantos[1]})`);
  return `<details class="res-jogo"><summary class="jogo res">${eqs}<div class="cxs">${caixas}</div></summary>
    <div class="det">${tabela}${extra.length ? `<p class="peq">${extra.join("<br>")}</p>` : ""}
    <p class="suave peq">Previsão da última atualização antes do jogo${p.registado_em ? ` (${dataHora(p.registado_em)})` : ""},
    guardada e nunca alterada depois. Modelo ${esc(p.versao || "—")}.</p></div></details>`;
}

async function vistaResultados(nDias = DIAS_POR_PAGINA) {
  const [r, d] = await Promise.all([getJSON("dados/resultados_recentes.json"),
    cacheJogos || getJSON("dados/jogos.json").then((x) => (cacheJogos = x))]);
  const ordem = (l) => d.ligas[l]?.ordem ?? 99, nome = (l) => d.ligas[l]?.nome ?? l;
  const ligas = [...new Set(r.jogos.map((j) => j.liga))].sort((a, b) => ordem(a) - ordem(b));
  if (!ligas.includes(ui.ligaRes)) ui.ligaRes = "todas";
  const jogos = r.jogos.filter((j) => ui.ligaRes === "todas" || j.liga === ui.ligaRes)
    .map((j) => ({ ...j, dia: diaChave(j.data) }))
    .sort((a, b) => b.dia.localeCompare(a.dia) || ordem(a.liga) - ordem(b.liga) || a.data.localeCompare(b.data));
  const comPrev = jogos.filter((j) => j.previsao);
  const certos = comPrev.filter((j) => maisProvavel(j.previsao.p1x2.jogo) === sentido(...j.final)).length;
  const dias = [...new Set(jogos.map((j) => j.dia))];
  const visiveis = new Set(dias.slice(0, nDias));
  const chips = [["todas", "Todas"], ...ligas.map((l) => [l, nome(l)])]
    .map(([k, n]) => `<button class="chip ${ui.ligaRes === k ? "ativo" : ""}" data-liga="${k}">${esc(n)}</button>`).join("");
  let h = `<h1>Resultados</h1>
    <p class="suave peq">Últimos ${r.dias} dias. Ao lado de cada resultado, a previsão 1X2 que a app publicou antes do jogo (a da
    última atualização antes do início, nunca alterada depois). <b>Contorno</b>: o que aconteceu; <b>verde</b>: era também o mais
    provável. Toca num jogo para ver as partes, os golos esperados e os cantos.</p>
    <div class="chips">${chips}</div>`;
  if (comPrev.length) {
    h += `<p class="ajuste">Jogos com previsão registada: <b>${comPrev.length}</b> de ${jogos.length}. O resultado mais provável (1X2)
      aconteceu em <b>${certos}</b> (${fPct(certos / comPrev.length)}). Acertar o mais provável não é tudo: um resultado com 50% falha
      metade das vezes. Métricas completas em <a href="#/fiabilidade">Fiabilidade</a>.</p>`;
  }
  if (comPrev.length < jogos.length) {
    h += `<p class="suave peq">${jogos.length - comPrev.length} jogos aparecem só com o resultado: as previsões só ficam guardadas
      desde os jogos de 7 de dezembro de 2026 (nada é calculado depois do jogo).</p>`;
  }
  if (!jogos.length) h += `<p class="vazio">Sem resultados nos últimos ${r.dias} dias.</p>`;
  let diaAtual = "", ligaAtual = "";
  for (const j of jogos) {
    if (!visiveis.has(j.dia)) break;
    if (j.dia !== diaAtual) { h += `<div class="dia">${esc(dataLonga(j.data))}</div>`; diaAtual = j.dia; ligaAtual = ""; }
    if (ui.ligaRes === "todas" && j.liga !== ligaAtual) { h += `<div class="liga-tit">${esc(nome(j.liga))}</div>`; ligaAtual = j.liga; }
    h += linhaResultado(j);
  }
  if (dias.length > nDias) h += `<button id="mais-dias" class="botao">Mostrar dias anteriores</button>`;
  h += `<p class="suave peq">Atualizado: ${dataHora(r.gerado_em)}.</p>`;
  app.innerHTML = h;
  app.querySelectorAll(".chip").forEach((b) => b.addEventListener("click", () => { ui.ligaRes = b.dataset.liga; vistaResultados(); }));
  document.getElementById("mais-dias")?.addEventListener("click", () => vistaResultados(nDias + DIAS_POR_PAGINA));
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
      verde forte: ≥ ${LIMIARES.muitoAlta * 100}%. Modelo ${esc(j.modelo.versao)}, treinado com ${j.modelo.jogos_treino} jogos até ${esc(j.modelo.treinado_ate)}.
      ${j.odds_api ? `"Mercado": probabilidade média das casas de apostas sem a margem (${j.odds_api.casas.length} casas, API-Football,
      odds de ${horaOdds(j.odds_api.atualizado)}); "Betano": a odd dessa casa no mesmo momento (pode já ter mudado). Só para comparar: não entra no modelo.` : ""}</p>`;
    app.querySelectorAll(".tab").forEach((b) => b.addEventListener("click", () => { ui.tab = b.dataset.tab; render(); }));
    app.querySelectorAll("[data-tabir]").forEach((b) => b.addEventListener("click", (ev) => {
      ev.preventDefault(); ui.tab = b.dataset.tabir; render();
      document.querySelector(".tabs")?.scrollIntoView({ behavior: "smooth" });
    }));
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
      + tabelaMetricas(a.mercados, "Log loss mercado†") + `<p class="suave peq">† Odds de fecho (football-data.co.uk) no 1X2 e
      mais/menos 2,5 das 8 ligas; nos outros casos, a última leitura das odds das casas antes do jogo (API-Football, média sem margem).
      Entre parênteses, o modelo nos mesmos jogos.</p>` + golosEsperados(a.golos_esperados)
      + (a.cantos_esperados ? `<h2>Cantos esperados vs reais</h2><table class="metricas"><tr><th></th><th>Jogos</th><th>Esperado</th><th>Real</th><th>Erro médio</th></tr>
        <tr><td>Jogo</td><td>${a.cantos_esperados.jogo.n}</td><td>${fN(a.cantos_esperados.jogo.esperado_medio)}</td><td>${fN(a.cantos_esperados.jogo.real_medio)}</td>
        <td>${fN(a.cantos_esperados.jogo.erro_medio_absoluto)}</td></tr></table>` : "")
      + `<h2>Últimos jogos avaliados</h2><p class="suave peq">O resultado mais provável no 1X2 aconteceu em ${acertos} de ${a.jogos.length}.
        "Prob. do resultado": a probabilidade que o modelo deu ao que aconteceu.</p>
      <table class="metricas"><tr><th>Jogo</th><th>Int.</th><th>Final</th><th>Esperado</th><th>Prob. do resultado</th></tr>`
      + a.jogos.map((j) => `<tr><td>${esc(j.casa)} – ${esc(j.fora)}<div class="suave peq">${dataHora(j.data)}</div></td>
        <td>${j.intervalo.join("-")}</td><td><b>${j.final.join("-")}</b></td><td>${fN(j.esperados[0], 1)}–${fN(j.esperados[1], 1)}</td>
        <td class="${j.acertou_1x2 ? "pos" : ""}">${fPct(j.p_resultado_real)}</td></tr>`).join("") + `</table>
      <p class="suave peq"><a href="#/resultados">Ver todos os resultados dos últimos dias, com as partes ›</a></p>`;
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
    const nm = NOMES_CANTOS;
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
  h += await fiabilidadeCantosApi();
  h += await fiabilidadeExtra();
  app.innerHTML = h;
}

const NOMES_CANTOS = { "ou9.5": "Total de cantos 9,5", "ou10.5": "Total de cantos 10,5", mais: "Equipa com mais cantos",
  "casa4.5": "Cantos da casa 4,5", "ou4.5": "Total de cantos 4,5", "casa2.5": "Cantos da casa 2,5" };

async function fiabilidadeCantosApi() {
  try {
    const b = await getJSON("dados/backtest_cantos_api.json");
    const ep = (as) => as.map((a) => `${a}/${String(a + 1).slice(2)}`).join(", ");
    const tab = (r, cols) => `<table class="metricas"><tr><th>Mercado</th><th>Jogos</th>${cols.map(([, n]) => `<th>Log loss ${n}</th>`).join("")}
      <th>Erro calib.</th></tr>` + ["ou9.5", "ou10.5", "mais", "casa4.5"].map((k) => `<tr><td>${NOMES_CANTOS[k]}</td><td>${r.modelo[k].n}</td>
      ${cols.map(([v]) => `<td>${fN(r[v][k].log_loss, 3)}</td>`).join("")}<td>${fN(r.modelo[k].erro_calibracao, 3)}</td></tr>`).join("") + `</table>`;
    const media = (r) => `Cantos por jogo: esperado ${fN(r.modelo.esperado_medio)}, real ${fN(r.modelo.real_medio)}.`;
    const s = b.SAU, e = b.europa;
    return `<h2>Backtesting — cantos na Liga Saudita (${s.modelo.n} jogos, épocas ${ep(s.anos)})</h2>
      <p class="suave peq">Cantos do jogo completo da API-Football; semana a semana, o modelo só conhece os jogos anteriores.
      A referência é só a média de cantos. ${media(s)}</p>` + tab(s, [["modelo", "modelo"], ["referencia", "só média"]])
      + `<h2>Backtesting — cantos nas europeias (${e.modelo.n} jogos, épocas ${ep(e.anos)})</h2>
      <p class="suave peq">Liga dos Campeões, Liga Europa e Conferência, com os campeonatos nacionais das equipas no treino.
      "Sem ligas": o mesmo modelo sem a força de cantos de cada liga nacional. ${media(e)}</p>`
      + tab(e, [["modelo", "modelo"], ["sem_ligas", "sem ligas"], ["referencia", "só média"]])
      + partesApi(b, s, "Liga Saudita") + partesApi(b, e, "europeias");
  } catch {
    return "";   // ainda sem relatório
  }
}

/* Cantos por parte (estimativa*): divisão das 8 ligas vs a medida na própria competição. */
function partesApi(b, r, nome) {
  const p = r.partes;
  if (!p) return "";
  const fr = (x) => (x ? `${fPct(x[0])} da casa, ${fPct(x[1])} de fora` : "—");
  const linhas = [["1p", "1.ª parte"], ["2p", "2.ª parte"]].filter(([e]) => p[e]?.propria?.n).map(([e, n]) =>
    ["ou4.5", "mais", "casa2.5"].map((k) => `<tr><td>${n}: ${NOMES_CANTOS[k]}</td><td>${p[e].propria[k].n}</td>
      <td>${fN(p[e].oito[k].log_loss, 3)}</td><td>${fN(p[e].propria[k].log_loss, 3)}</td>
      <td>${fN(p[e].propria[k].erro_calibracao, 3)}</td></tr>`).join("")).join("");
  return `<h3>Cantos por parte — ${nome} (${p.jogos} jogos com cantos reais por parte)</h3>
    <p class="suave peq">Fração dos cantos na 1.ª parte: ${fr(p.fracao)} nesta competição; ${fr(b.fracao_8_ligas?.fracao)} nas 8 ligas.
    Semana a semana, o modelo do jogo completo é dividido com uma ou outra (a própria só com jogos anteriores).</p>
    <table class="metricas"><tr><th>Mercado</th><th>Jogos</th><th>Log loss divisão 8 ligas</th><th>Log loss divisão própria</th>
    <th>Erro calib.</th></tr>${linhas}</table>`;
}

async function fiabilidadeExtra() {
  let h = "";
  const ll = (x) => fN(x, 5);
  try {
    const b = await getJSON("dados/backtest_estatisticas.json");
    const cab = `<table class="metricas"><tr><th>Mercado</th><th>Jogos</th><th>Log loss</th><th>Erro calib.</th><th>Log loss só média da liga</th></tr>`;
    h += `<h2>Backtesting — remates e cartões (épocas ${esc(b.epocas.join(", "))})</h2>
      <p class="suave peq">Jogo completo, 8 ligas. Não há odds gratuitas destes mercados; a referência é um modelo só com a média da liga.</p>`;
    for (const [k, n] of ESTATS) {
      const r = b.estatisticas[k], ref = r.referencia_media_liga, [lt, lc] = b.linhas[k];
      const nomes = { mais: `Equipa com mais ${n.toLowerCase()}`, total: `Total ${nf(1).format(lt)}`, casa: `Casa ${nf(1).format(lc)}` };
      h += `<h3>${n} <span class="suave peq">(por jogo: esperado ${fN(r.modelo.esperado_medio)}, real ${fN(r.modelo.real_medio)})</span></h3>${cab}`
        + Object.entries(nomes).map(([m, nm]) => `<tr><td>${nm}</td><td>${r.modelo[m].n}</td><td>${fN(r.modelo[m].log_loss, 3)}</td>
          <td>${fN(r.modelo[m].erro_calibracao, 3)}</td><td>${fN(ref[m].log_loss, 3)}</td></tr>`).join("") + `</table>`;
    }
  } catch { /* sem relatório */ }
  try {
    const b = await getJSON("dados/backtest_estatisticas_api.json");
    h += `<h2>Backtesting — remates e cartões na Liga Saudita e nas europeias</h2>
      <p class="suave peq">Jogo completo (API-Football); semana a semana, o modelo só conhece os jogos anteriores. A referência é só a média.
      Só aparecem na app as estatísticas em que o modelo foi melhor do que a média nos três mercados ("ligado").</p>
      <table class="metricas"><tr><th>Competição</th><th>Estatística</th><th>Jogos</th><th>Log loss modelo<br>(mais · total · casa)</th>
      <th>Log loss só média</th><th>Ligado</th></tr>`;
    for (const [comp, nome] of [["SAU", "Liga Saudita"], ["europa", "Europeias"]]) {
      for (const [k, n] of ESTATS) {
        const r = b[comp]?.[k];
        if (!r?.modelo?.n) continue;
        const ll3 = (v) => ["mais", "total", "casa"].map((m) => fN(r[v][m].log_loss, 3)).join(" · ");
        h += `<tr><td>${nome}</td><td>${n}</td><td>${r.modelo.n}</td><td>${ll3("modelo")}</td><td>${ll3("referencia")}</td>
          <td>${r.validado ? "sim" : "não"}</td></tr>`;
      }
    }
    h += `</table>`;
  } catch { /* sem relatório */ }
  try {
    const b = await getJSON("dados/backtest_fatores.json");
    h += `<h2>Fatores de contexto (8 ligas, épocas ${esc(b.epocas.join(", "))})</h2>
      <p class="suave peq">Descanso, jogos europeus antes/depois, motivação pela classificação e fator casa próprio de cada equipa.
      O efeito de cada fator é estimado nas outras épocas e medido na época que ficou de fora (${b.jogos} jogos).
      Só entra nas probabilidades o que baixa o log loss do 1X2 sem piorar o mais/menos 2,5.</p>
      <table class="metricas"><tr><th>Fator</th><th>Penal.</th><th>1X2 base</th><th>Com fator</th><th>Mais/menos 2,5 base</th><th>Com fator</th></tr>`
      + Object.entries(b.testes).map(([k, cv]) => {
        const [n, reg] = k.split("|"), melhor = cv.fatores["1x2_jogo"] < cv.base["1x2_jogo"];
        return `<tr><td>${esc(b.descricao?.[n] || n)}</td><td>${esc(reg)}</td><td>${ll(cv.base["1x2_jogo"])}</td>
          <td class="${melhor ? "pos" : "neg"}">${ll(cv.fatores["1x2_jogo"])}</td><td>${ll(cv.base["ou2.5_jogo"])}</td><td>${ll(cv.fatores["ou2.5_jogo"])}</td></tr>`;
      }).join("") + `</table><p>${b.escolha.nomes.length ? `<b>Entram nas previsões:</b> ${b.escolha.nomes.map((n) => esc(b.descricao?.[n] || n)).join("; ")}.`
        : "<b>Nenhum fator melhorou as previsões na época de fora</b>: ficam só como informação no separador Contexto de cada jogo."}</p>`;
  } catch { /* sem relatório */ }
  try {
    const r = (await getJSON("dados/backtest_historial.json")).resumo;
    h += `<h2>Historial europeu dos clubes (${r.jogos} jogos europeus)</h2>
      <p class="suave peq">Validação cruzada por época (${esc(r.epocas.join(", "))}): o efeito é estimado numa época e medido na outra.</p>
      <table class="metricas"><tr><th>Conjunto</th><th>1X2 base</th><th>Com historial</th><th>Mais/menos 2,5 base</th><th>Com historial</th></tr>`
      + [["todos", "Todos"], ["principal", "Fase de liga e eliminatórias"]].map(([k, n]) => `<tr><td>${n}</td><td>${ll(r[k].base["1x2_jogo"])}</td>
        <td class="pos">${ll(r[k].historial["1x2_jogo"])}</td><td>${ll(r[k].base["ou2.5_jogo"])}</td><td>${ll(r[k].historial["ou2.5_jogo"])}</td></tr>`).join("")
      + `</table><p class="suave peq">${Object.values(r.efeitos).map((e) => `${esc(e.texto)}: uma equipa com 10 de 10 épocas marca
        ${sinalPct(Math.expm1(e.ataque))} e sofre ${sinalPct(Math.expm1(e.defesa))} golos do que o modelo de forças previa
        (antes do limite de ±16%).`).join(" ")}</p>`;
  } catch { /* sem relatório */ }
  const linMarc = (n, m) => `<tr><td>${n}</td><td>${m.n}</td><td>${fN(m.log_loss, 4)}</td><td>${fN(m.brier, 4)}</td>
    <td>${fPct(m.previsto_medio)}</td><td>${fPct(m.observado)}</td></tr>`;
  const cabMarc = `<table class="metricas"><tr><th>Conjunto</th><th>Previsões</th><th>Log loss</th><th>Brier</th><th>Previsto (média)</th><th>Real</th></tr>`;
  try {
    const m = (await getJSON("dados/avaliacao.json")).marcadores;
    if (m && m.jogos) {
      h += `<h2>Marcadores — previsões registadas vs quem marcou</h2>
        <p class="suave peq">${m.jogos} jogos avaliados: probabilidades guardadas antes do início de cada jogo (jogadores com pelo menos 2%)
        contra os golos de cada jogador (autogolos não contam). Marcadores esperados ${fN(m.marcadores_esperados, 1)}, reais ${m.marcadores_reais}${
        m.golos_fora_da_lista ? `; ${m.golos_fora_da_lista} golos de jogadores fora da lista (estreias, reforços ou abaixo de 2%)` : ""}.
        ${m.suficiente ? "" : "<b>Ainda poucos jogos</b>: estes números vão estabilizar com mais jornadas."}</p>${cabMarc}`
        + linMarc("Marca no jogo", m.jogo) + linMarc("Marca na 1.ª parte", m["1p"])
        + (m.se_jogar ? linMarc("“Se jogar” (só quem entrou em campo)", m.se_jogar) : "") + `</table>`
        + (m.jogo.calibracao.length ? calibracao(m.jogo.calibracao, "Calibração — marca no jogo") : "");
    }
  } catch { /* ainda sem avaliação de marcadores */ }
  try {
    const b = await getJSON("dados/backtest_marcadores.json");
    const f = b.forca_equipa?.ausencias_conhecidas;
    h += `<h2>Backtesting — marcadores (${b.jogos} jogos, ${b.ligas.length} ligas, épocas ${b.anos.map((a) => `${a}/${String(a + 1).slice(2)}`).join(", ")})</h2>
      <p class="suave peq">Semana a semana, com as estatísticas de cada jogador só até à semana anterior e os golos esperados do modelo
      treinado só com jogos anteriores — o que a app sabia antes de cada jogo. A referência dá a mesma taxa de golo a todos os jogadores
      (só conta os minutos). ${fPct(b.golos_sem_historico)} dos golos foram de jogadores sem jogos anteriores na época (impossíveis de prever).</p>${cabMarc}`
      + linMarc("Modelo (todos os jogadores)", b.A_sem_ausencias) + linMarc("Referência: só minutos", b.referencia_minutos)
      + linMarc("Modelo com as lesões e castigos conhecidos", b.ausencias_conhecidas.com)
      + linMarc("“Se jogar” (só quem entrou em campo)", b.se_jogar) + `</table>`
      + calibracao(b.se_jogar.calibracao, "Calibração — “se jogar”")
      + (f ? `<h3>Força da equipa quando faltam jogadores</h3><p class="suave peq">Golos esperados × e<sup>β×x</sup>, com x = parte do
        contributo de golo da equipa que está lesionada ou castigada (β estimado nas outras épocas e medido na que ficou de fora).
        1X2: ${ll(f.ll_base["1x2_jogo"])} → <b class="${f.melhoria_1x2 > 0 ? "pos" : "neg"}">${ll(f.ll_ajuste["1x2_jogo"])}</b>;
        mais/menos 2,5: ${ll(f.ll_base["ou2.5_jogo"])} → ${ll(f.ll_ajuste["ou2.5_jogo"])}.
        ${f.aprovado ? `<b>Entra nas previsões</b> das 8 ligas (β = ${fN(f.beta_total, 2)}; sem jogadores em falta, nada muda).`
          : "<b>Não melhorou o suficiente</b>: as ausências só mudam os marcadores."}</p>` : "");
  } catch { /* sem relatório */ }
  try {
    const rc = await getJSON("dados/recalibracoes.json");
    if (rc.length) {
      h += `<h2>Recalibrações automáticas</h2><p class="suave peq">Quando a calibração das previsões registadas piora de forma consistente,
        o sistema testa outros parâmetros nos últimos 120 dias e só os muda se melhorarem claramente.</p>
        <table class="metricas"><tr><th>Data</th><th>Motivo</th><th>Resultado</th></tr>`
        + rc.slice().reverse().map((x) => `<tr><td>${dataHora(x.data)}</td><td class="peq">${esc(x.motivo)}</td>
          <td class="peq">${x.mudou ? `Mudou ${esc(JSON.stringify(x.antes))} → ${esc(JSON.stringify(x.melhor))}` : "Sem mudança (nenhuma alternativa era claramente melhor)"}</td></tr>`).join("")
        + `</table>`;
    }
  } catch { /* ainda sem recalibrações */ }
  return h;
}

function tabelaMetricas(ms, rotulo = "Log loss odds fecho") {
  let h = `<table class="metricas"><tr><th>Mercado</th><th>Jogos</th><th>Log loss</th><th>Brier</th><th>Erro calib.</th><th>${rotulo}</th></tr>`;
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

function calibracao(c, titulo = "Calibração (1X2, jogo)") {
  let h = `<h2>${titulo}</h2><p class="suave peq">Quando o modelo diz X%, quantas vezes acontece? Num modelo bem calibrado, as duas colunas são parecidas.</p>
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
    else if (h === "#/resultados") await vistaResultados();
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
