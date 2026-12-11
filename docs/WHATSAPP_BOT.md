# Bot de WhatsApp Business — EDRAS 360°

Bot do número Business da LcAdvisory que atende no WhatsApp, responde
dúvidas sobre os planos (com o link do portal) e qualifica o lead para
o Leandro ligar. Roteiro definido pelo Leandro:

> saudação → "qual é a sua necessidade agora?" → "qual o melhor
> horário para o Leandro ligar?" → nome e empresa para registrar.

O lead é salvo na mesma tabela dos leads do site (`leads_site`,
origem `WHATSAPP`, status `NOVO`) e aparece no admin. Ao concluir (ou
num handoff para humano), o bot avisa o Leandro no celular dele com
uma mensagem de **template** da Meta.

## Como funciona (código)

- `routes/routes_whatsapp.py` — webhook `GET/POST /api/whatsapp/webhook`,
  roteiro por estado (tabela `whatsapp_conversas`), envio pela Graph API.
- `models/models.py` — modelo `WhatsAppConversa`.
- `sql/09-whatsapp-conversas.sql` — migração (a tabela também se cria
  sozinha no primeiro webhook, sem migração manual).
- Sem credencial configurada, nada é enviado e o webhook responde erro
  claro. Sem `WHATSAPP_APP_SECRET`, o POST não processa nada (503).
- Texto livre só dentro da janela de 24h da Meta; o aviso ao admin usa
  template (vale fora da janela). Sem resposta por 30 min o roteiro
  recomeça com a saudação. "Falar com o Leandro" (ou 2 mensagens sem
  entender) passa para humano.

## Variáveis de ambiente (Render → serviço sistema-edras-360 → Environment)

| Variável | Valor / onde pegar |
|---|---|
| `WHATSAPP_VERIFY_TOKEN` | Token inventado por você (ex.: uma frase secreta) — o mesmo que você cola no painel da Meta ao configurar o webhook. |
| `WHATSAPP_APP_SECRET` | App secret do app da Meta (App Dashboard → Settings → Basic). |
| `WHATSAPP_ACCESS_TOKEN` | Token **permanente** (system user — ver checklist). Nunca use o temporário em produção: ele expira em horas. |
| `WHATSAPP_PHONE_NUMBER_ID` | ID do número remetente (bot), na página API Setup do app. |
| `WHATSAPP_API_VERSION` | Versão da Graph API. Padrão do código: `v27.0` (atual, verificada em 11/12/2026). **Não usar v21.0: a Meta a remove em 21/01/2027.** |
| `WHATSAPP_ADMIN_PHONE` | Número do admin que recebe o aviso: `5541996944260` (o antigo (41) 99694-4260). O bot roda no 98486-5913 e avisa o 99694-4260 — nunca o próprio número. |
| `WHATSAPP_ADMIN_TEMPLATE` | Nome do template aprovado para o aviso (ver abaixo). Sem ele, o aviso não é enviado. |
| `WHATSAPP_ADMIN_TEMPLATE_LANG` | Idioma do template (padrão `pt_BR`). |

## Template do aviso ao admin (criar no WhatsApp Manager)

- **Categoria:** Utility (utilidade).
- **Idioma:** Português (Brasil) — `pt_BR`.
- **Nome sugerido:** `edras_novo_lead` (o nome que você criar vai em `WHATSAPP_ADMIN_TEMPLATE`).
- **Corpo sugerido (3 variáveis posicionais, nesta ordem):**
  > Novo lead do EDRAS 360° no WhatsApp! Nome: {{1}}. Necessidade: {{2}}. Melhor horário para ligar: {{3}}.
- O bot envia os parâmetros nesta ordem: nome, necessidade, horário.
  Se o template tiver outra quantidade/ordem de variáveis, o envio é
  recusado pela Meta — ajuste o template, não o código.

## Checklist do lado da Meta (só o Leandro faz, na conta dele)

1. **Criar o app:** Meta for Developers → My Apps → Create App → caso
   de uso **"Connect with customers through WhatsApp"** → escolher (ou
   criar) o business portfolio → Create app. *(Verificado na documentação
   da Meta — passo confirmado.)*
2. **Conectar o número:** na página do app (WhatsApp → API Setup),
   conectar a conta WhatsApp Business e registrar o número **(41)
   98486-5913** em Production setup. Para testar antes, a Meta dá um
   número de teste grátis. *(Verificado — passo confirmado.)*
3. **Token permanente:** o token temporário da página API Setup expira
   em horas. Para produção, criar um **system user** nas configurações
   do negócio e gerar o token dele com as permissões
   `business_management`, `whatsapp_business_messaging` e
   `whatsapp_business_management`. *(Verificado — passo confirmado.)*
4. **Webhook:** em WhatsApp → Configuration, colar a URL
   `https://sistemaedras.onrender.com/api/whatsapp/webhook` e o mesmo
   `WHATSAPP_VERIFY_TOKEN` configurado no Render; assinar o campo
   `messages`. A Meta só aceita URL HTTPS com certificado válido.
   *(Verificado — passo confirmado.)*
5. **Template do aviso:** criar e aguardar aprovação do template
   `edras_novo_lead` (ou o nome que escolher) no WhatsApp Manager,
   categoria Utility, idioma pt_BR, corpo com as 3 variáveis acima.
   Sem aprovação, o aviso ao admin não é enviado. *(Verificado — passo
   confirmado; o tempo de aprovação varia — **a confirmar** na prática.)*
6. **Verificação do negócio:** a Meta pode exigir a verificação da
   empresa (Business Verification) para o número de produção.
   *(Passo documentado pela Meta — **a confirmar** se será exigido
   neste caso.)*
7. **Conferir as variáveis no Render** (tabela acima) e reiniciar o
   serviço. Depois, mandar um "Oi" para o 98486-5913 e acompanhar o
   roteiro até o lead aparecer no admin.

## O que o bot NÃO faz

- Não envia mensagem para nenhum número que não tenha falado com ele
  (exceto o aviso ao admin, por template).
- Não cobra, não agenda, não acessa o painel do cliente.
- Não há envio em massa aqui: o segundo bot de prospecção (disparo em
  massa) é outro projeto — a Meta exige template aprovado e opt-in dos
  destinatários, e disparo para lista fria derruba o número.
