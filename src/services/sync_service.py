"""سرویس اصلی Sync بین LMS و دیتابیس.

بهینه‌سازی‌های این نسخه:
- هر درس فقط یک‌بار HTML دیوار را دانلود می‌کند (فاز wall و schedules مشترک)
- ثبت Change برای پست و تکلیف جدید (قبلاً فقط course/content/event ثبت می‌شد)
- تشخیص حذف/انقضا (REMOVED) فقط وقتی کل فاز موفق بوده — با گارد all_ids
- زمان UTC برای last_sync (فرانت آن را UTC تفسیر می‌کند)
- درس‌های ناموفق/ردشده در result.failed_courses (هرگز بی‌صدا نه)
- زمان هر فاز در result.phase_times
- درصد پیشرفت بر اساس فازهای فعال + ETA
"""
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from loguru import logger

from src.collectors.members import MembersCollector
from src.models.change import Change, ChangeType, EntityType
from src.parsers.members import MemberParser
from src.services.sync_progress import ProgressCallback, SyncProgress
from src.services.sync_result import SyncResult
from src.storage.repositories import (
    AssignmentRepository,
    ChangeRepository,
    ContentRepository,
    CourseRepository,
    EventRepository,
    MemberRepository,
    PostRepository,
    SettingRepository,
)


def _et(name: str):
    """دسترسی امن به عضو EntityType؛ اگر در مدل نبود، None."""
    return getattr(EntityType, name, None)


def _ct(name: str):
    """دسترسی امن به عضو ChangeType؛ اگر در مدل نبود، None."""
    return getattr(ChangeType, name, None)


class SyncService:
    """هماهنگ‌سازی اطلاعات LMS با دیتابیس محلی."""

    DOMAIN_URLS = {
        "lms3": "https://lms3.ui.ac.ir",
        "lms4": "https://lms4.ui.ac.ir",
        "lms5": "https://lms5.ui.ac.ir",
    }

    def __init__(self, assistant, db, user_id: str) -> None:
        if not user_id:
            raise ValueError("SyncService نیازمند user_id است")
        self.assistant = assistant
        self.db = db
        self.user_id = user_id
        self.course_repo = CourseRepository(db, user_id)
        self.content_repo = ContentRepository(db, user_id)
        self.event_repo = EventRepository(db, user_id)
        self.post_repo = PostRepository(db, user_id)
        self.assignment_repo = AssignmentRepository(db, user_id)
        self.member_repo = MemberRepository(db, user_id)
        self.change_repo = ChangeRepository(db, user_id)
        self.setting_repo = SettingRepository(db, user_id)
        self._on_progress: ProgressCallback = lambda p: None
        self._start_time: float = 0.0
        self._enabled_phases: list[str] = []
        self._failed: set[str] = set()

    # =============================================================
    # Progress helpers
    # =============================================================
    def _notify(
        self,
        phase: str,
        message: str = "",
        current: int = 0,
        total: int = 0,
        changes: dict[str, int] | None = None,
    ) -> None:
        """ارسال وضعیت progress به callback."""
        phase_index = (
            self._enabled_phases.index(phase) if phase in self._enabled_phases else 0
        )
        progress = SyncProgress(
            phase=phase,
            phase_index=phase_index,
            total_phases=len(self._enabled_phases),
            enabled_phases=list(self._enabled_phases),
            current=current,
            total=total,
            message=message,
            changes=changes or {},
            elapsed=time.perf_counter() - self._start_time,
        )
        self._on_progress(progress)

    def _result_changes(self, result: SyncResult) -> dict[str, int]:
        """تغییرات زنده از SyncResult."""
        return {
            "courses": result.courses_new,
            "contents": result.contents_new,
            "events": result.events_new,
            "posts": result.posts_new,
            "assignments": result.assignments_new,
            "members": result.members_new,
        }

    # =============================================================
    # Main sync
    # =============================================================
    def sync(self, on_progress: ProgressCallback | None = None) -> SyncResult:
        """اجرای کامل Sync."""
        start_time = time.perf_counter()
        self._start_time = start_time
        self._failed = set()
        if on_progress is not None:
            self._on_progress = on_progress
        result = SyncResult()
        course_names: dict[str, str] = {}
        try:
            # =====================================================
            # Settings
            # =====================================================
            first_sync = self.setting_repo.get("first_sync", "pending") != "done"
            result.is_first_sync = first_sync
            sync_contents = self.setting_repo.get("sync_contents", "true") == "true"
            sync_events = self.setting_repo.get("sync_events", "true") == "true"
            sync_wall = self.setting_repo.get("sync_wall", "true") == "true"
            sync_members = self.setting_repo.get("sync_members", "false") == "true"

            # === ساخت لیست فازهای فعال ===
            self._enabled_phases = ["login", "courses", "schedules"]
            if sync_contents:
                self._enabled_phases.append("contents")
            if sync_events:
                self._enabled_phases.append("events")
            if sync_wall:
                self._enabled_phases.append("wall")
            if sync_members:
                self._enabled_phases.append("members")

            # =====================================================
            # Login
            # =====================================================
            self._notify(phase="login", message="ورود به LMS...", current=1, total=1)

            # =====================================================
            # Courses
            # =====================================================
            self._notify(phase="courses", message="دریافت لیست درس‌ها...", current=0, total=1)
            phase_start = time.perf_counter()
            courses = self.assistant.get_all_courses()
            active_courses = [c for c in courses if c.is_active]
            course_names = {c.id: c.name for c in courses}
            self._sync_courses(result, first_sync, courses)
            result.phase_times["courses"] = time.perf_counter() - phase_start
            # تشخیص درس‌های حذفشده (کل فهرست در یک درخواست می‌آید → امن)
            result.courses_removed = self._mark_removed(
                self.course_repo, {c.id for c in courses}, "COURSE", first_sync
            )
            self._notify(
                phase="courses",
                message="درس‌ها دریافت شد",
                current=1,
                total=1,
                changes=self._result_changes(result),
            )
            logger.info("Sync phase 'courses' completed in {:.2f}s", result.phase_times["courses"])

            # =====================================================
            # Contents
            # =====================================================
            failed_contents: set[str] = set()
            seen_contents: set[str] = set()
            if sync_contents:
                phase_start = time.perf_counter()
                self._notify(
                    phase="contents",
                    message="دریافت محتوای درس‌ها...",
                    current=0,
                    total=len(active_courses),
                    changes=self._result_changes(result),
                )
                self._sync_contents(result, first_sync, active_courses, failed_contents, seen_contents)
                result.phase_times["contents"] = time.perf_counter() - phase_start
                if not failed_contents:
                    result.contents_removed = self._mark_removed(
                        self.content_repo, seen_contents, "CONTENT", first_sync
                    )
                self._notify(
                    phase="contents",
                    message="محتوای درس‌ها دریافت شد",
                    current=len(active_courses),
                    total=len(active_courses),
                    changes=self._result_changes(result),
                )
                logger.info("Sync phase 'contents' completed in {:.2f}s", result.phase_times["contents"])

            # =====================================================
            # Events
            # =====================================================
            failed_events: set[str] = set()
            seen_events: set[str] = set()
            if sync_events:
                phase_start = time.perf_counter()
                self._notify(
                    phase="events",
                    message="دریافت رویدادها...",
                    current=0,
                    total=1,
                    changes=self._result_changes(result),
                )
                self._sync_events(result, first_sync, failed_events, seen_events)
                result.phase_times["events"] = time.perf_counter() - phase_start
                if not failed_events:
                    result.events_removed = self._mark_removed(
                        self.event_repo, seen_events, "EVENT", first_sync
                    )
                self._notify(
                    phase="events",
                    message="رویدادها دریافت شد",
                    current=1,
                    total=1,
                    changes=self._result_changes(result),
                )
                logger.info("Sync phase 'events' completed in {:.2f}s", result.phase_times["events"])

            # =====================================================
            # Wall (HTML یک‌بار دانلود و کش می‌شود)
            # =====================================================
            failed_wall: set[str] = set()
            seen_posts: set[str] = set()
            seen_assigns: set[str] = set()
            if sync_wall:
                phase_start = time.perf_counter()
                self._notify(
                    phase="wall",
                    message="دریافت wall درس‌ها...",
                    current=0,
                    total=len(active_courses),
                    changes=self._result_changes(result),
                )
                self._sync_wall(result, first_sync, active_courses, failed_wall, seen_posts, seen_assigns)
                result.phase_times["wall"] = time.perf_counter() - phase_start
                if not failed_wall:
                    result.posts_removed = self._mark_removed(
                        self.post_repo, seen_posts, "POST", first_sync
                    )
                    result.assignments_removed = self._mark_removed(
                        self.assignment_repo, seen_assigns, "ASSIGNMENT", first_sync
                    )
                self._notify(
                    phase="wall",
                    message="wall درس‌ها دریافت شد",
                    current=len(active_courses),
                    total=len(active_courses),
                    changes=self._result_changes(result),
                )
                logger.info("Sync phase 'wall' completed in {:.2f}s", result.phase_times["wall"])

            # =====================================================
            # Schedules (از همان HTML کش‌شدهٔ wall — درخواست اضافه صفر)
            # =====================================================
            phase_start = time.perf_counter()
            self._notify(
                phase="schedules",
                message="دریافت برنامه‌ی کلاس‌ها...",
                current=0,
                total=len(active_courses),
            )
            self._sync_schedules(result, active_courses)
            result.phase_times["schedules"] = time.perf_counter() - phase_start
            self._notify(
                phase="schedules",
                message="برنامه‌ی کلاس‌ها دریافت شد",
                current=len(active_courses),
                total=len(active_courses),
            )
            logger.info("Sync phase 'schedules' completed in {:.2f}s", result.phase_times["schedules"])

            # =====================================================
            # Members
            # =====================================================
            if sync_members:
                phase_start = time.perf_counter()
                self._notify(
                    phase="members",
                    message="دریافت اعضای درس‌ها...",
                    current=0,
                    total=len(active_courses),
                    changes=self._result_changes(result),
                )
                self._sync_members(result, first_sync, active_courses)
                result.phase_times["members"] = time.perf_counter() - phase_start
                self._notify(
                    phase="members",
                    message="اعضای درس‌ها دریافت شد",
                    current=len(active_courses),
                    total=len(active_courses),
                    changes=self._result_changes(result),
                )
                logger.info("Sync phase 'members' completed in {:.2f}s", result.phase_times["members"])

            # =====================================================
            # Finish
            # =====================================================
            skipped = set(getattr(self.assistant, "skipped_courses", []))
            if skipped:
                names = [course_names.get(i, i) for i in sorted(skipped)]
                logger.warning(f"⚠️ {len(names)} درس به‌دلیل دامنهٔ غیرفعال همگام نشد: {names}")
                self._failed |= skipped
            self._failed |= failed_contents | failed_wall | failed_events
            result.failed_courses = [course_names.get(i, i) for i in sorted(self._failed)]
            # ✅ UTC: فرانت مقدار را UTC تفسیر می‌کند
            self.setting_repo.set("last_sync", datetime.now(timezone.utc).isoformat())
            if first_sync:
                self.setting_repo.set("first_sync", "done")
            result.duration_seconds = time.perf_counter() - start_time
            self._notify(
                phase="done",
                message="Sync کامل شد",
                current=1,
                total=1,
                changes=self._result_changes(result),
            )
            logger.info("Sync completed in {:.2f}s", result.duration_seconds)
            return result
        except Exception as exc:  # noqa: BLE001
            result.error = str(exc)
            result.duration_seconds = time.perf_counter() - start_time
            logger.exception("Sync failed")
            self._notify(
                phase="error",
                message=f"خطا: {exc}",
                changes=self._result_changes(result),
            )
            return result
        finally:
            # کش دیوار فقط برای همین اجراست
            clear = getattr(self.assistant, "clear_wall_cache", None)
            if callable(clear):
                clear()

    # =============================================================
    # Courses
    # =============================================================
    def _sync_courses(self, result: SyncResult, first_sync: bool, courses) -> None:
        for course in courses:
            old_course = self.course_repo.get_by_id(course.id)
            self.course_repo.save(course)
            if old_course is None:
                result.courses_new += 1
                if not first_sync:
                    self._save_change(
                        change_type=ChangeType.NEW,
                        entity_type=EntityType.COURSE,
                        entity_id=course.id,
                        course_id=course.id,
                        data={"title": course.title},
                    )
            else:
                result.courses_updated += 1

    # =============================================================
    # Contents
    # =============================================================
    def _sync_contents(self, result, first_sync, courses, failed: set[str], seen: set[str]) -> None:
        def fetch(course):
            try:
                contents = self.assistant.get_course_contents(course)
                return course, contents
            except Exception:  # noqa: BLE001
                logger.exception("Failed to sync contents for course {}", course.id)
                failed.add(course.id)
                return course, []

        completed = 0
        total = len(courses)
        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = [executor.submit(fetch, course) for course in courses]
            for future in as_completed(futures):
                course, contents = future.result()
                completed += 1
                for content in contents:
                    seen.add(content.id)
                    old_content = self.content_repo.get_by_id(content.id)
                    self.content_repo.save(content)
                    if old_content is None:
                        result.contents_new += 1
                        if not first_sync:
                            self._save_change(
                                change_type=ChangeType.NEW,
                                entity_type=EntityType.CONTENT,
                                entity_id=content.id,
                                course_id=course.id,
                                data={"title": content.title},
                            )
                    else:
                        result.contents_updated += 1
                self._notify(
                    phase="contents",
                    message=f"محتوای {completed} از {total} درس",
                    current=completed,
                    total=total,
                    changes=self._result_changes(result),
                )

    # =============================================================
    # Events
    # =============================================================
    def _sync_events(self, result, first_sync, failed: set[str], seen: set[str]) -> None:
        try:
            events = self.assistant.get_all_events()
        except Exception:  # noqa: BLE001
            logger.exception("Failed to sync events")
            failed.add("__events__")
            return
        for event in events:
            seen.add(event.id)
            old_event = self.event_repo.get_by_id(event.id)
            self.event_repo.save(event)
            if old_event is None:
                result.events_new += 1
                if not first_sync:
                    self._save_change(
                        change_type=ChangeType.NEW,
                        entity_type=EntityType.EVENT,
                        entity_id=event.id,
                        data={"title": event.title},
                    )
            else:
                result.events_updated += 1
        # 🧹 پاک‌سازی ردیف‌های تکراری با شناسهٔ نسل قبل
        self._purge_legacy_events(seen)

    def _purge_legacy_events(self, seen: set[str]) -> None:
        """حذف رویدادهای تکراری با شناسهٔ قدیمی ``jaam_<room>``.

        پس از تغییر الگو به ``jaam_<room>_<yyyymmdd>``، ردیف قدیمیِ همان جلسه
        باید حذف شود وگرنه هر جلسه دو بار در تقویم دیده می‌شود.
        فقط وقتی حذف می‌کنیم که معادل جدیدِ همان اتاق+همان تاریخ دیده شده باشد.
        """
        delete_fn = (
            getattr(self.event_repo, "delete", None)
            or getattr(self.event_repo, "delete_by_id", None)
            or getattr(self.event_repo, "remove", None)
        )
        if not callable(delete_fn):
            logger.warning("event_repo متد delete ندارد؛ پاک‌سازی legacy انجام نشد")
            return

        rooms = set()
        for eid in seen:
            parts = eid.split("_")
            if len(parts) == 3 and parts[0] == "jaam":
                rooms.add(parts[1])

        removed = 0
        for room in rooms:
            legacy_id = f"jaam_{room}"
            if legacy_id in seen:
                continue
            leg = self.event_repo.get_by_id(legacy_id)
            if leg is None:
                continue
            # فقط حذف اگر معادل جدیدِ همان تاریخ دیده شده باشد
            key = None
            sa = getattr(leg, "start_at", None)
            if sa is not None:
                try:
                    key = f"jaam_{room}_{sa.strftime('%Y%m%d')}"
                except Exception:  # noqa: BLE001
                    key = None
            if key is None:
                key = next((e for e in seen if e.startswith(f"jaam_{room}_")), None)
            if key is not None and key in seen:
                try:
                    delete_fn(legacy_id)
                    removed += 1
                except Exception:  # noqa: BLE001
                    logger.warning(f"حذف رویداد قدیمی {legacy_id} ناموفق بود")
        if removed:
            logger.info(f"🧹 {removed} رویداد تکراری با شناسهٔ قدیمی حذف شد")

    # =============================================================
    # Wall
    # =============================================================
    def _sync_wall(self, result, first_sync, courses, failed: set[str], seen_posts: set[str], seen_assigns: set[str]) -> None:
        def fetch(course):
            html = self.assistant.get_course_wall_html(course)
            if not html:
                failed.add(course.id)
                return course, [], []
            try:
                posts, assignments = self.assistant.parse_wall_html(course, html)
            except Exception:  # noqa: BLE001
                logger.exception("Failed to parse wall for course {}", course.id)
                failed.add(course.id)
                return course, [], []
            return course, posts, assignments

        completed = 0
        total = len(courses)
        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = [executor.submit(fetch, course) for course in courses]
            for future in as_completed(futures):
                course, posts, assignments = future.result()
                completed += 1
                self._sync_posts(result, first_sync, course, posts, seen_posts)
                self._sync_assignments(result, first_sync, course, assignments, seen_assigns)
                self._notify(
                    phase="wall",
                    message=f"wall {completed} از {total} درس",
                    current=completed,
                    total=total,
                    changes=self._result_changes(result),
                )

    # =============================================================
    # Posts
    # =============================================================
    def _sync_posts(self, result, first_sync, course, posts, seen: set[str]) -> None:
        et_post = _et("POST")
        for post in posts:
            seen.add(post.id)
            old_post = self.post_repo.get_by_id(post.id)
            self.post_repo.save(post)
            if old_post is None:
                result.posts_new += 1
                # ✅ قبلاً Change ثبت نمی‌شد و pulse داشبورد پست‌ها را نمی‌دید
                if not first_sync and et_post is not None:
                    self._save_change(
                        change_type=ChangeType.NEW,
                        entity_type=et_post,
                        entity_id=post.id,
                        course_id=course.id,
                        data={"title": getattr(post, "author", "") or post.id},
                    )
            else:
                result.posts_updated += 1

    # =============================================================
    # Assignments
    # =============================================================
    def _sync_assignments(self, result, first_sync, course, assignments, seen: set[str]) -> None:
        et_assign = _et("ASSIGNMENT")
        for assignment in assignments:
            seen.add(assignment.id)
            old_assignment = self.assignment_repo.get_by_id(assignment.id)
            self.assignment_repo.save(assignment)
            if old_assignment is None:
                result.assignments_new += 1
                if not first_sync and et_assign is not None:
                    self._save_change(
                        change_type=ChangeType.NEW,
                        entity_type=et_assign,
                        entity_id=assignment.id,
                        course_id=course.id,
                        data={"title": assignment.title},
                    )
            else:
                result.assignments_updated += 1

    # =============================================================
    # Members
    # =============================================================
    def _sync_members(self, result, first_sync, courses) -> None:
        """Sync اعضای درس‌ها (دانشجو + استاد + پشتیبان)."""

        def fetch(course):
            try:
                collector = MembersCollector(self.assistant.client, course)
                base_url = self.DOMAIN_URLS.get(course.domain, "https://lms4.ui.ac.ir")
                parser = MemberParser(
                    course_id=course.group_id,
                    teacher_name=course.teacher,
                    base_url=base_url,
                )
                members = []
                # === دانشجوها (چند صفحه با توقف هوشمند) ===
                for html in collector.collect_all_students():
                    members.extend(parser.parse(html, is_admin_page=False))
                # === ادمین‌ها / استادها (همهٔ صفحه‌ها) ===
                for html in collector.collect_all_admins():
                    members.extend(parser.parse(html, is_admin_page=True))
                return course, members
            except Exception:  # noqa: BLE001
                logger.exception("Failed to sync members for course {}", course.id)
                self._failed.add(course.id)
                return course, []

        completed = 0
        total = len(courses)
        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = [executor.submit(fetch, course) for course in courses]
            for future in as_completed(futures):
                course, members = future.result()
                completed += 1
                for member in members:
                    old_member = self.member_repo.get_by_id(member.id)
                    self.member_repo.save(member)
                    if old_member is None:
                        result.members_new += 1
                    else:
                        result.members_updated += 1
                self._notify(
                    phase="members",
                    message=f"اعضای {completed} از {total} درس",
                    current=completed,
                    total=total,
                    changes=self._result_changes(result),
                )

    # =============================================================
    # Schedules (از کش دیوار می‌خواند)
    # =============================================================
    def _sync_schedules(self, result: SyncResult, courses) -> None:
        """Sync برنامه‌ی هفتگی (زمان + مکان)."""
        from src.parsers.course_schedule_parser import CourseScheduleParser
        from src.storage.repositories.course_schedule_repo import CourseScheduleRepository

        parser = CourseScheduleParser()
        repo = CourseScheduleRepository(self.db, self.user_id)

        def fetch(course):
            html = self.assistant.get_course_wall_html(course)
            if not html:
                return course, None
            try:
                schedule = parser.parse(html, course.group_id)
                return course, schedule
            except Exception:  # noqa: BLE001
                logger.exception(f"خطا در schedule {course.id}")
                return course, None

        completed = 0
        total = len(courses)
        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = [executor.submit(fetch, c) for c in courses]
            for future in as_completed(futures):
                course, schedule = future.result()
                completed += 1
                if schedule:
                    repo.save(schedule)
                self._notify(
                    phase="schedules",
                    message=f"برنامه {completed} از {total} درس",
                    current=completed,
                    total=total,
                )

    # =============================================================
    # Changes
    # =============================================================
    def _save_change(
        self,
        change_type: ChangeType,
        entity_type: EntityType,
        entity_id: str,
        course_id: str | None = None,
        data: dict | None = None,
    ) -> None:
        """ساخت و ذخیره یک Change با API واقعی Repository."""
        change = Change(
            type=change_type,
            entity_type=entity_type,
            entity_id=entity_id,
            course_id=course_id,
            data=data or {},
        )
        self.change_repo.save(change)

    def _mark_removed(self, repo, seen: set[str], entity_name: str, first_sync: bool) -> int:
        """ثبت Change حذف برای آیتم‌هایی که در DB هستند ولی در sync نیامده‌اند.

        فقط وقتی صدا زده می‌شود که کل فاز موفق بوده (وگرنه حذف کاذب)
        و فقط اگر repository متد all_ids() را پیاده‌سازی کرده باشد.
        """
        et = _et(entity_name)
        rt = _ct("REMOVED")
        all_ids = getattr(repo, "all_ids", None)
        if first_sync or et is None or rt is None or not callable(all_ids):
            return 0
        try:
            missing = set(all_ids()) - seen
        except Exception:  # noqa: BLE001
            return 0
        for eid in missing:
            self._save_change(change_type=rt, entity_type=et, entity_id=eid)
        return len(missing)