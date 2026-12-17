"""Teste de mesa: cliente duplicado NEGADO (regra do dono, 17/12/2026).

Sem banco real: cursor fake em memória simula clientes_consultoria
(com empresa_id/escopo), usuarios e leads_site. Senha do ADM gerada
na hora; dados são de teste declarados (@exemplo.com).

Regra: mesmo documento (CPF/CNPJ só dígitos) OU mesmo e-mail
normalizado OU mesmo nome+e-mail (nome sem acento/caixa) dentro da
mesma empresa/escopo => 409 "já é cadastrado" nomeando o campo,
nada gravado, sem "cadastrar mesmo assim" (confirmar_duplicado é
ignorado). Nome igual sozinho NÃO bloqueia (homônimo). Outra
empresa/escopo não bloqueia nem vaza existência. Vale no cadastro
manual do ADM e na edição; na conversão de lead, cliente já
cadastrado VINCULA o lead ao cadastro existente (dono, 17/12/2026),
sem duplicar.

Rodar: python3 scripts/teste_cliente_duplicado.py
"""
import os
import re
import secrets
import sys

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
    from routes import routes_planejamento as rp
    from routes.routes_planejamento import planejamento_bp
except ImportError as e:
    print(f"(rotas puladas sem dependências: {e})")
    sys.exit(0)

SENHA_ADM = secrets.token_urlsafe(18)
HASH_ADM = generate_password_hash(SENHA_ADM)
ESTADO = {"clientes": [], "leads": [], "seq": 100}


class CurFake:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        params = list(params or [])
        s = " ".join(sql.split())
        self._rows = []
        if "to_regclass" in s:
            self._rows = [{"reg": "x", "exists": True}]
        elif s.startswith("ALTER TABLE") or "pg_advisory_xact_lock" in s:
            pass
        elif s.startswith("UPDATE public.clientes_consultoria c SET sem_conta"):
            pass
        elif "SELECT senha_hash FROM public.usuarios" in s:
            self._rows = [{"senha_hash": HASH_ADM}]
        elif "FROM public.clientes_consultoria" in s and "regexp_replace" in s:
            empresa, doc, excluir = params[0], params[1], params[2]
            self._rows = [dict(c) for c in ESTADO["clientes"]
                          if str(c.get("empresa_id")) == str(empresa)
                          and re.sub(r"\D", "", c.get("documento") or "") == doc
                          and c["id"] != excluir]
        elif "FROM public.clientes_consultoria" in s and "TRIM(email)" in s:
            empresa, email, excluir = params[0], params[1], params[2]
            self._rows = [dict(c) for c in ESTADO["clientes"]
                          if str(c.get("empresa_id")) == str(empresa)
                          and (c.get("email") or "").strip().lower() == email
                          and c["id"] != excluir]
        elif s.startswith("INSERT INTO public.clientes_consultoria"):
            cols = [c.strip() for c in
                    s[s.index("(") + 1:s.index(")")].split(",")]
            ESTADO["seq"] += 1
            novo = dict(zip(cols, params))
            novo["id"] = ESTADO["seq"]
            ESTADO["clientes"].append(novo)
            self._rows = [{"id": novo["id"]}]
        elif "SELECT id, nome, sem_conta FROM public.clientes_consultoria" in s:
            self._rows = [dict(c) for c in ESTADO["clientes"]
                          if c["id"] == params[0]]
        elif s.startswith("SELECT id, documento FROM public.clientes_consultoria"):
            self._rows = [{"id": c["id"], "documento": c.get("documento")}
                          for c in ESTADO["clientes"]
                          if c["id"] == params[0]
                          and str(c.get("empresa_id")) == str(params[1])]
        elif "SELECT c.id" in s and "clientes_consultoria c" in s:
            # Master consolidado: sem param = todas as empresas.
            self._rows = [dict(c) for c in ESTADO["clientes"]
                          if (not params
                              or str(c.get("empresa_id")) == str(params[0]))
                          and c.get("sem_conta")]
        elif s.startswith("SELECT id FROM public.clientes_consultoria"):
            self._rows = [{"id": c["id"]} for c in ESTADO["clientes"]
                          if c["id"] == params[0]
                          and str(c.get("empresa_id")) == str(params[1])]
        elif "SELECT * FROM public.leads_site" in s:
            self._rows = [dict(l) for l in ESTADO["leads"]
                          if l["id"] == params[0]]
        elif s.startswith("UPDATE public.leads_site SET status"):
            for l in ESTADO["leads"]:
                if l["id"] == params[2]:
                    l["status"] = "CONVERTIDO"
                    l["convertido_cliente_id"] = params[0]
                    l["empresa_id"] = params[1]
        elif "FROM public.leads_site" in s and "convertido_cliente_id" in s:
            self._rows = [{"status": l["status"],
                           "convertido_cliente_id":
                               l.get("convertido_cliente_id")}
                          for l in ESTADO["leads"] if l["id"] == params[0]]
        elif s.startswith("UPDATE public.clientes_consultoria SET "):
            sets = s.split(" SET ", 1)[1].split(" WHERE ")[0]
            campos = [x.split(" = ")[0].strip() for x in sets.split(", ")
                      if x.strip().endswith("= %s")]
            for c in ESTADO["clientes"]:
                if c["id"] == params[-2]:
                    for campo, valor in zip(campos, params):
                        c[campo] = valor
        elif s.startswith("SELECT empresa_id::text AS empresa_id "
                          "FROM public.clientes_consultoria"):
            self._rows = [{"empresa_id": str(c.get("empresa_id"))}
                          for c in ESTADO["clientes"]
                          if c["id"] == params[0]]
        elif "FROM public.empresas" in s:
            self._rows = [{"id": "1", "nome": "Empresa Teste"}]
        elif "SELECT id, nome, documento, email, sem_conta" in s:
            self._rows = [dict(c) for c in ESTADO["clientes"]
                          if c["id"] == params[0]]
        else:
            raise AssertionError(f"SQL não simulado: {s[:160]}")

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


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


rp.get_db = lambda: ConnFake()
app = Flask(__name__)
app.secret_key = secrets.token_urlsafe(16)
app.register_blueprint(planejamento_bp)


def auth_fake(fn):
    from functools import wraps

    @wraps(fn)
    def wrapper(*a, **k):
        request.usuario_ctx = {"role": "SUPERADMIN",
                               "email": "adm@exemplo.com",
                               "empresa_id": "1", "usuario_id": "1"}
        return fn(*a, **k)
    return wrapper


app.config["LOGIN_REQUIRED_API"] = auth_fake
http = app.test_client()
H = {"X-Confirm-Password": SENHA_ADM}

base = {"nome": "José Teste Duplicado", "tipo_pessoa": "PF",
        "documento": "111.444.777-35", "email": "jose.teste@exemplo.com"}
r = http.post("/api/planejamento/clientes", json=base, headers=H)
check("cadastro inicial = 201", r.status_code == 201, r.status_code)
primeiro_id = (r.get_json() or {}).get("id")

# documento duplicado (só dígitos, formatação diferente), nome/e-mail novos
r = http.post("/api/planejamento/clientes", headers=H, json={
    "nome": "Outra Pessoa Teste", "documento": "11144477735",
    "email": "outra@exemplo.com"})
corpo = r.get_json() or {}
check("documento duplicado = 409 campo documento, nada gravado",
      r.status_code == 409 and corpo.get("campo") == "documento"
      and corpo.get("erro_codigo") == "cliente-duplicado"
      and len(ESTADO["clientes"]) == 1, r.status_code)
check("aviso diz 'já é cadastrado' e nomeia documento (pt/en/es)",
      "já é cadastrado" in (corpo.get("erro") or "")
      and "documento" in (corpo.get("erro") or "")
      and "already registered" in corpo.get("erro_i18n", {}).get("en", "")
      and "ya está registrado" in corpo.get("erro_i18n", {}).get("es", ""))
check("resposta não devolve documento/e-mail do cadastro existente",
      "111" not in str(corpo) and "jose.teste@exemplo.com" not in str(corpo))

# e-mail duplicado (caixa/espaços), nome e documento diferentes
r = http.post("/api/planejamento/clientes", headers=H, json={
    "nome": "Nome Diferente Teste", "documento": "529.982.247-25",
    "email": "  JOSE.TESTE@exemplo.com "})
corpo = r.get_json() or {}
check("e-mail duplicado = 409 campo email, nada gravado",
      r.status_code == 409 and corpo.get("campo") == "email"
      and len(ESTADO["clientes"]) == 1, r.status_code)

# nome+e-mail duplicados (sem acento/caixa), documento diferente
r = http.post("/api/planejamento/clientes", headers=H, json={
    "nome": "JOSE TESTE DUPLICADO", "documento": "529.982.247-25",
    "email": "jose.teste@exemplo.com"})
corpo = r.get_json() or {}
check("nome+e-mail duplicados = 409 campo nome_email",
      r.status_code == 409 and corpo.get("campo") == "nome_email"
      and "nome e e-mail" in (corpo.get("erro") or "")
      and len(ESTADO["clientes"]) == 1, r.status_code)

# confirmar_duplicado NÃO libera mais
r = http.post("/api/planejamento/clientes", headers=H,
              json={**base, "confirmar_duplicado": True})
check("confirmar_duplicado ignorado = 409, nada gravado",
      r.status_code == 409 and len(ESTADO["clientes"]) == 1, r.status_code)

# homônimo: nome igual, e-mail e documento diferentes => passa
r = http.post("/api/planejamento/clientes", headers=H, json={
    "nome": "José Teste Duplicado", "documento": "529.982.247-25",
    "email": "jose.homonimo@exemplo.com"})
check("homônimo (nome igual, e-mail/documento diferentes) = 201",
      r.status_code == 201 and len(ESTADO["clientes"]) == 2, r.status_code)
homonimo_id = (r.get_json() or {}).get("id")

# outra empresa/escopo: mesmo documento+e-mail não bloqueia nem vaza
r = http.post("/api/planejamento/clientes", headers=H,
              json={**base, "empresa_id": "2"})
check("outra empresa/escopo com mesmo documento+e-mail = 201",
      r.status_code == 201 and len(ESTADO["clientes"]) == 3, r.status_code)

# edição para documento/e-mail de outro: negada, mesmo confirmando
r = http.put(f"/api/planejamento/clientes/{homonimo_id}", headers=H, json={
    "email": "jose.teste@exemplo.com", "confirmar_duplicado": True})
check("edição p/ e-mail de outro = 409 mesmo confirmando, nada gravado",
      r.status_code == 409
      and [c for c in ESTADO["clientes"]
           if c["id"] == homonimo_id][0]["email"]
      == "jose.homonimo@exemplo.com", r.status_code)
r = http.put(f"/api/planejamento/clientes/{primeiro_id}", headers=H,
             json={"nome": "José Teste Editado",
                   "documento": "111.444.777-35",
                   "email": "jose.teste@exemplo.com"})
check("edição do próprio com mesmo documento/e-mail = 200",
      r.status_code == 200, r.status_code)

# conversão de lead duplicado: vincula ao existente, sem duplicar
ESTADO["leads"].append({
    "id": 7, "nome": "José Teste Duplicado", "email": "jose.teste@exemplo.com",
    "whatsapp": None, "empresa": None, "origem": "SITE_PUBLICO",
    "segmento": None, "faturamento_faixa": None, "interesse": None,
    "status": "NOVO", "convertido_cliente_id": None,
    "dados_completos": {"cliente": {"documento": "11144477735"}}})
antes = len(ESTADO["clientes"])
r = http.post("/api/planejamento/leads/7/converter", json={}, headers=H)
corpo = r.get_json() or {}
check("conversão de lead duplicado = vincula ao existente, sem duplicar",
      r.status_code == 200 and corpo.get("vinculado") is True
      and corpo.get("cliente_id") == primeiro_id
      and "já cadastrado" in (corpo.get("mensagem") or "")
      and len(ESTADO["clientes"]) == antes
      and ESTADO["leads"][0]["status"] == "CONVERTIDO"
      and ESTADO["leads"][0]["convertido_cliente_id"] == primeiro_id,
      r.status_code)
# converter de novo: idempotente, mesmo cliente
r = http.post("/api/planejamento/leads/7/converter", json={}, headers=H)
corpo = r.get_json() or {}
check("reconversão do lead vinculado = ja_convertido, mesmo cliente",
      r.status_code == 200 and corpo.get("ja_convertido") is True
      and corpo.get("cliente_id") == primeiro_id
      and len(ESTADO["clientes"]) == antes, r.status_code)

# front: sem botão/fluxo de cadastrar mesmo assim
html = open(os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "static", "cadastro-cliente.html"),
    encoding="utf-8").read()
check("front sem confirmar_duplicado / 'mesmo assim'",
      "confirmar_duplicado" not in html and "mesmo assim" not in html)
check("front mostra erro_i18n no idioma da tela",
      "erro_i18n" in html and "edras_idioma" in html)

# --- CPF/CNPJ obrigatório no cadastro novo (dono, 17/12/2026) ---
antes = len(ESTADO["clientes"])
r = http.post("/api/planejamento/clientes", headers=H,
              json={"nome": "Sem Documento Teste",
                    "email": "sem.doc@exemplo.com"})
corpo = r.get_json() or {}
check("sem documento bloqueia = 400 documento-obrigatorio pt/en/es",
      r.status_code == 400
      and corpo.get("erro_codigo") == "documento-obrigatorio"
      and corpo.get("campo") == "documento"
      and "obrigatório" in (corpo.get("erro") or "")
      and "required" in corpo.get("erro_i18n", {}).get("en", "")
      and "obligatorio" in corpo.get("erro_i18n", {}).get("es", "")
      and len(ESTADO["clientes"]) == antes, r.status_code)
r = http.post("/api/planejamento/clientes", headers=H,
              json={"nome": "CPF Invalido Teste",
                    "documento": "111.444.777-36",
                    "email": "cpf.invalido@exemplo.com"})
check("CPF com dígito verificador inválido bloqueia = 400, nada gravado",
      r.status_code == 400 and len(ESTADO["clientes"]) == antes,
      r.status_code)
r = http.post("/api/planejamento/clientes", headers=H,
              json={"nome": "Empresa CNPJ Teste", "tipo_pessoa": "PJ",
                    "documento": "11.222.333/0001-81",
                    "email": "cnpj.teste@exemplo.com"})
check("CNPJ válido passa = 201", r.status_code == 201, r.status_code)

# cliente antigo sem documento: lista e edita sem mexer no documento
ESTADO["clientes"].append({
    "id": 50, "empresa_id": "1", "nome": "Cliente Antigo Sem Documento",
    "documento": None, "email": "antigo@exemplo.com", "sem_conta": True,
    "status": "ATIVO"})
r = http.get("/api/planejamento/clientes-sem-conta")
nomes = [c.get("nome") for c in (r.get_json() or {}).get("clientes", [])]
check("cliente antigo sem documento continua listando no mapa",
      r.status_code == 200
      and "Cliente Antigo Sem Documento" in nomes, r.status_code)
r = http.put("/api/planejamento/clientes/50", headers=H,
             json={"nome": "Cliente Antigo Editado"})
check("editar antigo sem mexer no documento = 200",
      r.status_code == 200, r.status_code)
r = http.put("/api/planejamento/clientes/50", headers=H,
             json={"documento": ""})
check("editar antigo mantendo documento vazio = 200",
      r.status_code == 200, r.status_code)
r = http.put("/api/planejamento/clientes/50", headers=H,
             json={"documento": "111.444.777-36"})
check("editar mexendo p/ documento inválido = 400",
      r.status_code == 400, r.status_code)
r = http.put(f"/api/planejamento/clientes/{primeiro_id}", headers=H,
             json={"documento": ""})
check("apagar documento de quem tem = 400 documento-obrigatorio",
      r.status_code == 400
      and (r.get_json() or {}).get("erro_codigo")
      == "documento-obrigatorio", r.status_code)

# conversão de lead sem documento: não converte
ESTADO["leads"].append({
    "id": 8, "nome": "Lead Sem Documento", "email": "lead.sem.doc@exemplo.com",
    "whatsapp": None, "empresa": None, "origem": "SITE_PUBLICO",
    "segmento": None, "faturamento_faixa": None, "interesse": None,
    "status": "NOVO", "convertido_cliente_id": None, "dados_completos": {}})
antes = len(ESTADO["clientes"])
r = http.post("/api/planejamento/leads/8/converter", json={}, headers=H)
check("conversão de lead sem documento = 400, lead não convertido",
      r.status_code == 400
      and (r.get_json() or {}).get("erro_codigo")
      == "documento-obrigatorio"
      and len(ESTADO["clientes"]) == antes
      and ESTADO["leads"][-1]["status"] == "NOVO", r.status_code)

# cadastro completo do site sem documento: 400 antes de gravar lead
r = http.post("/api/public/lead-completo", json={
    "nome": "Site Sem Documento", "email": "site.sem.doc@exemplo.com",
    "lgpd": True, "cliente": {"nome": "Site Sem Documento"}})
check("cadastro completo do site sem documento = 400",
      r.status_code == 400
      and (r.get_json() or {}).get("erro_codigo")
      == "documento-obrigatorio", r.status_code)

# Pix Automático: campo de marcar fora das telas (por enquanto)
raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
portal = open(os.path.join(raiz, "static", "portal.html"),
              encoding="utf-8").read()
contrato = open(os.path.join(raiz, "static", "contrato-adesao.html"),
                encoding="utf-8").read()
check("portal sem checkbox Pix Automático e sem CPF do Pix",
      "pixConsent" not in portal and "ownerCpf" not in portal
      and "CPF ou CNPJ (obrigatório)" in portal)
check("contrato sem checkbox Pix Automático",
      "pix-consentimento" not in contrato)


# --- cadastro público de empresa (signup): e-mail/CNPJ duplicados ---
try:
    from routes import routes_saas as rs
    from routes.routes_saas import saas_bp

    class CurSaasFake:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, sql, params=None):
            params = list(params or [])
            s = " ".join(sql.split())
            self._rows = []
            if "pg_advisory_xact_lock" in s:
                pass
            elif "FROM public.usuarios" in s and "TRIM(email)" in s:
                self._rows = ([{"id": "9"}]
                              if params[0] == "ja.existe@exemplo.com" else [])
            elif "information_schema.columns" in s:
                self._rows = [{"column_name": "cnpj"}]
            elif "FROM public.empresas" in s and "regexp_replace" in s:
                self._rows = ([{"id": "9"}]
                              if params[0] == "11222333000181" else [])
            else:
                raise AssertionError(f"SQL SaaS não simulado: {s[:160]}")

        def fetchone(self):
            return self._rows[0] if self._rows else None

        def fetchall(self):
            return self._rows

    class ConnSaasFake(ConnFake):
        def cursor(self):
            return CurSaasFake()

    rs.get_db = lambda: ConnSaasFake()
    app_saas = Flask(__name__ + "_saas")
    app_saas.secret_key = secrets.token_urlsafe(16)
    app_saas.register_blueprint(saas_bp)
    http = app_saas.test_client()
    registro = {"nome": "Teste Signup", "empresa": "Empresa Signup Teste",
                "documento": "11.222.333/0001-81",
                "senha": secrets.token_urlsafe(12), "plano": "ANTECIPADO"}
    r = http.post("/api/saas/registro",
                  json={**registro, "email": "JA.EXISTE@exemplo.com"})
    corpo = r.get_json() or {}
    check("signup e-mail duplicado = 409 campo email já é cadastrado",
          r.status_code == 409 and corpo.get("campo") == "email"
          and "já é cadastrado" in (corpo.get("erro") or ""), r.status_code)
    r = http.post("/api/saas/registro",
                  json={**registro, "email": "novo@exemplo.com"})
    corpo = r.get_json() or {}
    check("signup CNPJ duplicado = 409 campo documento já é cadastrado",
          r.status_code == 409 and corpo.get("campo") == "documento"
          and "já é cadastrado" in (corpo.get("erro") or ""), r.status_code)

    r = http.post("/api/saas/registro",
                  json={k: v for k, v in registro.items()
                        if k != "documento"} | {"email": "sem.doc@exemplo.com"})
    corpo = r.get_json() or {}
    check("signup sem documento = 400 documento-obrigatorio",
          r.status_code == 400
          and corpo.get("erro_codigo") == "documento-obrigatorio",
          r.status_code)
    r = http.post("/api/saas/registro",
                  json={**registro, "documento": "111.444.777-36",
                        "email": "cpf.inv@exemplo.com"})
    check("signup CPF dígito verificador inválido = 400",
          r.status_code == 400, r.status_code)
    r = http.post("/api/saas/registro",
                  json={**registro, "plano": "EDRAS360",
                        "email": "ja.existe@exemplo.com"})
    check("signup mensal sem marcar Pix não trava no Pix (409 e-mail)",
          r.status_code == 409
          and (r.get_json() or {}).get("campo") == "email", r.status_code)
except ImportError as e:
    print(f"(signup pulado sem dependências: {e})")

print(f"\n{len(FALHAS)} falha(s) (total)")
sys.exit(1 if FALHAS else 0)
