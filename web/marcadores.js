"use strict";
/* Marcadores e ausências (fase 7). As ausências marcadas à mão ficam só neste telemóvel (IndexedDB)
   e as probabilidades são recalculadas aqui com as mesmas contas do pipeline (pipeline/marcadores.py). */

const AusDB = { ...OddsDB, loja: "ausencias" };
AusDB.doJogo = async function (jogoId) {
  const todas = await this.todas().catch(() => []);
  return todas.filter((a) => a.jogo_id === jogoId);
};

/* λ de cada jogador = λ da equipa na parte × (1 − autogolos) × peso / Σ pesos dos disponíveis. */
function calcMarcadores(m, manuais) {
  const og = m.autogolos, p00 = m.p00, lt = m.lam_total, out = {};
  for (const [lado, e] of Object.entries(m.equipas)) {
    const disponivel = (j) => j.estado !== "fora" && !manuais.has(j.id);
    const W = e.jogadores.filter(disponivel).reduce((a, j) => a + j.peso, 0);
    out[lado] = e.jogadores.map((j) => {
      const ok = W > 0 && disponivel(j);
      const l1 = ok ? (e.lam[0] * (1 - og) * j.peso) / W : 0;
      const l2 = ok ? (e.lam[1] * (1 - og) * j.peso) / W : 0;
      const l = l1 + l2;
      const primeiro = (lt[0] > 0 ? (l1 / lt[0]) * (1 - p00[0]) : 0) + p00[0] * (lt[1] > 0 ? (l2 / lt[1]) * (1 - p00[1]) : 0);
      const pres = Math.min(1, Math.max(0.05, j.pres || 1));   // fração dos jogos em que entrou em campo
      return { j, l, jogo: 1 - Math.exp(-l), seJogar: 1 - Math.exp(-l / pres), p1: 1 - Math.exp(-l1), p2: 1 - Math.exp(-l2),
        mais2: 1 - Math.exp(-l) * (1 + l), primeiro, manual: manuais.has(j.id) };
    });
  }
  return out;
}

const NOTA_MARC = `Golos esperados da equipa (modelo de golos) repartidos pelos jogadores conforme os golos e remates à baliza por
  90 minutos nesta época (encolhidos para a média da posição) e os minutos que costumam jogar. Lesionados, castigados e os que
  marcares como ausentes ficam com 0% e a sua parte passa para os colegas. São <b>estimativas</b>: um jogador pode não ser titular.
  <b>Marcar</b> inclui a hipótese de o jogador nem entrar em campo. <b>Se jogar</b> é a probabilidade se entrar (titular ou suplente):
  é esta que se compara com a odd de "marca a qualquer momento", porque na maioria das casas a aposta é anulada se o jogador não jogar.`;

function cel(p) {
  return `<td class="${classeProb(p)}">${fPct(p)}<div class="suave peq">${fOdd(p)}</div></td>`;
}

function conteudoMarcadores(j, manuais, verTodos) {
  const m = j.marcadores;
  if (!m) {
    return `<p class="indisp">Marcadores indisponíveis para este jogo: ainda não há estatísticas de jogadores destas equipas
      (a recolha é gradual, liga a liga, nos primeiros dias) ou a competição não tem dados gratuitos de jogadores.</p>`;
  }
  const calc = calcMarcadores(m, manuais);
  const esc_ = ui.escopo;
  let h = seletorEscopo();
  for (const [lado, nome] of [["casa", j.casa], ["fora", j.fora]]) {
    if (!calc[lado]) { h += `<div class="mercado"><h3>${esc(nome)}</h3><p class="indisp">Sem estatísticas de jogadores desta equipa.</p></div>`; continue; }
    const linhas = [...calc[lado]].sort((a, b) => b.l - a.l || a.j.nome.localeCompare(b.j.nome));
    const mostrar = verTodos ? linhas : linhas.filter((x, i) => i < 12 || x.j.estado || x.manual);
    h += `<div class="mercado"><h3>${esc(nome)}</h3><table class="marc"><tr><th>Jogador</th>`
      + (esc_ === "jogo" ? `<th>Marcar</th><th>Se jogar</th><th>2+ golos</th><th>1.º a marcar</th>` : `<th>Marcar na ${esc_ === "1p" ? "1.ª" : "2.ª"} parte</th>`)
      + `<th></th></tr>`;
    for (const x of mostrar) {
      const fora = x.j.estado === "fora" || x.manual;
      const etiqueta = x.manual ? `<span class="neg">ausente (marcado por ti)</span>`
        : x.j.estado === "fora" ? `<span class="neg">${esc(x.j.motivo)}</span>`
        : x.j.estado === "duvida" ? `<span class="est">dúvida: ${esc(x.j.motivo)}</span>` : "";
      h += `<tr class="${fora ? "riscado" : ""}"><td><b>${esc(x.j.nome)}</b> <span class="suave peq">${esc(x.j.pos)} · ~${x.j.min}' · ${x.j.golos} ${x.j.golos === 1 ? "golo" : "golos"}</span>
          ${etiqueta ? `<div class="peq">${etiqueta}</div>` : ""}</td>`
        + (esc_ === "jogo" ? cel(x.jogo) + cel(x.seJogar) + cel(x.mais2) + cel(x.primeiro) : cel(esc_ === "1p" ? x.p1 : x.p2))
        + `<td>${x.j.estado === "fora" ? "" : `<button class="ligacao" data-aus="${x.j.id}" data-lado="${lado}"
            title="${x.manual ? "Voltar a contar com o jogador" : "Marcar como ausente neste jogo"}">${x.manual ? "↺" : "✕"}</button>`}</td></tr>`;
    }
    h += `</table>${linhas.length > mostrar.length ? `<button class="ligacao" data-vertodos="1">Ver todos (${linhas.length})</button>` : ""}</div>`;
  }
  if (esc_ === "jogo") {
    h += `<p class="suave peq">1.º a marcar — autogolo: ${fPct(m.primeiro_outros.autogolo)}, sem golos: ${fPct(m.primeiro_outros.sem_golos)}.</p>`;
  }
  h += `<p class="explica">${NOTA_MARC} ✕ = marcar ausente neste jogo (fica guardado só neste telemóvel; ver separador Ausências).
    As ausências marcadas à mão só mudam os marcadores, não os outros mercados.</p>`;
  if (m.notas.length) h += `<p class="suave peq">${m.notas.map(esc).join("<br>")}</p>`;
  return h;
}

function conteudoAusencias(j, manuais) {
  const m = j.marcadores;
  let h = `<div class="mercado"><h3>Lesionados e castigados</h3>`;
  if (!m) {
    h += `<p class="indisp">Indisponível para este jogo (sem dados de jogadores destas equipas).</p></div>`;
    return h;
  }
  if (m.fonte_ausencias) {
    const lst = m.ausencias;
    h += lst.length ? lst.map((a) => `<div class="estado-fonte"><b>${esc(a.nome)}</b> <span class="suave">(${esc(a.lado === "casa" ? j.casa : j.fora)})</span>
        <div class="peq ${a.estado === "fora" ? "neg" : "est"}">${a.estado === "fora" ? "fora" : "dúvida"} — ${esc(a.motivo)}</div></div>`).join("")
      : `<p class="suave">Nenhum jogador indicado.</p>`;
    h += `<p class="suave peq">Fonte: ${esc(m.fonte_ausencias)}. Fora = 0% nos marcadores; dúvida = conta normalmente (marca à mão se souberes que não joga).</p>`;
    const aus = ajusteAusencias(j);
    if (aus.length) {
      h += `<p class="ajuste">Efeito na força da equipa (já incluído em todos os mercados): ${aus.map((a) => `${esc(a.nome)} sem
        ${nf(1).format(a.fracao * 100)}% do seu contributo de golo habitual → golos esperados ${sinalPct(a.ajuste)}`).join("; ")}.
        Validado no backtesting dos marcadores (ver Fiabilidade); só conta a lista oficial e os castigos, não as ausências marcadas à mão.</p>`;
    }
  } else {
    h += `<p class="indisp">Sem lista de lesões e castigos para esta competição.</p>`;
  }
  if (m.notas.length) h += `<p class="suave peq">${m.notas.map(esc).join("<br>")}</p>`;
  h += `</div><div class="mercado"><h3>Marcados por ti neste jogo</h3>`;
  for (const [lado, nome] of [["casa", j.casa], ["fora", j.fora]]) {
    const e = m.equipas[lado];
    if (!e) continue;
    const jog = [...e.jogadores].filter((x) => x.estado !== "fora").sort((a, b) => b.peso - a.peso);
    h += `<div class="peq"><b>${esc(nome)}</b></div><div class="lista-aus">${jog.map((x) =>
      `<label class="chk"><input type="checkbox" data-aus="${x.id}" data-lado="${lado}" ${manuais.has(x.id) ? "checked" : ""}> ${esc(x.nome)}
        <span class="suave">${esc(x.pos)}</span></label>`).join("")}</div>`;
  }
  h += `<p class="suave peq">Assinala quem não vai jogar (ex.: notícias de última hora). Fica guardado só neste telemóvel e os
    marcadores são recalculados aqui. Os outros mercados não mudam.</p></div>`;
  return h;
}

async function alternarAusencia(j, id, lado, ausente) {
  const chave = `${j.id}|${id}`;
  if (ausente) {
    const x = j.marcadores.equipas[lado].jogadores.find((p) => p.id === id);
    await AusDB.guardar({ chave, jogo_id: j.id, jogador_id: id, nome: x ? x.nome : String(id),
      equipa: lado === "casa" ? j.casa : j.fora, jogo: `${j.casa} – ${j.fora}`, data: j.data, criado: new Date().toISOString() });
  } else {
    await AusDB.apagar(chave);
  }
}
