# EDRAS 360° — Plataforma de Consultoria Empresarial

Plataforma SaaS multiempresa da **LcAdvisory** de **defesa de crédito e avaliação de clientes** e consultoria empresarial 360°: diagnóstico completo da empresa, análise de crédito e BACEN/SCR, governança, sucessão patrimonial e planejamento fiscal — com os módulos **ERP, CRM, WMS e SAP (Contábil & Fiscal)** no mesmo lugar. A ideia central: avaliar o cliente além do bureau e da requalificação de rating do mercado, reunindo os dados conectados da empresa (com autorização dela) em um relatório 360 com nível de confiança **Bronze, Prata ou Ouro**, para a empresa vender a prazo e o banco parceiro decidir com mais segurança — escudo para banco, comerciante, cliente e loja.

**Site público:** https://sistemaedras.onrender.com/ — **Deploy:** Render, a partir da branch `main` — **Banco:** Supabase/PostgreSQL

## Índice

- [Grupo LcAdvisory](#grupo-lcadvisory) · [Estado em 2026-12-28](#estado-em-2026-12-28--dezembro-resumido) · [O que o EDRAS 360° faz](#o-que-o-edras-360-faz) · [Stack](#stack) · [Rotas](#rotas)
- [Assinatura e planos](#assinatura-e-planos) · [Bot de WhatsApp](#bot-de-whatsapp-operacional) · [Notificações](#notificações-e-mail-e-celularwhatsapp) · [Idiomas](#idiomas-pt--en--es)
- [Console ADM único e radar](#console-adm-único-e-radar-de-empresas-e-pessoas-físicas) · [Ponte autorizada LcA-ERP](#ponte-autorizada-lca-erp--edras-360) · [Operação por voz](#operação-por-voz) · [Conector para IAs](#conector-para-ias-e-ferramentas)
- [Relatório 360° e confiabilidade Bronze/Prata/Ouro](#relatório-360-e-confiabilidade--bronze--prata--ouro) · [PWA](#aplicativo-instalável-no-celular-pwa) · [Estrutura do repositório](#estrutura-do-repositório)
- [Como rodar localmente](#como-rodar-localmente) · [Testes](#testes) · [Variáveis de ambiente](#variáveis-de-ambiente) · [Deploy no Render](#deploy-no-render) · [LGPD e contrato](#lgpd-e-contrato-de-adesão) · [Segurança](#segurança--25-mecanismos) · [Parceiros](#parceiros-pay-e-investimentos--corretores)

## Grupo LcAdvisory

O EDRAS 360° é um produto original da **LcAdvisory**. Conheça também o **[LcA-ERP](https://assados.onrender.com/criar-conta.html)**, o ERP multinegócio do Grupo LcAdvisory: PDV/caixa, financeiro, estoque, RH e folha de pagamento, loja online e atendimento — várias empresas no mesmo sistema, cada uma isolada. EDRAS 360° e LcA-ERP são produtos irmãos e se complementam — o EDRAS 360° cuida da visão estratégica e do crédito da empresa; o LcA-ERP, da operação do dia a dia.

**Projeto piloto e ecossistema LcAdvisory:** o LcA-ERP nasceu e foi validado dentro de uma operação real — o **Assados Nobre**, projeto piloto do sistema, onde as regras de caixa, estoque, pedidos, equipe e financeiro foram testadas vendendo de verdade. O EDRAS 360° e o LcA-ERP foram feitos para trabalhar juntos: o ERP organiza a operação (validado no projeto piloto Assados Nobre) e o EDRAS transforma essa operação organizada em confiança de crédito. O EDRAS 360° é defesa de crédito e avaliação de clientes além do bureau: reúne os dados conectados e entrega um relatório 360 com nível de confiança **Bronze, Prata ou Ouro**, para a empresa vender a prazo e o banco decidir com mais segurança. Pela ponte entre os dois, o resumo financeiro, de estoque, vendas e clientes da empresa — só com autorização dela — alimenta a avaliação de crédito.

## Estado em 2026-12-28 — dezembro, resumido

Feitos de dezembro de 2026, sem detalhe (o detalhe técnico continua nas seções próprias e no histórico de commits):

- **Espelho do LcA-ERP**: interruptor verde/vermelho no ERP com LGPD + APIE; verde espelha automático sem vínculo manual, desligou para de mostrar. Resumo agregado (financeiro, estoque, vendas, pessoas, tributos antiga × nova e operação do segmento) é **exibido e descartado** — nenhuma cópia gravada no EDRAS, sem nome/documento/contato no bloco do segmento.
- **APIE** (perfil do investidor empresário): conservador/moderado/arrojado, última vale 2 anos; sem perfil vigente o diagnóstico fica incompleto, sem rating inventado.
- **Relatório 360°**: master puxa no Console, cliente vê "Minha visão 360°"; protocolo/QR persistidos, sem valor de modelo.
- **Leads e Carteira de Clientes**: origem separada, conversão vinculando cliente existente sem duplicar, carteiras nomeadas com senha do ADM — testado pelo dono.
- **Cliente duplicado negado** e **CPF/CNPJ obrigatório** com dígito conferido no cadastro novo.
- **Parceiros Pay e Investimentos/Corretores**: carteira só de clientes com consentimento LGPD, visão minimizada por tipo, revogar trava na hora. Bancos fora da parceria.
- **Reforma Tributária IBS/CBS**: mesma normativa do ERP, antiga ativa para período anterior, sem recálculo retroativo; o EDRAS não emite nota nem apura tributo.
- **Segurança**: SECURITY.md com 25 mecanismos e hardening publicado.
- **Comercial sem preços**: "Sem preços no momento" e "Participe do piloto grátis" também na parte do LcA-ERP no site.
- Pendente do dono/terceiros: teste visual do Console/espelho/parceiros, Pix (token no Render), Instagram oficial no site, Play Store.

## Estado em 2026-12-23 (histórico)

Estado atual do EDRAS 360° (substitui qualquer estado anterior descrito neste README; o restante do documento é a referência técnica vigente):

- **Visão do ecossistema, acesso só com permissão** — o EDRAS enxerga as empresas e os grupos do LcA-ERP (metadados: quem existe, vínculo e estado da ponte), mas **só acessa dados de uma empresa ou grupo se ela autorizar** (opt-in da ponte no ERP, registrado e revogável; revogar corta na hora). Com a autorização, abre a **visão/diagnóstico 360°** daquela empresa ou grupo. **O master do EDRAS é só o dono da plataforma**: empresa com liberação vê apenas o relatório 360° dela; em grupo de empresas, cada empresa tem o próprio acesso e o CEO vê cada empresa do grupo e o consolidado daquele grupo específico — nunca de outro grupo.
- **Relação com o Administrador Master do LcA-ERP** — no ERP, o Master é identidade própria da plataforma, fora de qualquer empresa (Assados Nobre é empresa comum), com dashboard próprio de empresas/grupos/online. Mesmo ele só entra nos dados de uma empresa com a liberação LGPD/suporte dela ativa; cada gravação dele pede a senha e fica em log, e ao sair o log é enviado ao ADM da empresa e a liberação é revogada automaticamente. Segmento de empresa definido não muda mais, nem pelo Master, e grupo de empresas só é formado/vinculado pelo Master do ERP — empresa cadastra apenas o próprio ERP individual.
- **Piloto do ecossistema** — primeiras empresas conhecidas (panificadora, mercearia e restaurante) em piloto de **90 dias grátis** com implantação assistida no LcA-ERP; depois, R$ 149,90/mês por empresa no preço de fundador, travado por 12 meses e com hospedagem incluída. O diagnóstico 360° do EDRAS entra pela ponte autorizada de cada empresa do piloto.
- **Matriz completa de erros (2026-12-18)** — 232 casos contra o app real (formulários hostis, não cadastrado, duplicado, permissões, lógica e travamento) e a suíte existente verde; defeitos corrigidos: texto gigante recusado nomeando o campo em vez de erro 500, margem impossível acima de 100% tratada como malformada (sem elogio nem prêmio), resumo/carteira 360 sem 500 quando a fonte não tem as colunas esperadas (fonte “sem dados” com aviso), versão do termo de adesão com tipo errado recusada e migração idempotente em banco novo.

- **Reforma Tributária IBS/CBS, mesma normativa do LcA-ERP** — cadastro do cliente e planejamento fiscal têm CNAE principal/secundários, regime tributário e a chave de normativa (automática/antiga/transição/nova) igual à do ERP: a normativa **antiga continua ativa para o período anterior**, sem recálculo retroativo; **2026 é a transição**, com destaque CBS 0,9% + IBS 0,1% sem recolhimento; **de 2027 a normativa nova** cobra a CBS, com PIS/COFINS extintos e ICMS/ISS em décimos (alíquota de referência parametrizada, confirmar com o contador; 2029 em diante sem referência inventada). A tabela de categorias/reduções da LC 214 é a mesma do ERP e dá o mesmo resultado na mesma base (base 1.000: padrão 105, saúde 42, profissão liberal 73,5, locação 31,5, cesta básica 0); categoria inválida é negada e categoria de segmento/CNAE só sugere — a redução vale pela categoria do item/empresa. **O EDRAS 360° não emite nota fiscal nem apura tributo**: acompanha a transição para o diagnóstico, o score e a carteira não ficarem presos nos tributos antigos. Colunas criadas na hora pelo servidor (`sql/15-reforma-tributaria.sql` documenta); testes em `scripts/teste_reforma_tributaria.py`.
- **Espelho do LcA-ERP (tributos e movimentações)** — com o opt-in da empresa ativo, o diagnóstico e o relatório detalhado exibem na hora o resumo espelhado do ERP, incluindo tributos antiga × nova (recolher × destaque) e as movimentações do dia por pessoa/módulo; **nada é gravado no banco do EDRAS** — exibido e descartado, e revogar o opt-in corta a leitura na hora, sem número velho. Parceiros veem só o rótulo da normativa do período (minimização LGPD).
- **Master enxerga todas as empresas** — o SUPERADMIN (só o dono da plataforma) vê clientes, mapa, carteiras e parceiros consolidados de todas as empresas, com seletor e total real paginado (sem teto silencioso); o ADMIN comum continua no escopo dele e o consultor fica fora do mapa. Dados de empresa do ERP só com a autorização dela, como acima. A leitura do aceite/consentimento LGPD pelo master é somente leitura: só a própria empresa registra ou revoga.
- **EDRAS embutido no dashboard do ERP do Master** — o EDRAS abre dentro do painel do LcA-ERP do Master; a moldura é permitida só para a própria origem e `https://assados.onrender.com` (CSP `frame-ancestors`, nenhum outro site emoldura), com cookie de sessão `SameSite=None` + `Secure` em produção para o login valer dentro do quadro e trava CSRF por origem recusando escrita de site estranho.
- **Layout compartilhado** — `layout.css` é injetado em toda tela: selo/badge em uma linha, topo com respiro, logo dentro da tela, idiomas/voltar/instalar/WhatsApp/voz cada um no seu canto sem cobrir conteúdo ou rodapé, respiro no fim da página, ajuste mobile e impressão sem elementos fixos.
- **Cliente duplicado negado, documento obrigatório e lead vinculado** — mesmo CPF/CNPJ (só dígitos), mesmo e-mail ou mesmo nome+e-mail na mesma empresa/escopo devolve 409 "já é cadastrado", sem gravar nada e sem "cadastrar mesmo assim" (nome igual sozinho não bloqueia; outra empresa não bloqueia nem vaza). CPF ou CNPJ válido é obrigatório no cadastro novo (cliente antigo sem documento continua, e só a edição que mexer no documento exige documento válido). Na conversão, lead que já é cliente **vincula ao cadastro existente** (`status=CONVERTIDO`, sem duplicar nem importar subdados de novo).
- **Pix Automático fora da tela por enquanto** — o campo de marcar saiu do cadastro no portal e do contrato de adesão; a lógica interna de cobrança do provedor de pagamento e os registros existentes ficam intactos, nenhum consentimento é inventado e cadastro novo nasce com Pix pendente.
- **Parceiros Pay e Investimentos/Corretores com LGPD** — carteira só de clientes que permitiram ofertas, liberação com senha do administrador, minimização de dados no servidor por tipo de parceiro e revogação do consentimento travando o acesso na hora (detalhes na seção própria abaixo).
- **Sem preços** — nenhum valor é exibido nas superfícies públicas do EDRAS 360°; condições são definidas com a equipe, sem tabela pública.

**Fechamento de 2026-12-22 (provado logado em produção):**

- **Console ADM único** — `/static/admin.html` é o único console do administrador; a visão ADM duplicada que existia dentro do painel foi removida e radar, KPIs, Abrir 360° e Parceiros Pay/Investimentos vivem só nele. Conferido logado: Cadastro volta à mesma tela e o topo mostra o ADM logado.
- **Radar de empresas e pessoas físicas** — empresas e PF no mesmo radar, documento mascarado, **Abrir 360°** na mesma aba (sem pop-up), buscando só quem foi clicado, com timeout e erro claro com **Tentar de novo**/**Voltar ao Console ADM**; lista leve sem diagnóstico pesado de todas as empresas, KPI de empresas cadastradas separado de conectadas à ponte e de pessoas físicas, e falha de uma empresa não esconde as outras nem inventa valor. O nome no radar abre o mesmo 360° do botão.
- **Limpeza do EDRAS executada** — card de limpeza só do master (frase de confirmação + senha + inventário conferido; se o banco mudar depois da conferência, recusa e nada apaga), executada pelo dono em 2026-12-22 e conferida logada: restaram só as empresas reais e de exemplo combinadas, os clientes/leads reais e nenhum diagnóstico de teste; inventário limpo, sem nada pendente para apagar.
- **Relatório 360° com confiabilidade Bronze/Prata/Ouro** — relatório final completo com rating estimado, capacidade de pagamento, sucessão patrimonial, planejamento financeiro e fiscal, meta profissional e gráficos das contas reais; última página “Itens levados em consideração para a confiabilidade do relatório” e, abaixo do rating e na última página, “Itens levados em consideração para a análise de rating” — sem item/dado, escreve que não tem/sem dados, sem inventar rating. Prata/Ouro calculados só viram nível efetivo depois de **termo LGPD novo da elevação** aceito pelo cliente e **validação do administrador** no Console ADM (fila de validações; recusa exige motivo e mantém o nível anterior). Marca d'água com o carimbo de autenticidade sem fundo branco, moldura/cabeçalho e medalha do nível no topo; impressão com fonte menor, tudo dentro das margens, quebra de página limpa e opção **Compacto/Normal/Grande**. Detalhes na seção própria abaixo.
- **APIE — Análise do Perfil do Investidor Empresário (2026-12-24):** ao habilitar o EDRAS 360°, o questionário da APIE abre junto da autorização LGPD no ERP (todos os segmentos, e PF no EDRAS quando aplicável): objetivo, horizonte, tolerância a perda, liquidez, conhecimento/experiência, renda/patrimônio comprometido, endividamento, dependência do negócio, apetite a crescimento/alavancagem e sucessão/planejamento. Resultado conservador/moderado/arrojado com leitura empresário, travas de proteção (perda zero, liquidez imediata ou dívida alta derrubam para conservador), sempre o resultado da última concluída com data e **validade de 2 anos**; pode refazer antes (nova substitui e reinicia a validade, histórico preservado) e vencida pede refazer sem apagar o último resultado. Sem APIE vigente o diagnóstico fica **incompleto aguardando APIE**, sem score/rating nem recomendação de investimento; com ela, o perfil entra nos itens levados em consideração do diagnóstico/rating/relatório. Card APIE na **Minha visão 360°** para responder/revisar e imprimir em padrão ABNT (A4, margens 3/3/2/2 cm, título, empresa/pessoa, data/validade, selo, marca d'água, perguntas/respostas, resultado, itens considerados, assinatura, rodapé numerado, Compacto/Normal/Grande com Normal padrão, sem certificação ABNT inventada). API `GET/POST /api/apie/perfil` (cliente só o dele, administrador consulta e não responde pelo cliente) e `POST /api/apie/ponte-erp` servidor-a-servidor com o segredo da ponte.
- **Relatórios exemplos e comunicado de primeiro acesso** — menu **Relatórios exemplos** para administrador e usuário, com três relatórios completos fictícios marcados como exemplo (Ouro, Prata e Bronze), abrindo na tela com opção de imprimir, sem misturar com dado real. No primeiro acesso, comunicado explica o que é o EDRAS, para que serve, a etapa APIE e o significado de Bronze/Prata/Ouro; fechou, não aparece mais para aquele usuário (pode rever em Relatórios exemplos).
- **Cache e carregamento honestos** — botão **Limpar cache e atualizar** no console e no painel (apaga só o cache local do site, sem deslogar), API/HTML sem cache velho, relatório real nascendo neutro no carregamento (“Carregando…/sem dados”, nenhum valor de modelo nem por um instante) e atualizar a carteira sem apagar a lista boa anterior em erro/timeout.
- **Cadastro PF/PJ finalizando** — pessoa física com CPF e pessoa jurídica com CNPJ completam cadastro → contrato → assinatura → conta com trial; documento/e-mail já cadastrado assina e grava protocolo sem duplicar conta, mostrando o motivo; CPF/CNPJ validado já no passo do documento.
- **Ponte com o LcA-ERP conferida** — visão de grupos e base de conhecimento do bot abriram no admin do EDRAS em 2026-12-22, sem erro de segredo; empresa sem autorização continua sem compartilhar nada (ver seção da ponte).

**Espelhamento do LcA-ERP em 2026-12-23 (provado, com automação verde → mostra):**

- **Atalho verde no ERP** — no menu do LcA-ERP, o ADM de qualquer segmento vê o item **EDRAS 360°** com interruptor: ligar abre o modal LGPD da ponte, aceitou fica **verde/conectado** na hora e desligar revoga cortando na hora; gerente, operacional e master não ligam por ninguém e verde só existe com autorização real confirmada no servidor. É a mesma autorização do cartão em Assinatura do ERP, sem consentimento paralelo.
- **Agregados por segmento no diagnóstico espelhado** — com o opt-in ativo, o resumo que o EDRAS lê do ERP traz, além de financeiro/estoque/vendas/clientes/pessoas, os blocos pertinentes ao segmento da empresa: **logística** (cargas armazenadas/expedidas seco e frio, etiquetas/notas/conferências/inventários em contagens, cobranças confirmadas e faturamento do cliente do mês separado em movimentação/transporte/armazenamento — sem nome de cliente, lote, pallet ou endereço) e **tesouraria** (status de hoje, saldo e caixas abertos). Nada disso é gravado no banco do EDRAS: exibido na hora e descartado, como o restante do espelho.
- **Regra geral definida pelo dono, automatizada** — independente do segmento, deu verde tem que mostrar no EDRAS e desligou o verde parou de mostrar, sem passo manual extra: empresa que autorizou no ERP aparece automaticamente no radar do Console ADM (fundida às empresas do EDRAS, sem vínculo manual) e **Abrir 360°** abre o diagnóstico da ponte dela com os blocos do segmento; revogou no ERP, some do radar e a leitura corta na hora. O vínculo manual empresa EDRAS ↔ código ERP continua existindo para empresa cadastrada no EDRAS, mas não é mais pré-requisito para espelhar. Teste do espelho de logística verde em `scripts/teste_ponte_logistica_espelho.py`.
- **Regressão após as mexidas do iFood no ERP** — testes da ponte e do ecossistema verdes dos dois lados em 2026-12-23 (ERP: ponte unitária/API, atalho EDRAS e master embutido; EDRAS: ponte ERP 103/103 e ecossistema), sem arquivo da ponte sobrescrito pelas correções do iFood sandbox.
- **Administrador puxa relatório, cliente tem a visão 360° (2026-12-23):** o administrador/master no Console ADM só puxa o **relatório 360°** da empresa (Abrir 360° abre a página do relatório com gráficos, opções Compacto/Normal/Grande, impressão e marca d'água, nome da empresa no título e voltando ao Console o nome some). Quem tem a **visão 360°** é o próprio cliente: **Minha visão 360°** no painel dele, com cards, gráficos das contas e itens do segmento com dado real espelhado (logística, delivery/iFood, tesouraria, contas, vendas), nome da empresa, verde ligado e Bronze efetivo sem validação; **Relatório 360° / Imprimir** é botão dentro da visão, não a tela de entrada. A rota do cliente resolve a empresa da sessão/vínculo — nenhum parâmetro de outra empresa é aceito e o admin é recusado nela; sem vínculo ou com o verde desligado, responde desconectado honesto, sem dado velho como atual. Relatório espelhado sem valor de modelo: score/rating sem dado suficiente aparece como sem dados, nunca inventado, e a marca d'água de autenticidade repete atrás do conteúdo na tela e na impressão.
- **Usuário automático com matrícula e senha do ERP (2026-12-23):** ligou o verde no LcA-ERP e aceitou o LGPD, cria/habilita o usuário do ADM que ligou, vinculado só à empresa dele; login por **“Entrar com matrícula do LcA-ERP”** com código da empresa + mesma matrícula + mesma senha, validada servidor-a-servidor contra o ERP — a senha nunca é guardada no EDRAS e troca no ERP reflete na hora. Desligou/revogou, usuário **desabilitado na hora** sem apagar histórico; religou, reabilita o mesmo sem duplicar. Empresa já verde antes da função é provisionada ao ler as autorizadas, sem desligar/religar e sem habilitar desligado/revogado. Só o ADM que ligou ganha esse acesso.
- **Sem entrada forçada — teste só em teste (auditoria de 2026-12-23):** tela do usuário, Console e ponte sem empresa/matrícula/senha de teste em produção; tudo puxa do banco/API, genérico para qualquer empresa. Teste usa empresa/matrícula genéricas de mock e há trava automática que falha se identificador de teste voltar para a tela do usuário, Console ou ponte. Busca em produção dos dois sistemas: zero ocorrências de identificadores das empresas fictícias de prova.

**Pendências honestas:**

- **Pix/oferta antecipada por último** — o prazo da Compra Antecipada para os 100 primeiros venceu em 2026-12-18 e a cobrança Pix ainda não foi provada ponta a ponta; encerrar, prorrogar testando o Pix antes ou confirmar a resolução é decisão do dono. Enquanto isso, nenhum valor público é prometido (ver “Assinatura e planos”).
- **WhatsApp/Meta por último** — bot publicado, falta a parte da Meta na conta da LcAdvisory (app, número, token, webhook e template aprovado); enquanto isso o webhook responde 503 aguardando credenciais, comportamento esperado.
- **Contrato de adesão** — preencher CNPJ, endereço e cidade do foro da LcAdvisory e revisão jurídica da minuta antes de valer como contrato final.
- **Conferência visual da impressão** — ajuste de impressão publicado e testado por script; a conferência do dono na prévia de impressão/PDF fecha o item.
- **Instagram oficial pendente** — o perfil oficial ainda não está gravado nem aparece no site; entra quando o link oficial for confirmado.
- **Segmento e fuso do relatório espelhado aguardando aprovação do dono** — no relatório da empresa espelhada, “Segmento: —” em vez do nome do segmento e “Autorizado em” em UTC em vez de America/Sao_Paulo; correção diagnosticada, aguardando aprovação explícita do dono para processar a árvore e publicar. Homologação fiscal real (certificado A1) e iFood produção são do LcA-ERP e dependem de credencial/homologação externa.
- **Certificado A1 e transmissão SEFAZ são do LcA-ERP e ficam para depois** — emissão de nota é função do ERP; o EDRAS não emite nota fiscal.

## O que o EDRAS 360° faz

- **Site público com cadastro completo** — o visitante faz um cadastro em 6 passos, estilo cadastro de banco (dados pessoais, família, patrimônio, investimentos, bancos, cartões, metas, seguros e documentos), com aceite LGPD obrigatório, ou deixa só nome e e-mail. O cadastro chega como *lead* e é revisado pela equipe antes de virar cliente. Lead repetido (mesmo e-mail/telefone) não duplica: o sistema reconhece e devolve o registro existente.
- **Diagnóstico 360°** — consolida os dados reais do banco por competência (`YYYY-MM`), calcula scores de 0 a 100 e gera achados automáticos, com revisão humana: nenhuma decisão é tomada só por um sistema. Empresa sem dados fica com score 0 e o achado "Sem dados suficientes para o diagnóstico" — nunca ganha nota inventada.
- **Crédito e BACEN/SCR** — levantamento de dados de crédito, BACEN/SCR e fiscal para o relatório.
- **Sucessão patrimonial** — previdência, seguros, investimentos e metas, com análise de cobertura versus necessidade.
- **Planejamento fiscal** — simulação de migração de regime (Simples Nacional, Lucro Presumido e Lucro Real), PAT e CNAEs por segmento.
- **Portal do Cliente** — 3 gráficos alimentados por dados reais e exportação em PDF.
- **Console do Administrador (ADM)** — Administrador Geral/Ecossistema, carteira de empresas, ponte LcA-ERP (diagnóstico autorizado, vínculo/selo, visão de grupos, relatório detalhado de movimentações por módulo/pessoa/dia e espelho somente leitura da base de conhecimento do bot do ERP), visitas às páginas públicas, recuperação de senha e os campos configuráveis da LcAdvisory (detalhes abaixo). Os leads chegam separados por **origem** (site público, WhatsApp e futuras origens gravadas, com contagem por origem e "sem origem registrada" agrupado), combinável com status e busca; a **conversão de lead em cliente pede a senha do administrador** (modal próprio, senha conferida no servidor) e o filtro de **convertidos** mostra quem já virou cliente, se documento, e-mail ou nome+e-mail já existirem na mesma empresa/escopo, o lead é **vinculado ao cliente já cadastrado** (`status=CONVERTIDO`, `convertido_cliente_id` do cadastro existente, mensagem de vínculo, nenhum cadastro novo nem subdados importados de novo; cadastro manual/edição/signup continuam negando duplicado com 409 sem bypass). A **Carteira de Clientes** (separada da Carteira de Empresas) lista convertidos/cadastrados com origem real ou cadastro manual, busca, filtros e detalhe; o ADM cria **carteiras nomeadas** (ex.: do vendedor ou gerente), escolhe os clientes de cada uma (um cliente em uma carteira por vez) e **enviar/retirar cliente da carteira também pede a senha do ADM** — excluir carteira pede senha e não apaga os clientes. Datas e horários de cadastro são exibidos em **America/Sao_Paulo**. O ADM também cadastra **cliente sem conta** (cliente de crédito na base de prospecção, sem login/senha: nome/empresa, contato, segmento, cidade, interesse e valor de crédito, origem, usa EDRAS/ERP e observações), com **senha do ADM para efetuar o cadastro**, **cliente duplicado negado** (mesmo documento CPF/CNPJ só pelos dígitos, mesmo e-mail normalizado ou mesmo nome+e-mail sem acento/caixa, dentro da mesma empresa/escopo de `clientes_consultoria.empresa_id`, devolve 409 "já é cadastrado" nomeando o campo que bateu — documento, e-mail ou nome e e-mail — em pt/en/es, sem gravar nada e sem opção de cadastrar mesmo assim; **nome igual sozinho não bloqueia**, homônimo com e-mail/documento diferentes cadastra normalmente; duplicidade de outra empresa/escopo não bloqueia nem vaza existência; **CPF ou CNPJ válido é obrigatório no cadastro novo** — sem documento ou com dígito verificador inválido não cadastra (400 `documento-obrigatorio`, pt/en/es), no cadastro manual do ADM, no cadastro completo do site, na conversão de lead e no cadastro público de empresa (documento/CNPJ/CPF do responsável); cliente antigo sem documento não é apagado nem bloqueado, continua listando/editando, e só a edição que mexer no documento exige documento válido) e o **Mapa de oportunidades** (`GET /api/planejamento/clientes-sem-conta`) com filtros e resumo por cidade/segmento/interesse/origem e quem está sem EDRAS/ERP. Se quiser, o ADM cria o login depois a partir do mesmo cadastro (**Criar login**, `POST /api/planejamento/clientes/<id>/criar-login`, senha do ADM exigida; senha inicial definida pelo ADM ou temporária gerada de forma segura e mostrada uma vez para repassar — nunca padrão fixo; cancelar o prompt da senha inicial cancela a criação, sem chamada ao servidor). O login criado pelo ADM (e o da conversão de lead) nasce com **troca de senha obrigatória no primeiro acesso**: a flag `usuarios.troca_senha_obrigatoria` faz o servidor recusar o uso normal (403) até a troca, liberando só a própria troca, o logout e a ativação do 2FA exigido. **Editar e excluir** o cadastro também exigem a senha do ADM, com duplicado de documento/e-mail/nome+e-mail negado na edição (409 "já é cadastrado", excluindo o próprio, sem "editar mesmo assim") e leitura de volta antes de confirmar. Cliente sem conta, mapa, criar login e editar/excluir são só do **ADM de verdade** (`ADMIN`/`SUPERADMIN`): `CONSULTOR` recebe 403 nessas funções e também não consulta aceite/ofertas de qualquer empresa. O cadastro/edição pelo ADM **não registra consentimento LGPD** em nome do cliente (sem checkbox; servidor ignora `lgpd_aceite` enviado pelo ADM) — só a própria empresa registra, na conta dela. Testes de mesa em `scripts/teste_cliente_sem_conta.py`, `scripts/teste_cliente_duplicado.py` e `scripts/teste_correcoes_20261217.py`.
- **Contrato de adesão digital** — após o cadastro, o usuário lê e assina o contrato na página `/contrato-adesao` (desenhando, digitando o nome ou enviando foto da assinatura física), com protocolo e hash SHA-256 de integridade, e opção de imprimir a via. O documento (CPF/CNPJ) é validado no servidor, e a reassinatura preserva o histórico — não sobrescreve a anterior em silêncio.
- **Bot de WhatsApp operacional** — implementado e publicado, aguardando a configuração na Meta para entrar no ar (ver seção própria abaixo).
- **Notificações por e-mail e celular/WhatsApp** — cliente e admin escolhem canais, destinos e eventos na tela `/notificacoes`, com opt-in registrado e desligamento imediato (ver seção própria abaixo).
- **Conector para IAs e ferramentas** — chave própria por empresa (mostrada uma vez, só hash no banco), escopos somente leitura, liberação por funcionário, revogar um/todos e webhooks de saída assinados (HMAC, anti-SSRF) com auditoria (ver seção própria abaixo).
- **Idiomas PT/EN/ES** — seletor de idioma no site e nas telas de entrada, com português como padrão (ver seção própria abaixo).
- **Validação estrita nas superfícies públicas** — campo vazio, tipo errado, documento inválido ou consentimento LGPD que não seja o booleano `true` são recusados com mensagem clara em português, sem gravar nada. Telefone informado é validado com DDD e a duplicidade de lead normaliza o `+55` (mesmo número com ou sem DDI não duplica). No registro, CPF ou CNPJ válido é obrigatório (dígito verificador conferido; documento já cadastrado é recusado com 409) e nome/empresa exigem pelo menos 2 caracteres. **Campo de marcar Pix Automático removido das telas por enquanto** (saiu o checkbox do cadastro no portal e do contrato de adesão; a lógica interna de cobrança do provedor de pagamento e os registros existentes ficam intactos, nenhum consentimento é inventado — cadastro novo nasce com Pix pendente e a autorização pode ser registrada depois pela ativação existente). Assinatura do contrato desenhada/enviada precisa ser imagem válida (PNG/JPG/GIF/WebP em base64) — assinatura inválida não gera protocolo. Rotas logadas (senha, empresa, plano, cliente, sucessão, fiscal, 2FA) também recusam tipo errado com 400 nomeando o campo, nunca 500. Matriz em `scripts/teste_duplicidade_vazios.py`. O admin pode excluir lead (`DELETE /api/planejamento/leads/<id>`) para limpeza/LGPD — botão **Excluir lead** na lista e no detalhe do Cadastro do Cliente, com confirmação em modal dentro da página nomeando o lead (botões Excluir/Cancelar, sem depender da confirmação nativa do navegador; sem desfazer; lead já convertido apaga só o registro do lead, não o cliente) e auditoria no log do servidor (quem/quando/qual lead, sem dado pessoal).

## Stack

| Camada | Tecnologia |
| --- | --- |
| Backend | Flask (Python 3.11) + psycopg direto no Supabase |
| Banco | Supabase / PostgreSQL |
| Frontend | HTML + CSS + JavaScript puros, Chart.js |
| Deploy | Render, com gunicorn em produção (ver "Deploy no Render") |

## Tecnologias adotadas e caminho futuro (2026-12-29)

Mapa honesto completo em [docs/ARQUITETURA.md](docs/ARQUITETURA.md) e catálogo de rotas reais em [docs/APIS.md](docs/APIS.md). Resumo:

- **Python já existe aqui** (3.11, Flask + gunicorn no Render) — não foi adicionado agora. **Decisão do dono: Flask é mais leve, deixa como está — Django fora do caminho, sem migração planejada** (Django é o framework Python "baterias inclusas"; trocar seria reescrever a camada web sem ganho provado).
- **Já existiam:** banco relacional PostgreSQL (Supabase, `psycopg` direto; SQLAlchemy legado só em scripts), APIs (136 caminhos, incluindo ponte autorizada LcA-ERP → EDRAS e OpenAPI do conector de IA), Git/GitHub com deploy da `main`, testes `scripts/teste_*.py` sem banco real, webhooks de entrada/saída (fila/retry, HMAC) e importações (OFX/eCAC/ponte).
- **Adicionados em 2026-12-29, prontos e testados, ainda não ligados a fluxo de produção** (ligar sem necessidade mudaria comportamento do sistema no ar): `services/eventos.py` — eventos pub/sub em processo (assinar/publicar, curinga, uma-vez, erro de assinante isolado; **não** é fila durável nem atravessa workers) e `services/etl.py` — ETL puro extrair→transformar→carregar (erro por registro coletado, modo estrito, vazio não chama o destino). Teste: `python3 scripts/teste_eventos_etl.py` (34 checagens).
- **Serverless na prática já existe; caminho futuro sem fingir que já roda:** AWS EKS (Kubernetes gerenciado)/RDS (PostgreSQL gerenciado) e arquitetura AWS em geral — hoje é Render + Supabase, nada em AWS; FaaS formal (ex.: AWS Lambda) ainda não adotado — **serverless na prática já existe**: serviço web no Render que dorme/acorda, webhooks de entrada processados sob demanda (WhatsApp/Mercado Pago), fila de webhooks persistida no banco com worker oportunista/periódico que drena ao acordar e banco gerenciado no Supabase; função Lambda isolada seria passo futuro, com fila durável na frente; Go/Node.js no backend só como serviço satélite se um dia precisar (JavaScript hoje é só frontend). O que cada um é e como seria implementar está em [docs/ARQUITETURA.md](docs/ARQUITETURA.md).

## Rotas

| Rota | O que serve |
| --- | --- |
| `/` | Site público (o mesmo de `/site`) |
| `/site` | Site público |
| `/entrar` | Login e aplicativo (Portal do Cliente / EDRAS Administrador). `?perfil=admin` ou `?perfil=cliente` pré-seleciona o perfil |
| `/contrato-adesao` | Contrato de Adesão para assinatura digital (aceita `?lead_id=&nome=&documento=&email=&empresa=`) |
| `/health` | `{"status": "ok"}` — verificação de saúde |
| `POST /api/public/lead` | Cadastro simples do site (nome + e-mail) — vira lead, sem duplicar |
| `POST /api/public/lead-completo` | Cadastro completo do site — vira lead, com `dados_completos` (JSONB) |
| `POST /api/public/contrato-assinar` | Assinatura digital do contrato — devolve `{protocolo, hash}` |
| `GET /api/public/configuracoes` | CNPJ e links públicos configurados no admin (só esses campos) |
| `POST /api/login` · `POST /api/logout` | Autenticação (sessão + token) |
| `GET/POST /api/whatsapp/webhook` | Webhook do bot de WhatsApp (responde 503 enquanto a Meta não estiver configurada) |
| `GET /api/conector-ia/openapi.json` | OpenAPI do conector para IAs e ferramentas (público, sem segredo) |
| `GET /api/conector-ia/v1/quem-sou` · `/v1/diagnostico` · `/v1/relatorio` | Leitura pela ferramenta de IA com a chave do conector (`X-API-Key`, somente leitura da própria empresa) |
| `POST/GET /api/conector-ia/chaves` · `POST /api/conector-ia/chaves/<id>/revogar` · `POST /api/conector-ia/chaves/revogar-todas` · `GET /api/conector-ia/auditoria` | Gestão dos conectores com sessão logada: gerar (chave mostrada uma vez), listar, revogar um/todos e auditoria |
| `GET /api/conector-ia/meu-acesso` · `GET /api/conector-ia/usuarios` · `POST /api/conector-ia/usuarios/<id>/liberacao` · `POST /api/conector-ia/usuarios/<id>/liberacao/revogar` | Acesso por funcionário: responsável/admin libera cada usuário (gerar/usar/ler/revogar um/todos/webhooks + teto de escopos); sem liberação = 403; revogar o usuário corta na hora e revoga as chaves e webhooks dele |
| `POST/GET /api/conector-ia/webhooks` · `POST /api/conector-ia/webhooks/<id>/revogar` · `POST /api/conector-ia/webhooks/revogar-todos` · `POST /api/conector-ia/webhooks/<id>/teste` · `GET /api/conector-ia/webhooks/<id>/entregas` | Webhooks de saída assinados (HMAC-SHA256): cadastrar URL HTTPS pública (segredo mostrado uma vez, só hash no banco), listar com URL mascarada, revogar um/todos cancelando pendentes, teste e estado das entregas |
| `/notificacoes` | Tela de configuração de notificações (cliente e admin; APIs em `/api/notificacoes/*`, exigem login) |
| `/static/admin.html` | **Console ADM único** do administrador (radar, limpeza, confiabilidade, exemplos, parceiros, ponte) |
| `GET /api/admin/empresa-360/<id>` · `GET /api/admin/pessoa-fisica-360/<id>` | 360° só de quem foi clicado no radar (admin, mesma aba, sem pop-up) |
| `GET /api/confiabilidade/status` · `GET /api/confiabilidade/relatorio` · `GET /api/confiabilidade/exemplos` | Nível de confiabilidade, relatório 360° e relatórios exemplos fictícios (exigem login; parceiro recebe 403 nos exemplos) |
| `POST /api/confiabilidade/elevacao` | Aceite do termo LGPD da elevação de nível pelo próprio cliente |
| `GET /api/admin/confiabilidade/fila` · `POST /api/admin/confiabilidade/elevacoes/<id>/decisao` | Fila de validações Prata/Ouro e decisão do administrador (aprovar/recusar com motivo) |
| `GET /api/comunicado/primeiro-acesso` · `POST /api/comunicado/primeiro-acesso/fechar` | Comunicado de boas-vindas do primeiro acesso (fechou, não volta para aquele usuário) |
| `GET /api/admin/limpeza-edras/inventario` · `POST /api/admin/limpeza-edras/executar` | Limpeza de dados de teste, só master, com frase, senha e inventário conferido |

Os endpoints públicos (`/api/public/*`) não exigem login. O envio público **nunca cria cliente direto**: vira lead com status `NOVO` e só o administrador revisa e converte.

## Assinatura e planos

**Sem preços no momento:** nenhum valor é exibido nas superfícies públicas do EDRAS 360° (nem nos anúncios/vitrine do ecossistema LcAdvisory); condições e valores são definidos com a equipe, sem tabela pública. Dois planos, lado a lado no site público (`#plano`) e no portal de cadastro, nenhum pré-marcado — o cliente escolhe:

| Plano | Condição | Como funciona |
| --- | --- | --- |
| **EDRAS 360° (mensal)** | 6 meses grátis, depois plano a definir com a equipe | O campo de autorizar o **Pix Automático** saiu das telas por enquanto (cadastro novo nasce com Pix pendente; a autorização pode ser registrada depois pela ativação existente). A cobrança só começa após o trial e só quando o provedor de pagamento estiver configurado e provado. |
| **Compra Antecipada** | Plano a definir com a equipe, pagamento único via Pix | 12 meses isento de mensalidade, pensado para os **100 primeiros assinantes** (contador em `GET /api/saas/planos` → `planos.ANTECIPADO.vagas_restantes`). O prazo dessa oferta venceu em 2026-12-18 e a decisão de encerrar ou prorrogar (testando o Pix antes) está pendente com o dono — não trate a oferta como vigente sem essa confirmação. Após os 12 meses, passa para o plano mensal a definir com a equipe, salvo cancelamento. |

- Catálogo em `services/saas.py:CATALOGO_PLANOS` (EDRAS360 e ANTECIPADO).
- Endpoints SaaS (`routes/routes_saas.py`): `GET /api/saas/planos`, `POST /api/saas/registro` (aceita `"plano": "EDRAS360" | "ANTECIPADO"`), `POST /api/saas/login`, `POST /api/saas/logout`, `GET /api/saas/sessao`, `POST /api/saas/alterar-senha`, ativação do Pix Automático, pagamento Pix da Compra Antecipada e o webhook do provedor de pagamento (assinatura HMAC verificada com `PAGAMENTO_WEBHOOK_SECRET`; pagamento aprovado de `ANTECIPADO:<id>` ativa 12 meses).
- A conversão lead → cliente (ADM) e a assinatura do contrato criam a conta em `usuarios` (e-mail + senha ou senha temporária, que o cliente troca em `/api/saas/alterar-senha`), para o cliente conseguir entrar em `/entrar`.
- Sem credencial do provedor de pagamento, o fluxo **registra o consentimento e deixa o status aguardando configuração** — nunca finge uma cobrança ao vivo. A configuração é feita só por variáveis de ambiente (nomes na seção "Variáveis de ambiente"); nenhum segredo vai para o repositório.

- **Provedor de pagamento (PSP)** — Pix Automático na mensalidade e Pix na Compra Antecipada, configurado pelas variáveis genéricas `PAGAMENTO_*`; a cobrança é interna, **sem valores públicos no momento**; sem credencial configurada, o fluxo registra o consentimento e aguarda configuração, sem fingir cobrança.
- **Produto separado do LcA-ERP:** EDRAS 360° e LcA-ERP são sistemas irmãos do Grupo LcAdvisory, com bancos e acessos próprios; a ligação entre eles é só a ponte autorizada descrita neste README.
- **Lojas de aplicativo: Play Store só, por enquanto** — somente Google Play está no plano; App Store (Apple) fica para depois. O PWA instalável continua disponível.

## Bot de WhatsApp operacional

Bot de atendimento no número WhatsApp Business da LcAdvisory, **implementado e publicado** (`routes/routes_whatsapp.py`, documentação completa em `docs/WHATSAPP_BOT.md`). Ele responde dúvidas sobre os planos, manda o link do site e **qualifica o lead**: saúda, pergunta qual é a necessidade do momento, qual o melhor horário para o consultor ligar e o nome/empresa. O lead cai na lista de leads do admin com origem WhatsApp, necessidade e horário anotados, e o bot avisa o celular do consultor por template aprovado na Meta (nome + necessidade + horário).

O que falta para entrar no ar é a parte da Meta, feita na conta da LcAdvisory: criar o app WhatsApp, registrar o número, gerar o token permanente, apontar o webhook para `/api/whatsapp/webhook` e aprovar o template de aviso. Enquanto isso, o webhook responde 503 aguardando credenciais — comportamento esperado, não defeito. As variáveis necessárias estão listadas em "Variáveis de ambiente" (só os nomes).

## Notificações (e-mail e celular/WhatsApp)

Na tela `/notificacoes` (link **Notificações** no console do administrador e no aplicativo), cada usuário — cliente ou admin — ativa ou desativa os canais **e-mail** e **celular/WhatsApp**, cadastra o destino de cada canal (e-mail e celular brasileiro validados no servidor) e escolhe os eventos: **assinatura vencendo**, **assinatura vencida** e **diagnóstico pronto**; o admin também pode escolher **novo lead**. Ativar exige aceite explícito (opt-in), registrado com quem e quando; **Desligar tudo agora** corta os avisos na hora. Só os eventos escolhidos são enviados, com deduplicação no servidor para o mesmo aviso não sair duas vezes.

O envio usa os canais do ambiente: e-mail por SMTP (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM`) e WhatsApp pela mesma Cloud API do bot, com template aprovado próprio (`WHATSAPP_NOTIFICACAO_TEMPLATE`, parâmetros título e mensagem), porque aviso proativo fica fora da janela de 24h. Sem o canal configurado, a tentativa fica registrada no histórico da tela como **não enviada, com o motivo** — o sistema nunca finge que enviou. O botão de teste interno só registra a tentativa com destino fictício, sem enviar nada para ninguém. Preferências e registros (auditoria de preferência e de cada tentativa, com destino mascarado) ficam em tabelas próprias criadas sozinhas no primeiro uso (`sql/12-notificacoes.sql` tem o mesmo DDL), isoladas por usuário/empresa. Detalhes em `docs/NOTIFICACOES.md`.

## Idiomas (PT / EN / ES)

Seletor de idioma no site público, nas telas de entrada, no portal, no console admin e nas telas internas ligadas a ele (cadastro do cliente, sucessão, planejamento fiscal, notificações, contrato e termo), com **português como padrão** — sem trocar, nada muda, e a preferência fica salva no aparelho. O dicionário fica em `static/i18n.js` (entradas `[pt, en, es]` por texto exato, mais padrões para textos compostos como o badge de plano junto ao selo); textos sem tradução (painel interno profundo, mensagens do servidor) permanecem em português. O texto jurídico do contrato de adesão continua valendo na versão em português. As telas carregam `notranslate` para o tradutor automático do navegador não retraduzir a página e corromper os textos revisados. Teste: `python3 scripts/teste_i18n.py`.

## Campos configuráveis no admin

No console do administrador, o card **"Dados da LcAdvisory"** salva CNPJ e links (Facebook, LinkedIn e FranQ) em `configuracoes_sistema` (`routes/routes_configuracoes.py`). O CNPJ preenchido aparece no contrato de adesão; os links preenchidos ativam os logos da faixa do site. A leitura pública (`GET /api/public/configuracoes`) devolve só esses campos.

## Contador de visitas (privado)

No console do administrador, o card **"Visitas às páginas públicas"** mostra os acessos ao site (`/`), ao entrar (`/entrar`), ao contrato de adesão e ao termo de adesão: total de hoje, últimos 7 e 30 dias, por página, por origem e por dispositivo, e os últimos acessos. É um contador simples e privado (`routes/routes_visitas.py`, leitura em `GET /api/admin/visitas`, só admin): **não guarda IP, cookie de rastreio, identificador de visitante/usuário nem o User-Agent completo** — só data/hora, página normalizada, domínio de origem do referer (ou "direto"/"interno") e dispositivo resumido (mobile/desktop/outro). Bots óbvios, pings de uptime (`/health`), assets, API e webhooks não contam. Sem SQL novo: os registros ficam na tabela chave-valor `configuracoes_sistema` (chave `visitas_publicas_v1`), limitados aos últimos 5.000 acessos. Teste: `python3 scripts/teste_visitas.py`.

## Administrador Geral — Ecossistema LcA Dash AI

Primeiro card do console do administrador (`/static/admin.html`): visão única dos dois sistemas, leitura em `GET /api/admin/ecossistema` (`routes/routes_admin_geral.py`), **só ADMIN/SUPERADMIN/CONSULTOR** (sem login 401, cliente/usuário comum 403, checado no servidor). Mostra empresas e clientes da consultoria cadastrados, leads (total e por status NOVO/CONTATADO/CONVERTIDO/DESCARTADO), diagnósticos gerados (total registrado e últimos com empresa/data/score), estado da ponte LcA-ERP por empresa vinculada — ligada/desligada confirmada servidor a servidor com o segredo da ponte, fail-closed como o selo, sem vínculo = "sem vínculo" sem chamar o ERP —, último diagnóstico/score por empresa e as visitas públicas agregadas (hoje/30 dias, reaproveitando o contador e o card detalhado abaixo). Textos novos em PT/EN/ES, `notranslate` mantido. Sem SQL novo.

**Diagnósticos gerados:** continuam montados na hora e o resumo/relatório nunca é gravado. Para a visão geral, guarda-se só o metadado mínimo {data/hora, fonte, código da empresa, nome, score} em `configuracoes_sistema` (chave `diagnosticos_gerados_v1`, últimos 500) quando o diagnóstico da ponte é gerado no console ou o cliente recalcula o 360° (dado de demonstração não entra). Score inválido/ausente vira "sem dados", nunca número inventado. **Score da ponte só aparece com a autorização (opt-in) ativa confirmada no LcA-ERP**; revogou ou a ponte desligou, o score some da visão (sem número velho) e só o total de registros continua contando. Teste: `python3 scripts/teste_admin_geral.py`.

## Console ADM único e radar de empresas e pessoas físicas

O administrador tem **um console só**: `/static/admin.html`. Não existe segunda tela de console — o botão **Console ADM** do painel, o Cadastro do Cliente e as demais telas apontam todos para ele, e o ADM logado em `/entrar` é levado a ele. Nele ficam, em cards padronizados: Administrador Geral/Ecossistema, **Limpeza do EDRAS** (só master), **Confiabilidade do relatório 360°** (fila de validações aguardando o OK do dono), **Consultoria** (cadastro, carteira, cliente sem conta, mapa de oportunidades, sucessão e planejamento fiscal), **Relatórios exemplos** (Ouro/Prata/Bronze fictícios e rever comunicado), Visitas às páginas públicas, **Carteira de Empresas e Pessoas Físicas & Radar de Grandes Oportunidades**, Parceiros Pay/Investimentos, Ponte LcA-ERP, movimentações, base de conhecimento do bot, grupos, recuperação de senha e Dados da LcAdvisory. No topo, o botão **Limpar cache e atualizar** apaga só o cache local do site e recarrega sem deslogar.

**Radar:** empresas e pessoas físicas na mesma lista, com documento mascarado e KPIs separados (empresas cadastradas × conectadas à ponte × pessoas físicas). A lista é leve — não roda o diagnóstico pesado de todas as empresas para abrir — e o estado é honesto: carregando, erro com **Tentar de novo** (sem apagar a lista boa anterior) ou vazio real, nunca KPI zero falso. **Abrir 360°** (botão ou nome) abre a empresa ou a pessoa **na mesma aba, sem pop-up**, buscando só quem foi clicado (`GET /api/admin/empresa-360/<id>` ou `GET /api/admin/pessoa-fisica-360/<id>`), com o nome dela no título enquanto estiver dentro e **Voltar ao Console ADM** limpando a visão. Falha de diagnóstico de uma empresa vira linha “sem dados” sem esconder as outras.

## Ponte autorizada LcA-ERP → EDRAS 360°

Com autorização explícita da empresa, o consultor gera o diagnóstico EDRAS a partir do resumo financeiro/estoque do LcA-ERP — sem digitar dados e sem misturar empresas:

1. **A empresa autoriza no painel do LcA-ERP** pelo atalho **EDRAS 360°** no topo do menu (interruptor só do ADM, todos os segmentos; ligar abre o modal LGPD e aceitou fica verde) ou pelo cartão em Assinatura — mesma autorização, opt-in registrado e revogável a qualquer momento; desligar/revogar corta a leitura na hora. Sem autorização, o ERP recusa e nenhum dado sai de lá.
2. No console do administrador (`/static/admin.html`), card **"Ponte LcA-ERP — diagnóstico autorizado"**, o consultor informa o **código (número) da empresa no LcA-ERP** e clica em **Gerar diagnóstico**.
3. O servidor do EDRAS chama `GET {ERP_BASE_URL}/api/ponte-edras/diagnostico?empresa_id=<id>` com o header `X-Ponte-Secret` (segredo só de ambiente, nunca vai ao navegador) e monta o diagnóstico na hora: empresa, período, indicadores (faturamento, resultado, contas, estoque, vendas, clientes, pessoas e, conforme o segmento, logística e tesouraria em agregados sem dado pessoal), score e achados transparentes (margem, contas vencidas, estoque abaixo do mínimo, tendência de faturamento — cada achado mostra o desconto no score; sem dados, score nulo, nunca inventado).
4. A rota do EDRAS é `GET /api/ponte-erp/diagnostico?empresa_id=<id>` (`routes/routes_ponte_erp.py`), **restrita a consultor/admin** — nunca pública. Erros do ERP viram mensagem clara em português: sem autorização (a empresa precisa autorizar no painel do LcA-ERP), segredo inválido, ponte não configurada no ERP ou ERP inacessível.

**Pessoas no diagnóstico:** quando o resumo do ERP traz `pessoas` (vagas publicadas/abertas/não preenchidas, candidatos em processo e por etapa, banco de talentos, contratações, o índice "melhor empresa para se trabalhar" de clima/eNPS, a avaliação de pessoas AGP e a avaliação de liderança de supervisores/líderes), o card da ponte mostra a seção **Pessoas** — eNPS com o nº de respostas, ou **"sem dados"** quando não há pesquisa de clima registrada no ERP (índice nunca inventado); e a **AGP** com média geral de 1 a 5, distribuição das notas (1 a 5), nº de avaliados e período, ou **"sem dados"** quando não há avaliação AGP registrada; e a **avaliação de liderança** com média de 1 a 5, nº de avaliados, nº de respostas e período (só o agregado, sem autor nem dado pessoal), ou **"sem dados"** quando não há avaliação de liderança registrada — e os achados ganham a leitura de gente (vaga não preenchida em atenção, banco de talentos e contratações como positivos, faixa do eNPS: ≥50 excelente, 0–49 bom, <0 atenção; faixa da AGP e da liderança: média ≥4 alta/positiva, 3–3,99 intermediária, <3 baixa/atenção), sempre com **desconto 0**: pessoas não distorcem o score financeiro nem contam como sinal financeiro. Sem fonte de pessoas (`pessoas: null`/ausente), o achado diz "sem dados" sem penalizar; AGP ausente (ERP antigo), `sem_dados` ou bloco inválido (média fora de 1–5, tipos errados) também vira "sem dados — nenhuma avaliação AGP registrada; índice não inventado", sem quebrar o diagnóstico; liderança ausente (ERP antigo), `media: null` ou bloco inválido (média fora de 1–5, avaliados/respostas inválidos, período inválido) idem: "sem dados — nenhuma avaliação de liderança registrada; índice não inventado". Empresa vazia continua com score nulo, com os achados de pessoas ao lado. A resposta da rota traz `indicadores.pessoas` sanitizado (só os campos do contrato, números validados; AGP e liderança só com agregados, sem dado pessoal). O espelho é **exato**: média AGP/liderança e eNPS são exibidos como recebidos, sem arredondar (3,996 não vira 4 nem muda de faixa); bloco inválido/sem base (eNPS com 0 respostas, tipos errados, contagens negativas/fracionárias/absurdas, liderança com respostas < avaliados) vira "sem dados"; campo extra com autor/dado pessoal — inclusive dentro de `fonte`/etapa — é descartado e nunca exibido. Sem opt-in ou após revogação no ERP, a leitura é recusada (403 `sem_autorizacao`) sem número velho; o EDRAS não envia avaliação/pesquisa ao avaliado — só espelha o agregado autorizado. Rótulos da seção em PT/EN/ES.

**Retenção:** o resumo recebido do ERP (que já vem sem dados pessoais) é usado na hora para montar o diagnóstico e descartado — nenhum payload bruto nem relatório da ponte é persistido no banco do EDRAS. Só o metadado mínimo {data, código, nome, score} vai ao registro do Administrador Geral (acima), e o score só volta a ser exibido com o opt-in ativo.

**Relatório detalhado — movimentações do ERP:** no console ADM (`/static/admin.html`), card **"Relatório detalhado — movimentações do ERP"**, o administrador escolhe a **empresa vinculada** (mesmo vínculo empresa EDRAS ↔ código LcA-ERP do selo), o **dia** (padrão hoje) e carrega as movimentações daquele dia espelhadas do ERP: **hora (America/Sao_Paulo), pessoa, módulo, ação/descrição e valor quando houver**, com filtro por **pessoa** (lista das pessoas retornadas + busca por nome), filtro por **módulo** (lista dos módulos retornados), agrupamento por módulo ou por pessoa e **contagem por módulo e por pessoa no dia**. A rota do EDRAS é `GET /api/ponte-erp/movimentacoes?empresa_id=<id do EDRAS ou código do LcA-ERP>&data=YYYY-MM-DD` (`routes/routes_ponte_erp.py`, só admin): com o id do EDRAS ela resolve o código pelo vínculo existente (empresa sem vínculo = erro claro, sem chamar o ERP) e chama servidor a servidor `GET {ERP_BASE_URL}/api/ponte-edras/movimentacoes?empresa_id=<código ERP>&data=<data>` com o header `X-Ponte-Secret`, esperando `{sucesso, empresa, data, total, movimentacoes:[{quando, hora, pessoa, modulo, acao, descricao, valor}], fontes}`. Sem autorização da empresa no ERP a resposta é 403 e nada é exibido; ponte desligada/não configurada (401/503) e empresa sem vínculo viram mensagem clara em PT/EN/ES. É **espelho na hora, como o diagnóstico: nenhuma movimentação é gravada no banco do EDRAS** e nenhum dado é inventado (valor ausente aparece como "—").

**Espelho da base de conhecimento do bot do ERP:** no console ADM, card **"Base de conhecimento do bot"**, o administrador escolhe a **empresa vinculada** e busca na base de conhecimento do bot do LcA-ERP espelhada pela mesma ponte autorizada (segredo da ponte + opt-in da empresa, vínculo `ponte_erp_vinculos`): a rota `GET /api/ponte-erp/bot-conhecimento` lê do ERP servidor a servidor e mostra **só metadados e trechos sanitizados**, na hora — **nada é gravado no EDRAS e não há inclusão por aqui** (incluir/editar conhecimento continua só no console geral do LcA-ERP). Sem autorização/vínculo ou com a ponte desligada, mensagem clara em PT/EN/ES e nenhum conteúdo exibido.

**Parceiros e ecossistema LcAdvisory:** EDRAS 360° e LcA-ERP são produtos irmãos do ecossistema LcAdvisory (o ERP organiza a operação — validado no projeto piloto Assados Nobre — e o EDRAS transforma essa operação organizada em confiança de crédito). Bancos e parceiros consultam a posição do cliente pelo número da conta somente com **chave de integração válida**, recebendo só nível de confiança, score e fontes conectadas (sem valores financeiros nem documentos), com **auditoria de cada consulta** — ver "Consulta de parceiro" e "Segurança" abaixo. Sem preços nas superfícies públicas: condições são definidas com a equipe LcAdvisory.

**Configuração:** `PONTE_EDRAS_SECRET` (mesmo valor nos dois sistemas; sem ela, a ponte fica desligada com mensagem clara) e `ERP_BASE_URL` (opcional; padrão `https://assados.onrender.com`).

### Indicador de ecossistema (selo LcA Dash AI)

Selo pequeno no topo do portal do cliente (`/entrar`, logado) e no console do administrador (`/static/admin.html`):

- **Verde "LcA Dash AI — ecossistema ligado"** só quando a empresa vinculada autorizou a ponte no LcA-ERP e o servidor confirma esse estado.
- **Plano junto ao selo**: ao lado do selo aparece o plano da empresa vindo do servidor (`plano` na resposta de `GET /api/ponte-erp/ecossistema`, tabela `public.assinaturas`): "EDRAS 360° — 6 meses grátis, depois plano a definir com a equipe · trial · expira <data>", "· ativo · vence <data>", "Antecipado · ativo · vence <data>", "· aguardando pagamento", "· cancelado", "· vencido · venceu <data>" ou "Sem plano" quando não há assinatura — nenhuma data é inventada.
- **Vermelho "LcA EDRAS 360"** em qualquer outro caso: sem vínculo, não autorizado/revogado, assinatura cancelada, ponte não configurada, ERP fora do ar ou estado não confirmado. O selo nasce vermelho; verde nunca é presumido. O motivo aparece ao passar o mouse (PT/EN/ES onde há i18n).

Como funciona: no card da ponte do console, o admin vincula a empresa do EDRAS ao código dela no LcA-ERP (`GET/POST /api/ponte-erp/vinculo`, só admin; tabela `public.ponte_erp_vinculos` criada sozinha, DDL em `sql/10-ponte-erp-vinculos.sql`; um código do ERP só pertence a uma empresa do EDRAS). O cliente logado consulta só o estado da própria empresa em `GET /api/ponte-erp/ecossistema` (admin também pode conferir um código com `?erp_empresa_id=`). A consulta ao ERP é servidor a servidor, com o mesmo `PONTE_EDRAS_SECRET` e finalidade só de estado — `GET {ERP_BASE_URL}/api/ponte-edras/estado?empresa_id=<id>` com header `X-Ponte-Secret`, esperando `200 {"autorizado": true|false}` (403 = não autorizado/revogado, 404 = não encontrado, 401/503 = ponte não configurada). Nenhum dado financeiro é pedido para o selo, o segredo nunca vai ao navegador e cada leitura de estado fica registrada no log do servidor (código + resultado). Cache de 30s por empresa: revogação no ERP aparece no selo em até 30s.

## Operação por voz

Botão de microfone grande (canto inferior direito) no portal do cliente
(`/portal`), na área do cliente/admin (`/entrar`) e no console do
administrador (`/static/admin.html`), usando a Web Speech API do navegador
em pt-BR, com estado "Ouvindo…" visível. Sem suporte do navegador ou sem
permissão do microfone, o mesmo comando pode ser **digitado** no painel que
abre junto — o uso sem voz nunca trava.

Comandos (somente navegação e consulta):

- **Abrir seção pelo nome:** "abrir visão geral", "abrir carteira de
  empresas", "abrir portal", "abrir contrato" — ou só o nome da seção.
- **Buscar:** "buscar <nome da empresa>" preenche a busca da tela quando ela
  existe; senão localiza o texto na página e destaca.
- **Ler em voz alta:** "ler o resumo", "ler o diagnóstico", "ver pontuação"
  (speechSynthesis em pt-BR). "parar" interrompe a leitura e a escuta.
  Antes de executar, a voz confirma o comando ("Confirmado, vou verificar
  a pontuação.") e depois retorna o resultado falando pausadamente
  (rate lento, frases curtas). Toda leitura com número diz **de quê é e
  qual é o valor**, sempre os dois juntos — ex.: "A pontuação é do
  diagnóstico financeiro da empresa X. O score é 100 de 100.",
  "Faturamento do mês atual: 289 reais e 90 centavos.", "Margem: 100 por
  cento." Nunca número solto: R$, %, /, ·, — e datas são traduzidos para
  a fala (a tela mantém o formato visual).
- **Voltar / rolar:** "voltar", "descer", "subir". **"ajuda"** lista os
  comandos. Comando não entendido responde explicando e sugere exemplos.

Retornos de erro (sempre em português, na tela e falados, sem executar
ação errada): comando vazio/silêncio pede para repetir; ruído ou fala
incompreensível (confiança baixa) não executa nada e pede repetição;
comando desconhecido sugere exemplos; empresa/cliente não encontrado avisa
e indica a seção certa; várias correspondências listam opções numeradas
para escolher por número ou nome (ou "cancelar"); permissão de microfone
negada e navegador sem suporte oferecem o comando digitado; cancelar no
meio ("parar"/"cancelar"/botão) interrompe escuta e leitura; ação que grava
pede confirmação explícita — negada, cancela sem gravar; confirmada, a voz
só localiza o botão e o clique final é manual; rede fora avisa e mantém os
comandos locais (voltar, rolar, ler a tela) pelo campo digitado.

Limites e segurança:

- **Nenhuma escrita direta por voz:** salvar, excluir, aprovar, recusar,
  pagar, revogar, vincular e assinar nunca são executados por comando de
  voz; com confirmação explícita, a voz apenas localiza o botão na tela.
- **Privacidade:** o áudio não é gravado nem enviado ao servidor do EDRAS;
  quem reconhece a fala é o navegador, e o microfone só liga ao tocar no botão.
- **Suporte:** reconhecimento de fala funciona no Chrome/Edge (computador e
  Android) e no Safari recente; no Firefox e em alguns celulares não há
  reconhecimento — nesses casos vale o comando digitado. A leitura em voz
  alta depende das vozes instaladas no aparelho.
- Teste local: `node scripts/teste_voz.js` (parser, bloqueio de escrita e
  a matriz de erros acima).

## Conector para IAs e ferramentas

O cliente (ou o admin, para uma empresa) gera uma **chave de API própria** para uma ferramenta de IA/externa ler o diagnóstico e o relatório **da própria empresa** — somente leitura, nunca outra empresa, nunca senhas, CNPJ ou dados pessoais desnecessários. Guia completo em [`docs/CONECTOR_IA.md`](docs/CONECTOR_IA.md); OpenAPI público (sem segredo) em `GET /api/conector-ia/openapi.json`.

- **Onde gera:** no aplicativo (`/entrar`), **Configurações & BACEN → 7. Conector IA & Ferramentas**: nome do conector (pedido na criação), escopos e validade. A chave é **mostrada uma única vez**; no banco fica só o hash SHA-256 e um prefixo curto de identificação.
- **Escopos somente leitura:** `diagnostico:ler` (score, pilares, nível de confiança, problemas/ações) e `relatorio:ler` (diagnóstico + receita, lucro, e-CAC, Open Finance agregado e histórico). A empresa lida é sempre a dona da chave — parâmetro `empresa_id` na leitura é ignorado — e a resposta traz `dados_demonstracao` para a IA não tratar valor de demonstração como real.
- **Leitura pela ferramenta:** `GET /api/conector-ia/v1/quem-sou` (testa a chave), `GET /api/conector-ia/v1/diagnostico` e `GET /api/conector-ia/v1/relatorio` (período opcional `data_inicio`/`data_fim`), com header `X-API-Key` (ou `Authorization: Bearer`). Sem chave, inválida, revogada ou expirada = **401**; sem o escopo do endpoint = **403**; limite de 300 chamadas/minuto por chave = **429**.
- **Revogar conectores (efeito imediato):** a tela **lista cada conector** (nome, escopos, criado em, último uso e estado ativa/revogada/expirada) com botão **Revogar** individual — as outras chaves seguem funcionando — e **Revogar todos**, que corta todas as ativas da empresa de uma vez. A próxima chamada com chave revogada já recebe **401**.
- **Auditoria:** uso e gestão ficam em `public.conector_ia_auditoria` (quando, conector, endpoint/escopo, resultado e **quem criou/revogou — um ou todos**), visível na tela e em `GET /api/conector-ia/auditoria`. A chave nunca é registrada; tentativas com chave inexistente vão só para o log do servidor.
- **Acesso por funcionário:** admin e o responsável da empresa (`ADMIN_CLIENTE`) têm acesso total; outro usuário da empresa (ex.: `GESTOR`) só acessa se o responsável liberar o usuário dele na tela (**Acesso de funcionários ao conector**) ou via `POST /api/conector-ia/usuarios/<id>/liberacao` — permissões individuais `pode_gerar`/`pode_usar`/`pode_ler`/`pode_revogar`/`pode_revogar_todas`/`pode_webhooks` e `escopos_teto` (teto de escopos). Sem liberação ativa, toda rota de gestão responde **403** (checado no servidor a cada chamada); gerar/usar acima do teto = 403; funcionário só vê/revoga os conectores dele e nunca libera ninguém. **Revogar a liberação corta na hora e revoga as chaves e os webhooks ativos daquele usuário junto (entregas pendentes canceladas).** Liberar/atualizar/revogar usuário e gerar/usar/revogar chave ficam na auditoria (quem/quando/alvo, nunca a chave). Limite atual: ainda não há cadastro de funcionário novo no EDRAS — a liberação vale para os usuários já existentes da empresa.
- **Gestão pela API** (sessão logada, nunca a chave de API): `POST/GET /api/conector-ia/chaves`, `POST /api/conector-ia/chaves/<id>/revogar`, `POST /api/conector-ia/chaves/revogar-todas`, `GET /api/conector-ia/meu-acesso`, `GET /api/conector-ia/usuarios`, `POST /api/conector-ia/usuarios/<id>/liberacao[/revogar]`. Cliente só gerencia a própria empresa; admin pode indicar `empresa_id`. Limites: até 10 conectores ativos por empresa, validade de 1 a 730 dias (padrão 365).
- **Persistência:** tabelas `public.conector_ia_chaves`, `public.conector_ia_auditoria`, `public.conector_ia_liberacoes`, `public.conector_ia_webhooks` e `public.conector_ia_webhook_entregas` criadas sozinhas na primeira utilização (DDL em `sql/11-conector-ia.sql`), sem migração manual e sem nenhuma variável de ambiente nova — segredos do sistema não são usados nem expostos pelo conector.
- **Webhooks de saída (ativos):** na mesma tela (**Webhooks de saída**) o responsável/admin — ou funcionário com `pode_webhooks` — cadastra uma URL **HTTPS pública** (nome + eventos) e recebe o **segredo uma única vez** (no banco, só o hash). Eventos reais: `diagnostico.gerado` (recalcular 360), `assinatura.vencendo` (≤7 dias) e `assinatura.vencida` (varredura periódica com dedup), mais `webhook.teste` pela rota de teste; payload mínimo, sem dado pessoal. Cada entrega vai assinada com **HMAC-SHA256** (header `X-EDRAS-Assinatura: t=<timestamp>,v1=<hmac de "<timestamp>.<corpo>" com a chave SHA256(segredo)>` — verificação documentada em `docs/CONECTOR_IA.md`), por **fila persistida com retry/backoff** (teto de 5 tentativas, estado por entrega) e **anti-SSRF** (só HTTPS 443 público, DNS validado no cadastro e na entrega, conexão pinada no IP validado, redirect não seguido, timeout curto). A lista mostra nome, URL mascarada, eventos, criado, último envio e estado; **revogar um/todos cancela as entregas pendentes na hora**.

## Recuperação de senha

Recuperação mediada pelo administrador (`routes/routes_recuperacao.py`): o cliente solicita, o admin gera uma **senha temporária de uso único, válida por 24h**, mostrada uma única vez ao admin para repassar ao cliente, que é obrigado a trocá-la no primeiro acesso. A tabela de recuperação se cria sozinha na primeira utilização.

## Verificação em 2 etapas (2FA)

Na tela `/seguranca` (link **Segurança (2 etapas)** no topo do aplicativo e no console do administrador), cada usuário — cliente ou admin — ativa a verificação em 2 etapas na própria conta: confirma a senha, lê o **QR Code** (gerado no servidor como SVG, sem binário no repositório e sem enviar o segredo para fora) com o aplicativo autenticador ou digita a chave manual, e confirma com o código de 6 dígitos. Os **códigos de recuperação** de uso único aparecem uma vez e ficam guardados só como hash. Quem não ativar entra como hoje.

No login (`/api/login` e `/api/saas/login`), senha correta de quem ativou **não cria sessão nem token**: nasce um desafio pendente (10 minutos) e a tela pede o código — aplicativo autenticador (TOTP), **código por e-mail** (só quando o SMTP do ambiente está configurado e o método está ligado na conta; sem SMTP a opção aparece indisponível com o motivo, nunca finge envio) ou código de recuperação. Código errado, expirado ou já usado é recusado; 5 erros bloqueiam a 2ª etapa por 15 minutos; a sessão só nasce após a 2ª etapa. **Desativar** e gerar novos códigos de recuperação exigem senha + código atual.

O administrador da empresa pode **exigir** a verificação em 2 etapas dos usuários/funcionários, com prazo (0–90 dias) e aviso: antes do prazo é aviso ao entrar; vencido, quem não ativou entra em sessão restrita à tela de ativação (conduz a ativar, sem trancar fora). O segredo do autenticador fica cifrado no banco (chave de `DOIS_FATORES_CHAVE_CIFRA` quando definida, senão da `SECRET_KEY`); auditoria de ativar/desativar/falhas/recuperação/exigência em tabelas próprias criadas sozinhas no primeiro uso (`sql/13-dois-fatores.sql` tem o mesmo DDL). Detalhes em `docs/DOIS_FATORES.md`; teste local `python3 scripts/teste_dois_fatores.py`.

## Relatório 360° e confiabilidade — Bronze / Prata / Ouro

O relatório final do cliente é completo: rating estimado, capacidade de pagamento, sucessão patrimonial, estimativa de lucro, gráficos das contas, planejamento financeiro existente, planejamento fiscal calculado, meta profissional e as demais seções reais da empresa/pessoa — com o **nome de quem está dentro no título**, moldura/cabeçalho, **medalha do nível de confiabilidade no topo** e marca d'água atrás com o carimbo de autenticidade da LcAdvisory (selo circular, sem fundo branco, sem cobrir o texto). Na última página, **“Itens levados em consideração para a confiabilidade do relatório”** explica nível, critério, itens considerados/não considerados, validação e protocolo; logo abaixo do rating estimado e também na última página, **“Itens levados em consideração para a análise de rating”**. Quando não há item/dado, o relatório escreve que não tem/sem dados suficientes — **rating, lucro, capacidade e gráfico nunca são inventados**, e o relatório real nasce neutro no carregamento, sem valor de modelo nem por um instante.

O nível mede o quanto o cliente comprovou, calculado das fontes reais (regras em `services/confiabilidade_relatorio.py` e `services/nivel_confianca.py`), nunca escolhido manualmente:

| Nível | O que significa |
| --- | --- |
| **Bronze** | Relatório simples, sem conexões comprovadas — a confirmar. É o nível de quem cadastrou pouco ou nada, e o nível efetivo de todo mundo até validar uma elevação. |
| **Prata** | Fontes parciais comprovadas, como extrato bancário conectado/comprovado ou investimentos comprovados. |
| **Ouro** | Comprovações completas: extrato bancário, Imposto de Renda, investimentos, relatórios/planejamento conectados e patrimônio comprovado (imóvel ou veículo); recebíveis comprovados entram detalhados quando existirem. No Ouro validado, cópias dos documentos anexados vão dentro do relatório. |

**Elevação só vale com termo LGPD novo + validação do dono.** Quando as fontes sobem o nível calculado, o cliente precisa aceitar um **termo LGPD novo autorizando a consulta dos dados por terceiros** naquela elevação (mesmo já tendo autorizado antes; aceite registrado com data/hora, versão e protocolo) e a elevação entra na **fila de validações do Console ADM**: Prata/Ouro só viram nível efetivo depois do OK do administrador; antes disso o relatório mostra o nível efetivo anterior com a pendência, sem selo falso. Recusa exige motivo, mantém o nível anterior e mostra o que corrigir. Quem antes aparecia Prata/Ouro automaticamente fica **Bronze efetivo** até termo + validação. Consentimento de diagnóstico não autoriza oferta/consulta fora do termo da elevação.

- **Relatórios exemplos:** menu **Relatórios exemplos** para administrador e usuário/cliente, com três relatórios completos **fictícios** marcados como exemplo (Ouro, Prata e Bronze), no mesmo padrão do relatório real, abrindo na tela com opção de imprimir e voltar ao relatório real. Só demonstração: o endpoint (`GET /api/confiabilidade/exemplos`) não lê nem grava banco, não mistura com dado real e parceiro recebe 403.
- **Comunicado de primeiro acesso:** no primeiro acesso do usuário/cliente, abre o comunicado explicando o que é o EDRAS, para que serve, os benefícios e o significado de Bronze/Prata/Ouro, com botões **Entendi, fechar** e **Ver Relatórios exemplos**. O fechamento é registrado por usuário no servidor; fechou, não aparece de novo para aquele usuário. Pode rever em Relatórios exemplos → **Rever comunicado de boas-vindas**.
- **Impressão:** fonte menor e legível, tudo dentro das margens da página, quebra de página limpa (título não separa do conteúdo, última página de confiabilidade inteira) e opção **Compacto / Normal / Grande** lembrada no aparelho, aplicada antes de imprimir/exportar. Nome, medalha e marca d'água acompanham as páginas sem cobrir o texto. Na impressão sai só o dossiê (o card de resumo do topo da tela não imprime), com **número/protocolo persistido do relatório e QR Code de verificação** no cabeçalho e número no rodapé das páginas: reimprimir o mesmo relatório reutiliza o mesmo número, e o QR aponta para `/verificar-relatorio/<numero>`, que confirma número, empresa mascarada, data e nível sem abrir o relatório de ninguém e sem dado do cliente na URL.
- **Onde aparece:** relatório 360 do cliente, carteira/radar do ADM e portal do cliente, sempre com o nível **efetivo** (validado), nunca só o calculado.
- **Consulta de parceiro (banco):** o cliente baixa o relatório e o encaminha ao banco com o seu **número da conta** — o identificador da conta dele no EDRAS (`empresa_id`, campo `numero_conta` do relatório). O banco parceiro consulta a posição em `GET /api/parceiro/cliente/<numero>` e recebe só o nível de confiança, o score e quais fontes estão conectadas — sem valores financeiros ou documentos. A consulta **exige chave de integração do parceiro** (`EDRAS_PARCEIRO_API_KEYS`, só por ambiente): sem chave ou com chave inválida responde 401, sem configuração responde 503, há teto de consultas por IP e **cada consulta é registrada em auditoria** (`parceiro_consultas_auditoria`) antes de entregar qualquer dado.

## Aplicativo instalável no celular (PWA)

O EDRAS 360° é um aplicativo instalável (PWA), sem loja de aplicativos:
abra https://sistemaedras.onrender.com no celular e toque em **Instalar
aplicativo** (Android/Chrome) ou em Compartilhar → Adicionar à Tela de
Início (iPhone). O ícone é o **escudo LC dourado**; o selo de
autenticidade fica no site, no diagnóstico e no termo como carimbo. O
app abre direto na tela de entrada, com a sessão existente.

- Manifesto em `/manifest.webmanifest`, service worker em `/sw.js` com
  cache só de app shell/estáticos — **API e dados de empresa nunca são
  cacheados**; sem conexão, tela offline clara em português.
- **Termo de adesão na instalação**: na primeira abertura do app
  instalado aparece o termo (versão 1.0) com caixa **"Li e concordo"**
  obrigatória; sem aceite não entra no app. O aceite é registrado
  (quem/quando/versão) quando o usuário está logado, via
  `POST /api/termo-adesao/aceite` (tabela `termo_adesao_aceites`, criada
  sozinha); mudança de versão pede novo aceite. No navegador comum nada
  muda. Termo acessível em `/termo-adesao`.

## Estrutura do repositório

O `app.py` fica na raiz e o Render sobe com gunicorn. Os módulos Python ficam em pacotes (`routes/`, `models/`, `services/`, `scripts/`) e o `app.py` importa os blueprints pelos pacotes.

```
.
├── app.py                    # Aplicação Flask: rotas /, /site, /entrar, /contrato-adesao, /health, /api/login
├── routes/                   # APIs REST (pacote)
│   ├── routes_consultoria.py # APIs de Consultoria 360° (diagnóstico, indicadores, plano de ação)
│   ├── routes_planejamento.py # Cadastro do Cliente, sucessão, planejamento fiscal, leads e contrato
│   ├── routes_saas.py        # Planos, registro, sessão e pagamento (Pix Automático e Antecipado)
│   ├── routes_configuracoes.py # Dados da LcAdvisory configuráveis no admin (CNPJ e links)
│   ├── routes_recuperacao.py # Recuperação de senha mediada pelo admin
│   ├── routes_conector_ia.py # Conector para IAs/ferramentas (chave por empresa/usuário, liberação por funcionário, revogar um/todos, webhooks HMAC anti-SSRF com fila/retry, auditoria)
│   ├── routes_whatsapp.py    # Bot de WhatsApp operacional (webhook e qualificação de lead)
│   ├── routes_notificacoes.py # Configuração de notificações (tela e APIs, exigem login)
│   ├── routes_admin_geral.py # Administrador Geral / Ecossistema, radar, Abrir 360° e limpeza (só admin/master)
│   ├── routes_confiabilidade.py # Relatório 360°, confiabilidade Bronze/Prata/Ouro, exemplos e comunicado
│   ├── routes_lgpd.py        # Aceite LGPD e consentimento de ofertas (só a própria empresa registra/revoga)
│   ├── routes_parceiros.py   # Parceiros Pay e Investimentos/Corretores com minimização LGPD
│   ├── routes_ponte_erp.py   # Ponte autorizada com o LcA-ERP (diagnóstico, movimentações, selo, grupos, bot)
│   ├── routes_visitas.py     # Contador privado de visitas às páginas públicas
│   └── routes_dois_fatores.py # Verificação em 2 etapas (tela /seguranca, desafio no login, exigência)
├── models/                   # Modelos SQLAlchemy legados (só scripts de manutenção)
│   └── models.py             # Empresa, Usuario, Plano, Assinatura (scripts/init_db e create_superadmin)
├── services/                 # Serviços (pacote)
│   ├── saas.py               # Catálogo de planos (EDRAS360, ANTECIPADO)
│   ├── pix_automatico.py     # Pix Automático e pagamento Pix único via provedor de pagamento
│   ├── validacao.py          # Validação estrita das superfícies públicas (tipos, documento, LGPD)
│   ├── notificacoes.py       # Preferências, opt-in, envio e auditoria de notificações
│   ├── confiabilidade_relatorio.py # Nível Bronze/Prata/Ouro, termo da elevação, fila de validação, exemplos
│   ├── nivel_confianca.py    # Sinais reais do nível de confiança a partir das fontes conectadas
│   ├── bootstrap_admin.py    # Bootstrap do administrador por variáveis de ambiente (sem senha padrão)
│   ├── login_seguranca.py    # Limite de tentativas e bloqueio temporário do login
│   ├── reforma_tributaria.py # Normativa IBS/CBS e antiga (mesma tabela de categorias do LcA-ERP)
│   ├── dois_fatores.py       # Núcleo puro do 2FA: TOTP, cifra do segredo, recuperação, QR em SVG
│   ├── eventos.py            # Eventos pub/sub em processo (puro/testado, ainda não ligado a fluxo)
│   └── etl.py                # ETL puro extrair→transformar→carregar (testado, ainda não ligado a fluxo)
├── scripts/                  # Manutenção e testes (pacote; testes: python3 scripts/teste_*.py, ver “Testes”)
│   ├── seed_cerebro_edras.py # Seed do "cérebro" EDRAS
│   ├── init_db.py            # Criação inicial do banco
│   └── create_superadmin.py  # Criação interativa do superadmin (pede nome, e-mail e senha)
├── render.yaml               # Serviço sistema-edras-360 no Render (start com gunicorn)
├── requirements.txt
├── .env.example              # Nomes das variáveis (valores reais só no ambiente)
├── sql/                      # Migrações do Supabase (ver ordem abaixo)
├── static/                   # Páginas e i18n.js (dicionário PT/EN/ES)
└── docs/                     # Documentação
    ├── ARQUITETURA.md            # Mapa honesto de tecnologias: já tinha / adicionado / caminho futuro
    ├── APIS.md                   # Catálogo das rotas reais (136 caminhos, gerado do código)
    ├── WHATSAPP_BOT.md           # Bot de WhatsApp: roteiro, webhook e checklist da Meta
    ├── NOTIFICACOES.md           # Notificações: canais, eventos, opt-in e configuração de envio
    ├── DOIS_FATORES.md           # Verificação em 2 etapas: ativação, login, exigência e ambiente
    ├── DEPLOY_RENDER_SUPABASE.md
    ├── MIGRACAO_SUPABASE_PAGAMENTO.md
    ├── SECURITY.md
    ├── CONTRATO_ADESAO_EDRAS360.md   # Contrato de Adesão (minuta — revisar com advogado antes do uso em produção)
    └── governanca_macro.html # Trecho HTML do módulo de Governança Macro (fragmento para embutir)
```

### `sql/` — migrações (rodar no SQL Editor do Supabase, nesta ordem)

1. `sql/01-cadastro-sucessao-fiscal.sql` — 12 tabelas do cadastro, sucessão, planejamento fiscal e leads.
2. `sql/02-lead-completo.sql` — coluna `leads_site.dados_completos` (JSONB) do cadastro completo do site.
3. `sql/03-corrige-colunas-500.sql` — correção das colunas do resumo 360.
4. `sql/04-plano-assinatura-pix.sql` — planos, assinaturas e autorizações do Pix Automático.
5. `sql/05-renomeia-colunas-psp.sql` — renomeia as colunas do provedor de pagamento (`mp_*` → `psp_*`).
6. `sql/06-recuperacao-senha.sql` e `sql/06-usuarios-colunas-faltantes.sql` — recuperação de senha e colunas de usuários.
7. `sql/07-configuracoes-sistema.sql` — tabela dos campos configuráveis da LcAdvisory.
8. `sql/08-pagamentos-antecipado.sql` — pagamentos da Compra Antecipada.
9. `sql/09-whatsapp-conversas.sql` — conversas do bot de WhatsApp.
10. `sql/10-ponte-erp-vinculos.sql` — vínculos da ponte LcA-ERP → EDRAS.
11. `sql/11-conector-ia.sql` — chaves, liberações, webhooks e auditoria do conector para IAs (também se criam sozinhos no primeiro uso).
12. `sql/12-notificacoes.sql` — preferências e registros de notificações (também se criam sozinhos no primeiro uso).
13. `sql/13-dois-fatores.sql` — verificação em 2 etapas: segredo cifrado, recuperação (hash), desafios, exigências e auditoria (também se criam sozinhos no primeiro uso).
14. `sql/14-parceiro-consultas-auditoria.sql` — auditoria das consultas de parceiro pelo número da conta.
15. `sql/15-reforma-tributaria.sql` — colunas da Reforma Tributária IBS/CBS (CNAE, regime e chave de normativa; o servidor também cria na hora).
16. `sql/16-confiabilidade-relatorio.sql` — confiabilidade do relatório: elevações, termo LGPD da elevação, validação do administrador e comunicado de primeiro acesso.
17. `sql/17-apie-perfil.sql` — APIE (Análise do Perfil do Investidor Empresário): respostas, resultado, validade de 2 anos e histórico.

Várias tabelas também se criam sozinhas na primeira utilização (configurações, recuperação), tolerando a janela entre deploy e migração.

### `static/` — páginas principais

- `site.html` — site público (rotas `/` e `/site`). Logo LC e foto do consultor embutidas como data URI. No topo: botões **Entrar no EDRAS 360** e **Minha conta**, que abrem o login já com o perfil selecionado, botão de WhatsApp e seletor de idioma.
- `index.html` — login e aplicativo (rota `/entrar`). O fundo da tela de login usa a cor do site (`#070a12`).
- `contrato-adesao.html` — contrato para assinatura digital (rota `/contrato-adesao`).
- `seguranca.html` — verificação em 2 etapas (rota `/seguranca`); `notificacoes.html` — notificações (rota `/notificacoes`).
- `admin.html` — **Console ADM único** do administrador (Administrador Geral, Limpeza, Consultoria/Cadastro, Visitas, Carteira de Empresas e Pessoas Físicas & Radar de Grandes Oportunidades com filtro/KPIs separados (empresas cadastradas x conectadas à ponte, estado carregando/erro/vazio honesto), Parceiros Pay/Investimentos, Ponte, Movimentações, Base do bot, Grupos, Recuperação de senha e Dados LcAdvisory); `portal.html` — portal do cliente; `sucessao-patrimonial.html` — sucessão; `planejamento-fiscal.html` — planejamento fiscal. Não existe segunda tela de console: o botão **Console ADM** do painel, o Cadastro e as demais telas apontam todos para `/static/admin.html`, e o ADM logado em `/entrar` é levado a ele. A inspeção sai do console por **Abrir 360°**, na mesma aba e sem pop-up: empresa → `/entrar?inspecionar_empresa_id=<id>` e pessoa física → `/entrar?inspecionar_cliente_id=<id>` (só o id na URL; documento mascarado no radar; dados vêm autenticados de `GET /api/admin/empresa-360/<id>` ou `GET /api/admin/pessoa-fisica-360/<id>`, buscando só quem foi clicado — nunca a carteira inteira). Falha de diagnóstico de uma empresa não esconde as outras nem inventa valor; PF com/sem conta e com/sem empresa aparece no radar e abre o 360° com os dados reais dela ou “sem dados suficientes”. Carregando sempre termina em sucesso, erro claro com **Tentar de novo**/**Voltar ao Console ADM** ou timeout; API/HTML vão `no-store`, JS/CSS revalidam e o service worker é rede-primeiro (offline mantido). Dentro da empresa/pessoa o nome dela fica no título e **Voltar ao Console ADM** retorna à tela única.
- `cadastro-cliente.html` — Cadastro do Cliente, Carteira de Clientes, cliente sem conta e mapa de oportunidades (volta ao Console ADM único).
- `limpar-cache.js` — botão **Limpar cache e atualizar**: apaga só o cache local do site e o service worker antigo, sem tocar em sessão/dado do servidor.
- `i18n.js` — dicionário e seletor de idiomas PT/EN/ES; `layout.css` — layout compartilhado das telas; `voz.js` — operação por voz; `pwa.js`/`sw.js` — aplicativo instalável e cache só de estáticos.

## Como rodar localmente

```bash
pip install -r requirements.txt
cp .env.example .env        # preencha DATABASE_URL e SECRET_KEY
python -m scripts.init_db
python -m scripts.create_superadmin # cria o superadmin (não há senha padrão)
python app.py               # abre em http://localhost:10000 (só para teste local)
```

## Testes

Suíte local sem banco real (cursor fake em memória onde precisa), com as dependências instaladas (`pip install -r requirements.txt`, de preferência num venv): cada arquivo `scripts/teste_*.py` roda sozinho e sai com erro se algo falhar — por exemplo `python3 scripts/teste_confiabilidade_relatorio.py`, `python3 scripts/teste_console_adm_unico.py`, `python3 scripts/teste_carteira_pf_radar.py`, `python3 scripts/teste_limpeza_edras.py` e `python3 scripts/teste_layout.py`. Para rodar todos de uma vez:

```bash
for f in scripts/teste_*.py; do python3 "$f" || exit 1; done
node scripts/teste_voz.js   # operação por voz (parser, bloqueio de escrita e matriz de erros)
```

Teste verde de script não substitui a conferência logada na tela: função nova só fecha depois de abrir o caminho real (console, radar, Abrir 360°, exemplos, impressão) como o usuário abre.

## Variáveis de ambiente

Só os **nomes** — os valores vivem no painel do Render (e no `.env` local, fora do repositório):

| Variável | Para quê |
| --- | --- |
| `DATABASE_URL` | Conexão com o Supabase/PostgreSQL |
| `SECRET_KEY` | Chave de sessão do Flask |
| `PAGAMENTO_PROVIDER` | Provedor de pagamento ativo |
| `PAGAMENTO_ACCESS_TOKEN` | Credencial do provedor de pagamento |
| `PAGAMENTO_WEBHOOK_SECRET` | Segredo de assinatura dos webhooks de pagamento |
| `WHATSAPP_VERIFY_TOKEN` | Verificação do webhook na Meta |
| `WHATSAPP_APP_SECRET` | Segredo do app WhatsApp (assinatura do webhook) |
| `WHATSAPP_ACCESS_TOKEN` | Token permanente do bot |
| `WHATSAPP_PHONE_NUMBER_ID` | ID do número Business na Meta |
| `WHATSAPP_ADMIN_PHONE` | Celular do consultor que recebe o aviso de lead |
| `WHATSAPP_ADMIN_TEMPLATE` | Template aprovado do aviso de lead |
| `WHATSAPP_ADMIN_TEMPLATE_LANG` | Idioma do template (pt_BR) |
| `WHATSAPP_API_VERSION` | Versão da API da Meta (opcional) |
| `SMTP_HOST` · `SMTP_PORT` · `SMTP_USER` · `SMTP_PASS` · `SMTP_FROM` | Envio de e-mail das notificações (sem eles, a tentativa fica registrada como não enviada) |
| `WHATSAPP_NOTIFICACAO_TEMPLATE` · `WHATSAPP_NOTIFICACAO_TEMPLATE_LANG` | Template aprovado das notificações por WhatsApp (título e mensagem) |
| `PONTE_EDRAS_SECRET` | Segredo da ponte LcA-ERP → EDRAS (mesmo valor nos dois sistemas) |
| `ERP_BASE_URL` | Endereço do LcA-ERP para a ponte (opcional; padrão `https://assados.onrender.com`) |
| `ADMIN_BOOTSTRAP_EMAIL` | E-mail do administrador criado/resetado na subida (só junto com a senha abaixo) |
| `ADMIN_BOOTSTRAP_SENHA` | Senha forte (12+) do bootstrap do admin — **apagar do Render depois de entrar** |
| `DOIS_FATORES_CHAVE_CIFRA` | Chave de cifra do segredo 2FA (opcional; sem ela usa a `SECRET_KEY`. Definir antes das ativações e não trocar depois) |
| `EDRAS_PARCEIRO_API_KEYS` | Chaves de integração dos parceiros que consultam a posição pelo número da conta (sem ela, a consulta responde 503) |
| `ALLOWED_ORIGINS` | Origens liberadas no CORS (opcional; padrão restrito) |
| `APP_BASE_URL` | Endereço público do próprio EDRAS para links internos (opcional) |

**Bootstrap do administrador:** se não houver admin válido (o superadmin não tem senha padrão), defina `ADMIN_BOOTSTRAP_EMAIL` e `ADMIN_BOOTSTRAP_SENHA` (12+ caracteres) no ambiente e reinicie o serviço: na subida, o sistema cria ou reseta o usuário SUPERADMIN com esse e-mail e senha (idempotente, senha nunca logada, sem endpoint público). Entre no painel e **apague `ADMIN_BOOTSTRAP_SENHA` do Render** — enquanto ela existir, cada restart reaplica essa senha. Sem as variáveis, nada acontece.

## Deploy no Render

O serviço `sistema-edras-360` faz deploy automático a partir da branch `main`. Em produção o start é com **gunicorn** (definido no `render.yaml`):

```bash
gunicorn --workers 2 --threads 4 --timeout 120 --bind 0.0.0.0:$PORT app:app
```

Se o Start Command do painel do Render estiver diferente (por exemplo `python app.py`, servidor de desenvolvimento), ele sobrescreve o `render.yaml` — deixe o painel com o comando acima. Detalhes em `docs/DEPLOY_RENDER_SUPABASE.md`.

## LGPD e contrato de adesão

- O cadastro do site exige o aceite do termo LGPD (Lei nº 13.709/2018) — só o booleano `true` vale; qualquer outra coisa é recusada sem gravar. Os dados servem apenas para preparar o relatório EDRAS 360° e para o contato da equipe — sem venda ou compartilhamento com terceiros sem autorização.
- Após o cadastro, o usuário assina o **Contrato de Adesão** em `/contrato-adesao`: assinatura desenhada, digitada ou foto da assinatura física, com aceite LGPD obrigatório e documento validado no servidor. Cada assinatura gera um **protocolo** (`EDRAS-AAAAMMDD-<lead>-<seq>`) e um **hash SHA-256** de integridade, gravados em `leads_site.dados_completos.contrato_adesao`; reassinar preserva o histórico. A página também permite imprimir a via do contrato.
- O texto integral do contrato está em `docs/CONTRATO_ADESAO_EDRAS360.md` — pautado no Código Civil (arts. 423 e 424), na LGPD, no Marco Civil da Internet e na legislação de assinatura eletrônica (MP nº 2.200-2/2001 e Lei nº 14.063/2020). É uma **minuta: revise com um advogado antes do uso em produção** e preencha os campos `[PREENCHER]` (endereço e cidade do foro da LcAdvisory; o CNPJ pode ser preenchido no admin).

## Segurança — 25 mecanismos

Política completa em [`SECURITY.md`](SECURITY.md) (versão 1.0.x em produção, reporte responsável privado — não abra issue pública com vulnerabilidade). Em alto nível, são **25 mecanismos** trabalhando juntos:

1. **Senhas só como hash forte** (scrypt, padrão Werkzeug/Flask) — nunca em texto puro.
2. **Login sem revelar o campo errado**: usuário inexistente, conta inativa e senha incorreta retornam o mesmo erro genérico, com hash fictício anti-enumeração.
3. **Limite de tentativas no login por senha** por IP e por conta, com bloqueio temporário (429) após falhas repetidas.
4. **Sessão protegida**: cookie `httpOnly` e `Secure` em produção (`SameSite=None` para o login valer no EDRAS embutido no dashboard do ERP do Master, com trava CSRF por origem recusando escrita de site estranho).
5. **Token de acesso opaco e revogável** no logout.
6. **Papéis conferidos no servidor** (administrador × cliente), não pela tela.
7. **Papel padrão mínimo**: usuário sem papel registrado entra como cliente, **nunca** como administrador.
8. **Isolamento por empresa**: consultas filtradas pela empresa da sessão, sem misturar empresas.
9. **Verificação em 2 etapas (2FA)** por aplicativo autenticador (TOTP) — ver `docs/DOIS_FATORES.md`.
10. **Códigos de recuperação de uso único guardados como hash**, bloqueio após erros repetidos e opção de a empresa exigir 2FA da equipe.
11. **Confirmação de senha do administrador** conferida no servidor em ações sensíveis (converter lead, enviar/retirar cliente de carteira, excluir carteira) — senha errada não grava nada.
12. **Recuperação de senha mediada** pelo admin, com senha temporária de uso único e troca obrigatória no primeiro acesso.
13. **Sem senha padrão de superadmin**: crie uma senha forte e exclusiva com `python -m scripts.create_superadmin` (mínimo de 12 caracteres recomendado).
14. **`SECRET_KEY` obrigatória, sem valor padrão no código**: sem ela no ambiente, o sistema não sobe (falha fechado, com mensagem clara no log).
15. **Segredos só por variáveis de ambiente** (`.env` fora do repositório — nunca commite o `.env`).
16. **CORS restrito** a origens explicitamente liberadas.
17. **Webhooks de pagamento com assinatura HMAC-SHA256** verificada antes de qualquer processamento, e status confirmado na origem.
18. **Ponte com o LcA-ERP autenticada e com autorização da empresa** (opt-in ativo e revogável, segredo só no servidor): diagnóstico, movimentações e base de conhecimento do bot são espelho na hora, **sem gravar cópia no EDRAS**.
19. **Chaves de integração por empresa guardadas como hash**, com escopos somente leitura, expiração, revogação e limite de chamadas.
20. **Consulta de parceiro autenticada**: posição do cliente pelo número da conta só com chave de integração válida (401 sem chave/inválida, 503 não configurada, teto por IP).
21. **Auditoria** de consultas de parceiro, eventos de 2FA, integrações e ações administrativas relevantes.
22. **Consultas parametrizadas** ao banco e **validação estrita de entrada**, recusando dado inválido sem gravar.
23. **LGPD**: aceite de termo e contrato de adesão eletrônico com registro de quem aceitou, quando e qual versão, e hash de integridade do aceite. O aceite da aba **Termo & Auditoria LGPD** (`GET`/`POST /api/lgpd/aceite`) só pode ser dado ou revogado pela **própria empresa, na conta dela** (`ADMIN_CLIENTE`/`CLIENTE`, empresa sempre da sessão): o administrador inspecionando uma empresa vê o status e o log de auditoria em **somente leitura** (tela desabilitada com aviso) e a rota recusa o registro/revogação dele com 403, mesmo chamando direto. O registro é real no servidor (protocolo = hash do registro), com leitura de volta antes de confirmar. Teste de mesa em `scripts/teste_lgpd_aceite.py`. A mesma regra vale para o **consentimento de ofertas de parceiros** (`GET`/`POST /api/lgpd/ofertas`, bloco na aba Termo & Auditoria LGPD): só a própria empresa registra/revoga (cadastro localizado pela sessão, protocolo hash, leitura de volta, revogar trava o parceiro na hora); o ADM vê o status em somente leitura (aba e card de parceiros) e a rota antiga `POST /api/parceiros/clientes/<id>/consentimento` recusa qualquer registro/revogação com 403, mesmo chamando direto. Consentimento já gravado continua valendo na carteira. Teste de mesa em `scripts/teste_lgpd_ofertas.py`. O **rodapé LGPD do relatório/exportação** só afirma consentimento expresso com o protocolo real do aceite ativo gravado; sem aceite, revogado ou com a consulta indisponível, ele diz que não há aceite registrado/não afirma consentimento — nenhum protocolo fixo.
24. **Cabeçalhos de segurança**: CSP com `frame-ancestors` só para a própria origem e `https://assados.onrender.com` (nenhum outro site emoldura o EDRAS), HSTS em HTTPS, `X-Content-Type-Options: nosniff`, `Referrer-Policy` e `Permissions-Policy`.
25. **Erros internos sem detalhe ao usuário** (resposta 500 genérica; o detalhe fica só no log do servidor) e **HTTPS** no ambiente oficial de hospedagem.

## Parceiros Pay e Investimentos / Corretores

Área de parceiros espelhando o LcA-ERP: o administrador cria o parceiro **Pay** (adquirente/maquininha) ou **Investimentos** (previdência, seguro de vida, corretor parceiro) com usuário próprio, escolhe a carteira **somente de clientes que permitiram ofertas (LGPD)** e libera a carteira após a compra com a senha do administrador. A leitura do card no Console ADM é somente leitura (sem DDL a cada abertura; tabela ainda ausente = lista vazia honesta, falha = 503 com código e tentar de novo). Carteira fechada mostra só resumo; ativar/desativar e trocar a carteira também pedem a senha do ADM, e o monitoramento mostra acessos, ofertas/indicações e última atividade.

Minimização no servidor por tipo: **Pay** só vê faturamento, maquininha atual, ofertas que o cliente já tem, interesse, contato e responsável. **Investimentos** só vê investimento/previdência atual, saldo, conta mascarada, disponibilidade, perfil risco/retorno (Conservador/Moderado/Arrojado), saúde da empresa, planejamento de sucessão patrimonial, interesse, contato e responsável — sem documento, funcionários ou contabilidade. O parceiro registra oferta/indicação por cliente; se o cliente revogar o consentimento de ofertas, ele some da carteira e o acesso trava na hora (sigilo), com auditoria de tudo. Sem preços nas superfícies.
