"""Telegram proxy navigation ticket and scoped-session tests."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.storage.database import Database
from src.storage.migrations import _migrate_to_13
from src.web.routers import proxy
from src.web.security import expires_in_days, hash_token, new_session_token, utcnow_iso


def _client_with_telegram_session(tmp_path):
    db = Database(tmp_path / "proxy-test.sqlite3")
    conn = db.connection
    conn.execute(
        """
        CREATE TABLE users (
            id TEXT PRIMARY KEY,
            lms_username TEXT NOT NULL UNIQUE,
            full_name TEXT,
            role TEXT NOT NULL DEFAULT 'user',
            is_active INTEGER NOT NULL DEFAULT 1
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE web_sessions (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            token_hash TEXT NOT NULL UNIQUE,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            user_agent TEXT
        )
        """
    )
    _migrate_to_13(conn)

    user_id = "test-user"
    raw_token = new_session_token()
    now = utcnow_iso()
    conn.execute(
        "INSERT INTO users (id, lms_username, full_name, role, is_active) VALUES (?, ?, ?, ?, 1)",
        (user_id, "test-user", "Test User", "user"),
    )
    conn.execute(
        """
        INSERT INTO web_sessions (id, user_id, token_hash, expires_at, created_at, user_agent)
        VALUES (?, ?, ?, ?, ?, 'Telegram Mini App')
        """,
        ("web-session-1", user_id, hash_token(raw_token), expires_in_days(1), now),
    )
    conn.commit()

    app = FastAPI()
    app.include_router(proxy.router, prefix="/api")
    app.state.db = db
    return TestClient(app), db, raw_token


def test_ticket_exchange_sets_scoped_cookie_and_is_single_use(tmp_path):
    client, db, raw_token = _client_with_telegram_session(tmp_path)
    try:
        created = client.post(
            "/api/jaam-proxy/navigation-ticket",
            headers={"Authorization": f"Bearer {raw_token}"},
            json={"url": "https://lms4.ui.ac.ir/mod/jaam/view.php?id=42"},
        )
        assert created.status_code == 200
        navigation_url = created.json()["navigation_url"]
        assert navigation_url.startswith("/api/jaam-proxy/open#")
        ticket = navigation_url.split("#", 1)[1]

        stored = db.fetch_one(
            "SELECT ticket_hash, consumed_at FROM telegram_proxy_tickets"
        )
        assert stored is not None
        assert stored["ticket_hash"] == hash_token(ticket)
        assert stored["consumed_at"] is None

        exchanged = client.post(
            "/api/jaam-proxy/exchange",
            json={"ticket": ticket},
        )
        assert exchanged.status_code == 200
        assert exchanged.json()["redirect_url"].startswith("/api/jaam-proxy?url=")

        cookie = exchanged.headers.get("set-cookie", "")
        assert "uimate_telegram_proxy=" in cookie
        assert "HttpOnly" in cookie
        assert "Path=/api/jaam-proxy" in cookie
        assert "Max-Age=900" in cookie

        consumed = db.fetch_one(
            "SELECT consumed_at, target_url FROM telegram_proxy_tickets WHERE ticket_hash = ?",
            (hash_token(ticket),),
        )
        assert consumed and consumed["consumed_at"]
        assert consumed["target_url"] == ""

        replay = client.post("/api/jaam-proxy/exchange", json={"ticket": ticket})
        assert replay.status_code == 410
    finally:
        client.close()
        db.close()


def test_proxy_handoff_page_is_not_blocked_inside_telegram_webview(tmp_path):
    client, db, _raw_token = _client_with_telegram_session(tmp_path)
    try:
        response = client.get("/api/jaam-proxy/open")
        assert response.status_code == 200
        assert "frame-ancestors" not in response.headers.get("content-security-policy", "")
        assert response.headers.get("referrer-policy") == "no-referrer"
        assert response.headers.get("cache-control") == "no-store"
    finally:
        client.close()
        db.close()


def test_navigation_ticket_requires_telegram_bearer_session(tmp_path):
    client, db, raw_token = _client_with_telegram_session(tmp_path)
    try:
        denied = client.post(
            "/api/jaam-proxy/navigation-ticket",
            json={"url": "https://lms4.ui.ac.ir/mod/jaam/view.php?id=42"},
        )
        assert denied.status_code == 401

        invalid_host = client.post(
            "/api/jaam-proxy/navigation-ticket",
            headers={"Authorization": f"Bearer {raw_token}"},
            json={"url": "https://example.com/"},
        )
        assert invalid_host.status_code == 403

        invalid_port = client.post(
            "/api/jaam-proxy/navigation-ticket",
            headers={"Authorization": f"Bearer {raw_token}"},
            json={"url": "https://lms4.ui.ac.ir:8443/mod/jaam/view.php?id=42"},
        )
        assert invalid_port.status_code == 400

        embedded_credentials = client.post(
            "/api/jaam-proxy/navigation-ticket",
            headers={"Authorization": f"Bearer {raw_token}"},
            json={"url": "https://student:secret@lms4.ui.ac.ir/mod/jaam/view.php?id=42"},
        )
        assert embedded_credentials.status_code == 400
    finally:
        client.close()
        db.close()
