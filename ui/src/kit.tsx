import type { ReactNode } from "react";
import { cn } from "@/lib/knowns/utils";
import type { Backend, NodeState, StageId } from "./api";
import "./arc.css";

/** Arc UI parts read their tokens from this wrapper (see arc.css), so they take the dashboard's theme. */
export const Arc = ({ children }: { children: ReactNode }) => <div className="arc">{children}</div>;

/** What a page needs to know about the team around it. */
export interface TeamScope {
  project: string;
  /** Agents by name, for their logos. */
  team: Record<string, Backend>;
  /** Open an agent's chat. */
  onPick: (agent: string) => void;
  /** The dashboard may act (answer, message, move things), not only show. */
  controls?: boolean;
  /** The agents, for the pickers of the controls. */
  agents?: { name: string; role?: string; backend: string; state?: string }[];
}

export const Svg = ({ children, className }: { children: ReactNode; className?: string }) => (
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden className={cn("size-4 flex-none", className)}>
    {children}
  </svg>
);

/** A page's top bar: its name, what it holds, and its controls on the right. */
export function PageBar({ title, note, children }: { title: string; note?: ReactNode; children?: ReactNode }) {
  return (
    <header className="flex min-h-13 flex-none flex-wrap items-center gap-x-3 gap-y-2 border-b border-border px-5 py-2">
      <h2 className="m-0 text-[15px] font-semibold tracking-tight">{title}</h2>
      {note && <div className="flex min-w-0 items-center gap-2 text-[12.5px] text-muted-foreground">{note}</div>}
      <div className="ml-auto flex flex-wrap items-center gap-2">{children}</div>
    </header>
  );
}

export const Section = ({ title, aside, children, className }: { title: string; aside?: ReactNode; children: ReactNode; className?: string }) => (
  <section className={cn("flex min-w-0 flex-col gap-2.5", className)}>
    <h3 className="m-0 flex items-center gap-2 text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
      {title}
      {aside && <span className="ml-auto normal-case tracking-normal">{aside}</span>}
    </h3>
    {children}
  </section>
);

/** A command the lead would type, shown as code. */
export const Cmd = ({ children }: { children: ReactNode }) => <code className="block overflow-x-auto whitespace-pre rounded-lg bg-muted/60 px-2.5 py-1.5 font-mono text-[11.5px] leading-relaxed">{children}</code>;

type Tone = "neutral" | "info" | "warning" | "danger" | "success" | "accent";

export const STAGE: Record<StageId, { label: string; tone: Tone; dot: string }> = {
  backlog: { label: "Backlog", tone: "neutral", dot: "bg-muted-foreground/50" },
  in_progress: { label: "In progress", tone: "info", dot: "bg-sky-500" },
  in_review: { label: "In review", tone: "warning", dot: "bg-amber-500" },
  in_qa: { label: "In QA", tone: "accent", dot: "bg-violet-500" },
  done: { label: "Done", tone: "success", dot: "bg-emerald-500" },
};

/** One row per state a task of a work graph can be in: words, colour and where it sorts. */
export const NODE: Record<NodeState, { label: string; tone: Tone; bar: string; ink: string; hint: string }> = {
  running: { label: "Running", tone: "info", bar: "bg-sky-500", ink: "text-sky-600 dark:text-sky-400", hint: "Its agent is working on it now" },
  review: { label: "To check", tone: "warning", bar: "bg-amber-500", ink: "text-amber-600 dark:text-amber-400", hint: "The turn finished; the lead has not accepted it yet" },
  ready: { label: "Ready", tone: "accent", bar: "bg-violet-500", ink: "text-violet-600 dark:text-violet-400", hint: "Everything it depends on is done" },
  failed: { label: "Failed", tone: "danger", bar: "bg-red-500", ink: "text-red-600 dark:text-red-400", hint: "Its turn failed or was stopped" },
  blocked: { label: "Blocked", tone: "warning", bar: "bg-orange-500", ink: "text-orange-600 dark:text-orange-400", hint: "Its agent cannot go on" },
  waiting: { label: "Waiting", tone: "neutral", bar: "bg-muted-foreground/30", ink: "text-muted-foreground", hint: "Something it depends on is not done" },
  done: { label: "Done", tone: "success", bar: "bg-emerald-500", ink: "text-emerald-600 dark:text-emerald-400", hint: "Finished and accepted" },
  skipped: { label: "Skipped", tone: "neutral", bar: "bg-muted-foreground/30", ink: "text-muted-foreground", hint: "Left out; what depends on it may start" },
};

export const NODE_ORDER: NodeState[] = ["running", "review", "ready", "failed", "blocked", "waiting", "done", "skipped"];

/** The glyph of a task's state. */
export function NodeGlyph({ state, className }: { state: NodeState; className?: string }) {
  const c = cn("size-4", NODE[state].ink, className);
  if (state === "running")
    return (
      <Svg className={cn(c, "animate-spin motion-reduce:animate-none")}>
        <path d="M8 1.8a6.2 6.2 0 1 1-6.2 6.2" />
      </Svg>
    );
  if (state === "done")
    return (
      <Svg className={c}>
        <circle cx="8" cy="8" r="6.2" />
        <path d="M5.4 8.2l1.8 1.8 3.4-3.7" />
      </Svg>
    );
  if (state === "failed")
    return (
      <Svg className={c}>
        <circle cx="8" cy="8" r="6.2" />
        <path d="M5.9 5.9l4.2 4.2M10.1 5.9l-4.2 4.2" />
      </Svg>
    );
  if (state === "review")
    return (
      <Svg className={c}>
        <path d="M1.6 8s2.4-4.4 6.4-4.4S14.400 8 14.400 8s-2.4 4.400-6.4 4.400S1.600 8 1.600 8z" />
        <circle cx="8" cy="8" r="1.8" />
      </Svg>
    );
  if (state === "blocked")
    return (
      <Svg className={c}>
        <circle cx="8" cy="8" r="6.2" />
        <path d="M5.2 8h5.600" />
      </Svg>
    );
  if (state === "ready")
    return (
      <Svg className={c}>
        <circle cx="8" cy="8" r="6.2" />
        <path d="M6.800 5.600l3.400 2.400-3.400 2.400z" fill="currentColor" />
      </Svg>
    );
  if (state === "skipped")
    return (
      <Svg className={c}>
        <circle cx="8" cy="8" r="6.2" />
        <path d="M5.400 6l2.600 2-2.600 2M8.600 6l2.600 2-2.600 2" />
      </Svg>
    );
  return (
    <Svg className={c}>
      <circle cx="8" cy="8" r="6.2" strokeDasharray="2 2.4" />
    </Svg>
  );
}
