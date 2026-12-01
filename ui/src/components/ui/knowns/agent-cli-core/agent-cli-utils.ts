import type { ReactNode } from "react";
import type { AgentEvent, ApprovalDecision, SpanOutcome } from "@/lib/knowns/types";
import { countChanges, editLines, type DiffLine } from "./agent-cli-diff";

/* ── Script ──────────────────────────────────────────────────────────────────────────────────────────────────────
 * A session is a timeline of steps. Each step is a run-store event (tool calls are spans, todos are tasks, permission
 * prompts are approvals) or one of the terminal's own events below. `at` is ms from the start; durations live in the
 * event (how long a prompt is typed, an answer streams, a diff reveals). Every frame is a pure function of the time.
 */

/** How a permission prompt was answered: once, for the rest of the session (same tool), or refused. */
export type PermissionChoice = "once" | "session" | "deny";

export interface TodoSeed {
  id: string;
  title: string;
}

export type CliEvent =
  /** The header: who is running, on what model, where. The agent is the run actor "agent": spans start from it. */
  | { type: "session"; agent: string; model?: string; cwd?: string; mode?: string }
  /** The person types `text` into the input over `typeFor` ms, then sends it. */
  | { type: "prompt"; id: string; text: string; typeFor?: number }
  /** The agent thinks for `for` ms. `text` is an optional one-line gist shown once it ends. */
  | { type: "think"; id: string; for: number; text?: string }
  /** The agent writes `text`, streamed over `streamFor` ms. Backticks mark inline code. */
  | { type: "say"; id: string; text: string; streamFor?: number }
  /** Output printed by a running tool call (the span `id`), streamed over `streamFor` ms. Appends. */
  | { type: "output"; id: string; text: string; streamFor?: number }
  /** A change a tool call (the span `id`) made, revealed line by line over `revealFor` ms. */
  | { type: "diff"; id: string; path: string; before?: string; after?: string; patch?: string; revealFor?: number }
  /** The agent's plan as a checklist. task.start marks one active, task.end marks it done. */
  | { type: "todos"; items: TodoSeed[] }
  /** Status line values. Only the given keys change. */
  | { type: "status"; tokens?: number; cost?: number; mode?: string; model?: string }
  /** A scripted answer to a permission prompt: the choice shows selected for `holdFor` ms, then resolves. */
  | { type: "approval.pick"; id: string; choice: PermissionChoice; holdFor?: number };

export type ScriptEvent = AgentEvent | CliEvent;

export interface ScriptStep {
  /** Ms from the start. */
  at: number;
  event: ScriptEvent;
}

/** One entry for `sequence`: the event, and how long after the previous step ends it starts (default 240ms). */
export type SequenceItem = ScriptEvent | { gap?: number; at?: number; event: ScriptEvent };

const DEFAULT_GAP = 240;
const TYPE_MS = 38;
const STREAM_MS = 14;

/** How long a step runs: typing, streaming, thinking or a diff reveal. Instant events take 0. */
export function durationOf(e: ScriptEvent): number {
  switch (e.type) {
    case "prompt":
      return e.typeFor ?? e.text.length * TYPE_MS;
    case "think":
      return e.for;
    case "say":
    case "output":
      return e.streamFor ?? e.text.length * STREAM_MS;
    case "diff":
      return e.revealFor ?? 0;
    case "approval.pick":
      return e.holdFor ?? 320;
    default:
      return 0;
  }
}

/** Lays steps one after another: each starts `gap` ms after the previous one ends, unless it gives its own `at`. */
export function sequence(items: SequenceItem[]): ScriptStep[] {
  let cursor = 0;
  return items.map((it, i) => {
    const item: { gap?: number; at?: number; event: ScriptEvent } = "event" in it ? it : { event: it };
    const at = item.at ?? (i === 0 ? item.gap ?? 0 : cursor + (item.gap ?? DEFAULT_GAP));
    cursor = Math.max(cursor, at + durationOf(item.event));
    return { at, event: item.event };
  });
}

/** When the last step ends. */
export const endOf = (steps: ScriptStep[]) => steps.reduce((m, s) => Math.max(m, s.at + durationOf(s.event)), 0);

/* ── Permission prompts ──────────────────────────────────────────────────────────────────────────────────────── */

/** A permission prompt's id is the id of the tool call (span) it gates. */
export const CHOICES: PermissionChoice[] = ["once", "session", "deny"];

export const choiceToDecision = (c: PermissionChoice): ApprovalDecision => (c === "deny" ? "denied" : "approved");

export interface PickState {
  /** The highlighted choice, 0-based. */
  index: number;
}

export type PickResult = { index: number } | { pick: PermissionChoice } | null;

/**
 * A key on a focused permission prompt: 1 2 3 pick at once, arrows (and j k, Tab) move the highlight, Enter or Space
 * picks it, Escape denies. Letters too: y allows once, a allows for the session, n denies. Anything else is not ours (null).
 */
export function permissionKey(state: PickState, key: string, shift = false, choices: PermissionChoice[] = CHOICES): PickResult {
  const n = choices.length;
  if (/^[1-9]$/.test(key)) {
    const choice = choices[Number(key) - 1];
    return choice ? { pick: choice } : null;
  }
  if (key === "ArrowDown" || key === "ArrowRight" || key === "j" || (key === "Tab" && !shift)) return { index: (state.index + 1) % n };
  if (key === "ArrowUp" || key === "ArrowLeft" || key === "k" || (key === "Tab" && shift)) return { index: (state.index - 1 + n) % n };
  if (key === "Home") return { index: 0 };
  if (key === "End") return { index: n - 1 };
  if (key === "Enter" || key === " ") {
    const choice = choices[state.index];
    return choice ? { pick: choice } : null;
  }
  if (key === "Escape" || key === "n") return { pick: "deny" };
  if (key === "y" && choices.includes("once")) return { pick: "once" };
  if (key === "a" && choices.includes("session")) return { pick: "session" };
  return null;
}

/* ── Slash commands ──────────────────────────────────────────────────────────────────────────────────────────── */

export interface SlashCommand {
  name: string;
  /** What it takes, after the name: "<model> [effort]". Shown by the looks that print it. */
  args?: string;
  description?: string;
}

export const DEFAULT_COMMANDS: SlashCommand[] = [
  { name: "help", description: "List what you can type here" },
  { name: "clear", description: "Start over with an empty session" },
  { name: "model", description: "Switch the model for the next turn" },
  { name: "plan", description: "Plan first, change nothing until you agree" },
  { name: "undo", description: "Revert the last change the agent made" },
  { name: "cost", description: "Tokens and spend so far" },
];

/** The menu's rows for what is typed: open only while the input is a lone `/word`. Prefix matches first, then the rest. */
export function slashMatches(input: string, commands: SlashCommand[]): SlashCommand[] | null {
  const m = /^\/(\S*)$/.exec(input);
  if (!m) return null;
  const q = (m[1] ?? "").toLowerCase();
  const starts = commands.filter((c) => c.name.toLowerCase().startsWith(q));
  const has = commands.filter((c) => !c.name.toLowerCase().startsWith(q) && (c.name.toLowerCase().includes(q) || (q.length > 1 && c.description?.toLowerCase().includes(q))));
  return [...starts, ...has];
}

/** A key in the input while the menu is open: arrows move, Enter or Tab takes the row, Escape closes. */
export function slashKey(index: number, count: number, key: string): { index: number } | { take: number } | { close: true } | null {
  if (!count) return key === "Escape" ? { close: true } : null;
  if (key === "ArrowDown") return { index: (index + 1) % count };
  if (key === "ArrowUp") return { index: (index - 1 + count) % count };
  if (key === "Enter" || key === "Tab") return { take: Math.min(index, count - 1) };
  if (key === "Escape") return { close: true };
  return null;
}

/** The rows a slash menu shows: all of them, or a window of `rows` that keeps the highlighted one in view. */
export function slashWindow(count: number, at: number, rows: number): { start: number; end: number } {
  if (count <= rows) return { start: 0, end: count };
  const start = Math.min(Math.max(0, at - rows + 1), count - rows);
  return { start, end: start + rows };
}

/* ── Replay clock ────────────────────────────────────────────────────────────────────────────────────────────── */

export const SPEEDS = [0.5, 1, 2, 4] as const;

/**
 * One tick of the virtual clock: `dt` real ms at `speed`, never past `hold` (a prompt waiting for a person) or `end`.
 * A long real gap (a background tab) counts as one frame, so the replay never jumps.
 */
export function advanceClock(t: number, dt: number, speed: number, end: number, hold?: number): number {
  const step = Math.min(Math.max(0, dt), 100) * speed;
  const stop = hold === undefined ? end : Math.min(hold, end);
  if (t >= stop) return t;
  return Math.min(stop, t + step);
}

export interface Gate {
  /** The replay waits here: the first permission prompt with no scripted answer and no pick yet. */
  hold?: number;
  /** A deny ended the session here; nothing after it plays. */
  stop?: number;
}

/** Where a replay has to wait for a person, or where a deny cut it short. */
export function gateOf(steps: ScriptStep[], picks: Readonly<Record<string, PermissionChoice>> = {}): Gate {
  const scripted = new Map<string, { at: number; choice: PermissionChoice }>();
  for (const s of steps) {
    const e = s.event;
    if (e.type === "approval.pick") scripted.set(e.id, { at: s.at + durationOf(e), choice: e.choice });
    if (e.type === "approval.resolve") scripted.set(e.id, { at: s.at, choice: e.decision === "approved" ? "once" : "deny" });
  }
  const sessionTools = new Set<string>();
  const spanTool = new Map<string, string>();
  for (const s of steps.map((x, i) => ({ ...x, i })).sort((a, b) => a.at - b.at || a.i - b.i)) {
    const e = s.event;
    if (e.type === "span.start") spanTool.set(e.id, e.to);
    if (e.type !== "approval.request") continue;
    const tool = spanTool.get(e.id) ?? "";
    if (!picks[e.id] && sessionTools.has(tool)) continue;
    const answer = picks[e.id] ? { at: s.at, choice: picks[e.id] } : scripted.get(e.id);
    if (!answer) return { hold: s.at };
    if (answer.choice === "deny") return { stop: answer.at };
    if (answer.choice === "session") sessionTools.add(tool);
  }
  return {};
}

/** "0:07", "1:42". */
export function formatClock(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** "840", "12.4k", "1.2M". */
export function formatTokens(n: number): string {
  if (n < 1000) return String(Math.round(n));
  if (n < 1e6) return `${(n / 1000).toFixed(n < 1e4 ? 1 : 0)}k`;
  return `${(n / 1e6).toFixed(1)}M`;
}

export const formatCost = (usd: number) => `$${usd.toFixed(usd < 1 ? 3 : 2)}`;

/** "1s", "12s", "1m 05s": whole seconds, never under 1s once it has started. */
export function formatThink(ms: number): string {
  const s = Math.max(1, Math.round(ms / 1000));
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`;
}

/** A spinner frame chosen by the clock, so a paused or captured frame is always the same. */
export const spinnerFrame = (t: number, frames: readonly string[], every = 110) => frames[Math.floor(Math.max(0, t) / every) % frames.length];

/** How much of a typed or streamed string shows at `t`: linear in characters, whole words while streaming. */
export function revealed(text: string, start: number, dur: number, t: number, words = false): string {
  if (t < start) return "";
  if (dur <= 0 || t >= start + dur) return text;
  const n = Math.floor(text.length * ((t - start) / dur));
  if (!words) return text.slice(0, n);
  const cut = text.lastIndexOf(" ", n);
  return text.slice(0, cut > 0 && n - cut < 12 ? cut : n);
}

/* ── Session at a time ───────────────────────────────────────────────────────────────────────────────────────── */

export type ToolState = "waiting" | "running" | "done" | "failed" | "denied";

export interface ToolDiff {
  path: string;
  lines: DiffLine[];
  /** Lines revealed so far. */
  shown: number;
  added: number;
  removed: number;
}

export interface ToolView {
  kind: "tool";
  id: string;
  tool: string;
  target?: string;
  state: ToolState;
  output: string;
  /** Output still streaming. */
  streaming: boolean;
  summary?: string;
  error?: string;
  diff?: ToolDiff;
  permission?: PermissionChoice;
  children: ToolView[];
  startedAt: number;
  /** The span's `input` and `output`, for a plugin's own result view (`renderResult`). */
  input?: unknown;
  data?: unknown;
  /** A still session's own result node, shown under the row. */
  result?: ReactNode;
}

export type Block =
  | { kind: "user"; id: string; text: string }
  | { kind: "think"; id: string; elapsed: number; done: boolean; text?: string }
  | { kind: "say"; id: string; text: string; streaming: boolean }
  | ToolView
  | { kind: "note"; id: string; text: string; tone: "muted" | "warn" };

export interface TodoView {
  id: string;
  title: string;
  state: "pending" | "active" | "done" | "failed";
}

export interface PendingPermission {
  id: string;
  tool: string;
  title: string;
  detail?: string;
  /** A scripted pick being shown before it resolves. */
  pressed?: PermissionChoice;
}

export interface SessionView {
  agent?: string;
  model?: string;
  cwd?: string;
  mode?: string;
  tokens: number;
  cost: number;
  blocks: Block[];
  todos: TodoView[];
  /** What the input shows: a prompt being typed in a replay. */
  typing?: string;
  /** The agent is busy (thinking, writing, a tool running). */
  busy: boolean;
  /** When the turn started (the prompt was sent), for the busy line. */
  busySince?: number;
  permission?: PendingPermission;
  /** A deny ended the script there. */
  stopped: boolean;
}

interface Mut {
  tools: Map<string, ToolView>;
  sessionTools: Set<string>;
  denied: boolean;
  /** The run-store events this frame has passed, for a mirrored AgentRun. */
  run: AgentEvent[];
}

function toolOf(m: Mut, id: string) {
  return m.tools.get(id);
}

/**
 * Folds every step that has started by `t` into what the terminal shows. `picks` are the person's answers to
 * permission prompts (by approval id); they win over a scripted pick. A deny stops the script at that prompt.
 */
export function sessionAt(steps: ScriptStep[], t: number, picks: Readonly<Record<string, PermissionChoice>> = {}): SessionView {
  return fold(steps, t, picks).view;
}

/**
 * The run-store events a replay has passed by `t`, in order, for an AgentRun shown in other views: spans, tasks,
 * approvals and their answers, and the agent as the root actor. Nothing past an unanswered prompt or a deny.
 */
export function runEventsAt(steps: ScriptStep[], t: number, picks: Readonly<Record<string, PermissionChoice>> = {}): AgentEvent[] {
  return fold(steps, t, picks).run;
}

function fold(steps: ScriptStep[], t: number, picks: Readonly<Record<string, PermissionChoice>>): { view: SessionView; run: AgentEvent[] } {
  const v: SessionView = { tokens: 0, cost: 0, blocks: [], todos: [], busy: false, stopped: false };
  const m: Mut = { tools: new Map(), sessionTools: new Set(), denied: false, run: [] };
  const ordered = steps.map((s, i) => ({ ...s, i })).sort((a, b) => a.at - b.at || a.i - b.i);
  const top = (block: Block) => v.blocks.push(block);
  let sentAt: number | undefined;

  for (const { at, event: e } of ordered) {
    if (at > t || m.denied) break;
    // An open prompt holds everything after it until it is answered.
    if (v.permission && !((e.type === "approval.pick" || e.type === "approval.resolve") && e.id === v.permission.id)) continue;
    const dur = durationOf(e);
    const live = t < at + dur;
    if (e.type === "span.start" || e.type === "span.end" || e.type === "task.start" || e.type === "task.end" || e.type === "actor" || e.type === "link" || e.type === "approval.request") m.run.push(e);
    switch (e.type) {
      case "session":
        m.run.push({ type: "actor", actor: { id: "agent", type: "agent", label: e.agent, model: e.model, root: true } });
        v.agent = e.agent;
        v.model = e.model ?? v.model;
        v.cwd = e.cwd ?? v.cwd;
        v.mode = e.mode ?? v.mode;
        break;
      case "status":
        if (e.tokens !== undefined) v.tokens = e.tokens;
        if (e.cost !== undefined) v.cost = e.cost;
        if (e.mode !== undefined) v.mode = e.mode;
        if (e.model !== undefined) v.model = e.model;
        break;
      case "prompt":
        if (live) v.typing = revealed(e.text, at, dur, t);
        else {
          top({ kind: "user", id: e.id, text: e.text });
          sentAt = at + dur;
        }
        break;
      case "think":
        top({ kind: "think", id: e.id, elapsed: Math.min(t - at, e.for), done: !live, text: live ? undefined : e.text });
        break;
      case "say":
        top({ kind: "say", id: e.id, text: revealed(e.text, at, dur, t, true), streaming: live });
        break;
      case "span.start": {
        const tool: ToolView = { kind: "tool", id: e.id, tool: e.to, target: e.summary, state: "running", output: "", streaming: false, children: [], startedAt: at, input: e.input };
        m.tools.set(e.id, tool);
        const parent = toolOf(m, e.from);
        if (parent) parent.children.push(tool);
        else top(tool);
        break;
      }
      case "output": {
        const tool = toolOf(m, e.id);
        if (!tool || tool.state === "denied") break;
        tool.output += revealed(e.text, at, dur, t);
        tool.streaming = live;
        break;
      }
      case "diff": {
        const tool = toolOf(m, e.id);
        if (!tool || tool.state === "denied") break;
        const d = diffOf(e.path, e);
        tool.diff = { ...d, shown: !live ? d.lines.length : Math.floor(d.lines.length * ((t - at) / Math.max(1, dur))) };
        break;
      }
      case "span.end": {
        const tool = toolOf(m, e.id);
        if (!tool || tool.state === "denied") break;
        tool.state = (e.outcome as SpanOutcome | undefined) === "failure" ? "failed" : "done";
        tool.summary = e.summary;
        tool.error = e.error;
        tool.data = e.output;
        tool.streaming = false;
        break;
      }
      case "todos":
        v.todos = e.items.map((x) => ({ id: x.id, title: x.title, state: "pending" }));
        break;
      case "task.start": {
        const todo = v.todos.find((x) => x.id === e.id);
        if (todo) todo.state = "active";
        else v.todos.push({ id: e.id, title: e.title, state: "active" });
        break;
      }
      case "task.end": {
        const todo = v.todos.find((x) => x.id === e.id);
        if (todo) todo.state = e.outcome === "failure" ? "failed" : "done";
        break;
      }
      case "approval.request": {
        const tool = toolOf(m, e.id);
        const name = tool?.tool ?? "";
        if (tool) tool.state = "waiting";
        const pick = picks[e.id];
        if (pick) {
          settle(m, v, e.id, pick, name, at);
          break;
        }
        if (m.sessionTools.has(name)) {
          m.run.push({ type: "approval.resolve", id: e.id, decision: "approved", at });
          if (tool) {
            tool.state = "running";
            tool.permission = "session";
          }
          break;
        }
        v.permission = { id: e.id, tool: name, title: e.title, detail: e.detail };
        break;
      }
      case "approval.pick":
      case "approval.resolve": {
        if (picks[e.id]) break;
        if (v.permission?.id !== e.id) break;
        const choice: PermissionChoice = e.type === "approval.pick" ? e.choice : e.decision === "approved" ? "once" : "deny";
        if (e.type === "approval.pick" && live) {
          v.permission.pressed = choice;
          break;
        }
        settle(m, v, e.id, choice, v.permission.tool, at);
        break;
      }
      default:
        break;
    }
  }

  // Busy for the whole turn, from the prompt being sent to the end of the script, not in and out between steps.
  v.busy = !v.stopped && !v.permission && v.typing === undefined && sentAt !== undefined && t < endOf(steps);
  if (v.busy) v.busySince = sentAt;
  return { view: v, run: m.run };
}

function settle(m: Mut, v: SessionView, id: string, choice: PermissionChoice, tool: string, at: number) {
  m.run.push({ type: "approval.resolve", id, decision: choiceToDecision(choice), at });
  const view = m.tools.get(id);
  if (v.permission?.id === id) v.permission = undefined;
  if (choice === "session") m.sessionTools.add(tool);
  if (view) {
    view.permission = choice;
    view.state = choice === "deny" ? "denied" : "running";
  }
  if (choice === "deny") {
    m.denied = true;
    v.stopped = true;
    v.blocks.push({ kind: "note", id: `${id}:denied`, text: "Stopped here. Say what to do instead.", tone: "muted" });
  }
}

/* ── Announcements ───────────────────────────────────────────────────────────────────────────────────────────── */

const clip = (s: string, n = 80) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);

/** What a screen reader hears as the session moves: finished answers, tool calls ending, a prompt that needs you. */
export function announce(prev: SessionView | null, next: SessionView): string {
  if (!prev) return "";
  const parts: string[] = [];
  const before = new Map<string, Block>();
  const walk = (bs: Block[], f: (b: Block) => void) => bs.forEach((b) => (f(b), b.kind === "tool" && walk(b.children, f)));
  walk(prev.blocks, (b) => before.set(`${b.kind}:${b.id}`, b));
  walk(next.blocks, (b) => {
    const was = before.get(`${b.kind}:${b.id}`);
    if (b.kind === "say" && !b.streaming && (!was || (was.kind === "say" && was.streaming))) parts.push(clip(b.text, 240));
    if (b.kind === "tool" && (b.state === "done" || b.state === "failed") && (!was || (was.kind === "tool" && was.state !== b.state)))
      parts.push(`${b.tool}${b.target ? ` ${clip(b.target, 48)}` : ""} ${b.state === "done" ? "done" : "failed"}`);
    if (b.kind === "note" && !was) parts.push(b.text);
  });
  if (next.permission && next.permission.id !== prev.permission?.id) parts.push(`Permission needed: ${next.permission.title}. Press 1 to allow once, 2 for this session, 3 to deny.`);
  return parts.join(". ");
}

/** Todo progress: done of total. */
export const todoProgress = (todos: TodoView[]) => ({ done: todos.filter((x) => x.state === "done").length, total: todos.length });

/* ── Still sessions ──────────────────────────────────────────────────────────────────────────────────────────────
 * No timeline: a plain list of what is on screen. Ids are optional; an entry without one gets its place.
 */

export interface DiffSource {
  before?: string;
  after?: string;
  patch?: string;
}

/** A diff's lines, word marks and counts, all revealed. */
export function diffOf(path: string, src: DiffSource): ToolDiff {
  const lines = editLines(src);
  const { added, removed } = countChanges(lines);
  return { path, lines, shown: lines.length, added, removed };
}

export interface CliToolEntry {
  kind: "tool";
  id?: string;
  /** Any name: Read, Shell, MyPlugin.search. */
  tool: string;
  /** What it was called with, as shown: a path, a command, `query: "x"`. */
  args?: string;
  /** Default "done". */
  state?: ToolState;
  output?: string;
  /** The one-line result. */
  summary?: string;
  error?: string;
  /** Your own result view, under the row. */
  result?: ReactNode;
  diff?: DiffSource & { path: string };
  /** How its permission prompt was answered. */
  permission?: PermissionChoice;
  /** Calls it made, nested under it. */
  children?: CliToolEntry[];
}

export type CliEntry =
  | { kind: "user"; id?: string; text: string }
  | { kind: "say"; id?: string; text: string }
  /** `for` is how long it thought, in ms. */
  | { kind: "think"; id?: string; text?: string; for?: number }
  | CliToolEntry
  | { kind: "note"; id?: string; text: string; tone?: "muted" | "warn" };

export interface StillSession {
  agent?: string;
  model?: string;
  cwd?: string;
  mode?: string;
  tokens?: number;
  cost?: number;
  todos?: { id?: string; title: string; state?: TodoView["state"] }[];
  /** A prompt waiting for an answer, under the transcript. */
  permission?: { id?: string; tool: string; title: string; detail?: string };
}

function toolEntry(e: CliToolEntry, id: string): ToolView {
  return {
    kind: "tool",
    id: e.id ?? id,
    tool: e.tool,
    target: e.args,
    state: e.state ?? "done",
    output: e.output ?? "",
    streaming: false,
    summary: e.summary,
    error: e.error,
    diff: e.diff ? diffOf(e.diff.path, e.diff) : undefined,
    permission: e.permission,
    children: (e.children ?? []).map((c, i) => toolEntry(c, `${e.id ?? id}.${i}`)),
    startedAt: 0,
    result: e.result,
  };
}

/** The blocks a list of entries shows. */
export function blocksOf(entries: CliEntry[]): Block[] {
  return entries.map((e, i): Block => {
    const id = e.id ?? `e${i}`;
    switch (e.kind) {
      case "user":
        return { kind: "user", id, text: e.text };
      case "say":
        return { kind: "say", id, text: e.text, streaming: false };
      case "think":
        return { kind: "think", id, elapsed: e.for ?? 0, done: true, text: e.text };
      case "note":
        return { kind: "note", id, text: e.text, tone: e.tone ?? "muted" };
      case "tool":
        return toolEntry(e, id);
    }
  });
}

/** A whole still session: the entries, and the header, plan, status and prompt around them. */
export function stillView(entries: CliEntry[], s: StillSession = {}): SessionView {
  const waiting = s.permission;
  return {
    agent: s.agent,
    model: s.model,
    cwd: s.cwd,
    mode: s.mode,
    tokens: s.tokens ?? 0,
    cost: s.cost ?? 0,
    blocks: blocksOf(entries),
    todos: (s.todos ?? []).map((x, i) => ({ id: x.id ?? `todo${i}`, title: x.title, state: x.state ?? "pending" })),
    busy: false,
    permission: waiting ? { id: waiting.id ?? "permission", tool: waiting.tool, title: waiting.title, detail: waiting.detail } : undefined,
    stopped: false,
  };
}

/* ── Status line ─────────────────────────────────────────────────────────────────────────────────────────────── */

export interface StatusSegment {
  id: string;
  label: ReactNode;
  tone?: "muted" | "accent" | "ok" | "warn" | "err" | "model" | "cwd";
  /** Shown as a filled badge (the mode, in a status bar). */
  badge?: boolean;
  /** Hidden on a narrow terminal. */
  wide?: boolean;
}

export interface SegmentOptions {
  /** The mode shows as a badge. */
  badge?: boolean;
  /** Add the directory. */
  cwd?: boolean;
  /** Model and mode are shown in the input's edge already: leave them out. */
  legend?: boolean;
  /** Include the mode. Default true; false when the look prints it elsewhere. */
  mode?: boolean;
}

/** The status line's own segments: model, directory, tokens, cost and mode, whichever the session has. */
export function defaultSegments(view: Pick<SessionView, "model" | "cwd" | "tokens" | "cost" | "mode">, o: SegmentOptions = {}): StatusSegment[] {
  const out: StatusSegment[] = [];
  if (view.model && !o.legend) out.push({ id: "model", label: view.model, tone: o.cwd ? "model" : undefined, wide: !o.cwd });
  if (view.cwd && o.cwd) out.push({ id: "cwd", label: view.cwd, tone: "cwd", wide: true });
  if (view.tokens) out.push({ id: "tokens", label: `${formatTokens(view.tokens)} tokens` });
  if (view.cost) out.push({ id: "cost", label: formatCost(view.cost) });
  if (view.mode && !o.legend && o.mode !== false) out.push({ id: "mode", label: view.mode, tone: "accent", badge: o.badge });
  return out;
}

export type SegmentsProp = StatusSegment[] | ((view: SessionView, defaults: StatusSegment[]) => StatusSegment[]);

/** Status segments from a list, or a function of the session and its own segments. */
export function segmentsFor(custom: SegmentsProp | undefined, view: SessionView, o: SegmentOptions = {}): StatusSegment[] {
  const defaults = defaultSegments(view, o);
  if (!custom) return defaults;
  return typeof custom === "function" ? custom(view, defaults) : custom;
}
