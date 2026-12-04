"""سرویس اصلی LMS Assistant: مدیریت login و multi-domain + کش دیوار."""
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

from loguru import logger

from src.collectors.contents import ContentsCollector
from src.collectors.courses import CoursesCollector
from src.collectors.events import EventsCollector
from src.collectors.wall import WallCollector
from src.core.auth import LMSAuth
from src.core.http_client import LMSHttpClient
from src.models.assignment import Assignment
from src.models.content import Content
from src.models.course import Course
from src.models.event import Event
from src.models.member import Member
from src.models.post import Post
from src.parsers.contents import ContentParser
from src.parsers.courses import CourseParser
from src.parsers.events import EventParser
from src.parsers.wall import WallParser


class LMSAssistant:
    """مدیریت کامل LMS: login + multi-domain + collect.

    بهبودهای این نسخه:
    - دامنهٔ پایه (lms4) همیشه فعال؛ حتی وقتی نشست از کوکی بازیابی شود
      (رفع باگ «دامنه lms4 فعال نیست» که نصف درس‌ها را بی‌صدا رد می‌کرد)
    - قفل برای لاگین مجدد و فعال‌سازی دامنه (ایمن در حالت چند نخ)
    - فعال‌سازی موازی دامنه‌های یکتا پس از دریافت درس‌ها
    - کش HTML دیوار: هر درس فقط یک‌بار دانلود می‌شود (wall + schedule + members)
    - retry خودکار در سطح collector (collect_with_retry)
    - رد شدن درس دیگر بی‌صدا نیست: در skipped_courses ثبت و ERROR لاگ می‌شود
    """

    BASE_DOMAIN = "lms4"

    DOMAIN_URLS = {
        "lms3": "https://lms3.ui.ac.ir",
        "lms4": "https://lms4.ui.ac.ir",
        "lms5": "https://lms5.ui.ac.ir",
    }

    def __init__(self, username: str, password: str) -> None:
        self.username = username
        self.password = password
        self.client = LMSHttpClient(base_url=self.DOMAIN_URLS[self.BASE_DOMAIN])
        # 👇 اتصال متد لاگین به عنوان Callback برای لاگین خودکار
        self.client.reauth_callback = self._re_authenticate
        self.auth = LMSAuth(self.client)
        self.course_parser = CourseParser(base_url=self.DOMAIN_URLS[self.BASE_DOMAIN])
        self.event_parser = EventParser(base_url=self.DOMAIN_URLS[self.BASE_DOMAIN])
        # 👇 دامنهٔ پایه همیشه فعال است (login کامل یا بازیابی از کوکی)
        self.active_domains: set[str] = {self.BASE_DOMAIN}
        # درس‌هایی که به‌دلیل دامنهٔ غیرفعال رد شدند (هرگز بی‌صدا نباشد)
        self.skipped_courses: list[str] = []
        # کش HTML دیوار برای هر اجرای sync
        self._wall_cache: dict[str, str | None] = {}
        self._domain_lock = threading.Lock()
        self._auth_lock = threading.Lock()

    # === Auth ===
    def _re_authenticate(self) -> bool:
        """وقتی صدا زده می‌شود که سامانه بگوید نشست منقضی شده است.
        قفل باعث می‌شود در فازهای موازی فقط یک نخ لاگین مجدد انجام دهد."""
        with self._auth_lock:
            logger.info("🔄 در حال لاگین مجدد در پس‌زمینه...")
            return self.auth.login(self.username, self.password)

    def login(self) -> bool:
        success = self._re_authenticate()
        if success:
            self.active_domains.add(self.BASE_DOMAIN)
            logger.info(f"✅ Login به {self.BASE_DOMAIN} موفق")
            self._fetch_full_name()
        return success

    def _fetch_full_name(self) -> None:
        """استخراج نام کامل کاربر از nodemain."""
        try:
            from src.parsers.user_parser import UserParser

            r = self.client.get("/pages/nodemain")
            if r.status_code == 200:
                parser = UserParser()
                name = parser.parse_full_name(r.text)
                if name:
                    self._full_name = name
                    logger.info(f"نام کاربر: {name}")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"خطا در استخراج نام: {e}")

    @property
    def full_name(self) -> str | None:
        """نام کامل کاربر."""
        return getattr(self, "_full_name", None)

    @property
    def is_authenticated(self) -> bool:
        return self.auth.is_authenticated

    @property
    def user_id(self) -> str | None:
        return self.auth.user_id

    # === Activate Domain ===
    def activate_domain(self, nodeg_url: str, domain: str) -> bool:
        if domain in self.active_domains:
            return True
        with self._domain_lock:
            # بررسی دوم داخل قفل: شاید نخ دیگر همان دامنه را فعال کرده باشد
            if domain in self.active_domains:
                return True
            try:
                logger.debug(f"فعال‌سازی دامنه {domain} از طریق nodeg...")
                r = self.client.get(nodeg_url, timeout=30)
                if r.status_code == 200:
                    self.active_domains.add(domain)
                    logger.info(f"✅ دامنه {domain} فعال شد")
                    return True
                logger.warning(f"❌ فعال‌سازی {domain} ناموفق: {r.status_code}")
                return False
            except Exception as e:  # noqa: BLE001
                logger.error(f"خطا در فعال‌سازی {domain}: {e}")
                return False

    def activate_domains_for(self, courses: list[Course]) -> None:
        """فعال‌سازی موازی دامنه‌های یکتا — قبل از فازهای موازی contents/wall."""
        targets: dict[str, str] = {}
        for c in courses:
            if c.nodeg_url and c.domain not in self.active_domains and c.domain not in targets:
                targets[c.domain] = c.nodeg_url
        if not targets:
            return
        with ThreadPoolExecutor(max_workers=min(4, len(targets))) as ex:
            futs = [ex.submit(self.activate_domain, url, d) for d, url in targets.items()]
            for f in as_completed(futs):
                f.result()

    def _ensure_domain(self, course: Course) -> bool:
        """فعال‌بودن دامنهٔ درس را تضمین می‌کند؛ وگرنه درس را ثبت رد می‌کند."""
        if course.domain in self.active_domains:
            return True
        if course.domain == self.BASE_DOMAIN:
            self.active_domains.add(course.domain)
            return True
        if course.nodeg_url:
            return self.activate_domain(course.nodeg_url, course.domain)
        logger.error(
            f"❌ درس {course.name}: دامنهٔ {course.domain} فعال نیست و nodeg هم ندارد — رد شد"
        )
        if course.id not in self.skipped_courses:
            self.skipped_courses.append(course.id)
        return False

    # === Courses ===
    def get_all_courses(self) -> list[Course]:
        collector = CoursesCollector(self.client)
        html = collector.collect_with_retry()
        courses = self.course_parser.parse(html)
        # فعال‌سازی موازی همهٔ دامنه‌ها یک‌جا (به‌جای حلقهٔ سریال)
        self.activate_domains_for(courses)
        return courses

    def get_active_courses(self) -> list[Course]:
        return [c for c in self.get_all_courses() if c.is_active]

    # === Contents ===
    def get_course_contents(self, course: Course) -> list[Content]:
        if not self._ensure_domain(course):
            return []
        collector = ContentsCollector(self.client, course=course)
        html = collector.collect_with_retry()
        base_url = self.DOMAIN_URLS.get(course.domain, self.DOMAIN_URLS[self.BASE_DOMAIN])
        parser = ContentParser(course_id=course.group_id, base_url=base_url)
        return parser.parse(html)

    def get_all_contents(self) -> dict[str, list[Content]]:
        courses = self.get_active_courses()
        result: dict[str, list[Content]] = {}
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(self.get_course_contents, c): c for c in courses}
            for f in as_completed(futs):
                c = futs[f]
                try:
                    contents = f.result()
                except Exception as e:  # noqa: BLE001
                    logger.error(f"خطا در محتوای {c.name}: {e}")
                    continue
                if contents:
                    result[c.id] = contents
        return result

    # === Events ===
    def get_all_events(self) -> list[Event]:
        collector = EventsCollector(self.client)
        html = collector.collect_with_retry()
        return self.event_parser.parse(html)

    # === Wall (Posts + Assignments) — با کش HTML ===
    def clear_wall_cache(self) -> None:
        """پاک‌کردن کش دیوار (در پایان هر sync صدا زده می‌شود)."""
        self._wall_cache.clear()

    def invalidate_wall_cache(self, course_id: str) -> None:
        self._wall_cache.pop(course_id, None)

    def get_course_wall_html(self, course: Course) -> str | None:
        """HTML خام صفحهٔ wall درس — هر درس فقط یک‌بار دانلود می‌شود."""
        if course.id in self._wall_cache:
            return self._wall_cache[course.id]
        if not self._ensure_domain(course):
            self._wall_cache[course.id] = None
            return None
        try:
            collector = WallCollector(self.client, course=course)
            html: str | None = collector.collect_with_retry()
        except Exception as e:  # noqa: BLE001
            logger.error(f"خطا در wall {course.name}: {e}")
            html = None
        self._wall_cache[course.id] = html
        return html

    def parse_wall_html(self, course: Course, html: str) -> tuple[list[Post], list[Assignment]]:
        """پارس HTML دیوار بدون درخواست شبکه — مشترک بین wall و schedule و members."""
        base_url = self.DOMAIN_URLS.get(course.domain, self.DOMAIN_URLS[self.BASE_DOMAIN])
        parser = WallParser(course_id=course.group_id, base_url=base_url)
        return parser.parse(html)

    def get_course_wall(self, course: Course) -> tuple[list[Post], list[Assignment]]:
        """دریافت Postها و Assignmentهای یک درس (از کش استفاده می‌کند)."""
        html = self.get_course_wall_html(course)
        if not html:
            return [], []
        try:
            return self.parse_wall_html(course, html)
        except Exception as e:  # noqa: BLE001
            logger.error(f"خطا در parse wall {course.name}: {e}")
            return [], []

    def get_all_wall_data(
        self,
    ) -> tuple[dict[str, list[Post]], dict[str, list[Assignment]]]:
        """دریافت wall همه دروس فعال (موازی)."""
        courses = self.get_active_courses()
        posts_by_course: dict[str, list[Post]] = {}
        assignments_by_course: dict[str, list[Assignment]] = {}
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(self.get_course_wall, c): c for c in courses}
            for f in as_completed(futs):
                c = futs[f]
                posts, assignments = f.result()
                if posts:
                    posts_by_course[c.id] = posts
                if assignments:
                    assignments_by_course[c.id] = assignments
        return posts_by_course, assignments_by_course

    # === Members ===
    def get_course_members(self, course: Course) -> list[Member]:
        """دریافت اعضای درس از wall (از همان HTML کش‌شده استفاده می‌کند)."""
        from src.parsers.members import MemberParser

        html = self.get_course_wall_html(course)
        if not html:
            return []
        try:
            base_url = self.DOMAIN_URLS.get(course.domain, self.DOMAIN_URLS[self.BASE_DOMAIN])
            parser = MemberParser(
                course_id=course.group_id,
                teacher_name=course.teacher,
                base_url=base_url,
            )
            return parser.parse(html)
        except Exception as e:  # noqa: BLE001
            logger.error(f"خطا در اعضای {course.name}: {e}")
            return []

    # === Lifecycle ===
    def close(self) -> None:
        self.client.close()

    def __enter__(self) -> "LMSAssistant":
        return self

    def __exit__(self, *args) -> None:
        self.close()

    def __repr__(self) -> str:
        status = "authenticated" if self.is_authenticated else "not authenticated"
        domains = ", ".join(sorted(self.active_domains)) or "none"
        return f"LMSAssistant({status}, domains=[{domains}])"