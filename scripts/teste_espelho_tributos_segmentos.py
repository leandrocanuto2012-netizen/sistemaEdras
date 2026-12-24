"""Teste do espelho de tributos ERP->EDRAS em TODOS os segmentos.

Sem banco/rede: sanitizador plano+aninhado, matriz 17 segmentos +
sem segmento + mercado, achado só com número real, JSON do
diagnóstico com tributos_reforma e front com os valores.
Rode: python3 scripts/teste_espelho_tributos_segmentos.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from services.reforma_tributaria import (  # noqa: E402
    MAPA_SEGMENTO_ERP_PARA_SETOR, SEGMENTOS_ERP, resolver_setor,
    sanitizar_tributos_espelho, setor_codigo_do_segmento,
    tributos_tem_valor)
from routes.routes_ponte_erp import achado_tributos, montar_diagnostico  # noqa: E402

falhas = []
total = [0]


def caso(nome, cond, detalhe=""):
    total[0] += 1
    print(("OK  " if cond else "FALHA ") + nome
          + ("" if cond else f" :: {detalhe}"))
    if not cond:
        falhas.append(nome)


# --- Plano do contrato -----------------------------------------------------
plano = sanitizar_tributos_espelho({
    "normativa": "transicao", "competencia": "2026-12",
    "regime": "SIMPLES_NACIONAL", "segmento": "padaria",
    "segmento_publicado": True, "cnae": "1091-1/02",
    "aviso_contador": "confirmar enquadramento",
    "total_antiga_recolher": 600, "total_nova_recolher": 0,
    "total_nova_destaque": "1.234,56",
    "icms": 100, "iss": 0, "pis": 10, "cofins": 40,
    "ibs": 10.5, "cbs": 90, "icms_residual": 5, "documento": "123"})
caso("plano: recolher/destaque/aliases", plano["total_antiga_recolher"] == 600.0
     and plano["total_nova_recolher"] == 0.0
     and plano["total_nova_destaque"] == 1234.56
     and plano["total_antiga"] == 600.0 and plano["total_nova"] == 0.0
     and plano["destaque_ibs_cbs"] == 1234.56, plano)
caso("plano: metadados e setor mapeado", plano["segmento"] == "padaria"
     and plano["setor_codigo"] == "ALIM_PANIF"
     and plano["segmento_publicado"] is True
     and plano["aviso_contador"] == "confirmar enquadramento"
     and "documento" not in plano, plano)
caso("plano: 0 real mantido, tem valor", tributos_tem_valor(plano))

# --- Aninhado achatado ------------------------------------------------------
aninhado = sanitizar_tributos_espelho({
    "segmento": "restaurante",
    "antiga": {"valor_imposto": 600,
               "breakdown": {"icms": 100, "pis": "x", "cofins": 40}},
    "nova": {"valores": {"cbs": 90, "ibs": 10, "destaque_total": 100},
             "valor_recolher": 0}})
caso("aninhado: achata antiga/nova", aninhado["total_antiga_recolher"] == 600.0
     and aninhado["icms"] == 100.0 and "pis" not in aninhado
     and aninhado["cbs"] == 90.0 and aninhado["ibs"] == 10.0
     and aninhado["total_nova_recolher"] == 0.0
     and aninhado["total_nova_destaque"] == 100.0, aninhado)
caso("aninhado: detalhe preservado sanitizado",
     aninhado["antiga"]["total_recolher"] == 600.0
     and aninhado["nova"]["total_destaque"] == 100.0, aninhado)
misto = sanitizar_tributos_espelho({
    "total_nova_recolher": 7,
    "nova": {"valor_recolher": 9, "valores": {"destaque_total": 11}}})
caso("misto: plano vence, aninhado preenche",
     misto["total_nova_recolher"] == 7.0
     and misto["total_nova_destaque"] == 11.0, misto)

# --- Vazio / inválido honestos ---------------------------------------------
caso("vazio None", sanitizar_tributos_espelho({}) is None)
caso("não-dict None", sanitizar_tributos_espelho("x") is None)
caso("fora do contrato None", sanitizar_tributos_espelho({"foo": 1}) is None)
invalido = sanitizar_tributos_espelho({
    "segmento": None, "total_antiga_recolher": "abc",
    "total_nova_recolher": -5, "total_nova_destaque": "",
    "icms": True, "cbs": float("nan")})
caso("inválido: nenhum número inventado",
     not tributos_tem_valor(invalido)
     and all(c not in invalido for c in
             ("total_antiga_recolher", "total_nova_recolher",
              "total_nova_destaque", "icms", "cbs")), invalido)
caso("sem segmento: neutro + aviso, nunca açougue",
     invalido["setor_codigo"] == "SEM_SETOR"
     and invalido["benchmark_disponivel"] is False
     and "aviso_setor" in invalido, invalido)

# --- Matriz dos 18 segmentos + sem segmento + mercado -----------------------
ESPERADO = {
    "acougue": "ALIM_ASSADOS", "mercearia": "VAR_MERC",
    "padaria": "ALIM_PANIF", "restaurante": "ALIM_REST",
    "vestuario": "VAR_MODA", "autopecas": "VAR_AUTO",
    "farmacia": "VAR_FARM", "papelaria": "SEM_SETOR",
    "eletronicos": "SEM_SETOR", "moveis": "IND_METAL",
    "pizzaria": "ALIM_REST", "hospital": "SERV_SAUDE",
    "seguranca_corporativa": "SEM_SETOR", "igrejas": "SEM_SETOR",
    "condominios": "SEM_SETOR", "imobiliaria": "SEM_SETOR",
    "geral": "SEM_SETOR", "logistica_armazens": "SERV_LOG",
}
caso("18 segmentos no mapa", set(SEGMENTOS_ERP) == set(ESPERADO)
     and len(SEGMENTOS_ERP) == 18)
for segmento, setor in ESPERADO.items():
    r = resolver_setor(segmento)
    caso(f"matriz {segmento} -> {setor}",
         r["setor_codigo"] == setor
         and setor_codigo_do_segmento(segmento) == setor
         and (setor != "ALIM_ASSADOS" or segmento == "acougue")
         and (r["benchmark_disponivel"] is (setor != "SEM_SETOR"))
         and (bool(r["aviso"]) is (setor == "SEM_SETOR"
              or r["qualidade"] == "aproximado")), r)
    t = sanitizar_tributos_espelho(
        {"segmento": segmento, "total_antiga_recolher": 1})
    caso(f"espelho {segmento} setor {setor}",
         t["setor_codigo"] == setor and t["segmento"] == segmento, t)
caso("mercado legado -> mercearia/VAR_MERC",
     resolver_setor("mercado")["setor_codigo"] == "VAR_MERC"
     and sanitizar_tributos_espelho(
         {"segmento": "mercado", "total_nova": 1})["segmento"] == "mercearia")
for sem in (None, "", "  ", "segmento_que_nao_existe"):
    r = resolver_setor(sem)
    caso(f"sem/desconhecido {sem!r} -> SEM_SETOR",
         r["setor_codigo"] == "SEM_SETOR" and r["aviso"]
         and r["benchmark_disponivel"] is False, r)
caso("setor EDRAS válido preservado",
     resolver_setor("ALIM_PANIF")["setor_codigo"] == "ALIM_PANIF")

# --- Achado só com número real ----------------------------------------------
caso("achado sem valor: nenhum", achado_tributos(None) == []
     and achado_tributos(invalido) == []
     and achado_tributos(sanitizar_tributos_espelho(
         {"normativa": "nova", "segmento": "padaria"})) == [])
ach = achado_tributos(plano)
caso("achado com valor traz os números", len(ach) == 1
     and "R$ 600,00" in ach[0]["texto"]
     and "nova a recolher R$ 0,00" in ach[0]["texto"]
     and "destaque ≠ a recolher" in ach[0]["texto"]
     and "R$ 1.234,56" in ach[0]["texto"]
     and "confirmar enquadramento" in ach[0]["texto"], ach)

# --- Diagnóstico: JSON inclui tributos_reforma -------------------------------
d = montar_diagnostico({"tributos": {
    "segmento": "farmacia", "total_antiga_recolher": 10,
    "total_nova_recolher": 2, "total_nova_destaque": 3}})
caso("diagnóstico inclui tributos_reforma",
     d["tributos_reforma"]["setor_codigo"] == "VAR_FARM"
     and d["tributos_reforma"]["total_nova_destaque"] == 3.0, d)
d_sem = montar_diagnostico({})
caso("diagnóstico sem tributos: null honesto, sem achado de espelho",
     d_sem["tributos_reforma"] is None
     and not any("Reforma Tributária" in a["texto"]
                 for a in d_sem["achados"]), d_sem)
raiz = pathlib.Path(__file__).resolve().parents[1]
ponte = (raiz / "routes/routes_ponte_erp.py").read_text(encoding="utf-8")
caso("rota diagnóstico devolve tributos_reforma no JSON",
     '"tributos_reforma": diagnostico.get("tributos_reforma")' in ponte)
consultoria = (raiz / "routes/routes_consultoria.py").read_text(encoding="utf-8")
caso("consultoria sem default açougue",
     '"setor_codigo": "ALIM_ASSADOS"' not in consultoria
     and '"setor_codigo": "SEM_SETOR"' in consultoria)
admin = (raiz / "static/admin.html").read_text(encoding="utf-8")
caso("front exibe recolher x destaque no diagnóstico e movimentações",
     "secaoTributosReforma(d.tributos_reforma)" in admin
     and "secaoTributosReforma(tributosMovimentacoes)" in admin
     and "Antiga — a recolher" in admin and "Nova — a recolher" in admin
     and "destaque ≠ a recolher" in admin and "aviso_contador" in admin)

print(f"\n{total[0]} casos, {len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
