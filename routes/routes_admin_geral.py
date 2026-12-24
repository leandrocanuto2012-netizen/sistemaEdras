"""Blueprint EDRAS 360° — Administrador Geral / Ecossistema LcA Dash AI.

Visão única do administrador sobre os dois sistemas, em
GET /api/admin/ecossistema (só ADMIN/SUPERADMIN/CONSULTOR, pelo mesmo
admin_required_api do app; sem login 401, cliente/usuário comum 403):

  - empresas/clientes cadastrados no EDRAS 360° (total + lista);
  - leads do site/WhatsApp (total e por status);
  - diagnósticos gerados: total registrado e últimos (empresa, data e
    score) — ver registro mínimo abaixo;
  - estado da ponte LcA-ERP por empresa vinculada (ligado/desligado
    confirmado servidor a servidor com o segredo da ponte, fail-closed,
    reaproveitando consultar_estado_erp do selo; sem vínculo =
    "sem_vinculo", sem chamar o ERP);
  - visitas públicas agregadas, reaproveitando o contador/card
    existentes (routes_visitas.agregar; o card detalhado continua).

Autorização (LGPD): nenhum dado de empresa do ERP entra sem opt-in
ativo. O score de diagnóstico da ponte só é exposto enquanto o estado
confirmado pelo ERP for "ligado"; revogou/desligou, o último score da
ponte some da visão (não fica número velho). Diagnóstico interno do
EDRAS 360° (recalcular, dados do próprio cadastro) é identificado pela
fonte e segue visível ao admin, como já acontece na carteira-360.

Registro mínimo de diagnósticos gerados (sem SQL novo): os diagnósticos
continuam montados na hora e o payload/resumo NUNCA é gravado. Para o
Administrador Geral enxergar total/últimos, guarda-se só o metadado
mínimo {data/hora, fonte, código da empresa, nome da empresa, score}
na tabela chave-valor existente `configuracoes_sistema` (chave
`diagnosticos_gerados_v1`, cap de 500, lock transacional como o
contador de visitas). Score ausente/inválido vira null ("sem dados"),
nunca número inventado. Registrar é best-effort: falha no registro
nunca derruba a geração do diagnóstico.
"""

import hashlib
import json
import math
import re
import unicodedata
from datetime import datetime, timezone
from functools import wraps

from flask import Blueprint, current_app, jsonify, request
from werkzeug.security import check_password_hash

admin_geral_bp = Blueprint("admin_geral", __name__)

CHAVE_DIAGNOSTICOS = "diagnosticos_gerados_v1"
CAP_DIAGNOSTICOS = 500
LIMITE_EMPRESAS = 100
LIMITE_ULTIMOS_DIAGNOSTICOS = 10
STATUS_LEAD = ("NOVO", "CONTATADO", "CONVERTIDO", "DESCARTADO")


def admin_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_fn = current_app.config.get("ADMIN_REQUIRED_API")
        if auth_fn:
            return auth_fn(fn)(*args, **kwargs)
        # Sem o padrão de auth do app, não libera (fail-closed).
        return jsonify({"erro": "Não autenticado", "status": 401}), 401
    return wrapper


# ============================================================================
# Registro mínimo de diagnósticos gerados (metadado, sem payload)
# ============================================================================

def _score_valido(valor):
    """Score 0–100 de verdade ou None. Bool/string/fora da faixa = None
    (sem dados), nunca convertido nem truncado em silêncio."""
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    numero = float(valor)
    if not math.isfinite(numero) or numero < 0 or numero > 100:
        return None
    return round(numero, 1)


def montar_registro_diagnostico(fonte, score, erp_empresa_id=None,
                                empresa_id=None, empresa_nome=None,
                                agora=None, numero_relatorio=None,
                                nivel_confianca=None):
    """Metadado mínimo de um diagnóstico gerado (função pura)."""
    agora = agora or datetime.now(timezone.utc)
    nome = str(empresa_nome).strip()[:160] if empresa_nome else None
    return {
        "em": agora.astimezone(timezone.utc).isoformat(),
        "fonte": fonte if fonte in ("ponte_erp", "edras_360") else "edras_360",
        "erp_empresa_id": (int(erp_empresa_id)
                           if isinstance(erp_empresa_id, int)
                           and not isinstance(erp_empresa_id, bool)
                           and erp_empresa_id > 0 else None),
        "empresa_id": str(empresa_id) if empresa_id else None,
        "empresa_nome": nome or None,
        "score": _score_valido(score),
        # Numero do relatorio e nivel de confianca do cabecalho:
        # metadado de conferencia, sem resumo da empresa.
        "numero_relatorio": (
            str(numero_relatorio).strip()[:40]
            if numero_relatorio
            and all(c.isalnum() or c in "-_" for c in str(numero_relatorio).strip())
            else None),
        "nivel_confianca": (
            nivel_confianca
            if nivel_confianca in ("BRONZE", "PRATA", "OURO") else None),
    }


def _ler_registros_diagnosticos(cur):
    cur.execute("SELECT valor FROM public.configuracoes_sistema "
                "WHERE chave = %s", (CHAVE_DIAGNOSTICOS,))
    row = cur.fetchone()
    if not row or not row.get("valor"):
        return []
    try:
        dados = json.loads(row["valor"])
    except (ValueError, TypeError):
        return []
    if not isinstance(dados, list):
        return []
    return [r for r in dados if isinstance(r, dict) and r.get("em")]


def registrar_diagnostico(get_db, registro):
    """Acrescenta o metadado com cap e lock. Best-effort: quem chama
    envolve em try/except — registrar nunca derruba o diagnóstico."""
    from routes.routes_visitas import DDL_CONFIGURACOES
    with get_db() as conn, conn.cursor() as cur:
        cur.execute(DDL_CONFIGURACOES)
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",
                    (CHAVE_DIAGNOSTICOS,))
        registros = _ler_registros_diagnosticos(cur)
        registros.append(registro)
        registros = registros[-CAP_DIAGNOSTICOS:]
        cur.execute(
            "INSERT INTO public.configuracoes_sistema "
            "(chave, valor, atualizado_em) VALUES (%s, %s, now()) "
            "ON CONFLICT (chave) DO UPDATE "
            "SET valor = EXCLUDED.valor, atualizado_em = now()",
            (CHAVE_DIAGNOSTICOS,
             json.dumps(registros, ensure_ascii=False)),
        )
        conn.commit()
    return len(registros)


# ============================================================================
# Montagem da visão (funções puras, testáveis sem banco)
# ============================================================================

def _diagnostico_exponivel(registro, estados_por_erp):
    """Score da ponte só com opt-in ativo confirmado agora. Diagnóstico
    interno do EDRAS (fonte edras_360) é do cadastro do próprio admin."""
    if registro.get("fonte") == "ponte_erp":
        estado = estados_por_erp.get(registro.get("erp_empresa_id")) or {}
        return estado.get("ligado") is True
    return True


def _resumo_diagnostico(registro, nomes_por_empresa):
    nome = registro.get("empresa_nome")
    if not nome and registro.get("empresa_id"):
        nome = nomes_por_empresa.get(str(registro["empresa_id"]))
    if not nome and registro.get("erp_empresa_id"):
        nome = f"Empresa {registro['erp_empresa_id']} (LcA-ERP)"
    return {
        "em": registro.get("em"),
        "empresa": nome,
        "empresa_id": registro.get("empresa_id"),
        "erp_empresa_id": registro.get("erp_empresa_id"),
        "fonte": registro.get("fonte"),
        "score": _score_valido(registro.get("score")),
    }


def montar_visao(empresas, clientes_total, leads_por_status,
                 diagnosticos, visitas, estados_por_erp,
                 vinculos, planos, disponivel, total_empresas=None,
                 limite=None, offset=0, espelhadas=None):
    """Monta o corpo da visão a partir de dados já lidos/confirmados.

    empresas: linhas dict (id, nome/razao_social, created_at?)
    vinculos: {empresa_id str: erp_empresa_id int}
    estados_por_erp: {erp_empresa_id int: estado do selo}
    planos: {empresa_id str: bloco plano}
    disponivel: {secao: bool} — tabela ausente não vira zero inventado
    sem marca: total vem 0 com disponivel=False.
    """
    nomes = {}
    lista = []
    ligadas = desligadas = sem_vinculo = 0
    # Último diagnóstico exponível por empresa (ponte só se ligado).
    # Mais recente primeiro; empate de data/hora vale a ordem de
    # registro (o último gravado é o mais novo).
    ordenados = [reg for _, reg in sorted(
        enumerate(diagnosticos),
        key=lambda par: (par[1].get("em") or "", par[0]), reverse=True)]
    for emp in empresas:
        emp_id = str(emp.get("id"))
        nome = emp.get("nome") or emp.get("razao_social") or None
        nomes[emp_id] = nome
        erp_id = vinculos.get(emp_id)
        if erp_id is None:
            estado = {"ligado": False, "motivo": "sem_vinculo",
                      "mensagem": "Sem vínculo com o LcA-ERP."}
            sem_vinculo += 1
        else:
            estado = dict(estados_por_erp.get(erp_id) or
                          {"ligado": False, "motivo": "estado_indisponivel",
                           "mensagem": "Estado da ponte não confirmado."})
            if estado.get("ligado"):
                ligadas += 1
            else:
                desligadas += 1
        ultimo = None
        for reg in ordenados:
            casa = (erp_id is not None
                    and reg.get("erp_empresa_id") == erp_id) or \
                   (reg.get("empresa_id")
                    and str(reg["empresa_id"]) == emp_id)
            if casa and _diagnostico_exponivel(reg, estados_por_erp):
                ultimo = _resumo_diagnostico(reg, nomes)
                break
        criada = (emp.get("created_at") or emp.get("criado_em")
                  or emp.get("criada_em"))
        if hasattr(criada, "isoformat"):
            if getattr(criada, "tzinfo", None) is None:
                # Sem fuso no banco = UTC (default utcnow); a tela
                # converte para America/Sao_Paulo.
                criada = criada.replace(tzinfo=timezone.utc)
            criada = criada.isoformat()
        lista.append({
            "id": emp_id,
            "nome": nome,
            "criada_em": criada,
            "cadastrada_em": criada,
            "erp_empresa_id": erp_id,
            "ponte": {
                "ligado": estado.get("ligado") is True,
                "motivo": estado.get("motivo"),
                "mensagem": estado.get("mensagem"),
            },
            "plano": planos.get(emp_id),
            "ultimo_diagnostico": ultimo,
        })

    normalizados = {}
    for status, total in leads_por_status.items():
        chave = str(status or "").strip().upper()
        normalizados[chave] = normalizados.get(chave, 0) + int(total or 0)
    leads_por_status = normalizados
    por_status = {s: int(leads_por_status.get(s) or 0)
                  for s in STATUS_LEAD}
    for status, total in leads_por_status.items():
        if status not in por_status:  # status fora do padrão não some
            por_status[str(status)] = int(total or 0)

    ultimos = [
        _resumo_diagnostico(reg, nomes)
        for reg in ordenados
        if _diagnostico_exponivel(reg, estados_por_erp)
    ][:LIMITE_ULTIMOS_DIAGNOSTICOS]

    # Espelhadas do ERP (verde ligado, sem cadastro/vinculo no
    # EDRAS) contam como ponte ligada e entram na lista, sem
    # duplicar vinculada. Mesma fonte do radar.
    espelhadas = list(espelhadas or [])
    for emp in espelhadas:
        erp_id = emp.get("erp_empresa_id")
        ultimo = None
        for reg in ordenados:
            if reg.get("erp_empresa_id") == erp_id and \
                    _diagnostico_exponivel(reg, estados_por_erp):
                ultimo = _resumo_diagnostico(reg, nomes)
                break
        lista.append({
            "id": f"erp-{erp_id}",
            "nome": emp.get("nome"),
            "criada_em": emp.get("autorizado_em"),
            "cadastrada_em": emp.get("autorizado_em"),
            "erp_empresa_id": erp_id,
            "espelhada_erp": True,
            "ponte": {"ligado": True, "motivo": "ligado",
                      "mensagem": "Espelhada do LcA-ERP · verde ligado"},
            "plano": None,
            "ultimo_diagnostico": ultimo,
        })
    ligadas += len(espelhadas)
    total_geral = (total_empresas if total_empresas is not None
                   else len(empresas)) + len(espelhadas)

    return {
        "ok": True,
        "gerado_em": datetime.now(timezone.utc).isoformat(),
        "resumo": {
            "empresas": total_geral,
            "empresas_cadastradas_edras": (
                total_empresas if total_empresas is not None
                else len(empresas)),
            "espelhadas_erp": len(espelhadas),
            "empresas_exibidas": len(lista),
            "clientes_consultoria": clientes_total,
            "leads": sum(por_status.values()),
            "diagnosticos_registrados": len(diagnosticos),
            "ponte_ligadas": ligadas,
            "ponte_desligadas": desligadas,
            "sem_vinculo": sem_vinculo,
            "visitas_hoje": (visitas or {}).get("hoje"),
            "visitas_30_dias": (visitas or {}).get("ultimos_30_dias"),
        },
        "empresas": {
            "disponivel": disponivel.get("empresas", False),
            "total": total_geral,
            "exibidas": len(lista),
            "limite": limite,
            "offset": offset,
            "tem_mais": bool(
                total_empresas is not None
                and offset + len(lista) < total_empresas),
            "clientes_consultoria_total": clientes_total,
            "lista": lista,
        },
        "leads": {
            "disponivel": disponivel.get("leads", False),
            "total": sum(por_status.values()),
            "por_status": por_status,
        },
        "diagnosticos": {
            "disponivel": disponivel.get("diagnosticos", False),
            "total_registrados": len(diagnosticos),
            "ultimos": ultimos,
            "observacao": (
                "Diagnósticos são gerados na hora; o registro guarda só "
                "data, empresa, fonte e score (sem o resumo da empresa). "
                "Score da ponte só aparece com a autorização (opt-in) "
                "ativa no LcA-ERP."),
        },
        "visitas": visitas,
    }


# ============================================================================
# Endpoint
# ============================================================================

def _tabela_existe(cur, tabela):
    cur.execute("SELECT to_regclass(%s) AS reg", (f"public.{tabela}",))
    row = cur.fetchone()
    return bool(row and row.get("reg"))


def _coluna_existe(cur, tabela, coluna):
    cur.execute(
        "SELECT 1 FROM information_schema.columns WHERE "
        "table_schema = 'public' AND table_name = %s "
        "AND column_name = %s LIMIT 1", (tabela, coluna))
    return cur.fetchone() is not None


@admin_geral_bp.route("/api/admin/ecossistema", methods=["GET", "OPTIONS"])
@admin_required_api
def admin_ecossistema():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    get_db = current_app.config.get("GET_DB")
    if not get_db:
        return jsonify({"erro": "Banco de dados indisponível."}), 503

    from routes.routes_ponte_erp import (
        _assinatura_cancelada, _estado, _plano_da_empresa,
        buscar_autorizadas_erp, consultar_estado_erp)
    from routes.routes_visitas import DDL_CONFIGURACOES, agregar
    from routes.routes_visitas import _ler_registros as ler_visitas

    try:
        limite = max(1, min(int(request.args.get("limite")
                                or LIMITE_EMPRESAS), 500))
    except (TypeError, ValueError):
        limite = LIMITE_EMPRESAS
    try:
        offset = max(0, int(request.args.get("offset") or 0))
    except (TypeError, ValueError):
        offset = 0
    empresas, clientes_total, total_empresas = [], 0, None
    leads_por_status, diagnosticos, visitas = {}, [], None
    vinculos, planos, canceladas = {}, {}, set()
    disponivel = {"empresas": False, "leads": False,
                  "diagnosticos": False}
    try:
        with get_db() as conn, conn.cursor() as cur:
            if _tabela_existe(cur, "empresas"):
                disponivel["empresas"] = True
                ordem = ("created_at DESC"
                         if _coluna_existe(cur, "empresas", "created_at")
                         else "id DESC")
                cur.execute("SELECT COUNT(*) AS total "
                            "FROM public.empresas")
                total_empresas = int(cur.fetchone()["total"])
                cur.execute(
                    f"SELECT * FROM public.empresas ORDER BY {ordem} "
                    "LIMIT %s OFFSET %s", (limite, offset))
                empresas = cur.fetchall()
            if _tabela_existe(cur, "clientes_consultoria"):
                cur.execute("SELECT COUNT(*) AS total "
                            "FROM public.clientes_consultoria")
                clientes_total = int(cur.fetchone()["total"])
            if _tabela_existe(cur, "leads_site"):
                disponivel["leads"] = True
                cur.execute(
                    "SELECT COALESCE(NULLIF(TRIM(status), ''), 'NOVO') "
                    "AS status, COUNT(*) AS total "
                    "FROM public.leads_site GROUP BY 1")
                leads_por_status = {
                    str(r["status"]).upper(): int(r["total"])
                    for r in cur.fetchall()}
            if _tabela_existe(cur, "ponte_erp_vinculos"):
                cur.execute("SELECT empresa_id, erp_empresa_id "
                            "FROM public.ponte_erp_vinculos")
                vinculos = {str(r["empresa_id"]): int(r["erp_empresa_id"])
                            for r in cur.fetchall()}
            for emp in empresas:
                emp_id = str(emp.get("id"))
                planos[emp_id] = _plano_da_empresa(cur, emp_id)
                if _assinatura_cancelada(cur, emp_id):
                    canceladas.add(emp_id)
            # Visitas + registro de diagnósticos: mesma tabela
            # chave-valor do contador (criada se ainda não existir).
            cur.execute(DDL_CONFIGURACOES)
            disponivel["diagnosticos"] = True
            diagnosticos = _ler_registros_diagnosticos(cur)
            visitas = agregar(ler_visitas(cur))
            conn.commit()
    except Exception as e:
        current_app.logger.warning(f"admin-geral ecossistema: {e}")
        return jsonify({
            "erro": "Não foi possível carregar a visão do ecossistema "
                    "agora."}), 503

    # Estado da ponte fora da transação: servidor a servidor, com o
    # segredo e cache de 30s do selo, fail-closed. Assinatura
    # cancelada desliga sem chamar o ERP (mesma regra do selo).
    estados = {}
    for emp in empresas:
        emp_id = str(emp.get("id"))
        erp_id = vinculos.get(emp_id)
        if erp_id is None or erp_id in estados:
            continue
        if emp_id in canceladas:
            estados[erp_id] = _estado(False, "assinatura_cancelada")
        else:
            estados[erp_id] = consultar_estado_erp(erp_id)
    # Códigos de diagnósticos da ponte sem empresa vinculada na lista
    # também só expõem score com opt-in ativo confirmado agora.
    recentes = sorted(diagnosticos, key=lambda r: r.get("em") or "",
                      reverse=True)[:50]
    for reg in recentes:
        erp_id = reg.get("erp_empresa_id")
        if (reg.get("fonte") == "ponte_erp" and erp_id
                and erp_id not in estados):
            estados[erp_id] = consultar_estado_erp(erp_id)

    try:
        autorizadas = buscar_autorizadas_erp() or []
    except Exception:
        autorizadas = []
    vinculadas_erp = set(vinculos.values())
    espelhadas = [e for e in autorizadas
                  if e.get("erp_empresa_id") not in vinculadas_erp]
    for emp in espelhadas:
        estados.setdefault(emp["erp_empresa_id"],
                           _estado(True, "ligado"))
    return jsonify(montar_visao(
        empresas, clientes_total, leads_por_status, diagnosticos,
        visitas, estados, vinculos, planos, disponivel,
        total_empresas=total_empresas, limite=limite,
        offset=offset, espelhadas=espelhadas)), 200


# ============================================================================
# Limpeza segura do EDRAS (só master/SUPERADMIN, com senha)
#
# Escopo confirmado por Leandro em 22/12/2026: manter Leandro/LcAdvisory,
# Maria Silva/Mercado Exemplo, Casa de Assados e Empresa Teste Ltda;
# apagar as demais empresas e os leads/clientes/diagnósticos/recuperações
# ligados ao que sair. A tela primeiro lê o inventário e devolve um hash;
# a execução só anda se o banco continuar exatamente igual ao inventário
# conferido, com a frase de confirmação e a senha do master. Antes de
# apagar, um snapshot do inventário (sem senha/documento/telefone) fica
# guardado em configuracoes_sistema. Tudo numa transação: ou limpa tudo
# e confere os mantidos, ou não apaga nada.
# ============================================================================

CONFIRMACAO_LIMPEZA = "LIMPAR EDRAS"
CHAVE_LIMPEZA_ULTIMA = "limpeza_edras_ultima_execucao_v1"
# Identidades mantidas: nome curto OU completo (normalizado, sem
# acento/caixa) e/ou e-mail conhecido do inventario conferido.
# Casamento e exato nesses aliases: "Leandro Albuquerque Portes
# Canuto" fica; homonimo/ambiguo (2 achadas) continua recusando.
IDENTIDADES_MANTIDAS = (
    {
        "rotulo": "leandro canuto",
        "nomes": {"leandro canuto",
                  "leandro albuquerque portes canuto"},
        "emails": {"leandro@lcadvisory.com.br",
                   "leandro.canuto@lcadvisory.com.br"},
    },
    {
        "rotulo": "maria silva",
        "nomes": {"maria silva"},
        "emails": {"maria.silva@mercadoexemplo.com.br"},
    },
)


def _norm_texto(valor):
    texto = unicodedata.normalize("NFKD", str(valor or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texto.lower()).split())


def _norm_email(valor):
    return str(valor or "").strip().lower()


def _identidade_mantida(nome, email=None):
    """Rotulo do mantido se nome (alias exato normalizado) ou e-mail
    conhecido bater; senao None. Nao afrouxa para nome parecido."""
    nome_norm = _norm_texto(nome)
    email_norm = _norm_email(email)
    for identidade in IDENTIDADES_MANTIDAS:
        if nome_norm in identidade["nomes"]:
            return identidade["rotulo"]
        if email_norm and email_norm in identidade["emails"]:
            return identidade["rotulo"]
    return None


def _id_str(valor):
    return "" if valor is None else str(valor)


def _nome_empresa(row):
    return str((row or {}).get("nome")
               or (row or {}).get("razao_social") or "").strip()


def _empresa_mantida(row):
    """Rótulo do mantido ou None. 'Empresa Teste Ltda' é exato na caixa:
    existe também 'Empresa Teste LTDA' no inventário e ela sai."""
    nome = _nome_empresa(row)
    norm = _norm_texto(nome)
    if norm == "lcadvisory":
        return "LcAdvisory"
    if norm == "mercado exemplo ltda":
        return "Mercado Exemplo Ltda"
    if norm == "casa de assados" or norm.startswith("casa de assados "):
        return "Casa de Assados"
    if nome == "Empresa Teste Ltda":
        return "Empresa Teste Ltda"
    return None


def _classificar_limpeza(empresas, clientes, leads, usuarios, ctx):
    """Separa manter/apagar. Levanta ValueError se algum mantido não
    existir ou estiver ambíguo — nesse caso nada pode ser apagado."""
    problemas = []
    manter_empresas, apagar_empresas = [], []
    por_rotulo = {}
    for emp in empresas:
        rotulo = _empresa_mantida(emp)
        if rotulo:
            manter_empresas.append(emp)
            por_rotulo.setdefault(rotulo, []).append(emp)
        else:
            apagar_empresas.append(emp)
    for rotulo in ("LcAdvisory", "Mercado Exemplo Ltda",
                   "Casa de Assados", "Empresa Teste Ltda"):
        achadas = por_rotulo.get(rotulo) or []
        if len(achadas) != 1:
            problemas.append(
                f"{rotulo}: encontradas {len(achadas)} empresa(s), "
                "esperada exatamente 1")

    def separar_pessoas(linhas, tipo):
        manter, apagar = [], []
        for identidade in IDENTIDADES_MANTIDAS:
            achadas = [r for r in linhas
                       if _identidade_mantida(r.get("nome"),
                                              r.get("email"))
                       == identidade["rotulo"]]
            if len(achadas) != 1:
                problemas.append(
                    f"{tipo} {identidade['rotulo']}: encontrados "
                    f"{len(achadas)}, esperado exatamente 1")
            manter.extend(achadas)
        ids_manter = {_id_str(r.get("id")) for r in manter}
        apagar = [r for r in linhas if _id_str(r.get("id")) not in ids_manter]
        return manter, apagar

    manter_clientes, apagar_clientes = separar_pessoas(clientes, "cliente")
    manter_leads, apagar_leads = separar_pessoas(leads, "lead")
    if problemas:
        raise ValueError("; ".join(problemas))

    ids_empresas_manter = {_id_str(e.get("id")) for e in manter_empresas}
    ids_empresas_apagar = {_id_str(e.get("id")) for e in apagar_empresas}
    emails_manter = {
        _norm_email(r.get("email"))
        for r in manter_clientes + manter_leads if _norm_email(r.get("email"))
    }
    if _norm_email((ctx or {}).get("email")):
        emails_manter.add(_norm_email(ctx.get("email")))
    ctx_id = _id_str((ctx or {}).get("usuario_id") or (ctx or {}).get("id"))
    manter_usuarios, apagar_usuarios, outros_usuarios = [], [], []
    for usr in usuarios:
        papel = str(usr.get("perfil") or usr.get("role") or "").upper()
        manter = (
            papel == "SUPERADMIN"
            or (ctx_id and _id_str(usr.get("id")) == ctx_id)
            or _id_str(usr.get("empresa_id")) in ids_empresas_manter
            or _identidade_mantida(usr.get("nome"), usr.get("email"))
            or _norm_email(usr.get("email")) in emails_manter
        )
        if manter:
            manter_usuarios.append(usr)
        elif _id_str(usr.get("empresa_id")) in ids_empresas_apagar:
            apagar_usuarios.append(usr)
        else:
            # Usuário órfão/sem empresa apagada não entra no escopo:
            # fica listado no inventário, não é apagado no escuro.
            outros_usuarios.append(usr)

    return {
        "empresas_manter": manter_empresas,
        "empresas_apagar": apagar_empresas,
        "clientes_manter": manter_clientes,
        "clientes_apagar": apagar_clientes,
        "leads_manter": manter_leads,
        "leads_apagar": apagar_leads,
        "usuarios_manter": manter_usuarios,
        "usuarios_apagar": apagar_usuarios,
        "usuarios_outros": outros_usuarios,
        "emails_manter": emails_manter,
        "empresa_por_rotulo": {
            rotulo: linhas[0] for rotulo, linhas in por_rotulo.items()
        },
    }


def _diagnostico_mantido(registro, classificacao):
    ids = {_id_str(e.get("id"))
           for e in classificacao["empresas_manter"]}
    if _id_str(registro.get("empresa_id")) in ids:
        return True
    nome = _norm_texto(registro.get("empresa_nome"))
    nomes = {_norm_texto(_nome_empresa(e))
             for e in classificacao["empresas_manter"]}
    return nome in nomes or _identidade_mantida(nome) is not None


def _recuperacao_mantida(row, classificacao):
    ids = {_id_str(u.get("id"))
           for u in classificacao["usuarios_manter"]}
    return (_id_str(row.get("usuario_id")) in ids
            or _norm_email(row.get("email"))
            in classificacao["emails_manter"])



def _ctx_limpeza():
    return getattr(request, "usuario_ctx", None) or {}


def _exigir_master_limpeza():
    ctx = _ctx_limpeza()
    if (ctx.get("role") or "").upper() != "SUPERADMIN":
        return None, (jsonify({
            "erro": "Limpeza do EDRAS é só do master (SUPERADMIN).",
            "erro_codigo": "somente-master"}), 403)
    return ctx, None


def _colunas_publicas(cur):
    cur.execute(
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema = 'public'")
    mapa = {}
    for row in cur.fetchall():
        mapa.setdefault(row["table_name"], set()).add(row["column_name"])
    return mapa


def _ler_linhas(cur, mapa, tabela, colunas, ordem="id"):
    if tabela not in mapa:
        return []
    expressoes = []
    for coluna in colunas:
        if coluna in mapa[tabela]:
            expressoes.append(f'"{coluna}"')
        else:
            expressoes.append(f'NULL AS "{coluna}"')
    ordem_sql = f' ORDER BY "{ordem}"' if ordem in mapa[tabela] else ""
    cur.execute(
        f'SELECT {", ".join(expressoes)} FROM public."{tabela}"{ordem_sql}')
    return cur.fetchall()


def _iso_limpeza(valor):
    if valor is None:
        return None
    return valor.isoformat() if hasattr(valor, "isoformat") else str(valor)


def _resumo_linha(row, campos):
    return {campo: (_iso_limpeza(row.get(campo))
                     if campo.endswith("_em") else row.get(campo))
            for campo in campos}


def _ids_relacionados(cur, mapa, tabela, coluna, valores):
    if tabela not in mapa or coluna not in mapa[tabela] or not valores:
        return set()
    cur.execute(
        f'SELECT id::text AS id FROM public."{tabela}" '
        f'WHERE "{coluna}"::text = ANY(%s)', (sorted(valores),))
    return {_id_str(r.get("id")) for r in cur.fetchall()}


def _conjuntos_limpeza(cur, mapa, classificacao):
    empresas_apagar = {_id_str(e.get("id"))
                        for e in classificacao["empresas_apagar"]}
    clientes_apagar = {_id_str(c.get("id"))
                        for c in classificacao["clientes_apagar"]}
    leads_apagar = {_id_str(l.get("id"))
                     for l in classificacao["leads_apagar"]}
    usuarios_apagar = {_id_str(u.get("id"))
                        for u in classificacao["usuarios_apagar"]}
    emails_apagar = {
        _norm_email(r.get("email"))
        for r in (classificacao["clientes_apagar"]
                  + classificacao["leads_apagar"]
                  + classificacao["usuarios_apagar"])
        if _norm_email(r.get("email"))
    } - classificacao["emails_manter"]
    return {
        "empresa_id": empresas_apagar,
        "cliente_id": clientes_apagar,
        "lead_id": leads_apagar,
        "usuario_id": usuarios_apagar,
        "assinatura_id": _ids_relacionados(
            cur, mapa, "assinaturas", "empresa_id", empresas_apagar),
        "parceiro_id": (
            _ids_relacionados(cur, mapa, "parceiros_edras",
                              "empresa_id", empresas_apagar)
            | _ids_relacionados(cur, mapa, "parceiros_edras",
                                "usuario_id", usuarios_apagar)),
        "carteira_id": _ids_relacionados(
            cur, mapa, "carteiras_clientes", "empresa_id", empresas_apagar),
        "planejamento_id": _ids_relacionados(
            cur, mapa, "planejamentos_fiscais", "cliente_id", clientes_apagar),
        "convertido_cliente_id": clientes_apagar,
        "emails_apagar": emails_apagar,
        "usuario_chave": usuarios_apagar | emails_apagar,
    }


_TABELAS_NUCLEO_LIMPEZA = {
    "empresas", "usuarios", "clientes_consultoria", "leads_site",
    "configuracoes_sistema",
}
_TABELAS_EMAIL_LIMPEZA = {
    "recuperacao_senha", "termo_adesao_aceites",
    "notificacao_preferencias",
}


def _condicoes_limpeza(tabela, colunas, conjuntos):
    """Condições OR de uma tabela ligada ao que sai. Tabelas de
    subcadastro do cliente só saem pelo cliente_id: o empresa_id delas
    é o escopo da consultoria e não pode derrubar dado do mantido."""
    condicoes, params = [], []
    if "cliente_id" in colunas:
        chaves = ("cliente_id", "parceiro_id", "planejamento_id")
    else:
        chaves = ("empresa_id", "lead_id", "usuario_id", "assinatura_id",
                  "parceiro_id", "carteira_id", "planejamento_id",
                  "convertido_cliente_id", "usuario_chave")
    for chave in chaves:
        if chave in colunas and conjuntos.get(chave):
            condicoes.append(f'"{chave}"::text = ANY(%s)')
            params.append(sorted(conjuntos[chave]))
    if tabela in _TABELAS_EMAIL_LIMPEZA and conjuntos.get("emails_apagar"):
        for coluna in ("email", "email_usuario", "email_destino"):
            if coluna in colunas:
                condicoes.append(f'LOWER("{coluna}") = ANY(%s)')
                params.append(sorted(conjuntos["emails_apagar"]))
    return condicoes, params


def _whatsapp_apagar(cur, mapa, classificacao, conjuntos):
    if "whatsapp_conversas" not in mapa:
        return []
    linhas = _ler_linhas(cur, mapa, "whatsapp_conversas",
                          ("telefone", "dados"), ordem="telefone")
    nomes_apagar = {_norm_texto(_nome_empresa(e))
                     for e in classificacao["empresas_apagar"]}
    nomes_manter = {_norm_texto(_nome_empresa(e))
                     for e in classificacao["empresas_manter"]}
    telefones = []
    for row in linhas:
        dados = row.get("dados") or {}
        if isinstance(dados, str):
            try:
                dados = json.loads(dados)
            except ValueError:
                dados = {}
        if not isinstance(dados, dict):
            continue
        empresa = _norm_texto(dados.get("empresa"))
        nome = _norm_texto(dados.get("nome"))
        if (_id_str(dados.get("lead_id")) in conjuntos["lead_id"]
                or (empresa in nomes_apagar and empresa not in nomes_manter)
                or (nome and not _identidade_mantida(nome)
                    and empresa in nomes_apagar)):
            telefones.append(row.get("telefone"))
    return [t for t in telefones if t]


def _inventario_limpeza(cur, ctx):
    mapa = _colunas_publicas(cur)
    empresas = _ler_linhas(
        cur, mapa, "empresas",
        ("id", "nome", "razao_social", "cnpj", "created_at", "criada_em"))
    clientes = _ler_linhas(
        cur, mapa, "clientes_consultoria",
        ("id", "nome", "email", "empresa_id", "usuario_id", "carteira_id",
         "status", "criado_em"))
    leads = _ler_linhas(
        cur, mapa, "leads_site",
        ("id", "nome", "email", "empresa", "empresa_id",
         "convertido_cliente_id", "status", "origem", "criado_em"))
    usuarios = _ler_linhas(
        cur, mapa, "usuarios",
        ("id", "nome", "email", "empresa_id", "perfil", "role", "ativo",
         "criado_em", "created_at"))
    recuperacoes = _ler_linhas(
        cur, mapa, "recuperacao_senha",
        ("id", "email", "usuario_id", "status", "criado_em"))
    diagnosticos = (_ler_registros_diagnosticos(cur)
                    if "configuracoes_sistema" in mapa else [])
    classificacao = _classificar_limpeza(
        empresas, clientes, leads, usuarios, ctx)
    conjuntos = _conjuntos_limpeza(cur, mapa, classificacao)

    relacionados = {}
    for tabela in sorted(mapa):
        if tabela in _TABELAS_NUCLEO_LIMPEZA:
            continue
        condicoes, params = _condicoes_limpeza(
            tabela, mapa[tabela], conjuntos)
        if not condicoes:
            continue
        cur.execute(
            f'SELECT COUNT(*) AS total FROM public."{tabela}" '
            f'WHERE {" OR ".join(condicoes)}', params)
        total = int(cur.fetchone()["total"])
        if total:
            relacionados[tabela] = total
    whatsapp = _whatsapp_apagar(cur, mapa, classificacao, conjuntos)
    if whatsapp:
        relacionados["whatsapp_conversas"] = len(whatsapp)

    diag_manter = [d for d in diagnosticos
                   if _diagnostico_mantido(d, classificacao)]
    diag_apagar = [d for d in diagnosticos
                   if not _diagnostico_mantido(d, classificacao)]
    rec_manter = [r for r in recuperacoes
                  if _recuperacao_mantida(r, classificacao)]
    rec_apagar = [r for r in recuperacoes
                  if not _recuperacao_mantida(r, classificacao)]

    inventario = {
        "ok": True,
        "confirmacao_necessaria": CONFIRMACAO_LIMPEZA,
        "manter": {
            "empresas": [_resumo_linha(e, ("id", "nome", "razao_social",
                                           "created_at", "criada_em"))
                         for e in classificacao["empresas_manter"]],
            "clientes": [_resumo_linha(c, ("id", "nome", "email",
                                           "empresa_id", "status",
                                           "criado_em"))
                         for c in classificacao["clientes_manter"]],
            "leads": [_resumo_linha(l, ("id", "nome", "email", "empresa",
                                        "empresa_id", "status", "origem",
                                        "criado_em"))
                      for l in classificacao["leads_manter"]],
            "diagnosticos": len(diag_manter),
            "recuperacoes": len(rec_manter),
        },
        "apagar": {
            "empresas": [_resumo_linha(e, ("id", "nome", "razao_social",
                                           "created_at", "criada_em"))
                         for e in classificacao["empresas_apagar"]],
            "clientes": [_resumo_linha(c, ("id", "nome", "email",
                                           "empresa_id", "status",
                                           "criado_em"))
                         for c in classificacao["clientes_apagar"]],
            "leads": [_resumo_linha(l, ("id", "nome", "email", "empresa",
                                        "empresa_id", "status", "origem",
                                        "criado_em"))
                      for l in classificacao["leads_apagar"]],
            "usuarios": [_resumo_linha(u, ("id", "nome", "email",
                                           "empresa_id", "perfil", "role"))
                         for u in classificacao["usuarios_apagar"]],
            "diagnosticos": len(diag_apagar),
            "recuperacoes": [_resumo_linha(r, ("id", "email", "usuario_id",
                                               "status", "criado_em"))
                             for r in rec_apagar],
            "relacionados": relacionados,
        },
        "usuarios_fora_do_escopo": len(classificacao["usuarios_outros"]),
        "totais": {
            "empresas": len(empresas),
            "clientes": len(clientes),
            "leads": len(leads),
            "diagnosticos": len(diagnosticos),
            "recuperacoes": len(recuperacoes),
        },
    }
    canonico = json.dumps(
        {k: inventario[k] for k in ("manter", "apagar", "totais")},
        ensure_ascii=False, sort_keys=True, default=str)
    inventario["inventario_hash"] = hashlib.sha256(
        canonico.encode("utf-8")).hexdigest()
    interno = {
        "mapa": mapa, "classificacao": classificacao,
        "conjuntos": conjuntos, "diagnosticos": diagnosticos,
        "diag_manter": diag_manter, "whatsapp_apagar": whatsapp,
        "recuperacoes_apagar": rec_apagar,
    }
    return inventario, interno



def _confirmar_senha_master(cur, ctx):
    senha = request.headers.get("X-Confirm-Password") or ""
    if not senha:
        return jsonify({
            "erro": "Confirme sua senha de master para limpar.",
            "erro_codigo": "senha-confirmacao-ausente"}), 403
    usuario_id = _id_str(ctx.get("usuario_id") or ctx.get("id"))
    email = _norm_email(ctx.get("email"))
    row = None
    if usuario_id:
        cur.execute(
            "SELECT senha_hash FROM public.usuarios "
            "WHERE id::text = %s LIMIT 1", (usuario_id,))
        row = cur.fetchone()
    if not row and email:
        cur.execute(
            "SELECT senha_hash FROM public.usuarios "
            "WHERE LOWER(email) = %s LIMIT 1", (email,))
        row = cur.fetchone()
    try:
        ok = bool(row and row.get("senha_hash")) and check_password_hash(
            row["senha_hash"], senha)
    except Exception:
        ok = False
    if not ok:
        return jsonify({
            "erro": "Senha incorreta — nada foi apagado.",
            "erro_codigo": "senha-incorreta"}), 403
    return None


def _gravar_config_limpeza(cur, chave, valor):
    cur.execute(
        "INSERT INTO public.configuracoes_sistema "
        "(chave, valor, atualizado_em) VALUES (%s, %s, now()) "
        "ON CONFLICT (chave) DO UPDATE "
        "SET valor = EXCLUDED.valor, atualizado_em = now()",
        (chave, json.dumps(valor, ensure_ascii=False, default=str)))


def _ordem_exclusao(cur, tabelas):
    """Filhas antes das mães, pelo grafo real de FKs do banco."""
    cur.execute(
        "SELECT tc.table_name AS filha, ccu.table_name AS mae "
        "FROM information_schema.table_constraints tc "
        "JOIN information_schema.constraint_column_usage ccu "
        "ON ccu.constraint_name = tc.constraint_name "
        "AND ccu.table_schema = tc.table_schema "
        "WHERE tc.constraint_type = 'FOREIGN KEY' "
        "AND tc.table_schema = 'public'")
    dependencias = {t: set() for t in tabelas}
    for row in cur.fetchall():
        filha, mae = row.get("filha"), row.get("mae")
        if filha in dependencias and mae in dependencias and filha != mae:
            dependencias[filha].add(mae)
    ordem, restantes = [], set(tabelas)
    while restantes:
        prontas = sorted(
            t for t in restantes
            if not (dependencias.get(t, set()) & restantes))
        if not prontas:  # ciclo: ordem alfabética, transação protege
            prontas = [sorted(restantes)[0]]
        ordem.extend(prontas)
        restantes.difference_update(prontas)
    return ordem


def _executar_limpeza(cur, ctx, inventario, interno):
    from routes.routes_visitas import DDL_CONFIGURACOES
    mapa = interno["mapa"]
    classificacao = interno["classificacao"]
    conjuntos = interno["conjuntos"]
    cur.execute(DDL_CONFIGURACOES)

    agora = datetime.now(timezone.utc)
    chave_backup = (
        "limpeza_edras_backup_"
        + agora.strftime("%Y%m%d%H%M%S")
        + "_" + inventario["inventario_hash"][:12])
    _gravar_config_limpeza(cur, chave_backup, {
        "gerado_em": agora.isoformat(),
        "por": _norm_email(ctx.get("email")) or _id_str(ctx.get("usuario_id")),
        "inventario": inventario,
        "observacao": ("Snapshot do inventário antes da limpeza; sem "
                       "senha, documento, telefone ou conteúdo de "
                       "documentos."),
    })

    lcadvisory_id = _id_str(
        classificacao["empresa_por_rotulo"]["LcAdvisory"].get("id"))
    mercado_id = _id_str(
        classificacao["empresa_por_rotulo"]["Mercado Exemplo Ltda"].get("id"))
    empresas_apagar = conjuntos["empresa_id"]
    usuarios_apagar = conjuntos["usuario_id"]
    carteiras_apagar = conjuntos["carteira_id"]

    # Mantidos não podem ficar apontando para o que sai.
    if "clientes_consultoria" in mapa:
        for cliente in classificacao["clientes_manter"]:
            sets, params = [], []
            if (_id_str(cliente.get("empresa_id")) in empresas_apagar
                    and "empresa_id" in mapa["clientes_consultoria"]):
                sets.append("empresa_id = %s")
                params.append(lcadvisory_id)
            if (_id_str(cliente.get("usuario_id")) in usuarios_apagar
                    and "usuario_id" in mapa["clientes_consultoria"]):
                sets.append("usuario_id = NULL")
            if (_id_str(cliente.get("carteira_id")) in carteiras_apagar
                    and "carteira_id" in mapa["clientes_consultoria"]):
                sets.append("carteira_id = NULL")
            if sets:
                cur.execute(
                    "UPDATE public.clientes_consultoria SET "
                    + ", ".join(sets) + " WHERE id::text = %s",
                    params + [_id_str(cliente.get("id"))])
    if "leads_site" in mapa:
        for lead in classificacao["leads_manter"]:
            if _id_str(lead.get("empresa_id")) in empresas_apagar:
                cur.execute(
                    "UPDATE public.leads_site SET empresa_id = NULL "
                    "WHERE id::text = %s", (_id_str(lead.get("id")),))
    if "usuarios" in mapa and "empresa_id" in mapa["usuarios"]:
        for usuario in classificacao["usuarios_manter"]:
            if _id_str(usuario.get("empresa_id")) in empresas_apagar:
                destino = (mercado_id
                           if _identidade_mantida(
                               usuario.get("nome"),
                               usuario.get("email")) == "maria silva"
                           else lcadvisory_id)
                cur.execute(
                    "UPDATE public.usuarios SET empresa_id = %s "
                    "WHERE id::text = %s",
                    (destino, _id_str(usuario.get("id"))))

    apagados = {}
    tabelas = [t for t in mapa if t not in _TABELAS_NUCLEO_LIMPEZA]
    for tabela in _ordem_exclusao(cur, tabelas):
        if tabela == "whatsapp_conversas":
            continue
        condicoes, params = _condicoes_limpeza(
            tabela, mapa[tabela], conjuntos)
        if not condicoes:
            continue
        cur.execute(
            f'DELETE FROM public."{tabela}" '
            f'WHERE {" OR ".join(condicoes)}', params)
        if cur.rowcount:
            apagados[tabela] = int(cur.rowcount)

    if interno["whatsapp_apagar"] and "whatsapp_conversas" in mapa:
        cur.execute(
            "DELETE FROM public.whatsapp_conversas "
            "WHERE telefone = ANY(%s)", (interno["whatsapp_apagar"],))
        if cur.rowcount:
            apagados["whatsapp_conversas"] = int(cur.rowcount)

    # Recuperação fora dos mantidos sai mesmo se o e-mail não pertencer
    # a nenhum cadastro apagado (pedido de teste/órfão).
    if "recuperacao_senha" in mapa and interno["recuperacoes_apagar"]:
        ids = sorted(_id_str(r.get("id"))
                     for r in interno["recuperacoes_apagar"])
        cur.execute(
            "DELETE FROM public.recuperacao_senha WHERE id::text = ANY(%s)",
            (ids,))
        if cur.rowcount:
            apagados["recuperacao_senha"] = (
                apagados.get("recuperacao_senha", 0) + int(cur.rowcount))

    # Diagnósticos: só o metadado dos mantidos continua.
    _gravar_config_limpeza(cur, CHAVE_DIAGNOSTICOS, interno["diag_manter"])
    apagados["diagnosticos_registrados"] = (
        len(interno["diagnosticos"]) - len(interno["diag_manter"]))

    for tabela, ids in (
            ("leads_site", conjuntos["lead_id"]),
            ("clientes_consultoria", conjuntos["cliente_id"]),
            ("usuarios", conjuntos["usuario_id"]),
            ("empresas", conjuntos["empresa_id"])):
        if tabela in mapa and ids:
            cur.execute(
                f'DELETE FROM public."{tabela}" WHERE id::text = ANY(%s)',
                (sorted(ids),))
            apagados[tabela] = int(cur.rowcount or 0)

    # Conferência dentro da transação, antes do commit.
    depois, _ = _inventario_limpeza(cur, ctx)
    if depois["apagar"]["empresas"] or depois["apagar"]["clientes"] \
            or depois["apagar"]["leads"]:
        raise RuntimeError(
            "conferência pós-limpeza ainda encontrou registro para apagar")
    if len(depois["manter"]["empresas"]) != 4 \
            or len(depois["manter"]["clientes"]) != 2 \
            or len(depois["manter"]["leads"]) != 2:
        raise RuntimeError("conferência pós-limpeza perdeu um mantido")

    resultado = {
        "ok": True,
        "backup_chave": chave_backup,
        "inventario_hash": inventario["inventario_hash"],
        "apagados": apagados,
        "restaram": depois["totais"],
        "mantidos": {
            "empresas": [e.get("nome") or e.get("razao_social")
                         for e in depois["manter"]["empresas"]],
            "clientes": [c.get("nome")
                         for c in depois["manter"]["clientes"]],
            "leads": [l.get("nome") for l in depois["manter"]["leads"]],
            "diagnosticos": depois["manter"]["diagnosticos"],
            "recuperacoes": depois["manter"]["recuperacoes"],
        },
    }
    _gravar_config_limpeza(cur, CHAVE_LIMPEZA_ULTIMA, {
        "executado_em": agora.isoformat(),
        "por": _norm_email(ctx.get("email")) or _id_str(ctx.get("usuario_id")),
        **resultado,
    })
    return resultado


@admin_geral_bp.route("/api/admin/limpeza-edras/inventario",
                      methods=["GET", "OPTIONS"])
@admin_required_api
def limpeza_edras_inventario():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    ctx, erro = _exigir_master_limpeza()
    if erro:
        return erro
    get_db = current_app.config.get("GET_DB")
    if not get_db:
        return jsonify({"erro": "Banco de dados indisponível."}), 503
    try:
        with get_db() as conn, conn.cursor() as cur:
            inventario, _ = _inventario_limpeza(cur, ctx)
            conn.rollback()
    except ValueError as e:
        return jsonify({
            "erro": ("Não dá para limpar com segurança: " + str(e)
                     + ". Nada foi apagado."),
            "erro_codigo": "mantido-ausente-ou-ambiguo"}), 409
    except Exception as e:
        current_app.logger.warning(f"limpeza-edras inventário: {e}")
        return jsonify({
            "erro": "Não foi possível montar o inventário da limpeza agora.",
            "erro_codigo": "inventario-indisponivel"}), 503
    return jsonify(inventario), 200


@admin_geral_bp.route("/api/admin/limpeza-edras/executar",
                      methods=["POST", "OPTIONS"])
@admin_required_api
def limpeza_edras_executar():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    ctx, erro = _exigir_master_limpeza()
    if erro:
        return erro
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) \
            or dados.get("confirmacao") != CONFIRMACAO_LIMPEZA \
            or not isinstance(dados.get("inventario_hash"), str) \
            or not dados.get("inventario_hash"):
        return jsonify({
            "erro": (f"Digite {CONFIRMACAO_LIMPEZA} e confira o "
                     "inventário antes de limpar. Nada foi apagado."),
            "erro_codigo": "confirmacao-invalida"}), 400
    get_db = current_app.config.get("GET_DB")
    if not get_db:
        return jsonify({"erro": "Banco de dados indisponível."}), 503
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))",
                ("limpeza_edras",))
            erro_senha = _confirmar_senha_master(cur, ctx)
            if erro_senha:
                conn.rollback()
                return erro_senha
            inventario, interno = _inventario_limpeza(cur, ctx)
            if inventario["inventario_hash"] != dados["inventario_hash"]:
                conn.rollback()
                return jsonify({
                    "erro": ("O banco mudou depois do inventário conferido. "
                             "Atualize o inventário e confira de novo; "
                             "nada foi apagado."),
                    "erro_codigo": "inventario-desatualizado"}), 409
            resultado = _executar_limpeza(cur, ctx, inventario, interno)
            conn.commit()
    except ValueError as e:
        return jsonify({
            "erro": ("Não dá para limpar com segurança: " + str(e)
                     + ". Nada foi apagado."),
            "erro_codigo": "mantido-ausente-ou-ambiguo"}), 409
    except Exception as e:
        current_app.logger.warning(f"limpeza-edras executar: {e}")
        return jsonify({
            "erro": ("A limpeza falhou e foi desfeita; nada foi apagado. "
                     "Confira o inventário e tente de novo."),
            "erro_codigo": "limpeza-falhou"}), 503
    return jsonify(resultado), 200
