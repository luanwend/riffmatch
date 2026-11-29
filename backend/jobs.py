from flask import current_app
from redis import Redis
from rq import Queue


def enqueue_outbox(event_ids):
    """Best-effort acceleration; the database outbox remains the source of truth."""
    if not event_ids or current_app.config["TESTING"]:
        return False
    try:
        connection = Redis.from_url(current_app.config["SESSION_REDIS_URL"])
        Queue("events", connection=connection).enqueue(
            "events.dispatch_outbox",
            event_ids,
            job_timeout=60,
            result_ttl=0,
            failure_ttl=86400,
        )
        return True
    except Exception:
        current_app.logger.exception("outbox_enqueue_failed")
        return False
