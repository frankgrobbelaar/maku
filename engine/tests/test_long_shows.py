"""A long show's library, kept the ways people keep one: Market Street (tests/services.py), whose
seasons go by names, whose films share its name, and whose episodes and specials releases count in
ways of their own."""

import sqlite3
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import cast

import pytest

from maku import review
from maku.config import DataPaths
from maku.core.names import Kind
from maku.identify import Identifier, UnplacedError
from maku.tmdb import API as TMDB
from tests.fake_web import Asked, reply
from tests.services import MARKET, internet, market_street, with_key
from tests.shelf import NOW, identify, library
from tests.tmdb_data import movie_details


@pytest.fixture
def root(paths: DataPaths, tmp_path: Path) -> Path:
    with_key(paths)
    return tmp_path / "Videos"


type Spot = tuple[int, int] | tuple[int, int, int]  # season and episode, to the last of several


def episodes(conn: sqlite3.Connection) -> dict[str, Spot | None]:
    """Where each video sits in Market Street, by its path in the library; None for a waiting
    one."""
    rows = conn.execute(
        """SELECT f.path, f.season, f.episode, f.episode_end, t.name FROM files f
           LEFT JOIN titles t ON t.id = f.title_id AND f.matched = 'sure'"""
    ).fetchall()
    found: dict[str, Spot | None] = {}
    for row in rows:
        spot, last = (row["season"], row["episode"]), row["episode_end"]
        name = Path(row["path"]).as_posix().split("/Videos/", 1)[1]
        found[name] = None if row["name"] != "Market Street" else (*spot, last) if last else spot
    return found


def matched(conn: sqlite3.Connection) -> dict[str, str | None]:
    """The title each video is surely of, by its path in the library; None for a waiting one."""
    rows = conn.execute(
        """SELECT f.path, t.name FROM files f
           LEFT JOIN titles t ON t.id = f.title_id AND f.matched = 'sure' ORDER BY f.id"""
    ).fetchall()
    return {Path(row["path"]).as_posix().split("/Videos/", 1)[1]: row["name"] for row in rows}


def test_seasons_kept_by_their_names_land_in_tmdbs_seasons(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    where = {
        "Market Street/Season 01 - First Light/05 - Showdown in Lower Quay.mkv": (1, 5),
        "Market Street/02 - Outer Isles/01 - Harbour Party Panic.mkv": (2, 1),
        "Market Street/The Northern Crossings/Market Street - 01.mkv": (3, 1),
        "Market Street/Market Street - Northern League Champions/03.mkv": (4, 3),
        "Downloads/Market Street Storm Quest - 07.mkv": (5, 7),
        "Downloads/Market.Street.Storm.Quest.S05E08.480p.WEB-DL.x264-GRP.mkv": (5, 8),
        "Market Street the Series - Northern Crossings/Season 3/01.mkv": (3, 1),
        "Market Street the Series - Northern Crossings/Season 4/52.mkv": (4, 52),  # season 3 has 41
    }
    library(conn, root, list(where))

    done = identify(paths, conn, market_street())

    assert episodes(conn) == where
    assert done.unsure == 0


@pytest.mark.parametrize(
    "folder",
    [
        "Market Street Season 02 (1999)",
        "Market Street/Season 2 (1999)",
        "Market Street/Outer Isles (1999)",
        "Market Street Outer Isles (1999)",
        "Market.Street.S02.1999.DVDRip.x264-GRP",
    ],
)
def test_a_seasons_own_year_isnt_taken_for_its_shows(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, folder: str
):
    # The show began in 1997: by the season's year, it would be another show of its name.
    library(conn, root, [f"{folder}/Market Street - 01.mkv", f"{folder}/Market Street - 02.mkv"])

    done = identify(paths, conn, market_street())

    assert list(episodes(conn).values()) == [(2, 1), (2, 2)]
    assert done.unsure == 0


@pytest.mark.parametrize(
    "folder",
    [
        "Market Street/2",
        "Market Street/02 (1999)",
        "Market Street 2",
        "Market Street/Market Street 02",
        "Market Street Outer Isles",
        "Market Street - Outer Isles [480p]",
        "Outer Isles",
        "Market Street/Outer Isles (Season 2)",
        "Market Street/Adventures in the Outer Isles",
    ],
)
def test_files_named_for_the_show_are_of_the_season_their_folder_is_called_as(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, folder: str
):
    # Taken for season 1's, a folder of each season's would all look like copies of its first.
    library(conn, root, [f"{folder}/Market Street - 01.mkv", f"{folder}/Market Street - 36.mkv"])

    done = identify(paths, conn, market_street())

    assert list(episodes(conn).values()) == [(2, 1), (2, 36)]
    assert done.unsure == 0


def test_a_seasons_folder_says_nothing_of_the_shows_other_files(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    where = {
        "TV/Outer Isles/Market Street - 05.mkv": (2, 5),
        "Downloads/Market Street - 07.mkv": (1, 7),
    }
    library(conn, root, list(where))

    done = identify(paths, conn, market_street())

    assert episodes(conn) == where
    assert done.unsure == 0


@pytest.mark.parametrize(
    "folder",
    [
        "Market Street/02",
        "Market Street 2",
        "Market Street Outer Isles",
        "Market Street/Outer Isles",
    ],
)
def test_files_with_no_name_are_of_the_season_their_folder_is_called_as(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, folder: str
):
    library(conn, root, [f"{folder}/01.mkv", f"{folder}/36.mkv"])

    identify(paths, conn, market_street())

    assert list(episodes(conn).values()) == [(2, 1), (2, 36)]


@pytest.mark.parametrize(
    "folder",
    [
        "Market Street",
        "Market Street Complete",
        "Market Street/All Episodes",
        "Market Street/TV Series",
        "Kids",
    ],
)
def test_a_folder_of_the_whole_show_counts_through_it(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, folder: str
):
    library(conn, root, [f"{folder}/Market Street - 01.mkv", f"{folder}/Market Street - 83.mkv"])

    identify(paths, conn, market_street())

    assert list(episodes(conn).values()) == [(1, 1), (2, 1)]


def test_an_episode_named_for_a_year_isnt_from_it(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # Taken for its show's, the one episode's year would make another show of all of them.
    where: dict[str, Spot] = {
        "Market Street/Market Street - 001.mkv": (1, 1),
        "Market Street/Market Street - 002 - Storm of 1999.mkv": (1, 2),
        "Market Street/Market Street - 003 [480p][001D1999].mkv": (1, 3),
        "Market Street/Market Street - 083 (1999).mkv": (2, 1),
        "Market Street/Season 1/04 - Challenge of the Bakers (1997).mkv": (1, 4),
        "Market Street/Season 2/A Scare on the Stairs (1999).mkv": (2, 2),
    }
    library(conn, root, list(where))

    identify(paths, conn, market_street())

    assert episodes(conn) == where


def test_the_discs_of_a_season_are_never_copies_of_each_other(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # A ripper names each title for its disc, and each disc's folder may count from 1 again.
    where = {
        "Market Street/Season 1/Market Street Disc 1_t00.mkv": None,
        "Market Street/Season 1/Market Street Disc 1_t01.mkv": None,
        "Market Street/Season 1/Market Street Disc 2_t00.mkv": None,
        "Market Street/Season 2 (Disc 1)/01.mkv": None,
        "Market Street/Season 2 (Disc 2)/01.mkv": None,
        "Market Street/Season 2 (Disc 3)/01 - A Scare on the Stairs.mkv": (2, 2),  # its title tells
    }
    library(conn, root, list(where))

    identify(paths, conn, market_street())

    assert episodes(conn) == where
    assert {file.guesses[0]["title"] for file in review.waiting(conn)} == {"Market Street"}


def test_parts_no_season_is_called_as_wait_when_they_all_count_from_one(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # "Northern" is of two of its seasons' names: nothing says which episode its first is. Taken for
    # season 1's, it would look like a copy of the other folder's.
    library(
        conn,
        root,
        [
            f"Market Street/{part}/Market Street - 0{n}.mkv"
            for part in ("Southside", "Northern")
            for n in (1, 2)
        ],
    )

    done = identify(paths, conn, market_street())

    assert (done.sure, done.unsure) == (0, 4)


@pytest.mark.parametrize(
    "name",
    [
        "Market Street/Northern/Market Street - 05.mkv",  # season 3's or 4's fifth, not the show's
        "Market Street/Southside/05.mkv",  # called as none of its seasons is
        "Downloads/Market Street Southside - 05.mkv",
    ],
)
def test_a_lone_file_of_a_part_waits_with_its_show_as_the_guess(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, name: str
):
    library(conn, root, [name])

    done = identify(paths, conn, market_street())

    assert (done.sure, done.unsure) == (0, 1)
    [file] = review.waiting(conn)
    assert file.guesses[0]["title"] == "Market Street"


def test_in_a_part_nothing_is_called_as_the_own_titles_tell(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    where = {
        "Market Street/Southside/05 - Showdown in Lower Quay.mkv": (1, 5),
        "Market Street/Southside/84 - A Scare on the Stairs.mkv": (2, 2),
        "Market Street/Southside/06.mkv": (1, 6),  # the others' titles say it counts through
    }
    library(conn, root, list(where))

    identify(paths, conn, market_street())

    assert episodes(conn) == where


def test_parts_nothing_is_called_as_go_by_numbers_that_run_on_from_one_to_the_next(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    where = {
        "Market Street/Southside/081.mkv": (1, 81),
        "Market Street/Southside/082.mkv": (1, 82),
        "Market Street/Outer Isles/083.mkv": (2, 1),
        "Market Street/Outer Isles/118.mkv": (2, 36),
        "Market Street/Northern/119.mkv": (3, 1),
        "Market Street/Northern/276.mkv": (5, 65),
    }
    library(conn, root, list(where))

    identify(paths, conn, market_street())

    assert episodes(conn) == where


@pytest.mark.parametrize(
    "folder", ["Market Street Northern Crossings", "Market Street/The Northern Crossings"]
)
@pytest.mark.parametrize("name", ["", "Market Street - ", "Market Street Northern Crossings - "])
def test_a_series_that_is_several_seasons_of_a_show_counts_on_through_them(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, folder: str, name: str
):
    # From the season it's named for on: that has 41 episodes, the next 52 and the last 65.
    where = {
        f"{folder}/{name}001.mkv": (3, 1),
        f"{folder}/{name}041.mkv": (3, 41),
        f"{folder}/{name}042.mkv": (4, 1),
    }
    library(conn, root, [*where, f"{folder}/{name}094.mkv"])

    done = identify(paths, conn, market_street())

    assert episodes(conn) == where | {f"{folder}/{name}094.mkv": (5, 1)}
    assert done.unsure == 0

    library(conn, root, [f"{folder}/{name}158.mkv"])  # one added later goes as they did
    identify(paths, conn, market_street())

    assert episodes(conn)[f"{folder}/{name}158.mkv"] == (5, 65)


def test_a_part_with_a_few_more_than_its_season_has_waits(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # TMDB lists 41: which of a release's 43 those are, their numbers don't say.
    folder = "Market Street/The Northern Crossings"
    library(conn, root, [f"{folder}/{n:03}.mkv" for n in (1, 41, 43)])

    done = identify(paths, conn, market_street())

    assert (done.sure, done.unsure) == (0, 3)


@pytest.mark.parametrize(
    ("names", "where"),
    [
        (
            [
                "S01E17 - Island of the Giant Crane",
                "S01E18 - Barges and the Beach",
                "S01E19 - Tar and Feathers",
                "S01E23",
            ],
            [(1, 17), (1, 18), (1, 19), (1, 23)],
        ),
        (  # counted from 1 by the release
            [
                "01 - Island of the Giant Crane",
                "02 - Barges and the Beach",
                "03 - Tar and Feathers",
                "04",
            ],
            [(1, 17), (1, 18), (1, 19), (1, 20)],
        ),
        (["S01E18 - Barges and the Beach"], [(1, 18)]),
        (["S02E05 - Barges and the Beach"], [None]),  # one title may be another show's too
        (["S01E01 - Opening Day"], [None]),  # so many shows' first is called so
        (["S01E17", "S01E18"], [None, None]),
    ],
)
def test_a_show_is_known_by_its_episodes_own_titles(
    paths: DataPaths,
    conn: sqlite3.Connection,
    root: Path,
    names: list[str],
    where: list[Spot | None],
):
    # A name TMDB doesn't know: the show's, and one its home market gave these episodes.
    show = "Market Street - The Crane Years"
    library(conn, root, [f"{show}/{show} - {name}.mkv" for name in names])

    identify(paths, conn, market_street())

    assert list(episodes(conn).values()) == where


@pytest.mark.parametrize("last", [36, 40])
def test_a_folder_with_one_word_of_a_seasons_name_may_hold_more_than_that_season(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, last: int
):
    library(conn, root, ["Market Street/Outer/01.mkv", f"Market Street/Outer/{last}.mkv"])

    done = identify(paths, conn, market_street())

    assert (done.sure, done.unsure) == (0, 2)


def test_a_folder_called_as_a_season_with_more_than_that_has_isnt_only_it(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    names = ["Market Street/Outer Isles/01.mkv", "Market Street/Outer Isles/40.mkv"]  # it has 36
    library(conn, root, names)

    done = identify(paths, conn, market_street())

    assert (done.sure, done.unsure) == (0, 2)


def test_copies_in_a_releases_own_folders_stay_copies(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    where = {
        "Market Street/Old rips/Market Street - 01.avi": (1, 1),
        "Market Street/New encodes/Market Street - 01.mkv": (1, 1),
    }
    library(conn, root, list(where))

    identify(paths, conn, market_street())

    assert episodes(conn) == where


def test_episodes_a_release_counts_otherwise_go_by_their_own_titles(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # The release leaves out "Barges and the Beach", TMDB's eighteenth. "S01E20" has no title,
    # and goes as the ones around it.
    season = "Market Street/Season 01/Market Street"
    where = {
        f"{season} - S01E17 - Island of the Giant Crane.mkv": (1, 17),
        f"{season} - S01E18 - Tar and Feathers.mkv": (1, 19),
        f"{season} - S01E19 - The Ghost of Millers Wharf.mkv": (1, 20),
        f"{season} - S01E20.mkv": (1, 21),
        f"{season} - S01E21 - Ada and the Midnight Auction.mkv": (1, 22),
    }
    library(conn, root, list(where))

    identify(paths, conn, market_street())

    assert episodes(conn) == where


def test_an_episode_added_later_goes_as_its_folder_does(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    season = "Market Street/Season 01/Market Street"
    library(
        conn,
        root,
        [
            f"{season} - S01E19 - The Ghost of Millers Wharf.mkv",
            f"{season} - S01E21 - Ada and the Midnight Auction.mkv",
        ],
    )
    identify(paths, conn, market_street())

    library(conn, root, [f"{season} - S01E20.mkv"])
    identify(paths, conn, market_street())

    assert episodes(conn)[f"{season} - S01E20.mkv"] == (1, 21)


def test_episodes_named_by_their_own_titles_alone_are_found(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    where = {
        "Market Street/Season 01/Challenge of the Bakers.mkv": (1, 4),
        "Market Street/Market Street - Rosa Catches a Thief.mkv": (1, 3),
        "Market Street/A Scare on the Stairs.mkv": (2, 2),
    }
    library(conn, root, list(where))

    done = identify(paths, conn, market_street())

    assert episodes(conn) == where
    assert done.unsure == 0


def test_a_folder_numbering_season_and_episode_in_one_is_read_so(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    where = {
        "Market Street/Season 1/101 - Opening Day.avi": (1, 1),
        "Market Street/Season 1/107.avi": (1, 7),
        "Market Street/Season 3/Market Street 312.avi": (3, 12),
    }
    library(conn, root, list(where))

    identify(paths, conn, market_street())

    assert episodes(conn) == where


def test_every_film_in_the_shows_folder_is_told_from_the_others(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    films = {
        "Market Street/Movies/01 - Market Street - The First Movie (1998).mkv": 75,
        "Market Street/Movies/Market Street - The Movie 2000.mkv": 81,
        "Market Street/Movies/Market Street Movie 03 - Voices in the Arcade.mkv": 74,
        "Market Street/Movies/The Runaway Tram Evolution (2019).mkv": 98,
    }
    for name, minutes in films.items():
        library(conn, root, [name], minutes=minutes)
    web = market_street()

    done = identify(paths, conn, web)

    rows = conn.execute(
        """SELECT f.path, t.name, t.kind FROM files f JOIN titles t ON t.id = f.title_id
           ORDER BY f.id"""
    ).fetchall()
    assert [(Path(row["path"]).name, row["name"]) for row in rows] == [
        (
            "01 - Market Street - The First Movie (1998).mkv",
            "Market Street: The First Movie - The Runaway Tram",
        ),
        ("Market Street - The Movie 2000.mkv", "Market Street: The Movie 2000"),
        ("Market Street Movie 03 - Voices in the Arcade.mkv", "Market Street 3: The Movie"),
        ("The Runaway Tram Evolution (2019).mkv", "Market Street: The Runaway Tram - Evolution"),
    ]
    assert {row["kind"] for row in rows} == {"movie"}
    assert done.unsure == 0


def test_a_film_tmdb_doesnt_list_isnt_its_series_film_of_the_year_before(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # TMDB has "First Light" of 2017 and not "The Long Way Home" of 2018, named much alike and
    # as long: the file waits for the owner, with the other as a guess.
    first = movie_details(7401, "Harbour Patrol the Movie: First Light", date(2017, 7, 15), 98)
    home = "Harbour Patrol/Movies/Harbour Patrol the Movie - The Long Way Home (2018).mkv"
    library(conn, root, [home], minutes=97)

    done = identify(paths, conn, internet(films={7401: first}))

    assert matched(conn) == {home: None}
    assert done.unsure == 1
    row = conn.execute("SELECT matched, guesses FROM files").fetchone()
    assert row["matched"] == "unsure"
    assert "First Light" in row["guesses"]


def test_films_kept_with_a_shows_specials_are_found(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    first = "Market Street: The First Movie - The Runaway Tram"
    films = {
        "Market Street - The First Movie (1998)": (75, first),
        "The Movie 2000": (81, "Market Street: The Movie 2000"),
        "Market Street 3 - The Movie (2000)": (74, "Market Street 3: The Movie"),  # no special 3
        "The Runaway Tram Evolution (2019)": (98, "Market Street: The Runaway Tram - Evolution"),
        "The Tram Returns": (75, "Market Street"),  # a special as long as a film
        "A Film of No Name (2001)": (75, None),
    }
    for name, (minutes, _) in films.items():
        library(conn, root, [f"Market Street/Specials/{name}.mkv"], minutes=minutes)

    identify(paths, conn, market_street())

    assert list(matched(conn).values()) == [title for _, title in films.values()]


@pytest.mark.parametrize(
    "name",
    [
        "Market Street 2",
        "Market Street - 02",
        "02",
        "2. A Film Of No Name",
        "Market Street Movie 02",
        "Market Street Movie 1 (2000)",  # the third is of 2000, the first of 1998
    ],
)
def test_a_numbered_film_in_a_librarys_folder_of_films_is_no_episode(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, name: str
):
    library(conn, root, [f"Movies/Market Street/{name}.mkv"], minutes=78)
    library(conn, root, ["Movies/Market Street/Market Street 5.mkv"], minutes=71)

    identify(paths, conn, market_street())

    assert set(matched(conn).values()) == {None}
    assert not any(file.alike for file in review.waiting(conn))  # each is a film of its own


def test_a_film_whose_name_ends_with_a_year_isnt_that_years_film(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # It's of 1999; the third is of 2000.
    library(conn, root, ["Movies/Market Street 2000.mkv"], minutes=81)

    identify(paths, conn, market_street())

    assert list(matched(conn).values()) == ["Market Street: The Movie 2000"]


def test_a_video_beside_its_film_may_be_anything(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    folder = "Movies/Market Street 3 - The Movie (2000)"
    film, other = f"{folder}/Market Street 3 - The Movie (2000).mkv", f"{folder}/In Three Acts.mkv"
    library(conn, root, [film, other], minutes=74)

    identify(paths, conn, market_street())

    assert matched(conn) == {film: "Market Street 3: The Movie", other: None}
    [file] = review.waiting(conn)
    assert file.guesses[0]["title"] == "Market Street 3: The Movie"


def test_a_film_ripped_from_a_disc_goes_by_its_folder_and_its_length(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    folder = "Movies/Market Street 3 - The Movie (2000)"
    titles = {"title_t00": 74, "title_t01": 12, "Market Street 3 - The Movie_t02": 5}
    for name, minutes in titles.items():
        library(conn, root, [f"{folder}/{name}.mkv"], minutes=minutes)

    identify(paths, conn, market_street())

    # A disc's trailers and extras are no copies of its film.
    assert matched(conn) == {
        f"{folder}/title_t00.mkv": "Market Street 3: The Movie",
        f"{folder}/title_t01.mkv": None,
        f"{folder}/Market Street 3 - The Movie_t02.mkv": None,
    }


def test_a_film_in_files_named_for_its_parts_is_one_film(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # No film is called "The Lamplighter's Secret - Part 1", so its parts are looked up as one.
    names = [f"Downloads/The Lamplighter's Secret - Part {part}.avi" for part in (1, 2)]
    library(conn, root, names, minutes=40)
    refusing = market_street()
    answer = cast("Callable[[Asked], object]", refusing.answers[f"GET {TMDB}/search/movie"])
    refusing.answers[f"GET {TMDB}/search/movie"] = lambda asked: (
        reply({}, status=400) if "Part" not in asked.query["query"] else answer(asked)
    )

    done = identify(paths, conn, refusing)

    assert "TMDB couldn't be asked" in str(done.note)
    assert matched(conn) == dict.fromkeys(names)

    done = identify(paths, conn, market_street())  # the next scan asks again

    assert matched(conn) == dict.fromkeys(names, "The Lamplighter's Secret")
    assert (done.unsure, done.note) == (0, None)


def test_a_film_in_files_only_numbered_is_the_one_its_folder_is_named_for(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    names = [f"Movies/Market Street 3 - The Movie (2000)/Part {part}.avi" for part in (1, 2)]
    library(conn, root, names, minutes=37)

    done = identify(paths, conn, market_street())

    assert matched(conn) == dict.fromkeys(names, "Market Street 3: The Movie")
    assert done.unsure == 0


def test_specials_are_found_by_their_own_names(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    where: dict[str, Spot] = {
        "Market Street/Specials/The Tram Returns.mkv": (0, 1),
        "Market Street/Specials/Market Street - The Keeper of Mirage Market.mkv": (0, 5),
        "Market Street/Specials/Street Party Special 1.mkv": (0, 6),
        "Market Street Specials/Market Street - Street Party Special II.mkv": (0, 7),
    }
    library(conn, root, list(where))

    done = identify(paths, conn, market_street())

    assert episodes(conn) == where
    assert done.unsure == 0


def test_specials_a_release_counts_otherwise_go_by_their_own_names(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # The release's third special has no name to go by: TMDB's third is another, and it waits.
    where = {
        "Market Street/Specials/01 - The Keeper of Mirage Market.mkv": (0, 5),
        "Market Street/Specials/02 - The Tram Returns.mkv": (0, 1),
        "Market Street/Specials/03.mkv": None,
        "Market Street/Market Street Special 04 - Street Party Special II.mkv": (0, 7),
    }
    library(conn, root, list(where))

    identify(paths, conn, market_street())

    assert episodes(conn) == where


@pytest.mark.parametrize(
    "names",
    [
        ("The Tram Returns - Part 1", "The Tram Returns - Part 2"),
        ("Market Street - The Tram Returns (1 of 2)", "Market Street - The Tram Returns (2 of 2)"),
        (
            "Market Street - S00E01 - The Tram Returns CD1",
            "Market Street - S00E01 - The Tram Returns CD2",
        ),
        (
            "Market Street - S00E01a - The Tram Returns",
            "Market Street - S00E01b - The Tram Returns",
        ),
    ],
)
def test_a_special_in_several_files_is_one_special(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, names: tuple[str, ...]
):
    library(conn, root, [f"Market Street/Specials/{name}.avi" for name in names], minutes=38)

    done = identify(paths, conn, market_street())

    assert list(episodes(conn).values()) == [(0, 1), (0, 1)]
    assert done.unsure == 0


def test_several_specials_in_one_file_are_all_of_them(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # TMDB has The Night of the Flood in three parts.
    where: dict[str, Spot] = {
        "Market Street/Specials/The Night of the Flood.mkv": (0, 2, 4),
        "Market Street/Season 00/Market Street - S00E06-E07.mkv": (0, 6, 7),
    }
    library(conn, root, list(where), minutes=69)

    done = identify(paths, conn, market_street())

    assert episodes(conn) == where
    assert done.unsure == 0


@pytest.mark.parametrize("folder", ["Market Street/Specials", "Downloads"])
def test_the_parts_of_a_story_are_its_specials(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, folder: str
):
    where: dict[str, Spot] = {
        f"{folder}/Market Street - The Night of the Flood! - Part {part}.mkv": (0, part + 1)
        for part in (1, 2, 3)
    }
    library(conn, root, list(where))

    done = identify(paths, conn, market_street())

    assert episodes(conn) == where
    assert done.unsure == 0


def test_a_video_no_film_is_called_as_can_be_a_shows_special(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    where = {
        "Downloads/Market Street - The Night of the Flood.mkv": (0, 2, 4),
        "Downloads/Market.Street.Street.Party.Special.II.2014.480p.WEB-DL.x264-GRP.mkv": (0, 7),
        "Market Street/Movies/The Keeper of Mirage Market.mkv": (0, 5),
        # A year it didn't air in, and an episode: neither is as long as this.
        "Downloads/Market Street - Street Party Special I (1999).mkv": None,
        "Downloads/Market Street - Challenge of the Bakers.mkv": None,
    }
    library(conn, root, list(where), minutes=69)

    identify(paths, conn, market_street())

    assert episodes(conn) == where


def _waiting(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, names: list[str], minutes: float = 24
) -> tuple[Identifier, list[review.Waiting]]:
    """These files, waiting for the owner under a name nothing is called ("MKST"), and the owner
    to choose for them."""
    library(conn, root, names, minutes)
    assert identify(paths, conn, market_street()).sure == 0
    return Identifier(paths, market_street(), now=lambda: NOW), review.waiting(conn)


def test_one_choice_for_a_folder_of_specials_places_each_by_its_own_name(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    names = ("The Keeper of Mirage Market", "The Tram Returns", "Two in the Studio")
    specials = [f"MKST/Specials/MKST - {name}.mkv" for name in names]
    owner, [first, *others] = _waiting(paths, conn, root, specials)

    assert first.alike == tuple(other.id for other in others)
    assert owner.choose(conn, first.id, MARKET, Kind.SPECIAL, also=first.alike) == 2
    assert list(episodes(conn).values()) == [(0, 5), (0, 1), None]  # its list has no studio


def test_a_one_off_chosen_for_a_special_leaves_the_others_waiting(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    specials = [f"MKST/Specials/MKST - {name}.mkv" for name in ("Der Laternenanzünder", "Party")]
    owner, [first, party] = _waiting(paths, conn, root, specials)

    assert owner.choose(conn, first.id, -7305, Kind.SPECIAL, also=first.alike) == 1
    assert [each.id for each in review.waiting(conn)] == [party.id]


def test_a_film_chosen_for_one_file_is_no_other_files(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # Numbered by the release, its films look like episodes of one show.
    films = [f"Downloads/MKST 0{number}.avi" for number in (1, 2)]
    owner, [first, second] = _waiting(paths, conn, root, films, minutes=75)

    assert first.alike == (second.id,)
    assert owner.choose(conn, first.id, -7301, Kind.MOVIE, also=first.alike) == 1
    assert [each.id for each in review.waiting(conn)] == [second.id]


def test_one_choice_for_a_film_in_two_files_is_for_both(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    parts = [f"Downloads/MKST der Film CD{number}.avi" for number in (1, 2)]
    owner, [first, second] = _waiting(paths, conn, root, parts, minutes=38)

    assert first.alike == (second.id,)
    assert owner.choose(conn, first.id, -7301, Kind.MOVIE, also=first.alike) == 2
    assert review.waiting(conn) == []


def test_the_owners_number_for_a_special_in_two_files_is_for_both(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    parts = [f"Downloads/MKST Special CD{number}.avi" for number in (1, 2)]
    owner, [first, second] = _waiting(paths, conn, root, parts)

    assert first.alike == (second.id,)
    assert owner.choose(conn, first.id, MARKET, Kind.SPECIAL, also=first.alike, episode=5) == 2
    assert list(episodes(conn).values()) == [(0, 5), (0, 5)]


def test_the_owners_choice_never_makes_copies_of_files_that_say_otherwise(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # One title at two numbers: one of them is named wrongly.
    names = [f"Downloads/MKST - 0{n} - Showdown in Lower Quay.mkv" for n in (5, 6)]
    owner, [first, second] = _waiting(paths, conn, root, names)

    assert owner.choose(conn, first.id, MARKET, Kind.EPISODE, also=first.alike) == 1
    assert list(episodes(conn).values()) == [(1, 5), None]
    assert [each.id for each in review.waiting(conn)] == [second.id]


def test_the_owners_match_goes_by_the_seasons_own_name_too(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    folders = ("Northern", "Outer Isles")  # one is of two of its seasons' names
    names = [f"MKST/{folder}/MKST - 05.mkv" for folder in folders]
    owner, [northern, outer] = _waiting(paths, conn, root, names)

    owner.choose(conn, outer.id, MARKET, Kind.EPISODE)
    with pytest.raises(UnplacedError) as which:
        owner.choose(conn, northern.id, MARKET, Kind.EPISODE)

    assert str(which.value) == "Which season is it? Market Street has seasons 1 to 5."
    assert list(episodes(conn).values()) == [None, (2, 5)]

    owner.choose(conn, northern.id, MARKET, Kind.EPISODE, season=3)

    assert list(episodes(conn).values()) == [(3, 5), (2, 5)]


def test_the_owners_season_is_where_a_folders_count_starts(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    names = [f"MKST/Northern/{number:03}.mkv" for number in (1, 41, 42, 119, 158)]
    owner, [first, *others] = _waiting(paths, conn, root, names)
    assert first.alike == tuple(other.id for other in others)

    assert owner.choose(conn, first.id, MARKET, Kind.EPISODE, also=first.alike, season=3) == 5

    assert list(episodes(conn).values()) == [(3, 1), (3, 41), (4, 1), (5, 26), (5, 65)]


def test_the_owners_number_is_in_the_season_its_folder_is_called_as(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    names = [f"MKST/{folder}/MKST - 99.mkv" for folder in ("Northern", "Outer Isles")]
    owner, [northern, outer] = _waiting(paths, conn, root, names)

    owner.choose(conn, outer.id, MARKET, Kind.EPISODE, episode=5)
    with pytest.raises(UnplacedError) as which:
        owner.choose(conn, northern.id, MARKET, Kind.EPISODE, episode=5)

    assert str(which.value) == "Which season is it? Market Street has seasons 1 to 5."
    assert list(episodes(conn).values()) == [None, (2, 5)]


def test_searching_for_a_waiting_file_reads_what_the_owner_types(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    owner, [file] = _waiting(paths, conn, root, ["Downloads/MKST 03.avi"], minutes=74)

    def first(text: str, kind: Kind | None = None) -> tuple[str, str]:
        [best, *_] = owner.search(conn, file.id, text, kind)
        return best.entry.title, best.entry.kind.value if best.entry.kind else ""

    assert first("Market Street") == ("Market Street", "series")
    assert first("Market Street 3", Kind.MOVIE) == ("Market Street 3: The Movie", "movie")
    assert first("market street the movie 2000", Kind.MOVIE) == (
        "Market Street: The Movie 2000",
        "movie",
    )
    # A season's own name finds its show.
    assert first("Market Street Outer Isles") == ("Market Street", "series")


def test_the_owners_match_goes_by_the_own_title_too(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    library(conn, root, ["Kids/tape 4 - S01E18 - Tar & Feathers.avi"])
    file_id = conn.execute("SELECT id FROM files").fetchone()["id"]
    owner = Identifier(paths, market_street(), now=lambda: NOW)

    owner.choose(conn, file_id, MARKET, Kind.EPISODE)

    assert list(episodes(conn).values()) == [(1, 19)]

    owner.choose(conn, file_id, MARKET, Kind.EPISODE, season=1, episode=18)

    assert list(episodes(conn).values()) == [(1, 18)]  # their word counts over the title


@pytest.mark.parametrize(
    "name",
    [
        "Showdown in Lower Quay - S01E05",
        "Showdown in Lower Quay 05",
        "Showdown in Lower Quay - Market Street S01E05",
        "Market Street - 05 - Showdown in Lower Quay",
        "MS - S01E05",
        "ms.s01e05.480p.dvdrip.xvid-grp",
    ],
)
def test_an_episode_called_by_its_title_or_in_short_is_its_folders_shows(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, name: str
):
    library(conn, root, [f"Market Street/Season 1/{name}.avi"])

    done = identify(paths, conn, market_street())

    assert list(episodes(conn).values()) == [(1, 5)]
    assert done.unsure == 0


def test_a_season_of_files_called_by_their_titles_lands_by_them(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # The release leaves out TMDB's eighteenth, and has most in another language.
    folder = "Market Street/Season 1"
    where: dict[str, Spot | None] = {
        f"{folder}/Der Riesenkran - S01E17.avi": None,  # the one left out may be before it
        f"{folder}/Tar & Feathers - S01E18.avi": (1, 19),
        f"{folder}/Das Gespenst - S01E19.avi": (1, 20),
    }
    library(conn, root, list(where))

    identify(paths, conn, market_street())

    assert episodes(conn) == where


def test_what_a_seasons_folder_holds_is_offered_as_its_shows(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    library(conn, root, ["Market Street/Season 1/Elsewhere - S01E05.avi"])

    done = identify(paths, conn, market_street())

    assert done.sure == 0  # its folder may be wrong, and nothing else says what it is
    [file] = review.waiting(conn)
    assert [guess["title"] for guess in file.guesses] == ["Market Street"]


@pytest.mark.parametrize(
    ("name", "minutes", "special"),
    [("The Tram Returns", 75, 1), ("Market Street - Marta - The Midnight Baker", 8, 8)],
)
def test_a_special_beside_its_shows_files_is_found_however_long_it_is(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, name: str, minutes: float, special: int
):
    library(conn, root, [f"Market Street/{name}.avi"], minutes=minutes)

    identify(paths, conn, market_street())

    assert list(episodes(conn).values()) == [(0, special)]


def test_files_windows_numbered_are_its_seasons_in_that_order(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    names = [
        f"Market Street/Season {s}/Market Street ({n}).avi" for s in (1, 2) for n in (1, 2, 30)
    ]
    library(conn, root, names)

    identify(paths, conn, market_street())

    assert list(episodes(conn).values()) == [(1, 1), (1, 2), (1, 30), (2, 1), (2, 2), (2, 30)]


def test_a_folder_for_each_disc_of_a_season_says_no_episodes_number(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    where: dict[str, Spot | None] = {
        "Market Street/Season 1/Disc 1/Market Street S01E01.avi": (1, 1),
        "Market Street/Season 1/Disc 2/Market Street S01E05.avi": (1, 5),
        "Market Street/Season 1/Disc 3/Barges and the Beach.avi": (1, 18),
        "Market Street/Season 2/Disc 1/01.avi": None,  # each disc's may count from 1 again
        "Market Street/Season 2/Disc 2/01.avi": None,
    }
    library(conn, root, list(where))

    identify(paths, conn, market_street())

    assert episodes(conn) == where


def test_folders_of_one_name_in_two_shows_are_each_its_shows(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    where = {
        "Market Street/First Season/05 - Showdown in Lower Quay.avi": "Market Street",
        "Market Street/Staffel 2/01 - Harbour Party Panic.avi": "Market Street",
        "Quiet Hours/First Season/01.avi": "Quiet Hours",
        "Quiet Hours/Staffel 1/02.avi": "Quiet Hours",
    }
    library(conn, root, list(where))

    identify(paths, conn, market_street())

    assert matched(conn) == where
