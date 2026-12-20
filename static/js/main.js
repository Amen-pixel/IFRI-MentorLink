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



// --- Gestion de la musique de fond par Iframe invisible (Zéro coupure 100% linéaire) ---
(function () {
    let iframe = document.getElementById('persistent-audio-frame');
    if (!iframe) {
        iframe = document.createElement('iframe');
        iframe.id = 'persistent-audio-frame';
        iframe.src = '/audio-player';
        iframe.style.display = 'none';
        document.body.appendChild(iframe);
    }

    let isPlaying = sessionStorage.getItem('mentorlink-audio-playing') === 'true';

    function updateAllButtons(playing) {
        document.querySelectorAll('#musicToggleBtn').forEach(btn => {
            btn.textContent = playing ? '🎵' : '🔇';
            btn.setAttribute('aria-label', playing ? 'Couper la musique' : 'Activer la musique');
            btn.title = playing ? 'Couper la musique' : 'Activer la musique';
        });
    }

    // Écouter les messages de l'iframe audio
    window.addEventListener('message', (event) => {
        if (event.data && event.data.type === 'audio-status') {
            if (event.data.currentTime !== undefined) {
                sessionStorage.setItem('mentorlink-audio-time', event.data.currentTime);
            }
            if (event.data.playing !== undefined) {
                updateAllButtons(event.data.playing);
            }
        }
    });

    // Restaurer l'état au chargement de la page
    if (isPlaying && iframe.contentWindow) {
        iframe.contentWindow.postMessage({ action: 'play' }, '*');
        updateAllButtons(true);
    } else {
        updateAllButtons(false);
    }

    // Gérer les clics sur les boutons mute/unmute
    document.addEventListener('click', (e) => {
        const btn = e.target.closest('#musicToggleBtn');
        if (!btn) return;

        isPlaying = !isPlaying;
        sessionStorage.setItem('mentorlink-audio-playing', isPlaying ? 'true' : 'false');
        updateAllButtons(isPlaying);

        if (iframe && iframe.contentWindow) {
            iframe.contentWindow.postMessage({ action: isPlaying ? 'play' : 'pause' }, '*');
        }
    });
})();
