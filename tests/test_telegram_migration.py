"""Telegram identity schema migration tests."""

import sqlite3

from src.storage.migrations import _migrate_to_12


def test_telegram_tables_are_created_with_unique_identity_constraints():
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(
        "CREATE TABLE users (id TEXT PRIMARY KEY, lms_username TEXT NOT NULL UNIQUE)"
    )

    _migrate_to_12(conn)

    tables = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    assert "telegram_accounts" in tables
    assert "telegram_link_codes" in tables

    unique_indexes = [
        row[1]
        for row in conn.execute("PRAGMA index_list(telegram_accounts)").fetchall()
        if row[2]
    ]
    unique_columns = [
        [column[2] for column in conn.execute(f"PRAGMA index_info({index})").fetchall()]
        for index in unique_indexes
    ]
    assert ["user_id"] in unique_columns
    conn.close()
