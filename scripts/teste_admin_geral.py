"""Testes locais do Administrador Geral / Ecossistema LcA Dash AI.

Sem banco/rede reais: Flask de verdade, cursor falso e estado da
ponte falso. Cobre vazio honesto (nenhum número inventado),
permissões (sem login 401, cliente 403, ADMIN/SUPERADMIN/CONSULTOR
200), ponte ligada só com opt-in confirmado, revogado/desligado
fail-closed escondendo o score da ponte, sem vínculo sem chamar o
ERP, leads por status, visitas reaproveitadas, score inválido virando
"sem dados" e o cap do registro mínimo de diagnósticos.

Rodar: python3 scripts/teste_admin_geral.py
"""

import json
import os
import sys
from datetime import datetime, timezone
from functools import wraps

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, jsonify, request  # noqa: E402

from routes import routes_admin_geral as ag  # noqa: E402
from routes import routes_ponte_erp as ponte  # noqa: E402
from routes.routes_admin_geral import admin_geral_bp  # noqa: E402

FALHAS = []


def check(nome, condicao, detalhe=""):
    print(("OK   " if condicao else "FALHA ") + nome
          + ("" if condicao else f" :: {detalhe}"))
    if not condicao:
        FALHAS.append(nome)


# --- Banco falso -------------------------------------------------------------
class CursorFake:
    def __init__(self, estado):
        self.estado = estado
        self._rows = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        e = self.estado
        sql_norm = " ".join(sql.split())
        if "to_regclass" in sql_norm:
            alvo = params[0] if params else sql_norm.split("'")[1]
            tabela = alvo.split(".")[-1]
            self._rows = [{"reg": tabela if tabela in e["tabelas"] else None}]
        elif "information_schema.columns" in sql_norm:
            self._rows = [{"?column?": 1}] if e.get("created_at") else []
        elif "COUNT(*) AS total FROM public.empresas" in sql_norm:
            self._rows = [{"total": e.get("total_empresas",
                                          len(e["empresas"]))}]
        elif "FROM public.empresas" in sql_norm:
            linhas = list(e["empresas"])
            if params and len(params) == 2:  # LIMIT/OFFSET
                limite, offset = params
                linhas = linhas[offset:offset + limite]
            self._rows = linhas
        elif "COUNT(*) AS total FROM public.clientes_consultoria" in sql_norm:
            self._rows = [{"total": e["clientes"]}]
        elif "FROM public.leads_site" in sql_norm:
            self._rows = [{"status": s, "total": n}
                          for s, n in e["leads"].items()]
        elif "FROM public.ponte_erp_vinculos" in sql_norm:
            self._rows = [{"empresa_id": k, "erp_empresa_id": v}
                          for k, v in e["vinculos"].items()]
        elif "FROM public.configuracoes_sistema" in sql_norm:
            valor = e["config"].get(params[0])
            self._rows = [{"valor": valor}] if valor else []
        elif "INSERT INTO public.configuracoes_sistema" in sql_norm:
            e["config"][params[0]] = params[1]
            self._rows = []
        else:  # DDL, advisory lock etc.
            self._rows = []

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class ConnFake:
    def __init__(self, estado):
        self.estado = estado

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def cursor(self):
        return CursorFake(self.estado)

    def commit(self):
        pass


def estado_vazio():
    return {
        "tabelas": {"empresas", "clientes_consultoria", "leads_site",
                    "ponte_erp_vinculos"},
        "created_at": True,
        "empresas": [], "clientes": 0, "leads": {}, "vinculos": {},
        "config": {},
    }


def montar_app(estado):
    app = Flask(__name__)
    app.config["GET_DB"] = lambda: ConnFake(estado)

    def admin_required_api(fn):
        # Mesmo contrato do app.py: sem login 401, papel fora de
        # ADMIN/SUPERADMIN/CONSULTOR 403.
        @wraps(fn)
        def wrapper(*args, **kwargs):
            papel = request.headers.get("X-Role")
            if not papel:
                return jsonify({"erro": "Não autenticado"}), 401
            if papel.upper() not in {"ADMIN", "SUPERADMIN", "CONSULTOR"}:
                return jsonify({"erro": "Acesso restrito"}), 403
            return fn(*args, **kwargs)
        return wrapper

    app.config["ADMIN_REQUIRED_API"] = admin_required_api
    app.register_blueprint(admin_geral_bp)
    return app.test_client()


AGORA = datetime.now(timezone.utc).isoformat()
DIAG_PONTE = {"em": AGORA, "fonte": "ponte_erp", "erp_empresa_id": 2,
              "empresa_id": None, "empresa_nome": "Empresa Dois",
              "score": 87.6}
DIAG_EDRAS = {"em": AGORA, "fonte": "edras_360", "erp_empresa_id": None,
              "empresa_id": "emp-1", "empresa_nome": None, "score": 72.0}

# --- Vazio honesto + permissões ---------------------------------------------
estado = estado_vazio()
cliente = montar_app(estado)
r = cliente.get("/api/admin/ecossistema")
check("sem login = 401", r.status_code == 401, r.status_code)
r = cliente.get("/api/admin/ecossistema", headers={"X-Role": "CLIENTE"})
check("cliente/usuário comum = 403 sem acesso", r.status_code == 403,
      r.status_code)
for papel in ("ADMIN", "SUPERADMIN", "CONSULTOR"):
    r = cliente.get("/api/admin/ecossistema", headers={"X-Role": papel})
    check(f"{papel} = 200", r.status_code == 200, r.status_code)
d = r.get_json()
check("vazio: totais 0 sem número inventado",
      d["resumo"]["empresas"] == 0 and d["resumo"]["leads"] == 0
      and d["resumo"]["diagnosticos_registrados"] == 0
      and d["resumo"]["visitas_hoje"] == 0
      and d["empresas"]["lista"] == []
      and d["diagnosticos"]["ultimos"] == [], d["resumo"])
check("vazio: leads por status todos 0",
      d["leads"]["por_status"] == {"NOVO": 0, "CONTATADO": 0,
                                   "CONVERTIDO": 0, "DESCARTADO": 0},
      d["leads"])

# --- Ponte ligada com opt-in ativo -------------------------------------------
estado = estado_vazio()
estado["empresas"] = [{"id": "emp-1", "nome": "Empresa Um"},
                      {"id": "emp-2", "nome": "Empresa Sem Vínculo"}]
estado["clientes"] = 3
estado["leads"] = {"NOVO": 2, "CONVERTIDO": 1, "ESTRANHO": 1}
estado["vinculos"] = {"emp-1": 2}
estado["config"][ag.CHAVE_DIAGNOSTICOS] = json.dumps([DIAG_EDRAS, DIAG_PONTE])
estado["config"]["visitas_publicas_v1"] = json.dumps(
    [{"em": AGORA, "pagina": "/", "origem": "direto",
      "dispositivo": "desktop"}])
chamadas = []
ponte.consultar_estado_erp = lambda erp_id: (
    chamadas.append(erp_id) or ponte._estado(True, "ligado"))
cliente = montar_app(estado)
d = cliente.get("/api/admin/ecossistema",
                headers={"X-Role": "ADMIN"}).get_json()
emp1, emp2 = d["empresas"]["lista"]
check("ligada: resumo empresas/clientes/leads/diagnósticos/visitas",
      d["resumo"]["empresas"] == 2
      and d["resumo"]["clientes_consultoria"] == 3
      and d["resumo"]["leads"] == 4
      and d["resumo"]["diagnosticos_registrados"] == 2
      and d["resumo"]["visitas_hoje"] == 1
      and d["visitas"]["ultimos_30_dias"] == 1, d["resumo"])
check("ligada: leads por status + status desconhecido não some",
      d["leads"]["por_status"]["NOVO"] == 2
      and d["leads"]["por_status"]["CONVERTIDO"] == 1
      and d["leads"]["por_status"]["ESTRANHO"] == 1, d["leads"])
check("ligada: empresa vinculada ligada com código ERP",
      emp1["erp_empresa_id"] == 2 and emp1["ponte"]["ligado"] is True
      and emp1["ponte"]["motivo"] == "ligado", emp1)
check("ligada: último diagnóstico/score da ponte aparece",
      emp1["ultimo_diagnostico"]["score"] == 87.6
      and emp1["ultimo_diagnostico"]["fonte"] == "ponte_erp", emp1)
check("sem vínculo: motivo sem_vinculo e sem score",
      emp2["ponte"]["motivo"] == "sem_vinculo"
      and emp2["ponte"]["ligado"] is False
      and emp2["ultimo_diagnostico"] is None, emp2)
check("sem vínculo: ERP só consultado pelo código vinculado",
      chamadas == [2], chamadas)
check("ligada: últimos diagnósticos com empresa/data/score",
      len(d["diagnosticos"]["ultimos"]) == 2
      and d["diagnosticos"]["ultimos"][0]["empresa"] in
      ("Empresa Dois", "Empresa Um"), d["diagnosticos"])

# --- Revogado/desligado: fail-closed, score da ponte some --------------------
ponte.consultar_estado_erp = lambda erp_id: ponte._estado(
    False, "nao_autorizado")
d = cliente.get("/api/admin/ecossistema",
                headers={"X-Role": "ADMIN"}).get_json()
emp1 = d["empresas"]["lista"][0]
check("revogado: ponte desligada fail-closed",
      emp1["ponte"]["ligado"] is False
      and emp1["ponte"]["motivo"] == "nao_autorizado"
      and d["resumo"]["ponte_ligadas"] == 0
      and d["resumo"]["ponte_desligadas"] == 1, emp1)
check("revogado: score da ponte não aparece (sem número velho)",
      all(u["fonte"] != "ponte_erp"
          for u in d["diagnosticos"]["ultimos"])
      and (emp1["ultimo_diagnostico"] is None
           or emp1["ultimo_diagnostico"]["fonte"] == "edras_360"), d)
check("revogado: total registrado continua contando o metadado",
      d["diagnosticos"]["total_registrados"] == 2, d["diagnosticos"])

# ERP fora do ar também desliga (estado do selo já é fail-closed).
ponte.consultar_estado_erp = lambda erp_id: ponte._estado(
    False, "erp_inacessivel")
d = cliente.get("/api/admin/ecossistema",
                headers={"X-Role": "CONSULTOR"}).get_json()
check("ERP fora do ar: desligada com motivo claro",
      d["empresas"]["lista"][0]["ponte"]["motivo"] == "erp_inacessivel", d)

# --- Registro mínimo: score inválido e cap ------------------------------------
for invalido in ("90", True, 150, -1, None, float("nan")):
    reg = ag.montar_registro_diagnostico("ponte_erp", invalido,
                                         erp_empresa_id=2)
    check(f"score inválido {invalido!r} vira sem dados (null)",
          reg["score"] is None, reg)
reg = ag.montar_registro_diagnostico("ponte_erp", 87.654, erp_empresa_id=2,
                                     empresa_nome="  Empresa Dois  ")
check("score válido arredonda 1 casa e nome é aparado",
      reg["score"] == 87.7 and reg["empresa_nome"] == "Empresa Dois", reg)

estado = estado_vazio()
antigos = [dict(DIAG_EDRAS, empresa_nome=f"E{i}")
           for i in range(ag.CAP_DIAGNOSTICOS)]
estado["config"][ag.CHAVE_DIAGNOSTICOS] = json.dumps(antigos)
total = ag.registrar_diagnostico(
    lambda: ConnFake(estado),
    ag.montar_registro_diagnostico("edras_360", 50.0, empresa_id="emp-9"))
gravados = json.loads(estado["config"][ag.CHAVE_DIAGNOSTICOS])
check("registro com cap: não passa de 500 e o mais antigo sai",
      total == ag.CAP_DIAGNOSTICOS
      and gravados[-1]["empresa_id"] == "emp-9"
      and gravados[0]["empresa_nome"] == "E1", total)

# --- Tela e i18n ---------------------------------------------------------------
raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
admin_html = open(os.path.join(raiz, "static/admin.html"),
                  encoding="utf-8").read()
i18n = open(os.path.join(raiz, "static/i18n.js"), encoding="utf-8").read()
check("admin: card Administrador Geral + fetch do endpoint + notranslate",
      'id="card-admin-geral"' in admin_html
      and "/api/admin/ecossistema" in admin_html
      and "carregarAdminGeral()" in admin_html
      and 'class="notranslate"' in admin_html)
check("admin: card de visitas existente intacto",
      'id="visitas-hoje"' in admin_html
      and "/api/admin/visitas" in admin_html)
check("i18n: título do card em EN e ES",
      "General Administrator — LcA Dash AI Ecosystem" in i18n
      and "Administrador General — Ecosistema LcA Dash AI" in i18n)

print(f"\n{len(FALHAS)} falha(s)" if FALHAS else "\nTudo OK")
sys.exit(1 if FALHAS else 0)
