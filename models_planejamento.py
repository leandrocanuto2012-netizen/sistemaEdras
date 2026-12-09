"""Modelos das novas áreas do EDRAS 360° (espelho SQLAlchemy das tabelas
criadas em sql/supabase_cadastro_sucessao_fiscal.sql):

- Cadastro do Cliente (área ADM): ClienteConsultoria + patrimônio,
  investimentos, bancos, cartões, metas e documentos anexados.
- Sucessão Patrimonial: ClienteSeguro + PlanoSucessao (cobertura x necessidade).
- Planejamento Fiscal: PlanejamentoFiscal + FiscalCnae.
- Leads do site público: LeadSite.

Observação de tipo: empresa_id é String (TEXT no SQL). O runtime do EDRAS
resolve o id da empresa como texto (app.py usa DEFAULT_EMPRESA_ID UUID e
as rotas comparam com `id::text = %s`); o tipo real de empresas.id no
Supabase não é garantido pelo repositório (models.py diz INTEGER), então
TEXT aceita os dois formatos. Por isso não há ForeignKey de empresa_id.
"""
from datetime import datetime
from decimal import Decimal
from models import db


class ClienteConsultoria(db.Model):
    __tablename__ = "clientes_consultoria"

    id = db.Column(db.BigInteger, primary_key=True)
    empresa_id = db.Column(db.String(64), nullable=False, index=True)
    tipo_pessoa = db.Column(db.String(5), nullable=False, default="PF")  # PF, PJ
    nome = db.Column(db.String(160), nullable=False)
    documento = db.Column(db.String(20), nullable=True)  # CPF ou CNPJ
    rg = db.Column(db.String(20), nullable=True)
    data_nascimento = db.Column(db.Date, nullable=True)
    estado_civil = db.Column(db.String(30), nullable=True)
    regime_bens = db.Column(db.String(40), nullable=True)
    email = db.Column(db.String(160), nullable=True)
    telefone = db.Column(db.String(30), nullable=True)
    whatsapp = db.Column(db.String(30), nullable=True)
    endereco_logradouro = db.Column(db.String(200), nullable=True)
    endereco_numero = db.Column(db.String(20), nullable=True)
    endereco_complemento = db.Column(db.String(100), nullable=True)
    endereco_bairro = db.Column(db.String(100), nullable=True)
    endereco_cidade = db.Column(db.String(100), nullable=True)
    endereco_uf = db.Column(db.String(2), nullable=True)
    endereco_cep = db.Column(db.String(10), nullable=True)
    profissao = db.Column(db.String(120), nullable=True)
    empresa_trabalho = db.Column(db.String(160), nullable=True)
    renda_mensal = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    outras_receitas_mensais = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    fonte_renda = db.Column(db.String(200), nullable=True)
    # Cônjuge
    conjuge_nome = db.Column(db.String(160), nullable=True)
    conjuge_documento = db.Column(db.String(20), nullable=True)
    conjuge_data_nascimento = db.Column(db.Date, nullable=True)
    conjuge_profissao = db.Column(db.String(120), nullable=True)
    conjuge_renda_mensal = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    conjuge_telefone = db.Column(db.String(30), nullable=True)
    conjuge_email = db.Column(db.String(160), nullable=True)
    dependentes = db.Column(db.Integer, nullable=False, default=0)
    patrimonio_total_declarado = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    observacoes = db.Column(db.Text, nullable=True)
    lgpd_aceite = db.Column(db.Boolean, nullable=False, default=False)
    lgpd_aceite_em = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(20), nullable=False, default="ATIVO")  # ATIVO, INATIVO, ARQUIVADO
    criado_por = db.Column(db.String(160), nullable=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
    atualizado_em = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ClientePatrimonio(db.Model):
    __tablename__ = "cliente_patrimonio"

    id = db.Column(db.BigInteger, primary_key=True)
    cliente_id = db.Column(db.BigInteger, db.ForeignKey("clientes_consultoria.id", ondelete="CASCADE"), nullable=False, index=True)
    empresa_id = db.Column(db.String(64), nullable=False)
    tipo = db.Column(db.String(30), nullable=False)  # IMOVEL, VEICULO, EMPRESA_PARTICIPACAO, OUTRO
    descricao = db.Column(db.String(200), nullable=False)
    valor = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    onus = db.Column(db.String(200), nullable=True)
    observacao = db.Column(db.Text, nullable=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class ClienteInvestimento(db.Model):
    __tablename__ = "cliente_investimentos"

    id = db.Column(db.BigInteger, primary_key=True)
    cliente_id = db.Column(db.BigInteger, db.ForeignKey("clientes_consultoria.id", ondelete="CASCADE"), nullable=False, index=True)
    empresa_id = db.Column(db.String(64), nullable=False)
    tipo = db.Column(db.String(30), nullable=False)  # POUPANCA, CDB, TESOURO_DIRETO, ACOES, FII, FUNDO, PREVIDENCIA, CRIPTO, OUTRO
    instituicao = db.Column(db.String(120), nullable=True)
    valor = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    rendimento_mensal_pct = db.Column(db.Numeric(6, 2), nullable=True)
    aporte_mensal = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    observacao = db.Column(db.Text, nullable=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class ClienteBanco(db.Model):
    __tablename__ = "cliente_bancos"

    id = db.Column(db.BigInteger, primary_key=True)
    cliente_id = db.Column(db.BigInteger, db.ForeignKey("clientes_consultoria.id", ondelete="CASCADE"), nullable=False, index=True)
    empresa_id = db.Column(db.String(64), nullable=False)
    banco = db.Column(db.String(120), nullable=False)
    agencia = db.Column(db.String(20), nullable=True)
    conta = db.Column(db.String(30), nullable=True)
    tipo_conta = db.Column(db.String(20), nullable=False, default="CORRENTE")  # CORRENTE, POUPANCA, PJ
    saldo = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    limite_credito = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    gerente_nome = db.Column(db.String(120), nullable=True)
    gerente_telefone = db.Column(db.String(30), nullable=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class ClienteCartao(db.Model):
    __tablename__ = "cliente_cartoes"

    id = db.Column(db.BigInteger, primary_key=True)
    cliente_id = db.Column(db.BigInteger, db.ForeignKey("clientes_consultoria.id", ondelete="CASCADE"), nullable=False, index=True)
    empresa_id = db.Column(db.String(64), nullable=False)
    banco_bandeira = db.Column(db.String(120), nullable=False)
    final_cartao = db.Column(db.String(4), nullable=True)
    limite = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    fatura_media_mensal = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    dia_vencimento = db.Column(db.Integer, nullable=True)
    tipo = db.Column(db.String(20), nullable=False, default="CREDITO")  # CREDITO, DEBITO
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class ClienteMeta(db.Model):
    __tablename__ = "cliente_metas"

    id = db.Column(db.BigInteger, primary_key=True)
    cliente_id = db.Column(db.BigInteger, db.ForeignKey("clientes_consultoria.id", ondelete="CASCADE"), nullable=False, index=True)
    empresa_id = db.Column(db.String(64), nullable=False)
    descricao = db.Column(db.String(200), nullable=False)
    valor_alvo = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    valor_atual = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    prazo = db.Column(db.Date, nullable=True)
    prioridade = db.Column(db.String(10), nullable=False, default="MEDIA")  # ALTA, MEDIA, BAIXA
    status = db.Column(db.String(20), nullable=False, default="ABERTA")  # ABERTA, EM_ANDAMENTO, CONCLUIDA, CANCELADA
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class ClienteDocumento(db.Model):
    __tablename__ = "cliente_documentos"

    id = db.Column(db.BigInteger, primary_key=True)
    cliente_id = db.Column(db.BigInteger, db.ForeignKey("clientes_consultoria.id", ondelete="CASCADE"), nullable=False, index=True)
    empresa_id = db.Column(db.String(64), nullable=False)
    tipo_documento = db.Column(db.String(40), nullable=False)  # RG, CPF, CNH, COMPROVANTE_ENDERECO, IRPF, CONTRATO_SOCIAL, EXTRATO, OUTRO
    nome_arquivo = db.Column(db.String(255), nullable=False)
    mime_type = db.Column(db.String(100), nullable=True)
    tamanho_bytes = db.Column(db.BigInteger, nullable=False, default=0)
    conteudo_base64 = db.Column(db.Text, nullable=True)
    enviado_por = db.Column(db.String(160), nullable=True)
    enviado_em = db.Column(db.DateTime, default=datetime.utcnow)


class ClienteSeguro(db.Model):
    __tablename__ = "cliente_seguros"

    id = db.Column(db.BigInteger, primary_key=True)
    cliente_id = db.Column(db.BigInteger, db.ForeignKey("clientes_consultoria.id", ondelete="CASCADE"), nullable=False, index=True)
    empresa_id = db.Column(db.String(64), nullable=False)
    tipo = db.Column(db.String(30), nullable=False)  # VIDA, INVALIDEZ, SAUDE, RESIDENCIAL, AUTO, EMPRESARIAL, OUTRO
    seguradora = db.Column(db.String(120), nullable=True)
    capital_segurado = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    premio_mensal = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    vigencia_inicio = db.Column(db.Date, nullable=True)
    vigencia_fim = db.Column(db.Date, nullable=True)
    beneficiarios = db.Column(db.Text, nullable=True)
    observacao = db.Column(db.Text, nullable=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class PlanoSucessao(db.Model):
    __tablename__ = "planos_sucessao"

    id = db.Column(db.BigInteger, primary_key=True)
    cliente_id = db.Column(db.BigInteger, db.ForeignKey("clientes_consultoria.id", ondelete="CASCADE"), nullable=False, index=True)
    empresa_id = db.Column(db.String(64), nullable=False)
    idade_aposentadoria_desejada = db.Column(db.Integer, nullable=True)
    renda_mensal_desejada = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    anos_aposentadoria_esperados = db.Column(db.Integer, nullable=False, default=20)
    custo_inventario_estimado = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    testamento = db.Column(db.String(30), nullable=False, default="NAO")  # NAO, EM_ANDAMENTO, FEITO
    holding_familiar = db.Column(db.String(30), nullable=False, default="NAO")  # NAO, EM_ANALISE, CONSTITUIDA
    doacao_planejada = db.Column(db.Boolean, nullable=False, default=False)
    necessidade_total = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    cobertura_total = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    gap = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    status_atendimento = db.Column(db.String(30), nullable=False, default="SEM_DADOS")  # ATENDE, PARCIAL, NAO_ATENDE, SEM_DADOS
    analise_texto = db.Column(db.Text, nullable=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
    atualizado_em = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint("cliente_id", name="uq_plano_sucessao_cliente"),)


class PlanejamentoFiscal(db.Model):
    __tablename__ = "planejamentos_fiscais"

    id = db.Column(db.BigInteger, primary_key=True)
    cliente_id = db.Column(db.BigInteger, db.ForeignKey("clientes_consultoria.id", ondelete="CASCADE"), nullable=False, index=True)
    empresa_id = db.Column(db.String(64), nullable=False)
    regime_atual = db.Column(db.String(30), nullable=False, default="NAO_INFORMADO")  # SIMPLES_NACIONAL, LUCRO_PRESUMIDO, LUCRO_REAL, MEI, NAO_INFORMADO
    receita_bruta_anual = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    folha_mensal = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    margem_lucro_pct = db.Column(db.Numeric(6, 2), nullable=False, default=Decimal("0.00"))
    aliquota_efetiva_atual = db.Column(db.Numeric(6, 2), nullable=True)
    cnae_principal = db.Column(db.String(10), nullable=True)
    segmento = db.Column(db.String(120), nullable=True)
    tipo_atividade = db.Column(db.String(20), nullable=False, default="COMERCIO")  # COMERCIO, INDUSTRIA, SERVICOS
    pat_ativo = db.Column(db.Boolean, nullable=False, default=False)
    pat_valor_mensal = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    pat_funcionarios = db.Column(db.Integer, nullable=False, default=0)
    resultado_json = db.Column(db.JSON, nullable=True)
    recomendacao = db.Column(db.Text, nullable=True)
    economia_anual_estimada = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    status = db.Column(db.String(20), nullable=False, default="RASCUNHO")  # RASCUNHO, ANALISADO
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
    atualizado_em = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint("cliente_id", name="uq_planejamento_fiscal_cliente"),)


class FiscalCnae(db.Model):
    __tablename__ = "fiscal_cnaes"

    id = db.Column(db.BigInteger, primary_key=True)
    planejamento_id = db.Column(db.BigInteger, db.ForeignKey("planejamentos_fiscais.id", ondelete="CASCADE"), nullable=False, index=True)
    cnae = db.Column(db.String(10), nullable=False)
    descricao = db.Column(db.String(200), nullable=True)
    segmento = db.Column(db.String(120), nullable=True)
    aliquota_indicativa = db.Column(db.Numeric(6, 2), nullable=True)
    acao = db.Column(db.String(20), nullable=False, default="MANTER")  # MANTER, TROCAR, ABRIR
    observacao = db.Column(db.Text, nullable=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class LeadSite(db.Model):
    __tablename__ = "leads_site"

    id = db.Column(db.BigInteger, primary_key=True)
    nome = db.Column(db.String(160), nullable=False)
    email = db.Column(db.String(160), nullable=False)
    whatsapp = db.Column(db.String(30), nullable=True)
    empresa = db.Column(db.String(160), nullable=True)
    segmento = db.Column(db.String(120), nullable=True)
    faturamento_faixa = db.Column(db.String(20), nullable=True)  # ATE_30K, 30K_100K, 100K_500K, ACIMA_500K, NAO_INFORMADO
    interesse = db.Column(db.Text, nullable=True)
    origem = db.Column(db.String(30), nullable=False, default="SITE_PUBLICO")
    status = db.Column(db.String(20), nullable=False, default="NOVO")  # NOVO, CONTATADO, CONVERTIDO, DESCARTADO
    lgpd_aceite = db.Column(db.Boolean, nullable=False, default=False)
    empresa_id = db.Column(db.String(64), nullable=True)
    convertido_cliente_id = db.Column(db.BigInteger, db.ForeignKey("clientes_consultoria.id", ondelete="SET NULL"), nullable=True)
    # Cadastro completo do site (POST /api/public/lead-completo):
    # dados pessoais, endereço, renda, cônjuge, patrimônio, investimentos,
    # bancos, cartões, metas, seguros e documentos (base64).
    # Criado por sql/supabase_lead_completo.sql. Lead simples: {}.
    dados_completos = db.Column(db.JSON, nullable=False, default=dict)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
