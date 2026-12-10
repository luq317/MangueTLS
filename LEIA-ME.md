# MangueTLS: guia rápido

## O que é
O MangueTLS mede as árvores de uma parcela de manguezal a partir de uma nuvem de pontos do laser scanner (TLS): diâmetro (DAP), altura, densidade e área basal. Você abre a nuvem, recorta a parcela, confere cada árvore e exporta o relatório. O programa abre numa página do **navegador** (Chrome, Edge ou Firefox), mas roda só no seu computador.

> **Seus dados não saem do computador.** O programa não envia nada pela internet. A internet só é usada uma vez, na instalação, para baixar as bibliotecas.

## Como instalar (uma vez)
1. Instale o **Python 3.11 ou 3.12** (gratuito): https://www.python.org/downloads/. Baixe, abra o arquivo e clique em "Install Now". Não precisa de administrador.
2. Dê **duplo clique** no arquivo certo, dentro da pasta `instalar`:
   - **Windows:** `instalar_e_abrir.bat`
   - **Mac:** `instalar_e_abrir.command`
3. Espere. Na primeira vez são alguns minutos (precisa de internet). Quando terminar, o navegador abre sozinho.

Mac: se aparecer "não foi possível abrir porque é de um desenvolvedor não identificado", clique com o botão direito no arquivo, escolha **Abrir** e confirme. Windows: se aparecer "O Windows protegeu o seu PC", clique em **Mais informações** e depois **Executar assim mesmo**.

Nas vezes seguintes, o mesmo duplo clique só abre o programa (poucos segundos). **Deixe a janela preta aberta enquanto trabalha**; fechar a janela encerra o programa.

## Como abrir uma nuvem
1. Na tela inicial, escolha o arquivo da nuvem (`.e57`, `.las`, `.laz`, `.xyz`, `.pts` ou `.csv`).
2. Siga os passos na ordem: recortar a parcela, solo e altura, árvores e DAP, revisão, relatório.
3. Em cada passo, confira o resultado na tela antes de seguir. O botão de desfazer corrige o último erro.

## Onde ficam os projetos
Cada nuvem aberta vira um projeto na pasta **`MangueTLS_projetos`**, dentro da sua pasta de usuário. Ali ficam suas correções e a pasta `exportacao` com o relatório (PDF), as tabelas (CSV) e a nuvem com o número de cada árvore (LAZ). Ao abrir a mesma nuvem de novo, o programa continua de onde você parou. Os arquivos de instalação ficam em `AppData\Local\MangueTLS` (Windows) ou `Library/Application Support/MangueTLS` (Mac).

## Se travar
- **Demora ao abrir a nuvem:** arquivos grandes levam minutos. Espere a barra de progresso.
- **A página não abre sozinha:** copie o endereço que aparece na janela preta (algo como `http://127.0.0.1:8765/`) e cole no navegador.
- **"Python não encontrado":** instale o Python 3.11 ou 3.12 (passo 1) e repita o duplo clique.
- **Instalação falhou:** confira a internet e dê duplo clique de novo; ele continua de onde parou. O registro fica no arquivo `instalacao.log`, na pasta de instalação acima.
- **"Projeto já aberto em outra sessão":** feche a outra aba ou janela do MangueTLS e tente de novo.
- **Nada resolveu:** feche a janela preta, abra de novo e, se persistir, envie o `instalacao.log` e uma foto da tela para o Lucas.
