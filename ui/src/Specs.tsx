import { useMemo, useState } from "react";
import { Stepper } from "@/components/arc/stepper/stepper";
import { Timeline } from "@/components/arc/timeline/timeline";
import { Badge } from "@/components/ui/knowns/badge";
import { Button } from "@/components/ui/knowns/button";
import { Empty } from "@/components/ui/knowns/empty";
import { Input } from "@/components/ui/knowns/input";
import { Progress } from "@/components/ui/knowns/progress";
import { SegmentedControl } from "@/components/ui/knowns/segmented-control";
import { Sheet } from "@/components/ui/knowns/sheet";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/knowns/tabs";
import { cn } from "@/lib/knowns/utils";
import { ago, dateTime, useJson, viewRoute, type Change, type ChangeDetail, type Delta, type Requirement, type SpecDetail, type SpecsState, type SpecSummary, type StageId, type Worker } from "./api";
import { AgentLogo, Prose } from "./Chat";
import { AgentPicker, NoteField, Said, useAct } from "./Controls";
import { Arc, Cmd, NODE, PageBar, Section, STAGE, Svg, type TeamScope } from "./kit";

const OPS: Record<string, { label: string; sign: string; tone: "success" | "info" | "danger" | "neutral" }> = {
  added: { label: "Added", sign: "+", tone: "success" },
  modified: { label: "Changed", sign: "~", tone: "info" },
  removed: { label: "Removed", sign: "−", tone: "danger" },
  renamed: { label: "Renamed", sign: "→", tone: "neutral" },
};

const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;

/** The agent that has a change, with its logo; a click opens its chat. */
function Owner({ name, scope, small }: { name: string; scope: TeamScope; small?: boolean }) {
  if (!name) return <span className="text-muted-foreground">Nobody yet</span>;
  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        if (scope.team[name]) scope.onPick(name);
      }}
      title={scope.team[name] ? `Open ${name}'s chat` : `${name} is not on the team any more`}
      className={cn("inline-flex min-w-0 cursor-pointer items-center gap-1.5 font-medium text-foreground underline-offset-2 hover:underline", small && "text-[12px]")}
    >
      {scope.team[name] && <AgentLogo backend={scope.team[name]} size="sm" className={small ? "size-5 p-[3px]" : undefined} />}
      <span className="truncate">{name}</span>
    </button>
  );
}

const workerLine = (w: Worker) =>
  [w.agent, w.owner ? "has it" : "", w.tasks?.length ? `${w.tasks.length} graph task${w.tasks.length === 1 ? "" : "s"}` : "", w.active ? "working on it now" : "", w.known ? "" : "no longer on the team"].filter(Boolean).join(" · ");

/** The agents on a change, as their logos: a ring and "working" while one is in a turn on it. */
function Workers({ workers }: { workers: Worker[] }) {
  if (!workers.length) return <span>Nobody is on it</span>;
  const active = workers.filter((w) => w.active).length;
  return (
    <span className="flex min-w-0 items-center gap-1.5" title={workers.map(workerLine).join("\n")}>
      <span className="flex flex-none -space-x-1.5">
        {workers.slice(0, 4).map((w) => (
          <span key={w.agent} className={cn("relative rounded-full bg-card", w.active && "z-10 ring-2 ring-sky-500")}>
            {w.known ? <AgentLogo backend={w.backend} size="sm" className="size-5 p-[3px]" /> : <span className="grid size-5 place-items-center rounded-full border border-border bg-muted text-[9px]">?</span>}
          </span>
        ))}
      </span>
      <span className="min-w-0 truncate text-foreground/90">
        {workers[0].agent}
        {workers.length > 1 ? ` +${workers.length - 1}` : ""}
      </span>
      {active > 0 && (
        <span className="flex flex-none items-center gap-1 text-sky-600 dark:text-sky-400">
          <span aria-hidden className="size-1.5 animate-pulse rounded-full bg-sky-500 motion-reduce:animate-none" />
          working
        </span>
      )}
    </span>
  );
}

/** What a change does to the specs, as chips: `user-auth +2 ~1`. */
function DeltaChips({ deltas }: { deltas: Delta[] }) {
  if (!deltas.length) return null;
  return (
    <span className="flex flex-wrap gap-1">
      {deltas.slice(0, 3).map((d) => (
        <Badge key={d.capability} size="sm" variant="outline" title={`Capability ${d.capability}`}>
          <span className="font-mono text-[11px]">{d.capability}</span>
          <span className="ml-1 tabular-nums text-muted-foreground">
            {Object.entries(d.counts)
              .filter(([, n]) => n)
              .map(([op, n]) => `${OPS[op]?.sign ?? ""}${n}`)
              .join(" ")}
          </span>
        </Badge>
      ))}
      {deltas.length > 3 && <Badge size="sm" variant="outline">+{deltas.length - 3}</Badge>}
    </span>
  );
}

function ChangeCard({ c, now, scope, selected, onOpen }: { c: Change; now: number; scope: TeamScope; selected: boolean; onOpen: () => void }) {
  const { done, total } = c.tasks;
  const movable = !!scope.controls && !c.archived;
  return (
    <li>
      <div
        role="button"
        tabIndex={0}
        draggable={movable}
        onDragStart={(e) => {
          e.dataTransfer.setData("text/x-change", c.name);
          e.dataTransfer.effectAllowed = "move";
        }}
        title={movable ? "Open it, or drag it to another column" : undefined}
        onClick={onOpen}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onOpen())}
        aria-pressed={selected}
        className={cn(
          "flex cursor-pointer flex-col gap-2.5 rounded-xl border border-border bg-card px-3.5 py-3 text-left shadow-xs transition-colors hover:border-foreground/25 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foreground",
          selected && "border-foreground/40",
        )}
      >
        <div className="flex flex-col gap-0.5">
          <p className="m-0 line-clamp-2 text-[13px] font-medium leading-snug">{c.title}</p>
          <p className="m-0 truncate font-mono text-[11px] text-muted-foreground">{c.name}</p>
        </div>
        {c.why && <p className="m-0 line-clamp-2 text-[12.5px] leading-relaxed text-muted-foreground">{c.why}</p>}
        {total > 0 ? (
          <Progress aria-label={`${done} of ${total} tasks done`} value={done} max={total} size="sm" tone={done >= total ? "success" : "neutral"} format={() => `${done}/${total}`} />
        ) : (
          !c.archived && <p className="m-0 text-[11.5px] text-muted-foreground">No tasks written yet</p>
        )}
        <DeltaChips deltas={c.deltas} />
        <div className="flex items-center gap-2 text-[11.5px] text-muted-foreground">
          <Workers workers={c.workers ?? []} />
          {c.draft && !c.archived && (
            <Badge size="sm" tone="warning" title="Planning files are still missing: a proposal, tasks, and a requirement delta.">
              Draft
            </Badge>
          )}
          <span className="ml-auto flex-none tabular-nums">{c.archived ? c.id.slice(0, 10) : ago(c.updated, now)}</span>
        </div>
      </div>
    </li>
  );
}

/** A scenario step with its keyword set apart: WHEN, THEN, AND, GIVEN. */
function Step({ text }: { text: string }) {
  const m = text.replace(/\*\*/g, "").match(/^(WHEN|THEN|AND|GIVEN)\b\s*(.*)$/i);
  if (!m) return <li className="text-foreground/85">{text.replace(/\*\*/g, "")}</li>;
  return (
    <li className="grid grid-cols-[44px_minmax(0,1fr)] gap-2">
      <span className="font-mono text-[10.5px] font-medium uppercase leading-[1.7] tracking-wide text-muted-foreground">{m[1]}</span>
      <span className="text-foreground/85">{m[2]}</span>
    </li>
  );
}

function RequirementCard({ r, op }: { r: Requirement; op?: string }) {
  const kind = op ? OPS[op.toLowerCase()] : null;
  return (
    <article className="rounded-xl border border-border bg-card">
      <header className="flex items-start gap-2 px-4 pt-3">
        <h4 className="m-0 min-w-0 flex-1 text-[13px] font-semibold leading-snug">{r.name}</h4>
        {kind && <Badge size="sm" tone={kind.tone}>{kind.label}</Badge>}
      </header>
      {r.text && <p className="m-0 whitespace-pre-wrap px-4 pt-1.5 text-[13px] leading-relaxed text-foreground/85">{r.text}</p>}
      <div className="flex flex-col gap-2 px-4 pb-3.5 pt-3">
        {r.scenarios.map((s, i) => (
          <div key={i} className="rounded-lg bg-muted/40 px-3 py-2">
            <p className="m-0 text-[12px] font-medium">{s.name}</p>
            <ul className="m-0 mt-1 flex list-none flex-col gap-0.5 p-0 text-[12.5px] leading-relaxed">
              {s.steps.map((t, j) => (
                <Step key={j} text={t} />
              ))}
            </ul>
          </div>
        ))}
        {r.scenarios.length === 0 && op?.toUpperCase() !== "REMOVED" && op?.toUpperCase() !== "RENAMED" && <p className="m-0 text-[12px] text-amber-700 dark:text-amber-400">No scenario yet: every requirement needs one.</p>}
      </div>
    </article>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[110px_minmax(0,1fr)] gap-3 border-b border-border py-2 text-[13px] last:border-b-0">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="m-0 min-w-0 break-words">{children}</dd>
    </div>
  );
}

/** Everyone on a change, with what ties each to it. */
function People({ workers, scope, project }: { workers: Worker[]; scope: TeamScope; project: string }) {
  if (!workers.length) return <p className="m-0 text-[12.5px] text-muted-foreground">Nobody yet. Give it to an agent, or add work-graph tasks that implement it.</p>;
  return (
    <ul className="m-0 flex list-none flex-col rounded-xl border border-border p-0">
      {workers.map((w) => (
        <li key={w.agent} className="flex flex-wrap items-center gap-x-2 gap-y-1 border-b border-border px-3.5 py-2 text-[13px] last:border-b-0">
          <Owner name={w.agent} scope={scope} />
          {w.active && <Badge size="sm" tone="info" dot>working on it now</Badge>}
          {w.owner && <Badge size="sm" variant="outline">has it</Badge>}
          {!w.known && <Badge size="sm" tone="warning">not on the team any more</Badge>}
          {(w.tasks ?? []).map((t) => (
            <a key={`${t.graph}/${t.node}`} href={viewRoute(project, "graph", t.graph, t.node)} title={`${t.title}: ${NODE[t.state].label}`} className="no-underline">
              <Badge size="sm" tone={NODE[t.state].tone}>task {t.node} · {NODE[t.state].label.toLowerCase()}</Badge>
            </a>
          ))}
          {w.touched && !w.owner && !(w.tasks ?? []).length && <span className="text-[12px] text-muted-foreground">ticked or moved it</span>}
        </li>
      ))}
    </ul>
  );
}

/** Move a change on the board and say who has it. Each move tells the lead; some wake an agent. */
function ChangeControls({ c, scope, project, stages }: { c: Change; scope: TeamScope; project: string; stages: SpecsState["stages"] }) {
  const [note, setNote] = useState("");
  const { run, busy, said } = useAct(project);
  const go = async (action: string, body: Record<string, unknown>) => (await run(action, { change: c.name, note, ...body })) && setNote("");
  return (
    <div className="flex flex-col gap-2.5 rounded-xl border border-border p-3">
      <div className="flex flex-wrap items-center gap-1.5">
        {stages.map((s) => (
          <Button key={s.id} size="sm" variant={c.stage === s.id ? "primary" : "secondary"} disabled={!!busy || c.stage === s.id} onClick={() => go("spec_stage", { stage: s.id })}>
            {s.label}
          </Button>
        ))}
        {c.stage_source === "set" && (
          <Button size="sm" variant="ghost" disabled={!!busy} onClick={() => go("spec_stage", { stage: "auto" })} title="Let its stage follow its ticked tasks again">
            Follow its tasks
          </Button>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[12.5px] text-muted-foreground">Owner</span>
        <AgentPicker agents={scope.agents ?? []} value={c.assignee} onPick={(name) => go("spec_assign", { agent: name })} className="w-52" disabled={!!busy} />
        <NoteField value={note} onChange={setNote} placeholder="A note that goes with the move or the hand-over" />
      </div>
      <Said said={said} />
      {!said && <p className="m-0 text-[11.5px] leading-relaxed text-muted-foreground">Giving it to an agent briefs that agent. Moving it to In progress wakes its owner. Every move goes to the lead's inbox.</p>}
    </div>
  );
}

function ChangeBody({ c, d, now, scope, project, stages }: { c: Change; d: ChangeDetail | null; now: number; scope: TeamScope; project: string; stages: SpecsState["stages"] }) {
  const [tab, setTab] = useState("overview");
  const ticks = useAct(project);
  const reqs = c.deltas.reduce((n, x) => n + Object.values(x.counts).reduce((a, b) => a + b, 0), 0);
  const at = stages.findIndex((s) => s.id === c.stage);
  const events = (d?.history ?? []).map((h, i) => ({
    id: `${h.ts}-${i}`,
    at: h.ts * 1000,
    actor: h.by,
    title: h.stage ? (h.stage === "auto" ? "let it follow its tasks again" : `moved it to ${STAGE[h.stage as StageId]?.label ?? h.stage}`) : h.assignee ? (h.assignee === "auto" ? "took nobody off it" : `gave it to ${h.assignee}`) : h.note || "updated it",
    meta: h.stage || h.assignee ? h.note || undefined : undefined,
    tone: h.stage === "done" ? ("success" as const) : ("neutral" as const),
  }));
  return (
    <div className="flex flex-col gap-4 pb-5">
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList aria-label="Parts of this change">
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="tasks" badge={c.tasks.total ? `${c.tasks.done}/${c.tasks.total}` : undefined}>Tasks</TabsTrigger>
          <TabsTrigger value="requirements" badge={reqs || undefined}>Requirements</TabsTrigger>
          {c.has.design && <TabsTrigger value="design">Design</TabsTrigger>}
        </TabsList>
      </Tabs>

      {tab === "overview" && (
        <div className="flex flex-col gap-5">
          <Arc>
            <Stepper label="Where this change is on the board" steps={stages.map((s) => ({ id: s.id, label: s.label }))} current={c.stage === "done" ? stages.length : Math.max(0, at)} details="current" completeLabel={c.archived ? "Archived into the specs" : "Done"} />
          </Arc>
          {scope.controls && !c.archived && <ChangeControls c={c} scope={scope} project={project} stages={stages} />}
          {!c.archived && (
            <Section title="Who is on it">
              <People workers={c.workers ?? []} scope={scope} project={project} />
            </Section>
          )}
          <dl className="m-0">
            <Fact label="Stage">
              {STAGE[c.stage].label}
              <span className="text-muted-foreground"> · {c.stage_source === "tasks" ? "follows its tasks" : c.stage_source === "archived" ? "archived into the specs" : "set on the board"}</span>
            </Fact>
            <Fact label="Planning">
              <span className="flex flex-wrap gap-1.5">
                {(["proposal", "specs", "design", "tasks"] as const).map((k) => (
                  <Badge key={k} size="sm" tone={c.has[k] ? "success" : k === "design" ? "neutral" : "warning"} variant={c.has[k] ? "soft" : "outline"}>
                    {k === "specs" ? "requirements" : k}
                    {c.has[k] ? "" : k === "design" ? " (optional)" : " missing"}
                  </Badge>
                ))}
              </span>
            </Fact>
            {c.created && <Fact label="Created">{c.created}</Fact>}
            <Fact label="Last change">{dateTime(c.updated)}</Fact>
            {d && <Fact label="Folder"><span className="font-mono text-[12px]">{d.path}</span></Fact>}
          </dl>
          {d?.proposal.trim() ? (
            <>
              {c.why && <Section title="Why"><Prose text={c.why} ts={0} quiet /></Section>}
              {d.what && <Section title="What changes"><Prose text={d.what} ts={0} quiet /></Section>}
              {d.impact && <Section title="Impact"><Prose text={d.impact} ts={0} quiet /></Section>}
            </>
          ) : (
            d && <Empty size="sm" bordered title="No proposal yet" description="proposal.md says why the change is needed and what it changes." />
          )}
          {events.length > 0 && (
            <Section title="On the board">
              <Arc>
                <Timeline label="How this change moved on the board" events={events} now={now * 1000} timeZone={zone} scrollToNew={false} />
              </Arc>
            </Section>
          )}
          {!c.archived && (
            <Section title="The lead's commands">
              <Cmd>
                team -p {project} spec archive {c.name}{"\n"}team -p {project} dag new -g {c.name.slice(0, 24)} --from-spec {c.name}
              </Cmd>
            </Section>
          )}
        </div>
      )}

      {tab === "tasks" && (
        <div className="flex flex-col gap-4">
          {c.tasks.total > 0 && <Progress label="Tasks done" value={c.tasks.done} max={c.tasks.total} tone={c.tasks.done >= c.tasks.total ? "success" : "neutral"} format={(v) => `${v} of ${c.tasks.total}`} />}
          {d?.task_groups.map((g, i) => (
            <Section key={i} title={g.title || "Tasks"} aside={`${g.tasks.filter((t) => t.done).length}/${g.tasks.length}`}>
              <ul className="m-0 flex list-none flex-col rounded-xl border border-border p-0">
                {g.tasks.map((t) => (
                  <li
                    key={t.id}
                    role={scope.controls && !c.archived ? "checkbox" : undefined}
                    aria-checked={scope.controls && !c.archived ? t.done : undefined}
                    tabIndex={scope.controls && !c.archived ? 0 : undefined}
                    title={scope.controls && !c.archived ? (t.done ? "Untick this task" : "Tick this task") : undefined}
                    onClick={() => scope.controls && !c.archived && !ticks.busy && ticks.run("spec_task", { change: c.name, task: t.id, done: !t.done })}
                    onKeyDown={(e) => (e.key === " " || e.key === "Enter") && scope.controls && !c.archived && (e.preventDefault(), ticks.run("spec_task", { change: c.name, task: t.id, done: !t.done }))}
                    className={cn("flex items-start gap-2.5 border-b border-border px-3.5 py-2 text-[13px] last:border-b-0", scope.controls && !c.archived && "cursor-pointer hover:bg-muted/40")}
                    style={{ paddingLeft: 14 + t.depth * 18 }}
                  >
                    <Svg className={cn("mt-0.5", t.done ? "text-emerald-600 dark:text-emerald-400" : "text-muted-foreground/60")}>
                      {t.done ? (
                        <>
                          <circle cx="8" cy="8" r="6.2" />
                          <path d="M5.4 8.2l1.8 1.8 3.4-3.7" />
                        </>
                      ) : (
                        <circle cx="8" cy="8" r="6.2" />
                      )}
                    </Svg>
                    <span className="w-8 flex-none font-mono text-[11.5px] leading-[1.7] text-muted-foreground">{t.id}</span>
                    <span className={cn("min-w-0 flex-1 leading-relaxed", t.done && "text-muted-foreground line-through")}>{t.text}</span>
                  </li>
                ))}
              </ul>
            </Section>
          ))}
          <Said said={ticks.said} />
          {d && d.task_groups.length === 0 && <Empty size="sm" bordered title="No tasks yet" description="tasks.md lists the work as `- [ ] 1.1 …` lines. Agents tick them with `team spec task`." />}
        </div>
      )}

      {tab === "requirements" && (
        <div className="flex flex-col gap-5">
          {d?.deltas.map((dl) => (
            <Section key={dl.capability} title={`Capability ${dl.capability}`}>
              {dl.purpose && <p className="m-0 text-[12.5px] leading-relaxed text-muted-foreground">{dl.purpose}</p>}
              {(dl.ops ?? []).flatMap((o) => o.requirements.map((r, i) => <RequirementCard key={`${o.op}-${i}`} r={r} op={o.op} />))}
            </Section>
          ))}
          {d && d.deltas.length === 0 && <Empty size="sm" bordered title="No requirement changes" description="A change says what it adds, changes or removes in specs/<capability>/spec.md inside its folder." />}
        </div>
      )}

      {tab === "design" && d && <Prose text={d.design} ts={0} quiet />}
      {!d && <p className="m-0 text-[12.5px] text-muted-foreground">Reading the files…</p>}
    </div>
  );
}

function SpecBody({ s, d, onChange }: { s: SpecSummary; d: SpecDetail | null; onChange: (id: string) => void }) {
  return (
    <div className="flex flex-col gap-5 pb-5">
      {s.purpose && <Section title="Purpose"><p className="m-0 text-[13px] leading-relaxed">{s.purpose}</p></Section>}
      {s.changes && s.changes.length > 0 && (
        <Section title="Being changed by">
          <span className="flex flex-wrap gap-1.5">
            {s.changes.map((id) => (
              <Badge key={id} tone="info" onClick={() => onChange(id)}>{id}</Badge>
            ))}
          </span>
        </Section>
      )}
      <Section title="Requirements" aside={`${s.requirements} · ${s.scenarios} scenarios`}>
        {d?.items.map((r, i) => <RequirementCard key={i} r={r} />)}
        {d && d.items.length === 0 && <Empty size="sm" bordered title="No requirements yet" description="They arrive when a change that adds them is archived." />}
        {!d && <p className="m-0 text-[12.5px] text-muted-foreground">Reading the file…</p>}
      </Section>
      {d && <p className="m-0 break-all font-mono text-[11.5px] text-muted-foreground">{d.path}</p>}
    </div>
  );
}

/** The project's OpenSpec folder as a board: changes by stage, and the specs they change. */
export function Specs({ project, specs, item, scope, open, now }: { project: string; specs: SpecsState | null; item: string[]; scope: TeamScope; open: (...item: string[]) => void; now: number }) {
  const kind = item[0] === "spec" ? "spec" : item[0] === "change" ? "change" : null;
  const id = item.slice(1).join("/");
  const [tab, setTab] = useState(kind === "spec" ? "specs" : "board");
  const [find, setFind] = useState("");
  const [allDone, setAllDone] = useState(false);
  const q = find.trim().toLowerCase();
  const changes = useMemo(() => (specs?.changes ?? []).filter((c) => !q || `${c.id} ${c.title} ${c.why} ${c.assignee} ${c.deltas.map((d) => d.capability).join(" ")}`.toLowerCase().includes(q)), [specs, q]);
  const list = useMemo(() => (specs?.specs ?? []).filter((s) => !q || `${s.id} ${s.title} ${s.purpose}`.toLowerCase().includes(q)), [specs, q]);
  const change = kind === "change" ? specs?.changes.find((c) => c.id === id) : undefined;
  const spec = kind === "spec" ? specs?.specs.find((s) => s.id === id) : undefined;
  const stamp = change?.updated ?? spec?.updated ?? 0;
  const { data } = useJson<ChangeDetail | SpecDetail>(change || spec ? `/api/spec?project=${encodeURIComponent(project)}&kind=${kind}&id=${encodeURIComponent(id)}` : null, stamp);
  const active = (specs?.changes ?? []).filter((c) => !c.archived);
  const board = useAct(project);
  const [over, setOver] = useState<string | null>(null);
  const drop = (stage: StageId) => (e: React.DragEvent) => {
    e.preventDefault();
    setOver(null);
    const name = e.dataTransfer.getData("text/x-change");
    const c = specs?.changes.find((x) => x.name === name && !x.archived);
    if (c && c.stage !== stage) board.run("spec_stage", { change: name, stage });
  };

  if (!specs) return <div className="p-6 text-[13px] text-muted-foreground">Reading the specs…</div>;
  if (!specs.initialized)
    return (
      <div className="grid h-full place-items-center p-6">
        <Empty title="This project has no specs yet" description="Specs say what the system does; changes propose what to add or alter, with tasks an agent can tick off. They live in the project's openspec folder.">
          <div className="mt-3 w-full max-w-md text-left">
            <Cmd>
              team -p {project} spec init{"\n"}team -p {project} spec new add-login --title "Add login" --why "…" --capability user-auth
            </Cmd>
          </div>
        </Empty>
      </div>
    );

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PageBar
        title="Specs"
        note={
          <>
            <span className="tabular-nums">{active.length} open change{active.length === 1 ? "" : "s"}</span>
            <span aria-hidden>·</span>
            <span className="tabular-nums">{specs.specs.length} spec{specs.specs.length === 1 ? "" : "s"}</span>
            <span className="hidden truncate font-mono text-[11.5px] xl:inline" title="The OpenSpec folder">{specs.root}</span>
          </>
        }
      >
        <Said said={board.said} className="max-w-[40ch] truncate" />
        <Input size="sm" type="search" value={find} onChange={(e) => setFind(e.target.value)} placeholder="Find a change or a spec" aria-label="Find a change or a spec" className="w-56" />
        <SegmentedControl
          size="sm"
          aria-label="What to show"
          value={tab}
          onValueChange={setTab}
          options={[
            { value: "board", label: "Board" },
            { value: "specs", label: `Specs (${specs.specs.length})` },
          ]}
        />
      </PageBar>

      {tab === "board" ? (
        <div className="kn-scroll min-h-0 flex-1 overflow-auto">
          <div className="flex h-full min-w-max gap-3 p-4">
            {specs.stages.map((s) => {
              const rows = changes.filter((c) => c.stage === s.id).sort((a, b) => (s.id === "done" ? b.id.localeCompare(a.id) : b.updated - a.updated));
              const shown = s.id === "done" && !allDone ? rows.slice(0, 10) : rows;
              return (
                <section
                  key={s.id}
                  aria-label={s.label}
                  onDragOver={(e) => {
                    if (!scope.controls || !e.dataTransfer.types.includes("text/x-change")) return;
                    e.preventDefault();
                    setOver(s.id);
                  }}
                  onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget as Node) && setOver(null)}
                  onDrop={drop(s.id)}
                  className={cn("flex h-full w-[272px] flex-none flex-col rounded-2xl bg-muted/40 transition-shadow", over === s.id && "ring-2 ring-foreground/30")}
                >
                  <h3 className="m-0 flex h-10 flex-none items-center gap-2 px-3.5 text-[12.5px] font-medium">
                    <span aria-hidden className={cn("size-2 rounded-full", STAGE[s.id].dot)} />
                    {s.label}
                    <span className="tabular-nums text-muted-foreground">{rows.length}</span>
                  </h3>
                  <ul className="kn-scroll m-0 flex min-h-0 flex-1 list-none flex-col gap-2 overflow-y-auto px-2 pb-2">
                    {shown.map((c) => (
                      <ChangeCard key={c.id} c={c} now={now} scope={scope} selected={change?.id === c.id} onOpen={() => open("change", c.id)} />
                    ))}
                    {rows.length === 0 && <li className="rounded-xl border border-dashed border-border px-3 py-6 text-center text-[12px] text-muted-foreground">{q ? "Nothing matches" : "Nothing here"}</li>}
                    {rows.length > shown.length && (
                      <li>
                        <button type="button" onClick={() => setAllDone(true)} className="w-full cursor-pointer rounded-lg px-3 py-1.5 text-[12px] text-muted-foreground hover:bg-muted hover:text-foreground">
                          Show {rows.length - shown.length} more
                        </button>
                      </li>
                    )}
                  </ul>
                </section>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="kn-scroll min-h-0 flex-1 overflow-y-auto p-4">
          {list.length === 0 ? (
            <Empty size="sm" title={q ? "No spec matches" : "No specs yet"} description="A spec appears when the first change that adds its requirements is archived (`team spec archive`)." />
          ) : (
            <ul className="m-0 grid list-none grid-cols-[repeat(auto-fill,minmax(280px,1fr))] gap-3 p-0">
              {list.map((s) => (
                <li key={s.id}>
                  <button type="button" onClick={() => open("spec", s.id)} className="flex h-full w-full cursor-pointer flex-col gap-2 rounded-2xl border border-border bg-card px-4 py-3.5 text-left shadow-xs transition-colors hover:border-foreground/25">
                    <span className="font-mono text-[12.5px] font-medium">{s.id}</span>
                    <span className="line-clamp-3 text-[12.5px] leading-relaxed text-muted-foreground">{s.purpose || "No purpose written yet."}</span>
                    <span className="mt-auto flex flex-wrap items-center gap-1.5 pt-1 text-[11.5px] text-muted-foreground">
                      <Badge size="sm" variant="outline">{s.requirements} requirement{s.requirements === 1 ? "" : "s"}</Badge>
                      <Badge size="sm" variant="outline">{s.scenarios} scenario{s.scenarios === 1 ? "" : "s"}</Badge>
                      {s.changes && s.changes.length > 0 && <Badge size="sm" tone="info" dot>{s.changes.length} change{s.changes.length === 1 ? "" : "s"} open</Badge>}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      <Sheet
        open={!!(change || spec)}
        onOpenChange={(v) => !v && open()}
        side="right"
        size="lg"
        className="w-[min(46rem,calc(100vw-2rem))]"
        title={change ? change.title : spec ? spec.id : ""}
        description={
          change ? (
            <span className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-[12px]">{change.id}</span>
              <Badge size="sm" tone={STAGE[change.stage].tone} dot>{STAGE[change.stage].label}</Badge>
              {change.draft && !change.archived && <Badge size="sm" tone="warning">Draft</Badge>}
            </span>
          ) : spec ? (
            spec.title
          ) : undefined
        }
      >
        {change && <ChangeBody key={change.id} c={change} d={data && "task_groups" in data ? data : null} now={now} scope={scope} project={project} stages={specs.stages} />}
        {spec && <SpecBody s={spec} d={data && "items" in data ? data : null} onChange={(cid) => open("change", cid)} />}
      </Sheet>
    </div>
  );
}
