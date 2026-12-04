"""وضعیت پیشرفت Sync برای نمایش در UI."""
from collections.abc import Callable
from dataclasses import dataclass, field

# وزن هر فاز برای محاسبه‌ی درصد کل (مجموع = 1.0)
PHASE_WEIGHTS: dict[str, float] = {
    "login": 0.08,
    "courses": 0.10,
    "schedules": 0.07,
    "contents": 0.22,
    "events": 0.05,
    "wall": 0.28,
    "members": 0.20,
}


@dataclass
class SyncProgress:
    """وضعیت لحظه‌ای Sync."""

    # === فاز ===
    phase: str = "idle"
    """نام فاز فعلی: idle, login, courses, contents, events, wall, members, schedules."""
    phase_index: int = 0
    """شماره‌ی فاز در لیست فازهای فعال (0-based)."""
    total_phases: int = 6
    """تعداد کل فازها."""
    enabled_phases: list[str] = field(default_factory=list)
    """فازهای فعال این اجرا — مبنای محاسبهٔ درصد (وزن‌ها نرمال می‌شوند)."""

    # === آیتم ===
    current: int = 0
    total: int = 0

    # === متن ===
    message: str = ""

    # === تغییرات زنده ===
    changes: dict[str, int] = field(default_factory=dict)

    # === زمان ===
    elapsed: float = 0.0

    # === محاسبات ===
    @property
    def percent(self) -> int:
        """درصد کل (0-100) با وزن‌دهی فقط فازهای فعال."""
        if self.phase == "idle":
            return 0
        if self.phase == "done":
            return 100
        enabled = self.enabled_phases or list(PHASE_WEIGHTS)
        weights = [PHASE_WEIGHTS.get(p, 0.0) for p in enabled]
        total_w = sum(weights) or 1.0
        idx = self.phase_index if 0 <= self.phase_index < len(weights) else 0
        done_w = sum(weights[:idx])
        ratio = min(self.current / self.total, 1.0) if self.total > 0 else 0.0
        return int(((done_w + weights[idx] * ratio) / total_w) * 100)

    @property
    def eta_seconds(self) -> float:
        """تخمین زمان باقی‌مانده بر اساس سرعت فعلی."""
        p = self.percent
        if p <= 0 or p >= 100 or self.elapsed <= 0:
            return 0.0
        return self.elapsed * (100 - p) / p

    @property
    def eta_text(self) -> str:
        s = int(self.eta_seconds)
        if not s:
            return ""
        if s < 60:
            return f"حدود {s} ثانیه مانده"
        return f"حدود {s // 60} دقیقه و {s % 60} ثانیه مانده"

    @property
    def elapsed_text(self) -> str:
        """زمان سپری‌شده به صورت متن فارسی."""
        if self.elapsed < 60:
            return f"{self.elapsed:.0f} ثانیه"
        minutes = int(self.elapsed // 60)
        seconds = int(self.elapsed % 60)
        return f"{minutes} دقیقه و {seconds} ثانیه"

    @property
    def changes_text(self) -> str:
        """تغییرات زنده به صورت متن."""
        if not self.changes:
            return ""
        labels = {
            "courses": "درس",
            "contents": "فایل",
            "events": "رویداد",
            "posts": "پست",
            "assignments": "تکلیف",
            "members": "عضو",
        }
        parts = []
        for key, count in self.changes.items():
            if count > 0:
                label = labels.get(key, key)
                parts.append(f"{count} {label}")
        if not parts:
            return ""
        return "📢 " + "، ".join(parts) + " جدید"


# Type alias برای callback
ProgressCallback = Callable[[SyncProgress], None]