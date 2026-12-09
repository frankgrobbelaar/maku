"""GET /tools, POST /tools/{id}/download and DELETE /tools/{id}: ffmpeg on first run, the speech
models when asked for and off the PC again, and everything Maku uses (GET /tools/all), through
the API."""

import hashlib
import io
import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from maku.api import create_app
from maku.config import DataPaths
from maku.tools import Tools, manifest
from tests.conftest import TOKEN
from tests.shelf import library
from tests.test_tools import BUILD


@pytest.fixture
def toolbox(paths: DataPaths) -> Tools:
    ffmpeg = next(item for item in manifest() if item.id == "ffmpeg")
    item = replace(ffmpeg, size=len(BUILD), sha256=hashlib.sha256(BUILD).hexdigest())
    return Tools(paths, items=(item,), fetch=lambda url: io.BytesIO(BUILD))


@pytest.fixture
def api(paths: DataPaths, toolbox: Tools) -> Iterator[TestClient]:
    app = create_app(TOKEN, paths, toolbox)
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(app, base_url="http://127.0.0.1", headers=headers) as client:
        yield client


def test_the_tools_say_what_they_are_and_that_ffmpeg_is_still_to_fetch(api: TestClient):
    response = api.get("/tools")

    assert response.status_code == 200
    [ffmpeg] = response.json()
    assert ffmpeg == {
        "id": "ffmpeg",
        "name": "ffmpeg",
        "version": "9.0.2",
        "purpose": (
            "Reads what each video holds (its picture, sound and subtitles), plays it in Maku's "
            "player, makes its stills, and converts it to your standard on the graphics card."
        ),
        "licence": "LGPL-2.1-or-later",
        "size": len(BUILD),
        "when": "setup",
        "state": "missing",
        "done": 0,
        "problem": None,
    }


def test_downloading_ffmpeg_makes_it_ready(api: TestClient, toolbox: Tools):
    started = api.post("/tools/ffmpeg/download")
    toolbox.wait("ffmpeg", timeout=10)

    assert started.status_code == 202
    assert started.json()["id"] == "ffmpeg"
    assert api.get("/tools").json()[0]["state"] == "ready"


def test_an_unknown_tool_is_named_in_the_answer(api: TestClient):
    response = api.post("/tools/winamp/download")

    assert response.status_code == 404
    assert response.json() == {"detail": "Maku doesn't download anything called winamp."}


def test_the_speech_models_are_listed_to_fetch_when_asked_for(paths: DataPaths):
    app = create_app(TOKEN, paths, Tools(paths))
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(app, base_url="http://127.0.0.1", headers=headers) as client:
        listed = {tool["id"]: tool for tool in client.get("/tools").json()}

    assert listed["ffmpeg"]["when"] == "setup"
    assert (listed["speech-best"]["when"], listed["speech-best"]["name"]) == (
        "asked",
        "Whisper medium",
    )
    assert listed["speech-fast"]["size"] < listed["speech-best"]["size"]


def test_everything_maku_uses_is_listed_with_its_page_and_where_it_comes_from(paths: DataPaths):
    app = create_app(TOKEN, paths, Tools(paths))
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(app, base_url="http://127.0.0.1", headers=headers) as client:
        found = {each["id"]: each for each in client.get("/tools/all").json()}

    assert list(found) == ["ffmpeg", "speech-best", "speech-fast", "speech-detector", "webview2"]
    assert found["ffmpeg"] | {"purpose": "", "size": 0} == {
        "id": "ffmpeg",
        "name": "ffmpeg",
        "version": "9.0.2",
        "purpose": "",
        "licence": "LGPL-2.1-or-later",
        "maker": "",
        "home": "https://ffmpeg.org",
        "kind": "tool",
        "source": "download",
        "when": "setup",
        "size": 0,
        "state": "missing",
        "done": 0,
        "problem": None,
        "removable": False,
    }
    assert (found["speech-best"]["kind"], found["speech-best"]["when"]) == ("model", "asked")
    assert found["speech-detector"] | {"purpose": "", "size": 0} == {
        "id": "speech-detector",
        "name": "pyannote segmentation",
        "version": "3.0",
        "purpose": "",
        "licence": "MIT",
        "maker": "pyannote",
        "home": "https://huggingface.co/pyannote/segmentation-3.0",
        "kind": "model",
        "source": "shipped",
        "when": None,
        "size": 0,
        "state": "shipped",
        "done": 0,
        "problem": None,
        "removable": False,
    }
    assert found["speech-detector"]["size"] > 1_000_000  # the file inside Maku
    assert (found["webview2"]["source"], found["webview2"]["state"]) == ("windows", "windows")
    assert found["speech-best"]["maker"] == "OpenAI"


def test_a_model_that_subtitles_in_the_queue_need_stays(
    paths: DataPaths, conn: sqlite3.Connection, tmp_path: Path
):
    library(conn, tmp_path / "Videos", ["The Harbour Line/S01E01.mkv"])
    with conn:
        conn.execute(
            """INSERT INTO jobs (file_id, method, position, added_at, kind)
               SELECT id, 'best', 1, '2026-12-09T10:00:00+00:00', 'subtitles' FROM files"""
        )
    app = create_app(TOKEN, paths, Tools(paths))
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(app, base_url="http://127.0.0.1", headers=headers) as client:
        response = client.delete("/tools/speech-best")

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Subtitles at Best are in the queue. Remove Whisper medium once they're made."
    }


def test_removing_what_maku_needs_itself_says_why(api: TestClient):
    response = api.delete("/tools/ffmpeg")

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Maku needs ffmpeg itself, so it stays. It's fetched again if it ever breaks."
    }


def test_removing_something_maku_doesnt_download_says_so(api: TestClient):
    response = api.delete("/tools/winamp")

    assert response.status_code == 404
    assert response.json() == {"detail": "Maku doesn't download anything called winamp."}
