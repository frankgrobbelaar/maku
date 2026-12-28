"""Where a file sits in a TMDB show: numbered by season, counted straight through, a daily show's
by the day it aired, or a special by its name or the day a film of it came out."""

from collections.abc import Collection
from dataclasses import replace
from datetime import date
from pathlib import PureWindowsPath
from typing import cast

import pytest

from maku.core.catalog import Entry, Show, TitleKind, season_names, show, show_entry
from maku.core.identify import FileFacts
from maku.core.names import Kind, ParsedName, parse_name
from maku.core.placing import (
    How,
    Placement,
    as_numbered,
    counted_on,
    goes_on_from,
    in_season,
    numbered_through,
    place,
    run_on,
)
from tests.services import HARBOUR, MARKET_STREET, ORCHARD
from tests.tmdb_data import tv_details


def tmdb_show(details: dict[str, object]) -> Show:
    found = show(details)
    assert found is not None
    return found


def whole(details: dict[str, object]) -> Entry:
    """A TMDB show as the entry its files match: the whole of it, from its first episode."""
    entry = show_entry(details)
    assert entry is not None
    return entry


def film_of(name: str, start: date) -> Entry:
    """A special TMDB has as a film too: its names and the day it came out say which of the
    show's specials it is."""
    return Entry(
        id=0,
        title=name,
        titles=(name,),
        kind=TitleKind.MOVIE,
        episodes=1,
        minutes=None,
        start=start,
        end=None,
        airing=False,
        cover=None,
        related=(),
    )


# The Harbour Line: seasons of 8, 10 and 10 episodes, and a special.
LINE = tmdb_show(HARBOUR)

# Glass Orchard: two seasons, no specials.
ORCHARD_SHOW = tmdb_show(ORCHARD)

# Market Street: five seasons with names of their own, 82, 36, 41, 52 and 65 episodes.
MARKET = tmdb_show(MARKET_STREET)
MARKET_SEASONS = season_names(MARKET_STREET)

# Coldwater Bay with its specials in season 0: the first aired the day the show began, the
# second on 26 June 2016, the third years on.
COLDWATER_DETAILS = tv_details(
    5103,
    "Coldwater Bay",
    (12,),
    first_aired=date(2016, 1, 10),
    specials=3,
    special_dates=(date(2016, 1, 10), date(2016, 6, 26), date(2022, 12, 21)),
)
COLDWATER = tmdb_show(COLDWATER_DETAILS)
SUMMER_SPECIAL = film_of("Coldwater Bay: Summer Special", date(2016, 6, 26))


def placed(path: str, where: Show, entry: Entry | None = None) -> Placement | None:
    return place(parse_name(PureWindowsPath(path)), where, entry)


def test_a_number_counted_straight_through_finds_its_season():
    # 8 + 10 = 18 episodes in seasons 1 and 2: episode 20 is season 3's second.
    assert placed(r"D:\Videos\The Harbour Line\The Harbour Line - 020.mkv", LINE) == Placement(
        3, 2, None, How.STRAIGHT
    )
    assert placed(r"D:\Videos\[Group] Harbour Line - 001 [480p].mkv", LINE) == Placement(
        1, 1, None, How.STRAIGHT
    )
    assert placed(r"D:\Videos\The Harbour Line\The Harbour Line - 028.mkv", LINE) == Placement(
        3, 10, None, How.STRAIGHT
    )


def test_a_number_past_the_last_episode_isnt_placed():
    assert placed(r"D:\Videos\The Harbour Line\The Harbour Line - 029.mkv", LINE) is None


def test_a_season_and_episode_are_taken_as_they_are():
    assert placed(r"D:\Videos\The Harbour Line - S02E05 - Title.mkv", LINE) == Placement(
        2, 5, None, How.NUMBERED
    )
    assert placed(r"D:\Videos\The Harbour Line\Season 02\05.mkv", LINE) == Placement(
        2, 5, None, How.NUMBERED
    )


def test_a_name_that_says_its_season_is_numbered_within_it():
    # "S3 - 21" is season 3's 21st, which TMDB doesn't list: it waits, rather than being taken
    # for the 21st counted through the show (season 3's third), as it might be a newer one.
    assert placed(r"D:\Videos\[Group] The Harbour Line S3 - 21 [720p].mkv", LINE) is None
    assert placed(r"D:\Videos\[Group] The Harbour Line S3 - 03 [720p].mkv", LINE) == Placement(
        3, 3, None, How.NUMBERED
    )


# The Harbour Line as TMDB listed it before its third season's fifth episode: four so far.
AIRING = tmdb_show(
    tv_details(
        4101,
        "The Harbour Line",
        (8, 10, 4),
        first_aired=date(2019, 3, 4),
        status="Returning Series",
        aired={(2, 1): date(2021, 4, 5), (3, 1): date(2026, 9, 14)},
    )
)


def test_an_episode_its_season_doesnt_list_yet_isnt_counted_from_the_first_season():
    # The fifth of season 3 isn't the show's fifth, season 1's: it waits for TMDB to list it.
    assert placed(r"D:\Videos\The.Harbour.Line.S03E05.1080p.WEB-DL-GRP.mkv", AIRING) is None
    assert placed(r"D:\Videos\The.Harbour.Line.S04E01.1080p.WEB-DL-GRP.mkv", AIRING) is None
    # Nor in its season's folder: counted through the show, it never lands before that season.
    assert placed(r"D:\Videos\The Harbour Line\Season 03\05.mkv", AIRING) is None


def test_a_releases_one_folder_of_every_season_counts_straight_through():
    found = placed(r"D:\Videos\The Harbour Line\Season 1\The Harbour Line - 020.mkv", LINE)

    assert found == Placement(3, 2, None, How.STRAIGHT)


def test_a_shows_own_entry_doesnt_shift_its_numbers():
    show_itself = whole(HARBOUR)  # starts with the show's first episode

    found = placed(r"D:\Videos\The Harbour Line\The Harbour Line - S02E05.mkv", LINE, show_itself)

    assert found == Placement(2, 5, None, How.NUMBERED)


def test_a_first_episode_tmdb_gives_no_date_shifts_nothing():
    # TMDB has no day for Glass Orchard's first episode, and its second aired the day it began.
    details = tv_details(
        4102,
        "Glass Orchard",
        (12,),
        first_aired=date(2012, 1, 10),
        aired={(1, 2): date(2012, 1, 10)},
    )
    season = cast("dict[str, list[dict[str, object]]]", details["season/1"])
    season["episodes"][0]["air_date"] = None
    orchard, entry = tmdb_show(details), whole(details)

    assert placed(r"D:\Videos\Glass.Orchard.S01E01.mkv", orchard, entry) == Placement(
        1, 1, None, How.NUMBERED
    )
    assert placed(r"D:\Videos\Glass Orchard\Glass Orchard - 05.mkv", orchard, entry) == Placement(
        1, 5, None, How.STRAIGHT
    )


def aired_on(day: date) -> ParsedName:
    """A daily show's file, named by the day its episode aired ("The.Harbour.Line.2021.04.12")."""
    return ParsedName(Kind.EPISODE, title="The Harbour Line", aired=day)


def test_a_daily_shows_episode_goes_by_the_day_it_aired():
    # Season 2 aired weekly from 5 April 2021: its second on the 12th.
    assert place(aired_on(date(2021, 4, 12)), LINE) == Placement(2, 2, None, How.BY_DATE)


def test_a_day_no_episode_aired_is_the_special_of_that_day():
    # The Christmas special aired on 24 December 2021, between two seasons.
    assert place(aired_on(date(2021, 12, 24)), LINE) == Placement(0, 1, None, How.BY_DATE)


def test_a_day_no_episode_or_two_aired_places_nothing():
    double_bill = tmdb_show(
        tv_details(
            4101,
            "The Harbour Line",
            (8,),
            first_aired=date(2019, 3, 4),
            aired={(1, 2): date(2019, 3, 4)},  # its first two aired the same night
        )
    )

    assert place(aired_on(date(2021, 4, 13)), LINE) is None
    assert place(aired_on(date(2019, 3, 4)), double_bill) is None


def test_two_episodes_in_one_file_stay_in_one_season():
    assert placed(r"D:\Videos\The Harbour Line - 001-002.mkv", LINE) == Placement(
        1, 1, 2, How.STRAIGHT
    )
    # 8 and 9 straddle seasons 1 and 2: only the first is placed.
    assert placed(r"D:\Videos\The Harbour Line - 008-009.mkv", LINE) == Placement(
        1, 8, None, How.STRAIGHT
    )


def test_a_special_goes_to_season_zero_by_the_date_it_first_aired():
    found = placed(
        r"D:\Videos\Coldwater Bay\Coldwater Bay - Special.mkv", COLDWATER, SUMMER_SPECIAL
    )

    assert found == Placement(0, 2, None, How.BY_DATE)


def test_a_special_already_numbered_keeps_its_number():
    found = placed(r"D:\Videos\Coldwater Bay\Specials\Coldwater Bay - 03.mkv", COLDWATER)

    assert found == Placement(0, 3, None, How.NUMBERED)


def test_a_special_maku_cant_date_or_number_isnt_placed():
    assert placed(r"D:\Videos\Coldwater Bay\Coldwater Bay - Special.mkv", COLDWATER) is None
    assert placed(r"D:\Videos\Glass Orchard\Specials\Glass Orchard - 01.mkv", ORCHARD_SHOW) is None


def test_films_and_extras_arent_episodes():
    assert placed(r"D:\Videos\Coldwater Bay - The Movie (2019).mkv", COLDWATER) is None
    extra = r"D:\Videos\Coldwater Bay\Extras\Opening Titles (Creditless).mkv"
    assert placed(extra, COLDWATER) is None


def test_a_special_with_its_code_keeps_its_number_whatever_its_entry():
    # The film came out on 26 June 2016, TMDB's S00E02; the file says S00E03.
    found = placed(
        "D:/Videos/Coldwater Bay (2016)/Specials/Coldwater Bay (2016) - S00E03.mkv",
        COLDWATER,
        SUMMER_SPECIAL,
    )

    assert found == Placement(0, 3, None, How.NUMBERED)


def test_a_series_says_nothing_about_which_special_a_file_is():
    series = whole(COLDWATER_DETAILS)  # first aired 10 January 2016, the day TMDB's S00E01 did

    assert placed("D:/Videos/Coldwater Bay/Coldwater Bay - Special.mkv", COLDWATER, series) is None


# Coldwater Bay with six of its specials, named as TMDB names them.
NAMED_DETAILS = tv_details(
    5103,
    "Coldwater Bay",
    (12,),
    first_aired=date(2016, 1, 10),
    specials=6,
    special_dates=[
        date(2016, 10, 17),
        date(2017, 7, 17),
        date(2018, 2, 24),
        date(2017, 8, 6),
        date(2017, 8, 7),
        date(2021, 12, 17),
    ],
    titles={
        (0, 1): "Marta - The Keeper of the Light",
        (0, 2): "Summer Holiday Special",
        (0, 3): "The Last Ferry",
        (0, 4): "Night of the Long Storm (1)",
        (0, 5): "Night of the Long Storm (2)",
        (0, 6): "Episode of Marta",
    },
)
NAMED = tmdb_show(NAMED_DETAILS)
SPECIALS = r"D:\Videos\COLDWATER BAY (2016-2022) - The COMPLETE Series\3. TV Specials (2016-2022)"


@pytest.mark.parametrize(
    ("name", "number"),
    [
        ("Coldwater Bay - Special 01 - Marta, The Keeper of the Light (2016 BluRay).mkv", 1),
        ("Coldwater Bay - Special 02a - Summer Holiday aka Series Overview (2017).mkv", 2),
        ("Coldwater Bay - Special 06 - The Last Ferry (2018 BluRay).mkv", 3),
        ("Coldwater Bay - Special 07a - Night of the Long Storm, Part 1 of 2 (2017).mkv", 4),
        ("Coldwater Bay - Special 07b - Night of the Long Storm, Part 2 of 2 (2017).mkv", 5),
        ("Coldwater Bay - Special 08 - The Episode of Marta (2021 - 1080p ENG Audio).mkv", 6),
    ],
)
def test_a_special_goes_by_its_own_name_among_the_shows_specials(name: str, number: int):
    found = placed(rf"{SPECIALS}\{name}", NAMED, whole(NAMED_DETAILS))

    assert found == Placement(0, number, None, How.BY_NAME)


@pytest.mark.parametrize(
    "name",
    [
        "Coldwater Bay - Special 02b - Summer Holiday COMMERCIALS (2017).mkv",
        "Coldwater Bay - Special 05 (Reunion) - A Keeper's Legacy (2016 DVDRip).mkv",
    ],
)
def test_a_special_whose_name_fits_none_of_the_shows_well_isnt_placed(name: str):
    assert placed(rf"{SPECIALS}\{name}", NAMED, whole(NAMED_DETAILS)) is None


def test_a_film_of_a_special_goes_by_its_names_among_the_shows():
    names = ("Coldwater Bay: Gather Round! Marta's World", "La Baie Froide : Le Monde de Marta")
    show_ = tmdb_show(
        tv_details(
            5103,
            "Coldwater Bay",
            (12,),
            first_aired=date(2016, 1, 10),
            specials=3,
            titles={
                (0, 1): "Marta",
                (0, 2): "Summer Holiday Special",
                (0, 3): "Gather Round Marta World",
            },
        )
    )

    marta = replace(film_of(names[0], date(2024, 5, 1)), titles=names)
    another = film_of("Coldwater Bay: Something Else", date(2024, 5, 1))

    assert place(ParsedName(Kind.SPECIAL), show_, marta) == Placement(0, 3, None, How.BY_NAME)
    assert place(ParsedName(Kind.SPECIAL), show_, another) is None


def test_a_one_off_special_is_the_one_from_its_day_whatever_the_release_numbers_it():
    legacy = film_of("Coldwater Bay: A Keeper's Legacy", date(2016, 6, 26))

    found = placed(
        rf"{SPECIALS}\Coldwater Bay - Special 05 (Reunion) - A Keeper's Legacy.mkv",
        COLDWATER,
        legacy,
    )

    assert found == Placement(0, 2, None, How.BY_DATE)


def test_a_film_of_a_special_may_have_come_out_a_day_from_it():
    a_day_out = film_of("Coldwater Bay: A Keeper's Legacy", date(2016, 6, 27))
    weeks_out = film_of("Coldwater Bay: A Keeper's Legacy", date(2016, 7, 10))

    assert place(ParsedName(Kind.SPECIAL), COLDWATER, a_day_out) == Placement(
        0, 2, None, How.BY_DATE
    )
    assert place(ParsedName(Kind.SPECIAL), COLDWATER, weeks_out) is None


# Quiet Hours with a story of its specials in three parts, two of one name, and one whole.
CROSSINGS = tmdb_show(
    tv_details(
        4103,
        "Quiet Hours",
        (6,),
        first_aired=date(2015, 9, 1),
        specials=6,
        special_dates=(
            date(2017, 12, 30),
            date(2017, 12, 30),
            date(2017, 12, 30),
            date(2018, 10, 3),
            date(2019, 11, 6),
            date(2016, 12, 30),
        ),
        titles={
            (0, 1): "The Long Crossing (1)",
            (0, 2): "The Long Crossing (2)",
            (0, 3): "The Long Crossing (3)",
            (0, 4): "Night Shift Special I",
            (0, 5): "Night Shift Special II",
            (0, 6): "The Night Train",
        },
        minutes=30,
    )
)


@pytest.mark.parametrize(
    ("name", "first", "last"),
    [
        ("S00E04-E05", 4, 5),
        ("S00E04-E09", 4, None),  # past the list's last: as far as it's sure
        ("S00E06", 6, None),
    ],
)
def test_several_specials_in_one_file_are_all_of_them(name: str, first: int, last: int | None):
    found = placed(rf"D:\Videos\Quiet Hours\Specials\Quiet Hours - {name}.mkv", CROSSINGS)

    assert found == Placement(0, first, last, How.NUMBERED)


@pytest.mark.parametrize(
    ("name", "minutes", "expected"),
    [
        ("Quiet Hours - The Long Crossing", 90, (1, 3)),  # all of it
        ("Quiet Hours - The Long Crossing", 31, None),  # one of its parts, which it doesn't say
        ("Quiet Hours - The Long Crossing", None, (1, 3)),
        ("Quiet Hours - The Long Crossing - Part 2", 30, (2, None)),
        ("Quiet Hours - The Long Crossing CD3", 30, (3, None)),
        ("Quiet Hours - The Long Crossing - Part 4", 30, None),
    ],
)
def test_a_story_the_list_has_in_parts_is_the_part_or_all_of_them(
    name: str, minutes: float | None, expected: tuple[int, int | None] | None
):
    crossing = film_of("Quiet Hours: The Long Crossing", date(2017, 12, 30))
    parsed = parse_name(PureWindowsPath(rf"D:\Videos\Quiet Hours\Specials\{name}.mkv"))

    found = place(replace(parsed, kind=Kind.SPECIAL), CROSSINGS, crossing, minutes)

    assert (found and (found.episode, found.last)) == expected


# Ember Court's first three seasons as TMDB has them, for a release's own pack.
EMBER = tmdb_show(tv_details(5105, "Ember Court", (13, 25, 25), first_aired=date(2016, 4, 3)))
EMBER_PACK = r"F:\Videos\[Group] La Cour des Braises (Ember Court)"


def ember(season: int, *numbers: int, named: str = "{n:02}") -> list[FileFacts]:
    """The pack's files in its "Season 0N" folder, each with its number as its id."""
    folder = rf"{EMBER_PACK}\[Group] Ember Court Season 0{season}"
    files: list[FileFacts] = []
    for n in numbers:
        file = PureWindowsPath(rf"{folder}\[Group] Ember Court - {named.format(n=n)}.mkv")
        files.append(FileFacts(n, file, parse_name(file), 45.0))
    return files


def test_a_season_folder_numbered_straight_through_the_show_goes_by_its_numbers():
    # Season 02 holds episodes 14 to 38: the show's 14th is its season 2's first.
    files = ember(2, *range(14, 39))

    straight = numbered_through(files, EMBER)

    assert straight == set(range(14, 39))
    first, last = (place(replace(files[i].parsed, folder_season=None), EMBER) for i in (0, -1))
    assert (first, last) == (
        Placement(2, 1, None, How.STRAIGHT),
        Placement(2, 25, None, How.STRAIGHT),
    )


def test_a_season_folder_numbered_from_one_keeps_its_season():
    assert numbered_through(ember(2, *range(1, 26)), EMBER) == set()
    assert numbered_through(ember(1, *range(1, 14)), EMBER) == set()  # the same either way


def test_a_season_folder_missing_its_first_file_still_counts_straight_through():
    # 15 to 38: past season 1's 13, and on past season 2's own 25.
    assert numbered_through(ember(2, *range(15, 39)), EMBER) == set(range(15, 39))


@pytest.mark.parametrize("first", [14, 15])
def test_a_season_folder_whose_numbers_could_be_either_keeps_its_season(first: int):
    # 14 to 25 are season 2's own numbers as well: nothing says they count straight through.
    assert numbered_through(ember(2, *range(first, 26)), EMBER) == set()


def test_a_releases_other_seasons_tell_how_it_numbers_one_that_could_be_either():
    files = [*ember(2, *range(14, 21)), *ember(3, *range(39, 46))]

    assert numbered_through(files, EMBER) == {*range(14, 21), *range(39, 46)}


def test_each_folder_tells_its_own_numbering():
    files = [*ember(2, *range(14, 39)), *ember(3, *range(1, 26))]

    assert numbered_through(files, EMBER) == set(range(14, 39))


def test_a_name_that_says_its_season_goes_by_it():
    files = ember(2, *range(14, 26), named="S02E{n:02}")

    assert numbered_through(files, EMBER) == set()


@pytest.mark.parametrize(
    ("path", "minutes", "where"),
    [
        (r"D:\Videos\Market Street\Market Street - 02.mkv", 81, None),  # a film's length
        (r"D:\Videos\Market Street\Market Street - 02.mkv", 24, (1, 2)),
        (r"D:\Videos\Market Street\Market Street - 02.mkv", 48, (1, 2)),  # of double length
        (r"D:\Videos\Market Street\Market Street - 02.mkv", None, (1, 2)),
        (r"D:\Videos\Market Street\Market Street - 01-04.mkv", 96, (1, 1)),  # four of them
        (r"D:\Videos\Market Street\Market Street - S01E02.mkv", 81, (1, 2)),  # its code says so
        (r"D:\Videos\Market Street\Season 1\02.mkv", 81, (1, 2)),  # and its folder
    ],
)
def test_a_number_alone_makes_no_episode_of_a_file_as_long_as_a_film(
    path: str, minutes: float | None, where: tuple[int, int] | None
):
    found = place(parse_name(PureWindowsPath(path)), MARKET, None, minutes)

    assert (found and (found.season, found.episode)) == where


def test_an_episode_listed_as_long_as_a_film_can_be_one():
    long = tuple(replace(e, minutes=70 if e.number == 1 else 24) for e in COLDWATER.episodes)
    coast = replace(COLDWATER, episodes=long)

    first = place(parse_name(PureWindowsPath(r"D:\Videos\Coldwater Bay - 01.mkv")), coast, None, 70)
    second = place(
        parse_name(PureWindowsPath(r"D:\Videos\Coldwater Bay - 02.mkv")), coast, None, 70
    )

    assert (first is not None, second) == (True, None)


def given(path: str, season: int) -> Placement | None:
    """Where a file goes in The Harbour Line when the owner says which season it is."""
    return in_season(parse_name(PureWindowsPath(path)), LINE, season)


def test_the_season_the_owner_gives_holds_the_episode_by_its_number():
    assert given(r"D:\Videos\Downloads\[subs] ep08 final.mkv", 2) == Placement(
        2, 8, None, How.NUMBERED
    )
    # Whatever season its name gave: the owner's word is the one that counts.
    assert given(r"D:\Videos\The Harbour Line - S01E08.mkv", 2) == Placement(
        2, 8, None, How.NUMBERED
    )


def test_a_number_counted_through_the_show_goes_where_it_lands_in_the_season_given():
    # Season 1 holds 8: the show's 15th episode is season 2's seventh.
    assert given(r"D:\Videos\The Harbour Line - 015.mkv", 2) == Placement(2, 7, None, How.STRAIGHT)


def test_an_episode_the_season_given_doesnt_hold_isnt_placed():
    assert given(r"D:\Videos\The Harbour Line - 012.mkv", 3) is None  # season 2's fourth
    assert given(r"D:\Videos\The Harbour Line - 05.mkv", 4) is None  # three seasons
    assert given(r"D:\Videos\Burnt\HARBOUR_DISC1\VIDEO_TS\VTS_01_1.VOB", 2) is None


def test_two_episodes_in_one_file_stay_in_the_season_given():
    assert given(r"D:\Videos\The Harbour Line - 08-09.mkv", 2) == Placement(2, 8, 9, How.NUMBERED)
    # Season 2 holds 10 episodes: the second isn't in it.
    assert given(r"D:\Videos\The Harbour Line - 10-11.mkv", 2) == Placement(
        2, 10, None, How.NUMBERED
    )


@pytest.mark.parametrize(
    ("numbers", "season", "goes_on"),
    [
        (range(1, 159), 3, True),  # seasons 3, 4 and 5, of 41, 52 and 65, as one series
        ([38, 60], 3, True),  # a few of those
        (range(1, 42), 3, False),  # the season's own
        (range(1, 44), 3, False),  # lists differ by an episode or two
        ([55, 60], 3, False),  # nothing says from where they count
        (range(1, 160), 3, False),  # more than the show has from there
        (range(119, 200), 3, False),  # the show's own count
        (range(80, 130), 2, False),  # and a release's, three behind it
        (range(1, 100), 1, False),  # from its first season that's the show's count
    ],
)
def test_numbers_that_go_on_from_a_seasons_first_into_the_next(
    numbers: Collection[int], season: int, *, goes_on: bool
):
    assert goes_on_from(numbers, MARKET, season) is goes_on


def test_an_episode_whose_number_goes_on_from_its_seasons_first():
    def at(name: str) -> Placement | None:
        parsed = parse_name(PureWindowsPath(rf"D:\Videos\Market Street\Northern\{name}.mkv"))
        return place(replace(parsed, folder_season=3, goes_on=True), MARKET)

    assert at("41") == Placement(3, 41, None, How.STRAIGHT)
    assert at("42") == Placement(4, 1, None, How.STRAIGHT)
    assert at("94-95") == Placement(5, 1, 2, How.STRAIGHT)
    assert at("159") is None


def test_files_the_owner_says_are_of_a_season_are_read_one_way():
    def at(number: int, *others: int) -> Placement | None:
        path = PureWindowsPath(rf"D:\Videos\Market Street\Northern\{number}.mkv")
        return in_season(parse_name(path), MARKET, 3, {number, *others})

    assert at(119) == Placement(3, 1, None, How.STRAIGHT)  # counted through the show
    assert at(119, 1, 158) == Placement(5, 26, None, How.STRAIGHT)  # from its first on
    assert at(41, 1, 159) == Placement(3, 41, None, How.NUMBERED)
    assert at(159, 1, 41) is None  # more than there are from there on, and no copy of its 41st


def in_folder(folder: str, *numbers: int, name: str = "{n}") -> list[FileFacts]:
    """Files of Market Street in one folder, each with its number as its id."""
    paths = [(n, PureWindowsPath(rf"D:\Videos\{folder}\{name.format(n=n)}.avi")) for n in numbers]
    return [FileFacts(n, path, parse_name(path), 24.0) for n, path in paths]


def test_a_season_folders_numbers_can_give_the_season_too():
    read = as_numbered(in_folder(r"Market Street\Season 2", 201, 202, 236), MARKET)

    found = {n: place(parsed, MARKET) for n, parsed in read.items()}
    assert found == {
        201: Placement(2, 1, None, How.NUMBERED),
        202: Placement(2, 2, None, How.NUMBERED),
        236: Placement(2, 36, None, How.NUMBERED),
    }


@pytest.mark.parametrize(
    "numbers",
    [
        (201, 237),  # its season 2 has 36
        (99, 100, 201),  # numbered on through a pack of every season
    ],
)
def test_numbers_that_dont_all_fit_the_season_are_no_season_and_episode_in_one(
    numbers: tuple[int, ...],
):
    read = as_numbered(in_folder(r"Market Street\Season 2", *numbers), MARKET)

    assert all(parsed.season is None for parsed in read.values())


def test_a_season_whose_own_episodes_are_past_a_hundred_counts_through_the_show():
    # Season 3 holds the show's 119th to 159th.
    read = as_numbered(in_folder(r"Market Street\Season 3", *range(119, 160)), MARKET)

    assert place(read[119], MARKET) == Placement(3, 1, None, How.STRAIGHT)


def test_without_a_seasons_folder_the_numbers_of_several_seasons_tell():
    name = "Market Street {n}"
    several = in_folder("Market Street", 101, 102, 103, 201, 202, 203, name=name)
    two = in_folder("Market Street", 101, 201, name=name)

    read = as_numbered(several, MARKET)

    assert place(read[203], MARKET) == Placement(2, 3, None, How.NUMBERED)
    assert as_numbered(two, MARKET) == {}  # they may be the show's 101st and 201st


def test_a_number_far_past_the_shows_last_gives_its_season_too():
    def at(number: int) -> Placement | None:
        [file] = in_folder("Downloads", number, name="glass.orchard.{n}.hdtv.xvid-lol")
        return place(as_numbered([file], ORCHARD_SHOW).get(number, file.parsed), ORCHARD_SHOW)

    assert at(205) == Placement(2, 5, None, How.NUMBERED)
    assert at(214) is None  # its season 2 has 13
    assert at(26) is None  # it has 25


def parts(*folders: tuple[str, range]) -> dict[int, FileFacts]:
    """Files of a show in folders of its parts, by the number they're given here."""
    paths = [
        PureWindowsPath(rf"D:\Videos\Market Street\{folder}\{n:02} - Title.mkv")
        for folder, numbers in folders
        for n in numbers
    ]
    return {at: FileFacts(at, path, parse_name(path), 24.0) for at, path in enumerate(paths)}


@pytest.mark.parametrize(
    "folders",
    [
        [("Southside", range(1, 83)), ("Outer Isles", range(83, 119))],
        [("Southside", range(1, 13)), ("Eastside", range(13, 25))],  # each on from the one before
        [("Southside", range(1, 4)), ("Eastside", range(277, 280))],
        [("Northern", range(125, 127))],  # its seasons' episodes, and more than they are
        [("Eastside", range(277, 280))],  # past as many as most parts have
    ],
)
def test_parts_whose_numbers_count_through_the_show(folders: list[tuple[str, range]]):
    files = parts(*folders)

    assert counted_on(files.values(), MARKET, MARKET_SEASONS) == set(files)


@pytest.mark.parametrize(
    "folders",
    [
        [("Southside", range(1, 4)), ("Northern", range(1, 4))],
        [("Northern", range(5, 6))],  # a few of a part's say as little as all of them
        [("Southside", range(1, 4)), ("Eastside", range(5, 9))],
        [("Northern", range(60, 62))],  # its two seasons' sixtieth: the show's is First Light's
        [("Northern", range(1, 159))],  # three seasons, and it's called as two of them
    ],
)
def test_parts_whose_numbers_may_count_from_one_dont(folders: list[tuple[str, range]]):
    files = parts(*folders)

    assert counted_on(files.values(), MARKET, MARKET_SEASONS) == set()


def test_the_first_part_in_a_list_counts_from_the_shows_first():
    files = parts(("01 - Southside", range(1, 3)), ("02 - Northern", range(1, 3)))

    assert counted_on(files.values(), MARKET, MARKET_SEASONS) == {0, 1}


def test_a_show_of_one_season_is_counted_through_when_its_parts_numbers_are_apart():
    files = parts(("The Beginning", range(1, 4)), ("The End", range(10, 12)))

    assert counted_on(files.values(), COLDWATER, {}) == set(files)


def test_folders_whose_numbers_run_on_from_one_to_the_next():
    on = parts(("Southside", range(1, 5)), ("Eastside", range(5, 9)))
    again = parts(("Southside", range(1, 5)), ("Eastside", range(1, 5)))

    assert run_on(on.values()) == set(on)
    assert run_on(again.values()) == set()


@pytest.mark.parametrize(("year", "at"), [(2015, 1), (2017, None)])
def test_a_shows_only_special_is_one_of_its_year(year: int, at: int | None):
    show_ = tmdb_show(
        tv_details(
            4103,
            "Quiet Hours",
            (6,),
            first_aired=date(2015, 9, 1),
            specials=1,
            special_dates=[date(2015, 12, 24)],
        )
    )

    found = placed(rf"D:\Videos\Quiet Hours\Specials\{year}.mkv", show_)

    assert found == (Placement(0, at, None, How.NUMBERED) if at else None)


@pytest.mark.parametrize("name", ["Commentary 2", "Credits 02", "Christmas Special 2"])
def test_a_number_that_ends_a_specials_own_name_isnt_the_shows(name: str):
    assert placed(rf"D:\Videos\Coldwater Bay\Specials\{name}.mkv", COLDWATER) is None


@pytest.mark.parametrize(
    "name", ["The Bay Patrol Special 2", "The Bay Patrol 2", "Special 2", "02"]
)
def test_one_after_any_of_the_shows_names_is(name: str):
    entry = replace(whole(COLDWATER_DETAILS), titles=("Coldwater Bay", "The Bay Patrol"))

    found = placed(rf"D:\Videos\Coldwater Bay\Specials\{name}.mkv", COLDWATER, entry)

    assert found == Placement(0, 2, None, How.NUMBERED)
