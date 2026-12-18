// IFRI MentorLink — Main JS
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
