"""Repository برای Event (scoped به user_id)."""

from datetime import datetime

from loguru import logger

from src.models.event import Event, EventType
from src.storage.repositories.base import BaseRepository


class EventRepository(BaseRepository):
    TABLE_NAME = "events"

    _LMS_PREFIXES = ("jaam_", "jaam_recording_", "jaam_future_")

    def save(self, event: Event) -> None:
        data = self._to_dict(event)
        existing = self.db.fetch_one(
            "SELECT id FROM events WHERE user_id = ? AND id = ?",
            (self.user_id, event.id),
        )

        if existing:
            self.db.execute(
                """
                UPDATE events SET
                    course_id = ?,
                    title = ?,
                    event_type = ?,
                    url = ?,
                    room_token = ?,
                    start_at = ?,
                    end_at = ?,
                    description = ?,
                    last_seen_at = ?
                WHERE user_id = ? AND id = ?
                """,
                (
                    data["course_id"],
                    data["title"],
                    data["event_type"],
                    data["url"],
                    data["room_token"],
                    data["start_at"],
                    data["end_at"],
                    data["description"],
                    data["last_seen_at"],
                    self.user_id,
                    data["id"],
                ),
            )
        else:
            self.db.execute(
                """
                INSERT INTO events (
                    user_id, id, course_id, title, event_type, url, room_token,
                    start_at, end_at, description,
                    is_new, first_seen_at, last_seen_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    self.user_id,
                    data["id"], data["course_id"], data["title"],
                    data["event_type"], data["url"], data["room_token"],
                    data["start_at"], data["end_at"], data["description"],
                    data["is_new"], data["first_seen_at"], data["last_seen_at"],
                ),
            )
            logger.debug(f"درج رویداد جدید: {event.title}")

        self.db.connection.commit()

    def get_by_id(self, event_id: str) -> Event | None:
        row = self.db.fetch_one(
            "SELECT * FROM events WHERE user_id = ? AND id = ?",
            (self.user_id, event_id),
        )
        return self._from_dict(row) if row else None

    def update_manual(self, event: Event) -> None:
        """آپدیت کامل رویداد دستی، بدون دست‌زدن به first_seen_at."""
        if not str(event.id).startswith("manual_"):
            raise ValueError("فقط رویدادهای دستی قابل ویرایش هستند")

        data = self._to_dict(event)

        self.db.execute(
            """
            UPDATE events
            SET course_id    = ?,
                title        = ?,
                event_type   = ?,
                url          = ?,
                room_token   = ?,
                start_at     = ?,
                end_at       = ?,
                description  = ?,
                is_new       = ?,
                last_seen_at = ?
            WHERE user_id = ?
              AND id = ?
            """,
            (
                data["course_id"],
                data["title"],
                data["event_type"],
                data["url"],
                data["room_token"],
                data["start_at"],
                data["end_at"],
                data["description"],
                data["is_new"],
                data["last_seen_at"],
                self.user_id,
                data["id"],
            ),
        )
        self.db.connection.commit()

    def delete(self, event_id: str) -> bool:
        """حذف scoped رویداد دستیِ همین کاربر."""
        if not str(event_id).startswith("manual_"):
            return False

        existing = self.db.fetch_one(
            "SELECT id FROM events WHERE user_id = ? AND id = ?",
            (self.user_id, event_id),
        )
        if not existing:
            return False

        self.db.execute(
            "DELETE FROM events WHERE user_id = ? AND id = ?",
            (self.user_id, event_id),
        )
        self.db.connection.commit()
        return True

    def delete_lms_event(self, event_id: str) -> bool:
        """حذف یک رویداد LMS (Jaam) متعلق به همین کاربر.

        - رویدادهای دستی (``manual_``) هرگز حذف نمی‌شوند.
        - اسکوپ به ``user_id`` حفظ می‌شود تا رویداد کاربران دیگر دست نخورد.
        - فقط شناسه‌های شناخته‌شدهٔ Jaam پذیرفته می‌شوند.
        """
        if not isinstance(event_id, str):
            return False
        if event_id.startswith("manual_"):
            return False
        if not event_id.startswith(self._LMS_PREFIXES):
            return False

        existing = self.db.fetch_one(
            "SELECT id FROM events WHERE user_id = ? AND id = ?",
            (self.user_id, event_id),
        )
        if not existing:
            return False

        self.db.execute(
            "DELETE FROM events WHERE user_id = ? AND id = ?",
            (self.user_id, event_id),
        )
        self.db.connection.commit()
        return True

    def get_all(self) -> list[Event]:
        rows = self.db.fetch_all(
            "SELECT * FROM events WHERE user_id = ? ORDER BY start_at",
            (self.user_id,),
        )
        return [self._from_dict(r) for r in rows]

    def get_upcoming(self, limit: int = 10) -> list[Event]:
        now = datetime.now().isoformat()
        rows = self.db.fetch_all(
            "SELECT * FROM events WHERE user_id = ? AND start_at >= ? "
            "ORDER BY start_at LIMIT ?",
            (self.user_id, now, limit),
        )
        return [self._from_dict(r) for r in rows]

    def get_by_course(self, course_id: str) -> list[Event]:
        rows = self.db.fetch_all(
            "SELECT * FROM events WHERE user_id = ? AND course_id = ? ORDER BY start_at",
            (self.user_id, course_id),
        )
        return [self._from_dict(r) for r in rows]

    def get_new(self) -> list[Event]:
        rows = self.db.fetch_all(
            "SELECT * FROM events WHERE user_id = ? AND is_new = 1 ORDER BY start_at",
            (self.user_id,),
        )
        return [self._from_dict(r) for r in rows]

    def mark_all_seen(self) -> None:
        self.db.execute(
            "UPDATE events SET is_new = 0 WHERE user_id = ?",
            (self.user_id,),
        )
        self.db.connection.commit()

    def _to_dict(self, e: Event) -> dict:
        return {
            "id": e.id,
            "course_id": e.course_id,
            "title": e.title,
            "event_type": e.event_type.value,
            "url": e.url,
            "room_token": e.room_token,
            "start_at": e.start_at.isoformat() if e.start_at else None,
            "end_at": e.end_at.isoformat() if e.end_at else None,
            "description": e.description,
            "is_new": 1 if e.is_new else 0,
            "first_seen_at": e.first_seen_at.isoformat(),
            "last_seen_at": e.last_seen_at.isoformat(),
        }

    def _from_dict(self, row: dict) -> Event:
        return Event(
            id=row["id"],
            course_id=row.get("course_id"),
            title=row["title"],
            event_type=EventType(row["event_type"]) if row.get("event_type") else EventType.UNKNOWN,
            url=row.get("url"),
            room_token=row.get("room_token"),
            start_at=datetime.fromisoformat(row["start_at"]) if row.get("start_at") else None,
            end_at=datetime.fromisoformat(row["end_at"]) if row.get("end_at") else None,
            description=row.get("description"),
            is_new=bool(row.get("is_new", 1)),
            first_seen_at=datetime.fromisoformat(row["first_seen_at"]),
            last_seen_at=datetime.fromisoformat(row["last_seen_at"]),
        )