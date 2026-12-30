"""What a video's folders say of it: its show, the season with the season's own name, and whether
a folder holds a show's films, its specials or a title's extras.

People keep a show in many ways: "Glass Orchard (2012)\\Season 01 - First Harvest", "Glass Orchard
Season 01", "Glass Orchard\\02 - Winter Harvest", "Glass Orchard\\Movies". What a folder doesn't
clearly say is left out: a wrong season puts a video in another's place, one not known waits for
the owner.
"""

import re
from dataclasses import dataclass, replace
from pathlib import PurePath
from typing import Literal

from maku.core.scene import (
    a_year,
    bare,
    half_width,
    read_scene,
    seasons_in_digits,
    spaced,
    tmdb_id,
    without_ids,
    without_release_words,
    year_last,
)
from maku.core.words import normalize

type Held = Literal["films", "specials"]


@dataclass(frozen=True)
class Folders:
    """What a video's folders say of it."""

    title: str | None = None  # the show's or the film's
    year: int | None = None
    season: int | None = None  # from a "Season 03" or "Specials" folder
    season_name: str | None = None  # the season's own ("Season 01 - First Harvest"), or a part's
    part: int | None = None  # "Season 3 Part 2": a part numbered from 1 again
    holds: Held | None = None  # what a folder of a show's films or specials holds
    films_of: str | None = None  # the show whose films a folder of films may hold
    inside: str | None = None  # the show whose folder this one, of a title of its own, is in
    in_films: bool = False  # its folder is in one of films, a library's or a show's
    disc: int | None = None  # "Disc 2": one disc of what the folder above it holds
    tmdb_id: int | None = None  # tagged in the folder that names the show or film


# Not a show's name: "Season 2", "Season 1 Extras", "S02", "Specials".
_A_SEASONS = re.compile(
    r"^(?:seasons?[\s._-]*\d.*|s(?:eries)?\s*\d{1,3}|specials?)$", re.IGNORECASE
)
# A season's folder: "Season 02", "S02", "Series 2", "2nd Season"; its show before that ("Market
# Street S2"), or its own name after it ("Season 01 - First Harvest").
_SEASON = re.compile(
    r"^(?:(?P<show>.+?)[\s._-]+)??"
    r"(?:(?P<word>season|series|s)[\s._-]*(?P<number>\d{1,3})"
    r"|(?P<nth>\d{1,2})(?:st|nd|rd|th)[\s._-]+season)"
    r"(?P<rest>(?:[\s._:(\[–-].*)?)$",
    re.IGNORECASE,
)
# A season numbered by its year, as a daily show's are: "Season 2019".
_YEARS_SEASON = re.compile(
    r"^(?:(?P<show>.+?)[\s._-]+season|season|series|s)[\s._-]*(?P<year>(?:19|20)\d{2})"
    r"(?:\s*[\[(].*)?$",
    re.IGNORECASE,
)
_SEASON_AFTER = re.compile(r"season|series|(?<![a-z])s[\s._-]*\d", re.IGNORECASE)
_SPECIALS_FOLDER = re.compile(r"^specials?$", re.IGNORECASE)
_PART = re.compile(r"^(?:part|pt)[\s._-]*(?P<part>\d)\b(?P<rest>.*)$", re.IGNORECASE)
# What follows a season's number in a folder that isn't one season's: more seasons ("Season 1 and
# 2"), or something that isn't its episodes.
_NOT_ONE_SEASON = re.compile(
    r"^(?:\d|[+&,~]|(?:to|through|thru|and|with|plus|incl|including)\b)"
    r"|\bseasons?\s*\d|\bs\d{1,2}\b",
    re.IGNORECASE,
)
# A disc of a season: "Season 2 Disc 1", "Season 2 (DVD 3)", "S2 D1", "Season 2 Volume 1".
_A_DISC = re.compile(
    r"(?<![a-z])(?:(?:cd|dis[ck]|dvd|vol(?:ume)?\.?|box(?:[\s._-]*set)?)[\s._-]*|b?d)\d{1,2}(?!\d|p)",
    re.IGNORECASE,
)
_NOT_EPISODES = re.compile(
    r"(?:extras?|bonus(?:es)?|featurettes?|trailers?|menus?|samples?|creditless|commentar(?:y|ies)"
    r"|openings?|endings?|specials?|movies?|films?|subs|subtitles)",
    re.IGNORECASE,
)
# Several seasons in one folder, from the first on: "Season 1-5", "S01-S04", "Season 1 and 2".
_SEASONS_FROM_1 = re.compile(
    r"^(?:seasons?|s)[\s._-]*0*1\s*(?:[-–~&+,]|to\b|through\b|thru\b|and\b)\s*(?:seasons?|s)?"
    r"[\s._-]*\d{1,2}$",
    re.IGNORECASE,
)
_SEASON_RANGE = re.compile(  # a folder of a show's seasons: "Glass Orchard S01-S02"
    r"[\s._-]+(?:s|seasons?[\s._-]*)\d{1,2}\s*(?:-|–|to|through|thru)\s*(?:s|seasons?[\s._-]*)?"
    r"\d{1,2}$",
    re.IGNORECASE,
)
# A folder of a show's films or specials: "Glass Orchard Movies", "3. TV Specials".
_KIND_FOLDER = re.compile(
    r"^(?:(?P<title>.+?)[\s._-]+)?(?:(?P<films>movies|films|(?:movie|film)s?\s+"
    r"(?:collection|pack|box\s*set)|(?:duo|tri|quadri|tetra)logy)|specials)(?:\s+\d{1,2}\s*-\s*\d{1,2})?$",
    re.IGNORECASE,
)
# What a folder holds beside its show or its season: "Glass Orchard + Specials", "Season 1 &
# Movies".
_AND_MORE = re.compile(
    r"\s*(?:[+&,]|\b(?:and|with|plus|incl|including)\b\.?)\s*"
    r"(?:the\s+)?(?:movies?|films?|specials?|extras?)$",
    re.IGNORECASE,
)
# A release's tags around a folder's name: "[Group] Show (Other Name) (S01-S07) [BD] [1080p]".
# A tag at the end goes when it holds a release's words or a number, never a name's own brackets
# ("Glass Orchard [Winter Harvest]").
_LEADING_TAGS = re.compile(r"^(?:\s*\[[^\]]*\])+\s*")
_TRAILING_TAG = re.compile(r"\s*[\[(](?P<inside>[^\[\]()]*)[\])]\s*$")
_RELEASE_TAG = re.compile(
    r"\d|\b(?:bd|blu-?ray|web|dvd|dual|multi|audio|aac|flac|eng|english|subs?|subbed|dub|dubbed"
    r"|raw|batch|complete|uncensored|uncut|remux|hevc|avc|tv)\b",
    re.IGNORECASE,
)
# A season in a folder's brackets: "Glass Orchard (Season 2)", "[S2]", "(2nd Season)".
_SEASON_TAG = re.compile(
    r"^(?:(?:season|series|s)[\s._-]*0*(?P<season>\d{1,2})|(?P<nth>\d{1,2})(?:st|nd|rd|th)\s+season)$",
    re.IGNORECASE,
)
# "Quiet Hours - The Complete Series", "Quiet Hours Complete", "Starfall Collection", "Quiet Hours
# TV Series", "Quiet Hours All Episodes".
_COMPLETE = re.compile(
    r"[\s._-]+(?:the[\s._-]+)?(?:"
    r"complete(?:[\s._-]+(?:tv[\s._-]+)?(?:series|collection|box[\s._-]*set|set|pack))?"
    r"|(?:full|entire|whole)[\s._-]+(?:tv[\s._-]+)?(?:series|collection|show)"
    r"|tv[\s._-]+(?:series|show)|all[\s._-]+(?:seasons|episodes))$"
    r"|(?<!movie)(?<!movies)(?<!film)(?<!films)[\s._-]+(?:collection|box[\s._-]*set)$",
    re.IGNORECASE,
)
_YEAR = re.compile(r"(?:19|20)\d{2}")
# The years a show ran, from the first: "The Harbour Line (2019-2026)", "Market Street (1997-)".
_YEARS = re.compile(
    r"[(\[]\s*(?P<first>(?:19|20)\d{2})\s*[-–]\s*(?:(?:19|20)?\d{2}|present|ongoing|now)?\s*[)\]]",
    re.IGNORECASE,
)
_ARTICLES = frozenset({"the", "a", "an"})
# A list's number before a folder's name: "2a. Movies", "02 - Winter Harvest".
_LIST_NUMBER = re.compile(r"^(?P<number>\d{1,2})[a-z]?(?P<mark>\.\s+|\s*[-–)]\s+)", re.IGNORECASE)

# A folder in a show's that says how its files are kept, and nothing of what they are: "Old
# rips", "Watched", "All Episodes", "001-050".
_KEPT = re.compile(
    r"(?:(?:old|new|my|watched|unwatched|seen|to watch|original|converted|re-?encoded|sorted"
    r"|unsorted|rips?|encodes?|cop(?:y|ies)|backups?|files|videos?|episodes?|the|all|full|entire"
    r"|whole|complete|tv|series|show|seasons|hd|sd|(?:480|576|720|1080|2160)p?)\b\s*)+"
    r"|\d+\s*[-–]\s*\d+"
)
# A folder in a show's called by a number and no more: its second season, or a disc of it.
_A_NUMBER = re.compile(r"\d{1,2}")

# Folders in a show's that hold something else than its episodes.
_SOMETHING_ELSE = frozenset(
    {
        "extras",
        "extra",
        "bonus",
        "featurettes",
        "misc",
        "other",
        "others",
        "shorts",
        "scenes",
    }
)
# Folders that say where files are kept, not which show they are.
_GENERAL_FOLDERS = _SOMETHING_ELSE | {
    "tv",
    "tv shows",
    "tv-shows",
    "tv series",
    "shows",
    "series",
    "movies",
    "films",
    "movies and tv",
    "films and series",
    "series and films",
    "documentaries",
    "downloads",
    "download",
    "completed",
    "complete",
    "torrents",
    "incoming",
    "unsorted",
    "videos",
    "video",
    "my videos",
    "media",
    "library",
    "4k",
    "uhd",
    "hd",
    "1080p",
    "720p",
    "bluray",
    "blu-ray",
    "dvd",
    "dvds",
    "rips",
    "burnt",
    "burned",
    "discs",
    "backups",
    "new folder",
    "temp",
    "tmp",
}
# Folders of series, which a library's folder of films may hold: "Movies\\TV Shows\\Glass Orchard".
_SERIES_FOLDERS = frozenset({"tv", "tv shows", "tv-shows", "tv series", "shows", "series"})
# The folders media server apps keep extras in, wherever they are: beside a film, in a season's
# folder, or on their own.
_EXTRAS_FOLDERS = frozenset(
    {
        "extras",
        "featurettes",
        "behind the scenes",
        "deleted scenes",
        "interviews",
        "trailers",
        "sample",
        "samples",
    }
)
# Their folders a library may keep for itself by the same names ("Shorts" of short films): extras
# only inside a title's folder.
_EXTRAS_IN_A_TITLES = frozenset({"other", "scenes", "shorts"})
# The folders a disc keeps its videos in: the disc's own folder, above them, names it.
_DISC_FOLDERS = frozenset({"video_ts", "bdmv", "stream"})
# One disc of a film, a season or a show, at the end of its folder's name: "Disc 2", "Starfall
# (2008) CD1". "DVD5" and "DVD9" say what kind of disc it was.
_DISC = re.compile(
    r"[\s._(\[-]*\b(?P<kind>cd|dis[ck]|dvd(?![59][)\]]?$))[\s._-]?(?P<number>\d{1,2})[)\]]?$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class _Season:
    """A season's folder, by its name."""

    number: int | None  # None for a disc of one: its files may count from 1 again
    name: str | None = None  # the season's own
    part: int | None = None
    show: str | None = None  # the show, when it names it
    year: int | None = None


@dataclass(frozen=True)
class _Kind:
    """A folder of a show's films or specials, by its name."""

    holds: Held | None  # None for both
    show: str | None = None
    year: int | None = None
    library: bool = False  # called "Movies" and no more: a library's own, or the show's above


def read_folders(path: PurePath) -> Folders:
    """What the folders of the video at `path` say of it.

    A season's folder takes its show from the folder above, unless it names one ("Glass Orchard
    Season 02"), which then counts over a release's folder above. A folder of films or specials
    ("Glass Orchard Movies", "Specials") is passed over for the one above, as a season's is, its
    own first words the show only when that one names none: they needn't be a show's ("Starfall
    Movies"). A release counts its films and specials its own way, so it's no season 0. The
    folder that names the show or film may tag TMDB's id for it ("{tmdb-12345}")."""
    folder = path.parent
    name = seasons_in_digits(half_width(folder.name))  # empty at the top of a drive
    if disc := _DISC.search(name):
        return _on_a_disc(path, name, disc)
    above, above_year = _show(folder.parent)
    its_id, above_id = tmdb_id(folder.name), tmdb_id(folder.parent.name) if above else None
    if season := _season(name, under_a_show=above is not None):
        if season.show is not None:
            title, year, number = season.show, season.year or above_year, its_id or above_id
        else:
            title, year, number = above, above_year, above_id
        # "Glass Orchard\\First Harvest (Season 1)": the show, or the season's own name in its
        # show's.
        inside = above if above and normalize(above) != normalize(title or "") else None
        return Folders(
            title, year, season.number, season.name, season.part, inside=inside, tmdb_id=number
        )
    if above is not None and (part := _by_number(folder)):
        return Folders(above, above_year, season_name=part, tmdb_id=above_id)
    if kind := _kind_folder(name):
        if kind.library:
            return Folders(holds=kind.holds, films_of=above)
        title, year, number = above, above_year, above_id
        if above is None:
            title, year, number = kind.show, kind.year, its_id
        if title is not None and not _a_name(title):
            title, year, number = None, None, None  # "TV Specials", "The Specials"
        if kind.holds == "films":  # the year and the id are the show's, not its films'
            return Folders(title, holds=kind.holds, films_of=title)
        return Folders(title, year, holds=kind.holds, tmdb_id=number)
    if _SEASONS_FROM_1.match(bare(name)):
        return Folders(above, above_year, tmdb_id=above_id)  # numbered on from its first season
    inside, in_films = _whose(folder.parent) or above, _in_films(folder)
    if listed := _listed(name, None if in_films else above, above_year, inside):
        number = above_id if listed.season_name else its_id
        return replace(listed, in_films=in_films, tmdb_id=number)
    if above is not None and only_kept(name):
        return Folders(above, above_year, in_films=in_films, tmdb_id=above_id)
    title, year = _show(folder)
    if title is None and in_films:
        return Folders(holds="films")  # "Movies\\1080p"
    number = its_id if title else None
    return Folders(title, year, inside=inside, in_films=in_films, tmdb_id=number)


def disc_folders(path: PurePath) -> Folders:
    """The title, year and TMDB id a disc's own files go by: its folder's, above VIDEO_TS or
    BDMV\\STREAM ("NORTHERN_LIGHTS_DISC1" is Northern Lights, "Starfall (2008)" Starfall of
    2008). Nothing when that folder is a library's ("Burnt", "DVDs")."""
    folder = path.parent
    while folder.name.casefold() in _DISC_FOLDERS and folder != folder.parent:
        folder = folder.parent
    title, year, _ = folder_name(half_width(folder.name))
    title = _DISC.sub("", title).strip(" ._-") if title else None
    if not title or title.casefold() in _GENERAL_FOLDERS:
        return Folders()
    return Folders(title, year, tmdb_id=tmdb_id(folder.name))


def holds_extras(folder: PurePath) -> bool:
    """Whether a folder is one of extras, as media server apps file them: "Trailers", "Behind The
    Scenes", beside a film or in a season's folder. "Other", "Scenes" and "Shorts" hold extras
    only right inside a title's own folder: a library may keep folders of its own by those names
    ("Animation\\Shorts")."""
    name = half_width(folder.name).casefold()
    if name in _EXTRAS_FOLDERS:
        return True
    return name in _EXTRAS_IN_A_TITLES and _a_titles(half_width(folder.parent.name))


def _a_titles(name: str) -> bool:
    """Whether a folder is a title's own: a season's ("Season 01", "Glass Orchard Season 2"), or
    a show's or a film's with its year ("Starfall (2008)"). A library's ("Animation") isn't."""
    if _season(name, under_a_show=False) is not None:
        return True
    title, year, _ = folder_name(name)
    return year is not None and title is not None and _a_name(title)


def _on_a_disc(path: PurePath, name: str, disc: re.Match[str]) -> Folders:
    """What a folder of one disc says of its videos ("Season 1\\Disc 2", "Starfall (2008) CD2"),
    from what it's a disc of. A film's is a piece of it. Each disc's files may count from 1 again,
    so a season's gives no number, and it's named apart from the others."""
    before = name[: disc.start()]  # "Starfall (2008)", or nothing: what the folder above it is
    whole = read_folders(path.parent.parent / before / path.name)
    apart = not before and (whole.season is not None or whole.season_name)
    called = f"{path.parent.parent.name} {name}" if apart else name
    number = int(disc["number"])
    if whole.in_films or whole.holds == "films" or disc["kind"].casefold() == "cd":
        return replace(whole, disc=number)
    if whole.season == 0 or whole.holds == "specials":
        return replace(whole, season=None, holds="specials", disc=number)
    return replace(whole, season=None, season_name=called, part=None, disc=number)


def _in_films(folder: PurePath) -> bool:
    """Whether a folder is in one of films, a library's or a show's, however deep:
    "Movies\\Paper Kites (2003)", "Movies\\Starfall\\Starfall 3"."""
    for each in (folder, *folder.parents):
        name = half_width(each.name)
        if (kind := _kind_folder(name)) is not None and kind.holds == "films":
            return True
        if (folder_name(name)[0] or "").casefold() in _SERIES_FOLDERS:
            return False
    return False


def _by_number(folder: PurePath) -> str | None:
    """The number a folder in a show's is called by, and no more ("Glass Orchard\\2"). Among films
    it's a film's own."""
    name = folder_name(half_width(folder.name))[0]
    return name if name and _A_NUMBER.fullmatch(name) and not _in_films(folder) else None


def only_kept(name: str) -> bool:
    """Whether a folder in a show's says only how its files are kept: "DVD", "Old rips", "Dual
    Audio". One of extras or the like holds something else."""
    words = (folder_name(name)[0] or "").casefold()
    if words in _GENERAL_FOLDERS:
        return words not in _SOMETHING_ELSE
    return not without_release_words(words) or _KEPT.fullmatch(words) is not None


def season_of_folder(folder: str) -> int | None:
    """The season a folder's name alone gives: "Season 02", "S02" or "Season_02" is 2, "Season 01
    - First Harvest" is 1, "Specials" is 0, and "Season 2019" is 2019, a season numbered by its
    year as a daily show's are. None for any other folder, a season's that names its show too
    ("Glass Orchard Season 2") among them."""
    season = _season(half_width(folder), under_a_show=False)
    return season.number if season is not None and season.show is None else None


def among_specials(path: PurePath) -> bool:
    """Whether a video is kept as a special that's a title of its own: in its title's folder
    inside a folder of specials ("Specials\\Quiet Hours - Fog Bound (2017)\\…"), which is where
    Maku files one."""
    return _SPECIALS_FOLDER.match(path.parent.parent.name) is not None


def is_season_folder(folder: PurePath) -> bool:
    """Whether a folder is a season's (or the specials') inside its show's: "Season 02",
    "Specials", and "S01 First Harvest", which could be a title of its own anywhere else. "2"
    could be one anywhere, so it isn't."""
    above, _ = _show(folder.parent)
    season = _season(half_width(folder.name), under_a_show=above is not None)
    return season is not None and season.show is None


def list_number(folder: str) -> int | None:
    """The number a folder has in a list of its show's: "02 - Winter Harvest" is the second."""
    found = _LIST_NUMBER.match(half_width(folder))
    return int(found["number"]) if found else None


def folder_name(name: str) -> tuple[str | None, int | None, int | None]:
    """A folder's name without a release's tags around it ("[Group] La Ligne du Port (The
    Harbour Line) (S01-S03+Movies+Specials) [BD]" is "La Ligne du Port (The Harbour Line)"), and
    the year and the season its tags give: "The Harbour Line (2019)" is The Harbour Line of 2019,
    "Glass Orchard (Season 2)" its season 2, and so is a release's
    "Glass.Orchard.S02E01-E12.1080p". A name all in brackets is the name ("[Quiet Hours]")."""
    cleaned, year, season = year_last(without_ids(name)), None, None
    scene = read_scene(cleaned)
    if scene is not None and (scene.title or scene.coded):
        cleaned, year, season = scene.title or "", scene.year, scene.season
    while True:
        if (tag := _TRAILING_TAG.search(cleaned)) and _RELEASE_TAG.search(tag["inside"]):
            inside = tag["inside"].strip()
            if year is None and _YEAR.fullmatch(inside):
                year = a_year(int(inside))
            if season is None and (found := _SEASON_TAG.match(inside)):
                season = int(found["season"] or found["nth"])
            cleaned = cleaned[: tag.start()]
        elif (more := _COMPLETE.search(cleaned) or _SEASON_RANGE.search(cleaned)) and more.start():
            cleaned = cleaned[: more.start()]
        else:
            break
    cleaned = bare(_LEADING_TAGS.sub("", cleaned)) or bare(re.sub(r"[\[\]()]", " ", cleaned))
    return spaced(cleaned) or None, year, season  # "Glass.Orchard.S02"


def _show(folder: PurePath) -> tuple[str | None, int | None]:
    """The show or film a folder names, and its year: the first of the years a show ran ("The
    Harbour Line (2019-2026)"). Nothing for a folder that says where files are kept
    ("Downloads"), and for a season's or a show's films'."""
    name = seasons_in_digits(half_width(folder.name))
    title, year, _ = folder_name(name)
    if title is None or title.casefold() in _GENERAL_FOLDERS or _A_SEASONS.match(title):
        return None, None
    if _years_season(name) or ((kind := _kind_folder(name)) and kind.holds != "specials"):
        return None, None
    while (more := _AND_MORE.search(title)) and more.start():
        # "Glass Orchard + Specials" is Glass Orchard, and more; "Market Street S01-S05 + Movies"
        # Market Street.
        left, own_year, _ = folder_name(title[: more.start()])
        title, year = left or title[: more.start()], year or own_year
    if year is None and (ran := _YEARS.search(name)):
        year = a_year(int(ran["first"]))
    return title, year


def _season(name: str, *, under_a_show: bool) -> _Season | None:
    """A season's folder by its name, or None for any other. The season's own name may follow
    its number: "Season 01 - First Harvest", and "S01 First Harvest" where a show's folder is
    above it or its show's name before it, as "S4 Harbour" is a title. A folder that holds more
    than one season's episodes is none ("Season 1 and 2", "Season 1 Extras"); its films or
    specials beside them don't count ("Season 1 + Specials"). A disc's gives no number, only its
    own name, as each disc's files may count from 1 again ("Season 2 Disc 1")."""
    if by_year := _years_season(name):
        return by_year  # before its number can be read as a year
    if (disc := _A_DISC.search(name)) and disc.start():
        whole = _season(name[: disc.start()].rstrip(" ._-(["), under_a_show=under_a_show)
        return whole and replace(whole, number=None, name=name, part=None)
    title, year, tagged = folder_name(seasons_in_digits(name))
    if tagged is not None:
        # "Glass Orchard (Season 2)", "(Season 2)"
        return _Season(tagged, show=title, year=_shows_year(name, tagged, year))
    if title is None:
        return None
    if _SPECIALS_FOLDER.match(title):
        return _Season(0)
    if (more := _AND_MORE.search(title)) and more.start():
        title = title[: more.start()]
    if not (found := _SEASON.match(title)):
        return None
    rest = _after_season(found["rest"])
    number = found["number"] or found["nth"]
    if rest is None:
        return _Season(0) if int(number) == 0 else None  # "Season 00 - Specials"
    show, show_year, _ = folder_name(found["show"]) if found["show"] else (None, None, None)
    if show and not _a_name(show):
        show = None  # "The Second Season", "TV Season 2"
    own, part = rest
    word = (found["word"] or "season").casefold()
    if own and word != "season":
        # "S4 Harbour", "Series 7 The Understudies": titles, but for where they are.
        marked = number.startswith("0") or re.match(r"\s*[-–:]", found["rest"])
        if not (show or under_a_show) or (word == "series" and not marked):
            return None
    year = show_year or (_shows_year(name, int(number), year) if show else None)
    return _Season(int(number), own, part, show, year)


def _shows_year(name: str, season: int, year: int | None) -> int | None:
    """The year a season's folder gives its show. One after a later season is the season's own:
    "Market Street Season 02 (1999)" and "Market.Street.S02.1999.DVDRip", but not "Market Street
    (1997) Season 02"."""
    if year is None or season <= 1 or _SEASON_AFTER.search(name[name.rfind(str(year)) + 4 :]):
        return year
    return None


def _years_season(name: str) -> _Season | None:
    """A season's folder that's numbered by its year: "Season 2019", "Show Season 2019 [1080p]"."""
    found = _YEARS_SEASON.match(_LEADING_TAGS.sub("", without_ids(name)))
    year = a_year(int(found["year"])) if found else None
    if found is None or year is None:
        return None
    return _Season(year, show=folder_name(found["show"])[0] if found["show"] else None)


def _after_season(rest: str) -> tuple[str | None, int | None] | None:
    """The season's own name and its part, from what follows the season's number in its folder's
    name: " - First Harvest" is a name, " Part 2" a part, " Complete" a release's word. None when
    the folder isn't one season's episodes."""
    if _NOT_ONE_SEASON.match(re.sub(r"^[\s._]*[-–~]\s*(?=\d)", "", rest.strip(" ._"))):
        return None  # "Season 1-3", "Season 1 to 5"
    own = rest.strip(" ._-–:")
    if own.startswith(("(", "[")) and own.endswith((")", "]")):
        own = own[1:-1].strip()
    own, part = without_release_words(own), None
    if found := _PART.match(own):
        own, part = found["rest"].strip(" ._-–:"), int(found["part"])
    if not own:
        return None, part
    if _NOT_ONE_SEASON.search(own) or _NOT_EPISODES.fullmatch(own):
        return None
    return own, part


def _kind_folder(name: str) -> _Kind | None:
    """A folder of a show's films or specials: what it holds, and the show its name gives, if it
    gives one. "Glass Orchard Movies" holds films, "Glass Orchard Specials" specials, and so does
    a release's "2a. Movies". "Glass Orchard + Specials" holds the show as well: it's none of
    these."""
    title, year, _ = folder_name(name)
    if title is None:
        return None
    listed = _LIST_NUMBER.match(title)
    if listed:
        title = title[listed.end() :]  # "3. TV Specials": the release's order
    held: set[Held] = set()
    while found := _KIND_FOLDER.match(title):
        held.add("films" if found["films"] else "specials")
        title = (found["title"] or "").strip(" ._-–")
        if not (more := re.search(r"\s*(?:[+&,]|\b(?:and|with|plus)\b)$", title)):
            break
        title = title[: more.start()]  # "Movies & Specials", "Glass Orchard Movies + Specials"
        if not _KIND_FOLDER.match(title):
            return None  # "Glass Orchard and Specials"
    if not held:
        return None
    title = re.sub(r"(?:^|\s+)the$", "", title, flags=re.IGNORECASE)
    show, show_year, _ = folder_name(title) if title else (None, None, None)
    if show is not None and season_of_folder(show) is not None:
        show = None  # "Season 1 Specials"
    films = held == {"films"}
    return _Kind(
        holds="films" if films else "specials" if held == {"specials"} else None,
        show=show,
        year=show_year or year,
        library=films and show is None and not listed,
    )


def _whose(folder: PurePath) -> str | None:
    """The show whose films or specials a folder holds: "Glass Orchard\\Movies", "Glass Orchard
    Movies"."""
    kind = _kind_folder(half_width(folder.name))
    if kind is None:
        return None
    show = _show(folder.parent)[0] or kind.show
    return show if show is not None and _a_name(show) else None


def _listed(
    name: str, above: str | None, above_year: int | None, inside: str | None
) -> Folders | None:
    """A folder numbered in a list. Under a show's, it's a part of the show with a name of its
    own ("Glass Orchard\\02 - Winter Harvest"), unless its name has the show's in it or a year:
    then it's a title of its own ("Starfall\\02 - Starfall II"), as it is among a show's films
    ("Glass Orchard\\Movies\\1 - The Last Harvest"). Anywhere else only a number that can't be a
    title's own goes: "01 - Glass Orchard" is Glass Orchard, "12 - Orchard Lane" stays."""
    found = _LIST_NUMBER.match(name)
    if found is None:
        return None
    title, year, _ = folder_name(name[found.end() :])
    if title is None or not re.search(r"[^\W\d_]", title):
        return None
    if above is not None and year is None and above.casefold() not in title.casefold():
        return Folders(above, above_year, season_name=title)
    if inside is None and not found["number"].startswith("0") and "." not in found["mark"]:
        return None
    return Folders(title, year, inside=inside)


def _a_name(words: str) -> bool:
    """Whether a folder's words can be a show's name: not a library's ("TV") nor an article."""
    return words.casefold() not in _GENERAL_FOLDERS | _ARTICLES
