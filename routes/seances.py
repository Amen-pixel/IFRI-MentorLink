"""
routes/seances.py — Séances de tutorat structurées (agenda, Jitsi, évaluation)
"""
import secrets
import threading
import time as _time
from datetime import datetime, timedelta
from urllib.parse import quote

from flask import Blueprint, Response, abort, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from models import db, User, Competence, SeanceTutorat, Match, notifier, heure_benin
from algo_matching import calculer_score

seances_bp = Blueprint("seances", __name__)


def _fin(s):
    return s.date_debut + timedelta(minutes=s.duree_minutes or 60)


def _ics_dt(dt):
    # Les dates sont stockées en heure du Bénin (UTC+1) : conversion UTC pour .ics/Google
    return (dt - timedelta(hours=1)).strftime("%Y%m%dT%H%M%SZ")


def lien_google_calendar(s):
    details = (f"Mentor : {s.mentor.prenom} {s.mentor.nom} — Mentoré : {s.mentore.prenom} {s.mentore.nom}"
               + (f" — {s.lien_visio}" if s.lien_visio else ""))
    return ("https://calendar.google.com/calendar/render?action=TEMPLATE"
            f"&text={quote(s.titre)}&dates={_ics_dt(s.date_debut)}/{_ics_dt(_fin(s))}"
            f"&details={quote(details)}&location={quote(s.lieu or 'En ligne')}")


def envoyer_rappels_une_heure():
    """Rappel automatique ~1h avant chaque séance (e-mail/Telegram/WhatsApp
    via notifier() selon les préférences de chaque participant). Idempotent
    grâce à rappele_le. Retourne le nombre de séances rappelées."""
    maintenant = heure_benin()
    limite = maintenant + timedelta(minutes=65)
    candidates = (SeanceTutorat.query
                  .filter(SeanceTutorat.rappele_le.is_(None),
                          SeanceTutorat.statut.in_(["planifiee", "confirmee"]),
                          SeanceTutorat.date_debut > maintenant - timedelta(minutes=10),
                          SeanceTutorat.date_debut <= limite)
                  .all())
    for s in candidates:
        texte = (f"« {s.titre} » avec {s.mentor.prenom} {s.mentor.nom} / {s.mentore.prenom} {s.mentore.nom}"
                 f" à {s.date_debut.strftime('%H:%M')}"
                 + (f" — {s.lien_visio}" if s.lien_visio else ""))
        for uid in (s.mentor_id, s.mentore_id):
            # Chemin direct : url_for() exige un contexte de requête (la boucle
            # d'arrière-plan n'en a pas), /seances est une route fixe.
            notifier(uid, "⏰ Rappel : séance dans 1 heure", texte, "/seances")
        s.rappele_le = maintenant
    if candidates:
        db.session.commit()
    return len(candidates)


def demarrer_boucle_rappels(app):
    """Boucle d'arrière-plan (production) : vérifie les rappels chaque minute."""
    def boucle():
        while True:
            try:
                with app.app_context():
                    envoyer_rappels_une_heure()
            except Exception as e:
                try:
                    db.session.rollback()
                except Exception:
                    pass
                print("[rappels seances] erreur ignorée :", e)
            _time.sleep(60)

    threading.Thread(target=boucle, daemon=True).start()


def _lien_jitsi(titre):
    slug = "-".join(titre.lower().split())[:40] or "mentorlink"
    return f"https://meet.jit.si/ifri-mentorlink-{slug}-{secrets.token_hex(3)}"


def _fin_seance(s):
    return s.date_debut + timedelta(minutes=s.duree_minutes or 60)


def _conflit_horaire(mentor_id, mentore_id, debut, duree_minutes):
    """Anti-chevauchement façon agenda pro : une séance ne peut pas
    en croiser une autre **pour le mentor OU pour le mentoré** dès que
    les intervalles [début, fin) se recouvrent — même si l'autre séance
    a commencé avant (ex. 10h00 + 300 min bloque encore à 10h16).
    Les séances annulées ne bloquent pas. Retourne la séance en
    conflit (la plus proche) ou None. Les bornes qui se touchent
    exactement (fin = début de l'autre) ne sont PAS un conflit."""
    fin = debut + timedelta(minutes=duree_minutes)
    participants = {mentor_id, mentore_id}
    candidates = (
        SeanceTutorat.query
        .filter(
            SeanceTutorat.statut.in_(["planifiee", "confirmee"]),
            SeanceTutorat.date_debut < fin,
            SeanceTutorat.date_debut >= debut - timedelta(days=2),
            db.or_(SeanceTutorat.mentor_id.in_(participants),
                   SeanceTutorat.mentore_id.in_(participants)),
        )
        .order_by(SeanceTutorat.date_debut)
        .all()
    )
    for s in candidates:
        if s.date_debut < fin and _fin_seance(s) > debut:
            return s
    return None


@seances_bp.route("/seances/<int:sid>/agenda.ics")
@login_required
def agenda_ics(sid):
    s = db.get_or_404(SeanceTutorat, sid)
    if current_user.id not in (s.mentor_id, s.mentore_id):
        abort(403)
    lignes = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//IFRI MentorLink//Seances//FR",
        "BEGIN:VEVENT",
        f"UID:seance-{s.id}@ifri-mentorlink",
        f"DTSTAMP:{_ics_dt(heure_benin())}",
        f"DTSTART:{_ics_dt(s.date_debut)}",
        f"DTEND:{_ics_dt(_fin(s))}",
        f"SUMMARY:{s.titre}",
        f"DESCRIPTION:Mentor : {s.mentor.prenom} {s.mentor.nom} — Mentoré : {s.mentore.prenom} {s.mentore.nom}"
        + (f"\\n{s.lien_visio}" if s.lien_visio else ""),
        f"LOCATION:{s.lieu or 'En ligne'}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return Response("\r\n".join(lignes) + "\r\n", mimetype="text/calendar",
                    headers={"Content-Disposition": f'attachment; filename="seance-{s.id}.ics"'})


@seances_bp.route("/seances")
@login_required
def liste():
    # Rattrapage paresseux des rappels (en plus de la boucle d'arrière-plan)
    try:
        envoyer_rappels_une_heure()
    except Exception:
        db.session.rollback()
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
            duree = int(request.form.get("duree_minutes") or 60)
        except Exception:
            flash("Date/heure ou durée invalide.", "danger")
            return redirect(url_for("seances.nouvelle"))
        if duree < 15 or duree > 480:
            flash("Durée invalide : choisis entre 15 minutes et 8 heures.", "danger")
            return redirect(url_for("seances.nouvelle"))

        # Anti-chevauchement : ni le mentor ni le mentoré ne peuvent avoir
        # deux séances qui se recouvrent dans le temps.
        conflit = _conflit_horaire(mentor_id, mentore_id, debut, duree)
        if conflit is not None:
            qui_ids = [uid for uid in (conflit.mentor_id, conflit.mentore_id)
                       if uid in (mentor_id, mentore_id)]
            noms = []
            for uid in qui_ids:
                u = User.query.get(uid)
                if u:
                    noms.append(f"{u.prenom} {u.nom}")
            flash(
                f"⛔ Conflit d'horaire : {' et '.join(noms) or 'un participant'} "
                f"est déjà occupé le {conflit.date_debut.strftime('%d/%m/%Y')} "
                f"de {conflit.date_debut.strftime('%H:%M')} à "
                f"{_fin_seance(conflit).strftime('%H:%M')} "
                f"(« {conflit.titre} »). Choisis un autre horaire.",
                "danger",
            )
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
            duree_minutes=duree,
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
        _autre_u = User.query.get(autre)
        notifier(current_user.id, "Séance planifiée par toi ✅",
                 f"« {seance.titre} » le {debut.strftime('%d/%m/%Y à %H:%M')}"
                 + (f" avec {_autre_u.prenom} {_autre_u.nom}" if _autre_u else "")
                 + (f" — {lien}" if lien else ""),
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
    autre = s.mentore_id if current_user.id == s.mentor_id else s.mentor_id
    notifier(autre, "Séance terminée ✅",
             f"« {s.titre} » est marquée comme terminée.",
             url_for("seances.liste"))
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
