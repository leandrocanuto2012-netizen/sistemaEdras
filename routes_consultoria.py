from datetime import datetime, date
from flask import Blueprint, request, jsonify, g
from models import db, Empresa, Assinatura
from models_consultoria import (
    Diagnostico360,
    IndicadorMensal,
    ProblemaOportunidade,
    PlanoAcao,
)
from consultoria_engine import DiagnosticoEngine
from sap_contabil_service import SapContabilService, ContabilidadeError
from saas import login_required, empresa_required, superadmin_required, csrf_required

consultoria_bp = Blueprint("consultoria", __name__)


def _parse_iso_date(valor: str):
    if not valor:
        return None
    try:
        return date.fromisoformat(valor[:10])
    except ValueError:
        return None


def _listar_competencias_intervalo(comp_inicio: str, comp_fim: str) -> list[str]:
    """Gera todas as competências YYYY-MM entre comp_inicio e comp_fim (máx. 24 meses)."""
    try:
        ano_i, mes_i = map(int, comp_inicio.split("-"))
        ano_f, mes_f = map(int, comp_fim.split("-"))
    except Exception:
        return [comp_fim]

    if (ano_i, mes_i) > (ano_f, mes_f):
        ano_i, mes_i, ano_f, mes_f = ano_f, mes_f, ano_i, mes_i

    lista = []
    ano, mes = ano_i, mes_i
    while (ano, mes) <= (ano_f, mes_f) and len(lista) < 24:
        lista.append(f"{ano:04d}-{mes:02d}")
        mes += 1
        if mes > 12:
            mes = 1
            ano += 1
    return lista or [comp_fim]


@consultoria_bp.errorhandler(ContabilidadeError)
def handle_contabilidade_error(err: ContabilidadeError):
    db.session.rollback()
    return jsonify({"ok": False, "erro": str(err)}), 400


# =============================================================================
# A. PORTAL DO CLIENTE (/api/consultoria/...)
# =============================================================================

@consultoria_bp.route("/api/consultoria/resumo-360", methods=["GET"])
@login_required
@empresa_required
def resumo_360():
    empresa_id = g.empresa_id
    hoje = date.today()

    dt_inicio = _parse_iso_date(request.args.get("data_inicio"))
    dt_fim = _parse_iso_date(request.args.get("data_fim"))
    comp_param = request.args.get("competencia")

    if dt_fim:
        competencia_ref = dt_fim.strftime("%Y-%m")
    elif comp_param:
        competencia_ref = comp_param[:7]
    else:
        competencia_ref = hoje.strftime("%Y-%m")

    comp_inicio = dt_inicio.strftime("%Y-%m") if dt_inicio else None
    comp_fim = dt_fim.strftime("%Y-%m") if dt_fim else competencia_ref

    if comp_inicio and comp_fim and comp_inicio > comp_fim:
        comp_inicio, comp_fim = comp_fim, comp_inicio
        dt_inicio, dt_fim = dt_fim, dt_inicio

    diag = Diagnostico360.query.filter_by(
        empresa_id=empresa_id, competencia=competencia_ref
    ).first()

    if not diag:
        diag = DiagnosticoEngine.consolidar_competencia(empresa_id, competencia_ref)

    # Histórico / Indicadores filtrados pelo intervalo de datas selecionado
    query_ind = IndicadorMensal.query.filter_by(empresa_id=empresa_id)
    if comp_inicio:
        query_ind = query_ind.filter(IndicadorMensal.competencia >= comp_inicio)
    if comp_fim:
        query_ind = query_ind.filter(IndicadorMensal.competencia <= comp_fim)

    historico = query_ind.order_by(IndicadorMensal.competencia.asc()).limit(24).all()

    # Diagnósticos do intervalo para consolidar achados do período
    query_diags = Diagnostico360.query.filter_by(empresa_id=empresa_id)
    if comp_inicio:
        query_diags = query_diags.filter(Diagnostico360.competencia >= comp_inicio)
    if comp_fim:
        query_diags = query_diags.filter(Diagnostico360.competencia <= comp_fim)
    diag_ids = [d.id for d in query_diags.all()] or [diag.id]

    achados = (
        ProblemaOportunidade.query.filter(
            ProblemaOportunidade.empresa_id == empresa_id,
            ProblemaOportunidade.diagnostico_id.in_(diag_ids),
        )
        .order_by(ProblemaOportunidade.id.desc())
        .all()
    )

    query_acoes = PlanoAcao.query.filter_by(empresa_id=empresa_id)
    if dt_inicio and dt_fim:
        query_acoes = query_acoes.filter(
            PlanoAcao.prazo >= dt_inicio,
            PlanoAcao.prazo <= dt_fim,
        )
    acoes = query_acoes.order_by(PlanoAcao.prazo.asc()).all()

    alterou_status = False
    for acao in acoes:
        if acao.status in ("PENDENTE", "EM_ANDAMENTO") and acao.prazo < hoje:
            acao.status = "ATRASADO"
            alterou_status = True
    if alterou_status:
        db.session.commit()

    resumo_acoes = {
        "CONCLUIDO": sum(1 for a in acoes if a.status == "CONCLUIDO"),
        "EM_ANDAMENTO": sum(1 for a in acoes if a.status == "EM_ANDAMENTO"),
        "PENDENTE": sum(1 for a in acoes if a.status == "PENDENTE"),
        "ATRASADO": sum(1 for a in acoes if a.status == "ATRASADO"),
    }

    indicadores_serializados = [
        {
            "competencia": h.competencia,
            "faturamento_bruto": float(h.faturamento_bruto or 0),
            "custos_variaveis_cmv": float(h.custos_variaveis_cmv or 0),
            "despesas_operacionais": float(h.despesas_operacionais or 0),
            "lucro_liquido": float(h.lucro_liquido or 0),
            "margem_liquida_pct": float(h.margem_liquida_pct or 0),
            "saldo_caixa_projetado_30d": float(h.saldo_caixa_projetado_30d or 0),
            "taxa_inadimplencia_pct": float(h.taxa_inadimplencia_pct or 0),
            "ticket_medio": float(h.ticket_medio or 0),
            "taxa_conversao_funil_pct": float(h.taxa_conversao_funil_pct or 0),
            "giro_estoque": float(h.giro_estoque or 0),
            "ocupacao_armazem_pct": float(h.ocupacao_armazem_pct or 0),
            "itens_ruptura_estoque": int(h.itens_ruptura_estoque or 0),
        }
        for h in historico
    ]

    return jsonify({
        "periodo": {
            "data_inicio": dt_inicio.isoformat() if dt_inicio else None,
            "data_fim": dt_fim.isoformat() if dt_fim else None,
            "competencia_inicio": comp_inicio,
            "competencia_fim": comp_fim,
        },
        "diagnostico": {
            "id": diag.id,
            "competencia": diag.competencia,
            "status": diag.status,
            "score_geral": float(diag.score_geral),
            "pilares": {
                "financeiro": float(diag.score_financeiro),
                "comercial": float(diag.score_comercial),
                "operacional": float(diag.score_operacional),
                "administrativo": float(diag.score_administrativo),
            },
            "resumo_executivo": diag.resumo_executivo,
            "parecer_consultor": diag.parecer_consultor,
        },
        "indicadores": indicadores_serializados,
        "evolucao": [
            {
                "competencia": h["competencia"],
                "faturamento": h["faturamento_bruto"],
                "lucro_liquido": h["lucro_liquido"],
                "margem_liquida_pct": h["margem_liquida_pct"],
                "inadimplencia_pct": h["taxa_inadimplencia_pct"],
            }
            for h in indicadores_serializados
        ],
        "plano_acao_resumo": resumo_acoes,
        "acoes": [
            {
                "id": a.id,
                "pilar": a.pilar,
                "titulo": a.titulo,
                "descricao_acao": a.descricao_acao,
                "responsavel_nome": a.responsavel_nome,
                "responsavel_tipo": a.responsavel_tipo,
                "prioridade": a.prioridade,
                "prazo": a.prazo.isoformat(),
                "status": a.status,
                "percentual_conclusao": a.percentual_conclusao,
                "observacoes_cliente": a.observacoes_cliente,
            }
            for a in acoes
        ],
        "achados": [
            {
                "id": x.id,
                "pilar": x.pilar,
                "tipo": x.tipo,
                "severidade": x.severidade,
                "titulo": x.titulo,
                "descricao": x.descricao,
                "impacto_financeiro_estimado": float(x.impacto_financeiro_estimado or 0),
                "status": x.status,
            }
            for x in achados
        ],
    })


@consultoria_bp.route("/api/consultoria/recalcular", methods=["POST"])
@login_required
@empresa_required
@csrf_required
def recalcular_360():
    payload = request.get_json(silent=True) or {}
    hoje = date.today()

    dt_inicio = _parse_iso_date(payload.get("data_inicio"))
    dt_fim = _parse_iso_date(payload.get("data_fim"))
    comp_fim = (
        dt_fim.strftime("%Y-%m")
        if dt_fim
        else (payload.get("competencia") or hoje.strftime("%Y-%m"))[:7]
    )
    comp_inicio = dt_inicio.strftime("%Y-%m") if dt_inicio else comp_fim

    competencias = _listar_competencias_intervalo(comp_inicio, comp_fim)
    diag = None
    for comp in competencias:
        diag = DiagnosticoEngine.consolidar_competencia(g.empresa_id, comp)

    return jsonify({
        "ok": True,
        "competencias_recalculadas": competencias,
        "competencia": diag.competencia if diag else comp_fim,
        "score_geral": float(diag.score_geral) if diag else 0.0,
    })


@consultoria_bp.route("/api/consultoria/acoes/<int:acao_id>/progresso", methods=["PATCH"])
@login_required
@empresa_required
@csrf_required
def atualizar_progresso_acao(acao_id: int):
    acao = PlanoAcao.query.filter_by(
        id=acao_id, empresa_id=g.empresa_id
    ).first_or_404()
    payload = request.get_json(silent=True) or {}

    if "status" in payload and payload["status"] in ("PENDENTE", "EM_ANDAMENTO", "CONCLUIDO"):
        acao.status = payload["status"]

    if "percentual_conclusao" in payload:
        pct = max(0, min(100, int(payload["percentual_conclusao"])))
        acao.percentual_conclusao = pct
        if pct == 100:
            acao.status = "CONCLUIDO"
            acao.concluido_em = datetime.utcnow()
        elif pct > 0 and acao.status == "PENDENTE":
            acao.status = "EM_ANDAMENTO"

    if "observacoes_cliente" in payload:
        acao.observacoes_cliente = payload["observacoes_cliente"]

    if "evidencia_url" in payload:
        acao.evidencia_url = payload["evidencia_url"]

    db.session.commit()
    return jsonify({"ok": True, "id": acao.id, "status": acao.status, "percentual_conclusao": acao.percentual_conclusao})


# =============================================================================
# B. EDRAS ADMINISTRADOR (/api/admin/consultoria/...)
# =============================================================================

@consultoria_bp.route("/api/admin/consultoria/carteira", methods=["GET"])
@login_required
@superadmin_required
def admin_carteira():
    competencia = request.args.get("competencia") or date.today().strftime("%Y-%m")
    empresas = Empresa.query.filter(Empresa.nome != "EDRAS - Dados existentes").order_by(Empresa.nome.asc()).all()

    itens = []
    for emp in empresas:
        diag = Diagnostico360.query.filter_by(empresa_id=emp.id, competencia=competencia).first()
        assinatura = Assinatura.query.filter_by(empresa_id=emp.id).order_by(Assinatura.id.desc()).first()
        acoes_abertas = PlanoAcao.query.filter(
            PlanoAcao.empresa_id == emp.id, PlanoAcao.status != "CONCLUIDO"
        ).count()
        acoes_atrasadas = PlanoAcao.query.filter_by(
            empresa_id=emp.id, status="ATRASADO"
        ).count()

        itens.append({
            "empresa_id": emp.id,
            "nome": emp.nome,
            "plano": getattr(assinatura, "plano_nome", "Start") if assinatura else "Start",
            "status_assinatura": getattr(assinatura, "status", "TRIAL") if assinatura else "TRIAL",
            "score_geral": float(diag.score_geral) if diag else None,
            "status_diagnostico": diag.status if diag else "SEM_DIAGNOSTICO",
            "acoes_abertas": acoes_abertas,
            "acoes_atrasadas": acoes_atrasadas,
        })

    return jsonify({"competencia": competencia, "clientes": itens})


@consultoria_bp.route("/api/admin/consultoria/<int:empresa_id>/consolidar", methods=["POST"])
@login_required
@superadmin_required
@csrf_required
def admin_consolidar_empresa(empresa_id: int):
    payload = request.get_json(silent=True) or {}
    competencia = payload.get("competencia") or date.today().strftime("%Y-%m")
    consultor_id = getattr(getattr(g, "user", None), "id", None)
    diag = DiagnosticoEngine.consolidar_competencia(empresa_id, competencia, consultor_id=consultor_id)
    return jsonify({"ok": True, "diagnostico_id": diag.id, "score_geral": float(diag.score_geral)})


@consultoria_bp.route("/api/admin/consultoria/<int:empresa_id>/parecer", methods=["POST"])
@login_required
@superadmin_required
@csrf_required
def admin_salvar_parecer(empresa_id: int):
    payload = request.get_json(silent=True) or {}
    competencia = payload.get("competencia") or date.today().strftime("%Y-%m")
    consultor_id = getattr(getattr(g, "user", None), "id", None)

    diag = DiagnosticoEngine.consolidar_competencia(empresa_id, competencia, consultor_id=consultor_id)
    if "resumo_executivo" in payload:
        diag.resumo_executivo = payload["resumo_executivo"]
    if "parecer_consultor" in payload:
        diag.parecer_consultor = payload["parecer_consultor"]
    if payload.get("publicar"):
        diag.status = "PUBLICADO"
        diag.publicado_em = datetime.utcnow()

    db.session.commit()
    return jsonify({"ok": True, "diagnostico_id": diag.id, "status": diag.status})


@consultoria_bp.route("/api/admin/consultoria/<int:empresa_id>/acoes", methods=["POST"])
@login_required
@superadmin_required
@csrf_required
def admin_criar_acao_plano(empresa_id: int):
    Empresa.query.get_or_404(empresa_id)
    payload = request.get_json(silent=True) or {}

    acao = PlanoAcao(
        empresa_id=empresa_id,
        diagnostico_id=payload.get("diagnostico_id"),
        achado_id=payload.get("achado_id"),
        pilar=(payload.get("pilar") or "FINANCEIRO").upper(),
        titulo=payload["titulo"],
        descricao_acao=payload.get("descricao_acao", ""),
        responsavel_nome=payload.get("responsavel_nome", "Gestor do Cliente"),
        responsavel_tipo=payload.get("responsavel_tipo", "CLIENTE"),
        prioridade=(payload.get("prioridade") or "ALTA").upper(),
        prazo=date.fromisoformat(payload["prazo"]),
        status="PENDENTE",
        percentual_conclusao=0,
    )
    db.session.add(acao)
    db.session.commit()
    return jsonify({"ok": True, "id": acao.id}), 201


# =============================================================================
# C. CONTABILIDADE COMPLETA SAP (/api/sap/consultoria/...)
# =============================================================================

@consultoria_bp.route("/api/sap/consultoria/partidas", methods=["POST"])
@login_required
@empresa_required
@csrf_required
def sap_registrar_partidas():
    payload = request.get_json(silent=True) or {}
    res = SapContabilService.registrar_lancamento_partidas_dobradas(
        empresa_id=g.empresa_id,
        lancamento_id=int(payload["lancamento_id"]),
        competencia=payload["competencia"],
        partidas=payload.get("partidas") or [],
    )
    db.session.commit()
    return jsonify({"ok": True, **res}), 201


@consultoria_bp.route("/api/sap/consultoria/estornar", methods=["POST"])
@login_required
@empresa_required
@csrf_required
def sap_estornar_lancamento():
    payload = request.get_json(silent=True) or {}
    res = SapContabilService.estornar_lancamento(
        empresa_id=g.empresa_id,
        lancamento_original_id=int(payload["lancamento_original_id"]),
        novo_lancamento_id=int(payload["novo_lancamento_id"]),
        competencia=payload["competencia"],
        motivo=payload.get("motivo", "Estorno contábil"),
    )
    db.session.commit()
    return jsonify({"ok": True, **res}), 201


@consultoria_bp.route("/api/sap/consultoria/fechar-competencia", methods=["POST"])
@login_required
@empresa_required
@csrf_required
def sap_fechar_competencia():
    payload = request.get_json(silent=True) or {}
    usuario_id = getattr(getattr(g, "user", None), "id", None)
    fech = SapContabilService.fechar_competencia(
        empresa_id=g.empresa_id,
        competencia=payload["competencia"],
        usuario_id=usuario_id,
    )
    return jsonify({"ok": True, "competencia": fech.competencia, "status": fech.status})


@consultoria_bp.route("/api/sap/consultoria/balancete/<competencia>", methods=["GET"])
@login_required
@empresa_required
def sap_balancete(competencia: str):
    linhas = SapContabilService.balancete_competencia(g.empresa_id, competencia)
    return jsonify({"competencia": competencia, "balancete": linhas})


@consultoria_bp.route("/api/sap/consultoria/dre-calculada", methods=["POST"])
@login_required
@empresa_required
@csrf_required
def sap_dre_calculada():
    payload = request.get_json(silent=True) or {}
    dre = SapContabilService.calcular_dre(
        receita_bruta=payload.get("receita_bruta", 0),
        deducoes_impostos=payload.get("deducoes_impostos", 0),
        cmv_cpv=payload.get("cmv_cpv", 0),
        despesas_operacionais=payload.get("despesas_operacionais", 0),
        resultado_financeiro=payload.get("resultado_financeiro", 0),
        irpj_csll=payload.get("irpj_csll", 0),
    )
    return jsonify({"ok": True, "dre": dre})
