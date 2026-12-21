import os
from datetime import time
from flask import Blueprint, abort, render_template, redirect, url_for, flash, request, current_app, jsonify
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from models import db
from models import User, Competence, UserCompetence, Disponibilite, OffreMentorat, Match, Conversation, Notification, SeanceTutorat, notifier
from algo_matching import proposer_matchs
from storage import envoyer_image
from notifications_externes import generer_code, hacher_code, envoyer_telegram, etat_fournisseurs

profil_bp = Blueprint("profil", __name__)

EXTENSIONS_AUTORISEES = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

def extension_valide(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in EXTENSIONS_AUTORISEES

@profil_bp.route("/dashboard")
@login_required
def dashboard():
    from datetime import datetime
    offres    = current_user.offres.filter_by(active=True).all()
    matchs_c  = Match.query.filter((Match.mentor_id==current_user.id)|(Match.mentore_id==current_user.id)).count()
    convs_c   = Conversation.query.filter((Conversation.user1_id==current_user.id)|(Conversation.user2_id==current_user.id)).count()
    suggestions = proposer_matchs(current_user, top_n=4)
    mait = current_user.competences.filter_by(type="maitrise").count()
    lac  = current_user.competences.filter_by(type="lacune").count()
    fields = [current_user.bio, mait > 0, lac > 0, current_user.disponibilites.count() > 0]
    profil_pct = 50 + int(sum(bool(f) for f in fields) / len(fields) * 50)
    notifications = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.date_creation.desc()).limit(5).all()
    nb_non_lues = Notification.query.filter_by(user_id=current_user.id, lue=False).count()
    seances_count = SeanceTutorat.query.filter(
        (SeanceTutorat.mentor_id == current_user.id) | (SeanceTutorat.mentore_id == current_user.id)
    ).count()
    return render_template("dashboard.html", offres=offres, matchs_count=matchs_c,
                           convs_count=convs_c, suggestions=suggestions,
                           profil_pct=profil_pct, now=datetime.now(),
                           notifications=notifications, nb_non_lues=nb_non_lues,
                           seances_count=seances_count)

@profil_bp.route("/profil", methods=["GET","POST"])
@login_required
def profil():
    toutes = Competence.query.order_by(Competence.categorie).all()
    if request.method == "POST":
        # Traitement de la photo de profil
        if 'photo_profil' in request.files:
            file = request.files['photo_profil']
            if file and file.filename != '' and extension_valide(file.filename):
                try:
                    current_user.photo_profil = envoyer_image(file, f"avatar_user_{current_user.id}")
                except Exception as e:
                    flash(f"Photo non enregistrée : {e}", "danger")

        current_user.bio     = request.form.get("bio","").strip() or None
        current_user.filiere = request.form.get("filiere")
        current_user.niveau  = request.form.get("niveau")
        
        UserCompetence.query.filter_by(user_id=current_user.id).delete()
        for cid in request.form.getlist("maitrisees"):
            db.session.add(UserCompetence(user_id=current_user.id, competence_id=int(cid), type="maitrise"))
        for cid in request.form.getlist("lacunes"):
            if cid not in request.form.getlist("maitrisees"):
                db.session.add(UserCompetence(user_id=current_user.id, competence_id=int(cid), type="lacune"))
        
        Disponibilite.query.filter_by(user_id=current_user.id).delete()
        for j, d, f in zip(request.form.getlist("jours[]"), request.form.getlist("debut[]"), request.form.getlist("fin[]")):
            try:
                db.session.add(Disponibilite(user_id=current_user.id, jour=j,
                    heure_debut=time(*map(int,d.split(":"))),
                    heure_fin=time(*map(int,f.split(":")))))
            except: pass
            
        # Mode SOS Examens (détecté via le champ caché sos_form)
        if "sos_form" in request.form:
            current_user.mode_sos_examen = request.form.get("mode_sos_examen") == "on"
            _sos_id = request.form.get("sos_competence_id", type=int)
            current_user.sos_competence_id = _sos_id if (_sos_id and Competence.query.get(_sos_id)) else None
        current_user.assurer_slug()
        notifier(current_user.id, "Profil mis à jour ✅",
                 "Tes informations ont bien été enregistrées.",
                 url_for("profil.profil"))
        db.session.commit()
        flash("Profil mis à jour avec succès.", "success")
        return redirect(url_for("profil.profil"))
        
    mait_ids = {uc.competence_id for uc in current_user.competences.filter_by(type="maitrise")}
    lac_ids  = {uc.competence_id for uc in current_user.competences.filter_by(type="lacune")}
    return render_template("profil.html", competences=toutes, maitrisees_ids=mait_ids,
                           lacunes_ids=lac_ids, dispos=current_user.disponibilites.all())

@profil_bp.route("/notifications/<int:nid>/lire", methods=["POST"])
@login_required
def marquer_notification_lue(nid):
    """Marque une notification comme lue ; « Ouvrir » suit ensuite son lien."""
    n = db.get_or_404(Notification, nid)
    if n.user_id != current_user.id:
        flash("Action non autorisée.", "danger")
        return redirect(url_for("profil.dashboard"))
    n.lue = True
    db.session.commit()
    lien = n.lien or ""
    if request.form.get("ouvrir") == "1" and lien.startswith("/") and not lien.startswith("//"):
        return redirect(lien)
    return redirect(url_for("profil.dashboard"))


@profil_bp.route("/offre/nouvelle", methods=["GET","POST"])
@login_required
def nouvelle_offre():
    competences = Competence.query.all()
    if request.method == "POST":
        db.session.add(OffreMentorat(
            user_id=current_user.id,
            type_offre=request.form.get("type_offre"),
            competence_id=int(request.form.get("competence_id")),
            format=request.form.get("format"),
            description=request.form.get("description","").strip() or None
        ))
        notifier(current_user.id, "Offre publiée 📋",
                 "Ton offre/demande est maintenant visible par les autres étudiants.",
                 url_for("matching.liste_offres"))
        db.session.commit()
        flash("Offre publiée.", "success")
        return redirect(url_for("profil.dashboard"))
    return render_template("nouvelle_offre.html", competences=competences)

@profil_bp.route("/offre/<int:offre_id>/supprimer", methods=["POST"])
@login_required
def supprimer_offre(offre_id):
    offre = db.get_or_404(OffreMentorat, offre_id)
    if offre.user_id != current_user.id:
        flash("Action non autorisée.", "danger")
        return redirect(url_for("profil.dashboard"))
    offre.active = False
    notifier(current_user.id, "Offre supprimée",
             "Ton offre/demande a été retirée.",
             url_for("profil.dashboard"))
    db.session.commit()
    flash("Offre supprimée.", "info")
    return redirect(url_for("profil.dashboard"))

@profil_bp.route("/utilisateur/<int:user_id>")
@login_required
def voir_profil(user_id):
    user = db.get_or_404(User, user_id)
    return render_template("voir_profil.html", user=user)


# ── Phase 5 : préférences de notifications externes + Telegram ──
@profil_bp.route("/parametres-notifications", methods=["GET", "POST"])
@login_required
def parametres_notifications():
    code_telegram = None
    if request.method == "POST":
        action = request.form.get("action", "sauver")
        if action == "generer_telegram":
            code_telegram = generer_code()
            current_user.telegram_code_hash = hacher_code(code_telegram)
            db.session.commit()
            flash("Code de liaison Telegram généré. Envoie-le au bot avec /start (voir ci-dessous).", "success")
        else:
            matricule = (request.form.get("matricule", "") or "").strip().upper() or None
            if matricule and matricule != current_user.matricule:
                autre = User.query.filter_by(matricule=matricule).first()
                if autre and autre.id != current_user.id:
                    flash("Ce matricule est déjà associé à un autre compte.", "danger")
                    return redirect(url_for("profil.parametres_notifications"))
            current_user.matricule = matricule
            current_user.notif_email = request.form.get("notif_email") == "on"
            current_user.notif_whatsapp = request.form.get("notif_whatsapp") == "on"
            # Telegram ne s'active que si le compte est déjà lié au bot
            current_user.notif_telegram = (
                request.form.get("notif_telegram") == "on" and bool(current_user.telegram_chat_id)
            )
            if request.form.get("action") == "delier_telegram":
                current_user.telegram_chat_id = None
                current_user.notif_telegram = False
                current_user.telegram_code_hash = None
            db.session.commit()
            flash("Préférences enregistrées ✅", "success")
            return redirect(url_for("profil.parametres_notifications"))
    return render_template(
        "parametres_notifications.html",
        fournisseurs=etat_fournisseurs(),
        code_telegram=code_telegram,
        bot_telegram=os.getenv("TELEGRAM_BOT_USERNAME", "").lstrip("@"),
    )


@profil_bp.route("/telegram/webhook", methods=["POST"])
def telegram_webhook():
    """Reçoit les messages du bot Telegram (liaison par code /start).

    Protégé par le secret partagé TELEGRAM_WEBHOOK_SECRET si défini.
    À brancher côté Telegram via setWebhook avec secret_token.
    """
    secret = (os.getenv("TELEGRAM_WEBHOOK_SECRET") or "").strip()
    if secret and request.headers.get("X-Telegram-Bot-Api-Secret-Token") != secret:
        return jsonify({"ok": False}), 403
    update = request.get_json(silent=True) or {}
    message = update.get("message") or {}
    texte = (message.get("text") or "").strip()
    chat_id = str((message.get("chat") or {}).get("id") or "")
    if not chat_id or not texte.startswith("/start"):
        return jsonify({"ok": True})
    parties = texte.split()
    code = parties[1].strip() if len(parties) > 1 else ""
    # Déjà lié à ce compte ?
    deja = User.query.filter_by(telegram_chat_id=chat_id).first()
    if deja and not code:
        envoyer_telegram(chat_id, "✅ Ton compte IFRI MentorLink est déjà lié à ce Telegram.")
        return jsonify({"ok": True})
    if code:
        cible = None
        for u in User.query.filter(User.telegram_code_hash.isnot(None)).all():
            if u.telegram_code_hash == hacher_code(code):
                cible = u
                break
        if not cible:
            envoyer_telegram(chat_id, "❌ Code de liaison invalide ou expiré. Génère-en un nouveau dans IFRI MentorLink → Paramètres notifications.")
            return jsonify({"ok": True})
        cible.telegram_chat_id = chat_id
        cible.telegram_code_hash = None
        cible.notif_telegram = True
        notifier(cible.id, "Telegram lié 🔔",
                 "Ton compte est désormais lié à ce Telegram. Tu recevras tes notifications ici.",
                 "/parametres-notifications")
        db.session.commit()
        envoyer_telegram(chat_id, "🔔 Compte lié ! Tes notifications IFRI MentorLink arriveront ici. Pour les couper : Paramètres notifications dans l'application.")
        return jsonify({"ok": True})
    envoyer_telegram(chat_id, "🔗 Génère un code de liaison dans IFRI MentorLink (Paramètres notifications), puis renvoie /start <code>.")
    return jsonify({"ok": True})


@profil_bp.route("/profil/ma-carte")
@login_required
def ma_carte():
    """Redirige vers la carte publique partageable de l'utilisateur connecté."""
    return redirect(url_for("profil.carte_publique", slug=current_user.assurer_slug()))


@profil_bp.route("/m/<slug>")
def carte_publique(slug):
    """Carte de profil publique (CV/LinkedIn) : heures certifiées, compétences,
    badges et avis des mentorés. Accessible sans connexion."""
    import base64
    import io as _io

    user = User.query.filter_by(slug=slug).first()
    abort(404) if user is None else None
    avis = (SeanceTutorat.query
            .filter_by(mentor_id=user.id, statut="terminee")
            .filter(SeanceTutorat.note.isnot(None))
            .order_by(SeanceTutorat.date_debut.desc()).limit(5).all())
    qr_data = None
    try:
        import qrcode as _qr
        buf = _io.BytesIO()
        _qr.make(request.url).save(buf, format="PNG")
        qr_data = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:
        qr_data = None
    return render_template("carte_publique.html", user=user, avis=avis, qr_data=qr_data)
