"""Visao 360 do proprio cliente espelhado (Leandro 23/12/2026).

Administrador so puxa o relatorio pelo Console ADM; quem tem a
visao 360 e o cliente, e so a dele. Prova: meu-360 resolve a
empresa da sessao/vinculo (parametro de outra empresa e ignorado),
admin e recusado nesta rota, sem vinculo e verde desligado
respondem honesto sem dado velho, e o front tem o botao do cliente
reaproveitando a pagina do relatorio espelhado.

python scripts/teste_cliente_360_espelhado.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from flask import Flask  # noqa: E402

import routes.routes_ponte_erp as ponte  # noqa: E402

FALHAS = []
TOTAL = [0]


def confere(nome, cond, detalhe=""):
    TOTAL[0] += 1
    print(("PASS " if cond else "FAIL ") + nome
          + ("" if cond else f" :: {detalhe}"))
    if not cond:
        FALHAS.append(nome)


app = Flask(__name__)
app.secret_key = "teste"
app.config["LOGIN_REQUIRED_API"] = lambda fn: fn
app.config["ADMIN_REQUIRED_API"] = lambda fn: fn
app.register_blueprint(ponte.ponte_erp_bp)
os.environ["PONTE_EDRAS_SECRET"] = "segredo-teste"

DADOS_ERP = {
    "empresa": {"id": 987, "nome": "Empresa Generica 987 Ltda"},
    "autorizado_em": "2026-12-23T21:51:00-03:00",
    "gerado_em": "2026-12-23T22:00:00-03:00",
    "periodo": {"inicio": "2026-09-25", "fim": "2026-12-23"},
    "faturamento": {"mes_atual": 1460, "mes_anterior": 0,
                    "total_90d": 1460},
    "resultado": {"receitas_90d": 1460, "despesas_90d": 400,
                  "resultado_90d": 1060, "margem_pct": 72.6},
    "contas": {"a_receber_aberto": 1260, "a_pagar_aberto": 0,
               "vencidas_qtd": 0, "vencidas_valor": 0},
    "estoque": {"itens": 3, "valor_estoque": 100,
                "abaixo_minimo_qtd": 0},
    "vendas": {"qtd_90d": 6, "ticket_medio": 243.33},
    "clientes": {"ativos_qtd": 1},
}


class RespFake:
    def __init__(self, status, dados):
        self.status_code = status
        self._dados = dados

    def json(self):
        return self._dados


chamadas = []
estado = {"status": 200, "vinculo": 987}


def get_fake(url, params=None, headers=None, timeout=None):
    chamadas.append((url, params))
    return RespFake(estado["status"], DADOS_ERP)


ponte.requests.get = get_fake
ponte._assinatura_cancelada = lambda cur, empresa_id: False
ponte._vinculo_da_empresa = lambda cur, empresa_id: estado["vinculo"]


class CurFake:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class ConnFake:
    def cursor(self):
        return CurFake()

    def commit(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


ponte._get_db = lambda: ConnFake()


def chamar(role, empresa_id, query=""):
    with app.test_client() as c:
        with c.session_transaction() as sess:
            sess["usuario_id"] = "u1"
            sess["empresa_id"] = empresa_id
            sess["email"] = "cliente@teste.local"
            sess["role"] = role
        r = c.get("/api/ponte-erp/meu-360" + query)
        return r.status_code, r.get_json()


# Cliente vinculado verde: ve a propria visao, parametro ignorado.
chamadas.clear()
status, corpo = chamar("ADMIN_CLIENTE", "empresa-cliente-1",
                       "?empresa_id=654&erp_empresa_id=654")
confere("cliente ve a propria visao 360 espelhada",
        status == 200 and corpo.get("ligado") is True
        and corpo.get("visao") == "cliente"
        and corpo.get("erp_empresa_id") == 987
        and corpo["empresa"]["nome"].startswith("Empresa Generica"),
        corpo)
confere("parametro de outra empresa e ignorado (so a do vinculo)",
        chamadas and chamadas[0][1] == {"empresa_id": 987}, chamadas)

# Administrador nesta rota: recusado, puxa pelo Console ADM.
status, corpo = chamar("SUPERADMIN", "")
confere("admin recusado no meu-360 (relatorio e pelo console)",
        status == 403 and corpo.get("codigo") == "admin_use_console",
        corpo)

# Sem vinculo: honesto, sem chamar o ERP, sem dado velho.
estado["vinculo"] = None
chamadas.clear()
status, corpo = chamar("ADMIN_CLIENTE", "empresa-cliente-1")
confere("sem vinculo responde honesto sem chamar o ERP",
        status == 200 and corpo.get("ligado") is False
        and corpo.get("motivo") == "sem_vinculo" and not chamadas,
        corpo)

# Verde desligado no ERP (403): corta na hora, desconectado honesto.
estado["vinculo"] = 987
estado["status"] = 403
status, corpo = chamar("ADMIN_CLIENTE", "empresa-cliente-1")
confere("verde desligado corta e diz desconectado",
        status == 200 and corpo.get("ligado") is False
        and corpo.get("motivo") == "nao_autorizado"
        and "indicadores" not in corpo, corpo)
estado["status"] = 200

# Front: botao do cliente + reaproveita pagina do relatorio.
raiz = os.path.join(os.path.dirname(__file__), "..")
with open(os.path.join(raiz, "static", "index.html"),
          encoding="utf-8") as f:
    html = f.read()
confere("front tem Minha visao 360 do cliente",
        "btn-minha-visao-360" in html
        and "abrirMinhaVisao360" in html
        and "/api/ponte-erp/meu-360" in html
        and "meu_360" in html)
confere("cliente reaproveita relatorio espelhado sem console ADM",
        "clienteProprio" in html
        and "Voltar ao meu painel" in html)
confere("visao 360 do cliente e painel com graficos/itens, nao relatorio",
        "visao-360-cliente-espelhado" in html
        and "renderizarVisao360Cliente" in html
        and "visao360-graficos" in html
        and "visao360-cards" in html
        and "visao360-itens" in html
        and "Relatório 360° / Imprimir" in html
        and "abrirRelatorioDaVisao360" in html
        and "voltarVisao360Cliente" in html)

# Login por matricula do ERP (regra 23/12 23:07): mesma matricula e
# senha, validada no ERP; desligou desabilita, religou reabilita.
provisionados = []
ponte._provisionar_usuario_espelhado = (
    lambda cur, erp_id, matricula, nome=None, empresa_nome=None,
    segmento=None, ativo=True: provisionados.append(
        (erp_id, matricula, ativo)) or {
            "usuario_id": "u-espelhado", "empresa_id": "emp-edras-987",
            "criado": ativo, "ativo": ativo})
estado_login = {"status": 200}


class RespPostFake:
    def __init__(self, status, dados):
        self.status_code = status
        self._dados = dados

    def json(self):
        return self._dados


def post_fake(url, json=None, headers=None, timeout=None):
    assert headers.get("X-Ponte-Secret") == "segredo-teste"
    assert json["empresa_id"] == 987 and json["matricula"] == "ADM-GENERICO-987"
    if estado_login["status"] == 403:
        return RespPostFake(403, {"ok": False,
                                  "codigo": "verde_desligado"})
    if json["senha"] != "senha-generica":
        return RespPostFake(401, {"ok": False})
    return RespPostFake(200, {"ok": True, "nome": "ADM Teste",
                              "empresa_nome": "Empresa Generica 987",
                              "segmento": "logistica_armazens"})


ponte.requests.post = post_fake
with app.test_client() as c:
    r = c.post("/api/ponte-erp/login-matricula", json={
        "empresa_codigo": 987, "matricula": "ADM-GENERICO-987",
        "senha": "senha-generica"})
    corpo = r.get_json()
    confere("login matricula ERP abre so a propria empresa",
            r.status_code == 200 and corpo.get("ok") is True
            and corpo["usuario"]["empresa_id"] == "emp-edras-987"
            and corpo.get("redirect") == "/entrar?meu_360=1", corpo)
    r = c.post("/api/ponte-erp/login-matricula", json={
        "empresa_codigo": 987, "matricula": "ADM-GENERICO-987",
        "senha": "errada"})
    confere("senha errada do ERP e recusada",
            r.status_code == 401, r.get_json())
    estado_login["status"] = 403
    r = c.post("/api/ponte-erp/login-matricula", json={
        "empresa_codigo": 987, "matricula": "ADM-GENERICO-987",
        "senha": "senha-generica"})
    corpo = r.get_json()
    confere("verde desligado desabilita e recusa com motivo",
            r.status_code == 403
            and corpo.get("codigo") == "verde_desligado"
            and provisionados[-1] == (987, "ADM-GENERICO-987", False), corpo)
    estado_login["status"] = 200
    r = c.post("/api/ponte-erp/usuario-espelhado/estado",
               json={"erp_empresa_id": 987, "matricula": "ADM-GENERICO-987",
                     "autorizado": True},
               headers={"X-Ponte-Secret": "segredo-teste"})
    confere("religar reabilita o mesmo usuario sem duplicar",
            r.status_code == 200
            and provisionados[-1] == (987, "ADM-GENERICO-987", True),
            r.get_json())
    r = c.post("/api/ponte-erp/usuario-espelhado/estado",
               json={"erp_empresa_id": 987, "matricula": "ADM-GENERICO-987",
                     "autorizado": False},
               headers={"X-Ponte-Secret": "errado"})
    confere("estado sem segredo da ponte e recusado",
            r.status_code == 401, r.get_json())

# Backfill: empresa ja verde antes do usuario automatico ganha o
# usuario do ADM ao ler as autorizadas, sem desligar/religar.
class RespGetFake:
    status_code = 200

    def json(self):
        return {"ok": True, "empresas": [
            {"empresa_id": 654, "nome": "Empresa Generica 654",
             "segmento": "restaurante", "autorizado_em": "2026-12-24",
             "adm_matricula": "ADM-GENERICO-654",
             "adm_nome": "ADM Generico"},
            {"empresa_id": 9, "nome": "Sem ADM registrado",
             "segmento": None, "autorizado_em": None}]}


ponte.requests.get = lambda url, headers=None, timeout=None: RespGetFake()
antes = len(provisionados)
with app.app_context():
    lista = ponte.buscar_autorizadas_erp()
confere("backfill provisiona ADM de empresa ja verde generica uma vez",
        lista is not None and len(lista) == 2
        and provisionados[antes:] == [(654, "ADM-GENERICO-654", True)],
        provisionados[antes:])

# Producao sem entrada forcada: tela do usuario, console e ponte nao
# podem conter empresa/matracula/senha de teste; tudo vem do banco/API.
producao = ""
for rel in ("static/index.html", "static/admin.html",
            "routes/routes_ponte_erp.py"):
    with open(os.path.join(raiz, rel), encoding="utf-8") as f:
        producao += f.read()
confere("producao sem administrador/empresa forcados",
        not any(x in producao for x in (
            "2214", "2312", "ADM-TESTE", "teste1234", "Teste@",
            'placeholder="Ex.: 4"')))

print(f"\n{TOTAL[0] - len(FALHAS)}/{TOTAL[0]} checks")
sys.exit(1 if FALHAS else 0)
