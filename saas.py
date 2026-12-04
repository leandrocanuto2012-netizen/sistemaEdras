import os
import json
import secrets
from datetime import datetime, timedelta
from functools import wraps
from flask import Blueprint, request, jsonify, session, g, make_response
from werkzeug.security import generate_password_hash, check_password_hash
from models import db, Empresa, Usuario, Plano, Assinatura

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
    """Garante usuários padrão com senha_hash válida para acesso imediato."""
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
