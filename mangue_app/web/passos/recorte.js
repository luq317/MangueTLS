// Passo 2: recortar a parcela. Retângulo (arrastar o mouse) ou polígono (um clique por vértice) desenhados na vista de cima,
// cantos digitados ou de um CSV (x,y), ou sugestão automática. A faixa clara e o escurecimento fora do recorte vêm de
// cena.desenhaRecorte; depois de "Aplicar" a vista mostra só o que está dentro (com o botão "Mostrar tudo").
import { retanguloDosCampos } from "./recorte_numeros.js";
const fmt = (v, d) => Number(v).toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d });
const PX_ALCA = 12;      // raio de captura das alças, em pixels da tela
const PX_MIN_ARRASTO = 5;  // arrasto menor que isso é só um clique

export function monta(ctx) {
  const { api, cena, painel, estado, avisa } = ctx;
  const T = cena && cena.THREE;
  let modo = null;            // "retangulo" | "poligono" | null
  let pontos = [];            // vértices do polígono em andamento (coordenadas locais)
  let arrasto = null;         // {tipo: "desenho", a, b, aPx, id} | {tipo: "alca", i, antes, id}
  function completa(r) {   // o recorte vindo de "abrir" traz só cx, cy, w, h, ang
    if (!r || r.cantos) return r;
    const a = (r.ang * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a);
    const cantos = r.poligono || [[-r.w / 2, -r.h / 2], [r.w / 2, -r.h / 2], [r.w / 2, r.h / 2], [-r.w / 2, r.h / 2]].map(([x, y]) => [r.cx + x * c - y * s, r.cy + x * s + y * c]);
    return { ...r, cantos, area_m2: r.area_m2 ?? r.w * r.h };
  }
  let atual = completa(estado.recorte) || null;   // último recorte conhecido (resposta de /api/recorte)
  let proposto = null;        // recorte sugerido ou desenhado, ainda não aplicado: {cantos, poligono?, cx, cy, w, h, ang}

  painel.innerHTML = `
    <div class="nota">Escolha a parcela na vista de cima: arraste para desenhar um retângulo, clique vértice a vértice para um polígono,
    digite os cantos, importe um CSV ou peça uma sugestão. Arraste os quadradinhos brancos dos cantos para ajustar.
    O recorte só vale depois de <b>Aplicar</b>. <b>Esc</b> cancela o desenho.</div>
    <div id="rc-faixa" class="aviso-caixa" hidden><span id="rc-faixa-txt"></span> <button id="rc-tudo">Mostrar tudo</button></div>
    <div class="grupo">
      <button id="rc-ret">Desenhar retângulo</button>
      <button id="rc-pol">Desenhar polígono</button>
      <button id="rc-fechar" hidden>Fechar polígono</button>
      <button id="rc-cancela" hidden>Cancelar desenho</button>
    </div>
    <div class="nota" id="rc-dica"></div>
    <div class="grupo">
      <label for="rc-area">Área da sugestão (m²)</label>
      <input id="rc-area" type="number" min="1" step="5" value="225">
      <button id="rc-sug">Sugerir área</button>
    </div>
    <div class="grupo">
      <label for="rc-coord">Sistema de coordenadas dos cantos (CSV e caixa Cantos)</label>
      <select id="rc-coord">
        <option value="utm">Coordenadas do arquivo (mesmo sistema da nuvem)</option>
        <option value="local">Coordenadas locais do app</option>
      </select>
      <label for="rc-csv">Importar cantos de um CSV (colunas x,y)</label>
      <input id="rc-csv" type="file" accept=".csv,.txt">
    </div>
    <details id="rc-cantos"><summary>Cantos (x, y)</summary>
      ${[0, 1, 2, 3].map((k) => `<div class="grupo"><span>${k + 1}</span> <input id="rc-c${k}x" type="number" step="any" aria-label="Canto ${k + 1}, x"> <input id="rc-c${k}y" type="number" step="any" aria-label="Canto ${k + 1}, y"></div>`).join("")}
      <button id="rc-usa-cantos">Usar estes cantos</button>
    </details>
    <details id="rc-fino"><summary>Ajustar o retângulo por números</summary>
      <label>Centro x <input id="rc-cx" type="number" step="0.1"></label>
      <label>Centro y <input id="rc-cy" type="number" step="0.1"></label>
      <label>Largura (m) <input id="rc-w" type="number" step="0.1" min="0.1"></label>
      <label>Altura (m) <input id="rc-h" type="number" step="0.1" min="0.1"></label>
      <label>Ângulo (graus) <input id="rc-ang" type="number" step="1"></label>
      <button id="rc-num">Usar estes números</button>
    </details>
    <div class="grupo">
      <button id="rc-aplicar" class="principal" disabled>Aplicar recorte</button>
      <button id="rc-desfaz">Desfazer</button>
    </div>
    <div id="rc-info" class="nota"></div>
    <div class="grupo">
      <button id="rc-salvar" disabled>Salvar recorte como arquivo (LAZ)</button>
      <progress id="rc-salvar-prog" max="1" value="0" hidden></progress>
    </div>
    <div id="rc-salvar-msg" class="nota" aria-live="polite"></div>
    <button id="rc-seguir" class="principal">Ir para o passo 3: Solo e altura</button>`;
  const q = (s) => painel.querySelector(s);
  const dica = q("#rc-dica"), info = q("#rc-info"), btnAplicar = q("#rc-aplicar");
  const btnSalvar = q("#rc-salvar"), progSalvar = q("#rc-salvar-prog"), msgSalvar = q("#rc-salvar-msg");
  let salvando = false;

  // ---------- desenho sobre a nuvem (faixa clara, escurecimento e alças ficam em cena.desenhaRecorte)
  function zPlano() { return (cena && cena.estado && cena.estado.zlo) || 0; }
  function retDe(cx, cy, w, h, ang) {
    const a = (ang * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a);
    return [[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]].map(([x, y]) => [cx + x * c - y * s, cy + x * s + y * c]);
  }
  function propostoRet(cx, cy, w, h, ang) {
    return { cantos: retDe(cx, cy, w, h, ang), area_m2: w * h, pontos_dentro: null, cx, cy, w, h, ang, corpo: { cx, cy, w, h, ang } };
  }
  function propostoPol(cantos) {
    return { cantos, poligono: cantos, area_m2: areaPoligono(cantos), pontos_dentro: null, cx: 0, cy: 0, w: 0, h: 0, ang: 0, corpo: { poligono: cantos } };
  }
  const deAtual = (r) => (r.poligono ? propostoPol(r.cantos.map((c) => c.slice())) : { ...propostoRet(r.cx, r.cy, r.w, r.h, r.ang), cantos: r.cantos.map((c) => c.slice()) });
  const caixaDe = (a, b) => [[a[0], a[1]], [b[0], a[1]], [b[0], b[1]], [a[0], b[1]]];
  function limpaDesenho() { if (cena && cena.limpaRecorte) cena.limpaRecorte(); }
  function redesenha() {
    if (!cena || !cena.desenhaRecorte) return;
    const emDesenho = !!modo || (arrasto && arrasto.tipo === "desenho");
    const soRecorte = !!(cena.estado && cena.estado.soRecorte);
    cena.desenhaRecorte(atual && atual.cantos, { estado: "aplicado", escurece: !proposto && !emDesenho && !soRecorte, alcas: !proposto && !modo });
    cena.desenhaRecorte(proposto && proposto.cantos, { estado: "proposto", escurece: true, alcas: !modo });
    if (arrasto && arrasto.tipo === "desenho") cena.desenhaRecorte(caixaDe(arrasto.a, arrasto.b), { estado: "desenho", escurece: true });
    else if (modo === "poligono" && pontos.length) cena.desenhaRecorte(pontos, { estado: "desenho", aberto: true, escurece: false });
    else cena.desenhaRecorte(null, { estado: "desenho" });
    if (cena.pedeQuadro) cena.pedeQuadro();
  }

  // Faixa "Mostrando só o recorte" e as duas formas de carregar a vista.
  function atualizaFaixa() {
    const so = !!(cena && cena.estado && cena.estado.soRecorte);
    q("#rc-faixa").hidden = !so;
    if (so) q("#rc-faixa-txt").textContent = `Mostrando só o recorte: ${Number(cena.estado.totalAmostra || 0).toLocaleString("pt-BR")} pontos.`;
  }
  async function carregaVista(soRecorte) {
    if (!cena || !cena.carregaAmostra) return;
    try { await cena.carregaAmostra(3000000, false, { soRecorte }); }
    catch (e) { if (e.name !== "AbortError") avisa(e.message, "erro"); }
    atualizaFaixa(); redesenha();
  }
  const mostrarTudo = () => { const p = carregaVista(false); atualizaFaixa(); return p; };   // a bandeira muda já, a faixa some logo
  function deixaVerTudo() { if (cena && cena.estado && cena.estado.soRecorte) mostrarTudo(); }   // para ajustar é preciso ver fora do recorte

  function mostra(semAng) {
    const r = proposto || atual;
    btnAplicar.textContent = !proposto && atual ? "Recorte aplicado" : "Aplicar recorte";
    btnAplicar.disabled = !proposto;
    btnSalvar.disabled = !!proposto || !atual || salvando;   // só há o que salvar com um recorte aplicado
    preencheCantos();
    if (!r) { info.textContent = "Ainda sem recorte (o padrão é uma janela de 15 m × 15 m no centro da nuvem)."; return; }
    info.innerHTML = `${proposto ? "<b>Proposto (não aplicado)</b>" : "<b>Recorte aplicado</b>"}: área <b>${r.area_m2.toLocaleString("pt-BR", { maximumFractionDigits: 1 })} m²</b>` +
      (r.pontos_dentro != null ? `, ${r.pontos_dentro.toLocaleString("pt-BR")} pontos dentro` : "") +
      (r.poligono ? `, polígono de ${r.poligono.length} vértices` : `, retângulo ${fmt(r.w, 1)} × ${fmt(r.h, 1)} m, ${r.ang.toFixed(0)}°`);
    if (!r.poligono) { q("#rc-cx").value = r.cx.toFixed(2); q("#rc-cy").value = r.cy.toFixed(2); q("#rc-w").value = r.w.toFixed(2); q("#rc-h").value = r.h.toFixed(2); if (!semAng) q("#rc-ang").value = r.ang.toFixed(1); }
  }
  // A caixa Cantos mostra os 4 cantos no sistema escolhido; o servidor faz a conversão inversa ao receber (coordenadas: "utm").
  function origemSel() { return q("#rc-coord").value === "utm" && cena && cena.estado.origin ? cena.estado.origin : [0, 0]; }
  function preencheCantos() {
    const r = proposto || atual, c = r && r.cantos && r.cantos.length === 4 ? r.cantos : null;
    const o = origemSel();
    for (let k = 0; k < 4; k++) {
      q(`#rc-c${k}x`).value = c ? (c[k][0] + o[0]).toFixed(2) : "";
      q(`#rc-c${k}y`).value = c ? (c[k][1] + o[1]).toFixed(2) : "";
    }
  }

  // ---------- mouse na vista de cima
  function mundo(ev) {
    const c = cena.canvas, r = c.getBoundingClientRect();
    const ndc = new T.Vector2(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    const ray = new T.Raycaster(); ray.setFromCamera(ndc, cena.camera);
    const plano = new T.Plane(new T.Vector3(0, 0, 1), -zPlano());
    const p = new T.Vector3();
    return ray.ray.intersectPlane(plano, p) ? [p.x, p.y] : null;
  }
  function alcaPerto(ev) {   // índice do canto a até PX_ALCA pixels do mouse, ou -1
    const r = proposto || atual;
    if (!r || !r.cantos || !cena.cantoNaTela) return -1;
    let melhor = -1, dMelhor = PX_ALCA;
    r.cantos.forEach((c, i) => {
      const [px, py] = cena.cantoNaTela(c[0], c[1]);
      const d = Math.hypot(ev.clientX - px, ev.clientY - py);
      if (d <= dMelhor) { melhor = i; dMelhor = d; }
    });
    return melhor;
  }
  function moveAlca(i, p) {
    if (proposto.poligono) {   // polígono: só o vértice
      const cantos = proposto.cantos.map((c) => c.slice()); cantos[i] = p;
      proposto = propostoPol(cantos);
    } else {   // retângulo: o canto oposto (guardado no começo do arrasto) fica parado e o ângulo se mantém
      const o = arrasto.fixo, a = (arrasto.ang * Math.PI) / 180;
      const u = [Math.cos(a), Math.sin(a)], v = [-Math.sin(a), Math.cos(a)];
      const d = [p[0] - o[0], p[1] - o[1]];
      const lado = (x) => (Math.abs(x) < 0.1 ? (x < 0 ? -0.1 : 0.1) : x);   // lado mínimo de 0,1 m, com o sinal do arrasto
      const du = lado(d[0] * u[0] + d[1] * u[1]), dv = lado(d[0] * v[0] + d[1] * v[1]);
      const cx = o[0] + (du * u[0] + dv * v[0]) / 2, cy = o[1] + (du * u[1] + dv * v[1]) / 2;
      proposto = propostoRet(cx, cy, Math.abs(du), Math.abs(dv), arrasto.ang);
    }
    mostra(); redesenha();
  }

  let baixo = null;
  function inicia(a, ev) {
    arrasto = { ...a, id: ev.pointerId };
    cena.travaCamera(true);
    try { cena.canvas.setPointerCapture(ev.pointerId); } catch (e) { /* sem captura, o pointerup da janela encerra */ }
  }
  // Roda na fase de captura do contêiner, antes dos controles da câmera, e impede que eles vejam o clique quando é nosso.
  function aoBaixar(ev) {
    if (ev.target !== cena.canvas || ev.button !== 0) return;
    baixo = [ev.clientX, ev.clientY];
    if (modo === "retangulo") {
      const a = mundo(ev);
      if (!a) return;
      ev.stopPropagation(); ev.preventDefault();
      inicia({ tipo: "desenho", a, b: a, aPx: baixo }, ev);
    } else if (!modo) {
      const i = alcaPerto(ev);
      if (i < 0) return;
      ev.stopPropagation(); ev.preventDefault();
      const antes = proposto;
      deixaVerTudo();
      if (!proposto) proposto = deAtual(atual);
      inicia({ tipo: "alca", i, antes, fixo: proposto.cantos[(i + 2) % 4].slice(), ang: proposto.ang }, ev);
      mostra(); redesenha();
    }
  }
  function aoMover(ev) {
    if (!arrasto) { cena.canvas.style.cursor = modo ? "crosshair" : alcaPerto(ev) >= 0 ? "move" : ""; return; }
    const p = mundo(ev);
    if (!p) return;
    if (arrasto.tipo === "desenho") { arrasto.b = p; redesenha(); }
    else moveAlca(arrasto.i, p);
  }
  // Termina o arrasto de qualquer jeito (soltar, cancelar, perder a captura, Esc): sempre libera a câmera e sai do modo de desenho.
  function fimArrasto(ev, cancelado) {
    const a = arrasto;
    if (!a) return;
    arrasto = null;
    try { cena.canvas.releasePointerCapture(a.id); } catch (e) { /* já liberada */ }
    cena.travaCamera(false);
    if (a.tipo === "alca") {
      if (cancelado) proposto = a.antes;
      mostra(); redesenha();
      return;
    }
    const b = !cancelado && ev && ev.type === "pointerup" ? mundo(ev) || a.b : a.b;
    const curto = !ev || Math.hypot(ev.clientX - a.aPx[0], ev.clientY - a.aPx[1]) < PX_MIN_ARRASTO;
    const w = Math.abs(b[0] - a.a[0]), h = Math.abs(b[1] - a.a[1]);
    para();
    if (cancelado) { redesenha(); return; }
    if (curto || w < 0.1 || h < 0.1) { avisa("Arraste do canto de uma parcela até o canto oposto, sem soltar o botão.", "aviso"); redesenha(); return; }
    proposto = propostoRet((a.a[0] + b[0]) / 2, (a.a[1] + b[1]) / 2, w, h, 0);
    mostra(); redesenha();
  }
  const aoSoltar = (ev) => { if (arrasto) fimArrasto(ev, false); else aoClicarPoligono(ev); };
  const aoCancelar = (ev) => fimArrasto(ev, true);
  const aoPerderCaptura = (ev) => fimArrasto(ev, true);
  const aoSoltarJanela = (ev) => { if (arrasto) fimArrasto(ev, false); };
  const aoSairJanela = () => fimArrasto(null, true);
  function aoTecla(ev) {
    if (ev.key !== "Escape" || (!modo && !arrasto)) return;
    fimArrasto(null, true);
    if (modo) { para(); redesenha(); }
  }
  function aoClicarPoligono(ev) {   // polígono: clique sem arrastar (arrastar gira a câmera)
    if (modo !== "poligono" || !baixo || Math.hypot(ev.clientX - baixo[0], ev.clientY - baixo[1]) > 4) return;
    const p = mundo(ev);
    if (!p) return;
    pontos.push(p);
    dica.textContent = `${pontos.length} vértice(s). Clique no próximo ou em "Fechar polígono" (mínimo 3).`;
    redesenha();
  }
  const canvas = cena && cena.canvas, contem = canvas && canvas.parentElement;
  function ligaMouse(liga) {
    if (!canvas) return;
    const f = liga ? "addEventListener" : "removeEventListener";
    contem[f]("pointerdown", aoBaixar, true);
    canvas[f]("pointermove", aoMover); canvas[f]("pointerup", aoSoltar); canvas[f]("pointercancel", aoCancelar); canvas[f]("lostpointercapture", aoPerderCaptura);
    window[f]("pointerup", aoSoltarJanela); window[f]("blur", aoSairJanela); document[f]("keydown", aoTecla);
  }
  function comeca(m) {
    if (!cena || !T) { avisa("A vista 3D não está disponível.", "erro"); return; }
    fimArrasto(null, true);
    deixaVerTudo();
    modo = m; pontos = []; proposto = null;
    cena.olhaDeCima();
    if (m === "retangulo") cena.travaCamera(true);
    canvas.style.cursor = "crosshair";
    q("#rc-fechar").hidden = m !== "poligono"; q("#rc-cancela").hidden = false;
    dica.textContent = m === "retangulo" ? "Arraste na vista, de um canto da parcela ao canto oposto. Esc cancela." : "Clique em cada vértice da parcela, em ordem.";
    mostra(); redesenha();
  }
  function para() {
    modo = null; pontos = [];
    q("#rc-fechar").hidden = true; q("#rc-cancela").hidden = true; dica.textContent = "";
    if (cena && cena.travaCamera) cena.travaCamera(false);
    if (canvas) canvas.style.cursor = "";
  }
  async function termina(cantos) {
    para();
    await propoe(cantos);
  }

  // ---------- servidor
  // Pré-visualização: o servidor só calcula área e pontos dentro quando o recorte é aplicado; aqui calculamos a área no navegador
  // e guardamos o contorno proposto até o "Aplicar".
  function areaPoligono(p) { let s = 0; for (let i = 0; i < p.length; i++) { const a = p[i], b = p[(i + 1) % p.length]; s += a[0] * b[1] - b[0] * a[1]; } return Math.abs(s) / 2; }
  async function propoe(cantos, extra = {}) {
    proposto = { ...propostoPol(cantos), ...extra };
    mostra(); redesenha();
  }
  async function aplicar() {
    if (!proposto) return;
    btnAplicar.disabled = true;
    try {
      const corpo = proposto.corpo || { poligono: proposto.cantos };
      const r = await api.recorte(corpo);
      atual = r; estado.recorte = r; estado.solo = false; proposto = null;
      mostra(); redesenha();
      avisa("Recorte aplicado. Rode o solo de novo (passo 3).", "ok");
    } catch (e) { avisa(e.message, "erro"); btnAplicar.disabled = false; return; }
    if (cena && cena.enquadraCaixa) cena.enquadraCaixa(atual.cantos);   // vista de cima ajustada ao recorte
    await carregaVista(true);   // a vista passa a mostrar só o que está dentro
  }
  // Cantos vindos de um CSV: o servidor converte do sistema escolhido e aplica; a vista fica só com o recorte.
  async function aplicaPoligono(pts) {
    const r = await api.recorte({ poligono: pts, coordenadas: q("#rc-coord").value });
    atual = r; estado.recorte = r; estado.solo = false; proposto = null;
    mostra(); redesenha();
    if (cena && cena.enquadraCaixa) cena.enquadraCaixa(atual.cantos);
    await carregaVista(true);
    return r;
  }

  q("#rc-ret").addEventListener("click", () => comeca("retangulo"));
  q("#rc-pol").addEventListener("click", () => comeca("poligono"));
  q("#rc-cancela").addEventListener("click", () => { fimArrasto(null, true); para(); redesenha(); });
  q("#rc-tudo").addEventListener("click", mostrarTudo);
  q("#rc-coord").addEventListener("change", preencheCantos);
  q("#rc-usa-cantos").addEventListener("click", async () => {
    const v = [0, 1, 2, 3].map((k) => [parseFloat(q(`#rc-c${k}x`).value), parseFloat(q(`#rc-c${k}y`).value)]);
    if (!v.every((c) => Number.isFinite(c[0]) && Number.isFinite(c[1]))) { avisa("Preencha x e y dos 4 cantos com números.", "aviso"); return; }
    const r = proposto || atual, o = origemSel();
    deixaVerTudo();
    if (r && !r.poligono && r.cantos.length === 4 && r.cantos.every((c, k) => Math.abs(c[0] + o[0] - v[k][0]) < 0.006 && Math.abs(c[1] + o[1] - v[k][1]) < 0.006)) {
      proposto = proposto || deAtual(atual);   // os campos ainda descrevem o retângulo atual: continua retângulo
    } else {
      proposto = propostoPol(v.map((c) => [c[0] - o[0], c[1] - o[1]]));   // o mesmo deslocamento da caixa Cantos (arquivo -> local)
    }
    mostra(); redesenha(); cena.olhaDeCima();
  });
  q("#rc-fechar").addEventListener("click", () => {
    if (pontos.length < 3) { avisa("O polígono precisa de pelo menos 3 vértices.", "aviso"); return; }
    termina(pontos.slice());
  });
  btnAplicar.addEventListener("click", aplicar);
  btnSalvar.addEventListener("click", async () => {
    salvando = true; btnSalvar.disabled = true; progSalvar.hidden = false; progSalvar.value = 0; msgSalvar.textContent = "Iniciando…";
    try {
      const { tarefa } = await api.salvarRecorte();
      const r = await api.tarefa(tarefa, (t) => { progSalvar.value = t.progresso || 0; msgSalvar.textContent = t.texto; });
      const nome = String(r.caminho).split(/[\\/]/).pop();
      msgSalvar.innerHTML = "";
      const b = document.createElement("b"); b.textContent = r.caminho;
      const a = document.createElement("a"); a.href = `/api/exportacao/${encodeURIComponent(nome)}`; a.textContent = "Baixar o arquivo"; a.download = nome;
      msgSalvar.append("Recorte salvo em ", b, `: ${Number(r.n).toLocaleString("pt-BR")} pontos, na resolução original. `, a, ".");
      if (r.aviso) { const av = document.createElement("div"); av.className = "aviso-caixa"; av.textContent = r.aviso; msgSalvar.append(av); }
      avisa("Recorte salvo em LAZ.", "ok");
    } catch (e) { msgSalvar.textContent = ""; avisa(e.message, "erro"); }
    finally { salvando = false; progSalvar.hidden = true; mostra(true); }
  });

  q("#rc-sug").addEventListener("click", async () => {
    const area = parseFloat(q("#rc-area").value);
    if (!(area > 0)) { avisa("Informe uma área maior que zero.", "aviso"); return; }
    try {
      const r = await api.sugestaoRecorte(area);
      deixaVerTudo();
      proposto = { ...r, corpo: { cx: r.cx, cy: r.cy, w: r.w, h: r.h, ang: r.ang } };
      mostra(); redesenha(); if (cena) cena.olhaDeCima();
      avisa("Sugestão pronta (faixa amarela). Confira e clique em Aplicar recorte.", "ok");
    } catch (e) { avisa(e.message, "erro"); }
  });

  q("#rc-csv").addEventListener("change", async (ev) => {
    const arq = ev.target.files[0];
    if (!arq) return;
    const linhas = (await arq.text()).split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    const pts = [];
    for (const l of linhas) {
      const c = l.split(/[;,\t ]+/).map((v) => parseFloat(v.replace(",", ".")));
      if (c.length >= 2 && Number.isFinite(c[0]) && Number.isFinite(c[1])) pts.push([c[0], c[1]]);   // a linha de cabeçalho (x,y) é ignorada
    }
    if (pts.length < 3) { avisa("O CSV precisa ter pelo menos 3 linhas com x e y (números).", "erro"); return; }
    try {
      // o servidor valida e aplica; mostramos o resultado já como recorte aplicado (pode ser desfeito)
      const r = await aplicaPoligono(pts);
      avisa(`Cantos importados: ${fmt(r.area_m2, 1)} m². Se o contorno não caiu sobre a nuvem, troque o sistema de coordenadas e importe de novo.`, "ok");
    } catch (e) { avisa(e.message, "erro"); }
    ev.target.value = "";
  });

  q("#rc-num").addEventListener("click", () => {
    const v = (id) => parseFloat(q(id).value);
    const [cx, cy, w, h, ang] = ["#rc-cx", "#rc-cy", "#rc-w", "#rc-h", "#rc-ang"].map(v);
    if (![cx, cy, w, h, ang].every(Number.isFinite) || w <= 0 || h <= 0) { avisa("Preencha centro, largura, altura e ângulo com números válidos.", "aviso"); return; }
    deixaVerTudo();
    proposto = propostoRet(cx, cy, w, h, ang);
    mostra(); redesenha();
  });
  q("#rc-ang").addEventListener("input", () => {   // gira o retângulo em torno do centro
    const ang = parseFloat(q("#rc-ang").value), r = proposto || atual;
    if (!r || r.poligono || !Number.isFinite(ang)) return;
    deixaVerTudo();
    const g = retanguloDosCampos({ cx: q("#rc-cx").value, cy: q("#rc-cy").value, w: q("#rc-w").value, h: q("#rc-h").value }, r, ang);   // vale o que está digitado
    proposto = propostoRet(g.cx, g.cy, g.w, g.h, g.ang);
    mostra(true); redesenha();
  });

  q("#rc-desfaz").addEventListener("click", async () => {
    try {
      const r = await api.desfazer();
      if (r.recorte) { atual = r.recorte; estado.recorte = r.recorte; estado.solo = false; }
      proposto = null; mostra(); redesenha();
      if ((cena && cena.estado && cena.estado.soRecorte)) await carregaVista(true);
      avisa("Desfeito: " + ((r.desfeita && r.desfeita.acao) || "última ação") + ".", "ok");
    } catch (e) { avisa(e.message, "aviso"); }
  });
  q("#rc-seguir").addEventListener("click", () => ctx.vaiPara("solo"));

  ligaMouse(true); atualizaFaixa(); mostra(); redesenha();
  return () => {
    fimArrasto(null, true); para(); ligaMouse(false); limpaDesenho();
    if (cena && cena.cameraNormal) cena.cameraNormal();   // a vista de cima distante (com zoom) não passa para os outros passos
    if (cena && cena.pedeQuadro) cena.pedeQuadro();
  };   // limpeza ao sair do passo (se o app a chamar)
}
