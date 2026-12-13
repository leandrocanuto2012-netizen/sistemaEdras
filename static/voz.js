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

  /* ---------- navegador ---------- */
  if (typeof document === 'undefined') {
    if (typeof module !== 'undefined' && module.exports)
      module.exports = { interpretar: interpretar, normalizar: normalizar, EXEMPLOS: EXEMPLOS };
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

  function dizer(msg, falarTambem) {
    msgEl.textContent = msg;
    if (falarTambem) falar(msg);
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
    var melhor = null, melhorNota = 0;
    candidatos.forEach(function (el) {
      var t = normalizar(textoDe(el));
      if (!t || ehEscrita(t)) return;
      var nota = t === alvoNorm ? 3 : (t.indexOf(alvoNorm) >= 0 ? 2 :
        (alvoNorm.indexOf(t) >= 0 && t.length > 3 ? 1 : 0));
      if (nota > melhorNota) { melhorNota = nota; melhor = el; }
    });
    if (melhor) {
      melhor.scrollIntoView({ behavior: 'smooth', block: 'center' });
      melhor.click();
      dizer('Abrindo: ' + textoDe(melhor).slice(0, 80));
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
      document.querySelectorAll('tr, li, .card, .box, section')).filter(visivel);
    for (var i = 0; i < linhas.length; i++) {
      if (normalizar(textoDe(linhas[i])).indexOf(termoNorm) >= 0) {
        linhas[i].scrollIntoView({ behavior: 'smooth', block: 'center' });
        linhas[i].style.outline = '3px solid #c7a66a';
        setTimeout((function (el) { return function () { el.style.outline = ''; }; })(linhas[i]), 4000);
        dizer('Encontrei "' + termo + '" nesta tela.');
        return;
      }
    }
    dizer('Não encontrei "' + termo + '" nesta tela. Tente abrir a seção ' +
      'certa primeiro, por exemplo: "abrir carteira de empresas".');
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
      dizer('Não achei um resumo visível nesta tela para ler. Abra a seção do ' +
        'diagnóstico e peça "ler o diagnóstico" de novo.');
      return;
    }
    var texto = escolhido.replace(/\s+/g, ' ').slice(0, 1200);
    dizer('Lendo em voz alta (diga ou digite "parar" para interromper):\n' + texto.slice(0, 300) + '…');
    falar(texto);
  }

  function naoEntendi(texto) {
    dizer('Não entendi "' + texto + '". Exemplos que funcionam:\n• ' +
      EXEMPLOS.join('\n• '), false);
  }

  function executar(texto) {
    var cmd = interpretar(texto);
    painel.classList.add('aberto');
    switch (cmd.tipo) {
      case 'vazio': dizer('Diga ou digite um comando. Exemplos:\n• ' + EXEMPLOS.join('\n• ')); break;
      case 'ajuda':
        dizer('Comandos por voz (navegação e consulta):\n• ' + EXEMPLOS.join('\n• ') +
          '\n\nTambém aceita o nome da seção sozinho, por exemplo "visão geral".', true);
        break;
      case 'parar': pararTudo(); statusEl.textContent = 'Parado'; dizer('Leitura e escuta paradas.'); break;
      case 'voltar': dizer('Voltando…'); window.history.back(); break;
      case 'rolar':
        window.scrollBy({ top: cmd.direcao === 'baixo' ? window.innerHeight * 0.8 : -window.innerHeight * 0.8, behavior: 'smooth' });
        dizer(cmd.direcao === 'baixo' ? 'Descendo a página.' : 'Subindo a página.');
        break;
      case 'ler': ler(cmd.alvo); break;
      case 'buscar': buscar(cmd.termo); break;
      case 'abrir': abrir(cmd.alvo); break;
      case 'escrita_bloqueada':
        dizer('Por segurança, "' + cmd.texto + '" não é executado por voz. ' +
          'Ações que gravam dados (salvar, excluir, aprovar, pagar, revogar) ' +
          'continuam manuais na tela, com a confirmação normal do sistema.');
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
      statusEl.textContent = 'Voz não suportada neste navegador';
      dizer('Este navegador não reconhece fala (comum no Firefox e em alguns ' +
        'celulares). Sem problema: digite o comando no campo abaixo e toque em ' +
        'Executar. Exemplos:\n• ' + EXEMPLOS.join('\n• '));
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
      var fala = ev.results[0][0].transcript;
      pararEscuta();
      statusEl.textContent = 'Você disse: ' + fala;
      executar(fala);
    };
    reconhecimento.onerror = function (ev) {
      pararEscuta();
      if (ev.error === 'not-allowed' || ev.error === 'service-not-allowed') {
        statusEl.textContent = 'Microfone sem permissão';
        dizer('O navegador não liberou o microfone. Você pode liberar nas ' +
          'permissões do site ou simplesmente digitar o comando abaixo — ' +
          'o sistema funciona igual sem voz.');
      } else if (ev.error === 'no-speech') {
        dizer('Não ouvi nada. Toque no microfone e fale de novo, ou digite o comando.');
      } else {
        dizer('A escuta falhou (' + ev.error + '). Digite o comando abaixo para continuar.');
      }
      textoEl.focus();
    };
    reconhecimento.onend = function () { if (ouvindo) pararEscuta(); };
    try { reconhecimento.start(); }
    catch (e) { pararEscuta(); dizer('Não consegui ligar o microfone. Digite o comando abaixo.'); }
  }

  btn.addEventListener('click', ouvir);
  painel.querySelector('#edras-voz-executar').addEventListener('click', function () {
    executar(textoEl.value);
  });
  textoEl.addEventListener('keydown', function (ev) {
    if (ev.key === 'Enter') executar(textoEl.value);
  });

  window.EDRASVoz = { interpretar: interpretar, executar: executar, exemplos: EXEMPLOS };
})();
