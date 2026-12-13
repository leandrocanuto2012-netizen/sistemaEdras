# Verificação em 2 etapas (2FA) — EDRAS 360°

Além da senha, o login pode pedir um segundo código. É opcional por
conta: **quem não ativar entra como hoje**. O administrador da empresa
pode exigir para todos, com prazo (ver "Exigência da empresa").

## Como ativar (na tela)

1. Entre no EDRAS e abra **Segurança (2 etapas)** no topo (ou
   `/seguranca`).
2. Confirme sua senha e toque em **Gerar QR Code**.
3. Leia o QR Code com o aplicativo autenticador do celular (Google
   Authenticator, Microsoft Authenticator ou outro). Sem câmera,
   digite a **chave manual** mostrada na tela.
4. Digite o código de 6 dígitos que o aplicativo mostra, escolha se
   também aceita **código por e-mail** e toque em **Confirmar e
   ativar**.
5. **Guarde os códigos de recuperação** mostrados uma única vez em
   lugar seguro. Cada um vale uma vez só e é com eles que você entra
   se perder o celular.

## Como fica o login

- Senha correta de quem ativou **não cria sessão**: a tela pede o
  código (aplicativo, e-mail ou recuperação) e só depois de conferir
  é que a sessão nasce. O desafio expira em 10 minutos e não acessa
  nenhuma rota autenticada.
- Código errado, expirado ou já usado é recusado. **5 erros seguidos
  bloqueiam a 2ª etapa por 15 minutos.**
- Código do aplicativo: 6 dígitos a cada 30 segundos (janela de ±1
  passo para relógio levemente fora); código já usado não vale de
  novo.
- Código por e-mail: 6 dígitos, 10 minutos, uso único — **só existe
  se o SMTP do ambiente estiver configurado** (`SMTP_HOST`,
  `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM`) e o método
  estiver ligado na conta. Sem SMTP, a opção aparece indisponível
  com o motivo; o sistema nunca finge que enviou.

## Desativar e códigos de recuperação

Em `/seguranca`, **desativar** e **gerar novos códigos de
recuperação** exigem senha + código atual (aplicativo, e-mail ou
recuperação). Gerar novos invalida os antigos. Os códigos são
guardados só como hash; o texto aparece uma vez.

## Exigência da empresa

Na mesma tela, quem é administrador da empresa (ou administrador do
EDRAS) pode **exigir** a verificação em 2 etapas dos
usuários/funcionários, com prazo de 0 a 90 dias e aviso opcional:

- **Antes do prazo:** quem não ativou entra normal e vê um aviso com
  o prazo e o link para ativar.
- **Vencido o prazo:** quem não ativou entra em **sessão restrita** —
  só a tela de Segurança (ativar) e sair. Não fica trancado fora: é
  conduzido a ativar, e ao ativar o acesso completo volta.
- A exigência vale a partir do próximo login de cada usuário;
  sessões já abertas não são cortadas no meio.
- Desligar a exigência volta tudo ao opcional.

## Segurança e ambiente

- O segredo do aplicativo autenticador fica **cifrado no banco**
  (encrypt-then-MAC com HMAC-SHA256, só biblioteca padrão). A chave
  vem de `DOIS_FATORES_CHAVE_CIFRA` quando definida; sem ela, usa a
  `SECRET_KEY` do ambiente (que já existe no Render). **Trocar a
  chave invalida os segredos guardados** — nesse caso o código do
  aplicativo para de conferir, mas os códigos de recuperação (e o
  e-mail, se houver SMTP) continuam valendo para desativar e
  reativar. Se for definir `DOIS_FATORES_CHAVE_CIFRA`, defina antes
  de as pessoas ativarem, e não troque depois.
- O QR Code é gerado no servidor como SVG (texto), sem enviar o
  segredo para nenhum serviço externo e sem binário no repositório.
- Auditoria em `dois_fatores_auditoria` (ativar, desativar, falhas,
  bloqueio, recuperação usada, código de e-mail enviado, exigência
  definida/removida) — sem segredo nem código registrado. A tela
  mostra os últimos eventos da própria conta.
- Tabelas `dois_fatores_*` criadas sozinhas no primeiro uso; o mesmo
  DDL está em `sql/13-dois-fatores.sql`.
- Teste local: `python3 scripts/teste_dois_fatores.py`.
