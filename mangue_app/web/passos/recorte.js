// Passo 2: recortar a parcela. Retângulo (3 cliques) ou polígono (um clique por vértice) desenhados na vista de cima,
// cantos de um CSV (x,y) ou sugestão automática. O contorno aparece sobre a nuvem e a área em m² é mostrada.
const fmt = (v, d) => Number(v).toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d });
const NOME_CAMADA = "recorte";

export function monta(ctx) {
  const { api, cena, painel, estado, avisa } = ctx;
  const T = cena && cena.THREE;
  let modo = null;            // "retangulo" | "poligono" | null
  let pontos = [];            // cliques em andamento (coordenadas locais)
  function completa(r) {   // o recorte vindo de "abrir" traz só cx, cy, w, h, ang
    if (!r || r.cantos) return r;
    const a = (r.ang * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a);
    const cantos = r.poligono || [[-r.w / 2, -r.h / 2], [r.w / 2, -r.h / 2], [r.w / 2, r.h / 2], [-r.w / 2, r.h / 2]].map(([x, y]) => [r.cx + x * c - y * s, r.cy + x * s + y * c]);
    return { ...r, cantos, area_m2: r.area_m2 ?? r.w * r.h };
  }
  let atual = completa(estado.recorte) || null;   // último recorte conhecido (resposta de /api/recorte)
  let proposto = null;        // recorte sugerido ou desenhado, ainda não aplicado: {cantos, poligono?, cx, cy, w, h, ang}

  painel.innerHTML = `
    <div class="nota">Escolha a parcela na vista de cima: desenhe um retângulo ou um polígono, importe os cantos de um CSV ou peça uma sugestão.
    O contorno só vale depois de <b>Aplicar</b>.</div>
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
      <label for="rc-csv">Importar cantos de um CSV (colunas x,y)</label>
      <input id="rc-csv" type="file" accept=".csv,.txt">
      <select id="rc-coord">
        <option value="utm">Mesmo sistema de coordenadas da nuvem</option>
        <option value="local">Coordenadas locais do app</option>
      </select>
    </div>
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
    <button id="rc-seguir" class="principal">Ir para o passo 3: Solo e altura</button>`;
  const q = (s) => painel.querySelector(s);
  const dica = q("#rc-dica"), info = q("#rc-info"), btnAplicar = q("#rc-aplicar");

  // ---------- desenho do contorno sobre a nuvem
  function zPlano() { return (cena && cena.estado && cena.estado.zlo) || 0; }
  function contorno(pts, cor, nome) {
    if (!T || !cena.objetos3d || pts.length < 2) return;
    const z = zPlano() + 0.05;
    const g = new T.BufferGeometry().setFromPoints(pts.map((p) => new T.Vector3(p[0], p[1], z)));
    const m = new T.LineBasicMaterial({ color: cor, depthTest: false });
    const l = nome === "fecha" ? new T.LineLoop(g, m) : new T.Line(g, m);
    l.name = NOME_CAMADA; l.renderOrder = 10;
    cena.objetos3d.add(l);
  }
  function limpaDesenho() {
    if (!cena || !cena.objetos3d) return;
    for (const o of cena.objetos3d.children.filter((c) => c.name === NOME_CAMADA)) {
      cena.objetos3d.remove(o); o.geometry.dispose(); o.material.dispose();
    }
  }
  function redesenha() {
    limpaDesenho();
    if (atual && atual.cantos) contorno(atual.cantos, 0x4fc3f7, "fecha");           // recorte aplicado: azul
    if (proposto) contorno(proposto.cantos, 0xffb300, "fecha");                      // proposto: laranja
    if (pontos.length) contorno(pontos, 0xffffff, "aberto");                         // em desenho: branco
    if (cena && cena.pedeQuadro) cena.pedeQuadro();
  }

  function mostra() {
    const r = proposto || atual;
    if (!r) { info.textContent = "Ainda sem recorte (o padrão é uma janela de 15 m × 15 m no centro da nuvem)."; return; }
    info.innerHTML = `${proposto ? "<b>Proposto (não aplicado)</b>" : "<b>Recorte aplicado</b>"}: área <b>${r.area_m2.toLocaleString("pt-BR", { maximumFractionDigits: 1 })} m²</b>` +
      (r.pontos_dentro != null ? `, ${r.pontos_dentro.toLocaleString("pt-BR")} pontos dentro` : "") +
      (r.poligono ? `, polígono de ${r.poligono.length} vértices` : `, retângulo ${fmt(r.w, 1)} × ${fmt(r.h, 1)} m, ${r.ang.toFixed(0)}°`);
    if (!r.poligono) { q("#rc-cx").value = r.cx.toFixed(2); q("#rc-cy").value = r.cy.toFixed(2); q("#rc-w").value = r.w.toFixed(2); q("#rc-h").value = r.h.toFixed(2); q("#rc-ang").value = r.ang.toFixed(1); }
    btnAplicar.disabled = !proposto;
  }

  // ---------- cliques na vista de cima
  function mundo(ev) {
    const c = cena.canvas, r = c.getBoundingClientRect();
    const ndc = new T.Vector2(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    const ray = new T.Raycaster(); ray.setFromCamera(ndc, cena.camera);
    const plano = new T.Plane(new T.Vector3(0, 0, 1), -zPlano());
    const p = new T.Vector3();
    return ray.ray.intersectPlane(plano, p) ? [p.x, p.y] : null;
  }
  function retanguloDe3(a, b, c) {
    const e = [b[0] - a[0], b[1] - a[1]], L = Math.hypot(...e);
    if (L < 0.1) return null;
    const n = [-e[1] / L, e[0] / L];
    const w = (c[0] - a[0]) * n[0] + (c[1] - a[1]) * n[1];
    return [a, b, [b[0] + n[0] * w, b[1] + n[1] * w], [a[0] + n[0] * w, a[1] + n[1] * w]];
  }
  let moveu = false, baixo = null;
  function aoBaixar(ev) { baixo = [ev.clientX, ev.clientY]; }
  function aoClicar(ev) {   // clique sem arrastar (arrastar gira a câmera)
    if (!modo || !baixo || Math.hypot(ev.clientX - baixo[0], ev.clientY - baixo[1]) > 4) return;
    const p = mundo(ev);
    if (!p) return;
    pontos.push(p);
    if (modo === "retangulo" && pontos.length === 3) {
      const cantos = retanguloDe3(...pontos);
      if (!cantos) { avisa("Os dois primeiros cliques ficaram no mesmo lugar. Tente de novo.", "aviso"); pontos = []; }
      else { termina(cantos); return; }
    }
    if (modo === "poligono") dica.textContent = `${pontos.length} vértice(s). Clique no próximo ou em "Fechar polígono" (mínimo 3).`;
    if (modo === "retangulo") dica.textContent = pontos.length === 1 ? "Clique no segundo canto do mesmo lado." : "Clique num ponto do lado oposto para dar a largura.";
    redesenha();
  }
  function ligaCliques(liga) {
    if (!cena || !cena.canvas) return;
    const f = liga ? "addEventListener" : "removeEventListener";
    cena.canvas[f]("pointerdown", aoBaixar); cena.canvas[f]("pointerup", aoClicar);
  }
  function comeca(m) {
    if (!cena || !T) { avisa("A vista 3D não está disponível.", "erro"); return; }
    modo = m; pontos = []; proposto = null;
    cena.olhaDeCima();
    q("#rc-fechar").hidden = m !== "poligono"; q("#rc-cancela").hidden = false;
    dica.textContent = m === "retangulo" ? "Clique num canto da parcela (vista de cima); depois no segundo canto do mesmo lado." : "Clique em cada vértice da parcela, em ordem.";
    ligaCliques(true); redesenha();
  }
  function para() { modo = null; pontos = []; q("#rc-fechar").hidden = true; q("#rc-cancela").hidden = true; dica.textContent = ""; }
  async function termina(cantos) {
    para();
    await propoe(cantos);
  }

  // ---------- servidor
  // Pré-visualização: o servidor só calcula área e pontos dentro quando o recorte é aplicado; aqui calculamos a área no navegador
  // e guardamos o contorno proposto até o "Aplicar".
  function areaPoligono(p) { let s = 0; for (let i = 0; i < p.length; i++) { const a = p[i], b = p[(i + 1) % p.length]; s += a[0] * b[1] - b[0] * a[1]; } return Math.abs(s) / 2; }
  async function propoe(cantos, extra = {}) {
    proposto = { cantos, poligono: cantos, area_m2: areaPoligono(cantos), pontos_dentro: null, cx: 0, cy: 0, w: 0, h: 0, ang: 0, ...extra };
    mostra(); redesenha();
  }
  async function aplicar() {
    if (!proposto) return;
    btnAplicar.disabled = true;
    try {
      const corpo = proposto.corpo || { poligono: proposto.cantos };
      const r = await api.recorte(corpo);
      atual = r; estado.recorte = r; estado.solo = false; proposto = null;
      limpaDesenhoProposto(); mostra(); redesenha();
      avisa("Recorte aplicado. Rode o solo de novo (passo 3).", "ok");
    } catch (e) { avisa(e.message, "erro"); btnAplicar.disabled = false; }
  }
  function limpaDesenhoProposto() { pontos = []; }

  q("#rc-ret").addEventListener("click", () => comeca("retangulo"));
  q("#rc-pol").addEventListener("click", () => comeca("poligono"));
  q("#rc-cancela").addEventListener("click", () => { para(); redesenha(); });
  q("#rc-fechar").addEventListener("click", () => {
    if (pontos.length < 3) { avisa("O polígono precisa de pelo menos 3 vértices.", "aviso"); return; }
    termina(pontos.slice());
  });
  btnAplicar.addEventListener("click", aplicar);

  q("#rc-sug").addEventListener("click", async () => {
    const area = parseFloat(q("#rc-area").value);
    if (!(area > 0)) { avisa("Informe uma área maior que zero.", "aviso"); return; }
    try {
      const r = await api.sugestaoRecorte(area);
      proposto = { ...r, corpo: { cx: r.cx, cy: r.cy, w: r.w, h: r.h, ang: r.ang } };
      mostra(); redesenha(); if (cena) cena.olhaDeCima();
      avisa("Sugestão pronta (contorno laranja). Confira e clique em Aplicar recorte.", "ok");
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
    const coordenadas = q("#rc-coord").value;
    try {
      // o servidor valida e aplica; mostramos o resultado já como recorte aplicado (pode ser desfeito)
      const r = await api.recorte({ poligono: pts, coordenadas });
      atual = r; estado.recorte = r; estado.solo = false; proposto = null;
      mostra(); redesenha(); if (cena) cena.olhaDeCima();
      avisa(`Cantos importados: ${fmt(r.area_m2, 1)} m². Se o contorno não caiu sobre a nuvem, troque o sistema de coordenadas e importe de novo.`, "ok");
    } catch (e) { avisa(e.message, "erro"); }
    ev.target.value = "";
  });

  q("#rc-num").addEventListener("click", () => {
    const v = (id) => parseFloat(q(id).value);
    const [cx, cy, w, h, ang] = ["#rc-cx", "#rc-cy", "#rc-w", "#rc-h", "#rc-ang"].map(v);
    if (![cx, cy, w, h, ang].every(Number.isFinite) || w <= 0 || h <= 0) { avisa("Preencha centro, largura, altura e ângulo com números válidos.", "aviso"); return; }
    const a = (ang * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a);
    const cantos = [[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]].map(([x, y]) => [cx + x * c - y * s, cy + x * s + y * c]);
    proposto = { cantos, area_m2: w * h, pontos_dentro: null, cx, cy, w, h, ang, corpo: { cx, cy, w, h, ang } };
    mostra(); redesenha();
  });

  q("#rc-desfaz").addEventListener("click", async () => {
    try {
      const r = await api.desfazer();
      if (r.recorte) { atual = r.recorte; estado.recorte = r.recorte; estado.solo = false; }
      proposto = null; mostra(); redesenha();
      avisa("Desfeito: " + ((r.desfeita && r.desfeita.acao) || "última ação") + ".", "ok");
    } catch (e) { avisa(e.message, "aviso"); }
  });
  q("#rc-seguir").addEventListener("click", () => ctx.vaiPara("solo"));

  mostra(); redesenha();
  return () => { ligaCliques(false); limpaDesenho(); if (cena && cena.pedeQuadro) cena.pedeQuadro(); };   // limpeza ao sair do passo (se o app a chamar)
}
