from datetime import datetime, date
from decimal import Decimal
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class BaseTenantModel(db.Model):
    __abstract__ = True
    empresa_id = db.Column(db.Integer, db.ForeignKey("empresas.id", ondelete="CASCADE"), nullable=False, index=True)


class Empresa(db.Model):
    __tablename__ = "empresas"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(160), nullable=False)
    cnpj = db.Column(db.String(20), unique=True, nullable=True)
    segmento = db.Column(db.String(80), nullable=True)
    porte = db.Column(db.String(40), nullable=True)
    meta_margem_liquida = db.Column(db.Numeric(5, 2), default=Decimal("15.00"))
    meta_inadimplencia_max = db.Column(db.Numeric(5, 2), default=Decimal("5.00"))
    ativa = db.Column(db.Boolean, default=True)
    criada_em = db.Column(db.DateTime, default=datetime.utcnow)


class Usuario(db.Model):
    __tablename__ = "usuarios"

    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey("empresas.id", ondelete="CASCADE"), nullable=True, index=True)
    nome = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    senha_hash = db.Column(db.String(255), nullable=False)
    perfil = db.Column(db.String(30), nullable=False, default="CLIENTE")  # SUPERADMIN, CONSULTOR, ADMIN_CLIENTE, GESTOR, CLIENTE (padrão seguro)
    ativo = db.Column(db.Boolean, default=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class RecuperacaoSenha(db.Model):
    """Pedido de recuperação de senha (admin-mediated, sem e-mail).

    A senha temporária NÃO substitui a senha atual: só o hash dela fica
    aqui (senha_temporaria_hash) e o login a aceita como credencial
    alternativa enquanto o pedido estiver APROVADO, sem uso e sem
    expirar (24h). Status: PENDENTE | APROVADO | RECUSADO | USADO |
    EXPIRADO | CANCELADO | IGNORADO (e-mail desconhecido — só rate limit).
    """
    __tablename__ = "recuperacao_senha"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(160), nullable=False, index=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    status = db.Column(db.String(20), nullable=False, default="PENDENTE")
    senha_temporaria_hash = db.Column(db.String(255), nullable=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
    aprovado_em = db.Column(db.DateTime, nullable=True)
    aprovado_por = db.Column(db.String(160), nullable=True)
    expira_em = db.Column(db.DateTime, nullable=True)
    usado_em = db.Column(db.DateTime, nullable=True)


class ConfiguracaoSistema(db.Model):
    """Configuração chave-valor da LcAdvisory (CNPJ e links públicos).

    Chaves: cnpj_lcadvisory (só dígitos, 14 — aparece no contrato de
    adesão no lugar de [PREENCHER]), link_facebook, link_linkedin e
    link_franq (vazio = logo sem link na faixa do site). Só o admin
    grava; a leitura pública devolve só esses campos — nada sensível.
    """
    __tablename__ = "configuracoes_sistema"

    chave = db.Column(db.String(60), primary_key=True)
    valor = db.Column(db.Text, nullable=True)
    atualizado_em = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class PagamentoAntecipado(db.Model):
    """Pagamento Pix único da Compra Antecipada (R$ 30,00).

    Uma linha por pagamento criado no Mercado Pago: guarda o QR Code
    (copia e cola + imagem base64) e o status, para a tela do Pix
    sobreviver ao reload e a retentativa não criar cobrança duplicada
    (a mesma X-Idempotency-Key devolve o mesmo pagamento). A isenção de
    12 meses só é ativada pelo webhook (pagamento aprovado) — o
    pagamento pendente NÃO isenta nada. Status: o do Mercado Pago
    (pending | approved | rejected | cancelled).
    """
    __tablename__ = "pagamentos_antecipado"

    id = db.Column(db.String(36), primary_key=True)
    assinatura_id = db.Column(db.String(36), nullable=False, index=True)
    empresa_id = db.Column(db.String(36), nullable=False, index=True)
    payment_id = db.Column(db.String(60), nullable=False, unique=True)
    qr_code = db.Column(db.Text, nullable=True)
    qr_code_base64 = db.Column(db.Text, nullable=True)
    valor = db.Column(db.Numeric(10, 2), nullable=False, default=Decimal("30.00"))
    status = db.Column(db.String(20), nullable=False, default="pending")
    motivo = db.Column(db.String(255), nullable=True)
    external_reference = db.Column(db.String(120), nullable=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
    atualizado_em = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    pago_em = db.Column(db.DateTime, nullable=True)


class WhatsAppConversa(db.Model):
    """Conversa do bot de WhatsApp Business (Cloud API da Meta).

    Uma linha por número de telefone (só dígitos, com DDI/DDD). `estado`
    é o passo do roteiro (INICIO, AGUARDANDO_NECESSIDADE, AGUARDANDO_HORARIO,
    AGUARDANDO_NOME, AGUARDANDO_EMPRESA, AGUARDANDO_HUMANO, CONCLUIDO) e
    `dados` guarda necessidade, horário preferido, nome, empresa, lead_id
    e o resultado da notificação ao admin. Sem resposta por 30 min o
    roteiro recomeça com a saudação.
    """
    __tablename__ = "whatsapp_conversas"

    telefone = db.Column(db.String(30), primary_key=True)
    estado = db.Column(db.String(30), nullable=False, default="INICIO")
    dados = db.Column(db.JSON, nullable=False, default=dict)
    ultima_mensagem_em = db.Column(db.DateTime, default=datetime.utcnow)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
    atualizado_em = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Plano(db.Model):
    __tablename__ = "planos"

    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(30), unique=True, nullable=False)
    nome = db.Column(db.String(80), nullable=False)
    valor_mensal = db.Column(db.Numeric(10, 2), nullable=False)
    limite_usuarios = db.Column(db.Integer, default=3)
    modulos_json = db.Column(db.Text, nullable=False)  # Ex: ["DASHBOARD","CONSULTORIA_360","ERP"]


class Assinatura(db.Model):
    __tablename__ = "assinaturas"

    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey("empresas.id", ondelete="CASCADE"), nullable=False, index=True)
    plano_id = db.Column(db.Integer, db.ForeignKey("planos.id"), nullable=True)
    plano_nome = db.Column(db.String(80), nullable=False, default="Start")
    status = db.Column(db.String(25), nullable=False, default="TRIAL")  # TRIAL, ATIVA, INADIMPLENTE, CANCELADA
    mp_preapproval_id = db.Column(db.String(120), nullable=True)
    mp_payment_id = db.Column(db.String(120), nullable=True)
    trial_ate = db.Column(db.DateTime, nullable=True)
    atualizada_em = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# =============================================================================
# MÓDULO ERP (Produtos, Fornecedores, Ordens de Compra, Financeiro, Estoque)
# =============================================================================

class Fornecedor(BaseTenantModel):
    __tablename__ = "fornecedores"

    id = db.Column(db.Integer, primary_key=True)
    razao_social = db.Column(db.String(160), nullable=False)
    cnpj = db.Column(db.String(20), nullable=True)
    email = db.Column(db.String(160), nullable=True)
    telefone = db.Column(db.String(30), nullable=True)
    aprovado = db.Column(db.Boolean, default=True)
    limite_credito = db.Column(db.Numeric(14, 2), default=Decimal("0.00"))
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class Produto(BaseTenantModel):
    __tablename__ = "produtos"

    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(60), nullable=False)
    nome = db.Column(db.String(160), nullable=False)
    preco_custo = db.Column(db.Numeric(14, 2), default=Decimal("0.00"))
    preco_venda = db.Column(db.Numeric(14, 2), default=Decimal("0.00"))
    estoque_atual = db.Column(db.Numeric(14, 3), default=Decimal("0.000"))
    estoque_minimo = db.Column(db.Numeric(14, 3), default=Decimal("0.000"))
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class OrdemCompra(BaseTenantModel):
    __tablename__ = "ordens_compra"

    id = db.Column(db.Integer, primary_key=True)
    fornecedor_id = db.Column(db.Integer, db.ForeignKey("fornecedores.id"), nullable=False)
    valor_total = db.Column(db.Numeric(14, 2), default=Decimal("0.00"))
    status = db.Column(db.String(25), default="ABERTA")  # ABERTA, APROVADA, RECEBIDA, CANCELADA
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class MovimentacaoEstoque(BaseTenantModel):
    __tablename__ = "movimentacoes_estoque"

    id = db.Column(db.Integer, primary_key=True)
    produto_id = db.Column(db.Integer, db.ForeignKey("produtos.id"), nullable=False)
    tipo = db.Column(db.String(20), nullable=False)  # ENTRADA, SAIDA, AJUSTE, TRANSFERENCIA
    quantidade = db.Column(db.Numeric(14, 3), nullable=False)
    saldo_anterior = db.Column(db.Numeric(14, 3), default=Decimal("0.000"))
    saldo_atual = db.Column(db.Numeric(14, 3), default=Decimal("0.000"))
    observacao = db.Column(db.String(255), nullable=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class ContaReceber(BaseTenantModel):
    __tablename__ = "contas_receber"

    id = db.Column(db.Integer, primary_key=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=True)
    descricao = db.Column(db.String(180), nullable=False)
    valor = db.Column(db.Numeric(14, 2), nullable=False)
    data_vencimento = db.Column(db.Date, nullable=False, default=date.today)
    data_pagamento = db.Column(db.Date, nullable=True)
    status = db.Column(db.String(20), default="PENDENTE")  # PENDENTE, PAGO, ATRASADO


class ContaPagar(BaseTenantModel):
    __tablename__ = "contas_pagar"

    id = db.Column(db.Integer, primary_key=True)
    fornecedor_id = db.Column(db.Integer, db.ForeignKey("fornecedores.id"), nullable=True)
    descricao = db.Column(db.String(180), nullable=False)
    valor = db.Column(db.Numeric(14, 2), nullable=False)
    data_vencimento = db.Column(db.Date, nullable=False, default=date.today)
    data_pagamento = db.Column(db.Date, nullable=True)
    status = db.Column(db.String(20), default="PENDENTE")  # PENDENTE, PAGO, ATRASADO


# =============================================================================
# MÓDULO WMS (Armazéns, Endereçamento, Separação FEFO)
# =============================================================================

class Armazem(BaseTenantModel):
    __tablename__ = "armazens"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    codigo = db.Column(db.String(30), nullable=False)


class EnderecoArmazem(BaseTenantModel):
    __tablename__ = "enderecos_armazem"

    id = db.Column(db.Integer, primary_key=True)
    armazem_id = db.Column(db.Integer, db.ForeignKey("armazens.id", ondelete="CASCADE"), nullable=False)
    codigo_endereco = db.Column(db.String(40), nullable=False)  # rua-modulo-nivel-posicao
    capacidade = db.Column(db.Numeric(14, 2), default=Decimal("100.00"))
    ocupacao_atual = db.Column(db.Numeric(14, 2), default=Decimal("0.00"))


class OrdemSeparacao(BaseTenantModel):
    __tablename__ = "ordens_separacao"

    id = db.Column(db.Integer, primary_key=True)
    pedido_venda_id = db.Column(db.Integer, nullable=True)
    prioridade = db.Column(db.Integer, default=1)
    status = db.Column(db.String(25), default="PENDENTE")  # PENDENTE, EM_SEPARACAO, CONCLUIDA
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


# =============================================================================
# MÓDULO CRM (Clientes, Funil de Vendas, Pedidos)
# =============================================================================

class Cliente(BaseTenantModel):
    __tablename__ = "clientes"

    id = db.Column(db.Integer, primary_key=True)
    tipo_pessoa = db.Column(db.String(5), default="PJ")  # PF, PJ
    nome = db.Column(db.String(160), nullable=False)
    documento = db.Column(db.String(20), nullable=True)
    email = db.Column(db.String(160), nullable=True)
    limite_credito = db.Column(db.Numeric(14, 2), default=Decimal("0.00"))
    score = db.Column(db.Integer, default=70)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class OportunidadeFunil(BaseTenantModel):
    __tablename__ = "oportunidades_funil"

    id = db.Column(db.Integer, primary_key=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=True)
    titulo = db.Column(db.String(160), nullable=False)
    valor_estimado = db.Column(db.Numeric(14, 2), default=Decimal("0.00"))
    estagio = db.Column(db.String(30), default="PROSPECCAO")  # PROSPECCAO, PROPOSTA, NEGOCIACAO, GANHO, PERDIDO
    probabilidade = db.Column(db.Integer, default=20)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class PedidoVenda(BaseTenantModel):
    __tablename__ = "pedidos_venda"

    id = db.Column(db.Integer, primary_key=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=False)
    valor_total = db.Column(db.Numeric(14, 2), default=Decimal("0.00"))
    status = db.Column(db.String(25), default="ABERTO")  # ABERTO, FATURADO, CANCELADO
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


# =============================================================================
# MÓDULO SAP CONTÁBIL & FISCAL (Plano de Contas CPC, Centros de Custo, Impostos)
# =============================================================================

class PlanoContas(BaseTenantModel):
    __tablename__ = "plano_contas"

    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(30), nullable=False)  # Ex: 1.1.01, 3.1.01, 4.1.01
    nome = db.Column(db.String(140), nullable=False)
    tipo = db.Column(db.String(20), nullable=False)  # ATIVO, PASSIVO, PL, RECEITA, CUSTO, DESPESA
    natureza = db.Column(db.String(15), nullable=False)  # DEVEDORA, CREDORA
    analitica = db.Column(db.Boolean, default=True)


class CentroCusto(BaseTenantModel):
    __tablename__ = "centros_custo"

    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(20), nullable=False)
    nome = db.Column(db.String(120), nullable=False)


class LancamentoContabil(BaseTenantModel):
    __tablename__ = "lancamentos_contabeis"

    id = db.Column(db.Integer, primary_key=True)
    data_lancamento = db.Column(db.Date, nullable=False, default=date.today)
    competencia = db.Column(db.String(7), nullable=False)  # YYYY-MM
    historico = db.Column(db.String(255), nullable=False)
    origem_modulo = db.Column(db.String(30), default="SAP")  # SAP, ERP, CRM
    estornado = db.Column(db.Boolean, default=False)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class LogIntegracao(BaseTenantModel):
    __tablename__ = "logs_integracao"

    id = db.Column(db.Integer, primary_key=True)
    origem = db.Column(db.String(30), nullable=False)
    destino = db.Column(db.String(30), nullable=False)
    evento = db.Column(db.String(120), nullable=False)
    detalhes = db.Column(db.Text, nullable=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
