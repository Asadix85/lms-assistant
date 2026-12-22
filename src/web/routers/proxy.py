"""پروکسی معکوس LMS — فقط میزبان‌های مجاز (ضد SSRF)."""
import os
import re
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import quote, urljoin, urlparse

from bs4 import BeautifulSoup
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from loguru import logger
from pydantic import BaseModel, Field

from src.web.security import hash_token, new_session_token, utcnow_iso

router = APIRouter()

ALLOWED_HOSTS = {"lms3.ui.ac.ir", "lms4.ui.ac.ir", "lms5.ui.ac.ir"}
MAX_STATIC_BYTES = 20 * 1024 * 1024
SAFE_STATIC_PREFIXES = (
    "text/css", "application/javascript", "text/javascript",
    "image/", "font/", "application/font", "application/octet-stream",
)


def _check_url(url: str) -> None:
    """فقط HTTP(S) استاندارد روی میزبان‌های مجاز؛ بدون userinfo یا پورت دلخواه."""
    try:
        parsed = urlparse(url or "")
        port = parsed.port
    except ValueError as exc:
        raise HTTPException(400, "ساختار لینک معتبر نیست") from exc

    if parsed.scheme not in ("http", "https"):
        raise HTTPException(400, "پروتکل لینک مجاز نیست")
    if parsed.username is not None or parsed.password is not None:
        raise HTTPException(400, "اطلاعات ورود داخل لینک مجاز نیست")
    if (parsed.hostname or "").lower() not in ALLOWED_HOSTS:
        raise HTTPException(403, "این میزبان در فهرست مجاز نیست")
    allowed_ports = (None, 80) if parsed.scheme == "http" else (None, 443)
    if port not in allowed_ports:
        raise HTTPException(400, "پورت این لینک مجاز نیست")


PROXY_COOKIE_NAME = "uimate_telegram_proxy"
PROXY_TICKET_TTL_SECONDS = 60
PROXY_SESSION_TTL_SECONDS = 15 * 60


class ProxyNavigationTicketBody(BaseModel):
    url: str = Field(..., min_length=1, max_length=4096)


class ProxyNavigationExchangeBody(BaseModel):
    ticket: str = Field(..., min_length=20, max_length=256)


def _expires_in_seconds(seconds: int) -> str:
    return (datetime.now(UTC) + timedelta(seconds=seconds)).strftime("%Y-%m-%d %H:%M:%S")


def _proxy_cookie_user(request: Request) -> dict | None:
    raw_token = request.cookies.get(PROXY_COOKIE_NAME)
    if not raw_token:
        return None
    db = request.app.state.db
    return db.fetch_one(
        """
        SELECT u.*, s.expires_at
          FROM telegram_proxy_sessions s
          JOIN users u ON u.id = s.user_id
         WHERE s.token_hash = ? AND s.expires_at >= ?
        """,
        (hash_token(raw_token), utcnow_iso()),
    )


def _assistant_for_request(request: Request):
    from src.web.deps import get_current_user

    # Prefer the scoped proxy credential when present. This prevents a different
    # site-wide cookie session from silently overriding the Telegram ticket's user.
    if request.cookies.get(PROXY_COOKIE_NAME):
        user = _proxy_cookie_user(request)
        if not user:
            raise HTTPException(status_code=401, detail="نشست پراکسی منقضی یا نامعتبر است")
        if int(user.get("is_active") if user.get("is_active") is not None else 1) == 0:
            raise HTTPException(status_code=403, detail="حساب شما غیرفعال شده است")
    else:
        user = get_current_user(request)

    sm = request.app.state.session
    return sm.get_assistant(user["id"])


@router.post("/jaam-proxy/navigation-ticket")
async def create_proxy_navigation_ticket(
    request: Request,
    body: ProxyNavigationTicketBody,
) -> dict:
    """صدور ticket کوتاه‌عمر فقط برای نشست Bearer متعلق به Mini App."""
    authorization = request.headers.get("authorization", "")
    scheme, _, raw_token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not raw_token.strip():
        raise HTTPException(status_code=401, detail="نشست Mini App لازم است")

    from src.web.deps import get_current_user

    user = get_current_user(request)
    _check_url(body.url)

    db = request.app.state.db
    telegram_session = db.fetch_one(
        """
        SELECT id FROM web_sessions
         WHERE token_hash = ? AND user_id = ?
           AND user_agent = 'Telegram Mini App'
           AND expires_at >= ?
        """,
        (hash_token(raw_token.strip()), user["id"], utcnow_iso()),
    )
    if not telegram_session:
        raise HTTPException(status_code=403, detail="این قابلیت فقط برای نشست Mini App فعال است")

    ticket = new_session_token()
    now = utcnow_iso()
    with db.transaction() as conn:
        conn.execute(
            "DELETE FROM telegram_proxy_tickets WHERE expires_at < ? OR consumed_at IS NOT NULL",
            (now,),
        )
        conn.execute(
            """
            INSERT INTO telegram_proxy_tickets
                (id, user_id, ticket_hash, target_url, expires_at, consumed_at, created_at)
            VALUES (?, ?, ?, ?, ?, NULL, ?)
            """,
            (
                str(uuid.uuid4()),
                user["id"],
                hash_token(ticket),
                body.url,
                _expires_in_seconds(PROXY_TICKET_TTL_SECONDS),
                now,
            ),
        )

    open_path = "/api/jaam-proxy/open#" + quote(ticket, safe="")
    return {"ok": True, "navigation_url": open_path, "expires_in_seconds": PROXY_TICKET_TTL_SECONDS}


@router.get("/jaam-proxy/open", name="jaam_proxy_open")
async def open_proxy_navigation():
    """نمای واسط؛ ticket فقط در fragment می‌آید و به سرور/لاگ HTTP ارسال نمی‌شود."""
    html = """<!doctype html>
<html lang="fa" dir="rtl">
<head><meta charset="utf-8"><meta name="referrer" content="no-referrer"><meta name="viewport" content="width=device-width,initial-scale=1"><title>در حال باز کردن LMS</title></head>
<body><p>در حال برقراری دسترسی امن به سامانه آموزشی…</p>
<script>
(async () => {
  const ticket = location.hash.slice(1);
  history.replaceState(null, "", location.pathname);
  if (!ticket) throw new Error("لینک ناوبری معتبر نیست.");
  const response = await fetch("/api/jaam-proxy/exchange", {
    method: "POST",
    credentials: "same-origin",
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ticket })
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok || !data.redirect_url) {
    throw new Error(data.detail || "لینک ناوبری منقضی یا نامعتبر است.");
  }
  location.replace(data.redirect_url);
})().catch((error) => {
  document.body.textContent = error.message || "باز کردن صفحه LMS ناموفق بود.";
});
</script></body></html>"""
    response = HTMLResponse(content=html, headers={
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'",
        "X-Content-Type-Options": "nosniff",
    })
    return response


@router.post("/jaam-proxy/exchange")
async def exchange_proxy_navigation_ticket(
    request: Request,
    body: ProxyNavigationExchangeBody,
):
    """مصرف اتمیک ticket و صدور کوکی HttpOnly محدود به پراکسی."""
    db = request.app.state.db
    now = utcnow_iso()
    raw_proxy_token = new_session_token()
    expires_at = _expires_in_seconds(PROXY_SESSION_TTL_SECONDS)

    with db.transaction() as conn:
        row = conn.execute(
            """
            SELECT id, user_id, target_url
              FROM telegram_proxy_tickets
             WHERE ticket_hash = ? AND consumed_at IS NULL AND expires_at >= ?
            """,
            (hash_token(body.ticket), now),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=410, detail="لینک ناوبری منقضی یا قبلاً استفاده شده است")

        target_url = str(row["target_url"])
        _check_url(target_url)
        consumed = conn.execute(
            """
            UPDATE telegram_proxy_tickets SET consumed_at = ?, target_url = ''
             WHERE id = ? AND consumed_at IS NULL AND expires_at >= ?
            """,
            (now, row["id"], now),
        )
        if consumed.rowcount != 1:
            raise HTTPException(status_code=410, detail="لینک ناوبری قبلاً استفاده شده است")

        conn.execute(
            """
            INSERT INTO telegram_proxy_sessions
                (id, user_id, token_hash, expires_at, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                row["user_id"],
                hash_token(raw_proxy_token),
                expires_at,
                now,
            ),
        )

    redirect_url = "/api/jaam-proxy?url=" + quote(target_url, safe="")
    response = JSONResponse(
        content={"ok": True, "redirect_url": redirect_url},
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )
    secure_cookie = (
        os.environ.get("LMS_COOKIE_SECURE", "").lower() in ("1", "true", "yes")
        or request.url.scheme == "https"
        or os.environ.get("LMS_ENV", "").lower() in ("prod", "production")
    )
    response.set_cookie(
        key=PROXY_COOKIE_NAME,
        value=raw_proxy_token,
        httponly=True,
        secure=secure_cookie,
        samesite="lax",
        max_age=PROXY_SESSION_TTL_SECONDS,
        path="/api/jaam-proxy",
    )
    return response

def _err_page(msg: str, code: int) -> HTMLResponse:
    return HTMLResponse(
        f"<h1>درخواست مجاز نیست</h1><p>{msg}</p>",
        status_code=code,
        headers={"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"},
    )


@router.get("/jaam-proxy")
async def jaam_proxy(request: Request, url: str):
    """دریافت صفحهٔ HTML از LMS و بازنویسی لینک‌ها به دامنهٔ خودمان."""
    try:
        assistant = _assistant_for_request(request)
    except PermissionError as e:
        return _err_page(str(e), 401)
    if not assistant or not assistant.is_authenticated:
        return _err_page("ابتدا در برنامه لاگین کنید.", 401)

    try:
        _check_url(url)
    except HTTPException as e:
        logger.warning("proxy blocked url host: {}", urlparse(url).hostname)
        return _err_page(e.detail, e.status_code)

    try:
        response = assistant.client.get(url)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "lxml")
        base_url = str(response.url)

        def rewrite_url(original_href, is_static=False):
            if not original_href:
                return original_href
            full_url = urljoin(base_url, original_href)
            # مقایسهٔ دقیق hostname (نه substring) تا هاست جعلی رد شود
            if (urlparse(full_url).hostname or "").lower() in ALLOWED_HOSTS:
                endpoint = "jaam-proxy/static" if is_static else "jaam-proxy"
                return f"/api/{endpoint}?url={quote(full_url, safe='')}"
            return full_url

        for tag in soup.find_all("a", href=True):
            tag["href"] = rewrite_url(tag["href"], is_static=False)
        for tag in soup.find_all("form", action=True):
            tag["action"] = rewrite_url(tag["action"], is_static=False)
        for tag in soup.find_all("link", href=True):
            tag["href"] = rewrite_url(tag["href"], is_static=True)
        for tag in soup.find_all("script", src=True):
            tag["src"] = rewrite_url(tag["src"], is_static=True)
        for tag in soup.find_all("img", src=True):
            tag["src"] = rewrite_url(tag["src"], is_static=True)

        def replace_css_url(match):
            original_url = match.group(1).strip("'\"")
            return f"url('{rewrite_url(original_url, is_static=True)}')"

        for tag in soup.find_all(style=True):
            if "url(" in tag["style"]:
                tag["style"] = re.sub(r"url\(([^)]+)\)", replace_css_url, tag["style"])

        return HTMLResponse(
            content=str(soup),
            status_code=200,
            headers={
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "no-store",
            },
        )
    except Exception as e:
        logger.error(f"Proxy error: {e}")
        return _err_page("خطا در ارتباط با سامانه", 500)


@router.get("/jaam-proxy/static")
async def jaam_static(request: Request, url: str):
    """پروکسی CSS/JS/تصویر/فونت — هرگز HTML سرو نمی‌کند."""
    try:
        assistant = _assistant_for_request(request)
    except PermissionError:
        return Response("Unauthorized", status_code=401)

    try:
        _check_url(url)
    except HTTPException as e:
        return Response(e.detail, status_code=e.status_code)

    try:
        response = assistant.client.get(url)
        ct = (response.headers.get("content-type") or "").split(";")[0].strip().lower()

        if "html" in ct:
            logger.warning("static proxy refused HTML from {}", urlparse(url).hostname)
            return Response("HTML از این مسیر مجاز نیست", status_code=403)
        if ct and not ct.startswith(SAFE_STATIC_PREFIXES):
            return Response("نوع فایل مجاز نیست", status_code=415)
        if len(response.content) > MAX_STATIC_BYTES:
            return Response("فایل بیش از حد بزرگ است", status_code=413)

        return Response(
            content=response.content,
            status_code=response.status_code,
            headers={
                "Content-Type": ct or "application/octet-stream",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "private, max-age=3600",
            },
        )
    except Exception as e:
        logger.error(f"Static proxy error: {e}")
        return Response("Error", status_code=500)
