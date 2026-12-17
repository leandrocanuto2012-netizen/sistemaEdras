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
import re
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
    # 2029+: CBS/IBS de referência parametrizados (confirmar contador).
    return {"cbs_pct": 10.4, "ibs_uf_pct": None, "ibs_mun_pct": None,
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
                        opcao_regime_regular=False, hoje=None):
    """Impacto estimado da transição sobre o faturamento do período.

    Não é apuração: é leitura para score/saúde. 2026 destaca sem
    recolher; Simples/MEI sem opção pelo regime regular não ganha
    recolhimento adicional inventado (IBS/CBS dentro do DAS, destaque
    informativo). Período anterior fica na normativa antiga.
    """
    receita = max(0.0, float(receita or 0))
    ano = ano_da_competencia(competencia, hoje=hoje)
    normativa = normativa_da_competencia(competencia, chave, hoje=hoje)
    regime = normalizar_regime(regime)
    par = parametros_ano(ano)
    destaque = recolhimento = 0.0
    observacoes = []
    if normativa == "transicao":
        pct = (par.get("cbs_destaque_pct", 0) + par.get("ibs_uf_destaque_pct", 0)
               + par.get("ibs_mun_destaque_pct", 0))
        destaque = round(receita * pct / 100.0, 2)
        observacoes.append(
            "2026 é ano de teste: CBS 0,9% + IBS 0,1% destacados, "
            "sem recolhimento para quem cumpre as obrigações acessórias.")
    elif normativa == "nova":
        cbs = par.get("cbs_pct") or 0
        ibs = (par.get("ibs_uf_pct") or 0) + (par.get("ibs_mun_pct") or 0)
        destaque = round(receita * (cbs + ibs) / 100.0, 2)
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
    antiga = None
    if aliquota_antiga_pct is not None:
        antiga = round(receita * float(aliquota_antiga_pct) / 100.0, 2)
    return {
        "competencia_ano": ano,
        "normativa": normativa,
        "chave": normalizar_normativa(chave),
        "regime": regime,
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


_CAMPOS_TRIBUTOS_ESPELHO = (
    "normativa", "competencia", "cnae", "regime",
    "icms", "iss", "pis", "cofins", "ibs", "cbs",
    "ibs_uf", "ibs_mun", "destaque_ibs_cbs", "total_antiga", "total_nova",
)


def sanitizar_tributos_espelho(bruto):
    """Tributos antiga×nova vindos do ERP: só whitelist, nada gravado.

    Número inválido/negativo vira None (nunca inventado); texto curto;
    campo fora do contrato é descartado (minimização do espelho).
    """
    if not isinstance(bruto, dict):
        return None
    saida = {}
    for campo in _CAMPOS_TRIBUTOS_ESPELHO:
        if campo not in bruto:
            continue
        valor = bruto.get(campo)
        if campo in ("normativa", "competencia", "cnae", "regime"):
            if isinstance(valor, str) and valor.strip():
                saida[campo] = valor.strip()[:40]
            continue
        if isinstance(valor, bool) or valor is None:
            continue
        try:
            numero = float(str(valor).replace(",", "."))
        except (TypeError, ValueError):
            continue
        if numero >= 0:
            saida[campo] = round(numero, 2)
    return saida or None
