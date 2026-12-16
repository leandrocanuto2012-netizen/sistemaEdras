# Política de Segurança — EDRAS 360

O EDRAS 360 faz parte do ecossistema LcAdvisory: defesa de crédito e
avaliação de clientes, validado junto ao projeto piloto Assados Nobre.
Proteger dados de empresas e clientes é parte central do produto.

## Versões suportadas

| Versão | Suporte de segurança |
| ------ | -------------------- |
| 1.0.x (produção atual) | Sim |
| Anteriores | Não |

Correções de segurança são aplicadas na versão em produção. Não há suporte
para cópias antigas ou instalações fora do ambiente oficial.

## Como reportar uma vulnerabilidade

Não abra issue pública com detalhes de vulnerabilidade.

Use o reporte privado de segurança do GitHub deste repositório
(aba **Security** → **Report a vulnerability**), quando disponível, ou
contate o mantenedor pelos canais oficiais do LcAdvisory informando:

- o que foi encontrado e onde (tela, rota ou fluxo);
- como reproduzir, sem acessar dados de terceiros;
- impacto percebido e, se houver, sugestão de correção.

Pedimos que o reporte seja feito de boa-fé, sem exfiltrar dados de outras
empresas ou clientes, sem interromper o serviço e sem divulgar
publicamente antes da correção. Confirmamos o recebimento, investigamos e
informamos o andamento pelo mesmo canal.

## Práticas de segurança do produto

Em alto nível, o EDRAS 360 adota:

- **Senhas com hash forte**: senhas são guardadas somente como hash
  (scrypt, padrão do Werkzeug/Flask) e nunca em texto puro.
- **Login sem revelar o campo errado**: usuário inexistente, conta inativa
  e senha incorreta retornam o mesmo erro genérico.
- **Sessão protegida**: cookie `httpOnly` com `SameSite` e `Secure` em
  produção, além de token de acesso opaco e revogável no logout.
- **Papéis conferidos no servidor**: áreas de administrador e de cliente
  são separadas pelo papel registrado no banco, não pela tela.
- **Isolamento por empresa**: consultas do cliente são filtradas pela
  empresa da sessão.
- **Verificação em duas etapas (2FA)** por aplicativo autenticador (TOTP),
  com códigos de recuperação de uso único guardados como hash, bloqueio
  após erros repetidos e opção de a empresa exigir 2FA da equipe.
- **Confirmação de senha do administrador** em ações sensíveis, conferida
  no servidor.
- **Recuperação de senha mediada**: senha temporária de uso único com
  troca obrigatória no primeiro acesso.
- **CORS restrito** a origens explicitamente liberadas.
- **Webhooks de pagamento com assinatura** HMAC-SHA256 verificada antes de
  qualquer processamento, e status confirmado na origem.
- **Ponte com o LcA-ERP autenticada e com autorização da empresa**:
  dados só são exibidos com opt-in ativo e revogável, sem gravar cópia no
  EDRAS.
- **Chaves de integração por empresa** guardadas como hash, com escopos
  somente leitura, expiração, revogação e limite de chamadas.
- **Consultas parametrizadas** ao banco e validação estrita de entrada,
  recusando dado inválido sem gravar.
- **LGPD**: aceite de termo e contrato de adesão eletrônico com registro
  de quem aceitou, quando e qual versão, e hash de integridade do aceite.
- **Auditoria** de eventos de 2FA, integrações e ações administrativas
  relevantes.
- **Segredos só por ambiente** e **HTTPS** no ambiente oficial de
  hospedagem. A chave de sessão (`SECRET_KEY`) não tem valor padrão no
  código: sem ela configurada no ambiente, o sistema não sobe.
- **Papel padrão mínimo**: usuário sem papel registrado entra como
  cliente, nunca como administrador.
- **Limite de tentativas no login por senha** por IP e por conta, com
  bloqueio temporário após falhas repetidas.
- **Consulta de parceiro autenticada**: a posição do cliente pelo
  número da conta exige chave de integração válida e cada consulta é
  registrada em auditoria.
- **Cabeçalhos de segurança** (CSP, HSTS em HTTPS, anti-frame,
  `nosniff`, política de referrer e de permissões) e **erros internos
  sem detalhe** ao usuário — o detalhe fica só no log do servidor.

## Fora do escopo

- Engenharia social contra usuários ou administradores.
- Ataques de negação de serviço volumétricos contra a hospedagem.
- Relatos sem impacto de segurança demonstrável (ex.: ausência de um
  cabeçalho isolado, sem exploração possível).

Agradecemos reportes responsáveis — eles ajudam a proteger empresas,
comerciantes e clientes atendidos pelo EDRAS 360.
