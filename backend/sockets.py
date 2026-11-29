from flask_socketio import join_room

from extensions import socketio
from models import BandMember
from security import current_user_id


def handle_connect(_auth=None):
    user_id = current_user_id()
    if not user_id:
        return False
    join_room(f"user:{user_id}")
    memberships = BandMember.query.filter_by(user_id=user_id).all()
    for membership in memberships:
        join_room(f"band:{membership.band_id}")


def handle_join_band(data):
    user_id = current_user_id()
    try:
        band_id = int((data or {}).get("band_id"))
    except (TypeError, ValueError):
        return {"ok": False}
    if not user_id or not BandMember.query.filter_by(band_id=band_id, user_id=user_id).first():
        return {"ok": False}
    join_room(f"band:{band_id}")
    return {"ok": True}


def register_socket_handlers():
    """Register handlers on the current Socket.IO server created by the app factory."""
    socketio.on_event("connect", handle_connect)
    socketio.on_event("join_band", handle_join_band)
