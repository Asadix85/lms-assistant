"""Private bridge for the Telegram serverless bot."""
from __future__ import annotations

import hmac
import os
from html import escape
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from src.storage.repositories.assignment_repo import AssignmentRepository
from src.storage.repositories.course_repo import CourseRepository
from src.storage.repositories.event_repo import EventRepository
from src.storage.repositories.post_repo import PostRepository

router = APIRouter()


class BotAction(BaseModel):
    telegram_user_id: str = Field(..., min_length=1, max_length=32)
    action: str = Field(..., pattern="^(assignments|posts|events|courses|manual|sync|settings|logout)$")


def _user(request: Request, telegram_user_id: str) -> dict:
    row = request.app.state.db.fetch_one(
        """SELECT u.* FROM users u
           JOIN telegram_accounts t ON t.user_id = u.id
           WHERE t.telegram_user_id = ?""",
        (str(telegram_user_id),),
    )
    if not row or int(row.get("is_active") if row.get("is_active") is not None else 1) == 0:
        raise HTTPException(status_code=403, detail="حساب تلگرام به حساب فعال Uimate متصل نیست.")
    return row


def _date(value) -> str:
    if not value:
        return "بدون تاریخ"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    return str(value)[:16].replace("T", " ")


@router.post("/action")
async def telegram_bot_action(request: Request, body: BotAction) -> dict:
    expected = os.environ.get("UIMATE_TELEGRAM_BOT_SECRET", "")
    supplied = request.headers.get("x-uimate-bot-secret", "")
    if not expected or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="درخواست ربات معتبر نیست.")

    user = _user(request, body.telegram_user_id)
    uid = str(user["id"])
    db = request.app.state.db
    action = body.action

    if action == "assignments":
        rows = AssignmentRepository(db, uid).get_upcoming(limit=12)
        lines = [f"• <b>{escape(str(a.title))}</b> — {_date(a.deadline)}" for a in rows]
        return {"ok": True, "title": "📋 تکالیف", "text": "\n".join(lines) or "تکلیف بازی وجود ندارد."}

    if action == "posts":
        rows = PostRepository(db, uid).get_all()[:10]
        lines = [f"• <b>{escape(str(p.author or 'بدون نام'))}</b>: {escape(str(p.text or '').strip()[:240])}" for p in rows]
        return {"ok": True, "title": "📢 پیام‌های وال", "text": "\n\n".join(lines) or "پیامی ثبت نشده است."}

    if action == "events":
        rows = EventRepository(db, uid).get_all()[:12]
        lines = [f"• <b>{escape(str(e.title))}</b> — {_date(e.start_at)}" for e in rows]
        return {"ok": True, "title": "📅 رویدادها و مهلت‌ها", "text": "\n".join(lines) or "رویدادی ثبت نشده است."}

    if action == "courses":
        rows = CourseRepository(db, uid).get_all()
        lines = [f"• {escape(str(c.name))}" for c in rows[:30]]
        return {"ok": True, "title": "📚 درس‌های من", "text": "\n".join(lines) or "درسی ثبت نشده است."}

    if action == "manual":
        return {"ok": True, "title": "➕ افزودن تکلیف دستی", "text": "برای ثبت تکلیف دستی، مینی‌اپ Uimate را باز کن."}

    if action == "sync":
        started = request.app.state.session.start_lms_sync(uid)
        return {"ok": bool(started), "title": "🔄 همگام‌سازی", "text": "همگام‌سازی شروع شد." if started else "همگام‌سازی از قبل در حال اجراست."}

    if action == "settings":
        return {"ok": True, "title": "⚙️ تنظیمات ربات", "text": f"حساب متصل: <b>{escape(str(user.get('full_name') or user.get('lms_username') or 'کاربر'))}</b>\nبرای مدیریت اتصال یا تنظیمات کامل، مینی‌اپ را باز کن."}

    if action == "logout":
        db.execute("DELETE FROM telegram_accounts WHERE telegram_user_id = ?", (str(body.telegram_user_id),))
        db.connection.commit()
        return {"ok": True, "title": "🚪 خروج از حساب", "text": "اتصال تلگرام به حساب Uimate قطع شد. برای استفاده دوباره، مینی‌اپ را باز کن."}

    raise HTTPException(status_code=400, detail="عملیات ناشناخته است.")
