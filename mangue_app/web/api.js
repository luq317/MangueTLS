// Funcoes de acesso ao servidor local. Todas devolvem promessas e lancam Error com mensagem em portugues.
async function leJson(resp) {
  let corpo = null;
  const txt = await resp.text();
  try { corpo = txt ? JSON.parse(txt) : null; } catch (e) { corpo = null; }
  if (!resp.ok) {
    let msg = corpo && (corpo.erro || corpo.detail);
    if (typeof msg !== "string") msg = `O servidor respondeu com erro ${resp.status}.`;
    const e = new Error(msg);
    e.codigo = resp.status;
    throw e;
  }
  return corpo;
}

async function pede(metodo, caminho, corpo) {
  const opc = { method: metodo, headers: {} };
  if (corpo !== undefined) {
    opc.headers["Content-Type"] = "application/json";
    opc.body = JSON.stringify(corpo);
  }
  let resp;
  try {
    resp = await fetch(caminho, opc);
  } catch (e) {
    throw new Error("Não foi possível falar com o servidor local. Ele ainda está aberto? Se a janela do programa foi fechada, abra-o de novo.");
  }
  return leJson(resp);
}

// Tempo decorrido em texto curto: "12 s" ou "1 min 12 s".
export function duracao(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
}

// "<mensagem> — 45% — 1 min 12 s", com o tempo contado no navegador a partir de t0.
function textoProgresso(t, t0) {
  const partes = [];
  if (t.mensagem) partes.push(t.mensagem);
  if (t.progresso != null) partes.push(`${Math.round(t.progresso * 100)}%`);
  partes.push(duracao(Date.now() - t0));
  return partes.join(" — ");
}

export const api = {
  get: (c) => pede("GET", c),
  post: (c, corpo) => pede("POST", c, corpo === undefined ? {} : corpo),
  patch: (c, corpo) => pede("PATCH", c, corpo),

  inicio: () => pede("GET", "/api/inicio"),
  abrir: (corpo) => pede("POST", "/api/projeto/abrir", corpo),
  recorte: (corpo) => pede("POST", "/api/recorte", corpo),
  sugestaoRecorte: (area, quadrado = true) => pede("GET", `/api/recorte/sugestao?area_m2=${area}&quadrado=${quadrado}`),
  solo: () => pede("POST", "/api/solo", {}),
  detectar: () => pede("POST", "/api/detectar", {}),
  arvores: () => pede("GET", "/api/arvores"),
  raizes: () => pede("GET", "/api/raizes"),
  classificar: () => pede("POST", "/api/classificar", {}),
  resumo: () => pede("GET", "/api/resumo"),
  juntar: (ids) => pede("POST", "/api/juntar", { ids }),
  separar: (id) => pede("POST", "/api/separar", { id }),
  desfazer: () => pede("POST", "/api/desfazer", {}),
  arquivos: (pasta) => pede("GET", "/api/arquivos" + (pasta ? `?pasta=${encodeURIComponent(pasta)}` : "")),
  projetos: () => pede("GET", "/api/projetos"),
  escolherArquivo: (tipo, inicial) => pede("POST", "/api/escolher-arquivo", { tipo, inicial }),
  camadas: (caminho) => pede("GET", `/api/nuvem/camadas?caminho=${encodeURIComponent(caminho)}`),
  registro: (evento, segundos) => pede("POST", "/api/registro", { evento, segundos }),
  salvarRecorte: () => pede("POST", "/api/recorte/salvar", {}),
  exportar: (corpo) => pede("POST", "/api/exportar", corpo || {}),

  // Espera uma tarefa em segundo plano; chama onProgresso({progresso, mensagem, texto}) e devolve o resultado.
  // texto = mensagem, porcentagem e tempo decorrido desde t0 (padrão: agora).
  async tarefa(tid, onProgresso, t0 = Date.now()) {
    for (;;) {
      const t = await pede("GET", `/api/tarefa/${tid}`);
      t.texto = textoProgresso(t, t0);
      if (onProgresso) onProgresso(t);
      if (t.estado === "concluida" || t.estado === "ok" || t.estado === "pronta") return t.resultado;
      if (t.estado === "erro" || t.estado === "falhou") {
        const e = new Error(t.mensagem || "A tarefa falhou.");
        e.codigo = t.codigo;
        throw e;
      }
      await new Promise((r) => setTimeout(r, 400));
    }
  },

  // Nuvem em binario (ver mangue_app/FORMATO.md). Devolve {cab, xyz (Float32Array)} e valor (Uint8Array) ou, no modo rgb, rgb (Uint8Array, n*3 intercalado).
  async binario(caminho, sinal) {
    let resp;
    try {
      resp = await fetch(caminho, { signal: sinal });
    } catch (e) {
      if (e.name === "AbortError") throw e;
      throw new Error("Não foi possível falar com o servidor local.");
    }
    if (!resp.ok) return leJson(resp);
    const buf = await resp.arrayBuffer();
    const i = new Uint8Array(buf).indexOf(10);
    const cab = JSON.parse(new TextDecoder().decode(buf.slice(0, i)));
    const xyz = new Float32Array(buf.slice(i + 1, i + 1 + cab.n * 12));
    const ini = i + 1 + cab.n * 12;
    if (cab.campos.includes("r")) return { cab, xyz, rgb: new Uint8Array(buf.slice(ini, ini + cab.n * 3)) };
    return { cab, xyz, valor: new Uint8Array(buf.slice(ini, ini + cab.n)) };
  },
  classesAmostra: (sinal) => api.binario("/api/classes_amostra", sinal),
  amostra: (n, modo, sinal, soRecorte = false) =>
    api.binario(`/api/nuvem/amostra?n=${n}&modo=${modo}${soRecorte ? "&recorte=1" : ""}`, sinal),
  regiao: (x0, y0, x1, y1, n, modo, sinal, soRecorte = false) =>
    api.binario(`/api/nuvem/regiao?x0=${x0}&y0=${y0}&x1=${x1}&y1=${y1}&n=${n}&modo=${modo}${soRecorte ? "&recorte=1" : ""}`, sinal),
};
