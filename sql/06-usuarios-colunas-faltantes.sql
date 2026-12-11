-- sql/06-usuarios-colunas-faltantes.sql
-- EDRAS 360 — colunas que o código usa mas a tabela viva não tem.
--
-- Causa encontrada 2026-12-11: o registro (POST /api/saas/registro) retornou
-- 201, mas o login sempre devolvia 401. O motivo: `_inserir` insere SOMENTE
-- as colunas que existem na tabela viva (silenciosamente descarta as demais).
-- A tabela public.usuarios tinha só id, empresa_id, nome, email, role e
-- criado_em — sem senha_hash, perfil e ativo. O usuário foi criado SEM senha,
-- então nenhuma senha passava no login.
--
-- Rode no SQL Editor do projeto Supabase do EDRAS. Idempotente.
ALTER TABLE public.usuarios ADD COLUMN IF NOT EXISTS senha_hash TEXT;
ALTER TABLE public.usuarios ADD COLUMN IF NOT EXISTS perfil TEXT;
ALTER TABLE public.usuarios ADD COLUMN IF NOT EXISTS ativo BOOLEAN NOT NULL DEFAULT TRUE;
