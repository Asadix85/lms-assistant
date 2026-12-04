"""Collector برای wall درس."""
from loguru import logger

from src.collectors.base import BaseCollector
from src.models.course import Course


class WallCollector(BaseCollector):
    """دریافت wall یک درس (صفحهٔ اول شامل پست‌ها و تکلیف‌ها).

    تغییر این نسخه: پاسخ خالی/خیلی کوتاه دیگر «موفق» نیست،
    تا collect_with_retry در base واقعاً تلاش مجدد کند.
    """

    DOMAIN_URLS = {
        "lms3": "https://lms3.ui.ac.ir",
        "lms4": "https://lms4.ui.ac.ir",
        "lms5": "https://lms5.ui.ac.ir",
    }
    MIN_USEFUL_LEN = 800

    def __init__(self, client, course: Course) -> None:
        super().__init__(client)
        self.course = course

    def collect(self) -> str:
        base_url = self.DOMAIN_URLS.get(self.course.domain)
        if not base_url:
            raise ValueError(f"دامنه نامعتبر: {self.course.domain}")
        url = f"{base_url}/group/{self.course.group_id}"
        logger.info(f"دریافت wall درس {self.course.name} ({self.course.domain})")
        response = self.client.get(url)
        response.raise_for_status()
        text = response.text or ""
        if len(text) < self.MIN_USEFUL_LEN:
            raise RuntimeError(
                f"wall درس {self.course.name} خالی برگشت ({len(text)} کاراکتر)"
            )
        logger.debug(f"  → {len(text)} کاراکتر")
        return text