"""
routes/ressources.py — Banque d'anciennes épreuves, corrigés et fiches (modérée)
"""
import os
from datetime import datetime

from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from models import db, RessourceUE, User, notifier
from storage import envoyer_fichier, TAILLE_MAX, url_livraison

ressources_bp = Blueprint("ressources", __name__)

EXT_AUTORISEES = {"pdf", "png", "jpg", "jpeg", "webp", "txt", "md", "docx", "zip"}
TYPES = {
    "ancien_sujet": "Ancienne épreuve",
    "corrige": "Corrigé",
    "fiche": "Fiche de révision",
    "resume": "Résumé de cours",
}
FILIERES = ["GL", "IA", "IM", "SE_IoT", "SI"]


def _upload_path():
    folder = os.path.join(current_app.root_path, "static", "uploads", "ressources")
    os.makedirs(folder, exist_ok=True)
    return folder


@ressources_bp.route("/ressources")
@login_required
def liste():
    q = (request.args.get("q") or "").strip()
    filiere = (request.args.get("filiere") or "").strip()
    niveau = (request.args.get("niveau") or "").strip()
    semestre = (request.args.get("semestre") or "").strip()
    type_r = (request.args.get("type") or "").strip()

    query = RessourceUE.query.filter_by(statut="validee")
    if q:
        like = f"%{q}%"
        query = query.filter(
            db.or_(
                RessourceUE.titre.ilike(like),
                RessourceUE.matiere.ilike(like),
                RessourceUE.description.ilike(like),
            )
        )
    if filiere:
        query = query.filter_by(filiere=filiere)
    if niveau:
        query = query.filter_by(niveau=niveau)
    if semestre:
        query = query.filter_by(semestre=semestre)
    if type_r:
        query = query.filter_by(type_ressource=type_r)

    ressources = query.order_by(RessourceUE.date_creation.desc()).all()
    return render_template(
        "ressources.html",
        ressources=ressources,
        types=TYPES,
        filieres=FILIERES,
        q=q, filiere=filiere, niveau=niveau, semestre=semestre, type_r=type_r,
    )


@ressources_bp.route("/ressources/nouvelle", methods=["GET", "POST"])
@login_required
def nouvelle():
    if request.method == "POST":
        titre = (request.form.get("titre") or "").strip()
        matiere = (request.form.get("matiere") or "").strip()
        fichier = request.files.get("fichier")
        if not titre or not matiere:
            flash("Le titre et la matière sont obligatoires.", "danger")
            return redirect(url_for("ressources.nouvelle"))
        if not fichier or not fichier.filename:
            flash("Choisis un fichier (PDF, image, texte…).", "danger")
            return redirect(url_for("ressources.nouvelle"))

        ext = fichier.filename.rsplit(".", 1)[-1].lower() if "." in fichier.filename else ""
        if ext not in EXT_AUTORISEES:
            flash("Format non autorisé. PDF, images, txt, md, docx ou zip uniquement.", "danger")
            return redirect(url_for("ressources.nouvelle"))
        if fichier.content_length and fichier.content_length > TAILLE_MAX:
            flash("Fichier trop volumineux (25 Mo maximum).", "danger")
            return redirect(url_for("ressources.nouvelle"))

        nom = secure_filename(f"r{int(datetime.utcnow().timestamp())}_{fichier.filename}")
        try:
            # Phase 5 : R2 si configuré, sinon Cloudinary, sinon local
            fichier_url = envoyer_fichier(fichier, "ressources", nom)
        except ValueError as e:
            flash(str(e), "danger")
            return redirect(url_for("ressources.nouvelle"))
        except Exception as e:
            flash(f"Envoi du fichier impossible : {e}", "danger")
            return redirect(url_for("ressources.nouvelle"))

        r = RessourceUE(
            titre=titre,
            description=(request.form.get("description") or "").strip() or None,
            filiere=request.form.get("filiere") or "GL",
            niveau=request.form.get("niveau") or "L1",
            semestre=(request.form.get("semestre") or "").strip() or None,
            matiere=matiere,
            type_ressource=request.form.get("type_ressource") or "ancien_sujet",
            fichier_url=fichier_url,
            fichier_nom=fichier.filename,
            user_id=current_user.id,
            statut="en_attente",
        )
        db.session.add(r)
        notifier(current_user.id, "Ressource envoyée 📚",
                 f"« {titre} » est en attente de validation. Tu seras prévenu dès sa publication.",
                 url_for("ressources.liste"))
        for _modo in User.query.filter(User.role.in_(["admin", "moderateur"])).all():
            if _modo.id != current_user.id:
                notifier(_modo.id, "Nouvelle ressource à valider 📥",
                         f"« {titre} » attend ta validation dans la banque UE.",
                         url_for("ressources.moderation"))
        db.session.commit()
        flash("Ressource envoyée ! Elle sera publiée après validation.", "success")
        return redirect(url_for("ressources.liste"))
    return render_template("nouvelle_ressource.html", types=TYPES, filieres=FILIERES)


@ressources_bp.route("/ressources/<int:rid>/telecharger")
@login_required
def telecharger(rid):
    r = db.get_or_404(RessourceUE, rid)
    if r.statut != "validee" and not (current_user.is_admin or r.user_id == current_user.id):
        flash("Cette ressource n’est pas encore publiée.", "danger")
        return redirect(url_for("ressources.liste"))
    url = (r.fichier_url or "").strip()
    if not url:
        flash("Ce document n’a pas de fichier associé.", "danger")
        return redirect(url_for("ressources.liste"))
    if url.startswith("/static/"):
        # Anciens envois locaux : sur Render, le disque local est perdu à
        # chaque redéploiement. Plutôt qu'une page d'erreur 404, on prévient.
        chemin = os.path.join(current_app.static_folder, url[len("/static/"):])
        if not os.path.exists(chemin):
            flash("Ce fichier n’est plus disponible sur le serveur (ancien envoi). "
                  "Demande à l’auteur de le renvoyer depuis « Partager un document ».", "danger")
            return redirect(url_for("ressources.liste"))
    r.telechargements = (r.telechargements or 0) + 1
    db.session.commit()
    # PDF/ZIP Cloudinary : URL signée si la livraison directe est refusée
    return redirect(url_livraison(url))


@ressources_bp.route("/ressources/<int:rid>/supprimer", methods=["POST"])
@login_required
def supprimer(rid):
    """Supprime une ressource (auteur, modérateur ou admin).
    Sert notamment à retirer les anciennes ressources dont le fichier
    local a été perdu au redéploiement du serveur."""
    r = db.get_or_404(RessourceUE, rid)
    if not (current_user.is_admin or current_user.is_moderator or r.user_id == current_user.id):
        flash("Action non autorisée.", "danger")
        return redirect(url_for("ressources.liste"))
    titre = r.titre
    db.session.delete(r)
    db.session.commit()
    flash(f"Ressource « {titre} » supprimée.", "info")
    return redirect(url_for("ressources.liste"))


@ressources_bp.route("/ressources/moderation")
@login_required
def moderation():
    if not current_user.is_moderator:
        flash("Accès réservé aux modérateurs et mentors certifiés.", "danger")
        return redirect(url_for("ressources.liste"))
    en_attente = RessourceUE.query.filter_by(statut="en_attente").order_by(RessourceUE.date_creation.desc()).all()
    return render_template("moderation_ressources.html", ressources=en_attente, types=TYPES)


@ressources_bp.route("/ressources/<int:rid>/valider", methods=["POST"])
@login_required
def valider(rid):
    if not current_user.is_moderator:
        flash("Action non autorisée.", "danger")
        return redirect(url_for("ressources.liste"))
    r = db.get_or_404(RessourceUE, rid)
    r.statut = "validee"
    r.valide_par = current_user.id
    r.valide_le = datetime.utcnow()
    notifier(r.user_id, "Ressource validée ✅", f"« {r.titre} » est maintenant publiée dans la banque de ressources.", url_for("ressources.liste"))
    db.session.commit()
    flash("Ressource validée et publiée.", "success")
    return redirect(url_for("ressources.moderation"))


@ressources_bp.route("/ressources/<int:rid>/refuser", methods=["POST"])
@login_required
def refuser(rid):
    if not current_user.is_moderator:
        flash("Action non autorisée.", "danger")
        return redirect(url_for("ressources.liste"))
    r = db.get_or_404(RessourceUE, rid)
    r.statut = "refusee"
    r.valide_par = current_user.id
    r.valide_le = datetime.utcnow()
    notifier(r.user_id, "Ressource refusée", f"« {r.titre} » n’a pas été validée. Contacte un modérateur pour plus de détails.", url_for("ressources.nouvelle"))
    db.session.commit()
    flash("Ressource refusée.", "info")
    return redirect(url_for("ressources.moderation"))
