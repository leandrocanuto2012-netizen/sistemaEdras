"""Teste Reforma Tributária EDRAS: serviço puro + contrato das telas.

Sem banco e sem rede: valida normativa por competência (antiga ativa
p/ período anterior, transição 2026 destaque sem recolhimento, nova
2027 CBS cobrada/PIS-COFINS extintos), CNAE mascarado, Simples sem
recolhimento inventado, sanitização do espelho e textos sem promessa
de emissão. Rode: python3 scripts/teste_reforma_tributaria.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from services.reforma_tributaria import (  # noqa: E402
    impacto_faturamento, normalizar_cnae, normalizar_cnaes_secundarios,
    normativa_da_competencia, sanitizar_tributos_espelho,
)

falhas = []


def caso(nome, cond):
    print(("OK  " if cond else "FALHA ") + nome)
    if not cond:
        falhas.append(nome)


caso("2025 automática = antiga", normativa_da_competencia("2025-06") == "antiga")
caso("2026 automática = transição", normativa_da_competencia("2026-12") == "transicao")
caso("2027 automática = nova", normativa_da_competencia("2027-01") == "nova")
caso("chave antiga vence data", normativa_da_competencia("2027-01", "ANTIGA") == "antiga")
caso("CNAE máscara", normalizar_cnae("5611201") == "5611-2/01")
caso("CNAE secundários", normalizar_cnaes_secundarios("5611201, 4711302")
     == "5611-2/01, 4711-3/02")
try:
    normalizar_cnae("123")
    caso("CNAE inválido nega", False)
except ValueError:
    caso("CNAE inválido nega", True)

t26 = impacto_faturamento(100000, "2026-12", "LUCRO_PRESUMIDO")
caso("2026 destaque 1%", t26["destaque_ibs_cbs"] == 1000.0)
caso("2026 sem recolhimento", t26["recolhimento_ibs_cbs_estimado"] == 0.0)
caso("2026 PIS/COFINS vigentes", t26["pis_cofins_vigentes"] is True)
t27 = impacto_faturamento(100000, "2027-03", "LUCRO_PRESUMIDO")
caso("2027 recolhe CBS+IBS", t27["recolhimento_ibs_cbs_estimado"] == 10500.0)
caso("2027 PIS/COFINS extintos", t27["pis_cofins_vigentes"] is False)
s27 = impacto_faturamento(100000, "2027-03", "SIMPLES_NACIONAL")
caso("Simples sem recolhimento inventado",
     s27["recolhimento_ibs_cbs_estimado"] == 0.0 and s27["destaque_ibs_cbs"] > 0)
s27r = impacto_faturamento(100000, "2027-03", "SIMPLES_NACIONAL",
                           opcao_regime_regular=True)
caso("Simples regime regular recolhe", s27r["recolhimento_ibs_cbs_estimado"] > 0)
ant = impacto_faturamento(100000, "2025-06", "LUCRO_REAL",
                          aliquota_antiga_pct=6)
caso("anterior antiga intacta", ant["normativa"] == "antiga"
     and ant["destaque_ibs_cbs"] == 0.0 and ant["carga_antiga_estimada"] == 6000.0)
caso("2030 fator ICMS/ISS 0,8",
     impacto_faturamento(1000, "2030-01")["fator_icms_iss"] == 0.8)
for _cat,_esp in [("padrao",105.0),("cesta_basica",0.0),("saude",42.0),
                  ("profissional_liberal",73.5),("imoveis_locacao",31.5),
                  ("imoveis",105.0),("financeiro",105.0)]:
    caso("categoria "+_cat+" igual ERP base 1000",
         impacto_faturamento(1000,"2027-06","LUCRO_PRESUMIDO",
                             categoria_fiscal=_cat)["destaque_ibs_cbs"]==_esp)
caso("2029 sem referencia destaque None",
     impacto_faturamento(1000,"2029-06","LUCRO_PRESUMIDO")["destaque_ibs_cbs"] is None)
try:
    impacto_faturamento(1000,"2027-06",categoria_fiscal="inventada")
    caso("categoria invalida nega", False)
except ValueError:
    caso("categoria invalida nega", True)
caso("2033 ICMS/ISS extintos",
     impacto_faturamento(1000, "2033-01")["fator_icms_iss"] == 0.0)

esp = sanitizar_tributos_espelho({
    "normativa": "transicao", "ibs": "10,50", "cbs": 90,
    "total_antiga": 600, "documento": "123", "negativo": -1, "icms": -5})
caso("espelho whitelist", esp["normativa"] == "transicao"
     and esp["ibs"] == 10.5 and esp["cbs"] == 90.0
     and esp["total_antiga"] == 600.0
     and esp["total_antiga_recolher"] == 600.0
     and "documento" not in esp and "icms" not in esp
     and esp["setor_codigo"] == "SEM_SETOR")
caso("espelho inválido None", sanitizar_tributos_espelho("x") is None)

raiz = pathlib.Path(__file__).resolve().parents[1]
site = (raiz / "static/site.html").read_text(encoding="utf-8", errors="ignore")
caso("site declara não emite nota", "não emite nota fiscal" in site)
caso("site sem preços novos", "R$ 9,90" not in site.split("Planejamento fiscal")[1][:600])
plan = (raiz / "routes/routes_planejamento.py").read_text(encoding="utf-8")
caso("cadastro CNAE/regime/normativa", all(
    c in plan for c in ("cnae_principal", "regime_tributario", "normativa_fiscal")))
ponte = (raiz / "routes/routes_ponte_erp.py").read_text(encoding="utf-8")
caso("espelho tributos sanitizado", "sanitizar_tributos_espelho" in ponte)

print(f"\n{len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
