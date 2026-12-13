-- EDRAS 360° — Conector para IAs e ferramentas (chaves de API por empresa)
-- As tabelas também são criadas sozinhas pelo código na primeira
-- utilização (routes/routes_conector_ia.py); este arquivo é o espelho
-- para rodar manualmente no Supabase, se preferir.
-- A chave é mostrada uma única vez ao usuário; no banco fica só o
-- hash SHA-256 e um prefixo curto de identificação. Escopo somente
-- leitura (diagnostico:ler / relatorio:ler) da própria empresa.
-- A auditoria registra uso e gestão (criar/revogar um/revogar todos,
-- quem e quando) — nunca a chave nem o hash.
--
-- Acesso por funcionário: admin global e o responsável da empresa
-- (perfil ADMIN_CLIENTE em public.usuarios) têm acesso total. Outro
-- usuário da empresa (ex.: GESTOR) só acessa com linha ativa em
-- conector_ia_liberacoes: pode_gerar / pode_usar / pode_ler /
-- pode_revogar / pode_revogar_todas + escopos_teto (teto de escopos
-- que ele pode gerar/usar). Sem liberação ativa = 403 nas rotas de
-- gestão, checado no servidor a cada chamada. Revogar a liberação
-- revoga junto as chaves ativas daquele usuário (efeito imediato).
-- A auditoria ganha usuario_id (dono da chave / alvo da liberação).
-- Limite do modelo atual: não há cadastro de funcionário novo no
-- EDRAS — a liberação vale para usuários já existentes da empresa.
--
-- Webhooks de saída: conector_ia_webhooks (URL HTTPS pública
-- anti-SSRF, eventos diagnostico.gerado / assinatura.vencendo /
-- assinatura.vencida, segredo mostrado uma vez e guardado só como
-- hash SHA-256 — a chave de assinatura HMAC é esse hash) e
-- conector_ia_webhook_entregas (fila persistida com retry/backoff,
-- estado por entrega, dedup de assinatura). Funcionário só gerencia
-- webhook com pode_webhooks na liberação; revogar a liberação
-- revoga os webhooks dele e cancela as entregas pendentes.
-- A auditoria registra criar/enfileirar/entregar/revogar webhook
-- (chave_id = id do webhook) — nunca o segredo nem a URL completa.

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
    usuario_id TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE public.conector_ia_auditoria
    ADD COLUMN IF NOT EXISTS usuario_id TEXT;

CREATE INDEX IF NOT EXISTS idx_conector_ia_auditoria_empresa
    ON public.conector_ia_auditoria (empresa_id, id DESC);

CREATE TABLE IF NOT EXISTS public.conector_ia_liberacoes (
    empresa_id TEXT NOT NULL,
    usuario_id TEXT NOT NULL,
    pode_gerar BOOLEAN NOT NULL DEFAULT FALSE,
    pode_usar BOOLEAN NOT NULL DEFAULT FALSE,
    pode_ler BOOLEAN NOT NULL DEFAULT FALSE,
    pode_revogar BOOLEAN NOT NULL DEFAULT FALSE,
    pode_revogar_todas BOOLEAN NOT NULL DEFAULT FALSE,
    pode_webhooks BOOLEAN NOT NULL DEFAULT FALSE,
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
