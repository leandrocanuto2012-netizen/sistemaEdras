# Publicação do EDRAS SaaS no Render + Supabase

## Antes de começar

- Faça backup/exportação do banco PostgreSQL atual.
- Teste primeiro em um projeto/banco de homologação; não use a primeira implantação para validar com dados de clientes.
- O Render deve hospedar a aplicação Flask; o Supabase deve fornecer o PostgreSQL persistente.

## 1. Atualizar o repositório GitHub

1. Baixe e extraia o pacote do EDRAS SaaS.
2. Substitua os arquivos correspondentes no repositório conectado ao Render, preservando arquivos próprios que não estejam no pacote.
3. Confira se `app.py`, `models/models.py`, `services/saas.py`, `static/portal.html`, `static/admin.html`, `static/logo.png`, `requirements.txt`, `render.yaml` e `.python-version` foram enviados.
4. Faça commit e push para a branch que o Render acompanha.

## 2. Configurar o Render

O arquivo `render.yaml` já define o comando de build, o Gunicorn e a rota `/health`.

No serviço Web do Render, configure:

- `DATABASE_URL`: connection string PostgreSQL do Supabase.
- `SECRET_KEY`: segredo aleatório longo, exclusivo deste ambiente.
- `SESSION_COOKIE_SECURE`: `true`.
- `FLASK_DEBUG`: `false`.

Não configure `DATABASE_URL` com o arquivo SQLite local. O armazenamento local do serviço Web não substitui um banco persistente.

## 3. Configurar o Supabase

1. Abra o projeto Supabase e entre nas configurações do banco.
2. Copie a connection string PostgreSQL adequada ao ambiente de execução (direct ou pooler, conforme a rede e a configuração do projeto).
3. Se a string não vier com SSL, use os parâmetros SSL exigidos pelo Supabase, normalmente `sslmode=require`.
4. Cole a string completa no valor de `DATABASE_URL` do Render. Não publique a senha em código, GitHub, prints ou mensagens.

## 4. Primeiro deploy e migração

1. Faça o deploy e acompanhe os logs de inicialização.
2. Confirme que `https://SEU-DOMINIO/health` retorna `status: OK` e `banco: OK`.
3. A inicialização cria as tabelas SaaS e associa os registros legados ao tenant interno `EDRAS - Dados existentes`.
4. Só execute isso no banco de homologação primeiro. Na base real, faça backup validado antes da primeira inicialização com esta versão.

## 5. Criar o administrador mestre

No Shell do serviço Render, execute:

```bash
python -m scripts.create_superadmin
```

Informe nome, e-mail e uma senha exclusiva com pelo menos 12 caracteres. Depois abra o domínio do EDRAS e entre com esse usuário. O console central fica em `/admin`.

## 6. Teste de isolamento

1. Crie uma empresa de teste pelo portal `/`.
2. Entre no ambiente em `/app` e registre um produto de teste.
3. Abra uma sessão privada/outro navegador e crie outra empresa com outro e-mail.
4. Confirme que a segunda empresa não lista o produto da primeira.
5. Confirme também que um módulo fora do plano retorna acesso negado.
6. No EDRAS Admin, abra o ambiente interno ou um dos ambientes de homologação para conferir o contexto.

## 7. Antes de abrir ao público

Concluir e testar: cobrança real (checkout e webhooks), atualização/cancelamento de planos, limite e convite de usuários, cargos/permissões granulares, recuperação e verificação de e-mail, rate limiting, regras de unicidade por tenant, backups/restauração e testes independentes de todas as rotas e relacionamentos multiempresa.
