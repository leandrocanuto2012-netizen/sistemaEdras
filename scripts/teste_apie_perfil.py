"""APIE — Análise do Perfil do Investidor Empresário.

Generico (sem ficticia real): questionario completo, classificacao
com trava de protecao, validade de 2 anos, vencido nao vale como
atual, diagnostico incompleto sem APIE vigente e completo com ela,
front com card/questionario/ABNT e comunicado explicando a etapa.

python scripts/teste_apie_perfil.py
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services import apie_perfil as apie  # noqa: E402
import routes.routes_ponte_erp as ponte  # noqa: E402
from services.confiabilidade_relatorio import (  # noqa: E402
    COMUNICADO_PRIMEIRO_ACESSO)

FALHAS = []
TOTAL = [0]


def confere(nome, cond, detalhe=""):
    TOTAL[0] += 1
    print(("PASS " if cond else "FAIL ") + nome
          + ("" if cond else f" :: {detalhe}"))
    if not cond:
        FALHAS.append(nome)


def respostas(indice):
    return {p["id"]: p["opcoes"][indice][0] for p in apie.PERGUNTAS}


confere("nome APIE explicado", apie.NOME.startswith(
    "APIE — Análise do Perfil do Investidor Empresário"))
confere("validade 2 anos", apie.VALIDADE_MESES == 24)
q = apie.questionario_publico()
confere("questionario 10 perguntas com opcoes",
        len(q["perguntas"]) == 10
        and all(len(p["opcoes"]) == 4 for p in q["perguntas"]))
ids = {p["id"] for p in q["perguntas"]}
confere("cobre objetivo..sucessao", ids == {
    "objetivo", "horizonte", "tolerancia_perda", "liquidez",
    "conhecimento", "renda_patrimonio", "endividamento",
    "dependencia_negocio", "apetite_crescimento",
    "sucessao_planejamento"}, str(ids))

limpas, erro = apie.validar_respostas(respostas(2))
confere("respostas completas validam", erro is None and len(limpas) == 10)
_, erro = apie.validar_respostas({"objetivo": "crescer"})
confere("incompleto recusa sem inventar", erro is not None)
_, erro = apie.validar_respostas({**respostas(2), "objetivo": "x"})
confere("valor fora do questionario recusa", erro is not None)

confere("tudo minimo = conservador 0",
        apie.classificar(respostas(0))["perfil"] == "CONSERVADOR"
        and apie.classificar(respostas(0))["pontuacao"] == 0)
confere("tudo maximo = arrojado 100",
        apie.classificar(respostas(3))["perfil"] == "ARROJADO"
        and apie.classificar(respostas(3))["pontuacao"] == 100)
confere("meio = moderado",
        apie.classificar(respostas(2))["perfil"] == "MODERADO")
trava = respostas(3)
trava["endividamento"] = "alto"
r = apie.classificar(trava)
confere("divida alta trava para conservador",
        r["perfil"] == "CONSERVADOR" and r["travas_protecao"])

agora = datetime.datetime(2026, 12, 24, tzinfo=datetime.timezone.utc)
row = {"perfil": "MODERADO", "pontuacao": 55,
       "leitura_empresario": "leitura", "respostas": respostas(2),
       "versao": apie.VERSAO, "respondido_em": agora,
       "valido_ate": agora.replace(year=2028)}
pub = apie._publico(row, agora=agora)
confere("vigente dentro de 2 anos", pub["vigente"] and pub["status"] == "vigente")
pub_vencido = apie._publico(row, agora=agora.replace(year=2029))
confere("vencido pede refazer e mantem ultimo",
        not pub_vencido["vigente"] and pub_vencido["respondido"]
        and pub_vencido["rotulo"] == "Moderado"
        and "vencida" in pub_vencido["mensagem"])
confere("sem resposta = aguardando",
        apie._publico(None)["status"] == "aguardando_apie")
confere("item considerado cita APIE e validade",
        apie.item_considerado(pub)["considerado"]
        and "2028-12-24" in apie.item_considerado(pub)["efeito"])
confere("item sem APIE nao considerado",
        not apie.item_considerado(None)["considerado"])

# Diagnostico da ponte: sem APIE incompleto/sem score; com, completo.
DADOS = {
    "empresa": {"id": 987, "nome": "Empresa Generica 987 Ltda"},
    "faturamento": {"mes_atual": 1460, "mes_anterior": 1000},
    "resultado": {"receitas_90d": 1460, "despesas_90d": 400,
                  "resultado_90d": 1060, "margem_pct": 72.6},
    "contas": {"a_receber_aberto": 100, "a_pagar_aberto": 0,
               "vencidas_qtd": 0, "vencidas_valor": 0},
    "estoque": {"itens": 3, "valor_estoque": 100,
                "abaixo_minimo_qtd": 0},
    "vendas": {"qtd_90d": 6, "ticket_medio": 243.33},
}
from flask import Flask
_app = Flask(__name__)
_ctx = _app.app_context(); _ctx.push()
ponte._apie_da_espelhada = lambda empresa_id: apie._publico(None)
# registro admin best-effort nao pode derrubar
payload = ponte._payload_diagnostico_ponte(DADOS, 987, "teste")
confere("sem APIE diagnostico incompleto sem score",
        payload["diagnostico_completo"] is False
        and payload["score"] is None
        and "aguardando APIE" in payload["achados"][0]["texto"])
ponte._apie_da_espelhada = lambda empresa_id: pub
payload = ponte._payload_diagnostico_ponte(DADOS, 987, "teste")
confere("com APIE vigente diagnostico completo com score",
        payload["diagnostico_completo"] is True
        and payload["score"] is not None
        and payload["apie"]["rotulo"] == "Moderado"
        and payload["rating_itens_considerados"][0]["considerado"])

confere("comunicado explica APIE",
        "APIE" in COMUNICADO_PRIMEIRO_ACESSO.get("apie", "")
        and "2 anos" in COMUNICADO_PRIMEIRO_ACESSO["apie"])

raiz = os.path.join(os.path.dirname(__file__), "..")
index = open(os.path.join(raiz, "static/index.html"),
             encoding="utf-8").read()
for trecho in ["card-apie", "APIE — Análise do Perfil do Investidor",
               "abrirQuestionarioApie", "imprimirApieAbnt",
               "margin:3cm 2cm 2cm 3cm", "Compacto", "Normal",
               "Grande", "Assinatura do respondente",
               "sem certificação ABNT", "/api/apie/perfil"]:
    confere(f"front APIE tem: {trecho[:45]}", trecho in index)

print(f"\n{TOTAL[0] - len(FALHAS)}/{TOTAL[0]} checks")
sys.exit(1 if FALHAS else 0)
