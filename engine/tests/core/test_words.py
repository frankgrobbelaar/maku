"""Comparing names, and taking them apart."""

import pytest

from maku.core.words import (
    after_name,
    before_name,
    both_names,
    normalize,
    numbered,
    short_for,
    with_year,
)


def test_names_are_compared_without_case_marks_or_accents():
    curly = f"Starfall: The Keeper{chr(0x2019)}s Daughter"
    assert normalize(curly) == "starfall the keepers daughter"
    assert normalize("Café & Co") == "cafe and co"
    assert normalize("Marée d'Hiver") == "maree dhiver"


@pytest.mark.parametrize(
    ("text", "name", "year"),
    [
        ("Starfall 1988", "Starfall", 1988),
        ("Starfall (1988)", "Starfall", 1988),
        ("  Starfall [1988] ", "Starfall", 1988),
        ("Harbour 2000", "Harbour", 2000),  # or its name: both are looked for
        ("Starfall", "Starfall", None),
        ("1988", "1988", None),
        ("Signal Seven 7", "Signal Seven 7", None),
    ],
)
def test_a_year_after_a_name(text: str, name: str, year: int | None):
    assert with_year(text) == (name, year)


@pytest.mark.parametrize(
    ("text", "name", "rest"),
    [
        ("Marée d'Hiver - Low Tide", "Maree d'Hiver", "Low Tide"),
        ("Maree d'Hiver: The Crossing", "Marée d'Hiver", "The Crossing"),
        ("Maree d'Hiver", "Marée d'Hiver", ""),
        ("Starfallen", "Starfall", None),
        ("Re:TIDE - 05", "Re:Tide", "05"),
        ("Market Street", "", None),
    ],
)
def test_what_a_text_says_after_a_name(text: str, name: str, rest: str | None):
    assert after_name(text, name) == rest


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("Starfall II", "starfall 2"),
        ("Starfall 2", "starfall 2"),
        ("Starfall: Part Two", "starfall 2"),
        ("Starfall Vol. 2", "starfall 2"),
        ("Starfall: Chapter Two - The Long Night", "starfall 2 the long night"),
        ("Harbour's Eleven", "harbours 11"),
        ("Twelve Harbours", "12 harbours"),
        ("X Marks the Harbour", "x marks the harbour"),  # a name's first letter is no numeral
        ("Part of It", "part of it"),
        ("Starfall", "starfall"),
    ],
)
def test_a_names_number_is_compared_in_digits(text: str, words: str):
    assert numbered(text) == words


def test_a_name_with_another_in_brackets_gives_both():
    assert both_names("La Ligne du Port (The Harbour Line)") == (
        "La Ligne du Port (The Harbour Line)",
        "La Ligne du Port",
        "The Harbour Line",
    )
    assert both_names("Starfall (1988)") == ("Starfall (1988)",)


@pytest.mark.parametrize(
    ("text", "name", "before"),
    [
        ("Low Tide - Quiet Hours", "Quiet Hours", "Low Tide"),
        ("Low Tide Quiet Hours", "quiet hours", "Low Tide"),
        ("Low Tide (Marée d'Hiver)", "Maree d'Hiver", "Low Tide"),
        ("Quiet Hours", "Quiet Hours", ""),
        ("Quiet Hours - Low Tide", "Quiet Hours", None),
    ],
)
def test_what_a_text_says_before_a_name_it_ends_with(text: str, name: str, before: str | None):
    assert before_name(text, name) == before


@pytest.mark.parametrize(
    ("text", "name", "short"),
    [
        ("QH", "Quiet Hours", True),
        ("thl", "The Harbour Line", True),
        ("hl", "The Harbour Line", True),
        ("quiethours", "Quiet Hours", True),
        ("Quiet", "Quiet Hours", False),
        ("q", "Quayside", False),
        ("HQ", "Quiet Hours", False),
        ("Quiet Hours", "Quiet Hours", False),
    ],
)
def test_a_name_in_short_is_its_initials_or_without_its_spaces(text: str, name: str, short: bool):
    assert short_for(text, name) is short
