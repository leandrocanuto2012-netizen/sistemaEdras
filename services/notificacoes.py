"""Notificações EDRAS 360° — preferências por usuário/empresa e envio.

Desenho (2026-12-13):
- Cada usuário (cliente ou admin) escolhe canais (e-mail, celular/
  WhatsApp), destino de cada canal e eventos. Nada é enviado sem
  opt-in registrado (quem/quando) e desligar vale na hora.
- Eventos: assinatura_vencendo, assinatura_vencida, diagnostico_pronto
  (cliente/empresa) e novo_lead (só admin).
- Envio usa os canais do ambiente quando configurados:
    e-mail  -> SMTP (SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS,
               SMTP_FROM; SMTP_TLS=0 desliga o STARTTLS);
    WhatsApp -> Cloud API já usada pelo bot (WHATSAPP_ACCESS_TOKEN,
               WHATSAPP_PHONE_NUMBER_ID) com template aprovado
               WHATSAPP_NOTIFICACAO_TEMPLATE (parâmetros {{1}}=título,
               {{2}}=mensagem), porque aviso proativo fica fora da
               janela de 24h e exige template.
  Sem canal configurado, a tentativa é registrada como NAO_ENVIADO
  com o motivo — o sistema nunca finge que enviou.
- Anti-spam: só eventos escolhidos + chave de deduplicação única por
  usuário/canal/evento (o mesmo aviso não sai duas vezes).
- Persistência própria (notificacao_preferencias +
  notificacao_registros), criada sozinha no primeiro uso (mesmo
  padrão de routes_configuracoes/routes_recuperacao) e também em
  sql/12-notificacoes.sql. Isolamento: preferência e histórico são
  sempre da chave do usuário da sessão; evento de empresa só alcança
  quem tem aquela empresa_id; novo_lead só alcança admin que optou.
- Auditoria: toda mudança de preferência e toda tentativa de envio
  (enviada, não enviada ou falha) vira registro com destino mascarado.
"""

import json
import os
import re
import smtplib
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage

import psycopg
from psycopg.rows import dict_row

EVENTOS_CLIENTE = ("assinatura_vencendo", "assinatura_vencida",
                   "diagnostico_pronto")
EVENTOS_ADMIN = EVENTOS_CLIENTE + ("novo_lead", "confiabilidade_validacao")
EVENTOS_TODOS = EVENTOS_ADMIN
CANAIS = ("email", "whatsapp")
ROLES_ADM = {"ADMIN", "SUPERADMIN", "CONSULTOR"}

ROTULOS_EVENTO = {
    "assinatura_vencendo": "Assinatura vencendo",
    "assinatura_vencida": "Assinatura vencida",
    "diagnostico_pronto": "Diagnóstico pronto",
    "novo_lead": "Novo lead (administrador)",
    "confiabilidade_validacao": "Confiabilidade aguardando validação (administrador)",
}

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")

DDL = """
CREATE TABLE IF NOT EXISTS public.notificacao_preferencias (
    usuario_chave TEXT PRIMARY KEY,
    usuario_id TEXT NULL,
    empresa_id TEXT NULL,
    email_usuario TEXT NULL,
    role TEXT NULL,
    canal_email BOOLEAN NOT NULL DEFAULT FALSE,
    canal_whatsapp BOOLEAN NOT NULL DEFAULT FALSE,
    email_destino TEXT NULL,
    celular_destino TEXT NULL,
    eventos TEXT NOT NULL DEFAULT '[]',
    optin_em TIMESTAMPTZ NULL,
    optin_por TEXT NULL,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.notificacao_registros (
    id BIGSERIAL PRIMARY KEY,
    tipo TEXT NOT NULL,
    usuario_chave TEXT NULL,
    empresa_id TEXT NULL,
    evento TEXT NULL,
    canal TEXT NULL,
    destino_mascarado TEXT NULL,
    status TEXT NOT NULL,
    motivo TEXT NULL,
    titulo TEXT NULL,
    dedup_chave TEXT NULL,
    detalhe TEXT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_notificacao_registros_dedup
    ON public.notificacao_registros (usuario_chave, canal, dedup_chave)
    WHERE dedup_chave IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_notificacao_registros_usuario
    ON public.notificacao_registros (usuario_chave, criado_em DESC);
"""


def get_db():
    db_url = os.getenv("DATABASE_URL", "")
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    if not db_url:
        raise RuntimeError("DATABASE_URL não configurada.")
    return psycopg.connect(db_url, row_factory=dict_row)


def _env(nome):
    return (os.getenv(nome) or "").strip()


def garantir_tabelas(cur):
    cur.execute(DDL)


# ============================================================================
# Validação (funções puras — testáveis sem banco)
# ============================================================================
def validar_email(valor):
    """E-mail normalizado ou ValueError com mensagem para a tela."""
    email = (valor or "").strip().lower()
    if not email or len(email) > 254 or not EMAIL_RE.match(email):
        raise ValueError("Informe um e-mail válido (ex.: nome@empresa.com.br).")
    return email


def validar_celular_br(valor):
    """Celular brasileiro -> dígitos com DDI 55 (ex.: 5541984865913).

    Aceita com ou sem DDI/DDD formatado: (41) 98486-5913,
    41 98486-5913, +55 41 98486-5913. Exige DDD válido e número de
    celular de 9 dígitos começando com 9 — fixo não recebe WhatsApp.
    """
    digitos = re.sub(r"\D", "", valor or "")
    if digitos.startswith("55") and len(digitos) in (12, 13):
        digitos = digitos[2:]
    if len(digitos) != 11:
        raise ValueError(
            "Informe o celular com DDD (ex.: (41) 98486-5913).")
    ddd, numero = digitos[:2], digitos[2:]
    if not (11 <= int(ddd) <= 99) or ddd[1] == "0":
        raise ValueError("O DDD do celular não é válido.")
    if not numero.startswith("9"):
        raise ValueError(
            "O número precisa ser um celular de 9 dígitos começando com 9.")
    if len(set(numero)) == 1:
        raise ValueError("Informe um celular válido.")
    return "55" + digitos


def formatar_celular(digitos):
    d = re.sub(r"\D", "", digitos or "")
    if len(d) == 13 and d.startswith("55"):
        return f"({d[2:4]}) {d[4:9]}-{d[9:]}"
    return digitos or ""


def mascarar_destino(canal, destino):
    if not destino:
        return ""
    if canal == "email" and "@" in destino:
        nome, dominio = destino.split("@", 1)
        return (nome[:2] + "***@" + dominio) if len(nome) > 2 \
            else ("***@" + dominio)
    d = re.sub(r"\D", "", destino)
    return "***" + d[-4:] if len(d) >= 4 else "***"


def eventos_permitidos(role):
    return EVENTOS_ADMIN if (role or "").upper() in ROLES_ADM \
        else EVENTOS_CLIENTE


def validar_preferencias(data, role):
    """Valida o corpo do POST e devolve o dict normalizado.

    Tipo errado é erro (nunca coerção silenciosa): canal só aceita
    booleano, eventos só lista de textos conhecidos e permitidos
    para o papel (cliente não escolhe novo_lead). Canal ligado exige
    destino válido e opt-in explícito (aceite === true).
    """
    if not isinstance(data, dict):
        raise ValueError("Envie os dados em formato JSON válido.")
    prefs = {}
    for campo in ("canal_email", "canal_whatsapp"):
        valor = data.get(campo, False)
        if not isinstance(valor, bool):
            raise ValueError(f"O campo {campo} deve ser verdadeiro ou falso.")
        prefs[campo] = valor

    eventos = data.get("eventos", [])
    if not isinstance(eventos, list) or \
            any(not isinstance(e, str) for e in eventos):
        raise ValueError("Os eventos devem ser uma lista de textos.")
    permitidos = eventos_permitidos(role)
    desconhecidos = [e for e in eventos if e not in permitidos]
    if desconhecidos:
        raise ValueError(
            "Evento não disponível para o seu perfil: "
            + ", ".join(sorted(set(desconhecidos))) + ".")
    prefs["eventos"] = [e for e in permitidos if e in eventos]

    email = data.get("email_destino") or ""
    celular = data.get("celular_destino") or ""
    if not isinstance(email, str) or not isinstance(celular, str):
        raise ValueError("E-mail e celular devem ser texto.")
    prefs["email_destino"] = validar_email(email) if email.strip() else ""
    prefs["celular_destino"] = \
        validar_celular_br(celular) if celular.strip() else ""

    if prefs["canal_email"] and not prefs["email_destino"]:
        raise ValueError(
            "Para ativar o canal e-mail, informe o e-mail de destino.")
    if prefs["canal_whatsapp"] and not prefs["celular_destino"]:
        raise ValueError(
            "Para ativar o canal celular/WhatsApp, informe o celular.")
    ativo = prefs["canal_email"] or prefs["canal_whatsapp"]
    if ativo and not prefs["eventos"]:
        raise ValueError("Escolha pelo menos um evento para receber.")
    if ativo and data.get("aceite") is not True:
        raise ValueError(
            "Confirme o aceite para receber notificações nos canais "
            "escolhidos (opt-in).")
    prefs["aceite"] = data.get("aceite") is True
    return prefs


def canais_a_enviar(pref, evento):
    """Canais que devem receber este evento segundo a preferência."""
    if evento not in (pref.get("eventos") or []):
        return []
    canais = []
    if pref.get("canal_email") and pref.get("email_destino"):
        canais.append("email")
    if pref.get("canal_whatsapp") and pref.get("celular_destino"):
        canais.append("whatsapp")
    return canais


# ============================================================================
# Canais de envio (ambiente) — nunca fingem envio
# ============================================================================
def email_configurado():
    return bool(_env("SMTP_HOST") and (_env("SMTP_FROM") or _env("SMTP_USER")))


def whatsapp_configurado():
    return bool(_env("WHATSAPP_ACCESS_TOKEN")
                and _env("WHATSAPP_PHONE_NUMBER_ID")
                and _env("WHATSAPP_NOTIFICACAO_TEMPLATE"))


def canais_configurados():
    return {"email": email_configurado(),
            "whatsapp": whatsapp_configurado()}


def _enviar_email(destino, titulo, mensagem):
    if not email_configurado():
        return "NAO_ENVIADO", (
            "Canal e-mail não configurado no servidor "
            "(faltam SMTP_HOST/SMTP_FROM).")
    msg = EmailMessage()
    msg["Subject"] = titulo
    msg["From"] = _env("SMTP_FROM") or _env("SMTP_USER")
    msg["To"] = destino
    msg.set_content(mensagem + "\n\n— EDRAS 360° (LcAdvisory)\n"
                    "Para desligar, abra Notificações no sistema.")
    porta = int(_env("SMTP_PORT") or "587")
    try:
        if porta == 465:
            servidor = smtplib.SMTP_SSL(_env("SMTP_HOST"), porta, timeout=15)
        else:
            servidor = smtplib.SMTP(_env("SMTP_HOST"), porta, timeout=15)
        with servidor:
            if porta != 465 and _env("SMTP_TLS") != "0":
                servidor.starttls()
            if _env("SMTP_USER"):
                servidor.login(_env("SMTP_USER"),
                               _env("SMTP_PASS") or _env("SMTP_PASSWORD"))
            servidor.send_message(msg)
    except Exception as e:
        return "FALHOU", f"Falha no envio de e-mail: {e}"[:300]
    return "ENVIADO", "E-mail entregue ao servidor SMTP."


def _enviar_whatsapp(destino, titulo, mensagem):
    if not (_env("WHATSAPP_ACCESS_TOKEN")
            and _env("WHATSAPP_PHONE_NUMBER_ID")):
        return "NAO_ENVIADO", (
            "Canal WhatsApp não configurado no servidor "
            "(faltam WHATSAPP_ACCESS_TOKEN/WHATSAPP_PHONE_NUMBER_ID).")
    template = _env("WHATSAPP_NOTIFICACAO_TEMPLATE")
    if not template:
        return "NAO_ENVIADO", (
            "WhatsApp sem template de notificação aprovado "
            "(WHATSAPP_NOTIFICACAO_TEMPLATE). Aviso proativo fora da "
            "janela de 24h exige template.")
    import requests  # mesma dependência do bot de WhatsApp
    versao = _env("WHATSAPP_API_VERSION") or "v27.0"
    url = (f"https://graph.facebook.com/{versao}/"
           f"{_env('WHATSAPP_PHONE_NUMBER_ID')}/messages")
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": destino,
        "type": "template",
        "template": {
            "name": template,
            "language": {"code": _env("WHATSAPP_NOTIFICACAO_TEMPLATE_LANG")
                         or "pt_BR"},
            "components": [{
                "type": "body",
                "parameters": [
                    {"type": "text", "text": (titulo or "")[:200]},
                    {"type": "text", "text": (mensagem or "")[:500]},
                ],
            }],
        },
    }
    try:
        resp = requests.post(
            url,
            headers={"Authorization": "Bearer " + _env("WHATSAPP_ACCESS_TOKEN"),
                     "Content-Type": "application/json"},
            json=payload, timeout=15)
    except Exception as e:
        return "FALHOU", f"Falha de rede no WhatsApp: {e}"[:300]
    if resp.status_code not in (200, 201):
        return "FALHOU", (
            f"WhatsApp recusou o envio (HTTP {resp.status_code}).")
    return "ENVIADO", "Template de WhatsApp aceito pela Meta."


def _enviar(canal, destino, titulo, mensagem):
    if canal == "email":
        return _enviar_email(destino, titulo, mensagem)
    return _enviar_whatsapp(destino, titulo, mensagem)


# ============================================================================
# Persistência + despacho
# ============================================================================
def _eventos_da_linha(row):
    try:
        eventos = json.loads(row.get("eventos") or "[]")
    except Exception:
        eventos = []
    return [e for e in eventos if e in EVENTOS_TODOS]


def _pref_publica(row, role=None):
    if not row:
        return {
            "canal_email": False, "canal_whatsapp": False,
            "email_destino": "", "celular_destino": "",
            "celular_formatado": "", "eventos": [],
            "optin_em": None, "optin_por": None,
        }
    return {
        "canal_email": bool(row.get("canal_email")),
        "canal_whatsapp": bool(row.get("canal_whatsapp")),
        "email_destino": row.get("email_destino") or "",
        "celular_destino": row.get("celular_destino") or "",
        "celular_formatado": formatar_celular(row.get("celular_destino")),
        "eventos": _eventos_da_linha(row),
        "optin_em": row["optin_em"].isoformat()
        if row.get("optin_em") else None,
        "optin_por": row.get("optin_por"),
    }


def registrar(cur, tipo, usuario_chave, empresa_id, evento, canal,
              destino, status, motivo, titulo=None, dedup_chave=None,
              detalhe=None):
    """Grava auditoria/tentativa. Com dedup_chave repetida, não grava
    de novo e devolve None (é o anti-spam do mesmo aviso)."""
    cur.execute(
        """INSERT INTO public.notificacao_registros
           (tipo, usuario_chave, empresa_id, evento, canal,
            destino_mascarado, status, motivo, titulo, dedup_chave, detalhe)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
           ON CONFLICT (usuario_chave, canal, dedup_chave)
           WHERE dedup_chave IS NOT NULL DO NOTHING
           RETURNING id""",
        (tipo, usuario_chave, empresa_id, evento, canal,
         mascarar_destino(canal, destino) if destino else None,
         status, motivo, titulo, dedup_chave, detalhe),
    )
    row = cur.fetchone()
    return row["id"] if row else None


def _despachar_para_pref(cur, pref_row, evento, titulo, mensagem,
                         dedup_chave):
    """Envia (ou registra a não-entrega) para uma preferência.
    Devolve lista de resultados por canal; evento não escolhido ou
    canal desligado simplesmente não gera tentativa."""
    pref = _pref_publica(pref_row)
    resultados = []
    for canal in canais_a_enviar(pref, evento):
        destino = pref["email_destino"] if canal == "email" \
            else pref["celular_destino"]
        # Reserva a chave de dedup ANTES de enviar: se já existe,
        # este aviso já foi tratado para este usuário/canal.
        registro_id = registrar(
            cur, "envio", pref_row["usuario_chave"],
            pref_row.get("empresa_id"), evento, canal, destino,
            "PROCESSANDO", None, titulo=titulo, dedup_chave=dedup_chave)
        if registro_id is None:
            resultados.append({"canal": canal, "status": "DUPLICADO",
                               "motivo": "Aviso já registrado antes; "
                                         "não enviado de novo."})
            continue
        status, motivo = _enviar(canal, destino, titulo, mensagem)
        cur.execute(
            "UPDATE public.notificacao_registros "
            "SET status = %s, motivo = %s WHERE id = %s",
            (status, motivo, registro_id))
        resultados.append({"canal": canal, "status": status,
                           "motivo": motivo})
    return resultados


def notificar_empresa(empresa_id, evento, titulo, mensagem, dedup_chave):
    """Avisa quem é da empresa e escolheu o evento. Best-effort:
    nunca levanta exceção para quem chamou (diagnóstico, assinatura)."""
    if empresa_id is None or evento not in EVENTOS_CLIENTE:
        return []
    try:
        with get_db() as conn, conn.cursor() as cur:
            garantir_tabelas(cur)
            cur.execute(
                "SELECT * FROM public.notificacao_preferencias "
                "WHERE empresa_id = %s AND (canal_email OR canal_whatsapp)",
                (str(empresa_id),))
            resultados = []
            for row in cur.fetchall():
                resultados += _despachar_para_pref(
                    cur, row, evento, titulo, mensagem, dedup_chave)
            conn.commit()
            return resultados
    except Exception:
        return []


def notificar_admins(evento, titulo, mensagem, dedup_chave):
    """Avisa admins que optaram pelo evento. Best-effort; sem opt-in ou
    sem canal configurado, nada é fingido — a fila no console é o aviso."""
    if evento not in EVENTOS_ADMIN or evento in EVENTOS_CLIENTE:
        return []
    try:
        with get_db() as conn, conn.cursor() as cur:
            garantir_tabelas(cur)
            cur.execute(
                "SELECT * FROM public.notificacao_preferencias "
                "WHERE UPPER(COALESCE(role,'')) = ANY(%s) "
                "AND (canal_email OR canal_whatsapp)",
                (sorted(ROLES_ADM),))
            resultados = []
            for row in cur.fetchall():
                resultados += _despachar_para_pref(
                    cur, row, evento, titulo, mensagem, dedup_chave)
            conn.commit()
            return resultados
    except Exception:
        return []


def notificar_admins_novo_lead(lead_id, nome, empresa, origem):
    """Avisa admins que optaram por novo_lead. Best-effort."""
    titulo = "EDRAS 360° — novo lead"
    mensagem = (f"Novo lead ({origem}): {nome or 'sem nome'}"
                + (f" — {empresa}" if empresa else "")
                + ". Veja em Cadastro do Cliente no painel.")
    return notificar_admins(
        "novo_lead", titulo, mensagem, f"novo_lead:{lead_id}")


def notificar_admins_confiabilidade(elevacao_id, nome, nivel_atual,
                                    nivel_pretendido):
    """Avisa o administrador que há nível Prata/Ouro para validar."""
    titulo = "EDRAS 360° — confiabilidade aguardando validação"
    mensagem = (
        f"{nome or 'Cliente'} pediu elevação de confiabilidade "
        f"{nivel_atual} → {nivel_pretendido}. Analise as fontes e dê "
        "o OK (ou recuse com motivo) no Console ADM, card "
        "Confiabilidade do relatório 360°.")
    return notificar_admins(
        "confiabilidade_validacao", titulo, mensagem,
        f"confiabilidade_validacao:{elevacao_id}")


def avaliar_assinatura(assinatura, hoje=None):
    """(evento, titulo, mensagem, dedup) ou None — função pura.

    Vencendo: trial/pago termina em até 7 dias. Vencida: terminou e
    a assinatura não está ATIVA com pago_ate futuro. Sem data, nada.
    """
    if not assinatura:
        return None
    hoje = hoje or date.today()

    def _data(valor):
        if isinstance(valor, datetime):
            return valor.date()
        if isinstance(valor, date):
            return valor
        if isinstance(valor, str) and valor:
            try:
                return datetime.fromisoformat(valor).date()
            except ValueError:
                return None
        return None

    fim = _data(assinatura.get("pago_ate")) or \
        _data(assinatura.get("trial_ate"))
    if not fim:
        return None
    status = (assinatura.get("status") or "").upper()
    if fim < hoje:
        if status in ("CANCELADA", "CANCELADO"):
            return None
        return ("assinatura_vencida", "EDRAS 360° — assinatura vencida",
                f"Sua assinatura venceu em {fim.strftime('%d/%m/%Y')}. "
                "Entre no EDRAS 360° para regularizar e manter o acesso "
                "ao diagnóstico da sua empresa.",
                f"assinatura_vencida:{fim.isoformat()}")
    if fim <= hoje + timedelta(days=7):
        return ("assinatura_vencendo", "EDRAS 360° — assinatura vencendo",
                f"Sua assinatura vence em {fim.strftime('%d/%m/%Y')}. "
                "Entre no EDRAS 360° para garantir a continuidade do "
                "diagnóstico da sua empresa.",
                f"assinatura_vencendo:{fim.isoformat()}")
    return None


def agora_iso():
    return datetime.now(timezone.utc).isoformat()
