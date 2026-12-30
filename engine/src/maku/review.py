"""The files waiting for the owner to say which series or film they are, with everything that
helps decide: the file's facts, Maku's best guesses, and the other files beside it that look the
same, so one choice can settle them all. A title's files can be asked about again too, to change
its match, or one video alone, to change only its own; and the files the owner said aren't a
series or film are listed, to take that back.
"""

import json
import sqlite3
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import PureWindowsPath
from typing import cast

from maku.core.catalog import entry_id
from maku.core.media import media_from_ffprobe
from maku.core.names import Kind, ParsedName, parse_name, pieces_of_one


@dataclass(frozen=True)
class Matched:
    """What a video is matched to now: its title, and the show or film that is on TMDB."""

    title_id: int
    name: str
    files: int  # the videos the title holds, this one among them
    entry_id: int | None  # the TMDB show or film the video is matched to (core/catalog.py)


@dataclass(frozen=True)
class Waiting:
    id: int
    path: str
    size: int
    minutes: float | None
    height: int | None
    codec: str | None
    audio: tuple[str, ...]  # languages, as the file names them
    subtitles: tuple[str, ...]
    parsed: ParsedName
    guesses: tuple[Mapping[str, object], ...]  # as maku/identify.py saved them
    alike: tuple[int, ...]  # other waiting files beside it from the same release
    matched: Matched | None = None  # where it is now, for a video whose match is changed alone


# A file Maku couldn't place surely, still there and not the owner's own choice.
_WAITING = "matched IN ('unsure', 'none') AND gone_at IS NULL AND pinned = 0"


def waiting(conn: sqlite3.Connection) -> list[Waiting]:
    """Every file Maku couldn't place surely, folder by folder, in name order."""
    rows = conn.execute(
        f"""SELECT id, path, size, duration, height, codec, probe, guesses FROM files
            WHERE {_WAITING} ORDER BY path"""  # noqa: S608 - a constant goes in
    ).fetchall()
    parsed = {row["id"]: _named(row) for row in rows}
    # A folder's files are compared with each other only: a long show waits by the thousand.
    beside: dict[PureWindowsPath, list[sqlite3.Row]] = defaultdict(list)
    for row in rows:
        beside[_folder(row)].append(row)
    found: list[Waiting] = []
    for row in rows:
        mine = parsed[row["id"]]
        alike = tuple(
            other["id"]
            for other in beside[_folder(row)]
            if other["id"] != row["id"] and _same_release(mine, parsed[other["id"]])
        )
        found.append(_waiting(row, mine, alike))
    return found


def alike(conn: sqlite3.Connection, file_id: int) -> tuple[int, ...]:
    """The other files waiting beside a waiting file that are from its release, as `waiting`
    gives them for it: the files one choice for it can go for. None for a file that isn't
    waiting."""
    rows = conn.execute(
        f"SELECT id, path, duration FROM files WHERE {_WAITING} ORDER BY path"  # noqa: S608 - as above
    ).fetchall()
    own = next((row for row in rows if row["id"] == file_id), None)
    if own is None:
        return ()
    folder, mine = _folder(own), _named(own)
    return tuple(
        row["id"]
        for row in rows
        if row["id"] != file_id and _folder(row) == folder and _same_release(mine, _named(row))
    )


@dataclass(frozen=True)
class Ignored:
    id: int
    path: str
    size: int


def ignored(conn: sqlite3.Connection) -> list[Ignored]:
    """The files the owner said aren't a series or film, in name order: left where they are,
    out of the library."""
    rows = conn.execute(
        """SELECT id, path, size FROM files WHERE matched = 'ignored' AND gone_at IS NULL
           ORDER BY path"""
    ).fetchall()
    return [Ignored(row["id"], row["path"], row["size"]) for row in rows]


def of_title(conn: sqlite3.Connection, title_id: int) -> list[Waiting]:
    """A title's files as one choice, to change what it's matched to: its first episode (or
    its first file, when it has none), with all the others alike. Empty when the library holds
    none."""
    rows = conn.execute(
        """SELECT id, path, size, duration, height, codec, probe, guesses FROM files
           WHERE title_id = ? AND gone_at IS NULL
           ORDER BY season IS NULL, season = 0, season, episode, path""",
        (title_id,),
    ).fetchall()
    if not rows:
        return []
    first, *others = rows
    return [_waiting(first, _named(first), tuple(other["id"] for other in others))]


def of_file(conn: sqlite3.Connection, file_id: int) -> list[Waiting]:
    """One video as a choice of its own, to change what it alone is matched to: with the guesses
    Maku had for it, what it's matched to now among them, first when it's the owner's own choice
    or a match Maku kept no guess for. Empty when the library doesn't hold the video."""
    row = conn.execute(
        """SELECT f.id, f.path, f.size, f.duration, f.height, f.codec, f.probe, f.guesses,
                  f.entry_id, f.confidence, f.pinned, f.title_id, f.season, t.name, t.kind,
                  t.special, t.year, t.tmdb_type, t.tmdb_id, t.minutes,
                  COALESCE(t.poster_choice, t.poster) AS poster,
                  (SELECT COUNT(*) FROM files AS o
                   WHERE o.title_id = f.title_id AND o.gone_at IS NULL) AS held
           FROM files AS f LEFT JOIN titles AS t ON t.id = f.title_id
           WHERE f.id = ? AND f.gone_at IS NULL""",
        (file_id,),
    ).fetchone()
    if row is None:
        return []
    found = _waiting(row, _named(row), ())
    if row["title_id"] is None:
        return [found]
    found = replace(found, parsed=replace(found.parsed, kind=_kind_now(row)))
    entry: int | None = row["entry_id"]
    if entry is None and row["tmdb_type"] is not None and row["tmdb_id"] is not None:
        entry = entry_id(row["tmdb_type"], row["tmdb_id"])  # its title's, as it has none
    matched = Matched(row["title_id"], row["name"], row["held"], entry)
    guesses = found.guesses if entry is None else _with_now(row, found.guesses, entry)
    return [replace(found, guesses=guesses, matched=matched)]


def _kind_now(row: sqlite3.Row) -> Kind:
    """What a placed video is, whatever its name reads as: a film, a special (season 0, or the
    whole of a film that's called a special) or an episode."""
    if row["special"]:
        return Kind.SPECIAL
    if row["kind"] == "movie" or row["season"] is None:
        return Kind.MOVIE
    return Kind.SPECIAL if row["season"] == 0 else Kind.EPISODE


def _with_now(
    row: sqlite3.Row, guesses: tuple[Mapping[str, object], ...], entry: int
) -> tuple[Mapping[str, object], ...]:
    """The guesses with what the video is matched to now among them: where Maku ranked it while
    the match is Maku's own; first, and saying so, once it's the owner's choice; and first when
    Maku kept no guess for it."""
    kept = next((guess for guess in guesses if guess.get("entryId") == entry), None)
    if kept is not None and not row["pinned"]:
        return guesses
    now = _now(row, entry)
    if kept is not None:  # the owner chose one of the guesses: what Maku kept of it, as theirs
        now = {**kept, "confidence": now["confidence"], "reasons": now["reasons"]}
    return (now, *(guess for guess in guesses if guess is not kept))


def _now(row: sqlite3.Row, entry: int) -> dict[str, object]:
    """What a video is matched to now as a guess (as maku/identify.py saves one), from what Maku
    keeps of its title, the poster the owner chose for it too: the owner's own choice, or a match
    that isn't among the guesses kept."""
    return {
        "entryId": entry,
        "title": row["name"],
        "kind": row["kind"],
        "year": row["year"],
        "episodes": None,
        "minutes": row["minutes"],
        "cover": row["poster"],
        "confidence": 100 if row["confidence"] is None else row["confidence"],
        "reasons": ["Your choice"] if row["pinned"] else [],
    }


def _folder(row: sqlite3.Row) -> PureWindowsPath:
    return PureWindowsPath(row["path"]).parent


def _named(row: sqlite3.Row) -> ParsedName:
    return parse_name(PureWindowsPath(row["path"]), _minutes(row))


def _minutes(row: sqlite3.Row) -> float | None:
    return row["duration"] / 60 if row["duration"] else None


def _waiting(row: sqlite3.Row, parsed: ParsedName, alike: tuple[int, ...]) -> Waiting:
    audio, subtitles = _languages(row["probe"])
    return Waiting(
        id=row["id"],
        path=row["path"],
        size=row["size"],
        minutes=_minutes(row),
        height=row["height"],
        codec=row["codec"],
        audio=audio,
        subtitles=subtitles,
        parsed=parsed,
        guesses=_guesses(row["guesses"]),
        alike=alike,
    )


def _same_release(one: ParsedName, other: ParsedName) -> bool:
    """Files from one release: the same group tag, or the same title when there's no tag, and
    episodes both or specials both. Of films (or an extra beside them, each something else) only
    the pieces of one go together."""
    if one.kind is not other.kind:
        return False
    if one.kind is Kind.MOVIE:
        return pieces_of_one(one, other)
    if one.kind not in (Kind.EPISODE, Kind.SPECIAL):
        return False
    if one.group or other.group:
        return (one.group or "").casefold() == (other.group or "").casefold()
    return (one.best_title or "").casefold() == (other.best_title or "").casefold()


def _languages(probe: str | None) -> tuple[tuple[str, ...], tuple[str, ...]]:
    if not probe:
        return (), ()
    media = media_from_ffprobe(json.loads(probe))
    audio = tuple(dict.fromkeys(a.language or "unknown" for a in media.audio))
    subtitles = tuple(dict.fromkeys(s.language or "unknown" for s in media.subtitles))
    return audio, subtitles


def _guesses(saved: str | None) -> tuple[Mapping[str, object], ...]:
    if not saved:
        return ()
    found: object = json.loads(saved)
    if not isinstance(found, list):
        return ()
    items = cast("list[object]", found)
    return tuple(cast("Mapping[str, object]", item) for item in items if isinstance(item, dict))
