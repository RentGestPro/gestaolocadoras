# -*- coding: utf-8 -*-
# ═══════════════════════════════════════════════
# RentGest Pro — routes_locacao
# Importado pelo app_core.py via register_routes()
# ═══════════════════════════════════════════════
from flask import request, jsonify, send_file
import sqlite3, os
from datetime import date, datetime

# Funções compartilhadas são importadas do core
# from app_core import app, get_db, fetch_close, _cfg_contas, _lancar_razao, _nome_conta

@app.route('/api/planos_aluguel', methods=['GET','POST'])
def planos_aluguel():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        ativo = request.args.get('ativo')
        sql = "SELECT * FROM planos_aluguel"
        params = []
        if ativo is not None:
            sql += " WHERE Ativo=?"; params.append(int(ativo))
        sql += " ORDER BY TipoAluguel, GrupoVeiculo, Nome"
        c.execute(sql, params)
        rows = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(rows)
    d = request.json
    c.execute("""INSERT INTO planos_aluguel
                 (Nome,TipoAluguel,GrupoVeiculo,GrupoVeiculoID,Descricao,VlrBase,FranquiaKm,VlrKmExcedente,Ativo,IdContaReceita)
                 VALUES (?,?,?,?,?,?,?,?,?,?)""",
              (d['Nome'], d.get('TipoAluguel','Mensal'), d.get('GrupoVeiculo',''),
               d.get('GrupoVeiculoID') or None,
               d.get('Descricao',''), float(d.get('VlrBase',0) or 0),
               float(d.get('FranquiaKm',0) or 0), float(d.get('VlrKmExcedente',0) or 0),
               int(d.get('Ativo',1)), d.get('IdContaReceita') or None))
    conn.commit(); id_ = c.lastrowid; conn.close()
    return jsonify({'id': id_, 'message': 'Plano criado'})

@app.route('/api/planos_aluguel/<int:id>', methods=['PUT','DELETE'])
def plano_aluguel_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'DELETE':
        c.execute("SELECT COUNT(*) n FROM contratos_aluguel WHERE ID_PlanoAluguel=?", (id,))
        if c.fetchone()['n'] > 0:
            conn.close(); return jsonify({'error': 'Plano vinculado a contratos — não pode ser excluído'}), 409
        c.execute("DELETE FROM planos_aluguel WHERE ID=?", (id,))
        conn.commit(); conn.close(); return jsonify({'message': 'Removido'})
    d = request.json
    c.execute("""UPDATE planos_aluguel SET Nome=?,TipoAluguel=?,GrupoVeiculo=?,GrupoVeiculoID=?,
                 Descricao=?,VlrBase=?,FranquiaKm=?,VlrKmExcedente=?,Ativo=?,IdContaReceita=? WHERE ID=?""",
              (d['Nome'], d.get('TipoAluguel','Mensal'), d.get('GrupoVeiculo',''),
               d.get('GrupoVeiculoID') or None,
               d.get('Descricao',''), float(d.get('VlrBase',0) or 0),
               float(d.get('FranquiaKm',0) or 0), float(d.get('VlrKmExcedente',0) or 0),
               int(d.get('Ativo',1)), d.get('IdContaReceita') or None, id))
    conn.commit(); conn.close(); return jsonify({'message': 'Plano atualizado'})

# ── PLANOS DE PROTEÇÃO ────────────────────────────────────────────────────────
@app.route('/api/planos_protecao', methods=['GET','POST'])
def planos_protecao():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        ativo = request.args.get('ativo')
        sql = "SELECT * FROM planos_protecao"
        params = []
        if ativo is not None:
            sql += " WHERE Ativo=?"; params.append(int(ativo))
        sql += " ORDER BY VlrDiaria"
        c.execute(sql, params)
        planos = [dict(r) for r in c.fetchall()]
        for p in planos:
            c.execute("SELECT * FROM protecao_itens WHERE ID_Plano=? ORDER BY ID", (p['ID'],))
            p['itens'] = [dict(i) for i in c.fetchall()]
        conn.close(); return jsonify(planos)
    d = request.json
    c.execute("""INSERT INTO planos_protecao (Nome,GrupoVeiculo,GrupoVeiculoID,VlrDiaria,Cor,Destaque,Ativo)
                 VALUES (?,?,?,?,?,?,?)""",
              (d['Nome'], d.get('GrupoVeiculo','Todos'), d.get('GrupoVeiculoID') or None,
               float(d.get('VlrDiaria',0) or 0),
               d.get('Cor','#00d994'), int(d.get('Destaque',0)), int(d.get('Ativo',1))))
    conn.commit(); id_ = c.lastrowid
    for item in d.get('itens', []):
        c.execute("INSERT INTO protecao_itens (ID_Plano,Descricao,Incluido,Limite,Destaque) VALUES (?,?,?,?,?)",
                  (id_, item['Descricao'], int(item.get('Incluido',1)),
                   item.get('Limite',''), int(item.get('Destaque',0))))
    conn.commit(); conn.close()
    return jsonify({'id': id_, 'message': 'Plano de proteção criado'})

@app.route('/api/planos_protecao/<int:id>', methods=['GET','PUT','DELETE'])
def plano_protecao_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM planos_protecao WHERE ID=?", (id,))
        p = c.fetchone()
        if not p: conn.close(); return jsonify({'error': 'Não encontrado'}), 404
        data = dict(p)
        c.execute("SELECT * FROM protecao_itens WHERE ID_Plano=? ORDER BY ID", (id,))
        data['itens'] = [dict(i) for i in c.fetchall()]
        conn.close(); return jsonify(data)
    if request.method == 'DELETE':
        c.execute("SELECT COUNT(*) n FROM contratos_aluguel WHERE ID_PlanoProtecao=?", (id,))
        if c.fetchone()['n'] > 0:
            conn.close(); return jsonify({'error': 'Plano vinculado a contratos — não pode ser excluído'}), 409
        c.execute("DELETE FROM protecao_itens WHERE ID_Plano=?", (id,))
        c.execute("DELETE FROM planos_protecao WHERE ID=?", (id,))
        conn.commit(); conn.close(); return jsonify({'message': 'Removido'})
    d = request.json
    c.execute("""UPDATE planos_protecao SET Nome=?,GrupoVeiculo=?,GrupoVeiculoID=?,VlrDiaria=?,Cor=?,Destaque=?,Ativo=?,IdContaReceita=?
                 WHERE ID=?""",
              (d['Nome'], d.get('GrupoVeiculo','Todos'), d.get('GrupoVeiculoID') or None,
               float(d.get('VlrDiaria',0) or 0),
               d.get('Cor','#00d994'), int(d.get('Destaque',0)), int(d.get('Ativo',1)),
               d.get('IdContaReceita') or None, id))
    c.execute("DELETE FROM protecao_itens WHERE ID_Plano=?", (id,))
    for item in d.get('itens', []):
        c.execute("INSERT INTO protecao_itens (ID_Plano,Descricao,Incluido,Limite,Destaque) VALUES (?,?,?,?,?)",
                  (id, item['Descricao'], int(item.get('Incluido',1)),
                   item.get('Limite',''), int(item.get('Destaque',0))))
    conn.commit(); conn.close(); return jsonify({'message': 'Plano atualizado'})

# ── ITEM INDIVIDUAL DE PROTEÇÃO ───────────────────────────────────────────────
@app.route('/api/protecao_itens/<int:id>', methods=['DELETE'])
def del_protecao_item(id):
    conn = get_db(); c = conn.cursor()
    c.execute("DELETE FROM protecao_itens WHERE ID=?", (id,))
    conn.commit(); conn.close(); return jsonify({'message': 'Item removido'})


# ── VEÍCULOS ──────────────────────────────────────────────────────────────────
@app.route('/api/contratos_aluguel/proximo_numero', methods=['GET'])
def proximo_numero_contrato_aluguel():
    conn = get_db(); c = conn.cursor()
    ano = datetime.now().year
    c.execute("""SELECT NContratoAluguel FROM contratos_aluguel
                 WHERE NContratoAluguel LIKE ? ORDER BY ID DESC LIMIT 1""",
              (f'CA-{ano}-%',))
    row = c.fetchone()
    if row:
        try:
            seq = int(row['NContratoAluguel'].split('-')[-1]) + 1
        except:
            seq = 1
    else:
        seq = 1
    conn.close()
    return jsonify({'numero': f'CA-{ano}-{seq:03d}'})

@app.route('/api/contratos_aluguel', methods=['GET','POST'])
def contratos_aluguel():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        status = request.args.get('status', '')
        sql = """SELECT ca.*, cl.Razao NomeCliente,
                     GROUP_CONCAT(v.Placa,' / ') Placas
                     FROM contratos_aluguel ca
                     LEFT JOIN clientes cl ON ca.ID_Cliente=cl.ID
                     LEFT JOIN contrato_aluguel_veiculos cav ON ca.ID=cav.ID_Contrato
                     LEFT JOIN veiculos v ON cav.ID_Veiculo=v.ID
                     WHERE 1=1"""
        params = []
        if status: sql += " AND ca.Status=?"; params.append(status)
        sql += " GROUP BY ca.ID ORDER BY ca.DataInicio DESC"
        c.execute(sql, params)
        return jsonify(fetch_close(c, conn))

    d = request.json
    tipo      = d.get('TipoAluguel', 'Mensal')
    vlr_per   = float(d.get('VlrPeriodo', 0) or d.get('VlrMensal', 0))
    qtd_per   = int(d.get('QtdePeriodos', 0) or d.get('QtdMeses', 1))
    dias_per  = PERIODO_DIAS.get(tipo, 30)
    dt_inicio = d.get('DataInicio') or date.today().isoformat()
    dt_entrega_hr = d.get('DtHrEntrega') or (dt_inicio + ' 08:00')
    # Data prevista de devolução
    d0 = datetime.strptime(dt_inicio, '%Y-%m-%d').date()
    dt_devolucao_prev = str(d0 + timedelta(days=dias_per * qtd_per))
    dt_devolucao_hr   = d.get('DtHrDevolucaoPrev') or (dt_devolucao_prev + ' 08:00')
    # Vencimento = última parcela
    vencimento = d.get('Vencimento') or dt_devolucao_prev

    c.execute("""INSERT INTO contratos_aluguel
                (NContratoAluguel,ID_Cliente,DataInicio,Vencimento,
                 TipoAluguel,VlrPeriodo,QtdePeriodos,VlrMensal,QtdMeses,
                 DtHrEntrega,DtHrDevolucaoPrev,KmEntrega,QtdeVeiculos,
                 FranquiaKm,VlrKmExcedente,ID_PlanoAluguel,ID_PlanoProtecao,
                 VlrPlanoAluguel,VlrProtecao,TaxaServicoPct,VlrTaxaServico,
                 Observacao,Status,DtVencTitulo,FormaPgto,ModalidadeCobranca)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (d.get('NContratoAluguel'), d['ID_Cliente'], dt_inicio, vencimento,
               tipo, vlr_per, qtd_per, vlr_per, qtd_per,
               dt_entrega_hr, dt_devolucao_hr,
               float(d.get('KmEntrega', 0) or 0),
               len(d.get('veiculos_ids', [])) or 1,
               float(d.get('FranquiaKm', 0) or 0), float(d.get('VlrKmExcedente', 0) or 0),
               d.get('ID_PlanoAluguel') or None, d.get('ID_PlanoProtecao') or None,
               float(d.get('VlrPlanoAluguel', 0) or 0),
               float(d.get('VlrProtecao', 0) or 0),
               float(d.get('TaxaServicoPct', 0) or 0),
               float(d.get('VlrTaxaServico', 0) or 0),
               d.get('Observacao', ''), d.get('Status', 'Ativo'),
               d.get('DtVencTitulo') or None, d.get('FormaPgto', ''),
               d.get('ModalidadeCobranca', 'Antecipado')))
    conn.commit(); ca_id = c.lastrowid
    # vlr_cauc needed here — defined early (also redefined inside parcel loop)
    vlr_cauc_early = float(d.get('VlrCaucao', 0) or 0)
    if vlr_cauc_early > 0:
        c.execute("UPDATE contratos_aluguel SET VlrCaucao=? WHERE ID=?", (vlr_cauc_early, ca_id))

    # Vincular veículos com data/hora de entrega e km
    for vid in d.get('veiculos_ids', []):
        # Validate vehicle is available
        c.execute("SELECT Status, Placa FROM veiculos WHERE ID=?", (vid,))
        vei_row = c.fetchone()
        if vei_row and vei_row['Status'] == 'Locado':
            conn.rollback(); conn.close()
            return jsonify({'error': f"Veículo {vei_row['Placa']} já está locado. Faça a devolução antes de criar novo contrato."}), 409
        c.execute("""INSERT INTO contrato_aluguel_veiculos
                     (ID_Contrato, ID_Veiculo, DtHrEntrega, KmEntrega, StatusVei)
                     VALUES (?,?,?,?,?)""",
                  (ca_id, vid, dt_entrega_hr, float(d.get('KmEntrega', 0) or 0), 'Entregue'))
        c.execute("UPDATE veiculos SET Status='Locado', IdClienteLocacao=? WHERE ID=?",
                  (d['ID_Cliente'], vid))

    # Gerar parcelas + lançamentos de Faturamento no Livro Razão (regime de competência)
    # Valores recebidos do formulário:
    #   Diária  → VlrPlanoAluguel/VlrProtecao/VlrTaxaServico = TOTAL (unit × qtd)
    #   Demais  → VlrPlanoAluguel/VlrProtecao/VlrTaxaServico = valor por período (unit)
    vlr_plano_recv = float(d.get('VlrPlanoAluguel', 0) or 0)
    vlr_prot_recv  = float(d.get('VlrProtecao',     0) or 0)
    vlr_taxa_recv  = float(d.get('VlrTaxaServico',  0) or 0)
    vlr_cauc       = float(d.get('VlrCaucao',        0) or 0)

    is_diaria = (tipo == 'Diaria')
    if is_diaria:
        n_parcelas_efetivas = 1
        # For diária: received values are already TOTALS → unit = total / qtd
        vlr_plano      = round(vlr_plano_recv, 2)
        vlr_prot       = round(vlr_prot_recv,  2)
        vlr_taxa       = round(vlr_taxa_recv,  2)
        vlr_plano_unit = round(vlr_plano_recv / qtd_per, 2) if qtd_per else vlr_plano_recv
        vlr_prot_unit  = round(vlr_prot_recv  / qtd_per, 2) if qtd_per else vlr_prot_recv
        vlr_taxa_unit  = round(vlr_taxa_recv  / qtd_per, 2) if qtd_per else vlr_taxa_recv
    else:
        n_parcelas_efetivas = qtd_per
        # For non-diária: received values are per-period units → total = unit
        vlr_plano      = round(vlr_plano_recv, 2)
        vlr_prot       = round(vlr_prot_recv,  2)
        vlr_taxa       = round(vlr_taxa_recv,  2)
        vlr_plano_unit = vlr_plano_recv
        vlr_prot_unit  = vlr_prot_recv
        vlr_taxa_unit  = vlr_taxa_recv

    vlr_base = round(vlr_plano + vlr_prot + vlr_taxa, 2)

    cfg_cc    = _cfg_contas(c)
    id_cc_cli = cfg_cc.get('clientes_loc')
    cc_alug_p, cc_prot_p = _conta_receita_plano(c, d.get('ID_PlanoAluguel'), d.get('ID_PlanoProtecao'))
    cc_taxa_p = cfg_cc.get('taxa_servico')
    n_cont_fat = d.get('NContratoAluguel', f'CA-{ca_id}')

    # Descrição da composição para histórico
    period_desc = f"{qtd_per} diária(s)" if is_diaria else None

    import time as _t_fat; hora_fat = _t_fat.strftime('%H%M%S')

    for vid in d.get('veiculos_ids', [d.get('ID_Veiculo')]):
        if not vid: continue
        for p in range(1, n_parcelas_efetivas + 1):
            # Vencimento: diária = fim do período total; demais = fim de cada período
            if is_diaria:
                venc = d0 + timedelta(days=qtd_per)    # data de devolução
            else:
                venc = d0 + timedelta(days=dias_per * p)

            parc_cauc = vlr_cauc if p == 1 else 0
            parc_vlr  = round(vlr_base + parc_cauc, 2)

            # Data de vencimento do título: campo específico ou vencimento da parcela
            dt_venc_tit = d.get('DtVencTitulo') or str(venc)
            forma_pgto  = d.get('FormaPgto', '')
            c.execute("""INSERT INTO aluguel_receber
                        (ID_Cliente,ID_Veiculo,IdContrato,Parcela,Vencimento,
                         Valor,VlrRecebido,VlrPendente,Status,
                         VlrPlano,VlrProtecao,VlrTaxaServico,VlrCaucao,
                         DtVencTitulo,FormaPgto)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (d['ID_Cliente'], vid, ca_id, p, str(venc),
                       parc_vlr, 0, parc_vlr, 'Aberto',
                       vlr_plano, vlr_prot, vlr_taxa, parc_cauc,
                       dt_venc_tit, forma_pgto))
            ar_id = c.lastrowid

            # ── Livro Razão — Faturamento ──────────────────────────────────────
            nl_fat   = f"FAT{ca_id:04d}-P{p:03d}-{vid:03d}"
            if is_diaria:
                desc_fat = f"Faturamento Locação {n_cont_fat} — {qtd_per} Diária(s)"
            else:
                desc_fat = f"Faturamento Locação {n_cont_fat} — Parc.{p}/{n_parcelas_efetivas}"

            razao_fat     = []
            vlr_fat_total = round(vlr_base + parc_cauc, 2)

            razao_fat.append({'dc':'D','id_conta':id_cc_cli,
                'conta_nome':_nome_conta(c,id_cc_cli) or 'Clientes — Locações a Receber',
                'valor':vlr_fat_total,'subtipo':'Faturamento','historico':desc_fat})
            if vlr_plano > 0:
                hist_plano = desc_fat + (f' — Plano ({qtd_per}×{vlr_plano_unit:.2f})' if is_diaria else ' — Plano Aluguel')
                razao_fat.append({'dc':'C','id_conta':cc_alug_p,
                    'conta_nome':_nome_conta(c,cc_alug_p) or 'Receita de Locação de Veículos',
                    'valor':vlr_plano,'subtipo':'Plano','historico':hist_plano})
            if vlr_prot > 0:
                hist_prot = desc_fat + (f' — Proteção ({qtd_per}×{vlr_prot_unit:.2f})' if is_diaria else ' — Proteção Veicular')
                razao_fat.append({'dc':'C','id_conta':cc_prot_p,
                    'conta_nome':_nome_conta(c,cc_prot_p) or 'Receita de Proteção Veicular',
                    'valor':vlr_prot,'subtipo':'Protecao','historico':hist_prot})
            if vlr_taxa > 0:
                hist_taxa = desc_fat + (f' — Serviço ({qtd_per}×{vlr_taxa_unit:.2f})' if is_diaria else ' — Taxa Serviço')
                razao_fat.append({'dc':'C','id_conta':cc_taxa_p,
                    'conta_nome':_nome_conta(c,cc_taxa_p) or 'Receita de Taxa de Serviço',
                    'valor':vlr_taxa,'subtipo':'TaxaServico','historico':hist_taxa})
            if parc_cauc > 0:
                razao_fat.append({'dc':'C','id_conta':None,
                    'conta_nome':'Caução Recebida','valor':parc_cauc,
                    'subtipo':'Caucao','historico':desc_fat+' — Caução'})

            if vlr_fat_total > 0 and razao_fat:
                _lancar_razao(c, None, nl_fat, str(venc), razao_fat,
                              'Faturamento', id_origem=ar_id, id_veiculo=vid,
                              id_cliente=d['ID_Cliente'], id_contrato=ca_id,
                              n_contrato=n_cont_fat)

    n_parc_msg = f"1 parcela ({qtd_per} diárias)" if is_diaria else f"{n_parcelas_efetivas} parcela(s)"
    conn.commit(); conn.close()
    return jsonify({'id': ca_id, 'message': f'Contrato criado — {n_parc_msg} ({tipo})'})

@app.route('/api/contratos_aluguel/<int:id>', methods=['GET', 'PUT'])
def contrato_aluguel(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("""SELECT ca.*, cl.Razao NomeCliente
                     FROM contratos_aluguel ca
                     LEFT JOIN clientes cl ON ca.ID_Cliente=cl.ID WHERE ca.ID=?""", (id,))
        r = c.fetchone()
        c.execute("""SELECT cav.*, v.Placa, v.Modelo, v.Marca, v.Cor
                     FROM contrato_aluguel_veiculos cav
                     JOIN veiculos v ON cav.ID_Veiculo=v.ID
                     WHERE cav.ID_Contrato=?""", (id,))
        veics = rows_to_list(c); conn.close()
        result = dict(r) if r else {}; result['veiculos'] = veics
        return jsonify(result)
    # PUT — atualiza campos do contrato
    d = request.json
    c.execute("""UPDATE contratos_aluguel SET
                 NContratoAluguel=?, TipoAluguel=?, VlrPeriodo=?, QtdePeriodos=?,
                 DtHrEntrega=?, DtHrDevolucaoPrev=?, KmEntrega=?,
                 FranquiaKm=?, VlrKmExcedente=?, ID_PlanoAluguel=?, ID_PlanoProtecao=?,
                 Observacao=?, Status=?, DtVencTitulo=?, FormaPgto=?, ModalidadeCobranca=? WHERE ID=?""",
              (d.get('NContratoAluguel'), d.get('TipoAluguel', 'Mensal'),
               float(d.get('VlrPeriodo', 0) or 0), int(d.get('QtdePeriodos', 1) or 1),
               d.get('DtHrEntrega'), d.get('DtHrDevolucaoPrev'),
               float(d.get('KmEntrega', 0) or 0),
               float(d.get('FranquiaKm', 0) or 0), float(d.get('VlrKmExcedente', 0) or 0),
               d.get('ID_PlanoAluguel') or None, d.get('ID_PlanoProtecao') or None,
               d.get('Observacao', ''), d.get('Status', 'Ativo'),
               d.get('DtVencTitulo') or None, d.get('FormaPgto', ''),
               d.get('ModalidadeCobranca', 'Antecipado'), id))
    conn.commit(); conn.close()
    return jsonify({'message': 'Contrato atualizado'})

@app.route('/api/contratos_aluguel/<int:id>/resumo_devolucao', methods=['GET'])
def resumo_devolucao(id):
    """Retorna dados necessários para o popup de devolução."""
    conn = get_db(); c = conn.cursor()
    c.execute("""
        SELECT ca.*, cl.Razao NomeCliente,
               cav.KmEntrega, cav.ID_Veiculo,
               v.Placa, v.Modelo, v.UltimoKmRegistrado,
               v.KmAtual
        FROM contratos_aluguel ca
        JOIN contrato_aluguel_veiculos cav ON cav.ID_Contrato=ca.ID AND cav.StatusVei!='Devolvido'
        JOIN clientes cl ON cl.ID=ca.ID_Cliente
        JOIN (SELECT v2.*, COALESCE(km_l.UltimoKm, v2.KmAtual) UltimoKmRegistrado
              FROM veiculos v2
              LEFT JOIN (
                  SELECT cav6.ID_Veiculo, MAX(NULLIF(cav6.KmDevolucao,0)) UltimoKm
                  FROM contrato_aluguel_veiculos cav6 GROUP BY cav6.ID_Veiculo
              ) km_l ON km_l.ID_Veiculo=v2.ID) v ON v.ID=cav.ID_Veiculo
        WHERE ca.ID=?
    """, (id,))
    rows = fetch_close(c, conn)

    # Parcelas do contrato
    conn2 = get_db(); c2 = conn2.cursor()
    c2.execute("""SELECT COUNT(*) total, 
                         SUM(CASE WHEN Status='Recebido' THEN 1 ELSE 0 END) pagas,
                         SUM(VlrPendente) pendente_total
                  FROM aluguel_receber WHERE IdContrato=?""", (id,))
    parc = dict(c2.fetchone())
    conn2.close()

    return jsonify({'veiculos': rows, 'parcelas': parc})


@app.route('/api/contratos_aluguel/<int:id>/devolver_veiculo', methods=['POST'])
def devolver_veiculo(id):
    """Registra devolução de um veículo específico (pode ser parcial no contrato)."""
    conn = get_db(); c = conn.cursor()
    d = request.json
    vid             = d.get('ID_Veiculo')
    dt_dev          = d.get('DtHrDevolucaoReal') or (date.today().isoformat() + ' ' + __import__('time').strftime('%H:%M'))
    km_dev          = float(d.get('KmDevolucao', 0) or 0)
    obs             = d.get('Observacao', '')
    avarias         = d.get('Avarias', '')
    cobra_lavagem   = int(bool(d.get('CobraLavagem', False)))
    vlr_km_adicional= float(d.get('VlrKmAdicional', 0) or 0)
    obs_dev         = d.get('ObsDevolucao', '')

    # Use km adicional sent by frontend (already accounts for additional days franchise).
    # Only recalculate as fallback if frontend sent 0 AND km was devolved.
    if vlr_km_adicional == 0 and km_dev > 0:
        c.execute("""SELECT ca.FranquiaKm, ca.VlrKmExcedente, ca.TipoAluguel, ca.QtdePeriodos,
                            cav.KmEntrega
                     FROM contratos_aluguel ca
                     JOIN contrato_aluguel_veiculos cav ON cav.ID_Contrato=ca.ID AND cav.ID_Veiculo=?
                     WHERE ca.ID=?""", (vid, id))
        ct_row = c.fetchone()
        if ct_row:
            franquia   = float(ct_row['FranquiaKm'] or 0)
            vlr_km_exc = float(ct_row['VlrKmExcedente'] or 0)
            km_ent     = float(ct_row['KmEntrega'] or 0)
            km_rod     = km_dev - km_ent if km_dev > km_ent else 0
            DIAS = {'Diaria':1,'Semanal':7,'Quinzenal':15,'Mensal':30}
            qtd   = int(ct_row['QtdePeriodos'] or 1)
            # Backend fallback does NOT know additional days → use base contract only
            franquia_total = franquia * DIAS.get(ct_row['TipoAluguel'], 30) * qtd
            if franquia_total > 0 and km_rod > franquia_total and vlr_km_exc > 0:
                vlr_km_adicional = round((km_rod - franquia_total) * vlr_km_exc, 2)

    # Atualizar vínculo do veículo
    vlr_lavagem    = float(d.get('VlrLavagem', 0) or 0)
    vlr_avarias    = float(d.get('VlrAvarias', 0) or 0)
    vlr_diarias_ad = float(d.get('VlrDiariasAdicionais', 0) or 0)
    taxa_pct       = float(d.get('TaxaServicoPct', 0) or 0)
    vlr_servico    = round((vlr_km_adicional + vlr_lavagem + vlr_avarias + vlr_diarias_ad) * taxa_pct / 100, 2)

    c.execute("""UPDATE contrato_aluguel_veiculos
                 SET DtHrDevolucaoReal=?, KmDevolucao=?, StatusVei='Devolvido',
                     Avarias=?, CobraLavagem=?, VlrKmAdicional=?, ObsDevolucao=?,
                     VlrLavagem=?, VlrAvarias=?, VlrServico=?, VlrDiariasAdicionais=?
                 WHERE ID_Contrato=? AND ID_Veiculo=?""",
              (dt_dev, km_dev, avarias, cobra_lavagem, vlr_km_adicional, obs_dev,
               vlr_lavagem, vlr_avarias, vlr_servico, vlr_diarias_ad, id, vid))
    # Liberar veículo
    c.execute("UPDATE veiculos SET Status='Disponivel', IdClienteLocacao=NULL WHERE ID=?", (vid,))
    # Sync KmAtual from last km_devolucao
    c.execute("""UPDATE veiculos SET KmAtual = (
                SELECT MAX(NULLIF(KmDevolucao,0))
                FROM contrato_aluguel_veiculos WHERE ID_Veiculo=?
            ) WHERE ID=? AND (SELECT MAX(NULLIF(KmDevolucao,0)) FROM contrato_aluguel_veiculos WHERE ID_Veiculo=?) > 0""",
            (vid, vid, vid))

    # Verificar se todos os veículos foram devolvidos
    c.execute("""SELECT COUNT(*) n FROM contrato_aluguel_veiculos
                 WHERE ID_Contrato=? AND (StatusVei IS NULL OR StatusVei!='Devolvido')""", (id,))
    pendentes = c.fetchone()['n']
    if pendentes == 0:
        c.execute("""UPDATE contratos_aluguel
                     SET Status='Encerrado', DtHrDevolucaoReal=?, MotivoEncerramento=?
                     WHERE ID=?""", (dt_dev, obs or 'Todos os veículos devolvidos', id))

    # Get contrato_aluguel_veiculos ID for avarias link (BEFORE closing connection)
    c.execute("SELECT ID FROM contrato_aluguel_veiculos WHERE ID_Contrato=? AND ID_Veiculo=?", (id, vid))
    cav_row = c.fetchone()
    cav_id  = cav_row['ID'] if cav_row else None

    # ── Lançar adicionais no faturamento e livro razão ────────────────────────
    total_adicional = round(vlr_diarias_ad + vlr_km_adicional + vlr_lavagem + vlr_avarias, 2)
    if total_adicional > 0:
        c.execute("SELECT ID_Cliente, NContratoAluguel FROM contratos_aluguel WHERE ID=?", (id,))
        ct_info = c.fetchone()
        if ct_info:
            _lancar_adicionais_devolucao(
                c,
                contrato_id  = id,
                veiculo_id   = vid,
                cliente_id   = ct_info['ID_Cliente'],
                n_contrato   = ct_info['NContratoAluguel'] or f'#{id}',
                dt_dev       = dt_dev,
                vlr_diarias  = {
                    'plano': float(d.get('VlrPlanoAdd', 0) or 0),
                    'prot':  float(d.get('VlrProtAdd',  0) or 0),
                    'taxa':  float(d.get('VlrTaxaAdd',  0) or 0),
                },
                vlr_km            = vlr_km_adicional,
                vlr_lavagem       = vlr_lavagem,
                vlr_avarias       = vlr_avarias,
                km_adicional_qtd  = float(d.get('KmAdicionalQtd', 0) or 0),
                obs_devolucao     = obs_dev,
            )

    conn.commit(); conn.close()

    msg = 'Veículo devolvido. Contrato encerrado.' if pendentes == 0 else f'Veículo devolvido. {pendentes} veículo(s) ainda locado(s).'
    return jsonify({'message': msg, 'contrato_encerrado': pendentes == 0, 'cav_id': cav_id,
                    'total_adicional': total_adicional})

@app.route('/api/contratos_aluguel/<int:id>/encerrar', methods=['POST'])
def encerrar_contrato_aluguel(id):
    """Encerra o contrato, devolve veículos e gerencia parcelas:
    - Parcelas futuras abertas → Cancelado
    - Parcela em andamento (período parcial) → recalcula valor proporcional
    """
    conn = get_db(); c = conn.cursor()
    d = request.json
    dt_dev_str = d.get('DtHrDevolucaoReal') or (date.today().isoformat() + ' ' + __import__('time').strftime('%H:%M'))
    motivo     = d.get('MotivoEncerramento', 'Encerrado pelo usuário')
    km_dev     = float(d.get('KmDevolucao', 0) or 0)
    dt_enc     = datetime.strptime(dt_dev_str[:10], '%Y-%m-%d').date()

    # Dados do contrato para saber tipo/período
    c.execute("SELECT * FROM contratos_aluguel WHERE ID=?", (id,))
    ct = c.fetchone()
    if not ct:
        conn.close(); return jsonify({'error': 'Contrato não encontrado'}), 404
    tipo     = ct['TipoAluguel'] or 'Mensal'
    dias_per = PERIODO_DIAS.get(tipo, 30)
    vlr_per  = float(ct['VlrPeriodo'] or ct['VlrMensal'] or 0)
    vlr_plano = float(ct['VlrPlanoAluguel'] or 0)
    vlr_prot  = float(ct['VlrProtecao'] or 0)
    vlr_taxa  = float(ct['VlrTaxaServico'] or 0)

    # ── 1. Devolver todos os veículos ainda locados ───────────────────────────
    c.execute("""SELECT ID_Veiculo FROM contrato_aluguel_veiculos
                 WHERE ID_Contrato=? AND (StatusVei IS NULL OR StatusVei!='Devolvido')""", (id,))
    veics = [r['ID_Veiculo'] for r in c.fetchall()]
    for vid in veics:
        c.execute("""UPDATE contrato_aluguel_veiculos
                     SET DtHrDevolucaoReal=?, KmDevolucao=?, StatusVei='Devolvido'
                     WHERE ID_Contrato=? AND ID_Veiculo=?""", (dt_dev_str, km_dev, id, vid))
        c.execute("UPDATE veiculos SET Status='Disponivel', IdClienteLocacao=NULL WHERE ID=?", (vid,))

    # ── 2. Buscar parcelas abertas ou parciais do contrato ────────────────────
    c.execute("""SELECT * FROM aluguel_receber
                 WHERE IdContrato=? AND Status IN ('Aberto','Parcial')
                 ORDER BY Vencimento ASC""", (id,))
    parcelas = [dict(r) for r in c.fetchall()]

    canceladas = 0
    ajustadas  = 0

    for p in parcelas:
        try:
            dt_venc = datetime.strptime(p['Vencimento'][:10], '%Y-%m-%d').date()
        except:
            continue

        # Início do período desta parcela
        parcela_num = int(p['Parcela'] or 1)
        try:
            dt_inicio_contrato = datetime.strptime(ct['DataInicio'][:10], '%Y-%m-%d').date()
        except:
            dt_inicio_contrato = dt_venc - timedelta(days=dias_per)
        dt_inicio_parcela = dt_inicio_contrato + timedelta(days=dias_per * (parcela_num - 1))
        dt_fim_parcela    = dt_venc  # vencimento = fim do período

        if dt_enc >= dt_fim_parcela:
            # Período já completamente decorrido — não tocar (pode já ter sido recebida)
            continue

        if dt_enc < dt_inicio_parcela:
            # Encerramento antes do início desta parcela → cancelar totalmente
            c.execute("""UPDATE aluguel_receber
                         SET Status='Cancelado', VlrPendente=0, Observacao=?
                         WHERE ID=?""",
                      (f'Cancelada — contrato encerrado em {dt_enc.strftime("%d/%m/%Y")}', p['ID']))
            canceladas += 1

        else:
            # Encerramento cai dentro do período desta parcela → calcular proporção
            dias_decorridos = (dt_enc - dt_inicio_parcela).days
            if dias_decorridos <= 0:
                # Encerrado no próprio dia de início ou antes — cancela
                c.execute("""UPDATE aluguel_receber
                             SET Status='Cancelado', VlrPendente=0, Observacao=?
                             WHERE ID=?""",
                          (f'Cancelada — contrato encerrado em {dt_enc.strftime("%d/%m/%Y")}', p['ID']))
                canceladas += 1
                continue

            proporcao    = round(dias_decorridos / dias_per, 6)
            vlr_orig     = float(p['Valor'] or 0)
            vlr_recebido = float(p['VlrRecebido'] or 0)

            # Calcular valor proporcional baseado na composição (se disponível)
            if vlr_plano > 0 or vlr_prot > 0:
                vlr_prop_plano = round(vlr_plano * proporcao, 2)
                vlr_prop_prot  = round(vlr_prot  * proporcao, 2)
                vlr_prop_taxa  = round(vlr_taxa  * proporcao, 2)
                vlr_proporcional = vlr_prop_plano + vlr_prop_prot + vlr_prop_taxa
            else:
                vlr_proporcional = round(vlr_orig * proporcao, 2)

            novo_pendente = max(0, round(vlr_proporcional - vlr_recebido, 2))
            novo_status   = 'Recebido' if novo_pendente <= 0 else ('Parcial' if vlr_recebido > 0 else 'Aberto')
            obs = (f'Valor ajustado proporcional: {dias_decorridos}/{dias_per} dias '
                   f'({proporcao*100:.1f}%) — encerramento em {dt_enc.strftime("%d/%m/%Y")}')

            c.execute("""UPDATE aluguel_receber
                         SET Valor=?, VlrPendente=?, VlrPlano=?, VlrProtecao=?,
                             VlrTaxaServico=?, Status=?, Observacao=?
                         WHERE ID=?""",
                      (vlr_proporcional,
                       novo_pendente,
                       round(vlr_plano * proporcao, 2) if vlr_plano else p.get('VlrPlano', 0),
                       round(vlr_prot  * proporcao, 2) if vlr_prot  else p.get('VlrProtecao', 0),
                       round(vlr_taxa  * proporcao, 2) if vlr_taxa  else p.get('VlrTaxaServico', 0),
                       novo_status, obs, p['ID']))
            ajustadas += 1

    # ── 3. Atualizar status do contrato ───────────────────────────────────────
    c.execute("""UPDATE contratos_aluguel
                 SET Status='Encerrado', DtHrDevolucaoReal=?, MotivoEncerramento=?
                 WHERE ID=?""", (dt_dev_str, motivo, id))
    conn.commit(); conn.close()

    msg = f'Contrato encerrado. {len(veics)} veículo(s) devolvido(s).'
    if canceladas: msg += f' {canceladas} parcela(s) cancelada(s).'
    if ajustadas:  msg += f' {ajustadas} parcela(s) recalculada(s) proporcionalmente.'
    return jsonify({'message': msg, 'veiculos': len(veics), 'canceladas': canceladas, 'ajustadas': ajustadas})

@app.route('/api/contratos_aluguel/<int:id>/renovar', methods=['POST'])
def renovar_contrato_aluguel(id):
    """Renova o contrato: estende período e gera novas parcelas."""
    conn = get_db(); c = conn.cursor()
    d = request.json
    tipo_novo    = d.get('TipoAluguel')      # None = manter atual
    vlr_novo     = d.get('VlrPeriodo')       # None = manter atual
    qtd_nova     = int(d.get('QtdePeriodos', 1))
    nova_prev    = d.get('DtHrDevolucaoPrev')

    c.execute("SELECT * FROM contratos_aluguel WHERE ID=?", (id,)); ct = c.fetchone()
    if not ct: conn.close(); return jsonify({'error': 'Contrato não encontrado'}), 404

    tipo     = tipo_novo or ct['TipoAluguel'] or 'Mensal'
    vlr_per  = float(vlr_novo or ct['VlrPeriodo'] or ct['VlrMensal'] or 0)
    dias_per = PERIODO_DIAS.get(tipo, 30)

    # Ponto de partida = vencimento atual ou hoje
    venc_atual = ct['Vencimento'] or date.today().isoformat()
    try:
        d0 = datetime.strptime(venc_atual[:10], '%Y-%m-%d').date()
    except:
        d0 = date.today()

    novo_venc = str(d0 + timedelta(days=dias_per * qtd_nova))

    franq_km  = float(d.get('FranquiaKm') if d.get('FranquiaKm') is not None else (ct['FranquiaKm'] or 0))
    vlr_km    = float(d.get('VlrKmExcedente') if d.get('VlrKmExcedente') is not None else (ct['VlrKmExcedente'] or 0))
    c.execute("""UPDATE contratos_aluguel SET
                 Status='Ativo', TipoAluguel=?, VlrPeriodo=?, VlrMensal=?,
                 QtdePeriodos=?, QtdMeses=?, Vencimento=?,
                 DtHrDevolucaoPrev=?, FranquiaKm=?, VlrKmExcedente=?,
                 MotivoEncerramento=NULL
                 WHERE ID=?""",
              (tipo, vlr_per, vlr_per,
               (ct['QtdePeriodos'] or ct['QtdMeses'] or 1) + qtd_nova, qtd_nova,
               novo_venc, nova_prev or (novo_venc + ' 08:00'),
               franq_km, vlr_km, id))

    # Último número de parcela existente
    c.execute("SELECT COALESCE(MAX(Parcela),0) mp FROM aluguel_receber WHERE IdContrato=?", (id,))
    ultima_parc = c.fetchone()['mp']

    # Buscar veículos do contrato
    c.execute("SELECT ID_Veiculo FROM contrato_aluguel_veiculos WHERE ID_Contrato=?", (id,))
    veics = [r['ID_Veiculo'] for r in c.fetchall()]

    cfg_renov = _cfg_contas(c)
    id_cc_cli_rv = cfg_renov.get('clientes_loc')
    cc_taxa_rv   = cfg_renov.get('taxa_servico')
    cc_alug_rv, cc_prot_rv = _conta_receita_plano(c, ct['ID_PlanoAluguel'], ct['ID_PlanoProtecao'])
    vlr_plano_rv = float(ct['VlrPlanoAluguel'] or 0)
    vlr_prot_rv  = float(ct['VlrProtecao'] or 0)
    vlr_taxa_rv  = float(ct['VlrTaxaServico'] or 0)
    n_cont_rv    = ct['NContratoAluguel'] or f'CA-{id}'

    import time as _t_rv; hora_rv = _t_rv.strftime('%H%M%S')

    for p in range(1, qtd_nova + 1):
        venc = d0 + timedelta(days=dias_per * p)
        for vid in veics:
            c.execute("""INSERT INTO aluguel_receber
                        (ID_Cliente,ID_Veiculo,IdContrato,Parcela,Vencimento,
                         Valor,VlrRecebido,VlrPendente,Status)
                        VALUES (?,?,?,?,?,?,?,?,?)""",
                      (ct['ID_Cliente'], vid, id, ultima_parc + p, str(venc), vlr_per, 0, vlr_per, 'Aberto'))
            ar_rv_id = c.lastrowid

            # Lançamento de FATURAMENTO no Livro Razão (competência = vencimento)
            nl_rv = f"FAT{id:04d}-R{ultima_parc+p:03d}-{vid:03d}"
            desc_rv = f"Faturamento Locação {n_cont_rv} — Parc.{ultima_parc+p}"
            razao_rv = []
            vlr_fat_rv = vlr_plano_rv + vlr_prot_rv + vlr_taxa_rv
            if vlr_fat_rv > 0:
                razao_rv.append({'dc':'D','id_conta':id_cc_cli_rv,
                    'conta_nome':_nome_conta(c,id_cc_cli_rv) or 'Clientes — Locações a Receber',
                    'valor':vlr_fat_rv,'subtipo':'Faturamento','historico':desc_rv})
            if vlr_plano_rv > 0:
                razao_rv.append({'dc':'C','id_conta':cc_alug_rv,
                    'conta_nome':_nome_conta(c,cc_alug_rv) or 'Receita de Locação de Veículos',
                    'valor':vlr_plano_rv,'subtipo':'Plano','historico':desc_rv+' — Plano Aluguel'})
            if vlr_prot_rv > 0:
                razao_rv.append({'dc':'C','id_conta':cc_prot_rv,
                    'conta_nome':_nome_conta(c,cc_prot_rv) or 'Receita de Proteção Veicular',
                    'valor':vlr_prot_rv,'subtipo':'Protecao','historico':desc_rv+' — Proteção'})
            if vlr_taxa_rv > 0:
                razao_rv.append({'dc':'C','id_conta':cc_taxa_rv,
                    'conta_nome':_nome_conta(c,cc_taxa_rv) or 'Receita de Taxa de Serviço',
                    'valor':vlr_taxa_rv,'subtipo':'TaxaServico','historico':desc_rv+' — Taxa'})
            if razao_rv:
                _lancar_razao(c, None, nl_rv, str(venc), razao_rv,
                              'Faturamento', id_origem=ar_rv_id, id_veiculo=vid,
                              id_cliente=ct['ID_Cliente'], id_contrato=id, n_contrato=n_cont_rv)

    conn.commit(); conn.close()
    return jsonify({
        'message': f'Contrato renovado: +{qtd_nova} período(s) {tipo}. Novo vencimento: {novo_venc}',
        'novo_vencimento': novo_venc
    })

# ── NOTA DE DÉBITO ────────────────────────────────────────────────────────────
NOTA_DEBITO_BANCO = {
    'banco': 'BNB – Banco do Nordeste',
    'agencia': '67 – Patos',
    'conta': '57715-1',
    'tipo_conta': 'Conta Corrente',
    'pix': 'Agência 67 / Conta 57715-1',
}

def _nd_get_parcela_info(conn, id_contrato, mes, ano):
    """Busca vencimento exato e próximo vencimento de um contrato para mês/ano."""
    # Busca a parcela cujo vencimento cai no mês/ano selecionado
    # Para contratos multi-veículo, usa o 1º veículo como referência de datas
    rows = conn.execute("""
        SELECT ar.Vencimento, ar.Valor, ar.ID_Veiculo
        FROM aluguel_receber ar
        WHERE ar.IdContrato=?
          AND strftime('%Y',ar.Vencimento)=?
          AND strftime('%m',ar.Vencimento)=?
        ORDER BY ar.ID_Veiculo, ar.Parcela
        LIMIT 1
    """, (id_contrato, str(ano), f"{mes:02d}")).fetchone()

    if not rows:
        return None, None

    venc_real = rows['Vencimento']
    # Busca próximo vencimento (mesmo veículo, parcela posterior)
    prox = conn.execute("""
        SELECT ar.Vencimento FROM aluguel_receber ar
        WHERE ar.IdContrato=? AND ar.ID_Veiculo=? AND ar.Vencimento > ?
        ORDER BY ar.Vencimento LIMIT 1
    """, (id_contrato, rows['ID_Veiculo'], venc_real)).fetchone()
    prox_venc = prox['Vencimento'] if prox else None
    return venc_real, prox_venc

def _nd_get_veics_mes(conn, id_contrato, mes, ano):
    """Busca veículos com valor da parcela do mês/ano selecionado."""
    return conn.execute("""
        SELECT v.Placa, v.Modelo, v.Marca, v.TipoVeiculo, v.AnoFab, v.AnoModelo, v.Segmento,
               COALESCE(
                 (SELECT ar2.Valor FROM aluguel_receber ar2
                  WHERE ar2.IdContrato=cav.ID_Contrato AND ar2.ID_Veiculo=cav.ID_Veiculo
                    AND strftime('%Y',ar2.Vencimento)=?
                    AND strftime('%m',ar2.Vencimento)=?
                  LIMIT 1),
                 (SELECT ar3.Valor FROM aluguel_receber ar3
                  WHERE ar3.IdContrato=cav.ID_Contrato AND ar3.ID_Veiculo=cav.ID_Veiculo
                  ORDER BY ar3.Parcela LIMIT 1),
                 0
               ) AS VlrAluguel
        FROM contrato_aluguel_veiculos cav JOIN veiculos v ON cav.ID_Veiculo=v.ID
        WHERE cav.ID_Contrato=?
    """, (str(ano), f"{mes:02d}", id_contrato)).fetchall()


def _nd_html(ca, veiculos, cfg, mes, ano, num_nota, vencimento_real=None, prox_vencimento=None):
    """Gera HTML da Nota de Débito para WeasyPrint."""
    import calendar
    meses_pt = ['','Janeiro','Fevereiro','Março','Abril','Maio','Junho',
                'Julho','Agosto','Setembro','Outubro','Novembro','Dezembro']
    from datetime import datetime as _dt, timedelta as _td
    competencia = f"{meses_pt[mes].upper()}/{ano}"

    def fmtBR(v):
        try: return f"R$ {float(v):,.2f}".replace(',','X').replace('.',',').replace('X','.')
        except: return "R$ 0,00"

    def vlrOuNao(v):
        try:
            fv = float(v or 0)
            return fmtBR(fv) if fv > 0 else '<span style="color:#888;font-style:italic">Não contratado</span>'
        except: return '<span style="color:#888;font-style:italic">Não contratado</span>'

    # Vencimento exato da parcela (vindo do aluguel_receber)
    if vencimento_real:
        try: dt_venc_obj = _dt.strptime(str(vencimento_real)[:10], '%Y-%m-%d')
        except: dt_venc_obj = _dt(ano, mes, 1)
    else:
        try:
            dt_orig = ca.get('DtVencTitulo') or f"{ano}-{mes:02d}-01"
            dia = _dt.strptime(dt_orig[:10], '%Y-%m-%d').day
            import calendar as _cal
            dia = min(dia, _cal.monthrange(ano, mes)[1])
        except: dia = 1
        dt_venc_obj = _dt(ano, mes, dia)
    venc_fmt = dt_venc_obj.strftime('%d/%m/%Y')

    # Vigência: de vencimento_real até dia anterior ao próximo vencimento
    # Ou + 29 dias se não há próxima parcela
    vig_ini = dt_venc_obj.strftime('%d/%m/%Y')
    if prox_vencimento:
        try:
            dt_prox = _dt.strptime(str(prox_vencimento)[:10], '%Y-%m-%d')
            dt_fim_obj = dt_prox - _td(days=1)
        except: dt_fim_obj = dt_venc_obj + _td(days=29)
    else:
        dt_fim_obj = dt_venc_obj + _td(days=29)
    vig_fim = dt_fim_obj.strftime('%d/%m/%Y')

    # Logo base64 — tamanho fixo para xhtml2pdf não expandir
    logo_html = ''
    if cfg.get('LogoBase64'):
        mt = cfg.get('LogoMimeType','image/jpeg')
        b64 = cfg['LogoBase64']
        if len(b64) < 200000:
            logo_html = f'<img src="data:{mt};base64,{b64}" width="120" height="50" style="width:120px;height:50px;object-fit:contain;">'
        else:
            logo_html = f'<strong style="font-size:16px;color:#1a6b3a">{cfg.get("NomeEmpresa","")}</strong>'

    # Veículos rows — cada veículo usa seu próprio VlrAluguel (da 1ª parcela de aluguel_receber)
    veic_rows = ''
    total_veics = 0
    qtd_veics = len(veiculos)
    for i, v in enumerate(veiculos, 1):
        # Pega valor individual do veículo; fallback: VlrPlanoAluguel ÷ qtd_veics
        vlr_vei = float(v.get('VlrAluguel') or 0)
        if vlr_vei == 0:
            vlr_vei = float(ca.get('VlrPlanoAluguel') or ca.get('VlrMensal') or 0) / max(qtd_veics, 1)
        vlr_por_veic_fmt = fmtBR(vlr_vei)
        total_veics += vlr_vei
        veic_rows += f"""
        <tr>
            <td style="text-align:center;color:#666">{i}</td>
            <td style="font-weight:700;font-family:monospace;color:#1a6b3a">{v.get('Placa','—')}</td>
            <td>{v.get('Marca','')} {v.get('Modelo','—')}<br>
                <small style="color:#888">Ano {v.get('AnoFab','—')}/{v.get('AnoModelo','—')} · {v.get('TipoVeiculo','—')} · {v.get('Segmento','')}</small>
            </td>
            <td style="text-align:right;font-weight:700;color:#1a6b3a">{vlr_por_veic_fmt}</td>
        </tr>"""

    # Total = soma real dos valores individuais dos veículos
    vlr_plano  = total_veics
    vlr_prot   = float(ca.get('VlrProtecao') or 0)
    vlr_taxa   = float(ca.get('VlrTaxaServico') or 0)
    vlr_total  = vlr_plano + vlr_prot + vlr_taxa
    tipo_alug  = ca.get('TipoAluguel','Mensal')
    tipo_cont  = ca.get('TipoContrato','Locação')
    forma_pgto = ca.get('FormaPgto','PIX')
    ncontrato  = ca.get('NContratoAluguel','')

    nd = NOTA_DEBITO_BANCO
    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head><meta charset="UTF-8">
<style>
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  body {{ font-family: Arial, sans-serif; font-size: 11px; color: #222; background:#fff; }}
  .page {{ width: 794px; margin: 0 auto; padding: 28px 32px; }}
  .header {{ border-bottom: 3px solid #1a6b3a; padding-bottom:10px; margin-bottom:12px; overflow:hidden; }}
  .header-left {{ float:left; }}
  .header-right {{ float:right; text-align:right; }}
  .header-right h1 {{ font-size:20px; color:#1a6b3a; font-weight:700; margin:0; }}
  .header-right p {{ font-size:11px; color:#555; margin:2px 0 0; }}
  .clear {{ clear:both; }}
  .section {{ background:#f8f8f8; border:1px solid #ddd; border-radius:4px; padding:8px 12px; margin-bottom:8px; }}
  .section-title {{ font-size:9px; font-weight:700; color:#1a6b3a; letter-spacing:1px; text-transform:uppercase; margin-bottom:4px; }}
  .row2 {{ overflow:hidden; margin-bottom:8px; }}
  .col-l {{ float:left; width:49%; }}
  .col-r {{ float:right; width:49%; }}
  table {{ width:100%; border-collapse:collapse; margin-bottom:8px; }}
  table thead th {{ background:#1a6b3a; color:#fff; padding:6px 8px; font-size:10px; text-align:left; }}
  table tbody td {{ padding:6px 8px; border-bottom:1px solid #eee; vertical-align:middle; font-size:11px; }}
  table tbody tr:nth-child(even) {{ background:#f4f4f4; }}
  .totals {{ background:#fff; border:1px solid #ccc; border-radius:4px; padding:8px 12px; margin-bottom:8px; }}
  .total-row {{ overflow:hidden; padding:3px 0; font-size:11px; }}
  .total-row span:first-child {{ float:left; }}
  .total-row span:last-child {{ float:right; }}
  .total-row.main {{ font-size:14px; font-weight:700; color:#1a6b3a; border-top:2px solid #1a6b3a; margin-top:4px; padding-top:6px; }}
  .bank-box {{ background:#e8f5e9; border:1px solid #a5d6a7; border-radius:4px; padding:7px 12px; }}
  .bank-title {{ font-size:9px; font-weight:700; color:#1a6b3a; letter-spacing:1px; text-transform:uppercase; margin-bottom:5px; }}
  .bank-inline {{ font-size:11px; }}
  .bank-inline span {{ margin-right:18px; }}
  .bank-label {{ color:#666; font-size:9px; display:block; }}
  .footer {{ border-top:1px solid #ddd; margin-top:12px; padding-top:8px; font-size:9px; color:#888; text-align:center; }}
  .contrato-bar {{ background:#f0f0f0; border:1px solid #ddd; border-radius:4px; padding:6px 12px; margin-bottom:8px; font-size:11px; overflow:hidden; }}
  .contrato-bar span {{ margin-right:20px; }}
</style>
</head>
<body><div class="page">
  <!-- CABEÇALHO: logo esquerda, título direita -->
  <div class="header">
    <div class="header-left">{logo_html}</div>
    <div class="header-right">
      <h1>NOTA DE DÉBITO</h1>
      <p>Nº {num_nota}</p>
      <p style="font-size:12px;font-weight:700;color:#1a6b3a">Competência: {competencia}</p>
    </div>
    <div class="clear"></div>
  </div>

  <!-- LOCADORA / LOCATÁRIO em duas colunas -->
  <div class="row2">
    <div class="col-l">
      <div class="section">
        <div class="section-title">Locadora</div>
        <strong>{cfg.get('NomeEmpresa','')}</strong><br>
        CNPJ: {cfg.get('CNPJ','')}<br>
        {cfg.get('Endereco','')}, {cfg.get('Numero','')} {cfg.get('Complemento','').strip()}<br>
        {cfg.get('Bairro','')} – {cfg.get('Cidade','')}/{cfg.get('Estado','')} – CEP {cfg.get('CEP','')}<br>
        {cfg.get('NomeResponsavel','')} · {cfg.get('TelResponsavel','')}
      </div>
    </div>
    <div class="col-r">
      <div class="section">
        <div class="section-title">Locatário</div>
        <strong>{ca.get('NomeCliente','')}</strong><br>
        CNPJ: {ca.get('CNPJouCPF','')}<br>
        {ca.get('Endereco','')} {ca.get('Numero','')} – {ca.get('Cidade','')}/{ca.get('Estado','')}<br>
        Resp.: {ca.get('ResponsavelFinanceiro','')} · {ca.get('TelefoneFinanceiro','')}<br>
        <span style="color:#1a6b3a">{ca.get('EmailFinanceiro','')}</span>
      </div>
    </div>
    <div class="clear"></div>
  </div>

  <!-- CONTRATO -->
  <div class="contrato-bar">
    <span><span style="color:#666">Contrato:</span> <strong>{ncontrato}</strong></span>
    <span><span style="color:#666">Tipo:</span> {tipo_cont} {tipo_alug}</span>
    <span><span style="color:#666">Vigência:</span> {vig_ini} a {vig_fim}</span>
    <span><span style="color:#666">Forma Pgto:</span> {forma_pgto}</span>
  </div>

  <!-- VEÍCULOS -->
  <table>
    <thead><tr><th style="width:30px">#</th><th style="width:90px">Placa</th><th>Veículo</th><th style="width:100px;text-align:right">Valor</th></tr></thead>
    <tbody>{veic_rows}</tbody>
  </table>

  <!-- TOTAIS -->
  <div class="totals">
    <div class="total-row"><span>Plano de Aluguel:</span><span style="font-weight:600">{fmtBR(vlr_plano)}</span></div>
    <div class="total-row"><span>Proteção:</span><span>{vlrOuNao(vlr_prot)}</span></div>
    <div class="total-row"><span>Taxa de Serviço:</span><span>{vlrOuNao(vlr_taxa)}</span></div>
    <div class="total-row main"><span>TOTAL A PAGAR:</span><span>{fmtBR(vlr_total)}</span></div>
    <div class="total-row" style="margin-top:8px"><span style="color:#666">Vencimento:</span><span>{venc_fmt}</span></div>
  </div>

  <!-- DADOS BANCÁRIOS compacto -->
  <div class="bank-box">
    <div class="bank-title">Dados para Pagamento</div>
    <table style="width:100%;border:none;margin:0">
      <tr>
        <td style="border:none;padding:2px 12px 2px 0;width:50%">
          <span class="bank-label">Banco</span>
          <strong>{nd['banco']}</strong>
        </td>
        <td style="border:none;padding:2px 0;width:50%">
          <span class="bank-label">PIX (Agência / Conta Corrente)</span>
          <strong>{nd['pix']}</strong>
        </td>
      </tr>
    </table>
  </div>

  <div class="footer">
    Documento gerado pelo sistema RentGest Pro · {cfg.get('NomeEmpresa','')} · CNPJ {cfg.get('CNPJ','')}
  </div>
</div></body></html>"""
    return html

def _nd_num(c, conn, mes, ano):
    """Gera número sequencial de Nota de Débito."""
    seq = conn.execute("SELECT COUNT(*) FROM contratos_aluguel WHERE Status='Ativo'").fetchone()[0]
    return f"ND-{ano}-{seq:03d}"

@app.route('/api/nota_debito/<int:id_contrato>/dados', methods=['GET'])
def nota_debito_dados(id_contrato):
    mes = int(request.args.get('mes', date.today().month))
    ano = int(request.args.get('ano', date.today().year))
    conn = get_db(); c = conn.cursor()
    ca = conn.execute("""
        SELECT ca.*, cl.Razao NomeCliente, cl.Fantasia, cl.CNPJouCPF,
               cl.Endereco, cl.Numero, cl.Bairro, cl.Cidade, cl.Estado,
               cl.Email EmailResp, cl.EmailFinanceiro,
               cl.ResponsavelFinanceiro, cl.TelefoneFinanceiro
        FROM contratos_aluguel ca
        JOIN clientes cl ON ca.ID_Cliente = cl.ID
        WHERE ca.ID=?""", (id_contrato,)).fetchone()
    if not ca: conn.close(); return jsonify({'error':'Contrato não encontrado'}),404
    veics = _nd_get_veics_mes(conn, id_contrato, mes, ano)
    venc_real, prox_venc = _nd_get_parcela_info(conn, id_contrato, mes, ano)
    cfg = conn.execute("SELECT * FROM config_empresa LIMIT 1").fetchone()
    conn.close()
    ca_d = dict(ca); veics_d = [dict(v) for v in veics]; cfg_d = dict(cfg)
    return jsonify({'contrato': ca_d, 'veiculos': veics_d, 'config': cfg_d,
                    'mes': mes, 'ano': ano,
                    'vencimento_real': venc_real, 'prox_vencimento': prox_venc})

@app.route('/api/nota_debito/<int:id_contrato>/pdf', methods=['GET'])
def nota_debito_pdf(id_contrato):
    mes = int(request.args.get('mes', date.today().month))
    ano = int(request.args.get('ano', date.today().year))
    conn = get_db()
    ca = conn.execute("""
        SELECT ca.*, cl.Razao NomeCliente, cl.Fantasia, cl.CNPJouCPF,
               cl.Endereco, cl.Numero, cl.Bairro, cl.Cidade, cl.Estado,
               cl.Email EmailResp, cl.EmailFinanceiro,
               cl.ResponsavelFinanceiro, cl.TelefoneFinanceiro
        FROM contratos_aluguel ca
        JOIN clientes cl ON ca.ID_Cliente = cl.ID
        WHERE ca.ID=?""", (id_contrato,)).fetchone()
    if not ca: conn.close(); return jsonify({'error':'Contrato não encontrado'}),404
    veics = _nd_get_veics_mes(conn, id_contrato, mes, ano)
    venc_real, prox_venc = _nd_get_parcela_info(conn, id_contrato, mes, ano)
    cfg = conn.execute("SELECT * FROM config_empresa LIMIT 1").fetchone()
    c = conn.cursor()
    num_nota = _nd_num(c, conn, mes, ano)
    conn.close()
    ca_d = dict(ca); veics_d = [dict(v) for v in veics]; cfg_d = dict(cfg)
    html = _nd_html(ca_d, veics_d, cfg_d, mes, ano, num_nota, venc_real, prox_venc)
    try:
        from xhtml2pdf import pisa
        pdf_buf = io.BytesIO()
        pisa_status = pisa.CreatePDF(html, dest=pdf_buf, encoding='utf-8')
        if pisa_status.err:
            return jsonify({'error': 'Erro ao gerar PDF (xhtml2pdf)'}), 500
        pdf_bytes = pdf_buf.getvalue()
    except Exception as e:
        return jsonify({'error': f'Erro ao gerar PDF: {e}'}), 500
    meses_pt = ['','jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez']
    fname = f"ND-{ca_d['NContratoAluguel']}-{meses_pt[mes].upper()}-{ano}.pdf"
    return send_file(io.BytesIO(pdf_bytes), mimetype='application/pdf',
                     as_attachment=True, download_name=fname)

@app.route('/api/nota_debito/<int:id_contrato>/email', methods=['POST'])
def nota_debito_email(id_contrato):
    try:
        mes = int(request.json.get('mes', date.today().month))
        ano = int(request.json.get('ano', date.today().year))
    except Exception:
        return jsonify({'error': 'request.json inválido — verifique Content-Type'}), 400
    smtp_cfg = request.json.get('smtp', {}) if request.json else {}
    conn = get_db()
    ca = conn.execute("""
        SELECT ca.*, cl.Razao NomeCliente, cl.Fantasia, cl.CNPJouCPF,
               cl.Endereco, cl.Numero, cl.Bairro, cl.Cidade, cl.Estado,
               cl.Email EmailResp, cl.EmailFinanceiro,
               cl.ResponsavelFinanceiro, cl.TelefoneFinanceiro
        FROM contratos_aluguel ca JOIN clientes cl ON ca.ID_Cliente = cl.ID
        WHERE ca.ID=?""", (id_contrato,)).fetchone()
    if not ca: conn.close(); return jsonify({'error':'Contrato não encontrado'}),404
    veics = _nd_get_veics_mes(conn, id_contrato, mes, ano)
    venc_real, prox_venc = _nd_get_parcela_info(conn, id_contrato, mes, ano)
    cfg = conn.execute("SELECT * FROM config_empresa LIMIT 1").fetchone()
    c = conn.cursor(); num_nota = _nd_num(c, conn, mes, ano); conn.close()
    ca_d = dict(ca); veics_d = [dict(v) for v in veics]; cfg_d = dict(cfg)
    email_to = ca_d.get('EmailFinanceiro','').strip()
    email_cc = ca_d.get('EmailResp','').strip()
    if not email_to: return jsonify({'error':'Cliente sem e-mail financeiro cadastrado'}),400
    html = _nd_html(ca_d, veics_d, cfg_d, mes, ano, num_nota, venc_real, prox_venc)
    try:
        from xhtml2pdf import pisa
        pdf_buf = io.BytesIO()
        pisa.CreatePDF(html, dest=pdf_buf, encoding='utf-8')
        pdf_bytes = pdf_buf.getvalue()
    except Exception as e:
        return jsonify({'error': f'Erro ao gerar PDF: {e}'}), 500
    meses_pt = ['','jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez']
    fname = f"ND-{ca_d['NContratoAluguel']}-{meses_pt[mes].upper()}-{ano}.pdf"
    competencia = f"{meses_pt[mes].upper()}/{ano}"
    vlr_total = float(ca_d.get('VlrPlanoAluguel') or 0) + float(ca_d.get('VlrProtecao') or 0) + float(ca_d.get('VlrTaxaServico') or 0)
    def fmtBR(v):
        return f"R$ {v:,.2f}".replace(',','X').replace('.',',').replace('X','.')
    placas_str = ', '.join(v['Placa'] for v in veics_d)
    corpo = f"""Prezado(a) {ca_d.get('ResponsavelFinanceiro','')},

Segue em anexo a Nota de Débito referente à competência {competencia}:

  • Contrato: {ca_d['NContratoAluguel']}
  • Veículo(s): {placas_str}
  • Total a Pagar: {fmtBR(vlr_total)}
  • Vencimento: {ca_d.get('DtVencTitulo','')}
  • Pagamento: PIX – BNB Ag. 67 / Cc. 57715-1

Atenciosamente,
{cfg_d.get('NomeEmpresa','')}
{cfg_d.get('NomeResponsavel','')} – {cfg_d.get('TelResponsavel','')}"""
    try:
        import smtplib
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText
        from email.mime.base import MIMEBase
        from email import encoders
        smtp_host = smtp_cfg.get('host','smtp.gmail.com')
        smtp_port = int(smtp_cfg.get('port', 587))
        smtp_user = smtp_cfg.get('user', cfg_d.get('Email',''))
        smtp_pass = smtp_cfg.get('password','')
        msg = MIMEMultipart()
        msg['From']    = smtp_user
        msg['To']      = email_to
        msg['Subject'] = f"Nota de Débito – {ca_d.get('NomeCliente','')} – {competencia}"
        if email_cc: msg['Cc'] = email_cc
        msg.attach(MIMEText(corpo, 'plain', 'utf-8'))
        part = MIMEBase('application','pdf')
        part.set_payload(pdf_bytes)
        encoders.encode_base64(part)
        part.add_header('Content-Disposition','attachment',filename=fname)
        msg.attach(part)
        recips = [email_to] + ([email_cc] if email_cc else [])
        with smtplib.SMTP(smtp_host, smtp_port) as srv:
            srv.ehlo(); srv.starttls(); srv.login(smtp_user, smtp_pass)
            srv.sendmail(smtp_user, recips, msg.as_string())
        return jsonify({'ok': True, 'enviado_para': email_to, 'cc': email_cc, 'arquivo': fname})
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        print("SMTP ERROR:", tb)
        return jsonify({'error': f'Erro ao enviar e-mail: {str(e)}', 'detail': tb[-800:]}), 500

@app.route('/api/nota_debito/lote/email', methods=['POST'])
def nota_debito_lote_email():
    """Envia notas de múltiplos contratos do mesmo cliente em 1 e-mail."""
    ids = request.json.get('ids', [])
    mes = int(request.json.get('mes', date.today().month))
    ano = int(request.json.get('ano', date.today().year))
    smtp_cfg = request.json.get('smtp', {})
    if not ids: return jsonify({'error':'Nenhum contrato informado'}),400
    conn = get_db()
    cfg_d = dict(conn.execute("SELECT * FROM config_empresa LIMIT 1").fetchone())
    pdfs = []
    email_to = email_cc = ''
    cliente_nome = ''
    total_geral = 0
    linhas_resumo = []
    meses_pt = ['','jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez']
    competencia = f"{meses_pt[mes].upper()}/{ano}"
    def fmtBR(v):
        return f"R$ {v:,.2f}".replace(',','X').replace('.',',').replace('X','.')
    for id_c in ids:
        ca = conn.execute("""
            SELECT ca.*, cl.Razao NomeCliente, cl.Fantasia, cl.CNPJouCPF,
                   cl.Endereco, cl.Numero, cl.Bairro, cl.Cidade, cl.Estado,
                   cl.Email EmailResp, cl.EmailFinanceiro,
                   cl.ResponsavelFinanceiro, cl.TelefoneFinanceiro
            FROM contratos_aluguel ca JOIN clientes cl ON ca.ID_Cliente = cl.ID
            WHERE ca.ID=?""", (id_c,)).fetchone()
        if not ca: continue
        ca_d = dict(ca)
        veics = [dict(v) for v in _nd_get_veics_mes(conn, id_c, mes, ano)]
        venc_real_l, prox_venc_l = _nd_get_parcela_info(conn, id_c, mes, ano)
        c = conn.cursor()
        num_nota = _nd_num(c, conn, mes, ano)
        html = _nd_html(ca_d, veics, cfg_d, mes, ano, num_nota, venc_real_l, prox_venc_l)
        try:
            from xhtml2pdf import pisa
            pb = io.BytesIO()
            pisa.CreatePDF(html, dest=pb, encoding='utf-8')
            pdf_b = pb.getvalue()
        except Exception as e:
            conn.close(); return jsonify({'error': f'Erro PDF contrato {id_c}: {e}'}),500
        fname = f"ND-{ca_d['NContratoAluguel']}-{meses_pt[mes].upper()}-{ano}.pdf"
        pdfs.append((fname, pdf_b))
        if not email_to: email_to = ca_d.get('EmailFinanceiro','').strip()
        if not email_cc: email_cc = ca_d.get('EmailResp','').strip()
        if not cliente_nome: cliente_nome = ca_d.get('NomeCliente','')
        vlr = float(ca_d.get('VlrPlanoAluguel') or 0) + float(ca_d.get('VlrProtecao') or 0) + float(ca_d.get('VlrTaxaServico') or 0)
        total_geral += vlr
        placas_str = ', '.join(v['Placa'] for v in veics)
        linhas_resumo.append(f"  • {ca_d['NContratoAluguel']} — {placas_str} — {fmtBR(vlr)}")
    conn.close()
    if not email_to: return jsonify({'error':'Cliente sem e-mail financeiro cadastrado'}),400
    corpo = f"""Prezado(a) Responsável Financeiro,

Segue(m) em anexo as Notas de Débito referentes à competência {competencia}:

{chr(10).join(linhas_resumo)}

  TOTAL GERAL: {fmtBR(total_geral)}
  Pagamento: PIX – BNB Ag. 67 / Cc. 57715-1

Atenciosamente,
{cfg_d.get('NomeEmpresa','')}
{cfg_d.get('NomeResponsavel','')} – {cfg_d.get('TelResponsavel','')}"""
    try:
        import smtplib
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText
        from email.mime.base import MIMEBase
        from email import encoders
        smtp_host = smtp_cfg.get('host','smtp.gmail.com')
        smtp_port = int(smtp_cfg.get('port', 587))
        smtp_user = smtp_cfg.get('user', cfg_d.get('Email',''))
        smtp_pass = smtp_cfg.get('password','')
        msg = MIMEMultipart()
        msg['From']    = smtp_user
        msg['To']      = email_to
        msg['Subject'] = f"Notas de Débito – {cliente_nome} – {competencia}"
        if email_cc: msg['Cc'] = email_cc
        msg.attach(MIMEText(corpo, 'plain', 'utf-8'))
        for fname, pdf_b in pdfs:
            part = MIMEBase('application','pdf')
            part.set_payload(pdf_b)
            encoders.encode_base64(part)
            part.add_header('Content-Disposition','attachment',filename=fname)
            msg.attach(part)
        recips = [email_to] + ([email_cc] if email_cc else [])
        with smtplib.SMTP(smtp_host, smtp_port) as srv:
            srv.ehlo(); srv.starttls(); srv.login(smtp_user, smtp_pass)
            srv.sendmail(smtp_user, recips, msg.as_string())
        return jsonify({'ok': True, 'enviado_para': email_to, 'cc': email_cc,
                        'qtd_notas': len(pdfs), 'total': total_geral})
    except Exception as e:
        return jsonify({'error': f'Erro ao enviar e-mail: {str(e)}'}), 500


# ── PARCELAS ALUGUEL / RECEBIMENTOS ──────────────────────────────────────────
@app.route('/api/aluguel_receber', methods=['GET'])
def aluguel_receber():
    conn = get_db(); c = conn.cursor()
    status = request.args.get('status',''); q = request.args.get('q','')
    contrato_id = request.args.get('contrato_id','')
    sql = """SELECT ar.*, cl.Razao NomeCliente, v.Placa,
                    v.Modelo, v.Marca,
                    ca.NContratoAluguel,
                    p.Portador
             FROM aluguel_receber ar
             LEFT JOIN clientes cl ON ar.ID_Cliente=cl.ID
             LEFT JOIN veiculos v ON ar.ID_Veiculo=v.ID
             LEFT JOIN contratos_aluguel ca ON ar.IdContrato=ca.ID
             LEFT JOIN portadores p ON ar.IdPortador=p.ID
             WHERE 1=1"""
    params = []
    if status: sql += " AND ar.Status=?"; params.append(status)
    if q: sql += " AND (cl.Razao LIKE ? OR v.Placa LIKE ?)"; params += [f'%{q}%']*2
    if contrato_id: sql += " AND ar.IdContrato=?"; params.append(contrato_id)
    sql += " ORDER BY ar.Vencimento"
    c.execute(sql, params)
    return jsonify(fetch_close(c, conn))

@app.route('/api/aluguel_receber/<int:id>/receber', methods=['POST'])
def receber_aluguel(id):
    conn = get_db(); c = conn.cursor()
    d = request.json
    portador      = d.get('portador', 1)
    dt_rec        = d.get('data_recebimento') or date.today().isoformat()
    vlr_plano     = float(d.get('valor_plano',    0) or 0)
    vlr_prot      = float(d.get('valor_protecao', 0) or 0)
    vlr_taxa      = float(d.get('valor_taxa',     0) or 0)
    vlr_juros     = float(d.get('valor_juros',    0) or 0)
    vlr_multa     = float(d.get('valor_multa',    0) or 0)
    cc_juros      = d.get('cc_juros')
    cc_multa_cc   = d.get('cc_multa')
    cc_aluguel    = d.get('cc_aluguel')
    cc_protecao   = d.get('cc_protecao')
    cc_taxa       = d.get('cc_taxa')

    # Compatibilidade legada: valor_principal cobre tudo
    vlr_princ_leg = float(d.get('valor_principal', 0) or 0)
    if vlr_plano == 0 and vlr_prot == 0 and vlr_taxa == 0 and vlr_princ_leg > 0:
        vlr_plano = vlr_princ_leg  # legado — tudo como plano
    if vlr_plano == 0 and vlr_prot == 0 and vlr_taxa == 0 and vlr_juros == 0 and vlr_multa == 0:
        vlr_plano = float(d.get('valor_pago', 0) or 0)

    vlr_caucao      = float(d.get('valor_caucao', 0) or 0)
    cc_caucao       = d.get('cc_caucao')
    vlr_princ_total = vlr_plano + vlr_prot + vlr_taxa + vlr_caucao

    c.execute("""SELECT ar.*, cl.Razao NomeCliente
                 FROM aluguel_receber ar
                 LEFT JOIN clientes cl ON ar.ID_Cliente=cl.ID
                 WHERE ar.ID=?""", (id,))
    row = c.fetchone()
    if not row: conn.close(); return jsonify({'error': 'Parcela nao encontrada'}), 404

    valor_orig   = float(row['Valor'] or 0)
    vlr_rec_ant  = float(row['VlrRecebido'] or 0)
    vlr_rec_tot  = vlr_rec_ant + vlr_princ_total
    status = 'Recebido' if vlr_rec_tot >= (valor_orig * 0.99) else 'Parcial'

    c.execute("""UPDATE aluguel_receber
                 SET VlrRecebido=?, VlrPendente=?, Status=?, Recebimento=?, IdPortador=?
                 WHERE ID=?""",
              (vlr_rec_tot, max(0, valor_orig - vlr_rec_tot), status, dt_rec, portador, id))

    import time as _time; hora = _time.strftime('%H%M%S'); seq = [0]
    def next_nl(): seq[0]+=1; return f"AR{id:04d}-{hora}-{seq[0]:02d}"

    nome_cl   = (row['NomeCliente'] or '') or f'Parcela #{id}'
    parc_num  = row['Parcela'] or id
    id_vei    = row['ID_Veiculo'] if row['ID_Veiculo'] else None

    lancamentos = []
    if vlr_plano > 0:
        lancamentos.append((next_nl(), dt_rec, vlr_plano, portador,
            f"Aluguel {nome_cl} - Parc.{parc_num} Plano",
            'Receita', 'Plano', cc_aluguel))
    if vlr_prot > 0:
        lancamentos.append((next_nl(), dt_rec, vlr_prot, portador,
            f"Aluguel {nome_cl} - Parc.{parc_num} Proteção",
            'Receita', 'Protecao', cc_protecao))
    if vlr_taxa > 0:
        lancamentos.append((next_nl(), dt_rec, vlr_taxa, portador,
            f"Aluguel {nome_cl} - Parc.{parc_num} Taxa Serviço",
            'Receita', 'TaxaServico', cc_taxa))
    if vlr_juros > 0:
        lancamentos.append((next_nl(), dt_rec, vlr_juros, portador,
            f"Aluguel {nome_cl} - Parc.{parc_num} Juros Mora",
            'Receita', 'JurosMora', cc_juros))
    if vlr_multa > 0:
        lancamentos.append((next_nl(), dt_rec, vlr_multa, portador,
            f"Aluguel {nome_cl} - Parc.{parc_num} Multa Mora",
            'Receita', 'MultaMora', cc_multa_cc))

    # ── 1 lançamento consolidado no caixa/banco ──────────────────────────────
    vlr_total_alg = vlr_plano + vlr_prot + vlr_taxa + vlr_caucao + vlr_juros + vlr_multa
    nl_master_alg = f"AR{id:04d}-{hora}-00"
    desc_master_alg = f"Aluguel {nome_cl} - Parc.{parc_num}"
    c.execute("""INSERT INTO mov_caixa_banco
                 (NLancamento,DataMovimento,Valor,IdPortador,Descricao,Tipo,SubTipo,Origem,IdVeiculo)
                 VALUES (?,?,?,?,?,?,?,?,?)""",
              (nl_master_alg, dt_rec, vlr_total_alg, portador,
               desc_master_alg, 'Receita', 'Aluguel', 'Aluguel', id_vei))
    id_mov_alg = c.lastrowid

    # ── Livro Razão ───────────────────────────────────────────────────────────
    cfg_rec = _cfg_contas(c)
    id_cc_cli_rec  = cfg_rec.get('clientes_loc')
    id_cc_rjm      = cfg_rec.get('rec_multa_jur')  # Receita de Juros/Multa de Mora

    razao_alg = []
    # Débito em Caixa/Banco (entrada efetiva)
    razao_alg.append({'dc':'D','id_conta':None,'conta_nome':'Caixa/Banco',
        'valor':vlr_total_alg,'subtipo':'Recebimento','historico':desc_master_alg+' — Entrada Caixa'})
    # Crédito baixando Clientes — Locações a Receber (principal faturado)
    vlr_principal_rec = vlr_plano + vlr_prot + vlr_taxa + vlr_caucao
    if vlr_principal_rec > 0:
        razao_alg.append({'dc':'C','id_conta':id_cc_cli_rec,
            'conta_nome':_nome_conta(c,id_cc_cli_rec) or 'Clientes — Locações a Receber',
            'valor':vlr_principal_rec,'subtipo':'BaixaTítulo',
            'historico':desc_master_alg+' — Baixa de Título Provisionado'})
    # Crédito em Receita de Juros/Multa de Mora (não provisionados — reconhecidos no recebimento)
    if vlr_juros > 0:
        razao_alg.append({'dc':'C','id_conta':cc_juros or id_cc_rjm,
            'conta_nome':_nome_conta(c,cc_juros or id_cc_rjm) or 'Receita de Juros de Mora',
            'valor':vlr_juros,'subtipo':'ReceitaJurosMora',
            'historico':desc_master_alg+' — Juros Mora Recebido'})
    if vlr_multa > 0:
        razao_alg.append({'dc':'C','id_conta':cc_multa_cc or id_cc_rjm,
            'conta_nome':_nome_conta(c,cc_multa_cc or id_cc_rjm) or 'Receita de Multa de Mora',
            'valor':vlr_multa,'subtipo':'ReceitaMultaMora',
            'historico':desc_master_alg+' — Multa Mora Recebida'})

    id_cli_alg = row['ID_Cliente'] if row['ID_Cliente'] else None
    n_cont_alg = None
    if row['IdContrato']:
        c.execute("SELECT NContratoAluguel FROM contratos_aluguel WHERE ID=?", (row['IdContrato'],))
        nc_row = c.fetchone()
        n_cont_alg = nc_row['NContratoAluguel'] if nc_row else None

    _lancar_razao(c, id_mov_alg, nl_master_alg, dt_rec, razao_alg,
                  'Aluguel', id_origem=id, id_veiculo=id_vei,
                  id_cliente=id_cli_alg, id_contrato=row['IdContrato'] if row['IdContrato'] else None,
                  n_contrato=n_cont_alg)

    conn.commit(); conn.close()
    return jsonify({'message': f'Recebimento registrado - {status}'})

def _extrair_pdf(pdf_bytes):
    """Extrai cabeçalho, parcelas e totais de um PDF de Simulação BNB/FNE.
    Retorna (cabecalho: dict, parcelas: list[dict], totais: dict).
    """
    try:
        import pdfplumber
        import io, re as _re
    except ImportError:
        raise RuntimeError("Biblioteca pdfplumber não instalada. Execute: pip install pdfplumber")

    texto = ""
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for pg in pdf.pages:
            texto += (pg.extract_text() or "") + "\n"

    linhas = [l.strip() for l in texto.splitlines() if l.strip()]

    def achar(padrao, default=""):
        m = _re.search(padrao, texto, _re.IGNORECASE)
        return m.group(1).strip() if m else default

    def br2f(s):
        """Converte string numérica BR para float."""
        if not s: return 0.0
        s = str(s).replace("R$","").replace(" ","").strip()
        if "," in s and "." in s:
            if s.rindex(",") > s.rindex("."):
                s = s.replace(".","").replace(",",".")
            else:
                s = s.replace(",","")
        elif "," in s:
            partes = s.split(",")
            s = s.replace(",",".") if len(partes)==2 and len(partes[1])<=2 else s.replace(",","")
        elif "." in s:
            partes = s.split(".")
            if len(partes)==2 and len(partes[1])==3:
                s = s.replace(".","")
        try: return float(s)
        except: return 0.0

    # ── Cabeçalho ──────────────────────────────────────────────────────────────
    cabecalho = {
        "valor_emprestimo":   br2f(achar(r"Valor do Emp(?:r|é)stimo[:\s]+([\d\.\,]+)")),
        "data_contratacao":   achar(r"Data (?:da )?Contrata(?:ç|c)(?:ã|a)o[:\s]+([\d/]+)"),
        "prazo_meses":        achar(r"Prazo Total[:\s]+([\d]+)\s*[Mm]"),
        "carencia_meses":     achar(r"Car(?:ê|e)ncia[:\s]+([\d]+)\s*[Mm]"),
        "qtd_principal":      achar(r"Qtde?[.\s]+(?:Pagtos?|Pgtos?)[\s]+Principal[:\s]+([\d]+)"),
        "data_1a_principal":  achar(r"(?:Data )?1[aª°\.]+\s*Presta(?:ç|c)(?:ã|a)o\s*Princ[.:\s]+([\d/]+)"),
        "data_vencimento_final": achar(r"(?:Vencimento|Venc\.?)\s+Final[:\s]+([\d/]+)"),
        "data_1o_juros":      achar(r"(?:Data )?1[oº°\.]+\s*(?:Pgto|Pagto)\s*Juros[:\s]+([\d/]+)"),
        "taxa_aa_sem_bonus":  achar(r"Taxa[\s]+a\.a\.?[\s]+s/?[Bb](?:[oô]nus|\w+)[:\s]+([\d,\.]+)\s*%?"),
        "taxa_aa_com_bonus":  achar(r"Taxa[\s]+a\.a\.?[\s]+c/?[Bb](?:[oô]nus|\w+)[:\s]+([\d,\.]+)\s*%?"),
    }

    # ── Parcelas ───────────────────────────────────────────────────────────────
    # Padrão BNB: seq | data | juros s/bonus | principal | total s/bonus | juros c/bonus | total c/bonus
    RE_PARC = _re.compile(
        r"(\d{1,4})[\s|]+([\d]{2}/[\d]{2}/[\d]{4})[\s|]+"
        r"([\d\.\,]+)[\s|]+"
        r"([\d\.\,]+)[\s|]+"
        r"([\d\.\,]+)[\s|]+"
        r"([\d\.\,]+)[\s|]+"
        r"([\d\.\,]+)"
    )
    parcelas = []
    for m in RE_PARC.finditer(texto):
        seq   = int(m.group(1))
        data  = m.group(2)
        jsb   = br2f(m.group(3))
        princ = br2f(m.group(4))
        tsb   = br2f(m.group(5))
        jcb   = br2f(m.group(6))
        tcb   = br2f(m.group(7))
        tipo  = "Carencia" if princ == 0 else "Amortizacao"
        parcelas.append({
            "seq":       seq,
            "data":      data,
            "data_br":   data,
            "juros_sb":  jsb,
            "principal": princ,
            "total_sb":  tsb,
            "juros_cb":  jcb,
            "total_cb":  tcb,
            "tipo":      tipo,
        })

    # ── Totais ─────────────────────────────────────────────────────────────────
    totais = {
        "total_juros_sb":  sum(p["juros_sb"]  for p in parcelas),
        "total_principal": sum(p["principal"] for p in parcelas),
        "total_geral_sb":  sum(p["total_sb"]  for p in parcelas),
        "total_juros_cb":  sum(p["juros_cb"]  for p in parcelas),
        "total_geral_cb":  sum(p["total_cb"]  for p in parcelas),
    }
    # Tentar capturar totais impressos no PDF (mais precisos)
    tot_map = [
        ("total_juros_sb",  r"Total Juros s/?[Bb][oô]nus[:\s]+([\d\.\,]+)"),
        ("total_principal", r"Total Principal[:\s]+([\d\.\,]+)"),
        ("total_geral_sb",  r"Total Geral s/?[Bb][oô]nus[:\s]+([\d\.\,]+)"),
        ("total_juros_cb",  r"Total Juros c/?[Bb][oô]nus[:\s]+([\d\.\,]+)"),
        ("total_geral_cb",  r"Total Geral c/?[Bb][oô]nus[:\s]+([\d\.\,]+)"),
    ]
    for chave, padrao in tot_map:
        val = achar(padrao)
        if val: totais[chave] = br2f(val)

    return cabecalho, parcelas, totais


@app.route('/api/financiamentos/importar_pdf', methods=['POST'])
def importar_pdf_financiamento():
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400
    f = request.files['file']
    if not f.filename.lower().endswith('.pdf'):
        return jsonify({'error': 'Arquivo deve ser PDF'}), 400
    try:
        cabecalho, parcelas, totais = _extrair_pdf(f.read())
    except Exception as e:
        return jsonify({'error': f'Falha ao processar PDF: {str(e)}'}), 500
    if not parcelas:
        return jsonify({'error': 'Nenhuma parcela encontrada. Verifique se o PDF é uma Simulação BNB/FNE.'}), 400
    return jsonify({'cabecalho': cabecalho, 'parcelas': parcelas,
                    'totais': totais, 'total_parcelas': len(parcelas)})


@app.route('/api/financiamentos/exportar_xlsx_pdf', methods=['POST'])
def exportar_xlsx_pdf():
    """Recebe JSON revisado (cabecalho + parcelas) e retorna planilha .xlsx para download."""
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        return jsonify({'error': 'openpyxl não instalado. Execute: pip install openpyxl'}), 500

    data = request.get_json(force=True)
    cab      = data.get('cabecalho', {})
    parcelas = data.get('parcelas', [])
    totais   = data.get('totais', {})

    wb = openpyxl.Workbook()

    # ── Estilos ──────────────────────────────────────────────────────────────
    def fill(hex_color):
        return PatternFill('solid', fgColor=hex_color)
    def font(bold=False, color='000000', size=11):
        return Font(bold=bold, color=color, size=size)
    def border_thin():
        s = Side(style='thin', color='CCCCCC')
        return Border(left=s, right=s, top=s, bottom=s)
    def center():
        return Alignment(horizontal='center', vertical='center', wrap_text=True)
    def money(ws, row, col, value):
        c = ws.cell(row=row, column=col, value=round(float(value or 0), 2))
        c.number_format = 'R$ #,##0.00'
        c.alignment = Alignment(horizontal='right')
        return c

    HDR_FILL   = fill('1B3A6B')
    CAR_FILL   = fill('FEF3C7')
    PRINC_FILL = fill('F0FDF4')
    TOT_FILL   = fill('DBEAFE')

    # ── ABA 1: RESUMO ─────────────────────────────────────────────────────────
    ws1 = wb.active
    ws1.title = 'Resumo'
    ws1.column_dimensions['A'].width = 32
    ws1.column_dimensions['B'].width = 22

    def resumo_linha(label, valor, is_money=False, bold=False):
        row = ws1.max_row + 1
        a = ws1.cell(row=row, column=1, value=label)
        a.font = Font(bold=bold, size=11)
        a.border = border_thin()
        if is_money:
            b = ws1.cell(row=row, column=2, value=round(float(valor or 0), 2))
            b.number_format = 'R$ #,##0.00'
            b.alignment = Alignment(horizontal='right')
        else:
            b = ws1.cell(row=row, column=2, value=str(valor or ''))
        b.font = Font(bold=bold, size=11)
        b.border = border_thin()

    # Título
    ws1.merge_cells('A1:B1')
    t = ws1['A1']
    t.value = 'SIMULAÇÃO BNB / FNE — RESUMO DO CONTRATO'
    t.font  = Font(bold=True, color='FFFFFF', size=13)
    t.fill  = fill('1B3A6B')
    t.alignment = center()
    ws1.row_dimensions[1].height = 28

    resumo_linha('Valor do Empréstimo',       cab.get('valor_emprestimo'),        True,  True)
    resumo_linha('Data da Contratação',        cab.get('data_contratacao'),        False)
    resumo_linha('Prazo Total (meses)',        cab.get('prazo_meses'),             False)
    resumo_linha('Carência (meses)',           cab.get('carencia_meses'),          False)
    resumo_linha('Qtde Pgtos Principal',       cab.get('qtd_principal'),           False)
    resumo_linha('Data 1ª Prestação Princ.',   cab.get('data_1a_principal'),       False)
    resumo_linha('Data Vencimento Final',      cab.get('data_vencimento_final'),   False)
    resumo_linha('Data 1º Pgto Juros',         cab.get('data_1o_juros'),           False)
    resumo_linha('Taxa a.a. sem Bônus (%)',    cab.get('taxa_aa_sem_bonus'),       False)
    resumo_linha('Taxa a.a. com Bônus (%)',    cab.get('taxa_aa_com_bonus'),       False)
    resumo_linha('', '')

    # Totais
    resumo_linha('Total Juros (s/ Bônus)',     totais.get('total_juros_sb'),       True,  True)
    resumo_linha('Total Principal',            totais.get('total_principal'),      True,  True)
    resumo_linha('Total Geral (s/ Bônus)',     totais.get('total_geral_sb'),       True,  True)
    resumo_linha('Total Juros (c/ Bônus)',     totais.get('total_juros_cb'),       True,  True)
    resumo_linha('Total Geral (c/ Bônus)',     totais.get('total_geral_cb'),       True,  True)
    resumo_linha('Total de Parcelas',          len(parcelas),                      False)
    resumo_linha('Parcelas de Carência',       sum(1 for p in parcelas if p.get('tipo')=='Carencia'), False)
    resumo_linha('Parcelas de Amortização',    sum(1 for p in parcelas if p.get('tipo')!='Carencia'), False)

    # ── ABA 2: TABELA DE PARCELAS ─────────────────────────────────────────────
    ws2 = wb.create_sheet('Tabela de Parcelas')
    headers = ['Seq.', 'Data', 'Juros s/Bônus', 'Principal', 'Total s/Bônus',
               'Juros c/Bônus', 'Total c/Bônus', 'Tipo']
    col_widths = [6, 14, 16, 16, 16, 16, 16, 12]
    for ci, (h, w) in enumerate(zip(headers, col_widths), 1):
        ws2.column_dimensions[get_column_letter(ci)].width = w
        c = ws2.cell(row=1, column=ci, value=h)
        c.font  = Font(bold=True, color='FFFFFF', size=10)
        c.fill  = fill('1B3A6B')
        c.alignment = center()
        c.border = border_thin()
    ws2.row_dimensions[1].height = 22

    tot_jsb = tot_princ = tot_tsb = tot_jcb = tot_tcb = 0.0
    for ri, p in enumerate(parcelas, 2):
        is_car = p.get('tipo') == 'Carencia'
        row_fill = CAR_FILL if is_car else PRINC_FILL

        def wc(col, val, fmt=None):
            c = ws2.cell(row=ri, column=col, value=val)
            c.fill   = row_fill
            c.border = border_thin()
            if fmt: c.number_format = fmt
            return c

        wc(1, p.get('seq'))
        wc(2, p.get('data_br') or p.get('data', ''))
        jsb = float(p.get('juros_sb') or 0)
        pri = float(p.get('principal') or 0)
        tsb = float(p.get('total_sb') or jsb + pri)
        jcb = float(p.get('juros_cb') or 0)
        tcb = float(p.get('total_cb') or jcb + pri)
        for col, val in [(3,jsb),(4,pri),(5,tsb),(6,jcb),(7,tcb)]:
            c = ws2.cell(row=ri, column=col, value=round(val,2))
            c.number_format = 'R$ #,##0.00'
            c.alignment = Alignment(horizontal='right')
            c.fill   = row_fill
            c.border = border_thin()
        wc(8, 'Carência' if is_car else 'Amortização').alignment = center()
        tot_jsb   += jsb
        tot_princ += pri
        tot_tsb   += tsb
        tot_jcb   += jcb
        tot_tcb   += tcb

    # Linha de totais
    tr = len(parcelas) + 2
    for ci, (label, val) in enumerate(
        [('TOTAL', ''), ('', ''), (tot_jsb,None),(tot_princ,None),(tot_tsb,None),(tot_jcb,None),(tot_tcb,None),('','')], 1
    ):
        c = ws2.cell(row=tr, column=ci, value=round(val,2) if isinstance(val,float) else label)
        c.font   = Font(bold=True, size=10)
        c.fill   = TOT_FILL
        c.border = border_thin()
        if isinstance(val, float):
            c.number_format = 'R$ #,##0.00'
            c.alignment = Alignment(horizontal='right')

    # ── ABA 3: ACOMPANHAMENTO ─────────────────────────────────────────────────
    ws3 = wb.create_sheet('Acompanhamento')
    hdrs3 = ['Seq.', 'Data Venc.', 'Juros c/Bônus', 'Principal', 'Total c/Bônus',
             'Valor Pago', 'Data Pagamento', 'Status', 'Observação']
    ws3.column_dimensions['A'].width = 6
    ws3.column_dimensions['B'].width = 14
    ws3.column_dimensions['C'].width = 16
    ws3.column_dimensions['D'].width = 16
    ws3.column_dimensions['E'].width = 16
    ws3.column_dimensions['F'].width = 16
    ws3.column_dimensions['G'].width = 16
    ws3.column_dimensions['H'].width = 12
    ws3.column_dimensions['I'].width = 24
    for ci, h in enumerate(hdrs3, 1):
        c = ws3.cell(row=1, column=ci, value=h)
        c.font      = Font(bold=True, color='FFFFFF', size=10)
        c.fill      = fill('1B3A6B')
        c.alignment = center()
        c.border    = border_thin()
    ws3.row_dimensions[1].height = 22

    for ri, p in enumerate(parcelas, 2):
        is_car    = p.get('tipo') == 'Carencia'
        row_fill2 = CAR_FILL if is_car else PRINC_FILL
        jcb = float(p.get('juros_cb') or 0)
        pri = float(p.get('principal') or 0)
        tcb = float(p.get('total_cb') or jcb + pri)

        def wc3(col, val, fmt=None):
            c = ws3.cell(row=ri, column=col, value=val)
            c.fill   = row_fill2
            c.border = border_thin()
            if fmt: c.number_format = fmt
            return c

        wc3(1, p.get('seq'))
        wc3(2, p.get('data_br') or p.get('data', ''))
        for col, val in [(3,jcb),(4,pri),(5,tcb)]:
            c = ws3.cell(row=ri, column=col, value=round(val,2))
            c.number_format = 'R$ #,##0.00'
            c.alignment = Alignment(horizontal='right')
            c.fill   = row_fill2
            c.border = border_thin()
        wc3(6, 0.0, 'R$ #,##0.00').alignment = Alignment(horizontal='right')
        wc3(7, '')   # data pagamento
        wc3(8, 'Pendente').alignment = center()
        wc3(9, '')   # observação

    # ── Retornar o arquivo ─────────────────────────────────────────────────────
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    dt_str = (cab.get('data_contratacao') or '').replace('/', '')
    filename = f'Simulacao_BNB_{dt_str or "FNE"}.xlsx'

    return send_file(
        buf,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=filename
    )


# ── CAIXA E BANCO ─────────────────────────────────────────────────────────────
@app.route('/api/rentacar_config', methods=['GET','POST','PUT'])
def rentacar_config():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM rentacar_config ORDER BY ID LIMIT 1")
        row = c.fetchone()
        conn.close()
        return jsonify(dict(row) if row else {'ID':None,'VlrLavagem':0,'TaxaServicoPct':0})
    d = request.json
    c.execute("SELECT ID FROM rentacar_config LIMIT 1")
    existing = c.fetchone()
    if existing:
        c.execute("UPDATE rentacar_config SET VlrLavagem=?,TaxaServicoPct=? WHERE ID=?",
                  (float(d.get('VlrLavagem',0)), float(d.get('TaxaServicoPct',0)), existing['ID']))
    else:
        c.execute("INSERT INTO rentacar_config (VlrLavagem,TaxaServicoPct) VALUES (?,?)",
                  (float(d.get('VlrLavagem',0)), float(d.get('TaxaServicoPct',0))))
    conn.commit(); conn.close()
    return jsonify({'message':'Configuração salva'})

@app.route('/api/rentacar_avaria_padrao', methods=['GET','POST'])
def rentacar_avaria_padrao():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM rentacar_avaria_padrao WHERE Ativo=1 ORDER BY Descricao")
        return jsonify(fetch_close(c, conn))
    d = request.json
    c.execute("INSERT INTO rentacar_avaria_padrao (Descricao,VlrPadrao,Ativo) VALUES (?,?,1)",
              (d['Descricao'], float(d.get('VlrPadrao',0))))
    conn.commit(); id_=c.lastrowid; conn.close()
    return jsonify({'id':id_,'message':'Item criado'})

@app.route('/api/rentacar_avaria_padrao/<int:id>', methods=['PUT','DELETE'])
def rentacar_avaria_padrao_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'DELETE':
        c.execute("UPDATE rentacar_avaria_padrao SET Ativo=0 WHERE ID=?", (id,))
        conn.commit(); conn.close(); return jsonify({'message':'Removido'})
    d = request.json
    c.execute("UPDATE rentacar_avaria_padrao SET Descricao=?,VlrPadrao=? WHERE ID=?",
              (d['Descricao'], float(d.get('VlrPadrao',0)), id))
    conn.commit(); conn.close(); return jsonify({'message':'Atualizado'})

@app.route('/api/devolucao_avarias', methods=['POST'])
def salvar_devolucao_avarias():
    conn = get_db(); c = conn.cursor()
    d = request.json
    id_cav = d.get('ID_ContratoVei')
    itens  = d.get('itens', [])
    # Remove existing for this contract vehicle
    c.execute("DELETE FROM devolucao_avarias WHERE ID_ContratoVei=?", (id_cav,))
    total_avarias = 0
    for item in itens:
        vlr_unit = float(item.get('vlrCobrado',0))
        qtd      = int(item.get('qtd',1))
        vlr_tot  = round(vlr_unit * qtd, 2)
        total_avarias += vlr_tot
        c.execute("INSERT INTO devolucao_avarias (ID_ContratoVei,Descricao,VlrUnitario,Qtd,VlrTotal,Obs) VALUES (?,?,?,?,?,?)",
                  (id_cav, item['Descricao'], vlr_unit, qtd, vlr_tot, item.get('obs','')))
    # Update VlrAvarias on contrato_aluguel_veiculos
    if id_cav:
        c.execute("UPDATE contrato_aluguel_veiculos SET VlrAvarias=? WHERE ID=?", (total_avarias, id_cav))
    conn.commit(); conn.close()
    return jsonify({'message':'Avarias salvas','total':total_avarias})


# ── LIVRO RAZÃO — helper ──────────────────────────────────────────────────────

def _lancar_adicionais_devolucao(c, contrato_id, veiculo_id, cliente_id,
                                  n_contrato, dt_dev,
                                  vlr_diarias, vlr_km, vlr_lavagem, vlr_avarias,
                                  km_adicional_qtd=0, obs_devolucao=''):
    # vlr_diarias can be float (total) or dict {plano, prot, taxa}
    """
    Cria um CONTRATO ADICIONAL (prefixo CAA) para cobranças da devolução.
    CA-2026-019 → CAA-2026-019. Uma parcela única com todos os adicionais.
    """
    vlr_diarias_num = (vlr_diarias.get('plano',0)+vlr_diarias.get('prot',0)+vlr_diarias.get('taxa',0)) if isinstance(vlr_diarias, dict) else vlr_diarias
    total = round(vlr_diarias_num + vlr_km + vlr_lavagem + vlr_avarias, 2)
    if total <= 0:
        return []

    cfg_cc    = _cfg_contas(c)
    id_cc_cli = cfg_cc.get('clientes_loc')
    id_cc_svc = cfg_cc.get('taxa_servico')   # Taxa de Serviço + Lavagem
    id_cc_km  = cfg_cc.get('rec_multa_jur')  # KM Excedente
    # Busca contas de plano de aluguel E proteção separadamente
    c.execute("SELECT ID_PlanoAluguel, ID_PlanoProtecao FROM contratos_aluguel WHERE ID=?", (contrato_id,))
    ct_row = c.fetchone()
    cc_alug, cc_prot = _conta_receita_plano(c,
        ct_row['ID_PlanoAluguel'] if ct_row else None,
        ct_row['ID_PlanoProtecao'] if ct_row else None)

    dt_str = dt_dev.split(' ')[0] if ' ' in dt_dev else dt_dev[:10]

    # Número do contrato adicional: CA-XXXX → CAA-XXXX
    if n_contrato.upper().startswith('CA-'):
        n_adicional = 'CAA-' + n_contrato[3:]
    elif n_contrato.upper().startswith('CA'):
        n_adicional = 'CAA' + n_contrato[2:]
    else:
        n_adicional = 'CAA-' + n_contrato

    # ── Criar contrato adicional ──────────────────────────────────────────────
    # CAA column mapping (dedicated columns for each adicional type):
    # VlrPlanoAluguel  = Plano das diárias adicionais
    # VlrProtecao      = Proteção das diárias adicionais
    # VlrTaxaServico   = Serviço das diárias adicionais
    # VlrKmAdicionalCA = KM Adicional
    # VlrLavagemCA     = Lavagem
    # VlrAvariasCA     = Avarias
    vlr_plano_add = float(vlr_diarias.get('plano', 0) if isinstance(vlr_diarias, dict) else vlr_diarias)
    vlr_prot_add  = float(vlr_diarias.get('prot',  0) if isinstance(vlr_diarias, dict) else 0)
    vlr_taxa_add  = float(vlr_diarias.get('taxa',  0) if isinstance(vlr_diarias, dict) else 0)
    vlr_diarias_total = vlr_plano_add + vlr_prot_add + vlr_taxa_add

    c.execute("""INSERT INTO contratos_aluguel
                 (NContratoAluguel, ID_Cliente, DataInicio, Vencimento,
                  TipoAluguel, VlrPeriodo, QtdePeriodos, VlrMensal, QtdMeses,
                  DtHrDevolucaoReal, Status, Observacao,
                  VlrPlanoAluguel, VlrProtecao, VlrTaxaServico,
                  VlrKmAdicionalCA, KmAdicionalCA, VlrLavagemCA, VlrAvariasCA,
                  ID_ContratoOrigem, TipoContrato)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (n_adicional, cliente_id, dt_str, dt_str,
               'Adicional', total, 1, total, 1,
               dt_dev, 'Encerrado',
               f'Adicionais devolucao contrato {n_contrato}',
               vlr_plano_add, vlr_prot_add, vlr_taxa_add,
               vlr_km, km_adicional_qtd, vlr_lavagem, vlr_avarias,
               contrato_id, 'Adicional'))
    caa_id = c.lastrowid

    # Vincular veículo ao contrato adicional
    # Use obs_devolucao passed directly from devolver_veiculo (already contains formatted avarias)
    c.execute("""INSERT INTO contrato_aluguel_veiculos
                 (ID_Contrato, ID_Veiculo, DtHrDevolucaoReal, StatusVei, ObsDevolucao)
                 VALUES (?,?,?,'Devolvido',?)""", (caa_id, veiculo_id, dt_dev, obs_devolucao))

    # ── Parcela única — VlrPlano/Prot/Taxa preenchidos com breakdown das diárias ──
    c.execute("""INSERT INTO aluguel_receber
                 (ID_Cliente, ID_Veiculo, IdContrato, Parcela, Vencimento,
                  Valor, VlrRecebido, VlrPendente, Status, TipoLancamento,
                  VlrPlano, VlrProtecao, VlrTaxaServico,
                  VlrDiariasAdicionais, VlrKmAdicional, VlrLavagem, VlrAvarias,
                  ID_ContratoPai)
                 VALUES (?,?,?,1,?,?,0,?,'Aberto','Adicional',?,?,?,?,?,?,?,?)""",
              (cliente_id, veiculo_id, caa_id, dt_str,
               total, total,
               vlr_plano_add, vlr_prot_add, vlr_taxa_add,
               vlr_diarias_num, vlr_km, vlr_lavagem, vlr_avarias,
               contrato_id))
    ar_id = c.lastrowid

    # ── Livro Razão ───────────────────────────────────────────────────────────
    razao_entries = [
        {'dc':'D', 'id_conta': id_cc_cli,
         'conta_nome': _nome_conta(c, id_cc_cli) or 'Clientes — Locações a Receber',
         'valor': total, 'subtipo': 'Faturamento',
         'historico': f'Adicionais Devolução {n_adicional}'},
    ]
    # Fix 1+2+4: Plano, Proteção e Taxa em lançamentos distintos com nomes corretos
    if vlr_plano_add > 0:
        razao_entries.append({'dc':'C', 'id_conta': cc_alug,
            'conta_nome': _nome_conta(c, cc_alug) or 'Receita de Locação de Veículos',
            'valor': vlr_plano_add, 'subtipo': 'Plano',
            'historico': f'Plano — Diárias Adicionais Dev. {n_contrato}'})
    if vlr_prot_add > 0:
        razao_entries.append({'dc':'C', 'id_conta': cc_prot,
            'conta_nome': _nome_conta(c, cc_prot) or 'Receita de Proteção Veicular',
            'valor': vlr_prot_add, 'subtipo': 'Protecao',
            'historico': f'Proteção — Diárias Adicionais Dev. {n_contrato}'})
    if vlr_taxa_add > 0:
        razao_entries.append({'dc':'C', 'id_conta': id_cc_svc,
            'conta_nome': _nome_conta(c, id_cc_svc) or 'Receita de Taxa de Serviço',
            'valor': vlr_taxa_add, 'subtipo': 'TaxaServico',
            'historico': f'Taxa de Serviço — Diárias Adicionais Dev. {n_contrato}'})
    if vlr_km > 0:
        razao_entries.append({'dc':'C', 'id_conta': id_cc_km,
            'conta_nome': _nome_conta(c, id_cc_km) or 'Receita de KM Excedente',
            'valor': vlr_km, 'subtipo': 'KmAdicional',
            'historico': f'KM Excedente — Dev. {n_contrato}'})
    # Fix 3: Lavagem e Avarias com nomes distintos
    if vlr_lavagem > 0:
        razao_entries.append({'dc':'C', 'id_conta': id_cc_svc,
            'conta_nome': _nome_conta(c, id_cc_svc) or 'Receita de Lavagem de Veículos',
            'valor': vlr_lavagem, 'subtipo': 'Lavagem',
            'historico': f'Lavagem — Dev. {n_contrato}'})
    if vlr_avarias > 0:
        razao_entries.append({'dc':'C', 'id_conta': id_cc_svc,
            'conta_nome': _nome_conta(c, id_cc_svc) or 'Receita de Avarias em Veículos',
            'valor': vlr_avarias, 'subtipo': 'Avarias',
            'historico': f'Avarias — Dev. {n_contrato}'})

    _lancar_razao(c, None, f"CAA{contrato_id:04d}", dt_str, razao_entries,
                  'Devolucao', id_origem=ar_id, id_veiculo=veiculo_id,
                  id_cliente=cliente_id, id_contrato=caa_id,
                  n_contrato=n_adicional)

    return [ar_id]




def _cfg_contas(c):
    """Retorna dict com contas contábeis configuradas em config_empresa."""
    c.execute("""SELECT IdContaClientesLocacao, IdContaClientesDiversos,
                        IdContaReceitaMultaJuros, IdContaDespesaMultaJuros,
                        IdContaTaxaServico,
                        IdContaImobilizado, IdContaFornecCompra,
                        IdContaFinanciamentos, IdContaDescontosReceber,
                        IdContaDescontosObtidos, IdContaJurosFinanciamento,
                        IdCCPadraoJuros, IdCCPadraoMora,
                        IdCCPadraoMulta, IdCCPadraoPrinc
                 FROM config_empresa LIMIT 1""")
    row = c.fetchone()
    if not row:
        return {}
    return {
        'clientes_loc':        row['IdContaClientesLocacao'],
        'clientes_div':        row['IdContaClientesDiversos'],
        'rec_multa_jur':       row['IdContaReceitaMultaJuros'],
        'desp_multa_jur':      row['IdContaDespesaMultaJuros'],
        'taxa_servico':        row['IdContaTaxaServico'],
        'imobilizado':         row['IdContaImobilizado'],
        'fornec_compra':       row['IdContaFornecCompra'],
        'financiamentos':      row['IdContaFinanciamentos'],
        'descontos_receber':   row['IdContaDescontosReceber'],
        'descontos_obtidos':   row['IdContaDescontosObtidos'],
        'juros_financiamento': row['IdContaJurosFinanciamento'],
        # Padrões salvos pelo usuário ao baixar Contas a Pagar
        'cc_padrao_juros':     row['IdCCPadraoJuros'],
        'cc_padrao_mora':      row['IdCCPadraoMora'],
        'cc_padrao_multa':     row['IdCCPadraoMulta'],
        'cc_padrao_princ':     row['IdCCPadraoPrinc'],
    }

def _conta_receita_plano(c, id_plano_alug, id_plano_prot):
    """Retorna (cc_aluguel, cc_prot) dos planos; fallback None."""
    cc_a = cc_p = None
    if id_plano_alug:
        c.execute("SELECT IdContaReceita FROM planos_aluguel WHERE ID=?", (id_plano_alug,))
        r = c.fetchone()
        if r: cc_a = r['IdContaReceita']
    if id_plano_prot:
        c.execute("SELECT IdContaReceita FROM planos_protecao WHERE ID=?", (id_plano_prot,))
        r = c.fetchone()
        if r: cc_p = r['IdContaReceita']
    return cc_a, cc_p



def _lancar_razao(c, id_mov, nl, data, entradas, origem, id_origem=None,
                  id_veiculo=None, id_cliente=None, id_contrato=None, n_contrato=None):
    """
    Insere partidas no livro_razao.
    entradas: lista de dicts com chaves:
        dc (D|C), id_conta, conta_nome, valor, subtipo, historico
    """
    for e in entradas:
        if not e.get('valor') or float(e['valor']) == 0:
            continue
        c.execute("""INSERT INTO livro_razao
                     (IdMovCaixa,Data,DC,IdContaContabil,ContaContabil,Valor,
                      SubTipo,Historico,Origem,IdOrigem,IdVeiculo,IdCliente,
                      IdContrato,NContratoAluguel,NLancamento)
                     VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (id_mov, data,
                   e.get('dc','D'), e.get('id_conta'), e.get('conta_nome',''),
                   float(e.get('valor',0)),
                   e.get('subtipo',''), e.get('historico',''),
                   origem, id_origem, id_veiculo, id_cliente, id_contrato, n_contrato,
                   nl))

def _nome_conta(c, id_conta):
    """Retorna nome snapshot da conta contábil."""
    if not id_conta:
        return ''
    c.execute("SELECT ContaContabil, Conta FROM contas_contabil WHERE ID=?", (id_conta,))
    row = c.fetchone()
    if not row:
        return ''
    return row['ContaContabil'] or row['Conta'] or ''


# ── LIVRO RAZÃO ───────────────────────────────────────────────────────────────
