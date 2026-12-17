import { cleanup, fireEvent, render } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { describe, expect, it } from "vitest";
import { useKeptScroll } from "./kept";

/** A page that scrolls in the shell's `main`, as every page does, showing `view` once `ready`. */
function Page({ view, ready = true }: { view: string; ready?: boolean }) {
  useKeptScroll(view, ready);
  return <p>{ready ? view : "Loading"}</p>;
}

/** The shell's `main`, made anew for every page, as Maku's is. */
function Shell({ children }: { children: React.ReactNode }) {
  return (
    <main key={useLocation().pathname} id="main">
      {children}
    </main>
  );
}

function open(at: string, view: string, ready = true) {
  return render(
    <MemoryRouter initialEntries={[at]}>
      <Shell>
        <Routes>
          <Route path="*" element={<Page view={view} ready={ready} />} />
        </Routes>
      </Shell>
    </MemoryRouter>,
  );
}

function main(): HTMLElement {
  const found = document.getElementById("main");
  if (!found) throw new Error("No main");
  return found;
}

/** Scrolls the page as the owner does. */
function scrollTo(top: number) {
  main().scrollTop = top;
  fireEvent.scroll(main());
}

describe("useKeptScroll", () => {
  it("brings a page back to where it was scrolled when it was left", () => {
    open("/library", "by name");
    scrollTo(640);
    cleanup();

    open("/library", "by name");

    expect(main().scrollTop).toBe(640);
  });

  it("starts at its top when it shows something else, or when it's another page", () => {
    open("/library", "by name");
    scrollTo(640);
    cleanup();

    open("/library", "most missing first");
    expect(main().scrollTop).toBe(0);
    cleanup();
    open("/titles/7", "by name");
    expect(main().scrollTop).toBe(0);
  });

  it("waits till what the page shows has come before putting it back", () => {
    open("/titles/7", "");
    scrollTo(480);
    cleanup();

    const { rerender } = open("/titles/7", "", false);
    expect(main().scrollTop).toBe(0);
    rerender(
      <MemoryRouter initialEntries={["/titles/7"]}>
        <Shell>
          <Routes>
            <Route path="*" element={<Page view="" />} />
          </Routes>
        </Shell>
      </MemoryRouter>,
    );

    expect(main().scrollTop).toBe(480);
  });

  it("goes back to the view shown last, scrolled where it was then", () => {
    const { rerender } = open("/library", "by release");
    scrollTo(300);
    rerender(
      <MemoryRouter initialEntries={["/library"]}>
        <Shell>
          <Routes>
            <Route path="*" element={<Page view="by name" />} />
          </Routes>
        </Shell>
      </MemoryRouter>,
    );
    cleanup();

    open("/library", "by name");

    expect(main().scrollTop).toBe(300);
  });
});
