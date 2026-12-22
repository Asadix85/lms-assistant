"""Tests for consistent SQLite backups."""

import sqlite3

from src.web import backup_service


def test_backup_includes_committed_wal_data(tmp_path, monkeypatch):
    db_path = tmp_path / "lms.db"
    source = sqlite3.connect(db_path)
    source.execute("PRAGMA journal_mode=WAL")
    source.execute("CREATE TABLE sample (value TEXT NOT NULL)")
    source.commit()
    source.execute("INSERT INTO sample (value) VALUES (?)", ("committed-in-wal",))
    source.commit()

    monkeypatch.setattr(backup_service.settings, "db_path", db_path)
    backup_path = backup_service.create_backup()

    assert backup_path is not None
    assert backup_path.exists()
    with sqlite3.connect(backup_path) as backup:
        row = backup.execute("SELECT value FROM sample").fetchone()
        integrity = backup.execute("PRAGMA integrity_check").fetchone()

    assert row == ("committed-in-wal",)
    assert integrity == ("ok",)
    source.close()
