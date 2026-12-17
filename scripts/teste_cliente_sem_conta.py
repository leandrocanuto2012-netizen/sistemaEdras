"""Teste de mesa: cliente SEM conta (prospecção de crédito) + criar login.

Sem banco real: cursor fake em memória simula clientes_consultoria,
usuarios e empresas. Senhas do teste são geradas na hora (nenhum valor
fixo no código/relatório).

Rotas cobertas:
  POST /api/planejamento/clientes                     (ADM + senha ADM)
  GET  /api/planejamento/clientes-sem-conta           (ADM)
  POST /api/planejamento/clientes/<id>/criar-login    (ADM + senha ADM)

Casos: vazio, tipo errado, sem senha, senha errada, senha certa com
leitura de volta, duplicado (documento/e-mail/login), confirmar
duplicado, não-ADM, falha de conexão, mapa com resumo/filtros.

Rodar: python3 scripts/teste_cliente_sem_conta.py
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

ESTADO = {"clientes": [], "usuarios": [], "empresas": [], "seq": 100}
COLUNAS = {
    "empresas": {"id", "nome", "razao_social", "cnpj", "setor_codigo", "porte"},
    "usuarios": {"id", "empresa_id", "nome", "email", "senha_hash",
                 "perfil", "role", "ativo"},
}


class CurFake:
    def __init__(self):
        self._rows = []
        self.sqls = ESTADO.setdefault("sqls", [])

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        params = list(params or [])
        self.sqls.append(sql)
        s = " ".join(sql.split())
        self._rows = []
        if "to_regclass" in s:
            existe = "assinaturas" not in str(params)
            self._rows = [{"reg": "x" if existe else None,
                           "exists": existe}]
        elif s.startswith("ALTER TABLE") or "pg_advisory_xact_lock" in s:
            pass
        elif s.startswith("UPDATE public.clientes_consultoria c SET sem_conta = TRUE"):
            pass  # backfill de cadastros antigos
        elif "SELECT senha_hash FROM public.usuarios" in s:
            self._rows = [{"senha_hash": HASH_ADM}]
        elif "information_schema.columns" in s:
            self._rows = [{"column_name": c}
                          for c in COLUNAS.get(params[0], set())]
        elif "FROM public.clientes_consultoria" in s and "regexp_replace" in s:
            doc = params[1]
            self._rows = [c for c in ESTADO["clientes"]
                          if re.sub(r"\D", "", c.get("documento") or "") == doc]
        elif "FROM public.clientes_consultoria" in s and "LOWER(email)" in s:
            self._rows = [c for c in ESTADO["clientes"]
                          if (c.get("email") or "").lower() == params[1]]
        elif s.startswith("INSERT INTO public.clientes_consultoria"):
            cols = [c.strip() for c in
                    s[s.index("(") + 1:s.index(")")].split(",")]
            ESTADO["seq"] += 1
            novo = dict(zip(cols, params))
            novo["id"] = ESTADO["seq"]
            novo.setdefault("status", "ATIVO")
            ESTADO["clientes"].append(novo)
            self._rows = [{"id": novo["id"]}]
        elif s.startswith("INSERT INTO public.empresas"):
            cols = [c.strip() for c in
                    s[s.index("(") + 1:s.index(")")].split(",")]
            ESTADO["seq"] += 1
            novo = dict(zip(cols, params)); novo["id"] = str(ESTADO["seq"])
            ESTADO["empresas"].append(novo)
            self._rows = [{"id": novo["id"]}]
        elif s.startswith("INSERT INTO public.usuarios"):
            cols = [c.strip() for c in
                    s[s.index("(") + 1:s.index(")")].split(",")]
            ESTADO["seq"] += 1
            novo = dict(zip(cols, params)); novo["id"] = str(ESTADO["seq"])
            ESTADO["usuarios"].append(novo)
            self._rows = [{"id": novo["id"]}]
        elif "SELECT c.id" in s and "clientes_consultoria c" in s:
            self._rows = [dict(c) for c in ESTADO["clientes"]
                          if c.get("sem_conta")]
        elif "SELECT * FROM public.clientes_consultoria" in s:
            self._rows = [dict(c) for c in ESTADO["clientes"]
                          if c["id"] == params[0]]
        elif "SELECT id, nome, sem_conta FROM public.clientes_consultoria" in s:
            self._rows = [dict(c) for c in ESTADO["clientes"]
                          if c["id"] == params[0]]
        elif "SELECT id, nome, sem_conta, usuario_id" in s:
            self._rows = [dict(c) for c in ESTADO["clientes"]
                          if c["id"] == params[0]]
        elif "SELECT id FROM public.usuarios" in s:
            self._rows = [u for u in ESTADO["usuarios"]
                          if u["email"].lower() == params[0]]
        elif s.startswith("UPDATE public.clientes_consultoria SET sem_conta = FALSE"):
            for c in ESTADO["clientes"]:
                if c["id"] == params[1]:
                    c["sem_conta"] = False
                    c["usuario_id"] = params[0]
        elif "FROM public.usuarios WHERE id::text" in s:
            self._rows = [{k: u.get(k) for k in ("id", "nome", "email", "perfil")}
                          for u in ESTADO["usuarios"] if u["id"] == params[0]]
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
        role = request.headers.get("X-Test-Role", "SUPERADMIN")
        if role == "SEM-LOGIN":
            return jsonify({"erro": "Sessão necessária."}), 401
        request.usuario_ctx = {"role": role, "email": "adm@exemplo.com",
                               "empresa_id": "1", "usuario_id": "1"}
        return fn(*a, **k)
    return wrapper


app.config["LOGIN_REQUIRED_API"] = auth_fake
http = app.test_client()
H = {"X-Confirm-Password": SENHA_ADM}
cliente_ok = {
    "nome": "Empresa Crédito Teste", "tipo_pessoa": "PJ",
    "documento": "11.222.333/0001-81", "email": "credito@exemplo.com",
    "whatsapp": "(41) 99999-0001", "empresa_trabalho": "Empresa Crédito Teste",
    "endereco_cidade": "São José dos Pinhais", "endereco_uf": "PR",
    "segmento": "Comércio", "interesse_credito": "Capital de giro",
    "valor_credito_pretendido": 50000, "origem_prospeccao": "Indicação",
    "usa_edras": False, "usa_erp": False,
    "observacoes": "Cliente de crédito sem conta.",
}

# --- retorno vazio: lista/mapa sem nenhum cliente ---
r = http.get("/api/planejamento/clientes-sem-conta")
corpo = r.get_json() or {}
check("mapa vazio = 200 lista vazia + resumo zerado, sem quebrar",
      r.status_code == 200 and corpo.get("clientes") == []
      and (corpo.get("resumo") or {}).get("total") == 0, r.status_code)
r = http.get("/api/planejamento/clientes-sem-conta?busca=nao-existe-xyz")
check("busca sem resultado = 200 retorno vazio tratado",
      r.status_code == 200 and r.get_json().get("clientes") == [])

# --- front: erro mantém dados e avisa; vazio tem mensagem própria ---
html = open(os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "static", "cadastro-cliente.html"),
    encoding="utf-8").read()
trecho_salvar = html[html.index("async function salvarCliente"):
                     html.index("async function carregarMapa")]
check("front cadastro: erro avisa e não limpa o formulário",
      "msg.textContent = e.message" in trecho_salvar
      and "form-cliente').reset()" not in trecho_salvar)
check("front mapa vazio: mensagem 'Nenhum cliente sem conta'",
      "Nenhum cliente sem conta. Cadastre o primeiro" in html)
check("front criar login: erro avisa (alert) sem fingir sucesso",
      "catch (e) { alert(e.message); }" in html)

# --- vazio / tipo errado ---
r = http.post("/api/planejamento/clientes", json={}, headers=H)
check("cadastro vazio = 400 campo nome",
      r.status_code == 400 and r.get_json().get("campo") == "nome",
      r.status_code)
r = http.post("/api/planejamento/clientes", json={"nome": "  "}, headers=H)
check("nome só espaços = 400", r.status_code == 400, r.status_code)
r = http.post("/api/planejamento/clientes",
              json={"nome": "Teste", "valor_credito_pretendido": {"x": 1}},
              headers=H)
check("valor de crédito tipo errado = 400", r.status_code == 400, r.status_code)
r = http.post("/api/planejamento/clientes",
              json={"nome": "Teste", "usa_edras": "talvez"}, headers=H)
check("usa_edras tipo errado = 400", r.status_code == 400, r.status_code)
check("nada gravado nos recusados", not ESTADO["clientes"])

# --- senha do ADM ---
r = http.post("/api/planejamento/clientes", json=cliente_ok)
check("sem senha do ADM = 403 senha-confirmacao-ausente",
      r.status_code == 403
      and r.get_json().get("erro_codigo") == "senha-confirmacao-ausente",
      r.status_code)
r = http.post("/api/planejamento/clientes", json=cliente_ok,
              headers={"X-Confirm-Password": secrets.token_urlsafe(12)})
check("senha do ADM errada = 403 senha-incorreta, nada gravado",
      r.status_code == 403
      and r.get_json().get("erro_codigo") == "senha-incorreta"
      and not ESTADO["clientes"], r.status_code)

# --- não-ADM / sem login ---
r = http.post("/api/planejamento/clientes", json=cliente_ok,
              headers={**H, "X-Test-Role": "CLIENTE"})
check("cliente comum não cadastra = 403", r.status_code == 403, r.status_code)
r = http.post("/api/planejamento/clientes", json=cliente_ok,
              headers={**H, "X-Test-Role": "SEM-LOGIN"})
check("sem login = 401", r.status_code == 401, r.status_code)
r = http.get("/api/planejamento/clientes-sem-conta",
             headers={"X-Test-Role": "CLIENTE"})
check("mapa só ADM = 403 p/ cliente", r.status_code == 403, r.status_code)

# --- sucesso com senha certa + leitura de volta ---
r = http.post("/api/planejamento/clientes", json=cliente_ok, headers=H)
corpo = r.get_json() or {}
check("senha certa cadastra = 201 sem_conta",
      r.status_code == 201 and corpo.get("sem_conta") is True, r.status_code)
gravado = ESTADO["clientes"][0] if ESTADO["clientes"] else {}
check("gravado de verdade (leitura do estado) com prospecção",
      gravado.get("nome") == cliente_ok["nome"]
      and gravado.get("segmento") == "Comércio"
      and gravado.get("interesse_credito") == "Capital de giro"
      and gravado.get("sem_conta") is True)
check("nenhum login/usuario criado no cadastro sem conta",
      not ESTADO["usuarios"] and not ESTADO["empresas"])
cliente_id = corpo.get("id")

# --- duplicado ---
r = http.post("/api/planejamento/clientes", json=cliente_ok, headers=H)
check("duplicado documento/e-mail = 409 cliente-duplicado",
      r.status_code == 409
      and r.get_json().get("erro_codigo") == "cliente-duplicado"
      and len(ESTADO["clientes"]) == 1, r.status_code)
r = http.post("/api/planejamento/clientes",
              json={**cliente_ok, "confirmar_duplicado": True}, headers=H)
check("confirmar_duplicado cadastra segundo = 201",
      r.status_code == 201 and len(ESTADO["clientes"]) == 2, r.status_code)
ESTADO["clientes"].pop()  # remove o duplicado confirmado do cenário

# --- mapa de oportunidades ---
r = http.get("/api/planejamento/clientes-sem-conta")
corpo = r.get_json() or {}
resumo = corpo.get("resumo") or {}
check("mapa lista o cliente sem conta + resumo",
      r.status_code == 200 and resumo.get("total") == 1
      and resumo.get("sem_nenhum") == 1
      and resumo.get("valor_credito_total") == 50000, r.status_code)
r = http.get("/api/planejamento/clientes-sem-conta?cidade=Curitiba")
check("mapa filtro cidade sem resultado = lista vazia",
      r.status_code == 200 and r.get_json()["resumo"]["total"] == 0)
r = http.get("/api/planejamento/clientes-sem-conta?busca=zzz-sem-resultado")
check("mapa busca sem resultado com base cheia = lista vazia",
      r.status_code == 200 and r.get_json().get("clientes") == [])
r = http.get("/api/planejamento/clientes-sem-conta?usa_edras=nao&segmento=comercio")
check("mapa filtro sem EDRAS + segmento (sem acento) encontra",
      r.status_code == 200 and r.get_json()["resumo"]["total"] == 1)

# --- criar login a partir do cadastro ---
r = http.post(f"/api/planejamento/clientes/{cliente_id}/criar-login", json={})
check("criar login sem senha ADM = 403",
      r.status_code == 403
      and r.get_json().get("erro_codigo") == "senha-confirmacao-ausente")
r = http.post(f"/api/planejamento/clientes/{cliente_id}/criar-login", json={},
              headers={"X-Confirm-Password": secrets.token_urlsafe(12)})
check("criar login senha ADM errada = 403, nenhum usuario",
      r.status_code == 403 and not ESTADO["usuarios"])
r = http.post(f"/api/planejamento/clientes/{cliente_id}/criar-login",
              json={"senha_inicial": "curta"}, headers=H)
check("senha inicial curta = 400 campo senha_inicial",
      r.status_code == 400
      and r.get_json().get("campo") == "senha_inicial", r.status_code)
r = http.post("/api/planejamento/clientes/999999/criar-login",
              json={}, headers=H)
check("criar login cliente inexistente = 404", r.status_code == 404)
r = http.post(f"/api/planejamento/clientes/{cliente_id}/criar-login",
              json={}, headers=H)
corpo = r.get_json() or {}
check("criar login senha ADM certa = 201 com usuario ADMIN_CLIENTE",
      r.status_code == 201
      and (corpo.get("usuario") or {}).get("email") == cliente_ok["email"]
      and (corpo.get("usuario") or {}).get("perfil") == "ADMIN_CLIENTE",
      r.status_code)
check("senha temporária gerada segura devolvida uma vez (não padrão)",
      bool(corpo.get("senha_temporaria"))
      and len(corpo["senha_temporaria"]) >= 12)
check("cadastro vinculado: sem_conta=False + usuario_id gravado",
      ESTADO["clientes"][0].get("sem_conta") is False
      and bool(ESTADO["clientes"][0].get("usuario_id")))
check("hash gravado, senha pura não gravada",
      ESTADO["usuarios"] and ESTADO["usuarios"][0].get("senha_hash")
      and corpo["senha_temporaria"] not in ESTADO["usuarios"][0]["senha_hash"])
r = http.post(f"/api/planejamento/clientes/{cliente_id}/criar-login",
              json={}, headers=H)
check("criar login de novo = 409 login-ja-existe, sem duplicar",
      r.status_code == 409
      and r.get_json().get("erro_codigo") == "login-ja-existe"
      and len(ESTADO["usuarios"]) == 1, r.status_code)
r = http.get("/api/planejamento/clientes-sem-conta")
check("depois do login sai do mapa sem conta",
      r.get_json()["resumo"]["total"] == 0)

# --- cliente sem e-mail não cria login ---
r = http.post("/api/planejamento/clientes",
              json={"nome": "Sem Email Teste", "segmento": "Serviços"},
              headers=H)
sem_email_id = (r.get_json() or {}).get("id")
r = http.post(f"/api/planejamento/clientes/{sem_email_id}/criar-login",
              json={}, headers=H)
check("criar login sem e-mail no cadastro = 400 campo email",
      r.status_code == 400 and r.get_json().get("campo") == "email",
      r.status_code)

# --- falha de conexão ---
def get_db_falha():
    raise RuntimeError("conexão recusada (simulação)")


rp.get_db = get_db_falha
r = http.post("/api/planejamento/clientes",
              json={"nome": "Falha Conexão Teste"}, headers=H)
check("falha de conexão cadastro = 500 genérico sem detalhe interno",
      r.status_code == 500
      and r.get_json().get("erro_codigo") == "falha-conexao"
      and "simulação" not in str(r.get_json()), r.status_code)
r = http.get("/api/planejamento/clientes-sem-conta")
check("falha de conexão mapa = 500 genérico",
      r.status_code == 500
      and r.get_json().get("erro_codigo") == "falha-conexao")
r = http.post(f"/api/planejamento/clientes/{sem_email_id}/criar-login",
              json={}, headers=H)
check("falha de conexão criar login = 500 genérico",
      r.status_code == 500
      and r.get_json().get("erro_codigo") == "falha-conexao")

print(f"\n{len(FALHAS)} falha(s)")
sys.exit(1 if FALHAS else 0)
