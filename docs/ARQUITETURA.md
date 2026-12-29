# Arquitetura do EDRAS 360° — mapa honesto (2026-12-29)

Este documento registra o que o EDRAS 360° **já tem**, o que foi
**adicionado** em 2026-12-29 a partir das tecnologias pedidas pelo
dono (referência: vaga de Pessoa Engenheira de Software da FranQ) e o
que é **caminho futuro** — sem fingir que tecnologia futura já roda.

## Como o sistema é hoje

- **Python já existe aqui — não foi adicionado agora.** O backend é
  Python 3.11 (`.python-version`, `render.yaml`) com **Flask**
  (`app.py` + blueprints em `routes/`), servido por **gunicorn** no
  **Render** (`render.yaml`, serviço `sistema-edras-360`).
- **Banco relacional:** PostgreSQL no **Supabase**, acessado com
  `psycopg` direto nas rotas/serviços; `models/models.py` guarda
  modelos SQLAlchemy legados usados só por scripts de manutenção.
  Migrações numeradas em `sql/` (01–17).
- **Frontend:** HTML/CSS/JavaScript puros em `static/`, Chart.js,
  PWA instalável, idiomas **PT/EN/ES sempre visíveis**
  (`static/i18n.js`). Botão **← Voltar só nas telas do sistema**,
  nunca no site público (`static/voltar.js`, injetado pelo `app.py`
  fora das rotas públicas). Não há aba TI no EDRAS; o termo é **PDV**,
  nunca PDA. O EDRAS **não emite nota fiscal**.
- **APIs:** 136 caminhos / 151 registros de rota Flask (contagem dos
  decoradores `@*.route` em `app.py` + `routes/*.py` em 2026-12-29),
  incluindo a **ponte autorizada LcA-ERP → EDRAS**
  (`routes/routes_ponte_erp.py`), o conector para IAs com OpenAPI
  público (`GET /api/conector-ia/openapi.json`) e webhooks de
  entrada (WhatsApp, Mercado Pago) e de saída assinados (HMAC, com
  fila/retry no banco). Catálogo em [APIS.md](APIS.md).
- **LGPD (regra inegociável):** aceite LGPD (`/api/lgpd/aceite`) e
  consentimento de ofertas (`/api/lgpd/ofertas`) só a **própria
  empresa** registra/revoga, na conta dela; ADM/master só vê
  status/protocolo em leitura e o servidor recusa registro pelo ADM
  (403). Nenhum módulo novo muda isso.
- **Testes (TDD na prática do repo):** 35 arquivos `scripts/teste_*.py`
  antes desta entrega (36 com o novo), sem banco real, cada um roda
  sozinho e sai com erro se algo falhar
  (`for f in scripts/teste_*.py; do python3 "$f" || exit 1; done`).
- **Git:** repositório GitHub, deploy a partir da branch `main`.
  Processo ágil formal (cerimônias/quadro) não é afirmado aqui: o que
  existe e é verificável é Git + testes + deploy contínuo no Render.

## Mapa frente à lista de tecnologias

| Tecnologia pedida | Estado no EDRAS | Evidência / observação |
| --- | --- | --- |
| Python | **Já existia** | Python 3.11, `app.py`, `routes/`, `services/` |
| Django | **Não existe — fora do caminho (decisão do dono)** | Hoje é Flask, mantido por leveza; ver seção própria abaixo |
| Clean Code / Design Patterns | **Já existia em parte** | Blueprints por domínio, camada `services/` pura/testável, validação estrita (`services/validacao.py`); reforçado pelos módulos novos |
| Banco de dados relacional | **Já existia** | PostgreSQL (Supabase) + `psycopg`; SQLAlchemy legado em `models/` |
| Git | **Já existia** | GitHub, branch `main` |
| Metodologia ágil | **Não afirmado** | Sem registro de cerimônias no repo; entregas iterativas com testes |
| AWS EKS/RDS | **Não existe — caminho futuro** | Hoje Render (app) + Supabase (banco); ver abaixo |
| APIs | **Já existia** | 136 caminhos; [APIS.md](APIS.md); OpenAPI do conector de IA |
| Soluções baseadas em eventos | **Parcial → reforçado** | Já havia webhooks (entrada/saída com fila/retry) e eventos de notificação; **adicionado** pub/sub em processo (`services/eventos.py`) |
| Serverless / FaaS | **Não existe — caminho futuro** | Hoje processo contínuo (gunicorn); ver abaixo |
| Arquitetura AWS | **Não existe — caminho futuro** | Nenhum serviço AWS em uso; ver abaixo |
| ETL | **Parcial → reforçado** | Já havia importações (OFX, eCAC, ponte ERP); **adicionado** pipeline ETL puro/testável (`services/etl.py`) |
| Node.js ou Go | **Não existe no backend** | JavaScript só no frontend (`static/`); Go é caminho futuro opcional |
| TDD | **Já existia na prática** | Suíte `scripts/teste_*.py` sem banco real; módulos novos nasceram com teste |
| Data Storage / Architecture | **Já existia** | PostgreSQL relacional + JSONB pontual (`dados_completos`), migrações `sql/`, minimização LGPD |

## O que foi adicionado em 2026-12-29

Módulos **prontos e testados, ainda não ligados** a um fluxo de
produção — de propósito: ligar sem necessidade mudaria comportamento
de um sistema no ar. A ligação futura usa a mesma interface.

### `services/eventos.py` — eventos pub/sub

Publicador e assinantes desacoplados: `assinar(nome, handler)`,
`publicar(nome, payload)`, curinga `*`, assinatura de uma vez,
cancelamento e isolamento de erro (assinante que falha não derruba
os demais; o erro volta nomeado no resultado). Só biblioteca padrão,
thread-safe, sem banco/rede.

**Limite honesto:** é pub/sub **em processo** — não é fila durável,
não atravessa workers/instâncias e evento sem assinante não fica
guardado. Garantia de entrega hoje continua nos webhooks do conector
de IA (fila/retry no banco) e nas notificações (dedup/opt-in).

### `services/etl.py` — ETL extrair → transformar → carregar

Pipeline puro: `extrair` (fonte chamável/iterável/dict; vazio é
vazio), `transformar` (erro por registro coletado com índice, ou
modo estrito que interrompe; devolver `None` descarta/filtra) e
`carregar` (destino chamável ou lista; **lote vazio não chama o
destino**, nunca apaga o que existe). Transformações prontas:
`selecionar_campos` (não inventa campo), `renomear_campos`,
`exigir_campos`, `compor`. Resultado auditável com contadores
lidos/transformados/carregados/erros.

**Limite honesto:** é a etapa de transformação em memória, não um
orquestrador (sem agendamento/checkpoint/carga incremental).

### Testes

`scripts/teste_eventos_etl.py` — 34 checagens cobrindo entrega,
curinga, uma-vez, cancelamento, isolamento de erro, validação,
pipeline completo, erro por registro, modo estrito e vazio.

## Caminho futuro (verificar como implementar depois — nada migrado)

### Django — o que é e por que não adotar (decisão do dono)

Django é um framework web Python "baterias inclusas" (ORM, migrations,
admin gerado, autenticação prontos, estrutura opinativa). **Decisão do
Leandro (2026-12-29): Flask é mais leve, deixa como está — Django fora
do caminho, sem migração planejada.** O EDRAS já é Python; o framework
é Flask (minimalista: blueprints + SQL direto com `psycopg`), e trocar
seria reescrever a camada web sem ganho provado. Django só voltaria à
mesa se um dia houvesse um ganho concreto demonstrado — não é caminho
futuro planejado.

### AWS (EKS/RDS) e arquitetura AWS — o que é e como seria

AWS é a nuvem da Amazon. **EKS** é Kubernetes gerenciado (orquestra
contêineres: escala, reinicia, distribui réplicas); **RDS** é banco
relacional gerenciado (no nosso caso, PostgreSQL com backup/failover
da AWS). Hoje o EDRAS roda no Render (processo gunicorn) com banco
no Supabase — **nada roda em AWS**. Caminho futuro, se volume/custo/
exigência de cliente pedir: (1) empacotar o app em contêiner
(Dockerfile) e provar local; (2) RDS PostgreSQL como destino de uma
migração de banco planejada (dump/restore + janela, `DATABASE_URL`
troca sem mudar código, pois o acesso já é `psycopg`); (3) EKS só se
houver necessidade real de orquestração — para um serviço web único,
um serviço de contêiner mais simples (ECS/App Runner) costuma bastar
antes de Kubernetes. Custo, região (LGPD: dado no Brasil pede
`sa-east-1`) e operação 24h entram na decisão; não é troca gratuita.

### Serverless / FaaS — o que é e como seria

Serverless/FaaS (ex.: AWS Lambda) é rodar funções sob demanda: a
nuvem sobe a função a cada evento/chamada e cobra por execução, sem
servidor contínuo. Combina com tarefas curtas e orientadas a evento
(processar um webhook, gerar um relatório, um job de ETL agendado),
não com o app web inteiro de sessão longa como ele é hoje. Caminho
futuro: extrair primeiro uma tarefa isolada e sem estado — os
módulos `services/eventos.py`/`services/etl.py` foram desenhados
puros justamente para poderem virar o núcleo de uma função assim —
com fila durável na frente (ex.: SQS/EventBridge) para garantia de
entrega, e só então avaliar custo/latência (cold start) contra o
processo atual no Render.

### Go (e Node.js) — onde entraria

Go é linguagem compilada, forte em serviços de rede concorrentes;
Node.js é JavaScript no servidor. Nenhum dos dois roda no backend do
EDRAS hoje (JavaScript existe só no frontend). Entrariam, se um dia
precisar, como serviço satélite específico (ex.: um coletor de alta
concorrência) conversando por API/eventos com o núcleo Python — não
como reescrita do EDRAS.
