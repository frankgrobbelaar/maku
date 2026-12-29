"""Which series or film a file is: grouping files, and scoring TMDB's shows and films."""

from dataclasses import replace
from datetime import date
from pathlib import PureWindowsPath

import pytest

from maku.core.catalog import Entry, film_entry, show_entry
from maku.core.identify import (
    SURE,
    FileFacts,
    Group,
    Guess,
    a_part_of,
    as_a_shows,
    as_season,
    by_its_folder,
    films_of,
    gives_both,
    group_files,
    guesses,
    merged,
    of_shows,
    respelled,
    searches,
    season_words,
    similarity,
    spelled_out,
    sure_of,
)
from maku.core.names import Kind, ParsedName, parse_name
from tests.services import (
    ASCENT,
    HARBOUR,
    HARBOUR_1985,
    LANTERN,
    MARKET_FILMS,
    ORCHARD,
    QUIET,
    STARFALL,
    STARFALL_II,
)
from tests.tmdb_data import movie_details, tv_details


def show(details: dict[str, object]) -> Entry:
    entry = show_entry(details)
    assert entry is not None
    return entry


def film(details: dict[str, object]) -> Entry:
    entry = film_entry(details)
    assert entry is not None
    return entry


def facts(path: str, minutes: float | None = 45.0, number: int = 0) -> FileFacts:
    where = PureWindowsPath(path)
    return FileFacts(number, where, parse_name(where), minutes)


def test_files_named_alike_are_looked_up_together():
    found = group_files(
        [
            facts(r"D:\Videos\Glass Orchard\Glass Orchard - S01E01.mkv", number=1),
            facts(r"D:\Videos\Downloads\Glass.Orchard.S01E02.720p.HDTV.x264-GRP.mkv", number=2),
            facts(r"D:\Videos\Downloads\The.Harbour.Line.S02E05.1080p.WEB-DL-GRP.mkv", number=3),
        ]
    )

    assert [(g.query, [f.id for f in g.files]) for g in found] == [
        ("Glass Orchard", [1, 2]),
        ("The Harbour Line", [3]),
    ]


def test_a_bare_episode_takes_its_show_from_the_folder():
    [group] = group_files([facts(r"D:\Videos\Quiet Hours (2015)\Season 01\05.mkv")])

    assert (group.query, group.year) == ("Quiet Hours", 2015)


def test_films_are_looked_up_apart_from_episodes():
    found = group_files(
        [
            facts(r"D:\Videos\Starfall\Starfall - S01E01.mkv"),
            facts(r"D:\Videos\Movies\Starfall (2008).mkv", minutes=118),
        ]
    )

    assert [(g.query, g.movie) for g in found] == [("Starfall", False), ("Starfall", True)]


def test_films_of_one_name_and_another_year_are_looked_up_apart():
    found = group_files(
        [
            facts(r"D:\Videos\Movies\Starfall (2008).mkv", minutes=118, number=1),
            facts(r"D:\Videos\Movies\Starfall.2027.2160p.WEB-DL-GRP.mkv", minutes=120, number=2),
            facts(r"D:\Videos\Movies\Starfall (2008) CD2.mkv", minutes=60, number=3),
        ]
    )

    assert [(g.query, g.year, [f.id for f in g.files]) for g in found] == [
        ("Starfall", 2008, [1, 3]),
        ("Starfall", 2027, [2]),
    ]


def test_a_series_and_its_remake_are_looked_up_apart_by_their_years():
    found = group_files(
        [
            facts(
                r"D:\Videos\Downloads\The.Harbour.Line.1985.S01E01.DVDRip.x264-GRP.mkv", number=1
            ),
            facts(
                r"D:\Videos\Downloads\The.Harbour.Line.2019.S01E01.1080p.WEB-DL-GRP.mkv", number=2
            ),
            facts(r"D:\Videos\TV\The Harbour Line (2019)\Season 01\02.mkv", number=3),
        ]
    )

    assert [(g.query, g.year, [f.id for f in g.files]) for g in found] == [
        ("The Harbour Line", 1985, [1]),
        ("The Harbour Line", 2019, [2, 3]),
    ]


def test_a_series_files_without_a_year_go_with_the_one_year_the_others_give():
    found = group_files(
        [
            facts(r"D:\Videos\TV\The Harbour Line (2019)\Season 01\01.mkv", number=1),
            facts(r"D:\Videos\Downloads\The.Harbour.Line.S02E03.1080p.WEB-DL-GRP.mkv", number=2),
        ]
    )

    assert [(g.query, g.year, [f.id for f in g.files]) for g in found] == [
        ("The Harbour Line", 2019, [1, 2])
    ]


def test_a_series_files_without_a_year_beside_two_years_of_it_are_looked_up_alone():
    found = group_files(
        [
            facts(
                r"D:\Videos\Downloads\The.Harbour.Line.1985.S01E01.DVDRip.x264-GRP.mkv", number=1
            ),
            facts(
                r"D:\Videos\Downloads\The.Harbour.Line.2019.S01E01.1080p.WEB-DL-GRP.mkv", number=2
            ),
            facts(r"D:\Videos\Downloads\The.Harbour.Line.S01E02.HDTV.x264-GRP.mkv", number=3),
        ]
    )

    assert [(g.year, [f.id for f in g.files]) for g in found] == [
        (None, [3]),
        (1985, [1]),
        (2019, [2]),
    ]


def test_files_whose_names_give_tmdbs_id_are_looked_up_apart_by_it():
    path = PureWindowsPath(r"D:\Videos\Movies\Northern Lights {tmdb-7206}.mkv")
    named = FileFacts(1, path, ParsedName(Kind.MOVIE, title="Northern Lights", tmdb_id=7206), 98)

    found = group_files([named, facts(r"D:\Videos\Movies\Northern Lights.mkv", 98, number=2)])

    assert [(g.query, g.tmdb_id, [f.id for f in g.files]) for g in found] == [
        ("Northern Lights", None, [2]),
        ("Northern Lights", 7206, [1]),
    ]


def test_extras_and_dvd_files_arent_looked_up():
    found = group_files(
        [
            facts(r"D:\Videos\Movies\Starfall (2008)\Sample\starfall-sample.mkv"),
            facts(r"D:\Videos\Burnt\VIDEO_TS\VTS_02_1.VOB"),
        ]
    )

    assert found == []


def test_a_show_with_its_name_and_episodes_is_sure():
    [group] = group_files(
        [facts(rf"D:\Videos\Glass Orchard (2012)\Glass Orchard - {n:03}.mkv") for n in (1, 25)]
    )

    best = guesses(group, [show(ORCHARD), show(HARBOUR)])[0]

    assert best.entry.title == "Glass Orchard"
    assert best.confidence >= SURE
    assert best.reasons == (
        "Title matches",
        "2012 fits",
        "25 episodes fit",
        "45 min fits",
    )


def test_more_episodes_than_a_finished_show_has_count_against_it():
    [group] = group_files([facts(r"D:\Videos\Glass Orchard\Glass Orchard - 040.mkv")])

    best = guesses(group, [show(ORCHARD)])[0]

    assert "Only 25 episodes, files go up to 40" in best.reasons
    assert best.confidence < SURE


def test_a_film_file_matches_the_film_not_a_show_of_its_name():
    [group] = group_files([facts(r"D:\Videos\Movies\The Lantern Keeper (2016).mkv", minutes=104)])
    lantern_show = show(tv_details(5501, "The Lantern Keeper", (6,), first_aired=date(1998, 1, 4)))

    found = guesses(group, [lantern_show, film(LANTERN)])

    assert [guess.entry.id for guess in found] == [-7201]  # the show isn't worth offering
    assert found[0].confidence >= SURE
    assert found[0].reasons == (
        "Title matches",
        "2016 fits",
        "A film, like the file",
        "104 min fits",
    )


def test_an_episode_file_matches_the_show_not_a_film_of_its_name():
    [group] = group_files([facts(r"D:\Videos\Starfall\Starfall - S01E02.mkv")])
    starfall_show = show(tv_details(5502, "Starfall", (8,), first_aired=date(2019, 1, 6)))

    best = guesses(group, [film(STARFALL), starfall_show])[0]

    assert best.entry.id == 5502


def test_a_remake_loses_on_its_year():
    [group] = group_files([facts(r"D:\Videos\Movies\Starfall (2008).mkv", minutes=118)])
    remake = film(movie_details(7999, "Starfall", date(2027, 3, 1), 121))

    found = guesses(group, [remake, film(STARFALL)])

    assert found[0].entry.id == -7101
    assert "From 2027, not 2008" in found[1].reasons


def test_a_film_named_as_its_collections_first_is_the_first():
    [group] = group_files([facts(r"D:\Videos\Movies\Starfall.mkv", minutes=118)])

    found = guesses(group, [film(STARFALL), film(STARFALL_II), film(ASCENT)])

    assert (found[0].entry.id, found[0].confidence >= SURE) == (-7101, True)
    assert all(guess.confidence < SURE for guess in found[1:])


# Two films called Northern Lights: TMDB ranks the 2024 one first.
REMAKE = movie_details(7203, "Northern Lights", date(2024, 3, 1), 112)
OLDER = movie_details(7206, "Northern Lights", date(1987, 3, 6), 98)


def a_film(title: str, minutes: int = 118, year: int = 2008) -> Entry:
    return film(movie_details(7999, title, date(year, 5, 2), minutes))


@pytest.mark.parametrize(
    ("name", "title"),
    [
        ("Starfall 2", "Starfall II"),
        ("Starfall II", "Starfall 2"),
        ("Starfall Part 2", "Starfall: Part Two"),
        ("Starfall 2", "Starfall: Part Two"),
        ("Starfall Vol 2", "Starfall Vol. 2"),
        ("Starfall 1", "Starfall"),  # the first, as a shelf counts them
        ("Harbours 11", "Harbour's Eleven"),
        # A shelf's count before the film's own name.
        ("Starfall 3 The Keeper of the Long Night", "Starfall: The Keeper of the Long Night"),
    ],
)
def test_a_films_number_is_the_same_however_its_written(name: str, title: str):
    [group] = group_files([facts(rf"D:\Videos\Movies\{name}.mkv", minutes=118)])

    best = sure_of(group, guesses(group, [a_film(title)]))

    assert best is not None
    assert best.entry.title == title


@pytest.mark.parametrize(
    ("name", "title"),
    [
        ("Starfall 2", "Starfall 3"),
        ("The Keeper of the Harbour 3", "The Keeper of the Harbour"),
        ("The Keeper of the Harbour", "The Keeper of the Harbour 3"),
        ("Starfall - The Movie", "Starfall 3: The Movie"),
        ("Harbour City", "Harbour City 2049"),
    ],
)
def test_a_film_isnt_surely_another_of_its_series_by_its_number(name: str, title: str):
    [group] = group_files([facts(rf"D:\Videos\Movies\{name}.mkv", minutes=118)])

    ranked = guesses(group, [a_film(title)])

    assert sure_of(group, ranked) is None
    assert [guess.entry.title for guess in ranked] == [title]  # a guess for the owner still


def test_the_first_of_a_series_is_looked_for_without_its_number_too():
    [first] = group_files([facts(r"D:\Videos\Movies\Starfall 1.mkv", minutes=118)])
    [second] = group_files([facts(r"D:\Videos\Movies\Starfall 2.mkv", minutes=124)])

    assert searches(first) == ["Starfall 1", "Starfall"]
    assert searches(second) == ["Starfall 2", "Starfall II"]


def test_a_length_closer_to_a_films_own_fits_it_better():
    [group] = group_files([facts(r"D:\Videos\Movies\Northern Lights.mkv", minutes=98)])

    found = guesses(group, [film(REMAKE), film(OLDER)])

    assert [guess.entry.id for guess in found] == [-7206, -7203]
    assert "98 min fits" in found[0].reasons
    assert "98 min, not 112" in found[1].reasons


def test_a_film_named_without_its_year_isnt_sure_while_a_namesake_fits_nearly_as_well():
    [group] = group_files([facts(r"D:\Videos\Movies\Northern Lights.mkv", minutes=98)])

    found = guesses(group, [film(REMAKE), film(OLDER)])

    assert found[0].confidence >= SURE
    assert sure_of(group, found) is None  # either could be the one: the owner says which


def test_a_namesake_far_behind_or_named_otherwise_doesnt_stand_in_the_way():
    [dated] = group_files([facts(r"D:\Videos\Movies\Northern Lights (1987).mkv", minutes=98)])
    [alone] = group_files([facts(r"D:\Videos\Movies\Starfall.mkv", minutes=118)])

    best = sure_of(dated, guesses(dated, [film(REMAKE), film(OLDER)]))
    first = sure_of(alone, guesses(alone, [film(STARFALL), film(STARFALL_II), film(ASCENT)]))

    assert (best.entry.id if best else None, first.entry.id if first else None) == (-7206, -7101)


def test_a_film_in_two_parts_is_as_long_as_both_together():
    [group] = group_files(
        [facts(rf"D:\Videos\Movies\Starfall (2008) CD{part}.avi", 59, part) for part in (1, 2)]
    )

    best = guesses(group, [film(STARFALL)])[0]

    assert (best.entry.id, best.confidence >= SURE) == (-7101, True)
    assert "118 min fits" in best.reasons


def test_the_wrong_year_counts_against_a_guess():
    right = group_files([facts(r"D:\Videos\Glass Orchard (2012)\Glass Orchard - S01E01.mkv")])[0]
    wrong = group_files([facts(r"D:\Videos\Glass Orchard (2021)\Glass Orchard - S01E01.mkv")])[0]
    orchard = [show(ORCHARD)]

    assert guesses(right, orchard)[0].confidence > guesses(wrong, orchard)[0].confidence
    assert "From 2012, not 2021" in guesses(wrong, orchard)[0].reasons


def test_a_length_far_from_the_entrys_counts_against_it():
    short = group_files([facts(r"D:\Videos\Glass Orchard\Glass Orchard - S01E01.mkv", 4)])[0]

    best = guesses(short, [show(ORCHARD)])[0]

    assert "4 min, not 45" in best.reasons


def test_specials_from_after_their_series_began_still_fit_it():
    group = group_files(
        [
            facts(r"D:\Videos\Quiet Hours\Specials\Quiet Hours (2016) - S00E02.mkv", minutes=60),
        ]
    )[0]

    best = guesses(group, [show(QUIET)])[0]

    # A special's year and length are its own, not its series' episodes'.
    assert best.confidence >= SURE
    assert not [reason for reason in best.reasons if reason.startswith(("From", "60 min"))]


def test_a_shows_own_specials_are_the_shows_and_one_with_no_more_than_its_name_may_not_be():
    [zero] = group_files([facts(r"D:\Videos\Quiet Hours\Quiet Hours - S00E02.mkv")])
    [named] = group_files(
        [facts(r"D:\Videos\Downloads\Quiet Hours - Special 05 - The Night Train.mkv")]
    )
    [bare] = group_files([facts(r"D:\Videos\Downloads\Quiet Hours Special.mkv")])
    quiet = show(QUIET)

    assert (zero.of_a_show, named.of_a_show, bare.of_a_show) == (True, True, False)
    assert sure_of(zero, guesses(zero, [quiet])) is not None
    assert sure_of(named, guesses(named, [quiet])) is not None
    assert sure_of(bare, guesses(bare, [quiet])) is None


def test_a_number_that_gives_its_season_too_is_the_episodes_in_it():
    def longest(path: str) -> int | None:
        [group] = group_files([facts(path, minutes=45)])
        return group.longest_episode

    assert longest(r"D:\Videos\The Harbour Line\Season 3\The Harbour Line 310.avi") == 10
    assert longest(r"D:\Videos\The Harbour Line\Season 2\The Harbour Line 310.avi") == 310
    assert longest(r"D:\Videos\The Harbour Line\The Harbour Line - S03E310.avi") == 310


def test_a_series_specials_say_nothing_of_how_many_or_how_long_its_episodes_are():
    def group(*names: str) -> Group:
        [found] = group_files(
            facts(rf"D:\Videos\Quiet Hours\Quiet Hours - {name}.mkv", minutes)
            for name, minutes in zip(names, (24, 24, 3, 3, 3), strict=False)
        )
        return found

    specials = ("S00E31", "Special 32 - The Lost Tape", "S00E33")
    both, alone = group("S01E01", "S01E02", *specials), group(*specials)

    assert (both.longest_episode, both.minutes) == (2, 24)
    assert alone.longest_episode == 33


def test_an_episode_is_as_long_as_its_share_of_a_file_of_several():
    [group] = group_files(
        facts(rf"D:\Videos\Quiet Hours\Quiet Hours - {name}.mkv", minutes)
        for name, minutes in (("S01E01-E02", 48), ("S01E03-E04", 50), ("S01E05", 24))
    )

    assert (group.longest_episode, group.minutes) == (5, 24)


@pytest.mark.parametrize(
    ("numbers", "told"),
    [
        ((101, 102, 103, 201, 202, 203), True),
        ((1101, 1102, 1103, 1201, 1202, 1203), True),
        ((101, 102, 103, 104), False),  # they may be the show's own count
        ((101, 201), False),
        ((102, 103, 104, 201, 202, 203), False),
        ((1, 2, 3, 101, 102, 103), False),
        ((*range(101, 200), 200, 201, 202), False),
        ((), False),
    ],
)
def test_the_numbers_of_several_seasons_give_season_and_episode(
    numbers: tuple[int, ...], *, told: bool
):
    assert gives_both(numbers) is told


@pytest.mark.parametrize(
    ("numbers", "episodes", "told"),
    [
        ((305,), 62, True),
        ((101, 102), 62, True),
        ((1205,), 276, True),
        ((305,), 304, False),  # the next one, which the list lacks
        ((101, 305), 113, False),
        ((300,), 62, False),  # no season has a 0th
        ((62,), 6, False),
    ],
)
def test_so_do_numbers_far_past_the_shows_last(
    numbers: tuple[int, ...], episodes: int, *, told: bool
):
    assert gives_both(numbers, episodes) is told


def test_a_number_that_gives_its_season_too_doesnt_count_against_a_show():
    def best(name: str) -> Guess:
        [group] = group_files([facts(rf"D:\Videos\Downloads\{name}.avi", minutes=45)])
        return guesses(group, [show(ORCHARD)])[0]

    assert best("glass.orchard.205.hdtv.xvid-lol").confidence >= SURE
    assert best("glass.orchard.30.hdtv.xvid-lol").confidence < SURE  # it has 25


def test_a_series_is_looked_up_by_its_name_alone():
    [group] = group_files([facts(r"D:\Videos\Glass Orchard\Glass Orchard - S01E01.mkv")])

    assert searches(group) == ["Glass Orchard"]


def test_a_name_with_another_in_brackets_is_looked_up_by_either():
    [group] = group_files([facts(r"D:\Videos\La Ligne du Port (The Harbour Line) - S01E01.mkv")])

    assert searches(group) == [
        "La Ligne du Port (The Harbour Line)",
        "La Ligne du Port",
        "The Harbour Line",
    ]


def test_a_name_that_is_a_titles_main_part_fits_it_nearly_as_well():
    [group] = group_files([facts(r"D:\Videos\Movies\Starfall Ascent (2015).mkv", minutes=131)])

    best = guesses(group, [film(ASCENT)])[0]

    assert best.confidence >= SURE


def test_guesses_from_several_lookups_keep_each_entry_at_its_surest():
    [group] = group_files([facts(r"D:\Videos\Glass Orchard\Glass Orchard - S01E01.mkv")])
    found = guesses(group, [show(ORCHARD), show(HARBOUR)])
    lower = [replace(guess, confidence=guess.confidence - 10) for guess in found]

    together = merged(lower, found)

    assert [guess.confidence for guess in together] == [guess.confidence for guess in found]


def test_a_name_tmdb_writes_otherwise_is_put_its_way():
    found = [show(HARBOUR)]  # what TMDB finds for "Harbourline": "The Harbour Line"

    assert respelled("Harbourline", found) == "harbour line"
    assert respelled("Harbour Line", found) is None  # nothing to put otherwise
    assert respelled("Mystery Show", found) is None


def test_only_a_series_initials_are_written_out():
    assert spelled_out("HL Christmas", "The Harbour Line") is None  # "The" starts it
    assert spelled_out("GO Finale", "Glass Orchard") == "Glass Orchard Finale"
    assert spelled_out("Go Finale", "Glass Orchard") is None  # initials are capitals
    assert spelled_out("GOX Finale", "Glass Orchard") is None  # more than the series has


def test_names_compare_without_case_or_punctuation():
    assert similarity("Starfall: Ascent", "Starfall Ascent") == 1.0
    assert similarity("Orchard", "Glass Orchard") >= 0.45
    assert similarity("Starfall", "Starfall II") < 1.0
    assert similarity("", "Anything") == 0.0


def test_a_special_in_pieces_is_as_long_as_they_are_together():
    special = (
        r"D:\Videos\Market Street\Specials\Market Street - The Night of the Flood - Part {}.mkv"
    )
    [group] = group_files(facts(special.format(n), minutes=23, number=n) for n in (1, 2, 3))

    assert replace(group, series="Market Street").minutes == 69
    assert replace(group, series=None, movie=False).minutes == 23  # episodes are each their own


def test_a_search_can_ask_for_every_entry_however_unlike():
    [group] = group_files([facts(r"D:\Videos\Downloads\Something Else - S01E05.mkv")])
    found = [show(HARBOUR), show(QUIET), film(LANTERN)]

    assert len(guesses(group, found, least=0)) == len(found)
    assert len(guesses(group, found)) < len(found)


ITS_FILMS = r"D:\Videos\Market Street\Movies"


def test_a_year_after_the_episodes_numbers_counts_when_most_of_them_give_it():
    found = {
        name: group_files(
            [facts(rf"D:\Videos\{each}.mkv", number=at) for at, each in enumerate(names)]
        )
        for name, names in {
            "the show's": [f"Glass Orchard - 0{at} (2012)" for at in range(1, 5)],
            "their own": [f"Market Street - {at} ({at // 40 + 1995})" for at in range(80, 400, 40)],
            "one title's": [
                "Market Street - 004",
                "Market Street - 005 (1999)",
                "Market Street - 6",
            ],
        }.items()
    }

    assert {
        name: [(group.year, group.dated, len(group.files)) for group in groups]
        for name, groups in found.items()
    } == {
        "the show's": [(None, 2012, 4)],
        "their own": [(None, None, 8)],
        "one title's": [(None, None, 3)],
    }


def test_a_year_after_the_numbers_tells_a_remake_and_counts_against_nothing():
    listed = [show(HARBOUR), show(HARBOUR_1985)]
    [first] = group_files([facts(r"D:\Videos\The Harbour Line - 05 (1985).mkv")])
    [later] = group_files([facts(r"D:\Videos\The Harbour Line - 05 (2021).mkv")])

    assert guesses(first, listed)[0].entry.year == 1985
    assert "1985 fits" in guesses(first, listed)[0].reasons
    assert not any("not 2021" in reason for g in guesses(later, listed) for reason in g.reasons)


def test_a_series_name_with_a_number_its_titles_lack_is_no_sure_fit():
    # It may be the show's second season, or another show.
    second = show(QUIET)
    [group] = group_files([facts(r"D:\Videos\Quiet Hours 2 - 05.mkv", minutes=30)])

    assert sure_of(group, guesses(group, [second])) is None
    named = replace(second, titles=("Quiet Hours", "Quiet Hours 2"))
    assert sure_of(group, guesses(group, [named])) is not None


def film_file(path: str, minutes: float) -> Group:
    [group] = group_files([facts(path, minutes=minutes)])
    assert group.movie
    return group


def market_films() -> list[Entry]:
    return [film(details) for details in MARKET_FILMS.values()]


def test_a_film_in_its_shows_folder_is_looked_for_among_the_shows_films():
    group = film_file(rf"{ITS_FILMS}\The Runaway Tram.mkv", 75)

    assert films_of(group) == "Market Street"
    assert searches(group) == ["The Runaway Tram", "Market Street: The Runaway Tram"]
    assert films_of(film_file(r"D:\Videos\Movies\Starfall (2008).mkv", 118)) is None


@pytest.mark.parametrize(
    ("name", "minutes", "tmdb"),
    [
        ("Market Street - The First Movie - The Runaway Tram (1998)", 75, 7301),
        ("Market Street - The First Movie (1998)", 75, 7301),
        ("Market Street Movie 01 - The Runaway Tram", 75, 7301),
        ("The Runaway Tram", 75, 7301),
        ("01 - The Runaway Tram", 75, 7301),
        ("Market.Street.The.First.Movie.1998.1080p.BluRay.x264-GRP", 75, 7301),
        ("Market Street - The Movie 2000", 81, 7302),
        ("Market Street 3 - The Movie", 74, 7303),
        ("Market Street - The Runaway Tram - Evolution", 98, 7304),
        ("The Lamplighter's Secret", 80, 7305),
        ("Market Street Movie 3 (2000)", 91, 7303),  # by its count and its year
        ("Market Street Movie 2 (2000)", 81, 7302),
        ("Market Street Movie 1 (1998)", 91, 7301),  # its place among them, and its year
        ("Market Street 5 (2019)", 91, 7304),
        ("Market Street 04 (2003)", 91, 7305),
    ],
)
def test_a_film_is_told_from_its_series_others(name: str, minutes: float, tmdb: int):
    group = film_file(rf"{ITS_FILMS}\{name}.mkv", minutes)

    ranked = guesses(group, [], market_films())

    best = sure_of(group, ranked)
    assert best is not None, [(g.entry.title, g.confidence) for g in ranked[:3]]
    assert best.entry.id == -tmdb


@pytest.mark.parametrize(
    ("name", "minutes"),
    [
        ("Market Street", 75),  # any of them
        ("Market Street - The Movie", 81),
        ("Market Street - The Runaway Tram Evolutions", 98),  # not among what's found
        ("Market Street - The Winter Fair", 100),
        ("Tram", 75),
        ("Market Street Movie 1 (1999)", 75),  # a count and a year that aren't one film's
        ("Market Street Movie 1 (2000)", 75),
        ("Market Street Movie 3 (1999)", 74),
        ("Market Street Movie 5 (2003)", 80),
        ("Market Street 4 (2000)", 74),
    ],
)
def test_a_film_whose_name_is_no_title_of_theirs_waits(name: str, minutes: float):
    group = film_file(rf"{ITS_FILMS}\{name}.mkv", minutes)
    found = [each for each in market_films() if "Evolution" not in each.title]

    assert sure_of(group, guesses(group, [], found)) is None


def test_a_film_named_nearly_as_its_series_film_of_the_year_before_waits():
    # A series' films are named much alike, as long as each other and a year apart.
    first = film(movie_details(1, "Harbour Patrol the Movie: First Light", date(2017, 7, 15), 98))
    home = film(
        movie_details(2, "Harbour Patrol the Movie: The Long Way Home", date(2018, 7, 13), 97)
    )
    where = r"D:\Videos\Harbour Patrol\Movies\Harbour Patrol the Movie"
    group = film_file(rf"{where} - The Long Way Home (2018).mkv", 97)

    assert sure_of(group, guesses(group, [first])) is None  # all a search for its name found
    assert sure_of(group, guesses(group, [], [first])) is None  # or its series' films hold
    best = sure_of(group, guesses(group, [first, home]))
    assert best is not None
    assert best.entry.id == -2


def test_a_film_named_as_one_is_that_one_by_the_year_it_came_out_abroad():
    first = film(movie_details(1, "Harbour Patrol the Movie: First Light", date(2017, 7, 15), 98))
    path = r"D:\Videos\Harbour Patrol\Movies\Harbour Patrol the Movie - First Light (2018).mkv"
    group = film_file(path, 98)

    for found in (guesses(group, [first]), guesses(group, [], [first])):
        best = sure_of(group, found)
        assert best is not None
        assert best.entry.id == -1


def test_a_count_says_nothing_of_which_of_a_years_two_films_it_is():
    # The name of one is more like the file's, and tells nothing.
    marta = film(movie_details(1, "Harbour Patrol: Marta", date(1993, 3, 6), 70))
    storm = film(movie_details(2, "Harbour Patrol: The Storm Unbound", date(1993, 7, 10), 50))
    path = r"D:\Videos\Harbour Patrol\Movies\Harbour Patrol Movie 9 (1993).mkv"

    [unread] = group_files([facts(path, minutes=None)])
    assert sure_of(unread, guesses(unread, [], [marta, storm])) is None
    read = film_file(path, 50)
    found = sure_of(read, guesses(read, [], [marta, storm]))  # its length tells
    assert found is not None
    assert found.entry.id == -2


def test_a_film_as_long_as_the_remake_with_the_firsts_name_waits():
    group = film_file(rf"{ITS_FILMS}\Market Street - The Runaway Tram.mkv", 98)

    assert sure_of(group, guesses(group, market_films())) is None


def test_a_year_that_is_part_of_a_films_name_doesnt_count_against_it():
    # "Market Street: The Movie 2000" is from 1999, and "2001: A Harbour Story" from 1968.
    story = film(movie_details(1, "2001: A Harbour Story", date(1968, 4, 2), 149))
    group = film_file(r"D:\Movies\2001 - A Harbour Story.mkv", 149)

    best = sure_of(group, guesses(group, [story]))

    assert best is not None
    assert not [reason for reason in best.reasons if reason.startswith("From")]


def test_a_film_with_its_year_last_is_asked_for_by_all_of_its_name_first():
    # "Market Street 2000" is the film of 1999; "Starfall 2008" is only Starfall.
    group = film_file(r"D:\Videos\Movies\Market Street 2000.mkv", 81)

    assert searches(group) == ["Market Street 2000", "Market Street"]
    best = sure_of(group, guesses(group, market_films()))
    assert best is not None
    assert best.entry.id == -7302
    assert searches(film_file(r"D:\Videos\Movies\Starfall (2008).mkv", 118)) == ["Starfall"]


def test_a_film_among_its_shows_episodes_is_one_of_the_shows_films():
    group = film_file(r"D:\Videos\Market Street\Market Street - The Runaway Tram (1998).mkv", 75)

    assert films_of(group) == "Market Street"


@pytest.mark.parametrize("name", ["title_t00", "B1_t00", "grp-mst03", "Main Feature"])
def test_a_film_whose_name_says_nothing_of_its_folder_goes_by_the_folders(name: str):
    group = film_file(rf"D:\Videos\Movies\Starfall (2008)\{name}.mkv", 118)

    named = by_its_folder(group)

    assert named is not None
    assert (named.query, named.year, named.movie) == ("Starfall", 2008, True)
    best = sure_of(named, guesses(named, [film(STARFALL), film(ASCENT)]))
    assert best is not None
    assert best.entry.id == -7101


@pytest.mark.parametrize(
    "path",
    [
        r"Movies\Starfall (2008)\Starfall.mkv",  # the film's own
        r"Movies\Starfall (2008)\The Starfall 1080p.mkv",
        r"Movies\Market Street\title_t00.mkv",  # of a series' films, or of a film: no year
        r"Movies\title_t00.mkv",
    ],
)
def test_a_film_that_says_something_of_its_folder_goes_by_its_own_name(path: str):
    assert by_its_folder(film_file(rf"D:\Videos\{path}", 118)) is None


def test_files_a_folder_alone_names_are_looked_up_apart_from_other_folders():
    found = group_files(
        [
            facts(r"D:\Videos\Movies\Starfall (2008)\title_t00.mkv", 118, 1),
            facts(r"D:\Videos\Movies\The Lantern Keeper (2016)\title_t00.mkv", 104, 2),
        ]
    )

    assert [[f.id for f in group.files] for group in found] == [[1], [2]]


@pytest.mark.parametrize(("minutes", "sure"), [(118, True), (113, True), (12, False), (45, False)])
def test_one_of_a_discs_titles_is_the_film_only_when_its_as_long(minutes: float, sure: bool):
    # A disc's other titles are ripped under the film's name too: its trailer isn't a copy of it.
    group = film_file(r"D:\Videos\Movies\Starfall (2008)\Starfall_t01.mkv", minutes)

    assert (sure_of(group, guesses(group, [film(STARFALL)])) is not None) is sure


def test_a_discs_titles_are_looked_up_one_by_one():
    folder = r"D:\Videos\Movies\Starfall (2008)"
    found = group_files(
        [
            facts(rf"{folder}\Starfall_t00.mkv", 118, 1),
            facts(rf"{folder}\Starfall_t01.mkv", 12, 2),
        ]
    )

    assert [(group.minutes, [f.id for f in group.files]) for group in found] == [
        (118, [1]),
        (12, [2]),
    ]


@pytest.mark.parametrize(
    ("name", "first"),
    [
        ("Market Street Movie 1", 7301),
        ("Market Street 04", 7305),  # by date, The Lamplighter's Secret
        ("Market Street Movie 5", 7304),
    ],
)
def test_a_film_told_only_by_its_number_is_guessed_by_its_place_among_them(name: str, first: int):
    group = film_file(rf"{ITS_FILMS}\{name}.mkv", 90)

    ranked = guesses(group, [], market_films())

    assert ranked[0].entry.id == -first
    assert ranked[0].confidence == SURE - 1
    place = name.split()[-1].lstrip("0")
    assert ranked[0].reasons[-1] == f"Number {place} of its films by date"
    assert sure_of(group, ranked) is None  # a release may count them otherwise


def test_a_number_no_film_of_the_series_has_is_none_of_them():
    group = film_file(rf"{ITS_FILMS}\Market Street Movie 9.mkv", 90)

    assert not any("by date" in each.reasons[-1] for each in guesses(group, [], market_films()))


def test_a_season_in_its_shows_folder_goes_by_the_shows_name_too():
    [group] = group_files([facts(r"D:\Videos\Market Street\First Light\01 - Opening Day.mkv")])

    assert (group.query, group.inside, group.season_name) == ("First Light", "Market Street", None)
    assert searches(group) == ["First Light", "Market Street: First Light"]


def test_a_shows_parts_with_names_and_no_number_are_looked_up_apart():
    found = group_files(
        [
            facts(r"D:\Videos\Market Street\01 - First Light\01.mkv", number=1),
            facts(r"D:\Videos\Market Street\02 - Outer Isles\01.mkv", number=2),
            facts(r"D:\Videos\Market Street\Season 3 - The Northern Crossings\01.mkv", number=3),
        ]
    )

    assert [(g.query, g.season_name, [f.id for f in g.files]) for g in found] == [
        ("Market Street", None, [3]),
        ("Market Street", "First Light", [1]),
        ("Market Street", "Outer Isles", [2]),
    ]


def in_folder(folder: str, *files: str) -> Group:
    """One group of a show's episodes, in a folder of the library."""
    [group] = group_files(
        facts(rf"D:\Videos\{folder}\{name}.mkv", number=at) for at, name in enumerate(files)
    )
    return group


@pytest.mark.parametrize(
    ("folder", "said"),
    [
        (r"Market Street\02 - Outer Isles", "Outer Isles"),  # the part's folder, in the show's
        (r"Market Street\First Light", "First Light"),
        ("Market Street Storm Quest", "Storm Quest"),  # after the show's name
        ("Market Street", None),  # no more than the show's name
        ("The Harbour Line", None),  # nothing of this show's
    ],
)
def test_a_name_says_its_season_beside_its_show(folder: str, said: str | None):
    assert season_words(in_folder(folder, "05 - Title"), "Market Street", "La Rue du Port") == said


def test_a_later_seasons_year_isnt_its_shows():
    [group] = group_files([facts(r"D:\Videos\Market Street Outer Isles (1999)\01.mkv")])

    assert group.year == 1999
    assert as_season(group, 2, "Market Street").year is None
    assert as_season(group, 1, "Market Street").year == 1999


def test_a_group_as_a_season_of_its_show_has_that_season():
    group = in_folder("Market Street Storm Quest", "05 - Title", "S03E07 - Title")

    found = as_season(group, 5, "Market Street")

    assert (found.query, found.season_name, found.inside) == ("Market Street", None, None)
    # A file that says its season itself keeps it.
    assert [(f.parsed.season, f.parsed.folder_season) for f in found.files] == [
        (None, 5),
        (3, None),
    ]


@pytest.mark.parametrize(
    ("folder", "titles", "episodes", "part"),
    [
        (r"Market Street\Outer Isles", ("Market Street",), 276, True),
        (
            "Market Street The Northern Crossings",
            ("Market Street", "Market Street: The Northern Crossings"),
            276,
            True,
        ),
        ("Market Street", ("Market Street", "Market Street: Storm Quest"), 276, False),  # all of it
        # A short series with a longer name of its own is no part of a longer one.
        ("Glass Orchard Again", ("Glass Orchard", "Glass Orchard Again"), 12, False),
    ],
)
def test_a_group_named_for_a_part_of_a_long_show(
    folder: str, titles: tuple[str, ...], episodes: int, part: bool
):
    entry = replace(show(ORCHARD), title=titles[0], titles=titles, episodes=episodes)

    assert a_part_of(in_folder(folder, "05 - Title"), entry) is part


def test_a_folder_with_a_longer_name_of_a_short_show_is_no_part_of_it():
    # Its files leave some of the name out.
    group = in_folder("Coldwater Bay Rescue", "Coldwater Bay - 05")
    rescue = replace(show(ORCHARD), title="Coldwater Bay Rescue", titles=("Coldwater Bay Rescue",))

    assert (group.query, group.season_name) == ("Coldwater Bay", "Rescue")
    assert not a_part_of(group, rescue)
    assert a_part_of(group, replace(rescue, titles=("Coldwater Bay",)))
    # A long show's longer names are its parts' own.
    assert a_part_of(group, replace(rescue, episodes=276))


def test_a_folder_of_one_name_in_two_shows_is_of_each():
    # "Bonus Round" could be a season of either: taken together, one's would land in the other.
    found = group_files(
        [
            facts(r"D:\Videos\Quiet Hours\Bonus Round\01 - Low Tide.mkv", number=1),
            facts(r"D:\Videos\Quiet Hours\Bonus Round\02 - Adrift.mkv", number=2),
            facts(r"D:\Videos\Glass Orchard\Bonus Round\01 - The Well.mkv", number=3),
        ]
    )

    assert sorted((g.query, g.inside, [f.id for f in g.files]) for g in found) == [
        ("Bonus Round", "Glass Orchard", [3]),
        ("Bonus Round", "Quiet Hours", [1, 2]),
    ]


def test_a_discs_titles_of_two_films_of_one_name_are_looked_up_apart():
    found = group_files(
        [
            facts(r"D:\Movies\Quiet Hours (1962)\title_t00.mkv", 98, number=1),
            facts(r"D:\Movies\Quiet Hours (2015)\title_t00.mkv", 104, number=2),
        ]
    )

    named = [by_its_folder(group) for group in found]
    assert sorted((g.year or 0, [f.id for f in g.files]) for g in named if g) == [
        (1962, [1]),
        (2015, [2]),
    ]


class TestTwoNumbersInAName:
    """ "Quiet Hours - 02 - Episode 2": the episode's number, then the title TMDB gives one it has
    no name for; or its season's number, then the episode's."""

    @staticmethod
    def told(*names: str) -> list[tuple[str, list[int | None]]]:
        files = [
            facts(rf"D:\Videos\Quiet Hours\{name}.mkv", number=n) for n, name in enumerate(names)
        ]
        found = group_files(files)
        return [(g.query, [f.parsed.episode for f in g.files]) for g in found]

    def test_the_first_counts_the_files_when_each_has_its_own(self):
        names = [f"Quiet Hours - {n:02} - Episode {n}" for n in (1, 2, 3, 11)]
        assert self.told(*names) == [("Quiet Hours", [1, 2, 3, 11])]

        # A show's seventh and on may be its next season's first.
        names = [f"Quiet Hours - {n:02} - Episode {(n - 1) % 6 + 1}" for n in range(1, 13)]
        assert self.told(*names) == [("Quiet Hours", [*range(1, 13)])]

    def test_the_first_is_the_season_when_several_share_it(self):
        names = [f"Quiet Hours - {s:02} - Episode {n}" for s in (1, 2) for n in (1, 2, 3)]

        assert self.told(*names) == [
            ("Quiet Hours - 01", [1, 2, 3]),
            ("Quiet Hours - 02", [1, 2, 3]),
        ]

    def test_one_file_alone_is_counted_only_when_both_are_the_same(self):
        assert self.told("Quiet Hours - 05 - Episode 5") == [("Quiet Hours", [5])]
        assert self.told("Quiet Hours - 02 - Episode 5") == [("Quiet Hours - 02", [5])]

    def test_a_number_in_the_shows_own_name_is_neither(self):
        path = r"D:\Videos\Paper Kites 2\Paper Kites 2 - Episode {}.mkv"

        [group] = group_files([facts(path.format(n), number=n) for n in (1, 2, 3)])

        assert group.query == "Paper Kites 2"
        assert [f.parsed.episode for f in group.files] == [1, 2, 3]


class TestTitlesFirst:
    """Episodes called by their own titles, in a season's folder of their show."""

    @staticmethod
    def found(*paths: str) -> list[tuple[str, list[str | None]]]:
        files = [facts(rf"D:\Videos\{path}.mkv", number=n) for n, path in enumerate(paths)]
        return [(g.query, [f.parsed.episode_title for f in g.files]) for g in group_files(files)]

    @pytest.mark.parametrize(
        "name",
        [
            "{} - S01E{:02}",
            "{} {:02}",
            "{} - Quiet Hours S01E{:02}",
            "{} S01E{:02} Quiet Hours",
            "{} - 1x{:02}",
        ],
    )
    def test_each_anothers_are_their_shows(self, name: str):
        titles = ["Low Tide", "Adrift", "The Pier"]
        paths = [
            rf"Quiet Hours (2015)\Season 1\{name.format(title, n)}"
            for n, title in enumerate(titles, 1)
        ]

        assert self.found(*paths) == [("Quiet Hours", titles)]

    def test_files_of_one_name_go_by_it_whatever_their_folder(self):
        paths = [rf"Night Shift\Season 1\Quiet Hours - S01E{n:02} - Adrift {n}" for n in (1, 2, 3)]

        assert [query for query, _ in self.found(*paths)] == ["Quiet Hours"]

    def test_beside_files_of_the_shows_name_only_a_code_makes_them_its_own(self):
        shows = [rf"Quiet Hours\Season 1\Quiet Hours - S01E{n:02}" for n in (1, 2, 3)]
        others = [rf"Quiet Hours\Season 1\{name}" for name in ("Clip 1", "Quiz 2", "Tour 3")]
        coded = [rf"Quiet Hours\Season 1\{name}" for name in ("A - 1x4", "B - 1x5", "C - 1x6")]

        assert [query for query, _ in self.found(*shows, *others)] == [
            "Clip",
            "Quiet Hours",
            "Quiz",
            "Tour",
        ]
        assert [query for query, _ in self.found(*shows, *coded)] == ["Quiet Hours"]

    def test_among_specials_only_a_code_makes_them_their_shows(self):
        # The number of any other may be the clip's or the camera's.
        others = [
            rf"Quiet Hours\Specials\{name}" for name in ("IMG_0003", "MVI_0005", "Quay 01-03")
        ]
        coded = [
            rf"Quiet Hours\Specials\{name} - S00E01" for name in ("Low Tide", "Adrift", "Pier")
        ]

        assert len(self.found(*others)) == 3
        assert [query for query, _ in self.found(*coded)] == ["Quiet Hours"]

    def test_a_folder_that_isnt_a_seasons_may_hold_many_shows(self):
        paths = [r"Kids\Low Tide - S01E01", r"Kids\Adrift - S01E02", r"Kids\The Pier - S01E03"]

        assert [query for query, _ in self.found(*paths)] == ["Adrift", "Low Tide", "The Pier"]


def test_a_name_with_and_in_it_is_asked_for_with_its_sign_too():
    [group] = group_files([facts(r"D:\Videos\Salt.and.Pepper.S01E02.720p.mkv")])
    [signed] = group_files([facts(r"D:\Videos\Salt & Pepper - S01E02.mkv")])

    assert searches(group) == ["Salt and Pepper", "Salt & Pepper"]
    assert searches(signed) == ["Salt & Pepper", "Salt and Pepper"]


@pytest.mark.parametrize(
    ("path", "shows"),
    [
        (r"Quiet Hours (2015)\Christmas Special", [("Quiet Hours", 2015)]),
        (r"Quiet Hours (2015)\The Night Train", [("Quiet Hours", 2015)]),
        (r"Downloads\Quiet Hours (2015) - The Night Train", [("Quiet Hours", 2015)]),
        (
            r"Signal (2010)\Quiet Hours (2015) - The Night Train",
            [("Quiet Hours", 2015), ("Signal", 2010)],
        ),
        (r"Quiet Hours (2015)\Season 1\The Frost Fair - S01E03", [("Quiet Hours", 2015)]),
        (r"Quiet Hours (2015)\Season 1\Quiet Hours - S01E03", []),
        (r"Quiet Hours (2015)\Quiet Hours - S01E03", []),
        (r"Downloads\Northern Lights (2004)", []),
        (r"Downloads\Christmas Special", []),
    ],
)
def test_files_called_by_titles_of_their_own_may_be_these_shows(
    path: str, shows: list[tuple[str, int]]
):
    [group] = group_files([facts(rf"D:\Videos\{path}.mkv", minutes=30)])

    assert [(its.query, its.year) for its in of_shows(group)] == shows


@pytest.mark.parametrize(
    ("name", "minutes", "kind", "own", "number"),
    [
        ("The Night Train", 30, Kind.EPISODE, "The Night Train", None),
        ("The Night Train", 75, Kind.SPECIAL, "The Night Train", None),  # no episode is so long
        ("The Night Train (2016)", 30, Kind.SPECIAL, "The Night Train", None),  # nor has a year
        ("Christmas Special", 30, Kind.SPECIAL, "Christmas Special", None),
        ("Harbour Party Special 2", 30, Kind.SPECIAL, "Harbour Party Special 2", None),
        ("QH Special 2", 30, Kind.SPECIAL, None, 2),  # the show's own name, in short
    ],
)
def test_a_film_or_a_special_as_one_of_a_shows(
    name: str, minutes: float, kind: Kind, own: str | None, number: int | None
):
    [group] = group_files([facts(rf"D:\Videos\Quiet Hours\{name}.mkv", minutes=minutes)])

    its = as_a_shows(group, "Quiet Hours")
    parsed = its.files[0].parsed

    assert (its.query, its.movie, parsed.kind) == ("Quiet Hours", False, kind)
    assert (parsed.episode_title, parsed.episode) == (own, number)


def test_specials_of_one_name_go_by_the_folders_theyre_in():
    names = (
        r"Quiet Hours (2015)\Christmas Special",
        r"Signal\Christmas Special",
        r"Signal\Christmas Special (2016)",
        r"Signal\Christmas Special (2)",
    )

    groups = group_files(facts(rf"D:\Videos\{name}.mkv", 30, n) for n, name in enumerate(names))

    assert sorted([each.id for each in group.files] for group in groups) == [[0], [1, 2, 3]]
