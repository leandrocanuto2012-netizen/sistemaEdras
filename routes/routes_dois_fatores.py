"""Blueprint EDRAS 360° — Verificação em 2 etapas (2FA).

Fluxo:
  1. Quem quer ativa na própria conta em /seguranca: confirma a senha,
     lê o QR (ou digita a chave) no app autenticador e confirma com um
     código. Só então o 2FA passa a valer. Códigos de recuperação de
     uso único são mostrados uma vez (guardados só como hash).
  2. No login (/api/login e /api/saas/login), senha correta de quem
     tem 2FA NÃO cria sessão nem token: nasce um desafio pendente
     (10 min, só o hash do token guardado) e a tela pede o código —
     TOTP, código por e-mail (só com SMTP configurado e método ligado)
     ou código de recuperação. Sessão só nasce após a 2ª etapa.
     5 erros bloqueiam a 2ª etapa por 15 minutos; código usado,
     expirado ou errado é recusado. Quem não ativou entra como hoje.
  3. Desativar (e gerar novos códigos de recuperação) exige senha +
     código atual. O admin da empresa pode exigir 2FA dos usuários/
     funcionários com prazo/aviso: antes do prazo é aviso; vencido o
     prazo, quem não ativou entra em sessão restrita à tela de
     ativação (conduz a ativar, sem trancar fora).

Persistência própria (tabelas dois_fatores_*), criada sozinha no
primeiro uso — mesmo padrão de notificações/recuperação; o DDL também
está em sql/13-dois-fatores.sql. O segredo TOTP fica cifrado
(services/dois_fatores.py); nada de segredo/código em log ou auditoria.
Auditoria: ativar, desativar, falhas, bloqueio, recuperação usada,
código de e-mail enviado, exigência definida/removida.
"""

import os
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from functools import wraps

import psycopg
from flask import Blueprint, current_app, jsonify, request, session, \
    send_from_directory
from psycopg.rows import dict_row
from werkzeug.security import check_password_hash

from services import dois_fatores as df
from services.notificacoes import email_configurado

dois_fatores_bp = Blueprint("dois_fatores", __name__)

ROLES_ADM = {"ADMIN", "SUPERADMIN", "CONSULTOR"}
ROLES_PODEM_EXIGIR = ROLES_ADM | {"ADMIN_CLIENTE"}

DDL = """
CREATE TABLE IF NOT EXISTS public.dois_fatores_usuarios (
    usuario_id TEXT PRIMARY KEY,
    empresa_id TEXT NULL,
    email TEXT NULL,
    ativo BOOLEAN NOT NULL DEFAULT FALSE,
    segredo_cifrado TEXT NULL,
    pendente_cifrado TEXT NULL,
    pendente_expira_em TIMESTAMPTZ NULL,
    metodo_email BOOLEAN NOT NULL DEFAULT FALSE,
    ativado_em TIMESTAMPTZ NULL,
    desativado_em TIMESTAMPTZ NULL,
    ultimo_contador BIGINT NULL,
    falhas INTEGER NOT NULL DEFAULT 0,
    bloqueado_ate TIMESTAMPTZ NULL,
    email_codigo_hash TEXT NULL,
    email_expira_em TIMESTAMPTZ NULL,
    email_ultimo_envio TIMESTAMPTZ NULL,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.dois_fatores_recuperacao (
    id BIGSERIAL PRIMARY KEY,
    usuario_id TEXT NOT NULL,
    codigo_hash TEXT NOT NULL UNIQUE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    usado_em TIMESTAMPTZ NULL
);
CREATE INDEX IF NOT EXISTS idx_dois_fatores_recuperacao_usuario
    ON public.dois_fatores_recuperacao (usuario_id, usado_em);
CREATE TABLE IF NOT EXISTS public.dois_fatores_desafios (
    token_hash TEXT PRIMARY KEY,
    usuario_id TEXT NOT NULL,
    empresa_id TEXT NULL,
    email TEXT NULL,
    role TEXT NULL,
    troca_obrigatoria BOOLEAN NOT NULL DEFAULT FALSE,
    origem TEXT NULL,
    tentativas INTEGER NOT NULL DEFAULT 0,
    email_codigo_hash TEXT NULL,
    email_expira_em TIMESTAMPTZ NULL,
    email_enviados INTEGER NOT NULL DEFAULT 0,
    email_ultimo_envio TIMESTAMPTZ NULL,
    expira_em TIMESTAMPTZ NOT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_dois_fatores_desafios_usuario
    ON public.dois_fatores_desafios (usuario_id, expira_em);
CREATE TABLE IF NOT EXISTS public.dois_fatores_exigencias (
    empresa_id TEXT PRIMARY KEY,
    exigir BOOLEAN NOT NULL DEFAULT FALSE,
    prazo_ate TIMESTAMPTZ NULL,
    aviso TEXT NULL,
    definido_por TEXT NULL,
    definido_em TIMESTAMPTZ NULL,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.dois_fatores_auditoria (
    id BIGSERIAL PRIMARY KEY,
    usuario_id TEXT NULL,
    empresa_id TEXT NULL,
    email TEXT NULL,
    evento TEXT NOT NULL,
    detalhe TEXT NULL,
    ip TEXT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_dois_fatores_auditoria_usuario
    ON public.dois_fatores_auditoria (usuario_id, criado_em DESC);
"""


def get_db():
    db_url = os.getenv("DATABASE_URL", "")
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    if not db_url:
        raise RuntimeError("DATABASE_URL não configurada.")
    return psycopg.connect(db_url, row_factory=dict_row)


def garantir_tabelas(cur):
    cur.execute(DDL)


def login_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_fn = current_app.config.get("LOGIN_REQUIRED_API")
        if auth_fn:
            return auth_fn(fn)(*args, **kwargs)
        if not session.get("usuario_id"):
            return jsonify({"erro": "Não autenticado", "status": 401}), 401
        request.usuario_ctx = {
            "usuario_id": session.get("usuario_id"),
            "empresa_id": session.get("empresa_id"),
            "email": session.get("email"),
            "role": session.get("role") or "CLIENTE",
        }
        return fn(*args, **kwargs)
    return wrapper


def _ctx():
    return getattr(request, "usuario_ctx", None) or {}


def _agora():
    return datetime.now(timezone.utc)


def _epoch(valor):
    return valor.timestamp() if valor else None


def _iso(valor):
    return valor.isoformat() if valor else None


def _auditar(cur, usuario_id, empresa_id, email, evento, detalhe=""):
    cur.execute(
        "INSERT INTO public.dois_fatores_auditoria "
        "(usuario_id, empresa_id, email, evento, detalhe, ip) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (str(usuario_id) if usuario_id is not None else None,
         str(empresa_id) if empresa_id else None, email, evento,
         (detalhe or "")[:300], request.remote_addr if request else None))


def _linha_usuario(cur, usuario_id):
    cur.execute("SELECT * FROM public.dois_fatores_usuarios "
                "WHERE usuario_id = %s", (str(usuario_id),))
    return cur.fetchone()


def _hashes_recuperacao(cur, usuario_id):
    cur.execute("SELECT codigo_hash FROM public.dois_fatores_recuperacao "
                "WHERE usuario_id = %s AND usado_em IS NULL",
                (str(usuario_id),))
    return [r["codigo_hash"] for r in cur.fetchall()]


def _estado(cur, linha, usuario_id):
    """Estado puro (services/dois_fatores) a partir da linha do banco."""
    estado = df.estado_novo()
    estado["usuario_id"] = str(usuario_id)
    if not linha:
        return estado
    estado["ativo"] = bool(linha.get("ativo"))
    estado["ultimo_contador"] = linha.get("ultimo_contador")
    estado["falhas"] = int(linha.get("falhas") or 0)
    estado["bloqueado_ate"] = _epoch(linha.get("bloqueado_ate"))
    estado["email_codigo_hash"] = linha.get("email_codigo_hash")
    estado["email_expira_em"] = _epoch(linha.get("email_expira_em"))
    estado["recuperacao_hashes"] = _hashes_recuperacao(cur, usuario_id)
    if estado["ativo"] and linha.get("segredo_cifrado"):
        try:
            estado["segredo"] = df.decifrar_segredo(
                linha["segredo_cifrado"])
        except ValueError:
            # Chave de cifra trocada: TOTP não confere, mas recuperação
            # e e-mail continuam valendo para desativar e reativar.
            estado["segredo"] = None
    return estado


def _persistir_estado(cur, usuario_id, estado, hashes_antes):
    bloqueado = None
    if estado.get("bloqueado_ate"):
        bloqueado = datetime.fromtimestamp(estado["bloqueado_ate"],
                                           tz=timezone.utc)
    email_expira = None
    if estado.get("email_expira_em"):
        email_expira = datetime.fromtimestamp(estado["email_expira_em"],
                                              tz=timezone.utc)
    cur.execute(
        "UPDATE public.dois_fatores_usuarios SET ultimo_contador = %s, "
        "falhas = %s, bloqueado_ate = %s, email_codigo_hash = %s, "
        "email_expira_em = %s, atualizado_em = now() "
        "WHERE usuario_id = %s",
        (estado.get("ultimo_contador"), int(estado.get("falhas") or 0),
         bloqueado, estado.get("email_codigo_hash"), email_expira,
         str(usuario_id)))
    usados = [h for h in hashes_antes
              if h not in (estado.get("recuperacao_hashes") or [])]
    for h in usados:
        cur.execute(
            "UPDATE public.dois_fatores_recuperacao SET usado_em = now() "
            "WHERE usuario_id = %s AND codigo_hash = %s "
            "AND usado_em IS NULL", (str(usuario_id), h))


def _exigencia(cur, empresa_id):
    if not empresa_id:
        return None
    cur.execute("SELECT * FROM public.dois_fatores_exigencias "
                "WHERE empresa_id = %s", (str(empresa_id),))
    linha = cur.fetchone()
    if not linha:
        return None
    return {"exigir": bool(linha.get("exigir")),
            "prazo_ate": _epoch(linha.get("prazo_ate")),
            "aviso": linha.get("aviso") or "",
            "definido_por": linha.get("definido_por"),
            "definido_em": _iso(linha.get("definido_em"))}


def _exigencia_publica(avaliada):
    prazo = avaliada.get("prazo_ate")
    return {
        "exigido": avaliada["exigido"],
        "prazo_ate": _iso(datetime.fromtimestamp(prazo, tz=timezone.utc))
        if prazo else None,
        "vencido": avaliada["vencido"],
        "pendente": avaliada["pendente"],
        "aviso": avaliada.get("aviso") or "",
    }


def _metodos(linha, qtd_recuperacao):
    smtp = email_configurado()
    metodo_email = bool(linha and linha.get("metodo_email"))
    return {
        "totp": True,
        "email": bool(smtp and metodo_email),
        "email_motivo": "" if smtp and metodo_email else (
            df.MOTIVO_SEM_SMTP if not smtp else
            "Código por e-mail desligado na sua conta. Use o app "
            "autenticador ou um código de recuperação."),
        "recuperacao": qtd_recuperacao > 0,
    }


def _erro_banco(e):
    current_app.logger.warning("dois_fatores: banco falhou: %s" % e)
    return jsonify({"erro": "Banco de dados indisponível."}), 503


# ============================================================================
# Decisão do login (chamada por app.py e routes_saas após a senha conferir)
# ============================================================================
def decisao_apos_senha(user_row, email, role, troca_obrigatoria, origem):
    """Retorna a decisão da 2ª etapa para um login com senha correta.

    {'tipo': 'desafio', ...}  tem 2FA: NÃO criar sessão, pedir código
    {'tipo': 'pendente', ...} exigência vencida sem 2FA: sessão restrita
    {'tipo': 'aviso', ...}    exigência com prazo futuro: entra + aviso
    {'tipo': 'livre'}         entra como hoje
    Erro de banco levanta exceção — o chamador responde 503 sem criar
    sessão (nunca pula a 2ª etapa por falha de leitura).
    """
    usuario_id = str(user_row.get("id"))
    empresa_id = str(user_row.get("empresa_id") or "")
    with get_db() as conn, conn.cursor() as cur:
        garantir_tabelas(cur)
        linha = _linha_usuario(cur, usuario_id)
        ativo = bool(linha and linha.get("ativo"))
        if ativo:
            # Desafios antigos do usuário morrem: vale só o mais novo.
            cur.execute("DELETE FROM public.dois_fatores_desafios "
                        "WHERE usuario_id = %s OR expira_em <= now()",
                        (usuario_id,))
            token = df.gerar_token_desafio()
            expira = _agora() + timedelta(
                seconds=df.DESAFIO_VALIDADE_SEGUNDOS)
            cur.execute(
                "INSERT INTO public.dois_fatores_desafios "
                "(token_hash, usuario_id, empresa_id, email, role, "
                "troca_obrigatoria, origem, expira_em) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (df.hash_token_desafio(token), usuario_id,
                 empresa_id or None, email, role,
                 bool(troca_obrigatoria), origem, expira))
            qtd = len(_hashes_recuperacao(cur, usuario_id))
            _auditar(cur, usuario_id, empresa_id, email,
                     "desafio_criado", "origem=%s" % origem)
            conn.commit()
            return {"tipo": "desafio", "desafio": token,
                    "expira_em": _iso(expira),
                    "metodos": _metodos(linha, qtd)}
        avaliada = df.avaliar_exigencia(_exigencia(cur, empresa_id),
                                        ativo=False)
        conn.commit()
    if avaliada["pendente"]:
        return {"tipo": "pendente",
                "exigencia": _exigencia_publica(avaliada)}
    if avaliada["exigido"]:
        return {"tipo": "aviso",
                "exigencia": _exigencia_publica(avaliada)}
    return {"tipo": "livre"}


def resposta_desafio(decisao):
    """Corpo padrão do login aguardando a 2ª etapa (sem sessão/token)."""
    return {
        "ok": False,
        "dois_fatores_requerido": True,
        "desafio": decisao["desafio"],
        "expira_em": decisao["expira_em"],
        "metodos": decisao["metodos"],
        "mensagem": ("Senha conferida. Para entrar, informe o código "
                     "de verificação em 2 etapas."),
    }


# ============================================================================
# Código por e-mail (SMTP do ambiente; sem SMTP, indisponível com motivo)
# ============================================================================
def _enviar_codigo_email(destino, codigo):
    """Retorna (enviado, motivo). Nunca finge envio."""
    if not email_configurado():
        return False, df.MOTIVO_SEM_SMTP
    remetente = (os.getenv("SMTP_FROM") or os.getenv("SMTP_USER") or "") \
        .strip()
    msg = EmailMessage()
    msg["Subject"] = "EDRAS 360° — código de verificação em 2 etapas"
    msg["From"] = remetente
    msg["To"] = destino
    msg.set_content(
        "Seu código de verificação em 2 etapas do EDRAS 360° é: %s\n\n"
        "Ele vale por 10 minutos e só pode ser usado uma vez. "
        "Se você não pediu este código, ignore este e-mail e troque "
        "sua senha.\n\n— EDRAS 360° (LcAdvisory)\n" % codigo)
    porta = int((os.getenv("SMTP_PORT") or "587").strip() or "587")
    host = (os.getenv("SMTP_HOST") or "").strip()
    try:
        if porta == 465:
            servidor = smtplib.SMTP_SSL(host, porta, timeout=15)
        else:
            servidor = smtplib.SMTP(host, porta, timeout=15)
        with servidor:
            if porta != 465 and (os.getenv("SMTP_TLS") or "") != "0":
                servidor.starttls()
            usuario = (os.getenv("SMTP_USER") or "").strip()
            if usuario:
                servidor.login(usuario, os.getenv("SMTP_PASS")
                               or os.getenv("SMTP_PASSWORD") or "")
            servidor.send_message(msg)
    except Exception as e:
        return False, "Falha no envio do código por e-mail: %s" % str(e)[:200]
    return True, "Código enviado para o e-mail da conta."


# ============================================================================
# Tela e status
# ============================================================================
@dois_fatores_bp.route("/seguranca", methods=["GET"])
def pagina_seguranca():
    static_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "static")
    return send_from_directory(static_dir, "seguranca.html")


@dois_fatores_bp.route("/api/seguranca/status", methods=["GET", "OPTIONS"])
@login_required_api
def status():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    ctx = _ctx()
    try:
        with get_db() as conn, conn.cursor() as cur:
            garantir_tabelas(cur)
            linha = _linha_usuario(cur, ctx["usuario_id"])
            qtd = len(_hashes_recuperacao(cur, ctx["usuario_id"]))
            avaliada = df.avaliar_exigencia(
                _exigencia(cur, ctx.get("empresa_id")),
                ativo=bool(linha and linha.get("ativo")))
            cur.execute(
                "SELECT evento, detalhe, criado_em "
                "FROM public.dois_fatores_auditoria "
                "WHERE usuario_id = %s ORDER BY criado_em DESC LIMIT 10",
                (str(ctx["usuario_id"]),))
            historico = [{"evento": r["evento"],
                          "detalhe": r.get("detalhe") or "",
                          "criado_em": _iso(r.get("criado_em"))}
                         for r in cur.fetchall()]
            conn.commit()
    except Exception as e:
        return _erro_banco(e)
    smtp = email_configurado()
    return jsonify({
        "ok": True,
        "ativo": bool(linha and linha.get("ativo")),
        "ativado_em": _iso(linha.get("ativado_em")) if linha else None,
        "metodo_email": bool(linha and linha.get("metodo_email")),
        "email_disponivel": smtp,
        "email_motivo": "" if smtp else df.MOTIVO_SEM_SMTP,
        "recuperacao_restantes": qtd,
        "bloqueado_ate": _iso(linha.get("bloqueado_ate")) if linha else None,
        "exigencia": _exigencia_publica(avaliada),
        "pode_exigir": (ctx.get("role") or "").upper()
        in ROLES_PODEM_EXIGIR,
        "historico": historico,
    }), 200


def _senha_confere(cur, usuario_id, senha):
    cur.execute("SELECT senha_hash FROM public.usuarios "
                "WHERE id::text = %s LIMIT 1", (str(usuario_id),))
    row = cur.fetchone()
    if not row or not senha:
        return False
    try:
        return check_password_hash(row.get("senha_hash") or "", senha)
    except Exception:
        return False


def _dados():
    dados = request.get_json(silent=True)
    return dados if isinstance(dados, dict) else {}


@dois_fatores_bp.before_request
def _validar_tipos_corpo():
    """Tipo errado em senha/código/prazo é 400, nunca 500."""
    if request.method != "POST":
        return None
    dados = request.get_json(silent=True)
    if dados is None:
        return None
    if not isinstance(dados, dict):
        return jsonify({"erro": "Envie os dados em formato JSON válido.",
                        "campo": "corpo"}), 400
    for campo in ("senha", "codigo", "desafio", "aviso"):
        valor = dados.get(campo)
        if valor is not None and not isinstance(valor, str):
            return jsonify({"erro": f"O campo {campo} deve ser texto.",
                            "campo": campo}), 400
    prazo = dados.get("prazo_dias")
    if prazo is not None and (isinstance(prazo, bool)
                              or not isinstance(prazo, (int, float, str))):
        return jsonify({"erro": "Prazo inválido (dias).",
                        "campo": "prazo_dias"}), 400
    empresa = dados.get("empresa_id")
    if empresa is not None and (isinstance(empresa, bool)
                                or not isinstance(empresa, (int, str))):
        return jsonify({"erro": "O campo empresa deve ser texto ou número.",
                        "campo": "empresa_id"}), 400
    return None


# ============================================================================
# Ativar (iniciar -> QR/chave -> confirmar com código)
# ============================================================================
@dois_fatores_bp.route("/api/seguranca/iniciar", methods=["POST", "OPTIONS"])
@login_required_api
def iniciar():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    ctx = _ctx()
    senha = _dados().get("senha") or ""
    try:
        with get_db() as conn, conn.cursor() as cur:
            garantir_tabelas(cur)
            if not _senha_confere(cur, ctx["usuario_id"], senha):
                return jsonify({"erro": "Senha incorreta."}), 401
            linha = _linha_usuario(cur, ctx["usuario_id"])
            if linha and linha.get("ativo"):
                return jsonify({
                    "erro": "A verificação em 2 etapas já está ativa. "
                            "Desative antes de ativar de novo."}), 409
            segredo = df.gerar_segredo()
            expira = _agora() + timedelta(
                seconds=df.PENDENTE_VALIDADE_SEGUNDOS)
            cur.execute(
                "INSERT INTO public.dois_fatores_usuarios "
                "(usuario_id, empresa_id, email, pendente_cifrado, "
                "pendente_expira_em, atualizado_em) "
                "VALUES (%s, %s, %s, %s, %s, now()) "
                "ON CONFLICT (usuario_id) DO UPDATE SET "
                "empresa_id = EXCLUDED.empresa_id, "
                "email = EXCLUDED.email, "
                "pendente_cifrado = EXCLUDED.pendente_cifrado, "
                "pendente_expira_em = EXCLUDED.pendente_expira_em, "
                "atualizado_em = now()",
                (str(ctx["usuario_id"]),
                 str(ctx.get("empresa_id") or "") or None,
                 ctx.get("email"), df.cifrar_segredo(segredo), expira))
            _auditar(cur, ctx["usuario_id"], ctx.get("empresa_id"),
                     ctx.get("email"), "ativacao_iniciada")
            conn.commit()
    except Exception as e:
        return _erro_banco(e)
    uri = df.uri_otpauth(segredo, ctx.get("email") or "")
    smtp = email_configurado()
    return jsonify({
        "ok": True,
        "qr_svg": df.qr_svg(uri),
        "chave_manual": df.segredo_formatado(segredo),
        "uri": uri,
        "expira_em": _iso(expira),
        "email_disponivel": smtp,
        "email_motivo": "" if smtp else df.MOTIVO_SEM_SMTP,
        "mensagem": ("Leia o QR Code com o aplicativo autenticador "
                     "(ou digite a chave) e confirme com o código "
                     "de 6 dígitos."),
    }), 200


@dois_fatores_bp.route("/api/seguranca/ativar", methods=["POST", "OPTIONS"])
@login_required_api
def ativar():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    ctx = _ctx()
    dados = _dados()
    codigo = dados.get("codigo") or ""
    usar_email = dados.get("usar_email") is True
    try:
        with get_db() as conn, conn.cursor() as cur:
            garantir_tabelas(cur)
            linha = _linha_usuario(cur, ctx["usuario_id"])
            if linha and linha.get("ativo"):
                return jsonify({
                    "erro": "A verificação em 2 etapas já está ativa."}), 409
            if not linha or not linha.get("pendente_cifrado"):
                return jsonify({
                    "erro": "Nenhuma ativação em andamento. Comece "
                            "pela leitura do QR Code."}), 400
            if not linha.get("pendente_expira_em") \
                    or linha["pendente_expira_em"] <= _agora():
                return jsonify({
                    "erro": "A ativação expirou. Gere um novo QR Code "
                            "e tente de novo."}), 400
            try:
                segredo = df.decifrar_segredo(linha["pendente_cifrado"])
            except ValueError:
                return jsonify({
                    "erro": "Não foi possível conferir a ativação. "
                            "Gere um novo QR Code."}), 400
            contador = df.verificar_totp(segredo, codigo)
            if contador is None:
                estado = _estado(cur, linha, ctx["usuario_id"])
                estado["ativo"] = True
                estado["segredo"] = segredo
                hashes_antes = list(estado["recuperacao_hashes"])
                resultado = df.avaliar_tentativa(estado, codigo)
                _persistir_estado(cur, ctx["usuario_id"], estado,
                                  hashes_antes)
                _auditar(cur, ctx["usuario_id"], ctx.get("empresa_id"),
                         ctx.get("email"), "ativacao_codigo_errado")
                conn.commit()
                return jsonify({"erro": resultado["motivo"]}), 401
            codigos, hashes = df.gerar_codigos_recuperacao()
            cur.execute(
                "UPDATE public.dois_fatores_usuarios SET ativo = TRUE, "
                "segredo_cifrado = pendente_cifrado, "
                "pendente_cifrado = NULL, pendente_expira_em = NULL, "
                "metodo_email = %s, ativado_em = now(), "
                "desativado_em = NULL, ultimo_contador = %s, "
                "falhas = 0, bloqueado_ate = NULL, atualizado_em = now() "
                "WHERE usuario_id = %s",
                (usar_email, contador, str(ctx["usuario_id"])))
            cur.execute("DELETE FROM public.dois_fatores_recuperacao "
                        "WHERE usuario_id = %s",
                        (str(ctx["usuario_id"]),))
            for h in hashes:
                cur.execute(
                    "INSERT INTO public.dois_fatores_recuperacao "
                    "(usuario_id, codigo_hash) VALUES (%s, %s)",
                    (str(ctx["usuario_id"]), h))
            _auditar(cur, ctx["usuario_id"], ctx.get("empresa_id"),
                     ctx.get("email"), "ativado",
                     "metodo_email=%s" % ("sim" if usar_email else "nao"))
            conn.commit()
    except Exception as e:
        return _erro_banco(e)
    session.pop("dois_fatores_pendente", None)
    smtp = email_configurado()
    return jsonify({
        "ok": True,
        "codigos_recuperacao": codigos,
        "email_disponivel": smtp,
        "email_motivo": "" if smtp else df.MOTIVO_SEM_SMTP,
        "mensagem": ("Verificação em 2 etapas ativada. Guarde os "
                     "códigos de recuperação em lugar seguro: eles "
                     "aparecem só agora e cada um vale uma única vez."),
    }), 200


# ============================================================================
# Desativar / novos códigos de recuperação / método e-mail
# (exigem senha + código atual)
# ============================================================================
def _desativar_ou_regenerar(acao):
    ctx = _ctx()
    dados = _dados()
    senha = dados.get("senha") or ""
    codigo = dados.get("codigo") or ""
    try:
        with get_db() as conn, conn.cursor() as cur:
            garantir_tabelas(cur)
            linha = _linha_usuario(cur, ctx["usuario_id"])
            if not linha or not linha.get("ativo"):
                return jsonify({
                    "erro": "A verificação em 2 etapas não está "
                            "ativa nesta conta."}), 400
            if not _senha_confere(cur, ctx["usuario_id"], senha):
                _auditar(cur, ctx["usuario_id"], ctx.get("empresa_id"),
                         ctx.get("email"), acao + "_senha_errada")
                conn.commit()
                return jsonify({"erro": "Senha incorreta."}), 401
            estado = _estado(cur, linha, ctx["usuario_id"])
            hashes_antes = list(estado["recuperacao_hashes"])
            resultado = df.avaliar_tentativa(estado, codigo)
            _persistir_estado(cur, ctx["usuario_id"], estado,
                              hashes_antes)
            if not resultado["ok"]:
                _auditar(cur, ctx["usuario_id"], ctx.get("empresa_id"),
                         ctx.get("email"), acao + "_codigo_errado",
                         "bloqueado=%s" % resultado["bloqueado"])
                conn.commit()
                return jsonify({"erro": resultado["motivo"]}), 401
            if acao == "desativar":
                cur.execute(
                    "UPDATE public.dois_fatores_usuarios SET "
                    "ativo = FALSE, segredo_cifrado = NULL, "
                    "pendente_cifrado = NULL, pendente_expira_em = NULL, "
                    "metodo_email = FALSE, desativado_em = now(), "
                    "email_codigo_hash = NULL, email_expira_em = NULL, "
                    "atualizado_em = now() WHERE usuario_id = %s",
                    (str(ctx["usuario_id"]),))
                cur.execute("DELETE FROM public.dois_fatores_recuperacao "
                            "WHERE usuario_id = %s",
                            (str(ctx["usuario_id"]),))
                _auditar(cur, ctx["usuario_id"], ctx.get("empresa_id"),
                         ctx.get("email"), "desativado",
                         "metodo=%s" % resultado["metodo"])
                avaliada = df.avaliar_exigencia(
                    _exigencia(cur, ctx.get("empresa_id")), ativo=False)
                conn.commit()
                if avaliada["pendente"]:
                    # Sob exigência vencida, desativar volta a sessão
                    # para restrita até reativar.
                    session["dois_fatores_pendente"] = True
                return jsonify({
                    "ok": True,
                    "exigencia": _exigencia_publica(avaliada),
                    "mensagem": "Verificação em 2 etapas desativada.",
                }), 200
            codigos, hashes = df.gerar_codigos_recuperacao()
            cur.execute("DELETE FROM public.dois_fatores_recuperacao "
                        "WHERE usuario_id = %s",
                        (str(ctx["usuario_id"]),))
            for h in hashes:
                cur.execute(
                    "INSERT INTO public.dois_fatores_recuperacao "
                    "(usuario_id, codigo_hash) VALUES (%s, %s)",
                    (str(ctx["usuario_id"]), h))
            _auditar(cur, ctx["usuario_id"], ctx.get("empresa_id"),
                     ctx.get("email"), "recuperacao_regenerada",
                     "metodo=%s" % resultado["metodo"])
            conn.commit()
            return jsonify({
                "ok": True,
                "codigos_recuperacao": codigos,
                "mensagem": ("Novos códigos de recuperação gerados. "
                             "Os antigos não valem mais. Guarde estes "
                             "em lugar seguro: eles aparecem só agora."),
            }), 200
    except Exception as e:
        return _erro_banco(e)


@dois_fatores_bp.route("/api/seguranca/desativar",
                       methods=["POST", "OPTIONS"])
@login_required_api
def desativar():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    return _desativar_ou_regenerar("desativar")


@dois_fatores_bp.route("/api/seguranca/recuperacao/regenerar",
                       methods=["POST", "OPTIONS"])
@login_required_api
def regenerar_recuperacao():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    return _desativar_ou_regenerar("recuperacao_regenerar")


@dois_fatores_bp.route("/api/seguranca/email-metodo",
                       methods=["POST", "OPTIONS"])
@login_required_api
def email_metodo():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    ctx = _ctx()
    dados = _dados()
    usar = dados.get("usar_email") is True
    try:
        with get_db() as conn, conn.cursor() as cur:
            garantir_tabelas(cur)
            linha = _linha_usuario(cur, ctx["usuario_id"])
            if not linha or not linha.get("ativo"):
                return jsonify({
                    "erro": "Ative a verificação em 2 etapas antes "
                            "de escolher o código por e-mail."}), 400
            if not _senha_confere(cur, ctx["usuario_id"],
                                  dados.get("senha") or ""):
                return jsonify({"erro": "Senha incorreta."}), 401
            cur.execute(
                "UPDATE public.dois_fatores_usuarios SET "
                "metodo_email = %s, atualizado_em = now() "
                "WHERE usuario_id = %s", (usar, str(ctx["usuario_id"])))
            _auditar(cur, ctx["usuario_id"], ctx.get("empresa_id"),
                     ctx.get("email"), "metodo_email_alterado",
                     "usar_email=%s" % ("sim" if usar else "nao"))
            conn.commit()
    except Exception as e:
        return _erro_banco(e)
    smtp = email_configurado()
    return jsonify({
        "ok": True, "metodo_email": usar, "email_disponivel": smtp,
        "email_motivo": "" if smtp else df.MOTIVO_SEM_SMTP,
        "mensagem": ("Código por e-mail ligado." if usar and smtp else
                     "Código por e-mail desligado." if not usar else
                     "Preferência guardada, mas o código por e-mail "
                     "só funciona quando o SMTP estiver configurado."),
    }), 200


@dois_fatores_bp.route("/api/seguranca/email-codigo",
                       methods=["POST", "OPTIONS"])
@login_required_api
def email_codigo_logado():
    """Envia código por e-mail para desativar/regenerar (logado)."""
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    ctx = _ctx()
    try:
        with get_db() as conn, conn.cursor() as cur:
            garantir_tabelas(cur)
            linha = _linha_usuario(cur, ctx["usuario_id"])
            if not linha or not linha.get("ativo"):
                return jsonify({
                    "erro": "A verificação em 2 etapas não está "
                            "ativa nesta conta."}), 400
            if not linha.get("metodo_email"):
                return jsonify({
                    "erro": "Código por e-mail desligado na sua "
                            "conta."}), 400
            if not email_configurado():
                return jsonify({"erro": df.MOTIVO_SEM_SMTP}), 503
            ultimo = linha.get("email_ultimo_envio")
            if ultimo and ultimo > _agora() - timedelta(seconds=60):
                return jsonify({
                    "erro": "Aguarde um minuto para pedir outro "
                            "código por e-mail."}), 429
            codigo = df.gerar_codigo_email()
            cur.execute(
                "UPDATE public.dois_fatores_usuarios SET "
                "email_codigo_hash = %s, email_expira_em = %s, "
                "email_ultimo_envio = now(), atualizado_em = now() "
                "WHERE usuario_id = %s",
                (df.hash_codigo_email(codigo, str(ctx["usuario_id"])),
                 _agora() + timedelta(
                     seconds=df.EMAIL_CODIGO_VALIDADE_SEGUNDOS),
                 str(ctx["usuario_id"])))
            conn.commit()
    except Exception as e:
        return _erro_banco(e)
    enviado, motivo = _enviar_codigo_email(ctx.get("email") or "", codigo)
    if not enviado:
        return jsonify({"erro": motivo}), 503
    return jsonify({"ok": True, "mensagem": motivo}), 200


# ============================================================================
# Desafio do login: pedir código por e-mail e verificar a 2ª etapa
# ============================================================================
def _carregar_desafio(cur, token):
    if not token:
        return None
    cur.execute("SELECT * FROM public.dois_fatores_desafios "
                "WHERE token_hash = %s", (df.hash_token_desafio(token),))
    return cur.fetchone()


@dois_fatores_bp.route("/api/seguranca/desafio/email",
                       methods=["POST", "OPTIONS"])
def desafio_email():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    token = _dados().get("desafio") or ""
    try:
        with get_db() as conn, conn.cursor() as cur:
            garantir_tabelas(cur)
            desafio = _carregar_desafio(cur, token)
            if not desafio or not df.desafio_valido(
                    _epoch(desafio.get("expira_em")),
                    desafio.get("tentativas")):
                return jsonify({
                    "erro": "Desafio expirado. Faça login novamente."}), 401
            linha = _linha_usuario(cur, desafio["usuario_id"])
            if not linha or not linha.get("ativo"):
                return jsonify({
                    "erro": "Verificação em 2 etapas não está ativa "
                            "nesta conta."}), 400
            if not linha.get("metodo_email"):
                return jsonify({
                    "erro": "Código por e-mail desligado na sua "
                            "conta. Use o app autenticador ou um "
                            "código de recuperação."}), 400
            if not email_configurado():
                return jsonify({"erro": df.MOTIVO_SEM_SMTP}), 503
            if int(desafio.get("email_enviados") or 0) >= 3:
                return jsonify({
                    "erro": "Limite de códigos por e-mail neste "
                            "login. Faça login novamente."}), 429
            ultimo = desafio.get("email_ultimo_envio")
            if ultimo and ultimo > _agora() - timedelta(seconds=60):
                return jsonify({
                    "erro": "Aguarde um minuto para pedir outro "
                            "código por e-mail."}), 429
            codigo = df.gerar_codigo_email()
            cur.execute(
                "UPDATE public.dois_fatores_desafios SET "
                "email_codigo_hash = %s, email_expira_em = %s, "
                "email_enviados = email_enviados + 1, "
                "email_ultimo_envio = now() WHERE token_hash = %s",
                (df.hash_codigo_email(codigo,
                                      str(desafio["usuario_id"])),
                 _agora() + timedelta(
                     seconds=df.EMAIL_CODIGO_VALIDADE_SEGUNDOS),
                 desafio["token_hash"]))
            _auditar(cur, desafio["usuario_id"],
                     desafio.get("empresa_id"), desafio.get("email"),
                     "codigo_email_enviado")
            conn.commit()
            destino = desafio.get("email") or ""
    except Exception as e:
        return _erro_banco(e)
    enviado, motivo = _enviar_codigo_email(destino, codigo)
    if not enviado:
        return jsonify({"erro": motivo}), 503
    return jsonify({"ok": True, "mensagem": motivo}), 200


@dois_fatores_bp.route("/api/seguranca/desafio/verificar",
                       methods=["POST", "OPTIONS"])
def desafio_verificar():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    dados = _dados()
    token = dados.get("desafio") or ""
    codigo = dados.get("codigo") or ""
    try:
        with get_db() as conn, conn.cursor() as cur:
            garantir_tabelas(cur)
            desafio = _carregar_desafio(cur, token)
            if not desafio or not df.desafio_valido(
                    _epoch(desafio.get("expira_em")),
                    desafio.get("tentativas")):
                if desafio:
                    cur.execute(
                        "DELETE FROM public.dois_fatores_desafios "
                        "WHERE token_hash = %s",
                        (desafio["token_hash"],))
                    conn.commit()
                return jsonify({
                    "erro": "Desafio expirado. Faça login "
                            "novamente."}), 401
            linha = _linha_usuario(cur, desafio["usuario_id"])
            if not linha or not linha.get("ativo"):
                return jsonify({
                    "erro": "Verificação em 2 etapas não está ativa "
                            "nesta conta. Faça login novamente."}), 400
            estado = _estado(cur, linha, desafio["usuario_id"])
            # O código de e-mail deste login mora no desafio.
            estado["email_codigo_hash"] = desafio.get("email_codigo_hash")
            estado["email_expira_em"] = _epoch(
                desafio.get("email_expira_em"))
            hashes_antes = list(estado["recuperacao_hashes"])
            resultado = df.avaliar_tentativa(estado, codigo)
            # Persiste falhas/bloqueio/contador/recuperação sem apagar
            # um código de e-mail pendente da tela de segurança.
            email_hash_tela = linha.get("email_codigo_hash")
            email_expira_tela = _epoch(linha.get("email_expira_em"))
            estado_persistir = dict(estado)
            estado_persistir["email_codigo_hash"] = email_hash_tela
            estado_persistir["email_expira_em"] = email_expira_tela
            _persistir_estado(cur, desafio["usuario_id"],
                              estado_persistir, hashes_antes)
            if not resultado["ok"]:
                tentativas = int(desafio.get("tentativas") or 0) + 1
                if tentativas >= df.MAX_FALHAS or resultado["bloqueado"]:
                    cur.execute(
                        "DELETE FROM public.dois_fatores_desafios "
                        "WHERE token_hash = %s",
                        (desafio["token_hash"],))
                else:
                    cur.execute(
                        "UPDATE public.dois_fatores_desafios SET "
                        "tentativas = %s, email_codigo_hash = %s, "
                        "email_expira_em = %s WHERE token_hash = %s",
                        (tentativas, estado.get("email_codigo_hash"),
                         datetime.fromtimestamp(
                             estado["email_expira_em"], tz=timezone.utc)
                         if estado.get("email_expira_em") else None,
                         desafio["token_hash"]))
                _auditar(cur, desafio["usuario_id"],
                         desafio.get("empresa_id"),
                         desafio.get("email"), "falha_segunda_etapa",
                         "bloqueado=%s" % resultado["bloqueado"])
                conn.commit()
                return jsonify({
                    "erro": resultado["motivo"],
                    "tentativas_restantes":
                        resultado["tentativas_restantes"],
                    "bloqueado": resultado["bloqueado"],
                }), 401
            cur.execute("DELETE FROM public.dois_fatores_desafios "
                        "WHERE token_hash = %s", (desafio["token_hash"],))
            _auditar(cur, desafio["usuario_id"],
                     desafio.get("empresa_id"), desafio.get("email"),
                     "segunda_etapa_ok",
                     "metodo=%s" % resultado["metodo"])
            if resultado["metodo"] == "recuperacao":
                _auditar(cur, desafio["usuario_id"],
                         desafio.get("empresa_id"),
                         desafio.get("email"), "recuperacao_usada",
                         "restantes=%d"
                         % len(estado["recuperacao_hashes"]))
            conn.commit()
            usuario = {
                "id": str(desafio["usuario_id"]),
                "email": desafio.get("email"),
                "empresa_id": str(desafio.get("empresa_id") or ""),
                "role": desafio.get("role") or "CLIENTE",
            }
            troca_obrigatoria = bool(desafio.get("troca_obrigatoria"))
    except Exception as e:
        return _erro_banco(e)

    # Só agora a sessão nasce.
    session.clear()
    session.permanent = True
    session["usuario_id"] = usuario["id"]
    session["empresa_id"] = usuario["empresa_id"]
    session["email"] = usuario["email"]
    session["role"] = usuario["role"]
    if troca_obrigatoria:
        session["troca_senha_obrigatoria"] = True
    token_acesso = None
    registrar = current_app.config.get("REGISTRAR_TOKEN")
    if registrar:
        token_acesso = registrar({
            "usuario_id": usuario["id"],
            "empresa_id": usuario["empresa_id"],
            "email": usuario["email"],
            "role": usuario["role"],
            "troca_senha_obrigatoria": troca_obrigatoria,
        })
    if not troca_obrigatoria:
        try:
            from routes.routes_recuperacao import \
                cancelar_temporarias_aprovadas
            cancelar_temporarias_aprovadas(usuario["id"])
        except Exception:
            pass
    return jsonify({
        "ok": True,
        "token": token_acesso,
        "access_token": token_acesso,
        "troca_obrigatoria": troca_obrigatoria,
        "usuario": usuario,
        "redirect": "/entrar",
    }), 200


# ============================================================================
# Exigência da empresa (admin da empresa / administrador)
# ============================================================================
@dois_fatores_bp.route("/api/seguranca/exigencia",
                       methods=["POST", "OPTIONS"])
@login_required_api
def definir_exigencia():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    ctx = _ctx()
    role = (ctx.get("role") or "").upper()
    if role not in ROLES_PODEM_EXIGIR:
        return jsonify({
            "erro": "Só o administrador da empresa pode exigir a "
                    "verificação em 2 etapas."}), 403
    dados = _dados()
    exigir = dados.get("exigir") is True
    empresa_id = str(ctx.get("empresa_id") or "")
    if role in ROLES_ADM and dados.get("empresa_id"):
        empresa_id = str(dados["empresa_id"])
    if not empresa_id:
        return jsonify({
            "erro": "Empresa não identificada na sessão."}), 400
    try:
        prazo_dias = int(dados.get("prazo_dias") or 0)
    except (TypeError, ValueError):
        return jsonify({"erro": "Prazo inválido (dias)."}), 400
    if prazo_dias < 0 or prazo_dias > 90:
        return jsonify({
            "erro": "O prazo deve ser de 0 a 90 dias."}), 400
    aviso = str(dados.get("aviso") or "")[:300]
    prazo_ate = _agora() + timedelta(days=prazo_dias) if exigir else None
    try:
        with get_db() as conn, conn.cursor() as cur:
            garantir_tabelas(cur)
            cur.execute(
                "INSERT INTO public.dois_fatores_exigencias "
                "(empresa_id, exigir, prazo_ate, aviso, definido_por, "
                "definido_em, atualizado_em) "
                "VALUES (%s, %s, %s, %s, %s, now(), now()) "
                "ON CONFLICT (empresa_id) DO UPDATE SET "
                "exigir = EXCLUDED.exigir, prazo_ate = EXCLUDED.prazo_ate, "
                "aviso = EXCLUDED.aviso, "
                "definido_por = EXCLUDED.definido_por, "
                "definido_em = now(), atualizado_em = now()",
                (empresa_id, exigir, prazo_ate, aviso,
                 ctx.get("email")))
            _auditar(cur, ctx["usuario_id"], empresa_id,
                     ctx.get("email"),
                     "exigencia_definida" if exigir
                     else "exigencia_removida",
                     "empresa=%s prazo_dias=%d" % (empresa_id, prazo_dias))
            avaliada = df.avaliar_exigencia(
                _exigencia(cur, empresa_id), ativo=True)
            conn.commit()
    except Exception as e:
        return _erro_banco(e)
    return jsonify({
        "ok": True,
        "exigencia": _exigencia_publica(avaliada),
        "mensagem": (
            "Exigência registrada. Quem não ativar até o prazo entra "
            "em sessão restrita à tela de ativação." if exigir else
            "Exigência removida. A verificação em 2 etapas volta a "
            "ser opcional para a empresa."),
    }), 200
