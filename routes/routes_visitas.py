"""Blueprint EDRAS 360° — contador de visitas simples e privado.

Conta acessos às páginas públicas (site, entrar, contrato de adesão e
termo de adesão) para o painel do administrador, SEM dado pessoal:

  - NÃO guarda IP (nem completo, nem hash), cookie de rastreio,
    identificador de usuário/sessão nem o User-Agent completo;
  - guarda só: data/hora (UTC), página normalizada, origem resumida
    (só o domínio do referer, "direto" ou "interno") e dispositivo
    resumido (mobile/desktop/outro, derivado do UA na hora);
  - usuário logado não é rastreado individualmente: a visita entra
    anônima na contagem agregada, igual à de qualquer visitante;
  - bots óbvios (bot/crawler/headless/curl etc.), pings de uptime
    (/health), assets, API e webhooks ficam fora — só entra GET 200
    das páginas públicas da lista abaixo.

Armazenamento sem SQL novo: reaproveita a tabela chave-valor
`configuracoes_sistema` (sql/07, criada preguiçosamente como em
routes_configuracoes.py) na chave `visitas_publicas_v1`, com a lista
JSON dos últimos registros limitada a CAP_REGISTROS (os mais antigos
saem). A escrita usa lock transacional do Postgres para duas visitas
simultâneas não se apagarem. Se o banco falhar, a página pública
responde normal — contar visita nunca quebra o site.

Leitura: GET /api/admin/visitas, só administrador (mesmo
admin_required_api do app: ADMIN/SUPERADMIN/CONSULTOR).
"""

import json
import os
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from functools import wraps
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import psycopg
from flask import Blueprint, current_app, jsonify, request
from psycopg.rows import dict_row

visitas_bp = Blueprint("visitas", __name__)

CHAVE = "visitas_publicas_v1"
CAP_REGISTROS = 5000
FUSO = ZoneInfo("America/Sao_Paulo")

# Páginas públicas contadas, já normalizadas: /site é o mesmo site da
# raiz e conta como "/". Qualquer outro caminho (health, api, static,
# webhooks, portal, admin) não entra.
PAGINAS = {
    "/": "/",
    "/site": "/",
    "/entrar": "/entrar",
    "/contrato-adesao": "/contrato-adesao",
    "/termo-adesao": "/termo-adesao",
}

ROTULOS_PAGINA = {
    "/": "Site (/)",
    "/entrar": "Entrar / login (/entrar)",
    "/contrato-adesao": "Contrato de adesão (/contrato-adesao)",
    "/termo-adesao": "Termo de adesão (/termo-adesao)",
}

# Bots e clientes automáticos óbvios. UA vazio também não conta
# (navegador de verdade sempre manda UA).
_RE_BOT = re.compile(
    r"bot|crawler|crawl|spider|headless|curl|wget|python-requests|"
    r"python-urllib|go-http-client|java/|okhttp|axios|node-fetch|"
    r"scrapy|phantom|puppeteer|playwright|selenium|lighthouse|"
    r"pingdom|uptimerobot|statuscake|monitor|facebookexternalhit|"
    r"slackbot|discordbot|preview|semrush|ahrefs|"
    r"mj12|dotbot|petalbot|bytespider|gptbot|claudebot|ccbot",
    re.IGNORECASE,
)

_RE_MOBILE = re.compile(
    r"mobile|android|iphone|ipod|windows phone|blackberry|opera mini",
    re.IGNORECASE,
)
_RE_DESKTOP = re.compile(
    r"windows nt|macintosh|x11|linux|cros", re.IGNORECASE)


def pagina_normalizada(path):
    """Caminho público contável normalizado, ou None se não conta."""
    if not path:
        return None
    p = path.rstrip("/") or "/"
    return PAGINAS.get(p)


def eh_bot(user_agent):
    ua = (user_agent or "").strip()
    if not ua:
        return True
    return bool(_RE_BOT.search(ua))


def dispositivo(user_agent):
    """mobile/desktop/outro — o UA completo nunca é guardado."""
    ua = user_agent or ""
    if _RE_MOBILE.search(ua):
        return "mobile"
    if _RE_DESKTOP.search(ua):
        return "desktop"
    return "outro"


def origem_resumida(referer, host_proprio=""):
    """Só o domínio do referer (sem caminho/query, que podem trazer
    dado pessoal). Sem referer = "direto"; do próprio site = "interno"."""
    if not referer:
        return "direto"
    try:
        host = (urlparse(referer).hostname or "").lower()
    except ValueError:
        return "direto"
    if not host:
        return "direto"
    proprio = (host_proprio or "").split(":")[0].lower()
    if proprio and host == proprio:
        return "interno"
    return host[:120]


def deve_contar(method, path, status, user_agent):
    """Regra única da contagem (testável sem banco nem Flask)."""
    if method != "GET" or status != 200:
        return None
    pagina = pagina_normalizada(path)
    if pagina is None or eh_bot(user_agent):
        return None
    return pagina


def montar_registro(pagina, referer, host_proprio, user_agent, agora=None):
    agora = agora or datetime.now(timezone.utc)
    return {
        "em": agora.astimezone(timezone.utc).isoformat(),
        "pagina": pagina,
        "origem": origem_resumida(referer, host_proprio),
        "dispositivo": dispositivo(user_agent),
    }


def _data_sp(registro):
    try:
        return datetime.fromisoformat(registro["em"]).astimezone(FUSO).date()
    except Exception:
        return None


def agregar(registros, hoje=None):
    """Totais hoje/7d/30d (dias corridos em America/Sao_Paulo, hoje
    incluído), por página/origem/dispositivo nos últimos 30 dias e
    os últimos acessos (agregados, sem dado pessoal)."""
    hoje = hoje or datetime.now(FUSO).date()
    validos = [r for r in registros
               if isinstance(r, dict) and _data_sp(r) is not None]
    ult30 = [r for r in validos if hoje - timedelta(days=29)
             <= _data_sp(r) <= hoje]

    def total(dias):
        inicio = hoje - timedelta(days=dias - 1)
        return sum(1 for r in validos if inicio <= _data_sp(r) <= hoje)

    def por(campo, rotulos=None):
        contagem = Counter(str(r.get(campo) or "—") for r in ult30)
        itens = [{"valor": v, "rotulo": (rotulos or {}).get(v, v),
                  "total": n}
                 for v, n in contagem.most_common()]
        if rotulos:  # página sem visita nos 30d aparece com 0, honesto
            presentes = {i["valor"] for i in itens}
            itens += [{"valor": v, "rotulo": rotulos[v], "total": 0}
                      for v in rotulos if v not in presentes]
            itens.sort(key=lambda i: -i["total"])
        return itens

    ultimos = []
    for r in sorted(validos, key=lambda r: r["em"], reverse=True)[:20]:
        quando = datetime.fromisoformat(r["em"]).astimezone(FUSO)
        ultimos.append({
            "em": quando.strftime("%d/%m/%Y %H:%M"),
            "pagina": ROTULOS_PAGINA.get(r.get("pagina"), r.get("pagina")),
            "origem": r.get("origem") or "direto",
            "dispositivo": r.get("dispositivo") or "outro",
        })

    por_dia_7d = []
    for i in range(6, -1, -1):
        dia = hoje - timedelta(days=i)
        por_dia_7d.append({
            "dia": dia.isoformat(),
            "visitas": sum(1 for r in validos if _data_sp(r) == dia),
        })

    return {
        "hoje": total(1),
        "por_dia_7d": por_dia_7d,
        "ultimos_7_dias": total(7),
        "ultimos_30_dias": total(30),
        "registros_guardados": len(validos),
        "cap_registros": CAP_REGISTROS,
        "por_pagina_30d": por("pagina", ROTULOS_PAGINA),
        "por_origem_30d": por("origem"),
        "por_dispositivo_30d": por("dispositivo"),
        "ultimos_acessos": ultimos,
    }


# ============================================================================
# Armazenamento (configuracoes_sistema, sem SQL novo)
# ============================================================================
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


def _ler_registros(cur):
    cur.execute("SELECT valor FROM public.configuracoes_sistema "
                "WHERE chave = %s", (CHAVE,))
    row = cur.fetchone()
    if not row or not row.get("valor"):
        return []
    try:
        dados = json.loads(row["valor"])
    except (ValueError, TypeError):
        return []
    return dados if isinstance(dados, list) else []


def registrar_visita(registro):
    """Acrescenta 1 registro com cap. Lock transacional: visitas
    simultâneas esperam a vez em vez de uma apagar a outra."""
    with get_db() as conn, conn.cursor() as cur:
        cur.execute(DDL_CONFIGURACOES)
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (CHAVE,))
        registros = _ler_registros(cur)
        registros.append(registro)
        registros = registros[-CAP_REGISTROS:]
        cur.execute(
            "INSERT INTO public.configuracoes_sistema "
            "(chave, valor, atualizado_em) VALUES (%s, %s, now()) "
            "ON CONFLICT (chave) DO UPDATE "
            "SET valor = EXCLUDED.valor, atualizado_em = now()",
            (CHAVE, json.dumps(registros, ensure_ascii=False)),
        )
        conn.commit()
    return len(registros)


@visitas_bp.after_app_request
def contar_visita_publica(response):
    """Conta depois da resposta pronta; qualquer falha aqui é
    engolida — o contador nunca quebra site/login/contrato."""
    try:
        pagina = deve_contar(request.method, request.path,
                             response.status_code,
                             request.headers.get("User-Agent", ""))
        if pagina is not None:
            registrar_visita(montar_registro(
                pagina,
                request.headers.get("Referer", ""),
                request.host,
                request.headers.get("User-Agent", ""),
            ))
    except Exception as e:
        current_app.logger.warning(f"visitas: não contou ({e})")
    return response


def admin_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_fn = current_app.config.get("ADMIN_REQUIRED_API")
        if auth_fn:
            return auth_fn(fn)(*args, **kwargs)
        return jsonify({"erro": "Não autenticado", "status": 401}), 401
    return wrapper


@visitas_bp.route("/api/admin/visitas", methods=["GET", "OPTIONS"])
@admin_required_api
def visitas_admin():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute(DDL_CONFIGURACOES)
            registros = _ler_registros(cur)
            conn.commit()
    except RuntimeError:
        return jsonify({"erro": "Banco de dados indisponível."}), 503
    except Exception as e:
        current_app.logger.warning(f"visitas: ler (admin) falhou: {e}")
        return jsonify({"erro": "Não foi possível carregar as visitas."}), 500
    return jsonify({"ok": True, "visitas": agregar(registros)}), 200
