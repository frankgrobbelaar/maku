import { LayoutGrid, List } from "lucide-react";
import { useState } from "react";
import type { KeptList } from "@/components/sort-control";
import { Segmented } from "@/components/ui/segmented";

/** How a list of series and films shows: as poster cards, or as a list, a row a title. */
export type ShelfView = "cards" | "list";

const VIEWS = [
  { value: "cards", label: "Cards", icon: LayoutGrid },
  { value: "list", label: "List", icon: List },
] as const;

/** Cards or a list, beside a list's order: two icons, the one chosen lit. Cards are what a list
 * opens as till the owner picks the other (the owner asked for the choice wherever cards show). */
export function ViewControl(props: { value: ShelfView; onChange: (view: ShelfView) => void }) {
  return (
    <Segmented label="View as" value={props.value} options={VIEWS} onChange={props.onChange} />
  );
}

/** A list's view as the owner left it, and how to pick the other: picked, it's kept. */
export function useKeptView(list: KeptList): [ShelfView, (view: ShelfView) => void] {
  const [view, setView] = useState(() => keptView(list));
  return [
    view,
    (next) => {
      keepView(list, next);
      setView(next);
    },
  ];
}

/** The view the owner last picked for a list, kept on this PC so the list opens in it next
 * time, after Maku restarts too; cards till a list is picked. The Library's and the collections'
 * pages' are kept apart, as their orders are. */
export function keptView(list: KeptList): ShelfView {
  try {
    return localStorage.getItem(`maku.view.${list}`) === "list" ? "list" : "cards";
  } catch {
    return "cards"; // storage this window can't use
  }
}

export function keepView(list: KeptList, view: ShelfView) {
  try {
    localStorage.setItem(`maku.view.${list}`, view);
  } catch {
    // not kept: the list opens as cards next time
  }
}
