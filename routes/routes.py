from datetime import date
from decimal import Decimal
from flask import Blueprint, request, jsonify, g
from models.models import (
    db, Produto, Fornecedor, ContaReceber, ContaPagar,
    Armazem, EnderecoArmazem, Cliente, PedidoVenda, OportunidadeFunil,
    PlanoContas, CentroCusto, LancamentoContabil, LogIntegracao
)
from services.erp import criar_ordem_compra_erp, faturar_pedido_crm
from services.saas import login_required, empresa_required, csrf_required

api_bp = Blueprint("api_modulos", __name__)


# =============================================================================
# GERAL / INTEGRAÇÃO (SEM PDA E SEM VOM)
# =============================================================================

@api_bp.route("/api/integracao/dashboard", methods=["GET"])
@login_required
@empresa_required
def dashboard_consolidado():
    eid = g.empresa_id
    return jsonify({
        "produtos": Produto.query.filter_by(empresa_id=eid).count(),
        "clientes": Cliente.query.filter_by(empresa_id=eid).count(),
        "pedidos_venda": PedidoVenda.query.filter_by(empresa_id=eid).count(),
        "armazens": Armazem.query.filter_by(empresa_id=eid).count(),
        "lancamentos_contabeis": LancamentoContabil.query.filter_by(empresa_id=eid).count(),
    })


@api_bp.route("/api/integracao/logs", methods=["GET"])
@login_required
@empresa_required
def logs_integracao():
    logs = LogIntegracao.query.filter_by(empresa_id=g.empresa_id).order_by(LogIntegracao.id.desc()).limit(50).all()
    return jsonify([
        {"id": l.id, "origem": l.origem, "destino": l.destino, "evento": l.evento, "detalhes": l.detalhes}
        for l in logs
    ])


# =============================================================================
# ERP
# =============================================================================

@api_bp.route("/api/erp/produtos", methods=["GET", "POST"])
@login_required
@empresa_required
@csrf_required
def erp_produtos():
    eid = g.empresa_id
    if request.method == "POST":
        d = request.get_json(silent=True) or {}
        p = Produto(
            empresa_id=eid,
            sku=d["sku"],
            nome=d["nome"],
            preco_custo=Decimal(str(d.get("preco_custo", 0))),
            preco_venda=Decimal(str(d.get("preco_venda", 0))),
            estoque_atual=Decimal(str(d.get("estoque_atual", 0))),
            estoque_minimo=Decimal(str(d.get("estoque_minimo", 0))),
        )
        db.session.add(p)
        db.session.commit()
        return jsonify({"ok": True, "id": p.id}), 201

    itens = Produto.query.filter_by(empresa_id=eid).all()
    return jsonify([
        {
            "id": p.id, "sku": p.sku, "nome": p.nome,
            "preco_custo": float(p.preco_custo), "preco_venda": float(p.preco_venda),
            "estoque_atual": float(p.estoque_atual), "estoque_minimo": float(p.estoque_minimo),
        }
        for p in itens
    ])


@api_bp.route("/api/erp/fornecedores", methods=["GET", "POST"])
@login_required
@empresa_required
@csrf_required
def erp_fornecedores():
    eid = g.empresa_id
    if request.method == "POST":
        d = request.get_json(silent=True) or {}
        f = Fornecedor(
            empresa_id=eid,
            razao_social=d["razao_social"],
            cnpj=d.get("cnpj"),
            email=d.get("email"),
            aprovado=bool(d.get("aprovado", True)),
            limite_credito=Decimal(str(d.get("limite_credito", 0))),
        )
        db.session.add(f)
        db.session.commit()
        return jsonify({"ok": True, "id": f.id}), 201

    itens = Fornecedor.query.filter_by(empresa_id=eid).all()
    return jsonify([
        {"id": f.id, "razao_social": f.razao_social, "cnpj": f.cnpj, "aprovado": f.aprovado}
        for f in itens
    ])


@api_bp.route("/api/erp/ordens-compra", methods=["POST"])
@login_required
@empresa_required
@csrf_required
def erp_ordens_compra():
    d = request.get_json(silent=True) or {}
    try:
        oc = criar_ordem_compra_erp(g.empresa_id, int(d["fornecedor_id"]), float(d["valor_total"]))
        return jsonify({"ok": True, "id": oc.id}), 201
    except ValueError as e:
        return jsonify({"ok": False, "erro": str(e)}), 400


@api_bp.route("/api/erp/contas-receber", methods=["GET", "POST"])
@login_required
@empresa_required
@csrf_required
def erp_contas_receber():
    eid = g.empresa_id
    if request.method == "POST":
        d = request.get_json(silent=True) or {}
        cr = ContaReceber(
            empresa_id=eid,
            cliente_id=d.get("cliente_id"),
            descricao=d["descricao"],
            valor=Decimal(str(d["valor"])),
            data_vencimento=date.fromisoformat(d["data_vencimento"]),
            status=d.get("status", "PENDENTE"),
        )
        db.session.add(cr)
        db.session.commit()
        return jsonify({"ok": True, "id": cr.id}), 201

    itens = ContaReceber.query.filter_by(empresa_id=eid).order_by(ContaReceber.data_vencimento.asc()).all()
    return jsonify([
        {"id": c.id, "descricao": c.descricao, "valor": float(c.valor), "vencimento": c.data_vencimento.isoformat(), "status": c.status}
        for c in itens
    ])


@api_bp.route("/api/erp/contas-pagar", methods=["GET", "POST"])
@login_required
@empresa_required
@csrf_required
def erp_contas_pagar():
    eid = g.empresa_id
    if request.method == "POST":
        d = request.get_json(silent=True) or {}
        cp = ContaPagar(
            empresa_id=eid,
            fornecedor_id=d.get("fornecedor_id"),
            descricao=d["descricao"],
            valor=Decimal(str(d["valor"])),
            data_vencimento=date.fromisoformat(d["data_vencimento"]),
            status=d.get("status", "PENDENTE"),
        )
        db.session.add(cp)
        db.session.commit()
        return jsonify({"ok": True, "id": cp.id}), 201

    itens = ContaPagar.query.filter_by(empresa_id=eid).order_by(ContaPagar.data_vencimento.asc()).all()
    return jsonify([
        {"id": c.id, "descricao": c.descricao, "valor": float(c.valor), "vencimento": c.data_vencimento.isoformat(), "status": c.status}
        for c in itens
    ])


# =============================================================================
# WMS
# =============================================================================

@api_bp.route("/api/wms/relatorios/ocupacao", methods=["GET"])
@login_required
@empresa_required
def wms_ocupacao():
    enderecos = EnderecoArmazem.query.filter_by(empresa_id=g.empresa_id).all()
    cap = sum(float(e.capacidade or 0) for e in enderecos)
    ocup = sum(float(e.ocupacao_atual or 0) for e in enderecos)
    return jsonify({
        "enderecos": len(enderecos),
        "capacidade_total": cap,
        "ocupacao_total": ocup,
        "percentual_ocupacao": round((ocup / cap * 100.0), 2) if cap > 0 else 0.0,
    })


# =============================================================================
# CRM
# =============================================================================

@api_bp.route("/api/crm/clientes", methods=["GET", "POST"])
@login_required
@empresa_required
@csrf_required
def crm_clientes():
    eid = g.empresa_id
    if request.method == "POST":
        d = request.get_json(silent=True) or {}
        c = Cliente(
            empresa_id=eid,
            tipo_pessoa=d.get("tipo_pessoa", "PJ"),
            nome=d["nome"],
            documento=d.get("documento"),
            email=d.get("email"),
            limite_credito=Decimal(str(d.get("limite_credito", 0))),
        )
        db.session.add(c)
        db.session.commit()
        return jsonify({"ok": True, "id": c.id}), 201

    itens = Cliente.query.filter_by(empresa_id=eid).all()
    return jsonify([{"id": c.id, "nome": c.nome, "documento": c.documento, "score": c.score} for c in itens])


@api_bp.route("/api/crm/pedidos-venda", methods=["GET", "POST"])
@login_required
@empresa_required
@csrf_required
def crm_pedidos_venda():
    eid = g.empresa_id
    if request.method == "POST":
        d = request.get_json(silent=True) or {}
        pv = PedidoVenda(
            empresa_id=eid,
            cliente_id=int(d["cliente_id"]),
            valor_total=Decimal(str(d["valor_total"])),
            status="ABERTO",
        )
        db.session.add(pv)
        db.session.commit()
        if d.get("faturar"):
            faturar_pedido_crm(eid, pv.id)
        return jsonify({"ok": True, "id": pv.id}), 201

    itens = PedidoVenda.query.filter_by(empresa_id=eid).order_by(PedidoVenda.id.desc()).all()
    return jsonify([
        {"id": p.id, "cliente_id": p.cliente_id, "valor_total": float(p.valor_total), "status": p.status}
        for p in itens
    ])


@api_bp.route("/api/crm/funil-vendas", methods=["GET", "POST"])
@login_required
@empresa_required
@csrf_required
def crm_funil():
    eid = g.empresa_id
    if request.method == "POST":
        d = request.get_json(silent=True) or {}
        op = OportunidadeFunil(
            empresa_id=eid,
            cliente_id=d.get("cliente_id"),
            titulo=d["titulo"],
            valor_estimado=Decimal(str(d.get("valor_estimado", 0))),
            estagio=d.get("estagio", "PROSPECCAO"),
            probabilidade=int(d.get("probabilidade", 20)),
        )
        db.session.add(op)
        db.session.commit()
        return jsonify({"ok": True, "id": op.id}), 201

    itens = OportunidadeFunil.query.filter_by(empresa_id=eid).all()
    return jsonify([
        {"id": o.id, "titulo": o.titulo, "valor_estimado": float(o.valor_estimado), "estagio": o.estagio}
        for o in itens
    ])


# =============================================================================
# SAP CONTÁBIL & FISCAL
# =============================================================================

@api_bp.route("/api/sap/plano-contas", methods=["GET", "POST"])
@login_required
@empresa_required
@csrf_required
def sap_plano_contas():
    eid = g.empresa_id
    if request.method == "POST":
        d = request.get_json(silent=True) or {}
        pc = PlanoContas(
            empresa_id=eid,
            codigo=d["codigo"],
            nome=d["nome"],
            tipo=d["tipo"],
            natureza=d["natureza"],
            analitica=bool(d.get("analitica", True)),
        )
        db.session.add(pc)
        db.session.commit()
        return jsonify({"ok": True, "id": pc.id}), 201

    contas = PlanoContas.query.filter_by(empresa_id=eid).order_by(PlanoContas.codigo.asc()).all()
    return jsonify([
        {"id": c.id, "codigo": c.codigo, "nome": c.nome, "tipo": c.tipo, "natureza": c.natureza}
        for c in contas
    ])


@api_bp.route("/api/sap/lancamentos", methods=["GET", "POST"])
@login_required
@empresa_required
@csrf_required
def sap_lancamentos():
    eid = g.empresa_id
    if request.method == "POST":
        d = request.get_json(silent=True) or {}
        dt = date.fromisoformat(d.get("data_lancamento") or date.today().isoformat())
        comp = d.get("competencia") or dt.strftime("%Y-%m")
        lanc = LancamentoContabil(
            empresa_id=eid,
            data_lancamento=dt,
            competencia=comp,
            historico=d["historico"],
            origem_modulo=d.get("origem_modulo", "SAP"),
        )
        db.session.add(lanc)
        db.session.commit()
        return jsonify({"ok": True, "id": lanc.id, "competencia": comp}), 201

    lancs = LancamentoContabil.query.filter_by(empresa_id=eid).order_by(LancamentoContabil.id.desc()).all()
    return jsonify([
        {
            "id": l.id,
            "data_lancamento": l.data_lancamento.isoformat(),
            "competencia": l.competencia,
            "historico": l.historico,
            "estornado": l.estornado,
        }
        for l in lancs
    ])
