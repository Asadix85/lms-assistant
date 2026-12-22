"""Telegram identity schema migration tests."""

import sqlite3

from src.storage.migrations import _migrate_to_12, _migrate_to_13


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



def test_telegram_proxy_credentials_migration_creates_expiring_tables():
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(
        "CREATE TABLE users (id TEXT PRIMARY KEY, lms_username TEXT NOT NULL UNIQUE)"
    )

    _migrate_to_13(conn)

    tables = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    assert "telegram_proxy_tickets" in tables
    assert "telegram_proxy_sessions" in tables

    ticket_columns = {
        row[1] for row in conn.execute("PRAGMA table_info(telegram_proxy_tickets)")
    }
    session_columns = {
        row[1] for row in conn.execute("PRAGMA table_info(telegram_proxy_sessions)")
    }
    assert {"ticket_hash", "target_url", "expires_at", "consumed_at"} <= ticket_columns
    assert {"token_hash", "expires_at"} <= session_columns

    ticket_unique_indexes = [
        row[1]
        for row in conn.execute("PRAGMA index_list(telegram_proxy_tickets)")
        if row[2]
    ]
    ticket_unique_columns = [
        [column[2] for column in conn.execute(f"PRAGMA index_info({index})")]
        for index in ticket_unique_indexes
    ]
    assert ["ticket_hash"] in ticket_unique_columns

    session_unique_indexes = [
        row[1]
        for row in conn.execute("PRAGMA index_list(telegram_proxy_sessions)")
        if row[2]
    ]
    session_unique_columns = [
        [column[2] for column in conn.execute(f"PRAGMA index_info({index})")]
        for index in session_unique_indexes
    ]
    assert ["token_hash"] in session_unique_columns
    conn.close()
