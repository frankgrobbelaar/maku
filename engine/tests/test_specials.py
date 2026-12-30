"""A special that's a title of its own. TMDB lists one among its films and has no word for it, so
Maku calls a film a special when it's kept as one: found among a series' specials, or filed
among the library's. It's shown with the specials and filed among them, never among the films.

Quiet Hours: Fog Bound (7301) is one: TMDB's film, named for the series Quiet Hours, whose own
list of specials doesn't name it."""

import sqlite3
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from maku import review, search, titles, watched
from maku.config import DataPaths
from maku.core.catalog import entry_id
from maku.core.names import Kind
from maku.identify import Identifier
from maku.tidy import Reviewed, apply, propose
from tests.fake_web import FakeWeb
from tests.services import internet, with_key
from tests.shelf import NOW, identify, library
from tests.tmdb_data import movie_details

FOG_BOUND = movie_details(7301, "Quiet Hours: Fog Bound", date(2017, 12, 20), 30)
EPISODE = "TV/Quiet Hours/Quiet Hours - 01.mkv"
AS_A_SPECIAL = "TV/Quiet Hours/Specials/Fog Bound.mkv"  # kept as one of its series' specials
FILED = "Quiet Hours - Fog Bound (2017)"


@pytest.fixture
def root(paths: DataPaths, tmp_path: Path) -> Path:
    with_key(paths)
    return tmp_path / "Videos"


def tmdb() -> FakeWeb:
    """TMDB with the film Quiet Hours: Fog Bound as well."""
    return internet(films={7301: FOG_BOUND})


def video(conn: sqlite3.Connection, name: str) -> int:
    """The id of the library's video with this file name."""
    [found] = [
        row["id"]
        for row in conn.execute("SELECT id, path FROM files WHERE gone_at IS NULL")
        if Path(row["path"]).name == name
    ]
    return found


def choosing(paths: DataPaths) -> Identifier:
    """What makes the owner's choices on "Which title is this?"."""
    return Identifier(paths, tmdb(), now=lambda: NOW)


def tidied(conn: sqlite3.Connection, root: Path) -> dict[str, str]:
    """Tidy up's proposal applied as it stands: where each file it moved went, by the name the
    file had."""
    changes = propose(conn, day=NOW.date()).changes
    seen = [Reviewed(str(p.change.source), p.change.kind, str(p.change.target)) for p in changes]
    apply(conn, seen, now=NOW)
    return {p.change.source.name: str(p.change.target.relative_to(root)) for p in changes}


def called(conn: sqlite3.Connection) -> dict[str, tuple[str, bool]]:
    """What each of the library's titles is called, and whether it's one video, by its name."""
    return {each.name: (each.kind.value, each.film) for each in titles.titles(conn, NOW.date())}


@pytest.mark.parametrize(
    "kept",
    [
        "TV/Quiet Hours/Quiet Hours - Special 05 - Fog Bound.mkv",
        "TV/Quiet Hours/Specials/Fog Bound.mkv",
        "TV/Quiet Hours/Season 00/Quiet Hours - S00E05 - Fog Bound.mkv",
    ],
)
def test_a_film_found_as_one_of_a_series_specials_is_called_a_special(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, kept: str
):
    library(conn, root, [EPISODE, kept], minutes=30)

    identify(paths, conn, tmdb())

    assert called(conn) == {
        "Quiet Hours": ("series", False),
        "Quiet Hours: Fog Bound": ("special", True),
    }


@pytest.mark.parametrize(
    "kept",
    [
        f"Movies/{FILED}/{FILED}.mkv",
        "Downloads/Quiet.Hours.Fog.Bound.2017.1080p.WEB.x264.mkv",
    ],
)
def test_the_same_film_kept_as_a_film_is_a_movie(
    paths: DataPaths, conn: sqlite3.Connection, root: Path, kept: str
):
    library(conn, root, [EPISODE, kept], minutes=30)

    identify(paths, conn, tmdb())

    assert called(conn)["Quiet Hours: Fog Bound"] == ("movie", True)


def test_a_special_filed_among_the_librarys_specials_is_one_when_its_read_again(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # As Maku files one: new records, or a library added again, find it a special as before.
    library(conn, root, [f"Specials/{FILED}/{FILED}.mkv"], minutes=30)

    identify(paths, conn, tmdb())

    assert called(conn) == {"Quiet Hours: Fog Bound": ("special", True)}
    assert propose(conn, day=NOW.date()).changes == ()  # and it's where it belongs


def test_a_film_matched_before_maku_told_specials_apart_is_told_by_the_next_scan(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # An older Maku's records, as the update leaves them (migration 6): the film is a movie, and
    # its file, still kept among its series' specials, is to be looked up again.
    library(conn, root, [EPISODE, AS_A_SPECIAL], minutes=30)
    identify(paths, conn, tmdb())
    with conn:
        conn.execute("UPDATE titles SET special = 0")
        conn.execute("UPDATE files SET identified_at = NULL WHERE path LIKE '%Fog Bound.mkv'")
    assert called(conn)["Quiet Hours: Fog Bound"] == ("movie", True)

    identify(paths, conn, tmdb())  # the next scan

    assert called(conn)["Quiet Hours: Fog Bound"] == ("special", True)
    assert tidied(conn, root)["Fog Bound.mkv"] == rf"Specials\{FILED}\{FILED}.mkv"


def test_a_special_is_filed_among_the_specials_not_the_films(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    library(conn, root, [EPISODE, "TV/Quiet Hours/Specials/Fog Bound.mkv"], minutes=30)
    (root / "TV/Quiet Hours/Specials/Fog Bound.en.srt").write_text("subtitles", "utf-8")
    identify(paths, conn, tmdb())

    moved = tidied(conn, root)

    assert moved["Fog Bound.mkv"] == rf"Specials\{FILED}\{FILED}.mkv"
    assert moved["Fog Bound.en.srt"] == rf"Specials\{FILED}\{FILED}.en.srt"
    assert (root / "Specials" / FILED / f"{FILED}.mkv").is_file()
    assert not (root / "TV/Quiet Hours/Specials").exists()  # emptied, it went
    assert propose(conn, day=NOW.date()).changes == ()


def test_a_film_stays_among_the_films(paths: DataPaths, conn: sqlite3.Connection, root: Path):
    library(conn, root, ["Downloads/Quiet.Hours.Fog.Bound.2017.1080p.WEB.x264.mkv"], minutes=30)
    identify(paths, conn, tmdb())

    moved = tidied(conn, root)

    assert list(moved.values()) == [rf"Movies\{FILED}\{FILED}.mkv"]


FOG_FILM = entry_id("movie", 7301)


def test_the_owner_can_call_a_film_a_special(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # "It is a: Special or extra" on "Which title is this?", of a film Maku took for a movie.
    library(conn, root, [f"Movies/{FILED}/{FILED}.mkv"], minutes=30)
    identify(paths, conn, tmdb())
    its = video(conn, f"{FILED}.mkv")

    choosing(paths).choose(conn, its, FOG_FILM, Kind.SPECIAL)

    assert called(conn) == {"Quiet Hours: Fog Bound": ("special", True)}
    placed = conn.execute("SELECT season, episode, pinned FROM files WHERE id = ?", (its,))
    assert tuple(placed.fetchone()) == (None, None, 1)  # the whole of it, as a film's file is
    assert tidied(conn, root) == {f"{FILED}.mkv": rf"Specials\{FILED}\{FILED}.mkv"}


def test_the_owner_can_call_a_special_a_movie(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    library(conn, root, [EPISODE, AS_A_SPECIAL], minutes=30)
    identify(paths, conn, tmdb())

    choosing(paths).choose(conn, video(conn, "Fog Bound.mkv"), FOG_FILM, Kind.MOVIE)

    assert called(conn)["Quiet Hours: Fog Bound"] == ("movie", True)
    assert tidied(conn, root)["Fog Bound.mkv"] == rf"Movies\{FILED}\{FILED}.mkv"


def test_which_title_is_this_opens_on_what_a_video_is_called(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    library(conn, root, [EPISODE, AS_A_SPECIAL, "Movies/Northern Lights (2004).mkv"], minutes=30)
    identify(paths, conn, tmdb())
    tidied(conn, root)  # where it's filed, its name alone reads as a film's

    [special] = review.of_file(conn, video(conn, f"{FILED}.mkv"))
    [film] = review.of_file(conn, video(conn, "Northern Lights (2004).mkv"))

    assert (special.parsed.kind, film.parsed.kind) == (Kind.SPECIAL, Kind.MOVIE)


def test_another_copy_matched_to_a_special_as_a_film_leaves_it_a_special(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    library(conn, root, [EPISODE, AS_A_SPECIAL, "Downloads/fb-1080.mkv"], minutes=30)
    identify(paths, conn, tmdb())

    choosing(paths).choose(conn, video(conn, "fb-1080.mkv"), FOG_FILM, Kind.MOVIE)

    assert called(conn)["Quiet Hours: Fog Bound"] == ("special", True)


def test_a_special_matched_by_hand_from_the_librarys_specials_is_one(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # Filed among the specials under a name TMDB doesn't find it by: the owner says which film.
    library(conn, root, ["Specials/Fog (2017)/Fog (2017).mkv"], minutes=30)
    identify(paths, conn, tmdb())

    choosing(paths).choose(conn, video(conn, "Fog (2017).mkv"), FOG_FILM, Kind.MOVIE)

    assert called(conn) == {"Quiet Hours: Fog Bound": ("special", True)}


def test_a_films_extra_matched_to_it_leaves_it_a_movie(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # "Special or extra" is what the screen calls an extra too: a film's trailer isn't a special.
    film = "Movies/Starfall (2008)/Starfall (2008).mkv"
    library(conn, root, [film, "Movies/Starfall (2008)/Extras/Starfall Trailer.mkv"], minutes=3)
    identify(paths, conn, tmdb())
    extra = video(conn, "Starfall Trailer.mkv")

    choosing(paths).choose(conn, extra, entry_id("movie", 7101), Kind.SPECIAL)

    assert called(conn)["Starfall"] == ("movie", True)


def test_a_special_matched_whole_to_another_film_is_still_a_special(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    library(conn, root, [EPISODE, AS_A_SPECIAL], minutes=30)
    identify(paths, conn, tmdb())
    tidied(conn, root)
    its = video(conn, f"{FILED}.mkv")
    [title] = [each.id for each in titles.titles(conn, NOW.date()) if each.film]
    [shown] = review.of_title(conn, title)

    choosing(paths).rematch(conn, title, its, entry_id("movie", 7201), shown.parsed.kind)

    assert called(conn)["The Lantern Keeper"] == ("special", True)


def test_search_and_continue_watching_call_a_special_what_it_is(
    paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    library(conn, root, [EPISODE, AS_A_SPECIAL], minutes=30)
    identify(paths, conn, tmdb())
    watched.note(conn, video(conn, "Fog Bound.mkv"), 600, 1800, NOW.isoformat())

    [found] = search.search(conn, "fog bound", NOW.date()).titles
    [going] = watched.continuing(conn)

    assert (found.name, found.kind.value) == ("Quiet Hours: Fog Bound", "special")
    assert (going.title, going.kind.value, going.film) == (
        "Quiet Hours: Fog Bound",
        "special",
        True,
    )


def test_the_api_calls_a_special_what_it_is(
    client: TestClient, paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    library(conn, root, [EPISODE, AS_A_SPECIAL], minutes=30)
    identify(paths, conn, tmdb())
    watched.note(conn, video(conn, "Fog Bound.mkv"), 600, 1800, NOW.isoformat())

    listed = {each["name"]: (each["kind"], each["film"]) for each in client.get("/titles").json()}
    [alone] = [f for f in client.get("/franchises").json() if f["name"] == "Quiet Hours: Fog Bound"]
    [going] = client.get("/continue").json()

    assert listed == {
        "Quiet Hours": ("series", False),
        "Quiet Hours: Fog Bound": ("special", True),
    }
    assert alone["kinds"] == {"series": 0, "movie": 0, "special": 1}
    assert (going["kind"], going["film"]) == ("special", True)
