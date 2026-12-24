"""APIE — Análise do Perfil do Investidor Empresário (API).

GET  /api/apie/perfil   questionário + perfil atual + histórico
POST /api/apie/perfil   cliente/ADM da própria empresa responde

Cliente só o dele; administrador consulta (relatório) mas NÃO
responde em nome do cliente. Empresa espelhada resolve pelo vínculo
do banco (erp_empresa_id só para admin; cliente vem da sessão).
"""
from functools import wraps

from flask import Blueprint, current_app, jsonify, request

from routes.routes_confiabilidade import (
    ROLES_ADM, ROLES_CLIENTE, _ctx, _erro, _resolver_sujeito,
    _role, get_db)
from services import apie_perfil as apie

apie_bp = Blueprint("apie", __name__)


def login_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_fn = current_app.config.get("LOGIN_REQUIRED_API")
        if auth_fn:
            return auth_fn(fn)(*args, **kwargs)
        return fn(*args, **kwargs)
    return wrapper


def _sujeito(cur, ctx, dados=None):
    """Sujeito da APIE; admin pode apontar erp_empresa_id espelhado."""
    dados = dados or {}
    erp_id = dados.get("erp_empresa_id") or \
        request.args.get("erp_empresa_id")
    if erp_id not in (None, ""):
        if _role(ctx) not in ROLES_ADM:
            return None, _erro(
                "A empresa só acessa a própria APIE.", 403,
                "sem-permissao")
        try:
            erp_id = int(erp_id)
        except (TypeError, ValueError):
            return None, _erro("erp_empresa_id inválido.", 400)
        # Vínculo/usuário espelhado no banco dizem qual empresa
        # EDRAS é a espelhada; sem registro, perfil aguardando.
        empresa_id = None
        for tabela in ("ponte_erp_vinculos", "ponte_erp_usuarios"):
            try:
                cur.execute(
                    f"/*apie:erp-{tabela}*/ SELECT empresa_id FROM "
                    f"public.{tabela} WHERE erp_empresa_id=%s "
                    "LIMIT 1", (erp_id,))
                row = cur.fetchone()
            except Exception:
                row = None
            if row:
                empresa_id = str(dict(row)["empresa_id"])
                break
        if not empresa_id:
            return {"escopo_tipo": "EMPRESA", "escopo_id": f"erp:{erp_id}",
                    "empresa_id": None, "cliente_id": None,
                    "nome": None, "tipo_pessoa": "PJ",
                    "pode_responder": False}, None
        return {"escopo_tipo": "EMPRESA", "escopo_id": empresa_id,
                "empresa_id": empresa_id, "cliente_id": None,
                "nome": None, "tipo_pessoa": "PJ",
                "pode_responder": False}, None
    sujeito, erro = _resolver_sujeito(cur, ctx, dados)
    if erro:
        return None, erro
    sujeito = dict(sujeito)
    sujeito["pode_responder"] = bool(
        sujeito.get("pode_aceitar_termo")
        and _role(ctx) in ROLES_CLIENTE)
    return sujeito, None


@apie_bp.route("/api/apie/perfil", methods=["GET", "OPTIONS"])
@login_required_api
def consultar_apie():
    ctx = _ctx()
    if _role(ctx) not in ROLES_ADM | ROLES_CLIENTE | {"CONSULTOR"}:
        return _erro("Sem permissão para a APIE.", 403, "sem-permissao")
    try:
        with get_db() as conn, conn.cursor() as cur:
            sujeito, erro = _sujeito(cur, ctx)
            if erro:
                return erro
            perfil = apie.perfil_atual(
                cur, sujeito["escopo_tipo"], sujeito["escopo_id"])
            historico = apie.historico(
                cur, sujeito["escopo_tipo"], sujeito["escopo_id"])
            conn.commit()
        return jsonify({
            "ok": True, "nome": apie.NOME,
            "questionario": apie.questionario_publico(),
            "perfil": perfil, "historico": historico,
            "pode_responder": sujeito["pode_responder"],
            "diagnostico_completo": bool(perfil.get("vigente")),
        }), 200
    except Exception:
        current_app.logger.exception("apie: consulta falhou")
        return _erro("Não foi possível consultar a APIE agora.", 500)


@apie_bp.route("/api/apie/perfil", methods=["POST", "OPTIONS"])
@login_required_api
def responder_apie():
    ctx = _ctx()
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or not dados:
        return _erro("Responda o questionário da APIE.", 400,
                     "corpo-vazio")
    respostas, erro_validacao = apie.validar_respostas(
        dados.get("respostas") or dados)
    if erro_validacao:
        return _erro(erro_validacao, 400, "respostas-invalidas")
    try:
        with get_db() as conn, conn.cursor() as cur:
            sujeito, erro = _sujeito(cur, ctx, dados)
            if erro:
                return erro
            if not sujeito["pode_responder"]:
                return _erro(
                    "A APIE só pode ser respondida pelo próprio "
                    "cliente/ADM da empresa, na conta dele. O "
                    "administrador não responde em nome do cliente.",
                    403, "apie-so-titular")
            perfil = apie.salvar_perfil(
                cur, sujeito["escopo_tipo"], sujeito["escopo_id"],
                sujeito["empresa_id"], sujeito["cliente_id"],
                (ctx.get("email") or "").strip().lower() or None,
                respostas)
            conn.commit()
        return jsonify({
            "ok": True,
            "mensagem": ("APIE registrada: perfil "
                         + str(perfil.get("rotulo") or "")
                         + ". O diagnóstico passa a considerar o "
                           "perfil até "
                         + str(perfil.get("valido_ate") or "")[:10]
                         + "."),
            "perfil": perfil, "diagnostico_completo": True,
        }), 201
    except Exception:
        current_app.logger.exception("apie: salvar falhou")
        return _erro(
            "Não foi possível registrar a APIE agora. Nada foi "
            "registrado.", 500)


@apie_bp.route("/api/apie/ponte-erp", methods=["POST", "OPTIONS"])
def receber_apie_do_erp():
    """APIE respondida junto da autorização LGPD no ERP.

    Servidor-a-servidor com o segredo da ponte: o ADM ligou o verde,
    aceitou o LGPD e respondeu o questionário no mesmo modal; o
    resultado é calculado e gravado aqui e entra no diagnóstico.
    Sem respostas completas, nada é gravado (aguardando APIE).
    """
    import os
    segredo = os.getenv("PONTE_EDRAS_SECRET", "").strip()
    if not segredo:
        return _erro("Ponte não configurada no EDRAS.", 503)
    if (request.headers.get("X-Ponte-Secret") or "").strip() != segredo:
        return _erro("Segredo da ponte inválido ou ausente.", 401)
    dados = request.get_json(silent=True) or {}
    try:
        erp_id = int(dados.get("erp_empresa_id"))
    except (TypeError, ValueError):
        return _erro("erp_empresa_id inválido.", 400)
    matricula = str(dados.get("matricula") or "").strip()
    if erp_id <= 0 or not matricula:
        return _erro("Informe erp_empresa_id e matrícula do ADM.", 400)
    respostas, erro_validacao = apie.validar_respostas(
        dados.get("respostas"))
    if erro_validacao:
        return jsonify({
            "ok": False, "status": "aguardando_apie",
            "erro": erro_validacao}), 400
    try:
        from routes.routes_ponte_erp import (
            _provisionar_usuario_espelhado)
        with get_db() as conn, conn.cursor() as cur:
            prov = _provisionar_usuario_espelhado(
                cur, erp_id, matricula,
                nome=dados.get("nome"),
                empresa_nome=dados.get("empresa_nome"),
                segmento=dados.get("segmento"), ativo=True)
            empresa_id = prov.get("empresa_id")
            if not empresa_id:
                conn.rollback()
                return _erro(
                    "Não foi possível vincular a empresa espelhada.",
                    409)
            perfil = apie.salvar_perfil(
                cur, "EMPRESA", empresa_id, empresa_id, None,
                matricula, respostas)
            conn.commit()
        return jsonify({
            "ok": True, "perfil": perfil,
            "diagnostico_completo": True}), 201
    except Exception:
        current_app.logger.exception("apie: ponte-erp falhou")
        return _erro("Não foi possível registrar a APIE agora.", 500)
