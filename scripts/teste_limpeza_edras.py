"""Testes da limpeza segura do EDRAS (só master, com senha).

Banco falso em memória, sem rede e sem dado real. Cobre o inventário
confirmado em 22/12/2026 (13 empresas; ficam Leandro/LcAdvisory,
Maria/Mercado Exemplo, Casa de Assados e Empresa Teste Ltda — a
'Empresa Teste LTDA' em caixa alta sai), permissões, confirmação,
senha, inventário desatualizado, cascata, backup sem segredo,
conferência pós-limpeza e idempotência.

Rodar: python3 scripts/teste_limpeza_edras.py
"""

import copy
import json
import os
import re
import sys
from functools import wraps

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, jsonify, request  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

from routes import routes_admin_geral as ag  # noqa: E402
from routes.routes_admin_geral import admin_geral_bp  # noqa: E402

FALHAS = []


def check(nome, condicao, detalhe=""):
    print(("OK   " if condicao else "FALHA ") + nome
          + ("" if condicao else f" :: {detalhe}"))
    if not condicao:
        FALHAS.append(nome)


class CursorFake:
    def __init__(self, estado):
        self.estado = estado
        self._rows = []
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def _where(self, sql):
        m = re.search(r"\bWHERE\b(.+)$", sql, re.I)
        return m.group(1).strip() if m else ""

    def _casa(self, row, where, params):
        if not where:
            return True
        condicoes = re.split(r"\s+OR\s+", where, flags=re.I)
        for condicao, valores in zip(condicoes, params or []):
            m = re.match(
                r'(?:LOWER\("(\w+)"\)|"?(\w+)"?(?:::text)?)\s*=\s*ANY\(%s\)',
                condicao.strip(), re.I)
            if m:
                coluna = m.group(1) or m.group(2)
                valor = row.get(coluna)
                if m.group(1):
                    valor = str(valor or "").lower()
                else:
                    valor = "" if valor is None else str(valor)
                if valor in {str(v) for v in valores}:
                    return True
                continue
            m = re.match(r'"?(\w+)"?(?:::text)?\s*=\s*%s', condicao.strip())
            if m and str(row.get(m.group(1))) == str(valores):
                return True
        return False

    def execute(self, sql, params=None):
        e = self.estado
        sql_norm = " ".join(sql.split())
        self._rows = []
        self.rowcount = 0
        if "information_schema.columns" in sql_norm:
            self._rows = [
                {"table_name": tabela, "column_name": coluna}
                for tabela, colunas in e["schema"].items()
                for coluna in colunas]
            return
        if "information_schema.table_constraints" in sql_norm:
            self._rows = []
            return
        if "pg_advisory_xact_lock" in sql_norm or \
                sql_norm.startswith("CREATE TABLE"):
            return
        if "INSERT INTO public.configuracoes_sistema" in sql_norm:
            e["config"][params[0]] = params[1]
            self.rowcount = 1
            return
        if "FROM public.configuracoes_sistema" in sql_norm:
            valor = e["config"].get(params[0])
            self._rows = [{"valor": valor}] if valor else []
            return
        if "SELECT senha_hash FROM public.usuarios" in sql_norm:
            for usr in e["tabelas"]["usuarios"]:
                if "LOWER(email)" in sql_norm:
                    casa = str(usr.get("email") or "").lower() == params[0]
                else:
                    casa = str(usr.get("id")) == str(params[0])
                if casa:
                    self._rows = [{"senha_hash": usr.get("senha_hash")}]
                    break
            return

        m = re.match(
            r'(SELECT|DELETE FROM|UPDATE)\s+(?:.+?\s+FROM\s+)?'
            r'public\."?(\w+)"?(.*)$', sql_norm, re.I)
        if not m:
            raise AssertionError(f"SQL não suportado no fake: {sql_norm}")
        operacao, tabela, resto = m.group(1).upper(), m.group(2), m.group(3)
        linhas = e["tabelas"].setdefault(tabela, [])
        where = self._where(sql_norm)
        # Params do WHERE são os últimos; UPDATE tem params do SET antes.
        qtd_where = len(re.findall(r"%s", where))
        params_where = list(params or [])[-qtd_where:] if qtd_where else []
        selecionadas = [r for r in linhas
                        if self._casa(r, where, params_where)]

        if operacao == "SELECT":
            if "COUNT(*) AS total" in sql_norm:
                self._rows = [{"total": len(selecionadas)}]
                return
            if "id::text AS id" in sql_norm:
                self._rows = [{"id": str(r.get("id"))}
                              for r in selecionadas]
                return
            trecho = re.search(r"SELECT (.+?) FROM public\.", sql_norm).group(1)
            colunas = []
            for parte in trecho.split(","):
                parte = parte.strip()
                alias = re.search(r'AS "?(\w+)"?$', parte, re.I)
                simples = re.match(r'"?(\w+)"?$', parte)
                colunas.append(alias.group(1) if alias
                               else simples.group(1))
            self._rows = [{c: copy.deepcopy(r.get(c)) for c in colunas}
                          for r in selecionadas]
            return
        if operacao == "DELETE FROM":
            ids = {id(r) for r in selecionadas}
            e["tabelas"][tabela] = [r for r in linhas if id(r) not in ids]
            self.rowcount = len(selecionadas)
            return
        if operacao == "UPDATE":
            set_trecho = re.search(r"\bSET\b(.+?)\bWHERE\b", sql_norm,
                                   re.I).group(1)
            atribuicoes = [a.strip() for a in set_trecho.split(",")]
            params_set = list(params or [])[:len(params or []) - qtd_where]
            indice = 0
            for row in selecionadas:
                for atribuicao in atribuicoes:
                    coluna = re.match(r'"?(\w+)"?\s*=', atribuicao).group(1)
                    if re.search(r"=\s*NULL$", atribuicao, re.I):
                        row[coluna] = None
                    else:
                        row[coluna] = params_set[indice]
                        indice += 1
                indice = 0
            self.rowcount = len(selecionadas)
            return

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class ConnFake:
    def __init__(self, estado):
        self.estado = estado
        self.snapshot = copy.deepcopy(estado)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def cursor(self):
        return CursorFake(self.estado)

    def commit(self):
        self.snapshot = copy.deepcopy(self.estado)

    def rollback(self):
        self.estado.clear()
        self.estado.update(copy.deepcopy(self.snapshot))


def estado_inicial():
    empresas = [
        (1, "Aut"), (2, "Condomínio flores"),
        (3, "Mercado Exemplo Ltda"), (4, "Teste Login EDRAS"),
        (5, "Empresa Teste Ficticia e1fb3cb7"),
        (6, "Empresa Teste 2FA Descartavel 1797178179"),
        (7, "Empresa Teste Pix Ltda"), (8, "Empresa Teste Ltda"),
        (9, "Empresa Teste Antecipado LTDA"), (10, "Empresa Teste LTDA"),
        (11, "LcAdvisory"),
        (12, "Transportes & Logística Sul Paraná Ltda"),
        (13, "Casa de Assados & Mercearia Parque da Fonte Ltda"),
    ]
    tabelas = {
        "empresas": [{"id": i, "nome": nome, "razao_social": None,
                      "cnpj": None, "created_at": "2026-12-22T10:00:00",
                      "criada_em": None} for i, nome in empresas],
        "clientes_consultoria": [
            {"id": 6, "nome": "Maria Silva",
             "email": "maria.silva@mercadoexemplo.com.br",
             "empresa_id": "11", "usuario_id": "102", "carteira_id": 50,
             "status": "ATIVO", "criado_em": "2026-12-15T10:00:00"},
            {"id": 7, "nome": "LEANDRO ALBUQUERQUE PORTES CANUTO",
             "email": "leandro@lcadvisory.com.br",
             "empresa_id": "11", "usuario_id": "101", "carteira_id": 51,
             "status": "ATIVO", "criado_em": "2026-12-16T10:00:00"},
            {"id": 8, "nome": "Cliente Teste Apagar",
             "email": "cliente-teste@example.com",
             "empresa_id": "1", "usuario_id": "103", "carteira_id": None,
             "status": "ATIVO", "criado_em": "2026-12-22T10:00:00"},
        ],
        "leads_site": [
            {"id": 1, "nome": "Maria Silva",
             "email": "maria.silva@mercadoexemplo.com.br",
             "empresa": "Mercado Exemplo", "empresa_id": "3",
             "convertido_cliente_id": 6, "status": "CONVERTIDO",
             "origem": "SITE_PUBLICO", "criado_em": "2026-12-15T10:00:00"},
            {"id": 2, "nome": "Leandro Albuquerque Portes Canuto",
             "email": "leandro.canuto@lcadvisory.com.br",
             "empresa": "Condomínio flores", "empresa_id": "2",
             "convertido_cliente_id": 7, "status": "CONVERTIDO",
             "origem": "SITE_PUBLICO", "criado_em": "2026-12-16T10:00:00"},
            {"id": 3, "nome": "Lead Teste Apagar",
             "email": "lead-teste@example.com", "empresa": "Aut",
             "empresa_id": "1", "convertido_cliente_id": 8,
             "status": "NOVO", "origem": "SITE_PUBLICO",
             "criado_em": "2026-12-22T10:00:00"},
        ],
        "usuarios": [
            {"id": 101, "nome": "Leandro Albuquerque Portes Canuto",
             "email": "leandro@lcadvisory.com.br", "empresa_id": "11",
             "perfil": "SUPERADMIN", "role": None, "ativo": True,
             "criado_em": None, "created_at": None,
             "senha_hash": generate_password_hash("senha-master-teste")},
            {"id": 102, "nome": "Maria Silva",
             "email": "maria.silva@mercadoexemplo.com.br",
             "empresa_id": "3", "perfil": "ADMIN_CLIENTE", "role": None,
             "ativo": True, "criado_em": None, "created_at": None,
             "senha_hash": generate_password_hash("senha-maria-teste")},
            {"id": 103, "nome": "Usuário Aut",
             "email": "aut@example.com", "empresa_id": "1",
             "perfil": "ADMIN_CLIENTE", "role": None, "ativo": True,
             "criado_em": None, "created_at": None,
             "senha_hash": generate_password_hash("senha-aut-teste")},
            {"id": 104, "nome": "Órfão Sem Empresa",
             "email": "orfao@example.com", "empresa_id": None,
             "perfil": "CLIENTE", "role": None, "ativo": True,
             "criado_em": None, "created_at": None,
             "senha_hash": generate_password_hash("senha-orfao-teste")},
        ],
        "recuperacao_senha": [
            {"id": 1, "email": "teste-duplicidade-e1fb3cb7@example.com",
             "usuario_id": None, "status": "PENDENTE",
             "criado_em": "2026-12-13T10:00:00"},
            {"id": 2, "email": "leandro@lcadvisory.com.br",
             "usuario_id": 101, "status": "PENDENTE",
             "criado_em": "2026-12-22T10:00:00"},
        ],
        "assinaturas": [
            {"id": 1, "empresa_id": "11"}, {"id": 2, "empresa_id": "1"}],
        "pagamentos_antecipado": [
            {"id": "p1", "assinatura_id": "2", "empresa_id": "1"}],
        "cliente_documentos": [
            {"id": 1, "cliente_id": 7, "empresa_id": "11"},
            {"id": 2, "cliente_id": 8, "empresa_id": "11"}],
        "carteiras_clientes": [
            {"id": 50, "empresa_id": "1", "nome": "Carteira Aut"},
            {"id": 51, "empresa_id": "11", "nome": "Carteira LcAdvisory"}],
        "parceiros_edras": [
            {"id": 1, "empresa_id": "1", "usuario_id": "103"}],
        "parceiro_clientes": [
            {"id": 1, "parceiro_id": 1, "cliente_id": 7,
             "empresa_id": "1"}],
        "conector_ia_chaves": [
            {"id": 1, "empresa_id": "1", "usuario_id": "103"},
            {"id": 2, "empresa_id": "11", "usuario_id": "101"}],
        "whatsapp_conversas": [
            {"telefone": "5541999990001",
             "dados": {"lead_id": 3, "empresa": "Aut"}},
            {"telefone": "5541999990002",
             "dados": {"lead_id": 2, "empresa": "LcAdvisory",
                       "nome": "Leandro Canuto"}}],
        "configuracoes_sistema": [],
    }
    schema = {}
    for tabela, linhas in tabelas.items():
        colunas = set()
        for linha in linhas:
            colunas.update(linha.keys())
        schema[tabela] = colunas
    schema["configuracoes_sistema"] = {"chave", "valor", "atualizado_em"}
    diagnosticos = [
        {"em": "2026-12-22T10:00:00+00:00", "fonte": "edras_360",
         "empresa_id": "11", "empresa_nome": "LcAdvisory", "score": 80},
        {"em": "2026-12-22T11:00:00+00:00", "fonte": "edras_360",
         "empresa_id": "1", "empresa_nome": "Aut", "score": 10},
    ]
    return {"tabelas": tabelas, "schema": schema,
            "config": {ag.CHAVE_DIAGNOSTICOS: json.dumps(diagnosticos)}}


def montar_app(estado):
    app = Flask(__name__)
    app.config["GET_DB"] = lambda: ConnFake(estado)

    def admin_required_api(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            papel = request.headers.get("X-Role")
            if not papel:
                return jsonify({"erro": "Não autenticado"}), 401
            if papel.upper() not in {"ADMIN", "SUPERADMIN", "CONSULTOR"}:
                return jsonify({"erro": "Acesso restrito"}), 403
            request.usuario_ctx = {
                "usuario_id": request.headers.get("X-User-Id", "101"),
                "email": request.headers.get(
                    "X-Email", "leandro@lcadvisory.com.br"),
                "role": papel.upper(),
                "empresa_id": "11",
            }
            return fn(*args, **kwargs)
        return wrapper

    app.config["ADMIN_REQUIRED_API"] = admin_required_api
    app.register_blueprint(admin_geral_bp)
    return app.test_client()


MASTER = {"X-Role": "SUPERADMIN"}
estado = estado_inicial()
cliente = montar_app(estado)

r = cliente.get("/api/admin/limpeza-edras/inventario")
check("sem login = 401", r.status_code == 401, r.status_code)
for papel in ("ADMIN", "CONSULTOR", "CLIENTE"):
    r = cliente.get("/api/admin/limpeza-edras/inventario",
                    headers={"X-Role": papel})
    check(f"{papel} não limpa = 403", r.status_code == 403, r.status_code)

r = cliente.get("/api/admin/limpeza-edras/inventario", headers=MASTER)
check("master lê inventário = 200", r.status_code == 200, r.status_code)
inv = r.get_json()
check("inventário: ficam 4 empresas e saem 9",
      len(inv["manter"]["empresas"]) == 4
      and len(inv["apagar"]["empresas"]) == 9, inv)
nomes_ficam = {e["nome"] for e in inv["manter"]["empresas"]}
nomes_saem = {e["nome"] for e in inv["apagar"]["empresas"]}
check("Empresa Teste Ltda fica e Empresa Teste LTDA sai",
      "Empresa Teste Ltda" in nomes_ficam
      and "Empresa Teste LTDA" in nomes_saem, (nomes_ficam, nomes_saem))
check("inventário: Leandro/Maria ficam, teste sai",
      {c["nome"] for c in inv["manter"]["clientes"]}
      == {"LEANDRO ALBUQUERQUE PORTES CANUTO", "Maria Silva"}
      and len(inv["apagar"]["clientes"]) == 1
      and len(inv["apagar"]["leads"]) == 1, inv)
check("inventário: diagnóstico/recuperação de teste saem",
      inv["apagar"]["diagnosticos"] == 1
      and len(inv["apagar"]["recuperacoes"]) == 1, inv)

corpo = {"confirmacao": "LIMPAR", "inventario_hash": inv["inventario_hash"]}
r = cliente.post("/api/admin/limpeza-edras/executar", headers={
    **MASTER, "X-Confirm-Password": "senha-master-teste"}, json=corpo)
check("confirmação errada = 400 e nada apaga",
      r.status_code == 400
      and len(estado["tabelas"]["empresas"]) == 13, r.status_code)

corpo["confirmacao"] = "LIMPAR EDRAS"
r = cliente.post("/api/admin/limpeza-edras/executar", headers={
    **MASTER, "X-Confirm-Password": "errada"}, json=corpo)
check("senha errada = 403 e nada apaga",
      r.status_code == 403
      and len(estado["tabelas"]["empresas"]) == 13, r.status_code)

corpo["inventario_hash"] = "0" * 64
r = cliente.post("/api/admin/limpeza-edras/executar", headers={
    **MASTER, "X-Confirm-Password": "senha-master-teste"}, json=corpo)
check("inventário desatualizado = 409 e nada apaga",
      r.status_code == 409
      and len(estado["tabelas"]["empresas"]) == 13, r.status_code)

corpo["inventario_hash"] = inv["inventario_hash"]
r = cliente.post("/api/admin/limpeza-edras/executar", headers={
    **MASTER, "X-Confirm-Password": "senha-master-teste"}, json=corpo)
check("execução master com senha = 200", r.status_code == 200,
      (r.status_code, r.get_json()))
d = r.get_json()
check("restaram 4 empresas, 2 clientes e 2 leads",
      d["restaram"]["empresas"] == 4 and d["restaram"]["clientes"] == 2
      and d["restaram"]["leads"] == 2, d)
check("mantidos conferidos na resposta",
      set(d["mantidos"]["clientes"]) == {"LEANDRO ALBUQUERQUE PORTES CANUTO", "Maria Silva"}
      and "Empresa Teste Ltda" in d["mantidos"]["empresas"], d)
check("cascata apagou ligados e preservou documento do Leandro",
      estado["tabelas"]["assinaturas"] == [{"id": 1, "empresa_id": "11"}]
      and estado["tabelas"]["pagamentos_antecipado"] == []
      and [x["id"] for x in estado["tabelas"]["cliente_documentos"]] == [1]
      and estado["tabelas"]["parceiro_clientes"] == []
      and len(estado["tabelas"]["conector_ia_chaves"]) == 1, estado)
check("usuário da empresa apagada saiu; master/Maria/órfão ficaram",
      {u["id"] for u in estado["tabelas"]["usuarios"]} == {101, 102, 104},
      estado["tabelas"]["usuarios"])
check("lead do Leandro preservado sem vínculo com empresa apagada",
      [l for l in estado["tabelas"]["leads_site"]
       if l["nome"] == "Leandro Albuquerque Portes Canuto"][0]["empresa_id"] is None,
      estado["tabelas"]["leads_site"])
check("cliente Maria não aponta para carteira apagada",
      [c for c in estado["tabelas"]["clientes_consultoria"]
       if c["nome"] == "Maria Silva"][0]["carteira_id"] is None,
      estado["tabelas"]["clientes_consultoria"])
check("diagnóstico e recuperação só dos mantidos",
      len(json.loads(estado["config"][ag.CHAVE_DIAGNOSTICOS])) == 1
      and [x["email"] for x in estado["tabelas"]["recuperacao_senha"]]
      == ["leandro@lcadvisory.com.br"], estado)
check("whatsapp ligado ao lead apagado saiu",
      [x["telefone"] for x in estado["tabelas"]["whatsapp_conversas"]]
      == ["5541999990002"], estado["tabelas"]["whatsapp_conversas"])
backup = estado["config"].get(d["backup_chave"], "")
check("backup do inventário guardado sem senha_hash",
      bool(backup) and "senha_hash" not in backup
      and "Empresa Teste LTDA" in backup, d.get("backup_chave"))

# Idempotência: inventário novo não tem empresa/cliente/lead para apagar.
inv2 = cliente.get("/api/admin/limpeza-edras/inventario",
                   headers=MASTER).get_json()
check("segundo inventário sem apagar empresa/cliente/lead",
      inv2["apagar"]["empresas"] == []
      and inv2["apagar"]["clientes"] == []
      and inv2["apagar"]["leads"] == [], inv2)
r = cliente.post("/api/admin/limpeza-edras/executar", headers={
    **MASTER, "X-Confirm-Password": "senha-master-teste"},
    json={"confirmacao": "LIMPAR EDRAS",
          "inventario_hash": inv2["inventario_hash"]})
check("segunda execução idempotente = 200",
      r.status_code == 200 and r.get_json()["restaram"]["empresas"] == 4,
      (r.status_code, r.get_json()))

# Mantido ausente/ambíguo recusa sem apagar.
estado2 = estado_inicial()
estado2["tabelas"]["empresas"] = [
    e for e in estado2["tabelas"]["empresas"] if e["nome"] != "LcAdvisory"]
cliente2 = montar_app(estado2)
r = cliente2.get("/api/admin/limpeza-edras/inventario", headers=MASTER)
check("mantido ausente = 409 claro",
      r.status_code == 409 and "LcAdvisory" in r.get_json()["erro"],
      (r.status_code, r.get_json()))

# Nome completo/caixa/acentos casa; ambiguo recusa sem apagar.
check("identidade nome completo normalizado",
      ag._identidade_mantida("LEANDRO ALBUQUERQUE PORTES CANUTO")
      == "leandro canuto"
      and ag._identidade_mantida("Maria Sílva") == "maria silva"
      and ag._identidade_mantida("Leandro Outro Canuto") is None
      and ag._identidade_mantida(
          "Nome Diferente", "LEANDRO.CANUTO@LCADVISORY.COM.BR")
      == "leandro canuto")
estado3 = estado_inicial()
estado3["tabelas"]["clientes_consultoria"].append(
    {"id": 99, "nome": "Leandro Canuto",
     "email": "outro@example.com", "empresa_id": "11",
     "usuario_id": None, "carteira_id": None, "status": "ATIVO",
     "criado_em": "2026-12-22T10:00:00"})
cliente3 = montar_app(estado3)
r = cliente3.get("/api/admin/limpeza-edras/inventario", headers=MASTER)
check("cliente mantido ambiguo (nome completo + duplicado) = 409",
      r.status_code == 409
      and "cliente leandro canuto: encontrados 2" in r.get_json()["erro"],
      (r.status_code, r.get_json()))

html = open(os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "static", "admin.html"),
    encoding="utf-8").read()
check("tela tem card, inventário, confirmação, senha e botão claro",
      all(trecho in html for trecho in (
          "Limpeza do EDRAS — manter só Leandro, Maria, Assados e um teste",
          "Baixar inventário", "Digite LIMPAR EDRAS para confirmar",
          'id="limpeza-senha"', "Executar limpeza do EDRAS",
          "/api/admin/limpeza-edras/inventario",
          "/api/admin/limpeza-edras/executar")), "admin.html")

check("limpeza autenticada com timeout e estado honesto",
      all(trecho in html for trecho in (
          "apiFetchComTimeout(\n          '/api/admin/limpeza-edras/inventario', {}, 25000)",
          "apiFetchComTimeout('/api/admin/limpeza-edras/executar'",
          "}, 60000)",
          "inventarioLimpezaCarregando", "limpezaExecutando",
          "mensagemErroLimpeza", "AbortError",
          "atualize o inventário e confira o que restou antes de tentar de novo",
          "Nada foi dado como limpo sem prova",
          'id="btn-atualizar-inventario-limpeza"')),
      "admin.html limpeza")
check("limpeza nao usa fetch cru sem autenticacao/timeout",
      "fetch('/api/admin/limpeza-edras/inventario')" not in html
      and "fetch('/api/admin/limpeza-edras/executar'" not in html,
      "admin.html limpeza fetch")

print()
if FALHAS:
    print(f"{len(FALHAS)} FALHA(S): {FALHAS}")
    sys.exit(1)
print("TODOS OS TESTES DA LIMPEZA DO EDRAS PASSARAM")
