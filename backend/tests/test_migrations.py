from flask_migrate import downgrade, upgrade
from sqlalchemy import text

from app import create_app
from extensions import db


def test_migration_upgrades_legacy_data_and_rolls_back(tmp_path):
    database = (tmp_path / "legacy.sqlite").as_posix()
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "migration-test-secret-at-least-32-characters",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database}",
            "SQLALCHEMY_ENGINE_OPTIONS": {},
            "SESSION_TYPE": "cachelib",
            "RATELIMIT_ENABLED": False,
            "SOCKETIO_MESSAGE_QUEUE": None,
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
        }
    )
    with app.app_context():
        upgrade(directory="migrations", revision="20261128_01")
        for user_id in (1, 2):
            db.session.execute(
                text(
                    "INSERT INTO users "
                    "(id, name, email, password_hash, description, country, state, city, "
                    "birth_date, band_type, search_range, created_at) "
                    "VALUES (:id, :name, :email, 'hash', 'bio', 'Brazil', 'SP', 'Sao Paulo', "
                    "'1990-01-01', 'both', 'city', CURRENT_TIMESTAMP)"
                ),
                {"id": user_id, "name": f"User {user_id}", "email": f"u{user_id}@test.dev"},
            )
        db.session.execute(
            text("INSERT INTO user_instruments (user_id, name) VALUES (1, 'Guitar'), (1, 'Guitar')")
        )
        db.session.execute(
            text("INSERT INTO friendships (user_a_id, user_b_id) VALUES (1, 2), (2, 1)")
        )
        db.session.execute(
            text("INSERT INTO swipes (swiper_id, target_id, action) VALUES (1, 1, 'like')")
        )
        db.session.execute(
            text("INSERT INTO bands (id, name, description, owner_id) VALUES (1, 'Band', '', 1)")
        )
        db.session.execute(
            text(
                "INSERT INTO band_invites (band_id, inviter_id, invitee_id, status) "
                "VALUES (1, 1, 2, 'pending'), (1, 1, 2, 'declined')"
            )
        )
        db.session.commit()

        upgrade(directory="migrations")
        assert db.session.execute(text("SELECT COUNT(*) FROM user_instruments")).scalar() == 1
        assert db.session.execute(text("SELECT COUNT(*) FROM friendships")).scalar() == 1
        assert db.session.execute(text("SELECT COUNT(*) FROM swipes")).scalar() == 0
        assert db.session.execute(text("SELECT COUNT(*) FROM band_invites")).scalar() == 1

        downgrade(directory="migrations", revision="20261128_01")
        upgrade(directory="migrations")
