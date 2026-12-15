// Casca do MangueTLS: barra de passos, painel lateral, avisos e vista 3D. Cada passo e um modulo em passos/<id>.js.
import { api } from "./api.js";
import { criaVista } from "./vista.js";
const fmt = (v, d) => Number(v).toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d });

const PASSOS = [
  { id: "abrir", nome: "Abrir", ajuda: "<b>Passo 1.</b> Escolha o arquivo da nuvem (E57, LAS ou LAZ). A primeira leitura demora; nas próximas o projeto abre pelo cache." },
  { id: "recorte", nome: "Recortar", ajuda: "<b>Passo 2.</b> Marque a área da parcela. Tudo fora do recorte é ignorado nos passos seguintes." },
  { id: "solo", nome: "Solo", ajuda: "<b>Passo 3.</b> Calcule o solo (MDT) para obter a altura de cada ponto acima do chão." },
  { id: "classes", nome: "Classes", ajuda: "<b>Passo 4.</b> Separação em solo, folhas e galhos, tronco e raiz. Ainda não disponível nesta versão." },
  { id: "arvores", nome: "Árvores", ajuda: "<b>Passo 5.</b> Detecte os troncos, meça o DAP e revise cada árvore. Use a faixa de altura da vista 3D para ver os troncos sem a copa." },
  { id: "relatorio", nome: "Relatório", ajuda: "<b>Passo 6.</b> Gere o relatório e exporte os arquivos da parcela." },
];

const el = (id) => document.getElementById(id);

// ---------------------------------------------------------------- avisos
export function avisa(msg, tipo = "info") {
  const d = document.createElement("div");
  d.className = "aviso " + (tipo === "aviso" ? "aviso-amarelo" : tipo);
  d.textContent = msg;
  d.title = "Clique para fechar";
  const some = () => d.remove();
  d.addEventListener("click", some);
  el("avisos").appendChild(d);
  setTimeout(some, tipo === "erro" ? 12000 : 6000);
}

// ---------------------------------------------------------------- estado e vista
const estado = { projeto: null, recorte: null, arvores: [], solo: false, passo: null };
let limpaPasso = null;   // função de limpeza que monta() do passo atual devolve (tira da cena o que o passo desenhou)
let cena = null;

try {
  cena = criaVista(el("vista"), { api, avisa });
} catch (e) {
  console.error(e);
}

function ctx(painel) {
  return { api, cena, painel, estado, avisa, vaiPara };
}

async function vaiPara(id) {
  const passo = PASSOS.find((p) => p.id === id);
  if (!passo) return;
  if (typeof limpaPasso === "function") {
    try { limpaPasso(); } catch (e) { console.error(e); }
  }
  limpaPasso = null;
  estado.passo = id;
  document.querySelectorAll("#passos button").forEach((b) => b.classList.toggle("ativo", b.dataset.id === id));
  el("ajuda").innerHTML = passo.ajuda;
  const painel = el("painel");
  painel.innerHTML = "";
  try {
    const mod = await import(`./passos/${id}.js`);
    const limpa = await mod.monta(ctx(painel));
    if (estado.passo === id && typeof limpa === "function") limpaPasso = limpa;
    else if (typeof limpa === "function") limpa();   // o usuário já trocou de passo enquanto este montava
  } catch (e) {
    console.error(e);
    avisa(`Não foi possível montar o passo "${passo.nome}": ${e.message}`, "erro");
  }
}

function montaBarraPassos() {
  const nav = el("passos");
  PASSOS.forEach((p, i) => {
    const b = document.createElement("button");
    b.dataset.id = p.id;
    b.innerHTML = `<span class="num">${i + 1}</span>${p.nome}`;
    b.addEventListener("click", () => vaiPara(p.id));
    nav.appendChild(b);
  });
}

// ---------------------------------------------------------------- controles da vista
function montaControlesVista() {
  document.querySelectorAll("#g-cor button").forEach((b) => {
    b.addEventListener("click", async () => {
      const modo = b.dataset.modo;
      try {
        await cena.trocaModo(modo);
        document.querySelectorAll("#g-cor button").forEach((x) => x.classList.toggle("ativo", x === b));
        if (modo === "altura_norm" && !estado.solo) avisa("Calcule o solo (passo 3) para colorir pela altura acima do chão.", "aviso");
        if (modo === "classe") avisa("A separação em classes ainda não foi feita (passo 4); os pontos aparecem sem classe.", "aviso");
        if (modo === "arvore" && !estado.arvores.length) avisa("Nenhuma árvore detectada ainda (passo 5).", "aviso");
      } catch (e) { avisa(e.message, "erro"); }
    });
  });

  // Cor real e Intensidade dependem do arquivo aberto.
  const botaoModo = (m) => document.querySelector(`#g-cor button[data-modo="${m}"]`);
  const liga = (m, tem, texto) => {
    const b = botaoModo(m);
    b.disabled = !tem;
    b.title = tem ? "" : texto;
  };
  const atualizaBotoesCor = (r) => {
    liga("rgb", r && r.tem_cor, r ? "Este arquivo não tem cor" : "Abra uma nuvem primeiro");
    liga("intensidade", r && r.tem_intensidade, r ? "Este arquivo não tem intensidade" : "Abra uma nuvem primeiro");
    // Um modo que o novo arquivo não tem volta para a altura, antes de a amostra ser pedida.
    const m = cena.estado.modo;
    if ((m === "rgb" && !(r && r.tem_cor)) || (m === "intensidade" && !(r && r.tem_intensidade))) {
      cena.estado.modo = "altura";
      cena.aoModo("altura");
    }
  };
  atualizaBotoesCor(null);
  window.addEventListener("mangue:projeto", (e) => atualizaBotoesCor(e.detail));

  const mn = el("clip-min"), mx = el("clip-max"), txt = el("clip-txt");
  let zlo = 0, zhi = 1;
  const atualiza = () => {
    let a = parseFloat(mn.value), b = parseFloat(mx.value);
    if (a > b) { if (document.activeElement === mn) { b = a; mx.value = b; } else { a = b; mn.value = a; } }
    const tudo = a <= parseFloat(mn.min) && b >= parseFloat(mx.max);
    txt.textContent = tudo ? "tudo" : `${fmt(a, 1)} a ${fmt(b, 1)} m`;
    cena.setClipAltura(tudo ? -1e9 : zlo + a, tudo ? 1e9 : zlo + b);
  };
  mn.addEventListener("input", atualiza);
  mx.addEventListener("input", atualiza);
  el("clip-reset").addEventListener("click", () => { mn.value = mn.min; mx.value = mx.max; atualiza(); });
  cena.aoModo = (modo) => document.querySelectorAll("#g-cor button").forEach((x) => x.classList.toggle("ativo", x.dataset.modo === modo));   // também quando um passo troca o modo
  el("tam").addEventListener("input", (e) => cena.setTamanho(parseFloat(e.target.value)));
  el("v-cima").addEventListener("click", () => cena.olhaDeCima());
  el("v-enq").addEventListener("click", () => cena.enquadra());

  cena.aoEnquadrar = ({ zlo: lo, zhi: hi }) => {
    zlo = lo; zhi = hi;
    const alt = Math.max(hi - lo, 1);
    mn.min = mx.min = 0; mn.max = mx.max = alt.toFixed(1);
    mn.value = 0; mx.value = alt.toFixed(1);
    atualiza();
  };
  cena.aoRegiao = (r) => { el("vista-info").textContent = `Detalhe: ${r.n.toLocaleString("pt-BR")} de ${r.total.toLocaleString("pt-BR")} pontos na área visível`; };
}

// ---------------------------------------------------------------- inicio
montaBarraPassos();
if (cena) {
  montaControlesVista();
  window.__mangue = { cena, estado, api };
} else {
  avisa("A vista 3D não pôde ser iniciada neste navegador.", "erro");
}

// Quando um passo carrega a nuvem, o painel avisa por este evento.
cena && (cena.aoCarregar = (cab) => {
  el("vazio").style.display = "none";
  el("vista-info").textContent = `${cab.n.toLocaleString("pt-BR")} pontos na tela (${cab.so_recorte ? "recorte" : "nuvem"}: ${cab.total.toLocaleString("pt-BR")})`;
});
window.addEventListener("mangue:projeto", (e) => {
  estado.projeto = e.detail;
  el("projeto-nome").textContent = e.detail && e.detail.id ? `Projeto: ${e.detail.pasta ? e.detail.pasta.split(/[\\/]/).filter(Boolean).pop() : e.detail.id}` : "Nenhuma nuvem aberta";
});

vaiPara("abrir");
