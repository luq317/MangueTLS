# Lista de teste no Windows (versão 0.4.0b2)

Esta lista é para conferir, numa máquina Windows real, a abertura mais rápida, a cor e o recorte. Anote o que acontecer em cada item.

1. Instale a versão de teste e abra o MangueTLS (veja o [Manual](MANUAL.md#1-instalar)). Se a tela parecer a da versão anterior, aperte Ctrl+F5.
2. **Arquivo no disco do computador.** No passo 1, abra um arquivo LAS de cerca de 1 GB que esteja no disco do computador (não no Google Drive). Anote o tempo que a tela mostra no fim, na mensagem `Projeto aberto: N pontos em X`.
3. Repita com um arquivo E57 de cerca de 1 GB, também no disco do computador. Anote o tempo da mensagem.
4. **Arquivo no Google Drive.** Repita as duas aberturas com o arquivo numa pasta do Google Drive. Anote os tempos da mensagem e compare com os do disco local.
5. Se o E57 tiver várias camadas, confira se a lista de camadas aparece e se a escolha funciona.
6. **Cor.** Com a nuvem aberta, clique em *Cor real* e depois em *Intensidade*. Confira se a cor parece certa. Se o arquivo não tem uma delas, o botão deve ficar desligado, com uma nota.
7. **Recorte (passo 2).** Desenhe um retângulo arrastando o mouse. Ajuste pelos quadradinhos brancos dos cantos. Clique em *Aplicar recorte* e confira se a vista passa a mostrar só o recorte, com a faixa `Mostrando só o recorte: N pontos.`. Clique em *Mostrar tudo* e veja a nuvem inteira.
8. Tente também um polígono (um clique por vértice, depois *Fechar polígono*) e aperte *Esc* no meio de um desenho, para ver se ele cancela.
9. **Salvar o recorte.** Clique em *Salvar recorte como arquivo (LAZ)*. Anote o caminho e o número de pontos que a tela mostra. Abra o arquivo salvo no CloudCompare para ver se tem cor.
10. **Mande o `log.txt` do projeto.** A pasta `<projeto>` tem o nome do arquivo da nuvem (sem a extensão) e fica dentro de `C:\Users\<seu usuário>\MangueTLS_projetos`, ou seja, o arquivo é `C:\Users\<seu usuário>\MangueTLS_projetos\<projeto>\log.txt`. A tela do passo 1 mostra a pasta do projeto logo abaixo de "Projeto aberto". Se o programa foi aberto com outra pasta de projetos, o log está nessa pasta. O `log.txt` também tem os tempos de cada etapa. Envie esse arquivo junto com as suas anotações. **Não envie a nuvem.**

## Se a abertura ficar processando

Espere 5 minutos. Se ainda estiver processando, não feche nada: copie o `log.txt` do projeto (caminho no item 10) e mande junto com o tamanho do arquivo, o lugar onde ele está (disco ou Google Drive) e o que a tela mostrava.
