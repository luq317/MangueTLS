# MangueTLS: guia rápido

O MangueTLS mede as árvores de uma parcela de manguezal a partir da nuvem do laser scanner (TLS): DAP, altura, densidade e área basal. Abre no **navegador**, mas roda só no seu computador. **Seus dados não saem da máquina.**

## Instalar (uma vez)

Baixe na página [Releases](https://github.com/luq317/MangueTLS/releases/latest):

- **Windows:** `MangueTLS-Setup-Windows.exe`. Duplo clique e "Avançar". Se aparecer "O Windows protegeu o seu PC", clique em **Mais informações** e depois em **Executar assim mesmo**.
- **Mac (chip Apple):** `MangueTLS-macOS-AppleSilicon.dmg`. Abra e dê duplo clique em `Abrir_MangueTLS.command`. Se o Mac bloquear, vá em **Ajustes do Sistema > Privacidade e Segurança > Abrir Mesmo Assim**.

Não precisa de Python nem de administrador.

## Usar

1. Abra o MangueTLS pelo atalho (Windows) ou por `~/Applications/Abrir_MangueTLS.command` (Mac). O navegador abre sozinho. **Deixe a janela preta aberta**: fechá-la encerra o programa.
2. **Passo 1:** clique em **Procurar nuvem no computador…** e escolha o arquivo (`.e57`, `.las`, `.laz`, `.xyz`, `.pts` ou `.csv`).
3. Siga os passos na ordem: recortar, solo, árvores (revise cada uma!) e relatório.
4. O relatório (PDF), as tabelas (CSV) e a nuvem rotulada (LAZ) ficam em `MangueTLS_projetos\<nuvem>\exportacao`, na sua pasta de usuário.

Manual completo, com imagens: [docs/MANUAL.md](docs/MANUAL.md). Limitações: [docs/LIMITACOES.md](docs/LIMITACOES.md).

## Se travar

- **A página não abre:** copie o endereço da janela preta (`http://127.0.0.1:…`) para o navegador.
- **A janela de arquivos não aparece:** pode estar atrás do navegador. Ou cole o caminho do arquivo no campo de texto do passo 1.
- **"Faltou memória":** feche outros programas ou use voxel maior (0,03 ou 0,05).
- **Nada resolveu:** envie ao Lucas uma foto da tela e o texto da janela preta, ou abra uma [issue](https://github.com/luq317/MangueTLS/issues). Não envie a nuvem.

## Sem instalador (Linux, Mac Intel ou desenvolvimento)

Com Python 3.11 ou 3.12 instalado, dê duplo clique em `instalar/instalar_e_abrir.bat` (Windows) ou `instalar/instalar_e_abrir.command` (Mac). Na primeira vez ele instala as bibliotecas (precisa de internet); depois só abre. Detalhes em [docs/DESENVOLVIMENTO.md](docs/DESENVOLVIMENTO.md).
