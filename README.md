# EDRAS 360° — Plataforma de Consultoria Empresarial

Plataforma SaaS multiempresa da **LcAdvisory** para consultoria empresarial 360°: diagnóstico completo da empresa, análise de crédito e BACEN/SCR, governança, sucessão patrimonial e planejamento fiscal — com os módulos **ERP, CRM, WMS e SAP (Contábil & Fiscal)** no mesmo lugar.

**Site público:** https://sistemaedras.onrender.com/ — **Deploy:** Render, a partir da branch `main` — **Banco:** Supabase/PostgreSQL

## O que o EDRAS 360° faz

- **Site público com cadastro completo** — o visitante faz um cadastro em 6 passos, estilo cadastro de banco (dados pessoais, família, patrimônio, investimentos, bancos, cartões, metas, seguros e documentos), com aceite LGPD obrigatório, ou deixa só nome e e-mail. O cadastro chega como *lead* e é revisado pela equipe antes de virar cliente.
- **Diagnóstico 360°** — consolida os dados reais do banco por competência (`YYYY-MM`), calcula scores de 0 a 100 e gera achados automáticos, com revisão humana: nenhuma decisão é tomada só por um sistema.
- **Crédito e BACEN/SCR** — levantamento de dados de crédito, BACEN/SCR e fiscal para o relatório.
- **Sucessão patrimonial** — previdência, seguros, investimentos e metas, com análise de cobertura versus necessidade.
- **Planejamento fiscal** — simulação de migração de regime (Simples Nacional, Lucro Presumido e Lucro Real), PAT e CNAEs por segmento.
- **Portal do Cliente** — 3 gráficos alimentados por dados reais e exportação em PDF.
- **Console do Administrador** — acompanhamento da carteira, publicação de pareceres e gestão do plano de ação.
- **Contrato de adesão digital** — após o cadastro, o usuário lê e assina o contrato na página `/contrato-adesao` (desenhando, digitando o nome ou enviando foto da assinatura física), com protocolo e hash SHA-256 de integridade, e opção de imprimir a via.

## Stack

| Camada | Tecnologia |
| --- | --- |
| Backend | Flask (Python 3.11) + psycopg direto no Supabase |
| Banco | Supabase / PostgreSQL |
| Frontend | HTML + CSS + JavaScript puros, Chart.js |
| Pagamento | Mercado Pago |
| Deploy | Render (`gunicorn app:app`) |

## Rotas

| Rota | O que serve |
| --- | --- |
| `/` | Site público (o mesmo de `/site`) |
| `/site` | Site público |
| `/entrar` | Login e aplicativo (Portal do Cliente / EDRAS Administrador). `?perfil=admin` ou `?perfil=cliente` pré-seleciona o perfil |
| `/contrato-adesao` | Contrato de Adesão para assinatura digital (aceita `?lead_id=&nome=&documento=&email=&empresa=`) |
| `/health` | `{"status": "ok"}` — verificação de saúde |
| `POST /api/public/lead` | Cadastro simples do site (nome + e-mail) — vira lead |
| `POST /api/public/lead-completo` | Cadastro completo do site — vira lead, com `dados_completos` (JSONB) |
| `POST /api/public/contrato-assinar` | Assinatura digital do contrato — devolve `{protocolo, hash}` |
| `POST /api/login` · `POST /api/logout` | Autenticação (sessão + token) |

Os endpoints públicos (`/api/public/*`) não exigem login. O envio público **nunca cria cliente direto**: vira lead com status `NOVO` e só o administrador revisa e converte.

## Estrutura do repositório

Os arquivos Python ficam na **raiz** — o `app.py` importa os módulos pelo nome e o Render sobe com `gunicorn app:app`. Não mova os `.py` para subpastas sem ajustar os imports e o `render.yaml`.

```
.
├── app.py                    # Aplicação Flask: rotas /, /site, /entrar, /contrato-adesao, /health, /api/login
├── routes.py                 # APIs REST isoladas por empresa_id e endpoints administrativos
├── routes_consultoria.py     # APIs de Consultoria 360° (diagnóstico, indicadores, plano de ação)
├── routes_planejamento.py    # Cadastro do Cliente, sucessão, planejamento fiscal e leads do site (blueprint planejamento)
├── models.py                 # Empresa, Usuario, Plano, Assinatura e módulos operacionais (ERP, WMS, CRM, SAP)
├── models_consultoria.py     # Diagnostico360, IndicadorMensal, ProblemaOportunidade, PlanoAcao, contabilidade
├── models_planejamento.py    # Clientes, patrimônio, investimentos, bancos, cartões, metas, documentos, seguros, sucessão, fiscal, leads
├── consultoria_engine.py     # Motor do diagnóstico: consolida dados por competência, scores e achados
├── sap_contabil_service.py   # Partidas dobradas, estorno, fechamento de competência, balancete e DRE
├── saas.py                   # Autenticação, CSRF, planos (Start, Business, Professional, Enterprise) e webhook do Mercado Pago
├── services.py               # Serviços auxiliares
├── seed_cerebro_edras.py     # Seed do "cérebro" EDRAS
├── init_db.py                # Criação inicial do banco
├── create_superadmin.py      # Criação interativa do superadmin (pede nome, e-mail e senha)
├── governanca_macro.html     # Trecho HTML do módulo de Governança Macro (fragmento para embutir)
├── render.yaml               # Serviço sistema-edras-360 no Render
├── requirements.txt
├── .env.example
├── sql/                      # Migrações do Supabase (ver ordem abaixo)
├── static/                   # Páginas: site.html, index.html, admin.html, contrato-adesao.html, cadastro-cliente.html, ...
└── docs/                     # Documentação
    ├── DEPLOY_RENDER_SUPABASE.md
    ├── MIGRACAO_SUPABASE_MERCADOPAGO.md
    ├── SECURITY.md
    └── CONTRATO_ADESAO_EDRAS360.md   # Contrato de Adesão (minuta — revisar com advogado antes do uso em produção)
```

### `sql/` — migrações (rodar no SQL Editor do Supabase, nesta ordem)

1. `sql/supabase_cadastro_sucessao_fiscal.sql` — 12 tabelas do cadastro, sucessão, planejamento fiscal e leads.
2. `sql/supabase_lead_completo.sql` — coluna `leads_site.dados_completos` (JSONB) do cadastro completo do site.
3. `sql/21-corrige-colunas-500.sql` — correção das colunas do resumo 360.

Sem a migração 2, o cadastro completo e a assinatura do contrato devolvem erro 503 com a mensagem da migração pendente.

### `static/` — páginas principais

- `site.html` — site público (rotas `/` e `/site`). Logo LC e foto do consultor embutidas como data URI. No topo: botões **Entrar no EDRAS 360** e **Minha conta**, que abrem o login já com o perfil selecionado.
- `index.html` — login e aplicativo (rota `/entrar`). O fundo da tela de login usa a cor do site (`#070a12`).
- `contrato-adesao.html` — contrato para assinatura digital (rota `/contrato-adesao`).
- `admin.html` — console do administrador; `cadastro-cliente.html` — cadastro do cliente (ADM) com revisão e conversão de leads; `sucessao-patrimonial.html` — sucessão; `planejamento-fiscal.html` — planejamento fiscal; `portal.html` — portal; `admin/` — telas do console.

## Como rodar localmente

```bash
pip install -r requirements.txt
cp .env.example .env        # preencha DATABASE_URL, SECRET_KEY e as chaves do Mercado Pago
python init_db.py
python create_superadmin.py # cria o superadmin (não há senha padrão)
python app.py               # abre em http://localhost:10000
```

## Deploy no Render

O serviço `sistema-edras-360` faz deploy automático a partir da branch `main`. Variáveis de ambiente no painel do Render: `DATABASE_URL`, `SECRET_KEY`, `MP_ACCESS_TOKEN` e `MP_WEBHOOK_SECRET`. Detalhes em `docs/DEPLOY_RENDER_SUPABASE.md`.

## LGPD e contrato de adesão

- O cadastro do site exige o aceite do termo LGPD (Lei nº 13.709/2018). Os dados servem apenas para preparar o relatório EDRAS 360° e para o contato da equipe — sem venda ou compartilhamento com terceiros sem autorização.
- Após o cadastro, o usuário assina o **Contrato de Adesão** em `/contrato-adesao`: assinatura desenhada, digitada ou foto da assinatura física, com aceite LGPD obrigatório. Cada assinatura gera um **protocolo** (`EDRAS-AAAAMMDD-<lead>-<seq>`) e um **hash SHA-256** de integridade, gravados em `leads_site.dados_completos.contrato_adesao`. A página também permite imprimir a via do contrato.
- O texto integral do contrato está em `docs/CONTRATO_ADESAO_EDRAS360.md` — pautado no Código Civil (arts. 423 e 424), na LGPD, no Marco Civil da Internet e na legislação de assinatura eletrônica (MP nº 2.200-2/2001 e Lei nº 14.063/2020). É uma **minuta: revise com um advogado antes do uso em produção** e preencha os campos `[PREENCHER]` (CNPJ, endereço e cidade do foro da LcAdvisory).

## Segurança

- **Não há senha padrão de superadmin.** Crie uma senha forte e exclusiva com `create_superadmin.py` (mínimo de 12 caracteres recomendado).
- A senha padrão do *seed* existe apenas nos dados de exemplo do código — troque-a antes de usar em produção.
- Credenciais ficam em variáveis de ambiente (`.env`, fora do repositório). Nunca commite o `.env`.
