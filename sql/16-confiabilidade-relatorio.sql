-- EDRAS 360° — Confiabilidade do relatório (Bronze/Prata/Ouro validado)
-- Leandro, 22/12/2026: Prata/Ouro só valem após termo LGPD novo da
-- elevação + validação do administrador no Console ADM.
-- Idempotente. O app também cria no primeiro uso (services/
-- confiabilidade_relatorio.py); rodar aqui é opcional/antecipado.

CREATE TABLE IF NOT EXISTS public.confiabilidade_niveis (
    escopo_tipo TEXT NOT NULL,
    escopo_id TEXT NOT NULL,
    empresa_id TEXT NULL,
    cliente_id BIGINT NULL,
    nivel_efetivo TEXT NOT NULL DEFAULT 'BRONZE',
    validado_por TEXT NULL,
    validado_em TIMESTAMPTZ NULL,
    protocolo_termo TEXT NULL,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (escopo_tipo, escopo_id)
);

CREATE TABLE IF NOT EXISTS public.confiabilidade_elevacoes (
    id BIGSERIAL PRIMARY KEY,
    escopo_tipo TEXT NOT NULL,
    escopo_id TEXT NOT NULL,
    empresa_id TEXT NULL,
    cliente_id BIGINT NULL,
    nome TEXT NULL,
    tipo_pessoa TEXT NULL,
    documento_mascarado TEXT NULL,
    nivel_atual TEXT NOT NULL,
    nivel_pretendido TEXT NOT NULL,
    status TEXT NOT NULL,
    itens_json TEXT NOT NULL DEFAULT '[]',
    termo_versao TEXT NULL,
    termo_hash TEXT NULL,
    protocolo TEXT NULL,
    aceito_por TEXT NULL,
    aceito_em TIMESTAMPTZ NULL,
    decidido_por TEXT NULL,
    decidido_em TIMESTAMPTZ NULL,
    motivo_recusa TEXT NULL,
    aviso_json TEXT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_conf_elev_status
    ON public.confiabilidade_elevacoes (status, criado_em DESC);
CREATE INDEX IF NOT EXISTS idx_conf_elev_escopo
    ON public.confiabilidade_elevacoes (escopo_tipo, escopo_id, criado_em DESC);

CREATE TABLE IF NOT EXISTS public.comunicados_usuario (
    usuario_chave TEXT NOT NULL,
    comunicado TEXT NOT NULL,
    versao TEXT NOT NULL,
    fechado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (usuario_chave, comunicado, versao)
);
