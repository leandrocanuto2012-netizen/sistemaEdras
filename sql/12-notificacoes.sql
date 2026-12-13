-- EDRAS 360° — Configuração de notificações (e-mail e celular/WhatsApp).
-- Idempotente e tolerante: pode rodar mais de uma vez. O sistema também
-- cria estas tabelas sozinho no primeiro uso (services/notificacoes.py);
-- este arquivo é para quem preferir rodar a migração manualmente.
-- Preferência por usuário/empresa com opt-in registrado; registros de
-- auditoria de preferência e de cada tentativa de envio (enviada, não
-- enviada com motivo, falha ou teste interno com destino fictício).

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

-- Anti-spam: o mesmo aviso (dedup_chave) só é tratado uma vez por
-- usuário e canal.
CREATE UNIQUE INDEX IF NOT EXISTS idx_notificacao_registros_dedup
    ON public.notificacao_registros (usuario_chave, canal, dedup_chave)
    WHERE dedup_chave IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_notificacao_registros_usuario
    ON public.notificacao_registros (usuario_chave, criado_em DESC);
