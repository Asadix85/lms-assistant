"""اتصال کوئرا با مرورگر واقعی — کپچا را خود کاربر حل می‌کند.

نصب:
    pip install playwright
    playwright install chromium

اجرا (کد اتصال را از تنظیمات → اتصال کوئرا بگیر):
    python scripts/quera_login.py --token YOUR_TOKEN
    python scripts/quera_login.py --token YOUR_TOKEN --app http://127.0.0.1:8000

بدون اپ (فقط فایل کوکی):
    python scripts/quera_login.py --write-file
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("❌ playwright نصب نیست:\n    pip install playwright && playwright install chromium")
    sys.exit(1)

import httpx

QUERA = "https://quera.org"
LOGIN = f"{QUERA}/accounts/login/"
DASH = f"{QUERA}/dashboard"


def banner(msg: str) -> None:
    print(f"\n{'─' * 58}\n{msg}\n{'─' * 58}")


def grab_session(timeout: int = 600) -> tuple[str, str]:
    """مرورگر واقعی را باز کن تا کاربر لاگین کند؛ کوکی نشست را برگردان."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False, args=["--disable-blink-features=AutomationControlled"])
        ctx = browser.new_context(locale="fa-IR", viewport={"width": 1180, "height": 860})
        page = ctx.new_page()
        page.goto(LOGIN, wait_until="domcontentloaded")

        banner(
            "🌐 مرورگر باز شد.\n"
            "۱) در همین پنجره وارد حساب کوئرا شو.\n"
            "۲) اگر کپچا آمد، خودت حلش کن — کاملاً طبیعی است.\n"
            "۳) بعد از ورود، این پنجره را نبند؛ اسکریپت خودش تشخیص می‌دهد."
        )

        deadline = time.time() + timeout
        last_hint = 0.0
        try:
            while time.time() < deadline:
                page.wait_for_timeout(1200)
                try:
                    cookies = ctx.cookies([QUERA, "https://www.quera.org"])
                except Exception:
                    continue
                sid = next((c["value"] for c in cookies if c["name"] == "session_id" and c["value"]), None)
                uid = next((c["value"] for c in cookies if c["name"] == "USER_ID" and c["value"]), None)
                if sid:
                    try:
                        page.goto(DASH, wait_until="domcontentloaded", timeout=20000)
                        if "/accounts/login" not in page.url:
                            ua = page.evaluate("() => navigator.userAgent")
                            banner("✅ ورود موفق بود. در حال ارسال نشست به دستیار…")
                            pair = f"session_id={sid}" + (f"; USER_ID={uid}" if uid else "")
                            return pair, ua
                    except Exception:
                        pass
                if time.time() - last_hint > 30:
                    left = int(deadline - time.time())
                    print(f"⏳ منتظر ورود… ({left} ثانیه باقی مانده)")
                    last_hint = time.time()
        finally:
            try:
                browser.close()
            except Exception:
                pass
    raise TimeoutError("زمان ورود تمام شد. دوباره اجرا کن.")


def send_to_app(app: str, token: str, cookie: str, ua: str) -> dict:
    url = app.rstrip("/") + "/api/quera/pair"
    r = httpx.post(url, json={"token": token, "cookie": cookie, "user_agent": ua}, timeout=45)
    r.raise_for_status()
    return r.json()


def main() -> None:
    ap = argparse.ArgumentParser(description="اتصال کوئرا با مرورگر واقعی")
    ap.add_argument("--token", help="کد اتصال از تنظیمات → اتصال کوئرا")
    ap.add_argument("--app", default="http://127.0.0.1:8000", help="آدرس دستیار")
    ap.add_argument("--write-file", action="store_true", help="فقط در quera_cookie.txt بنویس")
    ap.add_argument("--timeout", type=int, default=600, help="مهلت ورود به ثانیه")
    args = ap.parse_args()

    if not args.token and not args.write_file:
        ap.error("یا --token بده یا --write-file")

    try:
        cookie, ua = grab_session(args.timeout)
    except TimeoutError as e:
        print(f"❌ {e}")
        sys.exit(1)
    except Exception as e:
        print(f"❌ خطا در مرورگر: {e}")
        sys.exit(1)

    if args.write_file:
        Path("quera_cookie.txt").write_text(cookie, encoding="utf-8")
        print("✅ کوکی در quera_cookie.txt ذخیره شد.")
        return

    try:
        res = send_to_app(args.app, args.token, cookie, ua)
    except Exception as e:
        Path("quera_cookie.txt").write_text(cookie, encoding="utf-8")
        print(f"⚠️ ارسال به اپ ناموفق ({e}). کوکی در quera_cookie.txt ذخیره شد.")
        sys.exit(1)

    if res.get("ok"):
        banner("🎉 تمام! کوئرا وصل شد.\nبه دستیار برگرد و «تست همگام‌سازی» را بزن.")
    else:
        print(f"❌ {res.get('error') or 'ذخیره نشد'}")
        sys.exit(1)


if __name__ == "__main__":
    main()