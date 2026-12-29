"""Teste dos módulos de eventos (pub/sub) e ETL do EDRAS 360°.

Módulos puros (services/eventos.py, services/etl.py): sem banco,
sem rede, sem dado de produção. Cobre entrega, curinga, uma-vez,
cancelamento, isolamento de erro de assinante, validação, pipeline
extrair→transformar→carregar, erro por registro, modo estrito e
vazio (destino não é chamado com lote vazio).
"""
import os
import sys

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from services.eventos import BarramentoEventos, Evento  # noqa: E402
from services.etl import (  # noqa: E402
    ErroETL, carregar, compor, executar_pipeline, exigir_campos,
    extrair, renomear_campos, selecionar_campos, transformar)

falhas = []


def checa(cond, msg):
    print(("ok  " if cond else "FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def espera_erro(fn, msg):
    try:
        fn()
    except (ValueError, ErroETL):
        checa(True, msg)
    else:
        checa(False, msg)


# --- eventos: entrega básica e payload isolado -------------------------
bus = BarramentoEventos()
recebidos = []
bus.assinar("diagnostico.pronto", lambda ev: recebidos.append(ev))
res = bus.publicar("diagnostico.pronto", {"empresa_id": 7})
checa(res.ok and res.entregues == 1, "publica e entrega a 1 assinante")
checa(len(recebidos) == 1 and isinstance(recebidos[0], Evento)
      and recebidos[0].payload == {"empresa_id": 7}
      and bool(recebidos[0].id) and bool(recebidos[0].publicado_em),
      "evento chega com payload, id e instante")
original = {"itens": [1]}
bus.publicar("diagnostico.pronto", original)
recebidos[-1].payload["itens"].append(2)
checa(original == {"itens": [1]},
      "mutar payload recebido não altera o do publicador")

# --- eventos: sem assinante, curinga, uma-vez, cancelar ----------------
res = bus.publicar("ninguem.escuta", {})
checa(res.ok and res.entregues == 0,
      "publicar sem assinante não é erro (entregues=0)")
todos = []
bus.assinar("*", lambda ev: todos.append(ev.nome))
bus.publicar("a.b", {})
bus.publicar("c", {})
checa(todos == ["a.b", "c"], "curinga * recebe todos os eventos")

uma = []
bus.assinar("so.uma", lambda ev: uma.append(1), uma_vez=True)
bus.publicar("so.uma", {})
bus.publicar("so.uma", {})
checa(len(uma) == 1, "uma_vez entrega uma vez só")

cancelavel = []
cancelar = bus.assinar("cancelavel", lambda ev: cancelavel.append(1))
checa(cancelar() is True and cancelar() is False,
      "cancelar desassina uma vez; segunda chamada é False")
bus.publicar("cancelavel", {})
checa(cancelavel == [], "assinante cancelado não recebe")

# --- eventos: erro de assinante isolado --------------------------------
def quebra(ev):
    raise RuntimeError("falhou de propósito")


bus2 = BarramentoEventos()
bus2.assinar("x", quebra)
bus2.assinar("x", lambda ev: "sobreviveu")
res = bus2.publicar("x", {})
checa(not res.ok and res.entregues == 2
      and res.resultados == ("sobreviveu",)
      and len(res.erros) == 1 and "quebra" in res.erros[0]["assinante"]
      and "RuntimeError" in res.erros[0]["erro"],
      "erro de um assinante não derruba os demais e volta nomeado")

# --- eventos: validação --------------------------------------------------
espera_erro(lambda: bus.publicar("", {}), "nome vazio é recusado")
espera_erro(lambda: bus.publicar("*", {}), "publicar '*' é recusado")
espera_erro(lambda: bus.publicar("a..b", {}), "nome com parte vazia recusado")
espera_erro(lambda: bus.publicar("a b", {}), "nome com espaço recusado")
espera_erro(lambda: bus.publicar("a", [1]), "payload não-dict recusado")
espera_erro(lambda: bus.assinar("a", "não-função"),
            "assinante não chamável recusado")
checa(bus.assinantes() >= 2 and bus.assinantes("diagnostico.pronto") == 1,
      "contagem de assinantes total e por evento")
bus.limpar()
checa(bus.assinantes() == 0, "limpar remove todos os assinantes")

# --- ETL: extrair --------------------------------------------------------
checa(extrair(None) == [] and extrair([]) == [],
      "extrair None/vazio devolve lista vazia")
checa(extrair({"a": 1}) == [{"a": 1}], "extrair dict único vira lote de 1")
checa(extrair(lambda: [{"a": 1}]) == [{"a": 1}],
      "extrair aceita fonte chamável")
espera_erro(lambda: extrair([{"a": 1}, 42]),
            "registro não-dict é erro nomeado")

# --- ETL: transformar ----------------------------------------------------
bons, erros = transformar(
    [{"v": 1}, {"v": "x"}, {"v": 3}],
    lambda r: {"v": int(r["v"])})
checa(bons == [{"v": 1}, {"v": 3}] and len(erros) == 1
      and erros[0]["indice"] == 1,
      "erro por registro é coletado e o lote segue")
bons, erros = transformar([{"v": 1}, {"v": 2}],
                          lambda r: None if r["v"] == 1 else r)
checa(bons == [{"v": 2}] and erros == [],
      "devolver None descarta sem ser erro (filtro)")
bons, erros = transformar([{"v": 1}], lambda r: [1])
checa(bons == [] and len(erros) == 1,
      "transformação devolvendo não-dict é erro do registro")
espera_erro(lambda: transformar([{"v": "x"}],
                                lambda r: {"v": int(r["v"])},
                                estrito=True),
            "modo estrito interrompe no primeiro erro")

# --- ETL: carregar e pipeline -------------------------------------------
destino = []
checa(carregar([], destino) == 0 and destino == [],
      "carregar vazio não chama/altera o destino")
checa(carregar([{"a": 1}], destino) == 1 and destino == [{"a": 1}],
      "carregar em lista faz extend e conta")
chamadas = []
checa(carregar([], lambda lote: chamadas.append(lote)) == 0
      and chamadas == [],
      "destino chamável não é chamado com lote vazio")

saida = []
res = executar_pipeline(
    [{"nome": " Ana ", "idade": "30", "extra": 1},
     {"idade": "20"},
     {"nome": "Bia", "idade": "x"}],
    compor(exigir_campos("nome", "idade"),
           selecionar_campos("nome", "idade"),
           lambda r: {"nome": r["nome"].strip(),
                      "idade": int(r["idade"])}),
    saida)
checa(res.lidos == 3 and res.transformados == 1
      and res.carregados == 1 and len(res.erros) == 2
      and saida == [{"nome": "Ana", "idade": 30}] and not res.ok,
      "pipeline completo: conta lidos/transformados/carregados/erros")
res = executar_pipeline([], lambda r: r, saida)
checa(res.ok and res.lidos == 0 and res.carregados == 0
      and saida == [{"nome": "Ana", "idade": 30}],
      "pipeline vazio é ok e não apaga o destino")
res = executar_pipeline(None, lambda r: r, [])
checa(res.ok and res.lidos == 0, "pipeline com fonte None é vazio ok")

# --- ETL: transformações prontas ----------------------------------------
checa(selecionar_campos("a", "z")({"a": 1, "b": 2}) == {"a": 1},
      "selecionar_campos não inventa campo ausente")
checa(renomear_campos({"a": "x"})({"a": 1, "b": 2}) == {"x": 1, "b": 2},
      "renomear_campos troca só o mapeado")
espera_erro(lambda: exigir_campos("nome")({"nome": "  "}),
            "exigir_campos recusa texto vazio")

# --- ETL: casos de mesa ampliados (Leandro, 2026-12-29) ------------------
# Tipo errado em cada etapa
espera_erro(lambda: extrair("abc"),
            "fonte texto é erro nomeado, não vira registro")
espera_erro(lambda: transformar([{"a": 1}], "não-função"),
            "transformação não chamável é recusada")
espera_erro(lambda: carregar([{"a": 1}], 42),
            "destino de tipo errado é recusado")
checa(extrair(iter([{"a": 1}, {"a": 2}])) == [{"a": 1}, {"a": 2}],
      "extrair aceita gerador/iterável")
checa(extrair(lambda: None) == [],
      "fonte chamável devolvendo None é vazio ok")


def fonte_sem_conexao():
    raise ConnectionError("conexão caiu")


destino_intacto = [{"ja": "existia"}]
try:
    executar_pipeline(fonte_sem_conexao, lambda r: r, destino_intacto)
    checa(False, "falha de conexão na fonte propaga")
except ConnectionError:
    checa(destino_intacto == [{"ja": "existia"}],
          "falha de conexão na fonte propaga e não toca o destino")


def destino_fora(lote):
    raise ConnectionError("destino fora")


try:
    executar_pipeline([{"a": 1}], lambda r: r, destino_fora)
    checa(False, "falha de conexão no destino propaga")
except ConnectionError:
    checa(True, "falha de conexão no destino propaga, sem sucesso fingido")

# Modo estrito no pipeline: nada é carregado
saida_estrita = []
espera_erro(lambda: executar_pipeline(
    [{"v": 1}, {"v": "x"}], lambda r: {"v": int(r["v"])},
    saida_estrita, estrito=True),
    "pipeline estrito interrompe no primeiro erro")
checa(saida_estrita == [], "pipeline estrito não carrega lote parcial")

# Destino confirmando parcial; True não é contagem
checa(carregar([{"a": 1}, {"a": 2}, {"a": 3}], lambda lote: 2) == 2,
      "destino pode confirmar carregados parcial")
checa(carregar([{"a": 1}, {"a": 2}], lambda lote: True) == 2,
      "destino devolvendo True não vira contagem 1")

# Todos descartados: destino não é chamado, resultado zerado sem erro
chamadas2 = []
res = executar_pipeline([{"a": 1}], lambda r: None,
                        lambda lote: chamadas2.append(lote))
checa(res.ok and res.lidos == 1 and res.transformados == 0
      and res.carregados == 0 and chamadas2 == [],
      "tudo descartado: destino não chamado, sem erro inventado")

# Transformações prontas: bordas
checa(exigir_campos("v")({"v": 0}) == {"v": 0},
      "exigir_campos aceita zero (não é ausência)")
checa(compor(lambda r: None, lambda r: {"nunca": 1})({"a": 1}) is None,
      "compor: None no meio descarta e não chama o resto")
checa(renomear_campos(None)({"a": 1}) == {"a": 1},
      "renomear_campos sem mapa mantém as chaves")
checa(selecionar_campos()({"a": 1}) == {},
      "selecionar_campos sem campos devolve vazio, sem inventar")

print("FALHAS:", len(falhas))
sys.exit(1 if falhas else 0)
