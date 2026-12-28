"""Telling a show's episodes by their own titles.

Releases count a show's episodes in their own ways: they leave out the ones that never aired
abroad, end its seasons elsewhere, or count a special among them. "Glass Orchard - S01E05 - The
Frost Fair" is TMDB's S01E06, and what follows it in its folder is one on too. A file's own title
says which episode it is when the show's list has it (maku/core/listed.py); a file whose title the
list spells otherwise, or that has none, goes as the files around it do. A special's number says
nothing beside others whose titles show the release counts them its own way.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePath

from maku.core.catalog import Show
from maku.core.identify import FileFacts
from maku.core.listed import Found, Listed, title_words
from maku.core.names import Kind, ParsedName
from maku.core.placing import How, Placement, at_index, place, show_episodes

_ITS_OWN = 0.75  # how alike a title and its number's episode's are, for the number to stand
_CLEARLY = 0.2  # how much better than that one another has to fit to be it instead


@dataclass(frozen=True)
class Told:
    """Where files go, by their numbers and their own titles together."""

    places: dict[int, Placement | None]
    titled: frozenset[int] = frozenset()  # the files whose own titles say so
    # Specials that went by their numbers though the list calls those otherwise: something else
    # may say what they are.
    doubtful: frozenset[int] = frozenset()


def by_titles(
    files: Iterable[FileFacts], places: Mapping[int, Placement | None], show: Show
) -> Told:
    """Where files go in a show, by their id: `places`, where their numbers put them, set right
    by their own titles. A special the show counts as an episode goes there, and an episode it
    counts as a special the other way. A story the list has in parts is all of them in a file as
    long as they are. A daily show's episode goes by the day it aired, when the list has one."""
    every = [
        facts
        for facts in files
        if facts.parsed.kind in (Kind.EPISODE, Kind.SPECIAL)
        and not (facts.parsed.aired and places.get(facts.id))
    ]
    listed = _List(show)
    numbered = {facts.id: listed.at(places.get(facts.id)) for facts in every}
    found = dict(places)
    titled: dict[int, int] = {}
    shared: dict[tuple[PurePath, int, int], list[FileFacts]] = defaultdict(list)
    for facts in every:
        named = listed.named(facts.parsed, numbered[facts.id])
        if named is None:
            continue
        if named.last != named.at and not listed.holds(named, facts.minutes):
            shared[(facts.path.parent, named.at, named.last)].append(facts)
            continue
        titled[facts.id] = named.at
        if named.at != numbered[facts.id] or named.last != named.at:
            found[facts.id] = listed.place(named, facts.parsed)
    its_part: set[int] = set()  # named for the story its number is a part of
    for (_, first, last), held in shared.items():
        in_order = _in_order(held, last - first + 1)
        for facts in held:
            at = numbered[facts.id]
            if facts.id in in_order:
                titled[facts.id] = first + in_order[facts.id]
                found[facts.id] = listed.numbered(titled[facts.id], facts.parsed)
            elif at is not None and first <= at <= last:
                its_part.add(facts.id)
            elif facts.parsed.kind is Kind.SPECIAL:
                found[facts.id] = None  # one of its parts, and nothing says which
    folders: dict[tuple[PurePath, int | None], list[FileFacts]] = defaultdict(list)
    specials: dict[PurePath, list[FileFacts]] = defaultdict(list)
    for facts in every:
        parsed = facts.parsed
        if parsed.kind is Kind.SPECIAL:
            specials[facts.path.parent].append(facts)
        elif parsed.episode is not None:
            season = parsed.season if parsed.season is not None else parsed.folder_season
            folders[(facts.path.parent, season)].append(facts)
    for held in folders.values():
        found.update(_as_around(held, numbered, titled, listed))
    for facts in every:
        if facts.id not in titled and listed.dated_otherwise(facts.parsed, found.get(facts.id)):
            found[facts.id] = None
    doubtful: set[int] = set()
    for held in specials.values():
        by_number = [
            facts.id
            for facts in held
            if facts.id not in titled and (at := found.get(facts.id)) and at.how is How.NUMBERED
        ]
        if _counted_its_own_way(held, titled, listed):
            found.update(dict.fromkeys(by_number))
        else:
            says = {f.id for f in held if title_words(f.parsed.episode_title or "", special=True)}
            doubtful.update(says.intersection(by_number) - its_part)
    return Told(found, frozenset(titled), frozenset(doubtful))


def told_by_titles(files: Sequence[FileFacts], show: Show) -> bool:
    """Whether files are a show's episodes by their own titles, whatever they call the show: its
    list has most of those they have, and several. Fewer than that have to say more than many
    shows' do ("Barges and the Beach", not "Pilot"), and be the episodes their numbers are."""
    named = [facts for facts in files if title_words(facts.parsed.episode_title or "")]
    if not named:
        return False
    told = by_titles(named, {}, show)
    spots = {(at.season, at.episode) for n in told.titled if (at := told.places.get(n))}
    if len(spots) >= _SEVERAL_TITLES:
        return len(told.titled) * 2 > len(named)
    for facts in named:
        by_title, by_number = told.places.get(facts.id), place(facts.parsed, show)
        said = title_words(facts.parsed.episode_title or "").split()
        if facts.id not in told.titled or by_title is None or by_number is None:
            return False
        same = (by_title.season, by_title.episode) == (by_number.season, by_number.episode)
        if not same or len(said) < _SAYS_ENOUGH:
            return False
    return True


_SEVERAL_TITLES = 3  # episodes: no other show has as many of the same titles
_SAYS_ENOUGH = 3  # words of a title few shows share


def _in_order(files: Sequence[FileFacts], parts: int) -> dict[int, int]:
    """Which part of a story (0 for the first) each file of one folder is, by its id, when they're
    all named for the story and none says its part: numbered as many as it has parts, they're its
    parts in that order. Empty when they're more or fewer."""
    numbers = sorted({f.parsed.episode for f in files if f.parsed.episode is not None})
    if len(numbers) != parts:
        return {}
    return {f.id: numbers.index(f.parsed.episode) for f in files if f.parsed.episode is not None}


def _counted_its_own_way(
    specials: Iterable[FileFacts], titled: Mapping[int, int], listed: _List
) -> bool:
    """Whether a folder's specials have a release's own numbers, not the show's list's: more of
    their titles are other specials' than their numbers'."""
    same = [
        listed.is_special(titled[facts.id], facts.parsed.episode)
        for facts in specials
        if facts.id in titled and facts.parsed.episode is not None
    ]
    return same.count(False) > same.count(True)


@dataclass(frozen=True)
class _Anchor:
    """A file whose title says which episode it is."""

    at: int  # where its number puts it in the show's list
    shift: int  # how many on from there it is
    past: bool  # its number is past the season's last episode


def _as_around(
    held: Sequence[FileFacts],
    numbered: Mapping[int, int | None],
    titled: Mapping[int, int],
    listed: _List,
) -> dict[int, Placement | None]:
    """The files of one folder whose titles don't say which episode they are, placed as the
    nearest ones before and after that do: as many on from where their numbers put them. Where
    those two don't agree, an episode is missing somewhere between them and nothing says where,
    so the file waits."""
    known = [(facts, numbered[facts.id], facts.parsed.episode or 0) for facts in held]
    starts = {at - number for _, at, number in known if at is not None and listed.is_episode(at)}
    if len(starts) > 1:
        return {}  # the folder's files aren't numbered one way
    start = starts.pop() if starts else 0
    anchors = sorted(
        (
            _Anchor(start + number, titled[facts.id] - start - number, at is None)
            for facts, at, number in known
            if facts.id in titled and listed.is_episode(titled[facts.id])
        ),
        key=lambda anchor: anchor.at,
    )
    found: dict[int, Placement | None] = {}
    for facts, at, number in known:
        if facts.id in titled or (at is not None and not listed.is_episode(at)):
            continue
        here = start + number
        before = next((anchor for anchor in reversed(anchors) if anchor.at <= here), None)
        after = next((anchor for anchor in anchors if anchor.at >= here), None)
        around = [anchor for anchor in (before, after) if anchor is not None]
        if not around:
            continue
        shifts = {anchor.shift for anchor in around}
        if len(shifts) > 1:
            found[facts.id] = None
        elif at is not None and 0 in shifts:
            continue  # its number stands
        elif at is not None and before is None:
            found[facts.id] = None  # the one missing may be between it and the first that's known
        elif at is not None or len(around) > 1 or around[0].past:
            found[facts.id] = listed.numbered(here + shifts.pop(), facts.parsed, episode=True)
    return found


class _List:
    """A show's episodes, and its specials after them, found by the files' titles."""

    def __init__(self, show: Show) -> None:
        self._began = show.first_aired
        self._episodes = show_episodes(show)
        self._every = [*self._episodes, *show.season(0)]
        self._listed = Listed(self._every, (show.title, show.original_title))

    def at(self, place: Placement | None) -> int | None:
        return self._listed.index(place.season, place.episode) if place is not None else None

    def is_episode(self, at: int) -> bool:
        """Whether it's one of the show's episodes, and no special."""
        return at < len(self._episodes)

    def is_special(self, at: int, number: int | None) -> bool:
        """Whether it's the show's special of this number."""
        return not self.is_episode(at) and self._every[at].number == number

    def dated_otherwise(self, parsed: ParsedName, place: Placement | None) -> bool:
        """Whether a file with a title of its own gives a year that's neither its episode's nor
        its show's: "01 - Holiday in Port (2021)" isn't the show's first, of 2019."""
        at = self.at(place)
        aired = self._every[at].aired if at is not None else None
        if not (parsed.dated and title_words(parsed.episode_title or "") and aired):
            return False
        return parsed.dated not in (aired.year, self._began.year if self._began else None)

    def holds(self, story: Found, minutes: float | None) -> bool:
        """Whether a file this long holds the whole of a story."""
        return self._listed.holds(story.at, story.last, minutes) is True

    def numbered(self, at: int, parsed: ParsedName, *, episode: bool = False) -> Placement | None:
        """What's at a place in the list, with as many after it as the file holds; only an
        episode, where that's asked for."""
        listed = self._episodes if episode else self._every
        return at_index(listed, at, parsed, How.BY_NAME)

    def place(self, named: Found, parsed: ParsedName) -> Placement | None:
        """Where a file goes that its title names, a whole story in it among them."""
        if named.last == named.at:
            return self.numbered(named.at, parsed)
        first, last = self._every[named.at], self._every[named.last]
        return Placement(first.season, first.number, last.number, How.BY_NAME)

    def named(self, parsed: ParsedName, numbered: int | None) -> Found | None:
        """The episode a file's own title names: the one its number gives (`numbered`) when the
        title fits that, or another it fits clearly better, or a story in parts. None when it
        names none, or could be more than one."""
        title = parsed.episode_title
        if title and parsed.episode_end is not None:
            title = _SEVERAL.split(title)[0]  # the first of the file's episodes
        if not title:
            return None
        year = parsed.dated
        fits = self._listed.alike(title, numbered, year=year) if numbered is not None else 0.0
        found = self._listed.named(title, special=parsed.kind is Kind.SPECIAL, year=year)
        if found is not None and (
            found.last != found.at or found.at == numbered or found.alike - fits >= _CLEARLY
        ):
            return found
        return (
            Found(numbered, numbered, fits) if numbered is not None and fits >= _ITS_OWN else None
        )


_SEVERAL = re.compile(r"\s+[+/|&]\s+|\s*;\s*")  # "Pilot + Low Tide"
