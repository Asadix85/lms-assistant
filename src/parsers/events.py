"""Parser رویدادهای تقویم LMS."""

import re
from datetime import datetime
from urllib.parse import urljoin, urlparse

import jdatetime
from bs4 import BeautifulSoup, Tag
from loguru import logger

from src.models.event import Event, EventType
from src.parsers.base import BaseParser


class EventParser(BaseParser):
    """استخراج جلسات آنلاین و ضبط‌شده از تقویم LMS."""

    # مسیرهای پشتیبانی‌شده:
    # /jaam/joinfast/{token}/{room_id}
    # /jaam/joinrecording/{token}
    # /jaam/joinfuture/{token}
    JOINFAST_PATTERN = re.compile(
        r"/jaam/joinfast/(?P<token>[a-fA-F0-9]+)/(?P<room_id>\d+)",
        re.IGNORECASE,
    )
    JOINRECORDING_PATTERN = re.compile(
        r"/jaam/joinrecording/(?P<token>[a-fA-F0-9]+)",
        re.IGNORECASE,
    )
    JOINFUTURE_PATTERN = re.compile(
        r"/jaam/joinfuture/(?P<token>[a-fA-F0-9]+)",
        re.IGNORECASE,
    )

    HOUR_PATTERN = re.compile(
        r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)"
    )
    HOUR_RANGE_PATTERN = re.compile(
        r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)"
        r"\s*(?:تا|الی|[-–—])\s*"
        r"([01]?\d|2[0-3]):([0-5]\d)"
    )

    NUM_DATE_PATTERN = re.compile(
        r"(?<!\d)(\d{4})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{1,2})(?!\d)"
    )

    JALALI_DATE_PATTERN = re.compile(
        r"(\d{1,2})\s+"
        r"(فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|دی|بهمن|اسفند)"
        r"(?:\s+ماه)?\s+(\d{4})"
    )

    PERSIAN_MONTHS = {
        "فروردین": 1,
        "اردیبهشت": 2,
        "خرداد": 3,
        "تیر": 4,
        "مرداد": 5,
        "شهریور": 6,
        "مهر": 7,
        "آبان": 8,
        "آذر": 9,
        "دی": 10,
        "بهمن": 11,
        "اسفند": 12,
    }

    DIGIT_TRANSLATION = str.maketrans(
        "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
        "01234567890123456789",
    )

    _DATE_CLASSES = frozenset({"dattime", "dattimeactive", "dattimeopacity"})

    def __init__(self, base_url: str = "https://lms4.ui.ac.ir") -> None:
        self.base_url = base_url.rstrip("/")

    # ------------------------------------------------------------------
    # API عمومی
    # ------------------------------------------------------------------

    def parse(self, html: str) -> list[Event]:
        """HTML تقویم را به فهرست Event تبدیل می‌کند."""
        if not html or not html.strip():
            logger.warning("HTML تقویم خالی است")
            return []

        soup = BeautifulSoup(html, "lxml")

        # در HTML فعلی #meetings_upcomingbbb وجود ندارد؛ اما اگر در آینده
        # برگردد، همان محدوده ترجیح داده می‌شود.
        meetings_container = soup.select_one("#meetings_upcomingbbb")
        search_root = meetings_container or soup

        links = search_root.find_all("a", href=True)

        events: list[Event] = []
        seen_ids: set[str] = set()

        stats = {
            "total_links": len(links),
            "jaam_links": 0,
            "joinfast": 0,
            "joinrecording": 0,
            "joinfuture": 0,
            "parsed": 0,
            "skipped_unsupported": 0,
            "parse_failures": 0,
            "duplicate_id": 0,
        }

        for link in links:
            href = str(link.get("href", "")).strip()
            kind, _match = self._classify(href)
            if kind is None:
                continue

            stats["jaam_links"] += 1
            stats[f"join{kind}"] += 1

            try:
                event = self._parse_link(link)
            except Exception:
                stats["parse_failures"] += 1
                logger.exception("خطا در استخراج یک رویداد از تقویم")
                continue

            if event is None:
                stats["skipped_unsupported"] += 1
                continue

            if event.id in seen_ids:
                stats["duplicate_id"] += 1
                continue

            seen_ids.add(event.id)
            events.append(event)
            stats["parsed"] += 1

        # هیچ توکنی لاگ نمی‌شود؛ فقط شمارش.
        logger.info(
            "تقویم: total={} jaam={} fast={} rec={} future={} "
            "parsed={} skipped={} failures={} dup={}",
            stats["total_links"],
            stats["jaam_links"],
            stats["joinfast"],
            stats["joinrecording"],
            stats["joinfuture"],
            stats["parsed"],
            stats["skipped_unsupported"],
            stats["parse_failures"],
            stats["duplicate_id"],
        )

        if stats["jaam_links"] == 0:
            logger.warning(
                "هیچ لینک joinfast/joinrecording/joinfuture پیدا نشد. "
                "وجود صفحه ورود، تغییر ساختار HTML یا خطای دریافت تقویم را بررسی کنید."
            )

        return events

    # ------------------------------------------------------------------
    # تشخیص نوع لینک
    # ------------------------------------------------------------------

    @classmethod
    def _classify(cls, href: str) -> tuple[str | None, re.Match | None]:
        """نوع لینک Jaam را تشخیص می‌دهد: 'fast' | 'recording' | 'future' | None."""
        if not href:
            return None, None
        path = urlparse(href).path
        if m := cls.JOINFAST_PATTERN.search(path):
            return "fast", m
        if m := cls.JOINRECORDING_PATTERN.search(path):
            return "recording", m
        if m := cls.JOINFUTURE_PATTERN.search(path):
            return "future", m
        return None, None

    @classmethod
    def _is_supported_url(cls, href: str) -> bool:
        kind, _ = cls._classify(href)
        return kind is not None

    # ------------------------------------------------------------------
    # ساخت Event
    # ------------------------------------------------------------------

    def _parse_link(self, link: Tag) -> Event | None:
        href = str(link.get("href", "")).strip()
        absolute_url = urljoin(self.base_url + "/", href)

        kind, match = self._classify(absolute_url)
        if kind is None or match is None:
            return None

        title = self._extract_title(link)
        if not title:
            logger.debug("لینک جلسه بدون عنوان نادیده گرفته شد")
            return None

        start_date = self._extract_date_for_link(link)
        card_text = self._extract_card_text(link)
        start_hour, end_hour = self._extract_hours(card_text)

        start_at = self._combine_date_time(start_date, start_hour)
        end_at = self._combine_date_time(start_date, end_hour)

        if kind == "fast":
            token = match.group("token")
            room_id = match.group("room_id")
            event_id = self._build_fast_id(room_id, start_at)
        elif kind == "recording":
            token = match.group("token")
            event_id = self._build_recording_id(token, start_at)
        else:  # future
            token = match.group("token")
            event_id = self._build_future_id(token, start_at)

        return Event(
            id=event_id,
            course_id=None,
            title=title,
            event_type=EventType.LIVE_SESSION,
            url=absolute_url,
            room_token=token,
            start_at=start_at,
            end_at=end_at,
        )

    # ------------------------------------------------------------------
    # عنوان و متن کارت
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_title(link: Tag) -> str:
        """عنوان را از title یا متن داخلی لینک استخراج می‌کند."""
        candidates = []

        inner_div = link.find("div")
        if inner_div:
            candidates.append(inner_div.get("title"))
            candidates.append(inner_div.get_text(" ", strip=True))

        candidates.append(link.get("title"))
        candidates.append(link.get_text(" ", strip=True))

        for candidate in candidates:
            if not candidate:
                continue

            title = str(candidate).replace("\xa0", " ").strip()
            title = re.sub(r"\s+", " ", title)

            if title:
                return title[:200]

        return ""

    @staticmethod
    def _extract_card_text(link: Tag) -> str:
        """متن کارت همان جلسه را برمی‌گرداند.

        اولویت به ``div.bbbs`` داخل لینک داده می‌شود تا ساعتِ جلسه
        دیگر یا ساعتِ هدر روز به این جلسه نسبت داده نشود.
        """
        inner = link.find("div", class_="bbbs")
        if isinstance(inner, Tag):
            return inner.get_text(" ", strip=True)
        return link.get_text(" ", strip=True)

    # ------------------------------------------------------------------
    # استخراج ساعت
    # ------------------------------------------------------------------

    @classmethod
    def _extract_hours(cls, text: str) -> tuple[str | None, str | None]:
        """استخراج ساعت شروع و پایان؛ ارقام فارسی هم پشتیبانی می‌شوند."""
        normalized = cls._normalize_digits(text)

        range_match = cls.HOUR_RANGE_PATTERN.search(normalized)
        if range_match:
            h1, m1, h2, m2 = range_match.groups()
            return f"{int(h1):02d}:{m1}", f"{int(h2):02d}:{m2}"

        hour_match = cls.HOUR_PATTERN.search(normalized)
        if hour_match:
            hour, minute = hour_match.groups()
            return f"{int(hour):02d}:{minute}", None

        return None, None

    # ------------------------------------------------------------------
    # استخراج تاریخ
    # ------------------------------------------------------------------

    def _extract_date_for_link(self, link: Tag) -> datetime | None:
        """تاریخ را از container روز همان جلسه استخراج می‌کند.

        ابتدا والدها بررسی می‌شوند (چون در HTML فعلی لینک داخل div.dattime
        است، نه کنار آن). اگر هیچ والدی پیدا نشد، تنها از نزدیک‌ترین
        div.dattime قبلی استفاده می‌شود. از fallback در سطح کل صفحه
        خودداری می‌شود تا تاریخ یک روز دیگر نسبت داده نشود.
        """
        for parent in link.parents:
            if not isinstance(parent, Tag):
                continue
            if parent.name in ("body", "html"):
                break
            parent_classes = set(parent.get("class") or [])
            if parent_classes & self._DATE_CLASSES:
                parsed = self._parse_date_text(parent.get_text(" ", strip=True))
                if parsed:
                    return parsed

        previous_date = link.find_previous("div", class_="dattime")
        if previous_date:
            return self._parse_date_text(
                previous_date.get_text(" ", strip=True)
            )

        return None

    @classmethod
    def _parse_date_text(cls, text: str) -> datetime | None:
        """تبدیل تاریخ جلالی متنی یا عددی به datetime میلادی."""
        text = cls._normalize_digits(text)
        text = text.replace("\xa0", " ").replace("\u200c", " ")
        text = re.sub(r"\s+", " ", text).strip()

        numeric_match = cls.NUM_DATE_PATTERN.search(text)
        if numeric_match:
            year, month, day = map(int, numeric_match.groups())
            return cls._jalali_to_gregorian(year, month, day)

        month_match = cls.JALALI_DATE_PATTERN.search(text)
        if month_match:
            day = int(month_match.group(1))
            month = cls.PERSIAN_MONTHS[month_match.group(2)]
            year = int(month_match.group(3))
            return cls._jalali_to_gregorian(year, month, day)

        return None

    @staticmethod
    def _jalali_to_gregorian(
        year: int,
        month: int,
        day: int,
    ) -> datetime | None:
        try:
            gregorian = jdatetime.date(year, month, day).togregorian()
            return datetime(
                gregorian.year,
                gregorian.month,
                gregorian.day,
            )
        except (ValueError, OverflowError):
            logger.warning(
                "تاریخ جلالی نامعتبر بود: {} / {} / {}",
                year,
                month,
                day,
            )
            return None

    @staticmethod
    def _combine_date_time(
        date: datetime | None,
        hour: str | None,
    ) -> datetime | None:
        if date is None:
            return None

        if hour is None:
            return date

        try:
            h, m = map(int, hour.split(":"))
            return date.replace(
                hour=h,
                minute=m,
                second=0,
                microsecond=0,
            )
        except (ValueError, TypeError):
            return date

    # ------------------------------------------------------------------
    # شناسه‌ها — delegate به Event تا قرارداد یکی باشد
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_digits(value: str) -> str:
        """تبدیل ارقام فارسی و عربی به انگلیسی."""
        return value.translate(EventParser.DIGIT_TRANSLATION)

    @staticmethod
    def _build_fast_id(room_id: str, start_at: datetime | None) -> str:
        return Event.build_fast_id(room_id, start_at)

    @staticmethod
    def _build_recording_id(token: str, start_at: datetime | None) -> str:
        return Event.build_recording_id(token, start_at)

    @staticmethod
    def _build_future_id(token: str, start_at: datetime | None) -> str:
        return Event.build_future_id(token, start_at)