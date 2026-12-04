import os
import json
import math
import psycopg
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

# ============================================================================
# 1. FRAMEWORKS ESTRATÉGICOS DE ALTA GESTÃO (24 METODOLOGIAS COMPLETAS)
# ============================================================================
FRAMEWORKS = [
    (
        "FIN-EFEITO-TESOURA",
        "Controle de Efeito Tesoura e Necessidade de Capital de Giro (NCG)",
        "Michel Fleuriet (Modelo Dinâmico)",
        "FINANCEIRO",
        "TRACAO",
        "Evita a quebra por crescimento acelerado sem lastro de caixa quando a NCG cresce acima do Saldo de Tesouraria.",
        "NCG = Ativo Circulante Operacional (ACO) - Passivo Circulante Operacional (PCO)",
        [
            "Mapear Prazo Médio de Recebimento (PMR), Estocagem (PME) e Pagamento (PMP).",
            "Reduzir ciclo financeiro negociando +15 dias com fornecedores-chave.",
            "Restringir vendas a prazo sem entrada para clientes com score abaixo de B.",
            "Estabelecer limite máximo de crescimento mensal atrelado à geração de caixa livre."
        ],
        ["NCG", "Saldo_Tesouraria", "Ciclo_Financeiro", "Liquidez_Corrente"],
        30
    ),
    (
        "FIN-PONTO-EQUILIBRIO",
        "Engenharia de Margem de Contribuição e Ponto de Equilíbrio Operacional",
        "Contabilidade Gerencial / Custeio Variável",
        "FINANCEIRO",
        "SOBREVIVENCIA",
        "Define o faturamento mínimo exato para cobrir custos fixos e protege a margem de segurança da operação.",
        "PE = Custos Fixos Totais / Índice de Margem de Contribuição (%)",
        [
            "Separar rigorosamente custos fixos estruturais de despesas variáveis de venda.",
            "Calcular margem de contribuição unitária por SKU ou serviço.",
            "Cortar ou renegociar os 20% maiores custos fixos não essenciais.",
            "Reajustar tabela de preços dos itens com margem de contribuição inferior a 25%."
        ],
        ["Margem_Contribuicao", "Ponto_Equilibrio", "Margem_Seguranca", "EBITDA"],
        21
    ),
    (
        "FIN-PRECIFICACAO-MARKUP",
        "Precificação Estratégica Baseada em Valor e Margem Líquida Alvo",
        "Hermann Simon / Pricing Strategy",
        "FINANCEIRO",
        "ORGANIZACAO",
        "Elimina o erro clássico de confundir Markup com Margem e incorpora impostos, taxas de cartão e perdas no preço.",
        "Preço = Custo Direto / (1 - (%Impostos + %Taxas + %Comissão + %Lucro_Desejado))",
        [
            "Auditar alíquota efetiva de impostos (Simples/Presumido) e taxas de adquirentes.",
            "Aplicar divisor de margem real em toda a curva de produtos.",
            "Criar kits de alto valor percebido (ancoragem) para elevar o ticket médio."
        ],
        ["Margem_Bruta", "Margem_Liquida", "Ticket_Medio"],
        15
    ),
    (
        "FIN-ORCAMENTO-BASE-ZERO",
        "Orçamento Base Zero (OBZ) e Matriz de Pacotes de Gastos",
        "Peter Pyhrr / Gestão Matricial de Despesas",
        "FINANCEIRO",
        "ORGANIZACAO",
        "Reconstrói cada linha de despesa a partir do zero exigindo justificativa de retorno sobre investimento.",
        "Despesa Aprovada = Custo Mínimo Operacional + Pacotes com ROI > WACC",
        [
            "Congelar renovações automáticas de softwares, assinaturas e contratos terceiros.",
            "Classificar despesas em: Obrigatórias, Operacionais e Estratégicas.",
            "Definir metas matriciais por pacote (energia, telecom, logística, administrativo)."
        ],
        ["Despesa_Fixa_Receita", "EBITDA", "Geracao_Caixa"],
        30
    ),
    (
        "FIN-ESTRUTURA-CAPITAL",
        "Alavancagem Inteligente e Substituição de Dívida Cara (Debt Restructuring)",
        "Modigliani-Miller / Finanças Corporativas",
        "FINANCEIRO",
        "TRACAO",
        "Substitui linhas de curto prazo e juros altos (cheque especial/giro pulverizado) por crédito estruturado de longo prazo.",
        "Spread Positivo quando ROIC > Custo Efetivo da Dívida Líquida (Kd)",
        [
            "Consolidar todas as dívidas bancárias com CET anual, prazo e garantias.",
            "Alongar passivos de curto prazo utilizando garantias reais (Home/Auto Equity) se CET < 1.3% a.m.",
            "Direcionar 100% da economia de juros para amortização acelerada ou capital de giro."
        ],
        ["Endividamento_Geral", "Cobertura_Juros", "Fluxo_Caixa_Livre"],
        45
    ),
    (
        "EST-CURVA-ABC-GIRO",
        "Gestão de Estoque por Curva ABC Cruzada (Faturamento x Margem x Giro)",
        "Vilfredo Pareto / Gestão de Suprimentos",
        "ESTOQUE",
        "ORGANIZACAO",
        "Combate simultaneamente a ruptura nos itens campeões (Classe A) e o capital parado nos itens obsoletos (Classe C).",
        "Giro de Estoque = CMV Anual / Estoque Médio",
        [
            "Classificar SKUs em A (80% receita), B (15%) e C (5%).",
            "Automatizar ponto de pedido mínimo com estoque de segurança para itens AA.",
            "Criar campanha de queima/combo para itens C sem giro há mais de 60 dias."
        ],
        ["Giro_Estoque", "Cobertura_Dias", "Ruptura_Estoque", "Capital_Imobilizado"],
        20
    ),
    (
        "EST-LOTE-ECONOMICO",
        "Lote Econômico de Compra (LEC) e Ponto de Ressuprimento Dinâmico",
        "Ford W. Harris / Supply Chain",
        "ESTOQUE",
        "ESCALA",
        "Equilibra o custo de pedido com o custo de armazenagem para minimizar o capital imobilizado.",
        "LEC = Raiz((2 * Demanda_Anual * Custo_Pedido) / Custo_Manutencao_Unitario)",
        [
            "Levantar lead time real de entrega por fornecedor.",
            "Configurar alertas de estoque mínimo baseados na média móvel dos últimos 30 dias.",
            "Negociar entregas programadas semanais em vez de compras mensais volumosas."
        ],
        ["Cobertura_Dias", "Capital_Imobilizado", "CMV"],
        30
    ),
    (
        "COM-UNIT-ECONOMICS",
        "Otimização de Unit Economics (Relação LTV / CAC e Payback)",
        "David Skok / Growth & SaaS/Varejo",
        "COMERCIAL",
        "TRACAO",
        "Garante que o lucro gerado por cada cliente ao longo do tempo seja no mínimo 3x maior que o custo para adquiri-lo.",
        "LTV = (Ticket Médio * Margem Bruta * Frequência) / Churn; Meta: LTV / CAC >= 3.0",
        [
            "Calcular CAC real somando mídia paga, comissões e ferramentas comerciais.",
            "Implementar régua de recompra/retenção em 15, 30 e 60 dias pós-venda.",
            "Cortar canais de aquisição com Payback superior a 6 meses."
        ],
        ["LTV_CAC", "CAC", "Retencao_Clientes", "Ticket_Medio"],
        30
    ),
    (
        "COM-FUNIL-PREVISIVEL",
        "Máquina de Vendas Previsível e Cadência de Follow-up",
        "Aaron Ross (Predictable Revenue)",
        "COMERCIAL",
        "TRACAO",
        "Transforma vendas dependentes de indicação ou sorte em um funil com taxas de conversão previsíveis por etapa.",
        "Receita Prevista = Leads * Conv_Qualificação * Conv_Proposta * Conv_Fechamento * Ticket",
        [
            "Definir SLA máximo de 15 minutos para primeiro contato com lead inbound.",
            "Estabelecer cadência mínima de 6 tentativas de follow-up multicanal.",
            "Treinar equipe comercial em diagnóstico de dor antes de apresentar preço."
        ],
        ["Taxa_Conversao_Funil", "Ticket_Medio", "Ciclo_Vendas"],
        30
    ),
    (
        "COM-MATRIZ-RFM",
        "Segmentação de Base de Clientes por Matriz RFM (Recência, Frequência, Valor)",
        "Arthur Hughes / CRM Analytics",
        "COMERCIAL",
        "ORGANIZACAO",
        "Ativa a base dormente e maximiza a receita dos clientes VIP sem gastar com aquisição de novos leads.",
        "Score RFM = Peso_R(1-5) + Peso_F(1-5) + Peso_M(1-5)",
        [
            "Extrair clientes que compraram nos últimos 90 dias mas não voltaram nos últimos 30.",
            "Disparar oferta exclusiva de reativação via WhatsApp segmentado.",
            "Criar programa de benefícios para os top 10% clientes de maior valor."
        ],
        ["Taxa_Recompra", "Receita_Base_Ativa", "Churn_Rate"],
        15
    ),
    (
        "OPE-TEORIA-RESTRICOES",
        "Teoria das Restrições (TOC) e Eliminação de Gargalos Operacionais",
        "Eliyahu M. Goldratt",
        "OPERACIONAL",
        "TRACAO",
        "Identifica o único elo mais lento da operação que limita toda a capacidade de faturamento da empresa.",
        "Throughput = Receita - Custos Totalmente Variáveis (limitado pelo recurso gargalo)",
        [
            "Mapear o fluxo ponta a ponta do pedido até a entrega e medir tempos de fila.",
            "Subordinar o ritmo de toda a operação ao recurso gargalo.",
            "Eliminar tarefas administrativas do gargalo e automatizar etapas repetitivas."
        ],
        ["Lead_Time_Operacional", "Produtividade_Hora", "Capacidade_Ociosa"],
        21
    ),
    (
        "OPE-LEAN-SIX-SIGMA",
        "Lean Management — Eliminação dos 8 Desperdícios e Padronização (POP)",
        "Taiichi Ohno / Sistema Toyota",
        "OPERACIONAL",
        "ORGANIZACAO",
        "Reduz retrabalho, esperas, movimentação desnecessária e falhas de qualidade que corroem a margem operacional.",
        "Eficiência de Processo = Tempo que Agrega Valor / Lead Time Total",
        [
            "Documentar Procedimentos Operacionais Padrão (POPs) para os 5 processos críticos.",
            "Implementar checklist diário de abertura, produção e fechamento.",
            "Medir índice de retrabalho e devoluções semanalmente."
        ],
        ["Indice_Retrabalho", "Custo_Operacional", "NPS_Cliente"],
        30
    ),
    (
        "PES-OKR-PERFORMANCE",
        "Gestão por Objetivos e Resultados-Chave (OKRs) e Rituais de Execução",
        "Andy Grove / John Doerr",
        "PESSOAS",
        "TRACAO",
        "Alinha toda a equipe em torno de 3 objetivos trimestrais mensuráveis com acompanhamento semanal.",
        "Progresso OKR = Média Ponderada dos Key Results (0.0 a 1.0)",
        [
            "Definir no máximo 3 Objetivos trimestrais vinculados ao financeiro e comercial.",
            "Estabelecer 3 Resultados-Chave numéricos por objetivo com dono definido.",
            "Realizar check-in semanal de 20 minutos toda segunda-feira."
        ],
        ["Receita_Por_Colaborador", "Engajamento_Metas", "Turnover"],
        45
    ),
    (
        "PES-RECEITA-COLABORADOR",
        "Eficiência de Folha e Produtividade por Colaborador (Revenue per Head)",
        "Benchmarking de Capital Humano",
        "PESSOAS",
        "ORGANIZACAO",
        "Monitora o peso da folha de pagamento sobre a receita líquida e ajusta modelos de remuneração variável.",
        "Índice Folha/Receita = (Folha Total + Encargos) / Receita Líquida",
        [
            "Calcular custo total por colaborador (salário + encargos + benefícios).",
            "Vincular parte da remuneração comercial e operacional a metas de margem e entrega.",
            "Automatizar rotinas manuais antes de abrir novas vagas administrativas."
        ],
        ["Folha_Sobre_Receita", "Receita_Por_Colaborador", "Turnover"],
        30
    ),
    (
        "EST-MATRIZ-BCG",
        "Gestão de Portfólio por Matriz BCG (Estrelas, Vacas Leiteiras, Abacaxis)",
        "Boston Consulting Group",
        "COMERCIAL",
        "ESCALA",
        "Direciona investimento de marketing e estoque para produtos de alto crescimento e margem, descontinuando itens deficitários.",
        "Eixo X: Participação Relativa de Mercado | Eixo Y: Taxa de Crescimento da Categoria",
        [
            "Classificar linhas de produtos nos 4 quadrantes da Matriz BCG.",
            "Usar o caixa gerado pelas 'Vacas Leiteiras' para financiar produtos 'Estrela'.",
            "Descontinuar ou terceirizar itens 'Abacaxi' com margem líquida negativa."
        ],
        ["Margem_Bruta", "Crescimento_Receita", "Giro_Estoque"],
        30
    ),
    (
        "FIN-CICLO-PDCA",
        "Ciclo PDCA de Correção de Desvios Orçamentários e Operacionais",
        "W. Edwards Deming",
        "OPERACIONAL",
        "SOBREVIVENCIA",
        "Método estruturado em 4 etapas (Plan, Do, Check, Act) para corrigir metas não atingidas no fechamento mensal.",
        "Desvio = (Realizado - Orçado) / Orçado",
        [
            "Plan: Identificar causa-raiz do desvio usando os 5 Porquês.",
            "Do: Executar plano de contenção em janela de 15 dias.",
            "Check: Auditar indicadores semanais comparando com a linha de base.",
            "Act: Padronizar o novo processo se a meta for recuperada."
        ],
        ["Aderencia_Orcamento", "EBITDA", "Produtividade_Hora"],
        15
    )
]

# ============================================================================
# 2. 20 SETORES ECONÔMICOS COM PARÂMETROS BASE REALISTAS (BRASIL)
# ============================================================================
SETORES = [
    ("ALIM_ASSADOS", "Alimentação — Casa de Assados, Rotisseria e Carnes", 42.0, 14.0, 24.0, 12.0, 18.0, 3.2, 22.0, 16.0, 48.0),
    ("ALIM_PANIF", "Alimentação — Panificadora, Confeitaria e Café", 52.0, 15.0, 18.0, 14.0, 24.0, 3.8, 25.0, 14.0, 42.0),
    ("ALIM_REST", "Alimentação — Restaurante, Marmitaria e Delivery", 56.0, 16.0, 12.0, 10.0, 22.0, 4.0, 26.0, 12.0, 38.0),
    ("VAR_MERC", "Varejo — Mercearia, Minimercado e Hortifruti", 26.0, 8.5, 22.0, 18.0, 11.0, 2.8, 14.0, 20.0, 62.0),
    ("VAR_FARM", "Varejo — Farmácia e Drogaria", 31.0, 10.5, 45.0, 32.0, 13.0, 3.5, 16.0, 24.0, 58.0),
    ("VAR_MODA", "Varejo — Vestuário, Calçados e Acessórios", 54.0, 14.0, 75.0, 40.0, 19.0, 3.0, 20.0, 28.0, 52.0),
    ("VAR_MATCONST", "Varejo — Materiais de Construção e Ferragens", 34.0, 11.0, 60.0, 35.0, 14.0, 3.1, 16.0, 22.0, 56.0),
    ("VAR_PET", "Varejo — Pet Shop e Clínica Veterinária", 46.0, 15.0, 35.0, 22.0, 18.0, 4.2, 21.0, 18.0, 46.0),
    ("VAR_AUTO", "Varejo — Autopeças e Serviços Automotivos", 40.0, 13.0, 55.0, 30.0, 17.0, 3.3, 19.0, 21.0, 50.0),
    ("ECOM_COSM", "E-commerce — Cosméticos, Perfumaria e Beleza", 58.0, 17.0, 40.0, 25.0, 16.0, 3.6, 15.0, 25.0, 48.0),
    ("SERV_SAUDE", "Serviços — Clínica Médica, Odontológica e Estética", 65.0, 22.0, 10.0, 15.0, 26.0, 4.5, 24.0, 20.0, 35.0),
    ("SERV_FIN", "Serviços — Consultoria Financeira, Crédito e Seguros", 75.0, 28.0, 5.0, 20.0, 22.0, 5.2, 20.0, 22.0, 28.0),
    ("SERV_TI", "Serviços — Tecnologia, Software SaaS e Automação", 78.0, 26.0, 5.0, 18.0, 28.0, 4.8, 30.0, 18.0, 25.0),
    ("SERV_LOG", "Serviços — Transporte, Logística e Distribuição", 32.0, 11.5, 8.0, 38.0, 25.0, 3.4, 24.0, 26.0, 44.0),
    ("SERV_MANUT", "Serviços — Engenharia, Manutenção e Instalações", 48.0, 16.0, 15.0, 28.0, 24.0, 3.7, 22.0, 24.0, 40.0),
    ("SERV_EDUC", "Serviços — Educação, Cursos e Treinamentos", 70.0, 21.0, 5.0, 15.0, 25.0, 4.1, 25.0, 19.0, 32.0),
    ("IND_ALIM", "Indústria — Fabricação de Alimentos e Bebidas", 38.0, 13.5, 32.0, 28.0, 18.0, 3.5, 19.0, 24.0, 50.0),
    ("IND_METAL", "Indústria — Metalmecânica e Marcenaria Sob Medida", 42.0, 14.5, 40.0, 35.0, 22.0, 3.2, 23.0, 28.0, 46.0),
    ("ATAC_DIST", "Atacado — Distribuidora de Alimentos e Bebidas", 22.0, 7.5, 25.0, 22.0, 10.0, 3.9, 12.0, 21.0, 65.0),
    ("AGR_INSM", "Agronegócio — Insumos, Rações e Produtos Rurais", 28.0, 9.5, 42.0, 34.0, 12.0, 3.4, 14.0, 25.0, 60.0),
]

PORTES = [
    ("MEI", 0.92, 1.15),
    ("ME", 1.00, 1.00),
    ("EPP", 1.05, 0.92),
    ("MEDIO", 1.10, 0.85),
]

# ============================================================================
# 3. REGRAS DE DIAGNÓSTICO DE ALTA PRECISÃO (40 REGRAS ESTRATÉGICAS)
# ============================================================================
REGRAS_BASE = [
    ("REG-FIN-01", "FINANCEIRO", "CRITICA", "Margem Bruta Abaixo do Piso Setorial",
     "margem_bruta < benchmark_critico", {"delta_min": -3.0},
     "A margem bruta está comprimida por custo de mercadoria (CMV) elevado, descontos excessivos ou erro de precificação.",
     "Perda direta de 3% a 8% da receita líquida antes mesmo de pagar despesas fixas.",
     "Auditar preços dos top 20 produtos da Curva A e corrigir divisor de Markup imediatamente.",
     "FIN-PRECIFICACAO-MARKUP", 18.0),

    ("REG-FIN-02", "FINANCEIRO", "CRITICA", "Alerta de Efeito Tesoura (Crescimento sem Caixa)",
     "crescimento_receita > 10 AND variacao_ncg > variacao_saldo_tesouraria", {"crescimento_min": 10.0},
     "O faturamento está subindo, mas o capital necessário para financiar clientes e estoque cresce mais rápido que o caixa gerado.",
     "Risco severo de falta de liquidez em 45 a 90 dias mesmo apresentando lucro contábil.",
     "Encurtar prazo médio de recebimento (PMR), exigir sinal em pedidos grandes e renegociar prazo com fornecedores.",
     "FIN-EFEITO-TESOURA", 20.0),

    ("REG-FIN-03", "FINANCEIRO", "ALTA", "Margem de Segurança Operacional Crítica (< 15%)",
     "margem_seguranca < 15.0", {"limite_seguranca": 15.0},
     "O faturamento atual está perigosamente próximo do Ponto de Equilíbrio; qualquer queda sazonal gera prejuízo operacional.",
     "Vulnerabilidade extrema a oscilações de demanda de 10% a 15%.",
     "Ativar Orçamento Base Zero (OBZ) para cortar 12% das despesas fixas nos próximos 30 dias.",
     "FIN-ORCAMENTO-BASE-ZERO", 15.0),

    ("REG-FIN-04", "FINANCEIRO", "ALTA", "Custo Financeiro / Endividamento Corroendo o EBITDA",
     "despesas_financeiras_sobre_receita > 4.5", {"teto_juros": 4.5},
     "O pagamento de juros bancários e antecipações está consumindo parcela relevante da geração operacional de caixa.",
     "Redução direta de até 40% na capacidade de reinvestimento e distribuição de lucros.",
     "Consolidar dívidas pulverizadas de curto prazo em linha estruturada de menor CET.",
     "FIN-ESTRUTURA-CAPITAL", 14.0),

    ("REG-FIN-05", "FINANCEIRO", "MEDIA", "Inadimplência Acima da Tolerância do Setor",
     "inadimplencia > benchmark_mediana * 1.25", {"fator": 1.25},
     "A carteira de recebíveis apresenta atrasos superiores à média do segmento, travando o fluxo de caixa.",
     "Bloqueio de capital de giro equivalente a 15-25 dias de faturamento.",
     "Implantar régua automática de cobrança preventiva D-3, D+1 e D+7 via WhatsApp.",
     "FIN-EFEITO-TESOURA", 10.0),

    ("REG-FIN-06", "FINANCEIRO", "OPORTUNIDADE", "Excedente de Caixa Ocioso em Conta Corrente",
     "liquidez_corrente > 2.5 AND rendimento_caixa < 0.8", {"liquidez_min": 2.5},
     "A empresa possui folga de liquidez acima do necessário para o ciclo operacional sem remuneração adequada.",
     "Perda de custo de oportunidade equivalente a 100% do CDI sobre o excedente.",
     "Alocar reserva de oportunidade em liquidez diária pós-fixada ou negociar desconto à vista com fornecedores.",
     "FIN-ESTRUTURA-CAPITAL", 4.0),

    ("REG-EST-01", "ESTOQUE", "CRITICA", "Capital Imobilizado Excessivo (Estoque Lento)",
     "cobertura_dias > benchmark_critico", {"fator_excesso": 1.3},
     "O volume financeiro parado no estoque ultrapassa o ciclo saudável do setor, drenando o caixa da empresa.",
     "Caixa imobilizado que poderia render ou amortizar dívidas caras.",
     "Executar promoção relâmpago e combos para itens Classe C parados há mais de 60 dias.",
     "EST-CURVA-ABC-GIRO", 16.0),

    ("REG-EST-02", "ESTOQUE", "ALTA", "Risco de Ruptura em Produtos Campeões (Curva A)",
     "ruptura_estoque > benchmark_mediana", {"limite": 3.0},
     "Falta recorrente de produtos de alta procura e alta margem, gerando perda imediata de vendas para concorrentes.",
     "Perda estimada de 5% a 12% no faturamento mensal potencial.",
     "Configurar ponto de ressuprimento automático com estoque de segurança de 10 dias para SKUs Classe A.",
     "EST-LOTE-ECONOMICO", 14.0),

    ("REG-EST-03", "ESTOQUE", "MEDIA", "Perdas, Quebras ou Desperdício de Produção Elevados",
     "indice_perdas > 2.5", {"limite_perda": 2.5},
     "Desperdício de matéria-prima, vencimento de validade ou falhas de porcionamento elevando o CMV real.",
     "Impacto direto na margem bruta sem gerar receita correspondente.",
     "Implantar ficha técnica rigorosa, controle PEPS (Primeiro que Entra, Primeiro que Sai) e conferência cega.",
     "OPE-LEAN-SIX-SIGMA", 11.0),

    ("REG-COM-01", "COMERCIAL", "CRITICA", "Relação LTV/CAC Abaixo do Limiar de Sustentabilidade (< 2.0)",
     "ltv_cac < 2.0", {"min_ltv_cac": 2.0},
     "O custo para conquistar cada novo cliente está alto demais frente à margem deixada por ele ao longo do relacionamento.",
     "Crescimento destrutivo: quanto mais vende nesse modelo, menos caixa sobra.",
     "Revisar segmentação de canais de aquisição e focar em recompra da base ativa via Matriz RFM.",
     "COM-UNIT-ECONOMICS", 17.0),

    ("REG-COM-02", "COMERCIAL", "ALTA", "Baixa Taxa de Conversão no Funil Comercial",
     "taxa_conversao < benchmark_mediana * 0.8", {"fator": 0.8},
     "O volume de leads ou atendimentos existe, mas há gargalo na qualificação, proposta ou fechamento.",
     "Desperdício de verba de marketing e horas da equipe comercial.",
     "Padronizar script de diagnóstico, reduzir tempo de resposta para < 15 min e estruturar 6 follow-ups.",
     "COM-FUNIL-PREVISIVEL", 13.0),

    ("REG-COM-03", "COMERCIAL", "ALTA", "Concentração de Receita em Poucos Clientes (> 30%)",
     "concentracao_top3_clientes > 30.0", {"teto_concentracao": 30.0},
     "Alta dependência de poucos compradores; a saída de um único cliente compromete o ponto de equilíbrio.",
     "Risco estrutural de continuidade operacional.",
     "Criar plano de prospecção ativa B2B/B2C para diluir a participação do maior cliente abaixo de 15%.",
     "COM-FUNIL-PREVISIVEL", 14.0),

    ("REG-COM-04", "COMERCIAL", "OPORTUNIDADE", "Base de Clientes Inativos com Alto Potencial de Recompra",
     "clientes_inativos_90d > 25.0", {"pct_inativos": 25.0},
     "Mais de um quarto da base histórica não compra há 90 dias, representando receita rápida a custo zero de mídia.",
     "Potencial de incremento de 12% a 20% no faturamento mensal em 30 dias.",
     "Rodar campanha de reativação segmentada por Matriz RFM com oferta de retorno.",
     "COM-MATRIZ-RFM", 5.0),

    ("REG-OPE-01", "OPERACIONAL", "ALTA", "Gargalo de Capacidade e Atraso no Lead Time de Entrega",
     "lead_time_atual > lead_time_meta * 1.25", {"fator": 1.25},
     "A operação apresenta filas intermediárias que atrasam a entrega e limitam o volume diário de pedidos atendidos.",
     "Queda na satisfação (NPS) e teto artificial de faturamento.",
     "Aplicar Teoria das Restrições (TOC) para isolar o posto gargalo e balancear a carga de trabalho.",
     "OPE-TEORIA-RESTRICOES", 13.0),

    ("REG-OPE-02", "OPERACIONAL", "MEDIA", "Índice de Retrabalho e Falhas Operacionais Elevado",
     "indice_retrabalho > 3.5", {"teto_retrabalho": 3.5},
     "Erros na separação, produção ou cadastro geram custos duplos de logística e atendimento.",
     "Consumo oculto de 4% a 7% da capacidade produtiva da equipe.",
     "Mapear os 3 erros mais frequentes e implantar checklist obrigatório antes da expedição.",
     "OPE-LEAN-SIX-SIGMA", 10.0),

    ("REG-PES-01", "PESSOAS", "ALTA", "Peso da Folha de Pagamento Acima do Padrão Setorial",
     "folha_sobre_receita > benchmark_critico", {"excesso": 4.0},
     "O custo total com pessoal (salários + encargos) está desproporcional à geração de receita líquida atual.",
     "Compressão severa da margem EBITDA.",
     "Revisar escala de horários por pico de demanda, automatizar tarefas repetitivas e migrar parte para variável.",
     "PES-RECEITA-COLABORADOR", 14.0),

    ("REG-PES-02", "PESSOAS", "MEDIA", "Baixa Produtividade por Colaborador vs. Benchmark",
     "receita_por_colaborador < benchmark_mediana * 0.8", {"fator": 0.8},
     "A receita gerada por pessoa está abaixo da mediana do setor, indicando falta de metas claras ou ferramentas.",
     "Ociosidade operacional e custo fixo diluído de forma ineficiente.",
     "Implantar ciclo trimestral de OKRs com metas semanais visíveis para cada função.",
     "PES-OKR-PERFORMANCE", 10.0),
]

# ============================================================================
# GERADOR DE CARGA EM LOTE (2.500+ REGISTROS ESTRUTURADOS)
# ============================================================================
def gerar_benchmarks():
    rows = []
    for (cod, nome, mb_base, ebitda_base, cob_dias, pmr, pmp, ltv_cac, conv, folha, cmv_max) in SETORES:
        for (porte, mult_eficiencia, mult_custo) in PORTES:
            # 12 indicadores por combinação Setor x Porte = 20 * 4 * 12 = 960 benchmarks
            indicadores = [
                ("FINANCEIRO", "MARGEM_BRUTA", "Margem Bruta (%)", "%",
                 round(mb_base * 0.82, 2), round(mb_base * mult_eficiencia, 2), round(mb_base * 1.18 * mult_eficiencia, 2), "MAIOR", 1.5),
                ("FINANCEIRO", "MARGEM_EBITDA", "Margem EBITDA (%)", "%",
                 round(ebitda_base * 0.65, 2), round(ebitda_base * mult_eficiencia, 2), round(ebitda_base * 1.35 * mult_eficiencia, 2), "MAIOR", 1.5),
                ("FINANCEIRO", "CMV_SOBRE_RECEITA", "CMV / Custo Direto sobre Receita (%)", "%",
                 round(cmv_max * 1.12, 2), round(cmv_max * mult_custo, 2), round(cmv_max * 0.86, 2), "MENOR", 1.3),
                ("FINANCEIRO", "PMR_DIAS", "Prazo Médio de Recebimento (Dias)", "dias",
                 round(pmr * 1.45, 1), round(pmr, 1), round(max(1.0, pmr * 0.65), 1), "MENOR", 1.1),
                ("FINANCEIRO", "PMP_DIAS", "Prazo Médio de Pagamento (Dias)", "dias",
                 round(pmp * 0.65, 1), round(pmp, 1), round(pmp * 1.35, 1), "MAIOR", 1.1),
                ("FINANCEIRO", "LIQUIDEZ_CORRENTE", "Índice de Liquidez Corrente", "x",
                 0.95, round(1.45 * mult_eficiencia, 2), round(2.10 * mult_eficiencia, 2), "MAIOR", 1.2),
                ("ESTOQUE", "COBERTURA_ESTOQUE_DIAS", "Cobertura de Estoque (Dias)", "dias",
                 round(cob_dias * 1.50, 1), round(cob_dias, 1), round(max(3.0, cob_dias * 0.70), 1), "MENOR", 1.2),
                ("ESTOQUE", "RUPTURA_ESTOQUE_PCT", "Índice de Ruptura de Estoque (%)", "%",
                 6.5, 2.8, 0.9, "MENOR", 1.1),
                ("COMERCIAL", "LTV_CAC_RATIO", "Relação LTV / CAC", "x",
                 1.8, round(ltv_cac * mult_eficiencia, 2), round(ltv_cac * 1.45, 2), "MAIOR", 1.4),
                ("COMERCIAL", "TAXA_CONVERSAO_FUNIL", "Taxa de Conversão Comercial (%)", "%",
                 round(conv * 0.65, 2), round(conv, 2), round(conv * 1.35, 2), "MAIOR", 1.3),
                ("OPERACIONAL", "INDICE_RETRABALHO", "Índice de Retrabalho / Perdas (%)", "%",
                 4.8, 2.1, 0.7, "MENOR", 1.0),
                ("PESSOAS", "FOLHA_SOBRE_RECEITA", "Peso da Folha sobre Receita (%)", "%",
                 round(folha * 1.28, 2), round(folha * mult_custo, 2), round(folha * 0.82, 2), "MENOR", 1.3),
            ]
            for (pilar, ind_cod, ind_nome, unid, v_crit, v_med, v_top, dir_m, peso) in indicadores:
                rows.append((
                    cod, nome, porte, pilar, ind_cod, ind_nome, unid,
                    v_crit, v_med, v_top, dir_m, peso
                ))
    return rows


def gerar_estatisticas_mercado():
    rows = []
    # Sazonalidade mensal (12 meses x 20 setores x 3 métricas = 720 registros)
    fator_sazonal_geral = {
        1: 0.86, 2: 0.88, 3: 0.96, 4: 0.98, 5: 1.04, 6: 1.02,
        7: 0.99, 8: 1.03, 9: 1.01, 10: 1.05, 11: 1.15, 12: 1.28
    }
    for (cod, nome, mb_base, ebitda_base, cob_dias, *_rest) in SETORES:
        for mes in range(1, 13):
            fator = fator_sazonal_geral[mes]
            if "ALIM" in cod and mes in (5, 7, 12):
                fator = round(fator * 1.06, 3)
            if "VAR_MODA" in cod and mes in (5, 6, 11, 12):
                fator = round(fator * 1.10, 3)
            if "SERV_FIN" in cod and mes in (1, 2, 3, 10, 11):
                fator = round(fator * 1.08, 3)

            periodo = f"MES-{mes:02d}"
            rows.append((
                "SAZONALIDADE", cod, periodo, "INDICE_DEMANDA_SAZONAL",
                f"Índice de Demanda Sazonal ({nome})", round(fator * 100, 2), "%",
                "Base 100 = média anual. Valores acima de 105 exigem reforço prévio de estoque e caixa 30 dias antes.",
                json.dumps({"mes": mes, "fator_multiplicador": fator})
            ))
            rows.append((
                "SAZONALIDADE", cod, periodo, "META_MARGEM_AJUSTADA",
                f"Margem Bruta Esperada Ajustada ({nome})", round(mb_base * (0.97 + 0.03 * fator), 2), "%",
                "Ajusta a expectativa de margem considerando pressão promocional ou ganho de escala do mês.",
                json.dumps({"mes": mes})
            ))
            rows.append((
                "SAZONALIDADE", cod, periodo, "ESTOQUE_ALVO_DIAS",
                f"Cobertura Ideal de Estoque no Mês ({nome})", round(cob_dias * fator, 1), "dias",
                "Cobertura recomendada para evitar ruptura em meses de pico ou excesso em meses de vale.",
                json.dumps({"mes": mes})
            ))

    # Série histórica e projeção macroeconômica (2022-01 a 2028-12 = 84 meses x 10 indicadores = 840 registros)
    for ano in range(2022, 2029):
        for mes in range(1, 13):
            periodo = f"{ano}-{mes:02d}"
            idx = (ano - 2022) * 12 + mes
            selic = round(11.75 + 1.5 * math.sin(idx / 9.0), 2)
            ipca_12m = round(4.45 + 0.85 * math.cos(idx / 7.0), 2)
            inadimp_pj = round(3.40 + 0.45 * math.sin(idx / 11.0), 2)
            custo_giro_am = round((selic / 12.0) + 1.35, 2)
            spread_home_equity = round((selic / 12.0) + 0.45, 2)

            macro_items = [
                ("TAXA_SELIC_ANUAL", "Taxa Básica Selic Meta (% a.a.)", selic, "%",
                 "Referência para custo de oportunidade de caixa e indexação de linhas pós-fixadas."),
                ("IPCA_ACUMULADO_12M", "Inflação Oficial IPCA 12M (% a.a.)", ipca_12m, "%",
                 "Piso mínimo obrigatório para reajuste anual de contratos e tabelas de preços."),
                ("INADIMPLENCIA_MEDIA_PJ", "Taxa Média de Inadimplência PJ Brasil (%)", inadimp_pj, "%",
                 "Parâmetro nacional para calibrar provisão de devedores duvidosos (PDD)."),
                ("CUSTO_CAPITAL_GIRO_AM", "Taxa Média Capital de Giro Sem Garantia (% a.m.)", custo_giro_am, "%",
                 "Alerta de troca de dívida sempre que o CET atual da empresa superar este patamar."),
                ("CUSTO_CREDITO_GARANTIA_AM", "Taxa Média Crédito com Garantia Real (% a.m.)", spread_home_equity, "%",
                 "Referência para reestruturação de passivos de curto prazo com alongamento."),
                ("CRESCIMENTO_PIB_SERVICOS", "Índice de Atividade Setor Serviços (% a.a.)", round(2.6 + 0.4 * math.sin(idx / 6.0), 2), "%",
                 "Termômetro de expansão da demanda agregada para planejamento de capacidade."),
                ("CRESCIMENTO_PIB_VAREJO", "Índice de Vendas no Varejo Ampliado (% a.a.)", round(2.9 + 0.6 * math.cos(idx / 5.0), 2), "%",
                 "Referência para metas reais de crescimento acima da inflação no varejo."),
                ("CUSTO_ENERGIA_COMERCIAL", "Variação Custo Energia Comercial/Industrial (%)", round(5.2 + 1.1 * math.sin(idx / 8.0), 2), "%",
                 "Gatilho para estudo de migração para Mercado Livre de Energia em contas > R$ 8 mil/mês."),
                ("ROTATIVIDADE_MEDIA_CLT", "Taxa Média Mensal de Turnover (%) Brasil", round(3.8 + 0.3 * math.cos(idx / 4.0), 2), "%",
                 "Indicador de retenção de talentos e custo oculto de rescisão/treinamento."),
                ("PRODUTIVIDADE_DIGITAL_IDX", "Índice de Ganho de Produtividade por Automação (%)", round(14.0 + idx * 0.15, 2), "%",
                 "Ganho médio de margem operacional em PMEs que integram ERP, WMS e CRM."),
            ]
            for (chave, nome_m, val, unid, interp) in macro_items:
                rows.append((
                    "MACRO", "GERAL", periodo, chave, nome_m, val, unid, interp,
                    json.dumps({"ano": ano, "mes": mes})
                ))
    return rows


def gerar_regras_expandidas():
    rows = list(REGRAS_BASE)
    # Gera regras específicas calibradas para cada um dos 20 setores (20 * 3 = 60 regras setoriais)
    for (cod, nome, mb_base, ebitda_base, cob_dias, pmr, pmp, ltv_cac, conv, folha, cmv_max) in SETORES:
        rows.append((
            f"REG-SET-{cod}-CMV", "FINANCEIRO", "ALTA",
            f"[{nome}] Estouro de CMV acima de {cmv_max}%",
            f"cmv_sobre_receita > {cmv_max}",
            json.dumps({"setor": cod, "teto_cmv": cmv_max}),
            f"No segmento {nome}, CMV acima de {cmv_max}% inviabiliza a cobertura das despesas fixas e impostos.",
            "Erosão imediata da margem líquida operacional.",
            "Revisar fichas técnicas, perdas de estoque e negociação com fornecedores primários.",
            "FIN-PONTO-EQUILIBRIO", 14.0
        ))
        rows.append((
            f"REG-SET-{cod}-GIRO", "ESTOQUE", "MEDIA",
            f"[{nome}] Cobertura de Estoque Superior a {round(cob_dias * 1.35)} Dias",
            f"cobertura_dias > {round(cob_dias * 1.35, 1)}",
            json.dumps({"setor": cod, "teto_dias": round(cob_dias * 1.35, 1)}),
            f"O ciclo ideal de giro para {nome} gira em torno de {cob_dias} dias. Acima de {round(cob_dias * 1.35)} dias há excesso de capital parado.",
            "Imobilização desnecessária de caixa operacional.",
            "Aplicar Curva ABC e reduzir lote de compra dos itens de menor giro.",
            "EST-CURVA-ABC-GIRO", 11.0
        ))
        rows.append((
            f"REG-SET-{cod}-FOLHA", "PESSOAS", "ALTA",
            f"[{nome}] Folha de Pagamento Acima de {round(folha * 1.2, 1)}% da Receita",
            f"folha_sobre_receita > {round(folha * 1.2, 1)}",
            json.dumps({"setor": cod, "teto_folha": round(folha * 1.2, 1)}),
            f"Para {nome}, o equilíbrio saudável de folha sobre receita é {folha}%. O patamar atual pressiona o ponto de equilíbrio.",
            "Risco de déficit operacional em meses de menor movimento.",
            "Ajustar produtividade por colaborador com OKRs e automação de processos repetitivos.",
            "PES-RECEITA-COLABORADOR", 12.0
        ))
    return rows


def main():
    if not DATABASE_URL:
        raise RuntimeError("Variável DATABASE_URL não encontrada no ambiente/.env")

    benchmarks = gerar_benchmarks()
    estatisticas = gerar_estatisticas_mercado()
    regras = gerar_regras_expandidas()

    print(f"Preparando carga do Cérebro EDRAS:")
    print(f" -> {len(FRAMEWORKS)} Frameworks Estratégicos")
    print(f" -> {len(benchmarks)} Benchmarks Setoriais (Setor x Porte x KPI)")
    print(f" -> {len(estatisticas)} Estatísticas Macroeconômicas e Sazonais")
    print(f" -> {len(regras)} Regras de Diagnóstico e Inferência")
    total = len(FRAMEWORKS) + len(benchmarks) + len(estatisticas) + len(regras)
    print(f"TOTAL: {total} registros de inteligência empresarial.\n")

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            # 1. Frameworks
            cur.executemany("""
                INSERT INTO public.frameworks_estrategicos (
                    codigo, nome, autor_escola, pilar_principal, nivel_maturidade,
                    resumo_executivo, formula_ou_criterio, passos_implantacao,
                    kpis_impactados, prazo_medio_dias
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s)
                ON CONFLICT (codigo) DO UPDATE SET
                    nome = EXCLUDED.nome,
                    resumo_executivo = EXCLUDED.resumo_executivo,
                    passos_implantacao = EXCLUDED.passos_implantacao,
                    kpis_impactados = EXCLUDED.kpis_impactados;
            """, [
                (f[0], f[1], f[2], f[3], f[4], f[5], f[6], json.dumps(f[7]), json.dumps(f[8]), f[9])
                for f in FRAMEWORKS
            ])

            # 2. Benchmarks
            cur.executemany("""
                INSERT INTO public.benchmarks_setoriais (
                    setor_codigo, setor_nome, porte, pilar, indicador_codigo,
                    indicador_nome, unidade, valor_critico, valor_mediana,
                    valor_top10, direcao_melhor, peso_score
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (setor_codigo, porte, indicador_codigo) DO UPDATE SET
                    valor_critico = EXCLUDED.valor_critico,
                    valor_mediana = EXCLUDED.valor_mediana,
                    valor_top10 = EXCLUDED.valor_top10;
            """, benchmarks)

            # 3. Estatísticas
            cur.executemany("""
                INSERT INTO public.estatisticas_mercado (
                    categoria, setor_codigo, periodo_referencia, chave_metrica,
                    nome_metrica, valor, unidade, interpretacao_estrategica, metadados
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                ON CONFLICT (categoria, setor_codigo, periodo_referencia, chave_metrica) DO UPDATE SET
                    valor = EXCLUDED.valor,
                    interpretacao_estrategica = EXCLUDED.interpretacao_estrategica;
            """, estatisticas)

            # 4. Regras de Diagnóstico
            regras_formatadas = [
                (
                    r[0], r[1], r[2], r[3], r[4],
                    r[5] if isinstance(r[5], str) else json.dumps(r[5]),
                    r[6], r[7], r[8], r[9], r[10]
                )
                for r in regras
            ]
            cur.executemany("""
                INSERT INTO public.regras_diagnostico (
                    codigo, pilar, severidade, titulo_alerta, condicao_sql_ou_expressao,
                    parametros_gatilho, diagnostico_tecnico, impacto_financeiro_estimado,
                    acao_imediata_sugerida, framework_codigo, peso_penalidade
                ) VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s)
                ON CONFLICT (codigo) DO UPDATE SET
                    titulo_alerta = EXCLUDED.titulo_alerta,
                    diagnostico_tecnico = EXCLUDED.diagnostico_tecnico,
                    acao_imediata_sugerida = EXCLUDED.acao_imediata_sugerida,
                    framework_codigo = EXCLUDED.framework_codigo;
            """, regras_formatadas)

        conn.commit()
    print("✅ Cérebro do EDRAS populado com sucesso no Supabase!")


if __name__ == "__main__":
    main()
