"""Where a file sits in a TMDB show: which season and episode, as media server apps number them.

Releases name episodes in three ways, and all of them land in TMDB's seasons:

- by season: "S02E05", or "05" in a "Season 02" folder, or "205" there: both numbers in one;
- straight through: "The Harbour Line - 020" is the 20th episode, wherever TMDB's seasons break,
  even in a season's folder ("Season 02/Glass Orchard - 13", after season 1's 12). A series that
  TMDB has as several seasons of a longer show counts through them from the first of its own;
- by the day it aired, as a daily show's are: "The.Harbour.Line.2021.04.12" is the episode TMDB
  dates that day.

A name that gives its season is numbered within it: an episode its season doesn't list yet
("S03E05" before TMDB has it) isn't counted from the show's first instead, and neither is a file
in a season's folder counted back into an earlier season.

What the files' own titles say is weighed in after that (maku/core/own_titles.py). Specials go to
season 0 by their number there, by their own name ("Quiet Hours - Special 05 - The Night Train"),
or by the day a film TMDB has of one came out: a file can hold several of them, or be a piece of
one. Anything Maku can't place surely is left for the owner to review.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from enum import StrEnum
from pathlib import PurePath
from statistics import median

from maku.core.catalog import Entry, Episode, Show, TitleKind
from maku.core.folders import list_number
from maku.core.identify import FILM_LENGTH, FileFacts, gives_both, similarity
from maku.core.listed import Listed, of_year
from maku.core.names import Kind, ParsedName
from maku.core.seasons import beside_its_show, seasons_called
from maku.core.words import after_name, normalize

_SAME_DAY = timedelta(days=3)  # air dates differ by time zone and listing, never by much more
_SAME_NAME = 0.85  # how alike a file's own name and a special's must be, at the least


class How(StrEnum):
    NUMBERED = "numbered"  # by its season and episode numbers
    STRAIGHT = "straight"  # its number counted through every season
    BY_DATE = "by date"  # by the day it aired: a daily show's, or a special's by its own entry
    BY_NAME = "by name"  # by its own title, among the show's episodes or specials


@dataclass(frozen=True)
class Placement:
    season: int
    episode: int
    last: int | None  # the last episode, for a file that holds several
    how: How


def place(
    parsed: ParsedName, show: Show, entry: Entry | None = None, minutes: float | None = None
) -> Placement | None:
    """The file's season and episode in `show`, or None when Maku can't tell surely.

    `entry` is what the file matched. A film TMDB has of one of the show's specials says which by
    its names and its day; the show's own entry says nothing about which of its episodes a file
    is. `minutes` is how long the file is: one as long as a film isn't the episode a number alone
    gives.
    """
    found = _by_number_or_name(parsed, show, entry, minutes)
    if found is None or found.season == 0 or _season_of(parsed) is not None:
        return found
    if found.how is How.BY_DATE:  # a daily show's day says which episode it is
        return found
    return None if _a_films_length(minutes, show, found) else found


def _by_number_or_name(
    parsed: ParsedName, show: Show, entry: Entry | None, minutes: float | None
) -> Placement | None:
    number = parsed.episode
    if parsed.kind is Kind.SPECIAL or parsed.season == 0 or parsed.folder_season == 0:
        return _special(parsed, show, entry, minutes)
    if parsed.kind is Kind.EPISODE and number is None and parsed.aired is not None:
        return _aired_on(parsed.aired, show)  # a daily show's: "The.Harbour.Line.2021.04.12"
    if number is None or parsed.kind is not Kind.EPISODE:
        return None
    numbered = show_episodes(show)
    season = _season_of(parsed)
    if parsed.goes_on and season is not None:
        return _on_from(numbered, season, parsed)
    if by_season := _by_season(numbered, season, number, parsed.episode_end):
        return by_season
    if parsed.season is not None:
        return None  # "S03E05" before TMDB lists it: not the show's fifth, season 1's
    # Counted straight through, from the show's first episode: a file in a season's folder never
    # back into an earlier season, though a release's one folder of every season runs on past it.
    found = at_index(numbered, number - 1, parsed, How.STRAIGHT)
    if found is not None and season is not None and found.season < season:
        return None
    return found


def _season_of(parsed: ParsedName) -> int | None:
    return parsed.season if parsed.season is not None else parsed.folder_season


def _a_films_length(minutes: float | None, show: Show, where: Placement) -> bool:
    """Whether a file is as long as a film and far longer than the episode it would be, by the
    list's own length for that one, or else what its episodes usually have: "Starfall\\Starfall
    2" of 98 minutes is the second film. A double-length episode, or one that holds several,
    isn't."""
    if not minutes or minutes < FILM_LENGTH or where.last is not None:
        return False
    lengths = {(e.season, e.number): e.minutes for e in show.episodes if e.season and e.minutes}
    usual = median(lengths.values()) if lengths else show.minutes
    expected = lengths.get((where.season, where.episode), usual)
    return expected is not None and minutes > expected * _FAR_LONGER


_FAR_LONGER = 2.5  # times an episode's length


def _by_season(
    numbered: list[Episode], season: int | None, number: int, last: int | None
) -> Placement | None:
    """An episode by its season's number and its own, when the season has as many."""
    count = sum(1 for episode in numbered if episode.season == season)
    if season is None or not 1 <= number <= count:
        return None
    if last is not None and not number < last <= count:
        last = None
    return Placement(season, number, last, How.NUMBERED)


def _on_from(numbered: Sequence[Episode], season: int, parsed: ParsedName) -> Placement | None:
    """An episode counted from a season's first on, into the seasons after it."""
    before = sum(1 for episode in numbered if episode.season < season)
    return at_index(numbered, before + (parsed.episode or 0) - 1, parsed, How.STRAIGHT)


def goes_on_from(numbers: Collection[int], show: Show, season: int) -> bool:
    """Whether the numbers of files said to be a season's count from its first episode on into the
    seasons after it, as those of a series do that TMDB has as several seasons of a longer show:
    "Storm Quest\\001" to "\\104", of a season of 65. They start in the season and end well past
    it, by more than lists of it differ, and not so late that they may be the show's own count."""
    if not numbers:
        return False
    episodes = show_episodes(show)
    before = sum(1 for episode in episodes if episode.season < season)
    size = len(show.season(season))
    first, last = min(numbers), max(numbers)
    starts = first <= size and first + _LISTS_DIFFER <= before
    return starts and size + _LISTS_DIFFER <= last <= len(episodes) - before


_LISTS_DIFFER = 5  # episodes: few releases count a season's by as many more or fewer than TMDB


def in_season(
    parsed: ParsedName, show: Show, season: int, together: Collection[int] = ()
) -> Placement | None:
    """Where an episode goes that the owner says is in `season` of the show: its number there, as
    the show lists the season, or else its number counted through the show when that lands in the
    season ("The Harbour Line - 015" is season 2's seventh). Whatever season its name or folder
    gives, the owner's word counts. `together` are the numbers of all the files they say it of:
    those count one way, from the season's first on into the next ones too (goes_on_from). None
    when the season doesn't hold it."""
    number = parsed.episode
    if number is None:
        return None
    if goes_on_from(together, show, season):
        return _on_from(show_episodes(show), season, parsed)
    listed = {episode.number for episode in show.season(season)}
    if number in listed:
        last = parsed.episode_end
        if last is not None and not (number < last and last in listed):
            last = None
        return Placement(season, number, last, How.NUMBERED)
    if not listed.isdisjoint(together):
        return None  # the others' numbers are the season's own
    found = at_index(show_episodes(show), number - 1, parsed, How.STRAIGHT)
    return found if found is not None and found.season == season else None


def as_numbered(files: Iterable[FileFacts], show: Show) -> dict[int, ParsedName]:
    """The files (by id) whose numbers read otherwise than one alone says, and how they read,
    told by all of a folder's: the ones that count straight through the show have no season
    (numbered_through), the ones that give both their numbers in one have both, and parts beside
    episodes have none."""
    every = [facts for facts in files if not facts.parsed.goes_on]  # those are read already
    read = _parts_beside_episodes(every)
    read |= _both_in_one((facts for facts in every if facts.id not in read), show)
    through = numbered_through((facts for facts in every if facts.id not in read), show)
    return read | {
        facts.id: replace(facts.parsed, folder_season=None)
        for facts in every
        if facts.id in through
    }


def _parts_beside_episodes(files: Iterable[FileFacts]) -> dict[int, ParsedName]:
    """The files numbered by their part alone ("Season 1\\Part 2") in a folder whose others have
    numbers of their own, read without it: they're parts of something else."""
    folders: dict[PurePath, list[FileFacts]] = defaultdict(list)
    for facts in files:
        if facts.parsed.kind is Kind.EPISODE and facts.parsed.episode is not None:
            folders[facts.path.parent].append(facts)
    return {
        facts.id: replace(facts.parsed, episode=None)
        for held in folders.values()
        if not all(facts.parsed.by_part for facts in held)
        for facts in held
        if facts.parsed.by_part
    }


def _both_in_one(files: Iterable[FileFacts], show: Show) -> dict[int, ParsedName]:
    """The files whose numbers give their season and their episode in one: "Season 1\\101 -
    Title" is season 1's first, and "Season 12\\1205" season 12's fifth. "105" may be the show's
    105th as well, so a folder's files tell together: each one's has to fit its season, and
    outside a season's folder nothing else may fit them (`gives_both`)."""
    size = Counter(episode.season for episode in show_episodes(show))
    folders: dict[tuple[PurePath, int | None], list[FileFacts]] = defaultdict(list)
    for facts in files:
        parsed = facts.parsed
        if parsed.kind is Kind.EPISODE and parsed.season is None and parsed.episode:
            folders[(facts.path.parent, parsed.folder_season)].append(facts)
    read: dict[int, ParsedName] = {}
    for (_, season), held in folders.items():
        numbers = {number for facts in held if (number := facts.parsed.episode)}
        if not all(1 <= number % 100 <= size[number // 100] for number in numbers):
            continue
        if season is None:
            told = gives_both(numbers, sum(size.values()))
        else:
            before = sum(size[each] for each in size if each < season)
            straight = all(before < number <= before + size[season] for number in numbers)
            told = {number // 100 for number in numbers} == {season} and not straight
        if told:
            read.update({facts.id: _split(facts.parsed) for facts in held})
    return read


def _split(parsed: ParsedName) -> ParsedName:
    """A name whose number gives its season and its episode in one, with both."""
    season, episode = divmod(parsed.episode or 0, 100)
    end = divmod(parsed.episode_end, 100) if parsed.episode_end else (None, None)
    return replace(
        parsed, season=season, episode=episode, episode_end=end[1] if end[0] == season else None
    )


def numbered_through(files: Iterable[FileFacts], show: Show) -> set[int]:
    """The files (by id) in a season's folder that count straight through the show, not from 1
    in each season: "Season 02/Glass Orchard - 13" after season 1's 12 is season 2's first.
    One number can't tell, so a folder's files tell together: theirs start past the seasons
    before it and run on past its own. Numbers that would fit either way (13 to 24 in season 2's
    folder) go as the release's other seasons beside it do, and keep their season when those
    don't tell. A name that says its season ("S02E14") goes by it."""
    numbered = show_episodes(show)
    folders: dict[tuple[PurePath, int], dict[int, int]] = defaultdict(dict)
    for facts in files:
        parsed = facts.parsed
        number, season = parsed.episode, parsed.folder_season
        if parsed.kind is Kind.EPISODE and parsed.season is None and number and season:
            folders[(facts.path.parent, season)][facts.id] = number
    told: dict[tuple[PurePath, int], bool | None] = {}  # None: either way
    for (folder, season), numbers in folders.items():
        before = sum(1 for episode in numbered if episode.season < season)
        own = sum(1 for episode in numbered if episode.season == season)
        if not before:
            continue  # season 1's numbers are the same either way, and tell nothing
        first, last = min(numbers.values()), max(numbers.values())
        if first <= before:
            told[(folder, season)] = False  # from 1 in its season
        else:
            told[(folder, season)] = True if last > own else None
    straight: set[int] = set()
    for (folder, season), says in told.items():
        if says is None:
            beside = {
                other_says
                for (other, _), other_says in told.items()
                if other != folder and other.parent == folder.parent
            }
            says = True in beside and False not in beside
        if says:
            straight.update(folders[(folder, season)])
    return straight


def counted_on(files: Iterable[FileFacts], show: Show, names: Mapping[int, str]) -> set[int]:
    """The files (by id) that count straight on through their show, of those named for its parts
    and no season ("The Harbour Line\\Outer Isles - 062"): many a release counts each part from 1
    again, and then nothing says which episode "The Harbour Line\\Outer\\05" is. `names` are the
    seasons' own.

    A folder's numbers count on when it's the first in its list ("01 - Harbour"), or when they start
    past as many episodes as its part has, among the show's of the seasons it's called as
    ("Outer\\125"). So do those of folders beside each other that are all apart, and go on from
    one another; a show of one season, whose parts are short, needs no more than that."""
    numbered, shows = show_episodes(show), (show.title, show.original_title)
    counted: set[int] = set()
    for part in _parts(files):
        first = part.files[0].parsed
        said = beside_its_show(first.best_title or "", shows, first.inside, first.season_name)
        called = seasons_called(said or "", names, *shows)
        its_own = [at for at, each in enumerate(numbered, start=1) if each.season in called]
        one_season = len(show.seasons) == 1
        if list_number(part.folder.name) == 1 or _counts_on(part, its_own, one_season=one_season):
            counted.update(facts.id for facts in part.files)
    return counted


def run_on(files: Iterable[FileFacts]) -> set[int]:
    """The files (by id) in folders beside each other in a show's whose numbers run on from one
    folder to the next, each number in one of them: "Harbour\\001" to "082", "Outer\\083" on. They
    count through the show, whatever the folders are called."""
    return {
        facts.id
        for part in _parts(files)
        if part.apart
        and any(part.first == high + 1 or low == part.last + 1 for low, high in part.beside)
        for facts in part.files
    }


@dataclass(frozen=True)
class _Part:
    """A folder's episodes, by the numbers their names give."""

    folder: PurePath
    files: tuple[FileFacts, ...]
    first: int  # the lowest of its numbers
    last: int  # and the highest
    beside: tuple[tuple[int, int], ...]  # those of the show's other folders beside it

    @property
    def apart(self) -> bool:
        """Whether no other folder has numbers among this one's."""
        return all(self.last < low or high < self.first for low, high in self.beside)


def _parts(files: Iterable[FileFacts]) -> list[_Part]:
    """Files' folders, each show's in one apart, with their numbers."""
    folders: dict[tuple[PurePath, str], list[FileFacts]] = defaultdict(list)
    for facts in files:
        parsed = facts.parsed
        if parsed.kind is Kind.EPISODE and parsed.episode is not None:
            show = normalize(parsed.inside or parsed.best_title or "")
            folders[(facts.path.parent, show)].append(facts)
    spans: dict[tuple[PurePath, str], tuple[int, int]] = {}
    for key, held in folders.items():
        numbers = [facts.parsed.episode or 0 for facts in held]
        spans[key] = min(numbers), max(numbers)
    return [
        _Part(
            folder,
            tuple(held),
            *spans[(folder, show)],
            beside=tuple(
                span
                for (at, of), span in spans.items()
                if at != folder and at.parent == folder.parent and of == show
            ),
        )
        for (folder, show), held in folders.items()
    ]


def _counts_on(part: _Part, its_own: Sequence[int], *, one_season: bool) -> bool:
    """Whether a folder's numbers count on through the show, by where the episodes of the seasons
    it's called as are in it (`its_own`, none when no season is called so), and the numbers of the
    folders beside it."""
    first, last = part.first, part.last
    if its_own and (its_own[0] == 1 or last < its_own[0] or its_own[-1] < first):
        return its_own[0] == 1
    if first > (len(its_own) or _A_PART):
        return True
    if one_season:
        return part.apart or first > last - first + 1
    every = ((first, last), *part.beside)
    ends = {high for _, high in every}
    goes_on = any(low > _A_PART or low - 1 in ends for low, _ in every)
    return bool(part.beside) and part.apart and goes_on


_A_PART = 26  # episodes: most parts of a show have no more


def show_episodes(show: Show) -> list[Episode]:
    """The show's numbered episodes, season 1 onwards, in order: what straight-through numbers
    count along."""
    return [episode for episode in show.episodes if episode.season > 0]


def at_index(
    numbered: Sequence[Episode], index: int, parsed: ParsedName, how: How
) -> Placement | None:
    """The episode at this place in a show's list (`show_episodes`), counted from 0, with as many
    after it as the file holds. None past either end."""
    if not 0 <= index < len(numbered):
        return None
    first = numbered[index]
    last = None
    if parsed.episode is not None and parsed.episode_end is not None:
        end = index + parsed.episode_end - parsed.episode
        # Several episodes in one file stay in one season, as media server apps name them.
        if index < end < len(numbered) and numbered[end].season == first.season:
            last = numbered[end].number
    return Placement(first.season, first.number, last, how)


def _aired_on(day: date, show: Show) -> Placement | None:
    """The one episode of the show's seasons that aired on this day, by TMDB's date, or else the
    one special: a daily show's names give no number. None when none did, or two did (a double
    bill)."""
    for listed in (show_episodes(show), show.season(0)):
        found = [episode for episode in listed if episode.aired == day]
        if found:
            first = found[0]
            alone = len(found) == 1
            return Placement(first.season, first.number, None, How.BY_DATE) if alone else None
    return None


def _special(
    parsed: ParsedName, show: Show, entry: Entry | None, minutes: float | None
) -> Placement | None:
    specials = show.season(0)
    if not specials:
        return None
    if parsed.episode is None and parsed.aired is not None:
        return _aired_on(parsed.aired, show)
    numbered = _numbered_special(parsed, specials)
    if parsed.season == 0 and numbered:
        return numbered  # named as media server apps number them: "S00E03", "S00E03-E04"
    listed = Listed(specials, (show.title, show.original_title))
    # A film is the special that has its name, or came out on its day.
    if entry is not None and entry.kind is TitleKind.MOVIE:
        found = _by_its_film(parsed, listed, entry, minutes)
        if found is not None:
            return found
    # "Quiet Hours - Special 05 - The Night Train": the release's own count says nothing of
    # TMDB's, but the name does.
    own, year = parsed.episode_title, parsed.dated
    named = listed.named(own, special=True, year=year) if own else None
    if named is not None:
        return _held(parsed, listed, named.at, named.last, minutes, How.BY_NAME)
    if parsed.folder_season != 0:
        return None
    titles = entry.titles if entry is not None else ()
    own = _its_names_own(parsed, (show.title, show.original_title or "", *titles))
    return None if own else numbered  # "03" in a "Specials" folder


def _its_names_own(parsed: ParsedName, shows: Iterable[str]) -> bool:
    """Whether the number of a video in a folder of specials ends its own name ("Commentary 2"),
    and so may count anything. After its show's name, by any of `shows`, it counts the show's
    specials: "The Bay Patrol Special 2"."""
    own = _NUMBER_LAST.fullmatch(parsed.episode_title or "")
    if own is None or int(own["number"]) != parsed.episode:
        return False
    after = (after_name(own["name"], show) for show in shows)
    return not any(rest is not None and _A_SPECIALS_WORD.fullmatch(rest) for rest in after)


_NUMBER_LAST = re.compile(r"(?P<name>.*?)\s*(?P<number>\d{1,4})")
_A_SPECIALS_WORD = re.compile(r"\W*(?:sp|specials?)?\W*", re.IGNORECASE)


def _numbered_special(parsed: ParsedName, specials: Sequence[Episode]) -> Placement | None:
    """A special by the number its name gives, with the ones after it the file holds: as many as
    the show lists. One with no number is the only one its show has, if any, unless its name gives
    another year."""
    numbers = {special.number for special in specials}
    number, last = parsed.episode, parsed.episode_end
    if number is None and len(numbers) == 1 and parsed.episode_title is None:
        number = min(numbers) if of_year(specials[0], parsed.dated) else None
    if number not in numbers:
        return None
    if last is not None and not (number < last and numbers.issuperset(range(number, last + 1))):
        last = None
    return Placement(0, number, last, How.NUMBERED)


def _by_its_film(
    parsed: ParsedName, listed: Listed, film: Entry, minutes: float | None
) -> Placement | None:
    """Where a file goes among its show's specials that TMDB has as a film too: at the special with
    the film's name, or the one from its day, whatever a release numbers it ("Special 05")."""
    on_its_day = [
        at
        for at, special in enumerate(listed.episodes)
        if film.start and special.aired and same_day(special.aired, film.start)
    ]
    parsed = replace(parsed, episode=None, episode_end=None)
    called = {(found.at, found.last) for name in film.titles if (found := listed.named(name))}
    for first, last in called if len(called) == 1 else ():
        if not on_its_day or any(first <= at <= last for at in on_its_day):
            return _held(parsed, listed, first, last, minutes, How.BY_NAME)
    if not on_its_day:
        return None
    return _held(parsed, listed, *listed.story(on_its_day[0]), minutes, How.BY_DATE)


def _held(
    parsed: ParsedName,
    listed: Listed,
    first: int,
    last: int,
    minutes: float | None,
    how: How,
) -> Placement | None:
    """Where a file of a special goes (its place in the list `first`, and `last` the same), or of
    a story the list has in parts: the one its name says it is ("Part 2"), or all of them, in a
    file as long as they are. None for a shorter one that says no part."""
    if last > first and parsed.piece is None:
        if listed.holds(first, last, minutes) is False:
            return None
        begins, ends = listed.episodes[first], listed.episodes[last]
        return Placement(begins.season, begins.number, ends.number, how)
    if last > first and parsed.piece is not None:
        first += parsed.piece - 1
        if first > last:
            return None
    return at_index(listed.episodes, first, parsed, how)


def fits_special(names: Iterable[str], special: Episode) -> bool:
    """Whether one of an entry's names is this special's, with or without its show's before it:
    "The Harbour Line: The Long Crossing" fits both of TMDB's "The Long Crossing (1)" and
    "(2)"."""
    if not special.title:
        return False
    theirs = _part_number(_plain(special.title))
    return any(
        similarity(_part_number(_plain(part)), theirs) >= _SAME_NAME
        for name in names
        for part in dict.fromkeys((name, name.split(": ", 1)[-1]))
    )


_ANY_SPECIAL = re.compile(r"\b(?:tv\s+)?specials?\b", re.IGNORECASE)


def _plain(name: str) -> str:
    """A special's name without the words any special could carry ("Special", "TV Special")."""
    return _ANY_SPECIAL.sub(" ", name).strip() or name


_PART = re.compile(r"\bpart\s*(\d+)(?:\s*of\s*\d+)?\b", re.IGNORECASE)


def _part_number(name: str) -> str:
    return _PART.sub(r"\1", name)


def same_day(a: date, b: date) -> bool:
    """Whether two listings' days are the same air date: they differ by a few days at most."""
    return abs(a - b) <= _SAME_DAY
