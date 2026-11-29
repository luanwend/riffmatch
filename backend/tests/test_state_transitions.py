from extensions import db
from models import Band, BandInvite, BandMember, Friendship, Swipe


def test_like_can_only_be_accepted_once(client, user_factory, authenticate):
    sender = user_factory()
    receiver = user_factory()
    db.session.add(
        Swipe(
            swiper_id=sender.id,
            target_id=receiver.id,
            action="like",
            status="pending",
        )
    )
    db.session.commit()
    headers = authenticate(receiver)

    first = client.post(f"/api/likes/{sender.id}/accept", headers=headers)
    second = client.post(f"/api/likes/{sender.id}/accept", headers=headers)

    assert first.status_code == 200
    assert second.status_code == 404
    assert Friendship.query.count() == 1


def test_band_invite_can_only_be_accepted_once(client, user_factory, authenticate):
    owner = user_factory()
    invitee = user_factory()
    band = Band(name="Band", description="", owner_id=owner.id)
    band.members.append(BandMember(user_id=owner.id))
    db.session.add(band)
    db.session.flush()
    invite = BandInvite(
        band_id=band.id,
        inviter_id=owner.id,
        invitee_id=invitee.id,
        status="pending",
    )
    db.session.add(invite)
    db.session.commit()
    headers = authenticate(invitee)

    first = client.post(f"/api/bands/invites/{invite.id}/accept", headers=headers)
    second = client.post(f"/api/bands/invites/{invite.id}/accept", headers=headers)

    assert first.status_code == 200
    assert second.status_code == 404
    assert BandMember.query.filter_by(band_id=band.id, user_id=invitee.id).count() == 1


def test_owner_leaving_transfers_band_to_remaining_member(client, user_factory, authenticate):
    owner = user_factory()
    member = user_factory()
    band = Band(name="Band", description="", owner_id=owner.id)
    band.members.extend([BandMember(user_id=owner.id), BandMember(user_id=member.id)])
    db.session.add(band)
    db.session.commit()
    headers = authenticate(owner)

    response = client.post(f"/api/bands/{band.id}/leave", headers=headers)

    assert response.status_code == 200
    assert db.session.get(Band, band.id).owner_id == member.id
