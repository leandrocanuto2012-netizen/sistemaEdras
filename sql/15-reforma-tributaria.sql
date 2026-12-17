-- EDRAS 360 — Reforma Tributária IBS/CBS (17/12/2026)
-- Documental: o servidor cria as colunas na hora (ADD COLUMN IF NOT
-- EXISTS), sem migração manual obrigatória. Rodar no Supabase do
-- EDRAS (ref uzrxpzvjogswnyzssxky) apenas se quiser adiantar.
-- O EDRAS não emite nota fiscal: acompanha a transição (antiga ativa
-- para período anterior, transição 2026, nova 2027+).

ALTER TABLE public.clientes_consultoria
  ADD COLUMN IF NOT EXISTS cnae_principal TEXT,
  ADD COLUMN IF NOT EXISTS cnaes_secundarios TEXT,
  ADD COLUMN IF NOT EXISTS regime_tributario TEXT,
  ADD COLUMN IF NOT EXISTS normativa_fiscal TEXT;

ALTER TABLE public.planejamentos_fiscais
  ADD COLUMN IF NOT EXISTS normativa_fiscal TEXT,
  ADD COLUMN IF NOT EXISTS competencia_referencia TEXT,
  ADD COLUMN IF NOT EXISTS opcao_regime_regular BOOLEAN;
