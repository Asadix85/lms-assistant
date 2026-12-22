"""Telegram Mini App initData validation tests."""

import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest

from src.web.telegram_auth import verify_init_data


BOT_TOKEN = "123456:unit-test-token"


def make_init_data(*, auth_date=None, user_id=123456789):
    values = {
        "auth_date": str(auth_date or int(time.time())),
        "query_id": "AAE-test-query",
        "user": json.dumps(
            {"id": user_id, "first_name": "Test", "username": "test_user"},
            separators=(",", ":"),
        ),
    }
    check_string = "\n".join(f"{key}={values[key]}" for key in sorted(values))
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    values["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(values)


def test_valid_init_data_returns_verified_identity():
    result = verify_init_data(make_init_data(), BOT_TOKEN)

    assert result["telegram_user_id"] == "123456789"
    assert result["username"] == "test_user"
    assert result["first_name"] == "Test"


def test_tampered_init_data_is_rejected():
    data = make_init_data().replace("test_user", "attacker")

    with pytest.raises(ValueError, match="امضای"):
        verify_init_data(data, BOT_TOKEN)


def test_stale_init_data_is_rejected():
    data = make_init_data(auth_date=int(time.time()) - 601)

    with pytest.raises(ValueError, match="منقضی"):
        verify_init_data(data, BOT_TOKEN)


def test_future_init_data_is_rejected():
    data = make_init_data(auth_date=int(time.time()) + 120)

    with pytest.raises(ValueError, match="منقضی"):
        verify_init_data(data, BOT_TOKEN)


def test_missing_bot_token_is_rejected():
    with pytest.raises(ValueError, match="پیکربندی"):
        verify_init_data(make_init_data(), "")


def test_duplicate_fields_are_rejected():
    data = make_init_data() + "&auth_date=1"

    with pytest.raises(ValueError, match="تکراری"):
        verify_init_data(data, BOT_TOKEN)
