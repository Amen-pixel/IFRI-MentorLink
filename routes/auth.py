"""
routes/auth.py — Inscription, connexion, déconnexion, vérification e-mail.

Phase 5 :
- matricule étudiant unique (si renseigné) ;
- e-mail institutionnel exigé seulement si INSTITUTIONAL_EMAIL_ONLY=1
  (domaines @ifri.uac.bj / @uac.bj / @etudiant.uac.bj) ;
- code de vérification à 6 chiffres envoyé par e-mail (hashé en base,
  valable 30 min) ; connexion bloquée vers la page de vérification
  seulement si REQUIRE_EMAIL_VERIFICATION=1.
Si aucun fournisseur e-mail n'est configuré, le code est affiché une
fois à l'écran (mode démo/développement uniquement).
"""
import os
from datetime import timedelta, time

from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from models import db
from app import bcrypt
from models import User, Competence, UserCompetence, Disponibilite, heure_benin, notifier
from notifications_externes import (
    generer_code, hacher_code, envoyer_code_verification, etat_fournisseurs,
)

auth_bp = Blueprint("auth", __name__)

DOMAINES_INSTITUTIONNELS = ("ifri.uac.bj", "uac.bj", "etudiant.uac.bj")


def verification_requise():
    return os.getenv("REQUIRE_EMAIL_VERIFICATION", "0") == "1"


def email_institutionnel_ok(email):
    if os.getenv("INSTITUTIONAL_EMAIL_ONLY", "0") != "1":
        return True
    domaine = (email or "").rsplit("@", 1)[-1].lower()
    return domaine in DOMAINES_INSTITUTIONNELS or domaine.endswith(".uac.bj")


def _nouveau_code(user):
    """Génère un code, le stocke hashé avec expiration, retourne le code clair."""
    code = generer_code()
    user.code_verif_hash = hacher_code(code)
    user.code_verif_expire = heure_benin() + timedelta(minutes=30)
    return code


def _envoyer_code(user):
    """Envoie le code par e-mail ; retourne le canal ou None si aucun
    fournisseur n'est configuré (le code clair ne sera pas affiché)."""
    code = _nouveau_code(user)
    db.session.commit()
    canal = envoyer_code_verification(user.email, code, user.prenom)
    return canal, code


def _flash_code_envoye(user):
    canal, code = _envoyer_code(user)
    if canal:
        flash(f"Un code de vérification a été envoyé à {user.email} "
              f"(via {canal}). Valide-le ci-dessous pour confirmer ton adresse.", "success")
    else:
        flash("Aucun fournisseur e-mail n'est configuré : voici ton code de "
              f"vérification (mode démo) : {code}", "warning")
    return code


@auth_bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("profil.dashboard"))
    return render_template("index.html")


@auth_bp.route("/inscription", methods=["GET", "POST"])
def inscription():
    if current_user.is_authenticated:
        return redirect(url_for("profil.dashboard"))
    if request.method == "POST":
        nom       = request.form.get("nom", "").strip()
        prenom    = request.form.get("prenom", "").strip()
        email     = request.form.get("email", "").strip().lower()
        telephone = request.form.get("telephone", "").strip()
        matricule = (request.form.get("matricule", "") or "").strip().upper() or None
        filiere   = request.form.get("filiere") or "GL"
        niveau    = request.form.get("niveau") or "L1"
        bio       = request.form.get("bio", "").strip() or None
        password  = request.form.get("mot_de_passe", "")
        confirm   = request.form.get("confirm_mdp", "")

        def _retour(msg):
            flash(msg, "danger")
            return render_template("inscription.html")

        if password != confirm:
            return _retour("Les mots de passe ne correspondent pas.")
        if len(password) < 6:
            return _retour("Le mot de passe doit faire au moins 6 caractères.")
        if not email_institutionnel_ok(email):
            return _retour("Adresse institutionnelle requise : utilise ton e-mail "
                           "IFRI/UAC (@ifri.uac.bj ou @uac.bj).")
        if User.query.filter_by(email=email).first():
            return _retour("Cet email est déjà utilisé.")
        if User.query.filter_by(telephone=telephone).first():
            return _retour("Ce numéro est déjà utilisé.")
        if matricule and User.query.filter_by(matricule=matricule).first():
            return _retour("Ce matricule est déjà associé à un compte.")

        hashed_pw = bcrypt.generate_password_hash(password).decode("utf-8")
        user = User(nom=nom, prenom=prenom, email=email, telephone=telephone,
                    matricule=matricule,
                    filiere=filiere, niveau=niveau, mot_de_passe=hashed_pw, bio=bio)
        db.session.add(user)
        db.session.flush()

        for nom_c in [c.strip() for c in request.form.get("maitrisees_txt", "").split(",") if c.strip()]:
            comp = Competence.query.filter_by(nom=nom_c).first()
            if not comp:
                comp = Competence(nom=nom_c, categorie="Autre"); db.session.add(comp); db.session.flush()
            db.session.add(UserCompetence(user_id=user.id, competence_id=comp.id, type="maitrise"))

        for nom_c in [c.strip() for c in request.form.get("lacunes_txt", "").split(",") if c.strip()]:
            comp = Competence.query.filter_by(nom=nom_c).first()
            if not comp:
                comp = Competence(nom=nom_c, categorie="Autre"); db.session.add(comp); db.session.flush()
            db.session.add(UserCompetence(user_id=user.id, competence_id=comp.id, type="lacune"))

        for j, d, f in zip(request.form.getlist("jours[]"), request.form.getlist("debut[]"), request.form.getlist("fin[]")):
            try:
                db.session.add(Disponibilite(user_id=user.id, jour=j,
                    heure_debut=time(*map(int, d.split(":"))),
                    heure_fin=time(*map(int, f.split(":")))))
            except Exception:
                pass

        db.session.commit()
        login_user(user)
        _flash_code_envoye(user)
        flash("Compte créé ! Bienvenue 🎉", "success")
        return redirect(url_for("auth.verifier_email"))
    return render_template("inscription.html")


@auth_bp.route("/verifier-email", methods=["GET", "POST"])
@login_required
def verifier_email():
    if current_user.email_verifie:
        flash("Ton e-mail est déjà vérifié ✅", "info")
        return redirect(url_for("profil.dashboard"))
    if request.method == "POST":
        if request.form.get("action") == "renvoyer":
            _flash_code_envoye(current_user)
            return redirect(url_for("auth.verifier_email"))
        code = (request.form.get("code", "") or "").strip()
        expire_ok = (current_user.code_verif_expire is not None
                     and current_user.code_verif_expire >= heure_benin())
        if not expire_ok:
            flash("Code expiré. Renvoie-toi un nouveau code.", "danger")
            return redirect(url_for("auth.verifier_email"))
        if current_user.code_verif_hash == hacher_code(code):
            current_user.email_verifie = True
            current_user.code_verif_hash = None
            current_user.code_verif_expire = None
            notifier(current_user.id, "E-mail vérifié ✅",
                     "Ton adresse e-mail institutionnelle est confirmée. "
                     "Bienvenue sur IFRI MentorLink !",
                     url_for("profil.dashboard"))
            db.session.commit()
            flash("E-mail vérifié avec succès ✅", "success")
            return redirect(url_for("profil.dashboard"))
        flash("Code incorrect. Vérifie les 6 chiffres et réessaie.", "danger")
    return render_template(
        "verification_email.html",
        email=current_user.email,
        fournisseur_email=etat_fournisseurs()["email"],
    )


@auth_bp.route("/connexion", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("profil.dashboard"))
    if request.method == "POST":
        ident    = request.form.get("identifiant", "").strip().lower()
        password = request.form.get("mot_de_passe", "")
        user = User.query.filter((User.email == ident) | (User.telephone == ident)).first()
        if user and bcrypt.check_password_hash(user.mot_de_passe, password):
            login_user(user)
            if verification_requise() and not user.email_verifie:
                flash("Confirme ton adresse e-mail pour continuer.", "warning")
                return redirect(url_for("auth.verifier_email"))
            return redirect(request.args.get("next") or url_for("profil.dashboard"))
        flash("Identifiant ou mot de passe incorrect.", "danger")
    return render_template("login.html")


@auth_bp.route("/deconnexion")
@login_required
def logout():
    logout_user()
    flash("Vous êtes déconnecté.", "info")
    return redirect(url_for("auth.login"))
