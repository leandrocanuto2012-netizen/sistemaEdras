/* Botão de voltar do EDRAS 360 — só nas telas do sistema.
   Injetado pelo app.py nas respostas HTML fora do site público
   (entrar, painel/admin, portal e internas), sem tocar em cada HTML.
   Fica acima do seletor de idiomas (mesmo canto inferior esquerdo)
   para os dois aparecerem sem um cobrir o outro.
   Comportamento: volta no histórico do navegador; sem histórico
   (link direto), vai para a página inicial do EDRAS. */
(function () {
  'use strict';
  if (window.__edrasVoltar) return;
  window.__edrasVoltar = true;

  function rotulo() {
    var idioma = '';
    try {
      idioma = (localStorage.getItem('edras_idioma') ||
                document.documentElement.lang || 'pt').toLowerCase();
    } catch (e) { idioma = 'pt'; }
    if (idioma.indexOf('en') === 0) return 'Back';
    if (idioma.indexOf('es') === 0) return 'Volver';
    return 'Voltar';
  }

  function montar() {
    if (!document.body || document.getElementById('edras-btn-voltar')) return;
    var btn = document.createElement('button');
    btn.id = 'edras-btn-voltar';
    btn.type = 'button';
    btn.setAttribute('aria-label', rotulo());
    btn.textContent = '← ' + rotulo();
    btn.style.cssText = [
      'position:fixed',
      'left:max(14px, env(safe-area-inset-left))',
      'bottom:max(68px, calc(env(safe-area-inset-bottom) + 54px))',
      'z-index:2147483000',
      'padding:10px 18px',
      'border-radius:999px',
      'border:1px solid rgba(212,167,44,.65)',
      'background:#092d73',
      'color:#fff',
      'font:600 15px/1.2 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif',
      'box-shadow:0 4px 16px rgba(0,0,0,.28)',
      'cursor:pointer',
      '-webkit-tap-highlight-color:transparent'
    ].join(';');
    btn.addEventListener('click', function () {
      if (window.history.length > 1) {
        window.history.back();
      } else if (window.location.pathname !== '/') {
        window.location.href = '/';
      } else {
        window.scrollTo({ top: 0, behavior: 'smooth' });
      }
    });
    document.body.appendChild(btn);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', montar);
  } else {
    montar();
  }
})();
