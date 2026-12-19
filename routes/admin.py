"""
routes/admin.py — Tableau de bord administration, exports officiels, badges
"""
import hashlib
import io
from datetime import datetime

from flask import Blueprint, render_template, redirect, url_for, flash, request, send_file, abort
from flask_login import login_required, current_user
from models import db, User, Competence, OffreMentorat, Match, SeanceTutorat, RessourceUE, notifier, heure_benin

admin_bp = Blueprint("admin", __name__)


def _admin_seulement():
    return current_user.is_authenticated and current_user.role == "admin"


def _stats():
    total_users = User.query.count()
    total_matchs = Match.query.count()
    total_seances = SeanceTutorat.query.count()
    terminees = SeanceTutorat.query.filter_by(statut="terminee").count()
    total_ressources = RessourceUE.query.count()
    en_attente = RessourceUE.query.filter_by(statut="en_attente").count()

    par_filiere = (
        db.session.query(User.filiere, db.func.count(User.id))
        .group_by(User.filiere).all()
    )
    par_niveau = (
        db.session.query(User.niveau, db.func.count(User.id))
        .group_by(User.niveau).all()
    )
    # Matières qui posent le plus de difficultés : demandes de mentorat + séances
    matieres_demandes = (
        db.session.query(Competence.nom, db.func.count(OffreMentorat.id))
        .join(OffreMentorat, OffreMentorat.competence_id == Competence.id)
        .filter(OffreMentorat.type_offre == "demande")
        .group_by(Competence.nom)
        .order_by(db.func.count(OffreMentorat.id).desc())
        .limit(10).all()
    )
    matieres_seances = (
        db.session.query(Competence.nom, db.func.count(SeanceTutorat.id))
        .join(SeanceTutorat, SeanceTutorat.competence_id == Competence.id)
        .group_by(Competence.nom)
        .order_by(db.func.count(SeanceTutorat.id).desc())
        .limit(10).all()
    )
    demandes_par_filiere = (
        db.session.query(User.filiere, db.func.count(OffreMentorat.id))
        .join(User, OffreMentorat.user_id == User.id)
        .filter(OffreMentorat.type_offre == "demande")
        .group_by(User.filiere).all()
    )
    mentors = (
        db.session.query(User)
        .filter(User.id != current_user.id)
        .order_by(User.niveau.desc(), User.nom)
        .limit(100).all()
    )
    # Phase 5 : état des canaux externes (booléens, aucun secret)
    from notifications_externes import etat_fournisseurs
    from storage import r2_configure
    phase5 = {
        "fournisseurs": etat_fournisseurs(),
        "r2": r2_configure(),
        "emails_verifies": User.query.filter_by(email_verifie=True).count(),
        "avec_matricule": User.query.filter(User.matricule.isnot(None)).count(),
        "telegram_lies": User.query.filter(User.telegram_chat_id.isnot(None)).count(),
        "verification_requise": __import__("os").getenv("REQUIRE_EMAIL_VERIFICATION", "0") == "1",
        "institutionnel_seul": __import__("os").getenv("INSTITUTIONAL_EMAIL_ONLY", "0") == "1",
    }
    return {
        "phase5": phase5,
        "total_users": total_users,
        "total_matchs": total_matchs,
        "total_seances": total_seances,
        "seances_terminees": terminees,
        "total_ressources": total_ressources,
        "ressources_en_attente": en_attente,
        "par_filiere": par_filiere,
        "par_niveau": par_niveau,
        "matieres_demandes": matieres_demandes,
        "matieres_seances": matieres_seances,
        "demandes_par_filiere": demandes_par_filiere,
        "mentors": mentors,
    }


@admin_bp.route("/admin")
@login_required
def tableau_de_bord():
    if not _admin_seulement():
        flash("Accès réservé à l’administration IFRI.", "danger")
        return redirect(url_for("profil.dashboard"))
    return render_template("admin.html", **_stats())


@admin_bp.route("/admin/certifier/<int:user_id>", methods=["POST"])
@login_required
def certifier(user_id):
    if not _admin_seulement():
        abort(403)
    u = db.get_or_404(User, user_id)
    u.mentor_certifie = True
    u.certifie_le = heure_benin()
    u.certifie_par = current_user.id
    if u.role == "etudiant":
        u.role = "mentor_certifie"
    notifier(u.id, "Badge Mentor Certifié IFRI 🎓",
             "Félicitations ! Ton profil est désormais certifié par l’administration IFRI.",
             url_for("profil.profil"))
    db.session.commit()
    flash(f"Badge « Mentor Certifié IFRI » accordé à {u.prenom} {u.nom}.", "success")
    return redirect(url_for("admin.tableau_de_bord"))


@admin_bp.route("/admin/retirer-certification/<int:user_id>", methods=["POST"])
@login_required
def retirer_certification(user_id):
    if not _admin_seulement():
        abort(403)
    u = db.get_or_404(User, user_id)
    u.mentor_certifie = False
    u.certifie_le = None
    u.certifie_par = None
    if u.role == "mentor_certifie":
        u.role = "etudiant"
    db.session.commit()
    flash("Certification retirée.", "info")
    return redirect(url_for("admin.tableau_de_bord"))


def _rapport_lignes():
    s = _stats()
    lignes = [
        ["Indicateur", "Valeur"],
        ["Étudiants inscrits", s["total_users"]],
        ["Matchs créés", s["total_matchs"]],
        ["Séances de tutorat", s["total_seances"]],
        ["Séances terminées", s["seances_terminees"]],
        ["Ressources publiées/en attente", f"{s['total_ressources']} ({s['ressources_en_attente']} en attente)"],
        [],
        ["Répartition par filière", "Nombre"],
    ]
    lignes += [[str(f), int(n)] for f, n in s["par_filiere"]]
    lignes += [[], ["Répartition par niveau", "Nombre"]]
    lignes += [[str(n), int(c)] for n, c in s["par_niveau"]]
    lignes += [[], ["Demandes de mentorat par filière", "Nombre"]]
    lignes += [[str(f), int(n)] for f, n in s["demandes_par_filiere"]]
    lignes += [[], ["Matières les plus demandées", "Demandes"]]
    lignes += [[n, int(c)] for n, c in s["matieres_demandes"]]
    lignes += [[], ["Matières les plus travaillées en séance", "Séances"]]
    lignes += [[n, int(c)] for n, c in s["matieres_seances"]]
    lignes += [[], ["Mentors", "Filière", "Niveau", "Heures validées", "Note moyenne", "Certifié"]]
    for u in s["mentors"]:
        lignes.append([u.nom_complet, str(u.filiere), str(u.niveau),
                       u.heures_validees(), u.note_moyenne() or "—",
                       "Oui" if u.mentor_certifie else "Non"])
    return lignes, s


@admin_bp.route("/admin/export/excel")
@login_required
def export_excel():
    if not _admin_seulement():
        abort(403)
    from openpyxl import Workbook
    lignes, _ = _rapport_lignes()
    wb = Workbook()
    ws = wb.active
    ws.title = "Pilotage IFRI"
    for row in lignes:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     download_name=f"rapport-ifri-{datetime.utcnow():%Y%m%d}.xlsx")


@admin_bp.route("/admin/export/pdf")
@login_required
def export_pdf():
    if not _admin_seulement():
        abort(403)
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    lignes, _ = _rapport_lignes()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 285 * mm
    c.setFont("Helvetica-Bold", 14)
    c.drawString(15 * mm, y, "IFRI MentorLink — Rapport de pilotage")
    y -= 8 * mm
    c.setFont("Helvetica", 10)
    for row in lignes:
        texte = "  |  ".join("" if v is None else str(v) for v in row)
        if not texte.strip(" |"):
            y -= 5 * mm
            continue
        if y < 15 * mm:
            c.showPage(); y = 285 * mm
            c.setFont("Helvetica", 10)
        c.drawString(15 * mm, y, texte[:110])
        y -= 6 * mm
    c.save()
    buf.seek(0)
    return send_file(buf, mimetype="application/pdf",
                     download_name=f"rapport-ifri-{datetime.utcnow():%Y%m%d}.pdf")


@admin_bp.route("/attestation/<int:user_id>")
@login_required
def attestation(user_id):
    """Attestation PDF d'engagement (20h+ et note ≥ 4/5), QR de vérification."""
    u = db.get_or_404(User, user_id)
    if current_user.id != user_id and not _admin_seulement():
        abort(403)
    heures = u.heures_validees()
    note = u.note_moyenne()
    if heures < 20 or (note is not None and note < 4) or note is None:
        flash("Attestation disponible à partir de 20 heures validées avec une note moyenne ≥ 4/5.", "warning")
        return redirect(url_for("profil.profil"))

    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    code = hashlib.sha256(f"{u.id}-{u.email}-{heures}".encode()).hexdigest()[:12].upper()
    url_verif = url_for("admin.verifier", code=code, _external=True)

    import qrcode
    qr_img = qrcode.make(url_verif)
    qr_buf = io.BytesIO()
    qr_img.save(qr_buf, format="PNG")
    qr_buf.seek(0)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont("Helvetica-Bold", 18)
    c.drawCentredString(105 * mm, 260 * mm, "IFRI MentorLink")
    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(105 * mm, 248 * mm, "Attestation d'engagement mentorat")
    c.setFont("Helvetica", 11)
    lignes = [
        f"Étudiant(e) : {u.nom_complet}",
        f"Filière / niveau : {u.filiere} — {u.niveau}",
        f"Heures de mentorat validées : {heures} h",
        f"Note moyenne des séances : {note}/5",
        f"Mentor certifié IFRI : {'Oui' if u.mentor_certifie else 'Non'}",
        "",
        "Cette attestation certifie l'engagement bénévole de l'étudiant(e)",
        "dans l'accompagnement de ses pairs au sein de la plateforme",
        "IFRI MentorLink (Université d'Abomey-Calavi).",
        "",
        f"Code de vérification : {code}",
        url_verif,
    ]
    y = 230 * mm
    for ligne in lignes:
        c.drawString(25 * mm, y, ligne)
        y -= 7 * mm
    from reportlab.lib.utils import ImageReader
    c.drawImage(ImageReader(qr_buf), 80 * mm, 55 * mm, width=45 * mm, height=45 * mm, mask="auto")
    c.setFont("Helvetica", 9)
    c.drawCentredString(105 * mm, 48 * mm, "Scannez pour vérifier l'authenticité")
    c.save()
    buf.seek(0)
    return send_file(buf, mimetype="application/pdf",
                     download_name=f"attestation-{u.id}.pdf")


@admin_bp.route("/verifier/<string:code>")
def verifier(code):
    """Page publique de vérification d'une attestation (via QR code)."""
    return render_template("verification.html", code=code.upper())
