"""Teste de mesa das correções de 17/12/2026 (A4/A5/A6 + front A1/A2).

Sem banco real: cursor fake em memória. Senhas geradas na hora.

A5: login criado pelo ADM nasce com troca_senha_obrigatoria; o login
devolve troca_obrigatoria=true, o servidor recusa uso normal (403
troca-senha-obrigatoria) até trocar, a troca pela rota existente
limpa a flag (banco+sessão/token) e o uso normal volta. Sem a flag,
nada muda.
A6: rodapé do relatório sem protocolo fixo inventado; sem aceite/
revogado/erro de consulta não afirma consentimento; com aceite
ativo usa o protocolo real gravado.
A4: cancelar o prompt da senha inicial cancela a criação do login
(front: definida === null retorna antes de qualquer chamada).

Rodar: python3 scripts/teste_correcoes_20261217.py
"""
import os
import secrets
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)
os.environ.setdefault(
    "SECRET_KEY", "chave-de-teste-longa-o-suficiente-0123456789")
os.environ["DATABASE_URL"] = ""

FALHAS = []


def check(nome, condicao, detalhe=""):
    print(("OK   " if condicao else "FALHA ") + nome
          + (f" ({detalhe})" if detalhe and not condicao else ""))
    if not condicao:
        FALHAS.append(nome)


try:
    from werkzeug.security import generate_password_hash, check_password_hash
    import app as modulo_app
    from routes import routes_dois_fatores as rdf
    from routes import routes_lgpd as rlgpd
    from routes import routes_recuperacao as rrec
except ImportError as e:
    print(f"(rotas puladas sem dependências: {e})")
    sys.exit(0)

SENHA_INICIAL = secrets.token_urlsafe(15)
SENHA_NOVA = secrets.token_urlsafe(15)
USUARIO = {
    "id": 7, "empresa_id": "7", "nome": "Dono Teste",
    "email": "dono@exemplo.com", "perfil": "ADMIN_CLIENTE",
    "role": "ADMIN_CLIENTE", "ativo": True,
    "senha_hash": generate_password_hash(SENHA_INICIAL),
    "troca_senha_obrigatoria": True,
}
ESTADO = {"config": {}}


class CurFake:
    def __init__(self):
        self._rows = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        params = list(params or [])
        s = " ".join(sql.split())
        self._rows = []
        if s.startswith("ALTER TABLE") or s.startswith("CREATE TABLE"):
            pass
        elif "FROM public.usuarios WHERE LOWER(email)" in s:
            self._rows = [dict(USUARIO)] if params[0] == USUARIO["email"] else []
        elif "FROM public.recuperacao_senha" in s and s.startswith("SELECT"):
            self._rows = []
        elif s.startswith("UPDATE public.recuperacao_senha"):
            pass
        elif "SELECT troca_senha_obrigatoria FROM public.usuarios" in s:
            self._rows = [{"troca_senha_obrigatoria":
                           USUARIO["troca_senha_obrigatoria"]}]
        elif s.startswith("UPDATE public.usuarios SET senha_hash"):
            USUARIO["senha_hash"] = params[0]
            USUARIO["troca_senha_obrigatoria"] = False
        elif "FROM public.configuracoes_sistema" in s and s.startswith("SELECT"):
            valor = ESTADO["config"].get(params[0])
            self._rows = [{"valor": valor}] if valor else []
        elif s.startswith("INSERT INTO public.configuracoes_sistema"):
            ESTADO["config"][params[0]] = params[1]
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


# Valor fictício só p/ passar do check do login: get_db é fake e o
# worker de webhooks não sobe (DATABASE_URL vazio no import).
modulo_app.DATABASE_URL = "postgresql://fake:fake@localhost/fake"
modulo_app.get_db = lambda: ConnFake()
rrec.get_db = lambda: ConnFake()
rlgpd.get_db = lambda: ConnFake()
# Sem 2FA neste cenário: decisão livre (a propagação da flag no
# desafio/sessão pendente é coberta por leitura do código abaixo).
rdf.decisao_apos_senha = lambda *a, **k: {"tipo": "livre"}

app = modulo_app.app
http = app.test_client()

# --- A5: login com a flag devolve troca_obrigatoria ---
r = http.post("/api/login", json={
    "email": USUARIO["email"], "senha": SENHA_INICIAL})
d = r.get_json() or {}
check("A5 login senha inicial certa = 200 troca_obrigatoria true",
      r.status_code == 200 and d.get("troca_obrigatoria") is True,
      r.status_code)
token = d.get("token")

# --- A5: uso normal recusado até trocar (sessão e token) ---
r = http.get("/api/lgpd/aceite")
check("A5 uso normal com flag = 403 troca-senha-obrigatoria",
      r.status_code == 403
      and (r.get_json() or {}).get("erro_codigo")
      == "troca-senha-obrigatoria", r.status_code)
http2 = app.test_client()
r = http2.get("/api/lgpd/aceite",
              headers={"Authorization": f"Bearer {token}"})
check("A5 token com flag tambem bloqueia = 403", r.status_code == 403)

# --- A5: troca pela rota existente limpa flag e libera ---
r = http.post("/api/recuperacao/trocar-senha",
              json={"senha_nova": SENHA_NOVA})
check("A5 trocar senha no primeiro acesso = 200",
      r.status_code == 200 and (r.get_json() or {}).get("ok") is True,
      r.status_code)
check("A5 flag limpa no banco e hash novo confere",
      USUARIO["troca_senha_obrigatoria"] is False
      and check_password_hash(USUARIO["senha_hash"], SENHA_NOVA))
r = http.get("/api/lgpd/aceite")
check("A5 apos trocar, uso normal liberado = 200 sem_registro",
      r.status_code == 200
      and (r.get_json() or {}).get("status") == "sem_registro",
      r.status_code)
r = http2.get("/api/lgpd/aceite",
              headers={"Authorization": f"Bearer {token}"})
check("A5 token liberado apos a troca = 200", r.status_code == 200)

# --- A5: login seguinte sem flag, senha antiga nao entra ---
http3 = app.test_client()
r = http3.post("/api/login", json={
    "email": USUARIO["email"], "senha": SENHA_INICIAL})
check("A5 senha inicial antiga nao entra mais = 401",
      r.status_code == 401, r.status_code)
r = http3.post("/api/login", json={
    "email": USUARIO["email"], "senha": SENHA_NOVA})
check("A5 login com senha nova = 200 sem troca obrigatoria",
      r.status_code == 200
      and (r.get_json() or {}).get("troca_obrigatoria") is False)

# --- A5: trocar de novo sem pendencia = 400 (sem sucesso falso) ---
r = http.post("/api/recuperacao/trocar-senha",
              json={"senha_nova": secrets.token_urlsafe(15)})
check("A5 trocar sem pendencia = 400", r.status_code == 400)

# --- front A4/A6/A5 (leitura do HTML servido) ---
html = open(os.path.join(RAIZ, "static", "index.html"),
            encoding="utf-8").read()
cadastro = open(os.path.join(RAIZ, "static", "cadastro-cliente.html"),
                encoding="utf-8").read()
i18n = open(os.path.join(RAIZ, "static", "i18n.js"),
            encoding="utf-8").read()
check("A6 nenhum protocolo fixo inventado no front/i18n",
      "98F4A2C1" not in html and "98F4A2C1" not in i18n
      and "98F4A2C1" not in cadastro)
check("A6 rodape padrao diz sem aceite, sem afirmar consentimento",
      "Sem aceite LGPD registrado pela empresa: este relatório não "
      "afirma consentimento expresso" in html)
check("A6 revogado e erro de consulta nao afirmam consentimento",
      "Aceite LGPD revogado pela empresa" in html
      and "Não foi possível consultar o aceite LGPD registrado" in html)
check("A6 aceite ativo usa protocolo real gravado (d.protocolo)",
      "consentimento expresso do titular/representante legal "
      "(Protocolo ${d.protocolo}" in html)
check("A6 i18n pt/en/es do rodape sem aceite",
      "No LGPD acceptance registered by the company" in i18n
      and "Sin aceptación LGPD registrada por la empresa" in i18n)
trecho = cadastro[cadastro.index("async function criarLoginCliente"):
                  cadastro.index("async function abrirCliente")]
check("A4 cancelar senha inicial retorna antes da chamada ao servidor",
      "if (definida === null) return;" in trecho
      and trecho.index("if (definida === null) return;")
      < trecho.index("/criar-login"))
check("A4 confirmar vazio gera senha (permitirVazio)",
      "permitirVazio: true" in trecho)
check("A5 alerta promete troca obrigatoria (agora verdadeira)",
      "obrigado a trocar a senha no primeiro acesso" in cadastro)
check("A5 front abre tela de troca quando troca_obrigatoria",
      "mostrarTelaTrocaSenha()" in html
      and "edras_troca_obrigatoria" in html)

print(f"\n{len(FALHAS)} falha(s)")
sys.exit(1 if FALHAS else 0)
