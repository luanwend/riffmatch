import json
import logging
import time
from datetime import datetime, timezone

from flask import Response, current_app, g, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

REQUESTS = Counter(
    "riffmatch_http_requests_total",
    "HTTP requests handled by the application.",
    ("method", "endpoint", "status"),
)
LATENCY = Histogram(
    "riffmatch_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ("method", "endpoint"),
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)


class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        try:
            if request:
                payload.update(
                    request_id=getattr(g, "request_id", None),
                    method=request.method,
                    path=request.path,
                )
        except RuntimeError:
            pass
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        for field in ("status", "duration_seconds", "event_id"):
            if hasattr(record, field):
                payload[field] = getattr(record, field)
        return json.dumps(payload, ensure_ascii=False)


def start_request_metrics():
    g.request_started_at = time.perf_counter()


def finish_request_metrics(response):
    elapsed = time.perf_counter() - getattr(g, "request_started_at", time.perf_counter())
    endpoint = request.endpoint or "unmatched"
    REQUESTS.labels(request.method, endpoint, response.status_code).inc()
    LATENCY.labels(request.method, endpoint).observe(elapsed)
    current_app.logger.info(
        "request_completed",
        extra={"status": response.status_code, "duration_seconds": elapsed},
    )
    return response


def metrics_response():
    return Response(generate_latest(), content_type=CONTENT_TYPE_LATEST)


def configure_observability(app):
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    app.logger.handlers.clear()
    app.logger.addHandler(handler)
    app.logger.setLevel(app.config["LOG_LEVEL"])

    dsn = app.config.get("SENTRY_DSN")
    if dsn:
        import sentry_sdk
        from sentry_sdk.integrations.flask import FlaskIntegration

        sentry_sdk.init(
            dsn=dsn,
            environment=app.config["ENVIRONMENT"],
            integrations=[FlaskIntegration()],
            traces_sample_rate=float(app.config.get("SENTRY_TRACES_SAMPLE_RATE", 0.0)),
            send_default_pii=False,
        )
