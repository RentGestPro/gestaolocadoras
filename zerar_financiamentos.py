#!/usr/bin/env python3
"""
RentGest Pro — Zerar Pagamentos de Financiamentos
Apaga parcelas, espelhos em contas_pagar e (opcionalmente) os contratos.
Restaura o status de vínculo de veículos e implementos.
"""
import sqlite3, os, sys

DB_PATH = os.path.join(os.path.dirname(__file__), 'rentgest.db')

# ─────────────────────────────────────────────────────────────────────────────
def contar(c, tabela, where=''):
    sql = f"SELECT COUNT(*) as n FROM {tabela}" + (f" WHERE {where}" if where else "")
    c.execute(sql)
    return c.fetchone()['n']

def linha(label, n, status='ok'):
    icon = '✅' if status == 'ok' else ('⚠️ ' if status == 'warn' else '➡️ ')
    print(f"  {icon} {label:<45} {n:>6} registro(s)")

# ─────────────────────────────────────────────────────────────────────────────
def zerar():
    if not os.path.exists(DB_PATH):
        print(f'\n❌  Banco não encontrado em: {DB_PATH}')
        print('    Execute python app.py pelo menos uma vez para criar o banco.\n')
        sys.exit(1)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # ── Contagens atuais ──────────────────────────────────────────────────────
    n_parcelas   = contar(c, 'parcelas_financiamento')
    n_cp_fin     = contar(c, 'contas_pagar', "Origem='Financiamento'")
    n_contratos  = contar(c, 'contratos_financiamento')
    n_vei_vinc   = contar(c, 'veiculos',    "StatusFin='Vinculado'")
    n_imp_vinc   = contar(c, 'implementos', "StatusFin='Vinculado'")

    print()
    print('=' * 62)
    print('  RentGest Pro — ZERAR PAGAMENTOS DE FINANCIAMENTOS')
    print('=' * 62)
    print()
    print('  Situação atual:')
    linha('Parcelas de financiamento',                n_parcelas,  'info')
    linha('Contas a pagar (origem financiamento)',    n_cp_fin,    'info')
    linha('Contratos de financiamento',               n_contratos, 'info')
    linha('Veículos com status Vinculado',            n_vei_vinc,  'info')
    linha('Implementos com status Vinculado',         n_imp_vinc,  'info')
    print()

    if n_parcelas == 0 and n_cp_fin == 0:
        print('  ℹ️  Não há parcelas ou contas a pagar de financiamento para apagar.\n')
        conn.close(); sys.exit(0)

    # ── Perguntar se apaga também os contratos ────────────────────────────────
    print('  Deseja apagar também os CONTRATOS DE FINANCIAMENTO?')
    print('  (Se não, apenas as parcelas e contas serão removidas)\n')
    resp_cont = input('  Apagar contratos? [s/N]: ').strip().lower()
    apagar_contratos = resp_cont == 's'
    print()

    # ── Confirmação ───────────────────────────────────────────────────────────
    print('  ⚠️  ATENÇÃO: Esta operação NÃO pode ser desfeita!')
    print()
    if apagar_contratos:
        print('  Serão apagados:')
        print(f'    • {n_parcelas} parcela(s) de financiamento')
        print(f'    • {n_cp_fin} lançamento(s) em contas a pagar (origem financiamento)')
        print(f'    • {n_contratos} contrato(s) de financiamento')
        print(f'    • Status de vínculo de {n_vei_vinc} veículo(s) e {n_imp_vinc} implemento(s) resetados')
    else:
        print('  Serão apagados:')
        print(f'    • {n_parcelas} parcela(s) de financiamento')
        print(f'    • {n_cp_fin} lançamento(s) em contas a pagar (origem financiamento)')
        print(f'    • Status de vínculo de {n_vei_vinc} veículo(s) e {n_imp_vinc} implemento(s) resetados')
        print(f'    • Os {n_contratos} contrato(s) serão MANTIDOS')
    print()

    resp = input("  Digite CONFIRMAR para prosseguir: ").strip()
    if resp != 'CONFIRMAR':
        print('\n  ❌ Operação cancelada.\n')
        conn.close(); sys.exit(0)

    print()
    print('  Executando...')
    print()

    c.execute('PRAGMA foreign_keys = OFF')

    # 1. Parcelas de financiamento
    c.execute('DELETE FROM parcelas_financiamento')
    linha('parcelas_financiamento apagada', n_parcelas)

    # 2. Espelhos em contas_pagar
    c.execute("DELETE FROM contas_pagar WHERE Origem='Financiamento'")
    linha('contas_pagar (Financiamento) apagada', n_cp_fin)

    # 3. Contratos (opcional)
    if apagar_contratos:
        c.execute('DELETE FROM contratos_financiamento')
        linha('contratos_financiamento apagada', n_contratos)

    # 4. Resetar vínculo em veículos
    c.execute("""
        UPDATE veiculos
        SET StatusFin = '', IDContrato = NULL
        WHERE StatusFin = 'Vinculado' OR StatusFin = 'Pendente'
    """)
    linha('veículos — StatusFin/IDContrato resetados', c.rowcount)

    # 5. Resetar vínculo em implementos
    c.execute("""
        UPDATE implementos
        SET StatusFin = '', IDContrato = NULL
        WHERE StatusFin = 'Vinculado' OR StatusFin = 'Pendente'
    """)
    linha('implementos — StatusFin/IDContrato resetados', c.rowcount)

    # 6. Resetar autoincrement das tabelas afetadas
    tabelas_reset = ['parcelas_financiamento']
    if apagar_contratos:
        tabelas_reset.append('contratos_financiamento')

    for t in tabelas_reset:
        try:
            c.execute("DELETE FROM sqlite_sequence WHERE name=?", (t,))
        except Exception:
            pass
    linha('Contadores de ID resetados', len(tabelas_reset))

    c.execute('PRAGMA foreign_keys = ON')
    conn.commit()
    conn.close()

    print()
    print('=' * 62)
    if apagar_contratos:
        print('  ✅ Concluído! Parcelas, contas e contratos removidos.')
    else:
        print('  ✅ Concluído! Parcelas e contas removidas.')
        print('     Os contratos de financiamento foram mantidos.')
    print('     Banco pronto para reimportar os financiamentos.')
    print('=' * 62)
    print()

# ─────────────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    zerar()
