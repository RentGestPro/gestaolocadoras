# -*- coding: utf-8 -*-
# ═══════════════════════════════════════════════
# RentGest Pro — routes_clientes
# Importado pelo app_core.py via register_routes()
# ═══════════════════════════════════════════════
from flask import request, jsonify, send_file
import sqlite3, os
from datetime import date, datetime

# Funções compartilhadas são importadas do core
# from app_core import app, get_db, fetch_close, _cfg_contas, _lancar_razao, _nome_conta

@app.route('/api/clientes', methods=['GET','POST'])
def clientes():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        q = request.args.get('q',''); tipo = request.args.get('tipo','')
        sql = "SELECT * FROM clientes WHERE 1=1"
        params = []
        if q: sql += " AND (Razao LIKE ? OR Fantasia LIKE ? OR CNPJouCPF LIKE ?)"; params += [f'%{q}%']*3
        if tipo: sql += " AND TipoCliente=?"; params.append(tipo)
        sql += " ORDER BY Razao"
        c.execute(sql, params)
        return jsonify(fetch_close(c, conn))
    d = request.json
    c.execute("""INSERT INTO clientes (CNPJouCPF,Razao,Fantasia,PessoaParaContato,
                Endereco,Numero,Complemento,Bairro,Cidade,Estado,CEP,
                Telefone,Celular,Email,TipoCliente,Status,
                InscricaoEstadual,InscricaoMunicipal,CPFAdministrador,
                ResponsavelFinanceiro,TelefoneFinanceiro,EmailFinanceiro,
                CNH,CNHCategoria,CNHVencimento,FotoBase64)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (d.get('CNPJouCPF',''), d['Razao'], d.get('Fantasia',''), d.get('PessoaParaContato',''),
               d.get('Endereco',''), d.get('Numero',''), d.get('Complemento',''),
               d.get('Bairro',''), d.get('Cidade',''), d.get('Estado',''), d.get('CEP',''),
               d.get('Telefone',''), d.get('Celular',''), d.get('Email',''),
               d.get('TipoCliente','Cliente'), d.get('Status','Ativo'),
               d.get('InscricaoEstadual',''), d.get('InscricaoMunicipal',''), d.get('CPFAdministrador',''),
               d.get('ResponsavelFinanceiro',''), d.get('TelefoneFinanceiro',''), d.get('EmailFinanceiro',''),
               d.get('CNH',''), d.get('CNHCategoria',''), d.get('CNHVencimento','') or None,
               d.get('FotoBase64') or None))
    conn.commit(); id_=c.lastrowid; conn.close(); return jsonify({'id':id_,'message':'Cliente criado'})

@app.route('/api/clientes/<int:id>', methods=['GET','PUT','DELETE'])
def cliente(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM clientes WHERE ID=?", (id,)); r=c.fetchone(); conn.close(); return jsonify(dict(r) if r else {})
    if request.method == 'PUT':
        d = request.json
        # Verificar se CPF/CNPJ está sendo alterado e se há vínculos
        c.execute("SELECT CNPJouCPF FROM clientes WHERE ID=?", (id,))
        atual = c.fetchone()
        if atual and d.get('CNPJouCPF','') != (atual['CNPJouCPF'] or ''):
            vinculos = 0
            for tbl, col in [('contratos_aluguel','ID_Cliente'),('aluguel_receber','ID_Cliente'),
                              ('contas_pagar','ID_Cliente'),('contas_receber','ID_Cliente')]:
                c.execute(f"SELECT COUNT(*) as n FROM {tbl} WHERE {col}=?", (id,))
                vinculos += c.fetchone()['n']
            if vinculos > 0:
                conn.close()
                return jsonify({'error': f'CPF/CNPJ não pode ser alterado — este cadastro possui {vinculos} lançamento(s) vinculado(s).'}), 409
        # Preservar TipoCliente existente se não vier no payload — evita sobrescrever Fornecedor → Cliente
        c.execute("SELECT TipoCliente FROM clientes WHERE ID=?", (id,))
        _tipo_atual = c.fetchone()
        _tipo_preservado = d.get('TipoCliente') or (_tipo_atual['TipoCliente'] if _tipo_atual else 'Cliente')
        c.execute("""UPDATE clientes SET CNPJouCPF=?,Razao=?,Fantasia=?,PessoaParaContato=?,
                    Endereco=?,Numero=?,Complemento=?,Bairro=?,Cidade=?,Estado=?,CEP=?,
                    Telefone=?,Celular=?,Email=?,TipoCliente=?,Status=?,
                    InscricaoEstadual=?,InscricaoMunicipal=?,CPFAdministrador=?,
                    ResponsavelFinanceiro=?,TelefoneFinanceiro=?,EmailFinanceiro=?,
                    CNH=?,CNHCategoria=?,CNHVencimento=?,
                    FotoBase64=COALESCE(NULLIF(?,''),FotoBase64) WHERE ID=?""",
                  (d.get('CNPJouCPF',''), d['Razao'], d.get('Fantasia',''), d.get('PessoaParaContato',''),
                   d.get('Endereco',''), d.get('Numero',''), d.get('Complemento',''),
                   d.get('Bairro',''), d.get('Cidade',''), d.get('Estado',''), d.get('CEP',''),
                   d.get('Telefone',''), d.get('Celular',''), d.get('Email',''),
                   _tipo_preservado, d.get('Status','Ativo'),
                   d.get('InscricaoEstadual',''), d.get('InscricaoMunicipal',''), d.get('CPFAdministrador',''),
                   d.get('ResponsavelFinanceiro',''), d.get('TelefoneFinanceiro',''), d.get('EmailFinanceiro',''),
                   d.get('CNH',''), d.get('CNHCategoria',''), d.get('CNHVencimento','') or None,
                   d.get('FotoBase64') or '', id))
        conn.commit(); conn.close(); return jsonify({'message':'Cliente atualizado'})
    # DELETE — verificar vínculos antes de excluir
    vinculos = 0
    detalhes = []
    for tbl, col, label in [('contratos_aluguel','ID_Cliente','Contratos de Aluguel'),
                              ('aluguel_receber','ID_Cliente','Parcelas de Aluguel'),
                              ('contas_pagar','ID_Cliente','Contas a Pagar'),
                              ('contas_receber','ID_Cliente','Contas a Receber')]:
        c.execute(f"SELECT COUNT(*) as n FROM {tbl} WHERE {col}=?", (id,))
        n = c.fetchone()['n']
        if n > 0:
            vinculos += n
            detalhes.append(f"{label}: {n}")
    if vinculos > 0:
        conn.close()
        return jsonify({'error': f'Não é possível excluir — existem lançamentos vinculados: {", ".join(detalhes)}'}), 409
    c.execute("DELETE FROM clientes WHERE ID=?", (id,)); conn.commit(); conn.close(); return jsonify({'message':'Removido'})

# ── VERIFICAR VÍNCULOS DO CLIENTE ─────────────────────────────────────────────
@app.route('/api/clientes/<int:id>/km_stats', methods=['GET'])
def cliente_km_stats(id):
    """Retorna estatísticas de KM do cliente com base no histórico de locações."""
    conn = get_db(); c = conn.cursor()
    c.execute("""
        SELECT ca.DtHrEntrega, ca.DtHrDevolucaoPrev, ca.DtHrDevolucaoReal,
               cav.KmEntrega, cav.KmDevolucao, ca.TipoAluguel, ca.QtdePeriodos
        FROM contratos_aluguel ca
        JOIN contrato_aluguel_veiculos cav ON cav.ID_Contrato = ca.ID
        WHERE ca.ID_Cliente = ?
          AND ca.Status IN ('Encerrado','Ativo')
          AND cav.KmEntrega > 0 AND cav.KmDevolucao > 0
        ORDER BY ca.DataInicio DESC
        LIMIT 20
    """, (id,))
    rows = c.fetchall()
    conn.close()

    if not rows:
        return jsonify({'total_contratos': 0, 'km_medio_diario': 0,
                        'km_total': 0, 'dias_total': 0, 'historico': []})

    from datetime import datetime as dt2
    PERIODO_DIAS = {'Diaria': 1, 'Semanal': 7, 'Quinzenal': 15, 'Mensal': 30}
    total_km = 0; total_dias = 0; historico = []

    for r in rows:
        km_ent = float(r['KmEntrega'] or 0)
        km_dev = float(r['KmDevolucao'] or 0)
        km_rod = km_dev - km_ent
        if km_rod <= 0:
            continue
        # Calcular dias reais ou estimados
        try:
            dt_ini = dt2.fromisoformat((r['DtHrEntrega'] or '').replace(' ','T').split('T')[0])
            dt_fim_str = (r['DtHrDevolucaoReal'] or r['DtHrDevolucaoPrev'] or '').replace(' ','T').split('T')[0]
            dt_fim = dt2.fromisoformat(dt_fim_str) if dt_fim_str else None
            dias = (dt_fim - dt_ini).days if dt_fim and dt_fim > dt_ini else                    PERIODO_DIAS.get(r['TipoAluguel'], 30) * int(r['QtdePeriodos'] or 1)
        except Exception:
            dias = PERIODO_DIAS.get(r['TipoAluguel'], 30) * int(r['QtdePeriodos'] or 1)

        if dias <= 0:
            continue
        total_km   += km_rod
        total_dias += dias
        historico.append({'km_rodado': round(km_rod, 1), 'dias': dias,
                          'media_diaria': round(km_rod / dias, 1)})

    km_medio_diario = round(total_km / total_dias, 1) if total_dias > 0 else 0

    return jsonify({
        'total_contratos': len(historico),
        'km_medio_diario': km_medio_diario,
        'km_total':        round(total_km, 1),
        'dias_total':      total_dias,
        'historico':       historico
    })


@app.route('/api/clientes/<int:id>/vinculos', methods=['GET'])
def cliente_vinculos(id):
    conn = get_db(); c = conn.cursor()
    total = 0
    detalhes = {}
    for tbl, col, label in [('contratos_aluguel','ID_Cliente','Contratos de Aluguel'),
                              ('aluguel_receber','ID_Cliente','Parcelas de Aluguel'),
                              ('contas_pagar','ID_Cliente','Contas a Pagar'),
                              ('contas_receber','ID_Cliente','Contas a Receber')]:
        c.execute(f"SELECT COUNT(*) as n FROM {tbl} WHERE {col}=?", (id,))
        n = c.fetchone()['n']
        detalhes[label] = n
        total += n
    conn.close()
    return jsonify({'total': total, 'detalhes': detalhes})

# ── TIPOS DE DOCUMENTOS ───────────────────────────────────────────────────────
@app.route('/api/doc_tipos', methods=['GET','POST'])
def doc_tipos():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        tipo_cliente = request.args.get('tipo_cliente','')
        c.execute("SELECT * FROM doc_tipos ORDER BY Nome")
        rows = fetch_close(c, conn)
        if tipo_cliente:
            rows = [r for r in rows if tipo_cliente in (r.get('TiposCliente') or '')]
        return jsonify(rows)
    d = request.json
    try:
        c.execute("""INSERT INTO doc_tipos (Nome,Descricao,TiposCliente,Obrigatorio,Ativo)
                     VALUES (?,?,?,?,?)""",
                  (d['Nome'], d.get('Descricao',''),
                   d.get('TiposCliente','PF,PJ'),
                   1 if d.get('Obrigatorio',True) else 0,
                   1 if d.get('Ativo',True) else 0))
        conn.commit(); id_=c.lastrowid; conn.close()
        return jsonify({'id':id_,'message':'Tipo de documento criado'})
    except Exception as e:
        conn.close(); return jsonify({'error': str(e)}), 400

@app.route('/api/doc_tipos/<int:id>', methods=['PUT','DELETE'])
def doc_tipo(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'PUT':
        d = request.json
        c.execute("""UPDATE doc_tipos SET Nome=?,Descricao=?,TiposCliente=?,Obrigatorio=?,Ativo=?
                     WHERE ID=?""",
                  (d['Nome'], d.get('Descricao',''),
                   d.get('TiposCliente','PF,PJ'),
                   1 if d.get('Obrigatorio',True) else 0,
                   1 if d.get('Ativo',True) else 0, id))
        conn.commit(); conn.close(); return jsonify({'message':'Atualizado'})
    # DELETE — verificar se há docs usando este tipo
    c.execute("SELECT COUNT(*) as n FROM cliente_docs WHERE ID_DocTipo=?", (id,))
    n = c.fetchone()['n']
    if n > 0:
        conn.close(); return jsonify({'error': f'Existem {n} documento(s) anexado(s) com este tipo. Remova-os antes.'}), 409
    c.execute("DELETE FROM doc_tipos WHERE ID=?", (id,))
    conn.commit(); conn.close(); return jsonify({'message':'Removido'})

# ── DOCUMENTOS DE CLIENTES ────────────────────────────────────────────────────
@app.route('/api/cliente_docs', methods=['GET'])
def cliente_docs_list():
    conn = get_db(); c = conn.cursor()
    cli_id = request.args.get('cliente_id','')
    sql = """SELECT cd.ID, cd.ID_Cliente, cd.ID_DocTipo, cd.NomeArquivo, cd.MimeType,
                    cd.Tamanho, cd.Observacao, cd.DataAnexo, cd.AnexadoPor,
                    dt.Nome as TipoNome, dt.Obrigatorio,
                    cl.Razao as ClienteNome, cl.TipoCliente
             FROM cliente_docs cd
             JOIN doc_tipos dt ON cd.ID_DocTipo = dt.ID
             JOIN clientes cl ON cd.ID_Cliente = cl.ID
             WHERE 1=1"""
    params = []
    if cli_id:
        sql += " AND cd.ID_Cliente=?"; params.append(cli_id)
    sql += " ORDER BY dt.Nome, cd.DataAnexo DESC"
    c.execute(sql, params)
    return jsonify(fetch_close(c, conn))

@app.route('/api/cliente_docs/upload', methods=['POST'])
def cliente_docs_upload():
    import base64
    conn = get_db(); c = conn.cursor()
    cli_id   = request.form.get('cliente_id')
    tipo_id  = request.form.get('tipo_id')
    obs      = request.form.get('observacao','')
    arquivo  = request.files.get('arquivo')
    if not cli_id or not tipo_id or not arquivo:
        conn.close(); return jsonify({'error':'Dados incompletos'}), 400
    dados_b64 = base64.b64encode(arquivo.read()).decode('utf-8')
    tamanho   = len(base64.b64decode(dados_b64))
    c.execute("""INSERT INTO cliente_docs
                 (ID_Cliente,ID_DocTipo,NomeArquivo,MimeType,Tamanho,Dados,Observacao)
                 VALUES (?,?,?,?,?,?,?)""",
              (cli_id, tipo_id, arquivo.filename, arquivo.mimetype,
               tamanho, dados_b64, obs))
    conn.commit(); id_=c.lastrowid; conn.close()
    return jsonify({'id':id_,'message':'Documento anexado com sucesso'})

@app.route('/api/cliente_docs/<int:id>/download', methods=['GET'])
def cliente_doc_download(id):
    import base64
    from flask import Response
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM cliente_docs WHERE ID=?", (id,))
    row = c.fetchone(); conn.close()
    if not row: return jsonify({'error':'Não encontrado'}), 404
    dados = base64.b64decode(row['Dados'])
    return Response(dados,
        headers={'Content-Disposition': f'inline; filename="{row["NomeArquivo"]}"'},
        mimetype=row['MimeType'] or 'application/octet-stream')

@app.route('/api/cliente_docs/<int:id>', methods=['DELETE'])
def cliente_doc_delete(id):
    conn = get_db(); c = conn.cursor()
    c.execute("DELETE FROM cliente_docs WHERE ID=?", (id,))
    conn.commit(); conn.close(); return jsonify({'message':'Removido'})

# ── RELATÓRIO DE AUDITORIA DE DOCUMENTOS ─────────────────────────────────────
@app.route('/api/cliente_docs/auditoria', methods=['GET'])
def auditoria_docs():
    conn = get_db(); c = conn.cursor()
    tipo_cliente = request.args.get('tipo_cliente','')
    cli_id       = request.args.get('cliente_id','')
    status_filt  = request.args.get('status','')  # 'ok','pendente','parcial'

    # Todos os clientes ativos
    sql_cli = "SELECT ID, Razao, CNPJouCPF, TipoCliente, Status FROM clientes WHERE Status='Ativo'"
    params_cli = []
    if tipo_cliente: sql_cli += " AND TipoCliente=?"; params_cli.append(tipo_cliente)
    if cli_id:       sql_cli += " AND ID=?"; params_cli.append(cli_id)
    sql_cli += " ORDER BY Razao"
    c.execute(sql_cli, params_cli)
    clientes_list = fetch_close(c, conn)

    conn2 = get_db(); c2 = conn2.cursor()

    # Todos os tipos ativos e obrigatórios
    c2.execute("SELECT * FROM doc_tipos WHERE Ativo=1 ORDER BY Nome")
    todos_tipos = [dict(r) for r in c2.fetchall()]

    # Todos os docs anexados
    c2.execute("""SELECT cd.ID_Cliente, cd.ID_DocTipo, cd.NomeArquivo, cd.DataAnexo
                  FROM cliente_docs cd""")
    docs_raw = c2.fetchall()
    conn2.close()

    # Indexar docs: {(cli_id, tipo_id): [lista]}
    docs_idx = {}
    for d in docs_raw:
        key = (d['ID_Cliente'], d['ID_DocTipo'])
        if key not in docs_idx: docs_idx[key] = []
        docs_idx[key].append({'NomeArquivo': d['NomeArquivo'], 'DataAnexo': d['DataAnexo']})

    resultado = []
    def detectar_pfpj(cnpjcpf):
        digits = ''.join(c for c in (cnpjcpf or '') if c.isdigit())
        return 'PJ' if len(digits) > 11 else 'PF'

    for cli in clientes_list:
        pfpj_base = detectar_pfpj(cli['CNPJouCPF'])
        chave = (cli['TipoCliente'] or 'Cliente') + pfpj_base  # ex: 'ClientePF', 'FornecedorPJ'
        # Tipos exigidos conforme chave exata (TipoCliente + PF/PJ)
        tipos_exigidos = [t for t in todos_tipos
                          if chave in [v.strip() for v in (t.get('TiposCliente') or '').split(',')]]
        total_exig  = len([t for t in tipos_exigidos if t['Obrigatorio']])
        total_anex  = 0
        itens = []
        for t in tipos_exigidos:
            docs = docs_idx.get((cli['ID'], t['ID']), [])
            anexado = len(docs) > 0
            if t['Obrigatorio'] and anexado: total_anex += 1
            itens.append({
                'tipo_id':    t['ID'],
                'tipo_nome':  t['Nome'],
                'obrigatorio': t['Obrigatorio'],
                'anexado':    anexado,
                'qtd_docs':   len(docs),
                'ultimo_doc': docs[0]['NomeArquivo'] if docs else None,
                'data_anexo': docs[0]['DataAnexo'] if docs else None,
            })

        if total_exig == 0:
            status = 'sem_exigencia'
        elif total_anex == total_exig:
            status = 'ok'
        elif total_anex == 0:
            status = 'pendente'
        else:
            status = 'parcial'

        if status_filt and status != status_filt: continue

        resultado.append({
            'cliente_id':   cli['ID'],
            'cliente_nome': cli['Razao'],
            'cnpj_cpf':     cli['CNPJouCPF'],
            'tipo_cliente': cli['TipoCliente'],
            'pfpj':         chave,
            'total_exigidos':  total_exig,
            'total_anexados':  total_anex,
            'status':          status,
            'itens':           itens,
        })

    return jsonify(resultado)


# ── DOWNLOAD PLANILHA MODELO — PARCELAS FINANCIAMENTO ─────────────────────────
@app.route('/api/clientes/importar/preview', methods=['POST'])
def importar_clientes_preview():
    """Recebe arquivo, devolve headers + primeiras linhas + mapeamento sugerido."""
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400
    f = request.files['file']
    try:
        headers, rows = _parse_import_file(f.stream, f.filename)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400

    mapeamento = _auto_map(headers)
    preview    = rows[:8]  # primeiras 8 linhas para exibição

    return jsonify({
        'headers':    headers,
        'preview':    preview,
        'total_rows': len(rows),
        'mapeamento': mapeamento,
        'campos_disponiveis': [{'campo': f, 'label': l} for f, l in CLIENTES_CAMPOS],
    })

@app.route('/api/clientes/importar/executar', methods=['POST'])
def importar_clientes_executar():
    """Recebe arquivo + mapeamento JSON, valida e insere no banco."""
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400
    f         = request.files['file']
    mapeamento = {}
    try:
        import json as _json
        mapeamento = _json.loads(request.form.get('mapeamento','{}'))
    except Exception:
        return jsonify({'error': 'Mapeamento inválido'}), 400

    duplicados_opcao = request.form.get('duplicados', 'pular')  # pular | atualizar | inserir

    try:
        headers, rows = _parse_import_file(f.stream, f.filename)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400

    if 'Razao' not in mapeamento.values():
        return jsonify({'error': 'O campo "Nome / Razão Social" é obrigatório no mapeamento.'}), 400

    try:
      conn = get_db(); c = conn.cursor()
      c.execute("SELECT ID, CNPJouCPF FROM clientes WHERE CNPJouCPF IS NOT NULL AND CNPJouCPF != ''")
      existentes = {row['CNPJouCPF'].strip(): row['ID'] for row in c.fetchall()}

      inseridos = 0; atualizados = 0; pulados = 0; erros = []

      col_idx = {campo: headers.index(col_orig) for col_orig, campo in mapeamento.items()
                 if col_orig in headers}

      def pegar(row, campo):
          idx = col_idx.get(campo)
          v = row[idx] if (idx is not None and idx < len(row)) else ''
          return str(v).strip() if v is not None else ''

      for i, row in enumerate(rows, start=2):
        try:
            razao = pegar(row, 'Razao')
            if not razao:
                erros.append({'linha': i, 'msg': 'Nome/Razão Social vazio — linha ignorada', 'row': list(row[:4])})
                pulados += 1
                continue

            cpf_cnpj = pegar(row, 'CNPJouCPF')
            tipo     = _normalizar_tipo(pegar(row, 'TipoCliente')) or 'ClientePF'
            status   = pegar(row, 'Status') or 'Ativo'
            if status not in ('Ativo','Inativo'): status = 'Ativo'

            dados = (
                pegar(row,'ID_ClienteOrigem'),
                cpf_cnpj, razao,
                pegar(row,'Fantasia'), pegar(row,'PessoaParaContato'),
                pegar(row,'Endereco'), pegar(row,'Numero'), pegar(row,'Complemento'),
                pegar(row,'Bairro'),   pegar(row,'Cidade'), pegar(row,'Estado'), pegar(row,'CEP'),
                pegar(row,'Telefone'), pegar(row,'Celular'), pegar(row,'Email'),
                tipo, status,
                pegar(row,'InscricaoEstadual'), pegar(row,'InscricaoMunicipal'),
                pegar(row,'CPFAdministrador'),
                pegar(row,'ResponsavelFinanceiro'), pegar(row,'TelefoneFinanceiro'), pegar(row,'EmailFinanceiro'),
            )

            # Verificar duplicata por CPF/CNPJ
            dup_id = existentes.get(cpf_cnpj) if cpf_cnpj else None

            if dup_id and duplicados_opcao == 'pular':
                pulados += 1
                continue
            elif dup_id and duplicados_opcao == 'atualizar':
                c.execute("""UPDATE clientes SET ID_ClienteOrigem=?,CNPJouCPF=?,Razao=?,Fantasia=?,PessoaParaContato=?,
                    Endereco=?,Numero=?,Complemento=?,Bairro=?,Cidade=?,Estado=?,CEP=?,
                    Telefone=?,Celular=?,Email=?,TipoCliente=?,Status=?,
                    InscricaoEstadual=?,InscricaoMunicipal=?,CPFAdministrador=?,
                    ResponsavelFinanceiro=?,TelefoneFinanceiro=?,EmailFinanceiro=? WHERE ID=?""",
                    dados + (dup_id,))
                atualizados += 1
            else:
                c.execute("""INSERT INTO clientes (ID_ClienteOrigem,CNPJouCPF,Razao,Fantasia,PessoaParaContato,
                    Endereco,Numero,Complemento,Bairro,Cidade,Estado,CEP,
                    Telefone,Celular,Email,TipoCliente,Status,
                    InscricaoEstadual,InscricaoMunicipal,CPFAdministrador,
                    ResponsavelFinanceiro,TelefoneFinanceiro,EmailFinanceiro)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", dados)
                if cpf_cnpj:
                    existentes[cpf_cnpj] = c.lastrowid
                inseridos += 1

        except Exception as e:
            erros.append({'linha': i, 'msg': str(e), 'row': list(row[:4]) if hasattr(row,'__getitem__') else []})
      conn.commit(); conn.close()
      return jsonify({
          'inseridos':   inseridos,
          'atualizados': atualizados,
          'pulados':     pulados,
          'erros':       erros[:50],
          'total':       inseridos + atualizados + pulados + len(erros),
      })
    except Exception as _outer:
      try: conn.close()
      except: pass
      return jsonify({'error': f'Erro interno na importação de clientes: {str(_outer)}'}), 500


@app.route('/api/fornecedores/importar/template', methods=['GET'])
def importar_fornecedores_template():
    """Devolve planilha XLSX de modelo para fornecedores (igual clientes, TipoCliente=Fornecedor)."""
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError:
        return jsonify({'error': 'openpyxl nao instalado'}), 500
    import io
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'Fornecedores'
    for col, (campo, label) in enumerate(CLIENTES_CAMPOS, 1):
        cell = ws.cell(row=1, column=col, value=label)
        cell.font      = Font(bold=True, color='FFFFFF', size=11)
        cell.fill      = PatternFill('solid', fgColor='a85a1a')
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = max(14, len(label)*0.9)
    for col, (campo, _) in enumerate(CLIENTES_CAMPOS, 1):
        cell = ws.cell(row=2, column=col, value=campo)
        cell.font  = Font(italic=True, color='666666', size=9)
        cell.fill  = PatternFill('solid', fgColor='F0F0F0')
    exemplos = [
        ['001','12.345.678/0001-90','Fornecedor Exemplo Ltda','Fornecedor Ltda','Fornecedor','Ativo',
         'Ana Lima','01310-100','Av. Industrial','500','','Bairro','São Paulo','SP',
         'contato@fornecedor.com','(11) 3000-0000','','','','','','',''],
    ]
    for r_idx, ex in enumerate(exemplos, 3):
        for c_idx, val in enumerate(ex[:len(CLIENTES_CAMPOS)], 1):
            ws.cell(row=r_idx, column=c_idx, value=val)
    ws.row_dimensions[1].height = 32; ws.freeze_panes = 'A3'
    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    from flask import send_file
    return send_file(buf, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                     as_attachment=True, download_name='modelo_fornecedores.xlsx')

@app.route('/api/fornecedores/importar/preview', methods=['POST'])
def importar_fornecedores_preview():
    """Preview idêntico ao de clientes."""
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400
    f = request.files['file']
    try:
        headers, rows = _parse_import_file(f.stream, f.filename)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    mapeamento = _auto_map(headers)
    return jsonify({
        'headers':    headers,
        'preview':    rows[:8],
        'total_rows': len(rows),
        'mapeamento': mapeamento,
        'campos_disponiveis': [{'campo': f, 'label': l} for f, l in CLIENTES_CAMPOS],
    })

@app.route('/api/fornecedores/importar/executar', methods=['POST'])
def importar_fornecedores_executar():
    """Executa importação de fornecedores — força TipoCliente=Fornecedor."""
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400
    f = request.files['file']
    import json as _json
    try:
        mapeamento = _json.loads(request.form.get('mapeamento','{}'))
    except Exception:
        return jsonify({'error': 'Mapeamento invalido'}), 400
    duplicados_opcao = request.form.get('duplicados', 'pular')
    try:
        headers, rows = _parse_import_file(f.stream, f.filename)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    if 'Razao' not in mapeamento.values():
        return jsonify({'error': 'O campo "Nome / Razao Social" e obrigatorio no mapeamento.'}), 400

    try:
      conn = get_db(); c = conn.cursor()
      c.execute("SELECT ID, CNPJouCPF FROM clientes WHERE CNPJouCPF IS NOT NULL AND CNPJouCPF != ''")
      existentes = {row['CNPJouCPF'].strip(): row['ID'] for row in c.fetchall()}
      inseridos = atualizados = pulados = 0; erros = []
      col_idx = {campo: headers.index(col_orig) for col_orig, campo in mapeamento.items() if col_orig in headers}

      def pegar(row, campo):
          idx = col_idx.get(campo)
          v = row[idx] if (idx is not None and idx < len(row)) else ''
          return str(v).strip() if v is not None else ''

      for i, row in enumerate(rows, start=2):
        try:
            razao = pegar(row, 'Razao')
            if not razao:
                erros.append({'linha': i, 'msg': 'Nome/Razao Social vazio', 'row': list(row[:4])}); pulados += 1; continue
            cpf_cnpj = pegar(row, 'CNPJouCPF')
            status   = pegar(row, 'Status') or 'Ativo'
            if status not in ('Ativo','Inativo'): status = 'Ativo'
            dados = (
                pegar(row,'ID_ClienteOrigem'), cpf_cnpj, razao,
                pegar(row,'Fantasia'), pegar(row,'PessoaParaContato'),
                pegar(row,'Endereco'), pegar(row,'Numero'), pegar(row,'Complemento'),
                pegar(row,'Bairro'), pegar(row,'Cidade'), pegar(row,'Estado'), pegar(row,'CEP'),
                pegar(row,'Telefone'), pegar(row,'Celular'), pegar(row,'Email'),
                'Fornecedor', status,   # ← força TipoCliente=Fornecedor
                pegar(row,'InscricaoEstadual'), pegar(row,'InscricaoMunicipal'),
                pegar(row,'CPFAdministrador'),
                pegar(row,'ResponsavelFinanceiro'), pegar(row,'TelefoneFinanceiro'), pegar(row,'EmailFinanceiro'),
            )
            dup_id = existentes.get(cpf_cnpj) if cpf_cnpj else None
            if dup_id and duplicados_opcao == 'pular':
                pulados += 1
            elif dup_id and duplicados_opcao == 'atualizar':
                c.execute("""UPDATE clientes SET ID_ClienteOrigem=?,CNPJouCPF=?,Razao=?,Fantasia=?,PessoaParaContato=?,
                    Endereco=?,Numero=?,Complemento=?,Bairro=?,Cidade=?,Estado=?,CEP=?,
                    Telefone=?,Celular=?,Email=?,TipoCliente=?,Status=?,
                    InscricaoEstadual=?,InscricaoMunicipal=?,CPFAdministrador=?,
                    ResponsavelFinanceiro=?,TelefoneFinanceiro=?,EmailFinanceiro=? WHERE ID=?""",
                    dados + (dup_id,)); atualizados += 1
            else:
                c.execute("""INSERT INTO clientes (ID_ClienteOrigem,CNPJouCPF,Razao,Fantasia,PessoaParaContato,
                    Endereco,Numero,Complemento,Bairro,Cidade,Estado,CEP,
                    Telefone,Celular,Email,TipoCliente,Status,
                    InscricaoEstadual,InscricaoMunicipal,CPFAdministrador,
                    ResponsavelFinanceiro,TelefoneFinanceiro,EmailFinanceiro)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", dados)
                if cpf_cnpj: existentes[cpf_cnpj] = c.lastrowid
                inseridos += 1
        except Exception as e:
            erros.append({'linha': i, 'msg': str(e), 'row': list(row[:4]) if hasattr(row,'__getitem__') else []})
      conn.commit(); conn.close()
      return jsonify({'inseridos': inseridos, 'atualizados': atualizados, 'pulados': pulados,
                      'erros': erros[:50], 'total': inseridos + atualizados + pulados + len(erros)})
    except Exception as _outer:
      try: conn.close()
      except: pass
      return jsonify({'error': f'Erro interno na importação: {str(_outer)}'}), 500

@app.route('/api/clientes/importar/grid', methods=['POST'])
def importar_clientes_grid():
    """Recebe rows JSON direto da planilha inline do frontend."""
    d = request.json or {}
    rows_json       = d.get('rows', [])       # list of dicts {campo: valor}
    duplicados_opcao = d.get('duplicados', 'pular')

    if not rows_json:
        return jsonify({'error': 'Nenhuma linha enviada'}), 400

    conn = get_db(); c = conn.cursor()
    c.execute("SELECT ID, CNPJouCPF, ID_ClienteOrigem FROM clientes WHERE CNPJouCPF IS NOT NULL AND CNPJouCPF != ''")
    existentes_cpf = {row['CNPJouCPF'].strip(): row['ID'] for row in c.fetchall()}
    c.execute("SELECT ID, ID_ClienteOrigem FROM clientes WHERE ID_ClienteOrigem IS NOT NULL AND ID_ClienteOrigem != ''")
    existentes_orig = {str(row['ID_ClienteOrigem']).strip(): row['ID'] for row in c.fetchall()}

    inseridos = 0; atualizados = 0; pulados = 0; erros = []

    for i, row in enumerate(rows_json, start=2):
        def pg(campo): return str(row.get(campo) or '').strip()

        razao = pg('Razao')
        if not razao:
            pulados += 1; continue

        cpf_cnpj      = pg('CNPJouCPF')
        id_orig       = pg('ID_ClienteOrigem')
        tipo          = _normalizar_tipo(pg('TipoCliente')) or 'ClientePF'
        status        = pg('Status') or 'Ativo'
        if status not in ('Ativo','Inativo'): status = 'Ativo'

        dados = (
            id_orig, cpf_cnpj, razao,
            pg('Fantasia'), pg('PessoaParaContato'),
            pg('Endereco'), pg('Numero'), pg('Complemento'),
            pg('Bairro'),   pg('Cidade'), pg('Estado'), pg('CEP'),
            pg('Telefone'), pg('Celular'), pg('Email'),
            tipo, status,
            pg('InscricaoEstadual'), pg('InscricaoMunicipal'),
            pg('CPFAdministrador'),
            pg('ResponsavelFinanceiro'), pg('TelefoneFinanceiro'), pg('EmailFinanceiro'),
        )

        # Checar duplicata: primeiro por ID_ClienteOrigem, depois por CPF/CNPJ
        dup_id = (existentes_orig.get(id_orig) if id_orig else None) or \
                 (existentes_cpf.get(cpf_cnpj) if cpf_cnpj else None)

        try:
            if dup_id and duplicados_opcao == 'pular':
                pulados += 1
            elif dup_id and duplicados_opcao == 'atualizar':
                c.execute("""UPDATE clientes SET ID_ClienteOrigem=?,CNPJouCPF=?,Razao=?,Fantasia=?,PessoaParaContato=?,
                    Endereco=?,Numero=?,Complemento=?,Bairro=?,Cidade=?,Estado=?,CEP=?,
                    Telefone=?,Celular=?,Email=?,TipoCliente=?,Status=?,
                    InscricaoEstadual=?,InscricaoMunicipal=?,CPFAdministrador=?,
                    ResponsavelFinanceiro=?,TelefoneFinanceiro=?,EmailFinanceiro=? WHERE ID=?""",
                    dados + (dup_id,))
                atualizados += 1
            else:
                c.execute("""INSERT INTO clientes (ID_ClienteOrigem,CNPJouCPF,Razao,Fantasia,PessoaParaContato,
                    Endereco,Numero,Complemento,Bairro,Cidade,Estado,CEP,
                    Telefone,Celular,Email,TipoCliente,Status,
                    InscricaoEstadual,InscricaoMunicipal,CPFAdministrador,
                    ResponsavelFinanceiro,TelefoneFinanceiro,EmailFinanceiro)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", dados)
                new_id = c.lastrowid
                if cpf_cnpj:  existentes_cpf[cpf_cnpj]  = new_id
                if id_orig:   existentes_orig[id_orig]   = new_id
                inseridos += 1
        except Exception as e:
            erros.append({'linha': i, 'msg': str(e)})

    conn.commit(); conn.close()
    return jsonify({'inseridos': inseridos, 'atualizados': atualizados,
                    'pulados': pulados, 'erros': erros[:50],
                    'total': inseridos + atualizados + pulados + len(erros)})

@app.route('/api/clientes/importar/template', methods=['GET'])
def importar_clientes_template():
    """Devolve planilha XLSX de modelo para preenchimento."""
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError:
        return jsonify({'error': 'openpyxl não instalado'}), 500

    import io
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Clientes'

    headers_label = [l for _, l in CLIENTES_CAMPOS]
    headers_campo = [f for f, _ in CLIENTES_CAMPOS]

    # Linha 1: labels amigáveis (negrito, fundo azul)
    for col, (campo, label) in enumerate(CLIENTES_CAMPOS, 1):
        cell = ws.cell(row=1, column=col, value=label)
        cell.font      = Font(bold=True, color='FFFFFF', size=11)
        cell.fill      = PatternFill('solid', fgColor='1a5fa8')
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = max(14, len(label)*0.9)

    # Linha 2: nomes técnicos dos campos (cinza, para referência)
    for col, campo in enumerate(headers_campo, 1):
        cell = ws.cell(row=2, column=col, value=campo)
        cell.font      = Font(italic=True, color='666666', size=9)
        cell.fill      = PatternFill('solid', fgColor='F0F0F0')
        cell.alignment = Alignment(horizontal='center')

    # Linhas de exemplo
    exemplos = [
        ['','123.456.789-00','João da Silva','','Cliente','Ativo','João da Silva','58800-000',
         'Rua das Flores','123','','Centro','Sousa','PB','joao@email.com','(83) 99999-0000',
         '','','','','','',''],
        ['001','12.345.678/0001-90','Empresa Exemplo Ltda','Exemplo LTDA','Fornecedor','Ativo',
         'Maria Silva','01310-100','Av. Paulista','1000','Sala 5','Bela Vista','São Paulo','SP',
         'contato@empresa.com','(11) 3000-0000','(11) 99999-0001','123.456.789','12.345.678/0001-90',
         '123.456.789-00','Carlos Silva','(11) 3000-0002','financeiro@empresa.com'],
    ]
    for r_idx, ex in enumerate(exemplos, 3):
        for c_idx, val in enumerate(ex[:len(CLIENTES_CAMPOS)], 1):
            ws.cell(row=r_idx, column=c_idx, value=val)

    ws.row_dimensions[1].height = 32
    ws.freeze_panes = 'A3'

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    from flask import send_file
    return send_file(buf, as_attachment=True,
                     download_name='modelo_importacao_clientes.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


# ── CONFIG EMPRESA ────────────────────────────────────────────────────────────
