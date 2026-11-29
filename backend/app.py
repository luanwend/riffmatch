import os

import redis
from cachelib import SimpleCache
from flask import Flask
from sqlalchemy import text
from werkzeug.middleware.proxy_fix import ProxyFix

import models  # noqa: F401
from config import selected_config, validate_config
from errors import register_error_handlers
from extensions import db, limiter, migrate, server_session, socketio
from observability import (
    configure_observability,
    finish_request_metrics,
    metrics_response,
    start_request_metrics,
)
from routes.auth import bp as auth_bp
from routes.bands import bp as bands_bp
from routes.chat import bp as chat_bp
from routes.matches import bp as matches_bp
from routes.users import bp as users_bp
from security import apply_security_headers, initialize_request_security
from sockets import register_socket_handlers
from storage import get_storage


def create_app(config_override=None):
    app = Flask(__name__)
    app.config.from_object(selected_config())
    if config_override:
        app.config.update(config_override)
    validate_config(app)
    configure_observability(app)
    if app.config["TRUST_PROXY_HOPS"]:
        hops = app.config["TRUST_PROXY_HOPS"]
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=hops, x_host=hops)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    if app.config["SESSION_TYPE"] == "redis":
        app.config["SESSION_REDIS"] = redis.Redis.from_url(app.config["SESSION_REDIS_URL"])
    elif app.config["SESSION_TYPE"] == "cachelib":
        app.config["SESSION_CACHELIB"] = SimpleCache(default_timeout=3600)

    db.init_app(app)
    migrate.init_app(app, db)
    server_session.init_app(app)
    limiter.init_app(app)
    socketio.init_app(
        app,
        message_queue=app.config.get("SOCKETIO_MESSAGE_QUEUE"),
        cors_allowed_origins=app.config["ALLOWED_ORIGINS"],
        manage_session=False,
    )

    for blueprint in (auth_bp, users_bp, matches_bp, chat_bp, bands_bp):
        app.register_blueprint(blueprint)

    register_socket_handlers()

    app.before_request(start_request_metrics)
    app.before_request(initialize_request_security)
    app.after_request(finish_request_metrics)
    app.after_request(apply_security_headers)
    register_error_handlers(app)

    @app.get("/uploads/<path:filename>")
    def uploads(filename):
        return get_storage().send(filename)

    @app.get("/health/live")
    def live():
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready():
        checks = {"database": False, "redis": False}
        try:
            db.session.execute(text("SELECT 1"))
            checks["database"] = True
            if app.config["SESSION_TYPE"] == "redis":
                app.config["SESSION_REDIS"].ping()
            checks["redis"] = True
        except Exception:
            app.logger.warning("readiness_check_failed", exc_info=True)
        status = 200 if all(checks.values()) else 503
        return {"status": "ok" if status == 200 else "degraded", "checks": checks}, status

    @app.get("/metrics")
    def metrics():
        return metrics_response()

    @app.cli.command("outbox-dispatch")
    def outbox_dispatch():
        from events import dispatch_outbox

        dispatched = dispatch_outbox(limit=500)
        print(f"Dispatched {dispatched} outbox events.")

    return app


if __name__ == "__main__":
    app = create_app()
    socketio.run(app, host="127.0.0.1", port=5000, debug=True, use_debugger=False)
