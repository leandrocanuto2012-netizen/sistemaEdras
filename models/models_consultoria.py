from datetime import datetime
from decimal import Decimal
from models.models import db


class Diagnostico360(db.Model):
    __tablename__ = "diagnosticos_360"

    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey("empresas.id", ondelete="CASCADE"), nullable=False, index=True)
    consultor_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=True)
    competencia = db.Column(db.String(7), nullable=False)  # YYYY-MM
    status = db.Column(db.String(20), nullable=False, default="RASCUNHO")  # RASCUNHO, PUBLICADO, ARQUIVADO
    score_geral = db.Column(db.Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    score_financeiro = db.Column(db.Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    score_comercial = db.Column(db.Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    score_operacional = db.Column(db.Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    score_administrativo = db.Column(db.Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    resumo_executivo = db.Column(db.Text, nullable=True)
    parecer_consultor = db.Column(db.Text, nullable=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
    publicado_em = db.Column(db.DateTime, nullable=True)

    __table_args__ = (db.UniqueConstraint("empresa_id", "competencia", name="uq_diag_empresa_comp"),)


class IndicadorMensal(db.Model):
    __tablename__ = "indicadores_mensais"

    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey("empresas.id", ondelete="CASCADE"), nullable=False, index=True)
    competencia = db.Column(db.String(7), nullable=False)  # YYYY-MM
    faturamento_bruto = db.Column(db.Numeric(14, 2), default=Decimal("0.00"))
    custos_variaveis_cmv = db.Column(db.Numeric(14, 2), default=Decimal("0.00"))
    despesas_operacionais = db.Column(db.Numeric(14, 2), default=Decimal("0.00"))
    lucro_liquido = db.Column(db.Numeric(14, 2), default=Decimal("0.00"))
    margem_liquida_pct = db.Column(db.Numeric(6, 2), default=Decimal("0.00"))
    saldo_caixa_projetado_30d = db.Column(db.Numeric(14, 2), default=Decimal("0.00"))
    taxa_inadimplencia_pct = db.Column(db.Numeric(6, 2), default=Decimal("0.00"))
    ticket_medio = db.Column(db.Numeric(14, 2), default=Decimal("0.00"))
    taxa_conversao_funil_pct = db.Column(db.Numeric(6, 2), default=Decimal("0.00"))
    giro_estoque = db.Column(db.Numeric(8, 2), default=Decimal("0.00"))
    ocupacao_armazem_pct = db.Column(db.Numeric(6, 2), default=Decimal("0.00"))
    itens_ruptura_estoque = db.Column(db.Integer, default=0)
    atualizado_em = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint("empresa_id", "competencia", name="uq_ind_empresa_comp"),)


class ProblemaOportunidade(db.Model):
    __tablename__ = "problemas_oportunidades"

    id = db.Column(db.Integer, primary_key=True)
    diagnostico_id = db.Column(
        db.Integer, db.ForeignKey("diagnosticos_360.id", ondelete="CASCADE"), nullable=False, index=True
    )
    empresa_id = db.Column(db.Integer, db.ForeignKey("empresas.id", ondelete="CASCADE"), nullable=False, index=True)
    pilar = db.Column(db.String(20), nullable=False)  # FINANCEIRO, COMERCIAL, OPERACIONAL, ADMINISTRATIVO
    tipo = db.Column(db.String(20), nullable=False)  # PROBLEMA, OPORTUNIDADE
    origem = db.Column(db.String(20), nullable=False, default="AUTOMATICO")  # AUTOMATICO, CONSULTOR
    codigo_regra = db.Column(db.String(50), nullable=True)
    titulo = db.Column(db.String(160), nullable=False)
    descricao = db.Column(db.Text, nullable=False)
    impacto_financeiro_estimado = db.Column(db.Numeric(14, 2), default=Decimal("0.00"))
    severidade = db.Column(db.String(15), nullable=False, default="MEDIA")  # CRITICA, ALTA, MEDIA, BAIXA
    status = db.Column(db.String(20), nullable=False, default="ABERTO")  # ABERTO, EM_TRATAMENTO, RESOLVIDO, DESCARTADO
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class PlanoAcao(db.Model):
    __tablename__ = "planos_acao"

    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey("empresas.id", ondelete="CASCADE"), nullable=False, index=True)
    diagnostico_id = db.Column(db.Integer, db.ForeignKey("diagnosticos_360.id", ondelete="SET NULL"), nullable=True)
    achado_id = db.Column(db.Integer, db.ForeignKey("problemas_oportunidades.id", ondelete="SET NULL"), nullable=True)
    pilar = db.Column(db.String(20), nullable=False)
    titulo = db.Column(db.String(180), nullable=False)
    descricao_acao = db.Column(db.Text, nullable=True)
    responsavel_nome = db.Column(db.String(120), nullable=False)
    responsavel_tipo = db.Column(db.String(20), nullable=False, default="CLIENTE")  # CLIENTE, CONSULTOR_EDRAS
    prioridade = db.Column(db.String(15), nullable=False, default="ALTA")  # URGENTE, ALTA, MEDIA, BAIXA
    prazo = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="PENDENTE")  # PENDENTE, EM_ANDAMENTO, CONCLUIDO, ATRASADO
    percentual_conclusao = db.Column(db.Integer, nullable=False, default=0)
    evidencia_url = db.Column(db.Text, nullable=True)
    observacoes_cliente = db.Column(db.Text, nullable=True)
    concluido_em = db.Column(db.DateTime, nullable=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class PartidaContabil(db.Model):
    __tablename__ = "partidas_contabeis"

    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey("empresas.id", ondelete="CASCADE"), nullable=False, index=True)
    lancamento_id = db.Column(db.Integer, nullable=False, index=True)
    conta_id = db.Column(db.Integer, nullable=False, index=True)
    centro_custo_id = db.Column(db.Integer, nullable=True)
    natureza = db.Column(db.String(10), nullable=False)  # DEBITO, CREDITO
    valor = db.Column(db.Numeric(14, 2), nullable=False)
    historico_linha = db.Column(db.String(255), nullable=True)
    competencia = db.Column(db.String(7), nullable=False, index=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)


class FechamentoContabil(db.Model):
    __tablename__ = "fechamentos_contabeis"

    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey("empresas.id", ondelete="CASCADE"), nullable=False, index=True)
    competencia = db.Column(db.String(7), nullable=False)
    status = db.Column(db.String(15), nullable=False, default="ABERTO")  # ABERTO, FECHADO
    fechado_por_usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=True)
    fechado_em = db.Column(db.DateTime, nullable=True)

    __table_args__ = (db.UniqueConstraint("empresa_id", "competencia", name="uq_fechamento_empresa_comp"),)
