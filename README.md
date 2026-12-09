# EDRAS SaaS — Plataforma de Consultoria Empresarial 360° (v0.2.0)

Plataforma SaaS multiempresa para consultoria empresarial 360° integrada aos módulos **ERP, CRM, WMS e SAP (Contábil & Fiscal)** — **sem PDA e sem VOM** — desenvolvida em **Flask + SQLAlchemy + Supabase/PostgreSQL + Chart.js**, pronta para deploy no **Render** com cobrança via **Mercado Pago**.

## Estrutura de Arquivos

- `app.py` — Aplicação principal Flask e roteamento entre Portal do Cliente (`/app`) e Console EDRAS Administrador (`/admin`).
- `models.py` — Modelos multiempresa (`Empresa`, `Usuario`, `Plano`, `Assinatura`) e módulos operacionais (`ERP`, `WMS`, `CRM`, `SAP`).
- `models_consultoria.py` — Modelos de Consultoria 360° (`Diagnostico360`, `IndicadorMensal`, `ProblemaOportunidade`, `PlanoAcao`) e Contabilidade (`PartidaContabil`, `FechamentoContabil`).
- `consultoria_engine.py` — Motor que consolida os dados reais do banco por competência (`YYYY-MM`), calcula os scores de 0 a 100 e gera achados automáticos.
- `sap_contabil_service.py` — Validação de partidas dobradas (`Débito = Crédito`), estorno contábil, fechamento de competência, balancete e DRE.
- `routes.py` & `routes_consultoria.py` — APIs REST isoladas por `empresa_id` e endpoints administrativos.
- `routes_planejamento.py` — APIs de Cadastro do Cliente, Sucessão Patrimonial, Planejamento Fiscal e Leads do site público (`planejamento_bp`), incluindo o cadastro completo público (`POST /api/public/lead-completo`, sem login, vira lead para revisão do ADM) e a conversão do lead em cliente com os dados completos.
- `models_planejamento.py` — Modelos SQLAlchemy do planejamento: clientes, patrimônio, investimentos, bancos, cartões, metas, documentos, seguros, planos de sucessão, planejamentos fiscais, CNAEs e leads (o lead tem `dados_completos`, JSONB com o cadastro completo do site).
- `sql/supabase_cadastro_sucessao_fiscal.sql` — Migração Supabase: 12 tabelas do cadastro, sucessão, planejamento fiscal e leads (executar no SQL Editor do Supabase, antes de usar as novas áreas).
- `sql/supabase_lead_completo.sql` — Migração Supabase: coluna `leads_site.dados_completos` (JSONB) do cadastro completo do site — executar DEPOIS da migração anterior. Ordem das migrações: `supabase_cadastro_sucessao_fiscal.sql` → `supabase_lead_completo.sql` → `21-corrige-colunas-500.sql` (correção das colunas do resumo 360).
- `static/site.html` — Site público EDRAS (rota `/site`): chamariz do relatório 360° com cadastro COMPLETO estilo banco em 6 passos (você, dados pessoais/endereço/renda, família/cônjuge, patrimônio/investimentos, bancos/cartões/metas, seguros/documentos), LGPD obrigatória e opção de deixar só o contato. Sem promessas de score, crédito ou valores.
- `static/cadastro-cliente.html` — Cadastro do cliente (ADM): dados pessoais, cônjuge, patrimônio, receitas, investimentos, bancos, cartões, metas e documentos; tabela de leads com selo Cadastro Completo/Simples, botão Ver (revisão do cadastro completo) e conversão em cliente. Link em destaque no console do ADM (`static/admin.html`) e no cartão do ADM em `static/index.html`.
- `static/sucessao-patrimonial.html` — Sucessão patrimonial (ADM): previdência, seguros, investimentos, metas e análise cobertura x necessidade.
- `static/planejamento-fiscal.html` — Planejamento fiscal (ADM): simulação de migração de regime (Simples Nacional / Lucro Presumido / Lucro Real), PAT e CNAEs por segmento.
- `static/logo.png` — Logo LcAdvisory exibido no login e no cabeçalho (arquivo a ser enviado; o HTML já aponta para ele).
- `saas.py` — Autenticação, CSRF, catálogo de planos (`Start`, `Business`, `Professional`, `Enterprise`) e webhook do Mercado Pago.
- `sql/supabase_consultoria_360.sql` — Script SQL com índices e RLS para executar no Supabase.
- `static/index.html` — Portal do Cliente com os 3 gráficos Chart.js alimentados por dados reais e exportação PDF.
- `static/admin.html` — Console EDRAS Administrador para acompanhamento da carteira, publicação de pareceres e gestão do plano de ação.

## Execução Rápida

```bash
pip install -r requirements.txt
cp .env.example .env
python init_db.py
python create_superadmin.py
python app.py
```
