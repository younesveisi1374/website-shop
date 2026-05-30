import logging
import os
import shutil
import secrets
from logging.handlers import RotatingFileHandler

from flask import Flask, render_template, session
from sqlalchemy.exc import OperationalError

from .blueprints import admin as admin_bp
from .blueprints import auth as auth_bp
from .blueprints import cart as cart_bp
from .blueprints import pages as pages_bp
from .blueprints import products as products_bp
from .extensions import csrf, db, migrate
from .models import Category, User
from .seed import ensure_seeded


BASE_DIR = os.path.dirname(os.path.abspath(os.path.join(__file__, os.pardir)))
DB_PATH = os.path.join(BASE_DIR, "shop.db")

SCHEMA_OK = False


def _setup_logging(app):
    app.logger.setLevel(logging.INFO)
    log_path = os.path.join(app.instance_path, "app.log")
    os.makedirs(app.instance_path, exist_ok=True)
    handler = RotatingFileHandler(log_path, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    handler.setFormatter(formatter)
    app.logger.addHandler(handler)


def _backup_and_reset_db(app):
    if os.path.exists(DB_PATH):
        backup_path = os.path.join(BASE_DIR, f"shop_legacy_{int(os.path.getmtime(DB_PATH))}.db")
        try:
            shutil.copy2(DB_PATH, backup_path)
        except Exception:
            backup_path = None
        try:
            os.remove(DB_PATH)
        except Exception:
            pass
        app.logger.warning("Database schema mismatch. Backup=%s", backup_path)


def create_app():
    app = Flask(__name__, template_folder=os.path.join(BASE_DIR, "templates"), static_folder=os.path.join(BASE_DIR, "static"))
    env_secret = (os.environ.get("SECRET_KEY") or "").strip()
    if env_secret:
        app.config["SECRET_KEY"] = env_secret
    else:
        app.config["SECRET_KEY"] = secrets.token_hex(32)
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{DB_PATH}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024

    _setup_logging(app)

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)

    app.register_blueprint(auth_bp.bp)
    app.register_blueprint(products_bp.bp)
    app.register_blueprint(cart_bp.bp)
    app.register_blueprint(pages_bp.bp)
    app.register_blueprint(admin_bp.bp)

    app.jinja_env.filters["toman"] = cart_bp.format_toman

    @app.context_processor
    def inject_globals():
        categories = Category.query.order_by(Category.created_at.asc()).all()
        return {
            "categories": categories,
            "user_logged_in": bool(session.get("user_id")),
            "username": session.get("username"),
            "admin_logged_in": bool(session.get("admin_id")),
            "cart_count": cart_bp.cart_count(),
        }

    @app.before_request
    def _ensure_seeded():
        global SCHEMA_OK
        try:
            ensure_seeded()
            if not SCHEMA_OK:
                db.session.query(User.role).limit(1).all()
                SCHEMA_OK = True
        except OperationalError:
            _backup_and_reset_db(app)
            ensure_seeded()
            SCHEMA_OK = False

    @app.errorhandler(404)
    def not_found(e):
        return render_template("error.html", title="یافت نشد", message="صفحه موردنظر پیدا نشد."), 404

    @app.errorhandler(500)
    def server_error(e):
        return render_template("error.html", title="خطا", message="خطای داخلی رخ داد. لطفاً دوباره تلاش کنید."), 500

    @app.errorhandler(413)
    def file_too_large(e):
        return (
            render_template(
                "error.html",
                title="حجم فایل زیاد است",
                message="حجم فایل آپلودی بیشتر از حد مجاز است.",
            ),
            413,
        )

    return app
