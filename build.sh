#!/usr/bin/env bash
# ==========================================================================
#  build.sh - Gera dist/unifi-auto-adopt (binário único) no macOS / Linux
#  Autor: Leonardo Vieira de Albuquerque - SIXCORE Treinamentos
#
#  Obs.: o PyInstaller NÃO faz cross-compile. Para gerar o .exe do Windows,
#  use build_exe.bat em uma máquina Windows (ou o workflow do GitHub Actions).
# ==========================================================================
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x venv/bin/python ]; then
    echo "[1/4] Criando ambiente virtual em venv/ ..."
    python3 -m venv venv
else
    echo "[1/4] Ambiente virtual já existe."
fi

echo "[2/4] Instalando dependências..."
venv/bin/python -m pip install --quiet --upgrade pip
venv/bin/python -m pip install --quiet -r requirements-build.txt

echo "[3/4] Limpando builds anteriores..."
rm -rf build dist unifi-auto-adopt.spec

echo "[4/4] Gerando executável..."
venv/bin/python -m PyInstaller \
    --onefile \
    --console \
    --clean \
    --noconfirm \
    --name unifi-auto-adopt \
    --collect-all paramiko \
    --collect-all cryptography \
    --collect-all bcrypt \
    --collect-all nacl \
    unifi_auto_adopt.py

dist/unifi-auto-adopt --version
echo "OK! Executável gerado em: dist/unifi-auto-adopt"
