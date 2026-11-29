from extensions import db, socketio
from models import Band, BandMember


def test_socket_requires_session_and_authorizes_band_room(app, client, user_factory, authenticate):
    member = user_factory()
    stranger = user_factory()
    band = Band(name="Test Band", description="", owner_id=member.id)
    band.members.append(BandMember(user_id=member.id))
    db.session.add(band)
    db.session.commit()

    anonymous_socket = socketio.test_client(app)
    assert not anonymous_socket.is_connected()

    authenticate(stranger)
    stranger_socket = socketio.test_client(app, flask_test_client=client)
    assert stranger_socket.is_connected()
    assert stranger_socket.emit("join_band", {"band_id": band.id}, callback=True) == {"ok": False}
    stranger_socket.disconnect()

    authenticate(member)
    member_socket = socketio.test_client(app, flask_test_client=client)
    assert member_socket.is_connected()
    assert member_socket.emit("join_band", {"band_id": band.id}, callback=True) == {"ok": True}
    member_socket.disconnect()


def test_non_member_cannot_read_or_delete_band(client, user_factory, authenticate):
    owner = user_factory()
    stranger = user_factory()
    band = Band(name="Private Band", description="", owner_id=owner.id)
    band.members.append(BandMember(user_id=owner.id))
    db.session.add(band)
    db.session.commit()
    headers = authenticate(stranger)

    detail = client.get(f"/api/bands/{band.id}")
    messages = client.get(f"/api/bands/{band.id}/messages")
    deletion = client.delete(f"/api/bands/{band.id}", headers=headers)

    assert detail.status_code == 404
    assert messages.status_code == 404
    assert deletion.status_code == 404
