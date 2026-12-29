"""Equivalencia ETL ligado: colecoes do segmento_operacao (29/12/2026).

O miolo de sanitizar_segmento_operacao (colecoes do espelho
ERP->EDRAS) roda via services/etl.py executar_pipeline. Entrada e
saida tem que ser IDENTICAS as de antes da ligacao: o oraculo abaixo
e a implementacao anterior (loop direto), copiada como referencia.

Sem banco/rede. Rode: python3 scripts/teste_etl_segmento_operacao.py
"""
import math
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import routes.routes_ponte_erp as ponte  # noqa: E402
from routes.routes_ponte_erp import (  # noqa: E402
    _inteiro_estrito, montar_diagnostico, sanitizar_segmento_operacao)

falhas = []
total = [0]


def caso(nome, cond, detalhe=""):
    total[0] += 1
    print(("OK  " if cond else "FALHA ") + nome
          + ("" if cond else f" :: {detalhe}"))
    if not cond:
        falhas.append(nome)


def oraculo(bruto):
    """Implementacao ANTES do ETL (loop direto), referencia exata."""
    if not isinstance(bruto, dict):
        return None
    segmento = bruto.get("segmento")
    if not isinstance(segmento, str) or not re.fullmatch(
            r"[a-z0-9_\-]{1,60}", segmento.strip().lower()):
        return None
    colecoes = {}
    bruto_colecoes = bruto.get("colecoes")
    if isinstance(bruto_colecoes, dict):
        for nome, qtd in list(bruto_colecoes.items())[:80]:
            if not isinstance(nome, str) or not re.fullmatch(
                    r"[a-z0-9_]{1,60}", nome):
                continue
            n = _inteiro_estrito(qtd)
            if n is None or n < 0:
                continue
            colecoes[nome] = n
    vendas = {"qtd_90d": 0, "total_90d": 0.0,
              "qtd_mes_atual": 0, "total_mes_atual": 0.0}
    bruto_vendas = bruto.get("vendas_segmento")
    if isinstance(bruto_vendas, dict):
        for campo in ("qtd_90d", "qtd_mes_atual"):
            n = _inteiro_estrito(bruto_vendas.get(campo))
            if n is not None and n >= 0:
                vendas[campo] = n
        for campo in ("total_90d", "total_mes_atual"):
            v = bruto_vendas.get(campo)
            if isinstance(v, (int, float)) and not isinstance(v, bool) \
                    and math.isfinite(v) and v >= 0:
                vendas[campo] = round(float(v), 2)
    if not any(colecoes.values()) and not vendas["qtd_90d"]:
        return None
    return {"segmento": segmento.strip().lower(),
            "colecoes": colecoes, "vendas_segmento": vendas}


VENDAS = {"qtd_90d": 3, "total_90d": 240.5,
          "qtd_mes_atual": 1, "total_mes_atual": 80}
CASOS = [
    ("normal", {"segmento": "lava_car",
                "colecoes": {"pedidos_lav": 3, "clientes_lav": 2},
                "vendas_segmento": VENDAS, "documento": "123"}),
    ("vazio None", None),
    ("vazio dict", {}),
    ("colecoes vazias sem vendas",
     {"segmento": "barbearia", "colecoes": {}}),
    ("colecoes vazias com vendas",
     {"segmento": "barbearia", "colecoes": {},
      "vendas_segmento": VENDAS}),
    ("colecoes ausente com vendas",
     {"segmento": "barbearia", "vendas_segmento": VENDAS}),
    ("colecoes None", {"segmento": "barbearia", "colecoes": None,
                       "vendas_segmento": VENDAS}),
    ("colecoes lista (tipo errado)",
     {"segmento": "barbearia", "colecoes": [("a", 1)],
      "vendas_segmento": VENDAS}),
    ("colecoes texto (tipo errado)",
     {"segmento": "barbearia", "colecoes": "pedidos",
      "vendas_segmento": VENDAS}),
    ("erro isolado: nome ruim no meio",
     {"segmento": "lava_car",
      "colecoes": {"ok_um": 1, "evil;drop": 9, "ok_dois": 2},
      "vendas_segmento": VENDAS}),
    ("erro isolado: qtd ruim no meio",
     {"segmento": "lava_car",
      "colecoes": {"ok_um": 1, "ruim": "3", "ok_dois": 2},
      "vendas_segmento": VENDAS}),
    ("tipos errados de qtd",
     {"segmento": "lava_car",
      "colecoes": {"a_bool": True, "b_frac": 2.9, "c_neg": -1,
                   "d_none": None, "e_lista": [1], "f_dict": {"x": 1},
                   "g_absurdo": 10 ** 18, "h_nan": float("nan"),
                   "i_inf": float("inf"), "ok": 5},
      "vendas_segmento": VENDAS}),
    ("float integral vira int",
     {"segmento": "lava_car", "colecoes": {"pedidos": 3.0},
      "vendas_segmento": VENDAS}),
    ("zero real mantido com outra colecao",
     {"segmento": "lava_car", "colecoes": {"vazia": 0, "cheia": 2},
      "vendas_segmento": VENDAS}),
    ("so zeros sem vendas = None",
     {"segmento": "lava_car", "colecoes": {"vazia": 0}}),
    ("nomes fora do formato descartados",
     {"segmento": "lava_car",
      "colecoes": {"Maiuscula": 1, "com-hifen": 1, "com espaco": 1,
                   "": 1, "x" * 61: 1, 123: 1, "ok": 4},
      "vendas_segmento": VENDAS}),
    ("segmento maiusculo com espaco",
     {"segmento": "  Lava_Car ", "colecoes": {"pedidos": 1},
      "vendas_segmento": VENDAS}),
    ("segmento tipo errado",
     {"segmento": 42, "colecoes": {"pedidos": 1},
      "vendas_segmento": VENDAS}),
    ("segmento formato errado",
     {"segmento": "lava car!", "colecoes": {"pedidos": 1},
      "vendas_segmento": VENDAS}),
    ("vendas tipo errado",
     {"segmento": "lava_car", "colecoes": {"pedidos": 1},
      "vendas_segmento": "muito"}),
    ("vendas campos errados",
     {"segmento": "lava_car", "colecoes": {"pedidos": 1},
      "vendas_segmento": {"qtd_90d": "3", "total_90d": -5,
                          "qtd_mes_atual": True,
                          "total_mes_atual": float("nan")}}),
    ("teto 80 colecoes",
     {"segmento": "lava_car",
      "colecoes": {f"col_{i}": 1 for i in range(85)},
      "vendas_segmento": VENDAS}),
    ("invalida dentro do teto consome vaga",
     {"segmento": "lava_car",
      "colecoes": dict([("Ruim", 1)]
                       + [(f"col_{i}", 1) for i in range(84)]),
      "vendas_segmento": VENDAS}),
    ("bruto lista/texto/numero", ["segmento"]),
    ("bruto texto", "lava_car"),
    ("bruto numero", 7),
]

for nome, entrada in CASOS:
    esperado = oraculo(entrada)
    obtido = sanitizar_segmento_operacao(entrada)
    caso(f"equivalencia: {nome}", obtido == esperado,
         f"esperado={esperado} obtido={obtido}")
    if isinstance(esperado, dict):
        caso(f"ordem das colecoes: {nome}",
             list(obtido["colecoes"]) == list(esperado["colecoes"]),
             obtido)

# Diagnostico inteiro nao muda no bloco ligado.
diag = montar_diagnostico({"segmento_operacao": CASOS[0][1]})
caso("diagnostico expoe bloco identico ao oraculo",
     diag["segmento_operacao"] == oraculo(CASOS[0][1]), diag)
caso("diagnostico sem bloco = null honesto",
     montar_diagnostico({})["segmento_operacao"] is None)

# Prova de que o ETL esta ligado (e nao um loop disfarcado).
if hasattr(ponte, "executar_pipeline"):
    original = ponte.executar_pipeline
    chamadas = []

    def contando(fonte, funcao, destino, **kw):
        chamadas.append(len(list(fonte)))
        return original(fonte, funcao, destino, **kw)

    ponte.executar_pipeline = contando
    try:
        bloco = sanitizar_segmento_operacao(CASOS[0][1])
    finally:
        ponte.executar_pipeline = original
    caso("ETL ligado: pipeline chamado 1x com os registros",
         chamadas == [2] and bloco == oraculo(CASOS[0][1]),
         f"chamadas={chamadas} bloco={bloco}")

    # Falha de destino/conexao interna propaga: nada de sucesso
    # fingido nem bloco inventado.
    def explodindo(fonte, funcao, destino, **kw):
        raise ConnectionError("destino fora do ar (simulado)")

    ponte.executar_pipeline = explodindo
    try:
        sanitizar_segmento_operacao(CASOS[0][1])
        propagou = False
    except ConnectionError:
        propagou = True
    finally:
        ponte.executar_pipeline = original
    caso("falha interna propaga sem fingir sucesso", propagou)
else:
    print("AVISO pipeline ainda nao ligado (pre-ligacao)")

print(f"\n{total[0] - len(falhas)}/{total[0]} casos OK")
sys.exit(1 if falhas else 0)
