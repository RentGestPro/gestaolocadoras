# -*- coding: utf-8 -*-
# ═══════════════════════════════════════════════
# RentGest Pro — routes_frota
# Importado pelo app_core.py via register_routes()
# ═══════════════════════════════════════════════
from flask import request, jsonify, send_file
import sqlite3, os
from datetime import date, datetime

# Funções compartilhadas são importadas do core
# from app_core import app, get_db, fetch_close, _cfg_contas, _lancar_razao, _nome_conta

@app.route('/api/grupos_veiculo', methods=['GET','POST'])
def grupos_veiculo():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("""
            SELECT g.*,
                   (SELECT COUNT(*) FROM veiculos       WHERE GrupoVeiculoID=g.ID) AS TotalVeiculos,
                   (SELECT COUNT(*) FROM planos_aluguel WHERE GrupoVeiculoID=g.ID) AS TotalPlanoAlug,
                   (SELECT COUNT(*) FROM planos_protecao WHERE GrupoVeiculoID=g.ID) AS TotalPlanoProt
            FROM grupos_veiculo g ORDER BY g.Nome
        """)
        return jsonify([dict(r) for r in c.fetchall()])
    d = request.json
    nome = (d.get('Nome') or '').strip()
    if not nome:
        conn.close(); return jsonify({'error': 'Nome é obrigatório'}), 400
    try:
        c.execute("INSERT INTO grupos_veiculo (Nome,Descricao,Cor,Ativo) VALUES (?,?,?,?)",
                  (nome, d.get('Descricao',''), d.get('Cor','#00d994'), int(d.get('Ativo',1))))
        conn.commit(); id_ = c.lastrowid; conn.close()
        return jsonify({'id': id_, 'message': 'Grupo criado'})
    except Exception as e:
        conn.close()
        if 'UNIQUE' in str(e):
            return jsonify({'error': f'Grupo "{nome}" já existe'}), 409
        return jsonify({'error': str(e)}), 500

@app.route('/api/grupos_veiculo/<int:id>', methods=['PUT','DELETE'])
def grupo_veiculo_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'DELETE':
        for tbl in ['veiculos','planos_aluguel','planos_protecao']:
            c.execute(f"SELECT COUNT(*) n FROM {tbl} WHERE GrupoVeiculoID=?", (id,))
            if c.fetchone()['n'] > 0:
                conn.close()
                return jsonify({'error': f'Grupo vinculado a registros em {tbl} — não pode ser excluído'}), 409
        c.execute("DELETE FROM grupos_veiculo WHERE ID=?", (id,))
        conn.commit(); conn.close(); return jsonify({'message': 'Removido'})
    d = request.json
    nome = (d.get('Nome') or '').strip()
    if not nome:
        conn.close(); return jsonify({'error': 'Nome é obrigatório'}), 400
    try:
        c.execute("UPDATE grupos_veiculo SET Nome=?,Descricao=?,Cor=?,Ativo=? WHERE ID=?",
                  (nome, d.get('Descricao',''), d.get('Cor','#00d994'), int(d.get('Ativo',1)), id))
        conn.commit(); conn.close(); return jsonify({'message': 'Grupo atualizado'})
    except Exception as e:
        conn.close()
        if 'UNIQUE' in str(e):
            return jsonify({'error': f'Grupo "{nome}" já existe'}), 409
        return jsonify({'error': str(e)}), 500


# ── PLANOS DE ALUGUEL ─────────────────────────────────────────────────────────
@app.route('/api/veiculos', methods=['GET','POST'])
def veiculos():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        q = request.args.get('q',''); status = request.args.get('status','')
        contrato_id = request.args.get('contrato_id','')
        sql = """SELECT v.*, cl.Razao NomeCliente, g.Nome GrupoVeiculoNome, g.Cor GrupoVeiculoCor,
                        COALESCE(ca.DtHrDevolucaoPrev, ca.Vencimento) DtHrDevolucaoPrev,
                        ca.NContratoAluguel ContratoAtivo,
                        COALESCE(
                            km_last.UltimoKm,
                            NULLIF(v.KmAtual, 0)
                        ) AS UltimoKmRegistrado,
                        km_last.FonteKm
                 FROM veiculos v
                 LEFT JOIN clientes cl ON v.IdClienteLocacao=cl.ID
                 LEFT JOIN grupos_veiculo g ON v.GrupoVeiculoID=g.ID
                 LEFT JOIN (
                     SELECT cav.ID_Veiculo,
                            ca2.DtHrDevolucaoPrev, ca2.Vencimento, ca2.NContratoAluguel
                     FROM contrato_aluguel_veiculos cav
                     JOIN contratos_aluguel ca2 ON ca2.ID = cav.ID_Contrato
                     WHERE ca2.Status = 'Ativo'
                       AND ca2.ID = (
                           SELECT MAX(ca3.ID)
                           FROM contrato_aluguel_veiculos cav3
                           JOIN contratos_aluguel ca3 ON ca3.ID = cav3.ID_Contrato
                           WHERE cav3.ID_Veiculo = cav.ID_Veiculo AND ca3.Status = 'Ativo'
                       )
                 ) ca ON ca.ID_Veiculo = v.ID
                 LEFT JOIN (
                     SELECT cav4.ID_Veiculo,
                            CASE
                                WHEN cav4.KmDevolucao > 0 THEN cav4.KmDevolucao
                                WHEN cav4.KmEntrega   > 0 THEN cav4.KmEntrega
                            END AS UltimoKm,
                            CASE
                                WHEN cav4.KmDevolucao > 0 THEN 'Devolução'
                                WHEN cav4.KmEntrega   > 0 THEN 'Entrega'
                            END AS FonteKm
                     FROM contrato_aluguel_veiculos cav4
                     WHERE cav4.ID = (
                         SELECT MAX(cav5.ID)
                         FROM contrato_aluguel_veiculos cav5
                         WHERE cav5.ID_Veiculo = cav4.ID_Veiculo
                           AND (cav5.KmDevolucao > 0 OR cav5.KmEntrega > 0)
                     )
                 ) km_last ON km_last.ID_Veiculo = v.ID
                 WHERE 1=1"""
        params = []
        if q: sql += " AND (v.Placa LIKE ? OR v.Modelo LIKE ? OR v.Marca LIKE ? OR v.TipoVeiculo LIKE ?)"; params+=[f'%{q}%']*4
        if status: sql += " AND v.Status=?"; params.append(status)
        if contrato_id: sql += " AND v.IDContrato=?"; params.append(int(contrato_id))
        sql += " ORDER BY v.Placa"
        c.execute(sql, params)
        return jsonify(fetch_close(c, conn))
    d = request.json
    from datetime import datetime as dt2
    chassis = (d.get('Chassis') or '').strip() or None
    # Checar chassis duplicado
    if chassis:
        c.execute("SELECT ID FROM veiculos WHERE Chassis=?", (chassis,))
        if c.fetchone():
            conn.close(); return jsonify({'error': f'Chassi {chassis} já cadastrado!'}), 400
    vlr_nf      = float(d.get('ValorNF',0) or 0)
    vlr_desc    = float(d.get('VlrDesconto',0) or 0)
    vlr_liquido = float(d.get('Valor',0) or 0)   # campo "Valor Líquido (R$)" da tela
    c.execute("""INSERT INTO veiculos (Placa,Descricao,Modelo,Marca,TipoVeiculo,AnoFab,AnoModelo,
                Chassis,Cor,Renavan,Combustivel,CapCargaTon,NF,DataFaturamento,DataChegada,
                Valor,ValorNF,VlrDesconto,DescontoModalidade,CodgoFIPE,Status,CategoriaFIPE,CondicaoPagamento,NumeroParcelas,
                DataPrimeiraParcela,FornecedorCNPJ,FornecedorRazao,Segmento,SegmentoID,CapCaixas,KmAtual,GrupoVeiculoID)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              ((d.get('Placa') or '').strip() or None, d.get('Descricao',''), d.get('Modelo',''), d.get('Marca',''),
               d.get('TipoVeiculo',''), d.get('AnoFab'), d.get('AnoModelo'), chassis,
               d.get('Cor',''), d.get('Renavan',''), d.get('Combustivel',''), d.get('CapCargaTon'),
               d.get('NF',''), d.get('DataFaturamento'), d.get('DataChegada'), vlr_liquido,
               vlr_nf, vlr_desc, d.get('DescontoModalidade','liquido'),
               d.get('CodgoFIPE',''), d.get('Status','Disponivel'),
               d.get('CategoriaFIPE',''), d.get('CondicaoPagamento',''),
               d.get('NumeroParcelas',1), d.get('DataPrimeiraParcela'),
               d.get('FornecedorCNPJ',''), d.get('FornecedorRazao',''),
               d.get('Segmento',''), d.get('SegmentoID'), d.get('CapCaixas',0) or 0,
               float(d.get('KmAtual',0) or 0),
               d.get('GrupoVeiculoID') or None))
    conn.commit(); id_=c.lastrowid
    cond = d.get('CondicaoPagamento','')
    gerou_pagar = False
    desc_modalidade = d.get('DescontoModalidade','liquido')
    if cond in ('A Vista','Parcelado') and vlr_liquido > 0:
        n = int(d.get('NumeroParcelas',1)) if cond == 'Parcelado' else 1
        if n < 1: n = 1
        vlr_p = round(vlr_liquido / n, 2)
        d0 = d.get('DataPrimeiraParcela') or date.today().isoformat()
        try:
            d0_date = dt2.strptime(d0[:10], '%Y-%m-%d').date()
        except Exception:
            d0_date = date.today()
        placa_id = d.get('Placa','') or str(id_)
        for i in range(n):
            venc = d0_date + timedelta(days=30*i)
            c.execute("""INSERT INTO contas_pagar (Descricao,ID_Veiculo,Parcela,TotalParcelas,
                        Vencimento,Valor,Situacao,Origem)
                        VALUES (?,?,?,?,?,?,?,?)""",
                      (f"Compra veículo {placa_id} - {d.get('Modelo','?')}", id_,
                       i+1, n, str(venc), vlr_p, 'Aberta', 'Compra Veículo'))
        gerou_pagar = True
    # ── Livro Razão — Compra do Veículo ─────────────────────────────────────
    # Correção 1: usa vlr_nf se disponível, senão vlr_liquido como referência
    _vlr_ref_compra = vlr_nf if vlr_nf > 0 else vlr_liquido
    if _vlr_ref_compra > 0:
        dt_compra    = parse_br_date(d.get('DataFaturamento','')) or date.today().isoformat()
        placa_label  = (d.get('Placa') or '').strip() or str(id_)
        modelo_label = d.get('Modelo','?')
        desc_compra  = f"Compra veículo {placa_label} - {modelo_label} NF {d.get('NF','s/n')}"

        cfg_cc = _cfg_contas(c)

        nl_compra = f"CPV{id_:04d}"
        # Proteção: não lançar se já existe NLancamento CPV para este veículo
        c.execute("SELECT ID FROM livro_razao WHERE NLancamento=? LIMIT 1", (nl_compra,))
        if not c.fetchone():
            # Usar _lancar_razao_compra_veiculo com contas corretas (NBC TG 27)
            _lancar_razao_compra_veiculo(
                c, id_, placa_label, modelo_label, d.get('NF',''),
                dt_compra, _vlr_ref_compra, vlr_desc,
                vlr_liquido if vlr_liquido > 0 else _vlr_ref_compra,
                cond=cond, desc_modalidade=desc_modalidade
            )

        if vlr_desc > 0:
            if desc_modalidade == 'receber':
                # ── Modalidade A: provisiona Contas a Receber ─────────────────
                id_cli_forn = None
                forn_cnpj = d.get('FornecedorCNPJ','').strip()
                if forn_cnpj:
                    c.execute("SELECT ID FROM clientes WHERE REPLACE(REPLACE(CNPJouCPF,'.',''),'/','') LIKE ?",
                               (f"%{forn_cnpj.replace('.','').replace('/','').replace('-','')}%",))
                    row_forn = c.fetchone()
                    if row_forn: id_cli_forn = row_forn['ID']
                c.execute("""INSERT INTO contas_receber
                              (Descricao,ID_Cliente,ID_Veiculo,Parcela,TotalParcelas,
                               Vencimento,Valor,VlrRecebido,VlrPendente,Status,Origem)
                              VALUES (?,?,?,1,1,?,?,0,?,'Aberta','Desconto Fornecedor')""",
                          (f"Desconto s/ compra veículo {placa_label} - {modelo_label}",
                           id_cli_forn, id_, dt_compra, vlr_desc, vlr_desc))

            else:
                # ── Modalidade B: desconto reconhecido imediatamente ──────────
                # D Fornecedores a Pagar / C Descontos Obtidos na Compra
                id_desc_obtido = cfg_cc.get('rec_multa_jur')
                id_fornec_cc   = cfg_cc.get('clientes_loc')  # Fornecedores a Pagar
                entradas_baixa = [
                    {'dc':'D','id_conta':id_fornec_cc,
                     'conta_nome':_nome_conta(c,id_fornec_cc) or 'Fornecedores a Pagar',
                     'valor':vlr_desc,'subtipo':'BaixaDesconto',
                     'historico':desc_compra+' — baixa desconto obtido'},
                    {'dc':'C','id_conta':id_desc_obtido,
                     'conta_nome':_nome_conta(c,id_desc_obtido) or 'Descontos Obtidos na Compra',
                     'valor':vlr_desc,'subtipo':'DescontoObtido',
                     'historico':desc_compra+f' — desconto obtido R$ {vlr_desc:.2f}'},
                ]
                nl_baixa = f"DSC{id_:04d}"
                _lancar_razao(c, None, nl_baixa, dt_compra, entradas_baixa,
                              'Compra', id_veiculo=id_, n_contrato=placa_label)

    conn.commit()
    conn.close()
    # Se financiado, marcar como pendente de contrato
    if cond == 'Financiado':
        c2 = conn2 = get_db(); c2 = conn2.cursor()
        c2.execute("UPDATE veiculos SET StatusFin='Pendente' WHERE ID=?", (id_,))
        conn2.commit(); conn2.close()
    return jsonify({'id': id_, 'message': 'Veículo criado', 'gerou_pagar': gerou_pagar,
                    'vai_financiamento': cond == 'Financiado'})

@app.route('/api/veiculos/<int:id>', methods=['GET','PUT','DELETE'])
def veiculo(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT v.*, cl.Razao NomeCliente FROM veiculos v LEFT JOIN clientes cl ON v.IdClienteLocacao=cl.ID WHERE v.ID=?", (id,))
        r=c.fetchone(); conn.close(); return jsonify(dict(r) if r else {})
    if request.method == 'PUT':
        d = request.json
        vlr_nf_u    = float(d.get('ValorNF',0) or 0)
        vlr_desc_u  = float(d.get('VlrDesconto',0) or 0)
        vlr_liq_u   = float(d.get('Valor',0) or 0)   # campo "Valor Líquido (R$)" da tela
        c.execute("""UPDATE veiculos SET Placa=?,Descricao=?,Modelo=?,Marca=?,TipoVeiculo=?,AnoFab=?,AnoModelo=?,
                    Chassis=?,Cor=?,Renavan=?,Combustivel=?,CapCargaTon=?,NF=?,DataFaturamento=?,DataChegada=?,
                    Valor=?,ValorNF=?,VlrDesconto=?,DescontoModalidade=?,CodgoFIPE=?,Status=?,CategoriaFIPE=?,CondicaoPagamento=?,
                    NumeroParcelas=?,DataPrimeiraParcela=?,FornecedorCNPJ=?,FornecedorRazao=?,
                    Segmento=?,SegmentoID=?,CapCaixas=?,GrupoVeiculoID=? WHERE ID=?""",
                  (d.get('Placa'), d.get('Descricao',''), d.get('Modelo',''), d.get('Marca',''),
                   d.get('TipoVeiculo',''), d.get('AnoFab'), d.get('AnoModelo'), d.get('Chassis',''),
                   d.get('Cor',''), d.get('Renavan',''), d.get('Combustivel',''), d.get('CapCargaTon'),
                   d.get('NF',''), d.get('DataFaturamento'), d.get('DataChegada'), vlr_liq_u,
                   vlr_nf_u, vlr_desc_u, d.get('DescontoModalidade','liquido'),
                   d.get('CodgoFIPE',''), d.get('Status','Disponivel'),
                   d.get('CategoriaFIPE',''), d.get('CondicaoPagamento',''),
                   d.get('NumeroParcelas',1), d.get('DataPrimeiraParcela'),
                   d.get('FornecedorCNPJ',''), d.get('FornecedorRazao',''),
                   d.get('Segmento',''), d.get('SegmentoID'), d.get('CapCaixas',0) or 0, d.get('GrupoVeiculoID') or None, id))
        conn.commit()
        # ── Recalcular contas_pagar se valor ou condição mudou ──────────────────
        cond  = d.get('CondicaoPagamento','')
        valor = float(d.get('Valor',0) or 0)
        n_parc = int(d.get('NumeroParcelas',1) or 1) if cond == 'Parcelado' else 1
        d0_str = d.get('DataPrimeiraParcela') or date.today().isoformat()
        from datetime import datetime as dt2
        d0_date = dt2.strptime(d0_str, '%Y-%m-%d').date()
        placa_label = (d.get('Placa') or '').strip() or str(id)
        modelo_label = d.get('Modelo','?')

        if cond in ('A Vista', 'Parcelado') and vlr_liq_u > 0:
            c.execute("""DELETE FROM contas_pagar
                         WHERE ID_Veiculo=? AND Origem='Compra Veículo' AND Situacao='Aberta'""", (id,))
            if n_parc < 1: n_parc = 1
            vlr_p = round(vlr_liq_u / n_parc, 2)
            for i in range(n_parc):
                venc = d0_date + timedelta(days=30*i)
                c.execute("""INSERT INTO contas_pagar
                    (Descricao, ID_Veiculo, Parcela, TotalParcelas, Vencimento, Valor, Situacao, Origem)
                    VALUES (?,?,?,?,?,?,?,?)""",
                    (f"Compra veículo {placa_label} - {modelo_label}",
                     id, i+1, n_parc, str(venc), vlr_p, 'Aberta', 'Compra Veículo'))
        conn.commit(); conn.close()
        return jsonify({'message': 'Atualizado', 'gerou_pagar': cond in ('A Vista','Parcelado')})
    c.execute("DELETE FROM veiculos WHERE ID=?", (id,)); conn.commit(); conn.close(); return jsonify({'message':'Removido'})

# ── VEÍCULOS PENDENTES FINANCIAMENTO ────────────────────────────────────────
@app.route('/api/veiculos/pendentes_fin', methods=['GET'])
def veiculos_pendentes_fin():
    conn = get_db(); c = conn.cursor()
    c.execute("""SELECT v.*, cl.Razao NomeCliente
                 FROM veiculos v
                 LEFT JOIN clientes cl ON v.IdClienteLocacao=cl.ID
                 WHERE v.CondicaoPagamento='Financiado'
                   AND (v.StatusFin IS NULL OR v.StatusFin='Pendente' OR v.StatusFin='')
                 ORDER BY v.ID DESC""")
    return jsonify(fetch_close(c, conn))

@app.route('/api/veiculos/<int:id>/marcar_vinculado', methods=['POST'])
def marcar_veiculo_vinculado(id):
    conn = get_db(); c = conn.cursor()
    d = request.json or {}
    cont_id = d.get('IDContrato')
    c.execute("UPDATE veiculos SET StatusFin='Vinculado', IDContrato=? WHERE ID=?", (cont_id, id))
    conn.commit(); conn.close()
    return jsonify({'message': 'Veículo vinculado ao contrato'})

@app.route('/api/implementos/<int:id>/marcar_vinculado', methods=['POST'])
def marcar_implemento_vinculado(id):
    conn = get_db(); c = conn.cursor()
    d = request.json or {}
    cont_id = d.get('IDContrato')
    c.execute("UPDATE implementos SET StatusFin='Vinculado', IDContrato=? WHERE ID=?", (cont_id, id))
    conn.commit(); conn.close()
    return jsonify({'message': 'Implemento vinculado ao contrato'})

# ── IMPLEMENTOS ────────────────────────────────────────────────────────────────
@app.route('/api/implementos', methods=['GET','POST'])
def implementos():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT i.*, v.Placa FROM implementos i LEFT JOIN veiculos v ON i.ID_Veiculo=v.ID ORDER BY i.ID DESC")
        return jsonify(fetch_close(c, conn))
    d = request.json
    from datetime import datetime as dt2
    c.execute("""INSERT INTO implementos (Descricao,AnoFab,Fabricante,TipoCarroceria,Paletes,Valor,NF,DataFaturamento,
                ID_Veiculo,ChassiVeiculo,NContratoFinanciamento,Tara,PBT,Lotacao,
                CondicaoPagamento,NumeroParcelas,DataPrimeiraParcela,FornecedorCNPJ,FornecedorRazao,DataChegada)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (d.get('Descricao',''), d.get('AnoFab'), d.get('Fabricante',''), d.get('TipoCarroceria',''),
               d.get('Paletes'), d.get('Valor',0), d.get('NF',''), d.get('DataFaturamento'),
               d.get('ID_Veiculo'), d.get('ChassiVeiculo',''), d.get('NContratoFinanciamento',''),
               d.get('Tara'), d.get('PBT'), d.get('Lotacao'),
               d.get('CondicaoPagamento',''), d.get('NumeroParcelas',1), d.get('DataPrimeiraParcela'),
               d.get('FornecedorCNPJ',''), d.get('FornecedorRazao',''), d.get('DataChegada')))
    conn.commit(); id_ = c.lastrowid
    cond = d.get('CondicaoPagamento','')
    gerou_pagar = False
    if cond in ('A Vista','Parcelado') and d.get('Valor',0) > 0:
        n = int(d.get('NumeroParcelas',1)) if cond == 'Parcelado' else 1
        vlr_p = round(float(d.get('Valor',0)) / n, 2)
        d0 = d.get('DataPrimeiraParcela') or date.today().isoformat()
        d0_date = dt2.strptime(d0, '%Y-%m-%d').date()
        imp_desc = d.get('Descricao','Implemento') or f'Implemento #{id_}'
        for i in range(n):
            venc = d0_date + timedelta(days=30*i)
            c.execute("""INSERT INTO contas_pagar (Descricao,Parcela,TotalParcelas,
                        Vencimento,Valor,Situacao,Origem)
                        VALUES (?,?,?,?,?,?,?)""",
                      (f"Compra implemento - {imp_desc}", i+1, n, str(venc), vlr_p, 'Aberta', 'Compra Implemento'))
        gerou_pagar = True
    conn.commit()
    if cond == 'Financiado':
        c.execute("UPDATE implementos SET StatusFin='Pendente' WHERE ID=?", (id_,))
        conn.commit()
    conn.close()
    return jsonify({'id': id_, 'message': 'Implemento criado', 'gerou_pagar': gerou_pagar,
                    'vai_financiamento': cond == 'Financiado'})


def _safe_int(v):
    try: return int(str(v).strip())
    except: return None

IMPLEMENTOS_CAMPOS = [
    ('Descricao',           'Descrição *'),
    ('TipoCarroceria',      'Tipo Carroceria'),
    ('Fabricante',          'Fabricante'),
    ('AnoFab',              'Ano Fabricação'),
    ('Placa',               'Placa do Veículo Vinculado'),
    ('ChassiVeiculo',       'Chassi do Veículo'),
    ('NF',                  'Nota Fiscal'),
    ('DataFaturamento',     'Data Faturamento'),
    ('DataChegada',         'Data Chegada'),
    ('Valor',               'Valor de Custo (R$)'),
    ('Paletes',             'Paletes'),
    ('Tara',                'Tara (kg)'),
    ('PBT',                 'PBT (kg)'),
    ('Lotacao',             'Lotação'),
    ('NContratoFinanciamento', 'Nº Contrato Financiamento'),
    ('CondicaoPagamento',   'Condição de Pagamento'),
    ('NumeroParcelas',      'Número de Parcelas'),
    ('DataPrimeiraParcela', 'Data Primeira Parcela'),
    ('FornecedorCNPJ',      'CNPJ do Fornecedor'),
    ('FornecedorRazao',     'Razão Social do Fornecedor'),
    ('StatusFin',           'Status Financiamento'),
]

def _auto_map_implementos(headers):
    mapa = {}
    sinonimos = {
        'descricao':        'Descricao',
        'descricao':        'Descricao',
        'tipo carroceria':  'TipoCarroceria',
        'tipocarroceria':   'TipoCarroceria',
        'tipo':             'TipoCarroceria',
        'fabricante':       'Fabricante',
        'marca':            'Fabricante',
        'anofab':           'AnoFab',
        'ano fab':          'AnoFab',
        'ano fabricacao':   'AnoFab',
        'ano':              'AnoFab',
        'placa':            'Placa',
        'veiculo':          'Placa',
        'placa veiculo':    'Placa',
        'chassiveiculo':    'ChassiVeiculo',
        'chassi':           'ChassiVeiculo',
        'chassis':          'ChassiVeiculo',
        'nf':               'NF',
        'nota fiscal':      'NF',
        'data faturamento': 'DataFaturamento',
        'datafaturamento':  'DataFaturamento',
        'data chegada':     'DataChegada',
        'datachegada':      'DataChegada',
        'valor':            'Valor',
        'valor custo':      'Valor',
        'preco':            'Valor',
        'paletes':          'Paletes',
        'tara':             'Tara',
        'pbt':              'PBT',
        'lotacao':          'Lotacao',
        'ncontrato':        'NContratoFinanciamento',
        'contrato':         'NContratoFinanciamento',
        'condicaopagamento':'CondicaoPagamento',
        'condicao':         'CondicaoPagamento',
        'numeroparcelas':   'NumeroParcelas',
        'dataprimeiraparcela':'DataPrimeiraParcela',
        'fornecedorcnpj':   'FornecedorCNPJ',
        'cnpj':             'FornecedorCNPJ',
        'fornecedorrazao':  'FornecedorRazao',
        'razao social':     'FornecedorRazao',
        'statusfin':        'StatusFin',
        'status':           'StatusFin',
    }
    campos_db = [f for f, _ in IMPLEMENTOS_CAMPOS]
    for i, h in enumerate(headers):
        key = h.strip().lower()
        key_norm = ''.join(c for c in key if c.isalnum() or c == ' ')
        if key_norm in sinonimos:
            mapa[str(i)] = sinonimos[key_norm]
        elif key in campos_db:
            mapa[str(i)] = key
        else:
            for campo in campos_db:
                if campo.lower() == key_norm.replace(' ', ''):
                    mapa[str(i)] = campo
                    break
    return mapa

@app.route('/api/implementos/importar/preview', methods=['POST'])
def importar_implementos_preview():
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400
    f = request.files['file']
    try:
        headers, rows = _parse_import_file(f.stream, f.filename)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    mapeamento = _auto_map_implementos(headers)
    return jsonify({
        'headers':    headers,
        'preview':    rows[:8],
        'total_rows': len(rows),
        'mapeamento': mapeamento,
        'campos_disponiveis': [{'campo': f, 'label': l} for f, l in IMPLEMENTOS_CAMPOS],
    })

@app.route('/api/implementos/importar/executar', methods=['POST'])
def importar_implementos_executar():
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400
    f = request.files['file']
    import json as _json
    try:
        mapeamento = _json.loads(request.form.get('mapeamento', '{}'))
    except Exception:
        return jsonify({'error': 'Mapeamento inválido'}), 400
    duplicados_opcao = request.form.get('duplicados', 'pular')
    try:
        headers, rows = _parse_import_file(f.stream, f.filename)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400

    conn = get_db(); c = conn.cursor()
    inseridos = atualizados = pulados = 0
    erros = []

    for row_i, row in enumerate(rows, 1):
        try:
            def pegar(campo):
                for col_str, db_campo in mapeamento.items():
                    if db_campo == campo:
                        idx = int(col_str)
                        return str(row[idx]).strip() if idx < len(row) and row[idx] not in (None, '') else None
                return None

            descricao = pegar('Descricao') or ''
            if not descricao:
                erros.append(f'Linha {row_i}: Descrição obrigatória, ignorada')
                continue

            # Resolve Placa → ID_Veiculo
            placa_raw = (pegar('Placa') or '').upper().replace('-', '').replace(' ', '')
            id_veiculo = None
            if placa_raw:
                c.execute("SELECT ID FROM veiculos WHERE UPPER(REPLACE(REPLACE(Placa,'-',''),' ',''))=?", (placa_raw,))
                vr = c.fetchone()
                if vr:
                    id_veiculo = vr['ID']

            # Verificar duplicata por Descricao
            existente = None
            c.execute("SELECT ID FROM implementos WHERE Descricao=?", (descricao,))
            existente = c.fetchone()

            if existente and duplicados_opcao == 'pular':
                pulados += 1; continue

            fields = {
                'Descricao':        descricao,
                'TipoCarroceria':   pegar('TipoCarroceria'),
                'Fabricante':       pegar('Fabricante'),
                'AnoFab':           _safe_int(pegar('AnoFab')),
                'ID_Veiculo':       id_veiculo,
                'ChassiVeiculo':    pegar('ChassiVeiculo'),
                'NF':               pegar('NF'),
                'DataFaturamento':  parse_br_date(pegar('DataFaturamento')),
                'DataChegada':      parse_br_date(pegar('DataChegada')),
                'Valor':            parse_br_float(pegar('Valor')) or 0,
                'Paletes':          _safe_int(pegar('Paletes')),
                'Tara':             parse_br_float(pegar('Tara')) or None,
                'PBT':              parse_br_float(pegar('PBT')) or None,
                'Lotacao':          pegar('Lotacao'),
                'NContratoFinanciamento': pegar('NContratoFinanciamento'),
                'CondicaoPagamento': pegar('CondicaoPagamento'),
                'NumeroParcelas':   _safe_int(pegar('NumeroParcelas')) or 1,
                'DataPrimeiraParcela': parse_br_date(pegar('DataPrimeiraParcela')),
                'FornecedorCNPJ':   pegar('FornecedorCNPJ'),
                'FornecedorRazao':  pegar('FornecedorRazao'),
                'StatusFin':        pegar('StatusFin') or ('Pendente' if (pegar('CondicaoPagamento') or '') == 'Financiado' else None),
            }

            fields_set = {k: v for k, v in fields.items() if v is not None}

            if existente and duplicados_opcao == 'atualizar':
                set_clause = ', '.join(f"{k}=?" for k in fields_set)
                c.execute(f"UPDATE implementos SET {set_clause} WHERE ID=?",
                          list(fields_set.values()) + [existente['ID']])
                atualizados += 1
            else:
                cols_str = ', '.join(fields.keys())
                ph_str   = ', '.join('?' for _ in fields)
                vals = [fields[k] if fields[k] is not None else None for k in fields]
                c.execute(f"INSERT INTO implementos ({cols_str}) VALUES ({ph_str})", vals)
                imp_id = c.lastrowid
                inseridos += 1

                # Contas a pagar se A Vista ou Parcelado
                cond = (fields.get('CondicaoPagamento') or '').strip()
                if cond in ('A Vista', 'Parcelado'):
                    vlr   = fields.get('Valor') or 0
                    n     = int(fields.get('NumeroParcelas') or 1)
                    d1p   = fields.get('DataPrimeiraParcela') or fields.get('DataFaturamento') or date.today().isoformat()
                    vlr_p = round(vlr / n, 2) if n > 0 else vlr
                    try:
                        from datetime import datetime as _dt3
                        d0 = _dt3.strptime(d1p[:10], '%Y-%m-%d').date()
                    except Exception:
                        d0 = date.today()
                    desc_cp = f"Compra implemento {descricao[:40]}"
                    for i in range(n):
                        venc = d0 + timedelta(days=30*i)
                        c.execute("""INSERT INTO contas_pagar
                                     (Descricao, Parcela, TotalParcelas, Vencimento,
                                      Valor, Situacao, Origem)
                                     VALUES (?,?,?,?,?,?,?)""",
                                  (desc_cp, i+1, n, str(venc), vlr_p, 'Aberta', 'Compra Implemento'))
        except Exception as e:
            erros.append(f'Linha {row_i}: {str(e)[:80]}')

    conn.commit(); conn.close()
    return jsonify({'inseridos': inseridos, 'atualizados': atualizados,
                    'pulados': pulados, 'erros': erros,
                    'total': inseridos + atualizados + pulados + len(erros)})

@app.route('/api/implementos/importar/template', methods=['GET'])
def importar_implementos_template():
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError:
        return jsonify({'error': 'openpyxl não instalado'}), 500
    import io
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Implementos'

    for col, (campo, label) in enumerate(IMPLEMENTOS_CAMPOS, 1):
        cell = ws.cell(row=1, column=col, value=label)
        cell.font      = Font(bold=True, color='FFFFFF', size=10)
        cell.fill      = PatternFill('solid', fgColor='1A3A5C')
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = max(14, len(label)*0.9)

    for col, (campo, _) in enumerate(IMPLEMENTOS_CAMPOS, 1):
        cell = ws.cell(row=2, column=col, value=campo)
        cell.font      = Font(italic=True, color='666666', size=8)
        cell.fill      = PatternFill('solid', fgColor='F5F5F5')
        cell.alignment = Alignment(horizontal='center')

    exemplos = [
        ['SEMIRREBOQUE SIDER 01','Sider','Randon','2022','OFE2918','','NF-001','2022-03-15','2022-04-01',
         '240000','33','10000','30000','30000','','Financiado','1','2022-05-01','12.345.678/0001-90','Randon S.A.','Pendente'],
        ['BAÚ FRIGORIFICO 02','Baú','Librelato','2021','','','NF-002','2021-06-10','2021-07-01',
         '185000','','8500','28000','28000','','A Vista','1','2021-06-10','','',''],
    ]
    for r_idx, ex in enumerate(exemplos, 3):
        for c_idx, val in enumerate(ex[:len(IMPLEMENTOS_CAMPOS)], 1):
            ws.cell(row=r_idx, column=c_idx, value=val)

    ws.row_dimensions[1].height = 36
    ws.freeze_panes = 'A3'

    buf = io.BytesIO()
    wb.save(buf); buf.seek(0)
    from flask import send_file
    return send_file(buf, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                     as_attachment=True, download_name='implementos_modelo.xlsx')

@app.route('/api/implementos/<int:id>', methods=['GET','PUT','DELETE'])
def implemento(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT i.*, v.Placa FROM implementos i LEFT JOIN veiculos v ON i.ID_Veiculo=v.ID WHERE i.ID=?", (id,))
        r=c.fetchone(); conn.close(); return jsonify(dict(r) if r else {})
    if request.method == 'PUT':
        d = request.json
        from datetime import datetime as dt2
        c.execute("""UPDATE implementos SET Descricao=?,AnoFab=?,Fabricante=?,TipoCarroceria=?,Paletes=?,Valor=?,
                    NF=?,DataFaturamento=?,ID_Veiculo=?,ChassiVeiculo=?,NContratoFinanciamento=?,Tara=?,PBT=?,Lotacao=?,
                    CondicaoPagamento=?,NumeroParcelas=?,DataPrimeiraParcela=?,FornecedorCNPJ=?,FornecedorRazao=?,DataChegada=?
                    WHERE ID=?""",
                  (d.get('Descricao',''), d.get('AnoFab'), d.get('Fabricante',''), d.get('TipoCarroceria',''),
                   d.get('Paletes'), d.get('Valor',0), d.get('NF',''), d.get('DataFaturamento'),
                   d.get('ID_Veiculo'), d.get('ChassiVeiculo',''), d.get('NContratoFinanciamento',''),
                   d.get('Tara'), d.get('PBT'), d.get('Lotacao'),
                   d.get('CondicaoPagamento',''), d.get('NumeroParcelas',1), d.get('DataPrimeiraParcela'),
                   d.get('FornecedorCNPJ',''), d.get('FornecedorRazao',''), d.get('DataChegada'), id))
        conn.commit()
        cond  = d.get('CondicaoPagamento','')
        valor = float(d.get('Valor',0) or 0)
        n_parc = int(d.get('NumeroParcelas',1) or 1) if cond == 'Parcelado' else 1
        d0_str = d.get('DataPrimeiraParcela') or date.today().isoformat()
        from datetime import datetime as dt3
        d0_date = dt3.strptime(d0_str, '%Y-%m-%d').date()
        imp_desc = (d.get('Descricao','') or f'Implemento #{id}')
        if cond in ('A Vista', 'Parcelado') and valor > 0:
            c.execute("""DELETE FROM contas_pagar
                         WHERE Descricao LIKE ? AND Origem='Compra Implemento' AND Situacao='Aberta'""",
                      (f"%implemento - {imp_desc}%",))
            vlr_p = round(valor / n_parc, 2)
            for i in range(n_parc):
                venc = d0_date + timedelta(days=30*i)
                c.execute("""INSERT INTO contas_pagar
                    (Descricao, Parcela, TotalParcelas, Vencimento, Valor, Situacao, Origem)
                    VALUES (?,?,?,?,?,?,?)""",
                    (f"Compra implemento - {imp_desc}", i+1, n_parc, str(venc), vlr_p, 'Aberta', 'Compra Implemento'))
        conn.commit(); conn.close()
        return jsonify({'message': 'Atualizado', 'gerou_pagar': cond in ('A Vista','Parcelado')})
    c.execute("DELETE FROM implementos WHERE ID=?", (id,)); conn.commit(); conn.close(); return jsonify({'message':'Removido'})

# ── CONTAS CONTÁBIL ───────────────────────────────────────────────────────────
@app.route('/api/segmentos', methods=['GET','POST'])
def segmentos():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("""
            SELECT s.*, COUNT(v.ID) AS TotalVeiculos
            FROM segmentos s
            LEFT JOIN veiculos v ON v.SegmentoID = s.ID
            GROUP BY s.ID ORDER BY s.Nome
        """)
        return jsonify(fetch_close(c, conn))
    d = request.json
    nome = (d.get('Nome') or '').strip()
    if not nome:
        conn.close(); return jsonify({'error': 'Nome é obrigatório'}), 400
    try:
        c.execute("INSERT INTO segmentos (Nome, Descricao) VALUES (?,?)",
                  (nome, d.get('Descricao','')))
        conn.commit(); id_ = c.lastrowid; conn.close()
        return jsonify({'id': id_, 'message': 'Segmento criado'})
    except Exception as e:
        conn.close()
        if 'UNIQUE' in str(e):
            return jsonify({'error': f'Segmento "{nome}" já existe'}), 409
        return jsonify({'error': str(e)}), 500

@app.route('/api/segmentos/<int:id>', methods=['PUT','DELETE'])
def segmento(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'PUT':
        d = request.json
        nome = (d.get('Nome') or '').strip()
        if not nome:
            conn.close(); return jsonify({'error': 'Nome é obrigatório'}), 400
        try:
            c.execute("UPDATE segmentos SET Nome=?, Descricao=? WHERE ID=?",
                      (nome, d.get('Descricao',''), id))
            conn.commit(); conn.close()
            return jsonify({'message': 'Segmento atualizado'})
        except Exception as e:
            conn.close()
            if 'UNIQUE' in str(e):
                return jsonify({'error': f'Segmento "{nome}" já existe'}), 409
            return jsonify({'error': str(e)}), 500
    if request.method == 'DELETE':
        c.execute("SELECT COUNT(*) FROM veiculos WHERE SegmentoID=?", (id,))
        total = c.fetchone()[0]
        if total > 0:
            conn.close()
            return jsonify({'error': f'Não é possível excluir: {total} veículo(s) vinculado(s) a este segmento'}), 409
        c.execute("DELETE FROM segmentos WHERE ID=?", (id,))
        conn.commit(); conn.close()
        return jsonify({'message': 'Segmento excluído'})

# ── CONTRATOS FINANCIAMENTO ───────────────────────────────────────────────────
@app.route('/api/fipe/catalogo', methods=['GET','POST'])
def fipe_catalogo():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        q = request.args.get('q','')
        tipo = request.args.get('tipo','')
        sql = "SELECT * FROM fipe_catalogo WHERE 1=1"
        params = []
        if q: sql += " AND (CodFipe LIKE ? OR Marca LIKE ? OR Modelo LIKE ?)"; params += [f'%{q}%']*3
        if tipo: sql += " AND TipoVeiculo=?"; params.append(tipo)
        sql += " ORDER BY Marca, Modelo"
        c.execute(sql, params)
        return jsonify(fetch_close(c, conn))
    d = request.json
    # Upsert: mesmo código FIPE pode ter múltiplos anos — chave = CodFipe + AnoModelo
    c.execute("SELECT ID FROM fipe_catalogo WHERE CodFipe=? AND AnoModelo=?",
              (d['CodFipe'], d.get('AnoModelo')))
    row = c.fetchone()
    hoje = date.today().isoformat()
    if row:
        c.execute("""UPDATE fipe_catalogo SET TipoVeiculo=?,CategoriaFIPE=?,Marca=?,Modelo=?,
                    Combustivel=?,ValorFIPE=?,MesReferencia=?,DataConsulta=?,Ativo=1
                    WHERE ID=?""",
                  (d.get('TipoVeiculo',''), d.get('CategoriaFIPE',''), d['Marca'], d['Modelo'],
                   d.get('Combustivel',''), d.get('ValorFIPE',''),
                   d.get('MesReferencia',''), hoje, row['ID']))
        id_ = row['ID']
        msg = 'Catálogo atualizado'
    else:
        c.execute("""INSERT INTO fipe_catalogo (CodFipe,TipoVeiculo,CategoriaFIPE,Marca,Modelo,
                    AnoModelo,Combustivel,ValorFIPE,MesReferencia,DataConsulta)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""",
                  (d['CodFipe'], d.get('TipoVeiculo',''), d.get('CategoriaFIPE',''),
                   d['Marca'], d['Modelo'], d.get('AnoModelo'), d.get('Combustivel',''),
                   d.get('ValorFIPE',''), d.get('MesReferencia',''), hoje))
        id_ = c.lastrowid
        msg = 'Veículo adicionado ao catálogo'
    conn.commit(); conn.close()
    return jsonify({'id': id_, 'message': msg})

@app.route('/api/fipe/catalogo/<int:id>', methods=['DELETE'])
def fipe_catalogo_del(id):
    conn = get_db(); c = conn.cursor()
    c.execute("DELETE FROM fipe_catalogo WHERE ID=?", (id,))
    conn.commit(); conn.close()
    return jsonify({'message': 'Removido do catálogo'})


# ── IMPORTAÇÃO DE CLIENTES/FORNECEDORES ──────────────────────────────────────

CLIENTES_CAMPOS = [
    ('ID_ClienteOrigem',    'ID_Cliente (sistema anterior)'),
    ('CNPJouCPF',           'CPF / CNPJ'),
    ('Razao',               'Nome / Razão Social *'),
    ('Fantasia',            'Nome Fantasia'),
    ('TipoCliente',         'Tipo (ClientePF, ClientePJ, FornecedorPF, FornecedorPJ)'),
    ('Status',              'Status (Ativo / Inativo)'),
    ('PessoaParaContato',   'Pessoa para Contato'),
    ('CEP',                 'CEP'),
    ('Endereco',            'Endereço'),
    ('Numero',              'Número'),
    ('Complemento',         'Complemento'),
    ('Bairro',              'Bairro'),
    ('Cidade',              'Cidade'),
    ('Estado',              'Estado (UF)'),
    ('Email',               'E-mail'),
    ('Telefone',            'Telefone'),
    ('Celular',             'Celular'),
    ('InscricaoEstadual',   'Inscrição Estadual'),
    ('InscricaoMunicipal',  'Inscrição Municipal'),
    ('CPFAdministrador',    'CPF do Administrador'),
    ('ResponsavelFinanceiro','Responsável Financeiro'),
    ('TelefoneFinanceiro',  'Telefone Financeiro'),
    ('EmailFinanceiro',     'E-mail Financeiro'),
]

TIPOS_VALIDOS = {'Cliente', 'Fornecedor'}

def _normalizar_tipo(v):
    """Normaliza TipoCliente para 'Cliente' ou 'Fornecedor' — valores base do sistema.
    O sufixo PF/PJ é detectado automaticamente pelo CPF/CNPJ, não armazenado no campo.
    """
    if not v: return 'Cliente'
    v = v.strip()
    mapa = {
        # valores já corretos
        'cliente':       'Cliente',
        'locatario':     'Cliente',
        'fornecedor':    'Fornecedor',
        # variações com sufixo PF/PJ (importações de sistemas que usam esse formato)
        'clientepf':     'Cliente',
        'clientepj':     'Cliente',
        'fornecedorpf':  'Fornecedor',
        'fornecedorpj':  'Fornecedor',
        'cliente pf':    'Cliente',
        'cliente pj':    'Cliente',
        'fornecedor pf': 'Fornecedor',
        'fornecedor pj': 'Fornecedor',
        # abreviações
        'pf': 'Cliente',
        'pj': 'Cliente',
        'c':  'Cliente',
        'f':  'Fornecedor',
        # inglês
        'person':  'Cliente',
        'company': 'Fornecedor',
        'customer':'Cliente',
        'supplier':'Fornecedor',
        'vendor':  'Fornecedor',
    }
    return mapa.get(v.lower(), 'Cliente')

def _parse_import_file(fileobj, filename):
    """Lê CSV ou XLSX e devolve (headers: list[str], rows: list[list])."""
    import io
    ext = filename.rsplit('.',1)[-1].lower() if '.' in filename else ''
    raw = fileobj.read()

    def _cell_str(v):
        """Converte qualquer valor de célula para string segura."""
        if v is None: return ''
        import datetime as _dt
        if isinstance(v, (_dt.datetime, _dt.date)): return v.strftime('%Y-%m-%d')
        if isinstance(v, float):
            # Excel armazena inteiros como float (ex: 2022.0 → '2022')
            return str(int(v)) if v == int(v) else str(v)
        return str(v).strip()

    if ext == 'xlsx':
        try:
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            ws = wb.active
            all_rows = []
            for row in ws.iter_rows():
                cells = [_cell_str(cell.value) for cell in row]
                # ignora linhas 100% vazias no meio da planilha
                if any(cells):
                    all_rows.append(cells)
            wb.close()
        except Exception as e:
            raise ValueError(f'Erro ao ler XLSX: {e}')
    elif ext == 'xls':
        try:
            import xlrd
            wb = xlrd.open_workbook(file_contents=raw)
            ws = wb.sheet_by_index(0)
            all_rows = []
            for rx in range(ws.nrows):
                cells = [_cell_str(ws.cell_value(rx, cx)) for cx in range(ws.ncols)]
                if any(cells):
                    all_rows.append(cells)
        except ImportError:
            raise ValueError('Suporte a .xls requer a biblioteca xlrd. Use .xlsx ou .csv.')
        except Exception as e:
            raise ValueError(f'Erro ao ler XLS: {e}')
    elif ext == 'csv':
        import csv as _csv
        text = raw.decode('utf-8-sig', errors='replace')
        sep = ';' if text.count(';') >= text.count(',') else ','
        reader = _csv.reader(io.StringIO(text), delimiter=sep)
        all_rows = [[c.strip() for c in row] for row in reader if any(c.strip() for c in row)]
    else:
        raise ValueError('Formato não suportado. Use .csv ou .xlsx')

    if not all_rows:
        raise ValueError('Arquivo vazio')

    # Normaliza: garante que toda linha é lista plana de strings
    all_rows = [list(row) if isinstance(row, (list, tuple)) else [str(row)] for row in all_rows]

    headers = [str(h) for h in all_rows[0]]
    rows    = all_rows[1:]
    return headers, rows

def _auto_map(headers):
    """Tenta mapear automaticamente colunas de origem para campos do sistema."""
    campos_db = [f for f,_ in CLIENTES_CAMPOS]
    alias = {
        'id_clienteorigem':'ID_ClienteOrigem','id cliente origem':'ID_ClienteOrigem',
        'id_cliente':'ID_ClienteOrigem','idcliente':'ID_ClienteOrigem',
        'id_cliente_origem':'ID_ClienteOrigem','codigo':'ID_ClienteOrigem',
        'cod_cliente':'ID_ClienteOrigem','codigo_cliente':'ID_ClienteOrigem',
        'cpf':'CNPJouCPF','cnpj':'CNPJouCPF','cpf/cnpj':'CNPJouCPF','cnpjoucpf':'CNPJouCPF',
        'razao':'Razao','razao social':'Razao','nome':'Razao','name':'Razao',
        'razaosocial':'Razao','razão':'Razao','razão social':'Razao',
        'fantasia':'Fantasia','nome fantasia':'Fantasia',
        'tipo':'TipoCliente','tipocliente':'TipoCliente','tipo cliente':'TipoCliente',
        'status':'Status',
        'contato':'PessoaParaContato','pessoa para contato':'PessoaParaContato',
        'cep':'CEP',
        'endereco':'Endereco','endereço':'Endereco','logradouro':'Endereco','rua':'Endereco',
        'numero':'Numero','número':'Numero','num':'Numero',
        'complemento':'Complemento',
        'bairro':'Bairro',
        'cidade':'Cidade','municipio':'Cidade','município':'Cidade',
        'estado':'Estado','uf':'Estado',
        'email':'Email','e-mail':'Email',
        'telefone':'Telefone','fone':'Telefone','tel':'Telefone',
        'celular':'Celular','cel':'Celular','whatsapp':'Celular',
        'ie':'InscricaoEstadual','inscricao estadual':'InscricaoEstadual','inscrição estadual':'InscricaoEstadual',
        'im':'InscricaoMunicipal','inscricao municipal':'InscricaoMunicipal',
        'cpf administrador':'CPFAdministrador','cpfadministrador':'CPFAdministrador',
        'responsavel financeiro':'ResponsavelFinanceiro','responsável financeiro':'ResponsavelFinanceiro',
        'telefone financeiro':'TelefoneFinanceiro',
        'email financeiro':'EmailFinanceiro','e-mail financeiro':'EmailFinanceiro',
    }
    mapping = {}
    for h in headers:
        k = h.lower().strip()
        if k in alias:
            mapping[h] = alias[k]
        elif k in [f.lower() for f in campos_db]:
            # match direto pelo nome do campo
            for f in campos_db:
                if f.lower() == k:
                    mapping[h] = f
                    break
    return mapping

@app.route('/api/consultar_placa/<placa>', methods=['GET'])
def consultar_placa(placa):
    """
    1. Busca na frota própria (sempre).
    2. Se não encontrado e há token configurado: consulta apiplacas.com.br.
    """
    import re as _re, urllib.request as _req, json as _json, urllib.error as _uerr

    placa = placa.upper().strip().replace('-', '').replace(' ', '')
    conn = get_db(); c = conn.cursor()

    # ── 1. Frota própria ─────────────────────────────────────────────────────
    c.execute("""SELECT v.*, cat.CodFipe, cat.ValorFIPE, cat.MesReferencia,
                        cat.CategoriaFIPE, cat.TipoVeiculo as TipoVeiculoFIPE
                 FROM veiculos v
                 LEFT JOIN fipe_catalogo cat ON cat.CodFipe = v.CodgoFIPE
                 WHERE UPPER(REPLACE(REPLACE(v.Placa,'-',''),' ','')) = ?""", (placa,))
    row = c.fetchone()

    # ── 2. Token de API externa ───────────────────────────────────────────────
    c.execute("SELECT ApiTokenPlaca FROM config_empresa LIMIT 1")
    cfg = c.fetchone()
    token = (cfg['ApiTokenPlaca'] if cfg else '') or ''
    conn.close()

    # ── Montar resposta da frota ──────────────────────────────────────────────
    frota = None
    if row:
        r = dict(row)
        frota = {
            'id':          r.get('ID'),
            'placa':       r.get('Placa',''),
            'marca':       r.get('Marca',''),
            'modelo':      r.get('Modelo',''),
            'ano_fab':     r.get('AnoFab'),
            'ano_modelo':  r.get('AnoModelo'),
            'cor':         r.get('Cor',''),
            'chassi':      r.get('Chassis',''),
            'renavan':     r.get('Renavan',''),
            'combustivel': r.get('Combustivel',''),
            'status':      r.get('Status',''),
            'cod_fipe':    r.get('CodgoFIPE','') or r.get('CodFipe',''),
            'valor_fipe':  r.get('ValorFIPE',''),
            'mes_ref':     r.get('MesReferencia',''),
            'categoria':   r.get('CategoriaFIPE',''),
            'tipo_fipe':   r.get('TipoVeiculoFIPE',''),
            'origem':      'frota'
        }
        return jsonify({'frota': frota, 'api': None, 'token_configurado': bool(token)})

    # ── 3. Sem frota → tentar API externa ────────────────────────────────────
    if not token:
        return jsonify({'frota': None, 'api': None, 'token_configurado': False,
                        'message': 'Veículo não encontrado na frota. Configure o token API de placas em Configurações da Empresa para consultar qualquer placa.'})

    try:
        url = f'https://apiplacas.com.br/api/?placa={placa}&token={token}'
        req = _req.Request(url, headers={'User-Agent': 'RentGest/2.0'})
        with _req.urlopen(req, timeout=8) as resp:
            data = _json.loads(resp.read().decode('utf-8'))
    except _uerr.HTTPError as e:
        if e.code == 401:
            return jsonify({'frota': None, 'api': None, 'token_configurado': True,
                            'error': 'Token inválido ou sem créditos. Verifique em apiplacas.com.br'}), 401
        return jsonify({'frota': None, 'api': None, 'token_configurado': True,
                        'error': f'Erro HTTP {e.code} ao consultar API de placas'}), 500
    except Exception as e:
        return jsonify({'frota': None, 'api': None, 'token_configurado': True,
                        'error': f'Erro ao consultar API: {str(e)}'}), 500

    if not data or data.get('MARCA') in (None, '', 'NAO CADASTRADO'):
        return jsonify({'frota': None, 'api': None, 'token_configurado': True,
                        'message': f'Placa {placa} não encontrada na base de dados.'})

    # Pegar FIPE com maior score se houver
    fipes = data.get('fipes', [])
    fipe_melhor = sorted(fipes, key=lambda x: x.get('score', 0), reverse=True)[0] if fipes else {}

    api_data = {
        'placa':       placa,
        'marca':       data.get('MARCA',''),
        'modelo':      data.get('MODELO',''),
        'submodelo':   data.get('SUBMODELO',''),
        'versao':      data.get('VERSAO',''),
        'ano_fab':     data.get('ano',''),
        'ano_modelo':  data.get('anoModelo',''),
        'cor':         data.get('cor',''),
        'chassi':      data.get('chassi',''),
        'cod_fipe':    fipe_melhor.get('codigo',''),
        'valor_fipe':  f"R$ {fipe_melhor['valor']:,.2f}".replace(',','X').replace('.',',').replace('X','.') if fipe_melhor.get('valor') else '',
        'fipe_modelo': fipe_melhor.get('marca_modelo',''),
        'extra':       data.get('extra', {}),
        'origem':      'api'
    }

    return jsonify({'frota': None, 'api': api_data, 'token_configurado': True})


# ── IMPORTAÇÃO DE VEÍCULOS ────────────────────────────────────────────────────

VEICULOS_CAMPOS = [
    ('Placa',               'Placa *'),
    ('Descricao',           'Descrição'),
    ('Marca',               'Marca'),
    ('Modelo',              'Modelo *'),
    ('TipoVeiculo',         'Tipo de Veículo *'),
    ('GrupoVeiculo',        'Grupo de Veículo'),
    ('AnoFab',              'Ano Fabricação'),
    ('AnoModelo',           'Ano Modelo'),
    ('Cor',                 'Cor'),
    ('Combustivel',         'Combustível'),
    ('Chassis',             'Chassi'),
    ('Renavan',             'RENAVAN'),
    ('CodgoFIPE',           'Código FIPE'),
    ('CategoriaFIPE',       'Categoria FIPE'),
    ('CapCargaTon',         'Capacidade Carga (ton)'),
    ('CapCaixas',           'Capacidade Caixas'),
    ('KmAtual',             'KM Atual'),
    ('NF',                  'Nota Fiscal'),
    ('DataFaturamento',     'Data Faturamento'),
    ('Valor',               'Valor de Custo (R$)'),
    ('ValorNF',             'Valor da NF (R$)'),
    ('VlrDesconto',         'Desconto do Fornecedor (R$)'),
    ('Status',              'Status'),
    ('Segmento',            'Segmento (texto livre)'),
    ('CondicaoPagamento',   'Condição de Pagamento'),
    ('NumeroParcelas',      'Número de Parcelas'),
    ('DataPrimeiraParcela', 'Data Primeira Parcela'),
    ('FornecedorCNPJ',      'CNPJ do Fornecedor'),
    ('FornecedorRazao',     'Razão Social do Fornecedor'),
    ('Observacao',          'Observação'),
]

def _auto_map_veiculos(headers):
    """Sugere mapeamento automático para colunas de veículo."""
    mapa = {}
    sinonimos = {
        'placa':          'Placa',
        'descricao':      'Descricao',
        'marca':          'Marca',
        'modelo':         'Modelo',
        'tipo':           'TipoVeiculo',
        'tipoveiculo':    'TipoVeiculo',
        'tipo de veiculo':'TipoVeiculo',
        'anofab':         'AnoFab',
        'ano fab':        'AnoFab',
        'ano fabricacao': 'AnoFab',
        'ano de fabricacao': 'AnoFab',
        'anomodelo':      'AnoModelo',
        'ano modelo':     'AnoModelo',
        'ano':            'AnoModelo',
        'cor':            'Cor',
        'combustivel':    'Combustivel',
        'chassi':         'Chassis',
        'chassis':        'Chassis',
        'renavan':        'Renavan',
        'renavam':        'Renavan',
        'codigofipe':     'CodgoFIPE',
        'codigo fipe':    'CodgoFIPE',
        'cod fipe':       'CodgoFIPE',
        'fipe':           'CodgoFIPE',
        'categoriafipe':  'CategoriaFIPE',
        'categoria':      'CategoriaFIPE',
        'capcarga':       'CapCargaTon',
        'capacidade carga':'CapCargaTon',
        'nf':             'NF',
        'nota fiscal':    'NF',
        'data faturamento': 'DataFaturamento',
        'valor':          'Valor',
        'valor custo':    'Valor',
        'preco':          'Valor',
        'valornf':        'ValorNF',
        'valor nf':       'ValorNF',
        'valor da nf':    'ValorNF',
        'valor nota':     'ValorNF',
        'vlrdesconto':    'VlrDesconto',
        'desconto':       'VlrDesconto',
        'desconto fornecedor': 'VlrDesconto',
        'status':         'Status',
        'segmento':       'Segmento',
        'cnpj fornecedor': 'FornecedorCNPJ',
        'fornecedorcnpj': 'FornecedorCNPJ',
        'razao fornecedor': 'FornecedorRazao',
        'fornecedorrazao': 'FornecedorRazao',
        'observacao':     'Observacao',
        'grupoveiculo':   'GrupoVeiculo',
        'grupo':          'GrupoVeiculo',
        'grupo de veiculo':'GrupoVeiculo',
        'grupo veiculo':  'GrupoVeiculo',
        'kmatual':        'KmAtual',
        'km atual':       'KmAtual',
        'km':             'KmAtual',
        'condicaopagamento':'CondicaoPagamento',
        'condicao':       'CondicaoPagamento',
        'numeroparcelas': 'NumeroParcelas',
        'dataprimeiraparcela':'DataPrimeiraParcela',
        'obs':            'Observacao',
    }
    campos_db = [f for f, _ in VEICULOS_CAMPOS]
    for i, h in enumerate(headers):
        key = h.strip().lower()
        key_norm = ''.join(c for c in key if c.isalnum() or c == ' ')
        if key_norm in sinonimos:
            mapa[str(i)] = sinonimos[key_norm]
        elif key in campos_db:
            mapa[str(i)] = key
        else:
            for campo in campos_db:
                if campo.lower() == key_norm.replace(' ', ''):
                    mapa[str(i)] = campo
                    break
    return mapa

@app.route('/api/veiculos/importar/preview', methods=['POST'])
def importar_veiculos_preview():
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400
    f = request.files['file']
    try:
        headers, rows = _parse_import_file(f.stream, f.filename)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    mapeamento = _auto_map_veiculos(headers)
    return jsonify({
        'headers':    headers,
        'preview':    rows[:8],
        'total_rows': len(rows),
        'mapeamento': mapeamento,
        'campos_disponiveis': [{'campo': f, 'label': l} for f, l in VEICULOS_CAMPOS],
    })

@app.route('/api/veiculos/importar/executar', methods=['POST'])
def importar_veiculos_executar():
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400
    f = request.files['file']
    import json as _json
    try:
        mapeamento = _json.loads(request.form.get('mapeamento', '{}'))
    except Exception:
        return jsonify({'error': 'Mapeamento inválido'}), 400
    duplicados_opcao = request.form.get('duplicados', 'pular')
    try:
        headers, rows = _parse_import_file(f.stream, f.filename)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400

    conn = get_db(); c = conn.cursor()
    inseridos = atualizados = pulados = 0
    erros = []
    STATUS_VALIDOS = {'Disponivel', 'Locado', 'Manutencao', 'Inativo', 'A venda'}
    TIPOS_VALIDOS_VEI = {'Moto','Carro','Caminhão','Caminhao','Ônibus','Onibus','Van','Pickup','Trator'}

    for row_i, row in enumerate(rows, 1):
        pegar = lambda campo: None
        try:
            def pegar(campo):
                for col_str, db_campo in mapeamento.items():
                    if db_campo == campo:
                        idx = int(col_str)
                        return str(row[idx]).strip() if idx < len(row) and row[idx] not in (None,'') else None
                return None

            placa = (pegar('Placa') or '').upper().replace('-','').replace(' ','')
            modelo = pegar('Modelo') or ''
            if not placa and not modelo:
                erros.append(f'Linha {row_i}: sem Placa nem Modelo, ignorada')
                continue

            # Verificar duplicata por placa
            existente = None
            if placa:
                c.execute("SELECT ID FROM veiculos WHERE UPPER(REPLACE(REPLACE(Placa,'-',''),' ',''))=?", (placa,))
                existente = c.fetchone()

            if existente and duplicados_opcao == 'pular':
                pulados += 1; continue

            clean_float = parse_br_float  # usa função global que detecta BR/USA
            def clean_int(v):
                try: return int(str(v).strip())
                except: return None

            status = pegar('Status') or 'Disponivel'
            if status not in STATUS_VALIDOS: status = 'Disponivel'
            tipo   = pegar('TipoVeiculo') or ''

            # Resolve GrupoVeiculo name → GrupoVeiculoID
            grupo_id   = None
            grupo_nome = pegar('GrupoVeiculo') or ''
            if grupo_nome:
                c.execute("SELECT ID FROM grupos_veiculo WHERE LOWER(Nome)=LOWER(?) AND Ativo=1", (grupo_nome,))
                gr = c.fetchone()
                if gr:
                    grupo_id = gr['ID']
                else:
                    c.execute("INSERT OR IGNORE INTO grupos_veiculo (Nome) VALUES (?)", (grupo_nome,))
                    c.execute("SELECT ID FROM grupos_veiculo WHERE Nome=?", (grupo_nome,))
                    gr2 = c.fetchone()
                    if gr2: grupo_id = gr2['ID']

            fields = {
                'Placa':           placa or None,
                'Descricao':       pegar('Descricao') or (f"{pegar('Marca') or ''} {modelo}".strip()),
                'Marca':           pegar('Marca'),
                'Modelo':          modelo or None,
                'TipoVeiculo':     tipo or None,
                'AnoFab':          clean_int(pegar('AnoFab')),
                'AnoModelo':       clean_int(pegar('AnoModelo')),
                'Cor':             pegar('Cor'),
                'Combustivel':     pegar('Combustivel'),
                'Chassis':         pegar('Chassis'),
                'Renavan':         pegar('Renavan'),
                'CodgoFIPE':       pegar('CodgoFIPE'),
                'CategoriaFIPE':   pegar('CategoriaFIPE'),
                'CapCargaTon':     clean_float(pegar('CapCargaTon')) or None,
                'CapCaixas':       clean_int(pegar('CapCaixas')),
                'KmAtual':         clean_float(pegar('KmAtual')) or 0,
                'NF':              pegar('NF'),
                'DataFaturamento': parse_br_date(pegar('DataFaturamento')),
                'Valor':           clean_float(pegar('Valor')) or 0,
                'ValorNF':         clean_float(pegar('ValorNF')) or 0,
                'VlrDesconto':     clean_float(pegar('VlrDesconto')) or 0,
                'DescontoModalidade': pegar('DescontoModalidade') or 'liquido',
                'Status':          status,
                'Segmento':        pegar('Segmento'),
                'CondicaoPagamento': pegar('CondicaoPagamento'),
                'NumeroParcelas':  clean_int(pegar('NumeroParcelas')) or 1,
                'DataPrimeiraParcela': parse_br_date(pegar('DataPrimeiraParcela')),
                'GrupoVeiculoID':  grupo_id,
                'FornecedorCNPJ':  pegar('FornecedorCNPJ'),
                'FornecedorRazao': pegar('FornecedorRazao'),
            }
            # Calcular Valor líquido = ValorNF - VlrDesconto se ValorNF preenchido
            _vlr_nf   = fields['ValorNF']
            _vlr_desc = fields['VlrDesconto']
            if _vlr_nf > 0:
                fields['Valor'] = round(_vlr_nf - _vlr_desc, 2)
            _vlr_liq  = fields['Valor']

            # Remove None values for update (keep existing data)
            fields_set = {k: v for k, v in fields.items() if v is not None}

            vei_id_imp = None
            is_new = not (existente and duplicados_opcao == 'atualizar')
            if existente and duplicados_opcao == 'atualizar':
                set_clause = ', '.join(f"{k}=?" for k in fields_set)
                c.execute(f"UPDATE veiculos SET {set_clause} WHERE ID=?",
                          list(fields_set.values()) + [existente['ID']])
                vei_id_imp = existente['ID']
                atualizados += 1
            else:
                cols = ', '.join(fields.keys())
                ph   = ', '.join('?' for _ in fields)
                vals = [fields[k] if fields[k] is not None else '' for k in fields]
                c.execute(f"INSERT INTO veiculos ({cols}) VALUES ({ph})", vals)
                vei_id_imp = c.lastrowid
                inseridos += 1

            # ── Lançamentos financeiros — somente em novos registros ──────────
            # Atualização (duplicados_opcao='atualizar') não regera lançamentos
            # para evitar duplicidade de Contas a Pagar / Livro Razão.
            if not is_new:
                continue

            cond_imp   = (fields.get('CondicaoPagamento') or '').strip()
            n_parc_imp = int(fields.get('NumeroParcelas') or 1)
            d1p_imp    = fields.get('DataPrimeiraParcela') or fields.get('DataFaturamento') or date.today().isoformat()
            placa_imp  = (fields.get('Placa') or '').strip() or str(vei_id_imp)
            modelo_imp = fields.get('Modelo') or '?'
            # DescontoModalidade='liquido' → CP=Valor Líquido (padrão)
            # DescontoModalidade='receber' → provisiona C/R para o desconto
            mod_imp    = (fields.get('DescontoModalidade') or 'liquido').strip()

            if cond_imp == 'Financiado':
                # Marcar como pendente de contrato de financiamento
                c.execute("UPDATE veiculos SET StatusFin='Pendente' WHERE ID=?", (vei_id_imp,))

            elif cond_imp in ('A Vista', 'Parcelado'):
                # Valor base do CP: NF bruto quando desconto é conta a receber do fornecedor;
                # valor líquido quando o desconto já foi abatido no preço de compra.
                vlr_base = _vlr_nf if (mod_imp == 'receber' and _vlr_nf > 0) else _vlr_liq
                n = n_parc_imp if cond_imp == 'Parcelado' else 1
                vlr_p = round(vlr_base / n, 2) if n > 0 else vlr_base
                try:
                    from datetime import datetime as _dt2
                    d0 = _dt2.strptime(d1p_imp[:10], '%Y-%m-%d').date()
                except Exception:
                    d0 = date.today()
                desc_cp = f"Compra veículo {placa_imp} - {modelo_imp}"
                for i in range(n):
                    venc = d0 + timedelta(days=30*i)
                    c.execute("""INSERT INTO contas_pagar
                                 (Descricao,ID_Veiculo,Parcela,TotalParcelas,
                                  Vencimento,Valor,Situacao,Origem)
                                 VALUES (?,?,?,?,?,?,?,?)""",
                              (desc_cp, vei_id_imp, i+1, n,
                               str(venc), vlr_p, 'Aberta', 'Compra Veículo'))

            # ── Livro Razão — Compra (À Vista / Parcelado) ────────────────────
            if cond_imp in ('A Vista', 'Parcelado') and (_vlr_nf > 0 or _vlr_liq > 0):
                try:
                    cfg_cc_imp  = _cfg_contas(c)
                    id_est_imp  = cfg_cc_imp.get('clientes_div')
                    id_forn_imp = cfg_cc_imp.get('clientes_loc')
                    id_desc_imp = cfg_cc_imp.get('rec_multa_jur')
                    vlr_nf_imp  = _vlr_nf if _vlr_nf > 0 else _vlr_liq
                    vlr_desc_imp = _vlr_desc
                    vlr_liq_imp  = _vlr_liq if _vlr_liq > 0 else vlr_nf_imp
                    dt_imp = fields.get('DataFaturamento') or date.today().isoformat()
                    # Garantir formato YYYY-MM-DD
                    dt_imp = parse_br_date(dt_imp) or date.today().isoformat()
                    desc_razao = f"Compra veículo {placa_imp} - {modelo_imp} NF {fields.get('NF','s/n')}"
                    entradas_imp = [
                        {'dc':'D','id_conta':id_est_imp,
                         'conta_nome':_nome_conta(c,id_est_imp) or 'Estoque de Veículos',
                         'valor':vlr_liq_imp,'subtipo':'Compra',
                         'historico':desc_razao+' — custo líquido'},
                    ]
                    if vlr_desc_imp > 0:
                        entradas_imp.append(
                            {'dc':'D','id_conta':id_desc_imp,
                             'conta_nome':_nome_conta(c,id_desc_imp) or 'Descontos a Receber de Fornecedores',
                             'valor':vlr_desc_imp,'subtipo':'DescontoReceber',
                             'historico':desc_razao+f' — desconto R$ {vlr_desc_imp:.2f}'}
                        )
                    entradas_imp.append(
                        {'dc':'C','id_conta':id_forn_imp,
                         'conta_nome':_nome_conta(c,id_forn_imp) or 'Fornecedores a Pagar',
                         'valor':vlr_nf_imp,'subtipo':'FornecedorPagar',
                         'historico':desc_razao+' — valor NF'}
                    )
                    _lancar_razao(c, None, f"CPV{vei_id_imp:04d}", dt_imp,
                                  entradas_imp, 'Compra',
                                  id_veiculo=vei_id_imp, n_contrato=placa_imp)
                except Exception as _e_razao:
                    erros.append(f'Linha {row_i} [Razão]: {str(_e_razao)[:80]}')

        except Exception as e:
            erros.append(f'Linha {row_i}: {str(e)[:80]}')

    conn.commit(); conn.close()
    return jsonify({'inseridos': inseridos, 'atualizados': atualizados,
                    'pulados': pulados, 'erros': erros,
                    'total': inseridos + atualizados + pulados + len(erros)})

@app.route('/api/veiculos/importar/template', methods=['GET'])
def importar_veiculos_template():
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    except ImportError:
        return jsonify({'error': 'openpyxl não instalado'}), 500
    import io
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Veículos'

    # Header row — labels amigáveis
    for col, (campo, label) in enumerate(VEICULOS_CAMPOS, 1):
        cell = ws.cell(row=1, column=col, value=label)
        cell.font      = Font(bold=True, color='FFFFFF', size=10)
        cell.fill      = PatternFill('solid', fgColor='1B6B3A')
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = max(12, len(label)*0.85)

    # Row 2 — nomes técnicos (referência)
    for col, (campo, _) in enumerate(VEICULOS_CAMPOS, 1):
        cell = ws.cell(row=2, column=col, value=campo)
        cell.font      = Font(italic=True, color='666666', size=8)
        cell.fill      = PatternFill('solid', fgColor='F5F5F5')
        cell.alignment = Alignment(horizontal='center')

    # Exemplos
    exemplos = [
        ['ABC1D23','FIAT STRADA FREEDOM 1.3','FIAT','STRADA FREEDOM 1.3',
         'Pickup','Picapes',
         '2022','2023','Branco','Flex','9BW...','000...',
         '025186-0','Veículos Comerciais Leves','1.2','','12000',
         'NF-001','2023-01-15','95000.00','93000.00','2000.00','Disponivel',
         'Picapes leves','Parcelado','12','2023-02-15',
         '12.345.678/0001-90','Auto Brasil Ltda','Veículo novo'],
        ['DEF5G67','VW CONSTELLATION 24.280','VW','CONSTELLATION 24.280',
         'Caminhão','Frota Pesada',
         '2021','2021','Vermelho','Diesel','9BW...','000...',
         '','','24','','280000',
         'NF-002','2021-06-10','115491.25','4042.20','Disponivel',
         'Rodotrem','Financiado','1','',
         '','',''],
        ['GHI9J01','HONDA CG 160 FAN','HONDA','CG 160 FAN',
         'Moto','Motos',
         '2023','2023','Preta','Flex','','',
         '','','','','0',
         'NF-003','2023-03-01','12500.00','0','Disponivel',
         '','A Vista','1','2023-03-01',
         '','',''],
    ]
    for r_idx, ex in enumerate(exemplos, 3):
        for c_idx, val in enumerate(ex[:len(VEICULOS_CAMPOS)], 1):
            ws.cell(row=r_idx, column=c_idx, value=val)

    ws.row_dimensions[1].height = 36
    ws.freeze_panes = 'A3'

    # Instructions sheet
    ws2 = wb.create_sheet('Instruções')
    instructions = [
        ('Instruções de Preenchimento', True, '1B6B3A', 'FFFFFF'),
        ('', False, None, None),
        ('CAMPOS OBRIGATÓRIOS:', True, None, None),
        ('• Placa: formato antigo (ABC1234) ou Mercosul (ABC1D23)', False, None, None),
        ('• Modelo: obrigatório se não houver placa', False, None, None),
        ('', False, None, None),
        ('TIPO DE VEÍCULO — valores aceitos:', True, None, None),
        ('• Moto  •  Carro  •  Caminhão  •  Ônibus  •  Van  •  Pickup  •  Trator', False, None, None),
        ('', False, None, None),
        ('GRUPO DE VEÍCULO:', True, None, None),
        ('• Nome do grupo cadastrado no sistema (ex: Frota Pesada, Picapes, Agregados)', False, None, None),
        ('• Se o grupo não existir ele será criado automaticamente', False, None, None),
        ('', False, None, None),
        ('VALORES — colunas disponíveis:', True, None, None),
        ('• Valor da NF (ValorNF): valor bruto da Nota Fiscal emitida pelo fornecedor', False, None, None),
        ('• Desconto (VlrDesconto): valor do desconto concedido pelo fornecedor', False, None, None),
        ('• Valor de Custo (Valor): calculado automaticamente = ValorNF - VlrDesconto', False, None, None),
        ('  Se preencher apenas "Valor de Custo", será usado diretamente como custo líquido', False, None, None),
        ('', False, None, None),
        ('CONDIÇÃO DE PAGAMENTO — lançamentos automáticos:', True, None, None),
        ('• A Vista  → 1 parcela do valor líquido em Contas a Pagar', False, None, None),
        ('• Parcelado → N parcelas do valor líquido em Contas a Pagar (usar col. NumeroParcelas)', False, None, None),
        ('• Financiado → veículo marcado como Contrato Pendente de Financiamento', False, None, None),
        ('', False, None, None),
        ('STATUS VÁLIDOS:', True, None, None),
        ('• Disponivel  •  Locado  •  Manutencao  •  Inativo  •  A venda', False, None, None),
        ('', False, None, None),
        ('DATAS:', True, None, None),
        ('• Formato recomendado: AAAA-MM-DD (ex: 2024-03-15)', False, None, None),
        ('  Também aceita DD/MM/AAAA', False, None, None),
        ('', False, None, None),
        ('DUPLICATAS:', True, None, None),
        ('• A placa é usada para detectar duplicatas.', False, None, None),
        ('• Você pode escolher: pular, atualizar ou inserir duplicata.', False, None, None),
    ]
    for i, (text, bold, bg, fg) in enumerate(instructions, 1):
        cell = ws2.cell(row=i, column=1, value=text)
        if bold: cell.font = Font(bold=True, color=fg or '000000', size=11)
        if bg:
            cell.fill = PatternFill('solid', fgColor=bg)
            cell.font = Font(bold=True, color=fg or '000000', size=12)
    ws2.column_dimensions['A'].width = 70

    buf = io.BytesIO()
    wb.save(buf); buf.seek(0)
    from flask import send_file
    return send_file(buf, as_attachment=True,
                     download_name='modelo_importacao_veiculos.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')



# ── RENTACAR CONFIG ───────────────────────────────────────────────────────────
@app.route('/api/vendas_frota', methods=['GET', 'POST'])
def vendas_frota():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        status = request.args.get('status', '')
        q      = request.args.get('q', '')
        sql = """
            SELECT vf.*,
                   v.Placa, v.Modelo, v.Marca, v.AnoFab, v.AnoModelo,
                   v.TipoVeiculo, v.Segmento, v.Chassis, v.Renavan, v.Cor,
                   cl.Razao NomeCompradorCad, cl.CNPJouCPF CNPJCompradorCad,
                   cl.Email EmailComprador, cl.Telefone TelComprador,
                   pt.Portador NomePortador,
                   (SELECT COUNT(*) FROM contas_receber cr
                    WHERE cr.Origem='VendaFrota' AND cr.ID_Veiculo=vf.ID_Veiculo
                      AND vf.NLancamento != ''
                      AND cr.Descricao LIKE '%'||vf.NVenda||'%') QtdParcelas,
                   (SELECT SUM(cr.VlrRecebido) FROM contas_receber cr
                    WHERE cr.Origem='VendaFrota' AND cr.ID_Veiculo=vf.ID_Veiculo
                      AND cr.Descricao LIKE '%'||vf.NVenda||'%') VlrRecebido
            FROM vendas_frota vf
            LEFT JOIN veiculos v ON vf.ID_Veiculo = v.ID
            LEFT JOIN clientes cl ON vf.ID_Comprador = cl.ID
            LEFT JOIN portadores pt ON vf.IdPortador = pt.ID
            WHERE 1=1
        """
        params = []
        if status:
            sql += " AND vf.Status=?"; params.append(status)
        if q:
            sql += " AND (v.Placa LIKE ? OR vf.CompradorNome LIKE ? OR vf.NVenda LIKE ?)"; params += [f'%{q}%']*3
        sql += " ORDER BY vf.DataVenda DESC, vf.ID DESC"
        c.execute(sql, params)
        rows = [dict(r) for r in c.fetchall()]
        conn.close()
        return jsonify(rows)

    # POST — registrar nova venda
    d = request.get_json(force=True, silent=True) or {}
    id_veiculo = d.get('ID_Veiculo')
    if not id_veiculo:
        conn.close(); return jsonify({'error': 'Veículo não informado'}), 400

    # Buscar dados do veículo
    c.execute("SELECT * FROM veiculos WHERE ID=?", (id_veiculo,))
    vei = c.fetchone()
    if not vei:
        conn.close(); return jsonify({'error': 'Veículo não encontrado'}), 404
    if vei['Status'] not in ('A venda', 'Disponivel', 'Inativo'):
        conn.close(); return jsonify({'error': f'Veículo com status "{vei["Status"]}" não pode ser vendido'}), 400

    # Gerar número da venda
    c.execute("SELECT COUNT(*) FROM vendas_frota")
    seq = (c.fetchone()[0] or 0) + 1
    nvenda = f"VDF{seq:04d}"

    # Dados do comprador
    id_comprador    = d.get('ID_Comprador')
    comprador_nome  = (d.get('CompradorNome') or '').strip()
    comprador_cpf   = (d.get('CompradorCPFCNPJ') or '').strip()
    comprador_end   = (d.get('CompradorEndereco') or '').strip()
    comprador_cid   = (d.get('CompradorCidade') or '').strip()
    comprador_est   = (d.get('CompradorEstado') or '').strip()
    if id_comprador:
        c.execute("SELECT Razao, CNPJouCPF, Endereco, Cidade, Estado FROM clientes WHERE ID=?", (id_comprador,))
        cli = c.fetchone()
        if cli:
            comprador_nome = comprador_nome or cli['Razao'] or ''
            comprador_cpf  = comprador_cpf  or cli['CNPJouCPF'] or ''
            comprador_end  = comprador_end  or cli['Endereco'] or ''
            comprador_cid  = comprador_cid  or cli['Cidade'] or ''
            comprador_est  = comprador_est  or cli['Estado'] or ''

    vlr_venda  = float(d.get('ValorVenda') or 0)
    vlr_custo  = float(vei['Valor'] or 0)
    dt_venda   = (d.get('DataVenda') or date.today().isoformat())[:10]
    cond       = d.get('CondicaoPagamento', 'A Vista')
    n_parc     = max(1, int(d.get('NumeroParcelas') or 1)) if cond == 'Parcelado' else 1
    dt_prim    = (d.get('DataPrimeiraParcela') or dt_venda)[:10]
    id_port    = d.get('IdPortador')
    nf_saida   = (d.get('NFSaida') or '').strip()
    obs        = (d.get('Observacao') or '').strip()

    if vlr_venda <= 0:
        conn.close(); return jsonify({'error': 'Valor de venda deve ser maior que zero'}), 400

    # Inserir cabeçalho da venda
    c.execute("""INSERT INTO vendas_frota
                 (NVenda, ID_Veiculo, ID_Comprador, CompradorNome, CompradorCPFCNPJ,
                  CompradorEndereco, CompradorCidade, CompradorEstado,
                  DataVenda, ValorVenda, ValorCusto, NFSaida,
                  CondicaoPagamento, NumeroParcelas, DataPrimeiraParcela,
                  IdPortador, Status, NLancamento, Observacao)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (nvenda, id_veiculo, id_comprador, comprador_nome, comprador_cpf,
               comprador_end, comprador_cid, comprador_est,
               dt_venda, vlr_venda, vlr_custo, nf_saida,
               cond, n_parc, dt_prim, id_port,
               'Quitado' if cond == 'A Vista' else 'Pendente',
               nvenda, obs))
    id_venda = c.lastrowid

    # Gerar contas a receber (parcelas)
    # Suporte a parcelas customizadas (mistas: avulsas + séries)
    parcelas_custom = d.get('Parcelas')  # lista de {descricao, valor, data_venc, numero, total}
    if parcelas_custom and isinstance(parcelas_custom, list) and len(parcelas_custom) > 0:
        total_parc = len(parcelas_custom)
        for p in parcelas_custom:
            p_vlr  = round(float(p.get('valor', 0)), 2)
            p_venc = (p.get('data_venc') or dt_venda)[:10]
            p_num  = int(p.get('numero', 1))
            p_desc = p.get('descricao') or f"Venda frota {nvenda} — {vei['Placa']} {vei['Modelo']} ({p_num}/{total_parc})"
            c.execute("""INSERT INTO contas_receber
                         (Descricao, ID_Veiculo, ID_Cliente, Parcela, TotalParcelas,
                          Vencimento, Valor, VlrRecebido, VlrPendente,
                          Status, IdPortador, Origem, Observacao)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (p_desc, id_veiculo, id_comprador, p_num, total_parc,
                       p_venc, p_vlr, 0, p_vlr,
                       'Aberto', id_port, 'VendaFrota', obs))
        # Atualizar NumeroParcelas no cabeçalho
        c.execute("UPDATE vendas_frota SET NumeroParcelas=? WHERE ID=?", (total_parc, id_venda))
    else:
        # Fallback: parcelas iguais (comportamento antigo)
        vlr_parc = round(vlr_venda / n_parc, 2)
        try:
            dt0 = date.fromisoformat(dt_prim)
        except Exception:
            dt0 = date.today()
        for i in range(n_parc):
            venc  = dt0 + timedelta(days=30 * i)
            vlr_p = vlr_parc if i < n_parc - 1 else round(vlr_venda - vlr_parc * (n_parc - 1), 2)
            c.execute("""INSERT INTO contas_receber
                         (Descricao, ID_Veiculo, ID_Cliente, Parcela, TotalParcelas,
                          Vencimento, Valor, VlrRecebido, VlrPendente,
                          Status, IdPortador, Origem, Observacao)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (f"Venda frota {nvenda} — {vei['Placa']} {vei['Modelo']} ({i+1}/{n_parc})",
                       id_veiculo, id_comprador, i+1, n_parc,
                       str(venc), vlr_p, 0, vlr_p,
                       'Recebido' if cond == 'A Vista' else 'Aberto',
                       id_port, 'VendaFrota', obs))

    # Lançamento contábil — baixa do imobilizado e receita de alienação
    cfg_cc = _cfg_contas(c)
    nl = nvenda
    resultado = round(vlr_venda - vlr_custo, 2)
    id_imob   = cfg_cc.get('imobilizado')
    id_cr_cli = cfg_cc.get('clientes_loc') or cfg_cc.get('clientes_div')
    nome_imob = _nome_conta(c, id_imob) or 'Imobilizado — Frota'
    nome_cr   = _nome_conta(c, id_cr_cli) or 'Contas a Receber'
    desc_hist = f"Venda veículo {vei['Placa']} — {vei['Modelo']} NF {nf_saida or 'S/N'} — {nvenda}"

    entradas = []
    # D: Caixa/Banco ou Contas a Receber = valor da venda
    entradas.append({'dc': 'D', 'id_conta': id_cr_cli,
                     'conta_nome': nome_cr, 'valor': vlr_venda,
                     'subtipo': 'VendaFrota',
                     'historico': desc_hist + ' — a receber'})
    # C: Imobilizado = valor de custo (baixa)
    if vlr_custo > 0:
        entradas.append({'dc': 'C', 'id_conta': id_imob,
                         'conta_nome': nome_imob, 'valor': vlr_custo,
                         'subtipo': 'BaixaImobilizado',
                         'historico': desc_hist + ' — baixa imobilizado'})
    # C/D: Resultado da alienação
    if resultado > 0:
        id_ganho = cfg_cc.get('rec_multa_jur')
        nome_ganho = _nome_conta(c, id_ganho) or 'Ganho na Alienação de Bens'
        entradas.append({'dc': 'C', 'id_conta': id_ganho,
                         'conta_nome': nome_ganho, 'valor': resultado,
                         'subtipo': 'GanhoAlienacao',
                         'historico': desc_hist + f' — ganho R$ {resultado:.2f}'})
    elif resultado < 0:
        id_perda = cfg_cc.get('desp_multa_jur')
        nome_perda = _nome_conta(c, id_perda) or 'Perda na Alienação de Bens'
        entradas.append({'dc': 'D', 'id_conta': id_perda,
                         'conta_nome': nome_perda, 'valor': abs(resultado),
                         'subtipo': 'PerdaAlienacao',
                         'historico': desc_hist + f' — perda R$ {abs(resultado):.2f}'})

    _lancar_razao(c, None, nl, dt_venda, entradas, 'VendaFrota',
                  id_origem=id_venda, id_veiculo=id_veiculo, id_cliente=id_comprador)

    # Lançar no mov_caixa_banco se à vista
    if cond == 'A Vista' and id_port:
        c.execute("""INSERT INTO mov_caixa_banco
                     (NLancamento, DataMovimento, Valor, IdPortador, FormaDePgto,
                      IdVeiculo, IdCouF, Descricao, Tipo, Origem)
                     VALUES (?,?,?,?,?,?,?,?,?,?)""",
                  (nl, dt_venda, vlr_venda, id_port, 'À Vista',
                   id_veiculo, id_comprador,
                   desc_hist, 'Receita', 'VendaFrota'))

    # Atualizar status do veículo → Vendido
    c.execute("""UPDATE veiculos SET Status='Inativo', DataVenda=?, ValorVenda=?, CompradorNome=?
                 WHERE ID=?""",
              (dt_venda, vlr_venda, comprador_nome, id_veiculo))

    conn.commit(); conn.close()
    return jsonify({'id': id_venda, 'NVenda': nvenda, 'message': 'Venda registrada com sucesso'})


@app.route('/api/vendas_frota/<int:id>', methods=['GET', 'PUT', 'DELETE'])
def venda_frota_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("""
            SELECT vf.*,
                   v.Placa, v.Modelo, v.Marca, v.AnoFab, v.AnoModelo,
                   v.TipoVeiculo, v.Segmento, v.Chassis, v.Renavan, v.Cor,
                   v.Valor ValorCompra, v.NF NFCompra, v.DataFaturamento,
                   v.FornecedorRazao, v.FornecedorCNPJ,
                   cl.Razao NomeCompradorCad, cl.CNPJouCPF CNPJCompradorCad,
                   cl.Email EmailComprador, cl.Telefone TelComprador,
                   cl.Endereco EndComprador, cl.Cidade CidComprador, cl.Estado EstComprador,
                   pt.Portador NomePortador
            FROM vendas_frota vf
            LEFT JOIN veiculos v ON vf.ID_Veiculo = v.ID
            LEFT JOIN clientes cl ON vf.ID_Comprador = cl.ID
            LEFT JOIN portadores pt ON vf.IdPortador = pt.ID
            WHERE vf.ID=?""", (id,))
        row = c.fetchone()
        if not row: conn.close(); return jsonify({'error': 'Não encontrado'}), 404
        venda = dict(row)
        # Parcelas
        c.execute("""SELECT * FROM contas_receber
                     WHERE Origem='VendaFrota' AND ID_Veiculo=? AND Descricao LIKE ?
                     ORDER BY Parcela""",
                  (venda['ID_Veiculo'], f"%{venda['NVenda']}%"))
        venda['parcelas'] = [dict(r) for r in c.fetchall()]
        conn.close()
        return jsonify(venda)

    if request.method == 'PUT':
        d = request.get_json(force=True, silent=True) or {}
        c.execute("""UPDATE vendas_frota SET Observacao=?, NFSaida=?
                     WHERE ID=?""",
                  (d.get('Observacao',''), d.get('NFSaida',''), id))
        conn.commit(); conn.close()
        return jsonify({'ok': True})

    if request.method == 'DELETE':
        c.execute("SELECT * FROM vendas_frota WHERE ID=?", (id,))
        vf = c.fetchone()
        if not vf: conn.close(); return jsonify({'error': 'Não encontrado'}), 404
        if vf['Status'] == 'Quitado':
            conn.close(); return jsonify({'error': 'Venda quitada não pode ser cancelada'}), 400
        # Reverter status do veículo
        c.execute("UPDATE veiculos SET Status='A venda', DataVenda=NULL, ValorVenda=0, CompradorNome='' WHERE ID=?",
                  (vf['ID_Veiculo'],))
        # Remover parcelas
        c.execute("DELETE FROM contas_receber WHERE Origem='VendaFrota' AND ID_Veiculo=? AND Descricao LIKE ?",
                  (vf['ID_Veiculo'], f"%{vf['NVenda']}%"))
        # Remover lançamentos razão
        c.execute("DELETE FROM livro_razao WHERE NLancamento=? AND Origem='VendaFrota'", (vf['NVenda'],))
        c.execute("DELETE FROM mov_caixa_banco WHERE NLancamento=? AND Origem='VendaFrota'", (vf['NVenda'],))
        c.execute("UPDATE vendas_frota SET Status='Cancelado' WHERE ID=?", (id,))
        conn.commit(); conn.close()
        return jsonify({'ok': True, 'message': 'Venda cancelada'})


@app.route('/api/vendas_frota/<int:id>/receber_parcela', methods=['POST'])
def receber_parcela_venda(id):
    conn = get_db(); c = conn.cursor()
    d = request.get_json(force=True, silent=True) or {}
    id_parcela = d.get('id_parcela')
    dt_rec     = (d.get('data_recebimento') or date.today().isoformat())[:10]
    id_port    = d.get('id_portador')
    obs        = d.get('observacao', '')

    c.execute("SELECT * FROM contas_receber WHERE ID=?", (id_parcela,))
    parc = c.fetchone()
    if not parc:
        conn.close(); return jsonify({'error': 'Parcela não encontrada'}), 404
    if parc['Status'] == 'Recebido':
        conn.close(); return jsonify({'error': 'Parcela já recebida'}), 400

    vlr = float(parc['VlrPendente'] or parc['Valor'] or 0)
    c.execute("""UPDATE contas_receber
                 SET Status='Recebido', Recebimento=?, VlrRecebido=?, VlrPendente=0, IdPortador=?
                 WHERE ID=?""", (dt_rec, vlr, id_port, id_parcela))

    # Lançar movimentação de caixa
    c.execute("SELECT NVenda, ID_Veiculo FROM vendas_frota WHERE ID=?", (id,))
    vf = c.fetchone()
    if vf and id_port:
        nl = f"{vf['NVenda']}-P{parc['Parcela']:02d}"
        c.execute("""INSERT INTO mov_caixa_banco
                     (NLancamento, DataMovimento, Valor, IdPortador, FormaDePgto,
                      IdVeiculo, Descricao, Tipo, Origem)
                     VALUES (?,?,?,?,?,?,?,?,?)""",
                  (nl, dt_rec, vlr, id_port, 'Recebimento',
                   vf['ID_Veiculo'], parc['Descricao'], 'Receita', 'VendaFrota'))

    # Verificar se todas as parcelas estão quitadas → marcar venda como Quitada
    c.execute("SELECT COUNT(*) FROM contas_receber WHERE Origem='VendaFrota' AND ID_Veiculo=? AND Status!='Recebido' AND Descricao LIKE ?",
              (parc['ID_Veiculo'], f"%{vf['NVenda'] if vf else ''}%"))
    pendentes = c.fetchone()[0]
    if pendentes == 0:
        c.execute("UPDATE vendas_frota SET Status='Quitado' WHERE ID=?", (id,))

    conn.commit(); conn.close()
    return jsonify({'ok': True, 'vlr_recebido': vlr})


# ── PDF do Contrato/Recibo de Venda ──────────────────────────────────────────
def _venda_pdf_html(vf, cfg):
    """Gera HTML do Contrato de Venda para xhtml2pdf."""
    def fmtBR(v):
        try: return f"R$ {float(v):,.2f}".replace(',','X').replace('.',',').replace('X','.')
        except: return "R$ 0,00"
    def fmtD(s):
        try:
            from datetime import datetime as _dt
            return _dt.strptime(str(s)[:10], '%Y-%m-%d').strftime('%d/%m/%Y')
        except: return s or '—'
    def ext(v):
        """Valor por extenso (simplificado)."""
        try:
            from math import floor
            v = float(v)
            reais = int(floor(v))
            centavos = round((v - reais) * 100)
            unidades = ['','um','dois','três','quatro','cinco','seis','sete','oito','nove','dez',
                        'onze','doze','treze','quatorze','quinze','dezesseis','dezessete','dezoito','dezenove']
            dezenas  = ['','','vinte','trinta','quarenta','cinquenta','sessenta','setenta','oitenta','noventa']
            centenas = ['','cem','duzentos','trezentos','quatrocentos','quinhentos',
                        'seiscentos','setecentos','oitocentos','novecentos']
            def n3(n):
                c3 = n // 100; n -= c3*100; d2 = n // 10; u1 = n % 10
                p = []
                if c3: p.append('cem' if c3==1 and n==0 else centenas[c3])
                if d2 >= 2: p.append(dezenas[d2] + (f' e {unidades[u1]}' if u1 else ''))
                elif d2 == 1: p.append(unidades[n])
                elif u1: p.append(unidades[u1])
                return ' e '.join(p) if p else ''
            mi = reais // 1000000; mi_r = reais % 1000000
            mil = mi_r // 1000; rem = mi_r % 1000
            parts = []
            if mi: parts.append(n3(mi) + (' milhão' if mi==1 else ' milhões'))
            if mil: parts.append(n3(mil) + ' mil')
            if rem: parts.append(n3(rem))
            r_ext = ' e '.join(parts) if parts else 'zero'
            txt = r_ext + (' real' if reais == 1 else ' reais')
            if centavos: txt += f' e {n3(centavos)} centavos'
            return txt.capitalize()
        except: return ''

    cond_txt = {'A Vista': 'à vista', 'Parcelado': f'parcelado em {vf.get("NumeroParcelas",1)}x', 'Financiado': 'financiado'}.get(vf.get('CondicaoPagamento','A Vista'), '')
    logo_html = ''
    if cfg.get('LogoBase64') and len(cfg.get('LogoBase64','')) < 200000:
        mt = cfg.get('LogoMimeType','image/jpeg')
        logo_html = f'<img src="data:{mt};base64,{cfg["LogoBase64"]}" width="120" height="50" style="width:120px;height:50px;object-fit:contain;">'
    else:
        logo_html = f'<strong style="font-size:16px;color:#1a4a8a">{cfg.get("NomeEmpresa","")}</strong>'

    # Parcelas table
    parc_rows = ''
    for p in vf.get('parcelas', []):
        status_style = 'color:#1a6b3a;font-weight:700' if p.get('Status')=='Recebido' else 'color:#b45309'
        parc_rows += f"""<tr>
            <td style="text-align:center">{p.get('Parcela','')}/{p.get('TotalParcelas','')}</td>
            <td>{fmtD(p.get('Vencimento',''))}</td>
            <td style="text-align:right;font-weight:600">{fmtBR(p.get('Valor',0))}</td>
            <td style="text-align:center;{status_style}">{p.get('Status','')}</td>
        </tr>"""

    resultado = float(vf.get('ValorVenda',0)) - float(vf.get('ValorCusto',0))

    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head><meta charset="UTF-8">
<style>
  *{{margin:0;padding:0;box-sizing:border-box}}
  body{{font-family:Arial,sans-serif;font-size:11px;color:#222;background:#fff}}
  .page{{width:794px;margin:0 auto;padding:28px 32px}}
  .header{{border-bottom:3px solid #1a4a8a;padding-bottom:10px;margin-bottom:14px;overflow:hidden}}
  .header-left{{float:left}}.header-right{{float:right;text-align:right}}
  .header-right h1{{font-size:20px;color:#1a4a8a;font-weight:700;margin:0}}
  .header-right p{{font-size:11px;color:#555;margin:2px 0 0}}
  .clear{{clear:both}}
  .section{{background:#f8f8f8;border:1px solid #ddd;border-radius:4px;padding:8px 12px;margin-bottom:8px}}
  .section-title{{font-size:9px;font-weight:700;color:#1a4a8a;letter-spacing:1px;text-transform:uppercase;margin-bottom:5px}}
  .row2{{overflow:hidden;margin-bottom:8px}}
  .col-l{{float:left;width:49%}}.col-r{{float:right;width:49%}}
  table{{width:100%;border-collapse:collapse;margin-bottom:8px}}
  table thead th{{background:#1a4a8a;color:#fff;padding:6px 8px;font-size:10px;text-align:left}}
  table tbody td{{padding:5px 8px;border-bottom:1px solid #eee;vertical-align:middle;font-size:11px}}
  table tbody tr:nth-child(even){{background:#f4f4f4}}
  .totals{{background:#fff;border:1px solid #ccc;border-radius:4px;padding:8px 12px;margin-bottom:8px}}
  .total-row{{overflow:hidden;padding:3px 0;font-size:11px}}
  .total-row span:first-child{{float:left}}.total-row span:last-child{{float:right}}
  .total-row.main{{font-size:14px;font-weight:700;color:#1a4a8a;border-top:2px solid #1a4a8a;margin-top:4px;padding-top:6px}}
  .ext-box{{background:#eef2ff;border:1px solid #a5b4fc;border-radius:4px;padding:6px 12px;margin-bottom:8px;font-style:italic;color:#3730a3}}
  .clause{{font-size:10px;color:#444;line-height:1.6;margin-bottom:6px}}
  .clause strong{{color:#1a4a8a}}
  .sign-row{{overflow:hidden;margin-top:24px}}
  .sign-box{{float:left;width:44%;margin-right:6%}}
  .sign-line{{border-top:1px solid #888;margin-top:32px;padding-top:4px;font-size:9px;color:#666;text-align:center}}
  .footer{{border-top:1px solid #ddd;margin-top:12px;padding-top:8px;font-size:9px;color:#888;text-align:center}}
  .badge-status{{display:inline-block;padding:2px 8px;border-radius:3px;font-size:9px;font-weight:700;letter-spacing:.5px}}
  .badge-quitado{{background:#d1fae5;color:#065f46}}.badge-pendente{{background:#fef3c7;color:#92400e}}
  .badge-cancelado{{background:#fee2e2;color:#991b1b}}
</style>
</head>
<body><div class="page">

  <div class="header">
    <div class="header-left">{logo_html}</div>
    <div class="header-right">
      <h1>CONTRATO DE COMPRA E VENDA</h1>
      <p>Nº <strong>{vf.get('NVenda','')}</strong></p>
      <p>Data: <strong>{fmtD(vf.get('DataVenda',''))}</strong></p>
      <p><span class="badge-status badge-{'quitado' if vf.get('Status')=='Quitado' else 'pendente' if vf.get('Status')=='Pendente' else 'cancelado'}">{vf.get('Status','').upper()}</span></p>
    </div>
    <div class="clear"></div>
  </div>

  <div class="row2">
    <div class="col-l">
      <div class="section">
        <div class="section-title">Vendedor (Empresa)</div>
        <strong>{cfg.get('NomeEmpresa','')}</strong><br>
        CNPJ: {cfg.get('CNPJ','')}<br>
        {cfg.get('Endereco','')}, {cfg.get('Numero','')} {(cfg.get('Complemento') or '').strip()}<br>
        {cfg.get('Bairro','')} — {cfg.get('Cidade','')}/{cfg.get('Estado','')} — CEP {cfg.get('CEP','')}<br>
        {cfg.get('NomeResponsavel','')} · {cfg.get('TelResponsavel','')}
      </div>
    </div>
    <div class="col-r">
      <div class="section">
        <div class="section-title">Comprador</div>
        <strong>{vf.get('CompradorNome','')}</strong><br>
        CPF/CNPJ: {vf.get('CompradorCPFCNPJ','') or '—'}<br>
        {vf.get('CompradorEndereco','') or '—'}<br>
        {vf.get('CompradorCidade','')}{('/' + vf.get('CompradorEstado','')) if vf.get('CompradorEstado') else ''}
      </div>
    </div>
    <div class="clear"></div>
  </div>

  <!-- VEÍCULO -->
  <div class="section">
    <div class="section-title">Dados do Veículo</div>
  </div>
  <table>
    <thead><tr>
      <th>Descrição</th><th>Placa</th><th>Chassi</th><th>Renavam</th>
      <th>Ano Fab/Mod</th><th>Cor</th><th>NF Saída</th>
    </tr></thead>
    <tbody><tr>
      <td><strong>{vf.get('Marca','')} {vf.get('Modelo','')}</strong><br>
          <small style="color:#666">{vf.get('TipoVeiculo','')} · {vf.get('Segmento','')}</small></td>
      <td style="font-weight:700;font-family:monospace;color:#1a4a8a">{vf.get('Placa','')}</td>
      <td style="font-size:10px">{vf.get('Chassis','') or '—'}</td>
      <td style="font-size:10px">{vf.get('Renavan','') or '—'}</td>
      <td style="text-align:center">{vf.get('AnoFab','')}/{vf.get('AnoModelo','')}</td>
      <td>{vf.get('Cor','') or '—'}</td>
      <td>{vf.get('NFSaida','') or '—'}</td>
    </tr></tbody>
  </table>

  <!-- VALORES -->
  <div class="totals">
    <div class="total-row"><span>Valor de aquisição (custo):</span><span style="color:#666">{fmtBR(vf.get('ValorCusto',0))}</span></div>
    <div class="total-row main"><span>VALOR DA VENDA:</span><span>{fmtBR(vf.get('ValorVenda',0))}</span></div>
    <div class="total-row" style="margin-top:6px"><span style="color:#666">Condição de pagamento:</span><span>{cond_txt}</span></div>
    {f'<div class="total-row"><span style="color:#666">Resultado (ganho/perda):</span><span style="color:{"#065f46" if resultado>=0 else "#991b1b"};font-weight:600">{("+" if resultado>=0 else "")}{fmtBR(resultado)}</span></div>' if vf.get('ValorCusto',0) > 0 else ''}
  </div>

  <div class="ext-box">Valor por extenso: <strong>{ext(vf.get('ValorVenda',0))}</strong></div>

  <!-- PARCELAS -->
  {'<table><thead><tr><th>Parcela</th><th>Vencimento</th><th style="text-align:right">Valor</th><th style="text-align:center">Status</th></tr></thead><tbody>' + parc_rows + '</tbody></table>' if parc_rows else ''}

  <!-- CLÁUSULAS -->
  <div class="section" style="margin-top:4px">
    <div class="section-title">Cláusulas e condições</div>
  </div>
  <div class="clause"><strong>Cláusula 1ª — Objeto.</strong> O VENDEDOR transfere ao COMPRADOR o veículo descrito acima, livre e desembaraçado de quaisquer ônus, dívidas ou restrições, salvo indicação em contrário neste instrumento.</div>
  <div class="clause"><strong>Cláusula 2ª — Preço e pagamento.</strong> O preço certo e ajustado é de <strong>{fmtBR(vf.get('ValorVenda',0))}</strong> ({ext(vf.get('ValorVenda',0))}), a ser pago {cond_txt}, conforme parcelas acima.</div>
  <div class="clause"><strong>Cláusula 3ª — Transferência e responsabilidade.</strong> A partir da data de assinatura deste contrato, o COMPRADOR assume todas as responsabilidades sobre o veículo, incluindo tributos, multas e encargos incidentes.</div>
  <div class="clause"><strong>Cláusula 4ª — Foro.</strong> Fica eleito o foro da comarca de {cfg.get('Cidade','')}/{cfg.get('Estado','')}, com renúncia a qualquer outro por mais privilegiado que seja, para dirimir quaisquer dúvidas oriundas deste instrumento.</div>
  {f'<div class="clause"><strong>Observações:</strong> {vf.get("Observacao","")}</div>' if vf.get('Observacao') else ''}

  <p style="margin:10px 0 4px;font-size:10px;color:#666;text-align:center">{cfg.get('Cidade','')}/{cfg.get('Estado','')}, {fmtD(vf.get('DataVenda',''))}</p>

  <div class="sign-row">
    <div class="sign-box">
      <div class="sign-line">{cfg.get('NomeEmpresa','')}<br>CNPJ: {cfg.get('CNPJ','')}<br>Vendedor</div>
    </div>
    <div class="sign-box">
      <div class="sign-line">{vf.get('CompradorNome','')}<br>CPF/CNPJ: {vf.get('CompradorCPFCNPJ','') or '—'}<br>Comprador</div>
    </div>
  </div>

  <div class="footer">
    Contrato de Compra e Venda {vf.get('NVenda','')} · Gerado pelo sistema RentGest Pro · {cfg.get('NomeEmpresa','')} · CNPJ {cfg.get('CNPJ','')}
  </div>
</div></body></html>"""
    return html


@app.route('/api/vendas_frota/<int:id>/pdf', methods=['GET'])
def venda_frota_pdf(id):
    conn = get_db(); c = conn.cursor()
    c.execute("""
        SELECT vf.*,
               v.Placa, v.Modelo, v.Marca, v.AnoFab, v.AnoModelo,
               v.TipoVeiculo, v.Segmento, v.Chassis, v.Renavan, v.Cor
        FROM vendas_frota vf
        LEFT JOIN veiculos v ON vf.ID_Veiculo = v.ID
        WHERE vf.ID=?""", (id,))
    row = c.fetchone()
    if not row: conn.close(); return jsonify({'error': 'Não encontrado'}), 404
    vf = dict(row)
    c.execute("""SELECT * FROM contas_receber
                 WHERE Origem='VendaFrota' AND ID_Veiculo=? AND Descricao LIKE ?
                 ORDER BY Parcela""", (vf['ID_Veiculo'], f"%{vf['NVenda']}%"))
    vf['parcelas'] = [dict(r) for r in c.fetchall()]
    cfg = dict(conn.execute("SELECT * FROM config_empresa LIMIT 1").fetchone() or {})
    conn.close()
    html = _venda_pdf_html(vf, cfg)
    try:
        from xhtml2pdf import pisa
        pdf_buf = io.BytesIO()
        pisa_status = pisa.CreatePDF(html, dest=pdf_buf, encoding='utf-8')
        if pisa_status.err:
            return jsonify({'error': 'Erro ao gerar PDF'}), 500
        pdf_bytes = pdf_buf.getvalue()
    except Exception as e:
        return jsonify({'error': f'Erro ao gerar PDF: {e}'}), 500
    fname = f"Contrato-Venda-{vf['NVenda']}-{vf.get('Placa','')}.pdf"
    return send_file(io.BytesIO(pdf_bytes), mimetype='application/pdf',
                     as_attachment=True, download_name=fname)


@app.route('/api/vendas_frota/<int:id>/email', methods=['POST'])
def venda_frota_email(id):
    d = request.get_json(force=True, silent=True) or {}
    smtp_cfg = d.get('smtp', {})
    conn = get_db(); c = conn.cursor()
    c.execute("""
        SELECT vf.*,
               v.Placa, v.Modelo, v.Marca, v.AnoFab, v.AnoModelo,
               v.TipoVeiculo, v.Segmento, v.Chassis, v.Renavan, v.Cor,
               cl.Email EmailComprador, cl.Telefone TelComprador
        FROM vendas_frota vf
        LEFT JOIN veiculos v ON vf.ID_Veiculo = v.ID
        LEFT JOIN clientes cl ON vf.ID_Comprador = cl.ID
        WHERE vf.ID=?""", (id,))
    row = c.fetchone()
    if not row: conn.close(); return jsonify({'error': 'Não encontrado'}), 404
    vf = dict(row)
    c.execute("""SELECT * FROM contas_receber
                 WHERE Origem='VendaFrota' AND ID_Veiculo=? AND Descricao LIKE ?
                 ORDER BY Parcela""", (vf['ID_Veiculo'], f"%{vf['NVenda']}%"))
    vf['parcelas'] = [dict(r) for r in c.fetchall()]
    cfg = dict(conn.execute("SELECT * FROM config_empresa LIMIT 1").fetchone() or {})
    conn.close()

    email_to = d.get('email_to') or vf.get('EmailComprador','').strip()
    if not email_to:
        return jsonify({'error': 'Comprador sem e-mail cadastrado'}), 400

    html = _venda_pdf_html(vf, cfg)
    try:
        from xhtml2pdf import pisa
        pdf_buf = io.BytesIO()
        pisa.CreatePDF(html, dest=pdf_buf, encoding='utf-8')
        pdf_bytes = pdf_buf.getvalue()
    except Exception as e:
        return jsonify({'error': f'Erro ao gerar PDF: {e}'}), 500

    fname = f"Contrato-Venda-{vf['NVenda']}-{vf.get('Placa','')}.pdf"

    def fmtBR(v):
        try: return f"R$ {float(v):,.2f}".replace(',','X').replace('.',',').replace('X','.')
        except: return "R$ 0,00"

    corpo = f"""Prezado(a) {vf.get('CompradorNome','')},

Segue em anexo o Contrato de Compra e Venda referente ao veículo abaixo:

  Veículo : {vf.get('Marca','')} {vf.get('Modelo','')}
  Placa   : {vf.get('Placa','')}
  Nº Venda: {vf.get('NVenda','')}
  Valor   : {fmtBR(vf.get('ValorVenda',0))}
  Condição: {vf.get('CondicaoPagamento','')}

Em caso de dúvidas, entre em contato conosco.

Atenciosamente,
{cfg.get('NomeEmpresa','')}
{cfg.get('Telefone','')} | {cfg.get('Email','')}
"""
    import smtplib
    from email.mime.multipart import MIMEMultipart
    from email.mime.text      import MIMEText
    from email.mime.application import MIMEApplication

    msg = MIMEMultipart()
    msg['Subject'] = f"Contrato de Compra e Venda — {vf.get('NVenda','')} — {vf.get('Placa','')}"
    msg['From']    = smtp_cfg.get('from', cfg.get('Email',''))
    msg['To']      = email_to
    msg.attach(MIMEText(corpo, 'plain', 'utf-8'))
    pdf_part = MIMEApplication(pdf_bytes, Name=fname)
    pdf_part['Content-Disposition'] = f'attachment; filename="{fname}"'
    msg.attach(pdf_part)

    try:
        host  = smtp_cfg.get('host','smtp.gmail.com')
        port  = int(smtp_cfg.get('port', 587))
        user  = smtp_cfg.get('user','')
        pwd   = smtp_cfg.get('password','')
        with smtplib.SMTP(host, port, timeout=15) as srv:
            srv.starttls()
            if user: srv.login(user, pwd)
            srv.sendmail(msg['From'], email_to, msg.as_bytes())
        return jsonify({'ok': True, 'email_to': email_to})
    except Exception as e:
        return jsonify({'error': f'Erro ao enviar e-mail: {e}'}), 500





# ═══════════════════════════════════════════════════════════════════════════════
# MÓDULO MANUTENÇÃO DE FROTA
# ═══════════════════════════════════════════════════════════════════════════════
import os as _os
