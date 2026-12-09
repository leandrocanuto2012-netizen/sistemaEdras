-- ============================================================================
-- EDRAS 360° — Cadastro do Cliente, Sucessão Patrimonial, Planejamento
-- Fiscal e Leads do Site Público
-- Arquivo: sql/supabase_cadastro_sucessao_fiscal.sql
-- Como executar: no Supabase, abrir o SQL Editor e rodar este arquivo
-- inteiro (ordem das tabelas já respeita as dependências). Rodar 1 vez.
-- Idempotente: CREATE TABLE IF NOT EXISTS + índices IF NOT EXISTS.
--
-- DECISÕES DE MODELO (ler antes de mudar):
-- 1. empresa_id é TEXT (e não UUID nem INTEGER): o runtime do EDRAS
--    resolve o id da empresa como texto (app.py usa DEFAULT_EMPRESA_ID
--    UUID e as rotas comparam com `id::text = %s`). Como o tipo real da
--    coluna empresas.id no Supabase não é garantido pelo repositório
--    (models.py diz INTEGER, o runtime trata como UUID), TEXT aceita os
--    dois formatos e o filtro `empresa_id::text = %s` funciona em ambos.
--    Por isso NÃO há FOREIGN KEY de empresa_id para empresas(id).
-- 2. ids das tabelas novas são BIGSERIAL (mesmo padrão dos models do
--    repositório) e cliente_id tem FOREIGN KEY com ON DELETE CASCADE.
-- 3. Documentos anexados ficam em cliente_documentos.conteudo_base64
--    (a API limita cada arquivo a 5 MB). Quando houver bucket no
--    Supabase Storage, trocar o conteúdo por URL sem mudar a API.
-- 4. RLS habilitado com política permissiva (a proteção real é a API:
--    login obrigatório + área ADM). O acesso do app usa a connection
--    string do Supabase (service role), que não é bloqueado por RLS.
-- ============================================================================

-- --------------------------------------------------------------------------
-- 1. CADASTRO DO CLIENTE (área ADM — estilo cadastro de banco, completo)
-- --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.clientes_consultoria (
    id BIGSERIAL PRIMARY KEY,
    empresa_id TEXT NOT NULL,
    tipo_pessoa VARCHAR(5) NOT NULL DEFAULT 'PF', -- PF, PJ
    nome VARCHAR(160) NOT NULL,
    documento VARCHAR(20), -- CPF ou CNPJ
    rg VARCHAR(20),
    data_nascimento DATE,
    estado_civil VARCHAR(30), -- SOLTEIRO, CASADO, UNIAO_ESTAVEL, DIVORCIADO, VIUVO
    regime_bens VARCHAR(40), -- COMUNHAO_PARCIAL, COMUNHAO_UNIVERSAL, SEPARACAO_TOTAL, PARTICIPACAO_FINAL
    email VARCHAR(160),
    telefone VARCHAR(30),
    whatsapp VARCHAR(30),
    endereco_logradouro VARCHAR(200),
    endereco_numero VARCHAR(20),
    endereco_complemento VARCHAR(100),
    endereco_bairro VARCHAR(100),
    endereco_cidade VARCHAR(100),
    endereco_uf VARCHAR(2),
    endereco_cep VARCHAR(10),
    profissao VARCHAR(120),
    empresa_trabalho VARCHAR(160),
    renda_mensal NUMERIC(14,2) NOT NULL DEFAULT 0,
    outras_receitas_mensais NUMERIC(14,2) NOT NULL DEFAULT 0,
    fonte_renda VARCHAR(200),
    -- Cônjuge
    conjuge_nome VARCHAR(160),
    conjuge_documento VARCHAR(20),
    conjuge_data_nascimento DATE,
    conjuge_profissao VARCHAR(120),
    conjuge_renda_mensal NUMERIC(14,2) NOT NULL DEFAULT 0,
    conjuge_telefone VARCHAR(30),
    conjuge_email VARCHAR(160),
    dependentes INTEGER NOT NULL DEFAULT 0,
    patrimonio_total_declarado NUMERIC(14,2) NOT NULL DEFAULT 0,
    observacoes TEXT,
    lgpd_aceite BOOLEAN NOT NULL DEFAULT FALSE,
    lgpd_aceite_em TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL DEFAULT 'ATIVO', -- ATIVO, INATIVO, ARQUIVADO
    criado_por VARCHAR(160),
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_clientes_cons_empresa ON public.clientes_consultoria (empresa_id);
CREATE INDEX IF NOT EXISTS idx_clientes_cons_nome ON public.clientes_consultoria (empresa_id, nome);
CREATE UNIQUE INDEX IF NOT EXISTS uq_clientes_cons_empresa_doc
    ON public.clientes_consultoria (empresa_id, documento)
    WHERE documento IS NOT NULL AND documento <> '';

-- Patrimônio (imóveis, veículos, participações, outros bens)
CREATE TABLE IF NOT EXISTS public.cliente_patrimonio (
    id BIGSERIAL PRIMARY KEY,
    cliente_id BIGINT NOT NULL REFERENCES public.clientes_consultoria(id) ON DELETE CASCADE,
    empresa_id TEXT NOT NULL,
    tipo VARCHAR(30) NOT NULL, -- IMOVEL, VEICULO, EMPRESA_PARTICIPACAO, OUTRO
    descricao VARCHAR(200) NOT NULL,
    valor NUMERIC(14,2) NOT NULL DEFAULT 0,
    onus VARCHAR(200), -- ex.: alienação fiduciária, penhora, sem ônus
    observacao TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_cli_patrimonio_cliente ON public.cliente_patrimonio (cliente_id);

-- Investimentos (inclui PREVIDÊNCIA, usada no planejamento sucessório)
CREATE TABLE IF NOT EXISTS public.cliente_investimentos (
    id BIGSERIAL PRIMARY KEY,
    cliente_id BIGINT NOT NULL REFERENCES public.clientes_consultoria(id) ON DELETE CASCADE,
    empresa_id TEXT NOT NULL,
    tipo VARCHAR(30) NOT NULL, -- POUPANCA, CDB, TESOURO_DIRETO, ACOES, FII, FUNDO, PREVIDENCIA, CRIPTO, OUTRO
    instituicao VARCHAR(120),
    valor NUMERIC(14,2) NOT NULL DEFAULT 0,
    rendimento_mensal_pct NUMERIC(6,2),
    aporte_mensal NUMERIC(14,2) NOT NULL DEFAULT 0,
    observacao TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_cli_invest_cliente ON public.cliente_investimentos (cliente_id);

-- Bancos / contas
CREATE TABLE IF NOT EXISTS public.cliente_bancos (
    id BIGSERIAL PRIMARY KEY,
    cliente_id BIGINT NOT NULL REFERENCES public.clientes_consultoria(id) ON DELETE CASCADE,
    empresa_id TEXT NOT NULL,
    banco VARCHAR(120) NOT NULL,
    agencia VARCHAR(20),
    conta VARCHAR(30),
    tipo_conta VARCHAR(20) NOT NULL DEFAULT 'CORRENTE', -- CORRENTE, POUPANCA, PJ
    saldo NUMERIC(14,2) NOT NULL DEFAULT 0,
    limite_credito NUMERIC(14,2) NOT NULL DEFAULT 0,
    gerente_nome VARCHAR(120),
    gerente_telefone VARCHAR(30),
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_cli_bancos_cliente ON public.cliente_bancos (cliente_id);

-- Cartões
CREATE TABLE IF NOT EXISTS public.cliente_cartoes (
    id BIGSERIAL PRIMARY KEY,
    cliente_id BIGINT NOT NULL REFERENCES public.clientes_consultoria(id) ON DELETE CASCADE,
    empresa_id TEXT NOT NULL,
    banco_bandeira VARCHAR(120) NOT NULL,
    final_cartao VARCHAR(4),
    limite NUMERIC(14,2) NOT NULL DEFAULT 0,
    fatura_media_mensal NUMERIC(14,2) NOT NULL DEFAULT 0,
    dia_vencimento INTEGER,
    tipo VARCHAR(20) NOT NULL DEFAULT 'CREDITO', -- CREDITO, DEBITO
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_cli_cartoes_cliente ON public.cliente_cartoes (cliente_id);

-- Metas
CREATE TABLE IF NOT EXISTS public.cliente_metas (
    id BIGSERIAL PRIMARY KEY,
    cliente_id BIGINT NOT NULL REFERENCES public.clientes_consultoria(id) ON DELETE CASCADE,
    empresa_id TEXT NOT NULL,
    descricao VARCHAR(200) NOT NULL,
    valor_alvo NUMERIC(14,2) NOT NULL DEFAULT 0,
    valor_atual NUMERIC(14,2) NOT NULL DEFAULT 0,
    prazo DATE,
    prioridade VARCHAR(10) NOT NULL DEFAULT 'MEDIA', -- ALTA, MEDIA, BAIXA
    status VARCHAR(20) NOT NULL DEFAULT 'ABERTA', -- ABERTA, EM_ANDAMENTO, CONCLUIDA, CANCELADA
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_cli_metas_cliente ON public.cliente_metas (cliente_id);

-- Documentos anexados (conteúdo em base64; limite de 5 MB aplicado na API)
CREATE TABLE IF NOT EXISTS public.cliente_documentos (
    id BIGSERIAL PRIMARY KEY,
    cliente_id BIGINT NOT NULL REFERENCES public.clientes_consultoria(id) ON DELETE CASCADE,
    empresa_id TEXT NOT NULL,
    tipo_documento VARCHAR(40) NOT NULL, -- RG, CPF, CNH, COMPROVANTE_ENDERECO, IRPF, CONTRATO_SOCIAL, EXTRATO, OUTRO
    nome_arquivo VARCHAR(255) NOT NULL,
    mime_type VARCHAR(100),
    tamanho_bytes BIGINT NOT NULL DEFAULT 0,
    conteudo_base64 TEXT,
    enviado_por VARCHAR(160),
    enviado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_cli_docs_cliente ON public.cliente_documentos (cliente_id);

-- --------------------------------------------------------------------------
-- 2. SUCESSÃO PATRIMONIAL (aposentadoria, previdência, seguros, metas)
-- --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.cliente_seguros (
    id BIGSERIAL PRIMARY KEY,
    cliente_id BIGINT NOT NULL REFERENCES public.clientes_consultoria(id) ON DELETE CASCADE,
    empresa_id TEXT NOT NULL,
    tipo VARCHAR(30) NOT NULL, -- VIDA, INVALIDEZ, SAUDE, RESIDENCIAL, AUTO, EMPRESARIAL, OUTRO
    seguradora VARCHAR(120),
    capital_segurado NUMERIC(14,2) NOT NULL DEFAULT 0,
    premio_mensal NUMERIC(14,2) NOT NULL DEFAULT 0,
    vigencia_inicio DATE,
    vigencia_fim DATE,
    beneficiarios TEXT,
    observacao TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_cli_seguros_cliente ON public.cliente_seguros (cliente_id);

CREATE TABLE IF NOT EXISTS public.planos_sucessao (
    id BIGSERIAL PRIMARY KEY,
    cliente_id BIGINT NOT NULL REFERENCES public.clientes_consultoria(id) ON DELETE CASCADE,
    empresa_id TEXT NOT NULL,
    idade_aposentadoria_desejada INTEGER,
    renda_mensal_desejada NUMERIC(14,2) NOT NULL DEFAULT 0,
    anos_aposentadoria_esperados INTEGER NOT NULL DEFAULT 20,
    custo_inventario_estimado NUMERIC(14,2) NOT NULL DEFAULT 0,
    testamento VARCHAR(30) NOT NULL DEFAULT 'NAO', -- NAO, EM_ANDAMENTO, FEITO
    holding_familiar VARCHAR(30) NOT NULL DEFAULT 'NAO', -- NAO, EM_ANALISE, CONSTITUIDA
    doacao_planejada BOOLEAN NOT NULL DEFAULT FALSE,
    -- Resultado da análise cobertura x necessidade (calculado pela API)
    necessidade_total NUMERIC(14,2) NOT NULL DEFAULT 0,
    cobertura_total NUMERIC(14,2) NOT NULL DEFAULT 0,
    gap NUMERIC(14,2) NOT NULL DEFAULT 0,
    status_atendimento VARCHAR(30) NOT NULL DEFAULT 'SEM_DADOS', -- ATENDE, PARCIAL, NAO_ATENDE, SEM_DADOS
    analise_texto TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_plano_sucessao_cliente UNIQUE (cliente_id)
);
CREATE INDEX IF NOT EXISTS idx_planos_sucessao_cliente ON public.planos_sucessao (cliente_id);

-- --------------------------------------------------------------------------
-- 3. PLANEJAMENTO FISCAL (regime, PAT, CNAEs, segmentos)
-- --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.planejamentos_fiscais (
    id BIGSERIAL PRIMARY KEY,
    cliente_id BIGINT NOT NULL REFERENCES public.clientes_consultoria(id) ON DELETE CASCADE,
    empresa_id TEXT NOT NULL,
    regime_atual VARCHAR(30) NOT NULL DEFAULT 'NAO_INFORMADO', -- SIMPLES_NACIONAL, LUCRO_PRESUMIDO, LUCRO_REAL, MEI, NAO_INFORMADO
    receita_bruta_anual NUMERIC(14,2) NOT NULL DEFAULT 0,
    folha_mensal NUMERIC(14,2) NOT NULL DEFAULT 0,
    margem_lucro_pct NUMERIC(6,2) NOT NULL DEFAULT 0,
    aliquota_efetiva_atual NUMERIC(6,2),
    cnae_principal VARCHAR(10),
    segmento VARCHAR(120),
    tipo_atividade VARCHAR(20) NOT NULL DEFAULT 'COMERCIO', -- COMERCIO, INDUSTRIA, SERVICOS
    pat_ativo BOOLEAN NOT NULL DEFAULT FALSE,
    pat_valor_mensal NUMERIC(14,2) NOT NULL DEFAULT 0,
    pat_funcionarios INTEGER NOT NULL DEFAULT 0,
    resultado_json JSONB,
    recomendacao TEXT,
    economia_anual_estimada NUMERIC(14,2) NOT NULL DEFAULT 0,
    status VARCHAR(20) NOT NULL DEFAULT 'RASCUNHO', -- RASCUNHO, ANALISADO
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_planejamento_fiscal_cliente UNIQUE (cliente_id)
);
CREATE INDEX IF NOT EXISTS idx_planej_fiscal_cliente ON public.planejamentos_fiscais (cliente_id);

CREATE TABLE IF NOT EXISTS public.fiscal_cnaes (
    id BIGSERIAL PRIMARY KEY,
    planejamento_id BIGINT NOT NULL REFERENCES public.planejamentos_fiscais(id) ON DELETE CASCADE,
    cnae VARCHAR(10) NOT NULL,
    descricao VARCHAR(200),
    segmento VARCHAR(120),
    aliquota_indicativa NUMERIC(6,2),
    acao VARCHAR(20) NOT NULL DEFAULT 'MANTER', -- MANTER, TROCAR, ABRIR
    observacao TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_fiscal_cnaes_planej ON public.fiscal_cnaes (planejamento_id);

-- --------------------------------------------------------------------------
-- 4. LEADS DO SITE PÚBLICO (alimentam o fluxo de relatórios 360°)
-- --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.leads_site (
    id BIGSERIAL PRIMARY KEY,
    nome VARCHAR(160) NOT NULL,
    email VARCHAR(160) NOT NULL,
    whatsapp VARCHAR(30),
    empresa VARCHAR(160),
    segmento VARCHAR(120),
    faturamento_faixa VARCHAR(20), -- ATE_30K, 30K_100K, 100K_500K, ACIMA_500K, NAO_INFORMADO
    interesse TEXT,
    origem VARCHAR(30) NOT NULL DEFAULT 'SITE_PUBLICO',
    status VARCHAR(20) NOT NULL DEFAULT 'NOVO', -- NOVO, CONTATADO, CONVERTIDO, DESCARTADO
    lgpd_aceite BOOLEAN NOT NULL DEFAULT FALSE,
    empresa_id TEXT, -- preenchido quando o lead vira cliente/empresa
    convertido_cliente_id BIGINT REFERENCES public.clientes_consultoria(id) ON DELETE SET NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_leads_site_status ON public.leads_site (status, criado_em DESC);
CREATE INDEX IF NOT EXISTS idx_leads_site_email ON public.leads_site (email);

-- --------------------------------------------------------------------------
-- 5. RLS (a proteção real é a API: login + área ADM; o acesso do app usa
--    a connection string do Supabase, que não é bloqueado por estas regras)
--    SQL simples por tabela (sem DO/FOREACH), para rodar sem erro no
--    SQL Editor do Supabase. Repetir o arquivo é seguro: DROP IF EXISTS.
-- --------------------------------------------------------------------------
ALTER TABLE public.clientes_consultoria ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_clientes_consultoria_all ON public.clientes_consultoria;
CREATE POLICY p_clientes_consultoria_all ON public.clientes_consultoria FOR ALL USING (true) WITH CHECK (true);

ALTER TABLE public.cliente_patrimonio ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_cliente_patrimonio_all ON public.cliente_patrimonio;
CREATE POLICY p_cliente_patrimonio_all ON public.cliente_patrimonio FOR ALL USING (true) WITH CHECK (true);

ALTER TABLE public.cliente_investimentos ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_cliente_investimentos_all ON public.cliente_investimentos;
CREATE POLICY p_cliente_investimentos_all ON public.cliente_investimentos FOR ALL USING (true) WITH CHECK (true);

ALTER TABLE public.cliente_bancos ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_cliente_bancos_all ON public.cliente_bancos;
CREATE POLICY p_cliente_bancos_all ON public.cliente_bancos FOR ALL USING (true) WITH CHECK (true);

ALTER TABLE public.cliente_cartoes ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_cliente_cartoes_all ON public.cliente_cartoes;
CREATE POLICY p_cliente_cartoes_all ON public.cliente_cartoes FOR ALL USING (true) WITH CHECK (true);

ALTER TABLE public.cliente_metas ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_cliente_metas_all ON public.cliente_metas;
CREATE POLICY p_cliente_metas_all ON public.cliente_metas FOR ALL USING (true) WITH CHECK (true);

ALTER TABLE public.cliente_documentos ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_cliente_documentos_all ON public.cliente_documentos;
CREATE POLICY p_cliente_documentos_all ON public.cliente_documentos FOR ALL USING (true) WITH CHECK (true);

ALTER TABLE public.cliente_seguros ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_cliente_seguros_all ON public.cliente_seguros;
CREATE POLICY p_cliente_seguros_all ON public.cliente_seguros FOR ALL USING (true) WITH CHECK (true);

ALTER TABLE public.planos_sucessao ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_planos_sucessao_all ON public.planos_sucessao;
CREATE POLICY p_planos_sucessao_all ON public.planos_sucessao FOR ALL USING (true) WITH CHECK (true);

ALTER TABLE public.planejamentos_fiscais ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_planejamentos_fiscais_all ON public.planejamentos_fiscais;
CREATE POLICY p_planejamentos_fiscais_all ON public.planejamentos_fiscais FOR ALL USING (true) WITH CHECK (true);

ALTER TABLE public.fiscal_cnaes ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_fiscal_cnaes_all ON public.fiscal_cnaes;
CREATE POLICY p_fiscal_cnaes_all ON public.fiscal_cnaes FOR ALL USING (true) WITH CHECK (true);

ALTER TABLE public.leads_site ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_leads_site_all ON public.leads_site;
CREATE POLICY p_leads_site_all ON public.leads_site FOR ALL USING (true) WITH CHECK (true);
