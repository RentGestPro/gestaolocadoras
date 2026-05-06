# -*- coding: utf-8 -*-
# ═══════════════════════════════════════════════
# RentGest Pro — routes_financeiro
# Importado pelo app_core.py via register_routes()
# ═══════════════════════════════════════════════
from flask import request, jsonify, send_file
import sqlite3, os
from datetime import date, datetime

# Funções compartilhadas são importadas do core
# from app_core import app, get_db, fetch_close, _cfg_contas, _lancar_razao, _nome_conta

@app.route('/api/contas_contabil', methods=['GET','POST'])
def contas_contabil():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM contas_contabil ORDER BY NConta, IDGrupo, ContaContabil")
        return jsonify(fetch_close(c, conn))
    d = request.json
    c.execute("INSERT INTO contas_contabil (NConta, Conta, IDGrupo, ContaContabil) VALUES (?,?,?,?)",
               (d.get('NConta',''), d.get('Conta',''), d.get('IDGrupo',''), d.get('ContaContabil','')))
    conn.commit(); id_=c.lastrowid; conn.close(); return jsonify({'id':id_,'message':'Conta criada'})

@app.route('/api/contas_contabil/<int:id>', methods=['PUT','DELETE'])
def conta_contabil(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'PUT':
        d = request.json
        c.execute("UPDATE contas_contabil SET NConta=?, Conta=?, IDGrupo=?, ContaContabil=? WHERE ID=?",
                   (d.get('NConta',''), d.get('Conta',''), d.get('IDGrupo',''), d.get('ContaContabil',''), id))
        conn.commit(); conn.close(); return jsonify({'message':'Atualizado'})
    c.execute("DELETE FROM contas_contabil WHERE ID=?", (id,)); conn.commit(); conn.close(); return jsonify({'message':'Removido'})

# ── PORTADORES ────────────────────────────────────────────────────────────────
@app.route('/api/portadores', methods=['GET','POST'])
def portadores():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM portadores ORDER BY Portador")
        return jsonify(fetch_close(c, conn))
    d = request.json
    c.execute("INSERT INTO portadores (Portador,TipoPortador,Banco,NBanco,Agencia,NConta,SaldoAtual) VALUES (?,?,?,?,?,?,?)",
              (d['Portador'], d.get('TipoPortador',''), d.get('Banco',''), d.get('NBanco',''),
               d.get('Agencia',''), d.get('NConta',''), d.get('SaldoAtual',0)))
    conn.commit(); id_=c.lastrowid; conn.close(); return jsonify({'id':id_,'message':'Portador criado'})

@app.route('/api/portadores/<int:id>', methods=['PUT','DELETE'])
def portador(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'PUT':
        d = request.json
        c.execute("UPDATE portadores SET Portador=?,TipoPortador=?,Banco=?,NBanco=?,Agencia=?,NConta=?,SaldoAtual=? WHERE ID=?",
                  (d['Portador'], d.get('TipoPortador',''), d.get('Banco',''), d.get('NBanco',''),
                   d.get('Agencia',''), d.get('NConta',''), d.get('SaldoAtual',0), id))
        conn.commit(); conn.close(); return jsonify({'message':'Atualizado'})
    c.execute("DELETE FROM portadores WHERE ID=?", (id,)); conn.commit(); conn.close(); return jsonify({'message':'Removido'})

# ── SEGMENTOS ─────────────────────────────────────────────────────────────────
@app.route('/api/mov_caixa_banco/<int:id>/conciliar', methods=['PATCH'])
def mov_caixa_banco_conciliar(id):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT Conciliado FROM mov_caixa_banco WHERE ID=?", (id,))
    r = c.fetchone()
    if not r: conn.close(); return jsonify({'error': 'Não encontrado'}), 404
    novo = 0 if r['Conciliado'] else 1
    c.execute("UPDATE mov_caixa_banco SET Conciliado=? WHERE ID=?", (novo, id))
    conn.commit(); conn.close()
    return jsonify({'id': id, 'conciliado': novo})


@app.route('/api/mov_caixa_banco', methods=['GET','POST'])
def mov_caixa_banco():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        portador  = request.args.get('portador','').strip()
        di        = request.args.get('data_ini','').strip()
        df        = request.args.get('data_fim','').strip()
        nl        = request.args.get('nlancamento','').strip()
        desc      = request.args.get('descricao','').strip()
        placa     = request.args.get('placa','').strip()
        sql = """SELECT m.*, p.Portador NomePortador,
                        cc.ContaContabil NomeContaContabil, cc.IDGrupo GrupoContabil,
                        cf.NContrato NContratoRef,
                        v.Placa PlacaVeiculo, v.Modelo ModeloVeiculo
                 FROM mov_caixa_banco m
                 LEFT JOIN portadores p ON m.IdPortador=p.ID
                 LEFT JOIN contas_contabil cc ON m.IdContaContabil=cc.ID
                 LEFT JOIN contratos_financiamento cf
                      ON m.IdContaPagar IS NOT NULL
                      AND cf.ID=(SELECT IDContrato FROM contas_pagar WHERE ID=m.IdContaPagar LIMIT 1)
                 LEFT JOIN veiculos v ON m.IdVeiculo=v.ID
                 WHERE 1=1"""
        params = []
        if portador: sql += " AND m.IdPortador=?"; params.append(portador)
        if di:       sql += " AND m.DataMovimento>=?"; params.append(di)
        if df:       sql += " AND m.DataMovimento<=?"; params.append(df)
        if nl:       sql += " AND m.NLancamento LIKE ?"; params.append(f"%{nl}%")
        if desc:     sql += " AND (m.Descricao LIKE ? OR m.Observacao LIKE ?)"; params += [f"%{desc}%", f"%{desc}%"]
        if placa:    sql += " AND v.Placa LIKE ?"; params.append(f"%{placa}%")
        sql += " ORDER BY m.DataMovimento DESC, m.ID DESC"
        c.execute(sql, params)
        return jsonify(fetch_close(c, conn))
    d = request.json
    c.execute("""INSERT INTO mov_caixa_banco (NLancamento,DataMovimento,Valor,IdPortador,FormaDePgto,
                IdVeiculo,IdCouF,Descricao,IdContaContabil,Observacao,IdUsuario,Tipo,Origem)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (d.get('NLancamento'), d.get('DataMovimento', date.today().isoformat()),
               d.get('Valor',0), d.get('IdPortador'), d.get('FormaDePgto','PIX'),
               d.get('IdVeiculo'), d.get('IdCouF'), d.get('Descricao',''),
               d.get('IdContaContabil'), d.get('Observacao',''), d.get('IdUsuario',''),
               d.get('Tipo','Receita'), d.get('Origem','Manual')))
    id_ = c.lastrowid
    tipo_man  = d.get('Tipo','Receita')
    dc_man    = 'D' if tipo_man == 'Despesa' else 'C'
    dc_cx_man = 'C' if tipo_man == 'Despesa' else 'D'
    nl_man    = d.get('NLancamento','')
    dt_man    = d.get('DataMovimento', date.today().isoformat())
    cc_id_man = d.get('IdContaContabil')
    vlr_man   = float(d.get('Valor',0))
    desc_man  = d.get('Descricao','Lançamento manual')
    razao_man = [
        {'dc':dc_man, 'id_conta':cc_id_man, 'conta_nome':_nome_conta(c,cc_id_man),
         'valor':vlr_man, 'subtipo':tipo_man, 'historico':desc_man},
        {'dc':dc_cx_man, 'id_conta':None, 'conta_nome':'Caixa/Banco',
         'valor':vlr_man, 'subtipo':tipo_man, 'historico':desc_man+' — Caixa/Banco'},
    ]
    _lancar_razao(c, id_, nl_man, dt_man, razao_man, 'Manual',
                  id_veiculo=d.get('IdVeiculo'), id_cliente=d.get('IdCouF'))
    conn.commit(); conn.close(); return jsonify({'id':id_,'message':'Lançamento criado'})

@app.route('/api/mov_caixa_banco/<int:id>', methods=['DELETE'])
def del_mov_caixa(id):
    conn = get_db(); c = conn.cursor()
    c.execute("DELETE FROM mov_caixa_banco WHERE ID=?", (id,)); conn.commit(); conn.close()
    return jsonify({'message':'Removido'})

@app.route('/api/mov_caixa_banco/<int:id>', methods=['GET'])
def get_mov_caixa_by_id(id):
    conn = get_db(); c = conn.cursor()
    c.execute("""SELECT m.*, p.Portador NomePortador,
                    cc.ContaContabil NomeContaContabil, cc.IDGrupo GrupoContabil,
                    cf.NContrato NContratoRef,
                    v.Placa PlacaVeiculo, v.Modelo ModeloVeiculo
                FROM mov_caixa_banco m
                LEFT JOIN portadores p ON m.IdPortador=p.ID
                LEFT JOIN contas_contabil cc ON m.IdContaContabil=cc.ID
                LEFT JOIN contratos_financiamento cf
                    ON m.IdContaPagar IS NOT NULL
                    AND cf.ID=(SELECT IDContrato FROM contas_pagar WHERE ID=m.IdContaPagar LIMIT 1)
                LEFT JOIN veiculos v ON m.IdVeiculo=v.ID
                WHERE m.ID=?""", (id,))
    row = c.fetchone(); conn.close()
    if not row: return jsonify({'error': 'Não encontrado'}), 404
    return jsonify(dict(row))

@app.route('/api/mov_caixa_banco/<int:id>/corrigir_data', methods=['PATCH'])
def corrigir_data_mov(id):
    """Corrige a data de um lançamento e sincroniza tabelas vinculadas."""
    conn = get_db(); c = conn.cursor()
    d = request.json or {}
    nova_data = d.get('data_pagamento', '')
    if not nova_data:
        conn.close(); return jsonify({'error': 'Informe a nova data'}), 400

    # Atualizar mov_caixa_banco
    c.execute("UPDATE mov_caixa_banco SET DataMovimento=? WHERE ID=?", (nova_data, id))

    # Buscar o lançamento para saber a origem e o ID vinculado
    c.execute("SELECT * FROM mov_caixa_banco WHERE ID=?", (id,))
    mov = c.fetchone()
    if mov:
        origem = mov['Origem'] or ''
        # Sincronizar parcelas_financiamento
        if origem == 'Financiamento':
            # Achar todas as parcelas com mesmo NLancamento prefixo PF{id_parc}
            nl = mov['NLancamento'] or ''
            if nl.startswith('PF') and '-' in nl:
                parc_id_str = nl[2:nl.index('-')]
                try:
                    parc_id = int(parc_id_str)
                    c.execute("UPDATE parcelas_financiamento SET Pagamento=? WHERE ID=? AND Situacao='Paga'",
                              (nova_data, parc_id))
                    # Sincronizar contas_pagar vinculada
                    c.execute("UPDATE contas_pagar SET Pagamento=? WHERE IDParcelaFin=? AND Situacao IN ('Paga','Parcial')",
                              (nova_data, parc_id))
                except ValueError: pass
        elif origem == 'Aluguel':
            nl = mov['NLancamento'] or ''
            if nl.startswith('AR') and '-' in nl:
                try:
                    parc_id = int(nl[2:nl.index('-')])
                    c.execute("UPDATE aluguel_receber SET Recebimento=? WHERE ID=? AND Status IN ('Recebido','Parcial')",
                              (nova_data, parc_id))
                except ValueError: pass
        elif origem == 'ContasPagar':
            if mov['IdContaPagar']:
                c.execute("UPDATE contas_pagar SET Pagamento=? WHERE ID=? AND Situacao IN ('Paga','Parcial')",
                          (nova_data, mov['IdContaPagar']))
        elif origem == 'ContasReceber':
            nl = mov['NLancamento'] or ''
            if nl.startswith('CR') and '-' in nl:
                try:
                    cr_id = int(nl[2:nl.index('-')])
                    c.execute("UPDATE contas_receber SET Recebimento=? WHERE ID=? AND Status IN ('Recebido','Parcial')",
                              (nova_data, cr_id))
                except ValueError: pass

    conn.commit(); conn.close()
    return jsonify({'message': f'Data corrigida para {nova_data}'})

@app.route('/api/transferencia', methods=['POST'])
def transferencia():
    conn = get_db(); c = conn.cursor()
    d = request.json; hoje = d.get('data', date.today().isoformat())
    vlr = float(d.get('valor',0))
    p_deb = d.get('portador_debito'); p_cred = d.get('portador_credito')
    desc = d.get('descricao','Transferência entre portadores')
    c.execute("INSERT INTO mov_caixa_banco (NLancamento,DataMovimento,Valor,IdPortador,FormaDePgto,Descricao,Tipo,Origem) VALUES (?,?,?,?,?,?,?,?)",
              (d.get('NLancamento',''), hoje, vlr, p_deb, 'TED', desc, 'Transferencia_Saida','Transferência'))
    c.execute("INSERT INTO mov_caixa_banco (NLancamento,DataMovimento,Valor,IdPortador,FormaDePgto,Descricao,Tipo,Origem) VALUES (?,?,?,?,?,?,?,?)",
              (d.get('NLancamento',''), hoje, vlr, p_cred, 'TED', desc, 'Transferencia_Entrada','Transferência'))
    conn.commit(); conn.close(); return jsonify({'message':'Transferência registrada'})

@app.route('/api/saldo_portadores')
def saldo_portadores():
    conn = get_db(); c = conn.cursor()
    ate      = request.args.get('ate', '')
    portador = request.args.get('portador', '')
    # Build date filter clause
    af  = f"AND m.DataMovimento <= '{ate}'" if ate else ''
    af2 = f"m.DataMovimento <= '{ate}'" if ate else '1=1'
    sql = f"""SELECT p.ID, p.Portador, p.TipoPortador, p.Banco, p.NBanco, p.Agencia, p.NConta,
             COALESCE(SUM(CASE WHEN m.Tipo='Receita' {af} THEN m.Valor ELSE 0 END),0) AS Entradas,
             COALESCE(SUM(CASE WHEN m.Tipo='Despesa' {af} THEN m.Valor ELSE 0 END),0) AS Saidas,
             COALESCE(SUM(CASE WHEN m.Tipo='Transferencia_Entrada' {af} THEN m.Valor ELSE 0 END),0) AS TransfEntrada,
             COALESCE(SUM(CASE WHEN m.Tipo='Transferencia_Saida' {af} THEN m.Valor ELSE 0 END),0) AS TransfSaida,
             COALESCE(SUM(CASE WHEN m.Tipo IN ('Receita','Transferencia_Entrada') {af} THEN m.Valor ELSE 0 END),0) -
             COALESCE(SUM(CASE WHEN m.Tipo IN ('Despesa','Transferencia_Saida') {af} THEN m.Valor ELSE 0 END),0) AS Saldo,
             COUNT(CASE WHEN ({af2}) THEN m.ID ELSE NULL END) AS TotalLancamentos,
             MAX(CASE WHEN ({af2}) THEN m.DataMovimento ELSE NULL END) AS UltimoMovimento
             FROM portadores p
             LEFT JOIN mov_caixa_banco m ON p.ID=m.IdPortador"""
    params = []
    if portador:
        sql += ' WHERE p.ID = ?'
        params.append(portador)
    sql += ' GROUP BY p.ID ORDER BY p.Portador'
    c.execute(sql, params)
    return jsonify(fetch_close(c, conn))

# ── CONTAS A PAGAR ────────────────────────────────────────────────────────────
@app.route('/api/contas_pagar', methods=['GET','POST'])
def contas_pagar():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        sit = request.args.get('situacao',''); vei = request.args.get('veiculo_id','')
        # incluir_fin=1 para buscar também parcelas de financiamento (uso interno)
        incluir_fin = request.args.get('incluir_fin','0')
        sql = """SELECT cp.*, v.Placa, v.Modelo, v.Marca,
                        cf.NContrato
                 FROM contas_pagar cp
                 LEFT JOIN veiculos v ON cp.ID_Veiculo=v.ID
                 LEFT JOIN contratos_financiamento cf ON cp.IDContrato=cf.ID
                 WHERE 1=1"""
        params = []
        if incluir_fin != '1':
            sql += " AND (cp.Origem IS NULL OR cp.Origem != 'Financiamento')"
        if sit: sql += " AND cp.Situacao=?"; params.append(sit)
        if vei: sql += " AND cp.ID_Veiculo=?"; params.append(vei)
        sql += " ORDER BY cp.Vencimento"
        c.execute(sql, params)
        return jsonify(fetch_close(c, conn))
    d = request.json
    c.execute("""INSERT INTO contas_pagar (Descricao,ID_Veiculo,ID_Cliente,Parcela,TotalParcelas,
                Vencimento,Valor,Situacao,Origem,Observacao) VALUES (?,?,?,?,?,?,?,?,?,?)""",
              (d['Descricao'], d.get('ID_Veiculo'), d.get('ID_Cliente'),
               d.get('Parcela',1), d.get('TotalParcelas',1), d.get('Vencimento'),
               d.get('Valor',0), d.get('Situacao','Aberta'), d.get('Origem','Manual'), d.get('Observacao','')))
    conn.commit(); id_=c.lastrowid; conn.close()
    return jsonify({'id':id_,'message':'Conta a pagar criada'})

@app.route('/api/contas_pagar/<int:id>', methods=['PUT','DELETE'])
def conta_pagar(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'PUT':
        d = request.json
        c.execute("""UPDATE contas_pagar SET Descricao=?,Vencimento=?,Valor=?,
                    Situacao=?,Pagamento=?,IdPortador=?,Observacao=? WHERE ID=?""",
                  (d['Descricao'], d.get('Vencimento'), d.get('Valor',0),
                   d.get('Situacao','Aberta'), d.get('Pagamento'), d.get('IdPortador'), d.get('Observacao',''), id))
        conn.commit(); conn.close(); return jsonify({'message':'Atualizado'})
    # Impedir exclusão direta de parcelas de financiamento
    c.execute("SELECT Origem, IDParcelaFin FROM contas_pagar WHERE ID=?", (id,))
    row = c.fetchone()
    if row and row['Origem'] == 'Financiamento':
        conn.close()
        return jsonify({'error': 'Parcelas de financiamento devem ser gerenciadas no módulo Pagamentos de Financiamentos'}), 409
    c.execute("DELETE FROM contas_pagar WHERE ID=?", (id,)); conn.commit(); conn.close()
    return jsonify({'message':'Removido'})

@app.route('/api/contas_pagar/<int:id>/pagar', methods=['POST'])
def pagar_conta(id):
    conn = get_db(); c = conn.cursor()
    d = request.json
    hoje         = date.today().isoformat()
    dt_pgto      = d.get('data_pagamento') or hoje
    portador     = d.get('portador')

    vlr_principal  = float(d.get('valor_principal',  0) or 0)
    vlr_juros      = float(d.get('valor_juros',      0) or 0)   # juros do contrato/financiamento
    vlr_juros_mora = float(d.get('valor_juros_mora', 0) or 0)   # juros de mora/atraso
    vlr_multa_mora = float(d.get('valor_multa_mora', 0) or 0)   # multa de mora/atraso
    vlr_total      = round(vlr_principal + vlr_juros + vlr_juros_mora + vlr_multa_mora, 2)

    # Contas contábeis informadas no lançamento
    cc_princ = d.get('cc_principal')   # ID da conta contábil — principal
    cc_juros = d.get('cc_juros')       # ID da conta contábil — juros contrato (4.1)
    cc_mora  = d.get('cc_mora')        # ID da conta contábil — juros de mora (4.2)
    cc_multa = d.get('cc_multa') or cc_mora  # ID da conta contábil — multa de mora (4.3); fallback para cc_mora
    # Fallback: usa cc_padrao_* salvo pelo usuário quando frontend não enviou
    _cfg_cp = _cfg_contas(c)
    if not cc_princ: cc_princ = _cfg_cp.get('cc_padrao_princ')
    if not cc_juros: cc_juros = _cfg_cp.get('cc_padrao_juros')
    if not cc_mora:  cc_mora  = _cfg_cp.get('cc_padrao_mora')
    if not cc_multa: cc_multa = _cfg_cp.get('cc_padrao_multa') or cc_mora

    # Buscar conta para validar e pegar dados
    c.execute("""SELECT cp.*, v.Placa, v.Modelo
                 FROM contas_pagar cp
                 LEFT JOIN veiculos v ON cp.ID_Veiculo = v.ID
                 WHERE cp.ID=?""", (id,))
    row = c.fetchone()
    if not row:
        conn.close(); return jsonify({'error': 'Conta não encontrada'}), 404

    sit = 'Paga' if vlr_total >= (row['Valor'] * 0.99) else 'Parcial'
    desc_base = row['Descricao'] or f'Conta #{id}'

    # ── Atualizar contas_pagar ────────────────────────────────────────────────
    c.execute("""UPDATE contas_pagar SET
                    Situacao=?, Pagamento=?, ValorPago=?,
                    VlrJurosPago=?, VlrJurosMoraPago=?, VlrMultaMoraPago=?,
                    IdPortador=?,
                    IdContaContabilPrinc=COALESCE(?,IdContaContabilPrinc),
                    IdContaContabilJuros=COALESCE(?,IdContaContabilJuros),
                    IdContaContabilMora=COALESCE(?,IdContaContabilMora)
                 WHERE ID=?""",
              (sit, dt_pgto, vlr_total,
               vlr_juros, vlr_juros_mora, vlr_multa_mora,
               portador,
               cc_princ, cc_juros, cc_mora,
               id))

    # ── Salvar contas contábeis como padrão para próximos pagamentos ─────────
    # Sempre que o usuário selecionar uma conta, ela vira o novo padrão
    _cc_updates = {}
    if cc_princ: _cc_updates['IdCCPadraoPrinc'] = cc_princ
    if cc_juros: _cc_updates['IdCCPadraoJuros'] = cc_juros
    if cc_mora:  _cc_updates['IdCCPadraoMora']  = cc_mora
    if cc_multa: _cc_updates['IdCCPadraoMulta'] = cc_multa
    if _cc_updates:
        set_sql = ', '.join(f'{k}=?' for k in _cc_updates)
        c.execute(f'UPDATE config_empresa SET {set_sql}', list(_cc_updates.values()))

    # ── Sincronizar parcela_financiamento se vinculada ────────────────────────
    if row['IDParcelaFin']:
        c.execute("""UPDATE parcelas_financiamento
                     SET Situacao=?, Pagamento=?, Juros=?
                     WHERE ID=?""",
                  (sit, dt_pgto, vlr_juros, row['IDParcelaFin']))

    # ── Gerar lançamentos separados no Caixa/Banco ────────────────────────────
    from datetime import datetime as dt2
    seq = dt2.now().strftime('%H%M%S')

    _nlanc_seq = [0]
    def nlanc(sufixo=None):
        _nlanc_seq[0] += 1
        return f"CP{id:04d}-{seq}-{_nlanc_seq[0]:02d}"

    lancamentos = []

    # 1. Principal (sempre — mesmo que seja 0, registra se houver origem)
    if vlr_principal > 0:
        lancamentos.append({
            'NLancamento':    nlanc(),
            'DataMovimento':  dt_pgto,
            'Valor':          vlr_principal,
            'IdPortador':     portador,
            'Descricao':      f'{desc_base} — Principal',
            'Tipo':           'Despesa',
            'SubTipo':        'Principal',
            'IdContaContabil': cc_princ,
            'IdContaPagar':   id,
            'Origem':         'ContasPagar',
        })

    # 2. Juros do contrato
    if vlr_juros > 0:
        lancamentos.append({
            'NLancamento':    nlanc(),
            'DataMovimento':  dt_pgto,
            'Valor':          vlr_juros,
            'IdPortador':     portador,
            'Descricao':      f'{desc_base} — Juros',
            'Tipo':           'Despesa',
            'SubTipo':        'Juros',
            'IdContaContabil': cc_juros,
            'IdContaPagar':   id,
            'Origem':         'ContasPagar',
        })

    # 3. Juros de mora
    if vlr_juros_mora > 0:
        lancamentos.append({
            'NLancamento':    nlanc(),
            'DataMovimento':  dt_pgto,
            'Valor':          vlr_juros_mora,
            'IdPortador':     portador,
            'Descricao':      f'{desc_base} — Juros de Mora',
            'Tipo':           'Despesa',
            'SubTipo':        'JurosMora',
            'IdContaContabil': cc_mora,
            'IdContaPagar':   id,
            'Origem':         'ContasPagar',
        })

    # 4. Multa de mora
    if vlr_multa_mora > 0:
        lancamentos.append({
            'NLancamento':    nlanc(),
            'DataMovimento':  dt_pgto,
            'Valor':          vlr_multa_mora,
            'IdPortador':     portador,
            'Descricao':      f'{desc_base} — Multa de Mora',
            'Tipo':           'Despesa',
            'SubTipo':        'MultaMora',
            'IdContaContabil': cc_multa,
            'IdContaPagar':   id,
            'Origem':         'ContasPagar',
        })

    # Se nenhum campo discriminado mas há valor total (lançamento simples)
    if not lancamentos and vlr_total > 0:
        lancamentos.append({
            'NLancamento':    nlanc(),
            'DataMovimento':  dt_pgto,
            'Valor':          vlr_total,
            'IdPortador':     portador,
            'Descricao':      f'{desc_base} — Pagamento',
            'Tipo':           'Despesa',
            'SubTipo':        'Pagamento',
            'IdContaContabil': cc_princ or cc_juros,
            'IdContaPagar':   id,
            'Origem':         'ContasPagar',
        })

    # ── 1 lançamento consolidado no caixa/banco ──────────────────────────────
    id_vei_cp = row['ID_Veiculo'] if row['ID_Veiculo'] else None
    nl_cp_master = f"CP{id:04d}-{seq}-00"
    c.execute("""INSERT INTO mov_caixa_banco
                 (NLancamento, DataMovimento, Valor, IdPortador, Descricao,
                  Tipo, SubTipo, IdContaContabil, IdContaPagar, Origem, IdVeiculo)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
              (nl_cp_master, dt_pgto, vlr_total, portador, desc_base,
               'Despesa', 'Principal', cc_princ, id, 'ContasPagar', id_vei_cp))
    id_mov_cp = c.lastrowid

    # ── Livro Razão ───────────────────────────────────────────────────────────
    cfg_cp = _cfg_contas(c)
    id_cc_djm = cfg_cp.get('desp_multa_jur')  # Despesa de Juros/Multa de Mora

    razao_cp = []
    if vlr_principal > 0:
        razao_cp.append({'dc':'D','id_conta':cc_princ,'conta_nome':_nome_conta(c,cc_princ),
            'valor':vlr_principal,'subtipo':'Principal','historico':desc_base+' — Principal'})
    if vlr_juros > 0:
        razao_cp.append({'dc':'D','id_conta':cc_juros or id_cc_djm,
            'conta_nome':_nome_conta(c,cc_juros or id_cc_djm) or 'Despesa de Juros',
            'valor':vlr_juros,'subtipo':'DespesaJuros','historico':desc_base+' — Juros Contrato'})
    if vlr_juros_mora > 0:
        razao_cp.append({'dc':'D','id_conta':cc_mora or id_cc_djm,
            'conta_nome':_nome_conta(c,cc_mora or id_cc_djm) or 'Despesa de Juros de Mora',
            'valor':vlr_juros_mora,'subtipo':'DespesaJurosMora','historico':desc_base+' — Juros Mora'})
    if vlr_multa_mora > 0:
        razao_cp.append({'dc':'D','id_conta':cc_multa or id_cc_djm,
            'conta_nome':_nome_conta(c,cc_multa or id_cc_djm) or 'Despesa de Multa de Mora',
            'valor':vlr_multa_mora,'subtipo':'DespesaMultaMora','historico':desc_base+' — Multa Mora'})
    if not razao_cp and vlr_total > 0:
        razao_cp.append({'dc':'D','id_conta':cc_princ or cc_juros,'conta_nome':_nome_conta(c,cc_princ or cc_juros),
            'valor':vlr_total,'subtipo':'Pagamento','historico':desc_base+' — Pagamento'})
    razao_cp.append({'dc':'C','id_conta':None,'conta_nome':'Caixa/Banco',
        'valor':vlr_total,'subtipo':'Pagamento','historico':desc_base+' — Saída Caixa'})

    id_cli_cp = row['ID_Cliente'] if row['ID_Cliente'] else None
    id_cont_cp = row['IDContrato'] if row['IDContrato'] else None
    _lancar_razao(c, id_mov_cp, nl_cp_master, dt_pgto, razao_cp,
                  'ContasPagar', id_origem=id, id_veiculo=id_vei_cp, id_cliente=id_cli_cp,
                  id_contrato=id_cont_cp)

    conn.commit(); conn.close()
    return jsonify({
        'message': f'Pagamento registrado',
        'situacao': sit,
        'lancamentos': 1
    })

# ── CONTAS A RECEBER (VEÍCULO) ────────────────────────────────────────────────
@app.route('/api/contas_receber', methods=['GET','POST'])
def contas_receber():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        status = request.args.get('status',''); vei = request.args.get('veiculo_id','')
        q = request.args.get('q','')
        sql = """SELECT cr.*, v.Placa, v.Modelo, cl.Razao NomeCliente
                 FROM contas_receber cr
                 LEFT JOIN veiculos v ON cr.ID_Veiculo=v.ID
                 LEFT JOIN clientes cl ON cr.ID_Cliente=cl.ID WHERE 1=1"""
        params = []
        if status: sql += " AND cr.Status=?"; params.append(status)
        if vei: sql += " AND cr.ID_Veiculo=?"; params.append(vei)
        if q: sql += " AND (cl.Razao LIKE ? OR v.Placa LIKE ? OR cr.Descricao LIKE ?)"; params+=[f'%{q}%']*3
        sql += " ORDER BY cr.Vencimento"
        c.execute(sql, params)
        return jsonify(fetch_close(c, conn))
    d = request.json
    n = int(d.get('TotalParcelas',1))
    vlr_p = round(float(d.get('Valor',0)) / n, 2)
    d0 = d.get('Vencimento') or date.today().isoformat()
    from datetime import datetime as dt2
    d0_date = dt2.strptime(d0, '%Y-%m-%d').date()
    ids = []
    for i in range(n):
        venc = d0_date + timedelta(days=30*i)
        c.execute("""INSERT INTO contas_receber (Descricao,ID_Veiculo,ID_Cliente,Parcela,TotalParcelas,
                    Vencimento,Valor,VlrRecebido,VlrPendente,Status,Origem,Observacao)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (d['Descricao'], d.get('ID_Veiculo'), d.get('ID_Cliente'),
                   i+1, n, str(venc), vlr_p, 0, vlr_p, 'Aberto', d.get('Origem','Manual'), d.get('Observacao','')))
        ids.append(c.lastrowid)
    conn.commit(); conn.close()
    return jsonify({'ids':ids,'message':f'{n} parcela(s) criada(s)'})

@app.route('/api/contas_receber/<int:id>', methods=['PUT','DELETE'])
def conta_receber(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'PUT':
        d = request.json
        c.execute("""UPDATE contas_receber SET Descricao=?,ID_Cliente=?,Vencimento=?,Valor=?,
                    VlrRecebido=?,VlrPendente=?,Status=?,Recebimento=?,IdPortador=?,Observacao=? WHERE ID=?""",
                  (d['Descricao'], d.get('ID_Cliente'), d.get('Vencimento'), d.get('Valor',0),
                   d.get('VlrRecebido',0), d.get('VlrPendente',0), d.get('Status','Aberto'),
                   d.get('Recebimento'), d.get('IdPortador'), d.get('Observacao',''), id))
        conn.commit(); conn.close(); return jsonify({'message':'Atualizado'})
    c.execute("DELETE FROM contas_receber WHERE ID=?", (id,)); conn.commit(); conn.close()
    return jsonify({'message':'Removido'})

@app.route('/api/contas_receber/<int:id>/receber', methods=['POST'])
def receber_conta(id):
    conn = get_db(); c = conn.cursor()
    d = request.json
    portador    = d.get('portador')
    dt_rec      = d.get('data_recebimento') or date.today().isoformat()
    vlr_princ   = float(d.get('valor_principal', 0) or 0)
    vlr_juros   = float(d.get('valor_juros', 0) or 0)
    vlr_multa   = float(d.get('valor_multa', 0) or 0)
    cc_juros    = d.get('cc_juros')    # 4.10 Juros de Mora
    cc_multa_cc = d.get('cc_multa')    # 4.11 Multas de Mora
    if vlr_princ == 0 and vlr_juros == 0 and vlr_multa == 0:
        vlr_princ = float(d.get('valor_pago', 0) or 0)

    c.execute("""SELECT cr.*, cl.Razao NomeCliente
                 FROM contas_receber cr
                 LEFT JOIN clientes cl ON cr.ID_Cliente=cl.ID
                 WHERE cr.ID=?""", (id,))
    row = c.fetchone()
    if not row: conn.close(); return jsonify({'error': 'Conta nao encontrada'}), 404

    valor_orig  = float(row['Valor'] or 0)
    vlr_rec_ant = float(row['VlrRecebido'] or 0)
    vlr_rec_tot = vlr_rec_ant + vlr_princ
    status = 'Recebido' if vlr_rec_tot >= (valor_orig * 0.99) else 'Parcial'

    c.execute("""UPDATE contas_receber
                 SET VlrRecebido=?, VlrPendente=?, Status=?, Recebimento=?, IdPortador=?
                 WHERE ID=?""",
              (vlr_rec_tot, max(0, valor_orig - vlr_rec_tot), status, dt_rec, portador, id))

    import time as _time; hora = _time.strftime('%H%M%S'); seq = [0]
    def next_nl(): seq[0]+=1; return f"CR{id:04d}-{hora}-{seq[0]:02d}"

    desc_base = row['Descricao'] or f'Conta #{id}'
    lancamentos = []
    if vlr_princ > 0:
        lancamentos.append((next_nl(), dt_rec, vlr_princ, portador, desc_base,             'Receita', 'Principal', None))
    if vlr_juros > 0:
        lancamentos.append((next_nl(), dt_rec, vlr_juros, portador, desc_base+' - Juros',  'Receita', 'JurosMora', cc_juros))
    if vlr_multa > 0:
        lancamentos.append((next_nl(), dt_rec, vlr_multa, portador, desc_base+' - Multa',  'Receita', 'MultaMora', cc_multa_cc))

    id_vei_cr  = row['ID_Veiculo'] if row['ID_Veiculo'] else None
    id_cli_cr  = row['ID_Cliente'] if row['ID_Cliente'] else None
    vlr_tot_cr = vlr_princ + vlr_juros + vlr_multa
    hora_cr    = _time.strftime('%H%M%S')
    nl_cr_master = f"CR{id:04d}-{hora_cr}-00"

    # ── 1 lançamento consolidado no caixa/banco ──────────────────────────────
    c.execute("""INSERT INTO mov_caixa_banco
                 (NLancamento,DataMovimento,Valor,IdPortador,Descricao,Tipo,SubTipo,Origem,IdVeiculo)
                 VALUES (?,?,?,?,?,?,?,?,?)""",
              (nl_cr_master, dt_rec, vlr_tot_cr, portador, desc_base,
               'Receita', 'Recebimento', 'ContasReceber', id_vei_cr))
    id_mov_cr = c.lastrowid

    # ── Livro Razão ───────────────────────────────────────────────────────────
    cfg_cr = _cfg_contas(c)
    id_cc_cli_cr  = cfg_cr.get('clientes_div')   # Clientes Diversos (contas a receber avulsas)
    id_cc_rjm_cr  = cfg_cr.get('rec_multa_jur')  # Receita Juros/Multa

    razao_cr = []
    # Débito em Caixa/Banco
    razao_cr.append({'dc':'D','id_conta':None,'conta_nome':'Caixa/Banco',
        'valor':vlr_tot_cr,'subtipo':'Recebimento','historico':desc_base+' — Entrada Caixa'})
    # Crédito baixando Clientes Diversos (título provisionado)
    if vlr_princ > 0:
        razao_cr.append({'dc':'C','id_conta':id_cc_cli_cr,
            'conta_nome':_nome_conta(c,id_cc_cli_cr) or 'Clientes — Contas a Receber',
            'valor':vlr_princ,'subtipo':'BaixaTítulo','historico':desc_base+' — Baixa de Título'})
    # Crédito em Receita de Juros/Multa de Mora (reconhecido no recebimento)
    if vlr_juros > 0:
        razao_cr.append({'dc':'C','id_conta':cc_juros or id_cc_rjm_cr,
            'conta_nome':_nome_conta(c,cc_juros or id_cc_rjm_cr) or 'Receita de Juros de Mora',
            'valor':vlr_juros,'subtipo':'ReceitaJurosMora','historico':desc_base+' — Juros Mora'})
    if vlr_multa > 0:
        razao_cr.append({'dc':'C','id_conta':cc_multa_cc or id_cc_rjm_cr,
            'conta_nome':_nome_conta(c,cc_multa_cc or id_cc_rjm_cr) or 'Receita de Multa de Mora',
            'valor':vlr_multa,'subtipo':'ReceitaMultaMora','historico':desc_base+' — Multa Mora'})

    _lancar_razao(c, id_mov_cr, nl_cr_master, dt_rec, razao_cr,
                  'ContasReceber', id_origem=id, id_veiculo=id_vei_cr, id_cliente=id_cli_cr)

    conn.commit(); conn.close()
    return jsonify({'message': f'Recebimento registrado - {status}'})

@app.route('/api/mov_caixa_banco/conciliar_lote', methods=['PATCH'])
def mov_caixa_banco_conciliar_lote():
    """Concilia ou desconcilia um conjunto de IDs de uma vez."""
    conn = get_db(); c = conn.cursor()
    d = request.get_json(force=True, silent=True) or {}
    ids  = [int(i) for i in d.get('ids', []) if str(i).isdigit()]
    novo = int(bool(d.get('conciliado', 1)))
    if not ids: conn.close(); return jsonify({'error': 'Nenhum ID informado'}), 400
    placeholders = ','.join('?' * len(ids))
    c.execute(f"UPDATE mov_caixa_banco SET Conciliado=? WHERE ID IN ({placeholders})", [novo]+ids)
    conn.commit(); conn.close()
    return jsonify({'ids': ids, 'conciliado': novo, 'total': len(ids)})



# ═══════════════════════════════════════════════════════════════════════════════
# MÓDULO VENDA DE FROTA
# ═══════════════════════════════════════════════════════════════════════════════
