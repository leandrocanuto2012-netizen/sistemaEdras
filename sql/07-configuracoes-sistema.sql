-- EDRAS 360° — Configurações da LcAdvisory (CNPJ e links)
-- Migração 07 — 2026-12-11
--
-- A tabela também é criada sozinha na primeira chamada dos endpoints
-- (CREATE TABLE IF NOT EXISTS em routes/routes_configuracoes.py), então
-- este arquivo é a referência/manual — rode no Supabase se preferir
-- criar antes do primeiro uso.
--
-- Desenho: chave-valor simples. Chaves usadas:
--   cnpj_lcadvisory  — CNPJ da LcAdvisory (só dígitos, 14). Aparece no
--                       contrato de adesão no lugar de [PREENCHER].
--   link_facebook    — URL do Facebook (vazio = logo sem link).
--   link_linkedin    — URL do LinkedIn (vazio = logo sem link).
--   link_franq       — URL da FranQ (vazio = logo sem link).
-- Os 3 links viram links nas logos da faixa "Comece pelo diagnóstico"
-- do site (nova aba). Escrita só pelo admin; a leitura pública devolve
-- só esses 4 campos — nada sensível.

CREATE TABLE IF NOT EXISTS public.configuracoes_sistema (
    chave VARCHAR(60) PRIMARY KEY,
    valor TEXT NULL,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
