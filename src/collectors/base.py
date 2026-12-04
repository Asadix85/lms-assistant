"""Base Collector با تلاش مجدد خودکار."""
import time
from abc import ABC, abstractmethod

from loguru import logger

from src.core.http_client import LMSHttpClient


class BaseCollector(ABC):
    """کلاس پایه برای همه collectorها."""

    MAX_ATTEMPTS = 2
    RETRY_DELAY = 1.2

    def __init__(self, client: LMSHttpClient) -> None:
        self.client = client

    @abstractmethod
    def collect(self) -> str:
        """دریافت HTML خام از LMS.

        Returns:
            HTML به‌صورت رشته
        """
        ...

    def collect_with_retry(self) -> str:
        """collect با یک تلاش مجدد برای خطاهای گذرا (502/503/timeout)."""
        last: Exception | None = None
        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            try:
                return self.collect()
            except Exception as e:  # noqa: BLE001
                last = e
                if attempt < self.MAX_ATTEMPTS:
                    wait = self.RETRY_DELAY * attempt
                    logger.warning(
                        f"{type(self).__name__}: تلاش {attempt} ناموفق ({e}) — "
                        f"تکرار پس از {wait:.1f} ثانیه"
                    )
                    time.sleep(wait)
        raise last  # type: ignore[misc]