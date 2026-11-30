from flask import Blueprint, request

from errors import error
from events import dispatch_after_commit, queue_event
from extensions import db, limiter
from helpers import find_friendship, json_data, notify
from models import Band, BandInvite, BandMember, BandMessage
from pagination import decode_cursor, encode_cursor, page_limit
from security import current_user_id, login_required

bp = Blueprint("bands", __name__, url_prefix="/api/bands")


def find_member(band, user_id):
    return next((member for member in band.members if member.user_id == user_id), None)


def member_band(band_id, user_id):
    band = db.session.get(Band, band_id)
    if not band or not find_member(band, user_id):
        return None
    return band


@bp.get("")
@login_required
def my_bands():
    bands = (
        Band.query.join(BandMember)
        .filter(BandMember.user_id == current_user_id())
        .order_by(Band.name)
        .all()
    )
    return {"bands": [band.to_dict() for band in bands]}


@bp.post("")
@login_required
def create_band():
    me_id = current_user_id()
    data = json_data()
    name = data.get("name")
    description = data.get("description", "")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
        return error("The band name is required (max 80 characters).")
    if not isinstance(description, str) or len(description.strip()) > 300:
        return error("The description can have at most 300 characters.")
    name = name.strip()
    description = description.strip()

    band = Band(name=name, description=description, owner_id=me_id)
    band.members.append(BandMember(user_id=me_id))
    db.session.add(band)
    db.session.commit()
    return band.to_dict(), 201


@bp.get("/<int:band_id>")
@login_required
def band_detail(band_id):
    band = member_band(band_id, current_user_id())
    if not band:
        return error("Band not found.", 404)
    return band.to_dict(detail=True)


@bp.post("/<int:band_id>/invite")
@login_required
@limiter.limit("30 per hour")
def invite(band_id):
    me_id = current_user_id()
    band = member_band(band_id, me_id)
    if not band:
        return error("Band not found.", 404)

    user_id = json_data().get("user_id")
    if type(user_id) is not int or not find_friendship(me_id, user_id):
        return error("You can only invite your friends.")
    if find_member(band, user_id):
        return error("This musician is already in the band.")
    existing = BandInvite.query.filter_by(band_id=band_id, invitee_id=user_id).first()
    if existing and existing.status == "pending":
        return error("This musician already has a pending invite.")

    if existing:
        existing.inviter_id = me_id
        existing.status = "pending"
        invite = existing
    else:
        invite = BandInvite(band_id=band_id, inviter_id=me_id, invitee_id=user_id)
        db.session.add(invite)
    event = notify(user_id, "band_invite", me_id, band_id)
    db.session.commit()
    dispatch_after_commit([event])
    return {"ok": True}, 201


def answer_invite(invite_id, accept):
    me_id = current_user_id()
    invite = db.session.get(BandInvite, invite_id)
    if not invite or invite.invitee_id != me_id or invite.status != "pending":
        return error("This invite is no longer pending.", 404)

    invite.status = "accepted" if accept else "declined"
    band = db.session.get(Band, invite.band_id)
    if accept and not find_member(band, me_id):
        band.members.append(BandMember(user_id=me_id))
    events = []
    if accept:
        for member in band.members:
            if member.user_id != me_id:
                events.append(notify(member.user_id, "band_join", me_id, band.id))
    db.session.commit()
    dispatch_after_commit(events)
    return {"ok": True, "band_id": band.id}


@bp.post("/invites/<int:invite_id>/accept")
@login_required
def accept_invite(invite_id):
    return answer_invite(invite_id, True)


@bp.post("/invites/<int:invite_id>/decline")
@login_required
def decline_invite(invite_id):
    return answer_invite(invite_id, False)


@bp.post("/<int:band_id>/leave")
@login_required
def leave_band(band_id):
    me_id = current_user_id()
    band = member_band(band_id, me_id)
    if not band:
        return error("Band not found.", 404)

    remaining = [member for member in band.members if member.user_id != me_id]
    if not remaining:
        db.session.delete(band)
    else:
        band.members.remove(find_member(band, me_id))
        if band.owner_id == me_id:
            band.owner_id = remaining[0].user_id
    db.session.commit()
    return {"ok": True}


@bp.delete("/<int:band_id>")
@login_required
def delete_band(band_id):
    me_id = current_user_id()
    band = member_band(band_id, me_id)
    if not band:
        return error("Band not found.", 404)
    if band.owner_id != me_id:
        return error("Only the band owner can delete it.", 403)

    db.session.delete(band)
    db.session.commit()
    return {"ok": True}


@bp.delete("/<int:band_id>/members/<int:user_id>")
@login_required
def remove_member(band_id, user_id):
    me_id = current_user_id()
    band = member_band(band_id, me_id)
    if not band:
        return error("Band not found.", 404)
    if band.owner_id != me_id:
        return error("Only the band owner can remove members.", 403)
    member = find_member(band, user_id)
    if not member or user_id == me_id:
        return error("Member not found.", 404)

    band.members.remove(member)
    db.session.commit()
    return {"ok": True}


@bp.get("/<int:band_id>/messages")
@login_required
def get_messages(band_id):
    if not member_band(band_id, current_user_id()):
        return error("Band not found.", 404)

    query = BandMessage.query.filter_by(band_id=band_id)
    cursor = decode_cursor(request.args.get("cursor"), 1, (int,))
    if cursor:
        query = query.filter(BandMessage.id < cursor[0])
    limit = page_limit(50, 100)
    messages = query.order_by(BandMessage.id.desc()).limit(limit + 1).all()
    has_more = len(messages) > limit
    messages = list(reversed(messages[:limit]))
    return {
        "items": [message.to_dict() for message in messages],
        "next_cursor": encode_cursor(messages[0].id) if has_more and messages else None,
    }


@bp.post("/<int:band_id>/messages")
@login_required
@limiter.limit("60 per minute")
def send_message(band_id):
    me_id = current_user_id()
    band = member_band(band_id, me_id)
    if not band:
        return error("Band not found.", 404)

    content = json_data().get("content")
    if not isinstance(content, str) or not content.strip() or len(content.strip()) > 1000:
        return error("Messages must have between 1 and 1000 characters.")
    content = content.strip()

    message = BandMessage(band_id=band_id, sender_id=me_id, content=content)
    db.session.add(message)
    db.session.flush()
    payload = message.to_dict()
    event = queue_event("band_message", f"band:{band_id}", payload)
    db.session.commit()
    dispatch_after_commit([event])
    return payload, 201
