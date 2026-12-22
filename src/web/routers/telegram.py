"""API احراز هویت و اتصال حساب برای Telegram Mini App."""

from __future__ import annotations

import uuid
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from src.services.lms_assistant import LMSAssistant
from src.storage.repositories.user_repo import UserRepository
from src.web.deps import get_current_user
from src.web.lms_cookies import dump_httpx_cookies
from src.web.rate_limit import SlidingWindowLimiter
from src.web.routers.auth import _maybe_bootstrap_admin
from src.web.security import new_session_token, utcnow_iso
from src.web.telegram_auth import (
    bot_token,
    expires_sql,
    hash_link_code,
    new_link_code,
    verify_init_data,
)

router = APIRouter()
telegram_link_ip_limiter = SlidingWindowLimiter(max_calls=8, window_seconds=15 * 60)
telegram_link_user_limiter = SlidingWindowLimiter(max_calls=5, window_seconds=15 * 60)
telegram_login_ip_limiter = SlidingWindowLimiter(max_calls=8, window_seconds=15 * 60)
telegram_login_user_limiter = SlidingWindowLimiter(max_calls=5, window_seconds=15 * 60)


class TelegramAuthBody(BaseModel):
    init_data: str = Field(..., min_length=1, max_length=16_384)
    link_code: str | None = Field(default=None, min_length=8, max_length=8, pattern="^[A-HJ-NP-Z2-9]{8}$")
    lms_username: str | None = Field(default=None, min_length=1, max_length=128)
    lms_password: str | None = Field(default=None, min_length=1, max_length=256)


@router.post("/link-code")
async def create_link_code(request: Request) -> dict:
    """ساخت کد کوتاه‌عمر از نشست وبِ از قبل احرازشده."""
    origin = request.headers.get("origin")
    request_host = request.headers.get("host", "").lower()
    if not origin or urlsplit(origin).netloc.lower() != request_host:
        raise HTTPException(status_code=403, detail="درخواست از مبدأ نامعتبر رد شد.")

    user = get_current_user(request)
    db = request.app.state.db
    code = new_link_code()
    now = utcnow_iso()
    with db.transaction() as conn:
        conn.execute(
            "DELETE FROM telegram_link_codes WHERE user_id = ? AND consumed_at IS NULL",
            (user["id"],),
        )
        conn.execute(
            """
            INSERT INTO telegram_link_codes
                (id, user_id, code_hash, expires_at, consumed_at, created_at)
            VALUES (?, ?, ?, ?, NULL, ?)
            """,
            (str(uuid.uuid4()), user["id"], hash_link_code(code), expires_sql(10), now),
        )
    return {
        "ok": True,
        "code": code,
        "expires_in_seconds": 600,
        "message": "این کد را فقط در مینی‌اپ رسمی Uimate وارد کنید و با کسی به اشتراک نگذارید.",
    }


@router.post("/auth")
async def authenticate_mini_app(request: Request, body: TelegramAuthBody) -> dict:
    """اتصال یک‌باره هویت Telegram به حساب موجود Uimate و صدور Bearer session."""
    try:
        identity = verify_init_data(body.init_data, bot_token())
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    db = request.app.state.db

    # First-time Mini App login: verify LMS credentials and bind the verified
    # Telegram identity to the matching Uimate account. Existing links remain
    # passwordless on subsequent launches.
    if not body.link_code:
        linked = db.fetch_one(
            "SELECT user_id FROM telegram_accounts WHERE telegram_user_id = ?",
            (identity["telegram_user_id"],),
        )
        if not linked:
            username = (body.lms_username or "").strip()
            password = body.lms_password or ""
            if not username or not password:
                raise HTTPException(
                    status_code=400,
                    detail="برای ورود اولیه، نام کاربری و رمز عبور LMS را وارد کنید.",
                )

            forwarded_for = request.headers.get("x-forwarded-for", "")
            client_ip = forwarded_for.split(",")[0].strip() if forwarded_for else (
                request.client.host if request.client else "unknown"
            )
            if not telegram_login_ip_limiter.allow(f"telegram-login-ip:{client_ip}"):
                raise HTTPException(status_code=429, detail="تلاش‌های ورود زیاد است. کمی بعد دوباره امتحان کنید.")
            if not telegram_login_user_limiter.allow(f"telegram-login-user:{username.lower()}"):
                raise HTTPException(status_code=429, detail="تلاش برای این حساب زیاد است. کمی بعد دوباره امتحان کنید.")

            assistant = LMSAssistant(username, password)
            try:
                authenticated = assistant.login()
            except Exception as exc:
                raise HTTPException(status_code=503, detail="ارتباط با سامانه LMS برقرار نشد. دوباره تلاش کنید.") from exc
            if not authenticated:
                raise HTTPException(status_code=401, detail="نام کاربری یا رمز عبور LMS نادرست است.")

            repo = UserRepository(db)
            try:
                repo.delete_expired_sessions()
            except Exception:
                pass
            user = repo.upsert_from_lms_login(
                lms_username=username,
                full_name=assistant.full_name,
                lms_user_id=assistant.user_id,
            )
            if int(user.get("is_active") if user.get("is_active") is not None else 1) == 0:
                raise HTTPException(status_code=403, detail="حساب شما توسط مدیر غیرفعال شده است.")
            user = _maybe_bootstrap_admin(repo, user)

            now = utcnow_iso()
            telegram_id = identity["telegram_user_id"]
            try:
                with db.transaction() as conn:
                    by_telegram = conn.execute(
                        "SELECT user_id FROM telegram_accounts WHERE telegram_user_id = ?",
                        (telegram_id,),
                    ).fetchone()
                    by_user = conn.execute(
                        "SELECT telegram_user_id FROM telegram_accounts WHERE user_id = ?",
                        (user["id"],),
                    ).fetchone()
                    if by_telegram and str(by_telegram["user_id"]) != str(user["id"]):
                        raise HTTPException(status_code=409, detail="این حساب تلگرام قبلاً به حساب دیگری متصل شده است.")
                    if by_user and str(by_user["telegram_user_id"]) != telegram_id:
                        raise HTTPException(status_code=409, detail="این حساب LMS به یک حساب تلگرام دیگر متصل است.")
                    if by_telegram:
                        conn.execute(
                            "UPDATE telegram_accounts SET username = ?, first_name = ?, last_seen_at = ? WHERE telegram_user_id = ?",
                            (identity["username"], identity["first_name"], now, telegram_id),
                        )
                    else:
                        conn.execute(
                            """INSERT INTO telegram_accounts
                               (telegram_user_id, user_id, username, first_name, linked_at, last_seen_at)
                               VALUES (?, ?, ?, ?, ?, ?)""",
                            (telegram_id, user["id"], identity["username"], identity["first_name"], now, now),
                        )
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(status_code=409, detail="اتصال حساب تلگرام انجام نشد؛ دوباره تلاش کنید.") from exc

            repo.save_secrets(
                user["id"],
                lms_password=password,
                lms_cookies_json=dump_httpx_cookies(assistant.client.cookies),
            )
            db.execute(
                "DELETE FROM web_sessions WHERE user_id = ? AND user_agent = 'Telegram Mini App'",
                (user["id"],),
            )
            db.execute("DELETE FROM telegram_proxy_sessions WHERE user_id = ?", (user["id"],))
            db.execute("DELETE FROM telegram_proxy_tickets WHERE user_id = ?", (user["id"],))
            db.connection.commit()
            access_token = new_session_token()
            repo.create_session(user["id"], access_token, user_agent="Telegram Mini App", days=1)
            request.app.state.session.bind_assistant(user["id"], assistant)
            return {
                "ok": True,
                "access_token": access_token,
                "token_type": "Bearer",
                "expires_in": 24 * 60 * 60,
                "user": {
                    "id": user["id"],
                    "full_name": user.get("full_name") or "",
                    "username": user.get("lms_username") or "",
                    "role": user.get("role") or "user",
                },
            }

        user_id = str(linked["user_id"])
        repo = UserRepository(db)
        user = repo.get_by_id(user_id)
        if not user or int(user.get("is_active") if user.get("is_active") is not None else 1) == 0:
            raise HTTPException(status_code=403, detail="حساب Uimate فعال نیست.")
        # Re-evaluate environment-configured admin access on every Telegram login.
        # This also upgrades already-linked accounts after LMS_ADMIN_USERNAMES changes.
        user = _maybe_bootstrap_admin(repo, user)
        now = utcnow_iso()
        db.execute(
            "UPDATE telegram_accounts SET username = ?, first_name = ?, last_seen_at = ? WHERE telegram_user_id = ?",
            (identity["username"], identity["first_name"], now, identity["telegram_user_id"]),
        )
        db.execute(
            "DELETE FROM web_sessions WHERE user_id = ? AND user_agent = 'Telegram Mini App'",
            (user_id,),
        )
        db.execute("DELETE FROM telegram_proxy_sessions WHERE user_id = ?", (user_id,))
        db.execute("DELETE FROM telegram_proxy_tickets WHERE user_id = ?", (user_id,))
        db.connection.commit()
        access_token = new_session_token()
        UserRepository(db).create_session(
            user_id, access_token, user_agent="Telegram Mini App", days=1
        )
        return {
            "ok": True,
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": 24 * 60 * 60,
            "user": {
                "id": user["id"],
                "full_name": user.get("full_name") or "",
                "username": user.get("lms_username") or "",
                "role": user.get("role") or "user",
            },
        }

    forwarded_for = request.headers.get("x-forwarded-for", "")
    client_ip = forwarded_for.split(",")[0].strip() if forwarded_for else (
        request.client.host if request.client else "unknown"
    )
    ip_key = f"telegram-link-ip:{client_ip}"
    user_key = f"telegram-link-user:{identity['telegram_user_id']}"
    if not telegram_link_ip_limiter.allow(ip_key) or not telegram_link_user_limiter.allow(user_key):
        raise HTTPException(
            status_code=429,
            detail="تعداد تلاش‌های اتصال زیاد است. کمی بعد دوباره امتحان کنید.",
        )

    code_hash = hash_link_code(body.link_code)
    now = utcnow_iso()
    user_id: str | None = None

    try:
        with db.transaction() as conn:
            code_row = conn.execute(
                """
                SELECT id, user_id FROM telegram_link_codes
                 WHERE code_hash = ? AND consumed_at IS NULL AND expires_at >= ?
                """,
                (code_hash, now),
            ).fetchone()
            if not code_row:
                raise HTTPException(
                    status_code=400,
                    detail="کد اتصال نامعتبر یا منقضی شده است. از سایت Uimate کد تازه بگیرید.",
                )

            user_id = str(code_row["user_id"])
            user_row = conn.execute(
                "SELECT id, is_active FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if not user_row or int(user_row["is_active"] or 0) == 0:
                raise HTTPException(status_code=403, detail="حساب Uimate فعال نیست.")

            telegram_id = identity["telegram_user_id"]
            by_telegram = conn.execute(
                "SELECT user_id FROM telegram_accounts WHERE telegram_user_id = ?",
                (telegram_id,),
            ).fetchone()
            by_uimate = conn.execute(
                "SELECT telegram_user_id FROM telegram_accounts WHERE user_id = ?",
                (user_id,),
            ).fetchone()

            if by_telegram and str(by_telegram["user_id"]) != user_id:
                raise HTTPException(
                    status_code=409,
                    detail="این حساب تلگرام قبلاً به یک حساب Uimate دیگر متصل شده است.",
                )
            if by_uimate and str(by_uimate["telegram_user_id"]) != telegram_id:
                raise HTTPException(
                    status_code=409,
                    detail="حساب Uimate شما به یک حساب تلگرام دیگر متصل است. ابتدا آن را از تنظیمات قطع کنید.",
                )

            if by_telegram:
                conn.execute(
                    """
                    UPDATE telegram_accounts
                       SET username = ?, first_name = ?, last_seen_at = ?
                     WHERE telegram_user_id = ?
                    """,
                    (identity["username"], identity["first_name"], now, telegram_id),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO telegram_accounts
                        (telegram_user_id, user_id, username, first_name, linked_at, last_seen_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        telegram_id,
                        user_id,
                        identity["username"],
                        identity["first_name"],
                        now,
                        now,
                    ),
                )

            consumed = conn.execute(
                """
                UPDATE telegram_link_codes SET consumed_at = ?
                 WHERE id = ? AND consumed_at IS NULL
                """,
                (now, code_row["id"]),
            )
            if consumed.rowcount != 1:
                raise HTTPException(status_code=400, detail="کد اتصال قبلاً استفاده شده است.")
    except HTTPException:
        raise

    repo = UserRepository(db)
    user = repo.get_by_id(user_id)
    if not user or int(user.get("is_active") if user.get("is_active") is not None else 1) == 0:
        raise HTTPException(status_code=403, detail="حساب Uimate فعال نیست.")

    db.execute(
        "DELETE FROM web_sessions WHERE user_id = ? AND user_agent = 'Telegram Mini App'",
        (user_id,),
    )
    db.execute("DELETE FROM telegram_proxy_sessions WHERE user_id = ?", (user_id,))
    db.execute("DELETE FROM telegram_proxy_tickets WHERE user_id = ?", (user_id,))
    db.connection.commit()
    access_token = new_session_token()
    repo.create_session(
        user_id,
        access_token,
        user_agent="Telegram Mini App",
        days=1,
    )

    return {
        "ok": True,
        "access_token": access_token,
        "token_type": "Bearer",
        "expires_in": 24 * 60 * 60,
        "user": {
            "id": user["id"],
            "full_name": user.get("full_name") or "",
            "username": user.get("lms_username") or "",
            "role": user.get("role") or "user",
        },
    }


@router.get("/me")
async def telegram_me(request: Request) -> dict:
    user = get_current_user(request)
    db = request.app.state.db
    link = db.fetch_one(
        """
        SELECT telegram_user_id, username, first_name, linked_at
          FROM telegram_accounts WHERE user_id = ?
        """,
        (user["id"],),
    )
    return {
        "ok": True,
        "user": {
            "id": user["id"],
            "full_name": user.get("full_name") or "",
            "username": user.get("lms_username") or "",
            "role": user.get("role") or "user",
        },
        "telegram": link,
    }


@router.delete("/link")
async def unlink_telegram(request: Request) -> dict:
    user = get_current_user(request)
    db = request.app.state.db
    db.execute("DELETE FROM telegram_accounts WHERE user_id = ?", (user["id"],))
    db.execute(
        "DELETE FROM web_sessions WHERE user_id = ? AND user_agent = 'Telegram Mini App'",
        (user["id"],),
    )
    db.execute("DELETE FROM telegram_proxy_sessions WHERE user_id = ?", (user["id"],))
    db.execute("DELETE FROM telegram_proxy_tickets WHERE user_id = ?", (user["id"],))
    db.connection.commit()
    return {"ok": True}
