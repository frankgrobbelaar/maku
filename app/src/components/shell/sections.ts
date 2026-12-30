import {
  Clock,
  House,
  Layers,
  LibraryBig,
  ListChecks,
  type LucideIcon,
  SlidersHorizontal,
} from "lucide-react";

export interface Section {
  path: string;
  label: string;
  icon: LucideIcon;
}

/** The six places in Maku, in nav rail order. */
export const sections: Section[] = [
  { path: "/", label: "Home", icon: House },
  { path: "/library", label: "Library", icon: LibraryBig },
  { path: "/tidy", label: "Tidy up", icon: ListChecks },
  { path: "/convert", label: "Convert", icon: Layers },
  { path: "/history", label: "History", icon: Clock },
  { path: "/settings", label: "Settings", icon: SlidersHorizontal },
];

/**
 * The section a page sits in, whose tile stays lit while it's open, as its breadcrumb says: a
 * title, a collection (`/franchises`, as the engine calls one) and what's asked of one of them (its
 * match changed, or one of its videos', its subtitles made) are the Library's; the scan, and
 * subtitles for the whole library, Home's, where they're started from; and a file to match is
 * Tidy up's, as is a video whose match is changed from there.
 */
export function sectionOf(pathname: string, search: string): string {
  const [, first = ""] = pathname.split("/");
  const asked = new URLSearchParams(search);
  const forTitle = asked.has("title");
  const ofLibrary = forTitle || (asked.has("file") && asked.get("from") !== "tidy");
  if (first === "match") return ofLibrary ? "/library" : "/tidy";
  if (first === "subtitles") return forTitle ? "/library" : "/";
  if (LIBRARY_PAGES.includes(first)) return "/library";
  return ["", "scan"].includes(first) ? "/" : `/${first}`;
}

const LIBRARY_PAGES = ["library", "franchises", "titles"];

/** Whether an address is one of the Library's own pages: the shelf, a collection or a title.
 * What's asked of a title (its match, its subtitles) lights the Library's tile too, but is a
 * thing to do, not a place to come back to. */
export function isLibraryPage(pathname: string): boolean {
  return LIBRARY_PAGES.includes(pathname.split("/")[1] ?? "");
}
