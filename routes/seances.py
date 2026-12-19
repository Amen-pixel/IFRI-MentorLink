"""
routes/seances.py — Séances de tutorat structurées (agenda, Jitsi, évaluation)
"""
import secrets
from datetime import datetime, timedelta

from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from models import db, User, Competence, SeanceTutorat, Match, notifier, heure_benin
from algo_matching import calculer_score

seances_bp = Blueprint("seances", __name__)


def _lien_jitsi(titre):
    slug = "-".join(titre.lower().split())[:40] or "mentorlink"
    return f"https://meet.jit.si/ifri-mentorlink-{slug}-{secrets.token_hex(3)}"


@seances_bp.route("/seances")
@login_required
def liste():
    comme_mentor = SeanceTutorat.query.filter_by(mentor_id=current_user.id).order_by(SeanceTutorat.date_debut.desc()).all()
    comme_mentore = SeanceTutorat.query.filter_by(mentore_id=current_user.id).order_by(SeanceTutorat.date_debut.desc()).all()
    prochaines = [s for s in (comme_mentor + comme_mentore)
                  if s.statut in ("planifiee", "confirmee") and s.date_debut >= heure_benin()]
    prochaines.sort(key=lambda s: s.date_debut)
    return render_template("seances.html", comme_mentor=comme_mentor, comme_mentore=comme_mentore, prochaines=prochaines)


@seances_bp.route("/seances/nouvelle", methods=["GET", "POST"])
@login_required
def nouvelle():
    competences = Competence.query.order_by(Competence.nom).all()
    mentors = User.query.filter(User.id != current_user.id).order_by(User.nom).all()
    if request.method == "POST":
        mentor_id = request.form.get("mentor_id", type=int) or current_user.id
        if mentor_id == current_user.id:
            # Je propose une séance en tant que mentor : choisir le mentoré
            mentore_id = request.form.get("mentore_id", type=int)
            if not mentore_id:
                flash("Choisis le mentoré pour cette séance.", "danger")
                return redirect(url_for("seances.nouvelle"))
        else:
            mentore_id = current_user.id

        debut_raw = request.form.get("date_debut", "")
        try:
            debut = datetime.strptime(debut_raw, "%Y-%m-%dT%H:%M")
        except Exception:
            flash("Date/heure invalide.", "danger")
            return redirect(url_for("seances.nouvelle"))

        mode = request.form.get("mode") or "en_ligne"
        lien = _lien_jitsi(request.form.get("titre") or "seance") if mode == "en_ligne" else None
        seance = SeanceTutorat(
            mentor_id=mentor_id,
            mentore_id=mentore_id,
            competence_id=request.form.get("competence_id", type=int),
            titre=(request.form.get("titre") or "Séance de tutorat").strip(),
            description=(request.form.get("description") or "").strip() or None,
            date_debut=debut,
            duree_minutes=int(request.form.get("duree_minutes") or 60),
            mode=mode,
            lieu=(request.form.get("lieu") or "").strip() or None,
            lien_visio=lien,
            statut="planifiee",
        )
        db.session.add(seance)
        # Match associé si absent (historique de matching)
        if not Match.query.filter_by(mentor_id=mentor_id, mentore_id=mentore_id).first():
            m = User.query.get(mentor_id); me = User.query.get(mentore_id)
            if m and me:
                db.session.add(Match(mentor_id=mentor_id, mentore_id=mentore_id,
                                     score=calculer_score(m, me), statut="accepte"))
        autre = mentore_id if mentor_id == current_user.id else mentor_id
        notifier(autre, "Nouvelle séance planifiée 📅",
                 f"« {seance.titre} » le {debut.strftime('%d/%m/%Y à %H:%M')}" + (f" — {lien}" if lien else ""),
                 url_for("seances.liste"))
        db.session.commit()
        flash("Séance planifiée ! Le lien de visio est prêt dans la séance." if lien else "Séance planifiée.", "success")
        return redirect(url_for("seances.liste"))
    return render_template("nouvelle_seance.html", competences=competences, mentors=mentors)


@seances_bp.route("/seances/<int:sid>/terminer", methods=["POST"])
@login_required
def terminer(sid):
    s = db.get_or_404(SeanceTutorat, sid)
    if current_user.id not in (s.mentor_id, s.mentore_id):
        flash("Action non autorisée.", "danger")
        return redirect(url_for("seances.liste"))
    s.statut = "terminee"
    s.compte_rendu = (request.form.get("compte_rendu") or "").strip() or s.compte_rendu
    if current_user.id == s.mentore_id:
        note = request.form.get("note", type=int)
        if note and 1 <= note <= 5:
            s.note = note
        s.objectif_atteint = request.form.get("objectif_atteint") == "1"
    db.session.commit()
    flash("Séance terminée. Merci !", "success")
    return redirect(url_for("seances.liste"))


@seances_bp.route("/seances/<int:sid>/noter", methods=["POST"])
@login_required
def noter(sid):
    s = db.get_or_404(SeanceTutorat, sid)
    if s.mentore_id != current_user.id:
        flash("Seul le mentoré peut noter la séance.", "danger")
        return redirect(url_for("seances.liste"))
    note = request.form.get("note", type=int)
    if note and 1 <= note <= 5:
        s.note = note
        s.objectif_atteint = request.form.get("objectif_atteint") == "1"
        s.compte_rendu = (request.form.get("compte_rendu") or "").strip() or s.compte_rendu
        if s.statut != "annulee":
            s.statut = "terminee"
        notifier(s.mentor_id, "Nouvelle évaluation ⭐", f"Tu as reçu {note}/5 pour « {s.titre} ».", url_for("seances.liste"))
        db.session.commit()
        flash("Évaluation enregistrée. Merci !", "success")
    return redirect(url_for("seances.liste"))


@seances_bp.route("/seances/<int:sid>/annuler", methods=["POST"])
@login_required
def annuler(sid):
    s = db.get_or_404(SeanceTutorat, sid)
    if current_user.id not in (s.mentor_id, s.mentore_id):
        flash("Action non autorisée.", "danger")
        return redirect(url_for("seances.liste"))
    s.statut = "annulee"
    autre = s.mentore_id if current_user.id == s.mentor_id else s.mentor_id
    notifier(autre, "Séance annulée", f"« {s.titre} » a été annulée.", url_for("seances.liste"))
    db.session.commit()
    flash("Séance annulée.", "info")
    return redirect(url_for("seances.liste"))
