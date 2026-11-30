import io
import os

from PIL import Image
from werkzeug.datastructures import FileStorage

from app import create_app
from errors import ApiError
from extensions import db
from storage import save_photo


def test_protected_route_requires_session(client):
    response = client.get("/api/friends")
    assert response.status_code == 401
    assert response.json["error"]["code"] == "authentication_required"
    assert response.headers["Cache-Control"] == "no-store"


def test_csrf_is_required_for_authenticated_writes(client, user_factory, authenticate):
    user = user_factory()
    headers = authenticate(user)

    rejected = client.post("/api/notifications/read")
    accepted = client.post("/api/notifications/read", headers=headers)

    assert rejected.status_code == 403
    assert rejected.json["error"]["code"] == "csrf_failed"
    assert accepted.status_code == 200


def test_login_creates_cookie_session_without_returning_token(client, user_factory):
    user = user_factory()
    response = client.post(
        "/api/auth/login", json={"email": user.email, "password": "a-secure-password"}
    )

    assert response.status_code == 200
    assert response.json["user"]["id"] == user.id
    assert "token" not in response.json
    cookies = response.headers.getlist("Set-Cookie")
    assert any("riffmatch_session=" in value and "HttpOnly" in value for value in cookies)
    assert any("csrf_token=" in value for value in cookies)


def test_logout_revokes_session_and_deletes_csrf_cookie(client, user_factory, authenticate):
    user = user_factory()
    headers = authenticate(user)

    response = client.post("/api/auth/logout", headers=headers)
    after_logout = client.get("/api/auth/session")

    assert response.status_code == 200
    assert after_logout.status_code == 401
    assert any(
        "csrf_token=" in value and ("Max-Age=0" in value or "Expires=" in value)
        for value in response.headers.getlist("Set-Cookie")
    )


def test_registration_rejects_password_shorter_than_twelve_characters(client):
    import json

    profile = {
        "email": "short@example.com",
        "password": "only-eleven",
        "name": "Short Password",
        "description": "Test",
        "country": "Brazil",
        "state": "Sao Paulo",
        "city": "Sao Paulo",
        "birth_date": "1990-01-01",
        "band_type": "both",
        "search_range": "city",
        "instruments": ["Guitar"],
        "genres": ["Rock"],
    }
    response = client.post("/api/auth/register", data={"data": json.dumps(profile)})

    assert response.status_code == 400
    assert "12" in response.json["error"]["message"]


def test_login_rate_limit_is_enforced(tmp_path):
    test_secret_key = "x" * 64
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": test_secret_key,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SQLALCHEMY_ENGINE_OPTIONS": {},
            "SESSION_TYPE": "cachelib",
            "RATELIMIT_ENABLED": True,
            "RATELIMIT_STORAGE_URI": "memory://",
            "SOCKETIO_MESSAGE_QUEUE": None,
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
        }
    )
    with application.app_context():
        db.create_all()
        rate_client = application.test_client()
        malformed_registration = rate_client.post("/api/auth/register", data={"data": "[]"})
        assert malformed_registration.status_code == 400
        for _ in range(10):
            assert (
                rate_client.post(
                    "/api/auth/login",
                    json={"email": "attacker@example.com", "password": "invalid-password"},
                ).status_code
                == 401
            )
        limited = rate_client.post(
            "/api/auth/login",
            json={"email": "attacker@example.com", "password": "invalid-password"},
        )
        assert limited.status_code == 429
        assert limited.json["error"]["code"] == "rate_limited"
        db.drop_all()


def test_upload_rejects_fake_image_and_reencodes_valid_image(app):
    with app.app_context():
        fake = FileStorage(stream=io.BytesIO(b"not-an-image"), filename="fake.jpg")
        try:
            save_photo(fake)
            assert False, "fake image should be rejected"
        except ApiError as exc:
            assert exc.code == "invalid_photo"

        source = io.BytesIO()
        Image.new("RGB", (32, 32), "red").save(source, format="PNG")
        source.seek(0)
        key = save_photo(FileStorage(stream=source, filename="avatar.png"))
        assert key.startswith("profiles/") and key.endswith(".jpg")
        with Image.open(os.path.join(app.config["UPLOAD_FOLDER"], key)) as stored:
            assert stored.format == "JPEG"


def test_upload_strips_exif_and_limits_dimensions(app):
    with app.app_context():
        source = io.BytesIO()
        exif = Image.Exif()
        exif[0x010E] = "private metadata"
        Image.new("RGB", (32, 32), "blue").save(source, format="JPEG", exif=exif)
        source.seek(0)
        key = save_photo(FileStorage(stream=source, filename="../../avatar.jpg"))
        assert ".." not in key
        with Image.open(os.path.join(app.config["UPLOAD_FOLDER"], key)) as stored:
            assert not stored.getexif()

        app.config["MAX_IMAGE_DIMENSION"] = 16
        too_large = io.BytesIO()
        Image.new("RGB", (32, 32), "red").save(too_large, format="PNG")
        too_large.seek(0)
        resized_key = save_photo(FileStorage(stream=too_large, filename="large.png"))
        with Image.open(os.path.join(app.config["UPLOAD_FOLDER"], resized_key)) as resized:
            assert resized.width <= 16
            assert resized.height <= 16

        app.config["MAX_IMAGE_SOURCE_PIXELS"] = 100
        source_pixels = io.BytesIO()
        Image.new("RGB", (11, 10), "green").save(source_pixels, format="PNG")
        source_pixels.seek(0)
        try:
            save_photo(FileStorage(stream=source_pixels, filename="pixels.png"))
            assert False, "excessive source pixels should be rejected"
        except ApiError as exc:
            assert exc.code == "invalid_photo"
