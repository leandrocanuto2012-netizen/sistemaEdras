-- EDRAS 360° — Pagamentos Pix da Compra Antecipada (R$ 30,00)
-- Migração 08 — 2026-12-11
--
-- A tabela também é criada sozinha na primeira chamada dos endpoints
-- (CREATE TABLE IF NOT EXISTS em routes/routes_saas.py), então este
-- arquivo é a referência/manual — rode no Supabase se preferir criar
-- antes do primeiro uso.
--
-- Desenho: uma linha por pagamento criado no Mercado Pago, com o QR
-- Code (copia e cola + imagem base64) e o status. Serve para a tela do
-- Pix sobreviver ao reload (o usuário que voltar vê o mesmo Pix) e para
-- a retentativa não criar cobrança duplicada (a mesma X-Idempotency-Key
-- devolve o mesmo pagamento). A isenção de 12 meses só é ativada pelo
-- webhook, quando o pagamento é aprovado — o pagamento pendente NÃO
-- isenta nada.
--
-- Status: o do Mercado Pago (pending | approved | rejected |
-- cancelled). Uma linha por payment_id (UNIQUE): a retentativa com a
-- mesma chave de idempotência atualiza a linha em vez de duplicar.

CREATE TABLE IF NOT EXISTS public.pagamentos_antecipado (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assinatura_id TEXT NOT NULL,
    empresa_id TEXT NOT NULL,
    payment_id TEXT NOT NULL UNIQUE,
    qr_code TEXT NULL,
    qr_code_base64 TEXT NULL,
    valor NUMERIC(10, 2) NOT NULL DEFAULT 30.00,
    status TEXT NOT NULL DEFAULT 'pending',
    motivo TEXT NULL,
    external_reference TEXT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    pago_em TIMESTAMPTZ NULL
);

CREATE INDEX IF NOT EXISTS idx_pagamentos_antecipado_assinatura
    ON public.pagamentos_antecipado (assinatura_id, criado_em DESC);
CREATE INDEX IF NOT EXISTS idx_pagamentos_antecipado_empresa
    ON public.pagamentos_antecipado (empresa_id);
