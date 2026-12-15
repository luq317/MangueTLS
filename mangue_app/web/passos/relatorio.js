// Passo 6: relatório e exportação. Gera o relatório (PDF e HTML), a tabela de árvores (CSV), o resumo da parcela e a nuvem em LAZ
// com o número da árvore e a classe de cada ponto. Planilha de campo opcional: o relatório traz a comparação com ela.
const fmt = (v, d) => Number(v).toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d });
const ROTULOS = {
  relatorio_pdf: ["Relatório (PDF)", "pdf"],
  relatorio_html: ["Relatório (HTML)", "abrir"],
  arvores_csv: ["Fustes (CSV): uma linha por tronco, com confiança, chão medido e altura estimada", "baixar"],
  arvores_por_arvore_csv: ["Árvores (CSV): uma linha por árvore, com os DAPs dos fustes", "baixar"],
  resumo_csv: ["Resumo da parcela (CSV)", "baixar"],
  laz: ["Nuvem com árvore e classe por ponto (LAZ)", "baixar"],
  correcoes_json: ["Histórico de correções (JSON)", "baixar"],
  comparacao_csv: ["Comparação com a planilha de campo (CSV)", "baixar"],
};

export async function monta(ctx) {
  const { api, painel, estado, avisa } = ctx;
  painel.innerHTML = `
    <div class="nota">Gera, na pasta <b>exportacao</b> do projeto, o relatório (PDF e HTML), a tabela de árvores, o resumo da parcela e a nuvem em LAZ
    com o número da árvore e a classe de cada ponto (a classe fica 0 até a separação do passo 4 existir). Árvores removidas na revisão não entram.</div>
    <div id="rl-resumo" class="nota">Conferindo as árvores…</div>
    <div id="rl-vazio" class="aviso-caixa" hidden></div>
    <label for="rl-plan">Planilha de campo (opcional, .xlsx ou .csv)</label>
    <input id="rl-plan" type="text" placeholder="Caminho da planilha; deixe vazio para não comparar" spellcheck="false">
    <button id="rl-procurar">Procurar planilha…</button>
    <label for="rl-aba">Aba da parcela (só para .xlsx; vazio = procurar)</label>
    <input id="rl-aba" type="text" placeholder="Ex.: H2-L" spellcheck="false">
    <div class="nota">CSV: colunas <b>dap</b> (cm) e, se tiver, <b>altura</b> (m) e <b>cond</b> (v/m).</div>
    <button id="rl-gerar" class="principal">Gerar relatório e arquivos</button>
    <progress id="rl-prog" max="1" value="0" hidden></progress>
    <div id="rl-msg" class="nota"></div>
    <div id="rl-res"></div>`;
  const q = (s) => painel.querySelector(s);
  if (estado.ultimaExportacao) mostra(estado.ultimaExportacao);

  let n = 0;
  async function confere() {
    const vazio = q("#rl-vazio"), btn = q("#rl-gerar");
    try {
      const r = await api.arvores();
      n = (r.arvores || []).filter((a) => !a.deleted).length;
      const res = await api.resumo().catch(() => null);
      q("#rl-resumo").innerHTML = n ? `<b>${n}</b> árvores na parcela${res && res.area_m2 ? ` (${fmt(res.area_m2, 1)} m²)` : ""}.` : "";
    } catch (e) {
      n = 0; q("#rl-resumo").textContent = "";
      if (e.codigo !== 409) avisa(e.message, "erro");
      vazio.hidden = false;
      vazio.innerHTML = e.codigo === 409 ? "Nenhuma nuvem aberta. Abra uma nuvem no passo 1." : e.message;
      btn.disabled = true;
      return;
    }
    vazio.hidden = n > 0;
    if (!n) {
      vazio.innerHTML = `Não há árvores para exportar. Detecte os troncos no passo 5 (e confira a revisão) antes de gerar o relatório. <button id="rl-ir">Ir para o passo 5: Árvores</button>`;
      q("#rl-ir").addEventListener("click", () => ctx.vaiPara("arvores"));
    }
    btn.disabled = !n;
  }
  await confere();

  function mostra(r) {
    const ul = document.createElement("ul");
    ul.className = "lista-arq";
    Object.entries(r.arquivos).forEach(([chave, caminho]) => {
      const [rot, tipo] = ROTULOS[chave] || [chave, "baixar"];
      const nome = caminho.split(/[\\/]/).pop();
      const li = document.createElement("li");
      const a = document.createElement("a");
      a.textContent = rot; a.href = `/api/exportacao/${encodeURIComponent(nome)}`;
      if (tipo !== "baixar") a.target = "_blank";
      const c = document.createElement("span");
      c.className = "caminho"; c.textContent = caminho;
      li.append(a, c);
      ul.appendChild(li);
    });
    const res = q("#rl-res");
    res.innerHTML = `<p class="nota">Pronto: <b>${r.n_arvores}</b> árvores, área ${fmt(r.area_m2, 1)} m². Pasta: <span class="caminho"></span></p>`;
    res.querySelector(".caminho").textContent = r.pasta;
    res.appendChild(ul);
    (r.avisos || []).forEach((m) => { const d = document.createElement("div"); d.className = "aviso-caixa"; d.textContent = m; res.appendChild(d); });
    if (r.comparacao) {
      const t = document.createElement("table");
      t.innerHTML = "<tr><th>Métrica</th><th>Campo</th><th>App</th><th>Dif.</th></tr>";
      r.comparacao.forEach((l) => { const tr = document.createElement("tr"); [l.metrica, l.campo, l.app, l.diferenca].forEach((v) => { const td = document.createElement("td"); td.textContent = v; tr.appendChild(td); }); t.appendChild(tr); });
      res.appendChild(t);
    }
  }

  q("#rl-procurar").addEventListener("click", async (ev) => {
    ev.target.disabled = true;
    try { const r = await api.escolherArquivo("planilha"); if (r.caminho) q("#rl-plan").value = r.caminho; }
    catch (e) { avisa(e.message, "erro"); }
    finally { ev.target.disabled = false; }
  });
  q("#rl-gerar").addEventListener("click", async () => {
    const btn = q("#rl-gerar"), prog = q("#rl-prog"), msg = q("#rl-msg");
    const planilha = q("#rl-plan").value.trim().replace(/^["']|["']$/g, ""), aba = q("#rl-aba").value.trim();
    btn.disabled = true; prog.hidden = false; prog.value = 0; msg.textContent = "Iniciando…"; q("#rl-res").innerHTML = "";
    try {
      const { tarefa } = await api.exportar({ planilha: planilha || null, aba: aba || null });
      const r = await api.tarefa(tarefa, (t) => { prog.value = t.progresso || 0; msg.textContent = t.texto; });
      estado.ultimaExportacao = r;
      mostra(r);
      avisa("Relatório e arquivos gerados.", "ok");
    } catch (e) { avisa(e.message, "erro"); }
    finally { btn.disabled = !n; prog.hidden = true; msg.textContent = ""; }
  });
}
