"""Aceite LGPD da empresa no EDRAS 360 (aba Termo & Auditoria LGPD).

Regra (Leandro, 17/12/2026): o aceite LGPD so pode ser dado pela
propria empresa, na conta dela (ADMIN_CLIENTE/CLIENTE). O ADM
inspecionando uma empresa de cliente ve o status/log de auditoria,
mas NAO registra nem revoga aceite em nome da empresa — nem pela
tela (somente leitura) nem chamando a rota direto (403 aqui).

Antes desta rota, o aceite da aba era so visual: o front gerava um
protocolo aleatorio no navegador e nada era gravado no servidor.
Agora o registro e real, por empresa, na tabela chave-valor
existente `configuracoes_sistema` (chave
`lgpd_aceite_empresa_<empresa_id>`, JSON), sem migracao manual.
O protocolo e um hash SHA-256 dos dados do registro (empresa,
e-mail de quem aceitou, instante e permissoes), nao um numero
sorteado.

Rotas:
  GET  /api/lgpd/aceite            status/log (empresa: a dela;
                                   ADM de verdade: ?empresa_id=;
                                   CONSULTOR: 403)
  POST /api/lgpd/aceite            {acao: registrar|revogar,
                                   permissoes: {bacen, fiscal, credito}}
                                   SO conta da propria empresa.
"""
import hashlib
import json
import os
from datetime import datetime, timezone
from functools import wraps

import psycopg
from flask import Blueprint, current_app, jsonify, request
from psycopg.rows import dict_row

lgpd_bp = Blueprint("lgpd", __name__)

# Consulta do aceite de outra empresa: só ADM de verdade.
# CONSULTOR não consulta aceite de qualquer empresa (17/12/2026).
ROLES_ADM = {"ADMIN", "SUPERADMIN"}
ROLES_EMPRESA = {"ADMIN_CLIENTE", "CLIENTE"}
PERMISSOES = ("bacen", "fiscal", "credito")

DDL_CONFIGURACOES = """
CREATE TABLE IF NOT EXISTS public.configuracoes_sistema (
    chave VARCHAR(60) PRIMARY KEY,
    valor TEXT NULL,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

ERRO_SO_EMPRESA = (
    "O aceite LGPD só pode ser dado pela própria empresa, na conta "
    "dela. O administrador inspecionando não registra nem revoga "
    "aceite em nome da empresa.")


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


def _chave(empresa_id):
    return f"lgpd_aceite_empresa_{empresa_id}"


def _ler(cur, empresa_id):
    cur.execute(DDL_CONFIGURACOES)
    cur.execute(
        "SELECT valor FROM public.configuracoes_sistema WHERE chave=%s",
        (_chave(empresa_id),))
    row = cur.fetchone()
    if not row or not row.get("valor"):
        return None
    try:
        dados = json.loads(row["valor"])
    except (TypeError, ValueError):
        return None
    return dados if isinstance(dados, dict) else None


def _gravar(cur, empresa_id, dados):
    cur.execute(DDL_CONFIGURACOES)
    cur.execute(
        "INSERT INTO public.configuracoes_sistema (chave, valor, atualizado_em) "
        "VALUES (%s, %s, now()) "
        "ON CONFLICT (chave) DO UPDATE SET valor=EXCLUDED.valor, "
        "atualizado_em=now()",
        (_chave(empresa_id), json.dumps(dados, ensure_ascii=False)))


def _resposta(empresa_id, dados, pode_registrar):
    if not dados:
        return {
            "ok": True,
            "empresa_id": str(empresa_id),
            "status": "sem_registro",
            "permissoes": {p: False for p in PERMISSOES},
            "protocolo": None,
            "registrado_em": None,
            "registrado_por": None,
            "revogado_em": None,
            "pode_registrar": pode_registrar,
        }
    return {
        "ok": True,
        "empresa_id": str(empresa_id),
        "status": dados.get("status") or "sem_registro",
        "permissoes": {p: dados.get("permissoes", {}).get(p) is True
                       for p in PERMISSOES},
        "protocolo": dados.get("protocolo"),
        "registrado_em": dados.get("registrado_em"),
        "registrado_por": dados.get("registrado_por"),
        "revogado_em": dados.get("revogado_em"),
        "pode_registrar": pode_registrar,
    }


@lgpd_bp.route("/api/lgpd/aceite", methods=["GET", "OPTIONS"])
@login_required_api
def status_aceite_lgpd():
    """Status/log do aceite. A empresa ve o dela; o ADM inspecionando
    pode CONSULTAR o da empresa (?empresa_id=), somente leitura."""
    ctx = _ctx()
    role = _role(ctx)
    empresa_sessao = str(ctx.get("empresa_id") or "")
    pedida = (request.args.get("empresa_id") or "").strip()
    if role in ROLES_ADM:
        empresa_id = pedida or empresa_sessao
        pode_registrar = False
    elif role in ROLES_EMPRESA:
        if pedida and pedida != empresa_sessao:
            return jsonify({
                "erro": "A empresa só consulta o próprio aceite LGPD.",
                "erro_codigo": "lgpd-outra-empresa"}), 403
        empresa_id = empresa_sessao
        pode_registrar = True
    else:
        return jsonify({
            "erro": "Sem permissão para consultar o aceite LGPD.",
            "erro_codigo": "lgpd-sem-permissao"}), 403
    if not empresa_id:
        return jsonify({
            "erro": "Sessão sem empresa vinculada.",
            "erro_codigo": "lgpd-sem-empresa"}), 400
    try:
        with get_db() as conn, conn.cursor() as cur:
            dados = _ler(cur, empresa_id)
            conn.commit()
        return jsonify(_resposta(empresa_id, dados, pode_registrar)), 200
    except Exception:
        return jsonify({"erro": "Não foi possível consultar o aceite "
                                 "LGPD agora. Tente novamente."}), 500


@lgpd_bp.route("/api/lgpd/aceite", methods=["POST", "OPTIONS"])
@login_required_api
def registrar_aceite_lgpd():
    """Registra/revoga o aceite — SO a conta da propria empresa.

    Sessao ADM (inspecionando ou nao), parceiro ou qualquer outro
    papel: 403, nada gravado. O empresa_id vem sempre da sessao,
    nunca do corpo: a empresa nao aceita por outra."""
    ctx = _ctx()
    role = _role(ctx)
    if role not in ROLES_EMPRESA:
        return jsonify({"erro": ERRO_SO_EMPRESA,
                        "erro_codigo": "lgpd-so-empresa"}), 403
    empresa_id = str(ctx.get("empresa_id") or "")
    if not empresa_id:
        return jsonify({
            "erro": "Sessão sem empresa vinculada.",
            "erro_codigo": "lgpd-sem-empresa"}), 400
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return jsonify({
            "erro": "Informe a ação (registrar ou revogar).",
            "campo": "acao"}), 400
    acao = str(data.get("acao") or "").strip().lower()
    if acao not in ("registrar", "revogar"):
        return jsonify({
            "erro": "Ação inválida: use registrar ou revogar.",
            "campo": "acao"}), 400
    permissoes = {}
    if acao == "registrar":
        bruto = data.get("permissoes")
        if not isinstance(bruto, dict) or not bruto:
            return jsonify({
                "erro": "Marque ao menos uma autorização para "
                        "registrar o aceite.",
                "campo": "permissoes"}), 400
        for nome in PERMISSOES:
            valor = bruto.get(nome, False)
            if not isinstance(valor, bool):
                return jsonify({
                    "erro": f"Permissão {nome} inválida (sim/não).",
                    "campo": f"permissoes.{nome}"}), 400
            permissoes[nome] = valor
        if not any(permissoes.values()):
            return jsonify({
                "erro": "Marque ao menos uma autorização para "
                        "registrar o aceite.",
                "campo": "permissoes"}), 400
    agora = datetime.now(timezone.utc).isoformat()
    email = (ctx.get("email") or "").strip().lower()
    try:
        with get_db() as conn, conn.cursor() as cur:
            atual = _ler(cur, empresa_id)
            if acao == "revogar":
                if not atual or atual.get("status") != "ativo":
                    return jsonify({
                        "erro": "Não há aceite LGPD vigente para revogar.",
                        "erro_codigo": "lgpd-sem-aceite-vigente"}), 409
                dados = dict(atual)
                dados["status"] = "revogado"
                dados["revogado_em"] = agora
                dados["revogado_por"] = email
            else:
                base = "|".join([
                    empresa_id, email, agora,
                    ",".join(p for p in PERMISSOES if permissoes[p])])
                protocolo = "LGPD-EDRAS-{}-{}".format(
                    agora[:4],
                    hashlib.sha256(base.encode("utf-8"))
                    .hexdigest()[:8].upper())
                dados = {
                    "status": "ativo",
                    "permissoes": permissoes,
                    "protocolo": protocolo,
                    "registrado_em": agora,
                    "registrado_por": email,
                    "revogado_em": None,
                }
            _gravar(cur, empresa_id, dados)
            # Leitura de volta antes de confirmar: sem prova, sem sucesso.
            relido = _ler(cur, empresa_id)
            if not relido or relido.get("status") != dados["status"]:
                conn.rollback()
                return jsonify({
                    "erro": "Não foi possível gravar o aceite LGPD. "
                            "Nada foi registrado."}), 500
            conn.commit()
        return jsonify(_resposta(empresa_id, dados, True)), 200
    except Exception:
        return jsonify({"erro": "Não foi possível gravar o aceite LGPD "
                                 "agora. Nada foi registrado."}), 500
