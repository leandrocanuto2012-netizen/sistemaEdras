"""Pix Automático (Pix recorrente) — ponto de integração com o PSP.

Modelo comercial (decisão LEANDRO1, 2026-12-10): 6 meses grátis; depois
R$ 9,90/mês por empresa, cobrado via Pix Automático.

Como funciona HOJE (sem credencial de PSP configurada):
- o cadastro / contrato registra a AUTORIZAÇÃO do cliente (CPF +
  consentimento com data/hora) na tabela ``pix_automatico_autorizacoes``
  (migração ``sql/04-plano-assinatura-pix.sql``);
- a assinatura nasce em TRIAL por 180 dias com
  ``pix_automatico_status = "AGUARDANDO_PSP"`` — nenhuma cobrança é
  tentada;
- nada neste módulo finge integração ao vivo.

Para ATIVAR a cobrança automática, configurar no Render:
- ``PIX_AUTOMATICO_PROVIDER=mercadopago``
- ``MP_ACCESS_TOKEN=<token do Mercado Pago>``
- ``MP_WEBHOOK_SECRET=<segredo do webhook do Mercado Pago>``

Com o PSP configurado, ``criar_preapproval_mp`` cria a assinatura
recorrente no Mercado Pago e devolve o ``init_point``: o pagador conclui
a autorização (escolhendo o Pix) na página do Mercado Pago, e o Mercado
Pago avisa o webhook (``/api/saas/mercadopago/webhook``) quando a
autorização é aprovada. O valor da primeira cobrança é R$ 9,90 e o
início é o fim do trial (6 meses).

Compra Antecipada (plano ANTECIPADO): pagamento ÚNICO de R$ 30,00 via
Pix, criado por ``criar_pagamento_pix_unico`` — devolve o QR Code
copia-e-cola e a imagem do QR Code para o cliente pagar. A confirmação
chega pelo webhook (tipo ``payment``), que resolve o pagamento com
``buscar_pagamento_mp`` e ativa 12 meses isentos.
"""
import hashlib
import hmac
import os
from datetime import datetime, timezone

import requests

VALOR_MENSAL = 9.90
MP_API_BASE = "https://api.mercadopago.com"


def provedor_configurado():
    """True somente quando há PSP e credencial para cobrar de verdade."""
    provedor = (os.getenv("PIX_AUTOMATICO_PROVIDER") or "").strip().lower()
    if provedor != "mercadopago":
        return False
    return bool((os.getenv("MP_ACCESS_TOKEN") or "").strip())


def _tabela_autorizacoes_existe(cur):
    cur.execute(
        "SELECT to_regclass('public.pix_automatico_autorizacoes') AS reg"
    )
    return bool(cur.fetchone()["reg"])


def registrar_autorizacao(cur, empresa_id, usuario_id, cpf, origem):
    """Grava o consentimento do cliente para o Pix Automático.

    Retorna {"registrada": bool, "autorizacao_id": str|None,
    "psp_status": "AGUARDANDO_PSP"|"AGUARDANDO_APROVACAO"|"SEM_TABELA"}.
    Nunca levanta exceção por falta da migração sql/04: sem a tabela, a
    autorização fica registrada apenas no cadastro/contrato (o chamador
    guarda o consentimento nos dados do lead) e o status volta
    "SEM_TABELA".
    """
    psp = "mercadopago" if provedor_configurado() else "NENHUM"
    if not _tabela_autorizacoes_existe(cur):
        return {
            "registrada": False,
            "autorizacao_id": None,
            "psp": psp,
            "psp_status": "SEM_TABELA",
        }
    cur.execute(
        """
        INSERT INTO public.pix_automatico_autorizacoes
            (empresa_id, usuario_id, cpf, status, psp, origem)
        VALUES (%s, %s, %s, 'REGISTRADA', %s, %s)
        RETURNING id::text AS id
        """,
        (str(empresa_id), str(usuario_id) if usuario_id else None,
         (cpf or "")[:20], psp, (origem or "")[:40]),
    )
    row = cur.fetchone()
    return {
        "registrada": True,
        "autorizacao_id": row["id"] if row else None,
        "psp": psp,
        "psp_status": (
            "AGUARDANDO_APROVACAO" if provedor_configurado()
            else "AGUARDANDO_PSP"
        ),
    }


def criar_preapproval_mp(empresa_id, payer_email, trial_fim=None):
    """Cria a assinatura recorrente no Mercado Pago.

    Levanta RuntimeError quando o PSP não está configurado — o chamador
    deve tratar como "Pix Automático pendente de configuração" e manter a
    assinatura em TRIAL, sem fingir cobrança ativa.

    Retorna {"init_point": str, "preapproval_id": str}.
    O pagador conclui a autorização no init_point (escolhendo o Pix); o
    Mercado Pago notifica o webhook com o status da preapproval.
    """
    token = (os.getenv("MP_ACCESS_TOKEN") or "").strip()
    if (os.getenv("PIX_AUTOMATICO_PROVIDER") or "").strip().lower() != "mercadopago":
        raise RuntimeError(
            "Pix Automático não configurado: defina "
            "PIX_AUTOMATICO_PROVIDER=mercadopago no Render."
        )
    if not token:
        raise RuntimeError(
            "Pix Automático não configurado: MP_ACCESS_TOKEN ausente no Render."
        )

    auto_recurring = {
        "frequency": 1,
        "frequency_type": "months",
        "transaction_amount": VALOR_MENSAL,
        "currency_id": "BRL",
    }
    if trial_fim is not None:
        fim = trial_fim
        if fim.tzinfo is None:
            fim = fim.replace(tzinfo=timezone.utc)
        auto_recurring["start_date"] = fim.astimezone(timezone.utc).isoformat()

    base_url = (os.getenv("APP_BASE_URL") or "").strip().rstrip("/")
    payload = {
        "reason": "Assinatura EDRAS 360° — R$ 9,90/mês por empresa",
        "auto_recurring": auto_recurring,
        "payer_email": payer_email,
        "external_reference": str(empresa_id),
        "status": "pending",
    }
    if base_url:
        payload["back_url"] = base_url + "/entrar?assinatura=ok"

    resp = requests.post(
        MP_API_BASE + "/preapproval",
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=30,
    )
    if resp.status_code not in (200, 201):
        raise RuntimeError(
            "Mercado Pago recusou a criação da assinatura recorrente "
            f"(HTTP {resp.status_code})."
        )
    data = resp.json()
    return {
        "init_point": data.get("init_point") or "",
        "preapproval_id": str(data.get("id") or ""),
    }


def verificar_assinatura_webhook_mp(request):
    """Valida a assinatura HMAC do webhook do Mercado Pago.

    O Mercado Pago envia ``x-signature: ts=<ts>,v1=<hmac>`` e
    ``x-request-id``; o manifesto assinado é
    ``id=<data.id>;request-id=<x-request-id>;ts=<ts>`` com HMAC-SHA256
    usando o MP_WEBHOOK_SECRET (docs do Mercado Pago, validação de
    notificações webhook).

    Retorna True quando a assinatura confere. Levanta RuntimeError quando
    o segredo não está configurado — nesse caso o webhook NÃO deve
    processar a notificação.
    """
    secret = (os.getenv("MP_WEBHOOK_SECRET") or "").strip()
    if not secret:
        raise RuntimeError(
            "Webhook não configurado: MP_WEBHOOK_SECRET ausente no Render."
        )
    assinatura = request.headers.get("x-signature", "")
    partes = {}
    for pedaco in assinatura.split(","):
        if "=" in pedaco:
            chave, valor = pedaco.split("=", 1)
            partes[chave.strip()] = valor.strip()
    ts = partes.get("ts", "")
    v1 = partes.get("v1", "")
    request_id = request.headers.get("x-request-id", "")
    corpo = request.get_json(silent=True) or {}
    data_id = str((corpo.get("data") or {}).get("id") or corpo.get("id") or "")
    if not ts or not v1 or not data_id:
        return False
    manifesto = f"id={data_id};request-id={request_id};ts={ts}"
    esperado = hmac.new(
        secret.encode("utf-8"), manifesto.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(esperado, v1)


def criar_pagamento_pix_unico(empresa_id, payer_email, valor=30.00,
                            descricao="Compra Antecipada EDRAS 360° — 12 meses",
                            external_reference=None):
    """Cria um pagamento ÚNICO via Pix no Mercado Pago (plano ANTECIPADO).

    Levanta RuntimeError quando o PSP não está configurado — o chamador
    deve tratar como "pagamento pendente de configuração" e manter a
    assinatura em AGUARDANDO_PAGAMENTO, sem fingir cobrança ativa.

    ``external_reference`` identifica a assinatura no webhook (o chamador
    passa "ANTECIPADO:<assinatura_id>"); sem ele, usa a empresa.
    Retorna {"payment_id", "qr_code", "qr_code_base64", "status"}.
    """
    token = (os.getenv("MP_ACCESS_TOKEN") or "").strip()
    if (os.getenv("PIX_AUTOMATICO_PROVIDER") or "").strip().lower() != "mercadopago":
        raise RuntimeError(
            "Pagamento via Pix não configurado: defina "
            "PIX_AUTOMATICO_PROVIDER=mercadopago no Render."
        )
    if not token:
        raise RuntimeError(
            "Pagamento via Pix não configurado: MP_ACCESS_TOKEN ausente no Render."
        )
    return _criar_pagamento_pix_unico_mp(
        token, empresa_id, payer_email, valor, descricao, external_reference
    )


def _criar_pagamento_pix_unico_mp(token, empresa_id, payer_email, valor,
                                  descricao, external_reference=None):
    payload = {
        "transaction_amount": float(valor),
        "description": descricao,
        "payment_method_id": "pix",
        "payer": {"email": payer_email},
        "external_reference": external_reference or str(empresa_id),
    }
    resp = requests.post(
        MP_API_BASE + "/v1/payments",
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "X-Idempotency-Key": f"edras-antecipado-{empresa_id}-{payer_email}",
        },
        json=payload,
        timeout=30,
    )
    if resp.status_code not in (200, 201):
        raise RuntimeError(
            "Mercado Pago recusou a criação do pagamento Pix "
            f"(HTTP {resp.status_code})."
        )
    data = resp.json()
    poi = (data.get("point_of_interaction") or {}).get("transaction_data") or {}
    return {
        "payment_id": str(data.get("id") or ""),
        "qr_code": poi.get("qr_code") or "",
        "qr_code_base64": poi.get("qr_code_base64") or "",
        "status": str(data.get("status") or ""),
    }


def buscar_pagamento_mp(payment_id):
    """Busca um pagamento no Mercado Pago (para o webhook).

    Levanta RuntimeError sem credencial configurada. Retorna o JSON do
    pagamento (com status e external_reference) ou None se não achado.
    """
    token = (os.getenv("MP_ACCESS_TOKEN") or "").strip()
    if not token:
        raise RuntimeError(
            "Consulta ao Mercado Pago indisponível: MP_ACCESS_TOKEN ausente."
        )
    resp = requests.get(
        MP_API_BASE + f"/v1/payments/{payment_id}",
        headers={"Authorization": "Bearer " + token},
        timeout=30,
    )
    if resp.status_code == 404:
        return None
    if resp.status_code != 200:
        raise RuntimeError(
            f"Mercado Pago devolveu HTTP {resp.status_code} ao buscar o pagamento."
        )
    return resp.json()


def buscar_preapproval_mp(preapproval_id):
    """Busca uma assinatura recorrente no Mercado Pago (para o webhook).

    Levanta RuntimeError sem credencial configurada. Retorna o JSON da
    preapproval (com status) ou None se não achada.
    """
    token = (os.getenv("MP_ACCESS_TOKEN") or "").strip()
    if not token:
        raise RuntimeError(
            "Consulta ao Mercado Pago indisponível: MP_ACCESS_TOKEN ausente."
        )
    resp = requests.get(
        MP_API_BASE + f"/preapproval/{preapproval_id}",
        headers={"Authorization": "Bearer " + token},
        timeout=30,
    )
    if resp.status_code == 404:
        return None
    if resp.status_code != 200:
        raise RuntimeError(
            f"Mercado Pago devolveu HTTP {resp.status_code} ao buscar a preapproval."
        )
    return resp.json()


def status_pix_para_assinatura():
    """Status inicial do Pix Automático de uma assinatura nova."""
    return "AGUARDANDO_APROVACAO" if provedor_configurado() else "AGUARDANDO_PSP"
