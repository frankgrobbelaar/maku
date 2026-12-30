"""Files waiting for a match: what they are, Maku's best guesses, searching TMDB for another,
and the owner's choice (pinned, so a rescan never undoes it) or "not a series or film", which
can be taken back. A title's files, or one video alone, can be asked about again the same way,
to change what they're matched to."""

from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import Field

from maku import review, stills
from maku.api.common import ApiModel, CatalogClient, Database, Paths, Toolbox, Web
from maku.catalog import Catalog, NoKeyError
from maku.config import DataPaths
from maku.core.catalog import Episode, TitleKind
from maku.core.identify import Guess as FoundGuess
from maku.core.names import Kind
from maku.identify import Identifier, Listing, Placed, UnplacedError
from maku.web import Send, WebError

router = APIRouter()


class Guess(ApiModel):
    entry_id: int
    title: str
    kind: TitleKind | None
    year: int | None
    episodes: int | None
    minutes: int | None
    cover: str | None
    confidence: int  # 0 to 100
    reasons: list[str]


class IgnoredFile(ApiModel):
    id: int
    path: str
    size: int


class Matched(ApiModel):
    """What a video is matched to now."""

    title_id: int
    name: str
    files: int  # the videos its title holds, this one among them
    entry_id: int | None  # the TMDB show or film it's matched to, as a guess names one


class WaitingFile(ApiModel):
    id: int
    path: str
    size: int
    minutes: float | None
    height: int | None
    codec: str | None
    audio: list[str]
    subtitles: list[str]
    group: str | None  # the release group's tag, such as "subs"
    title: str | None  # the show's name as the file or its folder gives it
    season: int | None
    episode: int | None
    kind: Literal["episode", "special", "movie", "extra", "dvd"]
    guesses: list[Guess]
    alike: list[int]  # other waiting files beside it from the same release
    matched: Matched | None = None  # where it is now, when one video's match is changed alone


class Choice(ApiModel):
    entry_id: int
    kind: Literal["episode", "movie", "special"] = "episode"
    # Other files that are the same series or film, each placed by its own name.
    also: list[int] = Field(default_factory=list[int])
    # The file's number, when its name has none Maku can use.
    episode: int | None = None
    # The season the owner says it's in, with `episode` (or its name's number): where it goes
    # among the show's seasons, and so do the files of `also` whose names say no season. Season
    # 0 holds the specials, which the kind says.
    season: int | None = Field(default=None, ge=1)
    # The title whose match this changes, for every file of it (instead of `also`): the files
    # of this one's kind take `kind`, the others keep theirs.
    title: int | None = None
    # Picked from the show's own list (`episodes_to_pick_from`): the last of the episodes the
    # file holds, when it holds several that follow `episode`; which piece of its one episode it
    # is, and the file that holds the other piece of two; or that a special is an extra, none of
    # the list, whatever its name says.
    last: int | None = Field(default=None, ge=1)
    part: int | None = Field(default=None, ge=1, le=9)
    other: int | None = None
    extra: bool = False


class ListedEpisode(ApiModel):
    season: int  # 0 holds the specials
    number: int
    name: str | None
    minutes: int | None
    # In the library by another video, not in it, or still to air.
    state: Literal["held", "missing", "upcoming"]


class Spot(ApiModel):
    season: int
    episode: int
    last: int | None  # the last episode, when the file holds several
    part: int | None  # which piece of it the owner said it is


class EpisodeList(ApiModel):
    """A guess's show as its own list has it, to pick a file's episode or special from."""

    episodes: list[ListedEpisode]  # none without a list: a film
    at: Spot | None  # where the file sits in it, or else where its name puts it
    # It's matched to this guess already: `at` is its place there (none for an extra of it).
    sits: bool


class Chosen(ApiModel):
    placed: int
    waiting: int  # files that didn't fit the choice, waiting for the owner now
    title_id: int | None  # where the file went
    title: str | None  # that title's name


@router.get("/review")
def files_to_review(
    conn: Database, title: int | None = None, file: int | None = None
) -> list[WaitingFile]:
    """Every file Maku couldn't place surely, folder by folder. With `title`, that title's files
    as one, to change its match: its first file, with the others alike. With `file`, that one
    video alone, to change only its own: with what it's matched to now."""
    if file is not None:
        items = review.of_file(conn, file)
    else:
        items = review.waiting(conn) if title is None else review.of_title(conn, title)
    found: list[WaitingFile] = []
    for item in items:
        guesses = [Guess.model_validate(saved) for saved in item.guesses]
        found.append(
            WaitingFile(
                id=item.id,
                path=item.path,
                size=item.size,
                minutes=item.minutes,
                height=item.height,
                codec=item.codec,
                audio=list(item.audio),
                subtitles=list(item.subtitles),
                group=item.parsed.group,
                title=item.parsed.best_title,
                season=item.parsed.season
                if item.parsed.season is not None
                else item.parsed.folder_season,
                episode=item.parsed.episode,
                kind=item.parsed.kind.value,
                guesses=guesses,
                alike=list(item.alike),
                matched=_matched(item.matched),
            )
        )
    return found


@router.get("/review/{file_id}/search")
def search_catalog(
    file_id: int,
    q: str,
    conn: Database,
    paths: Paths,
    web: Web,
    catalog: CatalogClient,
    kind: Literal["episode", "movie", "special"] | None = None,
) -> list[Guess]:
    """TMDB's shows and films for a name, scored against this file as what the owner says it is
    (`kind`)."""
    identifier = _identifier(paths, web, catalog)
    try:
        found = identifier.search(conn, file_id, q, Kind(kind) if kind else None)
    except NoKeyError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from None
    except WebError as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, _offline(error)) from None
    return [_guess(guess) for guess in found]


@router.post("/review/{file_id}")
def choose(
    file_id: int, body: Choice, conn: Database, paths: Paths, web: Web, catalog: CatalogClient
) -> Chosen:
    """The owner's choice for this file, and for the others that are the same series or film
    (or, with `title`, every file of that title). An episode Maku can't place is 422: the owner
    gives its number."""
    identifier = _identifier(paths, web, catalog)
    try:
        if body.title is not None:
            done = identifier.rematch(
                conn,
                body.title,
                file_id,
                body.entry_id,
                Kind(body.kind),
                episode=body.episode,
                season=body.season,
            )
        else:
            placed = identifier.choose(
                conn,
                file_id,
                body.entry_id,
                Kind(body.kind),
                also=body.also,
                episode=body.episode,
                season=body.season,
                last=body.last,
                part=body.part,
                other=body.other,
                extra=body.extra,
            )
            done = Placed(placed, 0)
    except UnplacedError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None
    except LookupError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _lost(error)) from None
    except WebError as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, _offline(error)) from None
    if done.placed == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That file isn't in the library any more.")
    row = conn.execute(
        """SELECT f.title_id, t.name FROM files AS f LEFT JOIN titles AS t ON t.id = f.title_id
           WHERE f.id = ?""",
        (file_id,),
    ).fetchone()
    return Chosen(
        placed=done.placed,
        waiting=done.waiting,
        title_id=row["title_id"] if row else None,
        title=row["name"] if row else None,
    )


@router.get("/review/{file_id}/episodes")
def episodes_to_pick_from(
    file_id: int,
    entry: int,
    conn: Database,
    paths: Paths,
    web: Web,
    catalog: CatalogClient,
    kind: Literal["episode", "movie", "special"] = "episode",
    alike: bool = False,
) -> EpisodeList:
    """The show a guess is (`entry`, its id), as its own list has it, for the owner to pick the
    file's episode or special from. Each episode says whether the library's other videos hold it,
    and `at` where this file is among them: where it sits, when it's matched to this guess already
    (`sits`), or else where its name puts it as the `kind` the owner says it is, read alone or
    (`alike`) with the files waiting beside it that are like it, as a choice made for them all
    would. Nothing is saved or changed."""
    also = review.alike(conn, file_id) if alike else ()
    try:
        found = _identifier(paths, web, catalog).look(conn, file_id, entry, Kind(kind), also=also)
    except LookupError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _lost(error)) from None
    except WebError as error:  # it only looked: the page asks for the number instead
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error)) from None
    return _listed(found)


@router.get(
    "/review/{file_id}/stills/{index}",
    response_class=FileResponse,
    responses={200: {"content": {"image/jpeg": {}}}},
)
def file_still(
    file_id: int, index: int, conn: Database, paths: Paths, toolbox: Toolbox
) -> FileResponse:
    """One of three stills from the file (0, 1 or 2: 15%, 50% and 80% of the way in)."""
    row = conn.execute("SELECT path, duration FROM files WHERE id = ?", (file_id,)).fetchone()
    picture = (
        stills.still(paths, toolbox.path("ffmpeg"), Path(row["path"]), row["duration"], index)
        if row is not None
        else None
    )
    if picture is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There's no still from this file.")
    return FileResponse(picture, media_type="image/jpeg")


@router.post("/review/{file_id}/keep", status_code=status.HTTP_204_NO_CONTENT)
def keep(file_id: int, conn: Database, paths: Paths, web: Web, catalog: CatalogClient) -> None:
    """Its match is right as it is: the video stays where it is, and no rescan undoes it."""
    if not _identifier(paths, web, catalog).keep(conn, file_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That video has no match to keep.")


@router.post("/review/{file_id}/ignore", status_code=status.HTTP_204_NO_CONTENT)
def ignore(file_id: int, conn: Database, paths: Paths, web: Web, catalog: CatalogClient) -> None:
    """Not a series or film: Maku leaves it out, and no rescan asks about it again."""
    _identifier(paths, web, catalog).ignore(conn, file_id)


@router.delete("/review/{file_id}/ignore", status_code=status.HTTP_204_NO_CONTENT)
def unignore(file_id: int, conn: Database, paths: Paths, web: Web, catalog: CatalogClient) -> None:
    """A series or film after all: the file waits for a match again, and the next scan looks it
    up afresh."""
    _identifier(paths, web, catalog).unignore(conn, file_id)


@router.get("/review/ignored")
def ignored_files(conn: Database) -> list[IgnoredFile]:
    """The files the owner said aren't a series or film, in name order: left where they are,
    out of the library, each to match after all or delete."""
    return [
        IgnoredFile(id=item.id, path=item.path, size=item.size) for item in review.ignored(conn)
    ]


def _matched(now: review.Matched | None) -> Matched | None:
    if now is None:
        return None
    return Matched(title_id=now.title_id, name=now.name, files=now.files, entry_id=now.entry_id)


def _listed(found: Listing) -> EpisodeList:
    def state(each: Episode) -> Literal["held", "missing", "upcoming"]:
        spot = (each.season, each.number)
        if spot in found.covered:
            return "held"
        return "upcoming" if spot in found.upcoming else "missing"

    at = found.at
    return EpisodeList(
        episodes=[
            ListedEpisode(
                season=each.season,
                number=each.number,
                name=each.title,
                minutes=each.minutes,
                state=state(each),
            )
            for each in found.episodes
        ],
        at=Spot(season=at.season, episode=at.episode, last=at.last, part=at.part) if at else None,
        sits=found.sits,
    )


def _identifier(paths: DataPaths, web: Send, catalog: Catalog) -> Identifier:
    return Identifier(paths, web, now=lambda: datetime.now().astimezone(), catalog=catalog)


def _guess(guess: FoundGuess) -> Guess:
    entry = guess.entry
    return Guess(
        entry_id=entry.id,
        title=entry.title,
        kind=entry.kind,
        year=entry.year,
        episodes=entry.episodes,
        minutes=entry.minutes,
        cover=entry.cover,
        confidence=guess.confidence,
        reasons=list(guess.reasons),
    )


def _lost(error: LookupError) -> str:
    if isinstance(error, NoKeyError):
        return str(error)
    if str(error).startswith("TMDB"):
        return "TMDB no longer has that show or film."
    return "That file isn't one of the title's any more. Look at the title again."


def _offline(error: WebError) -> str:
    return f"{error} Nothing was changed; try again in a moment."
