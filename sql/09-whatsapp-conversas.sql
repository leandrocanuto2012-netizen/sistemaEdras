-- 09 — Bot de WhatsApp Business (conversas por telefone)
-- Rodar 1 vez. Idempotente: CREATE TABLE IF NOT EXISTS.
-- A tabela também se cria sozinha no primeiro webhook (DDL preguiçoso
-- em routes/routes_whatsapp.py); este arquivo é só para rodar manual.
CREATE TABLE IF NOT EXISTS public.whatsapp_conversas (
    telefone VARCHAR(30) PRIMARY KEY,
    estado VARCHAR(30) NOT NULL DEFAULT 'INICIO',
    dados JSONB NOT NULL DEFAULT '{}'::jsonb,
    ultima_mensagem_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
