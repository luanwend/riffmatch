-- Execute against a representative MySQL dataset after `flask --app app db upgrade`.
-- Replace the sample identifiers and confirm that the composite indexes below are chosen.

EXPLAIN ANALYZE
SELECT id
FROM users
WHERE country = 'Brazil' AND state = 'Sao Paulo' AND city = 'Sao Paulo'
  AND (created_at < NOW() OR (created_at = NOW() AND id < 1000000))
ORDER BY created_at DESC, id DESC
LIMIT 31;

EXPLAIN ANALYZE
SELECT id, sender_id, receiver_id, content, created_at
FROM direct_messages
WHERE conversation_id = 1 AND id < 1000000
ORDER BY id DESC
LIMIT 51;

EXPLAIN ANALYZE
SELECT id, sender_id, content, created_at
FROM band_messages
WHERE band_id = 1 AND id < 1000000
ORDER BY id DESC
LIMIT 51;

EXPLAIN ANALYZE
SELECT id, type, actor_id, band_id, is_read, created_at
FROM notifications
WHERE user_id = 1 AND id < 1000000
ORDER BY id DESC
LIMIT 31;

EXPLAIN ANALYZE
SELECT id
FROM band_invites
WHERE invitee_id = 1 AND status = 'pending';
