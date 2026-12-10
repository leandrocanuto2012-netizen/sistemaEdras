"""Catálogo de planos e auxiliares legados do SaaS EDRAS.

A API SaaS EM PRODUÇÃO é ``routes/routes_saas.py`` (psycopg, mesmas
tabelas e mesma sessão do ``app.py``). Este módulo mantém apenas:

- ``CATALOGO_PLANOS`` — plano único vigente (importado por
  ``routes/routes_saas.py`` e por ``scripts/init_db.py``);
- os decoradores ``login_required`` / ``empresa_required`` /
  ``superadmin_required`` / ``csrf_required`` — usados por
  ``routes/routes.py`` (módulos ERP/SAP/CRM, hoje sem registro no app).

O blueprint antigo (SQLAlchemy) e o ``seed_inicial_edras`` foram
removidos em 2026-12-10: a camada SQLAlchemy estava morta (modelos com
``id`` inteiro, incompatíveis com os ``id`` texto/UUID do Supabase, sem
``db.init_app`` e sem tabelas ``planos``/``assinaturas``), o seed criava
empresa e usuários fictícios com senha conhecida ("123456") e o webhook
não verificava a assinatura do Mercado Pago. Não reative este arquivo
como blueprint.
"""
import secrets
from flask import jsonify, request, g, session
from models.models import Usuario

# Planos vigentes (decisão LEANDRO1, 2026-12-10):
# - EDRAS360: 6 meses grátis; depois R$ 9,90/mês por empresa, via Pix Automático.
# - ANTECIPADO: compra antecipada — R$ 30,00 uma única vez, 12 meses
#   isento de mensalidade (mais barato que 12 x R$ 9,90 = R$ 118,80).
#   Válido SOMENTE para os 100 primeiros assinantes.
# "valor" é mantido por compatibilidade com scripts/init_db.py.
CATALOGO_PLANOS = {
    "EDRAS360": {
        "nome": "EDRAS 360°",
        "descricao": (
            "Relatório 360° completo: crédito, BACEN/SCR, e-CAC fiscal, "
            "Open Finance, sucessão patrimonial e planejamento fiscal."
        ),
        "valor": 9.90,
        "valor_mensal": 9.90,
        "trial_dias": 180,
        "trial_meses": 6,
        "modulos": [
            "DASHBOARD",
            "CONSULTORIA_360",
            "SUCESSAO",
            "PLANEJAMENTO_FISCAL",
            "ERP",
        ],
        "pix_automatico": True,
    },
    "ANTECIPADO": {
        "nome": "Compra Antecipada — 12 meses",
        "descricao": (
            "Pague R$ 30,00 uma única vez, antecipado, e use o EDRAS 360° "
            "por 12 meses sem mensalidade. Válido somente para os 100 "
            "primeiros assinantes."
        ),
        "valor": 30.00,
        "valor_unico": 30.00,
        "valor_mensal": 0,
        "meses_isento": 12,
        "limite_vagas": 100,
        "modulos": [
            "DASHBOARD",
            "CONSULTORIA_360",
            "SUCESSAO",
            "PLANEJAMENTO_FISCAL",
            "ERP",
        ],
        "pix_automatico": False,
        "pagamento": "pix_unico",
    },
}

# Atalhos dos planos vigentes (evitam espalhar números mágicos no código).
PLANO_CODIGO = "EDRAS360"
PLANO_VALOR_MENSAL = 9.90
PLANO_TRIAL_DIAS = 180
PLANO_ANTECIPADO_CODIGO = "ANTECIPADO"
PLANO_ANTECIPADO_VALOR = 30.00
PLANO_ANTECIPADO_MESES = 12
PLANO_ANTECIPADO_VAGAS = 100
# Prazo de tolerância para pagar os R$ 30 após o cadastro antecipado.
PLANO_ANTECIPADO_GRACA_DIAS = 7


def carregar_contexto_sessao():
    """Legado (módulos ERP/SAP/CRM): carrega g.user/g.empresa_id da sessão."""
    g.user = None
    g.empresa_id = session.get("empresa_id")
    uid = session.get("user_id")
    if uid:
        g.user = Usuario.query.get(uid)
        if g.user and not g.empresa_id and g.user.empresa_id:
            g.empresa_id = g.user.empresa_id


def login_required(fn):
    from functools import wraps

    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not getattr(g, "user", None):
            return jsonify({"ok": False, "erro": "Autenticação obrigatória."}), 401
        return fn(*args, **kwargs)

    return wrapper


def empresa_required(fn):
    from functools import wraps

    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not getattr(g, "empresa_id", None):
            return jsonify({"ok": False, "erro": "Nenhuma empresa selecionada na sessão."}), 403
        return fn(*args, **kwargs)

    return wrapper


def superadmin_required(fn):
    from functools import wraps

    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = getattr(g, "user", None)
        if not user or user.perfil not in ("SUPERADMIN", "CONSULTOR"):
            return jsonify({"ok": False, "erro": "Acesso restrito à equipe EDRAS."}), 403
        return fn(*args, **kwargs)

    return wrapper


def csrf_required(fn):
    from functools import wraps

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
