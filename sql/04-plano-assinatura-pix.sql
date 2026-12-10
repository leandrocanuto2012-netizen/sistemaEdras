-- ============================================================================
-- EDRAS 360° — Planos, Assinaturas e Pix Automático
-- Arquivo: sql/04-plano-assinatura-pix.sql
-- Como executar: no Supabase, abrir o SQL Editor e rodar este arquivo
-- inteiro, DEPOIS de sql/01, sql/02 e sql/03. Rodar 1 vez.
-- Idempotente: CREATE TABLE IF NOT EXISTS + ADD COLUMN IF NOT EXISTS.
--
-- MODELO COMERCIAL (decisão LEANDRO1, 2026-12-10):
-- - EDRAS360 (mensal): 6 meses grátis (TRIAL 180 dias); depois R$ 9,90/mês
--   por empresa, via Pix Automático (autorização registrada em
--   pix_automatico_autorizacoes; a cobrança só começa após o trial e só
--   quando o PSP estiver configurado no Render).
-- - ANTECIPADO (Compra Antecipada): R$ 30,00 uma única vez, via Pix, e
--   12 meses isento de mensalidade. Válido SOMENTE para os 100 primeiros
--   assinantes (o limite é contado pelo código em
--   routes/routes_saas.py:_vagas_antecipado_restantes). Após os 12 meses,
--   a assinatura passa para o plano mensal EDRAS360, salvo cancelamento.
--
-- DECISÕES DE MODELO (ler antes de mudar):
-- 1. empresa_id é TEXT (e não UUID nem INTEGER), pelo mesmo motivo de
--    sql/01: o runtime resolve o id da empresa como texto e o tipo real
--    da coluna empresas.id no Supabase não é garantido pelo repositório.
--    Por isso NÃO há FOREIGN KEY de empresa_id para empresas(id).
-- 2. Se as tabelas planos/assinaturas já existirem (criadas por um
--    db.create_all() antigo, com ids INTEGER), os ADD COLUMN IF NOT
--    EXISTS abaixo completam as colunas que o código novo usa; o código
--    usa RETURNING id::text, que funciona com id inteiro ou UUID.
-- 3. RLS habilitado com política permissiva (a proteção real é a API:
--    login obrigatório + área ADM). O acesso do app usa a connection
--    string do Supabase (service role), que não é bloqueado por RLS.
-- ============================================================================

-- --------------------------------------------------------------------------
-- 1. PLANOS (catálogo vigente — espelho de services/saas.py:CATALOGO_PLANOS)
-- --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.planos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    codigo TEXT NOT NULL UNIQUE,
    nome TEXT NOT NULL,
    valor_mensal NUMERIC(10, 2) NOT NULL DEFAULT 0,
    valor_unico NUMERIC(10, 2),
    trial_dias INTEGER,
    meses_isento INTEGER,
    limite_vagas INTEGER,
    modulos_json TEXT,
    pix_automatico BOOLEAN NOT NULL DEFAULT false
);

ALTER TABLE public.planos ADD COLUMN IF NOT EXISTS valor_unico NUMERIC(10, 2);
ALTER TABLE public.planos ADD COLUMN IF NOT EXISTS trial_dias INTEGER;
ALTER TABLE public.planos ADD COLUMN IF NOT EXISTS meses_isento INTEGER;
ALTER TABLE public.planos ADD COLUMN IF NOT EXISTS limite_vagas INTEGER;
ALTER TABLE public.planos ADD COLUMN IF NOT EXISTS modulos_json TEXT;
ALTER TABLE public.planos ADD COLUMN IF NOT EXISTS pix_automatico BOOLEAN NOT NULL DEFAULT false;

-- Sementes dos dois planos vigentes (não duplica se rodar de novo).
INSERT INTO public.planos (codigo, nome, valor_mensal, valor_unico, trial_dias, meses_isento, limite_vagas, modulos_json, pix_automatico)
SELECT 'EDRAS360', 'EDRAS 360°', 9.90, NULL, 180, NULL, NULL,
       '["DASHBOARD","CONSULTORIA_360","SUCESSAO","PLANEJAMENTO_FISCAL","ERP"]', true
WHERE NOT EXISTS (SELECT 1 FROM public.planos WHERE codigo = 'EDRAS360');

INSERT INTO public.planos (codigo, nome, valor_mensal, valor_unico, trial_dias, meses_isento, limite_vagas, modulos_json, pix_automatico)
SELECT 'ANTECIPADO', 'Compra Antecipada — 12 meses', 0, 30.00, NULL, 12, 100,
       '["DASHBOARD","CONSULTORIA_360","SUCESSAO","PLANEJAMENTO_FISCAL","ERP"]', false
WHERE NOT EXISTS (SELECT 1 FROM public.planos WHERE codigo = 'ANTECIPADO');

-- --------------------------------------------------------------------------
-- 2. ASSINATURAS (uma por empresa; a mais recente vale)
--    status: TRIAL | ATIVA | AGUARDANDO_PAGAMENTO | INADIMPLENTE | CANCELADA
--    pix_automatico_status: PENDENTE | AGUARDANDO_PSP | AGUARDANDO_APROVACAO
--    | ATIVA | ISENTO | CANCELADA
-- --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.assinaturas (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    empresa_id TEXT NOT NULL,
    plano_codigo TEXT NOT NULL DEFAULT 'EDRAS360',
    status TEXT NOT NULL DEFAULT 'TRIAL',
    trial_ate TIMESTAMPTZ,
    pago_ate TIMESTAMPTZ,
    valor_mensal NUMERIC(10, 2) NOT NULL DEFAULT 9.90,
    pagamento_unico_valor NUMERIC(10, 2),
    pix_automatico_status TEXT NOT NULL DEFAULT 'PENDENTE',
    mp_preapproval_id TEXT,
    mp_payment_id TEXT,
    atualizada_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE public.assinaturas ADD COLUMN IF NOT EXISTS plano_codigo TEXT NOT NULL DEFAULT 'EDRAS360';
ALTER TABLE public.assinaturas ADD COLUMN IF NOT EXISTS trial_ate TIMESTAMPTZ;
ALTER TABLE public.assinaturas ADD COLUMN IF NOT EXISTS pago_ate TIMESTAMPTZ;
ALTER TABLE public.assinaturas ADD COLUMN IF NOT EXISTS valor_mensal NUMERIC(10, 2) NOT NULL DEFAULT 9.90;
ALTER TABLE public.assinaturas ADD COLUMN IF NOT EXISTS pagamento_unico_valor NUMERIC(10, 2);
ALTER TABLE public.assinaturas ADD COLUMN IF NOT EXISTS pix_automatico_status TEXT NOT NULL DEFAULT 'PENDENTE';
ALTER TABLE public.assinaturas ADD COLUMN IF NOT EXISTS mp_preapproval_id TEXT;
ALTER TABLE public.assinaturas ADD COLUMN IF NOT EXISTS mp_payment_id TEXT;
ALTER TABLE public.assinaturas ADD COLUMN IF NOT EXISTS atualizada_em TIMESTAMPTZ NOT NULL DEFAULT now();

CREATE INDEX IF NOT EXISTS idx_assinaturas_empresa ON public.assinaturas (empresa_id);
CREATE INDEX IF NOT EXISTS idx_assinaturas_plano_status ON public.assinaturas (plano_codigo, status);

-- --------------------------------------------------------------------------
-- 3. AUTORIZAÇÕES DO PIX AUTOMÁTICO (consentimento do cliente)
--    status: REGISTRADA | ATIVA | CANCELADA
--    psp: NENHUM (sem PSP configurado) | mercadopago
-- --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.pix_automatico_autorizacoes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    empresa_id TEXT NOT NULL,
    usuario_id TEXT,
    cpf TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'REGISTRADA',
    psp TEXT NOT NULL DEFAULT 'NENHUM',
    origem TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizada_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_pix_autorizacoes_empresa ON public.pix_automatico_autorizacoes (empresa_id);

-- --------------------------------------------------------------------------
-- 4. RLS (mesmo padrão de sql/01: proteção real é a API)
-- --------------------------------------------------------------------------
ALTER TABLE public.planos ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_planos_all ON public.planos;
CREATE POLICY p_planos_all ON public.planos FOR ALL USING (true) WITH CHECK (true);

ALTER TABLE public.assinaturas ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_assinaturas_all ON public.assinaturas;
CREATE POLICY p_assinaturas_all ON public.assinaturas FOR ALL USING (true) WITH CHECK (true);

ALTER TABLE public.pix_automatico_autorizacoes ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_pix_autorizacoes_all ON public.pix_automatico_autorizacoes;
CREATE POLICY p_pix_autorizacoes_all ON public.pix_automatico_autorizacoes FOR ALL USING (true) WITH CHECK (true);

-- Conferência (deve listar as 3 tabelas e os 2 planos):
SELECT 'planos' AS tabela, codigo, nome, valor_mensal, valor_unico FROM public.planos ORDER BY codigo;
SELECT table_name FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_name IN ('planos', 'assinaturas', 'pix_automatico_autorizacoes')
ORDER BY table_name;
