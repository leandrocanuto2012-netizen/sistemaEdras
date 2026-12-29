"""Blueprint EDRAS 360° — Bot de WhatsApp Business (Cloud API da Meta).

O bot atende no número Business da LcAdvisory e faz os dois papéis
escolhidos pelo Leandro ("os dois"):

  1. Responder dúvidas e mandar o link — planos, o que é o diagnóstico,
     o que o EDRAS cobre; o link do site/portal quando fizer sentido.
  2. Qualificar o lead e passar para o Leandro — roteiro definido por
     ele: saudação -> "qual é a sua necessidade agora?" -> "qual o
     melhor horário para o Leandro ligar?" -> nome e empresa para
     registrar. O lead é salvo na MESMA tabela dos leads do site
     (public.leads_site, origem 'WHATSAPP', status NOVO) e aparece no
     admin como os leads do site, com a necessidade e o horário
     preferido anotados (campo `interesse` + `dados_completos`).

Ao concluir a qualificação (ou num handoff para humano), o bot avisa
o Leandro NO CELULAR DELE com uma mensagem de TEMPLATE da Meta para o
número configurado em WHATSAPP_ADMIN_PHONE (documentado: 5541996944260
— o antigo (41) 99694-4260; o número do bot é o 98486-5913 e o bot não
pode avisar o próprio número). O número vem SÓ da variável de
ambiente — nunca hardcode. Sem WHATSAPP_ADMIN_PHONE ou sem
WHATSAPP_ADMIN_TEMPLATE configurados, nada é enviado e o motivo fica
registrado; o lead continua só salvo/visível no admin.

Variáveis de ambiente (nenhuma credencial no código):
  - WHATSAPP_VERIFY_TOKEN: token de verificação do webhook (Meta).
  - WHATSAPP_APP_SECRET: app secret (assinatura X-Hub-Signature-256).
  - WHATSAPP_ACCESS_TOKEN: token permanente (system user) p/ Graph API.
  - WHATSAPP_PHONE_NUMBER_ID: id do número remetente (bot).
  - WHATSAPP_API_VERSION: versão da Graph API (padrão "v27.0" — a
    v21.0 é removida pela Meta em 21/01/2027, por isso NÃO é o padrão).
  - WHATSAPP_ADMIN_PHONE: número do admin p/ aviso (só dígitos, com
    DDI/DDD — ex.: 5541996944260). Sem ele, não há aviso.
  - WHATSAPP_ADMIN_TEMPLATE: nome do template aprovado p/ o aviso.
  - WHATSAPP_ADMIN_TEMPLATE_LANG: idioma do template (padrão "pt_BR").

Armazenamento: tabela `whatsapp_conversas` (modelo WhatsAppConversa
em models/models.py, migração sql/09-whatsapp-conversas.sql e CREATE
TABLE IF NOT EXISTS preguiçoso aqui — a tabela se cria sozinha no
primeiro uso, sem migração manual em produção). Mesmo padrão da
recuperação de senha e das configurações. Sem resposta por 30 min o
roteiro recomeça com a saudação.

Janela de 24h da Meta: texto livre só dentro de 24h da última
mensagem do usuário. No webhook, toda resposta responde a uma
mensagem que acabou de chegar — a janela está aberta por definição.
O aviso ao admin usa template (vale fora da janela). Não há nenhum
envio proativo de texto livre neste módulo.

Segurança: sem WHATSAPP_APP_SECRET configurado o POST não processa
nada (503) — mesmo "fail closed" do webhook do Mercado Pago. Com o
segredo, a assinatura é conferida sobre o corpo CRU (nunca sobre o
JSON re-serializado) com hmac.compare_digest. O POST sempre responde
200 depois da assinatura (a Meta retenta por dias se não responder).
"""

import hashlib
import hmac
import json
import os
import re
import unicodedata
from datetime import datetime, timezone, timedelta

import psycopg
import requests
from flask import Blueprint, current_app, jsonify, request
from psycopg.rows import dict_row

whatsapp_bp = Blueprint("whatsapp", __name__)

SITE_URL = "https://sistemaedras.onrender.com"
PORTAL_URL = "https://sistemaedras.onrender.com/portal"
INATIVIDADE_MINUTOS = 30
JANELA_HORAS = 24

DDL_WHATSAPP_CONVERSAS = """
CREATE TABLE IF NOT EXISTS public.whatsapp_conversas (
    telefone VARCHAR(30) PRIMARY KEY,
    estado VARCHAR(30) NOT NULL DEFAULT 'INICIO',
    dados JSONB NOT NULL DEFAULT '{}'::jsonb,
    ultima_mensagem_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

# Estados do roteiro
ESTADO_INICIO = "INICIO"
ESTADO_NECESSIDADE = "AGUARDANDO_NECESSIDADE"
ESTADO_HORARIO = "AGUARDANDO_HORARIO"
ESTADO_NOME = "AGUARDANDO_NOME"
ESTADO_EMPRESA = "AGUARDANDO_EMPRESA"
ESTADO_HUMANO = "AGUARDANDO_HUMANO"
ESTADO_CONCLUIDO = "CONCLUIDO"

# Textos do bot (PT-BR, curtos, tom do site do EDRAS)
MSG_SAUDACAO = (
    "Olá! Aqui é o EDRAS 360°. Você sabe onde o dinheiro da sua empresa "
    "está parado? Eu mostro — financeiro, comercial, operacional e "
    "administrativo, tudo numa só visão. "
    "Me conta: qual é a sua necessidade agora?"
)
MSG_PLANOS = (
    "Os planos do EDRAS 360°: 6 meses grátis — tempo de sobra para você "
    "ver o dinheiro parado antes de pagar qualquer coisa. Depois, "
    "plano a definir com a equipe. E tem a Compra Antecipada: pagamento "
    "único, com 12 meses isentos de mensalidade — só para os "
    "100 primeiros. Veja os planos e crie sua conta aqui: " + PORTAL_URL
)
MSG_SOBRE = (
    "O EDRAS 360° faz um diagnóstico 360° da sua empresa — financeiro, "
    "comercial, operacional e administrativo — e mostra onde o dinheiro "
    "está parado, quanto você está deixando na mesa e o que fazer "
    "primeiro. O atendimento é do Leandro, "
    "consultor da LcAdvisory."
)
PERGUNTA_NECESSIDADE = "Me conta: qual é a sua necessidade agora?"
PERGUNTA_HORARIO = (
    "Anotado! E qual o melhor horário para o Leandro te ligar e "
    "mostrar o que achou?"
)
PERGUNTA_NOME = "Perfeito. Para registrar, me diz o seu nome?"
PERGUNTA_EMPRESA = "E o nome da empresa?"
MSG_TEXTO_PEDIDO = (
    "Recebi sua mensagem! Por aqui eu leio texto — pode me escrever "
    "qual é a sua necessidade agora?"
)
MSG_NAO_ENTENDI = (
    "Não entendi — pode me dizer de outro jeito? Você pode perguntar "
    "sobre os planos, sobre o diagnóstico, ou pedir para falar com o "
    "Leandro."
)
MSG_HUMANO = (
    "Vou passar você para o Leandro — ele já foi avisado e vai te "
    "ligar. Se quiser, já me diz aqui qual é a sua necessidade que "
    "eu anoto para ele."
)
MSG_HUMANO_2 = (
    "Não consegui entender. Vou passar você para o Leandro, que te "
    "atende pessoalmente."
)


def get_db():
    db_url = os.getenv("DATABASE_URL", "")
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    if not db_url:
        raise RuntimeError("DATABASE_URL não configurada.")
    return psycopg.connect(db_url, row_factory=dict_row)


def _env(nome):
    return (os.getenv(nome) or "").strip()


def _so_digitos(valor):
    return re.sub(r"\D", "", valor or "")


def _api_base():
    versao = _env("WHATSAPP_API_VERSION") or "v27.0"
    return f"https://graph.facebook.com/{versao}/{_env('WHATSAPP_PHONE_NUMBER_ID')}"


def _garantir_tabela(cur):
    """Cria a tabela na primeira chamada (idempotente). O arquivo
    sql/09-whatsapp-conversas.sql tem o mesmo DDL para rodar manual."""
    cur.execute(DDL_WHATSAPP_CONVERSAS)


# ============================================================================
# Envio (Graph API) — nunca levanta exceção para o webhook
# ============================================================================
def _envio_configurado():
    return bool(_env("WHATSAPP_ACCESS_TOKEN") and _env("WHATSAPP_PHONE_NUMBER_ID"))


def _enviar(payload):
    """POST na Graph API. Devolve (ok, resposta). Nunca levanta exceção."""
    if not _envio_configurado():
        current_app.logger.warning(
            "whatsapp: envio sem credencial "
            "(WHATSAPP_ACCESS_TOKEN/WHATSAPP_PHONE_NUMBER_ID)."
        )
        return False, {"erro": "WhatsApp não configurado."}
    try:
        resp = requests.post(
            _api_base() + "/messages",
            headers={
                "Authorization": "Bearer " + _env("WHATSAPP_ACCESS_TOKEN"),
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=15,
        )
    except Exception as e:
        current_app.logger.warning(f"whatsapp: envio falhou (rede): {e}")
        return False, {"erro": str(e)}
    try:
        dados = resp.json()
    except Exception:
        dados = {"texto": (resp.text or "")[:200]}
    if resp.status_code not in (200, 201):
        current_app.logger.warning(
            f"whatsapp: envio recusado HTTP {resp.status_code}: {dados}"
        )
        return False, dados
    return True, dados


def _enviar_texto(para, corpo, janela_aberta=True):
    """Texto livre — só dentro da janela de 24h. Fora dela, não envia
    nada e registra (o aviso ao admin usa template, não este caminho)."""
    if not janela_aberta:
        current_app.logger.warning(
            "whatsapp: texto livre fora da janela de 24h — não enviado."
        )
        return False, {"erro": "Fora da janela de 24h."}
    return _enviar({
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": para,
        "type": "text",
        "text": {"body": corpo, "preview_url": True},
    })


def _enviar_template(para, nome_template, parametros, idioma="pt_BR"):
    """Mensagem de template (vale fora da janela de 24h). Os parâmetros
    vão na ordem dos {{1}}, {{2}}, {{3}} do template aprovado."""
    return _enviar({
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": para,
        "type": "template",
        "template": {
            "name": nome_template,
            "language": {"code": idioma},
            "components": [{
                "type": "body",
                "parameters": [
                    {"type": "text", "text": (p or "")[:200]}
                    for p in parametros
                ],
            }],
        },
    })


def _janela_aberta(ultima_mensagem_em):
    """True se a última mensagem do usuário foi há menos de 24h.

    No webhook, a resposta responde a uma mensagem que acabou de
    chegar — a janela está aberta por definição. Este helper existe
    para qualquer envio que não responda a uma mensagem recebida.
    """
    if not ultima_mensagem_em:
        return True
    ultima = ultima_mensagem_em
    if ultima.tzinfo is None:
        ultima = ultima.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - ultima <= timedelta(hours=JANELA_HORAS)


# ============================================================================
# Assinatura do webhook (HMAC-SHA256 do corpo cru, app secret)
# ============================================================================
def _assinatura_valida(raw, assinatura):
    segredo = _env("WHATSAPP_APP_SECRET")
    if not segredo:
        return False
    if not assinatura or not assinatura.startswith("sha256="):
        return False
    esperado = "sha256=" + hmac.new(
        segredo.encode("utf-8"), raw, hashlib.sha256
    ).hexdigest()
    try:
        return hmac.compare_digest(esperado, assinatura)
    except Exception:
        return False


# ============================================================================
# Conversa (estado por telefone)
# ============================================================================
def _carregar_conversa(cur, telefone):
    cur.execute(
        "SELECT telefone, estado, dados, ultima_mensagem_em "
        "FROM public.whatsapp_conversas WHERE telefone = %s",
        (telefone,),
    )
    row = cur.fetchone()
    if not row:
        return None
    conversa = dict(row)
    dados = conversa.get("dados") or {}
    if isinstance(dados, str):
        try:
            dados = json.loads(dados)
        except Exception:
            dados = {}
    conversa["dados"] = dados
    return conversa


def _salvar_conversa(cur, telefone, estado, dados, ultima_msg_id=None):
    dados = dict(dados or {})
    if ultima_msg_id:
        dados["ultimo_msg_id"] = ultima_msg_id
    cur.execute(
        """INSERT INTO public.whatsapp_conversas
               (telefone, estado, dados, ultima_mensagem_em, atualizado_em)
           VALUES (%s, %s, %s::jsonb, now(), now())
           ON CONFLICT (telefone) DO UPDATE SET
               estado = EXCLUDED.estado,
               dados = EXCLUDED.dados,
               ultima_mensagem_em = EXCLUDED.ultima_mensagem_em,
               atualizado_em = now()""",
        (telefone, estado, json.dumps(dados)),
    )


def _reset_fluxo(dados):
    """Recomeça o roteiro mantendo o histórico (lead_id, aviso)."""
    for campo in ("necessidade", "horario", "nome", "empresa", "sem_entender"):
        dados.pop(campo, None)
    dados["aguardando_humano"] = False
    return dados


# ============================================================================
# Intenções (normalização sem acento + palavras, sem substring solta:
# "oi" não pode casar dentro de "coisa")
# ============================================================================
def _normalizar(texto):
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip()


def _intencao(texto):
    t = _normalizar(texto)
    palavras = set(t.split())
    if (
        "falar com o leandro" in t
        or "falar com leandro" in t
        or "quero falar" in t
        or "me liga" in t
        or "me ligue" in t
        or "ligar para mim" in t
        or palavras & {"atendente", "humano", "atendimento"}
    ):
        return "HUMANO"
    if (
        palavras & {"preco", "valor", "custa", "gratis", "antecipado",
                    "mensalidade", "assinatura"}
        or any(p.startswith("plano") for p in palavras)
        or "quanto custa" in t
    ):
        return "PLANOS"
    if (
        "diagnostico" in palavras
        or "o que e" in t
        or "como funciona" in t
        or "o que cobre" in t
        or "o que faz" in t
        or "sobre o edras" in t
    ):
        return "SOBRE"
    if (
        palavras & {"oi", "ola", "menu", "inicio"}
        or "bom dia" in t
        or "boa tarde" in t
        or "boa noite" in t
        or "comecar" in t
    ):
        return "SAUDACAO"
    return None


def _parece_necessidade(texto):
    """Texto livre que parece uma necessidade (e não gibberish): duas ou
    mais palavras, texto longo, ou verbo de pedido."""
    t = _normalizar(texto)
    palavras = t.split()
    if len(palavras) >= 2 or len(t) >= 12:
        return True
    return bool(set(palavras) & {"ajuda", "preciso", "quero", "precisando"})


# ============================================================================
# Lead (mesma tabela e colunas do lead do site)
# ============================================================================
def _coluna_dados_completos(cur):
    cur.execute(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = 'leads_site' "
        "AND column_name = 'dados_completos'"
    )
    return cur.fetchone() is not None


def _salvar_lead(cur, telefone, nome, empresa, necessidade, horario,
                 aguardando_humano=False):
    """Insere em leads_site com origem WHATSAPP, status NOVO — o admin
    vê o lead na mesma lista dos leads do site. O WhatsApp não tem
    e-mail: usa um placeholder explícito (sem-email) — o número de
    WhatsApp é o contato real. lgpd_aceite FALSE: no chat não há
    checkbox de aceite; os dados foram fornecidos na conversa."""
    email = f"whatsapp+{telefone}@sem-email.edras360"
    interesse = (
        f"Necessidade: {necessidade} | "
        f"Melhor horário para ligar: {horario}"
    )
    dados_bot = {
        "whatsapp_bot": {
            "necessidade": necessidade,
            "horario_preferido": horario,
            "telefone": telefone,
            "aguardando_humano": aguardando_humano,
        }
    }
    if _coluna_dados_completos(cur):
        cur.execute(
            """INSERT INTO public.leads_site
                   (nome, email, whatsapp, empresa, segmento,
                    faturamento_faixa, interesse, origem, status,
                    lgpd_aceite, dados_completos)
               VALUES (%s, %s, %s, %s, '', 'NAO_INFORMADO', %s,
                       'WHATSAPP', 'NOVO', FALSE, %s::jsonb)
               RETURNING id""",
            (nome, email, telefone, empresa, interesse,
             json.dumps(dados_bot)),
        )
    else:
        cur.execute(
            """INSERT INTO public.leads_site
                   (nome, email, whatsapp, empresa, segmento,
                    faturamento_faixa, interesse, origem, status,
                    lgpd_aceite)
               VALUES (%s, %s, %s, %s, '', 'NAO_INFORMADO', %s,
                       'WHATSAPP', 'NOVO', FALSE)
               RETURNING id""",
            (nome, email, telefone, empresa, interesse),
        )
    return cur.fetchone()["id"]


# ============================================================================
# Aviso ao admin (template da Meta — vale fora da janela de 24h)
# ============================================================================
def _notificar_admin(cur, telefone_lead, nome, necessidade, horario,
                     numero_bot=None):
    """Envia o template ao número do admin (WHATSAPP_ADMIN_PHONE).

    O número do admin vem SÓ da variável — nunca hardcode. O bot roda
    no 98486-5913 e avisa o 99694-4260 (documentado); se a variável
    não estiver configurada, ou não houver template, nada é enviado e
    o motivo fica registrado na conversa. Sem dados do lead (sem nome
    nem necessidade), também não há o que avisar.
    Devolve {"enviada": bool, "motivo": str, ...}."""
    admin = _so_digitos(_env("WHATSAPP_ADMIN_PHONE"))
    template = _env("WHATSAPP_ADMIN_TEMPLATE")
    if not admin:
        return {"enviada": False,
                "motivo": "sem WHATSAPP_ADMIN_PHONE configurado"}
    if not template:
        return {"enviada": False,
                "motivo": "sem WHATSAPP_ADMIN_TEMPLATE configurado"}
    if admin == _so_digitos(telefone_lead):
        return {"enviada": False,
                "motivo": "o remetente é o próprio admin"}
    if numero_bot and admin == _so_digitos(numero_bot):
        return {"enviada": False,
                "motivo": "o admin é o próprio número do bot"}
    if not nome and not necessidade:
        return {"enviada": False, "motivo": "sem dados do lead"}
    params = [
        nome or "não informado",
        necessidade or "não informada",
        horario or "não informado",
    ]
    ok, resp = _enviar_template(
        admin, template, params,
        idioma=_env("WHATSAPP_ADMIN_TEMPLATE_LANG") or "pt_BR",
    )
    if ok:
        return {"enviada": True, "template": template,
                "message_id": ((resp or {}).get("messages") or [{}])[0].get("id")}
    return {"enviada": False,
            "motivo": f"Meta recusou o envio: {resp}"}


# ============================================================================
# Roteiro
# ============================================================================
def _pergunta_pendente(estado):
    return {
        ESTADO_NECESSIDADE: PERGUNTA_NECESSIDADE,
        ESTADO_HORARIO: PERGUNTA_HORARIO,
        ESTADO_NOME: PERGUNTA_NOME,
        ESTADO_EMPRESA: PERGUNTA_EMPRESA,
    }.get(estado, PERGUNTA_NECESSIDADE)


def _concluir(cur, telefone, conversa, aguardando_humano=False,
              numero_bot=None):
    """Salva o lead e avisa o admin. Atualiza conversa["estado"] e
    devolve (estado_final, lead_id)."""
    dados = conversa["dados"]
    nome = (dados.get("nome") or "").strip()
    empresa = (dados.get("empresa") or "").strip()
    necessidade = (dados.get("necessidade") or "").strip()
    horario = (dados.get("horario") or "").strip()
    lead_id = None
    try:
        lead_id = _salvar_lead(
            cur, telefone, nome or "Não informado", empresa,
            necessidade or "não informada", horario or "não informado",
            aguardando_humano=aguardando_humano,
        )
    except Exception as e:
        current_app.logger.warning(f"whatsapp: salvar lead falhou: {e}")
    dados["lead_id"] = lead_id
    dados["aguardando_humano"] = aguardando_humano
    estado = ESTADO_HUMANO if aguardando_humano else ESTADO_CONCLUIDO
    resultado = _notificar_admin(
        cur, telefone, nome, necessidade, horario,
        numero_bot=numero_bot,
    )
    dados["notificacao_admin"] = resultado
    # Aviso de novo lead também pelas notificações configuradas
    # (só admin que optou; best-effort, deduplicado por lead).
    if lead_id:
        try:
            from services.notificacoes import notificar_admins_novo_lead
            notificar_admins_novo_lead(lead_id, nome, empresa, "WhatsApp")
        except Exception:
            pass
    conversa["estado"] = estado
    return estado, lead_id


def _handoff(cur, telefone, conversa, texto_resposta, numero_bot=None):
    """Passa para o humano: salva o que já foi coletado (se houver),
    marca aguardando_humano e avisa o admin. Atualiza
    conversa["estado"] (o chamador persiste a conversa depois)."""
    dados = conversa["dados"]
    tem_algo = bool((dados.get("nome") or "").strip()
                    or (dados.get("necessidade") or "").strip())
    if tem_algo:
        estado, _ = _concluir(cur, telefone, conversa,
                              aguardando_humano=True,
                              numero_bot=numero_bot)
    else:
        dados["aguardando_humano"] = True
        dados["notificacao_admin"] = {
            "enviada": False, "motivo": "sem dados do lead"}
        estado = ESTADO_HUMANO
    conversa["estado"] = estado
    _salvar_conversa(cur, telefone, estado, dados)
    return texto_resposta


def _processar_texto(cur, telefone, texto, conversa, numero_bot=None):
    """Um turno da conversa. Devolve a resposta (ou None). Atualiza o
    estado na conversa (o chamador persiste)."""
    dados = conversa["dados"]
    estado = conversa["estado"]
    agora = datetime.now(timezone.utc)
    ultima = conversa.get("ultima_mensagem_em")
    if ultima is not None:
        if ultima.tzinfo is None:
            ultima = ultima.replace(tzinfo=timezone.utc)
        if (agora - ultima > timedelta(minutes=INATIVIDADE_MINUTOS)
                and estado not in (ESTADO_INICIO, ESTADO_CONCLUIDO,
                                   ESTADO_HUMANO)):
            # Inatividade: o roteiro recomeça com a saudação — a
            # mensagem que acordou a conversa não vira resposta.
            dados = _reset_fluxo(dados)
            conversa["estado"] = ESTADO_NECESSIDADE
            return MSG_SAUDACAO
    if estado == ESTADO_CONCLUIDO:
        dados = _reset_fluxo(dados)
        estado = ESTADO_INICIO
    if estado == ESTADO_HUMANO:
        return MSG_HUMANO

    intencao = _intencao(texto)
    if intencao == "HUMANO":
        return _handoff(cur, telefone, conversa, MSG_HUMANO,
                        numero_bot=numero_bot)

    def responder_info(corpo, estado_atual):
        """Responde a dúvida e repete a pergunta pendente."""
        return corpo + "\n\n" + _pergunta_pendente(estado_atual)

    # --- meio do roteiro (a resposta é texto livre) -------------------
    if estado in (ESTADO_NECESSIDADE, ESTADO_HORARIO,
                  ESTADO_NOME, ESTADO_EMPRESA):
        if intencao == "PLANOS":
            return responder_info(MSG_PLANOS, estado)
        if intencao == "SOBRE":
            return responder_info(MSG_SOBRE, estado)
        limpo = (texto or "").strip()
        if estado == ESTADO_NECESSIDADE:
            if not limpo:
                return PERGUNTA_NECESSIDADE
            dados["necessidade"] = limpo[:500]
            dados["sem_entender"] = 0
            conversa["estado"] = ESTADO_HORARIO
            return PERGUNTA_HORARIO
        if estado == ESTADO_HORARIO:
            if not limpo:
                return PERGUNTA_HORARIO
            dados["horario"] = limpo[:200]
            dados["sem_entender"] = 0
            conversa["estado"] = ESTADO_NOME
            return PERGUNTA_NOME
        if estado == ESTADO_NOME:
            if len(limpo) < 2:
                return "Pode me dizer o seu nome?"
            dados["nome"] = limpo[:160]
            dados["sem_entender"] = 0
            conversa["estado"] = ESTADO_EMPRESA
            return PERGUNTA_EMPRESA
        # ESTADO_EMPRESA
        if len(limpo) < 2:
            return "Pode me dizer o nome da empresa?"
        dados["empresa"] = limpo[:160]
        dados["sem_entender"] = 0
        try:
            estado_final, _ = _concluir(cur, telefone, conversa,
                                        numero_bot=numero_bot)
        except Exception as e:
            current_app.logger.warning(f"whatsapp: concluir falhou: {e}")
            return _handoff(cur, telefone, conversa, MSG_HUMANO,
                            numero_bot=numero_bot)
        conversa["estado"] = estado_final
        return (
            f"Pronto, {dados['nome']}! Anotei sua necessidade "
            f"({dados['necessidade']}) e o melhor horário para o "
            f"Leandro ligar ({dados['horario']}). O Leandro te liga "
            f"nesse horário — e já chega sabendo o que você precisa. "
            f"Se precisar de algo antes, é só chamar aqui."
        )

    # --- início (INICIO): saudação, dúvidas ou a necessidade direta ---
    if intencao == "PLANOS":
        conversa["estado"] = ESTADO_NECESSIDADE
        dados["sem_entender"] = 0
        return MSG_PLANOS + "\n\n" + PERGUNTA_NECESSIDADE
    if intencao == "SOBRE":
        conversa["estado"] = ESTADO_NECESSIDADE
        dados["sem_entender"] = 0
        return MSG_SOBRE + "\n\n" + PERGUNTA_NECESSIDADE
    if intencao == "SAUDACAO" or not (texto or "").strip():
        conversa["estado"] = ESTADO_NECESSIDADE
        dados["sem_entender"] = 0
        return MSG_SAUDACAO
    if _parece_necessidade(texto):
        dados["necessidade"] = (texto or "").strip()[:500]
        dados["sem_entender"] = 0
        conversa["estado"] = ESTADO_HORARIO
        return PERGUNTA_HORARIO
    sem_entender = int(dados.get("sem_entender") or 0) + 1
    dados["sem_entender"] = sem_entender
    if sem_entender >= 2:
        return _handoff(cur, telefone, conversa, MSG_HUMANO_2,
                        numero_bot=numero_bot)
    return MSG_NAO_ENTENDI


def _processar_payload(cur, payload):
    """Percorre entry[].changes[].value: ignora status e ecos do próprio
    número; processa mensagens de texto (e pede texto p/ mídia)."""
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            meta = value.get("metadata") or {}
            numero_bot = _so_digitos(meta.get("display_phone_number") or "")
            for msg in value.get("messages") or []:
                telefone = _so_digitos(msg.get("from") or "")
                if not telefone:
                    continue
                if numero_bot and telefone == numero_bot:
                    continue  # eco do próprio número
                msg_id = msg.get("id") or ""
                conversa = _carregar_conversa(cur, telefone)
                if conversa is None:
                    conversa = {"telefone": telefone, "estado": ESTADO_INICIO,
                               "dados": {}, "ultima_mensagem_em": None}
                if msg_id and conversa["dados"].get("ultimo_msg_id") == msg_id:
                    continue  # entrega duplicada da Meta
                tipo = msg.get("type") or ""
                if tipo == "text":
                    texto = ((msg.get("text") or {}).get("body") or "")
                    try:
                        resposta = _processar_texto(
                            cur, telefone, texto, conversa,
                            numero_bot=numero_bot)
                    except Exception as e:
                        current_app.logger.warning(
                            f"whatsapp: processar texto falhou: {e}")
                        resposta = None
                else:
                    resposta = MSG_TEXTO_PEDIDO
                _salvar_conversa(cur, telefone, conversa["estado"],
                                 conversa["dados"], ultima_msg_id=msg_id)
                if resposta:
                    _enviar_texto(telefone, resposta, janela_aberta=True)


# ============================================================================
# Webhook: verificação (GET) e recebimento (POST)
# DESTAQUE SERVERLESS (na prática): processamento sob demanda por
# evento — nada roda esperando; a mensagem da Meta chega, acorda o
# serviço web no Render e é processada na hora. Não é FaaS formal
# (sem AWS Lambda); ver docs/ARQUITETURA.md, seção Serverless.
# ============================================================================
@whatsapp_bp.route("/api/whatsapp/webhook", methods=["GET", "OPTIONS"])
def webhook_get():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    token = _env("WHATSAPP_VERIFY_TOKEN")
    if not token:
        return jsonify(
            {"erro": "Webhook do WhatsApp não configurado "
                     "(WHATSAPP_VERIFY_TOKEN)."}), 503
    mode = request.args.get("hub.mode", "")
    verify = request.args.get("hub.verify_token", "")
    challenge = request.args.get("hub.challenge", "")
    if mode == "subscribe" and verify == token and challenge:
        return challenge, 200, {"Content-Type": "text/plain"}
    return jsonify({"erro": "Verificação do webhook recusada."}), 403


@whatsapp_bp.route("/api/whatsapp/webhook", methods=["POST", "OPTIONS"])
def webhook_post():
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    if not _env("WHATSAPP_APP_SECRET"):
        return jsonify(
            {"erro": "Webhook do WhatsApp não configurado "
                     "(WHATSAPP_APP_SECRET)."}), 503
    raw = request.get_data()
    if not _assinatura_valida(raw, request.headers.get(
            "X-Hub-Signature-256", "")):
        return jsonify({"erro": "Assinatura inválida."}), 403
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        return jsonify({"ok": True}), 200
    try:
        with get_db() as conn, conn.cursor() as cur:
            _garantir_tabela(cur)
            _processar_payload(cur, payload)
            conn.commit()
    except RuntimeError:
        current_app.logger.warning("whatsapp: banco indisponível.")
    except Exception as e:
        current_app.logger.warning(f"whatsapp: processar payload falhou: {e}")
    # Sempre 200 depois da assinatura: a Meta retenta por dias se não
    # responder, e a resposta ao usuário já foi (ou não) enviada.
    return jsonify({"ok": True}), 200
