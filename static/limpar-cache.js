// Limpar cache e atualizar — EDRAS 360°
// Apaga só Cache Storage/service worker deste site. Não toca em
// localStorage/sessionStorage/cookies: sessão e dados do servidor
// ficam intactos (não desloga).
(function () {
  'use strict';
  var limpando = false;

  function mostrarEstado(texto) {
    document.querySelectorAll('[data-cache-status]').forEach(function (el) {
      el.textContent = texto;
      el.style.display = texto ? 'inline' : 'none';
    });
  }

  window.limparCacheEAtualizar = async function (botao) {
    if (limpando) return;
    limpando = true;
    if (botao) {
      botao.disabled = true;
      botao.textContent = 'Limpando cache…';
    }
    mostrarEstado('Limpando cache… sua sessão não será apagada.');
    try {
      if ('caches' in window) {
        var chaves = await caches.keys();
        await Promise.all(chaves
          .filter(function (chave) { return chave.indexOf('edras360') === 0; })
          .map(function (chave) { return caches.delete(chave); }));
      }
      if ('serviceWorker' in navigator) {
        var registros = await navigator.serviceWorker.getRegistrations();
        await Promise.all(registros.map(function (registro) {
          return registro.unregister();
        }));
      }
      mostrarEstado('Cache limpo. Atualizando sem cache…');
    } catch (e) {
      mostrarEstado('Não deu para limpar todo o cache; atualizando mesmo assim…');
    }
    var url = new URL(window.location.href);
    url.searchParams.set('_cache_limpo', String(Date.now()));
    window.location.replace(url.toString());
  };
})();
