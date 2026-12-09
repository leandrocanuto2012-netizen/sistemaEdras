-- ============================================================================
-- EDRAS 360° — Cadastro completo do lead (site público)
-- Arquivo: sql/supabase_lead_completo.sql
-- Como executar: no Supabase, abrir o SQL Editor e rodar este arquivo
-- DEPOIS de sql/supabase_cadastro_sucessao_fiscal.sql (que cria a tabela
-- leads_site). Rodar 1 vez. Idempotente: ADD COLUMN IF NOT EXISTS +
-- índice IF NOT EXISTS — pode rodar mais de uma vez sem erro.
--
-- O QUE FAZ: acrescenta a coluna leads_site.dados_completos (JSONB), onde
-- o endpoint público POST /api/public/lead-completo guarda o cadastro
-- completo enviado pelo site (static/site.html): dados pessoais, endereço,
-- renda, cônjuge, patrimônio, investimentos, bancos, cartões, metas,
-- seguros e documentos anexados (base64, até 5 MB cada). O lead continua
-- sendo só um lead: o ADM revisa em static/cadastro-cliente.html e
-- converte em cliente — a conversão copia esses dados para
-- clientes_consultoria e as sub-tabelas (patrimônio, investimentos,
-- bancos, cartões, metas, seguros, documentos).
--
-- NÃO edite sql/supabase_cadastro_sucessao_fiscal.sql: ele já foi
-- entregue e pode já ter sido rodado. Esta é uma migração à parte.
--
-- ORDEM DAS MIGRAÇÕES (rodar nesta ordem no Supabase):
--   1. sql/supabase_cadastro_sucessao_fiscal.sql (12 tabelas)
--   2. sql/supabase_lead_completo.sql (esta — coluna dados_completos)
--   3. sql/21-corrige-colunas-500.sql (correção das colunas do resumo 360,
--      se ainda não tiver sido rodada)
-- ============================================================================

ALTER TABLE public.leads_site
  ADD COLUMN IF NOT EXISTS dados_completos JSONB NOT NULL DEFAULT '{}'::jsonb;

CREATE INDEX IF NOT EXISTS idx_leads_site_dados_completos
  ON public.leads_site USING gin (dados_completos);

-- Conferência (rodar depois, no SQL Editor): deve listar a coluna.
-- SELECT column_name, data_type
-- FROM information_schema.columns
-- WHERE table_schema = 'public' AND table_name = 'leads_site'
--   AND column_name = 'dados_completos';
