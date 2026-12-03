"""Router داده‌های Quera."""
from fastapi import APIRouter, Request, HTTPException
from fastapi.concurrency import run_in_threadpool
from src.storage.repositories import QueraAssignmentRepository, QueraCourseRepository
from src.storage.repositories.user_repo import UserRepository
from src.web.security import SESSION_COOKIE_NAME
from src.web.schemas import QueraAssignmentOut, QueraCourseOut
from src.core.quera_auth import QueraAuth, parse_quera_cookies
from src.core.quera_client import QueraHttpClient

router = APIRouter()


def _require_user(request: Request) -> dict:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(401, "ابتدا وارد شوید")
    user = UserRepository(request.app.state.db).get_user_by_token(token)
    if not user:
        raise HTTPException(401, "نشست منقضی شده است")
    return user


@router.get("/assignments", response_model=list[QueraAssignmentOut])
async def list_assignments(request: Request) -> list[QueraAssignmentOut]:
    repo = QueraAssignmentRepository(request.app.state.db, _require_user(request)["id"])
    return [QueraAssignmentOut.from_model(a) for a in repo.get_all()]


@router.get("/courses", response_model=list[QueraCourseOut])
async def list_courses(request: Request) -> list[QueraCourseOut]:
    repo = QueraCourseRepository(request.app.state.db, _require_user(request)["id"])
    return [QueraCourseOut.from_model(c) for c in repo.get_all()]


@router.post("/assignments/{assignment_id}/done")
async def set_done(request: Request, assignment_id: str, done: bool = True) -> dict:
    repo = QueraAssignmentRepository(request.app.state.db, _require_user(request)["id"])
    if not repo.exists(assignment_id):
        return {"ok": False, "error": "یافت نشد"}
    repo.set_done(assignment_id, done)
    return {"ok": True}


_QUERA_SYNCING: set[str] = set()


@router.post("/sync")
async def sync_quera(request: Request) -> dict:
    """اجرای sync Quera برای کاربر فعلی."""
    user = _require_user(request)
    session = request.app.state.session
    session.set_active_user(user["id"])

    if user["id"] in _QUERA_SYNCING:
        return {"ok": False, "error": "همگام‌سازی کوئرا از قبل در حال انجام است"}

    _QUERA_SYNCING.add(user["id"])
    try:
        result = await run_in_threadpool(session.run_quera_sync, user["id"])
    finally:
        _QUERA_SYNCING.discard(user["id"])

    return {"ok": result.get("error") is None, **result}

from pydantic import BaseModel, Field


class QueraCookieBody(BaseModel):
    cookie: str = Field("", max_length=1200)
    session_id: str = Field("", max_length=600)
    user_id: str = Field("", max_length=600)


def _stored_cookie_string(cookies: dict[str, str]) -> str:
    parts = [f"session_id={cookies['session_id']}"]
    if cookies.get("user_id"):
        parts.append(f"USER_ID={cookies['user_id']}")
    return "; ".join(parts)


@router.post("/cookie")
async def quera_set_cookie(request: Request, body: QueraCookieBody) -> dict:
    user = _require_user(request)
    cookies = parse_quera_cookies(body.cookie)
    if not cookies.get("session_id"):
        cookies = {}
        if body.session_id.strip():
            cookies["session_id"] = body.session_id.strip()
        if body.user_id.strip():
            cookies["user_id"] = body.user_id.strip()
    if not cookies.get("session_id"):
        return {"ok": False, "error": "کوکی نامعتبر است: session_id پیدا نشد"}

    client = QueraHttpClient()
    try:
        if not QueraAuth(client).verify_cookies(cookies):
            return {"ok": False, "error": "کوکی نامعتبر یا منقضی است. دوباره از مرورگر کپی کن."}
    finally:
        client.close()

    repo = UserRepository(request.app.state.db)
    secrets_now = repo.load_secrets(user["id"])
    kwargs = {"quera_password": _stored_cookie_string(cookies)}
    if (secrets_now.get("quera_username") or "").strip():
        kwargs["quera_username"] = secrets_now["quera_username"].strip()
    repo.save_secrets(user["id"], **kwargs)
    return {"ok": True}


@router.delete("/cookie")
async def quera_del_cookie(request: Request) -> dict:
    user = _require_user(request)
    UserRepository(request.app.state.db).save_secrets(user["id"], quera_password=None)
    return {"ok": True}


@router.post("/verify")
async def quera_verify(request: Request) -> dict:
    user = _require_user(request)
    secrets_now = UserRepository(request.app.state.db).load_secrets(user["id"])
    cookies = parse_quera_cookies(secrets_now.get("quera_password") or "")
    if not cookies.get("session_id"):
        return {"ok": True, "configured": False, "alive": False, "error": "چیزی ذخیره نشده"}
    client = QueraHttpClient()
    try:
        alive = QueraAuth(client).verify_cookies(cookies)
    finally:
        client.close()
    return {
        "ok": True,
        "configured": True,
        "alive": alive,
        "error": None if alive else "نشست کوئرا منقضی شده — دوباره وصل شو",
    }

from pydantic import BaseModel, Field


class QueraCredsBody(BaseModel):
    username: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=1, max_length=500)


@router.get("/connection")
async def quera_connection(request: Request) -> dict:
    user = _require_user(request)
    s = UserRepository(request.app.state.db).load_secrets(user["id"])
    pwd = s.get("quera_password") or ""
    usr = (s.get("quera_username") or "").strip()
    return {"ok": True, "configured": bool(pwd), "username": usr}


@router.post("/credentials")
async def set_quera_credentials(request: Request, body: QueraCredsBody) -> dict:
    """ذخیرهٔ اعتبارنامهٔ کوئرا بدون دست‌زدن به نشست LMS."""
    user = _require_user(request)
    UserRepository(request.app.state.db).save_secrets(
        user["id"],
        quera_username=body.username.strip(),
        quera_password=body.password,
    )
    return {"ok": True}

# =========================================================================
# اتصال کوئرا: جفت‌سازی با مرورگر واقعی + کوکی دستی + بررسی سلامت
# =========================================================================
import secrets as _secrets
import threading
import time as _time

from pydantic import BaseModel, Field

from src.core.quera_client import QueraHttpClient

_PAIR: dict[str, dict] = {}
_PAIR_LOCK = threading.Lock()
_PAIR_TTL = 600


def _pair_gc() -> None:
    now = _time.time()
    with _PAIR_LOCK:
        for k in [k for k, v in _PAIR.items() if v["exp"] < now]:
            _PAIR.pop(k, None)


def _clean_cookie(raw: str) -> str:
    s = str(raw or "").strip()
    if "=" in s:
        head, tail = s.split("=", 1)
        if head.strip().lower() == "sessionid":
            s = tail.strip()
    return s.strip().strip(";").strip()


def _verify_cookie(cookie: str) -> bool:
    """اعتبارسنجی مستقل — به متدهای QueraAuth وابسته نیست."""
    if not cookie or len(cookie) < 16:
        return False
    client = QueraHttpClient()
    try:
        client._client.cookies.set("sessionid", cookie, domain="quera.org")
        r = client.get("/dashboard")
        return "/accounts/login" not in str(r.url)
    except Exception:
        return False
    finally:
        try:
            client.close()
        except Exception:
            pass


class PairBody(BaseModel):
    token: str = Field(..., min_length=6, max_length=120)
    cookie: str = Field(..., min_length=8, max_length=600)
    user_agent: str = ""


class CookieBody(BaseModel):
    cookie: str = Field(..., min_length=8, max_length=600)


@router.get("/connection")
async def quera_connection(request: Request) -> dict:
    user = _require_user(request)
    s = UserRepository(request.app.state.db).load_secrets(user["id"])
    pwd = s.get("quera_password") or ""
    return {
        "ok": True,
        "configured": bool(pwd),
        "username": (s.get("quera_username") or "").strip(),
        "looks_like_cookie": len(pwd) >= 24 and " " not in pwd,
    }


@router.post("/pair-token")
async def quera_pair_token(request: Request) -> dict:
    """کد یک‌بارمصرف برای اسکریپت مرورگر واقعی."""
    user = _require_user(request)
    _pair_gc()
    token = _secrets.token_urlsafe(18)
    with _PAIR_LOCK:
        _PAIR[token] = {"user_id": user["id"], "exp": _time.time() + _PAIR_TTL, "done": False}
    return {
        "ok": True,
        "token": token,
        "ttl": _PAIR_TTL,
        "command": f"python scripts/quera_login.py --token {token}",
    }


@router.get("/pair-status")
async def quera_pair_status(request: Request, token: str) -> dict:
    _require_user(request)
    _pair_gc()
    with _PAIR_LOCK:
        rec = _PAIR.get(token)
    if not rec:
        return {"ok": True, "valid": False, "paired": False}
    return {"ok": True, "valid": True, "paired": bool(rec.get("done"))}


@router.post("/pair")
async def quera_pair(body: PairBody) -> dict:
    """اسکریپت محلی این را صدا می‌زند — با کد یک‌بارمصرف، بدون کوکی نشست وب."""
    _pair_gc()
    with _PAIR_LOCK:
        rec = _PAIR.get(body.token)
    if not rec:
        return {"ok": False, "error": "کد اتصال نامعتبر یا منقضی است. کد تازه بگیر."}

    cookie = _clean_cookie(body.cookie)
    if not _verify_cookie(cookie):
        return {"ok": False, "error": "کوکی ارسال‌شده معتبر نیست. دوباره در مرورگر وارد شو."}

    from src.storage.database import Database
    from config.settings import settings
    db = Database(settings.db_path)
    repo = UserRepository(db)
    secrets_now = repo.load_secrets(rec["user_id"])
    kwargs = {"quera_password": cookie}
    if (secrets_now.get("quera_username") or "").strip():
        kwargs["quera_username"] = secrets_now["quera_username"].strip()
    repo.save_secrets(rec["user_id"], **kwargs)

    with _PAIR_LOCK:
        if body.token in _PAIR:
            _PAIR[body.token]["done"] = True
    return {"ok": True}


@router.post("/cookie")
async def quera_set_cookie(request: Request, body: CookieBody) -> dict:
    user = _require_user(request)
    cookie = _clean_cookie(body.cookie)
    if not _verify_cookie(cookie):
        return {"ok": False, "error": "کوکی نامعتبر یا منقضی است. دوباره از مرورگر کپی کن."}
    repo = UserRepository(request.app.state.db)
    s = repo.load_secrets(user["id"])
    kwargs = {"quera_password": cookie}
    if (s.get("quera_username") or "").strip():
        kwargs["quera_username"] = s["quera_username"].strip()
    repo.save_secrets(user["id"], **kwargs)
    return {"ok": True}


@router.delete("/cookie")
async def quera_del_cookie(request: Request) -> dict:
    user = _require_user(request)
    UserRepository(request.app.state.db).save_secrets(user["id"], quera_password=None)
    return {"ok": True}


@router.post("/verify")
async def quera_verify(request: Request) -> dict:
    user = _require_user(request)
    s = UserRepository(request.app.state.db).load_secrets(user["id"])
    pwd = _clean_cookie(s.get("quera_password") or "")
    if not pwd:
        return {"ok": False, "configured": False, "error": "چیزی ذخیره نشده"}
    alive = _verify_cookie(pwd)
    return {
        "ok": True,
        "configured": True,
        "alive": alive,
        "error": None if alive else "نشست کوئرا منقضی شده — دوباره وصل شو",
    }