@echo off
REM ==========================================================================
REM  build_exe.bat - Gera dist\unifi-auto-adopt.exe (arquivo unico)
REM  Autor: Leonardo Vieira de Albuquerque - SIXCORE Treinamentos
REM
REM  Requisito: Python 3.8+ instalado no Windows (com "py" ou "python" no PATH)
REM  Uso: de dois cliques neste arquivo ou rode "build_exe.bat" no cmd.
REM ==========================================================================
setlocal
cd /d "%~dp0"

REM --- Localiza o Python ---------------------------------------------------
REM  Prioridade: variavel PYTHON (ex: set PYTHON=C:\Python312\python.exe),
REM  depois versoes testadas via launcher "py" (3.12, 3.13, 3.11, 3.10).
REM  Versoes muito novas podem ainda nao ser suportadas pelo PyInstaller /
REM  cryptography e gerar um .exe que falha ao importar o paramiko.
if defined PYTHON (set "PY=%PYTHON%" & goto :py_ok)
for %%V in (3.12 3.13 3.11 3.10) do (
    py -%%V -c "pass" >nul 2>&1 && (set "PY=py -%%V" & goto :py_ok)
)
where py >nul 2>&1 && (set "PY=py -3") || (set "PY=python")
:py_ok
echo Usando Python: %PY%
%PY% --version || goto :erro

REM --- Cria o ambiente virtual do projeto (uma unica vez) ------------------
if not exist venv\Scripts\python.exe (
    echo [1/4] Criando ambiente virtual em venv\ ...
    %PY% -m venv venv || goto :erro
) else (
    echo [1/4] Ambiente virtual ja existe.
)

REM --- Instala dependencias + PyInstaller ----------------------------------
echo [2/4] Instalando dependencias...
venv\Scripts\python.exe -m pip install --upgrade pip >nul
venv\Scripts\python.exe -m pip install -r requirements-build.txt || goto :erro

REM --- Limpa builds anteriores ---------------------------------------------
echo [3/4] Limpando builds anteriores...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist unifi-auto-adopt.spec del /q unifi-auto-adopt.spec

REM --- Gera o executavel ---------------------------------------------------
REM  --collect-all garante que modulos carregados dinamicamente pelo paramiko
REM  e suas dependencias (cryptography, bcrypt, PyNaCl) entrem no .exe.
echo [4/4] Gerando executavel...
venv\Scripts\python.exe -m PyInstaller ^
    --onefile ^
    --console ^
    --clean ^
    --noconfirm ^
    --name unifi-auto-adopt ^
    --collect-all paramiko ^
    --collect-all cryptography ^
    --collect-all bcrypt ^
    --collect-all nacl ^
    unifi_auto_adopt.py || goto :erro

REM --- Validacao -----------------------------------------------------------
if not exist dist\unifi-auto-adopt.exe goto :erro
dist\unifi-auto-adopt.exe --version || goto :erro

echo.
echo ==========================================================
echo  OK! Executavel gerado em: dist\unifi-auto-adopt.exe
echo ==========================================================
pause
exit /b 0

:erro
echo.
echo *** ERRO durante o build. Verifique as mensagens acima. ***
pause
exit /b 1
