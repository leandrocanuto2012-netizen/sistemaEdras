# Conector para IAs e ferramentas — EDRAS 360°

Integre uma ferramenta de IA (assistente, automação, planilha, BI) ao
EDRAS 360° com uma **chave de API própria da sua empresa**, somente
leitura, revogável a qualquer momento. A ferramenta lê o
**diagnóstico** e o **relatório** da sua empresa — nunca de outra
empresa, nunca senhas, CNPJ ou dados pessoais desnecessários.

## Como gerar (cliente ou admin)

1. Entre no EDRAS 360° e abra **Configurações & BACEN** →
   **7. Conector IA & Ferramentas**.
2. Dê um **nome** ao conector (ex.: "Assistente da contabilidade"),
   escolha os escopos e a validade, e clique em **Gerar chave**.
3. **Copie a chave na hora: ela é mostrada uma única vez.** No banco
   fica só o hash — nem o EDRAS consegue recuperar a chave depois.
   Perdeu, gere outra e revogue a antiga.
4. Cole a chave na ferramenta de IA como header `X-API-Key`
   (ou `Authorization: Bearer <chave>`).

O administrador também pode gerar/revogar conectores de uma empresa
pela API de gestão, informando `empresa_id`.

## Acesso por funcionário/usuário da empresa

Quem tem acesso total: o **administrador** do EDRAS e o
**responsável da empresa** (perfil `ADMIN_CLIENTE`, o usuário criado
no cadastro). Qualquer outro usuário da empresa (ex.: `GESTOR`)
**só acessa se o responsável/admin liberar o usuário dele** — sem
liberação, toda rota de gestão responde **403**
(`sem_liberacao_conector`), checado no servidor a cada chamada (não
é só esconder a tela; `GET /api/conector-ia/meu-acesso` só informa o
próprio estado, sem dado da empresa, para a tela mostrar o aviso).

Na mesma tela, em **Acesso de funcionários ao conector** (visível só
para responsável/admin), cada usuário existente da empresa aparece
com as liberações individuais:

| Liberação | O que permite ao funcionário |
| --- | --- |
| `pode_gerar` | Gerar chaves novas (vinculadas ao usuário/empresa dele) |
| `pode_usar` | As chaves dele funcionarem na ferramenta de IA |
| `pode_ler` | Ver os conectores e a auditoria **dele** |
| `pode_revogar` | Revogar um conector **dele** |
| `pode_revogar_todas` | Revogar todos os conectores **dele** |
| `pode_webhooks` | Cadastrar/listar/revogar/testar os webhooks **dele** |
| `escopos_teto` | Teto de escopos que ele pode gerar/usar (ex.: só `diagnostico:ler`) |

Regras que valem na hora, no servidor:

- Gerar acima do teto = **403** `acima_do_teto`; usar uma chave
  acima do teto **atual** (teto reduzido depois) também = 403, sem
  revogar a chave — restaurar o teto faz a mesma chave voltar.
- Tirar o `pode_usar` corta o uso das chaves dele na hora (403).
- **Revogar a liberação do funcionário corta tudo na hora**: a
  gestão volta a responder 403 e **as chaves e os webhooks ativos
  dele são revogados junto** (regra segura — se ele for liberado de
  novo, gera novos; entregas pendentes dos webhooks dele são
  canceladas). As chaves/webhooks do responsável e dos outros
  usuários não são afetados.
- Funcionário nunca vê nem revoga conector de outro usuário, nunca
  libera ninguém e nunca sai da própria empresa. Só
  responsável/admin liberam, atualizam e revogam usuários.
- Tudo auditado: liberar, atualizar (permissões + teto), revogar o
  usuário (com quantas chaves caíram), gerar/usar/revogar chave e
  negações — quem fez, usuário alvo/dono, quando; a chave nunca é
  registrada.

**Limite honesto do modelo atual:** o EDRAS tem usuários por empresa
(`public.usuarios`, com perfil `GESTOR` previsto), mas ainda **não
tem tela/rota para cadastrar um funcionário novo** — a liberação
vale para os usuários que já existem na empresa. Cadastrar
funcionário é uma etapa separada, ainda não construída.

## Escopos (somente leitura)

| Escopo | O que libera |
| --- | --- |
| `diagnostico:ler` | Score 360°, pilares, nível de confiança e problemas/ações |
| `relatorio:ler` | Tudo do diagnóstico + receita, lucro, e-CAC, Open Finance agregado e histórico |

Não existe escopo de escrita. A empresa lida é **sempre a dona da
chave** — parâmetro `empresa_id` na leitura é ignorado.

## Endpoints de leitura (ferramenta de IA)

Base: `https://sistemaedras.onrender.com`
OpenAPI (público, sem segredo): `GET /api/conector-ia/openapi.json`

```bash
# Testar a chave
curl -H "X-API-Key: edras_live_..." \
  https://sistemaedras.onrender.com/api/conector-ia/v1/quem-sou

# Diagnóstico (escopo diagnostico:ler), período opcional
curl -H "X-API-Key: edras_live_..." \
  "https://sistemaedras.onrender.com/api/conector-ia/v1/diagnostico?data_inicio=2026-09-01&data_fim=2026-12-31"

# Relatório completo (escopo relatorio:ler)
curl -H "X-API-Key: edras_live_..." \
  https://sistemaedras.onrender.com/api/conector-ia/v1/relatorio
```

Respostas:

- `200` — JSON com `empresa.nome/setor`, `periodo`, `score_geral`,
  `scores_pilares`, `nivel_confianca`, `problemas[]` (e, no
  relatório, indicadores). Atenção ao campo **`dados_demonstracao`**:
  se for `true`, a empresa ainda não tem dados reais conectados e os
  valores são de demonstração — a IA não deve tratá-los como reais.
- `401` — sem chave, chave inválida, **revogada** ou expirada.
- `403` — chave válida, mas sem o escopo daquele endpoint.
- `429` — limite de chamadas por minuto por chave (300).

## Revogar conectores (efeito imediato)

Na mesma tela (**Configurações → 7. Conector IA & Ferramentas**) cada
conector aparece listado com **nome, escopos, criado em, último uso e
estado** (ativa/revogada/expirada):

- **Revogar** (ao lado do conector) — corta só aquela chave; as
  outras seguem funcionando.
- **Revogar todos** — corta todas as chaves ativas da empresa de uma
  vez (ex.: vazamento ou troca de ferramenta).

A revogação vale **na hora**: a próxima chamada com a chave revogada
já recebe `401`. Quem revogou, quando e qual conector (ou todos)
fica registrado na **auditoria**, visível na própria tela e em
`GET /api/conector-ia/auditoria`.

## Gestão pela API (sessão logada, nunca a chave de API)

| Método e rota | O que faz |
| --- | --- |
| `POST /api/conector-ia/chaves` | Gera conector `{nome, escopos[], expira_dias?}` → `201` com a chave (uma vez) |
| `GET /api/conector-ia/chaves` | Lista os conectores da empresa (sem chave/hash) |
| `POST /api/conector-ia/chaves/<id>/revogar` | Revoga um conector |
| `POST /api/conector-ia/chaves/revogar-todas` | Revoga todos os ativos (funcionário: todos os dele) |
| `GET /api/conector-ia/auditoria` | Últimos 100 eventos (uso + gestão + liberações) |
| `GET /api/conector-ia/meu-acesso` | O que o próprio usuário pode fazer (sem dado da empresa) |
| `GET /api/conector-ia/usuarios` | Usuários da empresa + liberação de cada um (só responsável/admin) |
| `POST /api/conector-ia/usuarios/<id>/liberacao` | Libera/atualiza funcionário `{pode_gerar, pode_usar, pode_ler, pode_revogar, pode_revogar_todas, pode_webhooks, escopos_teto[]}` |
| `POST /api/conector-ia/usuarios/<id>/liberacao/revogar` | Revoga o funcionário e as chaves/webhooks ativos dele, na hora |
| `POST /api/conector-ia/webhooks` | Cadastra webhook `{nome, url, eventos[]}` → `201` com o segredo (uma vez) |
| `GET /api/conector-ia/webhooks` | Lista webhooks (nome, URL mascarada, eventos, criado, último envio, estado) |
| `POST /api/conector-ia/webhooks/<id>/revogar` | Revoga um webhook e cancela entregas pendentes |
| `POST /api/conector-ia/webhooks/revogar-todos` | Revoga todos (funcionário: todos os dele) e cancela pendentes |
| `POST /api/conector-ia/webhooks/<id>/teste` | Enfileira evento `webhook.teste` |
| `GET /api/conector-ia/webhooks/<id>/entregas` | Últimas 50 entregas e o estado de cada uma |
| `POST /api/conector-ia/webhooks/processar` | Varre assinatura + entrega a fila da empresa (só responsável/admin) |

Limites: até **10 conectores ativos** por empresa; validade de
**1 a 730 dias** (padrão 365). Cliente só gerencia a própria empresa;
admin pode indicar `empresa_id` para atender um cliente. Funcionário
sem liberação = 403 em toda a gestão; liberado só age dentro das
permissões e do teto dele.

## Segurança e LGPD

- Chave com entropia alta, guardada só como **hash SHA-256** + prefixo
  curto de identificação; mostrada uma única vez.
- Somente leitura, só da empresa dona da chave; resposta sem CNPJ,
  e-mail, senhas nem dados pessoais desnecessários.
- **Auditoria** de uso, de gestão e de liberações por funcionário
  (quando, conector, endpoint/escopo, resultado, quem
  criou/revogou/liberou e qual usuário) — a chave nunca é
  registrada. Tentativas com chave inexistente vão só para o log
  do servidor.
- Chave vinculada ao usuário e à empresa; o dono é revalidado a
  cada chamada da ferramenta (liberação ativa, `pode_usar`, teto
  atual). Revogar o usuário revoga as chaves dele junto.
- Nenhuma chave global: segredos de ambiente do sistema não são
  usados nem expostos pelo conector.
- Tabelas `public.conector_ia_chaves`, `public.conector_ia_auditoria`,
  `public.conector_ia_liberacoes`, `public.conector_ia_webhooks` e
  `public.conector_ia_webhook_entregas` criadas sozinhas na primeira
  utilização (DDL em `sql/11-conector-ia.sql`).

## Webhooks de saída (ativos)

O responsável/admin (ou funcionário com `pode_webhooks`) cadastra uma
URL HTTPS na mesma tela (**Webhooks de saída**) ou via
`POST /api/conector-ia/webhooks` `{nome, url, eventos[]}`. O
**segredo é mostrado uma única vez**; no banco fica só o hash
SHA-256 e um prefixo de identificação. Limite: 10 webhooks ativos
por empresa. A lista mostra nome, **URL mascarada** (só o host —
caminho/query podem conter token e não são expostos), eventos,
criado em, último envio e estado.

### Eventos (só os com gancho real)

| Evento | Quando dispara |
| --- | --- |
| `diagnostico.gerado` | Diagnóstico 360° recalculado (`POST /api/consultoria/recalcular`) |
| `assinatura.vencendo` | Assinatura da empresa vence em até 7 dias (varredura periódica) |
| `assinatura.vencida` | Assinatura venceu há até 30 dias (varredura periódica, uma vez por vencimento) |
| `webhook.teste` | Só pelo botão/rota de teste, para conferir o receptor |

Autorização/revogação da ponte LcA-ERP **não** é evento: ela acontece
no LcA-ERP e o EDRAS só consulta o estado sob demanda — sem gancho
de transição confiável, o evento seria inventado ou atrasado.

Payload mínimo (sem dado pessoal, sem valor financeiro — busque o
detalhe pela leitura com a chave do conector):

```json
{"id": "<id da entrega>", "tipo": "diagnostico.gerado",
 "empresa_id": "<id>", "ocorrido_em": "2026-12-13T15:00:00+00:00",
 "dados": {"periodo_inicio": "2026-09-01", "periodo_fim": "2026-12-13",
           "dados_demonstracao": false}}
```

Headers: `X-EDRAS-Evento`, `X-EDRAS-Entrega` (id estável entre
retentativas — deduplique por ele), `X-EDRAS-Timestamp` e
`X-EDRAS-Assinatura: t=<timestamp>,v1=<hex>`.

### Como verificar a assinatura (receptor)

A chave de assinatura é o **SHA-256 do segredo** (é o que fica
guardado no servidor, como hash — o segredo em si nunca é
armazenado). `v1` é o HMAC-SHA256 dessa chave sobre
`"<timestamp>.<corpo cru>"`:

```python
import hashlib, hmac, time

def assinatura_valida(segredo, corpo_cru: bytes, header: str) -> bool:
    partes = dict(p.split("=", 1) for p in header.split(","))
    timestamp = int(partes["t"])
    if abs(time.time() - timestamp) > 300:  # anti-replay: 5 min
        return False
    chave = hashlib.sha256(segredo.encode()).digest()
    esperado = hmac.new(chave, f"{timestamp}.".encode() + corpo_cru,
                        hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, partes["v1"])
```

Limite honesto desse desenho: se o hash vazar do banco, dá para
forjar a assinatura **daquele webhook** (não revela o segredo nem
dá acesso à API). Revogar o webhook e cadastrar outro resolve.

### Entrega, fila e revogação

- Fila **persistida** (`conector_ia_webhook_entregas`): o evento
  enfileira e a entrega roda em segundo plano, sem travar a
  operação principal. Estados por entrega: `pendente`, `enviando`,
  `entregue`, `aguardando_retry`, `falhou`, `cancelada` — visíveis
  em `GET /api/conector-ia/webhooks/<id>/entregas`.
- Responda **2xx** para confirmar. `5xx`/`408`/`429`/timeout/rede
  retentam com backoff (1 min, 5 min, 30 min, 2 h; teto de 5
  tentativas). `3xx` (redirect **não** é seguido) e demais `4xx`
  são falha definitiva.
- Um worker periódico (30 s) varre assinaturas vencendo/vencidas e
  drena a fila; `POST /api/conector-ia/webhooks/processar`
  (responsável/admin) força na hora. Se a instância estiver
  dormindo, as entregas esperam na fila até ela acordar.
- **Revogar** um webhook ou **todos** vale na hora: entregas
  pendentes são **canceladas e não disparam** (uma entrega já em
  voo no exato momento da revogação pode concluir — ela fica
  registrada na auditoria/entregas).
- Auditoria completa de criar/enfileirar/entregar (cada tentativa)/
  revogar/testar — sem segredo e sem URL completa.

### Proteção anti-SSRF da URL

Só **HTTPS público na porta 443**, sem credenciais nem fragmento na
URL. `localhost`, domínios `.local`/`.internal`, IP privado,
reservado, link-local (incl. metadata `169.254.169.254`) e host que
resolve para qualquer IP não-global são recusados no cadastro **e
de novo na entrega**. A conexão é feita no **IP já validado**
(pinada, anti DNS-rebinding), com SNI e verificação de certificado
pelo hostname original; redirect não é seguido; timeout de 5 s e
resposta lida só até 8 KB (interessa o status).
