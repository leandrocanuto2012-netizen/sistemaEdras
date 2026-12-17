"""Teste de mesa: aceite LGPD so pela propria empresa.

Sem banco real: cursor fake em memoria simula configuracoes_sistema.

Regra: ADM inspecionando ve status/log (somente leitura) e NAO
registra nem revoga aceite em nome da empresa — a rota recusa com
403 mesmo chamando direto. So ADMIN_CLIENTE/CLIENTE, na propria
empresa (empresa_id sempre da sessao).

Casos: ADM registra/revoga 403 nada gravado; parceiro 403; empresa
registra 200 com protocolo e leitura de volta; revoga 200; revogar
sem vigente 409; corpo vazio/sem acao/permissoes vazias/tipo errado
400; GET vazio sem_registro; GET ADM de outra empresa (consulta);
GET empresa de outra empresa 403; falha de conexao 500 sem sucesso
falso; front somente leitura (aviso + disabled + guarda).

Rodar: python3 scripts/teste_lgpd_aceite.py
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
    from routes import routes_lgpd as rl
    from routes.routes_lgpd import lgpd_bp
except ImportError as e:
    print(f"(rotas puladas sem dependências: {e})")
    sys.exit(0)

ESTADO = {"config": {}, "falhar": False}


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
        if s.startswith("CREATE TABLE"):
            self._row = None
        elif s.startswith("SELECT VALOR FROM PUBLIC.CONFIGURACOES_SISTEMA"):
            valor = ESTADO["config"].get(params[0])
            self._row = {"valor": valor} if valor is not None else None
        elif s.startswith("INSERT INTO PUBLIC.CONFIGURACOES_SISTEMA"):
            ESTADO["config"][params[0]] = params[1]
            self._row = None
        else:
            raise AssertionError(f"SQL nao simulado: {sql[:80]}")

    def fetchone(self):
        return self._row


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


rl.get_db = lambda: ConnFake()

app = Flask(__name__)
app.config["LOGIN_REQUIRED_API"] = lambda fn: fn
app.register_blueprint(lgpd_bp)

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
PERM = {"bacen": True, "fiscal": True, "credito": False}

# --- vazio: GET sem registro -------------------------------------------
st, d = chamar("GET", "/api/lgpd/aceite", EMPRESA)
check("GET vazio 200 sem_registro", st == 200
      and d.get("status") == "sem_registro" and d.get("protocolo") is None)
check("GET empresa pode_registrar", d.get("pode_registrar") is True)
st, d = chamar("GET", "/api/lgpd/aceite?empresa_id=7", ADM)
check("GET ADM consulta empresa 200 somente leitura", st == 200
      and d.get("pode_registrar") is False)
st, d = chamar("GET", "/api/lgpd/aceite?empresa_id=7", OUTRA)
check("GET empresa de outra empresa 403", st == 403)
st, d = chamar("GET", "/api/lgpd/aceite", PARCEIRO)
check("GET parceiro 403", st == 403)
st, d = chamar("GET", "/api/lgpd/aceite?empresa_id=7", CONSULTOR)
check("A3 GET consultor consulta qualquer empresa 403", st == 403
      and d.get("erro_codigo") == "lgpd-sem-permissao")

# --- ADM inspecionando nao registra nem revoga --------------------------
for nome, ctx in (("SUPERADMIN", ADM), ("CONSULTOR", CONSULTOR),
                  ("PARCEIRO", PARCEIRO)):
    st, d = chamar("POST", "/api/lgpd/aceite", ctx,
                   {"acao": "registrar", "permissoes": PERM,
                    "empresa_id": "7"})
    check(f"{nome} registrar 403 lgpd-so-empresa", st == 403
          and d.get("erro_codigo") == "lgpd-so-empresa")
    st, d = chamar("POST", "/api/lgpd/aceite", ctx, {"acao": "revogar"})
    check(f"{nome} revogar 403", st == 403)
check("nada gravado nas recusas do ADM", ESTADO["config"] == {})

# --- entrada vazia/errada da empresa ------------------------------------
for nome, corpo in (
        ("corpo vazio", {}),
        ("sem acao", {"permissoes": PERM}),
        ("acao invalida", {"acao": "aceitar", "permissoes": PERM}),
        ("permissoes vazias", {"acao": "registrar", "permissoes": {}}),
        ("todas falsas", {"acao": "registrar",
                          "permissoes": {"bacen": False}}),
        ("tipo errado", {"acao": "registrar",
                         "permissoes": {"bacen": "sim"}})):
    st, d = chamar("POST", "/api/lgpd/aceite", EMPRESA, corpo)
    check(f"empresa {nome} 400", st == 400 and bool(d.get("erro")))
check("nada gravado nos 400", ESTADO["config"] == {})

# --- revogar sem vigente --------------------------------------------------
st, d = chamar("POST", "/api/lgpd/aceite", EMPRESA, {"acao": "revogar"})
check("revogar sem aceite vigente 409", st == 409)

# --- empresa registra de verdade ------------------------------------------
st, d = chamar("POST", "/api/lgpd/aceite", EMPRESA,
               {"acao": "registrar", "permissoes": PERM,
                "empresa_id": "999"})
check("empresa registra 200 ativo", st == 200
      and d.get("status") == "ativo", f"{st} {d}")
check("empresa_id vem da sessao, nao do corpo",
      d.get("empresa_id") == "7"
      and "lgpd_aceite_empresa_7" in ESTADO["config"]
      and "lgpd_aceite_empresa_999" not in ESTADO["config"])
check("protocolo real LGPD-EDRAS-AAAA-XXXXXXXX",
      str(d.get("protocolo") or "").startswith("LGPD-EDRAS-")
      and len(d["protocolo"].rsplit("-", 1)[1]) == 8)
check("permissoes gravadas", d.get("permissoes") == PERM)
check("registrado_por e o e-mail da empresa",
      d.get("registrado_por") == "dono@mercadoexemplo.test")

st, d = chamar("GET", "/api/lgpd/aceite?empresa_id=7", ADM)
check("ADM ve status/log da empresa inspecionada", st == 200
      and d.get("status") == "ativo" and d.get("protocolo")
      and d.get("pode_registrar") is False)
st, d = chamar("GET", "/api/lgpd/aceite", OUTRA)
check("outra empresa nao ve o aceite (sem_registro dela)",
      st == 200 and d.get("status") == "sem_registro")

# --- empresa revoga ---------------------------------------------------------
st, d = chamar("POST", "/api/lgpd/aceite", CLIENTE, {"acao": "revogar"})
check("empresa revoga 200", st == 200 and d.get("status") == "revogado"
      and bool(d.get("revogado_em")))
st, d = chamar("POST", "/api/lgpd/aceite", EMPRESA, {"acao": "revogar"})
check("revogar de novo 409", st == 409)

# --- falha de conexao: 500 sem sucesso falso --------------------------------
ESTADO["falhar"] = True
st, d = chamar("POST", "/api/lgpd/aceite", EMPRESA,
               {"acao": "registrar", "permissoes": PERM})
check("falha de conexao registrar 500", st == 500
      and "Nada foi registrado" in (d.get("erro") or ""))
st, d = chamar("GET", "/api/lgpd/aceite", EMPRESA)
check("falha de conexao GET 500", st == 500)
ESTADO["falhar"] = False
st, d = chamar("GET", "/api/lgpd/aceite", EMPRESA)
check("apos falha, status segue revogado (nada fingido)",
      st == 200 and d.get("status") == "revogado")

# --- front: somente leitura para ADM -----------------------------------------
raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
html = open(os.path.join(raiz, "static", "index.html"),
            encoding="utf-8").read()
check("front tem aviso somente leitura",
      "lgpd-aviso-somente-leitura" in html
      and "só pode ser dado pela própria empresa" in html)
check("front desabilita checkboxes/botoes sem papel CLIENTE",
      "aplicarPermissaoLgpd" in html and "el.disabled = !pode" in html
      and "btn-lgpd-registrar" in html and "btn-lgpd-revogar" in html)
check("front guarda registrar/revogar por papel",
      html.count("if (!lgpdPodeRegistrar())") >= 2)
check("front chama a rota real (sem hash sorteado)",
      "/api/lgpd/aceite" in html and "Math.random" not in html.split(
          "registrarConsentimentoLgpd")[1].split("revogarConsentimentoLgpd")[0])
check("front inspecao consulta empresa inspecionada",
      "lgpdEmpresaInspecionadaId" in html
      and "carregarStatusLgpd()" in html)
check("atualizarStatusLgpd definida (checkbox nao quebra)",
      "function atualizarStatusLgpd()" in html)

print()
if FALHAS:
    print(f"{len(FALHAS)} FALHA(S): {FALHAS}")
    sys.exit(1)
print("TODOS OS CASOS OK")
