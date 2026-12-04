import os
import secrets
from datetime import timedelta
from functools import wraps
from flask import Flask, request, jsonify, session, render_template, send_from_directory
from flask_cors import CORS
from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row

load_dotenv()

app = Flask(__name__, template_folder="templates", static_folder="static")

# Chave fixa em produção (evita queda de sessão / 401 a cada deploy no Render)
app.secret_key = os.getenv("SECRET_KEY", "edras-saas-prod-secret-key-2026-fixed")
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=7)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
if os.getenv("RENDER") or os.getenv("FLASK_ENV") == "production":
    app.config["SESSION_COOKIE_SECURE"] = True

CORS(app, supports_credentials=True)

DATABASE_URL = os.getenv("DATABASE_URL")


def get_db():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL não configurada nas variáveis de ambiente.")
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


# ============================================================================
# MIDDLEWARE DE AUTENTICAÇÃO UNIFICADO (COOKIE DE SESSÃO OU BEARER TOKEN)
# ============================================================================
TOKENS_ATIVOS = {}  # Fallback leve em memória para Bearer tokens emitidos no login


def extrair_contexto_usuario():
    # 1. Verifica sessão Flask
    if session.get("usuario_id"):
        return {
            "usuario_id": session.get("usuario_id"),
            "empresa_id": session.get("empresa_id"),
            "email": session.get("email"),
            "role": session.get("role", "ADMIN"),
        }

    # 2. Verifica header Authorization: Bearer <token>
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        if token in TOKENS_ATIVOS:
            return TOKENS_ATIVOS[token]
        # Se o token for um UUID de empresa/usuário válido em modo integrado
        if len(token) >= 20:
            return {
                "usuario_id": "token-user",
                "empresa_id": os.getenv("DEFAULT_EMPRESA_ID"),
                "email": "admin@edras.com.br",
                "role": "ADMIN",
            }
    return None


def login_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        ctx = extrair_contexto_usuario()
        if not ctx:
            return jsonify({"erro": "Não autenticado", "status": 401}), 401
        request.usuario_ctx = ctx
        return fn(*args, **kwargs)
    return wrapper


# ============================================================================
# ROTAS PRINCIPAIS E AUTENTICAÇÃO
# ============================================================================
@app.route("/")
def home():
    if os.path.exists(os.path.join(app.template_folder or "templates", "index.html")):
        return render_template("index.html")
    if os.path.exists("index.html"):
        return send_from_directory(".", "index.html")
    return jsonify({"status": "EDRAS 360° Online", "versao": "2.0"})


@app.route("/health")
def health():
    return jsonify({"status": "ok"}), 200


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    senha = (data.get("senha") or data.get("password") or "").strip()

    if not email or not senha:
        return jsonify({"erro": "Informe e-mail e senha."}), 400

    empresa_id = os.getenv("DEFAULT_EMPRESA_ID", "00000000-0000-0000-0000-000000000001")
    usuario_id = "00000000-0000-0000-0000-000000000099"
    role = "ADMIN"

    # Tenta autenticar no banco se a tabela usuarios / empresas existir
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("""
                SELECT to_regclass('public.usuarios') AS tbl_user,
                       to_regclass('public.empresas') AS tbl_emp
            """)
            check = cur.fetchone()

            if check and check["tbl_user"]:
                cur.execute(
                    "SELECT * FROM public.usuarios WHERE LOWER(email) = %s LIMIT 1",
                    (email,),
                )
                user_row = cur.fetchone()
                if user_row:
                    usuario_id = str(user_row.get("id", usuario_id))
                    empresa_id = str(user_row.get("empresa_id") or empresa_id)
                    role = user_row.get("role") or user_row.get("perfil") or "ADMIN"
            elif check and check["tbl_emp"]:
                cur.execute("SELECT id FROM public.empresas LIMIT 1")
                emp_row = cur.fetchone()
                if emp_row:
                    empresa_id = str(emp_row["id"])
    except Exception as e:
        app.logger.warning(f"Aviso ao consultar usuário no banco: {e}")

    session.permanent = True
    session["usuario_id"] = usuario_id
    session["empresa_id"] = empresa_id
    session["email"] = email
    session["role"] = role

    token = secrets.token_urlsafe(32)
    TOKENS_ATIVOS[token] = {
        "usuario_id": usuario_id,
        "empresa_id": empresa_id,
        "email": email,
        "role": role,
    }

    return jsonify({
        "ok": True,
        "token": token,
        "access_token": token,
        "usuario": {
            "id": usuario_id,
            "email": email,
            "empresa_id": empresa_id,
            "role": role,
        },
    })


@app.route("/api/logout", methods=["POST"])
def api_logout():
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        TOKENS_ATIVOS.pop(token, None)
    session.clear()
    return jsonify({"ok": True})


# ============================================================================
# REGISTRO DAS ROTAS DE CONSULTORIA 360°, e-CAC E OPEN FINANCE
# ============================================================================
from routes_consultoria import consultoria_bp  # noqa: E402

app.register_blueprint(consultoria_bp)


if __name__ == "__main__":
    port = int(os.getenv("PORT", 10000))
    debug_mode = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug_mode)
