"""مدل Event (رویداد LMS: جلسه آنلاین، آزمون، ددلاین)."""

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class EventType(str, Enum):
    """نوع رویداد."""
    LIVE_SESSION = "live_session"
    EXAM = "exam"
    DEADLINE = "deadline"
    ANNOUNCEMENT = "announcement"
    UNKNOWN = "unknown"


@dataclass
class Event:
    """یک رویداد LMS."""

    id: str
    course_id: str | None = None
    title: str = ""
    event_type: EventType = EventType.UNKNOWN
    url: str | None = None
    room_token: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    description: str | None = None
    is_new: bool = True
    first_seen_at: datetime = field(default_factory=datetime.now)
    last_seen_at: datetime = field(default_factory=datetime.now)

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("Event.id نمی‌تواند خالی باشد")
        if not self.title:
            raise ValueError("Event.title نمی‌تواند خالی باشد")

    # ------------------------------------------------------------------
    # سازندگان شناسه — منبع یگانه حقیقت، مشترک با EventParser
    # ------------------------------------------------------------------

    @staticmethod
    def _date_key(start_at: datetime | None) -> str:
        return start_at.strftime("%Y%m%d") if start_at else "nd"

    @classmethod
    def build_fast_id(cls, room_id: str, start_at: datetime | None) -> str:
        """شناسه پایدار برای joinfast؛ سازگار با شناسه‌های موجود."""
        return f"jaam_{room_id}_{cls._date_key(start_at)}"

    @classmethod
    def build_recording_id(cls, token: str, start_at: datetime | None) -> str:
        """شناسه ضبط‌شده؛ توکن خام هرگز در شناسه ذخیره نمی‌شود."""
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()[:16]
        return f"jaam_recording_{token_hash}_{cls._date_key(start_at)}"

    @classmethod
    def build_future_id(cls, token: str, start_at: datetime | None) -> str:
        """شناسه جلسه آینده؛ توکن خام هرگز در شناسه ذخیره نمی‌شود."""
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()[:16]
        return f"jaam_future_{token_hash}_{cls._date_key(start_at)}"

    # ------------------------------------------------------------------
    # سازنده سازگاری (legacy)
    # ------------------------------------------------------------------

    @staticmethod
    def _combine(date: datetime | None, hour: str | None) -> datetime | None:
        if date is None or hour is None:
            return date
        try:
            h, m = hour.split(":")
            return date.replace(hour=int(h), minute=int(m), second=0, microsecond=0)
        except (ValueError, AttributeError, TypeError):
            return date

    @classmethod
    def from_joinfast(
        cls,
        url: str,
        title: str,
        start_hour: str | None = None,
        course_id: str | None = None,
        start_date: datetime | None = None,
        end_hour: str | None = None,
    ) -> "Event":
        """ساخت Event از لینک joinfast.

        شناسه از ``build_fast_id`` می‌آید تا با ``EventParser`` یکسان باشد.
        ``start_date`` باید تاریخ روز جلسه باشد؛ اگر None باشد شناسه با
        ``nd`` ساخته می‌شود و ساعت روی «امروز» اعمال نمی‌شود.
        """
        parts = url.rstrip("/").split("/")
        lower = [p.lower() for p in parts]
        token: str | None = None
        room_id: str | None = None
        if "joinfast" in lower:
            idx = lower.index("joinfast")
            if idx + 1 < len(parts):
                token = parts[idx + 1]
            if idx + 2 < len(parts):
                room_id = parts[idx + 2]

        if not room_id:
            raise ValueError("joinfast URL بدون room_id قابل استفاده نیست")

        start_at = cls._combine(start_date, start_hour)
        end_at = cls._combine(start_date, end_hour)
        event_id = cls.build_fast_id(room_id, start_at)

        return cls(
            id=event_id,
            course_id=course_id,
            title=title.strip(),
            event_type=EventType.LIVE_SESSION,
            url=url,
            room_token=token,
            start_at=start_at,
            end_at=end_at,
        )

    def __repr__(self) -> str:
        return (
            f"Event(id={self.id!r}, title={self.title!r}, "
            f"type={self.event_type.value!r})"
        )