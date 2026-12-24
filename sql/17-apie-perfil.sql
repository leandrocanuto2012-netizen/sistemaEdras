-- APIE — Análise do Perfil do Investidor Empresário.
-- Criada sozinha na primeira utilização (services/apie_perfil.py);
-- este arquivo espelha o DDL para registro/migração manual.
CREATE TABLE IF NOT EXISTS public.apie_perfis (
    id BIGSERIAL PRIMARY KEY,
    escopo_tipo TEXT NOT NULL,
    escopo_id TEXT NOT NULL,
    empresa_id TEXT,
    cliente_id BIGINT,
    respondido_por TEXT,
    respostas JSONB NOT NULL,
    pontuacao NUMERIC(5,2) NOT NULL,
    perfil TEXT NOT NULL,
    leitura_empresario TEXT NOT NULL,
    versao TEXT NOT NULL,
    respondido_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    valido_ate TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_apie_perfis_escopo
    ON public.apie_perfis (escopo_tipo, escopo_id, respondido_em DESC);
