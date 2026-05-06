# RentGest V3 — Sistema de Gestão de Frota

Sistema completo de gestão de locação de veículos, financiamentos, clientes, contas a pagar/receber e controle financeiro.

---

## Requisitos

- **Python 3.10 ou superior** — [https://www.python.org/downloads/](https://www.python.org/downloads/)
- Pip (incluído com o Python)
- Navegador moderno (Chrome, Firefox, Edge)

---

## Instalação e Inicialização

### Windows

1. Instale o Python em [https://www.python.org/downloads/](https://www.python.org/downloads/)
   - ✅ Marque a opção **"Add Python to PATH"** durante a instalação
2. Extraia a pasta `rentgestV3` para um local de sua preferência (ex: `C:\rentgestV3`)
3. Dê duplo clique em **`iniciar.bat`**
4. O navegador abrirá automaticamente em `http://localhost:5000`

### Linux / Mac

```bash
# Extraia a pasta e acesse via terminal
cd /caminho/para/rentgestV3

# Dê permissão ao script (apenas na primeira vez)
chmod +x iniciar.sh

# Inicie o sistema
./iniciar.sh
```

### Inicialização manual (qualquer sistema)

```bash
cd rentgestV3

# Instalar dependências
pip install -r requirements.txt

# Iniciar servidor
python app.py
```

Acesse: [http://localhost:5000](http://localhost:5000)

---

## Estrutura de Arquivos

```
rentgestV3/
├── app.py                    # Backend Flask (API + lógica de negócio)
├── requirements.txt          # Dependências Python
├── iniciar.bat               # Script de inicialização (Windows)
├── iniciar.sh                # Script de inicialização (Linux/Mac)
├── README.md                 # Este arquivo
├── static/
│   └── index.html            # Frontend completo (HTML + CSS + JS)
├── backups/                  # Pasta para backups manuais do banco
├── uploads/
│   └── financiamentos/       # Arquivos de contratos de financiamento
└── rentgest.db               # Banco de dados SQLite (criado automaticamente)
```

---

## Módulos do Sistema

| Módulo | Descrição |
|--------|-----------|
| Dashboard | KPIs gerais da operação |
| Clientes | Cadastro de clientes e fornecedores |
| Veículos | Frota, importação em lote, catálogo FIPE |
| Implementos | Carretas, implementos vinculados à frota |
| Contratos de Aluguel | Locações, renovações, devoluções |
| Parcelas de Aluguel | Recebimentos, histórico de pagamentos |
| Financiamentos | Contratos bancários, parcelas, amortização |
| Contas a Pagar | Despesas, compras, parcelas de financiamento |
| Contas a Receber | Receitas avulsas |
| Caixa / Banco | Movimentações por portador |
| Livro Razão | Escrituração contábil por conta |
| Histórico de Locações | Relatório completo de contratos |
| Catálogo FIPE | Consulta e armazenamento de preços |
| Modelos de Contrato | Templates DOCX com variáveis dinâmicas |
| Importações | Clientes, fornecedores, veículos via Excel/CSV |
| Configuração da Empresa | Dados, logo, contas contábeis |

---

## Importação de Veículos — Condição de Pagamento

Ao importar veículos via planilha, o campo **Condição de Pagamento** determina o lançamento automático:

| Valor | Resultado |
|-------|-----------|
| `A Vista` | 1 parcela no **Contas a Pagar** pelo valor de custo |
| `Parcelado` | N parcelas no **Contas a Pagar** (usar campo Nº Parcelas) |
| `Financiado` | Veículo marcado como **Pendente de Financiamento** — vincule em *Financiamentos > Contratos Pendentes* |

---

## Backup Manual

Para fazer backup do banco de dados, copie o arquivo `rentgest.db` para a pasta `backups/` com a data:

```bash
# Windows
copy rentgest.db backups\rentgest_backup_2026-03-22.db

# Linux/Mac
cp rentgest.db backups/rentgest_backup_2026-03-22.db
```

---

## Suporte Técnico

Em caso de problemas:
1. Verifique se o Python está instalado: `python --version`
2. Reinstale as dependências: `pip install -r requirements.txt --force-reinstall`
3. Verifique se a porta 5000 não está em uso por outro programa

---

## Versão

**RentGest V3** — Março 2026  
Correções desta versão:
- Importação de veículos: lançamentos no Contas a Pagar não eram duplicados em atualizações
- Importação de veículos: valor correto no CP conforme DescontoModalidade
- Importação de veículos: fluxo Financiado → StatusFin=Pendente funcionando corretamente
