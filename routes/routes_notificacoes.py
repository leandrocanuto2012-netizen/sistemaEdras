"""Blueprint EDRAS 360° — Configuração de notificações.

Tela /notificacoes (cliente e admin, mesma tela): ativar/desativar
por canal (e-mail, celular/WhatsApp), escolher eventos, cadastrar
destinos com validação, opt-in registrado (quem/quando) e botão de
desligar tudo na hora. Histórico mostra cada tentativa com status
honesto (ENVIADO / NAO_ENVIADO com motivo / FALHOU / TESTE).

Rotas (todas exigem login, exceto a página HTML em si):
  GET  /notificacoes                       tela
  GET  /api/notificacoes/preferencias      preferência da sessão
  POST /api/notificacoes/preferencias      salvar (valida + opt-in)
  POST /api/notificacoes/desligar          desliga tudo, imediato
  GET  /api/notificacoes/historico         últimas tentativas/auditoria
  POST /api/notificacoes/teste             teste interno honesto:
       registra tentativa com destino fictício, NUNCA envia de verdade
  POST /api/notificacoes/verificar-assinatura
       confere vencendo/vencida da própria empresa e despacha se o
       usuário escolheu o evento (deduplicado por data de vencimento)

Isolamento: a chave é sempre o usuário da sessão; ninguém lê nem
altera preferência de outro. novo_lead só aparece para admin.
"""

import json
import os

from flask import Blueprint, current_app, jsonify, request, \
    send_from_directory

from services import notificacoes as svc

notificacoes_bp = Blueprint("notificacoes", __name__)


def login_required_api(fn):
    from functools import wraps

    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_fn = current_app.config.get("LOGIN_REQUIRED_API")
        if auth_fn:
            return auth_fn(fn)(*args, **kwargs)
        return fn(*args, **kwargs)
    return wrapper


def _ctx():
    return getattr(request, "usuario_ctx", None) or {}


def _chave(ctx):
    if ctx.get("usuario_id") is not None:
        return f"usuario:{ctx['usuario_id']}"
    return f"email:{(ctx.get('email') or '').lower()}"


def _erro_banco(e):
    current_app.logger.warning(f"notificacoes: banco falhou: {e}")
    return jsonify({"erro": "Banco de dados indisponível."}), 503


@notificacoes_bp.route("/notificacoes", methods=["GET"])
def pagina_notificacoes():
    static_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "static")
    return send_from_directory(static_dir, "notificacoes.html")


@notificacoes_bp.route("/api/notificacoes/preferencias",
                       methods=["GET", "OPTIONS"])
@login_required_api
def ler_preferencias():
    ctx = _ctx()
    try:
        with svc.get_db() as conn, conn.cursor() as cur:
            svc.garantir_tabelas(cur)
            cur.execute(
                "SELECT * FROM public.notificacao_preferencias "
                "WHERE usuario_chave = %s", (_chave(ctx),))
            row = cur.fetchone()
            conn.commit()
    except Exception as e:
        return _erro_banco(e)
    pref = svc._pref_publica(row)
    if not row and ctx.get("email"):
        pref["email_destino"] = ctx["email"]
    return jsonify({
        "ok": True,
        "preferencias": pref,
        "eventos_disponiveis": [
            {"codigo": e, "rotulo": svc.ROTULOS_EVENTO[e]}
            for e in svc.eventos_permitidos(ctx.get("role"))],
        "canais_configurados": svc.canais_configurados(),
        "role": ctx.get("role"),
    }), 200


@notificacoes_bp.route("/api/notificacoes/preferencias",
                       methods=["POST", "OPTIONS"])
@login_required_api
def salvar_preferencias():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    ctx = _ctx()
    data = request.get_json(silent=True)
    try:
        prefs = svc.validar_preferencias(data, ctx.get("role"))
    except ValueError as e:
        return jsonify({"erro": str(e)}), 400

    ativo = prefs["canal_email"] or prefs["canal_whatsapp"]
    try:
        with svc.get_db() as conn, conn.cursor() as cur:
            svc.garantir_tabelas(cur)
            cur.execute(
                """INSERT INTO public.notificacao_preferencias
                   (usuario_chave, usuario_id, empresa_id, email_usuario,
                    role, canal_email, canal_whatsapp, email_destino,
                    celular_destino, eventos, optin_em, optin_por,
                    atualizado_em)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                           CASE WHEN %s THEN now() END, %s, now())
                   ON CONFLICT (usuario_chave) DO UPDATE SET
                     usuario_id = EXCLUDED.usuario_id,
                     empresa_id = EXCLUDED.empresa_id,
                     email_usuario = EXCLUDED.email_usuario,
                     role = EXCLUDED.role,
                     canal_email = EXCLUDED.canal_email,
                     canal_whatsapp = EXCLUDED.canal_whatsapp,
                     email_destino = EXCLUDED.email_destino,
                     celular_destino = EXCLUDED.celular_destino,
                     eventos = EXCLUDED.eventos,
                     optin_em = CASE WHEN %s THEN now()
                                     ELSE public.notificacao_preferencias.optin_em END,
                     optin_por = CASE WHEN %s THEN EXCLUDED.optin_por
                                      ELSE public.notificacao_preferencias.optin_por END,
                     atualizado_em = now()
                   RETURNING *""",
                (_chave(ctx),
                 str(ctx["usuario_id"]) if ctx.get("usuario_id") is not None else None,
                 str(ctx["empresa_id"]) if ctx.get("empresa_id") is not None else None,
                 ctx.get("email"), ctx.get("role"),
                 prefs["canal_email"], prefs["canal_whatsapp"],
                 prefs["email_destino"] or None,
                 prefs["celular_destino"] or None,
                 json.dumps(prefs["eventos"]),
                 ativo and prefs["aceite"],
                 ctx.get("email") or _chave(ctx),
                 ativo and prefs["aceite"],
                 ativo and prefs["aceite"]),
            )
            row = cur.fetchone()
            svc.registrar(
                cur, "preferencia", _chave(ctx),
                str(ctx["empresa_id"]) if ctx.get("empresa_id") is not None else None,
                None, None, None,
                "OPTIN" if ativo else "DESLIGADO",
                ("Canais ativos: " + ", ".join(
                    c for c, on in (("email", prefs["canal_email"]),
                                    ("whatsapp", prefs["canal_whatsapp"]))
                    if on) + "; eventos: "
                 + (", ".join(prefs["eventos"]) or "nenhum"))
                if ativo else "Notificações desligadas pelo usuário.",
                detalhe=f"por {ctx.get('email') or _chave(ctx)}")
            conn.commit()
    except Exception as e:
        return _erro_banco(e)
    return jsonify({
        "ok": True,
        "mensagem": ("Notificações ativadas com o seu aceite registrado."
                     if ativo else "Notificações desligadas."),
        "preferencias": svc._pref_publica(row),
        "canais_configurados": svc.canais_configurados(),
    }), 200


@notificacoes_bp.route("/api/notificacoes/desligar",
                       methods=["POST", "OPTIONS"])
@login_required_api
def desligar():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    ctx = _ctx()
    try:
        with svc.get_db() as conn, conn.cursor() as cur:
            svc.garantir_tabelas(cur)
            cur.execute(
                """UPDATE public.notificacao_preferencias
                   SET canal_email = FALSE, canal_whatsapp = FALSE,
                       eventos = '[]', atualizado_em = now()
                   WHERE usuario_chave = %s RETURNING *""",
                (_chave(ctx),))
            row = cur.fetchone()
            svc.registrar(
                cur, "preferencia", _chave(ctx),
                str(ctx["empresa_id"]) if ctx.get("empresa_id") is not None else None,
                None, None, None, "DESLIGADO",
                "Desligamento imediato pedido pelo usuário.",
                detalhe=f"por {ctx.get('email') or _chave(ctx)}")
            conn.commit()
    except Exception as e:
        return _erro_banco(e)
    return jsonify({
        "ok": True,
        "mensagem": "Notificações desligadas. Nenhum aviso novo será enviado.",
        "preferencias": svc._pref_publica(row),
    }), 200


@notificacoes_bp.route("/api/notificacoes/historico",
                       methods=["GET", "OPTIONS"])
@login_required_api
def historico():
    ctx = _ctx()
    try:
        with svc.get_db() as conn, conn.cursor() as cur:
            svc.garantir_tabelas(cur)
            cur.execute(
                """SELECT tipo, evento, canal, destino_mascarado, status,
                          motivo, titulo, criado_em
                   FROM public.notificacao_registros
                   WHERE usuario_chave = %s
                   ORDER BY criado_em DESC, id DESC LIMIT 30""",
                (_chave(ctx),))
            rows = cur.fetchall()
            conn.commit()
    except Exception as e:
        return _erro_banco(e)
    return jsonify({"ok": True, "historico": [{
        "tipo": r["tipo"], "evento": r["evento"], "canal": r["canal"],
        "destino": r["destino_mascarado"], "status": r["status"],
        "motivo": r["motivo"], "titulo": r["titulo"],
        "criado_em": r["criado_em"].isoformat() if r.get("criado_em") else None,
    } for r in rows]}), 200


@notificacoes_bp.route("/api/notificacoes/teste", methods=["POST", "OPTIONS"])
@login_required_api
def teste_interno():
    """Teste honesto: registra a tentativa com destino fictício e
    NÃO envia nada para ninguém, mesmo com canal configurado."""
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    ctx = _ctx()
    data = request.get_json(silent=True) or {}
    canal = data.get("canal") if isinstance(data, dict) else None
    if canal not in svc.CANAIS:
        return jsonify({"erro": "Informe o canal do teste: email ou whatsapp."}), 400
    destino_ficticio = "teste@exemplo.invalid" if canal == "email" \
        else "5500000000000"
    configurado = svc.canais_configurados()[canal]
    motivo = ("Teste interno: nenhum envio real foi feito "
              "(destino fictício). "
              + ("O canal está configurado no servidor."
                 if configurado else
                 "O canal ainda NÃO está configurado no servidor; "
                 "um aviso real seria registrado como não enviado."))
    try:
        with svc.get_db() as conn, conn.cursor() as cur:
            svc.garantir_tabelas(cur)
            registro_id = svc.registrar(
                cur, "teste", _chave(ctx),
                str(ctx["empresa_id"]) if ctx.get("empresa_id") is not None else None,
                "teste", canal, destino_ficticio, "TESTE_NAO_ENVIADO",
                motivo, titulo="EDRAS 360° — teste de notificação")
            conn.commit()
    except Exception as e:
        return _erro_banco(e)
    return jsonify({
        "ok": True, "registro_id": registro_id, "canal": canal,
        "status": "TESTE_NAO_ENVIADO", "enviado": False,
        "destino_ficticio": destino_ficticio, "motivo": motivo,
    }), 200


@notificacoes_bp.route("/api/notificacoes/verificar-assinatura",
                       methods=["POST", "OPTIONS"])
@login_required_api
def verificar_assinatura():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    ctx = _ctx()
    empresa_id = ctx.get("empresa_id")
    if empresa_id is None:
        return jsonify({"ok": True, "evento": None,
                        "mensagem": "Sem empresa vinculada à sessão."}), 200
    assinatura = None
    try:
        with svc.get_db() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM information_schema.tables "
                "WHERE table_schema = 'public' "
                "AND table_name = 'assinaturas'")
            if cur.fetchone():
                cur.execute(
                    """SELECT status, trial_ate, pago_ate
                       FROM public.assinaturas
                       WHERE empresa_id::text = %s
                       ORDER BY atualizada_em DESC NULLS LAST, id DESC
                       LIMIT 1""", (str(empresa_id),))
                assinatura = cur.fetchone()
    except Exception as e:
        return _erro_banco(e)
    avaliacao = svc.avaliar_assinatura(assinatura)
    if not avaliacao:
        return jsonify({"ok": True, "evento": None,
                        "mensagem": "Nenhum aviso de assinatura agora."}), 200
    evento, titulo, mensagem, dedup = avaliacao
    resultados = svc.notificar_empresa(
        empresa_id, evento, titulo, mensagem, dedup)
    return jsonify({"ok": True, "evento": evento,
                    "resultados": resultados}), 200
