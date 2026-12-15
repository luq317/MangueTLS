# Formato binário da nuvem (`/api/nuvem/amostra` e `/api/nuvem/regiao`)

Resposta `application/octet-stream`, em três partes seguidas:

1. **Cabeçalho**: uma linha de texto JSON (UTF-8) terminada em `\n` (byte 0x0A).
2. **Coordenadas**: `n` pontos, cada um com `x, y, z` em **Float32 little-endian** (12 bytes por ponto, intercalados: x0 y0 z0 x1 y1 z1 ...). As coordenadas são **locais**: UTM menos `origin` (o Float32 não guarda coordenadas UTM com precisão).
3. **Valores**: `n` bytes, **UInt8**, um por ponto, na mesma ordem. No modo `rgb` são `n * 3` bytes (r, g, b intercalados), no lugar do `valor`.

Tamanho do corpo depois do cabeçalho: `n * 12 + n` bytes (`n * 12 + n * 3` no modo `rgb`).

## Cabeçalho

| Campo | Significado |
|---|---|
| `n` | pontos enviados (sempre `<= limite`, padrão 3.000.000; muda com `MANGUE_AMOSTRA_MAX`) |
| `campos` | `["x", "y", "z", "valor"]`; no modo `rgb`, `["x", "y", "z", "r", "g", "b"]` |
| `tipos` | `["f4", "f4", "f4", "u1"]`; no modo `rgb`, `["f4", "f4", "f4", "u1", "u1", "u1"]` |
| `modo` | modo do campo `valor` |
| `extent` | tamanho da nuvem inteira (x, y, z em m) |
| `origin` | origem a somar às coordenadas locais para voltar às originais (x, y, z) |
| `total` | pontos da nuvem (amostra), da região ou do recorte antes do corte pelo limite |
| `so_recorte` | `true` só quando a amostra foi pedida com `recorte=1`; nas outras respostas a chave não existe |
| `limite` | teto de pontos por resposta |

## Campo `valor` por modo

- `altura`: z da nuvem escalonado de 0 (mínimo) a 255 (máximo).
- `arvore`: 0 = sem árvore; 1..255 = número da árvore (`(id - 1) % 255 + 1`), para pontos a até 2,5 raios do eixo.
- `classe`: sempre 0 por enquanto (a separação de classes é da Tarefa 8).
- `intensidade`: a intensidade de 16 bits do arquivo dividida por 256 (`inten >> 8`), de 0 a 255. Sem intensidade no arquivo: `400` com "Este arquivo não tem intensidade."
- `rgb`: não há `valor`. Depois do xyz vêm `n * 3` bytes de cor, intercalados como r0 g0 b0 r1 g1 b1 ... Sem cor no arquivo: `400` com "Este arquivo não tem cor."

## Leitura em JavaScript

```js
const buf = await (await fetch("/api/nuvem/amostra?n=1000000&modo=altura")).arrayBuffer();
const i = new Uint8Array(buf).indexOf(10);                  // fim da linha do cabeçalho
const cab = JSON.parse(new TextDecoder().decode(buf.slice(0, i)));
const xyz = new Float32Array(buf.slice(i + 1, i + 1 + cab.n * 12));   // cópia: evita problema de alinhamento
const valor = new Uint8Array(buf, i + 1 + cab.n * 12, cab.n);          // modo rgb: n * 3 bytes, r g b intercalados
```

## Amostra e região

- `GET /api/nuvem/amostra?n=&modo=&recorte=`: subconjunto aleatório fixo (semente 0) da nuvem reduzida; `n` acima do limite é cortado para o limite. Com `recorte=1`, a amostra sai só dos pontos dentro do recorte atual (retângulo ou polígono) e não da amostra da tela; se passarem de `n`, são sorteados (semente 0). O cabeçalho traz `so_recorte: true` e `total` = pontos dentro do recorte.
- `GET /api/nuvem/regiao?x0=&y0=&x1=&y1=&n=&modo=`: pontos do retângulo (coordenadas locais) na nuvem reduzida; se passar do limite, amostra aleatória. Aceita todos os modos, inclusive `rgb` e `intensidade`.
