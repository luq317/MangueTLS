// Passo 5: troncos, DAP e revisão. Tabela de árvores ligada à vista 3D (clicar na linha centraliza a árvore e vice-versa),
// laço para selecionar várias, espécie e condição, remedir o DAP numa altura, adicionar árvore clicando no tronco,
// remover e restaurar, desfazer e os indicadores de qualidade por árvore (arco coberto, erro do círculo, sinalizador de raiz).
// Cada correção vai para o correcoes.json do projeto, com data e usuário (nome livre, opcional).
import { COR_RAIZ_3D, segmentosRizoforo, pontosRizoforo, indiceTopo } from "./classes_logica.js";
const ESPECIES = ["?", "Rh", "Av", "Lg"];
const CONDICOES = [["v", "viva"], ["m", "morta"], ["?", "sem classe"]];
const COLUNAS = [
  ["stem_id", "#", "Número da árvore"],
  ["sp", "Esp.", "Espécie: ? (não classificada), Rh, Av, Lg"],
  ["cond", "Cond.", "Condição: v viva, m morta, ? sem classe"],
  ["dbh_cm", "DAP", "DAP em cm"],
  ["height_m", "Alt.", "Altura da árvore em m"],
  ["arc_deg", "Arco", "Arco do tronco coberto pelos pontos, em graus (quanto maior, mais confiável o círculo). Abaixo de 180 é destacado."],
  ["circle_rmse_cm", "Erro", "Erro do círculo ajustado, em cm (quanto menor, melhor). Acima de 1,5 cm é destacado."],
  ["raiz", "Raiz", "R = o DAP foi medido acima da zona de raiz (raiz-escora): confira a altura da medida."],
  ["quality", "Qual.", "Índice de qualidade do fuste, de 0 a 1"],
  ["confianca", "Conf.", "Confiança da medida. \"baixa\" (!): poucos pontos no tronco (LOW_DENSITY) ou medida marcada para revisão (REVIEW). Confira na vista 3D."],
  ["chao_medido", "Chão", "Chão medido? \"não\": sob a base da árvore o solo só foi interpolado (GROUND_UNMEASURED); a altura pode estar errada."],
  ["altura_estimada", "Alt. est.", "Altura estimada? \"sim\": o tronco não foi seguido até o topo e a altura veio da copa (HEIGHT_ESTIMATED)."],
  ["n_rizoforos", "Riz.", "Número de rizóforos (raízes-escora) ligados a este fuste. Exploratório."],
  ["rizoforo_vol_m3", "Vol. riz.", "Volume estimado dos rizóforos, em m³. Exploratório, não use como resultado."],
  ["sugestao_especie", "Sug.", "Sugestão de espécie: \"Rh?\" = indício fraco de Rhizophora (exploratório), por haver muitos rizóforos ligados à árvore. Clique na etiqueta para aplicar Rh a todos os fustes da árvore."],
];
const PADRAO_ASC = new Set(["arc_deg", "stem_id", "sp", "cond", "chao_medido"]);   // colunas em que o primeiro clique ordena do menor para o maior
const LIM_ARCO = 180, LIM_ERRO = 1.5;
const PALETA_ARVORE = [0xff9f1c, 0xffe14d, 0x7cfc00, 0xff5a5a, 0x4d8bff, 0xc77dff];   // contorno dos fustes de uma mesma árvore (vários fustes)
const COR = { normal: 0xffffff, selec: 0xff2bd6, removida: 0x555555, raiz: 0x00e5ff, baixa: 0xffa000, velha: 0xb39ddb };   // contrastam com a rampa de altura da nuvem

const ESTILO = `
#arv-tabela-caixa { max-height: 34vh; overflow: auto; border: 1px solid var(--borda); border-radius: 4px; margin-top: 8px; }
#arv-tabela { width: 100%; border-collapse: collapse; font-size: 12px; }
#arv-tabela th { position: sticky; top: 0; background: #2a343b; cursor: pointer; padding: 3px 4px; text-align: right; white-space: nowrap; user-select: none; }
#arv-tabela td { padding: 2px 4px; text-align: right; border-top: 1px solid #263038; white-space: nowrap; }
#arv-tabela tr { cursor: pointer; }
#arv-tabela tr:hover td { background: #26313a; }
#arv-tabela tr.sel td { background: #4b3b12; }
#arv-tabela tr.rem td { color: #777; text-decoration: line-through; }
#arv-tabela td.ruim { color: var(--aviso); font-weight: 600; }
#arv-tabela td.raiz { color: #40c8e8; font-weight: 700; }
#arv-tabela td.baixa { color: #ffa000; font-weight: 700; }
#arv-tabela .sug-rh { color: #e0a070; border: 1px solid #9a3d0c; border-radius: 3px; padding: 0 4px; cursor: pointer; font-weight: 700; }
#arv-tabela .sug-rh:hover { background: #9a3d0c; color: #fff; }
.arv-grupo { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; margin-top: 8px; }
.arv-grupo .rot { color: var(--suave); font-size: 12px; min-width: 70px; }
.arv-grupo button { padding: 3px 9px !important; }
#painel button.ativo { background: var(--acento); color: #08140e; border-color: var(--acento); }
#painel .arv-grupo input[type=number], #painel .arv-grupo input[type=text] { width: 80px; padding: 3px 6px; }
#arv-banner { margin-top: 8px; cursor: default; }
`;

export async function monta(ctx) {
  const { api, cena, painel, estado, avisa } = ctx;
  const T = cena && cena.THREE;
  const lateral = document.getElementById("lateral");
  const larguraAntes = lateral ? lateral.style.width : "";
  if (lateral) lateral.style.width = "470px";
  const estilo = document.createElement("style");
  estilo.textContent = ESTILO;
  document.head.appendChild(estilo);

  // ---------------------------------------------------------------- estado local
  let lista = [];                 // árvores como o servidor devolveu (na ordem pedida)
  let rev = null;                 // revisão da lista que esta aba tem (o servidor recusa escrita de lista velha)
  let desatualizadas = false;
  let ordem = { col: null, dir: "asc" };
  const sel = new Set();
  let modo = null;                // null | "laco" | "adicionar"
  let ocupado = false;
  let grupo = null;               // THREE.LineSegments com os fustes desenhados
  let grupoRaizes = null;         // rizóforos (exploratório)
  let raizes = [];                // /api/raizes: [{stem_id, arvore_id, geom}]

  painel.innerHTML = `
    <div class="arv-grupo" style="margin-top:0">
      <button id="arv-det" class="principal" style="margin-top:0">Detectar troncos e medir o DAP</button>
      <button id="arv-desf" title="Desfaz a última correção (ilimitado nesta sessão)">Desfazer</button>
    </div>
    <progress id="arv-prog" max="1" value="0" hidden></progress>
    <div id="arv-msg" class="nota" style="margin-top:4px"></div>
    <div id="arv-banner" class="aviso aviso-amarelo" hidden></div>
    <div class="arv-grupo"><span class="rot">Quem corrige</span>
      <input id="arv-user" type="text" placeholder="nome (opcional)" maxlength="60" style="width:160px"></div>
    <div class="arv-grupo"><span class="rot">Seleção</span>
      <button id="arv-laco" title="Desenhe uma linha em volta das árvores na vista 3D">Laço</button>
      <button id="arv-todas">Todas</button><button id="arv-nenhuma">Nenhuma</button>
      <span id="arv-nsel" class="nota" style="margin:0"></span></div>
    <div class="arv-grupo"><span class="rot">Espécie</span>${ESPECIES.map((e) => `<button data-sp="${e}">${e}</button>`).join("")}</div>
    <div class="arv-grupo"><span class="rot">Condição</span>${CONDICOES.map(([v, n]) => `<button data-cond="${v}">${n}</button>`).join("")}</div>
    <div class="arv-grupo"><span class="rot">Troncos</span>
      <button id="arv-juntar" title="Junta os troncos selecionados (2 ou mais) em uma só árvore, com vários fustes">Juntar troncos</button>
      <button id="arv-separar" title="Faz do tronco selecionado (1) uma árvore própria">Separar tronco</button></div>
    <div class="arv-grupo"><span class="rot">Remover</span><button id="arv-rem">Remover</button><button id="arv-rest">Restaurar</button></div>
    <div class="arv-grupo"><span class="rot">Altura (m)</span><input id="arv-h" type="number" min="0.1" max="10" step="0.1" value="1.3" title="Altura da medida do DAP">
      <button id="arv-remedir" title="Mede de novo o DAP da seleção nessa altura">Remedir DAP</button></div>
    <div class="arv-grupo"><span class="rot">Adicionar</span><input id="arv-dap" type="number" min="1" max="300" step="0.5" placeholder="DAP cm (opcional)" style="width:130px !important" title="Só use se o servidor não conseguir medir o tronco">
      <button id="arv-add" title="Clique no tronco na vista 3D (use a faixa de altura para ver os troncos)">Clicar no tronco</button></div>
    <div id="arv-dica" class="nota"></div>
    <div id="arv-tabela-caixa"><table id="arv-tabela"><thead></thead><tbody></tbody></table></div>
    <div class="arv-grupo"><label style="margin:0;display:inline"><input type="checkbox" id="arv-raizes" checked> Mostrar raízes</label>
      <span class="nota" style="margin:0">exploratório</span></div>
    <div id="arv-resumo" class="nota"></div>
    <div id="arv-legenda" class="nota"><b style="color:#ffa000">Laranja</b> na vista 3D e <b style="color:#ffa000">! baixa</b> na tabela: medida de baixa confiança (poucos pontos no tronco ou marcada para revisão); confira. <b>Chão não</b>: o solo sob a árvore foi só interpolado, não medido. <b>Alt. est. sim</b>: a altura veio da copa, não do tronco seguido até o topo. <b style="color:#40c8e8">R</b>: DAP medido acima de raízes-escora. <b style="color:#9a3d0c">Marrom escuro</b>: rizóforos (raízes-escora) ligados ao tronco; <b>Rh?</b>: indício fraco de Rhizophora (muitos rizóforos), clique para aplicar Rh à árvore. <b>Raízes: exploratório, não use como resultado.</b></div>
    <button id="arv-seguir" class="principal">Ir para o passo 6: Relatório</button>`;
  const q = (s) => painel.querySelector(s);
  const usuario = q("#arv-user");
  usuario.value = localStorage.getItem("mangue_usuario") || "";
  usuario.addEventListener("change", () => localStorage.setItem("mangue_usuario", usuario.value.trim()));

  // ---------------------------------------------------------------- servidor (com usuário e revisão)
  async function pede(metodo, url, corpo) {
    const h = { "X-Usuario": encodeURIComponent(usuario.value.trim()) };
    if (metodo !== "GET" && rev !== null) h["X-Revisao"] = String(rev);
    if (corpo !== undefined) h["Content-Type"] = "application/json";
    let resp;
    try {
      resp = await fetch(url, { method: metodo, headers: h, body: corpo === undefined ? undefined : JSON.stringify(corpo) });
    } catch (e) {
      throw new Error("Não foi possível falar com o servidor local. Ele ainda está aberto?");
    }
    const txt = await resp.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : null; } catch (e) { j = null; }
    if (!resp.ok) {
      const m = j && (j.erro || j.detail);
      const e = new Error(typeof m === "string" ? m : `O servidor respondeu com erro ${resp.status}.`);
      e.codigo = resp.status;
      throw e;
    }
    const r = resp.headers.get("X-Revisao");
    if (r !== null && metodo !== "GET") rev = parseInt(r, 10);   // a minha própria correção avançou a revisão
    return j;
  }

  async function recarrega(manterSel = true) {
    let url = "/api/arvores";
    if (ordem.col) url += `?ordenar=${ordem.col}&ordem=${ordem.dir}`;
    let j;
    try { j = await pede("GET", url); }
    catch (e) {
      if (e.codigo !== 422 || !ordem.col) throw e;   // coluna não ordenável: volta à ordem natural e recarrega, para não travar as próximas leituras
      ordem = { col: null, dir: "asc" };
      j = await pede("GET", "/api/arvores");
    }
    rev = j.rev;
    desatualizadas = j.desatualizadas;
    lista = j.arvores;
    estado.arvores = lista;
    try { raizes = (await pede("GET", "/api/raizes")).raizes || []; } catch (e) { raizes = []; }   // projeto antigo ou sem rizóforos: lista vazia
    if (manterSel) { for (const id of [...sel]) if (!lista.some((a) => a.stem_id === id)) sel.delete(id); } else sel.clear();
    banner(j.aviso);
    desenhaTabela();
    desenha3d();
    desenhaRaizes();
    resumo();
  }

  function banner(aviso) {
    const b = q("#arv-banner");
    b.hidden = !aviso;
    if (!aviso) { b.textContent = ""; return; }
    b.innerHTML = "<b>Árvores desatualizadas.</b> ";
    b.appendChild(document.createTextNode(aviso));
    const bt = document.createElement("button");
    bt.id = "arv-reproc"; bt.className = "principal"; bt.style.marginTop = "6px"; bt.textContent = "Reprocessar (solo e detecção)";
    bt.addEventListener("click", () => detecta(true));
    b.appendChild(document.createElement("br")); b.appendChild(bt);
  }

  function resumo() {
    const ativas = lista.filter((a) => !a.deleted);
    const ruins = ativas.filter((a) => (a.arc_deg != null && a.arc_deg < LIM_ARCO) || (a.circle_rmse_cm != null && a.circle_rmse_cm > LIM_ERRO) || a.raiz || a.confianca === "baixa" || a.chao_medido === "nao" || a.altura_estimada === "sim").length;
    const nArv = new Set(ativas.map((a) => a.arvore_id)).size;
    q("#arv-resumo").innerHTML = lista.length
      ? `${nArv} árvores (${ativas.length} fustes; ${lista.length - ativas.length} removidos). ${ruins} com algum indicador a conferir (arco, erro, raiz ou marcas de confiança); ordene a tabela clicando no título da coluna.`
      : "Nenhuma árvore ainda. Clique em Detectar troncos.";
    q("#arv-nsel").textContent = sel.size ? `${sel.size} selecionada(s)` : "";
  }

  // ---------------------------------------------------------------- tabela
  const num = (v, d = 1) => (v == null ? "–" : Number(v).toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d }));
  function desenhaTabela() {
    const th = q("#arv-tabela thead");
    th.innerHTML = "<tr>" + COLUNAS.map(([c, n, dica]) => {
      const seta = ordem.col === c ? (ordem.dir === "asc" ? " ▲" : " ▼") : "";
      return `<th data-col="${c}" title="${dica}">${n}${seta}</th>`;
    }).join("") + "</tr>";
    th.querySelectorAll("th").forEach((h) => h.addEventListener("click", async () => {
      const c = h.dataset.col, primeira = PADRAO_ASC.has(c) ? "asc" : "desc";
      if (ordem.col !== c) ordem = { col: c, dir: primeira };            // 1º clique: ordena; 2º: inverte; 3º: volta à ordem natural
      else if (ordem.dir === primeira) ordem.dir = primeira === "asc" ? "desc" : "asc";
      else ordem = { col: null, dir: "asc" };
      try { await recarrega(); } catch (e) { avisa(e.message, "erro"); }
    }));
    const tb = q("#arv-tabela tbody");
    tb.innerHTML = lista.map((a) => {
      const arcoRuim = a.arc_deg != null && a.arc_deg < LIM_ARCO, erroRuim = a.circle_rmse_cm != null && a.circle_rmse_cm > LIM_ERRO;
      return `<tr data-id="${a.stem_id}" class="${sel.has(a.stem_id) ? "sel" : ""} ${a.deleted ? "rem" : ""}">` +
        `<td>${a.stem_id}</td><td>${a.sp}</td><td>${a.cond}</td><td>${num(a.dbh_cm)}</td><td>${num(a.height_m)}</td>` +
        `<td class="${arcoRuim ? "ruim" : ""}">${a.arc_deg == null ? "–" : Math.round(a.arc_deg)}</td>` +
        `<td class="${erroRuim ? "ruim" : ""}">${num(a.circle_rmse_cm, 2)}</td>` +
        `<td class="${a.raiz ? "raiz" : ""}">${a.raiz ? "R" : ""}</td><td>${num(a.quality, 2)}</td>` +
        `<td class="${a.confianca === "baixa" ? "baixa" : ""}">${a.confianca === "baixa" ? "! baixa" : ""}</td>` +
        `<td class="${a.chao_medido === "nao" ? "baixa" : ""}">${a.chao_medido === "nao" ? "não" : ""}</td>` +
        `<td class="${a.altura_estimada === "sim" ? "baixa" : ""}">${a.altura_estimada === "sim" ? "sim" : ""}</td>` +
        `<td>${a.n_rizoforos ? a.n_rizoforos : ""}</td><td>${a.rizoforo_vol_m3 ? num(a.rizoforo_vol_m3, 3) : ""}</td>` +
        `<td>${a.sugestao_especie && a.sp !== "Rh" ? `<span class="sug-rh" data-sug="${a.stem_id}" title="Clique para aplicar Rh a todos os fustes desta árvore (sugestão exploratória: muitos rizóforos)">${a.sugestao_especie}</span>` : ""}</td></tr>`;
    }).join("");
    tb.querySelectorAll(".sug-rh").forEach((sp) => sp.addEventListener("click", (ev) => {
      ev.stopPropagation();   // não seleciona a linha: só aplica a sugestão pelo mesmo caminho dos botões de espécie
      const id = parseInt(sp.dataset.sug, 10);
      const alvo = lista.find((a) => a.stem_id === id);
      const ids = alvo ? lista.filter((a) => !a.deleted && a.arvore_id === alvo.arvore_id).map((a) => a.stem_id) : [id];
      opera(() => pede("PATCH", "/api/arvores", { ids: ids.length ? ids : [id], sp: "Rh" }), `Espécie Rh aplicada à árvore de ${ids.length || 1} fuste(s) (sugestão exploratória).`);
    }));
    tb.querySelectorAll("tr").forEach((tr) => tr.addEventListener("click", (ev) => {
      const id = parseInt(tr.dataset.id, 10);
      seleciona(id, ev.shiftKey || ev.ctrlKey || ev.metaKey);
      centraliza(id);
    }));
  }

  function marcaLinhas(rolar) {
    q("#arv-tabela tbody").querySelectorAll("tr").forEach((tr) => {
      const on = sel.has(parseInt(tr.dataset.id, 10));
      tr.classList.toggle("sel", on);
      if (on && rolar) tr.scrollIntoView({ block: "nearest" });
    });
    q("#arv-nsel").textContent = sel.size ? `${sel.size} selecionada(s)` : "";
  }

  function seleciona(id, soma, rolar = false) {
    if (soma) { if (sel.has(id)) sel.delete(id); else sel.add(id); }
    else { sel.clear(); sel.add(id); }
    marcaLinhas(rolar);
    desenha3d();
  }

  // ---------------------------------------------------------------- vista 3D
  // pé do fuste no chão: x,y do registro é o eixo na altura vertical dbh_height_m (como no motor); com eixo inclinado recua pela inclinação
  function base(a) {
    const hd = a.dbh_height_m != null ? a.dbh_height_m : 1.3, dz = a.axis_dz;
    if (dz == null || a.axis_dx == null || a.axis_dy == null || !(dz > 0)) return [a.x, a.y, zBase(a)];
    return [a.x - hd * a.axis_dx / dz, a.y - hd * a.axis_dy / dz, zBase(a)];
  }
  function eixo(a) {   // vetor unitário do fuste (vertical se faltar o campo)
    return (a.axis_dz != null && a.axis_dx != null && a.axis_dy != null && a.axis_dz > 0) ? [a.axis_dx, a.axis_dy, a.axis_dz] : [0, 0, 1];
  }
  function zBase(a) { return a.z_chao != null ? a.z_chao : (cena.estado.zlo || 0); }
  function desenha3d() {
    if (!T || !cena || !cena.objetos3d) return;
    tira3d();
    const pos = [], cor = [];
    const seg = (a, b, c) => { pos.push(...a, ...b); cor.push(...c, ...c); };
    const porArvore = new Map();
    for (const a of lista) if (!a.deleted) porArvore.set(a.arvore_id, (porArvore.get(a.arvore_id) || 0) + 1);
    for (const a of lista) {
      const h = a.height_m != null ? Math.max(a.height_m, 1.5) : 3;
      const s = sel.has(a.stem_id);
      const c = new T.Color(a.deleted ? COR.removida : s ? COR.selec : desatualizadas ? COR.velha : a.confianca === "baixa" ? COR.baixa : a.raiz ? COR.raiz : COR.normal).toArray();
      const multi = !a.deleted && !s && !desatualizadas && porArvore.get(a.arvore_id) > 1;   // fustes da mesma árvore: mesma cor de contorno
      const cAnel = multi ? new T.Color(PALETA_ARVORE[(a.arvore_id || 0) % PALETA_ARVORE.length]).toArray() : c;
      const bs = base(a), ex = eixo(a);
      const hl = h / ex[2];   // comprimento ao longo do eixo para chegar à altura vertical h
      seg(bs, [bs[0] + hl * ex[0], bs[1] + hl * ex[1], bs[2] + hl * ex[2]], c);
      const r = Math.max((a.dbh_cm || 10) / 200, 0.05) * (s ? 1.8 : 1.3);
      const hd = a.dbh_height_m != null ? a.dbh_height_m : 1.3;
      const ctr = [bs[0] + hd * ex[0], bs[1] + hd * ex[1], bs[2] + hd * ex[2]];
      const ev = new T.Vector3(ex[0], ex[1], ex[2]);
      const u = new T.Vector3().crossVectors(ev, new T.Vector3(0, 0, 1));
      if (u.lengthSq() < 1e-9) u.set(1, 0, 0);
      u.normalize();
      const w = new T.Vector3().crossVectors(ev, u);
      const pt = (ang) => [ctr[0] + r * (Math.cos(ang) * u.x + Math.sin(ang) * w.x), ctr[1] + r * (Math.cos(ang) * u.y + Math.sin(ang) * w.y), ctr[2] + r * (Math.cos(ang) * u.z + Math.sin(ang) * w.z)];
      for (let k = 0; k < 20; k++) {   // anel na altura da medida do DAP, no plano perpendicular ao eixo
        seg(pt((k / 20) * 2 * Math.PI), pt(((k + 1) / 20) * 2 * Math.PI), cAnel);
      }
    }
    grupo = new T.Group();
    grupo.name = "arvores";
    const g = new T.BufferGeometry();
    g.setAttribute("position", new T.Float32BufferAttribute(pos, 3));
    g.setAttribute("color", new T.Float32BufferAttribute(cor, 3));
    const linhas = new T.LineSegments(g, new T.LineBasicMaterial({ vertexColors: true, depthTest: false, transparent: true }));
    linhas.renderOrder = 11; linhas.frustumCulled = false;
    grupo.add(linhas);
    // fustes como cilindros finos semitransparentes (vistos mesmo de longe, onde a linha de 1 px some entre os pontos)
    const cil = new T.CylinderGeometry(1, 1, 1, 10, 1, true);
    cil.rotateX(Math.PI / 2); cil.translate(0, 0, 0.5);
    const mat = new T.MeshBasicMaterial({ transparent: true, opacity: 0.3, depthTest: false, side: T.DoubleSide });
    const inst = new T.InstancedMesh(cil, mat, Math.max(lista.length, 1));
    inst.count = lista.length;
    const m4 = new T.Matrix4(), cc = new T.Color();
    lista.forEach((a, i) => {
      const s = sel.has(a.stem_id), h = a.height_m != null ? Math.max(a.height_m, 1.5) : 3;
      const r = Math.max((a.dbh_cm || 10) / 200, 0.03) * (s ? 1.4 : 0.6);   // fino: só marca o eixo do fuste, sem esconder os pontos
      // eixo inclinado: gira o cilindro (que aponta para +z, a vertical da cena) para o vetor axis_*; sem o campo, fica vertical
      const q = new T.Quaternion();
      if (a.axis_dz != null && a.axis_dx != null && a.axis_dy != null) q.setFromUnitVectors(new T.Vector3(0, 0, 1), new T.Vector3(a.axis_dx, a.axis_dy, a.axis_dz).normalize());
      const bs = base(a);
      m4.compose(new T.Vector3(bs[0], bs[1], bs[2]), q, new T.Vector3(r, r, h / eixo(a)[2]));
      inst.setMatrixAt(i, m4);
      inst.setColorAt(i, cc.setHex(a.deleted ? COR.removida : s ? COR.selec : desatualizadas ? COR.velha : a.confianca === "baixa" ? COR.baixa : a.raiz ? COR.raiz : COR.normal));
    });
    inst.renderOrder = 10; inst.frustumCulled = false;
    grupo.add(inst);
    // marcador de tamanho fixo na tela (10 px; 17 px se selecionada) na altura de 1,5 m: a árvore aparece de qualquer distância
    for (const [selecionada, px] of [[false, 10], [true, 17]]) {
      const alvos = lista.filter((a) => sel.has(a.stem_id) === selecionada);
      if (!alvos.length) continue;
      const p = [], k = [];
      for (const a of alvos) {
        p.push(a.x, a.y, zBase(a) + 1.5);
        k.push(...cc.setHex(a.deleted ? COR.removida : selecionada ? COR.selec : desatualizadas ? COR.velha : a.confianca === "baixa" ? COR.baixa : a.raiz ? COR.raiz : COR.normal).toArray());
      }
      const gp = new T.BufferGeometry();
      gp.setAttribute("position", new T.Float32BufferAttribute(p, 3));
      gp.setAttribute("color", new T.Float32BufferAttribute(k, 3));
      const pts3 = new T.Points(gp, new T.PointsMaterial({ size: px, sizeAttenuation: false, vertexColors: true, depthTest: false, transparent: true, opacity: 0.9 }));
      pts3.renderOrder = 12; pts3.frustumCulled = false;
      grupo.add(pts3);
    }
    cena.objetos3d.add(grupo);
    cena.pedeQuadro();
  }
  function tira3d() {
    if (grupo && cena && cena.objetos3d) {
      cena.objetos3d.remove(grupo);
      grupo.traverse((o) => { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); if (o.dispose && o.isInstancedMesh) o.dispose(); });
    }
    grupo = null;
    if (cena && cena.pedeQuadro) cena.pedeQuadro();
  }

  // Rizóforos: tubos finos marrom-escuros (cor própria, diferente do laranja de baixa confiança) e um fio até o eixo do fuste.
  // geom.z é altura acima do chão; na cena soma-se a cota do chão sob o fuste (z_chao). Exploratório.
  function desenhaRaizes() {
    tiraRaizes();
    if (!T || !cena || !cena.objetos3d || !q("#arv-raizes").checked || !raizes.length) return;
    const porId = new Map(lista.map((a) => [a.stem_id, a]));
    const pos = [], tubos = [];
    for (const rz of raizes) {
      const a = porId.get(rz.stem_id);
      if (!a || !rz.geom || !rz.geom.z || !rz.geom.z.length) continue;
      const zc = zBase(a);
      for (const sg of segmentosRizoforo(rz.geom, zc)) tubos.push(sg);
      const pts = pontosRizoforo(rz.geom, zc), k = indiceTopo(rz.geom), t = pts[k];
      const bs = base(a), ex = eixo(a), dz = (t[2] - bs[2]) / ex[2];
      pos.push(...t, bs[0] + dz * ex[0], bs[1] + dz * ex[1], bs[2] + dz * ex[2]);   // liga o topo do rizóforo ao eixo da árvore
    }
    grupoRaizes = new T.Group();
    grupoRaizes.name = "raizes";
    if (pos.length) {
      const g = new T.BufferGeometry();
      g.setAttribute("position", new T.Float32BufferAttribute(pos, 3));
      const lig = new T.LineSegments(g, new T.LineBasicMaterial({ color: COR_RAIZ_3D, depthTest: false, transparent: true, opacity: 0.6 }));
      lig.renderOrder = 9; lig.frustumCulled = false;
      grupoRaizes.add(lig);
    }
    if (tubos.length) {
      const cil = new T.CylinderGeometry(1, 1, 1, 6, 1, true);
      cil.rotateX(Math.PI / 2); cil.translate(0, 0, 0.5);   // aponta para +z, de 0 a 1
      const inst = new T.InstancedMesh(cil, new T.MeshBasicMaterial({ color: COR_RAIZ_3D, depthTest: false, transparent: true, opacity: 0.9 }), tubos.length);
      const m4 = new T.Matrix4(), qt = new T.Quaternion(), z0 = new T.Vector3(0, 0, 1);
      tubos.forEach((sg, i) => {
        const a = new T.Vector3(...sg.a), d = new T.Vector3(...sg.b).sub(a), L = d.length();
        if (L < 1e-6) { m4.makeScale(0, 0, 0); } else { qt.setFromUnitVectors(z0, d.normalize()); m4.compose(a, qt, new T.Vector3(sg.r, sg.r, L)); }
        inst.setMatrixAt(i, m4);
      });
      inst.renderOrder = 9; inst.frustumCulled = false;
      grupoRaizes.add(inst);
    }
    cena.objetos3d.add(grupoRaizes);
    cena.pedeQuadro();
  }
  function tiraRaizes() {
    if (grupoRaizes && cena && cena.objetos3d) {
      cena.objetos3d.remove(grupoRaizes);
      grupoRaizes.traverse((o) => { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); if (o.isInstancedMesh) o.dispose(); });
    }
    grupoRaizes = null;
    if (cena && cena.pedeQuadro) cena.pedeQuadro();
  }
  q("#arv-raizes").addEventListener("change", desenhaRaizes);

  function centraliza(id) {
    const a = lista.find((x) => x.stem_id === id);
    if (!a || !cena || !T) return;
    if (cena.cameraNormal) cena.cameraNormal();   // se alguém deixou a vista de cima distante (botão "De cima"), volta ao zoom 1
    const alvo = new T.Vector3(a.x, a.y, zBase(a) + 1.5);
    const dir = cena.camera.position.clone().sub(cena.controles.target);
    const dist = Math.min(Math.max(dir.length(), 4), 9);
    dir.normalize().multiplyScalar(dist);
    cena.controles.target.copy(alvo);
    cena.camera.position.copy(alvo).add(dir);
    cena.controles.update();
    cena.pedeQuadro();
  }

  // projeção de uma árvore na tela (px do canvas): base, meio e topo do fuste
  function tela(a) {
    const r = cena.canvas.getBoundingClientRect();
    const proj = (z) => {
      const v = new T.Vector3(a.x, a.y, z).project(cena.camera);
      return v.z > 1 ? null : [(v.x * 0.5 + 0.5) * r.width, (-v.y * 0.5 + 0.5) * r.height];
    };
    const zb = zBase(a);
    return { base: proj(zb), meio: proj(zb + 1.5), topo: proj(zb + Math.max(a.height_m || 3, 1.5)) };
  }
  function distSeg(p, a, b) {
    const dx = b[0] - a[0], dy = b[1] - a[1], L2 = dx * dx + dy * dy;
    const t = L2 ? Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2)) : 0;
    return Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy));
  }
  function arvoreNoClique(px, py) {
    let melhor = null, d0 = 14;
    for (const a of lista) {
      const t = tela(a);
      if (!t.base || !t.topo) continue;
      const d = distSeg([px, py], t.base, t.topo);
      if (d < d0) { d0 = d; melhor = a.stem_id; }
    }
    return melhor;
  }

  // ---------------------------------------------------------------- cliques e laço na vista
  let baixo = null;
  const canvas = cena && cena.canvas;
  function aoBaixar(ev) { baixo = [ev.clientX, ev.clientY]; }
  async function aoSoltar(ev) {
    if (!baixo || Math.hypot(ev.clientX - baixo[0], ev.clientY - baixo[1]) > 4) return;   // arrastar = girar a câmera
    const r = canvas.getBoundingClientRect(), px = ev.clientX - r.left, py = ev.clientY - r.top;
    if (modo === "adicionar") { await adicionaEm(px, py); return; }
    const id = arvoreNoClique(px, py);
    if (id != null) seleciona(id, ev.shiftKey || ev.ctrlKey || ev.metaKey, true);
  }
  if (canvas) { canvas.addEventListener("pointerdown", aoBaixar); canvas.addEventListener("pointerup", aoSoltar); }

  let sobre = null, ctx2 = null, pts = null;
  const pontoSobre = (ev) => { const r = sobre.getBoundingClientRect(); return [ev.clientX - r.left, ev.clientY - r.top]; };
  function dentroPoli(p, poli) {
    let d = false;
    for (let i = 0, j = poli.length - 1; i < poli.length; j = i++) {
      const a = poli[i], b = poli[j];
      if ((a[1] > p[1]) !== (b[1] > p[1]) && p[0] < ((b[0] - a[0]) * (p[1] - a[1])) / (b[1] - a[1]) + a[0]) d = !d;
    }
    return d;
  }
  function ligaLaco(liga) {
    if (!liga) {
      if (sobre) { sobre.remove(); sobre = null; }
      if (cena) cena.controles.enabled = true;
      return;
    }
    sobre = document.createElement("canvas");
    const area = canvas.parentElement;
    sobre.width = area.clientWidth; sobre.height = area.clientHeight;
    sobre.style.cssText = "position:absolute;left:0;top:0;width:100%;height:100%;z-index:4;cursor:crosshair;touch-action:none";
    area.appendChild(sobre);
    cena.controles.enabled = false;
    ctx2 = sobre.getContext("2d");
    sobre.addEventListener("pointerdown", (ev) => { try { sobre.setPointerCapture(ev.pointerId); } catch (e) { /* sem captura: o laço ainda funciona dentro da vista */ } pts = [pontoSobre(ev)]; });
    sobre.addEventListener("pointermove", (ev) => {
      if (!pts) return;
      pts.push(pontoSobre(ev));
      ctx2.clearRect(0, 0, sobre.width, sobre.height);
      ctx2.strokeStyle = "#ffb020"; ctx2.lineWidth = 2; ctx2.beginPath();
      pts.forEach((p, i) => (i ? ctx2.lineTo(p[0], p[1]) : ctx2.moveTo(p[0], p[1])));
      ctx2.stroke();
    });
    sobre.addEventListener("pointerup", (ev) => {
      if (!pts) return;
      const poli = pts; pts = null;
      ctx2.clearRect(0, 0, sobre.width, sobre.height);
      if (poli.length < 4) return;
      const dentro = lista.filter((a) => { const t = tela(a); return t.meio && dentroPoli(t.meio, poli); }).map((a) => a.stem_id);
      if (!ev.shiftKey && !ev.ctrlKey) sel.clear();
      dentro.forEach((id) => sel.add(id));
      marcaLinhas(true); desenha3d();
      avisa(dentro.length ? `${dentro.length} árvore(s) dentro do laço.` : "Nenhuma árvore dentro do laço. Dica: olhe de cima (botão De cima) para laçar.", dentro.length ? "ok" : "aviso");
    });
  }

  function defineModo(m) {
    if (m === modo) m = null;
    modo = m;
    ligaLaco(false);
    q("#arv-laco").classList.toggle("ativo", m === "laco");
    q("#arv-add").classList.toggle("ativo", m === "adicionar");
    q("#arv-dica").textContent = m === "laco" ? "Laço: arraste na vista 3D uma linha em volta das árvores (de preferência olhando de cima). Shift soma à seleção. Esc sai."
      : m === "adicionar" ? "Adicionar: clique num ponto do tronco na vista 3D (mostre só a faixa de altura dos troncos para acertar). O servidor mede o DAP ali. Esc sai."
      : "";
    if (m === "laco") ligaLaco(true);
  }
  q("#arv-laco").addEventListener("click", () => defineModo("laco"));
  q("#arv-add").addEventListener("click", () => defineModo("adicionar"));
  const teclas = (ev) => { if (ev.key === "Escape") defineModo(null); };
  window.addEventListener("keydown", teclas);

  // ---------------------------------------------------------------- operações
  async function opera(fn, ok) {
    if (ocupado) return;
    ocupado = true;
    try {
      const r = await fn();
      if (ok) avisa(typeof ok === "function" ? ok(r) : ok, "ok");
    } catch (e) {
      avisa(e.message, e.codigo === 409 || e.codigo === 422 ? "aviso" : "erro");
    }
    try { await recarrega(); } catch (e) { avisa(e.message, "erro"); }   // também depois de recusa: traz a lista atual (e a revisão nova)
    ocupado = false;
  }
  const ids = () => [...sel].sort((a, b) => a - b);
  const exigeSel = () => { if (!sel.size) { avisa("Selecione ao menos uma árvore (clique na tabela ou na vista, ou use o laço).", "aviso"); return false; } return true; };

  painel.querySelectorAll("button[data-sp]").forEach((b) => b.addEventListener("click", () => {
    if (exigeSel()) opera(() => pede("PATCH", "/api/arvores", { ids: ids(), sp: b.dataset.sp }), `Espécie ${b.dataset.sp} em ${sel.size} árvore(s).`);
  }));
  painel.querySelectorAll("button[data-cond]").forEach((b) => b.addEventListener("click", () => {
    if (exigeSel()) opera(() => pede("PATCH", "/api/arvores", { ids: ids(), cond: b.dataset.cond }), `Condição "${b.textContent}" em ${sel.size} árvore(s).`);
  }));
  q("#arv-rem").addEventListener("click", () => { if (exigeSel()) opera(() => pede("PATCH", "/api/arvores", { ids: ids(), deleted: true }), `${sel.size} árvore(s) removida(s). Dá para restaurar ou desfazer.`); });
  q("#arv-rest").addEventListener("click", () => { if (exigeSel()) opera(() => pede("PATCH", "/api/arvores", { ids: ids(), deleted: false }), `${sel.size} árvore(s) restaurada(s).`); });
  q("#arv-juntar").addEventListener("click", () => {
    if (sel.size < 2) { avisa("Selecione dois ou mais troncos para juntar (clique na tabela ou na vista, com Shift para somar).", "aviso"); return; }
    opera(() => pede("POST", "/api/juntar", { ids: ids() }), `${sel.size} troncos juntos em uma árvore. Dá para desfazer.`);
  });
  q("#arv-separar").addEventListener("click", () => {
    if (sel.size !== 1) { avisa("Selecione um único tronco para separar.", "aviso"); return; }
    opera(() => pede("POST", "/api/separar", { id: ids()[0] }), "Tronco separado em uma árvore própria. Dá para desfazer.");
  });
  q("#arv-desf").addEventListener("click", () => opera(() => pede("POST", "/api/desfazer", {}), (r) => {
    const acao = r.desfeita && r.desfeita.acao;
    return "Desfeito: " + (acao === "recorte" ? "mudança do recorte (rode o solo de novo)" : (acao || "última correção")) + ".";
  }));

  q("#arv-remedir").addEventListener("click", () => {
    if (!exigeSel()) return;
    const h = parseFloat(q("#arv-h").value);
    if (!(h > 0)) { avisa("Informe a altura da medida em metros (por exemplo 1,3).", "aviso"); return; }
    const alvo = ids();
    opera(async () => {
      let ok = 0; const falhas = [];
      for (const id of alvo) {
        try { await pede("POST", `/api/arvores/${id}/remedir`, { h }); ok++; }
        catch (e) { if (e.codigo === 409) throw e; falhas.push(id); }
      }
      if (!ok) throw new Error(`Não foi possível medir o DAP a ${h.toLocaleString("pt-BR")} m (poucos pontos ou arco menor que 90 graus). Tente outra altura.`);
      return { ok, falhas };
    }, (r) => `DAP remedido a ${h.toLocaleString("pt-BR")} m em ${r.ok} árvore(s)` + (r.falhas.length ? `; sem pontos ou arco suficiente em: ${r.falhas.join(", ")}.` : "."));
  });

  async function adicionaEm(px, py) {
    if (ocupado) return;
    const p = cena.pega(px, py);
    if (!p) { avisa("Nenhum ponto da nuvem sob o clique. Clique bem em cima do tronco.", "aviso"); return; }
    const h = parseFloat(q("#arv-h").value) || 1.3;
    const dap = parseFloat(q("#arv-dap").value);
    const corpo = { x: p.x, y: p.y, h };
    if (dap > 0) corpo.dbh_manual = dap;
    await opera(async () => {
      const a = await pede("POST", "/api/arvores", corpo);
      sel.clear(); sel.add(a.stem_id);
      return a;
    }, (a) => `Árvore ${a.stem_id} adicionada (DAP ${num(a.dbh_cm)} cm).`);
    marcaLinhas(true);
  }

  q("#arv-todas").addEventListener("click", () => { lista.forEach((a) => sel.add(a.stem_id)); marcaLinhas(false); desenha3d(); });
  q("#arv-nenhuma").addEventListener("click", () => { sel.clear(); marcaLinhas(false); desenha3d(); });
  q("#arv-seguir").addEventListener("click", () => ctx.vaiPara("relatorio"));

  // ---------------------------------------------------------------- detectar
  async function detecta(reprocessa = false) {
    if (ocupado) return;
    ocupado = true;
    const prog = q("#arv-prog"), msg = q("#arv-msg");
    prog.hidden = false; prog.value = 0;
    q("#arv-det").disabled = true;
    const espera = async (r) => api.tarefa(r.tarefa, (t) => { prog.value = t.progresso || 0; msg.textContent = t.texto; });
    try {
      if (reprocessa || !estado.solo) { await espera(await api.solo()); estado.solo = true; }
      let det;
      try { det = await espera(await api.detectar()); }
      catch (e) {
        if (e.codigo === 409 && /solo/i.test(e.message) && !reprocessa) { await espera(await api.solo()); estado.solo = true; det = await espera(await api.detectar()); }
        else throw e;
      }
      msg.textContent = `${det.n_arvores} fustes detectados.`;
      avisa(`${det.n_arvores} fustes detectados. Revise a tabela: ordene por arco, erro ou raiz para ver os mais duvidosos.`, "ok");
      sel.clear();
    } catch (e) {
      msg.textContent = "";
      avisa(e.message, e.codigo === 422 || e.codigo === 409 ? "aviso" : "erro");
    }
    prog.hidden = true;
    q("#arv-det").disabled = false;
    ocupado = false;
    try { await recarrega(false); } catch (e) { avisa(e.message, "erro"); }
  }
  q("#arv-det").addEventListener("click", () => detecta(false));

  // ---------------------------------------------------------------- início
  try { await recarrega(); } catch (e) { q("#arv-msg").textContent = e.message; }

  return () => {   // limpeza ao sair do passo
    window.removeEventListener("keydown", teclas);
    if (canvas) { canvas.removeEventListener("pointerdown", aoBaixar); canvas.removeEventListener("pointerup", aoSoltar); }
    ligaLaco(false);
    tira3d();
    tiraRaizes();
    estilo.remove();
    if (lateral) lateral.style.width = larguraAntes;
  };
}
