import uuid

from flask import g
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException


class ApiError(Exception):
    def __init__(self, message, status=400, code="bad_request", details=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.details = details


def error(message, status=400, code="bad_request", details=None):
    payload = {
        "error": {
            "code": code,
            "message": message,
            "request_id": getattr(g, "request_id", None),
        }
    }
    if details is not None:
        payload["error"]["details"] = details
    return payload, status


def register_error_handlers(app):
    @app.errorhandler(ApiError)
    def handle_api_error(exc):
        return error(exc.message, exc.status, exc.code, exc.details)

    @app.errorhandler(IntegrityError)
    def handle_integrity_error(_exc):
        from extensions import db

        db.session.rollback()
        app.logger.warning("database_integrity_error", extra={"request_id": g.request_id})
        return error("The request conflicts with existing data.", 409, "conflict")

    @app.errorhandler(404)
    def handle_not_found(_):
        return error("Resource not found.", 404, "not_found")

    @app.errorhandler(413)
    def handle_too_large(_):
        return error("The uploaded file is too large (max 5 MB).", 413, "payload_too_large")

    @app.errorhandler(429)
    def handle_rate_limit(exc):
        return error(
            "Too many requests. Try again later.", 429, "rate_limited", str(exc.description)
        )

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc):
        code = (exc.name or "HTTP error").lower().replace(" ", "_")
        return error(exc.description or exc.name, exc.code or 500, code)

    @app.errorhandler(Exception)
    def handle_unexpected(_exc):
        app.logger.exception(
            "unhandled_error", extra={"request_id": getattr(g, "request_id", None)}
        )
        return error("An unexpected error occurred.", 500, "internal_error")


def new_request_id():
    return uuid.uuid4().hex
