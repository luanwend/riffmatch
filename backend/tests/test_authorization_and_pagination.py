from extensions import db
from models import DirectConversation, DirectMessage, Friendship


def test_chat_prevents_idor(client, user_factory, authenticate):
    user = user_factory()
    stranger = user_factory()
    authenticate(user)

    response = client.get(f"/api/chat/{stranger.id}/messages")

    assert response.status_code == 403


def test_message_cursor_is_stable(client, user_factory, authenticate):
    user = user_factory()
    friend = user_factory()
    a, b = sorted((user.id, friend.id))
    db.session.add(Friendship(user_a_id=a, user_b_id=b))
    conversation = DirectConversation(user_a_id=a, user_b_id=b)
    db.session.add(conversation)
    db.session.flush()
    for number in range(5):
        db.session.add(
            DirectMessage(
                conversation_id=conversation.id,
                sender_id=user.id,
                receiver_id=friend.id,
                content=f"message-{number}",
            )
        )
    db.session.commit()
    authenticate(user)

    first = client.get(f"/api/chat/{friend.id}/messages?limit=2")
    second = client.get(
        f"/api/chat/{friend.id}/messages?limit=2&cursor={first.json['next_cursor']}"
    )

    assert [item["content"] for item in first.json["items"]] == ["message-3", "message-4"]
    assert [item["content"] for item in second.json["items"]] == ["message-1", "message-2"]
    assert {item["id"] for item in first.json["items"]}.isdisjoint(
        {item["id"] for item in second.json["items"]}
    )
