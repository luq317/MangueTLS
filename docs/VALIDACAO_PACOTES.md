# Validação do pacote 2 com dados reais

Números agregados por parcela (sem coordenadas nem listas de árvores), gerados por `scripts/validar_pacotes.py`
(5 parcelas, `params_v3.json`, semente 0, avaliador da Etapa 2, pareamento por fuste a 0,4 m).
"Antes" = `main` (97297b1). "Depois" = ramo `pacotes2e3` com sobrescritas `root_margin`, `max_lean_deg`, `tilt_min_deg`.
Portão do plano: recall total >= antes - 0,01 (0,8161) e RMSE total do DAP <= antes + 0,2 cm (4,201 cm).

Colunas: recall das vivas, precisão (pareados/fustes), FP, RMSE e viés do DAP (cm), TILT = fustes com `TILT_CORRECTED`,
multi = árvores com mais de um fuste.

## Totais

| Cenário | Recall | Precisão | FP | RMSE DAP | Viés DAP | TILT | multi | Portão |
|---|---|---|---|---|---|---|---|---|
| antes (main) | 0,8261 | 0,637 | 94 | 4,001 | +1,143 | 0 | 0 | -- |
| depois, root_margin 0,30, lean 40, tilt 10 | 0,8315 | 0,629 | 98 | 4,036 | +0,889 | 80 | 34 | passa |
| depois, root_margin 0,30, lean 50, tilt 10 | 0,8207 | 0,611 | 104 | 4,041 | +0,865 | 84 | 34 | passa |
| depois, root_margin 0,30, lean 60, tilt 10 (proposto no plano, não adotado) | 0,8207 | 0,588 | 114 | 6,876 | +1,564 | 96 | 38 | falha (RMSE) |
| root_margin 0,20, lean 60, tilt 10 | 0,8207 | 0,588 | 114 | 6,850 | +1,655 | 96 | 38 | falha |
| root_margin 0,30, lean 60, tilt 15 | 0,8207 | 0,588 | 114 | 6,898 | +1,615 | 64 | 38 | falha |
| root_margin 0,20, lean 60, tilt 15 | 0,8207 | 0,588 | 114 | 6,873 | +1,710 | 64 | 38 | falha |

A falha vem do `max_lean_deg = 60`: só a I2 muda (RMSE do DAP 4,9 -> 17,2 cm, 11 FP contra 6), por uma cadeia inclinada
espúria. `root_margin` e `tilt_min_deg` não resolvem. Com `max_lean_deg = 40` o pacote passa o portão.

## Por parcela

Antes (main):

| Parcela | Vivas | Pareadas | Recall | Fustes | FP | Precisão | n DAP | RMSE | Viés |
|---|---|---|---|---|---|---|---|---|---|
| H2 | 26 | 20 | 0,7692 | 28 | 5 | 0,821 | 18 | 1,833 | +0,823 |
| I2 | 25 | 16 | 0,6400 | 26 | 6 | 0,769 | 15 | 5,145 | +2,368 |
| F3 | 46 | 43 | 0,9348 | 78 | 31 | 0,603 | 43 | 3,974 | +0,489 |
| F2_2023 | 37 | 35 | 0,9459 | 85 | 48 | 0,435 | 26 | 4,904 | +2,626 |
| F2_2024 | 50 | 38 | 0,7600 | 42 | 4 | 0,905 | 21 | 3,137 | +0,044 |

Depois, root_margin 0,30, max_lean_deg 40, tilt_min_deg 10:

| Parcela | Vivas | Pareadas | Recall | Fustes | FP | Precisão | n DAP | RMSE | Viés | TILT | multi |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 26 | 20 | 0,7692 | 28 | 5 | 0,821 | 18 | 1,537 | +0,400 | 11 | 3 |
| I2 | 25 | 17 | 0,6800 | 27 | 6 | 0,778 | 16 | 4,864 | +2,096 | 13 | 3 |
| F3 | 46 | 43 | 0,9348 | 80 | 33 | 0,588 | 43 | 4,112 | +0,424 | 17 | 21 |
| F2_2023 | 37 | 35 | 0,9459 | 87 | 50 | 0,425 | 26 | 5,017 | +2,113 | 34 | 5 |
| F2_2024 | 50 | 38 | 0,7600 | 42 | 4 | 0,905 | 21 | 3,220 | -0,176 | 5 | 2 |

Depois, root_margin 0,30, max_lean_deg 60, tilt_min_deg 10 (proposto no plano, não adotado):

| Parcela | Vivas | Pareadas | Recall | Fustes | FP | Precisão | n DAP | RMSE | Viés | TILT | multi |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 26 | 20 | 0,7692 | 30 | 7 | 0,767 | 18 | 1,537 | +0,400 | 13 | 3 |
| I2 | 25 | 15 | 0,6000 | 29 | 11 | 0,621 | 14 | 17,166 | +8,153 | 18 | 4 |
| F3 | 46 | 43 | 0,9348 | 81 | 34 | 0,580 | 43 | 4,112 | +0,424 | 18 | 21 |
| F2_2023 | 37 | 35 | 0,9459 | 95 | 58 | 0,390 | 26 | 5,017 | +2,113 | 42 | 8 |
| F2_2024 | 50 | 38 | 0,7600 | 42 | 4 | 0,905 | 21 | 3,220 | -0,176 | 5 | 2 |

## Desacoplando o elo da segunda passada (`tilt_link_max_deg`)

Novo campo `tilt_link_max_deg = 40`: a segunda passada de cadeias inclinadas usa `min(max_lean_deg, tilt_link_max_deg)` no
comprimento do elo; `max_lean_deg` continua sendo o filtro de aceitação.

| Cenário | Recall | Precisão | FP | RMSE DAP | Viés DAP | TILT | multi | Portão |
|---|---|---|---|---|---|---|---|---|
| root_margin 0,30, lean 60, link 40, tilt 10 | 0,8315 | 0,615 | 104 | 4,054 | +0,916 | 87 | 35 | recall e RMSE passam; precisão 0,014 abaixo do lean 40 (limite de 0,01) |

Por parcela (lean 60, link 40): H2 20/26, FP 5, RMSE 1,537; I2 17/25, FP 8, RMSE 4,973; F3 43/46, FP 33, RMSE 4,112;
F2_2023 35/37, FP 54, RMSE 5,017; F2_2024 38/50, FP 4, RMSE 3,220.

Decisão: a precisão cai mais de 0,01 em relação ao lean 40 (I2 ganha 2 FP e F2_2023 mais 4). O padrão fica em
`max_lean_deg = 40`; 60° ainda não é suportado pelos dados. `tilt_link_max_deg` fica no motor para novos testes.
Os testes de regressão aplicam `root_margin = 0,30`, `max_lean_deg = 40`, `tilt_min_deg = 10` sobre o `params_v3.json`
(padrões atuais) e os números esperados foram recongelados com o cenário "lean 40" acima.

# Validação do pacote 3 com dados reais

Mesmas 5 parcelas, `params_v3.json`, semente 0, avaliador da Etapa 2 (pareamento 0,4 m). Gerado por
`scripts/validar_pacotes.py`, que agora também conta as árvores com centro a menos de 2 m da borda do polígono (e quantas
pareiam com o campo), as frações de marcas e o RMSE/viés da altura contra a altura de campo (`altc` da planilha de campo
-L, aplicada aos pareados vivos). Só números agregados.

Referência ("antes") = pacote 2: `root_margin 0,30`, `max_lean_deg 40`, `tilt_min_deg 10` e, do pacote 3,
`sparse_min_points=0`, `ground_regional_tol=0`, `height_crown_max=0`, `height_gap 0,6` (valor fixado no `params_v3.json`).
Reproduz os números do pacote 2 (recall 0,8315, FP 98, RMSE 4,036). "Depois" = padrões do pacote 3
(`root_margin 0,30`, `tilt_min_deg 10`, `ground_regional_tol 0,6`, filtros esparsos padrão; a altura foi reavaliada depois, ver a seção Altura).
Portão: recall >= 0,8215 e RMSE do DAP <= 4,236 cm contra o pacote 2; precisão não pode cair mais de ~0,01.

## Totais (motor, polígono)

| Cenário | Recall | Precisão | FP | RMSE DAP | Viés DAP | Altura: n / RMSE / viés (m) | Borda: árvores / pareadas | Portão |
|---|---|---|---|---|---|---|---|---|
| antes (pacote 2) | 0,8315 | 0,629 | 98 | 4,036 | +0,889 | 124 / 1,99 / +0,35 | 111 / 64 | -- |
| depois (pacote 3 completo; altura: `height_gap 1,5` + copa, não adotada) | 0,8641 | 0,636 | 99 | 3,570 | +0,872 | 128 / 3,06 / +1,73 | 117 / 70 | passa |
| depois, `ground_regional_tol 0` | 0,8533 | 0,601 | 113 | 3,651 | +0,942 | 127 / 3,01 / +1,77 | 130 / 68 | passa (precisão -0,03) |
| depois, padrão final (altura final: `height_gap 0,6`, sem copa) | 0,8641 | 0,636 | 99 | 3,570 | +0,872 | 128 / 1,94 / +0,32 | 117 / 70 | passa |

Decisão: o portão (detecção e DAP) passa com o pacote 3; nada de detecção foi desligado. Na altura, a lacuna de 1,5 m e a copa foram desligadas (seção Altura). `ground_regional_tol 0,6` (padrão do motor, igual ao
do app) melhora a precisão (0,636 contra 0,601 com 0) e é mantido.

## Por parcela (pacote 3 completo)

| Parcela | Vivas | Pareadas | Recall | Fustes | FP | Precisão | n DAP | RMSE | Viés | Borda | Borda pareada | LOW_DENSITY | HEIGHT_ESTIMATED | GROUND_UNMEASURED |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 26 | 20 | 0,7692 | 29 | 6 | 0,793 | 18 | 1,588 | +0,465 | 17 | 14 | 1 | 17 | 0 |
| I2 | 25 | 19 | 0,7600 | 32 | 9 | 0,719 | 18 | 4,471 | +2,335 | 28 | 19 | 5 | 21 | 1 |
| F3 | 46 | 44 | 0,9565 | 73 | 24 | 0,671 | 44 | 3,573 | +0,299 | 30 | 17 | 3 | 56 | 1 |
| F2_2023 | 37 | 34 | 0,9189 | 91 | 55 | 0,396 | 25 | 4,248 | +2,451 | 20 | 3 | 14 | 64 | 5 |
| F2_2024 | 50 | 42 | 0,8400 | 47 | 5 | 0,894 | 23 | 3,041 | -0,579 | 22 | 17 | 14 | 33 | 2 |

Frações sobre os 272 fustes no polígono: `LOW_DENSITY` 0,136; `GROUND_UNMEASURED` 0,033; `HEIGHT_ESTIMATED` 0,702 na configuração inicial com copa (a coluna da tabela), 0 no padrão final.

## Borda

O motor (`pipeline.run`) detecta na nuvem inteira e só filtra pelo polígono depois (centro dentro): `edge_buffer` não
atua nele, e a borda não tem efeito. Só o fluxo do app recorta a nuvem e aplica o buffer de 2 m. No app (cinco parcelas):

| edge_buffer | Recall | FP | RMSE DAP | Borda: árvores / pareadas |
|---|---|---|---|---|
| 0 | 0,8424 | 109 | 3,421 | 121 / 66 |
| 2,0 (padrão) | 0,8478 | 103 | 3,549 | 116 / 68 |

Ganho pequeno (+2 árvores de campo na borda, -6 FP, recall +0,005); sem custo no DAP além de +0,13 cm de RMSE.

## Altura

A planilha de campo tem altura (`altc`), então há RMSE e viés da altura para os pareados vivos (n = 128; detecção e DAP não
dependem dos parâmetros de altura). Com o pacote 3 inicial (`height_gap 1,5` + copa até 4 m) o erro piorou de 1,99 para
3,06 m, e por isso esse não é o padrão. Comparação só de altura (detecção do pacote 3, `ground_regional_tol 0,6`):

| Combinação | Altura RMSE (m) | Viés (m) |
|---|---|---|
| `height_gap 1,5` + copa 4 m (pacote 3 inicial, `HEIGHT_ESTIMATED` 70%) | 3,06 | +1,73 |
| C: `height_gap 1,5`, sem copa, altura da base | 2,60 | +1,09 |
| `height_gap 0,6` + copa 4 m | 2,39 | +0,96 |
| B: `height_gap 0,75`, sem copa, sem altura da base (z normalizado ponto a ponto) | 2,13 | +0,57 |
| A: `height_gap 0,75`, sem copa, altura da base | 2,12 | +0,57 |
| **`height_gap 0,6`, sem copa, altura da base (adotado; valor calibrado do `params_v3`)** | **1,94** | **+0,32** |
| `height_gap 0,6`, sem copa, sem altura da base | 1,95 | +0,32 |

Padrão adotado: **`height_gap 0,6`** (menor RMSE; é o valor calibrado do `params_v3`, então a regressão do motor não precisa sobrescrevê-lo; `height_crown_max 0` = copa desligada, `height_from_base` ligado). A altura da
base fica ligada por desempatar a favor do chão sob a árvore (diferença de 0,01 m, dentro do ruído) e por tratar solo
inclinado. `HEIGHT_ESTIMATED` só existe com
`height_crown_max > 0`; `GROUND_UNMEASURED` continua sempre. O recall, a precisão, o RMSE do DAP e a borda acima não mudam.
Alturas com 0,6 m (272 fustes): média 8,17 m, mediana 9,07 m, p10 3,20 m, p90 12,03 m (pacote 2: 8,44 e 9,17 m).

## Testes de regressão

`tests/test_regressao_dados_reais.py` (motor: `params_v3` + `root_margin 0,30`, `max_lean_deg 40`, `tilt_min_deg 10`,
`height_gap` sem sobrescrita (0,6, igual ao `params_v3`); `ground_regional_tol 0,6` vem do padrão) e `tests/test_regressao_app_real.py` (app, `Params` padrão)
foram recongelados com o cenário "depois". No app, por parcela (recall / RMSE): H2 0,8077 / 2,205; I2 0,6400 / 3,889;
F3 0,9565 / 3,624; F2_2023 0,8919 / 4,511; F2_2024 0,8400 / 2,866.

## Pacote 4: rizóforos e sugestão de espécie (exploratório)

Validação com as 5 parcelas da bancada (`scripts/validar_raizes.py`; motor com `params_v3` + `root_margin 0,30`,
`max_lean_deg 40`, `tilt_min_deg 10`, igual à regressão do motor; `root_assign_dist 1,0`, `root_suggest_min 3`).
Os fustes, as medidas e as contagens de troncos ficam idênticos aos da `main` (testes de regressão com dados reais
passam sem recongelar números). Só números agregados; nenhuma coordenada nem lista por árvore.

Rizóforos capturados por parcela (cadeias que o motor descarta como raiz-escora e agora guarda):

| Parcela | Fustes no polígono | Árvores | Rizóforos capturados | Em árvores do polígono | `raizes_sem_arvore` | Árvores com 3 ou mais |
|---|---|---|---|---|---|---|
| H2 | 29 | 24 | 2 | 1 | 0 | 0 |
| I2 | 32 | 23 | 2 | 1 | 0 | 0 |
| F3 | 73 | 53 | 6 | 6 | 0 | 0 |
| F2_2023 | 91 | 81 | 15 | 15 | 0 | 0 |
| F2_2024 | 47 | 46 | 1 | 0 | 0 | 0 |
| **Total** | 272 | 227 | **26** | 23 | 0 | **0** |

Sugestão "Rh?" contra a espécie da planilha de campo (167 árvores pareadas: 123 Rhizophora, 44 Avicennia/Laguncularia),
por limiar `root_suggest_min` (mesmas detecções, só recontado):

| Limiar | Rhizophora com "Rh?" (acerto) | Avicennia/Laguncularia com "Rh?" (falso alarme) |
|---|---|---|
| 1 | 8 / 123 (6,5%) | 3 / 44 (6,8%) |
| 2 | 0 / 123 (0%) | 2 / 44 (4,5%) |
| **3 (padrão)** | **0 / 123 (0%)** | **0 / 44 (0%)** |
| 4 | 0 / 123 (0%) | 0 / 44 (0%) |
| 5 | 0 / 123 (0%) | 0 / 44 (0%) |

`n_rizoforos` por árvore pareada: Rhizophora mediana 0, p90 0, média 0,07, máximo 1; Avicennia/Laguncularia mediana 0,
p90 0, média 0,11, máximo 2.

Conclusão: com a captura atual (cadeias que passam pelos filtros de tamanho mínimo e inclinação máxima do motor e
que o `_is_root` descarta), há poucos rizóforos por parcela e a sugestão "Rh?" nunca dispara com o limiar 3; com limiar 1
o sinal não separa as espécies (acerto 6,5% contra falso alarme 6,8%). A conferência visual (`scripts/ver_raizes.py`) confirma: na nuvem de São Caetano (SCO1, recorte 15 x 15 m) há raízes-escora
em arco bem visíveis e só 1 virou rizóforo na árvore com mais rizóforos; em I2 o único rizóforo da árvore escolhida é uma
cadeia quase vertical (de 0,75 a 3,5 m) paralela ao tronco, mais parecida com um galho ou fuste fino do que com raiz-escora.
Ou seja, a captura é escassa e ainda mistura objetos que não são raiz; o gargalo é a captura, não o limiar. Trocar o limiar não resolve; seria preciso capturar as raízes em arco (inclinação e curvatura) antes de a sugestão
servir. Por enquanto "Rh?" fica como indício raro e exploratório.

### Detector próprio de rizóforos em arco (Tarefa 6)

A captura acima era escassa porque as raízes-escora em arco não formam as cadeias de fatias que o detector de fustes
exige. Foi acrescentado `raizes.detectar_rizoforos`, separado e sem alterar os fustes: região em torno de cada fuste
(0,3 a 3 m de altura, até 2,5 m de distância horizontal, cada ponto no fuste de eixo mais próximo, via `cKDTree`),
fatias finas, círculos de raio até 0,10 m e arco mínimo de 60 graus, ligação entre fatias com portão de posição prevista,
e filtros: pelo menos 3 fatias, base a até 1,3 m do chão e topo mais perto do eixo do fuste que a base (convergente).
`detect_stems` atribui a união (cadeias de `roots_out` + as novas, sem duplicatas: a comparação interpola a posição horizontal na faixa de altura comum, pois as grades de z diferem; 6 novas coincidiam com cadeias de `roots_out` nas 5 parcelas). Ajustes em relação ao projeto
original, feitos pelos dados: fatias de 0,06 m a partir de 0,3 m (`rizo_slice_thickness`, `rizo_slice_min`), mínimo de 6
inliers e raio mínimo de 8 mm (raiz fina tem poucos pontos), convergência mínima 0,04 m (0,10 m descartava raízes reais)
e base até 1,3 m. Os fustes seguem idênticos (teste com e sem o detector) e os testes de regressão com dados reais
passam sem recongelar números. Nuvem de 6 a 7 milhões de pontos com cerca de 90 fustes: o detector leva 5 a 8 s.

| Parcela | Rizóforos capturados (antes → depois) | Árvores com 3 ou mais (antes → depois) |
|---|---|---|
| H2 | 2 → 25 | 0 → 0 |
| I2 | 2 → 44 | 0 → 5 |
| F3 | 6 → 77 | 0 → 9 |
| F2_2023 | 15 → 112 | 0 → 14 |
| F2_2024 | 1 → 23 | 0 → 2 |
| **Total** | 26 → **281** (sem árvore: 18) | 0 → **30** |

Limiar da sugestão "Rh?" (167 árvores pareadas, total das 5 parcelas):

| Limiar | Rhizophora com "Rh?" (acerto) | Avicennia/Laguncularia com "Rh?" (falso alarme) |
|---|---|---|
| 1 | 67 / 123 (54,5%) | 21 / 44 (47,7%) |
| 2 | 33 / 123 (26,8%) | 9 / 44 (20,5%) |
| **3 (padrão)** | **17 / 123 (13,8%)** | **2 / 44 (4,5%)** |
| 4 | 4 / 123 (3,3%) | 2 / 44 (4,5%) |
| 5 | 2 / 123 (1,6%) | 0 / 44 (0%) |

`n_rizoforos` por árvore pareada: Rhizophora mediana 1, p90 3, média 1,00, máximo 5; Avicennia/Laguncularia mediana 0,
p90 2, média 0,77, máximo 4.

Escolha: `root_suggest_min = 3` (maior acerto com falso alarme abaixo de 10%); `root_suggest_min = 0` desliga a sugestão. Conclusão honesta: a captura subiu cerca de
dez vezes, mas o sinal é fraco. Mesmo no melhor limiar só 14% das Rhizophora recebem "Rh?", e a mediana de rizóforos
por árvore (1 contra 0) mal separa as espécies; parte das cadeias novas é ruído (pneumatóforos, galhos baixos e raízes de
árvores vizinhas atribuídas ao fuste mais próximo). Nas imagens, a árvore com mais rizóforos de SCO1 passou de 1 para 7
e várias seguem raízes em arco visíveis; ainda há raízes visíveis sem captura. "Rh?" continua sendo indício exploratório,
não classificação de espécie.

## Gêmeos paralelos (twin_radius)

Diagnóstico: em F3, 14 dos 20 fustes extras eram "gêmeos paralelos" (dois fustes com eixos a 0,15 a 0,30 m, DAP quase igual, mesma direção, de 0,5 a cerca de 4 m de altura), que `_coincide` (`merge_radius` 0,12 m) não funde. A planilha de campo tem um tronco por indivíduo, mas o app mostrava vários DAP por árvore.

Regra (`filter_chains`, última etapa, `twin_radius = 0,30 m`; 0 desliga). Duas cadeias formam um par gêmeo quando, nos eixos ajustados amostrados de 0,5 a 2,0 m de altura (passo 0,25 m):

- a mediana da distância horizontal entre os eixos é <= `twin_radius`;
- os eixos se mantêm paralelos: a distância varia no máximo 0,10 m nessa faixa (um garfo em V, que se abre, não é gêmeo);
- a razão dos raios medianos é >= 0,75;
- a inclinação é a mesma: azimutes de inclinação até 30 graus de diferença, ou as duas com inclinação < 15 graus (onde o azimute é ruído).

Descarta-se a mais inclinada (empate: pior ajuste, depois menos fatias); a cadeia descartada não vira rizóforo. Acima de 0,30 m o recall cai; por isso o limite fica em 0,30. Os limiares vieram dos dados reais: a razão 0,6 descartava um tronco real na I2 do app (16 para 15 pareadas), e o teste de paralelismo (distância mediana em vez do mínimo, variação <= 0,10 m) deixa de fundir garfos em V com bases próximas, ao custo de 6 gêmeos a mais que ficam (254 em vez de 248 fustes), sem perder nenhuma árvore pareada.

Cinco parcelas (params_v3 + sobrescritas, semente 0, `scripts/validar_pacotes.py`), antes (`twin_radius = 0`) e depois:

| Métrica | Antes | Depois |
|---|---|---|
| Fustes (5 parcelas) | 272 | 254 |
| Recall (pareadas / vivas) | 0,864 (159/184) | 0,864 (159/184) |
| Falsos positivos | 99 | 81 |
| Precisão | 0,636 | 0,681 |
| RMSE do DAP (cm, 128 pares) | 5,335 | 5,327 |
| Fustes por parcela (H2, I2, F3, F2_2023, F2_2024) | 29, 32, 73, 91, 47 | 29, 32, 56, 90, 47 |
| F3: fustes / árvores / árvores com 2+ fustes | 73 / 53 / 19 | 56 / 52 / 4 |

Números congelados que mudaram nos testes de regressão com dados reais (antes -> depois; recall e pareadas não mudam em nenhuma parcela, RMSE não sobe):

| Teste | Número | Antes | Depois |
|---|---|---|---|
| leitor canônico, F3 | RMSE do DAP (cm) | 3,573 | 3,555 |
| app, F3 | RMSE do DAP (cm) | 3,62395 | 3,58903 |
| app, F3 | falsos positivos | 24 | 7 |
| app, I2 | falsos positivos | 8 | 7 |

Ressalva: um par genuíno de troncos paralelos a menos de 0,30 m, de DAP parecido, pode ser fundido em um só (veja LIMITACOES.md). Resta F2_2023 com 54 falsos positivos, que não são gêmeos.

## F3 fora dos testes de regressao (18/12/2026)

A F3 foi retirada da regressao com dados reais e da lista padrao de `scripts/validar_pacotes.py`. Motivo: com `twin_radius = 0`, a F3 tem 13 pares de fustes com DAP quase igual (razao >= 0,75) a cerca de 0,21 m, com eixos alinhados na mesma direcao (R = 0,66, p = 0,002), o que e compativel com um erro de registro entre estacoes (copias "fantasma"). As outras quatro parcelas tem de 0 a 3 pares assim, sem direcao comum. O filtro de gemeos (`twin_radius`) continua no motor; ele trata esses pares, mas a nuvem e uma referencia ruim para medir precisao.

Os numeros por parcela acima continuam validos como historico. Os totais "das cinco parcelas" desta pagina incluem a F3; sem ela, o recall agregado do fluxo do app cai de cerca de 0,85 para cerca de 0,81 (a F3 e a parcela de maior recall), e por isso o portao de recall do teste do app foi recalibrado de 0,815 para 0,79. O teste de leitura do E57 (`tests/test_e57.py`) ainda usa a F3 como arquivo grande, porque ele compara leitores e nao mede deteccao.

## Rodada de 19/12/2026 (versão 0.4.1, sem a F3)

Mesmo motor da 0.4.0b3 (`root_margin 0,30`, `max_lean_deg 40`, `tilt_min_deg 10`, padrões do `Params`), `scripts/validar_pacotes.py` com as quatro parcelas.
A F3 saiu: tem cópias fantasma de árvores a cerca de 20 cm (13 pares de DAP quase igual, eixos alinhados), erro de registro entre estações.

| Parcela | Vivas | Pareadas | Recall | Fustes | FP | Precisão | RMSE DAP (cm) | Viés DAP | RMSE altura (m) |
|---|---|---|---|---|---|---|---|---|---|
| H2 | 26 | 20 | 0,7692 | 29 | 6 | 0,793 | 1,588 | +0,465 | 0,964 |
| I2 | 25 | 19 | 0,7600 | 32 | 9 | 0,719 | 4,471 | +2,335 | 2,233 |
| F2 2023 | 37 | 34 | 0,9189 | 90 | 54 | 0,400 | 4,248 | +2,451 | 1,266 |
| F2 2024 | 50 | 42 | 0,8400 | 47 | 5 | 0,894 | 3,041 | -0,579 | 2,838 |
| **Total** | 138 | 115 | 0,8333 | 198 | 74 | 0,626 | 3,568 | +1,171 | 1,988 |

Os parâmetros foram ajustados nessas mesmas parcelas: não há teste independente.
