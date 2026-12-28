"""Videos called by a title of their own, with only the folder they're in, or a show's name before
it, to say which show's they are."""

import sqlite3
from datetime import date
from pathlib import Path

import pytest

from maku import review
from maku.config import DataPaths
from tests.services import internet, market_street, with_key
from tests.shelf import identify, library
from tests.tmdb_data import tv_details

# A show with a special every Christmas, two of them called so.
FOG_BOUND = tv_details(
    4111,
    "Fog Bound",
    (6,),
    first_aired=date(2015, 3, 1),
    specials=3,
    special_dates=(date(2015, 12, 24), date(2016, 12, 24), date(2018, 12, 24)),
    titles={
        (0, 1): "Christmas Special",
        (0, 2): "Christmas Special",
        (0, 3): "The Long Night",
    },
    minutes=30,
)
# Another show, called as a special of one might be.
SIGNAL = tv_details(4112, "Signal", (8,), first_aired=date(2016, 5, 1), specials=1, minutes=30)


@pytest.fixture
def root(paths: DataPaths, tmp_path: Path) -> Path:
    with_key(paths)
    return tmp_path / "Videos"


type Spot = tuple[str, int, int]  # the show, and the season and number in it


def placed(conn: sqlite3.Connection) -> dict[str, Spot | None]:
    """Where each video sits, by its path in the library without its ending; None for a waiting
    one."""
    rows = conn.execute(
        """SELECT f.path, f.season, f.episode, t.name FROM files f
           LEFT JOIN titles t ON t.id = f.title_id AND f.matched = 'sure'"""
    ).fetchall()
    return {
        Path(row["path"]).with_suffix("").as_posix().split("/Videos/", 1)[1]: (
            (row["name"], row["season"], row["episode"]) if row["name"] else None
        )
        for row in rows
    }


@pytest.mark.parametrize("minutes", [5, 30, 75])
@pytest.mark.parametrize(
    ("name", "special"),
    [
        ("Quiet Hours (2015)/Christmas Special", 1),
        ("Quiet Hours (2015)/Christmas Special (2015)", 1),
        ("Quiet Hours (2015)/2015 Christmas Special", 1),
        ("Quiet Hours (2015)/The Night Train Special", 2),
        ("Quiet Hours (2015)/The Night Train (2016)", 2),
        ("Quiet Hours (2015)/The Night Train (TV Special) (2016)", 2),
        ("Quiet Hours (2015)/TV Special - The Night Train", 2),
        ("Quiet Hours (2015)/Quiet Hours (2015) - The Night Train", 2),
        ("Quiet Hours (2015)/Quiet Hours (2015) - Christmas Special", 1),
        ("Quiet Hours (2015)/Specials/Quiet Hours (2015) - The Night Train", 2),
        ("Downloads/Quiet Hours (2015) - The Night Train", 2),
        ("Downloads/Quiet Hours - The Night Train (2016) (TV Special)", 2),
        ("Downloads/Quiet Hours - The Night Train (Special)", 2),
        ("Downloads/Quiet Hours TV Special - The Night Train", 2),
        ("Downloads/Quiet.Hours.The.Night.Train.Special.720p.HDTV.x264-GRP", 2),
        ("Downloads/Quiet.Hours.2015.Christmas.Special.720p.HDTV.x264-GRP", 1),
    ],
)
def test_a_special_called_by_its_own_name_is_its_shows(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, name: str, special: int, minutes: float
):
    library(conn, root, [f"{name}.mkv"], minutes=minutes)

    done = identify(paths, conn, internet())

    assert placed(conn) == {name: ("Quiet Hours", 0, special)}
    assert done.unsure == 0


@pytest.mark.parametrize(
    ("name", "at"),
    [
        ("Market Street (1997)/Market Street (1997) - Challenge of the Bakers", (1, 4)),
        ("Downloads/Market Street (1997) - Challenge of the Bakers", (1, 4)),
        ("Market Street/Street Party Special 2", (0, 7)),
        ("Market Street/Market Street Street Party Special 2", (0, 7)),
    ],
)
def test_so_is_an_episode_and_a_special_whose_name_has_a_number(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, name: str, at: tuple[int, int]
):
    library(conn, root, [f"{name}.mkv"])

    identify(paths, conn, market_street())

    assert placed(conn) == {name: ("Market Street", *at)}


def test_the_parts_of_a_special_called_by_its_own_name_are_that_special(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    folder = "Quiet Hours (2015)"
    names = [f"{folder}/The Night Train Special - Part {part}" for part in (1, 2)]
    names += [f"{folder}/Christmas Special Part {part}" for part in (1, 2)]
    library(conn, root, [f"{name}.mkv" for name in names], minutes=20)

    identify(paths, conn, internet())

    spots = [("Quiet Hours", 0, 2)] * 2 + [("Quiet Hours", 0, 1)] * 2
    assert placed(conn) == dict(zip(names, spots, strict=True))


def test_specials_of_one_name_are_each_its_own_shows_and_years(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    where: dict[str, Spot | None] = {
        "Quiet Hours/Christmas Special": ("Quiet Hours", 0, 1),
        "Fog Bound/Christmas Special (2015)": ("Fog Bound", 0, 1),
        "Fog Bound/Christmas Special (2016)": ("Fog Bound", 0, 2),
        "Fog Bound/Christmas Special (2018)": None,  # listed by another name: which, it may be
        "Fog Bound/The Long Night Special (2018)": ("Fog Bound", 0, 3),
    }
    library(conn, root, [f"{name}.mkv" for name in where], minutes=30)

    identify(paths, conn, internet(shows={4111: FOG_BOUND}))

    assert placed(conn) == where


def test_the_year_of_a_folder_says_which_show_its_files_are_of(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    shows = {
        number: tv_details(
            number,
            "Ember Court",
            (6,),
            first_aired=date(year, 3, 1),
            titles={(1, 2): "The Frost Fair"},
            minutes=30,
        )
        for number, year in ((4113, 1985), (4114, 2019))
    }
    library(conn, root, ["Ember Court (2019)/The Frost Fair.mkv"], minutes=30)

    identify(paths, conn, internet(shows=shows))

    row = conn.execute("SELECT f.season, f.episode, t.tmdb_id FROM files f, titles t").fetchone()
    assert tuple(row) == (1, 2, 4114)


@pytest.mark.parametrize(
    "name",
    [
        "Christmas Special (2016)",  # TMDB calls only 2015's so
        "The Harbour Fair Special",
        "Harbour Fair Special 2",
        "QH Special 2",  # the release's count of them, as in "Quiet Hours Special 2"
        "Zebra Crossing",
        "Quiet Hours (2015) - Zebra Crossing",
    ],
)
def test_one_its_show_doesnt_list_waits_with_the_show_as_the_guess(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, name: str
):
    library(conn, root, [f"Quiet Hours (2015)/{name}.mkv"], minutes=30)

    assert identify(paths, conn, internet()).sure == 0

    [file] = review.waiting(conn)
    assert [guess["title"] for guess in file.guesses] == ["Quiet Hours"]


def test_a_special_in_a_shows_folder_isnt_surely_another_shows(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    library(conn, root, ["Quiet Hours (2015)/Signal Special (2016).mkv"], minutes=30)

    assert identify(paths, conn, internet(shows={4112: SIGNAL})).sure == 0

    [file] = review.waiting(conn)
    assert [guess["title"] for guess in file.guesses] == ["Quiet Hours", "Signal"]


def test_a_film_in_a_shows_folder_is_offered_the_films_first(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    library(conn, root, ["Quiet Hours (2015)/Northern Lights (1950).mkv"], minutes=80)

    assert identify(paths, conn, internet()).sure == 0

    [file] = review.waiting(conn)
    assert [guess["title"] for guess in file.guesses] == ["Northern Lights", "Quiet Hours"]
    assert file.guesses[1]["reasons"] == ["It's in this series' folder"]
