import { useEffect, useRef, useState } from "react";

export interface Usage {
  input_tokens?: number;
  cached_input_tokens?: number;
  output_tokens?: number;
  reasoning_output_tokens?: number;
  cost_usd?: number;
}

export type AgentState = "running" | "starting" | "pending" | "waiting" | "failed" | "stopped" | "idle";
export type Backend = "codex" | "claude" | "antigravity";

export interface Question {
  qid: string;
  text: string;
  ts: number;
  answer?: string | null;
}

export interface ModelChange {
  ts: number;
  model_from: string;
  model_to: string;
  effort_from?: string | null;
  effort_to?: string | null;
}

/** A limit an agent broke in a turn: a file it changed, or a command it ran. */
export interface Breach {
  kind: "path" | "command";
  what: string;
  why: string;
}

/** What the tool holds one agent to. */
export interface Limits {
  allow_paths?: string[];
  deny_paths?: string[];
  deny_commands?: string[];
  token_budget?: number;
  max_turns?: number;
  on_breach?: "flag" | "stop";
}

/** How far the lead may go without asking the owner. Empty: no ceiling. */
export interface Policy {
  max_sandbox?: string;
  network?: boolean;
  max_agents?: number;
  models?: string[];
}

/** Something the lead asked for that the policy does not allow, for the owner to decide. */
export interface OwnerRequest {
  id: string;
  why: string;
  summary: string;
  by: string;
  ts: number;
  status: "pending" | "approved" | "refused";
  note?: string;
  done?: string;
}

export interface AgentSummary {
  name: string;
  role: string;
  backend: Backend;
  model: string;
  effort?: string;
  sandbox: string;
  network?: boolean;
  cwd: string;
  turns: number;
  state: AgentState;
  state_label: string;
  turn_started: number | null;
  usage: Usage;
  created?: number;
  last_activity?: number;
  /** When it last got a message or finished a turn: what the agents list is sorted by. */
  activity?: number;
  task: string;
  /** What it is doing this second, and since when. */
  now: { kind: string; text: string; since?: number; running?: boolean } | "";
  queued: number;
  /** A label the lead groups agents by. */
  group?: string;
  /** Triggered by the lead alone, outside the team: listed on the Direct tab. */
  direct?: boolean;
  /** Its own git worktree of the project, when the lead gave it one. */
  worktree?: string | null;
  turn_timeout?: number | null;
  /** While a turn runs: seconds since its CLI last said anything. A hung turn shows here. */
  quiet?: number | null;
  /** While a turn runs: the work-graph task it was briefed with. */
  node?: { graph: string; id: string } | null;
  limits?: Limits;
  /** Rules for this agent alone, and for its group. The project's are in TeamState.project.rules. */
  rules_own?: string;
  rules_group?: string;
  /** Limits broken so far, and in its last turn. */
  breaches?: number;
  last_breaches?: Breach[];
  thread_id?: string | null;
  add_dirs?: string[];
  mcp?: string[];
  model_changes?: ModelChange[];
  open_questions: Question[];
}

export interface Entry {
  cursor?: string;
  output_truncated?: boolean;
  truncated?: boolean;
  ts: number;
  /** When a command, edit or tool call finished. */
  ended?: number;
  kind: "message" | "thinking" | "command" | "edit" | "todo" | "tool" | "search" | "error" | "ask" | "note" | "tell";
  text?: string;
  /** Text still being written (Claude streams it). */
  streaming?: boolean;
  command?: string;
  output?: string;
  exit_code?: number | null;
  state?: "running" | "done" | "failed";
  changes?: { path: string; kind: string }[];
  items?: { text: string; done: boolean }[];
  name?: string;
  args?: string;
  /** Pictures this entry mentions or made: absolute paths the server may show. */
  images?: string[];
  qid?: string;
  answer?: string | null;
  /** Teammate a `tell` went to. */
  to?: string;
  delivered?: boolean;
  error?: string | null;
  /** A note the tool wrote for the agent when it moved a spec or a graph task. */
  about?: "spec" | "dag";
}

export interface TurnMessage {
  cursor?: string;
  truncated?: boolean;
  /** "lead", or the name of the teammate that sent it. */
  sender: string;
  text: string;
  qid?: string | null;
  ts?: number;
  images?: string[];
  context?: { label: string; chars: number; text: string }[];
  /** Set when the message is the brief of a work-graph task. */
  node?: { graph: string; id: string } | null;
  /** Designs, prototypes or documents handed over with the message. */
  artifacts?: { id: string; title?: string; entry?: string; count?: number; preview?: boolean }[];
}

export interface Turn {
  turn: number;
  started: number;
  ended?: number;
  status: string;
  fresh_thread: boolean;
  backend: string;
  model?: string;
  effort?: string;
  messages: TurnMessage[];
  entries: Entry[];
  usage?: Usage;
  error?: string;
  full_prompt?: string;
  /** Files the turn changed in the agent's folder, as found on disk afterwards. */
  changed?: string[];
  breaches?: Breach[];
}

export interface TeamEvent {
  kind: string;
  agent: string;
  ts: number;
  text?: string;
  qid?: string;
  to?: string;
  turn?: number;
  seconds?: number;
  unread?: boolean;
  error?: string;
  /** Spec events. */
  change?: string;
  stage?: string;
  /** Work-graph events. */
  graph?: string;
  node?: string;
  status?: string;
}

export interface Project {
  id: string;
  name: string;
  root: string;
  agents: number;
  running: number;
  waiting: number;
  rules?: string;
  max_running?: number;
  token_budget?: number;
  allowed_backends?: string[];
}

/** An agent that is on a spec change: it has it, has work-graph tasks for it, or ticked its tasks. */
export interface Worker {
  agent: string;
  /** The change is assigned to it. */
  owner?: boolean;
  tasks?: { graph: string; node: string; title: string; state: NodeState }[];
  /** When it last ticked a task of the change or moved it. */
  touched?: number;
  /** It is in a turn on this change this minute. */
  active: boolean;
  /** Still on the team. */
  known: boolean;
  backend: string;
}

/* ── Specs (OpenSpec) ─────────────────────────────────────────────────── */

export type StageId = "backlog" | "in_progress" | "in_review" | "in_qa" | "done";

export interface Scenario {
  name: string;
  steps: string[];
}

export interface Requirement {
  name: string;
  text: string;
  scenarios: Scenario[];
}

export interface Delta {
  capability: string;
  /** Requirements per operation: added, modified, removed, renamed. */
  counts: Record<string, number>;
  purpose?: string;
  ops?: { op: "ADDED" | "MODIFIED" | "REMOVED" | "RENAMED"; requirements: Requirement[] }[];
  text?: string;
}

export interface SpecTask {
  id: string;
  text: string;
  done: boolean;
  depth: number;
}

export interface Change {
  /** Folder name; an archived change's is dated. */
  id: string;
  name: string;
  title: string;
  why: string;
  archived: boolean;
  stage: StageId;
  /** "set" by somebody, derived from its "tasks", or "archived". */
  stage_source: string;
  /** Planning files are still missing. */
  draft: boolean;
  has: { proposal: boolean; design: boolean; tasks: boolean; specs: boolean };
  tasks: { total: number; done: number };
  deltas: Delta[];
  assignee: string;
  created: string;
  updated: number;
  workers?: Worker[];
}

export interface ChangeDetail extends Change {
  proposal: string;
  design: string;
  tasks_md: string;
  what: string;
  impact: string;
  task_groups: { title: string; tasks: SpecTask[] }[];
  history: { ts: number; by: string; note?: string; stage?: string; assignee?: string }[];
  path: string;
}

export interface SpecSummary {
  id: string;
  title: string;
  purpose: string;
  requirements: number;
  scenarios: number;
  updated: number;
  /** Open changes that touch it. */
  changes?: string[];
}

export interface SpecDetail extends SpecSummary {
  items: Requirement[];
  text: string;
  path: string;
}

export interface SpecsState {
  initialized: boolean;
  root: string;
  /** The OpenSpec CLI is installed (validate and archive use it). */
  cli: boolean;
  stages: { id: StageId; label: string }[];
  changes: Change[];
  specs: SpecSummary[];
}

/* ── Work graphs ──────────────────────────────────────────────────────── */

export type NodeState = "waiting" | "ready" | "running" | "review" | "done" | "failed" | "blocked" | "skipped";

export interface GraphNode {
  id: string;
  title: string;
  deps: string[];
  state: NodeState;
  agent: string;
  spec: string;
  created?: number;
  started?: number | null;
  ended?: number | null;
  /** It should be running, but its agent's process is gone. */
  stalled?: boolean;
  exclusive?: boolean;
  ready_note?: string;
  harness?: {
    round: number;
    verdicts: Record<string, { verdict: "approve" | "conditions" | "return"; round: number; head: string }>;
  };
}

export interface GraphTask extends GraphNode {
  description: string;
  attempts?: number;
  retries?: number;
  result?: string;
  error?: string;
  spawn?: Record<string, string | number | boolean>;
  history?: { ts: number; by: string; status: string; note?: string }[];
}

export interface Graph {
  id: string;
  title: string;
  created?: number;
  updated?: number;
  /** Ready tasks are briefed to their agents by themselves. */
  autopilot: boolean;
  /** A finished turn makes its task done without the lead's check. */
  auto_accept: boolean;
  accept?: "harness" | null;
  nodes: GraphNode[];
  counts: Partial<Record<NodeState, number>>;
  total: number;
  done: number;
}

export interface GraphsState {
  graphs: Graph[];
}

/* ── Overview ─────────────────────────────────────────────────────────── */

export interface TurnSpan {
  agent: string;
  backend: Backend;
  turn: number;
  started: number;
  ended?: number | null;
  status: string;
  tokens: number;
  node?: { graph: string; id: string } | null;
  task: string;
}

export interface Overview {
  now: number;
  hours: number;
  agents: number;
  states: Partial<Record<AgentState, number>>;
  backends: Partial<Record<Backend, number>>;
  groups: Record<string, number>;
  usage: Usage;
  turns: TurnSpan[];
  questions: { agent: string; qid: string; text: string; ts: number }[];
  specs: { initialized: boolean; specs: number; stages: { id: StageId; label: string; count: number }[] };
  graphs: Omit<Graph, "nodes">[];
  token_budget: number;
  max_running: number;
}

export interface TeamState {
  now: number;
  /** False when the server was started read-only: the page shows, and offers no controls. */
  controls?: boolean;
  policy?: Policy;
  requests?: OwnerRequest[];
  project: Project;
  agents: AgentSummary[];
  events: TeamEvent[];
}

export interface ChatPage {
  turns: Turn[];
  before: string | null;
  first: string | null;
  last: string | null;
}

export interface AgentDetail {
  agent: AgentSummary;
  total_turns: number;
  page: ChatPage;
}

export interface AgentInfo {
  memory: string;
  questions: Question[];
  full_prompt: string;
}

export function agentUrl(project: string, agent: string, query: Record<string, string>) {
  return "/api/agent?" + new URLSearchParams({ project, name: agent, ...query });
}

function compareChatCursor(a: string, b: string) {
  const [turnA, rowA] = a.split(":").map(Number);
  const [turnB, rowB] = b.split(":").map(Number);
  return turnA - turnB || rowA - rowB;
}

async function catchUpChat(project: string, agent: string, before: string, after: string, signal: AbortSignal, merge: (turns: Turn[]) => void) {
  let cursor: string | null = before;
  while (cursor && compareChatCursor(cursor, after) > 0 && !signal.aborted) {
    try {
      const response = await fetch(agentUrl(project, agent, { before: cursor }), { signal });
      if (!response.ok) throw new Error(String(response.status));
      const page: ChatPage = await response.json();
      const newer = (row: { cursor?: string }) => !!row.cursor && compareChatCursor(row.cursor, after) > 0;
      merge(page.turns.map((turn) => ({
        ...turn, messages: turn.messages.filter(newer), entries: turn.entries.filter(newer),
      })).filter((turn) => turn.messages.length || turn.entries.length));
      cursor = page.before === cursor ? null : page.before;
    } catch {
      if (!signal.aborted) await new Promise((resolve) => setTimeout(resolve, 1000));
    }
  }
}

export function mergeChatTurns(current: Turn[], incoming: Turn[], preferCurrent = false): Turn[] {
  const byTurn = new Map(current.map((turn) => [turn.turn, turn]));
  function mergeRows<T extends { cursor?: string }>(older: T[], newer: T[]) {
    const rows = new Map(older.map((row) => [row.cursor, row]));
    for (const row of newer) rows.set(row.cursor, row);
    return [...rows.values()].sort((a, b) => compareChatCursor(a.cursor ?? "", b.cursor ?? ""));
  }
  for (const turn of incoming) {
    const previous = byTurn.get(turn.turn);
    if (!previous) {
      byTurn.set(turn.turn, turn);
      continue;
    }
    const [older, newer] = preferCurrent ? [turn, previous] : [previous, turn];
    byTurn.set(turn.turn, { ...newer, messages: mergeRows(older.messages, newer.messages), entries: mergeRows(older.entries, newer.entries) });
  }
  return [...byTurn.values()].sort((a, b) => a.turn - b.turn);
}

/** Poll a JSON endpoint. Keeps the last good answer while a request is in flight or fails. */
export function usePoll<T>(url: string | null, ms: number): { data: T | null; error: boolean } {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    if (!url) return;
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      try {
        const r = await fetch(url, { cache: "no-store" });
        if (!r.ok) throw new Error(String(r.status));
        const j = (await r.json()) as T;
        if (!stop) {
          setData(j);
          setError(false);
        }
      } catch {
        if (!stop) setError(true);
      }
      if (!stop) timer = setTimeout(tick, document.hidden ? ms * 4 : ms);
    };
    tick();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [url, ms]);
  return { data, error };
}

/**
 * The live feed of one project, and of one agent's thread in it. The server pushes each as it
 * changes (server-sent events), so nothing here waits for a refresh.
 */
export function useStream(
  project: string | null,
  agent: string | null,
  /** Which of the slower feeds the page on screen needs: "specs", "graphs", "overview", comma-separated. */
  want = "",
): { team: TeamState | null; detail: AgentDetail | null; live: boolean; specs: SpecsState | null; graphs: GraphsState | null; overview: Overview | null } {
  const [team, setTeam] = useState<TeamState | null>(null);
  const [detail, setDetail] = useState<AgentDetail | null>(null);
  const [specs, setSpecs] = useState<SpecsState | null>(null);
  const [graphs, setGraphs] = useState<GraphsState | null>(null);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [live, setLive] = useState(false);
  const lastProject = useRef<string | null>(null);
  useEffect(() => {
    if (lastProject.current !== project) {
      setTeam(null);
      setSpecs(null);
      setGraphs(null);
      setOverview(null);
    }
    lastProject.current = project;
    setDetail(null);
    if (!project) return;
    const abort = new AbortController();
    let tip: string | null = null;
    const es = new EventSource(`/api/stream?project=${encodeURIComponent(project)}${agent ? `&agent=${encodeURIComponent(agent)}` : ""}${want ? `&want=${want}` : ""}`);
    es.onopen = () => setLive(true);
    es.onerror = () => setLive(false); // the browser reconnects by itself
    es.addEventListener("state", (e) => {
      setTeam(JSON.parse((e as MessageEvent).data));
      setLive(true);
    });
    es.addEventListener("agent", (e) => {
      const incoming: AgentDetail = JSON.parse((e as MessageEvent).data);
      const { first, last } = incoming.page;
      if (agent && tip && first && compareChatCursor(first, tip) > 0) {
        void catchUpChat(project, agent, first, tip, abort.signal, (turns) => {
          if (abort.signal.aborted) return;
          setDetail((prior) => prior ? {
            ...prior, page: { ...prior.page, turns: mergeChatTurns(prior.page.turns, turns, true) },
          } : prior);
        });
      }
      if (last) tip = last;
      setDetail((prior) => prior ? {
        ...incoming,
        page: {
          ...incoming.page,
          turns: mergeChatTurns(prior.page.turns, incoming.page.turns),
          before: prior.page.first ? prior.page.before : incoming.page.before,
          first: prior.page.first ?? first,
        },
      } : incoming);
    });
    es.addEventListener("specs", (e) => setSpecs(JSON.parse((e as MessageEvent).data)));
    es.addEventListener("graphs", (e) => setGraphs(JSON.parse((e as MessageEvent).data)));
    es.addEventListener("overview", (e) => setOverview(JSON.parse((e as MessageEvent).data)));
    return () => {
      abort.abort();
      es.close();
    };
  }, [project, agent, want]);
  return { team, detail, live, specs, graphs, overview };
}

/** One JSON document, fetched again whenever `stamp` changes (the stream says when it is stale). */
export function useJson<T>(url: string | null, stamp: unknown = 0): { data: T | null; loading: boolean } {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(false);
  const shown = useRef<string | null>(null);
  useEffect(() => {
    if (shown.current !== url) setData(null);
    shown.current = url;
    if (!url) return;
    let stop = false;
    setLoading(true);
    fetch(url, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => !stop && setData(j as T | null))
      .catch(() => !stop && setData(null))
      .finally(() => !stop && setLoading(false));
    return () => {
      stop = true;
    };
  }, [url, stamp]);
  return { data, loading };
}

/** The clock, in seconds, ticking once a second: for timers that run between pushes. */
export function useNow(active = true): number {
  const [now, setNow] = useState(() => Date.now() / 1000);
  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => clearInterval(id);
  }, [active]);
  return now;
}

/** Where the server shows a picture an agent made or was given. */
export const fileUrl = (project: string, agent: string, path: string) => `/api/file?project=${encodeURIComponent(project)}&agent=${encodeURIComponent(agent)}&path=${encodeURIComponent(path)}`;

export type View = "agents" | "direct" | "overview" | "specs" | "graph";
export const VIEWS: View[] = ["overview", "agents", "direct", "specs", "graph"];

export interface Route {
  project: string | null;
  view: View;
  agent: string | null;
  /** What is open inside a view: specs: [kind, id]; graph: [graph id, task id]. */
  item: string[];
}

/**
 * /p/<project>/<agent> is an agent's chat; /p/<project>/-/<view>/... is one of the project's other
 * pages (an agent cannot be named "-"). Every page has an address that can be copied.
 */
export function readRoute(): Route {
  const m = location.pathname.match(/^\/p\/([a-z0-9-]+)(?:\/(.*))?$/);
  const rest = (m?.[2] ?? "").split("/").filter(Boolean).map(decodeURIComponent);
  const project = m?.[1] ?? new URLSearchParams(location.search).get("project");
  if (rest[0] === "-") {
    const view = VIEWS.includes(rest[1] as View) ? (rest[1] as View) : "overview";
    return { project, view, agent: null, item: rest.slice(2) };
  }
  return { project, view: "agents", agent: rest[0] ?? null, item: [] };
}

export const routeOf = (project: string, agent?: string | null) => `/p/${project}${agent ? `/${agent}` : ""}`;

/** A file of an artifact, served as a sandboxed document. */
export const artifactUrl = (project: string, id: string, path: string) => `/api/artifact/${project}/${id}/${path.split("/").map(encodeURIComponent).join("/")}`;

export const viewRoute = (project: string, view: View, ...item: (string | null | undefined)[]) =>
  view === "agents" ? routeOf(project) : `/p/${project}/-/${view}${item.filter(Boolean).map((s) => `/${(s as string).split("/").map(encodeURIComponent).join("/")}`).join("")}`;

export const k = (n = 0) => (n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1)}M` : n >= 1000 ? `${Math.round(n / 1000)}k` : String(n));

export const usageText = (u?: Usage) => (u && (u.input_tokens || u.output_tokens) ? `${k(u.input_tokens)} in · ${k(u.output_tokens)} out` : "no tokens yet");

export function ago(ts?: number | null, now = Date.now() / 1000): string {
  if (!ts) return "never";
  const s = Math.max(0, Math.round(now - ts));
  if (s < 60) return `${s}s ago`;
  if (s < 5400) return `${Math.round(s / 60)}m ago`;
  if (s < 172800) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

export function span(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  return s < 60 ? `${s}s` : s < 3600 ? `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s` : `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;
}

export const clock = (ts: number) => new Date(ts * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });

export const dateTime = (ts?: number | null) => (ts ? new Date(ts * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "never");

/** Codex on Windows wraps every command in a PowerShell call; show the command itself. */
export function prettyCommand(c: string): string {
  const m = c.match(/^"?[^"\s]*(?:powershell|pwsh)(?:\.exe)?"?\s+(?:-NoProfile\s+)?-Command\s+([\s\S]*)$/i);
  if (!m) return c;
  let body = m[1].trim();
  if ((body.startsWith('"') && body.endsWith('"')) || (body.startsWith("'") && body.endsWith("'"))) body = body.slice(1, -1);
  return body.replace(/\\"/g, '"').replace(/\\\\/g, "\\").trim();
}
