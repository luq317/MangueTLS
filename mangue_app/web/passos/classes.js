// Passo 4: classificação dos pontos do recorte em solo, tronco, raiz e outro. Roda como tarefa em segundo plano (com progresso),
// mostra a contagem por classe com as cores e deixa pintar a nuvem pelas classes. Raiz é exploratório.
import { CLASSES, linhasContagem, fustesAtivos } from "./classes_logica.js";

export function monta(ctx) {
  const { api, cena, painel, estado, avisa } = ctx;
  let vivo = true;

  painel.innerHTML = `
    <div class="nota">Cada ponto do recorte é classificado em <b>solo</b>, <b>tronco</b>, <b>raiz</b> ou <b>outro</b> (copa, folhas, mato), a partir do solo (MDT) e dos troncos detectados.
    A classe de cada ponto vai no arquivo exportado (campo de classificação, códigos próprios do MangueTLS: 1 outro, 2 solo, 3 tronco, 4 raiz).
    <b>Raiz é exploratório</b>: não use como resultado.</div>
    <div id="cl-sem" class="aviso aviso-amarelo" hidden></div>
    <button id="cl-rodar" class="principal">Classificar pontos</button>
    <progress id="cl-prog" max="1" value="0" hidden></progress>
    <div id="cl-msg" class="nota"></div>
    <div id="cl-res" hidden>
      <table id="cl-tabela"><thead><tr><th></th><th>Classe</th><th style="text-align:right">Pontos</th></tr></thead><tbody></tbody></table>
      <div id="cl-total" class="nota"></div>
      <div class="grupo">
        <button id="cl-ver">Ver por classe</button>
        <button id="cl-normal">Voltar à cor normal</button>
      </div>
      <div class="nota">Se mudar o recorte, o solo ou as árvores, classifique de novo: a classificação antiga deixa de valer.</div>
    </div>
    <button id="cl-seguir" class="principal">Ir para o passo 5: Árvores</button>`;
  const q = (s) => painel.querySelector(s);

  function mostra(r) {
    const linhas = linhasContagem(r.contagem);
    q("#cl-tabela tbody").innerHTML = linhas.map((l) =>
      `<tr><td><span class="cl-cor" style="background:${l.cor}"></span></td><td>${l.nome}</td><td style="text-align:right">${l.texto}</td></tr>`).join("");
    q("#cl-total").textContent = `${Number(r.total).toLocaleString("pt-BR")} pontos classificados.`;
    q("#cl-res").hidden = false;
  }

  // O passo só vale com fustes: confere a lista de árvores do servidor (o passo 5 pode ainda não ter sido aberto nesta sessão).
  async function confereFustes() {
    let n = fustesAtivos(estado.arvores);
    if (!n) {
      try { const j = await api.arvores(); estado.arvores = j.arvores || []; n = fustesAtivos(estado.arvores); } catch (e) { n = 0; }
    }
    if (!vivo) return;
    const av = q("#cl-sem");
    av.hidden = n > 0;
    av.textContent = n > 0 ? "" : "Ainda não há troncos detectados. Detecte os troncos no passo 5 (Árvores) e volte aqui para classificar os pontos.";
    q("#cl-rodar").disabled = n === 0;
    q("#cl-ver").disabled = n === 0;
  }

  q("#cl-rodar").addEventListener("click", async () => {
    const btn = q("#cl-rodar"), prog = q("#cl-prog"), msg = q("#cl-msg");
    btn.disabled = true; prog.hidden = false; prog.value = 0; msg.textContent = "Iniciando…";
    try {
      const { tarefa } = await api.classificar();
      const r = await api.tarefa(tarefa, (t) => { prog.value = t.progresso || 0; msg.textContent = t.texto; });
      estado.resultadoClasses = r;
      if (vivo) mostra(r);
      avisa("Pontos classificados. Clique em Ver por classe para pintar a nuvem.", "ok");
    } catch (e) { avisa(e.message, e.codigo === 409 || e.codigo === 422 ? "aviso" : "erro"); }
    finally { if (vivo) { btn.disabled = false; prog.hidden = true; msg.textContent = ""; } }
  });
  q("#cl-ver").addEventListener("click", async () => {
    try { await cena.trocaModo("classe"); }
    catch (e) {
      if (e.name === "AbortError") return;
      avisa(e.codigo === 409 ? "Classifique os pontos antes de ver por classe." : e.message, "aviso");
    }
  });
  q("#cl-normal").addEventListener("click", async () => {
    try { await cena.trocaModo("altura"); } catch (e) { avisa(e.message, "erro"); }
  });
  q("#cl-seguir").addEventListener("click", () => ctx.vaiPara("arvores"));

  if (estado.resultadoClasses) mostra(estado.resultadoClasses);
  confereFustes();
  return () => { vivo = false; };
}
