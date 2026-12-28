"""Reading a release's name by its parts.

A title ends where the episode code, the day it aired, the year or the release's own words begin
("glass.orchard.s01e05e06.720p", "The.Harbour.Line.2019.01.15", "Starfall.2008.1080p.BluRay",
"Starfall (2008) [BD 1080p]"), and what follows an episode code or a day is the episode's own
title, up to the release's words.
"""

import re
from dataclasses import dataclass
from datetime import date

# An episode code, one episode's or several's: "S01E05", "s01e05e06", "S01E05-E06", "S01E05-06",
# "S01E05 + S01E06", "S01 - E05", "1x05", "1x05-06", "1x05x06", "1x05-1x06"; a season numbered by
# its year, "S2019E05"; and with a version ("S01E05v2") or a part's letter ("S01E05a").
EPISODE_CODE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"s(?P<season>(?:19|20)\d{2}|\d{1,2})(?:[\s._]?-)?[\s._]?(?:episode|ep|e)[\s._-]?"
    r"(?P<episode>\d{1,4})"
    r"(?:(?:[-+&,~]|\s*[+&]\s*|\s*[-+&,~]\s*(?:s(?P=season)[\s._-]?)?ep?"
    r"|[\s._]?s(?P=season)[\s._-]?ep?|[\s._]?ep?)(?P<end>\d{1,4}))*"
    r"|(?P<xseason>\d{1,2})x(?P<xepisode>\d{2,4})"
    r"(?:(?:[-+&,~x]|\s*[-+&,~]?\s*(?P=xseason)x)(?P<xend>\d{2,4}))*"
    r")(?:v\d|(?P<letter>[a-d]))?(?![a-z0-9])",
    re.IGNORECASE,
)
# A recap a release puts between two episodes: "S01E13.5", "13.5".
_HALF = re.compile(r"\.5(?=$|[\s\[(_-])")
_MOST_IN_A_FILE = 60  # episodes in one file: a number further on is none ("S01E05-1080")
# A daily show's air date, after its title: "The.Harbour.Line.2019.01.15", "… - 2019-01-15 - …".
_AIR_DATE = re.compile(
    r"(?<![0-9])(?P<year>(?:19|20)\d{2})(?P<mark>[._ -])(?P<month>0[1-9]|1[0-2])"
    r"(?P=mark)(?P<day>0[1-9]|[12]\d|3[01])(?![0-9])"
)
# A season in words ("Season Two", "Second Season"), or as other languages have it ("Staffel 2",
# "2. Staffel", "Saison 2").
_NUMBERS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
_ORDINALS = (
    *("first", "second", "third", "fourth", "fifth"),
    *("sixth", "seventh", "eighth", "ninth", "tenth"),
)
_SEASONS_ABROAD = r"staffel|saison|temporada|stagione|seizoen|sezon|säsong|sæson|sesong|kausi"
_SEASON_SAID = re.compile(
    rf"\b(?:(?P<ordinal>{'|'.join(_ORDINALS)})[\s._-]+(?P<its>season|series)\b"
    rf"|(?P<word>season|series)[\s._-]+(?P<number>{'|'.join(_NUMBERS)})\b"
    rf"|(?P<place>\d{{1,2}})(?:\.|[ªº]|[eè]re?|[eè]me|[ae])?[\s._-]+(?:{_SEASONS_ABROAD})\b"
    r"(?![\s._-]*\d)"
    rf"|(?:{_SEASONS_ABROAD})[\s._-]*(?P<count>\d{{1,3}})(?!\d))",
    re.IGNORECASE,
)
_EPISODE_WORDS = (
    r"(?:episodes?|eps?\.?|e|folge|épisode|episodio|cap[ií]tulo|aflevering|avsnitt|odcinek|jakso)"
)
_THEN_AN_EPISODE = re.compile(
    rf"[\s._,-]+(?:{_EPISODE_WORDS}[\s._-]*(?:{'|'.join(_NUMBERS)}\b|\d)|\d)", re.IGNORECASE
)
# A season and an episode written out, in any separators: "Season 2 - Episode 1",
# "Season.2.Episode.1", and British shows' "Series 2, Ep 1". Read as the code they stand for.
_SPELLED_CODE = re.compile(
    rf"\b(?:season|series)[\s._-]*(?P<season>\d{{1,2}})[\s._,-]+{_EPISODE_WORDS}[\s._-]*"
    rf"(?:(?P<episode>\d{{1,4}})(?!\d)|(?P<said>{'|'.join(_NUMBERS)})\b)",
    re.IGNORECASE,
)
# Two episodes or more in a file, said so: "Episode 1 & 2", "Episodes 1 and 2".
_TOGETHER = re.compile(
    r"\b(?P<word>episodes?|eps?\.?)[\s._-]*(?P<first>\d{1,4})\s*(?:[&+]|and\b)\s*"
    r"(?P<last>\d{1,4})(?!\d)",
    re.IGNORECASE,
)
# A year in a name, in brackets or not: "Starfall.2008.1080p", "Starfall (2008)"; not one of a
# span of years ("1989-2019").
_NAME_YEAR = re.compile(
    r"[(\[]?(?<![0-9])(?<![0-9]-)(?P<year>(?:19|20)\d{2})(?![0-9])(?!-\d)[)\]]?"
)
# A file's checksum as a release tags it, whose digits are no year's: "[001D1999]".
_CHECKSUM = re.compile(r"[\s._]*[\[(][0-9a-f]{8}[\])]", re.IGNORECASE)
# A film listed by its year: "2008 - Starfall", "(2008) Starfall".
_YEAR_FIRST = re.compile(
    r"(?P<tags>(?:\s*\[(?!(?:19|20)\d{2}\])[^\]]*\])*)\s*"
    r"(?:[(\[](?P<tagged>(?:19|20)\d{2})[)\]]\s*(?:[-–]\s+)?|(?P<listed>(?:19|20)\d{2})\s+[-–]\s+)"
    r"(?=(?P<letter>[^\W\d_])|\w)"
)
# A release's own words: where a name's title has ended, whatever follows them.
RELEASE_START = re.compile(
    r"(?<![a-z0-9])(?:\d{3,4}[pi]|4k|uhd|blu-?ray|bdrip|brrip|bdremux|remux|web-?dl|web-?rip|hdtv"
    r"|pdtv|dvdrip|dvdscr|hdrip|x26[45]|h\.?26[45]|hevc|xvid|divx)(?![a-z0-9])",
    re.IGNORECASE,
)
# A release's words that can follow a title or its year, beside those: its source, sound and cut
# ("Starfall.2008.EXTENDED", "(2016) [WEB]") and its languages ("Starfall.2008.German.DL").
_RELEASE_TAGS = (
    r"bd|web|dvd|dvdr|dvd[59]|avc|av1|hdr\w*|dv|dovi|sdr|aac\w*|ac3|e?-?ac-?3|dts\w*|truehd|flac"
    r"|opus|atmos|ddp?\d?|10-?bits?|8-?bits?|hi10p?|extended|unrated|uncut|uncensored|censored"
    r"|remastered|theatrical|imax|criterion|director'?s|proper|repack|rerip|internal|limited"
    r"|complete|batch|raws?|readnfo|3d|h?sbs|pal|ntsc|ws|fs|multi\w*|dl|dual|tri|audio|dubbed|dub"
    r"|subbed|subs?|hardsubs?|softsubs?|vostfr|vost|vff|vfq|vf|english|eng|german|french"
    r"|truefrench|spanish|castellano|latino|italian|ita|dutch|flemish|nordic|swedish|danish"
    r"|norwegian|finnish|polish|russian|portuguese|japanese|korean|chinese|hindi|turkish|czech"
    r"|hungarian"
)
_RELEASE_WORD = re.compile(rf"(?:{RELEASE_START.pattern}|(?:{_RELEASE_TAGS}))", re.IGNORECASE)
_AFTER_YEAR = re.compile(
    rf"(?:[\s._-]*[(\[])?[\s._-]*(?:$|[)\]]|(?:{_RELEASE_TAGS})(?![a-z0-9]))", re.IGNORECASE
)
# Brackets in a name's title, and a release's words or checksum in them: "Starfall [1080p] (2008)".
_BRACKETS = re.compile(r"\s*[\[(](?P<inside>[^\[\]()]*)[\])]")
_RELEASE_TAG_WORD = re.compile(
    rf"\s*(?:(?:{_RELEASE_TAGS})(?![a-z0-9])|[0-9a-f]{{8}}\s*$)", re.IGNORECASE
)
_LEADING_TAGS = re.compile(r"^(?:\s*\[[^\]]*\])+\s*")  # a group's name: "[Group] …"
_COPY_MARKER = re.compile(
    r"\s*(?:\(copy\)|-\s*copy(?:\s*\(\d+\))?|\((?P<number>[1-9]\d?)\))\s*$", re.IGNORECASE
)
_GROUP_AT_END = re.compile(r"-[a-z0-9]+$", re.IGNORECASE)  # and at the end: "…x264-GROUP"
# Media server apps' tags of a title's ids and editions in a name: "{tmdb-12345}",
# "{imdb-tt1234567}", "[tmdbid-12345]", "{edition-Director's Cut}".
_ID_TAG = re.compile(
    r"\s*(?:[{\[](?:tmdb|imdb|tvdb)(?:id)?[-=][a-z0-9]+[}\]]|\{edition-[^{}]*\})", re.IGNORECASE
)
_TMDB_ID = re.compile(r"[{\[]tmdb(?:id)?[-=](?P<id>\d+)[}\]]", re.IGNORECASE)
# A film's edition written out after its title or year, which the end of the name, a bracket, the
# year or the release's words follow: "Special Edition", "Director's Cut", "Theatrical Version".
# Not a title that is one ("Deluxe Edition (2016)"), nor a show's name an episode follows ("Glass
# Orchard Special Edition - 05").
_EDITION = re.compile(
    r"(?<=[^\s._-])[\s._-]+(?:special(?:[\s._-]+extended)?|extended|collector'?s|ultimate|"
    r"anniversary|limited|deluxe|definitive|remastered|uncut|unrated|theatrical|director'?s)"
    r"[\s._-]+(?:edition|cut|version)"
    rf"(?=[\s._-]*(?:$|[(\[{{]|(?:19|20)\d{{2}}(?!\d)|{RELEASE_START.pattern}"
    rf"|(?:{_RELEASE_TAGS})(?![a-z0-9])))",
    re.IGNORECASE,
)
# A show's name in lenticular brackets, as Japanese names write some: 【港の灯】.
LENTICULAR = re.compile(r"【(?P<title>[^【】]+)】")
# Full-width letters, digits and marks (U+FF01 to U+FF5E), as Japanese names have them, and the
# ideographic space: the plain ones they stand for.
_FULL_WIDTH = {code: code - 0xFEE0 for code in range(0xFF01, 0xFF5F)} | {0x3000: 0x20}


@dataclass(frozen=True)
class Scene:
    """A name by its parts."""

    title: str | None  # what comes before its episode code, its day, its year or its release's
    year: int | None = None
    season: int | None = None
    episode: int | None = None
    end: int | None = None  # the last episode, when the file holds several
    episode_title: str | None = None  # what comes between its code or day and the release's words
    coded: bool = False  # it has an episode code
    recap: bool = False  # its code is between two episodes' ("S01E13.5"): no episode's number
    piece: int | None = None  # "S01E05b": the second of the files that hold it together
    dated: bool = False  # a daily show's name: a day in place of an episode code
    aired: date | None = None  # that day, when there was one: not "2019.02.30"

    @property
    def says_episode(self) -> bool:
        """Whether its code or its day says that it's an episode, and which."""
        return self.coded or self.dated


def read_scene(stem: str) -> Scene | None:
    """A name read by its parts: its title ends at its episode code ("S01E05", "1x05") or a daily
    show's air date ("2019.01.15"), at a year its release's words or nothing follow
    ("Starfall.2008.1080p", "Northern Lights 2004", "Starfall (2008)"), or at those words
    ("Show.1080p.WEB-DL"). A year followed by another is the title's ("1958.2021.1080p" is 1958,
    of 2021), and so is one past next year ("Starfall 2049"). None for a name with none of
    them."""
    stem = _CHECKSUM.sub("", stem)
    code = EPISODE_CODE.search(stem)
    mark: re.Match[str] | None = code
    aired: date | None = None
    if code is None and (dated := _air_date(stem)) is not None:
        mark, aired = dated
    cut = mark.start() if mark else len(stem)
    year: int | None = None
    for found in _NAME_YEAR.finditer(stem, 0, cut):
        if found.start() == 0:
            continue  # a title can't be empty: "2087.2009.1080p" is the film 2087
        if not a_year(int(found["year"])):
            continue  # no film is of that year yet: "Starfall 2049" is a title
        rest = stem[found.end() : cut]
        if _AFTER_YEAR.match(rest) or RELEASE_START.match(rest.lstrip(" ._-([")):
            year, cut = int(found["year"]), found.start()
            break
    if year is None and (words := RELEASE_START.search(stem, 0, cut)):
        cut = _opened(stem, words.start())
    if mark is None and year is None and cut == len(stem):
        return None
    title = as_words(stem[:cut])
    if mark is None:
        return Scene(title, year)
    after = stem[mark.end() :]
    recap = _HALF.match(after) if code else None
    if recap:
        after = after[recap.end() :]
    if words := RELEASE_START.search(after):
        after = after[: words.start()]
    elif not after.strip().count(" "):
        after = _GROUP_AT_END.sub("", after)  # "S01E02-GROUP"
    own = as_words(after)
    if own and _AFTER_YEAR.fullmatch(own):
        own = None
    if code is None:
        return Scene(title, year, episode_title=own, dated=True, aired=aired)
    if recap:
        return Scene(title, year, episode_title=own, coded=True, recap=True)
    episode = int(code["episode"] or code["xepisode"])
    end = int(code["end"] or code["xend"] or 0)
    return Scene(
        title,
        year,
        season=int(code["season"] or code["xseason"]),
        episode=episode,
        end=end if 0 < end - episode <= _MOST_IN_A_FILE else None,
        episode_title=own,
        coded=True,
        piece=" abcd".index(code["letter"].casefold()) if code["letter"] else None,
    )


def _air_date(stem: str) -> tuple[re.Match[str], date | None] | None:
    """Where a daily show's name gives the day its episode aired ("2019.01.15", "2019-01-15"),
    and the day: None for one that never was ("2019.02.30") or is past next year, though the name
    is still a day's, its numbers no episode's."""
    if (found := _AIR_DATE.search(stem)) is None:
        return None
    try:
        day = date(int(found["year"]), int(found["month"]), int(found["day"]))
    except ValueError:
        return found, None
    return found, day if a_year(day.year) else None


def year_last(name: str, *, film: bool = False) -> str:
    """A name listed by its year with the year after it, where it's read: "2008 - Starfall" and
    "(2008) Starfall" are "Starfall (2008)", and so is a `film`'s that starts with a number:
    "1995 - 12 Harbours". One with another year is a title that starts with its own: "1958 - A
    Harbour Story (2021)"."""
    found = _YEAR_FIRST.match(name)
    if found is None or a_year(int(found["tagged"] or found["listed"])) is None:
        return name
    if found["letter"] is None and not film:
        return name  # "2019 - 05" is a day's, or an episode of 2019's
    rest = name[found.end() :]
    parts = read_scene(rest)
    if parts is not None and (parts.year or parts.says_episode):
        return name
    return f"{found['tags']} {rest} ({found['tagged'] or found['listed']})".strip()


def with_special(name: str) -> str:
    """A name with its words for a special as "Special", and the year they come with after them,
    where both are read: "2015 Christmas Special" is "Christmas Special (2015)", and "The Night
    Train (2016) (TV Special)" is "The Night Train Special (2016)"."""

    def out_of_brackets(found: re.Match[str]) -> str:
        gap, year = found["gap"] or " ", found["before"] or found["year"]
        return f"{gap}Special{gap}({year})" if year else f"{gap}Special"

    plain = _IN_BRACKETS.sub(out_of_brackets, _TV_SPECIAL.sub("Special", name))
    return _SPECIALS_YEAR.sub(r"\g<name>\g<gap>(\g<year>)", plain)


_TV_SPECIAL = re.compile(r"(?<![^\W_])tv[\s._-]+special(?![^\W_])", re.IGNORECASE)
_IN_BRACKETS = re.compile(
    r"(?<=[^\W\d_]|[!?])(?P<gap>[\s._]*)(?:[(\[](?P<before>(?:19|20)\d{2})[)\]][\s._]*)?"
    r"[(\[](?:(?P<year>(?:19|20)\d{2})[\s._]+)?special[)\]]",
    re.IGNORECASE,
)
_SPECIALS_YEAR = re.compile(
    r"(?<![^\s._])(?P<year>(?:19|20)\d{2})(?:(?P<gap>[\s._]+)(?:[-–][\s._]+)?)"
    r"(?P<name>(?:[^\W\d_][\w'\N{RIGHT SINGLE QUOTATION MARK}]*[\s._]+){1,4}special)(?![^\s._])",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Past:
    """A name that goes on after the year its title ends with, in brackets."""

    whole: str  # all of it but the year: "Quiet Hours - The Night Train"
    title: str  # what comes before the year: "Quiet Hours"
    year: int
    own: str  # what it goes on with, without a release's words: "The Night Train"


def past_its_year(name: str) -> Past | None:
    """What "Quiet Hours (2015) - The Night Train" says beside its year. None for a name that ends
    with it, or where only a release's words follow."""
    found = _PAST_ITS_YEAR.match(name)
    if found is None:
        return None
    rest = spaced(found["rest"])
    words = RELEASE_START.search(rest)
    own = without_release_words(as_words(rest[: words.start()] if words else rest) or "")
    if not re.search(r"[^\W\d_]", own):
        return None
    between, before = " - " if found["dash"] else " ", spaced(found["name"])
    title = as_words(without_group(before)) or before
    return Past(f"{before}{between}{rest}", title, int(found["year"]), own)


_PAST_ITS_YEAR = re.compile(
    r"(?P<name>.*?[^\W_].*?)[\s._]*[(\[](?P<year>(?:19|20)\d{2})[)\]][\s._]*"
    r"(?P<dash>[-–:][\s._]+)?(?P<rest>[^\s._–:-].*)"
)


def seasons_in_digits(name: str) -> str:
    """A name with its seasons as "Season 2", however they're written: in words ("Season Two",
    "Second Season") or as other languages have it ("Staffel 2", "2. Staffel", "Saison 2")."""
    return _SEASON_SAID.sub(_in_digits, name)


def _in_digits(found: re.Match[str]) -> str:
    said = (found["ordinal"] or found["number"] or "").casefold()
    if not said:
        return f"Season {int(found['place'] or found['count'])}"
    listed = _ORDINALS if found["ordinal"] else _NUMBERS
    return f"{found['its'] or found['word']} {listed.index(said) + 1}"


def with_code(stem: str) -> str:
    """A name with a season and an episode written out as the episode code they stand for:
    "Series 2 - Episode 1" and "Season Two Episode One" are "S02E01". An episode's own title keeps
    its words ("S01E05 - The First Season"), and "Episode 1 & 2" is "Episode 1-2"."""

    def season(found: re.Match[str]) -> str:
        return _in_digits(found) if _THEN_AN_EPISODE.match(stem, found.end()) else found[0]

    def code(found: re.Match[str]) -> str:
        said = found["said"]
        episode = _NUMBERS.index(said.casefold()) + 1 if said else int(found["episode"])
        return f"S{int(found['season']):02d}E{episode:02d}"

    def together(found: re.Match[str]) -> str:
        first, last = int(found["first"]), int(found["last"])
        return f"{found['word']} {first}-{last}" if first < last else found[0]

    return _TOGETHER.sub(together, _SPELLED_CODE.sub(code, _SEASON_SAID.sub(season, stem)))


def as_words(text: str) -> str | None:
    """A piece of a name as words: its leading tags and its release's tags gone ("Starfall
    [1080p] (2008)"), its dots and underscores spaces (unless it has spaces of its own), its
    separators at either end taken off. A name all in lenticular brackets is the name:
    【港の灯】."""
    text = _without_release_tags(_LEADING_TAGS.sub("", text)).rstrip(" ([").strip(" ._")
    text = spaced(text)
    if named := LENTICULAR.fullmatch(text):
        text = named["title"]
    return bare(text) or None


def spaced(text: str) -> str:
    """A name without spaces with its dots and underscores as them: "Glass.Orchard_-_05" is
    "Glass Orchard - 05"."""
    return text if " " in text else re.sub(r"(?<=[^\s._])[._]+(?=[^\s._])", " ", text)


def without_group(stem: str) -> str:
    """A name without the group's tags it starts with: "[Group] Glass Orchard - 05" is "Glass
    Orchard - 05"."""
    return _LEADING_TAGS.sub("", stem)


def without_copy_marker(stem: str) -> tuple[str, str | None]:
    """A name without a copy's mark at its end, and the mark: "(copy)", or the number in "(2)"."""
    found = _COPY_MARKER.search(stem)
    if found is None:
        return stem, None
    return stem[: found.start()], found["number"] or found[0].strip()


def without_release_words(text: str) -> str:
    """A name without a release's words at its end: "High Water Complete DVDRip" is "High Water",
    and "Dual Audio" nothing."""
    words = text.split()
    while words:
        last = words[-1].strip(" -_.,()[]")
        if last and not _RELEASE_WORD.fullmatch(last):
            break
        words.pop()
    return " ".join(words).rstrip(" -_.,([")


def bare(name: str) -> str:
    """A name without the spaces and separators a tag taken off left at its ends ("Show - "), its
    own marks kept: "Signal -Lost Before Dawn-". Underscores in a name without spaces are its
    spaces ("_Glass_Orchard_")."""
    if " " not in name:
        name = name.replace("_", " ")
    return re.sub(r"^[\s._-]*\s|\s[\s._-]*$", "", " ".join(name.split()))


def half_width(text: str) -> str:
    """Full-width letters, digits and marks as plain ones: a full-width colon is a colon,
    full-width digits are digits. Nothing else changes: "Apartment 3½" stays as it's written."""
    return text.translate(_FULL_WIDTH)


def without_ids(name: str) -> str:
    """A name without media server apps' tags of its title's ids and edition, or its edition
    written out: "Starfall (2008) {tmdb-4567}" and "Starfall (2008) Special Edition" are
    "Starfall (2008)"."""
    return _EDITION.sub("", _ID_TAG.sub("", name)).strip()


def tmdb_id(name: str) -> int | None:
    """TMDB's id a name tags for its show or film: "{tmdb-4567}", "[tmdbid-4567]"."""
    found = _TMDB_ID.search(name)
    return int(found["id"]) if found else None


def a_year(year: int | None) -> int | None:
    """A year a film or a show can have: none past next year's (a film announced for it)."""
    return year if year is not None and year <= _this_year() + 1 else None


def _this_year() -> int:
    return date.today().year


def _opened(text: str, at: int) -> int:
    """Where the brackets around `at` open, when they do: a release's words in a tag go with it
    ("Show - Season 02 [BD 1080p]")."""
    depth = 0
    for index in range(at - 1, -1, -1):
        if text[index] in ")]":
            depth += 1
        elif text[index] in "([":
            if depth == 0:
                return index
            depth -= 1
    return at


def _without_release_tags(text: str) -> str:
    """A name without its brackets that hold a release's words ("[1080p]", "(Director's Cut)")
    or a checksum; a name's own stay: "Glass Orchard [Winter Harvest]"."""

    def tag(found: re.Match[str]) -> str:
        inside = found["inside"]
        release = RELEASE_START.search(inside) or _RELEASE_TAG_WORD.match(inside)
        return "" if release else found[0]

    return _BRACKETS.sub(tag, text)
