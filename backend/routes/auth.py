from flask import Blueprint, request
from werkzeug.security import check_password_hash

from errors import ApiError, error
from extensions import db, limiter
from helpers import apply_profile, form_data, json_data, validate_profile
from models import User
from security import (
    current_user,
    end_session,
    hash_password,
    login_required,
    normalized_identifier_key,
    password_needs_rehash,
    start_session,
)
from storage import get_storage, save_photo

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def auth_response(user):
    start_session(user.id)
    return {"user": user.to_private()}


@bp.post("/register")
@limiter.limit("20 per hour")
@limiter.limit("5 per hour", key_func=normalized_identifier_key)
def register():
    photo = None
    try:
        data = form_data()
        email = str(data.get("email", "")).strip().lower()
        password = str(data.get("password", ""))
        if "@" not in email or len(email) > 120:
            raise ValueError("Enter a valid email.")
        if not 12 <= len(password) <= 128:
            raise ValueError("The password must have between 12 and 128 characters.")
        if User.query.filter_by(email=email).first():
            raise ValueError("This email is already registered.")
        profile = validate_profile(data)
        if "photo" not in request.files:
            raise ValueError("A profile photo is required.")
        photo = save_photo(request.files["photo"])
    except (ValueError, ApiError) as e:
        if isinstance(e, ApiError):
            return error(e.message, e.status, e.code)
        return error(str(e))

    try:
        user = User(email=email, password_hash=hash_password(password), photo=photo)
        apply_profile(user, profile)
        db.session.add(user)
        db.session.commit()
    except Exception:
        db.session.rollback()
        get_storage().delete(photo)
        raise
    return auth_response(user), 201


@bp.post("/login")
@limiter.limit("60 per minute")
@limiter.limit("10 per minute", key_func=normalized_identifier_key)
def login():
    data = json_data()
    email = str(data.get("email", "")).strip().lower()
    user = User.query.filter_by(email=email).first()
    if not user or not check_password_hash(user.password_hash, str(data.get("password", ""))):
        return error("Invalid email or password.", 401, "invalid_credentials")
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(str(data.get("password", "")))
        db.session.commit()
    return auth_response(user)


@bp.get("/session")
@login_required
def session_info():
    user = current_user()
    return {"user": user.to_private()}


@bp.get("/me")
@login_required
def me():
    return current_user().to_private()


@bp.post("/logout")
@login_required
def logout():
    end_session()
    return {"ok": True}
