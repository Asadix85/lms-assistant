"""Collector برای اعضای درس (با pagination هوشمند)."""
import re

from loguru import logger

from src.collectors.base import BaseCollector
from src.models.course import Course


class MembersCollector(BaseCollector):
    """دریافت لیست اعضا از widget."""

    WIDGET_CONTENT_ID = 1517
    MAX_PAGES = 20
    MAX_ADMIN_PAGES = 5

    # الگوی ID عضو
    MEMBER_ID_PATTERN = re.compile(r"group_member_(\d+)")

    def __init__(self, client, course: Course) -> None:
        super().__init__(client)
        self.course = course

    def collect(self) -> str:
        return self.collect_students(page=1)

    def collect_students(self, page: int = 1) -> str:
        return self._fetch_page(page_type="student", page=page)

    def collect_admins(self, page: int = 1) -> str:
        return self._fetch_page(page_type="admin", page=page)

    def collect_all_students(self, max_pages: int = MAX_PAGES) -> list[str]:
        """دریافت همه‌ی صفحات دانشجویان (با تشخیص توقف هوشمند)."""
        return self._collect_pages("student", max_pages, min_len=3000)

    def collect_all_admins(self, max_pages: int = MAX_ADMIN_PAGES) -> list[str]:
        """دریافت صفحات ادمین/استاد — قبلاً فقط صفحهٔ اول خوانده می‌شد."""
        return self._collect_pages("admin", max_pages, min_len=1500)

    def _collect_pages(self, page_type: str, max_pages: int, min_len: int) -> list[str]:
        """حلقهٔ مشترک صفحه‌بندی با سه شرط توقف:
        1. HTML خیلی کوتاه → صفحهٔ بعدی نیست
        2. هیچ ID جدیدی نیست → صفحه تکراری
        3. رسیدن به max_pages
        """
        pages: list[str] = []
        seen_ids: set[str] = set()
        for page in range(1, max_pages + 1):
            html = (
                self.collect_students(page=page)
                if page_type == "student"
                else self.collect_admins(page=page)
            )
            if len(html) < min_len:
                logger.debug(f"  توقف: صفحه {page} ({page_type}) کوتاه ({len(html)} کاراکتر)")
                break
            page_ids = set(self.MEMBER_ID_PATTERN.findall(html))
            new_ids = page_ids - seen_ids
            if not new_ids:
                logger.debug(f"  توقف: صفحه {page} ({page_type}) تکراری (no new IDs)")
                break
            seen_ids.update(page_ids)
            pages.append(html)
            logger.debug(
                f"  صفحه {page} ({page_type}): {len(page_ids)} عضو "
                f"({len(new_ids)} جدید، کل: {len(seen_ids)})"
            )
        return pages

    def _fetch_page(self, page_type: str, page: int = 1) -> str:
        path = f"/widget/index/content_id/{self.WIDGET_CONTENT_ID}"
        subject = f"group_{self.course.group_id}"
        if page_type == "student":
            data = {
                "format": "html",
                "page_type": "student",
                "subject": subject,
                "pageStudent": str(page),
                "searchstudent": "",
            }
        else:
            data = {
                "format": "html",
                "page_type": "admin",
                "subject": subject,
                "pageAdmin": str(page),
                "searchAdmin": "",
            }
        logger.debug(f"دریافت {page_type} صفحه {page}")
        response = self.client.post(path, data=data)
        response.raise_for_status()
        return response.text