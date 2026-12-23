import { useEffect, useMemo, useState } from "react";
import { Badge } from "@/components/ui/knowns/badge";
import { Button } from "@/components/ui/knowns/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/knowns/card";
import { Dialog } from "@/components/ui/knowns/dialog";
import { Combobox } from "@/components/ui/knowns/combobox";
import { Empty } from "@/components/ui/knowns/empty";
import { Input } from "@/components/ui/knowns/input";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/knowns/resizable";
import { Spinner } from "@/components/ui/knowns/spinner";
import { StatusDot, type StatusDotState } from "@/components/ui/knowns/status-dot";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/knowns/tabs";
import { SegmentedControl } from "@/components/ui/knowns/segmented-control";
import { ThemeToggle } from "@/components/ui/knowns/theme-toggle";
import { cn } from "@/lib/knowns/utils";
import { agentUrl, useJson, type AgentInfo, ago, clock, dateTime, k, readRoute, routeOf, span, useNow, usePoll, useStream, viewRoute, type AgentDetail, type AgentState, type AgentSummary, type Backend, type Project, type Route, type TeamEvent, type TeamState, type View } from "./api";
import { AgentLogo, Chat, backendName, modelLine, type ChatScope } from "./Chat";
import { AnswerBox, Composer, LeadNote, NewAgent, RuleBox } from "./Controls";
import { GraphView } from "./Graph";
import { Overview } from "./Overview";
import { Specs } from "./Specs";
import { Transcript } from "./Transcript";
import { useChatHistory } from "./chat-history";

const DOT: Record<AgentState, StatusDotState> = { running: "busy", starting: "busy", pending: "blocked", waiting: "blocked", failed: "failed", stopped: "idle", idle: "idle" };
const TONE: Record<StatusDotState, "neutral" | "info" | "warning" | "danger" | "success"> = { idle: "neutral", busy: "info", blocked: "warning", failed: "danger", finished: "success" };

const dotOf = (a: AgentSummary): StatusDotState => (a.state === "idle" && a.turns > 0 ? "finished" : DOT[a.state]);

function stateWords(a: AgentSummary, now: number): string {
  if (a.state === "running") return `Working · turn ${a.turns + 1} · ${span(now - (a.turn_started ?? now))}${(a.quiet ?? 0) >= 120 ? ` · silent for ${span(a.quiet ?? 0)}` : ""}`;
  if (a.state === "starting") return "Starting";
  if (a.state === "waiting") return `Waiting on the lead · ${a.open_questions.map((q) => q.qid).join(", ")}`;
  if (a.state === "pending")
    return a.state_label?.startsWith("waiting for") ? `Message waiting · ${a.state_label}` : "Message waiting, no runner";
  if (a.state === "failed") return "Last turn failed";
  if (a.state === "stopped") return "Stopped by the lead";
  return a.turns ? `Idle · finished turn ${a.turns} ${ago(a.last_activity, now)}` : "Idle";
}

/** A button that copies an address and says so. */
function CopyLink({ path, label }: { path: string; label: string }) {
  const [done, setDone] = useState(false);
  return (
    <Button
      size="sm"
      variant="secondary"
      onClick={() => {
        navigator.clipboard?.writeText(location.origin + path);
        setDone(true);
        setTimeout(() => setDone(false), 1600);
      }}
      title={location.origin + path}
    >
      {done ? "Link copied" : label}
    </Button>
  );
}

/** A switch that is remembered between visits. */
function useLocal(key: string, initial: boolean): [boolean, (v: boolean) => void] {
  const [v, setV] = useState(() => {
    try {
      const s = localStorage.getItem(key);
      return s === null ? initial : s === "1";
    } catch {
      return initial;
    }
  });
  return [
    v,
    (next) => {
      setV(next);
      try {
        localStorage.setItem(key, next ? "1" : "0");
      } catch {
        /* private mode: not remembered */
      }
    },
  ];
}

/** Most recently active first: by the last message an agent got or the last turn it finished. */
const byActivity = (list: AgentSummary[]) => [...list].sort((x, y) => (y.activity ?? 0) - (x.activity ?? 0) || x.name.localeCompare(y.name));

const Svg = ({ children, className }: { children: React.ReactNode; className?: string }) => (
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden className={cn("size-4 flex-none", className)}>
    {children}
  </svg>
);

const Chevron = ({ dir }: { dir: "left" | "right" | "up" | "down" }) => (
  <Svg className={cn("size-3.5", { left: "rotate-90", right: "-rotate-90", up: "rotate-180", down: "" }[dir])}>
    <path d="M4 6l4 4 4-4" />
  </Svg>
);

/** One glyph per state; a spinner while the agent works. */
function StatusIcon({ a, now }: { a: AgentSummary; now: number }) {
  const words = stateWords(a, now);
  const wrap = (node: React.ReactNode, tone: string) => (
    <span role="img" aria-label={words} title={words} className={cn("grid size-4 flex-none place-items-center", tone)}>
      {node}
    </span>
  );
  if (a.state === "running" || a.state === "starting") return wrap(<Spinner label="" className="size-3.5" />, "text-sky-600 dark:text-sky-400");
  if (a.state === "waiting")
    return wrap(
      <Svg>
        <circle cx="8" cy="8" r="6.2" />
        <path d="M6.3 6.4a1.8 1.8 0 1 1 2.5 1.7c-.5.3-.8.6-.8 1.2M8 11.4v.1" />
      </Svg>,
      "text-amber-600 dark:text-amber-400",
    );
  if (a.state === "pending")
    return wrap(
      <Svg>
        <circle cx="8" cy="8" r="6.2" />
        <path d="M8 4.8V8l2 1.4" />
      </Svg>,
      "text-amber-600 dark:text-amber-400",
    );
  if (a.state === "failed")
    return wrap(
      <Svg>
        <circle cx="8" cy="8" r="6.2" />
        <path d="M5.9 5.9l4.2 4.2M10.1 5.9l-4.2 4.2" />
      </Svg>,
      "text-red-600 dark:text-red-400",
    );
  if (a.state === "stopped")
    return wrap(
      <Svg>
        <circle cx="8" cy="8" r="6.2" />
        <rect x="6" y="6" width="4" height="4" rx=".6" />
      </Svg>,
      "text-muted-foreground",
    );
  if (a.turns > 0)
    return wrap(
      <Svg>
        <circle cx="8" cy="8" r="6.2" />
        <path d="M5.4 8.2l1.8 1.8 3.4-3.7" />
      </Svg>,
      "text-emerald-600 dark:text-emerald-400",
    );
  return wrap(
    <Svg>
      <circle cx="8" cy="8" r="6.2" strokeDasharray="2 2.4" />
    </Svg>,
    "text-muted-foreground",
  );
}

const about = (a: AgentSummary, now: number) => [a.name, a.role, modelLine(a), stateWords(a, now)].filter(Boolean).join("\n");

/** One row per agent: logo, name, state. Everything else is in the chat header and the Info panel. */
function AgentCard({ a, now, selected, onSelect }: { a: AgentSummary; now: number; selected: boolean; onSelect: () => void }) {
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      title={about(a, now)}
      className={cn("flex h-9 w-full cursor-pointer items-center gap-2 rounded-lg px-2 text-left text-[13px] transition-colors", selected ? "bg-muted font-medium" : "hover:bg-muted/60")}
    >
      <AgentLogo backend={a.backend} size="sm" />
      <span className="min-w-0 flex-1 truncate">{a.name}</span>
      {a.open_questions.length > 0 && a.state !== "waiting" && <Badge size="sm" tone="warning">{a.open_questions.length}</Badge>}
      {(a.last_breaches?.length ?? 0) > 0 && (
        <span title={`Tripped ${a.last_breaches!.length} of its limits in its last turn`} className="flex-none rounded-[5px] bg-amber-500/15 px-1 text-[10.5px] font-medium text-amber-800 dark:text-amber-300">
          !{a.last_breaches!.length}
        </span>
      )}
      <StatusIcon a={a} now={now} />
    </button>
  );
}

/** The sidebar folded to a strip: a logo per agent with its state beside it. */
function Rail({ agents, now, selected, onSelect, onExpand }: { agents: AgentSummary[]; now: number; selected?: string; onSelect: (name: string) => void; onExpand: () => void }) {
  return (
    <aside className="flex w-12 flex-none flex-col items-center gap-1 border-r border-border py-2">
      <button type="button" onClick={onExpand} aria-label="Show the agents list" title="Show the agents list" className="grid size-8 cursor-pointer place-items-center rounded-lg text-muted-foreground hover:bg-muted/60 hover:text-foreground">
        <Chevron dir="right" />
      </button>
      <div className="relative flex min-h-0 flex-1 flex-col items-center gap-1 overflow-y-auto pt-1">
        {agents.map((a) => (
          <button key={a.name} type="button" onClick={() => onSelect(a.name)} aria-pressed={selected === a.name} title={about(a, now)} className={cn("relative grid size-9 flex-none cursor-pointer place-items-center rounded-lg", selected === a.name ? "bg-muted" : "hover:bg-muted/60")}>
            <AgentLogo backend={a.backend} size="sm" />
            <span className="absolute -bottom-0.5 -right-0.5 rounded-full bg-background">
              <StatusIcon a={a} now={now} />
            </span>
          </button>
        ))}
      </div>
    </aside>
  );
}

function Feed({ events, onPick }: { events: TeamEvent[]; onPick: (agent: string) => void }) {
  const label = (e: TeamEvent) =>
    e.kind === "guard" ? "guardrail" : e.kind === "request" ? `request ${e.status ?? ""}` : e.kind === "owner_note" ? "note to the lead" : e.kind === "owner_did" ? "on the dashboard" : e.kind === "question" ? `asked ${e.qid}` : e.kind === "note" ? "note" : e.kind === "tell" ? `→ ${e.to}` : e.kind === "turn_done" ? `finished turn ${e.turn}` : e.kind === "turn_failed" ? `turn ${e.turn} failed` : e.kind === "turn_stopped" ? `turn ${e.turn} stopped` : e.kind === "spec" ? `spec ${e.change}` : e.kind === "dag" ? `task ${e.node} ${e.status}` : e.kind;
  const tone = (e: TeamEvent) => (e.kind === "question" ? "warning" : e.kind === "turn_failed" ? "danger" : e.kind === "turn_done" ? "success" : e.kind === "tell" ? "accent" : e.kind === "dag" && e.status === "failed" ? "danger" : e.kind === "guard" || e.kind === "request" ? "warning" : e.kind === "spec" || e.kind === "dag" ? "info" : "neutral");
  return (
    <ul className="m-0 flex list-none flex-col gap-1 p-0">
      {events.slice(0, 14).map((e, i) => (
        <li key={`${e.ts}-${i}`}>
          <button type="button" onClick={() => e.agent !== "owner" && onPick(e.agent)} className="w-full cursor-pointer rounded-lg px-2.5 py-1.5 text-left text-[12px] hover:bg-muted/60">
            <span className="flex items-center gap-1.5">
              <Badge size="sm" tone={tone(e)} dot>{e.agent}</Badge>
              <span className="truncate text-muted-foreground">{label(e)}</span>
              <span className="ml-auto flex-none text-muted-foreground tabular-nums">{clock(e.ts)}</span>
            </span>
            {(e.kind === "question" || e.kind === "note" || e.kind === "tell" || e.kind === "spec" || e.kind === "dag" || e.kind === "guard" || e.kind === "request" || e.kind.startsWith("owner_")) && e.text && <span className="mt-0.5 line-clamp-2 block text-foreground/80">{e.text}</span>}
          </button>
        </li>
      ))}
    </ul>
  );
}

const Pre = ({ children }: { children: React.ReactNode }) => <pre className="m-0 whitespace-pre-wrap break-words font-mono text-[12px] leading-relaxed text-foreground/90">{children}</pre>;

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[150px_minmax(0,1fr)] gap-3 border-b border-border py-2.5 text-[13px] last:border-b-0">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="m-0 min-w-0 break-words">{children}</dd>
    </div>
  );
}

/** Everything about how an agent runs, out of the way of the chat. */
function InfoDialog({ a, project, open, onClose, controls }: { a: AgentSummary; project: string; open: boolean; onClose: () => void; controls?: boolean }) {
  const u = a.usage ?? {};
  const lim = a.limits ?? {};
  const limited = Object.keys(lim).length > 0;
  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()} title={`About ${a.name}`} description={a.role || undefined} size="lg">
      <dl className="m-0 pb-3">
        <Row label="Runs on">{backendName(a)}</Row>
        <Row label="Model"><span className="font-mono text-[12.5px]">{a.model}</span></Row>
        <Row label="Thinking level">{a.effort || "Set by the model"}</Row>
        <Row label="Permissions">{a.sandbox}{a.network ? ", with network" : ", no network"}</Row>
        {a.group && <Row label="Group">{a.group}</Row>}
        <Row label="Working folder"><span className="font-mono text-[12.5px]">{a.cwd}</span>{a.worktree ? " (its own git worktree)" : ""}</Row>
        {a.turn_timeout ? <Row label="Turn limit">{a.turn_timeout} minutes</Row> : null}
        <Row label="Limits">
          {limited ? (
            <ul className="m-0 flex list-none flex-col gap-1 p-0">
              {lim.allow_paths?.length ? <li>May change only: <span className="font-mono text-[12.5px]">{lim.allow_paths.join(", ")}</span></li> : null}
              {lim.deny_paths?.length ? <li>Must not change: <span className="font-mono text-[12.5px]">{lim.deny_paths.join(", ")}</span></li> : null}
              {lim.deny_commands?.length ? <li>Must not run: <span className="font-mono text-[12.5px]">{lim.deny_commands.join(", ")}</span>{lim.on_breach === "stop" ? " (ends the turn)" : ""}</li> : null}
              {lim.token_budget ? <li>Token budget: {k(lim.token_budget)} ({k((u.input_tokens ?? 0) + (u.output_tokens ?? 0))} used)</li> : null}
              {lim.max_turns ? <li>At most {lim.max_turns} turns ({a.turns} had)</li> : null}
            </ul>
          ) : (
            <span className="text-muted-foreground">None beyond its permissions. The lead sets them with: team limit {a.name} …</span>
          )}
        </Row>
        {(a.breaches ?? 0) > 0 && (
          <Row label="Limits tripped">
            {a.breaches} so far{a.last_breaches?.length ? `, ${a.last_breaches.length} in its last turn` : ", none in its last turn"}
          </Row>
        )}
        <Row label="Its own rules">
          <div className="flex flex-col gap-2">
            {a.rules_own ? <Pre>{a.rules_own}</Pre> : <span className="text-muted-foreground">None of its own. It works under the project's rules{a.rules_group ? " and its group's" : ""}.</span>}
            {a.rules_group && (
              <div>
                <p className="m-0 mb-1 text-[12px] text-muted-foreground">From the group “{a.group}”</p>
                <Pre>{a.rules_group}</Pre>
              </div>
            )}
            {controls && <RuleBox project={project} agent={a.name} group={a.group || undefined} />}
          </div>
        </Row>
        {a.add_dirs && a.add_dirs.length > 0 && <Row label="Extra writable folders"><span className="font-mono text-[12.5px]">{a.add_dirs.join("\n")}</span></Row>}
        {a.mcp && a.mcp.length > 0 && <Row label="MCP servers kept on">{a.mcp.join(", ")}</Row>}
        <Row label="Turns">{a.turns}{a.queued ? ` finished, ${a.queued} message(s) queued` : " finished"}</Row>
        <Row label="Tokens">{u.input_tokens || u.output_tokens ? `${k(u.input_tokens)} in (${k(u.cached_input_tokens)} from cache) · ${k(u.output_tokens)} out` : "none yet"}</Row>
        <Row label="Created">{dateTime(a.created)}</Row>
        <Row label="Last activity">{dateTime(a.last_activity)}</Row>
        <Row label="Thread"><span className="font-mono text-[12.5px]">{a.thread_id ?? "none yet (a fresh thread starts with the next message)"}</span></Row>
        {a.model_changes && a.model_changes.length > 0 && (
          <Row label="Model history">
            <ul className="m-0 flex list-none flex-col gap-1 p-0">
              {a.model_changes.map((c, i) => (
                <li key={i} className="font-mono text-[12px]">
                  {dateTime(c.ts)}: {modelLine({ model: c.model_from, effort: c.effort_from })} → {modelLine({ model: c.model_to, effort: c.effort_to })}
                </li>
              ))}
            </ul>
          </Row>
        )}
        <Row label="Link to this chat"><span className="font-mono text-[12.5px]">{location.origin + routeOf(project, a.name)}</span></Row>
        <Row label="Lead's commands">
          <span className="font-mono text-[12px] leading-relaxed">
            team -p {project} send {a.name} "…"
            <br />
            team -p {project} model {a.name} MODEL --effort high
            <br />
            team -p {project} stop {a.name}
          </span>
        </Row>
      </dl>
    </Dialog>
  );
}

function AgentPane({ project, detail, now, scope }: { project: string; detail: AgentDetail; now: number; scope: ChatScope }) {
  const [tab, setTab] = useState("chat");
  const [info, setInfo] = useState(false);
  const a = detail.agent;
  const history = useChatHistory(project, a.name, detail.page);
  const { data: extra } = useJson<AgentInfo>(
    ["prompts", "questions", "memory"].includes(tab) ? agentUrl(project, a.name, { view: "info" }) : null,
    detail.agent,
  );
  const questions = extra?.questions ?? a.open_questions;
  const open = a.open_questions;
  const prompts = history.turns.reduce((n, t) => n + t.messages.length, 0);
  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="flex flex-none flex-col gap-2 border-b border-border px-5 pb-0 pt-3">
        <div className="flex items-center gap-3">
          <AgentLogo backend={a.backend} size="lg" />
          <div className="min-w-0 flex-1">
            <h2 className="m-0 flex items-baseline gap-2 truncate text-[15px] font-semibold tracking-tight">
              {a.name}
              <span className="truncate text-[12.5px] font-normal text-muted-foreground">{a.role}</span>
            </h2>
            <p className="m-0 truncate font-mono text-[11.5px] text-muted-foreground">{modelLine(a)}</p>
          </div>
          {(a.last_breaches?.length ?? 0) > 0 && <Badge tone="warning" title={a.last_breaches!.map((b) => `${b.what}: ${b.why}`).join("\n")}>tripped {a.last_breaches!.length} limit{a.last_breaches!.length === 1 ? "" : "s"}</Badge>}
          <Badge tone={TONE[dotOf(a)]} dot className="tabular-nums">{stateWords(a, now)}</Badge>
          <Button size="sm" variant="secondary" onClick={() => setInfo(true)}>Info</Button>
          <CopyLink path={routeOf(project, a.name)} label="Copy link" />
        </div>
        <Tabs value={tab} onValueChange={setTab}>
          <TabsList aria-label="Agent views">
            <TabsTrigger value="chat">Chat</TabsTrigger>
            <TabsTrigger value="prompts" badge={prompts || undefined}>Tasks and prompts</TabsTrigger>
            <TabsTrigger value="questions" badge={open.length || undefined}>Questions</TabsTrigger>
            <TabsTrigger value="memory">Memory</TabsTrigger>
            <TabsTrigger value="terminal">Terminal</TabsTrigger>
          </TabsList>
        </Tabs>
      </header>

      <div className="min-h-0 flex-1">
        {tab === "chat" && (
          <div className="flex h-full min-h-0 flex-col">
            <div className="min-h-0 flex-1">
              <Chat agent={a} history={history} scope={scope} />
            </div>
            {scope.controls && <Composer project={project} agent={a.name} running={a.state === "running" || a.state === "starting"} waiting={open.length > 0} />}
          </div>
        )}
        {tab === "terminal" && (
          <div className="h-full min-h-0 p-4">
            <Transcript agent={a} history={history} project={project} />
          </div>
        )}
        {tab === "prompts" && (
          <div className="relative h-full overflow-y-auto">
            <div className="mx-auto flex max-w-3xl flex-col gap-3 p-5">
              {history.turns.flatMap((t) =>
                t.messages.map((m, i) => (
                  <Card key={`${t.turn}-${i}`}>
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2 text-[13px]">
                        {m.sender !== "lead" ? `Message from teammate ${m.sender}` : m.qid ? `Lead's answer to ${m.qid}` : t.turn === 1 || t.fresh_thread ? "Brief from the lead" : "Message from the lead"}
                        <Badge size="sm" variant="outline">turn {t.turn}</Badge>
                        {m.context && m.context.length > 0 && <Badge size="sm" variant="outline">{m.context.length} context item(s)</Badge>}
                        <span className="ml-auto font-normal text-muted-foreground tabular-nums">{clock(m.ts ?? t.started)}</span>
                      </CardTitle>
                    </CardHeader>
                    <CardContent><Pre>{m.text}</Pre></CardContent>
                  </Card>
                )),
              )}
              {extra?.full_prompt && (
                <details className="rounded-2xl border border-border bg-card px-5 py-3 text-[13px]">
                  <summary className="cursor-pointer font-medium">Everything the agent was told at the start of its thread (rules, teammates, memory, context, brief)</summary>
                  <div className="pt-3"><Pre>{extra.full_prompt}</Pre></div>
                </details>
              )}
              {history.turns.length === 0 && <Empty size="sm" title="No prompts yet" description="The first brief appears here when the agent's first turn starts." />}
            </div>
          </div>
        )}
        {tab === "questions" && (
          <div className="relative h-full overflow-y-auto">
            <div className="mx-auto flex max-w-3xl flex-col gap-3 p-5">
              {questions.length === 0 && <Empty size="sm" title="No questions" description="When this agent asks the lead something, the question and the answer show up here." />}
              {questions.map((q) => (
                <Card key={q.qid}>
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2 text-[13px]">
                      {q.qid}
                      <Badge size="sm" tone={q.answer ? "success" : "warning"}>{q.answer ? "answered" : "waiting on the lead"}</Badge>
                      <span className="ml-auto font-normal text-muted-foreground tabular-nums">{clock(q.ts)}</span>
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="flex flex-col gap-2">
                    <Pre>{q.text}</Pre>
                    {q.answer && <div className="rounded-lg bg-muted/60 px-3 py-2"><Pre>{q.answer}</Pre></div>}
                    {!q.answer && scope.controls && <AnswerBox project={project} agent={a.name} qid={q.qid} />}
                  </CardContent>
                </Card>
              ))}
            </div>
          </div>
        )}
        {tab === "memory" && (
          <div className="relative h-full overflow-y-auto">
            <div className="mx-auto max-w-3xl p-5">
              {extra?.memory.trim() ? (
                <Card><CardContent className="pt-4.5"><Pre>{extra.memory}</Pre></CardContent></Card>
              ) : (
                <Empty size="sm" title="Nothing remembered yet" description="Facts the agent saves with `team remember` survive when its thread is replaced by a fresh one." />
              )}
            </div>
          </div>
        )}
      </div>
      <InfoDialog a={a} project={project} open={info} onClose={() => setInfo(false)} controls={scope.controls} />
    </div>
  );
}

export default function App() {
  const { data: projects, error } = usePoll<Project[]>("/api/projects", 4000);
  const [route, setRoute] = useState<Route>(readRoute);
  const [showRules, setShowRules] = useState(false);
  const [find, setFind] = useState("");
  const pid = route.project;
  const page = route.view;
  const chats = page === "agents" || page === "direct";

  /** Go to a project or an agent's chat; the address bar follows, so the link can be copied. */
  const go = (project: string, agent?: string | null) => {
    history.pushState(null, "", routeOf(project, agent));
    setRoute({ project, view: "agents", agent: agent ?? null, item: [] });
    setShowRules(false);
  };
  /** Go to one of the project's pages, and to what is open inside it. */
  const goPage = (v: View, item: string[], hash = "", replace = false) => {
    if (!pid) return;
    const url = viewRoute(pid, v, ...item) + hash;
    if (replace) history.replaceState(null, "", url);
    else history.pushState(null, "", url);
    setRoute({ project: pid, view: v, agent: v === "agents" ? route.agent : null, item });
    setShowRules(false);
  };
  const goView = (v: View, ...item: string[]) => goPage(v, item);
  useEffect(() => {
    const back = () => setRoute(readRoute());
    addEventListener("popstate", back);
    return () => removeEventListener("popstate", back);
  }, []);
  useEffect(() => {
    if (projects?.length && (!pid || !projects.some((p) => p.id === pid))) {
      const busiest = [...projects].sort((a, b) => b.running - a.running || b.agents - a.agents)[0];
      history.replaceState(null, "", routeOf(busiest.id));
      setRoute({ project: busiest.id, view: "agents", agent: null, item: [] });
    }
  }, [projects, pid]);

  const preview = usePoll<TeamState>(pid ? `/api/state?project=${pid}` : null, 60000); // first paint before the stream opens
  const agentsNow = preview.data?.project.id === pid ? byActivity(preview.data?.agents ?? []).filter((a) => !!a.direct === (page === "direct")) : undefined;
  const wanted = route.agent ?? agentsNow?.[0]?.name ?? null;
  const want = page === "overview" ? "overview" : page === "specs" ? "specs" : page === "graph" ? "graphs" : "";
  const { team: pushed, detail, live, specs, graphs, overview } = useStream(pid, chats ? wanted : null, want);
  const team: TeamState | null = pushed ?? (preview.data?.project.id === pid ? preview.data : null);
  const everyone = useMemo(() => byActivity(team?.agents ?? []), [team]);
  // A direct agent's chat has the same kind of address as any other; the tab follows the agent.
  const view: View = page === "agents" && everyone.some((a) => a.direct && a.name === route.agent) ? "direct" : page;
  const agents = useMemo(() => everyone.filter((a) => !!a.direct === (view === "direct")), [everyone, view]);
  const directCount = everyone.filter((a) => a.direct).length;
  const selected = agents.find((a) => a.name === wanted) ?? agents[0];
  const running = everyone.filter((a) => a.state === "running" || a.state === "starting").length;
  const waiting = everyone.reduce((n, a) => n + a.open_questions.length, 0);
  const now = useNow();
  const [sideOpen, setSideOpen] = useLocal("agent-team.side-open", true);
  const [feedOpen, setFeedOpen] = useLocal("agent-team.feed-open", true);
  const scope = useMemo<ChatScope>(
    () => ({
      project: pid ?? "",
      team: Object.fromEntries(everyone.map((a) => [a.name, a.backend])) as Record<string, Backend>,
      onPick: (name) => pid && go(pid, name),
      controls: team?.controls !== false && !!team,
      agents: everyone.map((a) => ({ name: a.name, role: a.role, backend: a.backend, state: a.state })),
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [pid, team?.controls, everyone.map((a) => a.name + a.backend + a.state).join(",")],
  );

  const pageName = view === "agents" || view === "direct" ? selected?.name : view === "overview" ? "Overview" : view === "specs" ? "Specs" : "Work graph";
  useEffect(() => {
    document.title = team ? `${pageName ? `${pageName} · ` : ""}${team.project.name} · Agent Team` : "Agent Team";
  }, [team?.project.name, pageName]);

  const pick = (name: string) => pid && go(pid, name);

  // A long list is searched and, where the lead gave agents a group, shown by group.
  const q = find.trim().toLowerCase();
  const shown = q ? agents.filter((a) => `${a.name} ${a.role} ${a.group ?? ""} ${a.backend} ${a.model} ${a.state}`.toLowerCase().includes(q)) : agents;
  const groups = useMemo(() => {
    const by = new Map<string, AgentSummary[]>();
    for (const a of shown) by.set(a.group || "", [...(by.get(a.group || "") ?? []), a]);
    return [...by.entries()].sort(([x], [y]) => (x === "" ? 1 : y === "" ? -1 : x.localeCompare(y)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shown.map((a) => a.name + (a.group ?? "")).join(",")]);
  const grouped = groups.some(([name]) => name);

  const agentList = (
    <div className="kn-scroll relative h-full overflow-y-auto px-2 pb-2">
      {agents.length === 0 && team && <Empty size="sm" title={view === "direct" ? "No direct agents" : "No agents here"} description={view === "direct" ? "Agents the lead triggers itself, outside the team. It starts one with: team spawn NAME --direct …" : "The lead starts one with: team spawn NAME --role …"} />}
      {agents.length > 0 && shown.length === 0 && <p className="m-0 px-2 py-3 text-[12.5px] text-muted-foreground">No agent matches “{find}”.</p>}
      {groups.map(([name, list]) => (
        <div key={name || "-"} className="flex flex-col gap-0.5">
          {grouped && (
            <p className="m-0 flex h-7 items-end gap-1.5 px-2 pb-1 text-[11px] text-muted-foreground">
              <span className="truncate font-medium">{name || "No group"}</span>
              <span className="tabular-nums">{list.length}</span>
              {list.some((a) => a.state === "running" || a.state === "starting") && <span className="ml-auto text-sky-600 dark:text-sky-400">{list.filter((a) => a.state === "running" || a.state === "starting").length} working</span>}
            </p>
          )}
          {list.map((a) => (
            <AgentCard key={a.name} a={a} now={now} selected={selected?.name === a.name} onSelect={() => pick(a.name)} />
          ))}
        </div>
      ))}
    </div>
  );

  const feedHead = (
    <button type="button" onClick={() => setFeedOpen(!feedOpen)} aria-expanded={feedOpen} className="flex h-8 w-full flex-none cursor-pointer items-center gap-1.5 px-4 text-[11px] uppercase tracking-wide text-muted-foreground hover:text-foreground">
      <span className="min-w-0 flex-1 truncate text-left">Latest from the team</span>
      <Chevron dir={feedOpen ? "down" : "up"} />
    </button>
  );

  const sidebar = (
    <aside className="flex h-full min-h-0 flex-col">
      <div className="flex h-9 flex-none items-center gap-1 pl-4 pr-2">
        <span className="min-w-0 flex-1 truncate text-[11px] uppercase tracking-wide text-muted-foreground">{view === "direct" ? "Direct agents" : "Agents"} · {agents.length}</span>
        {team && pid && scope.controls && view !== "direct" && <NewAgent project={pid} onMade={(name) => go(pid, name)} backends={team.project.allowed_backends} />}
        {team && (
          <button type="button" onClick={() => setShowRules(!showRules)} className="cursor-pointer rounded-md px-1.5 py-1 text-[11.5px] text-muted-foreground hover:bg-muted/60 hover:text-foreground">
            {showRules ? "Hide rules" : "Rules"}
          </button>
        )}
        <button type="button" onClick={() => setSideOpen(false)} aria-label="Hide the agents list" title="Hide the agents list" className="grid size-7 cursor-pointer place-items-center rounded-md text-muted-foreground hover:bg-muted/60 hover:text-foreground">
          <Chevron dir="left" />
        </button>
      </div>
      {agents.length > 7 && (
        <div className="flex-none px-2 pb-1.5">
          <Input size="sm" type="search" value={find} onChange={(e) => setFind(e.target.value)} placeholder="Find an agent" aria-label="Find an agent by name, role, group or state" />
        </div>
      )}
      <div className="min-h-0 flex-1">
        {feedOpen && team && team.events.length > 0 ? (
          <ResizablePanelGroup direction="vertical" storageKey="agent-team.feed" label="Agents and latest news">
            <ResizablePanel defaultSize={62} minSize={20} label="Agents">{agentList}</ResizablePanel>
            <ResizableHandle label="Resize the latest news" />
            <ResizablePanel defaultSize={38} minSize={15} label="Latest from the team">
              <div className="flex h-full min-h-0 flex-col">
                {feedHead}
                <div className="kn-scroll relative min-h-0 flex-1 overflow-y-auto px-2 pb-2">
                  <Feed events={team.events} onPick={pick} />
                </div>
              </div>
            </ResizablePanel>
          </ResizablePanelGroup>
        ) : (
          agentList
        )}
      </div>
      {!feedOpen && team && team.events.length > 0 && <div className="flex-none border-t border-border">{feedHead}</div>}
    </aside>
  );

  const main = (
    <main className="relative h-full min-h-0 min-w-0 overflow-clip">
      {showRules && team ? (
        <div className="kn-scroll relative h-full overflow-y-auto p-5">
          <Card className="mx-auto max-w-3xl">
            <CardHeader>
              <CardTitle>Rules every agent in {team.project.name} is given</CardTitle>
              <p className="m-0 text-[12.5px] text-muted-foreground">Project root: {team.project.root}</p>
            </CardHeader>
            <CardContent><Pre>{team.project.rules || "(no rules file)"}</Pre></CardContent>
          </Card>
        </div>
      ) : selected && pid && detail && detail.agent.name === selected.name ? (
        <AgentPane key={`${pid}/${selected.name}`} project={pid} detail={detail} now={now} scope={scope} />
      ) : selected ? (
        <div className="p-6 text-[13px] text-muted-foreground">Opening {selected.name}…</div>
      ) : (
        <div className="grid h-full place-items-center">
          <Empty title="Pick an agent" description="Its task, prompts, thinking and commands appear here, live." />
        </div>
      )}
    </main>
  );

  return (
    <div className="relative flex h-dvh min-h-0 flex-col overflow-clip bg-background text-foreground">
      <header className="flex h-13 flex-none items-center gap-3 border-b border-border px-4">
        <h1 className="m-0 text-[14px] font-semibold tracking-tight">Agent Team</h1>
        {projects && projects.length > 0 && pid && (
          <Combobox
            aria-label="Project"
            size="sm"
            className="w-56"
            searchable={projects.length > 6}
            value={pid}
            onValueChange={(v) => v && go(v)}
            options={projects.map((p) => ({
              value: p.id,
              label: p.name,
              supportingText: p.running ? `${p.running} working` : `${p.agents} agent${p.agents === 1 ? "" : "s"}`,
              keywords: `${p.id} ${p.root}`,
              dot: p.running ? ("info" as const) : p.waiting ? ("warning" as const) : (true as const),
            }))}
          />
        )}
        {pid && (
          <SegmentedControl
            size="sm"
            aria-label="Pages of this project"
            value={view}
            onValueChange={(v) => (v === "agents" && view === "direct" ? go(pid) : goView(v as View))}
            options={[
              { value: "overview", label: "Overview" },
              { value: "agents", label: `Agents${everyone.length - directCount ? ` · ${everyone.length - directCount}` : ""}` },
              { value: "direct", label: `Direct${directCount ? ` · ${directCount}` : ""}` },
              { value: "specs", label: "Specs" },
              { value: "graph", label: "Graph" },
            ]}
          />
        )}
        {pid && <CopyLink path={chats ? routeOf(pid, route.agent ?? selected?.name) : viewRoute(pid, view, ...route.item)} label="Copy link" />}
        <div className="ml-auto flex items-center gap-2 text-[12.5px]">
          {pid && scope.controls && <LeadNote project={pid} />}
          {error ? <Badge tone="danger" dot>server not reachable</Badge> : <Badge tone={live ? "success" : "neutral"} dot>{live ? "Live" : "Connecting"}</Badge>}
          <Badge tone={running ? "info" : "neutral"} dot>{running} working</Badge>
          <Badge tone={waiting ? "warning" : "neutral"} dot>{waiting} waiting on the lead</Badge>
          <ThemeToggle size="sm" />
        </div>
      </header>

      {projects && projects.length === 0 ? (
        <div className="grid min-h-0 flex-1 place-items-center">
          <Empty title="No projects yet" description="Register one from a terminal: team project add my-project --root C:\path\to\repo" />
        </div>
      ) : pid && view === "overview" ? (
        <div className="min-h-0 flex-1">
          <Overview project={pid} team={team} data={overview} scope={scope} now={now} go={goView} />
        </div>
      ) : pid && view === "specs" ? (
        <div className="min-h-0 flex-1">
          <Specs project={pid} specs={specs} item={route.item} scope={scope} open={(...item) => goView("specs", ...item)} now={now} />
        </div>
      ) : pid && view === "graph" ? (
        <div className="min-h-0 flex-1">
          <GraphView project={pid} graphs={graphs} item={route.item} scope={scope} open={(item, hash, replace) => goPage("graph", item, hash, replace)} openSpec={(id) => goView("specs", "change", id)} now={now} />
        </div>
      ) : sideOpen ? (
        <div className="min-h-0 flex-1">
          <ResizablePanelGroup storageKey="agent-team.sidebar" label="Agents and chat">
            <ResizablePanel defaultSize={16} minSize={10} maxSize={40} label="Agents">{sidebar}</ResizablePanel>
            <ResizableHandle label="Resize the agents list" />
            <ResizablePanel defaultSize={84} label="Chat">{main}</ResizablePanel>
          </ResizablePanelGroup>
        </div>
      ) : (
        <div className="flex min-h-0 flex-1">
          <Rail agents={agents} now={now} selected={selected?.name} onSelect={pick} onExpand={() => setSideOpen(true)} />
          <div className="min-w-0 flex-1">{main}</div>
        </div>
      )}
    </div>
  );
}
