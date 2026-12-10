# Formato binário da nuvem (`/api/nuvem/amostra` e `/api/nuvem/regiao`)

Resposta `application/octet-stream`, em três partes seguidas:

1. **Cabeçalho**: uma linha de texto JSON (UTF-8) terminada em `\n` (byte 0x0A).
2. **Coordenadas**: `n` pontos, cada um com `x, y, z` em **Float32 little-endian** (12 bytes por ponto, intercalados: x0 y0 z0 x1 y1 z1 ...). As coordenadas são **locais**: UTM menos `origin` (o Float32 não guarda coordenadas UTM com precisão).
3. **Valores**: `n` bytes, **UInt8**, um por ponto, na mesma ordem.

Tamanho do corpo depois do cabeçalho: `n * 12 + n` bytes.

## Cabeçalho

| Campo | Significado |
|---|---|
| `n` | pontos enviados (sempre `<= limite`, padrão 3.000.000; muda com `MANGUE_AMOSTRA_MAX`) |
| `campos` | `["x", "y", "z", "valor"]` |
| `tipos` | `["f4", "f4", "f4", "u1"]` |
| `modo` | modo do campo `valor` |
| `extent` | tamanho da nuvem inteira (x, y, z em m) |
| `origin` | origem a somar às coordenadas locais para voltar às originais (x, y, z) |
| `total` | pontos da nuvem (amostra) ou da região antes do corte pelo limite |
| `limite` | teto de pontos por resposta |

## Campo `valor` por modo

- `altura`: z da nuvem escalonado de 0 (mínimo) a 255 (máximo).
- `arvore`: 0 = sem árvore; 1..255 = número da árvore (`(id - 1) % 255 + 1`), para pontos a até 2,5 raios do eixo.
- `classe`: sempre 0 por enquanto (a separação de classes é da Tarefa 8).
- `rgb` e `intensidade`: `400` com mensagem (a nuvem reduzida guarda só x, y, z).

## Leitura em JavaScript

```js
const buf = await (await fetch("/api/nuvem/amostra?n=1000000&modo=altura")).arrayBuffer();
const i = new Uint8Array(buf).indexOf(10);                  // fim da linha do cabeçalho
const cab = JSON.parse(new TextDecoder().decode(buf.slice(0, i)));
const xyz = new Float32Array(buf.slice(i + 1, i + 1 + cab.n * 12));   // cópia: evita problema de alinhamento
const valor = new Uint8Array(buf, i + 1 + cab.n * 12, cab.n);
```

## Amostra e região

- `GET /api/nuvem/amostra?n=&modo=`: subconjunto aleatório fixo (semente 0) da nuvem reduzida; `n` acima do limite é cortado para o limite.
- `GET /api/nuvem/regiao?x0=&y0=&x1=&y1=&n=&modo=`: pontos do retângulo (coordenadas locais) na nuvem reduzida; se passar do limite, amostra aleatória.
