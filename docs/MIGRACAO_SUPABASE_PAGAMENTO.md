# EDRAS SaaS — Supabase, SUPERADMIN e Pagamento (Banco Inter)

> Este documento substitui `MIGRACAO_SUPABASE_MERCADOPAGO.md` (provedor
> antigo, fora de uso). Provedor vigente: **Banco Inter** — Pix Automático
> e Pix (decisão LEANDRO1, 2026-12-10). O Mercado Pago saiu; o InfinitePay
> não tem API de cobrança recorrente.

## Escopo desta versão

- PostgreSQL/Supabase: mantém `DATABASE_URL`; as tabelas de planos,
  assinaturas e autorizações do Pix Automático vêm das migrações
  `sql/04-plano-assinatura-pix.sql` e `sql/05-renomeia-colunas-psp.sql`.
- SUPERADMIN: criação manual e segura pelo script `python -m scripts.create_superadmin`.
- Pagamento: Pix Automático recorrente (Jornada 2, por QR Code) e Pix
  único da Compra Antecipada, via API do Banco Inter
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
5. `sql/05-renomeia-colunas-psp.sql` — renomeia `mp_preapproval_id` → `psp_recorrencia_id` e `mp_payment_id` → `psp_pagamento_id` (idempotente; o código aceita as colunas antigas até ela rodar).

## 2. Criar SUPERADMIN

Depois de configurar `DATABASE_URL` e `SECRET_KEY` no ambiente local/de deploy:

```bash
python -m scripts.create_superadmin
```

Informe nome, e-mail e uma senha forte com pelo menos 12 caracteres. Não existe senha padrão. Execute uma única vez por conta mestre. Em Render, use Shell se disponível; caso contrário execute localmente apontando para o mesmo `DATABASE_URL` de produção, com cuidado para não expor a URI.

## 3. Configurar o pagamento (Banco Inter)

1. Abra a conta PJ do Inter e, no portal de desenvolvedores do Inter, crie a aplicação e gere o certificado mTLS (validade 1 ano) e as credenciais OAuth2 (client ID / client secret).
2. Anote a chave Pix da conta PJ que vai receber os pagamentos.
3. Configure no Render (Environment):
   - `PAGAMENTO_PROVIDER=inter`
   - `PAGAMENTO_AMBIENTE=producao` (ou `sandbox` para testes)
   - `PAGAMENTO_CLIENT_ID` = client ID do Inter
   - `PAGAMENTO_CLIENT_SECRET` = client secret do Inter
   - `PAGAMENTO_CERT_PEM` = conteúdo do certificado mTLS (PEM)
   - `PAGAMENTO_KEY_PEM` = conteúdo da chave privada do certificado (PEM)
   - `PAGAMENTO_PIX_CHAVE` = chave Pix da conta PJ
   - `PAGAMENTO_CONTA_CORRENTE` e `PAGAMENTO_AGENCIA` (opcional — conta do recebedor na cobrança mensal)
4. Registre os webhooks no portal do Inter (ou via `services.pix_automatico.registrar_webhooks`, com a URL base `https://SEU-SERVICO.onrender.com/api/saas/pagamento/webhook`):
   - `PUT /webhookrec` → `{base}/rec` (mudança de status da recorrência)
   - `PUT /webhookcobr` → `{base}/cobr` (cobrança mensal)
   - `PUT /pix/v2/webhook/{chave}` → `{base}/pix` (Pix recebido — Compra Antecipada)
5. Os webhooks do Inter **não têm assinatura HMAC**: a validação é por consulta à API (`GET /rec/{idRec}`, `GET /cobr/{txid}`, `GET /cob/{txid}`) antes de alterar qualquer estado local. Sem credencial configurada, o webhook não processa nada.

## 4. Fluxo de cobrança

- **Plano mensal (EDRAS 360°)**: 6 meses grátis; depois R$ 9,90/mês. O cliente autoriza o Pix Automático no cadastro (CPF + consentimento). A ativação (`POST /api/saas/pix-automatico/ativar`) cria a recorrência no Inter (`POST /locrec` → `POST /rec`) e devolve o QR Code (`dadosQR.pixCopiaECola`) para o cliente autorizar no app do banco dele. O webhook `/rec` ativa a assinatura quando o status vira `APROVADA`.
- **Compra Antecipada**: R$ 30,00 uma única vez via Pix (`POST /api/saas/antecipado/pagar` ou no cadastro), QR Code + copia-e-cola (`PUT /cob/{txid}` + `GET /loc/{id}/qrcode`). O webhook `/pix` confirma o pagamento (`GET /cob/{txid}` → `CONCLUIDA`) e ativa 12 meses isentos.
- **Cobrança mensal**: com a recorrência `APROVADA`, `services.pix_automatico.criar_cobranca_recorrente` cria a cobrança do ciclo (`PUT /cobr/{txid}`) de 2 a 10 dias antes do vencimento — a ser chamada por um trabalho agendado futuro.
- Sem credencial configurada, o fluxo registra o consentimento e deixa o status `AGUARDANDO_PSP` / `AGUARDANDO_PAGAMENTO` — nunca finge cobrança ao vivo.

## 5. Testes antes de produção

- Cadastro de uma empresa e login do administrador.
- Cadastro no plano mensal: assinatura nasce em TRIAL, `AGUARDANDO_PSP` sem credencial.
- Cadastro na Compra Antecipada: pagamento fica `PENDENTE` sem credencial; com credencial de sandbox, pagar o QR e confirmar que o webhook ativa 12 meses isentos.
- Ativar o Pix Automático: QR gerado; autorizar no sandbox e confirmar que o webhook `/rec` ativa a assinatura.
- Reenviar a mesma notificação e confirmar que não duplica a ativação.
- Testar duas empresas diferentes e confirmar isolamento de dados.
- Confirmar que módulos são liberados somente com assinatura `TRIAL` válida ou `ATIVA`.

## Limitações conhecidas desta entrega

- A cobrança mensal recorrente (`criar_cobranca_recorrente`) existe no serviço, mas ainda não há trabalho agendado que a chame a cada ciclo — a primeira cobrança mensal só ocorre após o trial de 6 meses.
- A validação final depende das credenciais do Inter (conta PJ + certificado mTLS) e da URL HTTPS publicada no Render.
- O webhook do Inter não tem assinatura HMAC; a segurança é a consulta à API com as credenciais do Inter.
