"""Router داده‌های LMS: درس‌ها، محتوا، رویدادها، پست‌ها، تکالیف، اعضا، تغییرات و داشبورد."""

from fastapi import APIRouter, HTTPException, Request
from fastapi import UploadFile, File, Form
from pydantic import BaseModel, Field
from datetime import datetime
import logging

from src.storage.repositories import (
    AssignmentRepository,
    ChangeRepository,
    ContentRepository,
    CourseRepository,
    EventRepository,
    MemberRepository,
    PostRepository,
    QueraCourseRepository,
)
from loguru import logger
from src.storage.repositories.course_schedule_repo import CourseScheduleRepository
from src.models.locations import get_location

from src.web.schemas import (
    AssignmentOut,
    ChangeOut,
    ContentOut,
    CourseOut,
    EventOut,
    SessionOut,
    MemberOut,
    PostOut,
)
from src.web.static_export import build_dashboard

router = APIRouter()


def _require_user(request: Request) -> dict:
    from src.web.deps import get_current_user

    return get_current_user(request)

class ManualAssignmentBody(BaseModel):
    title: str = Field(..., min_length=1, max_length=240)
    description: str = Field(default="", max_length=5000)
    course_id: str = Field(..., min_length=1, max_length=128)
    date: str | None = None  # YYYY-MM-DD
    time: str | None = None  # HH:MM


def _repos(request: Request, user_id: str):
    db = request.app.state.db
    return {
        "courses": CourseRepository(db, user_id),
        "contents": ContentRepository(db, user_id),
        "events": EventRepository(db, user_id),
        "posts": PostRepository(db, user_id),
        "assignments": AssignmentRepository(db, user_id),
        "members": MemberRepository(db, user_id),
        "changes": ChangeRepository(db, user_id),
    }


# === Dashboard ===


@router.get("/dashboard")
async def dashboard(request: Request) -> dict:
    user = _require_user(request)
    return build_dashboard(request.app.state.db, user["id"])


# === Courses ===


@router.get("/courses")
async def list_courses(request: Request, active_only: bool = False) -> list[dict]:
    """لیست تمام دروس LMS و کوئرا برای نمایش در فرانت‌اند."""
    db = request.app.state.db

    # ۱. دریافت دروس LMS
    user = _require_user(request)
    course_repo = CourseRepository(db, user["id"])
    lms_courses = course_repo.get_active() if active_only else course_repo.get_all()

    result = []
    for c in lms_courses:
        result.append({
            "id": c.id,
            "name": c.name,
            "url": c.url,
            "group_id": c.group_id,
            "domain": c.domain,
            "teacher": c.teacher or "",
            "code": c.code or "",
            "term": c.term or "",
            "status": c.status.value if hasattr(c.status, "value") else str(c.status),
            "is_new": getattr(c, "is_new", False),
            "source": "lms", # 👈 منبع درس
        })

    # ۲. دریافت کلاس‌های کوئرا
    try:
        quera_repo = QueraCourseRepository(db, user["id"])
        quera_courses = quera_repo.get_all()
        for q in quera_courses:
            if active_only and not q.is_active:
                continue

            # 👇 اگر url خالی بود، یک آدرس پیش‌فرض بساز
            quera_url = q.url if q.url else f"https://quera.org/course/{q.id}"

            result.append({
                "id": q.synthetic_id,
                "name": q.name,
                "url": quera_url,  # 👈 استفاده از آدرس اصلاح‌شده
                "group_id": q.id,
                "domain": "quera",
                "teacher": q.teacher or "کوئرا",
                "code": "",
                "term": "",
                "status": "active" if q.is_active else "finished",
                "is_new": False,
                "source": "quera",
            })
    except Exception as e:
        logger.warning(f"خطا در دریافت دروس کوئرا: {e}")

    return result

@router.get("/courses/overview")
async def courses_overview(request: Request, active_only: bool = False) -> dict:
    """لیست درس‌ها + شمارنده‌ها، با یک‌بار خواندن هر ریپو (بدون N+1)."""
    user = _require_user(request)
    db = request.app.state.db
    uid = user["id"]

    course_repo = CourseRepository(db, uid)
    courses = course_repo.get_active() if active_only else course_repo.get_all()
    assigns = AssignmentRepository(db, uid).get_all()
    contents = ContentRepository(db, uid).get_all()
    posts = PostRepository(db, uid).get_all()
    events = EventRepository(db, uid).get_all()

    stats: dict[str, dict] = {}

    def bucket(cid):
        return stats.setdefault(cid or "", {
            "open": 0, "overdue": 0, "contents": 0, "posts": 0, "events": 0, "last": None,
        })

    for a in assigns:
        b = bucket(a.course_id)
        if not getattr(a, "is_done", False):
            b["open"] += 1
            if getattr(a, "is_expired", False):
                b["overdue"] += 1
    for c in contents:
        bucket(c.course_id)["contents"] += 1
    for p in posts:
        if getattr(p, "is_new", False):
            bucket(p.course_id)["posts"] += 1
    for e in events:
        bucket(e.course_id)["events"] += 1

    for coll in (assigns, contents, posts, events):
        for it in coll:
            ts = getattr(it, "last_seen_at", None) or getattr(it, "first_seen_at", None)
            if not ts:
                continue
            iso = ts.isoformat() if hasattr(ts, "isoformat") else str(ts)
            b = bucket(getattr(it, "course_id", None))
            if not b["last"] or iso > b["last"]:
                b["last"] = iso

    empty = {"open": 0, "overdue": 0, "contents": 0, "posts": 0, "events": 0, "last": None}
    result = []
    for c in courses:
        b = stats.get(c.id, empty)
        result.append({
            "id": c.id, "name": c.name, "url": c.url, "group_id": c.group_id,
            "domain": c.domain, "teacher": c.teacher or "", "code": c.code or "",
            "term": c.term or "",
            "status": c.status.value if hasattr(c.status, "value") else str(c.status),
            "is_new": getattr(c, "is_new", False), "source": "lms",
            "stats": {k: v for k, v in b.items() if k != "last"},
            "last_activity": b["last"],
        })

    try:
        qstats: dict[str, dict] = {}
        from src.storage.repositories import QueraAssignmentRepository
        for qa in QueraAssignmentRepository(db, uid).get_all():
            b = qstats.setdefault(qa.course_name, {"open": 0, "overdue": 0})
            if not qa.is_done:
                b["open"] += 1
                if qa.is_expired:
                    b["overdue"] += 1
        for q in QueraCourseRepository(db, uid).get_all():
            if active_only and not q.is_active:
                continue
            b = qstats.get(q.name, {"open": 0, "overdue": 0})
            result.append({
                "id": q.synthetic_id, "name": q.name,
                "url": q.url or f"https://quera.org/course/{q.id}",
                "group_id": q.id, "domain": "quera", "teacher": q.teacher or "کوئرا",
                "code": "", "term": "",
                "status": "active" if q.is_active else "finished",
                "is_new": False, "source": "quera",
                "stats": {**empty, **b}, "last_activity": None,
            })
    except Exception as e:
        logger.warning(f"خطا در overview کوئرا: {e}")

    return {"ok": True, "courses": result}

@router.get("/courses/{course_id}", response_model=CourseOut)
async def get_course(request: Request, course_id: str) -> CourseOut:
    user = _require_user(request)
    repo = CourseRepository(request.app.state.db, user["id"])
    course = repo.get_by_id(course_id)
    if not course:
        raise HTTPException(404, "درس یافت نشد")
    return CourseOut.from_model(course)


@router.get("/courses/{course_id}/detail")
async def course_detail(request: Request, course_id: str) -> dict:
    user = _require_user(request)
    r = _repos(request, user["id"])
    course = r["courses"].get_by_id(course_id)
    if not course:
        raise HTTPException(404, "درس یافت نشد")

    locations_data = []
    schedule_repo = CourseScheduleRepository(request.app.state.db, user["id"])
    schedule = schedule_repo.get_by_id(course_id) or schedule_repo.get_by_id(course.group_id)

    if schedule and schedule.sessions:
        for session in schedule.sessions:
            loc_info = get_location(session.location)
            if loc_info:
                locations_data.append(
                    SessionOut(
                        weekday=session.weekday,
                        start_time=session.start_time,
                        end_time=session.end_time,
                        location_text=session.location,
                        faculty=loc_info.name,
                        building=loc_info.building,
                        lat=loc_info.lat,
                        lng=loc_info.lng,
                    )
                )
            elif session.location:
                locations_data.append(
                    SessionOut(
                        weekday=session.weekday,
                        start_time=session.start_time,
                        end_time=session.end_time,
                        location_text=session.location,
                        faculty="مکان ثبت شده در LMS",
                        building=session.location,
                        lat=32.6072163,  # مرکز دانشگاه اصفهان
                        lng=51.6583164,
                    )
                )

    return {
        "course": CourseOut.from_model(course),
        "contents": [ContentOut.from_model(c) for c in r["contents"].get_by_course(course_id)],
        "events": [EventOut.from_model(e) for e in r["events"].get_by_course(course_id)],
        "posts": [PostOut.from_model(p) for p in r["posts"].get_by_course(course_id)],
        "assignments": [
            AssignmentOut.from_model(a) for a in r["assignments"].get_by_course(course_id)
        ],
        "members": [MemberOut.from_model(m) for m in r["members"].get_by_course(course_id)],
        "changes": [ChangeOut.from_model(c) for c in r["changes"].get_by_course(course_id)],
        "locations": locations_data,
    }

# === Contents ===


@router.get("/contents", response_model=list[dict])
async def list_contents(request: Request, new_only: bool = False) -> list[dict]:
    db = request.app.state.db
    user = _require_user(request)
    repo = ContentRepository(db, user["id"])
    items = repo.get_new() if new_only else repo.get_all()

    # دریافت لیست دروس برای تطبیق نام و استاد
    course_repo = CourseRepository(db, user["id"])
    courses = course_repo.get_all()
    course_map = {c.id: c for c in courses}

    result = []
    for c in items:
        course = course_map.get(c.course_id)
        result.append({
            "id": c.id,
            "course_id": c.course_id,
            "course_name": course.name if course else "درس نامشخص",
            "teacher": course.teacher.replace("استاد ", "").strip() if course and course.teacher else "سیستم",
            "title": c.title,
            "url": c.url,
            "content_type": c.content_type,
            "filename": c.filename,
            "first_seen_at": c.first_seen_at.isoformat() if getattr(c, "first_seen_at", None) else None,
            "last_seen_at": c.last_seen_at.isoformat() if getattr(c, "last_seen_at", None) else None,
            "is_new": bool(getattr(c, "is_new", False)),
        })
    return result

# === Manual assignments ===


@router.post("/assignments/manual")
async def add_manual_assignment(request: Request, body: ManualAssignmentBody) -> dict:
    """ثبت تکلیف دستی فقط در فضای کاربر احراز هویت‌شده."""
    user = _require_user(request)
    db = request.app.state.db

    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="عنوان تمرین الزامی است")

    course_id = body.course_id.strip()
    course = CourseRepository(db, user["id"]).get_by_id(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="درس انتخاب‌شده پیدا نشد")

    deadline = None
    if body.date or body.time:
        if not body.date or not body.time:
            raise HTTPException(status_code=400, detail="برای ثبت ددلاین، تاریخ و ساعت را با هم وارد کنید")
        try:
            deadline = datetime.strptime(f"{body.date} {body.time}", "%Y-%m-%d %H:%M")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="تاریخ یا ساعت معتبر نیست") from exc

    from uuid import uuid4
    from src.models.assignment import Assignment

    now = datetime.now()
    assignment_id = f"manual_{int(now.timestamp())}_{uuid4().hex[:8]}"
    AssignmentRepository(db, user["id"]).save(Assignment(
        id=assignment_id,
        course_id=course_id,
        title=title,
        description=body.description.strip(),
        start_at=now,
        deadline=deadline,
        is_new=True,
        is_manual=True,
        is_done=False,
        first_seen_at=now,
        last_seen_at=now,
    ))
    return {"ok": True, "id": assignment_id, "course_name": course.name}


# === Events ===

@router.get("/events")
async def list_events(request: Request, upcoming: bool = False) -> list[dict]:
    db = request.app.state.db
    user = _require_user(request)
    repo = EventRepository(db, user["id"])
    items = repo.get_upcoming(limit=100) if upcoming else repo.get_all()

    # دریافت لیست دروس برای پیدا کردن نام
    course_repo = CourseRepository(db, user["id"])
    courses = course_repo.get_all()
    course_map = {c.id: c.name for c in courses}

    result = []
    for e in items:
        evt_type = e.event_type.value if hasattr(e.event_type, "value") else str(e.event_type)

        # 👇 پیدا کردن نام درس
        course_name = "عمومی"
        if e.course_id and e.course_id in course_map:
            course_name = course_map[e.course_id]

        result.append({
            "id": e.id,
            "title": e.title,
            "event_type": evt_type,
            "url": e.url,
            "start_at": e.start_at.isoformat() if e.start_at else None,
            "end_at": e.end_at.isoformat() if e.end_at else None,
            "description": e.description,
            "course_id": e.course_id,
            "course_name": course_name,
            "is_new": getattr(e, "is_new", False),
            "is_manual": str(e.id).startswith("manual_"),
        })
    return result


from datetime import datetime


class ManualEventSchema(BaseModel):
    title: str
    description: str = ""
    date: str  # فرمت YYYY-MM-DD
    time: str  # فرمت HH:MM
    event_type: str = "assignment"  # یا "exam"
    course_id: str | None = None

def _resolve_event_type(name: str):
    """نگاشت نام ورودی به عضو واقعی EventType — بدون AttributeError.

    اگر بعداً ASSIGNMENT به enum اضافه شود، خودکار همان استفاده می‌شود.
    """
    from src.models.event import EventType

    wanted = (name or "").strip().lower()
    aliases = {
        "assignment": ["ASSIGNMENT", "TASK", "HOMEWORK", "DEADLINE"],
        "exam": ["EXAM", "QUIZ", "TEST"],
        "deadline": ["DEADLINE", "ASSIGNMENT"],
        "live_session": ["LIVE_SESSION", "LIVE", "SESSION"],
        "announcement": ["ANNOUNCEMENT", "NEWS", "NOTICE"],
    }

    for key in aliases.get(wanted, []) + [wanted.upper()]:
        member = getattr(EventType, key, None)
        if member is not None:
            return member

    try:
        for m in EventType:
            if str(getattr(m, "value", "")).lower() == wanted:
                return m
    except TypeError:
        pass

    fallback = getattr(EventType, "UNKNOWN", None)
    if fallback is not None:
        return fallback
    try:
        return list(EventType)[0]
    except Exception:
        raise HTTPException(500, "EventType خالی است")

@router.post("/events/manual")
async def add_manual_event(request: Request, body: ManualEventSchema):
    db = request.app.state.db
    user = _require_user(request)

    title = (body.title or "").strip()
    if not title:
        raise HTTPException(400, "عنوان الزامی است")
    try:
        start_at = datetime.strptime(f"{body.date} {body.time}:00", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        raise HTTPException(400, "فرمت تاریخ یا ساعت نامعتبر است")

    from uuid import uuid4
    stamp = f"{int(datetime.now().timestamp())}_{uuid4().hex[:6]}"
    kind = (body.event_type or "assignment").strip().lower()
    cid = (body.course_id or "").strip()

    # === تکلیف / کار → جدول assignments (در تقویم و صفحهٔ تکالیف و تب درس دیده می‌شود) ===
    if kind in ("assignment", "task", "homework"):
        from src.models.assignment import Assignment
        aid = f"manual_{stamp}"
        now = datetime.now()
        AssignmentRepository(db, user["id"]).save(Assignment(
            id=aid,
            course_id=cid or "manual",
            title=title,
            description=body.description or "",
            post_id=None,
            start_at=None,
            deadline=start_at,
            start_at_jalali=None,
            deadline_jalali=None,
            submit_url=None,
            view_url=None,
            response_count=0,
            is_new=True,
            is_manual=True,
            is_done=False,
            first_seen_at=now,
            last_seen_at=now,
        ))
        return {"ok": True, "id": aid, "kind": "assignment"}

    # === آزمون / جلسه / اطلاعیه → جدول events ===
    from src.models.event import Event
    evt_type = _resolve_event_type(kind)
    eid = f"manual_{stamp}"
    EventRepository(db, user["id"]).save(Event(
        id=eid,
        title=title,
        description=body.description or "",
        event_type=evt_type,
        start_at=start_at,
        end_at=None,
        url=None,
        course_id=cid or None,
        is_new=True,
    ))
    return {"ok": True, "id": eid, "kind": "event"}

class ManualEventUpdateSchema(BaseModel):
    title: str | None = None
    description: str | None = None
    date: str | None = None
    time: str | None = None
    event_type: str | None = None
    course_id: str | None = None
    clear_course: bool = False


def _manual_event_or_404(repo: EventRepository, event_id: str):
    if not str(event_id).startswith("manual_"):
        raise HTTPException(400, "فقط رویدادهای دستی قابل ویرایش یا حذف هستند")

    event = repo.get_by_id(event_id)
    if not event:
        raise HTTPException(404, "رویداد یافت نشد")

    return event


@router.patch("/events/{event_id}")
async def update_manual_event(
    request: Request,
    event_id: str,
    body: ManualEventUpdateSchema,
):
    user = _require_user(request)
    repo = EventRepository(request.app.state.db, user["id"])
    event = _manual_event_or_404(repo, event_id)

    if body.title is not None:
        title = body.title.strip()
        if not title:
            raise HTTPException(400, "عنوان نمی‌تواند خالی باشد")
        event.title = title

    if body.description is not None:
        event.description = body.description

    if body.event_type is not None:
        if body.event_type not in ("assignment", "exam"):
            raise HTTPException(400, "نوع رویداد فقط assignment یا exam است")
        event.event_type = _resolve_event_type(body.event_type)

    if body.clear_course:
        event.course_id = None
    elif body.course_id is not None:
        event.course_id = body.course_id or None

    if body.date or body.time:
        cur = event.start_at or datetime.now()
        date_s = body.date or cur.strftime("%Y-%m-%d")
        time_s = body.time or cur.strftime("%H:%M")

        try:
            event.start_at = datetime.strptime(
                f"{date_s} {time_s}:00",
                "%Y-%m-%d %H:%M:%S",
            )
        except ValueError:
            raise HTTPException(400, "فرمت تاریخ یا ساعت نامعتبر است")

    event.last_seen_at = datetime.now()

    repo.update_manual(event)
    return {"ok": True, "id": event_id}


@router.delete("/events/{event_id}")
async def delete_manual_event(request: Request, event_id: str):
    user = _require_user(request)
    repo = EventRepository(request.app.state.db, user["id"])

    _manual_event_or_404(repo, event_id)

    if not repo.delete(event_id):
        raise HTTPException(404, "رویداد یافت نشد")

    return {"ok": True, "id": event_id}

# === Posts ===


@router.get("/posts", response_model=list[PostOut])
async def list_posts(request: Request, new_only: bool = False) -> list[PostOut]:
    user = _require_user(request)
    repo = PostRepository(request.app.state.db, user["id"])
    items = repo.get_new() if new_only else repo.get_all()
    return [PostOut.from_model(p) for p in items]


@router.post("/posts/read")
async def mark_posts_read(request: Request) -> dict:
    """علامت‌گذاری همه پست‌ها به‌عنوان خوانده‌شده (is_new = 0)."""
    user = _require_user(request)
    repo = PostRepository(request.app.state.db, user["id"])
    repo.mark_all_seen()
    return {"ok": True}

class PostsReadBulkBody(BaseModel):
    ids: list[str] = []
    read: bool = True


@router.post("/posts/read-bulk")
async def mark_posts_read_bulk(request: Request, body: PostsReadBulkBody) -> dict:
    """خوانده/نخوانده کردن انتخابی پیام‌ها (برای undo و خواندن تکی/گروهی)."""
    user = _require_user(request)
    repo = PostRepository(request.app.state.db, user["id"])
    updated = []
    for pid in (body.ids or [])[:300]:
        pid = str(pid)
        row = repo.db.fetch_one(
            "SELECT id FROM posts WHERE user_id = ? AND id = ?",
            (user["id"], pid),
        )
        if not row:
            continue
        repo.db.execute(
            "UPDATE posts SET is_new = ? WHERE user_id = ? AND id = ?",
            (0 if body.read else 1, user["id"], pid),
        )
        updated.append(pid)
    repo.db.connection.commit()
    return {"ok": True, "updated": updated}

# === Assignments ===


@router.get("/assignments")
async def list_assignments(request: Request, new_only: bool = False) -> list[dict]:
    db = request.app.state.db
    user = _require_user(request)
    repo = AssignmentRepository(db, user["id"])
    items = repo.get_new() if new_only else repo.get_all()

    course_repo = CourseRepository(db, user["id"])
    courses = course_repo.get_all()
    course_map = {c.id: c.name for c in courses}

    result = []
    for a in items:
        course_name = course_map.get(a.course_id, "درس نامشخص") if a.course_id else "درس نامشخص"

        result.append({
            "id": a.id,
            "course_id": a.course_id,
            "course_name": course_name,
            "title": a.title,
            "description": a.description,
            "start_at": a.start_at.isoformat() if a.start_at else None,
            "deadline": a.deadline.isoformat() if a.deadline else None,
            "deadline_jalali": a.deadline_jalali,
            "submit_url": a.submit_url,
            "view_url": a.view_url,
            "response_count": a.response_count,
            "is_new": getattr(a, "is_new", False),
            "is_manual": getattr(a, "is_manual", False),
            "is_done": getattr(a, "is_done", False),
            "is_expired": getattr(a, "is_expired", False),
            "source": "lms", # 👈 منبع
        })

    # 👇 اضافه کردن تکالیف کوئرا
    try:
        from src.storage.repositories import QueraAssignmentRepository
        quera_repo = QueraAssignmentRepository(db, user["id"])
        quera_assignments = quera_repo.get_all()

        for qa in quera_assignments:
            result.append({
                "id": f"quera_{qa.id}",
                "course_id": f"quera_{qa.course_name}",
                "course_name": f"کوئرا - {qa.course_name}",
                "title": qa.name,
                "description": "",
                "start_at": None,
                "deadline": qa.finish_time.isoformat() if qa.finish_time else None,
                "deadline_jalali": None,
                "submit_url": None,
                "view_url": None,
                "response_count": qa.submitted_count,
                "is_new": False,
                "is_manual": False,
                "is_done": qa.is_done,
                "is_expired": qa.is_expired,
                "source": "quera", # 👈 منبع
            })
    except Exception as e:
        logger.warning(f"خطا در دریافت تکالیف کوئرا: {e}")

    return result


@router.post("/assignments/{assignment_id}/done")
async def set_assignment_done(request: Request, assignment_id: str, done: bool = True) -> dict:
    user = _require_user(request)
    repo = AssignmentRepository(request.app.state.db, user["id"])
    if not repo.exists(assignment_id):
        raise HTTPException(404, "تکلیف یافت نشد")
    repo.set_done(assignment_id, done)
    return {"ok": True}

class ManualAssignmentSchema(BaseModel):
    title: str
    course_id: str
    description: str = ""
    date: str          # YYYY-MM-DD
    time: str = "23:59"


class AssignmentUpdateSchema(BaseModel):
    title: str | None = None
    description: str | None = None
    date: str | None = None
    time: str | None = None
    course_id: str | None = None


class BulkDoneBody(BaseModel):
    ids: list[str] = []
    done: bool = True


def _manual_assignment_or_400(repo: AssignmentRepository, aid: str):
    a = repo.get_by_id(aid)
    if not a:
        raise HTTPException(404, "تکلیف یافت نشد")
    if not getattr(a, "is_manual", False):
        raise HTTPException(400, "فقط تکالیف دستی قابل ویرایش یا حذف هستند")
    return a


@router.post("/assignments/manual")
async def add_manual_assignment(request: Request, body: ManualAssignmentSchema):
    user = _require_user(request)
    repo = AssignmentRepository(request.app.state.db, user["id"])

    title = (body.title or "").strip()
    if not title:
        raise HTTPException(400, "عنوان الزامی است")
    if not (body.course_id or "").strip():
        raise HTTPException(400, "انتخاب درس الزامی است")
    try:
        deadline = datetime.strptime(f"{body.date} {body.time}:00", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        raise HTTPException(400, "فرمت تاریخ یا ساعت نامعتبر است")

    from uuid import uuid4
    from src.models.assignment import Assignment

    now = datetime.now()
    aid = f"manual_{int(now.timestamp())}_{uuid4().hex[:6]}"
    repo.save(Assignment(
        id=aid,
        course_id=body.course_id.strip(),
        title=title,
        description=body.description or "",
        post_id=None,
        start_at=None,
        deadline=deadline,
        start_at_jalali=None,
        deadline_jalali=None,
        submit_url=None,
        view_url=None,
        response_count=0,
        is_new=True,
        is_manual=True,
        is_done=False,
        first_seen_at=now,
        last_seen_at=now,
    ))
    return {"ok": True, "id": aid}


@router.patch("/assignments/{assignment_id}")
async def update_manual_assignment(request: Request, assignment_id: str, body: AssignmentUpdateSchema):
    user = _require_user(request)
    repo = AssignmentRepository(request.app.state.db, user["id"])
    a = _manual_assignment_or_400(repo, assignment_id)

    if body.title is not None:
        t = body.title.strip()
        if not t:
            raise HTTPException(400, "عنوان نمی‌تواند خالی باشد")
        a.title = t
    if body.description is not None:
        a.description = body.description
    if body.course_id is not None and body.course_id.strip():
        a.course_id = body.course_id.strip()
    if body.date or body.time:
        cur = a.deadline or datetime.now()
        date_s = body.date or cur.strftime("%Y-%m-%d")
        time_s = body.time or cur.strftime("%H:%M")
        try:
            a.deadline = datetime.strptime(f"{date_s} {time_s}:00", "%Y-%m-%d %H:%M:%S")
        except ValueError:
            raise HTTPException(400, "فرمت تاریخ یا ساعت نامعتبر است")
        a.deadline_jalali = None  # فرانت از ISO محاسبه می‌کند

    a.last_seen_at = datetime.now()
    repo.save(a)
    return {"ok": True, "id": assignment_id}


@router.delete("/assignments/{assignment_id}")
async def delete_manual_assignment(request: Request, assignment_id: str):
    user = _require_user(request)
    repo = AssignmentRepository(request.app.state.db, user["id"])
    _manual_assignment_or_400(repo, assignment_id)
    repo.delete(assignment_id)
    return {"ok": True, "id": assignment_id}


@router.post("/assignments/bulk-done")
async def bulk_assignments_done(request: Request, body: BulkDoneBody):
    user = _require_user(request)
    repo = AssignmentRepository(request.app.state.db, user["id"])
    updated, skipped = [], []
    for aid in (body.ids or [])[:200]:
        if str(aid).startswith("quera_") or not repo.get_by_id(aid):
            skipped.append(aid)
            continue
        repo.set_done(aid, body.done)
        updated.append(aid)
    return {"ok": True, "updated": updated, "skipped": skipped}

@router.post("/assignments/{assignment_id}/submit")
async def submit_assignment(
    request: Request,
    assignment_id: str,
    file: UploadFile = File(...),
    description: str = Form("")
):
    """ارسال فایل تکلیف به LMS با استفاده از نشست فعال."""
    user = _require_user(request)

    session = request.app.state.session
    session.set_active_user(user["id"])
    try:
        assistant = session.get_assistant(user["id"])
    except PermissionError as e:
        raise HTTPException(401, f"ابتدا لاگین کنید: {e}")

    if not assistant or not assistant.is_authenticated:
        raise HTTPException(401, "ابتدا لاگین کنید")

    try:
        # ۱. پیدا کردن URL ارسال تکلیف از دیتابیس
        db = request.app.state.db
        assignment_repo = AssignmentRepository(db, user["id"])
        assignment = assignment_repo.get_by_id(assignment_id)

        if not assignment or not assignment.submit_url:
            raise HTTPException(404, "آدرس ارسال تکلیف یافت نشد")

        # ۲. خواندن محتوای فایل
        file_content = await file.read()

        # ۳. ارسال فایل با httpx
        # ⚠️ ساختار دقیق این درخواست بستگی به فرم LMS دارد
        files = {'file': (file.filename, file_content, file.content_type)}
        data = {'description': description}

        response = assistant.client.post(
            assignment.submit_url,
            files=files,
            data=data
        )

        if response.status_code in (200, 302):
            return {"ok": True, "message": "تکلیف با موفقیت ارسال شد."}
        else:
            return {"ok": False, "error": f"خطا در ارسال: {response.status_code}"}

    except Exception as e:
        logger.error(f"خطا در ارسال تکلیف: {e}")
        raise HTTPException(500, str(e))


# === Changes ===


@router.get("/changes")
async def list_changes(request: Request, limit: int = 100) -> list[dict]:
    db = request.app.state.db
    user = _require_user(request)
    repo = ChangeRepository(db, user["id"])
    changes = repo.get_all(limit=limit)

    course_repo = CourseRepository(db, user["id"])
    courses = course_repo.get_all()
    course_map = {c.id: c for c in courses}

    result = []
    for ch in changes:
        course = course_map.get(ch.course_id)
        course_name = course.name if course else "عمومی"
        teacher_name = course.teacher.replace("استاد ", "").strip() if course and course.teacher else "سیستم"

        entity_type = ch.entity_type.value if hasattr(ch.entity_type, "value") else str(ch.entity_type)

        # 👇 استخراج عنوان از دیتای تغییر (که در زمان سینک ذخیره شده)
        data = ch.data or {}
        title = (
                data.get("title") or
                data.get("name") or
                data.get("text") or
                data.get("filename") or
                ""
        )

        # اگر عنوان خالی بود، یک عنوان پیش‌فرض بر اساس نوع موجودیت بساز
        if not title:
            title = f"{entity_type} جدید"
            if entity_type == "content":
                title = "فایل/محتوا جدید"
            elif entity_type == "event":
                title = "رویداد جدید"
            elif entity_type == "assignment":
                title = "تکلیف جدید"
            elif entity_type == "post":
                title = "پیام جدید"

        # اگر نام استاد در دیتا بود، آن را اولویت بده
        if data.get("author"):
            teacher_name = data.get("author")
        elif data.get("teacher"):
            teacher_name = data.get("teacher")

        result.append({
            "id": str(getattr(ch, "id", hash(ch.detected_at))),
            "type": ch.type.value if hasattr(ch.type, "value") else str(ch.type),
            "entity_type": entity_type,
            "course_id": ch.course_id,
            "course_name": course_name,
            "teacher_name": teacher_name,
            "title": str(title),
            "detected_at": ch.detected_at.isoformat() if ch.detected_at else None,
        })
    return result


@router.get("/map/locations")
async def get_all_locations(request: Request) -> list[dict]:
    """استخراج تمام مکان‌های منحصر به فرد از کلاس‌های فعال برای نمایش روی نقشه."""
    db = request.app.state.db
    user = _require_user(request)
    course_repo = CourseRepository(db, user["id"])
    schedule_repo = CourseScheduleRepository(db, user["id"])

    courses = course_repo.get_active()  # فقط دروس فعال
    unique_locations = {}

    for c in courses:
        schedule = schedule_repo.get_by_id(c.group_id)
        if schedule and schedule.sessions:
            for session in schedule.sessions:
                if session.location:
                    loc_info = get_location(session.location)
                    if loc_info:
                        # اگر قبلاً اضافه نشده، اضافه کن
                        if loc_info.name not in unique_locations:
                            unique_locations[loc_info.name] = {
                                "name": loc_info.name,
                                "building": loc_info.building,
                                "lat": loc_info.lat,
                                "lng": loc_info.lng,
                                "courses": [c.name]  # لیست دروسی که در این مکان برگزار می‌شوند
                            }
                        else:
                            # اگر قبلاً بود، نام درس را به لیست اضافه کن (بدون تکرار)
                            if c.name not in unique_locations[loc_info.name]["courses"]:
                                unique_locations[loc_info.name]["courses"].append(c.name)

    return list(unique_locations.values())


@router.get("/calendar.ics")
async def export_calendar_ics(request: Request):
    """دانلود تقویم ICS شامل تکالیف (با مهلت) و رویدادها."""
    from fastapi.responses import Response
    from src.web.ics_export import build_ics

    user = _require_user(request)
    r = _repos(request, user["id"])
    assignments = [a for a in r["assignments"].get_all() if getattr(a, "deadline", None)]
    events = r["events"].get_all()
    name = f"LMS - {user.get('full_name') or user.get('lms_username') or 'me'}"
    body = build_ics(assignments=assignments, events=events, calendar_name=name)
    return Response(
        content=body,
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="uimate.ics"',
            "Cache-Control": "no-store",
        },
    )

# =========================================================================
# ترجیحات per-user تنظیمات (بدون migration — از SettingRepository استفاده می‌کند)
# =========================================================================
from src.storage.repositories.setting_repo import SettingRepository

STG_DEFAULTS = {
    "auto_sync": "1",
    "auto_sync_hours": "6",
    "default_page": "dashboard",
    "deadline_warn_hours": "48",
    "nav_badges": "1",
    "density": "cozy",
    "font_scale": "100",
    "reduce_motion": "0",
    "sync_order": "courses,contents,events,wall,members",
}
STG_PAGES = {
    "dashboard", "courses", "assignments", "calendar", "map",
    "library", "posts", "contents", "changes", "quera",
}
STG_PHASE_KEYS = ["courses", "contents", "events", "wall", "members"]


class PrefsBody(BaseModel):
    prefs: dict[str, str] = {}


def _stg_clean(key: str, raw) -> str | None:
    v = str(raw if raw is not None else "").strip()
    if key in ("auto_sync", "nav_badges", "reduce_motion"):
        return "1" if v in ("1", "true", "True", "on", "yes") else "0"
    if key == "auto_sync_hours":
        try:
            return str(max(1, min(48, int(float(v)))))
        except ValueError:
            return None
    if key == "deadline_warn_hours":
        try:
            return str(max(6, min(168, int(float(v)))))
        except ValueError:
            return None
    if key == "font_scale":
        try:
            return str(max(90, min(115, int(float(v)))))
        except ValueError:
            return None
    if key == "density":
        return v if v in ("cozy", "compact") else None
    if key == "default_page":
        return v if v in STG_PAGES else None
    if key == "sync_order":
        seen, out = set(), []
        for k in v.split(","):
            k = k.strip()
            if k in STG_PHASE_KEYS and k not in seen:
                seen.add(k)
                out.append(k)
        for k in STG_PHASE_KEYS:
            if k not in seen:
                out.append(k)
        return ",".join(out)
    return None


@router.get("/settings/prefs")
async def get_prefs(request: Request) -> dict:
    user = _require_user(request)
    repo = SettingRepository(request.app.state.db, user["id"])
    out = {}
    for k, d in STG_DEFAULTS.items():
        try:
            val = repo.get(k, d)
        except Exception:
            val = d
        cleaned = _stg_clean(k, val)
        out[k] = cleaned if cleaned is not None else d
    return {"ok": True, "prefs": out, "defaults": STG_DEFAULTS}


@router.post("/settings/prefs")
async def set_prefs(request: Request, body: PrefsBody) -> dict:
    user = _require_user(request)
    repo = SettingRepository(request.app.state.db, user["id"])
    saved = {}
    for k, raw in (body.prefs or {}).items():
        if k not in STG_DEFAULTS:
            continue
        cleaned = _stg_clean(k, raw)
        if cleaned is None:
            raise HTTPException(400, f"مقدار نامعتبر برای {k}")
        repo.set(k, cleaned)
        saved[k] = cleaned
    return {"ok": True, "prefs": saved}


@router.get("/account/sessions")
async def list_my_sessions(request: Request) -> dict:
    """لیست نشست‌های کاربر — best-effort؛ اگر schema در دسترس نبود supported=false."""
    user = _require_user(request)
    from src.storage.repositories.user_repo import UserRepository
    repo = UserRepository(request.app.state.db)

    rows = []
    fn = getattr(repo, "list_sessions", None) or getattr(repo, "get_sessions", None)
    if fn:
        try:
            rows = fn(user["id"]) or []
        except Exception:
            rows = []
    if not rows:
        try:
            rows = request.app.state.db.fetch_all(
                "SELECT * FROM sessions WHERE user_id = ? ORDER BY created_at DESC",
                (user["id"],),
            ) or []
        except Exception:
            return {"ok": True, "supported": False, "sessions": []}

    out = []
    for i, r in enumerate(rows):
        g = r.get if hasattr(r, "get") else (lambda k, d=None: d)
        out.append({
            "id": str(g("id", None) or g("session_id", None) or i),
            "user_agent": g("user_agent", "") or "",
            "created_at": g("created_at", None),
            "last_seen_at": g("last_seen_at", None) or g("updated_at", None),
            "expires_at": g("expires_at", None),
        })
    return {"ok": True, "supported": True, "sessions": out}

class ContentsReadBody(BaseModel):
    ids: list[str] = []
    read: bool = True


@router.post("/contents/read-bulk")
async def contents_read_bulk(request: Request, body: ContentsReadBody) -> dict:
    """دیده‌شدن انتخابی محتواها (برای undo و خواندن گروهی)."""
    user = _require_user(request)
    repo = ContentRepository(request.app.state.db, user["id"])
    updated = []
    for cid in (body.ids or [])[:300]:
        cid = str(cid)
        row = repo.db.fetch_one(
            "SELECT id FROM contents WHERE user_id = ? AND id = ?", (user["id"], cid)
        )
        if not row:
            continue
        repo.db.execute(
            "UPDATE contents SET is_new = ? WHERE user_id = ? AND id = ?",
            (0 if body.read else 1, user["id"], cid),
        )
        updated.append(cid)
    repo.db.connection.commit()
    return {"ok": True, "updated": updated}

from src.web.routers.places import router as _places_router  # noqa: E402
router.include_router(_places_router)

def _sg(o, k, d=None):
    """خواندن فیلد از dict یا object."""
    if isinstance(o, dict):
        return o.get(k, d)
    return getattr(o, k, d)


@router.get("/map/my-classes")
async def map_my_classes(request: Request) -> dict:
    """ساختمان‌هایی که کاربر در آن‌ها کلاس دارد + برنامهٔ هفتگی هر جلسه."""
    user = _require_user(request)
    db = request.app.state.db
    uid = user["id"]

    try:
        courses = CourseRepository(db, uid).get_all()
    except Exception:
        return {"ok": True, "supported": False, "buildings": []}

    sched = CourseScheduleRepository(db, uid)
    groups: dict[str, dict] = {}

    for c in courses:
        sch = None
        for key in (getattr(c, "group_id", None), getattr(c, "id", None)):
            if not key:
                continue
            try:
                sch = sched.get_by_id(key)
            except Exception:
                sch = None
            if sch:
                break
        if not sch:
            continue

        sessions = (
            _sg(sch, "sessions", None)
            or _sg(sch, "locations", None)
            or _sg(sch, "items", None)
            or []
        )
        if isinstance(sessions, dict):
            sessions = list(sessions.values())

        for s in sessions:
            try:
                lat = float(_sg(s, "lat", 0) or 0)
                lng = float(_sg(s, "lng", 0) or 0)
            except (TypeError, ValueError):
                continue
            if not lat or not lng:
                continue

            name = (
                _sg(s, "building", "")
                or _sg(s, "faculty", "")
                or _sg(s, "location_text", "")
                or "ساختمان"
            ).strip()
            key = f"{round(lat, 4)}:{round(lng, 4)}"
            g = groups.setdefault(key, {
                "key": key, "name": name,
                "lat": round(lat, 6), "lng": round(lng, 6),
                "building": _sg(s, "building", "") or "",
                "faculty": _sg(s, "faculty", "") or "",
                "courses": [], "sessions": [],
            })

            cid = getattr(c, "id", "")
            cname = getattr(c, "name", "")
            if not any(x["id"] == cid for x in g["courses"]):
                g["courses"].append({"id": cid, "name": cname})

            g["sessions"].append({
                "weekday": _sg(s, "weekday", "") or "",
                "start": _sg(s, "start_time", "") or _sg(s, "start", "") or "",
                "end": _sg(s, "end_time", "") or _sg(s, "end", "") or "",
                "course_id": cid,
                "course_name": cname,
                "room": _sg(s, "location_text", "") or "",
            })

    for g in groups.values():
        g["sessions"].sort(key=lambda x: (str(x["weekday"]), str(x["start"])))

    return {"ok": True, "supported": True, "buildings": list(groups.values())}