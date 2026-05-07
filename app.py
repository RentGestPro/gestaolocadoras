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
        # Módulo Peças e Serviços (v18)
        ("_create_manut_pecas", "_", """CREATE TABLE IF NOT EXISTS manut_pecas (
            ID INTEGER PRIMARY KEY AUTOINCREMENT,
            SKU TEXT DEFAULT '',
            RefFabricante TEXT DEFAULT '',
            Descricao TEXT NOT NULL,
            Marca TEXT DEFAULT '',
            Categoria TEXT DEFAULT '',
            Unidade TEXT DEFAULT 'UN',
            ValorReferencia REAL DEFAULT 0,
            VidaUtilKm REAL DEFAULT 0,
            VidaUtilDias INTEGER DEFAULT 0,
            Compatibilidade TEXT DEFAULT '',
            CompatibilidadeModelos TEXT DEFAULT '',
            Qualidade TEXT DEFAULT '',
            ObsTecnicas TEXT DEFAULT '',
            Ativo INTEGER DEFAULT 1,
            CreatedAt TEXT DEFAULT CURRENT_TIMESTAMP
        )"""),
        ("_create_manut_servicos", "_", """CREATE TABLE IF NOT EXISTS manut_servicos (
            ID INTEGER PRIMARY KEY AUTOINCREMENT,
            Codigo TEXT DEFAULT '',
            Nome TEXT NOT NULL,
            Categoria TEXT DEFAULT '',
            Descricao TEXT DEFAULT '',
            TempoEstimadoH REAL DEFAULT 0,
            ValorMO REAL DEFAULT 0,
            IntervaloKm REAL DEFAULT 0,
            Compatibilidade TEXT DEFAULT '',
            Checklist TEXT DEFAULT '',
            Ativo INTEGER DEFAULT 1,
            CreatedAt TEXT DEFAULT CURRENT_TIMESTAMP
        )"""),
        ("_create_manut_servico_pecas", "_", """CREATE TABLE IF NOT EXISTS manut_servico_pecas (
            ID INTEGER PRIMARY KEY AUTOINCREMENT,
            ID_Servico INTEGER NOT NULL,
            ID_Peca INTEGER NOT NULL,
            Quantidade REAL DEFAULT 1,
            FOREIGN KEY (ID_Servico) REFERENCES manut_servicos(ID),
            FOREIGN KEY (ID_Peca) REFERENCES manut_pecas(ID)
        )"""),
        ("manut_pecas", "Qualidade", "ALTER TABLE manut_pecas ADD COLUMN Qualidade TEXT DEFAULT ''"),
        ("manut_os_pecas", "ID_Peca", "ALTER TABLE manut_os_pecas ADD COLUMN ID_Peca INTEGER DEFAULT NULL"),
        ("manut_tipos", "IdContaContabilDespesa",    "ALTER TABLE manut_tipos ADD COLUMN IdContaContabilDespesa INTEGER DEFAULT NULL"),
        ("manut_tipos", "IdContaContabilFornecedor",  "ALTER TABLE manut_tipos ADD COLUMN IdContaContabilFornecedor INTEGER DEFAULT NULL"),
        ("manut_tipos", "GeraOS",                    "ALTER TABLE manut_tipos ADD COLUMN GeraOS INTEGER DEFAULT 1"),
        ("manut_tipos", "EhDocumento",               "ALTER TABLE manut_tipos ADD COLUMN EhDocumento INTEGER DEFAULT 0"),
        ("manut_tipos", "GeraCP",                    "ALTER TABLE manut_tipos ADD COLUMN GeraCP INTEGER DEFAULT 1"),
        ("manut_ordens", "StatusFinanceiro",  "ALTER TABLE manut_ordens ADD COLUMN StatusFinanceiro TEXT DEFAULT ''"),
        ("manut_ordens", "VencimentoCP",       "ALTER TABLE manut_ordens ADD COLUMN VencimentoCP TEXT DEFAULT NULL"),
        ("manut_ordens", "NFDados",            "ALTER TABLE manut_ordens ADD COLUMN NFDados TEXT DEFAULT ''"),
        ("manut_ordens", "ID_Veiculo_Placa",   ""),
        ("_create_manut_os_nfs", "_", """CREATE TABLE IF NOT EXISTS manut_os_nfs (
            ID INTEGER PRIMARY KEY AUTOINCREMENT,
            ID_OS INTEGER NOT NULL,
            Tipo TEXT DEFAULT 'Unica',
            NumNF TEXT DEFAULT '',
            DataEmissao TEXT,
            Valor REAL DEFAULT 0,
            NomeArquivo TEXT DEFAULT '',
            Dados TEXT DEFAULT '',
            CreatedAt TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (ID_OS) REFERENCES manut_ordens(ID)
        )"""),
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
        ("_create_checklist_templates", "_", """CREATE TABLE IF NOT EXISTS checklist_templates (ID INTEGER PRIMARY KEY AUTOINCREMENT, Nome TEXT NOT NULL, Descricao TEXT DEFAULT '', TipoVeiculo TEXT DEFAULT '', Segmento TEXT DEFAULT '', Modelo TEXT DEFAULT '', Ativo INTEGER DEFAULT 1, CreatedAt TEXT DEFAULT CURRENT_TIMESTAMP)"""),
        ("_create_checklist_secoes", "_", """CREATE TABLE IF NOT EXISTS checklist_secoes (ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Template INTEGER NOT NULL, Nome TEXT NOT NULL, Ordem INTEGER DEFAULT 0, FOREIGN KEY (ID_Template) REFERENCES checklist_templates(ID))"""),
        ("_create_checklist_itens", "_", """CREATE TABLE IF NOT EXISTS checklist_itens (ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Secao INTEGER NOT NULL, Descricao TEXT NOT NULL, Tipo TEXT DEFAULT 'ok_nok', Obrigatorio INTEGER DEFAULT 1, Ordem INTEGER DEFAULT 0, FOREIGN KEY (ID_Secao) REFERENCES checklist_secoes(ID))"""),
        ("_create_checklist_execucoes", "_", """CREATE TABLE IF NOT EXISTS checklist_execucoes (ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Template INTEGER NOT NULL, ID_Contrato INTEGER, ID_Veiculo INTEGER, Tipo TEXT DEFAULT 'Entrega', DataExecucao TEXT, KmAtual REAL DEFAULT 0, Combustivel TEXT DEFAULT '', NomeCliente TEXT DEFAULT '', Assinatura TEXT DEFAULT '', Status TEXT DEFAULT 'Pendente', Observacoes TEXT DEFAULT '', CreatedAt TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY (ID_Template) REFERENCES checklist_templates(ID))"""),
        ("_create_checklist_respostas", "_", """CREATE TABLE IF NOT EXISTS checklist_respostas (ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Execucao INTEGER NOT NULL, ID_Item INTEGER NOT NULL, Resposta TEXT DEFAULT '', Observacao TEXT DEFAULT '', Foto TEXT DEFAULT '', FOREIGN KEY (ID_Execucao) REFERENCES checklist_execucoes(ID))"""),
        ("_create_checklist_danos", "_", """CREATE TABLE IF NOT EXISTS checklist_danos (
            ID INTEGER PRIMARY KEY AUTOINCREMENT,
            ID_Execucao INTEGER NOT NULL,
            Vista TEXT NOT NULL,
            PosX REAL DEFAULT 0,
            PosY REAL DEFAULT 0,
            Tipo TEXT DEFAULT 'Risco',
            Descricao TEXT DEFAULT '',
            Foto TEXT DEFAULT '',
            FOREIGN KEY (ID_Execucao) REFERENCES checklist_execucoes(ID)
        )"""),
        ("_create_frota_r1","_","""CREATE TABLE IF NOT EXISTS frota_produtos_r1 (
            ID INTEGER PRIMARY KEY AUTOINCREMENT,
            Codigo TEXT NOT NULL,
            Descricao TEXT DEFAULT '',
            Fator REAL DEFAULT 1,
            FatorHecto REAL DEFAULT 0,
            Versao INTEGER DEFAULT 1,
            UpdatedAt TEXT DEFAULT CURRENT_TIMESTAMP
        )"""),
        ("_create_frota_r1_idx","_","CREATE UNIQUE INDEX IF NOT EXISTS idx_frota_r1_cod ON frota_produtos_r1(Codigo)"),
        ("vendas_frota","ValorNF","ALTER TABLE vendas_frota ADD COLUMN ValorNF REAL DEFAULT 0"),
        ("contas_receber","TipoVenda","ALTER TABLE contas_receber ADD COLUMN TipoVenda TEXT DEFAULT 'Normal'"),
                ("_ca_dias_atraso","_","ALTER TABLE contratos_aluguel ADD COLUMN DiasAtraso INTEGER DEFAULT 0"),
        ("_ca_status_atraso","_","ALTER TABLE contratos_aluguel ADD COLUMN StatusAtraso TEXT DEFAULT NULL"),
        ("_ca_justif_atraso","_","ALTER TABLE contratos_aluguel ADD COLUMN JustificativaAtraso TEXT DEFAULT NULL"),
                ("_cf_diario","_","CREATE TABLE IF NOT EXISTS contratos_frota_diario (ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Contrato INTEGER, Data TEXT, VolumeDia REAL DEFAULT 0, ValorDia REAL DEFAULT 0, MesReferencia TEXT, DataImportacao TEXT)"),
                ("_cfg_email_copia","_","ALTER TABLE config_empresa ADD COLUMN EmailCopiaInterna TEXT DEFAULT ''"),
        ("_nd_log","_","CREATE TABLE IF NOT EXISTS nota_debito_log (ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Contrato INTEGER, NContratoAluguel TEXT, NomeCliente TEXT, Mes INTEGER, Ano INTEGER, NumNota TEXT, DataEnvio TEXT, EmailDestinatario TEXT, EmailCC TEXT, EmailCopiaInterna TEXT, Status TEXT, MensagemErro TEXT, QtdPDFs INTEGER DEFAULT 1)"),
        ("_create_contratos_frota","_","""CREATE TABLE IF NOT EXISTS contratos_frota (
            ID INTEGER PRIMARY KEY AUTOINCREMENT,
            NContrato TEXT NOT NULL UNIQUE,
            ID_Cliente INTEGER NOT NULL,
            DataInicio TEXT NOT NULL,
            DataFim TEXT NOT NULL,
            ValorPorUnidade REAL DEFAULT 0,
            TipoMedicao TEXT DEFAULT 'HL',
            Status TEXT DEFAULT 'Ativo',
            Observacoes TEXT DEFAULT '',
            CreatedAt TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(ID_Cliente) REFERENCES clientes(ID)
        )"""),
        ("_create_contratos_frota_filiais","_","""CREATE TABLE IF NOT EXISTS contratos_frota_filiais (
            ID INTEGER PRIMARY KEY AUTOINCREMENT,
            ID_Contrato INTEGER NOT NULL,
            CodFilial TEXT NOT NULL,
            FOREIGN KEY(ID_Contrato) REFERENCES contratos_frota(ID)
        )"""),
        ("_create_contratos_frota_veiculos","_","""CREATE TABLE IF NOT EXISTS contratos_frota_veiculos (
            ID INTEGER PRIMARY KEY AUTOINCREMENT,
            ID_Contrato INTEGER NOT NULL,
            ID_Veiculo INTEGER NOT NULL,
            CapacidadeNominal REAL DEFAULT 0,
            AnoFabricacao INTEGER DEFAULT 0,
            Ativo INTEGER DEFAULT 1,
            DataVinculo TEXT DEFAULT CURRENT_TIMESTAMP,
            DataDesvinculo TEXT DEFAULT NULL,
            FOREIGN KEY(ID_Contrato) REFERENCES contratos_frota(ID),
            FOREIGN KEY(ID_Veiculo) REFERENCES veiculos(ID)
        )"""),
        ("_create_contratos_frota_medicoes","_","""CREATE TABLE IF NOT EXISTS contratos_frota_medicoes (
            ID INTEGER PRIMARY KEY AUTOINCREMENT,
            ID_Contrato INTEGER NOT NULL,
            MesReferencia TEXT NOT NULL,
            VolumeMedido REAL DEFAULT 0,
            ValorTotal REAL DEFAULT 0,
            Status TEXT DEFAULT 'Aberto',
            NumNota TEXT DEFAULT '',
            Vencimento TEXT DEFAULT '',
            Observacao TEXT DEFAULT '',
            DataImportacao TEXT DEFAULT '',
            CreatedAt TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(ID_Contrato) REFERENCES contratos_frota(ID)
        )"""),
        ("_create_contratos_frota_distribuicao","_","""CREATE TABLE IF NOT EXISTS contratos_frota_distribuicao (
            ID INTEGER PRIMARY KEY AUTOINCREMENT,
            ID_Medicao INTEGER NOT NULL,
            ID_VeiculoVinculo INTEGER NOT NULL,
            Placa TEXT DEFAULT '',
            AnoFabricacao INTEGER DEFAULT 0,
            CapNominal REAL DEFAULT 0,
            FatorDep REAL DEFAULT 0,
            CapAjustada REAL DEFAULT 0,
            PesoPct REAL DEFAULT 0,
            ValorVeiculo REAL DEFAULT 0,
            FOREIGN KEY(ID_Medicao) REFERENCES contratos_frota_medicoes(ID)
        )"""),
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

        # Veículos vinculados — quantidade e lista de placas
        c.execute("""SELECT COUNT(DISTINCT pf.ID_Veiculo) as n,
                             GROUP_CONCAT(DISTINCT v.Placa) as placas
                      FROM parcelas_financiamento pf
                      LEFT JOIN veiculos v ON pf.ID_Veiculo = v.ID
                      WHERE pf.IDContrato=? AND pf.ID_Veiculo IS NOT NULL""", (cid,))
        vr = c.fetchone()
        ct['qtde_veiculos'] = vr['n'] if vr else 0
        ct['placas'] = vr['placas'] if (vr and vr['placas']) else ''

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
    banco   = request.args.get('banco','').strip()
    placa   = request.args.get('placa','').strip()
    if cf_id:  sql += " AND pf.IDContrato=?";        params.append(cf_id)
    if vei_id: sql += " AND pf.ID_Veiculo=?";        params.append(vei_id)
    if banco:  sql += " AND cf.Banco=?";             params.append(banco)
    if placa:  sql += " AND v.Placa LIKE ?";         params.append(f"%{placa}%")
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
        c.execute("""SELECT ca.*, cl.Razao NomeCliente,
                            cl.Email EmailCliente, cl.EmailFinanceiro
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



@app.route('/api/contratos_aluguel/<int:id>/verificar_atraso', methods=['POST'])
def verificar_atraso(id):
    """Verifica se há atraso na devolução e retorna dados para o modal de confirmação."""
    d = request.json or {}
    dt_dev_real = d.get('DtHrDevolucaoReal', '')
    conn = get_db(); c = conn.cursor()
    c.execute("""SELECT ca.TipoAluguel, ca.DtHrDevolucaoPrev, ca.VlrPeriodo,
                        ca.VlrPlanoAluguel, ca.VlrProtecao, ca.TaxaServicoPct,
                        ca.FormaPgto, ca.DtVencTitulo
                 FROM contratos_aluguel ca WHERE ca.ID=?""", (id,))
    ct = c.fetchone()
    conn.close()
    if not ct:
        return jsonify({'atraso': False})
    
    tipo = ct['TipoMedicao'] if 'TipoMedicao' in ct.keys() else ct['TipoAluguel']
    tipo = ct['TipoAluguel']
    
    # Only check delay for Diaria/Hora types
    if tipo not in ('Diaria', 'Hora'):
        return jsonify({'atraso': False, 'tipo': tipo})
    
    if not dt_dev_real or not ct['DtHrDevolucaoPrev']:
        return jsonify({'atraso': False})
    
    from datetime import datetime
    try:
        fmt = '%Y-%m-%d %H:%M'
        dt_prev = datetime.strptime(ct['DtHrDevolucaoPrev'][:16], fmt)
        dt_real = datetime.strptime(dt_dev_real[:16], fmt)
        diff = dt_real - dt_prev
        dias = diff.days + (1 if diff.seconds > 0 else 0)
    except:
        return jsonify({'atraso': False})
    
    if dias <= 0:
        return jsonify({'atraso': False})
    
    vlr_diaria = float(ct['VlrPeriodo'] or 0)
    vlr_total  = round(dias * vlr_diaria, 2)
    vlr_plano  = round((ct['VlrPlanoAluguel'] or 0) / (ct['VlrPeriodo'] or 1) * vlr_diaria, 2) if ct['VlrPeriodo'] else 0
    vlr_prot   = round((ct['VlrProtecao'] or 0) / (ct['VlrPeriodo'] or 1) * vlr_diaria, 2) if ct['VlrPeriodo'] else 0
    
    return jsonify({
        'atraso': True,
        'dias': dias,
        'dt_prev': ct['DtHrDevolucaoPrev'],
        'dt_real': dt_dev_real,
        'vlr_diaria': vlr_diaria,
        'vlr_plano': vlr_plano,
        'vlr_protecao': vlr_prot,
        'vlr_total': vlr_total,
        'forma_pgto': ct['FormaPgto'] or 'PIX',
        'dt_venc': ct['DtVencTitulo'] or '',
    })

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
        status_atraso   = d.get('StatusAtraso')    # 'Cobrado' | 'Pendente' | 'Isento'
        justif_atraso   = d.get('JustificativaAtraso', '')
        dias_atraso     = int(d.get('DiasAtraso', 0) or 0)
        c.execute("""UPDATE contratos_aluguel
                     SET Status='Encerrado', DtHrDevolucaoReal=?, MotivoEncerramento=?,
                         DiasAtraso=?, StatusAtraso=?, JustificativaAtraso=?
                     WHERE ID=?""", (dt_dev, obs or 'Todos os veículos devolvidos',
                                        dias_atraso, status_atraso, justif_atraso, id))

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
    # Ensure tables exist
    conn.execute("""CREATE TABLE IF NOT EXISTS nota_debito_log (
        ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Contrato INTEGER,
        NContratoAluguel TEXT, NomeCliente TEXT, Mes INTEGER, Ano INTEGER,
        NumNota TEXT, DataEnvio TEXT, EmailDestinatario TEXT, EmailCC TEXT,
        EmailCopiaInterna TEXT, Status TEXT, MensagemErro TEXT, QtdPDFs INTEGER DEFAULT 1)""")
    try:
        conn.execute("ALTER TABLE config_empresa ADD COLUMN EmailCopiaInterna TEXT DEFAULT ''")
    except: pass
    conn.commit()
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
    email_fin = ca_d.get('EmailFinanceiro','').strip()
    email_pri = ca_d.get('EmailResp','').strip()
    # Primary To: EmailFinanceiro; fallback to Email principal
    email_to = email_fin if email_fin else email_pri
    # CC: if both exist, add Email principal as CC; otherwise empty
    email_cc = email_pri if (email_fin and email_pri and email_pri != email_fin) else ''
    if not email_to: return jsonify({'error':'Cliente sem e-mail cadastrado'}),400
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
        # Build CC once — merge email_cc + copia interna
        email_copia = cfg_d.get('EmailCopiaInterna','').strip()
        cc_final = ', '.join(filter(None, [email_cc, email_copia]))
        if cc_final: msg['Cc'] = cc_final
        msg.attach(MIMEText(corpo, 'plain', 'utf-8'))
        part = MIMEBase('application','pdf')
        part.set_payload(pdf_bytes)
        encoders.encode_base64(part)
        part.add_header('Content-Disposition','attachment',filename=fname)
        msg.attach(part)
        recips = list(filter(None, [email_to] + [e.strip() for e in (cc_final).split(',') if e.strip()]))
        with smtplib.SMTP(smtp_host, smtp_port) as srv:
            srv.ehlo(); srv.starttls(); srv.login(smtp_user, smtp_pass)
            srv.sendmail(smtp_user, recips, msg.as_string())
        # Log success
        conn2 = get_db()
        conn2.execute("""INSERT INTO nota_debito_log
            (ID_Contrato,NContratoAluguel,NomeCliente,Mes,Ano,NumNota,DataEnvio,EmailDestinatario,EmailCC,EmailCopiaInterna,Status,QtdPDFs)
            VALUES(?,?,?,?,?,?,datetime('now'),?,?,?,'Enviado',1)""",
            (id_contrato, ca_d['NContratoAluguel'], ca_d['NomeCliente'], mes, ano,
             num_nota, email_to, email_cc, email_copia))
        conn2.commit(); conn2.close()
        return jsonify({'ok': True, 'enviado_para': email_to, 'cc': email_cc, 'copia_interna': email_copia, 'arquivo': fname})
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        print("SMTP ERROR:", tb)
        # Log failure
        try:
            conn3 = get_db()
            conn3.execute("""INSERT INTO nota_debito_log
                (ID_Contrato,NContratoAluguel,NomeCliente,Mes,Ano,DataEnvio,EmailDestinatario,EmailCC,EmailCopiaInterna,Status,MensagemErro)
                VALUES(?,?,?,?,?,datetime('now'),?,?,?,'Falha',?)""",
                (id_contrato, ca_d.get('NContratoAluguel',''), ca_d.get('NomeCliente',''),
                 mes, ano, email_to, email_cc, cfg_d.get('EmailCopiaInterna',''), str(e)[:500]))
            conn3.commit(); conn3.close()
        except: pass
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
    # Ensure tables exist
    conn.execute("""CREATE TABLE IF NOT EXISTS nota_debito_log (
        ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Contrato INTEGER,
        NContratoAluguel TEXT, NomeCliente TEXT, Mes INTEGER, Ano INTEGER,
        NumNota TEXT, DataEnvio TEXT, EmailDestinatario TEXT, EmailCC TEXT,
        EmailCopiaInterna TEXT, Status TEXT, MensagemErro TEXT, QtdPDFs INTEGER DEFAULT 1)""")
    try:
        conn.execute("ALTER TABLE config_empresa ADD COLUMN EmailCopiaInterna TEXT DEFAULT ''")
    except: pass
    conn.commit()
    try:
        row = conn.execute("SELECT * FROM config_empresa LIMIT 1").fetchone()
        cfg_d = dict(row) if row else {}
    except Exception:
        cfg_d = {}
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
        if not email_to:
            ef = ca_d.get('EmailFinanceiro','').strip()
            ep = ca_d.get('EmailResp','').strip()
            email_to = ef if ef else ep
            if not email_cc and ef and ep and ep != ef:
                email_cc = ep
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
        # Build CC once
        email_copia = cfg_d.get('EmailCopiaInterna','').strip()
        cc_all = ', '.join(filter(None, [email_cc, email_copia]))
        if cc_all: msg['Cc'] = cc_all
        msg.attach(MIMEText(corpo, 'plain', 'utf-8'))
        for fname, pdf_b in pdfs:
            part = MIMEBase('application','pdf')
            part.set_payload(pdf_b)
            encoders.encode_base64(part)
            part.add_header('Content-Disposition','attachment',filename=fname)
            msg.attach(part)
        recips = list(filter(None, [email_to, email_cc, email_copia]))
        with smtplib.SMTP(smtp_host, smtp_port) as srv:
            srv.ehlo(); srv.starttls(); srv.login(smtp_user, smtp_pass)
            srv.sendmail(smtp_user, recips, msg.as_string())
        # Log success for each contract
        conn_log = get_db()
        for id_c in ids:
            conn_log.execute("""INSERT INTO nota_debito_log
                (ID_Contrato,NomeCliente,Mes,Ano,DataEnvio,EmailDestinatario,EmailCC,EmailCopiaInterna,Status,QtdPDFs)
                VALUES(?,?,?,?,datetime('now'),?,?,?,'Enviado',?)""",
                (id_c, cliente_nome, mes, ano, email_to, email_cc, email_copia, len(pdfs)))
        conn_log.commit(); conn_log.close()
        return jsonify({'ok': True, 'enviado_para': email_to, 'cc': cc_all,
                        'qtd_notas': len(pdfs), 'total': total_geral, 'copia_interna': email_copia})
    except Exception as e:
        try:
            conn_log2 = get_db()
            for id_c in ids:
                conn_log2.execute("""INSERT INTO nota_debito_log
                    (ID_Contrato,NomeCliente,Mes,Ano,DataEnvio,EmailDestinatario,EmailCC,EmailCopiaInterna,Status,MensagemErro)
                    VALUES(?,?,?,?,datetime('now'),?,?,?,'Falha',?)""",
                    (id_c, cliente_nome, mes, ano, email_to, email_cc,
                     cfg_d.get('EmailCopiaInterna',''), str(e)[:500]))
            conn_log2.commit(); conn_log2.close()
        except: pass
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


@app.route('/api/aluguel_receber/lote', methods=['POST'])
def receber_aluguel_lote():
    """Baixa múltiplas parcelas de aluguel com UM único lançamento sintético no caixa."""
    conn = get_db(); c = conn.cursor()
    d         = request.json or {}
    ids       = d.get('ids', [])            # lista de IDs de aluguel_receber
    portador  = d.get('portador')
    dt_rec    = d.get('data_recebimento') or date.today().isoformat()
    jmora     = float(d.get('valor_juros', 0) or 0)
    multa     = float(d.get('valor_multa', 0) or 0)
    cc_juros  = d.get('cc_juros')
    cc_multa  = d.get('cc_multa')
    cc_alug   = d.get('cc_aluguel')
    vlr_total_inform = float(d.get('valor_total', 0) or 0)  # valor informado (PIX)

    if not ids:
        conn.close()
        return jsonify({'error': 'Nenhuma parcela informada'}), 400

    # Buscar todas as parcelas
    placeholders = ','.join('?' * len(ids))
    c.execute(f"""SELECT ar.*, cl.Razao NomeCliente, v.Placa
                  FROM aluguel_receber ar
                  LEFT JOIN clientes cl ON ar.ID_Cliente = cl.ID
                  LEFT JOIN veiculos  v  ON ar.ID_Veiculo  = v.ID
                  WHERE ar.ID IN ({placeholders})""", ids)
    parcelas = [dict(row) for row in c.fetchall()]
    if not parcelas:
        conn.close()
        return jsonify({'error': 'Parcelas não encontradas'}), 404

    soma_pend = sum(float(p.get('VlrPendente') or 0) for p in parcelas)
    base = vlr_total_inform if vlr_total_inform > 0 else soma_pend

    # Montar descrição sintética e JSON de detalhes para Observacao
    cliente_nome = parcelas[0].get('NomeCliente') or 'Aluguel'
    placas = list(dict.fromkeys(p.get('Placa') or '' for p in parcelas if p.get('Placa')))
    n_parc = len(parcelas)
    desc_sintetica = f"PIX Aluguel — {cliente_nome} — {n_parc} parcela(s)"

    import time as _time, json as _json
    hora = _time.strftime('%H%M%S')
    nl_lote = f"ALLOTE-{hora}"

    detalhes = []
    soma_base_dist = 0.0
    for i, p in enumerate(parcelas):
        pend_p = float(p.get('VlrPendente') or 0)
        w      = pend_p / soma_pend if soma_pend > 0 else 1 / n_parc
        if i == n_parc - 1:
            vlr_p  = round(base  - soma_base_dist, 2)
        else:
            vlr_p  = round(base * w, 2)
            soma_base_dist += vlr_p
        jmora_p = round(jmora * w, 2)
        multa_p = round(multa * w, 2)
        detalhes.append({
            'id': p['ID'], 'parcela': p.get('Parcela'), 'placa': p.get('Placa'),
            'cliente': p.get('NomeCliente'), 'vencimento': p.get('Vencimento'),
            'vlr_pendente': pend_p, 'vlr_recebido': vlr_p,
            'jmora': jmora_p, 'multa': multa_p,
        })

    # Gravar 1 único lançamento sintético no caixa
    vlr_total_lanc = base + jmora + multa
    c.execute("""INSERT INTO mov_caixa_banco
                 (NLancamento, DataMovimento, Valor, IdPortador, Descricao,
                  Tipo, SubTipo, Origem, Observacao)
                 VALUES (?,?,?,?,?,?,?,?,?)""",
              (nl_lote, dt_rec, vlr_total_lanc, portador, desc_sintetica,
               'Receita', 'AluguelLote', 'Aluguel', _json.dumps(detalhes, ensure_ascii=False)))
    id_mov_lote = c.lastrowid

    # Atualizar cada parcela como Recebida e gerar livro razão individual
    cfg = _cfg_contas(c)
    id_cc_cli_rec = cfg.get('clientes_loc')
    id_cc_rjm     = cfg.get('rec_multa_jur')
    ok = 0
    for det in detalhes:
        pid   = det['id']
        vlr_p = det['vlr_recebido']
        jm_p  = det['jmora']
        mu_p  = det['multa']
        c.execute("SELECT * FROM aluguel_receber WHERE ID=?", (pid,))
        row = c.fetchone()
        if not row:
            continue
        valor_orig  = float(row['Valor'] or 0)
        vlr_rec_ant = float(row['VlrRecebido'] or 0)
        vlr_prot    = float(row['VlrProtecao'] or 0)
        vlr_taxa    = float(row['VlrTaxaServico'] or 0)
        vlr_rec_tot = vlr_rec_ant + vlr_p
        status      = 'Recebido' if vlr_rec_tot >= valor_orig * 0.99 else 'Parcial'
        c.execute("""UPDATE aluguel_receber
                     SET VlrRecebido=?, VlrPendente=?, Status=?, Recebimento=?, IdPortador=?, NLancamento=?
                     WHERE ID=?""",
                  (vlr_rec_tot, max(0, valor_orig - vlr_rec_tot),
                   status, dt_rec, portador, nl_lote, pid))

        # Livro Razão — débito caixa, crédito clientes a receber
        vlr_princ = vlr_p - vlr_prot - vlr_taxa
        razao = [
            {'dc':'D','id_conta':None,'conta_nome':'Caixa/Banco',
             'valor': vlr_p + jm_p + mu_p, 'subtipo':'Recebimento',
             'historico': f"{det['cliente']} Parc.{det['parcela']} {det['placa']} — Entrada Lote"},
        ]
        if vlr_princ > 0:
            razao.append({'dc':'C','id_conta':id_cc_cli_rec,
                'conta_nome':_nome_conta(c,id_cc_cli_rec) or 'Clientes — Locações a Receber',
                'valor': vlr_p,'subtipo':'BaixaTítulo',
                'historico': f"{det['cliente']} Parc.{det['parcela']} — Baixa Lote"})
        if jm_p > 0:
            razao.append({'dc':'C','id_conta':cc_juros or id_cc_rjm,
                'conta_nome':'Receita de Juros de Mora','valor':jm_p,
                'subtipo':'ReceitaJurosMora','historico':'Juros Mora — Lote'})
        if mu_p > 0:
            razao.append({'dc':'C','id_conta':cc_multa or id_cc_rjm,
                'conta_nome':'Receita de Multa de Mora','valor':mu_p,
                'subtipo':'ReceitaMultaMora','historico':'Multa Mora — Lote'})

        _lancar_razao(c, id_mov_lote, nl_lote, dt_rec, razao,
                      'Aluguel', id_origem=pid,
                      id_veiculo=row['ID_Veiculo'], id_cliente=row['ID_Cliente'],
                      id_contrato=row['IdContrato'] if row['IdContrato'] else None)
        ok += 1

    conn.commit(); conn.close()
    return jsonify({'message': f'{ok} parcela(s) recebida(s) em lote', 'nl_lote': nl_lote,
                    'total': vlr_total_lanc})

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
    """Exclusão inteligente: estorna todos os registros vinculados ao lançamento."""
    conn = get_db(); c = conn.cursor()

    c.execute("SELECT * FROM mov_caixa_banco WHERE ID=?", (id,))
    mov = c.fetchone()
    if not mov:
        conn.close(); return jsonify({'error': 'Lançamento não encontrado'}), 404

    nl      = mov['NLancamento'] or ''
    origem  = mov['Origem'] or ''
    tipo    = mov['Tipo'] or ''
    removidos = []
    estornos  = []

    # ── Transferência entre portadores ────────────────────────────────────────
    if origem == 'Transferência' or tipo in ('Transferencia_Saida', 'Transferencia_Entrada'):
        c.execute("SELECT ID FROM mov_caixa_banco WHERE NLancamento=? AND Origem='Transferência'", (nl,))
        ids = [r['ID'] for r in c.fetchall()]
        if ids:
            phs = ','.join('?'*len(ids))
            c.execute(f"DELETE FROM mov_caixa_banco WHERE ID IN ({phs})", ids)
            removidos += ids
            estornos.append(f"Transferência: {len(ids)} lançamento(s) excluído(s)")

    # ── Financiamento (PF{id}-...) ────────────────────────────────────────────
    elif nl.startswith('PF') and '-' in nl:
        try:
            parc_id = int(nl[2:nl.index('-')])
            # Remove todos os lançamentos do mesmo NLancamento base
            c.execute("SELECT ID FROM mov_caixa_banco WHERE NLancamento LIKE ?", (f'PF{parc_id:04d}-%',))
            ids = [r['ID'] for r in c.fetchall()]
            if ids:
                phs = ','.join('?'*len(ids))
                c.execute(f"DELETE FROM mov_caixa_banco WHERE ID IN ({phs})", ids)
                removidos += ids
            # Reabre a parcela de financiamento
            # Nota: parcelas_financiamento não tem ValorPago
            c.execute("""UPDATE parcelas_financiamento
                         SET Situacao='Aberta', Pagamento=NULL
                         WHERE ID=? AND Situacao IN ('Paga','Parcial')""", (parc_id,))
            # Reabre C/P vinculada (contas_pagar tem ValorPago)
            c.execute("""UPDATE contas_pagar SET Situacao='Aberta', Pagamento=NULL, ValorPago=0
                         WHERE IDParcelaFin=? AND Situacao IN ('Paga','Parcial')""", (parc_id,))
            estornos.append(f"Financiamento: parcela PF{parc_id} reaberta")
        except (ValueError, IndexError):
            c.execute("DELETE FROM mov_caixa_banco WHERE ID=?", (id,))
            removidos.append(id)

    # ── Lote de aluguel (ALLOTE-) ─────────────────────────────────────────────
    elif nl.startswith('ALLOTE-'):
        c.execute("SELECT ID FROM mov_caixa_banco WHERE NLancamento=?", (nl,))
        ids = [r['ID'] for r in c.fetchall()]
        if ids:
            phs = ','.join('?'*len(ids))
            c.execute(f"DELETE FROM mov_caixa_banco WHERE ID IN ({phs})", ids)
            removidos += ids
        # Reabre parcelas do lote
        c.execute("""UPDATE aluguel_receber
                     SET Status='Aberto', VlrRecebido=0, VlrPendente=Valor,
                         Recebimento=NULL, IdPortador=NULL, NLancamento=NULL
                     WHERE NLancamento=?""", (nl,))
        n_parc = c.rowcount
        estornos.append(f"Lote aluguel {nl}: {n_parc} parcela(s) reaberta(s)")

    # ── Aluguel individual (AR{id}-) ──────────────────────────────────────────
    elif nl.startswith('AR') and '-' in nl:
        try:
            parc_id = int(nl[2:nl.index('-')])
            c.execute("SELECT ID FROM mov_caixa_banco WHERE NLancamento LIKE ?", (f'AR{parc_id:04d}-%',))
            ids = [r['ID'] for r in c.fetchall()]
            if ids:
                phs = ','.join('?'*len(ids))
                c.execute(f"DELETE FROM mov_caixa_banco WHERE ID IN ({phs})", ids)
                removidos += ids
            c.execute("""UPDATE aluguel_receber
                         SET Status='Aberto', VlrRecebido=0, VlrPendente=Valor,
                             Recebimento=NULL, IdPortador=NULL, NLancamento=NULL
                         WHERE ID=?""", (parc_id,))
            estornos.append(f"Aluguel parcela #{parc_id} reaberta")
        except (ValueError, IndexError):
            c.execute("DELETE FROM mov_caixa_banco WHERE ID=?", (id,))
            removidos.append(id)

    # ── Conta a receber (CR{id}-) ─────────────────────────────────────────────
    elif nl.startswith('CR') and '-' in nl:
        try:
            cr_id = int(nl[2:nl.index('-')])
            c.execute("SELECT ID FROM mov_caixa_banco WHERE NLancamento LIKE ?", (f'CR{cr_id:04d}-%',))
            ids = [r['ID'] for r in c.fetchall()]
            if ids:
                phs = ','.join('?'*len(ids))
                c.execute(f"DELETE FROM mov_caixa_banco WHERE ID IN ({phs})", ids)
                removidos += ids
            c.execute("""UPDATE contas_receber
                         SET Status='Aberto', VlrRecebido=0, VlrPendente=Valor,
                             Recebimento=NULL, IdPortador=NULL
                         WHERE ID=?""", (cr_id,))
            estornos.append(f"Conta a receber #{cr_id} reaberta")
        except (ValueError, IndexError):
            c.execute("DELETE FROM mov_caixa_banco WHERE ID=?", (id,))
            removidos.append(id)

    # ── Conta a pagar / ContasPagar ───────────────────────────────────────────
    elif origem == 'ContasPagar':
        id_cp = mov['IdContaPagar'] if 'IdContaPagar' in mov.keys() else None
        c.execute("DELETE FROM mov_caixa_banco WHERE ID=?", (id,))
        removidos.append(id)
        if id_cp:
            c.execute("""UPDATE contas_pagar SET Situacao='Aberta', Pagamento=NULL, ValorPago=0
                         WHERE ID=? AND Situacao IN ('Paga','Parcial')""", (id_cp,))
            estornos.append(f"Conta a pagar #{id_cp} reaberta")
        else:
            estornos.append("Lançamento de despesa removido")

    # ── Venda de frota ────────────────────────────────────────────────────────
    elif origem == 'VendaFrota':
        c.execute("SELECT ID FROM mov_caixa_banco WHERE NLancamento=? AND Origem='VendaFrota'", (nl,))
        ids = [r['ID'] for r in c.fetchall()]
        if ids:
            phs = ','.join('?'*len(ids))
            c.execute(f"DELETE FROM mov_caixa_banco WHERE ID IN ({phs})", ids)
            removidos += ids
        estornos.append(f"Venda frota {nl}: {len(ids)} lançamento(s) removido(s)")

    # ── Livro razão vinculado ─────────────────────────────────────────────────
    # Remover entradas do livro razão dos IDs deletados
    if removidos:
        phs = ','.join('?'*len(removidos))
        try:
            c.execute(f"DELETE FROM livro_razao WHERE IdMovCaixa IN ({phs})", removidos)
        except Exception:
            pass  # livro_razao pode não ter IdMovCaixa em versões antigas

    # ── Exclusão simples (Manual, outros) ─────────────────────────────────────
    if not removidos:
        c.execute("DELETE FROM mov_caixa_banco WHERE ID=?", (id,))
        removidos.append(id)
        estornos.append("Lançamento removido")

    conn.commit(); conn.close()
    return jsonify({
        'message': ' · '.join(estornos),
        'removidos': removidos,
        'total_removidos': len(removidos)
    })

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
                        cf.NContrato,
                        cl.Razao NomeFornecedor, cl.Fantasia FantasiaFornecedor, cl.CNPJouCPF CNPJFornecedor
                 FROM contas_pagar cp
                 LEFT JOIN veiculos v ON cp.ID_Veiculo=v.ID
                 LEFT JOIN contratos_financiamento cf ON cp.IDContrato=cf.ID
                 LEFT JOIN clientes cl ON cp.ID_Cliente=cl.ID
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
@app.route('/api/contas_receber/<int:id>/estornar', methods=['POST'])
def estornar_conta_receber(id):
    """Estorna o recebimento de uma conta a receber avulsa:
       1. Remove lançamentos do mov_caixa_banco com NLancamento iniciado por CR{id:04d}-
       2. Remove entradas do livro_razao vinculadas
       3. Reabre a conta (Status=Aberto, VlrRecebido=0, VlrPendente=Valor)
    """
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM contas_receber WHERE ID=?", (id,))
    row = c.fetchone()
    if not row:
        conn.close(); return jsonify({'error': 'Conta não encontrada'}), 404
    if row['Status'] not in ('Recebido', 'Parcial'):
        conn.close(); return jsonify({'error': 'Conta não está recebida'}), 400

    prefix = f"CR{id:04d}-"
    c.execute("SELECT ID FROM mov_caixa_banco WHERE NLancamento LIKE ?", (prefix+'%',))
    mov_ids = [r['ID'] for r in c.fetchall()]

    if mov_ids:
        phs = ','.join('?'*len(mov_ids))
        c.execute(f"DELETE FROM livro_razao WHERE IdMovCaixa IN ({phs})", mov_ids)
        c.execute(f"DELETE FROM mov_caixa_banco WHERE ID IN ({phs})", mov_ids)

    valor_orig = float(row['Valor'] or 0)
    c.execute("""UPDATE contas_receber
                 SET Status='Aberto', VlrRecebido=0, VlrPendente=?, Recebimento=NULL, IdPortador=NULL
                 WHERE ID=?""", (valor_orig, id))

    conn.commit(); conn.close()
    return jsonify({'message': 'Recebimento estornado — conta reaberta', 'removidos': len(mov_ids)})


@app.route('/api/aluguel_receber/<int:id>/estornar', methods=['POST'])
def estornar_aluguel_receber(id):
    """Estorna o recebimento de uma parcela de aluguel:
       1. Remove lançamentos do mov_caixa_banco com NLancamento AR{id:04d}- ou ALLOTE- vinculado
       2. Remove entradas do livro_razao vinculadas
       3. Reabre a parcela (Status=Aberto, VlrRecebido=0, VlrPendente=Valor)
    """
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM aluguel_receber WHERE ID=?", (id,))
    row = c.fetchone()
    if not row:
        conn.close(); return jsonify({'error': 'Parcela não encontrada'}), 404
    if row['Status'] not in ('Recebido', 'Parcial'):
        conn.close(); return jsonify({'error': 'Parcela não está recebida'}), 400

    mov_ids = []
    # Lançamentos individuais: AR{id:04d}-
    prefix = f"AR{id:04d}-"
    c.execute("SELECT ID FROM mov_caixa_banco WHERE NLancamento LIKE ?", (prefix+'%',))
    mov_ids += [r['ID'] for r in c.fetchall()]

    # Lançamentos de lote (ALLOTE-): buscar pelo NLancamento salvo na parcela
    nl_lote = row['NLancamento'] if row['NLancamento'] else None
    if nl_lote and nl_lote.startswith('ALLOTE-'):
        c.execute("SELECT ID FROM mov_caixa_banco WHERE NLancamento=?", (nl_lote,))
        lote_mov = [r['ID'] for r in c.fetchall()]
        # Só remove o lançamento ALLOTE se esta for a única parcela do lote
        c.execute("SELECT COUNT(*) as n FROM aluguel_receber WHERE NLancamento=? AND Status IN ('Recebido','Parcial')", (nl_lote,))
        n_lote = c.fetchone()['n']
        if n_lote <= 1:
            mov_ids += lote_mov

    if mov_ids:
        phs = ','.join('?'*len(mov_ids))
        c.execute(f"DELETE FROM livro_razao WHERE IdMovCaixa IN ({phs})", mov_ids)
        c.execute(f"DELETE FROM mov_caixa_banco WHERE ID IN ({phs})", mov_ids)

    valor_orig = float(row['Valor'] or 0)
    c.execute("""UPDATE aluguel_receber
                 SET Status='Aberto', VlrRecebido=0, VlrPendente=?, Recebimento=NULL, IdPortador=NULL, NLancamento=NULL
                 WHERE ID=?""", (valor_orig, id))

    conn.commit(); conn.close()
    return jsonify({'message': 'Recebimento estornado — parcela reaberta', 'removidos': len(mov_ids)})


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
                  'IdCCPadraoJuros','IdCCPadraoMora','IdCCPadraoMulta','IdCCPadraoPrinc',
                  'EmailCopiaInterna']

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
                    WHERE cr.Origem='VendaFrota' AND cr.NLancamento=vf.NVenda) QtdParcelas,
                   (SELECT SUM(cr.VlrRecebido) FROM contas_receber cr
                    WHERE cr.Origem='VendaFrota' AND cr.NLancamento=vf.NVenda) VlrRecebido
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
    vlr_nf     = float(d.get('ValorNF') or 0)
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
                  DataVenda, ValorVenda, ValorCusto, ValorNF, NFSaida,
                  CondicaoPagamento, NumeroParcelas, DataPrimeiraParcela,
                  IdPortador, Status, NLancamento, Observacao)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (nvenda, id_veiculo, id_comprador, comprador_nome, comprador_cpf,
               comprador_end, comprador_cid, comprador_est,
               dt_venda, vlr_venda, vlr_custo, vlr_nf, nf_saida,
               cond, n_parc, dt_prim, id_port,
               'Quitado' if cond == 'A Vista' else 'Pendente',
               nvenda, obs))
    id_venda = c.lastrowid

    # Gerar contas a receber (parcelas)
    parcelas_custom = d.get('Parcelas')
    if parcelas_custom and isinstance(parcelas_custom, list) and len(parcelas_custom) > 0:
        total_parc = len(parcelas_custom)
        for p in parcelas_custom:
            p_vlr      = round(float(p.get('valor', 0)), 2)
            p_venc     = (p.get('data_venc') or dt_venda)[:10]
            p_num      = int(p.get('numero', 1))
            p_tipo_v   = p.get('tipo_venda', 'Normal')   # 'NF', 'Indedutivel', 'Normal'
            p_desc     = p.get('descricao') or f"Venda frota {nvenda} — {vei['Placa']} {vei['Modelo']} ({p_num}/{total_parc})"
            c.execute("""INSERT INTO contas_receber
                         (Descricao, ID_Veiculo, ID_Cliente, Parcela, TotalParcelas,
                          Vencimento, Valor, VlrRecebido, VlrPendente,
                          Status, IdPortador, Origem, Observacao, NLancamento, TipoVenda)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (p_desc, id_veiculo, id_comprador, p_num, total_parc,
                       p_venc, p_vlr, 0, p_vlr,
                       'Aberto', id_port, 'VendaFrota', obs, nvenda, p_tipo_v))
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
        # Parcelas — usar NLancamento que é o campo correto
        c.execute("""SELECT * FROM contas_receber
                     WHERE Origem='VendaFrota' AND NLancamento=?
                     ORDER BY TipoVenda DESC, Parcela""",
                  (venda['NVenda'],))
        venda['parcelas'] = [dict(r) for r in c.fetchall()]
        # Totais por tipo
        venda['VlrRecebido'] = sum(p['VlrRecebido'] or 0 for p in venda['parcelas'])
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
            defaults = [('Acessórios','#8b5cf6'),('Corretiva','#f59e0b'),('Preventiva','#1a8cff'),
                        ('Revisão de fábrica','#7c3aed'),('Recall','#e53935'),
                        ('Garantia','#00d994'),('Sinistro','#374151'),
                        ('Lavagem','#0ea5e9')]
            for nm, cor in defaults:
                c.execute("INSERT INTO manut_tipos (Nome,Cor) VALUES (?,?)", (nm, cor))
            conn.commit()
            c.execute("SELECT * FROM manut_tipos WHERE Ativo=1 ORDER BY Nome")
            rows = [dict(r) for r in c.fetchall()]
        # Garantir que Acessórios e Lavagem existem mesmo em banco já populado
        nomes_existentes = [r['Nome'] for r in rows]
        for nm, cor in [('Acessórios','#8b5cf6'), ('Lavagem','#0ea5e9')]:
            if nm not in nomes_existentes:
                c.execute("INSERT INTO manut_tipos (Nome,Cor,Ativo) VALUES (?,?,1)", (nm, cor))
                conn.commit()
        # Garantir que Lavagem existe mesmo em banco já populado
        c.execute("SELECT ID FROM manut_tipos WHERE Nome='Lavagem' AND Ativo=1")
        if not c.fetchone():
            c.execute("INSERT INTO manut_tipos (Nome,Cor) VALUES ('Lavagem','#0ea5e9')")
            conn.commit()
            c.execute("SELECT * FROM manut_tipos WHERE Ativo=1 ORDER BY Nome")
            rows = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(rows)
    d = request.get_json(force=True, silent=True) or {}
    c.execute("""INSERT INTO manut_tipos (Nome,Descricao,Cor,IdContaContabilDespesa,IdContaContabilFornecedor,GeraOS,EhDocumento,GeraCP)
                 VALUES (?,?,?,?,?,?,?,?)""",
              (d.get('Nome',''), d.get('Descricao',''), d.get('Cor','#888780'),
               d.get('IdContaContabilDespesa') or None, d.get('IdContaContabilFornecedor') or None,
               int(d.get('GeraOS', 1)), int(d.get('EhDocumento', 0)), int(d.get('GeraCP', 1))))
    conn.commit(); id_ = c.lastrowid; conn.close()
    return jsonify({'id': id_})

@app.route('/api/manut/tipos/<int:id>', methods=['PUT','DELETE'])
def manut_tipo_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'DELETE':
        c.execute("UPDATE manut_tipos SET Ativo=0 WHERE ID=?", (id,))
        conn.commit(); conn.close(); return jsonify({'ok': True})
    d = request.get_json(force=True, silent=True) or {}
    c.execute("""UPDATE manut_tipos SET Nome=?,Descricao=?,Cor=?,
                 IdContaContabilDespesa=?,IdContaContabilFornecedor=?,
                 GeraOS=?,EhDocumento=?,GeraCP=? WHERE ID=?""",
              (d.get('Nome',''), d.get('Descricao',''), d.get('Cor','#888780'),
               d.get('IdContaContabilDespesa') or None, d.get('IdContaContabilFornecedor') or None,
               int(d.get('GeraOS', 1)), int(d.get('EhDocumento', 0)), int(d.get('GeraCP', 1)), id))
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


# ── Catálogo de Peças ─────────────────────────────────────────────────────────
@app.route('/api/manut/manut/pecas', methods=['GET','POST'])
def manut_pecas_catalog():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        q = request.args.get('q','')
        cat = request.args.get('categoria','')
        sql = "SELECT * FROM manut_pecas WHERE Ativo=1"
        params = []
        if q:
            sql += " AND (Descricao LIKE ? OR SKU LIKE ? OR RefFabricante LIKE ? OR Marca LIKE ?)"
            params += [f'%{q}%']*4
        if cat:
            sql += " AND Categoria=?"
            params.append(cat)
        sql += " ORDER BY Categoria, Descricao"
        c.execute(sql, params)
        rows = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(rows)
    d = request.get_json(force=True, silent=True) or {}
    if not d.get('Descricao'):
        conn.close(); return jsonify({'error': 'Descrição obrigatória'}), 400
    c.execute("""INSERT INTO manut_pecas
                 (SKU,RefFabricante,Descricao,Marca,Categoria,Unidade,
                  ValorReferencia,VidaUtilKm,VidaUtilDias,Compatibilidade,
                  CompatibilidadeModelos,Qualidade,ObsTecnicas)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (d.get('SKU',''), d.get('RefFabricante',''), d.get('Descricao',''),
               d.get('Marca',''), d.get('Categoria',''), d.get('Unidade','UN'),
               float(d.get('ValorReferencia',0) or 0),
               float(d.get('VidaUtilKm',0) or 0), int(d.get('VidaUtilDias',0) or 0),
               d.get('Compatibilidade',''), d.get('CompatibilidadeModelos',''),
               d.get('Qualidade',''), d.get('ObsTecnicas','')))
    conn.commit(); id_ = c.lastrowid; conn.close()
    return jsonify({'id': id_})

@app.route('/api/manut/manut/pecas/<int:id>', methods=['GET','PUT','DELETE'])
def manut_peca_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'DELETE':
        c.execute("UPDATE manut_pecas SET Ativo=0 WHERE ID=?", (id,))
        conn.commit(); conn.close(); return jsonify({'ok': True})
    if request.method == 'GET':
        c.execute("SELECT * FROM manut_pecas WHERE ID=?", (id,))
        row = c.fetchone()
        if not row: conn.close(); return jsonify({'error':'Não encontrado'}), 404
        p = dict(row)
        # Historico e métricas — só disponível se manut_os_pecas tiver ID_Peca
        try:
            c.execute("""SELECT mos.*, o.NumOS, o.DataEntrada, o.DataConclusao,
                                v.Placa, v.Modelo, v.Marca VeiMarca, v.KmEntrada KmAtual
                         FROM manut_os_pecas mos
                         JOIN manut_ordens o ON mos.ID_OS=o.ID
                         JOIN veiculos v ON o.ID_Veiculo=v.ID
                         WHERE mos.ID_Peca=?
                         ORDER BY o.DataEntrada DESC LIMIT 50""", (id,))
            p['historico'] = [dict(r) for r in c.fetchall()]
            c.execute("""SELECT COUNT(*) usos, COALESCE(AVG(mos.VlrUnitario),0) preco_medio,
                                COALESCE(MIN(mos.VlrUnitario),0) preco_min,
                                COALESCE(MAX(mos.VlrUnitario),0) preco_max,
                                COALESCE(SUM(mos.VlrTotal),0) custo_total
                         FROM manut_os_pecas mos WHERE mos.ID_Peca=?""", (id,))
            met = c.fetchone()
            p['metricas'] = dict(met) if met else {}
        except Exception:
            p['historico'] = []
            p['metricas'] = {}
        conn.close(); return jsonify(p)
    d = request.get_json(force=True, silent=True) or {}
    c.execute("""UPDATE manut_pecas SET SKU=?,RefFabricante=?,Descricao=?,Marca=?,
                 Categoria=?,Unidade=?,ValorReferencia=?,VidaUtilKm=?,VidaUtilDias=?,
                 Compatibilidade=?,CompatibilidadeModelos=?,Qualidade=?,ObsTecnicas=? WHERE ID=?""",
              (d.get('SKU',''), d.get('RefFabricante',''), d.get('Descricao',''),
               d.get('Marca',''), d.get('Categoria',''), d.get('Unidade','UN'),
               float(d.get('ValorReferencia',0) or 0),
               float(d.get('VidaUtilKm',0) or 0), int(d.get('VidaUtilDias',0) or 0),
               d.get('Compatibilidade',''), d.get('CompatibilidadeModelos',''),
               d.get('Qualidade',''), d.get('ObsTecnicas',''), id))
    conn.commit(); conn.close(); return jsonify({'ok': True})

@app.route('/api/manut/manut/pecas/<int:id>/historico', methods=['GET'])
def manut_peca_historico(id):
    conn = get_db(); c = conn.cursor()
    c.execute("""SELECT mos.*, o.NumOS, o.DataEntrada, o.DataConclusao,
                        v.Placa, v.Modelo, v.KmAtual,
                        cl.Razao FornecedorNome
                 FROM manut_os_pecas mos
                 JOIN manut_ordens o ON mos.ID_OS=o.ID
                 JOIN veiculos v ON o.ID_Veiculo=v.ID
                 LEFT JOIN clientes cl ON o.ID_Fornecedor=cl.ID
                 WHERE mos.ID_Peca=?
                 ORDER BY o.DataEntrada DESC""", (id,))
    rows = [dict(r) for r in c.fetchall()]
    conn.close(); return jsonify(rows)

# ── Catálogo de Serviços ─────────────────────────────────────────────────────
@app.route('/api/manut/manut/servicos', methods=['GET','POST'])
def manut_servicos_catalog():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        q = request.args.get('q','')
        sql = "SELECT * FROM manut_servicos WHERE Ativo=1"
        params = []
        if q:
            sql += " AND (Nome LIKE ? OR Codigo LIKE ? OR Categoria LIKE ?)"
            params += [f'%{q}%']*3
        sql += " ORDER BY Categoria, Nome"
        c.execute(sql, params)
        rows = [dict(r) for r in c.fetchall()]
        for s in rows:
            c.execute("""SELECT sp.*, p.Descricao PecaDescricao, p.SKU, p.Unidade,
                                p.ValorReferencia
                         FROM manut_servico_pecas sp
                         JOIN manut_pecas p ON sp.ID_Peca=p.ID
                         WHERE sp.ID_Servico=?""", (s['ID'],))
            s['pecas_kit'] = [dict(r) for r in c.fetchall()]
            try:
                s['checklist_items'] = [i.strip() for i in (s.get('Checklist') or '').split('\n') if i.strip()]
            except:
                s['checklist_items'] = []
        conn.close(); return jsonify(rows)
    d = request.get_json(force=True, silent=True) or {}
    if not d.get('Nome'):
        conn.close(); return jsonify({'error': 'Nome obrigatório'}), 400
    checklist = '\n'.join(d.get('checklist_items') or []) if isinstance(d.get('checklist_items'), list) else (d.get('Checklist',''))
    c.execute("""INSERT INTO manut_servicos
                 (Codigo,Nome,Categoria,Descricao,TempoEstimadoH,ValorMO,
                  IntervaloKm,Compatibilidade,Checklist)
                 VALUES (?,?,?,?,?,?,?,?,?)""",
              (d.get('Codigo',''), d.get('Nome',''), d.get('Categoria',''),
               d.get('Descricao',''), float(d.get('TempoEstimadoH',0) or 0),
               float(d.get('ValorMO',0) or 0), float(d.get('IntervaloKm',0) or 0),
               d.get('Compatibilidade',''), checklist))
    id_s = c.lastrowid
    for kit in (d.get('pecas_kit') or []):
        c.execute("INSERT INTO manut_servico_pecas (ID_Servico,ID_Peca,Quantidade) VALUES (?,?,?)",
                  (id_s, int(kit.get('ID_Peca',0)), float(kit.get('Quantidade',1) or 1)))
    conn.commit(); conn.close()
    return jsonify({'id': id_s})

@app.route('/api/manut/manut/servicos/<int:id>', methods=['GET','PUT','DELETE'])
def manut_servico_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'DELETE':
        c.execute("UPDATE manut_servicos SET Ativo=0 WHERE ID=?", (id,))
        conn.commit(); conn.close(); return jsonify({'ok': True})
    if request.method == 'GET':
        c.execute("SELECT * FROM manut_servicos WHERE ID=?", (id,))
        row = c.fetchone()
        if not row: conn.close(); return jsonify({'error':'Não encontrado'}), 404
        s = dict(row)
        c.execute("""SELECT sp.*, p.Descricao PecaDescricao, p.SKU, p.Unidade, p.ValorReferencia
                     FROM manut_servico_pecas sp JOIN manut_pecas p ON sp.ID_Peca=p.ID
                     WHERE sp.ID_Servico=?""", (id,))
        s['pecas_kit'] = [dict(r) for r in c.fetchall()]
        s['checklist_items'] = [i.strip() for i in (s.get('Checklist') or '').split('\n') if i.strip()]
        conn.close(); return jsonify(s)
    d = request.get_json(force=True, silent=True) or {}
    checklist = '\n'.join(d.get('checklist_items') or []) if isinstance(d.get('checklist_items'), list) else (d.get('Checklist',''))
    c.execute("""UPDATE manut_servicos SET Codigo=?,Nome=?,Categoria=?,Descricao=?,
                 TempoEstimadoH=?,ValorMO=?,IntervaloKm=?,Compatibilidade=?,Checklist=?
                 WHERE ID=?""",
              (d.get('Codigo',''), d.get('Nome',''), d.get('Categoria',''),
               d.get('Descricao',''), float(d.get('TempoEstimadoH',0) or 0),
               float(d.get('ValorMO',0) or 0), float(d.get('IntervaloKm',0) or 0),
               d.get('Compatibilidade',''), checklist, id))
    c.execute("DELETE FROM manut_servico_pecas WHERE ID_Servico=?", (id,))
    for kit in (d.get('pecas_kit') or []):
        c.execute("INSERT INTO manut_servico_pecas (ID_Servico,ID_Peca,Quantidade) VALUES (?,?,?)",
                  (id, int(kit.get('ID_Peca',0)), float(kit.get('Quantidade',1) or 1)))
    conn.commit(); conn.close(); return jsonify({'ok': True})


# ── OS: preview financeiro ────────────────────────────────────────────────────
@app.route('/api/manut/ordens/<int:id>/preview_financeiro', methods=['GET'])
def manut_os_preview_fin(id):
    conn = get_db(); c = conn.cursor()
    c.execute("""SELECT o.*, v.Placa, v.Segmento, v.SegmentoID
                 FROM manut_ordens o
                 LEFT JOIN veiculos v ON o.ID_Veiculo=v.ID
                 WHERE o.ID=?""", (id,))
    row = c.fetchone()
    if not row: conn.close(); return jsonify({'error':'Não encontrado'}), 404
    os_d = dict(row)
    total = round(float(os_d.get('CustoTotal') or 0), 2)
    vlr_mo = round(float(os_d.get('CustoMaoObra') or 0), 2)
    vlr_pc = round(float(os_d.get('CustoPecas') or 0), 2)
    vlr_ou = round(float(os_d.get('CustoOutros') or 0), 2)
    # Vencimento padrão: 30 dias
    from datetime import date as _date, timedelta as _td
    venc_padrao = (_date.today() + _td(days=30)).isoformat()
    conn.close()
    return jsonify({
        'ID': id, 'NumOS': os_d.get('NumOS'), 'Placa': os_d.get('Placa'),
        'CustoTotal': total, 'CustoMaoObra': vlr_mo, 'CustoPecas': vlr_pc, 'CustoOutros': vlr_ou,
        'VencimentoCP': venc_padrao, 'GeraContaPagar': 1,
        'ID_Fornecedor': os_d.get('ID_Fornecedor'), 'ID_Veiculo': os_d.get('ID_Veiculo'),
    })

# ── OS: concluir com NFs e contas a pagar ────────────────────────────────────
@app.route('/api/manut/ordens/<int:id>/cancelar', methods=['POST'])
def manut_os_cancelar(id):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT Status, ID_Veiculo FROM manut_ordens WHERE ID=?", (id,))
    row = c.fetchone()
    if not row:
        conn.close(); return jsonify({'error': 'OS não encontrada'}), 404
    if row['Status'] == 'Concluída':
        conn.close(); return jsonify({'error': 'OS já concluída não pode ser cancelada'}), 400
    if row['Status'] == 'Cancelada':
        conn.close(); return jsonify({'error': 'OS já está cancelada'}), 400

    c.execute("UPDATE manut_ordens SET Status='Cancelada' WHERE ID=?", (id,))

    # Restaurar veículo se não houver outra OS aberta para ele
    if row['ID_Veiculo']:
        c.execute("""UPDATE veiculos SET Status='Disponivel'
                     WHERE ID=? AND Status='Manutencao'
                     AND NOT EXISTS (
                         SELECT 1 FROM manut_ordens
                         WHERE ID_Veiculo=? AND Status NOT IN ('Concluída','Cancelada') AND ID!=?
                     )""", (row['ID_Veiculo'], row['ID_Veiculo'], id))

    conn.commit(); conn.close()
    return jsonify({'ok': True})


@app.route('/api/manut/ordens/<int:id>/concluir', methods=['POST'])
def manut_os_concluir(id):
    conn = get_db(); c = conn.cursor()
    d = request.get_json(force=True, silent=True) or {}
    dt_conc = d.get('DataConclusao') or date.today().isoformat()
    nfs     = d.get('nfs', [])   # lista de NFs [{Tipo, NumNF, DataEmissao, Valor, VencimentoCP, IdPortador}]

    c.execute("SELECT * FROM manut_ordens WHERE ID=?", (id,))
    row = c.fetchone()
    if not row: conn.close(); return jsonify({'error':'OS não encontrada'}), 404

    vlr_mo = float(row['CustoMaoObra'] or 0)
    vlr_pc = float(row['CustoPecas']   or 0)
    vlr_ou = float(row['CustoOutros']  or 0)
    total  = round(vlr_mo + vlr_pc + vlr_ou, 2)

    # Atualizar OS
    c.execute("""UPDATE manut_ordens SET Status='Concluída', DataConclusao=?,
                 StatusFinanceiro=?, CustoTotal=? WHERE ID=?""",
              (dt_conc, 'Pendente' if nfs else 'NaoAplica', total, id))

    # Restaurar veículo
    c.execute("""UPDATE veiculos SET Status='Disponivel'
                 WHERE ID=? AND Status='Manutencao'
                 AND NOT EXISTS (SELECT 1 FROM manut_ordens
                                 WHERE ID_Veiculo=? AND Status NOT IN ('Concluída','Cancelada') AND ID!=?)""",
              (row['ID_Veiculo'], row['ID_Veiculo'], id))

    cp_ids = []
    for nf in nfs:
        num_nf    = nf.get('NumNF','')
        vlr_nf    = float(nf.get('Valor', total) or total)
        venc_nf   = nf.get('VencimentoCP') or date.today().isoformat()
        tipo_nf   = nf.get('Tipo','Unica')
        dt_emis   = nf.get('DataEmissao') or date.today().isoformat()
        id_port   = nf.get('IdPortador')
        # Salvar NF
        c.execute("""INSERT INTO manut_os_nfs (ID_OS,Tipo,NumNF,DataEmissao,Valor)
                     VALUES (?,?,?,?,?)""", (id, tipo_nf, num_nf, dt_emis, vlr_nf))
        # Descrição do CP
        placa_label = ''
        c.execute("SELECT Placa FROM veiculos WHERE ID=?", (row['ID_Veiculo'],))
        vr = c.fetchone()
        if vr: placa_label = vr['Placa']
        tipo_label = 'Serviços' if tipo_nf=='Servicos' else 'Peças' if tipo_nf=='Pecas' else 'Serviços+Peças'
        desc_cp = f"OS {row['NumOS']} — {tipo_label} — NF {num_nf} — {placa_label}".strip(' —')
        # Buscar conta contábil do tipo da OS
        id_cc_despesa = None
        if row['ID_TipoManut']:
            c.execute("SELECT IdContaContabilDespesa FROM manut_tipos WHERE ID=?", (row['ID_TipoManut'],))
            tipo_row = c.fetchone()
            if tipo_row: id_cc_despesa = tipo_row['IdContaContabilDespesa']
        # Criar conta a pagar
        c.execute("""INSERT INTO contas_pagar
                     (Descricao,ID_Veiculo,ID_Cliente,Vencimento,Valor,VlrPrincipal,Situacao,Origem,Observacao,Parcela,TotalParcelas,IdContaContabilPrinc)
                     VALUES (?,?,?,?,?,?,'Aberta','ManutencaoOS',?,1,1,?)""",
                  (desc_cp, row['ID_Veiculo'], row['ID_Fornecedor'],
                   venc_nf, vlr_nf, vlr_nf, f"OS {row['NumOS']} | NF {num_nf}", id_cc_despesa))
        cp_ids.append(c.lastrowid)

    # Atualizar VencimentoCP com o primeiro vencimento
    if nfs:
        c.execute("UPDATE manut_ordens SET VencimentoCP=? WHERE ID=?",
                  (nfs[0].get('VencimentoCP') or date.today().isoformat(), id))

    conn.commit(); conn.close()
    return jsonify({'ok': True, 'cp_gerados': len(cp_ids), 'cp_ids': cp_ids})

# ── OS: upload PDF da NF ─────────────────────────────────────────────────────
@app.route('/api/manut/ordens/<int:id>/nfs', methods=['GET'])
def manut_os_nfs_list(id):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT ID,Tipo,NumNF,DataEmissao,Valor,NomeArquivo,CreatedAt FROM manut_os_nfs WHERE ID_OS=?", (id,))
    rows = [dict(r) for r in c.fetchall()]
    conn.close(); return jsonify(rows)

@app.route('/api/manut/nfs/<int:nf_id>/upload', methods=['POST'])
def manut_nf_upload(nf_id):
    import base64 as _b64
    d = request.get_json(force=True, silent=True) or {}
    dados_b64 = d.get('dados','')
    nome      = d.get('nome','nf.pdf')
    conn = get_db(); c = conn.cursor()
    c.execute("UPDATE manut_os_nfs SET Dados=?, NomeArquivo=? WHERE ID=?", (dados_b64, nome, nf_id))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

@app.route('/api/manut/nfs/<int:nf_id>/download', methods=['GET'])
def manut_nf_download(nf_id):
    import base64 as _b64
    from flask import Response
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT Dados, NomeArquivo FROM manut_os_nfs WHERE ID=?", (nf_id,))
    row = c.fetchone(); conn.close()
    if not row or not row['Dados']: return jsonify({'error':'Arquivo não encontrado'}), 404
    pdf_bytes = _b64.b64decode(row['Dados'])
    return Response(pdf_bytes, mimetype='application/pdf',
                    headers={'Content-Disposition': f'inline; filename="{row["NomeArquivo"]}"'})


# ═══════════════════════════════════════════════════════════════
# MÓDULO CHECKLIST / VISTORIA VEICULAR
# ═══════════════════════════════════════════════════════════════

CHECKLIST_TEMPLATE_PADRAO = [
    {"nome": "Interior", "itens": [
        "Ar-condicionado","Banco dianteiro passageiro","Porta passageiro","Banco motorista",
        "Porta motorista","Banco traseiro","Porta traseira direita","Porta traseira esquerda",
        "Botões","Chave de seta e limpador","Freio de mão","Câmbio/Marcha",
        "Luzes de aviso no painel","Painel","Porta-luvas","Multimídia","Volante",
        "Retrovisor interno","Cinto de segurança","Quebra-sol","Alça de apoio","Tapetes"
    ]},
    {"nome": "Lateral Esquerda", "itens": [
        "Roda dianteira","Roda traseira","Retrovisor lateral","Maçaneta dianteira",
        "Maçaneta traseira","Pintura","Vidro janela dianteira","Vidro janela traseira",
        "Guarda-lama dianteiro","Guarda-lama traseiro","Pneu dianteiro","Pneu traseiro"
    ]},
    {"nome": "Lateral Direita", "itens": [
        "Roda dianteira","Roda traseira","Retrovisor lateral","Maçaneta dianteira",
        "Maçaneta traseira","Pintura","Vidro janela dianteira","Vidro janela traseira",
        "Guarda-lama dianteiro","Guarda-lama traseiro","Tampa do combustível",
        "Pneu dianteiro","Pneu traseiro"
    ]},
    {"nome": "Traseira", "itens": [
        "Lanterna traseira direita","Lanterna traseira esquerda","Limpador de vidro traseiro",
        "Parachoque traseiro","Placa traseira","Lâmpada da placa","Vidro traseiro",
        "Brake light","Pintura"
    ]},
    {"nome": "Porta-Malas", "itens": [
        "Carpete","Chave de roda","Triângulo","Macaco","Estepe",
        "Tampa porta-malas","Carenagem"
    ]},
    {"nome": "Frente", "itens": [
        "Capô","Farol auxiliar direito","Farol auxiliar esquerdo","Farol direito",
        "Farol esquerdo","Parachoque dianteiro","Parabrisa","Limpador de parabrisa"
    ]},
    {"nome": "Motor", "itens": [
        "Nível/Prazo de óleo do motor","Nível/Prazo fluido de freio",
        "Nível/Prazo de óleo caixa de câmbio","Bateria","Sistema de arrefecimento",
        "Vazamento de óleo","Vazamento de água","Ruído no motor"
    ]},
    {"nome": "Mecânica", "itens": [
        "Freio","Suspensão dianteira","Suspensão traseira","Escapamento","Proteção de cárter"
    ]},
]

def _checklist_seed_template(conn, c, tmpl_id):
    """Popula as seções e itens padrão no template recém-criado."""
    for ordem, sec in enumerate(CHECKLIST_TEMPLATE_PADRAO):
        c.execute("INSERT INTO checklist_secoes (ID_Template, Nome, Ordem) VALUES (?,?,?)",
                  (tmpl_id, sec["nome"], ordem))
        sec_id = c.lastrowid
        for oi, item in enumerate(sec["itens"]):
            c.execute("INSERT INTO checklist_itens (ID_Secao, Descricao, Tipo, Obrigatorio, Ordem) VALUES (?,?,?,?,?)",
                      (sec_id, item, 'ok_nok', 1, oi))
    conn.commit()

# ── Templates ─────────────────────────────────────────────────────────────────
@app.route('/api/checklist/templates', methods=['GET','POST'])
def checklist_templates():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        c.execute("SELECT * FROM checklist_templates WHERE Ativo=1 ORDER BY Nome")
        rows = [dict(r) for r in c.fetchall()]
        # enrich with section/item counts
        for t in rows:
            c.execute("SELECT COUNT(*) n FROM checklist_secoes WHERE ID_Template=?", (t['ID'],))
            t['num_secoes'] = c.fetchone()['n']
            c.execute("""SELECT COUNT(*) n FROM checklist_itens ci
                         JOIN checklist_secoes cs ON ci.ID_Secao=cs.ID
                         WHERE cs.ID_Template=?""", (t['ID'],))
            t['num_itens'] = c.fetchone()['n']
        conn.close(); return jsonify(rows)
    d = request.get_json(force=True, silent=True) or {}
    if not d.get('Nome'):
        conn.close(); return jsonify({'error': 'Nome obrigatório'}), 400
    c.execute("""INSERT INTO checklist_templates (Nome,Descricao,TipoVeiculo,Segmento,Modelo)
                 VALUES (?,?,?,?,?)""",
              (d['Nome'], d.get('Descricao',''), d.get('TipoVeiculo',''),
               d.get('Segmento',''), d.get('Modelo','')))
    tmpl_id = c.lastrowid
    if d.get('usarPadrao', True):
        _checklist_seed_template(conn, c, tmpl_id)
    else:
        conn.commit()
    conn.close()
    return jsonify({'id': tmpl_id})

@app.route('/api/checklist/templates/<int:id>', methods=['GET','PUT','DELETE'])
def checklist_template_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'DELETE':
        c.execute("UPDATE checklist_templates SET Ativo=0 WHERE ID=?", (id,))
        conn.commit(); conn.close(); return jsonify({'ok': True})
    if request.method == 'GET':
        c.execute("SELECT * FROM checklist_templates WHERE ID=?", (id,))
        t = c.fetchone()
        if not t: conn.close(); return jsonify({'error':'Não encontrado'}), 404
        result = dict(t)
        c.execute("SELECT * FROM checklist_secoes WHERE ID_Template=? ORDER BY Ordem", (id,))
        secoes = []
        for s in c.fetchall():
            sec = dict(s)
            c.execute("SELECT * FROM checklist_itens WHERE ID_Secao=? ORDER BY Ordem", (s['ID'],))
            sec['itens'] = [dict(i) for i in c.fetchall()]
            secoes.append(sec)
        result['secoes'] = secoes
        conn.close(); return jsonify(result)
    d = request.get_json(force=True, silent=True) or {}
    c.execute("""UPDATE checklist_templates SET Nome=?,Descricao=?,TipoVeiculo=?,Segmento=?,Modelo=?
                 WHERE ID=?""",
              (d.get('Nome',''), d.get('Descricao',''), d.get('TipoVeiculo',''),
               d.get('Segmento',''), d.get('Modelo',''), id))
    conn.commit(); conn.close(); return jsonify({'ok': True})

@app.route('/api/checklist/templates/<int:id>/secoes', methods=['POST'])
def checklist_add_secao(id):
    conn = get_db(); c = conn.cursor()
    d = request.get_json(force=True, silent=True) or {}
    c.execute("SELECT MAX(Ordem) m FROM checklist_secoes WHERE ID_Template=?", (id,))
    r = c.fetchone(); ordem = (r['m'] or 0) + 1
    c.execute("INSERT INTO checklist_secoes (ID_Template,Nome,Ordem) VALUES (?,?,?)",
              (id, d.get('Nome','Nova seção'), ordem))
    sec_id = c.lastrowid; conn.commit(); conn.close()
    return jsonify({'id': sec_id})

@app.route('/api/checklist/secoes/<int:id>', methods=['PUT','DELETE'])
def checklist_secao_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'DELETE':
        c.execute("DELETE FROM checklist_itens WHERE ID_Secao=?", (id,))
        c.execute("DELETE FROM checklist_secoes WHERE ID=?", (id,))
        conn.commit(); conn.close(); return jsonify({'ok': True})
    d = request.get_json(force=True, silent=True) or {}
    c.execute("UPDATE checklist_secoes SET Nome=?,Ordem=? WHERE ID=?",
              (d.get('Nome',''), d.get('Ordem',0), id))
    conn.commit(); conn.close(); return jsonify({'ok': True})

@app.route('/api/checklist/secoes/<int:id>/itens', methods=['POST'])
def checklist_add_item(id):
    conn = get_db(); c = conn.cursor()
    d = request.get_json(force=True, silent=True) or {}
    c.execute("SELECT MAX(Ordem) m FROM checklist_itens WHERE ID_Secao=?", (id,))
    r = c.fetchone(); ordem = (r['m'] or 0) + 1
    c.execute("INSERT INTO checklist_itens (ID_Secao,Descricao,Tipo,Obrigatorio,Ordem) VALUES (?,?,?,?,?)",
              (id, d.get('Descricao','Novo item'), d.get('Tipo','ok_nok'),
               int(d.get('Obrigatorio',1)), ordem))
    item_id = c.lastrowid; conn.commit(); conn.close()
    return jsonify({'id': item_id})

@app.route('/api/checklist/itens/<int:id>', methods=['PUT','DELETE'])
def checklist_item_id(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'DELETE':
        c.execute("DELETE FROM checklist_itens WHERE ID=?", (id,))
        conn.commit(); conn.close(); return jsonify({'ok': True})
    d = request.get_json(force=True, silent=True) or {}
    c.execute("UPDATE checklist_itens SET Descricao=?,Tipo=?,Obrigatorio=?,Ordem=? WHERE ID=?",
              (d.get('Descricao',''), d.get('Tipo','ok_nok'),
               int(d.get('Obrigatorio',1)), d.get('Ordem',0), id))
    conn.commit(); conn.close(); return jsonify({'ok': True})

# ── Execuções ─────────────────────────────────────────────────────────────────
@app.route('/api/checklist/execucoes', methods=['GET','POST'])
def checklist_execucoes():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        contrato = request.args.get('contrato_id','')
        veiculo  = request.args.get('veiculo_id','')
        sql = """SELECT e.*, t.Nome NomeTemplate, v.Placa, v.Modelo VeiModelo,
                        cl.Razao NomeClienteRef
                 FROM checklist_execucoes e
                 LEFT JOIN checklist_templates t ON e.ID_Template=t.ID
                 LEFT JOIN veiculos v ON e.ID_Veiculo=v.ID
                 LEFT JOIN contratos_aluguel ca ON e.ID_Contrato=ca.ID
                 LEFT JOIN clientes cl ON ca.ID_Cliente=cl.ID
                 WHERE 1=1"""
        params = []
        if contrato: sql += " AND e.ID_Contrato=?"; params.append(contrato)
        if veiculo:  sql += " AND e.ID_Veiculo=?";  params.append(veiculo)
        sql += " ORDER BY e.CreatedAt DESC"
        c.execute(sql, params)
        rows = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(rows)
    d = request.get_json(force=True, silent=True) or {}
    c.execute("""INSERT INTO checklist_execucoes
                 (ID_Template,ID_Contrato,ID_Veiculo,Tipo,DataExecucao,KmAtual,
                  Combustivel,NomeCliente,Assinatura,Status,Observacoes)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
              (d.get('ID_Template'), d.get('ID_Contrato'),
               d.get('ID_Veiculo'), d.get('Tipo','Entrega'),
               d.get('DataExecucao') or date.today().isoformat(),
               float(d.get('KmAtual',0) or 0),
               d.get('Combustivel',''), d.get('NomeCliente',''),
               d.get('Assinatura',''), d.get('Status','Pendente'),
               d.get('Observacoes','')))
    exec_id = c.lastrowid
    # Salvar respostas
    for resp in (d.get('respostas') or []):
        c.execute("""INSERT INTO checklist_respostas (ID_Execucao,ID_Item,Resposta,Observacao,Foto)
                     VALUES (?,?,?,?,?)""",
                  (exec_id, resp.get('ID_Item'), resp.get('Resposta',''),
                   resp.get('Observacao',''), resp.get('Foto','')))
    # Salvar danos do diagrama
    for dano in (d.get('danos') or []):
        c.execute("""INSERT INTO checklist_danos (ID_Execucao,Vista,PosX,PosY,Tipo,Descricao,Foto)
                     VALUES (?,?,?,?,?,?,?)""",
                  (exec_id, dano.get('vista',''), float(dano.get('x',0)),
                   float(dano.get('y',0)), dano.get('tipo','Risco'),
                   dano.get('descricao',''), dano.get('foto','')))
    conn.commit(); conn.close()
    return jsonify({'id': exec_id})

@app.route('/api/checklist/execucoes/<int:id>', methods=['GET'])
def checklist_execucao_id(id):
    conn = get_db(); c = conn.cursor()
    c.execute("""SELECT e.*, t.Nome NomeTemplate, v.Placa, v.Modelo VeiModelo
                 FROM checklist_execucoes e
                 LEFT JOIN checklist_templates t ON e.ID_Template=t.ID
                 LEFT JOIN veiculos v ON e.ID_Veiculo=v.ID
                 WHERE e.ID=?""", (id,))
    row = c.fetchone()
    if not row: conn.close(); return jsonify({'error':'Não encontrado'}), 404
    result = dict(row)
    # respostas com descrição do item e seção
    c.execute("""SELECT r.*, ci.Descricao ItemDesc, ci.Tipo ItemTipo, ci.Obrigatorio,
                        cs.Nome SecaoNome, cs.Ordem SecaoOrdem
                 FROM checklist_respostas r
                 JOIN checklist_itens ci ON r.ID_Item=ci.ID
                 JOIN checklist_secoes cs ON ci.ID_Secao=cs.ID
                 WHERE r.ID_Execucao=?
                 ORDER BY cs.Ordem, ci.Ordem""", (id,))
    result['respostas'] = [dict(r) for r in c.fetchall()]
    # danos do diagrama
    c.execute("SELECT * FROM checklist_danos WHERE ID_Execucao=? ORDER BY ID", (id,))
    result['danos'] = [dict(r) for r in c.fetchall()]
    conn.close(); return jsonify(result)

# ── PDF da execução ────────────────────────────────────────────────────────────
@app.route('/api/checklist/execucoes/<int:id>/pdf', methods=['GET'])
def checklist_pdf(id):
    import io, base64 as b64
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT

    conn = get_db(); c = conn.cursor()
    c.execute("""SELECT e.*, t.Nome NomeTemplate, v.Placa, v.Modelo VeiModelo,
                        v.Marca VeiMarca, v.AnoFab, v.AnoModelo,
                        cl.Razao NomeClienteRef, cl.CNPJouCPF DocCliente,
                        ce.NomeEmpresa Empresa, ce.CNPJ EmpresaCNPJ, ce.Telefone EmpTelefone
                 FROM checklist_execucoes e
                 LEFT JOIN checklist_templates t ON e.ID_Template=t.ID
                 LEFT JOIN veiculos v ON e.ID_Veiculo=v.ID
                 LEFT JOIN contratos_aluguel ca ON e.ID_Contrato=ca.ID
                 LEFT JOIN clientes cl ON ca.ID_Cliente=cl.ID
                 LEFT JOIN config_empresa ce ON 1=1
                 WHERE e.ID=? LIMIT 1""", (id,))
    row = c.fetchone()
    if not row: conn.close(); return jsonify({'error':'Não encontrado'}), 404
    ex = dict(row)
    # Fetch respostas
    c.execute("""SELECT r.*, ci.Descricao ItemDesc, ci.Tipo ItemTipo,
                        cs.Nome SecaoNome, cs.Ordem SecaoOrdem
                 FROM checklist_respostas r
                 JOIN checklist_itens ci ON r.ID_Item=ci.ID
                 JOIN checklist_secoes cs ON ci.ID_Secao=cs.ID
                 WHERE r.ID_Execucao=?
                 ORDER BY cs.Ordem, ci.Ordem""", (id,))
    respostas = [dict(r) for r in c.fetchall()]
    # Fetch danos do diagrama
    try:
        c.execute("SELECT * FROM checklist_danos WHERE ID_Execucao=? ORDER BY ID", (id,))
        ex['danos'] = [dict(r) for r in c.fetchall()]
    except Exception:
        ex['danos'] = []

    c.execute("""SELECT r.*, ci.Descricao ItemDesc, ci.Tipo ItemTipo,
                        cs.Nome SecaoNome, cs.Ordem SecaoOrdem
                 FROM checklist_respostas r
                 JOIN checklist_itens ci ON r.ID_Item=ci.ID
                 JOIN checklist_secoes cs ON ci.ID_Secao=cs.ID
                 WHERE r.ID_Execucao=?
                 ORDER BY cs.Ordem, ci.Ordem""", (id,))
    respostas = [dict(r) for r in c.fetchall()]
    conn.close()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            rightMargin=1.5*cm, leftMargin=1.5*cm,
                            topMargin=1.5*cm, bottomMargin=1.5*cm)
    styles = getSampleStyleSheet()
    acc = colors.HexColor('#00d994')
    dng = colors.HexColor('#e53935')

    st_title  = ParagraphStyle('title',  fontSize=16, fontName='Helvetica-Bold', spaceAfter=4, alignment=TA_CENTER)
    st_sub    = ParagraphStyle('sub',    fontSize=9,  fontName='Helvetica',      spaceAfter=2, alignment=TA_CENTER, textColor=colors.grey)
    st_sec    = ParagraphStyle('sec',    fontSize=10, fontName='Helvetica-Bold', spaceAfter=4, spaceBefore=10, textColor=colors.HexColor('#1a1a2e'))
    st_body   = ParagraphStyle('body',   fontSize=8,  fontName='Helvetica',      spaceAfter=2)
    st_label  = ParagraphStyle('label',  fontSize=7,  fontName='Helvetica',      textColor=colors.grey)

    story = []

    # Cabeçalho
    empresa = ex.get('Empresa') or 'RentGest Pro'
    story.append(Paragraph(empresa, st_title))
    story.append(Paragraph(f"CHECKLIST DE VISTORIA — {(ex.get('Tipo') or 'ENTREGA').upper()}", st_sub))
    story.append(HRFlowable(width='100%', thickness=1, color=acc, spaceAfter=8))

    # Info geral
    data_ex = ex.get('DataExecucao') or ''
    info_data = [
        ['Placa:', ex.get('Placa') or '—', 'Data:', data_ex, 'Tipo:', ex.get('Tipo') or '—'],
        ['Veículo:', f"{ex.get('VeiMarca') or ''} {ex.get('VeiModelo') or ''}".strip() or '—',
         'KM:', str(ex.get('KmAtual') or '—'), 'Combustível:', ex.get('Combustivel') or '—'],
        ['Cliente:', ex.get('NomeCliente') or ex.get('NomeClienteRef') or '—',
         'Contrato Nº:', str(ex.get('ID_Contrato') or '—'), 'Template:', ex.get('NomeTemplate') or '—'],
    ]
    t_info = Table(info_data, colWidths=[2*cm,4*cm,2*cm,3*cm,2.5*cm,3*cm])
    t_info.setStyle(TableStyle([
        ('FONTSIZE', (0,0),(-1,-1), 7),
        ('FONTNAME', (0,0),(0,-1), 'Helvetica-Bold'),
        ('FONTNAME', (2,0),(2,-1), 'Helvetica-Bold'),
        ('FONTNAME', (4,0),(4,-1), 'Helvetica-Bold'),
        ('BACKGROUND', (0,0),(-1,-1), colors.HexColor('#f8f9fa')),
        ('BOX', (0,0),(-1,-1), 0.5, colors.lightgrey),
        ('INNERGRID', (0,0),(-1,-1), 0.3, colors.lightgrey),
        ('TOPPADDING', (0,0),(-1,-1), 4),
        ('BOTTOMPADDING', (0,0),(-1,-1), 4),
        ('LEFTPADDING', (0,0),(-1,-1), 6),
    ]))
    story.append(t_info)
    story.append(Spacer(1, 8))

    # Itens por seção
    secoes = {}
    for r in respostas:
        sn = r['SecaoNome']
        if sn not in secoes:
            secoes[sn] = []
        secoes[sn].append(r)

    for sec_nome, itens in secoes.items():
        story.append(Paragraph(sec_nome.upper(), st_sec))
        rows = [['Item', 'Resultado', 'Observação']]
        for it in itens:
            resp = it.get('Resposta','')
            if resp == 'ok':
                res_cell = Paragraph('<font color="#00b37a">✓ OK</font>', st_body)
            elif resp == 'nok':
                res_cell = Paragraph('<font color="#e53935">✗ N/OK</font>', st_body)
            elif resp == 'na':
                res_cell = Paragraph('<font color="#888">— N/A</font>', st_body)
            else:
                res_cell = Paragraph(resp or '—', st_body)
            rows.append([
                Paragraph(it.get('ItemDesc',''), st_body),
                res_cell,
                Paragraph(it.get('Observacao',''), st_body),
            ])
        t = Table(rows, colWidths=[8*cm, 2.5*cm, 6*cm])
        t.setStyle(TableStyle([
            ('FONTNAME', (0,0),(-1,0), 'Helvetica-Bold'),
            ('FONTSIZE', (0,0),(-1,-1), 7),
            ('BACKGROUND', (0,0),(-1,0), colors.HexColor('#e8f5e9')),
            ('BOX', (0,0),(-1,-1), 0.5, colors.lightgrey),
            ('INNERGRID', (0,0),(-1,-1), 0.3, colors.lightgrey),
            ('TOPPADDING', (0,0),(-1,-1), 3),
            ('BOTTOMPADDING', (0,0),(-1,-1), 3),
            ('LEFTPADDING', (0,0),(-1,-1), 5),
            ('ROWBACKGROUNDS', (0,1),(-1,-1), [colors.white, colors.HexColor('#f8f9fa')]),
        ]))
        story.append(t)
        story.append(Spacer(1, 4))

    # Danos do diagrama
    if ex.get('danos'):
        story.append(Spacer(1,6))
        story.append(Paragraph('AVARIAS REGISTRADAS NO DIAGRAMA', st_sec))
        dano_rows=[['Nº','Vista','Tipo','Descrição']]
        for i,d in enumerate(ex.get('danos',[])):
            dano_rows.append([str(i+1), d.get('Vista',''), d.get('Tipo',''), d.get('Descricao','')])
        td=Table(dano_rows,colWidths=[1*cm,3*cm,3*cm,9.5*cm])
        td.setStyle(TableStyle([
            ('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),
            ('FONTSIZE',(0,0),(-1,-1),7),
            ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#fff3cd')),
            ('BOX',(0,0),(-1,-1),0.5,colors.lightgrey),
            ('INNERGRID',(0,0),(-1,-1),0.3,colors.lightgrey),
            ('TOPPADDING',(0,0),(-1,-1),3),
            ('BOTTOMPADDING',(0,0),(-1,-1),3),
            ('LEFTPADDING',(0,0),(-1,-1),5),
        ]))
        story.append(td)
        story.append(Spacer(1,4))
    # Observações gerais
    if ex.get('Observacoes'):
        story.append(Spacer(1,6))
        story.append(Paragraph('OBSERVAÇÕES GERAIS', st_sec))
        story.append(Paragraph(ex['Observacoes'], st_body))

    # Assinatura
    story.append(Spacer(1, 12))
    story.append(HRFlowable(width='100%', thickness=0.5, color=colors.lightgrey))
    story.append(Spacer(1, 6))

    assinatura_b64 = ex.get('Assinatura','')
    if assinatura_b64 and assinatura_b64.startswith('data:image'):
        try:
            from reportlab.platypus import Image as RLImage
            img_data = b64.b64decode(assinatura_b64.split(',')[1])
            img_buf = io.BytesIO(img_data)
            sig_img = RLImage(img_buf, width=6*cm, height=2.5*cm)
            sig_table = Table([[sig_img], [Paragraph('Assinatura do cliente', st_label)]])
            sig_table.setStyle(TableStyle([('ALIGN',(0,0),(-1,-1),'CENTER')]))
            story.append(sig_table)
        except Exception:
            story.append(Paragraph('_' * 40 + '  Assinatura do cliente', st_body))
    else:
        story.append(Table(
            [['_'*40, '   ', '_'*40]],
            colWidths=[7.5*cm, 1.5*cm, 7.5*cm]
        ))
        story.append(Table(
            [['Assinatura do cliente', '', 'Responsável pela vistoria']],
            colWidths=[7.5*cm, 1.5*cm, 7.5*cm],
            style=[('FONTSIZE',(0,0),(-1,-1),7),('FONTNAME',(0,0),(-1,-1),'Helvetica'),
                   ('ALIGN',(0,0),(-1,-1),'CENTER')]
        ))

    doc.build(story)
    buf.seek(0)
    from flask import Response
    return Response(buf.read(), mimetype='application/pdf',
                    headers={'Content-Disposition': f'inline; filename="checklist_{id}.pdf"'})


@app.route('/checklist')
def checklist_page():
    return send_from_directory('static', 'checklist.html')

# ═══════════════════════════════════════════════════════════════════════════════
# RELATÓRIO DRE — FATURAMENTO MENSAL
# ═══════════════════════════════════════════════════════════════════════════════
@app.route('/api/relatorio/dre')
def relatorio_dre():
    conn = get_db(); c = conn.cursor()
    mes     = request.args.get('mes', '')        # YYYY-MM
    visao   = request.args.get('visao', 'competencia')  # competencia | caixa
    segmento= request.args.get('segmento', '')
    
    if not mes:
        conn.close(); return jsonify({'error': 'Informe o mês (YYYY-MM)'}), 400

    dt_ini = mes + '-01'
    # Last day of month
    import calendar
    ano, m = int(mes[:4]), int(mes[5:7])
    ultimo = calendar.monthrange(ano, m)[1]
    dt_fim = f"{mes}-{ultimo:02d}"

    # visao competencia = data de vencimento; visao caixa = data de recebimento
    campo_ar  = 'ar.Vencimento'    if visao == 'competencia' else 'ar.Recebimento'
    campo_cr  = 'cr.Vencimento'    if visao == 'competencia' else 'cr.Recebimento'
    campo_mv  = 'm.DataMovimento'

    status_ar = "ar.Status NOT IN ('Cancelado')" if visao == 'competencia' else "ar.Status IN ('Quitado','Recebido','Parcial')"
    status_cr = "cr.Status NOT IN ('Cancelado')" if visao == 'competencia' else "cr.Status IN ('Quitado','Recebido','Parcial')"

    seg_filter_ar = "AND v.Segmento=?" if segmento else ""
    seg_filter_cr = "AND v.Segmento=?" if segmento else ""
    seg_params    = [segmento] if segmento else []

    # ── 1. Receitas de Aluguel (aluguel_receber) ─────────────────────────────
    c.execute(f"""
        SELECT
            v.Segmento, v.Placa, v.Modelo,
            cl.Razao NomeCliente,
            ar.Vencimento, ar.Recebimento, ar.Status,
            ar.VlrPlano,    ar.VlrProtecao,   ar.VlrTaxaServico,
            ar.VlrKmAdicional, ar.VlrLavagem, ar.VlrAvarias,
            ar.VlrDiariasAdicionais, ar.VlrCaucao,
            ar.IdContrato, ar.Parcela
        FROM aluguel_receber ar
        JOIN veiculos v ON ar.ID_Veiculo = v.ID
        JOIN clientes cl ON ar.ID_Cliente = cl.ID
        WHERE {campo_ar} BETWEEN ? AND ?
          AND {status_ar}
          {seg_filter_ar}
        ORDER BY v.Segmento, ar.Vencimento
    """, [dt_ini, dt_fim] + seg_params)
    rows_ar = [dict(r) for r in c.fetchall()]

    # ── 2. Contas a Receber (recuperação despesas, venda frota etc.) ──────────
    c.execute(f"""
        SELECT
            COALESCE(v.Segmento, 'Outros') Segmento,
            v.Placa, v.Modelo,
            cl.Razao NomeCliente,
            cr.Descricao, cr.Origem,
            cr.Vencimento, cr.Recebimento, cr.Status,
            cr.Valor, cr.VlrRecebido
        FROM contas_receber cr
        LEFT JOIN veiculos v ON cr.ID_Veiculo = v.ID
        LEFT JOIN clientes cl ON cr.ID_Cliente = cl.ID
        WHERE {campo_cr} BETWEEN ? AND ?
          AND {status_cr}
          {seg_filter_cr}
        ORDER BY cr.Origem, cr.Vencimento
    """, [dt_ini, dt_fim] + seg_params)
    rows_cr = [dict(r) for r in c.fetchall()]

    # ── 3. Receitas Manuais (mov_caixa_banco Tipo=Receita, Origem manual/caixa) ─
    c.execute(f"""
        SELECT
            'Outros' Segmento, NULL Placa, NULL Modelo,
            m.Descricao, m.SubTipo Origem,
            {campo_mv} DataRef,
            m.Valor, m.IdPortador,
            p.Portador NomePortador
        FROM mov_caixa_banco m
        LEFT JOIN portadores p ON m.IdPortador = p.ID
        WHERE {campo_mv} BETWEEN ? AND ?
          AND m.Tipo = 'Receita'
          AND m.Origem NOT IN ('Aluguel','ContasReceber','VendaFrota','Financiamento')
        ORDER BY {campo_mv}
    """, [dt_ini, dt_fim])
    rows_mv = [dict(r) for r in c.fetchall()]

    # ── Segmentos disponíveis no período ─────────────────────────────────────
    c.execute("SELECT DISTINCT Segmento FROM veiculos WHERE Segmento IS NOT NULL ORDER BY Segmento")
    segmentos = [r['Segmento'] for r in c.fetchall()]

    conn.close()

    # ── Montagem da estrutura sintética por segmento ─────────────────────────
    def seg_key(s): return s or 'Outros'

    sintetico = {}  # {segmento: {tipo_receita: valor}}
    def add_sin(seg, tipo, valor):
        if seg not in sintetico: sintetico[seg] = {}
        sintetico[seg][tipo] = sintetico[seg].get(tipo, 0) + (valor or 0)

    # Processar aluguel_receber
    for r in rows_ar:
        seg = seg_key(r['Segmento'])
        add_sin(seg, 'Aluguel (Plano)',        r['VlrPlano'] or 0)
        add_sin(seg, 'Proteção',               r['VlrProtecao'] or 0)
        add_sin(seg, 'Taxa de Serviço',        r['VlrTaxaServico'] or 0)
        add_sin(seg, 'KM Adicional',           r['VlrKmAdicional'] or 0)
        add_sin(seg, 'Lavagem',                r['VlrLavagem'] or 0)
        add_sin(seg, 'Avarias',                r['VlrAvarias'] or 0)
        add_sin(seg, 'Diárias Adicionais',     r['VlrDiariasAdicionais'] or 0)
        add_sin(seg, 'Caução',                 r['VlrCaucao'] or 0)

    # Processar contas_receber
    for r in rows_cr:
        seg = seg_key(r['Segmento'])
        tipo = r['Origem'] or r['Descricao'] or 'Outras Receitas'
        valor = r['VlrRecebido'] if visao == 'caixa' else r['Valor']
        add_sin(seg, tipo, valor or 0)

    # Processar mov_caixa_banco manuais
    for r in rows_mv:
        add_sin('Outros', r['Origem'] or r['Descricao'] or 'Receita Diversa', r['Valor'] or 0)

    # Remove tipos com valor zero
    for seg in sintetico:
        sintetico[seg] = {k: round(v, 2) for k, v in sintetico[seg].items() if v != 0}

    # Total geral
    total_geral = sum(sum(tipos.values()) for tipos in sintetico.values())

    return jsonify({
        'mes': mes,
        'visao': visao,
        'dt_ini': dt_ini,
        'dt_fim': dt_fim,
        'segmentos': segmentos,
        'sintetico': sintetico,
        'analitico': {
            'aluguel':   rows_ar,
            'cr':        rows_cr,
            'manual':    rows_mv,
        },
        'total_geral': round(total_geral, 2),
    })

@app.route('/api/relatorio/dre/pdf')
def relatorio_dre_pdf():
    import io, calendar
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT

    mes      = request.args.get('mes', '')
    visao    = request.args.get('visao', 'competencia')
    segmento = request.args.get('segmento', '')

    if not mes:
        return jsonify({'error': 'Informe o mês'}), 400

    # Reuse the same logic from relatorio_dre
    conn = get_db(); c = conn.cursor()
    ano_m, m_m = int(mes[:4]), int(mes[5:7])
    ultimo = calendar.monthrange(ano_m, m_m)[1]
    dt_ini = mes + '-01'
    dt_fim = f"{mes}-{ultimo:02d}"
    meses_pt = ['Janeiro','Fevereiro','Março','Abril','Maio','Junho',
                'Julho','Agosto','Setembro','Outubro','Novembro','Dezembro']
    mes_label = f"{meses_pt[m_m-1]}/{ano_m}"
    visao_label = 'Competência (Vencimento)' if visao == 'competencia' else 'Caixa (Recebimento)'

    campo_ar = 'ar.Vencimento' if visao == 'competencia' else 'ar.Recebimento'
    campo_cr = 'cr.Vencimento' if visao == 'competencia' else 'cr.Recebimento'
    status_ar = "ar.Status NOT IN ('Cancelado')" if visao == 'competencia' else "ar.Status IN ('Quitado','Recebido','Parcial')"
    status_cr = "cr.Status NOT IN ('Cancelado')" if visao == 'competencia' else "cr.Status IN ('Quitado','Recebido','Parcial')"
    seg_filter = "AND v.Segmento=?" if segmento else ""
    seg_params = [segmento] if segmento else []

    c.execute(f"""SELECT v.Segmento, v.Placa, v.Modelo, cl.Razao NomeCliente,
                         ar.Vencimento, ar.Recebimento, ar.Status,
                         ar.VlrPlano, ar.VlrProtecao, ar.VlrTaxaServico,
                         ar.VlrKmAdicional, ar.VlrLavagem, ar.VlrAvarias,
                         ar.VlrDiariasAdicionais, ar.VlrCaucao
                  FROM aluguel_receber ar
                  JOIN veiculos v ON ar.ID_Veiculo=v.ID
                  JOIN clientes cl ON ar.ID_Cliente=cl.ID
                  WHERE {campo_ar} BETWEEN ? AND ? AND {status_ar} {seg_filter}
                  ORDER BY v.Segmento, ar.Vencimento""", [dt_ini, dt_fim]+seg_params)
    rows_ar = [dict(r) for r in c.fetchall()]

    c.execute(f"""SELECT COALESCE(v.Segmento,'Outros') Segmento, v.Placa, v.Modelo,
                         cl.Razao NomeCliente, cr.Descricao, cr.Origem,
                         cr.Vencimento, cr.Recebimento, cr.Status,
                         cr.Valor, cr.VlrRecebido
                  FROM contas_receber cr
                  LEFT JOIN veiculos v ON cr.ID_Veiculo=v.ID
                  LEFT JOIN clientes cl ON cr.ID_Cliente=cl.ID
                  WHERE {campo_cr} BETWEEN ? AND ? AND {status_cr} {seg_filter}
                  ORDER BY cr.Origem, cr.Vencimento""", [dt_ini, dt_fim]+seg_params)
    rows_cr = [dict(r) for r in c.fetchall()]

    c.execute(f"""SELECT m.Descricao, m.SubTipo Origem, m.DataMovimento DataRef, m.Valor
                  FROM mov_caixa_banco m
                  WHERE m.DataMovimento BETWEEN ? AND ? AND m.Tipo='Receita'
                  AND m.Origem NOT IN ('Aluguel','ContasReceber','VendaFrota','Financiamento')
                  ORDER BY m.DataMovimento""", [dt_ini, dt_fim])
    rows_mv = [dict(r) for r in c.fetchall()]

    c.execute("SELECT NomeEmpresa, CNPJ FROM config_empresa LIMIT 1")
    emp = c.fetchone(); conn.close()
    empresa_nome = emp['NomeEmpresa'] if emp else 'RentGest Pro'

    # Build sintetico
    sintetico = {}
    def add_s(seg, tipo, valor):
        if seg not in sintetico: sintetico[seg] = {}
        sintetico[seg][tipo] = sintetico[seg].get(tipo, 0) + (valor or 0)

    for r in rows_ar:
        seg = r['Segmento'] or 'Outros'
        add_s(seg,'Aluguel (Plano)', r['VlrPlano'] or 0)
        add_s(seg,'Proteção',        r['VlrProtecao'] or 0)
        add_s(seg,'Taxa de Serviço', r['VlrTaxaServico'] or 0)
        add_s(seg,'KM Adicional',    r['VlrKmAdicional'] or 0)
        outros = (r['VlrLavagem'] or 0)+(r['VlrAvarias'] or 0)+(r['VlrDiariasAdicionais'] or 0)+(r['VlrCaucao'] or 0)
        if outros: add_s(seg,'Outros (Lavagem/Avarias/Adicionais)', outros)
    for r in rows_cr:
        seg = r['Segmento'] or 'Outros'
        tipo = r['Origem'] or r['Descricao'] or 'Outras Receitas'
        valor = (r['VlrRecebido'] if visao == 'caixa' else r['Valor']) or 0
        add_s(seg, tipo, valor)
    for r in rows_mv:
        add_s('Outros', r['Origem'] or r['Descricao'] or 'Receita Diversa', r['Valor'] or 0)

    segs = sorted(sintetico.keys())
    todos_tipos = list(dict.fromkeys(t for s in segs for t in sintetico[s]))
    total_geral = sum(sum(v for v in sintetico[s].values()) for s in segs)

    def fmt(v): return f"R$ {v:,.2f}".replace(',','X').replace('.',',').replace('X','.')

    # ── BUILD PDF ─────────────────────────────────────────────────────────────
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4),
                            rightMargin=1.5*cm, leftMargin=1.5*cm,
                            topMargin=1.5*cm, bottomMargin=1.5*cm)
    acc  = colors.HexColor('#00d994')
    dark = colors.HexColor('#0d1117')
    gray = colors.HexColor('#f5f5f5')
    mid  = colors.HexColor('#e8e8e8')

    S = getSampleStyleSheet()
    sT  = ParagraphStyle('T',  fontSize=16, fontName='Helvetica-Bold', spaceAfter=2, alignment=TA_CENTER)
    sS  = ParagraphStyle('S',  fontSize=9,  fontName='Helvetica',      spaceAfter=2, alignment=TA_CENTER, textColor=colors.grey)
    sH2 = ParagraphStyle('H2', fontSize=10, fontName='Helvetica-Bold', spaceBefore=12, spaceAfter=4, textColor=dark)
    sB  = ParagraphStyle('B',  fontSize=8,  fontName='Helvetica',      spaceAfter=2, leading=11)
    sR  = ParagraphStyle('R',  fontSize=8,  fontName='Helvetica',      spaceAfter=2, leading=11, alignment=TA_RIGHT)

    story = []

    # Header
    story.append(Paragraph(empresa_nome, sT))
    story.append(Paragraph(f'RELATÓRIO DE FATURAMENTO MENSAL — {mes_label.upper()}', sT))
    story.append(Paragraph(f'Visão: {visao_label}' + (f' | Segmento: {segmento}' if segmento else ''), sS))
    story.append(HRFlowable(width='100%', thickness=2, color=acc, spaceAfter=8))

    # KPI summary
    kpi_data = [['Segmento', 'Total', '% do Faturamento']]
    for seg in segs:
        tot = sum(sintetico[seg].values())
        pct = f"{tot/total_geral*100:.1f}%" if total_geral else '—'
        kpi_data.append([seg, fmt(tot), pct])
    kpi_data.append(['TOTAL GERAL', fmt(total_geral), '100%'])

    kpi_cols = [10*cm, 5*cm, 5*cm]
    kt = Table(kpi_data, colWidths=kpi_cols)
    kt.setStyle(TableStyle([
        ('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('FONTNAME',(0,-1),(-1,-1),'Helvetica-Bold'),
        ('FONTSIZE',(0,0),(-1,-1),8),
        ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e8f5e9')),
        ('BACKGROUND',(0,-1),(-1,-1),colors.HexColor('#d1fae5')),
        ('ALIGN',(1,0),(-1,-1),'RIGHT'),
        ('BOX',(0,0),(-1,-1),0.5,colors.lightgrey),
        ('INNERGRID',(0,0),(-1,-1),0.3,colors.lightgrey),
        ('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4),
        ('LEFTPADDING',(0,0),(-1,-1),6),
        ('ROWBACKGROUNDS',(0,1),(-2,-2),[colors.white, gray]),
    ]))
    story.append(Paragraph('Resumo por Segmento', sH2))
    story.append(kt)
    story.append(Spacer(1, 8))

    # Sintetico por tipo x segmento
    story.append(Paragraph('Sintético — Receitas por Tipo e Segmento', sH2))
    sin_head = ['Tipo de Receita'] + segs + ['Total', '%']
    seg_cols_w = min(4.5*cm, 22*cm / (len(segs)+3))
    sin_col_w = [7*cm] + [seg_cols_w]*len(segs) + [3.5*cm, 2*cm]

    sin_data = [sin_head]
    for tipo in todos_tipos:
        vals = [sintetico[s].get(tipo, 0) for s in segs]
        tot  = sum(vals)
        if tot == 0: continue
        pct  = f"{tot/total_geral*100:.1f}%" if total_geral else '—'
        row  = [tipo] + [fmt(v) if v else '—' for v in vals] + [fmt(tot), pct]
        sin_data.append(row)

    tot_row = ['TOTAL'] + [fmt(sum(sintetico[s].get(t,0) for t in todos_tipos)) for s in segs] + [fmt(total_geral), '100%']
    sin_data.append(tot_row)

    st = Table(sin_data, colWidths=sin_col_w)
    st.setStyle(TableStyle([
        ('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('FONTNAME',(0,-1),(-1,-1),'Helvetica-Bold'),
        ('FONTSIZE',(0,0),(-1,-1),7),
        ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e6f1fb')),
        ('BACKGROUND',(0,-1),(-1,-1),colors.HexColor('#d1fae5')),
        ('ALIGN',(1,0),(-1,-1),'RIGHT'),
        ('BOX',(0,0),(-1,-1),0.5,colors.lightgrey),
        ('INNERGRID',(0,0),(-1,-1),0.3,colors.lightgrey),
        ('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3),
        ('LEFTPADDING',(0,0),(-1,-1),5),
        ('ROWBACKGROUNDS',(0,1),(-2,-2),[colors.white, gray]),
    ]))
    story.append(st)
    story.append(Spacer(1, 10))

    # Analítico aluguel
    if rows_ar:
        story.append(Paragraph(f'Analítico — Receitas de Locação ({len(rows_ar)} parcelas)', sH2))
        ar_head = ['Segmento','Placa','Cliente','Vencto','Recebto','Status','Plano','Proteção','Serviço','KM Adic.','Outros','Total']
        ar_cols = [3.5*cm,2*cm,5.5*cm,2*cm,2*cm,2*cm,2.5*cm,2.5*cm,2*cm,2*cm,2*cm,2.5*cm]
        ar_data = [ar_head]
        tot_plano=tot_prot=tot_serv=tot_km=tot_out=tot_ar = 0
        for r in rows_ar:
            outros = (r['VlrLavagem'] or 0)+(r['VlrAvarias'] or 0)+(r['VlrDiariasAdicionais'] or 0)+(r['VlrCaucao'] or 0)
            tot    = (r['VlrPlano'] or 0)+(r['VlrProtecao'] or 0)+(r['VlrTaxaServico'] or 0)+(r['VlrKmAdicional'] or 0)+outros
            tot_plano+=r['VlrPlano'] or 0; tot_prot+=r['VlrProtecao'] or 0
            tot_serv+=r['VlrTaxaServico'] or 0; tot_km+=r['VlrKmAdicional'] or 0
            tot_out+=outros; tot_ar+=tot
            nm = (r['NomeCliente'] or '—')[:28]
            ar_data.append([r['Segmento'] or '—', r['Placa'] or '—', nm,
                (r['Vencimento'] or '')[-5:].replace('-','/') if r['Vencimento'] else '—',
                (r['Recebimento'] or '')[-5:].replace('-','/') if r['Recebimento'] else '—',
                r['Status'] or '—',
                fmt(r['VlrPlano']) if r['VlrPlano'] else '—',
                fmt(r['VlrProtecao']) if r['VlrProtecao'] else '—',
                fmt(r['VlrTaxaServico']) if r['VlrTaxaServico'] else '—',
                fmt(r['VlrKmAdicional']) if r['VlrKmAdicional'] else '—',
                fmt(outros) if outros else '—',
                fmt(tot)])
        ar_data.append(['TOTAL','','','','','',fmt(tot_plano),fmt(tot_prot),fmt(tot_serv),fmt(tot_km),fmt(tot_out),fmt(tot_ar)])
        art = Table(ar_data, colWidths=ar_cols)
        art.setStyle(TableStyle([
            ('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('FONTNAME',(0,-1),(-1,-1),'Helvetica-Bold'),
            ('FONTSIZE',(0,0),(-1,-1),6.5),
            ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#fff3cd')),
            ('BACKGROUND',(0,-1),(-1,-1),colors.HexColor('#d1fae5')),
            ('ALIGN',(3,0),(-1,-1),'RIGHT'),
            ('BOX',(0,0),(-1,-1),0.5,colors.lightgrey),
            ('INNERGRID',(0,0),(-1,-1),0.3,colors.lightgrey),
            ('TOPPADDING',(0,0),(-1,-1),2),('BOTTOMPADDING',(0,0),(-1,-1),2),
            ('LEFTPADDING',(0,0),(-1,-1),4),
            ('ROWBACKGROUNDS',(0,1),(-2,-2),[colors.white, gray]),
        ]))
        story.append(art)
        story.append(Spacer(1, 8))

    # Analítico outras receitas
    outros_rows = [
        *[{**r,'_v': (r['VlrRecebido'] if visao=='caixa' else r['Valor']) or 0,'_tipo':r['Origem'] or 'C/Receber'} for r in rows_cr],
        *[{**r,'_v':r['Valor'] or 0,'_tipo':r['Origem'] or 'Manual','Segmento':'Outros','Placa':'—','NomeCliente':'—','Vencimento':r.get('DataRef'),'Recebimento':None,'Status':'—'} for r in rows_mv],
    ]
    if outros_rows:
        story.append(Paragraph(f'Analítico — Outras Receitas ({len(outros_rows)} lançamentos)', sH2))
        ot_head = ['Tipo','Segmento','Placa','Cliente','Descrição','Vencto','Recebto','Status','Valor']
        ot_cols = [3.5*cm,3*cm,2*cm,5*cm,6*cm,2*cm,2*cm,2*cm,3*cm]
        ot_data = [ot_head]
        tot_ot = 0
        for r in outros_rows:
            tot_ot += r['_v']
            nm = (r.get('NomeCliente') or '—')[:25]
            desc = (r.get('Descricao') or r.get('Origem') or '—')[:35]
            ot_data.append([r['_tipo'], r.get('Segmento') or '—', r.get('Placa') or '—',
                nm, desc,
                (r.get('Vencimento') or '')[-5:].replace('-','/') if r.get('Vencimento') else '—',
                (r.get('Recebimento') or '')[-5:].replace('-','/') if r.get('Recebimento') else '—',
                r.get('Status') or '—', fmt(r['_v'])])
        ot_data.append(['TOTAL','','','','','','','',fmt(tot_ot)])
        ott = Table(ot_data, colWidths=ot_cols)
        ott.setStyle(TableStyle([
            ('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('FONTNAME',(0,-1),(-1,-1),'Helvetica-Bold'),
            ('FONTSIZE',(0,0),(-1,-1),6.5),
            ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#f3e8ff')),
            ('BACKGROUND',(0,-1),(-1,-1),colors.HexColor('#d1fae5')),
            ('ALIGN',(8,0),(8,-1),'RIGHT'),
            ('BOX',(0,0),(-1,-1),0.5,colors.lightgrey),
            ('INNERGRID',(0,0),(-1,-1),0.3,colors.lightgrey),
            ('TOPPADDING',(0,0),(-1,-1),2),('BOTTOMPADDING',(0,0),(-1,-1),2),
            ('LEFTPADDING',(0,0),(-1,-1),4),
            ('ROWBACKGROUNDS',(0,1),(-2,-2),[colors.white, gray]),
        ]))
        story.append(ott)

    # Footer
    story.append(Spacer(1, 10))
    story.append(HRFlowable(width='100%', thickness=0.5, color=colors.lightgrey, spaceAfter=4))
    story.append(Paragraph(
        f'RentGest Pro — Gerado em {date.today().strftime("%d/%m/%Y")} — {visao_label}',
        ParagraphStyle('foot', fontSize=7, fontName='Helvetica', textColor=colors.grey, alignment=TA_CENTER)
    ))

    doc.build(story)
    buf.seek(0)
    from flask import Response
    fname = f"Faturamento_{mes}.pdf"
    return Response(buf.read(), mimetype='application/pdf',
                    headers={'Content-Disposition': f'inline; filename="{fname}"'})

@app.route('/api/relatorio/dre/pdf_locacao')
def relatorio_dre_pdf_locacao():
    """PDF simplificado: apenas Analítico Receitas de Locação, sem colunas de componentes."""
    import io, calendar
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT

    mes      = request.args.get('mes', '')
    visao    = request.args.get('visao', 'competencia')
    segmento = request.args.get('segmento', '')

    if not mes:
        return jsonify({'error': 'Informe o mês'}), 400

    ano_m, m_m = int(mes[:4]), int(mes[5:7])
    ultimo = calendar.monthrange(ano_m, m_m)[1]
    dt_ini = mes + '-01'
    dt_fim = f"{mes}-{ultimo:02d}"
    meses_pt = ['Janeiro','Fevereiro','Março','Abril','Maio','Junho',
                'Julho','Agosto','Setembro','Outubro','Novembro','Dezembro']
    mes_label   = f"{meses_pt[m_m-1]}/{ano_m}"
    visao_label = 'Competência (Vencimento)' if visao == 'competencia' else 'Caixa (Recebimento)'

    campo_ar  = 'ar.Vencimento' if visao == 'competencia' else 'ar.Recebimento'
    status_ar = "ar.Status NOT IN ('Cancelado')" if visao == 'competencia' else "ar.Status IN ('Quitado','Recebido','Parcial')"
    seg_filter = "AND v.Segmento=?" if segmento else ""
    seg_params = [segmento] if segmento else []

    conn = get_db(); c = conn.cursor()
    c.execute(f"""SELECT v.Segmento, v.Placa, v.Modelo, cl.Razao NomeCliente,
                         ar.Vencimento, ar.Recebimento, ar.Status,
                         ar.VlrPlano, ar.VlrProtecao, ar.VlrTaxaServico,
                         ar.VlrKmAdicional, ar.VlrLavagem, ar.VlrAvarias,
                         ar.VlrDiariasAdicionais, ar.VlrCaucao,
                         ca.NContratoAluguel
                  FROM aluguel_receber ar
                  JOIN veiculos v ON ar.ID_Veiculo=v.ID
                  JOIN clientes cl ON ar.ID_Cliente=cl.ID
                  JOIN contratos_aluguel ca ON ar.IdContrato=ca.ID
                  WHERE {campo_ar} BETWEEN ? AND ? AND {status_ar} {seg_filter}
                  ORDER BY v.Segmento, cl.Razao, ar.Vencimento""",
              [dt_ini, dt_fim] + seg_params)
    rows_ar = [dict(r) for r in c.fetchall()]

    c.execute("SELECT NomeEmpresa FROM config_empresa LIMIT 1")
    emp = c.fetchone(); conn.close()
    empresa_nome = emp['NomeEmpresa'] if emp else 'RentGest Pro'

    def fmt(v):
        v = v or 0
        return f"R$ {v:,.2f}".replace(',','X').replace('.',',').replace('X','.')

    def fmtd(s):
        if not s: return '—'
        return s[8:10] + '/' + s[5:7] + '/' + s[:4] if len(s) >= 10 else s

    # ── PDF ──────────────────────────────────────────────────────────────────
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4),
                            rightMargin=1.5*cm, leftMargin=1.5*cm,
                            topMargin=1.5*cm, bottomMargin=1.5*cm)
    acc  = colors.HexColor('#00d994')
    dark = colors.HexColor('#0d1117')
    gray = colors.HexColor('#f5f5f5')

    S   = getSampleStyleSheet()
    sT  = ParagraphStyle('T',  fontSize=15, fontName='Helvetica-Bold', spaceAfter=2, alignment=TA_CENTER)
    sS  = ParagraphStyle('S',  fontSize=9,  fontName='Helvetica',      spaceAfter=2, alignment=TA_CENTER, textColor=colors.grey)
    sH2 = ParagraphStyle('H2', fontSize=10, fontName='Helvetica-Bold', spaceBefore=10, spaceAfter=4)
    sF  = ParagraphStyle('F',  fontSize=7,  fontName='Helvetica',      textColor=colors.grey, alignment=TA_CENTER)

    story = []

    # Cabeçalho
    story.append(Paragraph(empresa_nome, sT))
    story.append(Paragraph(f'RECEITAS DE LOCAÇÃO — {mes_label.upper()}', sT))
    story.append(Paragraph(f'Visão: {visao_label}' + (f'  |  Segmento: {segmento}' if segmento else ''), sS))
    story.append(HRFlowable(width='100%', thickness=2, color=acc, spaceAfter=10))

    if not rows_ar:
        story.append(Paragraph('Nenhuma parcela encontrada para o período selecionado.', sH2))
    else:
        story.append(Paragraph(f'Analítico — Receitas de Locação  ({len(rows_ar)} parcelas)', sH2))

        # Colunas: Contrato | Segmento | Placa | Modelo | Cliente | Vencimento | Recebimento | Status | Total
        head = ['Contrato', 'Segmento', 'Placa', 'Modelo', 'Cliente',
                'Vencimento', 'Recebimento', 'Status', 'Total']
        # col widths (landscape A4 = ~27cm usable)
        col_w = [3.2*cm, 3*cm, 2*cm, 4*cm, 5.5*cm,
                 2.3*cm, 2.3*cm, 2*cm, 2.7*cm]

        data = [head]
        total_geral = 0
        for r in rows_ar:
            tot = ((r['VlrPlano'] or 0) + (r['VlrProtecao'] or 0) +
                   (r['VlrTaxaServico'] or 0) + (r['VlrKmAdicional'] or 0) +
                   (r['VlrLavagem'] or 0) + (r['VlrAvarias'] or 0) +
                   (r['VlrDiariasAdicionais'] or 0) + (r['VlrCaucao'] or 0))
            total_geral += tot
            st = r['Status'] or '—'
            data.append([
                r['NContratoAluguel'] or '—',
                r['Segmento'] or '—',
                r['Placa'] or '—',
                (r['Modelo'] or '—')[:22],
                (r['NomeCliente'] or '—')[:28],
                fmtd(r['Vencimento']),
                fmtd(r['Recebimento']),
                st,
                fmt(tot),
            ])

        # Totais por segmento
        segs = {}
        for r in rows_ar:
            sg = r['Segmento'] or 'Outros'
            t  = sum(r.get(f, 0) or 0 for f in [
                'VlrPlano','VlrProtecao','VlrTaxaServico','VlrKmAdicional',
                'VlrLavagem','VlrAvarias','VlrDiariasAdicionais','VlrCaucao'])
            segs[sg] = segs.get(sg, 0) + t

        # Footer row
        data.append(['TOTAL GERAL', '', '', '', '', '', '', '', fmt(total_geral)])

        t = Table(data, colWidths=col_w, repeatRows=1)
        t.setStyle(TableStyle([
            # Header
            ('FONTNAME',  (0,0), (-1,0),  'Helvetica-Bold'),
            ('FONTSIZE',  (0,0), (-1,-1), 7.5),
            ('BACKGROUND',(0,0), (-1,0),  colors.HexColor('#e6f1fb')),
            # Footer
            ('FONTNAME',  (0,-1),(-1,-1), 'Helvetica-Bold'),
            ('BACKGROUND',(0,-1),(-1,-1), colors.HexColor('#d1fae5')),
            # Grid
            ('BOX',       (0,0), (-1,-1), 0.5, colors.lightgrey),
            ('INNERGRID', (0,0), (-1,-1), 0.3, colors.lightgrey),
            # Padding
            ('TOPPADDING',   (0,0),(-1,-1), 3),
            ('BOTTOMPADDING',(0,0),(-1,-1), 3),
            ('LEFTPADDING',  (0,0),(-1,-1), 4),
            # Align Total right
            ('ALIGN', (8,0),(8,-1), 'RIGHT'),
            # Alternating rows
            ('ROWBACKGROUNDS',(0,1),(-1,-2),[colors.white, gray]),
            # Status coloring
        ]))
        story.append(t)
        story.append(Spacer(1, 8))

        # Resumo por segmento
        if len(segs) > 1:
            story.append(Paragraph('Resumo por segmento', sH2))
            seg_data = [['Segmento', 'Total', '% do Período']]
            for sg, vt in sorted(segs.items(), key=lambda x: -x[1]):
                pct = f"{vt/total_geral*100:.1f}%" if total_geral else '—'
                seg_data.append([sg, fmt(vt), pct])
            seg_data.append(['TOTAL', fmt(total_geral), '100%'])
            st2 = Table(seg_data, colWidths=[8*cm, 4*cm, 3*cm])
            st2.setStyle(TableStyle([
                ('FONTNAME',  (0,0), (-1,0),  'Helvetica-Bold'),
                ('FONTNAME',  (0,-1),(-1,-1), 'Helvetica-Bold'),
                ('FONTSIZE',  (0,0), (-1,-1), 8),
                ('BACKGROUND',(0,0), (-1,0),  colors.HexColor('#e8f5e9')),
                ('BACKGROUND',(0,-1),(-1,-1), colors.HexColor('#d1fae5')),
                ('ALIGN', (1,0),(2,-1), 'RIGHT'),
                ('BOX',       (0,0), (-1,-1), 0.5, colors.lightgrey),
                ('INNERGRID', (0,0), (-1,-1), 0.3, colors.lightgrey),
                ('TOPPADDING',   (0,0),(-1,-1), 4),
                ('BOTTOMPADDING',(0,0),(-1,-1), 4),
                ('LEFTPADDING',  (0,0),(-1,-1), 6),
                ('ROWBACKGROUNDS',(0,1),(-2,-2),[colors.white, gray]),
            ]))
            story.append(st2)

    # Rodapé
    story.append(Spacer(1, 10))
    story.append(HRFlowable(width='100%', thickness=0.5, color=colors.lightgrey, spaceAfter=4))
    story.append(Paragraph(
        f'RentGest Pro  ·  Receitas de Locação  ·  {mes_label}  ·  {visao_label}  ·  Gerado em {date.today().strftime("%d/%m/%Y")}',
        sF))

    doc.build(story)
    buf.seek(0)
    from flask import Response
    fname = f"Faturamento_{mes}.pdf"
    return Response(buf.read(), mimetype='application/pdf',
                    headers={'Content-Disposition': f'inline; filename="{fname}"'})

# ═══════════════════════════════════════════════════════════════
# MÓDULO CONTRATOS DE FROTA
# ═══════════════════════════════════════════════════════════════

import csv as _csv_mod
import io as _io_mod

def _frota_num_contrato(conn, c):
    """Gera próximo número CF-AAAA-NNN."""
    from datetime import date
    ano = date.today().year
    c.execute("SELECT COUNT(*) n FROM contratos_frota WHERE NContrato LIKE ?", (f"CF-{ano}-%",))
    n = (c.fetchone()['n'] or 0) + 1
    return f"CF-{ano}-{n:03d}"

def _frota_calc_distribuicao(conn, c, medicao_id):
    """Calcula peso % de cada veículo e distribui o valor da medição."""
    from datetime import date
    c.execute("SELECT * FROM contratos_frota_medicoes WHERE ID=?", (medicao_id,))
    med = c.fetchone()
    if not med: return
    valor_total = med['ValorTotal']
    c.execute("""SELECT cfv.*, v.Placa FROM contratos_frota_veiculos cfv
                 LEFT JOIN veiculos v ON cfv.ID_Veiculo=v.ID
                 WHERE cfv.ID_Contrato=? AND cfv.Ativo=1""", (med['ID_Contrato'],))
    veics = [dict(r) for r in c.fetchall()]
    ano_atual = date.today().year
    # Calc cap ajustada
    for v in veics:
        idade = ano_atual - (v['AnoFabricacao'] or ano_atual)
        fator = max(0, 1 - idade * 0.05)
        v['_cap_aj'] = (v['CapacidadeNominal'] or 0) * fator
        v['_fator']  = fator
    cap_total = sum(v['_cap_aj'] for v in veics)
    if cap_total <= 0: return
    # Delete previous distribution for this medicao
    c.execute("DELETE FROM contratos_frota_distribuicao WHERE ID_Medicao=?", (medicao_id,))
    for v in veics:
        peso = v['_cap_aj'] / cap_total
        val_v = round(valor_total * peso, 2)
        c.execute("""INSERT INTO contratos_frota_distribuicao
                     (ID_Medicao,ID_VeiculoVinculo,Placa,AnoFabricacao,CapNominal,FatorDep,CapAjustada,PesoPct,ValorVeiculo)
                     VALUES(?,?,?,?,?,?,?,?,?)""",
                  (medicao_id, v['ID'], v['Placa'] or '', v['AnoFabricacao'] or 0,
                   v['CapacidadeNominal'] or 0, v['_fator'], v['_cap_aj'], peso, val_v))

# ── R1: Tabela de Produtos ────────────────────────────────────────────────────
@app.route('/api/frota-r1/status', methods=['GET'])
def frota_r1_status():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT COUNT(*) n, MAX(Versao) v, MAX(UpdatedAt) u FROM frota_produtos_r1")
    r = c.fetchone(); conn.close()
    return jsonify({'total': r['n'] or 0, 'versao': r['v'] or 0, 'updated': r['u'] or ''})

@app.route('/api/frota-r1/importar', methods=['POST'])
def frota_r1_importar():
    if 'file' not in request.files:
        return jsonify({'error': 'Arquivo não enviado'}), 400
    f = request.files['file']
    raw = f.read()
    # Try UTF-8 then latin-1
    try: text = raw.decode('utf-8')
    except: text = raw.decode('latin-1')
    conn = get_db(); c = conn.cursor()
    # Get current version
    c.execute("SELECT MAX(Versao) v FROM frota_produtos_r1")
    versao = (c.fetchone()['v'] or 0) + 1
    reader = _csv_mod.DictReader(_io_mod.StringIO(text), delimiter=';')
    count = 0
    for row in reader:
        try:
            cod  = (row.get('Código') or row.get('Codigo') or '').strip()
            desc = (row.get('Descrição') or row.get('Descricao') or '').strip()
            fat  = int((row.get('Fator') or '1').strip().lstrip('0') or '1')
            fath = float((row.get('Fator Hecto') or row.get('FatorHecto') or '0').strip().replace(',','.'))
            if not cod: continue
            c.execute("""INSERT INTO frota_produtos_r1(Codigo,Descricao,Fator,FatorHecto,Versao)
                         VALUES(?,?,?,?,?)
                         ON CONFLICT(Codigo) DO UPDATE SET Descricao=excluded.Descricao,
                         Fator=excluded.Fator, FatorHecto=excluded.FatorHecto,
                         Versao=excluded.Versao, UpdatedAt=CURRENT_TIMESTAMP""",
                      (cod, desc, fat, fath, versao))
            count += 1
        except Exception: continue
    conn.commit(); conn.close()
    return jsonify({'ok': True, 'total': count, 'versao': versao})

# ── Contratos de Frota ────────────────────────────────────────────────────────
@app.route('/api/contratos-frota', methods=['GET','POST'])
def contratos_frota_list():
    conn = get_db(); c = conn.cursor()
    if request.method == 'GET':
        status = request.args.get('status','')
        sql = """SELECT cf.*, cl.Razao NomeCliente
                 FROM contratos_frota cf
                 JOIN clientes cl ON cf.ID_Cliente=cl.ID
                 WHERE 1=1"""
        params = []
        if status: sql += " AND cf.Status=?"; params.append(status)
        sql += " ORDER BY cf.CreatedAt DESC"
        c.execute(sql, params)
        rows = [dict(r) for r in c.fetchall()]
        for row in rows:
            c.execute("SELECT CodFilial FROM contratos_frota_filiais WHERE ID_Contrato=?", (row['ID'],))
            row['filiais'] = [r['CodFilial'] for r in c.fetchall()]
            c.execute("SELECT COUNT(*) n FROM contratos_frota_veiculos WHERE ID_Contrato=? AND Ativo=1", (row['ID'],))
            row['num_veiculos'] = c.fetchone()['n']
            # Last medicao
            c.execute("""SELECT MesReferencia, VolumeMedido, ValorTotal, Status
                         FROM contratos_frota_medicoes WHERE ID_Contrato=?
                         ORDER BY MesReferencia DESC LIMIT 1""", (row['ID'],))
            lm = c.fetchone()
            row['ultima_medicao'] = dict(lm) if lm else None
        conn.close(); return jsonify(rows)

    d = request.get_json(force=True, silent=True) or {}
    if not d.get('ID_Cliente'): return jsonify({'error':'Cliente obrigatório'}),400
    if not d.get('DataInicio') or not d.get('DataFim'): return jsonify({'error':'Datas obrigatórias'}),400
    if d['DataInicio'] > d['DataFim']: return jsonify({'error':'Data início deve ser anterior ao fim'}),400
    ncontrato = _frota_num_contrato(conn, c)
    c.execute("""INSERT INTO contratos_frota(NContrato,ID_Cliente,DataInicio,DataFim,ValorPorUnidade,TipoMedicao,Status,Observacoes)
                 VALUES(?,?,?,?,?,?,?,?)""",
              (ncontrato, d['ID_Cliente'], d['DataInicio'], d['DataFim'],
               float(d.get('ValorPorUnidade',0) or 0),
               d.get('TipoMedicao','HL'), d.get('Status','Ativo'), d.get('Observacoes','')))
    cid = c.lastrowid
    # Filiais
    for cod in (d.get('filiais') or []):
        cod = str(cod).strip()
        if cod: c.execute("INSERT INTO contratos_frota_filiais(ID_Contrato,CodFilial) VALUES(?,?)", (cid, cod))
    # Veículos
    for vd in (d.get('veiculos') or []):
        c.execute("""INSERT INTO contratos_frota_veiculos(ID_Contrato,ID_Veiculo,CapacidadeNominal,AnoFabricacao,DataVinculo)
                     VALUES(?,?,?,?,CURRENT_TIMESTAMP)""",
                  (cid, vd['ID_Veiculo'], float(vd.get('CapacidadeNominal',0) or 0),
                   int(vd.get('AnoFabricacao',0) or 0)))
        c.execute("UPDATE veiculos SET Status='Locado' WHERE ID=? AND Status NOT IN ('Inativo','Manutencao')", (vd['ID_Veiculo'],))
    conn.commit(); conn.close()
    return jsonify({'id': cid, 'NContrato': ncontrato})

@app.route('/api/contratos-frota/<int:id>', methods=['GET','PUT','DELETE'])
def contratos_frota_item(id):
    conn = get_db(); c = conn.cursor()
    if request.method == 'DELETE':
        c.execute("UPDATE contratos_frota SET Status='Encerrado' WHERE ID=?", (id,))
        conn.commit(); conn.close(); return jsonify({'ok':True})
    if request.method == 'GET':
        c.execute("""SELECT cf.*, cl.Razao NomeCliente, cl.CNPJouCPF DocCliente,
                            cl.EmailFinanceiro, cl.Email EmailCliente,
                            cl.ResponsavelFinanceiro, cl.TelefoneFinanceiro
                     FROM contratos_frota cf JOIN clientes cl ON cf.ID_Cliente=cl.ID WHERE cf.ID=?""", (id,))
        row = c.fetchone()
        if not row: conn.close(); return jsonify({'error':'Não encontrado'}),404
        result = dict(row)
        c.execute("SELECT CodFilial FROM contratos_frota_filiais WHERE ID_Contrato=?", (id,))
        result['filiais'] = [r['CodFilial'] for r in c.fetchall()]
        c.execute("""SELECT cfv.*, v.Placa, v.Modelo, v.Marca FROM contratos_frota_veiculos cfv
                     LEFT JOIN veiculos v ON cfv.ID_Veiculo=v.ID WHERE cfv.ID_Contrato=? ORDER BY cfv.Ativo DESC, cfv.DataVinculo""", (id,))
        result['veiculos'] = [dict(r) for r in c.fetchall()]
        c.execute("""SELECT * FROM contratos_frota_medicoes WHERE ID_Contrato=? ORDER BY MesReferencia DESC""", (id,))
        result['medicoes'] = [dict(r) for r in c.fetchall()]
        conn.close(); return jsonify(result)
    d = request.get_json(force=True, silent=True) or {}
    c.execute("""UPDATE contratos_frota SET DataInicio=?,DataFim=?,ValorPorUnidade=?,
                 TipoMedicao=?,Status=?,Observacoes=? WHERE ID=?""",
              (d.get('DataInicio'), d.get('DataFim'), float(d.get('ValorPorUnidade',0) or 0),
               d.get('TipoMedicao','HL'), d.get('Status','Ativo'), d.get('Observacoes',''), id))
    # Update filiais
    if 'filiais' in d:
        c.execute("DELETE FROM contratos_frota_filiais WHERE ID_Contrato=?", (id,))
        for cod in d['filiais']:
            cod = str(cod).strip()
            if cod: c.execute("INSERT INTO contratos_frota_filiais(ID_Contrato,CodFilial) VALUES(?,?)", (id, cod))
    conn.commit(); conn.close(); return jsonify({'ok':True})

@app.route('/api/contratos-frota/<int:id>/veiculos', methods=['POST'])
def frota_add_veiculo(id):
    conn = get_db(); c = conn.cursor()
    d = request.get_json(force=True, silent=True) or {}
    # Check not duplicate
    c.execute("SELECT ID FROM contratos_frota_veiculos WHERE ID_Contrato=? AND ID_Veiculo=? AND Ativo=1", (id, d.get('ID_Veiculo')))
    if c.fetchone(): conn.close(); return jsonify({'error':'Veículo já vinculado'}),400
    # Check not in another active contract
    c.execute("""SELECT cf.NContrato FROM contratos_frota_veiculos cfv
                 JOIN contratos_frota cf ON cfv.ID_Contrato=cf.ID
                 WHERE cfv.ID_Veiculo=? AND cfv.Ativo=1 AND cf.Status='Ativo' AND cfv.ID_Contrato!=?""",
              (d.get('ID_Veiculo'), id))
    other = c.fetchone()
    if other: conn.close(); return jsonify({'error':f'Veículo ativo no contrato {other["NContrato"]}'}),400
    c.execute("""INSERT INTO contratos_frota_veiculos(ID_Contrato,ID_Veiculo,CapacidadeNominal,AnoFabricacao,DataVinculo)
                 VALUES(?,?,?,?,CURRENT_TIMESTAMP)""",
              (id, d.get('ID_Veiculo'), float(d.get('CapacidadeNominal',0) or 0), int(d.get('AnoFabricacao',0) or 0)))
    # Update vehicle status and IdClienteLocacao
    c.execute("SELECT ID_Cliente FROM contratos_frota WHERE ID=?", (id,))
    ct_row = c.fetchone()
    id_cliente = ct_row['ID_Cliente'] if ct_row else None
    c.execute("UPDATE veiculos SET Status='Locado', IdClienteLocacao=? WHERE ID=? AND Status NOT IN ('Inativo','Manutencao')",
              (id_cliente, d.get('ID_Veiculo')))
    conn.commit(); conn.close(); return jsonify({'ok':True})

@app.route('/api/contratos-frota/<int:id>/veiculos/<int:vid>', methods=['DELETE'])
def frota_remove_veiculo(id, vid):
    conn = get_db(); c = conn.cursor()
    modo = request.args.get('modo', 'desvincular')
    # Get the real ID_Veiculo BEFORE any delete/deactivate
    c.execute("SELECT ID_Veiculo FROM contratos_frota_veiculos WHERE ID=? AND ID_Contrato=?", (vid, id))
    row = c.fetchone()
    if not row:
        conn.close(); return jsonify({'error': 'Vínculo não encontrado'}), 404
    id_veiculo = row['ID_Veiculo']

    if modo == 'excluir':
        # Hard delete — only if contract has no closed measurements
        c.execute("SELECT COUNT(*) n FROM contratos_frota_medicoes WHERE ID_Contrato=? AND Status='Fechado'", (id,))
        if c.fetchone()['n'] > 0:
            conn.close(); return jsonify({'error': 'Contrato já possui medições fechadas. Use Desvincular.'}), 400
        c.execute("DELETE FROM contratos_frota_veiculos WHERE ID=? AND ID_Contrato=?", (vid, id))
    else:
        c.execute("""UPDATE contratos_frota_veiculos SET Ativo=0, DataDesvinculo=CURRENT_TIMESTAMP
                     WHERE ID=? AND ID_Contrato=?""", (vid, id))

    # Revert vehicle status and clear IdClienteLocacao if not in any other active contract
    c.execute("""SELECT COUNT(*) n FROM contratos_frota_veiculos cfv
                  JOIN contratos_frota cf ON cfv.ID_Contrato=cf.ID
                  WHERE cfv.ID_Veiculo=? AND cfv.Ativo=1 AND cf.Status='Ativo'""", (id_veiculo,))
    if c.fetchone()['n'] == 0:
        c.execute("UPDATE veiculos SET Status='Disponivel', IdClienteLocacao=NULL WHERE ID=? AND Status='Locado'", (id_veiculo,))
    conn.commit(); conn.close(); return jsonify({'ok': True})

# ── Importação Global R2 ──────────────────────────────────────────────────────
@app.route('/api/contratos-frota/importar-r2', methods=['POST'])
def frota_importar_r2():
    """Processa R2 e distribui volume para todos os contratos ativos."""
    # Ensure table exists (migration may not have run)
    _conn = get_db(); _cc = _conn.cursor()
    _cc.execute("""CREATE TABLE IF NOT EXISTS contratos_frota_diario (
        ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Contrato INTEGER,
        Data TEXT, VolumeDia REAL DEFAULT 0, ValorDia REAL DEFAULT 0,
        MesReferencia TEXT, DataImportacao TEXT)""")
    _conn.commit(); _conn.close()
    if 'file' not in request.files:
        return jsonify({'error':'Arquivo não enviado'}),400
    f = request.files['file']
    raw = f.read()
    try: text = raw.decode('utf-8')
    except: text = raw.decode('latin-1')

    conn = get_db(); c = conn.cursor()

    # Load R1 lookup
    c.execute("SELECT Codigo, Fator, FatorHecto FROM frota_produtos_r1")
    r1 = {r['Codigo']: {'fator': r['Fator'], 'fh': r['FatorHecto']} for r in c.fetchall()}

    if not r1:
        conn.close(); return jsonify({'error':'Tabela de produtos R1 não importada ainda'}),400

    # Load all active contracts with their filiais
    c.execute("""SELECT cf.ID, cf.NContrato, cf.ValorPorUnidade, cf.TipoMedicao
                 FROM contratos_frota cf WHERE cf.Status='Ativo'""")
    contratos = [dict(r) for r in c.fetchall()]
    filial_map = {}  # CodFilial -> [list of contratos] (mesma filial pode ter N contratos)
    for ct in contratos:
        c.execute("SELECT CodFilial FROM contratos_frota_filiais WHERE ID_Contrato=?", (ct['ID'],))
        for fr in c.fetchall():
            key = fr['CodFilial'].strip().lstrip('0').zfill(4)
            if key not in filial_map:
                filial_map[key] = []
            filial_map[key].append(ct)

    # Parse R2
    OPS_OK   = {'1','2','60'}
    STATUS_OK = {'A','E'}
    volume_by_contrato_dia = {}  # {(contrato_id, data): volume_hl}
    filiais_sem_contrato = set()

    reader = _csv_mod.DictReader(_io_mod.StringIO(text), delimiter=';')
    for row in reader:
        op = row.get('Operacao .','').strip().lstrip('0') or '0'
        st = row.get('Status','').strip()
        if op not in OPS_OK or st not in STATUS_OK: continue
        if row.get('Mot. Cancelamento','').strip(): continue  # ignora notas canceladas

        filial  = row.get('Filial','').strip().lstrip('0').zfill(4)
        data    = row.get('Emissao   ','').strip()[:10]  # DD/MM/YYYY or YYYY-MM-DD
        produto = row.get('Produto','').strip().lstrip('0').zfill(7)
        unidade = row.get('Unidade','').strip().lower()
        try: qtde = float(row.get('Qtde','0').strip().replace('.','').replace(',','.'))
        except: continue

        match = r1.get(produto)
        if not match: continue

        fh = match['fh']; ft = match['fator'] or 1
        vol = qtde * (fh / ft) if unidade == 'un' else qtde * fh

        cts = filial_map.get(filial)
        if not cts:
            filiais_sem_contrato.add(filial)
            continue

        for ct in cts:
            key = (ct['ID'], data)
            volume_by_contrato_dia[key] = volume_by_contrato_dia.get(key, 0) + vol

    # Aggregate por contrato/mes
    from collections import defaultdict
    vol_by_contrato_mes = defaultdict(float)
    for (cid, dia), vol in volume_by_contrato_dia.items():
        # Convert dia to YYYY-MM
        if '/' in dia:
            parts = dia.split('/')
            mes = f"{parts[2]}-{parts[1]}" if len(parts)==3 else ''
        else:
            mes = dia[:7]
        if mes: vol_by_contrato_mes[(cid, mes)] += vol

    # Save daily data — replace existing for this month+contract
    meses_presentes = set()
    for (cid, dia), vol in volume_by_contrato_dia.items():
        if "/" in dia:
            parts = dia.split("/")
            mes_dia = f"{parts[2]}-{parts[1]}" if len(parts)==3 else ""
            data_iso = f"{parts[2]}-{parts[1]}-{parts[0]}" if len(parts)==3 else dia
        else:
            mes_dia = dia[:7]
            data_iso = dia[:10]
        if not mes_dia: continue
        meses_presentes.add((cid, mes_dia))
    for (cid, mes_dia) in meses_presentes:
        c.execute("DELETE FROM contratos_frota_diario WHERE ID_Contrato=? AND MesReferencia=?", (cid, mes_dia))
    from datetime import datetime as _dt2
    for (cid, dia), vol in volume_by_contrato_dia.items():
        if "/" in dia:
            parts = dia.split("/")
            mes_dia  = f"{parts[2]}-{parts[1]}" if len(parts)==3 else ""
            data_iso = f"{parts[2]}-{parts[1]}-{parts[0]}" if len(parts)==3 else dia
        else:
            mes_dia  = dia[:7]
            data_iso = dia[:10]
        if not mes_dia: continue
        ct = next((x for x in contratos if x["ID"]==cid), None)
        if not ct: continue
        vlr_dia = round(vol * ct["ValorPorUnidade"], 2)
        c.execute(
            "INSERT INTO contratos_frota_diario"
            " (ID_Contrato, Data, VolumeDia, ValorDia, MesReferencia, DataImportacao)"
            " VALUES (?,?,?,?,?,?)",
            (cid, data_iso, round(vol, 4), vlr_dia, mes_dia, _dt2.now().strftime("%Y-%m-%d")))

    # Upsert medicoes
    results = []
    for (cid, mes), vol in vol_by_contrato_mes.items():
        ct = next((x for x in contratos if x['ID']==cid), None)
        if not ct: continue
        vlr_total = round(vol * ct['ValorPorUnidade'], 2)
        c.execute("""SELECT ID FROM contratos_frota_medicoes WHERE ID_Contrato=? AND MesReferencia=?""", (cid, mes))
        existing = c.fetchone()
        if existing:
            med_id = existing['ID']
            # REPLACE: substitui o valor atual pelo novo, não soma
            c.execute("""UPDATE contratos_frota_medicoes SET VolumeMedido=?, ValorTotal=?,
                         DataImportacao=CURRENT_TIMESTAMP WHERE ID=?""", (vol, vlr_total, med_id))
        else:
            c.execute("""INSERT INTO contratos_frota_medicoes(ID_Contrato,MesReferencia,VolumeMedido,ValorTotal,DataImportacao)
                         VALUES(?,?,?,?,CURRENT_TIMESTAMP)""", (cid, mes, vol, vlr_total))
            med_id = c.lastrowid
        results.append({'contrato_id': cid, 'NContrato': ct['NContrato'], 'mes': mes,
                        'volume': round(vol,2), 'valor': vlr_total})

    conn.commit(); conn.close()
    return jsonify({'ok':True, 'distribuicao': results, 'filiais_sem_contrato': list(filiais_sem_contrato)})

# ── Medições ──────────────────────────────────────────────────────────────────
@app.route('/api/contratos-frota/<int:id>/medicoes/<mes>/fechar', methods=['POST'])
def frota_fechar_mes(id, mes):
    conn = get_db(); c = conn.cursor()
    d = request.get_json(force=True, silent=True) or {}
    c.execute("SELECT * FROM contratos_frota_medicoes WHERE ID_Contrato=? AND MesReferencia=?", (id, mes))
    med = c.fetchone()
    if not med: conn.close(); return jsonify({'error':'Medição não encontrada'}),404
    if med['Status'] == 'Fechado': conn.close(); return jsonify({'error':'Mês já fechado'}),400

    # Generate nota number
    c.execute("SELECT COUNT(*) n FROM contratos_frota_medicoes WHERE ID_Contrato=? AND Status='Fechado'", (id,))
    n = (c.fetchone()['n'] or 0) + 1
    c.execute("SELECT NContrato FROM contratos_frota WHERE ID=?", (id,))
    ct = c.fetchone()
    num_nota = f"{ct['NContrato']}/{n:03d}" if ct else f"CF/{n:03d}"

    vencimento = d.get('Vencimento','')
    c.execute("""UPDATE contratos_frota_medicoes SET Status='Fechado', NumNota=?, Vencimento=?, Observacao=?
                 WHERE ID=?""", (num_nota, vencimento, d.get('Observacao',''), med['ID']))
    # Calculate distribution
    _frota_calc_distribuicao(conn, c, med['ID'])

    # ── Lançar parcelas em aluguel_receber (1 por veículo) ────────────────────
    parcelas_geradas = 0
    try:
        c2 = conn.cursor()
        c2.execute("""SELECT cf.ID_Cliente FROM contratos_frota cf WHERE cf.ID=?""", (id,))
        ct_row2 = c2.fetchone()
        if ct_row2:
            id_cliente = ct_row2['ID_Cliente']
            # Remove parcelas anteriores para evitar duplicatas
            c2.execute("""DELETE FROM aluguel_receber
                          WHERE TipoLancamento='FrotaVeiculo' AND IdContrato=?
                          AND NLancamento=?""", (id, num_nota))
            # Busca distribuição recém-calculada
            c2.execute("""SELECT d.ValorVeiculo, d.PesoPct, d.Placa,
                                  cfv.ID_Veiculo
                           FROM contratos_frota_distribuicao d
                           LEFT JOIN contratos_frota_veiculos cfv ON cfv.ID=d.ID_VeiculoVinculo
                           WHERE d.ID_Medicao=? ORDER BY d.PesoPct DESC""", (med['ID'],))
            dist_rows2 = c2.fetchall()
            total_parc = len(dist_rows2)
            for idx_d, dist in enumerate(dist_rows2, start=1):
                num_mes = int(mes.split('-')[1])   # Parcela = nº do mês (jan=1, fev=2...)
                vlr_vei = round(float(dist['ValorVeiculo'] or 0), 2)
                c2.execute("""INSERT INTO aluguel_receber
                              (ID_Cliente, ID_Veiculo, IdContrato, Parcela,
                               Vencimento, Valor, VlrPendente, VlrPlano, Status,
                               TipoLancamento, NLancamento, Observacao, FormaPgto)
                              VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (id_cliente,
                           dist['ID_Veiculo'],
                           id,
                           num_mes,
                           vencimento or date.today().isoformat(),
                           vlr_vei,
                           vlr_vei,
                           vlr_vei,   # VlrPlano = valor do veículo
                           'Aberto',
                           'FrotaVeiculo',
                           num_nota,
                           f"Frota {mes} - {dist['Placa'] or 'S/Placa'} - {round((dist['PesoPct'] or 0)*100,2)}%",
                           'PIX'))
            parcelas_geradas = total_parc
    except Exception as e_parc:
        # Não bloqueia o fechamento se parcelas falharem
        import traceback; traceback.print_exc()

    conn.commit(); conn.close()
    return jsonify({'ok':True, 'NumNota': num_nota, 'parcelas': parcelas_geradas})

@app.route('/api/contratos-frota/<int:id>/medicoes/<mes>/distribuicao', methods=['GET'])
def frota_distribuicao(id, mes):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM contratos_frota_medicoes WHERE ID_Contrato=? AND MesReferencia=?", (id, mes))
    med = c.fetchone()
    if not med: conn.close(); return jsonify({'error':'Não encontrada'}),404
    c.execute("SELECT * FROM contratos_frota_distribuicao WHERE ID_Medicao=? ORDER BY PesoPct DESC", (med['ID'],))
    dist = [dict(r) for r in c.fetchall()]
    conn.close()
    return jsonify({'medicao': dict(med), 'distribuicao': dist})

# ── Nota de Débito ────────────────────────────────────────────────────────────
@app.route('/api/contratos-frota/<int:id>/nota-debito/<mes>/pdf', methods=['GET'])
def frota_nota_debito_pdf(id, mes):
    conn = get_db(); c = conn.cursor()
    c.execute("""SELECT cf.*, cl.Razao NomeCliente, cl.CNPJouCPF DocCliente,
                        cl.Endereco, cl.Numero, cl.Bairro, cl.Cidade, cl.Estado,
                        cl.ResponsavelFinanceiro, cl.TelefoneFinanceiro, cl.EmailFinanceiro
                 FROM contratos_frota cf JOIN clientes cl ON cf.ID_Cliente=cl.ID WHERE cf.ID=?""", (id,))
    ct = c.fetchone()
    if not ct: conn.close(); return jsonify({'error':'Contrato não encontrado'}),404
    ct = dict(ct)
    c.execute("SELECT * FROM contratos_frota_medicoes WHERE ID_Contrato=? AND MesReferencia=?", (id, mes))
    med = c.fetchone()
    if not med: conn.close(); return jsonify({'error':'Medição não encontrada'}),404
    med = dict(med)
    c.execute("SELECT CodFilial FROM contratos_frota_filiais WHERE ID_Contrato=?", (id,))
    filiais = [r['CodFilial'] for r in c.fetchall()]
    # Veículos: fonte = aluguel_receber (parcelas reais geradas, Valor>0)
    num_nota_check = med.get('NumNota') or ''
    if num_nota_check:
        c.execute("""SELECT ar.Valor as ValorVeiculo, ar.ID_Veiculo,
                            v.Placa, v.Modelo, v.Marca, v.AnoFab, v.Segmento,
                            cfv.CapacidadeNominal
                     FROM aluguel_receber ar
                     JOIN veiculos v ON ar.ID_Veiculo=v.ID
                     LEFT JOIN contratos_frota_veiculos cfv
                         ON cfv.ID_Veiculo=ar.ID_Veiculo AND cfv.ID_Contrato=?
                     WHERE ar.TipoLancamento='FrotaVeiculo'
                       AND ar.IdContrato=? AND ar.NLancamento=?
                       AND ar.Valor > 0
                     ORDER BY v.Placa""", (id, id, num_nota_check))
        veics = [dict(r) for r in c.fetchall()]
    else:
        c.execute("""SELECT v.Placa, v.Modelo, v.Marca, v.AnoFab, v.Segmento,
                            cfv.CapacidadeNominal, fd.ValorVeiculo
                     FROM contratos_frota_veiculos cfv
                     JOIN veiculos v ON cfv.ID_Veiculo=v.ID
                     LEFT JOIN contratos_frota_distribuicao fd ON fd.ID_VeiculoVinculo=cfv.ID
                         AND fd.ID_Medicao=?
                     WHERE cfv.ID_Contrato=? AND cfv.Ativo=1
                       AND (fd.ValorVeiculo IS NULL OR fd.ValorVeiculo > 0)
                     ORDER BY v.Placa""", (med['ID'], id))
        veics = [dict(r) for r in c.fetchall()]
    cfg_row = conn.execute("SELECT * FROM config_empresa LIMIT 1").fetchone()
    cfg = dict(cfg_row) if cfg_row else {}
    try:
        nd_banco = NOTA_DEBITO_BANCO
    except:
        nd_banco = {'banco':'','pix':''}
    conn.close()

    meses_pt = ['','Janeiro','Fevereiro','Março','Abril','Maio','Junho',
                'Julho','Agosto','Setembro','Outubro','Novembro','Dezembro']
    try: m_num=int(mes[5:7]); m_lbl=f"{meses_pt[m_num].upper()}/{mes[:4]}"
    except: m_lbl=mes; m_num=1

    def fmtBR(v):
        try: return f"R$ {float(v or 0):,.2f}".replace(',','X').replace('.',',').replace('X','.')
        except: return "R$ 0,00"
    def fmtd(s):
        return s[8:10]+'/'+s[5:7]+'/'+s[:4] if s and len(s)>=10 else s or '—'
    def fmtN(v):
        try: return f"{float(v or 0):,.2f}".replace(',','X').replace('.',',').replace('X','.')
        except: return "0,00"

    # Logo
    logo_html = ''
    if cfg.get('LogoBase64'):
        mt = cfg.get('LogoMimeType','image/jpeg')
        b64 = cfg['LogoBase64']
        if len(b64) < 200000:
            logo_html = f'<img src="data:{mt};base64,{b64}" style="width:110px;height:44px;object-fit:contain;">'
    if not logo_html:
        logo_html = f'<strong style="font-size:14px;color:#1a6b3a">{cfg.get("NomeEmpresa","")}</strong>'

    emp = cfg
    num_nota = med.get('NumNota') or f"CF-{id}-{mes}"
    filiais_str = ', '.join(filiais) if filiais else '—'
    periodo = f"{fmtd(ct.get('DataInicio',''))} a {fmtd(ct.get('DataFim',''))}"
    vencimento = fmtd(med.get('Vencimento','')) if med.get('Vencimento') else '—'

    veic_rows = ''
    for i, v in enumerate(veics, 1):
        vlr = float(v.get('ValorVeiculo') or 0)
        cap = float(v.get('CapacidadeNominal') or 0)
        ano_str = str(v.get('AnoFab') or '—')
        veic_rows += f"""
        <tr style="background:{'#fff' if i%2 else '#f9f9f9'}">
          <td style="text-align:center;color:#888">{i}</td>
          <td style="font-weight:700;font-family:monospace;color:#1a6b3a">{v.get('Placa','—')}</td>
          <td>{v.get('Marca','')} {v.get('Modelo','—')}<br>
              <small style="color:#888">{v.get('Segmento','')} · Cap. nominal {fmtN(cap)} HL</small></td>
          <td style="text-align:center">{ano_str}</td>
          <td style="text-align:center">{fmtN(cap)} HL</td>
          <td style="text-align:right;font-weight:700;color:#1a6b3a">{fmtBR(vlr) if vlr else '—'}</td>
        </tr>"""

    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head><meta charset="UTF-8">
<style>
*{{margin:0;padding:0;box-sizing:border-box;}}
body{{font-family:Arial,sans-serif;font-size:11px;color:#222;background:#fff;}}
.page{{width:750px;margin:0 auto;padding:24px 28px;}}
/* HEADER */
.header-wrap{{border-bottom:3px solid #1a6b3a;padding-bottom:10px;margin-bottom:12px;}}
.header-table{{width:100%;border-collapse:collapse;}}
.logo-box{{width:70px;height:44px;background:#1a6b3a;text-align:center;vertical-align:middle;border-radius:4px;}}
.logo-box span{{color:#fff;font-size:8px;font-weight:700;line-height:1.3;}}
.company-name{{font-size:13px;font-weight:700;color:#1a6b3a;line-height:1.3;padding-left:10px;}}
.company-sub{{font-size:9px;color:#888;padding-left:10px;}}
.header-right{{text-align:right;vertical-align:top;}}
.nd-title{{font-size:18px;font-weight:700;color:#1a2e3a;letter-spacing:.5px;}}
.nd-num{{font-size:10px;font-weight:700;color:#1a6b3a;background:#e8f5e9;padding:2px 8px;border-radius:10px;}}
.nd-comp{{font-size:10px;font-weight:700;color:#1a2e3a;margin-top:2px;}}
/* PARTIES */
.parties-table{{width:100%;border-collapse:collapse;border:0.5px solid #ccc;margin-bottom:10px;}}
.parties-table td{{width:50%;padding:8px 10px;vertical-align:top;border-right:0.5px solid #ccc;}}
.parties-table td:last-child{{border-right:none;}}
.party-label{{font-size:8px;font-weight:700;text-transform:uppercase;letter-spacing:.6px;color:#888;margin-bottom:4px;}}
.party-name{{font-size:11px;font-weight:700;color:#1a2e3a;margin-bottom:2px;}}
.party-detail{{font-size:9px;color:#555;line-height:1.5;}}
/* INFO BAR */
.info-table{{width:100%;border-collapse:collapse;border:0.5px solid #b2dfb6;background:#e8f5e9;margin-bottom:10px;}}
.info-table td{{padding:5px 8px;border-right:0.5px solid #b2dfb6;width:20%;}}
.info-table td:last-child{{border-right:none;}}
.ic-label{{font-size:8px;color:#555;font-weight:700;text-transform:uppercase;letter-spacing:.4px;margin-bottom:2px;}}
.ic-val{{font-size:10px;font-weight:700;color:#1a2e3a;}}
/* SEC TITLE */
.sec-title{{font-size:10px;font-weight:700;color:#1a2e3a;text-transform:uppercase;letter-spacing:.5px;margin:8px 0 5px 2px;}}
/* TABLES */
.tbl{{width:100%;border-collapse:collapse;margin-bottom:8px;}}
.tbl th{{font-size:8px;font-weight:700;text-transform:uppercase;letter-spacing:.4px;background:#e6f1fb;color:#0c447c;padding:5px 6px;text-align:left;border:0.5px solid #c0d8ef;}}
.tbl td{{font-size:10px;padding:5px 6px;border:0.5px solid #ddd;vertical-align:middle;}}
.tbl tr.even td{{background:#f9f9f9;}}
.plate{{font-weight:700;font-family:monospace;color:#1a6b3a;font-size:11px;}}
.model-sub{{font-size:8.5px;color:#888;margin-top:1px;}}
.num{{text-align:right;font-weight:700;color:#1a6b3a;}}
.summary-row td{{background:#d1fae5;font-weight:700;font-size:11px;padding:7px 8px;border-top:1.5px solid #1a6b3a;}}
/* TOTAL */
.total-table{{width:100%;border-collapse:collapse;background:#d1fae5;border:1.5px solid #1a6b3a;border-radius:3px;margin-bottom:12px;}}
.total-table td{{padding:8px 12px;}}
.total-label{{font-size:12px;font-weight:700;color:#1a2e3a;letter-spacing:.3px;}}
.total-venc{{font-size:9px;color:#555;margin-top:2px;}}
.total-value{{font-size:16px;font-weight:700;color:#1a6b3a;text-align:right;}}
/* NOTES */
.notes-table{{width:100%;border-collapse:collapse;margin-bottom:12px;}}
.notes-table td{{width:50%;padding:7px 10px;background:#f9f9f9;border:0.5px solid #ddd;vertical-align:top;}}
.notes-table td:first-child{{border-right:none;margin-right:6px;}}
.nb-label{{font-size:8px;font-weight:700;text-transform:uppercase;color:#888;margin-bottom:3px;}}
.nb-val{{font-size:10px;color:#333;line-height:1.5;}}
/* SIGS */
.sigs-table{{width:100%;border-collapse:collapse;margin-top:12px;}}
.sigs-table td{{width:50%;text-align:center;padding-top:30px;}}
.sig-line{{border-top:1px solid #555;padding-top:5px;font-size:9px;color:#555;}}
/* FOOTER */
.footer{{border-top:1px solid #ddd;margin-top:10px;padding-top:6px;font-size:9px;color:#888;text-align:center;}}
</style>
</head>
<body><div class="page">

  <!-- CABEÇALHO -->
  <div class="header-wrap">
    <table class="header-table">
      <tr>
        <td style="width:80px;vertical-align:middle;">
          <table style="width:70px;height:44px;background:#1a6b3a;border-radius:4px;border-collapse:collapse;">
            <tr><td style="text-align:center;vertical-align:middle;padding:4px;">
              {logo_html if logo_html.startswith('<img') else f'<span style="color:#fff;font-size:8px;font-weight:700;line-height:1.4;">{(emp.get("NomeEmpresa",""))[:12]}</span>'}
            </td></tr>
          </table>
        </td>
        <td style="vertical-align:middle;padding-left:10px;">
          <div class="company-name">{emp.get('NomeEmpresa','')}</div>
          <div class="company-sub">CNPJ: {emp.get('CNPJ','')}</div>
          <div class="company-sub">{emp.get('Endereco','')} {emp.get('Numero','')}{(' · ' + emp.get('Bairro','')) if emp.get('Bairro') else ''}, {emp.get('Cidade','')}/{emp.get('Estado','')}</div>
          <div class="company-sub">{emp.get('TelResponsavel','') or emp.get('Telefone','')}</div>
        </td>
        <td class="header-right" style="vertical-align:top;text-align:right;">
          <div class="nd-title">NOTA DE DÉBITO</div>
          <div style="margin-top:4px;"><span class="nd-num">Nº {num_nota}</span></div>
          <div class="nd-comp">Competência: {m_lbl}</div>
        </td>
      </tr>
    </table>
  </div>

  <!-- EMITENTE / DESTINATÁRIO -->
  <table class="parties-table">
    <tr>
      <td>
        <div class="party-label">Locadora (emitente)</div>
        <div class="party-name">{emp.get('NomeEmpresa','')}</div>
        <div class="party-detail">CNPJ: {emp.get('CNPJ','')}<br>{emp.get('Endereco','')} {emp.get('Numero','')} · {emp.get('Cidade','')}/{emp.get('Estado','')}</div>
      </td>
      <td>
        <div class="party-label">Destinatário (locatário)</div>
        <div class="party-name">{ct.get('NomeCliente','')}</div>
        <div class="party-detail">CNPJ/CPF: {ct.get('DocCliente','')}<br>{ct.get('Endereco','')} {ct.get('Numero','')} · {ct.get('Cidade','')}/{ct.get('Estado','')}<br>{ct.get('ResponsavelFinanceiro','') or ''}{(' · ' + ct.get('TelefoneFinanceiro','')) if ct.get('TelefoneFinanceiro') else ''}</div>
      </td>
    </tr>
  </table>

  <!-- DADOS DO CONTRATO -->
  <table class="info-table">
    <tr>
      <td><div class="ic-label">Contrato</div><div class="ic-val">{ct.get('NContrato','')}</div></td>
      <td><div class="ic-label">Período</div><div class="ic-val">{periodo}</div></td>
      <td><div class="ic-label">Tipo de medição</div><div class="ic-val">{ct.get('TipoMedicao','—')}</div></td>
      <td><div class="ic-label">Filiais</div><div class="ic-val">{filiais_str}</div></td>
      <td><div class="ic-label">Vencimento</div><div class="ic-val">{vencimento}</div></td>
    </tr>
  </table>

  <!-- DISCRIMINAÇÃO DOS SERVIÇOS -->
  <div class="sec-title">Discriminação dos serviços</div>
  <table class="tbl">
    <thead><tr>
      <th style="width:22px">#</th>
      <th>Descrição</th>
      <th style="width:80px">Competência</th>
      <th style="width:65px">Filial</th>
      <th style="width:70px;text-align:right">Volume (HL)</th>
      <th style="width:75px;text-align:right">Valor/HL</th>
      <th style="width:85px;text-align:right">Total</th>
    </tr></thead>
    <tbody>
      <tr>
        <td style="text-align:center;color:#888">1</td>
        <td>Locação de Frota — {ct.get('NContrato','')}</td>
        <td>{m_lbl}</td>
        <td>{filiais_str}</td>
        <td class="num">{fmtN(med.get('VolumeMedido'))}</td>
        <td class="num">{fmtBR(ct.get('ValorPorUnidade'))}</td>
        <td class="num">{fmtBR(med.get('ValorTotal'))}</td>
      </tr>
    </tbody>
  </table>

  <!-- VEÍCULOS VINCULADOS -->
  <div class="sec-title">Veículos vinculados ao contrato</div>
  <table class="tbl">
    <thead><tr>
      <th style="width:22px">#</th>
      <th style="width:80px">Placa</th>
      <th>Modelo / Descrição</th>
      <th style="width:55px">Ano</th>
      <th style="width:65px;text-align:center">Capacidade</th>
      <th style="width:85px;text-align:right">Valor unitário</th>
    </tr></thead>
    <tbody>
      {veic_rows}
      <tr class="summary-row">
        <td colspan="5" style="text-align:right;font-size:10px;font-weight:700;color:#1a2e3a">{len(veics)} veículo(s)</td>
        <td class="num">{fmtBR(med.get('ValorTotal'))}</td>
      </tr>
    </tbody>
  </table>

  <!-- TOTAL A PAGAR -->
  <table class="total-table">
    <tr>
      <td>
        <div class="total-label">TOTAL A PAGAR</div>
        <div class="total-venc">Vencimento: {vencimento} · Forma de pagamento: {ct.get('FormaPgto') or 'PIX'}</div>
      </td>
      <td class="total-value">{fmtBR(med.get('ValorTotal'))}</td>
    </tr>
  </table>

  <!-- DADOS BANCÁRIOS / OBSERVAÇÕES -->
  <table class="notes-table">
    <tr>
      <td style="margin-right:6px;">
        <div class="nb-label">Dados bancários</div>
        <div class="nb-val">{nd_banco.get('banco','')}<br>PIX: {nd_banco.get('pix','')}</div>
      </td>
      <td>
        <div class="nb-label">Observações</div>
        <div class="nb-val">Competência: {m_lbl} · Contrato {ct.get('NContrato','')}<br>Referente à locação de frota conforme contrato vigente</div>
      </td>
    </tr>
  </table>

  <!-- ASSINATURAS -->
  <table class="sigs-table">
    <tr>
      <td><div class="sig-line">Emitente</div></td>
      <td><div class="sig-line">Destinatário (ciente)</div></td>
    </tr>
  </table>

  <div class="footer">RentGest Pro · {emp.get('NomeEmpresa','')} · CNPJ {emp.get('CNPJ','')} · Gerado em {date.today().strftime('%d/%m/%Y')}</div>
</div></body></html>"""

    try:
        from xhtml2pdf import pisa
        import io as _io
        pdf_buf = _io.BytesIO()
        pisa_status = pisa.CreatePDF(html, dest=pdf_buf, encoding='utf-8')
        if pisa_status.err:
            return jsonify({'error': 'Erro ao gerar PDF'}), 500
        pdf_bytes = pdf_buf.getvalue()
    except Exception as e:
        return jsonify({'error': f'Erro ao gerar PDF: {e}'}), 500

    fname = f"ND-{ct.get('NContrato','')}-{mes}.pdf"
    from flask import Response
    return Response(pdf_bytes, mimetype='application/pdf',
                    headers={'Content-Disposition': f'inline; filename="{fname}"'})

@app.route('/api/relatorio/contratos-frota')
def relatorio_contratos_frota():
    """Relatório de veículos e contratos de frota com histórico."""
    from datetime import date as _date
    visao    = request.args.get('visao', 'veiculos')   # veiculos | contratos
    status_v = request.args.get('status_v', '')        # Locado | Disponivel | etc
    status_c = request.args.get('status_c', '')        # Ativo | Encerrado
    vinculo  = request.args.get('vinculo', '')         # ativo | historico
    busca    = request.args.get('busca', '').strip().lower()

    conn = get_db(); c = conn.cursor()
    ano_atual = _date.today().year

    if visao == 'veiculos':
        # All vehicles that have at least one contract OR match filter
        sql = """SELECT v.ID, v.Placa, v.Modelo, v.Marca, v.AnoFab, v.CapCaixas, v.Status
                 FROM veiculos v WHERE 1=1"""
        params = []
        if status_v: sql += " AND v.Status=?"; params.append(status_v)
        if busca: sql += " AND (LOWER(v.Placa) LIKE ? OR LOWER(v.Modelo) LIKE ?)"; params += [f'%{busca}%', f'%{busca}%']
        sql += " ORDER BY v.Placa"
        c.execute(sql, params)
        veics = [dict(r) for r in c.fetchall()]

        for v in veics:
            # Get all contracts for this vehicle
            c.execute("""SELECT cfv.ID, cfv.ID_Contrato, cfv.CapacidadeNominal, cfv.AnoFabricacao,
                                cfv.Ativo, cfv.DataVinculo, cfv.DataDesvinculo,
                                cf.NContrato, cf.Status ct_status, cf.ValorPorUnidade, cf.TipoMedicao,
                                cl.Razao NomeCliente
                         FROM contratos_frota_veiculos cfv
                         JOIN contratos_frota cf ON cfv.ID_Contrato=cf.ID
                         JOIN clientes cl ON cf.ID_Cliente=cl.ID
                         WHERE cfv.ID_Veiculo=?
                         ORDER BY cfv.DataVinculo DESC""", (v['ID'],))
            vinculos = [dict(r) for r in c.fetchall()]
            # Calc fator dep for each
            for vv in vinculos:
                idade = ano_atual - (vv['AnoFabricacao'] or ano_atual)
                vv['FatorDep'] = round(max(0, 1 - idade * 0.05), 2)
                vv['CapAjustada'] = round((vv['CapacidadeNominal'] or 0) * vv['FatorDep'], 2)
            v['vinculos'] = vinculos
            v['vinculo_ativo'] = next((vv for vv in vinculos if vv['Ativo']), None)
        conn.close()
        return jsonify({'visao':'veiculos', 'rows': veics})

    else:  # visao == contratos
        sql = """SELECT cf.*, cl.Razao NomeCliente
                 FROM contratos_frota cf JOIN clientes cl ON cf.ID_Cliente=cl.ID WHERE 1=1"""
        params = []
        if status_c: sql += " AND cf.Status=?"; params.append(status_c)
        if busca: sql += " AND (LOWER(cl.Razao) LIKE ? OR LOWER(cf.NContrato) LIKE ?)"; params += [f'%{busca}%', f'%{busca}%']
        sql += " ORDER BY cf.NContrato"
        c.execute(sql, params)
        contratos = [dict(r) for r in c.fetchall()]

        for ct in contratos:
            c.execute("""SELECT cfv.*, v.Placa, v.Modelo, v.Marca, v.Status StatusVeiculo
                         FROM contratos_frota_veiculos cfv
                         JOIN veiculos v ON cfv.ID_Veiculo=v.ID
                         WHERE cfv.ID_Contrato=?
                         ORDER BY cfv.Ativo DESC, cfv.DataVinculo""", (ct['ID'],))
            veics = [dict(r) for r in c.fetchall()]
            cap_total = 0
            for v in veics:
                idade = ano_atual - (v['AnoFabricacao'] or ano_atual)
                v['FatorDep'] = round(max(0, 1 - idade * 0.05), 2)
                v['CapAjustada'] = round((v['CapacidadeNominal'] or 0) * v['FatorDep'], 2)
                if v['Ativo']: cap_total += v['CapAjustada']
            # Calc peso %
            for v in veics:
                v['PesoPct'] = round(v['CapAjustada'] / cap_total * 100, 3) if cap_total and v['Ativo'] else 0
            ct['veiculos'] = veics
            ct['num_ativos'] = sum(1 for v in veics if v['Ativo'])
            ct['cap_total_ajustada'] = round(cap_total, 2)
        conn.close()
        return jsonify({'visao':'contratos', 'rows': contratos})

@app.route('/api/contratos-frota/<int:id>/medicoes/<mes>/reabrir', methods=['POST'])
def frota_reabrir_mes(id, mes):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM contratos_frota_medicoes WHERE ID_Contrato=? AND MesReferencia=?", (id, mes))
    med = c.fetchone()
    if not med: conn.close(); return jsonify({'error':'Medição não encontrada'}),404
    if med['Status'] != 'Fechado': conn.close(); return jsonify({'error':'Medição não está fechada'}),400
    num_nota = med['NumNota'] or ''
    if num_nota:
        c.execute("DELETE FROM aluguel_receber WHERE TipoLancamento='FrotaVeiculo' AND IdContrato=? AND NLancamento=?", (id, num_nota))
    else:
        num_mes = int(mes.split('-')[1])
        c.execute("DELETE FROM aluguel_receber WHERE TipoLancamento='FrotaVeiculo' AND IdContrato=? AND Parcela=?", (id, num_mes))
    c.execute("DELETE FROM contratos_frota_distribuicao WHERE ID_Medicao=?", (med['ID'],))
    c.execute("UPDATE contratos_frota_medicoes SET Status='Aberto', NumNota=NULL, Vencimento=NULL WHERE ID=?", (med['ID'],))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

@app.route('/api/contratos-frota/nd-painel', methods=['GET'])
def frota_nd_painel():
    conn = get_db(); c = conn.cursor()
    mes_str = request.args.get('mes', date.today().strftime('%Y-%m'))
    c.execute("""
        SELECT cf.ID, cf.NContrato, cl.Razao NomeCliente, cl.EmailFinanceiro,
               m.ID as MedicaoID, m.NumNota, m.ValorTotal, m.Vencimento,
               m.MesReferencia, m.Status as StatusMedicao
        FROM contratos_frota cf
        JOIN clientes cl ON cf.ID_Cliente=cl.ID
        LEFT JOIN contratos_frota_medicoes m ON m.ID_Contrato=cf.ID AND m.MesReferencia=?
        WHERE cf.Status='Ativo'
        ORDER BY cl.Razao, cf.NContrato
    """, (mes_str,))
    rows = [dict(r) for r in c.fetchall()]
    # Verificar quais já foram enviados no log
    conn.execute("""CREATE TABLE IF NOT EXISTS nota_debito_log (
        ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Contrato INTEGER,
        NContratoAluguel TEXT, NomeCliente TEXT, Mes INTEGER, Ano INTEGER,
        NumNota TEXT, DataEnvio TEXT, EmailDestinatario TEXT, EmailCC TEXT,
        EmailCopiaInterna TEXT, Status TEXT, MensagemErro TEXT, QtdPDFs INTEGER DEFAULT 1)""")
    c.execute("""SELECT NContratoAluguel FROM nota_debito_log
                 WHERE NContratoAluguel LIKE 'CF-%' AND Status='Enviado'
                 AND strftime('%Y-%m', DataEnvio) = ?""", (mes_str,))
    enviados = {r['NContratoAluguel'] for r in c.fetchall()}
    for r in rows:
        r['Enviado'] = r['NContrato'] in enviados
        r['PodeEmitir'] = bool(r['StatusMedicao'] == 'Fechado' and r['NumNota'])
    conn.close()
    return jsonify(rows)

@app.route('/api/contratos-frota/<int:id>/nota-debito/<mes>/email', methods=['POST'])
def frota_nd_email(id, mes):
    smtp_cfg = (request.get_json(silent=True) or {}).get('smtp', {})
    conn = get_db(); c = conn.cursor()
    conn.execute("""CREATE TABLE IF NOT EXISTS nota_debito_log (
        ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Contrato INTEGER,
        NContratoAluguel TEXT, NomeCliente TEXT, Mes INTEGER, Ano INTEGER,
        NumNota TEXT, DataEnvio TEXT, EmailDestinatario TEXT, EmailCC TEXT,
        EmailCopiaInterna TEXT, Status TEXT, MensagemErro TEXT, QtdPDFs INTEGER DEFAULT 1)""")
    c.execute("""SELECT cf.*, cl.Razao NomeCliente, cl.EmailFinanceiro
                 FROM contratos_frota cf JOIN clientes cl ON cf.ID_Cliente=cl.ID WHERE cf.ID=?""", (id,))
    ct = c.fetchone()
    if not ct: conn.close(); return jsonify({'error':'Contrato não encontrado'}),404
    ct = dict(ct)
    c.execute("SELECT * FROM contratos_frota_medicoes WHERE ID_Contrato=? AND MesReferencia=?", (id, mes))
    med = c.fetchone()
    if not med: conn.close(); return jsonify({'error':'Medição não encontrada'}),404
    med = dict(med)
    cfg_row = conn.execute("SELECT * FROM config_empresa LIMIT 1").fetchone()
    cfg = dict(cfg_row) if cfg_row else {}
    conn.close()

    email_to = (ct.get('EmailFinanceiro') or '').strip()
    if not email_to: return jsonify({'error':'Cliente sem e-mail cadastrado'}),400

    # Gerar PDF
    from flask import current_app as _ca
    with _ca.test_request_context(f'/api/contratos-frota/{id}/nota-debito/{mes}/pdf'):
        pdf_resp = frota_nota_debito_pdf(id, mes)
    if isinstance(pdf_resp, tuple): return jsonify({'error':'Erro ao gerar PDF'}),500
    pdf_bytes = pdf_resp.get_data()

    try: ano_n=int(mes[:4]); mes_n=int(mes[5:7])
    except: ano_n=date.today().year; mes_n=date.today().month
    meses_pt=['','jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez']
    fname   = f"ND-{ct['NContrato']}-{meses_pt[mes_n].upper()}-{ano_n}.pdf"
    comp    = f"{meses_pt[mes_n].upper()}/{ano_n}"
    assunto = f"Nota de Débito — {ct['NContrato']} — {comp}"
    corpo   = (f"Prezado(a),\n\nSegue em anexo a Nota de Débito referente ao contrato {ct['NContrato']} "
               f"— competência {comp}.\n\nTotal: R$ {float(med.get('ValorTotal') or 0):,.2f}\n\n"
               f"Atenciosamente,\n{cfg.get('NomeEmpresa','')}")

    smtp_host = smtp_cfg.get('servidor') or cfg.get('SmtpServidor','smtp.gmail.com')
    smtp_port = int(smtp_cfg.get('porta') or cfg.get('SmtpPorta',587))
    smtp_user = smtp_cfg.get('remetente') or cfg.get('SmtpUsuario','')
    smtp_pass = smtp_cfg.get('senha') or cfg.get('SmtpSenha','')
    email_copia = cfg.get('EmailCopiaInterna','')

    try:
        import smtplib
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText
        from email.mime.application import MIMEApplication
        msg = MIMEMultipart()
        msg['From']=smtp_user; msg['To']=email_to; msg['Subject']=assunto
        if email_copia: msg['Bcc']=email_copia
        msg.attach(MIMEText(corpo,'plain','utf-8'))
        att = MIMEApplication(pdf_bytes,_subtype='pdf')
        att.add_header('Content-Disposition','attachment',filename=fname)
        msg.attach(att)
        with smtplib.SMTP(smtp_host,smtp_port,timeout=20) as sv:
            sv.ehlo(); sv.starttls(); sv.login(smtp_user,smtp_pass)
            sv.sendmail(smtp_user,[email_to]+([email_copia] if email_copia else []),msg.as_bytes())
        conn2=get_db()
        conn2.execute("""INSERT INTO nota_debito_log
            (ID_Contrato,NContratoAluguel,NomeCliente,Mes,Ano,NumNota,DataEnvio,EmailDestinatario,EmailCopiaInterna,Status,QtdPDFs)
            VALUES (?,?,?,?,?,?,?,?,?,'Enviado',1)""",
            (id,ct['NContrato'],ct['NomeCliente'],mes_n,ano_n,med.get('NumNota',''),date.today().isoformat(),email_to,email_copia))
        conn2.commit(); conn2.close()
        return jsonify({'ok':True,'email':email_to})
    except Exception as e:
        conn2=get_db()
        conn2.execute("""INSERT INTO nota_debito_log
            (ID_Contrato,NContratoAluguel,NomeCliente,Mes,Ano,NumNota,DataEnvio,EmailDestinatario,Status,MensagemErro)
            VALUES (?,?,?,?,?,?,?,?,'Erro',?)""",
            (id,ct['NContrato'],ct['NomeCliente'],mes_n,ano_n,med.get('NumNota',''),date.today().isoformat(),email_to,str(e)))
        conn2.commit(); conn2.close()
        return jsonify({'error':str(e)}),500

@app.route('/api/contratos-frota/resumo-mensal', methods=['GET'])
def frota_resumo_mensal():
    """Consolidado de todas as medições agrupadas por mês."""
    conn = get_db(); c = conn.cursor()
    c.execute("""
        SELECT m.MesReferencia, m.ID, m.ID_Contrato, m.VolumeMedido, m.ValorTotal,
               m.Status, m.NumNota, m.Vencimento,
               cf.NContrato, cf.ValorPorUnidade, cf.TipoMedicao,
               cl.Razao NomeCliente
        FROM contratos_frota_medicoes m
        JOIN contratos_frota cf ON m.ID_Contrato = cf.ID
        JOIN clientes cl ON cf.ID_Cliente = cl.ID
        ORDER BY m.MesReferencia DESC, cf.NContrato
    """)
    rows = [dict(r) for r in c.fetchall()]
    conn.close()

    from collections import defaultdict, OrderedDict
    by_month = OrderedDict()
    for r in rows:
        mes = r['MesReferencia']
        if mes not in by_month:
            by_month[mes] = {
                'mes': mes,
                'volume_total': 0,
                'valor_total': 0,
                'num_contratos': 0,
                'abertos': 0,
                'fechados': 0,
                'contratos': []
            }
        bm = by_month[mes]
        bm['volume_total'] = round(bm['volume_total'] + (r['VolumeMedido'] or 0), 2)
        bm['valor_total']  = round(bm['valor_total']  + (r['ValorTotal']  or 0), 2)
        bm['num_contratos'] += 1
        if r['Status'] == 'Fechado': bm['fechados'] += 1
        else: bm['abertos'] += 1
        bm['contratos'].append({
            'ID': r['ID'], 'ID_Contrato': r['ID_Contrato'],
            'NContrato': r['NContrato'], 'NomeCliente': r['NomeCliente'],
            'VolumeMedido': r['VolumeMedido'], 'ValorTotal': r['ValorTotal'],
            'ValorPorUnidade': r['ValorPorUnidade'], 'TipoMedicao': r['TipoMedicao'],
            'Status': r['Status'], 'NumNota': r['NumNota'], 'Vencimento': r['Vencimento'],
        })

    meses = list(by_month.values())
    # Totais globais
    totais = {
        'volume_total': round(sum(m['volume_total'] for m in meses), 2),
        'valor_total':  round(sum(m['valor_total']  for m in meses), 2),
        'meses_com_dados': len(meses),
        'meses_fechados': sum(1 for m in meses if m['abertos'] == 0 and m['fechados'] > 0),
    }
    return jsonify({'meses': meses, 'totais': totais})

@app.route('/api/veiculos/venda-fipe', methods=['GET'])
def veiculos_venda_fipe():
    """Veículos disponíveis para venda com histórico FIPE dos últimos 6 meses."""
    from datetime import date, timedelta
    import calendar

    conn = get_db(); c = conn.cursor()

    # Filters
    status_f   = request.args.get('status', 'A venda')
    categoria  = request.args.get('categoria', '')
    tendencia  = request.args.get('tendencia', '')
    busca      = request.args.get('q', '').strip().lower()

    sql = """SELECT v.ID, v.Placa, v.Modelo, v.Marca, v.AnoFab, v.AnoModelo,
                    v.CodgoFIPE, v.CategoriaFIPE, v.Status, v.ValorNF,
                    v.ValorVenda, v.DataVenda, v.KmAtual, v.Cor, v.Combustivel
             FROM veiculos v
             WHERE v.CodgoFIPE IS NOT NULL AND v.CodgoFIPE != ''"""
    params = []
    if status_f and status_f != 'Todos' and status_f != '':
        sql += " AND v.Status=?"; params.append(status_f)
    if categoria:
        sql += " AND v.CategoriaFIPE LIKE ?"; params.append(f'%{categoria}%')
    if busca:
        sql += " AND (LOWER(v.Placa) LIKE ? OR LOWER(v.Modelo) LIKE ? OR LOWER(v.CodgoFIPE) LIKE ?)"
        params += [f'%{busca}%', f'%{busca}%', f'%{busca}%']
    sql += " ORDER BY v.Marca, v.Modelo"

    c.execute(sql, params)
    veics = [dict(r) for r in c.fetchall()]

    # Build last-6-months reference list
    today = date.today()
    months = []
    for i in range(5, -1, -1):
        m = today.month - i
        y = today.year
        while m <= 0: m += 12; y -= 1
        months.append(f"{y}-{m:02d}")

    # Load all FIPE history for these vehicles
    all_fipe_codes = list({v['CodgoFIPE'] for v in veics if v['CodgoFIPE']})
    fipe_hist = {}  # {cod_fipe: {month: valor}}

    if all_fipe_codes:
        placeholders = ','.join('?' * len(all_fipe_codes))
        c.execute(f"""SELECT CodFipe, MesReferencia, ValorFIPE, DataConsulta
                      FROM fipe_catalogo
                      WHERE CodFipe IN ({placeholders}) AND Ativo=1
                      ORDER BY DataConsulta""", all_fipe_codes)
        for r in c.fetchall():
            cod  = r['CodFipe']
            raw  = r['ValorFIPE'] or '0'
            # Normalize value - strip "R$ " and dots
            val_str = raw.replace('R$','').replace('.','').replace(',','.').strip()
            try: val = float(val_str)
            except: val = 0.0
            # Parse MesReferencia to YYYY-MM
            # "março de 2026" or "2026-03"
            mes_ref = r['MesReferencia'] or ''
            if '-' in mes_ref and len(mes_ref) == 7:
                mes_key = mes_ref
            else:
                meses_pt = {'janeiro':'01','fevereiro':'02','março':'03','abril':'04',
                            'maio':'05','junho':'06','julho':'07','agosto':'08',
                            'setembro':'09','outubro':'10','novembro':'11','dezembro':'12'}
                parts = mes_ref.lower().replace(' de ',' ').split()
                if len(parts) >= 2:
                    mn = meses_pt.get(parts[0], '01')
                    yr = parts[-1]
                    mes_key = f"{yr}-{mn}"
                else:
                    mes_key = r['DataConsulta'][:7] if r['DataConsulta'] else ''
            if cod not in fipe_hist: fipe_hist[cod] = {}
            if mes_key: fipe_hist[cod][mes_key] = val

    # Build response
    result = []
    for v in veics:
        cod = v['CodgoFIPE'] or ''
        hist = fipe_hist.get(cod, {})
        # Build 6-month series
        series = []
        prev_val = None
        for mes in months:
            val = hist.get(mes)
            pct = None
            if val and prev_val and prev_val > 0:
                pct = round((val - prev_val) / prev_val * 100, 2)
            series.append({'mes': mes, 'valor': val, 'variacao_pct': pct})
            if val: prev_val = val

        # Current FIPE = most recent available
        fipe_atual = None
        for s in reversed(series):
            if s['valor']: fipe_atual = s['valor']; break

        # 6m trend
        first_val  = next((s['valor'] for s in series if s['valor']), None)
        var_6m_pct = round((fipe_atual - first_val) / first_val * 100, 2) if fipe_atual and first_val and first_val > 0 else None

        # FIPE vs NF
        vlr_nf = float(v['ValorNF'] or 0)
        fipe_vs_nf = round((fipe_atual - vlr_nf) / vlr_nf * 100, 2) if fipe_atual and vlr_nf > 0 else None

        # Trend label
        if var_6m_pct is None:  tend = 'sem_dados'
        elif var_6m_pct > 0.5:  tend = 'subindo'
        elif var_6m_pct < -0.5: tend = 'caindo'
        else:                    tend = 'estavel'

        if tendencia and tendencia != tend: continue

        result.append({
            'ID': v['ID'], 'Placa': v['Placa'], 'Modelo': v['Modelo'],
            'Marca': v['Marca'], 'AnoFab': v['AnoFab'], 'AnoModelo': v['AnoModelo'],
            'CodgoFIPE': cod, 'CategoriaFIPE': v['CategoriaFIPE'],
            'Status': v['Status'], 'ValorNF': vlr_nf,
            'ValorVenda': v['ValorVenda'], 'KmAtual': v['KmAtual'],
            'Cor': v['Cor'], 'Combustivel': v['Combustivel'],
            'FIPEAtual': fipe_atual, 'FIPEvsNF': fipe_vs_nf,
            'Var6mPct': var_6m_pct, 'Tendencia': tend,
            'Historico': series,
        })

    # Summary totals
    totais = {
        'total_veiculos': len(result),
        'total_fipe':   round(sum(r['FIPEAtual'] or 0 for r in result), 2),
        'total_nf':     round(sum(r['ValorNF']   or 0 for r in result), 2),
        'subindo':  sum(1 for r in result if r['Tendencia'] == 'subindo'),
        'caindo':   sum(1 for r in result if r['Tendencia'] == 'caindo'),
        'estavel':  sum(1 for r in result if r['Tendencia'] == 'estavel'),
        'meses':    months,
    }
    conn.close()
    return jsonify({'veiculos': result, 'totais': totais})

@app.route('/api/fipe/proxy', methods=['GET','POST'])
def fipe_proxy():
    """Proxy para a API FIPE parallelum — passa os headers do browser."""
    import urllib.request
    import urllib.error
    
    path = request.args.get('path', '')
    if not path or '..' in path:
        return jsonify({'error': 'Invalid path'}), 400
    
    url = 'https://fipe.parallelum.com.br/api/v2' + path
    headers = {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        'User-Agent': request.headers.get('User-Agent', 'Mozilla/5.0'),
        'Referer': 'https://fipe.parallelum.com.br/',
        'Origin': 'https://fipe.parallelum.com.br',
    }
    
    try:
        if request.method == 'POST':
            body = request.get_data()
            req = urllib.request.Request(url, data=body, headers=headers, method='POST')
        else:
            req = urllib.request.Request(url, headers=headers, method='GET')
        
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = resp.read()
            return app.response_class(data, status=200, mimetype='application/json')
    except urllib.error.HTTPError as e:
        return jsonify({'error': f'FIPE API error: {e.code}'}), e.code
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/fipe/veiculos-ativos', methods=['GET'])
def fipe_veiculos_ativos():
    """Retorna todos os veículos ativos com código FIPE para atualização em lote."""
    conn = get_db(); c = conn.cursor()
    c.execute("""
        SELECT v.ID, v.Placa, v.Modelo, v.Marca, v.AnoFab, v.AnoModelo,
               v.CodgoFIPE, v.CategoriaFIPE, v.Status
        FROM veiculos v
        WHERE v.CodgoFIPE IS NOT NULL AND v.CodgoFIPE != ''
          AND v.Status NOT IN ('Vendido','Vendida')
        ORDER BY v.Marca, v.Modelo, v.Placa
    """)
    rows = [dict(r) for r in c.fetchall()]

    # Load current catalog to know what's already saved this month
    from datetime import date
    mes_atual = date.today().strftime('%Y-%m')
    c.execute("""SELECT CodFipe, MesReferencia FROM fipe_catalogo
                 WHERE DataConsulta LIKE ? OR MesReferencia LIKE ?""",
              (mes_atual + '%', mes_atual + '%'))
    saved = set()
    for r in c.fetchall():
        saved.add(r['CodFipe'] + '|' + (r['MesReferencia'] or ''))

    conn.close()

    # Build unique codes
    seen = set()
    unique = []
    for v in rows:
        cod = v['CodgoFIPE']
        if cod not in seen:
            seen.add(cod)
            unique.append({
                'CodgoFIPE': cod,
                'AnoModelo': v['AnoModelo'] or v['AnoFab'],
                'CategoriaFIPE': v['CategoriaFIPE'] or '',
                'Modelo': v['Modelo'],
                'Marca': v['Marca'],
                'Placas': [x['Placa'] for x in rows if x['CodgoFIPE'] == cod],
            })

    return jsonify({
        'total_veiculos': len(rows),
        'codigos_unicos': len(unique),
        'mes_atual': mes_atual,
        'codigos': unique,
    })

@app.route('/api/relatorio/frota-fipe', methods=['GET'])
def relatorio_frota_fipe():
    """Relatório de frota com avaliação pela tabela FIPE do mês selecionado."""
    import re as re_mod

    mes_ref = request.args.get('mes', '')      # ex: "abril de 2026"
    status_f = request.args.get('status', '')  # '' = todos ativos
    busca    = request.args.get('q', '').strip().lower()

    conn = get_db(); c = conn.cursor()

    # Available months in catalog
    c.execute("SELECT DISTINCT MesReferencia FROM fipe_catalogo WHERE MesReferencia IS NOT NULL AND MesReferencia != '' ORDER BY DataConsulta DESC")
    meses_disp = [r[0] for r in c.fetchall()]
    if not mes_ref and meses_disp:
        mes_ref = meses_disp[0]

    # All active vehicles
    sql = """SELECT v.ID, v.Placa, v.Modelo, v.Marca, v.AnoFab, v.AnoModelo,
                    v.CodgoFIPE, v.CategoriaFIPE, v.Status, v.ValorNF, v.KmAtual, v.Cor
             FROM veiculos v
             WHERE v.Status NOT IN ('Vendido','Vendida')"""
    params = []
    if status_f and status_f not in ('', 'Todos'):
        sql += " AND v.Status=?"; params.append(status_f)
    if busca:
        sql += " AND (LOWER(v.Placa) LIKE ? OR LOWER(v.Modelo) LIKE ? OR LOWER(v.Marca) LIKE ?)"
        params += [f'%{busca}%', f'%{busca}%', f'%{busca}%']
    sql += " ORDER BY v.Status, v.Marca, v.Modelo, v.Placa"
    c.execute(sql, params)
    veics = [dict(r) for r in c.fetchall()]

    # Load FIPE data for selected month — pick best match per CodFipe (closest AnoModelo)
    fipe_map = {}  # cod_fipe -> best ValorFIPE (float)
    if mes_ref:
        c.execute("""SELECT CodFipe, ValorFIPE, AnoModelo FROM fipe_catalogo
                     WHERE MesReferencia=? AND Ativo=1 ORDER BY AnoModelo DESC""", (mes_ref,))
        raw = c.fetchall()
        for r in raw:
            cod = r['CodFipe']
            # Normalize value
            val_str = str(r['ValorFIPE'] or '0').replace('R$','').replace('.','').replace(',','.').strip()
            try: val = float(val_str)
            except: val = 0.0
            if val > 0 and cod not in fipe_map:
                fipe_map[cod] = {'valor': val, 'ano_modelo': r['AnoModelo']}

    conn.close()

    # Build result
    result = []
    for v in veics:
        cod  = v['CodgoFIPE'] or ''
        fipe = fipe_map.get(cod)
        vlr_nf   = float(v['ValorNF'] or 0)
        vlr_fipe = fipe['valor'] if fipe else None
        fipe_vs_nf = round((vlr_fipe - vlr_nf) / vlr_nf * 100, 1) if vlr_fipe and vlr_nf > 0 else None
        result.append({
            'ID': v['ID'], 'Placa': v['Placa'],
            'Modelo': v['Modelo'], 'Marca': v['Marca'],
            'AnoFab': v['AnoFab'], 'AnoModelo': v['AnoModelo'],
            'CodgoFIPE': cod, 'CategoriaFIPE': v['CategoriaFIPE'],
            'Status': v['Status'], 'ValorNF': vlr_nf,
            'KmAtual': v['KmAtual'], 'Cor': v['Cor'],
            'FIPEAtual': vlr_fipe, 'FIPEvsNF': fipe_vs_nf,
            'TemFIPE': bool(cod and fipe),
        })

    # Totals
    com_fipe    = [r for r in result if r['TemFIPE']]
    sem_fipe    = [r for r in result if not r['TemFIPE']]
    tot_fipe    = round(sum(r['FIPEAtual'] or 0 for r in com_fipe), 2)
    tot_nf      = round(sum(r['ValorNF'] for r in result), 2)
    tot_nf_fipe = round(sum(r['ValorNF'] for r in com_fipe), 2)
    fipe_vs_nf_geral = round((tot_fipe - tot_nf_fipe) / tot_nf_fipe * 100, 1) if tot_nf_fipe > 0 else None

    return jsonify({
        'veiculos': result,
        'totais': {
            'total': len(result),
            'com_fipe': len(com_fipe),
            'sem_fipe': len(sem_fipe),
            'vlr_fipe_total': tot_fipe,
            'vlr_nf_total': tot_nf,
            'vlr_nf_com_fipe': tot_nf_fipe,
            'fipe_vs_nf_geral': fipe_vs_nf_geral,
        },
        'mes_ref': mes_ref,
        'meses_disponiveis': meses_disp,
    })

@app.route('/api/contratos-frota/resumo-diario', methods=['GET'])
def frota_resumo_diario():
    """Volume e faturamento por dia, agregados por todos os contratos (ou filtrado)."""
    mes      = request.args.get('mes', '')       # YYYY-MM
    id_ct    = request.args.get('contrato', '')  # ID do contrato
    id_cli   = request.args.get('cliente', '')   # ID do cliente

    conn = get_db(); c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS contratos_frota_diario (
        ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Contrato INTEGER,
        Data TEXT, VolumeDia REAL DEFAULT 0, ValorDia REAL DEFAULT 0,
        MesReferencia TEXT, DataImportacao TEXT)""")
    conn.commit()

    # Available months with daily data
    c.execute("SELECT DISTINCT MesReferencia FROM contratos_frota_diario ORDER BY MesReferencia DESC")
    meses_disp = [r[0] for r in c.fetchall()]
    if not mes and meses_disp:
        mes = meses_disp[0]

    # Filters
    sql = """SELECT d.Data, d.ID_Contrato, d.VolumeDia, d.ValorDia,
                    cf.NContrato, cl.Razao NomeCliente, cl.ID ID_Cliente
             FROM contratos_frota_diario d
             JOIN contratos_frota cf ON cf.ID=d.ID_Contrato
             JOIN clientes cl ON cl.ID=cf.ID_Cliente
             WHERE d.MesReferencia=?"""
    params = [mes]
    if id_ct:
        sql += " AND d.ID_Contrato=?"; params.append(int(id_ct))
    if id_cli:
        sql += " AND cl.ID=?"; params.append(int(id_cli))
    sql += " ORDER BY d.Data, cf.NContrato"

    c.execute(sql, params)
    rows = [dict(r) for r in c.fetchall()]

    # Aggregate by day
    from collections import defaultdict
    by_day = defaultdict(lambda: {'vol': 0.0, 'val': 0.0, 'contratos': set()})
    for r in rows:
        d = r['Data']
        by_day[d]['vol'] += r['VolumeDia']
        by_day[d]['val'] += r['ValorDia']
        by_day[d]['contratos'].add(r['NContrato'])

    dias = []
    vol_acc = 0.0
    val_acc = 0.0
    for data in sorted(by_day.keys()):
        b = by_day[data]
        vol_acc += b['vol']
        val_acc += b['val']
        dias.append({
            'data': data,
            'dia': int(data.split('-')[2]) if '-' in data else 0,
            'vol_dia': round(b['vol'], 2),
            'val_dia': round(b['val'], 2),
            'vol_acum': round(vol_acc, 2),
            'val_acum': round(val_acc, 2),
            'n_contratos': len(b['contratos']),
        })

    # Contracts list for filter dropdown
    c.execute("""SELECT DISTINCT cf.ID, cf.NContrato, cl.Razao NomeCliente
                 FROM contratos_frota_diario d
                 JOIN contratos_frota cf ON cf.ID=d.ID_Contrato
                 JOIN clientes cl ON cl.ID=cf.ID_Cliente
                 WHERE d.MesReferencia=?
                 ORDER BY cf.NContrato""", (mes,))
    contratos_list = [dict(r) for r in c.fetchall()]

    # Clients list
    c.execute("""SELECT DISTINCT cl.ID, cl.Razao NomeCliente
                 FROM contratos_frota_diario d
                 JOIN contratos_frota cf ON cf.ID=d.ID_Contrato
                 JOIN clientes cl ON cl.ID=cf.ID_Cliente
                 WHERE d.MesReferencia=?
                 ORDER BY cl.Razao""", (mes,))
    clientes_list = [dict(r) for r in c.fetchall()]

    conn.close()

    # Summary
    tot_vol = round(sum(d['vol_dia'] for d in dias), 2)
    tot_val = round(sum(d['val_dia'] for d in dias), 2)
    n_dias  = len(dias)
    media_vol = round(tot_vol / n_dias, 2) if n_dias else 0
    dia_pico  = max(dias, key=lambda d: d['vol_dia']) if dias else None

    # Projection: avg * days in month
    import calendar
    from datetime import date
    if mes:
        y, m = int(mes[:4]), int(mes[5:7])
        dias_mes = calendar.monthrange(y, m)[1]
    else:
        dias_mes = 30
    projecao_vol = round(media_vol * dias_mes, 2) if media_vol else 0
    projecao_val = round((tot_val / n_dias * dias_mes), 2) if n_dias else 0

    return jsonify({
        'mes': mes,
        'meses_disponiveis': meses_disp,
        'dias': dias,
        'contratos': contratos_list,
        'clientes': clientes_list,
        'totais': {
            'vol_total': tot_vol,
            'val_total': tot_val,
            'n_dias': n_dias,
            'media_vol': media_vol,
            'dia_pico_data': dia_pico['data'] if dia_pico else None,
            'dia_pico_vol': dia_pico['vol_dia'] if dia_pico else None,
            'projecao_vol': projecao_vol,
            'projecao_val': projecao_val,
            'dias_mes': dias_mes,
        }
    })

@app.route('/api/nota_debito/log', methods=['GET'])
def nota_debito_log_list():
    conn = get_db(); c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS nota_debito_log (
        ID INTEGER PRIMARY KEY AUTOINCREMENT, ID_Contrato INTEGER,
        NContratoAluguel TEXT, NomeCliente TEXT, Mes INTEGER, Ano INTEGER,
        NumNota TEXT, DataEnvio TEXT, EmailDestinatario TEXT, EmailCC TEXT,
        EmailCopiaInterna TEXT, Status TEXT, MensagemErro TEXT, QtdPDFs INTEGER DEFAULT 1)""")
    limit = int(request.args.get('limit', 100))
    c.execute("SELECT * FROM nota_debito_log ORDER BY ID DESC LIMIT ?", (limit,))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return jsonify(rows)

if __name__ == '__main__':
    os.makedirs('static', exist_ok=True)
    init_db(); migrate_db()
    print("🚀 RentGest Pro — http://localhost:5000")
    app.run(debug=False, host='0.0.0.0', port=5000)
