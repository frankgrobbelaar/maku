import { Search } from "lucide-react";
import { type KeyboardEvent, type ReactNode, useEffect, useId, useRef, useState } from "react";
import { CheckBox } from "@/components/check-box";
import { Skeleton } from "@/components/skeleton";
import { StatusShape } from "@/components/status";
import { Input } from "@/components/ui/input";
import { Segmented } from "@/components/ui/segmented";
import type { Choice, EpisodeList, EpisodeStateName, ListedEpisode } from "@/lib/engine";
import { matches } from "@/lib/search";
import { cn } from "@/lib/utils";

/** What a show's list is picked from as: its episodes, or its specials (season 0). */
export type ListKind = "episode" | "special";

/** What's ticked on a show's list: episodes of it (by `keyOf`), or that the file is none of
 * them, an extra. */
export interface Ticks {
  episodes: string[];
  extra: boolean;
}

/** Episodes that follow each other in one season: what one video can be filed as. */
interface Run {
  season: number;
  first: number;
  last: number;
}

/** What the owner picked for a file on a guess's own list (board 3.3). */
export interface Picked {
  /** The list's rows for the kind, in the order shown. */
  rows: ListedEpisode[];
  ticks: Ticks;
  /** Changes the ticks from what they are, each change after the one before it. */
  setTicks: (change: (before: Ticks) => Ticks) => void;
  /** The ones ticked, when they're one run; none while nothing is, or they don't follow on. */
  run: Run | null;
  /** One episode is ticked: the file can be all of it, or one part. */
  single: boolean;
  /** Which piece of that one episode the file is; null when it's all of it. */
  part: number | null;
  setPart: (part: number | null) => void;
  /** The ticks are as the list came: where the file sits, or where its name puts it. */
  asCame: boolean;
  /** Nothing is changed from how the list came, the part neither. */
  untouched: boolean;
  /** The file is matched to this guess already, and the list came ticked where it sits. */
  sits: boolean;
}

const WHICH: Record<ListKind, string> = { episode: "Which episode", special: "Which special" };

/**
 * A guess's own list as the owner picks from it. The ticks start where the file sits, or where
 * its name puts it (a file its name calls an extra, `named`, as none of the specials), and are
 * the owner's from their first change, kept for this guess and kind (`of`) alone. None while
 * there's no list for the kind: the page asks for the number instead.
 */
export function usePick(
  of: string,
  kind: Choice["kind"],
  list: EpisodeList | undefined,
  named: boolean,
): Picked | null {
  const [own, setOwn] = useState<Own>();
  if (!list || kind === "movie") return null;
  const rows = rowsFor(kind, list.episodes);
  if (rows.length === 0) return null;
  const mine = own?.of === of ? own : null;
  const start: Ticks = {
    episodes: tickedAt(rows, list),
    extra: kind === "special" && list.at === null && (list.sits || named),
  };
  const ticks = mine?.ticks ?? start;
  const asCame = sameTicks(ticks, start);
  const run = ticks.extra ? null : runOf(rows, ticks.episodes);
  const single = run !== null && run.first === run.last;
  // The piece it was said to be goes with the episode it sits at: moved, it's all of its
  // episode again.
  const startPart = single && asCame && list.sits ? (list.at?.part ?? null) : null;
  const part = !single ? null : mine?.part !== undefined ? mine.part : startPart;
  /** The owner's change, to what they said of this list before, if anything. */
  const say = (change: (mine: Own | null) => Pick<Own, "ticks" | "part">) =>
    setOwn((before) => ({ of, ...change(before?.of === of ? before : null) }));
  return {
    rows,
    ticks,
    setTicks: (change) =>
      say((mine) => ({ ticks: change(mine?.ticks ?? start), part: mine?.part })),
    run,
    single,
    part,
    setPart: (next) => say((mine) => ({ ticks: mine?.ticks ?? null, part: next })),
    asCame,
    untouched: asCame && part === startPart,
    sits: list.sits,
  };
}

/** What the owner said of one list (`of`: a guess and a kind): their ticks, and the part,
 * each as the list came (null, or not said) till they change it. */
interface Own {
  of: string;
  ticks: Ticks | null;
  part: number | null | undefined;
}

/** What a pick makes the file, in words: "S00E02 and S00E03", "part 1 of S00E02" (or just its
 * episode, `whole`, when its other part comes with it), "an extra"; none while it isn't one yet. */
export function pickWords(pick: Picked, whole = false): string | null {
  if (pick.ticks.extra) return "an extra";
  if (pick.run === null) return null;
  const episodes = runWords(pick.run);
  return pick.part === null || whole ? episodes : `part ${pick.part} of ${episodes}`;
}

/** What the button says while a pick can't be confirmed yet. */
export function pickFirst(pick: Picked, kind: ListKind): string {
  if (pick.ticks.episodes.length > 0) return "Pick ones in a row first";
  return kind === "special" ? "Pick the special first" : "Pick the episode first";
}

/**
 * What a pick sends with the choice. Where the owner put the ticks is said in full, and so is
 * where a video sits, whatever its name says. Ticks left where the file's name put them aren't:
 * Maku reads the name as a scan does, and the files like it by their own.
 */
export function pickSent(
  pick: Picked,
): Pick<Choice, "season" | "episode" | "last" | "part" | "extra"> {
  if (pick.ticks.extra) return { extra: true };
  const { run } = pick;
  if (run === null) return {};
  const said = pick.sits || !pick.asCame;
  return {
    ...(said && run.season > 0 ? { season: run.season } : {}),
    ...(said ? { episode: run.first } : {}),
    ...(said && run.last > run.first ? { last: run.last } : {}),
    ...(pick.part !== null ? { part: pick.part } : {}),
  };
}

/** Why a pick can't be confirmed, when the ones ticked don't make one run. */
function problemOf(pick: Picked): string | null {
  if (pick.ticks.extra || pick.run !== null || pick.ticks.episodes.length === 0) return null;
  return "Those aren't in a row. Maku can file a video as several only when they follow each other.";
}

/**
 * The show's episodes or specials to pick the file's from (board 3.3): the missing ones first,
 * each a tick, several for a file that holds more than one. The list keeps to a height and
 * scrolls in its place, opening at what's ticked; its search narrows it by name or number, and
 * what's ticked stays ticked. For a special, "None of these" files it as an extra. However long
 * the list, the Tab key stops at it once: the arrow keys, Home and End go along its rows.
 */
export function EpisodePicker({ kind, pick }: { kind: ListKind; pick: Picked }) {
  const [query, setQuery] = useState("");
  const [focused, setFocused] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const { ticks } = pick;
  const problem = problemOf(pick);
  const shown = pick.rows.filter((row) =>
    matches(query, code(row.season, row.number), String(row.number), row.name),
  );
  const keys = shown.map(keyOf);
  // Where the Tab key stops: the row the keys were at last, else the first one ticked, else the
  // first.
  const stop =
    focused !== null && keys.includes(focused)
      ? focused
      : (keys.find((key) => ticks.episodes.includes(key)) ?? keys[0]);

  function move(event: KeyboardEvent<HTMLButtonElement>, from: number) {
    const to =
      event.key === "Home"
        ? 0
        : event.key === "End"
          ? keys.length - 1
          : event.key === "ArrowDown"
            ? from + 1
            : event.key === "ArrowUp"
              ? from - 1
              : null;
    if (to === null) return;
    event.preventDefault();
    const rows = box.current?.querySelectorAll<HTMLButtonElement>('[role="checkbox"]');
    rows?.[Math.min(Math.max(to, 0), keys.length - 1)]?.focus();
  }

  // A long show's list opens at what's ticked, scrolled in its own box: never the page.
  useEffect(() => {
    const list = box.current;
    const ticked = list?.querySelector<HTMLElement>('[aria-checked="true"]');
    if (!list || !ticked) return;
    list.scrollTop = ticked.offsetTop - (list.clientHeight - ticked.offsetHeight) / 2;
  }, []);

  function toggle(row: ListedEpisode) {
    const key = keyOf(row);
    pick.setTicks(({ episodes }) => ({
      episodes: episodes.includes(key)
        ? episodes.filter((each) => each !== key)
        : [...episodes, key],
      extra: false,
    }));
  }

  return (
    <div className="flex flex-col gap-2.5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <span id="match-which" className="font-bold text-13">
          {WHICH[kind]}
        </span>
        <span className="text-12 text-fg-muted">Tick more than one if the file holds several</span>
      </div>
      <div className="flex flex-col overflow-hidden rounded-18 border border-edge bg-tint/3">
        <label className="flex min-h-11.5 cursor-text items-center gap-2.5 border-edge border-b px-3.5 text-fg-muted">
          <Search size={15} aria-hidden="true" className="shrink-0" />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key !== "Escape" || !query) return;
              event.preventDefault();
              event.stopPropagation(); // clears the search, and closes nothing else
              setQuery("");
            }}
            placeholder="Find it by name or number"
            aria-label="Find it by name or number"
            autoComplete="off"
            spellCheck={false}
            className="h-11 min-w-0 flex-1 bg-transparent text-13 text-fg outline-none placeholder:text-fg-faint"
          />
        </label>
        {/* biome-ignore lint/a11y/useSemanticElements: the box is drawn around its search too */}
        <div role="group" aria-labelledby="match-which" className="flex flex-col">
          <div ref={box} className="relative flex max-h-66 flex-col overflow-y-auto">
            {shown.map((row, index) => (
              <Row
                key={keyOf(row)}
                ticked={ticks.episodes.includes(keyOf(row))}
                onToggle={() => toggle(row)}
                tabIndex={keyOf(row) === stop ? 0 : -1}
                onFocus={() => setFocused(keyOf(row))}
                onKeyDown={(event) => move(event, index)}
              >
                <span className="w-14 shrink-0 font-mono text-12 text-fg-muted">
                  {code(row.season, row.number)}
                </span>
                <span className="min-w-0 flex-1 font-bold [overflow-wrap:anywhere]">
                  {row.name ?? `${kind === "special" ? "Special" : "Episode"} ${row.number}`}
                </span>
                {row.minutes !== null && (
                  <span className="whitespace-nowrap font-mono text-12 text-fg-muted">
                    {row.minutes} min
                  </span>
                )}
                <State state={row.state} />
              </Row>
            ))}
            {shown.length === 0 && (
              <p className="px-3.5 py-4 text-13 text-fg-muted">Nothing in its list by that name.</p>
            )}
          </div>
          {/* Under the list, where it's in sight however long the list is. */}
          {kind === "special" && (
            <div className="flex flex-col border-edge border-t">
              <Row
                ticked={ticks.extra}
                onToggle={() => pick.setTicks(({ extra }) => ({ episodes: [], extra: !extra }))}
              >
                <span className="flex min-w-0 flex-1 flex-col py-2">
                  <span className="font-bold">None of these</span>
                  <span className="text-12 text-fg-muted">It's an extra the list doesn't name</span>
                </span>
              </Row>
            </div>
          )}
        </div>
      </div>
      {problem && (
        <p role="status" className="text-13 text-accent-fg">
          {problem}
        </p>
      )}
    </div>
  );
}

/** A row of the list: a tick the whole row turns on and off. */
function Row(props: {
  ticked: boolean;
  onToggle: () => void;
  tabIndex?: number;
  onFocus?: () => void;
  onKeyDown?: (event: KeyboardEvent<HTMLButtonElement>) => void;
  children: ReactNode;
}) {
  return (
    // biome-ignore lint/a11y/useSemanticElements: the whole row is the tick, its words its name
    <button
      type="button"
      role="checkbox"
      aria-checked={props.ticked}
      tabIndex={props.tabIndex}
      onClick={props.onToggle}
      onFocus={props.onFocus}
      onKeyDown={props.onKeyDown}
      className={cn(
        "flex min-h-13 shrink-0 cursor-pointer items-center gap-3 border-rule border-b px-3.5 text-left transition-colors duration-120 ease-cinema last:border-b-0 focus-visible:-outline-offset-2",
        props.ticked ? "bg-accent/10" : "hover:bg-tint/4",
      )}
    >
      <CheckBox state={props.ticked} />
      {props.children}
    </button>
  );
}

const STATES: Record<
  ListedEpisode["state"],
  { shape: EpisodeStateName; words: string; tone: string }
> = {
  missing: { shape: "missing", words: "Missing", tone: "text-fg" },
  held: { shape: "ready", words: "In your library", tone: "text-fg-muted" },
  upcoming: { shape: "upcoming", words: "Still to air", tone: "text-fg-faint" },
};

/** Whether the library holds an episode, by shape first, as everywhere. */
function State({ state }: { state: ListedEpisode["state"] }) {
  const { shape, words, tone } = STATES[state];
  return (
    <span className={cn("inline-flex w-29 shrink-0 items-center gap-2 text-12", tone)}>
      <StatusShape state={shape} className="size-2.5" />
      {words}
    </span>
  );
}

/** The list's place while it comes: its heading and the shape of a few rows. */
export function ListSkeleton({ kind }: { kind: ListKind }) {
  return (
    <div role="status" aria-label="Loading its list" className="flex flex-col gap-2.5">
      <span className="font-bold text-13">{WHICH[kind]}</span>
      <div className="flex flex-col overflow-hidden rounded-18 border border-edge bg-tint/3">
        {["first", "second", "third"].map((place) => (
          <div
            key={place}
            className="flex min-h-13 items-center gap-3 border-rule border-b px-3.5 last:border-b-0"
          >
            <Skeleton className="size-5 shrink-0" />
            <Skeleton className="h-3 w-12 shrink-0" />
            <Skeleton className="h-3 flex-1" />
            <Skeleton className="h-3 w-20 shrink-0" />
          </div>
        ))}
      </div>
    </div>
  );
}

const HOLDS = [
  { value: "all", label: "All of it" },
  { value: "part", label: "One part of it" },
] as const;

/** Whether the file is all of the one episode ticked, or one part of it, and which. */
export function Holds({ pick }: { pick: Picked }) {
  const id = useId();
  const { part } = pick;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <span className="font-bold text-13">This file holds</span>
      <div className="flex flex-wrap items-center gap-3">
        {part !== null && (
          <span className="inline-flex items-center gap-2">
            <label htmlFor={id} className="text-13 text-fg-muted">
              Part
            </label>
            <Input
              id={id}
              inputMode="numeric"
              autoComplete="off"
              value={String(part)}
              onChange={(event) => {
                // One digit, the latest typed: 1 to 9.
                const digit = event.target.value.replace(/[^1-9]/g, "").slice(-1);
                if (digit) pick.setPart(Number(digit));
              }}
              className="h-10 w-12 px-3 text-right font-mono text-13"
            />
          </span>
        )}
        <Segmented
          label="How much of it this file holds"
          value={part === null ? "all" : "part"}
          options={HOLDS}
          onChange={(next) => pick.setPart(next === "all" ? null : 1)}
        />
      </div>
    </div>
  );
}

function keyOf(row: { season: number; number: number }): string {
  return `${row.season}:${row.number}`;
}

const ORDER: Record<ListedEpisode["state"], number> = { missing: 0, held: 1, upcoming: 2 };

/** A kind's rows of a show's list as the picker shows them: the missing first, then what the
 * library holds, then what hasn't aired, each in the show's order. */
function rowsFor(kind: ListKind, episodes: ListedEpisode[]): ListedEpisode[] {
  return episodes
    .filter((each) => (kind === "special" ? each.season === 0 : each.season > 0))
    .toSorted(
      (a, b) => ORDER[a.state] - ORDER[b.state] || a.season - b.season || a.number - b.number,
    );
}

/** The rows a list comes ticked at: the file's place in it, to the last of several. */
function tickedAt(rows: ListedEpisode[], list: EpisodeList): string[] {
  const { at } = list;
  if (at === null) return [];
  const last = at.last ?? at.episode;
  return rows
    .filter((row) => row.season === at.season && row.number >= at.episode && row.number <= last)
    .map(keyOf);
}

function sameTicks(a: Ticks, b: Ticks): boolean {
  return (
    a.extra === b.extra &&
    a.episodes.length === b.episodes.length &&
    a.episodes.every((key) => b.episodes.includes(key))
  );
}

/** The rows ticked as one run, when they follow each other in one season. */
function runOf(rows: ListedEpisode[], ticked: string[]): Run | null {
  const picked = rows
    .filter((row) => ticked.includes(keyOf(row)))
    .toSorted((a, b) => a.season - b.season || a.number - b.number);
  const first = picked[0];
  const last = picked.at(-1);
  if (!first || !last) return null;
  const inARow = picked.every(
    (row, index) => row.season === first.season && row.number === first.number + index,
  );
  return inARow ? { season: first.season, first: first.number, last: last.number } : null;
}

/** "S00E02", "S00E02 and S00E03", or from three on, "S00E02 to S00E04". */
function runWords(run: Run): string {
  const first = code(run.season, run.first);
  if (run.last === run.first) return first;
  return `${first} ${run.last === run.first + 1 ? "and" : "to"} ${code(run.season, run.last)}`;
}

/** "S03E08". */
export function code(season: number, episode: number): string {
  return `S${pad(season)}E${pad(episode)}`;
}

export function pad(value: number): string {
  return String(value).padStart(2, "0");
}
