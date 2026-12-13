/* EDRAS 360° — Operação por voz (navegação e consulta).
 *
 * Privacidade: o áudio NÃO é gravado nem enviado ao servidor do EDRAS.
 * O reconhecimento é o do próprio navegador (Web Speech API, pt-BR) e o
 * microfone só é acionado quando a pessoa toca no botão. Sem suporte ou
 * sem permissão, o mesmo comando pode ser digitado no painel — o uso sem
 * voz nunca trava.
 *
 * Segurança: voz só navega, busca e lê em voz alta. Nenhum comando de
 * escrita (salvar, excluir, aprovar, pagar, revogar...) é executado por
 * voz; a tela pede a ação manual, com a confirmação normal do sistema.
 */
(function () {
  'use strict';

  var EXEMPLOS = [
    'abrir visão geral',
    'abrir carteira de empresas',
    'buscar <nome da empresa>',
    'ler o resumo',
    'ler o diagnóstico',
    'ver pontuação',
    'voltar',
    'parar',
    'ajuda'
  ];

  /* Verbos/ações de escrita: nunca executados por voz. */
  var ESCRITA = ['salvar', 'excluir', 'apagar', 'deletar', 'aprovar', 'recusar',
    'pagar', 'pagamento', 'enviar', 'revogar', 'vincular', 'desvincular',
    'gerar chave', 'criar chave', 'cadastrar', 'confirmar pagamento',
    'assinar', 'aceitar termo', 'sair da conta', 'logout'];

  function normalizar(txt) {
    return String(txt || '').toLowerCase()
      .normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .replace(/[^\w\s]/g, ' ').replace(/\s+/g, ' ').trim();
  }

  function ehEscrita(cmdNorm) {
    return ESCRITA.some(function (v) {
      return (' ' + cmdNorm + ' ').indexOf(' ' + v + ' ') >= 0 ||
             cmdNorm.indexOf(v + ' ') === 0;
    });
  }

  /* Parser puro (testável sem navegador): texto -> intenção. */
  function interpretar(texto) {
    var bruto = String(texto || '').trim();
    var c = normalizar(bruto);
    if (!c) return { tipo: 'vazio' };
    if (ehEscrita(c)) return { tipo: 'escrita_bloqueada', texto: bruto };
    if (/^(ajuda|comandos|o que voce (faz|sabe fazer)|me ajuda)/.test(c))
      return { tipo: 'ajuda' };
    if (/^(parar|pare|cancelar|silencio|calar|stop)$/.test(c))
      return { tipo: 'parar' };
    if (/^(voltar|volta|pagina anterior|tela anterior)$/.test(c))
      return { tipo: 'voltar' };
    if (/^(descer|rola para baixo|rolar para baixo)$/.test(c))
      return { tipo: 'rolar', direcao: 'baixo' };
    if (/^(subir|rola para cima|rolar para cima|topo|inicio da pagina)$/.test(c))
      return { tipo: 'rolar', direcao: 'cima' };
    /* "ver pontuação", "qual é o score": consulta da pontuação. */
    if (/^(ver|mostrar|mostre|qual|quanto|ler|leia|le|falar|fale|ouvir)\b.*\b(pontuacao|score)\b/.test(c) ||
        /^(pontuacao|score)$/.test(c))
      return { tipo: 'ler', alvo: 'pontuacao' };
    var m = c.match(/^(ler|leia|le|falar|fale|ouvir)\s+(o\s+|a\s+)?(resumo|diagnostico|pagina|tela|relatorio|score|pontuacao|resultado).*$/);
    if (m) return { tipo: 'ler', alvo: m[3] === 'score' ? 'pontuacao' : m[3] };
    m = bruto.match(/^(?:buscar|busca|procurar|procure|pesquisar|encontrar)\s+(.+)$/i);
    if (m) return { tipo: 'buscar', termo: m[1].trim() };
    m = bruto.match(/^(?:abrir|abra|ir para|vai para|mostrar|mostre|acessar|entrar em|ver)\s+(?:a\s+|o\s+|na\s+|no\s+)?(.+)$/i);
    if (m) return { tipo: 'abrir', alvo: m[1].trim() };
    /* Nome de seção falado sozinho também navega ("visão geral"). */
    if (c.split(' ').length <= 5) return { tipo: 'abrir', alvo: bruto };
    return { tipo: 'desconhecido', texto: bruto };
  }

  /* Respostas de confirmação/negação (fluxo de ação que grava). */
  function ehConfirmacao(texto) {
    return /^(sim|confirmar|confirmo|pode|ok|isso|quero)$/.test(normalizar(texto));
  }
  function ehNegacao(texto) {
    return /^(nao|cancelar|cancela|desistir|deixa|para)$/.test(normalizar(texto));
  }

  /* Escolha entre várias correspondências: número falado/digitado ou nome. */
  function escolherOpcao(texto, opcoes) {
    var c = normalizar(texto);
    var numeros = { um: 1, uma: 1, dois: 2, duas: 2, tres: 3, quatro: 4, cinco: 5 };
    var n = parseInt(c, 10);
    if (!isNaN(n) && n >= 1 && n <= opcoes.length) return n - 1;
    if (numeros[c] && numeros[c] <= opcoes.length) return numeros[c] - 1;
    var achados = [];
    opcoes.forEach(function (op, i) {
      if (normalizar(op).indexOf(c) >= 0 && c.length > 2) achados.push(i);
    });
    return achados.length === 1 ? achados[0] : -1;
  }

  /* Erros do reconhecimento -> retorno claro em português (tela + fala).
   * Nenhum deles executa ação; todos oferecem o comando digitado. */
  function retornoErroReconhecimento(erro) {
    switch (erro) {
      case 'not-allowed':
      case 'service-not-allowed':
        return { titulo: 'Microfone sem permissão',
          msg: 'O navegador não liberou o microfone. Você pode liberar nas ' +
            'permissões do site ou digitar o comando no campo abaixo — o ' +
            'sistema funciona igual sem voz. Nada foi executado.' };
      case 'no-speech':
        return { titulo: 'Não ouvi nada',
          msg: 'Não ouvi nada (silêncio). Toque no microfone e fale de novo, ' +
            'perto do aparelho, ou digite o comando abaixo. Nada foi executado.' };
      case 'audio-capture':
        return { titulo: 'Microfone não encontrado',
          msg: 'Não encontrei um microfone neste aparelho. Digite o comando ' +
            'abaixo para continuar. Nada foi executado.' };
      case 'network':
        return { titulo: 'Sem rede para reconhecer a fala',
          msg: 'A rede caiu e o navegador não conseguiu reconhecer a fala. ' +
            'Confira a conexão ou digite o comando abaixo — comandos locais ' +
            'como voltar, rolar e ler a tela continuam valendo. Nada foi executado.' };
      case 'aborted':
        return { titulo: 'Escuta cancelada',
          msg: 'Escuta cancelada. Nada foi executado. Toque no microfone ' +
            'quando quiser falar de novo.' };
      default:
        return { titulo: 'A escuta falhou',
          msg: 'A escuta falhou (' + erro + '). Digite o comando abaixo ' +
            'para continuar. Nada foi executado.' };
    }
  }

  /* Fala incompreensível/ruído: confiança baixa não executa nada. */
  function falaConfiavel(confianca) {
    return !(typeof confianca === 'number' && confianca > 0 && confianca < 0.4);
  }

  /* ---------- texto falado (TTS): nunca número solto ----------
   * A tela mantém o formato visual; o que vai para a voz é reescrito com
   * contexto completo e natural: de quê é cada número, unidade (reais e
   * centavos, por cento, pontos, de 100), datas por extenso e símbolos
   * (R$, %, /, ·, —, →) traduzidos. Fala pausada: rate lento e frases
   * curtas, uma por utterance (pausa natural entre elas). */
  var CONFIG_FALA = { rate: 0.85, pitch: 1, lang: 'pt-BR' };
  var MESES_FALA = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho',
    'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];

  /* "93,6"/"93.6" -> "93 vírgula 6"; "100.0"/"100,0" -> "100";
   * "1.234" (milhar pt-BR) -> "1234". */
  function numeroFalado(bruto) {
    var s = String(bruto).trim().replace(/\s/g, '');
    var neg = /^-/.test(s) || /^−/.test(s);
    s = s.replace(/^[-−+]/, '');
    if (/^\d{1,3}(\.\d{3})+(,\d+)?$/.test(s)) s = s.replace(/\./g, '');
    var partes = s.split(/[.,]/);
    var inteiro = partes[0].replace(/^0+(?=\d)/, '') || '0';
    var frac = (partes[1] || '').replace(/0+$/, '');
    var txt = frac ? inteiro + ' vírgula ' + frac : inteiro;
    return (neg && txt !== '0' ? 'menos ' : '') + txt;
  }

  /* Valor monetário falado: "289,90" -> "289 reais e 90 centavos". */
  function dinheiroFalado(bruto) {
    var s = String(bruto).trim().replace(/R\$\s*/gi, '').replace(/\s/g, '');
    var neg = /^-/.test(s) || /^−/.test(s);
    s = s.replace(/^[-−+]/, '');
    if (/^\d{1,3}(\.\d{3})+(,\d+)?$/.test(s)) s = s.replace(/\./g, '');
    var partes = s.split(/[.,]/);
    var reais = parseInt(partes[0] || '0', 10);
    var cent = parseInt(((partes[1] || '') + '00').slice(0, 2), 10);
    var txt;
    if (reais && cent)
      txt = reais + (reais === 1 ? ' real e ' : ' reais e ') +
        cent + (cent === 1 ? ' centavo' : ' centavos');
    else if (reais) txt = reais + (reais === 1 ? ' real' : ' reais');
    else if (cent) txt = cent + (cent === 1 ? ' centavo' : ' centavos');
    else txt = 'zero reais';
    return (neg && (reais || cent) ? 'menos ' : '') + txt;
  }

  function dataFalada(dia, mes, ano) {
    var m = MESES_FALA[parseInt(mes, 10) - 1];
    if (!m) return dia + ' do ' + mes;
    return parseInt(dia, 10) + ' de ' + m + (ano ? ' de ' + ano : '');
  }

  /* Normalização genérica de qualquer texto que será falado. */
  function textoParaFala(texto) {
    var t = String(texto || '');
    t = t.replace(/[\u2605\u2713\u2714\u26A0\uFE0F\uD83C-\uD83E][\uDC00-\uDFFF]?/g, ' ');
    t = t.replace(/(\d+)\s*item\(ns\)/gi, function (_, n) {
          return n + (n === '1' ? ' item' : ' itens'); })
         .replace(/(\d+)\s*t[íi]tulo\(s\)/gi, function (_, n) {
          return n + (n === '1' ? ' título' : ' títulos'); })
         .replace(/\bitem\(ns\)/gi, 'itens')
         .replace(/\bt[íi]tulo\(s\)/gi, 'títulos')
         .replace(/(\w)\(s\)/g, '$1s');
    /* CNPJ: dígitos um a um, com o rótulo. */
    t = t.replace(/\b(\d{2})\.(\d{3})\.(\d{3})\/(\d{4})-(\d{2})\b/g,
      function (_, a, b, c, d, e) {
        return 'CNPJ ' + (a + b + c + d + e).split('').join(' ');
      });
    /* Datas e horas por extenso. */
    t = t.replace(/\b(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{1,2}):(\d{2})(?::\d{2})?)?\b/g,
      function (_, ano, mes, dia, hh, mm) {
        var s = dataFalada(dia, mes, ano);
        if (hh !== undefined)
          s += ', às ' + parseInt(hh, 10) + ' horas' +
            (parseInt(mm, 10) ? ' e ' + parseInt(mm, 10) + ' minutos' : '');
        return s;
      });
    t = t.replace(/\b(\d{1,2})\/(\d{1,2})\/(\d{4})(?:\s+(?:às\s+)?(\d{1,2}):(\d{2}))?\b/g,
      function (_, dia, mes, ano, hh, mm) {
        var s = dataFalada(dia, mes, ano);
        if (hh !== undefined)
          s += ', às ' + parseInt(hh, 10) + ' horas' +
            (parseInt(mm, 10) ? ' e ' + parseInt(mm, 10) + ' minutos' : '');
        return s;
      });
    t = t.replace(/\b(\d{1,2})\/(\d{4})\b/g, function (_, mes, ano) {
      return (MESES_FALA[parseInt(mes, 10) - 1] || mes) + ' de ' + ano;
    });
    t = t.replace(/(^|\s)(\d{1,2}):(\d{2})(?::\d{2})?\b/g,
      function (_, pre, hh, mm) {
        return pre + parseInt(hh, 10) + ' horas' +
          (parseInt(mm, 10) ? ' e ' + parseInt(mm, 10) + ' minutos' : '');
      });
    /* Dinheiro: R$ 1.234,56 -> 1234 reais e 56 centavos. */
    t = t.replace(/(^|[\s(])(-|−)?\s*R\$\s*(-|−)?\s*([\d.]+(?:,\d{1,2})?)/gi,
      function (_, pre, n1, n2, valor) {
        return pre + dinheiroFalado((n1 || n2 ? '-' : '') + valor);
      });
    /* Percentual, com período quando houver. */
    t = t.replace(/(^|[\s(])(-|−)?\s*([\d]+(?:[.,]\d+)?)\s*%\s*a\.m\./gi,
      function (_, pre, neg, n) {
        return pre + numeroFalado((neg ? '-' : '') + n) + ' por cento ao mês'; });
    t = t.replace(/(^|[\s(])(-|−)?\s*([\d]+(?:[.,]\d+)?)\s*%\s*a\.a\./gi,
      function (_, pre, neg, n) {
        return pre + numeroFalado((neg ? '-' : '') + n) + ' por cento ao ano'; });
    t = t.replace(/(^|[\s(])(-|−)?\s*([\d]+(?:[.,]\d+)?)\s*%/g,
      function (_, pre, neg, n) {
        return pre + numeroFalado((neg ? '-' : '') + n) + ' por cento'; });
    /* Score e frações: "76 / 100" -> "76 de 100"; "76 → 91" -> "76 para 91". */
    t = t.replace(/([\d]+(?:[.,]\d+)?)\s*→\s*([\d]+(?:[.,]\d+)?)\s*\/\s*100\b/g,
      function (_, a, b) {
        return numeroFalado(a) + ' de 100, subindo para ' + numeroFalado(b) + ' de 100';
      });
    t = t.replace(/([\d]+(?:[.,]\d+)?)\s*→\s*([\d]+(?:[.,]\d+)?)/g,
      function (_, a, b) { return numeroFalado(a) + ' para ' + numeroFalado(b); });
    t = t.replace(/([\d]+(?:[.,]\d+)?)\s*\/\s*100\b/g,
      function (_, n) { return numeroFalado(n) + ' de 100'; });
    /* Pontos e sinais. */
    t = t.replace(/\(\s*[-−]\s*([\d]+(?:[.,]\d+)?)\s+no score\s*\)/gi,
      function (_, n) { return '. Desconto de ' + numeroFalado(n) + ' pontos no score'; });
    t = t.replace(/\bpts\b/gi, 'pontos');
    t = t.replace(/(^|[\s(])\+\s*([\d]+(?:[.,]\d+)?)/g,
      function (_, pre, n) { return pre + 'mais ' + numeroFalado(n); });
    t = t.replace(/(^|[\s(])[-−]\s*([\d]+(?:[.,]\d+)?)/g,
      function (_, pre, n) { return pre + 'menos ' + numeroFalado(n); });
    /* Decimais restantes e milhares. */
    t = t.replace(/\b\d{1,3}(?:\.\d{3})+(?:,\d+)?\b/g,
      function (n) { return numeroFalado(n); });
    t = t.replace(/\b\d+[.,]\d+\b/g, function (n) { return numeroFalado(n); });
    /* Símbolos e separadores visuais. */
    t = t.replace(/\b360°/g, '360').replace(/°/g, ' graus');
    t = t.replace(/(\d)\s*×\s*(\d)/g, '$1 vezes $2').replace(/\s*×\s*/g, ' e ');
    t = t.replace(/\s*&\s*/g, ' e ');
    t = t.replace(/\/m[êe]s\b/gi, ' por mês').replace(/\/ano\b/gi, ' por ano')
         .replace(/\/dia\b/gi, ' por dia');
    t = t.replace(/\be\/ou\b/gi, 'ou')
         .replace(/([A-Za-zÀ-ÿ])\s*\/\s*([A-Za-zÀ-ÿ])/g, '$1 e $2');
    t = t.replace(/\s*[·•|]\s*/g, '. ').replace(/\s*[—–]\s*/g, ', ')
         .replace(/\s*→\s*/g, ' para ').replace(/…/g, '.')
         .replace(/\s--\s/g, ' ').replace(/^--$/, '');
    t = t.replace(/^\s*(\d+)\)\s*/gm, 'Opção $1: ');
    t = t.replace(/\(([^)]{1,80})\)/g, ', $1,');
    t = t.replace(/\s+/g, ' ').replace(/\s+([.,;:!?])/g, '$1')
         .replace(/,\s*,/g, ',').replace(/\.\s*\./g, '.').trim();
    t = t.replace(/^[,.\s]+/, '');
    t = t.replace(/(^|[.!?]\s+)([a-zà-ÿ])/g, function (_, pre, letra) {
      return pre + letra.toUpperCase();
    });
    if (t && !/[.!?]$/.test(t)) t += '.';
    return t;
  }

  /* Frases curtas para fala pausada (uma utterance por frase). */
  function frasesParaFala(texto) {
    var t = textoParaFala(texto);
    if (!t) return [];
    var frases = [];
    t.split(/(?<=[.!?])\s+/).forEach(function (frase) {
      var f = frase.trim();
      while (f.length > 160) {
        var corte = f.lastIndexOf(',', 160);
        if (corte < 60) corte = f.lastIndexOf(' ', 160);
        if (corte < 60) break;
        frases.push(f.slice(0, corte).trim() + '.');
        f = f.slice(corte + 1).trim();
      }
      if (f) frases.push(f);
    });
    return frases;
  }

  /* Confirmação falada curta antes de executar (null = sem confirmação:
   * erro, parar e escrita bloqueada falam direto o retorno). */
  function confirmacaoDoComando(cmd) {
    if (!cmd) return null;
    switch (cmd.tipo) {
      case 'ler':
        if (cmd.alvo === 'pontuacao') return 'Confirmado, vou verificar a pontuação.';
        if (cmd.alvo === 'diagnostico') return 'Confirmado, vou ler o diagnóstico.';
        if (cmd.alvo === 'pagina' || cmd.alvo === 'tela')
          return 'Confirmado, vou ler a tela.';
        return 'Confirmado, vou ler o resumo.';
      case 'buscar': return 'Confirmado, vou buscar ' + cmd.termo + '.';
      case 'abrir': return 'Confirmado, vou abrir ' + cmd.alvo + '.';
      case 'voltar': return 'Confirmado, voltando para a tela anterior.';
      case 'rolar':
        return 'Confirmado, vou rolar a página para ' +
          (cmd.direcao === 'baixo' ? 'baixo.' : 'cima.');
      case 'ajuda': return 'Confirmado, vou listar os comandos por voz.';
      default: return null;
    }
  }

  /* Padrão de toda leitura com número: dizer DE QUE É e QUAL É o valor,
   * sempre os dois juntos, em frases curtas. Score:
   * "A pontuação é do diagnóstico financeiro da empresa X.
   *  O score é 100 de 100." Nunca só o número, nunca só o rótulo. */
  function fraseScore(deQue, valor, empresa) {
    var sujeito = deQue + (empresa ? ' da empresa ' + empresa : '');
    if (/sem dados/i.test(String(valor)))
      return 'A pontuação é ' + sujeito +
        '. O score ainda não tem dados suficientes para pontuar.';
    return 'A pontuação é ' + sujeito + '. O score é ' +
      numeroFalado(valor) + ' de 100.';
  }

  /* Rótulo natural de um indicador da ponte/resumo + unidade do valor. */
  function fraseIndicador(secao, rotulo, valorBruto) {
    var r = normalizar(rotulo);
    var valor = String(valorBruto).trim();
    if (!valor || valor === '—' || valor === '--') return null;
    var contexto = null, unidade = null;
    var ehNumero = /^[-−+]?[\d.]+(?:,\d+)?%?$/.test(valor.replace(/\s/g, ''));
    if (/score/.test(r)) {
      var deQue = /atual/.test(r) ? 'do score atual, de hoje'
        : /futuro/.test(r) ? 'do score futuro, com o projeto'
        : /360/.test(r) ? 'do Score 360'
        : 'do diagnóstico financeiro';
      return fraseScore(deQue, valor.replace(/\s*\/\s*100$/, ''), null);
    } else if (/margem/.test(r)) {
      contexto = /pct/.test(r) ? 'Margem' : rotulo.trim(); unidade = 'pct';
    }
    else if (/variacao|tendencia|crescimento/.test(r)) {
      contexto = 'Variação do faturamento frente ao período anterior';
      unidade = 'pct';
    } else if (/mes atual/.test(r)) {
      contexto = 'Faturamento do mês atual'; unidade = 'reais';
    } else if (/mes anterior/.test(r)) {
      contexto = 'Faturamento do mês anterior'; unidade = 'reais';
    } else if (/total 90d|total dos ultimos/.test(r)) {
      contexto = 'Faturamento total dos últimos 90 dias'; unidade = 'reais';
    } else if (/resultado 90d/.test(r)) {
      contexto = 'Resultado dos últimos 90 dias'; unidade = 'reais';
    } else if (/vencidas qtd|vencidos qtd/.test(r)) {
      contexto = 'Contas vencidas'; unidade = 'contas';
    } else if (/vencidas valor|vencidos valor/.test(r)) {
      contexto = 'Valor das contas vencidas'; unidade = 'reais';
    } else if (/abertas qtd/.test(r)) {
      contexto = 'Contas abertas'; unidade = 'contas';
    } else if (/abertas valor/.test(r)) {
      contexto = 'Valor das contas abertas'; unidade = 'reais';
    } else if (/receber/.test(r)) {
      contexto = 'Contas a receber'; unidade = /qtd/.test(r) ? 'contas' : 'reais';
    } else if (/pagar/.test(r)) {
      contexto = 'Contas a pagar'; unidade = /qtd/.test(r) ? 'contas' : 'reais';
    } else if (/abaixo minimo|abaixo do minimo/.test(r)) {
      contexto = 'Itens de estoque abaixo do mínimo'; unidade = 'itens';
    } else if (/valor estoque|valor do estoque/.test(r)) {
      contexto = 'Valor do estoque'; unidade = 'reais';
    } else if (/^itens$/.test(r) && /estoque/.test(normalizar(secao || ''))) {
      contexto = 'Itens em estoque'; unidade = 'itens';
    } else if (/faturamento|receita|resultado|lucro|saldo|caixa|valor|potencial|despesa|custo|ticket/.test(r)) {
      contexto = rotulo.trim(); unidade = 'reais';
    } else if (/risco|cet|aliquota|taxa|percentual|pct/.test(r)) {
      contexto = rotulo.trim().replace(/\s*pct$/i, ''); unidade = 'pct';
    } else if (/qtd|quantidade|contas|vendas|clientes|itens/.test(r)) {
      contexto = rotulo.trim().replace(/\s*qtd$/i, ''); unidade = 'contagem';
    } else {
      contexto = (secao && r.length <= 18 ? secao + ' — ' : '') + rotulo.trim();
    }
    if (!ehNumero && !/R\$/i.test(valor))
      return textoParaFala(contexto + ': ' + valor);
    var falado;
    if (unidade === 'score') falado = numeroFalado(valor) + ' de 100';
    else if (unidade === 'pct')
      falado = numeroFalado(valor.replace('%', '')) + ' por cento';
    else if (unidade === 'reais') falado = dinheiroFalado(valor);
    else if (unidade === 'contas')
      falado = numeroFalado(valor) + (numeroFalado(valor) === '1' ? ' conta' : ' contas');
    else if (unidade === 'itens')
      falado = numeroFalado(valor) + (numeroFalado(valor) === '1' ? ' item' : ' itens');
    else falado = textoParaFala(valor).replace(/\.$/, '');
    return textoParaFala(contexto + ': ' + falado);
  }

  /* Leitura de um bloco da tela (resumo/diagnóstico) com contexto:
   * linhas de rótulo + valor viram frases completas; seções da ponte
   * (Faturamento/Resultado/Contas/Estoque/Vendas/Clientes) dão a
   * unidade de cada número. */
  var SECOES_LEITURA = ['faturamento', 'resultado', 'contas', 'estoque',
    'vendas', 'clientes', 'achados'];
  function leituraParaFala(textoBruto) {
    var linhas = String(textoBruto || '').split('\n')
      .map(function (l) { return l.replace(/\s+/g, ' ').trim(); })
      .filter(Boolean);
    var frases = [], secao = null, rotuloPendente = null, empresa = null;
    /* Diagnóstico da ponte: 1ª linha é a empresa, depois vem o score. */
    var temScorePonte = linhas.some(function (l) { return /score da ponte/i.test(l); });
    if (temScorePonte && linhas.length && linhas[0].indexOf(':') < 0 &&
        linhas[0].length <= 80) {
      empresa = linhas[0];
      frases.push('Diagnóstico da empresa ' + empresa + '.');
      linhas = linhas.slice(1);
    }
    function empurrar(f) { if (f) frases.push(f); }
    linhas.forEach(function (linha) {
      var ln = normalizar(linha);
      if (SECOES_LEITURA.indexOf(ln) >= 0) {
        secao = linha; rotuloPendente = null;
        if (ln === 'achados') empurrar('Achados do diagnóstico:');
        return;
      }
      var mScore = linha.match(/score(?:\s+da\s+ponte)?\s*:\s*(sem dados|[-−+]?[\d.,]+)/i);
      if (mScore) {
        rotuloPendente = null;
        empurrar(fraseScore('do diagnóstico financeiro', mScore[1], empresa));
        return;
      }
      /* Linha com data/hora é frase corrida, não indicador. */
      if (/\d{1,2}\/\d{1,2}\/\d{4}|\d{4}-\d{2}-\d{2}/.test(linha)) {
        if (rotuloPendente) { empurrar(textoParaFala(rotuloPendente)); rotuloPendente = null; }
        empurrar(textoParaFala(linha.replace(/\s*·\s*/g, '. ')));
        return;
      }
      /* Linha de indicadores separados por · : "Mes atual: 289,90 · ..." */
      if (linha.indexOf('·') >= 0 && linha.indexOf(':') >= 0) {
        rotuloPendente = null;
        linha.split('·').forEach(function (parte) {
          var p = parte.trim().match(/^([^:]{2,60}):\s*(.+)$/);
          if (p) empurrar(fraseIndicador(secao, p[1], p[2]));
          else if (parte.trim()) empurrar(textoParaFala(parte.trim()));
        });
        return;
      }
      var par = linha.match(/^([^:]{2,60}):\s*(.+)$/);
      if (par && par[2].length <= 60 && !/[.!?]$/.test(par[2])) {
        rotuloPendente = null;
        empurrar(fraseIndicador(secao, par[1], par[2]));
        return;
      }
      var soValor = /^[-−+]?R?\$?\s*[\d.,]+%?$/.test(linha) ||
        /^→?\s*[\d.,]+\s*\/\s*100$/.test(linha) || linha === '--' || linha === '—';
      if (soValor && !rotuloPendente && linha.indexOf('→') >= 0) {
        var setaSolta = linha.match(/([\d.,]+)\s*\/\s*100/);
        if (setaSolta) {
          empurrar(fraseScore('do score futuro, com o projeto', setaSolta[1], null));
          return;
        }
      }
      if (soValor && rotuloPendente) {
        var rot = rotuloPendente; rotuloPendente = null;
        if (linha === '--' || linha === '—') {
          empurrar(textoParaFala(rot + ': sem dados'));
          return;
        }
        var seta = linha.match(/([\d.,]+)\s*\/\s*100/);
        if (/score/i.test(rot) && seta && linha.indexOf('→') >= 0) {
          empurrar(fraseScore('do score futuro, com o projeto', seta[1], null));
          return;
        }
        empurrar(fraseIndicador(secao, rot, linha.replace(/^→\s*/, '')));
        return;
      }
      if (linha.length <= 70 && !/[.!?]$/.test(linha) &&
          !/^[-−+]?[\d.,]+%?$/.test(linha)) {
        /* Rótulo aguardando o valor da próxima linha (card de KPI). */
        if (rotuloPendente) empurrar(textoParaFala(rotuloPendente));
        rotuloPendente = linha;
        return;
      }
      if (rotuloPendente) { empurrar(textoParaFala(rotuloPendente)); rotuloPendente = null; }
      empurrar(textoParaFala(linha));
    });
    if (rotuloPendente) empurrar(textoParaFala(rotuloPendente));
    return frases.join(' ');
  }

  /* Só a pontuação, com contexto, a partir do bloco visível. */
  function extrairPontuacao(textoBruto) {
    var leitura = leituraParaFala(textoBruto);
    var frases = leitura.split(/(?<=[.!?])\s+/).filter(function (f) {
      return /a pontua[çc][ãa]o [ée]|o score [ée]|score atual|score futuro/i.test(f);
    });
    if (!frases.length) return null;
    return frases.join(' ');
  }

  /* Linha de tabela (busca de empresa) falada com o cabeçalho de cada
   * célula: nenhum número sem dizer de quê é. */
  function rotuloDeCelulas(cabecalhos, celulas) {
    var frases = [], nomeEmpresa = null;
    for (var j = 0; j < celulas.length; j++) {
      if (/empresa|cliente|nome/i.test(String(cabecalhos[j] || ''))) {
        nomeEmpresa = String(celulas[j] || '').split('\n')[0].trim() || null;
        break;
      }
    }
    for (var i = 0; i < celulas.length && frases.length < 7; i++) {
      var cab = String(cabecalhos[i] || '').trim();
      var cel = String(celulas[i] || '').split('\n')
        .map(function (s) { return s.trim(); }).filter(Boolean);
      if (!cab || !cel.length || /a[çc][ãa]o/i.test(cab)) continue;
      var valor = cel[0];
      if (valor === '—' || valor === '--') {
        frases.push(textoParaFala(cab + ': sem dados'));
        continue;
      }
      if (/score/i.test(cab) && /^[\d.,]+$/.test(valor)) {
        frases.push(fraseScore('do Score 360', valor, nomeEmpresa));
        continue;
      }
      if (/empresa|cliente|nome/i.test(cab)) {
        frases.push(textoParaFala('Empresa: ' + valor));
        continue;
      }
      frases.push(fraseIndicador(null, cab, valor) ||
        textoParaFala(cab + ': ' + valor));
    }
    return frases.filter(Boolean).join(' ');
  }

  /* ---------- navegador ---------- */
  if (typeof document === 'undefined') {
    if (typeof module !== 'undefined' && module.exports)
      module.exports = { interpretar: interpretar, normalizar: normalizar,
        EXEMPLOS: EXEMPLOS, ehConfirmacao: ehConfirmacao, ehNegacao: ehNegacao,
        escolherOpcao: escolherOpcao,
        retornoErroReconhecimento: retornoErroReconhecimento,
        falaConfiavel: falaConfiavel, CONFIG_FALA: CONFIG_FALA,
        textoParaFala: textoParaFala, frasesParaFala: frasesParaFala,
        leituraParaFala: leituraParaFala, extrairPontuacao: extrairPontuacao,
        rotuloDeCelulas: rotuloDeCelulas, fraseScore: fraseScore,
        confirmacaoDoComando: confirmacaoDoComando };
    return;
  }

  var Reconhecimento = window.SpeechRecognition || window.webkitSpeechRecognition;
  var reconhecimento = null, ouvindo = false;

  var css = document.createElement('style');
  css.textContent =
    '#edras-voz-btn{position:fixed;right:18px;bottom:18px;z-index:99998;width:68px;height:68px;border-radius:50%;border:2px solid #c7a66a;background:#111827;color:#e9d5ad;font-size:30px;cursor:pointer;box-shadow:0 10px 30px rgba(0,0,0,.45)}' +
    '#edras-voz-btn.ouvindo{background:#7f1d1d;color:#fff;border-color:#fca5a5;animation:edrasVozPulso 1s infinite}' +
    '@keyframes edrasVozPulso{0%,100%{transform:scale(1)}50%{transform:scale(1.12)}}' +
    '#edras-voz-painel{position:fixed;right:18px;bottom:98px;z-index:99998;width:min(92vw,360px);background:#111827;color:#f4f1e9;border:1px solid #c7a66a;border-radius:16px;padding:16px;box-shadow:0 18px 50px rgba(0,0,0,.5);font-family:Inter,Segoe UI,Arial,sans-serif;display:none}' +
    '#edras-voz-painel.aberto{display:block}' +
    '#edras-voz-status{font-weight:800;margin:0 0 6px}' +
    '#edras-voz-msg{font-size:14px;line-height:1.55;color:#d6d3cb;white-space:pre-line}' +
    '#edras-voz-linha{display:flex;gap:8px;margin-top:12px}' +
    '#edras-voz-texto{flex:1;padding:11px;border-radius:10px;border:1px solid #394052;background:#0b1020;color:#fff}' +
    '#edras-voz-executar{padding:11px 14px;border-radius:10px;border:0;background:#c7a66a;color:#16120a;font-weight:800;cursor:pointer}' +
    '#edras-voz-priv{font-size:11px;color:#a7aab4;line-height:1.5;margin-top:10px}';
  document.head.appendChild(css);

  var painel = document.createElement('div');
  painel.id = 'edras-voz-painel';
  painel.setAttribute('role', 'dialog');
  painel.setAttribute('aria-label', 'Comando por voz do EDRAS 360');
  painel.innerHTML =
    '<p id="edras-voz-status">Comando por voz</p>' +
    '<div id="edras-voz-msg"></div>' +
    '<div id="edras-voz-linha"><input id="edras-voz-texto" type="text" ' +
    'placeholder="Ou digite o comando aqui" aria-label="Digite o comando">' +
    '<button id="edras-voz-executar" type="button">Executar</button></div>' +
    '<div id="edras-voz-confirma" style="display:none;gap:8px;margin-top:10px">' +
    '<button id="edras-voz-sim" type="button" style="flex:1;padding:11px;border-radius:10px;border:0;background:#c7a66a;color:#16120a;font-weight:800;cursor:pointer">Confirmar</button>' +
    '<button id="edras-voz-nao" type="button" style="flex:1;padding:11px;border-radius:10px;border:1px solid #fca5a5;background:transparent;color:#fca5a5;font-weight:800;cursor:pointer">Cancelar</button></div>' +
    '<p id="edras-voz-priv">Privacidade: o áudio não é gravado nem enviado ao ' +
    'servidor do EDRAS; quem reconhece a fala é o seu navegador, e o microfone ' +
    'só liga quando você toca no botão. Por voz só navegação, busca e leitura — ' +
    'salvar, excluir, aprovar ou pagar continuam manuais, com confirmação na tela.</p>';
  document.body.appendChild(painel);

  var btn = document.createElement('button');
  btn.id = 'edras-voz-btn';
  btn.type = 'button';
  btn.textContent = '\uD83C\uDFA4';
  btn.title = 'Comando por voz';
  btn.setAttribute('aria-label', 'Comando por voz');
  document.body.appendChild(btn);

  var statusEl = painel.querySelector('#edras-voz-status');
  var msgEl = painel.querySelector('#edras-voz-msg');
  var textoEl = painel.querySelector('#edras-voz-texto');

  /* Estado pendente: confirmação de ação que grava OU escolha entre
   * várias correspondências. Enquanto pendente, "confirmar"/"cancelar"
   * (voz, digitado ou botão) resolvem; nenhum outro comando executa. */
  var pendente = null;
  var confirmaEl = painel.querySelector('#edras-voz-confirma');
  function definirPendente(p) {
    pendente = p;
    confirmaEl.style.display = p && p.tipo === 'confirmacao' ? 'flex' : 'none';
  }

  /* A tela mantém o formato visual; a fala pode ser outra versão, com
   * contexto completo (de quê é e qual é cada valor). */
  function dizer(msg, falarTambem, msgFalada) {
    msgEl.textContent = msg;
    if (falarTambem) falar(msgFalada || msg);
  }
  /* Erro: sempre na tela E falado, sem executar nada. */
  function erro(titulo, msg, msgFalada) {
    statusEl.textContent = titulo;
    dizer(msg, true, msgFalada);
  }
  /* Depois da confirmação falada, o retorno entra na fila (não corta a
   * confirmação): confirma -> executa -> retorna, tudo pausado. */
  var enfileirarProximaFala = false;
  function falar(texto) {
    try {
      if (!window.speechSynthesis) return;
      if (!enfileirarProximaFala) window.speechSynthesis.cancel();
      enfileirarProximaFala = false;
      var vozes = window.speechSynthesis.getVoices() || [];
      var vozPt = null;
      for (var i = 0; i < vozes.length; i++)
        if (/pt[-_]BR/i.test(vozes[i].lang)) { vozPt = vozes[i]; break; }
      /* Frases curtas, rate lento: uma utterance por frase, com a
       * pausa natural entre elas. */
      frasesParaFala(String(texto).slice(0, 4000)).forEach(function (frase) {
        var u = new SpeechSynthesisUtterance(frase);
        u.lang = CONFIG_FALA.lang;
        u.rate = CONFIG_FALA.rate;
        u.pitch = CONFIG_FALA.pitch;
        if (vozPt) u.voice = vozPt;
        window.speechSynthesis.speak(u);
      });
    } catch (e) { /* leitura é opcional */ }
  }
  function pararTudo() {
    try { if (window.speechSynthesis) window.speechSynthesis.cancel(); } catch (e) {}
    if (reconhecimento && ouvindo) { try { reconhecimento.stop(); } catch (e) {} }
  }

  function visivel(el) {
    if (!el || el === btn || painel.contains(el)) return false;
    var r = el.getBoundingClientRect();
    var s = window.getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden';
  }
  function textoDe(el) { return (el.innerText || el.textContent || '').trim(); }

  /* Destinos fixos conhecidos do EDRAS. */
  var ROTAS = [
    { nomes: ['portal', 'portal do cliente', 'minha conta'], url: '/portal' },
    { nomes: ['site', 'pagina inicial', 'inicio'], url: '/' },
    { nomes: ['entrar', 'login', 'area do cliente', 'aplicativo'], url: '/entrar' },
    { nomes: ['admin', 'administrador', 'console', 'carteira de consultoria'], url: '/static/admin.html' },
    { nomes: ['contrato', 'contrato de adesao'], url: '/contrato-adesao' }
  ];

  function abrir(alvo) {
    var alvoNorm = normalizar(alvo).replace(/^(a|o|na|no|de|da|do)\s+/, '');
    /* 1) botão/link visível com esse nome (navegação da própria tela) */
    var candidatos = Array.prototype.slice.call(
      document.querySelectorAll('button, a, [role="tab"], [role="button"]')
    ).filter(visivel);
    var notas = [];
    candidatos.forEach(function (el) {
      var t = normalizar(textoDe(el));
      if (!t || ehEscrita(t)) return;
      var nota = t === alvoNorm ? 3 : (t.indexOf(alvoNorm) >= 0 ? 2 :
        (alvoNorm.indexOf(t) >= 0 && t.length > 3 ? 1 : 0));
      if (nota > 0) notas.push({ el: el, nota: nota });
    });
    notas.sort(function (a, b) { return b.nota - a.nota; });
    /* Várias correspondências no mesmo nível: não chuta — pergunta. */
    if (notas.length > 1 && notas[0].nota === notas[1].nota && notas[0].nota < 3) {
      var opcoes = notas.slice(0, 5);
      definirPendente({ tipo: 'escolha', opcoes: opcoes.map(function (o) {
        return { rotulo: textoDe(o.el).slice(0, 60), el: o.el,
                 rotuloFalado: textoParaFala(textoDe(o.el).slice(0, 80)) };
      }) });
      erro('Várias correspondências',
        'Achei mais de uma opção para "' + alvo + '". Diga ou digite o ' +
        'número (ou "cancelar"):\n' + pendente.opcoes.map(function (o, i) {
          return (i + 1) + ') ' + o.rotulo;
        }).join('\n'),
        'Achei mais de uma opção para ' + alvo + '. Diga o número da ' +
        'opção, ou cancelar. ' + pendente.opcoes.map(function (o, i) {
          return 'Opção ' + (i + 1) + ': ' + o.rotuloFalado;
        }).join(' '));
      return;
    }
    if (notas.length) {
      var melhor = notas[0].el;
      melhor.scrollIntoView({ behavior: 'smooth', block: 'center' });
      melhor.click();
      dizer('Abrindo: ' + textoDe(melhor).slice(0, 80), true);
      return;
    }
    /* 2) título/seção da página */
    var titulos = Array.prototype.slice.call(
      document.querySelectorAll('h1, h2, h3, legend')).filter(visivel);
    for (var i = 0; i < titulos.length; i++) {
      if (normalizar(textoDe(titulos[i])).indexOf(alvoNorm) >= 0) {
        titulos[i].scrollIntoView({ behavior: 'smooth', block: 'start' });
        dizer('Seção: ' + textoDe(titulos[i]).slice(0, 80));
        return;
      }
    }
    /* 3) rota conhecida */
    for (var j = 0; j < ROTAS.length; j++) {
      if (ROTAS[j].nomes.indexOf(alvoNorm) >= 0) {
        dizer('Abrindo ' + alvo + '…');
        /* Espera a confirmação falada terminar antes de trocar de página. */
        var url = ROTAS[j].url;
        setTimeout(function () { window.location.href = url; }, 1400);
        return;
      }
    }
    naoEntendi('abrir ' + alvo);
  }

  function rotuloFaladoDoElemento(el) {
    if (el.tagName === 'TR') {
      var tabela = el.closest ? el.closest('table') : null;
      var cabecalhos = tabela ? Array.prototype.map.call(
        tabela.querySelectorAll('thead th'), textoDe) : [];
      var celulas = Array.prototype.map.call(
        el.querySelectorAll('td, th'), function (td) {
          return (td.innerText || td.textContent || '').trim();
        });
      var falado = rotuloDeCelulas(cabecalhos, celulas);
      if (falado) return falado;
    }
    return leituraParaFala(textoDe(el));
  }

  function buscar(termo) {
    var campo = Array.prototype.slice.call(
      document.querySelectorAll('input[type="search"], input[placeholder*="usca" i], input[placeholder*="esquis" i], input[placeholder*="iltr" i]')
    ).filter(visivel)[0];
    if (campo) {
      campo.focus();
      campo.value = termo;
      ['input', 'change', 'keyup'].forEach(function (ev) {
        campo.dispatchEvent(new Event(ev, { bubbles: true }));
      });
      dizer('Buscando por: ' + termo);
      return;
    }
    var termoNorm = normalizar(termo);
    var linhas = Array.prototype.slice.call(
      document.querySelectorAll('tr, li')).filter(visivel).filter(function (el) {
        return normalizar(textoDe(el)).indexOf(termoNorm) >= 0;
      });
    if (linhas.length > 1) {
      definirPendente({ tipo: 'escolha', opcoes: linhas.slice(0, 5).map(function (el) {
        return { rotulo: textoDe(el).replace(/\s+/g, ' ').slice(0, 60), el: el,
                 soDestacar: true, rotuloFalado: rotuloFaladoDoElemento(el) };
      }) });
      erro('Várias correspondências',
        'Achei ' + linhas.length + ' resultados para "' + termo + '". Diga ' +
        'ou digite o número (ou "cancelar"):\n' + pendente.opcoes.map(function (o, i) {
          return (i + 1) + ') ' + o.rotulo;
        }).join('\n'),
        'Achei ' + linhas.length + ' resultados para ' + termo + '. ' +
        'Diga o número da opção, ou cancelar. ' +
        pendente.opcoes.map(function (o, i) {
          return 'Opção ' + (i + 1) + '. ' + o.rotuloFalado;
        }).join(' '));
      return;
    }
    if (linhas.length === 1) {
      linhas[0].scrollIntoView({ behavior: 'smooth', block: 'center' });
      linhas[0].style.outline = '3px solid #c7a66a';
      setTimeout((function (el) { return function () { el.style.outline = ''; }; })(linhas[0]), 4000);
      dizer('Encontrei "' + termo + '" nesta tela.', true,
        'Encontrei ' + termo + ' nesta tela. ' +
        rotuloFaladoDoElemento(linhas[0]));
      return;
    }
    erro('Não encontrei',
      'Não encontrei "' + termo + '" nesta tela — a empresa ou cliente pode ' +
      'não existir aqui, ou estar em outra seção. Tente "abrir carteira de ' +
      'empresas" e buscar de novo. Nada foi alterado.');
  }

  function ler(alvo) {
    var chaves = { resumo: ['resumo'], diagnostico: ['diagnostico', 'score'],
      relatorio: ['relatorio', 'resumo'], pontuacao: ['score', 'pontuacao'],
      pagina: [], tela: [], resultado: ['resultado', 'resumo'] }[alvo] || [];
    var blocos = Array.prototype.slice.call(
      document.querySelectorAll('section, .card, .box, article, main, body')).filter(visivel);
    var escolhido = null;
    for (var i = 0; i < blocos.length && !escolhido; i++) {
      var t = (blocos[i].innerText || blocos[i].textContent || '').trim();
      if (t.length < 40) continue;
      var tn = normalizar(t.slice(0, 400));
      if (!chaves.length || chaves.some(function (k) { return tn.indexOf(k) >= 0; }))
        escolhido = t;
    }
    if (!escolhido) {
      erro('Nada para ler',
        alvo === 'pontuacao'
          ? 'Não achei a pontuação visível nesta tela. Abra o diagnóstico ' +
            'da empresa e peça "ver pontuação" de novo. Nada foi alterado.'
          : 'Não achei um resumo visível nesta tela para ler. Abra a seção do ' +
            'diagnóstico e peça "ler o diagnóstico" de novo.');
      return;
    }
    /* Tela: formato visual. Voz: de quê é e qual é cada valor, pausado. */
    var textoTela = escolhido.replace(/\s+/g, ' ').slice(0, 300);
    var textoFalado = alvo === 'pontuacao'
      ? (extrairPontuacao(escolhido) || leituraParaFala(escolhido))
      : leituraParaFala(escolhido);
    dizer('Lendo em voz alta (diga ou digite "parar" para interromper):\n' +
      textoTela + '…', true, textoFalado.slice(0, 4000));
  }

  function naoEntendi(texto) {
    erro('Não entendi',
      'Não entendi "' + texto + '". Nada foi executado. Exemplos que ' +
      'funcionam:\n• ' + EXEMPLOS.join('\n• '));
  }

  function resolverPendente(texto) {
    var p = pendente;
    if (ehNegacao(texto) || normalizar(texto) === 'parar') {
      definirPendente(null);
      statusEl.textContent = 'Cancelado';
      dizer(p.tipo === 'confirmacao'
        ? 'Confirmação negada: ação cancelada. Nada foi gravado nem executado.'
        : 'Escolha cancelada. Nada foi executado.', true);
      return true;
    }
    if (p.tipo === 'confirmacao') {
      if (!ehConfirmacao(texto)) {
        erro('Aguardando confirmação',
          'Estou aguardando: diga "confirmar" para eu localizar a ação na ' +
          'tela, ou "cancelar" para desistir. Nenhum outro comando executa ' +
          'enquanto isso, e nada foi gravado.');
        return true;
      }
      definirPendente(null);
      /* Confirmado: localiza e destaca o botão; o clique final é manual. */
      var alvoNorm = normalizar(p.texto);
      var botoes = Array.prototype.slice.call(document.querySelectorAll('button, a'))
        .filter(visivel).filter(function (el) {
          var t = normalizar(textoDe(el));
          return t && alvoNorm.indexOf(t.split(' ')[0]) >= 0;
        });
      if (botoes.length) {
        botoes[0].scrollIntoView({ behavior: 'smooth', block: 'center' });
        botoes[0].style.outline = '3px solid #c7a66a';
        setTimeout((function (el) { return function () { el.style.outline = ''; }; })(botoes[0]), 6000);
      }
      statusEl.textContent = 'Confirmado — falta o clique';
      dizer('Confirmado. Localizei a ação na tela e destaquei o botão: o ' +
        'clique final é seu, para nada gravar sem você ver. Se desistir, ' +
        'é só não clicar — nada foi gravado ainda.', true);
      return true;
    }
    /* escolha entre várias correspondências */
    var idx = escolherOpcao(texto, p.opcoes.map(function (o) { return o.rotulo; }));
    if (idx < 0) {
      erro('Não entendi a escolha',
        'Não entendi a escolha. Diga o número de 1 a ' + p.opcoes.length +
        ', o nome da opção, ou "cancelar". Nada foi executado.');
      return true;
    }
    var op = p.opcoes[idx];
    definirPendente(null);
    falar('Confirmado, opção ' + (idx + 1) + '.');
    enfileirarProximaFala = true;
    op.el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    if (op.soDestacar) {
      op.el.style.outline = '3px solid #c7a66a';
      setTimeout((function (el) { return function () { el.style.outline = ''; }; })(op.el), 4000);
      dizer('Mostrando: ' + op.rotulo, true,
        'Mostrando a opção ' + (idx + 1) + '. ' + (op.rotuloFalado || op.rotulo));
    } else {
      op.el.click();
      dizer('Abrindo: ' + op.rotulo, true,
        'Abrindo a opção ' + (idx + 1) + ': ' + (op.rotuloFalado || op.rotulo));
    }
    return true;
  }

  function executar(texto) {
    painel.classList.add('aberto');
    if (pendente) { resolverPendente(texto); return; }
    var cmd = interpretar(texto);
    var confirmacao = confirmacaoDoComando(cmd);
    if (confirmacao) {
      falar(confirmacao);
      enfileirarProximaFala = true;
    }
    switch (cmd.tipo) {
      case 'vazio':
        erro('Comando vazio',
          'Não recebi nenhum comando (vazio ou silêncio). Diga ou digite, ' +
          'por exemplo: "abrir visão geral". Nada foi executado.');
        break;
      case 'ajuda':
        dizer('Comandos por voz (navegação e consulta):\n• ' + EXEMPLOS.join('\n• ') +
          '\n\nTambém aceita o nome da seção sozinho, por exemplo "visão geral".', true);
        break;
      case 'parar':
        pararTudo(); definirPendente(null);
        statusEl.textContent = 'Parado';
        dizer('Leitura e escuta paradas. Nada foi executado.', true);
        break;
      case 'voltar':
        dizer('Voltando…');
        setTimeout(function () { window.history.back(); }, 1400);
        break;
      case 'rolar':
        window.scrollBy({ top: cmd.direcao === 'baixo' ? window.innerHeight * 0.8 : -window.innerHeight * 0.8, behavior: 'smooth' });
        dizer(cmd.direcao === 'baixo' ? 'Descendo a página.' : 'Subindo a página.');
        break;
      case 'ler': ler(cmd.alvo); break;
      case 'buscar': buscar(cmd.termo); break;
      case 'abrir': abrir(cmd.alvo); break;
      case 'escrita_bloqueada':
        /* Ação que grava: pede confirmação explícita; mesmo confirmando,
         * a voz só localiza o botão — o clique final é manual. */
        definirPendente({ tipo: 'confirmacao', texto: cmd.texto });
        statusEl.textContent = 'Confirmação necessária';
        dizer('"' + cmd.texto + '" grava dados e nunca é executado direto ' +
          'por voz. Diga "confirmar" para eu localizar o botão na tela ' +
          '(o clique final é seu) ou "cancelar" para desistir. ' +
          'Nada foi gravado.', true);
        break;
      default: naoEntendi(cmd.texto);
    }
  }

  function pararEscuta() {
    ouvindo = false;
    btn.classList.remove('ouvindo');
    btn.textContent = '\uD83C\uDFA4';
    statusEl.textContent = 'Comando por voz';
  }

  function ouvir() {
    painel.classList.add('aberto');
    if (!Reconhecimento) {
      erro('Voz não suportada neste navegador',
        'Este navegador não reconhece fala (comum no Firefox e em alguns ' +
        'celulares). Sem problema: digite o comando no campo abaixo e toque ' +
        'em Executar — funciona igual. Exemplos:\n• ' + EXEMPLOS.join('\n• '));
      textoEl.focus();
      return;
    }
    if (navigator.onLine === false) {
      erro('Sem rede',
        'Você está sem rede: o reconhecimento de fala do navegador pode ' +
        'não funcionar. Digite o comando abaixo — voltar, rolar e ler a ' +
        'tela funcionam sem rede. Nada foi executado.');
      textoEl.focus();
      return;
    }
    if (ouvindo) { pararTudo(); pararEscuta(); return; }
    reconhecimento = new Reconhecimento();
    reconhecimento.lang = 'pt-BR';
    reconhecimento.interimResults = false;
    reconhecimento.maxAlternatives = 1;
    reconhecimento.onstart = function () {
      ouvindo = true;
      btn.classList.add('ouvindo');
      btn.textContent = '\u23F9';
      statusEl.textContent = 'Ouvindo… fale agora';
      dizer('Ouvindo… diga por exemplo "abrir visão geral" ou "ler o resumo". ' +
        'Toque no botão de novo para parar.');
    };
    reconhecimento.onresult = function (ev) {
      var alt = ev.results[0][0];
      var fala = alt.transcript;
      pararEscuta();
      if (!falaConfiavel(alt.confidence) || !normalizar(fala)) {
        erro('Não entendi a fala',
          'Ouvi um som, mas não deu para entender (ruído ou fala baixa). ' +
          'Nada foi executado. Toque no microfone e repita perto do ' +
          'aparelho, ou digite o comando abaixo.');
        textoEl.focus();
        return;
      }
      statusEl.textContent = 'Você disse: ' + fala;
      executar(fala);
    };
    reconhecimento.onerror = function (ev) {
      pararEscuta();
      var r = retornoErroReconhecimento(ev.error);
      erro(r.titulo, r.msg);
      textoEl.focus();
    };
    reconhecimento.onend = function () { if (ouvindo) pararEscuta(); };
    try { reconhecimento.start(); }
    catch (e) { pararEscuta(); dizer('Não consegui ligar o microfone. Digite o comando abaixo.'); }
  }

  btn.addEventListener('click', ouvir);
  painel.querySelector('#edras-voz-sim').addEventListener('click', function () { executar('confirmar'); });
  painel.querySelector('#edras-voz-nao').addEventListener('click', function () { executar('cancelar'); });
  window.addEventListener('offline', function () {
    if (painel.classList.contains('aberto'))
      erro('Sem rede', 'A rede caiu. A escuta pode falhar; digite o comando ' +
        'abaixo — voltar, rolar e ler a tela funcionam sem rede.');
  });
  painel.querySelector('#edras-voz-executar').addEventListener('click', function () {
    executar(textoEl.value);
  });
  textoEl.addEventListener('keydown', function (ev) {
    if (ev.key === 'Enter') executar(textoEl.value);
  });

  window.EDRASVoz = { interpretar: interpretar, executar: executar, exemplos: EXEMPLOS };
})();
