"""Teste do espelho segmento_operacao ERP->EDRAS (28/12/2026).

Sem banco/rede: sanitizador so agregados, achado desconto 0 so com
numero real, diagnostico expoe segmento_operacao e nao inventa
bloco ausente. Rode: python3 scripts/teste_espelho_segmento_operacao.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from routes.routes_ponte_erp import (  # noqa: E402
    achado_segmento_operacao, montar_diagnostico,
    sanitizar_segmento_operacao)

falhas = []
total = [0]


def caso(nome, cond, detalhe=""):
    total[0] += 1
    print(("OK  " if cond else "FALHA ") + nome
          + ("" if cond else f" :: {detalhe}"))
    if not cond:
        falhas.append(nome)


bloco = sanitizar_segmento_operacao({
    "segmento": "lava_car",
    "colecoes": {"pedidos_lav": 3, "clientes_lav": 2, "evil;drop": 9},
    "vendas_segmento": {"qtd_90d": 3, "total_90d": 240.5,
                        "qtd_mes_atual": 1, "total_mes_atual": 80},
    "documento": "123"})
caso("sanitiza so agregados", bloco["colecoes"] == {
    "pedidos_lav": 3, "clientes_lav": 2}
    and "documento" not in str(bloco), bloco)
caso("ausente/vazio = None", sanitizar_segmento_operacao(None) is None
     and sanitizar_segmento_operacao(
         {"segmento": "x", "colecoes": {}}) is None)
achado = achado_segmento_operacao(bloco)
caso("achado desconto 0 com numeros", len(achado) == 1
     and achado[0]["desconto"] == 0
     and "240,50" in achado[0]["texto"], achado)
caso("sem bloco sem achado", achado_segmento_operacao(None) == [])
diag = montar_diagnostico({"segmento_operacao": {
    "segmento": "barbearia", "colecoes": {"agendamentos_barb": 4},
    "vendas_segmento": {"qtd_90d": 2, "total_90d": 160,
                        "qtd_mes_atual": 2, "total_mes_atual": 160}}})
caso("diagnostico expoe bloco e achado",
     diag["segmento_operacao"]["segmento"] == "barbearia"
     and any("barbearia" in a["texto"] for a in diag["achados"]), diag)
diag2 = montar_diagnostico({})
caso("diagnostico sem bloco = null honesto",
     diag2["segmento_operacao"] is None, diag2)

print(f"\n{total[0] - len(falhas)}/{total[0]} casos OK")
sys.exit(1 if falhas else 0)
