"""One episode or film in several files: which piece of it each file is, told from its copies.

A long special can come in two or three files ("The Night Train - Part 1", "… CD2", "S00E12b"),
and so can a film. They're no copies of each other, though each is the same episode: a copy may be
set aside, a piece never. A name says which it is, and a file's length tells where a name doesn't.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import PurePath

from maku.core.scene import (
    EPISODE_CODE,
    RELEASE_START,
    as_words,
    read_scene,
    without_copy_marker,
    without_ids,
)
from maku.core.words import numbered

_IN_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
_IN_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6}
_IN_LETTERS = {"a": 1, "b": 2, "c": 3, "d": 4}
_SAID = rf"\d{{1,2}}|{'|'.join(_IN_WORDS)}|(?<=[\s._-])(?:iv|vi?|i{{1,3}})"  # not "Le Parti"
_LAST = re.compile(
    r"[\s._,-]*[(\[]?(?<![^\W_])(?:"
    rf"(?:cd|dis[ck]|dvd|part|pt)[\s._-]*(?P<part>{_SAID})(?:\s*of\s*[a-z0-9]{{1,5}})?"
    r"|(?P<of>\d{1,2})\s*of\s*\d{1,2})[)\]]?\s*$",
    re.IGNORECASE,
)
_COUNTED = re.compile(r"[\s._-]*\((?P<number>\d{1,2})\)\s*$")
# A letter after an episode's or a special's number: "Special 01b - …", "[Group] Quiet Hours - 05a".
_LETTERED = re.compile(
    r"(?:\s[-–]\s*|\b(?:sp|special|episode|ep)[\s._-]*)\d{1,4}(?P<letter>[a-c])(?![a-z0-9])",
    re.IGNORECASE,
)


def last_piece(name: str, *, counted: bool = False) -> tuple[str, int] | None:
    """A name without the piece it ends with, and which piece that is: "The Night Train - Part
    2", "… pt2", "… CD2" and "… (2 of 3)" are the second of "The Night Train". With `counted` a
    bare "(2)" is one too, which says a file is a copy as often. None without one."""
    if found := _LAST.search(name):
        return name[: found.start()], _number(found["part"] or found["of"])
    if counted and (found := _COUNTED.search(name)):
        return name[: found.start()], int(found["number"])
    return None


def piece_of(stem: str) -> int | None:
    """Which piece of its episode a file's name (without its extension) says it is, by the end of
    the episode's own title (`last_piece`) or a letter after its number ("S00E05b")."""
    stem = without_copy_marker(stem)[0]
    name = as_words(stem)
    if scene := read_scene(stem):
        if scene.piece:
            return scene.piece
        name = scene.episode_title if scene.says_episode else scene.title
    if name and (found := last_piece(name)):
        return found[1]
    return _letter(stem)


@dataclass(frozen=True)
class File:
    """One of the files that hold an episode or a film."""

    path: PurePath
    minutes: float | None = None  # its length; None when nothing could read it
    size: int | None = None  # in bytes


@dataclass(frozen=True)
class Story:
    """The episode or the film they hold, as TMDB lists it."""

    title: str | None = None
    minutes: float | None = None
    special: bool = False
    film: bool = False


_WHOLE = 0.8  # of the length its list gives it: as long as that, a file is all of it
_PART = 0.62  # and shorter than that, as likely a part (a half hour's episode can run 20 minutes)
_MOST = 9  # pieces: "Disc 12" is one of a pile


def pieces_of[T](files: Mapping[T, File], story: Story) -> dict[T, int]:
    """Which piece each of these files of one episode or film is, for those that are one: the
    others hold all of it.

    Two that say different numbers are pieces. One number alone is a piece's when it follows the
    episode's own number or title, unless the title has it too ("The Long Night, Part 2") or the
    file is as long as all of it."""
    said = {key: found for key, file in files.items() if (found := _said(file.path, story))}
    parts = {each.piece for each in said.values() if each.worded}
    if len(parts) == 1 and parts <= _own_numbers(story):
        said = {key: each for key, each in said.items() if not each.worded}
    if len({each.piece for each in said.values()}) == 1:
        said = {
            key: each
            for key, each in said.items()
            if each.ours or (each.follows and not _whole(files[key], story))
        }
    pieces = {key: each.piece for key, each in said.items()}
    rest = {key: file for key, file in files.items() if key not in pieces}
    pieces |= _in_brackets(rest, story, beside_pieces=bool(pieces))
    if pieces and 1 not in pieces.values():  # the release leaves the first one's number out
        longest = max(files[key].minutes or 0 for key in pieces)
        for key, file in rest.items():
            short = not _whole(file, story) and (file.minutes or 0) <= 1.5 * longest
            if key not in pieces and short:
                pieces[key] = 1
    return pieces


def is_copy(file: File, kept: File, story: Story, piece: int | None = None) -> bool:
    """Whether a file taken for a copy of another (of the same `piece`, for one of several) may be
    set aside for the one kept: nothing says that it holds what that one doesn't. What the names
    and the lengths leave open is no copy."""
    ours, theirs = file.minutes or 0, kept.minutes or 0
    if file.size and file.size == kept.size and ours == theirs:
        return True  # the very same
    known = ours > 0 and theirs > 0
    if piece is not None:  # another release may cut it elsewhere
        return not known or _alike(ours, theirs)
    by_name = story.special or story.film
    if by_name and _numbered_apart(file.path, kept.path):
        return False
    if _hint(file.path, story) != _hint(kept.path, story):
        return known and _alike(ours, theirs) and _whole(kept, story)
    if _whole(kept, story):
        return ours <= 1.4 * theirs  # any longer, and it may be two episodes
    if _disc_folder(file.path) != _disc_folder(kept.path):
        return False
    if by_name and _count(file.path) != _count(kept.path):
        return False
    if _too_short(file, story) and _too_short(kept, story):
        return False
    return not known or ours <= 1.1 * theirs


def told_by_folder(path: PurePath, story: Story) -> bool:
    """Whether only its folder says which piece a file is ("Starfall (2008)\\CD2\\Starfall")."""
    alone = type(path)(path.name)
    return _said(path, story) is not None and _said(alone, story) is None


# An episode's number in a name without a code. What comes before it is its season's: "Disc 2 - 05".
_NUMBER = re.compile(
    r"(?:^|\s[-–]\s*|(?<![^\W_])(?:episode|ep|e|sp|special)[\s._-]*)\d{1,4}(?:v\d|[a-c])?"
    r"(?![^\W_])(?!\s*of\b)",
    re.IGNORECASE,
)
_MAY_SAY = re.compile(r"cd|dis[ck]|dvd|part|pt|\d[\s._]*of|\d[a-d]", re.IGNORECASE)
_OURS = re.compile(r"\s-\spt(?P<number>\d)$")  # as Maku names one: "… - pt2"
# "DVD5" and "DVD9" are kinds of disc, and "Part a" starts a title as often as "Part A" ends one.
_ON_DISC = re.compile(
    r"(?<![^\W_])(?:cd|dis[ck]|dvd(?![59](?!\d)))[\s._-]*(?P<number>\d{1,2})(?![^\W_])",
    re.IGNORECASE,
)
_IN_PARTS = re.compile(
    rf"(?<![^\W_])(?:part|pt)[\s._-]*(?P<number>{_SAID}|[a-d](?=[\s._]*(?:$|[-–()\[\]])))"
    r"(?:(?![^\W_])|(?=of))",
    re.IGNORECASE,
)
_OF_SO_MANY = re.compile(
    r"(?<![^\W_])(?P<number>\d{1,2})[\s._]*of[\s._]*\d{1,2}(?![^\W_])", re.IGNORECASE
)
_YEAR = re.compile(r"[(\[]?(?<!\d)(?:19|20)\d{2}(?!\d)[)\]]?")
_DIGITS = re.compile(r"\s*\d+")


@dataclass(frozen=True)
class _Said:
    """Which piece a file says it is."""

    piece: int
    worded: bool = False  # "Part 2", as its title may say too
    follows: bool = True  # its episode's own number or title, not another name
    ours: bool = False  # the name Maku gave it


def _said(path: PurePath, story: Story) -> _Said | None:
    """Which piece a file says it is, by its name after its episode's number, or by a folder of
    its own ("The Night Train\\CD2")."""
    if not _MAY_SAY.search(f"{path.parent.name} {path.stem}"):
        return None  # most files, sooner
    stem = without_copy_marker(path.stem)[0]
    if ours := _OURS.search(stem):
        return _Said(int(ours["number"]), ours=True)
    scene = read_scene(stem)
    if letter := (scene.piece if scene else None) or _letter(stem):
        return _Said(letter)
    own, code = _own_part(stem)
    if found := _piece_in(own):
        piece, before, worded = found
        called = _plain(before)
        follows = _is_called(called, story.title) if called else code
        return _Said(piece, worded, follows)
    folder = _piece_in(path.parent.name)
    if folder is None:
        return None
    piece, before, _ = folder
    whole = before.strip(" ._-([") or path.parent.parent.name
    called = _plain(whole)
    its_own = (
        EPISODE_CODE.search(whole) is not None
        or _is_called(called, story.title)
        or (called != "" and called == _plain(stem))
    )
    return _Said(piece) if its_own else None


def _own_part(stem: str) -> tuple[str, bool]:
    """What a name says of its episode, after the episode's number: all of a name without one, and
    whether it has one."""
    found = EPISODE_CODE.search(stem) or _NUMBER.search(stem)
    return (stem[found.end() :], True) if found else (stem, False)


def _piece_in(text: str) -> tuple[int, str, bool] | None:
    """The piece a text says last, what comes before it, and whether it's in words a title may
    have: a disc's number tells more than "Part 2"."""
    for way in (_ON_DISC, _IN_PARTS, _OF_SO_MANY):
        for found in reversed(list(way.finditer(text))):
            if 0 < (piece := _number(found["number"])) <= _MOST:
                return piece, text[: found.start()], way is not _ON_DISC
    return None


def _in_brackets[T](files: Mapping[T, File], story: Story, *, beside_pieces: bool) -> dict[T, int]:
    """The files numbered in brackets that are pieces: a special's all counted from "(1)" on, or
    "(2)" beside its "- pt1". An episode's or a film's are copies as often (Windows names them
    so), unless they're too short to be."""
    if len(files) < 2 and not beside_pieces:
        return {}
    counted = {
        key: number for key, file in files.items() if (number := _count(file.path)) is not None
    }
    numbers = set(counted.values())
    from_one = len(numbers) > 1 and numbers == set(range(1, len(numbers) + 1))
    if len(counted) < len(files) or numbers & _own_numbers(story):
        return {}
    if not (from_one or beside_pieces):
        return {}
    if story.special:
        lengths = [file.minutes or 0 for file in files.values() if _whole(file, story)]
        copies = len(lengths) == len(files) > 1 and _alike(min(lengths), max(lengths))
        return {} if copies else counted
    return counted if all(_too_short(file, story) for file in files.values()) else {}


def _hint(path: PurePath, story: Story) -> int | None:
    """The piece a file says it is, but for its title's own number."""
    said = _said(path, story)
    return said.piece if said and not (said.worded and said.piece in _own_numbers(story)) else None


def _numbered_apart(one: PurePath, other: PurePath) -> bool:
    """Whether two names are the same but for a number: "disc2_title04" and "disc2_title05"."""
    ours, theirs = (_plain(_own_part(without_copy_marker(p.stem)[0])[0]) for p in (one, other))
    numbers = [[int(number) for number in _DIGITS.findall(name)] for name in (ours, theirs)]
    return numbers[0] != numbers[1] and _DIGITS.sub("", ours) == _DIGITS.sub("", theirs)


def _disc_folder(path: PurePath) -> int | None:
    found = _piece_in(path.parent.name)
    return found[0] if found else None


def _count(path: PurePath) -> int | None:
    """The number in brackets a name ends with, but for its release's tags: "Low Tide (2) [SD]"."""
    found = _COUNTED.search(as_words(path.stem) or "")
    return int(found["number"]) if found else None


def _own_numbers(story: Story) -> set[int]:
    """The numbers in a title: 2 for "The Missing Ledger (2)", "Part Two - Dawn", "Starfall II"."""
    return {int(word) for word in numbered(story.title or "").split() if word.isdecimal()}


def _is_called(name: str, title: str | None) -> bool:
    """Whether a name is a title, alone or after its show's."""
    title = _plain(title or "")
    return title != "" and (name == title or name.endswith(f" {title}"))


def _plain(text: str) -> str:
    """A name's own words as they're compared, without its year and its release's words."""
    if words := RELEASE_START.search(text):
        text = text[: words.start()]
    return numbered(_YEAR.sub(" ", as_words(without_ids(text)) or ""))


def _letter(stem: str) -> int | None:
    found = _LETTERED.search(stem)
    return _number(found["letter"]) if found else None


def _number(said: str) -> int:
    said = said.casefold()
    return _IN_WORDS.get(said) or _IN_ROMAN.get(said) or _IN_LETTERS.get(said) or int(said)


def _whole(file: File, story: Story) -> bool:
    return bool(file.minutes and story.minutes and file.minutes >= _WHOLE * story.minutes)


def _too_short(file: File, story: Story) -> bool:
    return bool(file.minutes and story.minutes and file.minutes < _PART * story.minutes)


def _alike(one: float, other: float) -> bool:
    """Whether two lengths in minutes are the same, but for a few seconds."""
    return abs(one - other) <= max(0.01 * max(one, other), 1 / 3)
