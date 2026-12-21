"""
routes/messages.py — Messagerie instantanée (Flask-SocketIO)
"""
import os
import time as _time
from datetime import timedelta
from flask import Blueprint, render_template, redirect, url_for, request, jsonify, current_app, make_response
from flask_login import login_required, current_user
from flask_socketio import emit, join_room
from werkzeug.utils import secure_filename
from models import db, User, Conversation, Message, heure_benin
from extensions import socketio
from storage import envoyer_fichier, TAILLE_MAX

EXT_AUTORISEES_MSG = {"png", "jpg", "jpeg", "gif", "webp", "pdf", "doc", "docx", "zip", "rar", "txt", "md",
                      "mp3", "wav", "ogg", "m4a", "webm"}  # + audio (messages vocaux)

messages_bp = Blueprint("messages", __name__)


# ── Helpers ──────────────────────────────────────────────────

def formater_date_badge(dt):
    """Retourne 'Aujourd\'hui', 'Hier' ou la date 'JJ/MM/AAAA'."""
    if not dt:
        return ""
    aujourdhui = heure_benin().date()
    date_msg = dt.date()
    if date_msg == aujourdhui:
        return "Aujourd'hui"
    elif date_msg == aujourdhui - timedelta(days=1):
        return "Hier"
    else:
        return date_msg.strftime("%d/%m/%Y")


def get_or_create_conversation(user1_id: int, user2_id: int) -> Conversation:
    """Retourne la conversation existante ou en crée une nouvelle."""
    conv = Conversation.query.filter(
        ((Conversation.user1_id == user1_id) & (Conversation.user2_id == user2_id)) |
        ((Conversation.user1_id == user2_id) & (Conversation.user2_id == user1_id))
    ).first()

    if not conv:
        conv = Conversation(user1_id=user1_id, user2_id=user2_id)
        db.session.add(conv)
        db.session.commit()
    return conv


def room_id(conv_id: int) -> str:
    return f"conv_{conv_id}"


# ── Routes HTTP ───────────────────────────────────────────────

@messages_bp.route("/messages")
@login_required
def liste():
    """Liste toutes les conversations triées par le plus récent message (style WhatsApp)."""
    convs = Conversation.query.filter(
        (Conversation.user1_id == current_user.id) |
        (Conversation.user2_id == current_user.id)
    ).all()

    conversations = []
    for conv in convs:
        interlocuteur = conv.user2 if conv.user1_id == current_user.id else conv.user1
        
        # Récupération directe du VRAI dernier message par son ID le plus récent
        dernier_msg = Message.query.filter_by(conversation_id=conv.id).order_by(Message.id.desc()).first()
        
        nb_non_lus = conv.messages.filter_by(
            lu=False
        ).filter(Message.expediteur_id != current_user.id).count()

        conversations.append({
            "conv": conv,
            "interlocuteur": interlocuteur,
            "dernier_msg": dernier_msg,
            "non_lus": nb_non_lus,
        })

    # Tri strict par l'ID du dernier message (le dernier message envoyé a l'ID le plus élevé)
    conversations.sort(
        key=lambda c: c["dernier_msg"].id if c["dernier_msg"] else 0,
        reverse=True
    )

    response = make_response(render_template("messages.html", conversations=conversations))
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


@messages_bp.route('/conversation', methods=['GET', 'POST'])
@messages_bp.route('/conversation/<int:user_id>', methods=['GET', 'POST'])
@login_required
def ouvrir_conversation(user_id=None):
    """Ouvre ou crée une conversation avec un autre utilisateur."""
    if user_id is None:
        user_id = request.args.get('user_id', type=int)

    if not user_id:
        return redirect(url_for('messages.liste'))

    interlocuteur = db.get_or_404(User, user_id)
    conv = get_or_create_conversation(current_user.id, interlocuteur.id)

    nb_lus = Message.query.filter_by(conversation_id=conv.id, lu=False, expediteur_id=interlocuteur.id).update(
        {"lu": True, "delivered": True}, synchronize_session=False)
    db.session.commit()
    if nb_lus:
        # Accusés WhatsApp : traits bleus chez l'expéditeur en ligne
        socketio.emit("messages_lus",
                      {"conv_id": conv.id, "par_user_id": current_user.id},
                      to=f"user_{interlocuteur.id}")

    historique = conv.messages.order_by(Message.date_envoi.asc()).all()

    return render_template(
        "conversation.html",
        interlocuteur=interlocuteur,
        conv=conv,
        historique=historique,
        formater_date_badge=formater_date_badge
    )


@messages_bp.route('/upload_fichier', methods=['POST'])
@login_required
def upload_fichier():
    """Réceptionne et enregistre les fichiers joints."""
    if 'fichier' not in request.files:
        return jsonify({'error': 'Aucun fichier fourni'}), 400
    
    file = request.files['fichier']
    if file.filename == '':
        return jsonify({'error': 'Nom de fichier vide'}), 400

    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in EXT_AUTORISEES_MSG:
        return jsonify({'error': 'Format non autorisé'}), 400
    if file.content_length and file.content_length > TAILLE_MAX:
        return jsonify({'error': 'Fichier trop volumineux (25 Mo maximum)'}), 413

    # Préfixe horodatage : deux « doc.pdf » ne s'écrasent plus mutuellement.
    # L'affichage dans la bulle retire ce préfixe (voir conversation.html).
    filename = secure_filename(f"m{int(_time.time())}_{file.filename}")
    try:
        # Phase 5 : R2 si configuré, sinon Cloudinary, sinon local
        file_url = envoyer_fichier(file, "messages", filename)
    except ValueError as e:
        return jsonify({'error': str(e)}), 413
    except Exception as e:
        return jsonify({'error': f"Envoi impossible : {e}"}), 500
    return jsonify({'url': file_url})


# ── Événements SocketIO ───────────────────────────────────────
# Présence en mémoire (1 worker) pour les accusés façon WhatsApp :
#   ✓       envoyé (persisté sur le serveur)
#   ✓✓      reçu : le destinataire est connecté (socket actif)
#   ✓✓ bleu lu : le destinataire a ouvert la conversation (Message.lu)
_EN_LIGNE = {}


def _est_en_ligne(user_id):
    return bool(_EN_LIGNE.get(user_id))


def _marquer_livres(conv_id, lecteur_id):
    """Passe delivered=True pour les messages de l'autre, non encore reçus."""
    n = (Message.query
         .filter_by(conversation_id=conv_id, delivered=False)
         .filter(Message.expediteur_id != lecteur_id)
         .update({"delivered": True}, synchronize_session=False))
    if n:
        db.session.commit()
    return n or 0


def _notifier_statut(conv, evenement, par_user_id):
    autre = conv.user2_id if conv.user1_id == par_user_id else conv.user1_id
    socketio.emit(evenement,
                  {"conv_id": conv.id, "par_user_id": par_user_id},
                  to=f"user_{autre}")


@socketio.on("connect")
def on_connect():
    """Associe automatiquement le socket connecté au canal personnel de l'utilisateur."""
    if current_user.is_authenticated:
        user_room = f"user_{current_user.id}"
        join_room(user_room)
        _EN_LIGNE.setdefault(current_user.id, set()).add(request.sid)
        # À l'arrivée, ses messages en attente lui sont « livrés » (2e trait)
        try:
            convs = Conversation.query.filter(
                (Conversation.user1_id == current_user.id)
                | (Conversation.user2_id == current_user.id)).all()
            for conv in convs:
                if _marquer_livres(conv.id, current_user.id):
                    _notifier_statut(conv, "messages_livres", current_user.id)
        except Exception as e:
            db.session.rollback()
            print("[accuses] livraison à la connexion ignorée :", e)


@socketio.on("disconnect")
def on_disconnect():
    sid = getattr(request, "sid", None)
    for uid in list(_EN_LIGNE):
        _EN_LIGNE[uid].discard(sid)
        if not _EN_LIGNE[uid]:
            del _EN_LIGNE[uid]


@socketio.on("rejoindre")
def on_rejoindre(data):
    """Le client rejoint la room d'une conversation spécifique.
    Phase 5 (sécurité) : seuls les deux participants peuvent écouter."""
    if not current_user.is_authenticated:
        return
    try:
        conv = db.session.get(Conversation, int(data["conv_id"]))
    except Exception:
        return
    if conv is None or current_user.id not in (conv.user1_id, conv.user2_id):
        return
    join_room(room_id(conv.id))
    # Il est dans la conversation : les messages reçus sont livrés (✓✓)
    if _marquer_livres(conv.id, current_user.id):
        _notifier_statut(conv, "messages_livres", current_user.id)


@socketio.on("message_vu")
def on_message_vu(data):
    """Le destinataire regarde la conversation ouverte : ses messages
    reçus passent en « lu » (traits bleus chez l'expéditeur, en direct)."""
    if not current_user.is_authenticated:
        return
    try:
        conv = db.session.get(Conversation, int(data["conv_id"]))
    except Exception:
        return
    if conv is None or current_user.id not in (conv.user1_id, conv.user2_id):
        return
    n = (Message.query
         .filter_by(conversation_id=conv.id, lu=False)
         .filter(Message.expediteur_id != current_user.id)
         .update({"lu": True, "delivered": True}, synchronize_session=False))
    if n:
        db.session.commit()
        _notifier_statut(conv, "messages_lus", current_user.id)


@socketio.on("envoyer_message")
def on_message(data):
    """Reçoit un message du client, le persiste, et le diffuse aux participants."""
    try:
        conv_id_int = int(data["conv_id"])
        conv = db.session.get(Conversation, conv_id_int)
        
        if conv is None or current_user.id not in (conv.user1_id, conv.user2_id):
            return

        contenu = data.get("contenu", "").strip()
        fichier_url = data.get("fichier_url")

        if not contenu and not fichier_url:
            return

        maintenant = heure_benin()
        autre_id = conv.user2_id if conv.user1_id == current_user.id else conv.user1_id
        # Reçu (✓✓) si le destinataire est en ligne dès l'envoi
        livre = _est_en_ligne(autre_id)

        msg = Message(
            conversation_id=conv.id,
            expediteur_id=current_user.id,
            contenu=contenu,
            fichier_url=fichier_url,
            delivered=livre,
            date_envoi=maintenant
        )
        db.session.add(msg)
        db.session.commit()

        # Diffusion du message dans le chat
        emit("nouveau_message", {
            "id":            msg.id,
            "contenu":       msg.contenu,
            "fichier_url":   msg.fichier_url,
            "expediteur_id": msg.expediteur_id,
            "delivered":     bool(livre),
            "lu":            False,
            "prenom":        current_user.prenom,
            "nom":           current_user.nom,
            "date_envoi":    msg.date_envoi.strftime("%H:%M"),
        }, room=room_id(conv.id))

        # Mise à jour en temps réel des listes de conversations
        aperçu_msg = contenu if contenu else "📄 Fichier joint"
        payload_liste = {
            "conv_id":       conv.id,
            "dernier_msg":   aperçu_msg,
            "date_envoi":    msg.date_envoi.strftime("%H:%M"),
            "expediteur_id": msg.expediteur_id
        }

        emit("update_conv_list", payload_liste, room=f"user_{conv.user1_id}")
        emit("update_conv_list", payload_liste, room=f"user_{conv.user2_id}")

    except Exception as e:
        print(f"🔴 [DEBUG SOCKET] ERREUR : {str(e)}")
