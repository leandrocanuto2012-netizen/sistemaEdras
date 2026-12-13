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
    var m = c.match(/^(ler|leia|le|falar|fale|ouvir)\s+(o\s+|a\s+)?(resumo|diagnostico|pagina|tela|relatorio|score|resultado).*$/);
    if (m) return { tipo: 'ler', alvo: m[3] };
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

  /* ---------- navegador ---------- */
  if (typeof document === 'undefined') {
    if (typeof module !== 'undefined' && module.exports)
      module.exports = { interpretar: interpretar, normalizar: normalizar,
        EXEMPLOS: EXEMPLOS, ehConfirmacao: ehConfirmacao, ehNegacao: ehNegacao,
        escolherOpcao: escolherOpcao,
        retornoErroReconhecimento: retornoErroReconhecimento,
        falaConfiavel: falaConfiavel };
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

  function dizer(msg, falarTambem) {
    msgEl.textContent = msg;
    if (falarTambem) falar(msg);
  }
  /* Erro: sempre na tela E falado, sem executar nada. */
  function erro(titulo, msg) {
    statusEl.textContent = titulo;
    dizer(msg, true);
  }
  function falar(texto) {
    try {
      if (!window.speechSynthesis) return;
      window.speechSynthesis.cancel();
      var u = new SpeechSynthesisUtterance(String(texto).slice(0, 1500));
      u.lang = 'pt-BR';
      var vozes = window.speechSynthesis.getVoices() || [];
      for (var i = 0; i < vozes.length; i++)
        if (/pt[-_]BR/i.test(vozes[i].lang)) { u.voice = vozes[i]; break; }
      window.speechSynthesis.speak(u);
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
        return { rotulo: textoDe(o.el).slice(0, 60), el: o.el };
      }) });
      erro('Várias correspondências',
        'Achei mais de uma opção para "' + alvo + '". Diga ou digite o ' +
        'número (ou "cancelar"):\n' + pendente.opcoes.map(function (o, i) {
          return (i + 1) + ') ' + o.rotulo;
        }).join('\n'));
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
        window.location.href = ROTAS[j].url;
        return;
      }
    }
    naoEntendi('abrir ' + alvo);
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
        return { rotulo: textoDe(el).replace(/\s+/g, ' ').slice(0, 60), el: el, soDestacar: true };
      }) });
      erro('Várias correspondências',
        'Achei ' + linhas.length + ' resultados para "' + termo + '". Diga ' +
        'ou digite o número (ou "cancelar"):\n' + pendente.opcoes.map(function (o, i) {
          return (i + 1) + ') ' + o.rotulo;
        }).join('\n'));
      return;
    }
    if (linhas.length === 1) {
      linhas[0].scrollIntoView({ behavior: 'smooth', block: 'center' });
      linhas[0].style.outline = '3px solid #c7a66a';
      setTimeout((function (el) { return function () { el.style.outline = ''; }; })(linhas[0]), 4000);
      dizer('Encontrei "' + termo + '" nesta tela.', true);
      return;
    }
    erro('Não encontrei',
      'Não encontrei "' + termo + '" nesta tela — a empresa ou cliente pode ' +
      'não existir aqui, ou estar em outra seção. Tente "abrir carteira de ' +
      'empresas" e buscar de novo. Nada foi alterado.');
  }

  function ler(alvo) {
    var chaves = { resumo: ['resumo'], diagnostico: ['diagnostico', 'score'],
      relatorio: ['relatorio', 'resumo'], score: ['score'],
      pagina: [], tela: [], resultado: ['resultado', 'resumo'] }[alvo] || [];
    var blocos = Array.prototype.slice.call(
      document.querySelectorAll('section, .card, .box, article, main, body')).filter(visivel);
    var escolhido = null;
    for (var i = 0; i < blocos.length && !escolhido; i++) {
      var t = textoDe(blocos[i]);
      if (t.length < 40) continue;
      var tn = normalizar(t.slice(0, 400));
      if (!chaves.length || chaves.some(function (k) { return tn.indexOf(k) >= 0; }))
        escolhido = t;
    }
    if (!escolhido) {
      erro('Nada para ler',
        'Não achei um resumo visível nesta tela para ler. Abra a seção do ' +
        'diagnóstico e peça "ler o diagnóstico" de novo.');
      return;
    }
    var texto = escolhido.replace(/\s+/g, ' ').slice(0, 1200);
    dizer('Lendo em voz alta (diga ou digite "parar" para interromper):\n' + texto.slice(0, 300) + '…');
    falar(texto);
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
    op.el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    if (op.soDestacar) {
      op.el.style.outline = '3px solid #c7a66a';
      setTimeout((function (el) { return function () { el.style.outline = ''; }; })(op.el), 4000);
      dizer('Mostrando: ' + op.rotulo, true);
    } else {
      op.el.click();
      dizer('Abrindo: ' + op.rotulo, true);
    }
    return true;
  }

  function executar(texto) {
    painel.classList.add('aberto');
    if (pendente) { resolverPendente(texto); return; }
    var cmd = interpretar(texto);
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
      case 'voltar': dizer('Voltando…'); window.history.back(); break;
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
