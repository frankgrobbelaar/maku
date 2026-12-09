import { Plus, Trash2 } from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogFooter,
  DialogHeader,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { type TitleLink, useSaveLinks } from "@/lib/engine";
import { siteOf, webAddress } from "@/lib/links";
import { cn } from "@/lib/utils";

/** Links a title keeps, at most, as the engine keeps them (maku/core/links.py). */
const MOST = 20;

const NOT_AN_ADDRESS = "Use a web address, such as imdb.com or https://example.com/page";

interface Row {
  key: number;
  name: string;
  url: string;
}

/**
 * The links the owner keeps with a title, to change: each a name and a web address, in their
 * order. An address without its scheme is taken to be https ("imdb.com/title"); a row left empty
 * goes, and a link without a name is called by its site. One that isn't a web address stops the
 * save and says so under it, what was typed kept.
 */
export function LinksDialog(props: {
  titleId: number;
  title: string;
  links: TitleLink[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Dialog open={props.open} onOpenChange={props.onOpenChange}>
      {props.open && (
        <DialogContent>
          <DialogHeader
            title="Links"
            description={`${props.title} · its pages elsewhere, opened in your browser`}
          />
          <Rows {...props} />
        </DialogContent>
      )}
    </Dialog>
  );
}

function Rows(props: {
  titleId: number;
  links: TitleLink[];
  onOpenChange: (open: boolean) => void;
}) {
  const save = useSaveLinks();
  const [rows, setRows] = useState<Row[]>(() =>
    props.links.length > 0
      ? props.links.map((link, at) => ({ key: at, name: link.name, url: link.url }))
      : [{ key: 0, name: "", url: "" }],
  );
  const [next, setNext] = useState(rows.length);
  const [added, setAdded] = useState<number | null>(null);
  const [wrong, setWrong] = useState<Set<number>>(new Set());
  const names = useRef(new Map<number, HTMLInputElement>());

  // A row just added takes the focus, ready for its name.
  useEffect(() => {
    if (added !== null) names.current.get(added)?.focus();
  }, [added]);

  function change(key: number, field: "name" | "url", value: string) {
    setRows(rows.map((row) => (row.key === key ? { ...row, [field]: value } : row)));
    if (field === "url" && wrong.has(key)) setWrong(new Set([...wrong].filter((at) => at !== key)));
  }

  function add() {
    setRows([...rows, { key: next, name: "", url: "" }]);
    setAdded(next);
    setNext(next + 1);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const kept: { name: string; url: string }[] = [];
    const refused = new Set<number>();
    for (const row of rows) {
      const name = row.name.trim();
      if (!name && !row.url.trim()) continue; // an empty row goes
      const url = webAddress(row.url);
      if (url) kept.push({ name, url });
      else refused.add(row.key);
    }
    setWrong(refused);
    if (refused.size > 0) return;
    save.mutate(
      { path: `/titles/${props.titleId}/links`, body: { links: kept } },
      { onSuccess: () => props.onOpenChange(false) },
    );
  }

  return (
    <form onSubmit={submit} noValidate className="flex min-h-0 flex-1 flex-col">
      <DialogBody className="gap-2.5">
        {rows.length > 0 && (
          <div
            aria-hidden="true"
            className="grid grid-cols-[180px_minmax(0,1fr)_36px] gap-2.5 px-1 font-bold text-12 text-fg-muted"
          >
            <span>Name</span>
            <span>Address</span>
          </div>
        )}
        {rows.map((row, at) => {
          const site = siteOf(webAddress(row.url) ?? "");
          const refused = wrong.has(row.key);
          const errorId = `link-${row.key}-problem`;
          return (
            <div key={row.key} className="flex flex-col gap-1">
              <div className="grid grid-cols-[180px_minmax(0,1fr)_36px] items-center gap-2.5">
                <Input
                  aria-label={`Name of link ${at + 1}`}
                  value={row.name}
                  placeholder={site || "Name"}
                  maxLength={80}
                  ref={(element) => {
                    if (element) names.current.set(row.key, element);
                    else names.current.delete(row.key);
                  }}
                  onChange={(event) => change(row.key, "name", event.target.value)}
                />
                <Input
                  type="url"
                  aria-label={`Address of link ${at + 1}`}
                  aria-invalid={refused || undefined}
                  aria-describedby={refused ? errorId : undefined}
                  value={row.url}
                  placeholder="https://"
                  spellCheck={false}
                  className={cn(refused && "border-broken-fg hover:border-broken-fg")}
                  onChange={(event) => change(row.key, "url", event.target.value)}
                />
                <button
                  type="button"
                  aria-label={`Remove ${row.name.trim() || site || "this link"}`}
                  onClick={() => setRows(rows.filter((each) => each.key !== row.key))}
                  className="press inline-flex size-9 cursor-pointer items-center justify-center rounded-full text-fg-muted hover:bg-tint/8 hover:text-fg"
                >
                  <Trash2 size={16} aria-hidden="true" />
                </button>
              </div>
              {refused && (
                <p id={errorId} role="alert" className="pl-[190px] text-12 text-broken-fg">
                  {NOT_AN_ADDRESS}
                </p>
              )}
            </div>
          );
        })}
        <Button
          type="button"
          size="sm"
          variant="ghost"
          disabled={rows.length >= MOST}
          onClick={add}
          className="self-start px-2 text-accent-fg"
        >
          <Plus size={14} aria-hidden="true" />
          Add a link
        </Button>
        {save.error && (
          <p role="alert" className="text-13 text-broken-fg">
            {save.error.message}
          </p>
        )}
      </DialogBody>
      <DialogFooter>
        <span className="pl-2 text-12 text-fg-faint">Maku never opens a link by itself.</span>
        <div className="flex gap-2.5">
          <Button type="button" onClick={() => props.onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={save.isPending}>
            Save links
          </Button>
        </div>
      </DialogFooter>
    </form>
  );
}
