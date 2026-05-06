#!/usr/bin/env python3
"""
RentGest Pro — Zerar Banco de Dados
Apaga todos os registros e reinicia os contadores de ID.
"""
import sqlite3, os, sys

DB_PATH = os.path.join(os.path.dirname(__file__), 'rentgest.db')

TABELAS = [
    'aluguel_receber',
    'cliente_docs',
    'clientes',
    'doc_tipos',
    'contas_contabil',
    'contas_pagar',
    'contas_receber',
    'contrato_aluguel_veiculos',
    'contratos_aluguel',
    'contratos_financiamento',
    'financiamentos',
    'fipe_catalogo',
    'implementos',
    'mov_caixa_banco',
    'parcelas_financiamento',
    'portadores',
    'veiculos',
]

def zerar():
    if not os.path.exists(DB_PATH):
        print(f'❌ Banco não encontrado em: {DB_PATH}')
        print('   Execute python app.py pelo menos uma vez para criar o banco.')
        sys.exit(1)

    print('=' * 55)
    print('  RentGest Pro — ZERAR BANCO DE DADOS')
    print('=' * 55)
    print(f'\nBanco: {DB_PATH}')
    print('\n⚠️  ATENÇÃO: Esta operação apagará TODOS os registros.')
    print('   Clientes, veículos, contratos, parcelas, caixa...')
    print('   Esta ação NÃO pode ser desfeita!\n')

    resp = input('   Digite CONFIRMAR para prosseguir: ').strip()
    if resp != 'CONFIRMAR':
        print('\n❌ Operação cancelada.')
        sys.exit(0)

    print()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Desativar chaves estrangeiras para evitar erros de ordem
    c.execute('PRAGMA foreign_keys = OFF')

    total = 0
    for tabela in TABELAS:
        try:
            c.execute(f'SELECT COUNT(*) as n FROM {tabela}')
            n = c.fetchone()['n']
            c.execute(f'DELETE FROM {tabela}')
            print(f'  ✅ {tabela:<35} {n} registro(s) removido(s)')
            total += n
        except sqlite3.OperationalError as e:
            print(f'  ⚠️  {tabela:<35} ignorada ({e})')

    # Resetar contadores de autoincrement
    c.execute('DELETE FROM sqlite_sequence')
    print(f'\n  ✅ {"Contadores de ID (sqlite_sequence)":<35} resetados')

    c.execute('PRAGMA foreign_keys = ON')
    conn.commit()
    conn.close()

    print()
    print('=' * 55)
    print(f'  ✅ Concluído! {total} registro(s) removido(s).')
    print('     Banco pronto para novo cadastro.')
    print('=' * 55)

if __name__ == '__main__':
    zerar()
