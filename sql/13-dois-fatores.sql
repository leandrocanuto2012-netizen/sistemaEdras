-- EDRAS 360° — Verificação em 2 etapas (2FA)
-- O sistema cria estas tabelas sozinho no primeiro uso
-- (routes/routes_dois_fatores.py); este arquivo é o mesmo DDL para
-- rodar manual no SQL Editor do Supabase, se preferir.
-- O segredo TOTP fica cifrado; códigos de recuperação, só como hash.

CREATE TABLE IF NOT EXISTS public.dois_fatores_usuarios (
    usuario_id TEXT PRIMARY KEY,
    empresa_id TEXT NULL,
    email TEXT NULL,
    ativo BOOLEAN NOT NULL DEFAULT FALSE,
    segredo_cifrado TEXT NULL,
    pendente_cifrado TEXT NULL,
    pendente_expira_em TIMESTAMPTZ NULL,
    metodo_email BOOLEAN NOT NULL DEFAULT FALSE,
    ativado_em TIMESTAMPTZ NULL,
    desativado_em TIMESTAMPTZ NULL,
    ultimo_contador BIGINT NULL,
    falhas INTEGER NOT NULL DEFAULT 0,
    bloqueado_ate TIMESTAMPTZ NULL,
    email_codigo_hash TEXT NULL,
    email_expira_em TIMESTAMPTZ NULL,
    email_ultimo_envio TIMESTAMPTZ NULL,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.dois_fatores_recuperacao (
    id BIGSERIAL PRIMARY KEY,
    usuario_id TEXT NOT NULL,
    codigo_hash TEXT NOT NULL UNIQUE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    usado_em TIMESTAMPTZ NULL
);
CREATE INDEX IF NOT EXISTS idx_dois_fatores_recuperacao_usuario
    ON public.dois_fatores_recuperacao (usuario_id, usado_em);
CREATE TABLE IF NOT EXISTS public.dois_fatores_desafios (
    token_hash TEXT PRIMARY KEY,
    usuario_id TEXT NOT NULL,
    empresa_id TEXT NULL,
    email TEXT NULL,
    role TEXT NULL,
    troca_obrigatoria BOOLEAN NOT NULL DEFAULT FALSE,
    origem TEXT NULL,
    tentativas INTEGER NOT NULL DEFAULT 0,
    email_codigo_hash TEXT NULL,
    email_expira_em TIMESTAMPTZ NULL,
    email_enviados INTEGER NOT NULL DEFAULT 0,
    email_ultimo_envio TIMESTAMPTZ NULL,
    expira_em TIMESTAMPTZ NOT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_dois_fatores_desafios_usuario
    ON public.dois_fatores_desafios (usuario_id, expira_em);
CREATE TABLE IF NOT EXISTS public.dois_fatores_exigencias (
    empresa_id TEXT PRIMARY KEY,
    exigir BOOLEAN NOT NULL DEFAULT FALSE,
    prazo_ate TIMESTAMPTZ NULL,
    aviso TEXT NULL,
    definido_por TEXT NULL,
    definido_em TIMESTAMPTZ NULL,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.dois_fatores_auditoria (
    id BIGSERIAL PRIMARY KEY,
    usuario_id TEXT NULL,
    empresa_id TEXT NULL,
    email TEXT NULL,
    evento TEXT NOT NULL,
    detalhe TEXT NULL,
    ip TEXT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_dois_fatores_auditoria_usuario
    ON public.dois_fatores_auditoria (usuario_id, criado_em DESC);
