"""
routes/parcours.py — Parcours de progression par matière + classement Top Mentors.
"""
from datetime import datetime, timedelta

from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from models import db, User, Competence, Parcours, EtapeParcours, SeanceTutorat, notifier, heure_benin

parcours_bp = Blueprint("parcours", __name__)

FILIERES = ["GL", "IA", "IM", "SE_IoT", "SI"]


def _get_parcours_autorise(pid):
    p = db.get_or_404(Parcours, pid)
    if current_user.id not in (p.mentor_id, p.mentore_id):
        abort(403)
    return p


@parcours_bp.route("/parcours")
@login_required
def liste():
    mes = (Parcours.query
           .filter(db.or_(Parcours.mentor_id == current_user.id,
                          Parcours.mentore_id == current_user.id))
           .order_by(Parcours.date_creation.desc()).all())
    return render_template("parcours.html", parcours_list=mes)


@parcours_bp.route("/parcours/nouveau", methods=["GET", "POST"])
@login_required
def nouveau():
    competences = Competence.query.order_by(Competence.nom).all()
    partenaires = User.query.filter(User.id != current_user.id, User.actif.is_(True)).order_by(User.nom).all()
    if request.method == "POST":
        titre = (request.form.get("titre") or "").strip()
        partenaire_id = request.form.get("partenaire_id", type=int)
        sens = request.form.get("sens") or "mentore"
        etape1 = (request.form.get("etape1") or "").strip()
        if not titre or not partenaire_id or not etape1:
            flash("Le titre, le partenaire et au moins la première étape sont obligatoires.", "danger")
            return redirect(url_for("parcours.nouveau"))
        if sens == "mentor":
            mentor_id, mentore_id = current_user.id, partenaire_id
        else:
            mentor_id, mentore_id = partenaire_id, current_user.id

        p = Parcours(
            mentor_id=mentor_id,
            mentore_id=mentore_id,
            competence_id=request.form.get("competence_id", type=int) or None,
            titre=titre,
            objectif_global=(request.form.get("objectif_global") or "").strip() or None,
        )
        db.session.add(p)
        db.session.flush()
        for i in range(1, 6):
            titre_etape = (request.form.get(f"etape{i}") or "").strip()
            if not titre_etape:
                continue
            db.session.add(EtapeParcours(parcours_id=p.id, ordre=i, titre=titre_etape,
                                         statut="en_cours" if i == 1 else "a_faire"))
        autre = mentore_id if mentor_id == current_user.id else mentor_id
        notifier(autre, "Nouveau parcours de progression 🎯",
                 f"« {titre} » a été créé pour progresser ensemble, étape par étape.",
                 url_for("parcours.detail", pid=p.id))
        db.session.commit()
        flash("Parcours créé ! Avancez étape par étape, séance après séance.", "success")
        return redirect(url_for("parcours.detail", pid=p.id))
    return render_template("nouveau_parcours.html", competences=competences, partenaires=partenaires)


@parcours_bp.route("/parcours/<int:pid>")
@login_required
def detail(pid):
    p = _get_parcours_autorise(pid)
    seances_pair = (SeanceTutorat.query
                    .filter(db.or_(
                        db.and_(SeanceTutorat.mentor_id == p.mentor_id, SeanceTutorat.mentore_id == p.mentore_id),
                        db.and_(SeanceTutorat.mentor_id == p.mentore_id, SeanceTutorat.mentore_id == p.mentor_id)))
                    .order_by(SeanceTutorat.date_debut.desc()).limit(20).all())
    return render_template("parcours_detail.html", parcours=p, seances_pair=seances_pair)


@parcours_bp.route("/parcours/<int:pid>/etape/<int:eid>/statut", methods=["POST"])
@login_required
def changer_etape(pid, eid):
    p = _get_parcours_autorise(pid)
    etape = db.get_or_404(EtapeParcours, eid)
    abort_if = etape.parcours_id != p.id
    if abort_if:
        abort(404)
    statut = request.form.get("statut") or ""
    if statut not in ("a_faire", "en_cours", "terminee"):
        flash("Statut d'étape invalide.", "danger")
        return redirect(url_for("parcours.detail", pid=p.id))

    etape.statut = statut
    if statut == "terminee":
        etape.validee_le = heure_benin()
        note = (request.form.get("note") or "").strip()
        if note:
            etape.note = note
        sid = request.form.get("seance_id", type=int)
        if sid:
            s = db.session.get(SeanceTutorat, sid)
            if s and {s.mentor_id, s.mentore_id} == {p.mentor_id, p.mentore_id}:
                etape.seance_id = s.id
    else:
        etape.validee_le = None

    if p.etapes and all(e.statut == "terminee" for e in p.etapes):
        p.statut = "termine"
        autre = p.mentore_id if p.mentor_id == current_user.id else p.mentor_id
        notifier(autre, "Parcours terminé 🎉",
                 f"Toutes les étapes de « {p.titre} » sont terminées. Beau travail !",
                 url_for("parcours.detail", pid=p.id))
        flash("🎉 Parcours terminé : toutes les étapes sont validées !", "success")
    else:
        flash("Étape mise à jour.", "success")
    db.session.commit()
    return redirect(url_for("parcours.detail", pid=p.id))


@parcours_bp.route("/parcours/<int:pid>/abandonner", methods=["POST"])
@login_required
def abandonner(pid):
    p = _get_parcours_autorise(pid)
    p.statut = "abandonne"
    autre = p.mentore_id if p.mentor_id == current_user.id else p.mentor_id
    notifier(autre, "Parcours abandonné",
             f"Le parcours « {p.titre} » a été abandonné.", url_for("parcours.liste"))
    db.session.commit()
    flash("Parcours abandonné.", "info")
    return redirect(url_for("parcours.liste"))


@parcours_bp.route("/classement")
@login_required
def classement():
    filiere = (request.args.get("filiere") or "").strip()
    debut_mois = heure_benin().replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    query = User.query.filter(User.actif.is_(True))
    if filiere in FILIERES:
        query = query.filter_by(filiere=filiere)
    candidats = query.all()

    lignes = []
    for u in candidats:
        seances_mois = (SeanceTutorat.query
                        .filter_by(mentor_id=u.id, statut="terminee")
                        .filter(SeanceTutorat.date_debut >= debut_mois).count())
        if seances_mois == 0 and not u.mentor_certifie:
            continue
        heures_mois = (db.session.query(db.func.coalesce(db.func.sum(SeanceTutorat.duree_minutes), 0))
                       .filter_by(mentor_id=u.id, statut="terminee")
                       .filter(SeanceTutorat.date_debut >= debut_mois).scalar() or 0) / 60.0
        lignes.append({
            "user": u,
            "heures_mois": round(heures_mois, 1),
            "heures_total": u.heures_validees(),
            "note": u.note_moyenne(),
            "seances_mois": seances_mois,
            "badges": u.badges(),
        })
    lignes.sort(key=lambda x: (x["heures_mois"], x["note"] or 0, x["heures_total"]), reverse=True)

    return render_template("classement.html", lignes=lignes[:15], filiere=filiere, filieres=FILIERES,
                           mois=heure_benin().strftime("%B %Y"))
