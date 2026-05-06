# -*- coding: utf-8 -*-
# ═══════════════════════════════════════════════
# RentGest Pro — app_core.py
# Núcleo: init_db, helpers, dashboard, e registro de rotas
# ═══════════════════════════════════════════════
#!/usr/bin/env python3
"""RentGest Pro — Backend completo com todos os módulos do PowerApps original"""
from flask import Flask, jsonify, request, send_from_directory, send_file
import sqlite3, json, os
import io, re, tempfile
import urllib.request, urllib.error
from datetime import datetime, date, timedelta
import random

app = Flask(__name__, static_folder='static')

@app.route('/favicon.ico')
def favicon():
    # Retorna 204 No Content para o favicon — evita 404/500 no console do browser
    return '', 204

@app.errorhandler(500)
def handle_500(e):
    import traceback
    return __import__('flask').jsonify({
        'error': f'Erro interno do servidor: {str(e)}',
        'detail': traceback.format_exc()[-500:]
    }), 500

@app.errorhandler(Exception)
def handle_exception(e):
    # Não intercepta erros HTTP normais (404, 405, etc.) — só exceções inesperadas
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        return e  # deixa o Flask tratar normalmente
    import traceback
    return __import__('flask').jsonify({
        'error': f'Erro inesperado: {str(e)}'
    }), 500

@app.after_request
def add_no_cache(response):
    if request.path == '/' or request.path.endswith('.html') or request.path.endswith('.js'):
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
    return response

DB_PATH       = os.path.join(os.path.dirname(__file__), 'rentgest.db')

def parse_br_date(v):
    """Converte string de data para YYYY-MM-DD.
    Aceita DD/MM/AAAA, AAAA-MM-DD, AAAA/MM/DD e serial Excel.
    """
    if v is None: return ''
    try:
        n = float(str(v).strip())
        if 1000 < n < 100000:
            from datetime import date as _date2, timedelta as _td2
            return (_date2(1899,12,30) + _td2(days=int(n))).isoformat()
    except Exception: pass
    s = str(v).strip()
    if not s: return ''
    import re as _re2
    m = _re2.match(r'^(\d{4})[-/](\d{1,2})[-/](\d{1,2})', s)
    if m:
        try:
            from datetime import date as _date2
            return _date2(int(m.group(1)),int(m.group(2)),int(m.group(3))).isoformat()
        except Exception: return ''
    m = _re2.match(r'^(\d{1,2})[-/](\d{1,2})[-/](\d{4})', s)
    if m:
        try:
            from datetime import date as _date2
            return _date2(int(m.group(3)),int(m.group(2)),int(m.group(1))).isoformat()
        except Exception: return ''
    return ''

def parse_br_float(v):
    """Converte string numérica para float aceitando formato BR (41.309,33) e americano (41309.33)."""
    if v is None: return 0.0
    s = str(v).strip().replace('R$','').replace('$','').replace(' ','').replace('\xa0','')
    if not s or s in ('-','+'): return 0.0
    try:
        tem_ponto   = '.' in s
        tem_virgula = ',' in s
        if tem_virgula and tem_ponto:
            if s.rindex(',') > s.rindex('.'):  # BR: 41.309,33
                s = s.replace('.','').replace(',','.')
            else:                               # USA: 41,309.33
                s = s.replace(',','')
        elif tem_virgula and not tem_ponto:
            partes = s.split(',')
            if len(partes) == 2 and len(partes[1]) <= 2:
                s = s.replace(',','.')          # BR decimal: 309,33
            else:
                s = s.replace(',','')           # milhar: 41,309
        elif tem_ponto and not tem_virgula:
            partes = s.split('.')
            if len(partes) == 2 and len(partes[1]) == 3 and len(partes[0]) > 0:
                s = s.replace('.','')           # BR milhar: 41.309
        return float(s)
    except:
        return 0.0
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads', 'financiamentos')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn

def init_db():
    conn = get_db(); c = conn.cursor()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS clientes (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        CNPJouCPF TEXT, Razao TEXT NOT NULL, Fantasia TEXT,
        PessoaParaContato TEXT, Endereco TEXT, Bairro TEXT,
        Cidade TEXT, Estado TEXT, Telefone TEXT, Celular TEXT,
        Email TEXT, TipoCliente TEXT DEFAULT 'Cliente',
        Status TEXT DEFAULT 'Ativo', DataCadastro TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS veiculos (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Placa TEXT, Descricao TEXT, Modelo TEXT, Marca TEXT,
        TipoVeiculo TEXT, AnoFab INTEGER, AnoModelo INTEGER,
        Chassis TEXT, Cor TEXT, Renavan TEXT, Combustivel TEXT,
        CapCargaTon REAL, NF TEXT, DataFaturamento TEXT, DataChegada TEXT,
        Valor REAL DEFAULT 0, CodgoFIPE TEXT,
        Status TEXT DEFAULT 'Disponivel', IdClienteLocacao INTEGER, Anexos TEXT,
        CategoriaFIPE TEXT DEFAULT '', CondicaoPagamento TEXT DEFAULT '',
        NumeroParcelas INTEGER DEFAULT 1, DataPrimeiraParcela TEXT,
        FornecedorCNPJ TEXT DEFAULT '', FornecedorRazao TEXT DEFAULT '',
        Segmento TEXT DEFAULT '', SegmentoID INTEGER, CapCaixas INTEGER DEFAULT 0,
        FOREIGN KEY (IdClienteLocacao) REFERENCES clientes(ID)
    );
    CREATE TABLE IF NOT EXISTS implementos (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Descricao TEXT, AnoFab INTEGER, Fabricante TEXT,
        TipoCarroceria TEXT, Paletes INTEGER, Valor REAL DEFAULT 0,
        NF TEXT, DataFaturamento TEXT, ID_Veiculo INTEGER,
        ChassiVeiculo TEXT, NContratoFinanciamento TEXT,
        Tara REAL, PBT REAL, Lotacao INTEGER, Anexos TEXT,
        FOREIGN KEY (ID_Veiculo) REFERENCES veiculos(ID)
    );
    CREATE TABLE IF NOT EXISTS contas_contabil (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        IDGrupo TEXT, ContaContabil TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS segmentos (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Nome TEXT NOT NULL UNIQUE,
        Descricao TEXT DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS portadores (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Portador TEXT NOT NULL, TipoPortador TEXT,
        Banco TEXT, NBanco TEXT, Agencia TEXT, NConta TEXT,
        SaldoAtual REAL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS contratos_financiamento (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        NProposta TEXT, NContrato TEXT, Banco TEXT,
        DataOperacao TEXT, TipoFinanciamento TEXT,
        CarenciaMeses INTEGER DEFAULT 0, AmortizacaoMeses INTEGER,
        Data1Parcela TEXT, DataUltimaParcela TEXT,
        JurosEfetivos REAL DEFAULT 0, RemuneracaoCredor REAL DEFAULT 0,
        RemuneracaoBNDES REAL DEFAULT 0, IOF REAL DEFAULT 0,
        Indexador TEXT, Valor REAL DEFAULT 0,
        QtdeItensFin INTEGER DEFAULT 1, Anexos TEXT, Observacao TEXT,
        Status TEXT DEFAULT 'Ativo'
    );
    CREATE TABLE IF NOT EXISTS financiamentos (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Id_Veiculo INTEGER, Id_Implemento INTEGER,
        Id_Contrato INTEGER NOT NULL,
        AmortizacaoMeses INTEGER, ValorTotal REAL DEFAULT 0,
        VlrParcela REAL DEFAULT 0, DataVencimento TEXT, Obs TEXT,
        FOREIGN KEY (Id_Contrato) REFERENCES contratos_financiamento(ID),
        FOREIGN KEY (Id_Veiculo) REFERENCES veiculos(ID)
    );
    CREATE TABLE IF NOT EXISTS parcelas_financiamento (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        IDContrato INTEGER NOT NULL, ID_Copia INTEGER,
        ID_Veiculo INTEGER, TipoParcela TEXT DEFAULT 'Principal',
        Parcela INTEGER, Vencimento TEXT,
        VlrPrincipal REAL DEFAULT 0, Juros REAL DEFAULT 0,
        MultasJurosAtraso REAL DEFAULT 0, IOFAtraso REAL DEFAULT 0,
        TotalParcela REAL DEFAULT 0, Situacao TEXT DEFAULT 'Aberta',
        Pagamento TEXT, IdPortador INTEGER, Anexos TEXT,
        TipoBem TEXT, IDdoVI INTEGER,
        FOREIGN KEY (IDContrato) REFERENCES contratos_financiamento(ID),
        FOREIGN KEY (ID_Veiculo) REFERENCES veiculos(ID)
    );
    CREATE TABLE IF NOT EXISTS contratos_aluguel (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        NContratoAluguel TEXT, ID_Cliente INTEGER NOT NULL,
        DataInicio TEXT, Vencimento TEXT,
        VlrMensal REAL DEFAULT 0, QtdMeses INTEGER DEFAULT 12,
        QtdeVeiculos INTEGER DEFAULT 1,
        Status TEXT DEFAULT 'Ativo', Anexos TEXT,
        FOREIGN KEY (ID_Cliente) REFERENCES clientes(ID)
    );
    CREATE TABLE IF NOT EXISTS contrato_aluguel_veiculos (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        ID_Contrato INTEGER NOT NULL,
        ID_Veiculo INTEGER NOT NULL,
        FOREIGN KEY (ID_Contrato) REFERENCES contratos_aluguel(ID),
        FOREIGN KEY (ID_Veiculo) REFERENCES veiculos(ID)
    );
    CREATE TABLE IF NOT EXISTS aluguel_receber (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        ID_Cliente INTEGER, ID_Veiculo INTEGER,
        IdContrato INTEGER, Parcela INTEGER,
        Vencimento TEXT, Valor REAL DEFAULT 0,
        VlrRecebido REAL DEFAULT 0, VlrPendente REAL DEFAULT 0,
        Juros REAL DEFAULT 0, Status TEXT DEFAULT 'Aberto',
        Recebimento TEXT, IdPortador INTEGER,
        NLancamento TEXT, Anexos TEXT,
        FOREIGN KEY (ID_Cliente) REFERENCES clientes(ID),
        FOREIGN KEY (ID_Veiculo) REFERENCES veiculos(ID)
    );
    CREATE TABLE IF NOT EXISTS mov_caixa_banco (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        NLancamento TEXT, DataMovimento TEXT,
        Valor REAL DEFAULT 0, IdPortador INTEGER,
        FormaDePgto TEXT, IdVeiculo INTEGER,
        IdCouF INTEGER, Descricao TEXT,
        IdContaContabil INTEGER, Observacao TEXT,
        IdUsuario TEXT, Origem TEXT,
        Tipo TEXT DEFAULT 'Receita',
        FOREIGN KEY (IdPortador) REFERENCES portadores(ID)
    );
    CREATE TABLE IF NOT EXISTS livro_razao (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        IdMovCaixa   INTEGER,          -- FK para mov_caixa_banco
        Data         TEXT NOT NULL,
        DC           TEXT NOT NULL,    -- 'D' Débito | 'C' Crédito
        IdContaContabil INTEGER,       -- FK para contas_contabil
        ContaContabil TEXT,            -- nome snapshot no momento do lançamento
        Valor        REAL DEFAULT 0,
        SubTipo      TEXT,             -- Principal|Juros|JurosMora|MultaMora|Plano|Protecao|TaxaServico|Receita|Despesa
        Historico    TEXT,             -- descrição narrativa
        Origem       TEXT,             -- Financiamento|Aluguel|ContasPagar|ContasReceber|Manual
        IdOrigem     INTEGER,          -- ID da tabela de origem (parcela, aluguel_receber, etc.)
        IdVeiculo    INTEGER,
        IdCliente    INTEGER,
        IdContrato   INTEGER,
        NContratoAluguel TEXT,
        NLancamento  TEXT,             -- mesmo NLancamento do mov_caixa_banco pai
        CreatedAt    TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS rentacar_config (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        VlrLavagem       REAL DEFAULT 0,
        TaxaServicoPct   REAL DEFAULT 0,
        Ativo            INTEGER DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS rentacar_avaria_padrao (
        ID       INTEGER PRIMARY KEY AUTOINCREMENT,
        Descricao TEXT NOT NULL,
        VlrPadrao REAL DEFAULT 0,
        Ativo     INTEGER DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS devolucao_avarias (
        ID              INTEGER PRIMARY KEY AUTOINCREMENT,
        ID_ContratoVei  INTEGER,
        Descricao       TEXT NOT NULL,
        VlrUnitario     REAL DEFAULT 0,
        Qtd             INTEGER DEFAULT 1,
        VlrTotal        REAL DEFAULT 0,
        Obs             TEXT DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS fipe_catalogo (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        CodFipe TEXT NOT NULL,
        TipoVeiculo TEXT,
        CategoriaFIPE TEXT,
        Marca TEXT,
        Modelo TEXT,
        AnoModelo INTEGER,
        Combustivel TEXT,
        ValorFIPE TEXT,
        MesReferencia TEXT,
        DataConsulta TEXT,
        Ativo INTEGER DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS contas_pagar (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Descricao TEXT NOT NULL,
        ID_Veiculo INTEGER, ID_Cliente INTEGER,
        Parcela INTEGER DEFAULT 1, TotalParcelas INTEGER DEFAULT 1,
        Vencimento TEXT, Valor REAL DEFAULT 0,
        VlrPrincipal REAL DEFAULT 0,
        VlrJuros REAL DEFAULT 0,
        VlrJurosPago REAL DEFAULT 0,
        IDParcelaFin INTEGER,
        IDContrato INTEGER,
        Situacao TEXT DEFAULT 'Aberta',
        Pagamento TEXT, ValorPago REAL DEFAULT 0,
        IdPortador INTEGER,
        Origem TEXT DEFAULT 'Veiculo', Observacao TEXT,
        FOREIGN KEY (ID_Veiculo) REFERENCES veiculos(ID)
    );
    CREATE TABLE IF NOT EXISTS contas_receber (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Descricao TEXT NOT NULL,
        ID_Veiculo INTEGER, ID_Cliente INTEGER,
        Parcela INTEGER DEFAULT 1, TotalParcelas INTEGER DEFAULT 1,
        Vencimento TEXT, Valor REAL DEFAULT 0,
        VlrRecebido REAL DEFAULT 0, VlrPendente REAL DEFAULT 0,
        Status TEXT DEFAULT 'Aberto',
        Recebimento TEXT, IdPortador INTEGER,
        Origem TEXT DEFAULT 'Veiculo', Observacao TEXT,
        FOREIGN KEY (ID_Veiculo) REFERENCES veiculos(ID),
        FOREIGN KEY (ID_Cliente) REFERENCES clientes(ID)
    );
    CREATE TABLE IF NOT EXISTS doc_tipos (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Nome TEXT NOT NULL UNIQUE,
        Descricao TEXT DEFAULT '',
        TiposCliente TEXT DEFAULT 'Cliente,Fornecedor',
        Obrigatorio INTEGER DEFAULT 1,
        Ativo INTEGER DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS cliente_docs (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        ID_Cliente INTEGER NOT NULL,
        ID_DocTipo INTEGER NOT NULL,
        NomeArquivo TEXT,
        MimeType TEXT,
        Tamanho INTEGER DEFAULT 0,
        Dados TEXT,
        Observacao TEXT DEFAULT '',
        DataAnexo TEXT DEFAULT CURRENT_TIMESTAMP,
        AnexadoPor TEXT DEFAULT '',
        FOREIGN KEY (ID_Cliente) REFERENCES clientes(ID),
        FOREIGN KEY (ID_DocTipo) REFERENCES doc_tipos(ID)
    );
    CREATE TABLE IF NOT EXISTS grupos_veiculo (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Nome TEXT NOT NULL UNIQUE,
        Descricao TEXT DEFAULT '',
        Cor TEXT DEFAULT '#00d994',
        Ativo INTEGER DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS planos_aluguel (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Nome TEXT NOT NULL,
        TipoAluguel TEXT DEFAULT 'Mensal',
        GrupoVeiculo TEXT DEFAULT '',
        Descricao TEXT DEFAULT '',
        VlrBase REAL DEFAULT 0,
        FranquiaKm REAL DEFAULT 0,
        VlrKmExcedente REAL DEFAULT 0,
        Ativo INTEGER DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS planos_protecao (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Nome TEXT NOT NULL,
        GrupoVeiculo TEXT DEFAULT 'Todos',
        VlrDiaria REAL DEFAULT 0,
        Cor TEXT DEFAULT '#00d994',
        Destaque INTEGER DEFAULT 0,
        Ativo INTEGER DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS protecao_itens (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        ID_Plano INTEGER NOT NULL,
        Descricao TEXT NOT NULL,
        Incluido INTEGER DEFAULT 1,
        Limite TEXT DEFAULT '',
        Destaque INTEGER DEFAULT 0,
        FOREIGN KEY (ID_Plano) REFERENCES planos_protecao(ID)
    );
    CREATE TABLE IF NOT EXISTS config_empresa (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        NomeEmpresa TEXT DEFAULT '',
        CNPJ TEXT DEFAULT '',
        InscricaoEstadual TEXT DEFAULT '',
        Endereco TEXT DEFAULT '',
        Numero TEXT DEFAULT '',
        Complemento TEXT DEFAULT '',
        Bairro TEXT DEFAULT '',
        Cidade TEXT DEFAULT '',
        Estado TEXT DEFAULT '',
        CEP TEXT DEFAULT '',
        Telefone TEXT DEFAULT '',
        Celular TEXT DEFAULT '',
        Email TEXT DEFAULT '',
        Site TEXT DEFAULT '',
        LogoBase64 TEXT DEFAULT '',
        LogoMimeType TEXT DEFAULT 'image/png',
        UpdatedAt TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS modelos_contrato (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Nome TEXT NOT NULL,
        TipoAluguel TEXT DEFAULT 'Todos',
        ID_PlanoAluguel INTEGER,
        ID_PlanoProtecao INTEGER,
        Conteudo TEXT DEFAULT '',
        Ativo INTEGER DEFAULT 1,
        CreatedAt TEXT DEFAULT CURRENT_TIMESTAMP,
        UpdatedAt TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """)
    conn.commit(); conn.close()

def migrate_db():
    """Adiciona colunas novas em tabelas existentes (migração segura)."""
    conn = get_db(); c = conn.cursor()
    migrations = [
        # veiculos — novas colunas adicionadas nas versões 2+
        ("veiculos", "CategoriaFIPE",      "ALTER TABLE veiculos ADD COLUMN CategoriaFIPE TEXT DEFAULT ''"),
        ("veiculos", "CondicaoPagamento",  "ALTER TABLE veiculos ADD COLUMN CondicaoPagamento TEXT DEFAULT ''"),
        ("veiculos", "NumeroParcelas",     "ALTER TABLE veiculos ADD COLUMN NumeroParcelas INTEGER DEFAULT 1"),
        ("veiculos", "DataPrimeiraParcela","ALTER TABLE veiculos ADD COLUMN DataPrimeiraParcela TEXT"),
        ("veiculos", "FornecedorCNPJ",     "ALTER TABLE veiculos ADD COLUMN FornecedorCNPJ TEXT DEFAULT ''"),
        ("veiculos", "FornecedorRazao",    "ALTER TABLE veiculos ADD COLUMN FornecedorRazao TEXT DEFAULT ''"),
        # parcelas_financiamento — novas colunas v3
        ("parcelas_financiamento", "ID_Veiculo",  "ALTER TABLE parcelas_financiamento ADD COLUMN ID_Veiculo INTEGER"),
        ("parcelas_financiamento", "TipoParcela", "ALTER TABLE parcelas_financiamento ADD COLUMN TipoParcela TEXT DEFAULT 'Principal'"),
        # contas_pagar novos campos v3
        ("contas_pagar", "VlrPrincipal", "ALTER TABLE contas_pagar ADD COLUMN VlrPrincipal REAL DEFAULT 0"),
        ("contas_pagar", "VlrJuros",     "ALTER TABLE contas_pagar ADD COLUMN VlrJuros REAL DEFAULT 0"),
        ("contas_pagar", "VlrJurosPago", "ALTER TABLE contas_pagar ADD COLUMN VlrJurosPago REAL DEFAULT 0"),
        ("contas_pagar", "IDParcelaFin", "ALTER TABLE contas_pagar ADD COLUMN IDParcelaFin INTEGER"),
        ("contas_pagar", "IDContrato",   "ALTER TABLE contas_pagar ADD COLUMN IDContrato INTEGER"),
        ("contas_pagar", "ValorPago",    "ALTER TABLE contas_pagar ADD COLUMN ValorPago REAL DEFAULT 0"),
        # fipe_catalogo / contas_pagar / contas_receber
        ("fipe_catalogo",  "CodFipe",  None),
        ("contas_pagar",   "Descricao",None),
        ("contas_receber", "Descricao",None),
        # contas_pagar — mora e contas contábeis v4
        ("contas_pagar", "VlrJurosMora",          "ALTER TABLE contas_pagar ADD COLUMN VlrJurosMora REAL DEFAULT 0"),
        ("contas_pagar", "VlrMultaMora",           "ALTER TABLE contas_pagar ADD COLUMN VlrMultaMora REAL DEFAULT 0"),
        ("contas_pagar", "VlrJurosMoraPago",       "ALTER TABLE contas_pagar ADD COLUMN VlrJurosMoraPago REAL DEFAULT 0"),
        ("contas_pagar", "VlrMultaMoraPago",       "ALTER TABLE contas_pagar ADD COLUMN VlrMultaMoraPago REAL DEFAULT 0"),
        # v16 — Plano Contábil por plano/config
        ("planos_aluguel",  "IdContaReceita",  "ALTER TABLE planos_aluguel ADD COLUMN IdContaReceita INTEGER DEFAULT NULL"),
        ("planos_protecao", "IdContaReceita",  "ALTER TABLE planos_protecao ADD COLUMN IdContaReceita INTEGER DEFAULT NULL"),
        ("config_empresa",  "IdContaClientesLocacao",   "ALTER TABLE config_empresa ADD COLUMN IdContaClientesLocacao INTEGER DEFAULT NULL"),
        ("config_empresa",  "IdContaClientesDiversos",  "ALTER TABLE config_empresa ADD COLUMN IdContaClientesDiversos INTEGER DEFAULT NULL"),
        ("config_empresa",  "IdContaReceitaMultaJuros",  "ALTER TABLE config_empresa ADD COLUMN IdContaReceitaMultaJuros INTEGER DEFAULT NULL"),
        ("config_empresa",  "IdContaDespesaMultaJuros",  "ALTER TABLE config_empresa ADD COLUMN IdContaDespesaMultaJuros INTEGER DEFAULT NULL"),
        ("config_empresa",  "IdContaTaxaServico",         "ALTER TABLE config_empresa ADD COLUMN IdContaTaxaServico INTEGER DEFAULT NULL"),
        # contas_contabil — N_Conta e Conta (v16)
        ("contas_contabil", "NConta", "ALTER TABLE contas_contabil ADD COLUMN NConta TEXT DEFAULT ''"),
        ("contas_contabil", "Conta",  "ALTER TABLE contas_contabil ADD COLUMN Conta TEXT DEFAULT ''"),
        ("contas_pagar", "IdContaContabilPrinc",   "ALTER TABLE contas_pagar ADD COLUMN IdContaContabilPrinc INTEGER"),
        ("contas_pagar", "IdContaContabilJuros",   "ALTER TABLE contas_pagar ADD COLUMN IdContaContabilJuros INTEGER"),
        ("contas_pagar", "IdContaContabilMora",    "ALTER TABLE contas_pagar ADD COLUMN IdContaContabilMora INTEGER"),
        # mov_caixa_banco — referência à conta a pagar origem
        ("mov_caixa_banco", "IdContaPagar",        "ALTER TABLE mov_caixa_banco ADD COLUMN IdContaPagar INTEGER"),
        ("mov_caixa_banco", "SubTipo",             "ALTER TABLE mov_caixa_banco ADD COLUMN SubTipo TEXT"),
        ("mov_caixa_banco", "Conciliado", "ALTER TABLE mov_caixa_banco ADD COLUMN Conciliado INTEGER DEFAULT 0"),
        # tabela segmentos — criada via init_db (migrate não precisa criar tabela)
        # veiculos — segmento e capacidade em caixas
        ("veiculos", "Segmento",   "ALTER TABLE veiculos ADD COLUMN Segmento TEXT DEFAULT ''"),
        ("veiculos", "SegmentoID", "ALTER TABLE veiculos ADD COLUMN SegmentoID INTEGER"),
        ("veiculos", "CapCaixas",  "ALTER TABLE veiculos ADD COLUMN CapCaixas INTEGER DEFAULT 0"),
        # veiculos — controle de pendencia de financiamento
        ("veiculos", "StatusFin", "ALTER TABLE veiculos ADD COLUMN StatusFin TEXT DEFAULT ''"),
        ("veiculos", "IDContrato", "ALTER TABLE veiculos ADD COLUMN IDContrato INTEGER"),
        ("veiculos", "KmAtual",    "ALTER TABLE veiculos ADD COLUMN KmAtual REAL DEFAULT 0"),
        # aluguel_receber e contas_receber — multa e juros mora no recebimento
        ("aluguel_receber", "VlrJuros",   "ALTER TABLE aluguel_receber ADD COLUMN VlrJuros REAL DEFAULT 0"),
        ("aluguel_receber", "VlrMulta",   "ALTER TABLE aluguel_receber ADD COLUMN VlrMulta REAL DEFAULT 0"),
        # aluguel_receber — observação e suporte a cancelamento (v15)
        ("aluguel_receber", "Observacao", "ALTER TABLE aluguel_receber ADD COLUMN Observacao TEXT DEFAULT ''"),
        # aluguel_receber — composição detalhada do valor (v13)
        ("aluguel_receber", "VlrPlano",       "ALTER TABLE aluguel_receber ADD COLUMN VlrPlano REAL DEFAULT 0"),
        ("aluguel_receber", "VlrProtecao",    "ALTER TABLE aluguel_receber ADD COLUMN VlrProtecao REAL DEFAULT 0"),
        ("aluguel_receber", "VlrTaxaServico",        "ALTER TABLE aluguel_receber ADD COLUMN VlrTaxaServico REAL DEFAULT 0"),
        ("aluguel_receber", "VlrKmAdicional",       "ALTER TABLE aluguel_receber ADD COLUMN VlrKmAdicional REAL DEFAULT 0"),
        ("aluguel_receber", "VlrLavagem",            "ALTER TABLE aluguel_receber ADD COLUMN VlrLavagem REAL DEFAULT 0"),
        ("aluguel_receber", "VlrAvarias",            "ALTER TABLE aluguel_receber ADD COLUMN VlrAvarias REAL DEFAULT 0"),
        ("aluguel_receber", "VlrDiariasAdicionais",  "ALTER TABLE aluguel_receber ADD COLUMN VlrDiariasAdicionais REAL DEFAULT 0"),
        ("aluguel_receber", "TipoLancamento",        "ALTER TABLE aluguel_receber ADD COLUMN TipoLancamento TEXT DEFAULT 'Parcela'"),
        ("aluguel_receber", "VlrCaucao",     "ALTER TABLE aluguel_receber ADD COLUMN VlrCaucao REAL DEFAULT 0"),
        ("aluguel_receber", "DtVencTitulo", "ALTER TABLE aluguel_receber ADD COLUMN DtVencTitulo TEXT DEFAULT NULL"),
        ("aluguel_receber", "FormaPgto",    "ALTER TABLE aluguel_receber ADD COLUMN FormaPgto TEXT DEFAULT ''"),
        ("contratos_aluguel","VlrCaucao",    "ALTER TABLE contratos_aluguel ADD COLUMN VlrCaucao REAL DEFAULT 0"),
        ("contrato_aluguel_veiculos","Avarias",      "ALTER TABLE contrato_aluguel_veiculos ADD COLUMN Avarias TEXT DEFAULT ''"),
        ("contrato_aluguel_veiculos","CobraLavagem",  "ALTER TABLE contrato_aluguel_veiculos ADD COLUMN CobraLavagem INTEGER DEFAULT 0"),
        ("contrato_aluguel_veiculos","VlrKmAdicional","ALTER TABLE contrato_aluguel_veiculos ADD COLUMN VlrKmAdicional REAL DEFAULT 0"),
        ("contrato_aluguel_veiculos","ObsDevolucao",  "ALTER TABLE contrato_aluguel_veiculos ADD COLUMN ObsDevolucao TEXT DEFAULT ''"),
        ("contrato_aluguel_veiculos","VlrLavagem",     "ALTER TABLE contrato_aluguel_veiculos ADD COLUMN VlrLavagem REAL DEFAULT 0"),
        ("contrato_aluguel_veiculos","VlrAvarias",     "ALTER TABLE contrato_aluguel_veiculos ADD COLUMN VlrAvarias REAL DEFAULT 0"),
        ("contrato_aluguel_veiculos","VlrServico",     "ALTER TABLE contrato_aluguel_veiculos ADD COLUMN VlrServico REAL DEFAULT 0"),
        ("contrato_aluguel_veiculos","VlrDiariasAdicionais","ALTER TABLE contrato_aluguel_veiculos ADD COLUMN VlrDiariasAdicionais REAL DEFAULT 0"),
        ("contratos_aluguel","ID_ContratoOrigem",      "ALTER TABLE contratos_aluguel ADD COLUMN ID_ContratoOrigem INTEGER DEFAULT NULL"),
        ("contratos_aluguel","TipoContrato",     "ALTER TABLE contratos_aluguel ADD COLUMN TipoContrato TEXT DEFAULT 'Locacao'"),
        ("veiculos","ValorNF",      "ALTER TABLE veiculos ADD COLUMN ValorNF REAL DEFAULT 0"),
        ("veiculos","VlrDesconto",         "ALTER TABLE veiculos ADD COLUMN VlrDesconto REAL DEFAULT 0"),
        ("veiculos","DescontoModalidade",    "ALTER TABLE veiculos ADD COLUMN DescontoModalidade TEXT DEFAULT 'liquido'"),
        ("config_empresa","IdContaImobilizado",       "ALTER TABLE config_empresa ADD COLUMN IdContaImobilizado INTEGER DEFAULT NULL"),
        ("config_empresa","IdContaFornecCompra",      "ALTER TABLE config_empresa ADD COLUMN IdContaFornecCompra INTEGER DEFAULT NULL"),
        ("config_empresa","IdContaFinanciamentos",    "ALTER TABLE config_empresa ADD COLUMN IdContaFinanciamentos INTEGER DEFAULT NULL"),
        ("config_empresa","IdContaDescontosReceber",  "ALTER TABLE config_empresa ADD COLUMN IdContaDescontosReceber INTEGER DEFAULT NULL"),
        ("config_empresa","IdContaDescontosObtidos",  "ALTER TABLE config_empresa ADD COLUMN IdContaDescontosObtidos INTEGER DEFAULT NULL"),
        ("config_empresa","IdContaJurosFinanciamento","ALTER TABLE config_empresa ADD COLUMN IdContaJurosFinanciamento INTEGER DEFAULT NULL"),
        ("contratos_financiamento","IdContaCreditoFin","ALTER TABLE contratos_financiamento ADD COLUMN IdContaCreditoFin INTEGER DEFAULT NULL"),
        ("contratos_financiamento","VlrCreditado",     "ALTER TABLE contratos_financiamento ADD COLUMN VlrCreditado REAL DEFAULT 0"),
        ("contratos_financiamento","DataCreditoBancario","ALTER TABLE contratos_financiamento ADD COLUMN DataCreditoBancario TEXT DEFAULT NULL"),
        ("_create_anexos_fin", "_", "CREATE TABLE IF NOT EXISTS anexos_financiamento (ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Contrato INTEGER NOT NULL, NomeOriginal TEXT, NomeArquivo TEXT, Tamanho INTEGER DEFAULT 0, DataUpload TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY (ID_Contrato) REFERENCES contratos_financiamento(ID))"),
        ("contratos_aluguel","VlrLavagemCA",   "ALTER TABLE contratos_aluguel ADD COLUMN VlrLavagemCA REAL DEFAULT 0"),
        ("contratos_aluguel","VlrAvariasCA",   "ALTER TABLE contratos_aluguel ADD COLUMN VlrAvariasCA REAL DEFAULT 0"),
        ("contratos_aluguel","VlrKmAdicionalCA","ALTER TABLE contratos_aluguel ADD COLUMN VlrKmAdicionalCA REAL DEFAULT 0"),
        ("contratos_aluguel","KmAdicionalCA",   "ALTER TABLE contratos_aluguel ADD COLUMN KmAdicionalCA REAL DEFAULT 0"),
        ("aluguel_receber",  "ID_ContratoPai",   "ALTER TABLE aluguel_receber ADD COLUMN ID_ContratoPai INTEGER DEFAULT NULL"),
        ("contratos_aluguel","DtVencTitulo", "ALTER TABLE contratos_aluguel ADD COLUMN DtVencTitulo TEXT DEFAULT NULL"),
        ("contratos_aluguel","FormaPgto",    "ALTER TABLE contratos_aluguel ADD COLUMN FormaPgto TEXT DEFAULT ''"),
        ("contas_receber",  "VlrJuros",   "ALTER TABLE contas_receber ADD COLUMN VlrJuros REAL DEFAULT 0"),
        ("contas_receber",  "VlrMulta",   "ALTER TABLE contas_receber ADD COLUMN VlrMulta REAL DEFAULT 0"),
        # implementos — colunas de pagamento (espelhando veículos)
        ("implementos", "CondicaoPagamento",   "ALTER TABLE implementos ADD COLUMN CondicaoPagamento TEXT DEFAULT ''"),
        ("implementos", "NumeroParcelas",      "ALTER TABLE implementos ADD COLUMN NumeroParcelas INTEGER DEFAULT 1"),
        ("implementos", "DataPrimeiraParcela", "ALTER TABLE implementos ADD COLUMN DataPrimeiraParcela TEXT"),
        ("implementos", "FornecedorCNPJ",      "ALTER TABLE implementos ADD COLUMN FornecedorCNPJ TEXT DEFAULT ''"),
        ("implementos", "FornecedorRazao",     "ALTER TABLE implementos ADD COLUMN FornecedorRazao TEXT DEFAULT ''"),
        ("implementos", "StatusFin",           "ALTER TABLE implementos ADD COLUMN StatusFin TEXT DEFAULT ''"),
        ("implementos", "IDContrato",          "ALTER TABLE implementos ADD COLUMN IDContrato INTEGER"),
        ("implementos", "DataChegada",         "ALTER TABLE implementos ADD COLUMN DataChegada TEXT"),
        # contratos_aluguel — tipo de periodicidade, datas/horas de entrega e devolução
        ("contratos_aluguel", "TipoAluguel",      "ALTER TABLE contratos_aluguel ADD COLUMN TipoAluguel TEXT DEFAULT 'Mensal'"),
        ("contratos_aluguel", "VlrPeriodo",        "ALTER TABLE contratos_aluguel ADD COLUMN VlrPeriodo REAL DEFAULT 0"),
        ("contratos_aluguel", "QtdePeriodos",      "ALTER TABLE contratos_aluguel ADD COLUMN QtdePeriodos INTEGER DEFAULT 1"),
        ("contratos_aluguel", "DtHrEntrega",       "ALTER TABLE contratos_aluguel ADD COLUMN DtHrEntrega TEXT"),
        ("contratos_aluguel", "DtHrDevolucaoPrev", "ALTER TABLE contratos_aluguel ADD COLUMN DtHrDevolucaoPrev TEXT"),
        ("contratos_aluguel", "DtHrDevolucaoReal", "ALTER TABLE contratos_aluguel ADD COLUMN DtHrDevolucaoReal TEXT"),
        ("contratos_aluguel", "KmEntrega",         "ALTER TABLE contratos_aluguel ADD COLUMN KmEntrega REAL DEFAULT 0"),
        ("contratos_aluguel", "KmDevolucao",       "ALTER TABLE contratos_aluguel ADD COLUMN KmDevolucao REAL DEFAULT 0"),
        ("contratos_aluguel", "Observacao",        "ALTER TABLE contratos_aluguel ADD COLUMN Observacao TEXT"),
        ("contratos_aluguel", "MotivoEncerramento","ALTER TABLE contratos_aluguel ADD COLUMN MotivoEncerramento TEXT"),
        # contrato_aluguel_veiculos — status individual por veículo
        ("contrato_aluguel_veiculos", "DtHrEntrega",       "ALTER TABLE contrato_aluguel_veiculos ADD COLUMN DtHrEntrega TEXT"),
        ("contrato_aluguel_veiculos", "DtHrDevolucaoReal", "ALTER TABLE contrato_aluguel_veiculos ADD COLUMN DtHrDevolucaoReal TEXT"),
        ("contrato_aluguel_veiculos", "KmEntrega",         "ALTER TABLE contrato_aluguel_veiculos ADD COLUMN KmEntrega REAL DEFAULT 0"),
        ("contrato_aluguel_veiculos", "KmDevolucao",       "ALTER TABLE contrato_aluguel_veiculos ADD COLUMN KmDevolucao REAL DEFAULT 0"),
        ("contrato_aluguel_veiculos", "StatusVei",         "ALTER TABLE contrato_aluguel_veiculos ADD COLUMN StatusVei TEXT DEFAULT 'Entregue'"),
        # clientes — novos campos para NF-e (v5)
        ("clientes", "Numero",             "ALTER TABLE clientes ADD COLUMN Numero TEXT DEFAULT ''"),
        ("clientes", "Complemento",        "ALTER TABLE clientes ADD COLUMN Complemento TEXT DEFAULT ''"),
        ("clientes", "CEP",                "ALTER TABLE clientes ADD COLUMN CEP TEXT DEFAULT ''"),
        ("clientes", "InscricaoEstadual",  "ALTER TABLE clientes ADD COLUMN InscricaoEstadual TEXT DEFAULT ''"),
        ("clientes", "InscricaoMunicipal", "ALTER TABLE clientes ADD COLUMN InscricaoMunicipal TEXT DEFAULT ''"),
        ("clientes", "CPFAdministrador",      "ALTER TABLE clientes ADD COLUMN CPFAdministrador TEXT DEFAULT ''"),
        # clientes — bloco financeiro (v6)
        # grupos_veiculo FK (v9)
        ("veiculos",        "GrupoVeiculoID", "ALTER TABLE veiculos ADD COLUMN GrupoVeiculoID INTEGER DEFAULT NULL"),
        ("planos_aluguel",  "GrupoVeiculoID", "ALTER TABLE planos_aluguel ADD COLUMN GrupoVeiculoID INTEGER DEFAULT NULL"),
        ("planos_protecao", "GrupoVeiculoID", "ALTER TABLE planos_protecao ADD COLUMN GrupoVeiculoID INTEGER DEFAULT NULL"),
        # contratos_aluguel — planos (v8)
        ("contratos_aluguel", "ID_PlanoAluguel",   "ALTER TABLE contratos_aluguel ADD COLUMN ID_PlanoAluguel INTEGER DEFAULT NULL"),
        ("contratos_aluguel", "ID_PlanoProtecao",  "ALTER TABLE contratos_aluguel ADD COLUMN ID_PlanoProtecao INTEGER DEFAULT NULL"),
        # contratos_aluguel — franquia km (v7)
        ("contratos_aluguel", "FranquiaKm",      "ALTER TABLE contratos_aluguel ADD COLUMN FranquiaKm REAL DEFAULT 0"),
        ("contratos_aluguel", "VlrKmExcedente",  "ALTER TABLE contratos_aluguel ADD COLUMN VlrKmExcedente REAL DEFAULT 0"),
        ("clientes", "ResponsavelFinanceiro", "ALTER TABLE clientes ADD COLUMN ResponsavelFinanceiro TEXT DEFAULT ''"),
        ("clientes", "TelefoneFinanceiro",    "ALTER TABLE clientes ADD COLUMN TelefoneFinanceiro TEXT DEFAULT ''"),
        ("clientes", "EmailFinanceiro",       "ALTER TABLE clientes ADD COLUMN EmailFinanceiro TEXT DEFAULT ''"),
        # config_empresa e modelos_contrato (v10)
        ("config_empresa",    "Celular",          "ALTER TABLE config_empresa ADD COLUMN Celular TEXT DEFAULT ''"),
        ("config_empresa",    "Site",             "ALTER TABLE config_empresa ADD COLUMN Site TEXT DEFAULT ''"),
        ("modelos_contrato",  "ID_PlanoAluguel",  "ALTER TABLE modelos_contrato ADD COLUMN ID_PlanoAluguel INTEGER"),
        ("modelos_contrato",  "ID_PlanoProtecao", "ALTER TABLE modelos_contrato ADD COLUMN ID_PlanoProtecao INTEGER"),
        # clientes — ID do sistema de origem para importações (v11)
        ("clientes", "ID_ClienteOrigem", "ALTER TABLE clientes ADD COLUMN ID_ClienteOrigem TEXT DEFAULT ''"),
        # clientes — dados CNH do locatário (v14)
        ("clientes", "FotoBase64",       "ALTER TABLE clientes ADD COLUMN FotoBase64 TEXT DEFAULT NULL"),
        ("clientes", "CNH",              "ALTER TABLE clientes ADD COLUMN CNH TEXT DEFAULT ''"),
        ("clientes", "CNHCategoria",     "ALTER TABLE clientes ADD COLUMN CNHCategoria TEXT DEFAULT ''"),
        ("clientes", "CNHVencimento",    "ALTER TABLE clientes ADD COLUMN CNHVencimento TEXT DEFAULT ''"),
        # config_empresa — responsável/administrador (v14)
        ("config_empresa", "NomeResponsavel",  "ALTER TABLE config_empresa ADD COLUMN NomeResponsavel TEXT DEFAULT ''"),
        ("config_empresa", "CPFResponsavel",   "ALTER TABLE config_empresa ADD COLUMN CPFResponsavel TEXT DEFAULT ''"),
        ("config_empresa", "RGResponsavel",    "ALTER TABLE config_empresa ADD COLUMN RGResponsavel TEXT DEFAULT ''"),
        ("config_empresa", "CargoResponsavel", "ALTER TABLE config_empresa ADD COLUMN CargoResponsavel TEXT DEFAULT ''"),
        ("config_empresa", "TelResponsavel",   "ALTER TABLE config_empresa ADD COLUMN TelResponsavel TEXT DEFAULT ''"),
        ("config_empresa", "EmailResponsavel", "ALTER TABLE config_empresa ADD COLUMN EmailResponsavel TEXT DEFAULT ''"),
        # config_empresa — token API de placas (v15)
        ("config_empresa", "ApiTokenPlaca",    "ALTER TABLE config_empresa ADD COLUMN ApiTokenPlaca TEXT DEFAULT ''"),
        # mov_caixa_banco — veículo vinculado ao lançamento (v12)
        ("mov_caixa_banco", "IdVeiculo", "ALTER TABLE mov_caixa_banco ADD COLUMN IdVeiculo INTEGER"),
        ("mov_caixa_banco", "SubTipo",   "ALTER TABLE mov_caixa_banco ADD COLUMN SubTipo TEXT"),
        ("mov_caixa_banco", "Conciliado", "ALTER TABLE mov_caixa_banco ADD COLUMN Conciliado INTEGER DEFAULT 0"),
        ("mov_caixa_banco", "IdContaPagar", "ALTER TABLE mov_caixa_banco ADD COLUMN IdContaPagar INTEGER"),
        # contratos_aluguel — composição detalhada do valor (v13)
        ("contratos_aluguel", "VlrPlanoAluguel",  "ALTER TABLE contratos_aluguel ADD COLUMN VlrPlanoAluguel REAL DEFAULT 0"),
        ("contratos_aluguel", "VlrProtecao",      "ALTER TABLE contratos_aluguel ADD COLUMN VlrProtecao REAL DEFAULT 0"),
        ("contratos_aluguel", "TaxaServicoPct",   "ALTER TABLE contratos_aluguel ADD COLUMN TaxaServicoPct REAL DEFAULT 0"),
        ("contratos_aluguel", "ModalidadeCobranca", "ALTER TABLE contratos_aluguel ADD COLUMN ModalidadeCobranca TEXT DEFAULT 'Antecipado'"),
        ("contratos_aluguel", "VlrTaxaServico",   "ALTER TABLE contratos_aluguel ADD COLUMN VlrTaxaServico REAL DEFAULT 0"),
        # Contas contábeis padrão para baixa de Contas a Pagar (salvas ao confirmar pagamento)
        ("config_empresa", "IdCCPadraoJuros",  "ALTER TABLE config_empresa ADD COLUMN IdCCPadraoJuros INTEGER DEFAULT NULL"),
        ("config_empresa", "IdCCPadraoMora",   "ALTER TABLE config_empresa ADD COLUMN IdCCPadraoMora INTEGER DEFAULT NULL"),
        ("config_empresa", "IdCCPadraoMulta",  "ALTER TABLE config_empresa ADD COLUMN IdCCPadraoMulta INTEGER DEFAULT NULL"),
        ("config_empresa", "IdCCPadraoPrinc",  "ALTER TABLE config_empresa ADD COLUMN IdCCPadraoPrinc INTEGER DEFAULT NULL"),
        # Módulo Venda de Frota (v16)
        ("_create_vendas_frota", "_", """CREATE TABLE IF NOT EXISTS vendas_frota (
            ID INTEGER PRIMARY KEY AUTOINCREMENT,
            NVenda TEXT,
            ID_Veiculo INTEGER NOT NULL,
            ID_Comprador INTEGER,
            CompradorNome TEXT DEFAULT '',
            CompradorCPFCNPJ TEXT DEFAULT '',
            CompradorEndereco TEXT DEFAULT '',
            CompradorCidade TEXT DEFAULT '',
            CompradorEstado TEXT DEFAULT '',
            DataVenda TEXT,
            ValorVenda REAL DEFAULT 0,
            ValorCusto REAL DEFAULT 0,
            NFSaida TEXT DEFAULT '',
            CondicaoPagamento TEXT DEFAULT 'A Vista',
            NumeroParcelas INTEGER DEFAULT 1,
            DataPrimeiraParcela TEXT,
            IdPortador INTEGER,
            Status TEXT DEFAULT 'Pendente',
            NLancamento TEXT DEFAULT '',
            Observacao TEXT DEFAULT '',
            CreatedAt TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (ID_Veiculo) REFERENCES veiculos(ID),
            FOREIGN KEY (ID_Comprador) REFERENCES clientes(ID),
            FOREIGN KEY (IdPortador) REFERENCES portadores(ID)
        )"""),
        ("veiculos", "DataVenda",     "ALTER TABLE veiculos ADD COLUMN DataVenda TEXT DEFAULT NULL"),
        ("veiculos", "ValorVenda",    "ALTER TABLE veiculos ADD COLUMN ValorVenda REAL DEFAULT 0"),
        ("veiculos", "CompradorNome", "ALTER TABLE veiculos ADD COLUMN CompradorNome TEXT DEFAULT ''"),
        # ── Módulo Manutenção de Frota (v17) ─────────────────────────────────
        ("clientes", "TipoFornecedor", "ALTER TABLE clientes ADD COLUMN TipoFornecedor TEXT DEFAULT ''"),
        ("_create_manut_tipos", "_", """CREATE TABLE IF NOT EXISTS manut_tipos (ID INTEGER PRIMARY KEY AUTOINCREMENT, Nome TEXT NOT NULL, Descricao TEXT DEFAULT '', Cor TEXT DEFAULT '#888780', Ativo INTEGER DEFAULT 1)"""),
        ("_create_manut_ordens", "_", """CREATE TABLE IF NOT EXISTS manut_ordens (ID INTEGER PRIMARY KEY AUTOINCREMENT, NumOS TEXT NOT NULL, ID_Veiculo INTEGER NOT NULL, ID_TipoManut INTEGER, ID_Fornecedor INTEGER, Prioridade TEXT DEFAULT 'Normal', Status TEXT DEFAULT 'Aberta', KmEntrada REAL DEFAULT 0, DataEntrada TEXT, DataPrevisao TEXT, DataConclusao TEXT, DescProblema TEXT, Diagnostico TEXT, ResponsavelInterno TEXT, CustoMaoObra REAL DEFAULT 0, CustoPecas REAL DEFAULT 0, CustoOutros REAL DEFAULT 0, CustoTotal REAL DEFAULT 0, Observacao TEXT, CreatedAt TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY (ID_Veiculo) REFERENCES veiculos(ID))"""),
        ("_create_manut_os_servicos", "_", """CREATE TABLE IF NOT EXISTS manut_os_servicos (ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_OS INTEGER NOT NULL, Descricao TEXT NOT NULL, Responsavel TEXT DEFAULT '', CustoMaoObra REAL DEFAULT 0, FOREIGN KEY (ID_OS) REFERENCES manut_ordens(ID))"""),
        ("_create_manut_os_pecas", "_", """CREATE TABLE IF NOT EXISTS manut_os_pecas (ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_OS INTEGER NOT NULL, Descricao TEXT NOT NULL, Quantidade REAL DEFAULT 1, VlrUnitario REAL DEFAULT 0, VlrTotal REAL DEFAULT 0, FOREIGN KEY (ID_OS) REFERENCES manut_ordens(ID))"""),
        ("_create_manut_planos", "_", """CREATE TABLE IF NOT EXISTS manut_planos (ID INTEGER PRIMARY KEY AUTOINCREMENT, Nome TEXT NOT NULL, Descricao TEXT DEFAULT '', ID_Veiculo INTEGER, SegmentoNome TEXT DEFAULT '', IntervaloKm REAL DEFAULT 0, IntervaloDias INTEGER DEFAULT 0, ToleranciaKm REAL DEFAULT 0, ToleranciaDias INTEGER DEFAULT 0, UltimaExecucaoData TEXT, UltimaExecucaoKm REAL DEFAULT 0, ProximaExecucaoData TEXT, ProximaExecucaoKm REAL DEFAULT 0, Ativo INTEGER DEFAULT 1, CreatedAt TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY (ID_Veiculo) REFERENCES veiculos(ID))"""),
        ("_create_manut_pneus", "_", """CREATE TABLE IF NOT EXISTS manut_pneus (ID INTEGER PRIMARY KEY AUTOINCREMENT, Marca TEXT DEFAULT '', Modelo TEXT DEFAULT '', Medida TEXT DEFAULT '', DOT TEXT DEFAULT '', NumSerie TEXT DEFAULT '', KmVidaUtil REAL DEFAULT 80000, Status TEXT DEFAULT 'Estoque', Observacao TEXT DEFAULT '', CreatedAt TEXT DEFAULT CURRENT_TIMESTAMP)"""),
        ("_create_manut_pneu_posicoes", "_", """CREATE TABLE IF NOT EXISTS manut_pneu_posicoes (ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Veiculo INTEGER NOT NULL, ID_Pneu INTEGER, Posicao TEXT NOT NULL, KmInstalado REAL DEFAULT 0, DataInstalacao TEXT, FOREIGN KEY (ID_Veiculo) REFERENCES veiculos(ID), FOREIGN KEY (ID_Pneu) REFERENCES manut_pneus(ID))"""),
        ("_create_manut_pneu_eventos", "_", """CREATE TABLE IF NOT EXISTS manut_pneu_eventos (ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Pneu INTEGER NOT NULL, ID_Veiculo INTEGER, TipoEvento TEXT NOT NULL, Data TEXT, KmEvento REAL DEFAULT 0, ID_Fornecedor INTEGER, Custo REAL DEFAULT 0, PosicaoAntes TEXT DEFAULT '', PosicaoDepois TEXT DEFAULT '', Observacao TEXT DEFAULT '', FOREIGN KEY (ID_Pneu) REFERENCES manut_pneus(ID))"""),
        ("_create_manut_doc_tipos", "_", """CREATE TABLE IF NOT EXISTS manut_doc_tipos (ID INTEGER PRIMARY KEY AUTOINCREMENT, Nome TEXT NOT NULL, Descricao TEXT DEFAULT '', Periodicidade TEXT DEFAULT 'Anual', DiasAlerta INTEGER DEFAULT 30, Ativo INTEGER DEFAULT 1)"""),
        ("_create_manut_documentos", "_", """CREATE TABLE IF NOT EXISTS manut_documentos (ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Veiculo INTEGER NOT NULL, ID_TipoDoc INTEGER NOT NULL, Descricao TEXT DEFAULT '', DataEmissao TEXT, DataVencimento TEXT, Valor REAL DEFAULT 0, NomeArquivo TEXT DEFAULT '', ArquivoDados TEXT DEFAULT '', Status TEXT DEFAULT 'Vigente', Observacao TEXT DEFAULT '', CreatedAt TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY (ID_Veiculo) REFERENCES veiculos(ID), FOREIGN KEY (ID_TipoDoc) REFERENCES manut_doc_tipos(ID))"""),
    ]
    # Migração de dados: renomear TipoCliente 'Cliente'/'ClientePF'/'ClientePJ' → 'Locatario' (v14)
    try:
        c.execute("UPDATE clientes SET TipoCliente='Cliente' WHERE TipoCliente='Locatario'")
        c.execute("UPDATE clientes SET TipoCliente='Cliente' WHERE TipoCliente='ClientePF'")
        c.execute("UPDATE clientes SET TipoCliente='Cliente' WHERE TipoCliente='ClientePJ'")
        rows = c.rowcount
        if rows > 0:
            print(f"  ✅ Migração: {rows} registro(s) migrados para 'Cliente'")
        conn.commit()
    except Exception as _e:
        pass
    # Garantir que tabelas novas existam (para bancos antigos que não passam pelo init_db)
    c.execute("""CREATE TABLE IF NOT EXISTS segmentos (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Nome TEXT NOT NULL UNIQUE,
        Descricao TEXT DEFAULT ''
    )""")
    conn.commit()

    existing_tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}

    for table, column, sql in migrations:
        if sql is None:
            continue  # apenas verificação de existência de tabela
        # Special: CREATE TABLE migration (table name starts with _create_)
        if table.startswith('_create_'):
            import re as _re2
            m = _re2.search(r'CREATE TABLE IF NOT EXISTS (\w+)', sql)
            if m and m.group(1) not in existing_tables:
                try:
                    c.execute(sql)
                    conn.commit()
                    existing_tables.add(m.group(1))
                    print(f"  ✅ Tabela criada: {m.group(1)}")
                except Exception as e:
                    print(f"  ⚠️  Criar tabela {m.group(1)}: {e}")
            continue
        if table not in existing_tables:
            continue  # tabela ainda não existe, init_db vai criar
        # checar se coluna já existe
        cols = [r[1] for r in c.execute(f"PRAGMA table_info({table})").fetchall()]
        if column not in cols:
            try:
                c.execute(sql)
                print(f"  ✅ Migração: {table}.{column} adicionada")
            except Exception as e:
                print(f"  ⚠️  {table}.{column}: {e}")

    # ── Rebuild fipe_catalogo se ainda tiver UNIQUE em CodFipe (permite mesmo código, anos diferentes) ──
    try:
        c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='fipe_catalogo'")
        row = c.fetchone()
        if row and 'UNIQUE' in (row[0] or '').upper():
            c.execute("""CREATE TABLE IF NOT EXISTS fipe_catalogo_new (
                ID INTEGER PRIMARY KEY AUTOINCREMENT,
                CodFipe TEXT NOT NULL, TipoVeiculo TEXT, CategoriaFIPE TEXT,
                Marca TEXT, Modelo TEXT, AnoModelo INTEGER,
                Combustivel TEXT, ValorFIPE TEXT, MesReferencia TEXT,
                DataConsulta TEXT, Ativo INTEGER DEFAULT 1)""")
            c.execute("INSERT OR IGNORE INTO fipe_catalogo_new SELECT * FROM fipe_catalogo")
            c.execute("DROP TABLE fipe_catalogo")
            c.execute("ALTER TABLE fipe_catalogo_new RENAME TO fipe_catalogo")
            print("  ✅ Migração: fipe_catalogo — UNIQUE removido (múltiplos anos por código permitidos)")
    except Exception as e:
        print(f"  ⚠️  fipe_catalogo rebuild: {e}")

    # Migrar TiposCliente para formato combinado (ClientePF, ClientePJ, FornecedorPF, FornecedorPJ)
    VALID_KEYS = {'ClientePF','ClientePJ','FornecedorPF','FornecedorPJ'}
    try:
        c.execute("SELECT ID, TiposCliente FROM doc_tipos")
        for row in c.fetchall():
            vals = [v.strip() for v in (row['TiposCliente'] or '').split(',') if v.strip()]
            # Se já está no novo formato, pula
            if all(v in VALID_KEYS for v in vals): continue
            new_parts = []
            for v in vals:
                if v == 'PF':   new_parts += ['ClientePF']
                elif v == 'PJ': new_parts += ['ClientePJ']
                elif v == 'Cliente':   new_parts += ['ClientePF', 'ClientePJ']
                elif v == 'Fornecedor': new_parts += ['FornecedorPF', 'FornecedorPJ']
                elif v == 'Outro':      new_parts += ['ClientePF', 'ClientePJ']
                elif v in VALID_KEYS:   new_parts.append(v)
            new_val = ','.join(dict.fromkeys(p for p in new_parts if p in VALID_KEYS))
            if not new_val: new_val = 'ClientePF,ClientePJ'
            c.execute("UPDATE doc_tipos SET TiposCliente=? WHERE ID=?", (new_val, row['ID']))
        conn.commit()
    except Exception:
        pass
    conn.commit(); conn.close()


# ─── HELPERS ─────────────────────────────────────────────────────────────────
def rows_to_list(cursor): return [dict(r) for r in cursor.fetchall()]

def fetch_close(c, conn):
    r = rows_to_list(c); conn.close(); return r

# ─── ROTAS ───────────────────────────────────────────────────────────────────
@app.route('/')
def index(): return send_from_directory('static', 'index.html')

# DASHBOARD
@app.route('/api/dashboard')
def dashboard():
    conn = get_db(); c = conn.cursor()
    hoje = date.today().isoformat()
    mes_ini = date.today().replace(day=1).isoformat()
    d = {}
    c.execute("SELECT COUNT(*) FROM clientes WHERE Status='Ativo'"); d['clientes_ativos'] = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM veiculos WHERE Status='Locado'"); d['veiculos_locados'] = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM veiculos"); d['total_veiculos'] = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM contratos_aluguel WHERE Status='Ativo'"); d['contratos_aluguel'] = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM contratos_financiamento WHERE Status='Ativo'"); d['contratos_fin'] = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(VlrRecebido),0) FROM aluguel_receber WHERE Vencimento>=?", (mes_ini,)); d['receita_mes'] = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(VlrPendente),0) FROM aluguel_receber WHERE Status IN ('Aberto','Parcial')"); d['a_receber'] = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(VlrPendente),0) FROM aluguel_receber WHERE Vencimento<? AND Status IN ('Aberto','Parcial')", (hoje,)); d['inadimplencia'] = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM aluguel_receber WHERE Status='Aberto' AND Vencimento<?", (hoje,)); d['parcelas_vencidas'] = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(TotalParcela),0) FROM parcelas_financiamento WHERE Situacao IN ('Aberta','Vencida')"); d['a_pagar_fin'] = c.fetchone()[0]
    c.execute("SELECT Status, COUNT(*) qty FROM veiculos GROUP BY Status"); d['status_veiculos'] = rows_to_list(c)
    receita = []
    for i in range(5,-1,-1):
        dt = date.today().replace(day=1)-timedelta(days=30*i)
        ms = dt.strftime('%Y-%m')
        c.execute("SELECT COALESCE(SUM(VlrRecebido),0) FROM aluguel_receber WHERE Vencimento LIKE ?", (ms+'%',))
        receita.append({'mes': dt.strftime('%b/%y'), 'valor': round(c.fetchone()[0],2)})
    d['receita_mensal'] = receita
    c.execute("""SELECT cl.Razao, COALESCE(SUM(ar.Valor),0) total
                 FROM clientes cl LEFT JOIN aluguel_receber ar ON cl.ID=ar.ID_Cliente
                 GROUP BY cl.ID ORDER BY total DESC LIMIT 5""")
    d['top_clientes'] = rows_to_list(c)
    prox7 = (date.today()+timedelta(days=7)).isoformat()
    c.execute("""SELECT ar.Vencimento, ar.Valor, cl.Razao, v.Placa
                 FROM aluguel_receber ar
                 LEFT JOIN clientes cl ON ar.ID_Cliente=cl.ID
                 LEFT JOIN veiculos v ON ar.ID_Veiculo=v.ID
                 WHERE ar.Status='Aberto' AND ar.Vencimento BETWEEN ? AND ?
                 ORDER BY ar.Vencimento LIMIT 8""", (hoje, prox7))
    d['vencimentos_proximos'] = rows_to_list(c)
    conn.close(); return jsonify(d)

# ── CLIENTES ──────────────────────────────────────────────────────────────────
@app.route('/api/relatorios', methods=['GET'])
def relatorios():
    conn = get_db(); c = conn.cursor()
    tipo       = request.args.get('tipo','extrato_veiculo')
    # Filtros comuns a vários relatórios
    placa      = request.args.get('placa','').strip()
    tipo_vei   = request.args.get('tipo_veiculo','').strip()
    segmento   = request.args.get('segmento','').strip()
    modelo     = request.args.get('modelo','').strip()
    dt_ini     = request.args.get('dt_ini','').strip()
    dt_fim     = request.args.get('dt_fim','').strip()
    situacao   = request.args.get('situacao','').strip()
    origem     = request.args.get('origem','').strip()
    portador   = request.args.get('portador','').strip()
    cliente_id = request.args.get('cliente_id','').strip()
    contrato_id= request.args.get('contrato_id','').strip()
    subtipo_mv = request.args.get('subtipo_mov','').strip()
    tipo_mv    = request.args.get('tipo_mov','').strip()
    agrupamento= request.args.get('agrupamento','').strip()

    # Helper: filtro veículo por tipo/segmento/modelo
    def vei_ids_filtrados():
        sql = "SELECT ID FROM veiculos WHERE 1=1"
        params = []
        if placa:      sql += " AND Placa=?";         params.append(placa)
        if tipo_vei:   sql += " AND TipoVeiculo=?";   params.append(tipo_vei)
        if segmento:   sql += " AND Segmento=?";      params.append(segmento)
        if modelo:     sql += " AND Modelo=?";        params.append(modelo)
        rows = c.execute(sql, params).fetchall()
        return [r['ID'] for r in rows]

    def ph(lst): return ','.join('?' for _ in lst)

    # ── META: dados para popular os filtros do frontend ───────────────────────
    if tipo == 'meta':
        veics = c.execute("SELECT DISTINCT TipoVeiculo FROM veiculos WHERE TipoVeiculo IS NOT NULL ORDER BY TipoVeiculo").fetchall()
        segs  = c.execute("SELECT DISTINCT Segmento FROM veiculos WHERE Segmento IS NOT NULL ORDER BY Segmento").fetchall()
        mods  = c.execute("SELECT DISTINCT Modelo FROM veiculos WHERE Modelo IS NOT NULL ORDER BY Modelo").fetchall()
        placas= c.execute("SELECT DISTINCT Placa FROM veiculos WHERE Placa IS NOT NULL ORDER BY Placa").fetchall()
        ports = c.execute("SELECT ID, Portador FROM portadores ORDER BY Portador").fetchall()
        clis  = c.execute("SELECT ID, Razao FROM clientes ORDER BY Razao").fetchall()
        conts = c.execute("SELECT ID, NContrato, Banco FROM contratos_financiamento ORDER BY NContrato").fetchall()
        conn.close()
        return jsonify({
            'tipos_veiculo': [r['TipoVeiculo'] for r in veics],
            'segmentos':     [r['Segmento'] for r in segs],
            'modelos':       [r['Modelo'] for r in mods],
            'placas':        [r['Placa'] for r in placas],
            'portadores':    [dict(r) for r in ports],
            'clientes':      [dict(r) for r in clis],
            'contratos':     [dict(r) for r in conts],
        })

    # ── 1. EXTRATO POR VEÍCULO ─────────────────────────────────────────────────
    if tipo == 'extrato_veiculo':
        ids = vei_ids_filtrados()
        if not ids: conn.close(); return jsonify({'rows': [], 'totais': {}})

        sql = f"""
            SELECT m.NLancamento, m.DataMovimento, v.Placa, v.Modelo, v.TipoVeiculo,
                   v.Segmento, m.Tipo, m.SubTipo, m.Origem, m.Descricao, m.Valor
            FROM mov_caixa_banco m
            JOIN veiculos v ON m.IdVeiculo = v.ID
            WHERE m.IdVeiculo IN ({ph(ids)})
        """
        params = list(ids)
        if dt_ini:   sql += " AND m.DataMovimento >= ?"; params.append(dt_ini)
        if dt_fim:   sql += " AND m.DataMovimento <= ?"; params.append(dt_fim)
        if tipo_mv:  sql += " AND m.Tipo=?";             params.append(tipo_mv)
        if subtipo_mv: sql += " AND m.SubTipo=?";        params.append(subtipo_mv)
        sql += " ORDER BY v.Placa, m.DataMovimento"
        rows = c.execute(sql, params).fetchall()
        data = [dict(r) for r in rows]
        total_rec = sum(r['Valor'] for r in data if r['Tipo']=='Receita')
        total_dsp = sum(r['Valor'] for r in data if r['Tipo']=='Despesa')
        conn.close()
        return jsonify({'rows': data, 'totais': {
            'total_receita': round(total_rec,2), 'total_despesa': round(total_dsp,2),
            'saldo': round(total_rec-total_dsp,2), 'qtd': len(data)
        }})

    # ── 2. CONTAS A PAGAR ─────────────────────────────────────────────────────
    if tipo == 'contas_pagar':
        ids = vei_ids_filtrados()
        sql = """
            SELECT cp.ID, cp.Descricao, cp.Vencimento, cp.Pagamento, cp.Valor,
                   cp.ValorPago, cp.VlrPrincipal, cp.VlrJuros, cp.Situacao,
                   cp.Origem, cp.Parcela, cp.TotalParcelas,
                   v.Placa, v.Modelo, v.TipoVeiculo, v.Segmento,
                   p.Portador as NomePortador,
                   cf.NContrato, cf.Banco
            FROM contas_pagar cp
            LEFT JOIN veiculos v ON cp.ID_Veiculo = v.ID
            LEFT JOIN portadores p ON cp.IdPortador = p.ID
            LEFT JOIN contratos_financiamento cf ON cp.IDContrato = cf.ID
            WHERE 1=1
        """
        params = []
        if ids:      sql += f" AND (cp.ID_Veiculo IN ({ph(ids)}) OR cp.ID_Veiculo IS NULL)"; params += ids
        if situacao: sql += " AND cp.Situacao=?";   params.append(situacao)
        if origem:   sql += " AND cp.Origem=?";     params.append(origem)
        if dt_ini:   sql += " AND cp.Vencimento>=?"; params.append(dt_ini)
        if dt_fim:   sql += " AND cp.Vencimento<=?"; params.append(dt_fim)
        if portador: sql += " AND cp.IdPortador=?"; params.append(int(portador))
        if contrato_id: sql += " AND cp.IDContrato=?"; params.append(int(contrato_id))
        sql += " ORDER BY cp.Vencimento, v.Placa"
        rows = c.execute(sql, params).fetchall()
        data = [dict(r) for r in rows]
        abertas = sum(r['Valor'] for r in data if r['Situacao']=='Aberta')
        pagas   = sum(r['ValorPago'] or r['Valor'] for r in data if r['Situacao']=='Paga')
        conn.close()
        return jsonify({'rows': data, 'totais': {
            'total_aberto': round(abertas,2), 'total_pago': round(pagas,2),
            'total_geral': round(abertas+pagas,2), 'qtd': len(data)
        }})

    # ── 3. CONTAS A RECEBER ────────────────────────────────────────────────────
    if tipo == 'contas_receber':
        ids = vei_ids_filtrados()
        sql = """
            SELECT cr.ID, cr.Descricao, cr.Vencimento, cr.Pagamento, cr.Valor,
                   cr.ValorPago, cr.Situacao, cr.Origem,
                   c.Razao as NomeCliente,
                   v.Placa, v.Modelo, v.TipoVeiculo, v.Segmento
            FROM contas_receber cr
            LEFT JOIN clientes c ON cr.ID_Cliente = c.ID
            LEFT JOIN veiculos v ON cr.ID_Veiculo = v.ID
            WHERE 1=1
        """
        params = []
        if ids:       sql += f" AND (cr.ID_Veiculo IN ({ph(ids)}) OR cr.ID_Veiculo IS NULL)"; params += ids
        if situacao:  sql += " AND cr.Situacao=?";    params.append(situacao)
        if dt_ini:    sql += " AND cr.Vencimento>=?"; params.append(dt_ini)
        if dt_fim:    sql += " AND cr.Vencimento<=?"; params.append(dt_fim)
        if cliente_id:sql += " AND cr.ID_Cliente=?";  params.append(int(cliente_id))
        sql += " ORDER BY cr.Vencimento"
        rows = c.execute(sql, params).fetchall()
        data = [dict(r) for r in rows]

        # Include aluguel_receber
        sql2 = """
            SELECT ar.ID, ar.Descricao, ar.DtVencTitulo as Vencimento, ar.Pagamento,
                   (ar.VlrPlano+ar.VlrProtecao+ar.VlrTaxaServico) as Valor,
                   ar.ValorPago, ar.Situacao, 'Aluguel' as Origem,
                   c.Razao as NomeCliente,
                   v.Placa, v.Modelo, v.TipoVeiculo, v.Segmento
            FROM aluguel_receber ar
            LEFT JOIN contratos_aluguel ca ON ar.ID_Contrato = ca.ID
            LEFT JOIN clientes c ON ca.ID_Cliente = c.ID
            LEFT JOIN contrato_aluguel_veiculos cav ON ar.ID_Contrato = cav.ID_Contrato
            LEFT JOIN veiculos v ON cav.ID_Veiculo = v.ID
            WHERE 1=1
        """
        params2 = []
        if ids:       sql2 += f" AND (cav.ID_Veiculo IN ({ph(ids)}) OR cav.ID_Veiculo IS NULL)"; params2 += ids
        if situacao:  sql2 += " AND ar.Situacao=?";     params2.append(situacao)
        if dt_ini:    sql2 += " AND ar.DtVencTitulo>=?";params2.append(dt_ini)
        if dt_fim:    sql2 += " AND ar.DtVencTitulo<=?";params2.append(dt_fim)
        if cliente_id:sql2 += " AND ca.ID_Cliente=?";   params2.append(int(cliente_id))
        rows2 = c.execute(sql2, params2).fetchall()
        data += [dict(r) for r in rows2]
        data.sort(key=lambda x: x.get('Vencimento') or '')

        abertas = sum((r['Valor'] or 0) for r in data if r['Situacao']!='Recebida')
        recebidas = sum((r['ValorPago'] or r['Valor'] or 0) for r in data if r['Situacao']=='Recebida')
        conn.close()
        return jsonify({'rows': data, 'totais': {
            'total_aberto': round(abertas,2), 'total_recebido': round(recebidas,2),
            'total_geral': round(abertas+recebidas,2), 'qtd': len(data)
        }})

    # ── 4. FLUXO DE CAIXA ─────────────────────────────────────────────────────
    if tipo == 'fluxo_caixa':
        ids = vei_ids_filtrados()
        sql = """
            SELECT m.ID, m.NLancamento, m.DataMovimento, m.Valor, m.Tipo,
                   m.SubTipo, m.Origem, m.Descricao,
                   p.Portador as NomePortador,
                   v.Placa, v.Modelo, v.TipoVeiculo, v.Segmento
            FROM mov_caixa_banco m
            LEFT JOIN portadores p ON m.IdPortador = p.ID
            LEFT JOIN veiculos v ON m.IdVeiculo = v.ID
            WHERE 1=1
        """
        params = []
        if ids:       sql += f" AND (m.IdVeiculo IN ({ph(ids)}) OR m.IdVeiculo IS NULL)"; params += ids
        if dt_ini:    sql += " AND m.DataMovimento>=?"; params.append(dt_ini)
        if dt_fim:    sql += " AND m.DataMovimento<=?"; params.append(dt_fim)
        if tipo_mv:   sql += " AND m.Tipo=?";           params.append(tipo_mv)
        if subtipo_mv:sql += " AND m.SubTipo=?";        params.append(subtipo_mv)
        if portador:  sql += " AND m.IdPortador=?";     params.append(int(portador))
        if origem:    sql += " AND m.Origem=?";         params.append(origem)
        sql += " ORDER BY m.DataMovimento, m.ID"
        rows = c.execute(sql, params).fetchall()
        data = [dict(r) for r in rows]
        # Saldo acumulado
        saldo = 0.0
        for r in data:
            saldo += r['Valor'] if r['Tipo']=='Receita' else -r['Valor']
            r['saldo_acum'] = round(saldo, 2)
        total_rec = sum(r['Valor'] for r in data if r['Tipo']=='Receita')
        total_dsp = sum(r['Valor'] for r in data if r['Tipo']=='Despesa')
        conn.close()
        return jsonify({'rows': data, 'totais': {
            'total_receita': round(total_rec,2), 'total_despesa': round(total_dsp,2),
            'saldo_final': round(total_rec-total_dsp,2), 'qtd': len(data)
        }})

    # ── 5. RESUMO DE FINANCIAMENTOS ────────────────────────────────────────────
    if tipo == 'financiamentos':
        ids = vei_ids_filtrados()
        sql = f"""
            SELECT v.ID as VeiculoID, v.Placa, v.Modelo, v.TipoVeiculo, v.Segmento,
                   v.ValorNF,
                   cf.ID as ContratoID, cf.NContrato, cf.Banco, cf.JurosEfetivos, cf.Status as StatusContrato,
                   COUNT(pf.ID) as TotalParcelas,
                   SUM(pf.VlrPrincipal) as TotalPrincipal,
                   SUM(pf.Juros) as TotalJuros,
                   SUM(pf.TotalParcela) as TotalFinanciado,
                   SUM(CASE WHEN pf.Situacao='Paga' THEN pf.TotalParcela ELSE 0 END) as TotalPago,
                   SUM(CASE WHEN pf.Situacao!='Paga' THEN pf.TotalParcela ELSE 0 END) as TotalAberto,
                   SUM(CASE WHEN pf.Situacao='Paga' THEN 1 ELSE 0 END) as ParcelasPagas,
                   SUM(CASE WHEN pf.Situacao!='Paga' THEN 1 ELSE 0 END) as ParcelasAbertas
            FROM parcelas_financiamento pf
            JOIN veiculos v ON pf.ID_Veiculo = v.ID
            JOIN contratos_financiamento cf ON pf.IDContrato = cf.ID
            WHERE 1=1
        """
        params = []
        if ids:        sql += f" AND v.ID IN ({ph(ids)})";          params += ids
        if contrato_id:sql += " AND pf.IDContrato=?";               params.append(int(contrato_id))
        if situacao:   sql += " AND cf.Status=?";                   params.append(situacao)
        sql += " GROUP BY v.ID, cf.ID ORDER BY cf.NContrato, v.Placa"
        rows = c.execute(sql, params).fetchall()
        data = [dict(r) for r in rows]
        for r in data:
            r['PctAmortizado'] = round(r['TotalPago'] / r['TotalFinanciado'] * 100, 1) if r['TotalFinanciado'] else 0
        total_fin  = sum(r['TotalFinanciado'] or 0 for r in data)
        total_pago = sum(r['TotalPago'] or 0 for r in data)
        total_ab   = sum(r['TotalAberto'] or 0 for r in data)
        conn.close()
        return jsonify({'rows': data, 'totais': {
            'total_financiado': round(total_fin,2), 'total_pago': round(total_pago,2),
            'total_aberto': round(total_ab,2), 'qtd': len(data)
        }})

    conn.close()
    return jsonify({'error': f'Tipo de relatório desconhecido: {tipo}'}), 400

@app.route('/api/financiamentos', methods=['GET','POST'])
def financiamentos():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        cf_id = request.args.get('contrato_id')
        sql = """SELECT f.*, v.Placa, v.Modelo, v.Marca, cf.NContrato
                 FROM financiamentos f
                 LEFT JOIN veiculos v ON f.Id_Veiculo=v.ID
                 LEFT JOIN contratos_financiamento cf ON f.Id_Contrato=cf.ID"""
        if cf_id: sql += " WHERE f.Id_Contrato=?"
        c.execute(sql, (cf_id,) if cf_id else ()); return jsonify(fetch_close(c, conn))
    d = request.json
    c.execute("INSERT INTO financiamentos (Id_Veiculo,Id_Implemento,Id_Contrato,AmortizacaoMeses,ValorTotal,VlrParcela,DataVencimento,Obs) VALUES (?,?,?,?,?,?,?,?)",
              (d.get('Id_Veiculo'), d.get('Id_Implemento'), d['Id_Contrato'], d.get('AmortizacaoMeses'),
               d.get('ValorTotal',0), d.get('VlrParcela',0), d.get('DataVencimento'), d.get('Obs','')))
    conn.commit(); id_=c.lastrowid; conn.close(); return jsonify({'id':id_,'message':'Financiamento vinculado'})

# ── GERAR PARCELAS FINANCIAMENTO ─────────────────────────────────────────────
@app.route('/api/financiamentos/gerar_parcelas', methods=['POST'])
def gerar_parcelas_financiamento():
    from datetime import datetime as dt2
    conn = get_db(); c = conn.cursor()
    d = request.json
    id_contrato     = d.get('IDContrato')
    id_veiculo      = d.get('ID_Veiculo')
    valor_principal = float(d.get('ValorPrincipal', 0))
    amort_meses     = int(d.get('AmortizacaoMeses', 1))
    carencia_meses  = int(d.get('CarenciaMeses', 0))
    data_ini        = d.get('DataInicio') or date.today().isoformat()
    taxa_juros      = float(d.get('JurosEfetivos', 0)) / 100
    taxa_credor     = float(d.get('RemuneracaoCredor', 0)) / 100
    taxa_bndes      = float(d.get('RemuneracaoBNDES', 0)) / 100
    taxa_total      = taxa_juros + taxa_credor + taxa_bndes
    tipo_bem        = d.get('TipoBem', 'Veiculo')
    d0 = dt2.strptime(data_ini, '%Y-%m-%d').date()
    parcela_vlr = round(valor_principal / amort_meses, 2) if amort_meses > 0 else valor_principal

    if id_veiculo:
        c.execute("DELETE FROM parcelas_financiamento WHERE IDContrato=? AND ID_Veiculo=?",
                  (id_contrato, id_veiculo))
    else:
        c.execute("DELETE FROM parcelas_financiamento WHERE IDContrato=? AND ID_Veiculo IS NULL",
                  (id_contrato,))

    saldo = valor_principal
    total_geradas = 0

    n_parcelas_car = int(d.get('NParcelasCarencia', carencia_meses) or carencia_meses)
    if n_parcelas_car < 1: n_parcelas_car = carencia_meses if carencia_meses > 0 else 1
    juros_total_car = round(saldo * taxa_total * carencia_meses, 2)
    vlr_juros_car_parcela = round(juros_total_car / n_parcelas_car, 2) if n_parcelas_car > 0 else 0
    data_car = d0
    for i in range(n_parcelas_car):
        venc = data_car + timedelta(days=30*i)
        c.execute(
            "INSERT INTO parcelas_financiamento "
            "(IDContrato,ID_Veiculo,IDdoVI,TipoParcela,Parcela,Vencimento,"
            "VlrPrincipal,Juros,TotalParcela,Situacao,TipoBem) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (id_contrato, id_veiculo, id_veiculo, 'Carencia', i+1, str(venc),
             0, vlr_juros_car_parcela, vlr_juros_car_parcela, 'Aberta', tipo_bem))
        total_geradas += 1

    data_amort = d0 + timedelta(days=30*carencia_meses)  # amortização começa após carência real
    for i in range(amort_meses):
        venc = data_amort + timedelta(days=30*i)
        juros_vlr = round(saldo * taxa_total, 2)
        total = round(parcela_vlr + juros_vlr, 2)
        c.execute(
            "INSERT INTO parcelas_financiamento "
            "(IDContrato,ID_Veiculo,IDdoVI,TipoParcela,Parcela,Vencimento,"
            "VlrPrincipal,Juros,TotalParcela,Situacao,TipoBem) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (id_contrato, id_veiculo, id_veiculo, 'Principal', i+1, str(venc),
             parcela_vlr, juros_vlr, total, 'Aberta', tipo_bem))
        saldo = round(saldo - parcela_vlr, 2)
        total_geradas += 1

    c.execute("SELECT ID FROM financiamentos WHERE Id_Contrato=? AND Id_Veiculo=?",
              (id_contrato, id_veiculo))
    fin_row = c.fetchone()
    if fin_row:
        c.execute("UPDATE financiamentos SET AmortizacaoMeses=?,ValorTotal=?,VlrParcela=?,"
                  "DataVencimento=?,Obs=? WHERE ID=?",
                  (amort_meses, valor_principal, parcela_vlr, data_ini, d.get('Obs',''), fin_row['ID']))
    else:
        c.execute("INSERT INTO financiamentos (Id_Veiculo,Id_Contrato,AmortizacaoMeses,"
                  "ValorTotal,VlrParcela,DataVencimento,Obs) VALUES (?,?,?,?,?,?,?)",
                  (id_veiculo, id_contrato, amort_meses, valor_principal,
                   parcela_vlr, data_ini, d.get('Obs','')))


    # ── Apagar contas_pagar antigas de financiamento deste contrato+veiculo ──
    c.execute("DELETE FROM contas_pagar WHERE IDContrato=? AND ID_Veiculo=? AND Origem=\'Financiamento\'",
              (id_contrato, id_veiculo))

    c.execute("SELECT NContrato, Banco FROM contratos_financiamento WHERE ID=?", (id_contrato,))
    ct_row = c.fetchone()
    ncontrato = ct_row["NContrato"] if ct_row else str(id_contrato)
    banco     = ct_row["Banco"]     if ct_row else ""
    c.execute("SELECT Placa, Modelo, Marca FROM veiculos WHERE ID=?", (id_veiculo,))
    vr = c.fetchone()
    vei_desc = ((vr["Placa"] or "") + " " + (vr["Modelo"] or "")).strip() if vr else str(id_veiculo)

    c.execute("SELECT * FROM parcelas_financiamento WHERE IDContrato=? AND ID_Veiculo=? ORDER BY TipoParcela,Parcela",
              (id_contrato, id_veiculo))
    pf_rows = c.fetchall()
    tot_cp = amort_meses
    for pf in pf_rows:
        tipo_label = "Carencia" if pf["TipoParcela"] == "Carencia" else "Amortizacao"
        total_p = n_parcelas_car if tipo_label == "Carencia" else amort_meses
        desc = ncontrato + " / " + banco + " / " + vei_desc + " — " + tipo_label + " " + str(pf["Parcela"])
        c.execute(
            "INSERT INTO contas_pagar "
            "(Descricao,ID_Veiculo,Parcela,TotalParcelas,Vencimento,Valor,"
            "VlrPrincipal,VlrJuros,IDParcelaFin,IDContrato,Situacao,Origem,Observacao) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (desc, id_veiculo, pf["Parcela"], total_p,
             pf["Vencimento"], pf["TotalParcela"],
             pf["VlrPrincipal"], pf["Juros"],
             pf["ID"], id_contrato, "Aberta", "Financiamento", d.get("Obs","")))

    conn.commit(); conn.close()
    return jsonify({"message": str(total_geradas) + " parcelas criadas no Contas a Pagar", "parcelas": total_geradas})

# ── IMPORTAR PARCELAS DA PLANILHA EXCEL ───────────────────────────────────────

def _resolver_contas_compra(cfg, c):
    """Resolve as contas contábeis para lançamentos de compra de veículo.
    Usa as contas específicas configuradas; fallback para contas genéricas.
    Retorna dict com: imobilizado, fornec_compra, financiamentos,
                      descontos_receber, descontos_obtidos, juros_fin
    """
    def nome(id_conta):
        return _nome_conta(c, id_conta)

    id_imob   = cfg.get('imobilizado')      or cfg.get('clientes_div')
    id_forn   = cfg.get('fornec_compra')    or cfg.get('clientes_loc')
    id_fin    = cfg.get('financiamentos')   or cfg.get('clientes_loc')
    id_drec   = cfg.get('descontos_receber')or cfg.get('rec_multa_jur')
    id_dobt   = cfg.get('descontos_obtidos')or cfg.get('rec_multa_jur')
    id_jfin   = cfg.get('juros_financiamento') or cfg.get('desp_multa_jur')
    return {
        'imobilizado':       (id_imob,  nome(id_imob)  or 'Imobilizado / Estoque de Veículos'),
        'fornec_compra':     (id_forn,  nome(id_forn)  or 'Fornecedores de Veículos a Pagar'),
        'financiamentos':    (id_fin,   nome(id_fin)   or 'Financiamentos a Pagar'),
        'descontos_receber': (id_drec,  nome(id_drec)  or 'Descontos a Receber de Fornecedores'),
        'descontos_obtidos': (id_dobt,  nome(id_dobt)  or 'Descontos Obtidos na Compra'),
        'juros_fin':         (id_jfin,  nome(id_jfin)  or 'Despesas de Juros s/ Financiamento'),
    }


def _lancar_razao_compra_veiculo(c, vei_id, placa, modelo, nf_num, dt_compra,
                                  vlr_nf, vlr_desc, vlr_liq,
                                  cond='Financiado', desc_modalidade='liquido'):
    """Lança no Livro Razão a compra de veículo (NBC TG 27).
    Lógica por modalidade:
      Financiado: D Imobilizado / C Financiamentos a Pagar (valor NF)
      Parcelado:  D Imobilizado / C Fornecedores (valor líquido)
      À Vista mod A (desc a receber):
                  D Imobilizado (liq) + D Descontos a Receber / C Caixa (NF)
      À Vista mod B (pago líquido):
                  D Imobilizado (liq) / C Caixa (liq)
    """
    cfg  = _cfg_contas(c)
    cc   = _resolver_contas_compra(cfg, c)
    desc_op = f"Compra veículo {placa or str(vei_id)} - {modelo} NF {nf_num or 's/n'}"
    vlr_liq_real = vlr_liq if vlr_liq > 0 else vlr_nf
    vlr_nf_real  = vlr_nf  if vlr_nf  > 0 else vlr_liq

    id_imob,  nm_imob  = cc['imobilizado']
    id_forn,  nm_forn  = cc['fornec_compra']
    id_fin,   nm_fin   = cc['financiamentos']
    id_drec,  nm_drec  = cc['descontos_receber']

    if cond == 'Financiado':
        # D Imobilizado / C Financiamentos a Pagar — valor cheio da NF
        entradas = [
            {'dc':'D','id_conta':id_imob,'conta_nome':nm_imob,
             'valor':vlr_nf_real,'subtipo':'Compra',
             'historico':desc_op+' — incorporação ao ativo'},
            {'dc':'C','id_conta':id_fin,'conta_nome':nm_fin,
             'valor':vlr_nf_real,'subtipo':'FornecedorPagar',
             'historico':desc_op+' — financiamento a pagar'},
        ]
    elif cond == 'Parcelado':
        # D Imobilizado / C Fornecedores — valor líquido
        entradas = [
            {'dc':'D','id_conta':id_imob,'conta_nome':nm_imob,
             'valor':vlr_liq_real,'subtipo':'Compra',
             'historico':desc_op+' — custo de aquisição'},
            {'dc':'C','id_conta':id_forn,'conta_nome':nm_forn,
             'valor':vlr_liq_real,'subtipo':'FornecedorPagar',
             'historico':desc_op+' — obrigação parcelada'},
        ]
    else:
        # À Vista
        if vlr_desc and vlr_desc > 0 and desc_modalidade == 'receber':
            # Mod A: D Imob (liq) + D Descontos Receber / C Caixa (NF)
            entradas = [
                {'dc':'D','id_conta':id_imob,'conta_nome':nm_imob,
                 'valor':vlr_liq_real,'subtipo':'Compra',
                 'historico':desc_op+' — custo líquido do ativo'},
                {'dc':'D','id_conta':id_drec,'conta_nome':nm_drec,
                 'valor':vlr_desc,'subtipo':'DescontoReceber',
                 'historico':desc_op+f' — desconto a receber R$ {vlr_desc:.2f}'},
                {'dc':'C','id_conta':id_forn,'conta_nome':nm_forn,
                 'valor':vlr_nf_real,'subtipo':'FornecedorPagar',
                 'historico':desc_op+' — saída pelo valor da NF'},
            ]
        else:
            # Mod B ou sem desconto: D Imob / C Caixa — valor líquido
            entradas = [
                {'dc':'D','id_conta':id_imob,'conta_nome':nm_imob,
                 'valor':vlr_liq_real,'subtipo':'Compra',
                 'historico':desc_op+' — custo de aquisição'},
                {'dc':'C','id_conta':id_forn,'conta_nome':nm_forn,
                 'valor':vlr_liq_real,'subtipo':'FornecedorPagar',
                 'historico':desc_op+' — saída pelo valor pago'},
            ]
    _lancar_razao(c, None, f"CPV{vei_id:04d}", dt_compra,
                  entradas, 'Compra', id_veiculo=vei_id,
                  n_contrato=placa or str(vei_id))

@app.route('/api/financiamentos/gerar_parcelas_excel', methods=['POST'])
def gerar_parcelas_excel():
    """
    Importa parcelas de planilha para 1 ou múltiplos veículos.

    Payload pode ser:
      - Modo clássico (1 veículo): { IDContrato, ID_Veiculo, parcelas:[...] }
      - Modo multi-veículo:        { IDContrato, veiculos:[{id,valor},...], parcelas:[...] }

    Rateio híbrido:
      - Se parcelas tiverem coluna 'placa' preenchida → valores exatos por veículo (Opção B)
      - Caso contrário → rateio proporcional pelo valor de cada veículo (Opção A)
    """
    conn = get_db(); c = conn.cursor()
    d = request.json
    id_contrato = d.get('IDContrato')
    obs         = d.get('Obs', '')
    parcelas    = d.get('parcelas', [])

    if not parcelas:
        conn.close()
        return jsonify({"error": "Nenhuma parcela informada"}), 400

    # Buscar contrato
    c.execute("SELECT * FROM contratos_financiamento WHERE ID=?", (id_contrato,))
    contrato = c.fetchone()
    if not contrato:
        conn.close()
        return jsonify({"error": "Contrato não encontrado"}), 404

    # ── Montar lista de veículos a processar ─────────────────────────────────
    veiculos_payload = d.get('veiculos', [])  # [{id, valor}, ...]
    id_veiculo_unico = d.get('ID_Veiculo')    # modo legado (1 veículo)

    if veiculos_payload:
        veics_list = []
        for vp in veiculos_payload:
            vid = int(vp.get('id') or 0)
            if not vid: continue
            c.execute("SELECT * FROM veiculos WHERE ID=?", (vid,))
            vrow = c.fetchone()
            if vrow:
                veics_list.append({
                    'id'   : vid,
                    'valor': float(vp.get('valor') or vrow['Valor'] or 0),
                    'placa': vrow['Placa'] or '',
                    'label': ((vrow['Marca'] or '') + ' ' + (vrow['Modelo'] or '')).strip(),
                })
    elif id_veiculo_unico:
        c.execute("SELECT * FROM veiculos WHERE ID=?", (id_veiculo_unico,))
        vrow = c.fetchone()
        veics_list = [{
            'id'   : id_veiculo_unico,
            'valor': float(vrow['Valor'] or 0) if vrow else 0,
            'placa': vrow['Placa'] or '' if vrow else '',
            'label': ((vrow['Marca'] or '') + ' ' + (vrow['Modelo'] or '')).strip() if vrow else '',
        }]
    else:
        conn.close()
        return jsonify({"error": "Nenhum veículo informado"}), 400

    if not veics_list:
        conn.close()
        return jsonify({"error": "Nenhum veículo válido encontrado"}), 400

    # ── Detectar modo de rateio ───────────────────────────────────────────────
    # Verifica se alguma parcela tem coluna 'placa' preenchida
    placas_na_planilha = set(
        str(p.get('placa','')).strip().upper()
        for p in parcelas if str(p.get('placa','')).strip()
    )
    placas_veics = {v['placa'].upper() for v in veics_list if v['placa']}

    modo_por_placa = bool(placas_na_planilha & placas_veics)  # interseção não-vazia

    total_geradas = 0

    if modo_por_placa:
        # ── MODO B: valores exatos por placa ─────────────────────────────────
        # Agrupar parcelas por placa
        from collections import defaultdict
        parc_por_placa = defaultdict(list)
        parc_sem_placa = []
        for p in parcelas:
            plc = str(p.get('placa','')).strip().upper()
            if plc and plc in placas_veics:
                parc_por_placa[plc].append(p)
            else:
                parc_sem_placa.append(p)

        for vei in veics_list:
            plc_key = vei['placa'].upper()
            parc_vei = parc_por_placa.get(plc_key, [])
            if not parc_vei and parc_sem_placa:
                # Fallback: distribuir parcelas sem placa para veículos sem match
                parc_vei = parc_sem_placa

            c.execute("DELETE FROM parcelas_financiamento WHERE IDContrato=? AND ID_Veiculo=?",
                      (id_contrato, vei['id']))
            c.execute("DELETE FROM contas_pagar WHERE IDContrato=? AND ID_Veiculo=? AND Origem='Financiamento'",
                      (id_contrato, vei['id']))

            total_parcelas = len(parc_vei)
            for i, p in enumerate(parc_vei):
                principal  = float(p.get('principal', 0) or 0)
                juros      = float(p.get('juros', 0) or 0)
                total_vlr  = float(p.get('total', 0) or (principal + juros))
                vencimento = str(p.get('vencimento', '') or '')
                parc_str   = str(p.get('parcela', i+1)).lower()
                tipo       = 'Carencia' if parc_str.startswith('car') else 'Principal'
                if principal == 0 and juros > 0: tipo = 'Carencia'

                c.execute("""INSERT INTO parcelas_financiamento
                    (IDContrato,ID_Veiculo,IDdoVI,TipoParcela,Parcela,Vencimento,
                     VlrPrincipal,Juros,TotalParcela,Situacao,TipoBem)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (id_contrato, vei['id'], vei['id'], tipo, i+1,
                     vencimento, principal, juros, total_vlr, 'Aberta', 'Veiculo'))
                parc_id = c.lastrowid

                desc = (f"{contrato['NContrato']} / {contrato['Banco']} / "
                        f"{vei['placa'] or vei['label']} — {tipo} {i+1}")
                c.execute("""INSERT INTO contas_pagar
                    (Descricao,ID_Veiculo,IDParcelaFin,IDContrato,Parcela,TotalParcelas,
                     Vencimento,Valor,VlrPrincipal,VlrJuros,Situacao,Origem,Observacao)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (desc, vei['id'], parc_id, id_contrato, i+1, total_parcelas,
                     vencimento, total_vlr, principal, juros, 'Aberta', 'Financiamento', obs))
                total_geradas += 1

            # Marcar veículo como vinculado
            c.execute("UPDATE veiculos SET StatusFin='Vinculado', IDContrato=? WHERE ID=?",
                      (id_contrato, vei['id']))

            # ── Livro Razão — Compra via Financiamento (Modo B — por placa) ──
            try:
                # Proteção 3: verificar se já existe lançamento CPV para este veículo
                nl_b = f"CPV{vei['id']:04d}"
                c.execute("SELECT ID FROM livro_razao WHERE NLancamento=? LIMIT 1", (nl_b,))
                if not c.fetchone():
                    c.execute("SELECT Placa,Modelo,NF,DataFaturamento,Valor,ValorNF,VlrDesconto FROM veiculos WHERE ID=?",
                              (vei['id'],))
                    rv = c.fetchone()
                    if rv:
                        _vlr_nf_b   = float(rv['ValorNF'] or 0)
                        _vlr_desc_b = float(rv['VlrDesconto'] or 0)
                        _vlr_liq_b  = float(rv['Valor'] or 0)
                        if _vlr_nf_b == 0: _vlr_nf_b = _vlr_liq_b
                        # Fallback 1: DataFaturamento do veículo
                        _dt_b = parse_br_date(rv['DataFaturamento'] or '')
                        # Fallback 2: DataOperacao do contrato
                        if not _dt_b:
                            c.execute("SELECT DataOperacao FROM contratos_financiamento WHERE ID=?", (id_contrato,))
                            ct_dt = c.fetchone()
                            _dt_b = parse_br_date(ct_dt['DataOperacao'] or '') if ct_dt else ''
                        # Fallback 3: primeira parcela do veículo
                        if not _dt_b:
                            c.execute("SELECT MIN(Vencimento) FROM parcelas_financiamento WHERE IDContrato=? AND ID_Veiculo=?",
                                      (id_contrato, vei['id']))
                            r_v = c.fetchone()
                            _dt_b = parse_br_date(r_v[0] or '') if r_v else ''
                        if not _dt_b:
                            _dt_b = date.today().isoformat()
                        _lancar_razao_compra_veiculo(
                            c, vei['id'], rv['Placa'], rv['Modelo'], rv['NF'],
                            _dt_b, _vlr_nf_b, _vlr_desc_b, _vlr_liq_b)
            except Exception as _e_b:
                pass  # não bloqueia geração de parcelas por erro de razão

    else:
        # ── MODO A: rateio proporcional pelo valor do veículo ────────────────
        valor_total_veics = sum(v['valor'] for v in veics_list)
        if valor_total_veics <= 0:
            # Rateio igualitário se não houver valores
            for v in veics_list:
                v['valor'] = 1.0
            valor_total_veics = float(len(veics_list))

        for vei in veics_list:
            pct = vei['valor'] / valor_total_veics  # peso proporcional

            c.execute("DELETE FROM parcelas_financiamento WHERE IDContrato=? AND ID_Veiculo=?",
                      (id_contrato, vei['id']))
            c.execute("DELETE FROM contas_pagar WHERE IDContrato=? AND ID_Veiculo=? AND Origem='Financiamento'",
                      (id_contrato, vei['id']))

            total_parcelas = len(parcelas)
            for i, p in enumerate(parcelas):
                principal  = round(float(p.get('principal', 0) or 0) * pct, 2)
                juros      = round(float(p.get('juros', 0) or 0) * pct, 2)
                total_vlr  = round(float(p.get('total', 0) or 0) * pct, 2) or round(principal + juros, 2)
                vencimento = str(p.get('vencimento', '') or '')
                parc_str   = str(p.get('parcela', i+1)).lower()
                tipo       = 'Carencia' if parc_str.startswith('car') else 'Principal'
                if float(p.get('principal', 0) or 0) == 0 and float(p.get('juros', 0) or 0) > 0:
                    tipo = 'Carencia'

                c.execute("""INSERT INTO parcelas_financiamento
                    (IDContrato,ID_Veiculo,IDdoVI,TipoParcela,Parcela,Vencimento,
                     VlrPrincipal,Juros,TotalParcela,Situacao,TipoBem)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (id_contrato, vei['id'], vei['id'], tipo, i+1,
                     vencimento, principal, juros, total_vlr, 'Aberta', 'Veiculo'))
                parc_id = c.lastrowid

                desc = (f"{contrato['NContrato']} / {contrato['Banco']} / "
                        f"{vei['placa'] or vei['label']} — {tipo} {i+1} "
                        f"({pct*100:.1f}%)")
                c.execute("""INSERT INTO contas_pagar
                    (Descricao,ID_Veiculo,IDParcelaFin,IDContrato,Parcela,TotalParcelas,
                     Vencimento,Valor,VlrPrincipal,VlrJuros,Situacao,Origem,Observacao)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (desc, vei['id'], parc_id, id_contrato, i+1, total_parcelas,
                     vencimento, total_vlr, principal, juros, 'Aberta', 'Financiamento', obs))
                total_geradas += 1

            # Marcar veículo como vinculado
            c.execute("UPDATE veiculos SET StatusFin='Vinculado', IDContrato=? WHERE ID=?",
                      (id_contrato, vei['id']))

            # ── Livro Razão — Compra via Financiamento (Modo A — rateio) ─────
            try:
                # Proteção 3: verificar se já existe lançamento CPV para este veículo
                nl_a = f"CPV{vei['id']:04d}"
                c.execute("SELECT ID FROM livro_razao WHERE NLancamento=? LIMIT 1", (nl_a,))
                if not c.fetchone():
                    c.execute("SELECT Placa,Modelo,NF,DataFaturamento,Valor,ValorNF,VlrDesconto FROM veiculos WHERE ID=?",
                              (vei['id'],))
                    rv = c.fetchone()
                    if rv:
                        _vlr_nf_a   = float(rv['ValorNF'] or 0)
                        _vlr_desc_a = float(rv['VlrDesconto'] or 0)
                        _vlr_liq_a  = float(rv['Valor'] or 0)
                        if _vlr_nf_a == 0: _vlr_nf_a = _vlr_liq_a
                        # Fallback 1: DataFaturamento do veículo
                        _dt_a = parse_br_date(rv['DataFaturamento'] or '')
                        # Fallback 2: DataOperacao do contrato
                        if not _dt_a:
                            c.execute("SELECT DataOperacao FROM contratos_financiamento WHERE ID=?", (id_contrato,))
                            ct_dt = c.fetchone()
                            _dt_a = parse_br_date(ct_dt['DataOperacao'] or '') if ct_dt else ''
                        # Fallback 3: primeira parcela do veículo
                        if not _dt_a:
                            c.execute("SELECT MIN(Vencimento) FROM parcelas_financiamento WHERE IDContrato=? AND ID_Veiculo=?",
                                      (id_contrato, vei['id']))
                            r_v = c.fetchone()
                            _dt_a = parse_br_date(r_v[0] or '') if r_v else ''
                        if not _dt_a:
                            _dt_a = date.today().isoformat()
                        _lancar_razao_compra_veiculo(
                            c, vei['id'], rv['Placa'], rv['Modelo'], rv['NF'],
                            _dt_a, _vlr_nf_a, _vlr_desc_a, _vlr_liq_a)
            except Exception as _e_a:
                pass  # não bloqueia geração de parcelas por erro de razão

    # ── Crédito bancário por placa: 1 lançamento por veículo — D Portador / C Financiamentos a Pagar
    # Só lança se o contrato tiver IdContaCreditoFin configurado
    c.execute("SELECT IdContaCreditoFin, VlrCreditado, DataCreditoBancario, NContrato, Banco FROM contratos_financiamento WHERE ID=?", (id_contrato,))
    ct_cred = c.fetchone()
    if ct_cred and ct_cred['IdContaCreditoFin']:
        id_portador_cred  = ct_cred['IdContaCreditoFin']
        dt_cred           = (ct_cred['DataCreditoBancario'] or '')[:10] or date.today().isoformat()
        cfg_cred          = _cfg_contas(c)
        cc_fin_cred       = _resolver_contas_compra(cfg_cred, c)
        id_fin_cc, nm_fin = cc_fin_cred['financiamentos']
        c.execute("SELECT Portador, Banco FROM portadores WHERE ID=?", (id_portador_cred,))
        _port_row = c.fetchone()
        nm_portador = (_port_row['Portador'] + (' — ' + _port_row['Banco'] if _port_row['Banco'] else '')) if _port_row else 'Portador/Banco'

        # Um lançamento por veículo usando o ValorNF de cada placa
        for _idx, vei in enumerate(veics_list, 1):
            c.execute("SELECT ValorNF, Valor, Placa, Modelo FROM veiculos WHERE ID=?", (vei['id'],))
            rv_c = c.fetchone()
            if not rv_c: continue
            vlr_vei = float(rv_c['ValorNF'] or rv_c['Valor'] or 0)
            if vlr_vei <= 0: continue

            nl_vei = f"CRF{id_contrato:04d}-{_idx:02d}"
            # Anti-duplicata por placa
            c.execute("SELECT ID FROM mov_caixa_banco WHERE NLancamento=? LIMIT 1", (nl_vei,))
            if c.fetchone(): continue

            desc_vei = f"Crédito fin. {ct_cred['NContrato']} — {ct_cred['Banco']} / {rv_c['Placa']}"

            # 1) Caixa/Banco com IdVeiculo
            c.execute("""INSERT INTO mov_caixa_banco
                         (NLancamento,DataMovimento,Valor,IdPortador,FormaDePgto,
                          Descricao,Tipo,SubTipo,Origem,IdVeiculo)
                         VALUES (?,?,?,?,?,?,?,?,?,?)""",
                      (nl_vei, dt_cred, vlr_vei, id_portador_cred,
                       'Financiamento', desc_vei, 'Receita',
                       'CreditoFinanciamento', 'Financiamento', vei['id']))
            id_mov_vei = c.lastrowid

            # 2) Livro Razão: D Portador / C Financiamentos a Pagar
            entradas_vei = [
                {'dc':'D','id_conta':None,'conta_nome':nm_portador,
                 'valor':vlr_vei,'subtipo':'CreditoFinanciamento',
                 'historico':desc_vei+' — entrada na conta'},
                {'dc':'C','id_conta':id_fin_cc,'conta_nome':nm_fin,
                 'valor':vlr_vei,'subtipo':'FinanciamentosPagar',
                 'historico':desc_vei+' — passivo assumido'},
            ]
            _lancar_razao(c, id_mov_vei, nl_vei, dt_cred,
                          entradas_vei, 'Financiamento',
                          id_contrato=id_contrato, n_contrato=ct_cred['NContrato'])

    conn.commit(); conn.close()

    modo_str = "por placa (valores exatos)" if modo_por_placa else f"rateio proporcional ({len(veics_list)} veículos)"
    return jsonify({
        "message": (f"{total_geradas} parcelas geradas para {len(veics_list)} veículo(s) — {modo_str}"),
        "parcelas": total_geradas,
        "veiculos": len(veics_list),
        "modo": "por_placa" if modo_por_placa else "rateio"
    })


# ── PARCELAS FINANCIAMENTO ────────────────────────────────────────────────────