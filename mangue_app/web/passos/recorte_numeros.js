// Caixa de números do recorte (passo 2). Separado de recorte.js porque é lógica pura (testada no node, tests/test_js_recorte_campos.py).

// O retângulo descrito pelos campos (centro, largura, altura) com o ângulo dado. Campo vazio, inválido ou largura/altura <= 0
// caem no retângulo anterior `r`. Ao girar digitando o ângulo, o que o usuário acabou de digitar nos outros campos vale.
export function retanguloDosCampos(campos, r, ang) {
  const num = (v, padrao, positivo = false) => {
    const x = parseFloat(v);
    return Number.isFinite(x) && (!positivo || x > 0) ? x : padrao;
  };
  return { cx: num(campos.cx, r.cx), cy: num(campos.cy, r.cy), w: num(campos.w, r.w, true), h: num(campos.h, r.h, true), ang };
}
