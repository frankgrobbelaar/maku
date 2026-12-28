"""Reading video file names: the series or film, the season and episode, and what kind of file
it is.

anitopy, a release-name parser, reads most of a name. Maku adds rules for what it gets wrong,
reads names with an episode code, an air date, a year or a release's words by their parts
(maku/core/scene.py), and takes what only the folders know, such as the "Season 03" folder above a
bare "05.mkv", from them (maku/core/folders.py). An episode code says a file is an episode,
whatever the episode's own title says. Extras are known as media server apps file them: in a
folder of their own ("Trailers") or by their kind after a dash ("Starfall (2008)-trailer").
Japanese and Chinese names mark their episodes and seasons their own way (第01話, 第01集, 第2期),
and full-width letters and digits read as plain ones. Names are hints: matching against TMDB
confirms them.
"""

import importlib
import re
import threading
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from enum import StrEnum
from pathlib import PurePath

import anitopy

from maku.core.folders import (
    Folders,
    disc_folders,
    folder_name,
    holds_extras,
    only_kept,
    read_folders,
    season_of_folder,
)
from maku.core.pieces import last_piece, piece_of
from maku.core.scene import (
    LENTICULAR,
    RELEASE_START,
    Past,
    Scene,
    a_year,
    as_words,
    half_width,
    past_its_year,
    read_scene,
    seasons_in_digits,
    spaced,
    tmdb_id,
    with_code,
    with_special,
    without_copy_marker,
    without_group,
    without_ids,
    without_release_words,
    year_last,
)
from maku.core.words import after_name, both_names, normalize


class Kind(StrEnum):
    EPISODE = "episode"
    SPECIAL = "special"  # a show's special: season 0
    MOVIE = "movie"
    EXTRA = "extra"  # trailers, featurettes and other extras, samples, creditless openings
    DVD = "dvd"  # a disc's own files (VTS_01_1.VOB, BDMV\STREAM\00000.m2ts): never taken surely


@dataclass(frozen=True)
class ParsedName:
    kind: Kind
    title: str | None = None  # from the file name
    aka: tuple[str, ...] = ()  # other ways a film's name reads: "Starfall 2" of "… - Ascent"
    series: str | None = None  # a numbered film's series: "The Harbour Line" in "… - Movie 01 - …"
    folder_title: str | None = None  # from the show's folder
    season: int | None = None  # from the file name
    folder_season: int | None = None  # from a "Season 03" or "Specials" folder
    season_name: str | None = None  # the season's own name, from its folder: "Outer Isles"
    folder_year: int | None = None  # the year that folder gives
    inside: str | None = None  # the show whose folder the show's or the film's own folder is in
    part: int | None = None  # "Season 3 Part 2": a part numbered from 1 again
    goes_on: bool = False  # its number goes on from its season's first into the seasons after it
    by_part: bool = False  # its number is only its part's: "Season 1\\Part 2"
    episode: int | None = None  # within its season, or absolute when there is none
    episode_end: int | None = None  # the last episode, when a file holds several
    episode_title: str | None = None
    ripped: int | None = None  # its place on a disc, as a ripper names a film's: "Starfall_t00"
    piece: int | None = None  # of an episode in several files: "CD2", "Part 2", "S00E05b"
    aired: date | None = None  # a daily show's episode, by its day: "The.Harbour.Line.2019.01.15"
    year: int | None = None
    dated: int | None = None  # a year after an episode's number: its own, or its show's
    tmdb_id: int | None = None  # TMDB's id for the show or film, tagged "{tmdb-12345}" in a name
    group: str | None = None
    height: int | None = None
    version: int | None = None
    is_copy: bool = False  # "(copy)", " - Copy", or Maku's own " (2)"

    @property
    def best_title(self) -> str | None:
        return self.title or self.folder_title


type _Found = dict[str, str | list[str]]


@dataclass(frozen=True)
class _Name:
    """A file's name as it's read: anitopy's reading, its parts, and what its folders say."""

    stem: str
    found: _Found
    scene: Scene | None
    folders: Folders
    year: int | None  # the file's own
    minutes: float | None
    known: ParsedName  # what needs no more reading

    @property
    def written(self) -> str | None:
        """The name as it's written, without a release's tags and words or a year at its end."""
        if self.scene is not None:
            return self.scene.title
        dated = _BRACKET_YEAR.search(self.stem)  # "(2004 BluRay - 1080p)", "(2008)-trailer"
        return as_words(self.stem[: dated.start()] if dated and dated.start() else self.stem)

    @property
    def too_short(self) -> bool:
        """Whether the file is known to be shorter than the films only a number or a year tells
        from an episode."""
        return self.minutes is not None and self.minutes < _A_FILM


def parse_name(path: PurePath, minutes: float | None = None) -> ParsedName:
    """What a video's name and its folders say it is. How long it is (`minutes`, when known) tells
    a film from an episode where the name may be either's: "Movies\\Starfall\\Starfall 2" among
    a library's films, "Glass Orchard\\05 - The Well (2012)" among a show's episodes."""
    if _DVD_FILE.match(path.name) or _blu_ray_stream(path):
        disc = disc_folders(path)
        return ParsedName(Kind.DVD, folder_title=disc.title, year=disc.year, tmdb_id=disc.tmdb_id)
    if ripped := _RIPPED.search(path.stem):
        whole = parse_name(path.with_stem(path.stem[: ripped.start()]), minutes)
        if whole.kind is Kind.MOVIE:
            return replace(whole, ripped=int(ripped["place"]))
    folders = read_folders(path)
    if folders.in_films and minutes is not None and minutes < _A_FILM:
        folders = replace(folders, in_films=False)  # a series kept among the films
    whole = half_width(path.stem)
    stem, copy = without_copy_marker(without_ids(whole))
    if copy and copy.isdecimal() and _counted_by_windows(stem, folders, minutes):
        stem, copy = f"{stem} - {int(copy):02}", None
    stem = _counted_of_all(stem, folders)
    piece = piece_of(stem)
    which = copy if copy and copy.isdecimal() else None  # "(2)": a copy's number, or a part's
    stem = _OF_ALL.sub(r"\g<part>", stem)
    if _a_seasons_disc(stem, folders):
        piece = None  # "Season 1\\Glass Orchard Disc 1" is no part of a film
    else:
        stem = _without_film_part(stem, folders)
    stem = _FILMS_COUNT.sub(r"Movie \g<number>", with_code(with_special(stem)))
    stem, unnamed = _without_a_number_for_a_title(stem, folders)
    # A film in a folder of its own, named as it is ("Paper Kites 2 (2003)", or "… - pt1" for
    # its first part), the way films are filed: the name is the film's, its number too.
    own_folder = _named_as_its_folder(stem, path, folders)
    among_films = folders.in_films or folders.holds == "films"
    in_a_season = folders.season or folders.season_name
    dated = stem if in_a_season else year_last(stem, film=among_films)
    written, stem = stem, dated
    stem, recap = _japanese_markers(stem)
    first = None if own_folder else _number_first(stem, folders, minutes)
    if first is not None and first.film:
        stem = first.rest
    name = _reading(stem, path.suffix, folders, minutes)
    known = replace(
        name.known,
        tmdb_id=tmdb_id(whole) or folders.tmdb_id,
        is_copy=copy is not None,
        piece=piece,
    )
    name = replace(name, known=known)
    coded = name.scene is not None and name.scene.says_episode
    past = None if coded else past_its_year(stem)
    if past is not None and (its := _past_its_year(past, path, name)):
        return its

    if name.scene is not None and coded:
        read = _coded(name, name.scene)
    elif first is not None and not first.film:
        read = _numbered_first(name, first)
    elif film := _numbered_film(name):
        read = film
    elif own_folder:
        read = _film(replace(name, year=folders.year or name.year), folders.title)
    elif special := _special_in_pieces(name, path) or _named_special(name):
        read = special
    else:
        said = {"movie"} if first is not None else set[str]()
        read = _by_anitopy(name, said | ({"special"} if recap else set()))
    if first is not None and first.maybe_all:
        read = replace(read, aka=(*read.aka, first.maybe_all))
    if dated != written and written[0].isdecimal():  # "2001 - A Harbour Story", all of it a title
        read = replace(read, aka=(*read.aka, without_release_words(written)))
    if unnamed and read.episode is not None:
        read = replace(read, episode_title=unnamed)
    if read.kind is Kind.MOVIE and read.piece is None:
        read = replace(read, piece=folders.disc)
    if which and read.kind is Kind.SPECIAL and read.aka and not read.episode_title:
        read = replace(read, aka=(f"{read.aka[0]} ({which})", *read.aka[1:]))
    if which and read.episode_title and not read.episode_title.endswith(f"({which})"):
        # "The Long Crossing (2)": a copy, or the second part of what several files hold.
        read = replace(read, episode_title=f"{read.episode_title} ({which})")
    kind_alone = not coded and _called_by_its_kind(name)
    if kind_alone or _CREDITLESS.search(stem) or _an_extra(path, name, read):
        return replace(read, kind=Kind.EXTRA)
    if past is not None and read.kind is Kind.MOVIE and not _only_a_piece(past.own):
        read = replace(read, episode_title=past.own)
    if read.kind is Kind.SPECIAL and not coded and _A_YEAR.fullmatch(str(read.episode)):
        read = replace(read, episode=None, dated=read.episode)  # "Christmas Specials\\2016"
    if name.year and read.kind in (Kind.EPISODE, Kind.SPECIAL) and not coded:
        read = _dated(read, name.stem, name.year)
    if read.kind is Kind.EPISODE and (part := _part_folder(read)):
        # The part's folder gives the part's year: "The Harbour Line\\Outer Isles (2020)".
        year = name.year if folders.year else read.year
        read = replace(read, season_name=part, folder_title=read.title, inside=None, year=year)
    return read


# What a disc ripper adds to a disc's name, the title's place on it: "Starfall_t00".
_RIPPED = re.compile(r"(?<=[^\W_])[ _]t(?P<place>\d{2})$")


def _named_as_its_folder(stem: str, path: PurePath, folders: Folders) -> bool:
    """Whether a film is named as the folder it's in, its own, the way films are filed ("Paper
    Kites 2 (2003)\\Paper Kites 2.1080p"): the name is the film's, its number too."""
    if folders.title is None or not (folders.year or folders.in_films):
        return False
    if folders.year and stem == without_ids(half_width(path.parent.name)):
        return True
    stem = without_group(stem)
    scene = read_scene(stem)
    if scene is not None and scene.says_episode:
        return False
    said = (scene.title if scene is not None else as_words(stem)) or ""
    ways = {normalize(said), normalize(f"{said} {scene.year}" if scene and scene.year else said)}
    return normalize(folders.title) in ways


def _films_counted(folders: Folders) -> str | None:
    """The series whose films a release may count in these folders: "Starfall" for "Starfall
    Movies\\03" and "Movies\\Starfall\\03". A folder with a year is one film's own."""
    if folders.films_of:
        return folders.films_of
    return folders.title if folders.in_films and folders.year is None else None


def _past_its_year(past: Past, path: PurePath, name: _Name) -> ParsedName | None:
    """A show's episode or special that says its own title after the show's year: "Quiet Hours
    (2015)\\Specials\\Quiet Hours (2015) - The Night Train". So is a film with a year of its own
    after its series'. None for any other name: what follows a film's year may be which cut of it
    this is ("Starfall (2008) - Final Cut")."""
    its = parse_name(path.with_name(f"{past.whole}{path.suffix}"), name.minutes)
    if its.kind in (Kind.SPECIAL, Kind.MOVIE) and _A_SPECIALS_OWN.fullmatch(past.own):
        its = replace(
            its,
            kind=Kind.SPECIAL,
            title=past.title if its.title else None,
            aka=(),
            episode_title=past.own,
            dated=its.dated or its.year,
        )
    elif its.kind is Kind.MOVIE:
        if its.year is None or its.year == past.year:
            return None
    elif its.episode is not None or its.episode_title is None:
        return None
    known = name.known
    year = its.year if its.kind is Kind.MOVIE else past.year
    return replace(
        its,
        year=year,
        tmdb_id=known.tmdb_id,
        is_copy=known.is_copy,
        piece=known.piece or its.piece,
    )


# A special's own name that ends with the word: "Christmas Special", "Summer Special 2".
_A_SPECIALS_OWN = re.compile(r"[^\W\d_].*\sspecial(?:\s(?:\d{1,2}|[ivx]{1,4}))?", re.IGNORECASE)


def _dated(read: ParsedName, stem: str, year: int) -> ParsedName:
    """An episode or a special whose name gives a year (`year`). Before its number, or a special's
    own title, it's the show's: "The Harbour Line (2019) - 05". After it, it's as often its own,
    so it's only a hint: "The Harbour Line - 05 (2020)", "Quiet Hours - Christmas Special
    (2016)". In its title it's the title's: "Storm of 1999"."""
    before, _, after = stem.rpartition(str(year))
    number = None if read.episode is None else rf"(?<!\d)0*{read.episode}(?!\d)"
    if number and (re.search(number, after) or not re.search(number, before)):
        return read
    if number is None and read.kind is Kind.SPECIAL:
        own = normalize(read.episode_title or "".join(read.aka[:1])) or "special"
        if own not in normalize(spaced(before)):
            return read
    in_title = str(year) in (read.episode_title or "").split()
    return replace(read, year=read.folder_year, dated=None if in_title else year)


def _part_folder(read: ParsedName) -> str | None:
    """The part of its show that an episode's folder is named for, when the file is named for the
    show, and the folder starts with its name or is in the show's: "The Harbour Line Outer Isles\\
    The Harbour Line - 05", "The Harbour Line\\Outer Isles\\The Harbour Line - 05". The numbers
    may count from 1 again in each. None for a folder a release only calls after itself ("The
    Harbour Line\\DVDRip")."""
    title, folder = read.title, read.folder_title
    if not title or not folder:
        return None
    after = _after_show(folder, title)
    if after is None:
        if normalize(read.inside or "") != normalize(title):
            return None
        after = folder
    return None if only_kept(after) else without_release_words(after) or None


def _in_specials(folders: Folders) -> bool:
    """Whether a folder holds specials: a show's season 0, or a release's."""
    return folders.holds == "specials" or folders.season == 0


def _reading(stem: str, suffix: str, folders: Folders, minutes: float | None) -> _Name:
    found = _anitopy(stem + suffix)
    scene = read_scene(stem)
    year = scene.year if scene is not None else None
    if scene is None or not scene.says_episode:  # after a code or a day, it's the episode's
        year = year or a_year(_number(_first(found, "year"))) or _bracket_year(stem)
    known = ParsedName(
        Kind.EPISODE,
        folder_title=folders.title,
        folder_season=folders.season,
        season_name=folders.season_name,
        folder_year=folders.year,
        inside=folders.inside,
        year=year or folders.year,
        group=_first(found, "release_group"),
        height=_height(_first(found, "video_resolution")),
        version=_number(_first(found, "release_version")),
    )
    return _Name(stem, found, scene, folders, year, minutes, known)


def _an_extra(path: PurePath, name: _Name, read: ParsedName) -> bool:
    """Whether a video is an extra, as media server apps file them: in a folder of theirs
    (`holds_extras`) or named with its kind after a dash ("Starfall (2008)-trailer"); or a
    release's sample. An episode's own title may end with such a word, after its code or its day
    ("… - S02E07 - Blood Sample"), or a dash and its number ("Glass Orchard - 05 -
    Behind-the-Scene"); a release's sample comes after the release's words
    ("….S01E05.720p.HDTV-sample")."""
    if holds_extras(path.parent):
        return True
    if not _EXTRA_NAME.search(name.stem):
        return False
    if not read.episode_title:
        return True
    marked = name.scene is not None and name.scene.says_episode
    own = _in_one_case(read.episode_title)
    return not _in_one_case(name.stem).endswith(own if marked else f"- {own}")


def _called_by_its_kind(name: _Name) -> bool:
    """Whether a video in a season's folder, or in a title's own with its year, is called by its
    kind of extra and no more: "Season 03\\Trailer 2". A show or a film may be called so itself."""
    folders, written = name.folders, name.written or ""
    if not (folders.season is not None or folders.season_name or folders.year):
        return False
    kind = _KIND_OF_EXTRA.fullmatch(written)
    if kind is None or (folders.season == 0 and kind["listed"]):
        return False
    return folders.title is not None and _after_show(written, folders.title) is None


def _in_one_case(text: str) -> str:
    """A name's words, to compare: its dots and underscores spaces, in one case."""
    return " ".join(re.sub(r"[._]", " ", text).casefold().split())


def _coded(name: _Name, scene: Scene) -> ParsedName:
    """A name with an episode code ("S01E05", "1x05") or a daily show's day: it says which episode
    the file is, and that it is one, whatever the episode's own title says ("… - S02E07 -
    Special"). Season 0's is a special, and so are one its show's name says it is ("Quiet Hours
    Special S01E01") and a recap numbered between two episodes ("S01E13.5"), which has no number
    of its own. "Part 2" after its code is the episode's own title, no part of its season."""
    called = _clean_title(scene.title, drop=_release_words(name.found))
    title = _clean_title(called, drop=_SPECIAL_TYPES)
    special = scene.season == 0 or scene.recap or title != called
    return replace(
        name.known,
        kind=Kind.SPECIAL if special else Kind.EPISODE,
        title=title,
        season=scene.season,
        part=_part_of_season(scene.title or ""),
        episode=scene.episode,
        episode_end=scene.end,
        episode_title=_episode_title(scene.episode_title),
        aired=scene.aired,
    )


@dataclass(frozen=True)
class _First:
    """A name that starts with a number: its episode's, or a film's in a list of them."""

    number: int
    rest: str  # what follows the number
    film: bool
    season: int | None = None
    end: int | None = None  # the last episode, when the file holds several: "01-02 - …"
    version: int | None = None
    maybe_all: str | None = None  # the whole name, when the number may be the film's own


def _number_first(stem: str, folders: Folders, minutes: float | None) -> _First | None:
    """The number a name starts with, when it's no part of a title: "05 - The Well" and "S01 05
    The Well" in a season's or a show's folder, "Episode 05 - …" anywhere, and a list's before a
    film ("01 - The Harbour Line - The First Movie (2020)", "Movie 01 - Fog Bound"), which a file
    shorter than one (`minutes`) isn't. A show's or a film's own number stays: "91 - 01", "91
    Nights - 03", "12 Harbours"."""
    text = _NUMBER_IN_BRACKETS.sub(r"\g<tags> \g<number> - ", stem)
    text = spaced(without_group(text.strip()))
    found = _NUMBER_FIRST.match(text)
    if found is None:
        return None
    number, rest, word = found["number"], found["rest"], (found["word"] or "").casefold()
    apart = bool(found["mark"].strip())  # " - ", ". " or ") ": a list's way, not a title's
    if not _LETTER.search(rest) and not (apart and folders.title and _A_YEAR.fullmatch(rest)):
        return None  # "05 - 1080p", but "Season 1\\05 - 1999" has a title
    end = int(found["end"] or 0)
    if end and not (apart and 0 < end - int(number) <= _MOST_LISTED):
        return None
    in_season = bool(
        folders.season is not None or folders.season_name or folders.holds == "specials"
    )
    if not word and found["season"] is None:
        if folders.title and _after_show(text, folders.title) is not None:
            return None  # "91 - 01 - The Pier" in 91's folder
        its_last = not apart and _NUMBER_LAST.search(rest) and not _UNNAMED.fullmatch(rest)
        listed = in_season and len(number) > 1 and not _starts_alike(text, folders.title)
        if _NUMBER_AFTER.search(rest) or (its_last and not listed):
            return None  # "91 Nights - 03", "12 Harbours 05"
    written = read_scene(rest)
    a_films_end = bool((written and written.year) or _FILMS_WORDS_LAST.search(rest))
    short = minutes is not None and minutes < _A_FILM
    films = (
        word in _MOVIE_TYPES
        or folders.holds == "films"
        or (folders.in_films and len(number) <= 2)
        or (a_films_end and not in_season and not short)
    )
    if word == "m" and _films_counted(folders) is None:
        return None  # "M3 - The Night Ferry"
    if (
        found["mark"] == "-"
        and not word
        and (films or not (in_season or short or number[0] == "0"))
    ):
        return None  # "24-Hour Harbour", but "Season 1\\01-The Well"
    if films and not word.startswith("e") and not end:
        listed = word or (apart and len(number) <= 2) or (len(number) == 2 and number[0] == "0")
        if not listed:
            return None  # "12 Harbours", "512 - …"
        if not word and number[0] != "0" and _THE_MOVIE.match(rest):
            return _First(int(number), text, film=True)  # "3 - The Movie": the film's own
        return _First(int(number), rest, film=True, maybe_all=None if word or apart else text)
    told = word or found["season"] or in_season
    if not told and (folders.title is None or not (apart or len(number) > 1)):
        return None  # only the show's folder says it's one: "5 Miles to the Harbour" isn't
    return _First(
        int(number),
        rest,
        film=False,
        season=_number(found["season"]),
        end=end or None,
        version=_number(found["version"]),
    )


def _starts_alike(text: str, show: str | None) -> bool:
    """Whether a name starts with the two words its show's does: "12 Harbours 05" in "12 Harbours
    Remastered"."""
    first = normalize(text).split()[:2]
    return show is not None and normalize(show).split()[:2] == first


def _numbered_first(name: _Name, first: _First) -> ParsedName:
    """A name that starts with its episode's number ("05 - The Well"): what follows is the
    episode's own title, whatever it says in a season's folder, and its show is the folder's."""
    own, folders = _titled(first.rest), name.folders
    # "27 - Special", "12 - Preview": what the file is, and no title, but where a season's
    # folder says that it's an episode.
    says = "" if folders.season or folders.season_name else (own or "").casefold()
    if says in _EXTRA_TYPES:
        kind = Kind.EXTRA
    elif says in _SPECIAL_TYPES or _in_specials(folders):
        kind = Kind.SPECIAL
    else:
        kind = Kind.EPISODE
    return replace(
        name.known,
        kind=kind,
        season=first.season,
        part=folders.part if first.season in (None, folders.season) else None,
        episode=first.number,
        episode_end=first.end,
        episode_title=None if says in _SPECIAL_TYPES | _EXTRA_TYPES else _episode_title(own),
        version=name.known.version or first.version,
    )


def _titled(text: str) -> str | None:
    """An episode's own title as a name writes it, without the year it's from, but not one that
    is the title's: "The Well (2012)", "Storm of 1999"."""
    whole, scene = as_words(text), read_scene(text)
    if scene is None or (whole and scene.year and whole.endswith(f" {scene.year}")):
        return whole
    return scene.title


def _by_anitopy(name: _Name, types: set[str]) -> ParsedName:
    """A name as anitopy reads it, with what it gets wrong put right, and what the name leaves
    out taken from the folders. `types` are the kinds its marks have given already."""
    stem, found, scene, folders = name.stem, name.found, name.scene, name.folders
    types = types | _types(found)
    if types & _EXTRA_TYPES and _an_episodes_own(name):
        types -= _EXTRA_TYPES
    release = _release_words(found)
    numbers = [n for value in _all(found, "episode_number") if (n := _number(value)) is not None]
    title = _clean_title(_first(found, "title"), drop=types | release)
    if title and (word := _SPECIAL_BEFORE.search(title)) and (numbers or not word.start()):
        # "SP 01 - The Night Train", and "Quiet Hours Special 05 - Harbour Party Special II", where
        # anitopy takes neither word for the kind.
        types.add("special")
        title = title[: word.start()] or None
    if numbers and (_a_seasons_disc(stem, folders) or (title and _DISC_LAST.search(title))):
        numbers = []  # "Glass Orchard Disc 1": the disc's number, and no episode's
    if title and title.isdecimal() and not numbers and not _a_films_name(title, folders):
        numbers, title = [int(title)], None  # "05.mkv": the name is the episode
    if title and " " not in stem:
        title = spaced(title)  # anitopy can leave a scene name's dot: "Salt.x Pepper"
    season = _number(_first(found, "season"))
    episode_title, part = _title_and_part(stem, _first(found, "episode_title"))
    if part is None and season in (None, folders.season):
        part = folders.part
    if any(_RECAP.fullmatch(value) for value in _all(found, "episode_number")):
        types.add("special")  # "Glass Orchard - 13.5": a release's number for a recap
    if (numbers and _a_films_number(name, numbers)) or _only_which_film(name):
        return _film(name, _clean_title(name.written, drop=release))
    films_of = _films_counted(folders)
    a_film = (films_of or types & _MOVIE_TYPES) and season is None and not types & _SPECIAL_TYPES
    show = title or (films_of if len(numbers) == 1 else None)
    if numbers and show and a_film:
        # A film by the release's count of its show's: "Starfall Movies\\Starfall - 03", or "03".
        if title and (own := _episode_title(episode_title)):
            return replace(_film(name, f"{title}: {own}"), series=title)
        return _film(name, f"{show} Movie {numbers[0]}")
    if scene is not None and not numbers:
        # A scene name, whose year anitopy leaves in its title ("Starfall 2008").
        title = _clean_title(scene.title, drop=types | release) or title
    if not title and folders.holds and not types & _TYPES:
        # "05" in a folder of a show's specials is its fifth special. Which film "05" is in a
        # library's folder of them, nothing says: that waits for the owner.
        types.add("special" if folders.holds == "specials" else "movie")
    if not title and not folders.title and (named := LENTICULAR.search(stem)):
        title = named["title"].strip()  # anitopy took 【港の灯】, the show's name, for a group's

    if _in_specials(folders) and season is None and (counted := _counted_name(name, release)):
        number, own = counted
        return replace(name.known, kind=Kind.SPECIAL, part=part, episode=number, episode_title=own)
    episode = numbers[0] if numbers else None
    kind = _kind(types, season if season is not None else folders.season, episode)
    by_name = episode is None and season is None and not types & (_MOVIE_TYPES | _EXTRA_TYPES)
    if by_name and (own := _own_name(name, release)):
        kind = Kind.EPISODE if kind is Kind.MOVIE and folders.holds is None else Kind.SPECIAL
        if kind is Kind.EPISODE and (told := _told_by_its_part(own)):
            number, own = told
            known = replace(name.known, piece=None, by_part=True)
            return replace(known, kind=kind, part=part, episode=number, episode_title=own)
        number, own = _number_and_title(own)
        return replace(name.known, kind=kind, part=part, episode=number, episode_title=own)
    if kind is Kind.MOVIE:
        return _film(name, _clean_title(name.written, drop=release) if title else None)
    whole: str | None = None
    if kind is Kind.SPECIAL and title and episode_title is None:
        if episode is None and (named := _special_named_last(name, title)):
            title, episode_title = named
        else:
            whole = _whole_special(name, title, release)
    return replace(
        name.known,
        kind=kind,
        title=title,
        aka=(whole,) if whole else (),
        season=season,
        part=part,
        episode=episode,
        episode_end=numbers[-1] if len(numbers) > 1 else None,
        episode_title=_episode_title(episode_title),
    )


def _a_films_name(number: str, folders: Folders) -> bool:
    """Whether a name that's only a number is a film's: "512" in a library's folder of films. In a
    show's folder of its films it's the release's count, and so is "05" anywhere."""
    return folders.holds == "films" and folders.films_of is None and not number.startswith("0")


_DISC_LAST = re.compile(r"(?<![^\W_])dis[ck]$", re.IGNORECASE)


def _an_episodes_own(name: _Name) -> bool:
    """Whether a file in a season's folder is named for an episode whose title ends with a word
    an extra's name does: "Season 03\\A Harbour Preview". "Trailer 2" and "Glass Orchard Trailer"
    are what they say."""
    folders, words = name.folders, (name.written or "").split()
    if not (folders.season or folders.season_name) or len(words) < _A_TITLE:
        return False
    named_for_show = folders.title and _after_show(" ".join(words), folders.title) is not None
    return words[-1].strip("!?.").casefold() in _EXTRA_TYPES and not named_for_show


_A_TITLE = 3  # words of an episode's title, at the least, that ends as an extra's name does


def _own_name(name: _Name, release: set[str]) -> str | None:
    """The own title of a file named by it alone, in a folder that says what the file is: a
    season's ("Season 01\\The Well") or a show's specials' ("Specials\\Quiet Hours - The Night
    Train"). Its show is the folder's. None for any other file: a film in a season's folder has
    its year or says it's one, and a file named as its show says nothing more."""
    folders, written = name.folders, name.written
    if folders.title is None or not written:
        return None
    in_season = bool(folders.season or folders.season_name)
    a_film = name.year and not name.too_short
    if not _in_specials(folders) and (a_film or not in_season):
        return None
    if in_season and name.year:
        written = _titled(name.stem) or written
    after = _after_show(written, folders.title)
    own = _clean_title(written if after is None else after, drop=release)
    return own if _clean_title(own, drop=_SPECIAL_TYPES) else None


def _counted_name(name: _Name, release: set[str]) -> tuple[int | None, str] | None:
    """A special's own name that ends with a number, and the number, in a folder of its show's
    specials: "Harbour Tales 2" may be the second of several, the show's second special, or called
    so. A piece's ("The Long Crossing 2 of 3") is no special's number. None for the show's own
    name or the word for a special before it ("Quiet Hours Special 2"), or a dash ("Quiet Nights -
    02"): that's the show's second."""
    own = _own_name(name, release)
    if own is None:
        return None
    if cut := last_piece(own):
        before, number = cut[0], None
    elif found := _LAST_NUMBER.search(own):
        before, number = own[: found.start()], int(found["number"])
    else:
        return None
    before = _clean_title(before, drop=_SPECIAL_TYPES)
    return (number, own) if before and _LETTER.search(before) else None


_LAST_NUMBER = re.compile(r"(?<![-–])\s+(?P<number>\d{1,2})$")


def _number_and_title(own: str) -> tuple[int | None, str]:
    """An episode's own title without the number before it: "1902 - The Frost Fair", whose number
    looks like a year."""
    found = _LISTED_FIRST.match(own)
    return (int(found["number"]), own[found.end() :]) if found else (None, own)


def _told_by_its_part(own: str) -> tuple[int, str] | None:
    """The number and the title of an episode in a season's folder that goes by its part of the
    series: "Season 1\\Part 2", "Part Two - The Frost Fair"."""
    head, _, rest = own.partition(" - ")
    cut = None if _DISC.search(head) else last_piece(head)
    return (cut[1], rest or own) if cut is not None and not cut[0] else None


def _special_named_last(name: _Name, title: str) -> tuple[str, str] | None:
    """A special whose name ends with the word, after its show's name, as its show and its own
    name: "Quiet Hours - Christmas Special" and, in Quiet Hours' folder, "Quiet.Hours.Christmas
    .Special" are ("Quiet Hours", "Christmas Special"). anitopy reads the word as the file's kind
    and leaves the rest for the title. None when the name doesn't end with it, or says no more
    than its show's name."""
    if not _SPECIAL_LAST.search(name.written or ""):
        return None
    if " - " in title:
        show, own = title.rsplit(" - ", 1)
        return show.strip(), f"{own.strip()} Special"
    folder = name.folders.title
    after = _after_show(title, folder) if folder else None
    return (folder, f"{after} Special") if folder and after else None


_SPECIAL_LAST = re.compile(r"[\s._-]special[\s._-]*$", re.IGNORECASE)


def _whole_special(name: _Name, title: str, release: set[str]) -> str | None:
    """The other way a special's name reads that ends with the word, or with it and a number,
    which anitopy leaves out of its title: "Christmas Special", or "Harbour Party Special 2" in a
    show's folder, may be what the special is called, and not whose it is. None where the title is
    the folder's show."""
    folder = name.folders.title
    whole = _clean_title(name.written, drop=release)
    if whole is None or (folder and _after_show(title, folder) == ""):
        return None
    numbered = _SPECIAL_AND_NUMBER.search(whole) if folder else None
    return whole if numbered or _SPECIAL_LAST.search(whole) else None


def _only_a_piece(title: str) -> bool:
    """Whether a title says no more than which piece of something its file is: "Part 2"."""
    cut = last_piece(title)
    return cut is not None and not cut[0]


_SPECIAL_AND_NUMBER = re.compile(r"\sspecial\s+\d{1,2}$", re.IGNORECASE)


def _after_show(written: str, show: str) -> str | None:
    """What a name says after its show's, by either name a folder gives it ("La Ligne du Port
    (The Harbour Line)"). None when it doesn't start with it."""
    found = (after_name(written, each) for each in both_names(show))
    return next((after for after in found if after is not None), None)


def _film(name: _Name, written: str | None) -> ParsedName:
    """A film by its name as it's written, and the other ways that reads. Named by its own name
    alone in its series' folder, it's asked for with the series' too: "The Harbour Line\\Movies\\
    Fog Bound". A series' folder's year isn't its films': "The Harbour Line (2019)\\The Harbour
    Line - Fog Bound"."""
    folders = name.folders
    title, aka = _film_names(written) if written else (None, ())
    dated = _NAMED_BY_YEAR.match(spaced(without_group(name.stem)))
    if title is None and dated:
        title = dated["name"]  # "The Movie 2000"
    shows = _unique_shows(folders)
    if title and shows and _ONLY_FILMS_WORDS.fullmatch(title):
        title = f"{shows[0]} {title}"  # "Movie 1", "The First Movie": of its show's
    year = name.year
    if year is None and (title is None or _its_own_folder(title, folders)):
        year = folders.year
    if title and dated:
        aka = _other_ways([*aka, dated["name"]], title)
    if title:
        with_shows = (f"{show}: {title}" for show in shows if _after_show(title, show) is None)
        aka = (*aka, *with_shows)
    return replace(
        name.known,
        kind=Kind.MOVIE,
        title=title,
        aka=aka,
        # Which of a show's films one with no name is, the folder doesn't say.
        folder_title=None if title is None and folders.holds == "films" else folders.title,
        inside=folders.films_of or folders.inside,
        year=year,
    )


def _unique_shows(folders: Folders) -> list[str]:
    """The shows a film in these folders may be of, the likeliest first."""
    shows = (folders.films_of, folders.title, folders.inside)
    return list(dict.fromkeys(show for show in shows if show))


def _its_own_folder(title: str, folders: Folders) -> bool:
    """Whether a film's folder is its own, and the folder's year the film's: named as the film
    is, or less or more of it ("Starfall (2008)\\Starfall BD.mkv"), or a folder in its show's. In
    its show's own folder a film's year isn't the show's: "The Harbour Line (2019)\\The Harbour
    Line - Fog Bound", "Glass Orchard (2012)\\The Last Harvest"."""
    after = _after_show(title, folders.title) if folders.title else None
    if folders.title is None or after:
        return False
    words, theirs = set(normalize(title).split()), set(normalize(folders.title).split())
    return folders.inside is not None or words <= theirs or theirs <= words


def _film_names(written: str) -> tuple[str | None, tuple[str, ...]]:
    """A film's title and the other ways its name reads. "Glass Orchard - The Movie" goes by
    "Glass Orchard", but not where the words tell it from the series' others ("Glass Orchard - The
    First Movie", "Glass Orchard 3 - The Movie"). What a release writes after the title counts as
    less of it: "Starfall 4Ever - Aurora - Voice of the Deep" is "Starfall 4Ever" too, never
    "Starfall", which any of the series' films are."""
    first, *rest = _AKA.split(_COUNT.sub(r"\g<word> \g<number>", written))
    plain = _clean_title(first, drop=_MOVIE_TYPES)
    if plain is None:
        return None, ()  # "movie"
    ways = [first, *rest]
    title = first if _TOLD_APART.search(plain) else plain
    if plain[-1].isdecimal():
        ways.append(plain)
    parts = first.split(" - ")
    for count in range(len(parts) - 1, 0, -1):
        short = " - ".join(parts[:count])
        if count > 1 or _TOLD_APART.search(short) or _FILMS_OWN_WORDS.search(short):
            ways.append(short)
    if found := _COUNT_AND_NAME.match(first):  # "Glass Orchard Movie 2 The Last Harvest"
        ways += [f"{found['series']}: {found['name']}", found["counted"]]
    if found := _FILMS_OWN_WORDS.search(first):
        ways.append(first[: found.end()])
    return title, _other_ways(ways, title)


def _other_ways(ways: Iterable[str], title: str) -> tuple[str, ...]:
    """The ways that read as something else than the title, each once."""
    unique = {normalize(way): way for way in reversed(list(ways))}
    unique.pop(normalize(title), None)
    return tuple(reversed(unique.values()))


def _numbered_film(name: _Name) -> ParsedName | None:
    """A film a release numbers among its series' films, as its series and its own name:
    "The Harbour Line - Movie 01 - Fog Bound" is The Harbour Line's "Fog Bound". The number
    counts the release's films, not TMDB's, so it's left out."""
    title = _first(name.found, "title")
    if title is None:
        return None
    counted = bool(_all(name.found, "episode_number"))
    if match := _NUMBERED_FILM.match(title):
        own = match["name"]
    elif counted and (match := _FILM_AT_END.match(title)):
        own = _first(name.found, "episode_title") or ""
    elif counted and (match := _COUNTED_FILM.match(name.written or "")):
        own = without_release_words(match["name"])  # "Movie 03 - 3 - The Movie"
    else:
        return None
    # What a release adds after the name: "Return 'H' aka Homecoming", "High Water, UNCut"
    # (anitopy takes "UNCut" off, but not the comma).
    own = _AKA.split(own, maxsplit=1)[0].strip(" ,-:")
    series = match["series"].strip(" ,-:")
    # "The Movie - Name" names no series, and "Glass Orchard - The First Movie - The Last Harvest"
    # has a name of its own: which of them the words say.
    if not own or series.casefold() in _ARTICLES or _ORDINAL_LAST.search(series):
        return None
    film = f"{series}: {own}"
    read = _film(name, film)
    return replace(read, title=film, aka=_other_ways([name.written or film], film), series=series)


def _a_films_number(name: _Name, numbers: list[int]) -> bool:
    """Whether the one number anitopy read is a word of a film's title: before the film's year
    ("Orchard.12.2015", "Paper Kites 2 The Long Way Home (2003)") or "The Movie" ("Glass Orchard 3 -
    The Movie"), or in a folder of films ("Movies\\Paper Kites 2"). Not after a dash ("Glass
    Orchard - 05 (2012)") nor in a season's folder: there it's an episode's; nor, with words
    after it or in its show's folder, written as an episode's is ("Glass Orchard 05 The Well
    (2012)"). In a folder of specials only "The Movie" says it's a film's."""
    folders = name.folders
    if len(numbers) != 1 or folders.season or folders.season_name:
        return False
    words = (name.written or "").split()
    for at, word in enumerate(words):
        if _number(word) != numbers[0] or (at and words[at - 1] in ("-", "–")):
            continue
        if word.startswith("0") and word != "0":
            in_shows = folders.title and _after_show(" ".join(words), folders.title)
            if in_shows or at < len(words) - 1:
                return False
        if _THE_MOVIE.match(" ".join(words[at + 1 :])):
            return True
        if at == 0:
            continue
        dated = name.scene is not None and name.scene.year is not None and not name.too_short
        among_films = folders.holds == "films" or folders.in_films
        return (dated or among_films) and not _in_specials(folders)
    return False


def _only_which_film(name: _Name) -> bool:
    """Whether all a name in a folder of specials says is which of its show's films it is: "The
    Movie 2000", "Quiet Hours Movie 1". That's no special's own name, but a number before it may
    be a special's ("Quiet Hours - 05 - The Movie")."""
    folders, written = name.folders, name.written or ""
    words = (_after_show(written, folders.title) if folders.title else None) or written
    only = _ONLY_FILMS_WORDS.fullmatch(words) is not None and not words[0].isdecimal()
    return only and _in_specials(folders)


def _special_in_pieces(name: _Name, path: PurePath) -> ParsedName | None:
    """A special in several files, read as it is without the piece each one's name ends with:
    "Christmas Special - Part 2" as "Christmas Special" is, and its own name with the piece."""
    written = name.written or ""
    cut = last_piece(written)
    if cut is None or not _SPECIAL_LAST.search(cut[0]):
        return None
    its = parse_name(path.with_name(f"{cut[0]}{path.suffix}"), name.minutes)
    if its.kind is not Kind.SPECIAL:
        return None
    piece = written[len(cut[0]) :].strip(" .-–")
    return replace(
        name.known,
        kind=its.kind,
        title=its.title,
        aka=tuple(f"{whole} - {piece}" for whole in its.aka[:1]),
        episode=its.episode,
        episode_title=f"{its.episode_title} - {piece}" if its.episode_title else None,
    )


def _named_special(name: _Name) -> ParsedName | None:
    """A special named after its show, by its show, its number if it has one, and its own name:
    "The Harbour Line Special - A Harbour Christmas" is The Harbour Line's "A Harbour Christmas",
    and so is "Special - A Harbour Christmas" in its folder."""
    match = _NAMED_SPECIAL.match(_first(name.found, "title") or "")
    numbers = _all(name.found, "episode_number")
    if match is None and any(number[-1:].isalpha() for number in numbers):
        match = _NAMED_SPECIAL.match(name.written or "")  # "Special 01a - …": half of the first
    if match is None:
        return None
    number = _number(match["number"])
    if number is None:  # "Quiet Hours Special - The Night Train - 02": the named one's second
        number = _number(_first(name.found, "episode_number"))
    series, own = (match["series"] or "").strip(" -:") or None, match["name"].strip()
    if series is None and name.folders.title is None:
        return replace(name.known, kind=Kind.SPECIAL, title=own, episode=number)
    return replace(name.known, kind=Kind.SPECIAL, title=series, episode=number, episode_title=own)


def _anitopy(name: str) -> _Found:
    """What anitopy reads in a name, under the names Maku gives what it reads ("title", "year",
    "type", "season"). It trips over a few names, such as a bare "Episode.mkv" or one that ends
    with the word ("Show - 12 - A Very Special Episode.mkv"): a keyword with nothing after it.
    Those are read without it, and one with nothing else from its folders alone. It splits a
    number at its commas too ("10,000 Lanterns"), so they're kept from it."""
    with _anitopy_lock:
        try:
            found = anitopy.parse(_THOUSANDS.sub(_COMMA, name)) or {}
        except AttributeError, IndexError, TypeError, ValueError:
            pass
        else:
            return {_ANITOPY_KEYS.get(k, k): _with_commas(value) for k, value in found.items()}
    stem, _, suffix = name.rpartition(".")
    keyword = _KEYWORD_LAST.search(stem)
    if keyword is None or keyword.start() == 0:
        return {}
    found = _anitopy(f"{stem[: keyword.start()]}.{suffix}")
    for key in ("episode_title", "title"):
        if text := _first(found, key):
            return {**found, key: f"{text} {keyword['word']}"}
    return found


def _with_commas(value: str | list[str]) -> str | list[str]:
    if isinstance(value, str):
        return value.replace(_COMMA, ",")
    return [text.replace(_COMMA, ",") for text in value]


_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_COMMA = "\N{FULLWIDTH COMMA}"  # to anitopy, a letter like any other

# A word anitopy looks for a number after.
_KEYWORD_LAST = re.compile(
    r"[\s._-]+(?P<word>episodes?|eps?|folge|capitulo|episodio|vol(?:ume)?|season|saison)\.?$",
    re.IGNORECASE,
)

# anitopy keeps its working state in module globals, so only one thread may use it at a time.
_anitopy_lock = threading.Lock()
# anitopy's own names for what it reads, and Maku's.
_ANITOPY_KEYS = {
    "anime_title": "title",
    "anime_year": "year",
    "anime_type": "type",
    "anime_season": "season",
    "anime_season_prefix": "season_prefix",
}

# anitopy 2.1.1's search for an episode's own title (Parser.search_for_episode_title) went round
# forever, holding the lock every other name waits on, on a name whose only words after its
# episode are a dash and one more mark ("Glass Orchard - 01 - .x"): ported from Anitomy, it takes
# "no token left" for "start again from the first". Maku puts in the same search, ending there as
# Anitomy's does. anitopy ships no types, hence the import by name. When anitopy moves past
# 2.1.1, the hang test in tests/core/test_names.py says whether its own search still needs this.
_anitopy_parser = importlib.import_module("anitopy.parser")


def _search_for_episode_title(_parser: object) -> None:
    tokens, flags = _anitopy_parser.Tokens, _anitopy_parser.TokenFlags
    helper = _anitopy_parser.parser_helper
    token_end = None
    while True:
        # The first unknown token outside brackets, after the last one tried.
        if token_end:
            token_begin = tokens.find_next(token_end, flags.NOT_ENCLOSED | flags.UNKNOWN)
        else:
            token_begin = tokens.find(flags.NOT_ENCLOSED | flags.UNKNOWN)
        if token_begin is None:
            return
        # On until a bracket or a word anitopy knows.
        token_end = tokens.find_next(token_begin, flags.BRACKET | flags.IDENTIFIER)
        if tokens.distance(token_begin, token_end) <= 2 and helper.is_dash_character(
            token_begin.content
        ):
            if token_end is None:
                return  # a dash and nothing after it: no title (anitopy's own went round again)
            continue  # only a dash
        if token_end and token_end.category == _anitopy_parser.TokenCategory.BRACKET:
            token_end = tokens.find_previous(token_end, flags.VALID)
        helper.build_element(
            _anitopy_parser.ElementCategory.EPISODE_TITLE,
            token_begin,
            token_end,
            keep_delimiters=False,
        )
        return


_anitopy_parser.Parser.search_for_episode_title = _search_for_episode_title

_DVD_FILE = re.compile(r"^(?:VTS_\d{2}_\d|VIDEO_TS)\.(?:VOB|IFO|BUP)$", re.IGNORECASE)
# A Blu-ray's own stream file, in its BDMV\STREAM folder: "00000.m2ts".
_BLU_RAY_STREAM = re.compile(r"^\d{5}\.m2ts$", re.IGNORECASE)
_A_FILM = 65  # minutes, at the least, of a film that a number or a year tells from an episode
_A_YEAR = re.compile(r"(?:19|20)\d{2}")
_MOST_LISTED = 12  # episodes in one file, by the numbers its name starts with: "01-12 - …"
_ARTICLES = frozenset({"the", "a", "an"})
_LETTER = re.compile(r"[^\W\d_]")
_LISTED_FIRST = re.compile(r"(?P<number>\d{1,4})\s+[-–]\s+(?=\S)")
_FILM_PART = re.compile(
    r"(?:^|[\s._(\[-])(?:(?:cd|dis[ck]|dvd|part|pt)[\s._-]?\d{1,2}(?:\s*of\s*\d{1,2})?"
    r"|(?P<nth>\d{1,2})[\s._]*of[\s._]*\d{1,2})[)\]]?$",
    re.IGNORECASE,
)
_DISC = re.compile(r"[\s._(\[-]*\b(?:cd|dis[ck]|dvd)[\s._-]?\d{1,2}[)\]]?$", re.IGNORECASE)
_ON_A_DISC = re.compile(r"(?<![^\W_])(?:cd|dis[ck]|dvd)[\s._-]?\d{1,2}(?![^\W_])", re.IGNORECASE)
# "Part 1 of 3": anitopy reads the "1 of 3" as an episode's number.
_OF_ALL = re.compile(
    r"\b(?P<part>(?:cd|dis[ck]|dvd|part|pt)[\s._-]?\d{1,2})\s*of\s*\d{1,2}\b", re.IGNORECASE
)
# "S3 Part 2", "Season 3 Part 2": anitopy drops the part, which numbers its episodes from 1 again.
_PART = re.compile(r"\b(?:s\d{1,2}|season\s*\d{1,2})\s*[-:]?\s*part\s*(\d)\b", re.IGNORECASE)
_PART_ALONE = re.compile(r"part\s*(\d)", re.IGNORECASE)
_CODEC_WORDS = re.compile(r"\b(?:x26[45]|h\.?26[45]|hevc|avc|xvid|divx)\b", re.IGNORECASE)
_RECAP = re.compile(r"\d+\.5")

# A name that starts with its number: "05 - Title", "05 Title", "05. Title", "S01 05 Title",
# "Episode 05 - Title", "Movie 01 - Title"; the number alone in brackets, "[05] Title".
_NUMBER_FIRST = re.compile(
    r"^(?:(?:season|series|s)[\s._-]*(?P<season>\d{1,2})[\s._-]+)?"
    r"(?:(?P<word>episode|ep|e|movie|film|m)[\s._-]*|\#)?(?P<number>\d{1,4})(?:v(?P<version>\d))?"
    r"(?:\s*[-–&+]\s*e?p?(?P<end>\d{1,4}))?"
    r"(?P<mark>\s*[-–:)]\s+|\.\s+|\s+|(?(word)-|(?<=\d\d)-)(?=[^\W\d_]))(?P<rest>\S.*)$",
    re.IGNORECASE,
)
_NUMBER_IN_BRACKETS = re.compile(
    r"^(?P<tags>(?:\s*\[[^\]]*\])*?)\s*[\[(](?P<number>\d{1,3}(?:v\d)?)[\])][\s-]*(?=[^\s\[(-])"
)
# A number after a dash, or last, is the episode's: what starts the name is a title's. A year
# isn't one: "05 Storm of 1999".
_NUMBER_AFTER = re.compile(
    rf"\s[-–]\s*(?:e|ep\.?|episode\s*|\#)?(?!{_A_YEAR.pattern}(?!\d))\d{{1,4}}(?:v\d)?\s*(?=$|[-–\[(])",
    re.IGNORECASE,
)
_NUMBER_LAST = re.compile(
    rf"(?<!\bpart)(?<!\bpt)\s(?!{_A_YEAR.pattern}(?!\d))\d{{1,4}}(?:v\d)?\s*(?=$|[\[(])",
    re.IGNORECASE,
)

# What a name can say a file is, in words anitopy reads as a kind: a special (season 0), a film,
# or an extra. anitopy knows more such words, which mean nothing to Maku and stay in the title
# ("Must See TV").
_SPECIAL_TYPES = frozenset({"sp", "special", "specials"})
_SPECIAL_BEFORE = re.compile(r"^(?i:sp|specials?)$|[\s–-]+(?:SP|(?i:specials?))$")
_MOVIE_TYPES = frozenset({"movie", "film"})
_EXTRA_TYPES = frozenset({"preview", "menu", "trailer"})
_TYPES = _SPECIAL_TYPES | _MOVIE_TYPES | _EXTRA_TYPES
# A creditless opening or ending, wherever its name says so: "Creditless Opening",
# "Non-Credit Ending".
_CREDITLESS = re.compile(r"\bcreditless\b|\bnon[\s-]?credit(?:ed)?\b", re.IGNORECASE)
# Extras as media server apps file them, named with their kind after a dash ("Starfall
# (2008)-trailer"), and a release's sample ("starfall.2008.1080p-sample").
_EXTRA_NAME = re.compile(
    r"-(?:trailer|featurette|behindthescenes|deleted|interview|scene|short|other)$"
    r"|(?:^|[\s._-])sample$",
    re.IGNORECASE,
)
# What extras are called when they have no name of their own; some are among a show's specials.
_KIND_OF_EXTRA = re.compile(
    r"(?:trailers?|teasers?|promos?|previews?|commentary|extras?|bonus|menus?"
    r"|(?P<listed>featurettes?|interviews?|bloopers?|outtakes?|gag reel|deleted scenes?"
    r"|behind the scenes|making of))(?: ?#?\d{1,3})?",
    re.IGNORECASE,
)
# A whole series' release numbers its films: "The Harbour Line - Movie 01 - Fog Bound". anitopy
# reads no number after "Movie", so that's all title to it; with a letter ("Movie 03b") it takes
# the number for an episode's, the title ending at the word, and the film's name for the
# episode's title.
_NUMBERED_FILM = re.compile(
    r"^(?P<series>.+?)\s+(?:-\s+)?(?:the\s+)?(?:movie|film)\s*\d{0,3}[a-z]?\s*[-:]\s+"
    r"(?P<name>.+)$",
    re.IGNORECASE,
)
_FILM_AT_END = re.compile(r"^(?P<series>.+?)\s+-\s+(?:movie|film)$", re.IGNORECASE)
_COUNTED_FILM = re.compile(
    r"^(?P<series>.+?)\s+(?:-\s+)?(?:the\s+)?(?:movie|film)\s*\d{1,3}[a-z]?\s*[-:]\s+"
    r"(?P<name>.+)$",
    re.IGNORECASE,
)
_COUNT_AND_NAME = re.compile(
    r"(?P<counted>(?P<series>.+?)\s+(?:the\s+)?(?:movie|film)\s+\d{1,3})\s+(?P<name>\d?[^\W\d_].*)$",
    re.IGNORECASE,
)
_COUNT = re.compile(r"\b(?P<word>movie|film)\s+0+(?P<number>\d)", re.IGNORECASE)  # "Movie 03"
_FILMS_COUNT = re.compile(r"(?<=\s-\s)M(?P<number>\d{2})(?=\s+-\s|\s*[\[(]|\s*$)")  # "- M05 -"
_ORDINAL = r"(?:first|second|third|fourth|fifth|\d+(?:st|nd|rd|th))"
_ORDINAL_LAST = re.compile(rf"\b{_ORDINAL}$", re.IGNORECASE)
# A film's name without "The Movie" that needs it, or its number, to be told from its series'
# others: "Glass Orchard The First", "Glass Orchard 3", "Starfall 4Ever".
_TOLD_APART = re.compile(rf"\b{_ORDINAL}$|\b\d\w*$", re.IGNORECASE)
# The words that say which of its series' films one is: "Glass Orchard The First Movie", "Glass
# Orchard 3 The Movie", "Glass Orchard The Movie 2000".
_FILMS_OWN_WORDS = re.compile(
    rf"\b(?:{_ORDINAL}\s+(?:movie|film)|\d+\s+(?:-\s+)?the\s+(?:movie|film)"
    r"|the\s+(?:movie|film)\s+(?:19|20)\d{2})\b",
    re.IGNORECASE,
)
# A film's name that only its show's before it tells: "Movie 1", "The First Movie", "3 - The Movie".
_ONLY_FILMS_WORDS = re.compile(
    rf"(?:the\s+)?(?:{_ORDINAL}\s+)?(?:movie|film)(?:\s+\d{{1,4}})?"
    r"|\d{1,2}\s+(?:-\s+)?the\s+(?:movie|film)",
    re.IGNORECASE,
)
# "Glass Orchard - The Movie 2000", "Glass Orchard 2000" and no more: the film's name, or the year
# it's from.
_NAMED_BY_YEAR = re.compile(
    r"(?P<name>.*(?:\bthe\s+(?:movie|film)\s+(?:19|20)\d{2}(?!\S)|[^\W_]\s+(?:19|20)\d{2}$))",
    re.IGNORECASE,
)
_THE_MOVIE = re.compile(r"(?:[-:]\s*)?(?:the\s+)?(?:movie|film)\b\s*(?:$|[-–:(\[])", re.IGNORECASE)
# A film's words where a title ends: "The First Movie", "The Movie - The Last Harvest", "Movie 3";
# not those of an episode's own title ("Movie Time!").
_FILMS_WORDS_LAST = re.compile(r"\b(?:movie|film)\b\s*(?:$|[-–:(\[]|\d)", re.IGNORECASE)
# A show's special named after it: "The Harbour Line Special - A Harbour Christmas" (anitopy
# leaves it all for the title), or in its folder "Special - A Harbour Christmas".
_NAMED_SPECIAL = re.compile(
    r"^(?:(?P<series>.+?)\s+(?:-\s+)?)?(?:sp|special)\s*"
    r"(?:(?P<number>\d{1,3})(?:[a-d](?=\s))?)?\s*[-:]\s+"
    r"(?P<name>.+)$",
    re.IGNORECASE,
)
# Japanese and Chinese marks: 第01話 or 第1回 the episode (第01集 or 第01话 in Chinese names), 第2期
# or シーズン2 the season, 総集編 a recap.
_JAPANESE_EPISODE = re.compile(
    r"\s*第\s*(?P<number>\d{1,4}|[〇一二三四五六七八九十百]{1,5})\s*[話回集话]\s*"
)
_JAPANESE_SEASON = re.compile(
    r"\s*(?:第\s*(?P<number>\d{1,2}|[一二三四五六七八九十]{1,3})\s*期|シーズン\s*(?P<plain>\d{1,2}))\s*"
)
_JAPANESE_SPECIAL = re.compile(r"総集編|特別編|特別篇|番外編")
_NO_SHOW = re.compile(r"(?:[\[【][^\]】]*[\]】]\s*)*(?:S\d{1,2})?")  # what may come before 第01話
_KANJI_DIGITS = {
    "\u3007": 0,  # the ideographic zero, as its code: it looks like a letter O
    "一": 1,
    "二": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}
_TYPE_AT_END = re.compile(r"\s+-\s+(?P<word>[a-z]+)$", re.IGNORECASE)
_AKA = re.compile(r"\s+aka\s+", re.IGNORECASE)
# A year opening brackets with more in them, "(2004 BluRay - 1080p)", which anitopy passes over;
# not a span of years ("1989-2019") or a checksum ("[2016ABCD]").
_BRACKET_YEAR = re.compile(r"[(\[]\s*((?:19|20)\d{2})\b(?!-\d)[^)\]]*[)\]]")


def _blu_ray_stream(path: PurePath) -> bool:
    """Whether a file is a Blu-ray's own stream, in its BDMV\\STREAM folder."""
    folders = [folder.casefold() for folder in path.parts[-3:-1]]
    return bool(_BLU_RAY_STREAM.match(path.name)) and folders == ["bdmv", "stream"]


def _japanese_markers(stem: str) -> tuple[str, bool]:
    """A name's Japanese marks written as anitopy reads them: "港の灯 第2期 第05話 タイトル" is
    "港の灯 S2 - 05 - タイトル". A name that starts with them ("第01話 タイトル") names no show,
    its folder does, and what follows is the episode's own title, left out. True when it says
    it's a recap or a special (総集編, 特別編)."""
    special = bool(_JAPANESE_SPECIAL.search(stem))
    stem = _JAPANESE_SPECIAL.sub(" ", stem)
    stem = _JAPANESE_SEASON.sub(
        lambda found: f" S{_japanese_number(found['number'] or found['plain'])} ", stem
    )
    if found := _JAPANESE_EPISODE.search(stem):
        before, after = stem[: found.start()].strip(), stem[found.end() :]
        if _NO_SHOW.fullmatch(before):
            after = ""
        stem = f"{before} - {_japanese_number(found['number']):02d} - {after}"
    return " ".join(stem.split()).strip(" -"), special


def _japanese_number(text: str) -> int:
    """A number in digits or in kanji: "05" is 5, "二十三" is 23, "百" is 100."""
    if text.isdecimal():
        return int(text)
    total = current = 0
    for char in text:
        if char == "十":
            total, current = total + (current or 1) * 10, 0
        elif char == "百":
            total, current = total + (current or 1) * 100, 0
        else:
            current = current * 10 + _KANJI_DIGITS[char]
    return total + current


def _types(found: _Found) -> set[str]:
    """What kind of file a name says it is, in the words Maku knows: "Special", "Movie",
    "Trailer". A word the title goes on after is the title's own: "A Very Special Harbour" is a
    film, "Glass Orchard Movie Night - 05" an episode. anitopy reads the word each time it's
    there, so one more than the title holds says what the file is: "The Special Ones Special 05"
    is a special."""
    said = Counter(word for value in _all(found, "type") if (word := value.casefold()) in _TYPES)
    ending = set(said) | _release_words(found)  # words a title can end with that aren't its own
    words = [word.strip(" -:,.!?").casefold() for word in (_first(found, "title") or "").split()]
    while words and (not words[-1] or words[-1] in ending):
        words.pop()
    own = Counter(words)
    return {word for word, times in said.items() if times > own[word]} | _type_at_end(found)


def _type_at_end(found: _Found) -> set[str]:
    """A kind of file named after a dash at the end of the title, "Glass Orchard - Film",
    "Glass Orchard - Trailer", which anitopy doesn't know for one."""
    title = _first(found, "title") or ""
    if (match := _TYPE_AT_END.search(title)) and (word := match["word"].casefold()) in _TYPES:
        return {word}
    return set()


def _bracket_year(stem: str) -> int | None:
    found = _BRACKET_YEAR.search(stem)
    return a_year(int(found[1])) if found else None


def _title_and_part(stem: str, episode_title: str | None) -> tuple[str | None, int | None]:
    """The episode title and the part number. anitopy takes "S3 Part 2 - 03" to have the episode
    title "Part 2"; a real title with "part" in it ("Part of It") is no part."""
    if episode_title and (alone := _PART_ALONE.fullmatch(episode_title.strip())):
        return None, int(alone[1])
    before = stem[: stem.find(episode_title)] if episode_title and episode_title in stem else stem
    return episode_title, _part_of_season(before)


def _part_of_season(text: str) -> int | None:
    """The part of a season a name's text gives: "The Harbour Line S3 Part 2" is part 2."""
    found = _PART.search(text)
    return int(found[1]) if found else None


def numbered_twice(path: PurePath, parsed: ParsedName) -> tuple[str, int] | None:
    """The show and the first number of a name with two that says no more, "Quiet Hours - 02 -
    Episode 5": its episode's, before the title TMDB gives one it has no name for, or its
    season's. `parsed` takes it for a part of the show's name. None for any other name."""
    found = _NUMBER_AND_UNNAMED.search(path.stem)
    called = _NUMBER_AT_END.match(parsed.title or "")
    if found is None or called is None or called["number"] != found["number"]:
        return None
    if parsed.folder_title and _after_show(parsed.title or "", parsed.folder_title) == "":
        return None  # the show's own: "Paper Kites 2 - Episode 5"
    return called["show"], int(called["number"])


_NUMBER_AT_END = re.compile(r"^(?P<show>.*[^\W\d_].*?)[\s–-]+(?P<number>\d{1,2})$")


def pieces_of_one(one: ParsedName, other: ParsedName) -> bool:
    """Whether two names are of pieces of one film or special: "Starfall CD1" and "Starfall
    CD2"."""
    apart = None not in (one.piece, other.piece) and one.piece != other.piece
    return apart and _in_pieces(one) == _in_pieces(other)


def _in_pieces(parsed: ParsedName) -> tuple[int | None, int | None, str]:
    """What every piece's name says: its numbers, and what it's called without its piece."""
    name = parsed.episode_title or parsed.best_title or ""
    cut = last_piece(name)
    return parsed.season, parsed.episode, normalize(cut[0] if cut else name)


def told_in_parts(parsed: ParsedName, stem: str) -> ParsedName | None:
    """A film's part, by its file's name without its ending (`stem`), as an episode of a series
    told in parts: "Tides of the End - Part 2" as its second. None for what's no part, or is on a
    disc ("CD2"), which holds as much as it can."""
    if parsed.kind is not Kind.MOVIE or parsed.piece is None or _ON_A_DISC.search(stem):
        return None
    cut = last_piece(parsed.title or "")
    title = cut[0] if cut else parsed.title
    told = replace(parsed, kind=Kind.EPISODE, title=title or None, aka=())
    return replace(told, episode=parsed.piece, piece=None)


def of_how_many(stem: str) -> int | None:
    """How many parts a name says there are: "Tides of the End (2 of 3)"."""
    found = _ONE_OF_ALL.search(stem)
    return int(found["all"]) if found else None


def counted_as(parsed: ParsedName) -> str:
    """What the special a name is of is one of, by its own name: "Harbour Tales 2" of the "harbour
    tales". Nothing (an empty text) for one the release numbers itself ("Special 03 - The Night
    Train"): it's one of the release's."""
    own = parsed.episode_title or ""
    if cut := last_piece(own, counted=True):
        return normalize(cut[0])
    if found := _LAST_NUMBER.search(own):
        return normalize(own[: found.start()])
    return "" if parsed.episode is not None else normalize(own)


def _a_seasons_disc(stem: str, folders: Folders) -> bool:
    """Whether a file in a season's folder is only named for a disc of it: which of the episodes
    on it the file is, nothing says."""
    if not folders.season and folders.season_name is None:
        return False
    disc = _DISC.search(stem)
    return disc is not None and not re.search(r"\d", stem[: disc.start()])


def _without_film_part(stem: str, folders: Folders) -> str:
    """A name without the part of a film it ends with, which is no episode: "Northern Lights
    (2004) CD2" is the film's second part, and so is "Paper Kites 2 (2003) - pt2", Maku's own name
    for one, and "Northern Lights (2004)\\Part 2". After anything but a film's year "Part 2" may be
    a title's own ("Glass Orchard - S01E05 - The Long Night Part 2"), and so may "2 of 3" outside a
    film's folder."""
    words = RELEASE_START.search(stem)  # "Northern.Lights.2004.CD2.DVDRip"
    said = stem[: words.start()].rstrip(" ._-([") if words else stem
    rest = stem[len(said) :]
    if disc := _DISC.search(said):
        return said[: disc.start()] + rest
    if part := _FILM_PART.search(said):
        film = said[: part.start()].rstrip(" ._-")
        scene = read_scene(film)
        if scene and scene.year and not scene.says_episode:
            return film + rest
        in_a_shows = folders.season is not None or folders.season_name or folders.holds
        dated = folders.year is not None and not in_a_shows
        if (part["nth"] and scene is None and (folders.in_films or dated)) or (dated and not film):
            return film + rest
    return stem


def _counted_of_all(stem: str, folders: Folders) -> str:
    """A name that says "1 of 6" with what that counts. Four or more are a series' parts, which
    are its episodes: "Quiet.Hours.1of6.The.Frost.Fair" is "Quiet.Hours.E01.The.Frost.Fair". Fewer
    may be a film's files, and among films and specials they're its pieces. So are those of an
    episode, after its number: "Quiet Hours - 05 (1 of 2)" is "Quiet Hours - 05 (Part 1)"."""
    found = _ONE_OF_ALL.search(stem)
    if found is None or folders.in_films or folders.holds or folders.season == 0:
        return stem
    before, after = stem[: found.start()], stem[found.end() :]
    scene = read_scene(before)
    if scene is not None and scene.says_episode:
        return stem
    number, of_all = int(found["number"]), int(found["all"])
    if _NUMBER_APART.search(before):
        return f"{before}Part {number}{after}"
    a_special = _SPECIAL_LAST.search(before.rstrip("(["))
    of_a_series = found["episode"] or (of_all > _MOST_FILES and not a_special)
    if of_a_series and 0 < number <= of_all:
        return f"{before}E{number:02}{after}"
    return stem


_ONE_OF_ALL = re.compile(
    r"(?<![^\W_])(?:(?:part|pt|(?P<episode>episode|ep|e))[\s._-]*)?(?P<number>\d{1,2})"
    r"[\s._]*of[\s._]*(?P<all>\d{1,2})(?![^\W_])",
    re.IGNORECASE,
)
_NUMBER_APART = re.compile(r"(?:^|\s[-–]\s+)\d{1,4}\s*(?:[-–]\s|[(\[]?$)")
_MOST_FILES = 3  # that a film or an episode comes in


def _counted_by_windows(stem: str, folders: Folders, minutes: float | None) -> bool:
    """Whether the number in brackets after a name counts episodes, as Windows numbers files
    renamed together: "Quiet Hours (2)" in its Season 1, or in its folder when it's no film's
    length. The name says no more than its folders: after anything else it's a copy's."""
    scene = read_scene(stem)
    if scene is not None and (scene.dated or scene.episode is not None):
        return False
    title, _, season = folder_name(seasons_in_digits(without_group(stem)))
    after = _after_show(title, folders.title) if title and folders.title else None
    left = title if after is None else after
    if left and season_of_folder(left) is None:
        return False
    if folders.season or folders.season_name:
        return bool(title or season)
    short = minutes is not None and minutes < _A_FILM
    return after is not None and short and not (folders.in_films or folders.holds)


# "Quiet Hours 101 - Episode 1": what TMDB calls an episode it has no title for.
_UNNAMED = re.compile(r"(?:episode|ep)\.?\s*\d{1,4}", re.IGNORECASE)
_NUMBER_AND_UNNAMED = re.compile(
    rf"(?<!\d)(?P<number>\d{{1,4}})(?P<own>\s*[-–]\s*(?:{_UNNAMED.pattern}))\s*$", re.IGNORECASE
)


def _without_a_number_for_a_title(stem: str, folders: Folders) -> tuple[str, str | None]:
    """A name without the title it ends with that's only a number ("Episode 1"), where the number
    before it is the episode's, and that title: "Quiet Hours 101 - Episode 1", and in a season's
    folder "Quiet Hours - 02 - Episode 2". There the season's own number may come first ("Season
    2\\Quiet Hours - 02 - Episode 5"), and anywhere the show's ("Paper Kites 2 - Episode 5"):
    what else tells is in the show's other files (`told_apart` in identify.py)."""
    found = _NUMBER_AND_UNNAMED.search(stem)
    if found is None:
        return stem, None
    said, named = int(found["number"]), found["own"].strip(" -–")
    if folders.title and _after_show(stem[: found.end("number")], folders.title) == "":
        return stem, None
    seasons = said == folders.season and not named.endswith(found["number"].lstrip("0"))
    counted = len(found["number"]) > 2 and not _A_YEAR.fullmatch(found["number"])
    if counted or ((folders.season or folders.season_name) and not seasons):
        return stem[: found.start("own")], named
    return stem, None


def _clean_title(title: str | None, drop: set[str] | frozenset[str]) -> str | None:
    """Removes trailing words that describe the file rather than name the show."""
    if title is None:
        return None
    words = title.split()
    dropped = False
    while words and words[-1].strip(" -:").casefold() in drop:
        words.pop()
        dropped = True
    if dropped and words and words[-1].casefold() == "the":
        words.pop()  # "Glass Orchard - The Movie": the article goes with the word it named
    cleaned = " ".join(words).strip(" -:")
    return cleaned or None


def _release_words(found: _Found) -> set[str]:
    """The words anitopy reads as the release's ("Batch", "Final"), which don't name the show.
    Not "End": anitopy reads it so wherever it is, and titles end with it ("Tides of the End")."""
    return {value.casefold() for value in _all(found, "release_information")} - {"end"}


def _kind(types: set[str], season: int | None, episode: int | None) -> Kind:
    if types & _EXTRA_TYPES:
        return Kind.EXTRA
    if types & _SPECIAL_TYPES:
        return Kind.SPECIAL
    if types & _MOVIE_TYPES:
        return Kind.MOVIE  # and so is one kept with its show's specials
    if season == 0:
        return Kind.SPECIAL
    return Kind.MOVIE if episode is None else Kind.EPISODE


def _episode_title(title: str | None) -> str | None:
    if title is None or _CODEC_WORDS.search(title) or not without_release_words(title):
        return None  # scene names leave codec, source and group tags where the title would be
    return title


def _height(resolution: str | None) -> int | None:
    if resolution is None:
        return None
    if resolution.casefold() == "4k":
        return 2160
    if match := re.search(r"\d{3,4}x(\d{3,4})", resolution) or re.search(
        r"(\d{3,4})[pi]?$", resolution
    ):
        return int(match[1])
    return None


def _number(value: str | None) -> int | None:
    return int(value) if value is not None and value.isdecimal() else None


def _all(found: _Found, key: str) -> list[str]:
    value = found.get(key)
    if value is None:
        return []
    return [value] if isinstance(value, str) else value


def _first(found: _Found, key: str) -> str | None:
    values = _all(found, key)
    return values[0].strip() if values else None
