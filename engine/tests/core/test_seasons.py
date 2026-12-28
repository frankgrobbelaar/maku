"""A show's seasons by the names TMDB gives them."""

import pytest

from maku.core.seasons import beside_its_show, season_called, seasons_called, shows_named_first

# Market Street's, as TMDB names them.
MARKET = {
    0: "Specials",
    1: "First Light",
    2: "Adventures in the Outer Isles",
    3: "The Northern Crossings",
    4: "Northern League Champions",
    5: "Storm Quest",
    6: "Flood",
    7: "Flood Warning",
    8: "Flood Defence",
    9: "Winter Market",
    10: "Salt and Silver",
    11: "Night Market",
    14: "Fog & Frost",
    15: "Rival Harbours",
    17: "Canal",
    18: "Lantern Quest",
    19: "Canal Street",
    20: "Sun & Storm",
    21: "Harvest Adventures",
}


@pytest.mark.parametrize(
    ("text", "season"),
    [
        ("First Light", 1),
        ("first-light", 1),
        ("Outer Isles", 2),  # part of its name
        ("Northern Crossings", 3),  # without "The"
        ("Flood", 6),  # the whole of one name, and the start of two more
        ("Flood Warning", 7),
        ("Salt & Silver", 10),
        ("SS Night Market", 11),  # with the words before it that a release adds
        ("Salt and Silver: Night Market", 11),
        ("the Series: Fog and Frost", 14),
        ("Fog & Frost - Rival Harbours", 15),  # the last of the two it names
        ("the Series Canal", 17),
        ("Canal Street", 19),
        ("Sun and Storm Harvest Adventures", 21),
        ("Lantern Quest Arc", 18),
        ("Rival Harburs", 15),  # misspelt
    ],
)
def test_a_season_is_found_by_its_name(text: str, season: int):
    assert season_called(text, MARKET) == season


@pytest.mark.parametrize(
    "text",
    [
        "Northern",  # two seasons' names have it
        "League",
        "Lantern",  # one word of "Lantern Quest": a folder called so may hold more than it
        "Meadows",  # another show's
        "Season 2",  # a number, no name
        "Specials",
        "The Movie",
        "",
    ],
)
def test_a_name_that_is_no_season_s_or_more_than_one_s_finds_none(text: str):
    assert season_called(text, MARKET) is None


def test_a_season_s_name_may_have_the_show_s_before_it():
    names = {1: "Market Street: First Light", 2: "Market Street: Adventures on the Outer Isles"}

    assert season_called("First Light", names, "Market Street") == 1
    assert season_called("Outer Isles", names, "Market Street") == 2


def test_seasons_with_numbers_for_names_are_found_by_none():
    names = {1: "Season 1", 2: "Season 2", 3: "Part 3"}

    assert season_called("Season", names) is None
    assert season_called("Part 3", names) is None


@pytest.mark.parametrize("names", [MARKET, {1: "Season 1", 2: "Season 2"}])
def test_a_number_alone_is_the_season_of_that_number(names: dict[int, str]):
    # "Market Street 2" beside "Market Street 1", "Signal II": what a release calls a second season.
    assert [season_called(text, names) for text in ("2", "02", "II")] == [2, 2, 2]
    assert seasons_called("2", names) == [2]
    assert season_called("0", names) is None  # its specials
    assert season_called("26", names) is None  # it has no more: a title's own number
    assert season_called("1999", names) is None


def test_what_a_name_says_beside_its_show_is_what_follows_the_shows():
    shows = ("Marée d'Hiver", "Winter Tide")

    assert beside_its_show("Maree d'Hiver Outer Isles", shows) == "Outer Isles"
    assert beside_its_show("Maree d'Hiver Outer Isles", shows, "Maree d'Hiver") == "Outer Isles"
    assert beside_its_show("Outer Isles", shows, "Maree d'Hiver") == "Outer Isles"
    assert beside_its_show("Winter Tide 02", shows, "Winter Tide") == "02"
    assert beside_its_show("Winter Tide", shows, "Winter Tide") is None
    assert beside_its_show("Quiet Hours", shows) is None


def test_the_names_a_show_may_have_are_what_comes_first_in_a_longer_one():
    # Before a dash or a colon first, then its first words.
    assert shows_named_first("Signal - First Light") == ["Signal", "Signal First"]
    assert shows_named_first("Signal Flood Warning") == ["Signal", "Signal Flood"]
    assert shows_named_first("Long Haul Coast Road") == ["Long", "Long Haul", "Long Haul Coast"]
    assert shows_named_first("The Last Quiet Tides Winter of the Lanterns") == [
        "The Last",
        "The Last Quiet",  # enough for a search to find "The Last Quiet Tides"
    ]
    assert shows_named_first("Starfall") == []


def test_a_name_of_more_than_one_season_is_none_of_them_but_is_some_seasons():
    names = {3: "The Northern Crossings", 4: "Northern League Champions"}

    assert season_called("Northern", names) is None
    assert seasons_called("Northern", names) == [3, 4]
    assert seasons_called("Lantern", {18: "Lantern Quest"}) == [18]
    assert seasons_called("Old rips", names) == []
