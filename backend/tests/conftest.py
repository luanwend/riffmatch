import os

os.environ["APP_ENV"] = "test"

import pytest

from app import create_app
from extensions import db
from models import User
from security import hash_password


@pytest.fixture()
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SQLALCHEMY_ENGINE_OPTIONS": {},
            "SESSION_TYPE": "cachelib",
            "RATELIMIT_ENABLED": False,
            "SOCKETIO_MESSAGE_QUEUE": None,
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
            "SECRET_KEY": "test-secret-key-with-at-least-32-characters",
        }
    )
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def user_factory(app):
    counter = 0

    def create(**overrides):
        nonlocal counter
        counter += 1
        values = {
            "name": f"Musician {counter}",
            "email": f"musician{counter}@example.com",
            "password_hash": hash_password("a-secure-password"),
            "description": "Test profile",
            "country": "Brazil",
            "state": "Sao Paulo",
            "city": "Sao Paulo",
            "birth_date": __import__("datetime").date(1990, 1, 1),
            "band_type": "both",
            "search_range": "city",
        }
        values.update(overrides)
        user = User(**values)
        db.session.add(user)
        db.session.commit()
        return user

    return create


@pytest.fixture()
def authenticate(client):
    def apply(user, csrf="test-csrf-token"):
        with client.session_transaction() as session:
            session["user_id"] = user.id
            session["csrf_token"] = csrf
        return {"X-CSRF-Token": csrf}

    return apply
