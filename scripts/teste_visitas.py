"""Testes locais do contador de visitas privado (funções puras, sem
banco): página pública conta, bot/health/API/asset não contam,
origem só com domínio, dispositivo resumido e agregação hoje/7d/30d.

Rodar: python3 scripts/teste_visitas.py
"""

import os
import sys
import types
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import psycopg  # noqa: F401
except ImportError:
    fake = types.ModuleType("psycopg")
    fake.connect = lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("sem banco no teste"))
    rows = types.ModuleType("psycopg.rows")
    rows.dict_row = object()
    fake.rows = rows
    sys.modules["psycopg"] = fake
    sys.modules["psycopg.rows"] = rows

try:
    import flask  # noqa: F401
except ImportError:
    # Sem Flask local, um dublê mínimo basta: o teste é das funções
    # puras de contagem/agregação, não das rotas.
    fake_flask = types.ModuleType("flask")

    class _Blueprint:
        def __init__(self, *a, **k):
            pass

        def route(self, *a, **k):
            return lambda fn: fn

        def after_app_request(self, fn):
            return fn

    fake_flask.Blueprint = _Blueprint
    fake_flask.current_app = types.SimpleNamespace(config={}, logger=None)
    fake_flask.jsonify = lambda obj=None, **k: obj
    fake_flask.request = types.SimpleNamespace(
        method="GET", path="/", headers={}, host="")
    sys.modules["flask"] = fake_flask

from routes import routes_visitas as v  # noqa: E402

FALHAS = []
UA_DESKTOP = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
              "AppleWebKit/537.36 Chrome/120 Safari/537.36")
UA_MOBILE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
             "AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1")


def check(nome, condicao):
    print(("OK  " if condicao else "FALHA ") + nome)
    if not condicao:
        FALHAS.append(nome)


# --- o que conta ---
check("site / conta", v.deve_contar("GET", "/", 200, UA_DESKTOP) == "/")
check("/site normaliza para /",
      v.deve_contar("GET", "/site", 200, UA_MOBILE) == "/")
check("entrar conta",
      v.deve_contar("GET", "/entrar", 200, UA_DESKTOP) == "/entrar")
check("contrato conta", v.deve_contar(
    "GET", "/contrato-adesao", 200, UA_DESKTOP) == "/contrato-adesao")
check("termo conta", v.deve_contar(
    "GET", "/termo-adesao", 200, UA_MOBILE) == "/termo-adesao")
check("barra final normaliza",
      v.deve_contar("GET", "/entrar/", 200, UA_DESKTOP) == "/entrar")

# --- o que NÃO conta ---
check("health (uptime) não conta",
      v.deve_contar("GET", "/health", 200, UA_DESKTOP) is None)
check("api não conta",
      v.deve_contar("GET", "/api/admin/visitas", 200, UA_DESKTOP) is None)
check("asset não conta",
      v.deve_contar("GET", "/static/site.html", 200, UA_DESKTOP) is None)
check("webhook não conta",
      v.deve_contar("POST", "/webhook/whatsapp", 200, UA_DESKTOP) is None)
check("portal/admin não contam",
      v.deve_contar("GET", "/portal", 200, UA_DESKTOP) is None)
check("POST não conta",
      v.deve_contar("POST", "/", 200, UA_DESKTOP) is None)
check("erro 404/500 não conta",
      v.deve_contar("GET", "/", 404, UA_DESKTOP) is None
      and v.deve_contar("GET", "/", 500, UA_DESKTOP) is None)
for ua_bot in ("Googlebot/2.1", "curl/8.0", "HeadlessChrome/120",
               "python-requests/2.32", "UptimeRobot/2.0",
               "facebookexternalhit/1.1", ""):
    check(f"bot excluído: {ua_bot or '(UA vazio)'}",
          v.deve_contar("GET", "/", 200, ua_bot) is None)

# --- privacidade do registro ---
reg = v.montar_registro("/", "https://www.google.com/search?q=segredo",
                        "sistemaedras.onrender.com", UA_MOBILE,
                        agora=datetime(2026, 12, 13, 15, 0,
                                       tzinfo=timezone.utc))
check("registro só tem em/pagina/origem/dispositivo",
      set(reg) == {"em", "pagina", "origem", "dispositivo"})
check("origem é só o domínio (sem caminho/query)",
      reg["origem"] == "www.google.com")
check("dispositivo mobile sem guardar UA",
      reg["dispositivo"] == "mobile")
check("sem referer = direto", v.origem_resumida("", "x.com") == "direto")
check("referer do próprio site = interno",
      v.origem_resumida("https://sistemaedras.onrender.com/entrar",
                        "sistemaedras.onrender.com") == "interno")
check("dispositivo desktop", v.dispositivo(UA_DESKTOP) == "desktop")
check("dispositivo outro", v.dispositivo("Mozilla/5.0 (PlayStation 5)")
      == "outro")

# --- agregação (hoje = 13/12/2026 em São Paulo) ---
def reg_em(dia_iso, pagina="/", origem="direto", disp="desktop"):
    return {"em": dia_iso, "pagina": pagina, "origem": origem,
            "dispositivo": disp}

registros = [
    reg_em("2026-12-13T15:00:00+00:00", "/", "www.google.com", "mobile"),
    reg_em("2026-12-13T02:30:00+00:00", "/entrar"),  # 12/12 23:30 em SP
    reg_em("2026-12-10T15:00:00+00:00", "/contrato-adesao"),
    reg_em("2026-11-01T15:00:00+00:00", "/termo-adesao"),   # fora dos 30d
    {"em": "lixo", "pagina": "/", "origem": "x", "dispositivo": "y"},
    "não é dict",
]
agg = v.agregar(registros, hoje=date(2026, 12, 13))
check("hoje = 1 (fuso SP)", agg["hoje"] == 1)
check("7 dias = 3", agg["ultimos_7_dias"] == 3)
check("30 dias = 3 (antigo fora)", agg["ultimos_30_dias"] == 3)
check("inválidos ignorados", agg["registros_guardados"] == 4)
por_pagina = {i["valor"]: i["total"] for i in agg["por_pagina_30d"]}
check("por página 30d com zero honesto",
      por_pagina == {"/": 1, "/entrar": 1, "/contrato-adesao": 1,
                     "/termo-adesao": 0})
check("por origem 30d",
      {i["valor"]: i["total"] for i in agg["por_origem_30d"]}
      == {"www.google.com": 1, "direto": 2})
check("por dispositivo 30d",
      {i["valor"]: i["total"] for i in agg["por_dispositivo_30d"]}
      == {"mobile": 1, "desktop": 2})
check("últimos acessos do mais novo ao mais antigo, hora SP",
      agg["ultimos_acessos"][0]["em"] == "13/12/2026 12:00"
      and len(agg["ultimos_acessos"]) == 4)
check("cap exposto", agg["cap_registros"] == 5000)
check("vazio agrega zero sem inventar",
      v.agregar([], hoje=date(2026, 12, 13))["hoje"] == 0)

print()
if FALHAS:
    print(f"{len(FALHAS)} FALHA(S): {FALHAS}")
    sys.exit(1)
print("Todos os testes de visitas passaram.")
