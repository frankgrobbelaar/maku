"""One episode or film in several files: which piece of it each is, told from the copies of one."""

from pathlib import PureWindowsPath

import pytest

from maku.core.pieces import File, Story, is_copy, last_piece, piece_of, pieces_of


@pytest.mark.parametrize(
    ("name", "piece"),
    [
        ("The Night of the Flood - Part 2", ("The Night of the Flood", 2)),
        ("The Night of the Flood, Part Two", ("The Night of the Flood", 2)),
        ("The Night of the Flood Part III", ("The Night of the Flood", 3)),
        ("The Night of the Flood pt2", ("The Night of the Flood", 2)),
        ("The Night of the Flood CD1", ("The Night of the Flood", 1)),
        ("The Night of the Flood (Disc 2)", ("The Night of the Flood", 2)),
        ("The Night of the Flood (2 of 3)", ("The Night of the Flood", 2)),
        ("The Night of the Flood 2 of 3", ("The Night of the Flood", 2)),
        ("The Night of the Flood - Part 2 of 3", ("The Night of the Flood", 2)),
        ("pt2", ("", 2)),
        ("The Night of the Flood", None),
        ("The Night of the Flood 2", None),  # a title's own number, as far as this tells
        ("The Night of the Flood (2)", None),  # a copy's, as often
        ("Part of It", None),
        ("Party 2", None),
        ("Le Parti", None),
        ("Dvd", None),
    ],
)
def test_the_piece_a_name_ends_with(name: str, piece: tuple[str, int] | None):
    assert last_piece(name) == piece


def test_a_bare_number_in_brackets_is_a_piece_where_asked_for():
    assert last_piece("The Night of the Flood (2)", counted=True) == ("The Night of the Flood", 2)
    assert last_piece("The Night of the Flood", counted=True) is None


@pytest.mark.parametrize(
    ("stem", "piece"),
    [
        ("Market Street - S00E05 - The Night of the Flood - Part 2 [480p]", 2),
        ("Market.Street.S00E05.The.Legend.of.Thunder.Part.2.480p.DVDRip.x264-GRP", 2),
        ("Market Street - S00E05 - pt2", 2),  # Maku's own name for one
        ("Market Street - S00E05 - The Night of the Flood - pt2 (2)", 2),  # and for its copy
        ("Market Street - S00E05b - The Night of the Flood", 2),
        ("Market Street S00E05a", 1),
        ("Glass Orchard - Special 01b - The Frost Fair (1993)", 2),
        ("[Group] Market Street - 05a", 1),
        ("The Night of the Flood CD2", 2),
        ("Market Street - S00E05 - The Night of the Flood", None),
        ("Market Street - S01E05v2 - Showdown in Lower Quay", None),
        ("Ember Court S3 Part 2 - 05", None),  # the season's part
        ("Starfall 3D", None),
        ("[Group] Signal - 05 [1234ABCD]", None),
    ],
)
def test_the_piece_a_files_name_says_it_is(stem: str, piece: int | None):
    assert piece_of(stem) == piece


def file(name: str, minutes: float | None = None, size: int | None = None) -> File:
    return File(PureWindowsPath(rf"D:\Videos\{name}.avi"), minutes, size)


def files(*names: str, minutes: float | None = None) -> dict[int, File]:
    """These files, numbered from 1, each as long as that."""
    return {number: file(name, minutes) for number, name in enumerate(names, 1)}


TRAIN = Story("The Night Train", 30, special=True)
LOW_WATER = Story("Low Water", 44)
LIGHTS = Story("Northern Lights", 97, film=True)


@pytest.mark.parametrize(
    ("story", "way"),
    [
        (LOW_WATER, "Quiet.Hours.S01E05.DVDRip.XviD.CD{}-GRP"),
        (LOW_WATER, "Quiet.Hours.S01E05.CD{}.DVDRip.XviD-GRP"),
        (LOW_WATER, "Quiet.Hours.S01E05.Part.{}.WEB.x264-GRP"),
        (LOW_WATER, "Quiet Hours - S01E05 - Low Water [DVDRip] CD{}"),
        (LOW_WATER, "Quiet Hours - S01E05 - Low Water (Part {} of 2) [1080p]"),
        (LOW_WATER, "Quiet Hours - S01E05 - Low Water ({}of2)"),
        (LOW_WATER, "Quiet Hours - 05 - Part {}"),
        (LOW_WATER, r"Quiet Hours - S01E05\CD{}\Quiet Hours - S01E05"),
        (LOW_WATER, r"Quiet.Hours.S01E05.DVDRip.XviD-GRP\CD{}\grp-quiet.s01e05"),
        (TRAIN, "Quiet Hours - S00E02 - The Night Train - Part {} - Departure"),
        (TRAIN, "Quiet Hours - S00E02 - Part {} - The Night Train"),
        (TRAIN, "The Night Train - Part {} (2016) [DVDRip]"),
        (TRAIN, r"Quiet Hours\Specials\The Night Train\CD{}\The Night Train"),
        (TRAIN, r"Quiet Hours\Specials\The Night Train CD{}\The Night Train"),
        (LIGHTS, "Northern.Lights.2004.CD{}.DVDRip.XviD-GRP"),
        (LIGHTS, "Northern.Lights.2004.DVDRip.XviD.CD{}-GRP"),
        (LIGHTS, "Northern Lights (2004) CD{} [DVDRip]"),
        (LIGHTS, "Northern Lights (2004) - {} of 2"),
        (LIGHTS, r"Northern Lights (2004)\Disc {}\Northern Lights"),
        (LIGHTS, r"Northern Lights (2004)\CD {}\grp-nl"),
        (LIGHTS, "CD{} - Northern Lights (2004)"),
    ],
)
def test_files_that_say_which_piece_they_are_hold_it_together(story: Story, way: str):
    assert pieces_of(files(way.format(1), way.format(2)), story) == {1: 1, 2: 2}


@pytest.mark.parametrize("numbers", [("One", "Two"), ("I", "II"), ("A", "B"), ("01", "02")])
def test_a_piece_is_counted_in_words_letters_or_roman_numbers_too(numbers: tuple[str, str]):
    film = files(*(f"Northern Lights (2004) - Part {number}" for number in numbers))

    assert pieces_of(film, LIGHTS) == {1: 1, 2: 2}


def test_a_copy_of_a_piece_is_that_piece():
    three = files("The Night Train - Part 1", "The Night Train CD2", "The Night Train - Part 2 (2)")

    assert pieces_of(three, TRAIN) == {1: 1, 2: 2, 3: 2}


def test_a_piece_without_the_rest_is_one_still():
    # Filed without its number, it would be a copy of the next one to come.
    assert pieces_of(files("The Night Train - Part 2", minutes=15), TRAIN) == {1: 2}
    assert pieces_of(files("Quiet Hours - S01E05b", minutes=22), LOW_WATER) == {1: 2}
    assert pieces_of(files("Northern Lights (2004) CD1", minutes=48), LIGHTS) == {1: 1}
    assert pieces_of(files("The Night Train - Part 2"), Story("The Night Train")) == {1: 2}


@pytest.mark.parametrize(
    ("name", "minutes", "story"),
    [
        ("Northern Lights (2004) Part 2", 97, LIGHTS),  # as long as all of it
        ("Quiet Hours - S01E05 CD2", 43, LOW_WATER),
        ("Quiet Hours - S01E05 - The Flood Part 2", None, Story("After the Flood")),
        ("Quiet Hours DVD 2 - The Night Train", None, Story("The Night Train", special=True)),
        ("Quiet Hours - S01E05 [DVD9]", 22, LOW_WATER),
        ("Starfall Part 2 (2010)", None, Story("Starfall: The Reckoning", film=True)),
        ("Tides of the End - Part 2", None, Story("The Return")),  # its second episode
        ("Quiet Hours S3 Part 2 - 05", 22, LOW_WATER),  # its season's part
        (r"Quiet Hours\Season 1\Disc 2\Quiet Hours - S01E05", 22, LOW_WATER),
        (r"Quiet Hours\Specials\Disc 2\The Night Train", 15, TRAIN),
        (r"Burnt\Disc 12\Northern Lights (2004)", 48, LIGHTS),
    ],
)
def test_one_file_with_a_number_that_isnt_its_pieces_is_whole(
    name: str, minutes: float | None, story: Story
):
    assert pieces_of(files(name, minutes=minutes or 0), story) == {}


def test_the_first_piece_may_come_without_its_number():
    train = files("The Night Train", "The Night Train - Part 2", minutes=15)

    assert pieces_of(train, TRAIN) == {1: 1, 2: 2}
    assert pieces_of(train, Story("The Night Train", special=True)) == {1: 1, 2: 2}
    # As long as both together, it's all of it.
    assert pieces_of(train | {1: file("The Night Train", 30)}, TRAIN) == {2: 2}


def test_a_whole_episode_beside_a_piece_of_it_is_no_piece():
    names = ("Quiet Hours - S01E05", "Quiet Hours - S01E05 - Part 1", "Quiet Hours - S01E05 (2)")

    assert pieces_of(files(*names), LOW_WATER) == {2: 1}


def test_a_titles_own_part_is_no_piece():
    ledger = Story("The Missing Ledger (2)", 45)
    part_2 = "Market Street - S02E02 - The Missing Ledger Part 2"

    assert pieces_of(files("Market Street - S02E02", part_2), ledger) == {}
    assert pieces_of(files(part_2), ledger) == {}
    assert pieces_of(files(part_2), Story("The Missing Ledger, Part Two")) == {}
    assert pieces_of(files("Starfall Part 2 (2010)"), Story("Starfall II", film=True)) == {}


@pytest.mark.parametrize(
    "way",
    [
        "Market Street - S02E02 - The Missing Ledger Part 2 CD{}",
        "Market.Street.S02E02.CD{}.DVDRip.XviD-GRP",
        "Market Street (1997) - S02E02 - The Missing Ledger (2) - pt{}",
        "Market Street - S02E02 - Part {}",
    ],
)
def test_an_episode_whose_title_has_a_part_can_come_in_pieces_too(way: str):
    ledger = Story("The Missing Ledger (2)", 45)

    assert pieces_of(files(way.format(1), way.format(2)), ledger) == {1: 1, 2: 2}


def test_makus_own_name_for_a_piece_always_says_it():
    ledger = Story("The Missing Ledger (2)", 45)
    name = "Market Street (1997) - S02E02 - The Missing Ledger (2) - pt2"

    assert pieces_of(files(name, minutes=45), ledger) == {1: 2}


def test_a_specials_files_all_counted_from_one_are_its_pieces():
    counted = files(*(f"The Night Train ({n}) [720p]" for n in (1, 2, 3)), minutes=10)

    assert pieces_of(counted, TRAIN) == {1: 1, 2: 2, 3: 3}
    assert pieces_of(counted, Story("The Night Train", special=True)) == {1: 1, 2: 2, 3: 3}
    assert pieces_of(counted | {4: file("The Night Train", 30)}, TRAIN) == {}
    assert pieces_of({2: counted[2], 3: counted[3]}, TRAIN) == {}


def test_files_counted_in_brackets_that_are_each_as_long_as_all_of_it_are_copies():
    twice = files("The Night Train (1)", "The Night Train (2)", minutes=30)

    assert pieces_of(twice, TRAIN) == {}


def test_an_episodes_files_counted_in_brackets_are_pieces_when_theyre_too_short_for_copies():
    low_water = files("Quiet Hours - S01E05 (1)", "Quiet Hours - S01E05 (2)", minutes=22)

    assert pieces_of(low_water, LOW_WATER) == {1: 1, 2: 2}
    assert pieces_of(low_water, Story("Low Water", 22)) == {}
    assert pieces_of(low_water, Story("Low Water")) == {}  # as Windows names copies


def test_a_piece_in_brackets_beside_one_maku_has_named_is_still_one():
    # Only the first was filed: the other was open in another app, or left out.
    train = files("Quiet Hours (2015) - S00E02 - The Night Train - pt1", "The Night Train (2)")

    assert pieces_of(train, TRAIN) == {1: 1, 2: 2}


@pytest.mark.parametrize(
    ("one", "other", "story"),
    [
        (file("Quiet Hours - S01E05", 44), file("Quiet Hours - 05 (2)", 42), LOW_WATER),
        (file("Quiet Hours - S01E05", 44), file("Quiet Hours - S01E05 old", 20), LOW_WATER),
        (file("Quiet Hours - S01E05"), file("Quiet Hours - 05 (2)"), LOW_WATER),
        (file("Quiet Hours - S01E05", 30), file("Quiet Hours - S01E05 TV", 32), LOW_WATER),
        (file("The Night Train", 30), file("The Night Train (2)", 29), TRAIN),
        (file("The Night Train", 15, 900), file("The Night Train (2)", 15, 900), TRAIN),
        (file("Northern Lights (2004)", 97), file("Northern Lights (2004) (2)", 93), LIGHTS),
        (file(r"Disc 2\Northern Lights", 97), file(r"Disc 4\Northern Lights", 95), LIGHTS),
        (file("Quiet Hours - S01E05", 44), file("Quiet Hours - S01E05 - Part 1", 44), LOW_WATER),
        (file("Night Train 1 [DVD]"), file("night.train.01.720p"), TRAIN),
    ],
)
def test_a_copy_may_be_set_aside(one: File, other: File, story: Story):
    assert is_copy(other, one, story)


@pytest.mark.parametrize(
    ("kept", "other", "story"),
    [
        # Neither is long enough to be all of it.
        (file("Quiet Hours - S01E05 dawn", 22), file("Quiet Hours - S01E05 dusk", 22), LOW_WATER),
        # The one kept is shorter: a better picture, but only a part.
        (file("Quiet Hours - S01E05 1080p", 30), file("Quiet Hours - S01E05", 44), LOW_WATER),
        (file("Quiet Hours - S01E05", 44), file("Quiet Hours - S01E05 long", 88), LOW_WATER),
        # Their names differ by a number, or one says a piece and the other doesn't.
        (file("The Night Train 1", 24), file("The Night Train 2", 23), Story("X", 24, film=True)),
        (file("disc2_title04"), file("disc2_title05"), TRAIN),
        (file("The Night Train", 30), file("The Night Train - Part 2", 30), TRAIN),
        (file("The Night Train"), file("The Night Train (2)"), TRAIN),
        (file("Quiet Hours - S01E05"), file("Quiet Hours - S01E05 - The Tide Part 1"), LOW_WATER),
        (file(r"CD1\Quiet Hours - S01E05"), file(r"CD2\Quiet Hours - S01E05"), LOW_WATER),
    ],
)
def test_a_file_that_may_hold_something_else_is_no_copy(kept: File, other: File, story: Story):
    assert not is_copy(other, kept, story)


def test_copies_of_a_piece_are_as_long_as_each_other():
    # Two releases can cut an episode at different places.
    first, longer = file("The Night Train - Part 1", 15), file("The Night Train CD1", 18)

    assert not is_copy(first, longer, TRAIN, 1)
    assert is_copy(first, file("The Night Train CD1", 15.2), TRAIN, 1)
    assert is_copy(first, file("The Night Train CD1"), TRAIN, 1)  # one that can't be read
