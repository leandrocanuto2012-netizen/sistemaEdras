-- EDRAS 360° — Recuperação de senha (admin-mediated, sem envio de e-mail)
-- Migração 06 — 2026-12-11
--
-- A tabela também é criada sozinha na primeira chamada dos endpoints
-- (CREATE TABLE IF NOT EXISTS em routes/routes_recuperacao.py), então
-- este arquivo é a referência/manual — rode no Supabase se preferir
-- criar antes do primeiro uso.
--
-- Desenho: a senha temporária NÃO substitui a senha atual do usuário.
-- O hash dela fica na linha do pedido (senha_temporaria_hash) e o login
-- aceita a temporária como credencial alternativa enquanto o pedido
-- estiver APROVADO, sem uso e sem expirar. Só o hash é guardado, nunca
-- o texto da senha temporária.
--
-- Status: PENDENTE (aguardando o admin) | APROVADO (temporária ativa)
--   | RECUSADO (admin recusou) | USADO (trocou a senha) | EXPIRADO
--   (24h sem uso) | CANCELADO (usuário lembrou a senha) | IGNORADO
--   (e-mail desconhecido/inativo — só serve para o rate limit, nunca
--   aparece na lista do admin).

CREATE TABLE IF NOT EXISTS public.recuperacao_senha (
    id SERIAL PRIMARY KEY,
    email VARCHAR(160) NOT NULL,
    usuario_id INTEGER NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDENTE',
    senha_temporaria_hash VARCHAR(255) NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    aprovado_em TIMESTAMPTZ NULL,
    aprovado_por VARCHAR(160) NULL,
    expira_em TIMESTAMPTZ NULL,
    usado_em TIMESTAMPTZ NULL
);

CREATE INDEX IF NOT EXISTS idx_recuperacao_email_criado
    ON public.recuperacao_senha (email, criado_em DESC);
CREATE INDEX IF NOT EXISTS idx_recuperacao_usuario_status
    ON public.recuperacao_senha (usuario_id, status);
