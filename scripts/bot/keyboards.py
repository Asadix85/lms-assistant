"""دکمه‌های inline بات — چیدمان بهینه برای موبایل."""
import os

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

MINI_APP_URL = os.environ.get(
    "TELEGRAM_MINI_APP_URL",
    "https://app8931423726.tgcloud.ai/",
)


def main_dashboard() -> InlineKeyboardMarkup:
    """داشبورد اصلی — ۲ ستون × ۳ ردیف."""
    keyboard = [
        [
            InlineKeyboardButton(
                text="🚀 ورود به مینی‌اپ Uimate",
                web_app=WebAppInfo(url=MINI_APP_URL),
            ),
        ],
        [
            InlineKeyboardButton(text="📋 تکالیف امروز", callback_data="today"),
            InlineKeyboardButton(text="📅 ددلاین‌های هفته", callback_data="week"),
        ],
        [
            InlineKeyboardButton(text="🎯 کوئرا", callback_data="quera"),
            InlineKeyboardButton(text="📢 پست‌ها", callback_data="posts"),
        ],
        [
            InlineKeyboardButton(text="📊 آمار", callback_data="stats"),
            InlineKeyboardButton(text="🔄 به‌روزرسانی", callback_data="refresh"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def back_button() -> InlineKeyboardMarkup:
    """دکمه بازگشت + refresh در کنار."""
    keyboard = [
        [
            InlineKeyboardButton(text="🔙 بازگشت", callback_data="back"),
            InlineKeyboardButton(text="🔄 تازه‌سازی", callback_data="refresh"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)