/* Horloge du Bénin + message d'accueil rotatif (pages connectées).
   - Heure en direct (Africa/Porto-Novo, UTC+1), mise à jour chaque seconde.
   - Message du jour : choisi par la date (même message toute la journée,
     nouveau le lendemain à chaque ouverture). Le bouton ↻ force le suivant
     pour la session en cours. */
(function () {
  var MESSAGES = [
    "Que veux-tu découvrir aujourd'hui ?",
    "Un nouveau mentor t'attend peut-être aujourd'hui.",
    "Chaque séance est une chance de progresser.",
    "Trouve le bon mentor, au bon moment.",
    "Une question ? Un mentor peut t'aider.",
    "Ta prochaine compétence commence ici.",
    "Partage ce que tu maîtrises, apprends ce que tu cherches.",
    "Les anciennes épreuves n'attendent que toi dans la banque UE.",
    "Un petit pas aujourd'hui, un grand progrès demain.",
    "Pose la première question, le matching fait le reste."
  ];
  var KEY = 'mentorlink-welcome-idx';

  function jourBenin() {
    try {
      var s = new Intl.DateTimeFormat('en-CA', { timeZone: 'Africa/Porto-Novo', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
      var parts = s.split('-').map(Number);
      return Math.floor(Date.UTC(parts[0], parts[1] - 1, parts[2]) / 86400000);
    } catch (e) {
      return Math.floor(Date.now() / 86400000);
    }
  }

  function messageDuJour() {
    var idx = null;
    try {
      var stored = sessionStorage.getItem(KEY);
      if (stored !== null) idx = parseInt(stored, 10);
    } catch (e) {}
    if (idx === null || !isFinite(idx)) idx = ((jourBenin() % MESSAGES.length) + MESSAGES.length) % MESSAGES.length;
    return { idx: idx, texte: MESSAGES[idx] };
  }

  function appliquerMessage(texte) {
    document.querySelectorAll('[data-welcome-msg]').forEach(function (el) {
      el.textContent = texte;
    });
  }

  var actuel = messageDuJour();
  appliquerMessage(actuel.texte);

  document.querySelectorAll('[data-welcome-next]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      actuel.idx = (actuel.idx + 1) % MESSAGES.length;
      try { sessionStorage.setItem(KEY, String(actuel.idx)); } catch (e) {}
      appliquerMessage(MESSAGES[actuel.idx]);
    });
  });

  // Horloge du Bénin en direct
  var horloges = document.querySelectorAll('[data-benin-clock]');
  if (!horloges.length) return;
  var fmtHeure = new Intl.DateTimeFormat('fr-FR', {
    timeZone: 'Africa/Porto-Novo', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false
  });
  var fmtDate = new Intl.DateTimeFormat('fr-FR', {
    timeZone: 'Africa/Porto-Novo', weekday: 'long', day: 'numeric', month: 'long'
  });
  function tick() {
    var texte = fmtHeure.format(new Date());
    horloges.forEach(function (el) {
      el.textContent = texte;
      var d = el.parentElement && el.parentElement.querySelector('[data-benin-date]');
      if (d) d.textContent = fmtDate.format(new Date());
    });
  }
  tick();
  setInterval(tick, 1000);
})();
