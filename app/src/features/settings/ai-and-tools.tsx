import { ExternalLink } from "lucide-react";
import { EngineProblem } from "@/components/engine-problem";
import { Button } from "@/components/ui/button";
import {
  type Quality,
  SPEECH_MODELS,
  type UsedTool,
  useDownloadTool,
  useHealth,
  useRemoveTool,
  useUsedTools,
} from "@/lib/engine";
import { size } from "@/lib/format";
import { openLink } from "@/lib/links";
import { cn } from "@/lib/utils";
import { Panel } from "./panel";

const QUALITY: Record<Quality, string> = { best: "Best", fast: "Fast" };

const GROUPS = [
  {
    kind: "model",
    title: "AI models",
    note: "They run on this PC, on the graphics card where it can",
  },
  { kind: "tool", title: "Tools", note: "What Maku reads and draws with" },
] as const;

/** Each state in words, with its shape: on this PC solid, downloading pulsing, not yet hollow,
 * failed hatched, and Windows' own a faint hollow. */
const STATES: Record<UsedTool["state"], { words: string; shape: string }> = {
  ready: { words: "On this PC", shape: "status-ready" },
  shipped: { words: "Comes with Maku", shape: "status-ready" },
  missing: { words: "Not downloaded yet", shape: "status-missing" },
  downloading: { words: "Downloading", shape: "status-converting" },
  unpacking: { words: "Unpacking", shape: "status-converting" },
  failed: { words: "Didn't download", shape: "status-broken" },
  windows: { words: "Part of Windows", shape: "status-missing opacity-45" },
};

const here = (tool: UsedTool) => tool.state === "ready" || tool.state === "shipped";
const waiting = (tool: UsedTool) => tool.source === "download" && !here(tool);

/**
 * Settings > AI and tools: everything Maku uses, the AI models and the tools, what each is for,
 * who makes it, its official page, and whether it's on this PC. What isn't can come down now;
 * a model fetched when asked can come off again, to free its room, and comes down again when
 * it's next needed.
 */
export function AiAndTools() {
  const tools = useUsedTools();
  const health = useHealth();
  const download = useDownloadTool();
  const remove = useRemoveTool();
  const found = tools.data;
  const problem = download.error ?? remove.error;
  if (!found) return <EngineProblem queries={[tools]} />;
  const on = found.filter(here);
  const off = found.filter(waiting);
  const folder = health.data ? `${health.data.dataDir}\\tools` : null;
  return (
    <>
      <Panel
        title="What Maku uses"
        note="The AI models and tools Maku needs, and what each is for. Each comes down the first time something needs it, is checked against the list Maku ships with, and runs on this PC: nothing you watch leaves it."
      >
        <dl className="grid grid-cols-[repeat(auto-fit,minmax(200px,1fr))] gap-2.5">
          <Tile label="On this PC" shape="status-ready">
            <dd className="font-extrabold text-22 leading-tight">
              {on.length} {on.length === 1 ? "model or tool" : "models and tools"}
            </dd>
            <dd className="font-mono text-12 text-fg-muted">
              {size(on.reduce((sum, tool) => sum + tool.size, 0))} in all
            </dd>
          </Tile>
          <Tile label="Not downloaded yet" shape="status-missing">
            <dd className="font-extrabold text-22 leading-tight">{off.length}</dd>
            <dd className="font-mono text-12 text-fg-muted">
              {off.length > 0
                ? `${size(off.reduce((sum, tool) => sum + tool.size, 0))}, when first needed`
                : "Everything is here"}
            </dd>
          </Tile>
          <Tile label="Kept in">
            <dd className="font-mono text-12 text-fg-soft [overflow-wrap:anywhere]">{folder}</dd>
            <dd className="text-12 text-fg-muted">Moves with the data folder</dd>
          </Tile>
        </dl>
        {problem && (
          <p role="alert" className="text-13 text-broken-fg">
            {problem.message}
          </p>
        )}
      </Panel>
      {GROUPS.map((group) => (
        <Panel key={group.kind} title={group.title} note={group.note}>
          <ul className="-mt-1 flex flex-col">
            {found
              .filter((tool) => tool.kind === group.kind)
              .map((tool) => (
                <Row
                  key={tool.id}
                  tool={tool}
                  busy={download.isPending || remove.isPending}
                  onDownload={() => download.mutate({ path: `/tools/${tool.id}/download` })}
                  onRemove={() => remove.mutate({ path: `/tools/${tool.id}` })}
                />
              ))}
          </ul>
        </Panel>
      ))}
    </>
  );
}

function Tile(props: { label: string; shape?: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1 rounded-16 bg-tint/4 px-4 py-3.5">
      <dt className="inline-flex items-center gap-2 font-bold text-13">
        {props.shape && (
          <span aria-hidden="true" className={cn("size-2.5 rounded-3", props.shape)} />
        )}
        {props.label}
      </dt>
      {props.children}
    </div>
  );
}

function Row(props: {
  tool: UsedTool;
  busy: boolean;
  onDownload: () => void;
  onRemove: () => void;
}) {
  const { tool } = props;
  const state = STATES[tool.state];
  const percent = tool.size ? Math.round((tool.done / tool.size) * 100) : 0;
  const words = tool.state === "downloading" ? `${state.words} · ${percent}%` : state.words;
  return (
    <li className="flex flex-wrap items-start gap-x-4 gap-y-3 border-rule border-t py-3.5">
      <div className="flex min-w-0 flex-[1_1_380px] flex-col gap-0.75">
        <span className="flex flex-wrap items-baseline gap-2">
          <span className="font-extrabold text-15">{tool.name}</span>
          {tool.version !== "current" && (
            <span className="font-mono text-12 text-fg-faint">{tool.version}</span>
          )}
        </span>
        <p className="max-w-[62ch] text-13 text-fg-soft leading-normal">{tool.purpose}</p>
        <span className="text-12 text-fg-muted">
          {[whenWords(tool), tool.maker, tool.licence].filter(Boolean).join(" · ")}
        </span>
        <button
          type="button"
          aria-label={`Official page of ${tool.name}`}
          title={tool.home}
          onClick={() => void openLink(tool.home)}
          className="press inline-flex cursor-pointer items-center gap-1.5 self-start font-bold text-12 text-accent-fg hover:text-accent-fg-hover"
        >
          Official page
          <ExternalLink size={12} aria-hidden="true" />
        </button>
        {tool.state === "failed" && tool.problem && (
          <p role="alert" className="text-12 text-broken-fg">
            {tool.problem}
          </p>
        )}
      </div>
      <div className="flex min-w-42 flex-col items-end gap-1.5">
        <span
          className={cn(
            "inline-flex items-center gap-2 font-bold text-13",
            here(tool) || tool.state === "downloading" ? "text-fg" : "text-fg-muted",
          )}
        >
          <span aria-hidden="true" className={cn("size-2.5 rounded-3", state.shape)} />
          {words}
        </span>
        {tool.size > 0 && (
          <span className="font-mono text-12 text-fg-muted">{size(tool.size)}</span>
        )}
        {(tool.state === "downloading" || tool.state === "unpacking") && (
          <div
            role="progressbar"
            aria-label={`Downloading ${tool.name}`}
            aria-valuenow={percent}
            aria-valuemin={0}
            aria-valuemax={100}
            className="h-1 w-35 overflow-hidden rounded-full bg-track"
          >
            <div
              className="h-full bg-accent transition-[width] duration-320 ease-cinema"
              style={{ width: `${percent}%` }}
            />
          </div>
        )}
        {(tool.state === "missing" || tool.state === "failed") && (
          <Button size="sm" disabled={props.busy} onClick={props.onDownload}>
            {tool.state === "missing" ? "Download" : "Try again"}
          </Button>
        )}
        {tool.removable && (
          <Button
            size="sm"
            variant="ghost"
            disabled={props.busy}
            onClick={props.onRemove}
            className="px-2.5 text-12"
          >
            Remove from this PC
          </Button>
        )}
      </div>
    </li>
  );
}

/** When it comes, or came: with Maku, with Windows, on first run, or when first needed. */
function whenWords(tool: UsedTool): string {
  if (tool.source === "shipped") return "Comes with Maku";
  if (tool.source === "windows") return "Part of Windows";
  if (tool.when === "setup") {
    return tool.state === "ready"
      ? "Came down the first time Maku started"
      : "Comes down the first time Maku starts";
  }
  const quality = (Object.keys(SPEECH_MODELS) as Quality[]).find(
    (each) => SPEECH_MODELS[each] === tool.id,
  );
  return quality
    ? `Comes down the first time you make subtitles at ${QUALITY[quality]}`
    : "Comes down the first time it's needed";
}
