// Parte pura (sem DOM nem three.js) do passo Classes e da tela de rizóforos: cores e rótulos das classes, texto da contagem
// e conversão da geometria de um rizóforo em segmentos na cena. Roda no node (ver tests/test_js_classes_logica.py).
// Códigos de classe do servidor: 1 outro, 2 solo, 3 tronco, 4 raiz. As cores daqui precisam bater com a função de cor do vista.js (modo classe).
export const CLASSES = [
  { chave: "solo", codigo: 2, nome: "Solo", cor: "#c8a46e" },     // marrom claro
  { chave: "tronco", codigo: 3, nome: "Tronco", cor: "#3d7bff" }, // azul
  { chave: "raiz", codigo: 4, nome: "Raiz (exploratório)", cor: "#9a3d0c" }, // marrom escuro queimado; difere do laranja de baixa confiança (#ffa000)
  { chave: "outro", codigo: 1, nome: "Outro (copa, folhas, mato)", cor: "#8c8c8c" }, // cinza
];
export const COR_RAIZ_3D = 0x9a3d0c;

const pct = (v) => v.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

// {solo, tronco, raiz, outro} -> linhas [{chave, nome, cor, n, pct, texto}] na ordem de CLASSES; pct em 0-100 (0 se total 0).
export function linhasContagem(contagem) {
  const c = contagem || {};
  const total = CLASSES.reduce((s, k) => s + (Number(c[k.chave]) || 0), 0);
  return CLASSES.map((k) => {
    const n = Number(c[k.chave]) || 0;
    const p = total ? (100 * n) / total : 0;
    return { chave: k.chave, nome: k.nome, cor: k.cor, n, pct: p, texto: `${n.toLocaleString("pt-BR")} (${pct(p)}%)` };
  });
}

// Quantos fustes ativos (não removidos) há na lista da tabela de árvores.
export function fustesAtivos(arvores) {
  return (arvores || []).filter((a) => !a.deleted).length;
}

// Pontos [x,y,z] de um rizóforo na cena: geom tem z = altura acima do chão (local), x, y e r; zChao = cota do chão sob o fuste.
export function pontosRizoforo(geom, zChao) {
  const n = geom && geom.z ? geom.z.length : 0;
  const out = [];
  for (let i = 0; i < n; i++) out.push([geom.x[i], geom.y[i], (zChao || 0) + geom.z[i]]);
  return out;
}

// Segmentos (pares de pontos) da polilinha de um rizóforo, com o raio de cada um (mínimo rMin, para aparecer na tela).
export function segmentosRizoforo(geom, zChao, rMin = 0.015) {
  const p = pontosRizoforo(geom, zChao), seg = [];
  for (let i = 0; i + 1 < p.length; i++) {
    const r = Math.max(rMin, 0.5 * ((geom.r[i] || 0) + (geom.r[i + 1] || 0)));
    seg.push({ a: p[i], b: p[i + 1], r });
  }
  return seg;
}

// Ponto do rizóforo mais alto (onde ele encosta no tronco), índice em geom.
export function indiceTopo(geom) {
  let k = 0;
  for (let i = 1; i < geom.z.length; i++) if (geom.z[i] > geom.z[k]) k = i;
  return k;
}
