"""Blueprint EDRAS 360° — Ponte autorizada LcA-ERP → EDRAS 360°.

O consultor (admin) informa o código/id da empresa no LcA-ERP e o
EDRAS busca, servidor a servidor, o resumo autorizado daquela empresa:

    GET {ERP_BASE_URL}/api/ponte-edras/diagnostico?empresa_id=<id>
    Header: X-Ponte-Secret: <PONTE_EDRAS_SECRET>

Contrato do ERP: 503 = ponte não configurada lá, 401 = segredo
inválido, 403 = a empresa ainda não autorizou o EDRAS no painel do
LcA-ERP, 200 = JSON com {empresa, autorizado_em, gerado_em, periodo,
faturamento, resultado, contas, estoque, vendas, clientes} — resumo
financeiro/estoque, sem dados pessoais.

Regras desta rota (GET /api/ponte-erp/diagnostico):
  - Só consultor/admin (admin_required_api) — nunca pública.
  - O segredo vive só em variável de ambiente e nunca vai ao navegador.
  - Sem PONTE_EDRAS_SECRET, a ponte fica desligada com mensagem clara.
  - Retenção: NADA é gravado. O payload do ERP é usado na hora para
    montar o diagnóstico e descartado; nenhum relatório é persistido.
  - Score/achados simples e transparentes, calculados só do resumo
    recebido (margem, contas vencidas, estoque abaixo do mínimo e
    tendência de faturamento). Sem dados, score nulo e achado próprio
    — nunca um número inventado.
"""

import math
import os
import re
from functools import wraps

import requests
from flask import Blueprint, current_app, jsonify, request

ponte_erp_bp = Blueprint("ponte_erp", __name__)

ERP_BASE_URL_PADRAO = "https://assados.onrender.com"
TIMEOUT_SEGUNDOS = 20


def admin_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_fn = current_app.config.get("ADMIN_REQUIRED_API")
        if auth_fn:
            return auth_fn(fn)(*args, **kwargs)
        # Sem o padrão de auth do app, não libera (fail-closed).
        return jsonify({"erro": "Não autenticado", "status": 401}), 401
    return wrapper


def _num(valor):
    """Número tolerante: aceita int/float e string numérica; resto = None."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        numero = float(valor)
        return numero if math.isfinite(numero) else None
    if isinstance(valor, str):
        try:
            numero = float(valor.replace(".", "").replace(",", ".")
                           if valor.count(",") == 1 and valor.count(".") >= 1
                           else valor.replace(",", "."))
        except ValueError:
            return None
        return numero if math.isfinite(numero) else None
    return None


def _buscar(secao, *fragmentos):
    """Primeiro número da seção cuja chave contém todos os fragmentos.

    O resumo do ERP é um contrato de seções (faturamento, resultado,
    contas, estoque...), mas os nomes internos dos campos podem variar;
    buscar por fragmentos (ex.: "vencid"+"valor") mantém o diagnóstico
    funcionando sem forçar um formato que o ERP não prometeu.
    """
    if not isinstance(secao, dict):
        return None
    for chave, valor in secao.items():
        nome = str(chave).lower()
        if all(f in nome for f in fragmentos):
            numero = _num(valor)
            if numero is not None:
                return numero
    return None


def _primeiro(*valores):
    for valor in valores:
        if valor is not None:
            return valor
    return None


def montar_diagnostico(dados):
    """Score e achados transparentes a partir do resumo do ERP.

    Começa em 100 e desconta penalidades documentadas; cada achado
    diz o fato e o desconto. Só entra no cálculo o que veio no resumo:
    seção ausente não penaliza nem premia. Sem nenhum sinal aproveitável,
    score é None (sem dados suficientes), como no diagnóstico principal.
    """
    faturamento = dados.get("faturamento") or {}
    resultado = dados.get("resultado") or {}
    contas = dados.get("contas") or {}
    estoque = dados.get("estoque") or {}

    margem_pct = _primeiro(
        _buscar(resultado, "margem"),
        _buscar(faturamento, "margem"),
    )
    if margem_pct is None:
        receita = _primeiro(_buscar(resultado, "receita"),
                            _buscar(faturamento, "atual"),
                            _buscar(faturamento, "total"))
        lucro = _primeiro(_buscar(resultado, "lucro"),
                          _buscar(resultado, "resultado"))
        if receita is not None and receita > 0 and lucro is not None:
            margem_pct = round(lucro / receita * 100, 1)

    variacao_pct = _primeiro(
        _buscar(faturamento, "variacao"),
        _buscar(faturamento, "tendencia"),
        _buscar(faturamento, "crescimento"),
    )
    if variacao_pct is None:
        atual = _buscar(faturamento, "atual")
        anterior = _buscar(faturamento, "anterior")
        if atual is not None and anterior:
            variacao_pct = round((atual - anterior) / abs(anterior) * 100, 1)

    vencidas_qtd = _primeiro(_buscar(contas, "vencid", "qtd"),
                             _buscar(contas, "vencid", "quantidade"),
                             _buscar(contas, "vencid", "titulos"))
    vencidas_valor = _primeiro(_buscar(contas, "vencid", "valor"),
                               _buscar(contas, "vencid", "total"))
    abaixo_minimo = _primeiro(_buscar(estoque, "abaixo", "minimo"),
                              _buscar(estoque, "minimo", "qtd"),
                              _buscar(estoque, "critico"))

    # Sem atividade nenhuma (empresa vazia: tudo zero/ausente), score é
    # nulo — "nenhuma conta vencida" + "estoque ok" não viram 100
    # inventado para quem não tem dado nenhum.
    vendas = dados.get("vendas") or {}
    atividade = [
        _buscar(resultado, "receita"), _buscar(resultado, "despesa"),
        _buscar(resultado, "resultado"),
        _buscar(faturamento, "atual"), _buscar(faturamento, "anterior"),
        _buscar(faturamento, "total"),
        _buscar(contas, "receber"), _buscar(contas, "pagar"),
        vencidas_valor, _buscar(estoque, "valor"),
        _buscar(vendas, "qtd"), vencidas_qtd,
        _buscar(estoque, "itens"), abaixo_minimo,
    ]
    if not any(v is not None and v != 0 for v in atividade):
        return {
            "score": None,
            "achados": [{"nivel": "observacao", "desconto": 0,
                         "texto": "Sem dados suficientes para o diagnóstico: a empresa ainda não tem vendas, contas ou estoque no período."}],
            "sinais_avaliados": 0,
        }

    achados = []
    penalidade = 0.0
    sinais = 0

    # Resultado negativo sem margem calculável (sem receita ou receita
    # negativa): penaliza igual à margem negativa, sem inventar margem.
    resultado_90d = _buscar(resultado, "resultado")
    if margem_pct is None and resultado_90d is not None and resultado_90d < 0:
        sinais += 1
        penalidade += 30
        valor_txt = f"R$ {abs(resultado_90d):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        achados.append({"nivel": "critico", "desconto": 30,
                        "texto": f"Resultado negativo de {valor_txt} no período, sem faturamento que sustente as despesas."})

    if margem_pct is not None:
        sinais += 1
        if margem_pct < 0:
            penalidade += 30
            achados.append({"nivel": "critico", "desconto": 30,
                            "texto": f"Margem negativa ({margem_pct:.1f}%): a operação está gastando mais do que fatura no período."})
        elif margem_pct < 5:
            penalidade += 15
            achados.append({"nivel": "atencao", "desconto": 15,
                            "texto": f"Margem apertada ({margem_pct:.1f}%): pouco fôlego para imprevistos e investimento."})
        elif margem_pct < 10:
            penalidade += 5
            achados.append({"nivel": "observacao", "desconto": 5,
                            "texto": f"Margem de {margem_pct:.1f}%: saudável, mas com espaço para melhorar preço ou custo."})
        else:
            achados.append({"nivel": "positivo", "desconto": 0,
                            "texto": f"Margem de {margem_pct:.1f}%: operação com boa folga no período."})

    if (vencidas_qtd is not None and vencidas_qtd < 0) or (vencidas_valor is not None and vencidas_valor < 0):
        vencidas_qtd = vencidas_valor = None
    if vencidas_qtd is not None or vencidas_valor is not None:
        sinais += 1
        qtd = int(vencidas_qtd or 0)
        valor = vencidas_valor or 0.0
        if qtd > 0 or valor > 0:
            desconto = 20 if valor >= 10000 or qtd >= 20 else 10
            penalidade += desconto
            detalhe = f"{qtd} título(s)" if qtd else "títulos"
            if valor:
                detalhe += f" somando R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            achados.append({"nivel": "critico" if desconto == 20 else "atencao",
                            "desconto": desconto,
                            "texto": f"Contas vencidas: {detalhe}. Dinheiro parado ou risco de juros e protesto — priorizar cobrança/negociação."})
        else:
            achados.append({"nivel": "positivo", "desconto": 0,
                            "texto": "Nenhuma conta vencida no período: financeiro em dia."})

    if abaixo_minimo is not None and abaixo_minimo >= 0:
        sinais += 1
        itens = int(abaixo_minimo)
        if itens > 0:
            desconto = 15 if itens >= 20 else 8
            penalidade += desconto
            achados.append({"nivel": "atencao", "desconto": desconto,
                            "texto": f"{itens} item(ns) de estoque abaixo do mínimo: risco de ruptura e venda perdida; revisar ponto de reposição."})
        else:
            achados.append({"nivel": "positivo", "desconto": 0,
                            "texto": "Estoque sem itens abaixo do mínimo."})

    if variacao_pct is not None:
        sinais += 1
        if variacao_pct <= -10:
            penalidade += 15
            achados.append({"nivel": "critico", "desconto": 15,
                            "texto": f"Faturamento em queda de {abs(variacao_pct):.1f}% frente ao período anterior: investigar causa (preço, demanda, ruptura)."})
        elif variacao_pct < 0:
            penalidade += 5
            achados.append({"nivel": "observacao", "desconto": 5,
                            "texto": f"Faturamento recuou {abs(variacao_pct):.1f}% frente ao período anterior: acompanhar de perto."})
        elif variacao_pct > 0:
            achados.append({"nivel": "positivo", "desconto": 0,
                            "texto": f"Faturamento cresceu {variacao_pct:.1f}% frente ao período anterior."})

    if sinais == 0:
        return {
            "score": None,
            "achados": [{"nivel": "observacao", "desconto": 0,
                         "texto": "Sem dados suficientes para o diagnóstico: o resumo do ERP veio vazio ou sem os indicadores esperados."}],
            "sinais_avaliados": 0,
        }

    return {
        "score": round(max(0.0, min(100.0, 100.0 - penalidade)), 1),
        "achados": achados,
        "sinais_avaliados": sinais,
    }


@ponte_erp_bp.route("/api/ponte-erp/diagnostico", methods=["GET", "OPTIONS"])
@admin_required_api
def diagnostico_ponte_erp():
    empresa_id = (request.args.get("empresa_id") or "").strip()
    if not re.fullmatch(r"[0-9]+", empresa_id) or int(empresa_id) <= 0:
        return jsonify({
            "erro": "Informe o código (número) da empresa no LcA-ERP.",
            "codigo": "empresa_id_invalido",
        }), 400

    segredo = os.getenv("PONTE_EDRAS_SECRET", "").strip()
    if not segredo:
        return jsonify({
            "erro": "A ponte com o LcA-ERP está desligada: falta configurar "
                    "PONTE_EDRAS_SECRET no EDRAS 360° (mesmo segredo nos dois sistemas).",
            "codigo": "ponte_desligada",
        }), 503

    base = (os.getenv("ERP_BASE_URL") or ERP_BASE_URL_PADRAO).strip().rstrip("/")
    try:
        resp = requests.get(
            f"{base}/api/ponte-edras/diagnostico",
            params={"empresa_id": empresa_id},
            headers={"X-Ponte-Secret": segredo},
            timeout=TIMEOUT_SEGUNDOS,
        )
    except requests.RequestException as e:
        current_app.logger.warning(f"ponte-erp: falha ao falar com o ERP: {e}")
        return jsonify({
            "erro": "Não foi possível falar com o LcA-ERP agora. "
                    "Confira se o ERP está no ar e tente novamente.",
            "codigo": "erp_inacessivel",
        }), 502

    if resp.status_code == 403:
        return jsonify({
            "erro": "Esta empresa ainda não autorizou o EDRAS 360°. "
                    "A empresa precisa autorizar no painel do LcA-ERP "
                    "(autorização registrada e revogável) para o diagnóstico ser gerado.",
            "codigo": "sem_autorizacao",
        }), 403
    if resp.status_code == 401:
        return jsonify({
            "erro": "O LcA-ERP recusou o segredo da ponte. Confira se "
                    "PONTE_EDRAS_SECRET é o mesmo nos dois sistemas.",
            "codigo": "segredo_invalido",
        }), 502
    if resp.status_code == 503:
        return jsonify({
            "erro": "A ponte não está configurada no LcA-ERP "
                    "(falta o segredo do lado do ERP).",
            "codigo": "ponte_nao_configurada_erp",
        }), 503
    if resp.status_code == 404:
        return jsonify({
            "erro": "Empresa não encontrada no LcA-ERP. Confira o código da empresa.",
            "codigo": "empresa_nao_encontrada",
        }), 404
    if resp.status_code != 200:
        current_app.logger.warning(
            f"ponte-erp: ERP respondeu {resp.status_code} para empresa {empresa_id}")
        return jsonify({
            "erro": "O LcA-ERP respondeu com erro ao gerar o resumo. "
                    "Tente novamente mais tarde.",
            "codigo": "erro_erp",
        }), 502

    try:
        dados = resp.json()
    except ValueError:
        return jsonify({
            "erro": "O LcA-ERP devolveu uma resposta que não é um resumo válido.",
            "codigo": "resposta_invalida",
        }), 502
    if not isinstance(dados, dict):
        return jsonify({
            "erro": "O LcA-ERP devolveu uma resposta que não é um resumo válido.",
            "codigo": "resposta_invalida",
        }), 502

    diagnostico = montar_diagnostico(dados)
    # Nada é gravado: o resumo é devolvido ao consultor e descartado.
    return jsonify({
        "ok": True,
        "empresa": dados.get("empresa") or {"id": int(empresa_id)},
        "autorizado_em": dados.get("autorizado_em"),
        "gerado_em": dados.get("gerado_em"),
        "periodo": dados.get("periodo"),
        "indicadores": {
            "faturamento": dados.get("faturamento"),
            "resultado": dados.get("resultado"),
            "contas": dados.get("contas"),
            "estoque": dados.get("estoque"),
            "vendas": dados.get("vendas"),
            "clientes": dados.get("clientes"),
        },
        "score": diagnostico["score"],
        "achados": diagnostico["achados"],
        "sinais_avaliados": diagnostico["sinais_avaliados"],
    }), 200
