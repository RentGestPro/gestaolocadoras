# -*- coding: utf-8 -*-
# ═══════════════════════════════════════════════
# RentGest Pro — routes_financiamentos
# Importado pelo app_core.py via register_routes()
# ═══════════════════════════════════════════════
from flask import request, jsonify, send_file
import sqlite3, os
from datetime import date, datetime

# Funções compartilhadas são importadas do core
# from app_core import app, get_db, fetch_close, _cfg_contas, _lancar_razao, _nome_conta

@app.route('/api/financiamentos/modelo_excel', methods=['GET'])
def modelo_excel_financiamento():
    """Gera e retorna a planilha modelo para importação de parcelas."""
    import openpyxl
    from openpyxl.styles import (PatternFill, Font, Alignment, Border, Side,
                                  numbers as xlnumbers)
    from openpyxl.utils import get_column_letter
    from flask import Response
    import io

    wb = openpyxl.Workbook()

    # ── Aba 1: Parcelas ────────────────────────────────────────────────────────
    ws = wb.active
    ws.title = 'Parcelas'

    # Estilos
    cor_titulo   = 'FF1A1A2E'   # azul escuro
    cor_cabec    = 'FF16213E'   # azul médio
    cor_obrig    = 'FFFFE082'   # amarelo — campos obrigatórios
    cor_opcl     = 'FFE8F5E9'   # verde claro — campos opcionais
    cor_exemplo  = 'FFF5F5F5'   # cinza claro — linhas de exemplo
    branco       = 'FFFFFFFF'
    verde_fonte  = 'FF1B5E20'
    azul_fonte   = 'FF0D47A1'
    cinza_fonte  = 'FF616161'

    thin = Side(style='thin', color='FFB0BEC5')
    borda = Border(left=thin, right=thin, top=thin, bottom=thin)

    def cell_style(ws, row, col, value, bold=False, bg=None, font_color='FF000000',
                   align='left', fmt=None, size=10):
        c = ws.cell(row=row, column=col, value=value)
        c.font = Font(name='Arial', bold=bold, color=font_color, size=size)
        c.alignment = Alignment(horizontal=align, vertical='center', wrap_text=True)
        if bg:
            c.fill = PatternFill('solid', fgColor=bg)
        if fmt:
            c.number_format = fmt
        c.border = borda
        return c

    # Linha 1 — Título principal
    ws.merge_cells('A1:G1')
    t = ws.cell(row=1, column=1, value='MODELO DE IMPORTAÇÃO — PARCELAS DE FINANCIAMENTO')
    t.font  = Font(name='Arial', bold=True, color=branco, size=12)
    t.fill  = PatternFill('solid', fgColor=cor_titulo)
    t.alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[1].height = 28

    # Linha 2 — instruções
    ws.merge_cells('A2:G2')
    i2 = ws.cell(row=2, column=1,
        value='Preencha a partir da linha 5. Campos com fundo AMARELO são obrigatórios. '
              'Coluna Placa: preencha apenas em contratos com múltiplos veículos.')
    i2.font      = Font(name='Arial', italic=True, color=cinza_fonte, size=9)
    i2.fill      = PatternFill('solid', fgColor='FFFAFAFA')
    i2.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
    ws.row_dimensions[2].height = 30

    # Linha 3 — legenda
    ws.merge_cells('A3:C3')
    ws.cell(row=3, column=1, value='🟡 Obrigatório').font = Font(name='Arial', bold=True, color='FF827717', size=9)
    ws.cell(row=3, column=1).fill = PatternFill('solid', fgColor=cor_obrig)
    ws.cell(row=3, column=1).alignment = Alignment(horizontal='center', vertical='center')
    ws.merge_cells('D3:G3')
    ws.cell(row=3, column=4, value='🟢 Opcional (calculado automaticamente se omitido)').font = Font(name='Arial', bold=True, color=verde_fonte, size=9)
    ws.cell(row=3, column=4).fill = PatternFill('solid', fgColor=cor_opcl)
    ws.cell(row=3, column=4).alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[3].height = 20

    # Linha 4 — cabeçalhos
    headers = [
        ('Parcela',    cor_obrig, 'FF827717', 'Número ou código (ex: 1, CAR-01, PRINC-01)'),
        ('Vencimento', cor_obrig, 'FF827717', 'Data de vencimento no formato DD/MM/AAAA'),
        ('Principal',  cor_obrig, 'FF827717', 'Valor da amortização/principal (R$)'),
        ('Juros',      cor_obrig, 'FF827717', 'Valor dos juros (R$)'),
        ('Total',      cor_opcl,  verde_fonte, 'Total da parcela (deixe em branco para calcular)'),
        ('Placa',      cor_opcl,  verde_fonte, 'Placa do veículo (apenas para múltiplos veículos)'),
        ('TipoParcela',cor_opcl,  verde_fonte, 'Carencia ou Principal (opcional)'),
    ]
    for col, (hdr, bg, fc, _) in enumerate(headers, 1):
        c = cell_style(ws, 4, col, hdr, bold=True, bg=bg, font_color=fc,
                       align='center', size=10)
        c.border = Border(
            left=Side(style='medium', color='FF78909C'),
            right=Side(style='medium', color='FF78909C'),
            top=Side(style='medium', color='FF78909C'),
            bottom=Side(style='medium', color='FF78909C'))
    ws.row_dimensions[4].height = 22

    # Linhas de exemplo — carência e principal
    exemplos = [
        ('CAR-01', '10/03/2025', 0,         1250.00, 1250.00, 'ABC1234', 'Carencia'),
        ('CAR-02', '10/04/2025', 0,         1250.00, 1250.00, 'ABC1234', 'Carencia'),
        ('01',     '10/05/2025', 5000.00,   1100.00, 6100.00, 'ABC1234', 'Principal'),
        ('02',     '10/06/2025', 5050.00,   1050.00, 6100.00, 'ABC1234', 'Principal'),
        ('03',     '10/07/2025', 5101.00,    999.00, 6100.00, 'ABC1234', 'Principal'),
    ]
    for i, (parc, venc, princ, jur, tot, placa, tipo) in enumerate(exemplos, 5):
        bg_ex = 'FFFFF9C4' if tipo == 'Carencia' else cor_exemplo
        cell_style(ws, i, 1, parc,  bg=bg_ex, font_color='FF37474F', align='center')
        cell_style(ws, i, 2, venc,  bg=bg_ex, font_color='FF37474F', align='center')
        cell_style(ws, i, 3, princ, bg=bg_ex, font_color=azul_fonte, align='right', fmt='#,##0.00')
        cell_style(ws, i, 4, jur,   bg=bg_ex, font_color='FFF57F17', align='right', fmt='#,##0.00')
        cell_style(ws, i, 5, tot,   bg=bg_ex, font_color='FFB71C1C', align='right', fmt='#,##0.00')
        cell_style(ws, i, 6, placa, bg=bg_ex, font_color='FF37474F', align='center')
        cell_style(ws, i, 7, tipo,  bg=bg_ex, font_color='FF37474F', align='center')
        ws.row_dimensions[i].height = 18

    # Larguras de coluna
    for col, width in enumerate([12, 16, 16, 16, 16, 14, 16], 1):
        ws.column_dimensions[get_column_letter(col)].width = width

    # Congelar linha de cabeçalho
    ws.freeze_panes = 'A5'

    # ── Aba 2: Instruções ─────────────────────────────────────────────────────
    ws2 = wb.create_sheet('Instruções')
    instrucoes = [
        ('INSTRUÇÕES DE PREENCHIMENTO', True, cor_titulo, branco, 14),
        ('', False, branco, '000000', 10),
        ('1. PARCELA', True, cor_cabec, branco, 11),
        ('   • Pode ser um número sequencial (1, 2, 3...) ou um código personalizado', False, None, '000000', 10),
        ('   • Para parcelas de carência, use prefixo CAR- (ex: CAR-01, CAR-02)', False, None, '000000', 10),
        ('   • Para amortização normal, use números ou prefixo PRINC-', False, None, '000000', 10),
        ('', False, None, '000000', 10),
        ('2. VENCIMENTO', True, cor_cabec, branco, 11),
        ('   • Formato aceito: DD/MM/AAAA ou AAAA-MM-DD', False, None, '000000', 10),
        ('   • Exemplo: 10/03/2025 ou 2025-03-10', False, None, '000000', 10),
        ('', False, None, '000000', 10),
        ('3. PRINCIPAL, JUROS e TOTAL', True, cor_cabec, branco, 11),
        ('   • Use ponto ou vírgula como separador decimal (ex: 1.250,00 ou 1250.00)', False, None, '000000', 10),
        ('   • Não use símbolo de moeda (R$)', False, None, '000000', 10),
        ('   • O campo TOTAL pode ser omitido — será calculado como Principal + Juros', False, None, '000000', 10),
        ('   • Para carência: Principal = 0, preencha apenas Juros', False, None, '000000', 10),
        ('', False, None, '000000', 10),
        ('4. PLACA (múltiplos veículos)', True, cor_cabec, branco, 11),
        ('   • Preencha apenas quando o contrato financiar MAIS DE UM veículo', False, None, '000000', 10),
        ('   • A placa deve ser exatamente igual ao cadastro do veículo no sistema', False, None, '000000', 10),
        ('   • Se omitida, o rateio será proporcional ao valor de cada veículo', False, None, '000000', 10),
        ('', False, None, '000000', 10),
        ('5. TIPO DE PARCELA', True, cor_cabec, branco, 11),
        ('   • Valores aceitos: Carencia ou Principal', False, None, '000000', 10),
        ('   • Campo opcional — será detectado automaticamente pelo prefixo da Parcela', False, None, '000000', 10),
        ('', False, None, '000000', 10),
        ('DÚVIDAS FREQUENTES', True, 'FF880E4F', branco, 11),
        ('   Q: Posso ter carências e amortizações na mesma planilha?', False, None, '000000', 10),
        ('   A: Sim! Misture na mesma aba. O sistema identifica pelo código da parcela.', False, None, '006400', 10),
        ('   Q: Meu banco exporta em outro formato — posso usar?', False, None, '000000', 10),
        ('   A: Sim. O sistema aceita variações dos nomes de colunas (vencimento/venc/data,', False, None, '006400', 10),
        ('      principal/amortizacao, juros/vlrjuros, placa/veiculo).', False, None, '006400', 10),
    ]
    for i, (txt, bold, bg, fc, sz) in enumerate(instrucoes, 1):
        c = ws2.cell(row=i, column=1, value=txt)
        c.font = Font(name='Arial', bold=bold, color=fc, size=sz)
        if bg:
            c.fill = PatternFill('solid', fgColor=bg)
        c.alignment = Alignment(horizontal='left', vertical='center')
        ws2.row_dimensions[i].height = 20
    ws2.column_dimensions['A'].width = 80

    # Gerar bytes
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    return Response(
        buf.getvalue(),
        headers={
            'Content-Disposition': 'attachment; filename="modelo_parcelas_financiamento.xlsx"',
            'Content-Type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        }
    )


# ── GRUPOS DE VEÍCULOS ────────────────────────────────────────────────────────
@app.route('/api/contratos_financiamento', methods=['GET','POST'])
def contratos_financiamento():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM contratos_financiamento ORDER BY DataOperacao DESC")
        return jsonify(fetch_close(c, conn))
    d = request.json
    c.execute("""INSERT INTO contratos_financiamento (NProposta,NContrato,Banco,DataOperacao,TipoFinanciamento,
                CarenciaMeses,AmortizacaoMeses,Data1Parcela,DataUltimaParcela,JurosEfetivos,
                RemuneracaoCredor,RemuneracaoBNDES,IOF,Indexador,Valor,QtdeItensFin,Observacao,Status,
                IdContaCreditoFin,VlrCreditado,DataCreditoBancario)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (d.get('NProposta'), d.get('NContrato'), d.get('Banco'), d.get('DataOperacao'),
               d.get('TipoFinanciamento'), d.get('CarenciaMeses',0), d.get('AmortizacaoMeses',0),
               d.get('Data1Parcela'), d.get('DataUltimaParcela'), d.get('JurosEfetivos',0),
               d.get('RemuneracaoCredor',0), d.get('RemuneracaoBNDES',0), d.get('IOF',0),
               d.get('Indexador'), d.get('Valor',0), d.get('QtdeItensFin',1), d.get('Observacao',''), d.get('Status','Ativo'),
               d.get('IdContaCreditoFin') or None, float(d.get('VlrCreditado',0) or 0),
               d.get('DataCreditoBancario') or None))
    conn.commit(); id_=c.lastrowid; conn.close(); return jsonify({'id':id_,'message':'Contrato criado'})

@app.route('/api/contratos_financiamento/resumo', methods=['GET'])
def contratos_resumo():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM contratos_financiamento ORDER BY DataOperacao DESC")
    contratos = [dict(r) for r in c.fetchall()]

    for ct in contratos:
        cid = ct['ID']
        # ── Juros provisionados (soma dos juros de todas as parcelas lançadas) ──
        # Usa contas_pagar como fonte (reflete ajustes de juros nas baixas)
        c.execute("""
            SELECT
                COALESCE(SUM(cp.VlrJuros), 0)       AS juros_prov,
                COALESCE(SUM(CASE WHEN cp.Situacao='Paga' THEN cp.VlrPrincipal ELSE 0 END), 0) AS principal_pago,
                COALESCE(SUM(CASE WHEN cp.Situacao='Paga' THEN cp.VlrJurosPago ELSE 0 END), 0) AS juros_pago,
                COALESCE(SUM(CASE WHEN cp.Situacao<>'Paga' THEN cp.VlrPrincipal ELSE 0 END), 0) AS principal_pend,
                COALESCE(SUM(CASE WHEN cp.Situacao<>'Paga' THEN cp.VlrJuros ELSE 0 END), 0)    AS juros_pend
            FROM contas_pagar cp
            WHERE cp.IDContrato=? AND cp.Origem='Financiamento'
        """, (cid,))
        row = c.fetchone()
        if row:
            juros_prov      = row['juros_prov']
            principal_pago  = row['principal_pago']
            juros_pago      = row['juros_pago']
            principal_pend  = row['principal_pend']
            juros_pend      = row['juros_pend']
        else:
            # fallback: calcula direto de parcelas_financiamento (antes da migração para CP)
            c.execute("""
                SELECT
                    COALESCE(SUM(Juros), 0)                                              AS juros_prov,
                    COALESCE(SUM(CASE WHEN Situacao='Paga' THEN VlrPrincipal ELSE 0 END),0) AS principal_pago,
                    COALESCE(SUM(CASE WHEN Situacao='Paga' THEN Juros ELSE 0 END),0)         AS juros_pago,
                    COALESCE(SUM(CASE WHEN Situacao<>'Paga' THEN VlrPrincipal ELSE 0 END),0) AS principal_pend,
                    COALESCE(SUM(CASE WHEN Situacao<>'Paga' THEN Juros ELSE 0 END),0)        AS juros_pend
                FROM parcelas_financiamento WHERE IDContrato=?
            """, (cid,))
            row = c.fetchone()
            juros_prov     = row['juros_prov']     if row else 0
            principal_pago = row['principal_pago'] if row else 0
            juros_pago     = row['juros_pago']     if row else 0
            principal_pend = row['principal_pend'] if row else 0
            juros_pend     = row['juros_pend']     if row else 0

        ct['juros_provisionados'] = round(juros_prov, 2)
        ct['principal_pago']      = round(principal_pago, 2)
        ct['juros_pago']          = round(juros_pago, 2)
        ct['principal_pendente']  = round(principal_pend, 2)
        ct['juros_pendente']      = round(juros_pend, 2)
        ct['total_pendente']      = round(principal_pend + juros_pend, 2)

        # Veículos vinculados
        c.execute("""SELECT COUNT(DISTINCT ID_Veiculo) as n FROM parcelas_financiamento
                     WHERE IDContrato=? AND ID_Veiculo IS NOT NULL""", (cid,))
        vr = c.fetchone()
        ct['qtde_veiculos'] = vr['n'] if vr else 0

    conn.close()
    return jsonify(contratos)

@app.route('/api/contratos_financiamento/<int:id>', methods=['GET','PUT'])
def contrato_financiamento(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM contratos_financiamento WHERE ID=?", (id,)); r=c.fetchone()
        conn.close(); return jsonify(dict(r) if r else {})
    d = request.json
    c.execute("""UPDATE contratos_financiamento SET NProposta=?,NContrato=?,Banco=?,DataOperacao=?,
                TipoFinanciamento=?,CarenciaMeses=?,AmortizacaoMeses=?,Data1Parcela=?,DataUltimaParcela=?,
                JurosEfetivos=?,RemuneracaoCredor=?,RemuneracaoBNDES=?,IOF=?,Indexador=?,Valor=?,
                QtdeItensFin=?,Observacao=?,Status=?,IdContaCreditoFin=?,VlrCreditado=?,
                DataCreditoBancario=? WHERE ID=?""",
              (d.get('NProposta'), d.get('NContrato'), d.get('Banco'), d.get('DataOperacao'),
               d.get('TipoFinanciamento'), d.get('CarenciaMeses',0), d.get('AmortizacaoMeses',0),
               d.get('Data1Parcela'), d.get('DataUltimaParcela'), d.get('JurosEfetivos',0),
               d.get('RemuneracaoCredor',0), d.get('RemuneracaoBNDES',0), d.get('IOF',0),
               d.get('Indexador'), d.get('Valor',0), d.get('QtdeItensFin',1), d.get('Observacao',''), d.get('Status','Ativo'),
               d.get('IdContaCreditoFin') or None, float(d.get('VlrCreditado',0) or 0),
               d.get('DataCreditoBancario') or None, id))
    conn.commit(); conn.close(); return jsonify({'message':'Atualizado'})


@app.route('/api/veiculos/<int:id>/extrato', methods=['GET'])
def extrato_veiculo(id):
    """Conta corrente do veículo: todos débitos e créditos vinculados."""
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM veiculos WHERE ID=?", (id,))
    vei = c.fetchone()
    if not vei:
        conn.close(); return jsonify({'error': 'Veículo não encontrado'}), 404

    lancamentos = []

    # ── 1. Compra do veículo (Caixa/Banco pago) ──────────────────────────────
    rows = c.execute("""
        SELECT m.ID, m.NLancamento, m.DataMovimento, m.Valor, m.Tipo, m.SubTipo,
               m.Descricao, m.Origem
        FROM mov_caixa_banco m
        WHERE m.IdVeiculo = ? AND m.SubTipo IN ('Principal','CompraVeiculo')
          AND m.Tipo = 'Despesa'
        ORDER BY m.DataMovimento
    """, (id,)).fetchall()
    for r in rows:
        lancamentos.append({
            'data': r['DataMovimento'], 'tipo': 'Despesa',
            'categoria': 'Compra do Veículo',
            'descricao': r['Descricao'] or 'Compra',
            'debito': r['Valor'], 'credito': 0,
            'nl': r['NLancamento'], 'origem': r['Origem']
        })

    # ── 2. Crédito do financiamento (entrada do empréstimo por placa) ─────────
    rows = c.execute("""
        SELECT m.ID, m.NLancamento, m.DataMovimento, m.Valor, m.Descricao
        FROM mov_caixa_banco m
        WHERE m.IdVeiculo = ? AND m.SubTipo = 'CreditoFinanciamento'
        ORDER BY m.DataMovimento
    """, (id,)).fetchall()
    for r in rows:
        lancamentos.append({
            'data': r['DataMovimento'], 'tipo': 'Receita',
            'categoria': 'Crédito Financiamento',
            'descricao': r['Descricao'] or 'Crédito BNB/Banco',
            'debito': 0, 'credito': r['Valor'],
            'nl': r['NLancamento'], 'origem': 'Financiamento'
        })

    # ── 3. Parcelas de financiamento pagas ────────────────────────────────────
    rows = c.execute("""
        SELECT m.ID, m.NLancamento, m.DataMovimento, m.Valor, m.Descricao, m.SubTipo
        FROM mov_caixa_banco m
        WHERE m.IdVeiculo = ? AND m.Origem = 'Financiamento' AND m.Tipo = 'Despesa'
          AND m.SubTipo IN ('Principal','Juros','JurosMora','MultaMora')
        ORDER BY m.DataMovimento
    """, (id,)).fetchall()
    for r in rows:
        lancamentos.append({
            'data': r['DataMovimento'], 'tipo': 'Despesa',
            'categoria': f"Parcela Fin. ({r['SubTipo']})",
            'descricao': r['Descricao'] or 'Parcela financiamento',
            'debito': r['Valor'], 'credito': 0,
            'nl': r['NLancamento'], 'origem': 'Financiamento'
        })

    # ── 4. Despesas diversas / manutenções (outros lançamentos vinculados) ────
    rows = c.execute("""
        SELECT m.ID, m.NLancamento, m.DataMovimento, m.Valor, m.Descricao,
               m.Tipo, m.SubTipo, m.Origem
        FROM mov_caixa_banco m
        WHERE m.IdVeiculo = ?
          AND m.SubTipo NOT IN ('Principal','CompraVeiculo','CreditoFinanciamento',
                                 'Juros','JurosMora','MultaMora','Aluguel')
          AND (m.Origem NOT IN ('Financiamento','Compra Veículo') OR m.Origem IS NULL)
        ORDER BY m.DataMovimento
    """, (id,)).fetchall()
    for r in rows:
        lancamentos.append({
            'data': r['DataMovimento'], 'tipo': r['Tipo'],
            'categoria': r['SubTipo'] or r['Origem'] or 'Despesa Diversa',
            'descricao': r['Descricao'] or '',
            'debito': r['Valor'] if r['Tipo'] == 'Despesa' else 0,
            'credito': r['Valor'] if r['Tipo'] == 'Receita' else 0,
            'nl': r['NLancamento'], 'origem': r['Origem'] or ''
        })

    # ── 5. Receitas de aluguel pagas ──────────────────────────────────────────
    rows = c.execute("""
        SELECT m.ID, m.NLancamento, m.DataMovimento, m.Valor, m.Descricao
        FROM mov_caixa_banco m
        WHERE m.IdVeiculo = ? AND m.SubTipo = 'Aluguel' AND m.Tipo = 'Receita'
        ORDER BY m.DataMovimento
    """, (id,)).fetchall()
    for r in rows:
        lancamentos.append({
            'data': r['DataMovimento'], 'tipo': 'Receita',
            'categoria': 'Receita Aluguel',
            'descricao': r['Descricao'] or 'Aluguel',
            'debito': 0, 'credito': r['Valor'],
            'nl': r['NLancamento'], 'origem': 'Aluguel'
        })

    # ── Ordenar por data ──────────────────────────────────────────────────────
    lancamentos.sort(key=lambda x: (x['data'] or ''))

    # ── Calcular saldo acumulado ──────────────────────────────────────────────
    saldo = 0.0
    for lc in lancamentos:
        saldo = round(saldo + lc['credito'] - lc['debito'], 2)
        lc['saldo'] = saldo

    # ── KPIs ──────────────────────────────────────────────────────────────────
    total_credito  = round(sum(l['credito'] for l in lancamentos), 2)
    total_debito   = round(sum(l['debito']  for l in lancamentos), 2)
    total_compra   = round(sum(l['debito'] for l in lancamentos if l['categoria']=='Compra do Veículo'), 2)
    total_parcelas = round(sum(l['debito'] for l in lancamentos if 'Parcela' in l['categoria']), 2)
    total_receita_alug = round(sum(l['credito'] for l in lancamentos if l['categoria']=='Receita Aluguel'), 2)
    total_cred_fin = round(sum(l['credito'] for l in lancamentos if l['categoria']=='Crédito Financiamento'), 2)

    conn.close()
    return jsonify({
        'veiculo': {
            'id': vei['ID'], 'placa': vei['Placa'],
            'modelo': vei['Modelo'], 'marca': vei['Marca'],
            'valor': vei['Valor'], 'valorNF': vei['ValorNF'],
            'status': vei['Status']
        },
        'lancamentos': lancamentos,
        'kpis': {
            'total_credito':      total_credito,
            'total_debito':       total_debito,
            'saldo_final':        round(total_credito - total_debito, 2),
            'custo_compra':       total_compra,
            'parcelas_pagas':     total_parcelas,
            'credito_fin':        total_cred_fin,
            'receita_aluguel':    total_receita_alug,
        }
    })


# ══════════════════════════════════════════════════════════════════════════════
# RELATÓRIO DE FROTA — endpoint unificado
# ══════════════════════════════════════════════════════════════════════════════
@app.route('/api/parcelas_financiamento', methods=['GET'])
def parcelas_financiamento():
    conn = get_db(); c = conn.cursor()
    cf_id   = request.args.get('contrato_id','').strip()
    vei_id  = request.args.get('veiculo_id','').strip()
    sit     = request.args.get('situacao','').strip()
    dt_ini  = request.args.get('dt_ini','').strip()
    dt_fim  = request.args.get('dt_fim','').strip()
    sql = """SELECT pf.*, cf.NContrato, cf.Banco, cf.JurosEfetivos, cf.RemuneracaoCredor,
                    cf.RemuneracaoBNDES, v.Placa, v.Modelo, v.Marca
             FROM parcelas_financiamento pf
             LEFT JOIN contratos_financiamento cf ON pf.IDContrato=cf.ID
             LEFT JOIN veiculos v ON pf.ID_Veiculo=v.ID WHERE 1=1"""
    params = []
    if cf_id:  sql += " AND pf.IDContrato=?";        params.append(cf_id)
    if vei_id: sql += " AND pf.ID_Veiculo=?";        params.append(vei_id)
    if sit == 'Vencida':
        hoje = date.today().isoformat()
        sql += " AND pf.Situacao!='Paga' AND pf.Vencimento<?"; params.append(hoje)
    elif sit:  sql += " AND pf.Situacao=?";           params.append(sit)
    if dt_ini: sql += " AND pf.Vencimento>=?";        params.append(dt_ini)
    if dt_fim: sql += " AND pf.Vencimento<=?";        params.append(dt_fim)
    sql += " ORDER BY pf.Vencimento"
    c.execute(sql, params)
    return jsonify(fetch_close(c, conn))

@app.route('/api/parcelas_financiamento/<int:id>/pagar', methods=['POST'])
def pagar_parcela_fin(id):
    conn = get_db(); c = conn.cursor()
    d = request.json
    portador      = d.get('portador', '')
    dt_pag        = d.get('data_pagamento') or date.today().isoformat()
    vlr_princ     = float(d.get('valor_principal', 0) or 0)
    vlr_juros     = float(d.get('valor_juros', 0) or 0)
    vlr_jmora     = float(d.get('valor_juros_mora', 0) or 0)
    vlr_multa     = float(d.get('valor_multa_mora', 0) or 0)
    cc_principal  = d.get('cc_principal')
    cc_juros      = d.get('cc_juros')
    cc_mora       = d.get('cc_mora')
    cc_multa_cc   = d.get('cc_multa') or d.get('cc_mora')
    # Fallback: usa cc_padrao_* salvo pelo usuário, depois tenta contas por IDGrupo
    _cfg_pag = _cfg_contas(c)
    if not cc_principal:
        cc_principal = _cfg_pag.get('cc_padrao_princ') or _cfg_pag.get('financiamentos') or _cfg_pag.get('clientes_loc')
    if not cc_juros:
        cc_juros = _cfg_pag.get('cc_padrao_juros') or _cfg_pag.get('juros_financiamento') or _cfg_pag.get('desp_multa_jur')
    if not cc_mora:
        cc_mora = _cfg_pag.get('cc_padrao_mora') or _cfg_pag.get('juros_financiamento') or _cfg_pag.get('desp_multa_jur')
    if not cc_multa_cc:
        cc_multa_cc = _cfg_pag.get('cc_padrao_multa') or _cfg_pag.get('desp_multa_jur')
    # Salvar as contas usadas como novo padrão
    _pf_cc_updates = {}
    if cc_principal: _pf_cc_updates['IdCCPadraoPrinc'] = cc_principal
    if cc_juros:     _pf_cc_updates['IdCCPadraoJuros'] = cc_juros
    if cc_mora:      _pf_cc_updates['IdCCPadraoMora']  = cc_mora
    if cc_multa_cc:  _pf_cc_updates['IdCCPadraoMulta'] = cc_multa_cc
    if _pf_cc_updates:
        _set_sql = ', '.join(f'{k}=?' for k in _pf_cc_updates)
        c.execute(f'UPDATE config_empresa SET {_set_sql}', list(_pf_cc_updates.values()))
    vlr_total     = float(d.get('valor_pago', 0) or 0)
    if vlr_total == 0: vlr_total = vlr_princ + vlr_juros + vlr_jmora + vlr_multa

    # Buscar parcela
    c.execute("SELECT * FROM parcelas_financiamento WHERE ID=?", (id,))
    parc = c.fetchone()
    if not parc:
        conn.close(); return jsonify({'error': 'Parcela não encontrada'}), 404

    sit = 'Paga' if vlr_total >= (parc['TotalParcela'] * 0.99) else 'Parcial'

    # Atualizar parcelas_financiamento
    c.execute("""UPDATE parcelas_financiamento
                 SET Situacao=?, Pagamento=?, IdPortador=?,
                     VlrPrincipal=COALESCE(NULLIF(?,0), VlrPrincipal),
                     Juros=COALESCE(NULLIF(?,0), Juros),
                     MultasJurosAtraso=?, IOFAtraso=?,
                     TotalParcela=COALESCE(NULLIF(?,0), TotalParcela)
                 WHERE ID=?""",
              (sit, dt_pag, portador,
               vlr_princ or None, vlr_juros or None,
               vlr_multa, vlr_jmora,
               vlr_total or None, id))

    # Sincronizar contas_pagar vinculada
    c.execute("SELECT ID FROM contas_pagar WHERE IDParcelaFin=? AND Origem='Financiamento'", (id,))
    cp = c.fetchone()
    cp_id = None
    if cp:
        cp_id = cp['ID']
        c.execute("""UPDATE contas_pagar
                     SET Situacao=?, Pagamento=?, IdPortador=?,
                         ValorPago=?, VlrJurosPago=?,
                         VlrJurosMoraPago=?, VlrMultaMoraPago=?,
                         IdContaContabilPrinc=COALESCE(?,IdContaContabilPrinc),
                         IdContaContabilJuros=COALESCE(?,IdContaContabilJuros),
                         IdContaContabilMora=COALESCE(?,IdContaContabilMora)
                     WHERE ID=?""",
                  (sit, dt_pag, portador, vlr_total, vlr_juros,
                   vlr_jmora, vlr_multa,
                   cc_principal, cc_juros, cc_mora, cp_id))

    # Lançar no Caixa/Banco — um lançamento por tipo (igual ao pagar_conta)
    import time as _time
    hora = _time.strftime('%H%M%S')
    seq = [0]
    def next_nl(subtipo):
        seq[0] += 1
        return f"PF{id:04d}-{hora}-{seq[0]:02d}"

    c.execute("SELECT NContrato FROM contratos_financiamento WHERE ID=?", (parc['IDContrato'],))
    cont_row = c.fetchone()
    n_cont = cont_row['NContrato'] if cont_row else ''

    lancamentos = []
    if vlr_princ > 0:
        lancamentos.append((next_nl('Principal'), dt_pag, vlr_princ, portador,
            f"Parcela {parc['Parcela']} — Principal" + (f" [{n_cont}]" if n_cont else ''),
            cc_principal, 'Despesa', cp_id, 'Principal'))
    if vlr_juros > 0:
        lancamentos.append((next_nl('Juros'), dt_pag, vlr_juros, portador,
            f"Parcela {parc['Parcela']} — Juros Contrato" + (f" [{n_cont}]" if n_cont else ''),
            cc_juros, 'Despesa', cp_id, 'Juros'))
    if vlr_jmora > 0:
        lancamentos.append((next_nl('JurosMora'), dt_pag, vlr_jmora, portador,
            f"Parcela {parc['Parcela']} — Juros Mora" + (f" [{n_cont}]" if n_cont else ''),
            cc_mora, 'Despesa', cp_id, 'JurosMora'))
    if vlr_multa > 0:
        lancamentos.append((next_nl('Multa'), dt_pag, vlr_multa, portador,
            f"Parcela {parc['Parcela']} — Multa Mora" + (f" [{n_cont}]" if n_cont else ''),
            cc_multa_cc, 'Despesa', cp_id, 'MultaMora'))

    # ── 1 lançamento consolidado no caixa/banco ──────────────────────────────
    id_vei_pf = parc['ID_Veiculo'] if parc['ID_Veiculo'] else None
    nl_master = f"PF{id:04d}-{hora}-00"
    desc_master = f"Parcela {parc['Parcela']}" + (f" [{n_cont}]" if n_cont else '')
    c.execute("""INSERT INTO mov_caixa_banco
                 (NLancamento,DataMovimento,Valor,IdPortador,FormaDePgto,
                  Descricao,Tipo,Origem,IdContaPagar,SubTipo,IdVeiculo)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
              (nl_master, dt_pag, vlr_total, portador, 'Financiamento',
               desc_master, 'Despesa', 'Financiamento', cp_id, 'Principal', id_vei_pf))
    id_mov = c.lastrowid

    # ── Livro Razão: D/C por componente ──────────────────────────────────────
    razao_entradas = []
    if vlr_princ > 0:
        razao_entradas.append({'dc':'D','id_conta':cc_principal,
            'conta_nome':_nome_conta(c,cc_principal),'valor':vlr_princ,
            'subtipo':'Principal','historico':desc_master+' — Principal'})
    if vlr_juros > 0:
        razao_entradas.append({'dc':'D','id_conta':cc_juros,
            'conta_nome':_nome_conta(c,cc_juros),'valor':vlr_juros,
            'subtipo':'Juros','historico':desc_master+' — Juros Contrato'})
    if vlr_jmora > 0:
        razao_entradas.append({'dc':'D','id_conta':cc_mora,
            'conta_nome':_nome_conta(c,cc_mora),'valor':vlr_jmora,
            'subtipo':'JurosMora','historico':desc_master+' — Juros Mora'})
    if vlr_multa > 0:
        razao_entradas.append({'dc':'D','id_conta':cc_multa_cc,
            'conta_nome':_nome_conta(c,cc_multa_cc),'valor':vlr_multa,
            'subtipo':'MultaMora','historico':desc_master+' — Multa Mora'})
    # Crédito no portador (saída de caixa)
    razao_entradas.append({'dc':'C','id_conta':None,'conta_nome':'Caixa/Banco',
        'valor':vlr_total,'subtipo':'Pagamento','historico':desc_master+' — Saída Caixa'})

    _lancar_razao(c, id_mov, nl_master, dt_pag, razao_entradas,
                  'Financiamento', id_origem=id, id_veiculo=id_vei_pf,
                  id_contrato=parc['IDContrato'], n_contrato=n_cont)

    conn.commit(); conn.close()
    return jsonify({'message': f'Pagamento registrado — {sit}'})

# ── CONTRATOS ALUGUEL ─────────────────────────────────────────────────────────
# Dias por período para geração de parcelas
PERIODO_DIAS = {'Diaria': 1, 'Semanal': 7, 'Quinzenal': 15, 'Mensal': 30}

@app.route('/api/contratos_financiamento/<int:cid>/anexos', methods=['GET'])
def listar_anexos_financiamento(cid):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM anexos_financiamento WHERE ID_Contrato=? ORDER BY DataUpload DESC", (cid,))
    rows = rows_to_list(c); conn.close()
    return jsonify(rows)

@app.route('/api/contratos_financiamento/<int:cid>/anexos', methods=['POST'])
def upload_anexo_financiamento(cid):
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400
    f = request.files['file']
    if not f.filename.lower().endswith('.pdf'):
        return jsonify({'error': 'Apenas arquivos PDF são aceitos'}), 400
    tamanho = 0
    try:
        conteudo = f.read()
        tamanho  = len(conteudo)
        if tamanho > 10 * 1024 * 1024:
            return jsonify({'error': 'Arquivo maior que 10MB'}), 400
        nome_original = f.filename
        nome_arquivo  = f"{cid}_{_uuid.uuid4().hex[:8]}_{nome_original}"
        # Sanitize filename
        import re as _re
        nome_arquivo = _re.sub(r'[^a-zA-Z0-9._-]', '_', nome_arquivo)
        caminho = os.path.join(UPLOAD_FOLDER, nome_arquivo)
        with open(caminho, 'wb') as fout:
            fout.write(conteudo)
    except Exception as e:
        return jsonify({'error': f'Erro ao salvar arquivo: {str(e)}'}), 500
    conn = get_db(); c = conn.cursor()
    c.execute("""INSERT INTO anexos_financiamento
                 (ID_Contrato, NomeOriginal, NomeArquivo, Tamanho)
                 VALUES (?,?,?,?)""",
              (cid, nome_original, nome_arquivo, tamanho))
    conn.commit()
    aid = c.lastrowid; conn.close()
    return jsonify({'id': aid, 'nome': nome_original, 'tamanho': tamanho})

@app.route('/api/contratos_financiamento/anexos/<int:aid>', methods=['DELETE'])
def deletar_anexo_financiamento(aid):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT NomeArquivo FROM anexos_financiamento WHERE ID=?", (aid,))
    row = c.fetchone()
    if not row:
        conn.close(); return jsonify({'error': 'Anexo não encontrado'}), 404
    caminho = os.path.join(UPLOAD_FOLDER, row['NomeArquivo'])
    try:
        if os.path.exists(caminho):
            os.remove(caminho)
    except Exception:
        pass
    c.execute("DELETE FROM anexos_financiamento WHERE ID=?", (aid,))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

@app.route('/api/contratos_financiamento/anexos/<int:aid>/download', methods=['GET'])
def download_anexo_financiamento(aid):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT NomeOriginal, NomeArquivo FROM anexos_financiamento WHERE ID=?", (aid,))
    row = c.fetchone(); conn.close()
    if not row:
        return jsonify({'error': 'Não encontrado'}), 404
    from flask import send_from_directory
    return send_from_directory(UPLOAD_FOLDER, row['NomeArquivo'],
                               as_attachment=False,
                               download_name=row['NomeOriginal'])

