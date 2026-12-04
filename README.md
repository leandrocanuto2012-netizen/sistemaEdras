# EDRAS SaaS — Plataforma de Consultoria Empresarial 360° (v0.2.0)

Plataforma SaaS multiempresa para consultoria empresarial 360° integrada aos módulos **ERP, CRM, WMS e SAP (Contábil & Fiscal)** — **sem PDA e sem VOM** — desenvolvida em **Flask + SQLAlchemy + Supabase/PostgreSQL + Chart.js**, pronta para deploy no **Render** com cobrança via **Mercado Pago**.

## Estrutura de Arquivos

- `app.py` — Aplicação principal Flask e roteamento entre Portal do Cliente (`/app`) e Console EDRAS Administrador (`/admin`).
- `models.py` — Modelos multiempresa (`Empresa`, `Usuario`, `Plano`, `Assinatura`) e módulos operacionais (`ERP`, `WMS`, `CRM`, `SAP`).
- `models_consultoria.py` — Modelos de Consultoria 360° (`Diagnostico360`, `IndicadorMensal`, `ProblemaOportunidade`, `PlanoAcao`) e Contabilidade (`PartidaContabil`, `FechamentoContabil`).
- `consultoria_engine.py` — Motor que consolida os dados reais do banco por competência (`YYYY-MM`), calcula os scores de 0 a 100 e gera achados automáticos.
- `sap_contabil_service.py` — Validação de partidas dobradas (`Débito = Crédito`), estorno contábil, fechamento de competência, balancete e DRE.
- `routes.py` & `routes_consultoria.py` — APIs REST isoladas por `empresa_id` e endpoints administrativos.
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
