// Passo 1: escolher a nuvem num seletor de arquivos (ou digitar o caminho), ou reabrir um projeto recente, e carregar a vista 3D.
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
      li.addEventListener("click", () => abre({ pasta: p.pasta }));
      ul.appendChild(li);
    });
  }).catch(() => {});

  function mostraResultado(r) {
    q("#ab-res").innerHTML =
      `Projeto aberto: <b>${(r.n || 0).toLocaleString("pt-BR")}</b> pontos` +
      (r.reaberto ? " (restaurado do cache, com recorte e árvores)." : ".") +
      ` <br><button id="ab-seguir" class="principal">Ir para o passo 2: Recortar</button>`;
    q("#ab-seguir").addEventListener("click", () => ctx.vaiPara("recorte"));
  }

  async function abre(corpo) {
    btn.disabled = true; procurar.disabled = true; prog.hidden = false; prog.value = 0; msg.textContent = "Iniciando…";
    q("#ab-res").innerHTML = "";
    try {
      const { tarefa } = await api.abrir(corpo);
      const res = await api.tarefa(tarefa, (t) => { prog.value = t.progresso || 0; msg.textContent = t.mensagem || ""; });
      estado.projeto = res;
      estado.recorte = res.recorte || null;
      estado.solo = false; estado.resultadoSolo = null;
      window.dispatchEvent(new CustomEvent("mangue:projeto", { detail: res }));
      msg.textContent = "Carregando a nuvem na tela…";
      if (cena) await cena.carregaAmostra();
      msg.textContent = "";
      mostraResultado(res);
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
      await abre({ nuvem: r.caminho, voxel: parseFloat(q("#ab-voxel").value) || 0.02 });
    } catch (e) { msg.textContent = ""; avisa(e.message, "erro"); }
    finally { procurar.disabled = false; }
  });

  btn.addEventListener("click", () => {
    const caminho = campo.value.trim().replace(/^["']|["']$/g, "");
    if (!caminho) { avisa("Escolha um arquivo na lista ou digite o caminho da nuvem.", "aviso"); return; }
    abre({ nuvem: caminho, voxel: parseFloat(q("#ab-voxel").value) || 0.02 });
  });
}
