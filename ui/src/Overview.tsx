import { useMemo, useState } from "react";
import { BarChart } from "@/components/arc/bar-chart/bar-chart";
import { DonutChart } from "@/components/arc/donut-chart/donut-chart";
import { MetricCard } from "@/components/arc/metric-card/metric-card";
import { UsageMeter } from "@/components/arc/usage-meter/usage-meter";
import { AgentFleet, type FleetAgent } from "@/components/ui/knowns/agent-fleet/agent-fleet";
import { AgentLanes } from "@/components/ui/knowns/agent-lanes/agent-lanes";
import { Badge } from "@/components/ui/knowns/badge";
import { Button } from "@/components/ui/knowns/button";
import { Empty } from "@/components/ui/knowns/empty";
import { Progress } from "@/components/ui/knowns/progress";
import { SegmentedControl } from "@/components/ui/knowns/segmented-control";
import type { Actor, ActorState, Task } from "@/lib/knowns/types";
import { ago, k, type AgentSummary, type Overview as OverviewData, type StageId, type TeamState } from "./api";
import { AgentLogo, backendIcon } from "./Chat";
import { Said, useAct } from "./Controls";
import { Arc, Cmd, Section, type TeamScope } from "./kit";

const FLEET: Record<AgentSummary["state"], FleetAgent["state"]> = { running: "running", starting: "running", waiting: "waiting", pending: "queued", failed: "failed", stopped: "stopped", idle: "done" };
const ACTOR: Record<AgentSummary["state"], ActorState> = { running: "busy", starting: "busy", waiting: "blocked", pending: "blocked", failed: "failed", stopped: "idle", idle: "idle" };
const STAGE_COLOR: Record<StageId, string> = {
  backlog: "color-mix(in oklab, var(--foreground) 28%, var(--card))",
  in_progress: "var(--color-sky-500)",
  in_review: "var(--color-amber-500)",
  in_qa: "var(--color-violet-500)",
  done: "var(--color-emerald-500)",
};
const WINDOWS = [
  { value: "15", label: "15 min" },
  { value: "60", label: "1 hour" },
  { value: "360", label: "6 hours" },
  { value: "1440", label: "24 hours" },
];

const firstLine = (s: string, n = 90) => {
  const l = (s || "").trim().split("\n")[0] ?? "";
  return l.length > n ? `${l.slice(0, n)}…` : l;
};

const Panel = ({ children, className }: { children: React.ReactNode; className?: string }) => <div className={`min-w-0 rounded-2xl border border-border bg-card shadow-xs ${className ?? ""}`}>{children}</div>;

const SANDBOX_WORDS: Record<string, string> = { "read-only": "Read only", "workspace-write": "Write in its folder", "danger-full-access": "Full access" };

/** The owner's side of the guardrails: requests to decide, the ceiling on the lead, and limits agents broke. */
function Guardrails({ project, team, scope }: { project: string; team: TeamState; scope: TeamScope }) {
  const { run, busy, said } = useAct(project);
  const pol = team.policy ?? {};
  const pending = (team.requests ?? []).filter((r) => r.status === "pending");
  const decided = (team.requests ?? []).filter((r) => r.status !== "pending").slice(-3).reverse();
  const broke = team.agents.filter((a) => (a.last_breaches?.length ?? 0) > 0);
  const can = !!scope.controls;
  return (
    <Section title="Guardrails">
      <div className="flex min-w-0 flex-col rounded-2xl border border-border bg-card shadow-xs">
        {pending.map((r) => (
          <div key={r.id} className="flex flex-col gap-2 border-b border-border bg-amber-500/5 px-4 py-3 text-[13px]">
            <p className="m-0 flex items-center gap-2">
              <Badge size="sm" tone="warning">{r.id}</Badge>
              <span className="font-medium">Waiting for your decision</span>
            </p>
            <p className="m-0 leading-relaxed">
              {r.summary}. <span className="text-muted-foreground">Your policy does not allow {r.why}.</span>
            </p>
            {can && (
              <div className="flex items-center gap-2">
                <Button size="sm" loading={busy === `ok-${r.id}`} disabled={!!busy} onClick={() => run("request_approve", { id: r.id }, `ok-${r.id}`)}>Approve</Button>
                <Button size="sm" variant="secondary" loading={busy === `no-${r.id}`} disabled={!!busy} onClick={() => run("request_deny", { id: r.id }, `no-${r.id}`)}>Refuse</Button>
              </div>
            )}
          </div>
        ))}
        {broke.map((a) => (
          <button key={a.name} type="button" onClick={() => scope.onPick(a.name)} className="flex cursor-pointer flex-col gap-1 border-b border-border px-4 py-3 text-left text-[13px] hover:bg-muted/40">
            <span className="flex items-center gap-2">
              <AgentLogo backend={a.backend} size="sm" />
              <span className="font-medium">{a.name}</span>
              <Badge size="sm" tone="warning">tripped {a.last_breaches!.length} limit{a.last_breaches!.length === 1 ? "" : "s"} in its last turn</Badge>
            </span>
            <span className="line-clamp-2 break-all font-mono text-[11.5px] text-muted-foreground">{a.last_breaches!.map((b) => b.what).join(" · ")}</span>
          </button>
        ))}
        <div className="flex flex-col gap-2.5 px-4 py-3 text-[12.5px]">
          <p className="m-0 text-muted-foreground">What the lead may give an agent without asking you</p>
          <div className="flex flex-wrap items-center gap-1.5">
            {["read-only", "workspace-write", "danger-full-access"].map((s) => (
              <Button key={s} size="xs" variant={(pol.max_sandbox ?? "danger-full-access") === s ? "primary" : "secondary"} disabled={!can || !!busy} onClick={() => run("policy_set", { max_sandbox: s })} title={`The lead may grant up to: ${SANDBOX_WORDS[s]}`}>
                {SANDBOX_WORDS[s]}
              </Button>
            ))}
          </div>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={pol.network !== false} disabled={!can || !!busy} onChange={(e) => run("policy_set", { network: e.target.checked })} className="size-3.5 accent-[color:var(--kn-accent,var(--primary))]" />
            Network access for agents
          </label>
          {pol.models?.length ? <p className="m-0">Models: <span className="font-mono">{pol.models.join(", ")}</span></p> : null}
          {pol.max_agents ? <p className="m-0">At most {pol.max_agents} agents</p> : null}
          <Said said={said} />
          {!said && <p className="m-0 leading-relaxed text-muted-foreground">Anything the lead asks for beyond this is held and shown here for you to approve or refuse.</p>}
          {decided.map((r) => (
            <p key={r.id} className="m-0 text-muted-foreground">
              {r.id} {r.status}: {r.summary}
            </p>
          ))}
        </div>
      </div>
    </Section>
  );
}

/** The whole project on one page: who is working, what waits on the lead, what it costs, where the plan stands. */
export function Overview({ project, team, data, scope, now, go }: { project: string; team: TeamState | null; data: OverviewData | null; scope: TeamScope; now: number; go: (view: "specs" | "graph", ...item: string[]) => void }) {
  const [mins, setMins] = useState("60");
  const agents = team?.agents ?? [];

  const fleet = useMemo<FleetAgent[]>(
    () =>
      [...agents]
        .sort((a, b) => (b.activity ?? 0) - (a.activity ?? 0))
        .map((a) => {
          const u = a.usage ?? {};
          const q = a.open_questions[0];
          return {
            id: a.name,
            name: a.name,
            model: a.model,
            icon: backendIcon(a.backend),
            state: a.state === "idle" && !a.turns ? "queued" : FLEET[a.state],
            task: a.state === "running" && a.now ? firstLine(a.now.text) || firstLine(a.task) : firstLine(a.task),
            spend: (u.input_tokens ?? 0) + (u.output_tokens ?? 0),
            startedAt: a.turn_started ? a.turn_started * 1000 : undefined,
            request: q ? { id: q.qid, title: `${q.qid}: ${firstLine(q.text, 140)}` } : undefined,
            error: a.state === "failed" ? "The last turn failed" : undefined,
          };
        }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [team],
  );

  const span = Number(mins) * 60;
  const lanes = useMemo(() => {
    const since = now - span;
    const turns = (data?.turns ?? []).filter((t) => (t.ended ?? now) >= since);
    const busy = new Set(turns.map((t) => t.agent));
    const actors: Actor[] = agents.filter((a) => busy.has(a.name)).map((a) => ({ id: a.name, type: "agent", label: a.name, model: a.model, icon: backendIcon(a.backend), state: ACTOR[a.state], subtitle: a.role || undefined }));
    const tasks: Task[] = turns
      .filter((t) => actors.some((a) => a.id === t.agent))
      .map((t) => ({
        id: `${t.agent}#${t.turn}`,
        actor: t.agent,
        title: t.node ? `${t.node.id}: ${firstLine(t.task, 60)}` : firstLine(t.task, 70) || `Turn ${t.turn}`,
        startedAt: t.started * 1000,
        endedAt: t.status === "running" ? undefined : (t.ended ?? t.started) * 1000,
        outcome: t.status === "running" ? undefined : t.status === "ok" ? "success" : "failure",
        summary: `Turn ${t.turn} · ${t.status === "ok" ? "finished" : t.status}${t.tokens ? ` · ${k(t.tokens)} tokens` : ""}`,
      }));
    return { actors, tasks };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, team, span, Math.floor(now / 15)]);

  const hourly = useMemo(() => {
    const end = Math.floor(now / 3600) * 3600;
    const buckets = Array.from({ length: 24 }, (_, i) => ({ t: end - (23 - i) * 3600, v: 0 }));
    for (const t of data?.turns ?? []) {
      const b = buckets.find((x) => (t.ended ?? t.started) >= x.t && (t.ended ?? t.started) < x.t + 3600);
      if (b) b.v += t.tokens;
    }
    return buckets.map((b, i) => {
      const d = new Date(b.t * 1000);
      const hh = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
      return { key: String(b.t), label: `${d.toLocaleDateString([], { weekday: "short" })} ${hh}`, axisLabel: i % 4 === 3 ? hh : undefined, value: b.v };
    });
  }, [data, Math.floor(now / 300)]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!data || !team) return <div className="p-6 text-[13px] text-muted-foreground">Reading the project…</div>;

  const working = (data.states.running ?? 0) + (data.states.starting ?? 0);
  const failed = data.turns.filter((t) => t.status === "failed" || t.status === "interrupted").length;
  const u = data.usage;
  const tokens = (u.input_tokens ?? 0) + (u.output_tokens ?? 0);
  const big = tokens >= 10_000_000;
  const changes = data.specs.stages.reduce((n, s) => n + s.count, 0);
  const backends = Object.entries(data.backends) as [AgentSummary["backend"], number][];

  return (
    <div className="kn-scroll h-full overflow-y-auto">
      <div className="mx-auto flex max-w-[1400px] flex-col gap-6 px-5 py-5">
        <Arc>
          <div className="grid grid-cols-[repeat(auto-fit,minmax(220px,1fr))] gap-3">
            <MetricCard label="Agents working" value={working} context={`Of ${data.agents} agent${data.agents === 1 ? "" : "s"} · up to ${data.max_running} turns at once${data.states.pending ? ` · ${data.states.pending} queued` : ""}`} />
            <MetricCard label="Waiting on the lead" value={data.questions.length} context={data.questions.length ? `Oldest asked ${ago(data.questions[0].ts, now)}` : "No open questions"} />
            <MetricCard label={`Turns in the last ${data.hours} hours`} value={data.turns.length} context={failed ? `${failed} failed or interrupted` : "None failed"} change={failed ? `−${failed} failed` : undefined} />
            <MetricCard label="Tokens used" value={big ? Math.round(tokens / 1_000_000) : Math.round(tokens / 1000)} suffix={big ? "M" : "k"} context={`${k(u.input_tokens)} in (${k(u.cached_input_tokens)} cached) · ${k(u.output_tokens)} out${u.cost_usd ? ` · $${u.cost_usd.toFixed(2)}` : ""}`} />
          </div>
        </Arc>

        {data.questions.length > 0 && (
          <Section title={`Waiting on the lead · ${data.questions.length}`}>
            <ul className="m-0 grid list-none grid-cols-[repeat(auto-fill,minmax(320px,1fr))] gap-3 p-0">
              {data.questions.map((q) => (
                <li key={`${q.agent}-${q.qid}`}>
                  <button type="button" onClick={() => scope.onPick(q.agent)} className="flex h-full w-full cursor-pointer flex-col gap-1.5 rounded-xl border border-amber-500/40 bg-amber-500/5 px-4 py-3 text-left hover:border-amber-500/70">
                    <span className="flex items-center gap-2 text-[12px] text-muted-foreground">
                      {scope.team[q.agent] && <AgentLogo backend={scope.team[q.agent]} size="sm" />}
                      <span className="font-medium text-foreground">{q.agent}</span>
                      <Badge size="sm" tone="warning">{q.qid}</Badge>
                      <span className="ml-auto tabular-nums">{ago(q.ts, now)}</span>
                    </span>
                    <span className="line-clamp-3 text-[13px] leading-relaxed">{q.text}</span>
                  </button>
                </li>
              ))}
            </ul>
          </Section>
        )}

        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_380px]">
          <div className="flex min-w-0 flex-col gap-6">
            <Section
              title="What every agent did"
              aside={<SegmentedControl size="sm" aria-label="How far back" value={mins} onValueChange={setMins} options={WINDOWS} />}
            >
              {lanes.actors.length ? (
                <AgentLanes actors={lanes.actors} tasks={lanes.tasks} window={span * 1000} header={false} onTaskSelect={(t) => scope.onPick(t.actor)} />
              ) : (
                <Empty size="sm" bordered title="No turns in this window" description="Each agent gets a lane; its turns grow toward now as it works." />
              )}
            </Section>

            <Section title={`Fleet · ${agents.length}`} aside={backends.map(([b, n]) => `${n} ${b}`).join(" · ")}>
              {agents.length ? (
                <AgentFleet title={false as unknown as string} aria-label="Agents" agents={fleet} layout="list" onSelect={(a) => scope.onPick(a.id)} formatCost={(n) => `${k(n)} tok`} now={now * 1000} />
              ) : (
                <Empty size="sm" bordered title="No agents yet" description="The lead starts one with `team spawn`, or lets a work graph create them.">
                  <div className="mt-3 w-full max-w-md text-left">
                    <Cmd>team -p {project} spawn builder --role "Builder" --file brief.md</Cmd>
                  </div>
                </Empty>
              )}
            </Section>
          </div>

          <div className="flex min-w-0 flex-col gap-6">
            <Guardrails project={project} team={team} scope={scope} />
            <Section title="Work graphs" aside={<button type="button" onClick={() => go("graph")} className="cursor-pointer text-[12px] text-muted-foreground underline-offset-2 hover:text-foreground hover:underline">Open</button>}>
              {data.graphs.length ? (
                <Panel className="flex flex-col">
                  {data.graphs.map((g) => {
                    const c = g.counts;
                    return (
                      <button key={g.id} type="button" onClick={() => go("graph", g.id)} className="flex cursor-pointer flex-col gap-2 border-b border-border px-4 py-3 text-left last:border-b-0 hover:bg-muted/40">
                        <span className="flex items-center gap-2 text-[13px]">
                          <span className="min-w-0 flex-1 truncate font-medium">{g.title}</span>
                          <Badge size="sm" tone={g.autopilot ? "info" : "neutral"} dot>{g.autopilot ? "autopilot" : "paused"}</Badge>
                        </span>
                        <Progress
                          aria-label={`${g.done} of ${g.total} tasks done`}
                          size="sm"
                          max={Math.max(1, g.total)}
                          segments={[
                            { value: g.done, tone: "success", label: "Done" },
                            { value: c.running ?? 0, tone: "info", label: "Running" },
                            { value: c.review ?? 0, tone: "warning", label: "To check" },
                            { value: (c.failed ?? 0) + (c.blocked ?? 0), tone: "danger", label: "Failed or blocked" },
                          ]}
                          format={() => `${g.done}/${g.total}`}
                        />
                        <span className="text-[11.5px] tabular-nums text-muted-foreground">
                          {[c.running && `${c.running} running`, c.review && `${c.review} to check`, c.ready && `${c.ready} ready`, c.failed && `${c.failed} failed`, c.blocked && `${c.blocked} blocked`, c.waiting && `${c.waiting} waiting`].filter(Boolean).join(" · ") || (g.total ? "All done" : "No tasks yet")}
                        </span>
                      </button>
                    );
                  })}
                </Panel>
              ) : (
                <Empty size="sm" bordered title="No work graph" description="Tasks with dependencies, briefed to agents as they become ready: team dag new" />
              )}
            </Section>

            <Section title="Spec changes" aside={<button type="button" onClick={() => go("specs")} className="cursor-pointer text-[12px] text-muted-foreground underline-offset-2 hover:text-foreground hover:underline">Open</button>}>
              {data.specs.initialized && changes > 0 ? (
                <Panel className="px-4 py-4">
                  <Arc>
                    <DonutChart label="Spec changes by stage" totalLabel="Changes" size={176} thickness={20} legendAction="select" data={data.specs.stages.map((s) => ({ key: s.id, label: s.label, value: s.count, color: STAGE_COLOR[s.id] }))} />
                  </Arc>
                </Panel>
              ) : (
                <Empty size="sm" bordered title={data.specs.initialized ? "No changes proposed yet" : "No specs yet"} description={data.specs.initialized ? "Propose one with: team spec new ID --title …" : "Start with: team spec init"} />
              )}
            </Section>

            {data.token_budget > 0 && (
              <Section title="Token budget">
                <Arc>
                  <UsageMeter
                    label="Tokens used by this project"
                    limit={Math.round(data.token_budget / 1000)}
                    unit="k"
                    decimals={0}
                    freeLabel="Left"
                    overLabel="Over budget"
                    segments={[
                      { id: "in", label: "Input", value: Math.round((u.input_tokens ?? 0) / 1000) },
                      { id: "out", label: "Output", value: Math.round((u.output_tokens ?? 0) / 1000) },
                    ]}
                  />
                </Arc>
              </Section>
            )}

            <Section title="Tokens per hour">
              <Panel className="px-4 py-4">
                <Arc>
                  <BarChart label="Tokens used" period="The last 24 hours" data={hourly} unit="tokens" averageLabel="Hourly average" valueLabel="In this hour" categoryLabel="Hour" height={150} formatValue={(v) => k(Math.round(v))} />
                </Arc>
              </Panel>
            </Section>
          </div>
        </div>
      </div>
    </div>
  );
}
