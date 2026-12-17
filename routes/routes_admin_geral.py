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

import json
import math
from datetime import datetime, timezone
from functools import wraps

from flask import Blueprint, current_app, jsonify, request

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
                 limite=None, offset=0):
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

    return {
        "ok": True,
        "gerado_em": datetime.now(timezone.utc).isoformat(),
        "resumo": {
            "empresas": (total_empresas if total_empresas is not None
                         else len(lista)),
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
            "total": (total_empresas if total_empresas is not None
                      else len(lista)),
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
        consultar_estado_erp)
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

    return jsonify(montar_visao(
        empresas, clientes_total, leads_por_status, diagnosticos,
        visitas, estados, vinculos, planos, disponivel,
        total_empresas=total_empresas, limite=limite,
        offset=offset)), 200
