"""A show's episodes and specials, found by their titles, however a release writes them.

TMDB lists some stories in parts, "The Long Crossing (1)" to "(3)", that a release has in one
file, and others as one that a release has in several: a title can name one episode, a whole story,
or a piece of an episode (maku/core/pieces.py).
"""

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import timedelta
from difflib import SequenceMatcher
from statistics import median

from maku.core.catalog import Episode
from maku.core.pieces import last_piece
from maku.core.words import ROMAN, after_name, both_names, normalize, with_year

_NAMED = 0.9  # how alike a title and an episode's are when it's that episode's
_APART = 0.05  # and how much better it fits than any other
_MOST_OF_IT = 0.75  # how much of a story's length a file that holds it has, at the least


@dataclass(frozen=True)
class Found:
    """What a title names in a show's list."""

    at: int  # its place in the list
    last: int  # the last part's, for a whole story the list has in parts; else the same
    alike: float  # how alike the titles are, 0 to 1
    piece: bool = False  # the title is a piece's of it ("… Part 2"), and the list has it whole


@dataclass(frozen=True)
class _Said:
    """A title as words, in each way it reads."""

    episode: tuple[str, ...]  # as an episode's
    special: tuple[str, ...]  # as a special's: without the words that say it's one
    year: int | None  # the year it gives
    yearly: bool  # it's of one that comes every year: "Christmas Special"


class Listed:
    """Episodes and specials of a show (`episodes`), each at its place in that list."""

    def __init__(self, episodes: Sequence[Episode], shows: Iterable[str] = ()) -> None:
        """`shows` are the show's names, which a title may have or leave out."""
        self.episodes = episodes
        self._shows = list(dict.fromkeys(shows))
        self._at = {(each.season, each.number): at for at, each in enumerate(episodes)}
        self._titles = [title_words(e.title or "", special=e.season == 0) for e in episodes]
        self._by_title: dict[str, list[int]] = defaultdict(list)
        self._by_word: dict[str, set[int]] = defaultdict(set)
        for at, title in enumerate(self._titles):
            if title:
                self._by_title[title].append(at)
            for word in title.split():
                self._by_word[word].add(at)
        self._stories: dict[int, int] = {}  # the last part of each story, by its first
        for at, title in enumerate(self._titles):
            if title.endswith(" 1") and (last := self._last_part(at)) > at:
                self._stories[at] = last

    def index(self, season: int, number: int) -> int | None:
        """An episode's place in the list."""
        return self._at.get((season, number))

    def named(self, title: str, *, special: bool = False, year: int | None = None) -> Found | None:
        """The episode a title names, or the story; None when it names none, or could name more
        than one. A special's title is looked for among the specials first (`special`), an
        episode's among the episodes. `year` is the one its file's name gives, which tells a
        special that comes every year from the others."""
        said = self._said(title, year)
        if found := self._one(said, special=special):
            return found
        if cut := last_piece(title, counted=True):
            found = self._one(self._said(cut[0], year), special=special)
            return Found(found.at, found.last, found.alike, piece=True) if found else None
        runs = [
            (first, last)
            for first, last in self._stories.items()
            if self._titles[first].removesuffix(" 1") in self._read(said, first)
        ]
        return Found(*runs[0], 1.0) if len(runs) == 1 else None

    def alike(self, title: str, at: int, *, year: int | None = None) -> float:
        """How alike a title and the one at a place in the list are, from 0 to 1."""
        return self._fits(self._said(title, year), at)

    def story(self, at: int) -> tuple[int, int]:
        """The first and the last part of the story an episode is of: itself, when it's whole."""
        runs = self._stories.items()
        return next(((first, last) for first, last in runs if first <= at <= last), (at, at))

    def holds(self, first: int, last: int, minutes: float | None) -> bool | None:
        """Whether a file this long holds all of these episodes, not one of them. None when
        nothing says how long they are."""
        lengths = [each.minutes for each in self.episodes[first : last + 1] if each.minutes]
        lengths = lengths or [each.minutes for each in self.episodes if each.minutes]
        if not minutes or not lengths:
            return None
        return minutes >= _MOST_OF_IT * median(lengths) * (last - first + 1)

    def _last_part(self, first: int) -> int:
        story, last = self._titles[first].removesuffix(" 1"), first
        while last + 1 < len(self.episodes):
            here, part = self.episodes[last], self.episodes[last + 1]
            if (part.season, part.number) != (here.season, here.number + 1):
                break
            if self._titles[last + 1] != f"{story} {last + 2 - first}":
                break
            last += 1
        return last

    def _said(self, title: str, year: int | None = None) -> _Said:
        """The ways a title reads: each of its names, with the show's before it and without. A
        special's year may be in its title or beside it, in the list as in its file's name."""
        whole = (title,) if last_piece(title) else both_names(title)  # "(2 of 3)" is no name
        said = [each for name in whole for each in _AKA.split(name)]
        for show in self._shows:
            said += [rest for each in said if (rest := after_name(each, show))]
        said += [f"{show} {each}" for show in self._shows for each in said]
        unique = dict.fromkeys(said)
        special = [words for each in unique if (words := title_words(each, special=True))]
        dated = [with_year(words) for words in special]
        year = next((its for _, its in dated if its), year)
        if year:
            special += [way for plain, _ in dated for way in (plain, f"{plain} {year}")]
        return _Said(
            tuple({words: None for each in unique if (words := title_words(each))}),
            tuple(dict.fromkeys(special)),
            year,
            any(_EVERY_YEAR.fullmatch(plain) for plain, _ in dated),
        )

    def _read(self, said: _Said, at: int) -> tuple[str, ...]:
        """A title's ways, as the one at a place in the list is kept."""
        if self.episodes[at].season != 0:
            return said.episode
        return () if said.yearly and not self._from(at, said.year) else said.special

    def _from(self, at: int, year: int | None) -> bool:
        return of_year(self.episodes[at], year)

    def _one(self, said: _Said, *, special: bool) -> Found | None:
        """The one episode called so, or nearly so among those with most of the title's words."""
        every = dict.fromkeys((*said.episode, *said.special))
        same = {
            at for way in every for at in self._by_title.get(way, ()) if way in self._read(said, at)
        }
        same = {at for at in same if (self.episodes[at].season == 0) is special} or same
        if len(same) > 1:
            same = {at for at in same if self._from(at, said.year)} or same
        if same:
            at = min(same)
            return Found(at, at, 1.0) if len(same) == 1 else None
        near: set[int] = set()
        for way in every:
            words = set(way.split())
            shared = Counter(at for word in words for at in self._by_word.get(word, ()))
            near |= {
                at
                for at, count in shared.items()
                if count * 2 >= max(len(words), len(self._titles[at].split()))
            }
        alike = sorted(((self._fits(said, at), at) for at in near), reverse=True)
        if not alike or alike[0][0] < _NAMED:
            return None
        if len(alike) > 1 and alike[0][0] - alike[1][0] < _APART:
            return None
        return Found(alike[0][1], alike[0][1], alike[0][0])

    def _fits(self, said: _Said, at: int) -> float:
        return max((_alike(way, self._titles[at]) for way in self._read(said, at)), default=0.0)


def _alike(a: str, b: str) -> float:
    """How alike two titles are, from 0 to 1. Two parts of one story aren't the same, and a title
    a release adds a word to ("The Keeper of Tides Uncut") nearly is."""
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    alike = SequenceMatcher(None, a, b).ratio()
    if _NUMBER.findall(a) != _NUMBER.findall(b):
        return min(alike, _OTHER_PART)
    shorter, longer = sorted((a, b), key=len)
    if shorter.count(" ") >= _A_FEW_WORDS - 1 and longer.startswith(f"{shorter} "):
        return max(alike, _MORE_OF_IT)
    return alike


_OTHER_PART = 0.7
_MORE_OF_IT = 0.92
_A_FEW_WORDS = 3
_NUMBER = re.compile(r"\d+")
_AKA = re.compile(r"\s+aka\s+", re.IGNORECASE)
_ARTICLES = frozenset({"the", "a", "an"})
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
# What a list counts a title by, before it: "Special 3: The Night Train".
_LABEL = re.compile(
    r"^\s*(?:tv\s+)?(?:specials?|sp|episode|ep)\s*\#?\d{1,3}\s*[-–:]\s+(?=\S)", re.IGNORECASE
)
_IN_DIGITS = {word: str(n) for n, word in enumerate(("one", "two", "three", "four", "five"), 1)}
_IN_ROMAN = {word: str(n) for n, word in enumerate(ROMAN, 1)}
_PART = re.compile(
    rf"\b(?:part|pt|cd|dis[ck])\s*(?P<part>\d+|{'|'.join(_IN_DIGITS)}|{'|'.join(_IN_ROMAN)})\b"
    r"(?:\s*of\s*\w+)?|\b(?P<of>\d+)\s*of\s*\d+$"
)
# "Harbour Tales II", and "Harbour Tales II - Part 2" of it.
_LAST_NUMERAL = re.compile(rf"(?<=\s)(?:{'|'.join(_IN_ROMAN)})(?=(?:\s\d+)?$)")
_ANY_SPECIAL = re.compile(r"\b(?:tv )?specials?\b")
# A title that says no more than a number: "Episode 5", "Part 2".
_SAYS_NOTHING = re.compile(r"(?:episode|ep|chapter|part|pt|cd|dis[ck]|special)?\s*\d*")
_SHORTEST = 3  # letters of a title that says something
_YEAR_FIRST = re.compile(r"^((?:19|20)\d{2}) (.+)$")
# What a show may have a special of every year, and nothing else in its title.
_EVERY_YEAR = re.compile(
    r"(?:\s*\b(?:christmas|festive|holidays?|new|years?|eve|day|halloween|easter|thanksgiving"
    r"|valentines?|spring|summer|autumn|winter|vacation|annual|anniversary)\b)+"
)
_NEW_YEAR = timedelta(days=2)


def of_year(special: Episode, year: int | None) -> bool:
    """Whether a special may be of this year, by the day it aired: a New Year's is of the one
    before it as well. Any may where the year or the day isn't known."""
    if year is None or special.aired is None:
        return True
    return year in ((special.aired - _NEW_YEAR).year, (special.aired + _NEW_YEAR).year)


def title_words(title: str, *, special: bool = False) -> str:
    """A title as it's compared: its words without the articles, and its part in digits, as TMDB
    counts them ("Part Two" is "(2)", and so is a last "II"). With `special`, the words any
    special could carry go too: "Summer Vacation Special" is "summer vacation". Empty for one
    that says nothing."""
    plain = normalize(_THOUSANDS.sub("", _LABEL.sub("", title)))
    plain = _PART.sub(lambda found: _digits(found["part"] or found["of"]), plain)
    plain = _LAST_NUMERAL.sub(lambda found: _IN_ROMAN[found[0]], plain)
    if special:
        plain = " ".join(_ANY_SPECIAL.sub(" ", plain).split())
        plain = _YEAR_FIRST.sub(r"\2 \1", plain)  # "2015 Christmas Special"
        plain = plain.replace("xmas", "christmas")
    if _SAYS_NOTHING.fullmatch(plain) or len(re.sub(r"[\W\d_]", "", plain)) < _SHORTEST:
        return ""
    return " ".join(word for word in plain.split() if word not in _ARTICLES)


def _digits(number: str) -> str:
    return _IN_DIGITS.get(number) or _IN_ROMAN.get(number) or number
