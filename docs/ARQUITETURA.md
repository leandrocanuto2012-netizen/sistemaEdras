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
  antes desta entrega (37 com os novos), sem banco real, cada um roda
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
| Serverless / FaaS | **Na prática, em parte; FaaS formal não** | Serviço web no Render que dorme/acorda, webhooks sob demanda e fila persistida; sem AWS Lambda/FaaS — ver abaixo |
| Arquitetura AWS | **Não existe — caminho futuro** | Nenhum serviço AWS em uso; ver abaixo |
| ETL | **Parcial → reforçado e ligado a 1 fluxo** | Já havia importações (OFX, eCAC, ponte ERP); **adicionado** pipeline ETL puro/testável (`services/etl.py`), ligado em 2026-12-29 às coleções do espelho `segmento_operacao` (ponte ERP→EDRAS) |
| Node.js ou Go | **Não existe no backend** | JavaScript só no frontend (`static/`); Go é caminho futuro opcional |
| TDD | **Já existia na prática** | Suíte `scripts/teste_*.py` sem banco real; módulos novos nasceram com teste |
| Data Storage / Architecture | **Já existia** | PostgreSQL relacional + JSONB pontual (`dados_completos`), migrações `sql/`, minimização LGPD |

## O que foi adicionado em 2026-12-29

Módulos **prontos e testados**. O pub/sub (`eventos.py`) segue ainda
não ligado a um fluxo de produção; o ETL (`etl.py`) foi ligado em
2026-12-29 a **um** fluxo real de baixo risco (abaixo), com entrada e
saída idênticas provadas por teste de equivalência — ligar o resto,
um fluxo por vez, usa a mesma interface.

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

**Como usar** (quem chama decide fonte, transformação e destino):

```python
from services.etl import executar_pipeline, compor, exigir_campos, selecionar_campos

res = executar_pipeline(
    fonte=lambda: ler_registros_da_ponte(),      # iterável de dict, dict único ou None
    funcao_transformacao=compor(
        exigir_campos("nome", "valor"),
        selecionar_campos("nome", "valor"),       # não inventa campo ausente
    ),
    destino=lambda lote: gravar(lote),            # ou uma lista; pode devolver a contagem
    estrito=False,  # padrão: erro de 1 registro é coletado, o lote segue
)
# res.lidos / res.transformados / res.carregados / res.erros / res.ok
```

**Casos de mesa cobertos** (`python3 scripts/teste_eventos_etl.py`):
pipeline completo com contadores; vazio (`None`/`[]`/fonte devolvendo
`None`) é ok e **não chama o destino** — carregar vazio nunca apaga o
que existe; tudo descartado (`None` na transformação) também não chama
o destino; erro por registro coletado com índice e lote segue; modo
estrito interrompe e não carrega parcial; falha de conexão na fonte
propaga sem tocar o destino; falha de conexão no destino propaga sem
sucesso fingido; tipo errado (fonte texto, registro não-dict,
transformação devolvendo não-dict, destino de tipo errado) é erro
nomeado; gerador/iterável extrai; destino confirmando contagem parcial
é respeitado (`True` não é contagem); `exigir_campos` aceita zero e
recusa vazio/ausente.

**Limites honestos:** um lote por chamada, em memória — sem
agendamento, sem checkpoint/retomada, sem carga incremental, sem
transação entre fonte e destino. Registro tem que ser `dict`: formato
diferente é erro nomeado, o ETL não adivinha nem inventa campo. Não
registra aceite/consentimento LGPD por ninguém — isso continua só a
própria empresa.

**Fluxo real ligado (2026-12-29, autorização do Leandro):** as
**coleções do espelho `segmento_operacao`** da ponte ERP→EDRAS
(`sanitizar_segmento_operacao` em `routes/routes_ponte_erp.py`).
Escolha de baixo risco: só agregados (nome de coleção + contagem),
achado com desconto 0, não mexe em score/confiança, sem dado pessoal
e bloco ausente continua `None`. Só o miolo trocou: cada coleção vira
um registro `{nome, qtd}` (teto de 80 antes de filtrar, como antes),
a transformação valida formato/contagem e devolve `None` para
descartar a inválida (ausente continua ausente, nunca 0 inventado) e
o destino é a lista em memória que remonta o mesmo dict, na mesma
ordem — nada é gravado, como antes. O restante do bloco (segmento,
vendas) e os demais espelhos (inclusive tributos IBS/CBS, com
destaque separado de recolher) **não** foram tocados.
**Prova:** `scripts/teste_etl_segmento_operacao.py` (47 checagens)
compara a saída com um oráculo que é a implementação anterior ao ETL
— normal, vazio, erro isolado por registro, tipos errados, teto de
80, ordem — e prova que o pipeline é chamado e que falha interna
propaga sem sucesso fingido. **Limites:** é um fluxo só, em memória,
sem destino persistente; ligar outro fluxo (OFX/eCAC, outro espelho)
é um por vez, com a mesma prova de equivalência antes de publicar.
Orquestração (agendamento/fila), se um dia precisar, entra por fora
chamando o pipeline.

### Testes

`scripts/teste_eventos_etl.py` — 50 checagens cobrindo entrega,
curinga, uma-vez, cancelamento, isolamento de erro, validação,
pipeline completo, erro por registro, modo estrito, vazio, tipo
errado e falha de conexão na fonte e no destino.
`scripts/teste_etl_segmento_operacao.py` — 47 checagens de
equivalência do fluxo ligado (oráculo = código anterior ao ETL).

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

### Serverless — o que já funciona na prática e o que seria FaaS formal

Verificado no código em 2026-12-29 (o dono afirmou que serverless já
está implementado; o registro honesto é este):

**Já funciona como serverless na prática (sem servidor próprio
gerenciado):**

- **Serviço que dorme e acorda:** o EDRAS é um serviço web no Render
  (`render.yaml`: `type: web`, gunicorn 2 workers × 4 threads) — sem
  máquina própria para administrar. O próprio código prevê a
  instância dormir: o worker de webhooks documenta que, "se a
  instância dormir, as entregas esperam na fila persistida até ela
  acordar" (`routes/routes_conector_ia.py`, `iniciar_worker_webhooks`).
  O plano exato do Render (que define o sono) não está no repo.
- **Processamento sob demanda por evento (webhooks de entrada):**
  WhatsApp (`/api/whatsapp/webhook`) e Mercado Pago
  (`/api/saas/mercadopago/webhook`) só executam quando o evento chega
  — a requisição acorda o serviço e é processada na hora, sem processo
  dedicado esperando.
- **Fila persistida + worker oportunista/periódico:** eventos reais
  (`diagnostico.gerado`, `assinatura.vencendo/vencida`) são
  enfileirados no PostgreSQL com dedup e retry/backoff, entregues por
  thread curta disparada no evento (`_disparar_worker_oportunista`),
  por worker periódico de 30s dentro do processo
  (`iniciar_worker_webhooks`, iniciado no `app.py`) ou sob demanda via
  `POST /api/conector-ia/webhooks/processar`. Se ninguém estiver
  acordado, a fila espera no banco — nada se perde.
- **Banco gerenciado:** PostgreSQL no Supabase, sem servidor de banco
  próprio para operar.

**Marcadores no código:** os pontos acima estão sinalizados com o
comentário `DESTAQUE SERVERLESS (na prática)` onde há prova —
`render.yaml` (serviço que dorme/acorda), `routes/routes_whatsapp.py`
e `routes/routes_saas.py` (webhooks de entrada sob demanda) e
`routes/routes_conector_ia.py` (worker oportunista por evento, worker
periódico/fila persistida e `POST .../webhooks/processar` sob
demanda). Buscar `DESTAQUE SERVERLESS` no repo lista todos.

**O que NÃO existe (FaaS formal ainda não adotado):** nenhuma função
AWS Lambda (ou Azure Functions/Google Cloud Functions), nenhum
framework/configuração serverless no repo, nenhum cron/job agendado
externo e nenhuma cobrança por execução de função. Serverless/FaaS
formal é rodar funções isoladas sob demanda numa plataforma de
funções, que sobe a função a cada evento e cobra por execução.
Caminho futuro, se um dia valer: extrair uma tarefa isolada e sem
estado — `services/eventos.py`/`services/etl.py` foram desenhados
puros para poderem virar o núcleo de uma função assim — com fila
durável na frente (ex.: SQS/EventBridge), avaliando custo e latência
(cold start) contra o serviço atual, que já acorda sob demanda.

### Go (e Node.js) — onde entraria

Go é linguagem compilada, forte em serviços de rede concorrentes;
Node.js é JavaScript no servidor. Nenhum dos dois roda no backend do
EDRAS hoje (JavaScript existe só no frontend). Entrariam, se um dia
precisar, como serviço satélite específico (ex.: um coletor de alta
concorrência) conversando por API/eventos com o núcleo Python — não
como reescrita do EDRAS.
