# -*- coding: utf-8 -*-
# ═══════════════════════════════════════════════
# RentGest Pro — routes_manutencao
# Importado pelo app_core.py via register_routes()
# ═══════════════════════════════════════════════
from flask import request, jsonify, send_file
import sqlite3, os
from datetime import date, datetime

# Funções compartilhadas são importadas do core
# from app_core import app, get_db, fetch_close, _cfg_contas, _lancar_razao, _nome_conta

@app.route('/manutencao')
@app.route('/manutencao/')
def manutencao_index():
    return send_from_directory('static', 'manutencao.html')

# ── Dashboard ─────────────────────────────────────────────────────────────────
@app.route('/api/manut/dashboard', methods=['GET'])
def manut_dashboard():
    conn = get_db(); c = conn.cursor()
    periodo = request.args.get('periodo', 'mes')
    from datetime import datetime as _dt, timedelta as _td
    hoje = date.today()
    if periodo == 'hoje':
        dt_ini = hoje.isoformat()
    elif periodo == 'semana':
        dt_ini = (hoje - _td(days=7)).isoformat()
    elif periodo == 'ano':
        dt_ini = hoje.replace(month=1, day=1).isoformat()
    else:
        dt_ini = hoje.replace(day=1).isoformat()
    dt_fim = hoje.isoformat()

    c.execute("SELECT COUNT(*) FROM manut_ordens WHERE Status NOT IN ('Concluída','Cancelada')")
    os_abertas = c.fetchone()[0]
    c.execute("SELECT COUNT(DISTINCT ID_Veiculo) FROM manut_ordens WHERE Status NOT IN ('Concluída','Cancelada')")
    veics_manut = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(CustoTotal),0) FROM manut_ordens WHERE DataEntrada>=? AND DataEntrada<=?", (dt_ini, dt_fim))
    custo_periodo = round(c.fetchone()[0], 2)

    # Alertas ativos (documentos vencendo + planos vencidos)
    c.execute("""SELECT COUNT(*) FROM manut_documentos
                 WHERE Status='Vigente' AND DataVencimento IS NOT NULL
                 AND date(DataVencimento) <= date('now','+30 days')""")
    docs_vencendo = c.fetchone()[0]

    c.execute("""SELECT o.*, v.Placa, v.Modelo, v.Marca, t.Nome TipoNome, t.Cor TipoCor,
                        cl.Razao FornecedorNome
                 FROM manut_ordens o
                 LEFT JOIN veiculos v ON o.ID_Veiculo=v.ID
                 LEFT JOIN manut_tipos t ON o.ID_TipoManut=t.ID
                 LEFT JOIN clientes cl ON o.ID_Fornecedor=cl.ID
                 WHERE o.Status NOT IN ('Concluída','Cancelada')
                 ORDER BY o.DataEntrada DESC LIMIT 10""")
    em_manut = [dict(r) for r in c.fetchall()]

    c.execute("""SELECT p.*, v.Placa, v.Modelo
                 FROM manut_planos p LEFT JOIN veiculos v ON p.ID_Veiculo=v.ID
                 WHERE p.Ativo=1
                 ORDER BY CASE
                   WHEN p.ProximaExecucaoData < date('now') THEN 0
                   WHEN p.ProximaExecucaoData < date('now','+7 days') THEN 1
                   ELSE 2 END, p.ProximaExecucaoData LIMIT 8""")
    proximas = [dict(r) for r in c.fetchall()]

    c.execute("""SELECT v.Placa, v.Modelo, COALESCE(SUM(o.CustoTotal),0) total
                 FROM manut_ordens o JOIN veiculos v ON o.ID_Veiculo=v.ID
                 WHERE o.DataEntrada>=? AND o.DataEntrada<=?
                 GROUP BY o.ID_Veiculo ORDER BY total DESC LIMIT 5""", (dt_ini, dt_fim))
    top_custos = [dict(r) for r in c.fetchall()]

    c.execute("""SELECT t.Nome, COALESCE(SUM(o.CustoTotal),0) total
                 FROM manut_ordens o LEFT JOIN manut_tipos t ON o.ID_TipoManut=t.ID
                 WHERE o.DataEntrada>=? AND o.DataEntrada<=?
                 GROUP BY o.ID_TipoManut ORDER BY total DESC""", (dt_ini, dt_fim))
    custo_tipo = [dict(r) for r in c.fetchall()]

    conn.close()
    return jsonify({
        'os_abertas': os_abertas, 'veics_manut': veics_manut,
        'custo_periodo': custo_periodo, 'docs_vencendo': docs_vencendo,
        'em_manut': em_manut, 'proximas': proximas,
        'top_custos': top_custos, 'custo_tipo': custo_tipo
    })

# ── Ordens de Serviço ─────────────────────────────────────────────────────────
@app.route('/api/manut/ordens', methods=['GET','POST'])
def manut_ordens():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        q = request.args.get('q','')
        status = request.args.get('status','')
        tipo = request.args.get('tipo','')
        sql = """SELECT o.*, v.Placa, v.Modelo, v.Marca, t.Nome TipoNome, t.Cor TipoCor,
                        cl.Razao FornecedorNome
                 FROM manut_ordens o
                 LEFT JOIN veiculos v ON o.ID_Veiculo=v.ID
                 LEFT JOIN manut_tipos t ON o.ID_TipoManut=t.ID
                 LEFT JOIN clientes cl ON o.ID_Fornecedor=cl.ID
                 WHERE 1=1"""
        params = []
        if q: sql += " AND (v.Placa LIKE ? OR o.NumOS LIKE ? OR v.Modelo LIKE ?)"; params += [f'%{q}%']*3
        if status: sql += " AND o.Status=?"; params.append(status)
        if tipo: sql += " AND o.ID_TipoManut=?"; params.append(int(tipo))
        sql += " ORDER BY o.DataEntrada DESC, o.ID DESC"
        c.execute(sql, params)
        rows = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(rows)

    d = request.get_json(force=True, silent=True) or {}
    # Gerar número da OS
    c.execute("SELECT COUNT(*) FROM manut_ordens")
    seq = (c.fetchone()[0] or 0) + 1
    num_os = d.get('NumOS') or f"OS-{seq:04d}"
    vlr_mo = round(float(d.get('CustoMaoObra',0) or 0), 2)
    vlr_pc = round(float(d.get('CustoPecas',0) or 0), 2)
    vlr_ou = round(float(d.get('CustoOutros',0) or 0), 2)
    total  = round(vlr_mo + vlr_pc + vlr_ou, 2)
    c.execute("""INSERT INTO manut_ordens
                 (NumOS,ID_Veiculo,ID_TipoManut,ID_Fornecedor,Prioridade,Status,
                  KmEntrada,DataEntrada,DataPrevisao,DescProblema,Diagnostico,
                  ResponsavelInterno,CustoMaoObra,CustoPecas,CustoOutros,CustoTotal,Observacao)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (num_os, d.get('ID_Veiculo'), d.get('ID_TipoManut'),
               d.get('ID_Fornecedor'), d.get('Prioridade','Normal'),
               d.get('Status','Aberta'),
               float(d.get('KmEntrada',0) or 0),
               d.get('DataEntrada') or date.today().isoformat(),
               d.get('DataPrevisao'), d.get('DescProblema',''),
               d.get('Diagnostico',''), d.get('ResponsavelInterno',''),
               vlr_mo, vlr_pc, vlr_ou, total, d.get('Observacao','')))
    id_os = c.lastrowid
    # Se OS aberta → veículo como Em manutenção
    if d.get('Status') not in ('Concluída','Cancelada'):
        c.execute("UPDATE veiculos SET Status='Manutencao' WHERE ID=? AND Status='Disponivel'",
                  (d.get('ID_Veiculo'),))
    conn.commit(); conn.close()
    return jsonify({'id': id_os, 'NumOS': num_os, 'message': 'OS criada'})

@app.route('/api/manut/ordens/<int:id>', methods=['GET','PUT','DELETE'])
def manut_ordem_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("""SELECT o.*, v.Placa, v.Modelo, v.Marca, v.KmAtual,
                            t.Nome TipoNome, t.Cor TipoCor,
                            cl.Razao FornecedorNome, cl.Telefone FornecedorTel
                     FROM manut_ordens o
                     LEFT JOIN veiculos v ON o.ID_Veiculo=v.ID
                     LEFT JOIN manut_tipos t ON o.ID_TipoManut=t.ID
                     LEFT JOIN clientes cl ON o.ID_Fornecedor=cl.ID
                     WHERE o.ID=?""", (id,))
        row = c.fetchone()
        if not row: conn.close(); return jsonify({'error':'Não encontrado'}),404
        os_d = dict(row)
        c.execute("SELECT * FROM manut_os_servicos WHERE ID_OS=? ORDER BY ID", (id,))
        os_d['servicos'] = [dict(r) for r in c.fetchall()]
        c.execute("SELECT * FROM manut_os_pecas WHERE ID_OS=? ORDER BY ID", (id,))
        os_d['pecas'] = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(os_d)

    if request.method == 'PUT':
        d = request.get_json(force=True, silent=True) or {}
        vlr_mo = round(float(d.get('CustoMaoObra',0) or 0), 2)
        vlr_pc = round(float(d.get('CustoPecas',0) or 0), 2)
        vlr_ou = round(float(d.get('CustoOutros',0) or 0), 2)
        total  = round(vlr_mo + vlr_pc + vlr_ou, 2)
        novo_status = d.get('Status','Aberta')
        c.execute("""UPDATE manut_ordens SET ID_TipoManut=?,ID_Fornecedor=?,Prioridade=?,
                     Status=?,KmEntrada=?,DataEntrada=?,DataPrevisao=?,DataConclusao=?,
                     DescProblema=?,Diagnostico=?,ResponsavelInterno=?,
                     CustoMaoObra=?,CustoPecas=?,CustoOutros=?,CustoTotal=?,Observacao=?
                     WHERE ID=?""",
                  (d.get('ID_TipoManut'), d.get('ID_Fornecedor'),
                   d.get('Prioridade','Normal'), novo_status,
                   float(d.get('KmEntrada',0) or 0),
                   d.get('DataEntrada'), d.get('DataPrevisao'),
                   d.get('DataConclusao'),
                   d.get('DescProblema',''), d.get('Diagnostico',''),
                   d.get('ResponsavelInterno',''),
                   vlr_mo, vlr_pc, vlr_ou, total, d.get('Observacao',''), id))
        # Restaurar status do veículo se OS concluída
        c.execute("SELECT ID_Veiculo FROM manut_ordens WHERE ID=?", (id,))
        vei_row = c.fetchone()
        if vei_row and novo_status in ('Concluída','Cancelada'):
            c.execute("""UPDATE veiculos SET Status='Disponivel'
                         WHERE ID=? AND Status='Manutencao'
                         AND NOT EXISTS (SELECT 1 FROM manut_ordens
                                         WHERE ID_Veiculo=? AND Status NOT IN ('Concluída','Cancelada') AND ID!=?)""",
                      (vei_row['ID_Veiculo'], vei_row['ID_Veiculo'], id))
        conn.commit(); conn.close(); return jsonify({'ok': True})

    c.execute("DELETE FROM manut_os_servicos WHERE ID_OS=?", (id,))
    c.execute("DELETE FROM manut_os_pecas WHERE ID_OS=?", (id,))
    c.execute("DELETE FROM manut_ordens WHERE ID=?", (id,))
    conn.commit(); conn.close(); return jsonify({'ok': True})

@app.route('/api/manut/ordens/<int:id>/servicos', methods=['GET','POST','DELETE'])
def manut_os_servicos(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM manut_os_servicos WHERE ID_OS=? ORDER BY ID", (id,))
        rows = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(rows)
    if request.method == 'DELETE':
        sid = request.args.get('sid')
        if sid: c.execute("DELETE FROM manut_os_servicos WHERE ID=? AND ID_OS=?", (sid, id))
        else:   c.execute("DELETE FROM manut_os_servicos WHERE ID_OS=?", (id,))
        conn.commit(); conn.close(); return jsonify({'ok': True})
    d = request.get_json(force=True, silent=True) or {}
    # Aceita lista ou objeto único
    items = d if isinstance(d, list) else [d]
    c.execute("DELETE FROM manut_os_servicos WHERE ID_OS=?", (id,))
    for it in items:
        c.execute("INSERT INTO manut_os_servicos (ID_OS,Descricao,Responsavel,CustoMaoObra) VALUES (?,?,?,?)",
                  (id, it.get('Descricao',''), it.get('Responsavel',''), float(it.get('CustoMaoObra',0) or 0)))
    conn.commit(); conn.close(); return jsonify({'ok': True})

@app.route('/api/manut/ordens/<int:id>/pecas', methods=['GET','POST'])
def manut_os_pecas(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM manut_os_pecas WHERE ID_OS=? ORDER BY ID", (id,))
        rows = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(rows)
    d = request.get_json(force=True, silent=True) or {}
    items = d if isinstance(d, list) else [d]
    c.execute("DELETE FROM manut_os_pecas WHERE ID_OS=?", (id,))
    for it in items:
        qtd = float(it.get('Quantidade',1) or 1)
        uni = float(it.get('VlrUnitario',0) or 0)
        c.execute("INSERT INTO manut_os_pecas (ID_OS,Descricao,Quantidade,VlrUnitario,VlrTotal) VALUES (?,?,?,?,?)",
                  (id, it.get('Descricao',''), qtd, uni, round(qtd*uni,2)))
    conn.commit(); conn.close(); return jsonify({'ok': True})

# ── Tipos de manutenção ───────────────────────────────────────────────────────
@app.route('/api/manut/tipos', methods=['GET','POST'])
def manut_tipos():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM manut_tipos WHERE Ativo=1 ORDER BY Nome")
        rows = [dict(r) for r in c.fetchall()]
        if not rows:
            defaults = [('Corretiva','#f59e0b'),('Preventiva','#1a8cff'),
                        ('Revisão de fábrica','#7c3aed'),('Recall','#e53935'),
                        ('Garantia','#00d994'),('Sinistro','#374151')]
            for nm, cor in defaults:
                c.execute("INSERT INTO manut_tipos (Nome,Cor) VALUES (?,?)", (nm, cor))
            conn.commit()
            c.execute("SELECT * FROM manut_tipos WHERE Ativo=1 ORDER BY Nome")
            rows = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(rows)
    d = request.get_json(force=True, silent=True) or {}
    c.execute("INSERT INTO manut_tipos (Nome,Descricao,Cor) VALUES (?,?,?)",
              (d.get('Nome',''), d.get('Descricao',''), d.get('Cor','#888780')))
    conn.commit(); id_ = c.lastrowid; conn.close()
    return jsonify({'id': id_})

@app.route('/api/manut/tipos/<int:id>', methods=['PUT','DELETE'])
def manut_tipo_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'DELETE':
        c.execute("UPDATE manut_tipos SET Ativo=0 WHERE ID=?", (id,))
        conn.commit(); conn.close(); return jsonify({'ok': True})
    d = request.get_json(force=True, silent=True) or {}
    c.execute("UPDATE manut_tipos SET Nome=?,Descricao=?,Cor=? WHERE ID=?",
              (d.get('Nome',''), d.get('Descricao',''), d.get('Cor','#888780'), id))
    conn.commit(); conn.close(); return jsonify({'ok': True})

# ── Planos Preventivos ────────────────────────────────────────────────────────
@app.route('/api/manut/planos', methods=['GET','POST'])
def manut_planos():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("""SELECT p.*, v.Placa, v.Modelo, v.Marca,
                            COALESCE(v.KmAtual,0) KmAtualVeiculo
                     FROM manut_planos p
                     LEFT JOIN veiculos v ON p.ID_Veiculo=v.ID
                     WHERE p.Ativo=1 ORDER BY p.Nome""")
        rows = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(rows)
    d = request.get_json(force=True, silent=True) or {}
    c.execute("""INSERT INTO manut_planos
                 (Nome,Descricao,ID_Veiculo,SegmentoNome,IntervaloKm,IntervaloDias,
                  ToleranciaKm,ToleranciaDias,UltimaExecucaoData,UltimaExecucaoKm,
                  ProximaExecucaoData,ProximaExecucaoKm)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
              (d.get('Nome',''), d.get('Descricao',''),
               d.get('ID_Veiculo'), d.get('SegmentoNome',''),
               float(d.get('IntervaloKm',0) or 0), int(d.get('IntervaloDias',0) or 0),
               float(d.get('ToleranciaKm',0) or 0), int(d.get('ToleranciaDias',0) or 0),
               d.get('UltimaExecucaoData'), float(d.get('UltimaExecucaoKm',0) or 0),
               d.get('ProximaExecucaoData'), float(d.get('ProximaExecucaoKm',0) or 0)))
    conn.commit(); id_ = c.lastrowid; conn.close()
    return jsonify({'id': id_})

@app.route('/api/manut/planos/<int:id>', methods=['GET','PUT','DELETE'])
def manut_plano_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'DELETE':
        c.execute("UPDATE manut_planos SET Ativo=0 WHERE ID=?", (id,))
        conn.commit(); conn.close(); return jsonify({'ok': True})
    if request.method == 'GET':
        c.execute("SELECT p.*, v.Placa, v.Modelo FROM manut_planos p LEFT JOIN veiculos v ON p.ID_Veiculo=v.ID WHERE p.ID=?", (id,))
        row = c.fetchone()
        conn.close()
        return jsonify(dict(row)) if row else (jsonify({'error':'Não encontrado'}), 404)
    d = request.get_json(force=True, silent=True) or {}
    c.execute("""UPDATE manut_planos SET Nome=?,Descricao=?,ID_Veiculo=?,SegmentoNome=?,
                 IntervaloKm=?,IntervaloDias=?,ToleranciaKm=?,ToleranciaDias=?,
                 UltimaExecucaoData=?,UltimaExecucaoKm=?,ProximaExecucaoData=?,ProximaExecucaoKm=?
                 WHERE ID=?""",
              (d.get('Nome',''), d.get('Descricao',''), d.get('ID_Veiculo'),
               d.get('SegmentoNome',''),
               float(d.get('IntervaloKm',0) or 0), int(d.get('IntervaloDias',0) or 0),
               float(d.get('ToleranciaKm',0) or 0), int(d.get('ToleranciaDias',0) or 0),
               d.get('UltimaExecucaoData'), float(d.get('UltimaExecucaoKm',0) or 0),
               d.get('ProximaExecucaoData'), float(d.get('ProximaExecucaoKm',0) or 0), id))
    conn.commit(); conn.close(); return jsonify({'ok': True})

# ── Pneus ────────────────────────────────────────────────────────────────────
@app.route('/api/manut/pneus', methods=['GET','POST'])
def manut_pneus():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM manut_pneus ORDER BY ID DESC")
        rows = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(rows)
    d = request.get_json(force=True, silent=True) or {}
    c.execute("""INSERT INTO manut_pneus (Marca,Modelo,Medida,DOT,NumSerie,KmVidaUtil,Status,Observacao)
                 VALUES (?,?,?,?,?,?,?,?)""",
              (d.get('Marca',''), d.get('Modelo',''), d.get('Medida',''),
               d.get('DOT',''), d.get('NumSerie',''),
               float(d.get('KmVidaUtil',80000) or 80000),
               d.get('Status','Estoque'), d.get('Observacao','')))
    conn.commit(); id_ = c.lastrowid; conn.close()
    return jsonify({'id': id_})

@app.route('/api/manut/pneus/<int:id>', methods=['GET','PUT'])
def manut_pneu_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM manut_pneus WHERE ID=?", (id,))
        row = c.fetchone()
        if not row: conn.close(); return jsonify({'error':'Não encontrado'}), 404
        pneu = dict(row)
        c.execute("SELECT * FROM manut_pneu_eventos WHERE ID_Pneu=? ORDER BY Data DESC LIMIT 10", (id,))
        pneu['eventos'] = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(pneu)
    d = request.get_json(force=True, silent=True) or {}
    c.execute("""UPDATE manut_pneus SET Marca=?,Modelo=?,Medida=?,DOT=?,NumSerie=?,
                 KmVidaUtil=?,Status=?,Observacao=? WHERE ID=?""",
              (d.get('Marca',''), d.get('Modelo',''), d.get('Medida',''),
               d.get('DOT',''), d.get('NumSerie',''),
               float(d.get('KmVidaUtil',80000) or 80000),
               d.get('Status','Estoque'), d.get('Observacao',''), id))
    conn.commit(); conn.close(); return jsonify({'ok': True})

@app.route('/api/manut/pneu_posicoes/<int:id_veiculo>', methods=['GET','POST'])
def manut_pneu_posicoes(id_veiculo):
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("""SELECT pp.*, p.Marca, p.Modelo, p.Medida, p.DOT, p.NumSerie,
                            p.KmVidaUtil, p.Status StatusPneu
                     FROM manut_pneu_posicoes pp
                     LEFT JOIN manut_pneus p ON pp.ID_Pneu=p.ID
                     WHERE pp.ID_Veiculo=? ORDER BY pp.Posicao""", (id_veiculo,))
        rows = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(rows)
    d = request.get_json(force=True, silent=True) or {}
    # Upsert posição
    c.execute("SELECT ID FROM manut_pneu_posicoes WHERE ID_Veiculo=? AND Posicao=?",
              (id_veiculo, d.get('Posicao','')))
    existing = c.fetchone()
    if existing:
        c.execute("UPDATE manut_pneu_posicoes SET ID_Pneu=?,KmInstalado=?,DataInstalacao=? WHERE ID=?",
                  (d.get('ID_Pneu'), float(d.get('KmInstalado',0) or 0),
                   d.get('DataInstalacao'), existing['ID']))
    else:
        c.execute("INSERT INTO manut_pneu_posicoes (ID_Veiculo,ID_Pneu,Posicao,KmInstalado,DataInstalacao) VALUES (?,?,?,?,?)",
                  (id_veiculo, d.get('ID_Pneu'), d.get('Posicao',''),
                   float(d.get('KmInstalado',0) or 0), d.get('DataInstalacao')))
    conn.commit(); conn.close(); return jsonify({'ok': True})

@app.route('/api/manut/pneu_eventos', methods=['GET','POST'])
def manut_pneu_eventos():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        id_pneu = request.args.get('id_pneu')
        id_vei  = request.args.get('id_veiculo')
        sql = "SELECT * FROM manut_pneu_eventos WHERE 1=1"
        params = []
        if id_pneu: sql += " AND ID_Pneu=?"; params.append(id_pneu)
        if id_vei:  sql += " AND ID_Veiculo=?"; params.append(id_vei)
        sql += " ORDER BY Data DESC LIMIT 50"
        c.execute(sql, params)
        rows = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(rows)
    d = request.get_json(force=True, silent=True) or {}
    c.execute("""INSERT INTO manut_pneu_eventos
                 (ID_Pneu,ID_Veiculo,TipoEvento,Data,KmEvento,ID_Fornecedor,Custo,
                  PosicaoAntes,PosicaoDepois,Observacao)
                 VALUES (?,?,?,?,?,?,?,?,?,?)""",
              (d.get('ID_Pneu'), d.get('ID_Veiculo'), d.get('TipoEvento',''),
               d.get('Data') or date.today().isoformat(),
               float(d.get('KmEvento',0) or 0), d.get('ID_Fornecedor'),
               float(d.get('Custo',0) or 0),
               d.get('PosicaoAntes',''), d.get('PosicaoDepois',''),
               d.get('Observacao','')))
    conn.commit(); id_ = c.lastrowid; conn.close()
    return jsonify({'id': id_})

# ── Tipos de Documento ────────────────────────────────────────────────────────
@app.route('/api/manut/doc_tipos', methods=['GET','POST'])
def manut_doc_tipos():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM manut_doc_tipos WHERE Ativo=1 ORDER BY Nome")
        rows = [dict(r) for r in c.fetchall()]
        if not rows:
            defaults = [('IPVA','Anual',30),('Licenciamento','Anual',30),
                        ('Seguro','Anual',45),('Vistoria','Semestral',15),
                        ('Tacógrafo','Anual',30),('ANTT','Anual',30),('Extintor','Anual',15)]
            for nm, per, dias in defaults:
                c.execute("INSERT INTO manut_doc_tipos (Nome,Periodicidade,DiasAlerta) VALUES (?,?,?)",(nm,per,dias))
            conn.commit()
            c.execute("SELECT * FROM manut_doc_tipos WHERE Ativo=1 ORDER BY Nome")
            rows = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(rows)
    d = request.get_json(force=True, silent=True) or {}
    c.execute("INSERT INTO manut_doc_tipos (Nome,Descricao,Periodicidade,DiasAlerta) VALUES (?,?,?,?)",
              (d.get('Nome',''), d.get('Descricao',''),
               d.get('Periodicidade','Anual'), int(d.get('DiasAlerta',30) or 30)))
    conn.commit(); id_ = c.lastrowid; conn.close()
    return jsonify({'id': id_})

@app.route('/api/manut/doc_tipos/<int:id>', methods=['PUT','DELETE'])
def manut_doc_tipo_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'DELETE':
        c.execute("UPDATE manut_doc_tipos SET Ativo=0 WHERE ID=?", (id,))
        conn.commit(); conn.close(); return jsonify({'ok': True})
    d = request.get_json(force=True, silent=True) or {}
    c.execute("UPDATE manut_doc_tipos SET Nome=?,Descricao=?,Periodicidade=?,DiasAlerta=? WHERE ID=?",
              (d.get('Nome',''), d.get('Descricao',''), d.get('Periodicidade','Anual'),
               int(d.get('DiasAlerta',30) or 30), id))
    conn.commit(); conn.close(); return jsonify({'ok': True})

# ── Documentos ────────────────────────────────────────────────────────────────
@app.route('/api/manut/documentos', methods=['GET','POST'])
def manut_documentos():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        id_vei = request.args.get('id_veiculo','')
        status = request.args.get('status','')
        sql = """SELECT d.*, v.Placa, v.Modelo, t.Nome TipoNome, t.DiasAlerta
                 FROM manut_documentos d
                 JOIN veiculos v ON d.ID_Veiculo=v.ID
                 JOIN manut_doc_tipos t ON d.ID_TipoDoc=t.ID
                 WHERE 1=1"""
        params = []
        if id_vei: sql += " AND d.ID_Veiculo=?"; params.append(id_vei)
        if status:
            if status == 'vencendo':
                sql += " AND d.Status='Vigente' AND date(d.DataVencimento) <= date('now','+30 days')"
            elif status == 'vencido':
                sql += " AND date(d.DataVencimento) < date('now')"
            else:
                sql += " AND d.Status=?"; params.append(status)
        sql += " ORDER BY d.DataVencimento"
        c.execute(sql, params)
        rows = []
        hoje = date.today()
        for r in c.fetchall():
            rd = dict(r)
            if rd.get('DataVencimento'):
                try:
                    dv = date.fromisoformat(rd['DataVencimento'])
                    rd['DiasRestantes'] = (dv - hoje).days
                except: rd['DiasRestantes'] = None
            rows.append(rd)
        conn.close(); return jsonify(rows)
    d = request.get_json(force=True, silent=True) or {}
    c.execute("""INSERT INTO manut_documentos
                 (ID_Veiculo,ID_TipoDoc,Descricao,DataEmissao,DataVencimento,
                  Valor,NomeArquivo,Status,Observacao)
                 VALUES (?,?,?,?,?,?,?,?,?)""",
              (d.get('ID_Veiculo'), d.get('ID_TipoDoc'), d.get('Descricao',''),
               d.get('DataEmissao'), d.get('DataVencimento'),
               float(d.get('Valor',0) or 0), d.get('NomeArquivo',''),
               d.get('Status','Vigente'), d.get('Observacao','')))
    conn.commit(); id_ = c.lastrowid; conn.close()
    return jsonify({'id': id_})

@app.route('/api/manut/documentos/<int:id>', methods=['GET','PUT','DELETE'])
def manut_documento_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'DELETE':
        c.execute("DELETE FROM manut_documentos WHERE ID=?", (id,))
        conn.commit(); conn.close(); return jsonify({'ok': True})
    if request.method == 'GET':
        c.execute("SELECT d.*,v.Placa,t.Nome TipoNome FROM manut_documentos d JOIN veiculos v ON d.ID_Veiculo=v.ID JOIN manut_doc_tipos t ON d.ID_TipoDoc=t.ID WHERE d.ID=?", (id,))
        row = c.fetchone()
        conn.close()
        return jsonify(dict(row)) if row else (jsonify({'error':'Não encontrado'}),404)
    d = request.get_json(force=True, silent=True) or {}
    c.execute("""UPDATE manut_documentos SET ID_TipoDoc=?,Descricao=?,DataEmissao=?,
                 DataVencimento=?,Valor=?,NomeArquivo=?,Status=?,Observacao=? WHERE ID=?""",
              (d.get('ID_TipoDoc'), d.get('Descricao',''), d.get('DataEmissao'),
               d.get('DataVencimento'), float(d.get('Valor',0) or 0),
               d.get('NomeArquivo',''), d.get('Status','Vigente'),
               d.get('Observacao',''), id))
    conn.commit(); conn.close(); return jsonify({'ok': True})

# ── Alertas consolidados ──────────────────────────────────────────────────────
@app.route('/api/manut/alertas', methods=['GET'])
def manut_alertas():
    conn = get_db(); c = conn.cursor()
    alertas = []
    hoje = date.today()
    # Documentos vencidos
    c.execute("""SELECT d.ID, d.DataVencimento, d.Valor, v.Placa, v.Modelo, t.Nome TipoNome, t.DiasAlerta
                 FROM manut_documentos d
                 JOIN veiculos v ON d.ID_Veiculo=v.ID
                 JOIN manut_doc_tipos t ON d.ID_TipoDoc=t.ID
                 WHERE d.Status='Vigente' AND d.DataVencimento IS NOT NULL
                 ORDER BY d.DataVencimento""")
    for r in c.fetchall():
        rd = dict(r)
        try:
            dv = date.fromisoformat(rd['DataVencimento'])
            dias = (dv - hoje).days
        except: dias = None
        if dias is not None and dias <= (rd.get('DiasAlerta') or 30):
            crit = 'Crítico' if dias <= 0 else ('Atenção' if dias <= 15 else 'Info')
            alertas.append({
                'tipo':'Documento','criticidade':crit,'id_ref':rd['ID'],
                'placa':rd['Placa'],'modelo':rd['Modelo'],
                'titulo':f"{rd['TipoNome']} {'vencido' if dias<=0 else 'vencendo'} — {rd['Placa']} {rd['Modelo']}",
                'descricao':f"{'Venceu' if dias<=0 else 'Vence'} em {rd['DataVencimento']} ({abs(dias)} dias {'em atraso' if dias<=0 else ''})",
                'dias':dias,'valor':rd.get('Valor',0)
            })
    # Planos preventivos vencidos
    c.execute("""SELECT p.*, v.Placa, v.Modelo, COALESCE(v.KmAtual,0) KmAtual
                 FROM manut_planos p LEFT JOIN veiculos v ON p.ID_Veiculo=v.ID
                 WHERE p.Ativo=1 AND p.ProximaExecucaoData IS NOT NULL""")
    for r in c.fetchall():
        rd = dict(r)
        try:
            dp = date.fromisoformat(rd['ProximaExecucaoData'])
            dias = (dp - hoje).days
        except: dias = None
        if dias is not None and dias <= 7:
            crit = 'Crítico' if dias < 0 else ('Atenção' if dias <= 3 else 'Info')
            alertas.append({
                'tipo':'Manutenção','criticidade':crit,'id_ref':rd['ID'],
                'placa':rd.get('Placa','Grupo'),'modelo':rd.get('Modelo',''),
                'titulo':f"{rd['Nome']} {'vencida' if dias<0 else 'próxima'} — {rd.get('Placa','Grupo')}",
                'descricao':f"Prevista {rd['ProximaExecucaoData']} ({abs(dias)} dias {'em atraso' if dias<0 else ''})",
                'dias':dias
            })
    # Pneus acima da vida útil
    c.execute("""SELECT pp.Posicao, pp.KmInstalado, p.Marca, p.Modelo, p.KmVidaUtil, p.ID,
                        v.Placa, v.Modelo VeiModelo, COALESCE(v.KmAtual,0) KmAtual
                 FROM manut_pneu_posicoes pp
                 JOIN manut_pneus p ON pp.ID_Pneu=p.ID
                 JOIN veiculos v ON pp.ID_Veiculo=v.ID
                 WHERE p.Status='Instalado'""")
    for r in c.fetchall():
        rd = dict(r)
        km_rodado = rd['KmAtual'] - rd['KmInstalado']
        pct = km_rodado / rd['KmVidaUtil'] * 100 if rd['KmVidaUtil'] > 0 else 0
        if pct >= 90:
            crit = 'Crítico' if pct >= 110 else 'Atenção'
            alertas.append({
                'tipo':'Pneu','criticidade':crit,'id_ref':rd['ID'],
                'placa':rd['Placa'],'modelo':rd['VeiModelo'],
                'titulo':f"Pneu {rd['Posicao']} {'acima' if pct>=100 else 'próximo'} da vida útil — {rd['Placa']}",
                'descricao':f"{int(km_rodado):,} km rodados de {int(rd['KmVidaUtil']):,} km ({pct:.0f}%)",
                'pct':round(pct,1)
            })
    # Ordenar por criticidade
    ordem = {'Crítico':0,'Atenção':1,'Info':2}
    alertas.sort(key=lambda x: ordem.get(x.get('criticidade','Info'),2))
    conn.close()
    return jsonify(alertas)

# ── Relatório de custos ───────────────────────────────────────────────────────
@app.route('/api/manut/custos', methods=['GET'])
def manut_custos():
    conn = get_db(); c = conn.cursor()
    dt_ini = request.args.get('dt_ini', date.today().replace(month=1,day=1).isoformat())
    dt_fim = request.args.get('dt_fim', date.today().isoformat())
    id_vei = request.args.get('id_veiculo','')
    params_base = [dt_ini, dt_fim]
    filtro_vei  = " AND o.ID_Veiculo=?" if id_vei else ""
    if id_vei: params_base.append(id_vei)

    c.execute(f"SELECT COALESCE(SUM(CustoTotal),0) FROM manut_ordens o WHERE DataEntrada>=? AND DataEntrada<=?{filtro_vei}", params_base)
    total = round(c.fetchone()[0], 2)

    c.execute(f"""SELECT t.Nome, t.Cor, COALESCE(SUM(o.CustoTotal),0) total
                  FROM manut_ordens o LEFT JOIN manut_tipos t ON o.ID_TipoManut=t.ID
                  WHERE o.DataEntrada>=? AND o.DataEntrada<=?{filtro_vei}
                  GROUP BY o.ID_TipoManut ORDER BY total DESC""", params_base)
    por_tipo = [dict(r) for r in c.fetchall()]

    c.execute(f"""SELECT v.Placa, v.Modelo, v.Marca, COALESCE(v.KmAtual,0) KmAtual,
                         COALESCE(SUM(o.CustoTotal),0) total, COUNT(*) qtd_os
                  FROM manut_ordens o JOIN veiculos v ON o.ID_Veiculo=v.ID
                  WHERE o.DataEntrada>=? AND o.DataEntrada<=?{filtro_vei}
                  GROUP BY o.ID_Veiculo ORDER BY total DESC LIMIT 10""", params_base)
    por_veiculo = [dict(r) for r in c.fetchall()]

    c.execute(f"""SELECT strftime('%Y-%m', DataEntrada) mes, COALESCE(SUM(CustoTotal),0) total
                  FROM manut_ordens o WHERE DataEntrada>=? AND DataEntrada<=?{filtro_vei}
                  GROUP BY mes ORDER BY mes""", params_base)
    por_mes = [dict(r) for r in c.fetchall()]

    total_km = sum(v['KmAtual'] for v in por_veiculo if v['KmAtual'] > 0)
    custo_km = round(total / total_km, 4) if total_km > 0 else 0
    conn.close()
    return jsonify({'total':total,'custo_km':custo_km,'por_tipo':por_tipo,
                    'por_veiculo':por_veiculo,'por_mes':por_mes})

# ── Histórico do veículo ──────────────────────────────────────────────────────
@app.route('/api/manut/historico/<int:id_veiculo>', methods=['GET'])
def manut_historico(id_veiculo):
    conn = get_db(); c = conn.cursor()
    c.execute("""SELECT o.*, t.Nome TipoNome, t.Cor TipoCor, cl.Razao FornecedorNome
                 FROM manut_ordens o
                 LEFT JOIN manut_tipos t ON o.ID_TipoManut=t.ID
                 LEFT JOIN clientes cl ON o.ID_Fornecedor=cl.ID
                 WHERE o.ID_Veiculo=?
                 ORDER BY o.DataEntrada DESC""", (id_veiculo,))
    ordens = [dict(r) for r in c.fetchall()]
    c.execute("SELECT COALESCE(SUM(CustoTotal),0) total, COUNT(*) qtd FROM manut_ordens WHERE ID_Veiculo=?", (id_veiculo,))
    r = c.fetchone()
    total_custo = round(r['total'], 2); qtd_os = r['qtd']
    c.execute("SELECT KmAtual FROM veiculos WHERE ID=?", (id_veiculo,))
    vei_row = c.fetchone()
    km_total = float(vei_row['KmAtual'] or 0) if vei_row else 0
    custo_km = round(total_custo / km_total, 4) if km_total > 0 else 0
    conn.close()
    return jsonify({'ordens':ordens,'total_custo':total_custo,'qtd_os':qtd_os,
                    'km_total':km_total,'custo_km':custo_km})


if __name__ == '__main__':
    os.makedirs('static', exist_ok=True)
    init_db(); migrate_db()
    print("🚀 RentGest Pro — http://localhost:5000")
    app.run(debug=False, host='0.0.0.0', port=5000)
