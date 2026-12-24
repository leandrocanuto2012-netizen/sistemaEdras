"""Consistencia do espelho ERP no Console ADM (23/12/2026).

Contadores contam espelhadas, confianca efetiva Bronze sem termo
LGPD+validacao, score 100 so com base real, acessos sem nome e
delivery agregado. python scripts/teste_espelho_consistencia.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from routes.routes_admin_geral import montar_visao  # noqa: E402
from routes.routes_ponte_erp import (  # noqa: E402
    montar_diagnostico, sanitizar_acessos, sanitizar_delivery)

FALHAS = []
TOTAL = [0]


def confere(nome, cond, detalhe=""):
    TOTAL[0] += 1
    print(("PASS " if cond else "FAIL ") + nome
          + ("" if cond else f" :: {detalhe}"))
    if not cond:
        FALHAS.append(nome)


# 1) Contadores: 4 cadastradas sem vinculo + 3 espelhadas verdes
# = 7 empresas, 3 ponte ligada, 4 sem vinculo (mesma fonte radar).
empresas = [{"id": str(i), "nome": f"Empresa {i}"} for i in range(1, 5)]
espelhadas = [
    {"erp_empresa_id": 1, "nome": "Assados Nobre",
     "autorizado_em": "2026-12-23T00:00:00Z"},
    {"erp_empresa_id": 4, "nome": "Teste Logistica",
     "autorizado_em": "2026-12-23T00:00:00Z"},
    {"erp_empresa_id": 5, "nome": "Teste iFood",
     "autorizado_em": "2026-12-23T00:00:00Z"},
]
visao = montar_visao(empresas, 2, {}, [], {"hoje": 0, "ultimos_30_dias": 0},
                     {}, {}, {}, {"empresas": True}, total_empresas=4,
                     espelhadas=espelhadas)
r = visao["resumo"]
confere("contadores somam espelhadas sem duplicar",
        r["empresas"] == 7 and r["ponte_ligadas"] == 3
        and r["sem_vinculo"] == 4
        and len(visao["empresas"]["lista"]) == 7, r)
confere("espelhada na lista com ponte ligada",
        any(e.get("espelhada_erp") and e["ponte"]["ligado"]
            for e in visao["empresas"]["lista"]))

# 3) Confianca: completude Prata nao vira selo efetivo.
dados = {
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
    "logistica": {"armazem_seco": {"registros": 3, "armazenadas": 2,
                                   "quantidade_armazenada": 12,
                                   "expedidas": 1},
                  "frio_sensivel": {"registros": 0, "armazenadas": 0,
                                    "quantidade_armazenada": 0,
                                    "expedidas": 0},
                  "etiquetas_entrada_qtd": 2,
                  "notas_movimentacao_qtd": 2,
                  "conferencias_estoque_qtd": 1,
                  "conferencias_saida_qtd": 1,
                  "inventarios_qtd": 0,
                  "cobrancas_confirmadas": {"qtd": 2, "valor": 266},
                  "faturamento_cliente": {
                      "qtd": 6, "total": 1460, "total_90d": 1460,
                      "mes_atual_qtd": 6, "mes_atual_total": 1460,
                      "mes_atual_movimentacao": 310,
                      "mes_atual_transporte": 570,
                      "mes_atual_armazenamento": 580}},
    "tesouraria": {"hoje_status": "fechada", "saldo_atual": 200,
                   "saldo_referencia_data": "2026-12-23",
                   "caixas_abertos_qtd": 0,
                   "caixas_abertos_saldo": 0},
}
d = montar_diagnostico(dados)
confere("efetivo Bronze, calculado visivel como pendencia",
        d["nivel_confianca"] == "BRONZE"
        and d["nivel_calculado_ponte"] in ("PRATA", "OURO", "BRONZE")
        and ("termo LGPD" in d["confianca_motivo"]
             or d["nivel_calculado_ponte"] == "BRONZE"), d)

# Score 100 falso: margem sem despesa + zero vencidas sem conta.
fraco = montar_diagnostico({
    "faturamento": {"mes_atual": 27, "mes_anterior": 0, "total_90d": 27},
    "resultado": {"receitas_90d": 27, "despesas_90d": 0,
                  "resultado_90d": 27, "margem_pct": 100},
    "contas": {"a_receber_aberto": 27, "a_pagar_aberto": 0,
               "vencidas_qtd": 0, "vencidas_valor": 0},
    "estoque": {"itens": 1, "valor_estoque": 10,
                "abaixo_minimo_qtd": 0},
    "vendas": {"qtd_90d": 1, "ticket_medio": 27},
    "clientes": {"ativos_qtd": 0},
})
confere("pouco sinal positivo nao vira score 100",
        fraco["score"] is None, fraco)

# 6) Acessos sem nome/matricula mesmo se ERP mandar.
ac = sanitizar_acessos({
    "sem_dados": False, "total_30d": 1, "fora_horario_30d": 1,
    "liberados_por_codigo_30d": 0, "liberados_por_excecao_30d": 0,
    "recusados_30d": 0,
    "ultimos": [{"nome": "Fulano", "matricula": "123",
                 "em": "2026-12-23T23:00:00Z", "fora_horario": True,
                 "resultado": "entrou"}]})
confere("acessos agregado sem nome/matricula",
        ac["ultimos"] and "nome" not in ac["ultimos"][0]
        and "matricula" not in ac["ultimos"][0], ac)

# 5) Delivery agregado sanitizado.
dl = sanitizar_delivery({
    "conectado": True, "pedidos_hoje_qtd": 1, "pedidos_30d_qtd": 1,
    "vendas_hoje": 27, "vendas_30d": 27, "cancelados_30d_qtd": 1,
    "ticket_medio_30d": 27, "cliente": "descartar"})
confere("delivery agregado sem cliente",
        dl["vendas_hoje"] == 27 and "cliente" not in dl, dl)

print(f"\n{TOTAL[0] - len(FALHAS)}/{TOTAL[0]} checks")
sys.exit(1 if FALHAS else 0)
