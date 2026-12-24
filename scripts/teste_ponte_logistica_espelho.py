"""Teste do espelho Logistica e Armazens + tesouraria (ponte ERP).

O ERP ja mandava os blocos logistica/tesouraria no diagnostico
(ponte-edras.js montarLogistica/montarTesouraria), mas o EDRAS
descartava os dois: indicadores nao traziam e nenhum achado citava.
Leandro apontou em 23/12/2026 que a logistica nao espelhava.

Cobre: bloco valido sanitizado sem campo pessoal/fora do contrato,
bloco ausente/invalido = sem dados (nunca zero inventado), achado
com os agregados e faturamento separado, tesouraria espelhada e
diagnostico com logistica contando como atividade.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from routes.routes_ponte_erp import (  # noqa: E402
    achados_logistica_tesouraria, montar_diagnostico,
    sanitizar_autorizadas_erp, sanitizar_logistica,
    sanitizar_tesouraria)

FALHAS = []
TOTAL = [0]


def confere(nome, condicao, detalhe=""):
    TOTAL[0] += 1
    print(("PASS " if condicao else "FAIL ") + nome
          + ("" if condicao else f" :: {detalhe}"))
    if not condicao:
        FALHAS.append(nome)


LOGISTICA = {
    "segmento": "logistica_armazens",
    "armazem_seco": {"registros": 3, "armazenadas": 2,
                     "quantidade_armazenada": 120.5, "expedidas": 1},
    "frio_sensivel": {"registros": 1, "armazenadas": 1,
                      "quantidade_armazenada": 40, "expedidas": 0},
    "etiquetas_entrada_qtd": 4,
    "notas_movimentacao_qtd": 5,
    "conferencias_estoque_qtd": 2,
    "conferencias_saida_qtd": 3,
    "inventarios_qtd": 1,
    "cobrancas_confirmadas": {"qtd": 2, "valor": 660.0},
    "faturamento_cliente": {
        "qtd": 3, "total": 1010.0, "mes_atual_qtd": 3,
        "mes_atual_total": 1010.0, "mes_atual_movimentacao": 190.0,
        "mes_atual_transporte": 390.0, "mes_atual_armazenamento": 430.0},
    # Fora do contrato: nunca espelha.
    "cliente_nome": "Cliente Secreto", "lote": "LOTE-1",
    "pallet": "PALLET-1", "endereco": "Rua 7",
}
TESOURARIA = {"hoje_status": "fechada", "saldo_atual": 200.0,
              "saldo_referencia_data": "2026-12-23",
              "caixas_abertos_qtd": 0, "caixas_abertos_saldo": 0.0}

log = sanitizar_logistica(LOGISTICA)
confere("logistica valida sem sem_dados", log.get("sem_dados") is False, log)
confere("logistica sem dado pessoal",
        not any(k in log for k in ("cliente_nome", "lote", "pallet",
                                   "endereco")), log)
confere("logistica faturamento separado",
        log["faturamento_cliente"]["mes_atual_transporte"] == 390.0, log)
confere("logistica ausente = sem dados",
        sanitizar_logistica(None).get("sem_dados") is True)
confere("logistica invalida = sem dados",
        sanitizar_logistica({"armazem_seco": {"registros": -1}})
        .get("sem_dados") is True)
confere("logistica contagem string = sem dados",
        sanitizar_logistica({**LOGISTICA, "inventarios_qtd": "1"})
        .get("sem_dados") is True)

tes = sanitizar_tesouraria(TESOURARIA)
confere("tesouraria valida", tes.get("sem_dados") is False
        and tes["saldo_atual"] == 200.0, tes)
confere("tesouraria ausente = sem dados",
        sanitizar_tesouraria(None).get("sem_dados") is True)
confere("tesouraria status invalido = sem dados",
        sanitizar_tesouraria({**TESOURARIA, "hoje_status": "x"})
        .get("sem_dados") is True)

achados = achados_logistica_tesouraria(log, tes)
texto = " ".join(a["texto"] for a in achados)
confere("achado logistica com agregados",
        "Logística e Armazéns espelhada" in texto
        and "2 carga(s) no seco" in texto
        and "1.010,00" in texto, texto)
confere("achado tesouraria", "Tesouraria espelhada" in texto
        and "200,00" in texto, texto)
confere("achado sem dado pessoal", "Cliente Secreto" not in texto
        and "LOTE-1" not in texto, texto)
confere("sem blocos = sem achado inventado",
        achados_logistica_tesouraria(sanitizar_logistica(None),
                                     sanitizar_tesouraria(None)) == [])

# Diagnostico: logistica sozinha conta como atividade e entra no achado.
d = montar_diagnostico({"logistica": LOGISTICA, "tesouraria": TESOURARIA})
confere("diagnostico cita logistica espelhada",
        any("Logística e Armazéns espelhada" in a["texto"]
            for a in d["achados"]), d["achados"])

# Rota devolve indicadores logistica/tesouraria (contrato da tela).
fonte = open(os.path.join(os.path.dirname(__file__), "..", "routes",
                          "routes_ponte_erp.py"), encoding="utf-8").read()
confere("indicadores incluem logistica/tesouraria",
        '"logistica": sanitizar_logistica' in fonte
        and '"tesouraria": sanitizar_tesouraria' in fonte)
admin = open(os.path.join(os.path.dirname(__file__), "..", "static",
                          "admin.html"), encoding="utf-8").read()
confere("console mostra cards logistica/tesouraria",
        "['Logística e Armazéns', 'logistica']" in admin
        and "['Tesouraria', 'tesouraria']" in admin)


# Verde ligado mostra sozinho: lista de autorizadas sanitizada,
# duplicado conta uma vez, invalido fora, revogado nao vem na lista.
aut = sanitizar_autorizadas_erp({"ok": True, "empresas": [
    {"empresa_id": 987, "nome": "Empresa Generica 987 Ltda",
     "segmento": "logistica_armazens",
     "autorizado_em": "2026-12-23T21:35:00"},
    {"empresa_id": 987, "nome": "duplicada"},
    {"empresa_id": "654", "nome": "id string invalido"},
    {"empresa_id": -1}, "lixo"]})
confere("autorizadas: so valida uma vez",
        aut is not None and len(aut) == 1
        and aut[0]["erp_empresa_id"] == 987
        and aut[0]["segmento"] == "logistica_armazens", aut)
confere("autorizadas malformada = None honesto",
        sanitizar_autorizadas_erp({"empresas": "x"}) is None
        and sanitizar_autorizadas_erp(None) is None)
consultoria = open(os.path.join(os.path.dirname(__file__), "..", "routes",
                                "routes_consultoria.py"),
                   encoding="utf-8").read()
confere("radar funde espelhadas sem vinculo manual",
        "_linhas_espelhadas_erp" in consultoria
        and "espelhada_erp" in consultoria)
confere("console abre espelhada na pagina do relatorio 360",
        "inspecionar_espelhada_erp_id" in admin
        and "abrirEspelhadaErp" not in admin)
indice = open(os.path.join(os.path.dirname(__file__), "..", "static",
                           "index.html"), encoding="utf-8").read()
confere("pagina 360 da espelhada com graficos e impressao",
        "abrirInspecaoEspelhadaErpPorId" in indice
        and "inspecionarEspelhadaComoAdmin" in indice
        and "rel-graficos-confiabilidade" in indice
        and "rel-marca-pagina" in indice
        and "Compacto" in indice)
# Selo efetivo Bronze mesmo com completude calculada maior.
from routes.routes_ponte_erp import confianca_ponte
efetivo, calculado, motivo = confianca_ponte(
    {"faturamento": {"mes_atual": 100}, "resultado": {"receitas_90d": 100},
     "contas": {"a_receber_aberto": 10}, "estoque": {"itens": 1},
     "vendas": {"qtd_90d": 1}, "clientes": {"ativos": 1}}, 987)
confere("espelhada sem validacao = Bronze efetivo",
        efetivo == "BRONZE" and calculado in ("PRATA", "OURO")
        and "termo LGPD" in motivo, (efetivo, calculado, motivo))
confere("diagnostico nivel efetivo Bronze",
        d["nivel_confianca"] == "BRONZE"
        and "nivel_calculado_ponte" in d, d)
# Contadores: espelhada conta ponte ligada sem duplicar vinculada.
from routes.routes_admin_geral import montar_visao
visao = montar_visao(
    [{"id": "a", "nome": "Cadastrada"}], 0, {}, [], None,
    {987: {"ligado": True, "motivo": "ligado"}}, {}, {},
    {"empresas": True}, total_empresas=1,
    espelhadas=[{"erp_empresa_id": 987, "nome": "Empresa Generica 987 Ltda",
                 "autorizado_em": "2026-12-23T21:35:00"}])
confere("contadores contam espelhada verde",
        visao["resumo"]["ponte_ligadas"] == 1
        and visao["resumo"]["empresas"] == 2
        and visao["resumo"]["espelhadas_erp"] == 1
        and any(e.get("espelhada_erp")
                for e in visao["empresas"]["lista"]), visao["resumo"])

print(f"\n{TOTAL[0] - len(FALHAS)}/{TOTAL[0]} checks")
sys.exit(1 if FALHAS else 0)
