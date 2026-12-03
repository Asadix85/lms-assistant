"""ورود به کوئرا با کوکی نشست و استخراج تکالیف."""

from pathlib import Path
import httpx
from loguru import logger

from src.parsers.quera import QueraParser

# 👇 کوکی‌های خود را از مرورگر کپی کنید
SESSION_ID = "jmwo1ck1ir6ttc9ue6lo3ya1995p6idg"
USER_ID = "750b6a3e-a789-4530-b0c0-cd0b2de0c6c2"  # از تصویر مرورگر شما

DEBUG_HTML = Path("debug_quera_course.html")


def main() -> None:
    logger.info("شروع استخراج تکالیف کوئرا با کوکی...")

    # ۱. تنظیم کوکی‌ها با نام صحیح
    cookies = httpx.Cookies()
    cookies.set("session_id", SESSION_ID, domain=".quera.org")
    cookies.set("USER_ID", USER_ID, domain=".quera.org")

    # ۲. ایجاد کلاینت با کوکی‌ها
    client = httpx.Client(
        base_url="https://quera.org",
        cookies=cookies,
        follow_redirects=True,
        timeout=30.0,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "fa-IR,fa;q=0.9,en;q=0.8",
        },
    )

    try:
        # ۳. تست اعتبار کوکی با /course (طبق تصویر شما)
        logger.info("بررسی اعتبار کوکی با /course ...")
        r = client.get("/course")
        
        if "/accounts/login" in str(r.url):
            logger.error("❌ کوکی نامعتبر است یا منقضی شده.")
            return
        
        if r.status_code != 200:
            logger.error(f"❌ وضعیت غیرمنتظره: {r.status_code}")
            return

        logger.success("✅ ورود با کوکی موفق بود.")
        
        # ۴. ذخیره HTML برای دیباگ
        DEBUG_HTML.write_text(r.text, encoding="utf-8")
        logger.info(f"HTML در {DEBUG_HTML} ذخیره شد.")

        # ۵. پارس کردن
        parser = QueraParser()
        assignments = parser.parse_course_page(r.text)

        print("=" * 60)
        print(f"🎯 {len(assignments)} تمرین پیدا شد")
        print("=" * 60)

        for i, a in enumerate(assignments):
            print(f"\n[{i+1}] {a.name}")
            print(f"    🆔 {a.id}")
            print(f"    📚 {a.course_name}")
            print(f"    ⏰ ددلاین: {a.finish_time}")
            print(
                f"    📅 {a.days_left} روز مانده"
                if a.days_left >= 0
                else "    ⚠️ گذشت"
            )
            print(f"    📋 {a.submitted_count}/{a.problems_count} سؤال انجام‌شده")

            for p in a.problems[:3]:
                status = "✅" if p.is_submitted else "⏳"
                print(f"        {status} {p.name} ({p.id})")
            if len(a.problems) > 3:
                print(f"        ... و {len(a.problems) - 3} سؤال دیگر")

    finally:
        client.close()


if __name__ == "__main__":
    main()