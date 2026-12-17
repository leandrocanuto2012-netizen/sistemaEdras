"""Teste de mesa: master (SUPERADMIN) enxerga TODAS as empresas.

Cobre os cortes da auditoria de 17/12/2026:
  1) clientes consultoria / cliente sem conta / mapa — master vê o
     consolidado de todas as empresas (sem cair na primeira), com
     seletor de empresa, total real e paginação; ADMIN comum segue
     só na empresa dele; CONSULTOR continua fora do mapa.
  2) parceiros Pay/Investimentos — master sem empresa na sessão vê
     parceiros/clientes de todas (nunca lista vazia por sessão sem
     empresa) e age em parceiro de qualquer empresa; ADMIN comum
     só na dele. Consentimento LGPD segue somente leitura aqui.
  3) Admin Geral / Carteira 360 — total real de empresas exibido
     mesmo com a lista paginada (sem teto silencioso de 100).

Sem banco real: cursor fake em memória.
Rodar: python3 scripts/teste_master_visao_todas_empresas.py
"""
import os
import secrets
import sys
from functools import wraps

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FALHAS = []


def check(nome, condicao, detalhe=""):
    print(("OK   " if condicao else "FALHA ") + nome
          + (f" ({detalhe})" if detalhe and not condicao else ""))
    if not condicao:
        FALHAS.append(nome)


try:
    from flask import Flask, jsonify, request
    from werkzeug.security import generate_password_hash
    from routes import routes_admin_geral as ag
    from routes import routes_consultoria as rc
    from routes import routes_parceiros as rpar
    from routes import routes_planejamento as rp
except ImportError as e:
    print(f"(rotas puladas sem dependências: {e})")
    sys.exit(0)

SENHA = secrets.token_urlsafe(18)
HASH = generate_password_hash(SENHA)

EMPRESAS = [{"id": "1", "nome": "Empresa Um"},
            {"id": "2", "nome": "Empresa Dois"}]
CLIENTES = [
    {"id": 11, "empresa_id": "1", "nome": "Cliente Um", "sem_conta": True,
     "status": "ATIVO", "segmento": "Comércio", "endereco_cidade": "SJP",
     "interesse_credito": "Giro", "origem_prospeccao": "Indicação",
     "valor_credito_pretendido": 1000, "usa_edras": False,
     "usa_erp": False, "aceita_ofertas_lgpd": True},
    {"id": 22, "empresa_id": "2", "nome": "Cliente Dois", "sem_conta": True,
     "status": "ATIVO", "segmento": "Padaria", "endereco_cidade": "Pinhais",
     "interesse_credito": "Expansão", "origem_prospeccao": "Site",
     "valor_credito_pretendido": 2000, "usa_edras": True,
     "usa_erp": False, "aceita_ofertas_lgpd": False},
]
PARCEIROS = [
    {"id": 31, "empresa_id": "1", "tipo": "PAY", "nome": "Parc Um",
     "ativo": True, "carteira_liberada": False, "total_acessos": 0},
    {"id": 32, "empresa_id": "2", "tipo": "INVESTIMENTOS",
     "nome": "Parc Dois", "ativo": True, "carteira_liberada": False,
     "total_acessos": 0},
]


class CurFake:
    def __init__(self):
        self._rows = []
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        params = list(params or [])
        s = " ".join(sql.split())
        self._rows = []
        self.rowcount = 0
        if "to_regclass" in s:
            self._rows = [{"reg": "x", "exists": True}]
        elif s.startswith(("ALTER TABLE", "CREATE TABLE")) \
                or "pg_advisory_xact_lock" in s:
            pass
        elif "information_schema.columns" in s:
            cols = {"id", "nome", "razao_social", "created_at",
                    "score", "risco", "criado_em"}
            self._rows = [{"column_name": c} for c in cols]
            if "LIMIT 1" in s:
                self._rows = [{"?column?": 1}]
        elif "SELECT senha_hash FROM public.usuarios" in s:
            self._rows = [{"senha_hash": HASH}]
        elif "COUNT(*) AS total FROM public.empresas" in s:
            self._rows = [{"total": 250}]
        elif "FROM public.empresas" in s:
            linhas = [dict(e) for e in EMPRESAS]
            if len(params) == 2:
                limite, offset = params
                linhas = linhas[offset:offset + limite]
            self._rows = linhas
        elif "FROM public.parceiros_edras p" in s:
            linhas = [dict(p, total_clientes=0, total_ofertas=0,
                           ultima_oferta_em=None) for p in PARCEIROS]
            if params:
                linhas = [p for p in linhas
                          if str(p["empresa_id"]) == str(params[0])]
            self._rows = linhas
        elif "SELECT empresa_id FROM public.parceiros_edras" in s:
            linhas = [p for p in PARCEIROS if p["id"] == params[0]]
            if len(params) > 1:
                linhas = [p for p in linhas
                          if str(p["empresa_id"]) == str(params[1])]
            self._rows = [{"empresa_id": p["empresa_id"]} for p in linhas]
        elif s.startswith("UPDATE public.parceiros_edras"):
            for p in PARCEIROS:
                if p["id"] == params[1] \
                        and str(p["empresa_id"]) == str(params[2]):
                    if "carteira_liberada" in s:
                        p["carteira_liberada"] = params[0]
                    if "SET ativo" in s:
                        p["ativo"] = params[0]
                    self._rows = [{"id": p["id"],
                                   "usuario_id": p.get("usuario_id")}]
                    self.rowcount = 1
        elif "FROM public.clientes_consultoria" in s:
            linhas = [dict(c, origem="CADASTRO_MANUAL", score=None,
                           risco=None, cadastrado_em=None,
                           carteira_id=None, carteira_nome=None)
                      for c in CLIENTES]
            if "sem_conta" in s and "COALESCE" in s:
                linhas = [c for c in linhas if c.get("sem_conta")]
            # filtro de empresa quando o SQL traz o placeholder
            if ("empresa_id::text = %s" in s
                    or "empresa_id::text=%s" in s) and params:
                linhas = [c for c in linhas
                          if str(c["empresa_id"]) == str(params[-1])]
            if "COUNT(*)" in s:
                self._rows = [{"total": len(linhas)}]
            else:
                self._rows = linhas
        elif "FROM public.carteiras_clientes" in s:
            self._rows = []
        elif "FROM public.leads_site" in s:
            self._rows = []
        elif "FROM public.ponte_erp_vinculos" in s:
            self._rows = []
        elif "FROM public.configuracoes_sistema" in s:
            self._rows = []
        else:
            self._rows = []

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class ConnFake:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def cursor(self):
        return CurFake()

    def commit(self):
        pass

    def rollback(self):
        pass


for modulo in (rp, rpar, rc):
    modulo.get_db = lambda: ConnFake()

app = Flask(__name__)
app.secret_key = secrets.token_urlsafe(16)
app.register_blueprint(rp.planejamento_bp)
app.register_blueprint(rpar.parceiros_bp)
app.register_blueprint(ag.admin_geral_bp)
app.register_blueprint(rc.consultoria_bp)
app.config["GET_DB"] = lambda: ConnFake()


def auth_fake(fn):
    @wraps(fn)
    def wrapper(*a, **k):
        role = request.headers.get("X-Test-Role", "SUPERADMIN")
        if role == "SEM-LOGIN":
            return jsonify({"erro": "Sessão necessária."}), 401
        empresa = request.headers.get("X-Test-Empresa", "")
        request.usuario_ctx = {
            "role": role, "email": "adm@exemplo.com",
            "empresa_id": empresa or None, "usuario_id": "1"}
        return fn(*a, **k)
    return wrapper


def admin_fake(fn):
    @wraps(fn)
    def wrapper(*a, **k):
        role = request.headers.get("X-Test-Role", "SUPERADMIN")
        if role == "SEM-LOGIN":
            return jsonify({"erro": "Não autenticado"}), 401
        if role not in ("ADMIN", "SUPERADMIN", "CONSULTOR"):
            return jsonify({"erro": "Acesso restrito"}), 403
        request.usuario_ctx = {"role": role, "email": "adm@exemplo.com",
                               "empresa_id": None, "usuario_id": "1"}
        return fn(*a, **k)
    return wrapper


app.config["LOGIN_REQUIRED_API"] = auth_fake
app.config["ADMIN_REQUIRED_API"] = admin_fake
http = app.test_client()
MASTER = {"X-Test-Role": "SUPERADMIN"}                 # sem empresa
ADMIN1 = {"X-Test-Role": "ADMIN", "X-Test-Empresa": "1"}
CONSULTOR = {"X-Test-Role": "CONSULTOR", "X-Test-Empresa": "1"}

# --- 1) mapa consolidado -----------------------------------------------------
r = http.get("/api/planejamento/clientes-sem-conta", headers=MASTER)
d = r.get_json() or {}
nomes = sorted(c["nome"] for c in d.get("clientes", []))
check("master sem empresa vê mapa das duas empresas",
      r.status_code == 200 and nomes == ["Cliente Dois", "Cliente Um"]
      and d.get("escopo") == "todas", f"{r.status_code} {nomes}")
check("mapa traz empresa em cada linha + seletor de empresas",
      all(c.get("empresa_nome") for c in d.get("clientes", []))
      and len(d.get("empresas", [])) == 2)
check("mapa resumo total real + por_empresa",
      (d.get("resumo") or {}).get("total") == 2
      and len((d.get("resumo") or {}).get("por_empresa", [])) == 2)
r = http.get("/api/planejamento/clientes-sem-conta?empresa_id=2",
             headers=MASTER)
d = r.get_json() or {}
check("master com empresa pedida vê só ela",
      [c["nome"] for c in d.get("clientes", [])] == ["Cliente Dois"])
r = http.get("/api/planejamento/clientes-sem-conta?limite=1",
             headers=MASTER)
d = r.get_json() or {}
check("mapa paginado: total real 2, exibido 1, tem_mais",
      (d.get("resumo") or {}).get("total") == 2
      and len(d.get("clientes", [])) == 1
      and (d.get("resumo") or {}).get("tem_mais") is True)
r = http.get("/api/planejamento/clientes-sem-conta", headers=ADMIN1)
d = r.get_json() or {}
check("ADMIN comum vê só a empresa dele no mapa",
      [c["nome"] for c in d.get("clientes", [])] == ["Cliente Um"])
r = http.get("/api/planejamento/clientes-sem-conta", headers=CONSULTOR)
check("CONSULTOR continua fora do mapa (403)", r.status_code == 403)

# --- clientes consultoria ----------------------------------------------------
r = http.get("/api/planejamento/clientes", headers=MASTER)
d = r.get_json() or {}
check("master vê clientes consultoria das duas empresas",
      r.status_code == 200 and d.get("total") == 2
      and len(d.get("clientes", [])) == 2)
r = http.get("/api/planejamento/clientes", headers=ADMIN1)
d = r.get_json() or {}
check("ADMIN comum vê só os clientes da empresa dele",
      d.get("total") == 1
      and d["clientes"][0]["nome"] == "Cliente Um")
r = http.get("/api/planejamento/carteira-clientes", headers=MASTER)
d = r.get_json() or {}
check("master vê carteira-clientes consolidada",
      r.status_code == 200 and d.get("total") == 2)

# --- 2) parceiros ------------------------------------------------------------
r = http.get("/api/parceiros", headers=MASTER)
d = r.get_json() or {}
check("master sem empresa vê parceiros das duas (não lista vazia)",
      r.status_code == 200 and len(d.get("parceiros", [])) == 2
      and d.get("total_clientes") == 2
      and all(p.get("empresa_nome") for p in d["parceiros"]),
      f"{r.status_code} {d}")
r = http.get("/api/parceiros", headers=ADMIN1)
d = r.get_json() or {}
check("ADMIN comum vê só parceiros/clientes da empresa dele",
      len(d.get("parceiros", [])) == 1
      and d["parceiros"][0]["nome"] == "Parc Um"
      and d.get("total_clientes") == 1)
H = {"X-Confirm-Password": SENHA}
r = http.post("/api/parceiros/32/liberar", headers={**MASTER, **H},
              json={"liberar": True})
check("master libera carteira de parceiro de outra empresa",
      r.status_code == 200, str(r.status_code))
r = http.post("/api/parceiros/32/liberar", headers={**ADMIN1, **H},
              json={"liberar": True})
check("ADMIN comum não alcança parceiro de outra empresa (404)",
      r.status_code == 404, str(r.status_code))

# --- 3) total real empresas --------------------------------------------------
visao = ag.montar_visao(
    EMPRESAS, 2, {}, [], None, {}, {}, {},
    {"empresas": True, "leads": True, "diagnosticos": True},
    total_empresas=250, limite=2, offset=0)
check("Admin Geral: total real 250 com lista paginada",
      visao["resumo"]["empresas"] == 250
      and visao["empresas"]["total"] == 250
      and visao["empresas"]["exibidas"] == 2
      and visao["empresas"]["tem_mais"] is True)
r = http.get("/api/admin/ecossistema?limite=1", headers=MASTER)
d = r.get_json() or {}
check("ecossistema endpoint: total real + paginação honesta",
      r.status_code == 200
      and (d.get("empresas") or {}).get("total") == 250
      and (d.get("empresas") or {}).get("exibidas") == 1
      and (d.get("empresas") or {}).get("tem_mais") is True,
      f"{r.status_code} {str(d)[:200]}")


class EngineFake:
    def __init__(self, conn, emp_id, ini, fim):
        pass

    def executar_diagnostico_360(self):
        return {"receita_bruta": 0, "margem_liquida": 0,
                "score_geral": 0,
                "open_finance": {"cet_medio_am": 0,
                                 "saldo_consolidado": 0},
                "ecac": {"total_debitos_abertos": 0,
                         "status_cnd": "REGULAR"}}


rc.DiagnosticoEngine = EngineFake
r = http.get("/api/admin/carteira-360?limite=1", headers=MASTER)
d = r.get_json() or {}
check("Carteira 360: total real 250, exibida 1, tem_mais",
      r.status_code == 200 and d.get("total_empresas") == 250
      and d.get("exibidas") == 1 and d.get("tem_mais") is True,
      f"{r.status_code} {str(d)[:200]}")

print(f"\n{len(FALHAS)} falha(s)")
sys.exit(1 if FALHAS else 0)
