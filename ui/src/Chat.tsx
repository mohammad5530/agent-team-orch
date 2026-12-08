import { useEffect, useMemo, useRef, useState } from "react";
import { AiAnswer } from "@/components/ui/knowns/ai-answer/ai-answer";
import { Badge } from "@/components/ui/knowns/badge";
import { CodeBlock } from "@/components/ui/knowns/code-block/code-block";
import { Dialog } from "@/components/ui/knowns/dialog";
import { SegmentedControl } from "@/components/ui/knowns/segmented-control";
import { ThinkingState } from "@/components/ui/knowns/thinking-state/thinking-state";
import { modelIcon } from "@/lib/knowns/icons/model-icons";
import type { Actor, Span } from "@/lib/knowns/types";
import { cn } from "@/lib/knowns/utils";
import { ChatHistoryStart, FullChatItem, useChatScroll, type useChatHistory } from "./chat-history";
import { ChatToolGroup } from "./ChatToolGroup";
import { artifactUrl, clock, fileUrl, prettyCommand, span, usageText, type AgentSummary, type Backend, type Entry, type Turn, type TurnMessage } from "./api";
import { AnswerBox } from "./Controls";
import type { TeamScope } from "./kit";

/* ── Who is who ───────────────────────────────────────────────────────── */

export const backendName = (a: { backend: Backend | string }) => (a.backend === "codex" ? "Codex" : a.backend === "antigravity" ? "Antigravity" : "Claude Code");

const MARK: Record<string, string> = { codex: "openai codex", claude: "claude", antigravity: "antigravity" };

/** The maker's mark of a CLI, as a bare glyph. */
export const backendIcon = (backend: Backend | string) => modelIcon(MARK[backend] ?? "claude");

/** "gpt-6.2-astra · high thinking", or just the model where the CLI has no thinking level. */
export const modelLine = (a: { model?: string; effort?: string | null }) => [a.model, a.effort ? `${a.effort} thinking` : ""].filter(Boolean).join(" · ");

const SIZES = { sm: "size-6 p-1", md: "size-7 p-[5px]", lg: "size-9 p-[7px]" } as const;

/** The maker's mark of the CLI an agent runs on. */
export function AgentLogo({ backend, size = "md", className }: { backend: Backend | string; size?: keyof typeof SIZES; className?: string }) {
  return (
    <span role="img" aria-label={backend === "codex" ? "OpenAI Codex" : backend === "antigravity" ? "Google Antigravity" : "Claude"} className={cn("grid flex-none place-items-center rounded-full border border-border bg-card", SIZES[size], className)}>
      {backendIcon(backend)}
    </span>
  );
}

/** What the chat needs to know about the project around one agent. */
export type ChatScope = TeamScope;

/* ── Pictures ─────────────────────────────────────────────────────────── */

const baseName = (p: string) => p.split(/[\\/]/).pop() ?? p;

const Arrow = ({ dir }: { dir: "left" | "right" }) => (
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden className="size-4">
    <path d={dir === "left" ? "M10 3.5L5.5 8l4.5 4.5" : "M6 3.5L10.5 8 6 12.5"} />
  </svg>
);

/**
 * The pictures of a message or of a run of work: a row of thumbnails, as Claude's own apps show them.
 * A click opens a viewer that steps through the row with the arrow buttons or keys.
 */
function Pictures({ paths, scope, agent, align = "start" }: { paths?: string[]; scope: ChatScope; agent: string; align?: "start" | "end" }) {
  const [open, setOpen] = useState<number | null>(null);
  const [broken, setBroken] = useState<string[]>([]);
  const shown = [...new Set(paths ?? [])].filter((p) => !broken.includes(p));
  const count = shown.length;
  const at = open === null ? null : Math.min(open, count - 1);
  const cur = at === null ? null : shown[at];
  const step = (by: number) => setOpen((i) => (i === null ? i : (i + by + count) % count));
  useEffect(() => {
    if (at === null || count < 2) return;
    const key = (e: KeyboardEvent) => {
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        e.preventDefault();
        step(e.key === "ArrowLeft" ? -1 : 1);
      }
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [at, count]);
  if (!count) return null;
  return (
    <>
      <ul aria-label={`${count} picture${count === 1 ? "" : "s"}`} className={cn("m-0 flex list-none flex-wrap gap-2 p-0", align === "end" && "justify-end")}>
        {shown.map((p, i) => (
          <li key={p}>
            <button
              type="button"
              onClick={() => setOpen(i)}
              title={`${baseName(p)}\n${p}`}
              aria-label={`Open ${baseName(p)}`}
              className={cn(
                "group relative block cursor-zoom-in overflow-hidden rounded-xl border border-border bg-muted/40 transition-[box-shadow,border-color] hover:border-foreground/25 hover:shadow-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foreground",
                count === 1 ? "h-40 max-w-80" : "size-24",
              )}
            >
              <img src={fileUrl(scope.project, agent, p)} alt={baseName(p)} loading="lazy" decoding="async" onError={() => setBroken((b) => [...b, p])} className={cn("block", count === 1 ? "h-full w-auto max-w-80 object-contain" : "size-full object-cover")} />
              <span className="pointer-events-none absolute inset-x-0 bottom-0 truncate bg-gradient-to-t from-black/70 to-transparent px-2 pb-1 pt-4 text-left font-mono text-[10.5px] text-white opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100">
                {baseName(p)}
              </span>
            </button>
          </li>
        ))}
      </ul>
      <Dialog
        open={cur !== null}
        onOpenChange={(v) => !v && setOpen(null)}
        title={cur ? baseName(cur) : ""}
        description={cur ? (count > 1 ? `${at! + 1} of ${count} · ${cur}` : cur) : undefined}
        size="lg"
        className="max-w-[min(96vw,1320px)]"
        bodyClassName="p-0"
      >
        {cur && (
          <div className="flex flex-col">
            <div className="relative bg-muted/40">
              <a href={fileUrl(scope.project, agent, cur)} target="_blank" rel="noreferrer" title="Open the picture in a new tab" className="block">
                <img key={cur} src={fileUrl(scope.project, agent, cur)} alt={baseName(cur)} className="mx-auto block max-h-[72vh] min-h-[min(46vh,400px)] max-w-full object-contain" />
              </a>
              {count > 1 && (
                <>
                  <button type="button" onClick={() => step(-1)} aria-label="Previous picture" className="absolute left-3 top-1/2 grid size-9 -translate-y-1/2 cursor-pointer place-items-center rounded-full border border-border bg-background/90 text-foreground shadow-sm backdrop-blur hover:bg-background">
                    <Arrow dir="left" />
                  </button>
                  <button type="button" onClick={() => step(1)} aria-label="Next picture" className="absolute right-3 top-1/2 grid size-9 -translate-y-1/2 cursor-pointer place-items-center rounded-full border border-border bg-background/90 text-foreground shadow-sm backdrop-blur hover:bg-background">
                    <Arrow dir="right" />
                  </button>
                </>
              )}
            </div>
            {count > 1 && (
              <div className="kn-scroll flex gap-1.5 overflow-x-auto border-t border-border px-4 py-2.5">
                {shown.map((p, i) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => setOpen(i)}
                    aria-label={`Show ${baseName(p)}`}
                    aria-current={i === at || undefined}
                    className={cn("size-14 flex-none cursor-pointer overflow-hidden rounded-lg border-2 transition-opacity", i === at ? "border-foreground" : "border-transparent opacity-60 hover:opacity-100")}
                  >
                    <img src={fileUrl(scope.project, agent, p)} alt="" loading="lazy" className="size-full object-cover" />
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </Dialog>
    </>
  );
}

/* ── Text ─────────────────────────────────────────────────────────────── */

/** Agents write Markdown; AiAnswer reads paragraphs, lists, bold and code. Bring the rest down to that. */
function tidy(text: string): string {
  return text
    .replace(/!?\[([^\]\n]+)\]\(<[^>\n]*>\)/g, "`$1`")
    .replace(/!?\[([^\]\n]+)\]\((?!https?:)[^)\n]*\)/g, "`$1`")
    .replace(/^#{1,6}\s+(.+)$/gm, "**$1**")
    .replace(/^(\*\*[^*\n]+\*\*)\s*$/gm, "\n$1\n")
    .replace(/^\s*\d+\.\s+/gm, "- ");
}

type Part = { code?: string; lang?: string; prose?: string; table?: string[][] };

const cells = (line: string) => line.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map((c) => c.trim());

/** Markdown tables inside a stretch of prose, pulled out as rows. */
function withTables(prose: string): Part[] {
  const out: Part[] = [];
  let buf: string[] = [];
  const lines = prose.split("\n");
  const row = (l?: string) => !!l && /^\s*\|.*\|\s*$/.test(l);
  for (let i = 0; i < lines.length; i++) {
    if (row(lines[i]) && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1] ?? "")) {
      if (buf.join("\n").trim()) out.push({ prose: buf.join("\n") });
      buf = [];
      const rows = [cells(lines[i])];
      i += 2;
      while (row(lines[i])) rows.push(cells(lines[i++]));
      i--;
      out.push({ table: rows });
    } else buf.push(lines[i]);
  }
  if (buf.join("\n").trim()) out.push({ prose: buf.join("\n") });
  return out;
}

/** Prose, tables and fenced code, in order. */
function parts(text: string): Part[] {
  const out: Part[] = [];
  const re = /```([\w+-]*)[^\n]*\n([\s\S]*?)(?:```|$)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(...withTables(text.slice(last, m.index)));
    out.push({ code: m[2], lang: m[1] || undefined });
    last = re.lastIndex;
  }
  if (last < text.length) out.push(...withTables(text.slice(last)));
  return out.filter((p) => p.table || (p.code ?? p.prose ?? "").trim());
}

/** A table cell: `code` and **bold**, nothing else. */
function Cell({ text }: { text: string }) {
  return (
    <>
      {text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g).map((s, i) =>
        s.startsWith("`") ? (
          <code key={i} className="rounded bg-muted px-1 py-px font-mono text-[11.5px]">{s.slice(1, -1)}</code>
        ) : s.startsWith("**") ? (
          <span key={i} className="font-semibold">{s.slice(2, -2)}</span>
        ) : (
          s
        ),
      )}
    </>
  );
}

function Table({ rows }: { rows: string[][] }) {
  const [head, ...body] = rows;
  return (
    <div className="overflow-x-auto rounded-xl border border-border">
      <table className={cn("w-full border-collapse text-left text-[12.5px] leading-relaxed", head.length > 3 && "min-w-[1080px]")}>
        <thead>
          <tr className="bg-muted/40">
            {head.map((h, i) => (
              <th key={i} scope="col" className="border-b border-border px-3 py-2 align-bottom font-medium text-muted-foreground"><Cell text={h} /></th>
            ))}
          </tr>
        </thead>
        <tbody>
          {body.map((r, i) => (
            <tr key={i} className="border-b border-border last:border-b-0">
              {r.map((c, j) => (
                <td key={j} className={cn("px-3 py-2 align-top", j === 0 && "min-w-44")}><Cell text={c} /></td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/**
 * What an agent said. `quiet` drops the copy row (for the short lines it says while it works).
 * Text that has only just arrived is written out word by word; text still streaming keeps its caret.
 */
export function Prose({ text, ts, quiet, streaming }: { text: string; ts: number; quiet?: boolean; streaming?: boolean }) {
  const fresh = useRef(Date.now() / 1000 - ts < 5).current;
  const ps = parts(text);
  return (
    <div className="flex min-w-0 flex-col gap-3">
      {ps.map((p, i) =>
        p.table ? (
          <Table key={i} rows={p.table} />
        ) : p.code !== undefined ? (
          <CodeBlock key={i} code={p.code} language={p.lang} collapseAfter={18} />
        ) : (
          <AiAnswer
            key={i}
            card={false}
            reveal={fresh || !!streaming}
            wordsPerSecond={70}
            status={streaming && i === ps.length - 1 ? "streaming" : "done"}
            text={tidy(p.prose ?? "")}
            className={quiet || streaming ? "[&>div:last-child]:hidden" : undefined}
          />
        ),
      )}
    </div>
  );
}

/* ── Messages that arrive in the thread ───────────────────────────────── */

/** A design, prototype or document handed over with a message: a chip that opens it. */
function Artifacts({ list, scope }: { list: NonNullable<TurnMessage["artifacts"]>; scope: ChatScope }) {
  const [open, setOpen] = useState<number | null>(null);
  const [how, setHow] = useState("picture");
  const [loaded, setLoaded] = useState(false);
  const a = open === null ? null : list[open];
  const page = !!a?.entry && /\.html?$/i.test(a.entry);
  const live = page && (how === "live" || !a?.preview);
  return (
    <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-border pt-2.5">
      <span className="text-[11.5px] text-muted-foreground">Artifacts handed over:</span>
      {list.map((x, i) => (
        <Badge key={x.id} size="sm" tone="accent" onClick={() => setOpen(i)} title={`Open ${x.title ?? x.id}`}>
          {x.title ?? x.id} · {x.count ?? 1} file{x.count === 1 ? "" : "s"}
        </Badge>
      ))}
      {a && (
        <Dialog open onOpenChange={(v) => !v && setOpen(null)} title={a.title ?? a.id} description={`Artifact ${a.id} · opens with ${a.entry}`} size="lg" className="max-w-[min(96vw,1280px)]" bodyClassName="p-0">
          {page && a.preview && (
            <div className="flex items-center gap-3 border-b border-border px-5 py-2">
              <SegmentedControl
                size="sm"
                aria-label="How to show it"
                value={live ? "live" : "picture"}
                onValueChange={(v) => (setLoaded(false), setHow(v))}
                options={[
                  { value: "picture", label: "Picture the agent got" },
                  { value: "live", label: "Live page" },
                ]}
              />
              {live && <span className="text-[12px] text-muted-foreground">{loaded ? "Loaded. It runs boxed in: it cannot reach this dashboard." : "Loading…"}</span>}
            </div>
          )}
          {live ? (
            <iframe title={a.title ?? a.id} src={artifactUrl(scope.project, a.id, a.entry!)} sandbox="allow-scripts" onLoad={() => setLoaded(true)} className="block h-[70vh] w-full border-0 bg-white" />
          ) : a.preview ? (
            <div className="max-h-[70vh] overflow-auto bg-muted/40">
              <img src={artifactUrl(scope.project, a.id, "preview.png")} alt={`${a.title ?? a.id}, as a browser draws it`} className="mx-auto block w-full max-w-[1440px]" />
            </div>
          ) : (
            <p className="m-0 p-5 text-[13px] text-muted-foreground">This artifact has no page to show here. Its files are in the project's artifacts folder: team artifact show {a.id}</p>
          )}
          {a.entry && (
            <p className="m-0 border-t border-border px-5 py-2.5 text-[12px] text-muted-foreground">
              <a href={artifactUrl(scope.project, a.id, a.entry)} target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-foreground">
                Open it in a new tab
              </a>
            </p>
          )}
        </Dialog>
      )}
    </div>
  );
}

function Incoming({ m, at, scope, agent }: { m: TurnMessage; at: number; scope: ChatScope; agent: string }) {
  const [open, setOpen] = useState(false);
  const [ctx, setCtx] = useState<number | null>(null);
  const owner = m.sender === "owner";
  const mate = m.sender !== "lead" && !owner;
  const long = m.text.length > 640 || m.text.split("\n").length > 10;
  return (
    <div className="flex flex-col items-end gap-1.5">
      <p className="m-0 flex items-center gap-1.5 text-[11.5px] text-muted-foreground">
        {mate ? (
          <>
            <AgentLogo backend={scope.team[m.sender] ?? "codex"} size="sm" />
            <button type="button" onClick={() => scope.onPick(m.sender)} className="cursor-pointer font-medium text-foreground underline-offset-2 hover:underline">
              {m.sender}
            </button>
            <Badge size="sm" tone="accent">teammate</Badge>
          </>
        ) : owner ? (
          <>
            <span className="font-medium text-foreground">Owner</span>
            <Badge size="sm" tone="warning">from the dashboard</Badge>
          </>
        ) : (
          <span className="font-medium text-foreground">Lead</span>
        )}
        {m.qid && <Badge size="sm" tone="info">answer to {m.qid}</Badge>}
        {m.node && <Badge size="sm" tone="accent" title={`Brief of the task ${m.node.id} in the work graph ${m.node.graph}`}>graph task {m.node.id}</Badge>}
        <span className="tabular-nums">{clock(m.ts ?? at)}</span>
      </p>
      <div className={cn("max-w-[min(85%,62ch)] rounded-2xl rounded-tr-md px-4 py-3 text-[13.5px] leading-relaxed", mate ? "bg-[color-mix(in_srgb,var(--kn-accent,var(--primary))_10%,transparent)]" : owner ? "bg-amber-500/10" : "bg-muted/60")}>
        <p className={cn("m-0 whitespace-pre-wrap break-words", long && !open && "line-clamp-[8]")}>{m.text}</p>
        {long && (
          <button type="button" onClick={() => setOpen(!open)} className="mt-2 cursor-pointer text-[12.5px] font-medium text-muted-foreground underline-offset-2 hover:text-foreground hover:underline">
            {open ? "Show less" : "Show the whole message"}
          </button>
        )}
        {m.context && m.context.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5 border-t border-border pt-2.5">
            <span className="text-[11.5px] text-muted-foreground">Context handed over:</span>
            {m.context.map((c, i) => (
              <Badge key={i} size="sm" variant="outline" onClick={() => setCtx(i)} title={c.label}>
                {baseName(c.label)} · {c.chars.toLocaleString()} characters
              </Badge>
            ))}
          </div>
        )}
        {m.artifacts && m.artifacts.length > 0 && <Artifacts list={m.artifacts} scope={scope} />}
      </div>
      <Pictures paths={m.images} scope={scope} agent={agent} align="end" />
      {m.context && ctx !== null && (
        <Dialog open onOpenChange={(v) => !v && setCtx(null)} title="Context handed over with this message" description={m.context[ctx].label} size="lg">
          <pre className="m-0 max-h-[60vh] overflow-auto whitespace-pre-wrap break-words pb-4 font-mono text-[12px] leading-relaxed">{m.context[ctx].text}</pre>
        </Dialog>
      )}
    </div>
  );
}

/* ── What the agent sent out: to a teammate, to the lead ──────────────── */

function Outgoing({ e, scope, agent }: { e: Entry; scope: ChatScope; agent: string }) {
  if (e.kind === "tell")
    return (
      <div className="flex max-w-[62ch] flex-col gap-1.5 rounded-xl border border-border px-4 py-3">
        <p className="m-0 flex flex-wrap items-center gap-1.5 text-[11.5px] text-muted-foreground">
          <span>Sent to</span>
          <AgentLogo backend={scope.team[e.to ?? ""] ?? "codex"} size="sm" />
          <button type="button" onClick={() => e.to && scope.onPick(e.to)} className="cursor-pointer font-medium text-foreground underline-offset-2 hover:underline">
            {e.to}
          </button>
          <Badge size="sm" tone={e.error ? "danger" : e.delivered ? "success" : "neutral"} dot>
            {e.error ? e.error : e.delivered ? "delivered, teammate woken" : "on its way"}
          </Badge>
          <span className="ml-auto tabular-nums">{clock(e.ts)}</span>
        </p>
        <p className="m-0 whitespace-pre-wrap break-words text-[13.5px] leading-relaxed">{e.text}</p>
      </div>
    );
  if (e.kind === "ask")
    return (
      <div className="flex max-w-[62ch] flex-col gap-1.5 rounded-xl border border-border px-4 py-3">
        <p className="m-0 flex flex-wrap items-center gap-1.5 text-[11.5px] text-muted-foreground">
          <span>Asked the lead</span>
          <span className="font-medium text-foreground">{e.qid}</span>
          <Badge size="sm" tone={e.answer ? "success" : "warning"} dot>
            {e.answer ? "answered" : "waiting for the lead"}
          </Badge>
          <span className="ml-auto tabular-nums">{clock(e.ts)}</span>
        </p>
        <p className="m-0 whitespace-pre-wrap break-words text-[13.5px] leading-relaxed">{e.text}</p>
        {e.answer && <p className="m-0 mt-1 whitespace-pre-wrap break-words rounded-lg bg-muted/60 px-3 py-2 text-[13px] leading-relaxed">{e.answer}</p>}
        {!e.answer && scope.controls && e.qid && (
          <div className="mt-1.5">
            <AnswerBox project={scope.project} agent={agent} qid={e.qid} />
          </div>
        )}
      </div>
    );
  return (
    <p className="m-0 flex max-w-[62ch] items-baseline gap-2 text-[12.5px] text-muted-foreground">
      <Badge size="sm" variant="outline">{e.about === "spec" ? "spec board" : e.about === "dag" ? "work graph" : "note to the lead"}</Badge>
      <span className="min-w-0 break-words text-foreground">{e.text}</span>
    </p>
  );
}

/* ── The agent's work between two messages ────────────────────────────── */

const TOOL_ACTORS: Actor[] = [
  { id: "shell", type: "tool", label: "Shell" },
  { id: "files", type: "tool", label: "Edit files" },
  { id: "search", type: "tool", label: "Web search" },
];

const oneLine = (s: string, n = 110) => {
  const l = s.trim().split("\n")[0] ?? "";
  return l.length > n ? `${l.slice(0, n)}…` : l;
};

function toSpan(e: Entry, i: number, agent: string): Span | null {
  const startedAt = e.ts * 1000;
  const endedAt = e.state === "running" ? undefined : (e.ended ?? e.ts) * 1000;
  const outcome = e.state === "running" ? undefined : e.state === "failed" ? "failure" : "success";
  const base = { id: `${e.ts}-${i}`, from: agent, startedAt, endedAt, outcome } as const;
  if (e.kind === "command") {
    const cmd = prettyCommand(e.command ?? "");
    return { ...base, to: "shell", summary: oneLine(cmd), input: cmd, output: e.output || undefined, error: e.state === "failed" ? `The command exited with code ${e.exit_code ?? "?"}.` : undefined };
  }
  if (e.kind === "edit") {
    const files = (e.changes ?? []).map((c) => `${c.kind ? `${c.kind}  ` : ""}${c.path}`);
    return { ...base, to: "files", summary: oneLine((e.changes ?? []).map((c) => baseName(c.path)).join(", ")), input: files.join("\n") };
  }
  if (e.kind === "search") return { ...base, to: "search", summary: oneLine(e.text ?? ""), input: e.text };
  if (e.kind === "tool") return { ...base, to: `tool:${e.name}`, summary: oneLine(e.args ?? ""), input: e.args, output: e.output || undefined };
  return null;
}

function Work({ entries, agent, since, scope }: { entries: Entry[]; agent: AgentSummary; since: number; scope: ChatScope }) {
  const thinking = entries.filter((e) => e.kind === "thinking");
  const reasoning = thinking.map((e) => e.text).join("\n\n");
  const live = thinking.some((e) => e.streaming);
  const calls = entries.flatMap((entry, i) => {
    const span = toSpan(entry, i, agent.name);
    return span ? [{ span, entry }] : [];
  });
  const todo = [...entries].reverse().find((e) => e.kind === "todo");
  const pics = entries.flatMap((e) => e.images ?? []);
  const actors = useMemo<Actor[]>(() => {
    const extra = entries.filter((e) => e.kind === "tool").map((e) => ({ id: `tool:${e.name}`, type: "tool" as const, label: e.name ?? "tool" }));
    return [{ id: agent.name, type: "agent", label: agent.name, model: agent.model || undefined }, ...TOOL_ACTORS, ...extra];
  }, [entries, agent.name, agent.model]);
  return (
    <div className="flex min-w-0 flex-col gap-2">
      {reasoning &&
        (live ? (
          <ThinkingState variant="compact" status="thinking" steps={[]} reasoning={reasoning} reasoningLines={8} startedAt={thinking[0].ts * 1000} />
        ) : (
          <ThinkingState variant="compact" status="done" steps={[]} reasoning={reasoning} reasoningLines={6} elapsed={Math.max(1, Math.round(thinking[0].ts - since))} defaultOpen={false} />
        ))}
      {calls.length > 0 && <ChatToolGroup calls={calls} actors={actors} project={scope.project} agent={agent.name} />}
      {thinking.filter((entry) => entry.truncated).map((entry) => (
        <FullChatItem key={entry.cursor} project={scope.project} agent={agent.name} item={entry} />
      ))}
      {todo && (
        <ul className="m-0 flex list-none flex-col gap-1.5 rounded-xl border border-border px-4 py-3 text-[13px]">
          {(todo.items ?? []).map((it, i) => (
            <li key={i} className={cn("flex gap-2", it.done && "text-muted-foreground line-through")}>
              <span aria-hidden className="w-3.5 flex-none text-center">{it.done ? "✓" : "○"}</span>
              {it.text}
            </li>
          ))}
        </ul>
      )}
      <Pictures paths={pics} scope={scope} agent={agent.name} />
    </div>
  );
}

/* ── One turn ─────────────────────────────────────────────────────────── */

type Piece = { kind: "work"; entries: Entry[]; since: number } | { kind: "say" | "error" | "out"; entry: Entry };

function pieces(t: Turn): Piece[] {
  const out: Piece[] = [];
  let work: Entry[] = [];
  let since = t.started;
  const flush = () => {
    if (work.length) out.push({ kind: "work", entries: work, since });
    work = [];
  };
  for (const e of t.entries) {
    const kind = e.kind === "message" ? "say" : e.kind === "error" ? "error" : e.kind === "ask" || e.kind === "note" || e.kind === "tell" ? "out" : null;
    if (kind) {
      flush();
      out.push({ kind, entry: e });
      since = e.ts;
    } else work.push(e);
  }
  flush();
  return out;
}

const Problem = ({ children }: { children: React.ReactNode }) => (
  <p role="alert" className="m-0 rounded-xl bg-red-500/10 px-4 py-3 text-[13px] leading-relaxed text-red-700 dark:text-red-300">
    {children}
  </p>
);

const Notice = ({ children }: { children: React.ReactNode }) => (
  <p className="m-0 flex items-center gap-3 text-[11.5px] text-muted-foreground">
    <span className="h-px flex-1 bg-border" />
    <span className="flex items-center gap-1.5">{children}</span>
    <span className="h-px flex-1 bg-border" />
  </p>
);

function TurnView({ t, agent, scope }: { t: Turn; agent: AgentSummary; scope: ChatScope }) {
  const running = t.status === "running";
  const ps = pieces(t);
  const lastSay = ps.map((p) => p.kind).lastIndexOf("say");
  const facts = [t.ended ? `Took ${span(t.ended - t.started)}` : null, t.usage && (t.usage.input_tokens || t.usage.output_tokens) ? usageText(t.usage) : null].filter(Boolean).join(" · ");
  const now = agent.now && agent.now.running && agent.now.kind === "command" ? agent.now : null;
  return (
    <section data-turn={t.turn} aria-label={`Turn ${t.turn}`} className="flex flex-col gap-5">
      <p className="m-0 flex items-center gap-3 text-[11px] uppercase tracking-wide text-muted-foreground">
        <span className="h-px flex-1 bg-border" />
        Turn {t.turn}
        {t.fresh_thread && t.turn > 1 ? " · fresh thread" : ""}
        <span className="h-px flex-1 bg-border" />
      </p>

      {t.messages.map((m, i) => (
        <div key={m.cursor ?? i} data-chat-row={m.cursor}>
          <Incoming m={m} at={t.started} scope={scope} agent={agent.name} />
          <FullChatItem project={scope.project} agent={agent.name} item={m} />
        </div>
      ))}

      <div className="grid grid-cols-[28px_minmax(0,1fr)] gap-x-3">
        <AgentLogo backend={agent.backend} />
        <div className="flex min-w-0 flex-col gap-3">
          <p className="m-0 flex h-7 flex-wrap items-center gap-x-2 text-[11.5px] text-muted-foreground">
            <span className="text-[13px] font-medium text-foreground">{agent.name}</span>
            <span>{backendName(agent)}</span>
            <span className="font-mono">{modelLine(t.model ? t : agent)}</span>
          </p>
          {ps.map((p, i) => {
            if (p.kind === "work") return <div key={p.entries[0]?.cursor ?? i} data-chat-row={p.entries[0]?.cursor}><Work entries={p.entries} agent={agent} since={p.since} scope={scope} /></div>;
            if (p.kind === "error") return <Problem key={i}>{p.entry.text}</Problem>;
            if (p.kind === "out") return <Outgoing key={i} e={p.entry} scope={scope} agent={agent.name} />;
            const e = p.entry;
            if (i !== lastSay || running)
              return (
                <div key={e.cursor ?? i} data-chat-row={e.cursor} className="flex flex-col gap-2.5">
                  <Prose quiet text={e.text ?? ""} ts={e.ts} streaming={e.streaming} />
                  <FullChatItem project={scope.project} agent={agent.name} item={e} />
                  <Pictures paths={e.images} scope={scope} agent={agent.name} />
                </div>
              );
            return (
              <article key={e.cursor ?? i} data-chat-row={e.cursor} className="rounded-2xl border border-border bg-card shadow-xs">
                <header className="flex flex-wrap items-center gap-2 px-5 pt-4">
                  <Badge size="sm" tone={t.status === "ok" ? "success" : t.status === "failed" ? "danger" : "neutral"} dot>
                    {t.status === "ok" ? "Report to the lead" : t.status === "failed" ? "Last message before the turn failed" : "Last message before the turn was stopped"}
                  </Badge>
                  <span className="ml-auto text-[11.5px] text-muted-foreground tabular-nums">{clock(e.ts)}</span>
                </header>
                <div className="flex flex-col gap-3 px-5 pb-4 pt-3">
                  <Prose text={e.text ?? ""} ts={e.ts} />
                  <FullChatItem project={scope.project} agent={agent.name} item={e} />
                  <Pictures paths={e.images} scope={scope} agent={agent.name} />
                </div>
                {facts && <footer className="rounded-b-2xl border-t border-border bg-muted/30 px-5 py-2.5 text-[11.5px] text-muted-foreground tabular-nums">{facts}</footer>}
              </article>
            );
          })}
          {running && (
            <ThinkingState
              key={now ? `cmd-${now.since}` : "turn"}
              variant="compact"
              status="thinking"
              steps={[]}
              label={now ? `Running ${oneLine(prettyCommand(now.text), 70)}` : "Working…"}
              startedAt={(now?.since ?? t.started) * 1000}
            />
          )}
          {t.breaches && t.breaches.length > 0 && (
            <div role="alert" className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-[13px] leading-relaxed">
              <p className="m-0 font-medium text-amber-800 dark:text-amber-300">
                This turn tripped {t.breaches.length} of {agent.name}'s limits (done, or tried and blocked)
              </p>
              <ul className="m-0 mt-1.5 flex list-none flex-col gap-1 p-0">
                {t.breaches.map((b, i) => (
                  <li key={i} className="min-w-0 break-words">
                    <span className="font-mono text-[12px]">{b.kind === "command" ? `$ ${prettyCommand(b.what)}` : b.what}</span>
                    <span className="text-muted-foreground"> · {b.why}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {!running && t.changed && t.changed.length > 0 && (
            <details className="rounded-xl border border-border px-4 py-2 text-[12.5px]">
              <summary className="cursor-pointer text-muted-foreground">
                {t.changed.length} file{t.changed.length === 1 ? "" : "s"} changed on disk in this turn (checked by the tool, not taken from the report)
              </summary>
              <ul className="m-0 mt-2 flex list-none flex-col gap-0.5 p-0 font-mono text-[12px]">
                {t.changed.slice(0, 80).map((f) => (
                  <li key={f} className={cn("break-all", t.breaches?.some((b) => b.what === f) && "text-amber-700 dark:text-amber-300")}>{f}</li>
                ))}
                {t.changed.length > 80 && <li className="font-sans text-muted-foreground">and {t.changed.length - 80} more</li>}
              </ul>
            </details>
          )}
          {t.status === "failed" && t.error && <Problem>The turn failed: {t.error}</Problem>}
          {t.status === "stopped" && <p className="m-0 text-[12.5px] text-muted-foreground">The lead stopped this turn.</p>}
        </div>
      </div>
    </section>
  );
}

/** One agent's thread as a conversation: messages to it on the right; its thinking, work, reports and outgoing messages on the left. */
export function Chat({ agent, history, scope }: { agent: AgentSummary; history: ReturnType<typeof useChatHistory>; scope: ChatScope }) {
  const { turns, loadEarlier } = history;
  const { box, onScroll } = useChatScroll(turns, loadEarlier);
  const last = turns[turns.length - 1];
  const switched = last?.model && last.status !== "running" && (last.model !== agent.model || (last.effort ?? "") !== (agent.effort ?? ""));
  return (
    <div
      ref={box}
      onScroll={onScroll}
      className="relative h-full min-h-0 overflow-y-auto overscroll-contain [overflow-anchor:none]"
    >
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-8 px-4 pb-10 pt-5">
        {turns.length > 0 && <ChatHistoryStart history={history} box={box} />}
        {turns.length === 0 && <p className="m-0 py-10 text-center text-[13px] text-muted-foreground">No turn has started yet.</p>}
        {turns.map((t, i) => {
          const prev = turns[i - 1];
          const changed = prev?.model && t.model && (prev.model !== t.model || (prev.effort ?? "") !== (t.effort ?? ""));
          return (
            <div key={t.turn} className="flex flex-col gap-8">
              {changed && (
                <Notice>
                  The lead switched the model: <span className="font-mono">{modelLine(prev)}</span> → <span className="font-mono text-foreground">{modelLine(t)}</span>
                </Notice>
              )}
              <TurnView t={t} agent={agent} scope={scope} />
            </div>
          );
        })}
        {switched && (
          <Notice>
            The lead switched the model to <span className="font-mono text-foreground">{modelLine(agent)}</span>. It applies from the next turn.
          </Notice>
        )}
      </div>
    </div>
  );
}
