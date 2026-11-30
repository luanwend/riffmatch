import json

import pytest

from app import create_app
from config import selected_config
from extensions import db
from models import UserGenre, UserInstrument
from pagination import encode_cursor


def test_ci_style_pytest_import_path_is_configured():
    assert create_app is not None


def test_unknown_environment_and_backends_fail_closed(monkeypatch):
    monkeypatch.setenv("APP_ENV", "misspelled-production")
    with pytest.raises(RuntimeError, match="Unknown APP_ENV"):
        selected_config()

    monkeypatch.setenv("APP_ENV", "test")
    with pytest.raises(RuntimeError, match="STORAGE_BACKEND"):
        create_app({"STORAGE_BACKEND": "unknown"})
    with pytest.raises(RuntimeError, match="SESSION_TYPE"):
        create_app({"SESSION_TYPE": "unknown"})


def test_http_exceptions_keep_their_status_and_json_shape(client):
    response = client.post("/api/options")

    assert response.status_code == 405
    assert response.json["error"]["code"] == "method_not_allowed"


def test_authenticated_session_without_csrf_token_is_rejected(client, user_factory):
    user = user_factory()
    with client.session_transaction() as session:
        session["user_id"] = user.id

    response = client.post("/api/notifications/read")

    assert response.status_code == 403
    assert response.json["error"]["code"] == "csrf_failed"


def test_invalid_session_user_id_is_treated_as_unauthenticated(client):
    with client.session_transaction() as session:
        session["user_id"] = "not-an-integer"

    response = client.get("/api/friends")

    assert response.status_code == 401
    assert response.json["error"]["code"] == "authentication_required"


def test_login_rotates_existing_session_id(client, user_factory):
    user = user_factory()
    with client.session_transaction() as session:
        session["pre_authentication_data"] = "attacker-controlled"
    previous_session_id = client.get_cookie("riffmatch_session").value

    response = client.post(
        "/api/auth/login", json={"email": user.email, "password": "a-secure-password"}
    )
    current_session_id = client.get_cookie("riffmatch_session").value

    assert response.status_code == 200
    assert current_session_id != previous_session_id


@pytest.mark.parametrize("payload", [[], "text", 42])
def test_registration_rejects_non_object_form_data(client, payload):
    response = client.post("/api/auth/register", data={"data": json.dumps(payload)})

    assert response.status_code == 400


def test_profile_list_fields_must_be_arrays(client):
    profile = {
        "email": "arrays@example.com",
        "password": "a-secure-password",
        "name": "Array Test",
        "description": "Test",
        "country": "Brazil",
        "state": "Sao Paulo",
        "city": "Sao Paulo",
        "birth_date": "1990-01-01",
        "band_type": "both",
        "search_range": "city",
        "instruments": ["Guitar"],
        "genres": "Rock",
    }

    response = client.post("/api/auth/register", data={"data": json.dumps(profile)})

    assert response.status_code == 400
    assert "arrays" in response.json["error"]["message"]


def test_profile_update_reuses_unchanged_unique_items(client, user_factory, authenticate):
    user = user_factory()
    user.instruments.append(UserInstrument(name="Guitar"))
    user.genres.append(UserGenre(name="Rock"))
    db.session.commit()
    headers = authenticate(user)
    profile = {
        "name": user.name,
        "description": user.description,
        "country": user.country,
        "state": user.state,
        "city": user.city,
        "birth_date": user.birth_date.isoformat(),
        "band_type": user.band_type,
        "search_range": user.search_range,
        "instruments": ["Guitar"],
        "genres": ["Rock"],
        "artists": [],
        "cover_bands": [],
    }

    response = client.put("/api/users/me", data={"data": json.dumps(profile)}, headers=headers)

    assert response.status_code == 200
    assert UserInstrument.query.filter_by(user_id=user.id, name="Guitar").count() == 1
    assert UserGenre.query.filter_by(user_id=user.id, name="Rock").count() == 1


def test_non_object_json_and_invalid_target_do_not_raise_500(client, user_factory, authenticate):
    user = user_factory()
    headers = authenticate(user)

    non_object = client.post("/api/swipes", json=[], headers=headers)
    invalid_target = client.post(
        "/api/swipes", json={"action": "like", "target_id": []}, headers=headers
    )

    assert non_object.status_code == 400
    assert invalid_target.status_code == 400


def test_signed_cursor_with_invalid_types_returns_400(client, user_factory, authenticate):
    user = user_factory()
    authenticate(user)
    notification_cursor = encode_cursor("not-an-integer")
    discovery_cursor = encode_cursor("not-a-date", user.id)

    notification_response = client.get(f"/api/notifications?cursor={notification_cursor}")
    discovery_response = client.get(f"/api/discover?cursor={discovery_cursor}")

    assert notification_response.status_code == 400
    assert notification_response.json["error"]["code"] == "invalid_cursor"
    assert discovery_response.status_code == 400
    assert discovery_response.json["error"]["code"] == "invalid_cursor"
