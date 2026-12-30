import { Check, Play, Search } from "lucide-react";
import { RadioGroup } from "radix-ui";
import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { Breadcrumb, LIBRARY } from "@/components/breadcrumb";
import { type Asking, ConfirmDelete, Deleted, useDeleting } from "@/components/delete";
import { EmptyState, ShelfIllustration } from "@/components/empty-state";
import { EngineProblem } from "@/components/engine-problem";
import { FileMenuItems, FileNote, useFileActions } from "@/components/file-actions";
import type { Rematched } from "@/components/rematched";
import { Loading, PanelSkeleton, Skeleton } from "@/components/skeleton";
import { NoTmdbKey } from "@/components/tmdb-key";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { MenuItem, MenuSeparator, RowMenu } from "@/components/ui/menu";
import { Segmented } from "@/components/ui/segmented";
import { type PlayItem, usePlayer } from "@/features/player/player-context";
import {
  type Choice,
  type Chosen,
  type Guess,
  type Matched,
  type TidyResult,
  useChooseMatch,
  useCover,
  useEpisodeList,
  useIgnored,
  useIgnoreFile,
  useKeepMatch,
  useMatchSearch,
  useReview,
  useStill,
  useTitle,
  useTmdb,
  useUnignore,
  type WaitingFile,
} from "@/lib/engine";
import { clockLength, clockTime, codecName, languages, listed, size, split } from "@/lib/format";
import { episodeCount, kindWord } from "@/lib/kinds";
import { useSettled } from "@/lib/settled";
import { cn } from "@/lib/utils";
import {
  code,
  EpisodePicker,
  Holds,
  ListSkeleton,
  pad,
  pickFirst,
  pickSent,
  pickWords,
  usePick,
} from "./episode-list";

type Kind = "episode" | "movie" | "special";

const KINDS = [
  { value: "episode", label: "Episode" },
  { value: "movie", label: "Movie" },
  { value: "special", label: "Special or extra" },
] as const;

const TIDY = { label: "Tidy up", to: "/tidy" };

/** Files Maku couldn't place surely, one at a time: which series or film is this? With
 * `?title=`, a title's files all at once, to change its match; with `?file=`, one video alone,
 * to change only its own (board 3.5), `&from=tidy` when Tidy up asked. A file's episode or
 * special is picked from the guess's own list (`episode-list.tsx`), or given by number where
 * there's no list to be had. Without a TMDB key, a notice under the header says Maku can't look
 * anything up, and the way to the key. */
export function MatchPage() {
  const [params] = useSearchParams();
  const titleId = params.has("title") ? Number(params.get("title")) : null;
  const fileId = params.has("file") ? Number(params.get("file")) : null;
  const review = useReview(titleId, fileId);
  const title = useTitle(titleId ?? 0, titleId !== null);
  const [skipped, setSkipped] = useState<number[]>([]);
  const [settled, setSettled] = useState(0);
  // Deleting asks first, beside the file; right after, the page says so and offers it back. It
  // lives with the page, not with the file: the file on screen goes as soon as it's deleted.
  const [asking, setAsking] = useState<Asking | null>(null);
  const [deleted, setDeleted] = useState<TidyResult | null>(null);
  const deleting = useDeleting((result) => {
    setAsking(null);
    setDeleted(result);
  });
  const forTitle = titleId === null ? null : { id: titleId, name: title.data?.name ?? "…" };
  const deletes: Deletes = {
    ask: (next) => {
      deleting.reset();
      setDeleted(null);
      setAsking(next);
    },
    confirm: (where) =>
      asking?.where === where ? (
        <ConfirmDelete
          asking={asking}
          busy={deleting.busy}
          problem={deleting.problem}
          onConfirm={() => deleting.delete(asking.files)}
          onCancel={() => setAsking(null)}
        />
      ) : null,
  };
  const notice = deleted && <Deleted result={deleted} onPutBack={() => setDeleted(null)} />;
  const setAside = forTitle || fileId !== null ? null : <SetAside deletes={deletes} />;

  if (!review.data) {
    return (
      <>
        <h1 className="page-top type-title animate-fade-up">Which title is this?</h1>
        <EngineProblem queries={[review]} />
        <Loading label="Loading the files to match" queries={[review]}>
          <div className="flex flex-col gap-4 rounded-22 border border-edge bg-glass p-5 shadow-panel">
            <Skeleton className="h-5 w-72 max-w-full" />
            <div className="grid grid-cols-3 gap-2.5">
              <Skeleton className="aspect-video w-full rounded-12" />
              <Skeleton className="aspect-video w-full rounded-12" />
              <Skeleton className="aspect-video w-full rounded-12" />
            </div>
          </div>
          <PanelSkeleton rows={4} />
        </Loading>
      </>
    );
  }
  // Skipped files go to the back of the queue for this visit, the latest skipped last.
  const queue = [...review.data].sort((a, b) => skipped.indexOf(a.id) - skipped.indexOf(b.id));
  const [file, ...next] = queue;
  if (!file) return fileId === null ? <AllMatched notice={notice} setAside={setAside} /> : <Gone />;
  if (fileId !== null) {
    // One video: the way back is where it was asked from, Tidy up or its title's page.
    const now = file.matched;
    const titlePage = now ? { label: now.name, to: `/titles/${now.titleId}` } : null;
    const fromTidy = params.get("from") === "tidy";
    return (
      <>
        <Breadcrumb
          trail={fromTidy ? [TIDY] : titlePage ? [LIBRARY, titlePage] : [LIBRARY]}
          current="Change match"
        />
        <MatchFile
          key={file.id}
          file={file}
          forTitle={null}
          alone={fromTidy ? TIDY.to : (titlePage ?? LIBRARY).to}
          position={1}
          total={1}
          next={[]}
          deletes={null}
          notice={null}
          onSkip={() => {}}
          onSettled={() => {}}
        />
        <EngineProblem queries={[review]} />
      </>
    );
  }

  return (
    <>
      {forTitle ? (
        <Breadcrumb
          trail={[LIBRARY, { label: forTitle.name, to: `/titles/${forTitle.id}` }]}
          current="Change match"
        />
      ) : (
        <Breadcrumb trail={[TIDY]} current="Need a match" />
      )}
      <MatchFile
        key={file.id}
        file={file}
        forTitle={forTitle}
        alone={null}
        position={settled + 1}
        total={settled + queue.length}
        next={next}
        deletes={forTitle ? null : deletes}
        notice={notice}
        onSkip={() => setSkipped((before) => [...before.filter((id) => id !== file.id), file.id])}
        onSettled={(count) => setSettled((before) => before + count)}
      />
      {setAside}
      <EngineProblem queries={[review]} />
    </>
  );
}

/** A file's "More" menu: its folder, its path, and deleting it where the page offers that. How
 * showing or copying went shows on a line of its own under the row. */
function FileMenu(props: {
  label: string;
  file: { id: number; path: string; size: number };
  deletes: Deletes | null;
  where: string;
}) {
  const { file, deletes } = props;
  const actions = useFileActions();
  return (
    <>
      <RowMenu label={props.label}>
        <FileMenuItems path={file.path} actions={actions} />
        {deletes && (
          <>
            <MenuSeparator />
            <MenuItem
              danger
              onSelect={() => deletes.ask({ what: "this file", where: props.where, files: [file] })}
            >
              Delete…
            </MenuItem>
          </>
        )}
      </RowMenu>
      <FileNote actions={actions} className="basis-full pb-2 text-12 text-fg-muted" />
    </>
  );
}

/** Deleting from the page: asking about a file, and the question where it was asked. */
interface Deletes {
  ask: (asking: Asking) => void;
  /** The question, if it was asked about this file ("file-17"). */
  confirm: (where: string) => ReactNode;
}

function MatchFile(props: {
  file: WaitingFile;
  /** The title whose match changes, all its files at once. */
  forTitle: { id: number; name: string } | null;
  /** One video's match changed alone (`file.matched` is where it is now): the page the owner
   * goes back to. */
  alone: string | null;
  position: number;
  total: number;
  next: WaitingFile[];
  /** Null while changing a title's match: its page deletes its files. */
  deletes: Deletes | null;
  /** What the page says above the file: what was just deleted. */
  notice: ReactNode;
  onSkip: () => void;
  onSettled: (count: number) => void;
}) {
  const { file, forTitle, alone } = props;
  const now = alone === null ? null : file.matched;
  const navigate = useNavigate();
  const choose = useChooseMatch();
  const keep = useKeepMatch();
  const ignore = useIgnoreFile();
  const [kind, setKind] = useState<Kind>(asKind(file.kind));
  const [search, setSearch] = useState("");
  const asked = useSettled(search, 350); // TMDB is asked once the owner stops typing
  const found = useMatchSearch(file.id, asked, kind);
  const searching = asked.trim().length >= 2;
  const guesses = searching ? (found.data ?? []) : file.guesses;
  // The guesses' box, which keeps its height and scrolls in its place. What it lists is read
  // from its top: a new search, what it found, or the guesses again.
  const box = useRef<HTMLDivElement>(null);
  const results = found.data;
  // biome-ignore lint/correctness/useExhaustiveDependencies: back to the top as the list changes.
  useEffect(() => {
    if (box.current) box.current.scrollTop = 0;
  }, [asked, results]);
  const [picked, setPicked] = useState<number | null>(file.guesses[0]?.entryId ?? null);
  // An episode's season and number start as its name (or its folder) gives them; a special's
  // number starts blank. Season 0 holds the specials, which the kind says.
  const namedSeason = file.season ? String(file.season) : "";
  const named = file.episode === null ? "" : String(file.episode);
  const [numbers, setNumbers] = useState({ season: namedSeason, episode: named, special: "" });
  const number = kind === "movie" ? "" : numbers[kind];
  const season = kind === "episode" && Number(numbers.season) >= 1 ? Number(numbers.season) : null;
  // Changed by the owner, an episode's numbers say where it goes. Left as its name gives them,
  // Maku reads the name as a scan does: by its season, or through the show.
  const changed = numbers.season !== namedSeason || numbers.episode !== named;
  const byNumber = numbered(kind, season, number);
  const [together, setTogether] = useState(true);
  // A film is one file, with any others that hold the rest of it: episodes beside it aren't it.
  const alike = forTitle || kind !== "movie" || file.kind === "movie" ? file.alike : [];
  const chosen = guesses.find((guess) => guess.entryId === picked) ?? null;
  // The guess's own list to pick the episode or special from, read with the files like it when
  // the choice goes for them; a whole title keeps to the numbers, each file going by its own name.
  const withAlike = together && alike.length > 0;
  const list = useEpisodeList(file.id, forTitle ? null : chosen, kind, withAlike);
  const listKind = kind === "movie" ? null : kind;
  const pick = usePick(`${picked} ${kind}`, kind, list.data, file.kind === "extra");
  // One part of two: its other one is the next file waiting in this one's folder, unless the
  // owner says it isn't.
  const [otherToo, setOtherToo] = useState(true);
  const [, folder] = split(file.path);
  const beside =
    alone === null && !forTitle && (pick?.part === 1 || pick?.part === 2)
      ? props.next.find((each) => split(each.path)[1] === folder)
      : undefined;
  const other = beside && otherToo ? beside : null;
  // The others the choice goes for: not the one that's this file's other part.
  const others = other ? alike.filter((id) => id !== other.id) : alike;
  const sent = pick ? pickSent(pick) : null;
  const where = pick ? pickWords(pick, other !== null) : byNumber;
  const told = sent ? (sent.season ?? null) : changed ? season : null;
  // One video's match picked again with nothing about it changed: it stays where it is, as it
  // is, whatever its name says, and nothing of it is read again.
  const touched =
    kind !== asKind(file.kind) ||
    (pick
      ? !pick.untouched
      : (kind === "episode" && changed) || (kind === "special" && numbers.special !== ""));
  const stays = now !== null && chosen !== null && isNow(chosen, now) && !touched;
  // Picked from a list, the choice waits for an episode, or for ones that follow each other.
  const ready = chosen !== null && (stays || pick === null || where !== null);
  const busy = choose.isPending || keep.isPending || ignore.isPending;

  // 1, 2 or 3 picks a guess, as the board says, unless the owner is typing.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.target instanceof HTMLInputElement || event.ctrlKey || event.altKey) return;
      const index = ["1", "2", "3"].indexOf(event.key);
      const guess = guesses[index];
      if (!guess) return;
      setPicked(guess.entryId);
      if (box.current) box.current.scrollTop = 0; // the first three are at the box's top
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [guesses]);

  /** One video's change is done: back where the owner was, the page told what became of it
   * (board 3.6) when it went elsewhere: its title now, or none once it's set aside. */
  function leave(to?: Rematched["to"]) {
    if (alone === null) return;
    const rematched: Rematched | null = to === undefined ? null : { name: split(file.path)[0], to };
    void navigate(alone, { state: rematched && { rematched } });
  }

  function moved(answer: Chosen) {
    if (answer.titleId === null || answer.titleId === now?.titleId) return leave();
    // Its title's only video, changed from that title's page: there's nothing to go back to.
    if (now?.files === 1 && alone === `/titles/${now.titleId}`)
      return void navigate(`/titles/${answer.titleId}`);
    leave({ id: answer.titleId, name: answer.title ?? "" });
  }

  function confirm() {
    if (!chosen) return;
    if (stays)
      return keep.mutate({ path: `/review/${file.id}/keep` }, { onSuccess: () => leave() });
    // The number goes only when the owner gave one its name doesn't, and the season with any
    // change to an episode's numbers; picked from the list, what the ticks say goes.
    const given = number !== "" && (kind === "special" || number !== named);
    const said = sent
      ? { ...sent, ...(other ? { other: other.id } : {}) }
      : {
          ...(given ? { episode: Number(number) } : {}),
          ...(told !== null ? { season: told } : {}),
        };
    // A whole title goes at once, each file keeping its kind; or the file, with its alike.
    const which = forTitle ? { title: forTitle.id } : { also: together ? others : [] };
    const body: Choice = { entryId: chosen.entryId, kind, ...said, ...which };
    choose.mutate(
      { path: `/review/${file.id}`, body },
      {
        onSuccess: (answer) => {
          if (alone !== null) moved(answer);
          else if (forTitle && answer.titleId !== null)
            void navigate(`/titles/${answer.titleId}`, { state: { waiting: answer.waiting } });
          else props.onSettled(answer.placed);
        },
      },
    );
  }

  return (
    <>
      <header className="page-top flex animate-fade-up flex-wrap items-end justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-2">
          <h1 className="font-extrabold text-32 leading-[1.1] tracking-[-0.02em]">
            Which title is this?
          </h1>
          {forTitle ? (
            <span className="text-14 text-fg-muted">
              All {file.alike.length + 1} files of {forTitle.name}
            </span>
          ) : alone !== null ? (
            <span className="text-14 text-fg-muted">
              {now ? `1 video of ${now.name}` : "1 video, not matched yet"}
            </span>
          ) : (
            <div className="flex items-center gap-3 text-14 text-fg-muted">
              <span>
                File {props.position} of {props.total}
              </span>
              <span className="h-1.5 w-35 overflow-hidden rounded-3 bg-track" aria-hidden="true">
                <span
                  className="block h-full rounded-3 bg-accent transition-[width] duration-320 ease-cinema"
                  style={{ width: `${(props.position / props.total) * 100}%` }}
                />
              </span>
            </div>
          )}
        </div>
        {forTitle ? (
          <Button disabled={busy} onClick={() => void navigate(`/titles/${forTitle.id}`)}>
            Cancel
          </Button>
        ) : (
          <div className="flex flex-wrap gap-2.5">
            {alone !== null ? (
              <Button disabled={busy} onClick={() => leave()}>
                Cancel
              </Button>
            ) : (
              <Button disabled={busy} onClick={props.onSkip}>
                Skip for now
              </Button>
            )}
            <Button
              disabled={busy}
              onClick={() =>
                ignore.mutate(
                  { path: `/review/${file.id}/ignore` },
                  { onSuccess: () => (alone === null ? props.onSettled(1) : leave(null)) },
                )
              }
            >
              Not a series or film: set it aside
            </Button>
          </div>
        )}
      </header>
      <NoTmdbKey />
      {props.notice}

      <div className="flex flex-wrap items-start gap-5">
        <FilePanel file={file} deletes={props.deletes} />

        <section
          aria-labelledby="guess-title"
          className="flex min-w-0 flex-[1.3_1_420px] animate-fade-up flex-col gap-3.5 rounded-24 border border-accent/35 bg-raised p-5.5 shadow-panel [animation-delay:120ms]"
        >
          <div className="flex items-baseline justify-between gap-3">
            <h2 id="guess-title" className="font-extrabold text-17">
              {searching ? "Found" : "Best guesses"}
            </h2>
            {guesses.length > 1 && (
              <span className="text-12 text-fg-muted">
                Press{" "}
                {guesses
                  .slice(0, 3)
                  .map((_, index) => index + 1)
                  .join(", ")
                  .replace(/, (\d)$/, " or $1")}
              </span>
            )}
          </div>
          {/* One box, as the episodes' under it: the search stays put at its top, and the list
              keeps one height (three guesses' worth) and scrolls in its place, so what's found
              never moves the field or the page under it. */}
          <div className="flex shrink-0 flex-col overflow-hidden rounded-24 border border-edge bg-tint/3">
            <label className="flex min-h-11.5 cursor-text items-center gap-2.5 border-edge border-b px-4 text-fg-muted">
              <Search size={15} aria-hidden="true" className="shrink-0" />
              <input
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search for the series or film by name"
                aria-label="Search for the right series or film"
                className="h-11 min-w-0 flex-1 bg-transparent text-13 text-fg outline-none placeholder:text-fg-faint"
              />
            </label>
            <div ref={box} className="h-90 shrink-0 overflow-y-auto p-1.5">
              {guesses.length > 0 ? (
                <RadioGroup.Root
                  aria-label="Pick the series or film"
                  value={picked === null ? "" : String(picked)}
                  onValueChange={(value) => setPicked(Number(value))}
                  className="flex flex-col gap-2.5"
                >
                  {guesses.slice(0, searching ? 6 : 3).map((guess, index) => (
                    <GuessOption
                      key={guess.entryId}
                      guess={guess}
                      index={index}
                      where={guess === chosen ? where : byNumber}
                      now={now !== null && isNow(guess, now)}
                    />
                  ))}
                </RadioGroup.Root>
              ) : found.isError && searching ? (
                <p role="alert" className="rounded-16 bg-tint/4 px-4 py-3.5 text-13 text-broken-fg">
                  {found.error.message}
                </p>
              ) : (
                <p className="rounded-16 bg-tint/4 px-4 py-3.5 text-13 text-fg-muted">
                  {searching
                    ? found.isFetching
                      ? "Searching…"
                      : "Nothing by that name. Try another spelling, or its original title."
                    : "Maku has no guess for this one. Search for it by name."}
                </p>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="font-bold text-13">It is a</span>
            <Segmented label="Kind of file" value={kind} options={KINDS} onChange={setKind} />
          </div>
          {listKind && pick ? (
            <>
              <EpisodePicker key={`${picked} ${kind}`} kind={listKind} pick={pick} />
              {pick.single && <Holds pick={pick} />}
              {beside && (
                <TickOption on={otherToo} onChange={setOtherToo}>
                  <span className="font-extrabold">The next file here is its other part</span>
                  <span className="font-mono text-12 text-fg-muted [overflow-wrap:anywhere]">
                    {split(beside.path)[0]}
                  </span>
                </TickOption>
              )}
            </>
          ) : listKind && list.isLoading ? (
            <ListSkeleton kind={listKind} />
          ) : (
            <>
              {list.isError && (
                <p role="status" className="text-13 text-fg-muted">
                  {list.error.message} Give its number instead.
                </p>
              )}
              {kind === "episode" && (
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span id="match-which" className="font-bold text-13">
                    Which episode
                  </span>
                  <fieldset aria-labelledby="match-which" className="flex items-center gap-2.5">
                    <NumberField
                      label="Season"
                      labelClassName="text-13 text-fg-muted"
                      value={numbers.season}
                      onChange={(digits) => setNumbers((before) => ({ ...before, season: digits }))}
                      className="w-16 px-3"
                    />
                    <NumberField
                      label="Episode"
                      labelClassName="text-13 text-fg-muted"
                      value={numbers.episode}
                      onChange={(digits) =>
                        setNumbers((before) => ({ ...before, episode: digits }))
                      }
                      className="w-20 px-3"
                    />
                  </fieldset>
                </div>
              )}
              {kind === "special" && (
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <NumberField
                    label="Which special"
                    labelClassName="font-bold text-13"
                    value={numbers.special}
                    onChange={(digits) => setNumbers((before) => ({ ...before, special: digits }))}
                    placeholder="If you know it"
                    className="w-36"
                  />
                </div>
              )}
            </>
          )}

          {others.length > 0 && (
            <Together
              file={file}
              kind={kind}
              count={others.length}
              others={props.next.filter((each) => others.includes(each.id))}
              season={told}
              wholeTitle={forTitle !== null}
              on={together}
              onChange={setTogether}
            />
          )}

          {(choose.isError || keep.isError || ignore.isError) && (
            <p role="alert" className="text-13 text-broken-fg">
              {(choose.error ?? keep.error ?? ignore.error)?.message}
            </p>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="text-12 text-fg-faint">
              {now && (stays ? "It stays where it is. " : "Only this video moves. ")}
              Your choice is remembered, so a rescan never undoes it.
            </span>
            {/* A long title shortens to fit, after the episode: the button never widens the
                page. */}
            <Button
              variant="primary"
              disabled={!ready || busy}
              onClick={confirm}
              className="ml-auto min-w-0 max-w-full"
            >
              <span className="min-w-0 truncate">
                {!chosen
                  ? "Pick the series or film first"
                  : pick && listKind && !ready
                    ? pickFirst(pick, listKind)
                    : confirmText(chosen.title, stays && !pick ? null : where) +
                      (other ? ", in 2 parts" : "")}
              </span>
            </Button>
          </div>
        </section>
      </div>

      {props.next.length > 0 && (
        <UpNext
          files={props.next.slice(0, 4)}
          following={together ? others : []}
          part={other && pick?.part ? { file: other.id, number: 3 - pick.part } : null}
          deletes={props.deletes}
        />
      )}
    </>
  );
}

/** The file itself: its name, folder, three stills and what reading it showed, and its menu. */
function FilePanel({ file, deletes }: { file: WaitingFile; deletes: Deletes | null }) {
  const [name, folder] = split(file.path);
  const where = `file-${file.id}`;
  const { play } = usePlayer();
  // A quick look at it, to tell what it is: named by the file, from its folder.
  const item: PlayItem = {
    fileId: file.id,
    label: name,
    name: folder,
    path: file.path,
    fileName: true,
  };
  return (
    <section
      aria-labelledby="file-title"
      className="flex min-w-0 flex-[1_1_380px] animate-fade-up flex-col gap-4 rounded-24 border border-edge bg-glass p-5.5 shadow-panel [animation-delay:60ms]"
    >
      <div className="flex flex-wrap items-start gap-2">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h2 id="file-title" className="font-medium font-mono text-15 [overflow-wrap:anywhere]">
            {name}
          </h2>
          <span className="font-mono text-12 text-fg-muted [overflow-wrap:anywhere]">{folder}</span>
        </div>
        <FileMenu label="More for this file" file={file} deletes={deletes} where={where} />
      </div>
      {deletes?.confirm(where)}
      {file.minutes !== null && (
        <div className="grid grid-cols-3 gap-2">
          {[0.15, 0.5, 0.8].map((point, index) => (
            <Still
              key={point}
              fileId={file.id}
              index={index}
              at={clockTime((file.minutes ?? 0) * 60 * point)}
              onPlay={() => {
                const from = (file.minutes ?? 0) * 60 * point;
                play([{ ...item, name: `From the still at ${clockTime(from)}` }], 0, from);
              }}
            />
          ))}
        </div>
      )}
      <Button size="sm" className="self-start" onClick={() => play([item])}>
        <Play size={13} fill="currentColor" aria-hidden="true" />
        Play it
      </Button>
      <dl className="grid grid-cols-[auto_1fr] gap-x-5 gap-y-2 text-13">
        <Fact label="Length">
          {file.minutes !== null ? clockTime(file.minutes * 60) : "unknown"}
        </Fact>
        <Fact label="Picture">
          {file.height ? `${file.height}p` : "unknown"}
          {file.codec ? ` · ${codecName(file.codec)}` : ""}
        </Fact>
        <Fact label="Audio">{languages(file.audio)}</Fact>
        <Fact label="Subtitles">{languages(file.subtitles)}</Fact>
        <Fact label="Size">{size(file.size)}</Fact>
        {file.group && <Fact label="Group tag">[{file.group}]</Fact>}
      </dl>
    </section>
  );
}

/** A still from the file, and when it's from: it plays from there. */
function Still(props: { fileId: number; index: number; at: string; onPlay: () => void }) {
  const picture = useStill(props.fileId, props.index);
  return (
    <button
      type="button"
      aria-label={`Play from ${props.at}`}
      onClick={props.onPlay}
      className="press flex cursor-pointer flex-col gap-1 text-left"
    >
      <span className="aspect-[4/3] w-full overflow-hidden rounded-10 bg-surface">
        {picture && <img src={picture} alt="" className="size-full object-cover" />}
      </span>
      <span className="font-mono text-11 text-fg-muted">{props.at}</span>
    </button>
  );
}

/** A number the owner types, after its label: digits only, four at most. */
function NumberField(props: {
  label: string;
  labelClassName: string;
  value: string;
  onChange: (digits: string) => void;
  placeholder?: string;
  className: string;
}) {
  const id = useId();
  return (
    <>
      <label htmlFor={id} className={props.labelClassName}>
        {props.label}
      </label>
      <Input
        id={id}
        inputMode="numeric"
        autoComplete="off"
        value={props.value}
        onChange={(event) => props.onChange(event.target.value.replace(/\D/g, "").slice(0, 4))}
        placeholder={props.placeholder ?? "\u2013"}
        className={cn("h-10 text-right font-mono text-13 placeholder:font-sans", props.className)}
      />
    </>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-fg-muted">{label}</dt>
      <dd className="font-mono text-12">{children}</dd>
    </>
  );
}

function GuessOption(props: {
  guess: Guess;
  index: number;
  where: string | null;
  /** It's what the video is matched to now, and says so. */
  now: boolean;
}) {
  const { guess, index, where } = props;
  const cover = useCover(guess.cover);
  const facts = [
    guess.kind ? kindWord(guess.kind) : null,
    guess.kind !== "movie" && guess.episodes ? episodeCount(guess.episodes) : null,
    guess.minutes ? `${guess.minutes} min` : null,
  ].filter(Boolean);
  return (
    <RadioGroup.Item
      value={String(guess.entryId)}
      className="press flex cursor-pointer items-center gap-3.5 rounded-18 border-2 border-edge bg-glass px-3.5 py-3 text-left data-[state=checked]:border-accent data-[state=checked]:bg-accent/10"
    >
      <span className="w-5.5 shrink-0 font-mono text-12 text-fg-muted">
        {index < 3 ? index + 1 : ""}
      </span>
      <span
        aria-hidden="true"
        className="relative h-16.5 w-11 shrink-0 overflow-hidden rounded-8 bg-featured"
      >
        {cover && <img src={cover} alt="" className="absolute inset-0 size-full object-cover" />}
      </span>
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="flex flex-wrap items-center gap-2">
          <span className="font-extrabold [overflow-wrap:anywhere]">
            {guess.title}
            {guess.year ? ` (${guess.year})` : ""}
          </span>
          {props.now && (
            <span className="inline-flex h-5.5 items-center whitespace-nowrap rounded-full border-[1.5px] border-missing px-2.25 font-extrabold text-11 text-fg-soft">
              Matched now
            </span>
          )}
        </span>
        <span className="text-12 text-fg-muted">
          {where && guess.kind !== "movie" ? `${capitalized(where)} · ` : ""}
          {facts.join(" · ")}
        </span>
        <span className="flex items-center gap-2 text-12">
          <span className="h-1.25 w-30 overflow-hidden rounded-3 bg-track" aria-hidden="true">
            <span
              className="block h-full rounded-3 bg-accent"
              style={{ width: `${guess.confidence}%` }}
            />
          </span>
          <span className="font-mono">{guess.confidence}%</span>
        </span>
        {guess.reasons.length > 0 && (
          <span className="text-12 text-fg-muted">{guess.reasons.join("; ")}</span>
        )}
      </span>
    </RadioGroup.Item>
  );
}

function Together(props: {
  file: WaitingFile;
  /** What the owner says the files are. */
  kind: Kind;
  /** How many other files the choice goes for. */
  count: number;
  /** Those of them that wait after this one. */
  others: WaitingFile[];
  /** The season the owner gave: the others whose names say none go there too. */
  season: number | null;
  /** The others are the rest of a title's files, wherever they are. */
  wholeTitle: boolean;
  on: boolean;
  onChange: (on: boolean) => void;
}) {
  const { count } = props;
  const tag = props.file.group ? `[${props.file.group}] ` : "";
  const others = props.others.flatMap((other) =>
    other.episode === null
      ? []
      : [{ season: other.season ?? props.season, episode: other.episode }],
  );
  // "S02E04 and S02E05" when each has its season, else "Episodes 04 and 05".
  const coded = others.every((other) => other.season !== null);
  const numbers = runs(others).map((run) =>
    run
      .map(({ season, episode }) =>
        coded && season !== null ? code(season, episode) : pad(episode),
      )
      .join(" to "),
  );
  return (
    <TickOption on={props.on} onChange={props.onChange}>
      <span className="font-extrabold">
        {props.wholeTitle
          ? `Use this for its other ${count === 1 ? "file" : `${count} files`}`
          : `Use this for the ${count === 1 ? "other" : `${count} other`} ${tag}${count === 1 ? "file" : "files"} here`}
      </span>
      {props.kind === "special" && !props.wholeTitle ? (
        <span className="text-12 text-fg-muted">
          {count === 1 ? "It" : "Each"} goes where its own name says
        </span>
      ) : (
        numbers.length > 0 && (
          <span className="text-12 text-fg-muted">
            {coded ? "" : others.length === 1 ? "Episode " : "Episodes "}
            {listed(numbers)}, numbered from their names
          </span>
        )
      )}
    </TickOption>
  );
}

/** Something more the choice goes for, ticked on or off: what it is, and a line under it. */
function TickOption(props: { on: boolean; onChange: (on: boolean) => void; children: ReactNode }) {
  return (
    <label className="press flex min-h-13 cursor-pointer items-center gap-3 rounded-16 border border-edge bg-glass px-3.5 py-2">
      <input
        type="checkbox"
        checked={props.on}
        onChange={(event) => props.onChange(event.target.checked)}
        className="peer sr-only"
      />
      <span
        aria-hidden="true"
        className={cn(
          "inline-flex size-5.5 shrink-0 items-center justify-center rounded-6 peer-focus-visible:outline-2 peer-focus-visible:outline-accent-fg peer-focus-visible:outline-offset-3",
          props.on ? "bg-accent text-on-accent" : "border-2 border-control",
        )}
      >
        {props.on && <Check size={12} strokeWidth={3.4} />}
      </span>
      <span className="flex min-w-0 flex-col">{props.children}</span>
    </label>
  );
}

function UpNext(props: {
  files: WaitingFile[];
  following: number[];
  /** The file that goes with this choice as its other part, and which part it is. */
  part: { file: number; number: number } | null;
  deletes: Deletes | null;
}) {
  const { files, following, part, deletes } = props;
  return (
    <section
      aria-labelledby="next-title"
      className="flex animate-fade-up flex-col gap-2.5 rounded-22 border border-rule bg-tint/3 px-5.5 py-5 [animation-delay:180ms]"
    >
      <h2 id="next-title" className="font-extrabold text-15">
        Up next
      </h2>
      <ul className="flex flex-col">
        {files.map((file) => {
          const [name, folder] = split(file.path);
          const where = `file-${file.id}`;
          const asked = deletes?.confirm(where);
          return (
            <li
              key={file.id}
              className="flex min-h-11 flex-wrap items-center gap-3 border-rule border-b last:border-b-0"
            >
              <span className="flex-[1_1_260px] font-mono text-12 [overflow-wrap:anywhere]">
                {name}
              </span>
              <span className="text-12 text-fg-muted">
                {part?.file === file.id
                  ? `part ${part.number} of this choice`
                  : following.includes(file.id)
                    ? "follows this choice"
                    : `${folder} · ${describe(file)}`}
              </span>
              <FileMenu label={`More for ${name}`} file={file} deletes={deletes} where={where} />
              {asked && <div className="basis-full pb-3">{asked}</div>}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/**
 * The files the owner said aren't a series or film, which Maku leaves where they are: each can
 * wait for a match after all, or be deleted.
 */
function SetAside({ deletes }: { deletes: Deletes }) {
  const ignored = useIgnored();
  const unignore = useUnignore();
  const files = ignored.data ?? [];
  if (files.length === 0) return null;
  return (
    <section
      aria-labelledby="set-aside-title"
      className="flex animate-fade-up flex-col gap-2.5 rounded-22 border border-rule bg-tint/3 px-5.5 py-5 [animation-delay:240ms]"
    >
      <div className="flex flex-col gap-1">
        <h2 id="set-aside-title" className="font-extrabold text-15">
          Set aside: not a series or film
        </h2>
        <span className="text-13 text-fg-muted">
          Maku leaves these where they are, out of your library. Match one after all, or delete it.
        </span>
      </div>
      <ul className="flex flex-col">
        {files.map((file) => {
          const [name, folder] = split(file.path);
          const where = `file-${file.id}`;
          const asked = deletes.confirm(where);
          return (
            <li
              key={file.id}
              className="flex min-h-11 flex-wrap items-center gap-3 border-rule border-b py-1.5 last:border-b-0"
            >
              <span className="flex min-w-0 flex-[1_1_260px] flex-col">
                <span className="font-mono text-12 [overflow-wrap:anywhere]">{name}</span>
                <span className="text-12 text-fg-muted [overflow-wrap:anywhere]">
                  {folder} · {size(file.size)}
                </span>
              </span>
              <Button
                size="sm"
                aria-label={`Match it: ${name}`}
                disabled={unignore.isPending}
                onClick={() => unignore.mutate({ path: `/review/${file.id}/ignore` })}
              >
                Match it
              </Button>
              <FileMenu label={`More for ${name}`} file={file} deletes={deletes} where={where} />
              {asked && <div className="basis-full pb-3">{asked}</div>}
            </li>
          );
        })}
      </ul>
      {unignore.isError && (
        <p role="alert" className="text-13 text-broken-fg">
          {unignore.error.message}
        </p>
      )}
    </section>
  );
}

/** Nothing waits for a match. Without a TMDB key nothing could be looked up yet, so the page
 * doesn't say every file is matched: the notice under the header holds the way to the key. */
function AllMatched({ notice, setAside }: { notice: ReactNode; setAside: ReactNode }) {
  const navigate = useNavigate();
  const noKey = useTmdb().data?.connected === false;
  return (
    <>
      <h1 className="page-top type-title animate-fade-up">Which title is this?</h1>
      <NoTmdbKey />
      {notice}
      {noKey ? (
        <EmptyState title="Nothing to match yet" illustration={<ShelfIllustration />}>
          Maku asks here about any video it can't place surely, once it can look them up on TMDB.
        </EmptyState>
      ) : (
        <EmptyState
          title="Every file is matched"
          illustration={<ShelfIllustration />}
          action={
            <Button variant="primary" onClick={() => void navigate("/")}>
              Go to Home
            </Button>
          }
        >
          Maku knows which series or film each video is. New files are identified as they arrive.
        </EmptyState>
      )}
      {setAside}
    </>
  );
}

/** One video's page when the library doesn't hold the video any more. */
function Gone() {
  const navigate = useNavigate();
  return (
    <>
      <h1 className="page-top type-title animate-fade-up">Which title is this?</h1>
      <EmptyState
        title="That video isn't in your library any more"
        illustration={<ShelfIllustration />}
        action={
          <Button variant="primary" onClick={() => void navigate(LIBRARY.to)}>
            Go to the Library
          </Button>
        }
      >
        It was moved or deleted since you asked, so there's no match to change. Nothing was changed.
      </EmptyState>
    </>
  );
}

function asKind(kind: WaitingFile["kind"]): Kind {
  if (kind === "movie") return "movie";
  if (kind === "special" || kind === "extra") return "special";
  return "episode";
}

/** Whether a guess is what a video is matched to now: the same show or film on TMDB. */
function isNow(guess: Guess, now: Matched): boolean {
  return now.entryId !== null && guess.entryId === now.entryId;
}

/** "Confirm S03E08 of Quiet Hours": the episode first, so a long title can shorten after it. */
function confirmText(title: string, where: string | null): string {
  return where ? `Confirm ${where} of ${title}` : `Confirm ${title}`;
}

/** What the numbers on the page make the file: "S03E08", "episode 8", "special 2", or none. */
function numbered(kind: Kind, season: number | null, number: string): string | null {
  if (kind === "movie" || number === "") return null;
  if (kind === "special") return `special ${Number(number)}`;
  return season !== null ? code(season, Number(number)) : `episode ${Number(number)}`;
}

/** An episode by its numbers; its season when one is known. */
interface Numbered {
  season: number | null;
  episode: number;
}

/** Episodes in order, three or more that run on from each other as the first and the last. */
function runs(episodes: Numbered[]): Numbered[][] {
  const inOrder = episodes.toSorted(
    (a, b) => (a.season ?? 0) - (b.season ?? 0) || a.episode - b.episode,
  );
  const found: Numbered[][] = [];
  for (const each of inOrder) {
    const run = found.at(-1);
    const last = run?.at(-1);
    if (run && last?.season === each.season && last.episode + 1 === each.episode) run.push(each);
    else found.push([each]);
  }
  return found.flatMap((run) =>
    run.length > 2 ? [[...run.slice(0, 1), ...run.slice(-1)]] : run.map((each) => [each]),
  );
}

function capitalized(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function describe(file: WaitingFile): string {
  const length = file.minutes !== null ? clockLength(file.minutes) : "length unknown";
  if (file.kind === "dvd") return `DVD file, ${length}`;
  if (file.kind === "extra") return `extra, ${length}`;
  if (file.kind === "movie" || (file.minutes ?? 0) >= 60) return `${length}, probably a film`;
  return length;
}
