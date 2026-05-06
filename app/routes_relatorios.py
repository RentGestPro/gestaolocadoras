# -*- coding: utf-8 -*-
# ═══════════════════════════════════════════════
# RentGest Pro — routes_relatorios
# Importado pelo app_core.py via register_routes()
# ═══════════════════════════════════════════════
from flask import request, jsonify, send_file
import sqlite3, os
from datetime import date, datetime

# Funções compartilhadas são importadas do core
# from app_core import app, get_db, fetch_close, _cfg_contas, _lancar_razao, _nome_conta

@app.route('/api/livro_razao', methods=['GET'])
def get_livro_razao():
    conn = get_db(); c = conn.cursor()
    id_conta   = request.args.get('id_conta', '').strip()
    dt_ini     = request.args.get('dt_ini', '').strip()
    dt_fim     = request.args.get('dt_fim', '').strip()
    origem     = request.args.get('origem', '').strip()
    id_veiculo = request.args.get('id_veiculo', '').strip()
    id_cliente = request.args.get('id_cliente', '').strip()
    meta_only  = request.args.get('meta_only', '').strip()

    # Filter options
    c.execute("""SELECT DISTINCT cc.ID, cc.ContaContabil, cc.Conta, cc.NConta
                 FROM livro_razao lr
                 LEFT JOIN contas_contabil cc ON lr.IdContaContabil=cc.ID
                 WHERE lr.IdContaContabil IS NOT NULL
                 ORDER BY cc.NConta, cc.ContaContabil""")
    contas = [dict(r) for r in c.fetchall()]

    c.execute("""SELECT DISTINCT v.ID, v.Placa, v.Modelo FROM livro_razao lr
                 JOIN veiculos v ON lr.IdVeiculo=v.ID
                 WHERE lr.IdVeiculo IS NOT NULL ORDER BY v.Placa""")
    veiculos = [dict(r) for r in c.fetchall()]

    c.execute("""SELECT DISTINCT cl.ID, cl.Razao FROM livro_razao lr
                 JOIN clientes cl ON lr.IdCliente=cl.ID
                 WHERE lr.IdCliente IS NOT NULL ORDER BY cl.Razao""")
    clientes = [dict(r) for r in c.fetchall()]

    origens = ['Financiamento','Aluguel','ContasPagar','ContasReceber','Manual']

    if meta_only:
        conn.close()
        return jsonify({'contas':contas,'veiculos':veiculos,'clientes':clientes,'origens':origens,'rows':[],'total':0})

    sql = """
        SELECT lr.*,
               cc.ContaContabil NomeContaDB, cc.NConta NConta,
               v.Placa, v.Modelo,
               cl.Razao NomeCliente
        FROM livro_razao lr
        LEFT JOIN contas_contabil cc ON lr.IdContaContabil=cc.ID
        LEFT JOIN veiculos v         ON lr.IdVeiculo=v.ID
        LEFT JOIN clientes cl        ON lr.IdCliente=cl.ID
        WHERE 1=1"""
    params = []
    if id_conta:   sql += " AND lr.IdContaContabil=?";   params.append(id_conta)
    if dt_ini:     sql += " AND lr.Data>=?";              params.append(dt_ini)
    if dt_fim:     sql += " AND lr.Data<=?";              params.append(dt_fim)
    if origem:     sql += " AND lr.Origem=?";             params.append(origem)
    if id_veiculo: sql += " AND lr.IdVeiculo=?";          params.append(id_veiculo)
    if id_cliente: sql += " AND lr.IdCliente=?";          params.append(id_cliente)
    sql += " ORDER BY lr.Data DESC, lr.IdMovCaixa DESC, lr.ID"

    c.execute(sql, params)
    rows = [dict(r) for r in c.fetchall()]

    # Totais
    total_d = sum(r['Valor'] for r in rows if r['DC']=='D')
    total_c = sum(r['Valor'] for r in rows if r['DC']=='C')

    conn.close()
    return jsonify({'rows':rows,'total':len(rows),'total_debito':total_d,'total_credito':total_c,
                    'contas':contas,'veiculos':veiculos,'clientes':clientes,'origens':origens})


# ── HISTÓRICO DE LOCAÇÕES ─────────────────────────────────────────────────────

@app.route('/api/historico_locacoes', methods=['GET'])
def historico_locacoes():
    conn = get_db(); c = conn.cursor()
    meta_only  = request.args.get('meta_only', '').strip()
    placa      = request.args.get('placa', '').strip().upper()
    cliente_id = request.args.get('cliente_id', '').strip()
    dt_ini     = request.args.get('dt_ini', '').strip()
    dt_fim     = request.args.get('dt_fim', '').strip()
    status     = request.args.get('status', '').strip()

    # meta_only: return only filter options without running heavy query
    if meta_only:
        c.execute("SELECT DISTINCT cl.ID, cl.Razao FROM contratos_aluguel ca JOIN clientes cl ON ca.ID_Cliente=cl.ID ORDER BY cl.Razao")
        clientes = [dict(r) for r in c.fetchall()]
        c.execute("""SELECT DISTINCT v.Placa FROM contrato_aluguel_veiculos cav
                     JOIN veiculos v ON cav.ID_Veiculo=v.ID WHERE v.Placa IS NOT NULL ORDER BY v.Placa""")
        placas = [r['Placa'] for r in c.fetchall()]
        conn.close()
        return jsonify({'rows': [], 'clientes': clientes, 'placas': placas, 'total': 0})

    sql = """
        SELECT
            ca.ID, ca.NContratoAluguel,
            ca.Status  StatusContrato,
            ca.DataInicio, ca.Vencimento,
            ca.DtHrEntrega, ca.DtHrDevolucaoPrev, ca.DtHrDevolucaoReal,
            ca.TipoAluguel, ca.QtdePeriodos,
            ca.VlrPeriodo, ca.VlrPlanoAluguel, ca.VlrProtecao,
            ca.TaxaServicoPct, ca.VlrTaxaServico,
            ca.FranquiaKm, ca.VlrKmExcedente,
            ca.KmEntrega, ca.KmDevolucao,
            ca.Observacao, ca.MotivoEncerramento,
            cl.ID  ID_Cliente, cl.Razao  NomeCliente,
            cl.CNPJouCPF  CPFCNPJCliente,
            cl.Telefone  TelCliente, cl.Celular  CelCliente,
            cl.Email  EmailCliente,
            cl.Cidade  CidadeCliente, cl.Estado  EstadoCliente,
            pa.Nome  PlanoAluguelNome,
            pp.Nome  PlanoProtecaoNome,
            v.ID  ID_Veiculo, v.Placa,
            v.Marca, v.Modelo, v.TipoVeiculo,
            v.AnoFab, v.AnoModelo, v.Cor,
            v.Chassis, v.Renavan, v.Combustivel,
            v.CodgoFIPE, v.Segmento,
            cav.KmEntrega   KmEntradaVei,
            cav.KmDevolucao KmSaidaVei,
            cav.DtHrEntrega    DtEntregaVei,
            cav.DtHrDevolucaoReal  DtDevolucaoVei,
            cav.StatusVei,
            COUNT(DISTINCT ar.ID)   TotalParcelas,
            COALESCE(SUM(CASE WHEN ar.Status='Recebido' THEN 1 ELSE 0 END),0) ParcelasRecebidas,
            COALESCE(SUM(CASE WHEN ar.Status IN ('Aberto','Parcial') THEN 1 ELSE 0 END),0) ParcelasAbertas,
            COALESCE(SUM(CASE WHEN ar.Status='Cancelado' THEN 1 ELSE 0 END),0) ParcelasCanceladas,
            COALESCE(SUM(ar.Valor),0)        VlrTotalContratado,
            COALESCE(SUM(ar.VlrRecebido),0)  VlrTotalRecebido,
            COALESCE(SUM(ar.VlrPendente),0)  VlrTotalPendente
        FROM contratos_aluguel ca
        LEFT JOIN clientes cl       ON ca.ID_Cliente=cl.ID
        LEFT JOIN planos_aluguel pa ON ca.ID_PlanoAluguel=pa.ID
        LEFT JOIN planos_protecao pp ON ca.ID_PlanoProtecao=pp.ID
        LEFT JOIN contrato_aluguel_veiculos cav ON cav.ID_Contrato=ca.ID
        LEFT JOIN veiculos v        ON cav.ID_Veiculo=v.ID
        LEFT JOIN aluguel_receber ar ON ar.IdContrato=ca.ID
        WHERE 1=1"""
    params = []
    if status:
        sql += " AND ca.Status=?";     params.append(status)
    if placa:
        sql += " AND UPPER(REPLACE(REPLACE(v.Placa,'-',''),' ','')) LIKE ?"; params.append('%'+placa.replace('-','').replace(' ','')+'%')
    if cliente_id:
        sql += " AND ca.ID_Cliente=?"; params.append(cliente_id)
    if dt_ini:
        sql += " AND ca.DataInicio>=?"; params.append(dt_ini)
    if dt_fim:
        sql += " AND ca.DataInicio<=?"; params.append(dt_fim)
    sql += " GROUP BY ca.ID, v.ID ORDER BY ca.DataInicio DESC, ca.ID DESC"

    c.execute(sql, params)
    rows = [dict(r) for r in c.fetchall()]

    c.execute("SELECT DISTINCT cl.ID, cl.Razao FROM contratos_aluguel ca JOIN clientes cl ON ca.ID_Cliente=cl.ID ORDER BY cl.Razao")
    clientes = [dict(r) for r in c.fetchall()]
    c.execute("""SELECT DISTINCT v.Placa FROM contrato_aluguel_veiculos cav
                 JOIN veiculos v ON cav.ID_Veiculo=v.ID WHERE v.Placa IS NOT NULL ORDER BY v.Placa""")
    placas = [r['Placa'] for r in c.fetchall()]
    conn.close()
    return jsonify({'rows': rows, 'clientes': clientes, 'placas': placas, 'total': len(rows)})


# ── IMPORTAÇÃO PLANO DE CONTAS ────────────────────────────────────────────────

CC_CAMPOS = [
    ('NConta',        'N.Conta *'),
    ('Conta',         'Conta / Descrição *'),
    ('IDGrupo',       'Código / Grupo'),
    ('ContaContabil', 'Plano de Contas (Nome Completo)'),
]

def _auto_map_cc(headers):
    mapa = {}
    sin = {
        'nconta':'NConta','n_conta':'NConta','n.conta':'NConta','num':'NConta','numero':'NConta',
        'conta':'Conta','descricao':'Conta','nome':'Conta','description':'Conta',
        'codigo':'IDGrupo','grupo':'IDGrupo','code':'IDGrupo','cod':'IDGrupo','idgrupo':'IDGrupo',
        'plano':'ContaContabil','plano de contas':'ContaContabil','contacontabil':'ContaContabil',
    }
    campos_db = [f for f,_ in CC_CAMPOS]
    for i, h in enumerate(headers):
        key = h.strip().lower().replace(' ','_')
        k2  = h.strip().lower()
        if key in sin:   mapa[str(i)] = sin[key]
        elif k2 in sin:  mapa[str(i)] = sin[k2]
        elif h.strip() in campos_db: mapa[str(i)] = h.strip()
    return mapa
