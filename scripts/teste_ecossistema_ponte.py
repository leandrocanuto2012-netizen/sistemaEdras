"""Teste do indicador de ecossistema (selo LcA Dash AI / LcA EDRAS 360).

Texto puro, sem framework e sem rede/banco reais:
python scripts/teste_ecossistema_ponte.py

Cobre verde só com autorizado=true confirmado, vermelho para
revogado/não autorizado, sem vínculo (rota, sessão sem empresa),
ERP fora do ar/timeout = vermelho claro, 404 (rota de estado ainda
não exposta pelo ERP) = vermelho, segredo ausente, resposta
malformada, cliente tentando consultar outra empresa (403), admin
consultando por código e assinatura cancelada. Sai 1 se algo falhar.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from flask import Flask  # noqa: E402

from routes import routes_ponte_erp as ponte  # noqa: E402
from routes.routes_ponte_erp import (  # noqa: E402
    consultar_estado_erp,
    interpretar_resposta_estado,
    ponte_erp_bp,
)

FALHAS = []


def confere(nome, condicao, detalhe=""):
    print(("PASS " if condicao else "FAIL ") + nome
          + ("" if condicao else f" :: {detalhe}"))
    if not condicao:
        FALHAS.append(nome)


class RespFake:
    def __init__(self, status, dados=None, json_quebrado=False):
        self.status_code = status
        self._dados = dados
        self._quebrado = json_quebrado

    def json(self):
        if self._quebrado:
            raise ValueError("não é JSON")
        return self._dados


def get_fake(resp=None, excecao=None):
    def _get(url, params=None, headers=None, timeout=None):
        assert url.endswith("/api/ponte-edras/estado"), url
        assert headers.get("X-Ponte-Secret") == "segredo-teste", headers
        assert params.get("empresa_id") == 2, params
        if excecao:
            raise excecao
        return resp
    return _get


# --- Interpretação pura da resposta do ERP -------------------------------
e = interpretar_resposta_estado(200, {"autorizado": True,
                                      "autorizado_em": "2026-12-13T10:00:00"})
confere("verde: autorizado=true", e["ligado"] and e["motivo"] == "ligado"
        and e["selo"] == "LcA Dash AI", e)
e = interpretar_resposta_estado(200, {"autorizado": False})
confere("vermelho: autorizado=false (revogado)",
        not e["ligado"] and e["motivo"] == "nao_autorizado"
        and e["selo"] == "LcA EDRAS 360", e)
e = interpretar_resposta_estado(403, {"erro": "sem opt-in"})
confere("vermelho: 403 sem autorização",
        not e["ligado"] and e["motivo"] == "nao_autorizado", e)
e = interpretar_resposta_estado(404, None)
confere("vermelho: 404 estado não confirmado",
        not e["ligado"] and e["motivo"] == "estado_indisponivel", e)
for status in (401, 503):
    e = interpretar_resposta_estado(status, None)
    confere(f"vermelho: {status} ponte desligada",
            not e["ligado"] and e["motivo"] == "ponte_desligada", e)
for dados in (None, {}, {"autorizado": "sim"}, {"autorizado": 1}, []):
    e = interpretar_resposta_estado(200, dados)
    confere(f"vermelho: 200 malformado {dados!r}",
            not e["ligado"] and e["motivo"] == "estado_indisponivel", e)

# --- Consulta servidor a servidor (fake, sem rede) -----------------------
e = consultar_estado_erp(2, http_get=get_fake(RespFake(200, {"autorizado": True})),
                         segredo="segredo-teste", base="https://erp.exemplo",
                         usar_cache=False)
confere("consulta: verde confirmado pelo ERP", e["ligado"], e)
e = consultar_estado_erp(2, http_get=get_fake(excecao=TimeoutError("timeout")),
                         segredo="segredo-teste", base="https://erp.exemplo",
                         usar_cache=False)
confere("consulta: ERP fora do ar = vermelho claro",
        not e["ligado"] and e["motivo"] == "erp_inacessivel"
        and "LcA-ERP" in e["mensagem"], e)
e = consultar_estado_erp(2, http_get=get_fake(RespFake(200, json_quebrado=True)),
                         segredo="segredo-teste", base="https://erp.exemplo",
                         usar_cache=False)
confere("consulta: resposta não-JSON = vermelho",
        not e["ligado"] and e["motivo"] == "estado_indisponivel", e)
chamou = []
e = consultar_estado_erp(2, http_get=lambda *a, **k: chamou.append(1),
                         segredo="", base="https://erp.exemplo",
                         usar_cache=False)
confere("consulta: sem segredo não chama o ERP e fica vermelho",
        not e["ligado"] and e["motivo"] == "ponte_desligada" and not chamou, e)

e = consultar_estado_erp(2, http_get=get_fake(RespFake(401, {"erro": "segredo"})),
                         segredo="segredo-teste", base="https://erp.exemplo",
                         usar_cache=False)
confere("consulta: segredo errado = vermelho, nunca verde falso",
        not e["ligado"] and e["motivo"] == "ponte_desligada", e)

# Autorizar -> verde; revogar -> vermelho assim que o cache de 30s vence
# (vincular/desvincular limpa o cache na hora; revogação no ERP reflete
# em até 30s).
estado_erp = {"autorizado": True}
def get_mutavel(url, params=None, headers=None, timeout=None):
    return RespFake(200, dict(estado_erp))
ponte._cache_estado.clear()
e = consultar_estado_erp(7, http_get=get_mutavel, segredo="segredo-teste",
                         base="https://erp.exemplo")
confere("revogação: autorizado = verde", e["ligado"], e)
estado_erp["autorizado"] = False
expira, valor = ponte._cache_estado[7]
ponte._cache_estado[7] = (0, valor)  # força o vencimento do cache
e = consultar_estado_erp(7, http_get=get_mutavel, segredo="segredo-teste",
                         base="https://erp.exemplo")
confere("revogação: revogado reflete vermelho",
        not e["ligado"] and e["motivo"] == "nao_autorizado", e)
ponte._cache_estado.clear()

# --- Rotas (app Flask mínimo, auth e banco fakes) ------------------------
app = Flask(__name__)
app.secret_key = "teste"
CTX = {}


def auth_fake(papeis):
    def decorador(fn):
        def wrapper(*args, **kwargs):
            from flask import jsonify, request
            if not CTX.get("usuario_id"):
                return jsonify({"erro": "Não autenticado"}), 401
            if papeis and (CTX.get("role") or "").upper() not in papeis:
                return jsonify({"erro": "restrito"}), 403
            request.usuario_ctx = dict(CTX)
            return fn(*args, **kwargs)
        wrapper.__name__ = fn.__name__
        return wrapper
    return decorador


app.config["LOGIN_REQUIRED_API"] = auth_fake(None)
app.config["ADMIN_REQUIRED_API"] = auth_fake({"ADMIN", "SUPERADMIN", "CONSULTOR"})

BANCO = {"vinculo": None, "assinatura": None}


class CurFake:
    def __init__(self):
        self._row = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        s = " ".join(sql.split()).lower()
        if "to_regclass('public.assinaturas')" in s:
            self._row = {"reg": "assinaturas"}
        elif "from public.assinaturas" in s:
            self._row = ({"status": BANCO["assinatura"]}
                         if BANCO["assinatura"] else None)
        elif "from public.ponte_erp_vinculos" in s:
            self._row = ({"erp_empresa_id": BANCO["vinculo"]}
                         if BANCO["vinculo"] else None)
        else:
            self._row = None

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


app.config["GET_DB"] = lambda: ConnFake()
app.register_blueprint(ponte_erp_bp)
cliente = app.test_client()

# Sem login: 401.
r = cliente.get("/api/ponte-erp/ecossistema")
confere("rota: sem login 401", r.status_code == 401, r.status_code)

# Cliente sem vínculo: vermelho sem_vinculo.
CTX.update(usuario_id="u1", empresa_id="emp-edras-1", role="CLIENTE",
           email="cliente@exemplo.com")
BANCO.update(vinculo=None, assinatura="TRIAL")
r = cliente.get("/api/ponte-erp/ecossistema")
d = r.get_json()
confere("rota: sem vínculo = vermelho",
        r.status_code == 200 and not d["ligado"]
        and d["motivo"] == "sem_vinculo" and d["selo"] == "LcA EDRAS 360", d)

# Cliente tentando consultar o código de outra empresa: 403.
r = cliente.get("/api/ponte-erp/ecossistema?erp_empresa_id=2")
confere("rota: cliente não consulta outra empresa (403)",
        r.status_code == 403, r.status_code)

# Assinatura cancelada: vermelho mesmo com vínculo.
BANCO.update(vinculo=2, assinatura="CANCELADA")
r = cliente.get("/api/ponte-erp/ecossistema")
d = r.get_json()
confere("rota: assinatura cancelada = vermelho",
        not d["ligado"] and d["motivo"] == "assinatura_cancelada", d)

# Com vínculo e ERP autorizando: verde (consulta fake via monkeypatch).
BANCO.update(vinculo=2, assinatura="ATIVA")
original = ponte.consultar_estado_erp
ponte.consultar_estado_erp = lambda erp_id, **k: ponte._estado(True, "ligado")
try:
    r = cliente.get("/api/ponte-erp/ecossistema")
    d = r.get_json()
    confere("rota: vinculado + autorizado = verde LcA Dash AI",
            d["ligado"] and d["selo"] == "LcA Dash AI", d)
    # Admin por código também.
    CTX.update(role="ADMIN")
    r = cliente.get("/api/ponte-erp/ecossistema?erp_empresa_id=2")
    confere("rota: admin consulta por código",
            r.status_code == 200 and r.get_json()["ligado"], r.status_code)
finally:
    ponte.consultar_estado_erp = original

print(f"\n{len(FALHAS)} falha(s)" if FALHAS else "\nTODOS PASS")
sys.exit(1 if FALHAS else 0)
