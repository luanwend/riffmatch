"""Add integrity constraints, conversations, indexes and outbox.

Revision ID: 20261128_02
Revises: 20261128_01
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from alembic import op

revision = "20261128_02"
down_revision = "20261128_01"
branch_labels = None
depends_on = None


def _replace_index(table_name, index_name, old_columns, new_columns):
    temporary_name = f"{index_name}_migration_tmp"
    op.create_index(temporary_name, table_name, old_columns)
    op.drop_index(index_name, table_name=table_name)
    op.create_index(index_name, table_name, new_columns)
    op.drop_index(temporary_name, table_name=table_name)


def _deduplicate(bind, table_name, key_names):
    metadata = sa.MetaData()
    table = sa.Table(table_name, metadata, autoload_with=bind)
    rows = bind.execute(
        sa.select(table.c.id, *(table.c[name] for name in key_names)).order_by(table.c.id)
    ).mappings()
    seen = set()
    duplicate_ids = []
    for row in rows:
        key = tuple(row[name] for name in key_names)
        if key in seen:
            duplicate_ids.append(row["id"])
        else:
            seen.add(key)
    if duplicate_ids:
        bind.execute(table.delete().where(table.c.id.in_(duplicate_ids)))


def _canonicalize_friendships(bind):
    metadata = sa.MetaData()
    table = sa.Table("friendships", metadata, autoload_with=bind)
    rows = (
        bind.execute(
            sa.select(table.c.id, table.c.user_a_id, table.c.user_b_id).order_by(table.c.id)
        )
        .mappings()
        .all()
    )
    keepers = {}
    delete_ids = []
    updates = []
    for row in rows:
        if row["user_a_id"] == row["user_b_id"]:
            delete_ids.append(row["id"])
            continue
        pair = tuple(sorted((row["user_a_id"], row["user_b_id"])))
        if pair in keepers:
            delete_ids.append(row["id"])
        else:
            keepers[pair] = row["id"]
            updates.append((row["id"], pair))
    if delete_ids:
        bind.execute(table.delete().where(table.c.id.in_(delete_ids)))
    for row_id, pair in updates:
        bind.execute(
            table.update().where(table.c.id == row_id).values(user_a_id=pair[0], user_b_id=pair[1])
        )


def upgrade():
    op.create_table(
        "direct_conversations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_a_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "user_b_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_a_id", "user_b_id", name="uq_direct_conversation_pair"),
        sa.CheckConstraint("user_a_id < user_b_id", name="ck_direct_conversation_canonical"),
    )
    op.create_index("ix_direct_conversations_user_a_id", "direct_conversations", ["user_a_id"])
    op.create_index("ix_direct_conversations_user_b_id", "direct_conversations", ["user_b_id"])
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.String(36), nullable=False, unique=True),
        sa.Column("topic", sa.String(80), nullable=False),
        sa.Column("room", sa.String(120), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.String(500)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("published_at", sa.DateTime()),
    )
    op.create_index("ix_outbox_unpublished", "outbox_events", ["published_at", "id"])

    with op.batch_alter_table("direct_messages") as batch:
        batch.add_column(sa.Column("conversation_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_direct_messages_conversation",
            "direct_conversations",
            ["conversation_id"],
            ["id"],
            ondelete="CASCADE",
        )

    bind = op.get_bind()
    pairs = (
        bind.execute(
            sa.text(
                "SELECT DISTINCT CASE WHEN sender_id < receiver_id THEN sender_id ELSE receiver_id END AS user_a_id, "
                "CASE WHEN sender_id < receiver_id THEN receiver_id ELSE sender_id END AS user_b_id FROM direct_messages"
            )
        )
        .mappings()
        .all()
    )
    conversations = sa.table(
        "direct_conversations",
        sa.column("id", sa.Integer()),
        sa.column("user_a_id", sa.Integer()),
        sa.column("user_b_id", sa.Integer()),
        sa.column("created_at", sa.DateTime()),
    )
    for pair in pairs:
        bind.execute(
            conversations.insert().values(
                user_a_id=pair["user_a_id"], user_b_id=pair["user_b_id"], created_at=sa.func.now()
            )
        )
    bind.execute(
        sa.text(
            "UPDATE direct_messages SET conversation_id = (SELECT id FROM direct_conversations "
            "WHERE user_a_id = CASE WHEN sender_id < receiver_id THEN sender_id ELSE receiver_id END "
            "AND user_b_id = CASE WHEN sender_id < receiver_id THEN receiver_id ELSE sender_id END)"
        )
    )
    op.create_index("ix_direct_messages_sender_id", "direct_messages", ["sender_id"])
    with op.batch_alter_table("direct_messages") as batch:
        batch.alter_column("conversation_id", existing_type=sa.Integer(), nullable=False)
        batch.drop_index("ix_direct_messages_pair")
        batch.create_index("ix_direct_messages_conversation_id", ["conversation_id", "id"])

    op.create_index("ix_users_country_created", "users", ["country", "created_at", "id"])
    op.create_index("ix_users_state_created", "users", ["country", "state", "created_at", "id"])
    op.create_index(
        "ix_users_city_created", "users", ["country", "state", "city", "created_at", "id"]
    )
    op.create_index("ix_swipes_pending", "swipes", ["swiper_id", "target_id", "action", "status"])
    _replace_index("band_messages", "ix_band_messages_band_id", ["band_id"], ["band_id", "id"])
    _replace_index("notifications", "ix_notifications_user_id", ["user_id"], ["user_id", "id"])
    op.create_index("ix_notifications_unread", "notifications", ["user_id", "is_read"])
    op.create_index("ix_band_invites_invitee_status", "band_invites", ["invitee_id", "status"])

    for table, name in (
        ("user_instruments", "uq_user_instrument"),
        ("user_genres", "uq_user_genre"),
        ("user_artists", "uq_user_artist"),
        ("user_cover_bands", "uq_user_cover_band"),
    ):
        _deduplicate(bind, table, ("user_id", "name"))
        with op.batch_alter_table(table) as batch:
            batch.create_unique_constraint(name, ["user_id", "name"])
    _deduplicate(bind, "band_invites", ("band_id", "invitee_id"))
    _canonicalize_friendships(bind)
    bind.execute(sa.text("DELETE FROM swipes WHERE swiper_id = target_id"))
    bind.execute(
        sa.text(
            "UPDATE band_invites SET status = 'declined' WHERE status NOT IN ('pending', 'accepted', 'declined')"
        )
    )
    bind.execute(
        sa.text(
            "UPDATE users SET search_range = 'city' WHERE search_range NOT IN ('city', 'state', 'country')"
        )
    )
    bind.execute(
        sa.text(
            "UPDATE users SET band_type = 'both' WHERE band_type NOT IN ('cover', 'original', 'both')"
        )
    )
    bind.execute(sa.text("UPDATE swipes SET action = 'pass' WHERE action NOT IN ('like', 'pass')"))
    bind.execute(
        sa.text(
            "UPDATE swipes SET status = NULL WHERE status IS NOT NULL AND status NOT IN ('pending', 'accepted', 'declined')"
        )
    )
    with op.batch_alter_table("band_invites") as batch:
        batch.create_unique_constraint("uq_band_invite_target", ["band_id", "invitee_id"])
        batch.create_check_constraint(
            "ck_band_invite_status", "status IN ('pending', 'accepted', 'declined')"
        )
    with op.batch_alter_table("users") as batch:
        batch.create_check_constraint(
            "ck_users_search_range", "search_range IN ('city', 'state', 'country')"
        )
        batch.create_check_constraint(
            "ck_users_band_type", "band_type IN ('cover', 'original', 'both')"
        )
    with op.batch_alter_table("swipes") as batch:
        batch.create_check_constraint("ck_swipe_not_self", "swiper_id <> target_id")
        batch.create_check_constraint("ck_swipe_action", "action IN ('like', 'pass')")
        batch.create_check_constraint(
            "ck_swipe_status", "status IS NULL OR status IN ('pending', 'accepted', 'declined')"
        )
    with op.batch_alter_table("friendships") as batch:
        batch.create_check_constraint("ck_friendship_canonical", "user_a_id < user_b_id")


def downgrade():
    op.drop_index("ix_band_invites_invitee_status", table_name="band_invites")
    with op.batch_alter_table("friendships") as batch:
        batch.drop_constraint("ck_friendship_canonical", type_="check")
    with op.batch_alter_table("swipes") as batch:
        batch.drop_constraint("ck_swipe_status", type_="check")
        batch.drop_constraint("ck_swipe_action", type_="check")
        batch.drop_constraint("ck_swipe_not_self", type_="check")
    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("ck_users_band_type", type_="check")
        batch.drop_constraint("ck_users_search_range", type_="check")
    with op.batch_alter_table("band_invites") as batch:
        batch.drop_constraint("ck_band_invite_status", type_="check")
        batch.drop_constraint("uq_band_invite_target", type_="unique")
    for table, name in (
        ("user_instruments", "uq_user_instrument"),
        ("user_genres", "uq_user_genre"),
        ("user_artists", "uq_user_artist"),
        ("user_cover_bands", "uq_user_cover_band"),
    ):
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(name, type_="unique")
    op.drop_index("ix_notifications_unread", table_name="notifications")
    _replace_index("notifications", "ix_notifications_user_id", ["user_id", "id"], ["user_id"])
    _replace_index("band_messages", "ix_band_messages_band_id", ["band_id", "id"], ["band_id"])
    op.drop_index("ix_swipes_pending", table_name="swipes")
    op.drop_index("ix_users_city_created", table_name="users")
    op.drop_index("ix_users_state_created", table_name="users")
    op.drop_index("ix_users_country_created", table_name="users")
    op.create_index("ix_direct_messages_pair", "direct_messages", ["sender_id", "receiver_id"])
    with op.batch_alter_table("direct_messages") as batch:
        batch.drop_constraint("fk_direct_messages_conversation", type_="foreignkey")
    with op.batch_alter_table("direct_messages") as batch:
        batch.drop_index("ix_direct_messages_conversation_id")
        batch.drop_column("conversation_id")
    op.drop_index("ix_direct_messages_sender_id", table_name="direct_messages")
    op.drop_index("ix_outbox_unpublished", table_name="outbox_events")
    op.drop_table("outbox_events")
    op.drop_table("direct_conversations")
