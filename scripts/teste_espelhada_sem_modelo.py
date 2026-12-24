"""Espelhada sem valor de modelo + marca d'agua visivel (23/12/2026).

Conferencia visual da Teste Logistica 2214 mostrou milhoes de
modelo (capital de giro/vendas por funcionario), liquidez e score
100 no relatorio real da espelhada, e marca d'agua nao discernivel.
Regra: numero do 360 da espelhada vem so do diagnostico real da
ponte, em contrato fechado; sem dado = sem dados; score so com
regua real; carimbo repetindo translucido atras do conteudo, na
tela e na impressao.

python scripts/teste_espelhada_sem_modelo.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from routes.routes_ponte_erp import (  # noqa: E402
    montar_diagnostico, sanitizar_indicadores_base)

FALHAS = []
TOTAL = [0]


def confere(nome, cond, detalhe=""):
    TOTAL[0] += 1
    print(("PASS " if cond else "FAIL ") + nome
          + ("" if cond else f" :: {detalhe}"))
    if not cond:
        FALHAS.append(nome)


# 1) Contrato fechado: chave de modelo fora do contrato e descartada,
# mesmo vindo no payload do ERP; campo do contrato fica, validado.
bruto = {
    "faturamento": {"mes_atual": 7000, "mes_anterior": 0,
                    "total_90d": 7000,
                    "capital_giro_proprio": 1000000,
                    "vendas_por_funcionario": 9000000,
                    "liquidez_corrente": 1.67},
    "resultado": {"receitas_90d": 7000, "despesas_90d": 0,
                  "resultado_90d": 7000, "margem_pct": 100,
                  "lucro_modelo": 500000},
    "contas": {"a_receber_aberto": 7000, "a_pagar_aberto": 0,
               "vencidas_qtd": 0, "vencidas_valor": 0,
               "limite_credito_modelo": 150000},
    "estoque": {"itens": 0, "valor_estoque": 0,
                "abaixo_minimo_qtd": 0, "valor_modelo": 38000},
    "vendas": {"qtd_90d": 1, "ticket_medio": 7000,
               "leads_totais": 120},
    "clientes": {"ativos_qtd": 0, "nome_cliente": "Nao sai"},
}
limpo = sanitizar_indicadores_base(bruto)
texto = repr(limpo)
confere("milhoes de modelo fora dos indicadores",
        "1000000" not in texto and "9000000" not in texto
        and "capital_giro" not in texto
        and "vendas_por_funcionario" not in texto
        and "liquidez" not in texto and "modelo" not in texto
        and "Nao sai" not in texto, limpo)
confere("valores reais do contrato preservados (7000 sem escala)",
        limpo["faturamento"]["mes_atual"] == 7000
        and limpo["contas"]["a_receber_aberto"] == 7000
        and limpo["vendas"] == {"qtd_90d": 1, "ticket_medio": 7000},
        limpo)

# 2) Sem secao/tipo errado = sem_dados honesto, nunca zero/modelo;
# campo invalido = None (tela mostra sem dados).
vazio = sanitizar_indicadores_base({"faturamento": "modelo",
                                    "contas": {"vencidas_qtd": -3,
                                               "a_receber_aberto": "x"}})
confere("secao invalida vira sem_dados",
        vazio["faturamento"] == {"sem_dados": True}
        and vazio["resultado"] == {"sem_dados": True}, vazio)
confere("campo invalido vira None, nao inventa",
        vazio["contas"]["vencidas_qtd"] is None
        and vazio["contas"]["a_receber_aberto"] is None, vazio)

# 3) Score: empresa de teste com pouco sinal positivo nao ganha 100;
# margem 100 sem despesa nao conta como sinal.
diag = montar_diagnostico(bruto)
confere("score nao e 100 inventado com pouco sinal",
        diag["score"] is None, diag)
confere("achado explica score nao inventado",
        any("score nao inventado" in a["texto"]
            or "Sem dados" in a["texto"] for a in diag["achados"]),
        diag["achados"])

# 4) Front: espelhada desliga motor de modelo/exemplo e a marca
# d'agua repete translucida atras do conteudo, tela e impressao.
raiz = os.path.join(os.path.dirname(__file__), "..")
with open(os.path.join(raiz, "static", "index.html"),
          encoding="utf-8") as f:
    html = f.read()
confere("espelhada desliga dados de modelo/exemplo",
        "dados360ReaisCarregados = false;" in html
        and "relatorioExemploAtual = null;" in html
        and "aviso-dados-demonstracao" in html)
confere("marca dagua repete na vertical atras do conteudo",
        "background-repeat: repeat-y" in html
        and "opacity: .21" in html)
confere("superficies translucidas nao escondem a marca",
        "rgba(255,255,255,.68)" in html)
confere("marca dagua de impressao discernivel por pagina",
        "background-size: 130mm auto; opacity: .19" in html)
confere("sem rotulo de modelo no relatorio da espelhada",
        "Capital de giro próprio" not in html
        and "Vendas por funcionário" not in html)

print(f"\n{TOTAL[0] - len(FALHAS)}/{TOTAL[0]} checks")
if FALHAS:
    print("FALHAS:", FALHAS)
    sys.exit(1)
