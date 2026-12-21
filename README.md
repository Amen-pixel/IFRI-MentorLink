# 🎓 IFRI MentorLink

**Connecter les étudiants. Partager les connaissances. Réussir ensemble.**

Plateforme de mentorat entre étudiants de l'**Institut de Formation et de Recherche en Informatique (IFRI)** — Université d'Abomey-Calavi : matching intelligent mentor ↔ mentoré, messagerie temps réel façon WhatsApp, séances de tutorat notées, banque d'anciennes épreuves et corrigés, statistiques officielles pour l'administration et attestations PDF vérifiables par QR code.

- 🌐 **Plateforme en ligne** : https://ifri-mentorlink-ytnl.onrender.com *(Render gratuit : le premier chargement peut prendre ~1 minute, le temps du réveil du service)*
- 🎬 **Vidéo de démonstration** : https://app.videas.com/share/NqAVOqrzMgnFESPwokMLBLVTm2y7c9IP-oHXAnOiOBg
- 📱 **Installable** sur téléphone et ordinateur (PWA, bouton « Installer IFRI MentorLink » sur la page d'accueil)

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11-blue?logo=python&logoColor=white" alt="Python 3.11">
  <img src="https://img.shields.io/badge/Flask-3.0-black?logo=flask" alt="Flask">
  <img src="https://img.shields.io/badge/PostgreSQL-Neon-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL / Neon">
  <img src="https://img.shields.io/badge/Socket.IO-Temps%20réel-010101?logo=socketdotio" alt="Socket.IO">
  <img src="https://img.shields.io/badge/PWA-Installable-047857" alt="PWA">
  <img src="https://img.shields.io/badge/Institution-IFRI%20%7C%20UAC-green" alt="IFRI | UAC">
</p>

![Page d'accueil d'IFRI MentorLink](docs/screenshots/accueil.jpg)

---

## 📸 Aperçu de l'application

| Tableau de bord | Matching intelligent |
|:---:|:---:|
| ![Tableau de bord](docs/screenshots/dashboard.jpg) | ![Matching](docs/screenshots/matching.jpg) |

| Offres de mentorat | Messagerie |
|:---:|:---:|
| ![Offres](docs/screenshots/offres.jpg) | ![Liste des conversations](docs/screenshots/messages.jpg) |

| Banque de ressources UE | Séances de tutorat |
|:---:|:---:|
| ![Ressources UE](docs/screenshots/ressources.jpg) | ![Séances](docs/screenshots/seances.jpg) |

| Administration & statistiques | Profil mentor |
|:---:|:---:|
| ![Administration](docs/screenshots/admin.jpg) | ![Profil](docs/screenshots/profil.jpg) |

| Notifications externes | Conversation mobile (mode sombre) |
|:---:|:---:|
| ![Paramètres de notifications](docs/screenshots/notifications.jpg) | ![Conversation sur mobile](docs/screenshots/conversation-mobile.jpg) |

---

## ✨ Fonctionnalités

### 👤 Comptes, profils et rôles
- Inscription avec filière (GL, IA, IM, SE_IoT, SI), niveau (L1→M2), **matricule étudiant unique**, compétences maîtrisées/lacunes et disponibilités.
- **Vérification e-mail** par code à 6 chiffres (hashé en base, valide 30 min) ; interrupteurs `REQUIRE_EMAIL_VERIFICATION` et `INSTITUTIONAL_EMAIL_ONLY` pour exiger la confirmation et/ou les adresses `@ifri.uac.bj` / `@uac.bj`.
- Rôles : **étudiant**, **mentor certifié** (badge 🎓 « Mentor Certifié IFRI »), **modérateur**, **administrateur**. Photo de profil via un sélecteur élégant.
- Mots de passe hachés (bcrypt), limitation des tentatives de connexion/inscription (rate-limiting).

### 🎯 Matching intelligent
Score de compatibilité **0–100** calculé pour chaque mentor candidat (`algo_matching.py`) :

\[
S = 0{,}50\,C + 0{,}30\,F + 0{,}20\,D
\]

- **C** — couverture des lacunes du mentoré par les compétences maîtrisées du mentor ;
- **F** — proximité de filière (matrice GL↔SI = 0,7, IA↔IM = 0,7, filière identique = 1,0…). ;
- **D** — compatibilité des disponibilités (intersection/union des créneaux).

Les mentors sont classés par score décroissant et proposés sur le tableau de bord et la page Matching.

### 📋 Offres et demandes
Publication d'offres de mentorat ou de demandes d'aide par compétence, au format présentiel/en ligne/les deux, avec consultation et suppression depuis le tableau de bord.

### 💬 Messagerie temps réel façon WhatsApp
- Conversation **plein écran** (mobile bord-à-bord, saisie collée en bas ; sur PC, toute la largeur disponible), en-tête fixe avec « Voir le profil », seul le fil défile — aucun saut de page, même clavier ouvert.
- **Documents joints affichés en cartes** : icône colorée selon le type (📕 PDF, 🖼️ image…), nom du fichier, et pastille de téléchargement ; les images s'affichent en vignette cliquable plein écran.
- **Accusés de réception façon WhatsApp** sur tes messages envoyés : ✓ envoyé, ✓✓ reçu (destinataire en ligne), **✓✓ bleus lus** — mis à jour en temps réel dans la conversation ouverte.
- Badge « non lu », aperçus en temps réel dans la liste, sélecteur d'émojis, pièces jointes (PDF, images, Word, ZIP… ≤ 25 Mo). Seuls les deux participants peuvent rejoindre une conversation.

### 📚 Banque de ressources UE (modérée)
Anciennes épreuves, corrigés, fiches et résumés par filière/niveau/semestre/matière, avec recherche. Toute contribution part en **attente de validation** (admin, modérateur ou mentor certifié) avant publication ; l'auteur est notifié. Bouton ⬇ Télécharger sur chaque ressource publiée.

### 📅 Séances de tutorat
Planification avec un mentor, mode en ligne (**lien Jitsi Meet généré automatiquement**) ou présentiel, confirmation, compte-rendu, puis **évaluation 1–5 étoiles** par le mentoré.

### ⭐ Réputation et attestations
Compteur d'**heures validées** et note moyenne sur le profil. À partir de **20 h validées avec une note ≥ 4/5**, le mentor télécharge son **attestation PDF officielle avec QR code de vérification** (page publique `/verifier/<code>`).

### 🛡️ Administration IFRI
Statistiques officielles (inscrits par filière/niveau, demandes de mentorat, matières les plus difficiles, séances, ressources), **exports Excel et PDF en un clic**, certification/retrait du badge « Mentor Certifié IFRI », et carte **Phase 5** affichant l'état des canaux externes configurés (sans exposer de secret).

### 🔔 Notifications externes (Phase 5, optionnelles)
Chaque notification interne peut être **relayée en arrière-plan** sur les canaux activés par l'étudiant dans **🔔 Notifications** :

| Canal | Fournisseur | Activation |
|---|---|---|
| ✉️ E-mail | Resend, sinon Brevo, sinon SMTP | `RESEND_API_KEY` ou `BREVO_API_KEY` ou `SMTP_HOST` (+ `EMAIL_FROM`) |
| ✈️ Telegram | Bot Telegram (liaison par code `/start <code>`, webhook `/telegram/webhook`) | `TELEGRAM_BOT_TOKEN` |
| 💬 WhatsApp | WhatsApp Cloud API (Meta) au numéro du compte | `WHATSAPP_TOKEN` + `WHATSAPP_PHONE_ID` |

Aucun fournisseur configuré = l'application fonctionne exactement comme avant (notifications internes uniquement). Voir `.env.example`.

### ☁️ Stockage des fichiers
Photos, ressources et pièces jointes : **Cloudflare R2** si `R2_*` est configuré, sinon **Cloudinary**, sinon stockage local (démo). Chaque envoi Cloudinary est **vérifié après coup** (la livraison répond-elle en 200 ?) avec URL signée de secours pour les PDF/ZIP — jamais de lien mort. *Astuce Cloudinary : autoriser la livraison PDF/ZIP dans Settings → Security pour débloquer ces formats.*

### ☀️ Thème clair/sombre & PWA
Palette officielle IFRI 60-30-10 (ivoire/émeraude/or en clair ; obsidienne/ardoise/or en sombre), codes métiers (certifié en émeraude, épreuve/corrigé en ambre, tags par filière), bouton ☀/🌙 partout avec choix mémorisé. Application **installable** (manifest, icônes, service worker prudent qui ne met jamais en cache conversations/API), zoom utilisateur verrouillé façon application native, responsive de 320 px au grand écran.

---

## 🎓 Espace étudiant « EdTech » — progression, agenda, entraide, réputation

- **Parcours par matière** (`/parcours`) : un plan en 3 à 5 étapes construit avec son mentor (« Maîtriser les pointeurs en C »), barre de progression, validation d’étape avec note partagée et séance liée.
- **Agenda & rappels** : bouton **Ajouter à mon agenda (.ics)** + lien **Google Calendar** sur chaque séance à venir, et **rappel automatique 1 heure avant** (e-mail/Telegram/WhatsApp selon les préférences) via une boucle d’arrière-plan + contrôle à l’ouverture des pages.
- **Top Mentors du mois** (`/classement`) : podium et classement mensuel par filière (heures validées, notes), badges de palier sur les profils (Premier pas, Pédagogue 10 h, Mentor d’Élite 25 h & ≥ 4,8/5, Contributeur UE, Répondant confirmé).
- **Entraide Q&R par UE** (`/qa`) : questions ciblées par matière/filière/niveau, réponses des mentors, **réponse validée ✅** qui crédite la réputation du répondant.
- **Mode SOS Examens** : statut activable dans le profil qui booste (+15) dans le matching les mentors couvrant la matière en difficulté, avec pastille 🚨 dans les suggestions.
- **Carte publique partageable** (`/m/awa-kone`, générée depuis Mon profil → « Ma carte publique ») : heures certifiées, badges, compétences, avis des mentorés et QR code — prête pour un CV ou LinkedIn.

## 🛠️ Stack technique

| Couche | Technologie |
|---|---|
| Backend | Python 3.11, Flask 3, Flask-Login, Flask-Bcrypt, SQLAlchemy |
| Temps réel | Flask-SocketIO + Eventlet (1 worker gunicorn) |
| Base de données | PostgreSQL (Neon en production), SQLite en développement/tests |
| Fichiers | Cloudflare R2 / Cloudinary / local (repli automatique vérifié) |
| Documents | ReportLab (attestations, rapports PDF), openpyxl (exports Excel), QR Code |
| Notifications externes | Resend / Brevo / SMTP, Telegram Bot API, WhatsApp Cloud API |
| Visio des séances | Jitsi Meet |
| Hébergement | Render (plan gratuit, Blueprint `render.yaml`), Docker disponible |
| CI | GitHub Actions (compilation + test fumée `tests/smoke_phase5.py`) |

## 🏗️ Architecture

```
IFRI-MentorLink/
├── app.py                  # Factory Flask, migrations légères, rate-limiting, comptes démo
├── wsgi.py                 # Point d'entrée production (eventlet + gunicorn)
├── models.py               # SQLAlchemy : users, competences, offres, matchs, conversations,
│                           #   messages, ressources UE, séances, notifications (+ notifier())
├── algo_matching.py        # Score de compatibilité mentor ↔ mentoré
├── storage.py              # R2 → Cloudinary (vérifié) → local ; URLs signées PDF/ZIP
├── notifications_externes.py  # E-mail/Telegram/WhatsApp optionnels, codes de vérification
├── routes/                 # auth · profil · matching · messages · ressources · seances · admin
├── templates/              # Jinja2 (base + page d'accueil autonome)
├── static/                 # CSS (palette clair/sombre), JS (thème, PWA), icônes, uploads
├── tests/smoke_phase5.py   # Test fumée automatisé (26 vérifications, sans réseau)
├── Dockerfile / docker-compose.yml
├── render.yaml             # Blueprint Render
└── .env.example            # Toutes les variables, à remplir dans Render (jamais dans le code)
```

Tables principales : `users` (rôles, certification, matricule, vérification e-mail, chat Telegram, préférences de notification), `competences` + `user_competences` (maîtrise/lacune), `disponibilites`, `offres_mentorat`, `matchs`, `conversations`, `messages`, `ressources_ue`, `seances_tutorat`, `notifications`. Les tables et colonnes manquantes sont créées/migrées automatiquement au démarrage (`create_all()` + ajout des colonnes absentes).

---

## 🚀 Installation en local

### Prérequis
Python **3.11** et un terminal. (Docker est optionnel.)

### Option A — Python classique

```bash
git clone https://github.com/Amen-pixel/IFRI-MentorLink.git
cd IFRI-MentorLink
python3 -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # puis ajuste SECRET_KEY (et DATABASE_URL si tu veux PostgreSQL)
python app.py               # http://localhost:8001
```

Sans `DATABASE_URL`, l'application démarre sur SQLite : parfait pour tester. **Trois comptes de démonstration sont créés automatiquement** au premier démarrage (`DEMO_ACCOUNTS=1` par défaut) :

| Compte | E-mail | Mot de passe | Rôle |
|---|---|---|---|
| Administrateur | `admin@ifri-mentorlink.local` | `Admin123!` | `/admin`, modération, exports |
| Modérateur | `moderateur@ifri-mentorlink.local` | `Modo123!` | Validation des ressources |
| Mentor certifié | `mentor.certifie@ifri-mentorlink.local` | `Mentor123!` | Badge 🎓, modération, attestation |

### Option B — Docker

```bash
docker compose up --build   # app + PostgreSQL local sur http://localhost:8001
```

### Tests

```bash
python -m compileall -q app.py models.py storage.py notifications_externes.py routes
DATABASE_URL='sqlite:////tmp/mentorlink-smoke.db' SECRET_KEY=ci python tests/smoke_phase5.py
```

Le test fumée (26 vérifications, **aucun réseau ni fournisseur externe requis**) couvre : santé de l'app, inscription + matricule, code de vérification, webhook Telegram, upload de ressource et de document de chat avec bulle WhatsApp, anciens fichiers signalés proprement, et connexions des trois comptes démo. La CI GitHub Actions le lance à chaque push sur `main`.

---

## 🔐 Variables d'environnement

À définir dans un `.env` local ou dans **Render → Environment** — **jamais en dur dans le code, jamais dans un chat** :

| Variable | Rôle |
|---|---|
| `SECRET_KEY` | Signature des sessions et hachage des codes (longue chaîne aléatoire) |
| `DATABASE_URL` / `DB_URL` | PostgreSQL (Neon en production). `postgres://` est converti automatiquement |
| `DEMO_ACCOUNTS=0` | À passer à 0 en production publique définitive (les comptes démo restent en base) |
| `BOOTSTRAP_ADMIN_EMAIL` | Email d'un compte existant à promouvoir admin au démarrage |
| `SITE_URL` | URL publique (liens absolus des notifications externes) |
| `REQUIRE_EMAIL_VERIFICATION` / `INSTITUTIONAL_EMAIL_ONLY` | `1` pour exiger le code e-mail / les adresses institutionnelles |
| `RESEND_API_KEY` · `BREVO_API_KEY` · `SMTP_*` · `EMAIL_FROM` | E-mail sortant (un seul fournisseur suffit) |
| `TELEGRAM_BOT_TOKEN` · `TELEGRAM_BOT_USERNAME` · `TELEGRAM_WEBHOOK_SECRET` | Bot Telegram + webhook `/telegram/webhook` |
| `WHATSAPP_TOKEN` · `WHATSAPP_PHONE_ID` | WhatsApp Cloud API |
| `R2_ACCOUNT_ID` · `R2_ACCESS_KEY_ID` · `R2_SECRET_ACCESS_KEY` · `R2_BUCKET` · `R2_PUBLIC_URL` | Stockage Cloudflare R2 (sinon Cloudinary) |
| `CLOUDINARY_URL` | Stockage Cloudinary (repli si R2 absent) |

## ☁️ Déploiement (Render + Neon)

1. Crée un projet **Neon** (PostgreSQL gratuit) et copie sa chaîne de connexion.
2. Importe le dépôt dans **Render** (Blueprint détecté via `render.yaml`) ou crée un Web Service Python : build `pip install -r requirements.txt`, démarrage `gunicorn -k eventlet -w 1 wsgi:app`.
3. Renseigne `SECRET_KEY` et `DB_URL`/`DATABASE_URL` dans **Environment**, sauvegarde : Render redéploie et les tables sont créées au démarrage.
4. Ajoute ensuite les clés optionnelles (e-mail, Telegram, WhatsApp, R2) au même endroit.

> ⚠️ Le plan gratuit Render met le service en veille après inactivité (réveil ~1 min) ; Neon met le calcul en veille sans supprimer les données. **Ne colle jamais de secret dans le code, un commit ou un message** : uniquement dans l'écran Environment de Render.

---

## 🔒 Sécurité — état actuel

- Mots de passe hachés (bcrypt), sessions Flask-Login, routes protégées par rôle.
- Rate-limiting mémoire sur connexion, inscription, vérification e-mail et paramètres.
- Codes de vérification e-mail et de liaison Telegram **hashés en base**, expiration 30 min.
- Uploads : taille ≤ 25 Mo, extensions contrôlées, noms de fichiers sécurisés et uniques.
- Socket.IO : seuls les deux participants d'une conversation peuvent la rejoindre/écrire.
- Livraison des fichiers vérifiée après upload (aucun lien mort stocké).

**Points de vigilance avant ouverture publique** : mettre `DEMO_ACCOUNTS=0` et changer/supprimer les comptes démo, activer `REQUIRE_EMAIL_VERIFICATION=1` une fois le fournisseur e-mail en place, et ne jamais versionner de `.env` (les secrets exposés doivent être **rotés**, puis purgés de l'historique Git).

---

## 👥 Équipe du projet

Projet collaboratif de six étudiants de l'IFRI :

| Membre | Rôle principal |
|---|---|
| **Amen QUENUM** | Architecture, backend, matching, intégration globale |
| **Trésor ELOGBODE** | Base de données et modèle de données |
| **Faris BOHO** | Authentification et gestion des comptes |
| **Prince MIDAHUEN** | Profils et interface utilisateur |
| **Luther** | Messagerie temps réel (Socket.IO) |
| **Aristide** | Tests, qualité et documentation |

## 🤝 Contribution

```bash
git checkout -b feature/nom-de-la-fonctionnalite
git add . && git commit -m "feat: description"
git push origin feature/nom-de-la-fonctionnalite   # puis Pull Request vers main
```

## 📄 Licence

Projet académique développé à l'IFRI (Université d'Abomey-Calavi). Licence de distribution à définir par l'équipe avant toute redistribution formelle.

## 🙏 Remerciements

À l'Institut de Formation et de Recherche en Informatique (IFRI) et à l'Université d'Abomey-Calavi (UAC), ainsi qu'à tous les étudiants qui font vivre l'entraide et le partage de compétences.
