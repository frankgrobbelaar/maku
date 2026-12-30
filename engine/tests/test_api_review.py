"""Files waiting for a match: TMDB searched, the owner's choice, pinned, and "not a series or
film"."""

import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import cast

import pytest
from fastapi.testclient import TestClient

from maku import titles
from maku.config import DataPaths
from maku.tmdb import API as TMDB
from tests.fake_web import FakeWeb
from tests.services import MARKET, NAMESAKES, internet, market_street, tmdb_show, with_key
from tests.shelf import identify, library
from tests.tmdb_data import tv_details


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / "Videos"


@pytest.fixture
def waiting(paths: DataPaths, conn: sqlite3.Connection, root: Path, web: FakeWeb) -> FakeWeb:
    """Four [subs] episodes in Downloads that Maku couldn't name, as on the design's board."""
    with_key(paths)
    library(conn, root, [f"Downloads/[subs] ep0{n} final.mkv" for n in (3, 4, 5, 6)])
    identify(paths, conn, internet())
    web.answers.update(internet().answers)
    return web


def test_the_files_maku_couldnt_name_wait_with_their_facts(client: TestClient, waiting: FakeWeb):
    found = client.get("/review").json()

    assert [f["episode"] for f in found] == [3, 4, 5, 6]
    first = found[0]
    assert (first["group"], first["kind"], first["height"], first["codec"]) == (
        "subs",
        "episode",
        540,
        "hevc",
    )
    assert first["audio"] == ["jpn"]
    assert len(first["alike"]) == 3  # the other [subs] files beside it


def test_searching_tmdb_scores_its_shows_and_films_against_the_file(
    client: TestClient, waiting: FakeWeb
):
    [first, *_] = client.get("/review").json()

    found = client.get(f"/review/{first['id']}/search", params={"q": "Glass Orchard"}).json()

    assert (found[0]["entryId"], found[0]["title"], found[0]["kind"]) == (
        4102,
        "Glass Orchard",
        "series",
    )
    assert found[0]["cover"] == "/poster-4102.jpg"
    assert 0 <= found[0]["confidence"] <= 100


def test_searching_by_a_name_tmdb_knows_in_another_language_finds_it(
    client: TestClient, waiting: FakeWeb
):
    [first, *_] = client.get("/review").json()

    found = client.get(f"/review/{first['id']}/search", params={"q": "La Ligne du Port"}).json()

    assert found[0]["title"] == "The Harbour Line"
    assert found[0]["reasons"][0] == "Title matches"


def test_a_year_typed_after_the_name_finds_that_years_film(
    client: TestClient, paths: DataPaths, conn: sqlite3.Connection, root: Path, web: FakeWeb
):
    # Seven films called Northern Lights: the 1962 one is TMDB's sixth, past the five Maku reads.
    with_key(paths)
    library(conn, root, ["Movies/Northern Lights.mkv"], minutes=110)
    identify(paths, conn, internet(films=NAMESAKES))
    web.answers.update(internet(films=NAMESAKES).answers)
    [found] = client.get("/review").json()

    for typed in ("Northern Lights 1962", "Northern Lights (1962)"):
        guesses = client.get(f"/review/{found['id']}/search", params={"q": typed}).json()

        assert (guesses[0]["entryId"], guesses[0]["year"]) == (-7208, 1962)


def test_a_discs_film_is_scored_as_a_film_when_the_owner_searches(
    client: TestClient, paths: DataPaths, conn: sqlite3.Connection, root: Path, web: FakeWeb
):
    with_key(paths)
    library(conn, root, ["Burnt/NORTHERN_LIGHTS/VIDEO_TS/VTS_01_1.VOB"], minutes=97)
    identify(paths, conn, internet())
    web.answers.update(internet().answers)
    [found] = client.get("/review").json()

    guesses = client.get(f"/review/{found['id']}/search", params={"q": "Northern Lights"}).json()

    assert guesses[0]["title"] == "Northern Lights"
    assert "A film, like the file" in guesses[0]["reasons"]


def test_a_search_takes_the_file_for_what_the_owner_says_it_is(
    client: TestClient, paths: DataPaths, conn: sqlite3.Connection, root: Path, web: FakeWeb
):
    library(conn, root, ["Downloads/MKST 03.avi"], minutes=74)
    identify(with_key(paths), conn, market_street())
    web.answers.update(market_street().answers)
    [file] = client.get("/review").json()

    def found(**said: str) -> list[str]:
        asked = {"q": "Market Street", **said}
        guesses = client.get(f"/review/{file['id']}/search", params=asked).json()
        return [guess["kind"] for guess in guesses]

    assert found()[0] == "series"  # its name reads as an episode's
    assert found(kind="movie")[:4] == ["movie"] * 4  # every film TMDB finds by the name


def test_without_a_key_a_search_says_what_maku_needs(
    client: TestClient, waiting: FakeWeb, paths: DataPaths
):
    (paths.root / "credentials.json").unlink()
    [first, *_] = client.get("/review").json()

    answer = client.get(f"/review/{first['id']}/search", params={"q": "Glass Orchard"})

    assert answer.status_code == 409
    assert answer.json()["detail"].startswith("Maku needs your TMDB key")


def test_the_owners_choice_places_the_files_and_sticks(
    client: TestClient, waiting: FakeWeb, paths: DataPaths, conn: sqlite3.Connection
):
    [first, *_] = client.get("/review").json()

    answer = client.post(
        f"/review/{first['id']}", json={"entryId": 4102, "kind": "episode", "also": first["alike"]}
    )

    assert answer.json()["placed"] == 4
    rows = conn.execute(
        "SELECT episode, season, matched, pinned FROM files ORDER BY episode"
    ).fetchall()
    assert [tuple(row) for row in rows] == [(n, 1, "sure", 1) for n in (3, 4, 5, 6)]
    assert client.get("/review").json() == []

    identify(paths, conn, internet())  # a rescan
    assert conn.execute("SELECT COUNT(*) FROM files WHERE pinned = 1").fetchone()[0] == 4


def test_a_choice_maku_cant_place_asks_which_episode(
    client: TestClient, paths: DataPaths, conn: sqlite3.Connection, root: Path, web: FakeWeb
):
    with_key(paths)
    library(conn, root, ["Burnt/ORCHARD_DISC2/VIDEO_TS/VTS_01_1.VOB"])
    identify(paths, conn, internet())
    web.answers.update(internet().answers)
    [found] = client.get("/review").json()

    answer = client.post(f"/review/{found['id']}", json={"entryId": 4102, "kind": "episode"})

    assert answer.status_code == 422
    assert answer.json()["detail"].startswith("Which episode is it?")
    assert len(client.get("/review").json()) == 1

    answer = client.post(
        f"/review/{found['id']}", json={"entryId": 4102, "kind": "episode", "episode": 15}
    )

    assert answer.json()["placed"] == 1
    row = conn.execute("SELECT season, episode, pinned FROM files").fetchone()
    assert tuple(row) == (2, 3, 1)


def test_a_film_chosen_for_a_file_is_its_own_title(
    client: TestClient, paths: DataPaths, conn: sqlite3.Connection, root: Path, web: FakeWeb
):
    with_key(paths)
    library(conn, root, ["Burnt/NORTHERN_LIGHTS/VIDEO_TS/VTS_01_1.VOB"], minutes=97)
    identify(paths, conn, internet())
    web.answers.update(internet().answers)
    [found] = client.get("/review").json()

    answer = client.post(f"/review/{found['id']}", json={"entryId": -7202, "kind": "movie"})

    assert answer.json()["placed"] == 1
    assert client.get(f"/titles/{answer.json()['titleId']}").json()["name"] == "Northern Lights"


def test_the_owner_gives_the_season_with_the_episode(
    client: TestClient, waiting: FakeWeb, conn: sqlite3.Connection
):
    [first, *_] = client.get("/review").json()
    choice = {"entryId": 4101, "kind": "episode", "episode": 8}

    unsure = client.post(f"/review/{first['id']}", json={**choice, "season": 0})
    answer = client.post(f"/review/{first['id']}", json={**choice, "season": 2})

    assert unsure.status_code == 422  # season 0 holds the specials: a special says so
    assert answer.json()["placed"] == 1
    row = conn.execute("SELECT season, episode FROM files WHERE id = ?", (first["id"],)).fetchone()
    assert tuple(row) == (2, 8)


def test_a_titles_new_match_takes_the_season_given_for_the_file_shown_alone(
    client: TestClient, paths: DataPaths, conn: sqlite3.Connection, root: Path, web: FakeWeb
):
    with_key(paths)
    library(conn, root, [f"Orchard/Glass Orchard - S01E0{n}.mkv" for n in (1, 2)], 45)
    identify(paths, conn, internet())
    web.answers.update(internet().answers)
    [orchard] = [row[0] for row in conn.execute("SELECT id FROM titles")]
    [first] = client.get("/review", params={"title": orchard}).json()

    client.post(
        f"/review/{first['id']}",
        json={"entryId": 4101, "kind": "episode", "title": orchard, "season": 2, "episode": 1},
    )

    rows = conn.execute("SELECT path, season, episode FROM files ORDER BY path")
    assert [(Path(row[0]).name, row[1], row[2]) for row in rows] == [
        ("Glass Orchard - S01E01.mkv", 2, 1),
        ("Glass Orchard - S01E02.mkv", 1, 2),  # the rest of the title by their names, as before
    ]


def test_a_titles_match_changes_for_all_its_files_at_once(
    client: TestClient, paths: DataPaths, conn: sqlite3.Connection, root: Path, web: FakeWeb
):
    with_key(paths)
    library(conn, root, [f"Harbour/The Harbour Line - S01E0{n}.mkv" for n in (1, 2, 3)], 45)
    identify(paths, conn, internet())
    web.answers.update(internet().answers)
    [harbour] = [row[0] for row in conn.execute("SELECT id FROM titles")]

    [first] = client.get("/review", params={"title": harbour}).json()
    answer = client.post(
        f"/review/{first['id']}", json={"entryId": 4102, "kind": "episode", "title": harbour}
    )

    assert (first["episode"], len(first["alike"]), first["guesses"][0]["title"]) == (
        1,
        2,
        "The Harbour Line",
    )
    assert (answer.json()["placed"], answer.json()["waiting"]) == (3, 0)
    moved_to = answer.json()["titleId"]
    rows = conn.execute("SELECT title_id, season, episode, pinned FROM files ORDER BY episode")
    assert [tuple(row) for row in rows] == [(moved_to, 1, n, 1) for n in (1, 2, 3)]
    assert client.get(f"/titles/{moved_to}").json()["name"] == "Glass Orchard"
    assert client.get("/review", params={"title": harbour}).json() == []


def test_not_a_series_or_film_is_left_out_for_good(
    client: TestClient, waiting: FakeWeb, conn: sqlite3.Connection
):
    [first, *_] = client.get("/review").json()

    assert client.post(f"/review/{first['id']}/ignore").status_code == 204

    assert len(client.get("/review").json()) == 3
    row = conn.execute("SELECT matched, pinned FROM files WHERE id = ?", (first["id"],)).fetchone()
    assert tuple(row) == ("ignored", 1)


def test_whats_set_aside_is_listed_and_can_wait_for_a_match_again(
    client: TestClient, waiting: FakeWeb, conn: sqlite3.Connection
):
    [first, *_] = client.get("/review").json()
    client.post(f"/review/{first['id']}/ignore")

    [listed] = client.get("/review/ignored").json()
    assert (listed["id"], listed["path"], listed["size"]) == (
        first["id"],
        first["path"],
        first["size"],
    )
    assert client.delete(f"/review/{first['id']}/ignore").status_code == 204

    assert client.get("/review/ignored").json() == []
    assert first["id"] in [f["id"] for f in client.get("/review").json()]
    row = conn.execute(
        "SELECT matched, pinned, identified_at FROM files WHERE id = ?", (first["id"],)
    ).fetchone()
    assert tuple(row) == ("none", 0, None)  # looked up afresh at the next scan


def test_offline_a_choice_changes_nothing_and_says_so(
    client: TestClient, waiting: FakeWeb, conn: sqlite3.Connection
):
    [first, *_] = client.get("/review").json()
    waiting.offline = True

    answer = client.post(f"/review/{first['id']}", json={"entryId": 4102})

    assert answer.status_code == 503
    assert answer.json()["detail"].endswith("Nothing was changed; try again in a moment.")
    assert conn.execute("SELECT COUNT(*) FROM files WHERE pinned = 1").fetchone()[0] == 0


def test_a_show_tmdb_no_longer_has_changes_nothing_and_says_so(
    client: TestClient, waiting: FakeWeb, conn: sqlite3.Connection
):
    [first, *_] = client.get("/review").json()

    answer = client.post(f"/review/{first['id']}", json={"entryId": 999999})

    assert (answer.status_code, answer.json()["detail"]) == (
        404,
        "TMDB no longer has that show or film.",
    )


def test_a_titles_specials_keep_their_kind_and_files_that_dont_fit_wait(
    client: TestClient, paths: DataPaths, conn: sqlite3.Connection, root: Path, web: FakeWeb
):
    with_key(paths)
    names = ["Glass Orchard - SP02.mkv", "Glass Orchard - 01.mkv", "Glass Orchard - 02.mkv"]
    library(conn, root, [f"Orchard/{name}" for name in names], minutes=45)
    identify(paths, conn, internet())
    web.answers.update(internet().answers)
    orchard = conn.execute("SELECT title_id FROM files WHERE path LIKE '%- 01.mkv'").fetchone()[0]
    with conn:  # the special, placed by the owner earlier
        conn.execute(
            """UPDATE files SET title_id = ?, season = 0, episode = 2, matched = 'sure',
                      pinned = 1
               WHERE path LIKE '%SP02.mkv'""",
            (orchard,),
        )

    [first] = client.get("/review", params={"title": orchard}).json()
    answer = client.post(
        f"/review/{first['id']}", json={"entryId": 4101, "kind": "episode", "title": orchard}
    ).json()

    assert (first["kind"], first["episode"], len(first["alike"])) == ("episode", 1, 2)
    assert (answer["placed"], answer["waiting"]) == (2, 1)
    rows = conn.execute("SELECT path, title_id, season, episode, matched FROM files ORDER BY path")
    assert [(Path(row[0]).name, *tuple(row)[1:]) for row in rows] == [
        ("Glass Orchard - 01.mkv", answer["titleId"], 1, 1, "sure"),
        ("Glass Orchard - 02.mkv", answer["titleId"], 1, 2, "sure"),
        ("Glass Orchard - SP02.mkv", None, None, None, "unsure"),  # The Harbour Line has one
    ]
    [left] = client.get("/review").json()
    assert Path(left["path"]).name == "Glass Orchard - SP02.mkv"


def test_a_file_from_another_title_cant_change_this_ones_match(
    client: TestClient, paths: DataPaths, conn: sqlite3.Connection, root: Path, web: FakeWeb
):
    with_key(paths)
    library(
        conn,
        root,
        ["Harbour/The Harbour Line - S01E01.mkv", "Orchard/Glass Orchard - S01E01.mkv"],
        minutes=45,
    )
    identify(paths, conn, internet())
    web.answers.update(internet().answers)
    [(harbour, _), (_, orchard_file)] = conn.execute(
        "SELECT title_id, id FROM files ORDER BY path"
    ).fetchall()

    answer = client.post(
        f"/review/{orchard_file}", json={"entryId": 4102, "kind": "episode", "title": harbour}
    )

    assert answer.status_code == 404


@pytest.fixture
def harbour(paths: DataPaths, conn: sqlite3.Connection, root: Path, web: FakeWeb) -> list[int]:
    """Three episodes of The Harbour Line that Maku matched by itself: their files, in episode
    order."""
    with_key(paths)
    library(conn, root, [f"Harbour/The Harbour Line - S01E0{n}.mkv" for n in (1, 2, 3)], 45)
    identify(paths, conn, internet())
    web.answers.update(internet().answers)
    return [row[0] for row in conn.execute("SELECT id FROM files ORDER BY path")]


def test_one_video_is_asked_about_alone_with_what_its_matched_to_now(
    client: TestClient, harbour: list[int], conn: sqlite3.Connection
):
    [title] = [row[0] for row in conn.execute("SELECT id FROM titles")]

    [found] = client.get("/review", params={"file": harbour[1]}).json()

    assert (found["id"], found["episode"], found["alike"]) == (harbour[1], 2, [])
    assert found["matched"] == {
        "titleId": title,
        "name": "The Harbour Line",
        "files": 3,
        "entryId": 4101,
    }
    assert [guess["entryId"] for guess in found["guesses"]].count(4101) == 1  # among its guesses


def test_one_videos_new_match_moves_it_alone_and_sticks(
    client: TestClient, harbour: list[int], paths: DataPaths, conn: sqlite3.Connection
):
    [title] = [row[0] for row in conn.execute("SELECT id FROM titles")]

    answer = client.post(f"/review/{harbour[1]}", json={"entryId": 4102, "kind": "episode"}).json()

    assert (answer["placed"], answer["waiting"], answer["title"]) == (1, 0, "Glass Orchard")
    rows = conn.execute("SELECT title_id, episode, pinned FROM files ORDER BY path").fetchall()
    assert [tuple(row) for row in rows] == [
        (title, 1, 0),
        (answer["titleId"], 2, 1),  # by its own name's number, in the title chosen
        (title, 3, 0),
    ]
    [again] = client.get("/review", params={"file": harbour[1]}).json()
    assert (again["matched"]["name"], again["matched"]["files"]) == ("Glass Orchard", 1)
    assert again["matched"]["entryId"] == 4102
    now = again["guesses"][0]  # what the owner chose leads the guesses Maku had
    assert (now["entryId"], now["title"], now["kind"]) == (4102, "Glass Orchard", "series")
    assert (now["confidence"], now["reasons"]) == (100, ["Your choice"])
    assert [guess["entryId"] for guess in again["guesses"]].count(4102) == 1

    identify(paths, conn, internet())  # a rescan
    row = conn.execute("SELECT title_id, pinned FROM files WHERE id = ?", (harbour[1],)).fetchone()
    assert tuple(row) == (answer["titleId"], 1)


def test_what_a_video_is_matched_to_now_shows_the_poster_the_owner_chose(
    client: TestClient, harbour: list[int], conn: sqlite3.Connection
):
    client.post(f"/review/{harbour[1]}", json={"entryId": 4102, "kind": "episode"})
    with conn:
        conn.execute("UPDATE titles SET poster = '/its-own.jpg' WHERE name = 'Glass Orchard'")

    [found] = client.get("/review", params={"file": harbour[1]}).json()
    assert found["guesses"][0]["cover"] == "/its-own.jpg"

    with conn:
        conn.execute("UPDATE titles SET poster_choice = '/chosen.jpg' WHERE name = 'Glass Orchard'")
    [found] = client.get("/review", params={"file": harbour[1]}).json()
    assert found["guesses"][0]["cover"] == "/chosen.jpg"


def test_the_owners_own_choice_leads_the_guesses_wherever_maku_ranked_it(
    client: TestClient, harbour: list[int], conn: sqlite3.Connection
):
    [found] = client.get("/review", params={"file": harbour[0]}).json()
    kept = found["guesses"][0]  # what the scan matched it to
    other = {**kept, "entryId": 4102, "title": "Glass Orchard", "confidence": 97}
    with conn:  # the owner chose the second of Maku's guesses
        conn.execute(
            "UPDATE files SET guesses = ?, confidence = 100, pinned = 1 WHERE id = ?",
            (json.dumps([other, kept]), harbour[0]),
        )

    [again] = client.get("/review", params={"file": harbour[0]}).json()

    assert [guess["entryId"] for guess in again["guesses"]] == [4101, 4102]
    now = again["guesses"][0]
    assert (now["confidence"], now["reasons"]) == (100, ["Your choice"])
    assert (now["title"], now["episodes"], now["cover"]) == (  # the rest as Maku kept it
        kept["title"],
        kept["episodes"],
        kept["cover"],
    )


def test_a_match_of_makus_own_keeps_its_place_among_the_guesses(
    client: TestClient, harbour: list[int], conn: sqlite3.Connection
):
    [found] = client.get("/review", params={"file": harbour[0]}).json()
    kept = found["guesses"][0]
    other = {**kept, "entryId": 4102, "title": "Glass Orchard", "confidence": 97}
    with conn:  # matched to the second of its guesses, as its episodes' own titles can make it
        conn.execute(
            "UPDATE files SET guesses = ? WHERE id = ?", (json.dumps([other, kept]), harbour[0])
        )

    [again] = client.get("/review", params={"file": harbour[0]}).json()

    assert [guess["entryId"] for guess in again["guesses"]] == [4102, 4101]
    assert again["guesses"][1] == kept
    assert again["matched"]["entryId"] == 4101


def test_a_video_the_library_no_longer_holds_isnt_asked_about(
    client: TestClient, harbour: list[int], conn: sqlite3.Connection
):
    with conn:
        conn.execute("UPDATE files SET gone_at = '2026-01-01' WHERE id = ?", (harbour[0],))

    assert client.get("/review", params={"file": harbour[0]}).json() == []
    assert client.get("/review", params={"file": 999}).json() == []


def test_a_matched_video_can_be_set_aside_as_not_a_series_or_film(
    client: TestClient, harbour: list[int], conn: sqlite3.Connection
):
    [title] = [row[0] for row in conn.execute("SELECT id FROM titles")]

    assert client.post(f"/review/{harbour[2]}/ignore").status_code == 204

    row = conn.execute(
        "SELECT title_id, season, episode, matched, pinned FROM files WHERE id = ?", (harbour[2],)
    ).fetchone()
    assert tuple(row) == (None, None, None, "ignored", 1)
    assert [each["id"] for each in client.get("/review/ignored").json()] == [harbour[2]]
    assert len(client.get(f"/titles/{title}").json()["videos"]) == 2
    [found] = client.get("/review", params={"file": harbour[2]}).json()
    assert found["matched"] is None


def test_a_films_video_says_which_film_its_matched_to(
    client: TestClient, paths: DataPaths, conn: sqlite3.Connection, root: Path, web: FakeWeb
):
    with_key(paths)
    library(conn, root, ["Movies/The Lantern Keeper (2016).mkv"], minutes=110)
    identify(paths, conn, internet())
    web.answers.update(internet().answers)
    [(file_id, title)] = conn.execute("SELECT id, title_id FROM files").fetchall()

    [found] = client.get("/review", params={"file": file_id}).json()

    # A film's entry is its TMDB number negated, so a show and a film never share one.
    assert found["matched"] == {
        "titleId": title,
        "name": "The Lantern Keeper",
        "files": 1,
        "entryId": -7201,
    }
    assert [guess["entryId"] for guess in found["guesses"]].count(-7201) == 1


def test_a_video_kept_where_it_is_stays_there_for_good(
    client: TestClient, harbour: list[int], paths: DataPaths, conn: sqlite3.Connection
):
    [title] = [row[0] for row in conn.execute("SELECT id FROM titles")]
    with conn:  # a special its name doesn't tell of, due to be looked up again
        conn.execute(
            """UPDATE files SET season = 0, episode = 1, confidence = 80, identified_at = NULL
               WHERE id = ?""",
            (harbour[1],),
        )

    answer = client.post(f"/review/{harbour[1]}/keep")

    assert answer.status_code == 204
    identify(paths, conn, internet())  # a rescan
    row = conn.execute(
        "SELECT title_id, season, episode, matched, confidence, pinned FROM files WHERE id = ?",
        (harbour[1],),
    ).fetchone()
    assert tuple(row) == (title, 0, 1, "sure", 100, 1)


def test_a_video_without_a_match_has_none_to_keep(
    client: TestClient, waiting: FakeWeb, conn: sqlite3.Connection
):
    [first, *_] = client.get("/review").json()

    answers = [client.post(f"/review/{file_id}/keep") for file_id in (first["id"], 999)]

    assert [answer.status_code for answer in answers] == [404, 404]
    assert answers[0].json()["detail"] == "That video has no match to keep."
    assert conn.execute("SELECT COUNT(*) FROM files WHERE pinned = 1").fetchone()[0] == 0


# The show's own list on "Which title is this?".


def _picked(
    client: TestClient, file_id: int, kind: str, *, entry: int = 4101, alike: bool = False
) -> dict[str, object]:
    """What a guess's show lists for a file, as the page asks for it (The Harbour Line's, unless
    another entry is given), read alone or with the files like it."""
    asked = {"entry": entry, "kind": kind, "alike": alike}
    answer = client.get(f"/review/{file_id}/episodes", params=asked)
    assert answer.status_code == 200, answer.text
    return answer.json()


def _states(found: dict[str, object]) -> dict[tuple[int, int], str]:
    listed = cast("list[dict[str, object]]", found["episodes"])
    return {
        (cast("int", each["season"]), cast("int", each["number"])): cast("str", each["state"])
        for each in listed
    }


def _spot(conn: sqlite3.Connection, file_id: int) -> tuple[object, ...]:
    row = conn.execute(
        "SELECT season, episode, episode_end, part, pinned FROM files WHERE id = ?", (file_id,)
    ).fetchone()
    return tuple(row)


def test_a_guess_lists_its_shows_episodes_and_where_the_files_name_puts_it(
    client: TestClient, waiting: FakeWeb, conn: sqlite3.Connection
):
    [first, *_] = client.get("/review").json()
    kept = """SELECT (SELECT COUNT(*) FROM titles), (SELECT COUNT(*) FROM episodes),
                     (SELECT COUNT(*) FROM entries), (SELECT MAX(checked_at) FROM entries)"""
    before = tuple(conn.execute(kept).fetchone())

    found = _picked(client, first["id"], "episode")

    listed = cast("list[dict[str, object]]", found["episodes"])
    assert len(listed) == 29  # The Harbour Line's 28 episodes and its special
    assert {
        "season": 1,
        "number": 2,
        "name": "Low Tide",
        "minutes": 45,
        "state": "missing",
    } in listed
    assert set(_states(found).values()) == {"missing"}  # the library holds none of it
    assert found["at"] == {"season": 1, "episode": 3, "last": None, "part": None}  # "ep03"
    assert found["sits"] is False  # by its name: it isn't the show's yet
    assert tuple(conn.execute(kept).fetchone()) == before  # only looked at: nothing is saved


def test_the_list_says_what_the_library_holds_and_where_a_video_sits(
    client: TestClient, harbour: list[int]
):
    found = _picked(client, harbour[1], "episode")

    states = _states(found)
    assert [states[(1, number)] for number in (1, 2, 3, 4)] == [
        "held",
        "missing",  # its own episode: no other video holds it
        "held",
        "missing",
    ]
    assert found["at"] == {"season": 1, "episode": 2, "last": None, "part": None}
    assert found["sits"] is True  # where it is, whatever its name says


def test_an_episode_still_to_air_says_so(client: TestClient, waiting: FakeWeb):
    airing = tv_details(
        4102,
        "Glass Orchard",
        (12,),
        first_aired=date(2012, 1, 10),
        status="Returning Series",
        aired={(1, 12): date(2099, 1, 1)},
    )
    waiting.answers[f"GET {TMDB}/tv/4102"] = tmdb_show(airing, [])
    [first, *_] = client.get("/review").json()

    states = _states(_picked(client, first["id"], "episode", entry=4102))

    assert (states[(1, 11)], states[(1, 12)]) == ("missing", "upcoming")


def test_a_film_has_no_list_to_pick_from(client: TestClient, harbour: list[int]):
    nothing: dict[str, object] = {"episodes": [], "at": None, "sits": False}

    assert _picked(client, harbour[0], "movie") == nothing  # the owner says it's a film
    assert _picked(client, harbour[0], "episode", entry=-7202) == nothing  # the entry is one


def test_a_show_tmdb_no_longer_has_lists_nothing_and_says_so(client: TestClient, waiting: FakeWeb):
    [first, *_] = client.get("/review").json()

    answer = client.get(f"/review/{first['id']}/episodes", params={"entry": 9999})

    assert answer.status_code == 404
    assert answer.json()["detail"] == "TMDB no longer has that show or film."


def test_offline_a_guesss_list_says_so(client: TestClient, waiting: FakeWeb):
    [first, *_] = client.get("/review").json()
    waiting.offline = True

    answer = client.get(f"/review/{first['id']}/episodes", params={"entry": 4102})

    assert answer.status_code == 503
    # It only looked, so nothing could have changed: the page says what to do instead.
    assert "Nothing was changed" not in answer.json()["detail"]


def test_a_file_that_holds_several_takes_the_run_of_them_ticked(
    client: TestClient, harbour: list[int], conn: sqlite3.Connection
):
    specials = {"entryId": 4103, "kind": "special", "episode": 1, "last": 2}
    episodes = {"entryId": 4101, "kind": "episode", "season": 1, "episode": 5, "last": 6}

    client.post(f"/review/{harbour[1]}", json=specials)
    client.post(f"/review/{harbour[2]}", json=episodes)

    assert _spot(conn, harbour[1]) == (0, 1, 2, None, 1)
    assert _spot(conn, harbour[2]) == (1, 5, 6, None, 1)


def test_one_part_of_a_special_takes_the_next_file_as_its_other_part(
    client: TestClient, waiting: FakeWeb, conn: sqlite3.Connection
):
    [first, second, *_] = client.get("/review").json()
    choice = {"entryId": 4103, "kind": "special", "episode": 2, "part": 1, "other": second["id"]}

    answer = client.post(f"/review/{first['id']}", json=choice).json()

    assert answer["placed"] == 2
    assert _spot(conn, first["id"]) == (0, 2, None, 1, 1)
    assert _spot(conn, second["id"]) == (0, 2, None, 2, 1)
    assert titles.pieces(conn) == {first["id"]: 1, second["id"]: 2}  # pieces, never copies
    assert len(client.get("/review").json()) == 2
    at = _picked(client, second["id"], "special", entry=4103)["at"]
    assert at == {"season": 0, "episode": 2, "last": None, "part": 2}  # as the owner said


def test_the_second_part_takes_the_next_file_as_the_first(
    client: TestClient, waiting: FakeWeb, conn: sqlite3.Connection
):
    [first, second, *_] = client.get("/review").json()
    choice = {"entryId": 4103, "kind": "special", "episode": 2, "part": 2, "other": second["id"]}

    client.post(f"/review/{first['id']}", json=choice)

    assert (_spot(conn, first["id"])[3], _spot(conn, second["id"])[3]) == (2, 1)


def test_a_new_choice_forgets_the_part_said_before(
    client: TestClient, harbour: list[int], conn: sqlite3.Connection
):
    special = {"entryId": 4103, "kind": "special", "episode": 2}
    client.post(f"/review/{harbour[1]}", json={**special, "part": 2})
    said = _spot(conn, harbour[1])

    client.post(f"/review/{harbour[1]}", json=special)

    assert (said, _spot(conn, harbour[1])) == ((0, 2, None, 2, 1), (0, 2, None, None, 1))


def test_an_extra_is_none_of_the_specials_listed(
    client: TestClient,
    harbour: list[int],
    paths: DataPaths,
    conn: sqlite3.Connection,
    root: Path,
):
    library(conn, root, ["Quiet Hours/Quiet Hours - S00E02.mkv"], 30)
    identify(paths, conn, internet())
    [named] = [row[0] for row in conn.execute("SELECT id FROM files WHERE path LIKE '%S00E02%'")]
    by_name = _spot(conn, named)

    client.post(f"/review/{named}", json={"entryId": 4103, "kind": "special", "extra": True})

    assert by_name[:2] == (0, 2)  # its name says a special's number
    assert _spot(conn, named) == (0, None, None, None, 1)  # the owner's word counts
    found = _picked(client, named, "special", entry=4103)
    assert (found["at"], found["sits"]) == (None, True)  # in the show, at none of its list


def test_a_video_placed_as_a_special_is_asked_about_as_one(client: TestClient, harbour: list[int]):
    client.post(f"/review/{harbour[1]}", json={"entryId": 4101, "kind": "special", "episode": 1})

    [special] = client.get("/review", params={"file": harbour[1]}).json()
    [episode] = client.get("/review", params={"file": harbour[0]}).json()

    assert (special["kind"], episode["kind"]) == ("special", "episode")


def test_the_list_ticks_where_the_choice_then_puts_the_file(
    client: TestClient, waiting: FakeWeb, conn: sqlite3.Connection
):
    [first, *_] = client.get("/review").json()
    choice = {"entryId": 4102, "kind": "episode", "also": first["alike"]}

    found = _picked(client, first["id"], "episode", entry=4102, alike=True)
    client.post(f"/review/{first['id']}", json=choice)
    at = cast("dict[str, object]", found["at"])

    assert (at["season"], at["episode"], at["last"]) == _spot(conn, first["id"])[:3] == (1, 3, None)


def test_the_list_reads_a_file_with_the_files_like_it(
    client: TestClient, web: FakeWeb, paths: DataPaths, conn: sqlite3.Connection, root: Path
):
    # The release leaves out TMDB's eighteenth: a file with no title of its own goes as the ones
    # around it do, as the choice made for them all would put it.
    with_key(paths)
    named = (
        (19, " - The Ghost of Millers Wharf"),
        (20, ""),
        (21, " - Ada and the Midnight Auction"),
    )
    library(conn, root, [f"MKST/MKST - S01E{number}{title}.mkv" for number, title in named])
    identify(paths, conn, market_street())
    web.answers.update(market_street().answers)
    [_, bare, _] = client.get("/review").json()
    assert len(bare["alike"]) == 2

    def at(found: dict[str, object]) -> tuple[object, object]:
        spot = cast("dict[str, object]", found["at"])
        return spot["season"], spot["episode"]

    alone = _picked(client, bare["id"], "episode", entry=MARKET)
    together = _picked(client, bare["id"], "episode", entry=MARKET, alike=True)

    assert (at(alone), at(together)) == ((1, 20), (1, 21))
