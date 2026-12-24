"""Confiabilidade do relatório 360° — termo, fila e relatório.

Rotas:
  GET  /api/confiabilidade/status     nível efetivo x calculado + itens
  POST /api/confiabilidade/elevacao   titular aceita/recusa o termo LGPD
                                      da elevação (só a própria conta)
  GET  /api/confiabilidade/relatorio  seções reais + última página de
                                      confiabilidade (+ anexos no Ouro)
  GET  /api/admin/confiabilidade/fila fila de validação (ADM/master)
  POST /api/admin/confiabilidade/elevacoes/<id>/decisao
                                      aprovar/recusar (ADM/master)

ADM inspecionando vê status/relatório em somente leitura e valida na
fila, mas NÃO aceita o termo em nome do cliente. CONSULTOR não valida.
"""
import os
from functools import wraps

import psycopg
from flask import Blueprint, current_app, jsonify, request
from psycopg.rows import dict_row

from services import confiabilidade_relatorio as conf

confiabilidade_bp = Blueprint("confiabilidade", __name__)

ROLES_ADM = {"ADMIN", "SUPERADMIN"}
ROLES_CLIENTE = {"ADMIN_CLIENTE", "CLIENTE"}


def get_db():
    db_url = os.getenv("DATABASE_URL", "")
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    if not db_url:
        raise RuntimeError("DATABASE_URL não configurada.")
    return psycopg.connect(db_url, row_factory=dict_row)


def login_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_fn = current_app.config.get("LOGIN_REQUIRED_API")
        if auth_fn:
            return auth_fn(fn)(*args, **kwargs)
        return fn(*args, **kwargs)
    return wrapper


def _ctx():
    return getattr(request, "usuario_ctx", None) or {}


def _role(ctx):
    return (ctx.get("role") or "").upper()


def _erro(msg, status=400, codigo=None):
    corpo = {"erro": msg}
    if codigo:
        corpo["erro_codigo"] = codigo
    return jsonify(corpo), status


def _empresa(cur, empresa_id):
    if not conf._tabela_existe(cur, "empresas"):
        return None
    cur.execute(
        "/*conf:empresa*/ SELECT * FROM public.empresas "
        "WHERE id::text=%s LIMIT 1", (str(empresa_id),))
    row = cur.fetchone()
    return dict(row) if row else None


def _cliente(cur, cliente_id):
    if not conf._tabela_existe(cur, "clientes_consultoria"):
        return None
    cur.execute(
        "/*conf:cliente*/ SELECT * FROM public.clientes_consultoria "
        "WHERE id=%s LIMIT 1", (cliente_id,))
    row = cur.fetchone()
    return dict(row) if row else None


def _cliente_eh_do_usuario(cliente, ctx):
    if not cliente:
        return False
    usuario_id = str(ctx.get("usuario_id") or "")
    if usuario_id and str(cliente.get("usuario_id") or "") == usuario_id:
        return True
    email_ctx = (ctx.get("email") or "").strip().lower()
    email_cli = (cliente.get("email") or "").strip().lower()
    return bool(email_ctx and email_cli and email_ctx == email_cli)


def _resolver_sujeito(cur, ctx, dados=None):
    """(sujeito, erro) — sujeito: escopo, ids, nome, tipo, documento,
    pode_aceitar_termo. Cliente nunca alcança outra empresa/pessoa."""
    dados = dados or {}
    role = _role(ctx)
    cliente_id = dados.get("cliente_id") or request.args.get("cliente_id")
    empresa_id = dados.get("empresa_id") or request.args.get("empresa_id")
    try:
        cliente_id = int(cliente_id) if cliente_id not in (None, "") else None
    except (TypeError, ValueError):
        return None, _erro("cliente_id inválido.", 400, "cliente-invalido")
    empresa_id = str(empresa_id).strip() if empresa_id else None

    if cliente_id is not None:
        cliente = _cliente(cur, cliente_id)
        if not cliente:
            return None, _erro("Cliente não encontrado.", 404,
                               "cliente-nao-encontrado")
        proprio = _cliente_eh_do_usuario(cliente, ctx)
        if role in ROLES_ADM:
            pode_aceitar = False
        elif role in ROLES_CLIENTE and proprio:
            pode_aceitar = True
        else:
            return None, _erro(
                "Sem permissão para este cliente.", 403, "sem-permissao")
        return {
            "escopo_tipo": "CLIENTE",
            "escopo_id": str(cliente_id),
            "empresa_id": cliente.get("empresa_id"),
            "cliente_id": cliente_id,
            "nome": cliente.get("nome"),
            "tipo_pessoa": cliente.get("tipo_pessoa") or "PF",
            "documento": cliente.get("documento"),
            "pode_aceitar_termo": pode_aceitar,
        }, None

    if role in ROLES_ADM:
        empresa_id = empresa_id or str(ctx.get("empresa_id") or "")
        pode_aceitar = False
    elif role in ROLES_CLIENTE:
        propria = str(ctx.get("empresa_id") or "")
        if empresa_id and empresa_id != propria:
            return None, _erro(
                "A empresa só acessa a própria confiabilidade.", 403,
                "sem-permissao")
        empresa_id = propria
        pode_aceitar = True
    else:
        return None, _erro(
            "Sem permissão para a confiabilidade do relatório.", 403,
            "sem-permissao")
    if not empresa_id:
        return None, _erro("Sessão sem empresa vinculada.", 400,
                           "sem-empresa")
    empresa = _empresa(cur, empresa_id)
    if not empresa:
        return None, _erro("Empresa não encontrada.", 404,
                           "empresa-nao-encontrada")
    documento = empresa.get("cnpj") or empresa.get("documento_responsavel")
    return {
        "escopo_tipo": "EMPRESA",
        "escopo_id": str(empresa_id),
        "empresa_id": str(empresa_id),
        "cliente_id": None,
        "nome": empresa.get("nome") or empresa.get("razao_social"),
        "tipo_pessoa": "PJ" if empresa.get("cnpj") else "PF",
        "documento": documento,
        "pode_aceitar_termo": pode_aceitar,
    }, None


def _status(cur, sujeito):
    return conf.status_confiabilidade(
        cur, sujeito["escopo_tipo"], sujeito["escopo_id"],
        empresa_id=sujeito["empresa_id"],
        cliente_id=sujeito["cliente_id"])


@confiabilidade_bp.route("/api/confiabilidade/status",
                         methods=["GET", "OPTIONS"])
@login_required_api
def status_confiabilidade():
    ctx = _ctx()
    try:
        with get_db() as conn, conn.cursor() as cur:
            sujeito, erro = _resolver_sujeito(cur, ctx)
            if erro:
                return erro
            status = _status(cur, sujeito)
            conn.commit()
        corpo = conf.status_publico(status)
        corpo["sujeito"] = {
            "nome": sujeito["nome"],
            "tipo_pessoa": sujeito["tipo_pessoa"],
            "documento_mascarado": conf.mascarar_documento(
                sujeito["documento"]),
            "pode_aceitar_termo": sujeito["pode_aceitar_termo"],
        }
        return jsonify({"ok": True, **corpo}), 200
    except Exception:
        current_app.logger.exception("confiabilidade: status falhou")
        return _erro("Não foi possível consultar a confiabilidade agora.",
                     500)


@confiabilidade_bp.route("/api/confiabilidade/elevacao",
                         methods=["POST", "OPTIONS"])
@login_required_api
def solicitar_elevacao():
    ctx = _ctx()
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or not dados:
        return _erro("Informe o aceite do termo LGPD da elevação.", 400,
                     "corpo-vazio")
    aceite = dados.get("aceite_termo")
    if not isinstance(aceite, bool):
        return _erro("Informe aceite_termo (true/false).", 400,
                     "aceite-invalido")
    if aceite and dados.get("termo_versao") not in (None, conf.TERMO_VERSAO):
        return _erro(
            "Versão do termo desatualizada. Recarregue a página e leia "
            "o termo vigente antes de aceitar.", 409, "termo-desatualizado")
    try:
        with get_db() as conn, conn.cursor() as cur:
            sujeito, erro = _resolver_sujeito(cur, ctx, dados)
            if erro:
                return erro
            if not sujeito["pode_aceitar_termo"]:
                return _erro(
                    "O termo LGPD da elevação só pode ser aceito pelo "
                    "próprio titular/empresa, na conta dele. O "
                    "administrador não aceita em nome do cliente.",
                    403, "termo-so-titular")
            status = _status(cur, sujeito)
            if status["pendente"]:
                return jsonify({
                    "ok": True,
                    "mensagem": "Já existe elevação aguardando validação "
                                "do administrador.",
                    "elevacao": status["pendente"],
                    "nivel_efetivo": status["nivel_efetivo"],
                }), 200
            if conf.ORDEM[status["nivel_calculado"]] <= \
                    conf.ORDEM[status["nivel_efetivo"]]:
                return _erro(
                    "As fontes atuais não elevam o nível de "
                    f"confiabilidade (calculado "
                    f"{status['rotulo_calculado']}, efetivo "
                    f"{status['rotulo']}). Nada foi registrado.",
                    409, "sem-elevacao")
            elevacao = conf.criar_elevacao(
                cur, sujeito["escopo_tipo"], sujeito["escopo_id"],
                sujeito["empresa_id"], sujeito["cliente_id"],
                sujeito["nome"], sujeito["tipo_pessoa"],
                sujeito["documento"], status,
                (ctx.get("email") or "").strip().lower(), aceite)
            conn.commit()
    except Exception:
        current_app.logger.exception("confiabilidade: elevação falhou")
        return _erro(
            "Não foi possível registrar a elevação agora. Nada foi "
            "registrado.", 500)

    if not aceite:
        return jsonify({
            "ok": True,
            "mensagem": "Termo recusado: o nível de confiabilidade não "
                        "foi elevado e o nível anterior foi mantido.",
            "elevacao": elevacao,
            "nivel_efetivo": elevacao["nivel_atual"],
        }), 200

    # Aviso ao administrador: fila/console sempre; e-mail/WhatsApp só
    # para quem optou e com canal configurado (nunca finge envio).
    aviso = {"console": "AGUARDANDO_VALIDACAO", "canais": []}
    try:
        from services.notificacoes import (
            notificar_admins_confiabilidade)
        aviso["canais"] = notificar_admins_confiabilidade(
            elevacao["id"], sujeito["nome"], elevacao["nivel_atual"],
            elevacao["nivel_pretendido"])
        if not aviso["canais"]:
            aviso["motivo"] = (
                "Nenhum canal externo acionado (sem opt-in do "
                "administrador ou canal não configurado); o aviso está "
                "na fila do Console ADM.")
    except Exception:
        aviso["motivo"] = ("Aviso externo não acionado; a elevação está "
                           "na fila do Console ADM.")
    try:
        with get_db() as conn, conn.cursor() as cur:
            conf.registrar_aviso(cur, elevacao["id"], aviso)
            conn.commit()
    except Exception:
        pass
    elevacao["aviso"] = aviso
    return jsonify({
        "ok": True,
        "mensagem": "Termo aceito e elevação enviada para validação do "
                    "administrador. O nível só muda depois do OK dele.",
        "elevacao": elevacao,
        "nivel_efetivo": elevacao["nivel_atual"],
    }), 201


@confiabilidade_bp.route("/api/confiabilidade/relatorio",
                         methods=["GET", "OPTIONS"])
@login_required_api
def relatorio_confiabilidade():
    ctx = _ctx()
    quer_anexos = (request.args.get("anexos") or "").strip().lower() in (
        "1", "true", "sim")
    try:
        with get_db() as conn, conn.cursor() as cur:
            sujeito, erro = _resolver_sujeito(cur, ctx)
            if erro:
                return erro
            status = _status(cur, sujeito)
            from services import apie_perfil as apie
            perfil_apie = apie.perfil_atual(
                cur, sujeito["escopo_tipo"], sujeito["escopo_id"])
            # Cópias dos documentos só no Ouro EFETIVO (validado),
            # para o próprio titular/empresa ou o ADM. Terceiro não
            # tem rota aqui: recebe o relatório emitido pelo titular
            # dentro do termo.
            incluir = bool(quer_anexos and
                           status["nivel_efetivo"] == "OURO")
            relatorio = conf.montar_relatorio(
                status,
                {
                    "nome": sujeito["nome"],
                    "tipo_pessoa": sujeito["tipo_pessoa"],
                    "documento_mascarado": conf.mascarar_documento(
                        sujeito["documento"]),
                    "escopo_tipo": sujeito["escopo_tipo"],
                    "escopo_id": sujeito["escopo_id"],
                    "pode_aceitar_termo": sujeito["pode_aceitar_termo"],
                },
                incluir_anexos=incluir, apie=perfil_apie)
            relatorio["anexos_solicitados"] = quer_anexos
            if quer_anexos and not incluir:
                relatorio["anexos_motivo"] = (
                    "Cópias dos documentos só entram no relatório Ouro "
                    "validado pelo administrador.")
            # Protocolo persistido: mesmo conteudo, mesmo numero na
            # reimpressao. QR so com a URL de verificacao + numero.
            from services import relatorio_protocolo as protocolo
            emitido = protocolo.emitir_protocolo(
                cur,
                {"escopo_tipo": sujeito["escopo_tipo"],
                 "escopo_id": sujeito["escopo_id"],
                 "relatorio": relatorio},
                escopo_tipo=sujeito["escopo_tipo"],
                escopo_id=sujeito["escopo_id"],
                empresa_id=sujeito["empresa_id"],
                empresa_nome=sujeito["nome"],
                nivel_confianca=status["nivel_efetivo"],
                fonte="edras_360")
            conn.commit()
        relatorio["numero_relatorio"] = emitido["numero_relatorio"]
        relatorio["emitido_em"] = emitido["emitido_em"]
        relatorio["url_verificacao"] = protocolo.url_verificacao(
            emitido["numero_relatorio"],
            base=request.host_url.rstrip("/"))
        relatorio["qr_code"] = protocolo.qr_data_uri(
            relatorio["url_verificacao"])
        return jsonify({"ok": True, **relatorio}), 200
    except Exception:
        current_app.logger.exception("confiabilidade: relatório falhou")
        return _erro("Não foi possível montar o relatório agora.", 500)




@confiabilidade_bp.route("/api/verificar-relatorio/<numero>",
                         methods=["GET", "OPTIONS"])
def verificar_relatorio_api(numero):
    """Verificacao publica do protocolo: so numero, empresa
    mascarada, data e nivel. Nao abre relatorio de ninguem."""
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    from services import relatorio_protocolo as protocolo
    try:
        with get_db() as conn, conn.cursor() as cur:
            dados = protocolo.buscar_verificacao(cur, numero)
            conn.commit()
    except Exception:
        current_app.logger.exception("verificar relatorio falhou")
        return _erro("Não foi possível verificar agora.", 500)
    if not dados:
        return jsonify({"ok": True, "autentico": False,
                        "mensagem": "Número não localizado nos "
                                    "relatórios emitidos pelo "
                                    "EDRAS 360°."}), 200
    return jsonify({"ok": True, **dados}), 200


@confiabilidade_bp.route("/verificar-relatorio/<numero>",
                         methods=["GET"])
def verificar_relatorio_pagina(numero):
    """Pagina do QR impresso: confirma autenticidade sem expor
    dado do cliente nem abrir o relatorio sem login/termo."""
    from html import escape

    from services import relatorio_protocolo as protocolo
    dados = None
    try:
        with get_db() as conn, conn.cursor() as cur:
            dados = protocolo.buscar_verificacao(cur, numero)
            conn.commit()
    except Exception:
        current_app.logger.exception("verificar relatorio falhou")
    if dados:
        emitido = str(dados.get("emitido_em") or "")[:19] \
            .replace("T", " ")
        corpo = (
            "<p style='font-size:20px'><strong>Relatório "
            "autêntico</strong></p>"
            f"<p><strong>Número:</strong> "
            f"{escape(dados['numero_relatorio'])}</p>"
            f"<p><strong>Empresa:</strong> "
            f"{escape(dados['empresa_mascarada'])}</p>"
            f"<p><strong>Nível de confiança:</strong> "
            f"{escape(dados.get('nivel_rotulo') or 'não informado')}"
            "</p>"
            f"<p><strong>Emitido em:</strong> {escape(emitido)}</p>"
            "<p>Esta verificação confirma só a emissão. O conteúdo "
            "do relatório não é exibido aqui: ele só é acessado "
            "pelo titular/empresa ou por terceiro dentro do termo "
            "LGPD autorizado.</p>")
    else:
        corpo = (
            "<p style='font-size:20px'><strong>Número não "
            "localizado</strong></p>"
            "<p>Este número não consta nos relatórios emitidos "
            "pelo EDRAS 360°. Confira o número impresso e tente "
            "de novo.</p>")
    html = (
        "<!DOCTYPE html><html lang='pt-BR'><head><meta charset="
        "'utf-8'><meta name='viewport' content='width=device-width,"
        " initial-scale=1'><title>Verificação de relatório — "
        "EDRAS 360°</title></head>"
        "<body style='font-family:Arial,sans-serif;background:"
        "#0b1220;color:#e8edf5;margin:0;padding:24px'>"
        "<main style='max-width:560px;margin:40px auto;background:"
        "#ffffff;color:#1a2433;border:2px solid #c7a66a;"
        "border-radius:14px;padding:26px;line-height:1.65'>"
        "<p style='margin:0;color:#8a6d2f;font-weight:800'>"
        "LcAdvisory · EDRAS 360°</p>"
        "<h1 style='margin:6px 0 14px'>Verificação de "
        "autenticidade do relatório</h1>"
        + corpo +
        "</main></body></html>")
    return html, 200, {"Content-Type": "text/html; charset=utf-8",
                        "Cache-Control": "no-store"}


def _chave_usuario(ctx):
    usuario_id = str(ctx.get("usuario_id") or "").strip()
    if usuario_id:
        return f"usuario:{usuario_id}"
    email = (ctx.get("email") or "").strip().lower()
    return f"email:{email}" if email else None


@confiabilidade_bp.route("/api/comunicado/primeiro-acesso",
                         methods=["GET", "OPTIONS"])
@login_required_api
def comunicado_primeiro_acesso():
    """Comunicado de boas-vindas: mostra só até o usuário fechar."""
    ctx = _ctx()
    if _role(ctx) not in ROLES_CLIENTE:
        return jsonify({"ok": True, "mostrar": False}), 200
    chave = _chave_usuario(ctx)
    if not chave:
        return jsonify({"ok": True, "mostrar": False}), 200
    try:
        with get_db() as conn, conn.cursor() as cur:
            fechado_em = conf.comunicado_fechado(cur, chave)
            conn.commit()
        return jsonify({
            "ok": True,
            "mostrar": fechado_em is None,
            "fechado_em": fechado_em,
            "comunicado": conf.COMUNICADO_PRIMEIRO_ACESSO,
        }), 200
    except Exception:
        # Comunicado nunca trava o uso: sem prova do fechamento,
        # mostra uma vez nesta sessão e o front guarda localmente.
        current_app.logger.exception("comunicado: consulta falhou")
        return jsonify({
            "ok": True, "mostrar": True, "fechado_em": None,
            "comunicado": conf.COMUNICADO_PRIMEIRO_ACESSO,
        }), 200


@confiabilidade_bp.route("/api/comunicado/primeiro-acesso/fechar",
                         methods=["POST", "OPTIONS"])
@login_required_api
def fechar_comunicado_primeiro_acesso():
    ctx = _ctx()
    if _role(ctx) not in ROLES_CLIENTE:
        return _erro("Comunicado só para usuário/cliente.", 403,
                     "sem-permissao")
    chave = _chave_usuario(ctx)
    if not chave:
        return _erro("Sessão sem usuário identificado.", 400)
    try:
        with get_db() as conn, conn.cursor() as cur:
            fechado_em = conf.fechar_comunicado(cur, chave)
            conn.commit()
        return jsonify({"ok": True, "mostrar": False,
                        "fechado_em": fechado_em}), 200
    except Exception:
        current_app.logger.exception("comunicado: fechar falhou")
        return _erro(
            "Não foi possível registrar o fechamento agora.", 500)

@confiabilidade_bp.route("/api/confiabilidade/exemplos",
                         methods=["GET", "OPTIONS"])
@login_required_api
def exemplos_confiabilidade():
    """Três relatórios de exemplo fictícios (Ouro/Prata/Bronze).

    Não lê nem grava banco: não mistura com dado real, não emite como
    cliente real e não grava diagnóstico/nível de ninguém.
    """
    if _role(_ctx()) not in ROLES_ADM | ROLES_CLIENTE | {"CONSULTOR"}:
        return _erro("Sem permissão para os relatórios exemplos.", 403,
                     "sem-permissao")
    return jsonify({
        "ok": True,
        "exemplos": conf.relatorios_exemplos(),
    }), 200

@confiabilidade_bp.route("/api/admin/confiabilidade/fila",
                         methods=["GET", "OPTIONS"])
@login_required_api
def fila_confiabilidade():
    if _role(_ctx()) not in ROLES_ADM:
        return _erro("Acesso restrito ao administrador.", 403,
                     "somente-adm")
    try:
        with get_db() as conn, conn.cursor() as cur:
            fila = conf.fila_validacao(cur)
            conn.commit()
        return jsonify({"ok": True, "total": len(fila), "fila": fila}), 200
    except Exception:
        current_app.logger.exception("confiabilidade: fila falhou")
        return _erro("Não foi possível carregar a fila agora.", 500)


@confiabilidade_bp.route(
    "/api/admin/confiabilidade/elevacoes/<int:elevacao_id>/decisao",
    methods=["POST", "OPTIONS"])
@login_required_api
def decidir_confiabilidade(elevacao_id):
    ctx = _ctx()
    if _role(ctx) not in ROLES_ADM:
        return _erro(
            "Só o administrador valida o nível de confiabilidade. "
            "O cliente não valida a si mesmo.", 403, "somente-adm")
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or not dados:
        return _erro("Informe a decisão (aprovar ou recusar).", 400)
    decisao = str(dados.get("decisao") or "").strip().lower()
    if decisao not in ("aprovar", "recusar"):
        return _erro("Decisão inválida: use aprovar ou recusar.", 400)
    motivo = str(dados.get("motivo") or "").strip()
    if decisao == "recusar" and not motivo:
        return _erro(
            "Informe o motivo da recusa para o cliente saber o que "
            "corrigir.", 400, "motivo-obrigatorio")
    if len(motivo) > 1000:
        return _erro("Motivo muito longo (máximo 1000 caracteres).", 400)
    try:
        with get_db() as conn, conn.cursor() as cur:
            elevacao, erro = conf.decidir_elevacao(
                cur, elevacao_id, decisao == "aprovar",
                (ctx.get("email") or "").strip().lower(), motivo or None)
            if erro:
                conn.rollback()
                status_http = 404 if "não encontrada" in erro else 409
                return _erro(erro, status_http)
            conn.commit()
        return jsonify({
            "ok": True,
            "mensagem": (
                f"Nível {elevacao['nivel_pretendido']} validado e "
                "efetivado." if decisao == "aprovar" else
                "Elevação recusada; o nível anterior foi mantido."),
            "elevacao": elevacao,
        }), 200
    except Exception:
        current_app.logger.exception("confiabilidade: decisão falhou")
        return _erro(
            "Não foi possível registrar a decisão agora. Nada foi "
            "alterado.", 500)
