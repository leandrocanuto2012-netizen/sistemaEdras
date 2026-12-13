"""Teste do conector para IAs e ferramentas (chaves por empresa).

Texto puro, sem framework e sem rede/banco reais:
python scripts/teste_conector_ia.py

Cobre: gerar 2 chaves (mostradas uma vez, só hash no banco), ler
diagnóstico/relatório da própria empresa (fixture, sem CNPJ/e-mail),
escopo negado 403, sem chave/inválida 401, isolamento entre clientes
(cliente não gerencia nem lê outra empresa; parâmetro empresa_id na
leitura é ignorado), revogar uma (a outra segue), revogar todos
(nenhuma funciona, 401 na hora), auditoria de uso e de gestão (quem
revogou, quando, qual/todos — sem registrar a chave) e OpenAPI.
Funcionário: sem liberação = 403 em toda gestão; liberado gera/usa
dentro do teto, acima do teto = 403 (gerar e usar), só vê/revoga as
chaves dele, não libera ninguém; revogar a liberação corta gestão e
chave na hora (chaves dele revogadas junto); auditoria de liberar/
atualizar/revogar usuário com quem/quando, sem a chave.
Webhooks: segredo uma vez/só hash, HMAC confere e adulterado falha,
SSRF recusado (http, localhost, privado, metadata, DNS privado/
misto, porta, credencial — sem disparar para interno real; destino
e DNS são fakes), evento enfileira e entrega registrada, retry com
backoff, redirect não seguido, revogar um/todos corta pendente,
isolamento entre empresas e funcionário só com pode_webhooks
(revogar a liberação revoga o webhook dele), assinatura
vencendo/vencida com dedup, evento de teste e auditoria sem segredo.
Sai 1 se algo falhar. As chaves/segredos gerados aqui são de teste
e nunca são impressos.
"""

import json
import os
import socket
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from flask import Flask  # noqa: E402

from routes.routes_conector_ia import (  # noqa: E402
    assinar_webhook_com_hash, conector_ia_bp, emitir_evento_webhook,
    escopos_no_teto, estado_chave, hash_chave, mascarar_url,
    processar_fila_webhooks, sanitizar_diagnostico, validar_escopos,
    validar_teto, validar_url_webhook, verificar_assinatura_webhook,
)

FALHAS = []


def confere(nome, condicao, detalhe=""):
    print(("PASS " if condicao else "FAIL ") + nome
          + ("" if condicao else f" :: {detalhe}"))
    if not condicao:
        FALHAS.append(nome)


# --- Funções puras --------------------------------------------------------
confere("escopos: só os de leitura conhecidos",
        validar_escopos(["diagnostico:ler"]) == ["diagnostico:ler"]
        and validar_escopos(["admin"]) is None
        and validar_escopos([]) is None
        and validar_escopos("diagnostico:ler") is None)
confere("teto: vazio vale, inventado não, subconjunto cabe",
        validar_teto([]) == [] and validar_teto(None) == []
        and validar_teto(["admin"]) is None
        and escopos_no_teto(["diagnostico:ler"], ["diagnostico:ler"])
        and not escopos_no_teto(["relatorio:ler"], ["diagnostico:ler"]))
confere("estado: revogada ganha de expirada",
        estado_chave({"revogada_em": "2026-01-01T00:00:00+00:00"}) == "revogada"
        and estado_chave({"expira_em": "2020-01-01T00:00:00+00:00"}) == "expirada"
        and estado_chave({}) == "ativa")
limpo = sanitizar_diagnostico({
    "empresa": {"nome": "Empresa Fixture", "cnpj": "00.000.000/0001-00",
                "setor": "COMERCIO"},
    "numero_conta": "emp-1", "score_geral": 80.0,
    "dados_demonstracao": False, "problemas": [{"titulo": "X", "segredo": 1}],
}, completo=True)
confere("sanitização: sem CNPJ/numero_conta/campos extras",
        "cnpj" not in str(limpo) and "numero_conta" not in limpo
        and "segredo" not in str(limpo["problemas"])
        and limpo["empresa"]["nome"] == "Empresa Fixture", limpo)

# --- Banco fake (interpreta só o SQL do conector) -------------------------
def _usuario(uid, empresa, perfil):
    return {"id": uid, "empresa_id": empresa, "nome": f"Usuário {uid}",
            "email": f"{uid}@exemplo.com", "perfil": perfil,
            "role": perfil, "ativo": True}


BANCO = {
    "chaves": {}, "auditoria": [], "seq": 0, "liberacoes": {},
    "webhooks": {}, "entregas": {}, "assinaturas": [],
    # Usuários existentes por empresa (modelo atual do EDRAS):
    # responsável ADMIN_CLIENTE + funcionários GESTOR.
    "usuarios": {
        "u1": _usuario("u1", "emp-1", "ADMIN_CLIENTE"),
        "u2": _usuario("u2", "emp-2", "ADMIN_CLIENTE"),
        "adm": _usuario("adm", None, "SUPERADMIN"),
        "func1": _usuario("func1", "emp-1", "GESTOR"),
        "func2": _usuario("func2", "emp-1", "GESTOR"),
        "func-outra": _usuario("func-outra", "emp-2", "GESTOR"),
    },
}


class CurFake:
    def __init__(self):
        self._rows = []
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        s = " ".join(sql.split()).lower()
        p = params or ()
        self._rows = []
        self.rowcount = 0
        if s.startswith("create table") or s.startswith("create index") \
                or s.startswith("alter table"):
            return
        if "insert into public.conector_ia_liberacoes" in s:
            (empresa, usuario, gerar, usar, ler, revogar, rev_todas,
             webhooks, teto, liberado_por) = p
            anterior = BANCO["liberacoes"].get((empresa, usuario), {})
            BANCO["liberacoes"][(empresa, usuario)] = {
                "empresa_id": empresa, "usuario_id": usuario,
                "pode_gerar": gerar, "pode_usar": usar, "pode_ler": ler,
                "pode_revogar": revogar, "pode_revogar_todas": rev_todas,
                "pode_webhooks": webhooks,
                "escopos_teto": teto, "liberado_por": liberado_por,
                "liberado_em": anterior.get("liberado_em")
                or datetime.now(timezone.utc),
                "atualizado_em": datetime.now(timezone.utc),
                "revogado_em": None, "revogado_por": None,
            }
        elif "update public.conector_ia_liberacoes" in s:
            row = BANCO["liberacoes"][(p[1], p[2])]
            row["revogado_em"] = datetime.now(timezone.utc)
            row["revogado_por"] = p[0]
            row["atualizado_em"] = datetime.now(timezone.utc)
        elif "from public.conector_ia_liberacoes" in s \
                and "and usuario_id" in s:
            row = BANCO["liberacoes"].get((p[0], p[1]))
            self._rows = [row] if row else []
        elif "from public.conector_ia_liberacoes" in s:
            self._rows = [r for (emp, _), r in BANCO["liberacoes"].items()
                          if emp == p[0]]
        elif "from public.usuarios" in s and "where id::text" in s:
            row = BANCO["usuarios"].get(p[0])
            self._rows = [row] if row else []
        elif "from public.usuarios" in s:
            self._rows = [u for u in BANCO["usuarios"].values()
                          if str(u["empresa_id"]) == p[0]]
        elif "insert into public.conector_ia_webhook_entregas" in s:
            (eid, webhook_id, empresa, evento, payload, dedup,
             proxima) = p
            BANCO["entregas"][eid] = {
                "id": eid, "webhook_id": webhook_id,
                "empresa_id": empresa, "evento": evento,
                "payload": payload, "dedup_chave": dedup,
                "estado": "pendente", "tentativas": 0,
                "proxima_tentativa_em": proxima,
                "ultimo_status_http": None, "ultimo_erro": None,
                "criada_em": datetime.now(timezone.utc),
                "atualizada_em": datetime.now(timezone.utc),
                "entregue_em": None,
            }
        elif "from public.conector_ia_webhook_entregas e join" in s:
            agora = p[0]
            empresa = p[1] if len(p) == 3 else None
            limite = p[-1]
            linhas = []
            for e in BANCO["entregas"].values():
                w = BANCO["webhooks"].get(e["webhook_id"])
                if not w or e["estado"] not in (
                        "pendente", "aguardando_retry"):
                    continue
                if e["proxima_tentativa_em"] > agora:
                    continue
                if empresa and e["empresa_id"] != empresa:
                    continue
                linhas.append({
                    **e, "webhook_url": w["url"],
                    "webhook_segredo_hash": w["segredo_hash"],
                    "webhook_revogada_em": w["revogada_em"],
                    "webhook_usuario_id": w["usuario_id"],
                })
            linhas.sort(key=lambda e: e["proxima_tentativa_em"])
            self._rows = linhas[:limite]
        elif "update public.conector_ia_webhook_entregas" in s \
                and "estado = 'cancelada'" in s \
                and "where webhook_id" in s:
            for e in BANCO["entregas"].values():
                if e["webhook_id"] == p[0] and e["estado"] in (
                        "pendente", "aguardando_retry"):
                    e["estado"] = "cancelada"
                    e["ultimo_erro"] = "webhook_revogado"
                    self.rowcount += 1
        elif "update public.conector_ia_webhook_entregas" in s \
                and "estado = 'cancelada'" in s:
            e = BANCO["entregas"].get(p[0])
            if e and e["estado"] in ("pendente", "aguardando_retry"):
                e["estado"] = "cancelada"
                e["ultimo_erro"] = "webhook_revogado"
                self.rowcount = 1
        elif "update public.conector_ia_webhook_entregas" in s \
                and "set estado = 'enviando'" in s:
            e = BANCO["entregas"].get(p[0])
            if e and e["estado"] in ("pendente", "aguardando_retry"):
                e["estado"] = "enviando"
                e["tentativas"] += 1
                self.rowcount = 1
                self._rows = [{"id": e["id"],
                               "tentativas": e["tentativas"]}]
        elif "update public.conector_ia_webhook_entregas" in s \
                and "set estado = %s" in s:
            e = BANCO["entregas"].get(p[5])
            if e and e["estado"] == "enviando":
                e["estado"] = p[0]
                e["proxima_tentativa_em"] = p[1]
                e["ultimo_status_http"] = p[2]
                e["ultimo_erro"] = p[3]
                e["entregue_em"] = p[4]
                self.rowcount = 1
        elif "from public.conector_ia_webhook_entregas" in s \
                and "where dedup_chave" in s:
            self._rows = [e for e in BANCO["entregas"].values()
                          if e["dedup_chave"] == p[0]][:1]
        elif "from public.conector_ia_webhook_entregas" in s \
                and "where webhook_id" in s:
            self._rows = [e for e in BANCO["entregas"].values()
                          if e["webhook_id"] == p[0]][:50]
        elif "from public.conector_ia_webhook_entregas" in s:
            self._rows = [e for e in BANCO["entregas"].values()
                          if e["empresa_id"] == p[0]
                          and e["estado"] in ("pendente",
                                              "aguardando_retry",
                                              "enviando")]
        elif "insert into public.conector_ia_webhooks" in s:
            (wid, empresa, usuario, nome, url, segredo_hash, prefixo,
             eventos) = p
            BANCO["webhooks"][wid] = {
                "id": wid, "empresa_id": empresa, "usuario_id": usuario,
                "nome": nome, "url": url, "segredo_hash": segredo_hash,
                "prefixo": prefixo, "eventos": eventos,
                "criada_em": datetime.now(timezone.utc),
                "revogada_em": None, "revogada_por": None,
                "ultimo_envio_em": None, "ultimo_status": None,
            }
        elif "update public.conector_ia_webhooks" in s \
                and "revogada_em" in s:
            row = BANCO["webhooks"][p[1]]
            row["revogada_em"] = datetime.now(timezone.utc)
            row["revogada_por"] = p[0]
            self.rowcount = 1
        elif "update public.conector_ia_webhooks" in s \
                and "ultimo_envio_em" in s:
            row = BANCO["webhooks"][p[1]]
            row["ultimo_envio_em"] = datetime.now(timezone.utc)
            row["ultimo_status"] = p[0]
            self.rowcount = 1
        elif "from public.conector_ia_webhooks" in s \
                and "where id =" in s:
            row = BANCO["webhooks"].get(p[0])
            self._rows = [row] if row else []
        elif "from public.conector_ia_webhooks" in s:
            self._rows = [w for w in BANCO["webhooks"].values()
                          if w["empresa_id"] == p[0]]
        elif "to_regclass('public.assinaturas')" in s:
            self._rows = [{"reg": "assinaturas"
                           if BANCO["assinaturas"] is not None else None}]
        elif "from public.assinaturas" in s:
            self._rows = [a for a in (BANCO["assinaturas"] or [])
                          if not p or a["empresa_id"] == p[0]]
        elif "insert into public.conector_ia_chaves" in s:
            (cid, empresa, usuario, nome, prefixo, chave_hash,
             escopos, expira) = p
            BANCO["chaves"][cid] = {
                "id": cid, "empresa_id": empresa, "usuario_id": usuario,
                "nome": nome, "prefixo": prefixo, "chave_hash": chave_hash,
                "escopos": escopos, "criada_em": datetime.now(timezone.utc),
                "expira_em": expira, "revogada_em": None,
                "revogada_por": None, "ultimo_uso_em": None,
            }
        elif "insert into public.conector_ia_auditoria" in s:
            BANCO["seq"] += 1
            BANCO["auditoria"].append({
                "id": BANCO["seq"], "chave_id": p[0], "empresa_id": p[1],
                "evento": p[2], "escopo": p[3], "resultado": p[4],
                "status_http": p[5], "ator": p[6], "usuario_id": p[7],
                "criado_em": datetime.now(timezone.utc),
            })
        elif "update public.conector_ia_chaves" in s and "revogada_em" in s:
            row = BANCO["chaves"][p[1]]
            row["revogada_em"] = datetime.now(timezone.utc)
            row["revogada_por"] = p[0]
        elif "update public.conector_ia_chaves" in s and "ultimo_uso_em" in s:
            BANCO["chaves"][p[0]]["ultimo_uso_em"] = datetime.now(timezone.utc)
        elif "from public.conector_ia_chaves" in s and "where chave_hash" in s:
            self._rows = [r for r in BANCO["chaves"].values()
                          if r["chave_hash"] == p[0]][:1]
        elif "from public.conector_ia_chaves" in s and "where id =" in s:
            row = BANCO["chaves"].get(p[0])
            self._rows = [row] if row else []
        elif "from public.conector_ia_chaves" in s:
            self._rows = [r for r in BANCO["chaves"].values()
                          if r["empresa_id"] == p[0]]
        elif "from public.conector_ia_auditoria" in s:
            self._rows = [a for a in reversed(BANCO["auditoria"])
                          if a["empresa_id"] == p[0]][:100]
        else:
            raise AssertionError(f"SQL não previsto no fake: {s}")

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


# --- App mínimo: auth fake + diagnóstico fixture por empresa --------------
app = Flask(__name__)
app.secret_key = "teste"
CTX = {}


def auth_fake(fn):
    def wrapper(*args, **kwargs):
        from flask import jsonify, request
        if not CTX.get("usuario_id"):
            return jsonify({"erro": "Não autenticado"}), 401
        request.usuario_ctx = dict(CTX)
        return fn(*args, **kwargs)
    wrapper.__name__ = fn.__name__
    return wrapper


def diagnostico_fixture(conn, empresa_id, data_inicio, data_fim):
    return {
        "empresa": {"nome": f"Empresa {empresa_id}",
                    "cnpj": "00.000.000/0001-00", "setor": "COMERCIO"},
        "numero_conta": empresa_id,
        "data_inicio": data_inicio, "data_fim": data_fim,
        "dados_demonstracao": False, "fontes_dados": {"lancamentos": True},
        "nivel_confianca": {"nivel": "PRATA", "rotulo": "Prata",
                            "o_que_falta": ["Open Finance"]},
        "score_geral": 81.5, "scores_pilares": [80, 75, 90, 70, 85],
        "margem_bruta": 40.0, "margem_operacional": 18.0,
        "margem_liquida": 12.0, "receita_bruta": 100000.0,
        "lucro_liquido": 12000.0,
        "ecac": {"status_cnd": "REGULAR"},
        "open_finance": {"saldo_consolidado": 50000.0},
        "historico_meses": ["Nov", "Dez"],
        "historico_receitas": [90000, 100000],
        "historico_custos": [80000, 88000],
        "problemas": [{"codigo": "REG-FIN-03", "pilar": "FINANCEIRO",
                       "severidade": "ALTA", "titulo": "Margem apertada",
                       "descricao": "d", "acao": "a", "prazo": "15 dias"}],
    }


# Webhooks: DNS e destino 100% fakes — nenhum disparo real, muito
# menos para endereço interno. IP público de exemplo só como dado.
DNS_FAKE = {
    "hooks.exemplo.com": ["93.184.216.34"],
    "interno.exemplo.com": ["10.0.0.5"],
    "misto.exemplo.com": ["93.184.216.34", "192.168.1.1"],
}
REGISTRO_WEBHOOK = []
RESPOSTAS_WEBHOOK = []


def resolver_fake(host):
    if host not in DNS_FAKE:
        raise socket.gaierror(f"host fake desconhecido: {host}")
    return list(DNS_FAKE[host])


def transporte_fake(url, corpo, headers, timeout, ips):
    REGISTRO_WEBHOOK.append({"url": url, "corpo": corpo,
                             "headers": dict(headers),
                             "timeout": timeout, "ips": list(ips)})
    if RESPOSTAS_WEBHOOK:
        resposta = RESPOSTAS_WEBHOOK.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta
    return 200


app.config["LOGIN_REQUIRED_API"] = auth_fake
app.config["GET_DB"] = lambda: ConnFake()
app.config["CONECTOR_IA_DIAGNOSTICO_FN"] = diagnostico_fixture
app.config["CONECTOR_IA_WEBHOOK_RESOLVER"] = resolver_fake
app.config["CONECTOR_IA_WEBHOOK_TRANSPORTE"] = transporte_fake
app.config["CONECTOR_IA_WEBHOOK_WORKER_AUTOMATICO"] = False
app.register_blueprint(conector_ia_bp)
cliente = app.test_client()

# Sem login, gestão é 401; leitura sem chave é 401; OpenAPI é público.
confere("gestão sem login = 401",
        cliente.get("/api/conector-ia/chaves").status_code == 401)
confere("leitura sem chave = 401",
        cliente.get("/api/conector-ia/v1/diagnostico").status_code == 401)
r = cliente.get("/api/conector-ia/openapi.json")
confere("openapi público com os 3 endpoints",
        r.status_code == 200
        and "/api/conector-ia/v1/diagnostico" in r.get_json()["paths"]
        and "/api/conector-ia/v1/relatorio" in r.get_json()["paths"])

# Cliente da empresa emp-1 cria 2 conectores com nome.
CTX.update(usuario_id="u1", empresa_id="emp-1", role="ADMIN_CLIENTE",
           email="cliente1@exemplo.com")
r = cliente.post("/api/conector-ia/chaves", json={
    "nome": "Assistente da contabilidade",
    "escopos": ["diagnostico:ler"], "expira_dias": 365})
d1 = r.get_json()
chave1 = d1.get("chave") or ""
confere("criar conector 1: 201, chave mostrada uma vez",
        r.status_code == 201 and chave1.startswith("edras_live_")
        and d1["conector"]["nome"] == "Assistente da contabilidade", r.status_code)
r = cliente.post("/api/conector-ia/chaves", json={
    "nome": "BI do sócio",
    "escopos": ["diagnostico:ler", "relatorio:ler"], "expira_dias": 90})
d2 = r.get_json()
chave2 = d2.get("chave") or ""
confere("criar conector 2: 201 com os dois escopos",
        r.status_code == 201 and chave2 and chave2 != chave1, r.status_code)

# No banco, só hash — a chave em si não está guardada em lugar nenhum.
guardado = str(BANCO["chaves"])
confere("banco guarda só o hash, nunca a chave",
        chave1 not in guardado and chave2 not in guardado
        and hash_chave(chave1) in guardado)

# Validações de criação.
confere("sem nome = 400", cliente.post(
    "/api/conector-ia/chaves",
    json={"escopos": ["diagnostico:ler"]}).status_code == 400)
confere("escopo de escrita/inventado = 400", cliente.post(
    "/api/conector-ia/chaves",
    json={"nome": "X", "escopos": ["diagnostico:escrever"]}).status_code == 400)
confere("cliente criando para outra empresa = 403", cliente.post(
    "/api/conector-ia/chaves",
    json={"nome": "X", "escopos": ["diagnostico:ler"],
          "empresa_id": "emp-2"}).status_code == 403)

# Lista: nome, escopos, criado, último uso, estado — sem chave/hash.
r = cliente.get("/api/conector-ia/chaves")
lista = r.get_json()["conectores"]
confere("lista os 2 conectores com estado ativa, sem chave/hash",
        len(lista) == 2
        and all(c["estado"] == "ativa" and c["criada_em"]
                and "ultimo_uso_em" in c for c in lista)
        and chave1 not in r.get_data(as_text=True)
        and "chave_hash" not in r.get_data(as_text=True), lista)

# Leitura com a chave 1: diagnóstico da própria empresa, sem CNPJ.
r = cliente.get("/api/conector-ia/v1/diagnostico",
                headers={"X-API-Key": chave1})
d = r.get_json()
confere("diagnóstico com chave: 200, empresa dona, sem CNPJ",
        r.status_code == 200 and d["empresa"]["nome"] == "Empresa emp-1"
        and d["score_geral"] == 81.5 and "cnpj" not in r.get_data(as_text=True), d)
# Parâmetro empresa_id de outra empresa é ignorado (isolamento).
r = cliente.get("/api/conector-ia/v1/diagnostico?empresa_id=emp-2",
                headers={"X-API-Key": chave1})
confere("isolamento: ?empresa_id=outra não muda a empresa lida",
        r.get_json()["empresa"]["nome"] == "Empresa emp-1")
# Escopo negado: chave 1 não tem relatorio:ler.
r = cliente.get("/api/conector-ia/v1/relatorio",
                headers={"X-API-Key": chave1})
confere("sem escopo do endpoint = 403", r.status_code == 403, r.status_code)
# Chave 2 lê o relatório completo; Bearer também vale.
r = cliente.get("/api/conector-ia/v1/relatorio",
                headers={"Authorization": f"Bearer {chave2}"})
confere("relatório com escopo (Bearer): 200 com indicadores",
        r.status_code == 200 and r.get_json()["receita_bruta"] == 100000.0)
# Chave inválida = 401 genérico.
confere("chave inválida = 401", cliente.get(
    "/api/conector-ia/v1/diagnostico",
    headers={"X-API-Key": "edras_live_00000000_invalida"}).status_code == 401)
# quem-sou testa a chave.
r = cliente.get("/api/conector-ia/v1/quem-sou", headers={"X-API-Key": chave2})
confere("quem-sou: nome e escopos do conector",
        r.status_code == 200 and r.get_json()["conector"] == "BI do sócio")

# Outro cliente (emp-2) não lista nem revoga conector da emp-1.
CTX.update(usuario_id="u2", empresa_id="emp-2", role="ADMIN_CLIENTE",
           email="cliente2@exemplo.com")
r = cliente.get("/api/conector-ia/chaves")
confere("isolamento: outro cliente lista só os dele (nenhum)",
        r.get_json()["conectores"] == [])
r = cliente.post(f"/api/conector-ia/chaves/{d1['conector']['id']}/revogar",
                 json={})
confere("isolamento: outro cliente não revoga conector alheio (404)",
        r.status_code == 404, r.status_code)
confere("isolamento: chave 1 segue funcionando após a tentativa",
        cliente.get("/api/conector-ia/v1/diagnostico",
                    headers={"X-API-Key": chave1}).status_code == 200)

# Revogar UMA: ela cai na hora (401), a outra segue funcionando.
CTX.update(usuario_id="u1", empresa_id="emp-1", role="ADMIN_CLIENTE",
           email="cliente1@exemplo.com")
r = cliente.post(f"/api/conector-ia/chaves/{d1['conector']['id']}/revogar",
                 json={})
confere("revogar uma: 200, 1 revogado",
        r.status_code == 200 and r.get_json()["revogados"] == 1, r.get_json())
confere("revogada = 401 na hora", cliente.get(
    "/api/conector-ia/v1/diagnostico",
    headers={"X-API-Key": chave1}).status_code == 401)
confere("a outra chave segue funcionando", cliente.get(
    "/api/conector-ia/v1/relatorio",
    headers={"X-API-Key": chave2}).status_code == 200)
r = cliente.get("/api/conector-ia/chaves")
estados = {c["nome"]: c["estado"] for c in r.get_json()["conectores"]}
confere("lista mostra revogada x ativa e último uso preenchido",
        estados == {"Assistente da contabilidade": "revogada",
                    "BI do sócio": "ativa"}
        and all(c["ultimo_uso_em"] for c in r.get_json()["conectores"]),
        estados)

# Revogar TODOS: nenhuma funciona mais.
r = cliente.post("/api/conector-ia/chaves/revogar-todas", json={})
confere("revogar todos: 200, revoga a que restava",
        r.status_code == 200 and r.get_json()["revogados"] == 1, r.get_json())
confere("após revogar todos, chave 2 = 401", cliente.get(
    "/api/conector-ia/v1/diagnostico",
    headers={"X-API-Key": chave2}).status_code == 401)
confere("após revogar todos, chave 1 continua 401", cliente.get(
    "/api/conector-ia/v1/diagnostico",
    headers={"X-API-Key": chave1}).status_code == 401)

# Auditoria: criação, uso ok, negação de escopo, revogação individual
# e de todos — com quem revogou e quando, sem a chave registrada.
r = cliente.get("/api/conector-ia/auditoria")
eventos = r.get_json()["auditoria"]
tipos = [a["evento"] for a in eventos]
confere("auditoria registra criar/usar/negar/revogar um/revogar todos",
        tipos.count("conector_criado") == 2
        and "/api/conector-ia/v1/diagnostico" in tipos
        and "conector_revogado" in tipos
        and "conectores_revogados_todos" in tipos
        and any(a["resultado"] == "negado:sem_escopo" for a in eventos)
        and any(a["resultado"] == "negado:revogada" for a in eventos), tipos)
revog = [a for a in eventos if a["evento"] in
         ("conector_revogado", "conectores_revogados_todos")]
confere("auditoria diz quem revogou e quando (um e todos)",
        all(a["ator"] == "cliente1@exemplo.com" and a["criado_em"]
            for a in revog)
        and any(a["chave_id"] == d1["conector"]["id"] for a in revog), revog)
confere("auditoria nunca registra a chave",
        chave1 not in r.get_data(as_text=True)
        and chave2 not in r.get_data(as_text=True)
        and chave1 not in str(BANCO["auditoria"]))

# Admin gerencia conector de uma empresa indicando empresa_id.
CTX.update(usuario_id="adm", empresa_id="", role="SUPERADMIN",
           email="admin@exemplo.com")
r = cliente.post("/api/conector-ia/chaves", json={
    "nome": "Conector do admin", "escopos": ["diagnostico:ler"],
    "empresa_id": "emp-2"})
confere("admin cria para a empresa indicada",
        r.status_code == 201, r.status_code)
chave_adm = r.get_json()["chave"]
r = cliente.get("/api/conector-ia/v1/diagnostico",
                headers={"X-API-Key": chave_adm})
confere("chave do admin lê só a empresa dela (emp-2)",
        r.get_json()["empresa"]["nome"] == "Empresa emp-2")
r = cliente.post("/api/conector-ia/chaves/revogar-todas",
                 json={"empresa_id": "emp-2"})
confere("admin revoga todos da empresa indicada",
        r.status_code == 200 and r.get_json()["revogados"] == 1)
confere("chave revogada pelo admin = 401", cliente.get(
    "/api/conector-ia/v1/diagnostico",
    headers={"X-API-Key": chave_adm}).status_code == 401)


# --- Funcionário sem liberação: 403 claro em toda a gestão ---------------
CTX.update(usuario_id="func1", empresa_id="emp-1", role="GESTOR",
           email="func1@exemplo.com")
r = cliente.get("/api/conector-ia/chaves")
confere("funcionário sem liberação: listar = 403 claro",
        r.status_code == 403
        and r.get_json()["codigo"] == "sem_liberacao_conector", r.get_json())
confere("funcionário sem liberação: gerar = 403", cliente.post(
    "/api/conector-ia/chaves",
    json={"nome": "X", "escopos": ["diagnostico:ler"]}).status_code == 403)
confere("funcionário sem liberação: auditoria = 403",
        cliente.get("/api/conector-ia/auditoria").status_code == 403)
confere("funcionário sem liberação: revogar todos = 403", cliente.post(
    "/api/conector-ia/chaves/revogar-todas", json={}).status_code == 403)
confere("funcionário sem liberação: ver usuários/liberações = 403",
        cliente.get("/api/conector-ia/usuarios").status_code == 403)
r = cliente.get("/api/conector-ia/meu-acesso")
confere("meu-acesso diz liberado=false sem dado da empresa",
        r.status_code == 200 and r.get_json()["liberado"] is False
        and r.get_json()["escopos_teto"] == [])

# Responsável lista os usuários da empresa e libera o funcionário.
CTX.update(usuario_id="u1", empresa_id="emp-1", role="ADMIN_CLIENTE",
           email="cliente1@exemplo.com")
r = cliente.get("/api/conector-ia/usuarios")
usuarios = {u["usuario_id"]: u for u in r.get_json()["usuarios"]}
confere("responsável lista usuários da empresa (sem outra empresa)",
        set(usuarios) == {"u1", "func1", "func2"}
        and usuarios["u1"]["acesso_total"] is True
        and usuarios["func1"]["liberacao"] is None, usuarios)
confere("responsável não libera usuário de outra empresa (404)",
        cliente.post("/api/conector-ia/usuarios/func-outra/liberacao",
                     json={"pode_gerar": True}).status_code == 404)
confere("responsável não precisa liberar a si mesmo (400)",
        cliente.post("/api/conector-ia/usuarios/u1/liberacao",
                     json={"pode_gerar": True}).status_code == 400)
r = cliente.post("/api/conector-ia/usuarios/func1/liberacao", json={
    "pode_gerar": True, "pode_usar": True, "pode_ler": True,
    "pode_revogar": True, "pode_revogar_todas": False,
    "escopos_teto": ["diagnostico:ler"]})
confere("liberar funcionário com teto diagnostico:ler",
        r.status_code == 200 and r.get_json()["liberacao"]["ativa"] is True
        and r.get_json()["liberacao"]["escopos_teto"] == ["diagnostico:ler"],
        r.get_json())
# Chave ativa do responsável, para provar isolamento entre usuários.
r = cliente.post("/api/conector-ia/chaves", json={
    "nome": "Chave do responsável", "escopos": ["diagnostico:ler"]})
chave_resp = r.get_json()["chave"]
id_resp = r.get_json()["conector"]["id"]

# Liberado dentro do teto: gera, usa, lista só as dele.
CTX.update(usuario_id="func1", empresa_id="emp-1", role="GESTOR",
           email="func1@exemplo.com")
r = cliente.get("/api/conector-ia/meu-acesso")
confere("meu-acesso do liberado mostra permissões e teto",
        r.get_json()["liberado"] is True
        and r.get_json()["permissoes"]["pode_gerar"] is True
        and r.get_json()["permissoes"]["pode_revogar_todas"] is False
        and r.get_json()["escopos_teto"] == ["diagnostico:ler"])
r = cliente.post("/api/conector-ia/chaves", json={
    "nome": "IA do funcionário", "escopos": ["diagnostico:ler"]})
chave_func = r.get_json().get("chave") or ""
id_func = r.get_json().get("conector", {}).get("id")
confere("liberado gera dentro do teto (201, chave vinculada a ele)",
        r.status_code == 201
        and BANCO["chaves"][id_func]["usuario_id"] == "func1"
        and BANCO["chaves"][id_func]["empresa_id"] == "emp-1", r.status_code)
confere("chave do funcionário lê o diagnóstico da empresa",
        cliente.get("/api/conector-ia/v1/diagnostico",
                    headers={"X-API-Key": chave_func}).status_code == 200)
r = cliente.post("/api/conector-ia/chaves", json={
    "nome": "Acima do teto", "escopos": ["relatorio:ler"]})
confere("acima do teto ao gerar = 403 acima_do_teto",
        r.status_code == 403
        and r.get_json()["codigo"] == "acima_do_teto", r.get_json())
r = cliente.get("/api/conector-ia/chaves")
confere("funcionário lista só os conectores dele",
        [c["nome"] for c in r.get_json()["conectores"]]
        == ["IA do funcionário"], r.get_json())
confere("funcionário não revoga chave do responsável (404)",
        cliente.post(f"/api/conector-ia/chaves/{id_resp}/revogar",
                     json={}).status_code == 404)
confere("sem pode_revogar_todas = 403", cliente.post(
    "/api/conector-ia/chaves/revogar-todas", json={}).status_code == 403)
confere("funcionário não libera outro funcionário (403)",
        cliente.post("/api/conector-ia/usuarios/func2/liberacao",
                     json={"pode_gerar": True}).status_code == 403)
# Revogar individual a própria segunda chave; a primeira segue.
r = cliente.post("/api/conector-ia/chaves", json={
    "nome": "IA temporária do funcionário", "escopos": ["diagnostico:ler"]})
chave_func2 = r.get_json()["chave"]
id_func2 = r.get_json()["conector"]["id"]
confere("funcionário revoga a própria chave (individual)",
        cliente.post(f"/api/conector-ia/chaves/{id_func2}/revogar",
                     json={}).status_code == 200
        and cliente.get("/api/conector-ia/v1/diagnostico",
                        headers={"X-API-Key": chave_func2}).status_code == 401
        and cliente.get("/api/conector-ia/v1/diagnostico",
                        headers={"X-API-Key": chave_func}).status_code == 200)

# Reduzir o teto corta o USO na hora (403), sem revogar a chave.
CTX.update(usuario_id="u1", empresa_id="emp-1", role="ADMIN_CLIENTE",
           email="cliente1@exemplo.com")
cliente.post("/api/conector-ia/usuarios/func1/liberacao", json={
    "pode_gerar": True, "pode_usar": True, "pode_ler": True,
    "pode_revogar": True, "escopos_teto": []})
r = cliente.get("/api/conector-ia/v1/diagnostico",
                headers={"X-API-Key": chave_func})
confere("teto reduzido: uso acima do teto = 403 na hora",
        r.status_code == 403
        and r.get_json()["codigo"] == "acima_do_teto", r.get_json())
cliente.post("/api/conector-ia/usuarios/func1/liberacao", json={
    "pode_gerar": True, "pode_usar": True, "pode_ler": True,
    "pode_revogar": True, "escopos_teto": ["diagnostico:ler"]})
confere("teto restaurado: a mesma chave volta a funcionar",
        cliente.get("/api/conector-ia/v1/diagnostico",
                    headers={"X-API-Key": chave_func}).status_code == 200)

# Revogar a liberação: gestão 403 e chave 401 na hora; responsável segue.
r = cliente.post("/api/conector-ia/usuarios/func1/liberacao/revogar",
                 json={})
confere("revogar liberação revoga as chaves ativas dele junto",
        r.status_code == 200 and r.get_json()["chaves_revogadas"] == 1,
        r.get_json())
confere("chave do funcionário revogado = 401 na hora",
        cliente.get("/api/conector-ia/v1/diagnostico",
                    headers={"X-API-Key": chave_func}).status_code == 401)
confere("chave do responsável segue funcionando",
        cliente.get("/api/conector-ia/v1/diagnostico",
                    headers={"X-API-Key": chave_resp}).status_code == 200)
CTX.update(usuario_id="func1", empresa_id="emp-1", role="GESTOR",
           email="func1@exemplo.com")
confere("funcionário revogado: gestão = 403 na hora",
        cliente.get("/api/conector-ia/chaves").status_code == 403
        and cliente.post("/api/conector-ia/chaves", json={
            "nome": "X", "escopos": ["diagnostico:ler"]}).status_code == 403)

# Isolamento: responsável de outra empresa não mexe na emp-1.
CTX.update(usuario_id="u2", empresa_id="emp-2", role="ADMIN_CLIENTE",
           email="cliente2@exemplo.com")
confere("outra empresa não lista usuários da emp-1 (403)",
        cliente.get("/api/conector-ia/usuarios?empresa_id=emp-1"
                    ).status_code == 403)
confere("outra empresa não libera funcionário da emp-1 (404)",
        cliente.post("/api/conector-ia/usuarios/func1/liberacao",
                     json={"pode_gerar": True}).status_code == 404)

# Auditoria das liberações: liberar/atualizar/revogar, quem/quando/alvo.
CTX.update(usuario_id="u1", empresa_id="emp-1", role="ADMIN_CLIENTE",
           email="cliente1@exemplo.com")
r = cliente.get("/api/conector-ia/auditoria")
eventos = r.get_json()["auditoria"]
lib = [a for a in eventos if a["evento"].startswith("liberacao_")]
confere("auditoria: liberar/atualizar/revogar usuário auditados",
        [a["evento"] for a in reversed(lib)] == [
            "liberacao_concedida", "liberacao_atualizada",
            "liberacao_atualizada", "liberacao_revogada"]
        and all(a["ator"] == "cliente1@exemplo.com"
                and a["usuario_id"] == "func1" and a["criado_em"]
                for a in lib)
        and "chaves_revogadas:1" in lib[0]["resultado"], lib)
confere("auditoria: gerar/usar/revogar chave do funcionário + negações",
        any(a["evento"] == "conector_criado"
            and a["usuario_id"] == "func1" for a in eventos)
        and any(a["evento"] == "/api/conector-ia/v1/diagnostico"
                and a["usuario_id"] == "func1"
                and a["resultado"] == "ok" for a in eventos)
        and any(a["resultado"] == "negado:acima_do_teto"
                for a in eventos)
        and any(a["evento"] == "acesso_gestao_negado"
                and a["usuario_id"] == "func1" for a in eventos), eventos[:5])
confere("auditoria das liberações nunca registra a chave",
        chave_func not in r.get_data(as_text=True)
        and chave_func not in str(BANCO["auditoria"])
        and chave_func not in str(BANCO["liberacoes"]))


# --- Webhooks: funções puras (HMAC, SSRF, máscara) ------------------------
corpo_teste = b'{"tipo":"diagnostico.gerado"}'
ts_teste = int(datetime.now(timezone.utc).timestamp())
header_teste = assinar_webhook_com_hash(
    hash_chave("segredo-de-teste"), corpo_teste, ts_teste)
confere("webhook HMAC: assinatura confere com o segredo",
        verificar_assinatura_webhook(
            "segredo-de-teste", corpo_teste, header_teste))
confere("webhook HMAC: corpo adulterado falha",
        not verificar_assinatura_webhook(
            "segredo-de-teste", corpo_teste + b"x", header_teste))
confere("webhook HMAC: segredo errado e timestamp velho falham",
        not verificar_assinatura_webhook(
            "outro-segredo", corpo_teste, header_teste)
        and not verificar_assinatura_webhook(
            "segredo-de-teste", corpo_teste,
            assinar_webhook_com_hash(hash_chave("segredo-de-teste"),
                                     corpo_teste, ts_teste - 3600)))
confere("webhook máscara: lista não expõe caminho/query da URL",
        mascarar_url("https://hooks.exemplo.com/edras?token=abc")
        == "https://hooks.exemplo.com/…")
for url_ruim in ("http://hooks.exemplo.com/edras",
                 "https://localhost/edras",
                 "https://127.0.0.1/edras",
                 "https://10.0.0.5/edras",
                 "https://192.168.1.1/edras",
                 "https://169.254.169.254/latest/meta-data",
                 "https://metadata.google.internal/computeMetadata",
                 "https://interno.exemplo.com/edras",
                 "https://misto.exemplo.com/edras",
                 "https://hooks.exemplo.com:8443/edras",
                 "https://usuario:senha@hooks.exemplo.com/edras",
                 "https://[::1]/edras",
                 "https://[::ffff:127.0.0.1]/edras"):
    _url, _ips, erro_url = validar_url_webhook(
        url_ruim, resolver=resolver_fake)
    confere(f"webhook SSRF recusado: {url_ruim.split('/')[2]}",
            erro_url is not None, url_ruim)
_url, _ips, erro_url = validar_url_webhook(
    "https://hooks.exemplo.com/edras?token=abc", resolver=resolver_fake)
confere("webhook SSRF: HTTPS público válido passa com IP validado",
        erro_url is None and _ips == ["93.184.216.34"], erro_url)
confere("webhook SSRF: nenhum disparo durante as validações",
        REGISTRO_WEBHOOK == [])

# --- Webhooks: cadastro, segredo uma vez, lista mascarada -----------------
CTX.update(usuario_id="u1", empresa_id="emp-1", role="ADMIN_CLIENTE",
           email="cliente1@exemplo.com")
r = cliente.post("/api/conector-ia/webhooks", json={
    "nome": "Automação da contabilidade",
    "url": "https://hooks.exemplo.com/edras?token=token-na-url",
    "eventos": ["diagnostico.gerado", "assinatura.vencendo",
                "assinatura.vencida"]})
d_wh = r.get_json()
segredo_wh = d_wh.get("segredo") or ""
id_wh = d_wh.get("webhook", {}).get("id")
confere("webhook criar: 201, segredo mostrado uma vez",
        r.status_code == 201
        and segredo_wh.startswith("edras_whsec_")
        and d_wh["webhook"]["url_mascarada"]
        == "https://hooks.exemplo.com/…", r.status_code)
confere("webhook banco guarda só o hash do segredo",
        segredo_wh not in str(BANCO["webhooks"])
        and hash_chave(segredo_wh) in str(BANCO["webhooks"]))
confere("webhook evento inventado = 400", cliente.post(
    "/api/conector-ia/webhooks", json={
        "nome": "X", "url": "https://hooks.exemplo.com/edras",
        "eventos": ["ponte.autorizada"]}).status_code == 400)
for url_ruim in ("http://hooks.exemplo.com/edras",
                 "https://localhost/edras",
                 "https://169.254.169.254/latest/meta-data",
                 "https://interno.exemplo.com/edras"):
    r = cliente.post("/api/conector-ia/webhooks", json={
        "nome": "SSRF", "url": url_ruim,
        "eventos": ["diagnostico.gerado"]})
    confere(f"webhook cadastro SSRF recusado: {url_ruim.split('/')[2]}",
            r.status_code == 400
            and r.get_json()["codigo"] in (
                "url_sem_https", "url_ssrf_bloqueada"), r.get_json())
confere("webhook SSRF: cadastro recusado não disparou nada",
        REGISTRO_WEBHOOK == [] and len(BANCO["webhooks"]) == 1)
r = cliente.get("/api/conector-ia/webhooks")
confere("webhook lista: nome/eventos/estado/URL mascarada, sem segredo",
        len(r.get_json()["webhooks"]) == 1
        and r.get_json()["webhooks"][0]["estado"] == "ativa"
        and r.get_json()["webhooks"][0]["eventos"] == [
            "diagnostico.gerado", "assinatura.vencendo",
            "assinatura.vencida"]
        and segredo_wh not in r.get_data(as_text=True)
        and "token-na-url" not in r.get_data(as_text=True)
        and "segredo_hash" not in r.get_data(as_text=True), r.get_json())

# --- Webhooks: evento enfileira e entrega registrada ----------------------
with app.app_context():
    enfileiradas = emitir_evento_webhook(
        "emp-1", "diagnostico.gerado",
        dados={"periodo_inicio": "2026-09-01",
               "periodo_fim": "2026-12-13", "dados_demonstracao": False})
confere("webhook evento enfileira para o webhook ativo da empresa",
        enfileiradas == 1 and len(BANCO["entregas"]) == 1)
r = cliente.post("/api/conector-ia/webhooks/processar", json={})
confere("webhook processar entrega 1 com destino fake (200)",
        r.status_code == 200
        and r.get_json()["entregas"]["entregue"] == 1, r.get_json())
envio = REGISTRO_WEBHOOK[-1]
payload_envio = json.loads(envio["corpo"].decode("utf-8"))
confere("webhook entrega: HMAC confere, payload mínimo sem dado pessoal",
        verificar_assinatura_webhook(
            segredo_wh, envio["corpo"],
            envio["headers"]["X-EDRAS-Assinatura"])
        and envio["headers"]["X-EDRAS-Evento"] == "diagnostico.gerado"
        and payload_envio["tipo"] == "diagnostico.gerado"
        and payload_envio["empresa_id"] == "emp-1"
        and "cnpj" not in envio["corpo"].decode("utf-8").lower()
        and "@exemplo.com" not in envio["corpo"].decode("utf-8")
        and envio["ips"] == ["93.184.216.34"]
        and envio["timeout"] <= 5, payload_envio)
r = cliente.get(f"/api/conector-ia/webhooks/{id_wh}/entregas")
confere("webhook entregas: estado entregue registrado",
        r.get_json()["entregas"][0]["estado"] == "entregue"
        and r.get_json()["entregas"][0]["ultimo_status_http"] == 200
        and r.get_json()["webhook"]["ultimo_envio_em"], r.get_json())

# --- Webhooks: retry com backoff e redirect não seguido -------------------
RESPOSTAS_WEBHOOK.extend([500, 200])
with app.app_context():
    emitir_evento_webhook("emp-1", "diagnostico.gerado",
                          dados={"periodo_fim": "2026-12-13"})
cliente.post("/api/conector-ia/webhooks/processar", json={})
entrega_retry = [e for e in BANCO["entregas"].values()
                 if e["estado"] == "aguardando_retry"]
confere("webhook retry: 500 agenda nova tentativa com backoff",
        len(entrega_retry) == 1
        and entrega_retry[0]["tentativas"] == 1
        and entrega_retry[0]["proxima_tentativa_em"]
        > datetime.now(timezone.utc), entrega_retry)
disparos_antes = len(REGISTRO_WEBHOOK)
cliente.post("/api/conector-ia/webhooks/processar", json={})
confere("webhook retry: backoff respeitado (não redispara já)",
        len(REGISTRO_WEBHOOK) == disparos_antes)
resumo = processar_fila_webhooks(
    lambda: ConnFake(), transporte=transporte_fake,
    resolver=resolver_fake,
    agora=datetime.now(timezone.utc) + timedelta(minutes=2))
confere("webhook retry: segunda tentativa entrega (200)",
        resumo["entregue"] == 1
        and entrega_retry[0]["estado"] == "entregue"
        and entrega_retry[0]["tentativas"] == 2, resumo)
RESPOSTAS_WEBHOOK.append(302)
with app.app_context():
    emitir_evento_webhook("emp-1", "diagnostico.gerado", dados={})
disparos_antes = len(REGISTRO_WEBHOOK)
cliente.post("/api/conector-ia/webhooks/processar", json={})
entrega_redirect = [e for e in BANCO["entregas"].values()
                    if e["ultimo_erro"] == "redirect_nao_seguido"]
confere("webhook redirect interno: não seguido, falha definitiva",
        len(REGISTRO_WEBHOOK) == disparos_antes + 1
        and len(entrega_redirect) == 1
        and entrega_redirect[0]["estado"] == "falhou", entrega_redirect)

# --- Webhooks: revogar um corta pendente; isolamento ----------------------
with app.app_context():
    emitir_evento_webhook("emp-1", "diagnostico.gerado", dados={})
r = cliente.post(f"/api/conector-ia/webhooks/{id_wh}/revogar", json={})
confere("webhook revogar um: cancela a entrega pendente",
        r.status_code == 200 and r.get_json()["revogados"] == 1
        and r.get_json()["entregas_canceladas"] == 1, r.get_json())
disparos_antes = len(REGISTRO_WEBHOOK)
cliente.post("/api/conector-ia/webhooks/processar", json={})
confere("webhook revogado: pendente não entrega",
        len(REGISTRO_WEBHOOK) == disparos_antes
        and any(e["estado"] == "cancelada"
                for e in BANCO["entregas"].values()))
confere("webhook revogado: teste = 409", cliente.post(
    f"/api/conector-ia/webhooks/{id_wh}/teste", json={}).status_code == 409)
CTX.update(usuario_id="u2", empresa_id="emp-2", role="ADMIN_CLIENTE",
           email="cliente2@exemplo.com")
confere("webhook isolamento: outra empresa lista só os dela (nenhum)",
        cliente.get("/api/conector-ia/webhooks").get_json()["webhooks"]
        == [])
confere("webhook isolamento: outra empresa não revoga alheio (404)",
        cliente.post(f"/api/conector-ia/webhooks/{id_wh}/revogar",
                     json={}).status_code == 404)

# --- Webhooks: revogar todos + evento de teste ----------------------------
CTX.update(usuario_id="u1", empresa_id="emp-1", role="ADMIN_CLIENTE",
           email="cliente1@exemplo.com")
ids_wh = []
for nome_wh in ("Webhook A", "Webhook B"):
    r = cliente.post("/api/conector-ia/webhooks", json={
        "nome": nome_wh, "url": "https://hooks.exemplo.com/edras",
        "eventos": ["diagnostico.gerado"]})
    ids_wh.append(r.get_json()["webhook"]["id"])
with app.app_context():
    confere("webhook evento enfileira nos 2 ativos",
            emitir_evento_webhook("emp-1", "diagnostico.gerado",
                                  dados={}) == 2)
r = cliente.post("/api/conector-ia/webhooks/revogar-todos", json={})
confere("webhook revogar todos: 2 revogados, pendentes canceladas",
        r.status_code == 200 and r.get_json()["revogados"] == 2
        and r.get_json()["entregas_canceladas"] == 2, r.get_json())
disparos_antes = len(REGISTRO_WEBHOOK)
cliente.post("/api/conector-ia/webhooks/processar", json={})
confere("webhook revogar todos: nada entrega depois",
        len(REGISTRO_WEBHOOK) == disparos_antes)
r = cliente.post("/api/conector-ia/webhooks", json={
    "nome": "Webhook do teste", "url": "https://hooks.exemplo.com/edras",
    "eventos": ["assinatura.vencendo", "assinatura.vencida"]})
id_wh_teste = r.get_json()["webhook"]["id"]
segredo_wh_teste = r.get_json()["segredo"]
r = cliente.post(f"/api/conector-ia/webhooks/{id_wh_teste}/teste",
                 json={})
confere("webhook teste: enfileira webhook.teste (202)",
        r.status_code == 202 and r.get_json()["estado"] == "pendente")
cliente.post("/api/conector-ia/webhooks/processar", json={})
envio_teste = REGISTRO_WEBHOOK[-1]
confere("webhook teste: entregue com HMAC do segredo dele",
        envio_teste["headers"]["X-EDRAS-Evento"] == "webhook.teste"
        and verificar_assinatura_webhook(
            segredo_wh_teste, envio_teste["corpo"],
            envio_teste["headers"]["X-EDRAS-Assinatura"]))

# --- Webhooks: funcionário só com pode_webhooks ---------------------------
CTX.update(usuario_id="func2", empresa_id="emp-1", role="GESTOR",
           email="func2@exemplo.com")
confere("webhook funcionário sem liberação: criar/listar = 403",
        cliente.post("/api/conector-ia/webhooks", json={
            "nome": "X", "url": "https://hooks.exemplo.com/edras",
            "eventos": ["diagnostico.gerado"]}).status_code == 403
        and cliente.get("/api/conector-ia/webhooks").status_code == 403)
CTX.update(usuario_id="u1", empresa_id="emp-1", role="ADMIN_CLIENTE",
           email="cliente1@exemplo.com")
cliente.post("/api/conector-ia/usuarios/func2/liberacao", json={
    "pode_webhooks": True, "escopos_teto": []})
CTX.update(usuario_id="func2", empresa_id="emp-1", role="GESTOR",
           email="func2@exemplo.com")
r = cliente.post("/api/conector-ia/webhooks", json={
    "nome": "Webhook do funcionário",
    "url": "https://hooks.exemplo.com/edras",
    "eventos": ["diagnostico.gerado"]})
id_wh_func = r.get_json().get("webhook", {}).get("id")
confere("webhook funcionário liberado (pode_webhooks) cadastra o dele",
        r.status_code == 201, r.get_json())
confere("webhook funcionário lista só os dele",
        [w["nome"] for w in
         cliente.get("/api/conector-ia/webhooks").get_json()["webhooks"]]
        == ["Webhook do funcionário"])
confere("webhook funcionário não revoga o do responsável (404)",
        cliente.post(f"/api/conector-ia/webhooks/{id_wh_teste}/revogar",
                     json={}).status_code == 404)
confere("webhook funcionário não processa a fila (403)",
        cliente.post("/api/conector-ia/webhooks/processar",
                     json={}).status_code == 403)
with app.app_context():
    emitir_evento_webhook("emp-1", "diagnostico.gerado", dados={})
CTX.update(usuario_id="u1", empresa_id="emp-1", role="ADMIN_CLIENTE",
           email="cliente1@exemplo.com")
r = cliente.post("/api/conector-ia/usuarios/func2/liberacao/revogar",
                 json={})
confere("webhook revogar liberação revoga webhook dele + pendente",
        r.status_code == 200
        and r.get_json()["webhooks_revogados"] == 1
        and r.get_json()["entregas_canceladas"] == 1, r.get_json())
disparos_antes = len(REGISTRO_WEBHOOK)
cliente.post("/api/conector-ia/webhooks/processar", json={})
confere("webhook do funcionário revogado não entrega",
        len(REGISTRO_WEBHOOK) == disparos_antes)

# --- Webhooks: assinatura vencendo/vencida com dedup ----------------------
agora_teste = datetime.now(timezone.utc)
BANCO["assinaturas"] = [
    {"id": "ass-1", "empresa_id": "emp-1", "status": "TRIAL",
     "trial_ate": agora_teste + timedelta(days=3), "pago_ate": None},
    {"id": "ass-2", "empresa_id": "emp-1", "status": "ATIVA",
     "trial_ate": None, "pago_ate": agora_teste - timedelta(days=2)},
    {"id": "ass-3", "empresa_id": "emp-1", "status": "CANCELADA",
     "trial_ate": agora_teste - timedelta(days=1), "pago_ate": None},
    {"id": "ass-4", "empresa_id": "emp-1", "status": "ATIVA",
     "trial_ate": None, "pago_ate": agora_teste + timedelta(days=90)},
]
disparos_antes = len(REGISTRO_WEBHOOK)
r = cliente.post("/api/conector-ia/webhooks/processar", json={})
confere("webhook assinatura: vencendo+vencida enfileiram e entregam",
        r.get_json()["assinaturas_enfileiradas"] == 2
        and r.get_json()["entregas"]["entregue"] == 2
        and len(REGISTRO_WEBHOOK) == disparos_antes + 2, r.get_json())
eventos_assinatura = sorted(
    json.loads(e["corpo"].decode("utf-8"))["tipo"]
    for e in REGISTRO_WEBHOOK[disparos_antes:])
confere("webhook assinatura: eventos certos, cancelada/longe fora",
        eventos_assinatura == ["assinatura.vencendo",
                               "assinatura.vencida"], eventos_assinatura)
r = cliente.post("/api/conector-ia/webhooks/processar", json={})
confere("webhook assinatura: varredura de novo não duplica (dedup)",
        r.get_json()["assinaturas_enfileiradas"] == 0
        and len(REGISTRO_WEBHOOK) == disparos_antes + 2, r.get_json())

# --- Webhooks: auditoria completa, sem segredo ----------------------------
r = cliente.get("/api/conector-ia/auditoria")
eventos_auditoria = [a["evento"] for a in r.get_json()["auditoria"]]
confere("webhook auditoria: criar/enfileirar/entregar/revogar um/todos",
        eventos_auditoria.count("webhook_criado") >= 4
        and "webhook_evento_enfileirado" in eventos_auditoria
        and "webhook_entrega" in eventos_auditoria
        and "webhook_revogado" in eventos_auditoria
        and "webhooks_revogados_todos" in eventos_auditoria
        and "webhook_teste_enfileirado" in eventos_auditoria,
        eventos_auditoria[:10])
confere("webhook auditoria nunca registra segredo nem token da URL",
        segredo_wh not in r.get_data(as_text=True)
        and segredo_wh_teste not in str(BANCO["auditoria"])
        and "token-na-url" not in str(BANCO["auditoria"]))
r = cliente.get("/api/conector-ia/openapi.json")
confere("openapi documenta webhooks e eventos",
        "/api/conector-ia/webhooks" in r.get_json()["paths"]
        and "diagnostico.gerado" in r.get_json()["x-webhooks-eventos"])


print(f"\n{len(FALHAS)} falha(s)" if FALHAS else "\nTODOS PASS")
sys.exit(1 if FALHAS else 0)
