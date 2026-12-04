"""نتیجه Sync."""
from dataclasses import dataclass, field

from src.models.change import Change


@dataclass
class SyncResult:
    """نتیجه‌ی یک Sync کامل."""

    is_first_sync: bool = False

    # Courses
    courses_new: int = 0
    courses_updated: int = 0
    courses_removed: int = 0
    # Contents
    contents_new: int = 0
    contents_updated: int = 0
    contents_removed: int = 0
    # Events
    events_new: int = 0
    events_updated: int = 0
    events_removed: int = 0
    # Posts
    posts_new: int = 0
    posts_updated: int = 0
    posts_removed: int = 0
    # Assignments
    assignments_new: int = 0
    assignments_updated: int = 0
    assignments_removed: int = 0
    # Members
    members_new: int = 0
    members_updated: int = 0
    members_removed: int = 0

    changes: list[Change] = field(default_factory=list)
    failed_courses: list[str] = field(default_factory=list)
    """درس‌هایی که دریافت‌شان ناموفق بود یا به‌دلیل دامنهٔ غیرفعال رد شدند."""
    phase_times: dict[str, float] = field(default_factory=dict)
    """زمان سپری‌شده در هر فاز (ثانیه) — برای تشخیص گلوگاه."""
    duration_seconds: float = 0.0
    error: str | None = None

    @property
    def total_new(self) -> int:
        return (
            self.courses_new
            + self.contents_new
            + self.events_new
            + self.posts_new
            + self.assignments_new
            + self.members_new
        )

    @property
    def total_updated(self) -> int:
        return (
            self.courses_updated
            + self.contents_updated
            + self.events_updated
            + self.posts_updated
            + self.assignments_updated
            + self.members_updated
        )

    @property
    def total_removed(self) -> int:
        return (
            self.courses_removed
            + self.contents_removed
            + self.events_removed
            + self.posts_removed
            + self.assignments_removed
            + self.members_removed
        )

    @property
    def has_changes(self) -> bool:
        return self.total_new > 0 or self.total_updated > 0 or self.total_removed > 0

    @property
    def has_error(self) -> bool:
        return self.error is not None

    @property
    def duration_text(self) -> str:
        s = int(self.duration_seconds)
        if s < 60:
            return f"{s} ثانیه"
        return f"{s // 60} دقیقه و {s % 60} ثانیه"

    def summary(self) -> str:
        if self.is_first_sync:
            base = (
                f"🎉 اولین Sync: "
                f"{self.courses_new} درس، "
                f"{self.contents_new} فایل، "
                f"{self.events_new} رویداد، "
                f"{self.posts_new} پست، "
                f"{self.assignments_new} تکلیف"
            )
        elif not self.has_changes:
            base = "✨ هیچ تغییر جدیدی نیست"
        else:
            parts = []
            if self.courses_new:
                parts.append(f"{self.courses_new} درس")
            if self.contents_new:
                parts.append(f"{self.contents_new} فایل")
            if self.events_new:
                parts.append(f"{self.events_new} رویداد")
            if self.posts_new:
                parts.append(f"{self.posts_new} پست")
            if self.assignments_new:
                parts.append(f"{self.assignments_new} تکلیف")
            if self.members_new:
                parts.append(f"{self.members_new} عضو")
            if self.total_removed:
                parts.append(f"{self.total_removed} حذف/انقضا")
            base = ("📢 " + "، ".join(parts) + " جدید") if parts else f"🔄 {self.total_updated} به‌روزرسانی"
        if self.failed_courses:
            base += f" · ⚠️ {len(self.failed_courses)} درس خطا داشت"
        return base

    def __repr__(self) -> str:
        return (
            f"SyncResult(first={self.is_first_sync}, "
            f"new={self.total_new}, "
            f"updated={self.total_updated}, "
            f"removed={self.total_removed}, "
            f"failed={len(self.failed_courses)})"
        )