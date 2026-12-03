"""مدیریت احراز هویت Quera — کوکی نشست مرورگر (دور زدن کپچا).

کوئرا برای نشست دو کوکی استفاده می‌کند:
  - ``session_id``  کلید اصلی نشست
  - ``USER_ID``     شناسهٔ کاربر (برای بعضی مسیرها لازم است)

نکته: نام کوکی ``sessionid`` (سبک جنگو) نیست؛ هر جا آن نام بود باگ است.
"""
from __future__ import annotations

import re
from pathlib import Path

from loguru import logger

from src.core.quera_client import QueraHttpClient

VERIFY_PATHS = ("/course", "/dashboard")
LOGIN_MARKERS = ("/accounts/login", "/login/")


def parse_quera_cookies(raw: str) -> dict[str, str]:
    """استخراج session_id و USER_ID از قالب‌های مختلف ورودی.

    قالب‌های پذیرفته‌شده:
      - مقدار خالی: ``abc123…``                     → session_id
      - جفت: ``session_id=abc; USER_ID=xyz``
      - تک: ``session_id=abc``
      - کپی هدر: ``Cookie: session_id=abc; USER_ID=xyz``
      - چندخطی (کپی از DevTools)
    """
    text = (raw or "").strip()
    if not text:
        return {}
    if text.lower().startswith("cookie:"):
        text = text[len("cookie:"):].strip()

    out: dict[str, str] = {}
    if "=" in text:
        for part in re.split(r"[;\n]+", text):
            part = part.strip()
            if not part or "=" not in part:
                continue
            key, _, val = part.partition("=")
            key = key.strip().lower()
            val = val.strip().strip('"')
            if key in ("session_id", "sessionid") and val:
                out["session_id"] = val
            elif key == "user_id" and val:
                out["user_id"] = val
        if out.get("session_id"):
            return out

    bare = text.split(";")[0].split("\n")[0].strip()
    if bare and "=" not in bare:
        out["session_id"] = bare
    return out


class QueraAuth:
    """ورود به Quera با کوکی نشست (session_id + USER_ID)."""

    def __init__(self, client: QueraHttpClient) -> None:
        self.client = client
        self._authenticated = False
        self._identifier: str | None = None
        self.cookie_file = Path("quera_cookie.txt")

    @property
    def is_authenticated(self) -> bool:
        return self._authenticated

    @property
    def identifier(self) -> str | None:
        return self._identifier

    # ---------- کوکی‌ها ----------
    def _apply_cookies(self, cookies: dict[str, str]) -> None:
        jar = self.client._client.cookies
        jar.set("session_id", cookies["session_id"], domain=".quera.org")
        if cookies.get("user_id"):
            jar.set("USER_ID", cookies["user_id"], domain=".quera.org")

    @staticmethod
    def _looks_logged_in(resp) -> bool:
        return resp.status_code == 200 and not any(m in str(resp.url) for m in LOGIN_MARKERS)

    def verify_cookies(self, cookies: dict[str, str]) -> bool:
        """آزمون اعتبار کوکی بدون تغییر وضعیت داخلی."""
        if not cookies.get("session_id"):
            return False
        self._apply_cookies(cookies)
        for path in VERIFY_PATHS:
            try:
                resp = self.client.get(path)
            except Exception:
                continue
            if self._looks_logged_in(resp):
                return True
        return False

    def login_with_cookies(self, cookies: dict[str, str]) -> bool:
        if not cookies.get("session_id"):
            logger.error("کوکی کوئرا خالی است (session_id پیدا نشد)")
            return False
        self._apply_cookies(cookies)
        for path in VERIFY_PATHS:
            try:
                resp = self.client.get(path)
            except Exception as e:
                logger.warning("خطا در بررسی کوکی {}: {}", path, e)
                continue
            if self._looks_logged_in(resp):
                self._authenticated = True
                self._identifier = cookies.get("user_id") or "cookie"
                logger.success("✅ ورود به کوئرا با کوکی موفق بود ({})", path)
                return True
        logger.error("کوکی کوئرا نامعتبر یا منقضی است")
        self._authenticated = False
        return False

    def login_with_cookie(self, raw: str) -> bool:
        """رابط سازگار: رشتهٔ خام یا جفت کوکی را می‌پذیرد."""
        return self.login_with_cookies(parse_quera_cookies(raw))

    # ---------- رابط قدیمی ----------
    def login(self, identifier: str, password: str) -> bool:
        """در این پروژه ``password`` همان کوکی نشست ذخیره‌شده است.

        اولویت: ۱) مقدار داده‌شده  ۲) فایل quera_cookie.txt
        """
        cookies = parse_quera_cookies(password)
        if cookies.get("session_id") and self.login_with_cookies(cookies):
            return True
        try:
            if self.cookie_file.exists():
                file_cookies = parse_quera_cookies(
                    self.cookie_file.read_text(encoding="utf-8")
                )
                if file_cookies.get("session_id") and self.login_with_cookies(file_cookies):
                    logger.info("کوکی کوئرا از فایل بارگذاری شد")
                    return True
        except Exception as e:
            logger.warning("خطا در خواندن فایل کوکی کوئرا: {}", e)
        logger.warning("ورود به کوئرا ناموفق — از تنظیمات → اتصال کوئرا دوباره وصل شو")
        return False

    def verify(self) -> bool:
        if not self._authenticated:
            return False
        try:
            return self._looks_logged_in(self.client.get("/course"))
        except Exception:
            return False

    def logout(self) -> None:
        self._authenticated = False
        self._identifier = None