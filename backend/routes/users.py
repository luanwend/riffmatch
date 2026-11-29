from datetime import datetime

from flask import Blueprint, request
from sqlalchemy import and_, or_

from errors import error
from extensions import db, limiter
from helpers import (
    apply_profile,
    find_friendship,
    form_data,
    friend_ids,
    validate_profile,
)
from models import Swipe, User, UserGenre
from options import COVER_BAND_SUGGESTIONS, GENRES, INSTRUMENTS, SEARCH_RANGES
from pagination import decode_cursor, encode_cursor, page_limit
from security import current_user, login_required
from storage import get_storage, save_photo

bp = Blueprint("users", __name__, url_prefix="/api")


@bp.get("/options")
def options():
    return {
        "instruments": INSTRUMENTS,
        "genres": [{"family": family, "genres": genres} for family, genres in GENRES.items()],
        "cover_bands": COVER_BAND_SUGGESTIONS,
    }


@bp.get("/discover")
@login_required
def discover():
    me = current_user()
    query = User.query.filter(User.id != me.id, User.country == me.country)
    if me.search_range in ("state", "city"):
        query = query.filter(User.state == me.state)
    if me.search_range == "city":
        query = query.filter(User.city == me.city)

    swiped = db.select(Swipe.target_id).where(Swipe.swiper_id == me.id)
    query = query.filter(User.id.not_in(swiped))
    friends = friend_ids(me.id)
    if friends:
        query = query.filter(User.id.not_in(friends))

    genres = [genre for genre in request.args.get("genres", "").split(",") if genre]
    if genres:
        query = query.join(UserGenre).filter(UserGenre.name.in_(genres)).distinct()

    cursor = decode_cursor(request.args.get("cursor"), 2)
    if cursor:
        created_at, user_id = datetime.fromisoformat(cursor[0]), int(cursor[1])
        query = query.filter(
            or_(
                User.created_at < created_at, and_(User.created_at == created_at, User.id < user_id)
            )
        )
    limit = page_limit(30, 50)
    users = query.order_by(User.created_at.desc(), User.id.desc()).limit(limit + 1).all()
    has_more = len(users) > limit
    users = users[:limit]
    next_cursor = (
        encode_cursor(users[-1].created_at.isoformat(), users[-1].id)
        if has_more and users
        else None
    )
    return {"items": [user.to_card() for user in users], "next_cursor": next_cursor}


@bp.get("/users/<int:user_id>")
@login_required
def get_user(user_id):
    me = current_user()
    user = db.session.get(User, user_id)
    if not user:
        return error("User not found.", 404)

    my_swipe = Swipe.query.filter_by(swiper_id=me.id, target_id=user.id).first()
    their_like = Swipe.query.filter_by(
        swiper_id=user.id, target_id=me.id, action="like", status="pending"
    ).first()
    return {
        **user.to_profile(),
        "is_me": user.id == me.id,
        "is_friend": find_friendship(me.id, user.id) is not None,
        "my_swipe": my_swipe.action if my_swipe else None,
        "liked_me": their_like is not None,
    }


@bp.put("/users/me")
@login_required
@limiter.limit("20 per hour")
def update_me():
    user = current_user()
    old_photo = user.photo
    new_photo = None
    try:
        profile = validate_profile(form_data())
        if "photo" in request.files:
            new_photo = save_photo(request.files["photo"])
            user.photo = new_photo
    except ValueError as e:
        return error(str(e))

    try:
        apply_profile(user, profile)
        db.session.commit()
    except Exception:
        db.session.rollback()
        if new_photo:
            get_storage().delete(new_photo)
        raise
    if new_photo and old_photo:
        get_storage().delete(old_photo)
    return user.to_private()


@bp.patch("/users/me/range")
@login_required
def update_range():
    user = current_user()
    search_range = (request.get_json(silent=True) or {}).get("search_range")
    if search_range not in SEARCH_RANGES:
        return error("Invalid search range.")

    user.search_range = search_range
    db.session.commit()
    return user.to_private()
