// IFRI MentorLink — Main JS

// Thème clair/sombre : bouton ☀/🌙, choix mémorisé (localStorage)
(function () {
  function syncButtons() {
    const dark = document.documentElement.dataset.theme === 'dark';
    document.querySelectorAll('[data-theme-toggle]').forEach((btn) => {
      btn.textContent = dark ? '☀️' : '🌙';
      btn.setAttribute('aria-label', dark ? 'Passer en thème clair' : 'Passer en thème sombre');
    });
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', dark ? '#0B1120' : '#34136D');
  }
  document.addEventListener('click', (event) => {
    const btn = event.target.closest('[data-theme-toggle]');
    if (!btn) return;
    const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem('mentorlink-theme', next); } catch (e) {}
    syncButtons();
  });
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', syncButtons);
  } else {
    syncButtons();
  }
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener?.('change', (event) => {
    try {
      if (!localStorage.getItem('mentorlink-theme')) {
        document.documentElement.dataset.theme = event.matches ? 'dark' : 'light';
        syncButtons();
      }
    } catch (e) {}
  });
})();

// Mobile sidebar toggle
const sidebar = document.getElementById('sidebar');
if (sidebar) {
  // Auto-close on small screens when link clicked
  document.querySelectorAll('.nav-item').forEach(item => {
    item.addEventListener('click', () => {
      if (window.innerWidth < 768) sidebar.classList.remove('open');
    });
  });
}

// Mobile sidebar toggle button (injected in base.html for authenticated pages)
(function () {
  const btn = document.getElementById('mobileMenuBtn');
  const sidebar = document.getElementById('sidebar');
  if (!btn || !sidebar) return;
  function sync() {
    const mobile = window.innerWidth <= 760;
    btn.style.display = mobile ? 'inline-flex' : 'none';
    if (!mobile) {
      sidebar.classList.remove('open');
      btn.setAttribute('aria-expanded', 'false');
      btn.setAttribute('aria-label', 'Ouvrir le menu');
    }
  }
  btn.addEventListener('click', () => {
    const open = sidebar.classList.toggle('open');
    btn.setAttribute('aria-expanded', String(open));
    btn.setAttribute('aria-label', open ? 'Fermer le menu' : 'Ouvrir le menu');
  });
  window.addEventListener('resize', sync);
  sync();
})();


// Aperçu instantané de la photo de profil avant envoi du formulaire
(function () {
  const input = document.getElementById('photo_profil');
  const preview = document.getElementById('profilePhotoPreview');
  const name = document.getElementById('profilePhotoName');
  if (!input || !preview || !name) return;
  let objectUrl = null;
  input.addEventListener('change', function () {
    const file = input.files && input.files[0];
    if (!file) {
      name.textContent = 'Aucun nouveau fichier sélectionné';
      return;
    }
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = URL.createObjectURL(file);
    preview.removeAttribute('data-default-logo');
    preview.src = objectUrl;
    name.textContent = file.name;
  });
})();

// --- Gestion de la musique de fond continue ---
(function () {
  const audio = document.getElementById('bg-audio');
  const btn = document.getElementById('musicToggleBtn');
  if (!audio || !btn) return;

  const savedTime = localStorage.getItem('mentorlink-audio-time');
  if (savedTime) {
    audio.currentTime = parseFloat(savedTime);
  }

  const isPlaying = localStorage.getItem('mentorlink-audio-playing') === 'true';

  function updateButtonState(playing) {
    btn.textContent = playing ? '🎵' : '🔇';
    btn.setAttribute('aria-label', playing ? 'Couper la musique' : 'Activer la musique');
  }

  if (isPlaying) {
    audio.play().then(() => {
      updateButtonState(true);
    }).catch(err => {
      console.log("Autoplay bloqué par le navigateur :", err);
      updateButtonState(false);
    });
  } else {
    updateButtonState(false);
  }

  setInterval(() => {
    if (!audio.paused) {
      localStorage.setItem('mentorlink-audio-time', audio.currentTime);
    }
  }, 1000);

  btn.addEventListener('click', () => {
    if (audio.paused) {
      audio.play().then(() => {
        localStorage.setItem('mentorlink-audio-playing', 'true');
        updateButtonState(true);
      }).catch(err => alert("Impossible de lancer la lecture audio : " + err));
    } else {
      audio.pause();
      localStorage.setItem('mentorlink-audio-playing', 'false');
      updateButtonState(false);
    }
  });
})();
