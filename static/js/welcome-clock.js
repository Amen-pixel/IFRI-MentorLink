/* Horloge du Bénin + message d'accueil (à côté du « Bonjour » sur l'accueil).
   - Heure en direct (Africa/Porto-Novo, UTC+1), mise à jour chaque seconde.
   - Message : choisi au hasard à chaque ouverture de l'accueil, toujours
     différent de celui de l'ouverture précédente. Aucun bouton : pas de
     changement manuel, tout est automatique. */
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
  var KEY = 'mentorlink-welcome-last';

  function nouveauMessage() {
    var dernier = null;
    try {
      var stocke = localStorage.getItem(KEY);
      if (stocke !== null) dernier = parseInt(stocke, 10);
    } catch (e) {}
    var idx = Math.floor(Math.random() * MESSAGES.length);
    if (dernier !== null && isFinite(dernier) && MESSAGES.length > 1) {
      while (idx === dernier) idx = Math.floor(Math.random() * MESSAGES.length);
    }
    try { localStorage.setItem(KEY, String(idx)); } catch (e) {}
    return MESSAGES[idx];
  }

  // Nouveau message à chaque ouverture de la page qui l'affiche (accueil).
  // Sur les autres pages (aucun élément), rien n'est consommé.
  var cibles = document.querySelectorAll('[data-welcome-msg]');
  if (cibles.length) {
    var texte = '— ' + nouveauMessage();
    cibles.forEach(function (el) { el.textContent = texte; });
  }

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
    var texteHeure = fmtHeure.format(new Date());
    horloges.forEach(function (el) {
      el.textContent = texteHeure;
      var d = el.parentElement && el.parentElement.querySelector('[data-benin-date]');
      if (d) d.textContent = fmtDate.format(new Date());
    });
  }
  tick();
  setInterval(tick, 1000);
})();
