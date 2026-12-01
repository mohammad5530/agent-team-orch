import { useCallback, useEffect, useRef, useState } from "react";
import { Badge } from "@/components/ui/knowns/badge";
import { Button } from "@/components/ui/knowns/button";
import { Combobox } from "@/components/ui/knowns/combobox";
import { Dialog } from "@/components/ui/knowns/dialog";
import { Input } from "@/components/ui/knowns/input";
import { SegmentedControl } from "@/components/ui/knowns/segmented-control";
import { Textarea } from "@/components/ui/knowns/textarea";
import { cn } from "@/lib/knowns/utils";
import type { Backend } from "./api";

/**
 * The dashboard's controls. Each one posts what the owner did to the server, which carries it out,
 * wakes the agent it concerns and puts a line in the lead's inbox. The pages follow by the stream.
 */
export async function act(project: string, action: string, body: Record<string, unknown> = {}): Promise<{ ok: boolean; text: string }> {
  try {
    const r = await fetch("/api/act", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ project, action, ...body }) });
    const j = (await r.json()) as { ok?: boolean; text?: string };
    return { ok: !!j.ok, text: j.text ?? (r.ok ? "Done" : `The server answered ${r.status}`) };
  } catch {
    return { ok: false, text: "The dashboard server did not answer." };
  }
}

/** Run one action at a time and keep what came back on screen for a moment. */
export function useAct(project: string) {
  const [busy, setBusy] = useState<string | null>(null);
  const [said, setSaid] = useState<{ ok: boolean; text: string } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  const run = useCallback(
    async (action: string, body: Record<string, unknown> = {}, key?: string) => {
      setBusy(key ?? action);
      const r = await act(project, action, body);
      setBusy(null);
      setSaid(r);
      clearTimeout(timer.current);
      if (r.ok) timer.current = setTimeout(() => setSaid(null), 6000);
      return r.ok;
    },
    [project],
  );
  return { run, busy, said, clear: () => setSaid(null) };
}

/** What the last action answered: who was woken, or why it was refused. */
export function Said({ said, className }: { said: { ok: boolean; text: string } | null; className?: string }) {
  if (!said) return null;
  return (
    <p role={said.ok ? "status" : "alert"} className={cn("m-0 whitespace-pre-wrap break-words text-[12px] leading-relaxed", said.ok ? "text-muted-foreground" : "text-red-700 dark:text-red-300", className)}>
      {said.text}
    </p>
  );
}

/** A message box under an agent's chat: the owner writes to the agent directly, and can stop its turn. */
export function Composer({ project, agent, running, waiting }: { project: string; agent: string; running: boolean; waiting: boolean }) {
  const [text, setText] = useState("");
  const { run, busy, said } = useAct(project);
  const send = async () => {
    if (text.trim() && (await run("send", { agent, text }))) setText("");
  };
  return (
    <div className="flex-none border-t border-border bg-background px-4 py-3">
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-2">
        <div className="flex items-end gap-2">
          <Textarea
            autosize
            minRows={1}
            maxRows={8}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
                e.preventDefault();
                send();
              }
            }}
            placeholder={`Write to ${agent}. ${running ? "It gets this when its turn ends." : "It wakes up and reads this."}`}
            aria-label={`Message for ${agent}`}
            className="min-w-0 flex-1"
          />
          {running && (
            <Button variant="secondary" loading={busy === "stop"} onClick={() => run("stop", { agent })} title="Stop the turn that is running">
              Stop
            </Button>
          )}
          <Button loading={busy === "send"} disabled={!text.trim()} onClick={send} title="Send (Ctrl+Enter)">
            Send
          </Button>
        </div>
        <Said said={said} />
        {!said && (
          <p className="m-0 text-[11.5px] text-muted-foreground">
            The agent sees this as a message from the owner, and the lead is told. {waiting ? "It is waiting on a question: answer it under Questions." : "Ctrl+Enter sends."}
          </p>
        )}
      </div>
    </div>
  );
}

/** Answer a question an agent asked the lead; the agent is resumed with the answer. */
export function AnswerBox({ project, agent, qid }: { project: string; agent: string; qid: string }) {
  const [text, setText] = useState("");
  const { run, busy, said } = useAct(project);
  return (
    <div className="flex flex-col gap-2">
      <Textarea autosize minRows={2} maxRows={8} value={text} onChange={(e) => setText(e.target.value)} placeholder={`Answer ${qid}. ${agent} is resumed with it.`} aria-label={`Answer to ${qid}`} />
      <div className="flex items-center gap-2">
        <Button size="sm" loading={busy === "answer"} disabled={!text.trim()} onClick={async () => (await run("answer", { agent, qid, text })) && setText("")}>
          Answer {qid}
        </Button>
        <Said said={said} />
      </div>
    </div>
  );
}

/** A note for the lead: it lands in its inbox and wakes it. */
export function LeadNote({ project }: { project: string }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const { run, busy, said, clear } = useAct(project);
  return (
    <>
      <Button size="sm" variant="secondary" onClick={() => (clear(), setOpen(true))} title="Send the lead a note; it wakes up and reads it">
        Tell the lead
      </Button>
      <Dialog
        open={open}
        onOpenChange={setOpen}
        title="Tell the lead"
        description="The lead is the AI session that runs this team. Your note goes to its inbox, and its wait for news ends with it."
        footer={
          <div className="flex w-full items-center gap-3">
            <Said said={said} className="min-w-0 flex-1" />
            <Button variant="secondary" onClick={() => setOpen(false)}>Close</Button>
            <Button loading={busy === "note"} disabled={!text.trim()} onClick={async () => (await run("note", { text })) && setText("")}>
              Send to the lead
            </Button>
          </div>
        }
      >
        <div className="pb-4">
          <Textarea autosize minRows={4} maxRows={14} value={text} onChange={(e) => setText(e.target.value)} placeholder="A change of plan, a priority, something you noticed…" aria-label="Note for the lead" />
        </div>
      </Dialog>
    </>
  );
}

const Label = ({ text, children, hint }: { text: string; children: React.ReactNode; hint?: string }) => (
  <label className="flex flex-col gap-1.5 text-[12.5px]">
    <span className="font-medium">
      {text}
      {hint && <span className="ml-1.5 font-normal text-muted-foreground">{hint}</span>}
    </span>
    {children}
  </label>
);

/** Start a new agent with its first brief. */
export function NewAgent({ project, onMade, backends }: { project: string; onMade: (name: string) => void; backends?: string[] }) {
  const allowed = (backends?.length ? backends : ["codex", "claude", "antigravity"]) as Backend[];
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ name: "", role: "", backend: allowed[0] as string, model: "", sandbox: "workspace-write", group: "", brief: "", worktree: false });
  const { run, busy, said, clear } = useAct(project);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((v) => ({ ...v, [k]: e.target.value }));
  const nameOk = /^[a-z0-9][a-z0-9-]{0,30}$/.test(f.name);
  return (
    <>
      <button type="button" onClick={() => (clear(), setOpen(true))} className="cursor-pointer rounded-md px-1.5 py-1 text-[11.5px] text-muted-foreground hover:bg-muted/60 hover:text-foreground" title="Start a new agent">
        + New
      </button>
      <Dialog
        open={open}
        onOpenChange={setOpen}
        size="lg"
        title="Start an agent"
        description="It gets the project's rules, the brief below, and reports to the lead when its turn ends."
        footer={
          <div className="flex w-full items-center gap-3">
            <Said said={said} className="min-w-0 flex-1" />
            <Button variant="secondary" onClick={() => setOpen(false)}>Close</Button>
            <Button
              loading={busy === "spawn"}
              disabled={!nameOk || !f.brief.trim()}
              onClick={async () => {
                if (await run("spawn", f)) {
                  onMade(f.name);
                  setOpen(false);
                  setF((v) => ({ ...v, name: "", brief: "" }));
                }
              }}
            >
              Start {f.name || "the agent"}
            </Button>
          </div>
        }
      >
        <div className="grid gap-4 pb-4 sm:grid-cols-2">
          <Label text="Name" hint="lowercase letters, digits, dashes">
            <Input value={f.name} onChange={set("name")} placeholder="web-1" invalid={!!f.name && !nameOk} />
          </Label>
          <Label text="Role">
            <Input value={f.role} onChange={set("role")} placeholder="Web builder" />
          </Label>
          <Label text="Runs on">
            <SegmentedControl size="sm" aria-label="Which CLI runs it" value={f.backend} onValueChange={(v) => setF((x) => ({ ...x, backend: v }))} options={allowed.map((b) => ({ value: b, label: b === "codex" ? "Codex" : b === "claude" ? "Claude Code" : "Antigravity" }))} />
          </Label>
          <Label text="Model" hint="empty: the project's default">
            <Input value={f.model} onChange={set("model")} placeholder={f.backend === "codex" ? "gpt-6.2-sol" : f.backend === "claude" ? "sonnet" : "gemini-4-neon-high"} className="font-mono" />
          </Label>
          <Label text="Permissions">
            <SegmentedControl
              size="sm"
              aria-label="What it may do"
              value={f.sandbox}
              onValueChange={(v) => setF((x) => ({ ...x, sandbox: v }))}
              options={[
                { value: "read-only", label: "Read only" },
                { value: "workspace-write", label: "Write in its folder" },
              ]}
            />
          </Label>
          <Label text="Group" hint="optional">
            <Input value={f.group} onChange={set("group")} placeholder="web" />
          </Label>
          <label className="flex items-center gap-2 text-[12.5px] sm:col-span-2">
            <input type="checkbox" checked={f.worktree} onChange={(e) => setF((x) => ({ ...x, worktree: e.target.checked }))} className="size-3.5 accent-[color:var(--kn-accent,var(--primary))]" />
            Give it its own git worktree of the project, so it does not share a checkout
          </label>
          <div className="sm:col-span-2">
            <Label text="Brief" hint="the goal, where to start, what is out of scope, what done looks like">
              <Textarea autosize minRows={5} maxRows={16} value={f.brief} onChange={set("brief")} placeholder="Build the pricing page from the design…" />
            </Label>
          </div>
        </div>
      </Dialog>
    </>
  );
}

/** Pick an agent for a change or a task. */
export function AgentPicker({ agents, value, onPick, none = "Nobody", className, disabled }: { agents: { name: string; role?: string; backend: string; state?: string }[]; value: string; onPick: (name: string) => void; none?: string | null; className?: string; disabled?: boolean }) {
  return (
    <Combobox
      aria-label="Agent"
      size="sm"
      className={className}
      disabled={disabled}
      searchable={agents.length > 6}
      placeholder="Pick an agent"
      value={value || (none ? "-" : null)}
      onValueChange={(v) => v && v !== (value || "-") && onPick(v)}
      options={[...(none ? [{ value: "-", label: none }] : []), ...agents.map((a) => ({ value: a.name, label: a.name, supportingText: a.role || a.backend, keywords: `${a.backend} ${a.state ?? ""}` }))]}
    />
  );
}

/** A small "+ note" field shared by the controls that move things. */
export function NoteField({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder: string }) {
  return <Input size="sm" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} aria-label="Note" className="min-w-0 flex-1" />;
}

export const WokeBadge = ({ text }: { text: string }) => {
  const m = text.match(/Woke: (.*)$/m);
  return m ? <Badge size="sm" tone="info" dot>woke {m[1]}</Badge> : null;
};

/** Add a rule for one agent, or for its whole group. It reaches each agent with its next message. */
export function RuleBox({ project, agent, group }: { project: string; agent: string; group?: string }) {
  const [text, setText] = useState("");
  const [forGroup, setForGroup] = useState(false);
  const { run, busy, said } = useAct(project);
  return (
    <div className="flex flex-col gap-2">
      <Textarea autosize minRows={2} maxRows={6} value={text} onChange={(e) => setText(e.target.value)} placeholder={'A rule, for example: "Do not add dependencies without asking."'} aria-label="New rule" />
      <div className="flex flex-wrap items-center gap-3">
        <Button size="sm" loading={busy === "rule_add"} disabled={!text.trim()} onClick={async () => (await run("rule_add", forGroup && group ? { group, text } : { agent, text })) && setText("")}>
          Add the rule
        </Button>
        {group && (
          <label className="flex items-center gap-1.5 text-[12.5px]">
            <input type="checkbox" checked={forGroup} onChange={(e) => setForGroup(e.target.checked)} className="size-3.5 accent-[color:var(--kn-accent,var(--primary))]" />
            for the whole group “{group}”
          </label>
        )}
        <Said said={said} />
      </div>
    </div>
  );
}
