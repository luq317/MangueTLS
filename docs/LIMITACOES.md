# Limitações e estado da validação

O MangueTLS é uma **versão de teste**. Ele acelera a medição, mas **não substitui a conferência de quem conhece a parcela**. Esta página diz o que já foi medido, onde o programa erra e o que ainda não existe.

## O que foi validado

Cinco nuvens de Guaratiba (RJ), feitas com FARO Focus S70: F2 2023, F2 2024, H2, I2 e F3. F2 2023 e F2 2024 são a mesma parcela em anos diferentes, então são quatro parcelas independentes. A referência por árvore é a medição manual no ReCap Pro. A referência da parcela é o inventário de campo. Não há DAP de campo pareado árvore a árvore.

Resultado do motor, somando as cinco nuvens, **antes de qualquer revisão na tela**:

| Medida | Valor |
|---|---|
| Árvores anotadas que o programa achou (recall) | 83% no total; de 68% (I2) a 93%, conforme a parcela |
| Detecções que eram árvore de fato (precisão) | 68% (cerca de 1 em cada 3 detecções é falsa) |
| Erro do DAP por fuste (RMSE) | 4,3 cm no total; de 1,4 a 3,8 cm em H2, F2 e F3; 7,1 cm em I2 |
| Erro da altura (RMSE) | 2,2 m |

O que esses números significam na prática:

- **Os falsos positivos inflam a densidade e a área basal.** Raízes-escora grossas, galhos baixos e troncos agrupados viram "árvores". Em F2 2023 e F3, sem revisão, a área basal saiu de 2 a 3 vezes a do campo. Em F2 2024 bateu com o campo (23 contra 25 m²/ha); em H2 ficou acima (23 contra 13). **A revisão no passo 5 é obrigatória.**
- **O programa perde árvores**, sobretudo troncos finos, escondidos atrás de outros ou num lado sem varredura. Adicione-as no passo 5.
- **Em I2 o DAP é ruim** (erro de 7 cm). Desconfie de parcelas parecidas: densas, com muita raiz-escora alta.
- Só mudar o voxel ou a forma de ler o E57 muda o erro do DAP em cerca de 0,7 cm. Diferenças menores que isso não têm significado.
- Os testes automáticos verificam o código, não a ciência.

## Onde o programa ainda não foi testado

- **Só manguezal baixo de franja em Guaratiba.** Em outras florestas (por exemplo, no Pará), os parâmetros podem não servir. Confira as primeiras parcelas com cuidado.
- **Só nuvens do FARO Focus S70**, exportadas do SCENE ou do CloudCompare.
- **Windows com 8 GB de memória:** o instalador foi testado automaticamente no Windows, mas ainda não numa máquina real de 8 GB com nuvem grande.

## O que ainda não existe

- **Passo 4 (classes)**: a separação de solo, folhas, troncos e raízes está em construção. Na nuvem exportada, a classe fica 0.
- **Espécie e condição (viva ou morta)** são marcadas à mão. A cor e a intensidade do arquivo aparecem na vista (*Cor real* e *Intensidade*), mas não entram em nenhum cálculo. Se o arquivo não tem cor ou intensidade, o botão fica desligado.
- **Volume de raízes e pneumatóforos**: não é calculado.
- **Árvores com vários troncos**: cada tronco conta como uma árvore. O DAP médio da parcela usa o fuste de área basal média.
- **Mac com processador Intel e Linux**: não há instalador. Use o [código-fonte](DESENVOLVIMENTO.md).
- **Instaladores sem assinatura digital**: o Windows e o Mac mostram um aviso de segurança na primeira vez (veja o [Manual](MANUAL.md#1-instalar)).

## Nuvens grandes

- Arquivos E57 e LAS/LAZ são lidos em blocos, sem carregar tudo na memória (E57 de 3,5 GB em cerca de 15 s e cerca de 1,6 GB de memória nos testes; um LAS de 1 GB passou de 3,6 GB para 1,3 GB de pico de memória num Mac). Quando o arquivo repete a mesma nuvem em vários scans, como nas exportações do CloudCompare, o programa lista as camadas e você escolhe quais abrir. Camadas que se sobrepõem podem repetir pontos.
- Formatos E57 menos comuns caem num leitor que carrega tudo na memória. Se faltar memória, use voxel maior.
- A vista 3D mostra no máximo 3 milhões de pontos. Os cálculos usam a nuvem inteira.
- O recorte salvo (*Salvar recorte como arquivo (LAZ)*) é um arquivo LAZ, na resolução original, com cor e intensidade. Projetos abertos por uma versão antiga não têm cor até você usar *Reler o arquivo*.

## Dados

As nuvens e planilhas do NEMA/UERJ **não** estão no repositório e não devem ser enviadas a ele nem anexadas a issues.
