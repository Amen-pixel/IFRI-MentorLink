"""
models.py — Modèles de la base de données (SQLAlchemy)
"""
from datetime import datetime, timedelta
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager

db = SQLAlchemy()
login_manager = LoginManager()


def heure_benin():
    """Retourne la date et l'heure actuelles au Bénin (UTC+1 / GMT+1)."""
    return datetime.utcnow() + timedelta(hours=1)


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# ── Table pivot users ↔ competences ──────────────────────────
class UserCompetence(db.Model):
    __tablename__ = "user_competences"
    id            = db.Column(db.Integer, primary_key=True)
    user_id       = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    competence_id = db.Column(db.Integer, db.ForeignKey("competences.id"), nullable=False)
    type          = db.Column(db.Enum("maitrise", "lacune", name="usercompetence_type"), nullable=False)

    __table_args__ = (
        db.UniqueConstraint("user_id", "competence_id", "type", name="uq_user_comp_type"),
    )


# ── User ─────────────────────────────────────────────────────
class User(UserMixin, db.Model):
    __tablename__ = "users"
    id               = db.Column(db.Integer, primary_key=True)
    nom              = db.Column(db.String(100), nullable=False)
    prenom           = db.Column(db.String(100), nullable=False)
    email            = db.Column(db.String(255), unique=True, nullable=False)
    telephone        = db.Column(db.String(20),  unique=True, nullable=False)
    mot_de_passe     = db.Column(db.String(255), nullable=False)
    photo_profil     = db.Column(db.String(500), default=None)
    filiere          = db.Column(db.Enum("GL","IA","IM","SE_IoT","SI", name="user_filiere"), nullable=False)
    niveau           = db.Column(db.Enum("L1","L2","L3","M1","M2", name="user_niveau"),   nullable=False)
    bio              = db.Column(db.Text, default=None)
    date_inscription = db.Column(db.DateTime, default=heure_benin)
    actif            = db.Column(db.Boolean, default=True)
    # Rôles Phase 1 : etudiant (défaut), mentor_certifie (badge validé),
    # moderateur (valide ressources/séances), admin (direction IFRI)
    role             = db.Column(db.String(20), default="etudiant", nullable=False)
    mentor_certifie  = db.Column(db.Boolean, default=False)
    certifie_le      = db.Column(db.DateTime, default=None)
    certifie_par     = db.Column(db.Integer, db.ForeignKey("users.id"), default=None)
    matricule        = db.Column(db.String(30), default=None)
    # Phase 5 : vérification e-mail institutionnelle + notifications externes
    email_verifie    = db.Column(db.Boolean, default=False)
    code_verif_hash  = db.Column(db.String(255), default=None)
    code_verif_expire = db.Column(db.DateTime, default=None)
    telegram_chat_id = db.Column(db.String(50), default=None)
    telegram_code_hash = db.Column(db.String(255), default=None)
    notif_email      = db.Column(db.Boolean, default=True)
    notif_whatsapp   = db.Column(db.Boolean, default=False)
    notif_telegram   = db.Column(db.Boolean, default=False)

    competences    = db.relationship("UserCompetence", backref="user",   lazy="dynamic")
    disponibilites = db.relationship("Disponibilite",  backref="user",   lazy="dynamic")
    offres         = db.relationship("OffreMentorat",  backref="auteur", lazy="dynamic")
    ressources     = db.relationship("RessourceUE",    backref="auteur", lazy="dynamic",
                                     foreign_keys="RessourceUE.user_id")
    seances_mentor = db.relationship("SeanceTutorat",  backref="mentor", lazy="dynamic",
                                     foreign_keys="SeanceTutorat.mentor_id")
    seances_mentore = db.relationship("SeanceTutorat", backref="mentore", lazy="dynamic",
                                      foreign_keys="SeanceTutorat.mentore_id")
    notifications  = db.relationship("Notification",   backref="destinataire", lazy="dynamic")

    @property
    def is_admin(self):
        return self.role == "admin"

    @property
    def is_moderator(self):
        return self.role in ("admin", "moderateur") or bool(self.mentor_certifie)

    @property
    def nom_complet(self):
        return f"{self.prenom} {self.nom}".strip()

    def heures_validees(self):
        """Heures de mentorat des séances terminées et notées."""
        total = (
            db.session.query(db.func.coalesce(db.func.sum(SeanceTutorat.duree_minutes), 0))
            .filter(SeanceTutorat.mentor_id == self.id,
                    SeanceTutorat.statut == "terminee")
            .scalar()
        )
        return round((total or 0) / 60.0, 1)

    def note_moyenne(self):
        val = (
            db.session.query(db.func.avg(SeanceTutorat.note))
            .filter(SeanceTutorat.mentor_id == self.id,
                    SeanceTutorat.note.isnot(None))
            .scalar()
        )
        return round(float(val), 1) if val is not None else None

    def maitrisees(self):
        return (
            db.session.query(Competence)
            .join(UserCompetence)
            .filter(UserCompetence.user_id == self.id,
                    UserCompetence.type == "maitrise")
            .all()
        )

    def lacunes(self):
        return (
            db.session.query(Competence)
            .join(UserCompetence)
            .filter(UserCompetence.user_id == self.id,
                    UserCompetence.type == "lacune")
            .all()
        )


# ── Compétence ───────────────────────────────────────────────
class Competence(db.Model):
    __tablename__ = "competences"
    id        = db.Column(db.Integer, primary_key=True)
    nom       = db.Column(db.String(100), unique=True, nullable=False)
    categorie = db.Column(db.String(50), default="Général")


# ── Disponibilite ────────────────────────────────────────────
class Disponibilite(db.Model):
    __tablename__ = "disponibilites"
    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    jour        = db.Column(db.Enum("Lundi","Mardi","Mercredi","Jeudi",
                                    "Vendredi","Samedi","Dimanche", name="disponibilite_jour"), nullable=False)
    heure_debut = db.Column(db.Time, nullable=False)
    heure_fin   = db.Column(db.Time, nullable=False)


# ── OffreMentorat ────────────────────────────────────────────
class OffreMentorat(db.Model):
    __tablename__ = "offres_mentorat"
    id            = db.Column(db.Integer, primary_key=True)
    user_id       = db.Column(db.Integer, db.ForeignKey("users.id"),       nullable=False)
    type_offre    = db.Column(db.Enum("offre","demande", name="offrementorat_type_offre"),                   nullable=False)
    competence_id = db.Column(db.Integer, db.ForeignKey("competences.id"), nullable=False)
    format        = db.Column(db.Enum("presentiel","en_ligne","les_deux", name="offrementorat_format"), default="les_deux")
    description   = db.Column(db.Text, default=None)
    active        = db.Column(db.Boolean, default=True)
    date_creation = db.Column(db.DateTime, default=heure_benin)

    competence = db.relationship("Competence", backref="offres")


# ── Match ────────────────────────────────────────────────────
class Match(db.Model):
    __tablename__ = "matchs"
    id          = db.Column(db.Integer, primary_key=True)
    mentor_id   = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    mentore_id  = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    score       = db.Column(db.Numeric(5, 2), nullable=False)
    statut      = db.Column(db.Enum("propose","accepte","refuse","termine", name="match_statut"), default="propose")
    date_match  = db.Column(db.DateTime, default=heure_benin)

    mentor  = db.relationship("User", foreign_keys=[mentor_id],  backref="comme_mentor")
    mentore = db.relationship("User", foreign_keys=[mentore_id], backref="comme_mentore")

    __table_args__ = (
        db.UniqueConstraint("mentor_id", "mentore_id", name="uq_match"),
    )


# ── Conversation ─────────────────────────────────────────────
class Conversation(db.Model):
    __tablename__ = "conversations"
    id            = db.Column(db.Integer, primary_key=True)
    user1_id      = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    user2_id      = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    date_creation = db.Column(db.DateTime, default=heure_benin)

    user1    = db.relationship("User", foreign_keys=[user1_id])
    user2    = db.relationship("User", foreign_keys=[user2_id])
    messages = db.relationship("Message", backref="conversation", lazy="dynamic",
                               order_by="Message.date_envoi")

    __table_args__ = (
        db.UniqueConstraint("user1_id", "user2_id", name="uq_conv"),
    )


# ── Message ──────────────────────────────────────────────────
class Message(db.Model):
    __tablename__ = "messages"
    id              = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey("conversations.id"), nullable=False)
    expediteur_id   = db.Column(db.Integer, db.ForeignKey("users.id"),         nullable=False)
    contenu         = db.Column(db.Text, nullable=True)
    fichier_url     = db.Column(db.String(500), nullable=True, default=None)
    lu              = db.Column(db.Boolean, default=False)
    # Phase 5+ : accusés façon WhatsApp — delivered = reçu par le destinataire
    # connecté (2e trait), lu = ouvert par le destinataire (traits bleus)
    delivered       = db.Column(db.Boolean, default=False)
    date_envoi      = db.Column(db.DateTime, default=heure_benin)

    expediteur = db.relationship("User", foreign_keys=[expediteur_id])


# ── Ressource UE (épreuves, corrigés, fiches) ────────────────
class RessourceUE(db.Model):
    __tablename__ = "ressources_ue"
    id            = db.Column(db.Integer, primary_key=True)
    titre         = db.Column(db.String(300), nullable=False)
    description   = db.Column(db.Text, default=None)
    filiere       = db.Column(db.String(20), nullable=False, default="GL")
    niveau        = db.Column(db.String(10), nullable=False, default="L1")
    semestre      = db.Column(db.String(20), default=None)
    matiere       = db.Column(db.String(120), nullable=False)
    type_ressource = db.Column(db.String(30), default="ancien_sujet")  # ancien_sujet|corrige|fiche|resume
    fichier_url   = db.Column(db.String(500), nullable=False, default="")
    fichier_nom   = db.Column(db.String(300), default=None)
    user_id       = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    statut        = db.Column(db.String(20), default="en_attente", nullable=False)  # en_attente|validee|refusee
    valide_par    = db.Column(db.Integer, db.ForeignKey("users.id"), default=None)
    valide_le     = db.Column(db.DateTime, default=None)
    date_creation = db.Column(db.DateTime, default=heure_benin)
    telechargements = db.Column(db.Integer, default=0)


# ── Séance de tutorat ────────────────────────────────────────
class SeanceTutorat(db.Model):
    __tablename__ = "seances_tutorat"
    id            = db.Column(db.Integer, primary_key=True)
    mentor_id     = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    mentore_id    = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    competence_id = db.Column(db.Integer, db.ForeignKey("competences.id"), default=None)
    titre         = db.Column(db.String(200), nullable=False)
    description   = db.Column(db.Text, default=None)
    date_debut    = db.Column(db.DateTime, nullable=False)
    duree_minutes = db.Column(db.Integer, default=60)
    mode          = db.Column(db.String(20), default="en_ligne", nullable=False)  # en_ligne|presentiel
    lieu          = db.Column(db.String(200), default=None)
    lien_visio    = db.Column(db.String(500), default=None)
    statut        = db.Column(db.String(20), default="planifiee", nullable=False)  # planifiee|confirmee|terminee|annulee
    note          = db.Column(db.Integer, default=None)  # 1..5, posée par le mentoré
    objectif_atteint = db.Column(db.Boolean, default=None)
    compte_rendu  = db.Column(db.Text, default=None)
    date_creation = db.Column(db.DateTime, default=heure_benin)

    competence = db.relationship("Competence", backref="seances")


# ── Notification interne ─────────────────────────────────────
class Notification(db.Model):
    __tablename__ = "notifications"
    id            = db.Column(db.Integer, primary_key=True)
    user_id       = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    titre         = db.Column(db.String(200), nullable=False)
    corps         = db.Column(db.Text, default=None)
    lien          = db.Column(db.String(500), default=None)
    lue           = db.Column(db.Boolean, default=False)
    date_creation = db.Column(db.DateTime, default=heure_benin)


def notifier(user_id, titre, corps=None, lien=None):
    """Notification interne (tableau de bord) + relais externe optionnel.

    Phase 5 : si un fournisseur e-mail/Telegram/WhatsApp est configuré
    (voir notifications_externes.py) et que l'utilisateur a activé le
    canal dans ses préférences, un envoi est tenté en arrière-plan.
    Aucun fournisseur configuré = aucun effet de bord, jamais d'erreur.
    """
    if not user_id:
        return None
    notif = Notification(user_id=user_id, titre=titre, corps=corps, lien=lien)
    db.session.add(notif)
    try:
        from notifications_externes import planifier_envoi_externe
        u = db.session.get(User, user_id)
        if u:
            snapshot = {
                "email": u.email, "telephone": u.telephone,
                "telegram_chat_id": u.telegram_chat_id,
                "notif_email": bool(u.notif_email),
                "notif_telegram": bool(u.notif_telegram),
                "notif_whatsapp": bool(u.notif_whatsapp),
            }
            planifier_envoi_externe(snapshot, titre, corps, lien)
    except Exception as e:  # l'externe ne doit jamais casser l'interne
        print("[notif externe] ignorée :", e)
    return notif
