from events import dispatch_outbox, queue_event
from extensions import db
from models import OutboxEvent


def test_outbox_adds_event_metadata_and_marks_delivery(app, monkeypatch):
    delivered = []
    monkeypatch.setattr(
        "events.socketio.emit",
        lambda topic, payload, to: delivered.append((topic, payload, to)),
    )
    event = queue_event("notification", "user:1", {"type": "match"})
    db.session.commit()

    assert dispatch_outbox([event.id]) == 1
    topic, payload, room = delivered[0]
    assert topic == "notification"
    assert room == "user:1"
    assert payload["event_id"] == event.event_id
    assert payload["occurred_at"]
    assert payload["version"] == 1
    assert db.session.get(OutboxEvent, event.id).published_at is not None


def test_outbox_keeps_failed_delivery_pending(app, monkeypatch):
    def fail(*_args, **_kwargs):
        raise RuntimeError("broker unavailable")

    monkeypatch.setattr("events.socketio.emit", fail)
    event = queue_event("notification", "user:1", {"type": "match"})
    db.session.commit()

    assert dispatch_outbox([event.id]) == 0
    stored = db.session.get(OutboxEvent, event.id)
    assert stored.published_at is None
    assert stored.attempts == 1
    assert "broker unavailable" in stored.last_error
