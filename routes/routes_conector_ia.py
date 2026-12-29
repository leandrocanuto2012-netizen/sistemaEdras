"""Blueprint EDRAS 360° — Conector para integrar IAs e ferramentas.

O cliente (ou o admin, para uma empresa) gera uma chave de API
própria, com nome e escopos somente leitura, para uma ferramenta de
IA/externa ler o diagnóstico e o relatório DA PRÓPRIA EMPRESA:

    GET /api/conector-ia/v1/diagnostico   (escopo diagnostico:ler)
    GET /api/conector-ia/v1/relatorio     (escopo relatorio:ler)
    GET /api/conector-ia/v1/quem-sou      (qualquer chave válida)
    Header: X-API-Key: edras_live_...   (ou Authorization: Bearer ...)

Gestão (sessão logada, nunca a própria chave de API):
    POST /api/conector-ia/chaves                 gera (mostrada 1 vez)
    GET  /api/conector-ia/chaves                 lista os conectores
    POST /api/conector-ia/chaves/<id>/revogar    revoga um (na hora)
    POST /api/conector-ia/chaves/revogar-todas   revoga todos (na hora)
    GET  /api/conector-ia/auditoria              uso + gestão auditados
    GET  /api/conector-ia/meu-acesso             o que EU posso fazer
    GET  /api/conector-ia/usuarios               usuários + liberações
    POST /api/conector-ia/usuarios/<id>/liberacao          libera/atualiza
    POST /api/conector-ia/usuarios/<id>/liberacao/revogar  revoga o usuário
    GET  /api/conector-ia/openapi.json           OpenAPI (público, sem segredo)

Webhooks de saída (mesma sessão de gestão, permissão pode_webhooks):
    POST /api/conector-ia/webhooks               cadastra URL (segredo 1 vez)
    GET  /api/conector-ia/webhooks               lista (URL mascarada)
    POST /api/conector-ia/webhooks/<id>/revogar  revoga um (corta pendentes)
    POST /api/conector-ia/webhooks/revogar-todos revoga todos (idem)
    POST /api/conector-ia/webhooks/<id>/teste    enfileira webhook.teste
    GET  /api/conector-ia/webhooks/<id>/entregas estado das entregas
    POST /api/conector-ia/webhooks/processar     varre+entrega (responsável)
  Eventos reais: diagnostico.gerado (recalcular 360),
  assinatura.vencendo (<=7 dias) e assinatura.vencida (varredura
  periódica do worker sobre public.assinaturas, com dedup). Ponte
  autorizada/revogada NÃO é evento: a autorização acontece no
  LcA-ERP e o EDRAS só consulta o estado sob demanda — sem gancho
  de transição confiável, o evento seria inventado/atrasado.
  Assinatura HMAC-SHA256 no header X-EDRAS-Assinatura (t=...,v1=...)
  sobre "<timestamp>.<corpo>"; o segredo é mostrado uma vez e fica
  só como hash — a chave de assinatura é o próprio hash SHA-256 do
  segredo (o receptor deriva igual a partir do segredo dele).
  Anti-SSRF: só HTTPS público porta 443, DNS validado (todos os IPs
  globais) no cadastro e de novo na entrega, conexão pinada no IP
  validado (anti-rebinding, SNI/certificado pelo hostname),
  redirect NÃO é seguido, timeout curto e resposta limitada.
  Fila persistida com retry/backoff e teto; revogar cancela as
  entregas pendentes na hora. Payload mínimo, sem dado pessoal.

Acesso por funcionário/usuário da empresa:
  - Admin global (ADMIN/SUPERADMIN/CONSULTOR) e o responsável da
    empresa (perfil ADMIN_CLIENTE, o usuário criado no cadastro)
    têm acesso total aos conectores da empresa.
  - Qualquer outro usuário da empresa (ex.: GESTOR) só acessa se o
    responsável/admin liberar, por usuário: pode_gerar, pode_usar
    (as chaves dele funcionam na ferramenta), pode_ler (ver os
    conectores/auditoria DELE), pode_revogar (um, dos dele),
    pode_revogar_todas (todos os DELE) e escopos_teto (teto de
    escopos que ele pode gerar/usar). Sem liberação ativa, toda
    rota de gestão responde 403 claro — checado no servidor a
    cada chamada, nunca só escondendo a tela.
  - Revogar a liberação corta na hora: as chaves ativas daquele
    usuário são revogadas na mesma operação (regra segura) e a
    próxima chamada da ferramenta recebe 401. Reduzir o teto ou
    tirar pode_usar também vale na hora no uso da chave (403),
    sem revogá-la. Funcionário nunca vê/revoga chave de outro
    usuário nem libera ninguém — só responsável/admin liberam.
  - Limite honesto do modelo atual: o EDRAS tem usuários por
    empresa (public.usuarios, perfil GESTOR previsto), mas ainda
    não tem tela/rota para CADASTRAR funcionário novo — a
    liberação vale para os usuários que já existem na empresa.

Desenho seguro (LGPD):
  - A chave é mostrada UMA vez, na criação. No banco fica só o hash
    SHA-256 (a chave tem entropia alta; o hash não volta à chave) e
    um prefixo curto para o usuário reconhecer o conector na lista.
  - Escopo somente leitura e só da empresa dona da chave: o
    empresa_id vem da chave, nunca de parâmetro — ferramenta nenhuma
    lê outra empresa, e a resposta não traz CNPJ, e-mail, senhas nem
    dados pessoais desnecessários.
  - Sem chave/chave inválida/revogada/expirada = 401; chave válida
    sem o escopo do endpoint = 403. Revogar (um ou todos) corta na
    hora: a próxima chamada já recebe 401.
  - Auditoria em public.conector_ia_auditoria: quando, conector,
    endpoint/evento, escopo, resultado e quem fez (na gestão) — a
    chave em si NUNCA é registrada. Tentativas com chave inexistente
    vão só para o log do servidor (não enchem a tabela).
  - Tabelas criadas sozinhas na primeira utilização (padrão do repo;
    DDL espelhado em sql/11-conector-ia.sql). Sem migração manual.
  - Limites: no máximo 10 conectores ativos por empresa, expiração
    de 1 a 730 dias (padrão 365) e teto simples de chamadas por
    minuto por chave (429), em memória por processo.
  - Nenhuma chave global: segredos de ambiente (PONTE_EDRAS_SECRET
    etc.) não são usados nem expostos aqui.

Guia completo (inclusive como verificar a assinatura do webhook):
docs/CONECTOR_IA.md.
"""

import hashlib
import hmac
import http.client
import ipaddress
import json
import logging
import re
import secrets
import socket
import ssl
import threading
import time
from datetime import datetime, timedelta, timezone
from functools import wraps
from urllib.parse import urlsplit, urlunsplit

from flask import Blueprint, current_app, has_app_context, jsonify, request, session

logger = logging.getLogger(__name__)

conector_ia_bp = Blueprint("conector_ia", __name__)

ROLES_ADM = {"ADMIN", "SUPERADMIN", "CONSULTOR"}
# Responsável da empresa-cliente: o usuário criado no cadastro.
# Tem acesso total aos conectores da PRÓPRIA empresa e libera os
# demais usuários. Qualquer outro perfil (GESTOR, CLIENTE genérico
# de sessão sem papel etc.) precisa de liberação explícita.
ROLES_RESPONSAVEL = {"ADMIN_CLIENTE"}
PERMISSOES = ("pode_gerar", "pode_usar", "pode_ler",
              "pode_revogar", "pode_revogar_todas", "pode_webhooks")
ESCOPOS_VALIDOS = {"diagnostico:ler", "relatorio:ler"}
MAX_CHAVES_ATIVAS = 10
EXPIRACAO_PADRAO_DIAS = 365
EXPIRACAO_MAX_DIAS = 730
LIMITE_POR_MINUTO = 300

# Webhooks de saída: só eventos com gancho real no EDRAS.
EVENTOS_WEBHOOK = {
    "diagnostico.gerado": "Diagnóstico 360° recalculado/gerado",
    "assinatura.vencendo": "Assinatura vence em até 7 dias",
    "assinatura.vencida": "Assinatura vencida (últimos 30 dias)",
}
EVENTO_TESTE_WEBHOOK = "webhook.teste"
MAX_WEBHOOKS_ATIVOS = 10
MAX_ENTREGAS_PENDENTES_EMPRESA = 200
MAX_TENTATIVAS_WEBHOOK = 5
BACKOFF_WEBHOOK_SEGUNDOS = (60, 300, 1800, 7200)  # teto no último
TIMEOUT_WEBHOOK_SEGUNDOS = 5
LIMITE_RESPOSTA_WEBHOOK_BYTES = 8192
JANELA_ASSINATURA_VENCENDO_DIAS = 7
JANELA_ASSINATURA_VENCIDA_DIAS = 30

DDL = """
CREATE TABLE IF NOT EXISTS public.conector_ia_chaves (
    id TEXT PRIMARY KEY,
    empresa_id TEXT NOT NULL,
    usuario_id TEXT,
    nome TEXT NOT NULL,
    prefixo TEXT NOT NULL,
    chave_hash TEXT NOT NULL UNIQUE,
    escopos TEXT NOT NULL,
    criada_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    expira_em TIMESTAMPTZ,
    revogada_em TIMESTAMPTZ,
    revogada_por TEXT,
    ultimo_uso_em TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_conector_ia_chaves_empresa
    ON public.conector_ia_chaves (empresa_id);
CREATE TABLE IF NOT EXISTS public.conector_ia_auditoria (
    id BIGSERIAL PRIMARY KEY,
    chave_id TEXT,
    empresa_id TEXT,
    evento TEXT NOT NULL,
    escopo TEXT,
    resultado TEXT NOT NULL,
    status_http INT,
    ator TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_conector_ia_auditoria_empresa
    ON public.conector_ia_auditoria (empresa_id, id DESC);
ALTER TABLE public.conector_ia_auditoria
    ADD COLUMN IF NOT EXISTS usuario_id TEXT;
CREATE TABLE IF NOT EXISTS public.conector_ia_liberacoes (
    empresa_id TEXT NOT NULL,
    usuario_id TEXT NOT NULL,
    pode_gerar BOOLEAN NOT NULL DEFAULT FALSE,
    pode_usar BOOLEAN NOT NULL DEFAULT FALSE,
    pode_ler BOOLEAN NOT NULL DEFAULT FALSE,
    pode_revogar BOOLEAN NOT NULL DEFAULT FALSE,
    pode_revogar_todas BOOLEAN NOT NULL DEFAULT FALSE,
    escopos_teto TEXT NOT NULL DEFAULT '',
    liberado_por TEXT,
    liberado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    revogado_em TIMESTAMPTZ,
    revogado_por TEXT,
    PRIMARY KEY (empresa_id, usuario_id)
);
ALTER TABLE public.conector_ia_liberacoes
    ADD COLUMN IF NOT EXISTS pode_webhooks BOOLEAN NOT NULL DEFAULT FALSE;
CREATE TABLE IF NOT EXISTS public.conector_ia_webhooks (
    id TEXT PRIMARY KEY,
    empresa_id TEXT NOT NULL,
    usuario_id TEXT,
    nome TEXT NOT NULL,
    url TEXT NOT NULL,
    segredo_hash TEXT NOT NULL,
    prefixo TEXT NOT NULL,
    eventos TEXT NOT NULL,
    criada_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    revogada_em TIMESTAMPTZ,
    revogada_por TEXT,
    ultimo_envio_em TIMESTAMPTZ,
    ultimo_status TEXT
);
CREATE INDEX IF NOT EXISTS idx_conector_ia_webhooks_empresa
    ON public.conector_ia_webhooks (empresa_id);
CREATE TABLE IF NOT EXISTS public.conector_ia_webhook_entregas (
    id TEXT PRIMARY KEY,
    webhook_id TEXT NOT NULL,
    empresa_id TEXT NOT NULL,
    evento TEXT NOT NULL,
    payload TEXT NOT NULL,
    dedup_chave TEXT UNIQUE,
    estado TEXT NOT NULL DEFAULT 'pendente',
    tentativas INT NOT NULL DEFAULT 0,
    proxima_tentativa_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    ultimo_status_http INT,
    ultimo_erro TEXT,
    criada_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizada_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    entregue_em TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_conector_ia_entregas_fila
    ON public.conector_ia_webhook_entregas (estado, proxima_tentativa_em);
CREATE INDEX IF NOT EXISTS idx_conector_ia_entregas_webhook
    ON public.conector_ia_webhook_entregas (webhook_id, criada_em DESC);
"""

COLUNAS_LIBERACAO = ("empresa_id, usuario_id, pode_gerar, pode_usar, "
                     "pode_ler, pode_revogar, pode_revogar_todas, "
                     "pode_webhooks, escopos_teto, liberado_por, "
                     "liberado_em, atualizado_em, revogado_em, revogado_por")
COLUNAS_WEBHOOK = ("id, empresa_id, usuario_id, nome, url, segredo_hash, "
                   "prefixo, eventos, criada_em, revogada_em, "
                   "revogada_por, ultimo_envio_em, ultimo_status")
COLUNAS_ENTREGA = ("id, webhook_id, empresa_id, evento, payload, "
                   "dedup_chave, estado, tentativas, "
                   "proxima_tentativa_em, ultimo_status_http, "
                   "ultimo_erro, criada_em, atualizada_em, entregue_em")
COLUNAS_USUARIO = "id, empresa_id, nome, email, perfil, role, ativo"

COLUNAS_CHAVE = ("id, empresa_id, usuario_id, nome, prefixo, chave_hash, "
                 "escopos, criada_em, expira_em, revogada_em, "
                 "revogada_por, ultimo_uso_em")


# ---------------------------------------------------------------------------
# Utilidades puras (testáveis sem banco)
# ---------------------------------------------------------------------------

def gerar_chave():
    """Chave nova: edras_live_<prefixo>_<segredo>. Devolve (chave, prefixo)."""
    prefixo = secrets.token_hex(4)          # 8 hex, só identificação
    segredo = secrets.token_urlsafe(32)     # entropia alta
    return f"edras_live_{prefixo}_{segredo}", prefixo


def hash_chave(chave):
    return hashlib.sha256(str(chave).encode("utf-8")).hexdigest()


def validar_escopos(brutos):
    """Lista de escopos válida ou None. Só leitura, só os conhecidos."""
    if not isinstance(brutos, (list, tuple)) or not brutos:
        return None
    escopos = []
    for item in brutos:
        escopo = str(item or "").strip().lower()
        if escopo not in ESCOPOS_VALIDOS:
            return None
        if escopo not in escopos:
            escopos.append(escopo)
    return escopos or None


def validar_teto(brutos):
    """Teto de escopos do funcionário: lista válida (pode ser vazia).

    Vazia = ele não gera/usa escopo nenhum (ex.: só pode revogar).
    Devolve None se vier algo fora dos escopos conhecidos.
    """
    if brutos is None:
        return []
    if isinstance(brutos, (list, tuple)) and not brutos:
        return []
    return validar_escopos(brutos)


def escopos_no_teto(escopos, teto):
    """True se todos os escopos pedidos cabem no teto do usuário."""
    return set(escopos or []) <= set(teto or [])


def _lista_escopos(valor):
    if isinstance(valor, (list, tuple)):
        return [str(e) for e in valor if e]
    return [e for e in str(valor or "").split(",") if e]


def _para_datetime(valor):
    if valor is None or isinstance(valor, datetime):
        return valor
    try:
        dt = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def estado_chave(row, agora=None):
    """ativa | revogada | expirada — revogada ganha de expirada."""
    if row.get("revogada_em"):
        return "revogada"
    expira = _para_datetime(row.get("expira_em"))
    if expira and expira <= (agora or datetime.now(timezone.utc)):
        return "expirada"
    return "ativa"


def _iso(valor):
    dt = _para_datetime(valor)
    return dt.isoformat() if dt else None


def chave_publica(row, agora=None):
    """O que a tela lista — nunca o hash, nunca a chave."""
    return {
        "id": row.get("id"),
        "usuario_id": row.get("usuario_id"),
        "nome": row.get("nome"),
        "prefixo": row.get("prefixo"),
        "escopos": [e for e in str(row.get("escopos") or "").split(",") if e],
        "estado": estado_chave(row, agora),
        "criada_em": _iso(row.get("criada_em")),
        "expira_em": _iso(row.get("expira_em")),
        "revogada_em": _iso(row.get("revogada_em")),
        "revogada_por": row.get("revogada_por"),
        "ultimo_uso_em": _iso(row.get("ultimo_uso_em")),
    }


def liberacao_publica(row):
    """Liberação como a tela mostra — sem nenhum segredo."""
    if not row:
        return None
    return {
        "usuario_id": row.get("usuario_id"),
        "ativa": not row.get("revogado_em"),
        **{p: bool(row.get(p)) for p in PERMISSOES},
        "escopos_teto": _lista_escopos(row.get("escopos_teto")),
        "liberado_por": row.get("liberado_por"),
        "liberado_em": _iso(row.get("liberado_em")),
        "atualizado_em": _iso(row.get("atualizado_em")),
        "revogado_em": _iso(row.get("revogado_em")),
        "revogado_por": row.get("revogado_por"),
    }


def sanitizar_diagnostico(resultado, completo=False):
    """Diagnóstico/relatório sem CNPJ, e-mail, senhas ou numero_conta.

    `dados_demonstracao` vai junto sempre: a IA não pode tratar
    valor de demonstração como dado real da empresa.
    """
    empresa = resultado.get("empresa") or {}
    nivel = resultado.get("nivel_confianca") or {}
    corpo = {
        "ok": True,
        "empresa": {"nome": empresa.get("nome"),
                    "setor": empresa.get("setor")},
        "periodo": {"data_inicio": resultado.get("data_inicio"),
                    "data_fim": resultado.get("data_fim")},
        "dados_demonstracao": bool(resultado.get("dados_demonstracao")),
        "fontes_dados": resultado.get("fontes_dados") or {},
        "nivel_confianca": {
            "nivel": nivel.get("nivel"),
            "rotulo": nivel.get("rotulo"),
            "o_que_falta": nivel.get("o_que_falta") or [],
        },
        "score_geral": resultado.get("score_geral"),
        "scores_pilares": resultado.get("scores_pilares"),
        "margem_bruta_pct": resultado.get("margem_bruta"),
        "margem_operacional_pct": resultado.get("margem_operacional"),
        "margem_liquida_pct": resultado.get("margem_liquida"),
        "problemas": [
            {k: p.get(k) for k in ("codigo", "pilar", "severidade",
                                    "titulo", "descricao", "acao", "prazo")}
            for p in (resultado.get("problemas") or [])
            if isinstance(p, dict)
        ],
        "gerado_em": datetime.now(timezone.utc).isoformat(),
    }
    if completo:
        corpo.update({
            "receita_bruta": resultado.get("receita_bruta"),
            "lucro_liquido": resultado.get("lucro_liquido"),
            "ecac": resultado.get("ecac"),
            "open_finance": resultado.get("open_finance"),
            "historico_meses": resultado.get("historico_meses"),
            "historico_receitas": resultado.get("historico_receitas"),
            "historico_custos": resultado.get("historico_custos"),
        })
    return corpo


# ---------------------------------------------------------------------------
# Infra (auth da sessão, banco, auditoria)
# ---------------------------------------------------------------------------

def login_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_fn = current_app.config.get("LOGIN_REQUIRED_API")
        if auth_fn:
            return auth_fn(fn)(*args, **kwargs)
        # Sem o padrão de auth do app, não libera (fail-closed).
        return jsonify({"erro": "Não autenticado", "status": 401}), 401
    return wrapper


def _ctx_usuario():
    ctx = getattr(request, "usuario_ctx", None) or {}
    if not ctx.get("usuario_id") and session.get("usuario_id"):
        ctx = {
            "usuario_id": session.get("usuario_id"),
            "empresa_id": session.get("empresa_id"),
            "email": session.get("email"),
            "role": session.get("role") or "CLIENTE",
        }
    return ctx


def _eh_admin(ctx):
    return (ctx.get("role") or "").upper() in ROLES_ADM


def _get_db():
    get_db = current_app.config.get("GET_DB")
    if not get_db:
        raise RuntimeError("GET_DB não configurado no app.")
    return get_db()


def _garantir_tabelas(cur):
    cur.execute(DDL)


def _auditar(cur, chave_id, empresa_id, evento, escopo, resultado,
             status_http, ator=None, usuario_id=None):
    """Registra uso/gestão/liberação — nunca a chave, nunca o hash.

    `ator` = quem fez; `usuario_id` = usuário dono da chave ou alvo
    da liberação (quando houver).
    """
    cur.execute(
        "INSERT INTO public.conector_ia_auditoria "
        "(chave_id, empresa_id, evento, escopo, resultado, status_http, "
        " ator, usuario_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (chave_id, empresa_id, evento, escopo, resultado, status_http,
         ator, str(usuario_id) if usuario_id else None),
    )


def _papel(ctx_ou_row):
    return str((ctx_ou_row or {}).get("role")
               or (ctx_ou_row or {}).get("perfil") or "").upper()


def _eh_responsavel(ctx):
    return _papel(ctx) in ROLES_RESPONSAVEL


def _buscar_usuario(cur, usuario_id):
    if not usuario_id:
        return None
    cur.execute(
        f"SELECT {COLUNAS_USUARIO} FROM public.usuarios "
        "WHERE id::text = %s LIMIT 1",
        (str(usuario_id),),
    )
    return cur.fetchone()


def _buscar_liberacao(cur, empresa_id, usuario_id):
    cur.execute(
        f"SELECT {COLUNAS_LIBERACAO} FROM public.conector_ia_liberacoes "
        "WHERE empresa_id = %s AND usuario_id = %s LIMIT 1",
        (str(empresa_id), str(usuario_id)),
    )
    return cur.fetchone()


def _acesso_gestao(cur, ctx, empresa_id):
    """O que este usuário pode fazer nos conectores desta empresa.

    Devolve dict {total, liberacao, permissoes, escopos_teto} ou
    None (sem liberação ativa = 403). Consultado no banco a CADA
    chamada: revogar a liberação corta a próxima chamada.
    Admin global e responsável da própria empresa têm total.
    """
    if _eh_admin(ctx) or (_eh_responsavel(ctx)
                          and str(ctx.get("empresa_id") or "") == str(empresa_id)):
        return {"total": True, "liberacao": None,
                "permissoes": {p: True for p in PERMISSOES},
                "escopos_teto": sorted(ESCOPOS_VALIDOS)}
    if str(ctx.get("empresa_id") or "") != str(empresa_id):
        return None
    liberacao = _buscar_liberacao(cur, empresa_id, ctx.get("usuario_id"))
    if not liberacao or liberacao.get("revogado_em"):
        return None
    return {"total": False, "liberacao": liberacao,
            "permissoes": {p: bool(liberacao.get(p)) for p in PERMISSOES},
            "escopos_teto": _lista_escopos(liberacao.get("escopos_teto"))}


def _ator(ctx):
    return ctx.get("email") or str(ctx.get("usuario_id") or "")


def _negado_sem_liberacao():
    return jsonify({
        "erro": "Você ainda não tem acesso ao conector de IA desta "
                "empresa. Peça ao responsável da empresa para liberar "
                "o seu usuário em Configurações > Conector IA & "
                "Ferramentas > Acesso de funcionários.",
        "codigo": "sem_liberacao_conector",
    }), 403


def _negado_sem_permissao(acao):
    return jsonify({
        "erro": f"O responsável da empresa não liberou esta ação para "
                f"o seu usuário ({acao}).",
        "codigo": "sem_permissao_conector",
        "acao": acao,
    }), 403


def _empresa_alvo(ctx, dados=None):
    """Empresa da gestão: a da sessão; admin pode indicar outra.

    Devolve (empresa_id, erro_resposta). Cliente pedindo outra
    empresa = 403; sem empresa nenhuma = 400 claro.
    """
    dados = dados or {}
    pedida = str(request.args.get("empresa_id")
                 or dados.get("empresa_id") or "").strip()
    propria = str(ctx.get("empresa_id") or "").strip()
    if pedida and pedida != propria:
        if not _eh_admin(ctx):
            return None, (jsonify({
                "erro": "Você só gerencia os conectores da sua empresa.",
                "codigo": "outra_empresa",
            }), 403)
        return pedida, None
    if propria:
        return propria, None
    if pedida and _eh_admin(ctx):
        return pedida, None
    return None, (jsonify({
        "erro": "Sua sessão não tem empresa vinculada. "
                "O administrador precisa indicar a empresa (empresa_id).",
        "codigo": "sem_empresa",
    }), 400)


def _erro_banco(acao, e):
    current_app.logger.warning(f"conector-ia {acao}: {e}")
    return jsonify({
        "erro": "Não foi possível concluir agora. Tente novamente mais tarde.",
        "codigo": "banco_indisponivel",
    }), 503


# ---------------------------------------------------------------------------
# Gestão dos conectores (sessão logada) + liberação por funcionário
# ---------------------------------------------------------------------------

def _checar_acesso(cur, ctx, empresa_id, permissao=None):
    """(acesso, erro_resposta) — audita a negação (sem a chave).

    Sem liberação ativa = 403 sem_liberacao_conector; liberado mas
    sem a permissão da ação = 403 sem_permissao_conector. Quem
    chama commita para persistir a auditoria da negação.
    """
    acesso = _acesso_gestao(cur, ctx, empresa_id)
    if acesso is None:
        _auditar(cur, None, empresa_id, "acesso_gestao_negado",
                 permissao, "negado:sem_liberacao", 403,
                 _ator(ctx), ctx.get("usuario_id"))
        return None, _negado_sem_liberacao()
    if permissao and not acesso["permissoes"].get(permissao):
        _auditar(cur, None, empresa_id, "acesso_gestao_negado",
                 permissao, f"negado:sem_permissao:{permissao}", 403,
                 _ator(ctx), ctx.get("usuario_id"))
        return None, _negado_sem_permissao(permissao)
    return acesso, None


@conector_ia_bp.route("/api/conector-ia/meu-acesso", methods=["GET", "OPTIONS"])
@login_required_api
def meu_acesso():
    """Só o próprio acesso (para a tela mostrar/esconder e avisar).

    Não devolve dado nenhum da empresa; as rotas de gestão seguem
    respondendo 403 para quem não foi liberado.
    """
    ctx = _ctx_usuario()
    empresa_id, erro = _empresa_alvo(ctx)
    if erro:
        return erro
    try:
        with _get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            acesso = _acesso_gestao(cur, ctx, empresa_id)
            conn.commit()
    except Exception as e:
        return _erro_banco("meu-acesso", e)
    if acesso is None:
        return jsonify({
            "ok": True, "liberado": False, "acesso_total": False,
            "pode_gerenciar_liberacoes": False,
            "permissoes": {p: False for p in PERMISSOES},
            "escopos_teto": [],
            "mensagem": "Sem liberação do responsável da empresa "
                        "para usar o conector de IA.",
        }), 200
    return jsonify({
        "ok": True, "liberado": True,
        "acesso_total": acesso["total"],
        "pode_gerenciar_liberacoes": acesso["total"],
        "permissoes": acesso["permissoes"],
        "escopos_teto": acesso["escopos_teto"],
    }), 200


@conector_ia_bp.route("/api/conector-ia/chaves", methods=["GET", "POST", "OPTIONS"])
@login_required_api
def chaves():
    ctx = _ctx_usuario()
    if request.method == "GET":
        empresa_id, erro = _empresa_alvo(ctx)
        if erro:
            return erro
        try:
            with _get_db() as conn, conn.cursor() as cur:
                _garantir_tabelas(cur)
                acesso, erro = _checar_acesso(cur, ctx, empresa_id, "pode_ler")
                if erro:
                    conn.commit()
                    return erro
                cur.execute(
                    f"SELECT {COLUNAS_CHAVE} FROM public.conector_ia_chaves "
                    "WHERE empresa_id = %s ORDER BY criada_em DESC",
                    (empresa_id,),
                )
                linhas = cur.fetchall()
                conn.commit()
        except Exception as e:
            return _erro_banco("listar", e)
        if not acesso["total"]:
            # Funcionário só vê os conectores vinculados a ele.
            linhas = [r for r in linhas
                      if str(r.get("usuario_id") or "") == str(ctx.get("usuario_id"))]
        return jsonify({
            "ok": True,
            "conectores": [chave_publica(r) for r in linhas],
            "escopos_disponiveis": acesso["escopos_teto"],
            "permissoes": acesso["permissoes"],
            "acesso_total": acesso["total"],
        }), 200

    # POST: gera um conector novo. A chave aparece só nesta resposta.
    dados = request.get_json(silent=True) or {}
    empresa_id, erro = _empresa_alvo(ctx, dados)
    if erro:
        return erro
    ator = _ator(ctx)
    try:
        with _get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            acesso, erro = _checar_acesso(cur, ctx, empresa_id, "pode_gerar")
            if erro:
                conn.commit()
                return erro
            nome = str(dados.get("nome") or "").strip()
            if not nome or len(nome) > 80:
                return jsonify({
                    "erro": "Dê um nome ao conector (ex.: \"ChatGPT da contabilidade\"), "
                            "com até 80 caracteres.",
                    "codigo": "nome_invalido",
                }), 400
            escopos = validar_escopos(dados.get("escopos"))
            if not escopos:
                return jsonify({
                    "erro": "Escolha ao menos um escopo válido: "
                            "diagnostico:ler e/ou relatorio:ler (somente leitura).",
                    "codigo": "escopos_invalidos",
                }), 400
            if not escopos_no_teto(escopos, acesso["escopos_teto"]):
                _auditar(cur, None, empresa_id, "conector_criacao_negada",
                         ",".join(escopos), "negado:acima_do_teto", 403,
                         ator, ctx.get("usuario_id"))
                conn.commit()
                return jsonify({
                    "erro": "Escopo acima do teto liberado para o seu "
                            "usuário (teto: "
                            + (", ".join(acesso["escopos_teto"]) or "nenhum")
                            + "). Peça ao responsável da empresa para ampliar.",
                    "codigo": "acima_do_teto",
                    "escopos_teto": acesso["escopos_teto"],
                }), 403
            expira_dias = dados.get("expira_dias", EXPIRACAO_PADRAO_DIAS)
            if isinstance(expira_dias, bool) or not isinstance(expira_dias, int) \
                    or not 1 <= expira_dias <= EXPIRACAO_MAX_DIAS:
                return jsonify({
                    "erro": f"expira_dias deve ser um número de 1 a {EXPIRACAO_MAX_DIAS}.",
                    "codigo": "expiracao_invalida",
                }), 400
            chave, prefixo = gerar_chave()
            chave_id = secrets.token_hex(16)
            expira_em = datetime.now(timezone.utc) + timedelta(days=expira_dias)
            cur.execute(
                f"SELECT {COLUNAS_CHAVE} FROM public.conector_ia_chaves "
                "WHERE empresa_id = %s",
                (empresa_id,),
            )
            ativas = [r for r in cur.fetchall()
                      if estado_chave(r) == "ativa"]
            if len(ativas) >= MAX_CHAVES_ATIVAS:
                return jsonify({
                    "erro": f"Limite de {MAX_CHAVES_ATIVAS} conectores ativos "
                            "por empresa. Revogue um antes de criar outro.",
                    "codigo": "limite_conectores",
                }), 409
            cur.execute(
                "INSERT INTO public.conector_ia_chaves "
                "(id, empresa_id, usuario_id, nome, prefixo, chave_hash, "
                " escopos, expira_em) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (chave_id, empresa_id, str(ctx.get("usuario_id") or "") or None,
                 nome, prefixo, hash_chave(chave), ",".join(escopos), expira_em),
            )
            _auditar(cur, chave_id, empresa_id, "conector_criado",
                     ",".join(escopos), "ok", 201, ator, ctx.get("usuario_id"))
            conn.commit()
    except Exception as e:
        return _erro_banco("criar", e)

    return jsonify({
        "ok": True,
        "conector": {
            "id": chave_id, "nome": nome, "prefixo": prefixo,
            "usuario_id": str(ctx.get("usuario_id") or "") or None,
            "escopos": escopos, "estado": "ativa",
            "expira_em": expira_em.isoformat(),
        },
        # Única vez que a chave aparece — depois, só o hash existe.
        "chave": chave,
        "aviso": "Copie a chave agora: ela é mostrada uma única vez e "
                 "não pode ser recuperada. Guarde-a na ferramenta de IA, "
                 "nunca em e-mail ou planilha compartilhada.",
    }), 201


def _revogar_cur(cur, empresa_id, ator, acesso, ctx, chave_id=None):
    """Revoga um conector ou todos os ativos no alcance do usuário.

    Acesso total: qualquer conector da empresa. Funcionário: só os
    vinculados a ele ("todos" = todos os DELE). Devolve
    (revogados, erro_resposta). Efeito imediato na próxima leitura.
    """
    if chave_id:
        cur.execute(
            f"SELECT {COLUNAS_CHAVE} FROM public.conector_ia_chaves "
            "WHERE id = %s LIMIT 1",
            (chave_id,),
        )
        row = cur.fetchone()
        if not row or str(row.get("empresa_id")) != str(empresa_id) \
                or (not acesso["total"]
                    and str(row.get("usuario_id") or "") != str(ctx.get("usuario_id"))):
            # Não confirma conector de outra empresa nem de outro usuário.
            return None, (jsonify({
                "erro": "Conector não encontrado.",
                "codigo": "nao_encontrado",
            }), 404)
        alvos = [row] if estado_chave(row) == "ativa" else []
    else:
        cur.execute(
            f"SELECT {COLUNAS_CHAVE} FROM public.conector_ia_chaves "
            "WHERE empresa_id = %s",
            (empresa_id,),
        )
        alvos = [r for r in cur.fetchall() if estado_chave(r) == "ativa"
                 and (acesso["total"]
                      or str(r.get("usuario_id") or "") == str(ctx.get("usuario_id")))]
    for alvo in alvos:
        cur.execute(
            "UPDATE public.conector_ia_chaves "
            "SET revogada_em = now(), revogada_por = %s WHERE id = %s",
            (ator, alvo["id"]),
        )
    evento = "conector_revogado" if chave_id else "conectores_revogados_todos"
    _auditar(cur, chave_id, empresa_id, evento, None,
             f"ok:{len(alvos)}", 200, ator, ctx.get("usuario_id"))
    return len(alvos), None


def _revogar_rota(chave_id, permissao):
    ctx = _ctx_usuario()
    dados = request.get_json(silent=True) or {}
    empresa_id, erro = _empresa_alvo(ctx, dados)
    if erro:
        return erro
    try:
        with _get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            acesso, erro = _checar_acesso(cur, ctx, empresa_id, permissao)
            if erro:
                conn.commit()
                return erro
            revogados, erro = _revogar_cur(
                cur, empresa_id, _ator(ctx), acesso, ctx, chave_id)
            conn.commit()
            if erro:
                return erro
    except Exception as e:
        return _erro_banco("revogar", e)
    return jsonify({
        "ok": True, "revogados": revogados,
        "mensagem": "Conector(es) revogado(s): a(s) chave(s) já não "
                    "funciona(m). Gere uma chave nova para reconectar.",
    }), 200


@conector_ia_bp.route("/api/conector-ia/chaves/revogar-todas",
                      methods=["POST", "OPTIONS"])
@login_required_api
def revogar_todas():
    return _revogar_rota(None, "pode_revogar_todas")


@conector_ia_bp.route("/api/conector-ia/chaves/<chave_id>/revogar",
                      methods=["POST", "DELETE", "OPTIONS"])
@login_required_api
def revogar_uma(chave_id):
    return _revogar_rota(chave_id, "pode_revogar")


@conector_ia_bp.route("/api/conector-ia/auditoria", methods=["GET", "OPTIONS"])
@login_required_api
def auditoria():
    ctx = _ctx_usuario()
    empresa_id, erro = _empresa_alvo(ctx)
    if erro:
        return erro
    try:
        with _get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            acesso, erro = _checar_acesso(cur, ctx, empresa_id, "pode_ler")
            if erro:
                conn.commit()
                return erro
            cur.execute(
                "SELECT id, chave_id, empresa_id, evento, escopo, resultado, "
                "status_http, ator, usuario_id, criado_em "
                "FROM public.conector_ia_auditoria "
                "WHERE empresa_id = %s ORDER BY id DESC LIMIT 100",
                (empresa_id,),
            )
            linhas = cur.fetchall()
            conn.commit()
    except Exception as e:
        return _erro_banco("auditoria", e)
    if not acesso["total"]:
        # Funcionário só vê eventos ligados ao usuário dele.
        linhas = [r for r in linhas
                  if str(r.get("usuario_id") or "") == str(ctx.get("usuario_id"))]
    return jsonify({
        "ok": True,
        "auditoria": [{
            "id": r.get("id"), "chave_id": r.get("chave_id"),
            "evento": r.get("evento"), "escopo": r.get("escopo"),
            "resultado": r.get("resultado"),
            "status_http": r.get("status_http"), "ator": r.get("ator"),
            "usuario_id": r.get("usuario_id"),
            "criado_em": _iso(r.get("criado_em")),
        } for r in linhas],
    }), 200


# ---------------------------------------------------------------------------
# Liberação por funcionário (só admin global / responsável da empresa)
# ---------------------------------------------------------------------------

def _checar_responsavel(cur, ctx, empresa_id):
    """(acesso, erro) — liberar/revogar usuário é só de quem tem total."""
    acesso = _acesso_gestao(cur, ctx, empresa_id)
    if acesso is None:
        _auditar(cur, None, empresa_id, "acesso_gestao_negado",
                 "gerenciar_liberacoes", "negado:sem_liberacao", 403,
                 _ator(ctx), ctx.get("usuario_id"))
        return None, _negado_sem_liberacao()
    if not acesso["total"]:
        _auditar(cur, None, empresa_id, "acesso_gestao_negado",
                 "gerenciar_liberacoes", "negado:somente_responsavel", 403,
                 _ator(ctx), ctx.get("usuario_id"))
        return None, (jsonify({
            "erro": "Só o responsável da empresa (ou o administrador) "
                    "pode liberar ou revogar o acesso de funcionários "
                    "ao conector de IA.",
            "codigo": "somente_responsavel",
        }), 403)
    return acesso, None


def _usuario_alvo(cur, empresa_id, usuario_id):
    """Usuário existente DESTA empresa, ou None (404 sem confirmar fora)."""
    row = _buscar_usuario(cur, usuario_id)
    if not row or str(row.get("empresa_id") or "") != str(empresa_id):
        return None
    return row


@conector_ia_bp.route("/api/conector-ia/usuarios", methods=["GET", "OPTIONS"])
@login_required_api
def usuarios_conector():
    """Usuários existentes da empresa + estado da liberação de cada um."""
    ctx = _ctx_usuario()
    empresa_id, erro = _empresa_alvo(ctx)
    if erro:
        return erro
    try:
        with _get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            acesso, erro = _checar_responsavel(cur, ctx, empresa_id)
            if erro:
                conn.commit()
                return erro
            cur.execute(
                f"SELECT {COLUNAS_USUARIO} FROM public.usuarios "
                "WHERE empresa_id::text = %s ORDER BY nome",
                (str(empresa_id),),
            )
            usuarios = cur.fetchall()
            cur.execute(
                f"SELECT {COLUNAS_LIBERACAO} FROM public.conector_ia_liberacoes "
                "WHERE empresa_id = %s",
                (str(empresa_id),),
            )
            liberacoes = {str(r.get("usuario_id")): r for r in cur.fetchall()}
            conn.commit()
    except Exception as e:
        return _erro_banco("usuarios", e)
    lista = []
    for u in usuarios:
        papel = _papel(u)
        total = papel in ROLES_ADM or papel in ROLES_RESPONSAVEL
        lista.append({
            "usuario_id": str(u.get("id")),
            "nome": u.get("nome"), "email": u.get("email"),
            "perfil": papel or None,
            "ativo": u.get("ativo") is not False,
            "acesso_total": total,
            "liberacao": None if total else liberacao_publica(
                liberacoes.get(str(u.get("id")))),
        })
    return jsonify({
        "ok": True, "usuarios": lista,
        "permissoes_disponiveis": list(PERMISSOES),
        "escopos_disponiveis": sorted(ESCOPOS_VALIDOS),
    }), 200


@conector_ia_bp.route("/api/conector-ia/usuarios/<usuario_id>/liberacao",
                      methods=["POST", "PUT", "OPTIONS"])
@login_required_api
def liberar_usuario(usuario_id):
    """Libera/atualiza um funcionário: permissões + teto de escopos."""
    ctx = _ctx_usuario()
    dados = request.get_json(silent=True) or {}
    empresa_id, erro = _empresa_alvo(ctx, dados)
    if erro:
        return erro
    permissoes = {}
    for p in PERMISSOES:
        valor = dados.get(p, False)
        if not isinstance(valor, bool):
            return jsonify({
                "erro": f"{p} deve ser true ou false.",
                "codigo": "permissao_invalida",
            }), 400
        permissoes[p] = valor
    teto = validar_teto(dados.get("escopos_teto"))
    if teto is None:
        return jsonify({
            "erro": "escopos_teto só aceita diagnostico:ler e/ou "
                    "relatorio:ler (ou lista vazia).",
            "codigo": "teto_invalido",
        }), 400
    ator = _ator(ctx)
    try:
        with _get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            acesso, erro = _checar_responsavel(cur, ctx, empresa_id)
            if erro:
                conn.commit()
                return erro
            alvo = _usuario_alvo(cur, empresa_id, usuario_id)
            if not alvo:
                return jsonify({
                    "erro": "Usuário não encontrado nesta empresa.",
                    "codigo": "usuario_nao_encontrado",
                }), 404
            if _papel(alvo) in ROLES_ADM or _papel(alvo) in ROLES_RESPONSAVEL:
                return jsonify({
                    "erro": "Este usuário já tem acesso total ao conector "
                            "(responsável/administrador) e não precisa de "
                            "liberação.",
                    "codigo": "ja_tem_acesso_total",
                }), 400
            anterior = _buscar_liberacao(cur, empresa_id, usuario_id)
            cur.execute(
                "INSERT INTO public.conector_ia_liberacoes "
                "(empresa_id, usuario_id, pode_gerar, pode_usar, pode_ler, "
                " pode_revogar, pode_revogar_todas, pode_webhooks, "
                " escopos_teto, liberado_por, liberado_em, atualizado_em, "
                " revogado_em, revogado_por) VALUES "
                "(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                " now(), now(), NULL, NULL) "
                "ON CONFLICT (empresa_id, usuario_id) DO UPDATE SET "
                "pode_gerar = EXCLUDED.pode_gerar, "
                "pode_usar = EXCLUDED.pode_usar, "
                "pode_ler = EXCLUDED.pode_ler, "
                "pode_revogar = EXCLUDED.pode_revogar, "
                "pode_revogar_todas = EXCLUDED.pode_revogar_todas, "
                "pode_webhooks = EXCLUDED.pode_webhooks, "
                "escopos_teto = EXCLUDED.escopos_teto, "
                "liberado_por = EXCLUDED.liberado_por, "
                "atualizado_em = now(), revogado_em = NULL, "
                "revogado_por = NULL",
                (str(empresa_id), str(usuario_id),
                 permissoes["pode_gerar"], permissoes["pode_usar"],
                 permissoes["pode_ler"], permissoes["pode_revogar"],
                 permissoes["pode_revogar_todas"],
                 permissoes["pode_webhooks"], ",".join(teto), ator),
            )
            evento = ("liberacao_atualizada"
                      if anterior and not anterior.get("revogado_em")
                      else "liberacao_concedida")
            detalhe = ",".join(p for p in PERMISSOES if permissoes[p]) or "nenhuma"
            _auditar(cur, None, empresa_id, evento, ",".join(teto),
                     f"ok:{detalhe}", 200, ator, usuario_id)
            liberacao = _buscar_liberacao(cur, empresa_id, usuario_id)
            conn.commit()
    except Exception as e:
        return _erro_banco("liberar-usuario", e)
    return jsonify({
        "ok": True, "usuario_id": str(usuario_id),
        "liberacao": liberacao_publica(liberacao) or {
            "usuario_id": str(usuario_id), "ativa": True,
            **permissoes, "escopos_teto": teto, "liberado_por": ator,
        },
        "mensagem": "Acesso do funcionário liberado/atualizado. "
                    "Vale a partir da próxima chamada dele.",
    }), 200


@conector_ia_bp.route(
    "/api/conector-ia/usuarios/<usuario_id>/liberacao/revogar",
    methods=["POST", "DELETE", "OPTIONS"])
@login_required_api
def revogar_liberacao_usuario(usuario_id):
    """Revoga o funcionário E as chaves/webhooks ativos dele, na hora.

    Regra segura: chave/webhook de usuário revogado não continua
    vivo esperando uma nova liberação — se ele voltar, gera novos.
    Entregas pendentes dos webhooks dele são canceladas junto.
    """
    ctx = _ctx_usuario()
    dados = request.get_json(silent=True) or {}
    empresa_id, erro = _empresa_alvo(ctx, dados)
    if erro:
        return erro
    ator = _ator(ctx)
    try:
        with _get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            acesso, erro = _checar_responsavel(cur, ctx, empresa_id)
            if erro:
                conn.commit()
                return erro
            alvo = _usuario_alvo(cur, empresa_id, usuario_id)
            if not alvo:
                return jsonify({
                    "erro": "Usuário não encontrado nesta empresa.",
                    "codigo": "usuario_nao_encontrado",
                }), 404
            liberacao = _buscar_liberacao(cur, empresa_id, usuario_id)
            if not liberacao:
                return jsonify({
                    "erro": "Este usuário não tem liberação do conector "
                            "para revogar.",
                    "codigo": "sem_liberacao",
                }), 404
            cur.execute(
                "UPDATE public.conector_ia_liberacoes "
                "SET revogado_em = now(), revogado_por = %s, "
                "atualizado_em = now() "
                "WHERE empresa_id = %s AND usuario_id = %s",
                (ator, str(empresa_id), str(usuario_id)),
            )
            cur.execute(
                f"SELECT {COLUNAS_CHAVE} FROM public.conector_ia_chaves "
                "WHERE empresa_id = %s",
                (empresa_id,),
            )
            chaves_dele = [r for r in cur.fetchall()
                           if estado_chave(r) == "ativa"
                           and str(r.get("usuario_id") or "") == str(usuario_id)]
            for chave_row in chaves_dele:
                cur.execute(
                    "UPDATE public.conector_ia_chaves "
                    "SET revogada_em = now(), revogada_por = %s WHERE id = %s",
                    (ator, chave_row["id"]),
                )
            webhooks_revogados, entregas_canceladas = \
                _revogar_webhooks_do_usuario_cur(
                    cur, empresa_id, usuario_id, ator)
            _auditar(cur, None, empresa_id, "liberacao_revogada", None,
                     f"ok:chaves_revogadas:{len(chaves_dele)}"
                     f":webhooks_revogados:{webhooks_revogados}"
                     f":entregas_canceladas:{entregas_canceladas}", 200,
                     ator, usuario_id)
            conn.commit()
    except Exception as e:
        return _erro_banco("revogar-liberacao", e)
    return jsonify({
        "ok": True, "usuario_id": str(usuario_id),
        "chaves_revogadas": len(chaves_dele),
        "webhooks_revogados": webhooks_revogados,
        "entregas_canceladas": entregas_canceladas,
        "mensagem": "Acesso do funcionário revogado na hora; as "
                    "chaves e os webhooks ativos dele foram revogados "
                    "junto e as entregas pendentes, canceladas.",
    }), 200

# ---------------------------------------------------------------------------
# Leitura pela ferramenta de IA (chave de API, somente leitura)
# ---------------------------------------------------------------------------

_janelas = {}


def _dentro_do_limite(chave_id):
    agora = time.monotonic()
    janela = [t for t in _janelas.get(chave_id, []) if agora - t < 60]
    if len(janela) >= LIMITE_POR_MINUTO:
        _janelas[chave_id] = janela
        return False
    janela.append(agora)
    _janelas[chave_id] = janela
    return True


def _chave_apresentada():
    chave = (request.headers.get("X-API-Key") or "").strip()
    if chave:
        return chave
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth.split(" ", 1)[1].strip()
    return ""


def _autenticar_chave(cur, escopo_exigido, evento):
    """(row, erro_resposta) — audita uso identificado, nunca a chave."""
    apresentada = _chave_apresentada()
    if not apresentada:
        return None, (jsonify({
            "erro": "Informe a chave do conector no header X-API-Key.",
            "codigo": "sem_chave",
        }), 401)
    cur.execute(
        f"SELECT {COLUNAS_CHAVE} FROM public.conector_ia_chaves "
        "WHERE chave_hash = %s LIMIT 1",
        (hash_chave(apresentada),),
    )
    row = cur.fetchone()
    if not row or not hmac.compare_digest(
            str(row.get("chave_hash") or ""), hash_chave(apresentada)):
        # Chave inexistente: só log do servidor, sem encher a auditoria
        # e sem dizer se o prefixo existe.
        current_app.logger.info(
            "conector-ia: chave inválida em %s", evento)
        return None, (jsonify({
            "erro": "Chave inválida.",
            "codigo": "chave_invalida",
        }), 401)

    estado = estado_chave(row)
    if estado != "ativa":
        _auditar(cur, row["id"], row["empresa_id"], evento,
                 escopo_exigido, f"negado:{estado}", 401,
                 usuario_id=row.get("usuario_id"))
        return None, (jsonify({
            "erro": "Esta chave foi revogada ou expirou. "
                    "Gere uma nova no EDRAS 360° (Configurações > "
                    "Conector IA & Ferramentas).",
            "codigo": f"chave_{estado}",
        }), 401)

    # Dono da chave ainda pode usar? Checado a cada chamada:
    # funcionário sem liberação ativa / sem pode_usar / acima do
    # teto ATUAL é cortado na hora, mesmo com a chave "ativa".
    # (Revogar a liberação também revoga as chaves dele; isto é a
    # segunda trava, para teto reduzido e pode_usar retirado.)
    dono = _buscar_usuario(cur, row.get("usuario_id"))
    papel_dono = _papel(dono)
    dono_total = bool(dono) and dono.get("ativo") is not False and (
        papel_dono in ROLES_ADM
        or (papel_dono in ROLES_RESPONSAVEL
            and str(dono.get("empresa_id") or "") == str(row["empresa_id"])))
    if not dono_total:
        liberacao = (_buscar_liberacao(cur, row["empresa_id"],
                                       row.get("usuario_id"))
                     if dono and dono.get("ativo") is not False
                     and str(dono.get("empresa_id") or "") == str(row["empresa_id"])
                     else None)
        if not liberacao or liberacao.get("revogado_em"):
            _auditar(cur, row["id"], row["empresa_id"], evento,
                     escopo_exigido, "negado:sem_liberacao", 401,
                     usuario_id=row.get("usuario_id"))
            return None, (jsonify({
                "erro": "O usuário dono desta chave não tem mais "
                        "acesso ao conector de IA desta empresa. "
                        "Fale com o responsável da empresa.",
                "codigo": "usuario_sem_liberacao",
            }), 401)
        if not liberacao.get("pode_usar"):
            _auditar(cur, row["id"], row["empresa_id"], evento,
                     escopo_exigido, "negado:sem_permissao:pode_usar", 403,
                     usuario_id=row.get("usuario_id"))
            return None, (jsonify({
                "erro": "O responsável da empresa não liberou o uso "
                        "do conector para o usuário dono desta chave.",
                "codigo": "sem_permissao_conector",
                "acao": "pode_usar",
            }), 403)
        teto = _lista_escopos(liberacao.get("escopos_teto"))
        if escopo_exigido and escopo_exigido not in teto:
            _auditar(cur, row["id"], row["empresa_id"], evento,
                     escopo_exigido, "negado:acima_do_teto", 403,
                     usuario_id=row.get("usuario_id"))
            return None, (jsonify({
                "erro": "Este escopo está acima do teto liberado "
                        "para o usuário dono desta chave.",
                "codigo": "acima_do_teto",
                "escopos_teto": teto,
            }), 403)

    escopos = [e for e in str(row.get("escopos") or "").split(",") if e]
    if escopo_exigido and escopo_exigido not in escopos:
        _auditar(cur, row["id"], row["empresa_id"], evento,
                 escopo_exigido, "negado:sem_escopo", 403,
                 usuario_id=row.get("usuario_id"))
        return None, (jsonify({
            "erro": f"Esta chave não tem o escopo {escopo_exigido}. "
                    "Gere um conector com esse escopo no EDRAS 360°.",
            "codigo": "sem_escopo",
        }), 403)

    if not _dentro_do_limite(row["id"]):
        _auditar(cur, row["id"], row["empresa_id"], evento,
                 escopo_exigido, "negado:limite", 429,
                 usuario_id=row.get("usuario_id"))
        return None, (jsonify({
            "erro": "Muitas chamadas em pouco tempo. Aguarde um minuto.",
            "codigo": "limite_chamadas",
        }), 429)
    return row, None


def _diagnostico_da_empresa(conn, empresa_id, data_inicio, data_fim):
    """Motor atual do EDRAS; injetável em teste via config."""
    fn = current_app.config.get("CONECTOR_IA_DIAGNOSTICO_FN")
    if fn:
        return fn(conn, empresa_id, data_inicio, data_fim)
    from routes.routes_consultoria import DiagnosticoEngine
    return DiagnosticoEngine(
        conn, str(empresa_id), data_inicio, data_fim,
    ).executar_diagnostico_360()


def _resposta_sem_chave():
    return jsonify({
        "erro": "Informe a chave do conector no header X-API-Key.",
        "codigo": "sem_chave",
    }), 401


def _leitura(escopo, completo):
    if not _chave_apresentada():
        return _resposta_sem_chave()
    evento = request.path
    data_inicio = request.args.get("data_inicio") or "2026-09-01"
    data_fim = request.args.get("data_fim") \
        or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for data in (data_inicio, data_fim):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data):
            return jsonify({
                "erro": "Datas inválidas. Use o formato AAAA-MM-DD.",
                "codigo": "data_invalida",
            }), 400
    try:
        with _get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            row, erro = _autenticar_chave(cur, escopo, evento)
            if erro:
                conn.commit()  # persiste a auditoria da negação
                return erro
            # A empresa é a da chave — parâmetro empresa_id é ignorado.
            resultado = _diagnostico_da_empresa(
                conn, row["empresa_id"], data_inicio, data_fim)
            cur.execute(
                "UPDATE public.conector_ia_chaves "
                "SET ultimo_uso_em = now() WHERE id = %s",
                (row["id"],),
            )
            _auditar(cur, row["id"], row["empresa_id"], evento,
                     escopo, "ok", 200, usuario_id=row.get("usuario_id"))
            conn.commit()
    except Exception as e:
        return _erro_banco("leitura", e)
    corpo = sanitizar_diagnostico(resultado, completo=completo)
    corpo["escopo"] = escopo
    return jsonify(corpo), 200


@conector_ia_bp.route("/api/conector-ia/v1/diagnostico", methods=["GET"])
def v1_diagnostico():
    return _leitura("diagnostico:ler", completo=False)


@conector_ia_bp.route("/api/conector-ia/v1/relatorio", methods=["GET"])
def v1_relatorio():
    return _leitura("relatorio:ler", completo=True)


@conector_ia_bp.route("/api/conector-ia/v1/quem-sou", methods=["GET"])
def v1_quem_sou():
    if not _chave_apresentada():
        return _resposta_sem_chave()
    evento = request.path
    try:
        with _get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            row, erro = _autenticar_chave(cur, None, evento)
            if erro:
                conn.commit()
                return erro
            cur.execute(
                "UPDATE public.conector_ia_chaves "
                "SET ultimo_uso_em = now() WHERE id = %s",
                (row["id"],),
            )
            _auditar(cur, row["id"], row["empresa_id"], evento,
                     None, "ok", 200, usuario_id=row.get("usuario_id"))
            conn.commit()
    except Exception as e:
        return _erro_banco("quem-sou", e)
    return jsonify({
        "ok": True,
        "conector": row.get("nome"),
        "escopos": [e for e in str(row.get("escopos") or "").split(",") if e],
        "expira_em": _iso(row.get("expira_em")),
        "somente_leitura": True,
    }), 200


# ---------------------------------------------------------------------------
# Webhooks de saída — funções puras (HMAC, SSRF, máscara, backoff)
# ---------------------------------------------------------------------------

def gerar_segredo_webhook():
    """Segredo novo: edras_whsec_<prefixo>_<segredo>. (segredo, prefixo)."""
    prefixo = secrets.token_hex(4)
    return f"edras_whsec_{prefixo}_{secrets.token_urlsafe(32)}", prefixo


def validar_eventos_webhook(brutos):
    """Lista de eventos válida ou None. Só eventos com gancho real."""
    if not isinstance(brutos, (list, tuple)) or not brutos:
        return None
    eventos = []
    for item in brutos:
        evento = str(item or "").strip().lower()
        if evento not in EVENTOS_WEBHOOK:
            return None
        if evento not in eventos:
            eventos.append(evento)
    return eventos or None


def assinar_webhook_com_hash(segredo_hash, corpo, timestamp):
    """Header X-EDRAS-Assinatura a partir do hash guardado no banco.

    O segredo em si nunca fica no banco (só o hash SHA-256); a chave
    de assinatura é esse hash. O receptor, que tem o segredo,
    deriva a mesma chave com SHA256(segredo) e confere o HMAC sobre
    "<timestamp>.<corpo cru>". Limite honesto: se o hash vazar do
    banco, dá para forjar assinatura daquele webhook (não revela o
    segredo nem dá acesso à API) — revogar o webhook resolve.
    """
    if isinstance(corpo, str):
        corpo = corpo.encode("utf-8")
    mensagem = f"{int(timestamp)}.".encode("utf-8") + corpo
    assinatura = hmac.new(bytes.fromhex(segredo_hash), mensagem,
                          hashlib.sha256).hexdigest()
    return f"t={int(timestamp)},v1={assinatura}"


def verificar_assinatura_webhook(segredo, corpo, header, agora=None,
                                 tolerancia_segundos=300):
    """Conferência do lado do receptor (documentada e testada).

    True só se o HMAC confere (compare_digest) e o timestamp está
    dentro da tolerância (anti-replay). Corpo é o cru recebido.
    """
    if isinstance(corpo, str):
        corpo = corpo.encode("utf-8")
    partes = {}
    for pedaco in str(header or "").split(","):
        if "=" in pedaco:
            chave, valor = pedaco.split("=", 1)
            partes[chave.strip()] = valor.strip()
    try:
        timestamp = int(partes.get("t") or "")
    except ValueError:
        return False
    agora_ts = int((agora or datetime.now(timezone.utc)).timestamp()) \
        if isinstance(agora, datetime) or agora is None else int(agora)
    if abs(agora_ts - timestamp) > tolerancia_segundos:
        return False
    esperado = assinar_webhook_com_hash(
        hash_chave(segredo), corpo, timestamp).split("v1=", 1)[1]
    return hmac.compare_digest(esperado, partes.get("v1") or "")


def _ip_publico(valor):
    """True só para IP global roteável (nada de privado/reservado)."""
    try:
        ip = ipaddress.ip_address(str(valor).strip())
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return bool(ip.is_global and not ip.is_multicast
                and not ip.is_unspecified)


def _resolver_dns(host):
    """IPs do host via DNS do sistema (todos, sem filtrar)."""
    infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    ips = []
    for info in infos:
        ip = str(info[4][0])
        if ip not in ips:
            ips.append(ip)
    return ips


_HOSTS_BLOQUEADOS = {"localhost", "metadata.google.internal",
                     "metadata", "instance-data"}


def validar_url_webhook(url, resolver=None):
    """Valida a URL do webhook contra SSRF. (url_ok, ips, erro)

    erro = {"codigo", "mensagem", "definitivo"} ou None. Regras:
    só HTTPS, porta 443 (ou omitida), sem credenciais/fragmento,
    host público; IP literal precisa ser global; nome é resolvido
    e TODOS os IPs precisam ser globais (um IP privado no meio =
    bloqueio, anti DNS misto/rebinding). `resolver` injetável em
    teste: host -> lista de IPs (sem rede real nos testes).
    """
    def erro(codigo, mensagem, definitivo=True):
        return None, [], {"codigo": codigo, "mensagem": mensagem,
                          "definitivo": definitivo}

    texto = str(url or "").strip()
    if not texto or len(texto) > 2048 \
            or any(ord(c) < 33 or ord(c) == 127 for c in texto):
        return erro("url_invalida", "Informe uma URL HTTPS válida "
                                    "(até 2048 caracteres).")
    try:
        partes = urlsplit(texto)
        porta = partes.port
    except ValueError:
        return erro("url_invalida", "URL inválida.")
    if partes.scheme.lower() != "https":
        return erro("url_sem_https",
                    "O webhook precisa ser HTTPS (http não é aceito).")
    if partes.username or partes.password:
        return erro("url_com_credencial",
                    "URL com usuário/senha embutidos não é aceita.")
    if partes.fragment:
        return erro("url_invalida", "URL com fragmento (#) não é aceita.")
    if porta not in (None, 443):
        return erro("url_porta_bloqueada",
                    "Só a porta 443 (HTTPS padrão) é aceita no webhook.")
    host = (partes.hostname or "").strip().lower().rstrip(".")
    if not host:
        return erro("url_invalida", "URL sem endereço (host).")
    if host in _HOSTS_BLOQUEADOS or host.endswith(".localhost") \
            or host.endswith(".local") or host.endswith(".internal"):
        return erro("url_ssrf_bloqueada",
                    "Endereço interno/local não é aceito como webhook.")
    try:
        ip_literal = ipaddress.ip_address(host)
    except ValueError:
        ip_literal = None
    if ip_literal is not None:
        if not _ip_publico(host):
            return erro("url_ssrf_bloqueada",
                        "IP privado/reservado/local não é aceito "
                        "como webhook.")
        ips = [host]
    else:
        if not re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?"
                            r"(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+", host):
            return erro("url_invalida",
                        "Endereço (host) inválido: use um domínio "
                        "público completo, ex.: hooks.suaempresa.com.br.")
        try:
            ips = list((resolver or _resolver_dns)(host) or [])
        except Exception:
            return erro("url_dns_falhou",
                        "Não foi possível resolver o endereço do "
                        "webhook no DNS. Confira o domínio e tente "
                        "de novo.", definitivo=False)
        if not ips:
            return erro("url_dns_falhou",
                        "O endereço do webhook não resolveu no DNS.",
                        definitivo=False)
        if not all(_ip_publico(ip) for ip in ips):
            return erro("url_ssrf_bloqueada",
                        "O endereço do webhook resolve para IP "
                        "privado/reservado — bloqueado por segurança "
                        "(anti-SSRF).")
    host_url = f"[{host}]" if ":" in host else host
    caminho = partes.path or "/"
    url_ok = urlunsplit(("https", host_url, caminho, partes.query, ""))
    return url_ok, ips, None


def mascarar_url(url):
    """URL para a lista: esquema + host, sem caminho/query (token)."""
    try:
        partes = urlsplit(str(url or ""))
        host = partes.hostname or ""
    except ValueError:
        return "https://…"
    return f"https://{host}/…" if host else "https://…"


def backoff_webhook_segundos(tentativas_feitas):
    indice = min(max(tentativas_feitas - 1, 0),
                 len(BACKOFF_WEBHOOK_SEGUNDOS) - 1)
    return BACKOFF_WEBHOOK_SEGUNDOS[indice]


def webhook_publico(row):
    """O que a tela lista — URL mascarada, nunca segredo/hash."""
    return {
        "id": row.get("id"),
        "usuario_id": row.get("usuario_id"),
        "nome": row.get("nome"),
        "url_mascarada": mascarar_url(row.get("url")),
        "prefixo": row.get("prefixo"),
        "eventos": [e for e in str(row.get("eventos") or "").split(",") if e],
        "estado": "revogada" if row.get("revogada_em") else "ativa",
        "criada_em": _iso(row.get("criada_em")),
        "revogada_em": _iso(row.get("revogada_em")),
        "revogada_por": row.get("revogada_por"),
        "ultimo_envio_em": _iso(row.get("ultimo_envio_em")),
        "ultimo_status": row.get("ultimo_status"),
    }


def entrega_publica(row):
    return {
        "id": row.get("id"),
        "webhook_id": row.get("webhook_id"),
        "evento": row.get("evento"),
        "estado": row.get("estado"),
        "tentativas": row.get("tentativas"),
        "proxima_tentativa_em": _iso(row.get("proxima_tentativa_em")),
        "ultimo_status_http": row.get("ultimo_status_http"),
        "ultimo_erro": row.get("ultimo_erro"),
        "criada_em": _iso(row.get("criada_em")),
        "entregue_em": _iso(row.get("entregue_em")),
    }


# ---------------------------------------------------------------------------
# Webhooks — fila persistida, entrega anti-SSRF, retry e worker
# ---------------------------------------------------------------------------

def _config_webhook(nome):
    if has_app_context():
        return current_app.config.get(nome)
    return None


def _inserir_entrega_cur(cur, webhook, evento, dados, dedup_chave, agora):
    """Insere uma entrega pendente (payload mínimo) + auditoria."""
    entrega_id = secrets.token_hex(16)
    payload = json.dumps({
        "id": entrega_id,
        "tipo": evento,
        "empresa_id": str(webhook["empresa_id"]),
        "ocorrido_em": agora.isoformat(),
        "dados": dados or {},
    }, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    cur.execute(
        "INSERT INTO public.conector_ia_webhook_entregas "
        "(id, webhook_id, empresa_id, evento, payload, dedup_chave, "
        " estado, tentativas, proxima_tentativa_em) VALUES "
        "(%s, %s, %s, %s, %s, %s, 'pendente', 0, %s)",
        (entrega_id, webhook["id"], str(webhook["empresa_id"]), evento,
         payload, dedup_chave, agora),
    )
    _auditar(cur, webhook["id"], str(webhook["empresa_id"]),
             "webhook_evento_enfileirado", evento, "ok", None,
             usuario_id=webhook.get("usuario_id"))
    return entrega_id


def _enfileirar_evento_cur(cur, empresa_id, evento, dados=None,
                           dedup_base=None, agora=None):
    """Enfileira o evento nos webhooks ativos da empresa. Retorna nº.

    Dedup (assinatura): mesma dedup_base não enfileira duas vezes
    para o mesmo webhook. Teto de pendentes por empresa protege a
    fila de um laço de eventos. Nunca inclui dado pessoal: quem
    chama monta `dados` mínimo (ids, datas, estado).
    """
    agora = agora or datetime.now(timezone.utc)
    cur.execute(
        f"SELECT {COLUNAS_WEBHOOK} FROM public.conector_ia_webhooks "
        "WHERE empresa_id = %s",
        (str(empresa_id),),
    )
    alvos = [w for w in cur.fetchall()
             if not w.get("revogada_em")
             and evento in [e for e in str(w.get("eventos") or "").split(",")
                            if e]]
    if not alvos:
        return 0
    cur.execute(
        f"SELECT {COLUNAS_ENTREGA} FROM public.conector_ia_webhook_entregas "
        "WHERE empresa_id = %s AND estado IN "
        "('pendente', 'aguardando_retry', 'enviando')",
        (str(empresa_id),),
    )
    if len(cur.fetchall()) >= MAX_ENTREGAS_PENDENTES_EMPRESA:
        _auditar(cur, None, str(empresa_id),
                 "webhook_evento_descartado", evento,
                 "negado:limite_fila", None)
        return 0
    enfileiradas = 0
    for webhook in alvos:
        dedup_chave = f"{webhook['id']}:{dedup_base}" if dedup_base else None
        if dedup_chave:
            cur.execute(
                f"SELECT {COLUNAS_ENTREGA} "
                "FROM public.conector_ia_webhook_entregas "
                "WHERE dedup_chave = %s LIMIT 1",
                (dedup_chave,),
            )
            if cur.fetchone():
                continue
        _inserir_entrega_cur(cur, webhook, evento, dados,
                             dedup_chave, agora)
        enfileiradas += 1
    return enfileiradas


def _disparar_worker_oportunista(get_db_fn=None):
    """DESTAQUE SERVERLESS (na prática): job sob demanda por evento.

    Thread curta para entregar já, sem travar a operação principal.

    Desligável em teste (CONECTOR_IA_WEBHOOK_WORKER_AUTOMATICO=False);
    mesmo sem ela, o worker periódico e o POST .../processar drenam
    a fila persistida.
    """
    if _config_webhook("CONECTOR_IA_WEBHOOK_WORKER_AUTOMATICO") is False:
        return
    get_db_fn = get_db_fn or _config_webhook("GET_DB")
    if not get_db_fn:
        return
    transporte = _config_webhook("CONECTOR_IA_WEBHOOK_TRANSPORTE")
    resolver = _config_webhook("CONECTOR_IA_WEBHOOK_RESOLVER")

    def _rodar():
        try:
            processar_fila_webhooks(get_db_fn, transporte=transporte,
                                    resolver=resolver)
        except Exception:
            logger.warning("conector-ia webhook: worker oportunista "
                           "falhou", exc_info=True)

    threading.Thread(target=_rodar, daemon=True,
                     name="edras-webhook-oportunista").start()


def emitir_evento_webhook(empresa_id, evento, dados=None, dedup_base=None,
                          get_db_fn=None, disparar_worker=True):
    """Gancho dos eventos reais (best-effort para quem chama).

    Abre conexão própria (não usa a transação da operação
    principal), enfileira e dispara a entrega em thread. Quem chama
    envolve em try/except: webhook nunca derruba diagnóstico etc.
    """
    if evento not in EVENTOS_WEBHOOK:
        raise ValueError(f"Evento de webhook desconhecido: {evento}")
    get_db_fn = get_db_fn or _config_webhook("GET_DB") or _get_db
    with get_db_fn() as conn, conn.cursor() as cur:
        _garantir_tabelas(cur)
        enfileiradas = _enfileirar_evento_cur(
            cur, empresa_id, evento, dados, dedup_base)
        conn.commit()
    if enfileiradas and disparar_worker:
        _disparar_worker_oportunista(get_db_fn)
    return enfileiradas


def verificar_assinaturas_webhook_cur(cur, agora=None, empresa_id=None):
    """Varredura assinatura.vencendo/vencida sobre assinaturas reais.

    Vencimento = pago_ate ou trial_ate; CANCELADA não avisa.
    Vencendo: vence em (0, 7] dias. Vencida: venceu há até 30 dias
    (não dispara para vencimento antigo na primeira varredura).
    Dedup por assinatura+evento+vencimento: rodar de novo não repete.
    Sem a tabela de assinaturas (sql/04 pendente), não faz nada.
    """
    agora = agora or datetime.now(timezone.utc)
    cur.execute("SELECT to_regclass('public.assinaturas') AS reg")
    row = cur.fetchone()
    if not row or not row.get("reg"):
        return 0
    if empresa_id:
        cur.execute(
            "SELECT id::text AS id, empresa_id::text AS empresa_id, "
            "status, trial_ate, pago_ate FROM public.assinaturas "
            "WHERE empresa_id::text = %s",
            (str(empresa_id),),
        )
    else:
        cur.execute(
            "SELECT id::text AS id, empresa_id::text AS empresa_id, "
            "status, trial_ate, pago_ate FROM public.assinaturas")
    enfileiradas = 0
    for assinatura in cur.fetchall():
        if (assinatura.get("status") or "").upper() == "CANCELADA":
            continue
        vencimento = _para_datetime(assinatura.get("pago_ate")
                                    or assinatura.get("trial_ate"))
        if not vencimento or not assinatura.get("empresa_id"):
            continue
        delta = vencimento - agora
        if timedelta(0) < delta <= timedelta(
                days=JANELA_ASSINATURA_VENCENDO_DIAS):
            evento = "assinatura.vencendo"
        elif timedelta(days=-JANELA_ASSINATURA_VENCIDA_DIAS) <= delta \
                <= timedelta(0):
            evento = "assinatura.vencida"
        else:
            continue
        enfileiradas += _enfileirar_evento_cur(
            cur, assinatura["empresa_id"], evento,
            dados={
                "assinatura_id": str(assinatura.get("id")),
                "status": assinatura.get("status"),
                "vencimento": vencimento.date().isoformat(),
                "dias_restantes": delta.days,
            },
            dedup_base=(f"assinatura:{assinatura.get('id')}:{evento}:"
                        f"{vencimento.date().isoformat()}"),
            agora=agora)
    return enfileiradas


def _transporte_https_pinado(url, corpo, headers, timeout, ips):
    """POST HTTPS pinado num IP já validado (anti DNS-rebinding).

    Conecta no IP validado, mas TLS com SNI e verificação de
    certificado pelo hostname original. Redirect não é seguido
    (quem chama trata 3xx como falha definitiva). Resposta lida só
    até o limite e descartada — interessa o status.
    """
    partes = urlsplit(url)
    host = partes.hostname
    caminho = partes.path or "/"
    if partes.query:
        caminho = f"{caminho}?{partes.query}"
    contexto = ssl.create_default_context()
    ultimo_erro = None
    for ip in ips:
        sock = None
        try:
            familia = socket.AF_INET6 if ":" in ip else socket.AF_INET
            sock = socket.socket(familia, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            sock.connect((ip, 443))
            tls = contexto.wrap_socket(sock, server_hostname=host)
            sock = None  # o TLS é dono do socket agora
            conn = http.client.HTTPSConnection(host, 443, timeout=timeout)
            conn.sock = tls
            try:
                conn.request("POST", caminho, body=corpo, headers={
                    **headers, "Host": host,
                    "Content-Length": str(len(corpo)),
                })
                resposta = conn.getresponse()
                resposta.read(LIMITE_RESPOSTA_WEBHOOK_BYTES + 1)
                return resposta.status
            finally:
                conn.close()
        except Exception as e:  # tenta o próximo IP validado
            ultimo_erro = e
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
    raise ultimo_erro or OSError("sem IP validado para o webhook")


def processar_fila_webhooks(get_db_fn, transporte=None, resolver=None,
                            agora=None, limite=20, empresa_id=None):
    """Entrega as entregas vencidas da fila. Retorna resumo por estado.

    Reivindicação atômica por entrega (dois workers não entregam a
    mesma), HTTP fora de transação, revalidação anti-SSRF na hora da
    entrega (DNS pode ter mudado), retry com backoff até o teto.
    2xx = entregue; 3xx/4xx (exceto 408/429) = falha definitiva;
    5xx/408/429/rede/timeout = retry. Webhook revogado cancela a
    pendente sem disparar.
    """
    agora = agora or datetime.now(timezone.utc)
    transporte = transporte or _transporte_https_pinado
    resumo = {"entregue": 0, "aguardando_retry": 0, "falhou": 0,
              "cancelada": 0, "ignorada": 0}
    with get_db_fn() as conn, conn.cursor() as cur:
        _garantir_tabelas(cur)
        if empresa_id:
            cur.execute(
                "SELECT e.id, e.webhook_id, e.empresa_id, e.evento, "
                "e.payload, e.estado, e.tentativas, "
                "e.proxima_tentativa_em, w.url AS webhook_url, "
                "w.segredo_hash AS webhook_segredo_hash, "
                "w.revogada_em AS webhook_revogada_em, "
                "w.usuario_id AS webhook_usuario_id "
                "FROM public.conector_ia_webhook_entregas e "
                "JOIN public.conector_ia_webhooks w ON w.id = e.webhook_id "
                "WHERE e.estado IN ('pendente', 'aguardando_retry') "
                "AND e.proxima_tentativa_em <= %s "
                "AND e.empresa_id = %s "
                "ORDER BY e.proxima_tentativa_em LIMIT %s",
                (agora, str(empresa_id), limite),
            )
        else:
            cur.execute(
                "SELECT e.id, e.webhook_id, e.empresa_id, e.evento, "
                "e.payload, e.estado, e.tentativas, "
                "e.proxima_tentativa_em, w.url AS webhook_url, "
                "w.segredo_hash AS webhook_segredo_hash, "
                "w.revogada_em AS webhook_revogada_em, "
                "w.usuario_id AS webhook_usuario_id "
                "FROM public.conector_ia_webhook_entregas e "
                "JOIN public.conector_ia_webhooks w ON w.id = e.webhook_id "
                "WHERE e.estado IN ('pendente', 'aguardando_retry') "
                "AND e.proxima_tentativa_em <= %s "
                "ORDER BY e.proxima_tentativa_em LIMIT %s",
                (agora, limite),
            )
        candidatas = cur.fetchall()
        conn.commit()

    for entrega in candidatas:
        if entrega.get("webhook_revogada_em"):
            with get_db_fn() as conn, conn.cursor() as cur:
                cur.execute(
                    "UPDATE public.conector_ia_webhook_entregas "
                    "SET estado = 'cancelada', atualizada_em = now(), "
                    "ultimo_erro = 'webhook_revogado' "
                    "WHERE id = %s AND estado IN "
                    "('pendente', 'aguardando_retry')",
                    (entrega["id"],),
                )
                if cur.rowcount:
                    resumo["cancelada"] += 1
                    _auditar(cur, entrega["webhook_id"],
                             entrega["empresa_id"], "webhook_entrega",
                             entrega["evento"],
                             "cancelada:webhook_revogado", None,
                             usuario_id=entrega.get("webhook_usuario_id"))
                conn.commit()
            continue
        # Reivindica: só um worker sai de pendente/aguardando_retry.
        with get_db_fn() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE public.conector_ia_webhook_entregas "
                "SET estado = 'enviando', tentativas = tentativas + 1, "
                "atualizada_em = now() WHERE id = %s AND estado IN "
                "('pendente', 'aguardando_retry') RETURNING id, tentativas",
                (entrega["id"],),
            )
            reivindicada = cur.fetchone()
            conn.commit()
        if not reivindicada:
            resumo["ignorada"] += 1
            continue
        tentativas = int(reivindicada.get("tentativas")
                         or (entrega.get("tentativas") or 0) + 1)
        corpo = str(entrega.get("payload") or "").encode("utf-8")
        timestamp = int(datetime.now(timezone.utc).timestamp())
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "EDRAS360-Webhook/1.0",
            "X-EDRAS-Evento": entrega["evento"],
            "X-EDRAS-Entrega": entrega["id"],
            "X-EDRAS-Timestamp": str(timestamp),
            "X-EDRAS-Assinatura": assinar_webhook_com_hash(
                entrega["webhook_segredo_hash"], corpo, timestamp),
        }
        status_http = None
        erro_codigo = None
        definitivo = False
        url_ok, ips, erro_url = validar_url_webhook(
            entrega.get("webhook_url"), resolver=resolver)
        if erro_url:
            erro_codigo = erro_url["codigo"]
            definitivo = erro_url["definitivo"]
        else:
            try:
                status_http = int(transporte(
                    url_ok, corpo, headers,
                    TIMEOUT_WEBHOOK_SEGUNDOS, ips))
            except (TimeoutError, socket.timeout):
                erro_codigo = "timeout"
            except Exception:
                erro_codigo = "rede"
        if status_http is not None and 200 <= status_http < 300:
            estado, proxima, entregue_em = "entregue", agora, agora
            resultado = "ok"
        elif status_http is not None and 300 <= status_http < 400:
            estado, proxima, entregue_em = "falhou", agora, None
            erro_codigo = "redirect_nao_seguido"
            resultado = "falhou:redirect_nao_seguido"
        elif status_http is not None and 400 <= status_http < 500 \
                and status_http not in (408, 429):
            estado, proxima, entregue_em = "falhou", agora, None
            erro_codigo = f"http_{status_http}"
            resultado = f"falhou:http_{status_http}"
        elif definitivo or tentativas >= MAX_TENTATIVAS_WEBHOOK:
            estado, proxima, entregue_em = "falhou", agora, None
            erro_codigo = erro_codigo or f"http_{status_http}"
            resultado = f"falhou:{erro_codigo}"
        else:
            estado = "aguardando_retry"
            proxima = agora + timedelta(
                seconds=backoff_webhook_segundos(tentativas))
            entregue_em = None
            erro_codigo = erro_codigo or f"http_{status_http}"
            resultado = f"retry:{erro_codigo}"
        with get_db_fn() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE public.conector_ia_webhook_entregas "
                "SET estado = %s, proxima_tentativa_em = %s, "
                "ultimo_status_http = %s, ultimo_erro = %s, "
                "entregue_em = %s, atualizada_em = now() "
                "WHERE id = %s AND estado = 'enviando'",
                (estado, proxima, status_http,
                 None if estado == "entregue" else erro_codigo,
                 entregue_em, entrega["id"]),
            )
            cur.execute(
                "UPDATE public.conector_ia_webhooks "
                "SET ultimo_envio_em = now(), ultimo_status = %s "
                "WHERE id = %s",
                (f"{estado}:{status_http}" if status_http else estado,
                 entrega["webhook_id"]),
            )
            _auditar(cur, entrega["webhook_id"], entrega["empresa_id"],
                     "webhook_entrega", entrega["evento"], resultado,
                     status_http,
                     usuario_id=entrega.get("webhook_usuario_id"))
            conn.commit()
        resumo[estado] = resumo.get(estado, 0) + 1
    return resumo


_worker_iniciado = False
_worker_trava = threading.Lock()


def iniciar_worker_webhooks(get_db_fn, transporte=None, resolver=None,
                            intervalo_segundos=30):
    """DESTAQUE SERVERLESS (na prática): fila persistida + acordar.

    Worker periódico: varre assinaturas e drena a fila.

    Um por processo (gunicorn tem 2 workers: a reivindicação atômica
    e o dedup impedem entrega duplicada). Falha de banco/rede só
    adia para o próximo ciclo — nunca derruba o app. Se a instância
    dormir, as entregas esperam na fila persistida até ela acordar.
    """
    global _worker_iniciado
    with _worker_trava:
        if _worker_iniciado:
            return False
        _worker_iniciado = True

    def _laco():
        while True:
            try:
                with get_db_fn() as conn, conn.cursor() as cur:
                    _garantir_tabelas(cur)
                    verificar_assinaturas_webhook_cur(cur)
                    conn.commit()
                processar_fila_webhooks(get_db_fn, transporte=transporte,
                                        resolver=resolver)
            except Exception:
                logger.warning("conector-ia webhook: ciclo do worker "
                               "falhou", exc_info=True)
            time.sleep(intervalo_segundos)

    threading.Thread(target=_laco, daemon=True,
                     name="edras-webhook-worker").start()
    return True


def _cancelar_pendentes_cur(cur, webhook_id):
    cur.execute(
        "UPDATE public.conector_ia_webhook_entregas "
        "SET estado = 'cancelada', atualizada_em = now(), "
        "ultimo_erro = 'webhook_revogado' WHERE webhook_id = %s "
        "AND estado IN ('pendente', 'aguardando_retry')",
        (webhook_id,),
    )
    return cur.rowcount or 0


def _revogar_webhooks_cur(cur, empresa_id, ator, acesso, ctx,
                          webhook_id=None):
    """Revoga um/todos no alcance do usuário e cancela pendentes.

    Acesso total: qualquer webhook da empresa. Funcionário: só os
    dele. Devolve (revogados, canceladas, erro_resposta).
    """
    if webhook_id:
        cur.execute(
            f"SELECT {COLUNAS_WEBHOOK} FROM public.conector_ia_webhooks "
            "WHERE id = %s LIMIT 1",
            (webhook_id,),
        )
        row = cur.fetchone()
        if not row or str(row.get("empresa_id")) != str(empresa_id) \
                or (not acesso["total"]
                    and str(row.get("usuario_id") or "")
                    != str(ctx.get("usuario_id"))):
            return None, None, (jsonify({
                "erro": "Webhook não encontrado.",
                "codigo": "nao_encontrado",
            }), 404)
        alvos = [row] if not row.get("revogada_em") else []
    else:
        cur.execute(
            f"SELECT {COLUNAS_WEBHOOK} FROM public.conector_ia_webhooks "
            "WHERE empresa_id = %s",
            (str(empresa_id),),
        )
        alvos = [w for w in cur.fetchall() if not w.get("revogada_em")
                 and (acesso["total"]
                      or str(w.get("usuario_id") or "")
                      == str(ctx.get("usuario_id")))]
    canceladas = 0
    for alvo in alvos:
        cur.execute(
            "UPDATE public.conector_ia_webhooks "
            "SET revogada_em = now(), revogada_por = %s WHERE id = %s",
            (ator, alvo["id"]),
        )
        canceladas += _cancelar_pendentes_cur(cur, alvo["id"])
    evento = "webhook_revogado" if webhook_id else "webhooks_revogados_todos"
    _auditar(cur, webhook_id, str(empresa_id), evento, None,
             f"ok:{len(alvos)}:entregas_canceladas:{canceladas}", 200,
             ator, ctx.get("usuario_id"))
    return len(alvos), canceladas, None


def _revogar_webhooks_do_usuario_cur(cur, empresa_id, usuario_id, ator):
    """Revoga os webhooks ativos de um usuário (liberação revogada)."""
    cur.execute(
        f"SELECT {COLUNAS_WEBHOOK} FROM public.conector_ia_webhooks "
        "WHERE empresa_id = %s",
        (str(empresa_id),),
    )
    alvos = [w for w in cur.fetchall() if not w.get("revogada_em")
             and str(w.get("usuario_id") or "") == str(usuario_id)]
    canceladas = 0
    for alvo in alvos:
        cur.execute(
            "UPDATE public.conector_ia_webhooks "
            "SET revogada_em = now(), revogada_por = %s WHERE id = %s",
            (ator, alvo["id"]),
        )
        canceladas += _cancelar_pendentes_cur(cur, alvo["id"])
    return len(alvos), canceladas


# ---------------------------------------------------------------------------
# Webhooks — gestão (sessão logada; funcionário só com pode_webhooks)
# ---------------------------------------------------------------------------

@conector_ia_bp.route("/api/conector-ia/webhooks",
                      methods=["GET", "POST", "OPTIONS"])
@login_required_api
def webhooks():
    ctx = _ctx_usuario()
    if request.method == "GET":
        empresa_id, erro = _empresa_alvo(ctx)
        if erro:
            return erro
        try:
            with _get_db() as conn, conn.cursor() as cur:
                _garantir_tabelas(cur)
                acesso, erro = _checar_acesso(
                    cur, ctx, empresa_id, "pode_webhooks")
                if erro:
                    conn.commit()
                    return erro
                cur.execute(
                    f"SELECT {COLUNAS_WEBHOOK} "
                    "FROM public.conector_ia_webhooks "
                    "WHERE empresa_id = %s ORDER BY criada_em DESC",
                    (str(empresa_id),),
                )
                linhas = cur.fetchall()
                conn.commit()
        except Exception as e:
            return _erro_banco("webhooks-listar", e)
        if not acesso["total"]:
            linhas = [w for w in linhas
                      if str(w.get("usuario_id") or "")
                      == str(ctx.get("usuario_id"))]
        return jsonify({
            "ok": True,
            "webhooks": [webhook_publico(w) for w in linhas],
            "eventos_disponiveis": [
                {"evento": evento, "descricao": descricao}
                for evento, descricao in EVENTOS_WEBHOOK.items()],
            "permissoes": acesso["permissoes"],
            "acesso_total": acesso["total"],
        }), 200

    # POST: cadastra. O segredo aparece só nesta resposta.
    dados = request.get_json(silent=True) or {}
    empresa_id, erro = _empresa_alvo(ctx, dados)
    if erro:
        return erro
    nome = str(dados.get("nome") or "").strip()
    if not nome or len(nome) > 80:
        return jsonify({
            "erro": "Dê um nome ao webhook (ex.: \"Automação da "
                    "contabilidade\"), com até 80 caracteres.",
            "codigo": "nome_invalido",
        }), 400
    eventos = validar_eventos_webhook(dados.get("eventos"))
    if not eventos:
        return jsonify({
            "erro": "Escolha ao menos um evento válido: "
                    + ", ".join(EVENTOS_WEBHOOK) + ".",
            "codigo": "eventos_invalidos",
            "eventos_disponiveis": list(EVENTOS_WEBHOOK),
        }), 400
    url_ok, _ips, erro_url = validar_url_webhook(
        dados.get("url"),
        resolver=_config_webhook("CONECTOR_IA_WEBHOOK_RESOLVER"))
    if erro_url:
        return jsonify({"erro": erro_url["mensagem"],
                        "codigo": erro_url["codigo"]}), 400
    ator = _ator(ctx)
    try:
        with _get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            acesso, erro = _checar_acesso(
                cur, ctx, empresa_id, "pode_webhooks")
            if erro:
                conn.commit()
                return erro
            cur.execute(
                f"SELECT {COLUNAS_WEBHOOK} "
                "FROM public.conector_ia_webhooks WHERE empresa_id = %s",
                (str(empresa_id),),
            )
            ativos = [w for w in cur.fetchall() if not w.get("revogada_em")]
            if len(ativos) >= MAX_WEBHOOKS_ATIVOS:
                return jsonify({
                    "erro": f"Limite de {MAX_WEBHOOKS_ATIVOS} webhooks "
                            "ativos por empresa. Revogue um antes de "
                            "cadastrar outro.",
                    "codigo": "limite_webhooks",
                }), 409
            segredo, prefixo = gerar_segredo_webhook()
            webhook_id = secrets.token_hex(16)
            cur.execute(
                "INSERT INTO public.conector_ia_webhooks "
                "(id, empresa_id, usuario_id, nome, url, segredo_hash, "
                " prefixo, eventos) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (webhook_id, str(empresa_id),
                 str(ctx.get("usuario_id") or "") or None, nome, url_ok,
                 hash_chave(segredo), prefixo, ",".join(eventos)),
            )
            _auditar(cur, webhook_id, str(empresa_id), "webhook_criado",
                     ",".join(eventos), "ok", 201, ator,
                     ctx.get("usuario_id"))
            conn.commit()
    except Exception as e:
        return _erro_banco("webhooks-criar", e)
    return jsonify({
        "ok": True,
        "webhook": {
            "id": webhook_id, "nome": nome,
            "url_mascarada": mascarar_url(url_ok), "prefixo": prefixo,
            "usuario_id": str(ctx.get("usuario_id") or "") or None,
            "eventos": eventos, "estado": "ativa",
        },
        # Única vez que o segredo aparece — depois, só o hash existe.
        "segredo": segredo,
        "aviso": "Copie o segredo agora: ele é mostrado uma única vez "
                 "e não pode ser recuperado. Use-o no seu receptor "
                 "para conferir o header X-EDRAS-Assinatura "
                 "(t=<timestamp>,v1=<HMAC-SHA256 de "
                 "\"<timestamp>.<corpo>\" com a chave SHA256(segredo)>).",
    }), 201


def _revogar_webhook_rota(webhook_id):
    ctx = _ctx_usuario()
    dados = request.get_json(silent=True) or {}
    empresa_id, erro = _empresa_alvo(ctx, dados)
    if erro:
        return erro
    try:
        with _get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            acesso, erro = _checar_acesso(
                cur, ctx, empresa_id, "pode_webhooks")
            if erro:
                conn.commit()
                return erro
            revogados, canceladas, erro = _revogar_webhooks_cur(
                cur, empresa_id, _ator(ctx), acesso, ctx, webhook_id)
            conn.commit()
            if erro:
                return erro
    except Exception as e:
        return _erro_banco("webhooks-revogar", e)
    return jsonify({
        "ok": True, "revogados": revogados,
        "entregas_canceladas": canceladas,
        "mensagem": "Webhook(s) revogado(s): nenhuma entrega pendente "
                    "será disparada. Cadastre um novo para reconectar.",
    }), 200


@conector_ia_bp.route("/api/conector-ia/webhooks/revogar-todos",
                      methods=["POST", "OPTIONS"])
@login_required_api
def webhooks_revogar_todos():
    return _revogar_webhook_rota(None)


@conector_ia_bp.route("/api/conector-ia/webhooks/<webhook_id>/revogar",
                      methods=["POST", "DELETE", "OPTIONS"])
@login_required_api
def webhook_revogar_um(webhook_id):
    return _revogar_webhook_rota(webhook_id)


def _webhook_no_alcance(cur, ctx, empresa_id, acesso, webhook_id):
    cur.execute(
        f"SELECT {COLUNAS_WEBHOOK} FROM public.conector_ia_webhooks "
        "WHERE id = %s LIMIT 1",
        (webhook_id,),
    )
    row = cur.fetchone()
    if not row or str(row.get("empresa_id")) != str(empresa_id) \
            or (not acesso["total"]
                and str(row.get("usuario_id") or "")
                != str(ctx.get("usuario_id"))):
        return None
    return row


@conector_ia_bp.route("/api/conector-ia/webhooks/<webhook_id>/teste",
                      methods=["POST", "OPTIONS"])
@login_required_api
def webhook_teste(webhook_id):
    """Enfileira um webhook.teste para conferir receptor e HMAC."""
    ctx = _ctx_usuario()
    dados = request.get_json(silent=True) or {}
    empresa_id, erro = _empresa_alvo(ctx, dados)
    if erro:
        return erro
    try:
        with _get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            acesso, erro = _checar_acesso(
                cur, ctx, empresa_id, "pode_webhooks")
            if erro:
                conn.commit()
                return erro
            webhook = _webhook_no_alcance(
                cur, ctx, empresa_id, acesso, webhook_id)
            if not webhook:
                return jsonify({"erro": "Webhook não encontrado.",
                                "codigo": "nao_encontrado"}), 404
            if webhook.get("revogada_em"):
                return jsonify({
                    "erro": "Este webhook foi revogado. Cadastre um "
                            "novo para testar.",
                    "codigo": "webhook_revogado",
                }), 409
            entrega_id = _inserir_entrega_cur(
                cur, webhook, EVENTO_TESTE_WEBHOOK,
                {"mensagem": "Evento de teste do EDRAS 360°: se o "
                             "X-EDRAS-Assinatura confere, o receptor "
                             "está pronto."},
                None, datetime.now(timezone.utc))
            _auditar(cur, webhook_id, str(empresa_id),
                     "webhook_teste_enfileirado", EVENTO_TESTE_WEBHOOK,
                     "ok", 202, _ator(ctx), ctx.get("usuario_id"))
            conn.commit()
    except Exception as e:
        return _erro_banco("webhooks-teste", e)
    _disparar_worker_oportunista()
    return jsonify({
        "ok": True, "entrega_id": entrega_id, "estado": "pendente",
        "mensagem": "Evento de teste enfileirado; a entrega aparece "
                    "em GET /api/conector-ia/webhooks/<id>/entregas.",
    }), 202


@conector_ia_bp.route("/api/conector-ia/webhooks/<webhook_id>/entregas",
                      methods=["GET", "OPTIONS"])
@login_required_api
def webhook_entregas(webhook_id):
    ctx = _ctx_usuario()
    empresa_id, erro = _empresa_alvo(ctx)
    if erro:
        return erro
    try:
        with _get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            acesso, erro = _checar_acesso(
                cur, ctx, empresa_id, "pode_webhooks")
            if erro:
                conn.commit()
                return erro
            webhook = _webhook_no_alcance(
                cur, ctx, empresa_id, acesso, webhook_id)
            if not webhook:
                return jsonify({"erro": "Webhook não encontrado.",
                                "codigo": "nao_encontrado"}), 404
            cur.execute(
                f"SELECT {COLUNAS_ENTREGA} "
                "FROM public.conector_ia_webhook_entregas "
                "WHERE webhook_id = %s ORDER BY criada_em DESC LIMIT 50",
                (webhook_id,),
            )
            linhas = cur.fetchall()
            conn.commit()
    except Exception as e:
        return _erro_banco("webhooks-entregas", e)
    return jsonify({
        "ok": True, "webhook": webhook_publico(webhook),
        "entregas": [entrega_publica(e) for e in linhas],
    }), 200


@conector_ia_bp.route("/api/conector-ia/webhooks/processar",
                      methods=["POST", "OPTIONS"])
@login_required_api
def webhooks_processar():
    """DESTAQUE SERVERLESS (na prática): drenagem sob demanda.

    Força varredura de assinatura + entrega da fila da empresa.

    Só responsável/admin. O caminho normal é o worker periódico;
    isto serve para conferir na hora (timeout curto por entrega).
    """
    ctx = _ctx_usuario()
    dados = request.get_json(silent=True) or {}
    empresa_id, erro = _empresa_alvo(ctx, dados)
    if erro:
        return erro
    try:
        with _get_db() as conn, conn.cursor() as cur:
            _garantir_tabelas(cur)
            acesso, erro = _checar_responsavel(cur, ctx, empresa_id)
            if erro:
                conn.commit()
                return erro
            enfileiradas = verificar_assinaturas_webhook_cur(
                cur, empresa_id=empresa_id)
            _auditar(cur, None, str(empresa_id),
                     "webhooks_processamento_manual", None,
                     f"ok:enfileiradas:{enfileiradas}", 200,
                     _ator(ctx), ctx.get("usuario_id"))
            conn.commit()
        resumo = processar_fila_webhooks(
            _get_db,
            transporte=_config_webhook("CONECTOR_IA_WEBHOOK_TRANSPORTE"),
            resolver=_config_webhook("CONECTOR_IA_WEBHOOK_RESOLVER"),
            limite=5, empresa_id=empresa_id)
    except Exception as e:
        return _erro_banco("webhooks-processar", e)
    return jsonify({"ok": True,
                    "assinaturas_enfileiradas": enfileiradas,
                    "entregas": resumo}), 200


@conector_ia_bp.route("/api/conector-ia/openapi.json", methods=["GET"])
def openapi():
    """OpenAPI simples e público (sem segredo) para a ferramenta de IA."""
    def operacao(resumo, escopo):
        return {"get": {
            "summary": resumo,
            "security": [{"ChaveConector": []}],
            "parameters": [
                {"name": "data_inicio", "in": "query",
                 "schema": {"type": "string", "format": "date"}},
                {"name": "data_fim", "in": "query",
                 "schema": {"type": "string", "format": "date"}},
            ],
            "responses": {
                "200": {"description": "OK (somente leitura, empresa da chave)"},
                "401": {"description": "Sem chave, inválida, revogada ou expirada"},
                "403": {"description": f"Chave sem o escopo {escopo}"},
                "429": {"description": "Limite de chamadas por minuto"},
            },
        }}
    return jsonify({
        "openapi": "3.0.3",
        "info": {
            "title": "EDRAS 360° — Conector para IAs e ferramentas",
            "version": "1.1.0",
            "description": "Leitura do diagnóstico/relatório da empresa "
                           "dona da chave e webhooks de saída assinados "
                           "(HMAC-SHA256, header X-EDRAS-Assinatura "
                           "t=<timestamp>,v1=<hmac de "
                           "\"<timestamp>.<corpo>\" com a chave "
                           "SHA256(segredo)>; eventos: "
                           + ", ".join(EVENTOS_WEBHOOK)
                           + " e webhook.teste). Gere e revogue "
                           "conectores/webhooks em Configurações > "
                           "Conector IA & Ferramentas. Guia completo: "
                           "docs/CONECTOR_IA.md no repositório.",
        },
        "servers": [{"url": "https://sistemaedras.onrender.com"}],
        "components": {"securitySchemes": {"ChaveConector": {
            "type": "apiKey", "in": "header", "name": "X-API-Key",
        }}},
        "paths": {
            "/api/conector-ia/v1/quem-sou": {"get": {
                "summary": "Testa a chave e mostra nome/escopos do conector",
                "security": [{"ChaveConector": []}],
                "responses": {"200": {"description": "Chave válida"},
                              "401": {"description": "Chave inválida/revogada/expirada"}},
            }},
            "/api/conector-ia/v1/diagnostico": operacao(
                "Diagnóstico 360° (score, pilares, problemas)", "diagnostico:ler"),
            "/api/conector-ia/v1/relatorio": operacao(
                "Relatório completo (diagnóstico + indicadores)", "relatorio:ler"),
            "/api/conector-ia/webhooks": {
                "get": {"summary": "Lista webhooks da empresa "
                                   "(URL mascarada; sessão logada)"},
                "post": {"summary": "Cadastra webhook {nome, url "
                                    "HTTPS pública, eventos[]} e "
                                    "mostra o segredo uma vez "
                                    "(sessão logada)"},
            },
            "/api/conector-ia/webhooks/{id}/revogar": {
                "post": {"summary": "Revoga um webhook e cancela "
                                    "entregas pendentes"}},
            "/api/conector-ia/webhooks/revogar-todos": {
                "post": {"summary": "Revoga todos os webhooks e "
                                    "cancela entregas pendentes"}},
            "/api/conector-ia/webhooks/{id}/teste": {
                "post": {"summary": "Enfileira evento webhook.teste"}},
            "/api/conector-ia/webhooks/{id}/entregas": {
                "get": {"summary": "Estado das últimas entregas "
                                   "(pendente/entregue/retry/falhou/"
                                   "cancelada)"}},
        },
        "x-webhooks-eventos": {
            evento: descricao
            for evento, descricao in EVENTOS_WEBHOOK.items()
        },
    }), 200
