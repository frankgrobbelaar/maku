"""Comparing names: what's left of one when its case, its marks and its accents don't count."""

import re
import unicodedata

_ACCENT = re.compile("[\u0300-\u036f]")  # the marks Latin letters carry


def normalize(text: str) -> str:
    """A name reduced to what matters for comparing: letters and digits in lower case, without
    the accents of Latin letters ("Marée d'Hiver" is "maree dhiver", "Tōkyō" is "tokyo")."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = unicodedata.normalize("NFKC", _ACCENT.sub("", decomposed))
    folded = plain.casefold().replace("&", " and ")
    folded = re.sub(r"['\u2019`]", "", folded)  # apostrophes, straight or curly: "Captain's"
    return " ".join(re.sub(r"[^\w]+", " ", folded).split())


def after_name(text: str, name: str) -> str | None:
    """What a text says after a name it starts with, whatever marks and accents either has:
    "Marée d'Hiver - Low Tide" after "Maree d'Hiver" is "Low Tide", and "Maree d'Hiver"
    nothing (an empty text). None when it doesn't start with the name."""
    theirs = normalize(name).split()
    words = text.split()
    if not theirs:
        return None
    for at, word in enumerate(words):
        own = normalize(word).split()
        if own != theirs[: len(own)]:
            return None
        theirs = theirs[len(own) :]
        if not theirs:
            return re.sub(r"^[\s:._–-]+", "", " ".join(words[at + 1 :]))
    return None


def before_name(text: str, name: str) -> str | None:
    """What a text says before a name it ends with: "Low Tide - The Harbour Line" before "The
    Harbour Line" is "Low Tide". None when it doesn't end with the name."""
    words = text.split()
    for at in range(len(words)):
        if after_name(" ".join(words[at:]), name) == "":
            return " ".join(words[:at]).rstrip(" :._–-(")
    return None


def short_for(text: str, name: str) -> bool:
    """Whether a text is a name in short, as releases write one: its initials ("THL" or "hl" for
    "The Harbour Line"), or the name without its spaces."""
    said, words = normalize(text), normalize(name).split()
    if " " in said or len(words) < 2:
        return False
    first = "".join(word[0] for word in words)
    initials = {first, first[1:] if words[0] in _ARTICLES and len(words) > 2 else first}
    return said in initials or said == "".join(words)


_ARTICLES = frozenset({"the", "a", "an"})


def with_year(text: str) -> tuple[str, int | None]:
    """A name with a year after it, as the name and the year: "Starfall 1962" and "Starfall
    (1962)" are ("Starfall", 1962). A name without one, or that is a year ("1962"), comes back
    as it is."""
    if found := _WITH_YEAR.match(text.strip()):
        return found["name"], int(found["year"])
    return text.strip(), None


_WITH_YEAR = re.compile(r"^(?P<name>.*\S)(?:\s*[(\[]|\s+|\.)(?P<year>(?:19|20)\d{2})[)\]]?$")


def numbered(text: str) -> str:
    """A name with its number as it's compared, in digits and with nothing before it that only
    says it's one: "Starfall II", "Starfall 2" and "Starfall: Part Two" are "starfall 2"."""
    words = normalize(text).split()
    digits = (_WORDS.get(w) or (_ROMAN.get(w) if at else None) or w for at, w in enumerate(words))
    return _COUNTED.sub("", " ".join(digits))


ROMAN = ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x")
# "i" is as often the word: "The Keeper and I".
_ROMAN = {word: str(n) for n, word in enumerate(ROMAN, 1) if n > 1}
_WORDS = {
    word: str(n)
    for n, word in enumerate(
        "one two three four five six seven eight nine ten eleven twelve thirteen".split(),  # noqa: SIM905 - thirteen lines as a list
        1,
    )
}
_COUNTED = re.compile(r"\b(?:part|pt|chapter|vol|volume)\s+(?=\d)")


def both_names(text: str) -> tuple[str, ...]:
    """The names a text gives: itself, and each of two when one follows the other in brackets
    ("La Ligne du Port (The Harbour Line)")."""
    found = _TWO_NAMES.match(text)
    return (text, found["name"], found["other"]) if found else (text,)


_TWO_NAMES = re.compile(r"^(?P<name>[^()]+?)\s*\((?P<other>[^()]*[^\W\d_][^()]*)\)$")
