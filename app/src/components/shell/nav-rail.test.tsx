import { fireEvent, render, screen, within } from "@testing-library/react";
import { Link, MemoryRouter, useLocation } from "react-router";
import { describe, expect, it } from "vitest";
import type { Job, ProposedChange, QueueStatus, RunningJob, TidyProposal } from "@/lib/engine";
import { NO_SCAN } from "@/test/engine";
import { badgesOf, NavRail } from "./nav-rail";

const QUEUE: QueueStatus = {
  paused: false,
  schedule: "now",
  waitsForNight: false,
  problem: null,
  running: null,
  queued: [],
  gpuSeconds: 0,
  today: [],
  gpu: null,
  room: null,
  endsAt: null,
  early: false,
};
const NOTHING_TO_TIDY: TidyProposal = {
  changes: [],
  skipped: [],
  duplicates: [],
  waiting: 0,
  broken: 0,
};
const files = (count: number) => Array.from({ length: count }, (_, at) => ({ id: at }) as Job);
const changes = (count: number) => Array.from({ length: count }, () => ({}) as ProposedChange);

/** The tiles lit while `page` is open. */
function litOn(page: string): string[] {
  render(
    <MemoryRouter initialEntries={[page]}>
      <NavRail />
    </MemoryRouter>,
  );
  return screen
    .getAllByRole("link")
    .filter((tile) => tile.getAttribute("aria-current") === "page")
    .map((tile) => tile.textContent ?? "");
}

describe("NavRail", () => {
  it.each([
    ["/", "Home"],
    ["/scan", "Home"],
    ["/subtitles", "Home"],
    ["/library", "Library"],
    ["/library?sort=missing", "Library"],
    ["/franchises/1", "Library"],
    ["/titles/7", "Library"],
    ["/match?title=7", "Library"],
    ["/match?file=7", "Library"],
    ["/match?file=7&from=tidy", "Tidy up"],
    ["/subtitles?title=7&season=1", "Library"],
    ["/match", "Tidy up"],
    ["/tidy", "Tidy up"],
    ["/convert", "Convert"],
    ["/convert/queue", "Convert"],
    ["/history", "History"],
    ["/settings/about", "Settings"],
  ])("keeps the place of %s lit: %s", (page, tile) => {
    expect(litOn(page)).toEqual([tile]);
  });
});

/** The page that's open, as its address. */
function Where() {
  const { pathname, search } = useLocation();
  return <p>{`At ${pathname}${search}`}</p>;
}

/** The nav rail with `page` open, and links to `others` as a page's own would lead there. */
function openOn(page: string, others: string[] = []) {
  render(
    <MemoryRouter initialEntries={[page]}>
      <NavRail />
      <Where />
      {others.map((other) => (
        <Link key={other} to={other}>{`Go to ${other}`}</Link>
      ))}
    </MemoryRouter>,
  );
}

const tile = (name: string) => within(screen.getByRole("navigation")).getByRole("link", { name });
const go = (to: string) => fireEvent.click(screen.getByRole("link", { name: `Go to ${to}` }));

describe("the Library's tile", () => {
  it.each([
    ["a title", "/titles/7"],
    ["a title's videos searched", "/titles/7?q=fog"],
    ["a collection with what it lacks put in", "/franchises/3?missing="],
    ["the shelf searched, in an order of its own", "/library?sort=missing&q=dra"],
  ])("leads back to %s from another place, where the owner left the Library", (_, page) => {
    openOn(page);

    fireEvent.click(tile("Settings"));
    expect(screen.getByText("At /settings")).toBeInTheDocument();
    expect(tile("Library")).toHaveAttribute("href", page);

    fireEvent.click(tile("Library"));
    expect(screen.getByText(`At ${page}`)).toBeInTheDocument();
  });

  it("leads to the shelf from a page of the Library's", () => {
    openOn("/titles/7");

    expect(tile("Library")).toHaveAttribute("href", "/library");
    fireEvent.click(tile("Library"));

    expect(screen.getByText("At /library")).toBeInTheDocument();
    // And the shelf is where the Library was left now.
    fireEvent.click(tile("Home"));
    expect(tile("Library")).toHaveAttribute("href", "/library");
  });

  it("leads to the shelf while no page of the Library's was opened", () => {
    openOn("/settings");

    expect(tile("Library")).toHaveAttribute("href", "/library");
  });

  it("comes back to a title's page, not to what was asked of the title there", () => {
    openOn("/titles/7", ["/match?title=7", "/subtitles?title=7&season=1"]);

    go("/match?title=7");
    expect(tile("Library")).toHaveAttribute("href", "/library"); // lit: its tile is the shelf's
    fireEvent.click(tile("History"));
    expect(tile("Library")).toHaveAttribute("href", "/titles/7");

    fireEvent.click(tile("Library"));
    go("/subtitles?title=7&season=1");
    fireEvent.click(tile("Convert"));
    expect(tile("Library")).toHaveAttribute("href", "/titles/7");
  });

  it("keeps the other places' tiles leading to their own first page", () => {
    openOn("/titles/7");

    fireEvent.click(tile("Settings"));

    expect(
      ["Home", "Tidy up", "Convert", "History", "Settings"].map((name) =>
        tile(name).getAttribute("href"),
      ),
    ).toEqual(["/", "/tidy", "/convert", "/history", "/settings"]);
  });
});

describe("badgesOf", () => {
  it("says how far the file converting now has got", () => {
    const running = { frames: 22_000, total: 34_920 } as RunningJob;

    expect(badgesOf({ queue: { ...QUEUE, running, queued: files(3) } })["/convert"]).toEqual({
      text: "63%",
      says: "converting, 63% done",
      waits: false,
    });
  });

  it("says how many files wait to convert while none converts", () => {
    expect(badgesOf({ queue: { ...QUEUE, paused: true, queued: files(3) } })["/convert"]).toEqual({
      text: "3",
      says: "3 files wait to convert",
      waits: false,
    });
  });

  it("adds up the changes and the files to match that wait for the owner in Tidy up", () => {
    const tidy = { ...NOTHING_TO_TIDY, changes: changes(54) };

    expect(badgesOf({ tidy, scan: { ...NO_SCAN, waiting: 2 } })["/tidy"]).toEqual({
      text: "56",
      says: "56 waiting for you",
      waits: true,
    });
  });

  it("keeps a big count short", () => {
    expect(badgesOf({ scan: { ...NO_SCAN, waiting: 1234 } })["/tidy"]?.text).toBe("999+");
  });

  it("puts no badge where nothing goes on", () => {
    expect(badgesOf({ queue: QUEUE, scan: NO_SCAN, tidy: NOTHING_TO_TIDY })).toEqual({});
    expect(badgesOf({})).toEqual({});
  });
});

describe("NavRail badges", () => {
  it("shows each badge over its tile, solid for what waits for you, and says it", () => {
    render(
      <MemoryRouter initialEntries={["/"]}>
        <NavRail
          badges={{
            "/tidy": { text: "56", says: "56 waiting for you", waits: true },
            "/convert": { text: "63%", says: "converting, 63% done", waits: false },
          }}
        />
      </MemoryRouter>,
    );

    const tidy = screen.getByRole("link", { name: "Tidy up, 56 waiting for you" });
    expect(within(tidy).getByText("56").parentElement).toHaveClass("bg-accent");
    const convert = screen.getByRole("link", { name: "Convert, converting, 63% done" });
    expect(within(convert).getByText("63%").parentElement).toHaveClass("bg-accent/18");
    expect(screen.getByRole("link", { name: "History" })).toBeInTheDocument(); // no badge
  });

  it("puts the Library right under Home", () => {
    render(
      <MemoryRouter initialEntries={["/"]}>
        <NavRail />
      </MemoryRouter>,
    );

    const tiles = screen.getAllByRole("link");
    expect(tiles.map((tile) => tile.textContent)).toEqual([
      "Home",
      "Library",
      "Tidy up",
      "Convert",
      "History",
      "Settings",
    ]);
    expect(tiles[1]).toHaveAttribute("href", "/library");
  });
});
