"""
IFRI_MentorLink — Application principale Flask
"""
import os

from dotenv import load_dotenv
from flask import Flask, jsonify, make_response, request
from extensions import socketio, bcrypt

load_dotenv()


def ajouter_colonnes_manquantes(db):
    """Ajoute dans la base les colonnes présentes dans models.py mais absentes de la table
    (create_all() ne modifie jamais une table qui existe déjà)."""
    from sqlalchemy import inspect, text
    try:
        insp = inspect(db.engine)
        for table in db.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            existantes = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in existantes:
                    continue
                sql = f"ALTER TABLE {table.name} ADD COLUMN {col.name} " \
                      f"{col.type.compile(dialect=db.engine.dialect)} NULL"
                if col.default is not None and getattr(col.default, "is_scalar", False):
                    val = col.default.arg
                    # PostgreSQL exige TRUE/FALSE pour les booléens (pas 0/1)
                    if isinstance(val, bool):
                        sql += f" DEFAULT {'TRUE' if val else 'FALSE'}"
                    else:
                        sql += f" DEFAULT {repr(val)}"
                db.session.execute(text(sql))
                print(f"[migration] colonne ajoutée : {table.name}.{col.name}")
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print("[migration] ignorée :", e)


def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"]                     = os.getenv("SECRET_KEY", "dev-secret")
    app.config["MAX_CONTENT_LENGTH"]             = 25 * 1024 * 1024  # uploads ≤ 25 Mo (Phase 5)
    database_url = os.getenv("DATABASE_URL") or os.getenv("DB_URL") or ""
    # Render/Neon fournissent souvent postgres:// ; SQLAlchemy exige postgresql://.
    # On force explicitement le dialecte psycopg2 : psycopg v3 est incompatible
    # avec eventlet.monkey_patch() sur le Python 3.11 de Render
    # (TypeError: type 'Queue' is not subscriptable au démarrage).
    if database_url.startswith("postgres://"):
        database_url = "postgresql+psycopg2://" + database_url[len("postgres://"):]
    elif database_url.startswith("postgresql://"):
        database_url = "postgresql+psycopg2://" + database_url[len("postgresql://"):]
    app.config["SQLALCHEMY_DATABASE_URI"]        = database_url
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        # Évite les requêtes préparées problématiques avec les poolers PostgreSQL.
        "connect_args": {},
        "pool_pre_ping": True,
    }
    if database_url.startswith(("postgresql+psycopg2://", "postgresql://", "postgres://")):
        # psycopg2 n'utilise pas de requêtes préparées côté serveur par défaut :
        # aucun réglage spécial nécessaire pour le pooler Neon/PgBouncer.
        app.config["SQLALCHEMY_ENGINE_OPTIONS"]["connect_args"] = {}




    @app.get("/health")
    def health():
        return jsonify({"status": "ok", "service": "ifri-mentorlink"})

    @app.after_request
    def pwa_cache_headers(response):
        # Le service worker et le manifest ne doivent pas rester en cache navigateur.
        path = request.path or ""
        if path.endswith("/sw.js") or path == "/sw.js":
            response.headers["Cache-Control"] = "public, max-age=0, must-revalidate"
            response.headers["Service-Worker-Allowed"] = "/"
        if path.endswith("manifest.webmanifest"):
            response.headers["Cache-Control"] = "public, max-age=3600"
        return response

    from models import db, login_manager
    db.init_app(app)
    login_manager.init_app(app)
    bcrypt.init_app(app)
    socketio.init_app(app, cors_allowed_origins="*")

    from storage import photo_url, url_livraison
    app.jinja_env.globals["photo_url"] = photo_url
    app.jinja_env.globals["url_livraison"] = url_livraison

    def _fichier_local_existe(url):
        """True si le lien pointe vers un fichier encore présent.
        Les URL distantes (R2/Cloudinary) sont présumées valides ; pour un
        ancien fichier local perdu au redéploiement, on affiche alors une
        carte « indisponible » plutôt qu'un lien mort (page d'erreur)."""
        if not url:
            return False
        if url.startswith(("http://", "https://")):
            return True
        if url.startswith("/static/"):
            chemin = os.path.join(app.static_folder, url[len("/static/"):])
            return os.path.exists(chemin)
        return True

    app.jinja_env.globals["fichier_local_existe"] = _fichier_local_existe

    # Anti-spam / protection force brute : compteur mémoire simple par IP
    # sur les formulaires sensibles (connexion, inscription).
    # En production multi-instance, préférer Redis ; ici 1 worker suffit.
    # Phase 5 : les notifications externes (e-mail Resend/Brevo/SMTP,
    # Telegram, WhatsApp) sont configurées par variables d'environnement
    # — voir notifications_externes.py. Sans fournisseur, seules les
    # notifications internes du tableau de bord sont émises.
    import time as _time
    from collections import defaultdict, deque
    _hits = defaultdict(deque)
    _limits = {"/connexion": (10, 300), "/inscription": (10, 3600),
               "/verifier-email": (20, 600), "/parametres-notifications": (30, 600)}

    @app.before_request
    def _rate_limit():
        if request.method != "POST":
            return None
        cfg = _limits.get(request.path)
        if not cfg:
            return None
        limit, window = cfg
        key = (request.remote_addr or "?", request.path)
        now = _time.time()
        dq = _hits[key]
        while dq and dq[0] < now - window:
            dq.popleft()
        if len(dq) >= limit:
            return jsonify({"error": "Trop de tentatives. Réessaie plus tard."}), 429
        dq.append(now)
        return None

    login_manager.login_view    = "auth.login"
    login_message = "Veuillez vous connecter."

    from routes.auth       import auth_bp
    from routes.profil     import profil_bp
    from routes.matching   import matching_bp
    from routes.messages   import messages_bp
    from routes.ressources import ressources_bp
    from routes.seances    import seances_bp
    from routes.admin      import admin_bp
    from routes.parcours   import parcours_bp
    from routes.qa         import qa_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(profil_bp)
    app.register_blueprint(matching_bp)
    app.register_blueprint(messages_bp)
    app.register_blueprint(ressources_bp)
    app.register_blueprint(seances_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(parcours_bp)
    app.register_blueprint(qa_bp)

    from routes.seances import lien_google_calendar as _lien_google
    app.jinja_env.globals["lien_google_calendar"] = _lien_google

    # Rappels automatiques 1h avant les séances (boucle d'arrière-plan en prod)
    if os.getenv("SEANCE_RAPPELS_LOOP") == "1":
        from routes.seances import demarrer_boucle_rappels
        demarrer_boucle_rappels(app)

    with app.app_context():
        # Crée les tables manquantes (Phase 1 : ressources_ue, seances_tutorat,
        # notifications) puis complète les tables existantes (users.role, etc.)
        db.create_all()
        ajouter_colonnes_manquantes(db)
        # Filet de sécurité explicite pour les colonnes Phase 1 sur users
        # (les Enum PostgreSQL ne sont pas gérés par l'ajout générique ci-dessus)
        try:
            from sqlalchemy import text as _text
            for _col, _ddl in [
                ("role", "VARCHAR(20) DEFAULT 'etudiant'"),
                ("mentor_certifie", "BOOLEAN DEFAULT FALSE"),
                ("certifie_le", "TIMESTAMP"),
                ("certifie_par", "INTEGER"),
                ("matricule", "VARCHAR(30)"),
                # Phase 5 : vérification e-mail + notifications externes
                ("email_verifie", "BOOLEAN DEFAULT FALSE"),
                ("code_verif_hash", "VARCHAR(255)"),
                ("code_verif_expire", "TIMESTAMP"),
                ("telegram_chat_id", "VARCHAR(50)"),
                ("telegram_code_hash", "VARCHAR(255)"),
                ("notif_email", "BOOLEAN DEFAULT TRUE"),
                ("notif_whatsapp", "BOOLEAN DEFAULT FALSE"),
                ("notif_telegram", "BOOLEAN DEFAULT FALSE"),
            ]:
                db.session.execute(_text(f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {_col} {_ddl}"))
            db.session.commit()
        except Exception as _e:
            db.session.rollback()
            print("[migration] colonnes users ignorées :", _e)
        db.create_all()

        # Remplit la liste des compétences si la table est vide
        from models import Competence
        if Competence.query.count() == 0:
            competences = [
                ("Python", "Programmation"), ("Java", "Programmation"),
                ("C/C++", "Programmation"), ("JavaScript", "Programmation"),
                ("PHP", "Programmation"), ("HTML/CSS", "Web"),
                ("React", "Web"), ("Flask/Django", "Web"), ("Node.js", "Web"),
                ("SQL/MySQL", "Bases de données"), ("PostgreSQL", "Bases de données"),
                ("MongoDB", "Bases de données"), ("Algèbre linéaire", "Mathématiques"),
                ("Probabilités", "Mathématiques"), ("Équations différentielles", "Mathématiques"),
                ("Linux/Unix", "Systèmes"), ("Réseaux", "Systèmes"),
                ("Arduino/IoT", "Systèmes"), ("Machine Learning", "Intelligence Artificielle"),
                ("Deep Learning", "Intelligence Artificielle"),
                ("Traitement d'images", "Intelligence Artificielle"),
            ]
            for nom, cat in competences:
                db.session.add(Competence(nom=nom, categorie=cat))
            db.session.commit()

        # Bootstrap admin : définir BOOTSTRAP_ADMIN_EMAIL=<email déjà inscrit>
        # dans l'environnement Render pour promouvoir ce compte en administrateur.
        _admin_email = (os.getenv("BOOTSTRAP_ADMIN_EMAIL") or "").strip().lower()
        if _admin_email:
            _u = User.query.filter_by(email=_admin_email).first()
            if _u and _u.role != "admin":
                _u.role = "admin"
                db.session.commit()
                print(f"[bootstrap] administrateur activé : {_admin_email}")

        # Comptes de démonstration IFRI (créés/met à jour à chaque démarrage
        # tant que DEMO_ACCOUNTS=1 — valeur par défaut en développement,
        # mettre DEMO_ACCOUNTS=0 en production publique définitive).
        if os.getenv("DEMO_ACCOUNTS", "1") == "1":
            from models import User as _User
            _demo = [
                # email, téléphone, prénom, nom, filière, niveau, rôle, certifié, mot de passe
                ("admin@ifri-mentorlink.local", "0199000001", "Admin", "IFRI", "GL", "M2", "admin", True, "Admin123!"),
                ("moderateur@ifri-mentorlink.local", "0199000002", "Modérateur", "IFRI", "SI", "M1", "moderateur", False, "Modo123!"),
                ("mentor.certifie@ifri-mentorlink.local", "0199000003", "Awa", "Koné", "GL", "L3", "mentor_certifie", True, "Mentor123!"),
            ]
            for _email, _tel, _prenom, _nom, _filiere, _niveau, _role, _certif, _pwd in _demo:
                _u = _User.query.filter_by(email=_email).first()
                if not _u:
                    _u = _User(nom=_nom, prenom=_prenom, email=_email, telephone=_tel,
                               mot_de_passe=bcrypt.generate_password_hash(_pwd).decode("utf-8"),
                               filiere=_filiere, niveau=_niveau, bio="Compte de démonstration IFRI MentorLink")
                    db.session.add(_u)
                    db.session.flush()
                    print(f"[demo] compte créé : {_email} ({_role})")
                _u.role = _role
                _u.mentor_certifie = bool(_certif)
                _u.actif = True
                _u.email_verifie = True  # comptes démo : pas de code à saisir
                _u.notif_email = True
            db.session.commit()

    return app


if __name__ == "__main__":
    app = create_app()
    socketio.run(app, debug=True, host="0.0.0.0", port=8001)
