"""A show's list, asked for what a title names: an episode, a whole story, or a piece of one."""

from datetime import date

import pytest

from maku.core.catalog import Episode, show
from maku.core.listed import Found, Listed, title_words
from maku.core.placing import show_episodes
from tests.tmdb_data import tv_details

TITLES = {
    (1, 1): "Market Street - Opening Day!",
    (1, 2): "Market Street Emergency!",
    (1, 3): "The Missing Ledger (1)",
    (1, 4): "The Missing Ledger (2)",
    (1, 5): "Special Delivery",
    (0, 1): "Holiday Hi-Jinks",
    (0, 2): "The Night of the Flood! (1)",
    (0, 3): "The Night of the Flood! (2)",
    (0, 4): "The Night of the Flood! (3)",
    (0, 5): "The Tram Returns",
    (0, 6): "Street Party Special I",
    (0, 7): "Street Party Special II",
    (0, 8): "Special 3: Delivery",
    (0, 9): "Baking Tips",
    (0, 10): "Baking Tips",
}
SHOW = show(
    tv_details(
        4110,
        "Market Street",
        (5,),
        first_aired=date(1997, 4, 1),
        specials=10,
        titles=TITLES,
        minutes=24,
    )
)
assert SHOW is not None
LISTED = Listed([*show_episodes(SHOW), *SHOW.season(0)], (SHOW.title, SHOW.original_title))


def where(found: Found | None) -> tuple[tuple[int, int], tuple[int, int]] | None:
    """What a title names, as the season and number of its first and its last."""
    if found is None:
        return None
    first, last = LISTED.episodes[found.at], LISTED.episodes[found.last]
    return (first.season, first.number), (last.season, last.number)


@pytest.mark.parametrize(
    ("title", "at"),
    [
        ("Emergency", (1, 2)),  # with the show's name or without it
        ("Market Street - Holiday Hi-Jinks", (0, 1)),
        ("The Tram Returns", (0, 5)),
        ("The Tram Retuns", (0, 5)),
        ("The Tram Returns Special", (0, 5)),
        ("Le Retour du Tram (The Tram Returns)", (0, 5)),
        ("Le Retour du Tram aka The Tram Returns", (0, 5)),
        ("Street Party Special 2", (0, 7)),  # as TMDB's "II"
        ("Street Party 1", (0, 6)),
        ("The Night of the Flood - Part 2", (0, 3)),
        ("The Night of the Flood (2 of 3)", (0, 3)),
        ("The Night of the Flood Part III", (0, 4)),
        ("The Night of the Flood 1", (0, 2)),
    ],
)
def test_a_title_names_one_episode(title: str, at: tuple[int, int]):
    found = LISTED.named(title, special=True)

    assert where(found) == (at, at)
    assert found is not None
    assert not found.piece


def test_an_episode_and_a_special_of_nearly_one_name_are_told_apart():
    assert where(LISTED.named("Delivery", special=True)) == ((0, 8), (0, 8))
    assert where(LISTED.named("Special Delivery")) == ((1, 5), (1, 5))


@pytest.mark.parametrize(
    "title", ["The Night of the Flood!", "Market Street: The Night of the Flood"]
)
def test_a_title_of_a_story_the_list_has_in_parts_names_them_all(title: str):
    assert where(LISTED.named(title, special=True)) == ((0, 2), (0, 4))


@pytest.mark.parametrize("piece", ["Part 2", "CD2", "(2)", "(2 of 2)", "Part Two"])
def test_a_piece_of_what_the_list_has_whole_names_it(piece: str):
    found = LISTED.named(f"The Tram Returns {piece}", special=True)

    assert where(found) == ((0, 5), (0, 5))
    assert found is not None
    assert found.piece


@pytest.mark.parametrize(
    "title",
    [
        "Baking Tips",  # two are called so
        "Special 3",
        "Part 2",
        "The Missing Ledger (3)",  # it has no third part
        "The Rise of the Tide",
        "",
    ],
)
def test_a_title_that_names_no_one_episode_names_nothing(title: str):
    assert LISTED.named(title, special=True) is None


def test_the_parts_of_a_story_know_each_other():
    at = LISTED.index(0, 3)
    assert at is not None
    first, last = LISTED.story(at)
    assert [LISTED.episodes[each].number for each in (first, last)] == [2, 4]

    whole = LISTED.index(0, 5)
    assert whole is not None
    assert LISTED.story(whole) == (whole, whole)
    assert LISTED.index(0, 99) is None


def test_a_file_as_long_as_the_parts_together_holds_them():
    first, last = LISTED.story(LISTED.index(0, 2) or 0)  # each 24 minutes long

    assert LISTED.holds(first, last, 69.0) is True
    assert LISTED.holds(first, last, 23.0) is False
    assert LISTED.holds(first, last, 46.0) is False  # two of the three
    assert LISTED.holds(first, last, None) is None


@pytest.mark.parametrize(
    ("title", "words"),
    [
        ("The Battle of 10,000 Bakers!", "battle of 10000 bakers"),
        ("Special 7: The Big Race", "big race"),
        ("Episode 5", ""),
        ("Chapter 12", ""),
        ("Special", ""),
        ("#12", ""),
    ],
)
def test_a_title_as_its_compared(title: str, words: str):
    assert title_words(title) == words


EVERY_YEAR = [
    ("Christmas Special", date(2015, 12, 24)),
    ("Christmas Special", date(2016, 12, 24)),
    ("The Night Train", date(2017, 12, 24)),
    ("New Year's Special", date(2018, 12, 31)),
    ("2019 Christmas Special", date(2019, 12, 25)),
    ("Christmas Special 2020", date(2020, 12, 25)),
    ("Halloween Special", date(2016, 10, 31)),
]


@pytest.mark.parametrize(
    ("title", "year", "number"),
    [
        ("Christmas Special", 2015, 1),
        ("Christmas Special", 2016, 2),
        ("Christmas Special 2016", None, 2),
        ("2016 Christmas Special", None, 2),
        ("Christmas Special", 2019, 5),
        ("Christmas Special", 2020, 6),
        ("2020 Christmas Special", None, 6),
        ("Christmas Special", None, None),
        ("Christmas Special", 2017, None),  # that year's is called otherwise, and which nobody says
        ("Xmas Special", 2015, 1),
        ("Halloween Special", None, 7),
        ("Halloween Special", 2016, 7),
        ("Halloween Special", 2018, None),  # another year's, that isn't listed yet
        ("New Year's Special", 2018, 4),
        ("New Year's Special", 2019, 4),  # it aired on the last night of the year before
        ("The Night Train", 2018, 3),  # no other special is called so
    ],
)
def test_a_special_that_comes_every_year_goes_by_its_year(
    title: str, year: int | None, number: int | None
):
    specials = [
        Episode(season=0, number=at, title=called, aired=day, minutes=None)
        for at, (called, day) in enumerate(EVERY_YEAR, start=1)
    ]
    found = Listed(specials, ("Quiet Hours",)).named(title, special=True, year=year)

    assert (specials[found.at].number if found else None) == number
