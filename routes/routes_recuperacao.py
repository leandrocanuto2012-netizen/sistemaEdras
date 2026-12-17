"""Blueprint EDRAS 360° — Recuperação de senha (admin-mediated, sem e-mail).

Fluxo aprovado:
  1. Quem perdeu a senha pede recuperação em /entrar ("Esqueci a senha ou
     o e-mail") -> POST /api/public/esqueci-senha {email}. A resposta é
     SEMPRE genérica — nunca revela se o e-mail existe. Limite: 1 pedido
     por e-mail a cada 15 min (e nunca dois PENDENTES para o mesmo e-mail).
  2. O admin (ADMIN/SUPERADMIN/CONSULTOR) lista os pedidos em
     /static/admin.html e aprova ou recusa. Ao aprovar, o sistema gera
     uma senha temporária, grava SÓ o hash (nunca o texto) e devolve a
     senha UMA VEZ na resposta do admin, para ele enviar ao cliente no
     WhatsApp. A temporária expira em 24h e só vale até a troca.
  3. O cliente entra com a temporária; o login devolve
     troca_obrigatoria=true e o front abre a tela de troca. Depois da
     troca, o pedido vira USADO e o login volta ao normal.

Decisão de desenho: a senha temporária NÃO substitui a senha atual do
usuário. O hash dela fica na linha do pedido (recuperacao_senha.
senha_temporaria_hash) e o login aceita a temporária como credencial
alternativa enquanto o pedido estiver APROVADO, sem uso e sem expirar.
Assim, quem lembrar a senha antiga continua entrando com ela, e se a
temporária expirar sem uso, nada muda na conta. Só o hash é guardado,
nunca o texto da senha temporária.
"""

import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps

import psycopg
from flask import Blueprint, current_app, jsonify, request
from psycopg.rows import dict_row
from werkzeug.security import check_password_hash, generate_password_hash

from services.validacao import ErroValidacao, corpo_json, email_valido, senha_texto

recuperacao_bp = Blueprint("recuperacao", __name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
LIMITE_REPETICAO_MINUTOS = 15
VALIDADE_TEMPORARIA_HORAS = 24
SENHA_MINIMA = 8

MENSAGEM_GENERICA = (
    "Se o e-mail estiver cadastrado, seu pedido foi registrado e o "
    "administrador vai te atender."
)

DDL_RECUPERACAO_SENHA = """
CREATE TABLE IF NOT EXISTS public.recuperacao_senha (
    id SERIAL PRIMARY KEY,
    email VARCHAR(160) NOT NULL,
    usuario_id INTEGER NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDENTE',
    senha_temporaria_hash VARCHAR(255) NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    aprovado_em TIMESTAMPTZ NULL,
    aprovado_por VARCHAR(160) NULL,
    expira_em TIMESTAMPTZ NULL,
    usado_em TIMESTAMPTZ NULL
);
CREATE INDEX IF NOT EXISTS idx_recuperacao_email_criado
    ON public.recuperacao_senha (email, criado_em DESC);
CREATE INDEX IF NOT EXISTS idx_recuperacao_usuario_status
    ON public.recuperacao_senha (usuario_id, status);
"""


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


def admin_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_fn = current_app.config.get("ADMIN_REQUIRED_API")
        if auth_fn:
            return auth_fn(fn)(*args, **kwargs)
        return login_required_api(fn)(*args, **kwargs)
    return wrapper


def _ctx():
    return getattr(request, "usuario_ctx", None) or {}


def _garantir_tabela(cur):
    """Cria a tabela na primeira chamada (idempotente). O arquivo
    sql/06-recuperacao-senha.sql tem o mesmo DDL para rodar manual."""
    cur.execute(DDL_RECUPERACAO_SENHA)


def _expirar_vencidos(cur):
    cur.execute(
        "UPDATE public.recuperacao_senha SET status = 'EXPIRADO' "
        "WHERE status = 'APROVADO' AND usado_em IS NULL AND expira_em < now()"
    )


def _iso(valor):
    if valor is None:
        return None
    try:
        return valor.isoformat()
    except Exception:
        return str(valor)


def _serializar_pedido(row):
    return {
        "id": row.get("id"),
        "email": row.get("email"),
        "usuario_id": row.get("usuario_id"),
        "usuario_nome": row.get("usuario_nome"),
        "status": row.get("status"),
        "criado_em": _iso(row.get("criado_em")),
        "aprovado_em": _iso(row.get("aprovado_em")),
        "aprovado_por": row.get("aprovado_por"),
        "expira_em": _iso(row.get("expira_em")),
        "usado_em": _iso(row.get("usado_em")),
    }


def _gerar_senha_temporaria():
    # Mesmo formato da senha temporária de criação de conta (contrato).
    return secrets.token_urlsafe(9)


# ============================================================================
# PEDIDO PÚBLICO — "Esqueci a senha ou o e-mail" (sem login)
# ============================================================================
@recuperacao_bp.route("/api/public/esqueci-senha", methods=["POST", "OPTIONS"])
def esqueci_senha_publico():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200

    try:
        data = corpo_json(request)
        email = email_valido(data)
    except ErroValidacao as e:
        corpo, status = e.resposta()
        return jsonify(corpo), status

    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabela(cur)
            # Limite anti-spam: 1 pedido por e-mail a cada 15 min. A
            # resposta é a mesma genérica — não revela se já havia pedido.
            cur.execute(
                "SELECT id FROM public.recuperacao_senha "
                "WHERE LOWER(email) = %s "
                "AND criado_em > now() - interval '15 minutes' "
                "ORDER BY criado_em DESC LIMIT 1",
                (email,),
            )
            if cur.fetchone():
                return jsonify({"ok": True, "mensagem": MENSAGEM_GENERICA}), 200
            # Já existe pedido pendente para este e-mail: não duplica.
            cur.execute(
                "SELECT id FROM public.recuperacao_senha "
                "WHERE LOWER(email) = %s AND status = 'PENDENTE' LIMIT 1",
                (email,),
            )
            if cur.fetchone():
                return jsonify({"ok": True, "mensagem": MENSAGEM_GENERICA}), 200

            cur.execute(
                "SELECT id, ativo FROM public.usuarios WHERE LOWER(email) = %s LIMIT 1",
                (email,),
            )
            user = cur.fetchone()
            if user and user.get("ativo") is not False:
                cur.execute(
                    "INSERT INTO public.recuperacao_senha (email, usuario_id, status) "
                    "VALUES (%s, %s, 'PENDENTE')",
                    (email, user["id"]),
                )
            else:
                # E-mail desconhecido ou inativo: registra só para o
                # rate limit (status IGNORADO nunca aparece ao admin).
                cur.execute(
                    "INSERT INTO public.recuperacao_senha (email, usuario_id, status) "
                    "VALUES (%s, NULL, 'IGNORADO')",
                    (email,),
                )
            conn.commit()
    except RuntimeError:
        return jsonify({"erro": "Não foi possível registrar o pedido. Tente novamente mais tarde."}), 503
    except Exception as e:
        current_app.logger.warning(f"recuperacao: esqueci-senha falhou: {e}")
        return jsonify({"erro": "Não foi possível registrar o pedido. Tente novamente mais tarde."}), 503

    return jsonify({"ok": True, "mensagem": MENSAGEM_GENERICA}), 200


# ============================================================================
# ADMIN — listar pedidos (pendentes primeiro, depois o histórico)
# ============================================================================
@recuperacao_bp.route("/api/admin/recuperacao-senha", methods=["GET", "OPTIONS"])
@admin_required_api
def listar_recuperacao():
    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabela(cur)
            _expirar_vencidos(cur)
            conn.commit()
            cur.execute(
                """
                SELECT r.id, r.email, r.usuario_id, r.status, r.criado_em,
                       r.aprovado_em, r.aprovado_por, r.expira_em, r.usado_em,
                       u.nome AS usuario_nome
                FROM public.recuperacao_senha r
                LEFT JOIN public.usuarios u ON u.id = r.usuario_id
                WHERE r.status <> 'IGNORADO'
                ORDER BY
                  CASE WHEN r.status = 'PENDENTE' THEN 0 ELSE 1 END,
                  r.criado_em DESC
                LIMIT 100
                """
            )
            pedidos = [_serializar_pedido(row) for row in cur.fetchall()]
    except RuntimeError:
        return jsonify({"erro": "Banco de dados indisponível."}), 503
    except Exception as e:
        current_app.logger.warning(f"recuperacao: listar falhou: {e}")
        return jsonify({"erro": "Não foi possível listar os pedidos."}), 500

    return jsonify({"ok": True, "pedidos": pedidos}), 200


# ============================================================================
# ADMIN — aprovar (gera a temporária, devolve UMA VEZ) / recusar
# ============================================================================
@recuperacao_bp.route(
    "/api/admin/recuperacao-senha/<int:pedido_id>/aprovar",
    methods=["POST", "OPTIONS"],
)
@admin_required_api
def aprovar_recuperacao(pedido_id):
    ctx = _ctx()
    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabela(cur)
            _expirar_vencidos(cur)
            cur.execute(
                "SELECT id, email, usuario_id, status FROM public.recuperacao_senha "
                "WHERE id = %s",
                (pedido_id,),
            )
            pedido = cur.fetchone()
            if not pedido:
                return jsonify({"erro": "Pedido não encontrado."}), 404
            if pedido["status"] != "PENDENTE":
                return jsonify({"erro": f"Pedido já está {pedido['status']}."}), 400
            if not pedido.get("usuario_id"):
                return jsonify({"erro": "Pedido sem usuário vinculado."}), 400

            # Uma temporária ativa por usuário: as anteriores expiram.
            cur.execute(
                "UPDATE public.recuperacao_senha SET status = 'EXPIRADO' "
                "WHERE usuario_id = %s AND status = 'APROVADO'",
                (pedido["usuario_id"],),
            )
            senha_temporaria = _gerar_senha_temporaria()
            expira = datetime.now(timezone.utc) + timedelta(hours=VALIDADE_TEMPORARIA_HORAS)
            cur.execute(
                "UPDATE public.recuperacao_senha "
                "SET status = 'APROVADO', senha_temporaria_hash = %s, "
                "aprovado_em = now(), aprovado_por = %s, expira_em = %s "
                "WHERE id = %s",
                (
                    generate_password_hash(senha_temporaria),
                    (ctx.get("email") or ""),
                    expira,
                    pedido_id,
                ),
            )
            conn.commit()
    except RuntimeError:
        return jsonify({"erro": "Banco de dados indisponível."}), 503
    except Exception as e:
        current_app.logger.warning(f"recuperacao: aprovar falhou: {e}")
        return jsonify({"erro": "Não foi possível aprovar o pedido."}), 500

    # A senha temporária aparece SOMENTE nesta resposta ao admin.
    return jsonify({
        "ok": True,
        "senha_temporaria": senha_temporaria,
        "mensagem": (
            "Senha temporária gerada. Envie-a ao cliente no WhatsApp — "
            "ela expira em 24h e só vale até a troca."
        ),
    }), 200


@recuperacao_bp.route(
    "/api/admin/recuperacao-senha/<int:pedido_id>/recusar",
    methods=["POST", "OPTIONS"],
)
@admin_required_api
def recusar_recuperacao(pedido_id):
    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabela(cur)
            cur.execute(
                "SELECT id, status FROM public.recuperacao_senha WHERE id = %s",
                (pedido_id,),
            )
            pedido = cur.fetchone()
            if not pedido:
                return jsonify({"erro": "Pedido não encontrado."}), 404
            if pedido["status"] != "PENDENTE":
                return jsonify({"erro": f"Pedido já está {pedido['status']}."}), 400
            cur.execute(
                "UPDATE public.recuperacao_senha SET status = 'RECUSADO' WHERE id = %s",
                (pedido_id,),
            )
            conn.commit()
    except RuntimeError:
        return jsonify({"erro": "Banco de dados indisponível."}), 503
    except Exception as e:
        current_app.logger.warning(f"recuperacao: recusar falhou: {e}")
        return jsonify({"erro": "Não foi possível recusar o pedido."}), 500

    return jsonify({"ok": True, "mensagem": "Pedido recusado."}), 200


# ============================================================================
# TROCA OBRIGATÓRIA — cliente logado com a temporária
# ============================================================================
@recuperacao_bp.route("/api/recuperacao/trocar-senha", methods=["POST", "OPTIONS"])
@login_required_api
def trocar_senha_recuperacao():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200

    ctx = _ctx()
    usuario_id_txt = str(ctx.get("usuario_id") or "").strip()
    try:
        usuario_id = int(usuario_id_txt or "0")
    except (TypeError, ValueError):
        usuario_id = 0
    if not usuario_id_txt:
        return jsonify({"ok": False, "erro": "Não autenticado."}), 401

    try:
        data = corpo_json(request)
        senha_nova = senha_texto(data, "senha_nova", rotulo="nova senha")
    except ErroValidacao as e:
        corpo, status = e.resposta()
        corpo["ok"] = False
        return jsonify(corpo), status
    if len(senha_nova) < SENHA_MINIMA:
        return jsonify({"ok": False, "erro": "A nova senha deve ter no mínimo 8 caracteres."}), 400

    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabela(cur)
            _expirar_vencidos(cur)
            cur.execute(
                "SELECT id FROM public.recuperacao_senha "
                "WHERE usuario_id = %s AND status = 'APROVADO' "
                "AND usado_em IS NULL AND expira_em > now() LIMIT 1",
                (usuario_id,),
            )
            pedido = cur.fetchone() if usuario_id else None
            # Primeiro acesso do login criado pelo ADM: a flag no
            # usuário também autoriza (e exige) esta troca, mesmo sem
            # pedido de recuperação.
            cur.execute(
                "ALTER TABLE public.usuarios ADD COLUMN IF NOT EXISTS "
                "troca_senha_obrigatoria BOOLEAN NOT NULL DEFAULT FALSE")
            cur.execute(
                "SELECT troca_senha_obrigatoria FROM public.usuarios "
                "WHERE id::text = %s LIMIT 1", (usuario_id_txt,))
            linha = cur.fetchone()
            primeiro_acesso = bool(
                linha and linha.get("troca_senha_obrigatoria"))
            if not pedido and not primeiro_acesso:
                return jsonify({"ok": False, "erro": "Nenhuma troca de senha obrigatória pendente."}), 400
            cur.execute(
                "UPDATE public.usuarios SET senha_hash = %s, "
                "troca_senha_obrigatoria = FALSE WHERE id::text = %s",
                (generate_password_hash(senha_nova), usuario_id_txt),
            )
            if pedido:
                cur.execute(
                    "UPDATE public.recuperacao_senha "
                    "SET status = 'USADO', usado_em = now() WHERE id = %s",
                    (pedido["id"],),
                )
            conn.commit()
    except RuntimeError:
        return jsonify({"ok": False, "erro": "Banco de dados indisponível."}), 503
    except Exception as e:
        current_app.logger.warning(f"recuperacao: trocar-senha falhou: {e}")
        return jsonify({"ok": False, "erro": "Não foi possível trocar a senha."}), 500

    limpar = current_app.config.get("LIMPAR_TROCA_SENHA_OBRIGATORIA")
    if limpar:
        limpar(usuario_id_txt)
    return jsonify({"ok": True, "mensagem": "Senha alterada com sucesso."}), 200


# ============================================================================
# LOGIN — usado por app.py (api_login): a temporária é credencial
# alternativa enquanto o pedido estiver APROVADO, sem uso e sem expirar.
# Nunca levanta exceção: sem tabela ou sem pedido, devolve False.
# ============================================================================
def senha_temporaria_confere(usuario_id, senha):
    if not senha:
        return False
    try:
        uid = int(str(usuario_id))
    except (TypeError, ValueError):
        return False
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT senha_temporaria_hash FROM public.recuperacao_senha "
                "WHERE usuario_id = %s AND status = 'APROVADO' "
                "AND usado_em IS NULL AND expira_em > now()",
                (uid,),
            )
            for row in cur.fetchall():
                try:
                    if check_password_hash(row.get("senha_temporaria_hash") or "", senha):
                        return True
                except Exception:
                    continue
    except Exception:
        return False
    return False


def cancelar_temporarias_aprovadas(usuario_id):
    """O usuário lembrou a senha e entrou com ela: as temporárias
    aprovadas pendentes não fazem mais sentido. Best-effort."""
    try:
        uid = int(str(usuario_id))
    except (TypeError, ValueError):
        return
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE public.recuperacao_senha SET status = 'CANCELADO' "
                "WHERE usuario_id = %s AND status = 'APROVADO' AND usado_em IS NULL",
                (uid,),
            )
            conn.commit()
    except Exception:
        return


def marcar_recuperacao_usada(usuario_id):
    """Troca feita pela rota normal (/api/saas/alterar-senha) com a
    temporária: o pedido sai de APROVADO para USADO, para o login não
    exigir a troca de novo. Best-effort, conexão própria."""
    try:
        uid = int(str(usuario_id))
    except (TypeError, ValueError):
        return
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE public.recuperacao_senha "
                "SET status = 'USADO', usado_em = now() "
                "WHERE usuario_id = %s AND status = 'APROVADO' AND usado_em IS NULL",
                (uid,),
            )
            conn.commit()
    except Exception:
        return
