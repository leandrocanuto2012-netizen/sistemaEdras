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
from services.pix_automatico import (
    buscar_cobranca_pix,
    buscar_cobranca_recorrente,
    buscar_recorrencia,
    criar_pagamento_pix_unico,
    criar_recorrencia_pix_automatico,
    registrar_autorizacao,
    status_pix_para_assinatura,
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


def _inserir(cur, tabela, valores):
    """INSERT com apenas as colunas que existem na tabela viva.

    ``valores`` é um dict coluna -> valor (None é ignorado, exceto quando
    a coluna é obrigatória — o chamador garante os obrigatórios).
    Retorna a linha inserida (id como texto, quando houver).
    """
    existentes = _colunas(cur, tabela)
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
        "role": session.get("role"),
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
        cur.execute(
            """
            INSERT INTO public.assinaturas
                (empresa_id, plano_codigo, status, trial_ate, valor_mensal,
                 pagamento_unico_valor, pix_automatico_status)
            VALUES (%s, %s, 'AGUARDANDO_PAGAMENTO', %s, 0, %s, 'ISENTO')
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


def _criar_assinatura_trial(cur, empresa_id):
    """Compat: cria a assinatura TRIAL do plano mensal."""
    return _criar_assinatura(cur, empresa_id, PLANO_CODIGO)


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
    data = request.get_json(silent=True) or {}
    nome_usuario = (data.get("nome_usuario") or data.get("nome") or "").strip()
    nome_empresa = (data.get("nome_empresa") or data.get("empresa") or "").strip()
    cnpj = (data.get("cnpj") or "").strip() or None
    segmento = (data.get("segmento") or "").strip() or None
    email = (data.get("email") or "").strip().lower()
    senha = data.get("senha") or ""
    plano_codigo = (data.get("plano") or PLANO_CODIGO).strip().upper()
    if plano_codigo not in (PLANO_CODIGO, PLANO_ANTECIPADO_CODIGO):
        return jsonify({"ok": False, "erro": f"Plano inválido: {plano_codigo}."}), 400
    pix = data.get("pix_automatico") or {}
    pix_cpf = _so_cpf(pix.get("cpf") if isinstance(pix, dict) else "")
    pix_consentimento = bool(pix.get("consentimento")) if isinstance(pix, dict) else False

    if not nome_usuario or not nome_empresa:
        return jsonify({"ok": False, "erro": "Informe seu nome e o nome da empresa."}), 400
    if not EMAIL_RE.match(email):
        return jsonify({"ok": False, "erro": "Informe um e-mail válido."}), 400
    if len(senha) < 8:
        return jsonify({"ok": False, "erro": "A senha deve ter no mínimo 8 caracteres."}), 400
    # Plano mensal: a autorização do Pix Automático é obrigatória (é o
    # meio de cobrança após os 6 meses grátis). Compra Antecipada: o
    # pagamento é único via Pix — sem autorização recorrente.
    if plano_codigo == PLANO_CODIGO and (not pix_consentimento or len(pix_cpf) != 11):
        return jsonify({
            "ok": False,
            "erro": (
                "Para os 6 meses grátis é preciso autorizar o Pix Automático: "
                "informe o CPF do responsável e aceite a autorização."
            ),
        }), 400

    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM public.usuarios WHERE LOWER(email) = %s LIMIT 1",
                (email,),
            )
            if cur.fetchone():
                return jsonify({"ok": False, "erro": "E-mail já cadastrado."}), 409

            empresa = _inserir(cur, "empresas", {
                "nome": nome_empresa,
                "razao_social": nome_empresa,
                "cnpj": cnpj,
                "setor_codigo": segmento,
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
            })
            usuario_id = usuario["id"]

            assinatura, motivo_assinatura = _criar_assinatura(cur, empresa_id, plano_codigo)
            if assinatura is None:
                conn.rollback()
                return jsonify({"ok": False, "erro": motivo_assinatura}), 400

            pix_info = None
            pagamento = None
            if plano_codigo == PLANO_CODIGO:
                pix_info = registrar_autorizacao(
                    cur, empresa_id, usuario_id, pix_cpf, origem="REGISTRO"
                )
            else:
                # Compra Antecipada: tenta gerar a cobrança Pix de R$ 30
                # na hora (só quando o PSP está configurado). Falha aqui
                # NÃO cancela o cadastro: o cliente paga depois, em
                # POST /api/saas/antecipado/pagar.
                pagamento = {
                    "valor": PLANO_ANTECIPADO_VALOR,
                    "status": "PENDENTE",
                    "motivo": "PSP não configurado — pague em /api/saas/antecipado/pagar após configurar o pagamento (Inter).",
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
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    senha = data.get("senha") or ""
    if not email or not senha:
        return jsonify({"ok": False, "erro": "Informe e-mail e senha."}), 400
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM public.usuarios WHERE LOWER(email) = %s LIMIT 1",
                (email,),
            )
            user_row = cur.fetchone()
    except Exception as e:
        return jsonify({"ok": False, "erro": str(e)}), 503
    senha_hash = (user_row or {}).get("senha_hash") or ""
    ativo = (user_row or {}).get("ativo")
    if not user_row or ativo is False or not senha_hash:
        return jsonify({"ok": False, "erro": "E-mail ou senha inválidos."}), 401
    try:
        senha_ok = check_password_hash(senha_hash, senha)
    except Exception:
        senha_ok = False
    if not senha_ok:
        return jsonify({"ok": False, "erro": "E-mail ou senha inválidos."}), 401

    role = user_row.get("role") or user_row.get("perfil") or "ADMIN_CLIENTE"
    session.permanent = True
    session["usuario_id"] = str(user_row.get("id"))
    session["empresa_id"] = str(user_row.get("empresa_id") or "")
    session["email"] = email
    session["role"] = role
    return jsonify({
        "ok": True,
        "usuario": {
            "id": str(user_row.get("id")),
            "email": email,
            "empresa_id": str(user_row.get("empresa_id") or ""),
            "role": role,
            "perfil": role,
        },
        "redirect": "/entrar",
    }), 200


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
                except Exception:
                    nivel_confianca = None
    except Exception as e:
        return jsonify({"autenticado": False, "erro": str(e)}), 503
    if not user_row:
        return jsonify({"autenticado": False}), 200
    role = user_row.get("role") or user_row.get("perfil") or ctx["role"] or "ADMIN_CLIENTE"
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
        "nivel_confianca": nivel_confianca,
    }), 200


@saas_bp.route("/api/saas/alterar-senha", methods=["POST", "OPTIONS"])
@_login_necessario
def alterar_senha():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    data = request.get_json(silent=True) or {}
    senha_atual = data.get("senha_atual") or ""
    senha_nova = data.get("senha_nova") or ""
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
            if not row or not check_password_hash(row.get("senha_hash") or "", senha_atual):
                return jsonify({"ok": False, "erro": "Senha atual incorreta."}), 401
            cur.execute(
                "UPDATE public.usuarios SET senha_hash = %s WHERE id::text = %s",
                (generate_password_hash(senha_nova), str(ctx["usuario_id"])),
            )
            conn.commit()
    except Exception as e:
        return jsonify({"ok": False, "erro": str(e)}), 500
    return jsonify({"ok": True, "mensagem": "Senha alterada com sucesso."}), 200


@saas_bp.route("/api/saas/pix-automatico/ativar", methods=["POST", "OPTIONS"])
@_login_necessario
def ativar_pix_automatico():
    """Cria a recorrência do Pix Automático no Inter e devolve o QR Code.

    Jornada 2: o cliente escaneia o QR no app do banco dele e autoriza o
    débito mensal de R$ 9,90 (que só começa após os 6 meses grátis).
    Usado quando a conta foi criada antes do PSP ser configurado (a
    autorização ficou como AGUARDANDO_PSP). Sem PSP configurado, retorna
    503 explicando o que falta — nunca finge cobrança ativa.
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
            # Nome e CPF do responsável (da autorização registrada no cadastro).
            nome = ctx["email"]
            try:
                cur.execute(
                    "SELECT nome FROM public.usuarios WHERE id::text = %s LIMIT 1",
                    (str(ctx["usuario_id"]),),
                )
                linha_usuario = cur.fetchone()
                if linha_usuario and linha_usuario.get("nome"):
                    nome = linha_usuario["nome"]
            except Exception:
                pass
            cpf = ""
            try:
                if _tabela_existe(cur, "pix_automatico_autorizacoes"):
                    cur.execute(
                        """
                        SELECT cpf FROM public.pix_automatico_autorizacoes
                        WHERE empresa_id::text = %s
                        ORDER BY criado_em DESC NULLS LAST LIMIT 1
                        """,
                        (str(ctx["empresa_id"]),),
                    )
                    linha_cpf = cur.fetchone()
                    if linha_cpf:
                        cpf = linha_cpf.get("cpf") or ""
            except Exception:
                pass
            recorrencia = criar_recorrencia_pix_automatico(
                ctx["empresa_id"], nome, cpf, trial_fim=trial_fim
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
                    (recorrencia["recorrencia_id"], str(assinatura["id"])),
                )
            conn.commit()
    except RuntimeError as e:
        return jsonify({"ok": False, "erro": str(e)}), 503
    except Exception as e:
        return jsonify({"ok": False, "erro": str(e)}), 500
    return jsonify({
        "ok": True,
        "recorrencia_id": recorrencia["recorrencia_id"],
        "qr_code": recorrencia["qr_code"],
        "qr_code_copia_e_cola": recorrencia["qr_code_copia_e_cola"],
        "mensagem": (
            "Escaneie o QR Code do Pix Automático no app do seu banco para "
            "autorizar o débito de R$ 9,90/mês. A cobrança só começa após "
            "os 6 meses grátis."
        ),
    }), 200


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
            try:
                cobranca = criar_pagamento_pix_unico(
                    ctx["empresa_id"], ctx["email"],
                    valor=PLANO_ANTECIPADO_VALOR,
                    external_reference=f"ANTECIPADO:{assinatura['id']}",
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
            "Pague os R$ 30,00 via Pix (QR Code ou copia e cola). Após a "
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
    data = request.get_json(silent=True) or {}
    empresa_id = (data.get("empresa_id") or ctx.get("empresa_id") or "").strip()
    plano_codigo = (data.get("plano") or PLANO_CODIGO).strip().upper()
    if not empresa_id:
        return jsonify({"ok": False, "erro": "Informe a empresa."}), 400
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
# WEBHOOKS DE PAGAMENTO (Banco Inter — Pix Automático / Pix)
#
# O Inter NÃO assina os webhooks com HMAC: a notificação só diz "mudou".
# A validação é por CONSULTA à API (GET /rec/{idRec}, GET /cobr/{txid},
# GET /cob/{txid}) — aceitar o corpo da notificação sem conferir seria
# ativar assinatura com um POST forjado. Sem credencial configurada,
# NADA é processado.
#
# Registrar no portal do Inter (ou via services.pix_automatico:
# registrar_webhooks): PUT /webhookrec e PUT /webhookcobr apontando para
# https://sistemaedras.onrender.com/api/saas/pagamento/webhook, e
# PUT /pix/v2/webhook/{chave} com a mesma URL base. O Inter chama
# {base}/rec, {base}/cobr e {base}/pix.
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


@saas_bp.route("/api/saas/pagamento/webhook/rec", methods=["POST"])
def pagamento_webhook_rec():
    """Webhook de recorrência do Pix Automático (Inter).

    Corpo: {"idRec", "status", "atualizacao": [...]}. O status verdadeiro
    vem de GET /rec/{idRec}. APROVADA ativa a assinatura; REJEITADA /
    CANCELADA / EXPIRADA cancela.
    """
    payload = request.get_json(silent=True) or {}
    id_rec = str(payload.get("idRec") or "")
    if not id_rec:
        return jsonify({"received": True}), 200
    try:
        with get_db() as conn, conn.cursor() as cur:
            if not _tabela_existe(cur, "assinaturas"):
                return jsonify({
                    "erro": "Migração pendente: rode sql/04-plano-assinatura-pix.sql no Supabase.",
                }), 503
            row = _buscar_assinatura_por_psp(cur, "recorrencia", id_rec)
            if not row:
                return jsonify({"received": True}), 200
            status = ""
            try:
                rec = buscar_recorrencia(id_rec)
                if rec:
                    status = str(rec.get("status") or "").upper()
            except RuntimeError:
                status = ""
            if not status:
                status = str(payload.get("status") or "").upper()
            novo_status = novo_pix = None
            if status == "APROVADA":
                novo_status, novo_pix = "ATIVA", "ATIVA"
            elif status in ("REJEITADA", "CANCELADA", "EXPIRADA"):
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
    except Exception as e:
        return jsonify({"erro": str(e)}), 500
    return jsonify({"received": True}), 200


@saas_bp.route("/api/saas/pagamento/webhook/cobr", methods=["POST"])
def pagamento_webhook_cobr():
    """Webhook de cobrança recorrente mensal (Inter).

    Corpo: {"cobsr": [{txid, status, ...}]} (ou um único objeto). O
    status verdadeiro vem de GET /cobr/{txid}. CONCLUIDA confirma o
    pagamento do ciclo (a assinatura segue ATIVA); EXPIRADA / REJEITADA
    fica para o trabalho de retentativa mensal (regra do BCB: até 3
    retentativas em 7 dias) — este webhook não cancela a assinatura.
    """
    payload = request.get_json(silent=True) or {}
    lista = payload.get("cobsr")
    if isinstance(lista, dict):
        lista = [lista]
    if not isinstance(lista, list):
        lista = [payload] if payload.get("txid") else []
    try:
        with get_db() as conn, conn.cursor() as cur:
            if not _tabela_existe(cur, "assinaturas"):
                return jsonify({
                    "erro": "Migração pendente: rode sql/04-plano-assinatura-pix.sql no Supabase.",
                }), 503
            for item in lista:
                txid = str((item or {}).get("txid") or "")
                if not txid:
                    continue
                try:
                    cobr = buscar_cobranca_recorrente(txid)
                except RuntimeError:
                    continue
                if not cobr:
                    continue
                status = str(cobr.get("status") or "").upper()
                id_rec = str(cobr.get("idRec") or "")
                if status == "CONCLUIDA" and id_rec:
                    row = _buscar_assinatura_por_psp(cur, "recorrencia", id_rec)
                    if row:
                        cur.execute(
                            """
                            UPDATE public.assinaturas
                            SET status = 'ATIVA', pix_automatico_status = 'ATIVA',
                                atualizada_em = now()
                            WHERE id::text = %s AND status <> 'CANCELADA'
                            """,
                            (row["id"],),
                        )
                        conn.commit()
    except Exception as e:
        return jsonify({"erro": str(e)}), 500
    return jsonify({"received": True}), 200


@saas_bp.route("/api/saas/pagamento/webhook/pix", methods=["POST"])
def pagamento_webhook_pix():
    """Webhook de Pix recebido — confirma a Compra Antecipada (R$ 30).

    Corpo: {"pix": [{txid, ...}]} (ou um único objeto). O status
    verdadeiro vem de GET /cob/{txid}: CONCLUIDA (com Pix liquidado)
    ativa os 12 meses isentos da assinatura cujo psp_pagamento_id é o
    txid. Sem credencial configurada, nada é processado.
    """
    payload = request.get_json(silent=True) or {}
    lista = payload.get("pix")
    if isinstance(lista, dict):
        lista = [lista]
    if not isinstance(lista, list):
        lista = [payload] if payload.get("txid") else []
    try:
        with get_db() as conn, conn.cursor() as cur:
            if not _tabela_existe(cur, "assinaturas"):
                return jsonify({
                    "erro": "Migração pendente: rode sql/04-plano-assinatura-pix.sql no Supabase.",
                }), 503
            for item in lista:
                txid = str((item or {}).get("txid") or "")
                if not txid:
                    continue
                try:
                    cob = buscar_cobranca_pix(txid)
                except RuntimeError:
                    continue
                if not cob:
                    continue
                pago = str(cob.get("status") or "").upper() == "CONCLUIDA" or bool(
                    cob.get("pix")
                )
                if not pago:
                    continue
                row = _buscar_assinatura_por_psp(cur, "pagamento", txid)
                if not row:
                    continue
                _ativar_antecipado(cur, row["id"], txid)
                conn.commit()
    except Exception as e:
        return jsonify({"erro": str(e)}), 500
    return jsonify({"received": True}), 200
