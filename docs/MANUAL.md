# Manual do MangueTLS

Este manual mostra como instalar o MangueTLS e medir uma parcela do começo ao fim. As imagens foram feitas com uma parcela de 15 m × 15 m de Guaratiba (RJ). A nuvem dessa parcela não é distribuída.

**Sumário**

1. [Instalar](#1-instalar)
2. [Abrir o programa](#2-abrir-o-programa)
3. [Passo 1: abrir a nuvem](#3-passo-1-abrir-a-nuvem)
4. [Passo 2: recortar a parcela](#4-passo-2-recortar-a-parcela)
5. [Passo 3: solo e altura](#5-passo-3-solo-e-altura)
6. [Passo 4: classes](#6-passo-4-classes)
7. [Passo 5: árvores e DAP](#7-passo-5-árvores-e-dap)
8. [Passo 6: relatório](#8-passo-6-relatório)
9. [A vista 3D](#9-a-vista-3d)
10. [Onde ficam os arquivos](#10-onde-ficam-os-arquivos)
11. [Se algo der errado](#11-se-algo-der-errado)

Antes de usar os números num trabalho, leia as [limitações](LIMITACOES.md).

---

## 1. Instalar

Baixe o instalador do seu sistema na página [Releases](https://github.com/luq317/MangueTLS/releases/latest). Não precisa instalar Python nem ter permissão de administrador. A internet só é usada para baixar o instalador.

### Windows 10 ou 11

1. Baixe **`MangueTLS-Setup-Windows.exe`**.
2. Dê duplo clique. Se aparecer **"O Windows protegeu o seu PC"**, clique em **Mais informações** e depois em **Executar assim mesmo**. O aviso aparece porque o instalador não tem assinatura digital paga, não porque haja algo de errado com ele.
3. Clique em **Avançar** até o fim. O programa fica em `AppData\Local\Programs\MangueTLS` e ganha um atalho no menu Iniciar e na área de trabalho.

Para desinstalar: Configurações > Aplicativos > MangueTLS > Desinstalar. Os seus projetos não são apagados.

### Mac com chip Apple (M1, M2, M3 ou mais novo)

1. Baixe **`MangueTLS-macOS-AppleSilicon.dmg`** e abra.
2. Dê duplo clique em **`Abrir_MangueTLS.command`**.
3. Se o Mac disser que o arquivo é de um **desenvolvedor não identificado**:
   - abra **Ajustes do Sistema > Privacidade e Segurança**, desça até o aviso sobre `Abrir_MangueTLS.command` e clique em **Abrir Mesmo Assim**; ou
   - no macOS 14 ou anterior, clique com o botão direito no arquivo, escolha **Abrir** e confirme.
4. Na primeira vez, o programa é copiado para a pasta **Aplicativos** do seu usuário (`~/Applications/MangueTLS`). Depois disso você pode ejetar o disco do `.dmg`. Nas próximas vezes, abra **`~/Applications/Abrir_MangueTLS.command`**.

Mac com processador Intel ainda não tem instalador. Nesse caso, use o [código-fonte](DESENVOLVIMENTO.md).

## 2. Abrir o programa

Ao abrir, aparece uma **janela preta** (Windows) ou uma janela do **Terminal** (Mac), e o navegador abre sozinho na página do MangueTLS. A janela preta é o programa: **deixe-a aberta enquanto trabalha**. Fechar a janela encerra o MangueTLS.

O programa roda só no seu computador. O endereço da página é algo como `http://127.0.0.1:8765/tela/0.4.0b2/`. Se o navegador não abrir sozinho, copie o endereço que aparece na janela preta e cole no Chrome, Edge ou Firefox.

![Tela inicial](img/manual/01_tela_inicial.jpg)

No alto da tela ficam os **seis passos**. Faça-os na ordem. O painel da esquerda explica o passo atual. A vista 3D da direita mostra a nuvem.

## 3. Passo 1: abrir a nuvem

1. Clique em **Procurar nuvem no computador…**. Abre a janela de arquivos do sistema. Escolha a nuvem (`.e57`, `.las`, `.laz`, `.xyz`, `.pts` ou `.csv`). A nuvem começa a abrir assim que você confirma.
   - Se a janela não aparecer, ela pode ter aberto **atrás do navegador**. Procure-a na barra de tarefas (Windows) ou no Dock (Mac).
   - Também dá para colar o caminho completo do arquivo no campo de texto e clicar em **Abrir este caminho**.
2. O **tamanho do voxel** (padrão 0,02 m) reduz a nuvem para caber na memória. Voxel menor guarda mais detalhe e usa mais memória. Em computador com 8 GB de memória, não use menos que 0,02.
3. Espere a barra de progresso. Ela mostra a etapa em que o programa está e o tempo que já passou. Na segunda vez que abrir a mesma nuvem, o programa usa o que já calculou e abre rápido. Os arquivos E57 e LAS/LAZ são lidos em blocos, o que é mais rápido e usa menos memória.
4. Se o E57 tem **várias camadas** (scans), o programa lista as camadas e você marca as que quer abrir. Clique em **Abrir as camadas marcadas**. A escolha fica guardada no cache do projeto. Se marcar camadas que se sobrepõem, o programa avisa que pontos repetidos são juntados.
5. A cor e a intensidade do arquivo são guardadas. Se o projeto foi aberto por uma versão antiga do programa, aparece um aviso e o botão **Reler o arquivo** lê o arquivo de novo para trazer a cor.
6. O programa grava um arquivo `log.txt` na pasta do projeto, com o tempo de cada etapa. Se a abertura ficar lenta, esse arquivo ajuda a achar o motivo (veja a [lista de teste no Windows](TESTE_WINDOWS.md)).

![Caminho da nuvem](img/manual/02_escolher_nuvem.jpg)

Quando a nuvem abre, ela aparece na vista 3D e o painel mostra quantos pontos foram carregados. Os **projetos recentes** aparecem no alto do painel: clique num deles para continuar de onde parou.

![Nuvem aberta](img/manual/03_nuvem_aberta.jpg)

## 4. Passo 2: recortar a parcela

Tudo o que ficar fora do recorte é ignorado nos passos seguintes. A vista 3D vira para cima (vista de cima) quando você começa a desenhar, pede uma sugestão ou importa os cantos, e de novo depois de **Aplicar recorte**. Há quatro formas de marcar:

- **Desenhar retângulo**: clique no botão, aperte o mouse num canto da parcela e arraste até o canto oposto. Enquanto você desenha, a câmera fica travada;
- **Desenhar polígono**: clique em cada vértice, em ordem, e depois em **Fechar polígono**;
- **Sugerir área**: informe a área (por exemplo, 225 m² para 15 m × 15 m) e o programa propõe um quadrado no centro da nuvem;
- **Importar cantos de um CSV**, com colunas `x` e `y`.

Aperte **Esc** para cancelar um desenho. Para corrigir o retângulo, arraste os **quadradinhos brancos** dos cantos. Também dá para digitar os quatro cantos em **Cantos (x, y)** e usar **Ajustar o retângulo por números** (centro, largura, altura e ângulo).

O contorno proposto aparece na vista. **Nada vale até você clicar em Aplicar recorte.** O painel mostra a área e quantos pontos ficaram dentro. **Desfazer** volta ao recorte anterior.

Depois de aplicar, a vista passa a mostrar só o recorte, de cima, como um mapa. Uma faixa avisa `Mostrando só o recorte: N pontos.`. Clique em **Mostrar tudo** para ver a nuvem inteira de novo. Como o recorte mudou, o programa lembra de rodar o passo 3 (solo) outra vez.

**Salvar recorte como arquivo (LAZ):** depois de aplicar, este botão grava o recorte num arquivo LAZ. O programa lê de novo o arquivo original, na resolução total, com cor e intensidade, e grava `<pasta do projeto>/exportacao/<nome da nuvem>_recorte.laz`. Ao terminar, a tela mostra o caminho, o número de pontos e um link para baixar. Se as camadas do E57 se sobrepõem, o programa avisa que o arquivo pode ter pontos repetidos.

![Recorte sugerido](img/manual/04_recorte_sugerido.jpg)

![Recorte aplicado](img/manual/05_recorte_aplicado.jpg)

## 5. Passo 3: solo e altura

Clique em **Calcular solo e altura**. O programa estima o terreno (MDT) dentro do recorte e calcula a altura de cada ponto acima do chão. A detecção de troncos depende dessa altura.

O painel mostra a altura mediana, a altura abaixo da qual estão 95% dos pontos e a porcentagem de células do terreno sem ponto do chão (água, lama, sombra de raízes). Se essa porcentagem for alta, aparece um aviso: o terreno nessas áreas foi estimado pelos vizinhos.

![Solo calculado](img/manual/06_solo_altura.jpg)

Clique em **Colorir pela altura acima do solo** para conferir: o chão deve ficar todo azul-escuro, sem manchas claras.

![Altura acima do solo](img/manual/07_altura_acima_solo.jpg)

## 6. Passo 4: classes

Este passo classifica cada ponto do recorte em **solo**, **tronco**, **raiz** ou **outro** (copa, folhas, mato), a partir do solo (passo 3) e dos troncos detectados no passo 5. **Detecte os troncos antes** (se ainda não fez, o programa avisa).

1. Clique em **Classificar pontos**. Há uma barra de progresso; em nuvem grande pode levar um tempo.
2. A tabela mostra quantos pontos há em cada classe, com a cor de cada uma.
3. Clique em **Ver por classe** para pintar a nuvem pelas classes e **Voltar à cor normal** para desfazer.

O arquivo LAZ exportado no passo 6 leva a classe de cada ponto no campo de classificação. Os códigos são **próprios do MangueTLS** (não são os da ASPRS): **1 outro, 2 solo, 3 tronco, 4 raiz**. **A classe raiz é exploratória**: não use como resultado.

Se mudar o recorte, o solo ou as árvores, classifique de novo: a classificação antiga deixa de valer.

## 7. Passo 5: árvores e DAP

Clique em **Detectar troncos e medir o DAP**. O programa procura troncos em várias alturas, descarta raízes-escora e mede o DAP. Quando a raiz mais alta passa de 1,30 m, o DAP é medido 0,30 m acima dela. Árvores com marca de baixa confiança aparecem em laranja na vista 3D; veja as [limitações](LIMITACOES.md).

![Árvores detectadas](img/manual/08_arvores_detectadas.jpg)

Cada árvore aparece na vista 3D (quadrado branco e eixo do tronco) e numa linha da tabela:

| Coluna | O que é |
|---|---|
| **#** | número da árvore |
| **Esp.** | espécie: `Rh` *Rhizophora*, `Av` *Avicennia*, `Lg` *Laguncularia*, `?` não marcada |
| **Cond.** | condição: viva, morta ou sem classe |
| **DAP** | diâmetro em cm |
| **Alt.** | altura da árvore em m |
| **Arco** | quanto da volta do tronco tinha pontos, em graus. Abaixo de 180° (em laranja) o círculo é menos confiável |
| **Erro** | erro do ajuste do círculo |
| **Raiz** | `R` quando o DAP foi medido acima de raízes-escora |
| **Qual.** | nota geral de qualidade, de 0 a 1 |
| **Conf.** | `! baixa` (laranja) quando há poucos pontos no tronco ou a medida foi marcada para revisão |
| **Chão** | `não` quando o solo sob a árvore foi só interpolado, não medido |
| **Alt. est.** | `sim` quando a altura veio da copa e não do tronco seguido até o topo (só com a estimativa pela copa ligada; no padrão fica sempre `não`) |

### Raízes (exploratório)

Marque ou desmarque **Mostrar raízes** abaixo da tabela para ver, em marrom escuro, os rizóforos (raízes-escora em arco) ligados a cada tronco. **Tudo sobre raízes é exploratório: o volume não foi validado contra medida de campo.** O detector acha muitos rizóforos, mas parte é ruído (pneumatóforos, galhos baixos), e ainda deixa raízes visíveis de fora ou as liga ao tronco de um vizinho.

Quando a árvore tem **3 ou mais rizóforos**, a coluna **Sug.** mostra **Rh?**: um indício fraco de *Rhizophora* (nos testes, só 12,2% das *Rhizophora* recebem e 6,8% das *Avicennia*/*Laguncularia* recebem sem ser). Ela **não muda a espécie sozinha**: clique na etiqueta para aplicar *Rh*. Se não quiser a sugestão, ponha `root_suggest_min = 0`. Veja as [limitações](LIMITACOES.md).

Clique no título de uma coluna para ordenar. Ordene por **Arco**, **Erro** ou **Qual.** para conferir primeiro as árvores mais duvidosas.

### Revisar

Clique numa linha (ou na árvore, na vista 3D) para selecioná-la. A vista aproxima a árvore:

![Árvore selecionada](img/manual/09_arvore_selecionada.jpg)

Com uma ou mais árvores selecionadas (**Laço** seleciona várias de uma vez):

- **Espécie** e **Condição**: marque a espécie e se a árvore está viva ou morta;
- **Remover**: tira um falso tronco (raiz, galho, ruído). **Restaurar** traz de volta;
- **Remedir DAP**: mede de novo na altura escolhida em **Altura (m)**;
- **Adicionar > Clicar no tronco**: inclui uma árvore que o programa não achou. Use a **faixa de altura** da vista 3D para esconder a copa e ver os troncos. Se souber o DAP, digite antes de clicar;
- **Juntar troncos**: com dois ou mais troncos selecionados, junta todos numa só árvore (por exemplo, uma árvore que se divide perto do chão e foi contada como duas). **Separar tronco**: tira o tronco selecionado da árvore dele e o transforma numa árvore própria. Os dois botões podem ser desfeitos com **Desfazer**;
- **Desfazer**: volta a última correção, sem limite nesta sessão.

Ao exportar, além de `arvores_corrigidas.csv` (uma linha por tronco), o programa grava `arvores_por_arvore.csv`, com uma linha por árvore: o DAP de cada tronco (`dbhs_cm`, separados por `;`), a área basal somada dos troncos e o DAP equivalente (raiz da soma dos quadrados dos DAPs, que dá a mesma área basal de todos os troncos juntos).

Escreva seu nome em **Quem corrige**: ele fica registrado no histórico de correções.

**Confira toda a tabela.** O programa erra: acha raízes e galhos como troncos e perde troncos escondidos. Veja as [limitações](LIMITACOES.md).

## 8. Passo 6: relatório

Se tiver a planilha de campo da parcela, clique em **Procurar planilha…** (ou cole o caminho) e informe a aba. O relatório traz então uma tabela que compara campo e programa. Sem planilha, deixe em branco.

![Passo 6](img/manual/10_relatorio.jpg)

Clique em **Gerar relatório e arquivos**. Os links abrem cada arquivo:

![Relatório gerado](img/manual/11_relatorio_gerado.jpg)

| Arquivo | Conteúdo |
|---|---|
| `relatorio_<parcela>.pdf` e `.html` | relatório da parcela, com figuras e tabelas |
| `arvores_corrigidas.csv` | uma linha por árvore, já com as suas correções |
| `resumo_parcela.csv` | DAP médio, altura média, densidade (árvores/ha) e área basal (m²/ha) |
| `nuvem_rotulada.laz` | a nuvem com o número da árvore de cada ponto e a classe (1 outro, 2 solo, 3 tronco, 4 raiz), para abrir no CloudCompare |
| `raizes.csv` | uma linha por árvore com os rizóforos: `n_rizoforos`, `n_rizoforos_05m`, `diam_med_cm`, `diam_max_cm`, `alt_max_m`, `vol_0a4m_m3` (volume de 0 a 4 m), `sugestao_especie` (`Rh?` ou vazio) e `exploratorio` (sempre `sim`). **Exploratório.** |
| `correcoes.json` | histórico de todas as correções |

Árvores removidas na revisão não entram no relatório.

## 9. A vista 3D

- **Girar**: arraste com o botão esquerdo. **Mover**: arraste com o botão direito. **Zoom**: roda do mouse.
- **Cor por**: altura, altura acima do solo (depois do passo 3), árvore (depois do passo 5) ou classe. *Cor real* e *Intensidade* usam as cores e a intensidade gravadas no arquivo. Se o arquivo não tem uma delas, o botão fica desligado, com uma nota.
- **Faixa de altura**: os dois controles escondem os pontos abaixo e acima da faixa, para ver os troncos sem a copa. **Tudo** volta a mostrar tudo.
- **Ponto**: tamanho dos pontos. **De cima**: vista de cima. **Enquadrar**: centraliza a nuvem.

Para não pesar, a vista mostra no máximo 3 milhões de pontos. Os cálculos usam a nuvem inteira.

## 10. Onde ficam os arquivos

- **Projetos:** `MangueTLS_projetos`, na sua pasta de usuário (`C:\Users\<você>\MangueTLS_projetos` ou `/Users/<você>/MangueTLS_projetos`). Cada nuvem vira uma pasta, com as correções, o cache e a pasta `exportacao`.
- **A nuvem original nunca é alterada.**
- Ao abrir a mesma nuvem de novo, o programa continua de onde você parou.

## 11. Se algo der errado

| Problema | O que fazer |
|---|---|
| A página não abre sozinha | Copie o endereço da janela preta (`http://127.0.0.1:…`) para o navegador. |
| A janela de arquivos não aparece | Ela pode estar atrás do navegador: procure na barra de tarefas ou no Dock. Ou cole o caminho no campo de texto. |
| "Projeto já aberto em outra sessão" | Feche a outra aba ou janela do MangueTLS e tente de novo. |
| "Faltou memória" | Feche outros programas ou abra de novo com voxel maior (0,03 ou 0,05). |
| "Não foi possível falar com o servidor local" | A janela preta foi fechada. Abra o MangueTLS de novo. |
| Muitos troncos falsos | Confira o recorte e o solo (passos 2 e 3) e remova os falsos no passo 5. |
| Nada resolveu | Abra uma [issue](https://github.com/luq317/MangueTLS/issues) com uma foto da tela e o texto da janela preta. **Não envie a nuvem.** |
