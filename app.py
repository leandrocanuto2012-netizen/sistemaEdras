import base64
import hashlib
import json
import os
import secrets
from datetime import timedelta
from functools import wraps
from flask import Flask, request, jsonify, session, send_from_directory
from werkzeug.middleware.proxy_fix import ProxyFix
from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row

load_dotenv()

app = Flask(__name__, static_folder="static", static_url_path="/static")

# SECRET_KEY SEM fallback no código (falha fechado): a chave assina a
# sessão — um valor fixo conhecido permitiria forjar sessão de qualquer
# usuário, inclusive administrador. Sem a variável (ou com o antigo
# valor fixo/placeholder), o app NÃO sobe e o log diz exatamente o que
# conferir no Render (Environment -> SECRET_KEY, valor longo e
# aleatório; o render.yaml já pede generateValue). Quem já tem a
# variável configurada não é afetado.
_SECRET_KEY = (os.getenv("SECRET_KEY") or "").strip()
# SHA-256 do antigo fallback fixo que existia no código (não republicar
# o valor): se ele estiver no ambiente, é tratado como não configurado.
_DIGEST_FALLBACK_ANTIGO = (
    "d849cca54b12833a171c3acbbd8a6d954340166e5b8ab293063fce5e7827f576")
if (not _SECRET_KEY
        or hashlib.sha256(_SECRET_KEY.encode("utf-8")).hexdigest()
        == _DIGEST_FALLBACK_ANTIGO
        or _SECRET_KEY.lower().startswith(("troque", "change-me", "changeme"))):
    raise RuntimeError(
        "SECRET_KEY não configurada (ou com valor fixo/placeholder). "
        "Defina SECRET_KEY nas variáveis de ambiente do Render "
        "(Environment) com um valor longo e aleatório e reinicie o "
        "serviço. Sem ela o EDRAS 360 não sobe, por segurança.")
app.secret_key = _SECRET_KEY
if len(_SECRET_KEY) < 32:
    app.logger.warning(
        "SECRET_KEY curta (menos de 32 caracteres): troque por um valor "
        "longo e aleatório no Render; trocar invalida as sessões atuais.")

# Atrás do proxy do Render, confiar em UM salto de X-Forwarded-For/
# Proto para o IP real do cliente (rate limit/auditoria) e para saber
# que a requisição é HTTPS. Fora do Render, nenhum header é confiável.
if os.getenv("RENDER"):
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=7)
app.config["SESSION_COOKIE_HTTPONLY"] = True
if os.getenv("RENDER") or os.getenv("FLASK_ENV") == "production":
    # Producao (HTTPS): o Master abre o EDRAS embutido no dashboard do
    # ERP (origem assados.onrender.com), entao o cookie de sessao
    # precisa viajar na moldura: SameSite=None + Secure. A protecao
    # CSRF que o Lax dava e reposta pela trava de origem abaixo
    # (_trava_origem_csrf), que recusa escrita vinda de site estranho.
    app.config["SESSION_COOKIE_SAMESITE"] = "None"
    app.config["SESSION_COOKIE_SECURE"] = True
else:
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

DATABASE_URL = os.getenv("DATABASE_URL", "")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

TOKENS_ATIVOS = {}


def get_db():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL não configurada nas variáveis de ambiente do Render.")
    return psycopg.connect(
        DATABASE_URL, row_factory=dict_row,
        connect_timeout=5)


# CSP compatível com as telas atuais: elas usam script/style inline e
# handlers inline, e o painel carrega Chart.js do cdn.jsdelivr.net —
# por isso 'unsafe-inline' em script/style (retirar exige refatorar as
# telas). Mesmo assim a política trava o resto: nada de objeto/embed,
# base/form só na própria origem, conexão só na própria origem,
# imagem/fonte/mídia só próprias ou data:/blob: e só emoldura o
# EDRAS a própria origem e o dashboard do ERP do Master
# (assados.onrender.com) — nenhum outro site.
_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "media-src 'self' data: blob:; "
    "worker-src 'self'; "
    "manifest-src 'self'; "
    "frame-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'self' https://assados.onrender.com"
)

MENSAGEM_ERRO_INTERNO = "Erro interno. Tente novamente mais tarde."


def _aplicar_headers_seguranca(response):
    response.headers.setdefault("Content-Security-Policy", _CSP)
    # Sem X-Frame-Options: quem manda na moldura e o frame-ancestors
    # do CSP (propria origem + dashboard do ERP). SAMEORIGIN aqui
    # bloquearia o EDRAS embutido no ERP do Master.
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault(
        "Referrer-Policy", "strict-origin-when-cross-origin")
    # Microfone só na própria origem (reconhecimento de voz); câmera,
    # localização, pagamento e sensores desligados.
    response.headers.setdefault(
        "Permissions-Policy",
        "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
        "magnetometer=(), microphone=(self), payment=(), usb=()")
    if request.is_secure or os.getenv("RENDER"):
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains")
    return response


# Site público (landing): sem botão de voltar — ele é só das telas
# do sistema (entrar, painel/admin, portal e internas). Pedido do
# Leandro em 17/12/2026.
_CAMINHOS_SITE_PUBLICO = {"/", "/site", "/static/site.html"}


def _injetar_botao_voltar(response):
    # Layout compartilhado (static/layout.css) em toda tela HTML,
    # inclusive o site público: selo sem quebrar, topo sem lotar e
    # elementos fixos sem cobrir conteúdo (acerto de 17/12/2026).
    # Botão de voltar só nas telas do sistema: injeta o
    # static/voltar.js em toda resposta HTML 200 fora de /api e fora
    # do site público, sem precisar editar cada HTML (entrar, admin,
    # portal...). Qualquer falha aqui devolve a resposta original —
    # layout/botão nunca podem quebrar uma tela.
    try:
        if response.status_code != 200:
            return response
        if request.path.startswith("/api/"):
            return response
        if not (response.content_type or "").startswith("text/html"):
            return response
        # send_from_directory usa passthrough; desligar para poder ler
        # e reescrever o corpo.
        response.direct_passthrough = False
        corpo = response.get_data(as_text=True)
        mudou = False
        if "layout.css" not in corpo and "</head>" in corpo:
            corpo = corpo.replace(
                "</head>",
                '<link rel="stylesheet" href="/static/layout.css"></head>', 1)
            mudou = True
        if (request.path not in _CAMINHOS_SITE_PUBLICO
                and "voltar.js" not in corpo and "</body>" in corpo):
            # ÚLTIMO </body>, nunca o primeiro: o JS da tela monta
            # documentos de impressão (relatório/APIE) com "</body>"
            # dentro de string. Injetar ali fecha o <script> inline
            # no meio e o resto do código vaza como texto na tela,
            # derrubando o login (defeito de 24/12/2026).
            antes, sep, depois = corpo.rpartition("</body>")
            corpo = (antes
                     + '<script src="/static/voltar.js" defer></script>'
                     + sep + depois)
            mudou = True
        if mudou:
            response.set_data(corpo)
            response.headers.pop("Content-Length", None)
    except Exception:
        app.logger.warning("layout/voltar: injeção ignorada", exc_info=True)
    return response



# Trava CSRF por origem (2026-12-17): com o cookie de sessao
# SameSite=None em producao (para o EDRAS embutido no dashboard do
# ERP do Master), escrita vinda de site estranho e recusada aqui.
# Navegador moderno sempre manda Origin em POST/PUT/PATCH/DELETE;
# cliente servidor-a-servidor (ponte do ERP, parceiros) nao manda
# Origin e segue autenticado pelo segredo/chave de cada rota.
_ORIGENS_ESCRITA_OK = {
    "https://sistemaedras.onrender.com",
    "https://assados.onrender.com",
}


@app.before_request
def _trava_origem_csrf():
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origem = (request.headers.get("Origin") or "").strip().rstrip("/")
        if origem and origem not in _ORIGENS_ESCRITA_OK \
                and origem not in (f"https://{request.host}",
                                   f"http://{request.host}"):
            return jsonify({"erro": "origem nao autorizada"}), 403
    return None

@app.after_request
def adicionar_headers_cors(response):
    # Erro 500 nunca leva detalhe interno ao usuário (nem SQL, nem
    # caminho de arquivo, nem mensagem de exceção): o corpo original
    # vai só para o log do servidor e a resposta vira a mensagem
    # genérica. Vale para TODAS as rotas/blueprints, inclusive as que
    # ainda retornam str(e) com 500.
    if response.status_code == 500:
        try:
            detalhe = response.get_data(as_text=True)[:2000]
        except Exception:
            detalhe = "<corpo ilegível>"
        app.logger.error(
            "erro interno 500 em %s %s: %s",
            request.method, request.path, detalhe)
        if request.path.startswith("/api/"):
            response.set_data(json.dumps(
                {"erro": MENSAGEM_ERRO_INTERNO}, ensure_ascii=False))
            response.content_type = "application/json; charset=utf-8"
        else:
            response.set_data(
                "<!doctype html><html lang=\"pt-BR\"><meta charset=\"utf-8\">"
                "<title>EDRAS 360</title><p>" + MENSAGEM_ERRO_INTERNO + "</p>")
            response.content_type = "text/html; charset=utf-8"
        response.headers.pop("Content-Length", None)
    _aplicar_headers_seguranca(response)
    # Cache: API e HTML nunca guardados (dado velho nao pode virar
    # "carteira vazia"/tela antiga); JS/CSS revalidam sempre; icone
    # do PWA segue cacheavel. O service worker tambem e rede-primeiro.
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    elif (response.content_type or "").startswith("text/html"):
        response.headers["Cache-Control"] = "no-store"
    elif request.path == "/sw.js":
        response.headers["Cache-Control"] = "no-store"
    elif request.path.startswith("/static/") and request.path.endswith(
            (".js", ".css")):
        response.headers["Cache-Control"] = "no-cache"
    # CORS restrito: o front é servido pela mesma origem, então nenhum
    # cabeçalho é necessário para ele. Origens externas só entram quando
    # listadas em ALLOWED_ORIGINS (ex.: o site público em outro domínio).
    # Nunca refletir qualquer Origin com credenciais (isso permitia que
    # qualquer site lesse respostas autenticadas).
    origin = request.headers.get("Origin", "")
    permitidas = {
        o.strip()
        for o in os.getenv("ALLOWED_ORIGINS", "").split(",")
        if o.strip()
    }
    if origin and origin in permitidas:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    return _injetar_botao_voltar(response)


def extrair_contexto_usuario():
    if session.get("usuario_id"):
        return {
            "usuario_id": session.get("usuario_id"),
            "empresa_id": session.get("empresa_id"),
            "email": session.get("email"),
            # Sessão sem papel NUNCA é ADMIN (o padrão antigo era ADMIN).
            "role": session.get("role") or "CLIENTE",
            "troca_senha_obrigatoria": bool(
                session.get("troca_senha_obrigatoria")),
        }

    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        if token in TOKENS_ATIVOS:
            return TOKENS_ATIVOS[token]
        # NÃO existe mais "qualquer token com 20+ caracteres = ADMIN".
        # Token desconhecido não autentica ninguém.
    return None


# Sessão restrita: empresa exigiu 2FA, o prazo venceu e o usuário ainda
# não ativou. Ele entra só para ativar (rotas de segurança + sair +
# estado da sessão); o resto responde 403 até ativar. Quem não está
# sob exigência nunca cai aqui.
ROTAS_SESSAO_RESTRITA_2FA = (
    "/api/seguranca/", "/api/logout", "/api/saas/logout",
    "/api/saas/sessao",
)


def _sessao_restrita_2fa_bloqueia():
    if not session.get("dois_fatores_pendente"):
        return False
    return not request.path.startswith(ROTAS_SESSAO_RESTRITA_2FA)


# Troca de senha obrigatória no primeiro acesso (login criado pelo
# ADM ou senha temporária de recuperação): enquanto a flag estiver
# ativa na sessão/token, o servidor recusa o uso normal (403) e só
# libera a própria troca, o logout e a ativação do 2FA exigido.
ROTAS_TROCA_SENHA_OBRIGATORIA = (
    "/api/recuperacao/trocar-senha", "/api/saas/alterar-senha",
    "/api/logout", "/api/saas/logout", "/api/seguranca/",
)


def _troca_senha_obrigatoria_bloqueia(ctx):
    if not (ctx or {}).get("troca_senha_obrigatoria"):
        return False
    return not request.path.startswith(ROTAS_TROCA_SENHA_OBRIGATORIA)


def _resposta_troca_senha_obrigatoria():
    return jsonify({
        "erro": "Troque a senha inicial no primeiro acesso para "
                "continuar.",
        "erro_codigo": "troca-senha-obrigatoria",
        "troca_obrigatoria": True,
        "status": 403,
    }), 403


def limpar_troca_senha_obrigatoria(usuario_id):
    """Senha trocada: limpa a flag da sessão atual e dos tokens do
    usuário (a flag do banco é limpa pela rota de troca)."""
    session.pop("troca_senha_obrigatoria", None)
    for ctx_token in TOKENS_ATIVOS.values():
        if str(ctx_token.get("usuario_id") or "") == str(usuario_id):
            ctx_token["troca_senha_obrigatoria"] = False


def _resposta_sessao_restrita_2fa():
    return jsonify({
        "erro": "Sua empresa exige a verificação em 2 etapas. "
                "Ative em Segurança para continuar.",
        "dois_fatores_pendente": True,
        "redirect": "/seguranca",
        "status": 403,
    }), 403


def login_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if request.method == "OPTIONS":
            return jsonify({"ok": True}), 200
        ctx = extrair_contexto_usuario()
        if not ctx:
            return jsonify({"erro": "Não autenticado", "status": 401}), 401
        if _sessao_restrita_2fa_bloqueia():
            return _resposta_sessao_restrita_2fa()
        if _troca_senha_obrigatoria_bloqueia(ctx):
            return _resposta_troca_senha_obrigatoria()
        request.usuario_ctx = ctx
        return fn(*args, **kwargs)
    return wrapper


ROLES_ADM = {"ADMIN", "SUPERADMIN", "CONSULTOR"}


def admin_required_api(fn):
    """Só entra quem tem papel de administrador no banco (nunca o perfil
    escolhido na tela). Usado pelos endpoints de ADM, ex.: carteira-360."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if request.method == "OPTIONS":
            return jsonify({"ok": True}), 200
        ctx = extrair_contexto_usuario()
        if not ctx:
            return jsonify({"erro": "Não autenticado", "status": 401}), 401
        if (ctx.get("role") or "").upper() not in ROLES_ADM:
            return jsonify({"erro": "Acesso restrito ao administrador.", "status": 403}), 403
        if _sessao_restrita_2fa_bloqueia():
            return _resposta_sessao_restrita_2fa()
        if _troca_senha_obrigatoria_bloqueia(ctx):
            return _resposta_troca_senha_obrigatoria()
        request.usuario_ctx = ctx
        return fn(*args, **kwargs)
    return wrapper


def registrar_token(ctx):
    token = secrets.token_urlsafe(32)
    TOKENS_ATIVOS[token] = ctx
    return token


app.config["LOGIN_REQUIRED_API"] = login_required_api
app.config["ADMIN_REQUIRED_API"] = admin_required_api
app.config["GET_DB"] = get_db
app.config["REGISTRAR_TOKEN"] = registrar_token
app.config["LIMPAR_TROCA_SENHA_OBRIGATORIA"] = limpar_troca_senha_obrigatoria


@app.route("/")
def home():
    # A chamada do EDRAS mostra o site primeiro (static/site.html); o
    # login/área do cliente e do administrador ficam em /entrar, com os
    # botões "Entrar no EDRAS 360" e "Minha conta" no topo do site.
    caminho = os.path.join("static", "site.html")
    if os.path.exists(caminho):
        with open(caminho, "r", encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "text/html; charset=utf-8"}

    return jsonify({
        "status": "EDRAS 360° Online",
        "versao": "2.2",
        "aviso": "site.html não encontrado em static/site.html"
    }), 200


@app.route("/entrar")
def entrar():
    caminhos_possiveis = [
        os.path.join("static", "index.html"),
        os.path.join("templates", "index.html"),
        "index.html",
    ]
    for caminho in caminhos_possiveis:
        if os.path.exists(caminho):
            with open(caminho, "r", encoding="utf-8") as f:
                return f.read(), 200, {"Content-Type": "text/html; charset=utf-8"}

    return jsonify({
        "status": "EDRAS 360° Online",
        "versao": "2.2",
        "aviso": "index.html não encontrado em static/index.html"
    }), 200


@app.route("/site")
def site_publico():
    caminho = os.path.join("static", "site.html")
    if os.path.exists(caminho):
        with open(caminho, "r", encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "text/html; charset=utf-8"}
    return jsonify({"erro": "site.html não encontrado em static/site.html"}), 404


@app.route("/portal")
def portal():
    caminho = os.path.join("static", "portal.html")
    if os.path.exists(caminho):
        with open(caminho, "r", encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "text/html; charset=utf-8"}
    return jsonify({"erro": "portal.html não encontrado em static/portal.html"}), 404


@app.route("/contrato-adesao")
def contrato_adesao():
    caminho = os.path.join("static", "contrato-adesao.html")
    if os.path.exists(caminho):
        with open(caminho, "r", encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "text/html; charset=utf-8"}
    return jsonify({"erro": "contrato-adesao.html não encontrado em static/contrato-adesao.html"}), 404


# ===== APLICATIVO INSTALÁVEL (PWA) + TERMO DE ADESÃO =====
@app.route("/manifest.webmanifest")
def pwa_manifest():
    return send_from_directory("static", "manifest.webmanifest",
                               mimetype="application/manifest+json")


@app.route("/sw.js")
def pwa_service_worker():
    resposta = send_from_directory("static", "sw.js",
                                   mimetype="application/javascript")
    resposta.headers["Service-Worker-Allowed"] = "/"
    resposta.headers["Cache-Control"] = "no-cache"
    return resposta


@app.route("/offline.html")
def pwa_offline():
    return send_from_directory("static", "offline.html")


@app.route("/termo-adesao")
def termo_adesao_pagina():
    return send_from_directory("static", "termo-adesao.html")


@app.route("/pwa/icon-<tamanho>.png")
def pwa_icone(tamanho):
    from pwa_icons import ICONES
    b64 = ICONES.get(str(tamanho))
    if not b64:
        return jsonify({"erro": "Ícone não encontrado."}), 404
    return base64.b64decode(b64), 200, {
        "Content-Type": "image/png",
        "Cache-Control": "public, max-age=604800",
    }


@app.route("/api/termo-adesao/aceite", methods=["POST"])
def termo_adesao_aceite():
    if session.get("troca_senha_obrigatoria"):
        return _resposta_troca_senha_obrigatoria()
    # Aceite registrado por usuário logado (quem/quando/versão).
    # Sem login, 401 — o aceite local do aparelho sincroniza após o login.
    if not session.get("usuario_id") and not session.get("email"):
        return jsonify({"sucesso": False,
                        "erro": "Sessão inválida ou expirada. Faça login novamente."}), 401
    dados = request.get_json(silent=True) or {}
    if not isinstance(dados, dict) or not isinstance(dados.get("versao"), str):
        return jsonify({"sucesso": False,
                        "erro": "Informe a versão do termo aceita."}), 400
    versao = dados["versao"].strip()
    if not versao or len(versao) > 20:
        return jsonify({"sucesso": False,
                        "erro": "Informe a versão do termo aceita."}), 400
    aceite_em = dados.get("aceite_em")
    aceite_em = aceite_em.strip()[:40] if isinstance(aceite_em, str) and aceite_em.strip() else None
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS public.termo_adesao_aceites (
                        id BIGSERIAL PRIMARY KEY,
                        usuario_id TEXT,
                        email TEXT,
                        empresa_id TEXT,
                        versao TEXT NOT NULL,
                        aceite_em TEXT,
                        registrado_em TIMESTAMPTZ NOT NULL DEFAULT now()
                    )""")
                cur.execute("""
                    INSERT INTO public.termo_adesao_aceites
                        (usuario_id, email, empresa_id, versao, aceite_em)
                    SELECT %s, %s, %s, %s, %s
                    WHERE NOT EXISTS (
                        SELECT 1 FROM public.termo_adesao_aceites
                        WHERE email IS NOT DISTINCT FROM %s AND versao = %s)""",
                    (str(session.get("usuario_id") or "") or None,
                     session.get("email"),
                     str(session.get("empresa_id") or "") or None,
                     versao, aceite_em, session.get("email"), versao))
            conn.commit()
    except Exception:
        return jsonify({"sucesso": False,
                        "erro": "Não foi possível registrar o aceite agora. Tente novamente."}), 503
    return jsonify({"sucesso": True, "versao": versao}), 200


@app.route("/health")
def health():
    return jsonify({"status": "ok"}), 200


# Erros da API sempre em JSON e português (nunca a página HTML em inglês
# do Flask). Fora de /api, o comportamento padrão continua.
@app.errorhandler(404)
def erro_404(e):
    if request.path.startswith("/api/"):
        return jsonify({"erro": "Endereço não encontrado."}), 404
    return e


@app.errorhandler(405)
def erro_405(e):
    if request.path.startswith("/api/"):
        return jsonify({"erro": "Método não permitido neste endereço."}), 405
    return e


@app.errorhandler(500)
def erro_500(e):
    # Detalhe só no log do servidor; ao usuário, sempre o genérico.
    app.logger.exception("erro interno em %s", request.path)
    if request.path.startswith("/api/"):
        return jsonify({"erro": MENSAGEM_ERRO_INTERNO}), 500
    return ("<!doctype html><html lang=\"pt-BR\"><meta charset=\"utf-8\">"
            "<title>EDRAS 360</title><p>" + MENSAGEM_ERRO_INTERNO + "</p>"), 500


@app.route("/api/login", methods=["POST", "OPTIONS"])
def api_login():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200

    from services.validacao import ErroValidacao, corpo_json, texto

    try:
        data = corpo_json(request)
        email = texto(data, "email", max_len=254, rotulo="e-mail").lower()
        senha = texto(data, "senha", max_len=200, rotulo="senha") \
            or texto(data, "password", max_len=200, rotulo="senha")
    except ErroValidacao as e:
        corpo, status = e.resposta()
        return jsonify(corpo), status

    if not email or not senha:
        return jsonify({"erro": "Informe e-mail e senha."}), 400

    # Rate limit por IP/conta: força bruta trava com bloqueio
    # temporário e mensagem limpa (Retry-After), sem revelar se a
    # conta existe.
    from services.login_seguranca import (
        MENSAGEM_BLOQUEIO, MENSAGENS_BLOQUEIO, login_registrar_falha,
        login_registrar_sucesso, login_segundos_bloqueio, senha_confere)
    ip_cliente = request.remote_addr or "sem-ip"
    espera = login_segundos_bloqueio(ip_cliente, email)
    if espera:
        resp = jsonify({"erro": MENSAGEM_BLOQUEIO,
                        "mensagens": MENSAGENS_BLOQUEIO,
                        "retry_after": espera})
        resp.headers["Retry-After"] = str(espera)
        return resp, 429

    # Login genérico: vale para qualquer empresa e perfil — a senha é sempre
    # conferida contra o hash gravado no banco. Sem usuário, sem hash ou com
    # senha errada, não há sessão nem token (erro genérico, sem dizer o quê).
    if not DATABASE_URL:
        return jsonify({"erro": "Não foi possível validar o acesso. Tente novamente mais tarde."}), 503

    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM public.usuarios WHERE LOWER(email) = %s LIMIT 1", (email,))
            user_row = cur.fetchone()
    except Exception as e:
        app.logger.warning(f"Aviso ao consultar banco no login: {e}")
        return jsonify({"erro": "Não foi possível validar o acesso. Tente novamente mais tarde."}), 503

    senha_hash = (user_row or {}).get("senha_hash") or ""
    ativo = (user_row or {}).get("ativo")
    # senha_confere confere contra hash fictício quando a conta não
    # existe/não tem hash: mesmo tempo, mesmo erro genérico.
    senha_ok = senha_confere(senha_hash, senha)
    if not user_row or ativo is False or not senha_hash:
        login_registrar_falha(ip_cliente, email)
        return jsonify({"erro": "E-mail ou senha inválidos."}), 401
    usuario_id = str(user_row.get("id"))
    # Recuperação de senha: a senha temporária aprovada (hash guardado no
    # pedido, nunca o texto) vale como credencial alternativa enquanto o
    # pedido estiver APROVADO, sem uso e sem expirar — e o login devolve
    # troca_obrigatoria=true para o front abrir a tela de troca na hora.
    # Quem lembrou a senha entra normal e as temporárias pendentes são
    # canceladas. Erro genérico igual nos dois casos (não revela nada).
    # Import preguiçoso: sem o blueprint, o login segue como antes.
    # Login criado pelo ADM (ou conversão de lead) nasce com a flag
    # no banco: a senha inicial/temporária tem de ser trocada no
    # primeiro acesso, com o servidor recusando o uso normal até lá.
    troca_obrigatoria = bool(
        senha_ok and user_row.get("troca_senha_obrigatoria"))
    if senha_ok:
        pass  # temporárias só cancelam depois da 2ª etapa (se houver)
    else:
        try:
            from routes.routes_recuperacao import senha_temporaria_confere
            troca_obrigatoria = senha_temporaria_confere(usuario_id, senha)
        except Exception:
            troca_obrigatoria = False
        if not troca_obrigatoria:
            login_registrar_falha(ip_cliente, email)
            return jsonify({"erro": "E-mail ou senha inválidos."}), 401

    # Senha conferida: limpa os contadores de falha da conta.
    login_registrar_sucesso(ip_cliente, email)
    empresa_id = str(user_row.get("empresa_id") or "")
    # Sem role/perfil no banco o papel é CLIENTE — nunca ADMIN.
    role = user_row.get("role") or user_row.get("perfil") or "CLIENTE"

    # Verificação em 2 etapas: senha certa de quem ativou NÃO cria
    # sessão nem token — nasce um desafio pendente e a tela pede o
    # código. Sob exigência vencida sem 2FA, a sessão nasce restrita
    # à tela de ativação. Quem não ativou (e não está sob exigência
    # vencida) entra como hoje. Falha ao ler o estado do 2FA responde
    # 503 sem sessão: nunca pula a 2ª etapa em silêncio.
    try:
        from routes.routes_dois_fatores import decisao_apos_senha, \
            resposta_desafio
        decisao = decisao_apos_senha(user_row, email, role,
                                     troca_obrigatoria, "api_login")
    except Exception as e:
        app.logger.warning(f"Aviso ao conferir 2FA no login: {e}")
        return jsonify({"erro": "Não foi possível validar o acesso. Tente novamente mais tarde."}), 503
    if decisao["tipo"] == "desafio":
        session.clear()
        return jsonify(resposta_desafio(decisao)), 200

    if senha_ok:
        try:
            from routes.routes_recuperacao import cancelar_temporarias_aprovadas
            cancelar_temporarias_aprovadas(usuario_id)
        except Exception:
            pass

    session.clear()
    session.permanent = True
    session["usuario_id"] = usuario_id
    session["empresa_id"] = empresa_id
    session["email"] = email
    session["role"] = role
    if troca_obrigatoria:
        session["troca_senha_obrigatoria"] = True

    if decisao["tipo"] == "pendente":
        session["dois_fatores_pendente"] = True
        return jsonify({
            "ok": True,
            "token": None,
            "access_token": None,
            "dois_fatores_pendente": True,
            "exigencia": decisao["exigencia"],
            "redirect": "/seguranca",
            "troca_obrigatoria": troca_obrigatoria,
            "usuario": {
                "id": usuario_id,
                "email": email,
                "empresa_id": empresa_id,
                "role": role,
            },
        }), 200

    token = registrar_token({
        "usuario_id": usuario_id,
        "empresa_id": empresa_id,
        "email": email,
        "role": role,
        "troca_senha_obrigatoria": troca_obrigatoria,
    })

    resposta = {
        "ok": True,
        "token": token,
        "access_token": token,
        "troca_obrigatoria": troca_obrigatoria,
        "usuario": {
            "id": usuario_id,
            "email": email,
            "empresa_id": empresa_id,
            "role": role,
        },
    }
    if decisao["tipo"] == "aviso":
        resposta["dois_fatores_aviso"] = decisao["exigencia"]
    return jsonify(resposta), 200


@app.route("/api/logout", methods=["POST"])
def api_logout():
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        TOKENS_ATIVOS.pop(auth_header.split(" ", 1)[1].strip(), None)
    session.clear()
    return jsonify({"ok": True}), 200


try:
    from routes.routes_consultoria import consultoria_bp
    app.register_blueprint(consultoria_bp)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_consultoria: {e}")

try:
    from routes.routes_planejamento import planejamento_bp
    app.register_blueprint(planejamento_bp)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_planejamento: {e}")

try:
    # Parceiros Pay e Investimentos/Corretores: ADM cria usuario do
    # parceiro, escolhe carteira so com LGPD de ofertas, libera apos a
    # compra com senha do ADM; parceiro ve so dados minimizados do tipo
    # dele, registra oferta/indicacao e revogacao trava na hora.
    from routes.routes_parceiros import parceiros_bp
    app.register_blueprint(parceiros_bp)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_parceiros: {e}")

try:
    # API SaaS em produção (psycopg): registro, login, sessão, planos,
    # alteração de senha, ativação do Pix Automático e webhook do
    # Mercado Pago. O blueprint SQLAlchemy antigo de services/saas.py
    # NÃO é registrado (camada morta).
    from routes.routes_saas import saas_bp
    app.register_blueprint(saas_bp)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_saas: {e}")

try:
    # Recuperação de senha (admin-mediated, sem e-mail): pedido público,
    # aprovação pelo admin, senha temporária e troca obrigatória.
    from routes.routes_recuperacao import recuperacao_bp
    app.register_blueprint(recuperacao_bp)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_recuperacao: {e}")

try:
    # Aceite LGPD da empresa (aba Termo & Auditoria LGPD): so a conta
    # da propria empresa registra/revoga; ADM inspecionando consulta
    # o status/log em somente leitura e a rota recusa o registro dele.
    from routes.routes_lgpd import lgpd_bp
    app.register_blueprint(lgpd_bp)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_lgpd: {e}")

try:
    # Confiabilidade do relatório 360 (Bronze/Prata/Ouro): nível
    # calculado pelas fontes só vira efetivo após termo LGPD novo da
    # elevação + validação do administrador no Console ADM.
    from routes.routes_confiabilidade import confiabilidade_bp
    app.register_blueprint(confiabilidade_bp)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_confiabilidade: {e}")

try:
    # APIE — Análise do Perfil do Investidor Empresário: ao habilitar
    # o EDRAS 360°, o cliente responde o perfil (todos os segmentos);
    # sem APIE vigente o diagnóstico fica incompleto, sem
    # recomendação de investimento e sem rating.
    from routes.routes_apie import apie_bp
    app.register_blueprint(apie_bp)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_apie: {e}")

try:
    # Configurações da LcAdvisory (CNPJ e links): o admin preenche no
    # painel e o sistema salva; o site e o contrato leem em público.
    from routes.routes_configuracoes import configuracoes_bp
    app.register_blueprint(configuracoes_bp)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_configuracoes: {e}")

try:
    # Contador de visitas privado das páginas públicas (site, entrar,
    # contrato e termo): sem IP, sem cookie e sem rastrear usuário —
    # só data/hora, página, domínio de origem e dispositivo resumido,
    # na tabela chave-valor existente, com cap. Leitura só no admin
    # (GET /api/admin/visitas). Falha do contador nunca quebra a página.
    from routes.routes_visitas import visitas_bp
    app.register_blueprint(visitas_bp)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_visitas: {e}")

try:
    # Bot de WhatsApp Business (Cloud API da Meta): webhook de
    # verificação e recebimento de mensagens, roteiro de qualificação
    # (necessidade -> horário -> nome/empresa) e aviso ao admin por
    # template. O bot não envia nada sem as credenciais configuradas.
    from routes.routes_whatsapp import whatsapp_bp
    app.register_blueprint(whatsapp_bp)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_whatsapp: {e}")

try:
    # Ponte autorizada LcA-ERP -> EDRAS 360°: o consultor busca o
    # resumo da empresa que autorizou no painel do ERP e recebe o
    # diagnóstico montado na hora (o resumo não é gravado; só o
    # metadado mínimo data/empresa/score vai ao registro do
    # Administrador Geral). Sem PONTE_EDRAS_SECRET, a rota responde
    # que a ponte está desligada.
    from routes.routes_ponte_erp import ponte_erp_bp
    app.register_blueprint(ponte_erp_bp)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_ponte_erp: {e}")

try:
    # Administrador Geral / Ecossistema LcA Dash AI: visão única do
    # admin (empresas/clientes, leads por status, diagnósticos
    # gerados, estado da ponte por empresa vinculada fail-closed e
    # visitas agregadas) em GET /api/admin/ecossistema, só
    # ADMIN/SUPERADMIN/CONSULTOR. Score da ponte só com opt-in ativo.
    from routes.routes_admin_geral import admin_geral_bp
    app.register_blueprint(admin_geral_bp)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_admin_geral: {e}")


try:
    # Conector para IAs e ferramentas: o cliente/admin gera uma chave
    # própria (mostrada uma vez, guardada só como hash) com escopo
    # somente leitura do diagnóstico/relatório da própria empresa;
    # revogar um ou todos corta na hora, com auditoria de uso/gestão.
    # Webhooks de saída assinados (HMAC, anti-SSRF, fila com retry):
    # o worker periódico varre assinaturas vencendo/vencidas e drena
    # a fila persistida; sem DATABASE_URL ele nem sobe.
    from routes.routes_conector_ia import (
        conector_ia_bp, iniciar_worker_webhooks)
    app.register_blueprint(conector_ia_bp)
    if DATABASE_URL:
        iniciar_worker_webhooks(get_db)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_conector_ia: {e}")


try:
    # Configuração de notificações (e-mail e celular/WhatsApp):
    # preferência por usuário/empresa com opt-in, eventos escolhidos
    # e tentativa registrada com motivo quando o canal não está
    # configurado — nunca finge envio.
    from routes.routes_notificacoes import notificacoes_bp
    app.register_blueprint(notificacoes_bp)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_notificacoes: {e}")

try:
    # Verificação em 2 etapas (2FA): TOTP + código por e-mail (só com
    # SMTP) + códigos de recuperação; desafio no login sem sessão até
    # a 2ª etapa e exigência da empresa com prazo.
    from routes.routes_dois_fatores import dois_fatores_bp
    app.register_blueprint(dois_fatores_bp)
except Exception as e:
    app.logger.error(f"Falha ao registrar routes_dois_fatores: {e}")

try:
    # Bootstrap seguro do administrador: só age se ADMIN_BOOTSTRAP_EMAIL
    # e ADMIN_BOOTSTRAP_SENHA estiverem no ambiente (senha 12+); cria ou
    # reseta o SUPERADMIN na subida, idempotente, sem logar a senha.
    # Sem as variáveis, nada acontece. Apagar a senha do Render depois
    # de entrar. Falha aqui nunca derruba o app.
    from services.bootstrap_admin import executar_bootstrap_admin
    if DATABASE_URL:
        executar_bootstrap_admin(get_db, app.logger)
except Exception as e:
    app.logger.warning(f"Bootstrap admin não executado: {e}")


if __name__ == "__main__":
    port = int(os.getenv("PORT", 10000))
    debug_mode = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug_mode)
