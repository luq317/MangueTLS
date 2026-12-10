// Passo 1: escolher a nuvem (ou reabrir um projeto) e carregar a vista 3D.
export async function monta(ctx) {
  const { api, cena, painel, estado, avisa } = ctx;
  let ini = {};
  try { ini = await api.inicio(); } catch (e) { avisa(e.message, "erro"); }

  painel.innerHTML = `
    <label for="ab-nuvem">Arquivo da nuvem (caminho completo)</label>
    <input id="ab-nuvem" type="text" placeholder="Ex.: C:\\Dados\\parcela.e57 ou /Users/nome/parcela.laz" spellcheck="false">
    <label for="ab-voxel">Tamanho do voxel de redução (m)</label>
    <input id="ab-voxel" type="number" min="0.005" max="0.5" step="0.005" value="0.02">
    <div class="nota">Formatos: E57, LAS, LAZ, XYZ, PTS, TXT e CSV. Voxel menor guarda mais detalhe e usa mais memória.</div>
    <button id="ab-abrir" class="principal">Abrir nuvem</button>
    <progress id="ab-prog" max="1" value="0" hidden></progress>
    <div id="ab-msg" class="nota"></div>
    <div id="ab-res" class="nota"></div>`;
  const campo = painel.querySelector("#ab-nuvem");
  if (ini.nuvem) campo.value = ini.nuvem;
  if (estado.projeto) mostraResultado(estado.projeto);

  const btn = painel.querySelector("#ab-abrir"), prog = painel.querySelector("#ab-prog"), msg = painel.querySelector("#ab-msg");

  function mostraResultado(r) {
    painel.querySelector("#ab-res").innerHTML =
      `Projeto aberto: <b>${(r.n || 0).toLocaleString("pt-BR")}</b> pontos` +
      (r.reaberto ? " (restaurado do cache, com recorte e árvores)." : ".") +
      ` <br><button id="ab-seguir" class="principal">Ir para o passo 2: Recortar</button>`;
    painel.querySelector("#ab-seguir").addEventListener("click", () => ctx.vaiPara("recorte"));
  }

  btn.addEventListener("click", async () => {
    const caminho = campo.value.trim().replace(/^["']|["']$/g, "");
    if (!caminho) { avisa("Informe o caminho do arquivo da nuvem.", "aviso"); return; }
    btn.disabled = true; prog.hidden = false; prog.value = 0; msg.textContent = "Iniciando…";
    painel.querySelector("#ab-res").innerHTML = "";
    try {
      const voxel = parseFloat(painel.querySelector("#ab-voxel").value) || 0.02;
      const { tarefa } = await api.abrir({ nuvem: caminho, voxel });
      const res = await api.tarefa(tarefa, (t) => { prog.value = t.progresso || 0; msg.textContent = t.mensagem || ""; });
      estado.projeto = res;
      estado.recorte = res.recorte || null;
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
      btn.disabled = false; prog.hidden = true;
    }
  });
}
