"""
routes/qa.py — Entraide rapide « Questions / Réponses par UE » (mini StackOverflow IFRI).
"""
from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from models import db, Competence, QuestionUE, ReponseUE, notifier

qa_bp = Blueprint("qa", __name__)

FILIERES = ["GL", "IA", "IM", "SE_IoT", "SI"]
NIVEAUX = ["L1", "L2", "L3", "M1", "M2"]


@qa_bp.route("/qa")
@login_required
def liste():
    q = (request.args.get("q") or "").strip()
    filiere = (request.args.get("filiere") or "").strip()
    matiere_id = request.args.get("matiere", type=int)
    query = QuestionUE.query.order_by(QuestionUE.date_creation.desc())
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(QuestionUE.titre.ilike(like), QuestionUE.corps.ilike(like)))
    if filiere in FILIERES:
        query = query.filter_by(filiere=filiere)
    if matiere_id:
        query = query.filter_by(competence_id=matiere_id)
    questions = query.all()
    return render_template("qa.html", questions=questions, filieres=FILIERES,
                           competences=Competence.query.order_by(Competence.nom).all(),
                           q=q, filiere=filiere, matiere_id=matiere_id)


@qa_bp.route("/qa/nouvelle", methods=["GET", "POST"])
@login_required
def nouvelle():
    if request.method == "POST":
        titre = (request.form.get("titre") or "").strip()
        corps = (request.form.get("corps") or "").strip()
        if not titre or not corps:
            flash("Le titre et le détail de ta question sont obligatoires.", "danger")
            return redirect(url_for("qa.nouvelle"))
        question = QuestionUE(
            user_id=current_user.id,
            competence_id=request.form.get("competence_id", type=int) or None,
            titre=titre,
            corps=corps,
            filiere=request.form.get("filiere") or current_user.filiere,
            niveau=request.form.get("niveau") or current_user.niveau,
        )
        db.session.add(question)
        db.session.commit()
        flash("Question publiée ! Un mentor peut te débloquer en quelques minutes.", "success")
        return redirect(url_for("qa.detail", qid=question.id))
    return render_template("nouvelle_question.html",
                           competences=Competence.query.order_by(Competence.nom).all(),
                           filieres=FILIERES, niveaux=NIVEAUX)


@qa_bp.route("/qa/<int:qid>")
@login_required
def detail(qid):
    question = db.get_or_404(QuestionUE, qid)
    return render_template("question_detail.html", question=question)


@qa_bp.route("/qa/<int:qid>/repondre", methods=["POST"])
@login_required
def repondre(qid):
    question = db.get_or_404(QuestionUE, qid)
    corps = (request.form.get("corps") or "").strip()
    if not corps:
        flash("Écris ta réponse avant d'envoyer.", "danger")
        return redirect(url_for("qa.detail", qid=qid))
    reponse = ReponseUE(question_id=question.id, user_id=current_user.id, corps=corps)
    db.session.add(reponse)
    if current_user.id != question.user_id:
        notifier(question.user_id, "Nouvelle réponse à ta question 💬",
                 f"« {question.titre} » — un mentor t'a répondu dans l'entraide.",
                 url_for("qa.detail", qid=question.id))
    db.session.commit()
    flash("Réponse publiée, merci !", "success")
    return redirect(url_for("qa.detail", qid=qid))


@qa_bp.route("/qa/reponses/<int:rid>/accepter", methods=["POST"])
@login_required
def accepter(rid):
    reponse = db.get_or_404(ReponseUE, rid)
    question = reponse.question
    if question.user_id != current_user.id:
        abort(403)
    if reponse.user_id == current_user.id:
        flash("Tu ne peux pas valider ta propre réponse.", "danger")
        return redirect(url_for("qa.detail", qid=question.id))
    for r in question.reponses:
        r.acceptee = False
    reponse.acceptee = True
    question.statut = "resolue"
    notifier(reponse.user_id, "Réponse validée ✅",
             f"Ta réponse à « {question.titre} » a été validée : +points de réputation !",
             url_for("qa.detail", qid=question.id))
    db.session.commit()
    flash("Réponse validée ✅ — merci pour l'entraide !", "success")
    return redirect(url_for("qa.detail", qid=question.id))
