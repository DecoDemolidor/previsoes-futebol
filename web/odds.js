"use strict";
/* Odds introduzidas pelo utilizador (Betclic/Betano): guardadas só no telemóvel (IndexedDB). */

const OddsDB = {
  loja: "comparacoes",
  abrir() {
    return new Promise((res, rej) => {
      // versão 2: + "ausencias" (jogadores marcados à mão como ausentes, fase 7)
      const r = indexedDB.open("previsoes", 2);
      r.onupgradeneeded = () => {
        for (const n of ["comparacoes", "ausencias"]) {
          if (!r.result.objectStoreNames.contains(n)) r.result.createObjectStore(n, { keyPath: "chave" });
        }
      };
      r.onsuccess = () => res(r.result);
      r.onerror = () => rej(r.error);
    });
  },
  async _tx(modo, fn) {
    const db = await this.abrir();
    return new Promise((res, rej) => {
      const t = db.transaction(this.loja, modo);
      const pedido = fn(t.objectStore(this.loja));
      t.oncomplete = () => res(pedido ? pedido.result : undefined);
      t.onerror = () => rej(t.error);
    });
  },
  guardar(o) { return this._tx("readwrite", (s) => s.put(o)); },
  apagar(chave) { return this._tx("readwrite", (s) => s.delete(chave)); },
  todas() { return this._tx("readonly", (s) => s.getAll()); },
};

/* Probabilidades implícitas. Se o mercado for uma partição completa com todas as odds,
   remove-se a margem (normalização proporcional); senão fica 1/odd (com margem). */
function implicitas(mercado, odds) {
  const inv = odds.map((o) => (o > 1 ? 1 / o : null));
  const completo = mercado.particao && inv.every((x) => x != null);
  const soma = completo ? inv.reduce((a, b) => a + b, 0) : null;
  return { probs: inv.map((x) => (x == null ? null : completo ? x / soma : x)), semMargem: completo,
    margem: completo ? soma - 1 : null };
}

/* Valor esperado de apostar 1 unidade: p_modelo × odd − 1. */
const valorEsperado = (p, odd) => (odd > 1 ? p * odd - 1 : null);

/* Golos de cada parte a partir do resultado {int:[c,f], final:[c,f]}. */
function golosEscopo(r, e) {
  const [hi, ai] = r.int, [hf, af] = r.final;
  return e === "1p" ? [hi, ai] : e === "2p" ? [hf - hi, af - ai] : [hf, af];
}
const res1x2 = (x, y) => (x > y ? "1" : x === y ? "X" : "2");
const maisMenos = (txt, total, L) => (/^mais/i.test(txt) ? total > L : total < L);

/* A opção ganhou? true / false / null (aposta devolvida) / undefined (mercado desconhecido). */
function ganha(mid, e, op, r) {
  const [x, y] = golosEscopo(r, e);
  const t = x + y, R = res1x2(x, y), btts = x > 0 && y > 0;
  if (mid === "1x2") return op === R;
  if (mid === "dupla") return op.includes(R);
  if (mid === "dnb") return R === "X" ? null : op === R;
  if (/^ou\d/.test(mid)) return maisMenos(op, t, parseFloat(mid.slice(2)));
  if (mid.startsWith("eq_")) {
    const [, eq, L] = mid.split("_");
    return maisMenos(op, eq === "casa" ? x : y, parseFloat(L));
  }
  if (mid === "btts") return (op === "Sim") === btts;
  if (mid === "zeros_casa") return (op === "Sim") === (y === 0);
  if (mid === "zeros_fora") return (op === "Sim") === (x === 0);
  if (mid === "parimpar") return (op === "Ímpar") === (t % 2 === 1);
  if (mid.startsWith("c_1x2_ou")) {
    const [a, b] = op.split(" e ");
    return a === R && maisMenos(b, t, parseFloat(mid.slice(8)));
  }
  if (mid.startsWith("c_dupla_ou")) {
    const [a, b] = op.split(" e ");
    return a.includes(R) && maisMenos(b, t, parseFloat(mid.slice(10)));
  }
  if (mid === "c_1x2_btts") {
    const [a, b] = op.split(" e ");
    return a === R && (b === "ambas marcam") === btts;
  }
  if (mid.startsWith("c_btts_ou")) {
    const [a, b] = op.split(" e ");
    return (a === "Sim") === btts && maisMenos(b, t, parseFloat(mid.slice(9)));
  }
  const t1 = r.int[0] + r.int[1], t2 = r.final[0] + r.final[1] - t1;
  if (mid === "htft") {
    const [h, f] = op.split("/");
    return h === res1x2(r.int[0], r.int[1]) && f === res1x2(r.final[0], r.final[1]);
  }
  if (mid === "parte_mais") return op === (t1 > t2 ? "1.ª parte" : t1 === t2 ? "Igual" : "2.ª parte");
  if (mid.startsWith("duas_partes_")) {
    const i = mid.endsWith("casa") ? 0 : 1;
    return (op === "Sim") === (r.int[i] > 0 && r.final[i] - r.int[i] > 0);
  }
  if (mid === "golo_duas_partes") return (op === "Sim") === (t1 > 0 && t2 > 0);
  return undefined;
}

function exportarOdds(lista) {
  const blob = new Blob([JSON.stringify({ app: "previsoes-futebol", versao: 1, exportado_em: new Date().toISOString(), comparacoes: lista }, null, 1)],
    { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `odds-${new Date().toISOString().slice(0, 10)}.json`;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}

async function importarOdds(ficheiro) {
  const dados = JSON.parse(await ficheiro.text());
  const lista = Array.isArray(dados) ? dados : dados.comparacoes;
  if (!Array.isArray(lista)) throw new Error("ficheiro inválido");
  let n = 0;
  for (const c of lista) {
    if (c && c.chave && c.jogo && c.mercado && Array.isArray(c.opcoes)) { await OddsDB.guardar(c); n++; }
  }
  return n;
}

if (typeof module !== "undefined") module.exports = { implicitas, valorEsperado, ganha, golosEscopo };
