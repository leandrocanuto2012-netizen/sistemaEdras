"""Blueprint EDRAS 360° — Cadastro do Cliente (ADM), Sucessão Patrimonial,
Planejamento Fiscal e Leads do site público.

Padrão seguido: o mesmo de routes_consultoria.py (psycopg direto no
Supabase, sem ORM em runtime): get_db(), login_required_api delegado à
config do app, _resolver_empresa_id() e checagem defensiva de tabelas
(to_regclass) para devolver erro claro quando a migração ainda não foi
rodada no Supabase.

Tabelas (sql/01-cadastro-sucessao-fiscal.sql — RODAR NO SUPABASE):
  clientes_consultoria, cliente_patrimonio, cliente_investimentos,
  cliente_bancos, cliente_cartoes, cliente_metas, cliente_documentos,
  cliente_seguros, planos_sucessao, planejamentos_fiscais, fiscal_cnaes,
  leads_site. O cadastro completo do site usa ainda a coluna
  leads_site.dados_completos (JSONB), criada por
  sql/02-lead-completo.sql — RODAR NO SUPABASE DEPOIS da primeira
  migração. Sem ela, o endpoint de cadastro completo devolve 503.

Acesso: cadastro, sucessão, fiscal e leads exigem login; escrita e leitura
do cadastro exigem perfil ADM (SUPERADMIN, CONSULTOR ou ADMIN).
ADMIN_CLIENTE é cliente, não administrador. Os endpoints públicos de lead
(POST /api/public/lead e POST /api/public/lead-completo) não exigem login
— são o formulário do site público (static/site.html). O envio público
NUNCA cria cliente direto: vira lead (status NOVO) e só o ADM revisa e
converte. A assinatura do contrato (POST /api/public/contrato-assinar)
cria a conta do cliente quando o lead informa a senha de acesso — é
assim que o cliente consegue entrar depois de assinar.

Cliente SEM conta (prospecção de crédito): o cadastro manual do ADM
(POST /api/planejamento/clientes, com confirmação da senha do ADM)
grava só em clientes_consultoria (sem_conta=TRUE, segmento, interesse/
valor de crédito, origem, usa EDRAS/ERP) — NÃO cria usuario/login.
GET /api/planejamento/clientes-sem-conta é o mapa de oportunidades.
Se o ADM quiser, POST /api/planejamento/clientes/<id>/criar-login
(também com senha do ADM) cria o login a partir desse cadastro,
reutilizando _criar_conta_cliente; sem isso, o cliente segue sem conta.
Editar (PUT) e excluir (DELETE) o cadastro também exigem a senha do
ADM, com duplicado 409 na edição e leitura de volta. Cliente
duplicado é NEGADO (regra do dono, 17/12/2026): mesmo documento
(CPF/CNPJ, só dígitos), mesmo e-mail ou mesmo nome+e-mail dentro da
mesma empresa/escopo (clientes_consultoria.empresa_id) devolve 409
"já é cadastrado" nomeando o campo que bateu, sem gravar nada e sem
opção de cadastrar mesmo assim. CPF ou CNPJ válido é OBRIGATÓRIO
no cadastro novo (dono, 17/12/2026): sem documento ou com dígito
verificador inválido não cadastra (400 pt/en/es) — vale cadastro
manual do ADM, cadastro completo do site e conversão de lead.
Cliente antigo sem documento não é apagado nem bloqueado: continua
listando e editando; só a edição que mexe no documento exige
documento válido (não pode apagar/trocar por inválido). Nome igual
sozinho NÃO bloqueia
(homônimo legítimo, com e-mail/documento diferentes). A mesma regra
vale na edição (excluindo o próprio) e na conversão de lead. Essas funções
(cliente sem conta, mapa, criar login, editar/excluir) são só do ADM
de verdade (ADMIN/SUPERADMIN): CONSULTOR não entra (17/12/2026).
Consentimento LGPD NÃO é registrado pelo ADM no cadastro/edição:
só a própria empresa registra, na conta dela (/api/lgpd/aceite e
/api/lgpd/ofertas). Login criado pelo ADM nasce com troca de senha
obrigatória no primeiro acesso (usuarios.troca_senha_obrigatoria).

Autenticação: o papel usado aqui é o papel real do banco (sessão criada
pelo /api/login). Sessão sem papel não é ADM, e o perfil escolhido na
tela de login nunca decide o acesso.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import unicodedata
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal
from functools import wraps

from flask import Blueprint, request, jsonify, current_app, Response
import psycopg
from psycopg.rows import dict_row
from werkzeug.security import check_password_hash, generate_password_hash

from services.pix_automatico import (
    registrar_autorizacao,
    status_pix_para_assinatura,
)
from services.reforma_tributaria import (
    impacto_faturamento,
    setor_codigo_do_segmento,
    normalizar_cnae,
    normalizar_cnaes_secundarios,
    normalizar_normativa,
    normalizar_regime,
)
from services.saas import PLANO_CODIGO, PLANO_TRIAL_DIAS, PLANO_VALOR_MENSAL
from services.validacao import (
    ErroValidacao,
    aceite_lgpd,
    corpo_json,
    data_valida,
    documento_valido,
    email_valido,
    imagem_base64_valida,
    normalizar_telefone,
    numero,
    telefone_opcional,
    telefone_valido,
    texto,
)

planejamento_bp = Blueprint("planejamento", __name__)

MAX_DOC_BYTES = 5 * 1024 * 1024  # 5 MB por documento anexado
ROLES_ADM = {"ADMIN", "SUPERADMIN", "CONSULTOR"}
# ADM de verdade: cliente sem conta/mapa/criar login/editar/excluir e
# consulta de aceite/ofertas de outra empresa NAO sao do CONSULTOR.
ROLES_ADM_VERDADEIRO = {"ADMIN", "SUPERADMIN"}
TABELAS_NOVAS = [
    "clientes_consultoria", "cliente_patrimonio", "cliente_investimentos",
    "cliente_bancos", "cliente_cartoes", "cliente_metas",
    "cliente_documentos", "cliente_seguros", "planos_sucessao",
    "planejamentos_fiscais", "fiscal_cnaes", "leads_site",
]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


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


def _exigir_adm():
    """Retorna (ctx, None) se o perfil for ADM, ou (None, resposta 403).

    Sem papel na sessão, NÃO é ADM (o padrão antigo era "ADMIN").
    ADMIN_CLIENTE é cliente, não administrador.
    """
    ctx = _ctx()
    role = (ctx.get("role") or "").upper()
    if role not in ROLES_ADM:
        return None, (jsonify({"erro": "Acesso restrito ao administrador."}), 403)
    return ctx, None


def _exigir_adm_verdadeiro():
    """(ctx, None) só para ADMIN/SUPERADMIN; CONSULTOR recebe 403.

    Vale para cliente sem conta, mapa de oportunidades, criar login e
    editar/excluir cadastro. As demais funções do consultor (cadastro
    geral, sucessão, fiscal, leads) seguem com _exigir_adm."""
    ctx = _ctx()
    role = (ctx.get("role") or "").upper()
    if role not in ROLES_ADM_VERDADEIRO:
        return None, (jsonify({
            "erro": "Acesso restrito ao administrador.",
            "erro_codigo": "somente-adm"}), 403)
    return ctx, None


def _normalizar_busca(v):
    txt = unicodedata.normalize("NFKD", str(v or ""))
    return "".join(c for c in txt if not unicodedata.combining(c)).lower().strip()


def _confere_busca(busca, *valores):
    termo = _normalizar_busca(busca)
    if not termo:
        return True
    digitos = re.sub(r"\D", "", termo)
    for v in valores:
        if termo in _normalizar_busca(v):
            return True
        if digitos and len(digitos) >= 3 and digitos in re.sub(r"\D", "", str(v or "")):
            return True
    return False


def _confirmar_senha_adm(cur, ctx):
    """Confirma a senha do ADM logado (cabecalho X-Confirm-Password).

    Retorna None se confere, ou (resposta, status) com erro limpo.
    Senha nunca vai no corpo JSON nem e registrada."""
    senha = request.headers.get("X-Confirm-Password") or ""
    if not senha:
        return jsonify({"erro": "Confirme sua senha para continuar.",
                        "erro_codigo": "senha-confirmacao-ausente"}), 403
    usuario_id = str(ctx.get("usuario_id") or ctx.get("id") or "")
    email = (ctx.get("email") or "").strip().lower()
    row = None
    if usuario_id:
        cur.execute("SELECT senha_hash FROM public.usuarios WHERE id::text = %s LIMIT 1", (usuario_id,))
        row = cur.fetchone()
    if not row and email:
        cur.execute("SELECT senha_hash FROM public.usuarios WHERE LOWER(email) = %s LIMIT 1", (email,))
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


def _resolver_empresa_id(cur):
    """Empresa SEMPRE da sessão do usuário logado.

    ADM (SUPERADMIN/CONSULTOR) pode pedir outra empresa explicitamente
    (query/body) para atender um cliente; cliente nunca vê outra empresa.
    Sessões antigas sem empresa_id caem no legado (primeira empresa).
    """
    ctx = _ctx()
    role = (ctx.get("role") or "").upper()
    emp_id = request.args.get("empresa_id")
    if not emp_id and request.is_json:
        body = request.get_json(silent=True) or {}
        emp_id = body.get("empresa_id")
    if emp_id and role in ROLES_ADM:
        return str(emp_id)
    if ctx.get("empresa_id"):
        return str(ctx["empresa_id"])
    cur.execute("SELECT to_regclass('public.empresas') AS exists")
    if cur.fetchone()["exists"]:
        cur.execute("SELECT id FROM public.empresas ORDER BY created_at ASC LIMIT 1")
        row = cur.fetchone()
        if row:
            return str(row["id"])
    return os.getenv("DEFAULT_EMPRESA_ID", "00000000-0000-0000-0000-000000000001")


def _eh_master(ctx=None):
    """Master = SUPERADMIN (dono da plataforma): enxerga todas as
    empresas. ADMIN comum segue no escopo da empresa da sessão (ou da
    empresa pedida explicitamente, como já era); CONSULTOR idem e
    continua fora do cliente sem conta/mapa."""
    ctx = ctx if ctx is not None else _ctx()
    return (ctx.get("role") or "").upper() == "SUPERADMIN"


def _empresa_pedida():
    emp_id = request.args.get("empresa_id")
    if not emp_id and request.is_json:
        emp_id = (request.get_json(silent=True) or {}).get("empresa_id")
    emp_id = str(emp_id).strip() if emp_id else ""
    return emp_id or None


def _escopo_leitura(cur):
    """Escopo de LEITURA das listas de clientes/carteiras/mapa.

    Retorna empresa_id (str) para filtrar, ou None = todas as empresas
    (só o master sem empresa pedida). Master NUNCA cai na primeira
    empresa cadastrada: sem pedido, vê o consolidado."""
    ctx = _ctx()
    pedida = _empresa_pedida()
    if _eh_master(ctx):
        return pedida  # None = consolidado de todas
    return _resolver_empresa_id(cur)


def _paginacao(padrao=200, maximo=1000):
    try:
        limite = int(request.args.get("limite") or padrao)
    except (TypeError, ValueError):
        limite = padrao
    try:
        offset = int(request.args.get("offset") or 0)
    except (TypeError, ValueError):
        offset = 0
    return max(1, min(limite, maximo)), max(0, offset)


def _empresas_para_seletor(cur):
    """Empresas (id/nome) para o seletor do master; [] se não houver
    tabela de empresas (nunca inventa empresa)."""
    try:
        cur.execute("SELECT to_regclass('public.empresas') AS exists")
        if not cur.fetchone()["exists"]:
            return []
        cols = _colunas(cur, "empresas")
        nome_expr = "nome" if "nome" in cols else (
            "razao_social" if "razao_social" in cols else "id::text")
        cur.execute(
            f"SELECT id::text AS id, {nome_expr} AS nome "
            "FROM public.empresas ORDER BY nome ASC")
        return [{"id": str(r["id"]), "nome": r.get("nome") or str(r["id"])}
                for r in cur.fetchall()]
    except Exception:
        return []


def _empresa_do_cliente(cur, cliente_id):
    """Empresa dona do cliente para detalhe/edição/exclusão/criar-login:
    master alcança cliente de qualquer empresa; os demais seguem no
    escopo resolvido da sessão (cliente de outra empresa = 404)."""
    if _eh_master():
        cur.execute(
            "SELECT empresa_id::text AS empresa_id "
            "FROM public.clientes_consultoria WHERE id = %s",
            (cliente_id,))
        row = cur.fetchone()
        if row:
            return str(row["empresa_id"])
    return _resolver_empresa_id(cur)


def _tabela_existe(cur, nome):
    cur.execute("SELECT to_regclass(%s) AS reg", (f"public.{nome}",))
    return bool(cur.fetchone()["reg"])


def _tabelas_ok(cur):
    """Verifica a migração; devolve (True, None) ou (False, mensagem)."""
    faltando = [t for t in TABELAS_NOVAS if not _tabela_existe(cur, t)]
    if faltando:
        return False, (
            "Migração pendente: rode sql/01-cadastro-sucessao-fiscal.sql "
            f"no Supabase. Tabelas ausentes: {', '.join(faltando)}."
        )
    return True, None


def _num(v, padrao=0.0):
    try:
        if v is None or v == "":
            return padrao
        return float(v)
    except (TypeError, ValueError):
        return padrao


def _s(obj):
    """Serializa linha do psycopg para JSON (Decimal/date/datetime)."""
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {k: _s(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_s(v) for v in obj]
    return obj


def _cliente_pertence(cur, empresa_id, cliente_id):
    cur.execute(
        "SELECT id FROM public.clientes_consultoria "
        "WHERE id = %s AND empresa_id::text = %s",
        (cliente_id, empresa_id),
    )
    return cur.fetchone() is not None


def _totais_cliente(cur, empresa_id, cliente_id):
    totais = {
        "patrimonio": 0.0, "investimentos": 0.0, "previdencia": 0.0,
        "bancos_saldo": 0.0, "seguros_capital": 0.0, "metas_total": 0.0,
    }
    consultas = [
        ("patrimonio", "SELECT COALESCE(SUM(valor),0) AS t FROM public.cliente_patrimonio WHERE cliente_id=%s AND empresa_id::text=%s"),
        ("investimentos", "SELECT COALESCE(SUM(valor),0) AS t FROM public.cliente_investimentos WHERE cliente_id=%s AND empresa_id::text=%s"),
        ("previdencia", "SELECT COALESCE(SUM(valor),0) AS t FROM public.cliente_investimentos WHERE cliente_id=%s AND empresa_id::text=%s AND tipo='PREVIDENCIA'"),
        ("bancos_saldo", "SELECT COALESCE(SUM(saldo),0) AS t FROM public.cliente_bancos WHERE cliente_id=%s AND empresa_id::text=%s"),
        ("seguros_capital", "SELECT COALESCE(SUM(capital_segurado),0) AS t FROM public.cliente_seguros WHERE cliente_id=%s AND empresa_id::text=%s"),
        ("metas_total", "SELECT COALESCE(SUM(valor_alvo),0) AS t FROM public.cliente_metas WHERE cliente_id=%s AND empresa_id::text=%s"),
    ]
    for chave, sql in consultas:
        cur.execute(sql, (cliente_id, empresa_id))
        totais[chave] = _num(cur.fetchone()["t"])
    return totais


def _colunas(cur, tabela):
    """Colunas reais da tabela no Supabase (a tabela viva decide)."""
    cur.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %s",
        (tabela,),
    )
    return {r["column_name"] for r in cur.fetchall()}


def _inserir_colunas_conhecidas(cur, tabela, valores, obrigatorias=()):
    """INSERT com apenas as colunas que existem na tabela viva.

    ``obrigatorias`` lista colunas que NÃO podem ser descartadas em
    silêncio: se uma delas não existe na tabela viva, falha com erro
    claro em vez de criar um registro quebrado (ex.: usuário sem
    senha_hash, que depois nunca consegue entrar — causa encontrada
    2026-12-11, sql/06).

    Retorna a linha inserida (id como texto)."""
    existentes = _colunas(cur, tabela)
    faltando = [
        c for c in obrigatorias
        if c not in existentes and valores.get(c) is not None
    ]
    if faltando:
        raise RuntimeError(
            f"Tabela public.{tabela} sem coluna(s) obrigatória(s): "
            f"{', '.join(faltando)}. Rode a migração correspondente "
            f"(ex.: sql/06-usuarios-colunas-faltantes.sql) no Supabase."
        )
    cols = [c for c, v in valores.items() if c in existentes and v is not None]
    if not cols:
        raise RuntimeError(f"Tabela public.{tabela} sem colunas conhecidas.")
    cur.execute(
        f"INSERT INTO public.{tabela} ({', '.join(cols)}) "
        f"VALUES ({', '.join(['%s'] * len(cols))}) RETURNING id::text AS id",
        [valores[c] for c in cols],
    )
    return cur.fetchone()


def _criar_conta_cliente(cur, nome, email, senha, empresa_nome, cnpj=None,
                         segmento=None, pix_cpf=None, pix_consentimento=False,
                         origem="CONTRATO", troca_senha_obrigatoria=False,
                         documento=None):
    """Cria empresas + usuarios + assinatura TRIAL para um cliente novo.

    Usado pela conversão do lead (ADM, senha temporária), pelo criar
    login do ADM (senha inicial definida/gerada) e pela assinatura
    do contrato (senha criada pelo próprio cliente). Quando a senha
    não foi criada pelo próprio cliente (troca_senha_obrigatoria),
    o usuário nasce com a flag e o servidor só libera o uso normal
    depois da troca no primeiro acesso. Nunca sobrescreve
    um usuário existente: se o e-mail já tem conta, devolve
    {"criada": False, "motivo": "usuario_existente"}.

    Retorna {"criada": bool, "empresa_id", "usuario_id",
    "senha_temporaria" (só quando gerada aqui), "assinatura",
    "motivo_assinatura", "pix", "motivo"}. A falta da migração sql/04
    não derruba o fluxo: a conta é criada mesmo sem a assinatura, e o
    motivo volta no retorno.
    """
    email = (email or "").strip().lower()
    if not email or not EMAIL_RE.match(email):
        return {"criada": False, "motivo": "E-mail inválido."}
    # usuarios.email é global (sem escopo de empresa): o lock serializa
    # criações paralelas com o mesmo e-mail em qualquer caminho.
    cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",
                (f"usuario-email:{email}",))
    cur.execute(
        "SELECT id FROM public.usuarios WHERE LOWER(TRIM(email)) = %s LIMIT 1",
        (email,),
    )
    if cur.fetchone():
        return {"criada": False, "motivo": "usuario_existente"}

    # Documento do cadastro: PJ grava em empresas.cnpj (UNIQUE no banco)
    # e PF em empresas.documento_responsavel (mesma regra do cadastro
    # público /api/saas/registro). Sem checar antes, CNPJ já cadastrado
    # estourava a UNIQUE, derrubava a transação inteira e a assinatura
    # do contrato não gravava (500 genérico) — defeito de 22/12/2026.
    # Agora duplicado devolve motivo claro e quem chamou decide (no
    # contrato, a assinatura grava e a conta não duplica).
    doc_digitos = re.sub(r"\D", "", str(documento or cnpj or ""))
    if len(doc_digitos) not in (11, 14):
        # Chamadores antigos passavam o documento só em pix_cpf.
        pix_digitos = re.sub(r"\D", "", str(pix_cpf or ""))
        if len(pix_digitos) in (11, 14):
            doc_digitos = pix_digitos
    cnpj_digitos = doc_digitos if len(doc_digitos) == 14 else None
    cpf_digitos = doc_digitos if len(doc_digitos) == 11 else None
    if cnpj_digitos and "cnpj" in _colunas(cur, "empresas"):
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",
                    (f"cnpj:{cnpj_digitos}",))
        cur.execute(
            "SELECT id FROM public.empresas "
            "WHERE regexp_replace(COALESCE(cnpj, ''), '\\D', '', 'g') = %s "
            "LIMIT 1",
            (cnpj_digitos,),
        )
        if cur.fetchone():
            return {
                "criada": False,
                "motivo": ("Este CNPJ já é cadastrado no EDRAS 360°. "
                           "Entre com a conta existente em /entrar ou "
                           "fale com a equipe para vincular o acesso."),
                "erro_codigo": "documento-existente",
                "campo": "documento",
            }
    if cpf_digitos:
        cur.execute(
            "ALTER TABLE public.empresas ADD COLUMN IF NOT EXISTS "
            "documento_responsavel TEXT")
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",
                    (f"documento:{cpf_digitos}",))
        cur.execute(
            "SELECT id FROM public.empresas WHERE "
            "regexp_replace(COALESCE(documento_responsavel, ''), "
            "'\\D', '', 'g') = %s LIMIT 1",
            (cpf_digitos,),
        )
        if cur.fetchone():
            return {
                "criada": False,
                "motivo": ("Este CPF já é cadastrado no EDRAS 360°. "
                           "Entre com a conta existente em /entrar ou "
                           "fale com a equipe para vincular o acesso."),
                "erro_codigo": "documento-existente",
                "campo": "documento",
            }

    empresa = _inserir_colunas_conhecidas(cur, "empresas", {
        "nome": empresa_nome or nome,
        "razao_social": empresa_nome or nome,
        "cnpj": cnpj_digitos,
        "documento_responsavel": cpf_digitos,
        "setor_codigo": setor_codigo_do_segmento(segmento),
        "porte": "ME",
    })
    empresa_id = empresa["id"]

    senha_temporaria = None
    if not senha:
        senha_temporaria = secrets.token_urlsafe(9)
        senha = senha_temporaria
    if troca_senha_obrigatoria:
        # Coluna criada na hora (sem migração manual), mesmo padrão
        # das colunas de prospecção/parceiros.
        cur.execute(
            "ALTER TABLE public.usuarios ADD COLUMN IF NOT EXISTS "
            "troca_senha_obrigatoria BOOLEAN NOT NULL DEFAULT FALSE")
    usuario = _inserir_colunas_conhecidas(cur, "usuarios", {
        "empresa_id": empresa_id,
        "nome": nome,
        "email": email,
        "senha_hash": generate_password_hash(senha),
        "perfil": "ADMIN_CLIENTE",
        "role": "ADMIN_CLIENTE",
        "ativo": True,
        "troca_senha_obrigatoria": True if troca_senha_obrigatoria else None,
    }, obrigatorias=("email", "senha_hash"))
    usuario_id = usuario["id"]

    assinatura = None
    motivo_assinatura = None
    if _tabela_existe(cur, "assinaturas"):
        trial_ate = datetime.now(timezone.utc) + timedelta(days=PLANO_TRIAL_DIAS)
        cur.execute(
            """
            INSERT INTO public.assinaturas
                (empresa_id, plano_codigo, status, trial_ate, valor_mensal,
                 pix_automatico_status)
            VALUES (%s, %s, 'TRIAL', %s, %s, %s)
            RETURNING id::text AS id, trial_ate
            """,
            (str(empresa_id), PLANO_CODIGO, trial_ate,
             PLANO_VALOR_MENSAL, status_pix_para_assinatura()),
        )
        row = cur.fetchone()
        assinatura = {
            "plano": PLANO_CODIGO,
            "status": "TRIAL",
            "trial_ate": row["trial_ate"].isoformat() if row and row["trial_ate"] else None,
            "valor_mensal": PLANO_VALOR_MENSAL,
        }
    else:
        motivo_assinatura = (
            "Migração pendente: rode sql/04-plano-assinatura-pix.sql no Supabase."
        )

    pix_info = None
    pix_cpf_digitos = re.sub(r"\D", "", str(pix_cpf or ""))
    if pix_consentimento and len(pix_cpf_digitos) == 11:
        pix_info = registrar_autorizacao(
            cur, empresa_id, usuario_id, pix_cpf_digitos, origem=origem,
        )

    return {
        "criada": True,
        "empresa_id": str(empresa_id),
        "usuario_id": str(usuario_id),
        "senha_temporaria": senha_temporaria,
        "assinatura": assinatura,
        "motivo_assinatura": motivo_assinatura,
        "pix": pix_info,
        "troca_senha_obrigatoria": bool(troca_senha_obrigatoria),
    }


# ============================================================================
# LEAD PÚBLICO — formulário do site (sem login)
# ============================================================================
def _lead_duplicado(cur, email, whatsapp):
    """Lead NOVO já existente com o mesmo e-mail E o mesmo WhatsApp.

    Escolha de desenho (2026-12-12): repetição exata (mesmo e-mail +
    mesmo telefone, ou mesmo e-mail sem telefone dos dois lados)
    devolve o lead existente em vez de duplicar. Mesmo e-mail com
    telefone diferente é contato novo legítimo e entra como lead novo.
    O advisory lock por e-mail serializa envios paralelos idênticos.
    """
    cur.execute(
        "SELECT pg_advisory_xact_lock(hashtext(%s))",
        (f"lead:{email}",),
    )
    digitos = normalizar_telefone(whatsapp or "")
    cur.execute(
        """SELECT id, whatsapp FROM public.leads_site
           WHERE LOWER(email) = %s AND status = 'NOVO'
           ORDER BY id ASC""",
        (email,),
    )
    for row in cur.fetchall():
        existentes = normalizar_telefone(row.get("whatsapp") or "")
        if existentes == digitos:
            return row["id"]
    return None


@planejamento_bp.route("/api/public/lead", methods=["POST", "OPTIONS"])
def lead_publico():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    try:
        data = corpo_json(request)
        nome = texto(data, "nome", max_len=160, rotulo="nome")
        email = email_valido(data)
        whatsapp = telefone_opcional(data, "whatsapp", rotulo="WhatsApp")
        empresa = texto(data, "empresa", max_len=160, rotulo="empresa")
        segmento = texto(data, "segmento", max_len=100, rotulo="segmento")
        faixa = texto(data, "faturamento_faixa", padrao="NAO_INFORMADO",
                      max_len=30, rotulo="faixa de faturamento") or "NAO_INFORMADO"
        interesse = texto(data, "interesse", max_len=2000, rotulo="interesse")
    except ErroValidacao as e:
        corpo, status = e.resposta()
        return jsonify(corpo), status

    if len(nome) < 2:
        return jsonify({"erro": "Informe seu nome.", "campo": "nome"}), 400
    if empresa and len(empresa) < 2:
        return jsonify({"erro": "Informe o nome da empresa.", "campo": "empresa"}), 400
    if not aceite_lgpd(data, "lgpd_aceite"):
        return jsonify({"erro": "É necessário aceitar o termo LGPD para receber o relatório.", "campo": "lgpd_aceite"}), 400
    if faixa not in {"ATE_30K", "30K_100K", "100K_500K", "ACIMA_500K", "NAO_INFORMADO"}:
        faixa = "NAO_INFORMADO"

    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            existente = _lead_duplicado(cur, email, whatsapp)
            if existente is not None:
                conn.commit()
                return jsonify({
                    "ok": True,
                    "lead_id": existente,
                    "duplicado": True,
                    "mensagem": "Cadastro já recebido. A equipe EDRAS vai entrar em contato para preparar o seu relatório 360°.",
                }), 200
            cur.execute(
                """INSERT INTO public.leads_site
                   (nome, email, whatsapp, empresa, segmento, faturamento_faixa,
                    interesse, origem, status, lgpd_aceite)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, 'SITE_PUBLICO', 'NOVO', TRUE)
                   RETURNING id""",
                (nome, email, whatsapp, empresa, segmento, faixa, interesse),
            )
            lead_id = cur.fetchone()["id"]
            conn.commit()
        # Aviso de novo lead só para admin que optou (best-effort).
        try:
            from services.notificacoes import notificar_admins_novo_lead
            notificar_admins_novo_lead(lead_id, nome, empresa, "site")
        except Exception:
            pass
        return jsonify({
            "ok": True,
            "lead_id": lead_id,
            "mensagem": "Cadastro recebido. A equipe EDRAS vai entrar em contato para preparar o seu relatório 360°.",
        }), 201
    except Exception as e:
        current_app.logger.warning(f"lead público falhou: {e}")
        return jsonify({"erro": "Não foi possível registrar o cadastro. Tente novamente mais tarde."}), 500


# ============================================================================
# LEAD COMPLETO PÚBLICO — cadastro completo do site (sem login)
# ============================================================================
def _coluna_dados_completos(cur):
    """True se leads_site.dados_completos existe (migração lead_completo)."""
    cur.execute(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = 'leads_site' "
        "AND column_name = 'dados_completos'"
    )
    return cur.fetchone() is not None


# Limites = colunas VARCHAR de public.clientes_consultoria (sql/01):
# acima disso é 400 nomeando o campo, nunca truncar nem 500 de coluna.
LIMITES_TEXTO_CLIENTE = {
    "nome": 160, "empresa_trabalho": 160, "conjuge_nome": 160,
    "endereco_logradouro": 200, "fonte_renda": 200,
    "endereco_numero": 20, "endereco_complemento": 100,
    "endereco_bairro": 100, "endereco_cidade": 100, "endereco_uf": 2,
    "endereco_cep": 10, "profissao": 120, "conjuge_profissao": 120,
    "rg": 20, "observacoes": 5000,
}


def _limpar_cliente_publico(raw):
    """Valida o dicionário 'cliente' do site para os campos do cadastro ADM.

    Tipo errado, documento inválido, data impossível ou renda não
    numérica viram ErroValidacao (400 nomeando o campo) — nada é
    descartado em silêncio nem gravado inválido.
    """
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ErroValidacao("cliente", "O bloco de dados do cliente deve ser um objeto válido.")
    limpo = {}
    for campo in CAMPOS_CLIENTE:
        if campo in ("lgpd_aceite", "status"):
            continue
        valor = raw.get(campo)
        if valor is None or (isinstance(valor, str) and not valor.strip()):
            continue
        caminho = f"cliente.{campo}"
        if campo in CAMPOS_NUMERICOS_CLIENTE:
            limpo[campo] = numero(valor, caminho, rotulo=campo)
        elif campo == "dependentes":
            qtd = numero(valor, caminho, rotulo="dependentes", teto=50)
            limpo[campo] = int(qtd)
        elif campo in ("documento", "conjuge_documento"):
            if not isinstance(valor, str) or not documento_valido(valor):
                raise ErroValidacao(caminho, "Informe um CPF ou CNPJ válido.")
            limpo[campo] = valor.strip()[:30]
        elif campo in ("data_nascimento", "conjuge_data_nascimento"):
            limpo[campo] = data_valida(valor, caminho, rotulo="data de nascimento",
                                       nao_futura=True)
        elif campo in ("telefone", "whatsapp", "conjuge_telefone"):
            if not isinstance(valor, str) or not telefone_valido(valor):
                raise ErroValidacao(
                    caminho,
                    f"Informe um {campo} válido com DDD (ex.: (41) 99999-9999).",
                )
            limpo[campo] = valor.strip()[:30]
        elif campo in ("email", "conjuge_email"):
            if not isinstance(valor, str) or not EMAIL_RE.match(valor.strip().lower()):
                raise ErroValidacao(caminho, "Informe um e-mail válido.")
            if len(valor.strip()) > 160:
                raise ErroValidacao(caminho, "O e-mail é muito longo (máximo 160 caracteres).")
            limpo[campo] = valor.strip().lower()
        else:
            if not isinstance(valor, str):
                raise ErroValidacao(caminho, f"O campo {campo} deve ser texto.")
            limite = LIMITES_TEXTO_CLIENTE.get(campo, 200)
            if len(valor.strip()) > limite:
                raise ErroValidacao(
                    caminho,
                    f"O campo {campo} é muito longo (máximo {limite} caracteres).")
            limpo[campo] = valor.strip()
    for campo_min in ("nome", "empresa_trabalho"):
        if campo_min in limpo and len(limpo[campo_min]) < 2:
            raise ErroValidacao(
                f"cliente.{campo_min}",
                "Informe pelo menos 2 caracteres.",
            )
    if limpo.get("tipo_pessoa") not in ("PF", "PJ"):
        limpo.pop("tipo_pessoa", None)
    if limpo.get("estado_civil") not in ("SOLTEIRO", "CASADO", "UNIAO_ESTAVEL", "DIVORCIADO", "VIUVO"):
        limpo.pop("estado_civil", None)
    if limpo.get("regime_bens") not in ("COMUNHAO_PARCIAL", "COMUNHAO_UNIVERSAL", "SEPARACAO_TOTAL", "PARTICIPACAO_FINAL"):
        limpo.pop("regime_bens", None)
    return limpo


def _limpar_lista_publica(lista, recurso):
    """Valida uma lista do site para os campos da sub-tabela correspondente."""
    if lista is None:
        return []
    if not isinstance(lista, list):
        raise ErroValidacao(recurso, f"O bloco {recurso} deve ser uma lista válida.")
    tabela, campos, numericos = SUBRECURSOS[recurso]
    limpa = []
    for item in lista[:50]:
        if not isinstance(item, dict):
            raise ErroValidacao(recurso, f"Cada item de {recurso} deve ser um objeto válido.")
        novo = {}
        tem_algo = False
        for campo in campos:
            valor = item.get(campo)
            if valor is None or (isinstance(valor, str) and not valor.strip()):
                continue
            tem_algo = True
            caminho = f"{recurso}.{campo}"
            if campo in numericos:
                novo[campo] = numero(valor, caminho, rotulo=campo)
            elif campo == "dia_vencimento":
                dia = numero(valor, caminho, rotulo="dia de vencimento", teto=31)
                if dia < 1:
                    raise ErroValidacao(caminho, "O dia de vencimento deve estar entre 1 e 31.")
                novo[campo] = int(dia)
            elif campo == "gerente_telefone":
                if not isinstance(valor, str) or not telefone_valido(valor):
                    raise ErroValidacao(
                        caminho,
                        "Informe um telefone válido com DDD (ex.: (41) 99999-9999).",
                    )
                novo[campo] = valor.strip()[:30]
            elif campo in ("vigencia_inicio", "vigencia_fim", "prazo"):
                novo[campo] = data_valida(valor, caminho, rotulo=campo)
            else:
                if not isinstance(valor, str):
                    raise ErroValidacao(caminho, f"O campo {campo} deve ser texto.")
                limite = 2000 if campo == "observacao" else 200
                if len(valor.strip()) > limite:
                    raise ErroValidacao(
                        caminho,
                        f"O campo {campo} é muito longo (máximo {limite} caracteres).")
                novo[campo] = valor.strip()
        if tem_algo:
            limpa.append(novo)
    return limpa


@planejamento_bp.route("/api/public/lead-completo", methods=["POST", "OPTIONS"])
def lead_completo_publico():
    """Recebe o cadastro completo do site e salva como lead (status NOVO).

    Não cria cliente direto: o ADM revisa o lead em
    static/cadastro-cliente.html e converte quando aprovar. Os documentos
    anexados (base64, até 5 MB cada, no máximo 5) ficam dentro de
    dados_completos.documentos e migram para cliente_documentos na conversão.
    """
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    try:
        data = corpo_json(request)
        nome = texto(data, "nome", max_len=160, rotulo="nome")
        email = email_valido(data)
        whatsapp = telefone_opcional(data, "telefone", rotulo="telefone") \
            or telefone_opcional(data, "whatsapp", rotulo="WhatsApp")
        empresa = texto(data, "empresa", max_len=160, rotulo="empresa")
        segmento = texto(data, "segmento", max_len=100, rotulo="segmento")
        faixa = texto(data, "faturamento_faixa", padrao="NAO_INFORMADO",
                      max_len=30, rotulo="faixa de faturamento") or "NAO_INFORMADO"
        interesse = texto(data, "interesse", max_len=2000, rotulo="interesse")
    except ErroValidacao as e:
        corpo, status = e.resposta()
        return jsonify(corpo), status

    if len(nome) < 2:
        return jsonify({"erro": "Informe seu nome.", "campo": "nome"}), 400
    if empresa and len(empresa) < 2:
        return jsonify({"erro": "Informe o nome da empresa.", "campo": "empresa"}), 400
    if not aceite_lgpd(data, "lgpd"):
        return jsonify({"erro": "É necessário aceitar o termo LGPD para enviar o cadastro.", "campo": "lgpd"}), 400
    if faixa not in {"ATE_30K", "30K_100K", "100K_500K", "ACIMA_500K", "NAO_INFORMADO"}:
        faixa = "NAO_INFORMADO"

    try:
        dados_completos = {
            "cliente": _limpar_cliente_publico(data.get("cliente")),
            "patrimonio": _limpar_lista_publica(data.get("patrimonio"), "patrimonio"),
            "investimentos": _limpar_lista_publica(data.get("investimentos"), "investimentos"),
            "bancos": _limpar_lista_publica(data.get("bancos"), "bancos"),
            "cartoes": _limpar_lista_publica(data.get("cartoes"), "cartoes"),
            "metas": _limpar_lista_publica(data.get("metas"), "metas"),
            "seguros": _limpar_lista_publica(data.get("seguros"), "seguros"),
            "documentos": [],
        }
    except ErroValidacao as e:
        corpo, status = e.resposta()
        return jsonify(corpo), status
    # Cadastro completo do site é cadastro de cliente: CPF/CNPJ
    # válido obrigatório (dono, 17/12/2026). Lead simples de contato
    # (POST /api/public/lead) não é cliente e segue sem documento;
    # a conversão dele exige o documento na hora de virar cliente.
    if not documento_valido(dados_completos["cliente"].get("documento")):
        return _resposta_documento_obrigatorio()
    docs = data.get("documentos")
    if docs is not None and not isinstance(docs, list):
        return jsonify({"erro": "O bloco documentos deve ser uma lista válida.", "campo": "documentos"}), 400
    if isinstance(docs, list):
        for doc in docs[:5]:
            if not isinstance(doc, dict):
                return jsonify({"erro": "Cada documento anexado deve ser um objeto válido.", "campo": "documentos"}), 400
            try:
                b64 = texto(doc, "conteudo_base64", max_len=MAX_DOC_BYTES * 2,
                            rotulo="documento anexado")
                tipo_doc = texto(doc, "tipo_documento", padrao="OUTRO",
                                 max_len=40, rotulo="tipo de documento") or "OUTRO"
                nome_arq = texto(doc, "nome_arquivo", padrao="documento",
                                 max_len=255, rotulo="nome do arquivo") or "documento"
                mime = texto(doc, "mime_type", padrao="application/octet-stream",
                             max_len=100, rotulo="tipo do arquivo") or "application/octet-stream"
            except ErroValidacao as e:
                corpo, status = e.resposta()
                return jsonify(corpo), status
            if not b64:
                continue
            try:
                bruto = base64.b64decode(b64, validate=True)
            except Exception:
                return jsonify({"erro": "Documento anexado inválido.", "campo": "documentos"}), 400
            if len(bruto) > MAX_DOC_BYTES:
                return jsonify({"erro": "Arquivo maior que 5 MB.", "campo": "documentos"}), 400
            dados_completos["documentos"].append({
                "tipo_documento": tipo_doc,
                "nome_arquivo": nome_arq,
                "mime_type": mime,
                "tamanho_bytes": len(bruto),
                "conteudo_base64": b64,
            })

    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            if not _coluna_dados_completos(cur):
                return jsonify({"erro": (
                    "Migração pendente: rode sql/02-lead-completo.sql "
                    "no Supabase (depois de sql/01-cadastro-sucessao-fiscal.sql)."
                )}), 503
            existente = _lead_duplicado(cur, email, whatsapp)
            if existente is not None:
                # Reenvio do cadastro completo (mesmo e-mail + telefone):
                # atualiza os dados do lead em vez de devolver o cadastro
                # velho — senão o contrato assina com o documento novo e
                # o servidor recusa porque o lead guardado tem outro.
                # Contrato já assinado nunca some no reenvio. Documento
                # diferente do já cadastrado recusa sem sobrescrever.
                cur.execute(
                    "SELECT dados_completos, status FROM public.leads_site "
                    "WHERE id = %s",
                    (existente,),
                )
                linha = cur.fetchone() or {}
                dados_antigos = linha.get("dados_completos") or {}
                if not isinstance(dados_antigos, dict):
                    dados_antigos = {}
                doc_antigo = re.sub(
                    r"\D", "",
                    str((dados_antigos.get("cliente") or {})
                        .get("documento") or ""))
                doc_novo = re.sub(
                    r"\D", "",
                    str((dados_completos.get("cliente") or {})
                        .get("documento") or ""))
                if doc_antigo and doc_novo and doc_antigo != doc_novo:
                    conn.rollback()
                    return jsonify({
                        "ok": False,
                        "erro": (
                            "Este e-mail e telefone já têm um cadastro "
                            "com outro CPF/CNPJ. Confira o documento "
                            "informado ou fale com a equipe EDRAS para "
                            "atualizar o cadastro. Nada foi alterado."),
                        "erro_codigo": "lead-documento-divergente",
                        "campo": "cliente.documento",
                    }), 409
                for chave in ("contrato_adesao",
                              "contrato_adesao_historico"):
                    if dados_antigos.get(chave) is not None:
                        dados_completos[chave] = dados_antigos[chave]
                cur.execute(
                    """UPDATE public.leads_site
                       SET nome = %s, whatsapp = %s, empresa = %s,
                           segmento = %s, faturamento_faixa = %s,
                           interesse = %s, dados_completos = %s::jsonb
                       WHERE id = %s""",
                    (nome, whatsapp, empresa, segmento, faixa, interesse,
                     json.dumps(dados_completos), existente),
                )
                conn.commit()
                return jsonify({
                    "ok": True,
                    "lead_id": existente,
                    "duplicado": True,
                    "atualizado": True,
                    "mensagem": "Cadastro atualizado. A equipe EDRAS vai entrar em contato para preparar o seu relatório 360°.",
                }), 200
            cur.execute(
                """INSERT INTO public.leads_site
                   (nome, email, whatsapp, empresa, segmento, faturamento_faixa,
                    interesse, origem, status, lgpd_aceite, dados_completos)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, 'SITE_PUBLICO', 'NOVO', TRUE, %s::jsonb)
                   RETURNING id""",
                (nome, email, whatsapp, empresa, segmento, faixa, interesse,
                 json.dumps(dados_completos)),
            )
            lead_id = cur.fetchone()["id"]
            conn.commit()
        # Aviso de novo lead só para admin que optou (best-effort).
        try:
            from services.notificacoes import notificar_admins_novo_lead
            notificar_admins_novo_lead(lead_id, nome, empresa, "site")
        except Exception:
            pass
        return jsonify({
            "ok": True,
            "lead_id": lead_id,
            "mensagem": "Cadastro completo recebido. A equipe EDRAS vai entrar em contato para preparar o seu relatório 360°.",
        }), 201
    except Exception as e:
        current_app.logger.warning(f"lead completo público falhou: {e}")
        return jsonify({"erro": "Não foi possível registrar o cadastro. Tente novamente mais tarde."}), 500


# ============================================================================
# CONTRATO DE ADESÃO PÚBLICO — assinatura digital após o cadastro (sem login)
# ============================================================================
MAX_ASSINATURA_TEXTO = 700 * 1024  # ~700 KB de texto (base64 ou nome digitado)


@planejamento_bp.route("/api/public/contrato-assinar", methods=["POST", "OPTIONS"])
def contrato_assinar_publico():
    """Registra a assinatura digital do Contrato de Adesão EDRAS 360°.

    Público, como os endpoints de lead: a página static/contrato-adesao.html
    envia lead_id (opcional), nome, documento, email, tipo_assinatura
    (desenho/digitada/upload), assinatura (base64 da imagem ou nome
    digitado) e aceite_lgpd. Gera protocolo e hash SHA-256 de integridade
    e grava tudo em leads_site.dados_completos.contrato_adesao, sem tocar
    no restante dos dados do lead. Sem lead_id, registra só o protocolo
    e o hash na resposta (não há lead para vincular).
    """
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    try:
        data = corpo_json(request)
        nome = texto(data, "nome", max_len=160, rotulo="nome")
        documento = texto(data, "documento", max_len=30, rotulo="documento")
        email = email_valido(data)
        tipo = texto(data, "tipo_assinatura", max_len=20, rotulo="tipo de assinatura")
        senha_acesso = texto(data, "senha_acesso", max_len=200, rotulo="senha de acesso")
    except ErroValidacao as e:
        corpo, status = e.resposta()
        return jsonify(corpo), status
    lead_id = data.get("lead_id")
    assinatura = data.get("assinatura") or ""
    # Criação da conta: a senha informada aqui vira o acesso do cliente
    # ao EDRAS 360° (a conta é criada junto com a assinatura, quando há
    # lead vinculado). Sem senha, só o protocolo é registrado.
    pix_req = data.get("pix_automatico")
    if pix_req is not None and not isinstance(pix_req, dict):
        return jsonify({"erro": "O bloco pix_automatico deve ser um objeto válido.", "campo": "pix_automatico"}), 400
    pix_req = pix_req or {}
    pix_consentimento = pix_req.get("consentimento") is True

    if lead_id is not None:
        if isinstance(lead_id, bool) or not isinstance(lead_id, (int, str)):
            return jsonify({"erro": "lead_id inválido.", "campo": "lead_id"}), 400
        try:
            lead_id = int(lead_id)
        except (TypeError, ValueError):
            return jsonify({"erro": "lead_id inválido.", "campo": "lead_id"}), 400
    if len(nome) < 2:
        return jsonify({"erro": "Informe seu nome completo.", "campo": "nome"}), 400
    if not documento_valido(documento):
        return jsonify({"erro": "Informe um CPF ou CNPJ válido para assinar o contrato.", "campo": "documento"}), 400
    if tipo not in {"desenho", "digitada", "upload"}:
        return jsonify({"erro": "Tipo de assinatura inválido.", "campo": "tipo_assinatura"}), 400
    if not isinstance(assinatura, str) or not assinatura.strip():
        return jsonify({"erro": "Envie a assinatura (desenho, nome digitado ou imagem).", "campo": "assinatura"}), 400
    if len(assinatura) > MAX_ASSINATURA_TEXTO:
        return jsonify({"erro": "Assinatura muito grande (máximo ~700 KB).", "campo": "assinatura"}), 400
    if tipo in {"desenho", "upload"} and not imagem_base64_valida(assinatura):
        return jsonify({
            "erro": "Assinatura inválida: envie a imagem da assinatura "
                    "(desenho na tela ou arquivo PNG/JPG).",
            "campo": "assinatura",
        }), 400
    if tipo == "digitada" and (
        len(assinatura.strip()) < 2
        or not any(c.isalpha() for c in assinatura)
    ):
        return jsonify({
            "erro": "Digite seu nome completo como assinatura.",
            "campo": "assinatura",
        }), 400
    if not aceite_lgpd(data, "aceite_lgpd"):
        return jsonify({"erro": "É necessário aceitar o termo LGPD para assinar o contrato.", "campo": "aceite_lgpd"}), 400
    if senha_acesso and len(senha_acesso) < 8:
        return jsonify({"erro": "A senha de acesso deve ter no mínimo 8 caracteres.", "campo": "senha_acesso"}), 400

    agora = datetime.now()
    data_iso = agora.isoformat(timespec="seconds")
    # Sufixo aleatório de 4 dígitos: duas assinaturas no mesmo segundo
    # para o mesmo lead não podem gerar o mesmo protocolo.
    seq = int.from_bytes(os.urandom(2), "big") % 10000
    protocolo = "EDRAS-%s-%s-%04d" % (
        agora.strftime("%Y%m%d"),
        str(lead_id) if lead_id is not None else "AVULSO",
        seq,
    )
    hash_base = "|".join([
        str(lead_id or ""), nome, documento, email, tipo, data_iso,
        "EDRAS360-CONTRATO-ADESAO",
    ])
    hash_assinatura = hashlib.sha256(hash_base.encode("utf-8")).hexdigest()

    contrato = {
        "protocolo": protocolo,
        "hash": hash_assinatura,
        "tipo_assinatura": tipo,
        "nome": nome,
        "documento": documento,
        "email": email,
        "data_assinatura": data_iso,
        "aceite_lgpd": True,
    }
    if tipo in {"desenho", "upload"}:
        contrato["assinatura_base64"] = assinatura
    else:
        contrato["assinatura_digitada"] = assinatura

    if lead_id is None:
        return jsonify({
            "ok": True,
            "protocolo": protocolo,
            "hash": hash_assinatura,
            "conta_criada": False,
            "conta_motivo": (
                "Sem vínculo ao cadastro: a conta é criada após a revisão "
                "do cadastro pela equipe."
            ),
        }), 201

    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            if not _coluna_dados_completos(cur):
                return jsonify({"erro": (
                    "Migração pendente: rode sql/02-lead-completo.sql "
                    "no Supabase (depois de sql/01-cadastro-sucessao-fiscal.sql)."
                )}), 503
            cur.execute(
                "SELECT * FROM public.leads_site WHERE id = %s",
                (lead_id,),
            )
            lead = cur.fetchone()
            if not lead:
                return jsonify({"erro": "Cadastro (lead) não encontrado."}), 404
            dados = lead.get("dados_completos") or {}
            if not isinstance(dados, dict):
                dados = {}
            # Reassinatura: o protocolo anterior NUNCA some. Ele vai
            # para contrato_adesao_historico (auditável) e a resposta
            # informa o protocolo anterior — escolha documentada em
            # vez de 409, para não travar correção legítima.
            anterior = dados.get("contrato_adesao")
            protocolo_anterior = None
            if isinstance(anterior, dict) and anterior.get("protocolo"):
                protocolo_anterior = anterior["protocolo"]
                historico = dados.get("contrato_adesao_historico")
                if not isinstance(historico, list):
                    historico = []
                historico.append(anterior)
                dados["contrato_adesao_historico"] = historico[-20:]
            dados["contrato_adesao"] = contrato

            # --- Criação da conta do cliente (disparada pela assinatura)
            conta = {"criada": False, "motivo": None}
            if senha_acesso:
                dc_cliente = dados.get("cliente") or {}
                doc_cadastro = re.sub(
                    r"\D", "", str(dc_cliente.get("documento") or "")
                )
                doc_informado = re.sub(r"\D", "", documento)
                # O documento tem de conferir com o cadastro: sem isso,
                # qualquer pessoa com o número do lead criaria a conta.
                if doc_cadastro and doc_cadastro != doc_informado:
                    return jsonify({
                        "erro": "O documento não confere com o cadastro.",
                    }), 403
                doc_digits = doc_informado
                conta = _criar_conta_cliente(
                    cur, nome, email, senha_acesso,
                    empresa_nome=lead.get("empresa") or dc_cliente.get("empresa_trabalho"),
                    cnpj=doc_digits if len(doc_digits) == 14 else None,
                    segmento=lead.get("segmento"),
                    pix_cpf=doc_digits if len(doc_digits) == 11 else None,
                    pix_consentimento=pix_consentimento,
                    origem="CONTRATO",
                    documento=doc_digits,
                )
                dados["contrato_adesao"]["conta_criada"] = conta.get("criada", False)
                if conta.get("assinatura"):
                    dados["contrato_adesao"]["assinatura_trial_ate"] = (
                        conta["assinatura"].get("trial_ate")
                    )
            elif lead.get("status") != "CONVERTIDO":
                conta = {
                    "criada": False,
                    "motivo": (
                        "Informe a senha de acesso no contrato para criar "
                        "a sua conta."
                    ),
                }

            cur.execute(
                "UPDATE public.leads_site SET dados_completos = %s::jsonb WHERE id = %s",
                (json.dumps(dados), lead_id),
            )
            conn.commit()
        resposta = {
            "ok": True,
            "protocolo": protocolo,
            "hash": hash_assinatura,
            "conta_criada": bool(conta.get("criada")),
        }
        if protocolo_anterior:
            resposta["reassinatura"] = True
            resposta["protocolo_anterior"] = protocolo_anterior
        if conta.get("criada"):
            resposta["login_url"] = "/entrar"
            if conta.get("assinatura"):
                resposta["assinatura"] = conta["assinatura"]
        elif conta.get("motivo") == "usuario_existente":
            resposta["login_url"] = "/entrar"
            resposta["conta_motivo"] = (
                "Contrato assinado. Já existe uma conta com este e-mail, "
                "então nenhuma conta nova foi criada. "
                "Entre com a sua senha em /entrar."
            )
        elif conta.get("motivo"):
            resposta["conta_motivo"] = (
                "Contrato assinado. " + str(conta["motivo"]))
            if conta.get("erro_codigo") == "documento-existente":
                resposta["login_url"] = "/entrar"
                resposta["erro_codigo"] = conta["erro_codigo"]
                resposta["campo"] = conta.get("campo") or "documento"
        return jsonify(resposta), 201
    except Exception as e:
        current_app.logger.warning(f"contrato público falhou: {e}")
        return jsonify({"erro": "Não foi possível registrar a assinatura. Tente novamente mais tarde."}), 500


# ============================================================================
# CADASTRO DO CLIENTE (ADM)
# ============================================================================
CAMPOS_CLIENTE = [
    "tipo_pessoa", "nome", "documento", "rg", "data_nascimento",
    "estado_civil", "regime_bens", "email", "telefone", "whatsapp",
    "endereco_logradouro", "endereco_numero", "endereco_complemento",
    "endereco_bairro", "endereco_cidade", "endereco_uf", "endereco_cep",
    "profissao", "empresa_trabalho", "renda_mensal",
    "outras_receitas_mensais", "fonte_renda",
    "conjuge_nome", "conjuge_documento", "conjuge_data_nascimento",
    "conjuge_profissao", "conjuge_renda_mensal", "conjuge_telefone",
    "conjuge_email", "dependentes", "patrimonio_total_declarado",
    "observacoes", "status",
    # Reforma Tributária: CNAE/regime/normativa (antiga ativa p/
    # período anterior; automática segue a competência).
    "cnae_principal", "cnaes_secundarios", "regime_tributario",
    "normativa_fiscal",
]
CAMPOS_NUMERICOS_CLIENTE = {
    "renda_mensal", "outras_receitas_mensais", "conjuge_renda_mensal",
    "patrimonio_total_declarado",
}


@planejamento_bp.route("/api/planejamento/clientes", methods=["GET", "OPTIONS"])
@login_required_api
def listar_clientes():
    _, erro = _exigir_adm()
    if erro:
        return erro
    busca = (request.args.get("busca") or "").strip()
    status = (request.args.get("status") or "").strip()
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            escopo = _escopo_leitura(cur)
            sql = "SELECT * FROM public.clientes_consultoria WHERE TRUE"
            params = []
            if escopo is not None:
                sql += " AND empresa_id::text = %s"
                params.append(escopo)
            if status:
                sql += " AND status = %s"
                params.append(status)
            sql += " ORDER BY nome ASC"
            cur.execute(sql, params)
            clientes = [dict(c) for c in cur.fetchall()]
            if busca:
                clientes = [c for c in clientes if _confere_busca(
                    busca, c.get("nome"), c.get("documento"), c.get("email"),
                    c.get("whatsapp"), c.get("telefone"), c.get("empresa_trabalho"))]
            limite, offset = _paginacao()
            total = len(clientes)
            pagina = clientes[offset:offset + limite]
            return jsonify({
                "ok": True, "clientes": _s(pagina), "total": total,
                "exibidos": len(pagina), "limite": limite,
                "offset": offset, "tem_mais": offset + len(pagina) < total,
                "escopo": "todas" if escopo is None else escopo,
                "empresas": _empresas_para_seletor(cur) if _eh_master() else [],
            }), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500



def _garantir_carteiras(cur):
    """Carteiras criadas pelo ADM: tabela propria + carteira_id no cliente.
    Modelo: um cliente em UMA carteira por vez (mover = trocar)."""
    cur.execute(
        "CREATE TABLE IF NOT EXISTS public.carteiras_clientes ("
        "id BIGSERIAL PRIMARY KEY, empresa_id TEXT NOT NULL, "
        "nome TEXT NOT NULL, criado_por TEXT, "
        "criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW())")
    cur.execute(
        "ALTER TABLE public.clientes_consultoria "
        "ADD COLUMN IF NOT EXISTS carteira_id BIGINT")


@planejamento_bp.route("/api/planejamento/carteiras", methods=["GET", "POST", "OPTIONS"])
@login_required_api
def carteiras():
    ctx, erro = _exigir_adm()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            _garantir_carteiras(cur)
            if request.method == "POST" and _eh_master(ctx) \
                    and not _empresa_pedida() and not ctx.get("empresa_id"):
                return jsonify({
                    "erro": "Selecione a empresa da carteira (o master "
                            "não cai na primeira empresa cadastrada).",
                    "erro_codigo": "empresa-obrigatoria"}), 400
            empresa_id = _resolver_empresa_id(cur)
            if request.method == "POST":
                data = request.get_json(silent=True) or {}
                nome = str(data.get("nome") or "").strip()[:120]
                if len(nome) < 2:
                    return jsonify({"erro": "Informe o nome da carteira.",
                                    "erro_codigo": "nome-obrigatorio"}), 400
                cur.execute(
                    "SELECT id FROM public.carteiras_clientes WHERE empresa_id=%s "
                    "AND LOWER(TRIM(nome))=LOWER(TRIM(%s)) LIMIT 1", (empresa_id, nome))
                if cur.fetchone():
                    return jsonify({"erro": "Já existe uma carteira com esse nome.",
                                    "erro_codigo": "carteira-duplicada"}), 409
                cur.execute(
                    "INSERT INTO public.carteiras_clientes (empresa_id, nome, criado_por) "
                    "VALUES (%s,%s,%s) RETURNING id, nome, criado_em",
                    (empresa_id, nome, ctx.get("email")))
                nova = cur.fetchone()
                conn.commit()
                return jsonify({"ok": True, "carteira": _s(dict(nova))}), 201
            escopo = _escopo_leitura(cur)
            filtro = "" if escopo is None else "WHERE ct.empresa_id = %s "
            params = [] if escopo is None else [escopo]
            cur.execute(
                "SELECT ct.id, ct.nome, ct.criado_em, ct.empresa_id, "
                "COUNT(c.id) AS total "
                "FROM public.carteiras_clientes ct "
                "LEFT JOIN public.clientes_consultoria c "
                "ON c.carteira_id = ct.id "
                "AND c.empresa_id::text = ct.empresa_id "
                + filtro +
                "GROUP BY ct.id, ct.nome, ct.criado_em, ct.empresa_id "
                "ORDER BY ct.nome ASC", params)
            lista = [dict(r) for r in cur.fetchall()]
            sql_sem = ("SELECT COUNT(*) AS total FROM "
                       "public.clientes_consultoria WHERE carteira_id IS NULL")
            if escopo is not None:
                sql_sem += " AND empresa_id::text=%s"
            cur.execute(sql_sem, params)
            sem = cur.fetchone()["total"]
            conn.commit()
            return jsonify({"ok": True, "carteiras": _s(lista),
                            "sem_carteira": sem,
                            "escopo": "todas" if escopo is None else escopo,
                            "empresas": _empresas_para_seletor(cur)
                            if _eh_master(ctx) else []}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/carteiras/<int:carteira_id>",
                       methods=["DELETE", "OPTIONS"])
@login_required_api
def excluir_carteira(carteira_id):
    ctx, erro = _exigir_adm()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            _garantir_carteiras(cur)
            erro_senha = _confirmar_senha_adm(cur, ctx)
            if erro_senha:
                return erro_senha
            if _eh_master(ctx):
                cur.execute(
                    "SELECT id, nome, empresa_id FROM "
                    "public.carteiras_clientes WHERE id=%s", (carteira_id,))
            else:
                empresa_id = _resolver_empresa_id(cur)
                cur.execute(
                    "SELECT id, nome, empresa_id FROM "
                    "public.carteiras_clientes "
                    "WHERE id=%s AND empresa_id=%s", (carteira_id, empresa_id))
            achada = cur.fetchone()
            empresa_id = str(achada["empresa_id"]) if achada else None
            if not achada:
                return jsonify({"erro": "Carteira não encontrada.",
                                "erro_codigo": "nao-encontrada"}), 404
            # Excluir a carteira NUNCA apaga clientes: voltam a sem carteira.
            cur.execute(
                "UPDATE public.clientes_consultoria SET carteira_id=NULL "
                "WHERE carteira_id=%s AND empresa_id::text=%s",
                (carteira_id, empresa_id))
            cur.execute("DELETE FROM public.carteiras_clientes WHERE id=%s",
                        (carteira_id,))
            conn.commit()
            return jsonify({"ok": True}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/carteiras/clientes",
                       methods=["POST", "OPTIONS"])
@login_required_api
def mover_clientes_carteira():
    """Enviar/remover clientes escolhidos: {carteira_id|null, cliente_ids[]}.
    carteira_id nulo remove da carteira; um cliente fica em uma so.
    Enviar e retirar exigem a senha do ADM (X-Confirm-Password), mesmo
    padrao da exclusao de carteira e da conversao de lead: senha
    errada/ausente nao muda nada e nao derruba a sessao."""
    ctx, erro = _exigir_adm()
    if erro:
        return erro
    data = request.get_json(silent=True) or {}
    ids = data.get("cliente_ids") or []
    ids = [int(i) for i in ids if str(i).isdigit()][:500]
    carteira_id = data.get("carteira_id")
    if not ids:
        return jsonify({"erro": "Escolha pelo menos um cliente.",
                        "erro_codigo": "sem-clientes"}), 400
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            _garantir_carteiras(cur)
            erro_senha = _confirmar_senha_adm(cur, ctx)
            if erro_senha:
                return erro_senha
            empresa_id = None
            if carteira_id is not None:
                if _eh_master(ctx):
                    cur.execute(
                        "SELECT id, empresa_id FROM "
                        "public.carteiras_clientes WHERE id=%s",
                        (carteira_id,))
                else:
                    cur.execute(
                        "SELECT id, empresa_id FROM "
                        "public.carteiras_clientes "
                        "WHERE id=%s AND empresa_id=%s",
                        (carteira_id, _resolver_empresa_id(cur)))
                achada = cur.fetchone()
                if not achada:
                    return jsonify({"erro": "Carteira não encontrada.",
                                    "erro_codigo": "nao-encontrada"}), 404
                empresa_id = str(achada["empresa_id"])
            elif not _eh_master(ctx):
                empresa_id = _resolver_empresa_id(cur)
            if empresa_id is None:
                # Master removendo da carteira: vale para os clientes
                # escolhidos, de qualquer empresa.
                cur.execute(
                    "UPDATE public.clientes_consultoria SET carteira_id=%s "
                    "WHERE id = ANY(%s)", (carteira_id, ids))
            else:
                cur.execute(
                    "UPDATE public.clientes_consultoria SET carteira_id=%s "
                    "WHERE id = ANY(%s) AND empresa_id::text=%s",
                    (carteira_id, ids, empresa_id))
            afetados = cur.rowcount
            conn.commit()
            return jsonify({"ok": True, "afetados": afetados}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/carteira-clientes", methods=["GET", "OPTIONS"])
@login_required_api
def carteira_clientes():
    """Carteira de Clientes (separada da carteira de empresas): clientes
    convertidos/cadastrados com origem do lead convertido, status e
    data de cadastro reais do banco."""
    _, erro = _exigir_adm()
    if erro:
        return erro
    busca = (request.args.get("busca") or "").strip()
    status = (request.args.get("status") or "").strip().upper()
    origem = (request.args.get("origem") or "").strip().upper()
    carteira = (request.args.get("carteira_id") or "").strip()
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            _garantir_carteiras(cur)
            escopo = _escopo_leitura(cur)
            cols = _colunas(cur, "clientes_consultoria")
            score_expr = "c.score" if "score" in cols else "NULL"
            risco_expr = "c.risco" if "risco" in cols else ("c.nivel_risco" if "nivel_risco" in cols else "NULL")
            criado_expr = "c.criado_em" if "criado_em" in cols else ("c.created_at" if "created_at" in cols else "NULL")
            cur.execute(
                "SELECT c.id, c.empresa_id, c.nome, c.tipo_pessoa, "
                "c.documento, c.email, "
                "c.whatsapp, c.telefone, c.status, c.empresa_trabalho, "
                f"{score_expr} AS score, {risco_expr} AS risco, "
                f"COALESCE({criado_expr}, l.criado_em) AS cadastrado_em, "
                "c.carteira_id, ct.nome AS carteira_nome, "
                "COALESCE(NULLIF(UPPER(TRIM(l.origem)), ''), "
                "CASE WHEN l.id IS NULL THEN 'CADASTRO_MANUAL' ELSE 'SEM_ORIGEM' END) AS origem "
                "FROM public.clientes_consultoria c "
                "LEFT JOIN LATERAL (SELECT id, origem, criado_em FROM public.leads_site "
                "WHERE convertido_cliente_id = c.id ORDER BY criado_em DESC LIMIT 1) l ON TRUE "
                "LEFT JOIN public.carteiras_clientes ct ON ct.id = c.carteira_id "
                + ("" if escopo is None
                   else "WHERE c.empresa_id::text = %s ")
                + "ORDER BY c.nome ASC",
                (() if escopo is None else (escopo,)))
            clientes = [dict(c) for c in cur.fetchall()]
            origens_map = {}
            for c in clientes:
                origens_map[c["origem"]] = origens_map.get(c["origem"], 0) + 1
            origens = [{"origem": k, "total": v} for k, v in
                       sorted(origens_map.items(), key=lambda kv: (-kv[1], kv[0]))]
            if status:
                clientes = [c for c in clientes
                            if (c.get("status") or "").strip().upper() == status]
            if origem:
                clientes = [c for c in clientes if c.get("origem") == origem]
            if carteira == "sem":
                clientes = [c for c in clientes if not c.get("carteira_id")]
            elif carteira.isdigit():
                clientes = [c for c in clientes
                            if str(c.get("carteira_id") or "") == carteira]
            if busca:
                clientes = [c for c in clientes if _confere_busca(
                    busca, c.get("nome"), c.get("documento"), c.get("email"),
                    c.get("whatsapp"), c.get("telefone"), c.get("empresa_trabalho"))]
            limite, offset = _paginacao()
            total = len(clientes)
            pagina = clientes[offset:offset + limite]
            return jsonify({"ok": True, "clientes": _s(pagina),
                            "origens": origens, "total": total,
                            "exibidos": len(pagina), "limite": limite,
                            "offset": offset,
                            "tem_mais": offset + len(pagina) < total,
                            "escopo": "todas" if escopo is None else escopo,
                            "empresas": _empresas_para_seletor(cur)
                            if _eh_master() else []}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


def _num_estrito(data, campo, padrao=None, teto=1_000_000_000.0):
    """Número de rota logada: vazio volta padrão; tipo errado é 400."""
    valor = data.get(campo)
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return padrao
    return numero(valor, campo, rotulo=campo, teto=teto)


def _bool_estrito(data, campo, padrao=False):
    valor = data.get(campo)
    if valor is None:
        return padrao
    if not isinstance(valor, bool):
        raise ErroValidacao(campo, f"O campo {campo} deve ser sim ou não.")
    return valor


def _campos_cliente_validados(data):
    """Campos do cliente (rota logada) com o validador estrito público.

    Tipo errado/documento inválido/telefone inválido viram 400
    nomeando o campo — nunca 500 nem gravação silenciosa errada.
    Campo presente vazio limpa o valor (None), exceto nome.
    """
    if not isinstance(data, dict):
        raise ErroValidacao("corpo", "Envie os dados em formato JSON válido.")
    limpo = _limpar_cliente_publico(data)
    saida = {}
    for campo in CAMPOS_CLIENTE:
        if campo not in data:
            continue
        # lgpd_aceite enviado pelo ADM é IGNORADO de propósito: o
        # consentimento só a própria empresa registra, na conta dela.
        if campo == "status":
            saida[campo] = texto(data, campo, max_len=20, rotulo="status") or None
        elif campo in limpo:
            saida[campo] = limpo[campo]
        elif data.get(campo) is None or (
            isinstance(data.get(campo), str) and not data.get(campo).strip()
        ):
            saida[campo] = None
    # Campos fiscais validados à parte (máscara/lista); inválido é 400
    # nomeando o campo, nunca gravação silenciosa.
    try:
        if "cnae_principal" in data:
            saida["cnae_principal"] = normalizar_cnae(data.get("cnae_principal"))
        if "cnaes_secundarios" in data:
            saida["cnaes_secundarios"] = normalizar_cnaes_secundarios(
                data.get("cnaes_secundarios"))
        if "regime_tributario" in data:
            bruto = data.get("regime_tributario")
            saida["regime_tributario"] = (
                None if bruto is None or (isinstance(bruto, str) and not bruto.strip())
                else normalizar_regime(bruto))
        if "normativa_fiscal" in data:
            bruto = data.get("normativa_fiscal")
            saida["normativa_fiscal"] = (
                "AUTOMATICA" if bruto is None or (isinstance(bruto, str) and not bruto.strip())
                else normalizar_normativa(bruto))
    except ValueError as e:
        campo = ("cnae_principal" if "CNAE" in str(e)
                 else "regime_tributario" if "Regime" in str(e)
                 else "normativa_fiscal")
        raise ErroValidacao(campo, str(e))
    return saida


# --- Cliente sem conta: base de prospecção/oportunidades de crédito ---
# Colunas próprias criadas na hora (mesmo padrão de _garantir_carteiras e
# da área de parceiros): sem migração manual no Supabase.
COLUNAS_PROSPECCAO = (
    ("segmento", "TEXT"),
    ("interesse_credito", "TEXT"),
    ("valor_credito_pretendido", "NUMERIC(14,2)"),
    ("origem_prospeccao", "TEXT"),
    ("usa_edras", "BOOLEAN"),
    ("usa_erp", "BOOLEAN"),
    ("sem_conta", "BOOLEAN NOT NULL DEFAULT FALSE"),
    ("cnae_principal", "TEXT"),
    ("cnaes_secundarios", "TEXT"),
    ("regime_tributario", "TEXT"),
    ("normativa_fiscal", "TEXT"),
    ("usuario_id", "TEXT"),
    ("conta_criada_em", "TIMESTAMPTZ"),
)
CAMPOS_PROSPECCAO_TEXTO = {
    "segmento": 120, "interesse_credito": 160, "origem_prospeccao": 120,
}
CAMPOS_PROSPECCAO = (
    list(CAMPOS_PROSPECCAO_TEXTO)
    + ["valor_credito_pretendido", "usa_edras", "usa_erp"]
)


def _garantir_prospeccao(cur):
    for coluna, tipo in COLUNAS_PROSPECCAO:
        cur.execute(
            f"ALTER TABLE public.clientes_consultoria "
            f"ADD COLUMN IF NOT EXISTS {coluna} {tipo}")
    # Cadastros manuais antigos nunca tiveram login: marca sem_conta para
    # entrarem no mapa. Quem tem login vinculado, lead convertido ou
    # usuario com o mesmo e-mail fica de fora.
    cur.execute(
        "UPDATE public.clientes_consultoria c SET sem_conta = TRUE "
        "WHERE COALESCE(c.sem_conta, FALSE) = FALSE "
        "AND c.usuario_id IS NULL "
        "AND NOT EXISTS (SELECT 1 FROM public.leads_site l "
        "WHERE l.convertido_cliente_id = c.id) "
        "AND NOT EXISTS (SELECT 1 FROM public.usuarios u "
        "WHERE c.email IS NOT NULL AND LOWER(u.email) = LOWER(c.email))")


def _garantir_reforma_tributaria(cur):
    """Colunas IBS/CBS criadas na hora, sem migração manual (sql/15
    documenta). Cadastro antigo sem os campos continua valendo."""
    for coluna in ("cnae_principal", "cnaes_secundarios",
                   "regime_tributario", "normativa_fiscal"):
        cur.execute(
            f"ALTER TABLE public.clientes_consultoria "
            f"ADD COLUMN IF NOT EXISTS {coluna} TEXT")
    for coluna, tipo in (("normativa_fiscal", "TEXT"),
                         ("competencia_referencia", "TEXT"),
                         ("opcao_regime_regular", "BOOLEAN")):
        cur.execute(
            f"ALTER TABLE public.planejamentos_fiscais "
            f"ADD COLUMN IF NOT EXISTS {coluna} {tipo}")


def _campos_prospeccao_validados(data):
    """Campos de prospecção (só rota logada do ADM, nunca lead público).

    Vazio limpa (None); tipo errado é 400 nomeando o campo."""
    saida = {}
    for campo, max_len in CAMPOS_PROSPECCAO_TEXTO.items():
        if campo in data:
            saida[campo] = texto(data, campo, max_len=max_len,
                                 rotulo=campo) or None
    if "valor_credito_pretendido" in data:
        saida["valor_credito_pretendido"] = _num_estrito(
            data, "valor_credito_pretendido")
    for campo in ("usa_edras", "usa_erp"):
        if campo not in data:
            continue
        valor = data.get(campo)
        if valor is None or (isinstance(valor, str) and not valor.strip()):
            saida[campo] = None
        elif isinstance(valor, bool):
            saida[campo] = valor
        else:
            raise ErroValidacao(campo, f"O campo {campo} deve ser sim ou não.")
    return saida


def _resposta_documento_obrigatorio():
    """400: CPF/CNPJ válido obrigatório no cadastro novo (pt/en/es)."""
    return jsonify({
        "erro": "Informe um CPF ou CNPJ válido: o documento é "
                "obrigatório para cadastrar o cliente. Nada foi gravado.",
        "erro_i18n": {
            "pt": "Informe um CPF ou CNPJ válido: o documento é "
                  "obrigatório para cadastrar o cliente. Nada foi gravado.",
            "en": "Enter a valid CPF or CNPJ: the document is required "
                  "to register the client. Nothing was saved.",
            "es": "Informe un CPF o CNPJ válido: el documento es "
                  "obligatorio para registrar al cliente. No se guardó nada.",
        },
        "erro_codigo": "documento-obrigatorio",
        "campo": "documento",
    }), 400


def _normalizar_nome(v):
    """Nome p/ comparação: sem acento, minúsculo, espaços colapsados."""
    return " ".join(_normalizar_busca(v).split())


def _cliente_duplicado(cur, empresa_id, campos, excluir_id=None):
    """Cliente já cadastrado na MESMA empresa/escopo (empresa_id de
    clientes_consultoria) com mesmo documento (só dígitos), mesmo
    e-mail (normalizado) ou mesmo nome+e-mail (nome sem acento/caixa).
    Retorna (linha, campo) com campo em documento|nome_email|email,
    ou (None, None). Nome igual sozinho não é duplicado (homônimo).
    Duplicidade de outra empresa não aparece nem bloqueia: toda
    consulta filtra empresa_id. Serializa cadastros paralelos do
    mesmo documento/e-mail com advisory lock da transação. Na edição,
    excluir_id é o próprio cadastro (ele não é duplicado dele mesmo).
    """
    documento = re.sub(r"\D", "", campos.get("documento") or "")
    email = (campos.get("email") or "").strip().lower()
    nome = _normalizar_nome(campos.get("nome"))
    if documento:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",
                    (f"cliente-sem-conta:{empresa_id}:doc:{documento}",))
        cur.execute(
            "SELECT id, nome FROM public.clientes_consultoria "
            "WHERE empresa_id::text = %s AND documento IS NOT NULL "
            "AND regexp_replace(documento, '\\D', '', 'g') = %s "
            "AND (%s::bigint IS NULL OR id <> %s::bigint) LIMIT 1",
            (empresa_id, documento, excluir_id, excluir_id))
        row = cur.fetchone()
        if row:
            return row, "documento"
    if email:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",
                    (f"cliente-sem-conta:{empresa_id}:email:{email}",))
        cur.execute(
            "SELECT id, nome FROM public.clientes_consultoria "
            "WHERE empresa_id::text = %s AND email IS NOT NULL "
            "AND LOWER(TRIM(email)) = %s "
            "AND (%s::bigint IS NULL OR id <> %s::bigint) LIMIT 1",
            (empresa_id, email, excluir_id, excluir_id))
        row = cur.fetchone()
        if row:
            if nome and _normalizar_nome(row.get("nome")) == nome:
                return row, "nome_email"
            return row, "email"
    return None, None


_ROTULOS_DUPLICADO = {
    "documento": ("documento (CPF/CNPJ)", "document (CPF/CNPJ)",
                  "documento (CPF/CNPJ)"),
    "email": ("e-mail", "email", "correo electrónico"),
    "nome_email": ("nome e e-mail", "name and email",
                   "nombre y correo electrónico"),
}


def _resposta_cliente_duplicado(existente, campo_dup):
    """409 'já é cadastrado' nomeando o campo que bateu, pt/en/es.

    Só nome e número do cadastro existente do MESMO escopo (o ADM já
    enxerga essa carteira); documento/e-mail do outro cadastro não
    são devolvidos."""
    rotulo_pt, rotulo_en, rotulo_es = _ROTULOS_DUPLICADO.get(
        campo_dup, _ROTULOS_DUPLICADO["email"])
    nome = existente.get("nome") or ""
    cid = existente.get("id")
    return jsonify({
        "erro": f"Este cliente já é cadastrado: já existe cadastro com "
                f"este {rotulo_pt} — {nome} (cadastro {cid}). "
                "Nada foi gravado.",
        "erro_i18n": {
            "pt": f"Este cliente já é cadastrado: já existe cadastro "
                  f"com este {rotulo_pt} — {nome} (cadastro {cid}). "
                  "Nada foi gravado.",
            "en": f"This client is already registered: a record with "
                  f"this {rotulo_en} already exists — {nome} "
                  f"(record {cid}). Nothing was saved.",
            "es": f"Este cliente ya está registrado: ya existe un "
                  f"registro con este {rotulo_es} — {nome} "
                  f"(registro {cid}). No se guardó nada.",
        },
        "erro_codigo": "cliente-duplicado",
        "campo": campo_dup,
        "cliente_id": cid,
    }), 409


@planejamento_bp.route("/api/planejamento/clientes-sem-conta",
                       methods=["GET", "OPTIONS"])
@login_required_api
def listar_clientes_sem_conta():
    """Mapa de oportunidades: clientes de crédito SEM conta de acesso
    (cadastro manual do ADM; inclui cadastros manuais antigos, que nunca
    tiveram login). Só ADM. Filtros: busca, cidade, segmento, interesse,
    origem, status, usa_edras/usa_erp (sim|nao|sem)."""
    _, erro = _exigir_adm_verdadeiro()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            _garantir_prospeccao(cur)
            escopo = _escopo_leitura(cur)
            empresas = _empresas_para_seletor(cur) if _eh_master() else []
            nomes_empresas = {e["id"]: e["nome"] for e in empresas}
            cur.execute(
                "SELECT c.id, c.empresa_id, c.nome, c.tipo_pessoa, "
                "c.documento, c.email, "
                "c.whatsapp, c.telefone, c.empresa_trabalho, c.segmento, "
                "c.endereco_cidade, c.endereco_uf, c.interesse_credito, "
                "c.valor_credito_pretendido, c.origem_prospeccao, "
                "c.usa_edras, c.usa_erp, c.observacoes, c.status, "
                "c.criado_em, c.usuario_id, c.conta_criada_em "
                "FROM public.clientes_consultoria c "
                "WHERE COALESCE(c.sem_conta, FALSE) = TRUE "
                + ("" if escopo is None
                   else "AND c.empresa_id::text = %s ")
                + "ORDER BY c.nome ASC",
                (() if escopo is None else (escopo,)))
            todos = [dict(c) for c in cur.fetchall()]
            for c in todos:
                c["empresa_nome"] = nomes_empresas.get(
                    str(c.get("empresa_id") or ""))
            conn.commit()
    except Exception as e:
        current_app.logger.warning("clientes sem conta: %s", e)
        return jsonify({
            "erro": "Não foi possível carregar os clientes sem conta agora. "
                    "Confira a conexão e tente novamente.",
            "erro_codigo": "falha-conexao"}), 500
    busca = (request.args.get("busca") or "").strip()
    cidade = (request.args.get("cidade") or "").strip()
    segmento = (request.args.get("segmento") or "").strip()
    interesse = (request.args.get("interesse") or "").strip()
    origem = (request.args.get("origem") or "").strip()
    status = (request.args.get("status") or "").strip().upper()

    def _flag(valor, filtro):
        if filtro == "sim":
            return valor is True
        if filtro == "nao":
            return valor is False
        if filtro == "sem":
            return valor is None
        return True

    clientes = []
    for c in todos:
        if status and (c.get("status") or "").strip().upper() != status:
            continue
        if cidade and not _confere_busca(cidade, c.get("endereco_cidade")):
            continue
        if segmento and not _confere_busca(segmento, c.get("segmento")):
            continue
        if interesse and not _confere_busca(interesse, c.get("interesse_credito")):
            continue
        if origem and not _confere_busca(origem, c.get("origem_prospeccao")):
            continue
        if not _flag(c.get("usa_edras"),
                     (request.args.get("usa_edras") or "").strip().lower()):
            continue
        if not _flag(c.get("usa_erp"),
                     (request.args.get("usa_erp") or "").strip().lower()):
            continue
        if busca and not _confere_busca(
                busca, c.get("nome"), c.get("empresa_trabalho"),
                c.get("documento"), c.get("email"), c.get("whatsapp"),
                c.get("telefone"), c.get("segmento"),
                c.get("endereco_cidade"), c.get("interesse_credito")):
            continue
        clientes.append(c)

    def _contagem(campo):
        mapa = {}
        for c in clientes:
            chave = (c.get(campo) or "").strip() or "Não informado"
            mapa[chave] = mapa.get(chave, 0) + 1
        return [{"valor": k, "total": v} for k, v in
                sorted(mapa.items(), key=lambda kv: (-kv[1], kv[0]))]

    resumo = {
        "total": len(clientes),
        "total_geral": len(todos),
        "por_cidade": _contagem("endereco_cidade"),
        "por_segmento": _contagem("segmento"),
        "por_interesse": _contagem("interesse_credito"),
        "por_origem": _contagem("origem_prospeccao"),
        "valor_credito_total": sum(
            _num(c.get("valor_credito_pretendido")) for c in clientes),
        "sem_edras": sum(1 for c in clientes if c.get("usa_edras") is False),
        "sem_erp": sum(1 for c in clientes if c.get("usa_erp") is False),
        "sem_nenhum": sum(1 for c in clientes
                          if c.get("usa_edras") is False
                          and c.get("usa_erp") is False),
        "por_empresa": _contagem("empresa_nome"),
    }
    limite, offset = _paginacao()
    pagina = clientes[offset:offset + limite]
    resumo["exibidos"] = len(pagina)
    resumo["limite"] = limite
    resumo["offset"] = offset
    resumo["tem_mais"] = offset + len(pagina) < len(clientes)
    return jsonify({"ok": True, "clientes": _s(pagina),
                    "resumo": resumo,
                    "escopo": "todas" if escopo is None else escopo,
                    "empresas": empresas}), 200


@planejamento_bp.route("/api/planejamento/clientes", methods=["POST", "OPTIONS"])
@login_required_api
def criar_cliente():
    """Cadastra cliente SEM conta (prospecção de crédito), só ADM e com
    confirmação da senha do ADM (X-Confirm-Password). Grava só em
    clientes_consultoria: nenhum usuario/login/senha é criado aqui."""
    ctx, erro = _exigir_adm_verdadeiro()
    if erro:
        return erro
    try:
        data = corpo_json(request)
        campos = _campos_cliente_validados(data)
        campos.update(_campos_prospeccao_validados(data))
    except ErroValidacao as e:
        corpo, status = e.resposta()
        return jsonify(corpo), status
    nome = campos.get("nome") or ""
    if len(nome) < 2:
        return jsonify({"erro": "Informe o nome do cliente (nome ou razão "
                                "social, pelo menos 2 caracteres).",
                        "campo": "nome"}), 400
    if not documento_valido(campos.get("documento")):
        return _resposta_documento_obrigatorio()
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            erro_senha = _confirmar_senha_adm(cur, ctx)
            if erro_senha:
                return erro_senha
            _garantir_prospeccao(cur)
            if _eh_master(ctx) and not _empresa_pedida() \
                    and not ctx.get("empresa_id"):
                return jsonify({
                    "erro": "Selecione a empresa do cadastro (o master "
                            "não cai na primeira empresa cadastrada).",
                    "erro_codigo": "empresa-obrigatoria",
                    "campo": "empresa_id"}), 400
            empresa_id = _resolver_empresa_id(cur)
            existente, campo_dup = _cliente_duplicado(cur, empresa_id, campos)
            if existente:
                # Regra do dono (17/12/2026): duplicado é negado, sem
                # "cadastrar mesmo assim" — confirmar_duplicado no
                # corpo é ignorado de propósito.
                conn.rollback()
                current_app.logger.info(
                    "cadastro cliente negado: duplicado campo=%s", campo_dup)
                return _resposta_cliente_duplicado(existente, campo_dup)
            # Sem lgpd_aceite/lgpd_aceite_em: o ADM não registra
            # consentimento em nome do cliente (só a empresa, na
            # conta dela). Dado histórico antigo não é apagado.
            colunas = ["empresa_id", "criado_por", "sem_conta"]
            valores = [empresa_id, ctx.get("email"), True]
            for campo in CAMPOS_CLIENTE + CAMPOS_PROSPECCAO:
                if campo not in campos:
                    continue
                colunas.append(campo)
                valores.append(campos[campo])
            placeholders = ", ".join(["%s"] * len(colunas))
            cur.execute(
                f"INSERT INTO public.clientes_consultoria ({', '.join(colunas)}) "
                f"VALUES ({placeholders}) RETURNING id",
                valores,
            )
            novo_id = cur.fetchone()["id"]
            # Leitura de volta: só confirma sucesso com a linha gravada.
            cur.execute(
                "SELECT id, nome, sem_conta FROM public.clientes_consultoria "
                "WHERE id = %s AND empresa_id::text = %s",
                (novo_id, empresa_id))
            gravado = cur.fetchone()
            if not gravado:
                conn.rollback()
                return jsonify({
                    "erro": "Não foi possível confirmar o cadastro. "
                            "Tente novamente.",
                    "erro_codigo": "cadastro-nao-confirmado"}), 500
            conn.commit()
        return jsonify({"ok": True, "id": novo_id, "sem_conta": True,
                        "cliente": _s(dict(gravado))}), 201
    except Exception as e:
        current_app.logger.warning("criar cliente sem conta: %s", e)
        return jsonify({
            "erro": "Não foi possível cadastrar o cliente agora. Confira a "
                    "conexão e tente novamente.",
            "erro_codigo": "falha-conexao"}), 500


@planejamento_bp.route(
    "/api/planejamento/clientes/<int:cliente_id>/criar-login",
    methods=["POST", "OPTIONS"])
@login_required_api
def criar_login_cliente(cliente_id):
    """Opção do ADM: cria o login no EDRAS para um cliente já cadastrado
    (sem recadastrar a pessoa), reutilizando _criar_conta_cliente
    (empresa + usuario ADMIN_CLIENTE + assinatura, hash Werkzeug).
    Exige senha do ADM (X-Confirm-Password). A senha inicial do cliente
    é definida pelo ADM (senha_inicial, mínimo 8) ou gerada de forma
    segura e devolvida uma única vez nesta resposta para o ADM repassar
    — nunca é padrão fixo nem fica exposta em tela pública. O login
    nasce com troca de senha obrigatória no primeiro acesso."""
    ctx, erro = _exigir_adm_verdadeiro()
    if erro:
        return erro
    try:
        data = corpo_json(request)
        senha_inicial = data.get("senha_inicial")
        if senha_inicial is not None and not isinstance(senha_inicial, str):
            raise ErroValidacao("senha_inicial",
                                "O campo senha inicial deve ser texto.")
        senha_inicial = (senha_inicial or "").strip() or None
        if senha_inicial is not None and len(senha_inicial) < 8:
            raise ErroValidacao(
                "senha_inicial",
                "A senha inicial deve ter no mínimo 8 caracteres, ou "
                "deixe em branco para gerar uma senha segura.")
    except ErroValidacao as e:
        corpo, status = e.resposta()
        return jsonify(corpo), status
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            erro_senha = _confirmar_senha_adm(cur, ctx)
            if erro_senha:
                return erro_senha
            _garantir_prospeccao(cur)
            empresa_id = _empresa_do_cliente(cur, cliente_id)
            cur.execute(
                "SELECT * FROM public.clientes_consultoria "
                "WHERE id = %s AND empresa_id::text = %s FOR UPDATE",
                (cliente_id, empresa_id))
            cliente = cur.fetchone()
            if not cliente:
                return jsonify({"erro": "Cliente não encontrado."}), 404
            cliente = dict(cliente)
            if cliente.get("usuario_id"):
                return jsonify({
                    "erro": "Este cliente já tem login no EDRAS. Nada foi "
                            "criado de novo.",
                    "erro_codigo": "login-ja-existe",
                    "usuario_id": str(cliente["usuario_id"])}), 409
            email = (cliente.get("email") or "").strip().lower()
            if not email or not EMAIL_RE.match(email):
                return jsonify({
                    "erro": "Informe um e-mail válido no cadastro do "
                            "cliente antes de criar o login.",
                    "erro_codigo": "email-ausente", "campo": "email"}), 400
            cur.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))",
                (f"criar-login-cliente:{email}",))
            cur.execute(
                "SELECT id FROM public.usuarios WHERE LOWER(email) = %s "
                "LIMIT 1", (email,))
            if cur.fetchone():
                return jsonify({
                    "erro": "Já existe login no EDRAS com este e-mail. "
                            "Nada foi duplicado.",
                    "erro_codigo": "login-duplicado",
                    "campo": "email"}), 409
            documento = re.sub(r"\D", "", cliente.get("documento") or "")
            conta = _criar_conta_cliente(
                cur, cliente.get("nome") or "", email, senha=senha_inicial,
                empresa_nome=cliente.get("empresa_trabalho")
                or cliente.get("nome"),
                cnpj=documento if len(documento) == 14 else None,
                segmento=cliente.get("segmento"),
                origem="CLIENTE_SEM_CONTA",
                troca_senha_obrigatoria=True,
                documento=documento)
            if not conta.get("criada"):
                conn.rollback()
                if conta.get("motivo") == "usuario_existente":
                    return jsonify({
                        "erro": "Já existe login no EDRAS com este e-mail. "
                                "Nada foi duplicado.",
                        "erro_codigo": "login-duplicado",
                        "campo": "email"}), 409
                return jsonify({
                    "erro": conta.get("motivo")
                    or "Não foi possível criar o login agora.",
                    "erro_codigo": "login-nao-criado"}), 400
            cur.execute(
                "UPDATE public.clientes_consultoria SET sem_conta = FALSE, "
                "usuario_id = %s, conta_criada_em = now(), "
                "atualizado_em = now() WHERE id = %s "
                "AND empresa_id::text = %s",
                (str(conta["usuario_id"]), cliente_id, empresa_id))
            # Leitura de volta: usuario gravado + cadastro vinculado.
            cur.execute(
                "SELECT id::text AS id, nome, email, perfil "
                "FROM public.usuarios WHERE id::text = %s",
                (str(conta["usuario_id"]),))
            usuario = cur.fetchone()
            cur.execute(
                "SELECT id, nome, sem_conta, usuario_id "
                "FROM public.clientes_consultoria WHERE id = %s",
                (cliente_id,))
            gravado = cur.fetchone()
            if not usuario or not gravado or gravado.get("sem_conta"):
                conn.rollback()
                return jsonify({
                    "erro": "Não foi possível confirmar a criação do "
                            "login. Tente novamente.",
                    "erro_codigo": "login-nao-confirmado"}), 500
            conn.commit()
        return jsonify({
            "ok": True, "cliente_id": cliente_id,
            "usuario": _s(dict(usuario)),
            "empresa_id": conta.get("empresa_id"),
            "assinatura": conta.get("assinatura"),
            "motivo_assinatura": conta.get("motivo_assinatura"),
            # Só quando gerada aqui: o ADM repassa e o cliente troca no
            # primeiro acesso. Senha definida pelo ADM não volta.
            "senha_temporaria": conta.get("senha_temporaria"),
            "troca_senha_obrigatoria": True,
        }), 201
    except Exception as e:
        current_app.logger.warning("criar login cliente %s: %s",
                                   cliente_id, e)
        return jsonify({
            "erro": "Não foi possível criar o login agora. Confira a "
                    "conexão e tente novamente.",
            "erro_codigo": "falha-conexao"}), 500


@planejamento_bp.route("/api/planejamento/clientes/<int:cliente_id>", methods=["GET", "OPTIONS"])
@login_required_api
def detalhe_cliente(cliente_id):
    _, erro = _exigir_adm()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            empresa_id = _empresa_do_cliente(cur, cliente_id)
            cur.execute(
                "SELECT * FROM public.clientes_consultoria "
                "WHERE id = %s AND empresa_id::text = %s",
                (cliente_id, empresa_id),
            )
            cliente = cur.fetchone()
            if not cliente:
                return jsonify({"erro": "Cliente não encontrado."}), 404
            totais = _totais_cliente(cur, empresa_id, cliente_id)
            return jsonify({"ok": True, "cliente": _s(cliente), "totais": totais}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/clientes/<int:cliente_id>", methods=["PUT", "OPTIONS"])
@login_required_api
def atualizar_cliente(cliente_id):
    """Edita o cadastro: só ADM de verdade, com a senha do ADM
    (X-Confirm-Password, igual ao cadastro), duplicado de documento/
    e-mail/nome+e-mail negado com 409 (excluindo o próprio, sem
    "editar mesmo assim") e leitura de volta antes de confirmar.
    Consentimento
    LGPD não é gravado aqui: só a própria empresa registra."""
    ctx, erro = _exigir_adm_verdadeiro()
    if erro:
        return erro
    try:
        data = corpo_json(request)
        campos = _campos_cliente_validados(data)
        campos.update(_campos_prospeccao_validados(data))
    except ErroValidacao as e:
        corpo, status = e.resposta()
        return jsonify(corpo), status
    if "nome" in campos and len(campos.get("nome") or "") < 2:
        return jsonify({"erro": "Informe o nome do cliente.", "campo": "nome"}), 400
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            erro_senha = _confirmar_senha_adm(cur, ctx)
            if erro_senha:
                return erro_senha
            _garantir_prospeccao(cur)
            empresa_id = _empresa_do_cliente(cur, cliente_id)
            cur.execute(
                "SELECT id, documento FROM public.clientes_consultoria "
                "WHERE id = %s AND empresa_id::text = %s",
                (cliente_id, empresa_id))
            atual = cur.fetchone()
            if not atual:
                return jsonify({"erro": "Cliente não encontrado."}), 404
            # Cliente antigo sem documento não é bloqueado: só a
            # edição que MEXER no documento exige CPF/CNPJ válido
            # (trocar por vazio/inválido não passa; manter como está,
            # mesmo vazio, passa).
            if "documento" in campos:
                novo_doc = campos.get("documento") or ""
                if (re.sub(r"\D", "", novo_doc)
                        != re.sub(r"\D", "", atual.get("documento") or "")
                        and not documento_valido(novo_doc)):
                    conn.rollback()
                    return _resposta_documento_obrigatorio()
            existente, campo_dup = _cliente_duplicado(
                cur, empresa_id, campos, excluir_id=cliente_id)
            if existente:
                conn.rollback()
                current_app.logger.info(
                    "edicao cliente negada: duplicado campo=%s", campo_dup)
                return _resposta_cliente_duplicado(existente, campo_dup)
            sets, valores = [], []
            for campo in CAMPOS_CLIENTE + CAMPOS_PROSPECCAO:
                if campo not in campos:
                    continue
                sets.append(f"{campo} = %s")
                valores.append(campos[campo])
            if not sets:
                return jsonify({"erro": "Nada para atualizar."}), 400
            sets.append("atualizado_em = now()")
            valores += [cliente_id, empresa_id]
            cur.execute(
                "UPDATE public.clientes_consultoria SET " + ", ".join(sets) +
                " WHERE id = %s AND empresa_id::text = %s",
                valores,
            )
            # Leitura de volta: só confirma com a linha gravada.
            cur.execute(
                "SELECT id, nome, documento, email, sem_conta "
                "FROM public.clientes_consultoria "
                "WHERE id = %s AND empresa_id::text = %s",
                (cliente_id, empresa_id))
            gravado = cur.fetchone()
            if not gravado:
                conn.rollback()
                return jsonify({
                    "erro": "Não foi possível confirmar a edição. "
                            "Tente novamente.",
                    "erro_codigo": "edicao-nao-confirmada"}), 500
            conn.commit()
        return jsonify({"ok": True, "cliente": _s(dict(gravado))}), 200
    except Exception as e:
        current_app.logger.warning("editar cliente %s: %s", cliente_id, e)
        return jsonify({
            "erro": "Não foi possível editar o cliente agora. Confira a "
                    "conexão e tente novamente.",
            "erro_codigo": "falha-conexao"}), 500


@planejamento_bp.route("/api/planejamento/clientes/<int:cliente_id>", methods=["DELETE", "OPTIONS"])
@login_required_api
def excluir_cliente(cliente_id):
    """Exclui o cadastro: só ADM de verdade, com a senha do ADM
    (X-Confirm-Password) e leitura de volta (o cadastro tem de ter
    sumido) antes de confirmar."""
    ctx, erro = _exigir_adm_verdadeiro()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            erro_senha = _confirmar_senha_adm(cur, ctx)
            if erro_senha:
                return erro_senha
            empresa_id = _empresa_do_cliente(cur, cliente_id)
            if not _cliente_pertence(cur, empresa_id, cliente_id):
                return jsonify({"erro": "Cliente não encontrado."}), 404
            cur.execute(
                "DELETE FROM public.clientes_consultoria "
                "WHERE id = %s AND empresa_id::text = %s",
                (cliente_id, empresa_id),
            )
            # Leitura de volta: só confirma se sumiu de verdade.
            cur.execute(
                "SELECT id FROM public.clientes_consultoria "
                "WHERE id = %s AND empresa_id::text = %s",
                (cliente_id, empresa_id))
            if cur.fetchone():
                conn.rollback()
                return jsonify({
                    "erro": "Não foi possível confirmar a exclusão. "
                            "Tente novamente.",
                    "erro_codigo": "exclusao-nao-confirmada"}), 500
            conn.commit()
        return jsonify({"ok": True, "excluido": cliente_id}), 200
    except Exception as e:
        current_app.logger.warning("excluir cliente %s: %s", cliente_id, e)
        return jsonify({
            "erro": "Não foi possível excluir o cliente agora. Confira "
                    "a conexão e tente novamente.",
            "erro_codigo": "falha-conexao"}), 500


# --- Sub-recursos do cadastro (patrimônio, investimentos, bancos, cartões, metas, seguros)
SUBRECURSOS = {
    "patrimonio": ("cliente_patrimonio", ["tipo", "descricao", "valor", "onus", "observacao"], {"valor"}),
    "investimentos": ("cliente_investimentos", ["tipo", "instituicao", "valor", "rendimento_mensal_pct", "aporte_mensal", "observacao"], {"valor", "rendimento_mensal_pct", "aporte_mensal"}),
    "bancos": ("cliente_bancos", ["banco", "agencia", "conta", "tipo_conta", "saldo", "limite_credito", "gerente_nome", "gerente_telefone"], {"saldo", "limite_credito"}),
    "cartoes": ("cliente_cartoes", ["banco_bandeira", "final_cartao", "limite", "fatura_media_mensal", "dia_vencimento", "tipo"], {"limite", "fatura_media_mensal"}),
    "metas": ("cliente_metas", ["descricao", "valor_alvo", "valor_atual", "prazo", "prioridade", "status"], {"valor_alvo", "valor_atual"}),
    "seguros": ("cliente_seguros", ["tipo", "seguradora", "capital_segurado", "premio_mensal", "vigencia_inicio", "vigencia_fim", "beneficiarios", "observacao"], {"capital_segurado", "premio_mensal"}),
}


@planejamento_bp.route("/api/planejamento/clientes/<int:cliente_id>/<recurso>", methods=["GET", "OPTIONS"])
@login_required_api
def listar_subrecurso(cliente_id, recurso):
    _, erro = _exigir_adm()
    if erro:
        return erro
    if recurso not in SUBRECURSOS:
        return jsonify({"erro": "Recurso desconhecido."}), 404
    tabela = SUBRECURSOS[recurso][0]
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            empresa_id = _resolver_empresa_id(cur)
            if not _cliente_pertence(cur, empresa_id, cliente_id):
                return jsonify({"erro": "Cliente não encontrado."}), 404
            cur.execute(
                f"SELECT * FROM public.{tabela} "
                "WHERE cliente_id = %s AND empresa_id::text = %s ORDER BY id DESC",
                (cliente_id, empresa_id),
            )
            return jsonify({"ok": True, "itens": _s(cur.fetchall())}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/clientes/<int:cliente_id>/<recurso>", methods=["POST", "OPTIONS"])
@login_required_api
def criar_subrecurso(cliente_id, recurso):
    _, erro = _exigir_adm()
    if erro:
        return erro
    if recurso not in SUBRECURSOS:
        return jsonify({"erro": "Recurso desconhecido."}), 404
    tabela, campos, numericos = SUBRECURSOS[recurso]
    try:
        data = corpo_json(request)
        itens = _limpar_lista_publica([data], recurso)
    except ErroValidacao as e:
        corpo, status = e.resposta()
        return jsonify(corpo), status
    item = itens[0] if itens else {}
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            empresa_id = _resolver_empresa_id(cur)
            if not _cliente_pertence(cur, empresa_id, cliente_id):
                return jsonify({"erro": "Cliente não encontrado."}), 404
            colunas = ["cliente_id", "empresa_id"]
            valores = [cliente_id, empresa_id]
            for campo in campos:
                if campo not in item:
                    continue
                colunas.append(campo)
                valores.append(item[campo])
            placeholders = ", ".join(["%s"] * len(colunas))
            cur.execute(
                f"INSERT INTO public.{tabela} ({', '.join(colunas)}) "
                f"VALUES ({placeholders}) RETURNING id",
                valores,
            )
            novo_id = cur.fetchone()["id"]
            conn.commit()
        return jsonify({"ok": True, "id": novo_id}), 201
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/clientes/<int:cliente_id>/<recurso>/<int:item_id>", methods=["DELETE", "OPTIONS"])
@login_required_api
def excluir_subrecurso(cliente_id, recurso, item_id):
    _, erro = _exigir_adm()
    if erro:
        return erro
    if recurso not in SUBRECURSOS:
        return jsonify({"erro": "Recurso desconhecido."}), 404
    tabela = SUBRECURSOS[recurso][0]
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            empresa_id = _resolver_empresa_id(cur)
            cur.execute(
                f"DELETE FROM public.{tabela} "
                "WHERE id = %s AND cliente_id = %s AND empresa_id::text = %s",
                (item_id, cliente_id, empresa_id),
            )
            conn.commit()
        return jsonify({"ok": True}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


# --- Documentos anexados
@planejamento_bp.route("/api/planejamento/clientes/<int:cliente_id>/documentos", methods=["GET", "OPTIONS"])
@login_required_api
def listar_documentos(cliente_id):
    _, erro = _exigir_adm()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            empresa_id = _resolver_empresa_id(cur)
            if not _cliente_pertence(cur, empresa_id, cliente_id):
                return jsonify({"erro": "Cliente não encontrado."}), 404
            cur.execute(
                "SELECT id, tipo_documento, nome_arquivo, mime_type, tamanho_bytes, "
                "enviado_por, enviado_em FROM public.cliente_documentos "
                "WHERE cliente_id = %s AND empresa_id::text = %s ORDER BY enviado_em DESC",
                (cliente_id, empresa_id),
            )
            return jsonify({"ok": True, "documentos": _s(cur.fetchall())}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/clientes/<int:cliente_id>/documentos", methods=["POST", "OPTIONS"])
@login_required_api
def enviar_documento(cliente_id):
    ctx, erro = _exigir_adm()
    if erro:
        return erro
    arquivo = request.files.get("arquivo")
    tipo_documento = (request.form.get("tipo_documento") or "OUTRO").strip()
    if not arquivo or not arquivo.filename:
        return jsonify({"erro": "Nenhum arquivo enviado."}), 400
    conteudo = arquivo.read()
    if len(conteudo) > MAX_DOC_BYTES:
        return jsonify({"erro": "Arquivo maior que 5 MB."}), 400
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            empresa_id = _resolver_empresa_id(cur)
            if not _cliente_pertence(cur, empresa_id, cliente_id):
                return jsonify({"erro": "Cliente não encontrado."}), 404
            cur.execute(
                """INSERT INTO public.cliente_documentos
                   (cliente_id, empresa_id, tipo_documento, nome_arquivo,
                    mime_type, tamanho_bytes, conteudo_base64, enviado_por)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (cliente_id, empresa_id, tipo_documento, arquivo.filename,
                 arquivo.mimetype or "application/octet-stream", len(conteudo),
                 base64.b64encode(conteudo).decode("ascii"),
                 ctx.get("email")),
            )
            doc_id = cur.fetchone()["id"]
            conn.commit()
        return jsonify({"ok": True, "id": doc_id}), 201
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/documentos/<int:doc_id>/download", methods=["GET", "OPTIONS"])
@login_required_api
def baixar_documento(doc_id):
    _, erro = _exigir_adm()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            empresa_id = _resolver_empresa_id(cur)
            cur.execute(
                "SELECT nome_arquivo, mime_type, conteudo_base64 "
                "FROM public.cliente_documentos "
                "WHERE id = %s AND empresa_id::text = %s",
                (doc_id, empresa_id),
            )
            doc = cur.fetchone()
            if not doc or not doc["conteudo_base64"]:
                return jsonify({"erro": "Documento não encontrado."}), 404
            dados = base64.b64decode(doc["conteudo_base64"])
            return Response(
                dados,
                mimetype=doc["mime_type"] or "application/octet-stream",
                headers={"Content-Disposition": f'attachment; filename="{doc["nome_arquivo"]}"'},
            )
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/documentos/<int:doc_id>", methods=["DELETE", "OPTIONS"])
@login_required_api
def excluir_documento(doc_id):
    _, erro = _exigir_adm()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            empresa_id = _resolver_empresa_id(cur)
            cur.execute(
                "DELETE FROM public.cliente_documentos "
                "WHERE id = %s AND empresa_id::text = %s",
                (doc_id, empresa_id),
            )
            conn.commit()
        return jsonify({"ok": True}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


# ============================================================================
# SUCESSÃO PATRIMONIAL — aposentadoria, previdência, seguros, metas
# ============================================================================
CAMPOS_SUCESSAO = [
    "idade_aposentadoria_desejada", "renda_mensal_desejada",
    "anos_aposentadoria_esperados", "custo_inventario_estimado",
    "testamento", "holding_familiar", "doacao_planejada",
]


@planejamento_bp.route("/api/planejamento/clientes/<int:cliente_id>/sucessao", methods=["GET", "OPTIONS"])
@login_required_api
def obter_sucessao(cliente_id):
    _, erro = _exigir_adm()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            empresa_id = _resolver_empresa_id(cur)
            if not _cliente_pertence(cur, empresa_id, cliente_id):
                return jsonify({"erro": "Cliente não encontrado."}), 404
            cur.execute(
                "SELECT * FROM public.planos_sucessao "
                "WHERE cliente_id = %s AND empresa_id::text = %s",
                (cliente_id, empresa_id),
            )
            plano = cur.fetchone()
            totais = _totais_cliente(cur, empresa_id, cliente_id)
            return jsonify({"ok": True, "plano": _s(plano), "totais": totais}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/clientes/<int:cliente_id>/sucessao", methods=["POST", "OPTIONS"])
@login_required_api
def salvar_sucessao(cliente_id):
    _, erro = _exigir_adm()
    if erro:
        return erro
    try:
        data = corpo_json(request)
        idade = _num_estrito(data, "idade_aposentadoria_desejada", teto=130)
        anos = _num_estrito(data, "anos_aposentadoria_esperados", padrao=20, teto=100)
        valores = {
            "idade_aposentadoria_desejada": int(idade) if idade is not None else None,
            "renda_mensal_desejada": _num_estrito(data, "renda_mensal_desejada", padrao=0.0),
            "anos_aposentadoria_esperados": int(anos),
            "custo_inventario_estimado": _num_estrito(data, "custo_inventario_estimado", padrao=0.0),
            "testamento": texto(data, "testamento", padrao="NAO", max_len=20, rotulo="testamento") or "NAO",
            "holding_familiar": texto(data, "holding_familiar", padrao="NAO", max_len=20, rotulo="holding familiar") or "NAO",
            "doacao_planejada": _bool_estrito(data, "doacao_planejada"),
        }
    except ErroValidacao as e:
        corpo, status = e.resposta()
        return jsonify(corpo), status
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            empresa_id = _resolver_empresa_id(cur)
            if not _cliente_pertence(cur, empresa_id, cliente_id):
                return jsonify({"erro": "Cliente não encontrado."}), 404
            cur.execute(
                "SELECT id FROM public.planos_sucessao WHERE cliente_id = %s AND empresa_id::text = %s",
                (cliente_id, empresa_id),
            )
            existente = cur.fetchone()
            if existente:
                sets = ", ".join([f"{k} = %s" for k in valores])
                cur.execute(
                    f"UPDATE public.planos_sucessao SET {sets}, atualizado_em = now() "
                    "WHERE id = %s",
                    list(valores.values()) + [existente["id"]],
                )
                plano_id = existente["id"]
            else:
                colunas = ["cliente_id", "empresa_id"] + list(valores.keys())
                cur.execute(
                    f"INSERT INTO public.planos_sucessao ({', '.join(colunas)}) "
                    f"VALUES ({', '.join(['%s'] * len(colunas))}) RETURNING id",
                    [cliente_id, empresa_id] + list(valores.values()),
                )
                plano_id = cur.fetchone()["id"]
            conn.commit()
        return jsonify({"ok": True, "id": plano_id}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/clientes/<int:cliente_id>/sucessao/analisar", methods=["POST", "OPTIONS"])
@login_required_api
def analisar_sucessao(cliente_id):
    """Cobertura x necessidade: previdência + investimentos + seguros
    (capital segurado de vida/invalidez) comparados com a necessidade
    (renda desejada x anos de aposentadoria + custo de inventário)."""
    _, erro = _exigir_adm()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            empresa_id = _resolver_empresa_id(cur)
            if not _cliente_pertence(cur, empresa_id, cliente_id):
                return jsonify({"erro": "Cliente não encontrado."}), 404
            cur.execute(
                "SELECT * FROM public.planos_sucessao "
                "WHERE cliente_id = %s AND empresa_id::text = %s",
                (cliente_id, empresa_id),
            )
            plano = cur.fetchone()
            if not plano:
                return jsonify({"erro": "Salve o plano sucessório antes de analisar."}), 400
            totais = _totais_cliente(cur, empresa_id, cliente_id)
            renda = _num(plano["renda_mensal_desejada"])
            anos = _num(plano["anos_aposentadoria_esperados"], 20)
            custo_inv = _num(plano["custo_inventario_estimado"])
            necessidade = renda * 12 * anos + custo_inv
            cobertura = totais["previdencia"] + totais["investimentos"] + totais["seguros_capital"]
            gap = max(0.0, necessidade - cobertura)
            if necessidade <= 0:
                status, pct = "SEM_DADOS", 0.0
            else:
                pct = (cobertura / necessidade) * 100
                status = "ATENDE" if pct >= 100 else ("PARCIAL" if pct >= 60 else "NAO_ATENDE")
            linhas = [
                f"Necessidade estimada: R$ {necessidade:,.2f} "
                f"(renda de R$ {renda:,.2f}/mês por {int(anos)} anos"
                + (f" + custo de inventário R$ {custo_inv:,.2f}" if custo_inv > 0 else "") + ").",
                f"Cobertura atual: R$ {cobertura:,.2f} — previdência R$ {totais['previdencia']:,.2f}, "
                f"outros investimentos R$ {totais['investimentos']:,.2f}, "
                f"capital segurado R$ {totais['seguros_capital']:,.2f} ({pct:.0f}% da necessidade).",
            ]
            if status == "ATENDE":
                linhas.append("O plano atual cobre a necessidade estimada. Revisar anualmente e após mudanças de renda, família ou patrimônio.")
            elif status == "PARCIAL":
                linhas.append(f"Faltam R$ {gap:,.2f}. Avaliar aumento do aporte em previdência/investimentos e revisão do capital segurado.")
            elif status == "NAO_ATENDE":
                linhas.append(f"Faltam R$ {gap:,.2f}. Priorizar: aporte mensal em previdência, capital segurado de vida/invalidez e revisão das metas.")
            else:
                linhas.append("Informe a renda mensal desejada na aposentadoria para calcular a necessidade.")
            if (plano["testamento"] or "NAO") == "NAO":
                linhas.append("Testamento ainda não feito — incluir no plano sucessório.")
            if (plano["holding_familiar"] or "NAO") == "NAO" and totais["patrimonio"] > 0:
                linhas.append("Avaliar holding familiar / doação planejada para organizar a transmissão do patrimônio.")
            texto = " ".join(linhas)
            cur.execute(
                """UPDATE public.planos_sucessao
                   SET necessidade_total = %s, cobertura_total = %s, gap = %s,
                       status_atendimento = %s, analise_texto = %s, atualizado_em = now()
                   WHERE id = %s""",
                (necessidade, cobertura, gap, status, texto, plano["id"]),
            )
            conn.commit()
        return jsonify({
            "ok": True,
            "necessidade_total": necessidade,
            "cobertura_total": cobertura,
            "gap": gap,
            "percentual_cobertura": round(pct, 1),
            "status_atendimento": status,
            "analise": texto,
            "totais": totais,
        }), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


# ============================================================================
# PLANEJAMENTO FISCAL — regime, PAT, CNAEs, segmentos
# ============================================================================
# Anexo I do Simples Nacional — alíquota nominal e parcela a deduzir por faixa
# de receita bruta anual (RBT12). A alíquota efetiva é (RBT12 x alíquota -
# dedução) / RBT12. Valores oficiais da tabela do Simples Nacional.
ANEXO_I = [
    (180000.00, 0.040, 0.00),
    (360000.00, 0.073, 5940.00),
    (720000.00, 0.095, 13860.00),
    (1800000.00, 0.107, 22500.00),
    (3600000.00, 0.143, 87300.00),
    (4800000.00, 0.190, 378000.00),
]


def _aliquota_simples_efetiva(receita_anual):
    for teto, aliquota, deducao in ANEXO_I:
        if receita_anual <= teto:
            if receita_anual <= 0:
                return 0.0
            return max(0.0, (receita_anual * aliquota - deducao) / receita_anual * 100)
    return 19.0


def _presuncao_atividade(tipo_atividade):
    # Lucro Presumido: presunção de 8% (comércio/indústria) ou 32% (serviços)
    # para IRPJ; 12% (comércio/indústria) ou 32% (serviços) para CSLL.
    if (tipo_atividade or "COMERCIO").upper().startswith("SERV"):
        return 0.32, 0.32
    return 0.08, 0.12


def _comparar_regimes(receita, folha_mensal, margem_pct, tipo_atividade, aliquota_atual):
    lucro = receita * (margem_pct / 100.0)
    folha_anual = folha_mensal * 12
    cpp = folha_anual * 0.20  # INSS patronal 20% sobre a folha (fora do Simples)

    simples_aliquota = aliquota_atual if aliquota_atual else _aliquota_simples_efetiva(receita)
    simples_custo = receita * (simples_aliquota / 100.0)

    pres_irpj, pres_csll = _presuncao_atividade(tipo_atividade)
    base_irpj = receita * pres_irpj
    irpj_pres = base_irpj * 0.15 + max(0.0, base_irpj - 240000.0) * 0.10
    csll_pres = receita * pres_csll * 0.09
    pis_pres = receita * 0.0065
    cofins_pres = receita * 0.03
    presumido_custo = irpj_pres + csll_pres + pis_pres + cofins_pres + cpp

    irpj_real = max(0.0, lucro) * 0.15 + max(0.0, max(0.0, lucro) - 240000.0) * 0.10
    csll_real = max(0.0, lucro) * 0.09
    pis_real = receita * 0.0165
    cofins_real = receita * 0.076
    real_custo = irpj_real + csll_real + pis_real + cofins_real + cpp

    regimes = [
        {"regime": "SIMPLES_NACIONAL", "custo_anual": round(simples_custo, 2),
         "aliquota_efetiva": round(simples_aliquota, 2),
         "detalhe": "Alíquota efetiva do Anexo I (já inclui CPP na maioria dos anexos)."},
        {"regime": "LUCRO_PRESUMIDO", "custo_anual": round(presumido_custo, 2),
         "aliquota_efetiva": round((presumido_custo / receita * 100) if receita > 0 else 0, 2),
         "detalhe": f"Presunção IRPJ {pres_irpj*100:.0f}% / CSLL {pres_csll*100:.0f}% + PIS 0,65% + COFINS 3% + CPP 20% da folha."},
        {"regime": "LUCRO_REAL", "custo_anual": round(real_custo, 2),
         "aliquota_efetiva": round((real_custo / receita * 100) if receita > 0 else 0, 2),
         "detalhe": "IRPJ/CSLL sobre o lucro real + PIS 1,65% + COFINS 7,6% (sem créditos) + CPP 20% da folha."},
    ]
    return regimes, lucro


@planejamento_bp.route("/api/planejamento/clientes/<int:cliente_id>/fiscal", methods=["GET", "OPTIONS"])
@login_required_api
def obter_fiscal(cliente_id):
    _, erro = _exigir_adm()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            _garantir_reforma_tributaria(cur)
            empresa_id = _resolver_empresa_id(cur)
            if not _cliente_pertence(cur, empresa_id, cliente_id):
                return jsonify({"erro": "Cliente não encontrado."}), 404
            cur.execute(
                "SELECT * FROM public.planejamentos_fiscais "
                "WHERE cliente_id = %s AND empresa_id::text = %s",
                (cliente_id, empresa_id),
            )
            plano = cur.fetchone()
            cnaes = []
            if plano:
                cur.execute(
                    "SELECT * FROM public.fiscal_cnaes WHERE planejamento_id = %s ORDER BY id",
                    (plano["id"],),
                )
                cnaes = _s(cur.fetchall())
            # Sugestão de preenchimento a partir do e-CAC, quando existir
            ecac = None
            if _tabela_existe(cur, "ecac_situacao_fiscal"):
                cur.execute(
                    "SELECT regime_tributario, aliquota_efetiva_pct FROM public.ecac_situacao_fiscal "
                    "WHERE empresa_id::text = %s ORDER BY importado_em DESC LIMIT 1",
                    (empresa_id,),
                )
                ecac = cur.fetchone()
            reforma = None
            if plano:
                reforma = impacto_faturamento(
                    _num(plano.get("receita_bruta_anual")),
                    plano.get("competencia_referencia"),
                    plano.get("regime_atual") or "NAO_INFORMADO",
                    plano.get("normativa_fiscal") or "AUTOMATICA",
                    _num(plano["aliquota_efetiva_atual"])
                    if plano.get("aliquota_efetiva_atual") is not None else None,
                    bool(plano.get("opcao_regime_regular")))
            return jsonify({
                "ok": True, "plano": _s(plano), "cnaes": cnaes,
                "ecac": _s(ecac), "reforma_tributaria": reforma,
            }), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/clientes/<int:cliente_id>/fiscal", methods=["POST", "OPTIONS"])
@login_required_api
def salvar_fiscal(cliente_id):
    _, erro = _exigir_adm()
    if erro:
        return erro
    try:
        data = corpo_json(request)
        valores = {
            "regime_atual": normalizar_regime(
                texto(data, "regime_atual", padrao="NAO_INFORMADO",
                      max_len=40, rotulo="regime atual")),
            "receita_bruta_anual": _num_estrito(data, "receita_bruta_anual", padrao=0.0),
            "folha_mensal": _num_estrito(data, "folha_mensal", padrao=0.0),
            "margem_lucro_pct": _num_estrito(data, "margem_lucro_pct", padrao=0.0, teto=1000),
            "aliquota_efetiva_atual": _num_estrito(data, "aliquota_efetiva_atual", teto=1000),
            "cnae_principal": normalizar_cnae(
                texto(data, "cnae_principal", max_len=20, rotulo="CNAE principal")),
            "normativa_fiscal": normalizar_normativa(
                texto(data, "normativa_fiscal", max_len=20,
                      rotulo="normativa fiscal") or "AUTOMATICA"),
            "competencia_referencia": texto(
                data, "competencia_referencia", max_len=7,
                rotulo="competência de referência") or None,
            "opcao_regime_regular": _bool_estrito(data, "opcao_regime_regular"),
            "segmento": texto(data, "segmento", max_len=100, rotulo="segmento") or None,
            "tipo_atividade": texto(data, "tipo_atividade", padrao="COMERCIO", max_len=40, rotulo="tipo de atividade") or "COMERCIO",
            "pat_ativo": _bool_estrito(data, "pat_ativo"),
            "pat_valor_mensal": _num_estrito(data, "pat_valor_mensal", padrao=0.0),
            "pat_funcionarios": int(_num_estrito(data, "pat_funcionarios", padrao=0, teto=1000000)),
        }
    except ErroValidacao as e:
        corpo, status = e.resposta()
        return jsonify(corpo), status
    except ValueError as e:
        return jsonify({"erro": str(e), "campo": "fiscal"}), 400
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            _garantir_reforma_tributaria(cur)
            empresa_id = _resolver_empresa_id(cur)
            if not _cliente_pertence(cur, empresa_id, cliente_id):
                return jsonify({"erro": "Cliente não encontrado."}), 404
            cur.execute(
                "SELECT id FROM public.planejamentos_fiscais WHERE cliente_id = %s AND empresa_id::text = %s",
                (cliente_id, empresa_id),
            )
            existente = cur.fetchone()
            if existente:
                sets = ", ".join([f"{k} = %s" for k in valores])
                cur.execute(
                    f"UPDATE public.planejamentos_fiscais SET {sets}, atualizado_em = now() WHERE id = %s",
                    list(valores.values()) + [existente["id"]],
                )
                plano_id = existente["id"]
            else:
                colunas = ["cliente_id", "empresa_id"] + list(valores.keys())
                cur.execute(
                    f"INSERT INTO public.planejamentos_fiscais ({', '.join(colunas)}) "
                    f"VALUES ({', '.join(['%s'] * len(colunas))}) RETURNING id",
                    [cliente_id, empresa_id] + list(valores.values()),
                )
                plano_id = cur.fetchone()["id"]
            conn.commit()
        return jsonify({"ok": True, "id": plano_id}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/clientes/<int:cliente_id>/fiscal/analisar", methods=["POST", "OPTIONS"])
@login_required_api
def analisar_fiscal(cliente_id):
    """Simulação de regimes tributários + PAT + orientações de CNAE/segmento.
    É uma simulação com premissas declaradas — não substitui o contador."""
    _, erro = _exigir_adm()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            empresa_id = _resolver_empresa_id(cur)
            if not _cliente_pertence(cur, empresa_id, cliente_id):
                return jsonify({"erro": "Cliente não encontrado."}), 404
            cur.execute(
                "SELECT * FROM public.planejamentos_fiscais "
                "WHERE cliente_id = %s AND empresa_id::text = %s",
                (cliente_id, empresa_id),
            )
            plano = cur.fetchone()
            if not plano:
                return jsonify({"erro": "Salve os dados fiscais antes de analisar."}), 400
            receita = _num(plano["receita_bruta_anual"])
            if receita <= 0:
                return jsonify({"erro": "Informe a receita bruta anual para simular os regimes."}), 400
            aliquota_atual = _num(plano["aliquota_efetiva_atual"]) if plano["aliquota_efetiva_atual"] is not None else None
            if aliquota_atual is None and _tabela_existe(cur, "ecac_situacao_fiscal"):
                cur.execute(
                    "SELECT aliquota_efetiva_pct FROM public.ecac_situacao_fiscal "
                    "WHERE empresa_id::text = %s ORDER BY importado_em DESC LIMIT 1",
                    (empresa_id,),
                )
                ecac = cur.fetchone()
                if ecac and ecac["aliquota_efetiva_pct"] is not None:
                    aliquota_atual = float(ecac["aliquota_efetiva_pct"])
            _garantir_reforma_tributaria(cur)
            regimes, lucro = _comparar_regimes(
                receita, _num(plano["folha_mensal"]), _num(plano["margem_lucro_pct"]),
                plano["tipo_atividade"], aliquota_atual,
            )
            regime_atual = (plano["regime_atual"] or "NAO_INFORMADO").upper()
            custo_atual = None
            for r in regimes:
                if r["regime"] == regime_atual:
                    custo_atual = r["custo_anual"]
            melhor = min(regimes, key=lambda r: r["custo_anual"])
            economia = round(max(0.0, (custo_atual - melhor["custo_anual"]) if custo_atual is not None else 0.0), 2)

            # PAT — dedução de até 4% do IRPJ devido com gastos de alimentação
            irpj_melhor = 0.0
            if melhor["regime"] == "LUCRO_PRESUMIDO":
                pres_irpj, _ = _presuncao_atividade(plano["tipo_atividade"])
                base = receita * pres_irpj
                irpj_melhor = base * 0.15 + max(0.0, base - 240000.0) * 0.10
            elif melhor["regime"] == "LUCRO_REAL":
                irpj_melhor = max(0.0, lucro) * 0.15 + max(0.0, max(0.0, lucro) - 240000.0) * 0.10
            gasto_pat_anual = _num(plano["pat_valor_mensal"]) * 12
            economia_pat = round(min(gasto_pat_anual, 0.04 * irpj_melhor), 2) if gasto_pat_anual > 0 and irpj_melhor > 0 else 0.0

            observacoes = [
                "Simulação com premissas declaradas — validar com o contador antes de qualquer mudança de regime.",
                f"Lucro anual estimado: R$ {lucro:,.2f} (margem de {_num(plano['margem_lucro_pct']):.1f}% sobre a receita).",
            ]
            if melhor["regime"] != regime_atual and custo_atual is not None:
                observacoes.append(
                    f"Menor custo simulado: {melhor['regime']} (R$ {melhor['custo_anual']:,.2f}/ano), "
                    f"economia estimada de R$ {economia:,.2f}/ano frente ao regime atual."
                )
            elif custo_atual is not None:
                observacoes.append("O regime atual já é o de menor custo nesta simulação.")
            if economia_pat > 0:
                observacoes.append(
                    f"PAT: economia estimada de R$ {economia_pat:,.2f}/ano "
                    "(dedução de até 4% do IRPJ devido com alimentação do trabalhador)."
                )
            elif _num(plano["pat_funcionarios"]) > 0:
                observacoes.append("PAT não ativo: avaliar adesão — a dedução pode chegar a 4% do IRPJ devido.")
            if plano["cnae_principal"]:
                observacoes.append(
                    f"CNAE principal {plano['cnae_principal']}: conferir o enquadramento no anexo do Simples "
                    "e avaliar desmembrar atividades com alíquota menor em CNAE próprio."
                )
            else:
                observacoes.append("Informe o CNAE principal para avaliar troca/abertura de CNAEs por segmento.")
            observacoes.append(
                "Segmentos de produtos com alíquota menor: comparar o mix por CNAE/anexo antes de precificar — "
                "a alíquota efetiva muda por atividade."
            )

            reforma = impacto_faturamento(
                receita, plano.get("competencia_referencia"),
                regime_atual, plano.get("normativa_fiscal") or "AUTOMATICA",
                aliquota_atual, bool(plano.get("opcao_regime_regular")))
            observacoes.extend(reforma["observacoes"])
            resultado = {
                "reforma_tributaria": reforma,
                "regimes": regimes,
                "lucro_anual_estimado": round(lucro, 2),
                "melhor_regime": melhor["regime"],
                "economia_anual_regime": economia,
                "pat": {
                    "ativo": bool(plano["pat_ativo"]),
                    "gasto_anual": round(gasto_pat_anual, 2),
                    "economia_anual_estimada": economia_pat,
                },
                "observacoes": observacoes,
                "aviso": "Simulação — não é cálculo oficial nem promessa de economia. Validar com contador.",
            }
            recomendacao = (
                f"Regime de menor custo simulado: {melhor['regime']}. "
                f"Economia estimada de R$ {economia:,.2f}/ano vs. regime atual"
                + (f" + R$ {economia_pat:,.2f}/ano de PAT." if economia_pat > 0 else ".")
            )
            cur.execute(
                """UPDATE public.planejamentos_fiscais
                   SET resultado_json = %s::jsonb, recomendacao = %s,
                       economia_anual_estimada = %s, status = 'ANALISADO',
                       atualizado_em = now()
                   WHERE id = %s""",
                (json.dumps(resultado), recomendacao, economia + economia_pat, plano["id"]),
            )
            conn.commit()
        return jsonify({"ok": True, "resultado": resultado, "recomendacao": recomendacao}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/clientes/<int:cliente_id>/fiscal/cnaes", methods=["POST", "OPTIONS"])
@login_required_api
def adicionar_cnae(cliente_id):
    _, erro = _exigir_adm()
    if erro:
        return erro
    try:
        data = corpo_json(request)
        cnae = normalizar_cnae(texto(data, "cnae", max_len=20, rotulo="CNAE"))
        descricao = texto(data, "descricao", max_len=200, rotulo="descrição") or None
        segmento_cnae = texto(data, "segmento", max_len=100, rotulo="segmento") or None
        aliquota = _num_estrito(data, "aliquota_indicativa", teto=1000)
        acao = texto(data, "acao", padrao="MANTER", max_len=40, rotulo="ação") or "MANTER"
        observacao = texto(data, "observacao", max_len=2000, rotulo="observação") or None
    except ValueError as e:
        return jsonify({"erro": str(e), "campo": "cnae"}), 400
    except ErroValidacao as e:
        corpo, status = e.resposta()
        return jsonify(corpo), status
    if not cnae:
        return jsonify({"erro": "Informe o CNAE.", "campo": "cnae"}), 400
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            empresa_id = _resolver_empresa_id(cur)
            cur.execute(
                "SELECT id FROM public.planejamentos_fiscais WHERE cliente_id = %s AND empresa_id::text = %s",
                (cliente_id, empresa_id),
            )
            plano = cur.fetchone()
            if not plano:
                return jsonify({"erro": "Salve os dados fiscais antes de registrar CNAEs."}), 400
            cur.execute(
                """INSERT INTO public.fiscal_cnaes
                   (planejamento_id, cnae, descricao, segmento, aliquota_indicativa, acao, observacao)
                   VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (plano["id"], cnae, descricao, segmento_cnae,
                 aliquota, acao, observacao),
            )
            novo_id = cur.fetchone()["id"]
            conn.commit()
        return jsonify({"ok": True, "id": novo_id}), 201
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/fiscal/cnaes/<int:cnae_id>", methods=["DELETE", "OPTIONS"])
@login_required_api
def excluir_cnae(cnae_id):
    _, erro = _exigir_adm()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            cur.execute("DELETE FROM public.fiscal_cnaes WHERE id = %s", (cnae_id,))
            conn.commit()
        return jsonify({"ok": True}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


# ============================================================================
# LEADS (ADM) — lista e conversão em cadastro
# ============================================================================
@planejamento_bp.route("/api/planejamento/leads", methods=["GET", "OPTIONS"])
@login_required_api
def listar_leads():
    _, erro = _exigir_adm()
    if erro:
        return erro
    status = (request.args.get("status") or "").strip().upper()
    origem = (request.args.get("origem") or "").strip().upper()
    busca = (request.args.get("busca") or "").strip()
    if status and status not in {"NOVO", "CONTATADO", "CONVERTIDO", "DESCARTADO"}:
        return jsonify({"erro": "Status inválido.", "campo": "status"}), 400
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            # dados_completos sem os documentos (base64) para a lista ficar leve;
            # cadastro_completo/qtd_documentos alimentam a tabela do ADM.
            if _coluna_dados_completos(cur):
                sql = (
                    "SELECT id, nome, email, whatsapp, empresa, segmento, "
                    "faturamento_faixa, interesse, origem, status, lgpd_aceite, "
                    "empresa_id, convertido_cliente_id, criado_em, "
                    "CASE WHEN dados_completos IS NULL OR dados_completos = '{}'::jsonb "
                    "THEN FALSE ELSE TRUE END AS cadastro_completo, "
                    "CASE WHEN dados_completos ? 'documentos' "
                    "THEN jsonb_array_length(dados_completos->'documentos') ELSE 0 END "
                    "AS qtd_documentos, "
                    "dados_completos - 'documentos' AS dados_completos "
                    "FROM public.leads_site"
                )
            else:
                sql = "SELECT *, FALSE AS cadastro_completo, 0 AS qtd_documentos FROM public.leads_site"
            # Origens reais gravadas + contagem (dinamico: qualquer origem
            # nova aparece sozinha; vazio agrupa como SEM_ORIGEM).
            cur.execute(
                "SELECT COALESCE(NULLIF(UPPER(TRIM(origem)), ''), 'SEM_ORIGEM') AS origem, "
                "COUNT(*) AS total FROM public.leads_site GROUP BY 1 ORDER BY total DESC, origem"
            )
            origens = [{"origem": r["origem"], "total": int(r["total"])} for r in cur.fetchall()]
            condicoes, params = [], []
            if status:
                # Status gravado pode vir com caixa/espacos diferentes de
                # registros antigos: o filtro de convertidos precisa achar.
                condicoes.append("UPPER(TRIM(status)) = %s")
                params.append(status)
            if origem == "SEM_ORIGEM":
                condicoes.append("(origem IS NULL OR TRIM(origem) = '')")
            elif origem:
                condicoes.append("UPPER(TRIM(origem)) = %s")
                params.append(origem)
            if condicoes:
                sql += " WHERE " + " AND ".join(condicoes)
            sql += " ORDER BY criado_em DESC LIMIT 500"
            cur.execute(sql, params)
            leads = cur.fetchall()
            for lead in leads:
                lead["status"] = (lead.get("status") or "").strip().upper()
            if busca:
                def _doc(lead):
                    dc = lead.get("dados_completos") or {}
                    cli = dc.get("cliente") if isinstance(dc, dict) else {}
                    return (cli or {}).get("documento")
                leads = [l for l in leads if _confere_busca(
                    busca, l.get("nome"), l.get("email"), l.get("whatsapp"),
                    l.get("empresa"), _doc(l))]
            return jsonify({"ok": True, "leads": _s(leads[:200]), "origens": origens}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/leads/<int:lead_id>", methods=["GET", "OPTIONS"])
@login_required_api
def detalhe_lead(lead_id):
    """Devolve o lead com o cadastro completo para revisão do ADM antes
    de converter. Os documentos vêm sem o conteúdo base64 (só metadados)."""
    _, erro = _exigir_adm()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            if _coluna_dados_completos(cur):
                cur.execute(
                    "SELECT id, nome, email, whatsapp, empresa, segmento, "
                    "faturamento_faixa, interesse, origem, status, lgpd_aceite, "
                    "empresa_id, convertido_cliente_id, criado_em, dados_completos "
                    "FROM public.leads_site WHERE id = %s",
                    (lead_id,),
                )
            else:
                cur.execute("SELECT * FROM public.leads_site WHERE id = %s", (lead_id,))
            lead = cur.fetchone()
            if not lead:
                return jsonify({"erro": "Lead não encontrado."}), 404
            lead = dict(lead)
            dc = lead.get("dados_completos") or {}
            if isinstance(dc, dict) and isinstance(dc.get("documentos"), list):
                dc = dict(dc)
                dc["documentos"] = [
                    {k: v for k, v in d.items() if k != "conteudo_base64"}
                    for d in dc["documentos"] if isinstance(d, dict)
                ]
                lead["dados_completos"] = dc
            return jsonify({"ok": True, "lead": _s(lead)}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/leads/<int:lead_id>", methods=["PATCH", "OPTIONS"])
@login_required_api
def atualizar_lead(lead_id):
    _, erro = _exigir_adm()
    if erro:
        return erro
    try:
        data = corpo_json(request)
        status = texto(data, "status", max_len=20, rotulo="status").strip().upper()
    except ErroValidacao as e:
        corpo, status_http = e.resposta()
        return jsonify(corpo), status_http
    if status not in {"NOVO", "CONTATADO", "CONVERTIDO", "DESCARTADO"}:
        return jsonify({"erro": "Status inválido.", "campo": "status"}), 400
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            cur.execute(
                "UPDATE public.leads_site SET status = %s WHERE id = %s",
                (status, lead_id),
            )
            conn.commit()
        return jsonify({"ok": True}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/leads/<int:lead_id>", methods=["DELETE", "OPTIONS"])
@login_required_api
def excluir_lead(lead_id):
    """Exclui lead (ADM) — limpeza de teste e pedido LGPD do titular."""
    ctx, erro = _exigir_adm()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            cur.execute(
                "DELETE FROM public.leads_site WHERE id = %s RETURNING id",
                (lead_id,),
            )
            apagado = cur.fetchone()
            conn.commit()
        if not apagado:
            return jsonify({"erro": "Lead não encontrado."}), 404
        # Auditoria: quem excluiu, quando e qual lead — sem dado pessoal.
        current_app.logger.info(
            "auditoria: lead %s excluido por usuario %s (%s) em %s",
            lead_id,
            ctx.get("usuario_id") or ctx.get("id") or "?",
            (ctx.get("role") or "").upper(),
            datetime.now(timezone.utc).isoformat(),
        )
        return jsonify({"ok": True, "excluido": lead_id}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@planejamento_bp.route("/api/planejamento/leads/<int:lead_id>/converter", methods=["POST", "OPTIONS"])
@login_required_api
def converter_lead(lead_id):
    """Cria o cadastro do cliente a partir do lead e marca o lead CONVERTIDO.
    É assim que o lead do site alimenta o fluxo de relatórios 360°: o
    cadastro vira cliente da consultoria e pode receber diagnóstico.
    Lead com cadastro completo (dados_completos): importa os dados pessoais,
    endereço, renda, cônjuge, patrimônio, investimentos, bancos, cartões,
    metas, seguros e documentos para o cliente e as sub-tabelas. Lead
    simples (só contato): mantém o comportamento anterior."""
    ctx, erro = _exigir_adm()
    if erro:
        return erro
    try:
        with get_db() as conn, conn.cursor() as cur:
            ok, msg = _tabelas_ok(cur)
            if not ok:
                return jsonify({"erro": msg}), 503
            erro_senha = _confirmar_senha_adm(cur, ctx)
            if erro_senha:
                return erro_senha
            empresa_id = _resolver_empresa_id(cur)
            cur.execute("SELECT * FROM public.leads_site WHERE id = %s FOR UPDATE", (lead_id,))
            lead = cur.fetchone()
            if not lead:
                return jsonify({"erro": "Lead não encontrado."}), 404
            lead = dict(lead)
            lead["status"] = (lead.get("status") or "").strip().upper()
            if lead["status"] == "CONVERTIDO" and lead["convertido_cliente_id"]:
                return jsonify({"ok": True, "cliente_id": lead["convertido_cliente_id"], "ja_convertido": True}), 200
            dc = lead.get("dados_completos") or {}
            if not isinstance(dc, dict):
                dc = {}
            dc_cliente = dc.get("cliente") or {}
            if not isinstance(dc_cliente, dict):
                dc_cliente = {}

            # --- Monta o cadastro do cliente: base do lead + dados completos
            cliente = {
                "nome": lead["nome"],
                "email": lead["email"],
                "whatsapp": lead["whatsapp"],
                "empresa_trabalho": lead["empresa"],
                "observacoes": (
                    f"Lead do site público ({lead['origem']}) — segmento: {lead['segmento'] or 'não informado'}; "
                    f"faturamento: {lead['faturamento_faixa'] or 'não informado'}. "
                    f"Interesse: {lead['interesse'] or '-'}"
                ),
                "lgpd_aceite": True,
            }
            for campo in CAMPOS_CLIENTE:
                if campo in ("lgpd_aceite", "status"):
                    continue
                valor = dc_cliente.get(campo)
                if valor is None or valor == "":
                    continue
                cliente[campo] = valor
            if "tipo_pessoa" not in cliente:
                # Lead simples (sem cadastro completo) mantém o comportamento anterior.
                cliente["tipo_pessoa"] = "PJ" if not dc else "PF"

            documento = (cliente.get("documento") or "").strip()
            if not documento_valido(documento):
                # Virar cliente exige CPF/CNPJ válido: lead sem
                # documento não converte e nada é gravado.
                conn.rollback()
                return _resposta_documento_obrigatorio()
            # Conversão de lead (dono, 17/12/2026): documento/
            # e-mail/nome+e-mail já cadastrados na mesma empresa
            # VINCULAM o lead ao cliente existente — sem duplicar
            # cadastro nem importar subdados de novo. Cadastro
            # manual/edição/signup continuam negando duplicado.
            existente, campo_dup = _cliente_duplicado(cur, empresa_id, {
                "nome": cliente.get("nome"),
                "documento": documento,
                "email": cliente.get("email"),
            })
            if existente:
                cliente_id = existente["id"]
                cur.execute(
                    "UPDATE public.leads_site SET status = 'CONVERTIDO', "
                    "convertido_cliente_id = %s, empresa_id = %s "
                    "WHERE id = %s",
                    (cliente_id, empresa_id, lead_id))
                cur.execute(
                    "SELECT UPPER(TRIM(status)) AS status, "
                    "convertido_cliente_id FROM public.leads_site "
                    "WHERE id = %s", (lead_id,))
                conferido = cur.fetchone()
                if (not conferido or conferido["status"] != "CONVERTIDO"
                        or conferido["convertido_cliente_id"] != cliente_id):
                    conn.rollback()
                    return jsonify({
                        "erro": "Não foi possível confirmar a "
                                "conversão. Tente novamente.",
                        "erro_codigo": "conversao-nao-confirmada"}), 500
                conn.commit()
                rotulo_pt, rotulo_en, rotulo_es = _ROTULOS_DUPLICADO.get(
                    campo_dup, _ROTULOS_DUPLICADO["email"])
                nome_existente = existente.get("nome") or ""
                current_app.logger.info(
                    "conversao lead vinculada: campo=%s cliente=%s",
                    campo_dup, cliente_id)
                return jsonify({
                    "ok": True,
                    "status": "CONVERTIDO",
                    "cliente_id": cliente_id,
                    "vinculado": True,
                    "ja_cadastrado": True,
                    "campo": campo_dup,
                    "mensagem": (
                        f"Lead vinculado ao cliente já cadastrado: "
                        f"{nome_existente} (cadastro {cliente_id}), "
                        f"mesmo {rotulo_pt}. Nenhum cadastro novo "
                        "foi criado."),
                    "mensagem_i18n": {
                        "pt": (f"Lead vinculado ao cliente já "
                               f"cadastrado: {nome_existente} "
                               f"(cadastro {cliente_id}), mesmo "
                               f"{rotulo_pt}. Nenhum cadastro novo "
                               "foi criado."),
                        "en": (f"Lead linked to the already "
                               f"registered client: {nome_existente} "
                               f"(record {cliente_id}), same "
                               f"{rotulo_en}. No new record was "
                               "created."),
                        "es": (f"Lead vinculado al cliente ya "
                               f"registrado: {nome_existente} "
                               f"(registro {cliente_id}), mismo "
                               f"{rotulo_es}. No se creó ningún "
                               "registro nuevo."),
                    },
                }), 200

            colunas_vivas = _colunas(cur, "clientes_consultoria")
            colunas = ["empresa_id"]
            valores = [empresa_id]
            placeholders = ["%s"]
            for campo in CAMPOS_CLIENTE:
                if campo not in cliente or campo not in colunas_vivas:
                    continue
                colunas.append(campo)
                if campo in CAMPOS_NUMERICOS_CLIENTE:
                    valores.append(_num(cliente[campo]))
                elif campo == "dependentes":
                    valores.append(int(_num(cliente[campo])))
                else:
                    valores.append(cliente[campo])
                placeholders.append("%s")
            # lgpd_aceite aqui vem do aceite que a PRÓPRIA pessoa deu
            # no formulário do site (leads_site.lgpd_aceite), não de
            # registro feito pelo ADM na conversão.
            if "lgpd_aceite" in colunas_vivas:
                colunas.append("lgpd_aceite"); placeholders.append("TRUE")
            if "lgpd_aceite_em" in colunas_vivas:
                colunas.append("lgpd_aceite_em"); placeholders.append("now()")
            if "criado_por" in colunas_vivas:
                colunas.append("criado_por"); placeholders.append("%s")
                valores.append(ctx.get("email"))
            if "status" in colunas_vivas:
                colunas.append("status"); placeholders.append("'ATIVO'")
            cur.execute(
                f"INSERT INTO public.clientes_consultoria ({', '.join(colunas)}) "
                f"VALUES ({', '.join(placeholders)}) RETURNING id",
                valores,
            )
            cliente_id = cur.fetchone()["id"]

            # --- Importa as sub-tabelas do cadastro completo
            importados = {}
            for recurso in ("patrimonio", "investimentos", "bancos", "cartoes", "metas", "seguros"):
                itens = _limpar_lista_publica(dc.get(recurso), recurso)
                tabela = SUBRECURSOS[recurso][0]
                n = 0
                vivas = _colunas(cur, tabela)
                for item in itens:
                    item = {k: v for k, v in item.items() if k in vivas}
                    cols = ["cliente_id", "empresa_id"] + list(item.keys())
                    vals = [cliente_id, empresa_id] + list(item.values())
                    try:
                        with conn.transaction():
                            cur.execute(
                                f"INSERT INTO public.{tabela} ({', '.join(cols)}) "
                                f"VALUES ({', '.join(['%s'] * len(cols))})",
                                vals,
                            )
                        n += 1
                    except Exception:
                        current_app.logger.warning(
                            "lead %s: item de %s nao importado", lead_id, recurso)
                importados[recurso] = n
            n_docs = 0
            docs = dc.get("documentos")
            if isinstance(docs, list):
                for doc in docs:
                    if not isinstance(doc, dict):
                        continue
                    b64 = (doc.get("conteudo_base64") or "").strip()
                    if not b64:
                        continue
                    try:
                        bruto = base64.b64decode(b64, validate=True)
                    except Exception:
                        continue
                    if len(bruto) > MAX_DOC_BYTES:
                        continue
                    cur.execute(
                        """INSERT INTO public.cliente_documentos
                           (cliente_id, empresa_id, tipo_documento, nome_arquivo,
                            mime_type, tamanho_bytes, conteudo_base64, enviado_por)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, 'SITE_PUBLICO')""",
                        (cliente_id, empresa_id,
                         (doc.get("tipo_documento") or "OUTRO")[:40],
                         (doc.get("nome_arquivo") or "documento")[:255],
                         (doc.get("mime_type") or "application/octet-stream")[:100],
                         len(bruto), b64),
                    )
                    n_docs += 1
            importados["documentos"] = n_docs

            # --- Cria a conta de acesso do cliente (login no EDRAS 360°)
            # A senha é temporária: o ADM entrega ao cliente, que troca no
            # primeiro acesso (POST /api/saas/alterar-senha). Se o e-mail
            # já tem conta, nada é sobrescrito.
            doc_convertido = re.sub(r"\D", "", documento)
            try:
                with conn.transaction():
                    conta = _criar_conta_cliente(
                        cur, lead["nome"], lead["email"], senha=None,
                        empresa_nome=lead["empresa"],
                        cnpj=doc_convertido if len(doc_convertido) == 14 else None,
                        segmento=lead["segmento"],
                        origem="CONVERSAO_LEAD",
                        troca_senha_obrigatoria=True,
                        documento=doc_convertido,
                    )
            except Exception as e:
                current_app.logger.warning("lead %s: conta nao criada: %s", lead_id, e)
                conta = {"criada": False,
                         "motivo": "Cadastro convertido; a conta de acesso não foi criada agora."}

            cur.execute(
                "UPDATE public.leads_site SET status = 'CONVERTIDO', convertido_cliente_id = %s, empresa_id = %s WHERE id = %s",
                (cliente_id, empresa_id, lead_id),
            )
            cur.execute(
                "SELECT UPPER(TRIM(status)) AS status, convertido_cliente_id "
                "FROM public.leads_site WHERE id = %s", (lead_id,))
            conferido = cur.fetchone()
            if not conferido or conferido["status"] != "CONVERTIDO":
                conn.rollback()
                return jsonify({"erro": "Não foi possível confirmar a conversão. Tente novamente.",
                                "erro_codigo": "conversao-nao-confirmada"}), 500
            conn.commit()
        return jsonify({
            "ok": True,
            "status": "CONVERTIDO",
            "cliente_id": cliente_id,
            "importados": importados,
            "conta_criada": bool(conta.get("criada")),
            "conta_motivo": conta.get("motivo"),
            "usuario_email": lead["email"] if conta.get("criada") else None,
            "senha_temporaria": conta.get("senha_temporaria"),
            "empresa_id": conta.get("empresa_id"),
            "assinatura": conta.get("assinatura"),
            "motivo_assinatura": conta.get("motivo_assinatura"),
            "pix_automatico": (
                "Pendente — o cliente autoriza o Pix Automático no contrato "
                "ou no primeiro acesso."
            ),
        }), 201
    except Exception as e:
        current_app.logger.warning("converter lead %s falhou: %s", lead_id, e)
        return jsonify({"erro": "Não foi possível converter o lead agora. Confira os dados e tente novamente.",
                        "erro_codigo": "falha-conversao"}), 500
