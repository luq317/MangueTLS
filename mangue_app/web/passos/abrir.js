// Passo 1: escolher a nuvem num seletor de arquivos (ou digitar o caminho), ou reabrir um projeto recente, e carregar a vista 3D.
import { duracao } from "../api.js";
const tamanho = (b) => (b >= 1e9 ? (b / 1e9).toFixed(1) + " GB" : b >= 1e6 ? (b / 1e6).toFixed(0) + " MB" : Math.max(1, Math.round(b / 1e3)) + " KB");

export async function monta(ctx) {
  const { api, cena, painel, estado, avisa } = ctx;
  let ini = {};
  try { ini = await api.inicio(); } catch (e) { avisa(e.message, "erro"); }

  painel.innerHTML = `
    <div id="ab-recentes" hidden>
      <label>Projetos recentes</label>
      <div class="seletor"><ul id="ab-lista-proj"></ul></div>
    </div>
    <label for="ab-voxel">Tamanho do voxel de redução (m)</label>
    <input id="ab-voxel" type="number" min="0.005" max="0.5" step="0.005" value="0.02">
    <div class="nota">Voxel menor guarda mais detalhe e usa mais memória. Em computador com 8 GB, use 0,02 ou mais.</div>
    <button id="ab-procurar" class="principal">Procurar nuvem no computador…</button>
    <div class="nota">Abre a janela de arquivos do sistema. Formatos: E57, LAS, LAZ, XYZ, PTS e CSV. Se a janela não aparecer, ela pode ter aberto atrás do navegador.</div>
    <label for="ab-nuvem">Ou cole o caminho completo do arquivo</label>
    <input id="ab-nuvem" type="text" placeholder="Ex.: C:\\Dados\\parcela.e57 ou /Users/nome/parcela.laz" spellcheck="false">
    <button id="ab-abrir">Abrir este caminho</button>
    <details id="ab-navegar"><summary>Navegar pelas pastas do usuário</summary>
    <div class="seletor">
      <div class="cam"><button id="ab-sobe" title="Pasta acima">↑</button><span id="ab-pasta"></span></div>
      <ul id="ab-lista"></ul>
    </div></details>
    <div id="ab-camadas" hidden></div>
    <progress id="ab-prog" max="1" value="0" hidden></progress>
    <div id="ab-msg" class="nota"></div>
    <div id="ab-res" class="nota"></div>`;
  const q = (s) => painel.querySelector(s);
  const campo = q("#ab-nuvem"), btn = q("#ab-abrir"), prog = q("#ab-prog"), msg = q("#ab-msg");
  if (ini.nuvem) campo.value = ini.nuvem;
  if (estado.projeto) mostraResultado(estado.projeto);

  // ---- seletor de arquivos
  let acima = null;
  async function lista(pasta) {
    let r;
    try { r = await api.arquivos(pasta); }
    catch (e) {
      if (pasta) { try { r = await api.arquivos(); } catch (e2) { avisa(e2.message, "erro"); return; } avisa(e.message, "aviso"); }
      else { avisa(e.message, "erro"); return; }
    }
    acima = r.acima;
    q("#ab-pasta").textContent = r.pasta;
    q("#ab-sobe").disabled = !r.acima;
    const ul = q("#ab-lista");
    ul.innerHTML = "";
    const item = (txt, extra, fn, cls = "") => {
      const li = document.createElement("li");
      li.className = cls;
      li.innerHTML = `<span></span><small></small>`;
      li.firstChild.textContent = txt; li.lastChild.textContent = extra;
      li.addEventListener("click", () => fn(li));
      ul.appendChild(li);
    };
    r.pastas.forEach((p) => item("📁 " + p.nome, "", () => lista(p.caminho)));
    r.arquivos.forEach((a) => item(a.nome, tamanho(a.tamanho), (li) => {
      ul.querySelectorAll("li.sel").forEach((x) => x.classList.remove("sel"));
      li.classList.add("sel");
      campo.value = a.caminho;
    }, campo.value === a.caminho ? "sel" : ""));
    if (!r.pastas.length && !r.arquivos.length) { const li = document.createElement("li"); li.textContent = "Nenhuma pasta ou nuvem aqui."; li.style.cursor = "default"; ul.appendChild(li); }
  }
  q("#ab-sobe").addEventListener("click", () => acima && lista(acima));
  const dir = (c) => c.replace(/[\\/][^\\/]*$/, "");
  lista(campo.value.trim() ? dir(campo.value.trim()) : undefined);

  // ---- projetos recentes
  api.projetos().then((r) => {
    if (!r.projetos.length) return;
    q("#ab-recentes").hidden = false;
    const ul = q("#ab-lista-proj");
    r.projetos.slice(0, 8).forEach((p) => {
      const li = document.createElement("li");
      li.innerHTML = `<span></span><small></small>`;
      li.firstChild.textContent = p.nome;
      li.lastChild.textContent = `${p.n_arvores} árvores, ${p.modificado}`;
      li.title = p.nuvem || p.pasta;
      li.addEventListener("click", () => abre({ pasta: p.pasta }, { nuvem: p.nuvem, voxel: p.voxel }));
      ul.appendChild(li);
    });
  }).catch(() => {});

  function mostraResultado(r, ms) {
    const res = q("#ab-res");
    res.innerHTML =
      `Projeto aberto: <b>${(r.n || 0).toLocaleString("pt-BR")}</b> pontos` +
      (ms != null ? ` em <b>${duracao(ms)}</b>` : "") +
      (r.reaberto ? " (restaurado do cache, com recorte e árvores)." : ".") +
      (r.pasta ? `<br><small>Pasta do projeto (com o <code>log.txt</code>): <span id="ab-pasta-proj"></span></small>` : "") +
      ` <br><button id="ab-seguir" class="principal">Ir para o passo 2: Recortar</button>`;
    if (r.pasta) q("#ab-pasta-proj").textContent = r.pasta;
    q("#ab-seguir").addEventListener("click", () => ctx.vaiPara("recorte"));
    const ultima = estado.ultimaAbertura;
    for (const texto of [r.aviso_cor, r.aviso_camadas, r.aviso_correcoes]) {
      if (!texto) continue;
      const caixa = document.createElement("div");
      caixa.className = "aviso-caixa";
      const t = document.createElement("div");
      t.textContent = texto;
      caixa.appendChild(t);
      if (texto === r.aviso_cor && ultima && ultima.nuvem) {
        const b = document.createElement("button");
        b.textContent = "Reler o arquivo";
        b.addEventListener("click", () => abre({ nuvem: ultima.nuvem, pasta: r.pasta, voxel: ultima.voxel, camadas: ultima.camadas, reler: true }));
        caixa.appendChild(b);
      }
      res.appendChild(caixa);
    }
  }

  // Lista as camadas de um E57 com duas ou mais; devolve false se abriu direto (uma camada, outro formato).
  async function escolheCamadas(caminho) {
    const area = q("#ab-camadas");
    area.hidden = true; area.innerHTML = "";
    if (!/\.e57$/i.test(caminho)) return false;
    let r;
    try { r = await api.camadas(caminho); } catch (e) { return false; }  // sem a lista, o arquivo abre com a escolha automática
    if (r.camadas.length < 2) return false;
    area.hidden = false;
    const tit = document.createElement("label");
    tit.textContent = `Este arquivo tem ${r.camadas.length} camadas. Marque as que quer abrir:`;
    const ul = document.createElement("ul");
    ul.className = "camadas";
    const abrirMarcadas = document.createElement("button");
    abrirMarcadas.className = "principal";
    abrirMarcadas.textContent = "Abrir as camadas marcadas";
    const caixas = r.camadas.map((c) => {
      const li = document.createElement("li");
      const lb = document.createElement("label");
      const cx = document.createElement("input");
      cx.type = "checkbox";
      cx.checked = r.sugeridas.includes(c.i);
      cx.addEventListener("change", () => { abrirMarcadas.disabled = !caixas.some((k) => k.checked); });
      const nome = document.createElement("span");
      nome.textContent = c.nome;
      const det = document.createElement("small");
      det.textContent = `${c.n.toLocaleString("pt-BR")} pontos` + (c.dentro_de != null ? ` (dentro de ${(r.camadas.find((x) => x.i === c.dentro_de) || {}).nome ?? c.dentro_de})` : "");
      lb.append(cx, nome, det);
      li.appendChild(lb);
      ul.appendChild(li);
      cx.dataset.i = c.i;
      return cx;
    });
    abrirMarcadas.disabled = !caixas.some((k) => k.checked);
    abrirMarcadas.addEventListener("click", () => {
      const camadas = caixas.filter((k) => k.checked).map((k) => Number(k.dataset.i));
      area.hidden = true;
      abre({ nuvem: caminho, voxel: parseFloat(q("#ab-voxel").value) || 0.02, camadas });
    });
    area.append(tit, ul, abrirMarcadas);
    return true;
  }

  async function abreNuvem(caminho) {
    if (await escolheCamadas(caminho)) return;
    abre({ nuvem: caminho, voxel: parseFloat(q("#ab-voxel").value) || 0.02 });
  }

  async function abre(corpo, origem = {}) {
    const t0 = Date.now();
    estado.ultimaAbertura = { nuvem: corpo.nuvem || origem.nuvem, voxel: corpo.voxel || origem.voxel || parseFloat(q("#ab-voxel").value) || 0.02, camadas: corpo.camadas };
    btn.disabled = true; procurar.disabled = true; prog.hidden = false; prog.value = 0; msg.textContent = "Iniciando…";
    q("#ab-res").innerHTML = "";
    try {
      const { tarefa } = await api.abrir(corpo);
      const res = await api.tarefa(tarefa, (t) => { prog.value = t.progresso || 0; msg.textContent = t.texto; }, t0);
      estado.projeto = res;
      estado.recorte = res.recorte || null;
      estado.solo = false; estado.resultadoSolo = null; estado.resultadoClasses = null; estado.arvores = [];
      window.dispatchEvent(new CustomEvent("mangue:projeto", { detail: res }));
      msg.textContent = "Carregando a nuvem na tela…";
      if (cena) {
        await cena.carregaAmostra();
        // Tempo do clique até a primeira amostra na tela; se falhar, só o console sabe.
        api.registro("amostra_na_tela", (Date.now() - t0) / 1000).catch((e) => console.warn("registro amostra_na_tela:", e.message));
      }
      msg.textContent = "";
      mostraResultado(res, Date.now() - t0);
      avisa("Nuvem aberta.", "ok");
    } catch (e) {
      msg.textContent = "";
      avisa(e.message, "erro");
    } finally {
      btn.disabled = false; procurar.disabled = false; prog.hidden = true;
    }
  }

  const procurar = q("#ab-procurar");
  procurar.addEventListener("click", async () => {
    procurar.disabled = true; msg.textContent = "Escolha o arquivo na janela que abriu…";
    try {
      const r = await api.escolherArquivo("nuvem");
      msg.textContent = "";
      if (!r.caminho) return;  // cancelou
      campo.value = r.caminho;
      await abreNuvem(r.caminho);
    } catch (e) { msg.textContent = ""; avisa(e.message, "erro"); }
    finally { procurar.disabled = false; }
  });

  btn.addEventListener("click", () => {
    const caminho = campo.value.trim().replace(/^["']|["']$/g, "");
    if (!caminho) { avisa("Escolha um arquivo na lista ou digite o caminho da nuvem.", "aviso"); return; }
    abreNuvem(caminho);
  });
}
