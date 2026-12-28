"""Reading file names: made-up series and films, named the ways releases, rips and people name
them."""

import subprocess
import sys
from datetime import date
from pathlib import PureWindowsPath
from typing import Any

import pytest

from maku.core import scene
from maku.core.names import (
    Kind,
    ParsedName,
    counted_as,
    parse_name,
    pieces_of_one,
)
from maku.core.words import normalize


def parsed(path: str) -> ParsedName:
    return parse_name(PureWindowsPath(path))


class TestPieces:
    """An episode, a special or a film in several files, and one of several of a name."""

    @pytest.mark.parametrize(
        ("name", "piece"),
        [
            ("Market Street - The Night of the Flood - Part 2", 2),
            ("Market Street - The Night of the Flood CD1", 1),
            ("Market Street - S00E05b - The Tram Returns", 2),
            ("Market Street - The Night of the Flood (2 of 3)", 2),
            ("Market Street - The Night of the Flood (2)", None),  # a copy, as often
            ("Market Street - Special 02", None),
        ],
    )
    def test_a_name_says_which_piece_it_is(self, name: str, piece: int | None):
        assert parsed(rf"D:\Videos\Market Street\Specials\{name}.mkv").piece == piece

    def test_a_specials_last_number_may_be_its_own_or_the_shows(self):
        special = parsed(r"D:\Videos\Market Street\Specials\Street Party Special 2.mkv")

        assert (special.kind, special.episode) == (Kind.SPECIAL, 2)
        assert special.episode_title == "Street Party Special 2"
        piece = parsed(r"D:\Videos\Market Street\Specials\The Night of the Flood 2 of 3.mkv")
        assert (piece.episode, piece.piece) == (None, 2)
        show = parsed(r"D:\Videos\Market Street\Specials\Market Street Special 2.mkv")
        assert (show.episode, show.episode_title) == (2, None)

    @pytest.mark.parametrize(
        ("one", "other", "together"),
        [
            ("Starfall (1988) CD1", "Starfall (1988) CD2", True),
            ("Starfall (1988) CD1", "Starfall (1988) CD1", False),
            ("Starfall (1988) CD1", "Northern Lights (2006) CD2", False),
            ("Starfall (1988)", "Starfall (1988) CD2", False),
            ("Market Street - S00E05a", "Market Street - S00E05b", True),
            ("Market Street - S00E05a", "Market Street - S00E06b", False),
        ],
    )
    def test_which_files_are_pieces_of_one(self, one: str, other: str, together: bool):
        first, second = (parsed(rf"D:\Videos\Downloads\{name}.mkv") for name in (one, other))

        assert pieces_of_one(first, second) is together

    @pytest.mark.parametrize(
        ("name", "counted"),
        [
            ("Market Street - Street Party Special 2", "street party special"),
            ("Market Street - The Night of the Flood - Part 2", "the night of the flood"),
            ("Market Street - The Night of the Flood", "the night of the flood"),
            ("Market Street - S00E05", ""),  # the release's count, of whatever it is
        ],
    )
    def test_what_several_specials_of_a_release_count(self, name: str, counted: str):
        assert counted_as(parsed(rf"D:\Videos\Market Street\Specials\{name}.mkv")) == counted


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (
            r"D:\Videos\Downloads\[Group] Glass Orchard - 001 [480p].mkv",
            {
                "title": "Glass Orchard",
                "episode": 1,
                "group": "Group",
                "height": 480,
                "folder_title": None,
            },
        ),
        (
            r"D:\Videos\Downloads\[BD] Glass_Orchard_-_01_(720p).mkv",
            {"title": "Glass Orchard", "episode": 1, "height": 720, "group": None},
        ),
        (r"D:\Videos\Downloads\Quiet Hours 01.avi", {"title": "Quiet Hours", "episode": 1}),
        (
            r"D:\Videos\Downloads\[GRP] Quiet_Hours_07 (720p).mkv",
            {"title": "Quiet Hours", "episode": 7, "group": "GRP", "height": 720},
        ),
        (r"D:\Videos\Downloads\harbour_03.mp4", {"title": "harbour", "episode": 3}),
        (
            r"D:\Videos\[Group] The Harbour Line - 01 (1080p) [ABCD1234].mkv",
            {"title": "The Harbour Line", "episode": 1, "group": "Group", "height": 1080},
        ),
        (
            r"D:\Videos\[Some-Group] Glass Orchard - 20 [1080p][Multiple Subtitle].mkv",
            {"title": "Glass Orchard", "episode": 20, "group": "Some-Group"},
        ),
        (
            r"D:\Videos\[Group]_Northern_Coast_Patrol_01_(640x480_DVD_h264)_[ABCD1234].mkv",
            {"title": "Northern Coast Patrol", "episode": 1, "height": 480},
        ),
        (
            r"D:\Videos\Glass Orchard - 01v2.mkv",
            {"title": "Glass Orchard", "episode": 1, "version": 2},
        ),
        (
            r"D:\Videos\Market Street\Market Street 112.avi",
            {"title": "Market Street", "episode": 112},
        ),
        (
            r"D:\Videos\[Group] Market Street - 64 (DVD 576p).mkv",
            {"title": "Market Street", "episode": 64, "height": 576},
        ),
    ],
)
def test_names_with_absolute_episode_numbers(path: str, expected: dict[str, Any]):
    result = parsed(path)

    assert result.kind == Kind.EPISODE
    assert {key: getattr(result, key) for key in expected} == expected


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (
            r"D:\Videos\TV\The Harbour Line (2019)\Season 01"
            r"\The Harbour Line (2019) - S01E05.mkv",
            {
                "title": "The Harbour Line",
                "year": 2019,
                "season": 1,
                "episode": 5,
                "folder_season": 1,
            },
        ),
        (
            r"D:\Videos\Glass Orchard\Season 01\Glass Orchard - S01E01 - The First Frost.mkv",
            {"season": 1, "episode": 1, "episode_title": "The First Frost"},
        ),
        (
            r"D:\Videos\[Group] Quiet Hours S2 - 01 [720p].mkv",
            {"title": "Quiet Hours", "season": 2, "episode": 1},
        ),
        (
            r"D:\Videos\Market.Street.S01E131.1080p.BluRay.x264-GROUP.mkv",
            {"title": "Market Street", "season": 1, "episode": 131, "episode_title": None},
        ),
    ],
)
def test_season_and_episode_names(path: str, expected: dict[str, Any]):
    result = parsed(path)

    assert result.kind == Kind.EPISODE
    assert {key: getattr(result, key) for key in expected} == expected


def test_a_year_in_brackets_is_a_year_not_a_season():
    result = parsed(r"D:\Videos\[Group] The Harbour Line (2019) - 14 [BD 1080p Hi10 FLAC].mkv")

    assert (result.title, result.year, result.season, result.episode) == (
        "The Harbour Line",
        2019,
        None,
        14,
    )


def test_episode_titles_are_kept():
    result = parsed(r"D:\Videos\Glass Orchard\Glass Orchard - 001 - The Well.mkv")

    assert (result.title, result.episode, result.episode_title) == ("Glass Orchard", 1, "The Well")


def test_a_title_with_final_in_its_episode_title_keeps_both():
    result = parsed(r"D:\Videos\Market Street - 98 - The Final Battle.mkv")

    assert (result.title, result.episode, result.episode_title) == (
        "Market Street",
        98,
        "The Final Battle",
    )


def test_two_episodes_in_one_file():
    result = parsed(r"D:\Videos\Glass Orchard - 01-02 [720p].mkv")

    assert (result.episode, result.episode_end) == (1, 2)


def test_a_part_number_is_kept_though_anitopy_drops_it():
    # Season 3 Part 2 numbers its episodes from 1 again, so "Part 2" decides where they go.
    result = parsed(r"D:\Videos\[Group] The Harbour Line S3 Part 2 - 03 (1080p).mkv")

    assert (result.title, result.season, result.part, result.episode) == (
        "The Harbour Line",
        3,
        2,
        3,
    )
    assert parsed(r"D:\Videos\The Harbour Line S3 - 03.mkv").part is None
    assert parsed(r"D:\Videos\Glass Orchard\Glass Orchard - 05 - Part of It.mkv").part is None


@pytest.mark.parametrize(
    "name", ["Glass Orchard - Episode 05 - The Well.mkv", "Glass Orchard EP 5 - The Well.mkv"]
)
def test_words_like_episode_are_not_part_of_the_title(name: str):
    result = parsed(rf"D:\Videos\Glass Orchard\{name}")

    assert (result.title, result.episode, result.episode_title) == ("Glass Orchard", 5, "The Well")


def test_a_show_named_with_a_word_some_shows_use_for_episodes_keeps_it():
    result = parsed(r"D:\Videos\The Session\The Session - 05.mkv")

    assert (result.title, result.episode) == ("The Session", 5)


class TestFolders:
    def test_a_bare_episode_number_takes_show_year_and_season_from_its_folders(self):
        result = parsed(r"D:\Videos\TV\The Harbour Line (2019)\Season 03\05.mkv")

        assert result.title is None
        assert (result.folder_title, result.year, result.folder_season, result.episode) == (
            "The Harbour Line",
            2019,
            3,
            5,
        )
        assert result.best_title == "The Harbour Line"

    def test_absolute_numbers_keep_the_season_folder_apart(self):
        result = parsed(r"D:\Videos\Soaps\Market Street\Season 07\Market Street - 143 [720p].mkv")

        assert (result.title, result.season, result.folder_season, result.episode) == (
            "Market Street",
            None,
            7,
            143,
        )
        assert result.folder_title == "Market Street"

    def test_a_specials_folder_is_season_zero(self):
        result = parsed(r"D:\Videos\TV\Quiet Hours (2015)\Specials\Quiet Hours (2015) - S00E01.mkv")

        assert (result.season, result.folder_season, result.kind) == (0, 0, Kind.SPECIAL)

    @pytest.mark.parametrize("folder", ["Downloads", "Videos", "TV", "Extras", "New folder"])
    def test_general_folders_are_not_titles(self, folder: str):
        assert parsed(rf"D:\{folder}\01.mkv").folder_title is None

    def test_a_file_at_the_top_of_a_drive_has_no_folder_title(self):
        assert parsed(r"D:\Glass Orchard 01.mkv").folder_title is None


class TestKinds:
    def test_a_name_without_an_episode_number_is_a_movie(self):
        result = parsed(r"D:\Videos\Movies\The Lantern Keeper.avi")

        assert (result.kind, result.title, result.episode) == (
            Kind.MOVIE,
            "The Lantern Keeper",
            None,
        )

    def test_movie_in_the_name_marks_a_movie(self):
        result = parsed(r"D:\Videos\Downloads\Glass Orchard Movie.mkv")

        assert (result.kind, result.title) == (Kind.MOVIE, "Glass Orchard")

    def test_the_movie_goes_as_a_whole(self):
        result = parsed(r"D:\Videos\Movies\Glass Orchard - The Movie (2019).mkv")

        assert (result.kind, result.title, result.year) == (Kind.MOVIE, "Glass Orchard", 2019)

    def test_a_year_and_no_episode_is_a_movie(self):
        result = parsed(r"D:\Videos\[Group] Glass Orchard - The Last Harvest (2018) [1080p].mkv")

        assert (result.kind, result.title, result.year) == (
            Kind.MOVIE,
            "Glass Orchard - The Last Harvest",
            2018,
        )

    def test_a_movie_title_with_brackets_survives(self):
        result = parsed(r"D:\Videos\Signal 1.11 The Way (Not) Taken (2007).mkv")

        assert (result.kind, result.title, result.year) == (
            Kind.MOVIE,
            "Signal 1.11 The Way (Not) Taken",
            2007,
        )

    @pytest.mark.parametrize(
        "name", ["Quiet Hours Special 01.mkv", "Quiet Hours - Specials - 01.mkv"]
    )
    def test_a_special_says_so(self, name: str):
        result = parsed(rf"D:\Videos\{name}")

        assert (result.kind, result.title, result.episode) == (Kind.SPECIAL, "Quiet Hours", 1)

    @pytest.mark.parametrize(
        ("name", "title"),
        [
            ("The Special Ones Special 05.mkv", "The Special Ones"),
            ("Special Branch Special 05.mkv", "Special Branch"),
            ("Special Branch - Special 05.mkv", "Special Branch"),
            ("Special Branch SP05.mkv", "Special Branch"),
        ],
    )
    def test_a_special_of_a_show_with_the_word_in_its_name_is_a_special(
        self, name: str, title: str
    ):
        # The show's own "Special" is its name's; the one after it says what the file is.
        result = parsed(rf"D:\TV\{name}")

        assert (result.kind, result.title, result.episode) == (Kind.SPECIAL, title, 5)

    @pytest.mark.parametrize(
        ("name", "kind"),
        [
            ("Glass Orchard - Film.mkv", Kind.MOVIE),
            ("Glass Orchard - Trailer.mkv", Kind.EXTRA),
            ("Glass Orchard - Menu.mkv", Kind.EXTRA),
        ],
    )
    def test_a_kind_named_after_a_dash_at_the_end_is_the_files(self, name: str, kind: Kind):
        result = parsed(rf"D:\Videos\Glass Orchard\{name}")

        assert (result.kind, result.title) == (kind, "Glass Orchard")

    @pytest.mark.parametrize(
        ("name", "kind", "title"),
        [
            ("A Very Special Harbour (2015).mkv", Kind.MOVIE, "A Very Special Harbour"),
            ("Movie Night (2010).mkv", Kind.MOVIE, "Movie Night"),
            ("Glass Orchard Movie Night - 05.mkv", Kind.EPISODE, "Glass Orchard Movie Night"),
            (
                "Glass Orchard Special Edition - 05.mkv",
                Kind.EPISODE,
                "Glass Orchard Special Edition",
            ),
        ],
    )
    def test_a_word_for_a_kind_inside_a_title_is_the_titles_own(
        self, name: str, kind: Kind, title: str
    ):
        result = parsed(rf"D:\Videos\{name}")

        assert (result.kind, result.title) == (kind, title)

    @pytest.mark.parametrize(
        ("name", "title"),
        [
            ("A Harbour Ending (2019).mkv", "A Harbour Ending"),
            ("The Ending (2019).mkv", "The Ending"),
            ("Opening Night Blues (2007).mkv", "Opening Night Blues"),
            ("Must See TV (2010).mkv", "Must See TV"),
        ],
    )
    def test_words_anitopy_reads_as_other_kinds_of_video_are_part_of_the_name(
        self, name: str, title: str
    ):
        # anitopy takes "Ending", "Opening" and "TV" for kinds of video of its own; here they're
        # a film's words.
        result = parsed(rf"D:\Videos\Movies\{name}")

        assert (result.kind, result.title) == (Kind.MOVIE, title)

    def test_a_creditless_ending_is_an_extra(self):
        result = parsed(r"D:\Videos\[Group] Glass Orchard - Creditless Ending [1080p].mkv")

        assert result.kind is Kind.EXTRA

    def test_dvd_files_are_recognised(self):
        result = parsed(r"D:\Videos\Old DVDs\VTS_02_1.VOB")

        assert (result.kind, result.title, result.episode) == (Kind.DVD, None, None)


class TestExtras:
    """Extras as media server apps file them: in a folder of their own, beside a film or in a
    season's folder, or named with their kind after a dash. They're never looked up."""

    @pytest.mark.parametrize(
        "path",
        [
            r"D:\Videos\Movies\Starfall (2008)\Extras\Trailer.mkv",
            r"D:\Videos\Movies\Starfall (2008)\Extras\Trailer 1.mkv",
            r"D:\Videos\Movies\Starfall (2008)\Featurettes\Behind the Scenes.mkv",
            r"D:\Videos\Movies\Starfall (2008)\Behind The Scenes\Building the Ship.mkv",
            r"D:\Videos\Movies\Starfall (2008)\Deleted Scenes\The Lost Farewell.mkv",
            r"D:\Videos\Movies\Starfall (2008)\Interviews\The Director.mkv",
            r"D:\Videos\Movies\Starfall (2008)\Scenes\The Launch.mkv",
            r"D:\Videos\Movies\Starfall (2008)\Shorts\Starfall Zero.mkv",
            r"D:\Videos\Movies\Starfall (2008)\TRAILERS\Teaser 2.mkv",
            r"D:\Videos\Movies\Starfall (2008)\other\Premiere Night.mkv",
            r"D:\Videos\TV\Glass Orchard (2012)\Season 01\Extras\Glass Orchard - S01E01.mkv",
            r"D:\Videos\TV\Glass Orchard (2012)\Season 01\Other\Bloopers.mkv",
            r"D:\Videos\TV\Glass Orchard (2012)\Other\Bloopers.mkv",
            r"D:\Videos\TV\Glass Orchard (2012)\Featurettes\Glass Orchard - 01.mkv",
            r"D:\Videos\Extras\Starfall Premiere.mkv",
        ],
    )
    def test_a_video_in_a_folder_of_extras_is_an_extra(self, path: str):
        assert parsed(path).kind is Kind.EXTRA

    @pytest.mark.parametrize(
        "name",
        [
            "Starfall (2008)-trailer.mkv",
            "Starfall (2008)-Trailer (2).mkv",
            "Starfall (2008)-featurette.mkv",
            "Building the Ship-behindthescenes.mkv",
            "The Lost Farewell-deleted.mkv",
            "The Director-interview.mkv",
            "The Launch-scene.mkv",
            "Starfall Zero-short.mkv",
            "Premiere Night-other.mkv",
        ],
    )
    def test_a_video_named_with_its_kind_of_extra_is_an_extra(self, name: str):
        assert parsed(rf"D:\Videos\Movies\Starfall (2008)\{name}").kind is Kind.EXTRA

    @pytest.mark.parametrize(
        "path",
        [
            r"Starfall (2008)\Trailer.mkv",
            r"Starfall (2008)\trailer 2.mkv",
            r"Starfall (2008)\Behind the Scenes.mkv",
            r"Starfall (2008)\Commentary.mkv",
            r"Glass Orchard\Season 03\Trailer 2.mkv",
            r"Glass Orchard\Season 03\Teaser.mkv",
            r"Glass Orchard\Season 03\Bonus 1.mkv",
            r"Glass Orchard\Season 03\Deleted Scene 03.mkv",
            r"Glass Orchard\Season 03\deleted.scenes.1080p.mkv",
            r"Glass Orchard\Specials\Trailer 2.mkv",
        ],
    )
    def test_a_video_called_by_its_kind_of_extra_alone_is_an_extra(self, path: str):
        assert parsed(rf"D:\Videos\{path}").kind is Kind.EXTRA

    @pytest.mark.parametrize(
        ("path", "kind"),
        [
            (r"Interview (2007)\Interview.mkv", Kind.MOVIE),  # the film's own name
            (r"Extras (2005)\Season 1\Extras 02.mkv", Kind.EPISODE),  # and a show's
            (r"Movies\Comedy\Interview.mkv", Kind.MOVIE),  # a library's folder says nothing
            (r"Glass Orchard\Season 1\05 - Interview.mkv", Kind.EPISODE),
            (r"Glass Orchard\Season 1\Interview - S01E05.mkv", Kind.EPISODE),
            (r"Glass Orchard\Season 1\The Interview.mkv", Kind.EPISODE),
            (r"Glass Orchard\Specials\Making Of.mkv", Kind.SPECIAL),  # its show may list it
            (r"Glass Orchard\Specials\Deleted Scenes.mkv", Kind.SPECIAL),
        ],
    )
    def test_but_not_a_film_or_an_episode_called_so(self, path: str, kind: Kind):
        assert parsed(rf"D:\Videos\{path}").kind is kind

    @pytest.mark.parametrize(
        "path",
        [
            r"D:\Videos\Other\Northern Lights (2004).mkv",
            r"D:\Videos\Movies\Shorts\Paper Kites (1999).mkv",
            r"D:\Scenes\The Lantern Keeper (2016).mkv",
            r"D:\Videos\Movies\Trailer Park Nights (2009).mkv",
            r"D:\Videos\Movies\A Short Goodbye (2010).mkv",
            # A library's own folders, by kind of film, keep films in such folders too.
            r"D:\Media\Animation\Shorts\Paper Kites (1999).mkv",
            r"D:\Videos\Drama\Other\Northern Lights (2004).mkv",
            r"D:\Videos\Nature\Scenes\The Lantern Keeper (2016).mkv",
        ],
    )
    def test_a_film_in_a_librarys_own_folder_of_such_a_name_is_a_film(self, path: str):
        # "Other", "Shorts" and "Scenes" hold extras only inside a title's own folder (one with
        # its year, or a season's), and a word for an extra is one only at the end of a name,
        # after a dash.
        assert parsed(path).kind is Kind.MOVIE

    @pytest.mark.parametrize(
        "path",
        [r"D:\Media\Animation\Shorts\05.mkv", r"D:\Videos\Scenes\05.mkv"],
    )
    def test_a_librarys_folder_of_such_a_name_names_no_title(self, path: str):
        assert parsed(path).folder_title is None


class TestNumberedFilmsAndSpecials:
    """A whole series' release numbers its films and specials: "The Harbour Line - Movie 01 -
    Fog Bound". The number counts the release's films, so a film goes by its own name."""

    FOLDER = r"D:\Videos\THE HARBOUR LINE (2019-2026) - The COMPLETE Series\2a. Movies (2020-2025)"

    @pytest.mark.parametrize(
        ("name", "title", "year"),
        [
            (
                "The Harbour Line - Movie 01 - Fog Bound (2020 BluRay - 1080p TRI AUDIO).mkv",
                "The Harbour Line: Fog Bound",
                2020,
            ),
            (
                "The Harbour Line - Movie 02 - Storm, The Night Crossing (2021 BluRay - 1080p TRI"
                " AUDIO).mkv",
                "The Harbour Line: Storm, The Night Crossing",
                2021,
            ),
            (
                "The Harbour Line - Movie 03b - High Water, UNCut (2022 BluRay - 1080p DUAL"
                " AUDIO).mkv",
                "The Harbour Line: High Water",
                2022,
            ),
            (
                "The Harbour Line - Movie 04a (Theatrical Cut) - Return 'H' aka Homecoming (2023"
                " BluRay - 1080p DUAL AUDIO).mkv",
                "The Harbour Line: Return 'H'",
                2023,
            ),
            (
                "The Harbour Line - Movie 04b (Captain's Special Edition) - Return 'H' (2024"
                " WebRip - 1080p ENG Audio).mp4",
                "The Harbour Line: Return 'H'",
                2024,
            ),
            (
                "The Harbour Line - Movie 05 - HL Northbound, Northwind Version (2025 BluRay -"
                " 1080p DUAL Audio).mkv",
                "The Harbour Line: HL Northbound, Northwind Version",
                2025,
            ),
        ],
    )
    def test_a_numbered_film_goes_by_its_own_name(self, name: str, title: str, year: int):
        result = parsed(rf"{self.FOLDER}\{name}")

        assert (result.kind, result.title, result.series, result.year) == (
            Kind.MOVIE,
            title,
            "The Harbour Line",
            year,
        )
        assert (result.episode, result.episode_title) == (None, None)

    def test_a_film_with_no_number_has_no_series_of_its_own(self):
        result = parsed(r"D:\Videos\Movies\Glass Orchard - The Movie (2019).mkv")

        assert (result.title, result.series) == ("Glass Orchard", None)

    def test_a_numbered_special_keeps_its_series_and_its_own_name(self):
        result = parsed(
            r"D:\Videos\THE HARBOUR LINE\3. TV Specials (2019-2025)\The Harbour Line - Special 02"
            r" - A Harbour Christmas (2021 BluRay - 1080p TRI Audio).mkv"
        )

        assert (result.kind, result.title, result.episode_title, result.dated) == (
            Kind.SPECIAL,
            "The Harbour Line",
            "A Harbour Christmas",
            2021,
        )

    def test_a_year_in_brackets_with_other_words_is_the_year(self):
        result = parsed(r"D:\Videos\Northern Lights (2004 BluRay - 1080p).mkv")

        assert (result.title, result.year) == ("Northern Lights", 2004)

    def test_a_span_of_years_is_no_year(self):
        assert parsed(r"D:\Videos\Northern Lights (2004-2019 BluRay).mkv").year is None


class TestNamesThatNeedAMatch:
    def test_a_group_and_an_episode_but_no_title(self):
        result = parsed(r"D:\Videos\Downloads\[subs] ep03 final.mkv")

        assert (result.title, result.episode, result.group, result.best_title) == (
            None,
            3,
            "subs",
            None,
        )

    def test_a_movie_named_movie(self):
        result = parsed(r"D:\Videos\Misc\movie_final_v2.mp4")

        assert (result.kind, result.title, result.version) == (Kind.MOVIE, None, 2)

    @pytest.mark.parametrize("name", ["Ep.mkv", "Episode.mkv", "Vol.mkv"])
    def test_a_name_anitopy_trips_over_still_has_its_folders(self, name: str):
        result = parsed(rf"D:\Videos\Glass Orchard\{name}")

        assert (result.folder_title, result.episode) == ("Glass Orchard", None)


class TestCopies:
    @pytest.mark.parametrize(
        "name",
        [
            "Market Street 042 (copy).mkv",
            "Market Street 042 - Copy.mkv",
            "Market Street 042 - Copy (2).mkv",
            "Market Street 042 (2).mkv",
        ],
    )
    def test_copies_are_marked_and_still_read(self, name: str):
        result = parsed(rf"D:\Videos\Market Street\{name}")

        assert (result.title, result.episode, result.is_copy, result.group) == (
            "Market Street",
            42,
            True,
            None,
        )

    def test_makus_own_keep_both_names_are_copies(self):
        result = parsed(
            r"D:\TV\The Harbour Line (2019)\Season 01\The Harbour Line (2019) - S01E05 (2).mkv"
        )

        assert (result.is_copy, result.season, result.episode) == (True, 1, 5)

    def test_an_ordinary_name_is_not_a_copy(self):
        assert parsed(r"D:\Videos\Quiet Hours 01.avi").is_copy is False


def test_parsing_from_many_threads_at_once_gives_the_same_answers():
    from concurrent.futures import ThreadPoolExecutor

    paths = [
        r"D:\Videos\[Group] Glass Orchard - 001 [480p].mkv",
        r"D:\Videos\[Group] Market Street (2011) - 148 [BD 1080p Hi10 FLAC].mkv",
    ] * 200
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(parsed, paths))

    assert {(r.title, r.episode) for r in results} == {("Glass Orchard", 1), ("Market Street", 148)}


@pytest.mark.parametrize(
    "name", ["Northern Lights (2004).cd2.avi", "Northern Lights (2004) - disc 2.mkv"]
)
def test_a_films_part_isnt_part_of_its_title(name: str):
    result = parsed(rf"D:\Videos\Movies\{name}")

    assert (result.kind, result.title, result.year, result.episode) == (
        Kind.MOVIE,
        "Northern Lights",
        2004,
        None,
    )


PACK = (
    r"F:\Videos\[Group] La Ligne du Port (The Harbour Line) (S01-S03+Movies+Specials) [BD]"
    r" [Dual Audio][1080p][HEVC 10bit x265][AAC][Eng Sub]"
)


class TestReleasePacks:
    """A whole show in one release: its seasons in folders named after it, its films and
    specials numbered and named after the show, its creditless openings beside them."""

    def test_a_season_folder_named_after_its_show_gives_the_season_and_the_show(self):
        season = r"[Group] The Harbour Line Season 02"
        result = parsed(rf"{PACK}\{season}\[Group] The Harbour Line - 14.mkv")

        assert (result.title, result.folder_title, result.folder_season, result.episode) == (
            "The Harbour Line",
            "The Harbour Line",
            2,
            14,
        )

    @pytest.mark.parametrize(
        ("folder", "season"),
        [
            ("Glass Orchard Season 3", 3),
            ("Quiet Hours 2nd Season", 2),
            ("Market Street S2", 2),
            ("Market Street - Season 02 [BD 1080p]", 2),
        ],
    )
    def test_season_folders_name_their_show_in_many_ways(self, folder: str, season: int):
        result = parsed(rf"D:\Videos\{folder}\01.mkv")

        assert (result.folder_season, result.episode) == (season, 1)
        assert result.folder_title is not None
        assert "season" not in result.folder_title.casefold()

    def test_a_release_packs_folder_is_read_for_the_shows_names(self):
        result = parsed(rf"{PACK}\01.mkv")

        assert result.folder_title == "La Ligne du Port (The Harbour Line)"

    @pytest.mark.parametrize(
        ("folder", "title"),
        [
            ("Glass Orchard [Winter Harvest]", "Glass Orchard [Winter Harvest]"),
            ("[Quiet Hours]", "Quiet Hours"),
            ("Glass Orchard (Complete Series) [BD 1080p] [Dual Audio]", "Glass Orchard"),
            ("[Group]_Glass_Orchard_[1080p]", "Glass Orchard"),
        ],
    )
    def test_a_folders_brackets_go_only_when_they_hold_a_releases_words(
        self, folder: str, title: str
    ):
        assert parsed(rf"D:\Videos\{folder}\01.mkv").folder_title == title

    def test_a_folders_own_marks_stay(self):
        # A name's own marks, as the show writes them.
        show = "Signal -Lost Before Dawn- (2016)"
        result = parsed(rf"D:\Videos\TV\{show}\Season 02\{show} - S02E01.mkv")

        assert (result.folder_title, result.year) == ("Signal -Lost Before Dawn-", 2016)

    @pytest.mark.parametrize(
        "folder",
        [
            "Glass Orchard (Season 2)",
            "Glass Orchard [S2]",
            "Glass Orchard (2nd Season)",
            r"Glass Orchard\(Season 2)",
            r"Glass Orchard\Season 2 [1080p]",
        ],
    )
    def test_a_season_in_a_folders_brackets_is_its_season(self, folder: str):
        result = parsed(rf"D:\Videos\{folder}\01.mkv")

        assert (result.folder_title, result.folder_season) == ("Glass Orchard", 2)

    def test_a_folder_of_a_shows_seasons_gives_no_season(self):
        result = parsed(r"D:\Videos\Glass Orchard S01-S02\Glass Orchard - 05.mkv")

        assert (result.folder_title, result.folder_season) == ("Glass Orchard", None)

    @pytest.mark.parametrize(
        ("name", "title"),
        [
            ("[Group] The Harbour Line Movie 01 - Fog Bound.mkv", "Fog Bound"),
            (
                "[Group] The Harbour Line Movie 03 - Return to the Harbour.mkv",
                "Return to the Harbour",
            ),
            ("[Group] The Harbour Line Movie 04 - Captain's Log.mkv", "Captain's Log"),
        ],
    )
    def test_a_numbered_film_without_a_dash_before_movie(self, name: str, title: str):
        result = parsed(rf"{PACK}\[Group] The Harbour Line Movies\{name}")

        assert (result.kind, result.title, result.series) == (
            Kind.MOVIE,
            f"The Harbour Line: {title}",
            "The Harbour Line",
        )
        # The release's folder names the show, above its films' own.
        assert result.folder_title == "La Ligne du Port (The Harbour Line)"

    @pytest.mark.parametrize(
        ("folder", "title", "kind"),
        [
            (r"D:\Videos\Glass Orchard\Glass Orchard Specials", "Glass Orchard", Kind.SPECIAL),
            (r"D:\Videos\Quiet Hours Specials", "Quiet Hours", Kind.SPECIAL),
            (r"D:\Videos\Show (2019) - Specials", "Show", Kind.SPECIAL),
            (r"D:\Videos\TV Specials", None, Kind.SPECIAL),
            (
                r"D:\Videos\The Harbour Line (2019)\3. TV Specials (2019-2025)",
                "The Harbour Line",
                Kind.SPECIAL,
            ),
            (
                r"D:\Videos\Glass Orchard\Glass Orchard Movies",
                "Glass Orchard Movie 5",
                Kind.MOVIE,
            ),
            # Which film a bare number is in a library's folder, nothing says: it waits.
            (r"D:\Videos\TV Movies", None, Kind.MOVIE),
        ],
    )
    def test_a_folder_of_films_or_specials_says_what_a_bare_number_in_it_is(
        self, folder: str, title: str | None, kind: Kind
    ):
        # The show is the folder above's, or the folder's own first words when there's none
        # (but not "TV" of "TV Specials"). A release counts its films and specials its own way,
        # so the folder is no season 0.
        result = parsed(rf"{folder}\05.mkv")

        assert (result.kind, result.best_title, result.folder_season) == (kind, title, None)

    def test_a_folder_of_specials_leaves_a_named_file_as_it_is(self):
        result = parsed(r"D:\Videos\Glass Orchard\Glass Orchard Specials\Glass Orchard - 05.mkv")

        assert (result.kind, result.title, result.episode) == (Kind.EPISODE, "Glass Orchard", 5)

    @pytest.mark.parametrize(
        "folder",
        [
            "[Group] Glass Orchard + Specials [BD][Dual Audio][1080p]",
            "Lamplighters! & Specials",
            "Glass Orchard and Specials",
            "Market Street with Movies",
        ],
    )
    def test_a_folder_of_a_show_and_its_specials_holds_its_episodes(self, folder: str):
        result = parsed(rf"D:\Videos\{folder}\05.mkv")

        assert (result.kind, result.episode) == (Kind.EPISODE, 5)

    @pytest.mark.parametrize(
        ("folder", "title"),
        [
            ("Q S2", "Q"),  # a show's name can be one letter
            ("Tide Specials", "Tide"),
            ("The Specials", None),
            ("2a. Movies (2020-2025)", None),
        ],
    )
    def test_a_folders_first_words_name_a_show_unless_they_cant(self, folder: str, title: str):
        assert parsed(rf"D:\Videos\{folder}\05.mkv").folder_title == title

    def test_a_folder_of_specials_doesnt_change_a_name_that_says_what_it_is(self):
        result = parsed(
            r"D:\Videos\Glass Orchard\Glass Orchard Specials\Glass Orchard - The Movie.mkv"
        )

        assert result.kind is Kind.MOVIE

    @pytest.mark.parametrize(
        ("name", "title", "series"),
        [
            (
                "Glass Orchard: The Movie - Winter Harvest.mkv",
                "Glass Orchard: Winter Harvest",
                "Glass Orchard",
            ),
            ("The Movie - Winter Harvest.mkv", "The Movie - Winter Harvest", None),
        ],
    )
    def test_a_films_series_is_a_name(self, name: str, title: str, series: str | None):
        result = parsed(rf"D:\Videos\Glass Orchard\{name}")

        assert (result.kind, result.title, result.series) == (Kind.MOVIE, title, series)

    def test_a_film_named_after_its_series_without_a_number(self):
        result = parsed(r"D:\Videos\Glass Orchard Movie - Winter Harvest.mkv")

        assert (result.kind, result.title, result.series) == (
            Kind.MOVIE,
            "Glass Orchard: Winter Harvest",
            "Glass Orchard",
        )

    @pytest.mark.parametrize(
        ("name", "own"),
        [
            (
                "[Group] The Harbour Line Special - A Harbour Christmas.mkv",
                "A Harbour Christmas",
            ),
            (
                "[Group] The Harbour Line Special - Rescue! Rescue at Sea!.mkv",
                "Rescue! Rescue at Sea!",
            ),
            (
                "[Group] The Harbour Line Special - Make It! Do-or-Die Crossing, Part 1.mkv",
                "Make It! Do-or-Die Crossing, Part 1",
            ),
            (
                "[Group] The Harbour Line Special - HLB (Harbour League Baseball).mkv",
                "HLB (Harbour League Baseball)",
            ),
        ],
    )
    def test_a_named_special_is_its_shows_special_by_its_own_name(self, name: str, own: str):
        result = parsed(rf"{PACK}\[Group] The Harbour Line Specials\{name}")

        assert (result.kind, result.title, result.episode, result.episode_title) == (
            Kind.SPECIAL,
            "The Harbour Line",
            None,
            own,
        )
        # A release counts its specials its own way: their folder is no season 0.
        assert result.folder_season is None

    @pytest.mark.parametrize(
        ("name", "title", "number", "own"),
        [
            (
                "Quiet Hours Special - The Night Train - 02.mkv",
                "Quiet Hours",
                2,
                "The Night Train",
            ),
            (
                "[Group] Glass Orchard Special: Harvest XX - 02.mkv",
                "Glass Orchard",
                2,
                "Harvest XX",
            ),
        ],
    )
    def test_a_named_specials_episodes_keep_their_numbers(
        self, name: str, title: str, number: int, own: str
    ):
        result = parsed(rf"D:\Videos\{name}")

        assert (result.kind, result.title, result.episode, result.episode_title) == (
            Kind.SPECIAL,
            title,
            number,
            own,
        )

    @pytest.mark.parametrize(
        "name", ["Quiet Hours - Christmas Special.mkv", "Quiet.Hours.Christmas.Special.mkv"]
    )
    def test_a_special_named_after_its_show_with_the_word_last(self, name: str):
        result = parsed(rf"D:\TV\Quiet Hours\{name}")

        assert (result.kind, result.title, result.episode, result.episode_title) == (
            Kind.SPECIAL,
            "Quiet Hours",
            None,
            "Christmas Special",
        )

    @pytest.mark.parametrize(
        "name",
        [
            "The Harbour Line - Creditless Opening.mkv",
            "Glass Orchard - Non-Credit Opening.mkv",
            "Quiet Hours S2 - Creditless Ending 1.mkv",
            "[Group] Market Street - Noncredited Closing Titles [1080p].mkv",
        ],
    )
    def test_creditless_openings_and_endings_are_extras_however_named(self, name: str):
        assert parsed(rf"{PACK}\{name}").kind is Kind.EXTRA

    def test_an_episode_whose_title_has_credit_in_it_is_an_episode(self):
        result = parsed(r"D:\Videos\Show\Show - 01 - A Noncreditable Story.mkv")

        assert (result.kind, result.episode) == (Kind.EPISODE, 1)


class TestJapaneseNames:
    """Names in Japanese, as Japanese releases and recordings write them: 第01話 is episode 1,
    第2期 season 2; full-width letters and digits read as plain ones. Chinese names' 第01集 and
    第01话 are episodes too."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("港の灯 第01話.mkv", {"title": "港の灯", "episode": 1}),
            ("港の灯 第１話.mkv", {"title": "港の灯", "episode": 1}),
            (
                "硝子の果樹園 第01話 冬の始まり.mkv",
                {"title": "硝子の果樹園", "episode": 1, "episode_title": "冬の始まり"},
            ),
            ("港の灯 第2期 第05話.mkv", {"title": "港の灯", "season": 2, "episode": 5}),
            ("静かな時間 第二期 第三話.mkv", {"title": "静かな時間", "season": 2, "episode": 3}),
            (
                "[Group] 硝子の果樹園 #14 (1080p).mkv",
                {"title": "硝子の果樹園", "episode": 14},
            ),
            (
                f"Port{chr(0xFF1A)}港の灯 - 01.mkv",  # a full-width colon
                {"title": "Port:港の灯", "episode": 1},
            ),
            ("港口之光 第01集.mp4", {"title": "港口之光", "episode": 1}),
            ("玻璃果园 第01话.mkv", {"title": "玻璃果园", "episode": 1}),
        ],
    )
    def test_japanese_episode_and_season_markers(self, name: str, expected: dict[str, Any]):
        result = parsed(rf"D:\Videos\{name}")

        assert result.kind is Kind.EPISODE
        assert {key: getattr(result, key) for key in expected} == expected

    def test_a_recap_is_a_special(self):
        result = parsed(r"D:\Videos\港の灯 総集編.mkv")

        assert (result.kind, result.title) == (Kind.SPECIAL, "港の灯")

    def test_a_name_that_starts_with_a_groups_brackets_and_its_marks_too(self):
        result = parsed(r"D:\Videos\硝子の果樹園\【Group】 第01話 冬の始まり.mkv")

        assert (result.kind, result.best_title, result.episode) == (
            Kind.EPISODE,
            "硝子の果樹園",
            1,
        )

    @pytest.mark.parametrize(
        ("name", "season", "episode"),
        [("第01話 冬の始まり.mkv", None, 1), ("第2期 第05話 冬の始まり.mkv", 2, 5)],
    )
    def test_a_name_that_starts_with_its_marks_takes_its_show_from_the_folder(
        self, name: str, season: int | None, episode: int
    ):
        # What follows the episode's mark is its own title, not the show's.
        result = parsed(rf"D:\Videos\硝子の果樹園\{name}")

        assert (result.kind, result.best_title, result.season, result.episode) == (
            Kind.EPISODE,
            "硝子の果樹園",
            season,
            episode,
        )

    @pytest.mark.parametrize(
        "name", ["[Group] 【港の灯】 - 01 [1080p].mkv", "【港の灯】 第01話.mkv"]
    )
    def test_a_title_in_lenticular_brackets_is_the_title(self, name: str):
        # anitopy reads 【】 as a group's brackets; 【港の灯】 is the show's own name.
        result = parsed(rf"D:\Videos\{name}")

        assert (result.kind, result.title, result.episode) == (Kind.EPISODE, "港の灯", 1)

    def test_lenticular_brackets_beside_a_shows_folder_are_a_groups(self):
        result = parsed(r"D:\Videos\Minato no Akari\【GRP】 - 01.mkv")

        assert (result.best_title, result.episode) == ("Minato no Akari", 1)


class TestOddNames:
    def test_a_film_named_as_its_own_folder_keeps_its_number(self):
        result = parsed(r"D:\Videos\Movies\Paper Kites 2 (2003)\Paper Kites 2 (2003).mkv")

        assert (result.kind, result.title, result.year, result.episode) == (
            Kind.MOVIE,
            "Paper Kites 2",
            2003,
            None,
        )

    def test_a_film_in_a_folder_of_its_own_keeps_what_its_name_says_of_the_release(self):
        film = "Northern Lights (2004) [1080p]"
        result = parsed(rf"D:\Videos\Movies\{film}\{film}.mkv")

        assert (result.kind, result.title, result.year, result.height) == (
            Kind.MOVIE,
            "Northern Lights",
            2004,
            1080,
        )

    def test_a_numbered_film_in_a_folder_of_its_own_is_found_by_its_own_name(self):
        film = "The Harbour Line - Movie 01 - Fog Bound (2020)"
        result = parsed(rf"D:\Videos\Movies\{film}\{film}.mkv")

        assert (result.kind, result.title, result.series, result.year) == (
            Kind.MOVIE,
            "The Harbour Line: Fog Bound",
            "The Harbour Line",
            2020,
        )

    def test_a_circled_number_is_no_number(self):
        # It's a digit to Python, but not one int() reads.
        assert parsed(r"D:\Videos\Show\Show - ①.mkv").episode is None

    def test_only_full_width_letters_and_digits_are_read_as_plain(self):
        # "½" stays as it is, as the show's name has it: Apartment 3½.
        assert parsed(r"D:\Videos\Apartment 3½\Apartment 3½ - 01.mkv").title == "Apartment 3½"

    def test_a_title_ending_in_end_keeps_it(self):
        # anitopy reads "End" as a release's word, as in "- 12 END".
        result = parsed(r"D:\Videos\Tides of the End\Tides of the End - 01.mkv")

        assert (result.title, result.episode) == ("Tides of the End", 1)

    def test_scene_dots_dont_stay_in_the_title_nor_release_words_in_the_episodes(self):
        result = parsed(r"D:\Videos\Salt x Pepper\Salt.x.Pepper.S01E01.1080p.WEB.h264-GRP.mkv")

        assert (result.title, result.season, result.episode, result.episode_title) == (
            "Salt x Pepper",
            1,
            1,
            None,
        )


class TestSceneNames:
    """Series and films as releases name them: the title ends where the episode code, the year or
    the release's own words begin."""

    @pytest.mark.parametrize(
        ("path", "expected"),
        [
            (
                r"D:\Videos\TV\The.Harbour.Line.S01E02.1080p.WEB-DL.DDP5.1.H.264-GROUP.mkv",
                {"title": "The Harbour Line", "season": 1, "episode": 2, "episode_title": None},
            ),
            (
                r"D:\Videos\TV\glass.orchard.s01e05e06.1080p.bluray.x265-grp.mkv",
                {"title": "glass orchard", "season": 1, "episode": 5, "episode_end": 6},
            ),
            (
                r"D:\Videos\TV\Glass Orchard - S01E05-E06 - Two Wells.mkv",
                {"episode": 5, "episode_end": 6, "episode_title": "Two Wells"},
            ),
            (
                r"D:\Videos\TV\Show.Name.2019.S01E01.720p.HDTV.x264-GRP.mkv",
                {"title": "Show Name", "year": 2019, "season": 1, "episode": 1},
            ),
            (
                r"D:\Videos\TV\Harbour Line S03E08 Finale.mkv",
                {"title": "Harbour Line", "episode": 8, "episode_title": "Finale"},
            ),
            (
                r"D:\Videos\Movies\Starfall.2008.1080p.BluRay.x264-GROUP.mkv",
                {"kind": Kind.MOVIE, "title": "Starfall", "year": 2008, "height": 1080},
            ),
            (
                r"D:\Videos\Movies\Starfall.Ascent.2015.2160p.UHD.BluRay.REMUX.HDR.HEVC.Atmos-GRP.mkv",
                {"kind": Kind.MOVIE, "title": "Starfall Ascent", "year": 2015, "height": 2160},
            ),
            (
                r"D:\Videos\Movies\Starfall.2008.EXTENDED.1080p.BluRay.x264.mkv",
                {"kind": Kind.MOVIE, "title": "Starfall", "year": 2008},
            ),
            (
                r"D:\Videos\Movies\Starfall (2008) Director's Cut.mkv",
                {"kind": Kind.MOVIE, "title": "Starfall", "year": 2008},
            ),
            (
                r"D:\Videos\Burnt\Northern Lights 2004.mkv",
                {"kind": Kind.MOVIE, "title": "Northern Lights", "year": 2004},
            ),
            (  # a year followed by another is the title's
                r"D:\Videos\Movies\1958.2021.1080p.mkv",
                {"kind": Kind.MOVIE, "title": "1958", "year": 2021},
            ),
            (
                r"D:\Videos\Movies\Iron.Harbour.2049.2017.1080p.mkv",
                {"kind": Kind.MOVIE, "title": "Iron Harbour 2049", "year": 2017},
            ),
            (  # the release's folder, its words gone
                r"D:\Videos\Movies\Paper Kites 1999 DVDRip XviD-GROUP\paper.kites.1999.dvdrip.avi",
                {"kind": Kind.MOVIE, "title": "Paper Kites", "folder_title": "Paper Kites"},
            ),
            (
                r"D:\Videos\TV\Quiet.Hours.S02.1080p.BluRay.x264-GROUP\Quiet.Hours.S02E10.mkv",
                {"title": "Quiet Hours", "folder_title": "Quiet Hours", "folder_season": 2},
            ),
            (  # a title that's a word a release uses, before its year
                r"D:\Videos\Movies\The Web of Tides (2006).mkv",
                {"kind": Kind.MOVIE, "title": "The Web of Tides", "year": 2006},
            ),
        ],
    )
    def test_a_scene_names_parts(self, path: str, expected: dict[str, Any]):
        result = parsed(path)

        assert {key: getattr(result, key) for key in expected} == expected

    @pytest.mark.parametrize(
        ("name", "title", "episode"),
        [
            ("[Group] Market Street - 0770 [480p][001D1999].mkv", "Market Street", 770),
            ("[Group]_Market_Street_-_077_[ABCD2001].mkv", "Market Street", 77),
            ("Market Street - 077 (ABCD2001) [480p].mkv", "Market Street", 77),
            ("[Group] Starfall [BD 1080p][ABCD2001].mkv", "Starfall", None),
        ],
    )
    def test_a_checksum_holds_no_year(self, name: str, title: str, episode: int | None):
        result = parsed(rf"D:\Videos\{name}")

        assert (result.title, result.episode, result.year) == (title, episode, None)

    @pytest.mark.parametrize(
        "path",
        [
            r"D:\Videos\Movies\Starfall 2008 sample.mkv",
            r"D:\Videos\Movies\starfall.2008.1080p-sample.mkv",
            r"D:\Videos\Movies\Starfall (2008)\Sample\starfall.mkv",
        ],
    )
    def test_a_releases_sample_is_an_extra(self, path: str):
        assert parsed(path).kind is Kind.EXTRA


class TestDiscs:
    """A disc's own files, as a burnt DVD or a Blu-ray copied whole keeps them: the disc's folder
    names it."""

    @pytest.mark.parametrize(
        ("path", "title", "year"),
        [
            (r"D:\Videos\Burnt\NORTHERN_LIGHTS\VIDEO_TS\VTS_01_1.VOB", "NORTHERN LIGHTS", None),
            (
                r"D:\Videos\Burnt\NORTHERN_LIGHTS_DISC1\VIDEO_TS\VTS_02_3.VOB",
                "NORTHERN LIGHTS",
                None,
            ),
            (r"D:\Videos\Movies\Starfall (2008)\BDMV\STREAM\00000.m2ts", "Starfall", 2008),
            (r"D:\Videos\Starfall (2008)\VTS_01_1.VOB", "Starfall", 2008),
        ],
    )
    def test_a_discs_folder_names_it(self, path: str, title: str, year: int | None):
        result = parsed(path)

        assert (result.kind, result.folder_title, result.year) == (Kind.DVD, title, year)

    def test_a_library_folder_names_no_disc(self):
        assert parsed(r"D:\Videos\DVDs\VIDEO_TS\VTS_01_1.VOB").best_title is None

    def test_a_stream_file_outside_a_blu_rays_folders_is_a_video(self):
        assert parsed(r"D:\Videos\Starfall (2008)\00000.m2ts").kind is not Kind.DVD


@pytest.mark.parametrize(
    ("name", "own"),
    [
        ("Quiet Hours Special 05 - Harbour Party Special II", "Harbour Party Special II"),
        ("Quiet Hours - Special 05 - A Special Night", "A Special Night"),
        ("Quiet Hours SP 05 - The Night Train", "The Night Train"),
        ("Quiet Hours - SP 05", None),
        ("Quiet Hours Specials 05", None),
    ],
)
def test_a_specials_word_before_its_number_says_what_it_is(name: str, own: str | None):
    result = parsed(rf"D:\Videos\Quiet Hours\{name}.mkv")

    assert (result.kind, result.title, result.episode) == (Kind.SPECIAL, "Quiet Hours", 5)
    assert result.episode_title == own


def test_a_name_with_only_a_mark_after_its_episode_is_read_without_hanging():
    # anitopy's own search for an episode's title went round forever on these, holding the
    # lock every other name waits on. Read in a child, so a hang fails here and never holds up
    # the rest of the run.
    paths = [
        r"D:\TV\Glass Orchard\Glass Orchard - 01 - .x.mkv",
        r"D:\TV\Glass Orchard\Glass Orchard - S01E01 - .x.mkv",
        r"D:\TV\Glass Orchard\Glass Orchard - 1x01 - .x.mkv",
        r"D:\TV\Glass Orchard\Glass Orchard - 01 - .2.mkv",
        r"D:\TV\Glass Orchard\Glass Orchard 01 - .x.x.mkv",
    ]
    code = (
        "import sys\n"
        "from pathlib import PureWindowsPath\n"
        "from maku.core.names import parse_name\n"
        "for path in sys.argv[1:]:\n"
        "    found = parse_name(PureWindowsPath(path))\n"
        "    print(found.title, found.episode)\n"
    )

    done = subprocess.run(
        [sys.executable, "-c", code, *paths],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )

    assert done.stdout.splitlines() == ["Glass Orchard 1"] * len(paths)


class TestYearsBesideAnEpisodesCode:
    @pytest.mark.parametrize(
        ("name", "year"),
        [
            ("Market Street (1997) - S02E01 - Harbour Party Panic.mkv", 1997),
            ("Market.Street.1997.S02E01.DVDRip.x264-GRP.mkv", 1997),
            ("Market Street - S02E01 - Harbour Party Panic (1999).mkv", None),
            ("Market.Street.S02E01.1999.DVDRip.x264-GRP.mkv", None),
            ("Market Street S02E01 [1999].mkv", None),
        ],
    )
    def test_the_shows_comes_before_it_and_the_episodes_after(self, name: str, year: int | None):
        result = parsed(rf"D:\Videos\{name}")

        assert (result.title, result.season, result.episode) == ("Market Street", 2, 1)
        assert result.year == year

    @pytest.mark.parametrize(
        "path",
        [
            "Market Street - 105 (1999)",
            "Market Street 105 (1999)",
            "Market Street 05 (1999)",
            "Market Street - 105 [1999]",
            r"Market Street\Market Street - 105 (1999)",
            r"Market Street\105 (1999)",
            r"Market Street\105 - The Ledger Hunters (1999)",
            r"Market Street\Season 1\Market Street - 105 - The Ledger Hunters (1999)",
        ],
    )
    def test_one_after_an_episodes_number_is_its_own_or_its_shows(self, path: str):
        result = parse_name(PureWindowsPath(rf"D:\Videos\{path}.mkv"), 45)

        number = 5 if " 05 " in path else 105
        assert (result.kind, result.best_title) == (Kind.EPISODE, "Market Street")
        assert (result.episode, result.year, result.dated) == (number, None, 1999)

    @pytest.mark.parametrize(
        ("path", "episode", "title"),
        [
            ("Market Street - 05 - Storm of 1999", 5, "Storm of 1999"),
            ("Market Street - 05 - Storm of 1999 [480p]", 5, "Storm of 1999"),
            (r"Market Street\05 - Storm of 1999", 5, "Storm of 1999"),
            (r"Market Street\Season 1\05 - Storm of 1999", 5, "Storm of 1999"),
            (r"Market Street\Season 1\05 Storm of 1999", 5, "Storm of 1999"),
            (r"Market Street\Season 1\05 - 1999", 5, "1999"),
            (r"Market Street\Season 1\Storm of 1999", None, "Storm of 1999"),
        ],
    )
    def test_one_in_an_episodes_title_is_the_titles(self, path: str, episode: int, title: str):
        result = parse_name(PureWindowsPath(rf"D:\Videos\{path}.mkv"), 45)

        assert (result.kind, result.best_title) == (Kind.EPISODE, "Market Street")
        assert (result.episode, result.episode_title) == (episode, title)
        assert (result.year, result.dated) == (None, None)

    def test_an_episode_named_by_its_title_and_its_year(self):
        path = PureWindowsPath(r"D:\Videos\Market Street\Season 1\A Quiet Operation (1998).mkv")

        result = parse_name(path, 45)

        assert (result.kind, result.episode_title) == (Kind.EPISODE, "A Quiet Operation")
        assert (result.year, result.dated) == (None, 1998)
        assert parse_name(path, 75).kind is Kind.MOVIE

    @pytest.mark.parametrize(
        ("path", "minutes", "title", "year"),
        [
            (r"Starfall\01 - Fog Bound (1989)", 78, "Fog Bound", 1989),
            (
                r"Market Street\01 - Market Street - The First Movie (1998)",
                95,
                "Market Street - The First Movie",
                1998,
            ),
            (r"Market Street\01 - The Runaway Tram (1998)", None, "The Runaway Tram", 1998),
            ("Lantern Row 0 (2021)", 105, "Lantern Row 0", 2021),
        ],
    )
    def test_a_film_in_a_list_keeps_its_year(
        self, path: str, minutes: float | None, title: str, year: int
    ):
        result = parse_name(PureWindowsPath(rf"D:\Videos\{path}.mkv"), minutes)

        assert (result.kind, result.title, result.year) == (Kind.MOVIE, title, year)

    def test_a_parts_folders_year_is_the_parts(self):
        folder = r"D:\Videos\Market Street\Outer Isles (1999)"

        assert parsed(rf"{folder}\Market Street - 01.mkv").year is None
        assert parsed(rf"{folder}\Market Street (1997) - 01.mkv").year == 1997


class TestEpisodeCodes:
    """An episode code ("S01E05", "1x05") says which episode a file is, and that it's an
    episode: the words after it are the episode's own title, whatever they say."""

    @pytest.mark.parametrize(
        ("name", "episode", "own"),
        [
            ("S01E01 - Pilot.mkv", 1, "Pilot"),
            ("s01e05.720p.hdtv.x264-grp.mkv", 5, None),
            ("1x04 - Low Tide.mkv", 4, "Low Tide"),
            ("Season 1 Episode 04 - Low Tide.mkv", 4, "Low Tide"),
        ],
    )
    def test_a_code_alone_takes_its_show_from_its_folders(
        self, name: str, episode: int, own: str | None
    ):
        result = parsed(rf"D:\TV\The Harbour Line (2019)\Season 01\{name}")

        assert (result.kind, result.title, result.best_title, result.year) == (
            Kind.EPISODE,
            None,
            "The Harbour Line",
            2019,
        )
        assert (result.season, result.episode, result.episode_title) == (1, episode, own)

    @pytest.mark.parametrize("own", ["Special", "Movie", "The Movie", "Preview", "Trailer", "Menu"])
    def test_the_code_decides_the_kind_not_the_episodes_own_title(self, own: str):
        show = r"D:\TV\Glass Orchard (2012)\Season 02"
        result = parsed(rf"{show}\Glass Orchard (2012) - S02E07 - {own}.mkv")

        assert (result.kind, result.title, result.season, result.episode) == (
            Kind.EPISODE,
            "Glass Orchard",
            2,
            7,
        )
        assert result.episode_title == own

    def test_a_code_in_season_0_is_a_special_whatever_its_title(self):
        show = r"D:\TV\Glass Orchard (2012)\Specials"
        result = parsed(rf"{show}\Glass Orchard (2012) - S00E03 - Movie.mkv")

        assert (result.kind, result.season, result.episode) == (Kind.SPECIAL, 0, 3)

    @pytest.mark.parametrize(
        ("name", "own"),
        [
            ("Glass.Orchard.S01E05.S01E06.720p.HDTV.x264-GRP.mkv", None),
            ("Glass Orchard - S01E05-S01E06 - Two Wells.mkv", "Two Wells"),
            ("Glass Orchard - 1x05-06 - Two Wells.mkv", "Two Wells"),
            ("Glass Orchard - 1x05-1x06 - Two Wells.mkv", "Two Wells"),
        ],
    )
    def test_two_episodes_written_as_two_codes_or_a_range(self, name: str, own: str | None):
        result = parsed(rf"D:\TV\{name}")

        assert (result.title, result.season, result.episode, result.episode_end) == (
            "Glass Orchard",
            1,
            5,
            6,
        )
        assert result.episode_title == own

    def test_a_season_folder_numbered_by_its_year(self):
        # Daily shows' seasons go by their years.
        result = parsed(r"D:\TV\The Harbour Line\Season 2019\05.mkv")

        assert (result.folder_title, result.year, result.folder_season, result.episode) == (
            "The Harbour Line",
            None,
            2019,
            5,
        )

    def test_a_code_with_a_years_season(self):
        result = parsed(
            r"D:\TV\The Harbour Line\Season 2019\The Harbour Line - S2019E05 - Guest One.mkv"
        )

        assert (result.kind, result.title, result.year) == (Kind.EPISODE, "The Harbour Line", None)
        assert (result.season, result.episode, result.episode_title) == (2019, 5, "Guest One")

    def test_a_title_in_lenticular_brackets_before_a_code_is_the_title(self):
        result = parsed(r"D:\Videos\【港の灯】 S01E01.mkv")

        assert (result.title, result.season, result.episode) == ("港の灯", 1, 1)

    @pytest.mark.parametrize(
        ("codes", "last"),
        [
            ("S00E01-E03", 3),
            ("S00E01-03", 3),
            ("S00E01E02E03", 3),
            ("S00E01-S00E03", 3),
            ("S00E01 - S00E03", 3),
            ("S00E01 + S00E02", 2),
            ("S00E01+02", 2),
            ("S00E01 & S00E02", 2),
            ("S00E01.S00E02", 2),
            ("0x01-0x02", 2),
        ],
    )
    def test_several_specials_in_one_file(self, codes: str, last: int):
        result = parsed(
            rf"D:\Videos\Market Street\Specials\Market Street - {codes} - Marta's Vacation.mkv"
        )

        assert (result.kind, result.title, result.season) == (Kind.SPECIAL, "Market Street", 0)
        assert (result.episode, result.episode_end) == (1, last)
        assert result.episode_title == "Marta's Vacation"

    @pytest.mark.parametrize("name", ["Signal - S01E05-1080p.mkv", "Signal - S01E05-03.mkv"])
    def test_a_number_that_cant_be_the_last_episode_isnt(self, name: str):
        result = parsed(rf"D:\Videos\{name}")

        assert (result.season, result.episode, result.episode_end) == (1, 5, None)

    @pytest.mark.parametrize(
        "name", ["Signal - 13.5.mkv", "Signal - S01E13.5.mkv", "Signal - S01E13.5 - Recap.mkv"]
    )
    def test_a_recap_between_two_episodes_is_neither(self, name: str):
        # "13.5" is the release's own number for a recap: not episode 13, whose copy it'd be.
        result = parsed(rf"D:\Videos\Signal\{name}")

        assert (result.kind, result.title, result.season, result.episode) == (
            Kind.SPECIAL,
            "Signal",
            None,
            None,
        )


class TestNamesThatStartWithTheirNumber:
    """ "01 - Opening Day!": the show's in the folders, and what follows the number
    is the episode's own title."""

    @pytest.mark.parametrize(
        ("name", "episode", "own"),
        [
            ("05 - Showdown in Lower Quay.mkv", 5, "Showdown in Lower Quay"),
            ("05 Showdown in Lower Quay.mkv", 5, "Showdown in Lower Quay"),
            ("05. Showdown in Lower Quay.mkv", 5, "Showdown in Lower Quay"),
            ("[Group] 05v2 - Showdown in Lower Quay [480p].mkv", 5, "Showdown in Lower Quay"),
            ("05.Showdown.in.Lower.Quay.480p.mkv", 5, "Showdown in Lower Quay"),
            ("Episode 05 - Showdown in Lower Quay.mkv", 5, "Showdown in Lower Quay"),
            ("Ep05 - Showdown in Lower Quay.mkv", 5, "Showdown in Lower Quay"),
            ("E05 Showdown in Lower Quay.mkv", 5, "Showdown in Lower Quay"),
            ("05 - The 100th Day.mkv", 5, "The 100th Day"),
            ("05 - A Sappy Ending.mkv", 5, "A Sappy Ending"),
            (
                "05 Market Ranger! Harbour Crisis! Part 1.mkv",
                5,
                "Market Ranger! Harbour Crisis! Part 1",
            ),
            ("105 - Showdown in Lower Quay.mkv", 105, "Showdown in Lower Quay"),
        ],
    )
    @pytest.mark.parametrize(
        ("folder", "season"),
        [
            (r"Market Street\Season 01", 1),
            (r"Market Street\Season 01 - First Light", 1),
            ("Market Street", None),
        ],
    )
    def test_it_is_that_episode_of_its_folders_show(
        self, folder: str, season: int | None, name: str, episode: int, own: str
    ):
        result = parsed(rf"D:\Videos\{folder}\{name}")

        assert (result.kind, result.title, result.best_title) == (
            Kind.EPISODE,
            None,
            "Market Street",
        )
        assert (result.folder_season, result.episode, result.episode_title) == (
            season,
            episode,
            own,
        )

    @pytest.mark.parametrize(
        "name",
        [
            "01-02 - Market Street Emergency!.mkv",
            "01+02 - Market Street Emergency!.mkv",
            "01 & 02 - Market Street Emergency!.mkv",
            "E01-E02 - Market Street Emergency!.mkv",
        ],
    )
    def test_two_numbers_are_two_episodes(self, name: str):
        result = parsed(rf"D:\Videos\Market Street\Season 01\{name}")

        assert (result.kind, result.title, result.best_title) == (
            Kind.EPISODE,
            None,
            "Market Street",
        )
        assert (result.episode, result.episode_end) == (1, 2)
        assert result.episode_title == "Market Street Emergency!"

    @pytest.mark.parametrize(
        "name", ["SP 01 - The Tram Returns.mkv", "SP01 - The Tram Returns.mkv"]
    )
    def test_a_specials_word_before_its_number_is_no_title(self, name: str):
        result = parsed(rf"D:\Videos\Market Street\Specials\{name}")

        assert (result.kind, result.best_title) == (Kind.SPECIAL, "Market Street")
        assert (result.episode, result.episode_title) == (1, "The Tram Returns")

    @pytest.mark.parametrize("folder", ["Specials", "Season 00", "Market Street Specials"])
    def test_in_a_folder_of_specials_it_is_a_special(self, folder: str):
        result = parsed(rf"D:\Videos\Market Street\{folder}\02 - The Tram Returns.mkv")

        assert (result.kind, result.best_title) == (Kind.SPECIAL, "Market Street")
        assert (result.episode, result.episode_title) == (2, "The Tram Returns")

    @pytest.mark.parametrize(
        ("path", "title", "episode"),
        [
            (r"D:\Videos\91\Season 1\91 - 01.mkv", "91", 1),
            (r"D:\Videos\91 Nights\91 Nights - 03.mkv", "91 Nights", 3),
            (r"D:\Videos\Ninety-One Nights\Season 1\91 Nights - 03.mkv", "91 Nights", 3),
            (r"D:\Videos\07-Pier\07-Pier - 05.mkv", "07-Pier", 5),
            (r"D:\Videos\3-day Lantern\Season 1\3-day Lantern - 05.mkv", "3-day Lantern", 5),
        ],
    )
    def test_a_show_whose_name_starts_with_a_number_keeps_it(
        self, path: str, title: str, episode: int
    ):
        result = parsed(path)

        assert (result.kind, result.title, result.episode) == (Kind.EPISODE, title, episode)

    @pytest.mark.parametrize(
        ("name", "kind"),
        [("01 - Creditless Opening.mkv", Kind.EXTRA), ("02 - Creditless Ending.mkv", Kind.EXTRA)],
    )
    def test_an_opening_so_numbered_is_an_extra(self, name: str, kind: Kind):
        assert parsed(rf"D:\Videos\Market Street\Season 01\{name}").kind is kind


class TestNamesWithoutANumber:
    """A file in a season's or the specials' folder named by its own title alone."""

    def test_in_a_seasons_folder_it_is_an_episode_by_its_title(self):
        result = parsed(r"D:\Videos\Market Street\Season 01\Showdown in Lower Quay.mkv")

        assert (result.kind, result.best_title, result.folder_season) == (
            Kind.EPISODE,
            "Market Street",
            1,
        )
        assert (result.episode, result.episode_title) == (None, "Showdown in Lower Quay")

    @pytest.mark.parametrize(
        "name",
        [
            "The Tram Returns.mkv",
            "Market Street - The Tram Returns.mkv",
            "Market Street The Tram Returns (2000).mkv",
            "Market.Street.The.Tram.Returns.2000.480p.DVDRip.x264-GRP.mkv",
        ],
    )
    @pytest.mark.parametrize("folder", ["Specials", "Market Street Specials", "TV Specials"])
    def test_in_a_folder_of_specials_it_is_a_special_by_its_name(self, folder: str, name: str):
        result = parsed(rf"D:\Videos\Market Street\{folder}\{name}")

        assert (result.kind, result.best_title) == (Kind.SPECIAL, "Market Street")
        assert (result.episode, result.episode_title) == (None, "The Tram Returns")

    @pytest.mark.parametrize(
        ("name", "own"),
        [
            ("The Night of the Flood - Part 1.mkv", "The Night of the Flood - Part 1"),
            ("The Night of the Flood - Part 1 of 3.mkv", "The Night of the Flood - Part 1"),
            ("The Night of the Flood (Part 1).mkv", "The Night of the Flood (Part 1)"),
            ("The Night of the Flood (Part 1 of 3).mkv", "The Night of the Flood (Part 1)"),
            ("The Night of the Flood (1).mkv", "The Night of the Flood (1)"),
            ("The Night of the Flood (2).mkv", "The Night of the Flood (2)"),
        ],
    )
    def test_a_special_in_several_files_keeps_which_one_it_is(self, name: str, own: str):
        result = parsed(rf"D:\Videos\Market Street\Specials\{name}")

        assert (result.kind, result.best_title) == (Kind.SPECIAL, "Market Street")
        assert (result.episode, result.episode_title) == (None, own)

    def test_without_a_shows_folder_above_it_keeps_its_name(self):
        result = parsed(r"D:\Videos\Specials\The Tram Returns.mkv")

        assert (result.kind, result.title, result.episode_title) == (
            Kind.SPECIAL,
            "The Tram Returns",
            None,
        )

    def test_a_film_in_a_seasons_folder_is_a_film(self):
        result = parsed(
            r"D:\Videos\Market Street\Season 02\Market Street - The Movie 2000 (1999).mkv"
        )

        assert (result.kind, result.year) == (Kind.MOVIE, 1999)


class TestFilmNames:
    """A long series' films, as people name them."""

    @pytest.mark.parametrize(
        ("name", "title", "aka"),
        [
            (
                "Market Street - The First Movie - The Runaway Tram (1998).mkv",
                "Market Street - The First Movie - The Runaway Tram",
                {"Market Street - The First Movie"},
            ),
            (
                "Market Street The First Movie (1998).mkv",
                "Market Street The First Movie",
                set[str](),
            ),
            (
                "Market Street - The Movie 2000 (1999).mkv",
                "Market Street - The Movie 2000",
                set[str](),
            ),
            (
                "Market Street - The Movie 2000 - The Price of Salt (1999).mkv",
                "Market Street - The Movie 2000 - The Price of Salt",
                {"Market Street - The Movie 2000"},
            ),
            (
                "Market Street 3 - The Movie (2000).mkv",
                "Market Street 3 - The Movie",
                {"Market Street 3"},
            ),
            (
                "Market Street 3 The Movie - Voices in the Arcade (2000).mkv",
                "Market Street 3 The Movie - Voices in the Arcade",
                {"Market Street 3 The Movie"},
            ),
            (
                "Market Street 4Ever - Aurora - Voice of the Deep (2001).mkv",
                "Market Street 4Ever - Aurora - Voice of the Deep",
                {"Market Street 4Ever - Aurora", "Market Street 4Ever"},
            ),
            (
                "Market Street the Movie - White - Marta and the Mayor (2011).mkv",
                "Market Street: White - Marta and the Mayor",
                {"Market Street the Movie - White - Marta and the Mayor"},
            ),
            (
                "Market Street Movie 14a - White - Marta and the Mayor.mkv",
                "Market Street: White - Marta and the Mayor",
                {"Market Street Movie 14a - White - Marta and the Mayor"},
            ),
            (
                "Market Street Movie 03 - 3 - The Movie.mkv",
                "Market Street: 3 - The Movie",
                {"Market Street Movie 03 - 3 - The Movie"},
            ),
            (
                "Market Street - M05 - Heroes.mkv",
                "Market Street: Heroes",
                {"Market Street - Movie 05 - Heroes"},
            ),
            (
                "Market Street Movie 4 4Ever - Aurora.mkv",
                "Market Street Movie 4 4Ever - Aurora",
                {
                    "Market Street: 4Ever - Aurora",
                    "Market Street Movie 4",
                    "Market Street Movie 4 4Ever",
                },
            ),
            (
                "Glass Orchard - The Movie (2001).mkv",
                "Glass Orchard",
                {"Glass Orchard - The Movie"},
            ),
            ("Glass Orchard Movie.mkv", "Glass Orchard", {"Glass Orchard Movie"}),
        ],
    )
    def test_a_films_ways_of_being_named(self, name: str, title: str, aka: set[str]):
        result = parsed(rf"D:\Videos\Movies\{name}")

        assert (result.kind, result.title, result.episode) == (Kind.MOVIE, title, None)
        assert set(result.aka) == aka

    def test_the_movie_2000_reads_both_ways_without_a_year_after_it(self):
        # Its name, or The Movie of 2000 ("Glass Orchard - The Movie 2001").
        result = parsed(r"D:\Videos\Movies\Market Street - The Movie 2000.mkv")

        assert (result.kind, result.title, result.year) == (Kind.MOVIE, "Market Street", 2000)
        assert "Market Street - The Movie 2000" in result.aka

    def test_a_year_that_ends_a_films_name_may_be_its_names(self):
        result = parsed(r"D:\Videos\Movies\Market Street 2000.mkv")

        assert (result.kind, result.title, result.year) == (Kind.MOVIE, "Market Street", 2000)
        assert result.aka == ("Market Street 2000",)
        assert parsed(r"D:\Videos\Movies\Market Street (2000).mkv").aka == ()

    @pytest.mark.parametrize(
        "name",
        [
            "01 - Market Street - The First Movie (1998).mkv",
            "1. Market Street - The First Movie (1998).mkv",
            "01 Market Street - The First Movie (1998).mkv",
        ],
    )
    @pytest.mark.parametrize("folder", ["Market Street Movies", r"Market Street\Movies", "Movies"])
    def test_a_lists_number_before_a_film_goes(self, folder: str, name: str):
        result = parsed(rf"D:\Videos\{folder}\{name}")

        assert (result.kind, result.title, result.year, result.episode) == (
            Kind.MOVIE,
            "Market Street - The First Movie",
            1998,
            None,
        )

    @pytest.mark.parametrize(
        "folder", [r"Market Street\Specials", r"Market Street\Season 00", "Market Street"]
    )
    def test_a_number_before_the_movie_is_the_films_wherever_it_is(self, folder: str):
        result = parsed(rf"D:\Videos\{folder}\Market Street 3 - The Movie (2000).mkv")

        assert (result.kind, result.title, result.year, result.episode) == (
            Kind.MOVIE,
            "Market Street 3 - The Movie",
            2000,
            None,
        )
        fifth = parsed(rf"D:\Videos\{folder}\Market Street - 05 - The Movie.mkv")
        assert (fifth.kind is Kind.MOVIE, fifth.episode) == (False, 5)

    @pytest.mark.parametrize(
        ("name", "title"),
        [
            ("Market Street - The First Movie (1998)", "Market Street - The First Movie"),
            (
                "Market Street Movie 03 - Voices in the Arcade",
                "Market Street: Voices in the Arcade",
            ),
            # It says which film it is, and that's no special's own name.
            ("The Movie 2000", "Market Street The Movie 2000"),
            ("The Movie 2000 (1999)", "Market Street The Movie 2000"),
            ("Market Street The Movie 2000 (1999)", "Market Street The Movie 2000"),
            ("Movie 1", "Market Street Movie 1"),
        ],
    )
    def test_a_film_kept_with_its_shows_specials_is_a_film(self, name: str, title: str):
        result = parsed(rf"D:\Videos\Market Street\Specials\{name}.mkv")

        assert (result.kind, result.title, result.episode) == (Kind.MOVIE, title, None)
        # A special about one, or whose own name has the word, is a special.
        special = parsed(r"D:\Videos\Market Street\Specials\Market Street Movie Special.mkv")
        named = parsed(r"D:\Videos\Market Street\Specials\Movie Night With Marta.mkv")
        assert (special.kind, named.kind) == (Kind.SPECIAL, Kind.SPECIAL)

    def test_a_number_and_a_name_with_no_dash_between(self):
        result = parsed(r"D:\Videos\Movies\Market Street Movie 02 The Price of Salt.mkv")

        assert (result.kind, result.title) == (
            Kind.MOVIE,
            "Market Street Movie 2 The Price of Salt",
        )
        assert set(result.aka) == {"Market Street: The Price of Salt", "Market Street Movie 2"}

    @pytest.mark.parametrize(
        "name",
        [
            "Movie 01 - The Runaway Tram.mkv",
            "M01 - The Runaway Tram.mkv",
            "01 - The Runaway Tram.mkv",
        ],
    )
    @pytest.mark.parametrize("folder", ["Market Street Movies", r"Market Street\Movies"])
    def test_a_films_own_name_in_a_shows_folder_of_films(self, folder: str, name: str):
        # The folders' show is another way it reads, and only that: they needn't name one.
        result = parsed(rf"D:\Videos\{folder}\{name}")

        assert (result.kind, result.title) == (Kind.MOVIE, "The Runaway Tram")
        assert "Market Street: The Runaway Tram" in result.aka

    @pytest.mark.parametrize(
        "folder", [r"Market Street\Movies", "Market Street Movies", "Market Street"]
    )
    @pytest.mark.parametrize(
        ("name", "title"),
        [
            ("Movie 1.mkv", "Market Street Movie 1"),
            ("1 - The First Movie.mkv", "Market Street The First Movie"),
            ("The First Movie.mkv", "Market Street The First Movie"),
            ("Movie 02 - The Movie 2000.mkv", "Market Street The Movie 2000"),
            ("3 - The Movie.mkv", "Market Street 3 - The Movie"),  # its own number, and no list's
        ],
    )
    def test_a_film_told_only_by_its_place_among_a_shows_bears_the_shows_name(
        self, folder: str, name: str, title: str
    ):
        result = parsed(rf"D:\Videos\{folder}\{name}")

        assert (result.kind, result.title, result.episode) == (Kind.MOVIE, title, None)

    @pytest.mark.parametrize(
        "folder",
        [
            r"Movies\Market Street 3 (2000)",
            r"Movies\Market Street 3",
            r"Movies\Market Street\Market Street 3 (2000)",
            r"Market Street\Movies\Market Street 3 (2000)",
            r"Market Street\Market Street 3 (2000)",
            "Market Street 3 (2000)",
        ],
    )
    @pytest.mark.parametrize(
        "name",
        [
            "Market Street 3.mkv",
            "Market Street 3 [1080p].mkv",
            "[Group] Market Street 3 [1080p].mkv",
            "Market.Street.3.1080p.BluRay.x264-GRP.mkv",
        ],
    )
    def test_a_film_named_as_the_folder_its_in_keeps_its_number(self, folder: str, name: str):
        result = parsed(rf"D:\Videos\{folder}\{name}")

        assert (result.kind, result.title, result.episode) == (Kind.MOVIE, "Market Street 3", None)
        assert result.year == (2000 if "2000" in folder else None)

    @pytest.mark.parametrize(
        "name", ["Market Street 2000.mkv", "Market.Street.2000.1080p.BluRay.x264.mkv"]
    )
    def test_a_film_with_a_year_in_its_name_is_from_the_one_its_folder_gives(self, name: str):
        result = parsed(rf"D:\Videos\Movies\Market Street 2000 (1999)\{name}")

        assert (result.kind, result.title, result.year) == (Kind.MOVIE, "Market Street 2000", 1999)

    @pytest.mark.parametrize(
        ("name", "title"),
        [
            ("Market Street 2.mkv", "Market Street 2"),
            ("Market Street - 02.mkv", "Market Street Movie 2"),
            ("Market Street 02.mkv", "Market Street Movie 2"),
            ("2.mkv", "Market Street Movie 2"),
            ("02 - The Price of Salt.mkv", "The Price of Salt"),
            ("2. The Price of Salt.mkv", "The Price of Salt"),
        ],
    )
    @pytest.mark.parametrize(
        "folder",
        [
            r"Movies\Market Street",
            r"Movies\1080p\Market Street",
            r"Movies\Market Street Collection",
        ],
    )
    def test_a_number_among_a_librarys_films_is_a_films(self, folder: str, name: str, title: str):
        path = PureWindowsPath(rf"D:\Videos\{folder}\{name}")

        for minutes in (81.0, None):
            result = parse_name(path, minutes)
            assert (result.kind, result.title, result.episode) == (Kind.MOVIE, title, None)
            assert result.folder_title == "Market Street"
        # A series kept among them has its numbers.
        assert (parse_name(path, 24.0).kind, parse_name(path, 24.0).episode) == (Kind.EPISODE, 2)

    def test_a_series_kept_among_a_librarys_films_stays_one(self):
        coded = parsed(r"D:\Videos\Movies\Market Street\Market Street - S01E02.mkv")
        seasons = parsed(
            r"D:\Videos\Movies\Market Street\Season 1\02 - Market Street Emergency!.mkv"
        )
        shows = parsed(r"D:\Movies\TV Shows\Market Street\Market Street - 02.mkv")
        loose = parsed(r"D:\Movies\TV Shows\Market Street - 02.mkv")
        assert (loose.kind, loose.episode) == (Kind.EPISODE, 2)

        assert [each.kind for each in (coded, seasons, shows)] == [Kind.EPISODE] * 3

    @pytest.mark.parametrize("folder", [r"Market Street\Movies", "Market Street Movies"])
    def test_a_shows_film_with_only_a_number_is_asked_for_by_it(self, folder: str):
        result = parsed(rf"D:\Videos\{folder}\03.mkv")

        assert (result.kind, result.title, result.inside) == (
            Kind.MOVIE,
            "Market Street Movie 3",
            "Market Street",
        )

    def test_a_trilogys_films_are_films(self):
        result = parsed(r"D:\Videos\Paper Kites Trilogy\Paper Kites 2.mkv")

        assert (result.kind, result.title) == (Kind.MOVIE, "Paper Kites 2")

    def test_a_films_own_number_after_an_m_stays_in_a_librarys_folder_of_films(self):
        assert parsed(r"D:\Videos\Movies\M3 - The Long Road.mkv").title == "M3 - The Long Road"
        assert parsed(r"D:\Videos\Movies\Market Street\M03 - Voices in the Arcade.mkv").title == (
            "Voices in the Arcade"
        )

    @pytest.mark.parametrize(
        ("path", "title", "year", "ripped"),
        [
            (
                r"Movies\Market Street Heroes (2002)\Market Street Heroes_t00.mkv",
                "Market Street Heroes",
                2002,
                0,
            ),
            (r"Movies\Quiet Hours (2002)\QUIET_HOURS_t01.mkv", "Quiet Hours", 2002, 1),
            (r"Movies\Market Street 3 (2000)\Market Street 3_t02.mkv", "Market Street 3", 2000, 2),
            (r"Rips\Market Street Heroes_t00.mkv", "Market Street Heroes", None, 0),
            (r"Movies\Starfall (1988)\title_t00.mkv", "title", None, 0),
        ],
    )
    def test_a_disc_rippers_count_after_a_films_name_is_no_part_of_it(
        self, path: str, title: str, year: int | None, ripped: int
    ):
        result = parsed(rf"D:\Videos\{path}")

        assert (result.kind, result.title, result.year) == (Kind.MOVIE, title, year)
        assert result.ripped == ripped

    @pytest.mark.parametrize(
        "name",
        [
            "Glass Orchard Disc 1_t03.mkv",
            "Glass Orchard Disc 1.mkv",
            "Glass Orchard - Disk 2.mkv",
            "Glass Orchard DVD 1.mkv",
            "Glass Orchard - DVD2.mkv",
            "Glass Orchard CD 1.mkv",
            "DVD 1.mkv",
            "Disc 2.mkv",
            "CD 2.mkv",
        ],
    )
    def test_the_disc_an_episode_is_from_isnt_its_number(self, name: str):
        # Every title of the disc would be the first episode, and all but one copies of it.
        result = parsed(rf"D:\Videos\Glass Orchard\Season 1\{name}")

        assert (result.kind, result.episode, result.ripped) == (Kind.EPISODE, None, None)

    @pytest.mark.parametrize(
        "name",
        [
            "(1998) The Runaway Tram.mkv",
            "[1998] The Runaway Tram.mkv",
            "1998 - The Runaway Tram.mkv",
            "1998 - The Runaway Tram [1080p].mkv",
        ],
    )
    @pytest.mark.parametrize(
        "folder", ["Market Street Movies", r"Market Street\Movies", "Market Street"]
    )
    def test_a_film_listed_by_its_year(self, folder: str, name: str):
        result = parsed(rf"D:\Videos\{folder}\{name}")

        assert (result.kind, result.title, result.year, result.episode) == (
            Kind.MOVIE,
            "The Runaway Tram",
            1998,
            None,
        )

    def test_a_title_that_starts_with_a_year_reads_both_ways(self):
        assert "2001 - A Harbour Story" in parsed(r"D:\Movies\2001 - A Harbour Story.mkv").aka
        dated = parsed(r"D:\Movies\2001 - A Harbour Story (1968).mkv")
        assert (dated.title, dated.year) == ("2001 - A Harbour Story", 1968)

    @pytest.mark.parametrize(
        "folder",
        [
            r"Market Street\Movies\The Runaway Tram (1998)",
            r"Market Street\Movies\1 - The Runaway Tram (1998)",
            r"Market Street Movies\01 - The Runaway Tram (1998)",
            r"Market Street\The Runaway Tram (1998)",
        ],
    )
    @pytest.mark.parametrize("name", ["The Runaway Tram.mkv", "The Runaway Tram (1998).mkv"])
    def test_a_films_own_folder_in_its_shows(self, folder: str, name: str):
        result = parsed(rf"D:\Videos\{folder}\{name}")

        assert (result.kind, result.title, result.year) == (
            Kind.MOVIE,
            "The Runaway Tram",
            1998,
        )
        assert "Market Street: The Runaway Tram" in result.aka

    @pytest.mark.parametrize("name", ["12 Harbours.mkv", "009 Night Watch (2012).mkv"])
    def test_a_films_name_that_starts_with_a_number_keeps_it(self, name: str):
        result = parsed(rf"D:\Videos\Movies\{name}")

        assert result.title == name.removesuffix(".mkv").removesuffix(" (2012)")

    @pytest.mark.parametrize(
        ("folder", "name"),
        [
            ("Market Street Movies", "Market Street Movie 03.mkv"),
            ("Market Street Movies", "Market Street - Movie 3.mkv"),
            ("Market Street", "Market Street Movie 3.mkv"),
        ],
    )
    def test_a_film_with_only_a_number_is_no_episode(self, folder: str, name: str):
        result = parsed(rf"D:\Videos\{folder}\{name}")

        assert result.kind is Kind.MOVIE
        assert normalize(result.title or "") == "market street movie 3"

    def test_a_number_after_a_films_title_in_a_folder_of_films_is_its_own(self):
        result = parsed(r"D:\Videos\Movies\Paper Kites 2.mkv")

        assert (result.kind, result.title, result.episode) == (Kind.MOVIE, "Paper Kites 2", None)

    def test_an_episode_kept_in_a_folder_of_films_is_an_episode(self):
        result = parsed(r"D:\Videos\Movies\Glass Orchard - 05.mkv")

        assert (result.kind, result.title, result.episode) == (Kind.EPISODE, "Glass Orchard", 5)

    @pytest.mark.parametrize(
        "name", ["Market Street Movie Night - 05.mkv", "Market Street Movie Night 05 [1080p].mkv"]
    )
    def test_a_shows_name_with_movie_in_it_is_a_shows(self, name: str):
        result = parsed(rf"D:\Videos\{name}")

        assert (result.kind, result.title, result.episode) == (
            Kind.EPISODE,
            "Market Street Movie Night",
            5,
        )

    @pytest.mark.parametrize(
        ("name", "title"),
        [
            ("Starfall (1988)-trailer.mkv", "Starfall"),
            ("Starfall.1988.1080p.BluRay.x264-GRP-sample.mkv", "Starfall"),
            ("Glass.Orchard.S01E05.1080p.BluRay.x264-GRP-sample.mkv", "Glass Orchard"),
            ("glass.orchard.s01e05-sample.mkv", "glass orchard"),
        ],
    )
    def test_a_releases_sample_or_trailer_is_an_extra_never_a_copy(self, name: str, title: str):
        result = parsed(rf"D:\Videos\{name}")

        assert (result.kind, result.title) == (Kind.EXTRA, title)
        assert parsed(rf"D:\Videos\Starfall\Sample\{name}").kind is Kind.EXTRA

    def test_an_episodes_own_title_can_end_in_sample(self):
        result = parsed(
            r"D:\Videos\Market Street\Season 1\Market Street - S01E05 - Blood Sample.mkv"
        )

        assert (result.kind, result.episode_title) == (Kind.EPISODE, "Blood Sample")

    def test_an_episode_whose_title_has_movie_in_it_is_an_episode(self):
        result = parsed(r"D:\Videos\Glass Orchard\Glass Orchard - 12 - Movie Night.mkv")

        assert (result.kind, result.episode, result.episode_title) == (
            Kind.EPISODE,
            12,
            "Movie Night",
        )

    @pytest.mark.parametrize(
        ("path", "part"),
        [
            (r"Market Street\Outer Isles\Market Street - 05.mkv", "Outer Isles"),
            (r"Market Street\Market Street Outer Isles\Market Street - 05.mkv", "Outer Isles"),
            (r"Market Street\Market Street 02\Market Street - 05.mkv", "02"),
            (r"Market Street\02\Market Street - 05.mkv", "02"),
            (r"Market Street\Outer Isles\Quiet Hours - 05.mkv", None),  # another show's file
        ],
    )
    def test_a_file_named_for_its_show_is_of_the_part_its_folder_is_named_for(
        self, path: str, part: str | None
    ):
        result = parsed(rf"D:\Videos\{path}")

        assert (result.kind, result.episode, result.season_name) == (Kind.EPISODE, 5, part)
        assert result.inside == (None if part else "Market Street")

    @pytest.mark.parametrize(
        ("folder", "part"),
        [
            ("Market Street Outer Isles", "Outer Isles"),
            ("Market Street - Outer Isles (1999) [480p]", "Outer Isles"),
            ("Market Street 2", "2"),
            ("Market Street Canal English Dub", "Canal"),
            ("Market Street", None),
            ("Market Street (1997)", None),
            ("Market Street English Dub", None),
            ("Market Street TV Series", None),
            ("Market Street The Complete Series", None),
            ("Market Street All Episodes", None),
            ("Market Street Full Series 720", None),
            ("Outer Isles", None),  # it may be anything: the show's list tells
        ],
    )
    def test_a_folder_on_its_own_named_for_a_part_of_its_files_show(
        self, folder: str, part: str | None
    ):
        result = parsed(rf"D:\Videos\{folder}\Market Street - 05.mkv")

        assert (result.kind, result.episode, result.season_name) == (Kind.EPISODE, 5, part)
        assert result.best_title == "Market Street"

    @pytest.mark.parametrize("folder", ["TV Series", "All Episodes", "The Complete Series"])
    def test_a_folder_of_the_whole_show_is_no_part_of_it(self, folder: str):
        for name in ("Market Street - 05", "05"):
            result = parsed(rf"D:\Videos\Market Street\{folder}\{name}.mkv")

            assert (result.best_title, result.episode) == ("Market Street", 5)
            assert (result.season_name, result.inside) == (None, None)

    @pytest.mark.parametrize(
        ("path", "episode", "title"),
        [
            # A number that could be a year, and one with commas.
            (r"Season 19\1902 - The Frost Fair.mkv", 1902, "The Frost Fair"),
            (r"Season 21\10,000,000 Reasons to Stay!.mkv", None, "10,000,000 Reasons to Stay!"),
            (
                r"Season 21\Market Street - S21E11 - 10,000,000 Reasons to Stay!.mkv",
                11,
                "10,000,000 Reasons to Stay!",
            ),
            # Words an opening's or an ending's name has.
            (r"Season 04\A Sappy Ending.mkv", None, "A Sappy Ending"),
        ],
    )
    def test_an_episodes_own_title_is_read_whole(self, path: str, episode: int | None, title: str):
        result = parsed(rf"D:\Videos\Market Street\{path}")

        assert (result.kind, result.episode, result.episode_title) == (
            Kind.EPISODE,
            episode,
            title,
        )

    def test_a_film_keeps_the_commas_in_its_number(self):
        result = parsed(r"D:\Videos\Movies\20,000 Steps Under the Pier (1995).mkv")

        assert (result.kind, result.title) == (Kind.MOVIE, "20,000 Steps Under the Pier")


class TestFilmsWithANumberInTheirTitles:
    """A film's title can end in a number, which is no episode's: "Orchard 12", "Paper Kites 2"."""

    @pytest.mark.parametrize(
        ("path", "title", "year"),
        [
            (r"D:\Movies\Orchard.12.2015.1080p.WEB-DL.mkv", "Orchard 12", 2015),
            (r"D:\Movies\Paper Kites 2 (2003).mkv", "Paper Kites 2", 2003),
            (r"D:\Movies\Paper Kites 3 (2005).mkv", "Paper Kites 3", 2005),
            (r"D:\Movies\Paper Kites 2 (2003) - pt2.mkv", "Paper Kites 2", 2003),
            (r"D:\Movies\Paper Kites 2 (2003) - Part 2.mkv", "Paper Kites 2", 2003),
            # Inside the title too, its subtitle after it.
            (
                r"D:\Movies\Paper Kites 2 The Long Way Home (2003).mkv",
                "Paper Kites 2 The Long Way Home",
                2003,
            ),
            (
                r"D:\Movies\Paper.Kites.2.The.Long.Way.Home.2003.1080p.BluRay.x264-GRP.mkv",
                "Paper Kites 2 The Long Way Home",
                2003,
            ),
            (
                r"D:\Movies\2 Kites 2 Paper (2007)\2 Kites 2 Paper (2007).mkv",
                "2 Kites 2 Paper",
                2007,
            ),
        ],
    )
    def test_a_number_before_a_films_year_is_its_titles(self, path: str, title: str, year: int):
        result = parsed(path)

        assert (result.kind, result.title, result.year) == (Kind.MOVIE, title, year)
        assert (result.episode, result.episode_title) == (None, None)

    @pytest.mark.parametrize("part", ["pt1", "Part 1", "CD1", "Disc 1"])
    def test_makus_own_name_for_a_part_of_such_a_film(self, part: str):
        film = "Paper Kites 2 (2003)"
        result = parsed(rf"D:\Movies\{film}\{film} - {part}.mkv")

        assert (result.kind, result.title, result.year, result.episode) == (
            Kind.MOVIE,
            "Paper Kites 2",
            2003,
            None,
        )

    @pytest.mark.parametrize(
        "path",
        [
            r"D:\Videos\Glass Orchard\Glass Orchard - 05 (2012).mkv",
            r"D:\TV\Glass Orchard\Season 01\Glass Orchard 05 (2012).mkv",
            # Numbered as episodes are, its title after it.
            r"D:\Videos\Glass Orchard\Glass Orchard 05 The Well (2012).mkv",
        ],
    )
    def test_an_episodes_number_stays_after_a_dash_or_in_a_seasons_folder(self, path: str):
        result = parsed(path)

        assert (result.kind, result.title, result.episode) == (Kind.EPISODE, "Glass Orchard", 5)

    def test_a_part_after_an_episodes_title_stays_in_it(self):
        result = parsed(r"D:\TV\Glass Orchard\Glass Orchard - S01E05 - The Long Night Part 2.mkv")

        assert (result.episode, result.episode_title) == (5, "The Long Night Part 2")

    def test_an_episode_titled_part_2_is_no_part_of_a_season(self):
        # Its code says where it goes; "Part 2" after it is the episode's own title, so it and a
        # copy named "S01E05" alone are the same episode.
        result = parsed(r"D:\TV\The Harbour Line\The Harbour Line - S01E05 - Part 2.mkv")

        assert (result.season, result.part, result.episode, result.episode_title) == (
            1,
            None,
            5,
            "Part 2",
        )


class TestEpisodeTitlesEndingInAnExtrasWord:
    """An episode's own title may end with a word extras are named with ("Blood Sample"): only a
    release's sample, after its words, is one."""

    @pytest.mark.parametrize(
        "own",
        ["Blood Sample", "Sample", "Behind-the-Scene", "Cross-Other", "Cut-Short", "The Interview"],
    )
    def test_an_episode_whose_own_title_ends_in_it(self, own: str):
        # Maku's own clean name.
        show = r"D:\TV\Glass Orchard (2012)\Season 02"
        result = parsed(rf"{show}\Glass Orchard (2012) - S02E07 - {own}.mkv")

        assert (result.kind, result.season, result.episode, result.episode_title) == (
            Kind.EPISODE,
            2,
            7,
            own,
        )

    def test_a_numbered_episode_whose_own_title_ends_in_it(self):
        result = parsed(r"D:\TV\Glass Orchard\Glass Orchard - 05 - Blood Sample.mkv")

        assert (result.kind, result.episode, result.episode_title) == (
            Kind.EPISODE,
            5,
            "Blood Sample",
        )

    @pytest.mark.parametrize(
        "name",
        [
            "Glass.Orchard.S01E05.720p.HDTV.x264-GRP-sample.mkv",
            "glass.orchard.s01e05-sample.mkv",
            "Glass.Orchard.S01E05.Pilot.720p.HDTV-sample.mkv",
            "glass.orchard.05.720p-sample.mkv",
            "glass.orchard.05.sample.mkv",
        ],
    )
    def test_a_releases_sample_of_an_episode_is_still_an_extra(self, name: str):
        assert parsed(rf"D:\TV\{name}").kind is Kind.EXTRA


class TestDailyShows:
    """A daily show's episodes go by the day they aired: "The.Harbour.Line.2019.01.15"."""

    @pytest.mark.parametrize(
        "name",
        [
            "The.Harbour.Line.2019.01.15.Guest.One.720p.HDTV.x264-GRP.mkv",
            "The Harbour Line - 2019-01-15 - Guest One.mkv",
        ],
    )
    def test_an_air_date_after_the_title(self, name: str):
        result = parsed(rf"D:\TV\{name}")

        assert (result.kind, result.title, result.year, result.aired) == (
            Kind.EPISODE,
            "The Harbour Line",
            None,
            date(2019, 1, 15),
        )
        assert (result.season, result.episode, result.episode_title) == (None, None, "Guest One")

    def test_an_air_date_alone_takes_its_show_from_its_folder(self):
        result = parsed(r"D:\TV\The Harbour Line\2019-01-15 - Guest One.mkv")

        assert (result.kind, result.best_title, result.episode, result.aired) == (
            Kind.EPISODE,
            "The Harbour Line",
            None,
            date(2019, 1, 15),
        )

    def test_a_day_that_never_was_is_no_air_date_nor_its_numbers_an_episodes(self):
        # Which episode it is waits for the owner.
        result = parsed(r"D:\TV\The.Harbour.Line.2019.02.30.720p.HDTV.x264-GRP.mkv")

        assert (result.kind, result.title, result.aired, result.episode) == (
            Kind.EPISODE,
            "The Harbour Line",
            None,
            None,
        )


@pytest.fixture
def in_2026(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(scene, "_this_year", lambda: 2026)


class TestYears:
    @pytest.mark.parametrize(
        "words",
        [
            "German.DL",
            "FRENCH",
            "TRUEFRENCH",
            "SPANiSH",
            "iTALiAN",
            "NORDiC",
            "MULTi",
            "VOSTFR",
            "DUBBED",
            "SUBBED",
        ],
    )
    def test_a_releases_language_after_the_year_ends_the_title(self, words: str):
        result = parsed(rf"D:\Movies\Starfall.2008.{words}.1080p.BluRay.x264-GRP.mkv")

        assert (result.kind, result.title, result.year) == (Kind.MOVIE, "Starfall", 2008)

    def test_a_releases_words_in_brackets_before_the_year_go(self):
        result = parsed(r"D:\Movies\Starfall [1080p] (2008).mkv")

        assert (result.title, result.year, result.height) == ("Starfall", 2008, 1080)

    @pytest.mark.usefixtures("in_2026")
    @pytest.mark.parametrize(
        ("name", "title", "year"),
        [
            ("Starfall 2049.mkv", "Starfall 2049", None),
            ("Starfall 2028.mkv", "Starfall 2028", None),
            ("Starfall 2027.mkv", "Starfall", 2027),  # next year's film, announced
            ("Starfall (2027).mkv", "Starfall", 2027),
        ],
    )
    def test_a_year_past_next_year_is_the_titles_own(self, name: str, title: str, year: int | None):
        result = parsed(rf"D:\Movies\{name}")

        assert (result.kind, result.title, result.year) == (Kind.MOVIE, title, year)


class TestIdTags:
    """Media server apps' tags of a title's ids in a folder's or a file's name ("{tmdb-12345}")
    are no part of its title; TMDB's is kept, for identifying it."""

    def test_a_shows_folder_with_its_tmdb_id(self):
        show = "The Harbour Line (2019) {tmdb-12345}"
        result = parsed(rf"D:\TV\{show}\Season 01\The Harbour Line (2019) - S01E01.mkv")

        assert (result.title, result.folder_title, result.year, result.tmdb_id) == (
            "The Harbour Line",
            "The Harbour Line",
            2019,
            12345,
        )

    @pytest.mark.parametrize(
        ("folder", "name"),
        [
            ("Starfall (2008) {tmdb-4567}", "Starfall (2008) {tmdb-4567}"),
            ("Starfall (2008) {tmdb-4567}", "Starfall (2008)"),
            ("Starfall (2008) [tmdbid-4567]", "Starfall (2008) [tmdbid-4567]"),
            ("Movies", "Starfall (2008) {tmdb-4567}"),
        ],
    )
    def test_a_film_with_its_tmdb_id(self, folder: str, name: str):
        result = parsed(rf"D:\Videos\{folder}\{name}.mkv")

        assert (result.kind, result.title, result.year, result.group, result.tmdb_id) == (
            Kind.MOVIE,
            "Starfall",
            2008,
            None,
            4567,
        )

    @pytest.mark.parametrize(
        "tag",
        ["{imdb-tt1234567}", "{tvdb-98765}", "[imdbid-tt1234567]", "{edition-Director's Cut}"],
    )
    def test_other_tags_are_left_out_of_the_title(self, tag: str):
        film = f"Starfall (2008) {tag}"
        result = parsed(rf"D:\Movies\{film}\{film}.mkv")

        assert (result.kind, result.title, result.folder_title, result.year) == (
            Kind.MOVIE,
            "Starfall",
            "Starfall",
            2008,
        )
        assert (result.group, result.tmdb_id) == (None, None)


class TestEditions:
    """A film's edition ("Special Edition", "Director's Cut") is no part of its title, and its
    "Special" makes it no show's special."""

    @pytest.mark.parametrize(
        "name",
        [
            "Starfall (2008) Special Edition",
            "Starfall Special Edition (2008)",
            "Starfall (2008) - Collector's Edition",
            "Starfall.2008.Special.Extended.Edition.1080p.BluRay.x264-GRP",
            "Starfall.2008.Directors.Cut.1080p.BluRay.x264-GRP",
            "Starfall (2008) Theatrical Version",
        ],
    )
    def test_a_films_edition_is_left_out(self, name: str):
        result = parsed(rf"D:\Movies\{name}.mkv")

        assert (result.kind, result.title, result.year) == (Kind.MOVIE, "Starfall", 2008)

    def test_a_film_in_a_folder_named_with_its_edition_is_named_as_its_folder(self):
        film = "Starfall (2008) Special Edition"
        result = parsed(rf"D:\Movies\{film}\{film}.mkv")

        assert (result.kind, result.title, result.folder_title, result.year) == (
            Kind.MOVIE,
            "Starfall",
            "Starfall",
            2008,
        )

    def test_a_title_that_is_an_edition_stays_whole(self):
        result = parsed(r"D:\Movies\Deluxe Edition (2016).mkv")

        assert (result.kind, result.title, result.year) == (Kind.MOVIE, "Deluxe Edition", 2016)

    def test_a_shows_special_is_still_one(self):
        result = parsed(r"D:\TV\Quiet Hours\Specials\Quiet Hours - Special - The Night Train.mkv")

        assert result.kind is Kind.SPECIAL


class TestBritishSeries:
    """British shows say "Series" for a season: "Series 2, Episode 1"."""

    @pytest.mark.parametrize(
        "name",
        [
            r"Series 2\Glass Orchard - Series 2 - Episode 1 - The Well",
            r"Glass Orchard Series 2 Episode 1",
            r"Glass.Orchard.Series.2.Episode.1.720p.HDTV.x264-GRP",
            r"Series 2\Glass Orchard - Season 2 - Episode 1 - The Well",
        ],
    )
    def test_a_series_number_and_an_episode_number(self, name: str):
        result = parsed(rf"D:\TV\Glass Orchard\{name}.mkv")

        assert (result.kind, result.title, result.season, result.episode) == (
            Kind.EPISODE,
            "Glass Orchard",
            2,
            1,
        )

    def test_a_series_folder_is_its_season(self):
        result = parsed(r"D:\TV\Glass Orchard\Series 2\03.mkv")

        assert (result.folder_title, result.folder_season, result.episode) == (
            "Glass Orchard",
            2,
            3,
        )

    def test_a_film_whose_title_has_series_and_a_number_keeps_it(self):
        result = parsed(r"D:\Movies\Series 7 The Understudies (2001).mkv")

        assert (result.kind, result.title, result.year) == (
            Kind.MOVIE,
            "Series 7 The Understudies",
            2001,
        )


class TestCountedByWindows:
    """Files Windows renamed together: "Quiet Hours (1)", "Quiet Hours (2)" and on."""

    @pytest.mark.parametrize(
        "name",
        [
            "Quiet Hours ({})",
            "Season 1 ({})",
            "Quiet Hours Season 1 ({})",
            "Quiet Hours - Season 1 ({})",
            "S01 ({})",
        ],
    )
    @pytest.mark.parametrize("number", [1, 2, 14])
    def test_in_a_seasons_folder_the_count_is_the_episode(self, name: str, number: int):
        result = parsed(rf"D:\Videos\Quiet Hours\Season 1\{name.format(number)}.mkv")

        assert (result.kind, result.best_title) == (Kind.EPISODE, "Quiet Hours")
        assert (result.episode, result.folder_season) == (number, 1)
        assert not result.is_copy

    def test_in_a_shows_folder_only_files_shorter_than_a_film_are_counted(self):
        path = PureWindowsPath(r"D:\Videos\Quiet Hours\Quiet Hours (2).mkv")

        episode, film, unknown = (parse_name(path, minutes) for minutes in (45, 104, None))

        assert (episode.kind, episode.episode, episode.is_copy) == (Kind.EPISODE, 2, False)
        assert (film.kind, film.episode, film.is_copy) == (Kind.MOVIE, None, True)
        assert (unknown.kind, unknown.is_copy) == (Kind.MOVIE, True)

    @pytest.mark.parametrize("number", [1, 2])
    def test_after_an_episode_or_a_film_its_a_copys(self, number: int):
        episode = parsed(rf"D:\Videos\Quiet Hours\Season 1\Quiet Hours - S01E05 ({number}).mkv")
        film = parsed(rf"D:\Videos\Movies\Paper Kites ({number}).mkv")

        assert (episode.episode, episode.is_copy) == (5, True)
        assert (film.kind, film.title, film.is_copy) == (Kind.MOVIE, "Paper Kites", True)


class TestNumbersBesideATitle:
    """An episode's number written close to its title, or beside another number."""

    @pytest.mark.parametrize(
        ("name", "number", "title"),
        [
            ("01-The Night Train", 1, "The Night Train"),
            ("E12-The Night Train", 12, "The Night Train"),
            ("Episode 3-The Night Train", 3, "The Night Train"),
            ("01 Episode 1", 1, "Episode 1"),
            ("01_Episode_1", 1, "Episode 1"),
            ("15 The Long Crossing 1", 15, "The Long Crossing 1"),
            ("15_The_Long_Crossing_1", 15, "The Long Crossing 1"),
        ],
    )
    def test_it_is_the_episodes_in_a_seasons_folder(self, name: str, number: int, title: str):
        result = parsed(rf"D:\Videos\Quiet Hours\Season 3\{name}.mkv")

        assert (result.kind, result.best_title, result.folder_season) == (
            Kind.EPISODE,
            "Quiet Hours",
            3,
        )
        assert (result.episode, result.episode_title) == (number, title)

    def test_among_films_a_number_and_a_dash_are_the_films_own(self):
        assert parsed(r"D:\Videos\Movies\24-Hour Harbour (2009).mkv").title == "24-Hour Harbour"

    @pytest.mark.parametrize(
        ("name", "number"),
        [
            ("Quiet Hours 101 - Episode 1", 101),
            ("Quiet Hours - 014 - Episode 2", 14),
            ("Season 1\\Quiet Hours - 02 - Episode 2", 2),
            ("Season 1\\Quiet Hours - 12 - Episode 2", 12),
        ],
    )
    def test_the_first_of_two_is_the_files_where_tmdb_has_only_a_number_for_a_title(
        self, name: str, number: int
    ):
        result = parsed(rf"D:\Videos\Quiet Hours\{name}.mkv")

        assert (result.kind, result.title, result.episode) == (Kind.EPISODE, "Quiet Hours", number)

    @pytest.mark.parametrize("number", [1, 2])
    def test_a_storys_part_in_brackets_is_no_episodes_number(self, number: int):
        alone = parsed(rf"D:\Videos\Quiet Hours\Season 3\The Long Crossing ({number}).mkv")
        numbered = parsed(
            rf"D:\Videos\Quiet Hours\Quiet Hours 315 - The Long Crossing ({number}).mkv"
        )

        title = f"The Long Crossing ({number})"
        assert (alone.kind, alone.episode, alone.episode_title) == (Kind.EPISODE, None, title)
        assert (numbered.title, numbered.episode, numbered.episode_title) == (
            "Quiet Hours",
            315,
            title,
        )


class TestSeasonsInWords:
    @pytest.mark.parametrize(
        ("name", "season", "episode", "own"),
        [
            ("Quiet Hours Season Three Episode 4 Low Tide", 3, 4, "Low Tide"),
            ("Quiet Hours - Season Two - Episode Five - Low Tide", 2, 5, "Low Tide"),
            ("Quiet Hours Season Two - 05", 2, 5, None),
            ("Quiet Hours Staffel 2 Folge 5", 2, 5, None),
            ("Quiet Hours - Saison 2 Épisode 5 - Low Tide", 2, 5, "Low Tide"),
            ("Quiet Hours - S01E05 - The First Season", 1, 5, "The First Season"),
        ],
    )
    def test_theyre_read_as_their_numbers(
        self, name: str, season: int, episode: int, own: str | None
    ):
        result = parsed(rf"D:\Videos\{name}.mkv")

        assert (result.kind, result.title) == (Kind.EPISODE, "Quiet Hours")
        assert (result.season, result.episode, result.episode_title) == (season, episode, own)


class TestTwoEpisodesInAFile:
    @pytest.mark.parametrize(
        "name",
        [
            "Quiet Hours 1x01x02",
            "Quiet Hours - 1x01x02 - Low Tide",
            "Episode 1 & 2",
            "Episode 1 and 2",
            "Episodes 1 + 2",
            "Quiet Hours - Episode 1 & 2",
            "Season 1 Episode 1 & 2",
        ],
    )
    def test_both_are_read(self, name: str):
        result = parsed(rf"D:\Videos\Quiet Hours\Season 1\{name}.mkv")

        assert (result.kind, result.best_title) == (Kind.EPISODE, "Quiet Hours")
        assert (result.episode, result.episode_end) == (1, 2)


class TestFilmsOnDiscs:
    """An old rip of a film in several files, in a folder each or named "1 of 2"."""

    @pytest.mark.parametrize(
        "path",
        [
            r"Starfall (2008)\CD2\Starfall",
            r"Starfall (2008)\CD2\Starfall (2008)",
            r"Movies\Starfall (2008)\Disc 2\Starfall",
            r"Starfall (2008)\Disc 2\Starfall (2008)",
            r"Downloads\Starfall.2008.DVDRip.XviD-GRP\CD2\starfall-cd2",
            r"Movies\Starfall (2008) (2 of 2)",
            r"Starfall (2008)\Starfall (2 of 2)",
            r"Movies\Starfall (2008) 2 of 2",
            r"Movies\Starfall (2008)\2 of 2",
            r"Movies\Starfall (2008)\Part 2",
            r"Starfall (2008)\Part 2 of 2",
            r"Starfall (2008)\pt2",
        ],
    )
    def test_each_is_that_piece_of_the_film(self, path: str):
        result = parse_name(PureWindowsPath(rf"D:\Videos\{path}.avi"), 60)

        assert (result.kind, normalize(result.best_title or "")) == (Kind.MOVIE, "starfall")
        assert (result.year, result.piece) == (2008, 2)


class TestSeriesToldInParts:
    """A short series whose episodes are its parts: "1of6", "Part 1"."""

    @pytest.mark.parametrize(
        ("path", "number", "own"),
        [
            ("Quiet.Hours.1of6.The.Frost.Fair.HDTV.x264-GRP", 1, "The Frost Fair"),
            ("Quiet.Hours.03of26.HDTV.x264-GRP", 3, None),
            ("Quiet Hours (2 of 6)", 2, None),
            ("Quiet Hours (2015) (2 of 6)", 2, None),
            ("Quiet Hours - Part 2 of 6 - The Frost Fair", 2, "The Frost Fair"),
            ("Quiet Hours Episode 2 of 6", 2, None),
            ("Quiet Hours - Ep. 2 of 3 - The Frost Fair", 2, "The Frost Fair"),
            (r"Quiet Hours (2015)\2 of 6", 2, None),
            (r"Quiet Hours\2of6 The Frost Fair", 2, "The Frost Fair"),
            (r"Quiet Hours\Season 1\Part 2", 2, "Part 2"),
            (r"Quiet Hours\Season 1\Quiet Hours Part 2", 2, "Part 2"),
            (r"Quiet Hours\Season 1\Part 2 - The Frost Fair", 2, "The Frost Fair"),
        ],
    )
    def test_the_part_is_the_episodes_number(self, path: str, number: int, own: str | None):
        result = parsed(rf"D:\Videos\{path}.mkv")

        assert (result.kind, result.best_title) == (Kind.EPISODE, "Quiet Hours")
        assert (result.episode, result.episode_title, result.piece) == (number, own, None)

    @pytest.mark.parametrize(
        ("path", "kind"),
        [
            (r"Movies\Starfall (2008) (1 of 4)", Kind.MOVIE),
            (r"Movies\Starfall (2008)\1 of 4", Kind.MOVIE),
            (r"Quiet Hours\Specials\The Night Train (1 of 4)", Kind.SPECIAL),
            (r"Quiet Hours\The Night Train Special (1 of 4)", Kind.SPECIAL),
            ("Quiet Hours - S01E05 - The Long Night (1 of 4)", Kind.EPISODE),
            ("Quiet Hours - 05 - The Long Night (1 of 4)", Kind.EPISODE),
        ],
    )
    def test_but_a_films_a_specials_or_an_episodes_is_a_piece_of_it(self, path: str, kind: Kind):
        result = parsed(rf"D:\Videos\{path}.mkv")

        assert (result.kind, result.piece) == (kind, 1)
        assert result.episode != 1

    @pytest.mark.parametrize(
        "name",
        [
            "Northern.Lights.2004.Part.1.720p.WEB-DL.x264-GRP",
            "Northern.Lights.2004.CD1.DVDRip.XviD-GRP",
            "Northern Lights (2004) CD1 [DVDRip]",
        ],
    )
    def test_a_release_says_its_part_before_its_own_words(self, name: str):
        result = parsed(rf"D:\Videos\{name}.mkv")

        assert (result.kind, result.title, result.year) == (Kind.MOVIE, "Northern Lights", 2004)
        assert (result.piece, result.episode) == (1, None)


@pytest.mark.parametrize(
    ("name", "title", "year"),
    [
        ("1995 - 12 Harbours", "12 Harbours", 1995),
        ("2014 - 2046 Miles", "2046 Miles", 2014),
        ("(1995) 12 Harbours", "12 Harbours", 1995),
    ],
)
def test_a_film_listed_by_its_year_may_start_with_a_number(name: str, title: str, year: int):
    result = parsed(rf"D:\Videos\Movies\{name}.mkv")

    assert (result.kind, result.title, result.year) == (Kind.MOVIE, title, year)


class TestSpecialsByTheirOwnNames:
    """A special called by a name of its own that ends with the word."""

    @pytest.mark.parametrize(
        ("name", "title", "whole"),
        [
            ("Christmas Special", "Christmas", "Christmas Special"),
            ("Christmas Special (2015)", "Christmas", "Christmas Special"),
            ("The.Night.Train.Special.720p.WEB-DL.x264-GRP", "The Night Train", None),
            ("Harbour Party Special 2", "Harbour Party", "Harbour Party Special 2"),
        ],
    )
    def test_all_of_a_name_that_isnt_its_shows_may_be_the_specials(
        self, name: str, title: str, whole: str | None
    ):
        result = parsed(rf"D:\Videos\Quiet Hours\{name}.mkv")

        assert (result.kind, result.title) == (Kind.SPECIAL, title)
        assert result.aka == (whole or f"{title} Special",)

    def test_after_its_shows_name_the_rest_is_its_own(self):
        result = parsed(r"D:\Videos\Quiet Hours\Quiet Hours Special.mkv")

        assert (result.kind, result.title, result.aka) == (Kind.SPECIAL, "Quiet Hours", ())

    @pytest.mark.parametrize(
        "name",
        [
            "2015 Christmas Special",
            "2015 - Christmas Special",
            "Quiet Hours 2015 Christmas Special",
            "Quiet Hours - 2015 Christmas Special",
            "Quiet.Hours.2015.Christmas.Special.720p.HDTV.x264-GRP",
        ],
    )
    def test_the_year_before_a_specials_name_is_its_own(self, name: str):
        result = parsed(rf"D:\Videos\Quiet Hours\{name}.mkv")

        assert (result.episode, result.year or result.dated) == (None, 2015)
        assert "Christmas Special" in (result.episode_title, *result.aka)

    def test_a_year_in_brackets_before_it_is_its_shows(self):
        result = parsed(r"D:\Videos\Quiet Hours (2015) - Christmas Special.mkv")

        assert (result.title, result.episode_title) == ("Quiet Hours", "Christmas Special")
        assert (result.year, result.dated) == (2015, None)

    @pytest.mark.parametrize(
        "name",
        [
            "Quiet Hours - Christmas Special (2016)",
            "Quiet Hours Special - Christmas Special (2016)",
            "Quiet Hours - Special 05 (2016)",
            "Quiet Hours - Special (2016)",
        ],
    )
    def test_a_year_after_it_is_the_specials_own(self, name: str):
        result = parsed(rf"D:\Videos\Quiet Hours\{name}.mkv")

        assert (result.kind, result.title) == (Kind.SPECIAL, "Quiet Hours")
        assert (result.year, result.dated) == (None, 2016)

    @pytest.mark.parametrize(
        "path",
        [r"Specials\2016", r"Specials\2016 Special", r"Christmas Specials\2016"],
    )
    def test_a_year_is_no_number_of_a_special(self, path: str):
        result = parsed(rf"D:\Videos\Quiet Hours (2015)\{path}.mkv")

        assert (result.kind, result.best_title) == (Kind.SPECIAL, "Quiet Hours")
        assert (result.episode, result.year, result.dated) == (None, 2015, 2016)

    @pytest.mark.parametrize(
        "name",
        [
            "The Night Train Special - Part 2",
            "The Night Train Special Part 2",
            "Quiet Hours - The Night Train Special - Part 2",
            "The.Night.Train.Special.Part.2.720p.WEB-DL.x264-GRP",
        ],
    )
    def test_a_piece_of_one_is_that_special_in_part(self, name: str):
        result = parsed(rf"D:\Videos\Quiet Hours\{name}.mkv")

        assert (result.kind, result.episode, result.piece) == (Kind.SPECIAL, None, 2)
        assert "The Night Train Special - Part 2" in (result.episode_title, *result.aka)

    @pytest.mark.parametrize(
        ("name", "own", "year"),
        [
            ("Quiet Hours - The Night Train (TV Special)", "The Night Train Special", None),
            ("Quiet Hours - The Night Train (Special) [1080p]", "The Night Train Special", None),
            ("Quiet Hours - The Night Train [TV Special]", "The Night Train Special", None),
            ("Quiet Hours The Night Train (Special)", "The Night Train Special", None),
            ("Quiet Hours - The Night Train (2016) (TV Special)", "The Night Train Special", 2016),
            ("Quiet Hours - The Night Train (TV Special) (2016)", "The Night Train Special", 2016),
            ("Quiet Hours TV Special - The Night Train", "The Night Train", None),
            ("Quiet Hours - TV Special 2 - The Night Train", "The Night Train", None),
            ("TV Special - The Night Train", "The Night Train", None),
            ("TV Special 02 - The Night Train", "The Night Train", None),
        ],
    )
    def test_the_words_in_brackets_or_with_tv_say_the_same(
        self, name: str, own: str, year: int | None
    ):
        result = parsed(rf"D:\Videos\Quiet Hours\{name}.mkv")

        assert (result.kind, result.best_title) == (Kind.SPECIAL, "Quiet Hours")
        assert (result.episode_title, result.year, result.dated) == (own, None, year)

    def test_a_bare_one_is_its_shows(self):
        numbered = parsed(r"D:\Videos\Quiet Hours\Quiet Hours TV Special 02.mkv")
        named = parsed(r"D:\Videos\Quiet Hours\The Night Train (TV Special) (2016).mkv")

        assert (numbered.title, numbered.episode, numbered.aka) == ("Quiet Hours", 2, ())
        assert (named.aka, named.dated) == (("The Night Train Special",), 2016)

    def test_a_film_in_a_folder_of_its_own_keeps_them(self):
        name = "The Night Train (TV Special) (2016)"

        assert parsed(rf"D:\Videos\Movies\{name}\{name}.mkv").year == 2016


class TestPastItsYear:
    """A name that goes on after the year its title ends with, in brackets."""

    @pytest.mark.parametrize(
        ("path", "kind", "own"),
        [
            (r"Quiet Hours (2015) - The Night Train", Kind.MOVIE, "The Night Train"),
            (r"Specials\Quiet Hours (2015) - The Night Train", Kind.SPECIAL, "The Night Train"),
            (r"Specials\Quiet Hours (2015) The Night Train", Kind.SPECIAL, "The Night Train"),
            (r"Season 1\Quiet Hours (2015) - The Frost Fair", Kind.EPISODE, "The Frost Fair"),
            (r"Season 1\Quiet.Hours.(2015).The.Frost.Fair.720p", Kind.EPISODE, "The Frost Fair"),
            (r"Quiet Hours (2015) - Christmas Special", Kind.SPECIAL, "Christmas Special"),
            (r"Quiet Hours (2015) Special - The Night Train", Kind.SPECIAL, "The Night Train"),
            (r"Quiet Hours (2015) - Special - The Night Train", Kind.SPECIAL, "The Night Train"),
        ],
    )
    def test_the_rest_is_its_own_title(self, path: str, kind: Kind, own: str):
        result = parsed(rf"D:\Videos\Quiet Hours (2015)\{path}.mkv")

        assert (result.kind, result.best_title, result.year) == (kind, "Quiet Hours", 2015)
        assert result.episode_title == own

    @pytest.mark.parametrize(
        ("path", "own", "number"),
        [
            ("Quiet Hours (2015) - Summer Special 2", "Summer Special 2", 2),
            ("Quiet Hours (2015) Summer Special 2", "Summer Special 2", 2),
            ("Quiet Hours (2015) Christmas Special", "Christmas Special", None),
            ("[Lantern] Quiet Hours (2015) - Christmas Special [1080p]", "Christmas Special", None),
            ("Quiet Hours (2015) - Long Night Special 1080p WEB-DL", "Long Night Special", None),
            (r"Quiet Hours (2015)\Quiet Hours (2015) - Summer Special 2", "Summer Special 2", 2),
            (r"Specials\Quiet Hours (2015) - Summer Special 2", "Summer Special 2", 2),
            ("Quiet Hours (2015) - Summer Special II", "Summer Special II", None),
            ("Quiet Hours (2015) - Special 2", None, 2),
        ],
    )
    def test_a_specials_number_is_its_own_too(self, path: str, own: str | None, number: int | None):
        result = parsed(rf"D:\Videos\{path}.mkv")

        assert (result.kind, result.year) == (Kind.SPECIAL, 2015)
        assert (result.episode_title, result.episode) == (own, number)
        assert result.best_title == "Quiet Hours"

    def test_a_specials_own_year_is_another(self):
        name = "Quiet Hours (2015) - Christmas Special (2016)"

        result = parsed(rf"D:\Videos\Quiet Hours (2015)\{name}.mkv")

        assert (result.year, result.dated) == (2015, 2016)
        assert (result.title, result.episode_title) == ("Quiet Hours", "Christmas Special")

    @pytest.mark.parametrize(
        "rest", ["- 1080p", "[1080p BluRay]", "- pt1", "CD2", "- Director's Cut", "- Remux-GRP"]
    )
    def test_a_releases_words_are_no_title(self, rest: str):
        result = parsed(rf"D:\Videos\Starfall (2008)\Starfall (2008) {rest}.mkv")

        assert (result.kind, result.title, result.year) == (Kind.MOVIE, "Starfall", 2008)
        assert result.episode_title is None


class TestNamesThatMislead:
    """Numbers and words that say one thing in most names, and another in these."""

    @pytest.mark.parametrize(
        ("path", "kind", "title", "number", "own"),
        [
            # A number a title starts with, and no episode's.
            (r"5 Miles to the Harbour", Kind.MOVIE, "5 Miles to the Harbour", None, None),
            (r"Glass Orchard\Season 1\10-4 The Well", Kind.EPISODE, None, None, "10-4 The Well"),
            # A show's own number, and one that's a year.
            (r"Paper Kites 2\Paper Kites 2 - Episode 5", Kind.EPISODE, "Paper Kites 2", 5, None),
            (r"2019 - 05", Kind.EPISODE, "2019", 5, None),
            # An extra's word at the end of an episode's title, after the show's, or alone.
            (r"Glass Orchard\Season 3\A Bay Preview", Kind.EPISODE, None, None, "A Bay Preview"),
            (
                r"Glass Orchard\Season 3\Glass Orchard Preview",
                Kind.EXTRA,
                "Glass Orchard",
                None,
                None,
            ),
            (r"Glass Orchard\12 - Preview", Kind.EXTRA, None, 12, None),
            # Special first, with no show to say whose it is.
            (r"Special - A Bay Christmas", Kind.SPECIAL, "A Bay Christmas", None, None),
            # The word for an episode, and nothing more.
            (r"Glass Orchard\Episode", Kind.MOVIE, None, None, None),
        ],
    )
    def test_theyre_read_as_theyre_meant(
        self, path: str, kind: Kind, title: str | None, number: int | None, own: str | None
    ):
        result = parsed(rf"D:\Videos\{path}.mkv")

        assert (result.kind, result.title) == (kind, title)
        assert (result.episode, result.episode_title) == (number, own)

    def test_a_film_counted_in_its_series_keeps_its_own_name(self):
        result = parsed(r"D:\Videos\Starfall Movies\Starfall - 03 - Ascent.mkv")

        assert (result.kind, result.title, result.series) == (
            Kind.MOVIE,
            "Starfall: Ascent",
            "Starfall",
        )
