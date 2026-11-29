"""Baseline for the original Riffmatch schema.

Revision ID: 20261128_01
Revises:
Create Date: 2026-11-28
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_01"
down_revision = None
branch_labels = None
depends_on = None

TABLES = [
    "notifications", "band_messages", "band_invites", "band_members", "bands",
    "direct_messages", "friendships", "swipes", "user_cover_bands", "user_artists",
    "user_genres", "user_instruments", "users",
]


def legacy_metadata():
    metadata = sa.MetaData()
    sa.Table(
        "users", metadata,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("email", sa.String(120), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("country", sa.String(100), nullable=False, index=True),
        sa.Column("state", sa.String(100), nullable=False),
        sa.Column("city", sa.String(100), nullable=False),
        sa.Column("birth_date", sa.Date(), nullable=False),
        sa.Column("photo", sa.String(255)),
        sa.Column("band_type", sa.String(10), nullable=False),
        sa.Column("search_range", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime()),
    )
    for table_name in ("user_instruments", "user_genres", "user_artists", "user_cover_bands"):
        table = sa.Table(
            table_name, metadata,
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("name", sa.String(100), nullable=False),
        )
        if table_name == "user_genres":
            sa.Index("ix_user_genres_name", table.c.name)
    sa.Table(
        "swipes", metadata,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("swiper_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("target_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("action", sa.String(10), nullable=False),
        sa.Column("status", sa.String(10)),
        sa.Column("created_at", sa.DateTime()),
        sa.UniqueConstraint("swiper_id", "target_id", name="uq_swipes_pair_legacy"),
    )
    sa.Table(
        "friendships", metadata,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_a_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("user_b_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("created_at", sa.DateTime()),
        sa.UniqueConstraint("user_a_id", "user_b_id", name="uq_friendships_pair_legacy"),
    )
    direct_messages = sa.Table(
        "direct_messages", metadata,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sender_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("receiver_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime()),
    )
    sa.Index("ix_direct_messages_pair", direct_messages.c.sender_id, direct_messages.c.receiver_id)
    sa.Table(
        "bands", metadata,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("description", sa.String(300), nullable=False),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime()),
    )
    sa.Table(
        "band_members", metadata,
        sa.Column("band_id", sa.Integer(), sa.ForeignKey("bands.id"), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("joined_at", sa.DateTime()),
    )
    sa.Table(
        "band_invites", metadata,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("band_id", sa.Integer(), sa.ForeignKey("bands.id"), nullable=False, index=True),
        sa.Column("inviter_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("invitee_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime()),
    )
    sa.Table(
        "band_messages", metadata,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("band_id", sa.Integer(), sa.ForeignKey("bands.id"), nullable=False, index=True),
        sa.Column("sender_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime()),
    )
    sa.Table(
        "notifications", metadata,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("type", sa.String(20), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("band_id", sa.Integer(), sa.ForeignKey("bands.id", ondelete="CASCADE")),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime()),
    )
    return metadata


def upgrade():
    bind = op.get_bind()
    if "users" not in sa.inspect(bind).get_table_names():
        legacy_metadata().create_all(bind=bind)


def downgrade():
    bind = op.get_bind()
    metadata = sa.MetaData()
    metadata.reflect(bind=bind, only=[name for name in TABLES if name in sa.inspect(bind).get_table_names()])
    metadata.drop_all(bind=bind)
