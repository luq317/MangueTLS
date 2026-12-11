// Passo 3: solo (MDT) e altura normalizada. Roda o MDT no recorte, mostra a malha do terreno sobre a nuvem,
// a altura normalizada (altura acima do solo) e o aviso quando falta chão em mais de 30% das células.
const fmt = (v, d) => Number(v).toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d });
const CAMADA = "mdt";

export function monta(ctx) {
  const { api, cena, painel, estado, avisa } = ctx;
  const T = cena && cena.THREE;
  let malha = null;

  painel.innerHTML = `
    <div class="nota">O solo (MDT, modelo digital do terreno) é estimado dentro do recorte. Depois dele, cada ponto passa a ter a altura acima do chão,
    que é o que a detecção de troncos usa. Se faltar chão em muitas células, o app avisa.</div>
    <button id="so-rodar" class="principal">Calcular solo e altura</button>
    <progress id="so-prog" max="1" value="0" hidden></progress>
    <div id="so-msg" class="nota"></div>
    <div id="so-aviso" class="aviso" hidden></div>
    <div id="so-res" class="nota"></div>
    <div class="grupo" id="so-vista" hidden>
      <label><input type="checkbox" id="so-mdt" checked> Mostrar o MDT (malha do terreno)</label>
      <button id="so-norm">Colorir pela altura acima do solo</button>
      <button id="so-bruta">Colorir pela altura original</button>
    </div>
    <button id="so-seguir" class="principal" hidden>Ir para o passo 5: Árvores</button>`;
  const q = (s) => painel.querySelector(s);

  function tiraMalha() {
    if (malha && cena && cena.objetos3d) { cena.objetos3d.remove(malha); malha.geometry.dispose(); malha.material.dispose(); }
    malha = null;
  }
  function desenhaMdt(m) {
    tiraMalha();
    if (!T || !cena.objetos3d) return;
    const { nx, ny, x0, y0, passo, z } = m;
    const pos = new Float32Array(nx * ny * 3);
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const k = j * nx + i, v = z[k];
      pos.set([x0 + i * passo, y0 + j * passo, v === null ? 0 : v], 3 * k);
    }
    const idx = [];
    for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
      const a = j * nx + i, b = a + 1, c = a + nx, d = c + 1;
      if (z[a] === null || z[b] === null || z[c] === null || z[d] === null) continue;   // fora do recorte: sem triângulo
      idx.push(a, b, d, a, d, c);
    }
    const g = new T.BufferGeometry();
    g.setAttribute("position", new T.BufferAttribute(pos, 3));
    g.setIndex(idx);
    malha = new T.Mesh(g, new T.MeshBasicMaterial({ color: 0xb08850, wireframe: true, transparent: true, opacity: 0.8, depthTest: true }));
    malha.name = CAMADA;
    cena.objetos3d.add(malha);
    if (cena.pedeQuadro) cena.pedeQuadro();
  }
  function mostra(r) {
    q("#so-res").innerHTML = `Altura acima do solo: mediana <b>${fmt(r.altura.p50_m, 1)} m</b>, 95% dos pontos abaixo de <b>${fmt(r.altura.p95_m, 1)} m</b>, máxima ${fmt(r.altura.max_m, 1)} m.<br>` +
      `Pontos no recorte: ${r.pontos.toLocaleString("pt-BR")}. Células do MDT sem ponto do chão: ${r.lacuna_solo == null ? "?" : (100 * r.lacuna_solo).toFixed(0) + "%"}.`;
    const av = q("#so-aviso");
    av.hidden = !r.aviso; av.textContent = r.aviso || "";
    q("#so-vista").hidden = false; q("#so-seguir").hidden = false;
  }

  q("#so-rodar").addEventListener("click", async () => {
    const btn = q("#so-rodar"), prog = q("#so-prog"), msg = q("#so-msg");
    btn.disabled = true; prog.hidden = false; prog.value = 0; msg.textContent = "Iniciando…";
    try {
      const { tarefa } = await api.solo();
      const r = await api.tarefa(tarefa, (t) => { prog.value = t.progresso || 0; msg.textContent = t.mensagem || ""; });
      estado.solo = true; estado.resultadoSolo = r;
      desenhaMdt(r.mdt); mostra(r);
      if (r.aviso) avisa(r.aviso, "aviso"); else avisa("Solo pronto.", "ok");
    } catch (e) { avisa(e.message, "erro"); }
    finally { btn.disabled = false; prog.hidden = true; msg.textContent = ""; }
  });
  q("#so-mdt").addEventListener("change", (e) => { if (malha) { malha.visible = e.target.checked; cena.pedeQuadro && cena.pedeQuadro(); } });
  async function cor(modo) {
    try { await cena.trocaModo(modo); }
    catch (e) { avisa(modo === "altura_norm" ? "A vista ainda não sabe colorir pela altura acima do solo (modo altura_norm)." : e.message, "aviso"); }
  }
  q("#so-norm").addEventListener("click", () => cor("altura_norm"));
  q("#so-bruta").addEventListener("click", () => cor("altura"));
  q("#so-seguir").addEventListener("click", () => ctx.vaiPara("arvores"));

  if (estado.resultadoSolo && estado.solo) { desenhaMdt(estado.resultadoSolo.mdt); mostra(estado.resultadoSolo); }
  return tiraMalha;
}
