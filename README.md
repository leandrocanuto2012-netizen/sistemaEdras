# EDRAS SaaS — Plataforma de Consultoria Empresarial 360° (v0.2.0)

Plataforma SaaS multiempresa para consultoria empresarial 360° integrada aos módulos **ERP, CRM, WMS e SAP (Contábil & Fiscal)** — **sem PDA e sem VOM** — desenvolvida em **Flask + SQLAlchemy + Supabase/PostgreSQL + Chart.js**, pronta para deploy no **Render** com cobrança via **Mercado Pago**.

## Estrutura de Arquivos

Os arquivos Python ficam na raiz (o `app.py` importa os módulos pelo nome e o Render sobe com `gunicorn app:app` — não mova os `.py` para subpastas sem ajustar os imports e o `render.yaml`).

- `app.py` — Aplicação principal Flask e roteamento entre Portal do Cliente (`/app`) e Console EDRAS Administrador (`/admin`).
- `models.py` — Modelos multiempresa (`Empresa`, `Usuario`, `Plano`, `Assinatura`) e módulos operacionais (`ERP`, `WMS`, `CRM`, `SAP`).
- `models_consultoria.py` — Modelos de Consultoria 360° (`Diagnostico360`, `IndicadorMensal`, `ProblemaOportunidade`, `PlanoAcao`) e Contabilidade (`PartidaContabil`, `FechamentoContabil`).
- `consultoria_engine.py` — Motor que consolida os dados reais do banco por competência (`YYYY-MM`), calcula os scores de 0 a 100 e gera achados automáticos.
- `sap_contabil_service.py` — Validação de partidas dobradas (`Débito = Crédito`), estorno contábil, fechamento de competência, balancete e DRE.
- `routes.py` & `routes_consultoria.py` — APIs REST isoladas por `empresa_id` e endpoints administrativos.
- `routes_planejamento.py` — APIs de Cadastro do Cliente, Sucessão Patrimonial, Planejamento Fiscal e Leads do site público (`planejamento_bp`), incluindo o cadastro completo público (`POST /api/public/lead-completo`, sem login, vira lead para revisão do ADM) e a conversão do lead em cliente com os dados completos.
- `models_planejamento.py` — Modelos SQLAlchemy do planejamento: clientes, patrimônio, investimentos, bancos, cartões, metas, documentos, seguros, planos de sucessão, planejamentos fiscais, CNAEs e leads (o lead tem `dados_completos`, JSONB com o cadastro completo do site).
- `saas.py` — Autenticação, CSRF, catálogo de planos (`Start`, `Business`, `Professional`, `Enterprise`) e webhook do Mercado Pago.
- `services.py` — Serviços auxiliares.
- `seed_cerebro_edras.py` — Seed do "cérebro" EDRAS.
- `init_db.py` — Criação inicial do banco. `create_superadmin.py` — Criação interativa do superadmin (pede nome, e-mail e senha; não há senha padrão).
- `governanca_macro.html` — Trecho HTML do módulo de Governança Macro (fragmento para embutir, não é uma página completa).
- `render.yaml` — Serviço `sistema-edras-360` no Render (deploy a partir da `main`).

### `sql/` — Migrações (rodar no SQL Editor do Supabase, nesta ordem)

- `sql/supabase_cadastro_sucessao_fiscal.sql` — 12 tabelas do cadastro, sucessão, planejamento fiscal e leads.
- `sql/supabase_lead_completo.sql` — Coluna `leads_site.dados_completos` (JSONB) do cadastro completo do site — executar DEPOIS da migração anterior.
- `sql/21-corrige-colunas-500.sql` — Correção das colunas do resumo 360 (por último).

### `static/` — Páginas e telas

- `static/site.html` — Site público EDRAS (rota `/` e `/site`): chamariz do relatório 360° com cadastro COMPLETO estilo banco em 6 passos (você, dados pessoais/endereço/renda, família/cônjuge, patrimônio/investimentos, bancos/cartões/metas, seguros/documentos), LGPD obrigatória e opção de deixar só o contato. Sem promessas de score, crédito ou valores. A logo LC e a foto do consultor estão embutidas na página como data URI (o conector do GitHub não envia imagens binárias). No topo do site ficam os botões "Entrar no EDRAS 360" (administrador) e "Minha conta" (cliente), que abrem o login já com o perfil selecionado.
- `static/index.html` — Login e aplicativo EDRAS (rota `/entrar`, com `?perfil=admin` ou `?perfil=cliente` para pré-selecionar o perfil): Portal do Cliente com os 3 gráficos Chart.js alimentados por dados reais e exportação PDF. O fundo da tela de login usa a cor do site (`#070a12`).
- `static/admin.html` — Console EDRAS Administrador para acompanhamento da carteira, publicação de pareceres e gestão do plano de ação.
- `static/cadastro-cliente.html` — Cadastro do cliente (ADM): dados pessoais, cônjuge, patrimônio, receitas, investimentos, bancos, cartões, metas e documentos; tabela de leads com selo Cadastro Completo/Simples, botão Ver (revisão do cadastro completo) e conversão em cliente. Link em destaque no console do ADM (`static/admin.html`) e no cartão do ADM em `static/index.html`.
- `static/sucessao-patrimonial.html` — Sucessão patrimonial (ADM): previdência, seguros, investimentos, metas e análise cobertura x necessidade.
- `static/planejamento-fiscal.html` — Planejamento fiscal (ADM): simulação de migração de regime (Simples Nacional / Lucro Presumido / Lucro Real), PAT e CNAEs por segmento.
- `static/portal.html` — Portal.
- `static/admin/` — Telas do console do ADM.

### `docs/` — Documentação

- `docs/DEPLOY_RENDER_SUPABASE.md` — Como subir no Render com Supabase.
- `docs/MIGRACAO_SUPABASE_MERCADOPAGO.md` — Migração para Supabase e Mercado Pago.
- `docs/SECURITY.md` — Notas de segurança (não há senha padrão de superadmin; crie uma senha forte e exclusiva).

## Execução Rápida

```bash
pip install -r requirements.txt
cp .env.example .env
python init_db.py
python create_superadmin.py
python app.py
```
