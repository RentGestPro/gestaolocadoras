# -*- coding: utf-8 -*-
# ═══════════════════════════════════════════════
# RentGest Pro — routes_config
# Importado pelo app_core.py via register_routes()
# ═══════════════════════════════════════════════
from flask import request, jsonify, send_file
import sqlite3, os
from datetime import date, datetime

# Funções compartilhadas são importadas do core
# from app_core import app, get_db, fetch_close, _cfg_contas, _lancar_razao, _nome_conta

@app.route('/api/config_empresa', methods=['GET', 'PUT'])
def config_empresa():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM config_empresa LIMIT 1")
        row = c.fetchone()
        if not row:
            c.execute("INSERT INTO config_empresa (NomeEmpresa) VALUES ('')")
            conn.commit()
            c.execute("SELECT * FROM config_empresa LIMIT 1")
            row = c.fetchone()
        conn.close()
        return jsonify(dict(row) if row else {})
    # PUT — só atualiza campos presentes no payload, preserva os demais
    d = request.json or {}
    c.execute("SELECT * FROM config_empresa LIMIT 1")
    row = c.fetchone()
    row_id = row['ID'] if row else None

    all_fields = ['NomeEmpresa','CNPJ','InscricaoEstadual','Endereco','Numero','Complemento',
                  'Bairro','Cidade','Estado','CEP','Telefone','Celular','Email','Site',
                  'NomeResponsavel','CPFResponsavel','RGResponsavel','CargoResponsavel',
                  'TelResponsavel','EmailResponsavel','ApiTokenPlaca',
                  'IdContaClientesLocacao','IdContaClientesDiversos',
                  'IdContaReceitaMultaJuros','IdContaDespesaMultaJuros','IdContaTaxaServico',
                  'IdContaImobilizado','IdContaFornecCompra','IdContaFinanciamentos',
                  'IdContaDescontosReceber','IdContaDescontosObtidos','IdContaJurosFinanciamento',
                  'LogoBase64','LogoMimeType',
                  'IdCCPadraoJuros','IdCCPadraoMora','IdCCPadraoMulta','IdCCPadraoPrinc']

    # Só atualizar campos que vieram no payload — preservar os demais
    upd = {f: d[f] for f in all_fields if f in d}
    if not upd:
        conn.close()
        return jsonify({'message': 'Nenhum campo para atualizar'})

    if row_id:
        set_clause = ', '.join(f"{f}=?" for f in upd) + ", UpdatedAt=CURRENT_TIMESTAMP"
        c.execute(f"UPDATE config_empresa SET {set_clause} WHERE ID=?",
                  list(upd.values()) + [row_id])
    else:
        cols = ', '.join(upd.keys())
        ph   = ', '.join('?' for _ in upd)
        c.execute(f"INSERT INTO config_empresa ({cols}) VALUES ({ph})", list(upd.values()))
    conn.commit(); conn.close()
    return jsonify({'message': 'Configurações salvas'})



# ── CONSULTA DE PLACA ─────────────────────────────────────────────────────────

@app.route('/api/contas_contabil/importar/preview', methods=['POST'])
def importar_cc_preview():
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400
    f = request.files['file']
    try:
        headers, rows = _parse_import_file(f.stream, f.filename)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    return jsonify({
        'headers': headers,
        'preview': rows[:8],
        'total_rows': len(rows),
        'mapeamento': _auto_map_cc(headers),
        'campos_disponiveis': [{'campo': f, 'label': l} for f, l in CC_CAMPOS],
    })

@app.route('/api/contas_contabil/importar/executar', methods=['POST'])
def importar_cc_executar():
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

    try:
      conn = get_db(); c = conn.cursor()
      inseridos = atualizados = pulados = 0
      erros = []

      # pegar() definida fora do loop — acessa row via closure redefinida abaixo
      def _mk_pegar(row_ref, mapa):
          def pegar(campo):
              for col_str, db_campo in mapa.items():
                  if db_campo == campo:
                      try:
                          idx = int(col_str)
                          v = row_ref[idx] if idx < len(row_ref) else None
                          return str(v).strip() if v not in (None, '', 'None') else None
                      except (ValueError, IndexError):
                          return None
          return pegar

      for row_i, row in enumerate(rows, 1):
        try:
            pegar = _mk_pegar(row, mapeamento)
            nconta = pegar('NConta') or ''
            conta  = pegar('Conta')  or ''
            codigo = pegar('IDGrupo') or ''
            if not nconta and not conta and not codigo:
                erros.append(f'Linha {row_i}: sem N.Conta, Conta nem Código, ignorada')
                continue

            # Detect duplicate by Código (IDGrupo)
            existente = None
            if codigo:
                c.execute("SELECT ID FROM contas_contabil WHERE IDGrupo=?", (codigo,))
                existente = c.fetchone()

            if existente and duplicados_opcao == 'pular':
                pulados += 1; continue

            fields = {
                'NConta':        nconta,
                'Conta':         conta,
                'IDGrupo':       pegar('IDGrupo') or '',
                'ContaContabil': pegar('ContaContabil') or conta,
            }

            if existente and duplicados_opcao == 'atualizar':
                c.execute("UPDATE contas_contabil SET NConta=?,Conta=?,IDGrupo=?,ContaContabil=? WHERE ID=?",
                          (fields['NConta'],fields['Conta'],fields['IDGrupo'],fields['ContaContabil'],existente['ID']))
                atualizados += 1
            else:
                c.execute("INSERT INTO contas_contabil (NConta,Conta,IDGrupo,ContaContabil) VALUES (?,?,?,?)",
                          (fields['NConta'],fields['Conta'],fields['IDGrupo'],fields['ContaContabil']))
                inseridos += 1
        except Exception as e:
            erros.append(f'Linha {row_i}: {str(e)[:80]}')
      conn.commit(); conn.close()
      return jsonify({'inseridos':inseridos,'atualizados':atualizados,'pulados':pulados,
                      'erros':erros,'total':inseridos+atualizados+pulados+len(erros)})
    except Exception as _outer:
      try: conn.close()
      except: pass
      return jsonify({'error': f'Erro interno na importação do plano de contas: {str(_outer)}'}), 500

@app.route('/api/contas_contabil/importar/template', methods=['GET'])
def importar_cc_template():
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError:
        return jsonify({'error': 'openpyxl não instalado'}), 500
    import io
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Plano de Contas'
    for col, (campo, label) in enumerate(CC_CAMPOS, 1):
        cell = ws.cell(row=1, column=col, value=label)
        cell.font      = Font(bold=True, color='FFFFFF', size=11)
        cell.fill      = PatternFill('solid', fgColor='1a3d5c')
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = max(14, len(label)*0.95)
    for col, (campo, _) in enumerate(CC_CAMPOS, 1):
        cell = ws.cell(row=2, column=col, value=campo)
        cell.font      = Font(italic=True, color='666666', size=9)
        cell.fill      = PatternFill('solid', fgColor='F0F0F0')
        cell.alignment = Alignment(horizontal='center')
    exemplos = [
        ['1.1.1.001','Receita de Aluguel de Veículos','1','Receita de Aluguel de Veículos'],
        ['1.1.1.002','Receita de Proteção Veicular','1','Receita de Proteção Veicular'],
        ['2.1.1.001','Despesa com Combustível','2','Despesa com Combustível'],
        ['2.1.2.001','Despesa com Manutenção','2','Despesa com Manutenção'],
    ]
    for r_idx, ex in enumerate(exemplos, 3):
        for c_idx, val in enumerate(ex[:len(CC_CAMPOS)], 1):
            ws.cell(row=r_idx, column=c_idx, value=val)
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = 'A3'
    buf = io.BytesIO()
    wb.save(buf); buf.seek(0)
    from flask import send_file
    return send_file(buf, as_attachment=True,
                     download_name='modelo_plano_contas.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

# ── MODELOS DE CONTRATO ───────────────────────────────────────────────────────

@app.route('/api/modelos_contrato', methods=['GET', 'POST'])
def modelos_contrato():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        tipo = request.args.get('tipo', '')
        rows = _mc_list(get_db(), tipo)
        conn.close()
        return jsonify(rows)
    d = request.json
    c.execute("""INSERT INTO modelos_contrato (Nome, TipoAluguel, ID_PlanoAluguel, ID_PlanoProtecao, Conteudo, Ativo)
                 VALUES (?,?,?,?,?,1)""",
              (d['Nome'], d.get('TipoAluguel','Todos'),
               d.get('ID_PlanoAluguel') or None, d.get('ID_PlanoProtecao') or None,
               d.get('Conteudo','')))
    conn.commit()
    new_id = c.lastrowid
    conn.close()
    return jsonify({'id': new_id, 'message': 'Modelo criado'})

def _mc_list(conn, tipo=''):
    c = conn.cursor()
    sql = """SELECT mc.*, pa.Nome PlanoAluguelNome, pp.Nome PlanoProtecaoNome
             FROM modelos_contrato mc
             LEFT JOIN planos_aluguel pa ON mc.ID_PlanoAluguel=pa.ID
             LEFT JOIN planos_protecao pp ON mc.ID_PlanoProtecao=pp.ID
             WHERE 1=1"""
    params = []
    if tipo and tipo != 'Todos':
        sql += " AND (mc.TipoAluguel=? OR mc.TipoAluguel='Todos')"; params.append(tipo)
    sql += " ORDER BY mc.Nome"
    c.execute(sql, params)
    rows = fetch_close(c, conn)
    return rows


@app.route('/api/modelos_contrato/<int:id>', methods=['GET', 'PUT', 'DELETE'])
def modelo_contrato(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM modelos_contrato WHERE ID=?", (id,))
        row = c.fetchone(); conn.close()
        return jsonify(dict(row) if row else {})
    if request.method == 'DELETE':
        c.execute("DELETE FROM modelos_contrato WHERE ID=?", (id,))
        conn.commit(); conn.close()
        return jsonify({'message': 'Modelo excluído'})
    # PUT
    d = request.json
    c.execute("""UPDATE modelos_contrato SET Nome=?, TipoAluguel=?, ID_PlanoAluguel=?,
                 ID_PlanoProtecao=?, Conteudo=?, Ativo=?, UpdatedAt=CURRENT_TIMESTAMP
                 WHERE ID=?""",
              (d['Nome'], d.get('TipoAluguel','Todos'),
               d.get('ID_PlanoAluguel') or None, d.get('ID_PlanoProtecao') or None,
               d.get('Conteudo',''), int(d.get('Ativo',1)), id))
    conn.commit(); conn.close()
    return jsonify({'message': 'Modelo atualizado'})


@app.route('/api/modelos_contrato/importar_docx', methods=['POST'])
def importar_docx_modelo():
    """Converte um .docx em HTML preservando formatação e retorna o conteúdo."""
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400
    f = request.files['file']
    if not f.filename.lower().endswith('.docx'):
        return jsonify({'error': 'Apenas arquivos .docx são suportados'}), 400

    try:
        from docx import Document as _Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError:
        return jsonify({'error': 'Dependência python-docx não instalada. Execute: pip install python-docx'}), 500
    try:
        import io as _io

        doc = _Document(_io.BytesIO(f.read()))

        ALIGN_MAP = {
            WD_ALIGN_PARAGRAPH.CENTER:    'center',
            WD_ALIGN_PARAGRAPH.RIGHT:     'right',
            WD_ALIGN_PARAGRAPH.JUSTIFY:   'justify',
            WD_ALIGN_PARAGRAPH.LEFT:      'left',
        }

        def escape(s):
            return s.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')

        def run_html(run):
            """Convert a single run to HTML span, preserving bold/italic/underline."""
            txt = escape(run.text)
            if not txt:
                return ''
            styles = []
            if run.bold:
                txt = f'<strong>{txt}</strong>'
            if run.italic:
                txt = f'<em>{txt}</em>'
            if run.underline:
                txt = f'<u>{txt}</u>'
            if run.font.size:
                pt = run.font.size.pt
                if pt <= 9:   styles.append('font-size:10px')
                elif pt <= 11: styles.append('font-size:12px')
                elif pt <= 13: styles.append('font-size:14px')
                elif pt <= 16: styles.append('font-size:16px')
                else:          styles.append('font-size:18px')
            if run.font.color and run.font.color.type and run.font.color.rgb:
                styles.append(f'color:#{run.font.color.rgb}')
            if styles:
                return f'<span style="{";".join(styles)}">{txt}</span>'
            return txt

        def para_html(para):
            """Convert a paragraph to an HTML block."""
            if not para.text.strip() and not any(r.text for r in para.runs):
                return '<p style="margin:0;line-height:1">&nbsp;</p>'

            align = ALIGN_MAP.get(para.alignment, 'left')
            style = f'margin:4px 0;line-height:1.75;text-align:{align};'

            # Heading detection via style name
            sname = (para.style.name or '').lower()
            if 'heading 1' in sname:
                return f'<h2 style="{style}font-family:sans-serif;font-size:15px;font-weight:700">{"".join(run_html(r) for r in para.runs)}</h2>'
            if 'heading 2' in sname or 'heading 3' in sname:
                return f'<h3 style="{style}font-family:sans-serif;font-size:13px;font-weight:700">{"".join(run_html(r) for r in para.runs)}</h3>'

            # Check if paragraph itself is bold/center (common for contract titles)
            inner = ''.join(run_html(r) for r in para.runs) or escape(para.text)
            if all(r.bold for r in para.runs if r.text):
                return f'<p style="{style}font-weight:700">{inner}</p>'

            return f'<p style="{style}">{inner}</p>'

        def table_html(table):
            rows_html = ''
            for row in table.rows:
                cells_html = ''.join(
                    f'<td style="border:1px solid #ccc;padding:5px 8px;vertical-align:top">'
                    + ''.join(para_html(p) for p in cell.paragraphs)
                    + '</td>'
                    for cell in row.cells
                )
                rows_html += f'<tr>{cells_html}</tr>'
            return f'<table style="border-collapse:collapse;width:100%;margin:8px 0">{rows_html}</table>'

        html_parts = []
        # Iterate body elements in order (paragraphs + tables)
        from docx.oxml.ns import qn as _qn
        body = doc.element.body
        for child in body:
            tag = child.tag.split('}')[-1]
            if tag == 'p':
                # Find matching paragraph object
                for p in doc.paragraphs:
                    if p._element is child:
                        html_parts.append(para_html(p))
                        break
            elif tag == 'tbl':
                for t in doc.tables:
                    if t._element is child:
                        html_parts.append(table_html(t))
                        break

        html_content = '\n'.join(html_parts)
        # Count how many {{VARIAVEL}} tokens are already in the doc
        import re as _re
        vars_found = _re.findall(r'\{\{[A-Z_0-9]+\}\}', html_content)

        return jsonify({
            'html':       html_content,
            'paragrafos': len(doc.paragraphs),
            'tabelas':    len(doc.tables),
            'variaveis':  list(set(vars_found)),
            'message':    f'Documento convertido: {len(doc.paragraphs)} parágrafos, {len(doc.tables)} tabela(s)'
        })

    except Exception as e:
        return jsonify({'error': f'Erro ao processar .docx: {str(e)}'}), 500


@app.route('/api/modelos_contrato/<int:id>/gerar', methods=['POST'])
def gerar_contrato_modelo(id):
    import re as _re
    import traceback as _tb
    try:
        return _gerar_contrato_modelo_impl(id)
    except Exception as _e:
        return jsonify({'error': f'Erro interno: {str(_e)}', 'traceback': _tb.format_exc()}), 500

def _gerar_contrato_modelo_impl(id):
    import re as _re
    conn = get_db(); c = conn.cursor()
    d = request.json or {}
    contrato_id = d.get('contrato_id')

    # Modelo
    c.execute("SELECT * FROM modelos_contrato WHERE ID=?", (id,))
    row = c.fetchone()
    if not row:
        conn.close(); return jsonify({'error': 'Modelo não encontrado'}), 404
    modelo = dict(row)

    # Empresa
    c.execute("SELECT * FROM config_empresa LIMIT 1")
    r = c.fetchone()
    empresa = dict(r) if r else {}

    # Contrato de aluguel
    ca = {}
    veiculos = []
    if contrato_id:
        c.execute("""SELECT ca.*, cl.Razao NomeCliente, cl.CNPJouCPF,
                     cl.Endereco EndCliente, cl.Numero NumCliente, cl.Bairro,
                     cl.Cidade, cl.Estado, cl.CEP,
                     cl.Telefone TelCliente, cl.Celular CelCliente, cl.Email EmailCliente,
                     pa.Nome PlanoAluguelNome, pa.FranquiaKm PlanoFranquiaKm,
                     pa.VlrKmExcedente PlanoKmExcedente,
                     pp.Nome PlanoProtecaoNome
                     FROM contratos_aluguel ca
                     LEFT JOIN clientes cl ON ca.ID_Cliente=cl.ID
                     LEFT JOIN planos_aluguel pa ON ca.ID_PlanoAluguel=pa.ID
                     LEFT JOIN planos_protecao pp ON ca.ID_PlanoProtecao=pp.ID
                     WHERE ca.ID=?""", (contrato_id,))
        row2 = c.fetchone()
        ca = dict(row2) if row2 else {}
        c.execute("""SELECT v.Placa, v.Marca, v.Modelo, v.Cor, v.Chassis, v.AnoModelo, v.Renavan
                     FROM contrato_aluguel_veiculos cav
                     JOIN veiculos v ON cav.ID_Veiculo=v.ID
                     WHERE cav.ID_Contrato=?""", (contrato_id,))
        veiculos = [dict(r) for r in c.fetchall()]
    conn.close()

    # Helpers
    def br(v): return f"{float(v or 0):,.2f}".replace(',','X').replace('.',',').replace('X','.')
    def km(v): return str(int(float(v or 0)))
    meses_pt = ['janeiro','fevereiro','março','abril','maio','junho',
                'julho','agosto','setembro','outubro','novembro','dezembro']
    hoje = date.today()

    placas   = ' / '.join(v.get('Placa')  or '' for v in veiculos)
    marcas   = ' / '.join(v.get('Marca')  or '' for v in veiculos)
    modelos_v= ' / '.join(v.get('Modelo') or '' for v in veiculos)
    cores    = ' / '.join(v.get('Cor')    or '' for v in veiculos)
    chassis  = ' / '.join(v.get('Chassis')or '' for v in veiculos)
    anos     = ' / '.join(str(v.get('AnoModelo') or '') for v in veiculos)
    renavans = ' / '.join(v.get('Renavan') or '' for v in veiculos)

    end_cli  = ((ca.get('EndCliente','') or '') + (', ' + ca.get('NumCliente','') if ca.get('NumCliente') else '')).strip(', ')
    cid_uf   = (ca.get('Cidade','') or '') + ('/' + ca.get('Estado','') if ca.get('Estado') else '')
    end_emp  = ((empresa.get('Endereco','') or '') + (', ' + empresa.get('Numero','') if empresa.get('Numero') else '')).strip(', ')

    vars_map = {
        '{{EMPRESA_NOME}}':       empresa.get('NomeEmpresa') or '',
        '{{EMPRESA_CNPJ}}':       empresa.get('CNPJ') or '',
        '{{EMPRESA_IE}}':         empresa.get('InscricaoEstadual') or '',
        '{{EMPRESA_ENDERECO}}':   end_emp,
        '{{EMPRESA_BAIRRO}}':     empresa.get('Bairro') or '',
        '{{EMPRESA_CIDADE}}':     empresa.get('Cidade') or '',
        '{{EMPRESA_ESTADO}}':     empresa.get('Estado') or '',
        '{{EMPRESA_CEP}}':        empresa.get('CEP') or '',
        '{{EMPRESA_TELEFONE}}':   empresa.get('Telefone') or '',
        '{{EMPRESA_CELULAR}}':    empresa.get('Celular') or '',
        '{{EMPRESA_EMAIL}}':      empresa.get('Email') or '',
        '{{EMPRESA_SITE}}':       empresa.get('Site') or '',
        '{{LOCATARIO_NOME}}':     ca.get('NomeCliente') or '',
        '{{LOCATARIO_CPF_CNPJ}}': ca.get('CNPJouCPF') or '',
        '{{LOCATARIO_ENDERECO}}': end_cli,
        '{{LOCATARIO_BAIRRO}}':   ca.get('Bairro') or '',
        '{{LOCATARIO_CIDADE}}':   ca.get('Cidade') or '',
        '{{LOCATARIO_ESTADO}}':   ca.get('Estado') or '',
        '{{LOCATARIO_CIDADE_UF}}':cid_uf,
        '{{LOCATARIO_CEP}}':      ca.get('CEP') or '',
        '{{LOCATARIO_TELEFONE}}': ca.get('CelCliente') or ca.get('TelCliente') or '',
        '{{LOCATARIO_EMAIL}}':    ca.get('EmailCliente') or '',
        '{{VEICULO_PLACA}}':      placas,
        '{{VEICULO_MARCA}}':      marcas,
        '{{VEICULO_MODELO}}':     modelos_v,
        '{{VEICULO_COR}}':        cores,
        '{{VEICULO_CHASSIS}}':    chassis,
        '{{VEICULO_ANO}}':        anos,
        '{{VEICULO_RENAVAN}}':    renavans,
        '{{CONTRATO_NUMERO}}':    ca.get('NContratoAluguel') or '',
        '{{CONTRATO_DATA_INICIO}}':fmtD_py(ca.get('DataInicio') or ''),
        '{{CONTRATO_DATA_FIM}}':   fmtD_py(ca.get('Vencimento') or ''),
        '{{CONTRATO_TIPO}}':       ca.get('TipoAluguel') or '',
        '{{CONTRATO_VALOR}}':      br(ca.get('VlrPeriodo') or 0),
        '{{CONTRATO_QTD_PERIODOS}}':str(ca.get('QtdePeriodos') or 1),
        '{{CONTRATO_KM_ENTREGA}}': km(ca.get('KmEntrega') or 0),
        '{{CONTRATO_FRANQUIA_KM}}':km(ca.get('FranquiaKm') or 0),
        '{{CONTRATO_KM_EXCEDENTE}}':br(ca.get('VlrKmExcedente') or 0),
        '{{CONTRATO_OBSERVACAO}}': ca.get('Observacao') or '',
        '{{PLANO_NOME}}':          ca.get('PlanoAluguelNome') or '',
        '{{PLANO_FRANQUIA_KM}}':   km(ca.get('PlanoFranquiaKm') or 0),
        '{{PLANO_KM_EXCEDENTE}}':  br(ca.get('PlanoKmExcedente') or 0),
        '{{PROTECAO_NOME}}':       ca.get('PlanoProtecaoNome') or '',
        '{{DATA_HOJE}}':           hoje.strftime('%d/%m/%Y'),
        '{{DATA_HOJE_DIA}}':       str(hoje.day),
        '{{DATA_HOJE_MES_EXTENSO}}': meses_pt[hoje.month-1],
        '{{DATA_HOJE_ANO}}':       str(hoje.year),
        '{{DATA_HOJE_EXTENSO}}':   f"{hoje.day} de {meses_pt[hoje.month-1]} de {hoje.year}",
        # Responsável/Administrador da empresa
        '{{EMPRESA_RESPONSAVEL}}':       empresa.get('NomeResponsavel') or '',
        '{{EMPRESA_RESPONSAVEL_CPF}}':   empresa.get('CPFResponsavel') or '',
        '{{EMPRESA_RESPONSAVEL_RG}}':    empresa.get('RGResponsavel') or '',
        '{{EMPRESA_RESPONSAVEL_CARGO}}': empresa.get('CargoResponsavel') or '',
        '{{EMPRESA_RESPONSAVEL_TEL}}':   empresa.get('TelResponsavel') or '',
        '{{EMPRESA_RESPONSAVEL_EMAIL}}': empresa.get('EmailResponsavel') or '',
        '{{EMPRESA_NUMERO}}':            empresa.get('Numero') or '',
        '{{EMPRESA_COMPLEMENTO}}':       empresa.get('Complemento') or '',
        '{{EMPRESA_BAIRRO}}':            empresa.get('Bairro') or '',
        # CNH do locatário
        '{{LOCATARIO_CNH}}':             ca.get('CNH') or '',
        '{{LOCATARIO_CNH_CATEGORIA}}':   ca.get('CNHCategoria') or '',
        '{{LOCATARIO_CNH_VENCIMENTO}}':  fmtD_py(ca.get('CNHVencimento') or ''),
        '{{LOCATARIO_RG}}':              ca.get('RG') or '',
        '{{LOCATARIO_NUMERO}}':          ca.get('NumCliente') or ca.get('Numero') or '',
        '{{LOCATARIO_COMPLEMENTO}}':     ca.get('Complemento') or '',
        # Composição de valor (novos campos)
        '{{CONTRATO_VLR_PLANO}}':        br(ca.get('VlrPlanoAluguel', 0)),
        '{{CONTRATO_VLR_PROTECAO}}':     br(ca.get('VlrProtecao', 0)),
        '{{CONTRATO_TAXA_SERVICO_PCT}}':  str(ca.get('TaxaServicoPct', 0) or 0),
        '{{CONTRATO_VLR_TAXA_SERVICO}}':  br(ca.get('VlrTaxaServico', 0)),
        # Datas de entrega e devolução
        '{{CONTRATO_DT_ENTREGA}}':       (ca.get('DtHrEntrega') or '')[:16].replace('T',' '),
        '{{CONTRATO_DT_DEVOLUCAO_PREV}}': (ca.get('DtHrDevolucaoPrev') or '')[:16].replace('T',' '),
        '{{CONTRATO_DT_DEVOLUCAO_REAL}}': (ca.get('DtHrDevolucaoReal') or '')[:16].replace('T',' '),
        # Bloco de assinatura pronto
        '{{ASSINATURA_LOCATARIO}}':      f"\n\n_________________________________\n{ca.get('NomeCliente','LOCATÁRIO')}\nCPF/CNPJ: {ca.get('CNPJouCPF','')}\n\n_________________________________\n{empresa.get('NomeEmpresa','LOCADORA')}\nCNPJ: {empresa.get('CNPJ','')}\n",
    }

    conteudo = modelo['Conteudo']
    subs = 0
    for var, val in vars_map.items():
        if var in conteudo:
            conteudo = conteudo.replace(var, val or '')
            subs += 1

    remaining = _re.findall(r'\{\{[A-Z_0-9]+\}\}', conteudo)

    return jsonify({
        'conteudo':           conteudo,
        'substituicoes':      subs,
        'variaveis_pendentes': remaining,
        'logo_base64':        empresa.get('LogoBase64',''),
        'logo_mime':          empresa.get('LogoMimeType','image/png'),
        'empresa': {
            'nome':     empresa.get('NomeEmpresa',''),
            'cnpj':     empresa.get('CNPJ',''),
            'endereco': end_emp,
            'cidade':   empresa.get('Cidade',''),
            'estado':   empresa.get('Estado',''),
            'telefone': empresa.get('Telefone',''),
            'email':    empresa.get('Email',''),
        }
    })


def fmtD_py(s):
    if not s: return ''
    try:
        parts = s.split('-')
        if len(parts) == 3:
            return f"{parts[2]}/{parts[1]}/{parts[0]}"
    except: pass
    return s


# ── ANEXOS DE CONTRATOS DE FINANCIAMENTO ─────────────────────────────────────
import uuid as _uuid
