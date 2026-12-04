"""Settings Manager: ذخیره و بازیابی تنظیمات (با اتصال و schema کش‌شده)."""
from contextlib import contextmanager

from loguru import logger

from src.storage.database import Database
from src.storage.repositories import SettingRepository
from src.utils.paths import get_data_path


class SettingsManager:
    """مدیریت تنظیمات ذخیره‌شده."""

    _schema_ready = False
    """schema یک‌بار در هر فرآیند ساخته می‌شود (CREATE IF NOT EXISTS تکرارش بیهوده است)."""

    # کلیدهای تنظیمات
    KEY_THEME = "app_theme"
    KEY_WINDOW_GEOMETRY = "window_geometry"
    KEY_WINDOW_STATE = "window_state"
    KEY_LAST_PAGE = "last_page"

    # ⚠️ کلیدهای Sync (استاندارد — هماهنگ با SyncService)
    KEY_SYNC_COURSES = "sync_courses"
    KEY_SYNC_CONTENTS = "sync_contents"
    KEY_SYNC_EVENTS = "sync_events"
    KEY_SYNC_WALL = "sync_wall"  # ← wall = posts + assignments
    KEY_SYNC_MEMBERS = "sync_members"

    # نگاشت keyهای UI به keyهای DB
    SYNC_KEY_MAP = {
        "courses": KEY_SYNC_COURSES,
        "contents": KEY_SYNC_CONTENTS,
        "events": KEY_SYNC_EVENTS,
        "wall": KEY_SYNC_WALL,
        "members": KEY_SYNC_MEMBERS,
    }

    @classmethod
    def _get_db_path(cls) -> str:
        return str(get_data_path("lms.db"))

    @classmethod
    @contextmanager
    def _connect(cls):
        """یک اتصال با init_schema فقط یک‌بار در کل فرآیند."""
        with Database(cls._get_db_path()) as db:
            if not cls._schema_ready:
                db.init_schema()
                cls._schema_ready = True
            yield db

    # === Sync settings ===
    @classmethod
    def get_sync_settings(cls) -> dict:
        """خواندن همه‌ی تنظیمات Sync با یک اتصال."""
        defaults = {
            cls.KEY_SYNC_COURSES: "true",
            cls.KEY_SYNC_CONTENTS: "true",
            cls.KEY_SYNC_EVENTS: "true",
            cls.KEY_SYNC_WALL: "true",
            cls.KEY_SYNC_MEMBERS: "false",
        }
        try:
            values = cls.load_many(list(defaults.keys()), defaults)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"خطا در خواندن تنظیمات sync: {e}")
            values = dict(defaults)
        return {ui: values.get(db_key, defaults[db_key]) == "true" for ui, db_key in cls.SYNC_KEY_MAP.items()}

    @classmethod
    def save_sync_settings(cls, settings: dict) -> None:
        """ذخیره‌ی تنظیمات Sync با یک اتصال و یک تراکنش."""
        pairs: list[tuple[str, str]] = []
        for ui_key, value in settings.items():
            db_key = cls.SYNC_KEY_MAP.get(ui_key)
            if db_key is None:
                logger.warning(f"کلید ناشناخته: {ui_key}")
                continue
            pairs.append((db_key, "true" if value else "false"))
        if not pairs:
            return
        try:
            with cls._connect() as db:
                repo = SettingRepository(db)
                for db_key, raw in pairs:
                    repo.set(db_key, raw)
            logger.debug(f"ذخیرهٔ دسته‌ای تنظیمات sync: {[k for k, _ in pairs]}")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"خطا در ذخیرهٔ تنظیمات sync: {e}")

    # === Generic key/value ===
    @classmethod
    def save(cls, key: str, value: str) -> None:
        """ذخیره‌ی یک تنظیم."""
        try:
            with cls._connect() as db:
                SettingRepository(db).set(key, value)
                logger.debug(f"ذخیره: {key} = {value[:50]}")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"خطا در ذخیره {key}: {e}")

    @classmethod
    def load(cls, key: str, default: str | None = None) -> str | None:
        """خواندن یک تنظیم."""
        try:
            with cls._connect() as db:
                value = SettingRepository(db).get(key, default)
                logger.debug(f"بازیابی: {key} = {value[:50] if value else None}")
                return value
        except Exception as e:  # noqa: BLE001
            logger.warning(f"خطا در بازیابی {key}: {e}")
            return default

    @classmethod
    def load_many(cls, keys: list[str], defaults: dict[str, str] | None = None) -> dict[str, str | None]:
        """خواندن چند کلید با یک اتصال."""
        defaults = defaults or {}
        try:
            with cls._connect() as db:
                repo = SettingRepository(db)
                return {k: repo.get(k, defaults.get(k)) for k in keys}
        except Exception as e:  # noqa: BLE001
            logger.warning(f"خطا در خواندن دسته‌ای: {e}")
            return {k: defaults.get(k) for k in keys}

    # === Shortcuts ===
    @classmethod
    def save_theme(cls, mode: str) -> None:
        cls.save(cls.KEY_THEME, mode)

    @classmethod
    def load_theme(cls, default: str = "light") -> str:
        return cls.load(cls.KEY_THEME, default) or default

    @classmethod
    def save_geometry(cls, geometry_bytes: bytes) -> None:
        """ذخیره‌ی geometry پنجره."""
        import base64

        encoded = base64.b64encode(geometry_bytes).decode("utf-8")
        cls.save(cls.KEY_WINDOW_GEOMETRY, encoded)

    @classmethod
    def load_geometry(cls) -> bytes | None:
        """بازیابی geometry پنجره."""
        encoded = cls.load(cls.KEY_WINDOW_GEOMETRY)
        if not encoded:
            return None
        import base64

        try:
            return base64.b64decode(encoded.encode("utf-8"))
        except Exception:  # noqa: BLE001
            return None

    @classmethod
    def save_last_page(cls, page_key: str) -> None:
        cls.save(cls.KEY_LAST_PAGE, page_key)

    @classmethod
    def load_last_page(cls, default: str = "dashboard") -> str:
        return cls.load(cls.KEY_LAST_PAGE, default) or default