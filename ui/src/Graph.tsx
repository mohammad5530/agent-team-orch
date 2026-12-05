import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Badge } from "@/components/ui/knowns/badge";
import { Button } from "@/components/ui/knowns/button";
import { Card } from "@/components/ui/knowns/card";
import { Combobox } from "@/components/ui/knowns/combobox";
import { Empty } from "@/components/ui/knowns/empty";
import { Input } from "@/components/ui/knowns/input";
import { Progress } from "@/components/ui/knowns/progress";
import { SegmentedControl } from "@/components/ui/knowns/segmented-control";
import { cn } from "@/lib/knowns/utils";
import { clock, dateTime, span, type Graph, type GraphNode, type GraphTask, type GraphsState, type NodeState } from "./api";
import { AgentLogo, Prose } from "./Chat";
import { AgentPicker, NoteField, Said, useAct } from "./Controls";
import { Cmd, NODE, NODE_ORDER, NodeGlyph, PageBar, Section, Svg, type TeamScope } from "./kit";

import { areaOf, changeTiles, groupTasks, indexTasks, layout, NO_SPEC, related, SUMMARY_THRESHOLD, taskCounts, type GraphGroup, type Laid, type LayoutNode, type Placed, type TaskTile } from "./graph-layout";

const TASK_W = 240;
const TASK_H = 88;
const GROUP_W = 252;
const GROUP_H = 124;
const CHANGE_W = 212;
const CHANGE_H = 54;
const MIN_ZOOM = 0.7;
const MAX_ZOOM = 1.6;

/* ── Pieces ───────────────────────────────────────────────────────────── */

function Who({ name, scope, className }: { name: string; scope: TeamScope; className?: string }) {
  if (!name) return <span className={cn("text-muted-foreground", className)}>Nobody yet</span>;
  const known = !!scope.team[name];
  return (
    <span className={cn("inline-flex min-w-0 items-center gap-1.5", className)}>
      {known && <AgentLogo backend={scope.team[name]} size="sm" className="size-5 p-[3px]" />}
      <span className="truncate">{name}</span>
    </span>
  );
}

function NodeCard({ p, now, scope, selected, dim, onPick }: { p: Placed<TaskTile>; now: number; scope: TeamScope; selected: boolean; dim: boolean; onPick: () => void }) {
  const n = p.node.task;
  const s = NODE[n.state];
  const time = n.state === "running" && n.started ? span(now - n.started) : n.started && n.ended ? span(n.ended - n.started) : "";
  return (
    <button
      type="button"
      data-node={n.id}
      onClick={onPick}
      aria-pressed={selected}
      title={`${n.title}\n${s.label}: ${s.hint}`}
      style={{ left: p.x, top: p.y, width: p.w, height: p.h }}
      className={cn(
        "absolute flex cursor-pointer flex-col overflow-hidden rounded-xl border bg-card pl-4 pr-3 text-left shadow-xs transition-[opacity,border-color,box-shadow] duration-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foreground",
        selected ? "border-foreground/60 shadow-md" : "border-border hover:border-foreground/30",
        n.state === "running" && !selected && (n.stalled ? "border-destructive/60" : "border-ring/50"),
        dim && "opacity-35",
        (n.state === "skipped" || n.state === "waiting") && "bg-card/70",
      )}
    >
      <span aria-hidden className={cn("absolute inset-y-0 left-0 w-1", s.bar)} />
      <span className="flex items-start gap-2 pt-2.5">
        <NodeGlyph state={n.state} className="mt-px" />
        <span className={cn("line-clamp-2 min-w-0 flex-1 text-[13px] font-medium leading-snug", n.state === "skipped" && "text-muted-foreground line-through")}>{n.title}</span>
      </span>
      <span className="mt-auto flex items-center gap-2 pb-2 text-[11.5px] text-muted-foreground">
        <Who name={n.agent} scope={scope} className="min-w-0 flex-1" />
        {n.spec && (
          <span title={`Implements the change ${n.spec}`} className="flex-none rounded-md bg-muted px-1.5 py-px font-mono text-[10.5px]">
            spec
          </span>
        )}
        {n.exclusive && <span className="flex-none">Exclusive</span>}
        <span className={cn("min-w-0 truncate tabular-nums", n.stalled ? NODE.blocked.ink : s.ink)}>{n.stalled ? "Agent gone" : time || n.ready_note || s.label}</span>
      </span>
    </button>
  );
}

function Edges<T extends LayoutNode>({ laid, rel, stateOf }: { laid: Laid<T>; rel?: Set<string> | null; stateOf?: (n: T) => NodeState }) {
  return (
    <svg width={laid.width} height={laid.height} className="pointer-events-none absolute left-0 top-0" aria-hidden>
      {laid.edges.map(({ from, to }) => {
        const a = laid.placed.get(from)!;
        const b = laid.placed.get(to)!;
        const backwards = a.x > b.x;
        const x1 = backwards ? a.x : a.x + a.w;
        const y1 = a.y + a.h / 2;
        const y2 = b.y + b.h / 2;
        const sameColumn = a.x === b.x;
        const x2 = backwards || sameColumn ? b.x + b.w : b.x;
        const direction = backwards || sameColumn ? -1 : 1;
        const bend = sameColumn ? (y1 < y2 ? 24 : 42) : Math.max(28, Math.abs(x2 - x1) / 2);
        const end = x2 - direction * 5;
        const d = `M${x1} ${y1} C${x1 + (backwards ? -bend : bend)} ${y1} ${x2 - direction * bend} ${y2} ${end} ${y2}`;
        const on = !rel || (rel.has(from) && rel.has(to));
        const src = stateOf?.(a.node);
        const complete = src === "done" || src === "skipped";
        const flowing = complete && stateOf?.(b.node) === "running";
        const tone = src === "failed" || src === "blocked" ? NODE[src].ink : flowing ? NODE.running.ink : complete ? NODE.done.ink : "text-muted-foreground/50";
        return (
          <g key={JSON.stringify([from, to])} stroke="currentColor" className={cn(tone, "transition-opacity duration-200", on ? "opacity-100" : "opacity-15")}>
            <path d={d} fill="none" strokeWidth={rel && on ? 2 : 1.5} className={flowing ? "dag-flow" : undefined} strokeDasharray={flowing ? "5 5" : src && !complete ? "3 4" : undefined} />
            <path d={`M${end} ${y2 - 4} L${x2} ${y2} L${end} ${y2 + 4}`} fill="none" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
          </g>
        );
      })}
    </svg>
  );
}

/** What the owner can do with a task: accept it, send it back, start it, skip it, hand it to an agent. */
function NodeControls({ g, n, project, scope }: { g: Graph; n: GraphNode; project: string; scope: TeamScope }) {
  const [note, setNote] = useState("");
  const { run, busy, said } = useAct(project);
  const go = async (action: string, body: Record<string, unknown> = {}) => (await run(action, { graph: g.id, node: n.id, note, ...body })) && setNote("");
  const can = { accept: n.state === "review", back: ["review", "failed", "blocked", "done"].includes(n.state) || !!n.stalled, start: n.state === "ready" && !!n.agent, skip: ["waiting", "ready", "failed", "blocked", "review"].includes(n.state) };
  return (
    <div className="flex flex-col gap-2.5 rounded-xl border border-border p-3">
      <div className="flex flex-wrap items-center gap-1.5">
        {can.accept && <Button size="sm" loading={busy === "dag_done"} disabled={!!busy} onClick={() => go("dag_done")} title="Accept the result: the tasks that wait for it can start">Accept</Button>}
        {can.start && <Button size="sm" loading={busy === "dag_brief"} disabled={!!busy} onClick={() => go("dag_brief")} title={`Brief ${n.agent} with this task now`}>Start now</Button>}
        {can.back && <Button size="sm" variant="secondary" loading={busy === "dag_retry"} disabled={!!busy} onClick={() => go("dag_retry")} title={n.agent ? `Send it back: ${n.agent} is briefed again, with your note` : "Send it back"}>{n.state === "failed" || n.state === "blocked" ? "Try again" : "Send back"}</Button>}
        {can.skip && <Button size="sm" variant="ghost" loading={busy === "dag_skip"} disabled={!!busy} onClick={() => go("dag_skip")} title="Leave this task out; what waits for it may start">Skip</Button>}
        {n.state === "running" && !n.stalled && <span className="text-[12.5px] text-muted-foreground">{n.agent} is on it. Stop its turn from its chat.</span>}
      </div>
      {(can.back || can.accept) && <NoteField value={note} onChange={setNote} placeholder={can.accept ? "A note (when sent back, the agent reads it)" : "What should be different this time"} />}
      {n.state !== "running" && n.state !== "done" && n.state !== "skipped" && (
        <div className="flex items-center gap-2">
          <span className="text-[12.5px] text-muted-foreground">Agent</span>
          <AgentPicker agents={scope.agents ?? []} value={scope.team[n.agent] ? n.agent : ""} none={null} onPick={(name) => go("dag_agent", { agent: name })} className="w-52" disabled={!!busy} />
        </div>
      )}
      <Said said={said} />
    </div>
  );
}

function Detail({ g, n, project, now, scope, pick, openSpec, close }: { g: Graph; n: GraphTask; project: string; now: number; scope: TeamScope; pick: (id: string) => void; openSpec: (id: string) => void; close: () => void }) {
  const s = NODE[n.state];
  const after = g.nodes.filter((x) => n.deps.includes(x.id));
  const before = g.nodes.filter((x) => x.deps.includes(n.id));
  const flag = g.id === "main" ? "" : ` -g ${g.id}`;
  const Link = ({ x }: { x: GraphNode }) => (
    <button type="button" onClick={() => pick(x.id)} className="flex w-full cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-left text-[12.5px] hover:bg-muted/60">
      <NodeGlyph state={x.state} />
      <span className="min-w-0 flex-1 truncate">{x.title}</span>
      <span className={cn("flex-none text-[11.5px]", NODE[x.state].ink)}>{NODE[x.state].label}</span>
    </button>
  );
  return (
    <aside aria-label={`Task ${n.id}`} className="kn-scroll flex w-[380px] max-w-[46vw] flex-none flex-col gap-5 overflow-y-auto border-l border-border bg-background px-5 py-4">
      <header className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <h3 className="m-0 text-[15px] font-semibold leading-snug tracking-tight">{n.title}</h3>
          <p className="m-0 mt-0.5 font-mono text-[11.5px] text-muted-foreground">
            {g.id}/{n.id}
          </p>
        </div>
        <button type="button" onClick={close} aria-label="Close the task" className="grid size-7 flex-none cursor-pointer place-items-center rounded-md text-muted-foreground hover:bg-muted/60 hover:text-foreground">
          <Svg>
            <path d="M4 4l8 8M12 4l-8 8" />
          </Svg>
        </button>
      </header>

      <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
        <Badge tone={s.tone} dot>{s.label}</Badge>
        {n.exclusive && <Badge tone="neutral">Exclusive</Badge>}
        <span className="text-muted-foreground">{n.ready_note ?? s.hint}</span>
      </div>
      {n.harness && (
        <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
          <Badge variant="outline">Round {n.harness.round}</Badge>
          {Object.entries(n.harness.verdicts).map(([gate, v]) => (
            <Badge key={gate} variant="outline" title={`Round ${v.round}, HEAD ${v.head}`}>
              {gate} · {v.verdict} · round {v.round}
            </Badge>
          ))}
        </div>
      )}

      {n.stalled && (
        <p role="alert" className="m-0 rounded-xl bg-amber-500/10 px-3.5 py-2.5 text-[12.5px] leading-relaxed text-amber-800 dark:text-amber-300">
          This task is marked running, but {n.agent} has no process: its turn died or was killed. Send the task again.
        </p>
      )}

      {scope.controls && <NodeControls g={g} n={n} project={project} scope={scope} />}

      <dl className="m-0 grid grid-cols-[92px_minmax(0,1fr)] gap-x-3 gap-y-2 text-[13px]">
        <dt className="text-muted-foreground">Agent</dt>
        <dd className="m-0 min-w-0">
          {n.agent && scope.team[n.agent] ? (
            <button type="button" onClick={() => scope.onPick(n.agent)} className="inline-flex max-w-full cursor-pointer items-center gap-1.5 font-medium underline-offset-2 hover:underline" title={`Open ${n.agent}'s chat`}>
              <Who name={n.agent} scope={scope} />
            </button>
          ) : n.agent ? (
            <span>
              {n.agent} <span className="text-muted-foreground">(created when the task starts{n.spawn?.backend ? `, on ${n.spawn.backend}` : ""})</span>
            </span>
          ) : (
            <span className="text-muted-foreground">Nobody yet: autopilot cannot start it</span>
          )}
        </dd>
        {n.spec && (
          <>
            <dt className="text-muted-foreground">Spec change</dt>
            <dd className="m-0">
              <Badge tone="info" onClick={() => openSpec(n.spec)}>{n.spec}</Badge>
            </dd>
          </>
        )}
        {n.started && (
          <>
            <dt className="text-muted-foreground">Started</dt>
            <dd className="m-0 tabular-nums">
              {dateTime(n.started)}
              {n.state === "running" ? ` · ${span(now - n.started)} so far` : n.ended ? ` · took ${span(n.ended - n.started)}` : ""}
            </dd>
          </>
        )}
        {(n.attempts ?? 0) > 1 || n.retries ? (
          <>
            <dt className="text-muted-foreground">Attempts</dt>
            <dd className="m-0 tabular-nums">
              {n.attempts ?? 0}
              {n.retries ? ` (retries allowed: ${n.retries})` : ""}
            </dd>
          </>
        ) : null}
      </dl>

      {n.error && (
        <p role="alert" className="m-0 rounded-xl bg-red-500/10 px-3.5 py-2.5 text-[12.5px] leading-relaxed text-red-700 dark:text-red-300">
          {n.error}
        </p>
      )}

      {n.description && (
        <Section title="Brief">
          <p className="m-0 whitespace-pre-wrap break-words text-[13px] leading-relaxed">{n.description}</p>
        </Section>
      )}

      {after.length > 0 && (
        <Section title={`Waits for · ${after.length}`}>
          <div className="-mx-2 flex flex-col">{after.map((x) => <Link key={x.id} x={x} />)}</div>
        </Section>
      )}
      {before.length > 0 && (
        <Section title={`Unblocks · ${before.length}`}>
          <div className="-mx-2 flex flex-col">{before.map((x) => <Link key={x.id} x={x} />)}</div>
        </Section>
      )}

      {n.result && (
        <Section title="Result">
          <div className="rounded-xl border border-border bg-card px-4 py-3">
            <Prose text={n.result} ts={0} quiet />
          </div>
        </Section>
      )}

      {n.history && n.history.length > 0 && (
        <Section title="History">
          <ol className="m-0 flex list-none flex-col gap-1.5 p-0 text-[12.5px]">
            {[...n.history].reverse().map((h, i) => (
              <li key={i} className="grid grid-cols-[88px_minmax(0,1fr)] gap-2">
                <span className="tabular-nums text-muted-foreground">{clock(h.ts)}</span>
                <span className="min-w-0 break-words">
                  <span className="font-medium">{h.by}</span> · {NODE[h.status as NodeState]?.label ?? (h.status === "pending" ? "Not started" : h.status)}
                  {h.note && <span className="text-muted-foreground"> · {h.note}</span>}
                </span>
              </li>
            ))}
          </ol>
        </Section>
      )}

      <Section title="The lead's commands">
        <Cmd>
          {n.state === "review" ? `team -p ${project} dag done ${n.id}${flag}\n` : ""}
          {n.state === "failed" || n.state === "blocked" || n.state === "review" ? `team -p ${project} dag retry ${n.id}${flag}\n` : ""}
          team -p {project} dag set {n.id} --agent NAME{flag}
          {"\n"}team -p {project} dag show {n.id}{flag}
        </Cmd>
      </Section>
    </aside>
  );
}

function GroupCard({ p, compact, onPick }: { p: Placed<GraphGroup>; compact: boolean; onPick: () => void }) {
  const { id, counts } = p.node;
  const label = id || NO_SPEC;
  const states = ["done", "running", "ready", "waiting", "blocked", "failed", "review", "skipped"] as const;
  const summary = compact ? [label, ...states.map((s) => (counts.states[s] ?? 0) + " " + NODE[s].label.toLowerCase()),
    counts.lead + " waiting for lead"].join("\n") : label;
  const progress = <Progress aria-label={label + " progress"} className="w-full" value={counts.complete} max={counts.total} size="sm" format={() => counts.complete + "/" + counts.total} />;
  return (
    <Card
      style={{ left: p.x, top: p.y, width: p.w, height: p.h }}
      className={cn("absolute flex flex-col rounded-xl hover:border-foreground/30", compact ? "justify-center gap-1 px-2.5" : "gap-2 px-3 py-2.5")}>
      <button type="button" data-group={id} title={summary} onClick={onPick}
        className="flex w-full cursor-pointer items-center gap-2 text-left text-[13px] font-semibold outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:after:outline-2 focus-visible:after:outline-offset-2 focus-visible:after:outline-ring">
        <span className="min-w-0 flex-1 truncate">{label}</span>
        <Svg><path d="m6 4 4 4-4 4" /></Svg>
      </button>
      {compact ? (
        <div className="flex items-center gap-2 text-[11px] leading-none tabular-nums">
          <div className="min-w-0 flex-1">{progress}</div>
          {(["ready", "running", "blocked"] as const).map((s) => (
            <span key={s} className={cn("inline-flex items-center gap-0.5", counts.states[s] ? NODE[s].ink : "text-muted-foreground")}>
              <NodeGlyph state={s} className={cn("size-3", !counts.states[s] && "text-muted-foreground opacity-60", s === "running" && "animate-none")} />
              <span className="sr-only">{NODE[s].label} </span>{counts.states[s] ?? 0}
            </span>
          ))}
          {counts.lead > 0 && <span className={NODE.review.ink}>{counts.lead} lead</span>}
        </div>
      ) : (
        <>
          {progress}
          <span className="grid w-full grid-cols-4 gap-x-1 gap-y-0.5 text-[10.5px] tabular-nums">
            {states.map((s) => (
              <span key={s} className={counts.states[s] ? NODE[s].ink : "text-muted-foreground"}>{counts.states[s] ?? 0} {NODE[s].label.toLowerCase()}</span>
            ))}
          </span>
          {counts.lead > 0 && <Badge size="sm" tone="warning" className="self-start">{counts.lead} waiting for lead</Badge>}
        </>
      )}
    </Card>
  );
}

function DependencyStub({ p, onPick }: { p: Placed<TaskTile>; onPick: () => void }) {
  const n = p.node.task;
  const title = n.title + " · " + (n.spec || NO_SPEC);
  return (
    <button type="button" data-stub={n.id} title={title} onClick={onPick}
      style={{ left: p.x, top: p.y, width: p.w, height: p.h }}
      className="absolute flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-border bg-card px-2.5 text-left hover:border-foreground/40 focus-visible:outline-2 focus-visible:outline-ring">
      <NodeGlyph state={n.state} />
      <span className="min-w-0">
        <span className="block truncate text-[11.5px] font-medium">{n.title}</span>
        <span className="block truncate text-[10.5px] text-muted-foreground">{n.spec || NO_SPEC}</span>
      </span>
    </button>
  );
}

function TaskDetail({ g, picked, project, now, scope, pick, openSpec, close }: {
  g: Graph; picked: GraphNode; project: string; now: number; scope: TeamScope;
  pick: (id: string) => void; openSpec: (id: string) => void; close: () => void;
}) {
  const [task, setTask] = useState<GraphTask | null>(null);
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const request = new AbortController();
    const query = new URLSearchParams({ project, graph: g.id, node: picked.id });
    setError(false);
    fetch("/api/graph-task?" + query, { signal: request.signal })
      .then((response) => {
        if (!response.ok) throw new Error(String(response.status));
        return response.json() as Promise<GraphTask>;
      })
      .then((data) => { if (!request.signal.aborted) setTask(data); })
      .catch(() => { if (!request.signal.aborted) setError(true); });
    return () => request.abort();
  }, [project, g.id, g.updated, picked.id, retry]);

  if (task && !error) {
    return <Detail g={g} n={{ ...task, ...picked, ready_note: picked.ready_note }} project={project} now={now} scope={scope} pick={pick} openSpec={openSpec} close={close} />;
  }
  return (
    <aside aria-label={"Task " + picked.id} className="flex w-[380px] max-w-[46vw] flex-none flex-wrap content-start items-center gap-2 border-l border-border px-5 py-4 text-[13px]">
      <span role="status">{error ? "Could not read the task." : "Reading the task…"}</span>
      {error && <Button size="sm" variant="secondary" onClick={() => setRetry((r) => r + 1)}>Retry</Button>}
      <Button size="sm" variant="ghost" onClick={close}>Close</Button>
    </aside>
  );
}

const ROW_HEIGHT = 40;
const OVERSCAN = 6;

function TaskTable({ rows, picked, now, scope, pick }: {
  rows: GraphNode[]; picked?: string; now: number; scope: TeamScope; pick: (n: GraphNode) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [viewport, setViewport] = useState({ top: 0, height: 0 });
  useLayoutEffect(() => {
    const el = box.current!;
    const update = () => setViewport({ top: el.scrollTop, height: el.clientHeight });
    const resize = new ResizeObserver(update);
    resize.observe(el);
    el.addEventListener("scroll", update, { passive: true });
    update();
    return () => {
      resize.disconnect();
      el.removeEventListener("scroll", update);
    };
  }, []);
  const start = Math.min(rows.length, Math.max(0, Math.floor(viewport.top / ROW_HEIGHT) - OVERSCAN));
  const end = Math.min(rows.length, Math.ceil((viewport.top + viewport.height) / ROW_HEIGHT) + OVERSCAN);
  const space = (count: number) => count > 0 && <tr aria-hidden="true"><td colSpan={6} style={{ height: count * ROW_HEIGHT }} /></tr>;
  return (
    <div ref={box} className="kn-scroll min-h-0 flex-1 overflow-auto" tabIndex={0} aria-label="Scroll graph task table">
      <table aria-label="Graph tasks" aria-rowcount={rows.length + 1} className="w-full min-w-[690px] table-fixed border-separate border-spacing-0 text-left text-[13px]">
        <thead className="sticky top-0 z-10 bg-background">
          <tr aria-rowindex={1} className="text-[11.5px] text-muted-foreground">
            {["State", "Task", "Agent", "Waits for", "Spec", "Time"].map((h, i) => (
              <th key={h} scope="col" style={{ width: [96, undefined, 130, "15%", "19%", 85][i] }} className="border-b border-border px-3 py-2 font-medium">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {space(start)}
          {rows.slice(start, end).map((n, i) => (
            <tr key={n.id} aria-rowindex={start + i + 2} onClick={() => pick(n)}
              className={cn("h-10 cursor-pointer hover:bg-muted/40 [&>td]:border-b [&>td]:border-border [&>td]:px-3", picked === n.id && "bg-muted/60")}>
              <td className="whitespace-nowrap">
                <span className={cn("inline-flex items-center gap-1.5 text-[12px]", NODE[n.state].ink)}>
                  <NodeGlyph state={n.state} />{NODE[n.state].label}
                </span>
              </td>
              <td>
                <button type="button" data-task-row={n.id} aria-pressed={picked === n.id} onClick={(e) => { e.stopPropagation(); pick(n); }}
                  className="block w-full cursor-pointer text-left leading-tight focus-visible:outline-2 focus-visible:outline-ring">
                  <span className="block truncate font-medium">{n.title}</span>
                  <span className="block truncate font-mono text-[11px] text-muted-foreground">{n.id}</span>
                </button>
              </td>
              <td className="truncate"><Who name={n.agent} scope={scope} className="max-w-full" /></td>
              <td className="truncate font-mono text-[11.5px] text-muted-foreground" title={n.deps.join(", ")}>{n.deps.join(", ") || "—"}</td>
              <td className="truncate font-mono text-[11.5px] text-muted-foreground" title={n.spec}>{n.spec || "—"}</td>
              <td className="truncate tabular-nums text-muted-foreground">{n.state === "running" && n.started ? span(now - n.started) : n.started && n.ended ? span(n.ended - n.started) : "—"}</td>
            </tr>
          ))}
          {space(rows.length - end)}
        </tbody>
      </table>
    </div>
  );
}

function NowList({ nodes, graphNodes, picked, scope, pick }: { nodes: GraphNode[]; graphNodes: GraphNode[]; picked?: string; scope: TeamScope; pick: (n: GraphNode) => void }) {
  const [limits, setLimits] = useState<Record<string, number>>({});
  const groups = useMemo(() => {
    const created = new Map<string, number>();
    for (const n of graphNodes) {
      if (n.spec && n.created) created.set(n.spec, Math.min(created.get(n.spec) ?? Infinity, n.created));
    }
    const sorted = [...nodes].sort((a, b) => (created.get(b.spec) ?? b.created ?? 0) - (created.get(a.spec) ?? a.created ?? 0) ||
      (a.spec ?? "").localeCompare(b.spec ?? "") || (b.created ?? 0) - (a.created ?? 0) || a.id.localeCompare(b.id));
    return [
      { key: "running", label: "Running", tasks: sorted.filter((n) => n.state === "running") },
      { key: "lead", label: "Ready for the lead", tasks: sorted.filter((n) => n.state === "ready" && n.agent === "lead") },
      { key: "ready", label: "Ready", tasks: sorted.filter((n) => n.state === "ready" && n.agent !== "lead") },
      { key: "blocked", label: "Blocked", tasks: sorted.filter((n) => n.state === "blocked") },
    ];
  }, [nodes, graphNodes]);
  if (!groups.some(({ tasks }) => tasks.length)) return <GraphEmpty title="Nothing running, ready or blocked" />;
  return (
    <div className="kn-scroll min-h-0 flex-1 overflow-auto px-5 py-4">
      <div className="mx-auto flex max-w-4xl flex-col gap-5">
        {groups.filter(({ tasks }) => tasks.length).map(({ key, label, tasks }) => {
          const limit = limits[key] ?? 10;
          return (
            <Section key={key} title={label} aside={tasks.length}>
              <ul className="m-0 list-none divide-y divide-border overflow-hidden rounded-xl border border-border p-0">
                {tasks.slice(0, limit).map((n) => (
                  <li key={n.id}>
                    <button type="button" data-now-task={n.id} onClick={() => pick(n)} aria-pressed={n.id === picked}
                      className={cn("flex w-full cursor-pointer items-center gap-2 px-3 py-2 text-left text-[12.5px] hover:bg-muted/50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring", n.id === picked && "bg-muted")}>
                      <NodeGlyph state={n.state} />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-medium">{n.title}</span>
                        <span className="block truncate text-[11px] text-muted-foreground">{n.spec || NO_SPEC} · {n.id}</span>
                      </span>
                      <Who name={n.agent} scope={scope} className="max-w-1/4 text-muted-foreground" />
                    </button>
                  </li>
                ))}
              </ul>
              {limit < tasks.length && <Button className="self-start" size="sm" variant="secondary" onClick={() => setLimits({ ...limits, [key]: limit + 10 })}>Show {Math.min(10, tasks.length - limit)} more {label.toLowerCase()} tasks</Button>}
            </Section>
          );
        })}
      </div>
    </div>
  );
}

function GraphEmpty({ title }: { title: string }) {
  return <div className="grid min-h-0 flex-1 place-items-center overflow-auto p-6"><Empty title={title} /></div>;
}
const FILTER_FIELDS = ["state", "agent", "spec", "q"] as const;
const ANY = "*";
const UNASSIGNED = "~";
const NO_SPEC_VALUE = "~";
const tileState = (n: TaskTile) => n.task.state;
const taskTiles = (nodes: GraphNode[]) => nodes.map((task): TaskTile => ({ ...task, task }));

export function GraphView({ project, graphs, item, scope, open, openSpec, now }: {
  project: string; graphs: GraphsState | null; item: string[]; scope: TeamScope;
  open: (item: string[], hash: string, replace?: boolean) => void; openSpec: (id: string) => void; now: number;
}) {
  const all = graphs?.graphs ?? [];
  const g = all.find((x) => x.id === item[0]) ?? all[0];
  if (!graphs) return <div className="p-6 text-[13px] text-muted-foreground">Reading the work graphs…</div>;
  if (!g) {
    return (
      <div className="grid h-full place-items-center p-6">
        <Empty title="No work graph yet" description="Add tasks and their dependencies, then turn on autopilot when the graph is ready.">
          <div className="mt-3 w-full max-w-lg text-left">
            <Cmd>
              team -p {project} dag new --title "Ship login"{"\n"}team -p {project} dag add api --title "Build the API" --agent server-1{"\n"}team -p {project} dag add ui --title "Build the form" --dep api --agent web-1{"\n"}team -p {project} dag start
            </Cmd>
          </div>
        </Empty>
      </div>
    );
  }
  return <GraphPage key={project + "/" + g.id} {...{ project, g, all, item, scope, open, openSpec, now }} />;
}

function GraphPage({ project, g, all, item, scope, open, openSpec, now }: {
  project: string; g: Graph; all: Graph[]; item: string[]; scope: TeamScope;
  open: (item: string[], hash: string, replace?: boolean) => void; openSpec: (id: string) => void; now: number;
}) {
  const pilot = useAct(project);
  const params = new URLSearchParams(location.hash.slice(1));
  const { state, agent, spec, q } = Object.fromEntries(FILTER_FIELDS.map((key) => [key, params.get(key) ?? ""]));
  const { byId, users } = useMemo(() => indexTasks(g.nodes), [g.nodes]);
  const picked = byId.get(item[1]);
  const large = g.total > SUMMARY_THRESHOLD;
  const mode = params.get("view") === "now" ? "now" : params.get("view") === "table" ? "table" : "graph";
  const focus = byId.get(params.get("focus") ?? "");
  const parsedSteps = Number(params.get("steps")) || 2;
  const steps = Math.floor(Math.min(Math.max(2, g.total - 1), Math.max(2, parsedSteps)));
  const change = params.get("change") ?? (large && mode === "graph" && !params.has("area") ? picked?.spec ?? null : null);
  const area = change !== null ? areaOf(change) : params.get("area");
  const groups = large && change === null && mode === "graph" && !focus;

  const navigate = (updates: Record<string, string | null>, node: string | null | undefined = picked?.id, replace = false) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(updates)) {
      if (value === null) next.delete(key);
      else next.set(key, value);
    }
    open(node ? [g.id, node] : [g.id], next.size ? "#" + next : "", replace);
  };
  const clearPath = { area: null, change: null, focus: null, steps: null };
  const close = () => navigate({ change }, null);
  const pick = (n: GraphNode, jump = false) => {
    if (jump && large) navigate({ ...clearPath, change: n.spec ?? "", view: null }, n.id);
    else navigate({}, n.id);
  };

  const filtered = useMemo(() => {
    const search = q.trim().toLowerCase();
    return g.nodes.filter((n) => (!state || n.state === state)
      && (!agent || (n.agent || UNASSIGNED) === agent)
      && (!spec || (n.spec || NO_SPEC_VALUE) === spec)
      && (!search || n.id.toLowerCase().includes(search) || n.title.toLowerCase().includes(search)));
  }, [g.nodes, state, agent, spec, q]);
  const scoped = useMemo(() => filtered.filter((n) => change !== null ? (n.spec ?? "") === change : area === null || areaOf(n.spec) === area), [filtered, change, area]);
  const graphIndex = useMemo(() => ({ byId, users }), [byId, users]);
  const chain = useMemo(() => focus ? related(graphIndex, focus.id, steps) : null, [graphIndex, focus, steps]);
  const canWiden = useMemo(() => focus && chain && related(graphIndex, focus.id, steps + 1).size > chain.size, [graphIndex, focus, steps, chain]);
  const visible = useMemo(() => chain ? filtered.filter((n) => chain.has(n.id)) : scoped, [chain, filtered, scoped]);
  const counts = useMemo(() => taskCounts(visible), [visible]);
  const agentOptions = useMemo(() => [...new Set(g.nodes.map((n) => n.agent || UNASSIGNED))].sort().map((value) => ({ value, label: value === UNASSIGNED ? "Unassigned" : value })), [g.nodes]);
  const specOptions = useMemo(() => [...new Set(g.nodes.map((n) => n.spec || NO_SPEC_VALUE))].sort().map((value) => ({ value, label: value === NO_SPEC_VALUE ? NO_SPEC : value })), [g.nodes]);

  const groupedLayout = useMemo(() => {
    if (!groups) return null;
    return area === null
      ? layout(groupTasks(visible, true), GROUP_W, GROUP_H, { rowsPerColumn: 4 })
      : layout(groupTasks(visible, false), CHANGE_W, CHANGE_H, { rowsPerColumn: 9, gapX: 38, gapY: 6 });
  }, [groups, visible, area]);
  const taskLayout = useMemo(() => {
    if (groups || (mode !== "graph" && !focus)) return null;
    // Cross-change links add context even when the target task falls outside a filter.
    const tiles = !focus && change !== null ? changeTiles(visible, byId, users) : taskTiles(visible);
    return layout(tiles, TASK_W, TASK_H);
  }, [groups, mode, focus, change, visible, byId, users]);
  const rows = useMemo(() => mode === "table" ? [...visible].sort((a, b) => NODE_ORDER.indexOf(a.state) - NODE_ORDER.indexOf(b.state) || (a.created ?? 0) - (b.created ?? 0)) : [], [mode, visible]);
  const canvas = groupedLayout ?? taskLayout;
  const levelKey = JSON.stringify([area, change, focus?.id, mode]);
  const [zoom, setZoom] = useState(1);
  const [hover, setHover] = useState<string | null>(null);
  const rel = useMemo(() => {
    const id = picked?.id ?? (hover && taskLayout?.placed.has(hover) ? hover : null);
    if (!taskLayout || focus || !id || !taskLayout.placed.has(id)) return null;
    const linked = related(graphIndex, id);
    for (const { node } of taskLayout.placed.values()) {
      if (node.stub && linked.has(node.task.id)) linked.add(node.id);
    }
    return linked;
  }, [taskLayout, focus, picked?.id, hover, graphIndex]);
  const box = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; left: number; top: number } | null>(null);
  const hasCanvas = !!canvas && visible.length > 0;
  const fit = () => {
    const el = box.current;
    if (!el || !canvas) return;
    setZoom(Math.max(MIN_ZOOM, Math.min(1, el.clientWidth / canvas.width, el.clientHeight / canvas.height)));
    el.scrollTo(0, 0);
  };
  useLayoutEffect(() => {
    if (!hasCanvas) return;
    drag.current = null;
    setZoom(1);
  }, [levelKey, hasCanvas]);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const wheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      setZoom((z) => Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, z * (e.deltaY < 0 ? 1.1 : 0.9))));
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, [levelKey, hasCanvas]);

  const filterOptions = [
    { key: "state", value: state, label: "All states", options: NODE_ORDER.map((s) => ({ value: s, label: NODE[s].label })) },
    { key: "agent", value: agent, label: "All agents", options: agentOptions },
    { key: "spec", value: spec, label: "All changes", options: specOptions },
  ];
  return (
    <div className="flex h-full min-h-0 flex-col">
      <PageBar title="Work graph" note={all.length > 1 ? (
        <Combobox aria-label="Work graph" size="sm" className="w-52" value={g.id} onValueChange={(id) => {
          const filters = new URLSearchParams();
          for (const k of FILTER_FIELDS) if (params.get(k)) filters.set(k, params.get(k)!);
          open([id], filters.size ? "#" + filters : "");
        }} options={all.map((x) => ({ value: x.id, label: x.title, supportingText: x.done + "/" + x.total, keywords: x.id }))} />
      ) : <span className="truncate font-medium text-foreground">{g.title}</span>}>
        <div className="w-36">
          <Progress aria-label={counts.complete + " of " + counts.total + " tasks complete"} value={counts.complete} max={Math.max(1, counts.total)} size="sm"
            tone={counts.total && counts.complete >= counts.total ? "success" : "neutral"} format={() => counts.complete + "/" + counts.total} />
        </div>
        <Badge tone={g.autopilot ? "info" : "neutral"} dot title={g.autopilot ? "Ready tasks are briefed to their agents by themselves" : `Nothing starts by itself. Turn it on with: team -p ${project} dag start`}>
          Autopilot {g.autopilot ? "on" : "off"}
        </Badge>
        <Badge variant="outline" title={g.accept === "harness" ? "Valid harness reports move tasks forward" : g.auto_accept ? "A finished turn makes its task done" : "A finished turn waits to be accepted, here or with team dag done"}>
          {g.accept === "harness" ? "Harness reports" : g.auto_accept ? "Turns count as done" : "Each task is checked"}
        </Badge>
        {scope.controls && (
          <Button size="sm" variant={g.autopilot ? "secondary" : "primary"} loading={pilot.busy === "dag_autopilot"} onClick={() => pilot.run("dag_autopilot", { graph: g.id, on: !g.autopilot })}>
            {g.autopilot ? "Pause autopilot" : "Start autopilot"}
          </Button>
        )}
        <SegmentedControl size="sm" aria-label="How to show the graph" value={focus ? "graph" : mode}
          onValueChange={(v) => navigate({ view: v === "graph" ? null : v, change, focus: null, steps: null })}
          options={[{ value: "graph", label: "Graph" }, { value: "now", label: "Now" }, { value: "table", label: "Table" }]} />
      </PageBar>

      <div className="flex min-h-0 flex-1">
        <div className="relative flex min-w-0 flex-1 flex-col">
          <div className="flex flex-none flex-wrap items-center gap-2 border-b border-border px-5 py-2">
            <Input type="search" size="sm" aria-label="Search task ID or title" placeholder="Search task ID or title" className="w-48"
              value={q} onChange={(e) => navigate({ q: e.target.value || null, change }, picked?.id, true)} />
            {filterOptions.map((filter) => (
              <Combobox key={filter.key} aria-label={"Filter by " + filter.key} size="sm" className={filter.key === "spec" ? "w-48" : "w-32"}
                value={filter.value || ANY} onValueChange={(v) => navigate({ [filter.key]: v === ANY ? null : v, change })}
                options={[{ value: ANY, label: filter.label }, ...filter.options]} />
            ))}
            {(q || state || agent || spec) && (
              <Button size="sm" variant="ghost" onClick={() => navigate({ q: null, state: null, agent: null, spec: null, change })}>Clear filters</Button>
            )}
          </div>
          <div className="flex flex-none flex-wrap items-center gap-x-3 gap-y-1.5 border-b border-border px-5 py-2">
            {large && (area !== null || focus) && (
              <nav aria-label="Graph breadcrumb" className="flex max-w-full flex-wrap items-center gap-1 text-[12.5px]">
                <Button size="sm" variant="ghost" onClick={() => navigate({ ...clearPath, view: null }, null)}>Graph</Button>
                {area !== null && <><span aria-hidden>›</span>{change !== null || focus
                  ? <Button size="sm" variant="ghost" onClick={() => navigate({ ...clearPath, area, view: null }, null)}>{area || NO_SPEC}</Button>
                  : <span aria-current="page">{area || NO_SPEC}</span>}</>}
                {change !== null && <><span aria-hidden>›</span><span aria-current={focus ? undefined : "page"}>{change || NO_SPEC}</span></>}
              </nav>
            )}
            <div className="flex flex-wrap items-center gap-1">
              {NODE_ORDER.filter((s) => counts.states[s]).map((s) => (
                <Badge key={s} size="sm" tone={NODE[s].tone} dot title={NODE[s].hint}>{counts.states[s]} {NODE[s].label.toLowerCase()}</Badge>
              ))}
              {counts.lead > 0 && <Badge size="sm" tone="warning">{counts.lead} waiting for lead</Badge>}
              <Said said={pilot.said} className="max-w-[60ch] truncate" />
            </div>
            <div className="ml-auto flex flex-wrap items-center gap-1">
              {picked && picked.id !== focus?.id && <Button size="sm" variant="secondary" onClick={() => navigate({ focus: picked.id, steps: null, change })}>Show its chain</Button>}
              {focus && <>
                <span className="text-[11.5px] text-muted-foreground">Chain of {focus.id} · {steps} steps</span>
                <Button size="sm" variant="secondary" disabled={!canWiden} onClick={() => navigate({ steps: String(steps + 1) })}>Widen chain</Button>
                <Button size="sm" variant="ghost" onClick={() => navigate({ focus: null, steps: null })}>Exit focus</Button>
              </>}
              {hasCanvas && <>
                <Button size="sm" variant="ghost" onClick={() => setZoom((z) => Math.max(MIN_ZOOM, z - 0.15))} aria-label="Zoom out">−</Button>
                <span className="w-10 text-center text-[11.5px] tabular-nums text-muted-foreground">{Math.round(zoom * 100)}%</span>
                <Button size="sm" variant="ghost" onClick={() => setZoom((z) => Math.min(MAX_ZOOM, z + 0.15))} aria-label="Zoom in">+</Button>
                <Button size="sm" variant="secondary" onClick={() => fit()}>Fit</Button>
              </>}
            </div>
          </div>

          {!visible.length ? <GraphEmpty title={g.total ? "No tasks match this view" : "No tasks yet"} /> : canvas ? (
            <div key={levelKey} ref={box} tabIndex={0} aria-label="Scroll graph canvas"
              onPointerDown={(e) => {
                if (e.pointerType === "touch" || (e.target as Element).closest("button") || e.button !== 0) return;
                const el = e.currentTarget;
                drag.current = { x: e.clientX, y: e.clientY, left: el.scrollLeft, top: el.scrollTop };
                el.setPointerCapture(e.pointerId);
              }}
              onPointerMove={(e) => {
                const d = drag.current;
                if (!d) return;
                e.currentTarget.scrollLeft = d.left - (e.clientX - d.x);
                e.currentTarget.scrollTop = d.top - (e.clientY - d.y);
              }}
              onLostPointerCapture={() => (drag.current = null)}
              className="kn-scroll dag-canvas relative min-h-0 flex-1 cursor-grab overflow-auto active:cursor-grabbing">
              <div style={{ width: canvas.width * zoom, height: canvas.height * zoom }} className="relative overflow-hidden">
                <div style={{ width: canvas.width, height: canvas.height, transform: "scale(" + zoom + ")", transformOrigin: "0 0" }} className="relative">
                  {groupedLayout && <>
                    <Edges laid={groupedLayout} />
                    {[...groupedLayout.placed.values()].map((p) => (
                      <GroupCard key={p.node.id} p={p} compact={area !== null} onPick={() => navigate(area === null ? { area: p.node.id } : { change: p.node.id }, null)} />
                    ))}
                  </>}
                  {taskLayout && <>
                    <Edges laid={taskLayout} rel={rel} stateOf={tileState} />
                    {[...taskLayout.placed.values()].map((p) => p.node.stub
                      ? <DependencyStub key={p.node.id} p={p} onPick={() => pick(p.node.task, true)} />
                      : <div key={p.node.id} onPointerEnter={() => setHover(p.node.id)} onPointerLeave={() => setHover(null)}>
                          <NodeCard p={p} now={now} scope={scope} selected={picked?.id === p.node.id} dim={!!rel && !rel.has(p.node.id)} onPick={() => picked?.id === p.node.id ? close() : pick(p.node.task)} />
                        </div>)}
                  </>}
                </div>
              </div>
            </div>
          ) : mode === "now" ? <NowList key={levelKey} nodes={visible} graphNodes={g.nodes} picked={picked?.id} scope={scope} pick={pick} />
            : <TaskTable key={JSON.stringify([levelKey, state, agent, spec, q])} rows={rows} picked={picked?.id} now={now} scope={scope} pick={pick} />}
        </div>
        {picked && <TaskDetail key={picked.id} {...{ g, picked, project, now, scope, openSpec, close }} pick={(id) => { const n = byId.get(id); if (n) pick(n, large && !focus && mode === "graph"); }} />}
      </div>
    </div>
  );
}
