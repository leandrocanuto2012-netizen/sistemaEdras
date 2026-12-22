"""Parceiros Pay e Investimentos/Corretores no EDRAS 360.

Espelha o modelo do LcA-ERP: o ADM cria o parceiro (Pay/adquirente ou
Investimentos/previdencia/seguro/corretor) com usuario proprio, escolhe
a carteira SOMENTE de clientes que permitiram ofertas (LGPD), libera a
carteira apos a compra com a senha do ADM e monitora acessos/ofertas.
O parceiro so recebe, do servidor, os dados minimizados do tipo dele:

- Pay: faturamento, maquininha atual, ofertas que ja tem, interesse,
  contato e responsavel.
- Investimentos: investimento/previdencia atual, saldo, conta
  (mascarada), disponibilidade, perfil risco/retorno (ANBIMA:
  Conservador/Moderado/Arrojado), saude da empresa, planejamento de
  sucessao patrimonial, interesse, contato e responsavel.

Nenhum outro dado sai do servidor (sem documento, endereco, conjuge,
funcionarios ou contabilidade). Se o cliente revogar o consentimento
de ofertas, ele some da carteira e o parceiro perde o acesso na hora
(sigilo). Carteira fechada (nao comprada/liberada) mostra so resumo.
Tudo auditado em parceiro_auditoria. Sem precos nas superficies.

Consentimento de ofertas (LGPD, regra do Leandro 17/12/2026, mesma do
aceite LGPD): so a propria empresa, na conta dela
(ADMIN_CLIENTE/CLIENTE), registra ou revoga — em
GET/POST /api/lgpd/ofertas, com o cadastro localizado pela sessao
(usuario_id/e-mail vinculados), registro real com protocolo hash e
leitura de volta. O ADM ve o status em somente leitura; a rota
antiga POST /api/parceiros/clientes/<id>/consentimento recusa
qualquer registro/revogacao com 403 lgpd-so-empresa, mesmo chamando
direto. Consentimento ja gravado continua valendo na carteira: so
muda quem pode registrar/revogar daqui pra frente.
"""
import hashlib
import os
import re
import secrets
from datetime import datetime, date, timezone
from decimal import Decimal
from functools import wraps

from flask import Blueprint, request, jsonify, current_app
import psycopg
from psycopg.rows import dict_row
from werkzeug.security import check_password_hash, generate_password_hash

from services.reforma_tributaria import normativa_da_competencia

parceiros_bp = Blueprint("parceiros", __name__)

ROLES_ADM = {"ADMIN", "SUPERADMIN", "CONSULTOR"}
# Consulta do consentimento de ofertas de outra empresa: só ADM de
# verdade. CONSULTOR não consulta qualquer empresa (17/12/2026).
ROLES_ADM_VERDADEIRO = {"ADMIN", "SUPERADMIN"}
ROLES_PARCEIRO = {"PARCEIRO_PAY", "PARCEIRO_INVESTIMENTOS"}
ROLES_EMPRESA = {"ADMIN_CLIENTE", "CLIENTE"}
ERRO_SO_EMPRESA_OFERTAS = (
    "O consentimento de ofertas de parceiros só pode ser dado pela "
    "própria empresa, na conta dela. O administrador não registra "
    "nem revoga consentimento em nome da empresa.")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def get_db():
    db_url = os.getenv("DATABASE_URL", "")
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    if not db_url:
        raise RuntimeError("DATABASE_URL não configurada.")
    return psycopg.connect(
        db_url, row_factory=dict_row, connect_timeout=5,
        options="-c statement_timeout=10000 -c lock_timeout=3000")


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


def _exigir_adm():
    ctx = _ctx()
    if (ctx.get("role") or "").upper() not in ROLES_ADM:
        return None, (jsonify({"erro": "Acesso restrito ao administrador."}), 403)
    return ctx, None


def _confirmar_senha_adm(cur, ctx):
    """Senha do ADM logado (X-Confirm-Password); None se confere."""
    senha = request.headers.get("X-Confirm-Password") or ""
    if not senha:
        return jsonify({"erro": "Confirme sua senha para continuar.",
                        "erro_codigo": "senha-confirmacao-ausente"}), 403
    usuario_id = str(ctx.get("usuario_id") or ctx.get("id") or "")
    email = (ctx.get("email") or "").strip().lower()
    row = None
    if usuario_id:
        cur.execute("SELECT senha_hash FROM public.usuarios WHERE id::text=%s LIMIT 1",
                    (usuario_id,))
        row = cur.fetchone()
    if not row and email:
        cur.execute("SELECT senha_hash FROM public.usuarios WHERE LOWER(email)=%s LIMIT 1",
                    (email,))
        row = cur.fetchone()
    senha_hash = (row or {}).get("senha_hash") or ""
    try:
        ok = bool(senha_hash) and check_password_hash(senha_hash, senha)
    except Exception:
        ok = False
    if not ok:
        return jsonify({"erro": "Senha incorreta — nada foi gravado.",
                        "erro_codigo": "senha-incorreta"}), 403
    return None


def _s(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {k: _s(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_s(v) for v in obj]
    return obj


def _tabela_existe(cur, tabela):
    cur.execute("SELECT to_regclass(%s) AS reg", (f"public.{tabela}",))
    row = cur.fetchone()
    return bool(row and row.get("reg"))


def _colunas_tabela(cur, tabela):
    cur.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema='public' AND table_name=%s", (tabela,))
    return {r["column_name"] for r in cur.fetchall()}


def _erro_parceiros_indisponivel(exc):
    """Erro real vai para o log do servidor; a tela recebe motivo
    claro e codigo, sem SQL/detalhe interno e sem sucesso falso."""
    try:
        current_app.logger.exception("parceiros: falha no servidor")
    except Exception:
        pass
    return jsonify({
        "erro": "Não foi possível carregar os parceiros agora. "
                "Tente Atualizar monitoramento.",
        "erro_codigo": "parceiros-indisponivel",
    }), 503


def _garantir_tabelas(cur):
    cur.execute(
        "CREATE TABLE IF NOT EXISTS public.parceiros_edras ("
        "id BIGSERIAL PRIMARY KEY, empresa_id TEXT NOT NULL, "
        "tipo TEXT NOT NULL, nome TEXT NOT NULL, instituicao TEXT, "
        "produto TEXT, usuario_id TEXT, email TEXT NOT NULL, "
        "ativo BOOLEAN NOT NULL DEFAULT TRUE, "
        "carteira_liberada BOOLEAN NOT NULL DEFAULT FALSE, "
        "total_acessos INTEGER NOT NULL DEFAULT 0, "
        "ultimo_acesso_em TIMESTAMPTZ, criado_por TEXT, "
        "criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW())")
    cur.execute(
        "CREATE TABLE IF NOT EXISTS public.parceiro_clientes ("
        "parceiro_id BIGINT NOT NULL, cliente_id BIGINT NOT NULL, "
        "empresa_id TEXT NOT NULL, "
        "PRIMARY KEY (parceiro_id, cliente_id))")
    cur.execute(
        "CREATE TABLE IF NOT EXISTS public.parceiro_ofertas ("
        "id BIGSERIAL PRIMARY KEY, parceiro_id BIGINT NOT NULL, "
        "cliente_id BIGINT NOT NULL, canal TEXT, resultado TEXT, "
        "criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW())")
    cur.execute(
        "CREATE TABLE IF NOT EXISTS public.parceiro_auditoria ("
        "id BIGSERIAL PRIMARY KEY, parceiro_id BIGINT, acao TEXT NOT NULL, "
        "ator TEXT, detalhe TEXT, "
        "criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW())")
    # Consentimento de ofertas + campos minimizados no cliente.
    for coluna, tipo in (
        ("aceita_ofertas_lgpd", "BOOLEAN NOT NULL DEFAULT FALSE"),
        ("interesse_parceria", "TEXT"),
        ("maquininha_atual", "TEXT"),
        ("ofertas_atuais", "TEXT"),
        ("responsavel_contato", "TEXT"),
        ("perfil_risco_retorno", "TEXT"),
        ("disponibilidade_investimento", "TEXT"),
        ("faturamento_mensal", "NUMERIC(14,2)"),
        ("normativa_fiscal", "TEXT"),
        ("usuario_id", "TEXT"),
        ("ofertas_lgpd_protocolo", "TEXT"),
        ("ofertas_lgpd_registrado_em", "TIMESTAMPTZ"),
        ("ofertas_lgpd_registrado_por", "TEXT"),
        ("ofertas_lgpd_revogado_em", "TIMESTAMPTZ"),
        ("ofertas_lgpd_revogado_por", "TEXT"),
    ):
        cur.execute(
            f"ALTER TABLE public.clientes_consultoria "
            f"ADD COLUMN IF NOT EXISTS {coluna} {tipo}")


def _auditar(cur, parceiro_id, acao, ator, detalhe=""):
    cur.execute(
        "INSERT INTO public.parceiro_auditoria (parceiro_id, acao, ator, detalhe) "
        "VALUES (%s,%s,%s,%s)", (parceiro_id, acao, ator, detalhe[:300]))


def _empresa_id(ctx):
    return str(ctx.get("empresa_id") or "")


def _eh_master(ctx):
    """Master = SUPERADMIN: enxerga parceiros/clientes de todas as
    empresas. ADMIN/CONSULTOR seguem no escopo da empresa da sessão."""
    return (ctx.get("role") or "").upper() == "SUPERADMIN"


def _empresa_pedida(data=None):
    emp = request.args.get("empresa_id")
    if not emp and isinstance(data, dict):
        emp = data.get("empresa_id")
    emp = str(emp).strip() if emp else ""
    return emp or None


def _escopo_leitura(ctx):
    """empresa_id p/ filtrar, ou None = todas (só master sem pedido).
    Master sem empresa na sessão NÃO volta lista vazia nem cai numa
    empresa qualquer: vê o consolidado."""
    if _eh_master(ctx):
        return _empresa_pedida()
    return _empresa_id(ctx)


def _empresas_para_seletor(cur, conn=None):
    try:
        cur.execute("SELECT to_regclass('public.empresas') AS exists")
        row = cur.fetchone()
        if not row or not (row.get("exists") or row.get("reg")):
            return []
        cur.execute("SELECT id::text AS id, nome FROM public.empresas "
                    "ORDER BY nome ASC")
        return [{"id": str(r["id"]), "nome": r.get("nome") or str(r["id"])}
                for r in cur.fetchall()]
    except Exception:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        return []


def _empresa_do_parceiro(cur, ctx, parceiro_id):
    """Empresa dona do parceiro: master alcança qualquer um; os
    demais só o da empresa da sessão (outro = não encontrado)."""
    if _eh_master(ctx):
        cur.execute("SELECT empresa_id FROM public.parceiros_edras "
                    "WHERE id=%s", (parceiro_id,))
    else:
        cur.execute("SELECT empresa_id FROM public.parceiros_edras "
                    "WHERE id=%s AND empresa_id=%s",
                    (parceiro_id, _empresa_id(ctx)))
    row = cur.fetchone()
    return str(row["empresa_id"]) if row else None


def _ids_validos(valores):
    return [int(v) for v in (valores or []) if str(v).isdigit()][:500]


def _clientes_lgpd(cur, empresa_id, ids):
    """Retorna ids que existem na empresa E permitiram ofertas (LGPD)."""
    if not ids:
        return []
    cur.execute(
        "SELECT id FROM public.clientes_consultoria "
        "WHERE id = ANY(%s) AND empresa_id::text=%s "
        "AND aceita_ofertas_lgpd IS TRUE", (ids, empresa_id))
    return [r["id"] for r in cur.fetchall()]


@parceiros_bp.route("/api/parceiros", methods=["GET", "POST", "OPTIONS"])
@login_required_api
def parceiros():
    ctx, erro = _exigir_adm()
    if erro:
        return erro
    empresa_id = _empresa_id(ctx)
    try:
        with get_db() as conn, conn.cursor() as cur:
            if request.method == "POST":
                _garantir_tabelas(cur)
                data = request.get_json(silent=True) or {}
                if _eh_master(ctx):
                    # Parceiro nasce numa empresa: a pedida, a da
                    # sessão ou a dos clientes escolhidos (todos da
                    # mesma empresa). Sem nenhuma, pede a escolha —
                    # nunca lista vazia nem empresa chutada.
                    empresa_id = _empresa_pedida(data) or empresa_id
                    if not empresa_id:
                        ids_tmp = _ids_validos(data.get("cliente_ids"))
                        if ids_tmp:
                            cur.execute(
                                "SELECT DISTINCT empresa_id::text AS e "
                                "FROM public.clientes_consultoria "
                                "WHERE id = ANY(%s)", (ids_tmp,))
                            donas = [r["e"] for r in cur.fetchall()]
                            if len(donas) == 1:
                                empresa_id = donas[0]
                    if not empresa_id:
                        return jsonify({
                            "erro": "Selecione a empresa do parceiro "
                                    "(ou escolha clientes de uma só "
                                    "empresa para a carteira).",
                            "erro_codigo": "empresa-obrigatoria"}), 400
                tipo = str(data.get("tipo") or "").strip().upper()
                if tipo not in ("PAY", "INVESTIMENTOS"):
                    return jsonify({"erro": "Escolha o tipo: Pay ou Investimentos."}), 400
                nome = str(data.get("nome") or "").strip()[:160]
                email = str(data.get("email") or "").strip().lower()
                if len(nome) < 2 or not EMAIL_RE.match(email):
                    return jsonify({"erro": "Informe nome e e-mail válido do parceiro."}), 400
                cur.execute("SELECT id FROM public.usuarios WHERE LOWER(email)=%s LIMIT 1",
                            (email,))
                if cur.fetchone():
                    return jsonify({"erro": "Já existe usuário com esse e-mail.",
                                    "erro_codigo": "usuario-existente"}), 409
                ids = _ids_validos(data.get("cliente_ids"))
                validos = _clientes_lgpd(cur, empresa_id, ids)
                if len(validos) != len(ids):
                    return jsonify({
                        "erro": "A carteira só aceita clientes que permitiram "
                                "ofertas (LGPD). Retire quem não permitiu.",
                        "erro_codigo": "sem-consentimento-lgpd"}), 400
                senha = str(data.get("senha") or "").strip()
                senha_temporaria = None
                if len(senha) < 8:
                    senha_temporaria = secrets.token_urlsafe(9)
                    senha = senha_temporaria
                role = "PARCEIRO_PAY" if tipo == "PAY" else "PARCEIRO_INVESTIMENTOS"
                cur.execute(
                    "INSERT INTO public.usuarios "
                    "(empresa_id, nome, email, senha_hash, perfil, role, ativo) "
                    "VALUES (%s,%s,%s,%s,%s,%s,TRUE) RETURNING id",
                    (empresa_id, nome, email, generate_password_hash(senha),
                     role, role))
                usuario_id = str(cur.fetchone()["id"])
                cur.execute(
                    "INSERT INTO public.parceiros_edras "
                    "(empresa_id, tipo, nome, instituicao, produto, usuario_id, "
                    "email, criado_por) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) "
                    "RETURNING id",
                    (empresa_id, tipo, nome,
                     str(data.get("instituicao") or "").strip()[:160] or None,
                     str(data.get("produto") or "").strip()[:160] or None,
                     usuario_id, email, ctx.get("email")))
                parceiro_id = cur.fetchone()["id"]
                for cid in validos:
                    cur.execute(
                        "INSERT INTO public.parceiro_clientes "
                        "(parceiro_id, cliente_id, empresa_id) VALUES (%s,%s,%s) "
                        "ON CONFLICT DO NOTHING", (parceiro_id, cid, empresa_id))
                _auditar(cur, parceiro_id, "parceiro-criado", ctx.get("email"),
                         f"{tipo} carteira com {len(validos)} cliente(s) LGPD")
                conn.commit()
                saida = {"ok": True, "id": parceiro_id, "tipo": tipo}
                if senha_temporaria:
                    saida["senha_temporaria"] = senha_temporaria
                return jsonify(saida), 201
            # GET somente leitura: NENHUM DDL aqui. Antes, cada
            # abertura do console rodava CREATE/ALTER TABLE; lock/
            # falha de DDL derrubava a leitura inteira com 500
            # generico ("Erro interno") mesmo havendo parceiros.
            # Tabela/coluna ainda ausente = lista vazia honesta.
            escopo = _escopo_leitura(ctx)
            empresas = (_empresas_para_seletor(cur, conn)
                        if _eh_master(ctx) else [])
            nomes = {e["id"]: e["nome"] for e in empresas}
            filtro_p = "" if escopo is None else "WHERE p.empresa_id=%s "
            params_p = () if escopo is None else (escopo,)
            lista = []
            if _tabela_existe(cur, "parceiros_edras"):
                tem_clientes = _tabela_existe(cur, "parceiro_clientes")
                tem_ofertas = _tabela_existe(cur, "parceiro_ofertas")
                total_clientes_sql = (
                    "(SELECT COUNT(*) FROM public.parceiro_clientes pc "
                    "WHERE pc.parceiro_id=p.id)" if tem_clientes else "0")
                total_ofertas_sql = (
                    "(SELECT COUNT(*) FROM public.parceiro_ofertas po "
                    "WHERE po.parceiro_id=p.id)" if tem_ofertas else "0")
                ultima_oferta_sql = (
                    "(SELECT MAX(po.criado_em) "
                    "FROM public.parceiro_ofertas po "
                    "WHERE po.parceiro_id=p.id)"
                    if tem_ofertas else "NULL")
                cur.execute(
                    "SELECT p.*, "
                    + total_clientes_sql + " AS total_clientes, "
                    + total_ofertas_sql + " AS total_ofertas, "
                    + ultima_oferta_sql + " AS ultima_oferta_em "
                    "FROM public.parceiros_edras p " + filtro_p +
                    "ORDER BY p.tipo, p.nome", params_p)
                lista = [dict(r) for r in cur.fetchall()]
            for parceiro in lista:
                parceiro["empresa_nome"] = nomes.get(
                    str(parceiro.get("empresa_id") or ""))
            clientes = []
            if _tabela_existe(cur, "clientes_consultoria"):
                colunas = _colunas_tabela(cur, "clientes_consultoria")
                campos = ["id", "empresa_id", "nome",
                          "aceita_ofertas_lgpd",
                          "ofertas_lgpd_protocolo",
                          "ofertas_lgpd_registrado_em",
                          "ofertas_lgpd_registrado_por",
                          "ofertas_lgpd_revogado_em"]
                expressoes = [
                    f'"{campo}"' if campo in colunas
                    else f'NULL AS "{campo}"' for campo in campos]
                filtro_c = ("" if escopo is None
                            else "WHERE empresa_id::text=%s ")
                ordem = "nome ASC" if "nome" in colunas else "id ASC"
                cur.execute(
                    f"SELECT {', '.join(expressoes)} "
                    "FROM public.clientes_consultoria " + filtro_c +
                    f"ORDER BY {ordem}", params_p)
                clientes = [dict(r) for r in cur.fetchall()]
            for cliente in clientes:
                cliente["empresa_nome"] = nomes.get(
                    str(cliente.get("empresa_id") or ""))
            try:
                limite = max(1, min(int(request.args.get("limite")
                                        or 500), 1000))
            except (TypeError, ValueError):
                limite = 500
            try:
                offset = max(0, int(request.args.get("offset") or 0))
            except (TypeError, ValueError):
                offset = 0
            return jsonify({
                "ok": True, "parceiros": _s(lista),
                "total_parceiros": len(lista),
                "clientes": _s(clientes[offset:offset + limite]),
                "total_clientes": len(clientes),
                "exibidos_clientes": len(clientes[offset:offset + limite]),
                "limite": limite, "offset": offset,
                "tem_mais_clientes": offset + limite < len(clientes),
                "escopo": "todas" if escopo is None else escopo,
                "empresas": empresas}), 200
    except Exception as e:
        return _erro_parceiros_indisponivel(e)


@parceiros_bp.route("/api/parceiros/<int:parceiro_id>/liberar",
                    methods=["POST", "OPTIONS"])
@login_required_api
def liberar_carteira(parceiro_id):
    """Liberar/fechar a carteira apos a compra: senha do ADM."""
    ctx, erro = _exigir_adm()
    if erro:
        return erro
    data = request.get_json(silent=True) or {}
    liberar = data.get("liberar") is True
    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            erro_senha = _confirmar_senha_adm(cur, ctx)
            if erro_senha:
                return erro_senha
            empresa_dona = _empresa_do_parceiro(cur, ctx, parceiro_id)
            if empresa_dona is None:
                return jsonify({"erro": "Parceiro não encontrado."}), 404
            cur.execute(
                "UPDATE public.parceiros_edras SET carteira_liberada=%s "
                "WHERE id=%s AND empresa_id=%s RETURNING id",
                (liberar, parceiro_id, empresa_dona))
            if not cur.fetchone():
                return jsonify({"erro": "Parceiro não encontrado."}), 404
            _auditar(cur, parceiro_id,
                     "carteira-liberada" if liberar else "carteira-fechada",
                     ctx.get("email"))
            conn.commit()
            return jsonify({"ok": True, "carteira_liberada": liberar}), 200
    except Exception as e:
        return _erro_parceiros_indisponivel(e)


@parceiros_bp.route("/api/parceiros/<int:parceiro_id>/ativo",
                    methods=["POST", "OPTIONS"])
@login_required_api
def ativar_parceiro(parceiro_id):
    """Ativar/desativar acesso do parceiro: senha do ADM; desativar
    tambem desativa o usuario (login para na hora)."""
    ctx, erro = _exigir_adm()
    if erro:
        return erro
    data = request.get_json(silent=True) or {}
    ativo = data.get("ativo") is True
    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            erro_senha = _confirmar_senha_adm(cur, ctx)
            if erro_senha:
                return erro_senha
            empresa_dona = _empresa_do_parceiro(cur, ctx, parceiro_id)
            if empresa_dona is None:
                return jsonify({"erro": "Parceiro não encontrado."}), 404
            cur.execute(
                "UPDATE public.parceiros_edras SET ativo=%s "
                "WHERE id=%s AND empresa_id=%s RETURNING usuario_id",
                (ativo, parceiro_id, empresa_dona))
            row = cur.fetchone()
            if not row:
                return jsonify({"erro": "Parceiro não encontrado."}), 404
            if row.get("usuario_id"):
                cur.execute("UPDATE public.usuarios SET ativo=%s WHERE id::text=%s",
                            (ativo, str(row["usuario_id"])))
            _auditar(cur, parceiro_id,
                     "parceiro-ativado" if ativo else "parceiro-desativado",
                     ctx.get("email"))
            conn.commit()
            return jsonify({"ok": True, "ativo": ativo}), 200
    except Exception as e:
        return _erro_parceiros_indisponivel(e)


@parceiros_bp.route("/api/parceiros/<int:parceiro_id>/clientes",
                    methods=["POST", "OPTIONS"])
@login_required_api
def trocar_carteira(parceiro_id):
    """Trocar a carteira escolhida (so LGPD): senha do ADM."""
    ctx, erro = _exigir_adm()
    if erro:
        return erro
    data = request.get_json(silent=True) or {}
    ids = _ids_validos(data.get("cliente_ids"))
    empresa_id = _empresa_id(ctx)  # refinado p/ a empresa dona abaixo
    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            erro_senha = _confirmar_senha_adm(cur, ctx)
            if erro_senha:
                return erro_senha
            empresa_id = _empresa_do_parceiro(cur, ctx, parceiro_id)
            if empresa_id is None:
                return jsonify({"erro": "Parceiro não encontrado."}), 404
            validos = _clientes_lgpd(cur, empresa_id, ids)
            if len(validos) != len(ids):
                return jsonify({
                    "erro": "A carteira só aceita clientes que permitiram "
                            "ofertas (LGPD).",
                    "erro_codigo": "sem-consentimento-lgpd"}), 400
            cur.execute("DELETE FROM public.parceiro_clientes WHERE parceiro_id=%s",
                        (parceiro_id,))
            for cid in validos:
                cur.execute(
                    "INSERT INTO public.parceiro_clientes "
                    "(parceiro_id, cliente_id, empresa_id) VALUES (%s,%s,%s)",
                    (parceiro_id, cid, empresa_id))
            _auditar(cur, parceiro_id, "carteira-trocada", ctx.get("email"),
                     f"{len(validos)} cliente(s)")
            conn.commit()
            return jsonify({"ok": True, "total_clientes": len(validos)}), 200
    except Exception as e:
        return _erro_parceiros_indisponivel(e)


def _role(ctx):
    return (ctx.get("role") or "").upper()


def _cliente_da_empresa(cur, ctx):
    """Cadastro (clientes_consultoria) da empresa logada, localizado
    pela sessao: usuario_id vinculado (criar-login) ou, na falta,
    e-mail igual ao da conta. Nunca por id vindo do corpo."""
    usuario_id = str(ctx.get("usuario_id") or ctx.get("id") or "")
    if usuario_id:
        cur.execute(
            "SELECT * FROM public.clientes_consultoria "
            "WHERE usuario_id=%s ORDER BY id LIMIT 1", (usuario_id,))
        row = cur.fetchone()
        if row:
            return dict(row)
    email = (ctx.get("email") or "").strip().lower()
    if email:
        cur.execute(
            "SELECT * FROM public.clientes_consultoria "
            "WHERE email IS NOT NULL AND LOWER(email)=%s "
            "ORDER BY id LIMIT 1", (email,))
        row = cur.fetchone()
        if row:
            return dict(row)
    return None


def _cliente_da_empresa_inspecionada(cur, empresa_id):
    """Consulta do ADM: cadastro vinculado a um usuario da empresa
    inspecionada (somente leitura)."""
    cur.execute(
        "SELECT c.* FROM public.clientes_consultoria c "
        "JOIN public.usuarios u ON u.id::text=c.usuario_id "
        "WHERE u.empresa_id::text=%s ORDER BY c.id LIMIT 1",
        (str(empresa_id),))
    row = cur.fetchone()
    return dict(row) if row else None


def _status_ofertas(cliente, pode_registrar):
    if not cliente:
        return {
            "ok": True, "cliente_id": None,
            "aceita_ofertas_lgpd": False, "status": "sem_cadastro",
            "protocolo": None, "registrado_em": None,
            "registrado_por": None, "revogado_em": None,
            "revogado_por": None, "pode_registrar": pode_registrar,
            "aviso": "Cadastro ainda não vinculado a esta conta. "
                     "Fale com a administração para vincular o "
                     "cadastro antes de registrar o consentimento.",
        }
    aceita = cliente.get("aceita_ofertas_lgpd") is True
    if aceita:
        status = "ativo"
    elif cliente.get("ofertas_lgpd_revogado_em"):
        status = "revogado"
    elif cliente.get("ofertas_lgpd_registrado_em"):
        status = "revogado"
    else:
        status = "sem_registro"
    return _s({
        "ok": True, "cliente_id": cliente.get("id"),
        "aceita_ofertas_lgpd": aceita, "status": status,
        "protocolo": cliente.get("ofertas_lgpd_protocolo"),
        "registrado_em": cliente.get("ofertas_lgpd_registrado_em"),
        "registrado_por": cliente.get("ofertas_lgpd_registrado_por"),
        "revogado_em": cliente.get("ofertas_lgpd_revogado_em"),
        "revogado_por": cliente.get("ofertas_lgpd_revogado_por"),
        "pode_registrar": pode_registrar,
    })


@parceiros_bp.route("/api/lgpd/ofertas", methods=["GET", "OPTIONS"])
@login_required_api
def status_consentimento_ofertas():
    """Status do consentimento de ofertas. A empresa ve o dela; o ADM
    inspecionando pode CONSULTAR (?empresa_id= da empresa ou
    ?cliente_id=), somente leitura."""
    ctx = _ctx()
    role = _role(ctx)
    empresa_sessao = str(ctx.get("empresa_id") or "")
    pedida_empresa = (request.args.get("empresa_id") or "").strip()
    pedido_cliente = (request.args.get("cliente_id") or "").strip()
    if role not in ROLES_ADM_VERDADEIRO and role not in ROLES_EMPRESA:
        return jsonify({
            "erro": "Sem permissão para consultar o consentimento "
                    "de ofertas.",
            "erro_codigo": "lgpd-sem-permissao"}), 403
    if role in ROLES_EMPRESA and pedida_empresa \
            and pedida_empresa != empresa_sessao:
        return jsonify({
            "erro": "A empresa só consulta o próprio consentimento "
                    "de ofertas.",
            "erro_codigo": "lgpd-outra-empresa"}), 403
    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            if role in ROLES_EMPRESA:
                cliente = _cliente_da_empresa(cur, ctx)
                if pedido_cliente and cliente \
                        and str(cliente.get("id")) != pedido_cliente:
                    return jsonify({
                        "erro": "A empresa só consulta o próprio "
                                "consentimento de ofertas.",
                        "erro_codigo": "lgpd-outra-empresa"}), 403
                pode = True
            else:
                pode = False
                if pedido_cliente.isdigit():
                    cur.execute(
                        "SELECT * FROM public.clientes_consultoria "
                        "WHERE id=%s LIMIT 1", (int(pedido_cliente),))
                    row = cur.fetchone()
                    cliente = dict(row) if row else None
                elif pedida_empresa:
                    cliente = _cliente_da_empresa_inspecionada(
                        cur, pedida_empresa)
                else:
                    cliente = None
            conn.commit()
        return jsonify(_status_ofertas(cliente, pode)), 200
    except Exception:
        return jsonify({"erro": "Não foi possível consultar o "
                                 "consentimento de ofertas agora. "
                                 "Tente novamente."}), 500


@parceiros_bp.route("/api/lgpd/ofertas", methods=["POST", "OPTIONS"])
@login_required_api
def registrar_consentimento_ofertas():
    """Registra/revoga o consentimento de ofertas — SO a conta da
    propria empresa. ADM (inspecionando ou nao), parceiro ou outro
    papel: 403, nada gravado. O cadastro vem da sessao, nunca do
    corpo: a empresa nao consente por outra. Revogar trava o acesso
    do parceiro na hora (a carteira filtra aceita_ofertas_lgpd)."""
    ctx = _ctx()
    if _role(ctx) not in ROLES_EMPRESA:
        return jsonify({"erro": ERRO_SO_EMPRESA_OFERTAS,
                        "erro_codigo": "lgpd-so-empresa"}), 403
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return jsonify({
            "erro": "Informe a ação (registrar ou revogar).",
            "campo": "acao"}), 400
    acao = str(data.get("acao") or "").strip().lower()
    aceita_bruto = data.get("aceita_ofertas_lgpd")
    if aceita_bruto is not None and not isinstance(aceita_bruto, bool):
        return jsonify({
            "erro": "aceita_ofertas_lgpd inválido (sim/não).",
            "campo": "aceita_ofertas_lgpd"}), 400
    if not acao and isinstance(aceita_bruto, bool):
        acao = "registrar" if aceita_bruto else "revogar"
    if acao not in ("registrar", "revogar"):
        return jsonify({
            "erro": "Ação inválida: use registrar ou revogar.",
            "campo": "acao"}), 400
    aceita = acao == "registrar"
    agora = datetime.now(timezone.utc)
    email = (ctx.get("email") or "").strip().lower()
    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            cliente = _cliente_da_empresa(cur, ctx)
            if not cliente:
                return jsonify({
                    "erro": "Cadastro ainda não vinculado a esta "
                            "conta. Fale com a administração para "
                            "vincular o cadastro antes de registrar "
                            "o consentimento. Nada foi registrado.",
                    "erro_codigo": "ofertas-sem-cadastro"}), 409
            if not aceita and cliente.get("aceita_ofertas_lgpd") is not True:
                return jsonify({
                    "erro": "Não há consentimento de ofertas vigente "
                            "para revogar.",
                    "erro_codigo": "ofertas-sem-vigente"}), 409
            if aceita:
                base = "|".join([
                    str(cliente["id"]), email, agora.isoformat(),
                    "ofertas-parceiros"])
                protocolo = "OFERTAS-EDRAS-{}-{}".format(
                    agora.year,
                    hashlib.sha256(base.encode("utf-8"))
                    .hexdigest()[:8].upper())
                cur.execute(
                    "UPDATE public.clientes_consultoria SET "
                    "aceita_ofertas_lgpd=TRUE, "
                    "ofertas_lgpd_protocolo=%s, "
                    "ofertas_lgpd_registrado_em=%s, "
                    "ofertas_lgpd_registrado_por=%s, "
                    "ofertas_lgpd_revogado_em=NULL, "
                    "ofertas_lgpd_revogado_por=NULL "
                    "WHERE id=%s RETURNING id",
                    (protocolo, agora, email, cliente["id"]))
            else:
                protocolo = cliente.get("ofertas_lgpd_protocolo")
                cur.execute(
                    "UPDATE public.clientes_consultoria SET "
                    "aceita_ofertas_lgpd=FALSE, "
                    "ofertas_lgpd_revogado_em=%s, "
                    "ofertas_lgpd_revogado_por=%s "
                    "WHERE id=%s RETURNING id",
                    (agora, email, cliente["id"]))
            if not cur.fetchone():
                conn.rollback()
                return jsonify({
                    "erro": "Não foi possível gravar o consentimento "
                            "de ofertas. Nada foi registrado."}), 500
            _auditar(cur, None,
                     "consentimento-ofertas-empresa" if aceita
                     else "consentimento-revogado-empresa",
                     email,
                     f"cliente {cliente['id']} protocolo {protocolo}")
            # Leitura de volta antes de confirmar: sem prova, sem sucesso.
            cur.execute(
                "SELECT * FROM public.clientes_consultoria WHERE id=%s",
                (cliente["id"],))
            relido = cur.fetchone()
            if not relido or (relido.get("aceita_ofertas_lgpd") is True) != aceita:
                conn.rollback()
                return jsonify({
                    "erro": "Não foi possível confirmar o "
                            "consentimento de ofertas. Nada foi "
                            "registrado."}), 500
            conn.commit()
        return jsonify(_status_ofertas(dict(relido), True)), 200
    except Exception:
        return jsonify({"erro": "Não foi possível gravar o "
                                 "consentimento de ofertas agora. "
                                 "Nada foi registrado."}), 500


@parceiros_bp.route("/api/parceiros/clientes/<int:cliente_id>/consentimento",
                    methods=["POST", "OPTIONS"])
@login_required_api
def consentimento_ofertas(cliente_id):
    """Rota antiga do ADM: TRAVADA. Consentimento de ofertas so pela
    propria empresa, na conta dela (POST /api/lgpd/ofertas). Quem ja
    tem consentimento gravado continua valendo na carteira."""
    return jsonify({"erro": ERRO_SO_EMPRESA_OFERTAS,
                    "erro_codigo": "lgpd-so-empresa"}), 403


def _parceiro_logado(cur, ctx):
    if (ctx.get("role") or "").upper() not in ROLES_PARCEIRO:
        return None
    cur.execute(
        "SELECT * FROM public.parceiros_edras WHERE usuario_id=%s AND ativo IS TRUE",
        (str(ctx.get("usuario_id") or ""),))
    return cur.fetchone()


def _perfil_anbima(cliente, tipos_investimento):
    perfil = (cliente.get("perfil_risco_retorno") or "").strip().lower()
    if "arroj" in perfil:
        return "Arrojado"
    if "moder" in perfil:
        return "Moderado"
    if "conserv" in perfil:
        return "Conservador"
    tipos = {str(t or "").upper() for t in tipos_investimento}
    if tipos & {"ACOES", "CRIPTO", "FII"}:
        return "Arrojado"
    if tipos & {"FUNDO", "PREVIDENCIA"}:
        return "Moderado"
    return "Conservador"


def _saude_empresa(cliente):
    score = cliente.get("score")
    try:
        score = float(score) if score is not None else None
    except (TypeError, ValueError):
        score = None
    if score is not None:
        if score >= 70:
            return "Funcionando — saudável"
        if score >= 45:
            return "Funcionando com atenção"
        return "Capenga — atenção ao risco"
    if float(cliente.get("renda_mensal") or 0) > 0:
        return "Funcionando — com renda registrada"
    return "Sem movimento recente registrado"


@parceiros_bp.route("/api/parceiros/minha-carteira", methods=["GET", "OPTIONS"])
@login_required_api
def minha_carteira():
    """Carteira do parceiro logado, minimizada por tipo no servidor."""
    ctx = _ctx()
    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            parceiro = _parceiro_logado(cur, ctx)
            if not parceiro:
                return jsonify({"erro": "Acesso restrito ao parceiro."}), 403
            cur.execute(
                "UPDATE public.parceiros_edras SET total_acessos=total_acessos+1, "
                "ultimo_acesso_em=NOW() WHERE id=%s", (parceiro["id"],))
            _auditar(cur, parceiro["id"], "carteira-aberta", ctx.get("email"))
            # Sigilo: so cliente com consentimento vigente aparece.
            cur.execute(
                "SELECT c.* FROM public.clientes_consultoria c "
                "JOIN public.parceiro_clientes pc ON pc.cliente_id=c.id "
                "WHERE pc.parceiro_id=%s AND c.aceita_ofertas_lgpd IS TRUE "
                "ORDER BY c.nome ASC LIMIT 500", (parceiro["id"],))
            clientes = [dict(r) for r in cur.fetchall()]
            if not parceiro.get("carteira_liberada"):
                conn.commit()
                return jsonify({
                    "ok": True, "tipo": parceiro["tipo"],
                    "carteira_liberada": False,
                    "total_clientes": len(clientes),
                    "clientes": [],
                    "aviso": "Carteira ainda não liberada. Fale com a "
                             "administração para liberar após a compra.",
                }), 200
            saida = []
            for c in clientes:
                contato = c.get("whatsapp") or c.get("telefone") or c.get("email")
                base = {
                    "id": c["id"], "nome": c.get("nome"),
                    # Reforma Tributária: só o rótulo da normativa do
                    # período (antiga/transição/nova), sem dado novo
                    # além do faturamento/saúde já minimizados.
                    "normativa_fiscal": normativa_da_competencia(
                        None, c.get("normativa_fiscal") or "AUTOMATICA"),
                    "interesse": c.get("interesse_parceria"),
                    "contato": contato,
                    "responsavel": c.get("responsavel_contato") or c.get("nome"),
                }
                if parceiro["tipo"] == "PAY":
                    base.update({
                        "faturamento_mensal": _s(c.get("faturamento_mensal")
                                                  or c.get("renda_mensal")),
                        "maquininha_atual": c.get("maquininha_atual"),
                        "ofertas_atuais": c.get("ofertas_atuais"),
                    })
                else:
                    cur.execute(
                        "SELECT tipo, COALESCE(SUM(valor),0) AS total "
                        "FROM public.cliente_investimentos WHERE cliente_id=%s "
                        "GROUP BY tipo", (c["id"],))
                    inv = {r["tipo"]: float(r["total"] or 0) for r in cur.fetchall()}
                    cur.execute(
                        "SELECT banco, tipo_conta, conta, saldo "
                        "FROM public.cliente_bancos WHERE cliente_id=%s "
                        "ORDER BY saldo DESC LIMIT 1", (c["id"],))
                    banco = cur.fetchone() or {}
                    conta = str(banco.get("conta") or "")
                    cur.execute(
                        "SELECT testamento, holding_familiar, status_atendimento "
                        "FROM public.planos_sucessao WHERE cliente_id=%s LIMIT 1",
                        (c["id"],))
                    sucessao = cur.fetchone() or {}
                    base.update({
                        "investimento_atual": sum(inv.values()),
                        "previdencia_atual": inv.get("PREVIDENCIA", 0),
                        "saldo": _s(banco.get("saldo")),
                        "conta": (f"{banco.get('banco') or ''} "
                                  f"{banco.get('tipo_conta') or ''} "
                                  f"final {conta[-4:]}").strip() if conta else None,
                        "disponibilidade": c.get("disponibilidade_investimento"),
                        "perfil_risco_retorno": _perfil_anbima(c, inv.keys()),
                        "saude_empresa": _saude_empresa(c),
                        "sucessao_patrimonial": (
                            f"testamento {sucessao.get('testamento') or 'NAO'}, "
                            f"holding {sucessao.get('holding_familiar') or 'NAO'}"
                            if sucessao else "sem plano registrado"),
                    })
                saida.append(base)
            cur.execute(
                "SELECT cliente_id, canal, resultado, criado_em "
                "FROM public.parceiro_ofertas WHERE parceiro_id=%s "
                "ORDER BY criado_em DESC LIMIT 100", (parceiro["id"],))
            ofertas = [dict(r) for r in cur.fetchall()]
            conn.commit()
            return jsonify({"ok": True, "tipo": parceiro["tipo"],
                            "carteira_liberada": True,
                            "total_clientes": len(saida),
                            "clientes": _s(saida),
                            "ofertas": _s(ofertas)}), 200
    except Exception as e:
        return _erro_parceiros_indisponivel(e)


@parceiros_bp.route("/api/parceiros/minha-carteira/oferta",
                    methods=["POST", "OPTIONS"])
@login_required_api
def registrar_oferta():
    """Oferta/indicacao do parceiro: so carteira liberada, cliente na
    carteira e consentimento LGPD vigente."""
    ctx = _ctx()
    data = request.get_json(silent=True) or {}
    cliente_id = data.get("cliente_id")
    if not str(cliente_id).isdigit():
        return jsonify({"erro": "Escolha o cliente."}), 400
    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            parceiro = _parceiro_logado(cur, ctx)
            if not parceiro:
                return jsonify({"erro": "Acesso restrito ao parceiro."}), 403
            if not parceiro.get("carteira_liberada"):
                return jsonify({"erro": "Carteira ainda não liberada."}), 403
            cur.execute(
                "SELECT c.id FROM public.clientes_consultoria c "
                "JOIN public.parceiro_clientes pc ON pc.cliente_id=c.id "
                "WHERE pc.parceiro_id=%s AND c.id=%s "
                "AND c.aceita_ofertas_lgpd IS TRUE",
                (parceiro["id"], int(cliente_id)))
            if not cur.fetchone():
                return jsonify({
                    "erro": "Cliente fora da carteira ou sem consentimento "
                            "de ofertas vigente."}), 403
            cur.execute(
                "INSERT INTO public.parceiro_ofertas "
                "(parceiro_id, cliente_id, canal, resultado) VALUES (%s,%s,%s,%s) "
                "RETURNING id",
                (parceiro["id"], int(cliente_id),
                 str(data.get("canal") or "").strip()[:80] or None,
                 str(data.get("resultado") or "").strip()[:200] or None))
            oferta_id = cur.fetchone()["id"]
            _auditar(cur, parceiro["id"], "oferta-registrada", ctx.get("email"),
                     f"cliente {cliente_id}")
            conn.commit()
            return jsonify({"ok": True, "id": oferta_id}), 201
    except Exception as e:
        return _erro_parceiros_indisponivel(e)
