# EDRAS SaaS — Supabase, SUPERADMIN e Mercado Pago

## Escopo desta versão

- PostgreSQL/Supabase: mantém `DATABASE_URL`; a inicialização cria as tabelas novas e executa migração incremental das colunas de assinatura.
- SUPERADMIN: criação manual e segura pelo script `python -m scripts.create_superadmin`.
- Mercado Pago: endpoint de criação de assinatura recorrente (`POST /preapproval`) e webhook autenticado para atualização de status/pagamentos.

> Não configure credenciais reais no código nem envie `.env` ao GitHub. Configure tudo em Environment do Render.

## 1. Preparar Supabase

1. No Supabase, abra **Project Settings → Database → Connection string**.
2. Copie a URI PostgreSQL adequada ao Render. Prefira conexão direta se o ambiente suportar IPv6; caso contrário use o pooler em modo Session conforme as instruções atuais do Supabase.
3. No Render, configure `DATABASE_URL` com a URI completa, incluindo `sslmode=require` quando fornecido pelo Supabase.
4. Faça backup antes de apontar uma instalação existente para o banco de produção.
5. Faça o primeiro deploy e verifique `https://SEU-SERVICO.onrender.com/health`.

A aplicação chama `db.create_all()` e migrações incrementais no startup. A migração desta versão adiciona `mp_preapproval_id` e `checkout_url` em `saas_assinaturas`.

### SQL equivalente (apenas referência / execução manual se necessário)

```sql
ALTER TABLE saas_assinaturas
  ADD COLUMN IF NOT EXISTS mp_preapproval_id VARCHAR(100);
ALTER TABLE saas_assinaturas
  ADD COLUMN IF NOT EXISTS checkout_url TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS ux_saas_assinaturas_mp_preapproval_id
  ON saas_assinaturas (mp_preapproval_id);
```

## 2. Criar SUPERADMIN

Depois de configurar `DATABASE_URL` e `SECRET_KEY` no ambiente local/de deploy:

```bash
python -m scripts.create_superadmin
```

Informe nome, e-mail e uma senha forte com pelo menos 12 caracteres. Não existe senha padrão. Execute uma única vez por conta mestre. Em Render, use Shell se disponível; caso contrário execute localmente apontando para o mesmo `DATABASE_URL` de produção, com cuidado para não expor a URI.

## 3. Configurar Mercado Pago

1. Acesse https://www.mercadopago.com.br/developers/panel e crie/seleciona a aplicação.
2. Comece com credenciais de teste. Copie o **Access Token de teste**.
3. Configure no Render:
   - `MERCADOPAGO_ACCESS_TOKEN` = Access Token de teste
   - `MERCADOPAGO_WEBHOOK_SECRET` = chave secreta gerada na configuração de Webhooks
   - `MERCADOPAGO_BACK_URL` = URL pública HTTPS de retorno, por exemplo `https://SEU-SERVICO.onrender.com/app`
   - `MERCADOPAGO_NOTIFICATION_URL` = `https://SEU-SERVICO.onrender.com/api/saas/mercadopago/webhook`
4. Configure o webhook de teste para:
   `https://SEU-SERVICO.onrender.com/api/saas/mercadopago/webhook`
5. A criação de assinatura envia `notification_url` ao Mercado Pago. Ative/valide os eventos `subscription_preapproval` e `subscription_authorized_payment`; se sua configuração também emitir `payment`, o endpoint aceita esse tópico. Para assinaturas, a documentação informa que `subscription_authorized_payment` consulta `/authorized_payments/{id}` e `subscription_preapproval` consulta `/preapproval/{id}`.
6. Simule notificações no painel do Mercado Pago e confirme resposta HTTP 200.
7. Só depois da homologação troque para Access Token e chave secreta de produção.

O backend valida a assinatura `x-signature` com HMAC-SHA256 e consulta o recurso diretamente à API do Mercado Pago antes de alterar o estado local. O navegador/URL de retorno não ativa uma assinatura; somente a confirmação consultada no servidor.

## 4. Endpoint de contratação

Com sessão autenticada do administrador da empresa e `X-CSRF-Token` recebido em `/api/saas/me`:

```http
POST /api/saas/billing/checkout
Content-Type: application/json
X-CSRF-Token: <csrf_token>

{"plano":"BUSINESS"}
```

A resposta contém `checkout_url`. Redirecione o cliente para esse endereço. Os códigos aceitos são `START`, `BUSINESS` e `PROFESSIONAL`; `ENTERPRISE` é sob consulta (valor zero nesta tabela de preços).

## 5. Testes antes de produção

- Cadastro de uma empresa e login do administrador.
- Criar checkout de teste para cada plano comercial.
- Completar/recusar/cancelar uma assinatura de teste.
- Confirmar que o webhook atualiza `saas_assinaturas.status` e `saas_pagamentos.status`.
- Reenviar a mesma notificação e confirmar que não duplica o pagamento.
- Testar duas empresas diferentes e confirmar isolamento de dados.
- Confirmar que módulos são liberados somente com assinatura `TRIAL` válida ou `ATIVA`.

## Limitações conhecidas desta entrega

- O fluxo de checkout e webhook está no backend; ainda falta botão/tela de contratação e gestão de plano no portal.
- Não foi possível executar teste de integração Flask neste ambiente porque Flask/Flask-SQLAlchemy não estavam instalados e não houve instalação de dependências. A sintaxe Python foi compilada com sucesso.
- A rotina de expiração automática, retentativas internas, cancelamento pelo portal, reembolso e reconciliação agendada ainda precisam ser desenvolvidas.
- A validação final depende de credenciais de teste do titular da conta Mercado Pago e URL HTTPS publicada no Render.
