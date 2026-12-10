@echo off
rem MangueTLS: instala (so na primeira vez) e abre o app. Windows. NAO precisa de administrador.
rem Uso: duplo clique, ou  instalar_e_abrir.bat [--seco] [nuvem]
rem   --seco  so mostra o que faria (Python escolhido, pasta, se precisa instalar), sem instalar nem abrir
rem Variaveis opcionais: MANGUE_AMBIENTE (pasta do ambiente), MANGUE_SEM_NAVEGADOR=1
rem Mensagens sem acento de proposito (code page do console).
setlocal enabledelayedexpansion
chcp 65001 >nul 2>&1

set "AQUI=%~dp0"
for %%I in ("%AQUI%..") do set "RAIZ=%%~fI"
set "REQ=%RAIZ%\requirements.txt"
set "AJUDA=%AQUI%ajuda.py"
if defined MANGUE_AMBIENTE (set "AMB=%MANGUE_AMBIENTE%") else (set "AMB=%LOCALAPPDATA%\MangueTLS")
set "LOG=%AMB%\instalacao.log"
set "PYAMB=%AMB%\venv\Scripts\python.exe"
set "EXTRAS=reportlab>=4.0 Pillow>=10.0 openpyxl>=3.1"
set "SECO=0"
if /i "%~1"=="--seco" (
  set "SECO=1"
  shift
)

rem 1) Procura Python 3.12 ou 3.11 (py -3.12, py -3.11, python)
set "PYCMD="
py -3.12 "%AJUDA%" versao-ok >nul 2>&1
if not errorlevel 1 set "PYCMD=py -3.12"
if defined PYCMD goto achou
py -3.11 "%AJUDA%" versao-ok >nul 2>&1
if not errorlevel 1 set "PYCMD=py -3.11"
if defined PYCMD goto achou
python "%AJUDA%" versao-ok >nul 2>&1
if not errorlevel 1 set "PYCMD=python"
if defined PYCMD goto achou

rem Nenhum serve: se o ambiente ja existe, ele basta
if exist "%PYAMB%" goto achou
echo.
echo ============================================================
echo Nao encontrei o Python 3.11 ou 3.12 neste computador.
echo.
echo Baixe o instalador gratuito em https://www.python.org/downloads/
echo (escolha a versao 3.12) e clique em "Install Now": nao precisa de
echo administrador. Depois de instalar, de duplo clique neste arquivo
echo de novo.
echo ============================================================
echo.
goto erro

:achou
rem 2) Precisa instalar? (ambiente ausente, incompleto ou requirements.txt mudou)
set "PRECISA=1"
if exist "%PYAMB%" (
  "%PYAMB%" "%AJUDA%" precisa "%AMB%" "%REQ%" "%EXTRAS%"
  if errorlevel 1 set "PRECISA=0"
)

if "%SECO%"=="1" (
  echo python=%PYCMD%
  echo ambiente=%AMB%
  echo requirements=%REQ%
  echo precisa_instalar=!PRECISA!
  goto fim
)

if "!PRECISA!"=="0" goto abrir

echo Primeira vez (ou dependencias mudaram): preparando o MangueTLS.
echo Isso baixa pacotes da internet e leva alguns minutos. Nao feche esta janela.
if not exist "%AMB%" mkdir "%AMB%"
if not exist "%AMB%" (
  echo Nao consegui criar a pasta do ambiente: !AMB!
  goto erro
)
echo [%date% %time%] Inicio da instalacao com %PYCMD% >> "%LOG%"
if not exist "%PYAMB%" (
  if exist "%AMB%\venv" rmdir /s /q "%AMB%\venv"
  %PYCMD% -m venv "%AMB%\venv" >> "%LOG%" 2>&1
  if errorlevel 1 (
    echo Nao consegui criar o ambiente Python. Veja o log.
    goto erro
  )
)
if exist "%AMB%\requirements.sha256" del "%AMB%\requirements.sha256"
echo Instalando pacotes principais...
"%PYAMB%" -m pip install --disable-pip-version-check --quiet --upgrade pip >> "%LOG%" 2>&1
"%PYAMB%" -m pip install --disable-pip-version-check -r "%REQ%" >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [%date% %time%] FALHA no pip install -r requirements.txt >> "%LOG%"
  echo.
  echo A instalacao falhou. O motivo mais comum e a internet:
  echo confira a conexao e de duplo clique neste arquivo de novo
  echo (ele continua de onde parou^).
  goto erro
)
echo Instalando pacotes do relatorio (opcional)...
"%PYAMB%" -m pip install --disable-pip-version-check "reportlab>=4.0" "Pillow>=10.0" "openpyxl>=3.1" >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [%date% %time%] AVISO: pacotes opcionais nao instalados >> "%LOG%"
  echo Aviso: relatorio em PDF indisponivel (sem internet?^).
)
"%PYAMB%" "%AJUDA%" marca "%AMB%" "%REQ%" "%EXTRAS%"
if errorlevel 1 (
  echo Nao consegui gravar a marca de instalacao.
  goto erro
)
echo [%date% %time%] Instalacao concluida >> "%LOG%"
echo Instalacao concluida.

:abrir
rem 3) Abre o app
cd /d "%RAIZ%" || (
  echo Nao consegui entrar na pasta do MangueTLS: !RAIZ!
  goto erro
)
set "OPC="
if "%MANGUE_SEM_NAVEGADOR%"=="1" set "OPC=--sem-navegador"
echo Abrindo o MangueTLS no navegador. Para encerrar, feche esta janela.
"%PYAMB%" -m mangue_app %OPC% %*
if errorlevel 1 (
  echo.
  echo O MangueTLS fechou com erro (veja a mensagem acima^).
  goto erro
)
goto fim

:erro
echo.
if exist "%LOG%" echo Detalhes gravados em: %LOG%
if "%SECO%"=="0" pause
endlocal
exit /b 1

:fim
endlocal
exit /b 0
