/* Musique de fond IFRI MentorLink — joue dans toute l'application.
   - Un seul lecteur créé par page, position sauvegardée (localStorage)
     pour reprendre à la même seconde d'une page à l'autre.
   - Boutons [data-music-toggle] (🎵/🔇) comme le thème clair/sombre,
     choix mémorisé : 'mentorlink-music' = 'on' | 'off' (défaut : on).
   - Les navigateurs bloquent l'autoplay sonore avant la 1re interaction :
     tentative au chargement, puis démarrage au 1er clic/touche si activé. */
(function () {
  var scriptEl = document.getElementById('music-player-script');
  var SRC = (scriptEl && scriptEl.dataset.src) || '/static/audio/background-music.mp3';
  var PREF = 'mentorlink-music';
  var POS = 'mentorlink-music-pos';

  var audio = document.getElementById('bg-music');
  if (!audio) {
    audio = document.createElement('audio');
    audio.id = 'bg-music';
    audio.loop = true;
    audio.preload = 'auto';
    audio.src = SRC;
    document.body.appendChild(audio);
  }
  audio.volume = 0.35;

  function enabled() {
    try { return localStorage.getItem(PREF) !== 'off'; } catch (e) { return true; }
  }
  function savePref(v) {
    try { localStorage.setItem(PREF, v); } catch (e) {}
  }
  function savePos() {
    try {
      if (isFinite(audio.currentTime)) localStorage.setItem(POS, String(audio.currentTime));
    } catch (e) {}
  }

  var buttons = document.querySelectorAll('[data-music-toggle]');
  function updateBtns() {
    var playing = !audio.paused;
    buttons.forEach(function (b) {
      b.textContent = playing ? '🎵' : '🔇';
      b.setAttribute('aria-label', playing ? 'Couper la musique' : 'Activer la musique');
      b.setAttribute('aria-pressed', playing ? 'true' : 'false');
    });
  }
  audio.addEventListener('play', updateBtns);
  audio.addEventListener('pause', updateBtns);

  // Reprendre à la position sauvegardée sur la page précédente
  audio.addEventListener('loadedmetadata', function () {
    try {
      var p = parseFloat(localStorage.getItem(POS) || '');
      if (isFinite(p) && p > 0 && isFinite(audio.duration) && p < audio.duration - 2) {
        audio.currentTime = p;
      }
    } catch (e) {}
  }, { once: true });

  // Sauvegarde périodique + à la sortie de page
  var lastSave = 0;
  audio.addEventListener('timeupdate', function () {
    var n = Date.now();
    if (n - lastSave > 3000) { lastSave = n; savePos(); }
  });
  window.addEventListener('pagehide', savePos);
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'hidden') savePos();
  });

  function tryPlay() {
    if (!enabled()) return;
    var p = audio.play();
    if (p && p.catch) p.catch(function () { /* bloqué : le 1er clic relancera */ });
  }

  // 1) Tentative dès l'ouverture (si le navigateur l'autorise)
  tryPlay();

  // 2) Sinon, démarrage au premier clic / touche (si pas coupée volontairement)
  function startOnFirstInteraction() {
    if (enabled() && audio.paused) tryPlay();
    window.removeEventListener('pointerdown', startOnFirstInteraction);
    window.removeEventListener('keydown', startOnFirstInteraction);
  }
  window.addEventListener('pointerdown', startOnFirstInteraction);
  window.addEventListener('keydown', startOnFirstInteraction);

  // 3) Boutons 🎵/🔇 : marche/arrêt mémorisé
  buttons.forEach(function (btn) {
    btn.addEventListener('click', function () {
      if (audio.paused) {
        savePref('on');
        var p = audio.play();
        if (p && p.catch) p.catch(function () {});
      } else {
        audio.pause();
        savePos();
        savePref('off');
      }
    });
  });

  updateBtns();
})();
