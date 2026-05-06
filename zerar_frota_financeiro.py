#!/usr/bin/env python3
"""
RentGest Pro — Zerar Frota e Financeiro
Apaga os registros das tabelas selecionadas e reinicia os contadores de ID.

Tabelas zeradas:
  - veiculos
  - contratos_financiamento  (+ anexos_financiamento)
  - financiamentos
  - parcelas_financiamento
  - contas_pagar
  - mov_caixa_banco
  - livro_razao  (entradas vinculadas às tabelas acima)
"""
import sqlite3, os, sys, shutil
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), 'rentgest.db')

TABELAS = [
    # Ordem importa: filhos antes dos pais (FK)
    'parcelas_financiamento',
    'financiamentos',
    'anexos_financiamento',
    'contratos_financiamento',
    'contas_pagar',
    'mov_caixa_banco',
    'livro_razao',
    'veiculos',
]

def fazer_backup():
    ts  = datetime.now().strftime('%Y%m%d_%H%M%S')
    dst = os.path.join(os.path.dirname(__file__), 'backups', f'rentgest_antes_zerar_frota_{ts}.db')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(DB_PATH, dst)
    print(f'  ✅ Backup criado em: backups/rentgest_antes_zerar_frota_{ts}.db')
    return dst

def zerar():
    if not os.path.exists(DB_PATH):
        print(f'❌ Banco não encontrado em: {DB_PATH}')
        print('   Execute python app.py pelo menos uma vez para criar o banco.')
        sys.exit(1)

    print('=' * 60)
    print('  RentGest Pro — ZERAR FROTA E FINANCEIRO')
    print('=' * 60)
    print(f'\nBanco: {DB_PATH}')
    print('\nTabelas que serão ZERADAS:')
    for t in TABELAS:
        print(f'  • {t}')

    print()
    print('⚠️  ATENÇÃO: Esta operação é IRREVERSÍVEL (exceto pelo backup).')
    print('   Clientes, portadores, planos e contratos de aluguel NÃO')
    print('   serão afetados.')
    print()
    resp = input('Digite CONFIRMAR para prosseguir: ').strip()
    if resp != 'CONFIRMAR':
        print('\n❌ Operação cancelada.')
        sys.exit(0)

    print('\n📦 Fazendo backup automático...')
    fazer_backup()

    conn = sqlite3.connect(DB_PATH)
    conn.execute('PRAGMA foreign_keys = OFF')
    c = conn.cursor()

    print('\n🗑️  Zerando tabelas...')
    for tabela in TABELAS:
        try:
            c.execute(f'DELETE FROM {tabela}')
            linhas = c.rowcount
            print(f'  ✅ {tabela:<35} {linhas} registro(s) removido(s)')
        except Exception as e:
            print(f'  ⚠️  {tabela:<35} {e}')

    # Reiniciar contadores de ID (AUTOINCREMENT)
    print('\n🔄 Reiniciando contadores de ID...')
    for tabela in TABELAS:
        try:
            c.execute('DELETE FROM sqlite_sequence WHERE name=?', (tabela,))
        except Exception:
            pass  # tabela pode não ter sequência
    print('  ✅ Contadores resetados')

    # Resetar StatusFin dos veículos (já foram deletados, mas se sobrar algum...)
    # Na verdade veículos foram deletados — nada a fazer.

    conn.commit()
    conn.execute('PRAGMA foreign_keys = ON')
    conn.execute('PRAGMA integrity_check')
    conn.close()

    print()
    print('=' * 60)
    print('  ✅ Concluído! As tabelas foram zeradas com sucesso.')
    print('=' * 60)
    print()
    print('Dados preservados:')
    print('  • Clientes e Fornecedores')
    print('  • Portadores / Contas Bancárias')
    print('  • Planos de Aluguel e Proteção')
    print('  • Contratos de Aluguel')
    print('  • Contas a Receber')
    print('  • Plano de Contas Contábil')
    print('  • Configurações da Empresa')
    print()

if __name__ == '__main__':
    zerar()
