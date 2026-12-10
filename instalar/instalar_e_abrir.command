#!/bin/bash
# MangueTLS: instala (so na primeira vez) e abre o app. Mac. Nao precisa de administrador.
# Uso: duplo clique, ou  ./instalar_e_abrir.command [--seco] [nuvem]
#   --seco  so mostra o que faria (Python escolhido, pasta, se precisa instalar), sem instalar nem abrir
# Variaveis opcionais: MANGUE_AMBIENTE (pasta do ambiente), MANGUE_SEM_NAVEGADOR=1 (nao abre o navegador)

AQUI="$(cd "$(dirname "$0")" && pwd)"
RAIZ="$(cd "$AQUI/.." && pwd)"
REQ="$RAIZ/requirements.txt"
AJUDA="$AQUI/ajuda.py"
AMB="${MANGUE_AMBIENTE:-$HOME/Library/Application Support/MangueTLS}"
LOG="$AMB/instalacao.log"
# Pacotes opcionais (relatorio em PDF e planilha de campo); falha aqui so avisa
EXTRAS="reportlab>=4.0 Pillow>=10.0 openpyxl>=3.1"
SECO=0
if [ "$1" = "--seco" ]; then SECO=1; shift; fi

fim_com_erro() {
  echo
  echo "============================================================"
  echo "$1"
  echo "============================================================"
  [ -f "$LOG" ] && echo "Detalhes gravados em: $LOG"
  echo
  if [ "$SECO" = "0" ]; then read -r -p "Pressione Enter para fechar..." _; fi
  exit 1
}

registra() { mkdir -p "$AMB" 2>/dev/null; echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" >> "$LOG"; }

# 1) Procura um Python 3.12 ou 3.11 (o python3 do sistema, em /usr/bin, e velho demais e e ignorado)
PY=""
for cand in python3.12 python3.11 \
    /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 \
    /usr/local/bin/python3.12 /usr/local/bin/python3.11 \
    /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 \
    python3; do
  p="$(command -v "$cand" 2>/dev/null)" || continue
  [ "$p" = "/usr/bin/python3" ] && continue
  if "$p" "$AJUDA" versao-ok >/dev/null 2>&1; then PY="$p"; break; fi
done

# Se o ambiente ja existe, ele basta: nao exige Python do sistema
PYAMB="$AMB/venv/bin/python"

if [ -z "$PY" ] && [ ! -x "$PYAMB" ]; then
  fim_com_erro "Nao encontrei o Python 3.11 ou 3.12 neste Mac.

Baixe o instalador gratuito em https://www.python.org/downloads/
(escolha a versao 3.12), abra o arquivo baixado e siga os passos.
Nao precisa de administrador na pasta do usuario; se o instalador
pedir a senha do Mac, use a senha da sua conta.
Depois, de duplo clique neste arquivo de novo."
fi

# 2) Precisa instalar? (ambiente ausente, incompleto ou requirements.txt mudou)
PRECISA=1
if [ -x "$PYAMB" ]; then
  if "$PYAMB" "$AJUDA" precisa "$AMB" "$REQ" "$EXTRAS"; then PRECISA=1; else PRECISA=0; fi
fi

if [ "$SECO" = "1" ]; then
  echo "python=${PY:-<nenhum, usa o do ambiente>}"
  echo "ambiente=$AMB"
  echo "requirements=$REQ"
  echo "hash=$("${PY:-python3}" "$AJUDA" hash "$REQ" "$EXTRAS")"
  echo "precisa_instalar=$PRECISA"
  exit 0
fi

if [ "$PRECISA" = "1" ]; then
  echo "Primeira vez (ou dependencias mudaram): preparando o MangueTLS."
  echo "Isso baixa pacotes da internet e leva alguns minutos. Nao feche esta janela."
  mkdir -p "$AMB" || fim_com_erro "Nao consegui criar a pasta $AMB"
  registra "Inicio da instalacao com $PY ($("$PY" --version 2>&1))"
  if [ ! -x "$PYAMB" ]; then
    rm -rf "$AMB/venv"
    "$PY" -m venv "$AMB/venv" >>"$LOG" 2>&1 || fim_com_erro "Nao consegui criar o ambiente Python (veja o log)."
  fi
  rm -f "$AMB/requirements.sha256"
  echo "Instalando pacotes principais..."
  "$PYAMB" -m pip install --disable-pip-version-check --quiet --upgrade pip >>"$LOG" 2>&1
  if ! "$PYAMB" -m pip install --disable-pip-version-check -r "$REQ" >>"$LOG" 2>&1; then
    registra "FALHA no pip install -r requirements.txt"
    fim_com_erro "A instalacao falhou. O motivo mais comum e a internet:
confira a conexao e de duplo clique neste arquivo de novo
(ele continua de onde parou)."
  fi
  echo "Instalando pacotes do relatorio (opcional)..."
  # shellcheck disable=SC2086
  "$PYAMB" -m pip install --disable-pip-version-check $EXTRAS >>"$LOG" 2>&1 \
    || { registra "AVISO: pacotes opcionais nao instalados"; echo "Aviso: relatorio em PDF indisponivel (sem internet?)."; }
  "$PYAMB" "$AJUDA" marca "$AMB" "$REQ" "$EXTRAS" || fim_com_erro "Nao consegui gravar a marca de instalacao."
  registra "Instalacao concluida"
  echo "Instalacao concluida."
fi

# 3) Abre o app
cd "$RAIZ" || fim_com_erro "Nao consegui entrar na pasta $RAIZ"
ARGS=()
[ "${MANGUE_SEM_NAVEGADOR:-0}" = "1" ] && ARGS+=(--sem-navegador)
echo "Abrindo o MangueTLS no navegador. Para encerrar, feche esta janela."
"$PYAMB" -m mangue_app "${ARGS[@]}" "$@"
cod=$?
if [ $cod -ne 0 ]; then fim_com_erro "O MangueTLS fechou com erro (codigo $cod)."; fi
