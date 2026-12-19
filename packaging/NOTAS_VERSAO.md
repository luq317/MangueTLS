## MangueTLS 0.4.1 (19/12/2026)

**Versão de teste para os alunos usarem e relatarem problemas. O motor é o mesmo da 0.4.0b3: os troncos detectados e as medidas não mudaram.** Mudam a documentação, a validação e os testes. Toda árvore ainda precisa ser conferida na tela.

### O que mudou
- **Números de validação atualizados, sem a parcela F3.** A F3 tem cópias fantasma de árvores (erro de registro entre estações, a cerca de 20 cm) e saiu dos testes automáticos. Nas quatro parcelas restantes (H2, I2, F2 2023, F2 2024): recall 0,83, precisão 0,63, erro do DAP 3,6 cm (RMSE) e da altura 2,0 m. Detalhes em [Validação](https://github.com/luq317/MangueTLS/blob/main/docs/VALIDACAO_PACOTES.md) e [Limitações](https://github.com/luq317/MangueTLS/blob/main/docs/LIMITACOES.md).
- **Aviso explícito sobre a validação:** os parâmetros foram ajustados nas mesmas parcelas em que foram avaliados, então os números são otimistas. Ainda não há teste independente.
- **Roteiro de teste no Windows** atualizado para esta versão (`docs/TESTE_WINDOWS.md`).

### Continua exploratório (não use como resultado)
- **Raízes (rizóforos), volume de raízes, a sugestão "Rh?" e o passo 4 (classes dos pontos).** O passo 4 separa solo, tronco, raiz e outro por regras e é fraco: nos dados públicos de Palau acerta só cerca de 1% das raízes. Um classificador treinado nesses dados chega a 69%, mas ainda **não está no programa** e não foi medido em Guaratiba nem em São Caetano.
- **Nuvens de uma só estação (São Caetano):** o chão fica com muita lacuna longe do scanner; não há medida de campo para conferir o DAP.

### O que pedimos aos testadores
1. Abrir uma nuvem sua, recortar, rodar solo e árvores, e conferir na tela.
2. No Windows com 8 GB e uma nuvem acima de 1 GB: anotar o tempo para abrir e enviar o `log.txt`.
3. Abrir uma [issue](https://github.com/luq317/MangueTLS/issues) com o que fez, o que esperava, o que aconteceu, uma foto da tela e o `log.txt`. **Não anexe nuvens nem planilhas de campo.**

Projetos salvos nas versões 0.4.0 abrem normalmente.

---

## MangueTLS 0.4.0b3 (16/12/2026)

**Terceira versão de teste: guarda e mede os rizóforos (raízes-escora) de cada árvore, classifica os pontos e sugere "Rh?". Tudo sobre raízes é exploratório.** Se você só quer usar o programa no trabalho, continue com a versão 0.3.0 até a versão final sair.

### Novidades
- **Menos fustes duplicados.** Fustes paralelos a até 0,30 m um do outro, com DAP parecido, passam a contar como um só (`twin_radius`; 0 desliga). Nas 5 parcelas de teste: 272 para 254 fustes, recall igual (0,864) e falsos positivos 99 para 81. Dois troncos paralelos de verdade e muito juntos podem ser fundidos; confira na tela.
- **Rizóforos por árvore (exploratório).** O programa passa a guardar as raízes em arco que antes descartava e a ligá-las ao tronco mais próximo (até 1 m). A planilha `raizes.csv` tem uma linha por árvore, com número, diâmetro, altura e volume de 0 a 4 m, e a coluna `exploratorio` sempre `sim`. Na vista 3D, *Mostrar raízes* liga e desliga os rizóforos em marrom escuro.
- **Passo 4: classes.** *Classificar pontos* separa solo, tronco, raiz e outro; *Ver por classe* pinta a nuvem. O LAZ exportado leva a classe de cada ponto, com códigos próprios do MangueTLS (1 outro, 2 solo, 3 tronco, 4 raiz; não são os da ASPRS).
- **"Rh?" na coluna Sug.** Aparece quando a árvore tem 3 ou mais rizóforos. É um indício fraco e **nunca muda a espécie sozinho**: você precisa clicar para aplicar. `root_suggest_min = 0` desliga.

### Limitações
- **O volume de raízes não foi validado contra medida de campo.** O detector acha muitos rizóforos em arco, mas parte das cadeias é ruído (pneumatóforos, galhos baixos), e ainda deixa raízes visíveis de fora ou as liga ao tronco de um vizinho.
- **"Rh?" é fraco:** com 3 rizóforos, 13,8% das *Rhizophora* recebem a sugestão e 4,5% das *Avicennia*/*Laguncularia* também (167 árvores pareadas com o campo, em 5 parcelas).
- Raízes de troncos cortados pelo recorte são descartadas. A classificação dos pontos perde a validade se você mudar o recorte, o solo ou as árvores: classifique de novo.
- **Os troncos detectados e suas medidas não mudaram** em relação à 0.4.0b2.

Continua valendo tudo o que está em [Limitações](https://github.com/luq317/MangueTLS/blob/main/docs/LIMITACOES.md). Projetos salvos na 0.4.0b2 abrem normalmente; para ter as raízes, rode de novo *Detectar troncos*.

Problemas: abra uma [issue](https://github.com/luq317/MangueTLS/issues) com uma foto da tela e o `log.txt`. Não anexe nuvens nem planilhas.

---

## MangueTLS 0.4.0b2 (versão de teste)

**Segunda versão de teste: mede melhor troncos inclinados, árvores com vários troncos, árvores na borda do recorte e a altura. Ainda não substitui a conferência na tela.** Se você só quer usar o programa no trabalho, continue com a versão 0.3.0 até a versão final sair.

### Novidades
- **DAP de tronco inclinado.** Em tronco inclinado (10° ou mais) o DAP é medido perpendicular ao tronco. A inclinação máxima aceita continua 40°. Testamos aceitar até 60°, mas nos dados reais isso trouxe mais falsos troncos e mais erro de DAP; por isso 60° não é o padrão.
- **DAP 0,30 m acima da última raiz-escora** (antes, 0,10 m).
- **Árvores com vários troncos** viram uma só árvore quando os troncos estão a menos de 0,5 m na base. A planilha `arvores_por_arvore.csv` tem uma linha por árvore, com os DAPs dos fustes, o DAP equivalente e a área basal somada. A planilha por fuste continua.
- **Árvores na borda do recorte** são detectadas com mais pontos (margem de 2 m). Só entra a árvore cujo centro está dentro do recorte. Isso é decidido por tronco: uma árvore de vários troncos na borda pode perder um tronco que fica fora do recorte (confira no passo de revisão).
- **Altura a partir do chão sob a árvore**, com rastreio do tronco que aceita lacunas de até 0,6 m (padrão). Opcional, desligado por padrão: estimar a altura pela copa quando o tronco não chega ao topo (`height_crown_max`) e aceitar lacunas maiores (`height_gap`); nos dados reais, ambos aumentaram o erro de altura (ver Validação dos pacotes).
- **Marcas de confiança** na tela e na planilha: `confianca` (baixa quando há poucos pontos ou a medida pede revisão), `chao_medido` (não, quando o solo sob a árvore foi só interpolado) e `altura_estimada` (sim, só quando a estimativa pela copa está ligada, o que não é o padrão). Na vista 3D, as árvores de baixa confiança ficam em laranja. A legenda está no passo 5.

### Limitações
Continua valendo tudo o que está em [Limitações](https://github.com/luq317/MangueTLS/blob/main/docs/LIMITACOES.md). O volume de raízes segue exploratório: não use como resultado. Projetos salvos na 0.4.0b1 abrem normalmente; para ter as marcas novas, rode de novo *Detectar troncos*.

Problemas: abra uma [issue](https://github.com/luq317/MangueTLS/issues) com uma foto da tela e o `log.txt`. Não anexe nuvens nem planilhas.

---

## MangueTLS 0.4.0b1 (versão de teste)

**Esta é uma versão de teste (beta) do pacote 1: abrir a nuvem, recortar a parcela e salvar o recorte.** Ela serve para conferir, numa máquina de verdade, se a abertura ficou mais rápida e se a cor e o recorte funcionam. Se você só quer usar o programa no trabalho, continue com a versão 0.3.0 até a versão final sair.

**Como testar:** siga a [lista de teste no Windows](https://github.com/luq317/MangueTLS/blob/main/docs/TESTE_WINDOWS.md) e anote o que acontecer em cada item. A instalação é a mesma da 0.3.0 (veja o [Manual](https://github.com/luq317/MangueTLS/blob/main/docs/MANUAL.md)). Se a tela parecer a da versão anterior, aperte Ctrl+F5.

| Sistema | Arquivo |
|---|---|
| Windows 10 ou 11 | `MangueTLS-Setup-Windows.exe` |
| Mac com chip Apple (M1 ou mais novo) | `MangueTLS-macOS-AppleSilicon.dmg` |

### Novidades
- **Abrir mais rápido e com menos memória.** Arquivos E57 e LAS/LAZ são lidos em blocos. A barra de progresso mostra a etapa e o tempo, e no fim a tela diz quanto a abertura demorou e onde está a pasta do projeto.
- **Cor e intensidade do arquivo** aparecem na vista 3D (*Cor real* e *Intensidade*).
- **Camadas do E57.** Se o arquivo tem várias camadas (scans), o programa lista e você marca as que quer abrir.
- **Recortar desenhando na tela.** Arraste um retângulo ou marque os vértices de um polígono na vista de cima, ajuste pelos quadradinhos dos cantos e clique em *Aplicar recorte*. Depois disso a vista mostra só o recorte.
- **Salvar o recorte como arquivo LAZ**, na resolução original do arquivo, com cor e intensidade.
- **Projetos reabertos mantêm o trabalho.** Recorte, árvores e correções continuam ao reabrir, inclusive depois de *Reler o arquivo*. Se o projeto passar a ser de outra nuvem, as correções antigas ficam numa cópia `correcoes_<data>.json` na pasta do projeto.
- **`log.txt` na pasta do projeto** com o que o programa fez, os tempos de cada etapa e os erros. Se algo travar ou falhar, mande esse arquivo junto com o problema.

### Limitações
Continua valendo tudo o que está em [Limitações](https://github.com/luq317/MangueTLS/blob/main/docs/LIMITACOES.md): confira todas as árvores na tela. O instalador foi testado automaticamente, mas ainda não numa máquina Windows real de 8 GB com nuvem grande. É isso que esta versão quer descobrir.

Problemas: abra uma [issue](https://github.com/luq317/MangueTLS/issues) com uma foto da tela e o `log.txt`. Não anexe nuvens nem planilhas.
