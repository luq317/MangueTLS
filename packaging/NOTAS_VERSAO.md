## MangueTLS 0.3.0 (versão de teste)

Primeira versão com **instaladores**: não precisa instalar Python.

| Sistema | Arquivo |
|---|---|
| Windows 10 ou 11 | `MangueTLS-Setup-Windows.exe` |
| Mac com chip Apple (M1 ou mais novo) | `MangueTLS-macOS-AppleSilicon.dmg` |

**Como instalar e usar:** [Manual com imagens](https://github.com/luq317/MangueTLS/blob/main/docs/MANUAL.md). Na primeira vez, o Windows e o Mac mostram um aviso de segurança porque os instaladores não têm assinatura digital; o manual mostra como seguir.

### Novidades
- App no navegador com seis passos: abrir, recortar, solo, classes (em construção), árvores e relatório. Substitui a janela Qt da versão 0.2.0.
- Botão **Procurar nuvem no computador…**, que abre a janela de arquivos do sistema.
- Revisão das árvores: remover, restaurar, adicionar clicando no tronco, remedir o DAP, espécie, condição e desfazer.
- Relatório em PDF e HTML, tabelas CSV e nuvem LAZ com o número de cada árvore.
- Ícone do programa.

### Corrigido desde a 0.3.0-teste1
- No instalador, abrir uma nuvem falhava com `unrecognized arguments: -m ...`. Corrigido, e o build agora abre uma nuvem com o executável antes de publicar.

### Limitações
Versão de teste: confira todas as árvores na tela. Recall de 68% a 93% e cerca de 1 detecção falsa em cada 3 antes da revisão. Detalhes em [Limitações](https://github.com/luq317/MangueTLS/blob/main/docs/LIMITACOES.md).

Problemas: abra uma [issue](https://github.com/luq317/MangueTLS/issues) com uma foto da tela. Não anexe nuvens nem planilhas.
