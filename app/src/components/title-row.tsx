import type { ReactNode } from "react";
import { Link } from "react-router";
import { Poster } from "@/components/poster";
import { StatusShape } from "@/components/status";
import { type Amount, franchiseFacts, tagOf, titleFacts } from "@/components/title-card";
import type { EpisodeStateName, FranchiseSummary, TitleSummary } from "@/lib/engine";
import { share } from "@/lib/share";
import { cn } from "@/lib/utils";

/** One row of the shelf as a list: a title on its own, or a collection of several films as one
 * row. */
export function ShelfRow({ franchise }: { franchise: FranchiseSummary }) {
  const [only, ...others] = franchise.titles;
  if (only && others.length === 0) return <TitleRow title={only} />;
  return <FranchiseRow franchise={franchise} />;
}

/** A title as a row: its poster small, its name and what it is, then how much of it is there and
 * where it stands, as its card says them. */
export function TitleRow({ title }: { title: TitleSummary }) {
  return (
    <Row to={`/titles/${title.id}`} poster={title} name={title.name} amount={title}>
      {titleFacts(title)}
    </Row>
  );
}

/** A collection as one row, under its lead's poster. */
function FranchiseRow({ franchise }: { franchise: FranchiseSummary }) {
  const lead = franchise.titles.find((title) => title.id === franchise.id) ?? franchise.titles[0];
  if (!lead) return null;
  return (
    <Row
      to={`/franchises/${franchise.id}`}
      poster={{ ...lead, hasPoster: franchise.hasPoster }}
      name={franchise.name}
      amount={franchise}
    >
      {franchiseFacts(franchise)}
    </Row>
  );
}

function Row(props: {
  to: string;
  poster: TitleSummary;
  name: string;
  amount: Amount;
  children: string;
}) {
  const { amount } = props;
  const tag = tagOf(amount);
  const done = amount.aired > 0 ? share(amount.present, amount.aired) : null;
  return (
    <Link to={props.to} className={ROW}>
      <Poster title={props.poster} size="tiny" className="w-8 shrink-0 rounded-6" />
      <RowWords name={props.name}>{props.children}</RowWords>
      {(done !== null || tag) && (
        <RowEnd>
          {done !== null && (
            <>
              <span className="flex-none whitespace-nowrap font-mono text-12 text-fg-muted">
                {amount.present} of {amount.aired}
                {amount.missing > 0 && ` · ${done}%`}
              </span>
              <span
                aria-hidden="true"
                className="h-1 w-18 flex-none overflow-hidden rounded-2 bg-track"
              >
                <span className="block h-full rounded-2 bg-accent" style={{ width: `${done}%` }} />
              </span>
            </>
          )}
          {tag && (
            <RowTag state={tag.state} tone={amount.missing > 0 ? "strong" : "plain"}>
              {tag.text}
            </RowTag>
          )}
        </RowEnd>
      )}
    </Link>
  );
}

/** What every row of the list is: a line across its panel, lit a little under the pointer. */
export const ROW =
  "flex min-h-15 w-full flex-wrap items-center gap-x-4 gap-y-1.5 rounded-10 px-2.5 py-1.5 transition-colors duration-120 ease-out hover:bg-tint/4";

/** A row's name, and under it what it is; the name of a title the library lacks is fainter. */
export function RowWords(props: { name: string; faint?: boolean; children: string }) {
  return (
    <span className="flex min-w-0 flex-[1_1_220px] flex-col gap-px">
      <span
        className={cn(
          "font-extrabold text-14 leading-snug [overflow-wrap:anywhere]",
          props.faint && "text-fg-muted",
        )}
      >
        {props.name}
      </span>
      <span className="truncate text-12 text-fg-muted">{props.children}</span>
    </span>
  );
}

/** A row's end, at its right: how much is there and where it stands. */
export function RowEnd({ children }: { children: ReactNode }) {
  return (
    <span className="ml-auto flex max-w-full flex-wrap items-center justify-end gap-x-4 gap-y-1.5">
      {children}
    </span>
  );
}

const TONES = {
  /** Something's missing: it stands out. */
  strong: "font-bold text-fg",
  /** Complete, or airing. */
  plain: "font-medium text-fg-muted",
  /** A title the library has no part of. */
  lacking: "font-bold text-fg-muted",
};

/** Where a row's title stands, by its status shape. Each takes the same room, and one without a
 * shape keeps its place, so the words line up down the list. */
export function RowTag(props: {
  state: EpisodeStateName | null;
  tone: keyof typeof TONES;
  children: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex w-28 flex-none items-center gap-1.5 whitespace-nowrap text-12",
        TONES[props.tone],
      )}
    >
      {props.state ? (
        <StatusShape state={props.state} className="size-2 shrink-0" />
      ) : (
        <span aria-hidden="true" className="size-2 shrink-0" />
      )}
      {props.children}
    </span>
  );
}
