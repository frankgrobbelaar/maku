"""A show's seasons by the names TMDB gives them.

Long shows' seasons go by names more than numbers: "The Harbour Line Storm Quest - 05", a folder
called "Outer Isles". On TMDB they're the show's season 5, "Storm Quest", and its season 2,
"Adventures in the Outer Isles".
"""

import re
from collections.abc import Collection, Mapping
from difflib import SequenceMatcher

from maku.core.words import after_name, normalize, numbered

# Words a season's name has or leaves out as it likes: "The Northern Crossings", "First Frost Arc".
_LOOSE = frozenset({"the", "a", "an", "in", "on", "of", "and", "series", "season", "arc", "saga"})
_ARTICLES = frozenset({"the", "a", "an"})
# What isn't a season's own name: "Season 2", "Part 3", "Specials".
_ONLY_A_NUMBER = re.compile(r"(?:season|series|part|volume|vol|book)?\s*\d*|specials?")
_MISSPELT = 0.9  # how alike two names are that are the same but for a letter
_FIRST_WORDS = 3  # a show's name is looked for in the first words of a longer one, up to these


def season_called(text: str, names: Mapping[int, str], *shows: str) -> int | None:
    """The season a text names, by a show's seasons' names (`names`, by number; `shows` the
    show's own, which may come before them): "Outer Isles" is "Adventures in the Outer Isles",
    and "Fog & Frost - Rival Harbours" the last it names, "Rival Harbours". A number alone is the
    season of that number ("The Harbour Line 2", "Quiet Hours II"). None when none is called so,
    or more than one could be: "Northern" is in two names, and one word of a name, such as "Storm"
    of "Storm Quest", may be several seasons'."""
    called = seasons_called(text, names, *shows)
    if len(called) != 1:
        return None
    said, own = _words(text), _words(_without_show(names[called[0]], shows))
    return None if len(said) == 1 < len(own) and said[0] in own else called[0]


def seasons_called(text: str, names: Mapping[int, str], *shows: str) -> list[int]:
    """The seasons a text may name, as `season_called` reads it: "Northern" is of two of The
    Harbour Line's, "The Northern Crossings" and "Northern League Champions"."""
    if (number := a_number(text)) is not None:
        return [number] if number in names else []
    said = _words(text)
    seasons = {
        number: own
        for number, name in names.items()
        if number > 0 and (own := _words(_without_show(name, shows)))
    }
    if not said:
        return []
    if same := [number for number, own in seasons.items() if own == said]:
        return same
    if last := [number for number, own in seasons.items() if said[-len(own) :] == own]:
        return [max(last, key=lambda number: len(seasons[number]))]
    if within := [number for number, own in seasons.items() if _holds(own, said)]:
        return within
    return [number for number, own in seasons.items() if _alike(own, said) >= _MISSPELT]


def have_names(names: Mapping[int, str], *shows: str) -> bool:
    """Whether a show's seasons have names of their own, past "Season 2"."""
    return any(n > 0 and _words(_without_show(name, shows)) for n, name in names.items())


def beside_its_show(
    title: str, shows: Collection[str], inside: str | None = None, season_name: str | None = None
) -> str | None:
    """What a title says of its season beside its show's name (`shows`, the names that goes by):
    "Storm Quest" of "The Harbour Line Storm Quest", or all of it for a folder in the show's
    (`inside`). A season's folder's own name counts first. None when it says no more than the
    show."""
    if season_name:
        return season_name
    if rest := next((rest for show in shows if (rest := after_name(title, show))), None):
        return rest
    theirs = {normalize(show) for show in shows}
    if inside and normalize(inside) in theirs and normalize(title) not in theirs:
        return title
    return None


def shows_named_first(text: str) -> list[str]:
    """The names a show may have when a longer name starts with it, to look for in turn: what
    comes before a dash or a colon ("The Harbour Line - First Light"), then the first word, the
    first two, and the first three."""
    parts = re.split(r"\s+[-–]\s+|:\s+", text)
    words = " ".join(parts).split()
    firsts = [" ".join(words[:count]) for count in range(1, min(_FIRST_WORDS, len(words) - 1) + 1)]
    unique: dict[str, str] = {}
    for name in (*(parts[:1] if len(parts) > 1 else ()), *firsts):
        if (plain := normalize(name)) and plain not in _ARTICLES:
            unique.setdefault(plain, name)
    return list(unique.values())


def a_number(text: str) -> int | None:
    """The number a text is, and no more: "2", "02" or "II". None for a year, and for a letter,
    which is as often a name ("X")."""
    plain = normalize(text)
    if len(plain.split()) != 1 or (len(plain) == 1 and not plain.isdecimal()):
        return None
    digits = numbered(f"season {plain}").split()[-1]
    return int(digits) if digits.isdecimal() and 0 < int(digits) < _A_YEAR else None


_A_YEAR = 100  # few shows have as many seasons, and a title's own number may be more


def _words(name: str) -> list[str]:
    """The words of a season's name that count. None for one that's only a number."""
    plain = normalize(name)
    if _ONLY_A_NUMBER.fullmatch(plain):
        return []
    return [word for word in plain.split() if word not in _LOOSE]


def _without_show(name: str, shows: tuple[str, ...]) -> str:
    """A season's name without its show's before it: "The Harbour Line: First Light"."""
    return next((rest for show in shows if (rest := after_name(name, show))), name)


def _holds(longer: list[str], words: list[str]) -> bool:
    """Whether a name has these words in it, one after another."""
    count = len(words)
    return any(longer[at : at + count] == words for at in range(len(longer) - count + 1))


def _alike(a: list[str], b: list[str]) -> float:
    return SequenceMatcher(None, " ".join(a), " ".join(b)).ratio()
