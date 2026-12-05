import { useEffect, useState } from "react";
import { CliShell } from "@/components/ui/knowns/agent-cli-core/agent-cli-frame";
import { CliMessage, CliThinking, CliTodos, CliToolCall, CliWorking } from "@/components/ui/knowns/agent-cli-core/agent-cli-grammar";
import { PAD } from "@/components/ui/knowns/agent-cli-core/agent-cli-look";
import { shellWords } from "@/components/ui/knowns/agent-cli-codex/codex-exec";
import { cn } from "@/lib/knowns/utils";
import { clock, prettyCommand, span, usageText, type AgentSummary, type Entry, type Turn } from "./api";
import { backendName } from "./Chat";
import { ChatHistoryStart, FullChatItem, useChatScroll, type useChatHistory } from "./chat-history";

/** The agent's reasoning: the look's "thought for" line, then the text itself, folded when long. */
function Thinking({ entry, elapsed }: { entry: Entry; elapsed: number }) {
  const [open, setOpen] = useState(false);
  const text = entry.text ?? "";
  const long = text.length > 420 || text.split("\n").length > 6;
  return (
    <div data-role="thinking-block">
      <CliThinking done elapsed={elapsed} />
      <p className={cn("m-0 ml-[2ch] whitespace-pre-wrap break-words italic text-[var(--cli-muted)]", long && !open && "line-clamp-5")}>{text}</p>
      {long && (
        <button type="button" onClick={() => setOpen(!open)} className="ml-[2ch] cursor-pointer text-[var(--cli-accent)] underline-offset-2 hover:underline">
          {open ? "show less" : "show all of this thinking"}
        </button>
      )}
    </div>
  );
}

function EntryRow({ e, prev, codex }: { e: Entry; prev: number; codex: boolean }) {
  switch (e.kind) {
    case "message":
      return <CliMessage role="agent" text={e.text ?? ""} />;
    case "thinking":
      return <Thinking entry={e} elapsed={Math.max(0, (e.ts - prev) * 1000)} />;
    case "command":
      return (
        <CliToolCall
          tool={codex ? "Shell" : "Bash"}
          args={prettyCommand(e.command ?? "")}
          state={e.state ?? "done"}
          output={e.output || undefined}
          streaming={e.state === "running"}
          error={e.state === "failed" ? `exit ${e.exit_code ?? "?"}` : undefined}
          collapseAfter={8}
          renderArgs={codex ? shellWords : undefined}
        />
      );
    case "edit":
      return <CliToolCall tool="Edited" args={(e.changes ?? []).map((c) => `${c.path}${c.kind ? ` (${c.kind})` : ""}`).join(", ")} state={e.state ?? "done"} />;
    case "todo":
      return <CliTodos items={(e.items ?? []).map((i, n) => ({ id: String(n), title: i.text, state: i.done ? "done" : "pending" }))} />;
    case "tool":
      return <CliToolCall tool={e.name ?? "tool"} args={e.args} state={e.state ?? "done"} output={e.output || undefined} collapseAfter={6} />;
    case "search":
      return <CliToolCall tool="Searched" args={e.text} state="done" />;
    case "error":
      return <CliMessage role="note" tone="warn" text={`error: ${e.text ?? ""}`} />;
    default:
      return null;
  }
}

function TurnBlock({ t, codex, now, project, agent }: { t: Turn; codex: boolean; now: number; project: string; agent: string }) {
  const running = t.status === "running";
  let prev = t.started;
  return (
    <div data-turn={t.turn} className="flex flex-col gap-[0.9em]">
      <div className="flex items-center gap-3 text-[var(--cli-dim)]">
        <span className="h-px flex-1 bg-[var(--cli-border)]" />
        <span>
          turn {t.turn} · {clock(t.started)} · {running ? "running" : `${t.status}${t.ended ? ` in ${span(t.ended - t.started)}` : ""}`}
          {t.usage && (t.usage.input_tokens || t.usage.output_tokens) ? ` · ${usageText(t.usage)}` : ""}
          {t.fresh_thread ? " · new thread" : ""}
        </span>
        <span className="h-px flex-1 bg-[var(--cli-border)]" />
      </div>
      {t.messages.map((m, i) => (
        <div key={m.cursor ?? i} data-chat-row={m.cursor}>
          <CliMessage role="user" text={(m.qid ? "[answer to " + m.qid + "] " : "") + m.text} />
          <FullChatItem project={project} agent={agent} item={m} />
        </div>
      ))}
      {t.entries.map((e, i) => {
        const row = (
          <div key={e.cursor ?? i} data-chat-row={e.cursor}>
            <EntryRow e={e} prev={prev} codex={codex} />
            <FullChatItem project={project} agent={agent} item={e} />
          </div>
        );
        prev = e.ts;
        return row;
      })}
      {running && <CliWorking elapsed={Math.max(0, (now - t.started) * 1000)} />}
      {t.status === "failed" && t.error && <CliMessage role="note" tone="warn" text={`turn failed: ${t.error}`} />}
      {t.status === "stopped" && <CliMessage role="note" tone="warn" text="turn stopped by the lead" />}
    </div>
  );
}

/** One agent's thread as a terminal session, in the look of the CLI that runs it. */
export function Transcript({ agent, history, project }: { agent: AgentSummary; history: ReturnType<typeof useChatHistory>; project: string }) {
  const { turns, loadEarlier } = history;
  const { box, onScroll } = useChatScroll(turns, loadEarlier);
  const codex = agent.backend === "codex";
  const running = turns.some((t) => t.status === "running");
  const [time, setTime] = useState(0);

  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setTime((v) => v + 500), 500);
    return () => clearInterval(id);
  }, [running]);

  return (
    <div
      ref={box}
      onScroll={onScroll}
      className="relative h-full min-h-0 overflow-auto rounded-xl [overflow-anchor:none]"
    >
      <CliShell preset={codex ? "codex-like" : agent.backend === "antigravity" ? "antigravity-like" : "claude-like"} agent={agent.name} time={time} className="min-h-full">
        <div className={cn(PAD, "pt-3")}>
          <p className="m-0 flex flex-wrap items-baseline gap-x-[1ch]">
            <span aria-hidden className="text-[var(--cli-accent)]">{codex ? ">_" : agent.backend === "antigravity" ? "◆" : "✻"}</span>
            <span className="font-bold">{agent.name}</span>
            <span className="text-[var(--cli-muted)]">
              ({backendName(agent)}
               · {agent.model}
              {agent.effort ? ` · ${agent.effort} effort` : ""})
            </span>
          </p>
          <p className="m-0 truncate pl-[3ch] text-[var(--cli-muted)]">{agent.cwd}</p>
          <p className="m-0">
            <span className="text-[var(--cli-muted)]">permissions:</span> <span className="font-bold text-[var(--cli-accent)]">{agent.sandbox}{agent.network ? " + network" : ""}</span>
          </p>
        </div>
        <div className={cn(PAD, "flex flex-col gap-[1.4em] py-4")}>
          {turns.length > 0 && <ChatHistoryStart history={history} box={box} />}
          {turns.length === 0 && <CliMessage role="note" text="No turn has started yet." />}
          {turns.map((t) => (
            <TurnBlock key={t.turn} t={t} codex={codex} now={Date.now() / 1000} project={project} agent={agent.name} />
          ))}
        </div>
      </CliShell>
    </div>
  );
}
