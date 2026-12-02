/* Registers the service worker and drives the header "Install app" button. */
(function () {
  var script = document.currentScript;
  var swUrl = (script && script.dataset.swUrl) || '/sw.js';

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register(swUrl, { scope: '/' }).catch(function (err) {
        console.warn('Service worker registration failed:', err);
      });
    });
  }

  var deferredPrompt = null;

  function installButton() {
    return document.getElementById('install-app');
  }

  window.addEventListener('beforeinstallprompt', function (event) {
    event.preventDefault();
    deferredPrompt = event;
    var btn = installButton();
    if (btn) btn.hidden = false;
  });

  document.addEventListener('click', function (event) {
    var btn = event.target.closest && event.target.closest('#install-app');
    if (!btn || !deferredPrompt) return;
    btn.hidden = true;
    deferredPrompt.prompt();
    deferredPrompt.userChoice.finally(function () {
      deferredPrompt = null;
    });
  });

  window.addEventListener('appinstalled', function () {
    deferredPrompt = null;
    var btn = installButton();
    if (btn) btn.hidden = true;
  });
})();
