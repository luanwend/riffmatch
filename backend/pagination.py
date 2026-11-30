from flask import current_app, request
from itsdangerous import BadData, URLSafeSerializer

from errors import ApiError


def _serializer():
    return URLSafeSerializer(current_app.config["SECRET_KEY"], salt="riffmatch-cursor-v1")


def encode_cursor(*values):
    return _serializer().dumps(list(values)) if values else None


def decode_cursor(value, expected_size=1, converters=None):
    if not value:
        return None
    try:
        result = _serializer().loads(value)
    except BadData as exc:
        raise ApiError("Invalid pagination cursor.", 400, "invalid_cursor") from exc
    if not isinstance(result, list) or len(result) != expected_size:
        raise ApiError("Invalid pagination cursor.", 400, "invalid_cursor")
    if converters is not None:
        if len(converters) != expected_size:
            raise RuntimeError("Cursor converter count does not match its expected size.")
        try:
            result = [converter(item) for converter, item in zip(converters, result, strict=True)]
        except (TypeError, ValueError, OverflowError) as exc:
            raise ApiError("Invalid pagination cursor.", 400, "invalid_cursor") from exc
    return result


def page_limit(default=30, maximum=100):
    try:
        value = int(request.args.get("limit", default))
    except (TypeError, ValueError) as exc:
        raise ApiError("Invalid page limit.", 400, "invalid_limit") from exc
    if value < 1 or value > maximum:
        raise ApiError(f"Limit must be between 1 and {maximum}.", 400, "invalid_limit")
    return value
