"""The links the owner keeps with a title: saved in their order, shown in its About, and in the
export."""

import csv
import io
import sqlite3
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from maku.config import DataPaths
from maku.export import export_data
from tests.shelf import library


@pytest.fixture
def shelf(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """A made-up show the library has an episode of."""
    library(conn, tmp_path / "Videos", ["The Harbour Line (2019)/Season 01/S01E01.mkv"])
    with conn:
        conn.execute(
            """INSERT INTO titles (id, kind, name, tmdb_type, tmdb_id)
               VALUES (1, 'series', 'The Harbour Line', 'tv', 4101)"""
        )
        conn.execute("UPDATE files SET title_id = 1, season = 1, episode = 1")


IMDB = {"name": "IMDb", "url": "https://www.imdb.com/title/tt0000000/"}
WIKI = {"name": "", "url": "en.wikipedia.org/wiki/The_Harbour_Line"}


def test_links_are_kept_in_order_and_shown_in_the_titles_about(client: TestClient, shelf: None):
    saved = client.put("/titles/1/links", json={"links": [IMDB, WIKI, {"name": "", "url": " "}]})

    assert saved.status_code == 200
    expected = [
        {"name": "IMDb", "url": "https://www.imdb.com/title/tt0000000/", "site": "imdb.com"},
        {
            "name": "",
            "url": "https://en.wikipedia.org/wiki/The_Harbour_Line",
            "site": "en.wikipedia.org",
        },
    ]
    assert saved.json() == expected  # the empty row is dropped
    assert client.get("/titles/1").json()["about"]["links"] == expected
    # A collection's page shows its lead's About, links and all.
    assert client.get("/titles/1/about").json()["links"] == expected

    client.put("/titles/1/links", json={"links": [WIKI]})
    assert [link["site"] for link in client.get("/titles/1").json()["about"]["links"]] == [
        "en.wikipedia.org"
    ]


def test_a_link_that_isnt_a_web_address_changes_nothing_and_says_why(
    client: TestClient, shelf: None
):
    client.put("/titles/1/links", json={"links": [IMDB]})

    refused = client.put(
        "/titles/1/links", json={"links": [WIKI, {"name": "Fan forum", "url": "harbour fans"}]}
    )

    assert refused.status_code == 422
    assert "“harbour fans” isn't a web address" in refused.json()["detail"]
    assert [link["name"] for link in client.get("/titles/1").json()["about"]["links"]] == ["IMDb"]


def test_a_title_keeps_twenty_links_at_most(client: TestClient, shelf: None):
    many = [{"name": f"Page {n}", "url": f"example.com/{n}"} for n in range(21)]

    refused = client.put("/titles/1/links", json={"links": many})

    assert refused.status_code == 422
    assert refused.json()["detail"] == "A title keeps 20 links at most."


def test_there_are_no_links_for_a_title_maku_hasnt_got(client: TestClient, shelf: None):
    assert client.put("/titles/9/links", json={"links": [IMDB]}).status_code == 404


def test_the_export_lists_every_link(
    client: TestClient, paths: DataPaths, shelf: None, tmp_path: Path
):
    client.put("/titles/1/links", json={"links": [IMDB, WIKI]})

    exported = export_data(paths, tmp_path / "out")

    assert exported is not None
    with zipfile.ZipFile(exported) as zipped:
        rows = list(csv.DictReader(io.StringIO(zipped.read("links.csv").decode("utf-8-sig"))))
    assert [(row["title"], row["name"], row["address"]) for row in rows] == [
        ("The Harbour Line", "IMDb", "https://www.imdb.com/title/tt0000000/"),
        ("The Harbour Line", "", "https://en.wikipedia.org/wiki/The_Harbour_Line"),
    ]
