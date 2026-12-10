-- ============================================================================
-- EDRAS 360° — Renomear colunas do PSP (Mercado Pago -> genérico)
-- Arquivo: sql/05-renomeia-colunas-psp.sql
-- Como executar: no Supabase, abrir o SQL Editor e rodar este arquivo
-- inteiro, DEPOIS de sql/04. Rodar 1 vez.
-- Idempotente: blocos DO com checagem de existência da coluna.
--
-- MOTIVO: a troca de provedor de pagamento (Mercado Pago -> Banco Inter,
-- decisão LEANDRO1, 2026-12-10) usa nomes genéricos de pagamento. As
-- colunas mp_preapproval_id / mp_payment_id passam a se chamar
-- psp_recorrencia_id (idRec do Pix Automático no Inter) e
-- psp_pagamento_id (txid do Pix único de R$ 30,00 no Inter).
-- O código novo lê a coluna nova quando ela existe e aceita a coluna
-- antiga até esta migração rodar — nenhum dado é perdido e a renomeação
-- preserva os valores já gravados.
-- ============================================================================

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'assinaturas'
          AND column_name = 'mp_preapproval_id'
    ) AND NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'assinaturas'
          AND column_name = 'psp_recorrencia_id'
    ) THEN
        ALTER TABLE public.assinaturas
            RENAME COLUMN mp_preapproval_id TO psp_recorrencia_id;
    END IF;
END $$;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'assinaturas'
          AND column_name = 'mp_payment_id'
    ) AND NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'assinaturas'
          AND column_name = 'psp_pagamento_id'
    ) THEN
        ALTER TABLE public.assinaturas
            RENAME COLUMN mp_payment_id TO psp_pagamento_id;
    END IF;
END $$;

-- Conferência (deve listar psp_recorrencia_id e psp_pagamento_id):
SELECT column_name FROM information_schema.columns
WHERE table_schema = 'public' AND table_name = 'assinaturas'
  AND column_name IN ('psp_recorrencia_id', 'psp_pagamento_id')
ORDER BY column_name;
