"""Base Parser."""
from abc import ABC, abstractmethod
from typing import Any


class BaseParser(ABC):
    """کلاس پایه برای همه parserها.

    نکته: خروجی `parse` لزوماً list نیست؛ مثلاً WallParser یک tuple
    ``(posts, assignments)`` برمی‌گرداند و CourseScheduleParser یک مدل
    یا None. بنابراین hint کلی Any است تا قرارداد واقعی را منعکس کند.
    """

    @abstractmethod
    def parse(self, html: str) -> Any:
        """تبدیل HTML به مدل(ها).

        Args:
            html: محتوای HTML

        Returns:
            list یا tuple یا مدل یکتا (بسته به parser)
        """
        ...