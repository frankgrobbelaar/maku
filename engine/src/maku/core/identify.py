"""Working out which series or film each video is: grouping files that look like the same one,
and scoring TMDB's shows and films (entries, core/catalog.py) against them.

A series' films share its name, so a film goes by its own: with or without the series' before it,
by its year, and by its length. The films of its collection are scored all together, and as
they're named much alike, as long as each other and a year apart, a name that's only nearly a
film's is that film's by its own year alone, never by the year next to it.

Every guess gets a confidence from 0 to 100 and the reasons for it, in the words the review screen
shows. Maku accepts a guess on its own only when it's sure; the rest wait for the owner.
"""

import itertools
import re
import statistics
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from pathlib import PurePath

from maku.core.catalog import Entry, Show, TitleKind
from maku.core.names import Kind, ParsedName, numbered_twice, of_how_many, told_in_parts
from maku.core.seasons import beside_its_show
from maku.core.words import (
    ROMAN,
    after_name,
    before_name,
    both_names,
    normalize,
    numbered,
    short_for,
)

SURE = 75  # a guess at least this confident is taken without asking
WORTH_SHOWING = 15  # guesses below this aren't shown on the review screen
CLEAR = 10  # how far ahead of another of its name, or nearly, a guess must be to be taken so
FILM_LENGTH = 40  # minutes: a file this long is as likely a film as an episode
FILMS_NAME = 0.9  # how alike a film's name has to be to be taken by it alone


@dataclass(frozen=True)
class FileFacts:
    """What Maku knows about one video before identifying it."""

    id: int
    path: PurePath
    parsed: ParsedName
    minutes: float | None  # its length, once ffprobe has read it


@dataclass(frozen=True)
class Group:
    """Files that look like the same series or film, looked up together."""

    query: str  # the name to search for: "The Harbour Line"
    year: int | None
    movie: bool  # every file looks like a film
    files: tuple[FileFacts, ...]
    series: str | None = None  # a numbered film's series, whose name its own follows
    aka: tuple[str, ...] = ()  # the other ways a film's name reads
    inside: str | None = None  # the show whose folder it's in: a film's series, a season's show
    season_name: str | None = None  # its season's own name, where no number says which it is
    # A disc's own files (VIDEO_TS): its folder names a film, offered to the owner, never taken
    # surely, as which part of a disc a file is no name says.
    disc: bool = False
    # TMDB's id for the show or film, when the files' names give it: "{tmdb-4101}".
    tmdb_id: int | None = None
    dated: int | None = None  # the year most of its files give after their numbers: a hint
    beside: bool = False  # a film whose own file is in the same folder: this may be anything

    @property
    def longest_episode(self) -> int | None:
        """The highest number its files give: in its season, when a number gives both ("Season
        3\\312")."""
        known: list[int] = []
        for parsed in (f.parsed for f in self._episodes):
            if (number := parsed.episode_end or parsed.episode) is not None:
                both = parsed.season is None and number // 100 == parsed.folder_season
                known.append(number % 100 if both and number % 100 else number)
        return max(known) if known else None

    @property
    def unseasoned(self) -> set[int]:
        """The numbers of its episodes that no season goes with."""
        return {
            parsed.episode
            for parsed in (f.parsed for f in self._episodes)
            if parsed.episode and _season(parsed) is None
        }

    @property
    def minutes(self) -> float | None:
        """How long an episode is, or a film: one in pieces (CD1, CD2), as a special may be too,
        is as long as they are together."""
        pieces = {f.parsed.piece: f.minutes for f in self.files if f.parsed.piece and f.minutes}
        if (self.movie or self.series) and len(pieces) > 1:
            return sum(pieces.values())
        lengths = [f.minutes / _held(f.parsed) for f in self._episodes if f.minutes]
        return statistics.median(lengths) if lengths else None

    @property
    def _episodes(self) -> Sequence[FileFacts]:
        """The files that say how many episodes a series has, and how long they are: not its
        specials, which have numbers and lengths of their own. All of them when none is one."""
        return [f for f in self.files if f.parsed.kind is Kind.EPISODE] or self.files

    @property
    def in_pieces(self) -> bool:
        """Whether its files are pieces of one film."""
        return self.movie and len({f.parsed.piece for f in self.files} - {None}) > 1

    @property
    def ripped(self) -> bool:
        """Whether a disc ripper named the files, which are a film as one of the disc's titles."""
        return self.movie and any(f.parsed.ripped is not None for f in self.files)

    @property
    def specials(self) -> bool:
        """Whether every file is a special."""
        return all(f.parsed.kind is Kind.SPECIAL for f in self.files)

    @property
    def own_named(self) -> bool:
        """Whether its files are specials that go by names that may be all their own: "Christmas
        Special", in the folder of its show."""
        return all(_own_named(f.parsed) for f in self.files)

    @property
    def of_a_show(self) -> bool:
        """Whether the group's name is its files' show's, and not a special's own: each is in the
        show's season 0, or has a title of its own after the show's name."""
        return all(
            f.parsed.season == 0 or f.parsed.folder_season == 0 or f.parsed.episode_title
            for f in self.files
        )


@dataclass(frozen=True)
class Guess:
    entry: Entry
    confidence: int  # 0 to 100
    reasons: tuple[str, ...]  # "Title matches", "2019 fits", …
    alike: float = 0.0  # how alike the entry's names and the files' are, 0 to 1


@dataclass(frozen=True)
class _Key:
    """What files have in common to be looked up together."""

    name: str  # normalized
    movie: bool
    year: int | None
    season_name: str  # normalized; empty when a number says which season it is, or nothing does
    disc: bool
    tmdb_id: int | None
    folder: str  # normalized: the one that says what the file is, or whose (_told_by)
    rest: str  # normalized: what a film's name goes on with after its year
    inside: str  # normalized: the show whose folder an unnamed file's is in ("Bonus Round\\01")
    ripped: int | None  # which of a disc's titles it is, as the film is only one of them


def group_files(files: Iterable[FileFacts]) -> list[Group]:
    """Files that look like the same series or film, by their title (from the name or the
    folder), by whether they're films, and by the year their names give, as a remake takes its
    name again; by a season's own name where no number says which it is ("The Harbour Line\\02 -
    Outer Isles"), and by TMDB's id when their names give it ("{tmdb-4101}"). A series' files
    without a year go with the one year its other files give; beside two (a series and its
    remake), they're looked up alone. Files without any title can't be looked up, so they're
    left out."""
    grouped: dict[_Key, list[FileFacts]] = {}
    names: dict[_Key, Counter[str]] = {}
    told = by_their_folders_show(told_apart(files))
    films = {facts.path.parent for facts in told if _its_folders_film(facts.parsed)}
    for facts in told:
        parsed = facts.parsed
        title = parsed.best_title
        if not title or parsed.kind is Kind.EXTRA:
            continue
        disc = parsed.kind is Kind.DVD
        movie = disc or parsed.kind is Kind.MOVIE
        season_name = parsed.season_name if not movie and _season(parsed) is None else None
        called = normalize(season_name or "")
        folder = f"{normalize(told)} {parsed.folder_year}" if (told := _told_by(parsed)) else ""
        rest = normalize(parsed.episode_title or "") if movie else ""
        inside = normalize(parsed.inside or "") if parsed.title is None else ""
        key = _Key(
            normalize(title),
            movie,
            parsed.year,
            called,
            disc,
            parsed.tmdb_id,
            folder,
            rest,
            inside,
            parsed.ripped,
        )
        grouped.setdefault(key, []).append(facts)
        names.setdefault(key, Counter())[title] += 1
    for key in [key for key in grouped if key.year is None and not key.movie]:
        dated = [o for o in grouped if o.year is not None and replace(o, year=None) == key]
        if len(dated) == 1:  # "The.Harbour.Line.S02E03" beside "The Harbour Line (2019)"
            grouped[dated[0]] += grouped.pop(key)
            names[dated[0]] += names.pop(key)
    groups: list[Group] = []
    for key, members in grouped.items():
        shows = (_films_show(f.parsed) if key.movie else f.parsed.inside for f in members)
        groups.append(
            Group(
                query=names[key].most_common(1)[0][0],  # the spelling most files use
                year=key.year,
                movie=key.movie,
                files=tuple(members),
                series=_most(f.parsed.series for f in members),
                aka=tuple(_unique(way for f in members for way in f.parsed.aka)),
                inside=_most(shows),
                season_name=_most(f.parsed.season_name for f in members)
                if key.season_name
                else None,
                disc=key.disc,
                tmdb_id=key.tmdb_id,
                dated=_dated(members),
                beside=key.movie and all(f.path.parent in films for f in members),
            )
        )
    return sorted(
        groups,
        key=lambda group: (
            group.query.casefold(),
            group.movie,
            group.season_name or "",
            group.year or 0,
            group.tmdb_id or 0,
        ),
    )


def by_their_folders_show(files: Iterable[FileFacts]) -> list[FileFacts]:
    """Files with those of a season's folder that are called by their own titles, each another
    ("Quiet Hours\\Season 1\\Low Tide - S01E01"), as episodes of the folder's show. Beside
    others that go by the show's name, and among specials, only a code says that they are:
    "Quiz 2" may be anything."""
    told = list(files)
    seasons: dict[PurePath, list[int]] = defaultdict(list)
    by_code: set[PurePath] = set()  # the folders where only a code says so
    for at, facts in enumerate(told):
        parsed, folder = facts.parsed, facts.path.parent
        if own_title_first(parsed) is not None:
            seasons[folder].append(at)
        elif parsed.kind is Kind.EPISODE:
            by_code.add(folder)
        if parsed.folder_season == 0:
            by_code.add(folder)
    for folder, those in seasons.items():
        held = [at for at in those if told[at].parsed.season is not None or folder not in by_code]
        titles = {normalize(told[at].parsed.title or "") for at in held}
        numbers = {told[at].parsed.episode for at in held}
        if len(titles) >= _SEVERAL and len(titles) * 2 > len(numbers):
            for at in held:
                told[at] = replace(told[at], parsed=as_its_shows(told[at].parsed))
    return told


_SEVERAL = 3  # names: a season's files called three ways are called by their own titles


def _own_named(parsed: ParsedName) -> bool:
    return parsed.kind is Kind.SPECIAL and bool(parsed.aka) and parsed.episode_title is None


def own_title_first(parsed: ParsedName) -> str | None:
    """The own title of an episode in a season's folder whose name has it where a show's is: what
    it says before its number, without its show's name after it. None when that is its show's
    name, or the folder isn't a season's."""
    title, show = parsed.title, parsed.folder_title
    in_season = parsed.folder_season is not None or parsed.season_name
    if not (title and show and in_season and parsed.kind in (Kind.EPISODE, Kind.SPECIAL)):
        return None
    names = both_names(show)
    if parsed.episode is None or any(after_name(title, name) is not None for name in names):
        return None
    return next((own for name in names if (own := before_name(title, name))), title)


def as_its_shows(parsed: ParsedName) -> ParsedName:
    """An episode called by its own title (`own_title_first`), as one of its folder's show."""
    return replace(parsed, title=None, episode_title=own_title_first(parsed))


def told_apart(files: Iterable[FileFacts]) -> list[FileFacts]:
    """Files whose names give two numbers, "Quiet Hours - 02 - Episode 5", with the first as the
    episode's where a show's files say so together: each has its own, and the two go up in step.
    Otherwise it stays the season's, as it is when several share it."""
    told = list(files)
    shows: dict[str, dict[int, set[int]]] = {}
    twice: dict[int, tuple[str, int]] = {}
    for at, facts in enumerate(told):
        episode = facts.parsed.episode
        if episode is not None and (found := numbered_twice(facts.path, facts.parsed)):
            twice[at] = found
            shows.setdefault(normalize(found[0]), {}).setdefault(found[1], set()).add(episode)
    for at, (show, number) in twice.items():
        if _in_step(shows[normalize(show)]):
            parsed = told[at].parsed
            own = f"Episode {parsed.episode}"
            parsed = replace(parsed, title=show, episode=number, episode_title=own)
            told[at] = replace(told[at], parsed=parsed)
    return told


def _in_step(numbers: dict[int, set[int]]) -> bool:
    """Whether the first of two numbers counts a show's episodes, by the second ones each comes
    with: alone it does when both are the same."""
    pairs = [(first, *seconds) for first, seconds in sorted(numbers.items())]
    if any(len(pair) > 2 for pair in pairs):
        return False
    if len(pairs) == 1:
        return pairs[0][0] == pairs[0][1]
    steps = [(b[0] - a[0]) == (b[1] - a[1]) for a, b in itertools.pairwise(pairs)]
    return sum(steps) * 2 > len(steps)


def _dated(files: Sequence[FileFacts]) -> int | None:
    """The year most of a group's files give after their numbers: "Glass Orchard - 05 (2019)".
    Years that differ are the episodes' own, and one file's may be its title's."""
    year = _most(facts.parsed.dated for facts in files)
    return year if sum(f.parsed.dated == year for f in files) * 2 > len(files) else None


def gives_both(numbers: Collection[int], episodes: int | None = None) -> bool:
    """Whether the numbers no season goes with give theirs too, as older releases number a series
    ("305" is season 3's fifth): several seasons', each from its first episode on, or all far past
    the last of the show's (`episodes`). Any others may be the show's own count."""
    seasons: dict[int, set[int]] = defaultdict(set)
    for number in numbers:
        seasons[number // 100].add(number % 100)
    if not seasons or 0 in seasons or any(0 in held for held in seasons.values()):
        return False
    each_from_one = all(1 in held and len(held) >= A_RUN for held in seasons.values())
    if len(seasons) > 1 and each_from_one:
        return True
    return episodes is not None and min(numbers) > episodes * _LISTS_DIFFER


A_RUN = 3  # files of a season: fewer may be the show's 101st and 201st
_LISTS_DIFFER = 1.1  # a release counts at most a tenth more episodes than the list has


def _held(parsed: ParsedName) -> int:
    """How many episodes a file holds, as its name says."""
    if parsed.episode is None or parsed.episode_end is None:
        return 1
    return 1 + max(parsed.episode_end - parsed.episode, 0)


def _told_by(parsed: ParsedName) -> str | None:
    """The folder a film goes by, its own with its year, when its file's name says nothing of it:
    a disc's title, or a release's short name ("Starfall (2008)\\title_t00"). And the one of a
    special that goes by its own name: any show may have a "Christmas Special"."""
    folder = parsed.folder_title
    if _own_named(parsed):
        return folder
    if parsed.kind is not Kind.MOVIE or folder is None or parsed.folder_year is None:
        return None
    said = normalize(parsed.title or folder).split()
    return None if set(said) & set(normalize(folder).split()) else folder


def _its_folders_film(parsed: ParsedName) -> bool:
    """Whether a file is the film its folder is named for, with its year, by its own name too."""
    named = parsed.kind is Kind.MOVIE and parsed.folder_year is not None and parsed.ripped is None
    return named and _told_by(parsed) is None


def of_shows(group: Group) -> list[Group]:
    """The files of a group that go by titles of their own, as those of each show they may be of,
    to ask in turn: the one their name gives before its year ("Quiet Hours (2015) - The Night
    Train"), the one whose folder they're in ("Quiet Hours\\Christmas Special"), and the one that
    folder is in. Episodes do so in a season's folder alone. None for files that go by their
    show's name."""
    first = group.files[0].parsed
    if not (group.movie or group.own_named):
        its = _by_its_seasons_folder(group)
        return [its] if its else []
    shows = [(first.folder_title, first.folder_year), (group.inside, None)]
    if group.movie and first.episode_title:
        shows.insert(0, (group.query, group.year))
    asked: dict[str, Group] = {}
    for show, year in shows:
        if show and normalize(show) not in asked:
            asked[normalize(show)] = as_a_shows(group, show, year)
    return list(asked.values())


def _by_its_seasons_folder(group: Group) -> Group | None:
    """Episodes in a season's folder that go by another name than its show's, by the show's:
    "Quiet Hours\\Season 1\\Low Tide - S01E01", or in short "Quiet Hours\\Season 1\\qh.s01e01"."""
    first = group.files[0].parsed
    if first.folder_title is None:
        return None
    if any(own_title_first(facts.parsed) is None for facts in group.files):
        return None
    files = tuple(replace(facts, parsed=as_its_shows(facts.parsed)) for facts in group.files)
    return Group(first.folder_title, first.folder_year, False, files, inside=first.inside)


def as_a_shows(group: Group, show: str, year: int | None = None) -> Group:
    """Files that go by titles of their own, as a show's (`show`, of this `year`): a film as an
    episode or a special, by its name, and only a special when it can't be an episode."""
    kind = Kind.SPECIAL if group.own_named or not maybe_an_episode(group) else Kind.EPISODE
    files: list[FileFacts] = []
    for facts in group.files:
        parsed = facts.parsed
        its = replace(parsed, kind=kind, title=None, aka=())
        if group.movie:
            its = replace(its, dated=None if parsed.episode_title else parsed.year)
        if group.movie or not short_for(parsed.title or "", show):  # "QH Special 2": a number
            whole = parsed.episode_title or whole_name(group, parsed)
            its = replace(its, episode=None, episode_title=after_name(whole, show) or whole)
        files.append(replace(facts, parsed=its))
    return Group(show, year, False, tuple(files))


def maybe_an_episode(group: Group) -> bool:
    """Whether files read as a film may as well be an episode: shorter than one, and of no year
    but their show's."""
    its_year = None if group.files[0].parsed.episode_title else group.year
    return its_year is None and (group.minutes or FILM_LENGTH) < FILM_LENGTH


def whole_name(group: Group, parsed: ParsedName) -> str:
    """All that a file read as a film or a special is called: "Christmas Special"."""
    return parsed.aka[0] if group.own_named else group.query


def any_length(group: Group) -> Group:
    """A group to look up whatever its files' lengths say: a special may be as long as any."""
    files = tuple(replace(facts, minutes=None) for facts in group.files)
    return replace(group, files=files)


def in_parts(group: Group) -> Group | None:
    """A film's parts as the episodes of the series they may be of, by its name: "Tides of the End
    - Part 2" as the second of "Tides of the End"."""
    files: list[FileFacts] = []
    for facts in group.files:
        if (told := told_in_parts(facts.parsed, facts.path.stem)) is None:
            return None
        files.append(replace(facts, parsed=told))
    first = files[0].parsed
    if first.best_title is None:
        return None
    its_folders = normalize(first.best_title) == normalize(first.folder_title or "")
    year = first.year or (first.folder_year if its_folders else None)
    return Group(first.best_title, year, False, tuple(files), inside=first.inside)


def are_all_of(group: Group, show: Show) -> bool:
    """Whether the parts files say they are (`in_parts`) are a show's episodes: as many as their
    names say there are ("2 of 3"), or else those of one short season, as long as the files."""
    episodes = [each for each in show.episodes if each.season > 0]
    if len(show.seasons) != 1 or (group.longest_episode or 0) > len(episodes):
        return False
    lengths = [each.minutes for each in episodes if each.minutes]
    fits = None
    if group.minutes and lengths:
        usual = statistics.median(lengths)
        fits = abs(group.minutes - usual) <= usual * 0.25
    said = {of_how_many(facts.path.stem) for facts in group.files}
    if said == {None}:
        return fits is True and len(episodes) <= _A_SHORT_SERIES
    return fits is not False and said == {len(episodes)}


_A_SHORT_SERIES = 13  # episodes at most


def by_its_folder(group: Group) -> Group | None:
    """A film whose name says nothing of the folder it's in, by the folder's name and year. It
    may be something else of the film's, so only its length makes it sure (`as_long_as`), and
    nothing does `beside` the film itself."""
    first = group.files[0].parsed
    folder = _told_by(first)
    if folder is None or not group.movie:
        return None
    return Group(folder, first.folder_year, True, group.files, inside=first.inside)


def as_long_as(group: Group, entry: Entry) -> bool:
    """Whether files are as long as a film, or nearly: a disc may run a little faster, and a cut
    be a little longer."""
    minutes, expected = group.minutes, entry.minutes
    if not minutes or not expected:
        return False
    return abs(minutes - expected) <= max(3, expected * 0.1)


def as_season(
    group: Group, number: int, show: str | None = None, *, goes_on: bool = False
) -> Group:
    """A group as one season of its show: its files whose names give no season are in that one, or
    counted from its first on into the seasons after it (`goes_on`). With `show`, it's looked up
    by the show's name, not by the season's; the year a later season gives is its own, not the
    show's."""
    files = tuple(
        replace(facts, parsed=replace(facts.parsed, folder_season=number, goes_on=goes_on))
        if facts.parsed.kind is Kind.EPISODE and _season(facts.parsed) is None
        else facts
        for facts in group.files
    )
    if show is None:
        return replace(group, files=files, season_name=None)
    year, dated = (group.year, group.dated) if number == 1 else (None, None)
    return Group(show, year, group.movie, files, tmdb_id=group.tmdb_id, dated=dated)


def season_words(group: Group, *shows: str) -> str | None:
    """What a group's name says of its season beside its show's (see beside_its_show)."""
    return beside_its_show(group.query, shows, group.inside, group.season_name)


def a_part_of(group: Group, entry: Entry) -> bool:
    """Whether a group is named for one part of the show it was matched with, by the show's name
    and the part's: "The Harbour Line\\Outer Isles", or "The Harbour Line: Outer Isles" where TMDB
    knows all of a long show by that name too. Its numbers may count from 1 again in each part, so
    they alone say little."""
    if group.season_name:
        return not _another_name(group, group.season_name, entry)
    said, theirs = normalize(group.query), {normalize(title) for title in entry.titles}
    if group.inside and normalize(group.inside) in theirs and said not in theirs:
        return True
    long = (entry.episodes or 0) >= _LONG_SHOW and said in theirs
    return long and any(after_name(group.query, title) for title in entry.titles)


_LONG_SHOW = 100  # episodes: a show this long goes by its parts' names as often as not


def _another_name(group: Group, part: str, entry: Entry) -> bool:
    """Whether the name of a part is all of its show's, a longer one or another: "Coldwater Bay
    Rescue\\Coldwater Bay - 05". A long show's longer names are its parts' own."""
    ways = [part]
    if (entry.episodes or 0) < _LONG_SHOW:
        ways.append(f"{group.query} {part}")
    return any(similarity(way, title) >= _NAMESAKE for way in ways for title in entry.titles)


_NAMESAKE = 0.9  # how alike two names of one title are, at the least


def _most[T](values: Iterable[T | None]) -> T | None:
    """What most files say, of those that say anything."""
    counted = Counter(value for value in values if value)
    return counted.most_common(1)[0][0] if counted else None


def _films_show(parsed: ParsedName) -> str | None:
    """The series a film is one of, as its name or its folders say: "Glass Orchard" for one in
    "Glass Orchard\\Movies". A folder called as the film is, is the film's own."""
    if show := parsed.series or parsed.inside:
        return show
    own, folder = parsed.best_title or "", parsed.folder_title
    return folder if folder and normalize(folder) != normalize(own) else None


def _season(parsed: ParsedName) -> int | None:
    return parsed.season if parsed.season is not None else parsed.folder_season


def names(group: Group) -> list[str]:
    """The ways a group's name reads, to score what's found against: its name; each of two names
    when it gives one in brackets after the other ("La Ligne du Port (The Harbour Line)"); and for
    a numbered film ("Glass Orchard: High Water, UNCut", or a series' special looked up by its own
    name) also its name up to a comma and its own name alone, with the series' initials written
    out: "GO Finale" among Glass Orchard's films is "Glass Orchard Finale". Last come the other
    ways a film's name reads, and the name after the show's whose folder it's in: "Outer Isles" in
    The Harbour Line's is "The Harbour Line: Outer Isles"."""
    texts = [*both_names(group.query)]
    own = group.query.removeprefix(f"{group.series}: ") if group.series else group.query
    if group.series and own != group.query:
        first = own.split(",")[0].strip()
        texts += [f"{group.series} {first}", own, first]
        texts += [text for part in (own, first) if (text := spelled_out(part, group.series))]
    texts += group.aka
    if group.inside and after_name(group.query, group.inside) is None:
        texts.append(f"{group.inside}: {group.query}")
    if group.movie:  # "Starfall 1": the first is seldom called so
        texts += [text.removesuffix(" 1") for text in texts if text.endswith(" 1")]
    return _unique(texts)


def searches(group: Group) -> list[str]:
    """What to ask TMDB for a group, in turn while nothing it finds is sure: the ways its name
    reads (`names`), first of all with the year that may be a film's name's own ("Starfall 2000"
    may be of 1999), and last with its words as TMDB may have them: a film's number, "Starfall II"
    for "Starfall 2", and "Salt & Pepper" for "Salt and Pepper". A search finds little for a name
    with a word none of a title's names has, such as a release's own "UNCut"."""
    texts = sorted(names(group), key=lambda text: not _ends_with_its_year(group, text))
    if group.movie and (found := _LAST_NUMBER.search(group.query)):
        texts.append(group.query[: found.start()] + ROMAN[int(found[0]) - 1].upper())
    if _AND.search(group.query):
        texts.append(_AND.sub(lambda word: _ANDS[word[0].casefold()], group.query))
    return texts


_ANDS = {"and": "&", "&": "and"}
_AND = re.compile(r"(?<=\s)(?:and|&)(?=\s)", re.IGNORECASE)


def _ends_with_its_year(group: Group, text: str) -> bool:
    return group.movie and group.year is not None and text.endswith(f" {group.year}")


_LAST_NUMBER = re.compile(r"(?<=\D\s)[2-9]$")


def films_of(group: Group) -> str | None:
    """The series whose films a film is one of, to look among all of its collection for it: that
    finds a film whose name a search wouldn't. None for a film that says no series, and for
    episodes."""
    return (group.series or group.inside) if group.movie else None


def spelled_out(text: str, series: str) -> str | None:
    """`text` with the series' initials at its start written out: "GO Finale" in Glass Orchard
    is "Glass Orchard Finale", "NCP Rescue" in Northern Coast Patrol "Northern Coast Patrol
    Rescue". None without them."""
    first, _, rest = text.partition(" ")
    words = series.split()
    if not (first.isalpha() and first.isupper() and 2 <= len(first) <= len(words)):
        return None
    if first != "".join(word[0] for word in words[: len(first)]).upper():
        return None
    return " ".join([*words[: len(first)], rest]).strip()


def _unique(texts: Iterable[str]) -> list[str]:
    unique: dict[str, str] = {}
    for text in texts:
        if words := normalize(text):  # each asked once, and nothing asked for no name
            unique.setdefault(words, text)
    return list(unique.values())


def respelled(text: str, entries: Sequence[Entry]) -> str | None:
    """`text` with a word that the entries' names write as two written their way: "Harbourline"
    is "harbour line" beside an entry called "The Harbour Line". None when nothing changes."""
    split: dict[str, str] = {}
    for entry in entries:
        for title in entry.titles:
            for first, second in itertools.pairwise(normalize(title).split()):
                split.setdefault(first + second, f"{first} {second}")
    words = normalize(text).split()
    put = [split.get(word, word) for word in words]
    return " ".join(put) if put != words else None


def guesses(
    group: Group,
    entries: Sequence[Entry],
    others: Sequence[Entry] = (),
    *,
    least: int = WORTH_SHOWING,
) -> list[Guess]:
    """TMDB's shows and films as guesses for a group, most confident first: those a search for its
    name found, best first, and `others` found beside them, such as its series' films. One less
    sure than `least` is left out."""
    known = {entry.id for entry in entries}
    found = [_guess(group, entry, rank) for rank, entry in enumerate(entries)]
    found += [_guess(group, entry, None) for entry in others if entry.id not in known]
    found.sort(key=lambda guess: guess.confidence, reverse=True)
    return [guess for guess in _by_place(group, others, found) if guess.confidence >= least]


def _by_place(group: Group, films: Sequence[Entry], found: Sequence[Guess]) -> list[Guess]:
    """The guesses for a film that only its number tells from its series' others (`films`), with
    the one in that place first, by the day they came out: "Starfall Movie 3" is the third of The
    Starfall Collection's. A release may count them otherwise, so it's sure by that only when its
    year is that film's too ("Starfall Movie 3 (2015)"), and its year alone says as little. Once a
    film's own name has the count, that's the one."""
    place = _its_place(group)
    best = sure_of(group, found)
    if place is None or (best and place in _counts(best.entry)):
        return list(found)
    collection = _most(film.collection for film in films)
    released = [film for film in films if film.start and film.collection == collection]
    days = sorted({film.start for film in released if film.start})
    if place > len(days):
        return list(found)
    there = {film.id for film in released if film.start == days[place - 1]}
    said = f"Number {place} of its films by date"
    first: list[Guess] = []
    for each in found:
        if each.entry.id in there:
            dated = len(there) == 1 and group.year is not None and _year_fits(group, each.entry)
            sure = _TOLD_TWICE if dated else SURE - 1
            first.append(replace(each, confidence=sure, reasons=(*each.reasons, said)))
    others = [each for each in found if each.entry.id not in there]
    return [*first, *(replace(e, confidence=min(e.confidence, SURE - 2)) for e in others)]


_TOLD_TWICE = 90  # how sure a film is by its place among its series' and its year


def _its_place(group: Group) -> int | None:
    """The number a film goes by among its series' films, when it has no name of its own:
    "Starfall 3", "Starfall Movie 3"."""
    series = films_of(group)
    said = after_name(group.query, series) if series else None
    place = _PLACE.fullmatch(normalize(said or ""))
    return int(place["at"]) or None if place else None


_PLACE = re.compile(r"(?:the )?(?:movie |film )?(?P<at>\d{1,2})")


def sure_of(group: Group, ranked: Sequence[Guess]) -> Guess | None:
    """The guess Maku takes without asking, if any: the best (`ranked` comes most confident
    first) when it's SURE or more and clearly ahead of every namesake, a guess whose names fit as
    well (a film of the same name from another year, a series and its remake). A namesake that's
    sure too, or less than CLEAR behind, could as well be the one: the owner says which. So could
    a film whose name is nearly the same, when the file gives no year ("Starfall" and "Starfall -
    Ascent"), and any other, when all the file gives is a count: what else its name is like, says
    nothing."""
    if not ranked or ranked[0].confidence < SURE:
        return None
    best, *others = ranked
    near = _NEARLY_ITS_NAME if group.movie and group.year is None else None
    if group.movie and _COUNTED.fullmatch(group.query):
        near = 1.0
    for other in others:
        close = best.confidence - other.confidence < CLEAR
        namesake = abs(other.alike - best.alike) <= _SAME_NAME
        nearly = near is not None and best.alike - other.alike <= near
        if (namesake and (close or other.confidence >= SURE)) or (nearly and close):
            return None
    return best


_SAME_NAME = 0.02  # names this alike are the same name, as far as telling titles apart goes
_NEARLY_ITS_NAME = 0.15


def tagged(group: Group, entry: Entry) -> Guess | None:
    """The guess for the show or film whose TMDB id the files' names give ("{tmdb-7206}"): sure,
    as the id says which it is, however many others share its name. None when its names aren't
    the files': TMDB numbers its shows and films apart, so an id is a show's and a film's, and
    only one of them is likely the files' (none, for a slip of the id)."""
    alike = _alike(group, entry.titles)
    if alike < _TAG_FITS:
        return None
    return Guess(entry, 100, ("Its TMDB id is in its name",), alike)


# How alike a tagged title's names and the files' must be: "Starfall II" and "Starfall" are.
_TAG_FITS = 0.6


def merged(*rankings: Sequence[Guess]) -> list[Guess]:
    """Guesses from several lookups as one ranking, most confident first: each entry once, at its
    surest."""
    best: dict[int, Guess] = {}
    for ranking in rankings:
        for guess in ranking:
            known = best.get(guess.entry.id)
            if known is None or guess.confidence > known.confidence:
                best[guess.entry.id] = guess
    return sorted(best.values(), key=lambda guess: guess.confidence, reverse=True)


def _guess(group: Group, entry: Entry, rank: int | None) -> Guess:
    """One entry scored against a group's files. `rank` is its place among what a search found,
    None for one found otherwise."""
    name = _alike(group, entry.titles)
    score = name * 70
    reasons: list[str] = ["Title matches" if name >= 0.95 else f"Title {round(name * 100)}% alike"]
    # A series' specials came after it began, and are as many and as long as they are.
    its_specials = group.specials and entry.kind is TitleKind.SERIES

    if _year_fits(group, entry):
        score += 15
        reasons.append(f"{group.year or group.dated} fits")
    elif group.year and entry.year:
        if abs(group.year - entry.year) == 1:
            score += 5
        elif not (its_specials and group.year > entry.year):
            score -= 25
            reasons.append(f"From {entry.year}, not {group.year}")

    score += _kind_fit(group, entry, reasons)

    longest = group.longest_episode
    if longest is not None and entry.episodes and not group.movie and not its_specials:
        if longest <= entry.episodes:
            score += 10
            reasons.append(
                f"{_episodes(entry.episodes)} {'fits' if entry.episodes == 1 else 'fit'}"
            )
        elif not entry.airing and not gives_both(group.unseasoned, entry.episodes):
            score -= 20
            reasons.append(f"Only {_episodes(entry.episodes)}, files go up to {longest}")

    minutes = group.minutes
    if minutes and entry.minutes and not its_specials:
        score += _length_fit(minutes, entry.minutes, film=group.movie, reasons=reasons)

    if rank == 0:
        score += 5  # TMDB ranked it first
    if _anothers_name(group, name, entry):
        score = min(score, SURE - 1)
    if group.ripped and not as_long_as(group, entry):
        score = min(score, SURE - 1)  # a disc's other titles are ripped under the film's name too
    if group.in_pieces and group.year is None and not as_long_as(group, entry):
        score = min(score, SURE - 1)  # a series of the film's name may be told in parts
    if _of_another_number(group, entry.titles):
        score = min(score, SURE - 1)
    if _counted_otherwise(group, entry):
        score = min(score - 20, SURE - 1)
    return Guess(entry, max(0, min(100, round(score))), tuple(reasons), name)


def _anothers_name(group: Group, alike: float, entry: Entry) -> bool:
    """Whether a film's name may as well be another's of its series, which are named much alike,
    as long as each other and a year apart: it's only nearly the entry's (`alike`), and no year
    that is the entry's tells them apart. A year one off doesn't: "The Long Way Home" of 2018
    isn't "First Light" of 2017."""
    if not group.movie or alike >= FILMS_NAME:
        return False
    return group.year is None or not _year_fits(group, entry)


def _of_another_number(group: Group, titles: Sequence[str]) -> bool:
    """Whether a series' name ends in a number that the closest of a title's names hasn't: "The
    Harbour Line 2" may be The Harbour Line's second season, or another show. A part's number
    doesn't count, as TMDB may call the part by a name."""
    if group.movie or group.series or _A_PARTS.search(normalize(group.query)):
        return False
    *before, last = numbered(group.query).split() or [""]
    if not before or not last.isdecimal() or len(last) > _MOST_DIGITS:
        return False
    fits = [
        (similarity(group.query, title), int(last) in map(int, _DIGITS.findall(numbered(title))))
        for title in titles
    ]
    return bool(fits) and not max(fits)[1]


def _counted_otherwise(group: Group, entry: Entry) -> bool:
    """Whether a film named by its place in its series and its year ("Starfall Movie 3 (2011)") is
    another than this one. Releases count a series' films in ways of their own, and give the year
    one came out abroad, so the two have to agree: its year, and its count, if any of its names has
    one."""
    found = _COUNTED.fullmatch(group.query) if group.movie and group.year else None
    if found is None:
        return False
    if (counts := _counts(entry)) and int(found["count"]) not in counts:
        return True
    return bool(found["word"]) and not _year_fits(group, entry)


def _counts(entry: Entry) -> set[int]:
    """The numbers in a title's names that may count it among its series', and no year's:
    "Starfall 2", "Starfall II"."""
    words = {word for title in entry.titles for word in normalize(title).split()}
    counts = {int(word) for word in words if word.isdecimal() and len(word) < len("2000")}
    return counts | {at for at, word in enumerate(ROMAN, 1) if len(word) > 1 and word in words}


_COUNTED = re.compile(
    r".*?\S\s+(?:(?:the\s+)?(?P<word>movie|film)\s+)?(?P<count>\d{1,2})", re.IGNORECASE
)
_A_PARTS = re.compile(r"\bpart \d+$")
_MOST_DIGITS = 3  # of a number that isn't a year


def _year_fits(group: Group, entry: Entry) -> bool:
    """Whether a group's year is the one an entry is from, or for a film one in its name:
    "Starfall 2000" is from 1999, "2001: A Harbour Story" from 1968."""
    ours = group.year or group.dated
    if ours is None or entry.year is None:
        return False
    named = (str(ours) in normalize(each).split() for each in entry.titles)
    return ours == entry.year or (group.movie and any(named))


def _length_fit(minutes: float, expected: int, *, film: bool, reasons: list[str]) -> float:
    """How well a length fits the entry's. A film's is its own, so the closer the better: a
    98-minute file fits a 98-minute film better than a 112-minute one of the same name, though a
    disc may run a little faster, and a longer cut be longer. An episode's varies around the
    show's, and near enough is all it says."""
    off = minutes - expected
    fits, not_it = f"{round(minutes)} min fits", f"{round(minutes)} min, not {expected}"
    if not film:
        near = abs(off) <= max(3, expected * 0.25)
        reasons.append(fits if near else not_it)
        return 5 if near else -15
    if abs(off) <= max(2, expected * 0.02):  # as long as it, give or take its logos
        reasons.append(fits)
        return 10
    if abs(off) <= max(3, expected * 0.1):  # a disc that runs a little faster, a cut of a minute
        reasons.append(fits)
        return 5
    reasons.append(not_it)
    return 0 if abs(off) <= expected * 0.25 or 0 < off <= _A_LONGER_CUT else -15


_A_LONGER_CUT = 30  # minutes at most that a film's extended cut adds


def _kind_fit(group: Group, entry: Entry, reasons: list[str]) -> float:
    if entry.kind is None:
        return -10
    if group.movie:
        if entry.kind is TitleKind.MOVIE:
            reasons.append("A film, like the file")
            return 10
        return -30
    if entry.kind is TitleKind.MOVIE:
        # A special looked up by its own name may be a film to TMDB.
        return 5 if group.specials and group.series else -40
    return -5 if group.specials and not group.of_a_show else 5


def _alike(group: Group, titles: Sequence[str]) -> float:
    """How alike a group's name and a title's names are, the closest two, from 0 to 1. A film,
    and a series' special looked up by its own name, goes by its own name too."""
    if group.movie or group.series:
        return max(_film_fit(names(group), titles), _own_name_fit(names(group), titles))
    return name_fit(names(group), titles)


def _own_name_fit(texts: Sequence[str], titles: Sequence[str]) -> float:
    """How well a film's own name fits a title's, whatever says its series before it: "Glass
    Orchard - The First Movie - The Last Harvest" is "Glass Orchard the Movie: The Last Harvest".
    What comes before it has to be the title's too. The own name alone ("The Last Harvest") is less
    sure, as another film may be called so, and so is a title the file's name only starts with
    ("Starfall - Ascent" isn't "Starfall")."""
    whole = {told for title in titles if (told := _told(title))}
    own = {told for title in titles for told in _own_names(title)}
    known = {word for title in titles for word in normalize(title).split()} | _FILMS_WORDS
    best = 0.0
    for text in texts:
        said = _told(text)
        for name in own | whole:
            if said == name and name not in whole:
                best = _FIRST_PART
            elif said == name or said.endswith(f" {name}"):
                before = said.removesuffix(name).split()
                if all(word in known or word.isdecimal() for word in before):
                    return _OWN_NAME
        parts = _BETWEEN.split(text)
        if any(_told(" ".join(parts[:count])) in whole for count in range(1, len(parts))):
            best = _FIRST_PART
    return best


_OWN_NAME = 0.95
_FIRST_PART = 0.8
_BETWEEN = re.compile(r"\s*[:\u2014\u2013~]\s*|\s+-\s+")  # what parts a series' name from a film's
_FILMS_WORDS = frozenset({"movie", "film", "first", "second", "third"})
_LOOSE = frozenset({"the", "a", "an"})
# What follows a series' name and is no film's own: "The Movie", "Movie 3", "The First Movie",
# "Part 1", "Special Edition".
_ANY_FILMS = re.compile(
    r"(?:the |a )?(?:(?:first|second|third|fourth|fifth|last|new|final|special|\d+(?:st|nd|rd|th)?)"
    r" ?)?(?:movie|film|special|part|chapter|season|episode|edition|version"
    r"|collection|trilogy)?(?: ?(?:\d+|[ivx]+))?"
)


def _told(name: str) -> str:
    """A name as it's told, whatever articles it has: "The Voice of the Harbour"."""
    return " ".join(word for word in normalize(name).split() if word not in _LOOSE)


def _own_names(title: str) -> list[str]:
    """What a title says after its series' name, from each of its parts on: "The Last Harvest" of
    "Glass Orchard: The First Movie - The Last Harvest"."""
    parts = [normalize(part) for part in _BETWEEN.split(title)]
    ends = (" ".join(parts[at:]).strip() for at in range(1, len(parts)))
    return [_told(end) for end in ends if len(end) >= _SHORTEST and not _ANY_FILMS.fullmatch(end)]


_SHORTEST = 5  # letters of a film's own name: "Ember"


def _film_fit(texts: Sequence[str], titles: Sequence[str]) -> float:
    """How alike a film's names (`texts`) and a title's are, the closest two. A series' films have
    names much alike, and the number tells them apart: "Starfall II" is "Starfall 2" and
    never "Starfall 3"."""
    best = 0.0
    for title in map(numbered, titles):
        for text in map(numbered, texts):
            alike = similarity(text, title)
            best = max(best, alike if _of_one_number(text, title) else min(alike, _ANOTHERS))
    return best


def _of_one_number(text: str, title: str) -> bool:
    """Whether a film's name can be a title's, by the numbers they have. A shelf's own count may
    come before the film's name: "Starfall 3 The Long Night"."""
    ours, theirs = _DIGITS.findall(text), _DIGITS.findall(title)
    return ours == theirs or (not theirs and not text[-1:].isdecimal())


_ANOTHERS = 0.8
_DIGITS = re.compile(r"\d+")


def name_fit(texts: Sequence[str], titles: Sequence[str], *, main_part: bool = True) -> float:
    """How alike the files' names (`texts`) and a show's (`titles`) are, the closest two. A name
    that is a title's main part, before its subtitle, is nearly the title: "Glass Orchard" is
    "Glass Orchard: The Second Harvest" at least `_MAIN_PART` alike, more the closer the rest. Not
    for a film (`main_part` False): a series' films share its name before theirs, so a film
    named for its series alone is any of them."""
    best = 0.0
    for title in titles:
        main = normalize(title.split(":", 1)[0]) if main_part and ":" in title else ""
        for text in texts:
            alike = similarity(text, title)
            if len(main) > 3 and main == normalize(text):  # not "Nox" of "Nox: Night Shift"
                alike = _MAIN_PART + (1 - _MAIN_PART) * alike
            best = max(best, alike)
    return best


_MAIN_PART = 0.75


def similarity(a: str, b: str) -> float:
    """How alike two names are, from 0 to 1. One name's words all inside the other's count too:
    "Orchard" is in "Glass Orchard", though less than the full name."""
    left, right = normalize(a), normalize(b)
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    ratio = SequenceMatcher(None, left, right).ratio()
    words_left, words_right = set(left.split()), set(right.split())
    shorter, longer = sorted((words_left, words_right), key=len)
    contained = 0.9 * len(shorter) / len(longer) if shorter <= longer else 0.0
    return max(ratio, contained)


def _episodes(count: int) -> str:
    return f"{count} episode" if count == 1 else f"{count} episodes"
