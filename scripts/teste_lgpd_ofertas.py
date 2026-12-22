"""Teste de mesa: consentimento de ofertas so pela propria empresa.

Sem banco real: cursor fake em memoria simula clientes_consultoria,
usuarios (join da inspecao) e parceiro_auditoria.

Regra (Leandro, 17/12/2026, mesma do aceite LGPD): o consentimento
de ofertas de parceiros so pode ser dado/revogado pela propria
empresa, na conta dela (GET/POST /api/lgpd/ofertas, cadastro pela
sessao). ADM ve status em somente leitura; a rota antiga
POST /api/parceiros/clientes/<id>/consentimento recusa com 403
lgpd-so-empresa mesmo chamando direto. Consentimento ja gravado
(legado, registrado pelo ADM antes) continua valendo na carteira.

Casos: ADM/consultor/parceiro registrar/revogar 403 nada gravado
(nas duas rotas); legado preservado; empresa registra 200 com
protocolo e leitura de volta; revoga 200; revogar sem vigente 409;
corpo vazio/acao invalida/tipo errado 400; GET vazio sem_registro;
empresa sem cadastro vinculado sem_cadastro/409; outra empresa
403 e nao ve; ADM consulta status somente leitura; falha de
conexao 500 sem sucesso falso; front somente leitura no card de
parceiros + bloco de ofertas na aba LGPD.

Rodar: python3 scripts/teste_lgpd_ofertas.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FALHAS = []


def check(nome, condicao, detalhe=""):
    print(("OK   " if condicao else "FALHA ") + nome
          + (f" ({detalhe})" if detalhe and not condicao else ""))
    if not condicao:
        FALHAS.append(nome)


try:
    from flask import Flask, request
    from routes import routes_parceiros as rp
    from routes.routes_parceiros import parceiros_bp
except ImportError as e:
    print(f"(rotas puladas sem dependências: {e})")
    sys.exit(0)


def _cliente(cid, usuario_id, email, aceita=False):
    return {
        "id": cid, "empresa_id": "1", "nome": f"Cliente {cid}",
        "email": email, "usuario_id": usuario_id,
        "aceita_ofertas_lgpd": aceita,
        "ofertas_lgpd_protocolo": None,
        "ofertas_lgpd_registrado_em": None,
        "ofertas_lgpd_registrado_por": None,
        "ofertas_lgpd_revogado_em": None,
        "ofertas_lgpd_revogado_por": None,
    }


ESTADO = {
    "falhar": False,
    "clientes": {
        1: _cliente(1, "2", "dono@mercadoexemplo.test"),
        # Legado: consentimento gravado pelo ADM antes da trava.
        2: _cliente(2, "5", "legado@empresa.test", aceita=True),
        3: _cliente(3, "3", "dono@outra.test"),
    },
    "usuarios": {  # usuario_id -> empresa_id da conta
        "2": "7", "5": "9", "3": "8",
    },
    "auditoria": [],
}


class CurFake:
    def __init__(self):
        self._row = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        if ESTADO["falhar"]:
            raise RuntimeError("conexao caiu (fake)")
        s = " ".join(sql.split()).upper()
        clientes = ESTADO["clientes"]
        if s.startswith(("CREATE TABLE", "ALTER TABLE")):
            self._row = None
        elif "JOIN PUBLIC.USUARIOS" in s:
            self._row = None
            for c in clientes.values():
                if ESTADO["usuarios"].get(str(c["usuario_id"])) == str(params[0]):
                    self._row = dict(c)
                    break
        elif s.startswith("SELECT * FROM PUBLIC.CLIENTES_CONSULTORIA WHERE USUARIO_ID"):
            self._row = None
            for c in clientes.values():
                if str(c["usuario_id"]) == str(params[0]):
                    self._row = dict(c)
                    break
        elif "LOWER(EMAIL)" in s and "CLIENTES_CONSULTORIA" in s:
            self._row = None
            for c in clientes.values():
                if (c["email"] or "").lower() == str(params[0]).lower():
                    self._row = dict(c)
                    break
        elif s.startswith("SELECT * FROM PUBLIC.CLIENTES_CONSULTORIA WHERE ID"):
            c = clientes.get(int(params[0]))
            self._row = dict(c) if c else None
        elif s.startswith("UPDATE PUBLIC.CLIENTES_CONSULTORIA SET ACEITA_OFERTAS_LGPD=TRUE"):
            protocolo, agora, email, cid = params
            c = clientes[int(cid)]
            c.update(aceita_ofertas_lgpd=True,
                     ofertas_lgpd_protocolo=protocolo,
                     ofertas_lgpd_registrado_em=agora,
                     ofertas_lgpd_registrado_por=email,
                     ofertas_lgpd_revogado_em=None,
                     ofertas_lgpd_revogado_por=None)
            self._row = {"id": cid}
        elif s.startswith("UPDATE PUBLIC.CLIENTES_CONSULTORIA SET ACEITA_OFERTAS_LGPD=FALSE"):
            agora, email, cid = params
            c = clientes[int(cid)]
            c.update(aceita_ofertas_lgpd=False,
                     ofertas_lgpd_revogado_em=agora,
                     ofertas_lgpd_revogado_por=email)
            self._row = {"id": cid}
        elif s.startswith("INSERT INTO PUBLIC.PARCEIRO_AUDITORIA"):
            ESTADO["auditoria"].append(params)
            self._row = None
        else:
            raise AssertionError(f"SQL nao simulado: {sql[:90]}")

    def fetchone(self):
        return self._row

    def fetchall(self):
        return []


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
app.config["LOGIN_REQUIRED_API"] = lambda fn: fn
app.register_blueprint(parceiros_bp)

CTX = {}


@app.before_request
def _ctx():
    request.usuario_ctx = dict(CTX)


def chamar(metodo, url, ctx, corpo=None):
    CTX.clear()
    CTX.update(ctx)
    with app.test_client() as c:
        r = c.open(url, method=metodo, json=corpo)
        return r.status_code, (r.get_json(silent=True) or {})


ADM = {"usuario_id": "1", "empresa_id": "1", "email": "adm@lca.test",
       "role": "SUPERADMIN"}
CONSULTOR = dict(ADM, role="CONSULTOR")
PARCEIRO = {"usuario_id": "9", "empresa_id": "1",
            "email": "parc@lca.test", "role": "PARCEIRO_PAY"}
EMPRESA = {"usuario_id": "2", "empresa_id": "7",
           "email": "dono@mercadoexemplo.test", "role": "ADMIN_CLIENTE"}
CLIENTE = dict(EMPRESA, role="CLIENTE")
OUTRA = {"usuario_id": "3", "empresa_id": "8",
         "email": "dono@outra.test", "role": "ADMIN_CLIENTE"}
SEM_CADASTRO = {"usuario_id": "99", "empresa_id": "10",
                "email": "sem@cadastro.test", "role": "ADMIN_CLIENTE"}

# --- vazio: GET sem registro -------------------------------------------
st, d = chamar("GET", "/api/lgpd/ofertas", EMPRESA)
check("GET vazio 200 sem_registro", st == 200
      and d.get("status") == "sem_registro"
      and d.get("aceita_ofertas_lgpd") is False)
check("GET empresa pode_registrar", d.get("pode_registrar") is True)
st, d = chamar("GET", "/api/lgpd/ofertas?empresa_id=7", ADM)
check("GET ADM consulta inspecionada somente leitura", st == 200
      and d.get("cliente_id") == 1 and d.get("pode_registrar") is False)
st, d = chamar("GET", "/api/lgpd/ofertas?cliente_id=2", ADM)
check("legado ja gravado continua valendo (ativo)", st == 200
      and d.get("status") == "ativo"
      and d.get("aceita_ofertas_lgpd") is True)
st, d = chamar("GET", "/api/lgpd/ofertas?empresa_id=7", OUTRA)
check("GET outra empresa 403", st == 403)
st, d = chamar("GET", "/api/lgpd/ofertas?cliente_id=1", OUTRA)
check("GET cliente de outra empresa 403", st == 403)
st, d = chamar("GET", "/api/lgpd/ofertas", PARCEIRO)
check("GET parceiro 403", st == 403)
st, d = chamar("GET", "/api/lgpd/ofertas?empresa_id=7", CONSULTOR)
check("A3 GET consultor ofertas qualquer empresa 403", st == 403
      and d.get("erro_codigo") == "lgpd-sem-permissao")
st, d = chamar("GET", "/api/lgpd/ofertas?cliente_id=1", CONSULTOR)
check("A3 GET consultor ofertas por cliente 403", st == 403)
st, d = chamar("GET", "/api/lgpd/ofertas", SEM_CADASTRO)
check("GET sem cadastro vinculado sem_cadastro", st == 200
      and d.get("status") == "sem_cadastro")

# --- ADM nao registra nem revoga (rota nova e rota antiga) --------------
for nome, ctx in (("SUPERADMIN", ADM), ("CONSULTOR", CONSULTOR),
                  ("PARCEIRO", PARCEIRO)):
    st, d = chamar("POST", "/api/lgpd/ofertas", ctx,
                   {"acao": "registrar", "cliente_id": 1})
    check(f"{nome} registrar rota nova 403 lgpd-so-empresa", st == 403
          and d.get("erro_codigo") == "lgpd-so-empresa")
    st, d = chamar("POST", "/api/lgpd/ofertas", ctx, {"acao": "revogar"})
    check(f"{nome} revogar rota nova 403", st == 403)
    st, d = chamar("POST", "/api/parceiros/clientes/1/consentimento", ctx,
                   {"aceita_ofertas_lgpd": True})
    check(f"{nome} rota antiga permitir 403", st == 403
          and d.get("erro_codigo") == "lgpd-so-empresa")
    st, d = chamar("POST", "/api/parceiros/clientes/2/consentimento", ctx,
                   {"aceita_ofertas_lgpd": False})
    check(f"{nome} rota antiga revogar legado 403", st == 403)
check("nada gravado nas recusas (cliente 1 segue sem consentimento)",
      ESTADO["clientes"][1]["aceita_ofertas_lgpd"] is False
      and ESTADO["clientes"][1]["ofertas_lgpd_protocolo"] is None)
check("legado segue ativo apos tentativas do ADM",
      ESTADO["clientes"][2]["aceita_ofertas_lgpd"] is True)
check("sem auditoria nas recusas", ESTADO["auditoria"] == [])

# --- entrada vazia/errada da empresa ------------------------------------
for nome, corpo in (
        ("corpo vazio", {}),
        ("sem acao", {"cliente_id": 1}),
        ("acao invalida", {"acao": "aceitar"}),
        ("tipo errado", {"aceita_ofertas_lgpd": "sim"})):
    st, d = chamar("POST", "/api/lgpd/ofertas", EMPRESA, corpo)
    check(f"empresa {nome} 400", st == 400 and bool(d.get("erro")))
check("nada gravado nos 400",
      ESTADO["clientes"][1]["aceita_ofertas_lgpd"] is False)

st, d = chamar("POST", "/api/lgpd/ofertas", EMPRESA, {"acao": "revogar"})
check("revogar sem vigente 409", st == 409)
st, d = chamar("POST", "/api/lgpd/ofertas", SEM_CADASTRO,
               {"acao": "registrar"})
check("sem cadastro vinculado registrar 409", st == 409
      and d.get("erro_codigo") == "ofertas-sem-cadastro")

# --- empresa registra de verdade (cliente_id do corpo ignorado) ----------
st, d = chamar("POST", "/api/lgpd/ofertas", EMPRESA,
               {"acao": "registrar", "cliente_id": 3})
check("empresa registra 200 ativo", st == 200
      and d.get("status") == "ativo"
      and d.get("aceita_ofertas_lgpd") is True, f"{st} {d}")
check("cadastro vem da sessao, nao do corpo",
      d.get("cliente_id") == 1
      and ESTADO["clientes"][3]["aceita_ofertas_lgpd"] is False)
check("protocolo real OFERTAS-EDRAS-AAAA-XXXXXXXX",
      str(d.get("protocolo") or "").startswith("OFERTAS-EDRAS-")
      and len(d["protocolo"].rsplit("-", 1)[1]) == 8)
check("registrado_por e o e-mail da empresa",
      d.get("registrado_por") == "dono@mercadoexemplo.test"
      and bool(d.get("registrado_em")))
check("auditoria gravada", len(ESTADO["auditoria"]) == 1)

st, d = chamar("GET", "/api/lgpd/ofertas?empresa_id=7", ADM)
check("ADM ve status/protocolo somente leitura", st == 200
      and d.get("status") == "ativo" and d.get("protocolo")
      and d.get("pode_registrar") is False)
st, d = chamar("GET", "/api/lgpd/ofertas", OUTRA)
check("outra empresa nao ve (sem_registro dela)", st == 200
      and d.get("cliente_id") == 3 and d.get("status") == "sem_registro")

# --- empresa revoga (trava parceiro na hora: flag cai) ---------------------
st, d = chamar("POST", "/api/lgpd/ofertas", CLIENTE, {"acao": "revogar"})
check("empresa revoga 200", st == 200 and d.get("status") == "revogado"
      and d.get("aceita_ofertas_lgpd") is False
      and bool(d.get("revogado_em")))
check("flag da carteira caiu na hora",
      ESTADO["clientes"][1]["aceita_ofertas_lgpd"] is False)
st, d = chamar("POST", "/api/lgpd/ofertas", EMPRESA, {"acao": "revogar"})
check("revogar de novo 409", st == 409)
st, d = chamar("POST", "/api/lgpd/ofertas", EMPRESA,
               {"aceita_ofertas_lgpd": True})
check("registrar de novo via aceita_ofertas_lgpd 200", st == 200
      and d.get("status") == "ativo" and d.get("revogado_em") is None)

# --- falha de conexao: 500 sem sucesso falso --------------------------------
ESTADO["falhar"] = True
st, d = chamar("POST", "/api/lgpd/ofertas", EMPRESA, {"acao": "revogar"})
check("falha de conexao revogar 500", st == 500
      and "Nada foi registrado" in (d.get("erro") or ""))
st, d = chamar("GET", "/api/lgpd/ofertas", EMPRESA)
check("falha de conexao GET 500", st == 500)
ESTADO["falhar"] = False
st, d = chamar("GET", "/api/lgpd/ofertas", EMPRESA)
check("apos falha, status segue ativo (nada fingido)",
      st == 200 and d.get("status") == "ativo")

# --- front: bloco da empresa + ADM somente leitura ---------------------------
raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
html = open(os.path.join(raiz, "static", "index.html"),
            encoding="utf-8").read()
check("front tem bloco de ofertas na aba LGPD",
      "Consentimento de ofertas de parceiros" in html
      and "btn-ofertas-lgpd-registrar" in html
      and "btn-ofertas-lgpd-revogar" in html
      and "ofertas-lgpd-status-texto" in html)
check("front aviso somente leitura de ofertas",
      "ofertas-lgpd-aviso-somente-leitura" in html
      and "o consentimento de ofertas só pode ser dado pela própria "
          "empresa" in html)
check("front desabilita botoes de ofertas sem papel CLIENTE",
      "btn-ofertas-lgpd-registrar', 'btn-ofertas-lgpd-revogar'" in html)
check("front guarda registrar/revogar ofertas por papel",
      "function registrarConsentimentoOfertas()" in html
      and "function revogarConsentimentoOfertas()" in html
      and html.count("if (!lgpdPodeRegistrar())") >= 4)
check("front chama a rota da empresa", "/api/lgpd/ofertas" in html)
check("front nao chama mais a rota antiga do ADM",
      "/consentimento'" not in html
      and "alternarConsentimentoOfertas" not in html
      and "Permitir ofertas" not in html)
# Console unico (22/12): card de parceiros do ADM mora no
# /static/admin.html, nao mais no painel.
admin_html = open(os.path.join(raiz, "static", "admin.html"),
                  encoding="utf-8").read()
check("card parceiros ADM somente leitura (console unico)",
      "aqui o status é somente leitura" in admin_html
      and 'id="card-parceiros-adm"' in admin_html
      and 'id="card-parceiros-adm"' not in html)

print()
if FALHAS:
    print(f"{len(FALHAS)} FALHA(S): {FALHAS}")
    sys.exit(1)
print("TODOS OS CASOS OK")
