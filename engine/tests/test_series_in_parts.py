"""Short series told in parts, whose videos say which part each is as a film's files do."""

import sqlite3
from datetime import date
from pathlib import Path

import pytest

from maku import review
from maku.config import DataPaths
from maku.core.names import Kind
from maku.identify import Identifier
from tests.services import internet, with_key
from tests.shelf import NOW, identify, library
from tests.tmdb_data import movie_details, tv_details

TIDES = tv_details(4115, "Tides of the End", (3,), first_aired=date(2018, 3, 1), minutes=60)


@pytest.fixture
def root(paths: DataPaths, tmp_path: Path) -> Path:
    with_key(paths)
    return tmp_path / "Videos"


def placed(conn: sqlite3.Connection) -> dict[str, tuple[str, int, int] | None]:
    """Where each video sits, by its name without its ending: None for a waiting one."""
    rows = conn.execute(
        """SELECT f.path, f.season, f.episode, t.name FROM files f
           LEFT JOIN titles t ON t.id = f.title_id AND f.matched = 'sure'"""
    ).fetchall()
    return {
        Path(row["path"]).stem: (row["name"], row["season"], row["episode"])
        if row["name"]
        else None
        for row in rows
    }


@pytest.mark.parametrize(
    ("name", "episode"),
    [
        ("Downloads/Tides of the End (1 of 3)", 1),
        ("Downloads/Tides.of.the.End.2of3.HDTV.x264-GRP", 2),
        ("Downloads/Tides.of.the.End.Part.2.720p.HDTV.x264-GRP", 2),
        ("Downloads/Tides.of.the.End.Part.Two.720p.HDTV.x264-GRP", 2),
        ("Downloads/Tides.of.the.End.2018.Part.3.720p.HDTV.x264-GRP", 3),
        ("Downloads/Tides of the End - Part 3", 3),
        ("Downloads/Tides of the End (2018) - Part 3", 3),
        ("Tides of the End/Part 1", 1),
        ("Tides of the End/Tides of the End - Part 1", 1),
        ("Tides of the End (2018)/Part 1", 1),
        ("Tides of the End (2018)/Tides of the End Part 1", 1),
        ("Tides of the End (2018)/Season 1/Part 1", 1),
    ],
)
def test_a_part_of_a_short_series_is_its_episode(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, name: str, episode: int
):
    library(conn, root, [f"{name}.mkv"], minutes=58)

    done = identify(paths, conn, internet(shows={4115: TIDES}))

    assert placed(conn) == {Path(name).name: ("Tides of the End", 1, episode)}
    assert done.unsure == 0


@pytest.mark.parametrize("name", ["Tides of the End - Part {}", "Tides of the End ({} of 3)"])
def test_all_of_its_parts_are_its_episodes(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, name: str
):
    names = [name.format(part) for part in (1, 2, 3)]
    library(conn, root, [f"Downloads/{each}.mkv" for each in names], minutes=58)

    identify(paths, conn, internet(shows={4115: TIDES}))

    assert placed(conn) == {n: ("Tides of the End", 1, at) for at, n in enumerate(names, 1)}


@pytest.mark.parametrize(
    ("name", "minutes", "show"),
    [
        ("Tides.of.the.End.1of2.HDTV.x264-GRP", 58, "Tides of the End"),  # the series has three
        ("Tides of the End - Part 4", 58, "Tides of the End"),
        ("Tides of the End - Part 1", 20, "Tides of the End"),  # a third of one, by its length
        ("Tides of the End CD1", 58, "Tides of the End"),
        ("The Harbour Line - Part 1", 45, "The Harbour Line"),  # of which season?
    ],
)
def test_what_may_be_a_part_of_something_else_waits(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, name: str, minutes: float, show: str
):
    library(conn, root, [f"Downloads/{name}.mkv"], minutes=minutes)

    assert identify(paths, conn, internet(shows={4115: TIDES})).sure == 0

    [file] = review.waiting(conn)
    assert file.guesses[0]["title"] == show


def test_a_part_beside_a_seasons_episodes_is_none_of_them(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    episodes = [f"Tides of the End - S01E0{number}" for number in (1, 2, 3)]
    folder, web = "Tides of the End/Season 1", internet(shows={4115: TIDES})
    library(conn, root, [f"{folder}/{name}.mkv" for name in (*episodes, "Part 1")], minutes=58)
    identify(paths, conn, web)
    library(conn, root, [f"{folder}/Part 2.mkv"], minutes=58)

    identify(paths, conn, web)

    where = {name: ("Tides of the End", 1, at) for at, name in enumerate(episodes, 1)}
    assert placed(conn) == {**where, "Part 1": None, "Part 2": None}


def test_a_film_of_its_name_may_be_the_one_in_parts(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    waiting = [f"Tides of the End - Part {part}" for part in (1, 2, 3)]
    where = {
        **dict.fromkeys(waiting),
        "Tides of the End (2018) - Part 2": ("Tides of the End", 1, 2),
    }
    library(conn, root, [f"Downloads/{name}.mkv" for name in where], minutes=58)
    film = movie_details(7301, "Tides of the End", date(2004, 5, 1), 118)

    identify(paths, conn, internet(shows={4115: TIDES}, films={7301: film}))

    assert placed(conn) == where


def test_a_part_the_owner_says_is_a_series_is_that_episode(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    names = [f"The Harbour Line - Part {part}" for part in (2, 3)]
    library(conn, root, [f"Downloads/{name}.mkv" for name in names], minutes=45)
    identify(paths, conn, internet())
    ids = {Path(row["path"]).stem: row["id"] for row in conn.execute("SELECT id, path FROM files")}
    owner = Identifier(paths, internet(), now=lambda: NOW)

    chosen, also = ids[names[0]], [ids[names[1]]]
    assert owner.choose(conn, chosen, 4101, Kind.EPISODE, also=also, season=2) == 2

    assert placed(conn) == {n: ("The Harbour Line", 2, at) for at, n in enumerate(names, 2)}
