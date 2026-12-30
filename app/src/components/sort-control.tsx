import { Segmented } from "@/components/ui/segmented";
import type { TitleSort } from "@/lib/engine";

const SORTS = [
  { value: "released", label: "Release date" },
  { value: "name", label: "Name" },
  { value: "added", label: "Recently added" },
  { value: "missing", label: "Most missing" },
] as const;

/** How a list of series and films is ordered. Release date, oldest first, is the default on every
 * page that lists them (the owner's choice). A list of films alone has no "Most missing": a film
 * misses no episodes. */
export function SortControl(props: {
  value: TitleSort;
  onChange: (sort: TitleSort) => void;
  episodes?: boolean;
}) {
  const options =
    props.episodes === false ? SORTS.filter((sort) => sort.value !== "missing") : SORTS;
  return (
    <Segmented label="Sort by" value={props.value} options={options} onChange={props.onChange} />
  );
}

/** The order an address asks for (`?sort=name`), when it's one of these. */
export function asSort(value: string | null): TitleSort | null {
  return SORTS.find((each) => each.value === value)?.value ?? null;
}

/** The lists whose order is kept, and whether they show as cards or a list
 * (`components/view-control.tsx`): the Library's shelf, and a collection's films (one order for
 * every collection). */
export type KeptList = "library" | "franchise";

/** The order the owner last picked for a list, kept on this PC so the list opens in it however
 * it's opened, after Maku restarts too; release date till one is picked. */
export function keptSort(list: KeptList): TitleSort {
  try {
    return asSort(localStorage.getItem(`maku.sort.${list}`)) ?? "released";
  } catch {
    return "released"; // storage this window can't use
  }
}

export function keepSort(list: KeptList, sort: TitleSort) {
  try {
    localStorage.setItem(`maku.sort.${list}`, sort);
  } catch {
    // not kept: the list opens by release date next time
  }
}

/** The order in words, under a list's heading: "oldest release first". */
export function sortWords(sort: TitleSort): string {
  switch (sort) {
    case "released":
      return "oldest release first";
    case "name":
      return "by name";
    case "added":
      return "newest added first";
    case "missing":
      return "most missing first";
  }
}
