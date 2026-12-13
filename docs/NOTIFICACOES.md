# Notificações EDRAS 360° — e-mail e celular/WhatsApp

Configuração por usuário (cliente ou administrador) na tela
`/notificacoes`, com APIs em `/api/notificacoes/*` (todas exigem
login; a preferência é sempre a do usuário da sessão).

## O que o usuário escolhe

- **Canais**: e-mail e/ou celular/WhatsApp, ligados e desligados
  separadamente.
- **Destinos**: e-mail e celular brasileiro, validados no servidor
  (celular com DDD, 9 dígitos começando com 9; aceita com ou sem
  DDI 55 e formatado). Canal ligado sem destino válido é recusado.
- **Eventos**:
  - `assinatura_vencendo` — trial/pago termina em até 7 dias;
  - `assinatura_vencida` — terminou e a assinatura não foi renovada;
  - `diagnostico_pronto` — diagnóstico recalculado (no máximo um
    aviso por dia e empresa);
  - `novo_lead` — só administrador (lead do site ou do bot de
    WhatsApp).
- **Opt-in**: ativar qualquer canal exige aceite explícito na tela;
  o aceite fica registrado com quem e quando. **Desligar tudo
  agora** desliga canais e eventos na hora.

Só os eventos escolhidos são enviados. Cada aviso tem chave de
deduplicação única por usuário/canal (ex.: o mesmo vencimento, o
mesmo lead, o diagnóstico do mesmo dia), então o mesmo aviso não
sai duas vezes — sem spam.

## Envio: canais do ambiente, sem fingir envio

| Canal | Configuração no servidor | Sem configuração |
| --- | --- | --- |
| E-mail | `SMTP_HOST`, `SMTP_PORT` (padrão 587; 465 usa SSL), `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` (`SMTP_TLS=0` desliga o STARTTLS) | Tentativa registrada como `NAO_ENVIADO` com o motivo |
| WhatsApp | Mesma Cloud API do bot (`WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`) + template aprovado `WHATSAPP_NOTIFICACAO_TEMPLATE` (parâmetros `{{1}}` = título, `{{2}}` = mensagem; idioma em `WHATSAPP_NOTIFICACAO_TEMPLATE_LANG`, padrão `pt_BR`) | Tentativa registrada como `NAO_ENVIADO` com o motivo (sem credencial ou sem template) |

Aviso proativo de WhatsApp fica fora da janela de 24h, por isso
exige template aprovado na Meta — texto livre não é usado aqui.
Falha de rede/recusa vira registro `FALHOU` com o motivo. A tela
mostra quais canais já estão configurados no servidor e o
histórico de cada tentativa (destino mascarado).

**Teste interno**: os botões de teste registram a tentativa com
destino fictício (`teste@exemplo.invalid` / `5500000000000`) e
status `TESTE_NAO_ENVIADO` — nada é enviado para ninguém, mesmo
com o canal configurado.

## Gatilhos

- **Novo lead**: cadastro simples e completo do site e lead
  qualificado pelo bot de WhatsApp avisam os admins que optaram.
- **Diagnóstico pronto**: recálculo do diagnóstico
  (`POST /api/consultoria/recalcular`) avisa quem é da empresa e
  optou, no máximo uma vez por dia e empresa.
- **Assinatura vencendo/vencida**: conferida em
  `POST /api/notificacoes/verificar-assinatura` (a tela chama ao
  abrir) para a própria empresa, deduplicada pela data de
  vencimento. Não há rotina agendada no servidor: o aviso sai
  quando a verificação roda (abertura da tela ou chamada da API).

Todos os gatilhos são best-effort: falha de notificação nunca
quebra cadastro, diagnóstico ou a tela.

## Persistência e auditoria

Tabelas próprias, criadas sozinhas no primeiro uso (mesmo padrão
das configurações e da recuperação de senha); `sql/12-notificacoes.sql`
tem o mesmo DDL idempotente para rodar manualmente:

- `notificacao_preferencias` — uma linha por usuário (chave do
  usuário, empresa, papel, canais, destinos, eventos, opt-in
  quem/quando);
- `notificacao_registros` — auditoria de cada mudança de
  preferência (ativação/opt-in e desligamento) e de cada tentativa
  de envio/teste, com status, motivo e destino mascarado.

Isolamento: evento de empresa só alcança usuários daquela
empresa; `novo_lead` só alcança papel administrador que optou;
ninguém lê ou altera a preferência de outro usuário.

## Testes

`python3 scripts/teste_notificacoes.py` — funções puras, sem banco
e sem envio real: validação de e-mail/celular, opt-in estrito,
eventos por papel, canais a enviar, canal sem configuração
registrado como não enviado e avaliação de assinatura.
