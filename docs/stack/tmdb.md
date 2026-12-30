# TMDB (finding series and films)

[TMDB](https://www.themoviedb.org) is the only catalogue Maku asks. It finds every series and film
there: their names in other languages, a show's seasons with their episodes, titles and air dates,
the specials in season 0, a film's collection, the posters, wide pictures and stills. It's how
Maku knows what each video is, which episodes are missing, and what to name files so media server
apps agree.

## The key

TMDB needs a key, and it's the owner's own (the repo is public, so no key is ever in the code).
A free TMDB account has two under **Settings › API**; Maku takes either:

- the **API Read Access Token** (long, the one Maku asks for), sent as `Authorization: Bearer …`;
- the shorter **API Key** (32 hexadecimal characters), sent as `?api_key=…`.

Setup has a step of its own for it ("Find your series and films"), and Settings › Titles and
artwork has the same box (`app/src/components/tmdb-key.tsx`), whose "Settings › API" opens TMDB's
page of keys in the browser. `PUT /tmdb` checks the key with TMDB (`GET /3/authentication`) and
keeps it only if TMDB accepts it; offline, nothing is kept and Maku says to try again online. A
key that's kept starts a scan, so the videos waiting for it are looked up. `DELETE /tmdb` forgets
the key: titles already found keep what TMDB said of them.

[maku/credentials.py](../../engine/src/maku/credentials.py) keeps it in the data folder's
`credentials.json`, encrypted by Windows for the signed-in user (DPAPI, `CryptProtectData`): it is
never in `maku.db`, so no export or backup carries it, and the file is useless on another PC or
account (Maku then asks for the key again). The box shows "Key ending ab12 · kept on this PC
only".

Without a key Maku reads every video (ffprobe) but identifies none: `Catalog.tmdb()` raises
`NoKeyError`, the scan finishes with a note saying so, and Home, "Which title is this?" and the
scan show "Maku needs your TMDB key to find your series and films", with "Add your key"
(`NoTmdbKey`). The videos wait, and the first scan after a key is added looks them up.

## What Maku asks

[maku/tmdb.py](../../engine/src/maku/tmdb.py), through [maku/web.py](../../engine/src/maku/web.py):

| Request | For | Kept |
| --- | --- | --- |
| `GET /3/authentication` | Checking a key | |
| `GET /3/search/tv?query=…`, `GET /3/search/movie?query=…`, with `first_air_date_year` or `primary_release_year` when the name gives a year | Finding a show or a film by a name | a week |
| `GET /3/tv/{id}?append_to_response=alternative_titles`, the same for `/3/movie/{id}` | A show's or film's details, with every other name TMDB knows it by, and what a show calls its seasons | a week |
| `GET /3/collection/{id}` | The films of a film's collection | a week, and asked again with the film's weekly look |
| `GET /3/tv/{id}`, then again with `append_to_response=season/0,season/1,…` (20 at most per request) | A show with every episode of every season, specials included | asked again when due, or when a file's episode isn't on it |
| `GET /3/movie/{id}` | A film, as its title's row keeps it | asked again weekly |
| `GET /3/tv/{id}/images`, `GET /3/movie/{id}/images` with `include_image_language=en,null` | The posters to choose from for a title | a day |
| `https://image.tmdb.org/t/p/w342{poster_path}` and the like | A poster, a wide picture, an episode's still | once, in `artwork/` |

Answers are kept in the data folder's `cache` folder ([maku/cache.py](../../engine/src/maku/cache.py),
one JSON file per question), so a rescan asks TMDB nothing again; anything there can be deleted at
any time, and Maku asks again. A show's episode list is asked for again hourly while it airs and
weekly once it's finished, and films weekly (with their collections, which a new film may have
joined), so what's kept of them stays current. A file the kept episode list can't place has the
list asked for again at once, however recently it was: an episode can come out, and be listed,
within the hour.

[maku/core/catalog.py](../../engine/src/maku/core/catalog.py) turns the answers into plain values
(`Hit`, `Show`, `Episode`, `Film`) and into **entries**, the shape identifying weighs files against
(`Entry`): a show with all its seasons, or a film. An entry's id is the show's TMDB number, or the
film's negated (`entry_id`, `tmdb_of`), so a show and a film never share one. An entry carries every
name it goes by (TMDB's title, the original, the alternative titles), its kind ("series" or
"movie"), how many episodes, how long one lasts, when it started and ended, where it stands
(finished, airing, coming, cancelled, on a break: a film being made is coming), its synopsis,
genres, its network or first production company, and for a film, its collection's name and the
films before and after it in it (`PREQUEL`, `SEQUEL`, by release). Each episode keeps its own
synopsis (`overview`) and still (`still_path`), which an episode's details show: the still comes
from the image server at its own size (`original`; TMDB's other sizes of a still are 300 wide at
most), once, when a card first shows it.

## Finding a series or a film

[maku/catalog.py](../../engine/src/maku/catalog.py) (`Catalog`, one the engine shares, its waits
shared too) searches one kind at a time (`search_kind`): the five best of the kind the files look
like (films for a film), and the three best of the other only while none of those is sure, each
with its details and, for a film, its collection. With the year the files give, it asks for that
year's (`first_air_date_year` for a show, `primary_release_year` for a film), so a film of a name
many share is found however far down the rest TMDB ranks it; when that year has none (a name's
year can be a season's or a special's), it asks for any year's.

[maku/identify.py](../../engine/src/maku/identify.py) groups the files first
([maku/core/identify.py](../../engine/src/maku/core/identify.py), `group_files`): by the title their
names or folders give, by whether they look like a film, by the year they give, as a remake takes
its name again (`The.Harbour.Line.1985.S01E01` and `The.Harbour.Line.2019.S01E01` are two shows),
and by a season's own name where no number says which it is ([below](#a-long-shows-seasons)). A
series' files without a year go with the one year its other files give; beside two years of it,
they're looked up on their own. Files whose names or folders give TMDB's id, as media server apps
tag them (`Northern Lights {tmdb-7206}`), are that show or film: it's asked for by its id and taken,
with no search. An id names no kind (TMDB numbers its shows and its films apart, so 7206 is a show's
as well as a film's): the kind the files look like is asked for first, then the other, and only one
whose names are the files' (`tagged`, at least 60% alike) is taken. When neither is, or TMDB has no
such one, the name is searched for. Then, for each other group:

1. **The ways its name reads** are asked in turn (`searches`): the name; each of two names when it
   gives one in brackets after the other (`Glass Orchard (The Orchard)`); for a series' film or
   special named after it, its own name alone and with the series'; and for any film the other ways
   its name reads (`aka`, see [anitopy.md](anitopy.md)). It stops at the first that finds a sure
   guess. A film whose name or folder says its series is looked for among all of that series'
   films too (`_films_of`: the collections of the films TMDB finds by the series' name), which
   finds one that no search does by its own name. When nothing is found at all, the name may be
   one TMDB writes another way (`Harbourline`): what its first word finds says how (`Harbour
   Line`), and that's asked (`respelled`). A film named by its place on a disc (`Starfall
   (2008)\title_t00`) goes by its folder, and is sure only when it's as long as that film.
2. **Each entry is scored** against the group, 0 to 100, with its reasons in the words the review
   screen shows (`guesses`): how alike the names are (up to 70, the closest of every name the entry
   goes by, a name that's the title's main part, before its subtitle, counting nearly whole), the
   year (+15 the same, +5 a year off, −25 otherwise: "From 2008, not 2011"), the kind (a film for
   films +10, a series for films −30, a film for episodes −40), the episodes (+10 when the files'
   highest number fits, −20 when a finished show has fewer: "Only 8 episodes, files go up to 12"),
   the length, and +5 for TMDB's own first. A film's length is its own, so the closer the better:
   +10 as long as it (give or take 2 minutes, or 2%), +5 within a tenth, nothing within a quarter,
   −15 beyond ("98 min, not 112"). An episode's varies around the show's: +5 within a quarter (or
   3 minutes), −15 beyond. A series' films have names much alike, and their numbers tell them
   apart: `Starfall II` is `Starfall 2` and never `Starfall 3`, and one with a number the title
   lacks is never sure by its name alone. They're as long as each other and a year apart, too:
   a film whose name is only nearly an entry's (less than `FILMS_NAME` alike) is sure by a year
   that is the entry's own, never by the one next to it (`_anothers_name`). `Harbour Patrol the
   Movie - The Long Way Home (2018)` isn't First Light of 2017, when that's all TMDB has.
3. **Sure is 75, and clear of any namesake.** A guess at least that sure is taken, unless a guess
   whose names fit as well (a film of the same name from another year, a series and its remake)
   is sure too or less than 10 behind it: either could be the one (`sure_of`). A guess taken
   joins its title, its files placed in its seasons
   ([maku/core/placing.py](../../engine/src/maku/core/placing.py)). Anything else waits on "Which
   title is this?" with its best three guesses (those under 15 aren't shown), where the owner can
   also type a name: that finds more of what TMDB has (`typed`), scored against the file as what
   the owner says it is (an episode, a film or a special), and a year typed after it ("Starfall
   1962", "Starfall (1962)") asks for that year's too. While none of that is sure, the name is
   looked up as a file's is, a season's own name too ("The Harbour Line Outer Isles"). The owner's
   choice is pinned, so no rescan undoes it.

A film that only its number tells from its series' others (`Starfall Movie 3`) is a guess, not a
match: the third of the collection by the day they came out, as a release may count them its own
way (`_by_place`). It's sure when its name gives a year too and the two agree, by that place or by
a number in the film's own names; when they don't (`Starfall Movie 3 (2015)`, of a film from 2011), it waits.

A film's parts may be a short series' episodes (`Tides of the End - Part 1` to `Part 3`). They're
surely that when TMDB has a series called so with as many episodes as the names say (`1 of 3`), or,
where they don't say, with one season of 13 at most, as long as the files (`_in_parts`,
`are_all_of`). When a film has the name too, the files' year tells, and without one they wait.

A file named by its own title and no more, read as a film or as a special (`Christmas Special`), may
be an episode or a special of the show whose folder it's in, or whose name its own starts with
(`Quiet.Hours.The.Night.Train.2016.DVDRip`). It's surely that when the show's list has the title,
asked before any film when it's shorter than one and gives no year, and otherwise once no film is
called so (`_of_its_show`, `_after_its_show`). When the list hasn't, the file waits, and the
folder's show is one of its guesses ("It's in this series' folder"): a special there is hardly
another show's, so the show comes first for one, and after the films for a film.

## A long show's seasons

A long show's seasons go by names more than numbers: `Market Street Outer Isles - 05`, or a folder
called `Outer Isles`. TMDB's details of the show give each season its name (`season_names`), and
[maku/core/seasons.py](../../engine/src/maku/core/seasons.py) finds the season a text names, by its
name with the show's before it or without ("Adventures in the Outer Isles"), or by a number alone
(`Market Street\2`). A number in the file's name or its folder counts before any season's name;
half a name that two seasons share ("Northern") is neither's; and the files' numbers have to fit the
season, from 1 in it or counted through the show.

- **One series, several seasons.** Many a release has a show's later seasons as one series, called
  by the first one's name: `Market Street Storm Quest - 001` to `104`, of a season of 65. Files
  that start in that season and end well past it count on from its first episode into the seasons
  after it (`goes_on_from`).
- **Parts counted from 1.** A folder that's one part of a show, by a name none of TMDB's seasons
  has (`Market Street\Crane Years\05`), may count from 1 again, so its numbers say nothing alone.
  They count when they run on through the show, by the folders beside it (`counted_on`, `run_on`);
  otherwise the files wait. The owner's choice of the show and a season then places the whole
  folder: its files count one way, from that season's first episode on.
- **Another name.** A show the files call by a name TMDB hasn't is known by its episodes' own titles
  (`told_by_titles`), when one alone of the first three guesses has them: three of them, or fewer
  that say enough at their own numbers.

## Placing a show's files

By season and number (`S02E05`, or `05` in a `Season 02` folder), or by a number counted straight
through the show (`The Harbour Line - 30` is the 30th episode, wherever TMDB's seasons break; in a
season's folder too, when its files count on from the seasons before it, `numbered_through`). A name
that gives its season is numbered within it: an episode its season doesn't list (`S03E05` before
TMDB has it) is never counted from the show's first instead, nor is a file in a season's folder
counted back into an earlier season. When the kept list can't place a file, the show's list is asked
of TMDB again first; one TMDB still doesn't list waits for the owner, and choosing its show asks
which episode it is ("The Harbour Line has no season 3 episode 5"). A daily show's file, named by
the day it aired (`The.Harbour.Line.2021.04.12`), is the episode TMDB dates that day; when none or
two aired that day, it waits. A file holding two episodes (`s01e05e06`) keeps both. A number may
give the season and the episode in one (`Season 2\205`), when all of a folder's do (`as_numbered`).
With no season's folder that's so when nothing else fits (`gives_both`): a folder of several
seasons', each from its first episode on, or `quiet.hours.205.hdtv` of a show with far fewer than
205 episodes. A file as long as a film isn't the episode a number alone says it is. Two files that
land on one episode with different numbers are both left for the owner; `- 05` and `S01E05` are one
number, so they're copies.

The files' own titles are weighed in after their numbers
([maku/core/own_titles.py](../../engine/src/maku/core/own_titles.py)): releases leave out episodes
that never aired abroad, end seasons elsewhere, or count a special among them. `Glass Orchard -
S01E05 - The Frost Fair` is TMDB's S01E06 when that's the one called so, and a file beside it whose
title says nothing goes as the ones around it do: one on as well, or left for the owner where the
ones before and after it disagree. [maku/core/listed.py](../../engine/src/maku/core/listed.py) finds
an episode by its title however it's written: with the show's name, a part in words or digits, or
a letter wrong. A title that fits two episodes, or fits its own number's nearly as well, moves
nothing.

A special goes into season 0:

- by its number there (`S00E03`, or `03` in a `Specials` folder), unless the titles beside it show
  that the release counts its specials its own way. A number that ends its own name
  (`Summer Special 2`) isn't that;
- by its own name among the show's specials, or its episodes (`Special 05 - The Night Train`), or by
  the names or the day of a film TMDB has of it too. One that comes every year
  (`Christmas Special (2016)`) is only the one of its year;
- several in one file by their numbers (`S00E01-E02`), or by the story when TMDB lists it in parts
  ("The Long Crossing (1)" to "(3)") and the file is as long as they are together. A file that is
  one of the parts (`The Long Crossing - Part 2`) goes to that one;
- one in several files (`The Night Train - Part 1`, `- Part 2`) as the same special each. They're
  its pieces and no copies of each other (see [architecture.md](../architecture.md)).

One the show's list doesn't name is looked up by its own name, read as the series' (`The
Harbour Line: The Night Train`), and placed only when TMDB keeps it as a film or a one-off show: a
title of its own, or its show's special by the names TMDB gives it. The owner's choice of a film
for one of several files alike is that file's alone, with its other pieces; the others wait.

TMDB has no word for a special that's a title of its own: it lists one among its films, with a
film's facts and no episodes. Maku calls such a film a special when it's kept as one
(`titles.special`): found this way for a file kept among a series' specials, kept in the library's
own `Specials` folder, where Tidy up files one, or called so by the owner on "Which title is
this?". It's still TMDB's film in the records (its page there, its collection, its poster).

## Collections

A film's details name the collection it belongs to (`belongs_to_collection`), and Maku asks for the
collection's films. The films of one collection make one franchise (the engine's word; the app says
"collection"), named as TMDB names it ("The Starfall Collection"), with a page of its own; a series
always stands alone, as TMDB ties no show to another. The rest of a collection, the films the
library lacks, is looked up in the background
([maku/franchises.py](../../engine/src/maku/franchises.py)): six entries at each of the watcher's
looks (every 15 seconds, so about 24 a minute), the ones not asked about yet first, then each
again weekly, or daily while it's still to come, its collection asked for afresh with it, so a
film that joins the collection turns up by itself. A collection's page lists them under "Missing
films", a coming one as "Coming".

## Limits and errors

TMDB allows dozens of requests a second; Maku asks far fewer.
[maku/web.py](../../engine/src/maku/web.py) gives a busy (429) or briefly failing (5xx) service a
few more tries, waiting as long as it asks (Retry-After) up to two minutes, and turns everything
else into a sentence: "TMDB didn't accept the key (…)", "Maku couldn't reach api.themoviedb.org
(…)". A lookup TMDB can't answer holds up only the files it was for: the scan goes on with the
rest, says so, and the next one asks again (`_Missed`). Files TMDB refused, which may be about their
name alone, wait on the review screen meanwhile, unless they had a match. Two failed lookups in a
row mean TMDB is away: the scan places what it's sure of, and asks nothing of the owner.

## Terms and credit

TMDB's API is free for non-commercial use with attribution. Maku shows "This product uses the TMDB
API but is not endorsed or certified by TMDB" with TMDB's logo beside it, smaller than Maku's own,
in Settings, under About and under Titles and artwork: `components/tmdb-credit.tsx`. The logo is
TMDB's "alt short" file from its logos page, unchanged (`app/src/assets/README.md`); it's the one
picture the repo carries that isn't Maku's own, and the third-party notices say it's TMDB's.

## Tests

No test reaches TMDB, and there's no key in the repo: `tests/fake_web.py` answers instead, and
`tests/tmdb_data.py` builds TMDB's answers in TMDB's shape (shows with their seasons, films and
their collections, searches) for the made-up titles each test names. `tests/services.py` is the
made-up world most tests ask, its searches keeping to a year as TMDB's do; a test can add to it,
such as the 1985 series The Harbour Line that the 2019 one remade, or six other films called
Northern Lights, more popular than the 2004 one. Its long show is Market Street, five seasons with
names of their own, five films and specials in one file, several and parts:
`tests/test_long_shows.py` puts a library of it through the ways releases name such a show.
