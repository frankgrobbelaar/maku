import { type ReactNode, useId } from "react";
import { sortWords } from "@/components/sort-control";
import { shelfKind } from "@/components/title-card";
import type { ShelfView } from "@/components/view-control";
import type { FranchiseSummary, TitleKind, TitleSort } from "@/lib/engine";
import { KIND_ORDER, kindHeading } from "@/lib/kinds";

/** One type's share of a list, in the list's order. */
export interface Group<T> {
  key: string;
  heading: string;
  items: T[];
  /** What comes first under its heading, before its cards or rows: the Library's Coming up, in
   * its series. */
  lead?: ReactNode;
}

/** What a list is told to show its titles with: which view, and each title as a card and as a
 * row. */
interface Shown<T> {
  view: ShelfView;
  keyOf: (item: T) => string | number;
  card: (item: T) => ReactNode;
  row: (item: T) => ReactNode;
}

/** Whether a list in this order is grouped by type. "Recently added" and "Most missing" look
 * across every type, so they list everything together. */
export function groupsByType(sort: TitleSort): boolean {
  return sort === "released" || sort === "name";
}

/** The order in words, under a list's heading: "by type, oldest release first"; for a list of
 * one type (a collection's films), where no grouping shows, "oldest release first". */
export function orderWords(sort: TitleSort, oneType = false): string {
  if (!groupsByType(sort) || oneType) return sortWords(sort);
  return sort === "name" ? "by type, then name" : `by type, ${sortWords(sort)}`;
}

/** A whole list as one group, for the orders that look across every type. */
export function together<T>(items: T[]): Group<T>[] {
  return [{ key: "all", heading: "", items }];
}

/** Titles by type: series, then movies, each in the order the titles came. */
export function byKind<T extends { kind: TitleKind }>(titles: T[]): Group<T>[] {
  return KIND_ORDER.map((kind) => ({
    key: kind,
    heading: kindHeading(kind),
    items: titles.filter((title) => title.kind === kind),
  })).filter((group) => group.items.length > 0);
}

/** The shelf by type, as its cards show each: collections of films first, then series and films
 * on their own. */
export function shelfByKind(franchises: FranchiseSummary[]): Group<FranchiseSummary>[] {
  return (["franchise", ...KIND_ORDER] as const)
    .map((kind) => ({
      key: kind,
      heading: kind === "franchise" ? "Collections" : kindHeading(kind),
      items: franchises.filter((franchise) => shelfKind(franchise) === kind),
    }))
    .filter((group) => group.items.length > 0);
}

/** A list's titles as poster cards in a grid, or as rows in a panel, whichever the owner picked;
 * in groups, each under its type's heading, unless there's only one. */
export function TitleGroups<T>(props: Shown<T> & { groups: Group<T>[] }) {
  const { groups, ...shown } = props;
  const [only, ...more] = groups;
  if (only && more.length === 0) {
    return (
      <div className="flex flex-col gap-3">
        {only.lead}
        <Items items={only.items} {...shown} />
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-7">
      {groups.map((group) => (
        <Section key={group.key} group={group} {...shown} />
      ))}
    </div>
  );
}

function Section<T>(props: Shown<T> & { group: Group<T> }) {
  const { group, ...shown } = props;
  const id = useId();
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <h3 id={id} className="flex items-baseline gap-2 font-extrabold text-16">
        {group.heading}{" "}
        <span className="font-medium font-mono text-12 text-fg-muted">{group.items.length}</span>
      </h3>
      {group.lead}
      <Items items={group.items} {...shown} />
    </section>
  );
}

/** Cards or rows: each its own list, so the one picked fades in as it takes the other's place. */
function Items<T>(props: Shown<T> & { items: T[] }) {
  return props.view === "list" ? <Rows {...props} /> : <Cards {...props} />;
}

function Cards<T>(props: Shown<T> & { items: T[] }) {
  return (
    <ul className="grid animate-fade-in grid-cols-[repeat(auto-fill,minmax(150px,1fr))] gap-x-4.5 gap-y-5">
      {props.items.map((item) => (
        <li key={props.keyOf(item)}>{props.card(item)}</li>
      ))}
    </ul>
  );
}

/** Rows in one panel, a line between them. */
function Rows<T>(props: Shown<T> & { items: T[] }) {
  return (
    <ul className="flex animate-fade-in flex-col rounded-20 border border-edge bg-glass px-2 py-1.5 shadow-panel">
      {props.items.map((item) => (
        <li key={props.keyOf(item)} className="border-rule border-b last:border-b-0">
          {props.row(item)}
        </li>
      ))}
    </ul>
  );
}
