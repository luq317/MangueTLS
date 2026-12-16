// Vista 3D da nuvem (THREE.Points). Eixo Z para cima. Coordenadas locais (ver FORMATO.md).
import * as THREE from "./vendor/three.module.js";
import { OrbitControls } from "./vendor/OrbitControls.js";

const MODOS = { altura: 0, altura_norm: 0, arvore: 1, classe: 2, fixa: 3, rgb: 4, intensidade: 5 };  // altura_norm usa a mesma rampa de cor (o servidor entrega o valor)

const VERT = `
attribute float valor;
attribute vec3 cor;   // so no modo rgb; sem ela o atributo fica em zero
uniform float uTamanho;
uniform float uZmin;
uniform float uZmax;
uniform vec4 uRect;      // x0 y0 x1 y1 (local): pontos da amostra dentro dele ficam escondidos
uniform float uRectOn;
varying float vValor;
varying vec3 vCor;
void main() {
  vValor = valor;
  vCor = cor;
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  gl_Position = projectionMatrix * mv;
  gl_PointSize = uTamanho;
  bool fora = position.z < uZmin || position.z > uZmax;
  bool escondido = uRectOn > 0.5 && position.x >= uRect.x && position.x <= uRect.z && position.y >= uRect.y && position.y <= uRect.w;
  if (fora || escondido) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
}`;

const FRAG = `
precision mediump float;
uniform float uModo;
uniform vec3 uCor;
varying float vValor;
varying vec3 vCor;
vec3 rampa(float t) {
  // azul -> ciano -> verde -> amarelo -> vermelho
  t = clamp(t, 0.0, 1.0) * 4.0;
  vec3 a = vec3(0.15, 0.25, 0.85);
  vec3 b = vec3(0.10, 0.75, 0.85);
  vec3 c = vec3(0.20, 0.80, 0.30);
  vec3 d = vec3(0.95, 0.85, 0.15);
  vec3 e = vec3(0.85, 0.15, 0.10);
  if (t < 1.0) return mix(a, b, t);
  if (t < 2.0) return mix(b, c, t - 1.0);
  if (t < 3.0) return mix(c, d, t - 2.0);
  return mix(d, e, t - 3.0);
}
vec3 hsv(float h, float s, float v) {
  vec3 k = clamp(abs(mod(h * 6.0 + vec3(0.0, 4.0, 2.0), 6.0) - 3.0) - 1.0, 0.0, 1.0);
  return v * mix(vec3(1.0), k, s);
}
void main() {
  vec3 cor;
  if (uModo < 0.5) cor = rampa(vValor / 255.0);
  else if (uModo < 1.5) {
    if (vValor < 0.5) cor = vec3(0.42);
    else cor = hsv(fract(vValor * 0.61803399), 0.75, 0.95);
  } else if (uModo < 2.5) {
    float c = floor(vValor + 0.5);   // codigos do servidor: 1 outro, 2 solo, 3 tronco, 4 raiz (0 = sem classe)
    if (c < 1.5) cor = vec3(0.55);                    // outro / sem classe: cinza
    else if (c < 2.5) cor = vec3(0.78, 0.64, 0.43);   // solo: marrom claro
    else if (c < 3.5) cor = vec3(0.24, 0.48, 1.00);   // tronco: azul
    else cor = vec3(0.60, 0.24, 0.05);                // raiz: marrom escuro queimado
  } else if (uModo < 3.5) cor = uCor;
  else if (uModo < 4.5) cor = vCor;
  else cor = vec3(clamp(vValor / 255.0, 0.0, 1.0));
  gl_FragColor = vec4(cor, 1.0);
}`;

export function criaVista(container, opc = {}) {
  const avisa = opc.avisa || (() => {});
  const api = opc.api;
  const canvas = document.createElement("canvas");
  container.appendChild(canvas);

  // WebGL2 primeiro; se nao houver, o three.js (r160) cai para WebGL1.
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: "high-performance" });
  } catch (e) {
    avisa("Este navegador ou placa de vídeo não consegue desenhar em 3D (WebGL). Experimente Chrome, Edge ou Firefox atualizados.", "erro");
    throw e;
  }
  renderer.setClearColor(0x14181c, 1);
  const pixelRatio = Math.min(window.devicePixelRatio || 1, 1.5);
  renderer.setPixelRatio(pixelRatio);

  const cena3 = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(50, 1, 0.1, 5000);
  camera.up.set(0, 0, 1);
  camera.position.set(30, -30, 20);
  const ctl = new OrbitControls(camera, canvas);
  ctl.enableDamping = false;
  ctl.screenSpacePanning = true;
  ctl.maxPolarAngle = Math.PI;

  const estado = { modo: "altura", tamanho: 2, zmin: -1e9, zmax: 1e9, zlo: 0, zhi: 1, extent: [10, 10, 10] };
  const camadas = new Map();
  let sujo = true;

  function material(opcoes = {}) {
    return new THREE.ShaderMaterial({
      vertexShader: VERT,
      fragmentShader: FRAG,
      uniforms: {
        uTamanho: { value: opcoes.tamanho || estado.tamanho * pixelRatio },
        uZmin: { value: estado.zmin },
        uZmax: { value: estado.zmax },
        uRect: { value: new THREE.Vector4(0, 0, 0, 0) },
        uRectOn: { value: 0 },
        uModo: { value: opcoes.cor ? MODOS.fixa : MODOS[estado.modo] },
        uCor: { value: new THREE.Color(...(opcoes.cor || [1, 1, 1])) },
      },
    });
  }

  function aplicaUniformes() {
    for (const c of camadas.values()) {
      const u = c.points.material.uniforms;
      u.uZmin.value = estado.zmin;
      u.uZmax.value = estado.zmax;
      if (!c.cor) { u.uModo.value = MODOS[estado.modo]; u.uTamanho.value = estado.tamanho * pixelRatio; }
    }
    sujo = true;
  }

  function redimensiona() {
    const w = container.clientWidth || 800, h = container.clientHeight || 600;
    renderer.setSize(w, h, false);
    canvas.style.width = "100%";
    canvas.style.height = "100%";
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    sujo = true;
  }
  new ResizeObserver(redimensiona).observe(container);
  redimensiona();

  function renderiza() {
    ctl.update();
    renderer.render(cena3, camera);
    sujo = false;
  }
  function laco() {
    if (sujo) renderiza();
    requestAnimationFrame(laco);
  }
  ctl.addEventListener("change", () => { sujo = true; });
  requestAnimationFrame(laco);

  // ---------------------------------------------------------------- camadas
  // Vista de cima quase ortogonal: a câmera fica a >= 10x a amplitude de altura acima da nuvem e o zoom da câmera
  // compensa a distância, para a área ficar do mesmo tamanho na tela. Assim a copa não se afasta do contorno traçado no chão.
  // dAjuste: distância do alvo que enche a tela com zoom 1.
  // Zoom 1 e planos de corte/distância máxima do enquadramento 3D normal (usado por enquadra() e cameraNormal()).
  function planosNormais(raio) {
    camera.zoom = 1;
    camera.near = raio / 1000; camera.far = raio * 50;
    camera.updateProjectionMatrix();
    ctl.minDistance = 0.5; ctl.maxDistance = raio * 10;
  }
  function topoDistante(cx, cy, zAlvo, dAjuste) {
    const D = Math.max(dAjuste, 10 * (estado.zhi - estado.zlo) + Math.max(0, estado.zhi - zAlvo));
    ctl.target.set(cx, cy, zAlvo);
    camera.position.set(cx, cy - D * 0.001, zAlvo + D);
    camera.zoom = D / dAjuste;
    camera.near = Math.min(camera.near, D / 100); camera.far = Math.max(camera.far, D * 3);
    camera.updateProjectionMatrix();
    ctl.maxDistance = Math.max(ctl.maxDistance, D * 3);
    ctl.update();
    sujo = true;
  }
  const cena = {
    THREE, camera, controles: ctl, renderer, canvas, estado,
    renderiza, pedeQuadro: () => { sujo = true; },

    // dados: {xyz: Float32Array, valor?: Uint8Array, rgb?: Uint8Array (n*3), cor?: [r,g,b] (0-1), tamanho?: px, escondeRect?: bool, ignoraClip?: bool}
    adicionaCamada(nome, dados) {
      cena.removeCamada(nome);
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(dados.xyz, 3));
      const n = dados.xyz.length / 3;
      const valor = dados.valor || new Uint8Array(n);
      g.setAttribute("valor", new THREE.BufferAttribute(valor, 1, false));
      if (dados.rgb) g.setAttribute("cor", new THREE.BufferAttribute(dados.rgb, 3, true));
      const pts = new THREE.Points(g, material({ cor: dados.cor, tamanho: dados.tamanho && dados.tamanho * pixelRatio }));
      pts.frustumCulled = false;
      cena3.add(pts);
      camadas.set(nome, { points: pts, xyz: dados.xyz, n, cor: dados.cor, cab: dados.cab });
      aplicaUniformes();
      return pts;
    },
    removeCamada(nome) {
      const c = camadas.get(nome);
      if (!c) return;
      cena3.remove(c.points);
      c.points.geometry.dispose();
      c.points.material.dispose();
      camadas.delete(nome);
      sujo = true;
    },
    temCamada: (nome) => camadas.has(nome),
    camada: (nome) => camadas.get(nome),
    objetos3d: cena3, // para a Tarefa 5/6 adicionarem linhas, cilindros etc. (THREE.Object3D)

    setModoCor(modo) {
      if (!(modo in MODOS) || modo === "fixa") throw new Error(`Modo de cor desconhecido: ${modo}`);
      estado.modo = modo;
      aplicaUniformes();
    },
    setTamanho(px) { estado.tamanho = px; aplicaUniformes(); },
    // Recorte por altura em z local (mesma unidade das coordenadas da nuvem). Sem argumentos, desfaz.
    setClipAltura(zmin = -1e9, zmax = 1e9) {
      estado.zmin = zmin; estado.zmax = zmax;
      aplicaUniformes();
    },

    // Quadro que enquadra a camada (ou todas): ponto central e distancia
    enquadra() {
      const box = new THREE.Box3();
      for (const c of camadas.values()) {
        if (c.cor) continue;
        const a = c.xyz;
        const passo = Math.max(1, Math.floor(c.n / 50000));
        for (let i = 0; i < c.n; i += passo) box.expandByPoint(new THREE.Vector3(a[3 * i], a[3 * i + 1], a[3 * i + 2]));
      }
      if (box.isEmpty()) return;
      const centro = box.getCenter(new THREE.Vector3());
      const tam = box.getSize(new THREE.Vector3());
      estado.zlo = box.min.z; estado.zhi = box.max.z;
      const raio = Math.max(tam.x, tam.y, tam.z, 1);
      ctl.target.copy(centro);
      camera.position.set(centro.x + raio * 0.9, centro.y - raio * 0.9, centro.z + raio * 0.7);
      estado.raio = raio;
      planosNormais(raio);
      ctl.update();
      sujo = true;
      if (cena.aoEnquadrar) cena.aoEnquadrar({ zlo: box.min.z, zhi: box.max.z, tam: tam.toArray() });
    },
    // Vista de cima ajustada a um polígono (cantos locais). A câmera fica acima do ponto mais alto, para não cortar a copa.
    enquadraCaixa(cantos) {
      if (!cantos || !cantos.length) return;
      const xs = cantos.map((c) => c[0]), ys = cantos.map((c) => c[1]);
      const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
      const t = Math.tan((camera.fov * Math.PI) / 360) * 2;
      const dAjuste = Math.max(1.15 * Math.max((y1 - y0) / t, (x1 - x0) / (t * Math.max(camera.aspect, 0.1))), 2);   // distância que enche a tela com zoom 1
      const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
      topoDistante(cx, cy, estado.zlo, dAjuste);
    },
    // Desfaz a vista de cima distante: volta ao zoom 1 e aos planos normais, aproximando a câmera para a tela parecer a mesma.
    cameraNormal() {
      if (camera.zoom !== 1) {
        const dir = camera.position.clone().sub(ctl.target);
        camera.position.copy(ctl.target).add(dir.multiplyScalar(1 / camera.zoom));
      }
      planosNormais(estado.raio || Math.max(...estado.extent, 1));
      ctl.update();
      sujo = true;
    },
    olhaDeCima() {   // mesma área na tela, mas com a câmera longe (quase mapa)
      const dAjuste = camera.position.distanceTo(ctl.target) / camera.zoom;
      topoDistante(ctl.target.x, ctl.target.y, ctl.target.z, dAjuste);
    },

    // Ponto mais proximo do raio do clique (x,y em pixels do canvas). Devolve {x,y,z} local ou null.
    pega(px, py) {
      const r = canvas.getBoundingClientRect();
      const ndc = new THREE.Vector2(((px) / r.width) * 2 - 1, -((py) / r.height) * 2 + 1);
      const ray = new THREE.Raycaster();
      ray.setFromCamera(ndc, camera);
      const o = ray.ray.origin, d = ray.ray.direction;
      const tanPx = Math.tan((camera.fov * Math.PI) / 360) / camera.zoom * 2 / r.height * 5; // 5 px de tolerancia
      let melhor = null, tMelhor = Infinity;
      for (const c of camadas.values()) {
        if (c.cor) continue;
        const a = c.xyz;
        for (let i = 0; i < c.n; i++) {
          const x = a[3 * i] - o.x, y = a[3 * i + 1] - o.y, z = a[3 * i + 2] - o.z;
          const zz = a[3 * i + 2];
          if (zz < estado.zmin || zz > estado.zmax) continue;
          const t = x * d.x + y * d.y + z * d.z;
          if (t <= 0 || t >= tMelhor) continue;
          const perp2 = x * x + y * y + z * z - t * t;
          const lim = t * tanPx;
          if (perp2 < lim * lim) { tMelhor = t; melhor = i; melhorC = a; }
        }
      }
      return melhor === null ? null : { x: melhorC[3 * melhor], y: melhorC[3 * melhor + 1], z: melhorC[3 * melhor + 2] };
    },

    // Mede quadros por segundo girando a camera (para o registro de desempenho).
    medeFps(segundos = 5) {
      return new Promise((resolve) => {
        const t0 = performance.now(), dts = [];
        let ult = t0;
        function q(agora) {
          dts.push(agora - ult); ult = agora;
          const ang = 0.01;
          const p = camera.position.clone().sub(ctl.target);
          const c = Math.cos(ang), s = Math.sin(ang);
          camera.position.set(ctl.target.x + p.x * c - p.y * s, ctl.target.y + p.x * s + p.y * c, ctl.target.z + p.z);
          renderiza();
          if (agora - t0 < segundos * 1000) requestAnimationFrame(q);
          else {
            dts.shift();
            const ord = dts.slice().sort((a, b) => a - b);
            const med = dts.reduce((a, b) => a + b, 0) / dts.length;
            resolve({ quadros: dts.length, fps: 1000 / med, pior_ms: ord[ord.length - 1], p95_ms: ord[Math.floor(ord.length * 0.95)], pontos: [...camadas.values()].reduce((a, c) => a + c.n, 0) });
          }
        }
        requestAnimationFrame(q);
      });
    },
  };
  let melhorC = null;

  // ---------------------------------------------------------------- recorte: faixa, escurecimento e alças
  // Tudo transparente (opacidade 1 na faixa e nas alças) para entrar no mesmo passe da sombra e vencer pelo renderOrder.
  // Faixa e alças são malhas (a maioria dos navegadores ignora a espessura de THREE.Line) e ficam sem teste de profundidade,
  // para a nuvem não esconder o contorno. Tudo no plano z = zlo, o mesmo plano onde o clique do mouse é convertido em x,y.
  const ESTILO_RECORTE = {
    desenho: { faixa: 0xffea00, borda: 0x0d0d0d },
    proposto: { faixa: 0xffea00, borda: 0x0d0d0d },
    aplicado: { faixa: 0xffffff, borda: 0x0d0d0d },
  };
  const recortes = new Map();   // estado -> {cantos, opc, lado, grupo}
  const alturaVisivel = () => 2 * camera.position.distanceTo(ctl.target) * Math.tan((camera.fov * Math.PI) / 360) / camera.zoom;
  const ladoVisivel = () => alturaVisivel() * Math.max(camera.aspect, 1);
  const pxMundo = () => alturaVisivel() / Math.max(canvas.clientHeight, 1);

  function geoFaixa(pts, fechado, larg, z) {
    const h = larg / 2, v = [];
    const n = fechado ? pts.length : pts.length - 1;
    for (let i = 0; i < n; i++) {
      const a = pts[i], b = pts[(i + 1) % pts.length];
      const L = Math.hypot(b[0] - a[0], b[1] - a[1]);
      if (L < 1e-9) continue;
      const dx = (b[0] - a[0]) / L, dy = (b[1] - a[1]) / L, nx = -dy * h, ny = dx * h;
      const A = [a[0] - dx * h, a[1] - dy * h], B = [b[0] + dx * h, b[1] + dy * h];
      const q = [[A[0] + nx, A[1] + ny], [A[0] - nx, A[1] - ny], [B[0] - nx, B[1] - ny], [B[0] + nx, B[1] + ny]];
      for (const k of [0, 1, 2, 0, 2, 3]) v.push(q[k][0], q[k][1], z);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(v, 3));
    return g;
  }
  function malha(geo, cor, ordem, opacidade = 1) {
    const m = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: cor, side: THREE.DoubleSide, depthTest: false, depthWrite: false, transparent: true, opacity: opacidade }));
    m.renderOrder = ordem; m.raycast = () => {};   // não captura cliques
    return m;
  }
  function removeRecorte(e) {
    const r = recortes.get(e);
    if (!r) return;
    cena3.remove(r.grupo);
    r.grupo.traverse((o) => { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); });
    recortes.delete(e);
  }
  function constroiRecorte(e, cantos, opc) {
    const est = ESTILO_RECORTE[e] || ESTILO_RECORTE.proposto;
    const aberto = !!opc.aberto, lado = ladoVisivel(), larg = Math.max(0.15, 0.006 * lado), z = estado.zlo;
    const grupo = new THREE.Group();
    grupo.name = "recorte-" + e;
    if (opc.escurece ?? e !== "aplicado") {
      if (!aberto && cantos.length >= 3) {
        const box = new THREE.Box3();
        const c = camadas.get("amostra");
        if (c) {
          const passo = Math.max(1, Math.floor(c.n / 20000));
          for (let i = 0; i < c.n; i += passo) box.expandByPoint(new THREE.Vector3(c.xyz[3 * i], c.xyz[3 * i + 1], 0));
        }
        for (const p of cantos) box.expandByPoint(new THREE.Vector3(p[0], p[1], 0));
        box.expandByScalar(lado * 0.1);
        const forma = new THREE.Shape([new THREE.Vector2(box.min.x, box.min.y), new THREE.Vector2(box.max.x, box.min.y), new THREE.Vector2(box.max.x, box.max.y), new THREE.Vector2(box.min.x, box.max.y)]);
        forma.holes.push(new THREE.Path(cantos.map((p) => new THREE.Vector2(p[0], p[1]))));
        const sombra = malha(new THREE.ShapeGeometry(forma), 0x000000, 5, 0.55);
        sombra.position.z = z;
        grupo.add(sombra);
      }
    }
    if (cantos.length >= 2) {
      const borda = malha(geoFaixa(cantos, !aberto, larg * 2, z), est.borda, 6);
      const faixa = malha(geoFaixa(cantos, !aberto, larg, z), est.faixa, 7);
      grupo.add(borda, faixa);
    }
    if (opc.alcas) {
      const px = pxMundo();
      for (const p of cantos) {
        const fora = malha(new THREE.PlaneGeometry(20 * px, 20 * px), 0x0d0d0d, 8);
        const dentro = malha(new THREE.PlaneGeometry(14 * px, 14 * px), 0xffffff, 9);
        fora.position.set(p[0], p[1], z); dentro.position.set(p[0], p[1], z);
        grupo.add(fora, dentro);
      }
    }
    cena3.add(grupo);
    recortes.set(e, { cantos, opc, lado, grupo });
  }

  // Liga e desliga os movimentos da câmera (usado enquanto o usuário desenha ou arrasta uma alça).
  cena.travaCamera = (trava) => { ctl.enableRotate = !trava; ctl.enablePan = !trava; ctl.enableZoom = !trava; };
  // cantos: [[x,y],...] locais. estado: "desenho" | "proposto" | "aplicado". Opções: alcas, escurece, aberto (linha sem fechar).
  // Sem cantos, apaga o desenho daquele estado.
  cena.desenhaRecorte = (cantos, opc = {}) => {
    const e = opc.estado || "proposto";
    removeRecorte(e);
    if (cantos && cantos.length >= 2) constroiRecorte(e, cantos, opc);
    sujo = true;
  };
  cena.limpaRecorte = () => { for (const e of [...recortes.keys()]) removeRecorte(e); sujo = true; };
  // Posição na tela (pixels do canvas) de um canto, para o teste de proximidade das alças.
  cena.cantoNaTela = (x, y) => {
    const r = canvas.getBoundingClientRect(), p = new THREE.Vector3(x, y, estado.zlo).project(camera);
    return [r.left + ((p.x + 1) / 2) * r.width, r.top + ((1 - p.y) / 2) * r.height];
  };
  // A faixa e as alças têm tamanho fixo na tela: refaz quando o zoom muda o bastante.
  ctl.addEventListener("change", () => {
    const l = ladoVisivel();
    for (const [e, r] of [...recortes]) if (Math.abs(l / r.lado - 1) > 0.05) { removeRecorte(e); constroiRecorte(e, r.cantos, r.opc); }
  });

  // ---------------------------------------------------------------- carga da nuvem
  let amostraCab = null, amostraSoRecorte = false;
  let sinalAmostra = null, sinalRegiao = null, temporizador = null, geracaoRegiao = 0;
  const modosServidor = ["altura", "altura_norm", "arvore", "classe", "rgb", "intensidade"];

  cena.carregaAmostra = async function (n = 3000000, reenquadra = true, { soRecorte = false } = {}) {
    if (estado.modo === "classe") {   // a rota de amostra não conhece as classes: usa a amostra de classes, ou volta para a altura se a classificação caducou
      try {
        const cab = await cena.carregaClasses();
        if (reenquadra) cena.enquadra();
        return cab;
      } catch (e) {
        if (e.name === "AbortError") throw e;
        estado.modo = "altura";
        if (cena.aoModo) cena.aoModo("altura");
        avisa("A classificação não vale mais (recorte, solo ou árvores mudaram): voltei para a cor por altura. Classifique de novo no passo 4.", "aviso");
      }
    }
    if (sinalAmostra) sinalAmostra.abort();
    sinalAmostra = new AbortController();
    // Uma região pedida antes desta amostra nunca pode chegar depois dela: cancela o temporizador e o pedido em andamento.
    clearTimeout(temporizador);
    geracaoRegiao++;
    if (sinalRegiao) sinalRegiao.abort();
    cena.removeCamada("regiao");
    amostraSoRecorte = soRecorte;
    estado.soRecorte = soRecorte;
    estado.classes = false;   // amostra normal: sai do "ver por classe"
    const modo = estado.modo;
    const r = await api.amostra(n, modo, sinalAmostra.signal, soRecorte);
    amostraCab = r.cab;
    estado.totalAmostra = r.cab.total;
    cena.adicionaCamada("amostra", r);
    estado.extent = r.cab.extent;
    estado.origin = r.cab.origin;
    if (reenquadra) cena.enquadra();
    aplicaUniformes();
    if (cena.aoCarregar) cena.aoCarregar(r.cab);
    return r.cab;
  };

  // Ao mudar o modo de cor, o servidor recalcula o campo valor (mesma ordem dos pontos).
  cena.trocaModo = async function (modo) {
    if (!modosServidor.includes(modo)) throw new Error(`O modo "${modo}" não está disponível.`);
    if (modo === "classe") return cena.carregaClasses();
    const ant = estado.modo;
    estado.modo = modo;
    if (!camadas.has("amostra")) { aplicaUniformes(); return; }
    try {
      await cena.carregaAmostra(3000000, false, { soRecorte: amostraSoRecorte });
    } catch (e) {
      estado.modo = ant;
      aplicaUniformes();
      throw e;
    }
    if (cena.aoModo) cena.aoModo(modo);
  };

  // Modo classe: a amostra vem de /api/classes_amostra (cada ponto com a classe da última classificação). Não busca regiões
  // (a rota de região não conhece as classes). Sem classificação o servidor responde 409 e o modo anterior continua.
  let sinalClasses = null;
  cena.carregaClasses = async function () {
    if (sinalClasses) sinalClasses.abort();
    sinalClasses = new AbortController();
    const r = await api.classesAmostra(sinalClasses.signal);
    clearTimeout(temporizador);
    geracaoRegiao++;
    if (sinalRegiao) sinalRegiao.abort();
    cena.removeCamada("regiao");
    if (sinalAmostra) sinalAmostra.abort();
    estado.modo = "classe";
    estado.classes = true;
    amostraCab = r.cab;
    amostraSoRecorte = true;   // as classes só existem dentro do recorte
    estado.soRecorte = true;
    estado.totalAmostra = r.cab.total;
    cena.adicionaCamada("amostra", r);
    estado.extent = r.cab.extent;
    estado.origin = r.cab.origin;
    aplicaUniformes();
    if (cena.aoCarregar) cena.aoCarregar(r.cab);
    if (cena.aoModo) cena.aoModo("classe");
    return r.cab;
  };

  // Regioes: se a amostra nao tem todos os pontos e a camera esta perto, busca os pontos do retangulo visivel.
  async function carregaRegiao() {
    if (!amostraCab || !camadas.has("amostra") || estado.classes) return;
    if (amostraCab.n >= amostraCab.total) return; // a amostra ja tem todos
    const dist = camera.position.distanceTo(ctl.target);
    const meia = (dist * Math.tan((camera.fov * Math.PI) / 360) / camera.zoom) * Math.max(camera.aspect, 1);
    const ex = estado.extent;
    if (meia * 2 > 0.45 * Math.max(ex[0], ex[1])) { // longe: so a amostra
      cena.removeCamada("regiao");
      camadas.get("amostra").points.material.uniforms.uRectOn.value = 0;
      sujo = true;
      return;
    }
    const cx = ctl.target.x, cy = ctl.target.y;
    const rect = [cx - meia, cy - meia, cx + meia, cy + meia];
    if (sinalRegiao) sinalRegiao.abort();
    sinalRegiao = new AbortController();
    const geracao = ++geracaoRegiao;
    try {
      const r = await api.regiao(...rect, 2000000, estado.modo, sinalRegiao.signal, amostraSoRecorte);
      if (geracao !== geracaoRegiao) return; // uma amostra nova (ou outro pedido) chegou enquanto esta vinha
      cena.adicionaCamada("regiao", r);
      const u = camadas.get("amostra").points.material.uniforms;
      u.uRect.value.set(...rect);
      u.uRectOn.value = 1;
      cena.regiaoAtual = { rect, n: r.cab.n, total: r.cab.total };
      if (cena.aoRegiao) cena.aoRegiao(cena.regiaoAtual);
      sujo = true;
    } catch (e) {
      if (e.name !== "AbortError") avisa(e.message, "erro");
    }
  }
  ctl.addEventListener("end", () => {
    clearTimeout(temporizador);
    temporizador = setTimeout(carregaRegiao, 350);
  });

  return cena;
}
