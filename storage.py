"""
storage.py — Stockage des fichiers (photos de profil, ressources UE,
pièces jointes du chat).

Phase 5 — ordre de repli, sans jamais casser l'application :
1. Cloudflare R2 (S3-compatible) si R2_* est configuré dans Render :
   R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET,
   et R2_PUBLIC_URL (domaine public du bucket, optionnel mais
   recommandé pour des URLs propres).
2. Cloudinary si CLOUDINARY_URL / CLOUDINARY_* est configuré
   (comportement historique).
3. Disque local static/uploads/ (démo/tests ; sur Render les fichiers
   locaux sont perdus à chaque redéploiement — d'où R2 en production).
"""
import io
import os
import re
import urllib.error
import urllib.request

from flask import current_app, url_for

TAILLE_MAX = 25 * 1024 * 1024  # 25 Mo, aligné sur MAX_CONTENT_LENGTH


def r2_configure():
    return bool(
        os.getenv("R2_ACCESS_KEY_ID")
        and os.getenv("R2_SECRET_ACCESS_KEY")
        and os.getenv("R2_BUCKET")
        and (os.getenv("R2_ACCOUNT_ID") or os.getenv("R2_ENDPOINT_URL"))
    )


def _endpoint_r2():
    if os.getenv("R2_ENDPOINT_URL"):
        return os.getenv("R2_ENDPOINT_URL").rstrip("/")
    return f"https://{os.getenv('R2_ACCOUNT_ID')}.r2.cloudflarestorage.com"


def _url_r2(cle):
    public = (os.getenv("R2_PUBLIC_URL") or "").rstrip("/")
    if public:
        return f"{public}/{cle}"
    return f"{_endpoint_r2()}/{os.getenv('R2_BUCKET')}/{cle}"


def _envoyer_r2(contenu, cle, content_type=None):
    import boto3  # import paresseux : le repli local marche sans boto3

    client = boto3.client(
        "s3",
        endpoint_url=_endpoint_r2(),
        aws_access_key_id=os.getenv("R2_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("R2_SECRET_ACCESS_KEY"),
        region_name=os.getenv("R2_REGION", "auto"),
    )
    kwargs = {
        "Bucket": os.getenv("R2_BUCKET"),
        "Key": cle,
        "Body": contenu,
    }
    if content_type:
        kwargs["ContentType"] = content_type
    client.put_object(**kwargs)
    return _url_r2(cle)


def _cloudinary_configure():
    return bool(
        os.getenv("CLOUDINARY_URL")
        or (os.getenv("CLOUDINARY_CLOUD_NAME") and os.getenv("CLOUDINARY_API_KEY"))
    )


def _url_ok(url, timeout=12):
    """Vérifie qu'une URL de livraison répond réellement (HTTP 200).
    Indispensable : Cloudinary accepte l'upload des PDF/ZIP mais refuse
    ensuite la livraison (401 « deny or ACL failure », types restreints
    par défaut). Sans ce contrôle, on stockerait un lien mort."""
    if not url:
        return False
    try:
        req = urllib.request.Request(
            url,
            headers={"Range": "bytes=0-2047", "User-Agent": "IFRI-MentorLink/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read(4096)
            # 206 = réponse partielle (Range respecté, ex. PDF Cloudinary) : valide aussi
            return resp.status in (200, 206)
    except Exception:
        return False


def _url_signee(public_id, rtype, ext, version=None):
    """URL signée Cloudinary (contourne les restrictions ACL/livraison)."""
    from cloudinary.utils import cloudinary_url

    kwargs = {
        "resource_type": rtype,
        "secure": True,
        "sign_url": True,  # paramètre du SDK (pas « signed »)
    }
    if ext:
        kwargs["format"] = ext
    if version:
        kwargs["version"] = version
    sortie = cloudinary_url(public_id, **kwargs)
    return sortie[0] if isinstance(sortie, tuple) else sortie


_CLOUDINARY_RE = re.compile(
    r"^(https://res\.cloudinary\.com/[^/]+/(?:image|raw|video)/upload/)"
    r"(?:s--[^/]+/)?(?:v(\d+)/)?(.+)$"
)


def url_livraison(url):
    """URL de téléchargement effective pour un fichier Cloudinary.

    Pour les PDF/ZIP dont la livraison directe est refusée (401), on
    régénère une URL signée à la volée — cela répare aussi les anciens
    fichiers déjà stockés avec une URL classique bloquée. Les autres
    URLs sont inchangées. Le secret reste côté serveur (variable
    d'environnement), jamais exposé dans les pages.
    """
    if not url or "res.cloudinary.com" not in url or "s--" in url:
        return url
    m = _CLOUDINARY_RE.match(url.split("?")[0])
    if not m:
        return url
    reste = m.group(3)
    if "." not in reste:
        return url
    public_id, ext = reste.rsplit(".", 1)
    if ext.lower() not in ("pdf", "zip"):
        return url
    rtype = "raw" if "/raw/" in url else "image"
    try:
        return _url_signee(public_id, rtype, ext.lower(), m.group(2)) or url
    except Exception:
        return url


def _envoyer_cloudinary(contenu, nom_public, dossier="mentorlink", ext=""):
    import cloudinary
    import cloudinary.uploader

    if os.getenv("CLOUDINARY_URL") and not os.getenv("CLOUDINARY_CLOUD_NAME"):
        # CLOUDINARY_URL est parsé automatiquement par le SDK.
        pass
    ext = (ext or "").lower().lstrip(".")
    # Type Cloudinary explicite : sans lui, un PDF/txt envoyé en « auto »
    # part en raw SANS extension dans l'URL (.../doc-test) et le lien de
    # téléchargement tombe sur une page d'erreur ou un fichier sans nom.
    if ext in {"png", "jpg", "jpeg", "gif", "webp"}:
        rtype = "image"
    elif ext in {"pdf", "doc", "docx", "txt", "md", "zip", "rar"}:
        rtype = "raw"
    else:
        rtype = "auto"
    kwargs = {
        "public_id": nom_public,
        "folder": dossier,
        "overwrite": True,
        "resource_type": rtype,
    }
    if ext:
        # format= force l'extension dans secure_url (…/doc-test.pdf),
        # indispensable pour que le navigateur ouvre/télécharge au bon format.
        kwargs["format"] = ext
    resultat = cloudinary.uploader.upload(io.BytesIO(contenu), **kwargs)
    url = resultat["secure_url"]
    if _url_ok(url):
        return url
    # Livraison refusée (401 PDF/ZIP par défaut) : on tente l'URL signée.
    try:
        signee = _url_signee(
            resultat.get("public_id"), rtype, ext, resultat.get("version")
        )
        if signee and _url_ok(signee):
            return signee
    except Exception as e:
        print("[storage] URL signée impossible :", e)
    raise RuntimeError(
        "Cloudinary refuse la livraison de ce fichier "
        f"(type {ext or 'inconnu'}). Active « PDF and ZIP delivery » "
        "dans Cloudinary → Settings → Security, ou configure R2."
    )


def _envoyer_local(contenu, sous_dossier, nom_fichier):
    dossier = os.path.join(current_app.root_path, "static", "uploads", sous_dossier)
    os.makedirs(dossier, exist_ok=True)
    with open(os.path.join(dossier, nom_fichier), "wb") as f:
        f.write(contenu)
    return url_for("static", filename=f"uploads/{sous_dossier}/{nom_fichier}")


def _lire(fichier):
    """Lit les octets d'un FileStorage en restaurant la position."""
    pos = None
    try:
        pos = fichier.stream.tell()
    except Exception:
        pass
    contenu = fichier.read()
    try:
        if pos is not None:
            fichier.stream.seek(pos)
    except Exception:
        pass
    return contenu


def envoyer_fichier(fichier, dossier, nom_fichier):
    """Stocke un fichier joint et retourne son URL https (ou locale).

    nom_fichier doit déjà être sécurisé (secure_filename côté route).
    """
    contenu = _lire(fichier)
    if len(contenu) > TAILLE_MAX:
        raise ValueError("Fichier trop volumineux (25 Mo maximum).")
    cle = f"{dossier}/{nom_fichier}"
    if r2_configure():
        try:
            return _envoyer_r2(contenu, cle, getattr(fichier, "content_type", None))
        except Exception as e:
            print("[storage] R2 en échec, repli :", e)
    if _cloudinary_configure():
        try:
            nom_public, ext = os.path.splitext(nom_fichier)
            return _envoyer_cloudinary(contenu, nom_public, dossier, ext)
        except Exception as e:
            print("[storage] Cloudinary en échec, repli local :", e)
    return _envoyer_local(contenu, dossier, nom_fichier)


def envoyer_image(fichier, nom):
    """Photo de profil : même chaîne de repli, extension conservée."""
    ext = ""
    filename = getattr(fichier, "filename", "") or ""
    if "." in filename:
        ext = "." + filename.rsplit(".", 1)[-1].lower()
        if len(ext) > 6:
            ext = ""
    nom_fichier = nom + ext
    return envoyer_fichier(fichier, "avatars", nom_fichier)


def photo_url(photo):
    """Adresse d'une photo : URL distante (R2/Cloudinary) ou ancien fichier local."""
    if not photo:
        return ""
    if photo.startswith("http"):
        return photo
    return url_for("static", filename="uploads/" + photo)
