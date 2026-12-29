"""API SaaS EM PRODUÇÃO (psycopg) — registro, login, sessão, planos e webhook.

Substitui o blueprint SQLAlchemy de ``services/saas.py`` (morto: modelos
com ``id`` inteiro, incompatíveis com os ``id`` texto/UUID do Supabase,
sem ``db.init_app`` e sem tabelas ``planos``/``assinaturas``).

Usa as mesmas tabelas e a mesma sessão do ``app.py``:
- sessão Flask: ``usuario_id``, ``empresa_id``, ``email``, ``role``;
- tabelas: ``public.usuarios``, ``public.empresas`` (``id`` sem tipo
  garantido — tratado como texto, como no restante do app),
  ``public.planos``, ``public.assinaturas`` e
  ``public.pix_automatico_autorizacoes`` (migração
  ``sql/04-plano-assinatura-pix.sql``).

Modelo comercial (decisão LEANDRO1, 2026-12-10): dois planos —
- EDRAS360: 6 meses grátis (TRIAL de 180 dias); depois R$ 9,90/mês por
  empresa, via Pix Automático (``services/pix_automatico.py``). O cadastro
  exige a autorização do Pix Automático (CPF + consentimento); a cobrança
  só começa após o trial e só quando o PSP estiver configurado.
- ANTECIPADO (Compra Antecipada): R$ 30,00 uma única vez, via Pix, e 12
  meses isento de mensalidade. Válido SOMENTE para os 100 primeiros
  assinantes (``PLANO_ANTECIPADO_VAGAS``). Após os 12 meses, a assinatura
  passa para o plano mensal EDRAS360 (R$ 9,90/mês via Pix Automático),
  salvo cancelamento.
"""
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps

import psycopg
from flask import Blueprint, current_app, jsonify, request, session
from psycopg.rows import dict_row
from werkzeug.security import check_password_hash, generate_password_hash

from services.nivel_confianca import calcular_nivel_confianca
from services.reforma_tributaria import setor_codigo_do_segmento
from services.pix_automatico import (
    buscar_pagamento,
    buscar_preapproval,
    criar_pagamento_pix_unico,
    criar_preapproval,
    registrar_autorizacao,
    status_pix_para_assinatura,
    verificar_assinatura_webhook,
)
from services.saas import (
    CATALOGO_PLANOS,
    PLANO_ANTECIPADO_CODIGO,
    PLANO_ANTECIPADO_GRACA_DIAS,
    PLANO_ANTECIPADO_MESES,
    PLANO_ANTECIPADO_VAGAS,
    PLANO_ANTECIPADO_VALOR,
    PLANO_CODIGO,
    PLANO_TRIAL_DIAS,
    PLANO_VALOR_MENSAL,
)

from services.validacao import (
    ErroValidacao,
    cnpj_valido,
    documento_valido,
    corpo_json,
    cpf_valido,
    email_valido,
    senha_texto,
    texto,
)

saas_bp = Blueprint("saas", __name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ROLES_ADM = {"ADMIN", "SUPERADMIN", "CONSULTOR"}


def get_db():
    db_url = os.getenv("DATABASE_URL", "")
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    if not db_url:
        raise RuntimeError("DATABASE_URL não configurada.")
    return psycopg.connect(db_url, row_factory=dict_row)


def _tabela_existe(cur, nome):
    cur.execute("SELECT to_regclass(%s) AS reg", (f"public.{nome}",))
    return bool(cur.fetchone()["reg"])


def _colunas(cur, tabela):
    """Colunas reais da tabela no Supabase (a tabela viva decide)."""
    cur.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %s",
        (tabela,),
    )
    return {r["column_name"] for r in cur.fetchall()}


def _inserir(cur, tabela, valores, obrigatorias=()):
    """INSERT com apenas as colunas que existem na tabela viva.

    ``valores`` é um dict coluna -> valor (None é ignorado, exceto quando
    a coluna é obrigatória — o chamador garante os obrigatórios).
    ``obrigatorias`` lista colunas que NÃO podem ser descartadas em
    silêncio: se uma delas não existe na tabela viva, o cadastro FALHA
    com erro claro em vez de criar um registro quebrado (ex.: usuário
    sem senha_hash, que depois nunca consegue entrar — causa encontrada
    2026-12-11, sql/06).
    Retorna a linha inserida (id como texto, quando houver).
    """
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
    cols = []
    vals = []
    for coluna, valor in valores.items():
        if coluna in existentes and valor is not None:
            cols.append(coluna)
            vals.append(valor)
    if not cols:
        raise RuntimeError(f"Tabela public.{tabela} sem colunas conhecidas.")
    placeholders = ", ".join(["%s"] * len(cols))
    cur.execute(
        f"INSERT INTO public.{tabela} ({', '.join(cols)}) "
        f"VALUES ({placeholders}) RETURNING id::text AS id",
        vals,
    )
    return cur.fetchone()


def _sessao_ctx():
    return {
        "usuario_id": session.get("usuario_id"),
        "empresa_id": session.get("empresa_id"),
        "email": session.get("email"),
        # Sessão sem papel é CLIENTE — nunca administrador.
        "role": session.get("role") or "CLIENTE",
    }


def _login_necessario(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_fn = current_app.config.get("LOGIN_REQUIRED_API")
        if auth_fn:
            return auth_fn(fn)(*args, **kwargs)
        if not session.get("usuario_id"):
            return jsonify({"erro": "Não autenticado", "status": 401}), 401
        request.usuario_ctx = _sessao_ctx()
        return fn(*args, **kwargs)

    return wrapper


def _so_cpf(cpf):
    return re.sub(r"\D", "", cpf or "")


def _vagas_antecipado_restantes(cur):
    """Vagas restantes da Compra Antecipada (limite 100).

    Retorna None quando a tabela de assinaturas não existe (sql/04
    pendente) — o site mostra o limite cheio sem contador, nunca um
    número inventado.
    """
    if not _tabela_existe(cur, "assinaturas"):
        return None
    cur.execute(
        """
        SELECT COUNT(*) AS n FROM public.assinaturas
        WHERE plano_codigo = %s AND status <> 'CANCELADA'
        """,
        (PLANO_ANTECIPADO_CODIGO,),
    )
    usados = int(cur.fetchone()["n"] or 0)
    return max(0, PLANO_ANTECIPADO_VAGAS - usados)


def _criar_assinatura(cur, empresa_id, plano_codigo=PLANO_CODIGO):
    """Cria a assinatura da empresa no plano pedido.

    EDRAS360: TRIAL de 180 dias grátis; depois R$ 9,90/mês.
    ANTECIPADO: AGUARDANDO_PAGAMENTO (R$ 30,00 via Pix, 7 dias de
    tolerância para pagar); ao confirmar o pagamento, 12 meses isento.
    Retorna (assinatura_dict, None) ou (None, motivo). Sem a migração
    sql/04 a assinatura fica pendente — a conta funciona, mas sem
    registro de plano (o motivo volta na resposta).
    """
    if plano_codigo not in (PLANO_CODIGO, PLANO_ANTECIPADO_CODIGO):
        return None, f"Plano inválido: {plano_codigo}."
    if not _tabela_existe(cur, "assinaturas"):
        return None, "Migração pendente: rode sql/04-plano-assinatura-pix.sql no Supabase."
    if plano_codigo == PLANO_ANTECIPADO_CODIGO:
        restantes = _vagas_antecipado_restantes(cur)
        if restantes is not None and restantes <= 0:
            return None, (
                "Vagas da Compra Antecipada esgotadas (limite de 100 "
                "assinantes). Escolha o plano mensal com 6 meses grátis."
            )
        trial_ate = datetime.now(timezone.utc) + timedelta(
            days=PLANO_ANTECIPADO_GRACA_DIAS
        )
        # ANTECIPADO: pix_automatico_status='AGUARDANDO_PAGAMENTO'. A
        # isenção ('ISENTO') SÓ é concedida quando o webhook confirmar o
        # pagamento aprovado — conceder na criação liberaria os 12
        # meses antes do pagamento. Antes dessa correção o valor aqui
        # era 'ISENTO'.
        cur.execute(
            """
            INSERT INTO public.assinaturas
                (empresa_id, plano_codigo, status, trial_ate, valor_mensal,
                 pagamento_unico_valor, pix_automatico_status)
            VALUES (%s, %s, 'AGUARDANDO_PAGAMENTO', %s, 0, %s, 'AGUARDANDO_PAGAMENTO')
            RETURNING id::text AS id, trial_ate
            """,
            (str(empresa_id), PLANO_ANTECIPADO_CODIGO, trial_ate,
             PLANO_ANTECIPADO_VALOR),
        )
        row = cur.fetchone()
        return {
            "id": row["id"] if row else None,
            "plano": PLANO_ANTECIPADO_CODIGO,
            "status": "AGUARDANDO_PAGAMENTO",
            "trial_ate": row["trial_ate"].isoformat() if row and row["trial_ate"] else None,
            "valor_mensal": 0,
            "valor_unico": PLANO_ANTECIPADO_VALOR,
            "meses_isento": PLANO_ANTECIPADO_MESES,
            "pagamento": {
                "valor": PLANO_ANTECIPADO_VALOR,
                "status": "AGUARDANDO_PAGAMENTO",
            },
        }, None

    trial_ate = datetime.now(timezone.utc) + timedelta(days=PLANO_TRIAL_DIAS)
    pix_status = status_pix_para_assinatura()
    cur.execute(
        """
        INSERT INTO public.assinaturas
            (empresa_id, plano_codigo, status, trial_ate, valor_mensal,
             pix_automatico_status)
        VALUES (%s, %s, 'TRIAL', %s, %s, %s)
        RETURNING id::text AS id, trial_ate
        """,
        (str(empresa_id), PLANO_CODIGO, trial_ate,
         PLANO_VALOR_MENSAL, pix_status),
    )
    row = cur.fetchone()
    return {
        "id": row["id"] if row else None,
        "plano": PLANO_CODIGO,
        "status": "TRIAL",
        "trial_ate": row["trial_ate"].isoformat() if row and row["trial_ate"] else None,
        "valor_mensal": PLANO_VALOR_MENSAL,
        "pix_automatico_status": pix_status,
    }, None



def _colunas_psp(cur):
    """Colunas de PSP que existem em public.assinaturas.

    sql/05 renomeou mp_preapproval_id -> psp_recorrencia_id e
    mp_payment_id -> psp_pagamento_id. Até a sql/05 rodar, o código usa
    as colunas antigas — nenhum dado é perdido. Retorna
    (col_recorrencia, col_pagamento), cada uma podendo ser None.
    """
    cols = _colunas(cur, "assinaturas")
    col_rec = (
        "psp_recorrencia_id"
        if "psp_recorrencia_id" in cols
        else ("mp_preapproval_id" if "mp_preapproval_id" in cols else None)
    )
    col_pag = (
        "psp_pagamento_id"
        if "psp_pagamento_id" in cols
        else ("mp_payment_id" if "mp_payment_id" in cols else None)
    )
    return col_rec, col_pag


DDL_PAGAMENTOS_ANTECIPADO = """
CREATE TABLE IF NOT EXISTS public.pagamentos_antecipado (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assinatura_id TEXT NOT NULL,
    empresa_id TEXT NOT NULL,
    payment_id TEXT NOT NULL UNIQUE,
    qr_code TEXT NULL,
    qr_code_base64 TEXT NULL,
    valor NUMERIC(10, 2) NOT NULL DEFAULT 30.00,
    status TEXT NOT NULL DEFAULT 'pending',
    motivo TEXT NULL,
    external_reference TEXT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    pago_em TIMESTAMPTZ NULL
);
CREATE INDEX IF NOT EXISTS idx_pagamentos_antecipado_assinatura
    ON public.pagamentos_antecipado (assinatura_id, criado_em DESC);
CREATE INDEX IF NOT EXISTS idx_pagamentos_antecipado_empresa
    ON public.pagamentos_antecipado (empresa_id);
"""


def _garantir_tabela_pagamentos(cur):
    """Cria a tabela na primeira chamada (idempotente). O arquivo
    sql/08-pagamentos-antecipado.sql tem o mesmo DDL para rodar manual."""
    cur.execute(DDL_PAGAMENTOS_ANTECIPADO)


def _registrar_pagamento_antecipado(cur, assinatura_id, empresa_id, cobranca, valor):
    """Persiste o Pix criado no PSP (QR + status) para a tela do Pix
    sobreviver ao reload. Upsert por payment_id: a retentativa com a
    mesma X-Idempotency-Key devolve o mesmo pagamento, e o registro é
    atualizado em vez de duplicado. Retorna a linha registrada."""
    _garantir_tabela_pagamentos(cur)
    cur.execute(
        """
        INSERT INTO public.pagamentos_antecipado
            (assinatura_id, empresa_id, payment_id, qr_code,
             qr_code_base64, valor, status, external_reference)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (payment_id) DO UPDATE SET
            qr_code = EXCLUDED.qr_code,
            qr_code_base64 = EXCLUDED.qr_code_base64,
            status = EXCLUDED.status,
            atualizado_em = now()
        RETURNING id::text AS id, payment_id, qr_code, qr_code_base64,
                  valor, status, criado_em
        """,
        (
            str(assinatura_id), str(empresa_id),
            str(cobranca.get("payment_id") or ""),
            cobranca.get("qr_code") or None,
            cobranca.get("qr_code_base64") or None,
            float(valor),
            str(cobranca.get("status") or "pending"),
            f"ANTECIPADO:{assinatura_id}",
        ),
    )
    return cur.fetchone()


def _ultimo_pagamento_antecipado(cur, assinatura_id):
    """Último Pix gerado para a assinatura (ou None)."""
    if not _tabela_existe(cur, "pagamentos_antecipado"):
        return None
    cur.execute(
        """
        SELECT id::text AS id, payment_id, qr_code, qr_code_base64,
               valor, status, motivo, criado_em, pago_em
        FROM public.pagamentos_antecipado
        WHERE assinatura_id = %s
        ORDER BY criado_em DESC, id DESC
        LIMIT 1
        """,
        (str(assinatura_id),),
    )
    row = cur.fetchone()
    if not row:
        return None
    return {
        "id": row["id"],
        "payment_id": row.get("payment_id"),
        "qr_code": row.get("qr_code"),
        "qr_code_base64": row.get("qr_code_base64"),
        "valor": float(row["valor"]) if row.get("valor") is not None else PLANO_ANTECIPADO_VALOR,
        "status": row.get("status"),
        "motivo": row.get("motivo"),
        "criado_em": row["criado_em"].isoformat() if row.get("criado_em") else None,
        "pago_em": row["pago_em"].isoformat() if row.get("pago_em") else None,
    }


def _buscar_assinatura_por_psp(cur, campo, valor):
    """Assinatura pelo id do PSP (campo "recorrencia" ou "pagamento")."""
    col_rec, col_pag = _colunas_psp(cur)
    coluna = col_rec if campo == "recorrencia" else col_pag
    if not coluna:
        return None
    cur.execute(
        f"SELECT id::text AS id, status FROM public.assinaturas "
        f"WHERE {coluna} = %s LIMIT 1",
        (str(valor),),
    )
    return cur.fetchone()


def _buscar_assinatura(cur, empresa_id):
    if not _tabela_existe(cur, "assinaturas"):
        return None
    col_rec, col_pag = _colunas_psp(cur)
    sel_rec = f"{col_rec} AS psp_recorrencia_id" if col_rec else "NULL AS psp_recorrencia_id"
    sel_pag = f"{col_pag} AS psp_pagamento_id" if col_pag else "NULL AS psp_pagamento_id"
    cur.execute(
        f"""
        SELECT id::text AS id, plano_codigo, status, trial_ate, pago_ate,
               valor_mensal, pagamento_unico_valor, pix_automatico_status,
               {sel_rec}, {sel_pag}
        FROM public.assinaturas
        WHERE empresa_id::text = %s
        ORDER BY atualizada_em DESC NULLS LAST, id DESC
        LIMIT 1
        """,
        (str(empresa_id),),
    )
    row = cur.fetchone()
    if not row:
        return None
    return {
        "id": row["id"],
        "plano": row.get("plano_codigo") or PLANO_CODIGO,
        "status": row.get("status"),
        "trial_ate": row["trial_ate"].isoformat() if row.get("trial_ate") else None,
        "pago_ate": row["pago_ate"].isoformat() if row.get("pago_ate") else None,
        "valor_mensal": float(row["valor_mensal"]) if row.get("valor_mensal") is not None else PLANO_VALOR_MENSAL,
        "valor_unico": float(row["pagamento_unico_valor"]) if row.get("pagamento_unico_valor") is not None else None,
        "pix_automatico_status": row.get("pix_automatico_status"),
        "psp_recorrencia_id": row.get("psp_recorrencia_id"),
        "psp_pagamento_id": row.get("psp_pagamento_id"),
    }


@saas_bp.route("/api/saas/planos", methods=["GET"])
def listar_planos():
    planos = {k: dict(v) for k, v in CATALOGO_PLANOS.items()}
    # Contador real de vagas da Compra Antecipada (nunca inventado: sem
    # a tabela, o contador volta nulo e o site mostra só o limite).
    try:
        with get_db() as conn, conn.cursor() as cur:
            planos["ANTECIPADO"]["vagas_restantes"] = _vagas_antecipado_restantes(cur)
    except Exception:
        planos["ANTECIPADO"]["vagas_restantes"] = None
    return jsonify({"planos": planos}), 200


@saas_bp.route("/api/saas/registro", methods=["POST", "OPTIONS"])
def registrar_empresa():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    try:
        data = corpo_json(request)
        nome_usuario = texto(data, "nome_usuario", max_len=120, rotulo="nome") \
            or texto(data, "nome", max_len=120, rotulo="nome")
        nome_empresa = texto(data, "nome_empresa", max_len=160, rotulo="empresa") \
            or texto(data, "empresa", max_len=160, rotulo="empresa")
        cnpj = texto(data, "cnpj", max_len=30, rotulo="CNPJ") or None
        documento = texto(data, "documento", max_len=30,
                          rotulo="documento") or None
        segmento = texto(data, "segmento", max_len=100, rotulo="segmento") or None
        email = email_valido(data)
        senha = senha_texto(data, "senha", rotulo="senha")
        plano_codigo = (texto(data, "plano", padrao=PLANO_CODIGO,
                              max_len=30, rotulo="plano") or PLANO_CODIGO).upper()
    except ErroValidacao as e:
        corpo, status = e.resposta()
        corpo["ok"] = False
        return jsonify(corpo), status
    if plano_codigo not in (PLANO_CODIGO, PLANO_ANTECIPADO_CODIGO):
        return jsonify({"ok": False, "erro": f"Plano inválido: {plano_codigo}.", "campo": "plano"}), 400
    pix = data.get("pix_automatico")
    if pix is not None and not isinstance(pix, dict):
        return jsonify({"ok": False, "erro": "O bloco pix_automatico deve ser um objeto válido.", "campo": "pix_automatico"}), 400
    pix = pix or {}
    try:
        pix_cpf = _so_cpf(texto(pix, "cpf", max_len=20, rotulo="CPF"))
    except ErroValidacao as e:
        corpo, status = e.resposta()
        corpo["ok"] = False
        return jsonify(corpo), status
    pix_consentimento = pix.get("consentimento") is True

    if len(nome_usuario) < 2:
        return jsonify({"ok": False, "erro": "Informe seu nome.", "campo": "nome"}), 400
    if len(nome_empresa) < 2:
        return jsonify({"ok": False, "erro": "Informe o nome da empresa.", "campo": "empresa"}), 400
    if cnpj and not cnpj_valido(cnpj):
        return jsonify({"ok": False, "erro": "Informe um CNPJ válido.", "campo": "cnpj"}), 400
    if not EMAIL_RE.match(email):
        return jsonify({"ok": False, "erro": "Informe um e-mail válido."}), 400
    if len(senha) < 8:
        return jsonify({"ok": False, "erro": "A senha deve ter no mínimo 8 caracteres."}), 400
    # CPF ou CNPJ válido é obrigatório no cadastro (dono, 17/12/2026):
    # aceita documento (CPF/CNPJ), cnpj ou o CPF do responsável.
    documento_digitos = re.sub(
        r"\D", "", documento or cnpj or pix_cpf or "")
    if not documento_valido(documento_digitos):
        return jsonify({
            "ok": False,
            "erro": "Informe um CPF ou CNPJ válido: o documento é "
                    "obrigatório para cadastrar. Nada foi gravado.",
            "erro_i18n": {
                "pt": "Informe um CPF ou CNPJ válido: o documento é "
                      "obrigatório para cadastrar. Nada foi gravado.",
                "en": "Enter a valid CPF or CNPJ: the document is "
                      "required to register. Nothing was saved.",
                "es": "Informe un CPF o CNPJ válido: el documento es "
                      "obligatorio para registrar. No se guardó nada.",
            },
            "erro_codigo": "documento-obrigatorio",
            "campo": "documento",
        }), 400
    if len(documento_digitos) == 14:
        cnpj = documento_digitos
    # Pix Automático: o campo de marcar saiu da tela por enquanto
    # (dono, 17/12/2026) — o cadastro NÃO exige mais a autorização
    # aqui e nenhum consentimento é inventado. A lógica interna de
    # cobrança/Mercado Pago e os registros existentes ficam intactos;
    # se o consentimento vier (API/ativação posterior), ele é
    # registrado como antes.

    try:
        with get_db() as conn, conn.cursor() as cur:
            # usuarios.email é global: lock + checagem negam o segundo
            # cadastro com o mesmo e-mail (nome+e-mail inclusive).
            cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",
                        (f"usuario-email:{email}",))
            cur.execute(
                "SELECT id FROM public.usuarios WHERE LOWER(TRIM(email)) = %s LIMIT 1",
                (email,),
            )
            if cur.fetchone():
                return jsonify({
                    "ok": False,
                    "erro": "Este e-mail já é cadastrado. Nada foi gravado.",
                    "erro_i18n": {
                        "pt": "Este e-mail já é cadastrado. Nada foi gravado.",
                        "en": "This email is already registered. Nothing was saved.",
                        "es": "Este correo ya está registrado. No se guardó nada.",
                    },
                    "erro_codigo": "cliente-duplicado",
                    "campo": "email",
                }), 409
            if cnpj and "cnpj" in _colunas(cur, "empresas"):
                cnpj_digitos = re.sub(r"\D", "", cnpj)
                cur.execute(
                    "SELECT pg_advisory_xact_lock(hashtext(%s))",
                    (f"cnpj:{cnpj_digitos}",),
                )
                cur.execute(
                    "SELECT id FROM public.empresas "
                    "WHERE regexp_replace(COALESCE(cnpj, ''), '\\D', '', 'g') = %s "
                    "LIMIT 1",
                    (cnpj_digitos,),
                )
                if cur.fetchone():
                    return jsonify({
                        "ok": False,
                        "erro": "Este CNPJ já é cadastrado. Nada foi gravado.",
                        "erro_i18n": {
                            "pt": "Este CNPJ já é cadastrado. Nada foi gravado.",
                            "en": "This CNPJ is already registered. Nothing was saved.",
                            "es": "Este CNPJ ya está registrado. No se guardó nada.",
                        },
                        "erro_codigo": "cliente-duplicado",
                        "campo": "documento",
                    }), 409

            if len(documento_digitos) == 11:
                # CPF do responsável: coluna própria criada na hora
                # (mesmo padrão das outras colunas sem migração manual).
                cur.execute(
                    "ALTER TABLE public.empresas ADD COLUMN IF NOT EXISTS "
                    "documento_responsavel TEXT")
                cur.execute(
                    "SELECT pg_advisory_xact_lock(hashtext(%s))",
                    (f"documento:{documento_digitos}",))
                cur.execute(
                    "SELECT id FROM public.empresas WHERE "
                    "regexp_replace(COALESCE(documento_responsavel, ''), "
                    "'\\D', '', 'g') = %s LIMIT 1",
                    (documento_digitos,))
                if cur.fetchone():
                    return jsonify({
                        "ok": False,
                        "erro": "Este CPF já é cadastrado. Nada foi gravado.",
                        "erro_i18n": {
                            "pt": "Este CPF já é cadastrado. Nada foi gravado.",
                            "en": "This CPF is already registered. Nothing was saved.",
                            "es": "Este CPF ya está registrado. No se guardó nada.",
                        },
                        "erro_codigo": "cliente-duplicado",
                        "campo": "documento",
                    }), 409
            empresa = _inserir(cur, "empresas", {
                "nome": nome_empresa,
                "razao_social": nome_empresa,
                "cnpj": cnpj,
                "documento_responsavel": (
                    documento_digitos if len(documento_digitos) == 11
                    else None),
                "setor_codigo": setor_codigo_do_segmento(segmento),
                "porte": "ME",
            })
            empresa_id = empresa["id"]

            usuario = _inserir(cur, "usuarios", {
                "empresa_id": empresa_id,
                "nome": nome_usuario,
                "email": email,
                "senha_hash": generate_password_hash(senha),
                "perfil": "ADMIN_CLIENTE",
                "role": "ADMIN_CLIENTE",
                "ativo": True,
            }, obrigatorias=("email", "senha_hash"))
            usuario_id = usuario["id"]

            assinatura, motivo_assinatura = _criar_assinatura(cur, empresa_id, plano_codigo)
            if assinatura is None:
                conn.rollback()
                return jsonify({"ok": False, "erro": motivo_assinatura}), 400

            pix_info = None
            pagamento = None
            if plano_codigo == PLANO_CODIGO:
                if pix_consentimento and cpf_valido(pix_cpf):
                    pix_info = registrar_autorizacao(
                        cur, empresa_id, usuario_id, pix_cpf,
                        origem="REGISTRO")
                else:
                    # Sem o campo de marcar (removido por enquanto):
                    # assinatura nasce com Pix pendente, sem
                    # consentimento inventado; ativa depois.
                    pix_info = {"psp_status": "PENDENTE",
                                "registrada": False}
            else:
                # Compra Antecipada: tenta gerar a cobrança Pix de R$ 30
                # na hora (só quando o PSP está configurado). Falha aqui
                # NÃO cancela o cadastro: o cliente paga depois, em
                # POST /api/saas/antecipado/pagar.
                pagamento = {
                    "valor": PLANO_ANTECIPADO_VALOR,
                    "status": "PENDENTE",
                    "motivo": "PSP não configurado — pague em /api/saas/antecipado/pagar após configurar o Mercado Pago.",
                }
                try:
                    cobranca = criar_pagamento_pix_unico(
                        empresa_id, email, valor=PLANO_ANTECIPADO_VALOR,
                        external_reference=f"ANTECIPADO:{assinatura['id']}",
                    )
                    col_rec, col_pag = _colunas_psp(cur)
                    if col_pag:
                        cur.execute(
                            f"""
                            UPDATE public.assinaturas
                            SET {col_pag} = %s, atualizada_em = now()
                            WHERE id::text = %s
                            """,
                            (cobranca["payment_id"], str(assinatura["id"])),
                        )
                    # Persiste o Pix gerado (QR + status): a tela do Pix
                    # sobrevive ao reload e o usuário que voltar vê o
                    # mesmo QR sem precisar gerar outro.
                    _registrar_pagamento_antecipado(
                        cur, assinatura["id"], empresa_id, cobranca,
                        PLANO_ANTECIPADO_VALOR,
                    )
                    pagamento = {
                        "valor": PLANO_ANTECIPADO_VALOR,
                        "status": "AGUARDANDO_PAGAMENTO",
                        "payment_id": cobranca["payment_id"],
                        "qr_code": cobranca["qr_code"],
                        "qr_code_base64": cobranca["qr_code_base64"],
                    }
                except RuntimeError as e:
                    pagamento["motivo"] = str(e)
            conn.commit()
    except Exception as e:
        return jsonify({"ok": False, "erro": str(e)}), 500

    session.permanent = True
    session["usuario_id"] = usuario_id
    session["empresa_id"] = empresa_id
    session["email"] = email
    session["role"] = "ADMIN_CLIENTE"

    resposta = {
        "ok": True,
        "empresa_id": empresa_id,
        "usuario_id": usuario_id,
        "plano": plano_codigo,
        "assinatura": assinatura,
        "redirect": "/entrar",
    }
    if pix_info is not None:
        resposta["pix_automatico"] = {
            "status": pix_info["psp_status"],
            "registrada": pix_info["registrada"],
        }
    if pagamento is not None:
        resposta["pagamento"] = pagamento
    if motivo_assinatura:
        resposta["migracao_pendente"] = motivo_assinatura
    return jsonify(resposta), 201


@saas_bp.route("/api/saas/login", methods=["POST", "OPTIONS"])
def login_saas():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    try:
        data = corpo_json(request)
        email = texto(data, "email", max_len=254, rotulo="e-mail").lower()
        senha = senha_texto(data, "senha", rotulo="senha")
    except ErroValidacao as e:
        corpo, status = e.resposta()
        corpo["ok"] = False
        return jsonify(corpo), status
    if not email or not senha:
        return jsonify({"ok": False, "erro": "Informe e-mail e senha."}), 400
    # Rate limit por IP/conta (mesmo limitador do /api/login): força
    # bruta trava com bloqueio temporário e mensagem limpa.
    from services.login_seguranca import (
        MENSAGEM_BLOQUEIO, MENSAGENS_BLOQUEIO, login_registrar_falha,
        login_registrar_sucesso, login_segundos_bloqueio, senha_confere)
    ip_cliente = request.remote_addr or "sem-ip"
    espera = login_segundos_bloqueio(ip_cliente, email)
    if espera:
        resp = jsonify({"ok": False, "erro": MENSAGEM_BLOQUEIO,
                        "mensagens": MENSAGENS_BLOQUEIO,
                        "retry_after": espera})
        resp.headers["Retry-After"] = str(espera)
        return resp, 429
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM public.usuarios WHERE LOWER(email) = %s LIMIT 1",
                (email,),
            )
            user_row = cur.fetchone()
    except Exception as e:
        # Detalhe só no log; ao usuário, mensagem genérica.
        current_app.logger.warning("login SaaS: falha ao consultar banco: %s", e)
        return jsonify({"ok": False, "erro": "Não foi possível validar o acesso. Tente novamente mais tarde."}), 503
    senha_hash = (user_row or {}).get("senha_hash") or ""
    ativo = (user_row or {}).get("ativo")
    # Hash fictício quando a conta não existe: mesmo tempo, mesmo erro.
    senha_ok = senha_confere(senha_hash, senha)
    if not user_row or ativo is False or not senha_hash or not senha_ok:
        login_registrar_falha(ip_cliente, email)
        return jsonify({"ok": False, "erro": "E-mail ou senha inválidos."}), 401
    login_registrar_sucesso(ip_cliente, email)

    # Sem role/perfil no banco o papel é CLIENTE — nunca ADMIN nem
    # ADMIN_CLIENTE (responsável da empresa só com papel gravado).
    role = user_row.get("role") or user_row.get("perfil") or "CLIENTE"
    # Login criado pelo ADM: troca obrigatória no primeiro acesso
    # (mesma regra do /api/login, flag no banco).
    troca_obrigatoria = bool(user_row.get("troca_senha_obrigatoria"))
    # Verificação em 2 etapas (mesma regra do /api/login): senha certa
    # de quem ativou NÃO cria sessão — desafio pendente pede o código.
    # Exigência vencida sem 2FA: sessão restrita à tela de ativação.
    try:
        from routes.routes_dois_fatores import decisao_apos_senha, \
            resposta_desafio
        decisao = decisao_apos_senha(user_row, email, role,
                                     troca_obrigatoria, "saas_login")
    except Exception as e:
        current_app.logger.warning(
            "Aviso ao conferir 2FA no login SaaS: %s" % e)
        return jsonify({"ok": False, "erro": "Não foi possível validar o acesso. Tente novamente mais tarde."}), 503
    if decisao["tipo"] == "desafio":
        session.clear()
        corpo = resposta_desafio(decisao)
        corpo["ok"] = False
        return jsonify(corpo), 200
    session.clear()
    session.permanent = True
    session["usuario_id"] = str(user_row.get("id"))
    session["empresa_id"] = str(user_row.get("empresa_id") or "")
    session["email"] = email
    session["role"] = role
    if troca_obrigatoria:
        session["troca_senha_obrigatoria"] = True
    if decisao["tipo"] == "pendente":
        session["dois_fatores_pendente"] = True
        return jsonify({
            "ok": True,
            "dois_fatores_pendente": True,
            "exigencia": decisao["exigencia"],
            "usuario": {
                "id": str(user_row.get("id")),
                "email": email,
                "empresa_id": str(user_row.get("empresa_id") or ""),
                "role": role,
                "perfil": role,
            },
            "redirect": "/seguranca",
            "troca_obrigatoria": troca_obrigatoria,
        }), 200
    resposta = {
        "ok": True,
        "troca_obrigatoria": troca_obrigatoria,
        "usuario": {
            "id": str(user_row.get("id")),
            "email": email,
            "empresa_id": str(user_row.get("empresa_id") or ""),
            "role": role,
            "perfil": role,
        },
        "redirect": "/entrar",
    }
    if decisao["tipo"] == "aviso":
        resposta["dois_fatores_aviso"] = decisao["exigencia"]
    return jsonify(resposta), 200


@saas_bp.route("/api/saas/logout", methods=["POST", "OPTIONS"])
def logout_saas():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    session.clear()
    return jsonify({"ok": True}), 200


@saas_bp.route("/api/saas/sessao", methods=["GET"])
def status_sessao():
    ctx = _sessao_ctx()
    if not ctx["usuario_id"]:
        return jsonify({"autenticado": False}), 200
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM public.usuarios WHERE id::text = %s LIMIT 1",
                (str(ctx["usuario_id"]),),
            )
            user_row = cur.fetchone()
            empresa = None
            if ctx["empresa_id"]:
                cur.execute(
                    "SELECT * FROM public.empresas WHERE id::text = %s LIMIT 1",
                    (str(ctx["empresa_id"]),),
                )
                emp = cur.fetchone()
                if emp:
                    empresa = {
                        "id": str(emp.get("id")),
                        "nome": emp.get("nome") or emp.get("razao_social"),
                        "cnpj": emp.get("cnpj"),
                    }
            assinatura = _buscar_assinatura(cur, ctx["empresa_id"]) if ctx["empresa_id"] else None
            nivel_confianca = None
            if ctx["empresa_id"]:
                try:
                    nivel_confianca = calcular_nivel_confianca(cur, ctx["empresa_id"])
                    # Selo = efetivo validado; calculado vai junto.
                    from services.confiabilidade_relatorio import (
                        nivel_efetivo_leve)
                    _leve = nivel_efetivo_leve(cur, ctx["empresa_id"])
                    nivel_confianca = {
                        **nivel_confianca,
                        "nivel_calculado": nivel_confianca.get("nivel"),
                        **_leve,
                    }
                except Exception:
                    nivel_confianca = None
    except Exception as e:
        current_app.logger.warning("sessao SaaS: falha ao consultar banco: %s", e)
        return jsonify({"autenticado": False, "erro": "Não foi possível validar o acesso. Tente novamente mais tarde."}), 503
    if not user_row:
        return jsonify({"autenticado": False}), 200
    role = (user_row.get("role") or user_row.get("perfil")
            or ctx["role"] or "CLIENTE")
    return jsonify({
        "autenticado": True,
        "usuario": {
            "id": str(user_row.get("id")),
            "nome": user_row.get("nome"),
            "email": user_row.get("email"),
            "perfil": role,
            "role": role,
        },
        "empresa_id": str(ctx["empresa_id"] or ""),
        "empresa": empresa,
        "assinatura": assinatura,
        # Compra Antecipada com o Pix ainda não confirmado: o painel
        # mostra a tela de pagamento em vez do app-shell.
        "pagamento_pendente": bool(
            assinatura
            and assinatura.get("plano") == PLANO_ANTECIPADO_CODIGO
            and assinatura.get("status") == "AGUARDANDO_PAGAMENTO"
        ),
        "nivel_confianca": nivel_confianca,
        "dois_fatores_pendente": bool(
            session.get("dois_fatores_pendente")),
    }), 200


@saas_bp.route("/api/saas/alterar-senha", methods=["POST", "OPTIONS"])
@_login_necessario
def alterar_senha():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    try:
        data = corpo_json(request)
        senha_atual = senha_texto(data, "senha_atual", rotulo="senha atual")
        senha_nova = senha_texto(data, "senha_nova", rotulo="nova senha")
    except ErroValidacao as e:
        corpo, status = e.resposta()
        corpo["ok"] = False
        return jsonify(corpo), status
    if len(senha_nova) < 8:
        return jsonify({"ok": False, "erro": "A nova senha deve ter no mínimo 8 caracteres."}), 400
    ctx = _sessao_ctx()
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT senha_hash FROM public.usuarios WHERE id::text = %s LIMIT 1",
                (str(ctx["usuario_id"]),),
            )
            row = cur.fetchone()
            senha_atual_ok = bool(row) and check_password_hash(row.get("senha_hash") or "", senha_atual)
            if not senha_atual_ok:
                # A senha temporária aprovada também vale como senha atual.
                # (Restaurado 2026-12-11: o e70da40 removeu este fallback e
                # a troca obrigatória da recuperação de senha parou de
                # funcionar — quem entra com a temporária não consegue
                # trocar a senha por esta rota.)
                try:
                    from routes.routes_recuperacao import senha_temporaria_confere
                    senha_atual_ok = senha_temporaria_confere(ctx["usuario_id"], senha_atual)
                except Exception:
                    senha_atual_ok = False
            if not row or not senha_atual_ok:
                return jsonify({"ok": False, "erro": "Senha atual incorreta."}), 401
            cur.execute(
                "ALTER TABLE public.usuarios ADD COLUMN IF NOT EXISTS "
                "troca_senha_obrigatoria BOOLEAN NOT NULL DEFAULT FALSE")
            cur.execute(
                "UPDATE public.usuarios SET senha_hash = %s, "
                "troca_senha_obrigatoria = FALSE WHERE id::text = %s",
                (generate_password_hash(senha_nova), str(ctx["usuario_id"])),
            )
            conn.commit()
    except Exception as e:
        return jsonify({"ok": False, "erro": str(e)}), 500
    # Troca feita pela rota normal com a senha temporária: o pedido sai de
    # APROVADO para USADO, para o login não exigir a troca de novo.
    # Conexão própria e best-effort — nunca afeta a troca já confirmada.
    try:
        from routes.routes_recuperacao import marcar_recuperacao_usada
        marcar_recuperacao_usada(ctx["usuario_id"])
    except Exception:
        pass
    limpar = current_app.config.get("LIMPAR_TROCA_SENHA_OBRIGATORIA")
    if limpar:
        limpar(ctx["usuario_id"])
    return jsonify({"ok": True, "mensagem": "Senha alterada com sucesso."}), 200


@saas_bp.route("/api/saas/pix-automatico/ativar", methods=["POST", "OPTIONS"])
@_login_necessario
def ativar_pix_automatico():
    """Cria a autorização recorrente no PSP e devolve o link de conclusão.

    O pagador conclui a autorização no init_point do Mercado Pago
    (escolhendo o Pix); a cobrança de R$ 9,90/mês só começa após os 6
    meses grátis. Usado quando a conta foi criada antes do PSP ser
    configurado (a autorização ficou como AGUARDANDO_PSP). Sem PSP
    configurado, retorna 503 explicando o que falta — nunca finge
    cobrança ativa.
    """
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    ctx = _sessao_ctx()
    try:
        with get_db() as conn, conn.cursor() as cur:
            assinatura = _buscar_assinatura(cur, ctx["empresa_id"])
            if not assinatura:
                return jsonify({
                    "ok": False,
                    "erro": "Assinatura não encontrada. Rode sql/04-plano-assinatura-pix.sql no Supabase.",
                }), 503
            trial_fim = None
            if assinatura.get("trial_ate"):
                try:
                    trial_fim = datetime.fromisoformat(assinatura["trial_ate"])
                except ValueError:
                    trial_fim = None
            preapproval = criar_preapproval(
                ctx["empresa_id"], ctx["email"], trial_fim=trial_fim
            )
            col_rec, _col_pag = _colunas_psp(cur)
            if col_rec:
                cur.execute(
                    f"""
                    UPDATE public.assinaturas
                    SET {col_rec} = %s, pix_automatico_status = 'AGUARDANDO_APROVACAO',
                        atualizada_em = now()
                    WHERE id::text = %s
                    """,
                    (preapproval["preapproval_id"], str(assinatura["id"])),
                )
            conn.commit()
    except RuntimeError as e:
        return jsonify({"ok": False, "erro": str(e)}), 503
    except Exception as e:
        return jsonify({"ok": False, "erro": str(e)}), 500
    return jsonify({
        "ok": True,
        "init_point": preapproval["init_point"],
        "preapproval_id": preapproval["preapproval_id"],
        "mensagem": (
            "Conclua a autorização do Pix Automático no link do Mercado Pago. "
            "A cobrança só começa após os 6 meses grátis, no plano a definir com a equipe."
        ),
    }), 200


@saas_bp.route("/api/saas/antecipado/pagamento", methods=["GET"])
@_login_necessario
def consultar_pagamento_antecipado():
    """Devolve o Pix da Compra Antecipada para a tela sobreviver ao reload.

    Sem pagamento gerado: status AGUARDANDO_PAGAMENTO e pode_tentar=true
    (o front mostra a tela de pagamento com o botão de retentativa). Com
    pagamento já aprovado: status ATIVA e a isenção ativa. Só a própria
    empresa (login obrigatório) vê o seu pagamento.
    """
    ctx = _sessao_ctx()
    try:
        with get_db() as conn, conn.cursor() as cur:
            assinatura = _buscar_assinatura(cur, ctx["empresa_id"])
            if not assinatura:
                return jsonify({
                    "ok": False,
                    "erro": "Assinatura não encontrada. Rode sql/04-plano-assinatura-pix.sql no Supabase.",
                }), 503
            if assinatura.get("plano") != PLANO_ANTECIPADO_CODIGO:
                return jsonify({
                    "ok": False,
                    "erro": "Esta empresa não está no plano Compra Antecipada.",
                }), 400
            if assinatura.get("status") == "ATIVA":
                return jsonify({
                    "ok": True,
                    "status": "ATIVA",
                    "pago_ate": assinatura.get("pago_ate"),
                    "pagamento": None,
                    "mensagem": "A Compra Antecipada já foi paga. 12 meses isentos ativos.",
                }), 200
            pagamento = _ultimo_pagamento_antecipado(cur, assinatura["id"])
            return jsonify({
                "ok": True,
                "status": "AGUARDANDO_PAGAMENTO",
                "valor": PLANO_ANTECIPADO_VALOR,
                "trial_ate": assinatura.get("trial_ate"),
                "pagamento": pagamento,
                "pode_tentar": True,
            }), 200
    except Exception as e:
        return jsonify({"ok": False, "erro": str(e)}), 500


@saas_bp.route("/api/saas/antecipado/pagar", methods=["POST", "OPTIONS"])
@_login_necessario
def pagar_antecipado():
    """Gera a cobrança Pix de R$ 30,00 da Compra Antecipada.

    Para quem se cadastrou no plano ANTECIPADO antes do PSP estar
    configurado (ou quando a cobrança do cadastro falhou). Devolve o QR
    Code Pix; a confirmação chega pelo webhook e ativa 12 meses isentos.
    """
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    ctx = _sessao_ctx()
    try:
        with get_db() as conn, conn.cursor() as cur:
            assinatura = _buscar_assinatura(cur, ctx["empresa_id"])
            if not assinatura:
                return jsonify({
                    "ok": False,
                    "erro": "Assinatura não encontrada. Rode sql/04-plano-assinatura-pix.sql no Supabase.",
                }), 503
            if assinatura.get("plano") != PLANO_ANTECIPADO_CODIGO:
                return jsonify({
                    "ok": False,
                    "erro": "Esta empresa não está no plano Compra Antecipada.",
                }), 400
            if assinatura.get("status") == "ATIVA":
                return jsonify({
                    "ok": False,
                    "erro": "A Compra Antecipada já foi paga. 12 meses isentos ativos.",
                }), 400
            # Pagamento já gerado: confere o status ao vivo antes de
            # criar outro. Aprovado -> ativa aqui mesmo (o webhook pode
            # ter falhado); pendente -> devolve o Pix guardado, sem
            # duplicar a cobrança; rejeitado/cancelado -> cria outro com
            # uma chave de idempotência nova (a antiga devolveria o
            # mesmo pagamento rejeitado).
            _garantir_tabela_pagamentos(cur)
            ultimo = _ultimo_pagamento_antecipado(cur, assinatura["id"])
            chave_nova = None
            if ultimo and ultimo.get("payment_id"):
                try:
                    ao_vivo = buscar_pagamento(ultimo["payment_id"])
                except RuntimeError:
                    ao_vivo = None
                if ao_vivo:
                    status_vivo = str(ao_vivo.get("status") or "").lower()
                    if status_vivo == "approved":
                        _ativar_antecipado(cur, assinatura["id"], ultimo["payment_id"])
                        cur.execute(
                            """
                            UPDATE public.pagamentos_antecipado
                            SET status = 'approved', pago_em = now(),
                                atualizado_em = now()
                            WHERE payment_id = %s
                            """,
                            (ultimo["payment_id"],),
                        )
                        conn.commit()
                        return jsonify({
                            "ok": True,
                            "valor": PLANO_ANTECIPADO_VALOR,
                            "status": "ATIVA",
                            "mensagem": "Pagamento confirmado. 12 meses isentos ativos.",
                        }), 200
                    if status_vivo in ("pending", "in_process") and (
                        ultimo.get("qr_code") or ultimo.get("qr_code_base64")
                    ):
                        return jsonify({
                            "ok": True,
                            "valor": PLANO_ANTECIPADO_VALOR,
                            "payment_id": ultimo["payment_id"],
                            "qr_code": ultimo.get("qr_code") or "",
                            "qr_code_base64": ultimo.get("qr_code_base64") or "",
                            "mensagem": "Use o QR Code gerado (o pagamento anterior ainda está pendente).",
                        }), 200
                    if status_vivo in ("rejected", "cancelled", "expired"):
                        chave_nova = (
                            f"edras-antecipado-{ctx['empresa_id']}-"
                            f"{ctx['email']}-tentativa-{ultimo['id']}"
                        )
            try:
                cobranca = criar_pagamento_pix_unico(
                    ctx["empresa_id"], ctx["email"],
                    valor=PLANO_ANTECIPADO_VALOR,
                    external_reference=f"ANTECIPADO:{assinatura['id']}",
                    idempotency_key=chave_nova,
                )
            except RuntimeError as e:
                return jsonify({"ok": False, "erro": str(e)}), 503
            _col_rec, col_pag = _colunas_psp(cur)
            if col_pag:
                cur.execute(
                    f"""
                    UPDATE public.assinaturas
                    SET {col_pag} = %s, atualizada_em = now()
                    WHERE id::text = %s
                    """,
                    (cobranca["payment_id"], str(assinatura["id"])),
                )
            _registrar_pagamento_antecipado(
                cur, assinatura["id"], ctx["empresa_id"], cobranca,
                PLANO_ANTECIPADO_VALOR,
            )
            conn.commit()
    except Exception as e:
        return jsonify({"ok": False, "erro": str(e)}), 500
    return jsonify({
        "ok": True,
        "valor": PLANO_ANTECIPADO_VALOR,
        "payment_id": cobranca["payment_id"],
        "qr_code": cobranca["qr_code"],
        "qr_code_base64": cobranca["qr_code_base64"],
        "mensagem": (
            "Pague via Pix (QR Code ou copia e cola). Após a "
            "confirmação, os 12 meses isentos são ativados."
        ),
    }), 200


@saas_bp.route("/api/saas/assinatura/criar", methods=["POST", "OPTIONS"])
@_login_necessario
def criar_assinatura_adm():
    """Cria a assinatura de uma empresa (ADM — reparo).

    Usado quando a conta foi criada antes da migração sql/04 (a conta
    existe, mas sem registro de plano/trial). Não cria assinatura se já
    houver uma ativa/em trial/aguardando pagamento.
    """
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    ctx = _sessao_ctx()
    if (ctx.get("role") or "").upper() not in ROLES_ADM:
        return jsonify({"ok": False, "erro": "Acesso restrito ao administrador."}), 403
    try:
        data = corpo_json(request)
        empresa_bruta = data.get("empresa_id")
        if empresa_bruta is None or (isinstance(empresa_bruta, str) and not empresa_bruta.strip()):
            empresa_id = str(ctx.get("empresa_id") or "").strip()
        elif isinstance(empresa_bruta, bool) or not isinstance(empresa_bruta, (int, str)):
            raise ErroValidacao("empresa_id", "O campo empresa deve ser texto ou número.")
        else:
            empresa_id = str(empresa_bruta).strip()
        plano_codigo = (texto(data, "plano", padrao=PLANO_CODIGO,
                              max_len=30, rotulo="plano") or PLANO_CODIGO).upper()
    except ErroValidacao as e:
        corpo, status = e.resposta()
        corpo["ok"] = False
        return jsonify(corpo), status
    if plano_codigo not in (PLANO_CODIGO, PLANO_ANTECIPADO_CODIGO):
        return jsonify({"ok": False, "erro": f"Plano inválido: {plano_codigo}.", "campo": "plano"}), 400
    if not empresa_id:
        return jsonify({"ok": False, "erro": "Informe a empresa.", "campo": "empresa_id"}), 400
    try:
        with get_db() as conn, conn.cursor() as cur:
            existente = _buscar_assinatura(cur, empresa_id)
            if existente and existente.get("status") in (
                "TRIAL", "ATIVA", "AGUARDANDO_PAGAMENTO",
            ):
                return jsonify({
                    "ok": False,
                    "erro": "Esta empresa já tem uma assinatura vigente.",
                    "assinatura": existente,
                }), 409
            assinatura, motivo = _criar_assinatura(cur, empresa_id, plano_codigo)
            if assinatura is None:
                return jsonify({"ok": False, "erro": motivo}), 400
            conn.commit()
    except Exception as e:
        return jsonify({"ok": False, "erro": str(e)}), 500
    return jsonify({"ok": True, "assinatura": assinatura}), 201


# ============================================================================
# WEBHOOK DE PAGAMENTO (Mercado Pago — assinaturas recorrentes / Pix)
#
# A assinatura HMAC é verificada com PAGAMENTO_WEBHOOK_SECRET; sem o
# segredo configurado, NADA é processado (503) — aceitar notificação sem
# verificar seria ativar assinatura com um POST forjado.
#
# Registrar no painel do Mercado Pago (Webhooks):
# https://sistemaedras.onrender.com/api/saas/mercadopago/webhook
# ============================================================================

def _ativar_antecipado(cur, assinatura_id, txid):
    """Ativa os 12 meses isentos da Compra Antecipada (R$ 30 pagos)."""
    agora = datetime.now(timezone.utc)
    try:
        pago_ate = agora.replace(year=agora.year + 1)
    except ValueError:
        pago_ate = agora + timedelta(days=365)
    _col_rec, col_pag = _colunas_psp(cur)
    set_pag = f", {col_pag} = %s" if col_pag else ""
    params = [pago_ate]
    if col_pag:
        params.append(txid)
    params.append(str(assinatura_id))
    cur.execute(
        f"""
        UPDATE public.assinaturas
        SET status = 'ATIVA', pago_ate = %s,
            pix_automatico_status = 'ISENTO'
            {set_pag}, atualizada_em = now()
        WHERE id::text = %s AND status = 'AGUARDANDO_PAGAMENTO'
        """,
        params,
    )


# DESTAQUE SERVERLESS (na prática): webhook sob demanda — só executa
# quando o Mercado Pago notifica; a requisição acorda o serviço no
# Render e o evento é processado na hora. Não é FaaS formal (sem
# AWS Lambda); ver docs/ARQUITETURA.md, seção Serverless.
@saas_bp.route("/api/saas/mercadopago/webhook", methods=["POST"])
def mercadopago_webhook():
    """Webhook do Mercado Pago (assinaturas recorrentes / Pix Automático).

    A assinatura HMAC é verificada com PAGAMENTO_WEBHOOK_SECRET; sem o
    segredo configurado, NADA é processado (503) — aceitar notificação
    sem verificar seria ativar assinatura com um POST forjado.
    """
    try:
        assinatura_ok = verificar_assinatura_webhook(request)
    except RuntimeError as e:
        return jsonify({"erro": str(e)}), 503
    if not assinatura_ok:
        return jsonify({"erro": "Assinatura do webhook inválida."}), 401

    payload = request.get_json(silent=True) or {}
    tipo = (payload.get("type") or "").lower()
    dados = payload.get("data") or {}
    data_id = str(dados.get("id") or "")

    try:
        with get_db() as conn, conn.cursor() as cur:
            if not _tabela_existe(cur, "assinaturas"):
                return jsonify({
                    "erro": "Migração pendente: rode sql/04-plano-assinatura-pix.sql no Supabase.",
                }), 503
            if tipo == "preapproval" and data_id:
                row = _buscar_assinatura_por_psp(cur, "recorrencia", data_id)
                if row:
                    # O corpo do webhook traz só o id; o status vem da
                    # consulta à preapproval (quando há credencial).
                    status_mp = str(dados.get("status") or payload.get("status") or "").lower()
                    if not status_mp:
                        try:
                            preapproval = buscar_preapproval(data_id)
                            if preapproval:
                                status_mp = str(preapproval.get("status") or "").lower()
                        except RuntimeError:
                            status_mp = ""
                    novo_status = None
                    novo_pix = None
                    if status_mp in ("approved", "authorized"):
                        novo_status, novo_pix = "ATIVA", "ATIVA"
                    elif status_mp in ("cancelled", "paused"):
                        novo_status, novo_pix = "CANCELADA", "CANCELADA"
                    if novo_status:
                        cur.execute(
                            """
                            UPDATE public.assinaturas
                            SET status = %s, pix_automatico_status = %s,
                                atualizada_em = now()
                            WHERE id::text = %s
                            """,
                            (novo_status, novo_pix, row["id"]),
                        )
                        conn.commit()
            elif tipo == "payment" and data_id:
                # Pagamento único da Compra Antecipada (R$ 30,00 via Pix).
                # O corpo do webhook não traz a referência: resolve o
                # pagamento no Mercado Pago (precisa do token).
                try:
                    pagamento = buscar_pagamento(data_id)
                except RuntimeError:
                    pagamento = None
                if pagamento and str(pagamento.get("status") or "").lower() == "approved":
                    ref = str(pagamento.get("external_reference") or "")
                    assinatura_id = None
                    if ref.startswith("ANTECIPADO:"):
                        assinatura_id = ref.split(":", 1)[1]
                    elif ref:
                        # Referência legada: id da empresa.
                        cur.execute(
                            "SELECT id::text AS id FROM public.assinaturas "
                            "WHERE empresa_id::text = %s AND plano_codigo = %s "
                            "AND status = 'AGUARDANDO_PAGAMENTO' LIMIT 1",
                            (ref, PLANO_ANTECIPADO_CODIGO),
                        )
                        row_emp = cur.fetchone()
                        if row_emp:
                            assinatura_id = row_emp["id"]
                    if assinatura_id:
                        _ativar_antecipado(cur, assinatura_id, data_id)
                        # Marca o Pix como aprovado na tabela de
                        # pagamentos (a tela de pagamento passa a mostrar
                        # a isenção ativa em vez do QR).
                        _garantir_tabela_pagamentos(cur)
                        cur.execute(
                            """
                            UPDATE public.pagamentos_antecipado
                            SET status = 'approved', pago_em = now(),
                                atualizado_em = now()
                            WHERE payment_id = %s
                            """,
                            (str(data_id),),
                        )
                        conn.commit()
            # Outros tipos de notificação: só confirmamos o recebimento.
    except Exception as e:
        return jsonify({"erro": str(e)}), 500
    return jsonify({"received": True}), 200
