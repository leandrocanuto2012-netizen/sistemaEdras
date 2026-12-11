"""Blueprint EDRAS 360° — Configurações da LcAdvisory (CNPJ e links).

O admin preenche no painel (/static/admin.html) e o sistema salva:
  - cnpj_lcadvisory: CNPJ da LcAdvisory — aparece no contrato de adesão
    (/contrato-adesao), no lugar do placeholder [PREENCHER].
  - link_facebook / link_linkedin / link_franq: links das redes/parceiro
    — as logos da faixa "Comece pelo diagnóstico" do site viram links
    para essas URLs (nova aba). Link vazio = logo sem link, como hoje.

Armazenamento: tabela chave-valor `configuracoes_sistema` (modelo
ConfiguracaoSistema em models/models.py, migração sql/07, e CREATE
TABLE IF NOT EXISTS preguiçoso aqui — a tabela se cria sozinha no
primeiro uso, sem migração manual em produção). Mesmo padrão da
recuperação de senha (routes_recuperacao.py).

Segurança: escrita e leitura completa só para admin; a leitura pública
(GET /api/public/configuracoes) devolve só esses 4 campos — CNPJ é dado
público da empresa (ele vai para o contrato) e os links são públicos.
Nada sensível é exposto.
"""

import os
import re
from functools import wraps

import psycopg
from flask import Blueprint, current_app, jsonify, request
from psycopg.rows import dict_row

configuracoes_bp = Blueprint("configuracoes", __name__)

CAMPOS = ("cnpj_lcadvisory", "link_facebook", "link_linkedin", "link_franq")
CAMPOS_LINKS = ("link_facebook", "link_linkedin", "link_franq")
VALOR_MAX = 500

DDL_CONFIGURACOES = """
CREATE TABLE IF NOT EXISTS public.configuracoes_sistema (
    chave VARCHAR(60) PRIMARY KEY,
    valor TEXT NULL,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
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


def _garantir_tabela(cur):
    """Cria a tabela na primeira chamada (idempotente). O arquivo
    sql/07-configuracoes-sistema.sql tem o mesmo DDL para rodar manual."""
    cur.execute(DDL_CONFIGURACOES)


def _so_digitos(valor):
    return re.sub(r"\D", "", valor or "")


def _formatar_cnpj(digitos):
    """12.345.678/0001-90. Vazio continua vazio."""
    d = _so_digitos(digitos)
    if not d:
        return ""
    if len(d) != 14:
        return d
    return f"{d[0:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:14]}"


def _validar_cnpj(valor):
    """CNPJ: vazio (limpa o campo) ou exatamente 14 dígitos. Texto sem
    nenhum dígito não é "vazio" — é inválido. Devolve os dígitos ou
    levanta ValueError com a mensagem para o admin."""
    raw = (valor or "").strip()
    if not raw:
        return ""
    d = _so_digitos(raw)
    if len(d) != 14:
        raise ValueError("O CNPJ precisa ter 14 dígitos.")
    return d


def _validar_link(valor):
    """Link: vazio (logo sem link) ou começando com http:// ou https://."""
    v = (valor or "").strip()
    if not v:
        return ""
    if len(v) > VALOR_MAX:
        raise ValueError("O link é muito longo (máximo de 500 caracteres).")
    if not (v.startswith("http://") or v.startswith("https://")):
        raise ValueError("O link precisa começar com http:// ou https://.")
    return v


def _ler_todas(cur):
    cur.execute("SELECT chave, valor FROM public.configuracoes_sistema")
    valores = {chave: "" for chave in CAMPOS}
    for row in cur.fetchall():
        if row["chave"] in valores:
            valores[row["chave"]] = row["valor"] or ""
    return valores


# ============================================================================
# ADMIN — ler e gravar as configurações
# ============================================================================
@configuracoes_bp.route("/api/admin/configuracoes", methods=["GET", "OPTIONS"])
@admin_required_api
def ler_configuracoes_admin():
    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabela(cur)
            valores = _ler_todas(cur)
    except RuntimeError:
        return jsonify({"erro": "Banco de dados indisponível."}), 503
    except Exception as e:
        current_app.logger.warning(f"configuracoes: ler (admin) falhou: {e}")
        return jsonify({"erro": "Não foi possível carregar as configurações."}), 500

    # No admin, o CNPJ vai como dígitos (o front formata para exibir).
    return jsonify({"ok": True, "configuracoes": valores}), 200


@configuracoes_bp.route("/api/admin/configuracoes", methods=["POST", "OPTIONS"])
@admin_required_api
def salvar_configuracoes_admin():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200

    data = request.get_json(silent=True) or {}
    novos = {}
    try:
        if "cnpj_lcadvisory" in data:
            novos["cnpj_lcadvisory"] = _validar_cnpj(data.get("cnpj_lcadvisory"))
        for campo in CAMPOS_LINKS:
            if campo in data:
                novos[campo] = _validar_link(data.get(campo))
    except ValueError as e:
        return jsonify({"erro": str(e)}), 400

    if not novos:
        return jsonify({"erro": "Nenhum campo para salvar."}), 400

    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabela(cur)
            for chave, valor in novos.items():
                cur.execute(
                    "INSERT INTO public.configuracoes_sistema (chave, valor, atualizado_em) "
                    "VALUES (%s, %s, now()) "
                    "ON CONFLICT (chave) DO UPDATE "
                    "SET valor = EXCLUDED.valor, atualizado_em = now()",
                    (chave, valor),
                )
            conn.commit()
            valores = _ler_todas(cur)
    except RuntimeError:
        return jsonify({"erro": "Banco de dados indisponível."}), 503
    except Exception as e:
        current_app.logger.warning(f"configuracoes: salvar falhou: {e}")
        return jsonify({"erro": "Não foi possível salvar as configurações."}), 500

    return jsonify({
        "ok": True,
        "mensagem": "Configurações salvas.",
        "configuracoes": valores,
    }), 200


# ============================================================================
# PÚBLICO — só o que o site e o contrato precisam (links + CNPJ formatado)
# ============================================================================
@configuracoes_bp.route("/api/public/configuracoes", methods=["GET", "OPTIONS"])
def ler_configuracoes_publico():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200

    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabela(cur)
            valores = _ler_todas(cur)
    except RuntimeError:
        return jsonify({"erro": "Banco de dados indisponível."}), 503
    except Exception as e:
        current_app.logger.warning(f"configuracoes: ler (público) falhou: {e}")
        return jsonify({"erro": "Não foi possível carregar as configurações."}), 500

    return jsonify({
        "ok": True,
        "cnpj": _formatar_cnpj(valores.get("cnpj_lcadvisory") or ""),
        "link_facebook": valores.get("link_facebook") or "",
        "link_linkedin": valores.get("link_linkedin") or "",
        "link_franq": valores.get("link_franq") or "",
    }), 200
