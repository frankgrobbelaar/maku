# anitopy (reading file names)

[anitopy](https://github.com/igorcmoura/anitopy) 2.1.1 turns a release's file name into its parts:
title, episode number, season, year, release group, resolution. It is a Python port of Anitomy, a
release-name parser, and knows how releases number and tag their files. Maku wraps it in
[`maku/core/names.py`](../../engine/src/maku/core/names.py) (`parse_name`) and adds its own rules:
for scene names, for what only the folders know, and for what anitopy gets wrong. A name is a
hint: matching it against TMDB confirms it ([tmdb.md](tmdb.md)).

## Why anitopy

Maku kept its sibling Kura's parser, with the rules and tests built on it. anitopy reads numbers
counted straight through a show (`The Harbour Line - 112`), release groups and resolutions well,
and it is small and pure Python. guessit, the usual parser for scene names, read such numbers as
seasons (`112` as S01E12, `(2011)` as season 2011) when Kura compared the two on 2026-10-10.
Scene names are what anitopy reads least well (it leaves a film's year and a release's words in
the title, and misses `s01e05e06`), so Maku reads those itself (below).

anitopy hasn't had a release since 2022, but Maku's rules cover its gaps, and the tests pin the
behaviour, so swapping parsers later is safe.

## What Maku adds

`parse_name` puts four readers together: anitopy, [`scene.py`](../../engine/src/maku/core/scene.py)
(a release's name by its parts), [`folders.py`](../../engine/src/maku/core/folders.py) (what the
folders say) and [`pieces.py`](../../engine/src/maku/core/pieces.py) (an episode in several files).
It takes how long the file is too, once the scan has read it: where only a number or a year tells a
film from an episode, a file under 65 minutes is no film. What a name doesn't clearly say is left
out: a wrong season puts a video in another's place, and one not known waits for the owner.

- **Scene names.** A scene name's title ends where its episode code, its air date, its year or its
  release's words begin (`read_scene`). `The.Harbour.Line.S01E02.1080p.WEB-DL.DDP5.1.H.264-GROUP` is
  The Harbour Line, season 1, episode 2; `glass.orchard.s01e05e06.1080p.bluray.x265-grp` holds
  episodes 5 and 6 (so do `S01E05-E06`, `S01E05-06`, `S01E05+06`, `S01E05 & E06`, `S01E05.S01E06`,
  `1x05-06`, `1x05x06` and `Episode 5 & 6`; `1x05` is an episode code too, and `S2019E05` one of a
  season numbered by its year); `Show.Name.2019.S01E01` is Show Name of 2019.
  `Starfall.2008.EXTENDED.1080p.BluRay.x264` is the film Starfall of 2008, and so are
  `Starfall (2008) Director's Cut`, `Starfall.2008.1080p`, `Starfall.2008.German.DL.1080p` and
  `Starfall [1080p] (2008)`; `Northern Lights 2004` is Northern Lights of 2004. A year ends the
  title only when nothing, its own bracket or the release's words follow it (its source, sound, cut
  or languages: `EXTENDED`, `German`, `DL`, `MULTi`, `VOSTFR`, `NORDiC`…), and a release's word
  before a year is the title's (`The Web of Lies (2006)`); a year followed by another is the title's
  too (`Blade.Line.2049.2017.1080p` is Blade Line 2049, of 2017), and so is one past next year by
  the PC's clock (`Starfall 2049`). A release's words in brackets inside a title go (`[1080p]`,
  `(Extended)`); a name's own brackets stay. What comes between an episode code and the release's
  words is the episode's title (`Harbour Line S03E08 Finale`), but source words (`WEB`, `BluRay`),
  codecs and languages never are. Dots and underscores are spaces when the name has none of its own.
  A name listed by its year is read with the year after it (`2008 - Starfall`, `(2008) Starfall`),
  and a checksum's digits are no year's (`[001D1999]`).
- **Episode codes decide.** A name with an episode code is an episode (a special in season 0),
  whatever its episode's own title says: `Glass Orchard (2012) - S02E07 - Special`, `… - Movie`,
  `… - Blood Sample` and `… - Part 2` are episodes 7 of season 2, and the code's season is no
  part's. A name that is its code alone (`S01E01 - Pilot.mkv`, `s01e05.720p.hdtv.x264-grp.mkv`) has
  no title of its own: its folders name the show, and what follows the code is the episode's title.
  A season and an episode written out are read as their code (`_SPELLED_CODE`):
  `Season 2 - Episode 1`, `Season.2.Episode.1`, `Season Two Episode 1` and British shows'
  `Series 2 - Episode 1` are `S02E01`. A recap numbered between two episodes (`S01E13.5`) is a
  special with no number of its own.
- **Numbers first.** `05 - The Well`, `05. The Well`, `[05] The Well` and `S01 05 The Well` in a
  show's or a season's folder, and `Episode 05 - …` anywhere, start with the episode's number, and
  what follows is its own title (`_number_first`). A list's number before a film goes (`01 - The
  Harbour Line - The First Movie (2020)`), and one that's a title's own stays (`12 Harbours`, `91
  Nights - 03`).
- **Two numbers.** `Glass Orchard 101 - Episode 1` and `Glass Orchard - 02 - Episode 2` say one
  thing twice. `Glass Orchard - 02 - Episode 5` may be season 2's fifth or a second episode called
  so: the show's other files tell (`told_apart` in
  [identify.py](../../engine/src/maku/core/identify.py)).
- **Own titles.** A file named by its own title and no more in a season's folder, or in one of a
  show's specials (`Season 01\The Well`, `Specials\The Night Train`), is that episode or special of
  the folder's show (`_own_name`), found by its title in the show's list. In any other folder it's
  read as a film until TMDB's list says otherwise ([tmdb.md](tmdb.md)). In a season's folder the
  title may come before the number (`The Well - S01E05`, `The Well 05`: `own_title_first`), and a
  show be called by its initials (`go.s01e05`: `short_for`).
- **Years beside a number.** A year before an episode's number is the show's
  (`The Harbour Line (2019) - 05`). After it, it's as often the episode's own, so it's kept as a
  hint (`dated`), and one in the episode's title is the title's (`Storm of 1999`). A folder's year
  is the season's own after a later season's number (`Market Street Season 02 (1999)`). What a name
  says after its show's year is its own title (`Quiet Hours (2015) - The Night Train`,
  `… - Summer Special 2`: `past_its_year`), a release's words aside.
- **Daily shows.** A daily show's episode goes by the day it aired: in
  `The.Harbour.Line.2019.01.15.Guest.One.720p.HDTV-GRP` and `The Harbour Line - 2019-01-15 - Guest
  One` the title ends at the date, the episode's title follows it, and the day is kept as `aired`
  for placing it by TMDB's air dates, never read as an episode number (anitopy took the month for
  one) nor its year as the show's. A day that never was (`2019.02.30`) gives no `aired`, and the
  file waits for the owner. A season's folder may be numbered by its year (`Season 2019`).
- **Folders.** A `Season 03` (`S03`, `Series 3`, `Season_03`, `Season Three`, `Third Season`, and
  other languages' `Staffel 3`, `Saison 3`, `Temporada 3`, `Stagione 3`) or `Specials` folder gives
  `folder_season`; the show folder above it (`The Harbour Line (2019)`) gives `folder_title` and the
  year. A season's folder named after its show gives both: `The Harbour Line Season 02`,
  `The Harbour Line 2nd Season`, `The Harbour Line S2` and `Glass Orchard (Season 2)` are the show
  and its season (`Glass Orchard S01-S04` holds several, so it gives none). A disc of one
  (`Season 2 Disc 1`, `Season 2\Disc 1`) gives it for files with a code or a title of their own, as
  bare numbers may count from 1 again on each. A release's folder is read as its files are:
  `Quiet.Hours.S02.1080p.BluRay.x264-GROUP` is Quiet Hours' season 2, and
  `Paper Kites 1999 DVDRip XviD-GROUP` is Paper Kites of 1999. A folder name's tags at its end go
  when they hold a release's words or a number (`[Group] The Harbour Line (S01-S03) [BD]` is
  `The Harbour Line`), a year among them kept; a name's own brackets stay. General folders
  (`Downloads`, `Movies`, `TV`, `Burnt`, `Rips`, `Extras`, `Shorts`…) never count as titles, and one
  in a show's that only says how its files are kept (`Old rips`, `DVD`, `001-050`) says nothing.
- **Seasons called by a name.** `Season 01 - First Harvest`, `Glass Orchard\02 - Winter Harvest`
  and `Market Street Outer Isles\Market Street - 05` give the season's own name (`season_name`),
  and so does a folder that's only a number (`Glass Orchard\2`). Which season that is, TMDB's
  names for the show's seasons say ([tmdb.md](tmdb.md)). A folder in a show's with a name of its
  own may also be a title apart from it, so the show is kept as `inside`.
- **Folders of films and specials.** A folder of a show's films or specials (`The Harbour Line
  Specials`, a release's `2a. Movies`) is passed over for the folder above. A bare number in one of
  specials is a special; in one of films it's the release's count (`Starfall Movies\03` is
  `Starfall Movie 3`), and so it is in a library's `Movies\Starfall`. A library's own folder of
  films makes a numbered file a film, not an episode, unless it's shorter than one, has an episode
  code, or is in a season's folder or one of series (`Movies\TV Shows`).
- **Id tags.** Media server apps' tags in a folder's or a file's name (`{tmdb-12345}`,
  `[tmdbid-12345]`, `{imdb-tt1234567}`, `{tvdb-98765}`, `{edition-Director's Cut}`) are no part of
  the title. TMDB's id, from the file's name or the folder that names its show or film, is kept as
  `tmdb_id`, for identifying it. A film's edition written out after its title or year goes too
  (`_EDITION`: `Special Edition`, `Special.Extended.Edition`, `Collector's Edition`, `Director's
  Cut`, `Theatrical Version`), when the end of the name, a bracket, the year or the release's words
  follow it: its `Special` makes it no special, and a year after it is still the film's. A title
  that is one (`Deluxe Edition (2016)`) stays, and so does a show's name an episode follows
  (`Glass Orchard Special Edition - 05`).
- **Films.** A film in a folder of its own, named as the folder is
  (`Starfall (2008)\Starfall (2008).mkv`, or Maku's own `… - pt1` for its first part), is that film,
  the way films are filed, whatever its name holds. A film in parts (`CD1`, `CD2`, `Disc 2`, `pt1`,
  `Part 2` or `(1 of 2)` at the end of its name, or in folders of its own called so: `film_part`) is
  one film, and the part is no episode and no part of its title; a `Part 2` after anything but a
  film's year may be a title's own (`… - The Long Night Part 2`). A film's title can hold a number,
  which anitopy takes for an episode's: before the film's year (`Orchard.12.2015`,
  `Paper Kites 2 (2003)`, `Paper Kites 2 The Long Way Home (2003)`), the number is the title's,
  unless a dash comes before it (`Glass Orchard - 05 (2012)`), the file is in a season's folder, or
  words follow a number written as an episode's is (`Glass Orchard 05 The Well (2012)`). A series'
  release that numbers its films (`The Harbour Line - Movie 02 - Low Tide`) makes each a film titled
  `The Harbour Line: Low Tide`, with `series` The Harbour Line; the release's number counts its own
  films, not TMDB's, so it's left out. The other ways a film's name reads are kept too (`aka`): less
  of what a release writes after it (`Starfall 4Ever - Aurora - Voice of the Deep` is
  `Starfall 4Ever` as well), and in its show's folder the show's name before it
  (`Market Street\Movies\The Runaway Tram`). `The Movie` goes from the end of a title, but not where
  it tells the film from its series' others (`The First Movie`, `Market Street 3 - The Movie`).
- **Specials.** `The Harbour Line - Special 05 - The Night Train` is a special of The Harbour Line
  named The Night Train, which places it among the show's specials by name, and so is
  `Quiet Hours - Christmas Special` one named Christmas Special (`Quiet.Hours.Christmas.Special`
  too, in Quiet Hours' folder); season 0 in a name (`S00E03`) or a `Specials` folder is a special
  too, and so is `The Night Train (TV Special)` (`with_special`). One called `Christmas Special` and
  no more may be of any show, so its whole name is kept (`aka`) for the folder's show to say. A year
  in it is its own, before it too (`2016 Christmas Special`: `dated`), as is a bare one in a folder
  of specials (`Christmas Specials\2016`). A show whose name has the word keeps it as its name's:
  anitopy reads the word each time it's there, so `The Special Ones Special 05` is a special (one
  more than the name holds) and `A Very Special Harbour (2015)` a film.
- **Copies and samples.** `(copy)`, ` - Copy` and ` (2)` are removed before parsing and set
  `is_copy`, unless Windows numbered a season's files so when they were renamed together
  (`Season 1\Glass Orchard (1)` to `(12)`: `_counted_by_windows`). A release's sample
  (`starfall.2008.1080p-sample.mkv`, `Starfall 2008 sample.mkv`,
  `glass.orchard.s01e05.720p.hdtv-sample.mkv`, or anything in a `Sample` folder) is an extra, never
  the film or the episode; an episode's own title may end with such a word, after its code or after
  a dash and its number (`… - S02E07 - Blood Sample`, `Glass Orchard - 05 - Behind-the-Scene`). So
  is a video called by its kind of extra and no more in a season's folder or a title's own
  (`Season 03\Trailer 2`, `Starfall (2008)\Interview`: `_called_by_its_kind`); in one of specials,
  `Deleted Scenes` and the like may be on the show's list, so they stay specials. `Other`, `Scenes`
  and `Shorts` folders hold extras only right inside a title's own folder (a season's, or one with
  its year: `Starfall (2008)\Shorts`); a library's own (`Animation\Shorts`) holds films.
- **Discs.** A disc's own files, as a burnt DVD (`VIDEO_TS\VTS_01_1.VOB`) or a Blu-ray copied whole
  (`BDMV\STREAM\00000.m2ts`) keeps them, go by the disc's folder above those: `NORTHERN_LIGHTS_DISC1`
  is Northern Lights, `Starfall (2008)` Starfall of 2008; a library's folder (`DVDs`, `Burnt`) names
  none. They're looked up as a film and offered on "Which title is this?", never taken on their own:
  which part of a disc a file is, no name says. A disc's number is no episode's (`Glass Orchard
  Disc 1`), and neither is the place on it a ripper gives a video (`Starfall_t00`: `ripped`).
- **Pieces.** An episode or a special in several files says which each is at the end of its name
  (`The Night Train - Part 2`, `… CD2`, `… (2 of 3)`) or with a letter after its number (`S00E05b`):
  `piece`. Whether they hold one episode between them or are copies of it takes all their names and
  lengths (`pieces_of`; see [architecture.md](../architecture.md)).
- **Series told in parts.** One of four parts or more is an episode
  (`Quiet.Hours.1of6.The.Frost.Fair`: `_counted_of_all`), and so is a part in a season's folder
  (`Season 1\Part 2`), unless files beside it have numbers of their own. One of fewer is a film's
  piece until TMDB has a short series called so (`Tides of the End - Part 2`: `told_in_parts`; see
  [tmdb.md](tmdb.md)).
- **Kinds.** Episode (an episode code, a number, or a daily show's day), special (season 0, or a
  name that says so), movie (no episode number nor day), extra (a sample, a trailer, a menu, a
  creditless opening or ending) or a disc's own file.
- **Clean titles.** Type and release words at the end of a title (`Movie`, `Final`) are removed,
  but not `End`, which anitopy reads as a release's word wherever it is and titles end with; a
  title that is only a number becomes the episode (`05.mkv` in a season's folder). A year in
  brackets with more in them (`(2016 BluRay - 1080p)`) gives the year, which anitopy passes over;
  a span (`1999-2004`) or a checksum doesn't.
- File-name values (`title`, `season`) and folder values (`folder_title`, `folder_season`) stay
  apart, because they can disagree: `Season 02\The Harbour Line - 14.mkv` may be counted straight
  through the show. Matching decides: a season's folder whose files count on from the seasons
  before it places them by their numbers (`numbered_through` in
  [maku/core/placing.py](../../engine/src/maku/core/placing.py)).

## Things to know

- anitopy keeps its state in module globals, so `parse_name` takes a lock; never call
  `anitopy.parse` directly.
- anitopy 2.1.1's search for an episode's own title (`Parser.search_for_episode_title`) went round
  forever, holding that lock, on a name whose episode number is followed by a dash and nothing it
  can read (`Glass Orchard - 01 - .x`, `Glass Orchard - 01 - .2`): ported from Anitomy, it takes
  "no token left" for "start again from the first". `names.py` puts in the same search when it's
  imported, ending there as Anitomy's does. When anitopy moves past 2.1.1, the hang test in
  `test_names.py` (run in a child process, so a hang fails it rather than stopping the run) says
  whether its own search still needs it.
- anitopy fails on a name that ends with a word it looks for a number after (`Glass Orchard - 12 - A
  Very Special Episode`), and splits a number at its comma (`10,000 Lanterns`): `_anitopy` reads the
  first without the word, and keeps the comma from it.
- anitopy ships no types; `engine/typings/anitopy/__init__.pyi` declares the one function Maku
  calls, and the search above reaches `anitopy.parser` by name (`importlib`), untyped.
- A year is never past next year's by the PC's clock (`_this_year` in `names.py`; a test fixes it).
- Add every name that parses wrongly to `engine/tests/core/test_names.py` before fixing it, with a
  made-up title in the shape the real one had.
