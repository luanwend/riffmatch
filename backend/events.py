import uuid

from flask import current_app

from extensions import db, socketio
from models import OutboxEvent, iso, utcnow


def queue_event(topic, room, payload):
    event = OutboxEvent(
        event_id=str(uuid.uuid4()),
        topic=topic,
        room=room,
        payload=payload,
    )
    db.session.add(event)
    return event


def dispatch_outbox(event_ids=None, limit=100):
    query = OutboxEvent.query.filter_by(published_at=None).order_by(OutboxEvent.id)
    if event_ids:
        query = query.filter(OutboxEvent.id.in_(event_ids))
    events = query.with_for_update(skip_locked=True).limit(limit).all()
    dispatched = 0
    for event in events:
        payload = {
            **event.payload,
            "event_id": event.event_id,
            "occurred_at": iso(event.created_at),
            "version": 1,
        }
        try:
            socketio.emit(event.topic, payload, to=event.room)
            event.published_at = utcnow()
            event.last_error = None
            dispatched += 1
        except Exception as exc:  # the event remains pending for the worker
            event.attempts += 1
            event.last_error = str(exc)[:500]
    db.session.commit()
    return dispatched


def dispatch_after_commit(events):
    ids = [event.id for event in events if event.id is not None]
    if not ids:
        return 0
    from jobs import enqueue_outbox

    enqueue_outbox(ids)
    try:
        return dispatch_outbox(ids)
    except Exception:
        db.session.rollback()
        current_app.logger.exception("outbox_immediate_dispatch_failed")
        return 0
