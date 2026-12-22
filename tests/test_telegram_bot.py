"""Tests for the private serverless Telegram bot bridge."""

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.web.routers import telegram_bot


class FakeDB:
    def __init__(self, user=None):
        self.user = user
        self.executed = []
        self.connection = SimpleNamespace(commit=lambda: None)

    def fetch_one(self, _query, _params):
        return self.user

    def execute(self, query, params):
        self.executed.append((query, params))


class FakeSession:
    def __init__(self, result=True):
        self.result = result
        self.called_with = []

    def start_lms_sync(self, user_id):
        self.called_with.append(user_id)
        return self.result


@pytest.fixture
def client(monkeypatch):
    db = FakeDB({"id": "user-1", "is_active": 1, "full_name": "Test <User>"})
    session = FakeSession()
    app = FastAPI()
    app.include_router(telegram_bot.router, prefix="/api/telegram/bot")
    app.state.db = db
    app.state.session = session
    monkeypatch.setenv("UIMATE_TELEGRAM_BOT_SECRET", "test-secret")
    with TestClient(app) as test_client:
        yield test_client, db, session


def call(client, action, *, secret="test-secret", telegram_user_id="12345"):
    return client.post(
        "/api/telegram/bot/action",
        headers={"X-Uimate-Bot-Secret": secret},
        json={"telegram_user_id": telegram_user_id, "action": action},
    )


def test_missing_or_wrong_secret_is_rejected(client):
    test_client, _db, _session = client
    assert call(test_client, "courses", secret="wrong").status_code == 401


def test_missing_server_secret_fails_closed(client, monkeypatch):
    test_client, _db, _session = client
    monkeypatch.delenv("UIMATE_TELEGRAM_BOT_SECRET")
    assert call(test_client, "courses").status_code == 401


def test_unlinked_telegram_account_is_rejected(client):
    test_client, db, _session = client
    db.user = None
    assert call(test_client, "courses").status_code == 403


def test_inactive_account_is_rejected(client):
    test_client, db, _session = client
    db.user = {"id": "user-1", "is_active": 0}
    assert call(test_client, "courses").status_code == 403


@pytest.mark.parametrize(
    ("action", "repo_name", "method_name", "rows", "expected_text"),
    [
        ("assignments", "AssignmentRepository", "get_upcoming",
         [SimpleNamespace(title="Task", deadline="2026-12-30")], "Task"),
        ("posts", "PostRepository", "get_all",
         [SimpleNamespace(author="<b>Author</b>", text="<script>alert(1)</script>")],
         "&lt;script&gt;"),
        ("events", "EventRepository", "get_all",
         [SimpleNamespace(title="Exam", start_at="2026-12-30")], "Exam"),
        ("courses", "CourseRepository", "get_all",
         [SimpleNamespace(name="Algorithms")], "Algorithms"),
    ],
)
def test_read_actions_use_resolved_user_and_return_content(
    client, monkeypatch, action, repo_name, method_name, rows, expected_text
):
    test_client, _db, _session = client

    class FakeRepository:
        def __init__(self, _db, user_id):
            assert user_id == "user-1"

    def fake_method(self, *args, **kwargs):
        if action == "assignments":
            assert kwargs == {"limit": 12}
        return rows

    monkeypatch.setattr(FakeRepository, method_name, fake_method, raising=False)
    monkeypatch.setattr(telegram_bot, repo_name, FakeRepository)
    response = call(test_client, action)
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert expected_text in response.json()["text"]


def test_manual_action_hands_off_to_mini_app(client):
    response = call(client[0], "manual")
    assert response.status_code == 200
    assert "مینی‌اپ" in response.json()["text"]


def test_sync_action_starts_sync_for_resolved_user(client):
    test_client, _db, session = client
    response = call(test_client, "sync")
    assert response.status_code == 200
    assert session.called_with == ["user-1"]


def test_settings_escapes_account_name(client):
    response = call(client[0], "settings")
    assert response.status_code == 200
    assert "Test &lt;User&gt;" in response.json()["text"]


def test_logout_removes_only_telegram_link(client):
    test_client, db, _session = client
    response = call(test_client, "logout", telegram_user_id="98765")
    assert response.status_code == 200
    assert len(db.executed) == 1
    assert "DELETE FROM telegram_accounts" in db.executed[0][0]
    assert db.executed[0][1] == ("98765",)


def test_unknown_action_is_rejected_by_request_validation(client):
    response = client[0].post(
        "/api/telegram/bot/action",
        headers={"X-Uimate-Bot-Secret": "test-secret"},
        json={"telegram_user_id": "12345", "action": "admin"},
    )
    assert response.status_code == 422
