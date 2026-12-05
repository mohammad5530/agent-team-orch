import { useId, useState } from "react";
import { ChevronRight, LoaderCircle } from "lucide-react";
import { groupSummary, ToolCallCard } from "@/components/ui/knowns/tool-call-card/tool-call-card";
import { Fold, MotionStyle } from "@/lib/knowns/motion";
import type { Actor, Span } from "@/lib/knowns/types";
import { cn, focusRing } from "@/lib/knowns/utils";
import { type Entry, useNow } from "./api";
import { FullChatItem } from "./chat-history";

type Call = { span: Span; entry: Entry };
type CallContext = { actors: Actor[]; project: string; agent: string };

function ChatToolCall({ call, actors, project, agent }: CallContext & { call: Call }) {
  const [expanded, setExpanded] = useState<boolean | null>(null);
  const open = expanded ?? call.span.outcome === "failure";
  return (
    <div className="min-w-0">
      <ToolCallCard span={call.span} actors={actors} open={open} onOpenChange={setExpanded} maxHeight={260} />
      {open && (call.entry.output_truncated || call.entry.truncated) && (
        <div className="px-3 pb-3 pl-9 sm:pl-[calc(44px+8.5rem)]">
          <FullChatItem project={project} agent={agent} item={call.entry} />
        </div>
      )}
    </div>
  );
}

export function ChatToolGroup({ calls, actors, project, agent }: CallContext & { calls: Call[] }) {
  const [expanded, setExpanded] = useState<boolean | null>(null);
  const panelId = useId();
  const spans = calls.map(({ span }) => span);
  const running = spans.some((span) => !span.outcome);
  const now = useNow(running);
  const open = expanded ?? running;
  const summary = groupSummary(spans, now * 1000);
  const [title, ...details] = summary.text.split(" · ");

  return (
    <div className="min-w-0 overflow-hidden rounded-xl border border-border bg-card text-card-foreground">
      <MotionStyle />
      <button
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setExpanded(!open)}
        className={cn("flex w-full min-w-0 items-center gap-2 px-3 py-2 text-left hover:bg-muted/50", focusRing)}
      >
        <span className="min-w-0 flex-1 truncate text-[13px]">
          <span className="font-medium">{title}</span>
          {details.length > 0 && <span className="text-muted-foreground">{" · " + details.join(" · ")}</span>}
        </span>
        {running && <LoaderCircle aria-label="Running" role="img" className="size-3.5 animate-spin text-muted-foreground motion-reduce:animate-none" />}
        <ChevronRight aria-hidden className={cn("size-3.5 flex-none text-muted-foreground transition-transform motion-reduce:transition-none", open && "rotate-90")} />
      </button>
      <span aria-live="polite" className="sr-only">{running ? "" : summary.text}</span>
      <Fold open={open}>
        <div id={panelId} className="divide-y border-t">
          {calls.map((call) => (
            <ChatToolCall key={call.entry.cursor ?? call.span.id} call={call} actors={actors} project={project} agent={agent} />
          ))}
        </div>
      </Fold>
    </div>
  );
}
