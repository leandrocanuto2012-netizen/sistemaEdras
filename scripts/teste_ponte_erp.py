"""Teste da ponte LcA-ERP -> EDRAS (diagnóstico a partir do resumo).

Texto puro, sem framework: python scripts/teste_ponte_erp.py
Cobre empresa vazia (score nulo, nunca 100 inventado), só despesa,
receita negativa, NaN/contagens negativas de resposta malformada e a
mesa do fluxo feliz. Sai com código 1 se algo falhar.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from routes.routes_ponte_erp import montar_diagnostico  # noqa: E402

FALHAS = []


def confere(nome, condicao, detalhe=""):
    print(("PASS " if condicao else "FAIL ") + nome
          + ("" if condicao else f" :: {detalhe}"))
    if not condicao:
        FALHAS.append(nome)


def resumo(**kw):
    base = {
        "faturamento": {"mes_atual": 0, "mes_anterior": 0, "total_90d": 0},
        "resultado": {"receitas_90d": 0, "despesas_90d": 0,
                      "resultado_90d": 0, "margem_pct": None},
        "contas": {"a_receber_aberto": 0, "a_pagar_aberto": 0,
                   "vencidas_qtd": 0, "vencidas_valor": 0},
        "estoque": {"itens": 0, "valor_estoque": 0, "abaixo_minimo_qtd": 0},
        "vendas": {"qtd_90d": 0, "ticket_medio": None},
        "clientes": {"ativos_qtd": 0},
    }
    base.update(kw)
    return base


# Empresa vazia: score nulo e achado de sem dados (não 100).
d = montar_diagnostico(resumo())
confere("vazia: score null", d["score"] is None, d)
confere("vazia: achado sem dados",
        any("Sem dados" in a["texto"] for a in d["achados"]), d["achados"])

# Resumo vazio/malformado: idem.
confere("resumo {}: score null", montar_diagnostico({})["score"] is None)
d = montar_diagnostico(resumo(
    faturamento={"mes_atual": float("nan"), "mes_anterior": 0,
                 "total_90d": float("nan")},
    resultado={"receitas_90d": float("nan"), "despesas_90d": 0,
               "resultado_90d": float("nan"), "margem_pct": float("nan")}))
confere("NaN: score null, sem margem nan",
        d["score"] is None
        and not any("nan" in a["texto"] for a in d["achados"]), d)

# Só despesa, sem receita: penaliza (não é 100).
d = montar_diagnostico(resumo(resultado={
    "receitas_90d": 0, "despesas_90d": 500, "resultado_90d": -500,
    "margem_pct": None}))
confere("só despesa: score < 100 com desconto",
        d["score"] is not None and d["score"] < 100
        and any(a["desconto"] > 0 for a in d["achados"]), d)

# Receita negativa: não inventa margem positiva; penaliza.
d = montar_diagnostico(resumo(
    faturamento={"mes_atual": -100, "mes_anterior": 0, "total_90d": -100},
    resultado={"receitas_90d": -100, "despesas_90d": 50,
               "resultado_90d": -150, "margem_pct": None},
    estoque={"itens": 1, "valor_estoque": 10, "abaixo_minimo_qtd": 0},
    vendas={"qtd_90d": 1, "ticket_medio": -100}))
confere("receita negativa: penalizado, sem margem positiva",
        d["score"] is not None and d["score"] < 100
        and not any(a["nivel"] == "positivo" and "Margem" in a["texto"]
                    for a in d["achados"]), d)

# Contagens negativas (malformado): sinal ignorado, sem positivo falso.
d = montar_diagnostico(resumo(
    faturamento={"mes_atual": 1000, "mes_anterior": 1000, "total_90d": 1000},
    resultado={"receitas_90d": 1000, "despesas_90d": 0,
               "resultado_90d": 1000, "margem_pct": 100},
    contas={"a_receber_aberto": 0, "a_pagar_aberto": 0,
            "vencidas_qtd": -3, "vencidas_valor": -100},
    estoque={"itens": 1, "valor_estoque": 10, "abaixo_minimo_qtd": -2}))
confere("contagens negativas ignoradas",
        not any("Nenhuma conta vencida" in a["texto"] for a in d["achados"])
        and not any("sem itens abaixo" in a["texto"] for a in d["achados"]), d)

# Mesa fluxo feliz: margem 66,3 (+), vencidas 3/610 (-10),
# estoque abaixo 2 (-8), variação +121,3% (+) => score 82, 4 sinais.
d = montar_diagnostico(resumo(
    faturamento={"mes_atual": 1770.5, "mes_anterior": 800,
                 "total_90d": 2670.5},
    resultado={"receitas_90d": 2670.5, "despesas_90d": 900,
               "resultado_90d": 1770.5, "margem_pct": 66.3},
    contas={"a_receber_aberto": 460, "a_pagar_aberto": 400,
            "vencidas_qtd": 3, "vencidas_valor": 610},
    estoque={"itens": 3, "valor_estoque": 149, "abaixo_minimo_qtd": 2},
    vendas={"qtd_90d": 7, "ticket_medio": 381.5},
    clientes={"ativos_qtd": 2}))
confere("mesa: score 82, 4 sinais",
        d["score"] == 82.0 and d["sinais_avaliados"] == 4, d)

print(f"\n{7 - len(FALHAS)}/7 PASS" if not FALHAS
      else f"\nFALHAS: {FALHAS}")
sys.exit(1 if FALHAS else 0)
