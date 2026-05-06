#!/bin/bash

echo ""
echo " ============================================"
echo "  RentGest V3 — Sistema de Gestao de Frota"
echo " ============================================"
echo ""

# Verifica Python
if ! command -v python3 &> /dev/null; then
    echo " [ERRO] Python 3 nao encontrado!"
    echo " Instale com: sudo apt install python3 python3-pip  (Linux)"
    echo "          ou: brew install python  (Mac)"
    exit 1
fi

echo " [1/3] Verificando dependencias..."
pip3 install -r requirements.txt --quiet
if [ $? -ne 0 ]; then
    echo " [ERRO] Falha ao instalar dependencias."
    echo " Tente rodar manualmente: pip3 install -r requirements.txt"
    exit 1
fi

echo " [2/3] Iniciando servidor..."
echo ""
echo " ============================================"
echo "  Sistema disponivel em:"
echo "  http://localhost:5000"
echo " ============================================"
echo ""
echo " Pressione Ctrl+C para encerrar o servidor."
echo ""

# Abre o navegador (Linux ou Mac)
if command -v xdg-open &> /dev/null; then
    (sleep 2 && xdg-open http://localhost:5000) &
elif command -v open &> /dev/null; then
    (sleep 2 && open http://localhost:5000) &
fi

python3 app.py
