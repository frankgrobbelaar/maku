import { useEffect, useLayoutEffect, useRef } from "react";
import { useLocation } from "react-router";

/**
 * Where the owner was, kept while Maku is open: how far a page was scrolled, how far a list in it
 * was, what was picked on it (a title's season), and the page of the Library's that was open
 * last. Going back to a page, by Back, its breadcrumb or the nav rail, finds it as it was left.
 * Maku forgets it all when it closes; the order a list was put in is kept for good (`keptSort` in
 * `components/sort-control.tsx`).
 */
const pages = new Map<string, { view: string; top: number }>();
const lists = new Map<string, number>();
const picks = new Map<string, string>();
let libraryPlace: string | null = null;

/** The page of the Library's the owner was on last while Maku is open, as its address with its
 * search ("/titles/7?q=fog"), or null while none was opened: the nav rail's Library tile leads
 * back to it from another place. */
export function keptLibraryPlace(): string | null {
  return libraryPlace;
}

export function keepLibraryPlace(place: string) {
  libraryPlace = place;
}

/** What was picked on a page last time while Maku is open (a title's season), or null. */
export function keptPick(key: string): string | null {
  return picks.get(key) ?? null;
}

export function keepPick(key: string, value: string) {
  picks.set(key, value);
}

/** How far a list was scrolled when it was last left while Maku is open, or null. */
export function keptListTop(key: string): number | null {
  return lists.get(key) ?? null;
}

export function keepListTop(key: string, top: number) {
  lists.set(key, top);
}

/** Forgets every place kept, as Maku does when it closes: each test starts that way. */
export function forgetPlaces() {
  pages.clear();
  lists.clear();
  picks.clear();
  libraryPlace = null;
}

/** What the owner does that takes over from putting the page back. */
const TAKING_OVER = ["wheel", "pointerdown", "touchstart"] as const;
/** How long the page is held at its place while what it shows comes in. */
const HOLDING_MS = 1500;

/**
 * Brings the page back to where it was scrolled when it was last left, once `ready` (what it
 * shows has come), if it shows the same `view` (its order and search, say): opened to show
 * something else, it starts at its top. A panel that comes a moment later doesn't move it off its
 * place: it's put back as the page grows, for a second and a half or till the owner scrolls. Then
 * where it's scrolled is noted as it goes. The page scrolls in the shell's `main`.
 */
export function useKeptScroll(view: string, ready: boolean) {
  const { pathname } = useLocation();
  // Put back (or nothing to put back): from then on, where it's scrolled is noted.
  const settled = useRef(false);
  const holding = useRef(false);
  const shown = useRef(view);
  shown.current = view;

  useLayoutEffect(() => {
    if (!ready || settled.current) return;
    settled.current = true;
    const main = document.getElementById("main");
    const left = pages.get(pathname);
    if (!main || !left || left.view !== view || left.top <= 0) return;
    holding.current = true;
    return holdAt(main, left.top, () => {
      holding.current = false;
      // Left while held: the place stays as it was kept.
      if (main.isConnected) pages.set(pathname, { view: shown.current, top: main.scrollTop });
    });
  }, [ready, view, pathname]);

  useEffect(() => {
    const main = document.getElementById("main");
    if (!main) return;
    const note = () => {
      if (settled.current && !holding.current) {
        pages.set(pathname, { view: shown.current, top: main.scrollTop });
      }
    };
    main.addEventListener("scroll", note, { passive: true });
    return () => main.removeEventListener("scroll", note);
  }, [pathname]);

  // Another order or search is noted at once, so going back finds the page showing it.
  useEffect(() => {
    const main = document.getElementById("main");
    if (main && settled.current && !holding.current) {
      pages.set(pathname, { view, top: main.scrollTop });
    }
  }, [view, pathname]);
}

/** Scrolls `main` to `top` and keeps it there as the page grows, till the owner scrolls or the
 * time is up; `done` once it lets go. Returns how to let go sooner. */
function holdAt(main: HTMLElement, top: number, done: () => void): () => void {
  main.scrollTop = top;
  let height = main.scrollHeight;
  let frame = 0;
  let over = false;
  const until = performance.now() + HOLDING_MS;
  const stop = () => {
    if (over) return;
    over = true;
    cancelAnimationFrame(frame);
    for (const event of TAKING_OVER) main.removeEventListener(event, stop);
    window.removeEventListener("keydown", stop);
    done();
  };
  const step = () => {
    if (main.scrollHeight !== height) {
      height = main.scrollHeight;
      main.scrollTop = top;
    }
    if (performance.now() < until) frame = requestAnimationFrame(step);
    else stop();
  };
  for (const event of TAKING_OVER) main.addEventListener(event, stop, { passive: true });
  window.addEventListener("keydown", stop);
  frame = requestAnimationFrame(step);
  return stop;
}
