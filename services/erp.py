from decimal import Decimal
from models.models import (
    db, Produto, Fornecedor, OrdemCompra, MovimentacaoEstoque,
    ContaReceber, Cliente, PedidoVenda, LancamentoContabil, LogIntegracao
)


def registrar_log(empresa_id: int, origem: str, destino: str, evento: str, detalhes: str = ""):
    db.session.add(LogIntegracao(
        empresa_id=empresa_id, origem=origem, destino=destino, evento=evento, detalhes=detalhes
    ))


def criar_ordem_compra_erp(empresa_id: int, fornecedor_id: int, valor_total: float) -> OrdemCompra:
    forn = Fornecedor.query.filter_by(id=fornecedor_id, empresa_id=empresa_id).first_or_404()
    if not forn.aprovado:
        raise ValueError("Fornecedor não aprovado no ERP para ordens de compra.")
    if forn.limite_credito and Decimal(str(valor_total)) > forn.limite_credito:
        raise ValueError("Valor da ordem excede o limite de crédito do fornecedor.")

    oc = OrdemCompra(empresa_id=empresa_id, fornecedor_id=forn.id, valor_total=Decimal(str(valor_total)), status="ABERTA")
    db.session.add(oc)
    registrar_log(empresa_id, "ERP", "SAP", "ORDEM_COMPRA_CRIADA", f"OC #{oc.id} - R$ {valor_total}")
    db.session.commit()
    return oc


def faturar_pedido_crm(empresa_id: int, pedido_id: int) -> PedidoVenda:
    pedido = PedidoVenda.query.filter_by(id=pedido_id, empresa_id=empresa_id).first_or_404()
    if pedido.status == "FATURADO":
        return pedido

    pedido.status = "FATURADO"
    db.session.add(ContaReceber(
        empresa_id=empresa_id,
        cliente_id=pedido.cliente_id,
        descricao=f"Faturamento Pedido CRM #{pedido.id}",
        valor=pedido.valor_total,
        status="PENDENTE",
    ))
    registrar_log(empresa_id, "CRM", "ERP", "FATURAMENTO_PEDIDO", f"Pedido #{pedido.id} -> Conta a Receber")
    registrar_log(empresa_id, "CRM", "SAP", "CONTABILIZACAO_RECEITA", f"Pedido #{pedido.id} - R$ {pedido.valor_total}")
    db.session.commit()
    return pedido
