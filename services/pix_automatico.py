"""Pix Automático (Pix recorrente) — ponto de integração com o PSP.

Provedor vigente (decisão LEANDRO1, 2026-12-10): **Banco Inter** — o
Mercado Pago saiu (ele teve problema com ele) e o InfinitePay não tem
API de cobrança recorrente (só link de pagamento único, sem Pix
Automático). O Inter implementa o Pix Automático do Banco Central via
API: recorrência (Jornada 2, por QR Code) + cobrança recorrente mensal.

Modelo comercial (decisão LEANDRO1, 2026-12-10): 6 meses grátis; depois
R$ 9,90/mês por empresa, cobrado via Pix Automático.

Variáveis de ambiente — NOMES GENÉRICOS, sem nome de banco/provedor
(decisão LEANDRO1, 2026-12-10 14:06: trocar de provedor depois não pode
exigir renomear variável; o provedor entra só como VALOR de
``PAGAMENTO_PROVIDER``):

- ``PAGAMENTO_PROVIDER=inter``
- ``PAGAMENTO_CLIENT_ID`` + ``PAGAMENTO_CLIENT_SECRET`` — credenciais
  OAuth2 do portal de desenvolvedores do Inter (conta PJ).
- ``PAGAMENTO_CERT_PEM`` + ``PAGAMENTO_KEY_PEM`` — certificado mTLS do
  Inter (conteúdo PEM, gerado no portal; validade 1 ano).
- ``PAGAMENTO_PIX_CHAVE`` — chave Pix da conta PJ do Inter que recebe.
- ``PAGAMENTO_AMBIENTE=producao`` (ou ``sandbox`` para testes).
- ``PAGAMENTO_CONTA_CORRENTE`` + ``PAGAMENTO_AGENCIA`` (opcional) —
  conta do recebedor usada na cobrança recorrente mensal.

Como funciona HOJE (sem credencial configurada):
- o cadastro / contrato registra a AUTORIZAÇÃO do cliente (CPF +
  consentimento com data/hora) na tabela ``pix_automatico_autorizacoes``
  (migração ``sql/04-plano-assinatura-pix.sql``);
- a assinatura nasce em TRIAL por 180 dias com
  ``pix_automatico_status = "AGUARDANDO_PSP"`` — nenhuma cobrança é
  tentada;
- nada neste módulo finge integração ao vivo.

Fluxo com o PSP configurado (Banco Inter, Pix Automático — Jornada 2):
1. ``criar_recorrencia_pix_automatico``: ``POST /locrec`` (cria a
   location da recorrência) → ``POST /rec`` (cria a recorrência mensal
   de R$ 9,90, início no fim do trial) → ``GET /rec/{idRec}`` devolve
   ``dadosQR.pixCopiaECola`` — o pagador lê o QR no app do banco dele e
   autoriza a recorrência. O Inter avisa o webhook
   (``/api/saas/pagamento/webhook/rec``) quando o status muda.
2. Cobrança mensal (trabalho futuro, após o trial): com a recorrência
   ``APROVADA``, ``criar_cobranca_recorrente`` cria a cobrança do ciclo
   (``PUT /cobr/{txid}``) de 2 a 10 dias antes do vencimento.

Compra Antecipada (plano ANTECIPADO): pagamento ÚNICO de R$ 30,00 via
Pix, criado por ``criar_pagamento_pix_unico`` — ``PUT /cob/{txid}`` +
``GET /loc/{id}/qrcode`` — devolve o QR Code copia-e-cola e a imagem do
QR Code para o cliente pagar. A confirmação chega pelo webhook Pix
(``/api/saas/pagamento/webhook/pix``), que resolve a cobrança com
``buscar_cobranca_pix`` e ativa 12 meses isentos.

Webhooks do Inter: NÃO têm assinatura HMAC — a validação é por consulta
à API (o webhook só diz "mudou"; o status verdadeiro vem de
``GET /rec/{idRec}`` / ``GET /cobr/{txid}`` / ``GET /cob/{txid}``).
Registrar no portal do Inter (ver ``registrar_webhooks``):
``PUT /webhookrec`` e ``PUT /webhookcobr`` apontando para
``https://sistemaedras.onrender.com/api/saas/pagamento/webhook`` e
``PUT /pix/v2/webhook/{chave}`` com a mesma URL base.

Fontes (API real documentada, lida em 2026-12-10): especificação
OpenAPI do Pix Automático do Banco Inter (base
``https://cdpj.partners.bancointer.com.br/pix/v2``; sandbox
``https://cdpj-sandbox.partners.uatinter.co/pix/v2``) e API Pix do BCB
(Cobrança Imediata — ``POST /cob``, ``GET /loc/{id}/qrcode``).
"""
import os
import secrets
import string
import tempfile
from datetime import datetime, timedelta, timezone

import requests

VALOR_MENSAL = 9.90
VALOR_ANTECIPADO = 30.00

# Bases do Banco Inter (produção / sandbox).
_BASES_OAUTH = {
    "producao": "https://cdpj.partners.bancointer.com.br",
    "sandbox": "https://cdpj-sandbox.partners.uatinter.co",
}

# Cache do token OAuth2 (válido 60 min no Inter; renovamos com folga).
_token_cache = {"token": None, "expira_em": None, "escopos": None}
_cert_paths = None


def _ambiente():
    return (os.getenv("PAGAMENTO_AMBIENTE") or "producao").strip().lower()


def _base_oauth():
    return _BASES_OAUTH.get(_ambiente(), _BASES_OAUTH["producao"])


def _base_pix():
    return _base_oauth() + "/pix/v2"


def provedor_configurado():
    """True somente quando há PSP e credencial para cobrar de verdade."""
    provedor = (os.getenv("PAGAMENTO_PROVIDER") or "").strip().lower()
    if provedor != "inter":
        return False
    return bool(
        (os.getenv("PAGAMENTO_CLIENT_ID") or "").strip()
        and (os.getenv("PAGAMENTO_CLIENT_SECRET") or "").strip()
        and (os.getenv("PAGAMENTO_CERT_PEM") or "").strip()
        and (os.getenv("PAGAMENTO_KEY_PEM") or "").strip()
        and (os.getenv("PAGAMENTO_PIX_CHAVE") or "").strip()
    )


def _exigir_configurado():
    if (os.getenv("PAGAMENTO_PROVIDER") or "").strip().lower() != "inter":
        raise RuntimeError(
            "Pagamento não configurado: defina PAGAMENTO_PROVIDER=inter "
            "no Render."
        )
    faltando = [
        nome
        for nome in (
            "PAGAMENTO_CLIENT_ID",
            "PAGAMENTO_CLIENT_SECRET",
            "PAGAMENTO_CERT_PEM",
            "PAGAMENTO_KEY_PEM",
            "PAGAMENTO_PIX_CHAVE",
        )
        if not (os.getenv(nome) or "").strip()
    ]
    if faltando:
        raise RuntimeError(
            "Pagamento não configurado: falta(m) no Render: "
            + ", ".join(faltando)
            + "."
        )


def _caminhos_certificado():
    """Grava o certificado mTLS (PEM das variáveis) em arquivos 0600.

    O ``requests`` precisa de caminhos de arquivo para o mTLS; o
    conteúdo PEM nunca vai para log nem para o repositório.
    """
    global _cert_paths
    if _cert_paths:
        return _cert_paths
    cert_pem = (os.getenv("PAGAMENTO_CERT_PEM") or "").strip()
    key_pem = (os.getenv("PAGAMENTO_KEY_PEM") or "").strip()
    if not cert_pem or not key_pem:
        raise RuntimeError(
            "Pagamento não configurado: PAGAMENTO_CERT_PEM / "
            "PAGAMENTO_KEY_PEM ausentes no Render."
        )
    cert_path = tempfile.NamedTemporaryFile(
        prefix="edras-inter-cert-", suffix=".pem", delete=False
    )
    key_path = tempfile.NamedTemporaryFile(
        prefix="edras-inter-key-", suffix=".pem", delete=False
    )
    try:
        os.chmod(cert_path.name, 0o600)
        os.chmod(key_path.name, 0o600)
        cert_path.write(cert_pem.encode("utf-8"))
        key_path.write(key_pem.encode("utf-8"))
    finally:
        cert_path.close()
        key_path.close()
    _cert_paths = (cert_path.name, key_path.name)
    return _cert_paths


def _obter_token(escopos):
    """Token OAuth2 client_credentials do Inter (mTLS + 60 min).

    ``escopos`` é a lista de escopos da operação (ex.: ["rec.write"]).
    O token é reutilizado até 5 min antes de expirar.
    """
    _exigir_configurado()
    chave = " ".join(sorted(escopos))
    agora = datetime.now(timezone.utc)
    if (
        _token_cache["token"]
        and _token_cache["escopos"] == chave
        and _token_cache["expira_em"]
        and agora < _token_cache["expira_em"]
    ):
        return _token_cache["token"]
    client_id = (os.getenv("PAGAMENTO_CLIENT_ID") or "").strip()
    client_secret = (os.getenv("PAGAMENTO_CLIENT_SECRET") or "").strip()
    resp = requests.post(
        _base_oauth() + "/oauth/v2/token",
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "client_credentials",
            "scope": chave,
        },
        cert=_caminhos_certificado(),
        timeout=30,
    )
    if resp.status_code != 200:
        raise RuntimeError(
            "Inter recusou a autenticação OAuth2 "
            f"(HTTP {resp.status_code}). Verifique PAGAMENTO_CLIENT_ID / "
            "PAGAMENTO_CLIENT_SECRET e o certificado mTLS no Render."
        )
    dados = resp.json()
    token = dados.get("access_token") or ""
    if not token:
        raise RuntimeError("Inter não devolveu access_token na autenticação.")
    _token_cache.update(
        {
            "token": token,
            "escopos": chave,
            "expira_em": agora + timedelta(seconds=55 * 60),
        }
    )
    return token


def _chamar(metodo, caminho, escopos, corpo=None):
    """Chamada autenticada (OAuth2 + mTLS) à API Pix do Inter."""
    token = _obter_token(escopos)
    resp = requests.request(
        metodo,
        _base_pix() + caminho,
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
        },
        json=corpo,
        cert=_caminhos_certificado(),
        timeout=30,
    )
    return resp


def _gerar_txid(prefixo="EDRAS"):
    """txid único do recebedor: 26–35 caracteres alfanuméricos (BCB)."""
    alfabeto = string.ascii_uppercase + string.digits
    resto = "".join(secrets.choice(alfabeto) for _ in range(25))
    return (prefixo + resto)[:30]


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
    psp = "inter" if provedor_configurado() else "NENHUM"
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


def criar_recorrencia_pix_automatico(empresa_id, devedor_nome, devedor_cpf,
                                     trial_fim=None):
    """Cria a recorrência do Pix Automático no Inter (Jornada 2, por QR).

    Levanta RuntimeError quando o PSP não está configurado — o chamador
    deve tratar como "Pix Automático pendente de configuração" e manter a
    assinatura em TRIAL, sem fingir cobrança ativa.

    Passos: ``POST /locrec`` → ``POST /rec`` (mensal, R$ 9,90, início no
    fim do trial) → ``GET /rec/{idRec}`` (``dadosQR.pixCopiaECola``).
    Retorna {"recorrencia_id", "qr_code", "qr_code_copia_e_cola",
    "status"}. O pagador lê o QR no app do banco dele e autoriza; o
    Inter avisa o webhook ``/api/saas/pagamento/webhook/rec``.
    """
    _exigir_configurado()
    cpf = "".join(c for c in (devedor_cpf or "") if c.isdigit())
    if len(cpf) != 11:
        raise RuntimeError(
            "Pix Automático: CPF do responsável inválido (11 dígitos)."
        )
    if trial_fim is not None:
        fim = trial_fim
        if fim.tzinfo is None:
            fim = fim.replace(tzinfo=timezone.utc)
        data_inicial = fim.astimezone(timezone.utc).date().isoformat()
    else:
        data_inicial = datetime.now(timezone.utc).date().isoformat()
    # A data inicial não pode estar no passado.
    hoje = datetime.now(timezone.utc).date().isoformat()
    if data_inicial < hoje:
        data_inicial = hoje

    resp_loc = _chamar("POST", "/locrec", ["payloadlocationrec.write"])
    if resp_loc.status_code not in (200, 201):
        raise RuntimeError(
            "Inter recusou a criação da location da recorrência "
            f"(HTTP {resp_loc.status_code})."
        )
    loc_id = (resp_loc.json() or {}).get("id")
    if not loc_id:
        raise RuntimeError("Inter não devolveu o id da location (locrec).")

    corpo_rec = {
        "vinculo": {
            "contrato": "EDRAS360",
            "devedor": {
                "nome": (devedor_nome or "Cliente EDRAS 360")[:140],
                "cpf": cpf,
            },
            "objeto": "Assinatura EDRAS 360",
        },
        "calendario": {
            "dataInicial": data_inicial,
            "periodicidade": "MENSAL",
        },
        "valor": {"valorRec": f"{VALOR_MENSAL:.2f}"},
        "politicaRetentativa": "PERMITE_3R_7D",
        "loc": loc_id,
    }
    resp_rec = _chamar("POST", "/rec", ["rec.write"], corpo_rec)
    if resp_rec.status_code not in (200, 201):
        raise RuntimeError(
            "Inter recusou a criação da recorrência do Pix Automático "
            f"(HTTP {resp_rec.status_code})."
        )
    dados_rec = resp_rec.json() or {}
    id_rec = str(dados_rec.get("idRec") or "")
    if not id_rec:
        raise RuntimeError("Inter não devolveu o idRec da recorrência.")

    # QR composto da recorrência (Jornada 2 — sem txid).
    resp_qr = _chamar("GET", f"/rec/{id_rec}", ["rec.read"])
    qr_code = ""
    if resp_qr.status_code == 200:
        qr_code = str(((resp_qr.json() or {}).get("dadosQR") or {}).get("pixCopiaECola") or "")
    return {
        "recorrencia_id": id_rec,
        "qr_code": qr_code,
        "qr_code_copia_e_cola": qr_code,
        "status": str(dados_rec.get("status") or "CRIADA"),
    }


def buscar_recorrencia(id_rec):
    """Consulta uma recorrência no Inter (validação do webhook /rec).

    Levanta RuntimeError sem credencial configurada. Retorna o JSON da
    recorrência (com status) ou None se não achada.
    """
    _exigir_configurado()
    resp = _chamar("GET", f"/rec/{id_rec}", ["rec.read"])
    if resp.status_code == 404:
        return None
    if resp.status_code != 200:
        raise RuntimeError(
            f"Inter devolveu HTTP {resp.status_code} ao buscar a recorrência."
        )
    return resp.json()


def criar_pagamento_pix_unico(empresa_id, payer_email, valor=30.00,
                              descricao="Compra Antecipada EDRAS 360° — 12 meses",
                              external_reference=None):
    """Cria um pagamento ÚNICO via Pix no Inter (plano ANTECIPADO).

    Levanta RuntimeError quando o PSP não está configurado — o chamador
    deve tratar como "pagamento pendente de configuração" e manter a
    assinatura em AGUARDANDO_PAGAMENTO, sem fingir cobrança ativa.

    ``external_reference`` identifica a assinatura no webhook (o chamador
    passa "ANTECIPADO:<assinatura_id>"); o txid gerado aqui é gravado
    como ``psp_pagamento_id`` da assinatura e é ele que o webhook Pix
    usa para resolver o pagamento. Retorna {"payment_id" (txid),
    "qr_code", "qr_code_base64", "status"}.
    """
    _exigir_configurado()
    txid = _gerar_txid()
    corpo = {
        "calendario": {"expiracao": 604800},  # 7 dias (tolerância p/ pagar)
        "valor": {"original": f"{float(valor):.2f}"},
        "chave": (os.getenv("PAGAMENTO_PIX_CHAVE") or "").strip(),
        "solicitacaoPagador": (descricao or "")[:140],
    }
    resp = _chamar("PUT", f"/cob/{txid}", ["cob.write"], corpo)
    if resp.status_code not in (200, 201):
        raise RuntimeError(
            "Inter recusou a criação do pagamento Pix "
            f"(HTTP {resp.status_code})."
        )
    dados = resp.json() or {}
    loc = dados.get("loc") or {}
    loc_id = loc.get("id")
    qr_code = ""
    qr_base64 = ""
    if loc_id:
        resp_qr = _chamar("GET", f"/loc/{loc_id}/qrcode", ["cob.read"])
        if resp_qr.status_code == 200:
            dados_qr = resp_qr.json() or {}
            qr_code = str(dados_qr.get("qrcode") or "")
            qr_base64 = str(dados_qr.get("imagemQrcode") or "")
    return {
        "payment_id": txid,
        "qr_code": qr_code,
        "qr_code_base64": qr_base64,
        "status": str(dados.get("status") or "ATIVA"),
    }


def buscar_cobranca_pix(txid):
    """Consulta uma cobrança Pix imediata no Inter (webhook /pix).

    Levanta RuntimeError sem credencial configurada. Retorna o JSON da
    cobrança (com status e ``pix`` quando paga) ou None se não achada.
    """
    _exigir_configurado()
    resp = _chamar("GET", f"/cob/{txid}", ["cob.read"])
    if resp.status_code == 404:
        return None
    if resp.status_code != 200:
        raise RuntimeError(
            f"Inter devolveu HTTP {resp.status_code} ao buscar a cobrança Pix."
        )
    return resp.json()


def criar_cobranca_recorrente(id_rec, data_vencimento, valor=VALOR_MENSAL,
                              txid=None, info_adicional=None):
    """Cria a cobrança mensal de uma recorrência APROVADA (trabalho futuro).

    É o passo mensal após o trial: o EDRAS deve chamar isto de 2 a 10
    dias antes do vencimento de cada ciclo (regra do BCB). O chamador é
    um trabalho agendado futuro — ainda não existe endpoint que o chame.
    Retorna {"txid", "status"}.
    """
    _exigir_configurado()
    txid = txid or _gerar_txid()
    corpo = {
        "idRec": id_rec,
        "calendario": {"dataDeVencimento": data_vencimento},
        "valor": {"original": f"{float(valor):.2f}"},
        "ajusteDiaUtil": True,
        "politicaRetentativa": "PERMITE_3R_7D",
        "infoAdicional": (info_adicional or "Mensalidade EDRAS 360°")[:140],
    }
    conta = (os.getenv("PAGAMENTO_CONTA_CORRENTE") or "").strip()
    if conta:
        recebedor = {"conta": conta[:20], "tipoConta": "CORRENTE"}
        agencia = (os.getenv("PAGAMENTO_AGENCIA") or "").strip()
        if agencia:
            recebedor["agencia"] = agencia[:4]
        corpo["recebedor"] = recebedor
    resp = _chamar("PUT", f"/cobr/{txid}", ["cobr.write"], corpo)
    if resp.status_code not in (200, 201):
        raise RuntimeError(
            "Inter recusou a criação da cobrança recorrente "
            f"(HTTP {resp.status_code})."
        )
    dados = resp.json() or {}
    return {"txid": txid, "status": str(dados.get("status") or "CRIADA")}


def buscar_cobranca_recorrente(txid):
    """Consulta uma cobrança recorrente no Inter (webhook /cobr)."""
    _exigir_configurado()
    resp = _chamar("GET", f"/cobr/{txid}", ["cobr.read"])
    if resp.status_code == 404:
        return None
    if resp.status_code != 200:
        raise RuntimeError(
            "Inter devolveu HTTP "
            f"{resp.status_code} ao buscar a cobrança recorrente."
        )
    return resp.json()


def registrar_webhooks(base_url):
    """Registra os webhooks do Pix Automático no Inter (passo de setup).

    ``base_url`` é a URL pública do app, ex.:
    ``https://sistemaedras.onrender.com/api/saas/pagamento/webhook``.
    O Inter chama ``{base_url}/rec``, ``{base_url}/cobr`` e
    ``{base_url}/pix``. Rodar uma vez após configurar as credenciais
    (ou registrar as mesmas URLs no portal do Inter). Retorna o resumo
    por webhook. Levanta RuntimeError sem credencial.
    """
    _exigir_configurado()
    base = (base_url or "").rstrip("/")
    chave = (os.getenv("PAGAMENTO_PIX_CHAVE") or "").strip()
    resultado = {}
    for nome, caminho, escopos, corpo in (
        ("rec", "/webhookrec", ["webhookrec.write"], {"webhookUrl": base}),
        ("cobr", "/webhookcobr", ["webhookcobr.write"], {"webhookUrl": base}),
    ):
        resp = _chamar("PUT", caminho, escopos, corpo)
        resultado[nome] = {
            "http": resp.status_code,
            "ok": resp.status_code in (200, 201),
        }
    if chave:
        resp = _chamar(
            "PUT", f"/webhook/{chave}", ["webhook.write"],
            {"webhookUrl": base},
        )
        resultado["pix"] = {
            "http": resp.status_code,
            "ok": resp.status_code in (200, 201),
        }
    return resultado


def status_pix_para_assinatura():
    """Status inicial do Pix Automático de uma assinatura nova."""
    return "AGUARDANDO_APROVACAO" if provedor_configurado() else "AGUARDANDO_PSP"
