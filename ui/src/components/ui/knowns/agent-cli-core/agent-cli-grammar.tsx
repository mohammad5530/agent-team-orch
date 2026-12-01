"use client";
/** @registry part-of="agent-cli-core" */
/** The grammar every look draws its session in: messages, thinking, tool calls, diffs, todos, permissions, the prompt and the status line, each in the look's own kind. */

import { useEffect, useId, useMemo, useRef, useState, type ComponentType, type KeyboardEvent, type ReactNode } from "react";
import { cn, focusRing } from "@/lib/knowns/utils";
import { Own, useCliLook } from "./agent-cli-look";
import { toolVerb, type AgentCliPreset } from "./agent-cli-skins";
import { CHOICES, DEFAULT_COMMANDS, diffOf, formatThink, permissionKey, slashKey, slashMatches, slashWindow, spinnerFrame, todoProgress, type DiffSource, type PermissionChoice, type SlashCommand, type StatusSegment, type TodoView, type ToolDiff, type ToolState } from "./agent-cli-utils";

/* ── Messages ────────────────────────────────────────────────────────────────────────────────────────────────── */

/** Inline `code` in agent text. */
function Prose({ text, caret }: { text: string; caret?: boolean }) {
  const parts = text.split(/(`[^`]+`)/g);
  return (
    <p className="m-0 break-words whitespace-pre-wrap">
      {parts.map((p, i) =>
        p.startsWith("`") && p.endsWith("`") && p.length > 2 ? (
          <code key={i} className="font-[inherit] text-[var(--cli-arg)]">
            {p.slice(1, -1)}
          </code>
        ) : (
          p
        ),
      )}
      {caret && <span aria-hidden className="ml-px inline-block h-[1.05em] w-[0.5em] translate-y-[0.18em] bg-[var(--cli-fg)]/70" />}
    </p>
  );
}

const GUTTER = "flex h-[1.6em] w-[2ch] flex-none items-center select-none";
/** Agent text and quiet tool rows start where the text of a railed user line does. */
const INDENT = "pl-[2ch]";

const RAIL_ROWS = Array.from({ length: 64 }, (_, i) => <span key={i}>{"┃"}</span>);
const GUIDE_ROWS = Array.from({ length: 64 }, (_, i) => <span key={i}>{"│"}</span>);

/**
 * A rail down the left of a block, drawn as the CLI draws it: a ┃ (or a thin │ guide) in the first cell of every line,
 * clipped to the block's height. Never a coloured CSS border. The block needs `relative` and its text a left pad.
 */
export function GlyphRail({ className, thin }: { className?: string; thin?: boolean }) {
  return (
    <span aria-hidden data-role="rail" className={cn("pointer-events-none absolute inset-y-0 left-0 flex w-[1ch] flex-col overflow-hidden leading-[inherit] select-none", className)}>
      {thin ? GUIDE_ROWS : RAIL_ROWS}
    </span>
  );
}

/**
 * A glyph from the skin. Two are drawn: the record dot shows as a colour emoji in some fonts, and the hooked corner
 * is missing from many monospace fonts.
 */
function Glyph({ g }: { g: string }) {
  if (g === "⏺") return <span className="inline-block size-[0.6em] rounded-full bg-current" />;
  if (g === "⎿") return <span className="inline-block h-[0.75em] w-[0.8em] -translate-y-[0.2em] border-b border-l border-current" />;
  return <>{g}</>;
}

export interface CliMessageProps {
  /** user: the person's line; agent: the agent's text (backticks mark code); note: a quiet line. */
  role: "user" | "agent" | "note";
  text: string;
  /** Still streaming: a caret at the end. */
  streaming?: boolean;
  tone?: "muted" | "warn";
  preset?: AgentCliPreset;
}

/** One line of the conversation, as the look draws it. */
export function CliMessage({ role, text, streaming, tone = "muted", preset }: CliMessageProps) {
  const look = useCliLook(preset);
  const { skin } = look;
  let body: ReactNode;
  if (role === "user") {
    const glyph = (
      <span aria-hidden className={cn("w-[2ch] flex-none select-none", skin.user === "plain" ? "font-bold" : "text-[var(--cli-dim)]")}>
        {skin.prompt}
      </span>
    );
    const words = (
      <p className="m-0 min-w-0 flex-1 break-words whitespace-pre-wrap">
        <span className="sr-only">You: </span>
        {text}
      </p>
    );
    body =
      skin.user === "plain" ? (
        <div data-role="user" className="flex text-[var(--cli-user-fg)]">
          {glyph}
          {words}
        </div>
      ) : (
        <div
          data-role="user"
          className={cn(
            "-mx-3 flex bg-[var(--cli-user)] px-3 py-0.5 text-[var(--cli-user-fg)] @[34rem]:-mx-4 @[34rem]:px-4",
            skin.user === "rail" && "relative mx-0 px-[2ch] py-2 @[34rem]:mx-0 @[34rem]:px-[2ch]",
          )}
        >
          {skin.user === "rail" && <GlyphRail className="text-[var(--cli-accent)]" />}
          {skin.user === "row" && glyph}
          {words}
        </div>
      );
  } else if (role === "agent") {
    body = (
      <div data-role="agent" className={cn("flex items-start text-[var(--cli-say)]", skin.user === "rail" && INDENT)}>
        {skin.say !== null && (
          <span aria-hidden className={GUTTER}>
            {skin.say ? (
              <span className="text-[var(--cli-fg)]">
                <Glyph g={skin.say} />
              </span>
            ) : <span className="block size-[0.5em] rounded-[var(--cli-dot)] bg-[var(--cli-fg)]" />}
          </span>
        )}
        <div className="min-w-0 flex-1">
          <Prose text={text} caret={streaming} />
        </div>
      </div>
    );
  } else {
    body = <p className={cn("m-0", skin.say !== null && "pl-[2ch]", skin.user === "rail" && INDENT, tone === "warn" ? "text-[var(--cli-warn)]" : "text-[var(--cli-muted)]")}>{text}</p>;
  }
  return <Own look={look}>{body}</Own>;
}

export interface CliThinkingProps {
  /** Ms thought so far, or in all. */
  elapsed: number;
  done?: boolean;
  /** A one-line gist, once done. */
  text?: string;
  preset?: AgentCliPreset;
}

/** The agent thinking, then how long it thought. */
export function CliThinking({ elapsed, done, text, preset }: CliThinkingProps) {
  const look = useCliLook(preset);
  const { skin, t } = look;
  if (skin.tool === "line" && !done)
    return (
      <Own look={look}>
        <div data-role="think" className="relative pl-[2ch]">
          <GlyphRail className="text-[var(--cli-frame)]" />
          <p className="m-0 flex items-start">
            <span aria-hidden className={cn(GUTTER, "text-[var(--cli-frame)]")}>
              {skin.thought}
            </span>
            <span className="text-[var(--cli-fg)]">{skin.words.thinking(formatThink(elapsed))}</span>
          </p>
        </div>
      </Own>
    );
  return (
    <Own look={look}>
      <div data-role="think" className={cn("text-[var(--cli-muted)]", skin.user === "rail" && INDENT)}>
        <p className={cn("m-0 flex items-start", !done && "text-[var(--cli-accent)]")}>
          <span aria-hidden className={cn(GUTTER, done && "text-[var(--cli-dim)]")}>
            {done ? skin.thought : spinnerFrame(t, skin.spinner)}
          </span>
          <span>{done ? skin.words.thought(formatThink(elapsed)) : skin.words.thinking(formatThink(elapsed))}</span>
        </p>
        {done && text && <p className="m-0 ml-[2ch] italic">{text}</p>}
      </div>
    </Own>
  );
}

export interface CliWorkingProps {
  /** Ms the turn has run. */
  elapsed: number;
  preset?: AgentCliPreset;
}

/** The busy line while a turn runs. */
export function CliWorking({ elapsed, preset }: CliWorkingProps) {
  const look = useCliLook(preset);
  const { skin, t } = look;
  const time = formatThink(elapsed);
  return (
    <Own look={look}>
      <p data-role="working" className={cn("m-0 flex items-start", skin.user === "rail" && INDENT)}>
        <span aria-hidden className={cn(GUTTER, "text-[var(--cli-accent)]")}>
          {spinnerFrame(t, skin.spinner)}
        </span>
        <span className="min-w-0">
          <span className={cn("text-[var(--cli-accent)]", skin.tool === "exec" && "font-bold text-[var(--cli-fg)]")}>{skin.words.working}</span>{" "}
          <span className="text-[var(--cli-muted)] tabular-nums">{skin.words.workingHint(time)}</span>
        </span>
        {skin.header === "status" && (
          <span className="ml-auto flex-none pl-4 text-[var(--cli-dim)]">
            [<span className="text-[var(--cli-fg)]">stop</span>]
          </span>
        )}
      </p>
    </Own>
  );
}

/* ── Diff ────────────────────────────────────────────────────────────────────────────────────────────────────── */

export interface CliDiffProps extends DiffSource {
  path: string;
  /** Ready lines (a ToolDiff), instead of before/after or a patch. */
  diff?: ToolDiff;
  /** Rows shown before "+N lines". Default 14. */
  maxRows?: number;
  preset?: AgentCliPreset;
}

/** A change as the look prints it: numbered rows, added and removed. */
export function CliDiff({ path, before, after, patch, diff: given, maxRows = 14, preset }: CliDiffProps) {
  const look = useCliLook(preset);
  const { skin } = look;
  const diff = useMemo(() => given ?? diffOf(path, { before, after, patch }), [given, path, before, after, patch]);
  const [open, setOpen] = useState(false);
  const shown = diff.lines.slice(0, diff.shown);
  const cut = !open && shown.length > maxRows ? shown.length - maxRows : 0;
  const rows = cut ? shown.slice(0, maxRows) : shown;
  const width = String(Math.max(...diff.lines.map((l) => l.newNo ?? l.oldNo ?? 0), 1)).length;
  const tinted = skin.diff === "framed" || skin.diff === "box";
  const table = (
    <div role="table" aria-label={`Changes to ${diff.path}`} className={cn("overflow-x-auto", tinted && "py-1")}>
      {rows.map((l, i) => (
        <div
          key={i}
          role="row"
          className={cn("flex min-w-max pr-3", tinted && l.type === "add" && "bg-[var(--cli-add-bg)]", tinted && l.type === "del" && "bg-[var(--cli-del-bg)]")}
        >
          <span role="cell" className="w-[calc(var(--w)*1ch+1ch)] flex-none pr-[1ch] text-right text-[var(--cli-dim)] tabular-nums select-none" style={{ ["--w" as string]: width }}>
            {l.type === "del" ? l.oldNo : l.newNo}
          </span>
          <span
            role="cell"
            aria-label={l.type === "add" ? "added" : l.type === "del" ? "removed" : undefined}
            className={cn("w-[2ch] flex-none select-none", l.type === "add" ? "text-[var(--cli-add)]" : l.type === "del" ? "text-[var(--cli-del)]" : "text-transparent")}
          >
            {l.type === "add" ? "+" : l.type === "del" ? "-" : " "}
          </span>
          <span role="cell" className={cn("whitespace-pre", !tinted && (l.type === "add" ? "text-[var(--cli-add)]" : l.type === "del" ? "text-[var(--cli-del)]" : "text-[var(--cli-muted)]"))}>
            {tinted && l.marks?.length ? marked(l.text, l.marks, l.type) : l.text || " "}
          </span>
        </div>
      ))}
    </div>
  );
  const more = (cut > 0 || (open && shown.length > maxRows)) && (
    <button
      type="button"
      onClick={() => setOpen(!open)}
      aria-expanded={open}
      className={cn("block text-left text-[var(--cli-muted)] hover:text-[var(--cli-fg)]", tinted && "w-full border-t border-[var(--cli-border)] px-2.5 py-1", focusRing)}
    >
      {cut > 0 ? `+${cut} lines` : "Show less"}
    </button>
  );
  let body: ReactNode;
  if (skin.diff === "box")
    body = (
      <div data-diff={diff.path} className="mt-1 overflow-hidden rounded-[6px] border border-[var(--cli-border)]">
        <div className="flex items-center gap-2 border-b border-[var(--cli-border)] bg-[var(--cli-panel)] px-2.5 py-1">
          <span className="min-w-0 truncate">{diff.path}</span>
          <span className="ml-auto flex-none tabular-nums">
            <span className="text-[var(--cli-add)]">+{diff.added}</span> <span className="text-[var(--cli-del)]">-{diff.removed}</span>
          </span>
        </div>
        {table}
        {more}
      </div>
    );
  else if (skin.diff === "framed")
    body = (
      <div data-diff={diff.path} className="mt-1 overflow-hidden border border-[var(--cli-border)] bg-[var(--cli-panel)]">
        {table}
        {more}
      </div>
    );
  else
    body = (
      <div data-diff={diff.path} className={cn("mt-0.5", skin.diff === "gutter" && "relative pl-[2ch]")}>
        {skin.diff === "gutter" && <GlyphRail className="text-[var(--cli-frame)]" />}
        {table}
        {more}
      </div>
    );
  return <Own look={look}>{body}</Own>;
}

function marked(text: string, marks: [number, number][], type: string) {
  const out: ReactNode[] = [];
  let at = 0;
  marks.forEach(([s, e], i) => {
    if (s > at) out.push(text.slice(at, s));
    out.push(
      <span key={i} className={type === "add" ? "rounded-[2px] bg-[var(--cli-add-bg)] text-[var(--cli-add)]" : "rounded-[2px] bg-[var(--cli-del-bg)] text-[var(--cli-del)]"}>
        {text.slice(s, e)}
      </span>,
    );
    at = e;
  });
  out.push(text.slice(at));
  return out;
}

/* ── Tool call ───────────────────────────────────────────────────────────────────────────────────────────────── */

const STATE_COLOR: Record<ToolState, string> = {
  waiting: "text-[var(--cli-warn)]",
  running: "text-[var(--cli-accent)]",
  done: "text-[var(--cli-ok)]",
  failed: "text-[var(--cli-err)]",
  denied: "text-[var(--cli-muted)]",
};

const PICKED_TEXT: Record<PermissionChoice, string> = { once: "Allowed once", session: "Allowed for this session", deny: "Denied" };

export interface CliToolCallProps {
  /** Any name: Read, Shell, MyPlugin.search. */
  tool: string;
  /** What it was called with, as shown: a path, a command, `query: "x"`. */
  args?: string;
  /** Default "done". */
  state?: ToolState;
  /** Printed output; long output folds behind "+N lines". */
  output?: string;
  /** Output still streaming: the newest lines show. */
  streaming?: boolean;
  /** The one-line result. */
  summary?: string;
  error?: string;
  /** Your own result view, under the row: a table of hits, a card, a chart. */
  result?: ReactNode;
  /** A change it made. */
  diff?: ToolDiff | (DiffSource & { path: string });
  /** How its permission prompt was answered. */
  permission?: PermissionChoice;
  /** Lines of output shown before "+N lines". Default 4. */
  collapseAfter?: number;
  /** Calls it made, nested under it (more CliToolCall). */
  children?: ReactNode;
  /** Draws the target in a verb-and-target row, as a look colours a command. */
  renderArgs?: (args: string) => ReactNode;
  preset?: AgentCliPreset;
}

/** One tool call: its head line in the look's grammar, then output, diff, result and nested calls. */
export function CliToolCall({ tool, args, state = "done", output, streaming, summary, error, result, diff: diffProp, permission, collapseAfter = 4, children, renderArgs, preset }: CliToolCallProps) {
  const look = useCliLook(preset);
  const { skin, t } = look;
  const [expanded, setExpanded] = useState(false);
  const diff = useMemo(() => (diffProp ? ("lines" in diffProp ? diffProp : diffOf(diffProp.path, diffProp)) : undefined), [diffProp]);
  const lines = output ? output.replace(/\n$/, "").split("\n") : [];
  const extra = lines.length - collapseAfter;
  // While it streams the newest lines show; once it ends the first ones, with the rest behind +N.
  const visible = expanded || extra <= 0 ? lines : streaming ? lines.slice(-collapseAfter) : lines.slice(0, collapseAfter);
  const blinkOff = state === "running" && Math.floor(t / 500) % 2 === 1;
  const { verb, called } = toolVerb(tool);

  const bullet = (
    <span aria-hidden className={cn(GUTTER, STATE_COLOR[state], skin.tool === "line" && state === "done" && "hidden")}>
      {skin.bullet ? (
        <span className={cn(blinkOff && "opacity-30")}>
          <Glyph g={skin.bullet} />
        </span>
      ) : state === "running" ? (
        <span className="leading-none">{spinnerFrame(t, skin.spinner)}</span>
      ) : (
        <span className={cn("block size-[0.5em] rounded-[var(--cli-dot)]", state === "denied" ? "border border-current" : "bg-current")} />
      )}
    </span>
  );
  const counts = diff && (
    <span className="tabular-nums">
      {" "}(<span className="text-[var(--cli-add)]">+{diff.added}</span> <span className="text-[var(--cli-del)]">-{diff.removed}</span>)
    </span>
  );
  let head: ReactNode;
  switch (skin.tool) {
    case "call":
      head = (
        <>
          <span>{tool}</span>
          {args !== undefined && (
            <>
              <span className="text-[var(--cli-dim)]">(</span>
              <span className="text-[var(--cli-arg)]">{args}</span>
              <span className="text-[var(--cli-dim)]">)</span>
            </>
          )}
        </>
      );
      break;
    case "exec":
      head = called ? (
        <>
          <span className="font-bold">Called</span> <span>{tool}</span>
          {args !== undefined && <span className="text-[var(--cli-arg)]">({args})</span>}
        </>
      ) : (
        <>
          <span className="font-bold text-[var(--cli-verb,currentColor)]">{state === "running" ? verbing(verb) : verb}</span>
          {args && <span className="text-[var(--cli-arg)]"> {renderArgs ? renderArgs(args) : skin.argParens ? `(${args})` : args}</span>}
          {counts}
        </>
      );
      break;
    case "line":
      head = (
        <>
          <span className={cn(state === "done" ? "text-[var(--cli-muted)]" : "font-semibold")}>{called ? tool : tool.toLowerCase()}</span>
          {args && <span className="text-[var(--cli-arg)]"> {args}</span>}
          {state === "done" && summary && !lines.length && <span className="text-[var(--cli-dim)]"> · {summary}</span>}
        </>
      );
      break;
    case "plain":
      head = (
        <>
          <span className="font-semibold">{tool}</span>
          {args && <span className="text-[var(--cli-muted)]"> {args}</span>}
        </>
      );
      break;
    case "block":
      head =
        plainIcon(tool) === "$" ? (
          <span className="font-bold">$ {args}</span>
        ) : called ? (
          <>
            <span className="font-bold">{tool}</span>
            {args && <span className="text-[var(--cli-muted)]"> {args}</span>}
          </>
        ) : (
          <>
            <span className="font-bold">{tool.toLowerCase()}</span>
            {args && <span className="text-[var(--cli-arg)]"> {args}</span>}
          </>
        );
      break;
    case "icon":
      head = (
        <>
          {plainIcon(tool) === "$" ? <span className="text-[var(--cli-fg)]">$ {args}</span> : <>{tool}{args && ` ${args}`}</>}
          {state === "done" && summary && !error && <span> ({summary})</span>}
          {state === "running" && <span>…</span>}
        </>
      );
      break;
  }

  const autoSummary = skin.tool === "call" && diff && !summary && !error ? skin.words.changed(diff.path, diff.added, diff.removed) : undefined;
  const summaryText = error ?? summary ?? autoSummary;
  const showSummary = summaryText && !(skin.tool === "line" && state === "done" && !error && !lines.length);
  const notes = [
    state === "waiting" && <p key="w" className="m-0 text-[var(--cli-warn)]">Waiting for your answer</p>,
    permission && permission !== "deny" && <p key="p" className="m-0 text-[var(--cli-muted)]">{PICKED_TEXT[permission]}</p>,
    state === "denied" && <p key="d" className="m-0 text-[var(--cli-muted)]">Denied, not run</p>,
  ].filter(Boolean);
  const hasBody = notes.length > 0 || visible.length > 0 || Boolean(diff && diff.shown > 0) || Boolean(showSummary) || result !== undefined;
  const hooked = skin.result && (skin.tool === "call" || skin.tool === "exec");

  const body = hasBody && (
    <div className="ml-[2ch] flex min-w-0">
      {hooked && (
        <span aria-hidden className="w-[2ch] flex-none text-[var(--cli-dim)] select-none">
          <Glyph g={skin.result} />
        </span>
      )}
      <div className="min-w-0 flex-1">
        {notes}
        {autoSummary && <p className="m-0 text-[var(--cli-muted)]">{autoSummary}</p>}
        {visible.length > 0 && (
          <div className="text-[var(--cli-muted)]">
            {streaming && extra > 0 && !expanded && <p className="m-0">… {extra} earlier lines</p>}
            <pre className="m-0 overflow-x-auto font-[inherit] whitespace-pre">{visible.join("\n")}</pre>
            {!streaming && extra > 0 && (
              <button type="button" onClick={() => setExpanded(!expanded)} aria-expanded={expanded} className={cn("rounded-[4px] text-[var(--cli-dim)] hover:text-[var(--cli-fg)]", focusRing)}>
                {expanded ? "Show less" : `+${extra} lines`}
              </button>
            )}
          </div>
        )}
        {diff && diff.shown > 0 && <CliDiff path={diff.path} diff={diff} />}
        {result !== undefined && <div className="min-w-0 py-0.5">{result}</div>}
        {showSummary && !autoSummary && (
          <p className={cn("m-0", error ? "text-[var(--cli-err)]" : "text-[var(--cli-muted)]")}>
            {!hooked && skin.result && <span aria-hidden className="select-none">{skin.result} </span>}
            {summaryText}
          </p>
        )}
      </div>
    </div>
  );

  if (skin.tool === "icon") {
    // A quiet row with the tool's icon; with output, a diff or a result, a tinted panel with its title on top.
    const tone = state === "failed" ? "text-[var(--cli-err)]" : state === "waiting" ? "text-[var(--cli-warn)]" : "text-[var(--cli-muted)]";
    // A shell row has no icon: its command starts with "$".
    const icon = state === "running" ? spinnerFrame(t, skin.spinner) : plainIcon(tool) === "$" ? null : plainIcon(tool);
    const row = (
      <p className={cn("m-0 flex min-w-0 items-start", tone, state === "denied" && "line-through")}>
        {icon && (
          <span aria-hidden className={cn(GUTTER, state === "running" && "text-[var(--cli-accent)]")}>
            {icon}
          </span>
        )}
        <span className="min-w-0 break-words">{head}</span>
      </p>
    );
    const panel = visible.length > 0 || Boolean(diff && diff.shown > 0) || result !== undefined;
    return (
      <Own look={look}>
        <div data-tool={tool} data-state={state} className={cn(panel ? "bg-[var(--cli-panel)] px-[2ch] py-2" : INDENT)}>
          {row}
          {(panel || notes.length > 0 || error) && (
            <div className={cn("min-w-0", panel && "mt-1")}>
              {notes}
              {visible.length > 0 && (
                <div className="text-[var(--cli-muted)]">
                  {streaming && extra > 0 && !expanded && <p className="m-0">… {extra} earlier lines</p>}
                  <pre className="m-0 overflow-x-auto font-[inherit] whitespace-pre">{visible.join("\n")}</pre>
                  {!streaming && extra > 0 && (
                    <button type="button" onClick={() => setExpanded(!expanded)} aria-expanded={expanded} className={cn("rounded-[4px] text-[var(--cli-dim)] hover:text-[var(--cli-fg)]", focusRing)}>
                      {expanded ? "Show less" : `+${extra} lines`}
                    </button>
                  )}
                </div>
              )}
              {diff && diff.shown > 0 && <CliDiff path={diff.path} diff={diff} />}
              {result !== undefined && <div className="min-w-0 py-0.5">{result}</div>}
              {error && <p className="m-0 text-[var(--cli-err)]">{error}</p>}
              {panel && summary && !error && state !== "done" && <p className="m-0 text-[var(--cli-muted)]">{summary}</p>}
            </div>
          )}
          {children && <div className="mt-1 flex flex-col gap-1.5">{children}</div>}
        </div>
      </Own>
    );
  }

  if (skin.tool === "block") {
    // A full-width block, tinted by state: pending while it runs or waits, then done or failed.
    const tint = state === "failed" ? "bg-[var(--cli-tool-err,var(--cli-panel))]" : state === "done" ? "bg-[var(--cli-tool-ok,var(--cli-panel))]" : "bg-[var(--cli-tool-run,var(--cli-panel))]";
    return (
      <Own look={look}>
        <div data-tool={tool} data-state={state} className={cn("-mx-3 px-3 py-2 @[34rem]:-mx-4 @[34rem]:px-4", tint)}>
          <p className={cn("m-0 min-w-0 break-words", state === "denied" && "text-[var(--cli-muted)] line-through")}>{head}</p>
          <div className="min-w-0">
            {notes}
            {visible.length > 0 && (
              <div className="mt-1 text-[var(--cli-muted)]">
                {streaming && extra > 0 && !expanded && <p className="m-0">... ({extra} earlier lines)</p>}
                <pre className="m-0 overflow-x-auto font-[inherit] whitespace-pre">{visible.join("\n")}</pre>
                {!streaming && extra > 0 && (
                  <button type="button" onClick={() => setExpanded(!expanded)} aria-expanded={expanded} className={cn("rounded-[4px] text-left hover:text-[var(--cli-fg)]", focusRing)}>
                    {expanded ? "Show less" : `... (${extra} more lines)`}
                  </button>
                )}
              </div>
            )}
            {diff && diff.shown > 0 && <CliDiff path={diff.path} diff={diff} />}
            {result !== undefined && <div className="min-w-0 py-0.5">{result}</div>}
            {error && <p className="m-0 mt-1 text-[var(--cli-err)]">{error}</p>}
            {summary && !error && <p className="m-0 mt-1 text-[var(--cli-muted)]">{summary}</p>}
          </div>
          {children && <div className="mt-2 flex flex-col gap-1.5">{children}</div>}
        </div>
      </Own>
    );
  }

  const card = skin.tool === "line" && state !== "done";
  return (
    <Own look={look}>
      <div data-tool={tool} data-state={state} className={cn(card && "relative pl-[2ch]")}>
        {card && <GlyphRail className={state === "failed" ? "text-[var(--cli-err)]" : state === "waiting" ? "text-[var(--cli-warn)]" : "text-[var(--cli-ok)]"} />}
        <div className="flex items-start">
          {bullet}
          <p className="m-0 min-w-0 break-words">{head}</p>
        </div>
        {body}
        {children && (
          <div className="relative mt-1 ml-[2ch] flex flex-col gap-1.5 pl-[2ch]">
            <GlyphRail thin className="text-[var(--cli-border)]" />
            {children}
          </div>
        )}
      </div>
    </Own>
  );
}

/** The quiet look's icon per tool: read, search, write, fetch, web search, shell; anything else is a gear. */
function plainIcon(tool: string): string {
  const t = tool.toLowerCase();
  if (t === "read" || t === "view" || t === "open") return "→";
  if (t === "grep" || t === "glob" || t === "search" || t === "find" || t === "list") return "✱";
  if (t === "edit" || t === "write" || t === "update" || t === "patch") return "←";
  if (t === "fetch" || t === "webfetch") return "%";
  if (t === "websearch") return "◈";
  if (t === "bash" || t === "shell" || t === "run") return "$";
  return "⚙";
}

const verbing = (verb: string) => ({ Ran: "Running", Read: "Reading", Edited: "Editing", Wrote: "Writing", Searched: "Searching", Fetched: "Fetching" })[verb] ?? verb;

/* ── Todos ───────────────────────────────────────────────────────────────────────────────────────────────────── */

export interface CliTodosProps {
  items: { id?: string; title: string; state?: TodoView["state"] }[];
  /** The heading. Default: the look's word for the plan. */
  title?: string;
  preset?: AgentCliPreset;
}

/** The agent's plan as a checklist, in the look's glyphs. */
export function CliTodos({ items, title, preset }: CliTodosProps) {
  const look = useCliLook(preset);
  const { skin } = look;
  const todos: TodoView[] = items.map((x, i) => ({ id: x.id ?? `todo${i}`, title: x.title, state: x.state ?? "pending" }));
  const progress = todoProgress(todos);
  const heading = title ?? skin.words.todos;
  return (
    <Own look={look}>
      <div data-role="todos">
        <p className="m-0 flex items-baseline gap-2">
          <span className="font-semibold">{heading}</span>
          <span className="text-[var(--cli-muted)] tabular-nums">
            {progress.done} of {progress.total} done
          </span>
        </p>
        <ul aria-label={heading} className="m-0 mt-1 grid list-none gap-x-6 p-0 @[34rem]:grid-cols-2">
          {todos.map((todo) => (
            <li key={todo.id} className={cn("flex min-w-0 gap-[1ch]", todo.state === "done" && "text-[var(--cli-muted)]", todo.state === "active" && "font-semibold text-[var(--cli-accent)]", todo.state === "failed" && "text-[var(--cli-err)]")}>
              <span aria-hidden className={cn("flex-none select-none", todo.state === "done" && "text-[var(--cli-ok)]")}>
                {skin.todo[todo.state === "done" ? 2 : todo.state === "active" ? 1 : 0]}
              </span>
              <span className={cn("min-w-0 truncate", todo.state === "done" && "line-through decoration-[var(--cli-muted)]/60")}>
                {todo.title}
                <span className="sr-only">, {todo.state === "active" ? "in progress" : todo.state}</span>
              </span>
            </li>
          ))}
        </ul>
      </div>
    </Own>
  );
}

/* ── Permission ──────────────────────────────────────────────────────────────────────────────────────────────── */

export interface CliPermissionProps {
  id?: string;
  /** The tool asking: its name goes into the "for this session" choice. */
  tool: string;
  /** What it wants to do: "Edit src/a.ts", "Run make test". */
  title: string;
  /** The command or change, shown as is. */
  detail?: string;
  /** A choice shown as pressed (a scripted answer about to land). */
  pressed?: PermissionChoice;
  onPick?: (choice: PermissionChoice) => void;
  /** Take focus on mount, for keyboard answers. */
  autoFocus?: boolean;
  preset?: AgentCliPreset;
}

/** A numbered permission prompt. Keys: 1-3 or y/a/n pick, arrows move, Enter picks, Escape denies. */
export function CliPermission({ id = "permission", tool, title, detail, pressed, onPick, autoFocus, preset }: CliPermissionProps) {
  const look = useCliLook(preset);
  const { skin } = look;
  const [index, setIndex] = useState(0);
  const ref = useRef<HTMLDivElement>(null);
  const pressedAt = pressed ? CHOICES.indexOf(pressed) : -1;
  const active = pressedAt >= 0 ? pressedAt : index;
  useEffect(() => {
    if (autoFocus) ref.current?.focus({ preventScroll: true });
  }, [autoFocus]);
  const onKey = (e: KeyboardEvent) => {
    const r = permissionKey({ index }, e.key, e.shiftKey);
    if (!r) return;
    e.preventDefault();
    if ("pick" in r) onPick?.(r.pick);
    else setIndex(r.index);
  };
  const optionId = (i: number) => `${id}-choice-${i}`;
  const labels = skin.words.choices(tool);
  const question = skin.words.question(tool);
  const list = (
    <div
      ref={ref}
      role="listbox"
      tabIndex={0}
      aria-labelledby={`${id}-q`}
      aria-activedescendant={optionId(active)}
      onKeyDown={onKey}
      className={cn("flex rounded-[2px]", skin.permission === "chips" ? "flex-wrap gap-[1ch]" : "mt-1 flex-col", focusRing)}
    >
      {CHOICES.map((c, i) => {
        const on = i === active;
        return (
          <div
            key={c}
            id={optionId(i)}
            role="option"
            aria-selected={on}
            onClick={() => onPick?.(c)}
            onPointerEnter={() => setIndex(i)}
            className={cn(
              "flex cursor-pointer gap-[1ch] py-px",
              skin.permission === "frame" && cn("px-[1ch]", on && "bg-[var(--cli-sel)] font-semibold"),
              skin.permission === "box" && cn("rounded-[4px] px-1.5", on && "bg-[var(--cli-sel)] text-[var(--cli-accent)]"),
              skin.permission === "list" && (on ? "text-[var(--cli-ask)]" : ""),
              skin.permission === "gutter" && (on ? "font-semibold text-[var(--cli-fg)]" : "text-[var(--cli-muted)]"),
              skin.permission === "frame" && !on && "text-[var(--cli-muted)]",
              skin.permission === "chips" && cn("px-[1ch]", on ? "bg-[var(--cli-accent)] text-[var(--cli-badge-fg)]" : "text-[var(--cli-muted)]"),
            )}
          >
            {skin.permission === "chips" ? null : skin.radios ? (
              <span aria-hidden className="flex-none tabular-nums select-none">
                {i + 1} <span className={on ? "" : "text-[var(--cli-dim)]"}>{on ? "(●)" : "(○)"}</span>
              </span>
            ) : (
              <>
                <span aria-hidden className={cn("w-[1ch] flex-none font-bold select-none", skin.permission === "frame" ? "text-[var(--cli-accent)]" : skin.permission === "list" ? "text-[var(--cli-fg)]" : "")}>
                  {on ? skin.pointer : " "}
                </span>
                <span className="flex-none tabular-nums">{i + 1}.</span>
              </>
            )}
            <span className="min-w-0">{labels[i]}</span>
          </div>
        );
      })}
    </div>
  );
  const detailBlock = detail && (
    <pre className={cn("m-0 mt-1 overflow-x-auto font-[inherit] break-words whitespace-pre-wrap", skin.permission === "box" ? "rounded-[4px] bg-[var(--cli-bg)] px-2 py-1" : skin.permission === "frame" ? "" : "text-[var(--cli-muted)]")}>{detail}</pre>
  );
  const hint = <p className="m-0 mt-1.5 text-[0.92em] text-[var(--cli-dim)]">{keyHints(skin.words.permissionHint)}</p>;
  let body: ReactNode;
  switch (skin.permission) {
    case "frame":
      body = (
        <fieldset data-permission={id} className="m-0 min-w-0 border border-[var(--cli-ask)] px-[1.5ch] pt-0.5 pb-2">
          <legend className="px-[1ch] text-[var(--cli-accent)]">{title}</legend>
          {detailBlock}
          <p id={`${id}-q`} className="m-0 mt-1.5">
            {question}
          </p>
          {list}
          {hint}
        </fieldset>
      );
      break;
    case "list":
      body = (
        <div data-permission={id} className="min-w-0">
          <p className="m-0 font-semibold text-[var(--cli-verb,currentColor)]">{title}</p>
          {detailBlock && <div className="ml-[2ch]">{detailBlock}</div>}
          <p id={`${id}-q`} className="m-0 mt-1.5">
            {question}
          </p>
          {list}
          {hint}
        </div>
      );
      break;
    case "gutter":
      body = (
        <div data-permission={id} className="min-w-0">
          <div className="relative pl-[2ch]">
            <GlyphRail className="text-[var(--cli-ask)]" />
            <p className="m-0">{title}</p>
            {detailBlock}
            <p id={`${id}-q`} className="sr-only">
              {question}
            </p>
            <div className="mt-1">{list}</div>
          </div>
          {hint}
        </div>
      );
      break;
    case "chips":
      body = (
        <div data-permission={id} className="relative min-w-0 bg-[var(--cli-panel)]">
          <GlyphRail className="text-[var(--cli-ask)]" />
          <div className="px-[2ch] py-2">
            <p id={`${id}-q`} className="m-0">
              <span aria-hidden className="mr-[1ch] text-[var(--cli-warn)]">
                △
              </span>
              {question}
            </p>
            <p className="m-0 flex min-w-0 pl-[2ch] text-[var(--cli-muted)]">
              <span aria-hidden className="w-[2ch] flex-none select-none">
                {plainIcon(tool)}
              </span>
              <span className="min-w-0 break-words">{title}</span>
            </p>
            {detailBlock && <div className="pl-[2ch]">{detailBlock}</div>}
          </div>
          <div className="flex flex-wrap items-center gap-x-[2ch] gap-y-1 bg-[var(--cli-sel)] px-[2ch] py-1.5">
            {list}
            <span className="ml-auto text-[0.92em] text-[var(--cli-dim)]">{skin.words.permissionHint}</span>
          </div>
        </div>
      );
      break;
    case "box":
      body = (
        <div data-permission={id} className="rounded-[var(--cli-input-radius)] border border-[var(--cli-ask)]/60 bg-[var(--cli-panel)] px-3 py-2.5">
          {skin.boxQuestion ? (
            <>
              <p id={`${id}-q`} className="m-0 font-bold text-[var(--cli-warn)]">
                {question}
              </p>
              {title && <p className="m-0 mt-1 font-semibold">{title}</p>}
            </>
          ) : (
            <p id={`${id}-q`} className="m-0 font-semibold">
              {title}
            </p>
          )}
          {detailBlock}
          {list}
          {hint}
        </div>
      );
      break;
  }
  return <Own look={look}>{body}</Own>;
}

/* ── Prompt ──────────────────────────────────────────────────────────────────────────────────────────────────── */

/* ── Slash menu ──────────────────────────────────────────────────────────────────────────────────────────────── */

export interface CliSlashMenuProps {
  /** The commands that match, in order. */
  commands: SlashCommand[];
  /** The highlighted row. Default 0. */
  selected?: number;
  /** Rows shown at once; the list scrolls to keep the highlighted row in view. Default 6. */
  rows?: number;
  /** A command was clicked. */
  onTake?: (command: SlashCommand) => void;
  /** The listbox id, for the input that controls it. */
  id?: string;
  /** Float over what is above it (a live popup) rather than sit in line. */
  floating?: boolean;
  /** Accessible name. Default "Commands". */
  label?: string;
  preset?: AgentCliPreset;
}

export interface SlashOptionsProps extends Omit<CliSlashMenuProps, "preset" | "floating"> {
  /** The wrapper: where the list sits and its box. */
  className?: string;
  listClassName?: string;
  /** One row's class and content, in the look's grammar. */
  row: (command: SlashCommand, on: boolean) => { className?: string; children: ReactNode };
  /** Under the list: a count, "more" or the keys. */
  footer?: (at: { start: number; end: number; count: number; selected: number }) => ReactNode;
}

/** The listbox every slash menu draws its rows in: a window of rows around the highlighted one, clickable. */
export function SlashOptions({ commands, selected = 0, rows = 6, onTake, id, label = "Commands", className, listClassName, row, footer }: SlashOptionsProps) {
  const { start, end } = slashWindow(commands.length, selected, rows);
  return (
    <div data-role="slash-menu" className={cn("min-w-0", className)}>
      <ul role="listbox" id={id} aria-label={label} className={cn("m-0 list-none p-0", listClassName)}>
        {commands.slice(start, end).map((c, i) => {
          const on = start + i === selected;
          const r = row(c, on);
          return (
            <li
              key={c.name}
              role="option"
              aria-selected={on}
              onPointerDown={(e) => {
                e.preventDefault();
                onTake?.(c);
              }}
              className={cn("flex min-w-0 cursor-pointer", r.className)}
            >
              {r.children}
            </li>
          );
        })}
      </ul>
      {footer?.({ start, end, count: commands.length, selected })}
    </div>
  );
}

/** The slash menu in the look's grammar: a floating box (popup looks) or a list in line above or below the input. */
export function CliSlashMenu({ floating, preset, ...props }: CliSlashMenuProps) {
  const look = useCliLook(preset);
  const { skin } = look;
  const popup = skin.menu === "popup";
  return (
    <Own look={look}>
      <SlashOptions
        {...props}
        className={cn(
          floating
            ? "absolute inset-x-0 bottom-full z-10 mb-1.5 overflow-hidden rounded-[var(--cli-input-radius)] border border-[var(--cli-border)] bg-[var(--cli-bg)] p-1 shadow-[0_8px_24px_-12px_rgb(0_0_0/0.25)]"
            : skin.menu === "below"
              ? "mt-1.5 pl-[2ch]"
              : popup
                ? "mb-1.5 rounded-[var(--cli-input-radius)] border border-[var(--cli-border)] p-1"
                : "mb-1.5",
        )}
        row={(c, on) => ({
          className: cn("gap-[1ch] py-px", popup ? cn("rounded-[4px] px-2", on && "bg-[var(--cli-sel)] text-[var(--cli-menu)]") : on ? "text-[var(--cli-menu)]" : "text-[var(--cli-muted)]"),
          children: (
            <>
              {skin.menuPointer && (
                <span aria-hidden className="w-[1ch] flex-none select-none">
                  {on ? skin.pointer : " "}
                </span>
              )}
              <span className={cn("flex-none truncate", !popup && "w-[min(18ch,40%)]")}>/{c.name}</span>
              {c.description && <span className={cn("min-w-0 truncate", popup && "text-[var(--cli-muted)]")}>{c.description}</span>}
            </>
          ),
        })}
      />
    </Own>
  );
}

export interface CliPromptProps {
  /** Controlled text. A still `value` like "/de" shows the slash menu open. */
  value?: string;
  defaultValue?: string;
  onValueChange?: (value: string) => void;
  /** A line was sent. Without it (and onCommand) the prompt is read only. */
  onSubmit?: (text: string) => void;
  /** A slash command was taken. Without it the command goes to onSubmit as `/name`. */
  onCommand?: (name: string) => void;
  /** The menu's commands, with descriptions. */
  commands?: SlashCommand[];
  placeholder?: string;
  /** Read only, whatever the callbacks. */
  readOnly?: boolean;
  /** Show a block caret after the text (a replay typing). */
  caret?: boolean;
  /** For the look that prints them in the input's edge. */
  model?: string;
  mode?: string;
  /** Modes Shift+Tab cycles through. */
  modes?: string[];
  onModeChange?: (mode: string) => void;
  /** Accessible name. Default "Message the agent". */
  label?: string;
  /** The slash menu it opens. Default CliSlashMenu; each harness's prompt passes its own. */
  menu?: ComponentType<CliSlashMenuProps>;
  /** Menu rows shown at once. Default 6. */
  menuRows?: number;
  preset?: AgentCliPreset;
}

/** The input: the look's prompt glyph and box, with a slash-command menu. */
export function CliPrompt({
  value,
  defaultValue = "",
  onValueChange,
  onSubmit,
  onCommand,
  commands = DEFAULT_COMMANDS,
  placeholder = "Ask, or / for commands",
  readOnly,
  caret,
  model,
  mode,
  modes,
  onModeChange,
  label = "Message the agent",
  menu: Menu = CliSlashMenu,
  menuRows = 6,
  preset,
}: CliPromptProps) {
  const look = useCliLook(preset);
  const { skin } = look;
  const [inner, setInner] = useState(defaultValue);
  const text = value ?? inner;
  const setText = (v: string) => {
    if (value === undefined) setInner(v);
    onValueChange?.(v);
  };
  const [menuIndex, setMenuIndex] = useState(0);
  const [closed, setClosed] = useState(false);
  const menuId = `kn-cli-menu-${useId().replace(/:/g, "")}`;
  const live = !readOnly && Boolean(onSubmit || onCommand);
  const matches = closed && live ? null : slashMatches(text, commands);
  const menu = matches && matches.length ? matches : null;
  const at = live ? Math.min(menuIndex, (menu?.length ?? 1) - 1) : 0;

  const take = (c: SlashCommand) => {
    setText("");
    setMenuIndex(0);
    if (onCommand) onCommand(c.name);
    else onSubmit?.(`/${c.name}`);
  };
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (menu) {
      const r = slashKey(at, menu.length, e.key);
      if (r) {
        e.preventDefault();
        if ("index" in r) setMenuIndex(r.index);
        else if ("take" in r) {
          const c = menu[r.take];
          if (c) take(c);
        } else setClosed(true);
        return;
      }
    }
    if (e.key === "Tab" && e.shiftKey && modes?.length && onModeChange) {
      e.preventDefault();
      const i = modes.indexOf(mode ?? "");
      onModeChange(modes[(i + 1) % modes.length] ?? modes[0] ?? "");
      return;
    }
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      const v = text.trim();
      if (!v) return;
      setText("");
      setClosed(false);
      onSubmit?.(v);
    }
  };

  // A still prompt shows its menu in line, so it never covers the transcript above.
  const menuList = menu && <Menu id={menuId} commands={menu} selected={at} rows={menuRows} floating={skin.menu === "popup" && live} onTake={live ? take : undefined} />;

  const legend = skin.inputLegend && (model || mode) && (
    <span className="absolute right-2 -bottom-[0.8em] max-w-[calc(100%-1rem)] truncate bg-[var(--cli-input-bg)] px-[1ch] text-[0.92em] text-[var(--cli-dim)]">
      {model}
      {model && mode && <span> · </span>}
      {mode}
    </span>
  );
  const field = (
    <label
      className={cn(
        "relative flex min-h-9 min-w-0 items-center",
        skin.input === "rules" && "border-y border-[var(--cli-input-border)] py-0.5",
        skin.input === "surface" && "-mx-3 bg-[var(--cli-input-bg)] px-3 py-2.5 @[34rem]:-mx-4 @[34rem]:px-4",
        skin.input === "box" && "rounded-[var(--cli-input-radius)] border border-[var(--cli-input-border)] bg-[var(--cli-input-bg)] px-2.5 py-1.5 focus-within:border-[var(--cli-accent)]",
        skin.input === "rail" && "flex-col items-stretch bg-[var(--cli-input-bg)] px-[2ch] py-2",
      )}
    >
      {skin.input === "rail" && <GlyphRail className="text-[var(--cli-input-border)]" />}
      {skin.prompt && (
        <span aria-hidden className={cn("w-[2ch] flex-none select-none text-[var(--cli-prompt,currentColor)]", skin.input === "box" && !skin.inputLegend ? "text-[var(--cli-accent)]" : "font-bold")}>
          {skin.prompt}
        </span>
      )}
      {live ? (
        <input
          value={text}
          onChange={(e) => (setText(e.target.value), setMenuIndex(0), setClosed(false))}
          onKeyDown={onKey}
          placeholder={placeholder}
          aria-label={label}
          aria-controls={menu ? menuId : undefined}
          aria-expanded={Boolean(menu)}
          role="combobox"
          aria-autocomplete="list"
          className="min-w-0 flex-1 bg-transparent font-[inherit] text-[inherit] caret-[var(--cli-accent)] outline-none placeholder:text-[var(--cli-dim)]"
        />
      ) : (
        <span className="min-w-0 flex-1 break-words whitespace-pre-wrap">
          <span className="sr-only">{label}: </span>
          {text || (!caret && <span className="text-[var(--cli-dim)]">{placeholder}</span>)}
          {caret && <span aria-hidden className="ml-px inline-block h-[1.05em] w-[0.5em] translate-y-[0.18em] bg-[var(--cli-accent)]" />}
        </span>
      )}
      {legend}
      {skin.input === "rail" && (mode || model) && (
        <span className="mt-1 flex min-w-0 gap-[1ch]">
          {mode && <span className="flex-none text-[var(--cli-accent)]">{mode.charAt(0).toUpperCase() + mode.slice(1)}</span>}
          {mode && model && <span aria-hidden className="flex-none text-[var(--cli-muted)]">·</span>}
          {model && <span className="min-w-0 truncate text-[var(--cli-muted)]">{model}</span>}
        </span>
      )}
    </label>
  );
  return (
    <Own look={look}>
      <div data-role="prompt" className={cn("relative min-w-0", skin.inputLegend && "mb-1.5")}>
        {skin.menu !== "below" && menuList}
        {field}
        {skin.menu === "below" && menuList}
      </div>
    </Own>
  );
}

/** "Key:what │ Key:what" hints print the keys bold, as the look does; anything else as is. */
function keyHints(raw: ReactNode): ReactNode {
  if (typeof raw !== "string" || !raw.includes("│")) return raw;
  return raw.split(" │ ").map((part, i) => {
    const at = part.indexOf(":");
    return (
      <span key={part}>
        {i > 0 && <span aria-hidden> │ </span>}
        {at > 0 ? (
          <>
            <b className="font-semibold text-[var(--cli-fg)]">{part.slice(0, at)}</b>
            {part.slice(at)}
          </>
        ) : (
          part
        )}
      </span>
    );
  });
}

/* ── Status ──────────────────────────────────────────────────────────────────────────────────────────────────── */

const TONE: Record<NonNullable<StatusSegment["tone"]>, string> = {
  muted: "text-[var(--cli-muted)]",
  accent: "text-[var(--cli-accent)]",
  ok: "text-[var(--cli-ok)]",
  warn: "text-[var(--cli-warn)]",
  err: "text-[var(--cli-err)]",
  model: "text-[var(--cli-model)]",
  cwd: "text-[var(--cli-cwd)]",
};

export interface CliStatusProps {
  /** The segments, left to right: the session's, a plugin's own ("index ready"). */
  segments: StatusSegment[];
  /** Key hints on the left. Default: the look's own; false hides them. */
  hints?: ReactNode | false;
  /** Extra rows of your own under the segments, such as a custom status line's meters. Off by default. */
  statusLines?: ReactNode[];
  /** The right end of the hint row (codex-like): a warning count, a key to view them. */
  aside?: ReactNode;
  preset?: AgentCliPreset;
}

/** The status line under the input: hints, then segments (a bar with the mode as a badge, in some looks). */
export function CliStatus({ segments, hints, statusLines, aside, preset }: CliStatusProps) {
  const look = useCliLook(preset);
  const { skin } = look;
  const raw = hints === false ? null : (hints ?? skin.words.hints);
  const hint = keyHints(raw);
  const bar = skin.status === "bar";
  const items = segments.map((s, i) => (
    <span key={s.id} data-segment={s.id} className={cn("whitespace-nowrap", s.wide && "hidden @[30rem]:inline", !s.badge && TONE[s.tone ?? "muted"])}>
      {i > 0 && !bar && (
        // A dot only after a segment that is showing: wide ones hide on a narrow terminal.
        <span aria-hidden className={cn("mr-[1ch] text-[var(--cli-dim)]", segments.slice(0, i).every((x) => x.wide) && "hidden @[30rem]:inline")}>
          ·
        </span>
      )}
      {s.badge ? <span className="rounded-[2px] bg-[var(--cli-accent)] px-[1ch] font-semibold text-[var(--cli-badge-fg)] uppercase">{s.label}</span> : s.label}
    </span>
  ));
  const extra = statusLines?.map((line, i) => (
    <div key={i} data-role="status-line" className="min-w-0 truncate">
      {line}
    </div>
  ));
  const body = skin.status === "plain" ? (
    <div data-role="status" className="flex min-w-0 flex-col gap-y-0.5 pl-[2ch] text-[0.92em] text-[var(--cli-muted)]">
      <div className="flex min-w-0 flex-wrap items-center gap-x-[1ch] gap-y-0.5 tabular-nums">{items}</div>
      {extra}
      {(hint || aside) && (
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 text-[var(--cli-dim)]">
          {hint && <span className="min-w-0 truncate">{hint}</span>}
          {aside && <span className="ml-auto flex-none">{aside}</span>}
        </div>
      )}
    </div>
  ) : skin.status === "stack" ? (
    <div data-role="status" className="flex min-w-0 flex-col gap-y-0.5 text-[0.92em] text-[var(--cli-muted)]">
      {items.length > 0 && <div className="flex min-w-0 flex-wrap items-center justify-end gap-x-[1ch] tabular-nums">{items}</div>}
      {extra}
      {(hint || aside) && (
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 text-[var(--cli-dim)]">
          {hint && <span className="min-w-0 truncate">{hint}</span>}
          {aside && <span className="ml-auto flex-none">{aside}</span>}
        </div>
      )}
    </div>
  ) : bar ? (
    <div data-role="status" className={cn("-mx-3 flex min-w-0 flex-wrap items-center gap-x-[2ch] gap-y-0.5 border-t border-[var(--cli-border)] bg-[var(--cli-head)] px-3 py-1 text-[0.92em] @[34rem]:-mx-4 @[34rem]:px-4")}>
      {items}
      {hint && <span className="ml-auto hidden text-[var(--cli-dim)] @[30rem]:inline">{hint}</span>}
    </div>
  ) : skin.status === "lead" ? (
    <div data-role="status" className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-0.5 text-[0.92em] text-[var(--cli-muted)]">
      <span className="flex min-w-0 flex-wrap items-center gap-x-[1ch] tabular-nums">{items}</span>
      {hint && <span className="ml-auto hidden min-w-0 truncate text-[var(--cli-dim)] @[30rem]:inline">{hint}</span>}
    </div>
  ) : (
    <div data-role="status" className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-0.5 text-[0.92em] text-[var(--cli-muted)]">
      {hint && <span className="hidden min-w-0 truncate text-[var(--cli-dim)] @[30rem]:inline">{hint}</span>}
      <span className="ml-auto flex min-w-0 flex-wrap items-center justify-end gap-x-[1ch] tabular-nums">{items}</span>
    </div>
  );
  return <Own look={look}>{body}</Own>;
}

