"""Regression tests for Telegram bot account isolation."""

import sqlite3

from scripts.bot.queries import _resolve_user_id


def test_user_resolution_requires_explicit_identity():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE users (id TEXT PRIMARY KEY, is_active INTEGER NOT NULL)"
    )
    conn.execute(
        "INSERT INTO users (id, is_active) VALUES (?, ?)",
        ("other-user", 1),
    )

    assert _resolve_user_id(conn, None) is None
    assert _resolve_user_id(conn, "") is None
    assert _resolve_user_id(conn, "other-user") == "other-user"
    assert _resolve_user_id(conn, "unknown-user") is None
    conn.close()
