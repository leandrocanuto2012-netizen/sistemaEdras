-- EDRAS 360 — corrige os erros 500 (resumo-360 e carteira-360)
-- Causa provável: o código consulta colunas que podem não existir no banco.
-- Rodar no Supabase → SQL Editor. Idempotente: pode rodar mais de uma vez.
-- Idempotente também em banco novo: tabela que ainda não existe é pulada.

ALTER TABLE public.empresas
  ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now();

DO $$
BEGIN
  IF to_regclass('public.ecac_situacao_fiscal') IS NOT NULL THEN
    ALTER TABLE public.ecac_situacao_fiscal
      ADD COLUMN IF NOT EXISTS importado_em timestamptz NOT NULL DEFAULT now();
  END IF;
  IF to_regclass('public.regras_diagnostico') IS NOT NULL THEN
    ALTER TABLE public.regras_diagnostico
      ADD COLUMN IF NOT EXISTS ativa boolean NOT NULL DEFAULT true;
  END IF;
END $$;

-- Conferência (deve listar as 3 colunas):
SELECT table_name, column_name
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name IN ('empresas', 'ecac_situacao_fiscal', 'regras_diagnostico')
  AND column_name IN ('created_at', 'importado_em', 'ativa')
ORDER BY table_name, column_name;
