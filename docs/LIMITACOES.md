# Limitações e estado da validação

O MangueTLS é uma **versão de teste**. Ele acelera a medição, mas **não substitui a conferência de quem conhece a parcela**. Esta página diz o que já foi medido, onde o programa erra e o que ainda não existe.

## O que foi validado

Quatro nuvens de Guaratiba (RJ), feitas com FARO Focus S70: F2 2023, F2 2024, H2 e I2. F2 2023 e F2 2024 são a mesma parcela em anos diferentes, então são três parcelas independentes. **A F3 saiu dos testes em 18/12/2026** porque a nuvem tem cópias fantasma de árvores (erro de registro entre estações, a cerca de 20 cm). **Os parâmetros foram ajustados nessas mesmas parcelas: não existe teste independente, então os números abaixo são otimistas.** A referência por árvore é a medição manual no ReCap Pro. A referência da parcela é o inventário de campo. Não há DAP de campo pareado árvore a árvore.

Resultado do motor (versão 0.4.1, mesmo motor da 0.4.0b3), somando as quatro nuvens, **antes de qualquer revisão na tela**:

| Medida | Valor |
|---|---|
| Árvores anotadas que o programa achou (recall) | 83% no total; de 76% (H2 e I2) a 92% (F2 2023), conforme a parcela |
| Detecções que eram árvore de fato (precisão) | 63% (cerca de 1 em cada 3 detecções é falsa; na F2 2023 só 40%, em parte por árvores fora da área anotada) |
| Erro do DAP por fuste (RMSE) | 3,6 cm no total; 1,6 cm em H2, 3,0 cm em F2 2024, 4,2 cm em F2 2023 e 4,5 cm em I2 |
| Erro da altura (RMSE) | 2,0 m |

O que esses números significam na prática:

- **Os falsos positivos inflam a densidade e a área basal.** Raízes-escora grossas, galhos baixos e troncos agrupados viram "árvores". Em F2 2023 (e na F3, que saiu dos testes), sem revisão, a área basal saiu de 2 a 3 vezes a do campo. Em F2 2024 bateu com o campo (23 contra 25 m²/ha); em H2 ficou acima (23 contra 13). **A revisão no passo 5 é obrigatória.**
- **O programa perde árvores**, sobretudo troncos finos, escondidos atrás de outros ou num lado sem varredura. Adicione-as no passo 5.
- **Em I2 o DAP é o pior** (erro de 4,5 cm). Desconfie de parcelas parecidas: densas, com muita raiz-escora alta.
- Só mudar o voxel ou a forma de ler o E57 muda o erro do DAP em cerca de 0,7 cm. Diferenças menores que isso não têm significado.
- Os testes automáticos verificam o código, não a ciência.

## Marcas de confiança (coluna `flags` e colunas da tela e da planilha)

O programa agora diz quando uma medida é menos segura. Elas aparecem na tabela do passo 5 (em laranja, e a árvore em laranja na vista 3D) e na planilha exportada (`confianca`, `chao_medido`, `altura_estimada`):

- **`TILT_CORRECTED`**: o tronco está inclinado (10° ou mais) e o DAP foi medido perpendicular a ele. Só informa; não baixa a confiança.
- **`LOW_DENSITY`** (confiança baixa, com `REVIEW`): poucos pontos no tronco. O programa relaxou os filtros para não perder a árvore, mas o círculo é menos confiável.
- **`GROUND_UNMEASURED`** (confiança baixa, com `REVIEW`): sob a base da árvore o solo só foi interpolado, não medido. A altura pode estar errada.
- **`HEIGHT_ESTIMATED`** (só aparece se `height_crown_max` for maior que 0; **desligado por padrão**): o tronco não foi seguido até o topo e a altura veio da copa (no máximo `height_crown_max` acima do que o tronco mostrou). Pede `REVIEW` quando isso acrescentou mais de 2 m.

Regras novas de medição (pacotes 2 e 3):

- O DAP é medido **0,30 m acima da última raiz-escora** (antes, 0,10 m).
- Em tronco inclinado, o DAP é perpendicular ao eixo. A inclinação máxima aceita continua **40°** (`max_lean_deg`). Aceitar até 60° aumentou os falsos positivos e o erro do DAP nos dados reais (ver [Validação do pacote 2](VALIDACAO_PACOTES.md)); 60° só existe como ajuste e **ainda não é suportado pelos dados**.
- A detecção usa o recorte mais 2 m de margem, mas só entram árvores com o centro dentro do recorte. Isso é decidido por tronco: uma árvore de vários troncos na borda pode perder um tronco que fica fora do recorte (confira no passo de revisão). Árvores na borda perdem menos pontos.
- A altura é medida a partir do chão sob a base de cada árvore. O rastreio do tronco aceita lacunas de até 0,6 m (`height_gap`). Lacunas de 1,5 m e a estimativa pela copa existem como opção, mas pioraram o erro de altura contra o hipsômetro nos dados reais (RMSE de 1,9 para 3,1 m) e não são o padrão.

## Raízes (rizóforos), classes e "Rh?" (pacote 4, exploratório)

**Tudo sobre raízes é exploratório. Não use como resultado.** O volume de rizóforos (de 0 a 4 m de altura) **não foi validado contra medida de campo**.

- **O detector acha muitos rizóforos em arco, mas parte das cadeias é ruído** (pneumatóforos, galhos baixos). **Ainda há raízes visíveis que ele não captura** ou que ficam ligadas ao tronco de uma árvore vizinha. Só entram rizóforos que formam uma cadeia de pelo menos 3 fatias; raízes curtas ou finas ficam de fora. Por isso as colunas de raiz e `vol_0a4m_m3` em `raizes.csv` (coluna `exploratorio` = `sim`) valem como ordem de grandeza, não como medida.
- **"Rh?" é só um indício fraco.** A tela sugere "Rh?" quando a árvore tem 3 ou mais rizóforos (`root_suggest_min`). Nas 5 parcelas, com 167 árvores pareadas com o campo, com limiar 3 só 13,8% das *Rhizophora* recebem "Rh?" (a maioria não recebe), e 4,5% das *Avicennia*/*Laguncularia* recebem sem ser *Rhizophora* (falso alarme). A sugestão **nunca muda a espécie sozinha**: você precisa clicar na etiqueta para aplicar. Para desligar, use `root_suggest_min = 0`. Os números estão em [Validação dos pacotes](VALIDACAO_PACOTES.md).
- **Árvores cortadas pelo recorte:** as raízes de um tronco que o polígono cortou são descartadas.
- **A classificação dos pontos (passo 4) perde a validade** quando você muda o recorte, o solo ou as árvores. Classifique de novo.
- **Os troncos detectados não mudaram** em relação à versão 0.4.0b2 (mesmo DAP, altura e contagens).
- **Classes do arquivo exportado** (campo de classificação do LAZ): códigos próprios do MangueTLS, **não** são os da ASPRS: 1 outro, 2 solo, 3 tronco, 4 raiz. A classe 4 também é exploratória.

## Onde o programa ainda não foi testado

- **Só manguezal baixo de franja em Guaratiba.** Em outras florestas (por exemplo, no Pará), os parâmetros podem não servir. Confira as primeiras parcelas com cuidado.
- **Só nuvens do FARO Focus S70**, exportadas do SCENE ou do CloudCompare.
- **Windows com 8 GB de memória:** o instalador foi testado automaticamente no Windows, mas ainda não numa máquina real de 8 GB com nuvem grande.

## O que ainda não existe

- **Espécie e condição (viva ou morta)** são marcadas à mão. A cor e a intensidade do arquivo aparecem na vista (*Cor real* e *Intensidade*), mas não entram em nenhum cálculo. Se o arquivo não tem cor ou intensidade, o botão fica desligado.
- **Pneumatóforos**: não são medidos. O volume de raízes é exploratório (veja a seção sobre raízes acima).
- **Árvores com vários troncos**: fustes a menos de 0,5 m na base são agrupados em uma árvore (coluna `arvore_id`). A planilha `arvores_por_arvore.csv` tem uma linha por árvore (DAPs dos fustes em `dbhs_cm`, DAP equivalente e área basal somada). Fustes mais afastados contam como árvores separadas; confira o agrupamento no passo 5. O DAP médio da parcela ainda usa o fuste de área basal média.
- **Fustes gêmeos paralelos**: dois fustes de DAP parecido (razão de raios >= 0,75), com eixos a até 0,30 m (mediana de 0,5 a 2 m de altura), que se mantêm paralelos (a distância varia no máximo 0,10 m nessa faixa) e com a mesma inclinação (azimutes até 30 graus de diferença, ou os dois com inclinação < 15 graus), são tratados como um tronco medido duas vezes e fica só o menos inclinado. Garfos que se abrem em V não entram. Um par genuíno de troncos paralelos mais próximo que 0,30 m pode ser fundido em um só; use `twin_radius = 0` para desligar. Os pontos do gêmeo descartado viram classe 1 ("outro") e `tree_id` -1 no LAZ.
- **Raízes de fustes cortados pelo polígono**: as raízes (rizóforos) de fustes recortados pelo polígono da parcela são descartadas sem aviso.
- **Mac com processador Intel e Linux**: não há instalador. Use o [código-fonte](DESENVOLVIMENTO.md).
- **Instaladores sem assinatura digital**: o Windows e o Mac mostram um aviso de segurança na primeira vez (veja o [Manual](MANUAL.md#1-instalar)).

## Nuvens grandes

- Arquivos E57 e LAS/LAZ são lidos em blocos, sem carregar tudo na memória (E57 de 3,5 GB em cerca de 15 s e cerca de 1,6 GB de memória nos testes; um LAS de 1 GB passou de 3,6 GB para 1,3 GB de pico de memória num Mac). Quando o arquivo repete a mesma nuvem em vários scans, como nas exportações do CloudCompare, o programa lista as camadas e você escolhe quais abrir. Camadas que se sobrepõem podem repetir pontos.
- Formatos E57 menos comuns caem num leitor que carrega tudo na memória. Se faltar memória, use voxel maior.
- A vista 3D mostra no máximo 3 milhões de pontos. Os cálculos usam a nuvem inteira.
- O recorte salvo (*Salvar recorte como arquivo (LAZ)*) é um arquivo LAZ, na resolução original, com cor e intensidade. Projetos abertos por uma versão antiga não têm cor até você usar *Reler o arquivo*.

## Dados

As nuvens e planilhas do NEMA/UERJ **não** estão no repositório e não devem ser enviadas a ele nem anexadas a issues.
