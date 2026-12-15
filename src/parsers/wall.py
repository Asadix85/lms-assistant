"""Parser برای wall درس (Post + Assignment) — نسخهٔ سخت‌جان و قابل تشخیص."""
import re
import hashlib
from datetime import datetime

import jdatetime
from bs4 import BeautifulSoup, Tag
from loguru import logger

from src.models.assignment import Assignment
from src.models.post import Post
from src.parsers.base import BaseParser


class WallParser(BaseParser):
    """استخراج Post و Assignment از wall درس."""

    ASSIGNMENT_DATE_PATTERN = re.compile(
        r"(\d{1,2})\s+(\S+)\s+(\d{4})\s*[-–—,،]?\s*(\d{1,2}):(\d{2})"
    )
    POST_DATE_PATTERN = re.compile(
        r"(\d{1,2})\s+(\S+)\s+(\d{2,4}),\s+(\d{1,2}):(\d{2})\s*(عصر|صبح|بعدازظهر|نیمه‌شب)?"
    )
    JALALI_MONTHS = {
        "فروردین": 1, "اردیبهشت": 2, "خرداد": 3, "تیر": 4,
        "مرداد": 5, "شهریور": 6, "مهر": 7, "آبان": 8,
        "آذر": 9, "دی": 10, "بهمن": 11, "اسفند": 12,
    }
    ASSIGNMENT_LINK_HINTS = (
        "/assignment/sendreplay/",
        "/assignment/viewresponse/",
        "/assignment/view/",
        "/assignment/show/",
        "/assignment/index/",
        "/assignment/",
    )
    ASSIGNMENT_ID_PATTERN = re.compile(r"/assignment/(?:[a-zA-Z]+/)?(\d+)")
    ASSIGN_HINT = re.compile(r"تمرین|تکلیف|مهلت|ارسال|پاسخ|assignment", re.I)

    def __init__(self, course_id: str, base_url: str = "https://lms4.ui.ac.ir") -> None:
        self.course_id = course_id
        self.base_url = base_url.rstrip("/")

    @staticmethod
    def _fa(text: str) -> str:
        return (
            str(text or "")
            .replace("\xa0", " ")
            .replace("\u200c", " ")
            .replace("ي", "ی")
            .replace("ك", "ک")
        )

    def _month(self, name: str) -> int | None:
        return self.JALALI_MONTHS.get(self._fa(name).replace(" ", "").strip())

    def _build_jalali(self, m) -> datetime | None:
        day = int(m.group(1))
        year = int(m.group(3))
        hour = int(m.group(4))
        minute = int(m.group(5))
        month = self._month(m.group(2))
        if not month:
            return None
        try:
            return jdatetime.datetime(year, month, day, hour, minute).togregorian()
        except Exception as e:
            logger.warning(f"خطا در ساخت تاریخ جلالی {m.group(0)}: {e}")
            return None

    def _parse_jalali_datetime(self, text: str) -> datetime | None:
        m = self.ASSIGNMENT_DATE_PATTERN.search(self._fa(text))
        return self._build_jalali(m) if m else None

    def _extract_jalali_date(self, text: str) -> str | None:
        m = self.ASSIGNMENT_DATE_PATTERN.search(self._fa(text))
        return m.group(0).strip() if m else None

    def parse(self, html: str) -> tuple[list[Post], list[Assignment]]:
        soup = BeautifulSoup(html, "lxml")
        posts: list[Post] = []
        assignments: list[Assignment] = []
        seen_ids: set[str] = set()
        known_titles: set[str] = set()  # 🆕 برای جلوگیری از تکرار تکالیف جدولی
        diag = {"bodies": 0, "attach": 0, "links": 0, "titles": 0, "dates": 0, "sus": 0, "tables": 0}

        # مسیر اول: پست‌های wall (کامل‌تر، دارای مهلت)
        for body in soup.find_all("div", class_="feed_item_body"):
            diag["bodies"] += 1
            post = self._parse_post(body)
            if post:
                posts.append(post)
            assignment = self._parse_assignment(body, post, diag, seen_ids)
            if assignment:
                assignments.append(assignment)
                known_titles.add(assignment.title.strip())  # 🆕 ثبت عنوان

        # مسیر دوم: جدول تکالیف (بدون مهلت) — فقط اگر قبلاً در پست‌ها نبوده باشد
        for a in self._parse_assignment_tables(soup, diag, seen_ids, known_titles):
            assignments.append(a)

        logger.info(
            f"{len(posts)} پست و {len(assignments)} تکلیف در درس {self.course_id} | diag={diag}"
        )
        return posts, assignments

    def _parse_post(self, body: Tag) -> Post | None:
        posted = body.find("span", class_="feed_item_posted")
        if not posted:
            return None
        author_el = posted.find("a", class_="feed_item_username")
        if not author_el:
            return None
        author = self._fa(author_el.get_text(strip=True))
        author_id = ""
        match = re.search(r"/profile/(\d+)", author_el.get("href", ""))
        if match:
            author_id = match.group(1)

        text_el = posted.find("span", class_="feed_item_bodytext")
        text = self._fa(text_el.get_text(separator=" ", strip=True)) if text_el else ""
        if not text:
            return None

        posted_at = None
        posted_at_jalali = None
        date_el = body.find("span", class_="timestamp")
        if date_el:
            posted_at_jalali = self._fa(date_el.get("title", "") or date_el.get_text(strip=True))
            posted_at = self._parse_post_date(posted_at_jalali)

        post_url = None
        for a in body.find_all("a", href=True):
            if a["href"].startswith("/posts/"):
                post_url = f"{self.base_url}{a['href']}"
                break

        post_id = Post.make_id(post_url or text[:50], self.course_id)
        return Post(
            id=post_id,
            course_id=self.course_id,
            author=author,
            author_id=author_id,
            text=text,
            posted_at=posted_at,
            posted_at_jalali=posted_at_jalali,
            post_url=post_url,
        )

    def _parse_post_date(self, text: str) -> datetime | None:
        if not text:
            return None
        m = self.POST_DATE_PATTERN.search(self._fa(text))
        if not m:
            return None
        day = int(m.group(1))
        year = int(m.group(3))
        hour = int(m.group(4))
        minute = int(m.group(5))
        period = (m.group(6) or "").strip()
        if year < 100:
            year += 1400
        if period in ("عصر", "بعدازظهر") and hour < 12:
            hour += 12
        if period == "صبح" and hour == 12:
            hour = 0
        month = self._month(m.group(2))
        if not month:
            return None
        try:
            return jdatetime.datetime(year, month, day, hour, minute).togregorian()
        except Exception as e:
            logger.warning(f"خطا در parse تاریخ پست '{text}': {e}")
            return None

    def _parse_assignment(
        self, body: Tag, post: Post | None, diag: dict, seen: set[str]
    ) -> Assignment | None:
        attachments = body.find("div", class_="feed_item_attachments")
        if not attachments:
            return None
        diag["attach"] += 1

        submit_link: str | None = None
        view_link: str | None = None
        any_link: str | None = None
        for a in attachments.find_all("a", href=True):
            href = a["href"]
            if "sendreplay" in href:
                submit_link = submit_link or href
            elif "viewresponse" in href:
                view_link = view_link or href
            if any_link is None and any(h in href for h in self.ASSIGNMENT_LINK_HINTS):
                any_link = href
        link = submit_link or view_link or any_link
        if not link:
            if self.ASSIGN_HINT.search(attachments.get_text(" ", strip=True)):
                diag["sus"] += 1
            return None
        diag["links"] += 1

        m = self.ASSIGNMENT_ID_PATTERN.search(link)
        if not m:
            return None
        assignment_id = m.group(1)
        if assignment_id in seen:
            return None
        seen.add(assignment_id)

        title = self._extract_full_title(attachments, post)
        if not title:
            return None
        diag["titles"] += 1

        start_at = start_jalali = None
        deadline = deadline_jalali = None
        start_el = attachments.find("span", class_="ass_st_time")
        end_el = attachments.find("div", class_="ass_en_time") or attachments.find(
            "span", class_="ass_en_time"
        )
        if start_el:
            t = self._fa(start_el.get_text(" ", strip=True))
            start_at = self._parse_jalali_datetime(t)
            start_jalali = self._extract_jalali_date(t)
        if end_el:
            t = self._fa(end_el.get_text(" ", strip=True))
            deadline = self._parse_jalali_datetime(t)
            deadline_jalali = self._extract_jalali_date(t)
        if deadline is None:
            full = self._fa(attachments.get_text(" ", strip=True))
            matches = list(self.ASSIGNMENT_DATE_PATTERN.finditer(full))
            if matches:
                deadline = self._build_jalali(matches[-1])
                deadline_jalali = matches[-1].group(0).strip()
                if start_at is None and len(matches) > 1:
                    start_at = self._build_jalali(matches[0])
                    start_jalali = matches[0].group(0).strip()
        if deadline is not None:
            diag["dates"] += 1

        response_count = 0
        count_match = re.search(r"(\d+)\s*نفر", attachments.get_text())
        if count_match:
            response_count = int(count_match.group(1))

        return Assignment(
            id=assignment_id,
            course_id=self.course_id,
            title=title,
            description=post.text if post else "",
            post_id=post.id if post else None,
            start_at=start_at,
            deadline=deadline,
            start_at_jalali=start_jalali,
            deadline_jalali=deadline_jalali,
            submit_url=f"{self.base_url}{submit_link or link}",
            view_url=f"{self.base_url}{view_link}" if view_link else None,
            response_count=response_count,
        )

    # 🆕 متد اصلاح‌شده برای جلوگیری از تکرار
    def _parse_assignment_tables(
        self, soup: BeautifulSoup, diag: dict, seen: set[str], known_titles: set[str]
    ) -> list[Assignment]:
        container = soup.select_one(".layout_exam_assignment_list")
        if container is None:
            return []

        results: list[Assignment] = []
        for table in container.find_all("table"):
            cells = table.find_all("td")
            if len(cells) < 2:
                continue
            title = self._fa(cells[-1].get_text(" ", strip=True))
            if not title or title in ("عنوان", "تعداد پاسخ"):
                continue

            # 🛑 اگر این تکلیف از قبل از طریق پست‌ها (با مهلت) پیدا شده، نادیده بگیر
            if title in known_titles:
                continue

            response_text = self._fa(cells[0].get_text(" ", strip=True))
            try:
                response_count = int(response_text)
            except ValueError:
                response_count = 0

            digest = hashlib.sha256(
                f"{self.course_id}|{title}".encode("utf-8")
            ).hexdigest()[:16]
            assignment_id = f"tbl_{digest}"
            if assignment_id in seen:
                continue
            seen.add(assignment_id)
            known_titles.add(title)  # ثبت برای جلوگیری از تکرارهای بعدی
            diag["tables"] += 1

            results.append(
                Assignment(
                    id=assignment_id,
                    course_id=self.course_id,
                    title=title,
                    response_count=response_count,
                )
            )
        return results

    def _extract_full_title(self, attachments: Tag, post: Post | None) -> str:
        for span in attachments.find_all("span"):
            txt = self._fa(span.get_text(" ", strip=True))
            if "عنوان" not in txt:
                continue
            b = span.find("b") or span.find("strong")
            raw = self._fa(b.get_text(" ", strip=True)) if b else txt
            raw = re.sub(r"^عنوان\s*[:：]?\s*", "", raw).strip()
            if len(raw) > 3:
                return re.sub(r"\s+", " ", raw)
        for cls in ("ass_title", "ass-title", "assignment_title", "feed_item_title"):
            el = attachments.find(class_=re.compile(cls))
            if el:
                raw = self._fa(el.get_text(" ", strip=True))
                if len(raw) > 3:
                    return re.sub(r"\s+", " ", raw)
        b = attachments.find("b") or attachments.find("strong")
        if b:
            raw = self._fa(b.get_text(" ", strip=True))
            if len(raw) > 3:
                return re.sub(r"\s+", " ", raw)
        if post and post.text:
            raw = re.split(r"[.\n!؟?]", self._fa(post.text).strip())[0].strip()
            if len(raw) > 3:
                return raw[:120]
        return ""