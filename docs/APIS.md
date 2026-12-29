# APIs do EDRAS 360° — catálogo das rotas reais (2026-12-29)

Catálogo gerado a partir dos decoradores `@*.route` existentes em `app.py` e `routes/*.py` na `main` de 2026-12-29: **136 caminhos, 151 registros de rota** (um mesmo caminho pode ter registros por método). Nenhuma rota foi inventada; se não está no código, não está aqui. Método `OPTIONS` (CORS/preflight) foi omitido da tabela por legibilidade.

## Regras gerais de acesso

- **Públicas:** site (`/`, `/site`), `/entrar`, `/health`, `/api/public/*`, `/api/saas/planos`, OpenAPI do conector (`GET /api/conector-ia/openapi.json`, sem segredo) e verificação de relatório por número/protocolo. Envio público vira **lead**, nunca cliente direto.
- **Logadas:** as demais APIs exigem sessão/token válidos; sem login, a resposta é de não autorizado (401) ou equivalente — conferir ao vivo antes de integrar.
- **LGPD inegociável:** `POST /api/lgpd/aceite` e `POST /api/lgpd/ofertas` só a **própria empresa** registra/revoga; ADM/master só lê status/protocolo e o servidor recusa registro pelo ADM (403).
- **Ponte ERP→EDRAS:** `/api/ponte-erp/*` só com autorização da empresa (opt-in/LGPD) e segredo da ponte; resumo espelhado é exibido e descartado, sem cópia gravada.
- **Conector de IA:** leitura com chave `X-API-Key` da própria empresa (`/api/conector-ia/v1/*`); gestão de chaves/webhooks com sessão e liberação por funcionário; webhooks de saída assinados (HMAC-SHA256).
- **Webhooks de entrada:** WhatsApp (`/api/whatsapp/webhook`, 503 enquanto a Meta não estiver configurada) e Mercado Pago (`/api/saas/mercadopago/webhook`).
- O EDRAS **não emite nota fiscal**; não há rota fiscal de emissão.


## App principal (`app.py`) — site, login, saúde

Fonte: `app.py`

| Método(s) | Caminho |
| --- | --- |
| GET | `/` |
| POST | `/api/login` |
| POST | `/api/logout` |
| POST | `/api/termo-adesao/aceite` |
| GET | `/contrato-adesao` |
| GET | `/entrar` |
| GET | `/health` |
| GET | `/manifest.webmanifest` |
| GET | `/offline.html` |
| GET | `/portal` |
| GET | `/pwa/icon-<tamanho>.png` |
| GET | `/site` |
| GET | `/sw.js` |
| GET | `/termo-adesao` |

## Administrador Geral / Ecossistema

Fonte: `routes/routes_admin_geral.py`

| Método(s) | Caminho |
| --- | --- |
| GET | `/api/admin/ecossistema` |
| POST | `/api/admin/limpeza-edras/executar` |
| GET | `/api/admin/limpeza-edras/inventario` |

## APIE — perfil do investidor empresário

Fonte: `routes/routes_apie.py`

| Método(s) | Caminho |
| --- | --- |
| GET | `/api/apie/perfil` |
| POST | `/api/apie/perfil` |
| POST | `/api/apie/ponte-erp` |

## Conector para IAs e ferramentas (+ OpenAPI e webhooks)

Fonte: `routes/routes_conector_ia.py`

| Método(s) | Caminho |
| --- | --- |
| GET | `/api/conector-ia/auditoria` |
| GET, POST | `/api/conector-ia/chaves` |
| POST, DELETE | `/api/conector-ia/chaves/<chave_id>/revogar` |
| POST | `/api/conector-ia/chaves/revogar-todas` |
| GET | `/api/conector-ia/meu-acesso` |
| GET | `/api/conector-ia/openapi.json` |
| GET | `/api/conector-ia/usuarios` |
| POST, PUT | `/api/conector-ia/usuarios/<usuario_id>/liberacao` |
| POST, DELETE | `/api/conector-ia/usuarios/<usuario_id>/liberacao/revogar` |
| GET | `/api/conector-ia/v1/diagnostico` |
| GET | `/api/conector-ia/v1/quem-sou` |
| GET | `/api/conector-ia/v1/relatorio` |
| GET, POST | `/api/conector-ia/webhooks` |
| GET | `/api/conector-ia/webhooks/<webhook_id>/entregas` |
| POST, DELETE | `/api/conector-ia/webhooks/<webhook_id>/revogar` |
| POST | `/api/conector-ia/webhooks/<webhook_id>/teste` |
| POST | `/api/conector-ia/webhooks/processar` |
| POST | `/api/conector-ia/webhooks/revogar-todos` |

## Confiabilidade / relatório 360°

Fonte: `routes/routes_confiabilidade.py`

| Método(s) | Caminho |
| --- | --- |
| POST | `/api/admin/confiabilidade/elevacoes/<int:elevacao_id>/decisao` |
| GET | `/api/admin/confiabilidade/fila` |
| GET | `/api/comunicado/primeiro-acesso` |
| POST | `/api/comunicado/primeiro-acesso/fechar` |
| POST | `/api/confiabilidade/elevacao` |
| GET | `/api/confiabilidade/exemplos` |
| GET | `/api/confiabilidade/relatorio` |
| GET | `/api/confiabilidade/status` |
| GET | `/api/verificar-relatorio/<numero>` |
| GET | `/verificar-relatorio/<numero>` |

## Configurações LcAdvisory

Fonte: `routes/routes_configuracoes.py`

| Método(s) | Caminho |
| --- | --- |
| GET | `/api/admin/configuracoes` |
| POST | `/api/admin/configuracoes` |
| GET | `/api/public/configuracoes` |

## Consultoria 360° e integrações (eCAC, Open Finance/OFX, parceiro)

Fonte: `routes/routes_consultoria.py`

| Método(s) | Caminho |
| --- | --- |
| GET | `/api/admin/carteira-360` |
| GET | `/api/admin/empresa-360/<empresa_id>` |
| GET | `/api/admin/pessoa-fisica-360/<int:cliente_id>` |
| POST | `/api/consultoria/recalcular` |
| GET | `/api/consultoria/resumo-360` |
| POST | `/api/integracoes/ecac` |
| POST | `/api/integracoes/ecac/upload` |
| POST | `/api/integracoes/open-finance/ofx` |
| GET | `/api/parceiro/cliente/<numero>` |

## Segurança / verificação em 2 etapas

Fonte: `routes/routes_dois_fatores.py`

| Método(s) | Caminho |
| --- | --- |
| POST | `/api/seguranca/ativar` |
| POST | `/api/seguranca/desafio/email` |
| POST | `/api/seguranca/desafio/verificar` |
| POST | `/api/seguranca/desativar` |
| POST | `/api/seguranca/email-codigo` |
| POST | `/api/seguranca/email-metodo` |
| POST | `/api/seguranca/exigencia` |
| POST | `/api/seguranca/iniciar` |
| POST | `/api/seguranca/recuperacao/regenerar` |
| GET | `/api/seguranca/status` |
| GET | `/seguranca` |

## LGPD — aceite da empresa

Fonte: `routes/routes_lgpd.py`

| Método(s) | Caminho |
| --- | --- |
| GET | `/api/lgpd/aceite` |
| POST | `/api/lgpd/aceite` |

## Notificações

Fonte: `routes/routes_notificacoes.py`

| Método(s) | Caminho |
| --- | --- |
| POST | `/api/notificacoes/desligar` |
| GET | `/api/notificacoes/historico` |
| GET | `/api/notificacoes/preferencias` |
| POST | `/api/notificacoes/preferencias` |
| POST | `/api/notificacoes/teste` |
| POST | `/api/notificacoes/verificar-assinatura` |
| GET | `/notificacoes` |

## Parceiros e consentimento de ofertas (LGPD)

Fonte: `routes/routes_parceiros.py`

| Método(s) | Caminho |
| --- | --- |
| GET | `/api/lgpd/ofertas` |
| POST | `/api/lgpd/ofertas` |
| GET, POST | `/api/parceiros` |
| POST | `/api/parceiros/<int:parceiro_id>/ativo` |
| POST | `/api/parceiros/<int:parceiro_id>/clientes` |
| POST | `/api/parceiros/<int:parceiro_id>/liberar` |
| POST | `/api/parceiros/clientes/<int:cliente_id>/consentimento` |
| GET | `/api/parceiros/minha-carteira` |
| POST | `/api/parceiros/minha-carteira/oferta` |

## Planejamento / cadastro do cliente / leads / público

Fonte: `routes/routes_planejamento.py`

| Método(s) | Caminho |
| --- | --- |
| GET | `/api/planejamento/carteira-clientes` |
| GET, POST | `/api/planejamento/carteiras` |
| DELETE | `/api/planejamento/carteiras/<int:carteira_id>` |
| POST | `/api/planejamento/carteiras/clientes` |
| GET | `/api/planejamento/clientes` |
| POST | `/api/planejamento/clientes` |
| GET | `/api/planejamento/clientes-sem-conta` |
| DELETE | `/api/planejamento/clientes/<int:cliente_id>` |
| GET | `/api/planejamento/clientes/<int:cliente_id>` |
| PUT | `/api/planejamento/clientes/<int:cliente_id>` |
| GET | `/api/planejamento/clientes/<int:cliente_id>/<recurso>` |
| POST | `/api/planejamento/clientes/<int:cliente_id>/<recurso>` |
| DELETE | `/api/planejamento/clientes/<int:cliente_id>/<recurso>/<int:item_id>` |
| POST | `/api/planejamento/clientes/<int:cliente_id>/criar-login` |
| GET | `/api/planejamento/clientes/<int:cliente_id>/documentos` |
| POST | `/api/planejamento/clientes/<int:cliente_id>/documentos` |
| GET | `/api/planejamento/clientes/<int:cliente_id>/fiscal` |
| POST | `/api/planejamento/clientes/<int:cliente_id>/fiscal` |
| POST | `/api/planejamento/clientes/<int:cliente_id>/fiscal/analisar` |
| POST | `/api/planejamento/clientes/<int:cliente_id>/fiscal/cnaes` |
| GET | `/api/planejamento/clientes/<int:cliente_id>/sucessao` |
| POST | `/api/planejamento/clientes/<int:cliente_id>/sucessao` |
| POST | `/api/planejamento/clientes/<int:cliente_id>/sucessao/analisar` |
| DELETE | `/api/planejamento/documentos/<int:doc_id>` |
| GET | `/api/planejamento/documentos/<int:doc_id>/download` |
| DELETE | `/api/planejamento/fiscal/cnaes/<int:cnae_id>` |
| GET | `/api/planejamento/leads` |
| DELETE | `/api/planejamento/leads/<int:lead_id>` |
| GET | `/api/planejamento/leads/<int:lead_id>` |
| PATCH | `/api/planejamento/leads/<int:lead_id>` |
| POST | `/api/planejamento/leads/<int:lead_id>/converter` |
| POST | `/api/public/contrato-assinar` |
| POST | `/api/public/lead` |
| POST | `/api/public/lead-completo` |

## Ponte autorizada LcA-ERP → EDRAS

Fonte: `routes/routes_ponte_erp.py`

| Método(s) | Caminho |
| --- | --- |
| GET | `/api/ponte-erp/bot-conhecimento` |
| GET | `/api/ponte-erp/diagnostico` |
| GET | `/api/ponte-erp/ecossistema` |
| GET | `/api/ponte-erp/grupos` |
| POST | `/api/ponte-erp/login-matricula` |
| GET | `/api/ponte-erp/meu-360` |
| GET | `/api/ponte-erp/movimentacoes` |
| POST | `/api/ponte-erp/usuario-espelhado/estado` |
| GET, POST | `/api/ponte-erp/vinculo` |

## Recuperação de senha

Fonte: `routes/routes_recuperacao.py`

| Método(s) | Caminho |
| --- | --- |
| GET | `/api/admin/recuperacao-senha` |
| POST | `/api/admin/recuperacao-senha/<int:pedido_id>/aprovar` |
| POST | `/api/admin/recuperacao-senha/<int:pedido_id>/recusar` |
| POST | `/api/public/esqueci-senha` |
| POST | `/api/recuperacao/trocar-senha` |

## SaaS — planos, registro, sessão, pagamento

Fonte: `routes/routes_saas.py`

| Método(s) | Caminho |
| --- | --- |
| POST | `/api/saas/alterar-senha` |
| GET | `/api/saas/antecipado/pagamento` |
| POST | `/api/saas/antecipado/pagar` |
| POST | `/api/saas/assinatura/criar` |
| POST | `/api/saas/login` |
| POST | `/api/saas/logout` |
| POST | `/api/saas/mercadopago/webhook` |
| POST | `/api/saas/pix-automatico/ativar` |
| GET | `/api/saas/planos` |
| POST | `/api/saas/registro` |
| GET | `/api/saas/sessao` |

## Visitas (contador privado)

Fonte: `routes/routes_visitas.py`

| Método(s) | Caminho |
| --- | --- |
| GET | `/api/admin/visitas` |

## WhatsApp (webhook do bot)

Fonte: `routes/routes_whatsapp.py`

| Método(s) | Caminho |
| --- | --- |
| GET | `/api/whatsapp/webhook` |
| POST | `/api/whatsapp/webhook` |

## Eventos e ETL (módulos, sem rota nova)

`services/eventos.py` (pub/sub em processo) e `services/etl.py` (extrair→transformar→carregar) entraram em 2026-12-29 como módulos puros/testados, **sem rota nova e sem ligação a fluxo de produção** por enquanto. Ver [ARQUITETURA.md](ARQUITETURA.md).

