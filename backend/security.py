import hmac
import json
import secrets
from functools import wraps

from flask import current_app, g, request, session
from werkzeug.security import generate_password_hash

from errors import ApiError, new_request_id
from extensions import db

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_EXEMPT_ENDPOINTS = {"auth.login", "auth.register"}
PASSWORD_METHOD = "scrypt:32768:8:1"


def current_user_id():
    value = session.get("user_id")
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        session.clear()
        return None


def current_user():
    from models import User

    user_id = current_user_id()
    return db.session.get(User, user_id) if user_id else None


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if not user:
            session.clear()
            raise ApiError("Authentication required.", 401, "authentication_required")
        g.current_user = user
        return view(*args, **kwargs)

    return wrapped


def start_session(user_id):
    session.clear()
    session["_rotate_session"] = secrets.token_hex(16)
    current_app.session_interface.regenerate(session)
    session.clear()
    session["user_id"] = int(user_id)
    session["csrf_token"] = secrets.token_urlsafe(32)
    session.permanent = True


def end_session():
    session.clear()


def csrf_token():
    token = session.get("csrf_token")
    if current_user_id() and not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def initialize_request_security():
    g.request_id = request.headers.get("X-Request-ID", "")[:64] or new_request_id()
    if request.method in SAFE_METHODS or request.endpoint in CSRF_EXEMPT_ENDPOINTS:
        return
    expected = session.get("csrf_token")
    if not expected:
        if current_user_id():
            raise ApiError("Invalid or missing CSRF token.", 403, "csrf_failed")
        return
    supplied = request.headers.get("X-CSRF-Token", "")
    if not supplied or not hmac.compare_digest(expected, supplied):
        raise ApiError("Invalid or missing CSRF token.", 403, "csrf_failed")


def apply_security_headers(response):
    response.headers["X-Request-ID"] = getattr(g, "request_id", "")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data: https:; "
        "style-src 'self' 'unsafe-inline'; script-src 'self'; "
        "connect-src 'self' ws: wss: https://countriesnow.space; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if current_app.config["ENVIRONMENT"] == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    token = csrf_token()
    if token:
        response.set_cookie(
            "csrf_token",
            token,
            secure=current_app.config["SESSION_COOKIE_SECURE"],
            httponly=False,
            samesite="Lax",
            path="/",
        )
    elif request.endpoint == "auth.logout":
        response.delete_cookie("csrf_token", path="/")
    return response


def normalized_identifier_key():
    from flask_limiter.util import get_remote_address

    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        data = {}
    if request.form.get("data"):
        try:
            form_payload = json.loads(request.form["data"])
            data = form_payload if isinstance(form_payload, dict) else {}
        except (TypeError, json.JSONDecodeError):
            data = {}
    identifier = str(data.get("email", "anonymous")).strip().lower()[:120]
    return f"{get_remote_address()}:{identifier}"


def hash_password(password):
    return generate_password_hash(password, method=PASSWORD_METHOD)


def password_needs_rehash(password_hash):
    return not password_hash.startswith(f"{PASSWORD_METHOD}$")
