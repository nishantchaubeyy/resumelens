"""ResumeLens Flask application.

Run from the project root:
    flask --app backend.app run --debug
"""
import os
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, send_from_directory

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

from . import api, auth  # noqa: E402
from .models import db  # noqa: E402

FRONTEND = ROOT / "frontend"


def _default_db_uri() -> str:
    url = os.getenv("DATABASE_URL")
    if url:
        return url.replace("postgres://", "postgresql://", 1) if url.startswith("postgres://") else url
    if not os.getenv("VERCEL") and not os.getenv("VERCEL_ENV"):
        inst = ROOT / "instance"
        try:
            inst.mkdir(parents=True, exist_ok=True)
            probe = inst / ".write_test"
            probe.touch()
            probe.unlink()
            return f"sqlite:///{inst / 'resumelens.db'}"
        except OSError:
            pass
    tmp_dir = Path(tempfile.gettempdir())
    tmp_dir.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{tmp_dir / 'resumelens.db'}"


def create_app(test_config=None):
    app = Flask(__name__, static_folder=None)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY", "dev-only-change-me"),
        SQLALCHEMY_DATABASE_URI=(test_config or {}).get("SQLALCHEMY_DATABASE_URI") or _default_db_uri(),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAX_CONTENT_LENGTH=6 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        REMEMBER_COOKIE_SAMESITE="Lax",
        JSON_SORT_KEYS=False,
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    auth.login_manager.init_app(app)
    app.register_blueprint(auth.bp)
    app.register_blueprint(api.bp)

    with app.app_context():
        db.create_all()

    @app.get("/")
    def index():
        return send_from_directory(FRONTEND, "index.html")

    @app.errorhandler(404)
    def not_found(e):
        return jsonify(error="Not found."), 404

    @app.errorhandler(413)
    def too_large(e):
        return jsonify(error="File is over 5 MB."), 413

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, port=int(os.getenv("PORT", "5000")))
