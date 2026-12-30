# App UI: guide for coding agents

The UI lives in `app/src`: React 19, TypeScript 7, Tailwind 4, built by Vite. The Rust shell in
`app/src-tauri` has [its own guide](src-tauri/AGENTS.md). Start with [../AGENTS.md](../AGENTS.md)
and [../CLAUDE.md](../CLAUDE.md).

## Build to the design

- Every screen follows its board in Kura's canvases (Kura's
  [docs/design/](https://github.com/frankgrobbelaar/kura/tree/main/docs/design) has them as
  pages): layout, spacing, states. The words are Maku's (series and films, "Which title is this?",
  collections), and the colours are Maku's tokens, never a board's own values. "Which title is
  this?" has Maku's own boards as well, 3.3 to 3.6 of the Maku Workflows canvas, and so have
  the Library and a collection's page as cards or a list, 2.3 and 2.4
  ([docs/design/workflows.html](../docs/design/workflows.html)).
- Use only Maku's tokens (`src/styles/tokens.css`). Every colour token reads the scheme the owner
  chose (`--scheme-*`, picked by `data-scheme` on `<html>`), so a screen built from them is right
  in all four. Tailwind's own palette and scales are switched off on purpose; if a value isn't a
  token, ask the owner before adding one, with its value in every scheme, light and dark.
- Light and dark come from the same classes: every colour token holds both (`light-dark()`), and
  the page follows the window's theme. So no `white/…` or `black/…` on the interface (`bg-tint/6`,
  `border-rule`, `bg-field`, `bg-well` instead; see [design.md](../docs/design.md)); white and black
  only on artwork, and in a part that stays dark, which carries `scheme-dark`. Check a new screen
  in both and in each scheme: `color-scheme: light` on `<html>` shows it light, and
  `data-scheme="lagoon"` (or `dusk`, `graphite`) shows it in another scheme.
- One primary (accent) action per view; the rest are secondary or ghost buttons.
- Every screen designs its loading, empty and error states, following the "small things" board:
  name the problem, say what Maku did, offer the next step.
- Motion: `ease-cinema`, 120 / 200 / 320 ms, `animate-fade-up` for entrances. Reduced motion is
  handled globally; don't work around it.
- Accessible as built: real `<button>` and `<a>`, labels on icon-only buttons, visible focus, a
  keyboard path for everything, `role="alert"` or `role="status"` for messages that appear.
- Only the page scrolls. A page starts with its top, its header or a breadcrumb, carrying
  `page-top`, so it stays put while the rest scrolls under it. The one exception is the Library's
  Coming up, a strip that scrolls sideways through the days, as the owner asked.
- Say what a thing does, never which media server reads it: no media server app is named
  anywhere in the UI ("Clean names", not whose names they are).
- Markdown (Maku's reports) shows through `components/markdown.tsx`, as a reader sees it.
- More about one thing, a film a collection lacks say, opens in a card over the page
  (`components/ui/dialog.tsx`): below the title bar, the page dimming behind it, closed by Escape,
  its cross or a click beside it. The card itself takes the focus as it opens, not its first
  button. One that has a picture carries it across its top (`DialogPicture`: a still, or a cover
  blurred into a backdrop; the featured panel's colour and its orb when there's none), its cross
  on the picture; one without has a header (`DialogHeader`). A long card scrolls inside its body,
  its foot (`DialogFooter`) staying put. A synopsis, genres, facts and "On TMDB" come from
  `components/about.tsx`; the shell opens TMDB's page by number (`lib/links.ts`), as the window
  can't open addresses itself. Panels with a heading are `components/panel.tsx`.
- A title's About ends with its page on TMDB, then the links the owner keeps with it, in their
  order, each named as the owner named it or by its site, and "Edit links" ("Add a link" while
  it has none), which opens Links (`features/title/links-dialog.tsx`): a name and an address a
  row, an address without its scheme taken to be https, an empty row dropped, and one that
  isn't a web address saying so under it. Links open through the shell's `open_link`
  (`openLink` in `lib/links.ts`), which opens nothing but http and https.
- Settings > AI and tools (`features/settings/ai-and-tools.tsx`) lists everything Maku uses
  (`useUsedTools`): the AI models, then the tools, each with what it's for, when it comes, who
  makes it, its licence and official page, its size and whether it's on this PC, by shape. What
  isn't can come down there; a model fetched when asked can come off again (`useRemoveTool`).
- Wherever a video file shows, its row's "More" menu (`components/ui/menu.tsx`, Radix's dropdown)
  has "Show in folder" and "Copy path" (`components/file-actions.tsx`), with a line under the row
  saying how that went; deleting sits last, apart, as "Delete…". A video Maku has a record of
  has "Change match…" there too (`ChangeMatchItem`): on a title's page, in a video's card,
  and on Tidy up for a change that is the video's own and for a copy. It opens "Which title is
  this?" for that one video (`/match?file=`, with `&from=tidy` from Tidy up, which the
  breadcrumb and `sectionOf` follow), the series or film it's matched to now marked "Matched
  now"; the page it leaves for is told what became of the video in the address's state
  (`rematched`) and says so (`components/rematched.tsx`). On "Which title is this?" the series
  picked lists its episodes or specials to pick the file's from
  (`features/match/episode-list.tsx`, `useEpisodeList`): `usePick` holds the ticks, which start
  where the list came ticked and are the owner's from their first change, `pickSent` is what
  goes with the choice, and the page keeps its number boxes for when there's no list. A long
  list is one stop for the Tab key, the arrow keys going along it. A title's videos and episodes
  open in full in a card (`features/title/video-details.tsx`) with a picture from the episode
  across its top (`useFilePicture`, `useEpisodePicture`) and Play on it, what happens in an
  episode hidden till asked behind a blur of its words' shapes (as it gives the story away), and
  the video or episode before and after it at its foot, in the order the page lists them. The
  picture of an episode not yet watched is blurred till asked too (`DialogPicture`'s `spoiler`),
  when the engine says it's from the episode (`source` "episode", from `Maku-Picture`).
- Lists of titles group them by type through `components/title-groups.tsx`: series, then movies,
  then specials (`KIND_ORDER` in `lib/kinds.ts`), and the Library's shelf puts collections first.
  The orders that look across types ("Recently added", "Most missing") list everything together.
  A collection is a franchise to the engine (`useFranchises`); the UI always calls it a
  collection. What a title is (`kind`) and whether it's one video (`film`) are two things: a
  special that's a title of its own is one video, as a film is, with no episodes. Words for one
  video ("Released", "Its file", "The special" in Continue watching, a card without a count)
  follow `film`, never `kind === "movie"`.
- A list of titles shows as poster cards or as a list (boards 2.3 and 2.4): `TitleGroups`
  (`components/title-groups.tsx`) is given the view and each title as a `card` and as a `row`,
  and lays either out under the same headings, a group's rows in one glass panel with a rule
  between them. `ViewControl` sits right after the sort (the list's search on a line of its
  own under them, where it doesn't squeeze them), and the choice is kept as the order
  is (`useKeptView`, `keptView` and `keepView` in `components/view-control.tsx`; the
  Library's and the collections' pages' apart, cards till a list is picked). A row
  (`components/title-row.tsx`: `ROW`, `RowWords`, `RowEnd`, `RowTag`) says what its card says,
  from the same words (`tagOf`, `titleFacts`, `franchiseFacts` in `components/title-card.tsx`),
  and a film a collection lacks is a row too (`MissingRow`). The loading shape follows the
  view (`RowsSkeleton`), and so does what `useKeptScroll` is told the page shows.
- Home is the library in numbers, Continue watching and what needs the owner. The series and
  films are the Library's (`features/library/`, right under Home in the nav rail): the shelf, its
  search and order kept in its address (`?q=`, `?sort=`, so Home's "Most missing first" opens
  `/library?sort=missing`), the order picked last kept for next time too (`keptSort` and
  `keepSort` in `components/sort-control.tsx`, as is the collections' pages', where films alone
  show "Most missing" kept from elsewhere by release date), and Coming up first under the series'
  heading (a group's `lead`), or at the top in an order that looks across types. Coming up opens
  at today, the last four weeks to its left and all that's listed ahead to its right, each show's
  day saying whether the library has it. A title's and a collection's pages, and what's asked of
  one of them, sit in the Library (`LIBRARY` in `components/breadcrumb.tsx`, and `sectionOf`).
- A page opens as it was left while Maku is open (`lib/kept.ts`): the shell makes `<main>` anew
  for every address, so a page that wants its scroll back calls `useKeptScroll(view, ready)` once
  its data is in, `view` naming what it shows (its order and search: another view starts at the
  top). A list inside a page keeps its own (`keptListTop`, `keepListTop`), as a series' season
  does, and the season picked is kept with it (`keptPick`, `keepPick`); with none picked, a
  series opens on the season of the video Continue watching would play, that video in view. The
  nav rail notes the page of the Library's that's open (`keepLibraryPlace`; `isLibraryPage` in
  `components/shell/sections.ts`: the shelf, a collection, a title, not what's asked of one),
  and from another place its Library tile leads back there; from a page of the Library's, to
  the shelf.
- A list that grows long has a search (`components/search-field.tsx`), shown once there's more
  than one thing in it: it narrows the list as you type, wanting every word however it's written
  (`lib/search.ts`), keeps to the page's address (`?q=`) so going back finds it, and says when
  nothing goes by it. What it hides isn't acted on: Tidy up applies, and the queue's ticks move,
  only what's found. History's filter asks the engine (`useHistory(query)`), as History comes a
  few days at a time.
- The title bar's search (`components/shell/library-search.tsx`, as the boards draw it, without
  their Ctrl K) asks the engine (`useSearch`) once the owner stops typing and lists the series,
  films, episodes and videos it finds under the field: arrow keys and Enter, or a click, open one,
  once the list answers what's typed. An episode or a video opens its title's page searched for it
  (`?q=`, with `state.videos`, which takes the page down to its videos); a video Maku files under
  no title, an extra, shows in its folder.
- Without a TMDB key Maku identifies nothing: Home, "Which title is this?" and the scan say so
  and lead to the key (`NoTmdbKey` in `components/tmdb-key.tsx`). The key itself is asked for in
  Setup's own step ("Find your series and films") and in Settings › Titles and artwork.
- Deleting asks first, beside what goes (`components/delete.tsx`, on a title's page and on "Which
  title is this?"), says where it goes and for how long, and offers it back right after. Nothing
  is ever deleted outright; emptying a drive's quarantine early to make room
  (`features/convert/no-room.tsx`) asks once more and says it can't come back, and choosing to
  delete converted files' originals (Convert, Settings) says the same where it's chosen.
- While Maku's records are damaged, the way back (`features/records/`) stands in for every page
  (`components/shell/app-shell.tsx`): the engine answers nothing else.
- A video plays in the player over whichever page is open (`features/player/`, its provider in
  the shell): a page offers Play with `usePlayer().play(items, index, from)`, the videos after
  `index` playing next. Its `<video>` plays the engine's stream address (`streamAddress` in
  `lib/engine.tsx`), which carries the video's ticket instead of the token. The player stays
  dark in light mode (`scheme-dark`), as a picture does. A `PlayItem`'s `resume` is where the
  video stopped last time: Play picks it up there unless `from` says otherwise, and the player
  tells the engine where it is as it plays (`usePositionNote`), a look of a few seconds aside.
- English subtitles are asked for on their own page (`features/subtitles/make-page.tsx`, at
  `/subtitles?title=7&season=1`, or `/subtitles` for everything without English): a title's
  videos and Home's card lead there. The sound to make them from starts as the videos' own
  language (the one their first sound track has). Whatever Maku made from the sound says so where
  it shows (the title's videos, the player's menu, History), since names and jokes can come out
  wrong.
- Tidy up's copies panel offers the other copy's English when it has some the kept one hasn't
  (`features/tidy/tidy-page.tsx`): with it, the other copy's changes stay out of what's applied
  and the kept copy's path goes in `english`; the queue adds the English, then sets both aside.
- The colour scheme is chosen in Settings › General ("Colours", beside "Light or dark":
  `components/scheme-picker.tsx`); `lib/look.ts` asks the shell for both and keeps
  `data-scheme` on `<html>` in step.

## Where things go

| What | Where |
| --- | --- |
| A screen and its parts | `src/features/<area>/` (`home/`, `library/`, then `tidy/`, `convert/`, …) |
| Shared primitives (buttons, switches, dialogs…) | `src/components/ui/` |
| The window frame (title bar, nav rail, update card, the notes at its foot) | `src/components/shell/` |
| Talking to the engine and the shell | `src/lib/engine.tsx`, `src/lib/updates.ts`, `src/lib/look.ts`, `src/lib/links.ts` |
| Tokens and global styles | `src/styles/` |
| Routes | `src/app.tsx`; nav items, and the one a new page lights (`sectionOf`), in `src/components/shell/sections.ts` |

## Data

- Engine data comes only through `src/lib/engine.tsx`: add a typed hook per endpoint
  (`export const useLibrary = () => useEngineQuery<Library>("/library")`), with its type mirroring
  `engine/openapi.json`. Changes use `useMutation` and invalidate the queries they affect.
- No `fetch` or `invoke` outside `src/lib/`.
- Local state stays in components. Add a global store only when two distant screens truly share
  client-side state.

## Components

- Reuse what exists (`Button`, `EmptyState`, and `EngineProblem` for a screen whose data didn't
  come) before adding anything.
- New primitives start from shadcn/ui (`pnpm dlx shadcn@latest add <name>`) and are restyled to
  Maku's tokens with the mapping in [docs/stack/tailwind.md](../docs/stack/tailwind.md). They live
  in `src/components/ui/` and open with a comment naming shadcn/ui and `LICENSE-shadcn.txt`.
- A new npm package needs a licence on the allowed list in
  `engine/tools/third_party_notices.py`; `pnpm build:installer` stops otherwise.
- Merge classes with `cn()`. New font sizes or radii also go in `fontSizes` and `radii` in
  `src/lib/utils.ts` (a test checks).
- Icons from `lucide-react`; decorative ones get `aria-hidden="true"`.

## Commands

```powershell
pnpm tauri dev      # run Maku (UI with hot reload, shell, engine)
pnpm check          # Biome, TypeScript, Vitest
pnpm fix            # format and apply safe lint fixes
pnpm test:watch     # tests while you work
```

## Done means

`pnpm check` and `pnpm build` are green; the screen matches its board and works in the running app
with its loading, empty and error states, in light and dark and in every scheme; tests cover what
a person sees and does. Guides: [react.md](../docs/stack/react.md),
[tailwind.md](../docs/stack/tailwind.md), [design.md](../docs/design.md),
[testing.md](../docs/stack/testing.md).
