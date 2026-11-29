from flask import Blueprint, request

from errors import error
from events import dispatch_after_commit, queue_event
from extensions import db, limiter
from helpers import find_friendship
from models import DirectConversation, DirectMessage
from pagination import decode_cursor, encode_cursor, page_limit
from security import current_user_id, login_required

bp = Blueprint("chat", __name__, url_prefix="/api/chat")


def find_conversation(user_id, friend_id, create=False):
    a, b = sorted((user_id, friend_id))
    conversation = DirectConversation.query.filter_by(user_a_id=a, user_b_id=b).first()
    if not conversation and create:
        conversation = DirectConversation(user_a_id=a, user_b_id=b)
        db.session.add(conversation)
        db.session.flush()
    return conversation


@bp.get("/<int:friend_id>/messages")
@login_required
def get_messages(friend_id):
    me_id = current_user_id()
    if not find_friendship(me_id, friend_id):
        return error("You are not friends with this user.", 403)

    conversation = find_conversation(me_id, friend_id)
    if not conversation:
        return {"items": [], "next_cursor": None}
    query = DirectMessage.query.filter_by(conversation_id=conversation.id)
    cursor = decode_cursor(request.args.get("cursor"), 1)
    if cursor:
        query = query.filter(DirectMessage.id < int(cursor[0]))
    limit = page_limit(50, 100)
    messages = query.order_by(DirectMessage.id.desc()).limit(limit + 1).all()
    has_more = len(messages) > limit
    messages = list(reversed(messages[:limit]))
    return {
        "items": [message.to_dict() for message in messages],
        "next_cursor": encode_cursor(messages[0].id) if has_more and messages else None,
    }


@bp.post("/<int:friend_id>/messages")
@login_required
@limiter.limit("60 per minute")
def send_message(friend_id):
    me_id = current_user_id()
    if not find_friendship(me_id, friend_id):
        return error("You are not friends with this user.", 403)

    content = str((request.get_json(silent=True) or {}).get("content", "")).strip()
    if not content or len(content) > 1000:
        return error("Messages must have between 1 and 1000 characters.")

    conversation = find_conversation(me_id, friend_id, create=True)
    message = DirectMessage(
        conversation_id=conversation.id, sender_id=me_id, receiver_id=friend_id, content=content
    )
    db.session.add(message)
    db.session.flush()
    payload = message.to_dict()
    events = []
    for user_id in (me_id, friend_id):
        events.append(queue_event("direct_message", f"user:{user_id}", payload))
    db.session.commit()
    dispatch_after_commit(events)
    return payload, 201
