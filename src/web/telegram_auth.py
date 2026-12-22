"""Telegram Mini App identity verification and one-time account linking."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def utcnow_sql() -> str:
    return utcnow().strftime("%Y-%m-%d %H:%M:%S")


def expires_sql(minutes: int) -> str:
    return (utcnow() + timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")


def hash_link_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def verify_init_data(
    init_data: str,
    bot_token: str,
    *,
    max_age_seconds: int = 600,
) -> dict:
    """Verify Telegram WebApp initData using Telegram's documented HMAC scheme."""
    if not bot_token:
        raise ValueError("Telegram Mini App هنوز روی سرور پیکربندی نشده است.")
    if not init_data or len(init_data) > 16_384:
        raise ValueError("اطلاعات احراز هویت تلگرام نامعتبر است.")

    pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
    data: dict[str, str] = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("اطلاعات احراز هویت تلگرام تکراری است.")
        data[key] = value

    received_hash = data.pop("hash", "")
    if not received_hash or len(received_hash) != 64:
        raise ValueError("امضای تلگرام وجود ندارد.")

    check_string = "\n".join(f"{key}={data[key]}" for key in sorted(data))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_hash, received_hash):
        raise ValueError("امضای اطلاعات تلگرام معتبر نیست.")

    try:
        auth_date = int(data["auth_date"])
        telegram_user = json.loads(data["user"])
        telegram_user_id = str(int(telegram_user["id"]))
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("اطلاعات کاربر تلگرام ناقص است.") from exc

    now = int(utcnow().timestamp())
    if auth_date > now + 60 or now - auth_date > max_age_seconds:
        raise ValueError("اطلاعات ورود تلگرام منقضی شده است. مینی‌اپ را دوباره باز کنید.")
    if not telegram_user_id or telegram_user_id == "0":
        raise ValueError("شناسه کاربر تلگرام معتبر نیست.")

    return {
        "telegram_user_id": telegram_user_id,
        "username": str(telegram_user.get("username") or "")[:64] or None,
        "first_name": str(telegram_user.get("first_name") or "")[:128] or None,
        "auth_date": auth_date,
    }


def new_link_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(8))


def bot_token() -> str:
    from config.settings import settings

    return (settings.telegram_bot_token or os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
