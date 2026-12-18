// IFRI MentorLink — PWA : installation + verrouillage total du zoom.
// Le défilement vertical/horizontal reste naturel ; le zoom utilisateur
// (pincement tactile, molette + Ctrl, raccourcis clavier) est bloqué,
// comme dans une application native installée.
(function () {
  'use strict';

  // --- Enregistrement du service worker (uniquement en contexte sécurisé/production)
  if ('serviceWorker' in navigator && window.isSecureContext) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('/static/sw.js').catch(function () {
        // Échec silencieux : l'application reste utilisable sans mode hors ligne.
      });
    });
  }

  // --- Verrouillage du zoom ---
  function prevent(event) { event.preventDefault(); }

  // Safari iOS : événements gestuels propriétaires du pincement
  var gestureOpts = { passive: false };
  document.addEventListener('gesturestart', prevent, gestureOpts);
  document.addEventListener('gesturechange', prevent, gestureOpts);
  document.addEventListener('gestureend', prevent, gestureOpts);

  // Pincement tactile générique : deux doigts qui s'écartent/se rapprochent
  document.addEventListener('touchmove', function (event) {
    if (event.touches && event.touches.length > 1) event.preventDefault();
  }, { passive: false });

  // Molette + Ctrl sur ordinateurs tactiles
  document.addEventListener('wheel', function (event) {
    if (event.ctrlKey) event.preventDefault();
  }, { passive: false });

  // Raccourcis de zoom du navigateur
  document.addEventListener('keydown', function (event) {
    if (!event.ctrlKey && !event.metaKey) return;
    var k = (event.key || '').toLowerCase();
    if (k === '+' || k === '=' || k === '-' || k === '0') event.preventDefault();
  });

  // --- Bouton d'installation PWA ---
  var deferredPrompt = null;

  function isStandalone() {
    return window.matchMedia('(display-mode: standalone)').matches ||
      window.navigator.standalone === true;
  }

  function refreshInstallUI() {
    var buttons = document.querySelectorAll('[data-install-btn]');
    var iosHints = document.querySelectorAll('[data-ios-install-hint]');
    var standalone = isStandalone();
    var ua = window.navigator.userAgent || '';
    var isIos = /iphone|ipad|ipod/i.test(ua) && !standalone;

    buttons.forEach(function (btn) {
      btn.hidden = standalone || !deferredPrompt;
    });
    iosHints.forEach(function (hint) {
      hint.hidden = standalone || !isIos || !!deferredPrompt;
    });
  }

  window.addEventListener('beforeinstallprompt', function (event) {
    event.preventDefault();
    deferredPrompt = event;
    refreshInstallUI();
  });

  window.addEventListener('appinstalled', function () {
    deferredPrompt = null;
    refreshInstallUI();
  });

  document.addEventListener('click', function (event) {
    var btn = event.target && event.target.closest ? event.target.closest('[data-install-btn]') : null;
    if (!btn || !deferredPrompt) return;
    deferredPrompt.prompt();
    if (deferredPrompt.userChoice) {
      deferredPrompt.userChoice.then(function () {
        deferredPrompt = null;
        refreshInstallUI();
      });
    }
  });

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', refreshInstallUI);
  } else {
    refreshInstallUI();
  }
})();
