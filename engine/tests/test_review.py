"""The files waiting for the owner, and the files beside each that look the same."""

import sqlite3
import time
from pathlib import Path

from maku import review
from tests.shelf import library


def _wait(conn: sqlite3.Connection) -> None:
    """Every file in the library is one Maku couldn't name."""
    with conn:
        conn.execute("UPDATE files SET matched = 'unsure'")


def test_the_files_like_a_waiting_file_are_the_ones_its_folder_holds_of_its_release(
    conn: sqlite3.Connection, tmp_path: Path
):
    names = ["A/[subs] ep01.mkv", "A/[subs] ep02.mkv", "A/[other] ep03.mkv", "B/[subs] ep04.mkv"]
    library(conn, tmp_path / "Videos", names)
    _wait(conn)

    [other, first, second, apart] = review.waiting(conn)  # in their paths' order

    assert (first.alike, second.alike) == ((second.id,), (first.id,))
    assert (other.alike, apart.alike) == ((), ())
    for file in (first, second, other, apart):
        assert review.alike(conn, file.id) == file.alike  # one file's, asked for alone


def test_the_files_wait_in_their_paths_order_whatever_folders_they_are_in(
    conn: sqlite3.Connection, tmp_path: Path
):
    # A folder's own files come before and after its sub-folder's, as their paths sort.
    names = ["A/[subs] ep01.mkv", "A/[subs] ep015/[subs] ep09.mkv", "A/[subs] ep02.mkv"]
    library(conn, tmp_path / "Videos", names)
    _wait(conn)

    found = review.waiting(conn)

    assert [Path(file.path).relative_to(tmp_path / "Videos").as_posix() for file in found] == names
    assert [len(file.alike) for file in found] == [1, 0, 1]


def test_a_file_that_isnt_waiting_has_none_like_it(conn: sqlite3.Connection, tmp_path: Path):
    library(conn, tmp_path / "Videos", ["A/[subs] ep01.mkv", "A/[subs] ep02.mkv"])
    _wait(conn)
    [first, second] = review.waiting(conn)
    with conn:
        conn.execute("UPDATE files SET matched = 'sure' WHERE id = ?", (first.id,))

    assert review.alike(conn, first.id) == ()
    assert review.alike(conn, second.id) == ()  # nor is it one of another's
    assert review.alike(conn, 999) == ()


def test_a_long_shows_files_waiting_are_listed_at_once(conn: sqlite3.Connection, tmp_path: Path):
    # A thousand files in season folders, none of them named yet: comparing every one with every
    # other took ten seconds, each time the page asked.
    with conn:
        conn.execute(
            "INSERT INTO folders (path, added_at) VALUES (?, '2026-12-30T00:00:00')",
            (str(tmp_path / "Videos"),),
        )
        conn.executemany(
            """INSERT INTO files (folder_id, path, size, modified, found_at, seen_at, duration,
                                  matched)
               VALUES (1, ?, 1, 0, '2026-12-30T00:00:00', '2026-12-30T00:00:00', 1440,
                       'unsure')""",
            [
                (str(tmp_path / f"Videos/Long Show/Season {number // 50 + 1:02}/{number:04}.mkv"),)
                for number in range(1000)
            ],
        )

    start = time.perf_counter()
    found = review.waiting(conn)
    took = time.perf_counter() - start

    assert [len(file.alike) for file in found] == [49] * 1000
    assert took < 3, f"listing them took {took:.1f} s"
