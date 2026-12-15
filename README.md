<p align="center"><img src="docs/img/icone.png" width="112" alt="Ícone do MangueTLS"></p>

<h1 align="center">MangueTLS</h1>

Programa para medir as árvores de uma parcela de **manguezal** a partir da nuvem de pontos do laser scanner terrestre (TLS): **DAP, altura, densidade e área basal**. Você abre a nuvem, recorta a parcela, confere cada árvore e exporta o relatório. O programa abre no **navegador**, mas roda só no seu computador: os dados não saem da máquina.

> **Versão de teste (0.4.0b1).** O programa funciona do começo ao fim, mas ainda não substitui a medição manual. Toda árvore precisa ser conferida na tela. Leia as [limitações](docs/LIMITACOES.md) antes de usar os números.

![Tela do MangueTLS com as árvores detectadas](docs/img/manual/08_arvores_detectadas.jpg)

## Baixar e instalar

| Sistema | Arquivo | Como instalar |
|---|---|---|
| **Windows 10 ou 11** | [**MangueTLS-Setup-Windows.exe**](https://github.com/luq317/MangueTLS/releases/latest/download/MangueTLS-Setup-Windows.exe) | Duplo clique e "Avançar". Não precisa de administrador. |
| **Mac com chip Apple (M1 ou mais novo)** | [**MangueTLS-macOS-AppleSilicon.dmg**](https://github.com/luq317/MangueTLS/releases/latest/download/MangueTLS-macOS-AppleSilicon.dmg) | Abra o `.dmg`, copie o conteúdo para Documentos e abra `Abrir_MangueTLS.command`. |

Não é preciso instalar Python nem nada mais. Todas as versões ficam na página [Releases](https://github.com/luq317/MangueTLS/releases).

O passo a passo de instalação, com o que fazer nos avisos de segurança do Windows e do Mac, está no **[Manual](docs/MANUAL.md#1-instalar)**.

## Como usar

O app segue seis passos, na barra do alto da tela:

1. **Abrir** a nuvem (`.e57`, `.las`, `.laz`, `.xyz`, `.pts` ou `.csv`).
2. **Recortar** a parcela (retângulo, polígono, sugestão automática ou cantos de um CSV).
3. **Solo**: calcular o modelo do terreno e a altura de cada ponto acima do chão.
4. **Classes**: em construção (ainda não separa folha, tronco e raiz).
5. **Árvores**: detectar os troncos, medir o DAP e **revisar** cada árvore (remover, adicionar, remedir, marcar espécie e condição).
6. **Relatório**: gerar o PDF, as tabelas CSV e a nuvem LAZ com o número de cada árvore.

O **[Manual com imagens](docs/MANUAL.md)** mostra cada passo.

## Documentação

- [Manual de uso, com imagens](docs/MANUAL.md)
- [Limitações e estado da validação](docs/LIMITACOES.md)
- [Guia rápido em uma página](LEIA-ME.md)
- [Formato da pasta de projeto](mangue_app/FORMATO.md)
- [Para desenvolvedores](docs/DESENVOLVIMENTO.md): rodar pelo código-fonte, testes, linha de comando e como gerar uma versão nova
- Página do projeto: https://luq317.github.io/MangueTLS/

## Problemas e sugestões

Abra uma [issue](https://github.com/luq317/MangueTLS/issues) com o que você fez, o que esperava, o que aconteceu e uma foto da tela. Se a instalação falhou, anexe o texto da janela preta. **Não anexe nuvens nem planilhas de campo**: os dados não podem ficar públicos.

## Dados

Nuvens, planilhas e resultados de campo **não estão** neste repositório e não devem ser enviados para ele. Os dados de Guaratiba (RJ) pertencem ao NEMA/UERJ. As imagens deste manual foram feitas com uma parcela de Guaratiba, mas a nuvem em si não é distribuída.

## Contexto

Desenvolvido num doutorado em Oceanografia (PPGOCN/UERJ), no Núcleo de Estudos em Manguezais (NEMA/UERJ). Os algoritmos de TLS feitos para florestas terrestres falham no mangue por causa das raízes-escora, dos troncos inclinados e com vários fustes, do solo alagado e da oclusão. O MangueTLS automatiza a parte repetitiva e deixa a decisão final com quem conhece a parcela.

## Licença e citação

GPL-3.0-or-later ([LICENSE](LICENSE)). Para citar, veja [CITATION.cff](CITATION.cff).

---

**English summary.** MangueTLS measures DBH, height, stem density and basal area of mangrove plots from terrestrial laser scanning point clouds. It runs locally and opens in the web browser, and every tree can be reviewed and corrected. Installers for Windows and Apple Silicon Macs are on the [Releases](https://github.com/luq317/MangueTLS/releases) page. Test version; see the [limitations](docs/LIMITACOES.md). GPL-3.0-or-later.
