import os
import json
import secrets
from datetime import datetime, date, timedelta
from functools import wraps
from flask import Blueprint, request, jsonify, session, g, make_response
from werkzeug.security import generate_password_hash, check_password_hash
from models.models import db, Empresa, Usuario, Plano, Assinatura
from models.models_consultoria import IndicadorMensal, Diagnostico360, PlanoAcao

saas_bp = Blueprint("saas", __name__)

# Catálogo comercial limpo — SEM PDA e SEM VOM
CATALOGO_PLANOS = {
    "START": {
        "nome": "Start",
        "valor": 149.00,
        "modulos": ["DASHBOARD", "CONSULTORIA_360", "ERP"],
    },
    "BUSINESS": {
        "nome": "Business",
        "valor": 349.00,
        "modulos": ["DASHBOARD", "CONSULTORIA_360", "ERP", "CRM", "WMS"],
    },
    "PROFESSIONAL": {
        "nome": "Professional",
        "valor": 699.00,
        "modulos": ["DASHBOARD", "CONSULTORIA_360", "ERP", "CRM", "WMS", "SAP"],
    },
    "ENTERPRISE": {
        "nome": "Enterprise",
        "valor": 1290.00,
        "modulos": ["DASHBOARD", "CONSULTORIA_360", "ERP", "CRM", "WMS", "SAP"],
    },
}


def seed_inicial_edras():
    """Garante usuários padrão e dados fictícios 360° se o banco estiver vazio/zerado."""
    try:
        emp = Empresa.query.filter_by(cnpj="45.123.890/0001-12").first()
        if not emp:
            emp = Empresa(
                nome="Casa de Assados & Mercearia Parque da Fonte Ltda",
                cnpj="45.123.890/0001-12",
                segmento="Varejo Alimentício / Food Service",
            )
            db.session.add(emp)
            db.session.flush()

            db.session.add(
                Assinatura(
                    empresa_id=emp.id,
                    plano_nome="Enterprise",
                    status="ATIVA",
                    trial_ate=datetime.utcnow() + timedelta(days=365),
                )
            )

        if not Usuario.query.filter_by(email="consultoria@edras.com.br").first():
            db.session.add(
                Usuario(
                    empresa_id=emp.id,
                    nome="Leandro Canuto (Consultor EDRAS)",
                    email="consultoria@edras.com.br",
                    senha_hash=generate_password_hash("123456"),
                    perfil="CONSULTOR",
                    ativo=True,
                )
            )

        if not Usuario.query.filter_by(email="financeiro@assadossjp.com.br").first():
            db.session.add(
                Usuario(
                    empresa_id=emp.id,
                    nome="Marcos Andrade",
                    email="financeiro@assadossjp.com.br",
                    senha_hash=generate_password_hash("123456"),
                    perfil="ADMIN_CLIENTE",
                    ativo=True,
                )
            )

        db.session.flush()

        # Popula indicadores fictícios (2026-09 a 2026-12) para qualquer empresa sem faturamento lançado
        meses_seed = [
            ("2026-09", 142000.00, 68160.00, 51120.00, 22720.00, 16.00, 48500.00, 2.40, 84.50, 34.00, 6.20, 72.00, 3),
            ("2026-10", 156500.00, 73555.00, 54775.00, 28170.00, 18.00, 56200.00, 2.10, 88.00, 36.50, 6.80, 75.00, 2),
            ("2026-11", 168000.00, 77280.00, 59640.00, 31080.00, 18.50, 64900.00, 1.80, 92.30, 38.20, 7.10, 78.50, 1),
            ("2026-12", 184500.00, 83025.00, 64575.00, 36900.00, 20.00, 78400.00, 1.50, 96.80, 41.00, 7.60, 81.00, 0),
        ]

        for empresa_obj in Empresa.query.all():
            for comp, fat, cmv, desp, lucro, margem, caixa, inad, ticket, conv, giro, ocup, rupt in meses_seed:
                ind = IndicadorMensal.query.filter_by(empresa_id=empresa_obj.id, competencia=comp).first()
                if not ind or float(ind.faturamento_bruto or 0) == 0:
                    if not ind:
                        ind = IndicadorMensal(empresa_id=empresa_obj.id, competencia=comp)
                        db.session.add(ind)
                    ind.faturamento_bruto = fat
                    ind.custos_variaveis_cmv = cmv
                    ind.despesas_operacionais = desp
                    ind.lucro_liquido = lucro
                    ind.margem_liquida_pct = margem
                    ind.saldo_caixa_projetado_30d = caixa
                    ind.taxa_inadimplencia_pct = inad
                    ind.ticket_medio = ticket
                    ind.taxa_conversao_funil_pct = conv
                    ind.giro_estoque = giro
                    ind.ocupacao_armazem_pct = ocup
                    ind.itens_ruptura_estoque = rupt

            if PlanoAcao.query.filter_by(empresa_id=empresa_obj.id).count() == 0:
                db.session.add_all([
                    PlanoAcao(
                        empresa_id=empresa_obj.id, pilar="COMERCIAL",
                        titulo="Ativar Cardápio Digital de Kits Festivos no WhatsApp",
                        descricao_acao="Publicar combos família com reserva antecipada e sinal via PIX.",
                        responsavel_nome="Marcos Andrade", responsavel_tipo="CLIENTE",
                        prioridade="ALTA", prazo=date(2026, 12, 18), status="EM_ANDAMENTO", percentual_conclusao=70
                    ),
                    PlanoAcao(
                        empresa_id=empresa_obj.id, pilar="OPERACIONAL",
                        titulo="Reorganizar Endereçamento da Câmara Fria (Curva ABC)",
                        descricao_acao="Separar itens de alto giro diário na prateleira frontal.",
                        responsavel_nome="Marcos Andrade", responsavel_tipo="CLIENTE",
                        prioridade="MEDIA", prazo=date(2026, 12, 12), status="CONCLUIDO", percentual_conclusao=100
                    ),
                    PlanoAcao(
                        empresa_id=empresa_obj.id, pilar="FINANCEIRO",
                        titulo="Fechamento Contábil e Apuração Q4",
                        descricao_acao="Conciliar extratos bancários e validar balancete de verificação.",
                        responsavel_nome="Leandro Canuto", responsavel_tipo="CONSULTOR",
                        prioridade="ALTA", prazo=date(2026, 12, 28), status="PENDENTE", percentual_conclusao=25
                    ),
                    PlanoAcao(
                        empresa_id=empresa_obj.id, pilar="ADMINISTRATIVO",
                        titulo="Revisão de Contratos de Fornecedores de Embalagens",
                        descricao_acao="Negociar tabela fixa trimestral com desconto de 6%.",
                        responsavel_nome="Marcos Andrade", responsavel_tipo="CLIENTE",
                        prioridade="BAIXA", prazo=date(2026, 12, 1), status="ATRASADO", percentual_conclusao=40
                    ),
                ])

        db.session.commit()
    except Exception:
        db.session.rollback()


def carregar_contexto_sessao():
    g.user = None
    g.empresa_id = session.get("empresa_id")
    uid = session.get("user_id")
    if uid:
        g.user = Usuario.query.get(uid)
        if g.user and not g.empresa_id and g.user.empresa_id:
            g.empresa_id = g.user.empresa_id


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not getattr(g, "user", None):
            return jsonify({"ok": False, "erro": "Autenticação obrigatória."}), 401
        return fn(*args, **kwargs)
    return wrapper


def empresa_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not getattr(g, "empresa_id", None):
            return jsonify({"ok": False, "erro": "Nenhuma empresa selecionada na sessão."}), 403
        return fn(*args, **kwargs)
    return wrapper


def superadmin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = getattr(g, "user", None)
        if not user or user.perfil not in ("SUPERADMIN", "CONSULTOR"):
            return jsonify({"ok": False, "erro": "Acesso restrito à equipe EDRAS."}), 403
        return fn(*args, **kwargs)
    return wrapper


def csrf_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            cookie_tok = request.cookies.get("csrf_token")
            header_tok = request.headers.get("X-CSRF-Token")
            if not cookie_tok or not header_tok or cookie_tok != header_tok:
                return jsonify({"ok": False, "erro": "Token CSRF inválido ou ausente."}), 403
        return fn(*args, **kwargs)
    return wrapper


def _anexar_csrf(resp):
    tok = request.cookies.get("csrf_token") or secrets.token_urlsafe(24)
    resp.set_cookie("csrf_token", tok, httponly=False, samesite="Lax")
    return resp


@saas_bp.route("/api/saas/registro", methods=["POST"])
def registrar_empresa():
    data = request.get_json(silent=True) or {}
    nome_empresa = (data.get("nome_empresa") or "").strip()
    nome_usuario = (data.get("nome_usuario") or "").strip()
    email = (data.get("email") or "").strip().lower()
    senha = data.get("senha") or ""

    if not nome_empresa or not nome_usuario or not email or len(senha) < 6:
        return jsonify({"ok": False, "erro": "Preencha empresa, nome, e-mail e senha (mínimo 6 caracteres)."}), 400

    if Usuario.query.filter_by(email=email).first():
        return jsonify({"ok": False, "erro": "E-mail já cadastrado."}), 409

    emp = Empresa(
        nome=nome_empresa,
        cnpj=data.get("cnpj"),
        segmento=data.get("segmento"),
    )
    db.session.add(emp)
    db.session.flush()

    usr = Usuario(
        empresa_id=emp.id,
        nome=nome_usuario,
        email=email,
        senha_hash=generate_password_hash(senha),
        perfil="ADMIN_CLIENTE",
    )
    db.session.add(usr)

    assinatura = Assinatura(
        empresa_id=emp.id,
        plano_nome="Start",
        status="TRIAL",
        trial_ate=datetime.utcnow() + timedelta(days=14),
    )
    db.session.add(assinatura)
    db.session.commit()

    session["user_id"] = usr.id
    session["empresa_id"] = emp.id
    resp = make_response(jsonify({"ok": True, "empresa_id": emp.id, "redirect": "/app"}))
    return _anexar_csrf(resp)


@saas_bp.route("/api/saas/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    senha = data.get("senha") or ""

    usr = Usuario.query.filter_by(email=email, ativo=True).first()
    if not usr or not check_password_hash(usr.senha_hash, senha):
        return jsonify({"ok": False, "erro": "Credenciais inválidas."}), 401

    session["user_id"] = usr.id
    session["empresa_id"] = usr.empresa_id
    destino = "/admin" if usr.perfil in ("SUPERADMIN", "CONSULTOR") else "/app"
    resp = make_response(jsonify({"ok": True, "perfil": usr.perfil, "redirect": destino}))
    return _anexar_csrf(resp)


@saas_bp.route("/api/saas/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})


@saas_bp.route("/api/saas/sessao", methods=["GET"])
def status_sessao():
    if not getattr(g, "user", None):
        return jsonify({"autenticado": False})
    resp = make_response(jsonify({
        "autenticado": True,
        "usuario": {"id": g.user.id, "nome": g.user.nome, "email": g.user.email, "perfil": g.user.perfil},
        "empresa_id": g.empresa_id,
    }))
    return _anexar_csrf(resp)


@saas_bp.route("/api/saas/planos", methods=["GET"])
def listar_planos():
    return jsonify({"planos": CATALOGO_PLANOS})


@saas_bp.route("/api/saas/mercadopago/webhook", methods=["POST"])
def mercadopago_webhook():
    payload = request.get_json(silent=True) or {}
    external_ref = str(payload.get("external_reference") or "")
    status_mp = (payload.get("status") or "").lower()

    if external_ref.isdigit():
        assinatura = Assinatura.query.filter_by(empresa_id=int(external_ref)).order_by(Assinatura.id.desc()).first()
        if assinatura:
            if status_mp in ("approved", "authorized"):
                assinatura.status = "ATIVA"
            elif status_mp in ("cancelled", "paused"):
                assinatura.status = "CANCELADA"
            elif status_mp in ("rejected", "pending"):
                assinatura.status = "INADIMPLENTE"
            if payload.get("id"):
                assinatura.mp_payment_id = str(payload["id"])
            db.session.commit()

    return jsonify({"received": True}), 200
