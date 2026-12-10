# EDRAS SaaS — Supabase, SUPERADMIN e Pagamento (Mercado Pago)

> Provedor vigente: **Mercado Pago** — assinatura recorrente
> (preapproval) e Pix (decisão LEANDRO1, 2026-12-10 15:40: o Inter não
> aceita a conta MEI dele e a conta PJ dele é no Mercado Pago). Antes
> disso o provedor chegou a ser o Banco Inter (commit e2348d8a); o
> InfinitePay não tem API de cobrança recorrente.

## Escopo desta versão

- PostgreSQL/Supabase: mantém `DATABASE_URL`; as tabelas de planos,
  assinaturas e autorizações do Pix Automático vêm das migrações
  `sql/04-plano-assinatura-pix.sql` e `sql/05-renomeia-colunas-psp.sql`
  (já rodada pelo usuário em 2026-12-10).
- SUPERADMIN: criação manual e segura pelo script `python -m scripts.create_superadmin`.
- Pagamento: assinatura recorrente (preapproval, Pix Automático) e Pix
  único da Compra Antecipada, via API do Mercado Pago
  (`services/pix_automatico.py`, `routes/routes_saas.py`).

> Não configure credenciais reais no código nem envie `.env` ao GitHub. Configure tudo em Environment do Render. As variáveis de pagamento têm nomes genéricos (`PAGAMENTO_*`) — o provedor entra só como valor de `PAGAMENTO_PROVIDER`.

## 1. Preparar Supabase

1. No Supabase, abra **Project Settings → Database → Connection string**.
2. Copie a URI PostgreSQL adequada ao Render. Prefira conexão direta se o ambiente suportar IPv6; caso contrário use o pooler em modo Session conforme as instruções atuais do Supabase.
3. No Render, configure `DATABASE_URL` com a URI completa, incluindo `sslmode=require` quando fornecido pelo Supabase.
4. Faça backup antes de apontar uma instalação existente para o banco de produção.
5. Faça o primeiro deploy e verifique `https://SEU-SERVICO.onrender.com/health`.

### Migrações (rodar no SQL Editor do Supabase, nesta ordem)

1. `sql/01-cadastro-sucessao-fiscal.sql`
2. `sql/02-lead-completo.sql`
3. `sql/03-corrige-colunas-500.sql`
4. `sql/04-plano-assinatura-pix.sql` — tabelas `planos`, `assinaturas`, `pix_automatico_autorizacoes`.
5. `sql/05-renomeia-colunas-psp.sql` — renomeia `mp_preapproval_id` → `psp_recorrencia_id` e `mp_payment_id` → `psp_pagamento_id` (idempotente; **já rodada em 2026-12-10** — nenhuma migração nova nesta reversão).

## 2. Criar SUPERADMIN

Depois de configurar `DATABASE_URL` e `SECRET_KEY` no ambiente local/de deploy:

```bash
python -m scripts.create_superadmin
```

Informe nome, e-mail e uma senha forte com pelo menos 12 caracteres. Não existe senha padrão. Execute uma única vez por conta mestre. Em Render, use Shell se disponível; caso contrário execute localmente apontando para o mesmo `DATABASE_URL` de produção, com cuidado para não expor a URI.

## 3. Configurar o pagamento (Mercado Pago)

1. No painel de desenvolvedores do Mercado Pago (conta PJ), crie/selecione a aplicação e copie o **Access Token** (credenciais de produção).
2. No mesmo painel, em **Webhooks**, registre a URL `https://SEU-SERVICO.onrender.com/api/saas/mercadopago/webhook` e copie o **segredo de assinatura** do webhook.
3. Configure no Render (Environment):
   - `PAGAMENTO_PROVIDER=mercadopago`
   - `PAGAMENTO_ACCESS_TOKEN` = Access Token de produção do Mercado Pago
   - `PAGAMENTO_WEBHOOK_SECRET` = segredo de assinatura do webhook
4. O webhook é verificado por assinatura HMAC-SHA256 (`x-signature: ts=<ts>,v1=<hmac>` + `x-request-id`; manifesto `id=<data.id>;request-id=<x-request-id>;ts=<ts>`). Sem o segredo configurado, o webhook retorna 503 e **nada** é processado — aceitar notificação sem verificar seria ativar assinatura com um POST forjado.

## 4. Fluxo de cobrança

- **Plano mensal (EDRAS 360°)**: 6 meses grátis; depois R$ 9,90/mês. O cliente autoriza o Pix Automático no cadastro (CPF + consentimento). A ativação (`POST /api/saas/pix-automatico/ativar`) cria a preapproval no Mercado Pago (`POST /preapproval`) e devolve o `init_point` para o cliente concluir a autorização (escolhendo o Pix) na página do Mercado Pago. O webhook (`type=preapproval`) ativa a assinatura quando o status vira `approved`/`authorized`.
- **Compra Antecipada**: R$ 30,00 uma única vez via Pix (`POST /api/saas/antecipado/pagar` ou no cadastro), QR Code + copia-e-cola (`POST /v1/payments` com `payment_method_id=pix`). O webhook (`type=payment`) resolve o pagamento (`GET /v1/payments/{id}` → `approved`) e ativa 12 meses isentos.
- **Cobrança mensal**: feita pelo próprio Mercado Pago — a preapproval cobra R$ 9,90 todo mês sozinha a partir do fim do trial. Não há trabalho agendado mensal no EDRAS.
- Sem credencial configurada, o fluxo registra o consentimento e deixa o status `AGUARDANDO_PSP` / `AGUARDANDO_PAGAMENTO` — nunca finge cobrança ao vivo.

## 5. Testes antes de produção

- Cadastro de uma empresa e login do administrador.
- Cadastro no plano mensal: assinatura nasce em TRIAL, `AGUARDANDO_PSP` sem credencial.
- Cadastro na Compra Antecipada: pagamento fica `PENDENTE` sem credencial; com credencial, pagar o QR e confirmar que o webhook ativa 12 meses isentos.
- Ativar o Pix Automático: `init_point` gerado; concluir a autorização no Mercado Pago e confirmar que o webhook ativa a assinatura.
- Reenviar a mesma notificação e confirmar que não duplica a ativação.
- Testar duas empresas diferentes e confirmar isolamento de dados.
- Confirmar que módulos são liberados somente com assinatura `TRIAL` válida ou `ATIVA`.

## Limitações conhecidas desta entrega

- A validação final depende das credenciais do Mercado Pago (Access Token + segredo do webhook, conta PJ) e da URL HTTPS publicada no Render.
- Se o problema antigo do usuário com o Mercado Pago voltar a bloquear (conta, credencial ou webhook recusado), isso precisa ser resolvido no painel/conta do Mercado Pago — o código não contorna bloqueio do provedor.
