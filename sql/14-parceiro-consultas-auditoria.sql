-- Auditoria da consulta de parceiro (banco) pelo número da conta
-- (GET /api/parceiro/cliente/<numero>, chave de integração obrigatória
-- via EDRAS_PARCEIRO_API_KEYS). O código cria a tabela sozinho na
-- primeira consulta (padrão do repo); este arquivo é o espelho do DDL
-- para quem preferir rodar manualmente no Supabase do EDRAS.
-- A chave de integração NUNCA é gravada: só a impressão digital
-- (SHA-256 truncado) para identificar qual chave consultou.
CREATE TABLE IF NOT EXISTS public.parceiro_consultas_auditoria (
    id BIGSERIAL PRIMARY KEY,
    consultado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    numero_conta TEXT,
    resultado TEXT NOT NULL,
    ip TEXT,
    chave_impressao TEXT
);
