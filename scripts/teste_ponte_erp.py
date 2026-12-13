"""Teste da ponte LcA-ERP -> EDRAS (diagnóstico a partir do resumo).

Texto puro, sem framework: python scripts/teste_ponte_erp.py
Cobre empresa vazia (score nulo, nunca 100 inventado), só despesa,
receita negativa, NaN/contagens negativas de resposta malformada, a
mesa do fluxo feliz e os indicadores de pessoas (completo, eNPS sem
dados, pessoas null, empresa vazia com pessoas, sanitização e a
avaliação AGP: completa, sem_dados, ausente e inválida) e a
avaliação de liderança (completa, faixas, ausente, media null e
inválida — só o agregado, sem dado pessoal).
Sai com código 1 se algo falhar.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from routes.routes_ponte_erp import (  # noqa: E402
    montar_diagnostico, sanitizar_agp, sanitizar_lideranca,
    sanitizar_pessoas)

FALHAS = []
TOTAL = [0]


def confere(nome, condicao, detalhe=""):
    TOTAL[0] += 1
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

# --- Pessoas: completo, sem dados de eNPS, null e empresa vazia ---
FINANCEIRO = dict(
    faturamento={"mes_atual": 1770.5, "mes_anterior": 800,
                 "total_90d": 2670.5},
    resultado={"receitas_90d": 2670.5, "despesas_90d": 900,
               "resultado_90d": 1770.5, "margem_pct": 66.3},
    contas={"a_receber_aberto": 460, "a_pagar_aberto": 400,
            "vencidas_qtd": 3, "vencidas_valor": 610},
    estoque={"itens": 3, "valor_estoque": 149, "abaixo_minimo_qtd": 2},
    vendas={"qtd_90d": 7, "ticket_medio": 381.5},
    clientes={"ativos_qtd": 2})
PESSOAS_COMPLETO = {
    "vagas_publicadas_qtd": 5, "vagas_abertas_qtd": 3,
    "vagas_nao_preenchidas_qtd": 2, "candidatos_em_processo_qtd": 7,
    "candidatos_por_etapa": {"triagem": 4, "entrevista": 3},
    "banco_talentos_qtd": 12, "contratacoes_qtd": 1,
    "melhor_empresa_para_trabalhar": {
        "enps": 72, "respostas_qtd": 18, "fonte": "pesquisa de clima",
        "sem_dados": False},
    "campo_extra": "descartar",
}

# Completo: achados de pessoas com desconto 0, score/sinais intactos.
d = montar_diagnostico(resumo(pessoas=PESSOAS_COMPLETO, **FINANCEIRO))
textos = [a["texto"] for a in d["achados"]]
confere("pessoas completo: score 82 e 4 sinais (sem distorcer)",
        d["score"] == 82.0 and d["sinais_avaliados"] == 4, d)
confere("pessoas completo: vagas nao preenchidas atencao desconto 0",
        any("2 vaga(s) aberta(s) ainda não preenchida(s)" in t
            and "7 candidato(s) em processo" in t for t in textos)
        and all(a["desconto"] == 0 for a in d["achados"]
                if a["texto"].startswith(
                    ("Pessoas:", "Melhor empresa", "Avaliação"))),
        d["achados"])
confere("pessoas completo: banco, contratacoes e eNPS excelente",
        any("banco de talentos com 12" in t for t in textos)
        and any("1 contratação" in t for t in textos)
        and any("índice 72 (faixa excelente)" in t
                and "18 resposta(s)" in t for t in textos), textos)

# Faixas do eNPS: 0-49 bom, negativo atenção.
for enps, faixa, nivel in [(30, "bom", "positivo"),
                           (-10, "atenção", "atencao")]:
    p = dict(PESSOAS_COMPLETO, vagas_nao_preenchidas_qtd=0,
             melhor_empresa_para_trabalhar={
                 "enps": enps, "respostas_qtd": 5, "fonte": None,
                 "sem_dados": False})
    d = montar_diagnostico(resumo(pessoas=p, **FINANCEIRO))
    confere(f"eNPS {enps}: faixa {faixa}",
            any(f"(faixa {faixa})" in a["texto"] and a["nivel"] == nivel
                for a in d["achados"]), d["achados"])

# Sem dados de eNPS: observação exata, índice não inventado.
p = dict(PESSOAS_COMPLETO, melhor_empresa_para_trabalhar={
    "enps": None, "respostas_qtd": 0, "fonte": None, "sem_dados": True})
d = montar_diagnostico(resumo(pessoas=p, **FINANCEIRO))
confere("eNPS sem dados: observacao sem indice inventado",
        any(a["texto"] == "Melhor empresa para se trabalhar "
            "(clima/eNPS): sem dados — nenhuma pesquisa de clima "
            "registrada no ERP; índice não inventado."
            and a["nivel"] == "observacao" and a["desconto"] == 0
            for a in d["achados"]), d["achados"])

# pessoas null/ausente: observação sem dados, sem penalizar.
for rotulo, dados in [("null", resumo(pessoas=None, **FINANCEIRO)),
                      ("ausente", resumo(**FINANCEIRO))]:
    d = montar_diagnostico(dados)
    confere(f"pessoas {rotulo}: observacao sem dados, score intacto",
            d["score"] == 82.0
            and any("Pessoas: sem dados" in a["texto"]
                    and a["desconto"] == 0 for a in d["achados"]), d)

# Empresa vazia com pessoas: score continua None, achados acompanham.
d = montar_diagnostico(resumo(pessoas=PESSOAS_COMPLETO))
confere("vazia com pessoas: score null, 0 sinais, achados de pessoas",
        d["score"] is None and d["sinais_avaliados"] == 0
        and any("Sem dados suficientes" in a["texto"]
                for a in d["achados"])
        and any("índice 72" in a["texto"] for a in d["achados"]), d)

# Sanitização: só contrato, números validados, eNPS fora da faixa cai.
s = sanitizar_pessoas(PESSOAS_COMPLETO)
confere("sanitizar: so campos do contrato",
        s is not None and "campo_extra" not in s
        and s["candidatos_por_etapa"] == {"triagem": 4, "entrevista": 3}
        and s["melhor_empresa_para_trabalhar"]["enps"] == 72, s)
s = sanitizar_pessoas({
    "vagas_abertas_qtd": -2, "banco_talentos_qtd": "abc",
    "candidatos_por_etapa": {"triagem": -1, "": 3, "final": 2},
    "melhor_empresa_para_trabalhar": {"enps": 150, "respostas_qtd": -1,
                                      "fonte": 42, "sem_dados": False}})
confere("sanitizar: invalidos viram null/sem dados",
        s["vagas_abertas_qtd"] is None
        and s["banco_talentos_qtd"] is None
        and s["candidatos_por_etapa"] == {"final": 2}
        and s["melhor_empresa_para_trabalhar"] == {
            "enps": None, "respostas_qtd": None, "fonte": None,
            "sem_dados": True}, s)
confere("sanitizar: null/nao-dict vira None",
        sanitizar_pessoas(None) is None
        and sanitizar_pessoas("x") is None)

# --- AGP: completa, faixas, sem_dados, ausente e inválida ---
AGP_COMPLETA = {
    "sem_dados": False, "media_geral": 4.25,
    "distribuicao": {"1": 0, "2": 1, "3": 3, "4": 8, "5": 6},
    "avaliados": 18,
    "periodo_inicio": "2026-10-01", "periodo_fim": "2026-12-10",
    "campo_extra": "descartar",
}
AGP_SEM_DADOS_TEXTO = ("Avaliação de pessoas (AGP): sem dados — "
                       "nenhuma avaliação AGP registrada; índice "
                       "não inventado.")

# Completa: achado positivo desconto 0, score/sinais intactos.
p = dict(PESSOAS_COMPLETO, agp=AGP_COMPLETA)
d = montar_diagnostico(resumo(pessoas=p, **FINANCEIRO))
confere("AGP completa: media alta positiva, score 82 intacto",
        d["score"] == 82.0 and d["sinais_avaliados"] == 4
        and any(a["nivel"] == "positivo" and a["desconto"] == 0
                and "média 4,25 de 5 (faixa alta)" in a["texto"]
                and "18 avaliado(s)" in a["texto"]
                and "distribuição 1: 0 · 2: 1 · 3: 3 · 4: 8 · 5: 6"
                in a["texto"]
                and "período de 01/10/2026 a 10/12/2026" in a["texto"]
                for a in d["achados"]), d["achados"])
confere("AGP completa: sanitizada so com o contrato",
        sanitizar_pessoas(p)["agp"] == {
            "sem_dados": False, "media_geral": 4.25,
            "distribuicao": {"1": 0, "2": 1, "3": 3, "4": 8, "5": 6},
            "avaliados": 18, "periodo_inicio": "2026-10-01",
            "periodo_fim": "2026-12-10"},
        sanitizar_pessoas(p)["agp"])

# Faixas: >=4 positivo, 3-3,99 observacao, <3 atencao.
for media, faixa, nivel in [(4.0, "alta", "positivo"),
                            (3.5, "intermediária", "observacao"),
                            (2.4, "baixa", "atencao")]:
    agp = dict(AGP_COMPLETA, media_geral=media)
    d = montar_diagnostico(resumo(
        pessoas=dict(PESSOAS_COMPLETO, agp=agp), **FINANCEIRO))
    confere(f"AGP media {media}: faixa {faixa} desconto 0",
            d["score"] == 82.0
            and any(f"(faixa {faixa})" in a["texto"]
                    and a["nivel"] == nivel and a["desconto"] == 0
                    for a in d["achados"]), d["achados"])

# sem_dados, ausente (ERP antigo) e pessoas null: mesma observação.
for rotulo, dados in [
        ("sem_dados", resumo(pessoas=dict(
            PESSOAS_COMPLETO,
            agp={"sem_dados": True, "media_geral": None,
                 "distribuicao": {"1": 0, "2": 0, "3": 0, "4": 0,
                                  "5": 0},
                 "avaliados": 0, "periodo_inicio": None,
                 "periodo_fim": None}), **FINANCEIRO)),
        ("ausente", resumo(pessoas=PESSOAS_COMPLETO, **FINANCEIRO)),
        ("pessoas null", resumo(pessoas=None, **FINANCEIRO))]:
    d = montar_diagnostico(dados)
    confere(f"AGP {rotulo}: observacao sem indice inventado",
            d["score"] == 82.0
            and any(a["texto"] == AGP_SEM_DADOS_TEXTO
                    and a["nivel"] == "observacao"
                    and a["desconto"] == 0 for a in d["achados"]), d)

# Inválida: qualquer tipo/faixa fora do contrato vira sem dados.
INVALIDAS = [
    ("media acima de 5", dict(AGP_COMPLETA, media_geral=5.4)),
    ("media abaixo de 1", dict(AGP_COMPLETA, media_geral=0.5)),
    ("media string", dict(AGP_COMPLETA, media_geral="4,25")),
    ("media bool", dict(AGP_COMPLETA, media_geral=True)),
    ("media nan", dict(AGP_COMPLETA, media_geral=float("nan"))),
    ("sem_dados string", dict(AGP_COMPLETA, sem_dados="false")),
    ("distribuicao incompleta",
     dict(AGP_COMPLETA, distribuicao={"1": 0, "2": 1})),
    ("distribuicao negativa",
     dict(AGP_COMPLETA,
          distribuicao={"1": -1, "2": 1, "3": 3, "4": 8, "5": 6})),
    ("distribuicao string",
     dict(AGP_COMPLETA,
          distribuicao={"1": "0", "2": 1, "3": 3, "4": 8, "5": 6})),
    ("avaliados zero", dict(AGP_COMPLETA, avaliados=0)),
    ("avaliados string", dict(AGP_COMPLETA, avaliados="18")),
    ("periodo formato errado",
     dict(AGP_COMPLETA, periodo_inicio="01/10/2026")),
    ("periodo data inexistente",
     dict(AGP_COMPLETA, periodo_fim="2026-02-30")),
    ("periodo invertido",
     dict(AGP_COMPLETA, periodo_inicio="2026-12-10",
          periodo_fim="2026-10-01")),
    ("nao-dict", "agp"),
    ("null", None),
]
for rotulo, agp in INVALIDAS:
    s = sanitizar_agp(agp)
    d = montar_diagnostico(resumo(
        pessoas=dict(PESSOAS_COMPLETO, agp=agp), **FINANCEIRO))
    confere(f"AGP invalida ({rotulo}): sem dados, sem quebrar",
            s["sem_dados"] is True and s["media_geral"] is None
            and d["score"] == 82.0
            and any(a["texto"] == AGP_SEM_DADOS_TEXTO
                    for a in d["achados"]), (s, d["achados"]))

# Período null com média válida: mostra sem inventar período.
agp = dict(AGP_COMPLETA, periodo_inicio=None, periodo_fim=None)
d = montar_diagnostico(resumo(
    pessoas=dict(PESSOAS_COMPLETO, agp=agp), **FINANCEIRO))
confere("AGP sem periodo: periodo nao informado",
        any("média 4,25 de 5" in a["texto"]
            and "período não informado" in a["texto"]
            for a in d["achados"]), d["achados"])

# --- Liderança: completa, faixas, ausente, media null e inválida ---
LIDERANCA_COMPLETA = {
    "media": 4.25, "avaliados": 3, "respostas": 27,
    "periodo": {"inicio": "2026-10-01", "fim": "2026-12-10"},
    "autor": "descartar", "nome_lider": "descartar",
}
LIDERANCA_SEM_DADOS_TEXTO = (
    "Avaliação de liderança: sem dados — nenhuma avaliação de "
    "liderança registrada; índice não inventado.")

# Completa: achado positivo desconto 0, score/sinais intactos.
p = dict(PESSOAS_COMPLETO, lideranca=LIDERANCA_COMPLETA)
d = montar_diagnostico(resumo(pessoas=p, **FINANCEIRO))
confere("lideranca completa: media alta positiva, score 82 intacto",
        d["score"] == 82.0 and d["sinais_avaliados"] == 4
        and any(a["nivel"] == "positivo" and a["desconto"] == 0
                and a["texto"] == "Avaliação de liderança: média "
                "4,25 de 5 (faixa alta), 3 avaliados, 27 respostas, "
                "período de 01/10/2026 a 10/12/2026."
                for a in d["achados"]), d["achados"])
confere("lideranca completa: sanitizada so com o agregado",
        sanitizar_pessoas(p)["lideranca"] == {
            "sem_dados": False, "media": 4.25, "avaliados": 3,
            "respostas": 27,
            "periodo": {"inicio": "2026-10-01", "fim": "2026-12-10"}},
        sanitizar_pessoas(p)["lideranca"])

# Faixas: >=4 positivo, 3-3,99 observacao, <3 atencao.
for media, faixa, nivel in [(4.0, "alta", "positivo"),
                            (3.5, "intermediária", "observacao"),
                            (3.99, "intermediária", "observacao"),
                            (2.4, "baixa", "atencao")]:
    lid = dict(LIDERANCA_COMPLETA, media=media)
    d = montar_diagnostico(resumo(
        pessoas=dict(PESSOAS_COMPLETO, lideranca=lid), **FINANCEIRO))
    confere(f"lideranca media {media}: faixa {faixa} desconto 0",
            d["score"] == 82.0
            and any(a["texto"].startswith("Avaliação de liderança:")
                    and f"(faixa {faixa})" in a["texto"]
                    and a["nivel"] == nivel and a["desconto"] == 0
                    for a in d["achados"]), d["achados"])

# Ausente (ERP antigo), media null e pessoas null: mesma observação.
for rotulo, dados in [
        ("ausente", resumo(pessoas=PESSOAS_COMPLETO, **FINANCEIRO)),
        ("media null", resumo(pessoas=dict(
            PESSOAS_COMPLETO,
            lideranca={"media": None, "avaliados": 0, "respostas": 0,
                       "periodo": None}), **FINANCEIRO)),
        ("pessoas null", resumo(pessoas=None, **FINANCEIRO))]:
    d = montar_diagnostico(dados)
    confere(f"lideranca {rotulo}: observacao sem indice inventado",
            d["score"] == 82.0
            and any(a["texto"] == LIDERANCA_SEM_DADOS_TEXTO
                    and a["nivel"] == "observacao"
                    and a["desconto"] == 0 for a in d["achados"]), d)

# Inválida: qualquer tipo/faixa fora do contrato vira sem dados.
INVALIDAS_LID = [
    ("media acima de 5", dict(LIDERANCA_COMPLETA, media=5.4)),
    ("media abaixo de 1", dict(LIDERANCA_COMPLETA, media=0.5)),
    ("media string", dict(LIDERANCA_COMPLETA, media="4,25")),
    ("media bool", dict(LIDERANCA_COMPLETA, media=True)),
    ("media nan", dict(LIDERANCA_COMPLETA, media=float("nan"))),
    ("avaliados zero", dict(LIDERANCA_COMPLETA, avaliados=0)),
    ("avaliados string", dict(LIDERANCA_COMPLETA, avaliados="3")),
    ("respostas zero", dict(LIDERANCA_COMPLETA, respostas=0)),
    ("respostas negativa", dict(LIDERANCA_COMPLETA, respostas=-2)),
    ("respostas fracionaria", dict(LIDERANCA_COMPLETA, respostas=2.5)),
    ("periodo string", dict(LIDERANCA_COMPLETA, periodo="2026")),
    ("periodo formato errado",
     dict(LIDERANCA_COMPLETA,
          periodo={"inicio": "01/10/2026", "fim": "2026-12-10"})),
    ("periodo data inexistente",
     dict(LIDERANCA_COMPLETA,
          periodo={"inicio": "2026-10-01", "fim": "2026-02-30"})),
    ("periodo invertido",
     dict(LIDERANCA_COMPLETA,
          periodo={"inicio": "2026-12-10", "fim": "2026-10-01"})),
    ("nao-dict", "lideranca"),
    ("null", None),
]
for rotulo, lid in INVALIDAS_LID:
    s = sanitizar_lideranca(lid)
    d = montar_diagnostico(resumo(
        pessoas=dict(PESSOAS_COMPLETO, lideranca=lid), **FINANCEIRO))
    confere(f"lideranca invalida ({rotulo}): sem dados, sem quebrar",
            s["sem_dados"] is True and s["media"] is None
            and d["score"] == 82.0
            and any(a["texto"] == LIDERANCA_SEM_DADOS_TEXTO
                    for a in d["achados"]), (s, d["achados"]))

# Período null com média válida: mostra sem inventar período.
lid = dict(LIDERANCA_COMPLETA, periodo=None)
d = montar_diagnostico(resumo(
    pessoas=dict(PESSOAS_COMPLETO, lideranca=lid), **FINANCEIRO))
confere("lideranca sem periodo: periodo nao informado",
        any("média 4,25 de 5" in a["texto"]
            and "período não informado" in a["texto"]
            for a in d["achados"]), d["achados"])

print(f"\n{TOTAL[0] - len(FALHAS)}/{TOTAL[0]} PASS" if not FALHAS
      else f"\nFALHAS: {FALHAS}")
sys.exit(1 if FALHAS else 0)
