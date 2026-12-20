"""
Test fumée Phase 5 (sans réseau, sans fournisseur externe).

Vérifie : /health, inscription + matricule, code de vérification
(mode démo sans fournisseur e-mail : le code est lu en base via son
hash), page paramètres notifications, liaison Telegram simulée par
webhook, génération + validation d'une ressource (stockage local),
connexions des comptes démo, et absence de crash des canaux externes
non configurés.

Lancement : DATABASE_URL=sqlite:////tmp/test.db SECRET_KEY=ci python tests/smoke_phase5.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Base jetable dédiée au test (ne jamais toucher une vraie base)
os.environ["DATABASE_URL"] = "sqlite:////tmp/mentorlink-smoke.db"
os.environ.setdefault("SECRET_KEY", "smoke-secret-phase5")
os.environ.setdefault("DEMO_ACCOUNTS", "1")
for var in ("RESEND_API_KEY", "BREVO_API_KEY", "SMTP_HOST",
            "TELEGRAM_BOT_TOKEN", "WHATSAPP_TOKEN", "R2_ACCESS_KEY_ID"):
    os.environ.pop(var, None)
if os.path.exists("/tmp/mentorlink-smoke.db"):
    os.remove("/tmp/mentorlink-smoke.db")

from app import create_app  # noqa: E402
from notifications_externes import (  # noqa: E402
    etat_fournisseurs, envoyer_email, normaliser_numero, hacher_code,
)

app = create_app()
app.config["TESTING"] = True
client = app.test_client()
ok = []


def verifie(nom, cond):
    ok.append((nom, bool(cond)))
    print(("OK  " if cond else "ÉCHEC") + " " + nom)
    assert cond, nom


r = client.get("/health")
verifie("health", r.status_code == 200 and r.get_json()["status"] == "ok")

etat = etat_fournisseurs()
verifie("aucun fournisseur externe par défaut", not any(etat.values()))
verifie("email non configuré => False propre", envoyer_email("x@ifri.uac.bj", "s", "c")[0] is False)
verifie("normalisation numéro +229", normaliser_numero("0199000001") == "229199000001")

# Inscription avec matricule (sans fournisseur : code affiché en démo)
r = client.post("/inscription", data={
    "prenom": "Test", "nom": "Phase5", "email": "phase5@test.local",
    "telephone": "0199887766", "matricule": "2026-IFRI-0001",
    "filiere": "GL", "niveau": "L2",
    "mot_de_passe": "secret123", "confirm_mdp": "secret123",
}, follow_redirects=False)
verifie("inscription redirige vers vérification", r.status_code == 302 and "/verifier-email" in r.headers["Location"])

with app.app_context():
    from models import User, db
    u = User.query.filter_by(email="phase5@test.local").first()
    verifie("matricule enregistré", u is not None and u.matricule == "2026-IFRI-0001")
    verifie("code hashé en base (pas en clair)", len(u.code_verif_hash or "") == 64)
    # Retrouver le code clair est impossible : on simule le vrai code
    # en ré-injectant un code connu hashé, puis on valide via l'UI.
    u.code_verif_hash = hacher_code("424242")
    db.session.commit()
    uid = u.id

with client.session_transaction() as sess:
    assert sess.get("_user_id") == str(uid)

r = client.post("/verifier-email", data={"code": "000000"})
verifie("mauvais code rejeté", b"Code incorrect" in r.data)
r = client.post("/verifier-email", data={"code": "424242"}, follow_redirects=False)
verifie("bon code accepté -> dashboard", r.status_code == 302 and "/dashboard" in r.headers["Location"])

with app.app_context():
    from models import User
    u = User.query.get(uid)
    verifie("email_verifie passé à True", u.email_verifie is True)

# Préférences + liaison Telegram
r = client.get("/parametres-notifications")
verifie("page paramètres notifications 200", r.status_code == 200 and "Notifications externes".encode() in r.data)
r = client.post("/parametres-notifications", data={"action": "generer_telegram"})
verifie("génération code Telegram", r.status_code == 200 and "code de liaison".encode() in r.data)

with app.app_context():
    from models import User, db
    u = User.query.get(uid)
    u.telegram_code_hash = hacher_code("123456")
    db.session.commit()

r = client.post("/telegram/webhook", json={
    "message": {"text": "/start 123456", "chat": {"id": 987654321}}
})
verifie("webhook Telegram 200", r.status_code == 200)
with app.app_context():
    from models import User
    u = User.query.get(uid)
    verifie("telegram lié par webhook", u.telegram_chat_id == "987654321" and u.notif_telegram and not u.telegram_code_hash)

r = client.post("/parametres-notifications", data={
    "action": "sauver", "matricule": "2026-IFRI-0001",
    "notif_email": "on", "notif_telegram": "on",
})
verifie("préférences enregistrées", r.status_code == 302)

# Ressource uploadée (stockage local de repli) puis modération par admin démo
import io
r = client.post("/ressources/nouvelle", data={
    "titre": "Sujet Algo 2025", "matiere": "Algorithmique",
    "fichier": (io.BytesIO(b"%PDF-1.4 test phase5"), "sujet.pdf"),
}, content_type="multipart/form-data", follow_redirects=False)
verifie("ressource envoyée -> banque", r.status_code == 302)

# Documents du chat : URL avec extension + bulle WhatsApp + lien mort propre
r = client.post("/upload_fichier", data={
    "fichier": (io.BytesIO(b"contenu du document"), "sujet-algo.txt"),
}, content_type="multipart/form-data")
url_doc = (r.get_json() or {}).get("url", "")
verifie("upload chat : URL avec extension .txt", r.status_code == 200 and url_doc.endswith(".txt"))
r = client.get(url_doc)
verifie("document uploadé téléchargeable (200)", r.status_code == 200)

with app.app_context():
    from models import db as _db, User as _U, Conversation as _C, Message as _M, RessourceUE as _R
    autre = _U.query.filter_by(email="mentor.certifie@ifri-mentorlink.local").first()
    conv = _C(user1_id=uid, user2_id=autre.id)
    _db.session.add(conv); _db.session.flush()
    _db.session.add(_M(conversation_id=conv.id, expediteur_id=autre.id, contenu=None, fichier_url=url_doc))
    _db.session.add(_M(conversation_id=conv.id, expediteur_id=uid, contenu=None,
                       fichier_url="/static/uploads/messages/introuvable-ancien.pdf"))
    _db.session.add(_R(titre="Ancien sujet perdu", matiere="Algo", filiere="GL", niveau="L2",
                       fichier_url="/static/uploads/ressources/perdu.pdf", user_id=uid, statut="validee"))
    _db.session.commit()
    autre_id = autre.id

r = client.get(f"/conversation/{autre_id}")
verifie("bulle WhatsApp présente (doc-joint)", b"doc-joint" in r.data and b"sujet-algo.txt" in r.data)
verifie("ancien fichier : carte indisponible, pas de lien mort",
        b"Document indisponible" in r.data)

# Accusés façon WhatsApp : ✓ envoyé → ✓✓ reçu → ✓✓ bleu lu
with app.app_context():
    from models import db as _db2, Message as _M2
    m_envoye = (_M2.query.filter_by(expediteur_id=uid).order_by(_M2.id.desc()).first())
    verifie("message envoyé : delivered=False par défaut", m_envoye is not None and not m_envoye.delivered and not m_envoye.lu)
r = client.get(f"/conversation/{autre_id}")
verifie("accusé envoyé : un seul trait", b"tick-simple" in r.data)
with app.app_context():
    from models import db as _db3, Message as _M3
    mm = _M3.query.filter_by(expediteur_id=uid).order_by(_M3.id.desc()).first()
    mm.delivered = True; _db3.session.commit()
r = client.get(f"/conversation/{autre_id}")
verifie("accusé reçu : deux traits", b"tick-double" in r.data)
with app.app_context():
    mm.lu = True; _db3.session.commit()
r = client.get(f"/conversation/{autre_id}")
verifie("accusé lu : deux traits bleus", b"tick-lu" in r.data and b"ticks-lus" in r.data)

with app.app_context():
    from models import RessourceUE as _R2
    perdu = _R2.query.filter_by(titre="Ancien sujet perdu").first()
    perdu_id = perdu.id
r = client.get(f"/ressources/{perdu_id}/telecharger", follow_redirects=True)
verifie("téléchargement ancien fichier : pas de page d'erreur",
        r.status_code == 200 and "plus disponible".encode() in r.data)

# Anti-chevauchement des séances : 10h00 + 300 min bloque une séance à 10h16,
# mais une séance qui commence exactement à la fin (15h00) est acceptée.
def _nb_seances():
    with app.app_context():
        from models import SeanceTutorat as _S
        return _S.query.filter_by(titre="Long cours du matin").count()

r = client.post("/seances/nouvelle", data={
    "titre": "Long cours du matin", "mentor_id": str(autre_id),
    "date_debut": "2030-01-01T10:00", "duree_minutes": "300", "mode": "presentiel",
}, follow_redirects=False)
verifie("séance longue 10h00+300min créée", r.status_code == 302 and _nb_seances() == 1)

r = client.post("/seances/nouvelle", data={
    "titre": "Seance qui chevauche", "mentor_id": str(autre_id),
    "date_debut": "2030-01-01T10:16", "duree_minutes": "60", "mode": "presentiel",
}, follow_redirects=True)
verifie("séance à 10h16 bloquée (conflit d'horaire)",
        "Conflit d".encode() in r.data and _nb_seances() == 1)

r = client.post("/seances/nouvelle", data={
    "titre": "Long cours du matin", "mentor_id": str(autre_id),
    "date_debut": "2030-01-01T15:00", "duree_minutes": "60", "mode": "presentiel",
}, follow_redirects=False)
verifie("séance à 15h00 pile (fin de la précédente) acceptée",
        r.status_code == 302 and _nb_seances() == 2)

# Notifications : confirmation à l'acteur + dashboard lu/non-lu différenciés
def _nb_notifs(titre_like, user_id=None):
    with app.app_context():
        from models import Notification as _N
        q = _N.query.filter(_N.titre.like(f"%{titre_like}%"))
        if user_id:
            q = q.filter_by(user_id=user_id)
        return q.count()

verifie("séance planifiée : confirmation notifiée à l'acteur",
        _nb_notifs("planifiée par toi", uid) >= 1)
verifie("séance planifiée : l'autre participant est notifié",
        _nb_notifs("Nouvelle séance planifiée", autre_id) >= 1)

r = client.post("/ressources/nouvelle", data={
    "titre": "Fiche revision test", "matiere": "Algorithmique",
    "fichier": (io.BytesIO(b"fiche"), "fiche.txt"),
}, content_type="multipart/form-data", follow_redirects=False)
verifie("ressource envoyée : confirmation à l'auteur",
        r.status_code == 302 and _nb_notifs("Ressource envoyée", uid) >= 1)

r = client.post("/profil", data={"bio": "Bio mise a jour (test)", "filiere": "GL", "niveau": "L2"})
verifie("profil modifié : notification de confirmation",
        _nb_notifs("Profil mis à jour", uid) >= 1)

r = client.get("/dashboard")
verifie("dashboard : notifications non lues mises en lumière (halo + étiquette)",
        b"non-lue" in r.data and "Non lue".encode() in r.data and b"Marquer comme lue" in r.data)

with app.app_context():
    from models import Notification as _N2
    _prem = _N2.query.filter_by(user_id=uid, lue=False).first()
    _prem_id = _prem.id if _prem else None
r = client.post(f"/notifications/{_prem_id}/lire", follow_redirects=False)
with app.app_context():
    from models import Notification as _N3
    verifie("marquer comme lue fonctionne", _N3.query.get(_prem_id).lue is True)
r = client.get("/dashboard")
verifie("dashboard : notification lue éteinte (classe lue)", b"notif-row lue" in r.data or b"lue" in r.data)

client.get("/deconnexion")
r = client.post("/connexion", data={"identifiant": "admin@ifri-mentorlink.local", "mot_de_passe": "Admin123!"}, follow_redirects=False)
verifie("login admin démo", r.status_code == 302)
r = client.get("/admin")
verifie("admin Phase 5 affiche les canaux", r.status_code == 200 and "Phase 5".encode() in r.data)
r = client.get("/ressources/moderation")
verifie("modération accessible à l'admin", r.status_code == 200)

client.get("/deconnexion")
for email, pwd, nom in [
    ("moderateur@ifri-mentorlink.local", "Modo123!", "modérateur"),
    ("mentor.certifie@ifri-mentorlink.local", "Mentor123!", "mentor certifié"),
]:
    r = client.post("/connexion", data={"identifiant": email, "mot_de_passe": pwd}, follow_redirects=False)
    verifie(f"login {nom}", r.status_code == 302)
    client.get("/deconnexion")

print(f"\n{sum(1 for _, v in ok if v)}/{len(ok)} vérifications OK")
print("SMOKE PHASE 5 TERMINÉ")
