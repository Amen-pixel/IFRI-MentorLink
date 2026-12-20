"""
notifications_externes.py — Phase 5 : relais externes optionnels.

Canaux supportés, tous ACTIVÉS UNIQUEMENT si leurs variables
d'environnement sont renseignées dans Render (jamais de secret en dur) :

- E-mail, par ordre de priorité :
    1. Resend      : RESEND_API_KEY (+ EMAIL_FROM, défaut noreply@...)
    2. Brevo       : BREVO_API_KEY   (+ EMAIL_FROM)
    3. SMTP        : SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD,
                     SMTP_TLS (1 = STARTTLS, défaut 1)
- Telegram (bot) : TELEGRAM_BOT_TOKEN
    Liaison : l'étudiant envoie « /start <code> » au bot
    (code généré dans /parametres-notifications), le webhook
    /telegram/webhook rattache le chat_id au compte.
- WhatsApp (Cloud API Meta) : WHATSAPP_TOKEN + WHATSAPP_PHONE_ID
    Envoi au numéro de téléphone du compte (format +229...).

Principe de sécurité : si rien n'est configuré (démo, tests), les
fonctions retournent simplement False/None sans lever d'exception.
Les codes de vérification ne sont JAMAIS stockés en clair (hash SHA-256
salé avec SECRET_KEY), et ne sont affichés qu'en mode démo sans
fournisseur e-mail configuré.
"""
import hashlib
import json
import os
import secrets
import smtplib
import threading
import urllib.error
import urllib.request
from email.message import EmailMessage


def _env(nom, defaut=""):
    return (os.getenv(nom) or defaut).strip()


# ── Codes de vérification (e-mail + liaison Telegram) ──────────
def generer_code():
    """Code à 6 chiffres."""
    return str(100000 + secrets.randbelow(900000))


def hacher_code(code):
    secret = _env("SECRET_KEY", "dev-secret-mentorlink")
    return hashlib.sha256(f"{secret}:{code}".encode("utf-8")).hexdigest()


def etat_fournisseurs():
    """État booléen des canaux (aucun secret exposé) — page admin."""
    return {
        "email_resend": bool(_env("RESEND_API_KEY")),
        "email_brevo": bool(_env("BREVO_API_KEY")),
        "email_smtp": bool(_env("SMTP_HOST")),
        "email": bool(_env("RESEND_API_KEY") or _env("BREVO_API_KEY") or _env("SMTP_HOST")),
        "telegram": bool(_env("TELEGRAM_BOT_TOKEN")),
        "whatsapp": bool(_env("WHATSAPP_TOKEN") and _env("WHATSAPP_PHONE_ID")),
    }


def _post_json(url, payload, headers=None, timeout=12):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read().decode("utf-8", "ignore")[:500]


def _expediteur():
    return _env("EMAIL_FROM", "IFRI MentorLink <noreply@ifri-mentorlink.local>")


def _adresse_exp():
    v = _expediteur()
    return v.split("<")[-1].strip().strip(">") if "<" in v else v


# ── E-mail ─────────────────────────────────────────────────────
def envoyer_email(dest, sujet, corps_texte):
    """Essaie Resend, puis Brevo, puis SMTP. Retourne (ok, canal)."""
    if not dest:
        return False, None
    # 1) Resend
    if _env("RESEND_API_KEY"):
        try:
            _post_json(
                "https://api.resend.com/emails",
                {"from": _expediteur(), "to": [dest], "subject": sujet, "text": corps_texte},
                {"Authorization": f"Bearer {_env('RESEND_API_KEY')}"},
            )
            return True, "resend"
        except Exception as e:
            print("[email/resend] échec :", e)
    # 2) Brevo
    if _env("BREVO_API_KEY"):
        try:
            _post_json(
                "https://api.brevo.com/v3/smtp/email",
                {
                    "sender": {"email": _adresse_exp(), "name": "IFRI MentorLink"},
                    "to": [{"email": dest}],
                    "subject": sujet,
                    "textContent": corps_texte,
                },
                {"api-key": _env("BREVO_API_KEY")},
            )
            return True, "brevo"
        except Exception as e:
            print("[email/brevo] échec :", e)
    # 3) SMTP classique
    if _env("SMTP_HOST"):
        try:
            port = int(_env("SMTP_PORT", "587") or 587)
            msg = EmailMessage()
            msg["From"] = _expediteur()
            msg["To"] = dest
            msg["Subject"] = sujet
            msg.set_content(corps_texte)
            with smtplib.SMTP(_env("SMTP_HOST"), port, timeout=15) as serveur:
                if _env("SMTP_TLS", "1") == "1":
                    serveur.starttls()
                if _env("SMTP_USER"):
                    serveur.login(_env("SMTP_USER"), _env("SMTP_PASSWORD"))
                serveur.send_message(msg)
            return True, "smtp"
        except Exception as e:
            print("[email/smtp] échec :", e)
    return False, None


def envoyer_code_verification(email, code, prenom=""):
    """Envoie le code de vérification e-mail. Retourne le canal ou None."""
    sujet = "Ton code de vérification IFRI MentorLink"
    corps = (
        f"Bonjour {prenom},\n\n"
        "Voici ton code de vérification IFRI MentorLink :\n\n"
        f"    {code}\n\n"
        "Il est valable 30 minutes. Saisis-le dans l'application pour "
        "confirmer que cette adresse t'appartient.\n\n"
        "Si tu n'es pas à l'origine de cette inscription, ignore ce message."
    )
    ok, canal = envoyer_email(email, sujet, corps)
    return canal if ok else None


# ── Telegram ───────────────────────────────────────────────────
def envoyer_telegram(chat_id, texte):
    token = _env("TELEGRAM_BOT_TOKEN")
    if not token or not chat_id:
        return False
    try:
        _post_json(
            f"https://api.telegram.org/bot{token}/sendMessage",
            {"chat_id": chat_id, "text": texte[:4000]},
        )
        return True
    except Exception as e:
        print("[telegram] échec :", e)
        return False


# ── WhatsApp (Cloud API Meta) ──────────────────────────────────
def normaliser_numero(numero):
    """Numéro international sans « + » : 01… → 229…, 8 chiffres → 229…,
    et « +229 01… » (0 trunk après l'indicatif) → 229… sans le 0."""
    chiffres = "".join(c for c in (numero or "") if c.isdigit())
    if chiffres.startswith("229"):
        reste = chiffres[3:]
        if reste.startswith("0"):
            reste = reste[1:]
        if len(reste) == 9:
            return "229" + reste
        if len(chiffres) >= 11:
            return chiffres
    if len(chiffres) == 10 and chiffres.startswith("0"):
        return "229" + chiffres[1:]
    if len(chiffres) == 9:
        return "229" + chiffres
    if len(chiffres) == 8:
        return "229" + chiffres
    return chiffres


def envoyer_whatsapp(numero, texte, titre=None, corps=None):
    """Envoie un WhatsApp au numéro du compte.

    Deux modes Meta :
    - **Template** (recommandé, fonctionne à toute heure) si
      WHATSAPP_TEMPLATE_NAME est défini : le modèle doit avoir été créé
      et approuvé dans WhatsApp Manager avec deux variables
      {{1}} = titre, {{2}} = détail. Langue via WHATSAPP_TEMPLATE_LANG
      (défaut fr_FR).
    - **Texte libre** sinon : accepté uniquement dans la fenêtre de
      conversation de 24 h ouverte par le destinataire (pour les tests).
    """
    token = _env("WHATSAPP_TOKEN")
    phone_id = _env("WHATSAPP_PHONE_ID")
    dest = normaliser_numero(numero)
    if not token or not phone_id or not dest:
        return False
    nom_template = _env("WHATSAPP_TEMPLATE_NAME")
    if nom_template:
        parametres = [
            str(titre or texte)[:200],
            str(corps or "Consulte ton tableau de bord IFRI MentorLink pour les détails.")[:500],
        ]
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": dest,
            "type": "template",
            "template": {
                "name": nom_template,
                "language": {"code": _env("WHATSAPP_TEMPLATE_LANG", "fr_FR")},
                "components": [{
                    "type": "body",
                    "parameters": [{"type": "text", "text": p} for p in parametres],
                }],
            },
        }
    else:
        payload = {
            "messaging_product": "whatsapp",
            "to": dest,
            "type": "text",
            "text": {"body": texte[:4000]},
        }
    try:
        _post_json(
            f"https://graph.facebook.com/v21.0/{phone_id}/messages",
            payload,
            {"Authorization": f"Bearer {token}"},
        )
        return True
    except Exception as e:
        print("[whatsapp] échec :", e)
        return False


# ── Relais d'une notification interne ──────────────────────────
def _texte_notification(titre, corps, lien):
    site = _env("SITE_URL", "").rstrip("/")
    lignes = [titre]
    if corps:
        lignes.append(corps)
    if lien:
        lignes.append(f"\n{site}{lien}" if site and lien.startswith("/") else lien)
    return "\n".join(lignes)


def envoyer_depuis_snapshot(snapshot, titre, corps=None, lien=None):
    """Envoie sur les canaux activés par l'utilisateur. Retourne un
    dict canal -> booléen (False si canal non configuré/activé)."""
    texte = _texte_notification(titre, corps, lien)
    resultats = {"email": False, "telegram": False, "whatsapp": False}
    etat = etat_fournisseurs()
    if etat["email"] and snapshot.get("notif_email") and snapshot.get("email"):
        resultats["email"], _ = envoyer_email(snapshot["email"], titre, texte)
    if etat["telegram"] and snapshot.get("notif_telegram") and snapshot.get("telegram_chat_id"):
        resultats["telegram"] = envoyer_telegram(snapshot["telegram_chat_id"], texte)
    if etat["whatsapp"] and snapshot.get("notif_whatsapp") and snapshot.get("telephone"):
        resultats["whatsapp"] = envoyer_whatsapp(snapshot["telephone"], texte, titre, corps)
    return resultats


def planifier_envoi_externe(snapshot, titre, corps=None, lien=None):
    """Envoi en arrière-plan : la requête web n'attend jamais le réseau."""
    etat = etat_fournisseurs()
    utile = (
        (etat["email"] and snapshot.get("notif_email") and snapshot.get("email"))
        or (etat["telegram"] and snapshot.get("notif_telegram") and snapshot.get("telegram_chat_id"))
        or (etat["whatsapp"] and snapshot.get("notif_whatsapp") and snapshot.get("telephone"))
    )
    if not utile:
        return
    t = threading.Thread(
        target=_envoi_sur, args=(snapshot, titre, corps, lien), daemon=True
    )
    t.start()


def _envoi_sur(snapshot, titre, corps, lien):
    try:
        envoyer_depuis_snapshot(snapshot, titre, corps, lien)
    except Exception as e:
        print("[notif externe] échec silencieux :", e)
