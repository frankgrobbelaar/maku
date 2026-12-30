import type { TitleKind } from "@/lib/engine";

/** The words for each kind of title, as every screen says them: TV series, movies and specials. */
const WORDS: Record<TitleKind, { full: string; short: string; one: string; many: string }> = {
  series: { full: "TV series", short: "TV", one: "series", many: "series" },
  movie: { full: "Movie", short: "Movie", one: "movie", many: "movies" },
  special: { full: "Special", short: "Special", one: "special", many: "specials" },
};

/** The order lists group titles in: series, then movies, then specials. */
export const KIND_ORDER: readonly TitleKind[] = ["series", "movie", "special"];

/** A group's heading: "Series", "Movies" or "Specials". */
export function kindHeading(kind: TitleKind): string {
  const many = WORDS[kind].many;
  return many.charAt(0).toUpperCase() + many.slice(1);
}

/** "TV series", "Movie" or "Special"; `short` gives "TV" for a series, where room is tight. */
export function kindWord(kind: TitleKind, short = false): string {
  return short ? WORDS[kind].short : WORDS[kind].full;
}

/** "3 movies", "1 special". */
export function kindCount(kind: TitleKind, count: number): string {
  return `${count.toLocaleString("en-GB")} ${count === 1 ? WORDS[kind].one : WORDS[kind].many}`;
}

/** "1 episode", "291 episodes". */
export function episodeCount(count: number): string {
  return `${count} ${count === 1 ? "episode" : "episodes"}`;
}

/** "1 file", "287 files". */
export function files(count: number): string {
  return `${count.toLocaleString("en-GB")} ${count === 1 ? "file" : "files"}`;
}
