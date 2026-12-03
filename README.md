# Sistema Integrado de Gestão

Sistema completo multi-módulo com **ERP, WMS, CRM, VOM, PDA e SAP (Contábil/Fiscal)**, totalmente integrado, com banco de dados SQLite, APIs REST e interface web.

## Módulos e Regras de Negócio Implementadas

### 🏢 ERP - Enterprise Resource Planning
- Cadastro de produtos com SKU único e cálculo automático de margem de lucro
- Fornecedores com controle de aprovação e limite de crédito
- Ordens de compra com validação de fornecedor aprovado e limite de crédito
- Notas fiscais de entrada com impostos (ICMS, IPI)
- Contas a pagar e receber com status (PENDENTE, PAGO, ATRASADO)
- Movimentação de estoque (ENTRADA, SAIDA, AJUSTE, TRANSFERENCIA) com saldo anterior/atual
- Alerta de estoque mínimo automático
- Fluxo de caixa previsto (30 dias)

### 📦 WMS - Warehouse Management System
- Múltiplos armazéns com endereçamento (rua-módulo-nível-posição)
- Controle de capacidade e ocupação por endereço
- Ordens de separação com prioridade por score do cliente
- **FEFO** (First Expired, First Out) na separação por lote/validade
- Recebimento de mercadoria com conferência, avarias e **putaway** automático
- Inventário geral/cíclico com ajuste automático de estoque por diferença
- Relatório de ocupação por armazém

### 👥 CRM - Customer Relationship Management
- Clientes PF/PJ com score automático (histórico, inadimplência, valor)
- Contatos por cliente
- Funil de vendas com estágios e probabilidade automática
- Atividades (ligação, email, reunião, visita)
- Pedidos de venda com validação de estoque, limite de crédito e inadimplência
- Faturamento integra com ERP (baixa estoque) e SAP (contabiliza receita/CMV)
- Campanhas de marketing

### 🤝 VOM - Vendor On-Boarding Management
- Solicitação de cadastro de fornecedor com 5 etapas
- Checklist automático gerado por etapa
- Documentos obrigatórios (CNPJ, Contrato Social, FGTS, Joint, Endereço, Bancários)
- Avanço de etapa apenas com todos itens concluídos
- Aprovação só com documentos completos → **integra automática no ERP e SAP**
- Avaliação de fornecedores por critério ponderado (qualidade, prazo, preço...)

### 🏭 PDA - Production Data Analysis
- Ordens de produção com planejamento
- Registro de produção por turno/máquina/operador
- **Cálculo automático de OEE** (Disponibilidade × Performance × Qualidade)
- Baixa automática de matéria-prima e entrada de produto acabado no estoque ERP
- Controle de refugo e taxa de qualidade
- Manutenção de máquinas (preventiva/corretiva/preditiva)
- Dashboard de produção consolidado

### 💰 SAP - Sistema Contábil & Fiscal
- Plano de contas padrão brasileiro (CPC) com contas sintéticas/analíticas
- **Método das partidas dobradas** (valida Débito = Crédito antes de contabilizar)
- Centros de custo
- Impostos (ICMS, PIS, COFINS, IPI, ISS, IRPJ, CSLL) com alíquotas
- Apuração automática de imposto por competência
- Balancete e **DRE** (Receitas - Custos - Despesas = Lucro)
- Contabilização automática de compras e vendas integrada

### 🔄 Integração entre Módulos
- Toda operação gera log de integração rastreável
- CRM → ERP (baixa estoque, conta a receber)
- CRM → SAP (contabiliza venda + CMV)
- ERP → WMS (ordem de separação, recebimento)
- ERP → SAP (conta a pagar, entrada mercadoria)
- VOM → ERP/SAP (cadastro fornecedor aprovado)
- PDA → ERP (entrada produto acabado, baixa MP)

## Instalação e Execução

```bash
# 1. Instalar dependências
pip install -r requirements.txt

# 2. Inicializar banco de dados (cria tabelas + dados de demonstração)
python init_db.py

# 3. Rodar a aplicação
python app.py
```

Acesse: **http://localhost:5000**

## Principais Endpoints da API

| Módulo | Endpoint | Método | Descrição |
|--------|----------|--------|-----------|
| Geral | `/api/integracao/dashboard` | GET | Dashboard consolidado |
| Geral | `/api/integracao/logs` | GET | Logs de integração |
| ERP | `/api/erp/produtos` | GET/POST | Produtos |
| ERP | `/api/erp/ordens-compra` | GET/POST | Ordens de compra |
| ERP | `/api/erp/fluxo-caixa` | GET | Fluxo de caixa |
| WMS | `/api/wms/ordens-separacao` | GET/POST | Ordens de separação |
| WMS | `/api/wms/relatorios/ocupacao` | GET | Ocupação armazém |
| CRM | `/api/crm/clientes` | GET/POST | Clientes |
| CRM | `/api/crm/pedidos-venda` | GET/POST | Pedidos de venda |
| CRM | `/api/crm/funil-vendas` | GET | Funil de vendas |
| VOM | `/api/vom/solicitacoes` | GET/POST | Onboarding fornecedores |
| VOM | `/api/vom/solicitacoes/{id}/aprovar` | POST | Aprovar e integrar |
| PDA | `/api/pda/ordens-producao` | GET/POST | Ordens de produção |
| PDA | `/api/pda/registros-producao` | POST | Registrar produção (calcula OEE) |
| PDA | `/api/pda/dashboard` | GET | Dashboard produção |
| SAP | `/api/sap/lancamentos` | GET/POST | Lançamentos contábeis |
| SAP | `/api/sap/apuracoes` | GET/POST | Apuração de impostos |
| SAP | `/api/sap/dre/{competencia}` | GET | Demonstrativo de resultado |

## Estrutura do Projeto

```
sistema_gestao/
├── app.py              # Aplicação Flask principal
├── models.py           # 30+ modelos de dados (SQLAlchemy)
├── services.py         # Regras de negócio de cada módulo
├── routes.py           # APIs REST (70+ endpoints)
├── init_db.py          # Inicialização + dados demo
├── requirements.txt    # Dependências
├── static/
│   └── index.html      # Interface web completa (dashboard)
└── instance/
    └── sistema_gestao.db  # Banco SQLite (gerado automaticamente)
```

---

# EDRAS SaaS - primeira camada multiempresa (v0.1.0)

Esta versão acrescenta o núcleo inicial de SaaS sem remover os módulos operacionais existentes:

- Portal de entrada em `/` com login e cadastro de empresa.
- Ambiente operacional do cliente em `/app`.
- Console central da plataforma em `/admin` para o usuário `SUPERADMIN`.
- Cadastro de empresas, usuários, planos, assinaturas e histórico estrutural de pagamentos.
- Avaliação inicial de 14 dias no plano Start.
- Contexto de empresa e filtro automático por `empresa_id` nos modelos operacionais herdados de `BaseModel`.
- Bloqueio de endpoints operacionais sem sessão e sem empresa selecionada.
- Verificação dos módulos incluídos no plano.
- Token CSRF obrigatório para operações de escrita autenticadas.
- PostgreSQL com driver Psycopg 3, adequado para usar a connection string do Supabase.
- Configuração inicial de deploy no Render via `render.yaml`.

## Executar localmente

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS/Termux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # ajuste DATABASE_URL e SECRET_KEY se for usar PostgreSQL
python app.py
```

Para ambiente local sem `DATABASE_URL`, a aplicação continua usando SQLite em `instance/sistema_gestao.db`.

## Primeiro administrador da plataforma

Crie o usuário mestre manualmente, sem senha padrão embutida:

```bash
python create_superadmin.py
```

O cadastro público cria usuários `ADMIN` de suas próprias empresas. O `SUPERADMIN` é separado e acessa o console `/admin`.

## Render + Supabase

1. Crie/seleciona o banco PostgreSQL no Supabase.
2. Copie a connection string PostgreSQL do Supabase e configure `DATABASE_URL` no Render.
3. Configure `SECRET_KEY` com um segredo aleatório longo; não reutilize a chave local.
4. Faça o deploy usando o `render.yaml` ou configure `pip install -r requirements.txt` e `gunicorn --workers 2 --threads 4 --timeout 120 --bind 0.0.0.0:$PORT app:app`.
5. Verifique `/health` e confirme `banco: OK`.
6. Execute `python create_superadmin.py` no Shell do Render para criar seu usuário mestre.
7. Faça login em `/` e teste o cadastro de uma empresa de homologação antes de liberar clientes reais.

## Migração de dados legados

Na primeira inicialização, a aplicação cria as tabelas SaaS e acrescenta `empresa_id` às tabelas operacionais antigas. Os registros que já existiam são associados à empresa interna **EDRAS - Dados existentes**, com assinatura interna sem cobrança para que o SUPERADMIN possa abrir esse ambiente. Ela não entra na contagem comercial de clientes. A rotina é incremental e não apaga os registros, mas faça backup completo do banco antes de executar a primeira implantação sobre dados reais.

O cadastro de novas empresas cria uma assinatura `TRIAL` de 14 dias no plano Start. Os planos iniciais são valores comerciais configuráveis no código e no banco: Start (R$ 149), Business (R$ 349), Professional (R$ 699) e Enterprise (sob contrato).

## Limites desta primeira entrega

- O núcleo de cadastro, sessão, tenant, catálogo de planos, avaliação e console inicial está implementado.
- A tabela de pagamentos já existe, mas **nenhum gateway foi conectado**. Não há cobrança real, webhook, emissão de nota ou alteração automática de status por pagamento nesta versão.
- As permissões por cargo ainda precisam ser detalhadas por ação e módulo. Os perfis iniciais são `SUPERADMIN` e `ADMIN`; os demais perfis previstos devem ser implementados antes de uso amplo. O limite de usuários fica cadastrado no plano, mas convite/cadastro de usuários adicionais e enforcement desse limite ainda não foram implementados.
- A migração adiciona o vínculo da empresa aos modelos operacionais; regras de unicidade que hoje são globais (por exemplo, SKU ou número de documento) ainda precisam virar restrições compostas por empresa.
- Antes de produção comercial, completar testes de isolamento de todas as rotas e relacionamentos, rate limiting de login, recuperação de senha, verificação de e-mail, trilha de auditoria de administração, política de backup/restauração e integração de pagamento.
- O plano Start libera Dashboard e ERP; Business libera Dashboard, ERP, CRM, WMS e VOM; Professional e Enterprise liberam também PDA e SAP, além dos recursos avançados previstos.

Esta entrega é uma fundação técnica de homologação. Não considere a plataforma pronta para receber dados sensíveis de clientes até concluir os itens de segurança e validação listados acima.

### Observações sobre recursos comerciais

A lista de módulos é utilizada como controle de acesso a endpoints já existentes. Recursos anunciados como BI/IA avançados, múltiplas empresas sob um mesmo grupo e integrações especiais permanecem marcados como planejados ou dependem de desenvolvimento adicional; não devem ser anunciados como disponíveis nesta versão. Cada conta cliente criada agora representa um tenant independente. O recurso de matriz/grupo com filiais e usuários compartilhados ainda não está implementado.

## Supabase, SUPERADMIN e Mercado Pago

Consulte `MIGRACAO_SUPABASE_MERCADOPAGO.md` para configurar PostgreSQL/Supabase, criar o usuário SUPERADMIN, cadastrar as variáveis do Mercado Pago no Render e homologar webhooks. A integração de assinatura é iniciada por `POST /api/saas/billing/checkout` e confirmada no servidor por `POST /api/saas/mercadopago/webhook`.# sistemaEdras