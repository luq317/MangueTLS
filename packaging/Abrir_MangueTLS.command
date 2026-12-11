#!/bin/bash
# MangueTLS no Mac: na primeira vez copia o programa para ~/Applications/MangueTLS (sem administrador),
# tira a marca de "baixado da internet" e abre. Nas vezes seguintes so abre.
# Deixe esta janela aberta enquanto usa o programa; fechar a janela encerra o MangueTLS.
AQUI="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/Applications/MangueTLS"
if [ -d "$AQUI/MangueTLS" ] && [ "$AQUI" != "$(dirname "$DEST")" ]; then
  if ! cmp -s "$AQUI/MangueTLS/VERSAO.txt" "$DEST/VERSAO.txt" 2>/dev/null; then
    echo "Instalando o MangueTLS em $DEST ..."
    mkdir -p "$HOME/Applications"
    rm -rf "$DEST"
    cp -R "$AQUI/MangueTLS" "$DEST" || { echo "Nao consegui copiar o programa."; read -r -p "Enter para fechar"; exit 1; }
    cp "$AQUI/Abrir_MangueTLS.command" "$HOME/Applications/Abrir_MangueTLS.command" 2>/dev/null
  fi
fi
[ -x "$DEST/MangueTLS" ] || DEST="$AQUI/MangueTLS"
xattr -dr com.apple.quarantine "$DEST" 2>/dev/null
xattr -d com.apple.quarantine "$HOME/Applications/Abrir_MangueTLS.command" 2>/dev/null
echo "Abrindo o MangueTLS. O navegador vai abrir sozinho."
echo "Para as proximas vezes: abra ~/Applications/Abrir_MangueTLS.command (ou este mesmo arquivo)."
cd "$DEST" && exec ./MangueTLS "$@"
