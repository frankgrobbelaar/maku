# Changelog

Every change to Maku you'd notice, newest first. Versions follow
[semantic versioning](https://semver.org): a new major number means something you have to act on,
a new minor number brings features, a new patch number fixes things. Every version can be
downloaded from the [downloads page](https://frankgrobbelaar.github.io/maku/), and an installed Maku
shows these notes when it offers the update.

## Unreleased

## 1.11.0 - 2026-12-30

### Added
- Cards or a list. The Library's shelf and a collection's films show as poster cards, as
  before, or as a list, a row a title: its poster small, its name and what it is, and for a
  series how much of it is in your library with a thin bar, and where it stands (missing,
  complete, airing). Two small buttons beside the order pick which, and Maku remembers it,
  for the Library and for the collections' pages each, after a restart too. The films a
  collection is missing are rows in the list as well, dotted and fainter, and open the same
  card.
- The Library's tile brings you back where you were. Open a series, a film or a collection,
  go to Home, Settings or anywhere else, and the Library's tile in the nav rail opens that
  page again, as you left it (the shelf with what you searched for, too), so you needn't find
  it a second time. From a page of the Library's, the tile leads to the shelf. Maku keeps the
  place while it's open.

### Changed
- The search on the Library and on a collection's page has a line of its own, under the order
  and the view: beside them it squeezed the row.
- "Which title is this?": the search is above the guesses, in one box with them, as the
  episodes' list has its own. The box keeps one height and scrolls in its place, so what a
  search finds no longer pushes the search field and the rest of the page about while you
  type.

## 1.10.0 - 2026-12-30

### Changed
- Specials have a folder of their own. Tidy up files a special that's a title of its own, a
  single video, under `Specials\`, beside `Movies\` and named as a film is, so it's never among
  the films. A show's own specials stay in its Season 00, and what comes in episodes is filed as
  any show is, under `TV\`: each folder holds shows or single videos, never both, the way media
  server apps read a library. Tidy up proposes the moves; nothing moves until you apply them.

### Fixed
- A series' special that TMDB lists among its films was called a movie: it sat with the films in
  the Library, and Tidy up filed it under `Movies\`. TMDB has no word for such a special, so Maku
  goes by how you keep it: a film found for a video kept among a series' specials, or in the
  library's `Specials` folder, is a special, with the specials in the Library, and its page still
  reads as a one-video title's does. On "Which title is this?", "Special or extra" calls a film a
  special, and "Movie" calls it a movie again. After this update the next scan looks your films
  up again to tell which are specials; one already moved under `Movies\` stays a movie until you
  say otherwise ("Change match…" in its menu, then "Special or extra").
- One episode is "1 episode": a title's card and page, a guess on "Which title is this?" and the
  gap analysis said "1 episodes".

## 1.9.0 - 2026-12-30

### Added
- Pick a video's episode from its show's own list. On "Which title is this?", under what the
  file is, the series you picked lists its episodes or its specials: the ones your library is
  missing first, each with its name, its length and whether you have it. Maku ticks the one the
  file's name gives; tick another instead, or find it by its name or number. Tick several that
  follow each other for a file that holds more than one. For one episode, "One part of it" says
  which part the file is, and the next file in its folder can go with it as the other part: Tidy
  up names the two "- pt1" and "- pt2". "None of these" files a special as an extra the list
  doesn't name. When you change one video's match, the list opens ticked where the video is now.
  A film has no list, and when a show's list can't be had, the page asks for the number as before.

### Fixed
- "Which title is this?" opens quickly however many files wait: with a thousand of them it took
  about ten seconds, every time the page asked.

## 1.8.0 - 2026-12-30

### Added
- Change one video's match at any time: "Change match…" is in every video's menu on a
  title's page, in its details, and on Tidy up's changes and copies. "Which title is this?"
  then asks about that video alone, with Maku's guesses and the series or film it's matched
  to now marked "Matched now". Pick the right one, or search for it, and only that video
  moves, to the episode its own name gives; the page you came from says where it went, with
  "Open it". Confirm the match it has and it stays where it is for good: no rescan changes
  it. "Not a series or film: set it aside" sets it aside.

## 1.7.1 - 2026-12-30

### Fixed
- A film could be taken for another of its series from the year before or after, named much alike
  and as long, when that one was all TMDB found for its name. It waits for you now, with that one
  as a guess. The next scan looks up your films and specials again, except the ones you matched
  yourself.

## 1.7.0 - 2026-12-29

### Added
- A long show's seasons are found however they're named: by number, by a season's own name ("The
  Harbour Line Outer Isles", or a folder "02 - Outer Isles" in the show's), as a series of their
  own that runs through several of TMDB's seasons, and by the episodes' own titles when the files
  call the show something else.
- Specials are found by their own names, alone, after the show's, or in its folder ("Christmas
  Special"), and one that comes every year by its year. One file can hold several ("S00E01-E02",
  or a story TMDB lists in parts), and one special or episode can come in several files ("Part 1"
  and "Part 2", "CD1" and "CD2"): they play one after the other, and Tidy up names them "- pt1"
  and "- pt2".
- A short series named in parts is found ("Tides of the End - Part 1" to "Part 3", "Quiet Hours
  1of6"). When a film has the same name, the year in the files' names says which it is, and without
  one Maku asks.
- A film is looked for among all of its series' films as well, so one numbered in a list ("03 -
  Starfall - Ascent"), or named by its own title alone in the series' folder, is found.
- More ways of writing a name are read: "01 - Low Tide" in a season's folder, a title before its
  number, "the.harbour.line.305" for season 3's fifth episode, "Season Three Episode 4", specials
  written "The Night Train (TV Special)", season folders in German, French, Spanish and Italian
  ("Staffel 1", "Saison 1"), the numbers Windows gives files renamed together, and films in "CD1"
  and "CD2" folders.

### Changed
- The next scan looks up every video again, except the ones you matched yourself, to put right
  what Maku missed or mixed up before.
- "Which title is this?" searches for what you say the file is, an episode, a film or a special,
  and finds more by the name you type, a season's own name too. A film you pick is for that file
  and its other parts, not for every file like it. A season you give a whole folder counts on into
  the next ones when its files do. The show whose folder a video is in is one of its guesses.
- A long run of episodes reads shorter there: "Episodes 04 to 07 and 09".

### Fixed
- Tidy up took the parts of a special or an episode for copies of each other, and would have set
  all but one of them aside. So it did with a film's when their names had more after "CD1" and
  "CD2", or said "Part One" and "Part Two".
- When Tidy up can't tell whether a file is a copy of another or a different part of it, both stay
  where they are, and it says so. The one it would keep may be the shorter, say.
- Season folders with more than a number in their names, and folders counted from 1 again in each
  part of a show, put their files into season 1. They go into their own season now, or wait for
  you when nothing says which it is.
- A season's folder whose files give the season in their numbers ("Season 1\101") starts with
  that season's first episode, not the show's 101st.
- A video of two episodes named "S01E01+02", "S01E01 & E02" or "S01E01 - S01E02" is both of them,
  not only the first.
- Two shows' folders called the same ("First Season"), and two films' disc titles, are no longer
  looked up as one.
- Films of one series whose names differ by a number are no longer taken for each other, nor
  numbered films in a folder of films for a series' episodes.
- Episodes a release numbers its own way go where their own titles say, and a special counted
  among them goes with the specials.
- An episode kept twice, once as "S01E05" and once as "05", is a duplicate in Tidy up, and no longer
  two videos that wait for you.
- "Quiet Hours (2015) - Summer Special 2" is a special, not episode 2.
- A trailer or a menu beside a season's episodes ("Trailer 2") is set aside as an extra, and no
  longer waits for you.
- Videos named by their place on a disc ("Starfall_t00") are looked up by the folder they're in,
  not read as episode 1.
- A year in an episode's name or after its number no longer makes its show a different one.
- One name TMDB can't answer for no longer leaves every other video waiting for the next scan. It's
  asked about again then.

## 1.6.1 - 2026-12-23

### Fixed
- Setup, Settings and the installer give ffmpeg's licence as its build has it: LGPL 3.0 or
  later, not 2.1.

## 1.6.0 - 2026-12-17

### Changed
- The Library keeps the order you pick, and so do the collections' pages: they open in it
  however you come back to them, from the nav rail, a title's page or the next time Maku starts.
- Going back to a page finds it as you left it while Maku is open: the Library and a
  collection's page scrolled where they were, and a series on the season you picked, with its
  videos where you were in them. A series you're part way through opens on the season of the
  video you're up to, with that video in view.
- Maku is built with the newest versions of the libraries it uses: FastAPI 0.168 and Uvicorn
  0.58, which answer the window, and Vite 8.4.4, Lucide's icons 1.93 and React Router 8.5.4.

## 1.5.0 - 2026-12-09

### Added
- Keep your own links with a series or a film: its IMDb page, a fan wiki, a trailer. They sit
  in its About, after its page on TMDB and in your order, and open in your browser. "Add a
  link" (or "Edit links") gives each a name and an address; an address without https:// works
  as it is, a link without a name is called by its site, and the export lists them all.
- Settings has a new section, AI and tools: every AI model and tool Maku uses, what each is
  for, who makes it, its licence and its official page, and whether it's on this PC yet. A
  speech model can come down there before you make subtitles, or off again to free its room.

### Changed
- The engine and the window are built with the newest versions of the libraries they use:
  FastAPI 0.166 and Uvicorn 0.56, which answer the window, Tauri 2.13, the window itself, Lucide's
  icons 1.89 and Vite 8.4.

## 1.4.0 - 2026-11-22

### Changed
- The engine and the window are built with the newest versions of the libraries they use: FastAPI
  0.165, Typer 0.29 and watchdog 7.1, which notices changes in your folders, and React Router
  8.5.2, TanStack Query 5.108, Lucide's icons 1.77 and Vite 8.3.8.

## 1.3.1 - 2026-11-15

### Fixed
- "Which title is this?" asks for an episode's season as well as its number, both starting as
  the file's name gives them. Change either and the video goes exactly there, so an episode
  named S03E08 no longer lands in season 1, and the other files from the same folder whose
  names give no season go in the same season.
- A very long title no longer stretches "Which title is this?" past the window: the button
  reads "Confirm episode 3 of …", and a long title is shortened to fit.

## 1.3.0 - 2026-11-13

### Added

- A Library, right under Home on the left, holds your series and films. Its search and its order
  are still there when you come back to it.
- Coming up, in the Library under your series, is a strip you scroll sideways, opening at today:
  the episodes of your shows from the last four weeks to the left, so you can see what you've
  missed, and all that's listed ahead to the right. Each says whether it's in your library,
  missing or still to air, and a season put out on one day is one card saying how much of it you
  have.

### Changed

- Home is shorter and called Home: the library in numbers, what you're part way through and what
  needs you. "Most missing first" opens the Library in that order, a title's or collection's page
  leads back to the Library, and the note for several episodes out today opens Coming up.

### Fixed

- Making English subtitles for the whole library lights Home on the left, where it's started
  from; before, no place was lit.

## 1.2.0 - 2026-10-28

### Changed

- The engine is built with the newest versions of the libraries it uses: FastAPI 0.162 and
  Starlette 1.10. The window has Lucide's newest icons, 1.62.

## 1.1.0 - 2026-10-28

### Changed

- The window is built with the newest versions of the libraries it uses: React Router 8.5,
  TanStack Query 5.105, Lucide's icons 1.61 and Vite 8.3.5.

## 1.0.0 - 2026-10-28

Maku 1.0, the first version meant for everyday use. There's nothing to do on your part: it
updates as any version does, and keeps everything you have.

### Changed

- Setup goes on without a folder, for a PC with no videos on it yet: "Skip for now", then
  "Finish" opens Home, whose "Add a folder" adds one and scans it there and then.
- Convert and Tidy up say "No videos yet" while there's no folder, rather than that everything
  is done.
- Setup's examples of clean names are an episode and a film, named as releases name them.

## 0.2.0 - 2026-10-28

### Added

- Burnt DVDs and Blu-rays copied whole: their files (`VIDEO_TS`, `BDMV\STREAM`) are named by the
  disc's own folder ("NORTHERN_LIGHTS_DISC1" is Northern Lights), so "Which title is this?" offers
  the right film first. Maku never takes one on its own, as no name says which part of a disc a
  file is.
- A daily show's episodes named by their day ("The.Harbour.Line.2021.04.12") go to the episode
  TMDB dates that day; a day with none, or with two, waits for you.
- A name tagged with TMDB's id ("{tmdb-7206}", as media server apps write it) is that series or
  film, found without a search: the series or the film of that number whose names are the
  file's, as TMDB numbers each kind apart.

### Changed

- Home's tile of pictures larger than 1080p says what converting does to them by your standard:
  "kept at its size, up to 4K", or "brought down to 1080p". English sound reads "in the files",
  not "dubbed".
- A collection of films no longer offers "Most missing" as an order: a film misses no episodes.
- Pictures are named as people call them: 1440p is 1440p, not 4K, and a 1920x1200 picture is
  1080p, kept at its size. A TS file's change reads "TS becomes MKV".

### Fixed

- Names Maku read wrongly:
  - A name like "Glass Orchard - 01 - .x.mkv" no longer stops the scan for good.
  - An episode named by its code alone ("S01E01 - Pilot.mkv") takes its show from its folder.
  - Films whose titles end in a number ("Orchard 12 (2015)", "Paper Kites 2 (2003)") stay films,
    and a film in parts ("pt1", "Part 2") is one film.
  - An episode titled "Blood Sample" is an episode, not a sample, and one titled "Part 2" is
    that episode, not the second part of its season.
  - A daily show's episodes ("2019.01.15") are no longer taken for episode 1.
  - Language and release words after a year ("2008.German.DL") and in brackets ("[1080p]")
    leave the title, and a year past next year isn't taken for one.
  - "S01E05.S01E06" and "1x05-06" hold two episodes, and a code decides an episode's kind
    whatever its title says ("- Special").
  - Folders named Shorts, Other or Scenes are extras only inside a title's own folder, and
    `{tmdb-12345}` tags are left out of titles.
  - A film's edition ("Aliens (1986) Special Edition", "Starfall.2008.Special.Extended.Edition")
    is no part of its title, and no longer makes it a special.
  - A number inside a film's title stays in it: "Paper Kites 2 The Long Way Home (2003)" is a
    film, not episode 2.
  - "Series 2 - Episode 1", as British shows name them, and "Season.2.Episode.1" are season 2's
    first episode.
  - "Quiet Hours - Christmas Special" is the show's special of that name.
- Finding titles:
  - A show's newest episode no longer lands in season 1 while Maku's episode list hasn't caught
    up: Maku asks TMDB again first, and an episode TMDB doesn't list yet waits for you, so Tidy
    up never sets the real season 1 episode aside.
  - A series and its remake are told apart by the year in their names, and the year is searched
    with, so a film many others share a name with is found, in a scan and when you type
    "Northern Lights 1962" on "Which title is this?".
  - A film named without its year waits for you when another film of that name fits as well,
    the one closer in length first.
  - A disc's film is scored as a film when you search for it.
  - Files are no longer one episode out when TMDB gives a show's first episode no date.
  - A film that joins a collection after Maku first looked turns up by itself.
- Converting:
  - Old bit-rate tags in a file no longer set its result's ceiling or its estimate: Maku's
    results carry none, and a stale one is ignored.
  - A picture of an odd width or height (1920x803) is made one line smaller, so its result
    passes the check.
  - Sound and subtitles an MKV can't hold no longer stop a conversion: PCM becomes FLAC (32-bit
    stays PCM), float PCM stays as it is, teletext and closed captions are left out, saying so.
  - A queued file that's at your standard by its turn is passed over, not failed.
- The look:
  - Maku starts in your scheme from its first frame, with no flash of Velvet, and a reload keeps
    the scheme you chose last.
  - The notes in the window are readable in every scheme's light (Graphite's and Lagoon's were
    faint), and the queue's pictures and the empty shelf follow your scheme.
  - A light-or-dark or colours choice that couldn't be kept goes back to the one that is.

## 0.1.0 - 2026-10-27

### Added

- Maku: one app for your TV series and movies, wherever they came from (discs you ripped or
  burnt, downloads you bought, recordings). Point it at your folders, in any layout, and it reads
  every video, finds each series and film on TMDB, says what's missing or broken, tidies the
  names and folders, and converts the whole library to one standard.
- Finding your series and films on TMDB with your own free key, asked for in Setup's own step.
  Release names read as releases write them ("The.Harbour.Line.S02E03.1080p.WEB-DL",
  "Starfall.2008.EXTENDED.1080p.BluRay", "glass.orchard.s01e05e06"), with their folders, seasons
  numbered or counted straight through, specials, films in parts, and names TMDB knows in other
  languages. What Maku isn't sure of waits on "Which title is this?", with its best guesses.
- Collections: the films TMDB keeps together, on Home and on a page of their own, named as TMDB
  names them, with the films you don't have yet ("Missing films"), new ones turning up by
  themselves.
- The converting standard, 4K or 1080p: what's 4K stays 4K with its HDR, nothing is made bigger
  than it is, every sound track is kept as it is, and interlaced discs are made progressive. HEVC
  10-bit on your graphics card (NVIDIA, AMD or Intel), every result checked before it takes its
  original's place.
- Four colour schemes, each in light and dark: Velvet (wine and crimson, the default), Lagoon,
  Dusk and Graphite, in Settings › General.
- Everything Maku's sibling Kura does for its library, for yours: the gap analysis next to each
  series, clean names and tidy folders with undo, the queue and its nights, English subtitles made
  on your PC, the player, watched and Continue watching, Coming up, the overnight health check,
  search, History, backups, the tray and updates.

