"""Reforma Tributária IBS/CBS no EDRAS 360 — leitura, não emissão.

O EDRAS não emite nota fiscal: ele acompanha a transição para o
diagnóstico/score/carteira não ficarem presos nos tributos antigos.
Mesma regra do LcA-ERP: normativa antiga ativa para período anterior,
transição em 2026 (destaque CBS 0,9% + IBS 0,1%, sem recolhimento),
nova de 2027 em diante (CBS cobrada, PIS/COFINS extintos, IBS
0,05% UF + 0,05% município; ICMS/ISS caindo em décimos 2029-2032 e
extintos em 2033). Alíquota de referência 2027+ é parametrizada e
marcada "confirmar com contador" — nunca inventada como oficial.
Nada aqui recalcula período anterior com regra nova.
"""
import math
import re
import unicodedata
from datetime import date

REGIMES_TRIBUTARIOS = (
    "NAO_INFORMADO", "MEI", "SIMPLES_NACIONAL", "LUCRO_PRESUMIDO",
    "LUCRO_REAL",
)
# Chave por empresa/cliente, igual ao ERP.
NORMATIVAS_FISCAIS = ("AUTOMATICA", "ANTIGA", "TRANSICAO", "NOVA")

# Parâmetros versionados por ano (LC 214/2025; auditoria 17/12/2026).
PARAMETROS = {
    2026: {"cbs_destaque_pct": 0.9, "ibs_uf_destaque_pct": 0.1,
           "ibs_mun_destaque_pct": 0.0, "recolhe_ibs_cbs": False,
           "pis_cofins_vigentes": True, "fator_icms_iss": 1.0},
    2027: {"cbs_pct": 10.4, "ibs_uf_pct": 0.05, "ibs_mun_pct": 0.05,
           "recolhe_ibs_cbs": True, "pis_cofins_vigentes": False,
           "fator_icms_iss": 1.0, "parametrizado": True},
    2028: {"cbs_pct": 10.4, "ibs_uf_pct": 0.05, "ibs_mun_pct": 0.05,
           "recolhe_ibs_cbs": True, "pis_cofins_vigentes": False,
           "fator_icms_iss": 1.0, "parametrizado": True},
}


# Categorias/reduções LC 214/2025 — mesma tabela do LcA-ERP
# (fiscal-reforma.js). None = regime específico sem redução
# parametrizada: padrão de transição + confirmar com contador.
FONTE_LC214 = "https://planalto.gov.br/ccivil_03/leis/lcp/lcp214compilado.htm"
CATEGORIAS_FISCAIS = {
    "padrao": {"reducao": 0, "base_legal": "LC 214/2025 regra geral"},
    "cesta_basica": {"reducao": 100, "base_legal": "LC 214/2025 art. 125 e Anexo I"},
    "saude": {"reducao": 60, "base_legal": "LC 214/2025 art. 130 e Anexo III"},
    "medicamentos": {"reducao": 60, "base_legal": "LC 214/2025 art. 133"},
    "medicamentos_zero": {"reducao": 100, "base_legal": "LC 214/2025 arts. 144/146"},
    "educacao": {"reducao": 60, "base_legal": "LC 214/2025 art. 129 e Anexo II"},
    "transporte_coletivo": {"reducao": 100, "base_legal": "LC 214/2025 art. 157 (isento)"},
    "agro": {"reducao": 60, "base_legal": "LC 214/2025 regimes diferenciados"},
    "alimentos": {"reducao": 60, "base_legal": "LC 214/2025 art. 135 e Anexo VII"},
    "higiene_baixa_renda": {"reducao": 60, "base_legal": "LC 214/2025 regimes diferenciados"},
    "profissional_liberal": {"reducao": 30, "base_legal": "LC 214/2025 art. 127"},
    "imoveis": {"reducao": None, "base_legal": "LC 214/2025 arts. 251-270"},
    "imoveis_operacao": {"reducao": 50, "base_legal": "LC 214/2025 art. 261"},
    "imoveis_locacao": {"reducao": 70, "base_legal": "LC 214/2025 art. 261"},
    "financeiro": {"reducao": None, "base_legal": "LC 214/2025 regime específico"},
    "religioso_sem_fins": {"reducao": None, "base_legal": "Imunidade/enquadramento próprio"},
    "simples": {"reducao": None, "base_legal": "LC 214/2025 + NT Simples"},
}


def _fator_icms_iss(ano):
    if ano <= 2028:
        return 1.0
    if ano >= 2033:
        return 0.0
    return round(1.0 - (ano - 2028) / 10.0, 1)  # 2029:0,9 ... 2032:0,6


def parametros_ano(ano):
    ano = int(ano)
    if ano in PARAMETROS:
        return dict(PARAMETROS[ano])
    if ano < 2026:
        return {"recolhe_ibs_cbs": False, "pis_cofins_vigentes": True,
                "fator_icms_iss": 1.0}
    # 2029+: referência IBS/CBS não parametrizada (confirmar contador);
    # destaque fica None, nunca parcial/inventado.
    return {"cbs_pct": None, "ibs_uf_pct": None, "ibs_mun_pct": None,
            "recolhe_ibs_cbs": True, "pis_cofins_vigentes": False,
            "fator_icms_iss": _fator_icms_iss(ano), "parametrizado": True}


def normalizar_cnae(valor):
    """CNAE com máscara 0000-0/00; vazio -> None; inválido -> ValueError."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    digitos = re.sub(r"\D", "", str(valor))
    if len(digitos) != 7:
        raise ValueError("CNAE deve ter 7 dígitos (ex.: 5611-2/01).")
    return f"{digitos[:4]}-{digitos[4]}/{digitos[5:]}"


def normalizar_cnaes_secundarios(valor):
    """Lista ou texto separado por vírgula/ponto-e-vírgula -> texto mascarado."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    itens = valor if isinstance(valor, (list, tuple)) else re.split(r"[;,]", str(valor))
    saida = []
    for item in itens:
        cnae = normalizar_cnae(item)
        if cnae and cnae not in saida:
            saida.append(cnae)
    return ", ".join(saida) or None


def normalizar_regime(valor):
    regime = str(valor or "NAO_INFORMADO").strip().upper().replace(" ", "_")
    aliases = {"SIMPLES": "SIMPLES_NACIONAL", "PRESUMIDO": "LUCRO_PRESUMIDO",
               "REAL": "LUCRO_REAL", "": "NAO_INFORMADO"}
    regime = aliases.get(regime, regime)
    if regime not in REGIMES_TRIBUTARIOS:
        raise ValueError("Regime tributário inválido.")
    return regime


def normalizar_normativa(valor):
    normativa = str(valor or "AUTOMATICA").strip().upper()
    normativa = (normativa.replace("Ç", "C").replace("Ã", "A")
                 .replace(" ", "_"))
    if normativa not in NORMATIVAS_FISCAIS:
        raise ValueError("Normativa fiscal inválida (automática, antiga, "
                         "transição ou nova).")
    return normativa


def ano_da_competencia(competencia=None, hoje=None):
    """Competência 'YYYY-MM', 'YYYY-MM-DD', ano ou None (hoje)."""
    if competencia is None or (isinstance(competencia, str)
                                and not competencia.strip()):
        return (hoje or date.today()).year
    if isinstance(competencia, int):
        return competencia
    m = re.match(r"^(\d{4})", str(competencia).strip())
    if not m:
        raise ValueError("Competência inválida (use AAAA-MM).")
    return int(m.group(1))


def normativa_da_competencia(competencia=None, chave="AUTOMATICA", hoje=None):
    """Normativa efetiva: chave manual vence; automática segue a data."""
    chave = normalizar_normativa(chave)
    if chave != "AUTOMATICA":
        return chave.lower()
    ano = ano_da_competencia(competencia, hoje=hoje)
    if ano < 2026:
        return "antiga"
    if ano == 2026:
        return "transicao"
    return "nova"


def impacto_faturamento(receita, competencia=None, regime="NAO_INFORMADO",
                        chave="AUTOMATICA", aliquota_antiga_pct=None,
                        opcao_regime_regular=False, hoje=None, categoria_fiscal=None):
    """Impacto estimado da transição sobre o faturamento do período.

    Não é apuração: é leitura para score/saúde. 2026 destaca sem
    recolher; Simples/MEI sem opção pelo regime regular não ganha
    recolhimento adicional inventado (IBS/CBS dentro do DAS, destaque
    informativo). Período anterior fica na normativa antiga.
    """
    receita = max(0.0, float(receita or 0))
    categoria = str(categoria_fiscal or "padrao").strip().lower()
    if categoria not in CATEGORIAS_FISCAIS:
        raise ValueError("Categoria fiscal inválida.")
    reducao = CATEGORIAS_FISCAIS[categoria]["reducao"]
    fator_reducao = 1.0 if reducao is None else max(0.0, 1 - reducao / 100.0)
    ano = ano_da_competencia(competencia, hoje=hoje)
    normativa = normativa_da_competencia(competencia, chave, hoje=hoje)
    regime = normalizar_regime(regime)
    par = parametros_ano(ano)
    destaque = recolhimento = 0.0
    observacoes = []
    if normativa == "transicao":
        pct = (par.get("cbs_destaque_pct", 0) + par.get("ibs_uf_destaque_pct", 0)
               + par.get("ibs_mun_destaque_pct", 0))
        destaque = round(receita * pct * fator_reducao / 100.0, 2)
        observacoes.append(
            "2026 é ano de teste: CBS 0,9% + IBS 0,1% destacados, "
            "sem recolhimento para quem cumpre as obrigações acessórias.")
    elif normativa == "nova":
        if par.get("cbs_pct") is None or par.get("ibs_uf_pct") is None or par.get("ibs_mun_pct") is None:
            destaque = None
            observacoes.append(
                "Alíquota de referência IBS/CBS deste ano não "
                "parametrizada — confirmar com o contador; nenhum "
                "destaque parcial foi inventado.")
        else:
            destaque = round(receita * (par["cbs_pct"] + par["ibs_uf_pct"]
                                        + par["ibs_mun_pct"])
                             * fator_reducao / 100.0, 2)
        if regime in ("MEI", "SIMPLES_NACIONAL") and not opcao_regime_regular:
            observacoes.append(
                "Simples/MEI sem opção pelo regime regular: IBS/CBS "
                "dentro do DAS, sem recolhimento adicional estimado aqui.")
        else:
            recolhimento = destaque
        observacoes.append(
            "CBS cobrada e PIS/COFINS extintos; alíquota de referência "
            "parametrizada — confirmar com o contador.")
        if par.get("fator_icms_iss", 1.0) < 1.0:
            observacoes.append(
                f"ICMS/ISS em transição: fator {par['fator_icms_iss']:.1f} "
                "da alíquota atual neste ano.")
    else:
        observacoes.append(
            "Normativa antiga ativa: ICMS/ISS/PIS/COFINS do período, "
            "sem recálculo com regra nova.")
    if normativa == "nova" and destaque is None and not (
            regime in ("MEI", "SIMPLES_NACIONAL") and not opcao_regime_regular):
        recolhimento = None
    if categoria != "padrao":
        observacoes.append(
            "Categoria " + categoria + " (" +
            CATEGORIAS_FISCAIS[categoria]["base_legal"] +
            ") — enquadramento por item/operação, confirmar com o contador."
            + (" Sem redução parametrizada: padrão de transição."
               if reducao is None else ""))
    antiga = None
    if aliquota_antiga_pct is not None:
        antiga = round(receita * float(aliquota_antiga_pct) / 100.0, 2)
    return {
        "competencia_ano": ano,
        "normativa": normativa,
        "chave": normalizar_normativa(chave),
        "regime": regime,
        "categoria_fiscal": categoria,
        "reducao_percentual": reducao,
        "base_legal": CATEGORIAS_FISCAIS[categoria]["base_legal"],
        "fonte": FONTE_LC214,
        "receita": round(receita, 2),
        "destaque_ibs_cbs": destaque,
        "recolhimento_ibs_cbs_estimado": recolhimento,
        "carga_antiga_estimada": antiga,
        "pis_cofins_vigentes": bool(par.get("pis_cofins_vigentes", True))
        and normativa != "nova",
        "fator_icms_iss": par.get("fator_icms_iss", 1.0),
        "parametrizado_confirmar_contador": bool(par.get("parametrizado")),
        "observacoes": observacoes,
        "aviso": "Leitura gerencial da transição — o EDRAS não emite "
                 "nota nem apura tributo; validar com o contador.",
    }


# ============================================================================
# SEGMENTOS DO ERP (18) -> SETORES DE BENCHMARK DO EDRAS (20)
# Tabela registrada em docs/reforma-tributaria/espelho-tributos-segmentos.md.
# Sem equivalente fiel = SEM_SETOR (neutro, benchmark ausente, aviso honesto).
# Empresa sem segmento NUNCA cai em ALIM_ASSADOS (açougue): só o segmento
# "acougue" do ERP mapeia para lá.
# ============================================================================
SETOR_NEUTRO = "SEM_SETOR"
AVISO_SEM_SETOR = ("Sem setor definido: benchmark setorial ausente — "
                   "nenhum setor foi presumido.")
SETORES_BENCHMARK = (
    "ALIM_ASSADOS", "ALIM_PANIF", "ALIM_REST", "VAR_MERC", "VAR_FARM",
    "VAR_MODA", "VAR_MATCONST", "VAR_PET", "VAR_AUTO", "ECOM_COSM",
    "SERV_SAUDE", "SERV_FIN", "SERV_TI", "SERV_LOG", "SERV_MANUT",
    "SERV_EDUC", "IND_ALIM", "IND_METAL", "ATAC_DIST", "AGR_INSM",
)
SEGMENTOS_ERP = (
    "acougue", "mercearia", "padaria", "restaurante", "vestuario",
    "autopecas", "farmacia", "papelaria", "eletronicos", "moveis",
    "pizzaria", "hospital", "seguranca_corporativa", "igrejas",
    "condominios", "imobiliaria", "geral", "logistica_armazens",
)
# slug ERP -> (setor_codigo EDRAS, qualidade: exato|aproximado|sem_equivalente)
MAPA_SEGMENTO_ERP_PARA_SETOR = {
    "acougue": ("ALIM_ASSADOS", "exato"),
    "mercearia": ("VAR_MERC", "exato"),
    "padaria": ("ALIM_PANIF", "exato"),
    "restaurante": ("ALIM_REST", "exato"),
    "vestuario": ("VAR_MODA", "exato"),
    "autopecas": ("VAR_AUTO", "exato"),
    "farmacia": ("VAR_FARM", "exato"),
    "papelaria": (SETOR_NEUTRO, "sem_equivalente"),
    "eletronicos": (SETOR_NEUTRO, "sem_equivalente"),
    "moveis": ("IND_METAL", "aproximado"),
    "pizzaria": ("ALIM_REST", "aproximado"),
    "hospital": ("SERV_SAUDE", "aproximado"),
    "seguranca_corporativa": (SETOR_NEUTRO, "sem_equivalente"),
    "igrejas": (SETOR_NEUTRO, "sem_equivalente"),
    "condominios": (SETOR_NEUTRO, "sem_equivalente"),
    "imobiliaria": (SETOR_NEUTRO, "sem_equivalente"),
    "geral": (SETOR_NEUTRO, "sem_equivalente"),
    "logistica_armazens": ("SERV_LOG", "exato"),
    "mercado": ("VAR_MERC", "exato"),  # slug legado -> mercearia
}
_ALIASES_SEGMENTO = {"mercado": "mercearia"}


def normalizar_segmento_erp(valor):
    """Slug do segmento ERP normalizado (sem acento/caixa); vazio -> None."""
    if not isinstance(valor, str) or not valor.strip():
        return None
    texto = unicodedata.normalize("NFKD", valor.strip().lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[\s\-]+", "_", texto)
    texto = re.sub(r"[^a-z0-9_]", "", texto).strip("_")[:60]
    if not texto:
        return None
    return _ALIASES_SEGMENTO.get(texto, texto)


def resolver_setor(segmento_ou_setor):
    """Segmento ERP (slug) ou setor_codigo EDRAS -> setor de benchmark.

    Retorna dict com setor_codigo sempre preenchido: mapeado, o próprio
    setor EDRAS válido, ou SEM_SETOR neutro (sem segmento, desconhecido
    ou sem equivalente) com aviso honesto. Nunca presume açougue.
    """
    bruto = segmento_ou_setor.strip() if isinstance(segmento_ou_setor, str) else None
    if bruto and bruto.upper() in SETORES_BENCHMARK:
        return {"segmento_erp": None, "setor_codigo": bruto.upper(),
                "setor_definido": True, "benchmark_disponivel": True,
                "qualidade": "setor_edras", "aviso": None}
    if bruto and bruto.upper() == SETOR_NEUTRO:
        return {"segmento_erp": None, "setor_codigo": SETOR_NEUTRO,
                "setor_definido": False, "benchmark_disponivel": False,
                "qualidade": "sem_setor", "aviso": AVISO_SEM_SETOR}
    segmento = normalizar_segmento_erp(segmento_ou_setor)
    if segmento is None:
        return {"segmento_erp": None, "setor_codigo": SETOR_NEUTRO,
                "setor_definido": False, "benchmark_disponivel": False,
                "qualidade": "sem_segmento", "aviso": AVISO_SEM_SETOR}
    mapa = MAPA_SEGMENTO_ERP_PARA_SETOR.get(segmento)
    if mapa is None:
        return {"segmento_erp": segmento, "setor_codigo": SETOR_NEUTRO,
                "setor_definido": False, "benchmark_disponivel": False,
                "qualidade": "desconhecido",
                "aviso": f"Segmento '{segmento}' sem equivalência conhecida "
                         "no EDRAS: benchmark setorial ausente — nenhum "
                         "setor foi presumido."}
    setor, qualidade = mapa
    if setor == SETOR_NEUTRO:
        return {"segmento_erp": segmento, "setor_codigo": SETOR_NEUTRO,
                "setor_definido": False, "benchmark_disponivel": False,
                "qualidade": qualidade,
                "aviso": f"Segmento '{segmento}' sem setor de benchmark "
                         "equivalente no EDRAS: benchmark ausente — "
                         "nenhum setor foi presumido."}
    aviso = (f"Segmento '{segmento}' aproximado ao setor {setor} "
             "para benchmark.") if qualidade == "aproximado" else None
    return {"segmento_erp": segmento, "setor_codigo": setor,
            "setor_definido": True, "benchmark_disponivel": True,
            "qualidade": qualidade, "aviso": aviso}


def setor_codigo_do_segmento(segmento_ou_setor):
    """Só o código para gravar em empresas.setor_codigo (mapeado/neutro)."""
    return resolver_setor(segmento_ou_setor)["setor_codigo"]


_CAMPOS_TEXTO_ESPELHO = {
    "normativa": 40, "competencia": 40, "cnae": 40, "regime": 40,
    "aviso_contador": 300,
}
_CAMPOS_NUMERO_ESPELHO = (
    "total_antiga_recolher", "total_nova_recolher", "total_nova_destaque",
    "total_antiga", "total_nova",
    "icms", "iss", "pis", "cofins", "ibs", "cbs",
    "ibs_uf", "ibs_mun", "destaque_ibs_cbs",
    "icms_residual", "iss_residual",
)


def _numero_espelho(valor):
    """Número válido >= 0 ou None (ausente/inválido). 0 real é mantido:
    ausente nunca vira 0 inventado. Aceita '1.234,56' e '10,50'."""
    if isinstance(valor, bool) or valor is None:
        return None
    if isinstance(valor, str):
        texto = valor.strip().replace("R$", "").strip()
        if not texto:
            return None
        if "," in texto and "." in texto:
            texto = texto.replace(".", "").replace(",", ".")
        elif "," in texto:
            texto = texto.replace(",", ".")
        valor = texto
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numero) or numero < 0:
        return None
    return round(numero, 2)


def _primeiro_numero(*valores):
    for valor in valores:
        numero = _numero_espelho(valor)
        if numero is not None:
            return numero
    return None


def _detalhe_antiga(bruto):
    if not isinstance(bruto, dict):
        return {}
    breakdown = bruto.get("breakdown") if isinstance(
        bruto.get("breakdown"), dict) else {}
    detalhe = {}
    total = _primeiro_numero(
        bruto.get("total_recolher"), bruto.get("total_antiga_recolher"),
        bruto.get("total_antiga"), bruto.get("total"),
        bruto.get("valor_imposto"), bruto.get("imposto_estimado_saidas"),
        bruto.get("valor_recolher"))
    if total is not None:
        detalhe["total_recolher"] = total
    for campo in ("icms", "iss", "pis", "cofins"):
        numero = _primeiro_numero(bruto.get(campo), breakdown.get(campo))
        if numero is not None:
            detalhe[campo] = numero
    return detalhe


def _detalhe_nova(bruto):
    if not isinstance(bruto, dict):
        return {}
    valores = bruto.get("valores") if isinstance(
        bruto.get("valores"), dict) else {}
    detalhe = {}
    recolher = _primeiro_numero(
        bruto.get("total_recolher"), bruto.get("total_nova_recolher"),
        bruto.get("total_nova"), bruto.get("valor_recolher"),
        bruto.get("a_recolher"), valores.get("total_recolher"))
    if recolher is not None:
        detalhe["total_recolher"] = recolher
    destaque = _primeiro_numero(
        bruto.get("total_destaque"), bruto.get("total_nova_destaque"),
        bruto.get("destaque_total"), bruto.get("destaque"),
        bruto.get("destaque_ibs_cbs"), valores.get("destaque_total"),
        valores.get("total_destaque"), valores.get("destaque"))
    if destaque is not None:
        detalhe["total_destaque"] = destaque
    for campo in ("ibs", "cbs", "ibs_uf", "ibs_mun",
                  "icms_residual", "iss_residual", "icms", "iss"):
        numero = _primeiro_numero(bruto.get(campo), valores.get(campo))
        if numero is not None:
            detalhe[campo] = numero
    return detalhe


def sanitizar_tributos_espelho(bruto):
    """Tributos antiga×nova vindos do ERP: só whitelist, nada gravado.

    Aceita o bloco plano do contrato (total_antiga_recolher,
    total_nova_recolher, total_nova_destaque, aliases total_antiga/
    total_nova = recolher, icms/iss/pis/cofins/ibs/cbs, residuais,
    normativa/competencia/regime/segmento/segmento_publicado/cnae/
    aviso_contador) E o detalhe aninhado antiga/nova, achatado para os
    mesmos campos planos (plano explícito vence; aninhado preenche o
    que falta) e preservado sanitizado em antiga/nova. Número
    inválido/vazio/negativo fica ausente (nunca 0 inventado; 0 real é
    mantido). Segmento vira setor_codigo mapeado; sem segmento ou sem
    equivalente = SEM_SETOR neutro + aviso_setor, nunca açougue.
    Bloco vazio/sem nenhum campo do contrato -> None.
    """
    if not isinstance(bruto, dict) or not bruto:
        return None
    saida = {}
    for campo, limite in _CAMPOS_TEXTO_ESPELHO.items():
        valor = bruto.get(campo)
        if isinstance(valor, str) and valor.strip():
            saida[campo] = valor.strip()[:limite]
    if isinstance(bruto.get("segmento_publicado"), bool):
        saida["segmento_publicado"] = bruto["segmento_publicado"]
    for campo in _CAMPOS_NUMERO_ESPELHO:
        numero = _numero_espelho(bruto.get(campo))
        if numero is not None:
            saida[campo] = numero
    antiga = _detalhe_antiga(bruto.get("antiga"))
    nova = _detalhe_nova(bruto.get("nova"))
    # Achata o aninhado sem sobrescrever o plano explícito.
    if "total_antiga_recolher" not in saida and "total_recolher" in antiga:
        saida["total_antiga_recolher"] = antiga["total_recolher"]
    if "total_nova_recolher" not in saida and "total_recolher" in nova:
        saida["total_nova_recolher"] = nova["total_recolher"]
    if "total_nova_destaque" not in saida and "total_destaque" in nova:
        saida["total_nova_destaque"] = nova["total_destaque"]
    for campo in ("icms", "iss", "pis", "cofins"):
        if campo not in saida and campo in antiga:
            saida[campo] = antiga[campo]
    for campo in ("ibs", "cbs", "ibs_uf", "ibs_mun",
                  "icms_residual", "iss_residual"):
        if campo not in saida and campo in nova:
            saida[campo] = nova[campo]
    # Aliases do contrato: total_antiga/total_nova = a recolher.
    if "total_antiga_recolher" not in saida and "total_antiga" in saida:
        saida["total_antiga_recolher"] = saida["total_antiga"]
    if "total_antiga" not in saida and "total_antiga_recolher" in saida:
        saida["total_antiga"] = saida["total_antiga_recolher"]
    if "total_nova_recolher" not in saida and "total_nova" in saida:
        saida["total_nova_recolher"] = saida["total_nova"]
    if "total_nova" not in saida and "total_nova_recolher" in saida:
        saida["total_nova"] = saida["total_nova_recolher"]
    if "total_nova_destaque" not in saida and "destaque_ibs_cbs" in saida:
        saida["total_nova_destaque"] = saida["destaque_ibs_cbs"]
    if "destaque_ibs_cbs" not in saida and "total_nova_destaque" in saida:
        saida["destaque_ibs_cbs"] = saida["total_nova_destaque"]
    if antiga:
        saida["antiga"] = antiga
    if nova:
        saida["nova"] = nova
    if not saida and "segmento" not in bruto:
        return None
    # Segmento (slug ERP ou null) -> setor_codigo mapeado/neutro.
    resolvido = resolver_setor(bruto.get("segmento"))
    if resolvido["segmento_erp"] is not None:
        saida["segmento"] = resolvido["segmento_erp"]
    saida["setor_codigo"] = resolvido["setor_codigo"]
    saida["setor_definido"] = resolvido["setor_definido"]
    saida["benchmark_disponivel"] = resolvido["benchmark_disponivel"]
    if resolvido["aviso"]:
        saida["aviso_setor"] = resolvido["aviso"]
    return saida or None


def tributos_tem_valor(tributos):
    """True só com número real no espelho (0 informado conta)."""
    if not isinstance(tributos, dict):
        return False
    return any(isinstance(tributos.get(campo), (int, float))
               and not isinstance(tributos.get(campo), bool)
               for campo in _CAMPOS_NUMERO_ESPELHO)
