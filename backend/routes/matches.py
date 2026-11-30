from flask import Blueprint, request
from sqlalchemy.orm import selectinload

from errors import error
from events import dispatch_after_commit, queue_event
from extensions import db, limiter
from helpers import find_friendship, friend_ids, json_data, make_friends, notify, set_swipe
from models import BandInvite, Notification, Swipe, User
from pagination import decode_cursor, encode_cursor, page_limit
from security import current_user_id, login_required

bp = Blueprint("matches", __name__, url_prefix="/api")


def pending_like(sender_id, receiver_id):
    return (
        Swipe.query.filter_by(
            swiper_id=sender_id, target_id=receiver_id, action="like", status="pending"
        )
        .with_for_update()
        .first()
    )


def lock_user_pair(user_id, other_id):
    ids = tuple(sorted((user_id, other_id)))
    return set(
        db.session.execute(
            db.select(User.id).where(User.id.in_(ids)).order_by(User.id).with_for_update()
        ).scalars()
    )


@bp.post("/swipes")
@login_required
@limiter.limit("120 per minute")
def swipe():
    me_id = current_user_id()
    data = json_data()
    action = data.get("action")
    target_id = data.get("target_id")

    if action not in ("like", "pass"):
        return error("Invalid action.")
    if type(target_id) is not int:
        return error("Invalid target user.")
    if target_id == me_id:
        return error("User not found.", 404)
    locked_user_ids = lock_user_pair(me_id, target_id)
    if target_id not in locked_user_ids:
        return error("User not found.", 404)
    target = db.session.get(User, target_id)
    if find_friendship(me_id, target.id):
        return error("You are already friends.")

    existing = Swipe.query.filter_by(swiper_id=me_id, target_id=target.id).first()
    if existing and existing.action == "like" and action == "like":
        return {"matched": False}

    their_like = pending_like(target.id, me_id)
    matched = action == "like" and their_like is not None

    if matched:
        set_swipe(me_id, target.id, "like", "accepted")
        their_like.status = "accepted"
        make_friends(me_id, target.id)
    elif action == "like":
        set_swipe(me_id, target.id, "like", "pending")
    else:
        set_swipe(me_id, target.id, "pass")
        if their_like:
            their_like.status = "declined"
    events = []
    if matched:
        events.append(notify(target.id, "match", me_id))
        events.append(notify(me_id, "match", target.id))
    elif action == "like":
        events.append(notify(target.id, "like", me_id))
    db.session.commit()
    dispatch_after_commit(events)
    return {"matched": matched}


@bp.post("/likes/<int:user_id>/accept")
@login_required
def accept_like(user_id):
    me_id = current_user_id()
    lock_user_pair(me_id, user_id)
    like = pending_like(user_id, me_id)
    if not like:
        return error("This like is no longer pending.", 404)

    like.status = "accepted"
    set_swipe(me_id, user_id, "like", "accepted")
    make_friends(me_id, user_id)
    event = notify(user_id, "match", me_id)
    db.session.commit()
    dispatch_after_commit([event])
    return {"ok": True}


@bp.post("/likes/<int:user_id>/decline")
@login_required
def decline_like(user_id):
    me_id = current_user_id()
    lock_user_pair(me_id, user_id)
    like = pending_like(user_id, me_id)
    if not like:
        return error("This like is no longer pending.", 404)

    like.status = "declined"
    set_swipe(me_id, user_id, "pass")
    db.session.commit()
    return {"ok": True}


@bp.get("/friends")
@login_required
def friends():
    ids = friend_ids(current_user_id())
    users = User.query.filter(User.id.in_(ids)).order_by(User.name).all() if ids else []
    return {"friends": [user.to_card() for user in users]}


@bp.delete("/friends/<int:user_id>")
@login_required
def unfriend(user_id):
    me_id = current_user_id()
    lock_user_pair(me_id, user_id)
    friendship = find_friendship(me_id, user_id)
    if not friendship:
        return error("You are not friends.", 404)

    db.session.delete(friendship)
    set_swipe(me_id, user_id, "pass")
    set_swipe(user_id, me_id, "pass")
    event = queue_event("unfriended", f"user:{user_id}", {"user_id": me_id})
    db.session.commit()
    dispatch_after_commit([event])
    return {"ok": True}


@bp.get("/notifications")
@login_required
def notifications():
    me_id = current_user_id()
    query = Notification.query.options(
        selectinload(Notification.actor), selectinload(Notification.band)
    ).filter_by(user_id=me_id)
    cursor = decode_cursor(request.args.get("cursor"), 1, (int,))
    if cursor:
        query = query.filter(Notification.id < cursor[0])
    limit = page_limit(30, 100)
    items = query.order_by(Notification.id.desc()).limit(limit + 1).all()
    has_more = len(items) > limit
    items = items[:limit]

    actor_ids = [item.actor_id for item in items if item.type == "like"]
    pending_likes = (
        {
            row.swiper_id
            for row in Swipe.query.filter(
                Swipe.target_id == me_id,
                Swipe.swiper_id.in_(actor_ids),
                Swipe.action == "like",
                Swipe.status == "pending",
            ).all()
        }
        if actor_ids
        else set()
    )
    pending_invites = {
        (row.band_id, row.inviter_id): row.id
        for row in BandInvite.query.filter(
            BandInvite.invitee_id == me_id,
            BandInvite.status == "pending",
        ).all()
    }
    serialized = []
    for item in items:
        if item.type == "like":
            serialized.append(item.to_dict(pending=item.actor_id in pending_likes))
        elif item.type == "band_invite":
            invite_id = pending_invites.get((item.band_id, item.actor_id))
            serialized.append(item.to_dict(pending=invite_id is not None, invite_id=invite_id))
        else:
            serialized.append(item.to_dict(pending=False))
    unread = Notification.query.filter_by(user_id=me_id, is_read=False).count()
    return {
        "items": serialized,
        "next_cursor": encode_cursor(items[-1].id) if has_more and items else None,
        "unread": unread,
    }


@bp.post("/notifications/read")
@login_required
def mark_read():
    Notification.query.filter_by(user_id=current_user_id(), is_read=False).update({"is_read": True})
    db.session.commit()
    return {"ok": True}
