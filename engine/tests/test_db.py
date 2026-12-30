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


def test_films_and_specials_the_owner_didnt_match_are_looked_up_again(tmp_path: Path):
    # A film could be taken for its series' film of the year before, named much alike (4): one
    # matched before may be another, and so may a special looked up by its own name.
    with closing(db.connect(tmp_path / "maku.db")) as conn:
        conn.executescript("".join(f"BEGIN;{sql}COMMIT;" for sql in MIGRATIONS[:3]))
        conn.execute("PRAGMA user_version = 3")
        conn.execute("INSERT INTO folders (path, added_at) VALUES ('D:/Videos', 'then')")
        conn.execute(
            """INSERT INTO titles (id, kind, name)
               VALUES (1, 'series', 'The Harbour Line'), (2, 'movie', 'Starfall')"""
        )
        for name, matched, pinned, title, season, episode in [
            ("an episode", "sure", 0, 1, 2, 5),
            ("its show's special", "sure", 0, 1, 0, 3),
            ("a film", "sure", 0, 2, None, None),
            ("a film the owner chose", "sure", 1, 2, None, None),
            ("a guess", "unsure", 0, None, None, None),
            ("no guess", "none", 0, None, None, None),
            ("set aside", "ignored", 1, None, None, None),
        ]:
            conn.execute(
                """INSERT INTO files (folder_id, path, size, modified, found_at, seen_at, matched,
                                      pinned, title_id, season, episode, identified_at)
                   VALUES (1, ?, 1, 1, 'then', 'then', ?, ?, ?, ?, ?, 'then')""",
                (name, matched, pinned, title, season, episode),
            )
        conn.commit()

        db.migrate(conn)

        again = conn.execute("SELECT path FROM files WHERE identified_at IS NULL").fetchall()
        assert {row["path"] for row in again} == {
            "its show's special",
            "a film",
            "a guess",
            "no guess",
        }


def test_films_the_owner_didnt_match_are_looked_up_again_to_tell_the_specials(tmp_path: Path):
    # A film found as one of a series' specials is called a special (6): the films matched before
    # are looked up again, so the ones kept among a series' specials are found as specials.
    with closing(db.connect(tmp_path / "maku.db")) as conn:
        conn.executescript("".join(f"BEGIN;{sql}COMMIT;" for sql in MIGRATIONS[:5]))
        conn.execute("PRAGMA user_version = 5")
        conn.execute("INSERT INTO folders (path, added_at) VALUES ('D:/Videos', 'then')")
        conn.execute(
            """INSERT INTO titles (id, kind, name, tmdb_type, tmdb_id)
               VALUES (1, 'series', 'Quiet Hours', 'tv', 4103),
                      (2, 'movie', 'Quiet Hours: Fog Bound', 'movie', 7301)"""
        )
        for name, pinned, title, season, episode in [
            ("an episode", 0, 1, 1, 5),
            ("its show's special", 0, 1, 0, 2),
            ("a film", 0, 2, None, None),
            ("a film the owner chose", 1, 2, None, None),
        ]:
            conn.execute(
                """INSERT INTO files (folder_id, path, size, modified, found_at, seen_at, matched,
                                      pinned, title_id, season, episode, identified_at)
                   VALUES (1, ?, 1, 1, 'then', 'then', 'sure', ?, ?, ?, ?, 'then')""",
                (name, pinned, title, season, episode),
            )
        conn.commit()

        db.migrate(conn)

        again = conn.execute("SELECT path FROM files WHERE identified_at IS NULL").fetchall()
        assert {row["path"] for row in again} == {"a film"}
        called = conn.execute("SELECT name, special FROM titles ORDER BY id").fetchall()
        assert [tuple(row) for row in called] == [
            ("Quiet Hours", 0),
            ("Quiet Hours: Fog Bound", 0),  # till it's found as a special, or the owner says so
        ]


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
