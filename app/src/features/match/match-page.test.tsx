import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation, useParams } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PlayerLayer } from "@/features/player/player";
import { PlayerProvider } from "@/features/player/player-context";
import {
  EngineProvider,
  type EpisodeList,
  type Guess,
  type ListedEpisode,
  type Spot,
  type WaitingFile,
} from "@/lib/engine";
import { fakeEngine as fakeApi, NO_TMDB_KEY, READY, TMDB_KEY } from "@/test/engine";
import { MatchPage } from "./match-page";

const shell = vi.hoisted(() => ({ invoke: vi.fn() }));

vi.mock("@tauri-apps/api/core", () => ({ invoke: shell.invoke }));
vi.mock("@tauri-apps/api/event", () => ({ listen: async () => () => {} }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ setFullscreen: async () => {} }),
}));

const ORCHARD: Guess = {
  entryId: 6,
  title: "Glass Orchard",
  kind: "series",
  year: 1998,
  episodes: 26,
  minutes: 24,
  cover: null,
  confidence: 41,
  reasons: ["The 6 Glass Orchard files in this folder share the [subs] tag"],
};
const HARBOUR: Guess = {
  ...ORCHARD,
  entryId: 1,
  title: "The Harbour Line",
  confidence: 38,
  reasons: [],
};
/** What the engine says to a search without a TMDB key. */
const NO_KEY = "Maku needs your TMDB key to find series and films: add it in Settings.";

function waiting(id: number, episode: number, alike: number[] = []): WaitingFile {
  return {
    id,
    path: `D:\\Videos\\Downloads\\[subs] ep0${episode} final.mkv`,
    size: 233_000_000,
    minutes: 24.17,
    height: 480,
    codec: "h264",
    audio: ["jpn", "eng"],
    subtitles: ["eng"],
    group: "subs",
    title: null,
    season: null,
    episode,
    kind: "episode",
    guesses: [ORCHARD, HARBOUR],
    alike,
    matched: null,
  };
}

/** No list to pick from: what a film gets. */
const NO_LIST: EpisodeList = { episodes: [], at: null, sits: false };

/** The engine as these tests fake it: a guess has no list of its own unless a test gives one. */
function fakeEngine(answers: Parameters<typeof fakeApi>[0]) {
  return fakeApi({ "/review/*/episodes": NO_LIST, ...answers });
}

const QUEUE = [waiting(3, 3, [4, 5]), waiting(4, 4, [3, 5]), waiting(5, 5, [3, 4])];
/** One of The Harbour Line's three videos, asked about alone to change its match. */
const ONE: WaitingFile = {
  ...waiting(3, 2),
  guesses: [HARBOUR, ORCHARD],
  matched: { titleId: 1, name: "The Harbour Line", files: 3, entryId: HARBOUR.entryId },
};
const DELETED = { planId: 12, moved: 0, quarantined: 1, problems: [] };

function sent(fetch: ReturnType<typeof fakeEngine>, method: string, path: string) {
  return fetch.mock.calls.filter(
    ([input, init]) => (init?.method ?? "GET") === method && String(input).includes(path),
  );
}

/** The notice a line of it is in: it tells as a status, as Maku's notices do. */
function keyNotice(line: HTMLElement): HTMLElement {
  const notice = line.closest<HTMLElement>("[role=status]");
  if (!notice) throw new Error("The TMDB key's line isn't in a status notice.");
  return notice;
}

/** Opens a row's "More" menu as a keyboard does, and picks one of its items. */
async function fromMenu(menu: string, item: string) {
  fireEvent.keyDown(await screen.findByRole("button", { name: menu }), { key: "Enter" });
  (await screen.findByRole("menuitem", { name: item })).click();
}

function renderMatch(at = "/match") {
  shell.invoke.mockImplementation(async (command: string) =>
    command === "engine_status" ? READY : undefined,
  );
  const queries = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queries}>
      <EngineProvider>
        <PlayerProvider>
          <MemoryRouter initialEntries={[at]}>
            <Routes>
              <Route path="/match" element={<MatchPage />} />
              <Route path="/titles/:id" element={<ShownTitle />} />
              <Route path="/tidy" element={<ShownTidy />} />
              <Route path="/settings/:section" element={<ShownSettings />} />
              <Route path="*" element={<p>Home</p>} />
            </Routes>
          </MemoryRouter>
          <PlayerLayer />
        </PlayerProvider>
      </EngineProvider>
    </QueryClientProvider>,
  );
}

/** What a page is told as the owner comes to it: files that wait, or where one video went. */
interface Came {
  waiting?: number;
  rematched?: { name: string; to: { id: number; name: string } | null };
}

function told(came: Came | null): string {
  if (!came?.rematched) return "";
  const { name, to } = came.rematched;
  return to ? `, ${name} is now ${to.name} (${to.id})` : `, ${name} is set aside`;
}

function ShownTitle() {
  const came = useLocation().state as Came | null;
  return (
    <p>
      Title {useParams().id}
      {came?.waiting !== undefined && `, ${came.waiting} waiting`}
      {told(came)}
    </p>
  );
}

function ShownTidy() {
  return <p>Tidy up{told(useLocation().state as Came | null)}</p>;
}

function ShownSettings() {
  return <p>Settings › {useParams().section}</p>;
}

describe("MatchPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    shell.invoke.mockReset();
  });

  it("says what each guess is, one episode as one", async () => {
    const oneOff: Guess = { ...HARBOUR, entryId: 2, title: "The Lantern Keeper", episodes: 1 };
    fakeEngine({ "/review": [{ ...waiting(3, 3), guesses: [ORCHARD, oneOff] }] });
    renderMatch();

    const orchard = await screen.findByRole("radio", { name: /Glass Orchard \(1998\)/ });

    expect(orchard).toHaveTextContent("TV series · 26 episodes · 24 min");
    expect(screen.getByRole("radio", { name: /The Lantern Keeper/ })).toHaveTextContent(
      "TV series · 1 episode · 24 min",
    );
  });

  it("shows the file, what reading it showed, and Maku's best guesses", async () => {
    fakeEngine({ "/review": QUEUE });
    renderMatch();

    expect(
      await screen.findByRole("heading", { name: "[subs] ep03 final.mkv" }),
    ).toBeInTheDocument();
    expect(screen.getByText("File 1 of 3")).toBeInTheDocument();
    expect(screen.getByText("24:10")).toBeInTheDocument();
    expect(screen.getByText("480p · H.264")).toBeInTheDocument();
    expect(screen.getByText("Japanese, English")).toBeInTheDocument();
    expect(screen.getByText("[subs]")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /Glass Orchard \(1998\)/ })).toBeChecked();
    expect(screen.getByText("41%")).toBeInTheDocument();
    expect(screen.getByText("Use this for the 2 other [subs] files here")).toBeInTheDocument();
    expect(screen.getByText("Episodes 04 and 05, numbered from their names")).toBeInTheDocument();
    // Maku couldn't tell whether there's a TMDB key (it wasn't answered): no notice about it.
    expect(screen.queryByText(/needs your TMDB key/)).not.toBeInTheDocument();
  });

  it("plays the file to tell what it is, from the start or from a still", async () => {
    const opened = {
      ticket: "T1",
      missing: null,
      drive: "D:",
      duration: 1450,
      sound: [],
      subtitles: [],
      chapters: [],
      chosenSound: null,
      chosenSubtitles: null,
      ready: [],
    };
    const fetch = fakeEngine({ "/review": QUEUE, "POST /player": opened });
    renderMatch();

    (await screen.findByRole("button", { name: "Play from 12:05" })).click();

    const player = await screen.findByRole("region", { name: "Player" });
    expect(player).toHaveTextContent("[subs] ep03 final.mkv");
    expect(player).toHaveTextContent("From the still at 12:05");
    await waitFor(() => {
      const src = player.querySelector("video")?.getAttribute("src") ?? "";
      expect(src).toContain("/stream/T1?at=725.100");
    });
    screen.getByRole("button", { name: "Play it" }).click();
    await waitFor(() =>
      expect(screen.getByRole("region", { name: "Player" })).toHaveTextContent(
        "D:\\Videos\\Downloads",
      ),
    );
    expect(sent(fetch, "POST", "/player").length).toBeGreaterThanOrEqual(2);
  });

  it("confirms the choice for the file and the ones like it", async () => {
    const fetch = fakeEngine({ "/review": QUEUE, "POST /review/3": { placed: 3 } });
    renderMatch();

    (await screen.findByRole("button", { name: "Confirm episode 3 of Glass Orchard" })).click();

    await waitFor(() => expect(sent(fetch, "POST", "/review/3")).toHaveLength(1));
    const [[, init]] = sent(fetch, "POST", "/review/3") as [[unknown, RequestInit]];
    expect(JSON.parse(String(init.body))).toEqual({ entryId: 6, kind: "episode", also: [4, 5] });
  });

  it("picks another guess with its number key, and the kind with the switch", async () => {
    const fetch = fakeEngine({ "/review": QUEUE, "POST /review/3": { placed: 1 } });
    renderMatch();
    await screen.findByRole("radio", { name: /Glass Orchard/ });

    fireEvent.keyDown(window, { key: "2" });
    await waitFor(() =>
      expect(screen.getByRole("radio", { name: /The Harbour Line/ })).toBeChecked(),
    );
    screen.getByRole("radio", { name: "Special or extra" }).click();
    screen.getByRole("checkbox").click();
    (await screen.findByRole("button", { name: "Confirm The Harbour Line" })).click();

    await waitFor(() => expect(sent(fetch, "POST", "/review/3")).toHaveLength(1));
    const [[, init]] = sent(fetch, "POST", "/review/3") as [[unknown, RequestInit]];
    expect(JSON.parse(String(init.body))).toEqual({ entryId: 1, kind: "special", also: [] });
  });

  it("starts from the season and episode the name gives, and sends them once changed", async () => {
    const third: WaitingFile = {
      ...waiting(8, 8),
      path: "D:\\Videos\\Downloads\\Glass Orchard - S03E08.mkv",
      season: 3,
    };
    const fetch = fakeEngine({ "/review": [third], "POST /review/8": { placed: 1 } });
    renderMatch();

    const season = await screen.findByRole("textbox", { name: "Season" });
    expect(season).toHaveValue("3");
    expect(screen.getByRole("textbox", { name: "Episode" })).toHaveValue("8");
    expect(screen.getByRole("radio", { name: /Glass Orchard \(1998\)/ })).toHaveTextContent(
      "S03E08 · ",
    );
    expect(
      screen.getByRole("button", { name: "Confirm S03E08 of Glass Orchard" }),
    ).toBeInTheDocument();
    fireEvent.change(season, { target: { value: "2" } });
    (await screen.findByRole("button", { name: "Confirm S02E08 of Glass Orchard" })).click();

    await waitFor(() => expect(sent(fetch, "POST", "/review/8")).toHaveLength(1));
    const [[, init]] = sent(fetch, "POST", "/review/8") as [[unknown, RequestInit]];
    expect(JSON.parse(String(init.body))).toEqual({
      entryId: 6,
      kind: "episode",
      also: [],
      season: 2,
    });
  });

  it("leaves the season to the name while the owner changes nothing", async () => {
    const third: WaitingFile = { ...waiting(8, 8), season: 3 };
    const fetch = fakeEngine({ "/review": [third], "POST /review/8": { placed: 1 } });
    renderMatch();

    (await screen.findByRole("button", { name: "Confirm S03E08 of Glass Orchard" })).click();

    await waitFor(() => expect(sent(fetch, "POST", "/review/8")).toHaveLength(1));
    const [[, init]] = sent(fetch, "POST", "/review/8") as [[unknown, RequestInit]];
    expect(JSON.parse(String(init.body))).toEqual({ entryId: 6, kind: "episode", also: [] });
  });

  it("puts the files like it in the season given when their names say none", async () => {
    const fetch = fakeEngine({ "/review": QUEUE, "POST /review/3": { placed: 3 } });
    renderMatch();

    fireEvent.change(await screen.findByRole("textbox", { name: "Season" }), {
      target: { value: "2" },
    });

    expect(await screen.findByText("S02E04 and S02E05, numbered from their names")).toBeVisible();
    screen.getByRole("button", { name: "Confirm S02E03 of Glass Orchard" }).click();
    await waitFor(() => expect(sent(fetch, "POST", "/review/3")).toHaveLength(1));
    const [[, init]] = sent(fetch, "POST", "/review/3") as [[unknown, RequestInit]];
    expect(JSON.parse(String(init.body))).toEqual({
      entryId: 6,
      kind: "episode",
      also: [4, 5],
      season: 2,
    });
  });

  it("shortens a long title in the button after the episode, never widening the page", async () => {
    const title =
      "The Rather Long Chronicles of the Glass Orchard and the Families Who Kept It: Extended";
    fakeEngine({ "/review": [{ ...waiting(3, 3), guesses: [{ ...ORCHARD, title }] }] });
    renderMatch();

    const button = await screen.findByRole("button", { name: `Confirm episode 3 of ${title}` });

    expect(button).toHaveClass("max-w-full", "min-w-0");
    expect(within(button).getByText(`Confirm episode 3 of ${title}`)).toHaveClass("truncate");
  });

  it("asks which episode a file is when its name doesn't say", async () => {
    const dvd: WaitingFile = {
      ...waiting(7, 1),
      path: "D:\\Videos\\Old DVDs\\VTS_01_1.VOB",
      episode: null,
      kind: "dvd",
    };
    const fetch = fakeEngine({ "/review": [dvd], "POST /review/7": { placed: 1 } });
    renderMatch();

    const number = await screen.findByRole("textbox", { name: "Episode" });
    expect(screen.getByRole("group", { name: "Which episode" })).toContainElement(number);
    expect(screen.getByRole("textbox", { name: "Season" })).toHaveValue("");
    expect(screen.getByRole("button", { name: "Confirm Glass Orchard" })).toBeInTheDocument();
    fireEvent.change(number, { target: { value: "15x0" } });
    (await screen.findByRole("button", { name: "Confirm episode 150 of Glass Orchard" })).click();

    await waitFor(() => expect(sent(fetch, "POST", "/review/7")).toHaveLength(1));
    const [[, init]] = sent(fetch, "POST", "/review/7") as [[unknown, RequestInit]];
    expect(JSON.parse(String(init.body))).toEqual({
      entryId: 6,
      kind: "episode",
      also: [],
      episode: 150,
    });
  });

  it("searches when none of the guesses is right", async () => {
    fakeEngine({
      "/review": QUEUE,
      "/review/3/search": [
        { ...ORCHARD, entryId: 99, title: "Glass Orchard Returns", confidence: 70 },
      ],
    });
    renderMatch();

    fireEvent.change(
      await screen.findByRole("searchbox", { name: "Search for the right series or film" }),
      { target: { value: "Glass Orchard Returns" } },
    );

    expect(await screen.findByRole("radio", { name: /Glass Orchard Returns/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Found" })).toBeInTheDocument();
  });

  it("keeps the search above the guesses, where what's found can't push it about", async () => {
    fakeEngine({
      "/review": QUEUE,
      "/review/3/search": [
        { ...ORCHARD, entryId: 99, title: "Glass Orchard Returns", confidence: 70 },
      ],
    });
    renderMatch();
    const search = await screen.findByRole("searchbox", {
      name: "Search for the right series or film",
    });
    const below = (found: HTMLElement) =>
      Boolean(search.compareDocumentPosition(found) & Node.DOCUMENT_POSITION_FOLLOWING);

    expect(below(screen.getByRole("radiogroup", { name: "Pick the series or film" }))).toBe(true);
    expect(search).toHaveAttribute("placeholder", "Search for the series or film by name");

    search.focus();
    fireEvent.change(search, { target: { value: "Glass Orchard Returns" } });
    // The owner types on while Maku asks, and once what's found is listed.
    expect(below(await screen.findByText("Searching…"))).toBe(true);
    expect(search).toHaveFocus();
    await screen.findByRole("radio", { name: /Glass Orchard Returns/ });
    expect(below(screen.getByRole("radiogroup", { name: "Pick the series or film" }))).toBe(true);
    expect(search).toHaveFocus();
  });

  it("lists the guesses and what's found in one box that keeps its height", async () => {
    const returns = { ...ORCHARD, entryId: 99, title: "Glass Orchard Returns", confidence: 70 };
    fakeEngine({ "/review": QUEUE, "/review/3/search": [returns] });
    renderMatch();
    const search = await screen.findByRole("searchbox", {
      name: "Search for the right series or film",
    });

    // One box of a set height that scrolls in its place: nothing under it moves as the guesses
    // give way to the search, to what it found, or to nothing found.
    const box = screen.getByRole("radiogroup", { name: "Pick the series or film" }).parentElement;
    if (!box) throw new Error("The guesses are in a box.");
    expect(box).toHaveClass("h-90", "overflow-y-auto");

    box.scrollTop = 120;
    fireEvent.change(search, { target: { value: "Glass Orchard Returns" } });
    expect((await screen.findByText("Searching…")).parentElement).toBe(box);
    await screen.findByRole("radio", { name: /Glass Orchard Returns/ });
    expect(screen.getByRole("radiogroup", { name: "Pick the series or film" }).parentElement).toBe(
      box,
    );
    expect(box.scrollTop).toBe(0); // what's found is read from its top
  });

  it("says nothing was found, or that Maku has no guess, inside the box", async () => {
    fakeEngine({ "/review": [{ ...waiting(3, 3), guesses: [] }], "/review/3/search": [] });
    renderMatch();
    const search = await screen.findByRole("searchbox", {
      name: "Search for the right series or film",
    });

    const none = screen.getByText("Maku has no guess for this one. Search for it by name.");
    const box = none.parentElement;
    expect(box).toHaveClass("h-90", "overflow-y-auto");

    fireEvent.change(search, { target: { value: "Orchard" } });
    const nothing = await screen.findByText(/^Nothing by that name\./);
    expect(nothing.parentElement).toBe(box);
  });

  it("goes back to the top of the box when a guess is picked by its number", async () => {
    fakeEngine({ "/review": QUEUE });
    renderMatch();
    const guesses = await screen.findByRole("radiogroup", { name: "Pick the series or film" });
    const box = guesses.parentElement;
    if (!box) throw new Error("The guesses are in a box.");
    box.scrollTop = 120;

    fireEvent.keyDown(window, { key: "2" });

    expect(await screen.findByRole("radio", { name: /The Harbour Line/ })).toBeChecked();
    expect(box.scrollTop).toBe(0);
  });

  it("says why it can't search without a TMDB key", async () => {
    fakeEngine({
      "/review": QUEUE,
      "/review/3/search": () => Response.json({ detail: NO_KEY }, { status: 409 }),
    });
    renderMatch();

    fireEvent.change(
      await screen.findByRole("searchbox", { name: "Search for the right series or film" }),
      { target: { value: "Glass Orchard Returns" } },
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(NO_KEY);
  });

  it("skips to the next file, and sets aside what isn't a series or film", async () => {
    const fetch = fakeEngine({ "/review": QUEUE, "POST /review/4/ignore": null });
    renderMatch();

    (await screen.findByRole("button", { name: "Skip for now" })).click();
    expect(
      await screen.findByRole("heading", { name: "[subs] ep04 final.mkv" }),
    ).toBeInTheDocument();
    screen.getByRole("button", { name: "Not a series or film: set it aside" }).click();

    await waitFor(() => expect(sent(fetch, "POST", "/review/4/ignore")).toHaveLength(1));
  });

  it("keeps going round the files that were skipped", async () => {
    fakeEngine({ "/review": QUEUE });
    renderMatch();

    for (const shown of ["ep03", "ep04", "ep05", "ep03", "ep04"]) {
      expect(
        await screen.findByRole("heading", { name: `[subs] ${shown} final.mkv` }),
      ).toBeInTheDocument();
      screen.getByRole("button", { name: "Skip for now" }).click();
    }
  });

  it("searches once the owner stops typing", async () => {
    const fetch = fakeEngine({
      "/review": QUEUE,
      "/review/3/search": [
        { ...ORCHARD, entryId: 99, title: "Glass Orchard Returns", confidence: 70 },
      ],
    });
    renderMatch();
    const box = await screen.findByRole("searchbox", {
      name: "Search for the right series or film",
    });

    for (const typed of ["Gl", "Gla", "Glas", "Glass", "Glass O"]) {
      fireEvent.change(box, { target: { value: typed } });
    }

    expect(await screen.findByRole("radio", { name: /Glass Orchard Returns/ })).toBeInTheDocument();
    expect(sent(fetch, "GET", "/review/3/search")).toHaveLength(1);
  });

  it("searches for what the owner says the file is", async () => {
    const fetch = fakeEngine({ "/review": QUEUE, "/review/3/search": [ORCHARD] });
    renderMatch();
    const box = await screen.findByRole("searchbox", {
      name: "Search for the right series or film",
    });

    fireEvent.change(box, { target: { value: "Glass Orchard" } });
    await waitFor(() => expect(sent(fetch, "GET", "/review/3/search")).toHaveLength(1));
    screen.getByRole("radio", { name: "Movie" }).click();

    await waitFor(() => expect(sent(fetch, "GET", "/review/3/search")).toHaveLength(2));
    const asked = sent(fetch, "GET", "/review/3/search").map(([input]) =>
      new URL(String(input)).searchParams.get("kind"),
    );
    expect(asked).toEqual(["episode", "movie"]);
  });

  it("takes a film for the one file, not for the ones like it", async () => {
    const fetch = fakeEngine({ "/review": QUEUE, "POST /review/3": { placed: 1 } });
    renderMatch();

    (await screen.findByRole("radio", { name: "Movie" })).click();

    await waitFor(() => expect(screen.queryByRole("checkbox")).not.toBeInTheDocument());
    screen.getByRole("button", { name: "Confirm Glass Orchard" }).click();
    await waitFor(() => expect(sent(fetch, "POST", "/review/3")).toHaveLength(1));
    const [[, init]] = sent(fetch, "POST", "/review/3") as [[unknown, RequestInit]];
    expect(JSON.parse(String(init.body))).toEqual({ entryId: 6, kind: "movie", also: [] });
  });

  it("offers a film's choice for its other parts", async () => {
    const part = (id: number, alike: number[]): WaitingFile => ({
      ...waiting(id, 1, alike),
      path: `D:\\Videos\\Downloads\\Starfall Extended CD${id}.avi`,
      group: null,
      episode: null,
      kind: "movie",
    });
    fakeEngine({ "/review": [part(1, [2]), part(2, [1])] });
    renderMatch();

    expect(await screen.findByText("Use this for the other file here")).toBeInTheDocument();
  });

  it("says that specials go by their own names", async () => {
    fakeEngine({ "/review": QUEUE });
    renderMatch();

    (await screen.findByRole("radio", { name: "Special or extra" })).click();

    expect(await screen.findByText("Each goes where its own name says")).toBeInTheDocument();
  });

  it("says which numbers run on from one to the next as one", async () => {
    const next = [4, 5, 6, 7, 9].map((episode) => waiting(episode, episode));
    fakeEngine({ "/review": [waiting(3, 3, [4, 5, 6, 7, 9]), ...next] });
    renderMatch();

    expect(
      await screen.findByText("Episodes 04 to 07 and 09, numbered from their names"),
    ).toBeVisible();
    fireEvent.change(await screen.findByRole("textbox", { name: "Season" }), {
      target: { value: "2" },
    });
    expect(
      await screen.findByText("S02E04 to S02E07 and S02E09, numbered from their names"),
    ).toBeVisible();
  });

  it("changes a title's match for all its files, then shows where they went", async () => {
    const fetch = fakeEngine({
      "/review": [{ ...waiting(3, 1, [4, 5]), guesses: [HARBOUR, ORCHARD] }],
      "/titles/1": { name: "The Harbour Line" },
      "POST /review/3": { placed: 2, waiting: 1, titleId: 8 },
    });
    renderMatch("/match?title=1");

    expect(await screen.findByText("All 3 files of The Harbour Line")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "The Harbour Line" })).toHaveAttribute(
      "href",
      "/titles/1",
    );
    expect(screen.getByText("Use this for its other 2 files")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Skip for now" })).not.toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("button", { name: "More for this file" }), { key: "Enter" });
    expect(await screen.findByRole("menuitem", { name: "Show in folder" })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: "Delete…" })).not.toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("menu"), { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("menu")).not.toBeInTheDocument());
    expect(fetch.mock.calls.some(([input]) => String(input).endsWith("/review?title=1"))).toBe(
      true,
    );
    fireEvent.keyDown(window, { key: "2" });
    (await screen.findByRole("button", { name: "Confirm episode 1 of Glass Orchard" })).click();

    expect(await screen.findByText("Title 8, 1 waiting")).toBeInTheDocument();
    const [[, init]] = sent(fetch, "POST", "/review/3") as [[unknown, RequestInit]];
    expect(JSON.parse(String(init.body))).toEqual({
      entryId: ORCHARD.entryId,
      kind: "episode",
      title: 1,
    });
  });

  it("changes one video's match alone, then goes back saying where it went", async () => {
    const fetch = fakeEngine({
      "/review": [ONE],
      "POST /review/3": { placed: 1, waiting: 0, titleId: 8, title: "Glass Orchard" },
    });
    renderMatch("/match?file=3");

    expect(await screen.findByText("1 video of The Harbour Line")).toBeInTheDocument();
    expect(fetch.mock.calls.some(([input]) => String(input).endsWith("/review?file=3"))).toBe(true);
    expect(screen.getByRole("link", { name: "The Harbour Line" })).toHaveAttribute(
      "href",
      "/titles/1",
    );
    // What it's matched to now says so, and picking it changes nothing about where it is.
    const now = screen.getByRole("radio", { name: /The Harbour Line \(1998\)/ });
    expect(now).toBeChecked();
    expect(now).toHaveTextContent("Matched now");
    expect(screen.getByRole("radio", { name: /Glass Orchard/ })).not.toHaveTextContent(
      "Matched now",
    );
    expect(
      screen.getByText(
        "It stays where it is. Your choice is remembered, so a rescan never undoes it.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Skip for now" })).not.toBeInTheDocument();
    expect(screen.queryByText(/^Use this for/)).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Up next" })).not.toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("button", { name: "More for this file" }), { key: "Enter" });
    expect(await screen.findByRole("menuitem", { name: "Show in folder" })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: "Delete…" })).not.toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("menu"), { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("menu")).not.toBeInTheDocument());

    fireEvent.keyDown(window, { key: "2" });
    expect(
      await screen.findByText(
        "Only this video moves. Your choice is remembered, so a rescan never undoes it.",
      ),
    ).toBeInTheDocument();
    screen.getByRole("button", { name: "Confirm episode 2 of Glass Orchard" }).click();

    expect(
      await screen.findByText("Title 1, [subs] ep02 final.mkv is now Glass Orchard (8)"),
    ).toBeInTheDocument();
    const [[, init]] = sent(fetch, "POST", "/review/3") as [[unknown, RequestInit]];
    expect(JSON.parse(String(init.body))).toEqual({
      entryId: ORCHARD.entryId,
      kind: "episode",
      also: [],
    });
  });

  it("goes back saying nothing when the video stays in its title", async () => {
    const fetch = fakeEngine({
      "/review": [ONE],
      "POST /review/3": { placed: 1, waiting: 0, titleId: 1, title: "The Harbour Line" },
    });
    renderMatch("/match?file=3");

    // Its number was wrong: the same series, another episode.
    fireEvent.change(await screen.findByRole("textbox", { name: "Episode" }), {
      target: { value: "4" },
    });
    expect(
      screen.getByText(
        "Only this video moves. Your choice is remembered, so a rescan never undoes it.",
      ),
    ).toBeInTheDocument();
    screen.getByRole("button", { name: "Confirm episode 4 of The Harbour Line" }).click();

    expect(await screen.findByText("Title 1")).toBeInTheDocument();
    const [[, init]] = sent(fetch, "POST", "/review/3") as [[unknown, RequestInit]];
    expect(JSON.parse(String(init.body))).toEqual({
      entryId: HARBOUR.entryId,
      kind: "episode",
      episode: 4,
      also: [],
    });
  });

  it("keeps a video where it is when its match is right, for good", async () => {
    const fetch = fakeEngine({ "/review": [ONE], "POST /review/3/keep": null });
    renderMatch("/match?file=3");

    // Nothing of it is read again: it stays as it is, whatever its name says.
    (await screen.findByRole("button", { name: "Confirm The Harbour Line" })).click();

    expect(await screen.findByText("Title 1")).toBeInTheDocument();
    const asked = sent(fetch, "POST", "/review/3").map(([input]) => new URL(String(input)));
    expect(asked.map((url) => url.pathname)).toEqual(["/review/3/keep"]);
  });

  it("opens the title a video went to when it was its title's only one", async () => {
    const alone = { ...ONE, matched: ONE.matched && { ...ONE.matched, files: 1 } };
    fakeEngine({
      "/review": [alone],
      "POST /review/3": { placed: 1, waiting: 0, titleId: 8, title: "Glass Orchard" },
    });
    renderMatch("/match?file=3");
    await screen.findByText("1 video of The Harbour Line");

    fireEvent.keyDown(window, { key: "2" });
    (await screen.findByRole("button", { name: "Confirm episode 2 of Glass Orchard" })).click();

    expect(await screen.findByText("Title 8")).toBeInTheDocument();
  });

  it("goes back to Tidy up when a video's match is changed from there", async () => {
    fakeEngine({
      "/review": [ONE],
      "POST /review/3": { placed: 1, waiting: 0, titleId: 8, title: "Glass Orchard" },
    });
    renderMatch("/match?file=3&from=tidy");

    expect(await screen.findByText("1 video of The Harbour Line")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Tidy up" })).toHaveAttribute("href", "/tidy");
    expect(screen.queryByRole("link", { name: "The Harbour Line" })).not.toBeInTheDocument();
    fireEvent.keyDown(window, { key: "2" });
    (await screen.findByRole("button", { name: "Confirm episode 2 of Glass Orchard" })).click();

    expect(
      await screen.findByText("Tidy up, [subs] ep02 final.mkv is now Glass Orchard (8)"),
    ).toBeInTheDocument();
  });

  it("leaves a video's match as it is on Cancel", async () => {
    const fetch = fakeEngine({ "/review": [ONE] });
    renderMatch("/match?file=3");

    (await screen.findByRole("button", { name: "Cancel" })).click();

    expect(await screen.findByText("Title 1")).toBeInTheDocument();
    expect(sent(fetch, "POST", "/review/3")).toHaveLength(0);
  });

  it("sets one video aside as not a series or film, and says so where it came from", async () => {
    const fetch = fakeEngine({ "/review": [ONE], "POST /review/3/ignore": null });
    renderMatch("/match?file=3");

    (await screen.findByRole("button", { name: "Not a series or film: set it aside" })).click();

    expect(
      await screen.findByText("Title 1, [subs] ep02 final.mkv is set aside"),
    ).toBeInTheDocument();
    expect(sent(fetch, "POST", "/review/3/ignore")).toHaveLength(1);
  });

  it("asks about a video with no match yet as one video", async () => {
    fakeEngine({ "/review": [{ ...ONE, matched: null }] });
    renderMatch("/match?file=3&from=tidy");

    expect(await screen.findByText("1 video, not matched yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Tidy up" })).toHaveAttribute("href", "/tidy");
    expect(screen.queryByText("Matched now")).not.toBeInTheDocument();
    expect(
      screen.getByText("Your choice is remembered, so a rescan never undoes it."),
    ).toBeInTheDocument();
  });

  it("says when the video isn't in the library any more", async () => {
    fakeEngine({ "/review": [] });
    renderMatch("/match?file=3");

    expect(
      await screen.findByRole("heading", { name: "That video isn't in your library any more" }),
    ).toBeInTheDocument();
    screen.getByRole("button", { name: "Go to the Library" }).click();

    expect(await screen.findByText("Home")).toBeInTheDocument();
  });

  it("deletes the file on screen once asked, says so, and puts it back", async () => {
    let gone: number[] = []; // once deleted, the files waiting come back without them
    const fetch = fakeEngine({
      "/review": () => QUEUE.filter((file) => !gone.includes(file.id)),
      "POST /files/delete": (init?: RequestInit) => {
        gone = (JSON.parse(String(init?.body)) as { files: number[] }).files;
        return DELETED;
      },
      "POST /plans/12/undo": () => {
        gone = [];
        return { ...DELETED, moved: 1, quarantined: 0 };
      },
    });
    renderMatch();

    await fromMenu("More for this file", "Delete…");
    const asking = await screen.findByRole("group", { name: "Delete this file?" });
    await waitFor(() =>
      expect(asking).toHaveTextContent(
        "1 video (233 MB) goes to the quarantine on D:, with any subtitles named after it. " +
          "They're deleted for good after 30 days; till then History puts them back.",
      ),
    );
    within(asking).getByRole("button", { name: "Delete 1 video" }).click();

    expect(await screen.findByText("Deleted 1 video.")).toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { name: "[subs] ep04 final.mkv" }),
    ).toBeInTheDocument();
    const [[, init]] = sent(fetch, "POST", "/files/delete") as [[unknown, RequestInit]];
    expect(JSON.parse(String(init.body))).toEqual({ files: [3] });
    screen.getByRole("button", { name: "Put back" }).click();

    expect(
      await screen.findByRole("heading", { name: "[subs] ep03 final.mkv" }),
    ).toBeInTheDocument();
    expect(sent(fetch, "POST", "/plans/12/undo")).toHaveLength(1);
  });

  it("deletes a file further on from what's up next, and can be talked out of it", async () => {
    const fetch = fakeEngine({ "/review": QUEUE, "POST /files/delete": DELETED });
    renderMatch();

    await fromMenu("More for [subs] ep04 final.mkv", "Delete…");
    (await screen.findByRole("button", { name: "Cancel" })).click();
    await waitFor(() =>
      expect(screen.queryByRole("group", { name: "Delete this file?" })).not.toBeInTheDocument(),
    );
    await fromMenu("More for [subs] ep05 final.mkv", "Delete…");
    const asking = await screen.findByRole("group", { name: "Delete this file?" });
    within(asking).getByRole("button", { name: "Delete 1 video" }).click();

    await waitFor(() => expect(sent(fetch, "POST", "/files/delete")).toHaveLength(1));
    const [[, init]] = sent(fetch, "POST", "/files/delete") as [[unknown, RequestInit]];
    expect(JSON.parse(String(init.body))).toEqual({ files: [5] });
    expect(screen.getByRole("heading", { name: "[subs] ep03 final.mkv" })).toBeInTheDocument();
  });

  it("offers the last file back once it's deleted", async () => {
    let gone = false;
    fakeEngine({
      "/review": () => (gone ? [] : [waiting(3, 3)]),
      "POST /files/delete": () => {
        gone = true;
        return DELETED;
      },
    });
    renderMatch();

    await fromMenu("More for this file", "Delete…");
    (await screen.findByRole("button", { name: "Delete 1 video" })).click();

    expect(
      await screen.findByRole("heading", { name: "Every file is matched" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Deleted 1 video.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Put back" })).toBeInTheDocument();
  });

  it("lists the files set aside as not a series or film, to match after all or delete", async () => {
    let ignored = [
      { id: 9, path: "D:\\Videos\\Specials\\Special 07.mp4", size: 250_000_000 },
      { id: 10, path: "D:\\Videos\\Specials\\Special 08.mp4", size: 27_000_000 },
    ];
    const fetch = fakeEngine({
      "/review": [],
      "/review/ignored": () => ignored,
      "DELETE /review/10/ignore": () => {
        ignored = ignored.filter((file) => file.id !== 10);
        return null;
      },
      "POST /files/delete": () => {
        ignored = ignored.filter((file) => file.id !== 9);
        return DELETED;
      },
    });
    renderMatch();

    expect(
      await screen.findByRole("heading", { name: "Set aside: not a series or film" }),
    ).toBeInTheDocument();
    expect(screen.getByText("D:\\Videos\\Specials · 250 MB")).toBeInTheDocument();
    screen.getByRole("button", { name: "Match it: Special 08.mp4" }).click();
    await waitFor(() => expect(screen.queryByText("Special 08.mp4")).not.toBeInTheDocument());
    expect(sent(fetch, "DELETE", "/review/10/ignore")).toHaveLength(1);

    await fromMenu("More for Special 07.mp4", "Delete…");
    const asking = await screen.findByRole("group", { name: "Delete this file?" });
    within(asking).getByRole("button", { name: "Delete 1 video" }).click();

    expect(await screen.findByText("Deleted 1 video.")).toBeInTheDocument();
    const [[, init]] = sent(fetch, "POST", "/files/delete") as [[unknown, RequestInit]];
    expect(JSON.parse(String(init.body))).toEqual({ files: [9] });
    await waitFor(() =>
      expect(
        screen.queryByRole("heading", { name: "Set aside: not a series or film" }),
      ).not.toBeInTheDocument(),
    );
  });

  it("shows a file in its folder, copies its path, and says when Explorer can't", async () => {
    fakeEngine({ "/review": QUEUE });
    renderMatch();
    const writeText = vi.fn(async () => {});
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });

    await fromMenu("More for this file", "Show in folder");
    await waitFor(() =>
      expect(shell.invoke).toHaveBeenCalledWith("show_in_folder", { path: QUEUE[0]?.path }),
    );
    await fromMenu("More for [subs] ep04 final.mkv", "Copy path");
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(QUEUE[1]?.path));
    expect(await screen.findByText("Its path is copied.")).toBeInTheDocument();

    shell.invoke.mockImplementation(async (command: string) => {
      if (command === "engine_status") return READY;
      if (command === "show_in_folder") throw "Windows can't find D:\\Videos\\Downloads.";
      return undefined;
    });
    await fromMenu("More for this file", "Show in folder");
    expect(await screen.findByText(/Windows can't find/)).toBeInTheDocument();
  });

  it("says when every file is matched", async () => {
    const fetch = fakeEngine({ "/review": [], "/tmdb": TMDB_KEY });
    renderMatch();

    expect(
      await screen.findByRole("heading", { name: "Every file is matched" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Maku knows which series or film each video is/)).toBeInTheDocument();
    await waitFor(() => expect(sent(fetch, "GET", "/tmdb").length).toBeGreaterThan(0));
    expect(screen.queryByText(/needs your TMDB key/)).not.toBeInTheDocument();
    screen.getByRole("button", { name: "Go to Home" }).click();
    expect(await screen.findByText("Home")).toBeInTheDocument();
  });

  it("says Maku needs the TMDB key while files wait, and leads to it", async () => {
    fakeEngine({ "/review": QUEUE, "/tmdb": NO_TMDB_KEY });
    renderMatch();

    const notice = keyNotice(await screen.findByText(/needs your TMDB key/));
    expect(notice).toHaveTextContent(
      "Maku needs your TMDB key to find your series and films. Your videos are read, and wait for it.",
    );
    expect(screen.getByRole("heading", { name: "[subs] ep03 final.mkv" })).toBeInTheDocument();
    within(notice).getByRole("button", { name: "Add your key" }).click();

    expect(await screen.findByText("Settings › titles")).toBeInTheDocument();
  });

  it("doesn't say every file is matched when nothing could be looked up", async () => {
    fakeEngine({ "/review": [], "/tmdb": NO_TMDB_KEY });
    renderMatch();

    expect(
      await screen.findByRole("heading", { name: "Nothing to match yet" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/once it can look them up on TMDB/)).toBeInTheDocument();
    expect(keyNotice(screen.getByText(/needs your TMDB key/))).toHaveTextContent("Add your key");
    expect(
      screen.queryByRole("heading", { name: "Every file is matched" }),
    ).not.toBeInTheDocument();
    // The notice holds the one way on: the empty state has no button of its own.
    expect(screen.getAllByRole("button").map((button) => button.textContent)).toEqual([
      "Add your key",
    ]);
  });

  it("says nothing of the key once there is one", async () => {
    const fetch = fakeEngine({ "/review": QUEUE, "/tmdb": TMDB_KEY });
    renderMatch();

    expect(
      await screen.findByRole("heading", { name: "[subs] ep03 final.mkv" }),
    ).toBeInTheDocument();
    await waitFor(() => expect(sent(fetch, "GET", "/tmdb").length).toBeGreaterThan(0));
    expect(screen.queryByText(/needs your TMDB key/)).not.toBeInTheDocument();
  });
});

function listed(
  season: number,
  number: number,
  name: string,
  state: ListedEpisode["state"] = "missing",
): ListedEpisode {
  return { season, number, name, minutes: 24, state };
}

/** Glass Orchard as its own list has it, a little of it: three specials and five episodes. */
const LISTED = [
  listed(0, 1, "A Year Under Glass", "held"),
  listed(0, 2, "The Keeper's Summer"),
  listed(0, 3, "Before the Frost"),
  listed(1, 1, "First Graft", "held"),
  listed(1, 2, "The Well"),
  listed(1, 3, "Windfall"),
  listed(1, 4, "The Long Row"),
  listed(1, 5, "Harvest Moon", "upcoming"),
];

/** Its list for a file: where the file is in it, by its name or (`sits`) as it's matched now. */
function list(at: Spot | null = null, sits = false): EpisodeList {
  return { episodes: LISTED, at, sits };
}

function spot(season: number, episode: number, more: Partial<Spot> = {}): Spot {
  return { season, episode, last: null, part: null, ...more };
}

/** A file off a disc, a special by its folder: its name says nothing more. */
function offDisc(id: number): WaitingFile {
  return {
    ...waiting(id, 0),
    path: `D:\\Videos\\Glass Orchard\\Extras\\disc2_title0${id}.mkv`,
    group: null,
    episode: null,
    kind: "special",
  };
}

/** What was sent as the owner's choice for a file. */
function chosen(fetch: ReturnType<typeof fakeEngine>, path: string): unknown {
  const [[, init]] = sent(fetch, "POST", path) as [[unknown, RequestInit]];
  return JSON.parse(String(init.body));
}

/** The episodes a list shows, by their codes, top to bottom. */
function codes(group: HTMLElement): string[] {
  return within(group)
    .getAllByRole("checkbox")
    .flatMap((row) => row.textContent?.match(/S\d\dE\d\d/) ?? []);
}

/** Ticks or unticks an episode in a list. */
function tick(group: HTMLElement, code: string) {
  within(group)
    .getByRole("checkbox", { name: new RegExp(code) })
    .click();
}

describe("MatchPage, picking from the show's own list", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    shell.invoke.mockReset();
  });

  it("lists the guess's episodes, the missing first, ticked where the name puts the file", async () => {
    const fetch = fakeEngine({
      "/review": [waiting(3, 3, [4, 5]), waiting(4, 4, [3, 5]), waiting(5, 5, [3, 4])],
      "/review/3/episodes": list(spot(1, 3)),
    });
    renderMatch();

    const episodes = await screen.findByRole("group", { name: "Which episode" });
    expect(codes(episodes)).toEqual(["S01E02", "S01E03", "S01E04", "S01E01", "S01E05"]);
    expect(within(episodes).getByRole("checkbox", { name: /S01E03/ })).toBeChecked();
    expect(within(episodes).getByRole("checkbox", { name: /S01E02/ })).not.toBeChecked();
    const row = (name: RegExp) => within(episodes).getByRole("checkbox", { name });
    expect(row(/The Well/)).toHaveTextContent("24 min");
    expect(row(/The Well/)).toHaveTextContent("Missing");
    expect(row(/First Graft/)).toHaveTextContent("In your library");
    expect(row(/Harvest Moon/)).toHaveTextContent("Still to air");
    expect(screen.getByText("Tick more than one if the file holds several")).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Episode" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm S01E03 of Glass Orchard" })).toBeEnabled();
    const [[asked]] = sent(fetch, "GET", "/review/3/episodes") as [[unknown]];
    expect(new URL(String(asked)).search).toBe("?entry=6&kind=episode&alike=true");
  });

  it("reads the file alone once the choice isn't for the files like it", async () => {
    const fetch = fakeEngine({
      "/review": [waiting(3, 3, [4, 5]), waiting(4, 4, [3, 5]), waiting(5, 5, [3, 4])],
      "/review/3/episodes": list(spot(1, 3)),
    });
    renderMatch();
    await screen.findByRole("group", { name: "Which episode" });

    screen.getByRole("checkbox", { name: /Use this for the 2 other/ }).click();

    await waitFor(() => expect(sent(fetch, "GET", "/review/3/episodes")).toHaveLength(2));
    const asked = sent(fetch, "GET", "/review/3/episodes").map(
      ([input]) => new URL(String(input)).search,
    );
    expect(asked).toEqual(["?entry=6&kind=episode&alike=true", "?entry=6&kind=episode"]);
    // The list stays on screen while it's asked again.
    expect(screen.getByRole("group", { name: "Which episode" })).toBeInTheDocument();
  });

  it("says where the ticks put the file under the guess picked", async () => {
    fakeEngine({ "/review": [waiting(3, 3)], "/review/3/episodes": list(spot(1, 3)) });
    renderMatch();

    await screen.findByRole("group", { name: "Which episode" });

    expect(screen.getByRole("radio", { name: /Glass Orchard/ })).toHaveTextContent("S01E03 · ");
    expect(screen.getByRole("radio", { name: /The Harbour Line/ })).toHaveTextContent(
      "Episode 3 · ",
    );
  });

  it("leaves the numbers to the name while the ticks are as Maku put them", async () => {
    const fetch = fakeEngine({
      "/review": [waiting(3, 3, [4, 5]), waiting(4, 4, [3, 5]), waiting(5, 5, [3, 4])],
      "/review/3/episodes": list(spot(1, 3)),
      "POST /review/3": { placed: 3 },
    });
    renderMatch();

    (await screen.findByRole("button", { name: "Confirm S01E03 of Glass Orchard" })).click();

    await waitFor(() => expect(sent(fetch, "POST", "/review/3")).toHaveLength(1));
    expect(chosen(fetch, "/review/3")).toEqual({ entryId: 6, kind: "episode", also: [4, 5] });
  });

  it("sends the episode ticked instead, with its season for the files like it", async () => {
    const fetch = fakeEngine({
      "/review": [waiting(3, 3, [4, 5]), waiting(4, 4, [3, 5]), waiting(5, 5, [3, 4])],
      "/review/3/episodes": list(spot(1, 3)),
      "POST /review/3": { placed: 3 },
    });
    renderMatch();
    const episodes = await screen.findByRole("group", { name: "Which episode" });

    tick(episodes, "S01E03");
    tick(episodes, "S01E02");

    expect(await screen.findByText("S01E04 and S01E05, numbered from their names")).toBeVisible();
    screen.getByRole("button", { name: "Confirm S01E02 of Glass Orchard" }).click();
    await waitFor(() => expect(sent(fetch, "POST", "/review/3")).toHaveLength(1));
    expect(chosen(fetch, "/review/3")).toEqual({
      entryId: 6,
      kind: "episode",
      also: [4, 5],
      season: 1,
      episode: 2,
    });
  });

  it("names three or more that follow each other by the first and the last", async () => {
    const fetch = fakeEngine({
      "/review": [waiting(3, 3)],
      "/review/3/episodes": list(spot(1, 3)),
      "POST /review/3": { placed: 1 },
    });
    renderMatch();
    const episodes = await screen.findByRole("group", { name: "Which episode" });

    tick(episodes, "S01E02");
    tick(episodes, "S01E04");

    (
      await screen.findByRole("button", { name: "Confirm S01E02 to S01E04 of Glass Orchard" })
    ).click();
    await waitFor(() => expect(sent(fetch, "POST", "/review/3")).toHaveLength(1));
    expect(chosen(fetch, "/review/3")).toEqual({
      entryId: 6,
      kind: "episode",
      also: [],
      season: 1,
      episode: 2,
      last: 4,
    });
  });

  it("waits for a special to be picked when the name doesn't say which", async () => {
    const fetch = fakeEngine({ "/review": [offDisc(4)], "/review/4/episodes": list() });
    renderMatch();

    const specials = await screen.findByRole("group", { name: "Which special" });

    expect(codes(specials)).toEqual(["S00E02", "S00E03", "S00E01"]);
    expect(screen.getByRole("button", { name: "Pick the special first" })).toBeDisabled();
    const [[asked]] = sent(fetch, "GET", "/review/4/episodes") as [[unknown]];
    expect(new URL(String(asked)).search).toBe("?entry=6&kind=special");
  });

  it("takes the specials ticked for a file that holds more than one", async () => {
    const fetch = fakeEngine({
      "/review": [offDisc(4)],
      "/review/4/episodes": list(),
      "POST /review/4": { placed: 1 },
    });
    renderMatch();
    const specials = await screen.findByRole("group", { name: "Which special" });

    tick(specials, "S00E02");
    tick(specials, "S00E03");

    expect(screen.queryByText("This file holds")).not.toBeInTheDocument();
    (
      await screen.findByRole("button", { name: "Confirm S00E02 and S00E03 of Glass Orchard" })
    ).click();
    await waitFor(() => expect(sent(fetch, "POST", "/review/4")).toHaveLength(1));
    expect(chosen(fetch, "/review/4")).toEqual({
      entryId: 6,
      kind: "special",
      also: [],
      episode: 2,
      last: 3,
    });
  });

  it("waits when the ones ticked don't follow each other, and says why", async () => {
    fakeEngine({ "/review": [offDisc(4)], "/review/4/episodes": list() });
    renderMatch();
    const specials = await screen.findByRole("group", { name: "Which special" });

    tick(specials, "S00E01");
    tick(specials, "S00E03");

    expect(
      await screen.findByText(
        "Those aren't in a row. Maku can file a video as several only when they follow each other.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pick ones in a row first" })).toBeDisabled();
  });

  it("files one part of a special, and the next file here as its other part", async () => {
    const fetch = fakeEngine({
      "/review": [offDisc(4), offDisc(5), waiting(6, 6)],
      "/review/4/episodes": list(),
      "POST /review/4": { placed: 2 },
    });
    renderMatch();
    tick(await screen.findByRole("group", { name: "Which special" }), "S00E02");

    (await screen.findByRole("radio", { name: "One part of it" })).click();

    expect(await screen.findByRole("textbox", { name: "Part" })).toHaveValue("1");
    const other = screen.getByRole("checkbox", { name: /The next file here is its other part/ });
    expect(other).toBeChecked();
    expect(other.closest("label")).toHaveTextContent("disc2_title05.mkv");
    const next = screen.getByRole("region", { name: "Up next" });
    expect(within(next).getByText("part 2 of this choice")).toBeInTheDocument();
    screen.getByRole("button", { name: "Confirm S00E02 of Glass Orchard, in 2 parts" }).click();
    await waitFor(() => expect(sent(fetch, "POST", "/review/4")).toHaveLength(1));
    expect(chosen(fetch, "/review/4")).toEqual({
      entryId: 6,
      kind: "special",
      also: [],
      episode: 2,
      part: 1,
      other: 5,
    });
  });

  it("files a part alone when the next file isn't its other one", async () => {
    const fetch = fakeEngine({
      "/review": [offDisc(4), offDisc(5)],
      "/review/4/episodes": list(),
      "POST /review/4": { placed: 1 },
    });
    renderMatch();
    tick(await screen.findByRole("group", { name: "Which special" }), "S00E02");
    (await screen.findByRole("radio", { name: "One part of it" })).click();

    (await screen.findByRole("checkbox", { name: /The next file here/ })).click();
    fireEvent.change(screen.getByRole("textbox", { name: "Part" }), { target: { value: "2" } });

    const next = screen.getByRole("region", { name: "Up next" });
    expect(within(next).queryByText(/of this choice/)).not.toBeInTheDocument();
    (
      await screen.findByRole("button", { name: "Confirm part 2 of S00E02 of Glass Orchard" })
    ).click();
    await waitFor(() => expect(sent(fetch, "POST", "/review/4")).toHaveLength(1));
    expect(chosen(fetch, "/review/4")).toEqual({
      entryId: 6,
      kind: "special",
      also: [],
      episode: 2,
      part: 2,
    });
  });

  it("leaves the file that's the other part out of the others the choice goes for", async () => {
    const disc = (id: number, alike: number[]): WaitingFile => ({ ...offDisc(id), alike });
    const fetch = fakeEngine({
      "/review": [disc(4, [5, 6]), disc(5, [4, 6]), disc(6, [4, 5])],
      "/review/4/episodes": list(),
      "POST /review/4": { placed: 3 },
    });
    renderMatch();
    tick(await screen.findByRole("group", { name: "Which special" }), "S00E02");
    expect(
      await screen.findByRole("checkbox", { name: /Use this for the 2 other files here/ }),
    ).toBeChecked();

    (await screen.findByRole("radio", { name: "One part of it" })).click();

    expect(
      await screen.findByRole("checkbox", { name: /Use this for the other file here/ }),
    ).toBeChecked();
    screen.getByRole("button", { name: "Confirm S00E02 of Glass Orchard, in 2 parts" }).click();
    await waitFor(() => expect(sent(fetch, "POST", "/review/4")).toHaveLength(1));
    expect(chosen(fetch, "/review/4")).toEqual({
      entryId: 6,
      kind: "special",
      also: [6],
      episode: 2,
      part: 1,
      other: 5,
    });
  });

  it("asks about no other files when the only one like it is its other part", async () => {
    const disc = (id: number, alike: number[]): WaitingFile => ({ ...offDisc(id), alike });
    fakeEngine({ "/review": [disc(4, [5]), disc(5, [4])], "/review/4/episodes": list() });
    renderMatch();
    tick(await screen.findByRole("group", { name: "Which special" }), "S00E02");
    expect(
      await screen.findByRole("checkbox", { name: /Use this for the other file here/ }),
    ).toBeChecked();

    (await screen.findByRole("radio", { name: "One part of it" })).click();

    await screen.findByRole("checkbox", { name: /The next file here is its other part/ });
    expect(screen.queryByRole("checkbox", { name: /Use this for/ })).not.toBeInTheDocument();
  });

  it("offers the next file as the other part only of two", async () => {
    fakeEngine({ "/review": [offDisc(4), offDisc(5)], "/review/4/episodes": list() });
    renderMatch();
    tick(await screen.findByRole("group", { name: "Which special" }), "S00E02");
    (await screen.findByRole("radio", { name: "One part of it" })).click();

    fireEvent.change(await screen.findByRole("textbox", { name: "Part" }), {
      target: { value: "3" },
    });

    await waitFor(() =>
      expect(
        screen.queryByRole("checkbox", { name: /The next file here/ }),
      ).not.toBeInTheDocument(),
    );
    expect(
      screen.getByRole("button", { name: "Confirm part 3 of S00E02 of Glass Orchard" }),
    ).toBeEnabled();
  });

  it("files an extra as none of the specials listed", async () => {
    const fetch = fakeEngine({
      "/review": [offDisc(4)],
      "/review/4/episodes": list(),
      "POST /review/4": { placed: 1 },
    });
    renderMatch();
    const specials = await screen.findByRole("group", { name: "Which special" });
    tick(specials, "S00E02");

    within(specials)
      .getByRole("checkbox", { name: /None of these/ })
      .click();

    expect(within(specials).getByRole("checkbox", { name: /S00E02/ })).not.toBeChecked();
    (await screen.findByRole("button", { name: "Confirm an extra of Glass Orchard" })).click();
    await waitFor(() => expect(sent(fetch, "POST", "/review/4")).toHaveLength(1));
    expect(chosen(fetch, "/review/4")).toEqual({
      entryId: 6,
      kind: "special",
      also: [],
      extra: true,
    });
  });

  it("starts a file its name calls an extra as none of the specials", async () => {
    const credits: WaitingFile = { ...offDisc(4), kind: "extra" };
    fakeEngine({ "/review": [credits], "/review/4/episodes": list() });
    renderMatch();

    const specials = await screen.findByRole("group", { name: "Which special" });

    expect(within(specials).getByRole("checkbox", { name: /None of these/ })).toBeChecked();
    expect(screen.getByRole("button", { name: "Confirm an extra of Glass Orchard" })).toBeEnabled();
    tick(specials, "S00E03");
    expect(
      await screen.findByRole("button", { name: "Confirm S00E03 of Glass Orchard" }),
    ).toBeEnabled();
    expect(within(specials).getByRole("checkbox", { name: /None of these/ })).not.toBeChecked();
  });

  it("finds an episode in its list by its name or its number", async () => {
    fakeEngine({ "/review": [waiting(3, 3)], "/review/3/episodes": list(spot(1, 3)) });
    renderMatch();
    const episodes = await screen.findByRole("group", { name: "Which episode" });
    const find = screen.getByRole("searchbox", { name: "Find it by name or number" });

    fireEvent.change(find, { target: { value: "the well" } });
    expect(codes(episodes)).toEqual(["S01E02"]);
    fireEvent.change(find, { target: { value: "s01e04" } });
    expect(codes(episodes)).toEqual(["S01E04"]);
    fireEvent.change(find, { target: { value: "lighthouse" } });

    expect(within(episodes).getByText("Nothing in its list by that name.")).toBeInTheDocument();
    // What's ticked stays ticked, and the button still says what it is.
    expect(screen.getByRole("button", { name: "Confirm S01E03 of Glass Orchard" })).toBeEnabled();
  });

  it("ticks where one video sits, and keeps it there when nothing is changed", async () => {
    const fetch = fakeEngine({
      "/review": [ONE],
      "/review/3/episodes": list(spot(1, 2), true),
      "POST /review/3/keep": null,
    });
    renderMatch("/match?file=3");

    const episodes = await screen.findByRole("group", { name: "Which episode" });
    expect(within(episodes).getByRole("checkbox", { name: /S01E02/ })).toBeChecked();
    expect(screen.getByText(/^It stays where it is\./)).toBeInTheDocument();
    screen.getByRole("button", { name: "Confirm S01E02 of The Harbour Line" }).click();

    expect(await screen.findByText("Title 1")).toBeInTheDocument();
    const asked = sent(fetch, "POST", "/review/3").map(([input]) => new URL(String(input)));
    expect(asked.map((url) => url.pathname)).toEqual(["/review/3/keep"]);
  });

  it("moves one video to the episode ticked instead", async () => {
    const fetch = fakeEngine({
      "/review": [ONE],
      "/review/3/episodes": list(spot(1, 2), true),
      "POST /review/3": { placed: 1, waiting: 0, titleId: 1, title: "The Harbour Line" },
    });
    renderMatch("/match?file=3");
    const episodes = await screen.findByRole("group", { name: "Which episode" });

    tick(episodes, "S01E02");
    tick(episodes, "S01E04");

    expect(await screen.findByText(/^Only this video moves\./)).toBeInTheDocument();
    screen.getByRole("button", { name: "Confirm S01E04 of The Harbour Line" }).click();
    expect(await screen.findByText("Title 1")).toBeInTheDocument();
    expect(chosen(fetch, "/review/3")).toEqual({
      entryId: 1,
      kind: "episode",
      also: [],
      season: 1,
      episode: 4,
    });
  });

  it("keeps the part a video was said to be, till the owner says it holds all of it", async () => {
    const part: WaitingFile = { ...ONE, kind: "special" };
    const fetch = fakeEngine({
      "/review": [part],
      "/review/3/episodes": list(spot(0, 2, { part: 2 }), true),
      "POST /review/3": { placed: 1, waiting: 0, titleId: 1, title: "The Harbour Line" },
    });
    renderMatch("/match?file=3");

    expect(await screen.findByRole("radio", { name: "One part of it" })).toBeChecked();
    expect(screen.getByRole("textbox", { name: "Part" })).toHaveValue("2");
    expect(screen.getByText(/^It stays where it is\./)).toBeInTheDocument();
    // One video is asked about alone: no other file comes with it.
    expect(screen.queryByRole("checkbox", { name: /The next file here/ })).not.toBeInTheDocument();
    screen.getByRole("radio", { name: "All of it" }).click();
    (await screen.findByRole("button", { name: "Confirm S00E02 of The Harbour Line" })).click();

    expect(await screen.findByText("Title 1")).toBeInTheDocument();
    // Where it sits is said in full: its name may say otherwise.
    expect(chosen(fetch, "/review/3")).toEqual({
      entryId: 1,
      kind: "special",
      also: [],
      episode: 2,
    });
  });

  it("keeps a video where it sits when its list has no such episode", async () => {
    const part: WaitingFile = { ...ONE, kind: "special" };
    const fetch = fakeEngine({
      "/review": [part],
      "/review/3/episodes": list(spot(0, 9, { part: 2 }), true),
      "POST /review/3/keep": null,
    });
    renderMatch("/match?file=3");

    const specials = await screen.findByRole("group", { name: "Which special" });
    expect(within(specials).queryAllByRole("checkbox", { checked: true })).toEqual([]);
    expect(screen.getByText(/^It stays where it is\./)).toBeInTheDocument();
    screen.getByRole("button", { name: "Confirm The Harbour Line" }).click();

    expect(await screen.findByText("Title 1")).toBeInTheDocument();
    const asked = sent(fetch, "POST", "/review/3").map(([input]) => new URL(String(input)));
    expect(asked.map((url) => url.pathname)).toEqual(["/review/3/keep"]);
  });

  it("is one stop for the Tab key, the arrow keys going along its rows", async () => {
    fakeEngine({ "/review": [waiting(3, 3)], "/review/3/episodes": list(spot(1, 3)) });
    renderMatch();
    const episodes = await screen.findByRole("group", { name: "Which episode" });
    const rows = within(episodes).getAllByRole("checkbox");
    const row = (index: number) => rows[index] as HTMLElement;
    const stops = () => rows.map((each) => each.tabIndex);

    expect(stops()).toEqual([-1, 0, -1, -1, -1]); // at what's ticked: S01E03, the second row
    fireEvent.keyDown(row(1), { key: "ArrowDown" });
    expect(row(2)).toHaveFocus();
    expect(stops()).toEqual([-1, -1, 0, -1, -1]);
    fireEvent.keyDown(row(2), { key: "End" });
    expect(row(4)).toHaveFocus();
    fireEvent.keyDown(row(4), { key: "ArrowDown" });
    expect(row(4)).toHaveFocus(); // the last one
    fireEvent.keyDown(row(4), { key: "Home" });
    expect(row(0)).toHaveFocus();
    fireEvent.keyDown(row(0), { key: "ArrowUp" });
    expect(row(0)).toHaveFocus();
    expect(stops()).toEqual([0, -1, -1, -1, -1]);
  });

  it("stops at its first row while nothing is ticked, and at None of these", async () => {
    fakeEngine({ "/review": [offDisc(4)], "/review/4/episodes": list() });
    renderMatch();
    const specials = await screen.findByRole("group", { name: "Which special" });
    const stops = () =>
      within(specials)
        .getAllByRole("checkbox")
        .map((row) => row.tabIndex);

    expect(stops()).toEqual([0, -1, -1, 0]); // S00E02, S00E03, S00E01, None of these
    fireEvent.change(screen.getByRole("searchbox", { name: "Find it by name or number" }), {
      target: { value: "frost" },
    });
    expect(stops()).toEqual([0, 0]); // the one found, and None of these
  });

  it("says why when a list can't be had, and takes the number instead", async () => {
    fakeEngine({
      "/review": [waiting(3, 3)],
      "/review/3/episodes": () =>
        Response.json({ detail: "Maku couldn't reach api.themoviedb.org." }, { status: 503 }),
    });
    renderMatch();

    expect(
      await screen.findByText("Maku couldn't reach api.themoviedb.org. Give its number instead."),
    ).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Episode" })).toHaveValue("3");
    expect(
      screen.getByRole("button", { name: "Confirm episode 3 of Glass Orchard" }),
    ).toBeEnabled();
  });

  it("shows the list's shape while it comes", async () => {
    fakeEngine({ "/review": [waiting(3, 3)], "/review/3/episodes": () => new Promise(() => {}) });
    renderMatch();

    expect(await screen.findByRole("status", { name: "Loading its list" })).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Episode" })).not.toBeInTheDocument();
  });

  it("keeps each guess's ticks to its own list", async () => {
    fakeEngine({
      "/review": [waiting(3, 3)],
      "/review/3/episodes": (_init: unknown, url: URL) =>
        list(spot(1, url.searchParams.get("entry") === "6" ? 3 : 4)),
    });
    renderMatch();
    tick(await screen.findByRole("group", { name: "Which episode" }), "S01E02");
    expect(
      await screen.findByRole("button", { name: "Confirm S01E02 and S01E03 of Glass Orchard" }),
    ).toBeEnabled();

    fireEvent.keyDown(window, { key: "2" });

    expect(
      await screen.findByRole("button", { name: "Confirm S01E04 of The Harbour Line" }),
    ).toBeEnabled();
    fireEvent.keyDown(window, { key: "1" });
    expect(
      await screen.findByRole("button", { name: "Confirm S01E02 and S01E03 of Glass Orchard" }),
    ).toBeEnabled();
  });

  it("asks for no list for a film", async () => {
    const film: Guess = { ...ORCHARD, entryId: -7202, title: "Northern Lights", kind: "movie" };
    const fetch = fakeEngine({ "/review": [{ ...waiting(3, 3), guesses: [film, ORCHARD] }] });
    renderMatch();
    expect(await screen.findByRole("textbox", { name: "Episode" })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "2" });
    await waitFor(() => expect(sent(fetch, "GET", "/review/3/episodes")).toHaveLength(1));
    screen.getByRole("radio", { name: "Movie" }).click();
    await waitFor(() => expect(screen.queryByText("Which episode")).not.toBeInTheDocument());

    expect(sent(fetch, "GET", "/review/3/episodes")).toHaveLength(1);
  });

  it("keeps to the numbers while a whole title's match is changed", async () => {
    const fetch = fakeEngine({
      "/review": [waiting(3, 1, [4, 5])],
      "/titles/1": { name: "Glass Orchard" },
      "/review/3/episodes": list(spot(1, 1)),
    });
    renderMatch("/match?title=1");

    expect(await screen.findByRole("textbox", { name: "Episode" })).toHaveValue("1");
    expect(sent(fetch, "GET", "/review/3/episodes")).toHaveLength(0);
  });

  it("asks for the list again as what the owner says the file is", async () => {
    const fetch = fakeEngine({
      "/review": [waiting(3, 3)],
      "/review/3/episodes": list(spot(1, 3)),
    });
    renderMatch();
    await screen.findByRole("group", { name: "Which episode" });

    screen.getByRole("radio", { name: "Special or extra" }).click();

    expect(await screen.findByRole("group", { name: "Which special" })).toBeInTheDocument();
    const asked = sent(fetch, "GET", "/review/3/episodes").map(
      ([input]) => new URL(String(input)).search,
    );
    expect(asked).toEqual(["?entry=6&kind=episode", "?entry=6&kind=special"]);
  });
});
