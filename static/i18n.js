/* EDRAS 360° — idiomas (PT padrão, EN, ES).
   Dicionário por texto exato em português: o HTML continua sendo a versão
   oficial em PT; sem troca de idioma, nada muda. Textos sem tradução
   (painel interno profundo, mensagens do servidor) permanecem em PT.
   Para traduzir uma tela nova, basta adicionar entradas [pt, en, es]. */
(function () {
  'use strict';
  var ENTRIES = [
  /* ===== Site público: topo, hero e navegação ===== */
  ["EDRAS 360° — Diagnóstico completo da sua empresa | LcAdvisory","EDRAS 360° — A complete diagnosis of your company | LcAdvisory","EDRAS 360° — Diagnóstico completo de su empresa | LcAdvisory"],
  ["Faça o cadastro completo e receba o relatório EDRAS 360°: análise de crédito, BACEN/SCR, governança, sucessão patrimonial e planejamento fiscal. Atendimento por consultores, conforme a LGPD.","Complete the full registration and receive the EDRAS 360° report: credit analysis, BACEN/SCR, governance, estate succession and tax planning. Assisted by consultants, in compliance with Brazil's LGPD data-protection law.","Complete el registro completo y reciba el informe EDRAS 360°: análisis de crédito, BACEN/SCR, gobernanza, sucesión patrimonial y planificación fiscal. Atención de consultores, conforme a la LGPD de Brasil."],
  ["O que você recebe","What you receive","Qué recibe usted"],
  ["Por que o cadastro completo","Why the full registration","Por qué el registro completo"],
  ["Como funciona","How it works","Cómo funciona"],
  ["Quem cuida","Who takes care of you","Quién lo atiende"],
  ["Entrar no EDRAS 360","Sign in to EDRAS 360","Ingresar a EDRAS 360"],
  ["Minha conta","My account","Mi cuenta"],
  ["Receber o relatório","Get the report","Recibir el informe"],
  ["Diagnóstico · Crédito · Governança","Diagnosis · Credit · Governance","Diagnóstico · Crédito · Gobernanza"],
  ["Sua empresa,","Your company,","Su empresa,"],
  ["vista por inteiro.","seen as a whole.","vista en su totalidad."],
  ["O EDRAS 360° consolida a análise de crédito, a posição no BACEN/SCR, os dados fiscais, a governança, a sucessão patrimonial e o planejamento fiscal da sua empresa em um relatório único — preparado por consultores, não por um robô.","EDRAS 360° brings together your company's credit analysis, BACEN/SCR position, tax data, governance, estate succession and tax planning in a single report — prepared by consultants, not by a robot.","EDRAS 360° consolida el análisis de crédito, la posición en BACEN/SCR, los datos fiscales, la gobernanza, la sucesión patrimonial y la planificación fiscal de su empresa en un único informe — preparado por consultores, no por un robot."],
  ["Análise de crédito e de risco da empresa","Company credit and risk analysis","Análisis de crédito y de riesgo de la empresa"],
  ["Posição no BACEN/SCR e dados do e-CAC","BACEN/SCR position and e-CAC tax data","Posición en BACEN/SCR y datos del e-CAC"],
  ["Diagnóstico de governança e de gestão","Governance and management diagnosis","Diagnóstico de gobernanza y de gestión"],
  ["Sucessão patrimonial e planejamento fiscal","Estate succession and tax planning","Sucesión patrimonial y planificación fiscal"],
  ["Fazer meu cadastro completo","Complete my full registration","Completar mi registro completo"],
  ["O que vou receber","What I will receive","Qué voy a recibir"],
  ["seus dados protegidos","your data protected","sus datos protegidos"],
  ["Consultores humanos","Human consultants","Consultores humanos"],
  ["do início ao fim","from start to finish","de principio a fin"],
  ["Sem compromisso","No commitment","Sin compromiso"],
  ["cadastro gratuito","free registration","registro gratuito"],
  ["Atendimento rápido no WhatsApp","Fast support on WhatsApp","Atención rápida por WhatsApp"],
  ["Falar no WhatsApp","Chat on WhatsApp","Hablar por WhatsApp"],
  ["EDRAS 360° — proteção contra crédito ruim para banco, comerciante e cliente","EDRAS 360° — protection against bad credit for banks, merchants and clients","EDRAS 360° — protección contra el mal crédito para bancos, comerciantes y clientes"],
  ["Leandro Canuto, consultor do EDRAS 360°","Leandro Canuto, EDRAS 360° consultant","Leandro Canuto, consultor de EDRAS 360°"],
  ["Carimbo de autenticidade EDRAS 360°","EDRAS 360° authenticity stamp","Sello de autenticidad EDRAS 360°"],
  ["Selo de autenticidade EDRAS 360 — LcAdvisory","EDRAS 360 authenticity seal — LcAdvisory","Sello de autenticidad EDRAS 360 — LcAdvisory"],
  /* ===== Site: cadastro completo (6 passos) ===== */
  ["Quanto mais completo o seu cadastro, mais preciso o diagnóstico — e mais úteis as recomendações. Você pode deixar campos em branco e completar depois com a nossa equipe.","The more complete your registration, the more accurate the diagnosis — and the more useful the recommendations. You can leave fields blank and complete them later with our team.","Cuanto más completo sea su registro, más preciso será el diagnóstico — y más útiles las recomendaciones. Puede dejar campos en blanco y completarlos después con nuestro equipo."],
  ["Receba o relatório EDRAS 360°","Receive the EDRAS 360° report","Reciba el informe EDRAS 360°"],
  ["Cadastro completo, em 6 passos curtos. Leva poucos minutos — e você pode pular o que não tiver em mãos.","Full registration in 6 short steps. It takes just a few minutes — and you can skip whatever you don't have at hand.","Registro completo en 6 pasos cortos. Toma pocos minutos — y puede saltar lo que no tenga a mano."],
  ["Você","You","Usted"],
  ["Começamos pelo básico — é só o contato para a nossa equipe falar com você.","We start with the basics — just the contact details so our team can talk to you.","Empezamos por lo básico — solo el contacto para que nuestro equipo hable con usted."],
  ["Seu nome *","Your name *","Su nombre *"],
  ["E-mail *","Email *","Correo electrónico *"],
  ["Telefone / WhatsApp","Phone / WhatsApp","Teléfono / WhatsApp"],
  ["Empresa","Company","Empresa"],
  ["Segmento","Industry","Sector"],
  ["Selecione (opcional)","Select (optional)","Seleccione (opcional)"],
  ["Comércio","Retail / Commerce","Comercio"],
  ["Indústria","Industry / Manufacturing","Industria"],
  ["Serviços","Services","Servicios"],
  ["Agronegócio","Agribusiness","Agronegocio"],
  ["Outro","Other","Otro"],
  ["Faturamento mensal (faixa)","Monthly revenue (range)","Facturación mensual (rango)"],
  ["Prefiro não informar","I'd rather not say","Prefiero no informar"],
  ["Até R$ 30 mil","Up to R$ 30k","Hasta R$ 30 mil"],
  ["R$ 30 mil a R$ 100 mil","R$ 30k to R$ 100k","R$ 30 mil a R$ 100 mil"],
  ["R$ 100 mil a R$ 500 mil","R$ 100k to R$ 500k","R$ 100 mil a R$ 500 mil"],
  ["Acima de R$ 500 mil","Over R$ 500k","Más de R$ 500 mil"],
  ["O que você busca melhorar?","What do you want to improve?","¿Qué busca mejorar?"],
  ["(opcional)","(optional)","(opcional)"],
  ["Autorizo o uso dos meus dados para preparar o diagnóstico EDRAS 360° e para contato da equipe, conforme a LGPD (Lei 13.709/2018). *","I authorize the use of my data to prepare the EDRAS 360° diagnosis and for the team to contact me, in accordance with Brazil's LGPD (Law 13,709/2018). *","Autorizo el uso de mis datos para preparar el diagnóstico EDRAS 360° y para el contacto del equipo, conforme a la LGPD de Brasil (Ley 13.709/2018). *"],
  ["Seus dados","Your details","Sus datos"],
  ["Os dados do cadastro completo, como em um cadastro de banco. Tudo opcional, exceto o que você já informou.","The full-registration details, like a bank registration. Everything is optional, except what you have already provided.","Los datos del registro completo, como en un registro bancario. Todo opcional, excepto lo que ya informó."],
  ["Tipo","Type","Tipo"],
  ["Pessoa Física","Individual","Persona Física"],
  ["Pessoa Jurídica","Company / Legal entity","Persona Jurídica"],
  ["CPF ou CNPJ","CPF or CNPJ (Brazilian tax ID)","CPF o CNPJ (identificación fiscal de Brasil)"],
  ["Data de nascimento","Date of birth","Fecha de nacimiento"],
  ["Estado civil","Marital status","Estado civil"],
  ["Selecione","Select","Seleccione"],
  ["Regime de bens","Marital property regime","Régimen de bienes"],
  ["Profissão","Profession","Profesión"],
  ["Renda","Income","Ingresos"],
  ["Renda mensal (R$)","Monthly income (R$)","Ingreso mensual (R$)"],
  ["Outras receitas mensais (R$)","Other monthly income (R$)","Otros ingresos mensuales (R$)"],
  ["Fonte da renda","Source of income","Fuente del ingreso"],
  ["Empresa onde trabalha","Employer","Empresa donde trabaja"],
  ["Dependentes","Dependents","Dependientes"],
  ["Endereço","Address","Dirección"],
  ["Logradouro","Street","Calle / Avenida"],
  ["Número","Number","Número"],
  ["Complemento","Complement","Complemento"],
  ["Bairro","Neighborhood","Barrio"],
  ["Cidade","City","Ciudad"],
  ["UF","State (UF)","Estado (UF)"],
  ["CEP","ZIP code (CEP)","Código postal (CEP)"],
  ["Patrimônio total declarado (R$)","Total declared net worth (R$)","Patrimonio total declarado (R$)"],
  ["Observações","Notes","Observaciones"],
  ["Família","Family","Familia"],
  ["Os dados do cônjuge ajudam no planejamento sucessório. Se não houver cônjuge, é só avançar.","Your spouse's details help with succession planning. If there is no spouse, just move on.","Los datos del cónyuge ayudan en la planificación sucesoria. Si no hay cónyuge, solo avance."],
  ["Nome do cônjuge","Spouse's name","Nombre del cónyuge"],
  ["CPF do cônjuge","Spouse's CPF","CPF del cónyuge"],
  ["Nascimento do cônjuge","Spouse's date of birth","Nacimiento del cónyuge"],
  ["Profissão do cônjuge","Spouse's profession","Profesión del cónyuge"],
  ["Renda mensal do cônjuge (R$)","Spouse's monthly income (R$)","Ingreso mensual del cónyuge (R$)"],
  ["Telefone do cônjuge","Spouse's phone","Teléfono del cónyuge"],
  ["E-mail do cônjuge","Spouse's email","Correo del cónyuge"],
  ["Patrimônio e investimentos","Assets and investments","Patrimonio e inversiones"],
  ["Imóveis, veículos, participações e investimentos — incluindo previdência. Adicione quantos itens quiser, ou nenhum por enquanto.","Real estate, vehicles, equity stakes and investments — including pension plans. Add as many items as you like, or none for now.","Inmuebles, vehículos, participaciones e inversiones — incluida la previsión. Agregue cuantos ítems quiera, o ninguno por ahora."],
  ["Patrimônio","Assets","Patrimonio"],
  ["Nenhum bem informado — você pode adicionar depois, com a equipe.","No asset reported — you can add it later, with the team.","Ningún bien informado — puede agregarlo después, con el equipo."],
  ["+ Adicionar bem","+ Add asset","+ Agregar bien"],
  ["Investimentos","Investments","Inversiones"],
  ["Nenhum investimento informado.","No investment reported.","Ninguna inversión informada."],
  ["+ Adicionar investimento","+ Add investment","+ Agregar inversión"],
  ["Bancos, cartões e metas","Banks, cards and goals","Bancos, tarjetas y metas"],
  ["Suas contas, cartões e o que você quer alcançar. Tudo opcional — adicione o que fizer sentido.","Your accounts, cards and what you want to achieve. All optional — add whatever makes sense.","Sus cuentas, tarjetas y lo que quiere alcanzar. Todo opcional — agregue lo que tenga sentido."],
  ["Bancos e contas","Banks and accounts","Bancos y cuentas"],
  ["Nenhuma conta informada.","No account reported.","Ninguna cuenta informada."],
  ["+ Adicionar conta","+ Add account","+ Agregar cuenta"],
  ["Cartões","Cards","Tarjetas"],
  ["Nenhum cartão informado.","No card reported.","Ninguna tarjeta informada."],
  ["+ Adicionar cartão","+ Add card","+ Agregar tarjeta"],
  ["Metas","Goals","Metas"],
  ["Nenhuma meta informada.","No goal reported.","Ninguna meta informada."],
  ["+ Adicionar meta","+ Add goal","+ Agregar meta"],
  ["Seguros e documentos","Insurance and documents","Seguros y documentos"],
  ["Último passo. Seguros entram no planejamento sucessório; os documentos agilizam o diagnóstico.","Last step. Insurance goes into succession planning; documents speed up the diagnosis.","Último paso. Los seguros entran en la planificación sucesoria; los documentos agilizan el diagnóstico."],
  ["Seguros","Insurance","Seguros"],
  ["Nenhum seguro informado.","No insurance reported.","Ningún seguro informado."],
  ["+ Adicionar seguro","+ Add insurance","+ Agregar seguro"],
  ["Anexar documentos","Attach documents","Adjuntar documentos"],
  ["RG, CPF, comprovante de endereço, IRPF, contrato social, extratos... até 5 MB por arquivo, no máximo 5 arquivos.","ID, CPF, proof of address, income tax return, articles of incorporation, statements... up to 5 MB per file, maximum 5 files.","RG, CPF, comprobante de domicilio, IRPF, contrato social, extractos... hasta 5 MB por archivo, máximo 5 archivos."],
  ["Tipo do documento","Document type","Tipo de documento"],
  ["Arquivo","File","Archivo"],
  ["+ Anexar arquivo(s) selecionado(s)","+ Attach selected file(s)","+ Adjuntar archivo(s) seleccionado(s)"],
  ["Ao enviar, você confirma que os dados são verdadeiros e autoriza o uso deles para preparar o diagnóstico EDRAS 360° e para contato da equipe, conforme a LGPD (Lei 13.709/2018). Os dados ficam com a LcAdvisory e não são compartilhados com terceiros sem a sua autorização.","By submitting, you confirm that the data is true and authorize its use to prepare the EDRAS 360° diagnosis and for the team to contact you, in accordance with Brazil's LGPD (Law 13,709/2018). The data stays with LcAdvisory and is not shared with third parties without your authorization.","Al enviar, usted confirma que los datos son verdaderos y autoriza su uso para preparar el diagnóstico EDRAS 360° y para el contacto del equipo, conforme a la LGPD de Brasil (Ley 13.709/2018). Los datos quedan con LcAdvisory y no se comparten con terceros sin su autorización."],
  ["← Voltar","← Back","← Volver"],
  ["Continuar →","Continue →","Continuar →"],
  ["Enviar meu cadastro completo","Submit my full registration","Enviar mi registro completo"],
  ["Sem tempo agora?","No time right now?","¿Sin tiempo ahora?"],
  ["Deixe só nome e e-mail","Just leave your name and email","Deje solo nombre y correo"],
  ["e completamos o resto com você depois.","and we'll complete the rest with you later.","y completamos el resto con usted después."],
  ["Cadastro recebido!","Registration received!","¡Registro recibido!"],
  ["Obrigado. Nossa equipe vai entrar em contato pelo e-mail ou telefone informado para iniciar o seu relatório EDRAS 360°. Guarde este momento: o diagnóstico começa pela conversa com você.","Thank you. Our team will contact you by the email or phone provided to start your EDRAS 360° report. Remember this moment: the diagnosis begins with a conversation with you.","Gracias. Nuestro equipo se pondrá en contacto por el correo o teléfono informado para iniciar su informe EDRAS 360°. Guarde este momento: el diagnóstico comienza con la conversación con usted."],
  ["Último passo: assine o contrato de adesão para ativar o seu acesso. Você pode assinar digitalmente, digitalizar a sua assinatura ou imprimir.","Last step: sign the membership contract to activate your access. You can sign digitally, scan your signature or print it.","Último paso: firme el contrato de adhesión para activar su acceso. Puede firmar digitalmente, escanear su firma o imprimir."],
  ["Assinar contrato de adesão","Sign the membership contract","Firmar el contrato de adhesión"],
  ["Nome completo","Full name","Nombre completo"],
  ["voce@empresa.com.br","you@company.com","usted@empresa.com"],
  ["Nome da empresa","Company name","Nombre de la empresa"],
  ["Conte em poucas palavras o que você busca melhorar na empresa.","Tell us in a few words what you want to improve in your company.","Cuente en pocas palabras qué busca mejorar en la empresa."],
  ["Somente números","Numbers only","Solo números"],
  ["Sua profissão","Your profession","Su profesión"],
  ["Ex.: salário, pró-labore, aluguéis","E.g.: salary, pro-labore, rent","Ej.: salario, pro-labore, alquileres"],
  ["Rua, avenida...","Street, avenue...","Calle, avenida..."],
  ["Apto, sala...","Apt., suite...","Depto., oficina..."],
  ["Algo mais que a equipe deva saber?","Anything else the team should know?","¿Algo más que el equipo deba saber?"],
  ["Nome completo do cônjuge","Spouse's full name","Nombre completo del cónyuge"],
  ["E-mail do cônjuge","Spouse's email","Correo del cónyuge"],
  /* Linhas dinâmicas do cadastro */
  ["Remover ✕","Remove ✕","Eliminar ✕"],
  ["Descrição","Description","Descripción"],
  ["Valor (R$)","Value (R$)","Valor (R$)"],
  ["Ônus (ex.: alienação, sem ônus)","Encumbrance (e.g.: lien, none)","Gravamen (ej.: prenda, sin gravamen)"],
  ["Observação","Note","Observación"],
  ["Instituição","Institution","Institución"],
  ["Rendimento mensal (%)","Monthly return (%)","Rendimiento mensual (%)"],
  ["Aporte mensal (R$)","Monthly contribution (R$)","Aporte mensual (R$)"],
  ["Banco","Bank","Banco"],
  ["Agência","Branch","Sucursal"],
  ["Conta","Account","Cuenta"],
  ["Tipo de conta","Account type","Tipo de cuenta"],
  ["Saldo (R$)","Balance (R$)","Saldo (R$)"],
  ["Limite de crédito (R$)","Credit limit (R$)","Límite de crédito (R$)"],
  ["Gerente","Account manager","Gerente"],
  ["Telefone do gerente","Manager's phone","Teléfono del gerente"],
  ["Banco / bandeira","Bank / card brand","Banco / marca"],
  ["Final do cartão (4 dígitos)","Card ending (4 digits)","Final de la tarjeta (4 dígitos)"],
  ["Limite (R$)","Limit (R$)","Límite (R$)"],
  ["Fatura média mensal (R$)","Average monthly bill (R$)","Factura media mensual (R$)"],
  ["Dia do vencimento","Due day","Día de vencimiento"],
  ["Meta","Goal","Meta"],
  ["Valor alvo (R$)","Target amount (R$)","Valor objetivo (R$)"],
  ["Valor atual (R$)","Current amount (R$)","Valor actual (R$)"],
  ["Prazo","Deadline","Plazo"],
  ["Prioridade","Priority","Prioridad"],
  ["Seguradora","Insurer","Aseguradora"],
  ["Capital segurado (R$)","Insured capital (R$)","Capital asegurado (R$)"],
  ["Prêmio mensal (R$)","Monthly premium (R$)","Prima mensual (R$)"],
  ["Vigência — início","Coverage — start","Vigencia — inicio"],
  ["Vigência — fim","Coverage — end","Vigencia — fin"],
  ["Beneficiários","Beneficiaries","Beneficiarios"],
  /* Mensagens do cadastro */
  ["Informe seu nome para continuar.","Please enter your name to continue.","Informe su nombre para continuar."],
  ["Informe um e-mail válido para continuar.","Please enter a valid email to continue.","Informe un correo válido para continuar."],
  ["É necessário autorizar o uso dos dados (LGPD) para continuar.","You must authorize the use of your data (LGPD) to continue.","Es necesario autorizar el uso de los datos (LGPD) para continuar."],
  ["Para deixar só o contato, preencha nome e e-mail no passo 1.","To leave just your contact, fill in name and email in step 1.","Para dejar solo el contacto, complete nombre y correo en el paso 1."],
  ["Enviando seu cadastro...","Submitting your registration...","Enviando su registro..."],
  ["Enviando...","Submitting...","Enviando..."],
  ["Não foi possível enviar o cadastro. Tente novamente.","We couldn't submit your registration. Please try again.","No fue posible enviar el registro. Inténtelo de nuevo."],
  ["Não foi possível enviar. Tente novamente.","We couldn't submit it. Please try again.","No fue posible enviar. Inténtelo de nuevo."],
  ["Escolha um arquivo para anexar.","Choose a file to attach.","Elija un archivo para adjuntar."],
  ["No máximo 5 arquivos por cadastro.","Maximum of 5 files per registration.","Máximo 5 archivos por registro."]
  ,
  /* ===== Site: quem cuida, entregas, motivos, como funciona ===== */
  ["Quem cuida do seu diagnóstico","Who takes care of your diagnosis","Quién cuida su diagnóstico"],
  ["Sou Leandro Canuto, consultor da LcAdvisory e responsável pelo EDRAS 360°. É comigo que você conversa do início ao fim: reviso o seu cadastro, levanto os dados de crédito, BACEN/SCR e fiscal, e preparo o relatório com as recomendações para a sua empresa e a sua família.","I'm Leandro Canuto, a consultant at LcAdvisory and responsible for EDRAS 360°. You talk to me from start to finish: I review your registration, gather the credit, BACEN/SCR and tax data, and prepare the report with recommendations for your company and your family.","Soy Leandro Canuto, consultor de LcAdvisory y responsable de EDRAS 360°. Es conmigo con quien usted habla de principio a fin: reviso su registro, levanto los datos de crédito, BACEN/SCR y fiscales, y preparo el informe con las recomendaciones para su empresa y su familia."],
  ["— Consultor EDRAS 360° · LcAdvisory","— EDRAS 360° Consultant · LcAdvisory","— Consultor EDRAS 360° · LcAdvisory"],
  ["Um diagnóstico completo, com os dados reais da sua empresa e da sua família, e a leitura de quem entende de crédito, contabilidade e governança.","A complete diagnosis, with your company's and family's real data, and the reading of someone who understands credit, accounting and governance.","Un diagnóstico completo, con los datos reales de su empresa y de su familia, y la lectura de quien entiende de crédito, contabilidad y gobernanza."],
  ["Análise de crédito","Credit analysis","Análisis de crédito"],
  ["Leitura da capacidade de crédito e do perfil de risco da empresa, com os fatores que pesam na avaliação.","A reading of the company's credit capacity and risk profile, with the factors that weigh in the assessment.","Lectura de la capacidad de crédito y del perfil de riesgo de la empresa, con los factores que pesan en la evaluación."],
  ["BACEN/SCR e e-CAC","BACEN/SCR and e-CAC","BACEN/SCR y e-CAC"],
  ["Posição junto ao Banco Central e situação fiscal no e-CAC, organizadas em um só lugar.","Your position with the Central Bank and tax situation in e-CAC, organized in one place.","Posición ante el Banco Central y situación fiscal en el e-CAC, organizadas en un solo lugar."],
  ["Governança","Governance","Gobernanza"],
  ["Avaliação da organização, dos controles e da gestão da empresa, com pontos de atenção e melhorias.","Assessment of the company's organization, controls and management, with points of attention and improvements.","Evaluación de la organización, los controles y la gestión de la empresa, con puntos de atención y mejoras."],
  ["Sucessão patrimonial","Estate succession","Sucesión patrimonial"],
  ["Previdência e seguros analisados diante das suas metas — e se a proteção atual atende às necessidades da família.","Pension and insurance analyzed against your goals — and whether current protection meets the family's needs.","Previsión y seguros analizados frente a sus metas — y si la protección actual atiende las necesidades de la familia."],
  ["Planejamento fiscal","Tax planning","Planificación fiscal"],
  ["Verificação de migração de regime tributário, PAT e CNAEs por segmento, com a leitura de quem vive o dia a dia fiscal.","Review of tax-regime migration, PAT and CNAE codes by industry, with the reading of someone who lives the tax routine.","Verificación de migración de régimen tributario, PAT y CNAE por sector, con la lectura de quien vive el día a día fiscal."],
  ["Plano de ação","Action plan","Plan de acción"],
  ["Recomendações priorizadas para os próximos passos da empresa e da família, em linguagem direta.","Prioritized recommendations for the company's and family's next steps, in plain language.","Recomendaciones priorizadas para los próximos pasos de la empresa y de la familia, en lenguaje directo."],
  ["Por que o cadastro completo?","Why the full registration?","¿Por qué el registro completo?"],
  ["Um relatório genérico usa dados genéricos. Com o cadastro completo, o diagnóstico fala da sua empresa — e da sua família.","A generic report uses generic data. With the full registration, the diagnosis speaks about your company — and your family.","Un informe genérico usa datos genéricos. Con el registro completo, el diagnóstico habla de su empresa — y de su familia."],
  ["Diagnóstico mais preciso","A more accurate diagnosis","Diagnóstico más preciso"],
  ["Renda, patrimônio, bancos e cartões mostram a posição real — e o relatório responde com recomendações para o seu caso, não para um caso médio.","Income, assets, banks and cards show the real position — and the report responds with recommendations for your case, not for an average case.","Ingresos, patrimonio, bancos y tarjetas muestran la posición real — y el informe responde con recomendaciones para su caso, no para un caso promedio."],
  ["Proteção da família","Family protection","Protección de la familia"],
  ["Previdência e seguros só fazem sentido comparados com as suas metas e com o custo de um inventário. É isso que o planejamento sucessório verifica.","Pension and insurance only make sense compared with your goals and the cost of probate. That is what succession planning checks.","La previsión y los seguros solo tienen sentido comparados con sus metas y con el costo de un inventario sucesorio. Eso es lo que verifica la planificación sucesoria."],
  ["Menos imposto, dentro da lei","Less tax, within the law","Menos impuesto, dentro de la ley"],
  ["Regime tributário, PAT e CNAEs dependem dos números reais da empresa. Com eles em mãos, a equipe avalia as alternativas com fundamento.","Tax regime, PAT and CNAE codes depend on the company's real numbers. With them in hand, the team evaluates the alternatives on solid ground.","El régimen tributario, el PAT y los CNAE dependen de los números reales de la empresa. Con ellos en mano, el equipo evalúa las alternativas con fundamento."],
  ["Simples e direto — você se cadastra, nossa equipe conversa com você e o relatório é preparado.","Simple and direct — you register, our team talks to you and the report is prepared.","Simple y directo — usted se registra, nuestro equipo conversa con usted y el informe se prepara."],
  ["Você se cadastra","You register","Usted se registra"],
  ["Preencha o cadastro completo em 6 passos curtos. Pode pular o que não tiver em mãos e completar depois com a equipe.","Fill in the full registration in 6 short steps. You can skip what you don't have at hand and complete it later with the team.","Complete el registro completo en 6 pasos cortos. Puede saltar lo que no tenga a mano y completarlo después con el equipo."],
  ["Conversamos com você","We talk to you","Conversamos con usted"],
  ["Nossa equipe entra em contato para entender o momento da empresa e da família e levantar os dados do diagnóstico.","Our team gets in touch to understand the company's and family's moment and gather the diagnosis data.","Nuestro equipo se pone en contacto para entender el momento de la empresa y de la familia y levantar los datos del diagnóstico."],
  ["Você recebe o relatório 360°","You receive the 360° report","Usted recibe el informe 360°"],
  ["O diagnóstico completo é preparado e apresentado, com as recomendações para a sua empresa e o seu patrimônio.","The complete diagnosis is prepared and presented, with recommendations for your company and your assets.","El diagnóstico completo se prepara y se presenta, con las recomendaciones para su empresa y su patrimonio."],
  /* ===== Site: planos ===== */
  ["Plano EDRAS 360°","EDRAS 360° Plan","Plan EDRAS 360°"],
  ["Um plano só, sem surpresa — ou garanta 12 meses sem mensalidade com a Compra Antecipada.","One single plan, no surprises — or secure 12 months with no monthly fee with the Advance Purchase.","Un solo plan, sin sorpresas — o garantice 12 meses sin mensualidad con la Compra Anticipada."],
  ["6 meses grátis","6 months free","6 meses gratis"],
  ["depois","then","después"],
  ["R$ 9,90/mês por empresa","R$ 9.90/month per company","R$ 9,90/mes por empresa"],
  ["✓ Relatório 360° completo","✓ Complete 360° report","✓ Informe 360° completo"],
  ["✓ Sucessão patrimonial","✓ Estate succession","✓ Sucesión patrimonial"],
  ["✓ Planejamento fiscal","✓ Tax planning","✓ Planificación fiscal"],
  ["✓ Cadastro estilo banco","✓ Bank-style registration","✓ Registro estilo banco"],
  ["✓ Pix Automático — o débito só começa após os 6 meses grátis","✓ Pix Automático — billing only starts after the 6 free months","✓ Pix Automático — el débito solo comienza tras los 6 meses gratis"],
  ["✓ Cancele quando quiser","✓ Cancel anytime","✓ Cancele cuando quiera"],
  ["Quero meus 6 meses grátis","I want my 6 free months","Quiero mis 6 meses gratis"],
  ["COMPRA ANTECIPADA","ADVANCE PURCHASE","COMPRA ANTICIPADA"],
  ["R$ 30,00 uma única vez","R$ 30.00 one-time payment","R$ 30,00 una única vez"],
  ["12 meses isento de mensalidade","12 months with no monthly fee","12 meses exento de mensualidad"],
  ["Limitado aos 100 primeiros","Limited to the first 100","Limitado a los 100 primeros"],
  ["Vagas esgotadas","Sold out","Cupos agotados"],
  ["✓ Tudo do plano EDRAS 360°","✓ Everything in the EDRAS 360° plan","✓ Todo del plan EDRAS 360°"],
  ["✓ 12 meses sem mensalidade","✓ 12 months with no monthly fee","✓ 12 meses sin mensualidad"],
  ["✓ Pagamento único via Pix — sem Pix Automático","✓ One-time Pix payment — no Pix Automático","✓ Pago único vía Pix — sin Pix Automático"],
  ["✓ Só para os 100 primeiros assinantes","✓ Only for the first 100 subscribers","✓ Solo para los 100 primeros suscriptores"],
  ["Quero a Compra Antecipada","I want the Advance Purchase","Quiero la Compra Anticipada"],
  ["Comece pelo diagnóstico","Start with the diagnosis","Empiece por el diagnóstico"],
  ["Antes de decidir qualquer mudança, veja a empresa por inteiro: crédito, fiscal, governança, sucessão e patrimônio em um só relatório.","Before deciding any change, see the company as a whole: credit, tax, governance, succession and assets in a single report.","Antes de decidir cualquier cambio, vea la empresa en su totalidad: crédito, fiscal, gobernanza, sucesión y patrimonio en un solo informe."],
  ["Quero fazer meu cadastro completo","I want to complete my full registration","Quiero completar mi registro completo"],
  /* ===== Site: LGPD, grupo, rodapé ===== */
  ["Seus dados, sob o seu controle","Your data, under your control","Sus datos, bajo su control"],
  ["Transparência antes de qualquer cadastro.","Transparency before any registration.","Transparencia antes de cualquier registro."],
  ["🔒 Só para o diagnóstico","🔒 Only for the diagnosis","🔒 Solo para el diagnóstico"],
  ["Os dados do cadastro servem apenas para preparar o relatório EDRAS 360° e para o contato da equipe. Nada de venda ou compartilhamento com terceiros sem a sua autorização.","Registration data is used only to prepare the EDRAS 360° report and for the team to contact you. No selling or sharing with third parties without your authorization.","Los datos del registro sirven solo para preparar el informe EDRAS 360° y para el contacto del equipo. Nada de venta o intercambio con terceros sin su autorización."],
  ["👤 Revisão humana","👤 Human review","👤 Revisión humana"],
  ["O cadastro chega como lead e é revisado pela equipe antes de virar cliente no sistema. Nenhuma decisão é tomada só por um sistema.","The registration arrives as a lead and is reviewed by the team before becoming a client in the system. No decision is made by a system alone.","El registro llega como lead y es revisado por el equipo antes de convertirse en cliente en el sistema. Ninguna decisión la toma solo un sistema."],
  ["📄 Conforme a LGPD","📄 In compliance with the LGPD","📄 Conforme a la LGPD"],
  ["Tratamento de dados pessoais nos termos da Lei 13.709/2018. Você pode pedir a correção ou a exclusão dos seus dados a qualquer momento, falando com a equipe.","Personal data processing under Law 13,709/2018. You can request correction or deletion of your data at any time by talking to the team.","Tratamiento de datos personales en los términos de la Ley 13.709/2018. Puede pedir la corrección o la eliminación de sus datos en cualquier momento, hablando con el equipo."],
  ["Selo de autenticidade LcAdvisory","LcAdvisory authenticity seal","Sello de autenticidad LcAdvisory"],
  ["Grupo LcAdvisory","LcAdvisory Group","Grupo LcAdvisory"],
  ["Conheça também o LcA-ERP","Also discover LcA-ERP","Conozca también el LcA-ERP"],
  ["O ERP multinegócio da LcAdvisory para a gestão da sua empresa: caixa e PDV, financeiro, estoque, RH e folha de pagamento — com os dados de cada empresa isolados e seguros. Comece com","LcAdvisory's multi-business ERP for managing your company: cash register and POS, finance, inventory, HR and payroll — with each company's data isolated and secure. Start with","El ERP multinegocio de LcAdvisory para la gestión de su empresa: caja y PDV, financiero, stock, RR. HH. y nómina — con los datos de cada empresa aislados y seguros. Empiece con"],
  ["30 dias grátis","30 days free","30 días gratis"],
  ["; depois, planos a partir de R$ 79,90/mês.","; then, plans from R$ 79.90/month.","; después, planes desde R$ 79,90/mes."],
  ["Criar conta grátis no LcA-ERP","Create a free LcA-ERP account","Crear cuenta gratis en LcA-ERP"],
  ["· EDRAS 360° — Análise de Crédito, BACEN/SCR & Governança","· EDRAS 360° — Credit Analysis, BACEN/SCR & Governance","· EDRAS 360° — Análisis de Crédito, BACEN/SCR y Gobernanza"],
  ["Cadastrar-se","Sign up","Registrarse"]
  ,
  /* ===== Portal (/portal): login e criação de conta ===== */
  ["EDRAS | Lcbanker Advisory","EDRAS | Lcbanker Advisory","EDRAS | Lcbanker Advisory"],
  ["Inteligência, tecnologia e gestão empresarial em uma única plataforma.","Intelligence, technology and business management in a single platform.","Inteligencia, tecnología y gestión empresarial en una única plataforma."],
  ["Entrar","Sign in","Ingresar"],
  ["Criar conta","Create account","Crear cuenta"],
  ["Acesse o EDRAS","Access EDRAS","Acceda a EDRAS"],
  ["Entre no ambiente seguro da sua empresa.","Sign in to your company's secure environment.","Ingrese al ambiente seguro de su empresa."],
  ["E-mail","Email","Correo electrónico"],
  ["Senha","Password","Contraseña"],
  ["Entrar na plataforma","Sign in to the platform","Ingresar a la plataforma"],
  ["Comece sua jornada","Start your journey","Comience su jornada"],
  ["Crie o ambiente da sua empresa. Escolha o plano: 6 meses grátis e depois R$ 9,90/mês por empresa (Pix Automático), ou a Compra Antecipada — R$ 30,00 uma única vez, 12 meses isento de mensalidade, só para os 100 primeiros.","Create your company's environment. Choose the plan: 6 months free and then R$ 9.90/month per company (Pix Automático), or the Advance Purchase — R$ 30.00 one-time, 12 months with no monthly fee, only for the first 100.","Cree el ambiente de su empresa. Elija el plan: 6 meses gratis y después R$ 9,90/mes por empresa (Pix Automático), o la Compra Anticipada — R$ 30,00 una única vez, 12 meses exento de mensualidad, solo para los 100 primeros."],
  ["EDRAS 360° — mensal","EDRAS 360° — monthly","EDRAS 360° — mensual"],
  ["6 meses grátis, depois R$ 9,90/mês por empresa. O débito via Pix Automático só começa após os 6 meses grátis. Cancele quando quiser.","6 months free, then R$ 9.90/month per company. Pix Automático billing only starts after the 6 free months. Cancel anytime.","6 meses gratis, después R$ 9,90/mes por empresa. El débito vía Pix Automático solo comienza tras los 6 meses gratis. Cancele cuando quiera."],
  ["Compra Antecipada — R$ 30,00 uma única vez","Advance Purchase — R$ 30.00 one-time","Compra Anticipada — R$ 30,00 una única vez"],
  ["12 meses isento de mensalidade. Pagamento único via Pix, sem Pix Automático. Válido só para os 100 primeiros assinantes.","12 months with no monthly fee. One-time Pix payment, no Pix Automático. Valid only for the first 100 subscribers.","12 meses exento de mensualidad. Pago único vía Pix, sin Pix Automático. Válido solo para los 100 primeros suscriptores."],
  ["Seu nome","Your name","Su nombre"],
  ["CNPJ (opcional)","CNPJ (optional)","CNPJ (opcional)"],
  ["Senha (mínimo 8 caracteres)","Password (minimum 8 characters)","Contraseña (mínimo 8 caracteres)"],
  ["CPF (para o Pix Automático)","CPF (for Pix Automático)","CPF (para el Pix Automático)"],
  ["Autorizo o débito automático via Pix Automático de R$ 9,90/mês após os 6 meses grátis.","I authorize the automatic Pix Automático debit of R$ 9.90/month after the 6 free months.","Autorizo el débito automático vía Pix Automático de R$ 9,90/mes tras los 6 meses gratis."],
  ["Criar minha empresa","Create my company","Crear mi empresa"],
  ["Ao continuar, você cria uma conta de administrador e aceita que os dados informados sejam utilizados para provisionar o ambiente da empresa.","By continuing, you create an administrator account and accept that the data provided will be used to provision the company's environment.","Al continuar, usted crea una cuenta de administrador y acepta que los datos informados se utilicen para aprovisionar el ambiente de la empresa."],
  ["Pague R$ 30,00 via Pix","Pay R$ 30.00 via Pix","Pague R$ 30,00 vía Pix"],
  ["Escaneie o QR Code ou copie o código abaixo. Após a confirmação do pagamento, os","Scan the QR Code or copy the code below. After payment confirmation, the","Escanee el código QR o copie el código abajo. Tras la confirmación del pago, los"],
  ["12 meses isentos de mensalidade","12 months with no monthly fee","12 meses exentos de mensualidad"],
  ["da Compra Antecipada são ativados automaticamente.","of the Advance Purchase are activated automatically.","de la Compra Anticipada se activan automáticamente."],
  ["Copiar código Pix","Copy Pix code","Copiar código Pix"],
  ["Tentar novamente","Try again","Intentar de nuevo"],
  ["Sair e voltar ao login","Sign out and back to login","Salir y volver al ingreso"],
  ["EDRAS SaaS • Acesso protegido • Versão inicial 0.1.0","EDRAS SaaS • Protected access • Initial version 0.1.0","EDRAS SaaS • Acceso protegido • Versión inicial 0.1.0"],
  ["Logotipo LcAdvisory","LcAdvisory logo","Logotipo LcAdvisory"],
  ["Escolha o plano","Choose the plan","Elija el plan"],
  ["QR Code Pix de R$ 30,00","Pix QR Code for R$ 30.00","Código QR Pix de R$ 30,00"],
  ["Código Pix copia e cola","Pix copy-and-paste code","Código Pix copia y pega"],
  ["Aguardando a confirmação do pagamento de R$ 30,00.","Waiting for confirmation of the R$ 30.00 payment.","Esperando la confirmación del pago de R$ 30,00."],
  ["Não foi possível concluir a operação.","We couldn't complete the operation.","No fue posible concluir la operación."],
  ["Não foi possível gerar o Pix. Toque em \"Tentar novamente\".","We couldn't generate the Pix. Tap \"Try again\".","No fue posible generar el Pix. Toque \"Intentar de nuevo\"."],
  ["Pagamento registrado. Aguarde a confirmação.","Payment registered. Please wait for confirmation.","Pago registrado. Espere la confirmación."],
  ["Resposta inválida do servidor.","Invalid server response.","Respuesta inválida del servidor."],
  /* ===== Contrato de adesão: interface (texto jurídico fica em PT) ===== */
  ["Contrato de Adesão — EDRAS 360° | LcAdvisory","Membership Contract — EDRAS 360° | LcAdvisory","Contrato de Adhesión — EDRAS 360° | LcAdvisory"],
  ["Leia e assine digitalmente o Contrato de Adesão à plataforma EDRAS 360° (LcAdvisory). Assinatura desenhada, digitada ou foto da assinatura física. Imprima sua via.","Read and digitally sign the Membership Contract for the EDRAS 360° platform (LcAdvisory). Drawn, typed or photographed physical signature. Print your copy.","Lea y firme digitalmente el Contrato de Adhesión a la plataforma EDRAS 360° (LcAdvisory). Firma dibujada, digitada o foto de la firma física. Imprima su copia."],
  ["Contrato de Adesão","Membership Contract","Contrato de Adhesión"],
  ["Leia o contrato, confira os seus dados e assine digitalmente. Você pode desenhar a assinatura, digitar o nome completo ou enviar uma foto da sua assinatura física. Ao final, receba o protocolo e imprima a sua via.","Read the contract, check your details and sign digitally. You can draw your signature, type your full name or send a photo of your physical signature. At the end, receive the protocol number and print your copy.","Lea el contrato, revise sus datos y firme digitalmente. Puede dibujar la firma, digitar el nombre completo o enviar una foto de su firma física. Al final, reciba el protocolo e imprima su copia."],
  ["Minuta contratual — o texto deste contrato deve ser revisado por advogado antes do uso em produção. Campos da LcAdvisory marcados como [PREENCHER] no documento completo.","Contract draft — this contract's text must be reviewed by a lawyer before production use. LcAdvisory fields marked as [PREENCHER] in the full document.","Minuta contractual — el texto de este contrato debe ser revisado por un abogado antes del uso en producción. Campos de LcAdvisory marcados como [PREENCHER] en el documento completo."],
  ["Os dados vêm do seu cadastro. Confira e corrija se for preciso — eles vão para o contrato assinado.","The data comes from your registration. Check it and correct it if needed — it goes into the signed contract.","Los datos vienen de su registro. Revíselos y corríjalos si es necesario — van al contrato firmado."],
  ["Nome completo *","Full name *","Nombre completo *"],
  ["CPF / CNPJ *","CPF / CNPJ *","CPF / CNPJ *"],
  ["(se pessoa jurídica)","(if a legal entity)","(si es persona jurídica)"],
  ["Você abriu o contrato sem vínculo ao cadastro (sem número de lead). Pode assinar mesmo assim — o protocolo será registrado sem vínculo ao cadastro.","You opened the contract without a link to a registration (no lead number). You can still sign — the protocol will be recorded without a registration link.","Usted abrió el contrato sin vínculo con el registro (sin número de lead). Puede firmar de todos modos — el protocolo se registrará sin vínculo con el registro."],
  ["Seu nome completo","Your full name","Su nombre completo"],
  ["seuemail@empresa.com.br","youremail@company.com","sucorreo@empresa.com"],
  ["Razão social ou nome fantasia","Legal name or trade name","Razón social o nombre comercial"],
  ["Assine o contrato","Sign the contract","Firme el contrato"],
  ["Escolha uma das três formas de assinar. Depois, confirme o aceite da LGPD e toque em \"Assinar digitalmente\".","Choose one of the three ways to sign. Then confirm the LGPD acceptance and tap \"Sign digitally\".","Elija una de las tres formas de firmar. Después, confirme la aceptación de la LGPD y toque \"Firmar digitalmente\"."],
  ["✍️ Desenhar","✍️ Draw","✍️ Dibujar"],
  ["⌨️ Digitar o nome","⌨️ Type your name","⌨️ Digitar el nombre"],
  ["📷 Foto da assinatura","📷 Signature photo","📷 Foto de la firma"],
  ["Limpar assinatura","Clear signature","Limpiar firma"],
  ["Digite seu nome completo (vale como assinatura eletrônica)","Type your full name (valid as an electronic signature)","Digite su nombre completo (vale como firma electrónica)"],
  ["Sua assinatura aparecerá aqui","Your signature will appear here","Su firma aparecerá aquí"],
  ["Envie uma foto ou scan da sua assinatura feita no papel (JPG ou PNG, até 500 KB)","Send a photo or scan of your signature on paper (JPG or PNG, up to 500 KB)","Envíe una foto o escaneo de su firma en papel (JPG o PNG, hasta 500 KB)"],
  ["Nome completo, como no documento","Full name, as in the document","Nombre completo, como en el documento"],
  ["Assinatura enviada","Uploaded signature","Firma enviada"],
  ["Aceite LGPD (obrigatório):","LGPD acceptance (required):","Aceptación LGPD (obligatoria):"],
  ["li o Contrato de Adesão acima e autorizo o tratamento dos meus dados pessoais pela LcAdvisory / EDRAS 360° para a execução deste contrato e a prestação dos serviços, nos termos da Lei nº 13.709/2018 (LGPD), inclusive consultas a bases de crédito, BACEN/SCR e fontes públicas para o diagnóstico. Sei que posso revogar este consentimento e exercer meus direitos de titular pelo e-mail consultoria@edras.com.br.","I have read the Membership Contract above and authorize the processing of my personal data by LcAdvisory / EDRAS 360° for the performance of this contract and the provision of services, under Law No. 13,709/2018 (LGPD), including queries to credit databases, BACEN/SCR and public sources for the diagnosis. I know I can revoke this consent and exercise my data-subject rights via consultoria@edras.com.br.","leí el Contrato de Adhesión anterior y autorizo el tratamiento de mis datos personales por LcAdvisory / EDRAS 360° para la ejecución de este contrato y la prestación de los servicios, en los términos de la Ley nº 13.709/2018 (LGPD), incluidas consultas a bases de crédito, BACEN/SCR y fuentes públicas para el diagnóstico. Sé que puedo revocar este consentimiento y ejercer mis derechos de titular por el correo consultoria@edras.com.br."],
  ["Crie sua senha de acesso","Create your access password","Cree su contraseña de acceso"],
  ["Com ela você entra no EDRAS 360° (/entrar) após assinar. São 6 meses grátis; depois, R$ 9,90/mês por empresa via Pix Automático.","With it you sign in to EDRAS 360° (/entrar) after signing. It's 6 months free; then R$ 9.90/month per company via Pix Automático.","Con ella usted ingresa a EDRAS 360° (/entrar) tras firmar. Son 6 meses gratis; después, R$ 9,90/mes por empresa vía Pix Automático."],
  ["Senha de acesso (mínimo 8 caracteres)","Access password (minimum 8 characters)","Contraseña de acceso (mínimo 8 caracteres)"],
  ["Confirme a senha","Confirm the password","Confirme la contraseña"],
  ["Crie uma senha","Create a password","Cree una contraseña"],
  ["Repita a senha","Repeat the password","Repita la contraseña"],
  ["Pix Automático (obrigatório):","Pix Automático (required):","Pix Automático (obligatorio):"],
  ["autorizo o débito automático via Pix Automático de","I authorize the automatic Pix Automático debit of","autorizo el débito automático vía Pix Automático de"],
  ["R$ 9,90/mês por empresa","R$ 9.90/month per company","R$ 9,90/mes por empresa"],
  [", a partir do fim dos 6 meses grátis. O débito usa o CPF informado neste contrato. Posso cancelar quando quiser.",", starting at the end of the 6 free months. The debit uses the CPF provided in this contract. I can cancel anytime.",", a partir del fin de los 6 meses gratis. El débito usa el CPF informado en este contrato. Puedo cancelar cuando quiera."],
  ["Assinar digitalmente","Sign digitally","Firmar digitalmente"],
  ["Prefere assinar no papel?","Prefer to sign on paper?","¿Prefiere firmar en papel?"],
  ["Imprima o contrato","Print the contract","Imprima el contrato"],
  [", assine e envie a foto pela opção \"Foto da assinatura\".",", sign it and send the photo via the \"Signature photo\" option.",", firme y envíe la foto por la opción \"Foto de la firma\"."],
  ["Contrato assinado!","Contract signed!","¡Contrato firmado!"],
  ["Seu Contrato de Adesão ao EDRAS 360° foi assinado digitalmente e registrado. Guarde o protocolo abaixo — ele é a prova da sua assinatura.","Your EDRAS 360° Membership Contract has been digitally signed and recorded. Keep the protocol below — it is proof of your signature.","Su Contrato de Adhesión a EDRAS 360° fue firmado digitalmente y registrado. Guarde el protocolo abajo — es la prueba de su firma."],
  ["Protocolo:","Protocol:","Protocolo:"],
  ["Assinado por:","Signed by:","Firmado por:"],
  ["Data e hora:","Date and time:","Fecha y hora:"],
  ["Conta criada!","Account created!","¡Cuenta creada!"],
  ["Sua conta do EDRAS 360° foi criada com a senha informada — 6 meses grátis, depois R$ 9,90/mês por empresa via Pix Automático.","Your EDRAS 360° account was created with the password provided — 6 months free, then R$ 9.90/month per company via Pix Automático.","Su cuenta de EDRAS 360° fue creada con la contraseña informada — 6 meses gratis, después R$ 9,90/mes por empresa vía Pix Automático."],
  ["Entrar no EDRAS 360°","Sign in to EDRAS 360°","Ingresar a EDRAS 360°"],
  ["🖨️ Imprimir minha via","🖨️ Print my copy","🖨️ Imprimir mi copia"],
  ["Voltar ao site","Back to the site","Volver al sitio"],
  ["Contrato de Adesão — EDRAS 360°","Membership Contract — EDRAS 360°","Contrato de Adhesión — EDRAS 360°"],
  ["Data e hora da assinatura:","Signature date and time:","Fecha y hora de la firma:"],
  ["A imagem deve ter no máximo 500 KB.","The image must be at most 500 KB.","La imagen debe tener como máximo 500 KB."],
  ["Informe seu nome completo.","Please enter your full name.","Informe su nombre completo."],
  ["Informe seu CPF ou CNPJ.","Please enter your CPF or CNPJ.","Informe su CPF o CNPJ."],
  ["Informe um e-mail válido.","Please enter a valid email.","Informe un correo válido."],
  ["É obrigatório aceitar o termo LGPD para assinar.","You must accept the LGPD term to sign.","Es obligatorio aceptar el término LGPD para firmar."],
  ["Desenhe sua assinatura no quadro acima.","Draw your signature in the box above.","Dibuje su firma en el cuadro anterior."],
  ["Digite seu nome completo como assinatura.","Type your full name as your signature.","Digite su nombre completo como firma."],
  ["Envie uma foto da sua assinatura.","Send a photo of your signature.","Envíe una foto de su firma."],
  ["Crie uma senha de acesso com no mínimo 8 caracteres.","Create an access password with at least 8 characters.","Cree una contraseña de acceso con un mínimo de 8 caracteres."],
  ["A confirmação da senha não confere.","The password confirmation doesn't match.","La confirmación de la contraseña no coincide."],
  ["É obrigatório autorizar o Pix Automático para criar a conta (o débito de R$ 9,90/mês só começa após os 6 meses grátis).","You must authorize Pix Automático to create the account (the R$ 9.90/month debit only starts after the 6 free months).","Es obligatorio autorizar el Pix Automático para crear la cuenta (el débito de R$ 9,90/mes solo comienza tras los 6 meses gratis)."],
  ["Registrando sua assinatura...","Recording your signature...","Registrando su firma..."],
  ["Não foi possível registrar a assinatura. Tente novamente.","We couldn't record your signature. Please try again.","No fue posible registrar la firma. Inténtelo de nuevo."]
  ,
  /* ===== Entrar (/entrar): login, recuperação, troca de senha, Pix ===== */
  ["EDRAS 360° — Análise de Crédito, BACEN/SCR & Governança","EDRAS 360° — Credit Analysis, BACEN/SCR & Governance","EDRAS 360° — Análisis de Crédito, BACEN/SCR y Gobernanza"],
  ["Consultoria Empresarial, Análise de Crédito, BACEN & Governança","Business Consulting, Credit Analysis, BACEN & Governance","Consultoría Empresarial, Análisis de Crédito, BACEN y Gobernanza"],
  ["Selecione o Perfil de Acesso","Select the Access Profile","Seleccione el Perfil de Acceso"],
  ["Portal do Cliente","Client Portal","Portal del Cliente"],
  ["EDRAS Administrador","EDRAS Administrator","EDRAS Administrador"],
  ["E-mail Corporativo","Corporate Email","Correo Corporativo"],
  ["Senha de Acesso","Access Password","Contraseña de Acceso"],
  ["Termo de Consentimento LGPD (Lei nº 13.709/2018):","LGPD Consent Term (Law No. 13,709/2018):","Término de Consentimiento LGPD (Ley nº 13.709/2018):"],
  ["Autorizo o tratamento seguro e criptografado dos dados fiscais (e-CAC), bancários (Open Finance), BACEN/SCR e IRPF exclusivamente para diagnóstico empresarial, modelagem de risco e parecer de crédito no EDRAS 360°, com direito de revogação a qualquer momento.","I authorize the secure, encrypted processing of tax (e-CAC), banking (Open Finance), BACEN/SCR and IRPF data exclusively for business diagnosis, risk modeling and credit opinion in EDRAS 360°, with the right to revoke at any time.","Autorizo el tratamiento seguro y cifrado de los datos fiscales (e-CAC), bancarios (Open Finance), BACEN/SCR e IRPF exclusivamente para diagnóstico empresarial, modelado de riesgo y dictamen de crédito en EDRAS 360°, con derecho de revocación en cualquier momento."],
  ["Entrar no Sistema","Sign in to the System","Ingresar al Sistema"],
  ["Esqueci a senha ou o e-mail","I forgot my password or email","Olvidé la contraseña o el correo"],
  ["E-mail cadastrado","Registered email","Correo registrado"],
  ["Enviar pedido de recuperação","Send recovery request","Enviar pedido de recuperación"],
  ["Não lembra nem o e-mail?","Don't remember the email either?","¿No recuerda ni el correo?"],
  ["Fale no WhatsApp","Talk on WhatsApp","Hable por WhatsApp"],
  ["Ainda não é cliente?","Not a client yet?","¿Aún no es cliente?"],
  ["Conheça o EDRAS e receba o relatório 360°","Discover EDRAS and receive the 360° report","Conozca EDRAS y reciba el informe 360°"],
  ["Você entrou com uma senha temporária. Crie uma nova senha para continuar.","You signed in with a temporary password. Create a new password to continue.","Usted ingresó con una contraseña temporal. Cree una nueva contraseña para continuar."],
  ["Nova senha (mínimo 8 caracteres)","New password (minimum 8 characters)","Nueva contraseña (mínimo 8 caracteres)"],
  ["Confirme a nova senha","Confirm the new password","Confirme la nueva contraseña"],
  ["Salvar nova senha e entrar","Save new password and sign in","Guardar nueva contraseña e ingresar"],
  ["Sair sem trocar","Sign out without changing","Salir sin cambiar"],
  ["Compra Antecipada — R$ 30,00 via Pix, 12 meses isentos.","Advance Purchase — R$ 30.00 via Pix, 12 months exempt.","Compra Anticipada — R$ 30,00 vía Pix, 12 meses exentos."],
  ["Pix copia e cola","Pix copy-and-paste","Pix copia y pega"],
  ["Sair","Sign out","Salir"],
  ["QR Code Pix","Pix QR Code","Código QR Pix"],
  ["Conformidade Lei 13.709/2018","Compliance with Law 13,709/2018","Conformidad Ley 13.709/2018"],
  ["Informe seu e-mail e senha.","Please enter your email and password.","Informe su correo y contraseña."],
  ["É obrigatório aceitar o Termo de Consentimento LGPD (Lei nº 13.709/2018) para prosseguir.","You must accept the LGPD Consent Term (Law No. 13,709/2018) to proceed.","Es obligatorio aceptar el Término de Consentimiento LGPD (Ley nº 13.709/2018) para continuar."],
  ["Não foi possível validar o acesso. Tente novamente.","We couldn't validate your access. Please try again.","No fue posible validar el acceso. Inténtelo de nuevo."],
  ["Informe o e-mail cadastrado.","Please enter the registered email.","Informe el correo registrado."],
  ["Não foi possível registrar o pedido. Tente novamente.","We couldn't record the request. Please try again.","No fue posible registrar el pedido. Inténtelo de nuevo."],
  ["A nova senha deve ter no mínimo 8 caracteres.","The new password must be at least 8 characters.","La nueva contraseña debe tener un mínimo de 8 caracteres."],
  ["A confirmação não confere com a nova senha.","The confirmation doesn't match the new password.","La confirmación no coincide con la nueva contraseña."],
  ["Não foi possível trocar a senha. Tente novamente.","We couldn't change the password. Please try again.","No fue posible cambiar la contraseña. Inténtelo de nuevo."],
  ["Não foi possível gerar o Pix. Tente novamente.","We couldn't generate the Pix. Please try again.","No fue posible generar el Pix. Inténtelo de nuevo."],
  ["Não foi possível carregar o relatório. Tente novamente.","We couldn't load the report. Please try again.","No fue posible cargar el informe. Inténtelo de nuevo."],
  /* Painel: barra superior e títulos principais (aprofundamento fica em PT) */
  ["Período:","Period:","Período:"],
  ["até","to","hasta"],
  ["Recalcular 360°","Recalculate 360°","Recalcular 360°"],
  ["Configurações & BACEN","Settings & BACEN","Configuraciones y BACEN"],
  ["LGPD Ativo","LGPD Active","LGPD Activo"],
  ["LGPD Revogado","LGPD Revoked","LGPD Revocado"],
  /* Selo do ecossistema: verde só com a ponte autorizada no LcA-ERP */
  ["LcA Dash AI — ecossistema ligado","LcA Dash AI — ecosystem connected","LcA Dash AI — ecosistema conectado"],
  ["Sem plano","No plan","Sin plan"],
  ["EDRAS 360° — 6 meses grátis, depois R$ 9,90/mês","EDRAS 360° — 6 months free, then R$ 9.90/month","EDRAS 360° — 6 meses gratis, luego R$ 9,90/mes"],
  ["LcA EDRAS 360","LcA EDRAS 360","LcA EDRAS 360"],
  ["Ecossistema ligado: LcA-ERP e EDRAS 360° conectados e autorizados.","Ecosystem connected: LcA-ERP and EDRAS 360° are linked and authorized.","Ecosistema conectado: LcA-ERP y EDRAS 360° están vinculados y autorizados."],
  ["A empresa ainda não autorizou (ou revogou) a ponte no painel do LcA-ERP.","The company has not authorized (or has revoked) the bridge in the LcA-ERP panel.","La empresa aún no autorizó (o revocó) el puente en el panel de LcA-ERP."],
  ["Esta empresa ainda não está vinculada a uma empresa do LcA-ERP.","This company is not yet linked to an LcA-ERP company.","Esta empresa aún no está vinculada a una empresa de LcA-ERP."],
  ["A assinatura do EDRAS 360° está cancelada.","The EDRAS 360° subscription is cancelled.","La suscripción de EDRAS 360° está cancelada."],
  ["A ponte com o LcA-ERP não está configurada.","The bridge to LcA-ERP is not configured.","El puente con LcA-ERP no está configurado."],
  ["Não foi possível falar com o LcA-ERP agora para confirmar o estado.","Could not reach LcA-ERP right now to confirm the status.","No fue posible contactar a LcA-ERP ahora para confirmar el estado."],
  ["O estado da ponte não pôde ser confirmado no LcA-ERP.","The bridge status could not be confirmed in LcA-ERP.","El estado del puente no pudo confirmarse en LcA-ERP."],
  ["Ecossistema não confirmado: LcA-ERP e EDRAS 360° ainda não estão ligados para esta empresa.","Ecosystem not confirmed: LcA-ERP and EDRAS 360° are not yet linked for this company.","Ecosistema no confirmado: LcA-ERP y EDRAS 360° aún no están vinculados para esta empresa."],
  ["Cliente","Client","Cliente"],
  ["1. Visão Geral, Score Atual × Futuro","1. Overview, Current × Future Score","1. Visión General, Score Actual × Futuro"],
  ["2. e-CAC, BACEN & Open Finance","2. e-CAC, BACEN & Open Finance","2. e-CAC, BACEN y Open Finance"],
  ["3. Risco & Governança","3. Risk & Governance","3. Riesgo y Gobernanza"],
  ["4. Config: Banco / BACEN / IRPF / Livro / LGPD","4. Config: Bank / BACEN / IRPF / Ledger / LGPD","4. Config: Banco / BACEN / IRPF / Libro / LGPD"],
  ["5. Relatório Crédito, Risco & PDF","5. Credit, Risk & PDF Report","5. Informe Crédito, Riesgo y PDF"],
  ["Score Atual vs. Score Futuro (Projeto)","Current Score vs. Future Score (Project)","Score Actual vs. Score Futuro (Proyecto)"],
  ["Potencial de Alta com Projeto","Upside Potential with Project","Potencial de Subida con Proyecto"],
  ["Nível de Confiança: —","Confidence Level: —","Nivel de Confianza: —"],
  ["Risco de Negócio & Rating Crédito","Business Risk & Credit Rating","Riesgo de Negocio y Rating de Crédito"],
  ["Receita Bruta do Período","Gross Revenue for the Period","Ingresos Brutos del Período"],
  ["Período selecionado","Selected period","Período seleccionado"],
  ["Margem Líquida Pós-Tributos","Net Margin After Taxes","Margen Neto Post-Impuestos"],
  ["Alíquota e-CAC descontada","e-CAC tax rate deducted","Alícuota e-CAC descontada"],
  ["Radar de Maturidade: Atual × Pós-Projeto","Maturity Radar: Current × Post-Project","Radar de Madurez: Actual × Post-Proyecto"],
  ["Receita × Custos (Evolução)","Revenue × Costs (Trend)","Ingresos × Costos (Evolución)"],
  ["Composição de Recebíveis","Receivables Composition","Composición de Cuentas por Cobrar"],
  ["Diagnósticos & Planos de Ação Prioritários","Priority Diagnoses & Action Plans","Diagnósticos y Planes de Acción Prioritarios"],
  ["Área","Area","Área"],
  ["Diagnóstico Identificado","Diagnosis Identified","Diagnóstico Identificado"],
  ["Ação Recomendada","Recommended Action","Acción Recomendada"],
  ["Cadastro do Cliente","Client Registration","Registro del Cliente"],
  ["Sucessão Patrimonial","Estate Succession","Sucesión Patrimonial"],
  ["Planejamento Fiscal","Tax Planning","Planificación Fiscal"],
  ["Atualizar Carteira","Refresh Portfolio","Actualizar Cartera"],
  ["Consentimento Ativo & Assinado","Consent Active & Signed","Consentimiento Activo y Firmado"],
  ["Consentimento Revogado pelo Titular","Consent Revoked by the Data Subject","Consentimiento Revocado por el Titular"],
  /* Mensagens comuns genéricas */
  ["Carregando...","Loading...","Cargando..."],
  ["Aguarde...","Please wait...","Espere..."],
  ["Salvo com sucesso!","Saved successfully!","¡Guardado con éxito!"],
  ["Erro ao salvar. Tente novamente.","Error saving. Please try again.","Error al guardar. Inténtelo de nuevo."],
  ["Sessão expirada. Faça login novamente.","Session expired. Please sign in again.","Sesión expirada. Inicie sesión de nuevo."],
  /* ===== Console admin e telas internas ===== */
  ["Excluir lead","Delete lead","Eliminar lead"],
  ["Cancelar","Cancel","Cancelar"],
  ["Excluir","Delete","Eliminar"],
  ["EDRAS Administrador — Carteira de Consultoria 360°","EDRAS Administrator — 360° Consulting Portfolio","EDRAS Administrador — Cartera de Consultoría 360°"],
  ["EDRAS Administrador — Consultoria Empresarial 360°","EDRAS Administrator — 360° Business Consulting","EDRAS Administrador — Consultoría Empresarial 360°"],
  ["Entrar no EDRAS 360°","Sign in to EDRAS 360°","Ingresar a EDRAS 360°"],
  ["Consultoria — Cadastro, Sucessão & Planejamento Fiscal","Consulting — Registration, Succession & Tax Planning","Consultoría — Registro, Sucesión y Planificación Fiscal"],
  ["Áreas do administrador: cadastro completo do cliente, sucessão patrimonial e planejamento fiscal. Os leads do site público entram pelo Cadastro do Cliente.","Administrator areas: full client registration, estate succession and tax planning. Leads from the public website come in through Client Registration.","Áreas del administrador: registro completo del cliente, sucesión patrimonial y planificación fiscal. Los leads del sitio público entran por el Registro del Cliente."],
  ["Cadastro do Cliente","Client Registration","Registro del Cliente"],
  ["Sucessão Patrimonial","Estate Succession","Sucesión Patrimonial"],
  ["Planejamento Fiscal","Tax Planning","Planificación Fiscal"],
  ["Carteira de Empresas Clientes","Client Company Portfolio","Cartera de Empresas Clientes"],
  ["Empresas:","Companies:","Empresas:"],
  ["Faturamento mensal total:","Total monthly revenue:","Facturación mensual total:"],
  ["Potencial de receita EDRAS:","EDRAS revenue potential:","Potencial de ingresos EDRAS:"],
  ["Setor","Industry","Sector"],
  ["Score 360°","360° Score","Score 360°"],
  ["Nível de Confiança","Confidence Level","Nivel de Confianza"],
  ["Faturamento mensal","Monthly revenue","Facturación mensual"],
  ["Margem líquida","Net margin","Margen neto"],
  ["Saldo caixa","Cash balance","Saldo de caja"],
  ["CET médio","Average CET (effective cost)","CET promedio"],
  ["Status CND","CND status (tax clearance)","Estado CND (certificado fiscal)"],
  ["Oportunidades","Opportunities","Oportunidades"],
  ["Potencial receita EDRAS","EDRAS revenue potential","Potencial de ingresos EDRAS"],
  ["Ação","Action","Acción"],
  ["Ponte LcA-ERP — diagnóstico autorizado","LcA-ERP Bridge — authorized diagnosis","Puente LcA-ERP — diagnóstico autorizado"],
  ["Informe o código (número) da empresa no LcA-ERP e gere o diagnóstico a partir do resumo que ela autorizou. A empresa precisa autorizar no painel do LcA-ERP (autorização registrada e revogável); sem autorização, nenhum dado é liberado. O diagnóstico é montado na hora e nada fica gravado aqui.","Enter the company's code (number) in LcA-ERP and generate the diagnosis from the summary it authorized. The company must authorize it in the LcA-ERP panel (recorded and revocable authorization); without authorization, no data is released. The diagnosis is built on the spot and nothing is stored here.","Informe el código (número) de la empresa en LcA-ERP y genere el diagnóstico a partir del resumen que autorizó. La empresa debe autorizar en el panel de LcA-ERP (autorización registrada y revocable); sin autorización, ningún dato se libera. El diagnóstico se arma al momento y nada queda guardado aquí."],
  ["Código da empresa no LcA-ERP","Company code in LcA-ERP","Código de la empresa en LcA-ERP"],
  ["Gerar diagnóstico","Generate diagnosis","Generar diagnóstico"],
  ["Vínculo do ecossistema (selo LcA Dash AI)","Ecosystem link (LcA Dash AI seal)","Vínculo del ecosistema (sello LcA Dash AI)"],
  ["Vincule a empresa do EDRAS 360° ao código dela no LcA-ERP. Com o vínculo feito e a ponte autorizada no painel do ERP, o selo fica verde","Link the EDRAS 360° company to its code in LcA-ERP. With the link made and the bridge authorized in the ERP panel, the seal turns green","Vincule la empresa de EDRAS 360° a su código en LcA-ERP. Con el vínculo hecho y el puente autorizado en el panel del ERP, el sello se pone verde"],
  ["para o cliente e aqui no console; sem autorização, revogado ou sem vínculo, fica vermelho","for the client and here in the console; without authorization, revoked or unlinked, it stays red","para el cliente y aquí en la consola; sin autorización, revocado o sin vínculo, queda rojo"],
  ["Empresa no EDRAS 360°","Company in EDRAS 360°","Empresa en EDRAS 360°"],
  ["Carregando empresas…","Loading companies…","Cargando empresas…"],
  ["Vincular ao código acima","Link to the code above","Vincular al código de arriba"],
  ["Desvincular","Unlink","Desvincular"],
  /* Ponte: seção Pessoas do diagnóstico (eNPS ou sem dados) */
  ["Pessoas","People","Personas"],
  ["Melhor empresa para se trabalhar (clima/eNPS):","Best company to work for (climate/eNPS):","Mejor empresa para trabajar (clima/eNPS):"],
  ["sem dados","no data","sin datos"],
  ["resposta(s)","response(s)","respuesta(s)"],
  ["fonte:","source:","fuente:"],
  ["nenhuma pesquisa de clima registrada no ERP; índice não inventado","no climate survey recorded in the ERP; index not invented","ninguna encuesta de clima registrada en el ERP; índice no inventado"],
  ["Vagas não preenchidas:","Unfilled openings:","Vacantes sin cubrir:"],
  ["Vagas abertas:","Open positions:","Vacantes abiertas:"],
  ["Candidatos em processo:","Candidates in process:","Candidatos en proceso:"],
  ["por etapa:","by stage:","por etapa:"],
  ["Banco de talentos:","Talent pool:","Banco de talentos:"],
  ["Contratações:","Hires:","Contrataciones:"],
  ["Sem dados de pessoas no resumo do ERP.","No people data in the ERP summary.","Sin datos de personas en el resumen del ERP."],
  /* Ponte: avaliação de pessoas (AGP) na seção Pessoas */
  ["Avaliação de pessoas (AGP):","People assessment (AGP):","Evaluación de personas (AGP):"],
  ["média","average","promedio"],
  ["de 5","out of 5","de 5"],
  ["avaliado(s)","assessed","evaluado(s)"],
  ["distribuição:","distribution:","distribución:"],
  ["período:","period:","período:"],
  ["nenhuma avaliação AGP registrada no ERP; índice não inventado","no AGP assessment recorded in the ERP; index not invented","ninguna evaluación AGP registrada en el ERP; índice no inventado"],
  /* Ponte: avaliação de liderança na seção Pessoas (média/respostas/período reaproveitam as entradas acima) */
  ["Avaliação de liderança:","Leadership assessment:","Evaluación de liderazgo:"],
  ["nenhuma avaliação de liderança registrada no ERP; índice não inventado","no leadership assessment recorded in the ERP; index not invented","ninguna evaluación de liderazgo registrada en el ERP; índice no inventado"],
  ["Achados","Findings","Hallazgos"],
  ["Recuperação de senha — pedidos","Password recovery — requests","Recuperación de contraseña — solicitudes"],
  ["Senha temporária gerada (mostrada uma única vez):","Temporary password generated (shown only once):","Contraseña temporal generada (mostrada una única vez):"],
  ["Copiar senha","Copy password","Copiar contraseña"],
  ["Ocultar","Hide","Ocultar"],
  ["Usuário","User","Usuario"],
  ["Pedido em","Requested on","Solicitado el"],
  ["Expira em","Expires on","Vence el"],
  ["Visitas às páginas públicas","Visits to the public pages","Visitas a las páginas públicas"],
  ["Hoje:","Today:","Hoy:"],
  ["Últimos 7 dias:","Last 7 days:","Últimos 7 días:"],
  ["Últimos 30 dias:","Last 30 days:","Últimos 30 días:"],
  ["Por página (30 dias)","By page (30 days)","Por página (30 días)"],
  ["Por origem (30 dias)","By source (30 days)","Por origen (30 días)"],
  ["Por dispositivo (30 dias)","By device (30 days)","Por dispositivo (30 días)"],
  ["Últimos acessos","Latest visits","Últimos accesos"],
  ["Data/hora","Date/time","Fecha/hora"],
  ["Página","Page","Página"],
  ["Origem","Source","Origen"],
  ["Dispositivo","Device","Dispositivo"],
  ["Dados da LcAdvisory — CNPJ e links","LcAdvisory details — CNPJ and links","Datos de LcAdvisory — CNPJ y enlaces"],
  ["CNPJ da LcAdvisory","LcAdvisory CNPJ","CNPJ de LcAdvisory"],
  ["Confira com atenção — é o CNPJ que aparece no contrato.","Check carefully — this is the CNPJ shown in the contract.","Revise con atención — es el CNPJ que aparece en el contrato."],
  ["Link do Facebook","Facebook link","Enlace de Facebook"],
  ["Link do LinkedIn","LinkedIn link","Enlace de LinkedIn"],
  ["Link da FranQ","FranQ link","Enlace de FranQ"],
  ["Salvar dados da LcAdvisory","Save LcAdvisory details","Guardar datos de LcAdvisory"],
  ["Plano do EDRAS 360°","EDRAS 360° plan","Plan de EDRAS 360°"],
  ["Ecossistema não confirmado: informe o código da empresa no LcA-ERP no card da ponte.","Ecosystem not confirmed: enter the company code in LcA-ERP in the bridge card.","Ecosistema no confirmado: informe el código de la empresa en LcA-ERP en la tarjeta del puente."],
  ["Antecipado","Advance Purchase","Compra Anticipada"],
  ["Termo de adesão","Membership terms","Término de adhesión"],
  ["EDRAS 360° — termo de adesão","EDRAS 360° — membership terms","EDRAS 360° — término de adhesión"],
  ["Voltar","Back","Volver"],
  /* ===== Dashboard interno do cliente (consistência total PT/EN/ES) ===== */
  ["⚠ Dados de demonstração — nenhum lançamento contábil, posição fiscal (e-CAC) ou conta (Open Finance) foi encontrado para esta empresa. Os valores exibidos são exemplos. Cadastre os dados reais para ver o relatório da sua empresa.","⚠ Demonstration data — no accounting entries, tax position (e-CAC) or account (Open Finance) were found for this company. The values shown are examples. Register the real data to see your company's report.","⚠ Datos de demostración — no se encontró ningún asiento contable, posición fiscal (e-CAC) ni cuenta (Open Finance) para esta empresa. Los valores mostrados son ejemplos. Registre los datos reales para ver el informe de su empresa."],
  ["2. e-CAC, BACEN & Open Finance","2. e-CAC, BACEN & Open Finance","2. e-CAC, BACEN y Open Finance"],
  ["Rating BACEN: B • Risco Moderado","BACEN Rating: B • Moderate Risk","Rating BACEN: B • Riesgo Moderado"],
  ["Captação Fiscal (e-CAC), BACEN (SCR) & Open Finance","Tax Capture (e-CAC), BACEN (SCR) & Open Finance","Captación Fiscal (e-CAC), BACEN (SCR) y Open Finance"],
  ["Sincronize passivos tributários, exposição no Sistema Financeiro Nacional (SCR) e saldos bancários.","Synchronize tax liabilities, exposure in the National Financial System (SCR) and bank balances.","Sincronice pasivos tributarios, exposición en el Sistema Financiero Nacional (SCR) y saldos bancarios."],
  ["e-CAC: Pendente Arquivo","e-CAC: File Pending","e-CAC: Archivo Pendiente"],
  ["BACEN SCR: Sincronizado","BACEN SCR: Synchronized","BACEN SCR: Sincronizado"],
  ["Open Finance: Ativo","Open Finance: Active","Open Finance: Activo"],
  ["1. Situação Fiscal (Portal e-CAC)","1. Tax Situation (e-CAC Portal)","1. Situación Fiscal (Portal e-CAC)"],
  ["Subir","Upload","Subir"],
  ["Situação Fiscal (PDF)","Tax Situation (PDF)","Situación Fiscal (PDF)"],
  ["Selecionar Arquivo e-CAC","Select e-CAC File","Seleccionar Archivo e-CAC"],
  ["Regime Tributário","Tax Regime","Régimen Tributario"],
  ["Simples Nacional","Simples Nacional (simplified regime)","Simples Nacional (régimen simplificado)"],
  ["Lucro Presumido","Presumed Profit","Lucro Presumido (beneficio presunto)"],
  ["Lucro Real","Actual Profit","Lucro Real (beneficio real)"],
  ["Alíquota Efetiva (%)","Effective Tax Rate (%)","Alícuota Efectiva (%)"],
  ["Regular","Regular","Regular"],
  ["Positiva c/ Efeito","Positive with Effect","Positiva con Efecto"],
  ["Irregular","Irregular","Irregular"],
  ["Débitos Abertos (R$)","Open Debts (R$)","Débitos Abiertos (R$)"],
  ["Parcelamento/Mês (R$)","Installment Plan/Month (R$)","Cuotas/Mes (R$)"],
  ["Salvar Dados Fiscais","Save Tax Data","Guardar Datos Fiscales"],
  ["2. Contas, Limites & BACEN (SCR / Open Finance)","2. Accounts, Limits & BACEN (SCR / Open Finance)","2. Cuentas, Límites y BACEN (SCR / Open Finance)"],
  ["Configurar BACEN / SCR","Configure BACEN / SCR","Configurar BACEN / SCR"],
  ["Saldo Caixa","Cash Balance","Saldo de Caja"],
  ["Endividamento SCR","SCR Debt","Endeudamiento SCR"],
  ["CET Médio","Average CET","CET Promedio"],
  ["Saldo","Balance","Saldo"],
  ["Limite / Linha","Limit / Credit Line","Límite / Línea"],
  ["Subir extrato","Upload statement","Subir extracto"],
  ["Importar Extrato","Import Statement","Importar Extracto"],
  ["Estratégia & Governança","Strategy & Governance","Estrategia y Gobernanza"],
  ["Calcule os parâmetros para projetar o Score Futuro, o Risco de Negócio e o Relatório de Analista de Crédito.","Calculate the parameters to project the Future Score, Business Risk and the Credit Analyst Report.","Calcule los parámetros para proyectar el Score Futuro, el Riesgo de Negocio y el Informe de Analista de Crédito."],
  ["Objetivo Estratégico","Strategic Objective","Objetivo Estratégico"],
  ["1. Maximizar Lucro Líquido & Margem","1. Maximize Net Profit & Margin","1. Maximizar Lucro Neto y Margen"],
  ["2. Blindagem Patrimonial (Real × Dólar × Ouro)","2. Asset Shielding (Real × Dollar × Gold)","2. Blindaje Patrimonial (Real × Dólar × Oro)"],
  ["3. Governança Corporativa, Pró-Labore & Sucessão","3. Corporate Governance, Pro-Labore & Succession","3. Gobernanza Corporativa, Pro-Labore y Sucesión"],
  ["4. Aceleração de Caixa & Expansão","4. Cash Acceleration & Expansion","4. Aceleración de Caja y Expansión"],
  ["Faturamento Mensal (R$)","Monthly Revenue (R$)","Facturación Mensual (R$)"],
  ["% Vendas no Crédito / Antecipadas","% Credit / Advanced Sales","% Ventas a Crédito / Anticipadas"],
  ["Margem Operacional (%) & Caixa Consolidado (R$)","Operating Margin (%) & Consolidated Cash (R$)","Margen Operacional (%) y Caja Consolidada (R$)"],
  ["Cotações: Dólar (R$) | Ouro (R$/g)","Quotes: Dollar (R$) | Gold (R$/g)","Cotizaciones: Dólar (R$) | Oro (R$/g)"],
  ["Parâmetros de Governança & Sucessão","Governance & Succession Parameters","Parámetros de Gobernanza y Sucesión"],
  ["Pró-Labore Alvo (R$)","Target Pro-Labore (R$)","Pro-Labore Objetivo (R$)"],
  ["Horizonte (Anos)","Horizon (Years)","Horizonte (Años)"],
  ["Exposição Custos Dolarizados (%)","Dollarized Cost Exposure (%)","Exposición a Costos Dolarizados (%)"],
  ["Executar Cálculo & Modelagem de Crédito","Run Calculation & Credit Modeling","Ejecutar Cálculo y Modelado de Crédito"],
  ["Calcula o Score Atual × Futuro, a % de Risco de Negócio e atualiza o Relatório Padronizado de Analista de Crédito.","Calculates the Current × Future Score, the Business Risk % and updates the Standardized Credit Analyst Report.","Calcula el Score Actual × Futuro, el % de Riesgo de Negocio y actualiza el Informe Estandarizado de Analista de Crédito."],
  ["Calcular Estratégia, Score & Risco","Calculate Strategy, Score & Risk","Calcular Estrategia, Score y Riesgo"],
  ["Projeção de Score (Atual × Pós-Projeto) & Matriz de Risco de Negócio","Score Projection (Current × Post-Project) & Business Risk Matrix","Proyección de Score (Actual × Post-Proyecto) y Matriz de Riesgo de Negocio"],
  ["Score Atual (Hoje)","Current Score (Today)","Score Actual (Hoy)"],
  ["Base BACEN + e-CAC + Caixa","BACEN + e-CAC + Cash Base","Base BACEN + e-CAC + Caja"],
  ["Score Futuro (Com Projeto)","Future Score (With Project)","Score Futuro (Con Proyecto)"],
  ["+15 pts após implantação","+15 pts after implementation","+15 pts tras la implantación"],
  ["% Risco de Negócio Atual","% Current Business Risk","% Riesgo de Negocio Actual"],
  ["Cai para 8,4% com o projeto","Drops to 8.4% with the project","Baja a 8,4% con el proyecto"],
  ["Rating BACEN & Capacidade","BACEN Rating & Capacity","Rating BACEN y Capacidad"],
  ["Parcela segura: R$ 0,00/mês","Safe installment: R$ 0.00/month","Cuota segura: R$ 0,00/mes"],
  ["Confronto Estratégico de Ativos & Eficiência de Caixa (12 Meses)","Strategic Asset Comparison & Cash Efficiency (12 Months)","Confronto Estratégico de Activos y Eficiencia de Caja (12 Meses)"],
  ["Ativo / Instrumento","Asset / Instrument","Activo / Instrumento"],
  ["Alocação","Allocation","Asignación"],
  ["Valor Mensal / Reserva","Monthly Amount / Reserve","Valor Mensual / Reserva"],
  ["Retorno / Proteção (12m)","Return / Protection (12m)","Retorno / Protección (12m)"],
  ["Função no Caixa","Role in Cash","Función en la Caja"],
  ["Resultado Governança & Previdência PJ","Governance & Corporate Pension Result","Resultado Gobernanza y Previsión PJ"],
  ["Lucro Líquido Real","Real Net Profit","Lucro Neto Real"],
  ["+R$ 0,00 eficiência MP","+R$ 0.00 MP efficiency","+R$ 0,00 eficiencia MP"],
  ["Patrimônio (","Net Worth (","Patrimonio ("],
  ["anos)","years)","años)"],
  ["Projeção real líquida","Real net projection","Proyección real neta"],
  ["Checklist com Prazos","Checklist with Deadlines","Checklist con Plazos"],
  ["CENTRAL DE INTEGRAÇÕES, BACEN & GOVERNANÇA LGPD","INTEGRATIONS, BACEN & LGPD GOVERNANCE CENTER","CENTRAL DE INTEGRACIONES, BACEN Y GOBERNANZA LGPD"],
  ["Configurações: Banco, BACEN/SCR, IRPF Carteira, Recebíveis, Livro & LGPD","Settings: Bank, BACEN/SCR, IRPF Portfolio, Receivables, Ledger & LGPD","Configuraciones: Banco, BACEN/SCR, IRPF Cartera, Recibibles, Libro y LGPD"],
  ["Gerencie todas as conexões oficiais e o termo de consentimento LGPD do cliente.","Manage all official connections and the client's LGPD consent term.","Gestione todas las conexiones oficiales y el término de consentimiento LGPD del cliente."],
  ["Conformidade LGPD Lei 13.709/2018","LGPD Compliance Law 13,709/2018","Conformidad LGPD Ley 13.709/2018"],
  ["1. Conector Banco","1. Bank Connector","1. Conector Banco"],
  ["2. BACEN / SCR & Registrato","2. BACEN / SCR & Registrato","2. BACEN / SCR y Registrato"],
  ["3. IRPF & Carteira","3. IRPF & Portfolio","3. IRPF y Cartera"],
  ["4. Recebíveis","4. Receivables","4. Recibibles"],
  ["5. Livro Eletrônico","5. Electronic Ledger","5. Libro Electrónico"],
  ["6. Termo & Auditoria LGPD","6. LGPD Term & Audit","6. Término y Auditoría LGPD"],
  ["7. Conector IA & Ferramentas","7. AI Connector & Tools","7. Conector IA y Herramientas"],
  ["Credenciais API Bancária & Open Finance","Bank API & Open Finance Credentials","Credenciales API Bancaria y Open Finance"],
  ["Instituição Bancária / Gateway","Banking Institution / Gateway","Institución Bancaria / Gateway"],
  ["Mercado Pago PJ (API Checkout + Saldo)","Mercado Pago PJ (Checkout API + Balance)","Mercado Pago PJ (API Checkout + Saldo)"],
  ["Banco Bradesco PJ (Open Finance / API Extrato)","Banco Bradesco PJ (Open Finance / Statement API)","Banco Bradesco PJ (Open Finance / API Extracto)"],
  ["Itaú Empresas (Open Finance / Pix API)","Itaú Empresas (Open Finance / Pix API)","Itaú Empresas (Open Finance / Pix API)"],
  ["Banco do Brasil PJ","Banco do Brasil PJ","Banco do Brasil PJ"],
  ["Sicoob / Sicredi Cooperativa","Sicoob / Sicredi Cooperative","Sicoob / Sicredi Cooperativa"],
  ["Client ID / Chave API","Client ID / API Key","Client ID / Clave API"],
  ["Agência / Conta PJ","Branch / Corporate Account","Agencia / Cuenta PJ"],
  ["Saldo Atual Sincronizado (R$)","Current Synchronized Balance (R$)","Saldo Actual Sincronizado (R$)"],
  ["Limite Crédito Aprovado (R$)","Approved Credit Limit (R$)","Límite de Crédito Aprobado (R$)"],
  ["Conectar & Sincronizar Conta Bancária","Connect & Synchronize Bank Account","Conectar y Sincronizar Cuenta Bancaria"],
  ["Contas Bancárias Ativas","Active Bank Accounts","Cuentas Bancarias Activas"],
  ["Banco / Conta","Bank / Account","Banco / Cuenta"],
  ["Limite","Limit","Límite"],
  ["Status","Status","Estado"],
  ["API Direta","Direct API","API Directa"],
  ["Ativo","Active","Activo"],
  ["Conector BACEN — SCR (Sistema de Informações de Créditos)","BACEN Connector — SCR (Credit Information System)","Conector BACEN — SCR (Sistema de Información de Créditos)"],
  ["Importar Relatório","Import Report","Importar Informe"],
  ["Registrato / SCR BACEN (PDF ou JSON)","Registrato / SCR BACEN (PDF or JSON)","Registrato / SCR BACEN (PDF o JSON)"],
  ["Subir Relatório SCR BACEN","Upload SCR BACEN Report","Subir Informe SCR BACEN"],
  ["Carteira Ativa SCR Total (R$)","Total Active SCR Portfolio (R$)","Cartera Activa SCR Total (R$)"],
  ["Parcela Mensal Dívidas SFN (R$)","Monthly SFN Debt Installment (R$)","Cuota Mensual Deudas SFN (R$)"],
  ["Crédito Vencido / Atraso SCR (R$)","Overdue Credit / SCR Arrears (R$)","Crédito Vencido / Atraso SCR (R$)"],
  ["Prejuízo / Restritivo BACEN","Loss / BACEN Restriction","Perjuicio / Restrictivo BACEN"],
  ["Não (0 ocorrências)","No (0 occurrences)","No (0 ocurrencias)"],
  ["Sim (Apontamento ativo)","Yes (Active record)","Sí (Registro activo)"],
  ["Sincronizar SCR BACEN & Recalcular Risco","Synchronize SCR BACEN & Recalculate Risk","Sincronizar SCR BACEN y Recalcular Riesgo"],
  ["Posição Consolidada no Sistema Financeiro Nacional (BACEN)","Consolidated Position in the National Financial System (BACEN)","Posición Consolidada en el Sistema Financiero Nacional (BACEN)"],
  ["Modalidade SCR","SCR Modality","Modalidad SCR"],
  ["Saldo Devedor","Outstanding Balance","Saldo Deudor"],
  ["Vencido","Overdue","Vencido"],
  ["Classificação","Classification","Clasificación"],
  ["Capital de Giro / Pronampe","Working Capital / Pronampe","Capital de Trabajo / Pronampe"],
  ["Normal (A)","Normal (A)","Normal (A)"],
  ["Antecipação / Cartão PJ","Advance / Corporate Card","Anticipación / Tarjeta PJ"],
  ["Os dados do","The data from","Los datos del"],
  ["alimentam diretamente o índice de alavancagem, o comprometimento de renda (DSCR) e a nota de Rating do Relatório de Analista de Crédito.","directly feed the leverage index, income commitment (DSCR) and the Rating grade of the Credit Analyst Report.","alimentan directamente el índice de apalancamiento, el compromiso de ingresos (DSCR) y la nota de Rating del Informe de Analista de Crédito."],
  ["Importação IRPF & Patrimônio Pessoal (PF)","IRPF Import & Personal Assets (Individual)","Importación IRPF y Patrimonio Personal (PF)"],
  ["Importar Declaração IRPF (","Import IRPF Return (","Importar Declaración IRPF ("],
  ["Carregar Arquivo IRPF","Load IRPF File","Cargar Archivo IRPF"],
  ["Nome / CPF do Sócio Titular","Name / CPF of the Partner Holder","Nombre / CPF del Socio Titular"],
  ["Exercício / Ano-Calendário","Fiscal Year / Calendar Year","Ejercicio / Año Calendario"],
  ["Carteira Investimentos PF (R$)","Individual Investment Portfolio (R$)","Cartera de Inversiones PF (R$)"],
  ["Bens Imóveis / Participações (R$)","Real Estate / Equity Stakes (R$)","Bienes Inmuebles / Participaciones (R$)"],
  ["Vincular Carteira IRPF à Governança","Link IRPF Portfolio to Governance","Vincular Cartera IRPF a la Gobernanza"],
  ["Composição da Carteira Patrimonial PF","Composition of the Individual Asset Portfolio","Composición de la Cartera Patrimonial PF"],
  ["Ativos Financeiros & Liquidez PF:","Financial Assets & Individual Liquidity:","Activos Financieros y Liquidez PF:"],
  ["Bens Imóveis & Quotas Empresariais:","Real Estate & Corporate Shares:","Bienes Inmuebles y Cuotas Empresariales:"],
  ["Patrimônio Líquido Declarado IRPF:","Net Worth Declared in IRPF:","Patrimonio Neto Declarado IRPF:"],
  ["Conector de Agenda de Recebíveis (CERC / CIP)","Receivables Schedule Connector (CERC / CIP)","Conector de Agenda de Recibibles (CERC / CIP)"],
  ["Registradora Homologada","Approved Registrar","Registradora Homologada"],
  ["TAG Infraestrutura","TAG Infrastructure","TAG Infraestructura"],
  ["Adquirente Principal","Main Acquirer","Adquirente Principal"],
  ["Agenda Futura a Receber (R$)","Future Schedule to Receive (R$)","Agenda Futura a Recibir (R$)"],
  ["Taxa Antecipação Atual (% a.m.)","Current Advance Rate (% per month)","Tasa de Anticipación Actual (% mensual)"],
  ["Sincronizar Agenda de Recebíveis","Synchronize Receivables Schedule","Sincronizar Agenda de Recibibles"],
  ["Curva de Liquidação de Recebíveis","Receivables Settlement Curve","Curva de Liquidación de Recibibles"],
  ["Janela","Window","Ventana"],
  ["Valor Livre","Free Amount","Valor Libre"],
  ["Gravame / Trava","Lien / Lock","Gravamen / Traba"],
  ["Líquido Disponível","Net Available","Neto Disponible"],
  ["Até 30 dias","Up to 30 days","Hasta 30 días"],
  ["31 a 60 dias","31 to 60 days","31 a 60 días"],
  ["61 a 90 dias","61 to 90 days","61 a 90 días"],
  ["Configuração de Livro Eletrônico & Escrituração","Electronic Ledger & Bookkeeping Settings","Configuración de Libro Electrónico y Escrituración"],
  ["Tipo de Livro / Obrigação Digital","Ledger Type / Digital Obligation","Tipo de Libro / Obligación Digital"],
  ["Livro Caixa Eletrônico (LCDPR / Gerencial)","Electronic Cash Book (LCDPR / Managerial)","Libro Caja Electrónico (LCDPR / Gerencial)"],
  ["SPED Contábil (ECD - Diário e Razão)","SPED Accounting (ECD - Journal and Ledger)","SPED Contable (ECD - Diario y Mayor)"],
  ["SPED Fiscal (EFD ICMS/IPI)","SPED Tax (EFD ICMS/IPI)","SPED Fiscal (EFD ICMS/IPI)"],
  ["Livro Eletrônico de Serviços (NFS-e / ISS)","Electronic Services Book (NFS-e / ISS)","Libro Electrónico de Servicios (NFS-e / ISS)"],
  ["Subir arquivo do Livro Eletrônico (","Upload Electronic Ledger file (","Subir archivo del Libro Electrónico ("],
  ["Selecionar Arquivo do Livro","Select Ledger File","Seleccionar Archivo del Libro"],
  ["Contador Responsável (CRC)","Responsible Accountant (CRC)","Contador Responsable (CRC)"],
  ["Última Competência Fechada","Last Closed Period","Última Competencia Cerrada"],
  ["Gravar & Validar Livro Eletrônico","Save & Validate Electronic Ledger","Guardar y Validar Libro Electrónico"],
  ["Status dos Livros Eletrônicos","Electronic Ledgers Status","Estado de los Libros Electrónicos"],
  ["Livro / Escrituração","Ledger / Bookkeeping","Libro / Escrituración"],
  ["Competência","Period","Competencia"],
  ["Situação","Situation","Situación"],
  ["Livro Caixa Eletrônico","Electronic Cash Book","Libro Caja Electrónico"],
  ["Escriturado","Booked","Escriturado"],
  ["SPED Contábil (ECD)","SPED Accounting (ECD)","SPED Contable (ECD)"],
  ["Anual 2025","Annual 2025","Anual 2025"],
  ["Transmitido","Transmitted","Transmitido"],
  ["Livro Eletrônico ISS / NF-e","ISS / NF-e Electronic Book","Libro Electrónico ISS / NF-e"],
  ["Sincronizado","Synchronized","Sincronizado"],
  ["Governança de Dados & Consentimento LGPD (Lei nº 13.709/2018)","Data Governance & LGPD Consent (Law No. 13,709/2018)","Gobernanza de Datos y Consentimiento LGPD (Ley nº 13.709/2018)"],
  ["Controlador / Operador:","Controller / Processor:","Controlador / Operador:"],
  ["EDRAS Inteligência Empresarial & Consultoria 360°.","EDRAS Business Intelligence & 360° Consulting.","EDRAS Inteligencia Empresarial y Consultoría 360°."],
  ["Base Legal (Art. 7º, I e V):","Legal Basis (Art. 7, I and V):","Base Legal (Art. 7º, I y V):"],
  ["Consentimento expresso do titular/representante legal e execução de procedimentos preliminares relacionados a contrato e análise de crédito.","Express consent of the holder/legal representative and execution of preliminary procedures related to contract and credit analysis.","Consentimiento expreso del titular/representante legal y ejecución de procedimientos preliminares relacionados con contrato y análisis de crédito."],
  ["Escopo de Compartilhamento Autorizado:","Authorized Sharing Scope:","Alcance de Compartir Autorizado:"],
  ["Leitura criptografada TLS 1.3 de Open Finance, SCR BACEN, e-CAC, Registradoras CERC/CIP, Livro Eletrônico e IRPF.","TLS 1.3 encrypted reading of Open Finance, SCR BACEN, e-CAC, CERC/CIP Registrars, Electronic Ledger and IRPF.","Lectura cifrada TLS 1.3 de Open Finance, SCR BACEN, e-CAC, Registradoras CERC/CIP, Libro Electrónico e IRPF."],
  ["Autorizo consulta e leitura de SCR BACEN & Open Finance","I authorize consultation and reading of SCR BACEN & Open Finance","Autorizo consulta y lectura de SCR BACEN y Open Finance"],
  ["Autorizo processamento de e-CAC, Livro Eletrônico & IRPF","I authorize processing of e-CAC, Electronic Ledger & IRPF","Autorizo procesamiento de e-CAC, Libro Electrónico e IRPF"],
  ["Autorizo geração de Parecer de Analista de Crédito para instituições parceiras","I authorize generation of a Credit Analyst Opinion for partner institutions","Autorizo generación de Dictamen de Analista de Crédito para instituciones asociadas"],
  ["Registrar Aceite LGPD","Register LGPD Acceptance","Registrar Aceptación LGPD"],
  ["Revogar / Anonimizar","Revoke / Anonymize","Revocar / Anonimizar"],
  ["Log de Auditoria & Protocolo LGPD","Audit Log & LGPD Protocol","Registro de Auditoría y Protocolo LGPD"],
  ["Status Atual:","Current Status:","Estado Actual:"],
  ["Protocolo Hash LGPD:","LGPD Hash Protocol:","Protocolo Hash LGPD:"],
  ["Data/Hora do Registro:","Registration Date/Time:","Fecha/Hora del Registro:"],
  ["Retenção & Criptografia:","Retention & Encryption:","Retención y Cifrado:"],
  ["AES-256 em repouso + RLS Supabase por Empresa","AES-256 at rest + Supabase RLS per Company","AES-256 en reposo + RLS Supabase por Empresa"],
  ["Conector para IAs e ferramentas","Connector for AIs and tools","Conector para IAs y herramientas"],
  ["Gere uma chave própria para uma ferramenta de IA ler o","Generate your own key for an AI tool to read the","Genere una clave propia para que una herramienta de IA lea el"],
  ["diagnóstico","diagnosis","diagnóstico"],
  ["relatório da sua empresa","your company's report","informe de su empresa"],
  ["(somente leitura, nunca outra empresa). A chave é","(read-only, never another company). The key is","(solo lectura, nunca otra empresa). La clave es"],
  ["mostrada uma única vez","shown only once","mostrada una única vez"],
  ["— no servidor fica só o hash. Revogar corta o acesso na hora. Guia:","— only the hash stays on the server. Revoking cuts access immediately. Guide:","— en el servidor queda solo el hash. Revocar corta el acceso al instante. Guía:"],
  ["Nome do conector","Connector name","Nombre del conector"],
  ["Diagnóstico (","Diagnosis (","Diagnóstico ("],
  [") — score, pilares e problemas",") — score, pillars and problems",") — score, pilares y problemas"],
  ["Relatório completo (","Full report (","Informe completo ("],
  [") — + indicadores financeiros",") — + financial indicators",") — + indicadores financieros"],
  ["Validade da chave","Key validity","Validez de la clave"],
  ["90 dias","90 days","90 días"],
  ["1 ano","1 year","1 año"],
  ["2 anos","2 years","2 años"],
  ["Gerar chave do conector","Generate connector key","Generar clave del conector"],
  ["Copie agora — a chave é mostrada uma única vez:","Copy now — the key is shown only once:","Copie ahora — la clave se muestra una única vez:"],
  ["Copiar chave","Copy key","Copiar clave"],
  ["Use na ferramenta de IA como header","Use it in the AI tool as the header","Úsela en la herramienta de IA como header"],
  [". Não guarde em e-mail ou planilha compartilhada.",". Do not store it in email or a shared spreadsheet.",". No la guarde en correo ni en planilla compartida."],
  ["Meus conectores","My connectors","Mis conectores"],
  ["Revogar todos","Revoke all","Revocar todos"],
  ["Conector","Connector","Conector"],
  ["Escopos","Scopes","Alcances"],
  ["Criado em","Created on","Creado el"],
  ["Último uso","Last used","Último uso"],
  ["Estado","State","Estado"],
  ["Carregando…","Loading…","Cargando…"],
  ["Auditoria do conector","Connector audit","Auditoría del conector"],
  ["Acesso de funcionários ao conector","Employee access to the connector","Acceso de empleados al conector"],
  ["Só o responsável da empresa libera cada usuário:","Only the company's responsible person enables each user:","Solo el responsable de la empresa habilita a cada usuario:"],
  ["gerar","generate","generar"],
  ["chaves,","keys,","claves,"],
  ["usar","use","usar"],
  ["(as chaves dele funcionam),","(their keys work),","(sus claves funcionan),"],
  ["ler","read","leer"],
  ["os conectores dele,","their connectors,","sus conectores,"],
  ["revogar","revoke","revocar"],
  ["uma ou todas as dele, e o","one or all of theirs, and the","una o todas las suyas, y el"],
  ["teto de escopos","scope ceiling","techo de alcances"],
  [". Sem liberação, o funcionário recebe 403. Revogar o acesso corta na hora e revoga as chaves ativas dele junto.",". Without enablement, the employee gets 403. Revoking access cuts it immediately and revokes their active keys too.",". Sin habilitación, el empleado recibe 403. Revocar el acceso lo corta al instante y revoca también sus claves activas."],
  ["Webhooks de saída","Outgoing webhooks","Webhooks de salida"],
  ["Receba um aviso assinado (HMAC-SHA256, header","Receive a signed notice (HMAC-SHA256, header","Reciba un aviso firmado (HMAC-SHA256, header"],
  [") numa URL",") at a URL",") en una URL"],
  ["HTTPS pública","public HTTPS","HTTPS pública"],
  ["quando o diagnóstico for gerado ou a assinatura estiver vencendo/vencida. O segredo é","when the diagnosis is generated or the subscription is expiring/expired. The secret is","cuando el diagnóstico sea generado o la suscripción esté por vencer/vencida. El secreto es"],
  ["— no servidor fica só o hash. Revogar cancela as entregas pendentes na hora.","— only the hash stays on the server. Revoking cancels pending deliveries immediately.","— en el servidor queda solo el hash. Revocar cancela las entregas pendientes al instante."],
  ["Diagnóstico gerado (","Diagnosis generated (","Diagnóstico generado ("],
  ["Assinatura vencendo (","Subscription expiring (","Suscripción por vencer ("],
  ["Assinatura vencida (","Subscription expired (","Suscripción vencida ("],
  ["Cadastrar webhook","Register webhook","Registrar webhook"],
  ["Revogar todos os webhooks","Revoke all webhooks","Revocar todos los webhooks"],
  ["Copie agora — o segredo é mostrado uma única vez:","Copy now — the secret is shown only once:","Copie ahora — el secreto se muestra una única vez:"],
  ["Guarde no seu receptor para conferir o","Store it in your receiver to verify the","Guárdelo en su receptor para verificar el"],
  ["de cada entrega.","of each delivery.","de cada entrega."],
  ["Webhook","Webhook","Webhook"],
  ["Último envio","Last delivery","Último envío"],
  ["Você ainda não tem acesso ao conector de IA desta empresa. Peça ao responsável da empresa para liberar o seu usuário aqui em Configurações → Conector IA & Ferramentas → Acesso de funcionários.","You do not yet have access to this company's AI connector. Ask the company's responsible person to enable your user here in Settings → AI Connector & Tools → Employee access.","Usted aún no tiene acceso al conector de IA de esta empresa. Pida al responsable de la empresa que habilite su usuario aquí en Configuraciones → Conector IA y Herramientas → Acceso de empleados."],
  ["DOSSIÊ PADRONIZADO DE ANALISTA DE CRÉDITO, RISCO & GOVERNANÇA","STANDARDIZED CREDIT ANALYST, RISK & GOVERNANCE DOSSIER","DOSIER ESTANDARIZADO DE ANALISTA DE CRÉDITO, RIESGO Y GOBERNANZA"],
  ["Relatório Executivo 360° — Cliente Completo, BACEN/SCR & Projeção de Score","360° Executive Report — Complete Client, BACEN/SCR & Score Projection","Informe Ejecutivo 360° — Cliente Completo, BACEN/SCR y Proyección de Score"],
  ["Baixar Dossiê (.TXT)","Download Dossier (.TXT)","Descargar Dosier (.TXT)"],
  ["Exportar / Imprimir PDF","Export / Print PDF","Exportar / Imprimir PDF"],
  ["1. Identificação do Cliente & Fontes Integradas","1. Client Identification & Integrated Sources","1. Identificación del Cliente y Fuentes Integradas"],
  ["Score Atual vs. Futuro","Current vs. Future Score","Score Actual vs. Futuro"],
  ["Elevação projetada c/ projeto","Projected increase with project","Elevación proyectada con proyecto"],
  ["% Risco de Negócio (Atual → Futuro)","% Business Risk (Current → Future)","% Riesgo de Negocio (Actual → Futuro)"],
  ["Rating BACEN: B → AA","BACEN Rating: B → AA","Rating BACEN: B → AA"],
  ["Lucro Líquido & Capacidade (DSCR)","Net Profit & Capacity (DSCR)","Lucro Neto y Capacidad (DSCR)"],
  ["Patrimônio Governança (","Governance Net Worth (","Patrimonio Gobernanza ("],
  ["Lastro PF/PJ integrado","Integrated individual/corporate backing","Respaldo PF/PJ integrado"],
  ["2. Parecer Técnico de Analista de Crédito & Projeção de Risco (BACEN / e-CAC / Open Finance)","2. Credit Analyst Technical Opinion & Risk Projection (BACEN / e-CAC / Open Finance)","2. Dictamen Técnico de Analista de Crédito y Proyección de Riesgo (BACEN / e-CAC / Open Finance)"],
  ["3. Análise Macroeconômica & Governança","3. Macroeconomic Analysis & Governance","3. Análisis Macroeconómico y Gobernanza"],
  ["4. Plano de Alocação Patrimonial & Reserva de Liquidez","4. Asset Allocation Plan & Liquidity Reserve","4. Plan de Asignación Patrimonial y Reserva de Liquidez"],
  ["5. Cronograma de Implantação para Atingimento do Score Futuro","5. Implementation Schedule to Reach the Future Score","5. Cronograma de Implantación para Alcanzar el Score Futuro"],
  ["Conformidade LGPD (Lei nº 13.709/2018):","LGPD Compliance (Law No. 13,709/2018):","Conformidad LGPD (Ley nº 13.709/2018):"],
  ["Este relatório foi gerado mediante consentimento expresso do titular/representante legal (","This report was generated with the express consent of the holder/legal representative (","Este informe fue generado mediante consentimiento expreso del titular/representante legal ("],
  ["), utilizando dados criptografados de e-CAC, SCR BACEN, Open Finance, CERC/CIP, Livro Eletrônico e IRPF exclusivamente para fins de consultoria financeira e análise de crédito.","), using encrypted data from e-CAC, SCR BACEN, Open Finance, CERC/CIP, Electronic Ledger and IRPF exclusively for financial consulting and credit analysis purposes.","), utilizando datos cifrados de e-CAC, SCR BACEN, Open Finance, CERC/CIP, Libro Electrónico e IRPF exclusivamente para fines de consultoría financiera y análisis de crédito."],
  ["Empresas Conectadas","Connected Companies","Empresas Conectadas"],
  ["Carteira Ativa","Active Portfolio","Cartera Activa"],
  ["Oportunidades Grandes","Large Opportunities","Oportunidades Grandes"],
  ["Crédito, Tributário & Caixa","Credit, Tax & Cash","Crédito, Tributario y Caja"],
  ["Volume Mensal Carteira","Monthly Portfolio Volume","Volumen Mensual de la Cartera"],
  ["Faturamento agregado","Aggregate revenue","Facturación agregada"],
  ["Potencial Receita Consultoria","Consulting Revenue Potential","Potencial de Ingresos de Consultoría"],
  ["Pipeline estimado","Estimated pipeline","Pipeline estimado"],
  ["Áreas do administrador: cadastro completo do cliente, sucessão patrimonial e planejamento fiscal.","Administrator areas: full client registration, estate succession and tax planning.","Áreas del administrador: registro completo del cliente, sucesión patrimonial y planificación fiscal."],
  ["Carteira de Empresas & Radar de Grandes Oportunidades","Company Portfolio & Large Opportunities Radar","Cartera de Empresas y Radar de Grandes Oportunidades"],
  ["Visão administrativa de empresas conectadas e oportunidades comerciais identificadas.","Administrative view of connected companies and identified commercial opportunities.","Visión administrativa de empresas conectadas y oportunidades comerciales identificadas."],
  ["Todas as Empresas Conectadas","All Connected Companies","Todas las Empresas Conectadas"],
  ["Somente Oportunidades Grandes","Large Opportunities Only","Solo Oportunidades Grandes"],
  ["Empresa / CNPJ","Company / CNPJ","Empresa / CNPJ"],
  ["Status Conexão","Connection Status","Estado de Conexión"],
  ["Faturamento / Caixa","Revenue / Cash","Facturación / Caja"],
  ["Potencial Receita","Revenue Potential","Potencial de Ingresos"],
  ["Ex: 0001 / 123456-7","Ex: 0001 / 123456-7","Ej: 0001 / 123456-7"],
  ["Ex.: Assistente da contabilidade","Ex.: Accounting assistant","Ej.: Asistente de contabilidad"],
  ["Nome (ex.: Automação da contabilidade)","Name (ex.: Accounting automation)","Nombre (ej.: Automatización de contabilidad)"],
  ["Receita (R$)","Revenue (R$)","Ingresos (R$)"],
  ["Custos (R$)","Costs (R$)","Costos (R$)"],
  ["Score Atual","Current Score","Score Actual"],
  ["Score Futuro (Com Projeto)","Future Score (With Project)","Score Futuro (Con Proyecto)"],
  ["e o","and the","y el"],
  ["mostrado uma única vez","shown only once","mostrado una única vez"],
  ["Ecossistema não confirmado: LcA-ERP e EDRAS 360° ainda não estão ligados para esta empresa.","Ecosystem not confirmed: LcA-ERP and EDRAS 360° are not yet linked for this company.","Ecosistema no confirmado: LcA-ERP y EDRAS 360° aún no están vinculados para esta empresa."],
  ["E-mail ou senha inválidos.","Invalid email or password.","Correo o contraseña inválidos."],
  ["Não foi possível validar o acesso. Tente novamente.","Could not validate access. Try again.","No fue posible validar el acceso. Inténtelo de nuevo."],
  ["Esta empresa ainda não está vinculada a uma empresa do LcA-ERP.","This company is not yet linked to an LcA-ERP company.","Esta empresa aún no está vinculada a una empresa de LcA-ERP."],
  ["A assinatura do EDRAS 360° está cancelada.","The EDRAS 360° subscription is cancelled.","La suscripción de EDRAS 360° está cancelada."],
  ["A ponte com o LcA-ERP não está configurada.","The bridge with LcA-ERP is not configured.","El puente con LcA-ERP no está configurado."],
  ["Não foi possível falar com o LcA-ERP agora para confirmar o estado.","Could not reach LcA-ERP now to confirm the state.","No fue posible hablar con LcA-ERP ahora para confirmar el estado."],
  ["O estado da ponte não pôde ser confirmado no LcA-ERP.","The bridge state could not be confirmed in LcA-ERP.","El estado del puente no pudo confirmarse en LcA-ERP."],
  ["Não foi possível registrar o pedido. Tente novamente.","Could not register the request. Try again.","No fue posible registrar la solicitud. Inténtelo de nuevo."],
  ["A nova senha deve ter no mínimo 8 caracteres.","The new password must have at least 8 characters.","La nueva contraseña debe tener al menos 8 caracteres."],
  ["A confirmação não confere com a nova senha.","The confirmation does not match the new password.","La confirmación no coincide con la nueva contraseña."],
  ["Não foi possível trocar a senha. Tente novamente.","Could not change the password. Try again.","No fue posible cambiar la contraseña. Inténtelo de nuevo."],
  ["Não foi possível gerar o Pix. Tente novamente.","Could not generate the Pix. Try again.","No fue posible generar el Pix. Inténtelo de nuevo."],
  ["Não foi possível listar os usuários.","Could not list the users.","No fue posible listar los usuarios."],
  ["sem liberação","not enabled","sin habilitación"],
  ["Atualizar liberação","Update enablement","Actualizar habilitación"],
  ["Nenhum usuário nesta empresa.","No users in this company.","Ningún usuario en esta empresa."],
  ["Não foi possível liberar.","Could not enable.","No fue posible habilitar."],
  ["Não foi possível revogar o acesso.","Could not revoke access.","No fue posible revocar el acceso."],
  ["Não foi possível listar os conectores.","Could not list the connectors.","No fue posible listar los conectores."],
  ["Não foi possível gerar a chave.","Could not generate the key.","No fue posible generar la clave."],
  ["Não foi possível revogar.","Could not revoke.","No fue posible revocar."],
  ["Não foi possível revogar todos.","Could not revoke all.","No fue posible revocar todos."],
  ["Não foi possível listar os webhooks.","Could not list the webhooks.","No fue posible listar los webhooks."],
  ["Não foi possível cadastrar o webhook.","Could not register the webhook.","No fue posible registrar el webhook."],
  ["Não foi possível enfileirar o teste.","Could not queue the test.","No fue posible encolar la prueba."],
  ["Evento de teste enfileirado. Confira o receptor e o último envio na lista.","Test event queued. Check the receiver and the last delivery in the list.","Evento de prueba encolado. Revise el receptor y el último envío en la lista."],
  ["Não foi possível revogar o webhook.","Could not revoke the webhook.","No fue posible revocar el webhook."],
  ["Revogar TODOS os webhooks ativos? As entregas pendentes serão canceladas na hora.","Revoke ALL active webhooks? Pending deliveries will be cancelled immediately.","¿Revocar TODOS los webhooks activos? Las entregas pendientes se cancelarán al instante."],
  ["Não foi possível revogar todos os webhooks.","Could not revoke all webhooks.","No fue posible revocar todos los webhooks."],
  ["Carteira IRPF vinculada à Governança e Análise de Crédito!","IRPF Portfolio linked to Governance and Credit Analysis!","¡Cartera IRPF vinculada a la Gobernanza y Análisis de Crédito!"],
  ["Deseja revogar o consentimento LGPD e encerrar a sessão?","Do you want to revoke the LGPD consent and end the session?","¿Desea revocar el consentimiento LGPD y cerrar la sesión?"],
  ["Governança","Governance","Gobernanza"],
  ["Nível de Confiança: —","Confidence Level: —","Nivel de Confianza: —"],
  ["Não foi possível carregar o relatório. Tente novamente.","Could not load the report. Try again.","No fue posible cargar el informe. Inténtelo de nuevo."],
  ["Configurar desconto dinâmico de 4% no Pix (taxa 0,49%) para migrar 25% do volume do crédito.","Set up a dynamic 4% Pix discount (0.49% fee) to migrate 25% of credit volume.","Configurar descuento dinámico de 4% en Pix (tasa 0,49%) para migrar 25% del volumen de crédito."],
  ["Manter saldo consolidado (MP + Open Finance) rendendo 105% CDI até vencimento dos fornecedores e DAS/DARF.","Keep consolidated balance (MP + Open Finance) earning 105% CDI until suppliers and DAS/DARF are due.","Mantener saldo consolidado (MP + Open Finance) rindiendo 105% CDI hasta el vencimiento de proveedores y DAS/DARF."],
  ["Executar transferência automática mensal de 20% do lucro líquido para o Fundo de Governança.","Run an automatic monthly transfer of 20% of net profit to the Governance Fund.","Ejecutar transferencia automática mensual de 20% del lucro neto al Fondo de Gobernanza."],
  ["Segregar diariamente 12% do faturamento líquido para a Reserva de Blindagem.","Segregate 12% of net revenue daily into the Shielding Reserve.","Segregar diariamente 12% de la facturación neta para la Reserva de Blindaje."],
  ["Alocar 55% da reserva em liquidez diária Real (CDI / Títulos Pós-Fixados).","Allocate 55% of the reserve to daily Real liquidity (CDI / Post-Fixed Securities).","Asignar 55% de la reserva en liquidez diaria Real (CDI / Títulos Post-Fijados)."],
  ["Alocar 25% em proteção cambial (Dólar) proporcional à exposição de custos importados.","Allocate 25% to currency protection (Dollar) proportional to imported cost exposure.","Asignar 25% en protección cambiaria (Dólar) proporcional a la exposición de costos importados."],
  ["Fixar Pró-Labore oficial separado da distribuição de lucros (eliminação de mistura patrimonial PF/PJ).","Set an official Pro-Labore separate from profit distribution (eliminating individual/corporate asset mixing).","Fijar Pro-Labore oficial separado de la distribución de lucros (eliminación de mezcla patrimonial PF/PJ)."],
  ["Instituir regra de distribuição trimestral: máximo 50% do lucro líquido distribuído aos sócios.","Establish a quarterly distribution rule: at most 50% of net profit distributed to partners.","Instituir regla de distribución trimestral: máximo 50% del lucro neto distribuido a los socios."],
  ["Aportar mensalmente a parcela de Previdência/Sucessão em carteira diversificada (Real + Dólar + Ouro).","Contribute the Pension/Succession portion monthly to a diversified portfolio (Real + Dollar + Gold).","Aportar mensualmente la parcela de Previsión/Sucesión en cartera diversificada (Real + Dólar + Oro)."],
  ["Formalizar acordo de sócios e auditoria mensal dia 5 (DRE + Open Finance + e-CAC).","Formalize a partners' agreement and monthly audit on day 5 (Income Statement + Open Finance + e-CAC).","Formalizar acuerdo de socios y auditoría mensual día 5 (DRE + Open Finance + e-CAC)."],
  ["Renegociar taxas MDR e spreads Open Finance apresentando histórico trimestral.","Renegotiate MDR fees and Open Finance spreads presenting quarterly history.","Renegociar tasas MDR y spreads Open Finance presentando historial trimestral."],
  ["Limitar exposição em Ouro a 5% para evitar imobilização de capital durante ciclo de expansão.","Limit Gold exposure to 5% to avoid capital lock-up during the expansion cycle.","Limitar exposición en Oro a 5% para evitar inmovilización de capital durante el ciclo de expansión."],
  ["Direcionar 45% do lucro líquido otimizado para aquisição de clientes com LTV/CAC > 3.0.","Direct 45% of optimized net profit to customer acquisition with LTV/CAC > 3.0.","Dirigir 45% del lucro neto optimizado a adquisición de clientes con LTV/CAC > 3.0."],
  ["Foco em conversão Pix (taxa 0,49%), fim da antecipação onerosa e arbitragem de prazo em CDI.","Focus on Pix conversion (0.49% fee), end of costly advances and term arbitrage in CDI.","Foco en conversión Pix (tasa 0,49%), fin de la anticipación onerosa y arbitraje de plazo en CDI."],
  ["Blindagem tricotômica: liquidez imediata em Real (CDI) + proteção cambial em Dólar + reserva sistêmica em Ouro.","Three-way shielding: immediate liquidity in Real (CDI) + currency protection in Dollar + systemic reserve in Gold.","Blindaje tricotómico: liquidez inmediata en Real (CDI) + protección cambiaria en Dólar + reserva sistémica en Oro."],
  ["Blindagem sucessória e previdenciária de longo prazo com separação total entre caixa operacional PJ e patrimônio.","Long-term succession and pension shielding with total separation between corporate operating cash and assets.","Blindaje sucesorio y previsional de largo plazo con separación total entre caja operacional PJ y patrimonio."],
  ["carteira indisponível","portfolio unavailable","cartera no disponible"],
  /* ===== Notificações ===== */
  ["Notificações", "Notifications", "Notificaciones"],
  ["Notificações — EDRAS 360°", "Notifications — EDRAS 360°", "Notificaciones — EDRAS 360°"],
  ["← Voltar ao EDRAS 360°", "← Back to EDRAS 360°", "← Volver a EDRAS 360°"],
  ["Escolha como quer ser avisado: por e-mail e/ou no celular (WhatsApp). Só os eventos que você marcar são enviados — sem spam. Desligar vale na hora.", "Choose how you want to be notified: by email and/or on your phone (WhatsApp). Only the events you select are sent — no spam. Turning it off takes effect immediately.", "Elija cómo quiere recibir avisos: por correo electrónico y/o en el celular (WhatsApp). Solo se envían los eventos que marque — sin spam. Desactivar vale al instante."],
  ["Canais", "Channels", "Canales"],
  ["E-mail", "Email", "Correo electrónico"],
  ["Receber os avisos no e-mail abaixo.", "Receive notifications at the email below.", "Recibir los avisos en el correo de abajo."],
  ["E-mail de destino", "Destination email", "Correo de destino"],
  ["Celular / WhatsApp", "Phone / WhatsApp", "Celular / WhatsApp"],
  ["Receber os avisos no celular abaixo.", "Receive notifications on the phone below.", "Recibir los avisos en el celular de abajo."],
  ["Celular com DDD", "Mobile phone with area code", "Celular con código de área"],
  ["Eventos", "Events", "Eventos"],
  ["Assinatura vencendo", "Subscription expiring", "Suscripción por vencer"],
  ["Assinatura vencida", "Subscription expired", "Suscripción vencida"],
  ["Diagnóstico pronto", "Diagnosis ready", "Diagnóstico listo"],
  ["Novo lead (administrador)", "New lead (administrator)", "Nuevo lead (administrador)"],
  ["Autorizo o envio das notificações escolhidas para os destinos acima (opt-in). Posso desligar quando quiser nesta tela.", "I authorize sending the selected notifications to the destinations above (opt-in). I can turn them off at any time on this screen.", "Autorizo el envío de las notificaciones elegidas a los destinos indicados (opt-in). Puedo desactivarlas cuando quiera en esta pantalla."],
  ["Salvar notificações", "Save notifications", "Guardar notificaciones"],
  ["Desligar tudo agora", "Turn everything off now", "Desactivar todo ahora"],
  ["Teste interno (e-mail)", "Internal test (email)", "Prueba interna (correo)"],
  ["Teste interno (WhatsApp)", "Internal test (WhatsApp)", "Prueba interna (WhatsApp)"],
  ["O teste interno só registra a tentativa com destino fictício — nada é enviado para ninguém.", "The internal test only records the attempt with a fictitious destination — nothing is sent to anyone.", "La prueba interna solo registra el intento con un destino ficticio — no se envía nada a nadie."],
  ["Histórico de avisos e tentativas", "Notification and attempt history", "Historial de avisos e intentos"],
  /* ===== Segurança / verificação em 2 etapas ===== */
  ["Segurança (2 etapas)", "Security (2-step)", "Seguridad (2 pasos)"],
  ["Segurança — Verificação em 2 etapas — EDRAS 360°", "Security — 2-step verification — EDRAS 360°", "Seguridad — Verificación en 2 pasos — EDRAS 360°"],
  ["Segurança — Verificação em 2 etapas", "Security — 2-step verification", "Seguridad — Verificación en 2 pasos"],
  ["Além da senha, o login passa a pedir um código do aplicativo autenticador no seu celular. Quem não ativar continua entrando como hoje — a não ser que o administrador da sua empresa exija, com prazo.", "In addition to your password, sign-in will ask for a code from the authenticator app on your phone. If you do not enable it, you keep signing in as today — unless your company administrator requires it, with a deadline.", "Además de la contraseña, el ingreso pedirá un código de la aplicación de autenticación de su celular. Quien no lo active seguirá ingresando como hoy, salvo que el administrador de su empresa lo exija, con plazo."],
  ["Sua conta", "Your account", "Su cuenta"],
  ["Ativar a verificação em 2 etapas", "Enable 2-step verification", "Activar la verificación en 2 pasos"],
  ["Passo 1: confirme sua senha para gerar o QR Code.", "Step 1: confirm your password to generate the QR Code.", "Paso 1: confirme su contraseña para generar el código QR."],
  ["Sua senha", "Your password", "Su contraseña"],
  ["Gerar QR Code", "Generate QR Code", "Generar código QR"],
  ["Passo 2: leia o QR Code com o aplicativo autenticador (Google Authenticator, Microsoft Authenticator ou outro). Sem câmera, digite a chave manualmente no aplicativo.", "Step 2: scan the QR Code with your authenticator app (Google Authenticator, Microsoft Authenticator or another). Without a camera, type the key manually into the app.", "Paso 2: lea el código QR con la aplicación de autenticación (Google Authenticator, Microsoft Authenticator u otra). Sin cámara, escriba la clave manualmente en la aplicación."],
  ["Chave manual", "Manual key", "Clave manual"],
  ["Passo 3: digite o código de 6 dígitos que o aplicativo mostra e confirme.", "Step 3: type the 6-digit code shown by the app and confirm.", "Paso 3: escriba el código de 6 dígitos que muestra la aplicación y confirme."],
  ["Código do aplicativo", "App code", "Código de la aplicación"],
  ["Também aceitar código por e-mail", "Also accept a code by email", "Aceptar también código por correo electrónico"],
  ["Receber o código no e-mail da conta quando não estiver com o celular.", "Receive the code at the account email when you do not have your phone.", "Recibir el código en el correo de la cuenta cuando no tenga el celular."],
  ["Confirmar e ativar", "Confirm and enable", "Confirmar y activar"],
  ["Copiar códigos", "Copy codes", "Copiar códigos"],
  ["Verificação em 2 etapas ativa", "2-step verification enabled", "Verificación en 2 pasos activa"],
  ["Sua senha (para salvar o método, desativar ou gerar novos códigos)", "Your password (to save the method, disable, or generate new codes)", "Su contraseña (para guardar el método, desactivar o generar nuevos códigos)"],
  ["Salvar método por e-mail", "Save email method", "Guardar método por correo"],
  ["Código atual (aplicativo, e-mail ou recuperação)", "Current code (app, email or recovery)", "Código actual (aplicación, correo o recuperación)"],
  ["Enviar código por e-mail", "Send code by email", "Enviar código por correo electrónico"],
  ["Gerar novos códigos de recuperação", "Generate new recovery codes", "Generar nuevos códigos de recuperación"],
  ["Desativar a verificação em 2 etapas", "Disable 2-step verification", "Desactivar la verificación en 2 pasos"],
  ["Exigência para a empresa", "Requirement for the company", "Exigencia para la empresa"],
  ["Como administrador, você pode exigir a verificação em 2 etapas de todos os usuários/funcionários da empresa. Antes do prazo, eles recebem aviso ao entrar; vencido o prazo, quem não ativou entra em sessão restrita a esta tela até ativar.", "As administrator, you can require 2-step verification from all company users/employees. Before the deadline they get a warning when signing in; after it, anyone who has not enabled it signs in restricted to this screen until they do.", "Como administrador, puede exigir la verificación en 2 pasos a todos los usuarios/empleados de la empresa. Antes del plazo reciben un aviso al ingresar; vencido el plazo, quien no lo haya activado ingresa restringido a esta pantalla hasta activarlo."],
  ["Exigir verificação em 2 etapas da empresa", "Require 2-step verification for the company", "Exigir verificación en 2 pasos a la empresa"],
  ["Prazo para ativar (dias; 0 = vale já)", "Deadline to enable (days; 0 = effective now)", "Plazo para activar (días; 0 = rige ya)"],
  ["Aviso para a equipe (opcional)", "Message to the team (optional)", "Aviso para el equipo (opcional)"],
  ["Salvar exigência", "Save requirement", "Guardar exigencia"],
  ["Histórico de segurança", "Security history", "Historial de seguridad"],
  ["Verificação em 2 etapas", "2-step verification", "Verificación en 2 pasos"],
  ["Senha conferida. Informe o código de verificação em 2 etapas do aplicativo autenticador, do e-mail ou um código de recuperação.", "Password confirmed. Enter the 2-step verification code from your authenticator app, from email, or a recovery code.", "Contraseña confirmada. Informe el código de verificación en 2 pasos de la aplicación de autenticación, del correo o un código de recuperación."],
  ["Código de verificação", "Verification code", "Código de verificación"],
  ["Confirmar e entrar", "Confirm and sign in", "Confirmar e ingresar"],
  ["Voltar ao login", "Back to sign-in", "Volver al ingreso"],
  ["Senha conferida. Informe o código do aplicativo autenticador, do e-mail ou um código de recuperação.", "Password confirmed. Enter the code from your authenticator app, from email, or a recovery code.", "Contraseña confirmada. Informe el código de la aplicación de autenticación, del correo o un código de recuperación."],
  ["Segurança — Verificação em 2 etapas — EDRAS 360°","Security — 2-step verification — EDRAS 360°","Seguridad — Verificación en 2 pasos — EDRAS 360°"],
  ["← Voltar ao EDRAS 360°","← Back to EDRAS 360°","← Volver a EDRAS 360°"],
  ["Segurança — Verificação em 2 etapas","Security — 2-step verification","Seguridad — Verificación en 2 pasos"],
  ["Além da senha, o login passa a pedir um código do aplicativo autenticador no seu celular. Quem não ativar continua entrando como hoje — a não ser que o administrador da sua empresa exija, com prazo.","In addition to your password, sign-in will ask for a code from the authenticator app on your phone. If you don't enable it, you keep signing in as today — unless your company administrator requires it, with a deadline.","Además de la contraseña, el ingreso pedirá un código de la aplicación de autenticación en su celular. Quien no lo active sigue ingresando como hoy — salvo que el administrador de su empresa lo exija, con plazo."],
  ["Sua conta","Your account","Su cuenta"],
  ["Carregando…","Loading…","Cargando…"],
  ["Ativar a verificação em 2 etapas","Enable 2-step verification","Activar la verificación en 2 pasos"],
  ["Passo 1: confirme sua senha para gerar o QR Code.","Step 1: confirm your password to generate the QR code.","Paso 1: confirme su contraseña para generar el código QR."],
  ["Sua senha","Your password","Su contraseña"],
  ["Gerar QR Code","Generate QR code","Generar código QR"],
  ["Passo 2: leia o QR Code com o aplicativo autenticador (Google Authenticator, Microsoft Authenticator ou outro). Sem câmera, digite a chave manualmente no aplicativo.","Step 2: scan the QR code with your authenticator app (Google Authenticator, Microsoft Authenticator or another). Without a camera, type the key manually in the app.","Paso 2: lea el código QR con la aplicación de autenticación (Google Authenticator, Microsoft Authenticator u otra). Sin cámara, escriba la clave manualmente en la aplicación."],
  ["Chave manual","Manual key","Clave manual"],
  ["Passo 3: digite o código de 6 dígitos que o aplicativo mostra e confirme.","Step 3: enter the 6-digit code shown by the app and confirm.","Paso 3: escriba el código de 6 dígitos que muestra la aplicación y confirme."],
  ["Código do aplicativo","App code","Código de la aplicación"],
  ["Também aceitar código por e-mail","Also accept a code by email","También aceptar código por correo"],
  ["Receber o código no e-mail da conta quando não estiver com o celular.","Receive the code at your account email when you don't have your phone.","Recibir el código en el correo de la cuenta cuando no tenga el celular."],
  ["Confirmar e ativar","Confirm and enable","Confirmar y activar"],
  ["Guarde estes códigos de recuperação em lugar seguro.","Keep these recovery codes in a safe place.","Guarde estos códigos de recuperación en un lugar seguro."],
  ["Eles aparecem só agora, cada um vale uma única vez e é com eles que você entra se perder o celular.","They are shown only now, each works only once, and they are how you sign in if you lose your phone.","Aparecen solo ahora, cada uno vale una única vez y con ellos ingresa si pierde el celular."],
  ["Copiar códigos","Copy codes","Copiar códigos"],
  ["Verificação em 2 etapas ativa","2-step verification enabled","Verificación en 2 pasos activa"],
  ["Sua senha (para salvar o método, desativar ou gerar novos códigos)","Your password (to save the method, disable it or generate new codes)","Su contraseña (para guardar el método, desactivarlo o generar nuevos códigos)"],
  ["Salvar método por e-mail","Save email method","Guardar método por correo"],
  ["Código atual (aplicativo, e-mail ou recuperação)","Current code (app, email or recovery)","Código actual (aplicación, correo o recuperación)"],
  ["Enviar código por e-mail","Send code by email","Enviar código por correo"],
  ["Gerar novos códigos de recuperação","Generate new recovery codes","Generar nuevos códigos de recuperación"],
  ["Desativar a verificação em 2 etapas","Disable 2-step verification","Desactivar la verificación en 2 pasos"],
  ["Eles aparecem só agora, cada um vale uma única vez e os antigos não valem mais.","They are shown only now, each works only once, and the old ones no longer work.","Aparecen solo ahora, cada uno vale una única vez y los antiguos ya no valen."],
  ["Exigência para a empresa","Requirement for the company","Exigencia para la empresa"],
  ["Como administrador, você pode exigir a verificação em 2 etapas de todos os usuários/funcionários da empresa. Antes do prazo, eles recebem aviso ao entrar; vencido o prazo, quem não ativou entra em sessão restrita a esta tela até ativar.","As an administrator, you can require 2-step verification from all company users/employees. Before the deadline, they get a notice when signing in; after it, anyone who hasn't enabled it gets a session restricted to this screen until they do.","Como administrador, puede exigir la verificación en 2 pasos a todos los usuarios/empleados de la empresa. Antes del plazo, reciben aviso al ingresar; vencido el plazo, quien no la activó entra en sesión restringida a esta pantalla hasta activarla."],
  ["Exigir verificação em 2 etapas da empresa","Require 2-step verification for the company","Exigir verificación en 2 pasos a la empresa"],
  ["Prazo para ativar (dias; 0 = vale já)","Deadline to enable (days; 0 = effective now)","Plazo para activar (días; 0 = vale ya)"],
  ["Aviso para a equipe (opcional)","Notice to the team (optional)","Aviso para el equipo (opcional)"],
  ["Ex.: por segurança, ative até o fim do mês","E.g.: for security, enable it by the end of the month","Ej.: por seguridad, actívela antes de fin de mes"],
  ["Salvar exigência","Save requirement","Guardar exigencia"],
  ["Notificações — EDRAS 360°","Notifications — EDRAS 360°","Notificaciones — EDRAS 360°"],
  ["Notificações","Notifications","Notificaciones"],
  ["Escolha como quer ser avisado: por e-mail e/ou no celular (WhatsApp). Só os eventos que você marcar são enviados — sem spam. Desligar vale na hora.","Choose how you want to be notified: by email and/or on your phone (WhatsApp). Only the events you select are sent — no spam. Turning it off takes effect immediately.","Elija cómo quiere ser avisado: por correo y/o en el celular (WhatsApp). Solo se envían los eventos que marque — sin spam. Desactivar vale al instante."],
  ["Canais","Channels","Canales"],
  ["Receber os avisos no e-mail abaixo.","Receive notifications at the email below.","Recibir los avisos en el correo siguiente."],
  ["E-mail de destino","Destination email","Correo de destino"],
  ["Celular / WhatsApp","Phone / WhatsApp","Celular / WhatsApp"],
  ["Receber os avisos no celular abaixo.","Receive notifications on the phone below.","Recibir los avisos en el celular siguiente."],
  ["Celular com DDD","Phone with area code","Celular con código de área"],
  ["Eventos","Events","Eventos"],
  ["Autorizo o envio das notificações escolhidas para os destinos acima (opt-in). Posso desligar quando quiser nesta tela.","I authorize sending the selected notifications to the destinations above (opt-in). I can turn this off anytime on this screen.","Autorizo el envío de las notificaciones elegidas a los destinos anteriores (opt-in). Puedo desactivarlo cuando quiera en esta pantalla."],
  ["Salvar notificações","Save notifications","Guardar notificaciones"],
  ["Desligar tudo agora","Turn everything off now","Desactivar todo ahora"],
  ["Teste interno (e-mail)","Internal test (email)","Prueba interna (correo)"],
  ["Teste interno (WhatsApp)","Internal test (WhatsApp)","Prueba interna (WhatsApp)"],
  ["O teste interno só registra a tentativa com destino fictício — nada é enviado para ninguém.","The internal test only records the attempt with a fictitious destination — nothing is sent to anyone.","La prueba interna solo registra el intento con destino ficticio — no se envía nada a nadie."],
  ["Histórico de avisos e tentativas","Notification and attempt history","Historial de avisos e intentos"],
  ["Segurança (2 etapas)","Security (2 steps)","Seguridad (2 pasos)"],
  ["Quem perdeu a senha pede em /entrar (\"Esqueci a senha ou o e-mail\"). Aprove aqui e envie a senha temporária ao cliente no WhatsApp — ela expira em 24h e só vale até a troca.","Anyone who lost their password requests it at /entrar (\"I forgot my password or email\"). Approve it here and send the temporary password to the client on WhatsApp — it expires in 24h and only works until it is changed.","Quien perdió la contraseña la pide en /entrar (\"Olvidé mi contraseña o correo\"). Apruébela aquí y envíe la contraseña temporal al cliente por WhatsApp — vence en 24h y solo vale hasta el cambio."],
  ["Preencha e confirme os dados da empresa. O CNPJ aparece no contrato de adesão no lugar de [PREENCHER]; os links viram os destinos das logos na faixa \"Comece pelo diagnóstico\" do site (abrem em nova aba). Link vazio deixa a logo sem link, como hoje.","Fill in and confirm the company details. The CNPJ appears in the membership contract in place of [PREENCHER]; the links become the destinations of the logos in the \"Start with the diagnosis\" band on the site (they open in a new tab). An empty link leaves the logo unlinked, as today.","Complete y confirme los datos de la empresa. El CNPJ aparece en el contrato de adhesión en lugar de [PREENCHER]; los enlaces se vuelven los destinos de los logos en la franja \"Comience por el diagnóstico\" del sitio (abren en una pestaña nueva). Un enlace vacío deja el logo sin enlace, como hoy."]
  ];

  var DICT = { en: {}, es: {} }, REV = { en: {}, es: {} };
  ENTRIES.forEach(function (e) {
    DICT.en[e[0]] = e[1]; DICT.es[e[0]] = e[2];
    if (e[1] !== e[0]) REV.en[e[1]] = e[0];
    if (e[2] !== e[0]) REV.es[e[2]] = e[0];
  });
  var LANGS = ['pt', 'en', 'es'];
  var current = 'pt';
  try {
    var q = new URLSearchParams(location.search).get('lang');
    var saved = localStorage.getItem('edras_idioma');
    if (LANGS.indexOf(q) >= 0) current = q;
    else if (LANGS.indexOf(saved) >= 0) current = saved;
  } catch (e) { /* sem localStorage: fica PT */ }

  function norm(s) { return String(s).replace(/\s+/g, ' ').trim(); }

  function translate(s, lang) {
    if (lang === 'pt') return s;
    var d = DICT[lang];
    if (Object.prototype.hasOwnProperty.call(d, s)) return d[s];
    var m;
    if ((m = s.match(/^Passo (\d+) de (\d+) — (.+)$/))) {
      var rot = translate(m[3], lang);
      return (lang === 'en' ? 'Step ' : 'Paso ') + m[1] + (lang === 'en' ? ' of ' : ' de ') + m[2] + ' — ' + rot;
    }
    if ((m = s.match(/^Restam (\d+) vagas?$/))) {
      return lang === 'en' ? (m[1] + (m[1] === '1' ? ' spot' : ' spots') + ' left')
                            : ('Quedan ' + m[1] + (m[1] === '1' ? ' cupo' : ' cupos'));
    }
    if ((m = s.match(/^(.+) · (trial|ativo|aguardando pagamento|cancelado|vencido|isento)(?: · (expira|vence|venceu|sem vencimento)(?: (\d{2}\/\d{2}\/\d{4}))?)?$/))) {
      var SIT = { en: { trial: 'trial', ativo: 'active', 'aguardando pagamento': 'awaiting payment', cancelado: 'cancelled', vencido: 'expired', isento: 'exempt' },
                  es: { trial: 'prueba', ativo: 'activo', 'aguardando pagamento': 'esperando pago', cancelado: 'cancelado', vencido: 'vencido', isento: 'exento' } };
      var VER = { en: { expira: 'expires', vence: 'renews', venceu: 'expired on', 'sem vencimento': 'no expiry' },
                  es: { expira: 'vence', vence: 'vence', venceu: 'venció el', 'sem vencimento': 'sin vencimiento' } };
      var out = translate(m[1], lang) + ' · ' + SIT[lang][m[2]];
      if (m[3]) out += ' · ' + VER[lang][m[3]] + (m[4] ? ' ' + m[4] : '');
      return out;
    }
    if ((m = s.match(/^(\d{2}\/\d{2}\/\d{4}) a (\d{2}\/\d{2}\/\d{4}) \((\d+) dias\)$/))) {
      return m[1] + (lang === 'en' ? ' to ' : ' hasta ') + m[2] + ' (' + m[3] + (lang === 'en' ? ' days)' : ' días)');
    }
    if ((m = s.match(/^Período: (.+) • Emitido em (.+) às (.+)$/))) {
      return (lang === 'en' ? 'Period: ' : 'Período: ') + translate(m[1], lang) +
        (lang === 'en' ? ' • Issued on ' : ' • Emitido el ') + m[2] +
        (lang === 'en' ? ' at ' : ' a las ') + m[3];
    }
    if ((m = s.match(/^Nível de Confiança: (.+)$/))) {
      return (lang === 'en' ? 'Confidence Level: ' : 'Nivel de Confianza: ') + m[1];
    }
    if ((m = s.match(/^(\d+)% Concluído$/))) {
      return m[1] + (lang === 'en' ? '% complete' : '% completado');
    }
    if ((m = s.match(/^O arquivo "(.+)" (.+)$/))) {
      return (lang === 'en' ? 'The file "' : 'El archivo "') + m[1] + '" ' + translate(m[2], lang);
    }
    return s;
  }
  function toPt(s) { return REV.en[s] || REV.es[s] || s; }

  var SKIP_TAGS = { SCRIPT: 1, STYLE: 1, TEXTAREA: 1, CODE: 1, PRE: 1, NOSCRIPT: 1 };
  function skipped(node) {
    var el = node.nodeType === 1 ? node : node.parentElement;
    while (el) {
      if (SKIP_TAGS[el.tagName]) return true;
      if (el.id === 'contrato-texto' || el.id === 'edras-idiomas') return true;
      if (el.hasAttribute && el.hasAttribute('data-i18n-skip')) return true;
      /* option sem value: o texto É o valor enviado — nunca traduzir */
      if (el.tagName === 'OPTION' && !el.hasAttribute('value')) return true;
      el = el.parentElement;
    }
    return false;
  }

  var nodeState = new WeakMap(), attrState = new WeakMap(), applying = false;
  var ATTRS = ['placeholder', 'title', 'aria-label', 'alt'];

  function applyText(node) {
    if (skipped(node)) return;
    var raw = node.nodeValue, key = norm(raw);
    if (!key) return;
    var st = nodeState.get(node);
    if (!st || (raw !== st.applied && key !== norm(st.applied))) {
      st = { pt: toPt(key), applied: raw };
      nodeState.set(node, st);
    }
    var out = translate(st.pt, current);
    var lead = raw.match(/^\s*/)[0], tail = raw.match(/\s*$/)[0];
    var next = (out === key && current !== 'pt' && st.pt === key) ? raw : lead + out + tail;
    if (next !== raw) node.nodeValue = next;
    st.applied = node.nodeValue;
  }
  function applyAttrs(el) {
    if (skipped(el)) return;
    ATTRS.forEach(function (a) {
      if (!el.hasAttribute || !el.hasAttribute(a)) return;
      var raw = el.getAttribute(a), key = norm(raw);
      if (!key) return;
      var all = attrState.get(el) || {};
      var st = all[a];
      if (!st || (raw !== st.applied && key !== norm(st.applied))) {
        st = { pt: toPt(key), applied: raw }; all[a] = st; attrState.set(el, all);
      }
      var out = translate(st.pt, current);
      if (out !== raw) el.setAttribute(a, out);
      st.applied = el.getAttribute(a);
    });
  }
  var titlePt = null, metaPt = null;
  function applyAll() {
    if (!document.body) return;
    applying = true;
    try {
      var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      var nodes = [], n;
      while ((n = walker.nextNode())) nodes.push(n);
      nodes.forEach(applyText);
      document.querySelectorAll('[placeholder],[title],[aria-label],[alt]').forEach(applyAttrs);
      if (titlePt === null) titlePt = toPt(norm(document.title));
      document.title = translate(titlePt, current);
      var meta = document.querySelector('meta[name="description"]');
      if (meta) {
        if (metaPt === null) metaPt = toPt(norm(meta.getAttribute('content') || ''));
        meta.setAttribute('content', translate(metaPt, current));
      }
      document.documentElement.lang = current === 'pt' ? 'pt-BR' : current;
      contractNotice();
      paintSelector();
    } finally { applying = false; }
  }

  /* Aviso no contrato: interface traduzida, texto jurídico vale em PT. */
  var NOTICE = {
    en: 'Note: the contract text below is in Portuguese, and the Portuguese version is the legally binding one. The interface around it has been translated for your convenience.',
    es: 'Aviso: el texto del contrato a continuación está en portugués, y la versión en portugués es la jurídicamente válida. La interfaz que lo rodea fue traducida para su comodidad.'
  };
  function contractNotice() {
    var box = document.getElementById('contrato-texto');
    if (!box) return;
    var el = document.getElementById('edras-aviso-idioma-contrato');
    if (current === 'pt') { if (el) el.remove(); return; }
    if (!el) {
      el = document.createElement('div');
      el.id = 'edras-aviso-idioma-contrato';
      el.setAttribute('role', 'note');
      el.style.cssText = 'background:#fff7e0;color:#5b4a00;border:1px solid #e3c878;border-radius:10px;padding:12px 16px;margin:0 0 14px;font-size:14px;line-height:1.5;';
      box.parentNode.insertBefore(el, box);
    }
    if (el.textContent !== NOTICE[current]) el.textContent = NOTICE[current];
    if (el.style.display !== '') el.style.display = '';
  }

  /* Seletor de idioma (canto inferior esquerdo, fora da impressão). */
  var LABELS = { pt: 'Português', en: 'English', es: 'Español' };
  function paintSelector() {
    var bar = document.getElementById('edras-idiomas');
    if (!bar) return;
    bar.querySelectorAll('button').forEach(function (b) {
      var on = b.dataset.lang === current;
      b.style.background = on ? '#c9a227' : 'transparent';
      b.style.color = on ? '#070a12' : '#eaf3fe';
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  function buildSelector() {
    if (document.getElementById('edras-idiomas')) return;
    var style = document.createElement('style');
    style.textContent = '@media print{#edras-idiomas{display:none!important}}';
    document.head.appendChild(style);
    var bar = document.createElement('div');
    bar.id = 'edras-idiomas'; bar.className = 'notranslate'; bar.setAttribute('translate', 'no');
    bar.setAttribute('role', 'group');
    bar.setAttribute('aria-label', 'Idioma / Language / Idioma');
    bar.style.cssText = 'position:fixed;left:14px;bottom:14px;z-index:2147483647;display:flex;gap:2px;background:#070a12;border:1px solid rgba(234,243,254,.35);border-radius:999px;padding:3px;box-shadow:0 4px 16px rgba(0,0,0,.35);font-family:inherit;';
    LANGS.forEach(function (l) {
      var b = document.createElement('button');
      b.type = 'button'; b.dataset.lang = l; b.textContent = l.toUpperCase();
      b.title = LABELS[l]; b.setAttribute('aria-label', LABELS[l]);
      b.style.cssText = 'border:0;border-radius:999px;padding:6px 12px;font-size:13px;font-weight:700;cursor:pointer;background:transparent;color:#eaf3fe;';
      b.addEventListener('click', function () { setLang(l); });
      bar.appendChild(b);
    });
    document.body.appendChild(bar);
    paintSelector();
  }

  function setLang(l) {
    if (LANGS.indexOf(l) < 0) return;
    current = l;
    try { localStorage.setItem('edras_idioma', l); } catch (e) {}
    applyAll();
  }

  var timer = null;
  function schedule() {
    if (applying) return;
    clearTimeout(timer);
    timer = setTimeout(applyAll, 60);
  }
  function init() {
    /* O idioma e nosso (PT/EN/ES revisado): impede o tradutor automatico
       do navegador de retraduzir a pagina e corromper os textos. */
    if (!document.querySelector('meta[name="google"][content="notranslate"]')) {
      var m = document.createElement('meta');
      m.name = 'google'; m.content = 'notranslate';
      document.head.appendChild(m);
    }
    document.documentElement.classList.add('notranslate');
    document.documentElement.setAttribute('translate', 'no');
    buildSelector();
    applyAll();
    new MutationObserver(schedule).observe(document.body, {
      childList: true, subtree: true, characterData: true
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();

  window.EDRAS_I18N = {
    t: function (s) { return translate(norm(s), current); },
    set: setLang,
    get: function () { return current; },
    entries: ENTRIES.length
  };
})();
