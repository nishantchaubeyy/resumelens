"""Email + password accounts with Flask-Login session cookies."""
import re

from flask import Blueprint, jsonify, request
from flask_login import LoginManager, current_user, login_required, login_user, logout_user

from .models import User, db

bp = Blueprint("auth", __name__, url_prefix="/api/auth")
login_manager = LoginManager()


@login_manager.user_loader
def load_user(uid):
    try:
        return db.session.get(User, int(uid))
    except (TypeError, ValueError):
        return None


@login_manager.unauthorized_handler
def unauthorized():
    return jsonify(error="Please log in."), 401


def _err(msg, code=400):
    return jsonify(error=msg), code


@bp.post("/register")
def register():
    d = request.get_json(silent=True) or {}
    name, email, pw = (d.get("name") or "").strip(), (d.get("email") or "").strip().lower(), d.get("password") or ""
    if not name or len(name) > 120:
        return _err("Enter your name.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return _err("Enter a valid email address.")
    if len(pw) < 8:
        return _err("Use a password of at least 8 characters.")
    if User.query.filter_by(email=email).first():
        return _err("An account with this email already exists. Log in instead.", 409)
    u = User(name=name, email=email)
    u.set_password(pw)
    db.session.add(u)
    db.session.commit()
    login_user(u, remember=True)
    return jsonify(user=u.to_dict()), 201


@bp.post("/login")
def login():
    d = request.get_json(silent=True) or {}
    u = User.query.filter_by(email=(d.get("email") or "").strip().lower()).first()
    if not u or not u.check_password(d.get("password") or ""):
        return _err("Email or password is incorrect.", 401)
    login_user(u, remember=True)
    return jsonify(user=u.to_dict())


@bp.post("/logout")
@login_required
def logout():
    logout_user()
    return jsonify(ok=True)


@bp.get("/me")
def me():
    return jsonify(user=current_user.to_dict() if current_user.is_authenticated else None)
