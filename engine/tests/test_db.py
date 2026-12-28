import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from maku import db
from maku.migrations import MIGRATIONS


def test_migrate_brings_a_new_database_to_the_latest_version(tmp_path: Path):
    with closing(db.connect(tmp_path / "maku.db")) as conn:
        assert db.migrate(conn) == len(MIGRATIONS)
        assert db.schema_version(conn) == len(MIGRATIONS)


def test_migrate_is_safe_to_run_again(tmp_path: Path):
    with closing(db.connect(tmp_path / "maku.db")) as conn:
        db.migrate(conn)
        assert db.migrate(conn) == len(MIGRATIONS)


def test_a_database_from_a_newer_maku_is_left_alone(tmp_path: Path):
    with closing(db.connect(tmp_path / "maku.db")) as conn:
        conn.execute(f"PRAGMA user_version = {len(MIGRATIONS) + 1}")

        with pytest.raises(db.NewerDatabaseError):
            db.migrate(conn)

        assert db.schema_version(conn) == len(MIGRATIONS) + 1


def test_every_file_the_owner_didnt_match_is_looked_up_again(tmp_path: Path):
    # Maku tells more by a file's name and its own title (3): one matched before may be another
    # episode, or one of its show's specials.
    with closing(db.connect(tmp_path / "maku.db")) as conn:
        conn.executescript("".join(f"BEGIN;{sql}COMMIT;" for sql in MIGRATIONS[:2]))
        conn.execute("PRAGMA user_version = 2")
        conn.execute("INSERT INTO folders (path, added_at) VALUES ('D:/Videos', 'then')")
        for name, matched, pinned in [
            ("no guess", "none", 0),
            ("a guess", "unsure", 0),
            ("matched", "sure", 0),
            ("chosen", "sure", 1),
            ("set aside", "ignored", 1),
            ("an extra", "extra", 0),
        ]:
            conn.execute(
                """INSERT INTO files (folder_id, path, size, modified, found_at, seen_at, matched,
                                      pinned, identified_at)
                   VALUES (1, ?, 1, 1, 'then', 'then', ?, ?, 'then')""",
                (name, matched, pinned),
            )
        conn.commit()

        db.migrate(conn)

        again = conn.execute("SELECT path FROM files WHERE identified_at IS NULL").fetchall()
        assert {row["path"] for row in again} == {"no guess", "a guess", "matched", "an extra"}


def test_a_failing_migration_changes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    broken = "CREATE TABLE half_done (id INTEGER); THIS IS NOT SQL;"
    monkeypatch.setattr(db, "MIGRATIONS", (*MIGRATIONS, broken))

    with closing(db.connect(tmp_path / "maku.db")) as conn:
        with pytest.raises(sqlite3.OperationalError):
            db.migrate(conn)

        assert db.schema_version(conn) == len(MIGRATIONS)
        tables = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master")}
        assert "settings" in tables
        assert "half_done" not in tables
