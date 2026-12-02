import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Badge } from "@/components/ui/knowns/badge";
import { Button } from "@/components/ui/knowns/button";
import { Combobox } from "@/components/ui/knowns/combobox";
import { Empty } from "@/components/ui/knowns/empty";
import { Progress } from "@/components/ui/knowns/progress";
import { SegmentedControl } from "@/components/ui/knowns/segmented-control";
import { cn } from "@/lib/knowns/utils";
import { clock, dateTime, span, type Graph, type GraphNode, type GraphsState, type NodeState } from "./api";
import { AgentLogo, Prose } from "./Chat";
import { AgentPicker, NoteField, Said, useAct } from "./Controls";
import { Cmd, NODE, NODE_ORDER, NodeGlyph, PageBar, Section, Svg, type TeamScope } from "./kit";

/* ── Layout: tasks in columns, each to the right of everything it depends on ── */

const W = 240;
const H = 88;
const GAP_X = 72;
const GAP_Y = 18;
const PAD = 28;

interface Placed {
  node: GraphNode;
  x: number;
  y: number;
}

interface Laid {
  placed: Map<string, Placed>;
  edges: { from: string; to: string }[];
  width: number;
  height: number;
}

function layout(nodes: GraphNode[]): Laid {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const deps = new Map(nodes.map((n) => [n.id, n.deps.filter((d) => byId.has(d))]));
  const users = new Map<string, string[]>(nodes.map((n) => [n.id, []]));
  for (const n of nodes) for (const d of deps.get(n.id)!) users.get(d)!.push(n.id);

  // Column = the longest chain of dependencies behind a task (worked out without recursion).
  const col = new Map<string, number>();
  const left = new Map(nodes.map((n) => [n.id, deps.get(n.id)!.length]));
  const free = nodes.filter((n) => !left.get(n.id)).map((n) => n.id);
  for (const id of free) col.set(id, 0);
  while (free.length) {
    const id = free.shift()!;
    for (const u of users.get(id)!) {
      col.set(u, Math.max(col.get(u) ?? 0, (col.get(id) ?? 0) + 1));
      left.set(u, left.get(u)! - 1);
      if (!left.get(u)) free.push(u);
    }
  }
  for (const n of nodes) if (!col.has(n.id)) col.set(n.id, 0); // only if the data has a cycle

  const cols: string[][] = [];
  for (const n of [...nodes].sort((a, b) => (a.created ?? 0) - (b.created ?? 0) || a.id.localeCompare(b.id))) (cols[col.get(n.id)!] ??= []).push(n.id);
  for (let i = 0; i < cols.length; i++) cols[i] ??= [];

  // Fewer crossings: order each column by where its neighbours sit, sweeping right then left.
  const row = new Map<string, number>();
  const index = () => cols.forEach((c) => c.forEach((id, i) => row.set(id, i)));
  index();
  const mean = (ids: string[], fallback: number) => (ids.length ? ids.reduce((s, id) => s + row.get(id)!, 0) / ids.length : fallback);
  for (let pass = 0; pass < 4; pass++) {
    for (let i = 1; i < cols.length; i++) {
      cols[i] = [...cols[i]].sort((a, b) => mean(deps.get(a)!, row.get(a)!) - mean(deps.get(b)!, row.get(b)!));
      index();
    }
    for (let i = cols.length - 2; i >= 0; i--) {
      cols[i] = [...cols[i]].sort((a, b) => mean(users.get(a)!, row.get(a)!) - mean(users.get(b)!, row.get(b)!));
      index();
    }
  }

  const tallest = Math.max(1, ...cols.map((c) => c.length));
  const placed = new Map<string, Placed>();
  cols.forEach((c, i) => {
    const top = PAD + ((tallest - c.length) * (H + GAP_Y)) / 2;
    c.forEach((id, j) => placed.set(id, { node: byId.get(id)!, x: PAD + i * (W + GAP_X), y: top + j * (H + GAP_Y) }));
  });
  const edges = nodes.flatMap((n) => deps.get(n.id)!.map((d) => ({ from: d, to: n.id })));
  return { placed, edges, width: PAD * 2 + cols.length * W + Math.max(0, cols.length - 1) * GAP_X, height: PAD * 2 + tallest * H + (tallest - 1) * GAP_Y };
}

/** Everything a task waits for, and everything that waits for it. */
function related(nodes: GraphNode[], id: string | null): Set<string> | null {
  if (!id) return null;
  const byId = new Map(nodes.map((n) => [n.id, n]));
  if (!byId.has(id)) return null;
  const out = new Set([id]);
  const up = (x: string) => byId.get(x)?.deps.forEach((d) => !out.has(d) && (out.add(d), up(d)));
  const down = (x: string) => nodes.forEach((n) => n.deps.includes(x) && !out.has(n.id) && (out.add(n.id), down(n.id)));
  up(id);
  down(id);
  return out;
}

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

function NodeCard({ p, now, scope, selected, dim, onPick }: { p: Placed; now: number; scope: TeamScope; selected: boolean; dim: boolean; onPick: () => void }) {
  const n = p.node;
  const s = NODE[n.state];
  const time = n.state === "running" && n.started ? span(now - n.started) : n.started && n.ended ? span(n.ended - n.started) : "";
  return (
    <button
      type="button"
      data-node={n.id}
      onClick={onPick}
      aria-pressed={selected}
      title={`${n.title}\n${s.label}: ${s.hint}`}
      style={{ left: p.x, top: p.y, width: W, height: H }}
      className={cn(
        "absolute flex cursor-pointer flex-col overflow-hidden rounded-xl border bg-card pl-4 pr-3 text-left shadow-xs transition-[opacity,border-color,box-shadow] duration-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foreground",
        selected ? "border-foreground/60 shadow-md" : "border-border hover:border-foreground/30",
        n.state === "running" && !selected && (n.stalled ? "border-amber-500/60" : "border-sky-500/50"),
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
        <span className={cn("min-w-0 truncate tabular-nums", n.stalled ? "text-amber-600 dark:text-amber-400" : s.ink)}>{n.stalled ? "Agent gone" : time || n.ready_note || s.label}</span>
      </span>
    </button>
  );
}

function Edges({ laid, rel }: { laid: Laid; rel: Set<string> | null }) {
  return (
    <svg width={laid.width} height={laid.height} className="pointer-events-none absolute left-0 top-0" aria-hidden>
      {laid.edges.map((e) => {
        const a = laid.placed.get(e.from)!;
        const b = laid.placed.get(e.to)!;
        const x1 = a.x + W;
        const y1 = a.y + H / 2;
        const x2 = b.x;
        const y2 = b.y + H / 2;
        const bend = Math.max(28, (x2 - x1) / 2);
        const d = `M${x1} ${y1} C${x1 + bend} ${y1} ${x2 - bend} ${y2} ${x2 - 5} ${y2}`;
        const on = !rel || (rel.has(e.from) && rel.has(e.to));
        const src = a.node.state;
        const flowing = b.node.state === "running" && (src === "done" || src === "skipped");
        const tone = src === "failed" || src === "blocked" ? "stroke-red-500/70" : src === "done" || src === "skipped" ? (flowing ? "stroke-sky-500" : "stroke-emerald-500/70") : "stroke-muted-foreground/35";
        return (
          <g key={`${e.from}>${e.to}`} className={cn("transition-opacity duration-200", on ? "opacity-100" : "opacity-15")}>
            <path d={d} fill="none" strokeWidth={rel && on ? 2 : 1.5} className={cn(tone, flowing && "dag-flow")} strokeDasharray={flowing ? "5 5" : src === "done" || src === "skipped" ? undefined : "3 4"} />
            <path d={`M${x2 - 6} ${y2 - 4} L${x2} ${y2} L${x2 - 6} ${y2 + 4}`} fill="none" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" className={tone} />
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

function Detail({ g, n, project, now, scope, pick, openSpec, close }: { g: Graph; n: GraphNode; project: string; now: number; scope: TeamScope; pick: (id: string) => void; openSpec: (id: string) => void; close: () => void }) {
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

/* ── The page ─────────────────────────────────────────────────────────── */

/** A project's work graphs: tasks, what each waits for, who has it and where it stands, live. */
export function GraphView({ project, graphs, item, scope, open, openSpec, now }: { project: string; graphs: GraphsState | null; item: string[]; scope: TeamScope; open: (...item: string[]) => void; openSpec: (id: string) => void; now: number }) {
  const all = graphs?.graphs ?? [];
  const g = all.find((x) => x.id === item[0]) ?? all[0];
  const picked = g?.nodes.find((n) => n.id === item[1]) ?? null;
  const [mode, setMode] = useState("graph");
  const [zoom, setZoom] = useState(1);
  const [hover, setHover] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const pilot = useAct(project);
  const laid = useMemo(() => layout(g?.nodes ?? []), [g]);
  const rel = useMemo(() => related(g?.nodes ?? [], picked?.id ?? hover), [g, picked?.id, hover]);
  const fitted = useRef<string | null>(null);

  const fit = () => {
    const el = box.current;
    if (!el || !laid.width) return;
    setZoom(Math.max(0.35, Math.min(1, (el.clientWidth - 8) / laid.width, (el.clientHeight - 8) / laid.height)));
  };
  // Fit a graph the first time it is shown; after that the zoom is the reader's.
  useLayoutEffect(() => {
    if (g && mode === "graph" && fitted.current !== g.id && box.current?.clientWidth) {
      fitted.current = g.id;
      fit();
    }
  });
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const wheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      setZoom((z) => Math.max(0.35, Math.min(1.6, z * (e.deltaY < 0 ? 1.1 : 0.9))));
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, [g?.id, mode]);

  // Drag the canvas to move around it.
  const drag = useRef<{ x: number; y: number; left: number; top: number } | null>(null);
  const down = (e: React.PointerEvent<HTMLDivElement>) => {
    if ((e.target as HTMLElement).closest("button") || e.button !== 0) return;
    const el = e.currentTarget;
    drag.current = { x: e.clientX, y: e.clientY, left: el.scrollLeft, top: el.scrollTop };
    el.setPointerCapture(e.pointerId);
  };
  const move = (e: React.PointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    if (!d) return;
    e.currentTarget.scrollLeft = d.left - (e.clientX - d.x);
    e.currentTarget.scrollTop = d.top - (e.clientY - d.y);
  };

  if (!graphs) return <div className="p-6 text-[13px] text-muted-foreground">Reading the work graphs…</div>;
  if (!g)
    return (
      <div className="grid h-full place-items-center p-6">
        <Empty title="No work graph yet" description="A work graph is a set of tasks with dependencies. With autopilot on, each task is briefed to its agent as soon as what it waits for is done, and a finished turn moves it on.">
          <div className="mt-3 w-full max-w-lg text-left">
            <Cmd>
              team -p {project} dag new --title "Ship login"{"\n"}team -p {project} dag add api --title "Build the API" --agent server-1{"\n"}team -p {project} dag add ui --title "Build the form" --dep api --agent web-1{"\n"}team -p {project} dag start
            </Cmd>
          </div>
        </Empty>
      </div>
    );

  const counts = NODE_ORDER.filter((s) => g.counts[s]);
  const rows = [...g.nodes].sort((a, b) => NODE_ORDER.indexOf(a.state) - NODE_ORDER.indexOf(b.state) || (a.created ?? 0) - (b.created ?? 0));
  const pick = (id: string) => open(g.id, id);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PageBar
        title="Work graph"
        note={
          all.length > 1 ? (
            <Combobox aria-label="Work graph" size="sm" className="w-60" value={g.id} onValueChange={(v) => v && open(v)} options={all.map((x) => ({ value: x.id, label: x.title, supportingText: `${x.done}/${x.total}`, keywords: x.id }))} />
          ) : (
            <span className="truncate font-medium text-foreground">{g.title}</span>
          )
        }
      >
        <div className="w-44">
          <Progress aria-label={`${g.done} of ${g.total} tasks done`} value={g.done} max={Math.max(1, g.total)} size="sm" tone={g.total && g.done >= g.total ? "success" : "neutral"} format={() => `${g.done}/${g.total}`} />
        </div>
        <Badge tone={g.autopilot ? "info" : "neutral"} dot title={g.autopilot ? "Ready tasks are briefed to their agents by themselves" : `Nothing starts by itself. Turn it on with: team -p ${project} dag start`}>
          Autopilot {g.autopilot ? "on" : "off"}
        </Badge>
        <Badge variant="outline" title={g.accept === "harness" ? "Valid harness reports move tasks forward" : g.auto_accept ? "A finished turn makes its task done" : "A finished turn waits to be accepted, here or with team dag done"}>
          {g.accept === "harness" ? "Harness reports" : g.auto_accept ? "Turns count as done" : "Each task is checked"}
        </Badge>
        {scope.controls && (
          <Button size="sm" variant={g.autopilot ? "secondary" : "primary"} loading={pilot.busy === "dag_autopilot"} onClick={() => pilot.run("dag_autopilot", { graph: g.id, on: !g.autopilot })} title={g.autopilot ? "Running tasks finish; nothing new is briefed" : "Brief every ready task's agent now, and each next one as it becomes ready"}>
            {g.autopilot ? "Pause autopilot" : "Start autopilot"}
          </Button>
        )}
        <SegmentedControl
          size="sm"
          aria-label="How to show the graph"
          value={mode}
          onValueChange={setMode}
          options={[
            { value: "graph", label: "Graph" },
            { value: "list", label: "List" },
          ]}
        />
      </PageBar>

      <div className="flex min-h-0 flex-1">
        <div className="relative flex min-w-0 flex-1 flex-col">
          <div className="flex flex-none flex-wrap items-center gap-1.5 border-b border-border px-5 py-2">
            {counts.map((s) => (
              <Badge key={s} size="sm" tone={NODE[s].tone} dot title={NODE[s].hint}>
                {g.counts[s]} {NODE[s].label.toLowerCase()}
              </Badge>
            ))}
            {g.total === 0 && <span className="text-[12.5px] text-muted-foreground">No tasks yet. Add one with: team -p {project} dag add NODE --title "…"</span>}
            <Said said={pilot.said} className="max-w-[60ch] truncate" />
            {mode === "graph" && g.total > 0 && (
              <span className="ml-auto flex items-center gap-1">
                <Button size="sm" variant="ghost" onClick={() => setZoom((z) => Math.max(0.35, z - 0.15))} aria-label="Zoom out">−</Button>
                <span className="w-10 text-center text-[11.5px] tabular-nums text-muted-foreground">{Math.round(zoom * 100)}%</span>
                <Button size="sm" variant="ghost" onClick={() => setZoom((z) => Math.min(1.6, z + 0.15))} aria-label="Zoom in">+</Button>
                <Button size="sm" variant="secondary" onClick={fit}>Fit</Button>
              </span>
            )}
          </div>

          {mode === "graph" ? (
            <div
              ref={box}
              onPointerDown={down}
              onPointerMove={move}
              onPointerUp={() => (drag.current = null)}
              onPointerCancel={() => (drag.current = null)}
              className="kn-scroll dag-canvas relative min-h-0 flex-1 cursor-grab overflow-auto active:cursor-grabbing"
            >
              <div style={{ width: laid.width * zoom, height: laid.height * zoom }} className="relative mx-auto">
                <div style={{ width: laid.width, height: laid.height, transform: `scale(${zoom})`, transformOrigin: "0 0" }} className="relative">
                  <Edges laid={laid} rel={rel} />
                  {[...laid.placed.values()].map((p) => (
                    <div key={p.node.id} onPointerEnter={() => setHover(p.node.id)} onPointerLeave={() => setHover(null)}>
                      <NodeCard p={p} now={now} scope={scope} selected={picked?.id === p.node.id} dim={!!rel && !rel.has(p.node.id)} onPick={() => (picked?.id === p.node.id ? open(g.id) : pick(p.node.id))} />
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <div className="kn-scroll min-h-0 flex-1 overflow-auto">
              <table className="w-full border-collapse text-left text-[13px]">
                <thead className="sticky top-0 z-10 bg-background">
                  <tr className="text-[11.5px] text-muted-foreground">
                    {["State", "Task", "Agent", "Waits for", "Spec", "Time"].map((h) => (
                      <th key={h} scope="col" className="border-b border-border px-4 py-2 font-medium first:pl-5">{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((n) => (
                    <tr key={n.id} onClick={() => pick(n.id)} aria-selected={picked?.id === n.id} className={cn("h-10 cursor-pointer border-b border-border hover:bg-muted/40", picked?.id === n.id && "bg-muted/60")}>
                      <td className="whitespace-nowrap px-4 pl-5">
                        <span className={cn("inline-flex items-center gap-1.5", NODE[n.state].ink)}>
                          <NodeGlyph state={n.state} />
                          {NODE[n.state].label}
                        </span>
                      </td>
                      <td className="max-w-[34ch] px-4">
                        <span className="block truncate font-medium">{n.title}</span>
                        <span className="block truncate font-mono text-[11px] text-muted-foreground">{n.id}</span>
                      </td>
                      <td className="px-4"><Who name={n.agent} scope={scope} /></td>
                      <td className="max-w-[26ch] truncate px-4 font-mono text-[11.5px] text-muted-foreground">{n.deps.join(", ") || "—"}</td>
                      <td className="px-4 font-mono text-[11.5px] text-muted-foreground">{n.spec || "—"}</td>
                      <td className="whitespace-nowrap px-4 tabular-nums text-muted-foreground">{n.state === "running" && n.started ? span(now - n.started) : n.started && n.ended ? span(n.ended - n.started) : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        {picked && <Detail key={picked.id} g={g} n={picked} project={project} now={now} scope={scope} pick={pick} openSpec={openSpec} close={() => open(g.id)} />}
      </div>
    </div>
  );
}
