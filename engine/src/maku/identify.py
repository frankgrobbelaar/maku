"""Identifying the library: which series or film, and which episode, every video is.

The scan's third stage. Files are grouped and looked up on TMDB with the owner's key (maku/
catalog.py); a show's episode lists say where each file sits and what's missing. A film its name
doesn't find is looked for among all of its series' films. A season called by its own name ("The
Harbour Line Outer Isles") is found by the names TMDB gives the show's seasons, and an episode or
a special named by its own title alone by the show's list. A special the list doesn't name the way
the file does is looked up by its own name, and the files that hold one between them ("… - Part
1", "… - Part 2") together. maku/core/identify.py and maku/core/placing.py decide, this module
asks TMDB and keeps the answers. Without a key nothing is looked up: the files wait. A file Maku
isn't sure about waits for the owner, and files the owner placed by hand (pinned) are never
identified again.
"""

import json
import logging
import re
import sqlite3
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import PurePath, PureWindowsPath

from maku.cache import Cache
from maku.catalog import Catalog, NoKeyError, search_order
from maku.config import DataPaths
from maku.core.catalog import Entry, Episode, Film, Media, Show, TitleKind, entry_id, tmdb_of
from maku.core.folders import among_specials, list_number
from maku.core.gaps import has_aired
from maku.core.identify import (
    CLEAR,
    FILMS_NAME,
    SURE,
    FileFacts,
    Group,
    Guess,
    a_part_of,
    any_length,
    are_all_of,
    as_a_shows,
    as_long_as,
    as_season,
    by_its_folder,
    films_of,
    group_files,
    guesses,
    in_parts,
    maybe_an_episode,
    merged,
    of_shows,
    respelled,
    searches,
    season_words,
    sure_of,
    tagged,
    whole_name,
)
from maku.core.listed import title_words
from maku.core.names import Kind, ParsedName, parse_name, pieces_of_one, told_in_parts
from maku.core.own_titles import Told, by_titles, told_by_titles
from maku.core.pieces import File, Story, last_piece, pieces_of
from maku.core.placing import (
    Placement,
    as_numbered,
    counted_on,
    goes_on_from,
    in_season,
    place,
    run_on,
    show_episodes,
)
from maku.core.seasons import (
    a_number,
    have_names,
    season_called,
    seasons_called,
    shows_named_first,
)
from maku.core.words import after_name, normalize, short_for, with_year
from maku.titles import show_of
from maku.tmdb import Tmdb
from maku.web import Send, WebError

log = logging.getLogger(__name__)

AIRING_EVERY = timedelta(hours=1)  # how often a show still airing has its episode list refreshed
FINISHED_EVERY = timedelta(days=7)  # and a finished one
_SHOWN_GUESSES = 3  # how many guesses the review screen offers
_BY_TITLES = 90  # how sure a show is that has the files' own titles
_A_FILMS_SHOW = 50  # and at the most one whose folder a film is in, behind the films it may be
_SHOWS_HITS = 5  # of what TMDB finds for the start of a name, whose show may be named longer


@dataclass(frozen=True)
class Identified:
    sure: int  # files placed without asking
    unsure: int  # files waiting for the owner
    note: str | None  # what couldn't be done this time, in words


class UnplacedError(ValueError):
    """The owner's choice for a file Maku can't place as an episode: it needs the number."""


@dataclass(frozen=True)
class Placed:
    """What the owner's choice did."""

    placed: int  # files placed as chosen
    waiting: int  # files that didn't fit it, waiting for the owner now


@dataclass(frozen=True)
class Spot:
    """Where a video is in a show's list."""

    season: int
    episode: int
    last: int | None  # the last episode, for a file that holds several
    part: int | None = None  # which piece of it the owner said it is


@dataclass(frozen=True)
class Listing:
    """A show's own list for the owner to pick a file's episode from."""

    episodes: tuple[Episode, ...]  # none when there's no list: a film
    covered: frozenset[tuple[int, int]]  # those the library's other videos hold: (season, number)
    upcoming: frozenset[tuple[int, int]]  # and those still to air
    at: Spot | None  # where the file sits in it, or else where its name puts it
    # It's matched to this guess already: `at` is its place (none for an extra of the show's).
    sits: bool = False


@dataclass(frozen=True)
class _Home:
    """Where an entry's files go: a title, with its TMDB show when it's a show."""

    title_id: int
    show: Show | None = None
    film: bool = False  # the title is a film: a file is the whole of it
    fresh: bool = False  # the show's episode list was asked of TMDB just now
    special: bool = False  # the film was found as one of a series' specials: it's called one


@dataclass(frozen=True)
class _Settled:
    """What a file surely is, and where it goes."""

    best: Guess
    home: _Home
    ranked: list[Guess]
    where: Placement | None = None  # None for a film


@dataclass(frozen=True)
class _Theirs:
    """Files that go by titles of their own as those of the show they may be of, with the guesses
    for it."""

    group: Group
    ranked: list[Guess]
    surely: bool  # the show lists them so


@dataclass(frozen=True)
class _Chosen:
    """The owner's choice for a file, and for those that go with it."""

    file_id: int  # the file it was made for
    kinds: Mapping[int, Kind]  # what each file is to be, by its id
    episode: int | None  # the file's number, when the owner gives it
    season: int | None  # and its season
    alike: bool  # the others only look the same: they go along when they surely can
    # What else the owner says of their file, picked from its show's own list.
    last: int | None = None  # the last episode, when it holds several that follow each other
    part: int | None = None  # which piece of its one episode it is
    other: int | None = None  # the file that holds the other piece, of two
    extra: bool = False  # a special that's none of the list, whatever its name says


@dataclass(frozen=True)
class _Worked:
    """Where the files of the owner's choice go, worked out and not yet written."""

    home: _Home  # the show's, with its list asked again when the kept one couldn't place a file
    placing: list[tuple[FileFacts, Placement | None, Kind]]  # each file, its place and its kind
    unfit: list[int]  # the files that don't fit the choice
    stuck: str | None  # why the owner's own file can't be placed: what to ask them


class _Missed:
    """What TMDB couldn't be asked about in a scan, for the next one to look up. One failed lookup
    may be about that name alone, and holds up no other; two in a row mean TMDB is away."""

    def __init__(self) -> None:
        self.note: str | None = None  # the last failure, in words
        # What TMDB refused, with the guesses there are: the owner may know it meanwhile.
        self.refused: list[tuple[Group, list[Guess]]] = []
        self.times = 0  # lookups that failed
        self._in_a_row = 0

    @property
    def away(self) -> bool:
        return self._in_a_row > 1

    def add(self, group: Group, ranked: list[Guess], error: WebError) -> None:
        """Notes a failed lookup of a group, with the guesses there are."""
        log.warning("%s couldn't be looked up: %s", group.query, error)
        self.note = f"Titles wait for the next scan: TMDB couldn't be asked ({error})"
        self.times += 1
        self._in_a_row += 1
        if self.away:
            self.refused.clear()
        elif error.status is not None:
            self.refused.append((group, ranked))

    def answered(self) -> None:
        self._in_a_row = 0


class Identifier:
    def __init__(
        self,
        paths: DataPaths,
        transport: Send,
        *,
        now: Callable[[], datetime],
        catalog: Catalog | None = None,
    ) -> None:
        """`catalog` is the engine's one, sharing its kept answers."""
        self._paths = paths
        self._transport = transport
        self._now = now
        self._catalog = catalog or Catalog(paths, transport, cache=Cache(paths.cache))
        # While a scan looks at them: TMDB's shows by id, and each series' films by its name.
        self._shows: dict[int, Show | None] = {}
        self._films: dict[str, list[Entry]] = {}

    def run(
        self,
        conn: sqlite3.Connection,
        *,
        stop: Callable[[], bool] = lambda: False,
        looking_at: Callable[[str], None] = lambda _: None,
    ) -> Identified | None:
        """Identifies every file still to identify. None when `stop` asked to stop. Without a
        TMDB key nothing is looked up, and the note says so."""
        try:
            tmdb = self._catalog.tmdb()
        except NoKeyError as missing:
            return Identified(0, 0, str(missing))
        try:
            self._link_unlinked(conn)
        except WebError as error:  # the franchises form at the next scan
            log.warning("TMDB couldn't say which films go together: %s", error)
        files, others = _to_identify(conn)
        stamp = self._now().isoformat()
        _mark_unlookable(conn, others, stamp)

        self._shows.clear()
        self._films.clear()
        found: list[tuple[Group, list[Guess]]] = []
        missed = _Missed()
        for group in group_files(files):
            if stop():
                return None
            looking_at(group.query)
            try:
                found.append(self._identified(conn, group, tmdb))
            except WebError as error:
                missed.add(group, [], error)
                if missed.away:
                    # What isn't sure waits, as what's still to look up does.
                    found = [each for each in found if sure_of(*each) is not None]
                    break
            else:
                missed.answered()
        else:
            found = self._pieces_together(conn, found, tmdb, missed)

        sure = unsure = 0
        missed.answered()
        # Series first, so the specials after them find their show already there.
        found.sort(key=lambda item: _series_last(item[1]))
        for group, ranked in found:
            if stop():
                return None
            looking_at(group.query)
            times = missed.times
            try:
                placed, waiting = self._settle(conn, group, ranked, tmdb, missed)
            except WebError as error:
                missed.add(group, ranked, error)
            else:
                sure, unsure = sure + placed, unsure + waiting
            if missed.away:
                break
            if missed.times == times:
                missed.answered()
        unsure += sum(_mark_refused(conn, group, ranked) for group, ranked in missed.refused)
        return Identified(sure, unsure, missed.note)

    def _identified(
        self, conn: sqlite3.Connection, group: Group, tmdb: Tmdb
    ) -> tuple[Group, list[Guess]]:
        """A group and its guesses. Files that go by titles of their own may be a show's
        (`_of_its_show`, `_after_its_show`): it's asked before they're looked up as what they're
        called, or after when something says they're a film. A film whose name says nothing of the
        folder it's in is looked up by the folder's, and sure when it's as long ("Starfall
        (2008)\\title_t00"). While nothing is sure, a group's name may be a show's with a season's
        after it ("The Harbour Line Outer Isles"): then it's looked up again as that season."""
        early = not group.disc and (not group.movie or maybe_an_episode(group))
        theirs = self._of_its_show(conn, group, tmdb) if early else None
        if theirs and theirs.surely:
            return theirs.group, theirs.ranked
        ranked = self._look_up(group)
        best = sure_of(group, ranked)
        if theirs and group.own_named and not (best and _named_after(best.entry, theirs)):
            # A special in a show's folder is hardly another's, whatever that's called.
            return theirs.group, merged(theirs.ranked, _less_sure(ranked, SURE - CLEAR))
        if group.disc or best is not None:
            return group, ranked
        if named := by_its_folder(group):
            again = self._look_up(named)
            best = sure_of(named, again)
            if best is not None and not group.beside and as_long_as(named, best.entry):
                return named, again
            ranked = merged(ranked, _less_sure(again, SURE))
        if group.movie or group.own_named:
            theirs = theirs if early else self._of_its_show(conn, group, tmdb)
            if theirs and theirs.surely:
                return theirs.group, theirs.ranked
            return (
                self._after_its_show(conn, group, tmdb)
                or self._in_parts(conn, group, tmdb)
                or _or_theirs(group, ranked, theirs)
            )
        if season := self._as_a_season(conn, group, tmdb):
            again = self._look_up(season)
            if sure_of(season, again) is not None:
                return season, again
        if group.inside:
            read, ranked = self._as_a_part(conn, group, ranked, tmdb)
        else:
            read, ranked = self._by_folder_alone(group, ranked)
        if sure_of(read, ranked) is None and (
            told := self._told_by_titles(conn, group, ranked, tmdb)
        ):
            return group, told
        return _or_theirs(read, ranked, theirs)

    def _of_its_show(self, conn: sqlite3.Connection, group: Group, tmdb: Tmdb) -> _Theirs | None:
        """The show that files called by titles of their own are of, among those they may be
        (core/identify.py's `of_shows`): surely the one that lists them so, and else the first
        there is, a guess. None when none of them is surely a show's name."""
        found: _Theirs | None = None
        for its in of_shows(group):
            alone = group.movie or group.own_named  # a special may be as long as any
            ranked = self._look_up(any_length(its) if alone else its)
            best = sure_of(its, ranked)
            if best is None or best.entry.kind is not TitleKind.SERIES:
                continue
            show = self._show(conn, tmdb, best.entry.id)
            theirs = _Theirs(its, ranked, show is not None and _lists(show, its.files))
            if theirs.surely:
                return theirs
            found = found or theirs
        return found

    def _told_by_titles(
        self, conn: sqlite3.Connection, group: Group, ranked: Sequence[Guess], tmdb: Tmdb
    ) -> list[Guess]:
        """The one of a group's guesses whose episodes have its files' own titles, sure: a show
        goes by other names than TMDB's too, and so do some of its seasons together ("The Harbour
        Line - The Crane Years - S06E01 - …"). Empty when none has, or more than one."""
        if not any(facts.parsed.episode_title for facts in group.files):
            return []
        found: list[Guess] = []
        for guess in ranked[:_SHOWN_GUESSES]:
            series = guess.entry.kind is TitleKind.SERIES
            show = self._show(conn, tmdb, guess.entry.id) if series else None
            if show is not None and told_by_titles(group.files, show):
                said = (*guess.reasons, "Its episodes have the files' titles")
                found.append(replace(guess, confidence=_BY_TITLES, reasons=said))
        return found if len(found) == 1 else []

    def _by_folder_alone(self, group: Group, ranked: list[Guess]) -> tuple[Group, list[Guess]]:
        """A part of a show nothing is surely called as, by its folder's name alone: the folder
        above it may be no show's ("Kids\\02 - Signal\\05", "Kids\\91\\05")."""
        if group.season_name is None:
            return group, ranked
        alone = replace(group, query=group.season_name, season_name=None)
        again = self._look_up(alone)
        return (alone, again) if sure_of(alone, again) is not None else (group, ranked)

    def _as_a_part(
        self, conn: sqlite3.Connection, group: Group, ranked: list[Guess], tmdb: Tmdb
    ) -> tuple[Group, list[Guess]]:
        """Episodes in a folder no show is surely called as, in another's ("The Harbour Line\\
        Outer\\05"): they may be a part of that show, by a name nobody lists. The show is sure
        when the files say they're its own (`_of_its_own`), and else one more guess for the
        owner."""
        show_name, part_name = group.inside or "", group.query
        files = tuple(
            replace(
                facts,
                parsed=replace(
                    facts.parsed, folder_title=show_name, season_name=part_name, inside=None
                ),
            )
            for facts in group.files
        )
        part = Group(show_name, group.year, False, files, season_name=part_name)
        found = self._look_up(part)
        best = sure_of(part, found)
        if best is None or best.entry.kind is not TitleKind.SERIES:
            return group, ranked
        show = self._show(conn, tmdb, best.entry.id)
        other = any(  # a show or film that isn't this one may be called so
            each.entry.id != best.entry.id and not _starts_with(each.entry.title, best.entry)
            for each in ranked[:1]
        )
        if show is not None and _of_its_own(conn, part, show, tmdb.season_names(show.id), other):
            return part, found
        most = ranked[0].confidence if ranked else SURE  # its own name says more
        return group, merged(ranked, _less_sure(found, most))

    def _after_its_show(
        self, conn: sqlite3.Connection, group: Group, tmdb: Tmdb
    ) -> tuple[Group, list[Guess]] | None:
        """A file nothing is called as that is an episode or a special, by its own title, of the
        show its name starts with: "Quiet.Hours.The.Night.Train.2016.DVDRip"."""
        whole = whole_name(group, group.files[0].parsed)
        seen: set[int] = set()
        for name in shows_named_first(whole):
            for hit in tmdb.search("tv", name)[:_SHOWS_HITS]:
                if not after_name(whole, hit.title) or hit.id in seen:
                    continue
                seen.add(hit.id)
                series = as_a_shows(group, hit.title)
                show = self._show(conn, tmdb, hit.id)
                if show is None or not _lists(show, series.files):
                    continue
                ranked = self._look_up(any_length(series))  # its title says which it is
                if sure_of(series, ranked) is not None:
                    return series, ranked
        return None

    def _in_parts(
        self, conn: sqlite3.Connection, group: Group, tmdb: Tmdb
    ) -> tuple[Group, list[Guess]] | None:
        """A film's parts that nothing is called as, which are a short series' episodes
        (core/identify.py's `in_parts`): "Tides.of.the.End.Part.2.720p.HDTV". Not while a film
        has that name too, and of that year when the files give one."""
        if (series := in_parts(group)) is None:
            return None
        ranked = self._look_up(series)
        best = sure_of(series, ranked)
        is_show = best is not None and best.entry.kind is TitleKind.SERIES
        show = self._show(conn, tmdb, best.entry.id) if best and is_show else None
        if show is None or not are_all_of(series, show):
            return None
        for film in self._catalog.search_kind(series.query, "movie", year=series.year):
            named = any(after_name(title, series.query) == "" for title in film.titles)
            if named and (None in (series.year, film.year) or series.year == film.year):
                return None
        return series, ranked

    def _pieces_together(
        self,
        conn: sqlite3.Connection,
        found: list[tuple[Group, list[Guess]]],
        tmdb: Tmdb,
        missed: _Missed,
    ) -> list[tuple[Group, list[Guess]]]:
        """What was found, with the films nothing was sure of that are named for one story and a
        piece of it each ("Quiet Hours - The Long Crossing - Part 1" to "Part 3") looked up
        as one. A film's parts can be films of their own, so that's tried first."""
        stories: dict[tuple[PurePath, str], list[tuple[Group, str]]] = defaultdict(list)
        for group, ranked in found:
            cut = last_piece(group.query) if group.movie else None
            if cut and cut[0] and sure_of(group, ranked) is None:
                stories[(group.files[0].path.parent, normalize(cut[0]))].append((group, cut[0]))
        for held in stories.values():
            files = [facts for group, _ in held for facts in group.files]
            if len({facts.parsed.piece for facts in files} - {None}) < 2:
                continue
            first, name = held[0]
            aka = tuple(
                way[0] for group, _ in held for each in group.aka if (way := last_piece(each))
            )
            whole = replace(first, query=name, files=tuple(files), aka=aka)
            parts = [group for group, _ in held]
            others = [each for each in found if not any(each[0] is part for part in parts)]
            try:
                together, ranked = self._identified(conn, whole, tmdb)
            except WebError as error:
                missed.add(whole, [], error)
                found = others
                continue
            if sure_of(together, ranked) is not None:
                found = [*others, (together, ranked)]
        return found

    def _show(self, conn: sqlite3.Connection, tmdb: Tmdb, show_id: int) -> Show | None:
        """A show's list: as the library has it, or else as TMDB does."""
        if show_id not in self._shows:
            row = conn.execute(
                "SELECT id FROM titles WHERE tmdb_type = 'tv' AND tmdb_id = ?", (show_id,)
            ).fetchone()
            self._shows[show_id] = show_of(conn, row["id"]) if row else tmdb.show(show_id)
        return self._shows[show_id]

    def _as_a_season(self, conn: sqlite3.Connection, group: Group, tmdb: Tmdb) -> Group | None:
        """A group as the season its name gives by the season's own: the show is the one on TMDB
        whose folder its folder is in, or whose name its own starts with, and the season the one
        TMDB calls so. None when there's no such show, or it has no such season with the files'
        numbers."""
        for name in [group.inside] if group.inside else shows_named_first(group.query):
            hits = tmdb.search("tv", name)[:_SHOWS_HITS]
            for hit in sorted(hits, key=lambda hit: len(hit.title), reverse=True):
                shows = (hit.title, hit.original_title)
                said = season_words(group, *shows)
                number = season_called(said, tmdb.season_names(hit.id), *shows) if said else None
                show = self._show(conn, tmdb, hit.id) if number else None
                if said and number and show is not None:
                    season = _as_called(conn, group, show, number, said, hit.title)
                    if season is not None:
                        return season
        return None

    def _look_up(self, group: Group) -> list[Guess]:
        """TMDB's shows and films for a group, as guesses: the kind the files look like first
        (films for a film), the other only while none is sure, which spares TMDB half the asking.
        The year the files give is asked for first (maku/catalog.py's `search_kind`). While none
        is sure, or only a part of a film's name is what the file's is, the other ways a name
        reads are asked for too (core/identify.py's `searches`), and a film of a series is looked
        for among all of the series' films: the best of them all is the one. When nothing at all
        is found, the name may be one TMDB writes otherwise ("Harbourline"): what its first word
        finds says how ("Harbour Line"), and the name is asked for that way. Or the show it starts
        with is a guess at least ("The Harbour Line Extra Tides"). Files whose names give TMDB's
        id ("{tmdb-7206}") are that show or film, looked up by it, unless TMDB has no such one."""
        likely, other = search_order(films_first=group.movie)
        if by_id := self._by_id(group, (likely, other)):
            return by_id
        entries: dict[int, Entry] = {}
        ranked: list[Guess] = []
        order: tuple[tuple[Media, bool], ...] = ((likely, True), (other, False))
        for text in searches(group):
            for media, first in order:
                for entry in self._catalog.search_kind(text, media, first=first, year=group.year):
                    entries.setdefault(entry.id, entry)
                ranked = guesses(group, list(entries.values()))
                if (best := sure_of(group, ranked)) is None:
                    continue
                if not group.movie or best.alike >= FILMS_NAME:
                    return ranked
                break  # "Starfall (2015)" may be "Starfall: Ascent"
        if series := films_of(group):
            ranked = guesses(group, list(entries.values()), self._films_of(series))
            if sure_of(group, ranked) is not None:
                return ranked
        first, *rest = group.query.split()
        begun = self._catalog.search(first, films_first=group.movie) if rest and not ranked else []
        if again := respelled(group.query, begun):
            found = self._catalog.search(again, films_first=group.movie, year=group.year)
            ranked = guesses(group, found)
        if not ranked:
            starts = [each for each in begun if _starts_with(group.query, each)]
            ranked = _less_sure(guesses(group, starts), SURE)
        return ranked

    def _films_of(self, series: str) -> list[Entry]:
        """The films of a series, by its name: those TMDB finds that are called so before a name
        of their own, and the rest of their collections."""
        if series not in self._films:
            found = {
                entry.id: entry
                for entry in self._catalog.search_kind(series, "movie")
                if any(after_name(title, series) is not None for title in entry.titles)
            }
            others = [related.id for entry in found.values() for related in entry.related]
            for number in dict.fromkeys(others):
                if number not in found and (entry := self._catalog.entry(number)):
                    found[number] = entry
            self._films[series] = list(found.values())
        return self._films[series]

    def _by_id(self, group: Group, order: tuple[Media, Media]) -> list[Guess]:
        """The show or film whose TMDB id the group's names give, as the one sure guess: of the
        kind the files look like, else of the other, as an id names no kind (core/identify.py's
        `tagged`). None when they give none, or no show or film of that number has their
        names."""
        if group.tmdb_id is None:
            return []
        for media in order:
            found = self._catalog.entry(entry_id(media, group.tmdb_id))
            if found is not None and (guess := tagged(group, found)) is not None:
                return [guess]
        return []

    def choose(
        self,
        conn: sqlite3.Connection,
        file_id: int,
        entry_id: int,
        as_kind: Kind,
        *,
        also: Sequence[int] = (),
        episode: int | None = None,
        season: int | None = None,
        last: int | None = None,
        part: int | None = None,
        other: int | None = None,
        extra: bool = False,
    ) -> int:
        """The owner's choice: this file, and the others that are the same one (`also`), are
        this TMDB show or film (`entry_id`, core/catalog.py), as episodes, a film, or specials.
        `episode` is the file's number when its name has none Maku can use, and `season` the
        season the owner says it's in: then the file goes there (core/placing.py's in_season),
        and so do those of `also` whose names say no season of their own, each by its own number.
        It's pinned, so no rescan undoes it. Returns how many files it placed; one of `also` that
        can't be this one, or that Maku can't place surely, keeps waiting. A special Maku can't
        number still belongs to its show (an extra, say).

        Picked from the show's own list, the file can hold more or less than one episode: `last`
        is the last of several that follow `episode`, and `part` which piece of its one episode it
        is, with `other` the file that holds the other piece of two. `extra` says a special is
        none of the show's list, whatever its name says.

        Raises UnplacedError when the file is an episode Maku can't place, LookupError when TMDB
        has no such show or film (NoKeyError without a key), and WebError when TMDB can't be
        asked right now.
        """
        if part not in (1, 2) or other == file_id:
            other = None  # the other piece of two
        ids = [file_id, *(another for another in also if another not in (file_id, other))]
        kinds = dict.fromkeys(ids, as_kind)
        chosen = _Chosen(
            file_id,
            kinds,
            episode,
            season,
            alike=True,
            last=last,
            part=part,
            other=other,
            extra=extra,
        )
        return self._place(conn, entry_id, chosen).placed

    def look(
        self,
        conn: sqlite3.Connection,
        file_id: int,
        entry_id: int,
        as_kind: Kind,
        *,
        also: Sequence[int] = (),
    ) -> Listing:
        """A guess's show as its own list has it, for the owner to pick the file's episode from:
        every episode and special, which of them the library's other videos hold, and where this
        file is among them: where it sits, when it's matched to this very show already, or else
        where `choose` would put it by its name, with the same `also`. Nothing is saved: a guess
        only looked at leaves no title behind. No list for a film.

        Raises LookupError and WebError as `choose` does."""
        nothing = Listing((), frozenset(), frozenset(), None)
        row = conn.execute(
            """SELECT title_id, season, episode, episode_end, part FROM files
               WHERE id = ? AND gone_at IS NULL""",
            (file_id,),
        ).fetchone()
        if row is None or as_kind is Kind.MOVIE:
            return nothing
        tmdb = self._catalog.tmdb()
        seen = self._seen(conn, entry_id, tmdb)
        if seen is None:
            return nothing
        entry, home = seen
        sits = row["title_id"] == home.title_id
        at = None  # an extra of the show's is none of its list
        if not sits:
            ids = [file_id, *(other for other in also if other != file_id)]
            chosen = _Chosen(file_id, dict.fromkeys(ids, as_kind), None, None, alike=True)
            worked = self._worked_out(conn, entry, home, chosen, tmdb, save=False)
            home = worked.home
            where = next((where for facts, where, _ in worked.placing if facts.id == file_id), None)
            at = Spot(where.season, where.episode, where.last) if where else None
        elif row["season"] is not None and row["episode"] is not None:
            at = Spot(row["season"], row["episode"], row["episode_end"], row["part"])
        show = home.show
        if show is None:
            return nothing
        others = [
            spot
            for other, *spot in conn.execute(
                """SELECT id, season, episode, episode_end FROM files
                   WHERE title_id = ? AND gone_at IS NULL AND season IS NOT NULL
                     AND episode IS NOT NULL""",
                (home.title_id,),
            )
            if other != file_id
        ]
        covered = frozenset(
            (season, number)
            for season, first, end in others
            for number in range(first, (end or first) + 1)
        )
        today = self._now().date()
        upcoming = frozenset(
            (each.season, each.number) for each in show.episodes if not has_aired(show, each, today)
        )
        return Listing(show.episodes, covered, upcoming, at, sits=sits)

    def _seen(
        self, conn: sqlite3.Connection, entry_id: int, tmdb: Tmdb
    ) -> tuple[Entry, _Home] | None:
        """The entry a guess is, and where its files would go, as `_title_for` finds them, with
        nothing saved: the library's title when it has one, or the show as TMDB has it (title 0:
        the library holds none of it yet). None for a film. Raises LookupError when TMDB no longer
        has it."""
        entry = self._catalog.entry(entry_id)
        if entry is None:
            raise LookupError("TMDB no longer has that show or film.")
        media, number = tmdb_of(entry.id)
        if media == "movie":
            return None
        row = conn.execute(
            "SELECT * FROM titles WHERE tmdb_type = 'tv' AND tmdb_id = ?", (number,)
        ).fetchone()
        if row is not None and not due(row, self._now()):
            return entry, _Home(row["id"], show_of(conn, row["id"]))
        found = tmdb.show(number)
        if found is None:
            raise LookupError("TMDB no longer has that show or film.")
        return entry, _Home(row["id"] if row is not None else 0, found, fresh=True)

    def rematch(
        self,
        conn: sqlite3.Connection,
        title_id: int,
        file_id: int,
        entry_id: int,
        as_kind: Kind,
        *,
        episode: int | None = None,
        season: int | None = None,
    ) -> Placed:
        """The owner's new match for a whole title, chosen for one of its files (`file_id`, its
        first episode as maku/review.py shows it): every file of the title is this show or film.
        The files of that file's kind become `as_kind`; the others keep theirs, so a series'
        specials stay specials. A file that doesn't fit the entry waits for the owner. `episode`
        and `season` are that one file's, as `choose` takes them: the others go by their names.

        Raises LookupError when the file isn't the title's, and otherwise as `choose` does.
        """
        rows = conn.execute(
            """SELECT f.id, f.season, t.kind FROM files AS f
               JOIN titles AS t ON t.id = f.title_id
               WHERE f.title_id = ? AND f.gone_at IS NULL""",
            (title_id,),
        ).fetchall()
        now = {row["id"]: _kind_of(row) for row in rows}
        if file_id not in now:
            raise LookupError("That file isn't one of the title's.")
        shown = now[file_id]
        kept = {other for other, kind in now.items() if kind is not shown}
        kinds = {file_id: as_kind} | {
            other: kind if other in kept else as_kind for other, kind in now.items()
        }
        chosen = _Chosen(file_id, kinds, episode, season, alike=False)
        return self._place(conn, entry_id, chosen, kept=kept)

    def _place(
        self, conn: sqlite3.Connection, entry_id: int, chosen: _Chosen, kept: Collection[int] = ()
    ) -> Placed:
        """Places the files of the owner's choice in a show or film, pinned, as `_worked_out`
        says, with what else the owner said of their file: its piece, and the file that holds its
        other one, which goes where it does."""
        tmdb = self._catalog.tmdb()
        entry = self._catalog.entry(entry_id)
        home = self._title_for(conn, entry, tmdb) if entry else None
        if entry is None or home is None:
            raise LookupError("TMDB no longer has that show or film.")
        worked = self._worked_out(conn, entry, home, chosen, tmdb, kept)
        if worked.stuck is not None:
            raise UnplacedError(worked.stuck)
        home, placing, file_id = worked.home, worked.placing, chosen.file_id
        own = next((where for facts, where, _ in placing if facts.id == file_id), None)
        pieces: dict[int, int] = {}
        if own is not None and chosen.part is not None:  # a piece is one of an episode's
            pieces[file_id] = chosen.part
            if chosen.other is not None and (others := _facts(conn, [chosen.other])):
                placing.append((others[0], own, chosen.kinds[file_id]))
                pieces[chosen.other] = 3 - chosen.part
        stamp = self._now().isoformat()
        named = _facts(conn, [file_id])  # the owner's file, as its own name reads
        had = conn.execute("SELECT title_id FROM files WHERE id = ?", (file_id,)).fetchone()
        joined = had is None or had["title_id"] != home.title_id
        with conn:
            for facts, where, as_kind in placing:
                conn.execute(
                    """UPDATE files SET title_id = ?, entry_id = ?, season = ?, episode = ?,
                              episode_end = ?, part = ?, matched = 'sure', confidence = 100,
                              pinned = 1, identified_at = ?
                       WHERE id = ?""",
                    (
                        home.title_id,
                        entry.id,
                        where.season if where else _extras_season(as_kind, home),
                        where.episode if where else None,
                        where.last if where else None,
                        pieces.get(facts.id),
                        stamp,
                        facts.id,
                    ),
                )
            if home.film and named:
                _call(conn, home, chosen.kinds[file_id], named[0], joined=joined)
            for unplaced in worked.unfit:  # one placed before (in a title changed whole) waits now
                conn.execute(
                    """UPDATE files SET title_id = NULL, season = NULL, episode = NULL,
                              episode_end = NULL, part = NULL, matched = 'unsure', pinned = 0,
                              identified_at = ?
                       WHERE id = ? AND matched = 'sure'""",
                    (stamp, unplaced),
                )
        return Placed(len(placing), len(worked.unfit))

    def _worked_out(
        self,
        conn: sqlite3.Connection,
        entry: Entry,
        home: _Home,
        chosen: _Chosen,
        tmdb: Tmdb,
        kept: Collection[int] = (),
        *,
        save: bool = True,
    ) -> _Worked:
        """Where the files of the owner's choice go in the show or film chosen, each with its
        kind, and those that don't fit it. An episode Maku can't place keeps waiting, or waits
        now; so does a file that keeps its own kind (`kept`, in a whole title's change) and
        doesn't fit, and one that only looks the same as the owner's (`chosen.alike`) and can't be
        the entry chosen (`_going_along`), or that Maku can't place surely. One the show's kept
        list can't place has it asked of TMDB again first: it may be newer than the list. Nothing
        is written but that list, and without `save` not that either."""
        file_id, kinds = chosen.file_id, chosen.kinds
        film = home.film or entry.kind is TitleKind.MOVIE or kinds[file_id] is Kind.MOVIE
        files = [_as_chosen(facts, entry, kinds[facts.id]) for facts in _facts(conn, list(kinds))]
        if chosen.alike:
            files = _going_along(files, file_id, entry, film=film)
        wheres: dict[int, Placement | None] = {facts.id: None for facts in files}
        lost = set[int]()
        if not film:
            wheres, lost = self._chosen_places(conn, files, chosen, entry, home, tmdb)
            meant = {file_id} if chosen.extra else set[int]()  # an extra is none of the list
            unplaced = [each for each, where in wheres.items() if where is None]
            if set(unplaced) - meant and not home.fresh:
                home = self._afresh(conn, entry, home, tmdb, save=save)
                wheres, lost = self._chosen_places(conn, files, chosen, entry, home, tmdb)
        placing: list[tuple[FileFacts, Placement | None, Kind]] = []
        unfit: list[int] = []
        stuck: str | None = None
        for facts in files:
            as_kind, where, own = kinds[facts.id], wheres[facts.id], facts.id == file_id
            has_to_fit = as_kind is Kind.EPISODE or facts.id in kept or (chosen.alike and not own)
            if where is None and has_to_fit and not film:
                if own:
                    number = chosen.episode or facts.parsed.episode
                    season = chosen.season if as_kind is Kind.EPISODE else None
                    lost_ = file_id in lost
                    stuck = _which_episode(entry, home, facts.parsed, number, season, lost_)
                else:
                    unfit.append(facts.id)
                continue
            placing.append((facts, where, as_kind))
        return _Worked(home, placing, unfit, stuck)

    def _chosen_places(
        self,
        conn: sqlite3.Connection,
        files: list[FileFacts],
        chosen: _Chosen,
        entry: Entry,
        home: _Home,
        tmdb: Tmdb,
    ) -> tuple[dict[int, Placement | None], set[int]]:
        """Where files the owner chose a show for go in it, by the numbers and the season the owner
        gives, or else by their names: the season goes for the others whose names say none of
        their own too, and the number for the other pieces of a special. And those of them whose
        numbers don't say where in the show they are. What else the owner says of their file
        counts over its name: the last of the episodes it holds, or that it's an extra, none of
        the list."""
        first = next(facts.parsed for facts in files if facts.id == chosen.file_id)
        episode = chosen.episode
        if episode is not None:
            files = [
                _numbered(facts, episode, chosen.last) if facts.id == chosen.file_id else facts
                for facts in files
            ]
        in_seasons, lost = self._in_their_seasons(conn, files, entry, home, tmdb)
        by_names = _places(conn, in_seasons, entry, home, lost)
        clashing = _clashes(in_seasons, by_names, home.show) if chosen.alike else set[int]()
        together = {
            facts.parsed.episode
            for facts in in_seasons
            if facts.parsed.episode is not None and _season_told(facts, chosen) is not None
        }
        wheres: dict[int, Placement | None] = {}
        for facts in in_seasons:
            its, own = facts, facts.id == chosen.file_id
            numbered = own and episode is not None
            if episode is not None and chosen.alike and not own:
                numbered = facts.id not in by_names.titled and pieces_of_one(first, facts.parsed)
                its = _numbered(facts, episode) if numbered else facts
            told = _season_told(facts, chosen)
            if (facts.id in clashing and not own) or (own and chosen.extra):
                wheres[facts.id] = None
            elif told is not None:
                show = home.show
                wheres[facts.id] = in_season(its.parsed, show, told, together) if show else None
            elif numbered:
                unsaid = facts.id in lost
                wheres[facts.id] = None if unsaid else _placement(its, entry, home)
            else:
                wheres[facts.id] = by_names.places[facts.id]
        return wheres, lost

    def _in_their_seasons(
        self,
        conn: sqlite3.Connection,
        files: list[FileFacts],
        entry: Entry,
        home: _Home,
        tmdb: Tmdb,
    ) -> tuple[list[FileFacts], set[int]]:
        """Files the owner chose a show for, read as a scan reads them: in the season their names
        or folders call by its own name ("Outer Isles"). And those of them whose numbers don't say
        where in the show they are."""
        show = home.show
        if show is None:
            return files, set()
        names = tmdb.season_names(show.id)
        read = {facts.id: facts for facts in files}
        lost: set[int] = set()
        for whole in group_files(files):
            for group in _by_their_folders(whole, show, names):
                if season := _as_its_season(conn, group, show, names):
                    read |= {facts.id: facts for facts in season.files}
                elif a_part_of(group, entry):
                    lost |= _not_counted_on(conn, group, show, names)
        return list(read.values()), lost

    def keep(self, conn: sqlite3.Connection, file_id: int) -> bool:
        """The owner says a video's match is right as it is: it stays where it is, pinned as
        their own choice, so no rescan undoes it. False when the library holds no such video with
        a match."""
        with conn:
            kept = conn.execute(
                """UPDATE files SET matched = 'sure', confidence = 100, pinned = 1,
                          identified_at = ?
                   WHERE id = ? AND title_id IS NOT NULL AND gone_at IS NULL""",
                (self._now().isoformat(), file_id),
            ).rowcount
        return kept == 1

    def ignore(self, conn: sqlite3.Connection, file_id: int) -> None:
        """The owner says it's no series or film: Maku leaves it out, and no rescan asks
        again."""
        with conn:
            conn.execute(
                """UPDATE files SET title_id = NULL, season = NULL, episode = NULL,
                          episode_end = NULL, part = NULL, matched = 'ignored', pinned = 1,
                          identified_at = ?
                   WHERE id = ?""",
                (self._now().isoformat(), file_id),
            )

    def unignore(self, conn: sqlite3.Connection, file_id: int) -> None:
        """The owner takes that back: the file waits for a match again, and the next scan looks
        it up afresh."""
        with conn:
            conn.execute(
                """UPDATE files SET matched = 'none', pinned = 0, identified_at = NULL
                   WHERE id = ? AND matched = 'ignored'""",
                (file_id,),
            )

    def search(
        self, conn: sqlite3.Connection, file_id: int, text: str, kind: Kind | None = None
    ) -> list[Guess]:
        """What there is by a name the owner typed, for them to pick from: all that TMDB finds,
        however little it's like the file, scored as what they say the file is (`kind`). A year
        typed after the name ("Starfall 1962", "Starfall (1962)") asks TMDB for that year's too,
        however far down the rest of that name TMDB ranks it. While none is sure, the name is
        looked up as a file's is, and as one of its show's seasons ("The Harbour Line Outer
        Isles", or "Outer Isles" for a file in The Harbour Line's folder)."""
        facts, typed = _facts(conn, [file_id]), text.strip()
        if not facts or not typed:
            return []
        if kind is not None:
            facts = [replace(each, parsed=replace(each.parsed, kind=kind)) for each in facts]
        parsed = facts[0].parsed
        movie = parsed.kind in (Kind.MOVIE, Kind.DVD)  # a disc is looked up as a film is
        inside = next((group.inside for group in group_files(facts)), None)
        group = Group(typed, parsed.year, movie, tuple(facts), inside=inside, dated=parsed.dated)
        entries = self._catalog.typed(typed, films_first=movie)
        found = guesses(group, entries, least=0)
        name, year = with_year(typed)
        if year is not None:
            group = replace(group, query=name, year=year, aka=(typed,))
            dated = self._catalog.typed(name, films_first=movie, year=year)
            found = merged(found, guesses(group, dated, entries, least=0))
        if sure_of(group, found) is None:
            found = merged(found, self._look_up(group))
        if not movie and sure_of(group, found) is None:
            season = self._as_a_season(conn, group, self._catalog.tmdb())
            found = merged(found, self._look_up(season)) if season else found
        return found

    def _link_unlinked(self, conn: sqlite3.Connection) -> None:
        """The entries files are matched to that Maku has no links of, linked now so their
        franchises form: a film's collection. One in none is asked about again, from the kept
        answers while they last."""
        rows = conn.execute(
            """SELECT DISTINCT entry_id FROM files
               WHERE entry_id IS NOT NULL AND gone_at IS NULL
                 AND entry_id NOT IN (SELECT id FROM entries)"""
        ).fetchall()
        for row in rows:
            if entry := self._catalog.entry(row["entry_id"]):
                save_entry(conn, entry, self._now())

    def _settle(
        self,
        conn: sqlite3.Connection,
        group: Group,
        ranked: list[Guess],
        tmdb: Tmdb,
        missed: _Missed,
    ) -> tuple[int, int]:
        """Matches one group's files, or leaves them for the owner. Returns (sure, unsure). A
        file the show's kept list can't place has the list asked of TMDB again first: it may be
        an episode newer than the list ("S03E05" the day it airs). A special that can't be looked
        up by its own name just now holds up none of the others: it's `missed` alone."""
        best = None if group.disc else sure_of(group, ranked)
        home = self._title_for(conn, best.entry, tmdb) if best else None
        if best is None or home is None:
            return self._write(conn, group, ranked, self._by_own_names(conn, group, None, {}, tmdb))
        entry = best.entry
        if home.film or home.show is None:  # a file is the whole title, or a part of it
            settled = {facts.id: _Settled(best, home, ranked) for facts in group.files}
            return self._write(conn, group, ranked, settled)
        names = tmdb.season_names(home.show.id)
        parts = _by_their_folders(group, home.show, names)
        if len(parts) > 1:
            apart = [self._settle(conn, part, ranked, tmdb, missed) for part in parts]
            return sum(sure for sure, _ in apart), sum(unsure for _, unsure in apart)
        [group] = parts
        part = a_part_of(group, entry) and not _as_its_season(conn, group, home.show, names)
        if part and (apart := self._by_part_name(group, entry)):
            return self._settle(conn, *apart, tmdb, missed)
        files, told = _told(conn, group, entry, home, names)
        if None in told.places.values() and not home.fresh:
            home = self._afresh(conn, entry, home, tmdb)
            files, told = _told(conn, group, entry, home, names)
        clashing = _clashes(files, told, home.show)
        settled = {
            facts.id: _Settled(best, home, ranked, where)
            for facts in files
            if (where := told.places[facts.id]) is not None and facts.id not in clashing
        }
        asked = [
            facts
            for facts in files
            if facts.id not in clashing and (facts.id not in settled or facts.id in told.doubtful)
        ]
        specials = replace(group, files=tuple(asked))
        try:
            settled |= self._by_own_names(conn, specials, entry, settled, tmdb)
        except WebError as error:
            missed.add(specials, ranked, error)
            group = replace(group, files=tuple(f for f in group.files if f not in asked))
        return self._write(conn, group, ranked, settled)

    def _write(
        self,
        conn: sqlite3.Connection,
        group: Group,
        ranked: list[Guess],
        settled: Mapping[int, _Settled],
    ) -> tuple[int, int]:
        """A group's files put where they go (`settled`, by their id), and the rest left for the
        owner with the group's guesses. Returns (sure, unsure)."""
        stamp = self._now().isoformat()
        with conn:
            for facts in group.files:
                if found := settled.get(facts.id):
                    _place(conn, facts, found, stamp)
                else:
                    _mark_unsure(conn, [facts], ranked, stamp)
        sure = sum(facts.id in settled for facts in group.files)
        return sure, len(group.files) - sure

    def _by_part_name(self, group: Group, show: Entry) -> tuple[Group, list[Guess]] | None:
        """A folder listed among a show's parts that is a title of its own ("Glass Orchard\\02 -
        Winter Harvest"), with its guesses. None when it's the show's."""
        if group.season_name is None:
            return None
        named = f"{group.query}: {group.season_name}"
        apart = replace(group, query=named, season_name=None)
        ranked = self._look_up(apart)
        best = sure_of(apart, ranked)
        return (apart, ranked) if best is not None and best.entry.id != show.id else None

    def _by_own_names(
        self,
        conn: sqlite3.Connection,
        group: Group,
        series: Entry | None,
        settled: Mapping[int, _Settled],
        tmdb: Tmdb,
    ) -> dict[int, _Settled]:
        """A series' specials (`group`) its list doesn't name the way the files do ("Special 05 -
        Fog Bound"), each looked up by its own name: the film, or the show of one episode, that
        TMDB knows it as, sure. A number after the name ("… Part 2") is first read as the name's,
        then as a piece of it."""
        found: dict[int, _Settled] = {}
        for numbered in (False, True):
            named: dict[str, list[FileFacts]] = defaultdict(list)
            for facts in group.files:
                if facts.id not in found and (read := _by_own_name(facts, numbered=numbered)):
                    named[normalize(read.parsed.episode_title or "")].append(read)
            for held in named.values():
                found |= self._own_name(conn, group, held, series, tmdb)
        return {file_id: its for file_id, its in found.items() if not _taken(its, settled)}

    def _own_name(
        self,
        conn: sqlite3.Connection,
        group: Group,
        held: Sequence[FileFacts],
        series: Entry | None,
        tmdb: Tmdb,
    ) -> dict[int, _Settled]:
        """The files of one special, looked up by its own name, read as the series' ("The Harbour
        Line: Fog Bound"): a one-off, whole or in pieces. Another film can have a special's own
        name, so it's this one only when TMDB calls it the series' too."""
        title = held[0].parsed.episode_title
        years = (facts.parsed.dated or facts.parsed.year for facts in held)
        year = next((year for year in years if year), None)
        named = Group(f"{group.query}: {title}", year, False, tuple(held), group.query)
        ranked = self._look_up(named)
        best = sure_of(named, ranked)
        if best is None or (series is not None and best.entry.id == series.id):
            return {}
        entry = best.entry
        if entry.episodes != 1 or not any(after_name(each, group.query) for each in entry.titles):
            return {}  # which of its episodes the file is, its name doesn't say
        home = self._title_for(conn, entry, tmdb)
        if home is None:
            return {}
        if home.film:  # TMDB has no word for a special that's a film: Maku keeps its own
            home = replace(home, special=True)
            return {facts.id: _Settled(best, home, ranked) for facts in held}
        found: dict[int, _Settled] = {}
        for facts in held:
            if facts.parsed.episode is not None and facts.parsed.piece is None:
                continue  # it has no second
            only = replace(facts.parsed, kind=Kind.EPISODE, episode=None)
            if where := _placement(replace(facts, parsed=only), entry, home):
                found[facts.id] = _Settled(best, home, ranked, where)
        return found

    def _title_for(self, conn: sqlite3.Connection, entry: Entry, tmdb: Tmdb) -> _Home | None:
        """The library's title for an entry, made or refreshed, with its TMDB show's episodes;
        None when TMDB no longer has it."""
        save_entry(conn, entry, self._now())
        media, number = tmdb_of(entry.id)
        return self._tmdb_title(conn, entry, media, number, tmdb)

    def _tmdb_title(
        self, conn: sqlite3.Connection, entry: Entry, media: Media, number: int, tmdb: Tmdb
    ) -> _Home | None:
        row = conn.execute(
            "SELECT * FROM titles WHERE tmdb_type = ? AND tmdb_id = ?", (media, number)
        ).fetchone()
        if media == "movie":
            film = tmdb.film(number)
            if film is None:
                return None
            return _Home(_save_film(conn, row, film, entry, self._now()), film=True)
        if row is not None and not due(row, self._now()):
            return _Home(row["id"], show_of(conn, row["id"]))
        found = tmdb.show(number)
        if found is None:
            return None
        title_id = save_show(conn, found, TitleKind.SERIES, entry.id, self._now())
        return _Home(title_id, found, fresh=True)

    def _afresh(
        self, conn: sqlite3.Connection, entry: Entry, home: _Home, tmdb: Tmdb, *, save: bool = True
    ) -> _Home:
        """A show's home with its episode list asked of TMDB again now, however recently it was
        (`due`); as it was when TMDB no longer has the show. Without `save`, the list is only
        looked at: the library keeps the one it has."""
        found = tmdb.show(tmdb_of(entry.id)[1])
        if found is None:
            return home
        if not save:
            return _Home(home.title_id, found, fresh=True)
        title_id = save_show(conn, found, TitleKind.SERIES, entry.id, self._now())
        return _Home(title_id, found, fresh=True)


def save_show(
    conn: sqlite3.Connection,
    show: Show,
    kind: TitleKind,
    entry_id: int | None,
    now: datetime,
) -> int:
    """Stores a TMDB show and its whole episode list. A title's kind is never narrowed: a show
    first found as a series stays one when its specials turn up."""
    with conn:
        row = conn.execute(
            f"""INSERT INTO titles (kind, name, year, released, tmdb_type, tmdb_id, entry_id,
                                    airing, poster, backdrop, checked_at, {_ABOUT})
                VALUES (?, ?, ?, ?, 'tv', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (tmdb_type, tmdb_id) DO UPDATE SET
                    name = excluded.name, year = excluded.year, released = excluded.released,
                    airing = excluded.airing, poster = excluded.poster,
                    backdrop = excluded.backdrop, checked_at = excluded.checked_at,
                    entry_id = COALESCE(titles.entry_id, excluded.entry_id),
                    kind = CASE WHEN titles.kind = 'series' THEN 'series' ELSE excluded.kind END,
                    {_ABOUT_UPDATED}
                RETURNING id""",  # noqa: S608 - only column names go in
            (
                kind.value,
                show.title,
                show.year,
                show.first_aired.isoformat() if show.first_aired else None,
                show.id,
                entry_id,
                int(show.airing),
                show.poster,
                show.backdrop,
                now.isoformat(),
                *_about(
                    show.overview,
                    show.genres,
                    show.studio,
                    show.status,
                    show.last_aired,
                    show.minutes,
                ),
            ),
        ).fetchone()
        title_id: int = row["id"]
        conn.execute("DELETE FROM episodes WHERE title_id = ?", (title_id,))
        conn.executemany(
            "INSERT INTO episodes (title_id, season, number, name, aired, minutes, overview, still)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    title_id,
                    e.season,
                    e.number,
                    e.title,
                    e.aired.isoformat() if e.aired else None,
                    e.minutes,
                    e.overview,
                    e.still,
                )
                for e in show.episodes
            ],
        )
    return title_id


# What a title's About panel shows, as kept on its row (migration 23).
_ABOUT = "overview, genres, studio, status, ended, minutes"
_ABOUT_UPDATED = ", ".join(f"{column} = excluded.{column}" for column in _ABOUT.split(", "))


def _about(
    overview: str | None,
    genres: tuple[str, ...],
    studio: str | None,
    status: str | None,
    ended: date | None,
    minutes: int | None,
) -> tuple[str | None, str | None, str | None, str | None, str | None, int | None]:
    """A title's About columns, as stored."""
    return (
        overview,
        json.dumps(list(genres), ensure_ascii=False) if genres else None,
        studio,
        status,
        ended.isoformat() if ended else None,
        minutes,
    )


def _save_film(
    conn: sqlite3.Connection,
    row: sqlite3.Row | None,
    film: Film,
    entry: Entry,
    now: datetime,
) -> int:
    return save_film(conn, film, entry.id if row is None else row["entry_id"], now)


def save_film(conn: sqlite3.Connection, film: Film, entry_id: int | None, now: datetime) -> int:
    """Stores a TMDB film, as identifying finds it or a weekly look again brings it up to date."""
    with conn:
        saved = conn.execute(
            f"""INSERT INTO titles (kind, name, year, released, tmdb_type, tmdb_id, entry_id,
                                    poster, backdrop, checked_at, {_ABOUT})
                VALUES ('movie', ?, ?, ?, 'movie', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (tmdb_type, tmdb_id) DO UPDATE SET
                    name = excluded.name, year = excluded.year, released = excluded.released,
                    poster = excluded.poster, backdrop = excluded.backdrop,
                    checked_at = excluded.checked_at,
                    entry_id = COALESCE(titles.entry_id, excluded.entry_id),
                    {_ABOUT_UPDATED}
                RETURNING id""",  # noqa: S608 - only column names go in
            (
                film.title,
                film.year,
                film.released.isoformat() if film.released else None,
                film.id,
                entry_id,
                film.poster,
                film.backdrop,
                now.isoformat(),
                *_about(film.overview, film.genres, film.studio, film.status, None, film.minutes),
            ),
        ).fetchone()
    title_id: int = saved["id"]
    return title_id


def save_entry(conn: sqlite3.Connection, entry: Entry, now: datetime) -> None:
    """Keeps what TMDB says of an entry (its names, for search; the rest for a franchise's page)
    and how it relates to others, the films of its collection: what ties a franchise together
    (maku/core/franchise.py)."""
    with conn:
        write_entry(conn, entry.id, entry, now)


def write_entry(conn: sqlite3.Connection, number: int, entry: Entry | None, now: datetime) -> None:
    """`save_entry`, within the caller's transaction. None keeps that TMDB no longer has entry
    `number`; the links it had stay, as they still tie the library's titles."""
    conn.execute(
        """INSERT OR REPLACE INTO entries
           (id, name, names, kind, status, started, episodes, cover, checked_at,
            description, genres, studio, ended, minutes, collection)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            number,
            entry.title if entry else None,
            json.dumps(entry.titles, ensure_ascii=False) if entry else None,
            entry.kind.value if entry and entry.kind else None,
            entry.status if entry else None,
            entry.start.isoformat() if entry and entry.start else None,
            entry.episodes if entry else None,
            entry.cover if entry else None,
            now.isoformat(),
            entry.description if entry else None,
            json.dumps(list(entry.genres), ensure_ascii=False) if entry and entry.genres else None,
            entry.studio if entry else None,
            entry.end.isoformat() if entry and entry.end else None,
            entry.minutes if entry else None,
            entry.collection if entry else None,
        ),
    )
    if entry is None:
        return
    conn.execute("DELETE FROM entry_links WHERE entry_id = ?", (entry.id,))
    conn.executemany(
        """INSERT OR IGNORE INTO entry_links (entry_id, related_id, relation)
           VALUES (?, ?, ?)""",
        [(entry.id, related.id, related.relation) for related in entry.related],
    )


def _lists(show: Show, files: Sequence[FileFacts]) -> bool:
    """Whether a show lists every one of some files by its own title: at its own number, where it
    has one, and as a special, of the year its name gives, where it can't be an episode."""
    numbered = {
        facts.id: place(facts.parsed, show, minutes=facts.minutes)
        for facts in files
        if facts.parsed.episode is not None
    }
    told = by_titles(files, numbered, show)
    aired = {(each.season, each.number): each.aired for each in show.episodes}
    for facts in files:
        where, year = told.places.get(facts.id), facts.parsed.dated
        if where is None or facts.id not in told.titled:
            return False
        if facts.id in numbered:
            if where != numbered[facts.id]:
                return False
            continue
        day = aired.get((where.season, where.episode))
        if facts.parsed.kind is Kind.SPECIAL and where.season != 0:
            return False
        if year and day and abs(day.year - year) > 1:
            return False
    return True


def _named_after(entry: Entry, theirs: _Theirs) -> bool:
    """Whether an entry goes by the name of the show that files may be of, or starts with it."""
    show = theirs.group.query
    return any(after_name(title, show) is not None for title in entry.titles)


def _or_theirs(
    group: Group, ranked: list[Guess], theirs: _Theirs | None
) -> tuple[Group, list[Guess]]:
    """A group and its guesses, or while none is sure the show it may be of as well: surely that
    one's when the group goes by its name in short, and else one more guess, behind the films a
    film may be."""
    if theirs is None or sure_of(group, ranked) is not None:
        return group, ranked
    if short_for(group.query, theirs.group.query):
        return theirs.group, theirs.ranked
    [best, *_] = theirs.ranked
    film = group.movie and not maybe_an_episode(group)
    most = min(best.confidence, _A_FILMS_SHOW if film else SURE - 1)
    called = normalize(group.query) == normalize(theirs.group.query)
    said = best.reasons if called else ("It's in this series' folder",)
    return group, merged(ranked, [replace(best, confidence=most, reasons=said)])


def _kind_of(row: sqlite3.Row) -> Kind:
    """What a placed file is now, from its record and its title's (`season` and `kind`): a film,
    a special (season 0), or an episode."""
    if row["kind"] == "movie" or row["season"] is None:
        return Kind.MOVIE
    return Kind.SPECIAL if row["season"] == 0 else Kind.EPISODE


def _placement(facts: FileFacts, entry: Entry, home: _Home) -> Placement | None:
    """Where a file of `entry` sits in its show, or None when Maku can't tell surely."""
    if home.show is None:
        return None
    parsed = facts.parsed
    one_off = parsed.episode is None and parsed.aired is None and entry.episodes == 1
    if parsed.kind is Kind.EPISODE and one_off:
        parsed = replace(parsed, episode=1)  # its only episode
    return place(parsed, home.show, entry, facts.minutes)


def _told(
    conn: sqlite3.Connection, group: Group, entry: Entry, home: _Home, names: Mapping[int, str]
) -> tuple[Sequence[FileFacts], Told]:
    """A group's files as they're read in their show, and where they sit in it: in the season its
    name gives by the season's own (`names`), or by their numbers and titles, as far as those say
    where in the show a part of it is."""
    lost: set[int] = set()  # episodes of a part of the show, and nothing says which part
    if home.show is not None:
        if season := _as_its_season(conn, group, home.show, names):
            group = season
        elif a_part_of(group, entry):
            lost = _not_counted_on(conn, group, home.show, names)
    return group.files, _places(conn, group.files, entry, home, lost)


def _places(
    conn: sqlite3.Connection,
    files: Sequence[FileFacts],
    entry: Entry,
    home: _Home,
    lost: Collection[int] = (),
) -> Told:
    """Where files of `entry` sit in its show, by their numbers and their own titles: those tell
    together with every video of the title in the same folders, the ones placed before too, so a
    file identified on its own goes as they did. `lost` are the files whose numbers say nothing."""
    if home.show is None:
        return Told({facts.id: None for facts in files})
    ids = {facts.id for facts in files}
    every = [*files, *(facts for facts in _beside(conn, files, home) if facts.id not in ids)]
    read = as_numbered(every, home.show)
    every = [replace(facts, parsed=read.get(facts.id, facts.parsed)) for facts in every]
    numbered = {f.id: None if f.id in lost else _placement(f, entry, home) for f in every}
    told = by_titles(every, numbered, home.show)
    places = {file_id: told.places[file_id] for file_id in ids}
    return Told(places, told.titled & ids, told.doubtful & ids)


def _beside(conn: sqlite3.Connection, files: Iterable[FileFacts], home: _Home) -> list[FileFacts]:
    """The title's videos in the folders of these files, by their names, and in the season
    folders beside theirs ("[Group] Show (S01-S07)\\Show Season 02"): a release counts them all
    one way. Only the title's: other shows' share a library's folder."""
    releases = {
        facts.path.parent if facts.parsed.folder_season is None else facts.path.parent.parent
        for facts in files
    }
    found: dict[int, FileFacts] = {}
    for release in releases:
        inside = str(release).rstrip("\\/") + "\\"
        rows = conn.execute(
            """SELECT id, path, duration FROM files
               WHERE gone_at IS NULL AND title_id = ? AND lower(substr(path, 1, ?)) = lower(?)""",
            (home.title_id, len(inside), inside),
        ).fetchall()
        for row in rows:
            path = PureWindowsPath(row["path"])
            above = {str(folder).casefold() for folder in (path.parent, path.parent.parent)}
            if str(release).casefold() in above:
                found[row["id"]] = _known(row)
    return list(found.values())


def _known(row: sqlite3.Row) -> FileFacts:
    """A file as its record has it: what its name says, and how long it is."""
    path = PureWindowsPath(row["path"])
    minutes = row["duration"] / 60 if row["duration"] else None
    return FileFacts(row["id"], path, _read(path, minutes), minutes)


@lru_cache(maxsize=4096)
def _read(path: PureWindowsPath, minutes: float | None) -> ParsedName:
    """A file's name, read once: each of a show's groups looks at the files beside its own."""
    return parse_name(path, minutes)


def _by_their_folders(group: Group, show: Show, names: Mapping[int, str]) -> list[Group]:
    """A group as one for each folder that's called as a season of its show and says nothing of
    the show ("Outer Isles\\The Harbour Line - 05"), by the seasons' own names (`names`), and one
    for the files that aren't in any."""
    if group.season_name or not names:
        return [group]
    shows = (show.title, show.original_title)
    parts: dict[str | None, list[FileFacts]] = defaultdict(list)
    for facts in group.files:
        folder = facts.parsed.folder_title
        apart = folder and _season(facts.parsed) is None and a_number(folder) is None
        called = apart and folder and seasons_called(folder, names, *shows)
        parts[folder if called else None].append(facts)
    return [
        replace(group, files=tuple(files), season_name=folder) for folder, files in parts.items()
    ]


def _as_its_season(
    conn: sqlite3.Connection, group: Group, show: Show, names: Mapping[int, str]
) -> Group | None:
    """A group as the season of its show it's named for, by the season's own name as TMDB gives it
    (`names`), or its number: "The Harbour Line\\02 - Outer Isles", "The Harbour Line\\2". None
    when it names none, its files say their season themselves, or their numbers run past the
    season's: then they count on through the show."""
    if all(_season(facts.parsed) is not None for facts in group.files):
        return None
    shows = (show.title, show.original_title)
    said = season_words(group, *shows)
    season = season_called(said, names, *shows) if said else None
    return _as_called(conn, group, show, season, said) if said and season else None


def _as_called(
    conn: sqlite3.Connection,
    group: Group,
    show: Show,
    season: int,
    said: str,
    title: str | None = None,
) -> Group | None:
    """A group as the season of a show it's called (`said`), by its files' numbers, which are the
    season's; or, called by the season's own name and not its number, a whole series', that
    starts with it and goes on into the seasons after it ("The Harbour Line Storm Quest - 104").
    With `title`, it's looked up by the show's. None when they're neither."""
    numbers = _numbers_with(conn, group)
    if _fits(numbers, show, season):
        return as_season(group, season, title)
    if a_number(said) is None and goes_on_from(numbers, show, season):
        return as_season(group, season, title, goes_on=True)
    return None


def _numbers_with(conn: sqlite3.Connection, group: Group) -> set[int]:
    """The numbers of a group's files that give no season, and of those kept with them under the
    same name."""
    folders = {facts.path.parent for facts in group.files}
    titles = {normalize(facts.parsed.title or "") for facts in group.files}
    return {
        number
        for facts in _in_parts(conn, group.files)
        if facts.path.parent in folders
        and normalize(facts.parsed.title or "") in titles
        and facts.parsed.kind is Kind.EPISODE
        and _season(facts.parsed) is None
        and (number := facts.parsed.episode_end or facts.parsed.episode) is not None
    }


def _fits(numbers: Collection[int], show: Show, season: int) -> bool:
    """Whether numbers can be those of one of a show's seasons: from 1 in it, or counted through
    the show."""
    before = sum(1 for episode in show_episodes(show) if episode.season < season)
    size = len(show.season(season))
    return any(all(first < number <= first + size for number in numbers) for first in (0, before))


def _not_counted_on(
    conn: sqlite3.Connection, group: Group, show: Show, names: Mapping[int, str]
) -> set[int]:
    """The episodes named for a show's parts whose numbers don't say where in the show they are
    (see counted_on), told by every video in their folders and the ones beside them. A folder
    that only may be a part's, by its name ("The Harbour Line\\Outer\\The Harbour Line - 05"),
    counts as one when the show's seasons have names of their own (`names`)."""
    files = group.files
    listed = any(list_number(facts.path.parent.name) is not None for facts in files)
    named = listed or have_names(names, show.title, show.original_title)
    if group.season_name and not named:
        return set()
    counted = counted_on(_in_parts(conn, files), show, names)
    return {
        facts.id
        for facts in files
        if facts.parsed.kind is Kind.EPISODE and _season(facts.parsed) is None
    } - counted


def _in_parts(conn: sqlite3.Connection, files: Sequence[FileFacts]) -> list[FileFacts]:
    """Files with every other video in their folders and the ones beside those."""
    known = {facts.id: facts for facts in files}
    for folder in {facts.path.parent.parent for facts in files}:
        inside = str(folder).rstrip("\\/") + "\\"
        rows = conn.execute(
            """SELECT id, path, duration FROM files
               WHERE gone_at IS NULL AND lower(substr(path, 1, ?)) = lower(?)""",
            (len(inside), inside),
        ).fetchall()
        for row in rows:
            within = PureWindowsPath(row["path"]).parent.parent
            if str(within).casefold() == str(folder).casefold() and row["id"] not in known:
                known[row["id"]] = _known(row)
    return list(known.values())


def _of_its_own(
    conn: sqlite3.Connection, part: Group, show: Show, names: Mapping[int, str], other: bool
) -> bool:
    """Whether files in a folder of a show's are its episodes, whatever the folder is called: by
    their own titles, or, unless an`other` title may be called so, by numbers that count through
    the show, in a folder with a word of a season's name ("Outer\\125", by `names`) or on from
    the folders beside it."""
    if by_titles(part.files, {}, show).titled:
        return True
    if other:
        return False
    given = [facts.parsed for facts in part.files if _season(facts.parsed) is not None]
    if len(given) == len(part.files):  # "The Harbour Line\\Outer (Season 2)"
        return all(place(parsed, show) is not None for parsed in given)
    beside, ids = _in_parts(conn, part.files), {facts.id for facts in part.files}
    called = seasons_called(part.season_name or "", names, show.title, show.original_title)
    return ids <= (counted_on(beside, show, names) if called else run_on(beside))


def _call(
    conn: sqlite3.Connection, home: _Home, said: Kind, facts: FileFacts, *, joined: bool
) -> None:
    """What the owner's choice makes of a film, by what they say their file is: "Special or
    extra" calls the film a special, unless the file is an extra by its own name (a film's
    trailer is no special); "Movie", said of a video the film had already, calls it a movie
    again. A video that joins the film (`joined`) as a movie leaves it what it is, but for one
    kept among the library's specials, which makes it one as Maku's own finds do. Part of the
    caller's transaction."""
    special: int | None = None
    if said is Kind.SPECIAL and facts.parsed.kind is not Kind.EXTRA:
        special = 1
    elif said is Kind.MOVIE and not joined:
        special = 0
    elif said is Kind.MOVIE and among_specials(facts.path):
        special = 1
    if special is not None:
        conn.execute("UPDATE titles SET special = ? WHERE id = ?", (special, home.title_id))


def _extras_season(as_kind: Kind, home: _Home) -> int | None:
    """The season of a file with no place in its title's list: a show's extra is one of its
    specials (season 0); a film's file is the whole of it, whatever the owner calls it."""
    return 0 if as_kind is Kind.SPECIAL and not home.film else None


def _as_chosen(facts: FileFacts, entry: Entry, kind: Kind) -> FileFacts:
    """A file as the kind the owner says it is: a film's part ("The Harbour Line - Part 2") as an
    episode of the series called so is its second."""
    told = told_in_parts(facts.parsed, facts.path.stem) if kind is Kind.EPISODE else None
    called = told.best_title if told else None
    if told and called and any(after_name(called, title) == "" for title in entry.titles):
        return replace(facts, parsed=told)
    return replace(facts, parsed=replace(facts.parsed, kind=kind))


def _going_along(
    files: list[FileFacts], file_id: int, entry: Entry, *, film: bool
) -> list[FileFacts]:
    """Of files that look the same, those one choice can be for, made for `file_id`: a show's list
    says where each goes, but a film, or a show of one episode, is that one file, with any other
    pieces of it."""
    first = next((facts.parsed for facts in files if facts.id == file_id), None)
    if first is None:
        return []
    if film or entry.episodes == 1:
        return [f for f in files if f.id == file_id or pieces_of_one(first, f.parsed)]
    return files


def _numbered(facts: FileFacts, episode: int, last: int | None = None) -> FileFacts:
    """A file with the number the owner gives it, and the last of those it holds when they say it
    holds several: a special's is one of season 0's."""
    parsed = replace(facts.parsed, episode=episode, episode_end=last)
    if parsed.kind is Kind.SPECIAL:
        parsed = replace(parsed, season=0)
    return replace(facts, parsed=parsed)


def _season_told(facts: FileFacts, chosen: _Chosen) -> int | None:
    """The season the owner gives a file: theirs, and the others' that look the same whose names
    (and folders) say none of their own. Only an episode has one: a special's is 0."""
    if chosen.season is None or facts.parsed.kind is not Kind.EPISODE:
        return None
    if facts.id == chosen.file_id:
        return chosen.season
    return chosen.season if chosen.alike and _season(facts.parsed) is None else None


def _which_episode(
    entry: Entry,
    home: _Home,
    parsed: ParsedName,
    number: int | None,
    told: int | None,
    unsaid: bool,
) -> str:
    """What to ask the owner about a file Maku can't place as their choice says: its number, and
    its season when they gave one (`told`), its name or folder gives one ("The Harbour Line has no
    season 3 episode 5"), or its number is one of a part's of the show and nothing says which part
    (`unsaid`)."""
    if number is None:
        return "Which episode is it? Maku can't tell from its name."
    show, season = home.show, _season(parsed)
    if show is not None and told is not None:
        held = show.season(told)
        if held:
            count = "1 episode" if len(held) == 1 else f"{len(held)} episodes"
            return f"Which episode is it? Season {told} of {show.title} has {count}."
    if show is not None and (told is not None or unsaid):
        return f"Which season is it? {show.title} has {_seasons(show.seasons)}."
    if season:
        return f"Which episode is it? {entry.title} has no season {season} episode {number}."
    return f"Which episode is it? {entry.title} has no episode {number}."


def _seasons(numbers: Sequence[int]) -> str:
    """A show's seasons in words: "seasons 1 to 3", "only season 1"."""
    if not numbers:
        return "no seasons listed yet"
    if len(numbers) == 1:
        return f"only season {numbers[0]}"
    if list(numbers) == list(range(numbers[0], numbers[-1] + 1)):
        return f"seasons {numbers[0]} to {numbers[-1]}"
    *rest, last = (str(number) for number in numbers)
    return f"seasons {', '.join(rest)} and {last}"


def due(row: sqlite3.Row, now: datetime) -> bool:
    """Whether a show's episode list is old enough to ask TMDB again."""
    checked = row["checked_at"]
    if checked is None:
        return True
    every = AIRING_EVERY if row["airing"] else FINISHED_EVERY
    return now - datetime.fromisoformat(checked) >= every


def _by_own_name(facts: FileFacts, *, numbered: bool) -> FileFacts | None:
    """A series' special read by its own name alone: the release's count of its specials
    ("Special 05", or "03" in a specials folder) says nothing of the entry's. With `numbered`,
    the number the name ends with is no part of it: "The Long Crossing 2" is the second of "The
    Long Crossing". None for a file without such a name, or such a number."""
    title, number = facts.parsed.episode_title or "", None
    if numbered:
        cut = last_piece(title, counted=True)
        if cut is None and (last := _LAST_NUMBER.search(title)):
            cut = title[: last.start()], int(last["number"])
        if cut is None:
            return None
        title, number = cut
    if facts.parsed.kind is not Kind.SPECIAL or not title_words(title):
        return None
    parsed = replace(
        facts.parsed,
        season=None,
        folder_season=None,
        episode=number,
        episode_end=None,
        episode_title=title,
    )
    return replace(facts, parsed=parsed)


_LAST_NUMBER = re.compile(r"(?<=[^\W\d_])\s+(?P<number>\d{1,2})$")


def _taken(its: _Settled, settled: Mapping[int, _Settled]) -> bool:
    """Whether another file is where this one would go: it stays with neither then."""
    if its.where is None:
        return False
    spot = (its.home.title_id, its.where.season, its.where.episode)
    return any(
        (other.home.title_id, other.where.season, other.where.episode) == spot
        for other in settled.values()
        if other.where is not None
    )


def _clashes(files: Sequence[FileFacts], told: Told, show: Show | None) -> set[int]:
    """Files placed on the same episode though their own numbers differ: one of them is placed
    wrongly, so neither is trusted. Copies of one episode carry the same numbers, and stay, and
    so do the copies two folders number their own ways, when their own titles say what they are,
    and the pieces of an episode in several files. A daily show's episode, named by the day it
    aired, carries the numbers of that day's."""
    stories = {
        (e.season, e.number): Story(e.title, e.minutes, special=e.season == 0)
        for e in (show.episodes if show is not None else ())
    }
    by_spot: dict[tuple[int, int], list[FileFacts]] = defaultdict(list)
    for facts in files:
        where = told.places.get(facts.id)
        if where is not None:
            by_spot[(where.season, where.episode)].append(facts)
    clashing: set[int] = set()
    for spot, together in by_spot.items():
        there = {facts.id: File(facts.path, facts.minutes) for facts in together}
        pieces = pieces_of(there, stories.get(spot) or Story(special=spot[0] == 0))
        by_piece: dict[int | None, list[FileFacts]] = defaultdict(list)
        for facts in together:
            by_piece[pieces.get(facts.id)].append(facts)
        for same in by_piece.values():
            untitled = [facts for facts in same if facts.id not in told.titled]
            folders = {facts.path.parent for facts in same}
            for held in (untitled, *([f for f in same if f.path.parent == at] for at in folders)):
                if len({_its_numbers(facts.parsed, spot) for facts in held}) > 1:
                    clashing.update(facts.id for facts in held)
    return clashing


def _its_numbers(
    parsed: ParsedName, spot: tuple[int, int]
) -> tuple[int | None, int | None, int | None]:
    """The season, the number and the part a name gives, for a file placed at `spot`. One that
    gives no season gives the spot's when its number is that one's: "Glass Orchard - 05"."""
    if parsed.aired is not None and parsed.episode is None:
        return (*spot, None)
    season = _season(parsed)
    if season is None and parsed.episode == spot[1]:
        season = spot[0]
    return season, parsed.episode, parsed.part


def _season(parsed: ParsedName) -> int | None:
    """A file's season, from its name or else its folder ("Season 01/05.mkv")."""
    return parsed.season if parsed.season is not None else parsed.folder_season


def _facts(conn: sqlite3.Connection, file_ids: Sequence[int]) -> list[FileFacts]:
    """What Maku knows about these files, whatever their state."""
    marks = ",".join("?" * len(file_ids))
    rows = conn.execute(
        f"SELECT id, path, duration FROM files WHERE id IN ({marks}) AND gone_at IS NULL",  # noqa: S608 - only question marks
        tuple(file_ids),
    ).fetchall()
    return [_known(row) for row in rows]


def _to_identify(conn: sqlite3.Connection) -> tuple[list[FileFacts], list[tuple[int, Kind]]]:
    """Files read and not yet identified (the owner's own choices excepted): the ones to look up,
    and the extras and the files with no name to look up that can't be."""
    rows = conn.execute(
        """SELECT id, path, duration FROM files
           WHERE gone_at IS NULL AND probed_at IS NOT NULL AND identified_at IS NULL
             AND pinned = 0
           ORDER BY path"""
    ).fetchall()
    files: list[FileFacts] = []
    others: list[tuple[int, Kind]] = []
    for facts in map(_known, rows):
        if facts.parsed.kind is Kind.EXTRA or not facts.parsed.best_title:
            others.append((facts.id, facts.parsed.kind))
        else:
            files.append(facts)
    return files, others


def _mark_unlookable(
    conn: sqlite3.Connection, others: Iterable[tuple[int, Kind]], stamp: str
) -> None:
    with conn:
        conn.executemany(
            """UPDATE files SET title_id = NULL, season = NULL, episode = NULL,
                      episode_end = NULL, part = NULL, matched = ?, confidence = NULL,
                      guesses = NULL, identified_at = ?
               WHERE id = ?""",
            [
                ("extra" if kind is Kind.EXTRA else "none", stamp, file_id)
                for file_id, kind in others
            ],
        )


def _place(conn: sqlite3.Connection, facts: FileFacts, found: _Settled, stamp: str) -> None:
    """A file matched surely: its title, entry and place there (none for a film). A film it was
    found as while kept as a special (one of a series', or among the library's own, where Maku
    files one) is called a special from then on. Part of the caller's transaction."""
    where, home = found.where, found.home
    placed = conn.execute(
        """UPDATE files SET title_id = ?, entry_id = ?, season = ?, episode = ?,
                  episode_end = ?, part = NULL, matched = 'sure', confidence = ?, guesses = ?,
                  identified_at = ?
           WHERE id = ? AND pinned = 0""",
        (
            found.home.title_id,
            found.best.entry.id,
            where.season if where else None,
            where.episode if where else None,
            where.last if where else None,
            found.best.confidence,
            _guesses_json(found.ranked),
            stamp,
            facts.id,
        ),
    ).rowcount
    if placed and home.film and (home.special or among_specials(facts.path)):
        conn.execute("UPDATE titles SET special = 1 WHERE id = ?", (home.title_id,))


def _mark_unsure(
    conn: sqlite3.Connection, files: Iterable[FileFacts], ranked: list[Guess], stamp: str
) -> None:
    """Files left for the owner, with the guesses. Part of the caller's transaction."""
    state = "unsure" if ranked else "none"
    conn.executemany(
        """UPDATE files SET title_id = NULL, season = NULL, episode = NULL, episode_end = NULL,
                  part = NULL, matched = ?, confidence = ?, guesses = ?, identified_at = ?
           WHERE id = ? AND pinned = 0""",
        [
            (state, ranked[0].confidence if ranked else None, _guesses_json(ranked), stamp, f.id)
            for f in files
        ],
    )


def _mark_refused(conn: sqlite3.Connection, group: Group, ranked: list[Guess]) -> int:
    """Files TMDB refused to look up: the next scan asks again. Until then those without a match
    wait for the owner too. Returns how many do."""
    waiting = ("unsure" if ranked else "none", ranked[0].confidence if ranked else None)
    with conn:
        return conn.executemany(
            """UPDATE files SET matched = ?, confidence = ?, guesses = ?
               WHERE id = ? AND matched IS NULL""",
            [(*waiting, _guesses_json(ranked), facts.id) for facts in group.files],
        ).rowcount


def _guesses_json(ranked: list[Guess]) -> str:
    return json.dumps(
        [
            {
                "entryId": guess.entry.id,
                "title": guess.entry.title,
                "kind": guess.entry.kind.value if guess.entry.kind else None,
                "year": guess.entry.year,
                "episodes": guess.entry.episodes,
                "minutes": guess.entry.minutes,
                "cover": guess.entry.cover,
                "confidence": guess.confidence,
                "reasons": list(guess.reasons),
            }
            for guess in ranked[:_SHOWN_GUESSES]
        ]
    )


def _starts_with(name: str, entry: Entry) -> bool:
    """Whether a name is one of an entry's with more after it."""
    return any(after_name(name, title) for title in entry.titles)


def _less_sure(ranked: list[Guess], than: int) -> list[Guess]:
    """Guesses for the owner to look at, however well they fit."""
    return [replace(each, confidence=min(each.confidence, than - 1)) for each in ranked]


def _series_last(ranked: list[Guess]) -> int:
    """Sort key: series first (0), everything else after (1)."""
    best = ranked[0].entry.kind if ranked else None
    return 0 if best is TitleKind.SERIES else 1
