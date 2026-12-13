-- EDRAS 360° — Vínculo empresa EDRAS <-> empresa LcA-ERP (ponte/ecossistema)
-- A tabela também é criada sozinha pelo código na primeira utilização
-- (routes/routes_ponte_erp.py, DDL_VINCULOS); este arquivo é o espelho
-- para rodar manualmente no Supabase, se preferir.
-- Um código do LcA-ERP só pode estar vinculado a UMA empresa do EDRAS
-- (índice único) — o selo de ecossistema nunca mistura empresas.

CREATE TABLE IF NOT EXISTS public.ponte_erp_vinculos (
    empresa_id TEXT PRIMARY KEY,
    erp_empresa_id BIGINT NOT NULL,
    vinculado_por TEXT,
    vinculado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_ponte_erp_vinculos_erp
    ON public.ponte_erp_vinculos (erp_empresa_id);
