@echo off
title RentGest V3
color 0A

echo.
echo  ============================================
echo   RentGest V3 — Sistema de Gestao de Frota
echo  ============================================
echo.

:: Verifica Python
python --version >nul 2>&1
if errorlevel 1 (
    echo  [ERRO] Python nao encontrado!
    echo  Instale o Python 3.10 ou superior em: https://www.python.org/downloads/
    echo  IMPORTANTE: marque a opcao "Add Python to PATH" durante a instalacao.
    echo.
    pause
    exit /b 1
)

echo  [1/3] Verificando dependencias...
pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo  [ERRO] Falha ao instalar dependencias.
    echo  Tente rodar manualmente: pip install -r requirements.txt
    pause
    exit /b 1
)

echo  [2/3] Iniciando servidor...
echo.
echo  ============================================
echo   Sistema disponivel em:
echo   http://localhost:5000
echo  ============================================
echo.
echo  Pressione Ctrl+C para encerrar o servidor.
echo.

:: Abre o navegador apos 2 segundos
start /b cmd /c "timeout /t 2 >nul && start http://localhost:5000"

:: Inicia o Flask
python app.py

pause
