import { useLayoutEffect, useRef, useState, type UIEvent } from "react";
import { agentUrl, mergeChatTurns, type ChatPage, type Entry, type Turn } from "./api";

export function useChatHistory(project: string, agent: string, live: ChatPage) {
  const [earlier, setEarlier] = useState<ChatPage | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  const inFlight = useRef(false);
  const before = earlier ? earlier.before : live.before;
  const loadEarlier = async (el: HTMLDivElement) => {
    if (!before || inFlight.current) return;
    inFlight.current = true;
    setLoading(true);
    setError(false);
    try {
      const response = await fetch(agentUrl(project, agent, { before }), { cache: "no-store" });
      if (!response.ok) throw new Error(String(response.status));
      const page: ChatPage = await response.json();
      const anchor = [...el.querySelectorAll<HTMLElement>("[data-turn]")].find((turn) =>
        turn.getBoundingClientRect().bottom > el.getBoundingClientRect().top
      );
      if (anchor) {
        const row = [...anchor.querySelectorAll<HTMLElement>("[data-chat-row]")].find((item) =>
          item.getBoundingClientRect().bottom > el.getBoundingClientRect().top
        ) ?? anchor;
        scrollAnchor.set(el, { row, top: row.getBoundingClientRect().top, height: el.scrollHeight });
      }
      setEarlier((previous) => ({ ...page, turns: mergeChatTurns(previous?.turns ?? [], page.turns, true) }));
    } catch {
      setError(true);
    } finally {
      inFlight.current = false;
      setLoading(false);
    }
  };
  return {
    turns: earlier ? mergeChatTurns(earlier.turns, live.turns) : live.turns,
    before, loading, error, loadEarlier,
  };
}

const scrollAnchor = new WeakMap<HTMLDivElement, { row: HTMLElement; top: number; height: number }>();

export function useChatScroll(turns: Turn[], loadEarlier: (el: HTMLDivElement) => void) {
  const box = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const anchor = scrollAnchor.get(el);
    if (anchor) {
      scrollAnchor.delete(el);
      stick.current = false;
      el.scrollTop += anchor.row.isConnected
        ? anchor.row.getBoundingClientRect().top - anchor.top
        : el.scrollHeight - anchor.height;
    } else if (stick.current) {
      el.scrollTop = el.scrollHeight;
    }
  }, [turns]);
  const onScroll = (e: UIEvent<HTMLDivElement>) => {
    const el = e.currentTarget;
    stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 120;
    if (el.scrollTop <= 24) loadEarlier(el);
  };
  return { box, onScroll };
}

export function ChatHistoryStart({ history, box }: {
  history: ReturnType<typeof useChatHistory>;
  box: React.RefObject<HTMLDivElement | null>;
}) {
  return (
    <div className="text-center text-[12px] text-muted-foreground" aria-live="polite">
      {history.loading ? "Loading earlier messages" : history.before ? (
        <button type="button" className="underline-offset-2 hover:underline" onClick={() => box.current && history.loadEarlier(box.current)}>
          {history.error ? "Retry loading earlier messages" : "Load earlier messages"}
        </button>
      ) : "Start of conversation"}
    </div>
  );
}

export function FullChatItem({ project, agent, item }: {
  project: string;
  agent: string;
  item: { cursor?: string; output_truncated?: boolean; truncated?: boolean };
}) {
  const [full, setFull] = useState<Entry | null>(null);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  if (!item.cursor || !(item.output_truncated || item.truncated)) return null;
  const cursor = item.cursor;
  const toggle = async () => {
    if (open) {
      setOpen(false);
      return;
    }
    if (full) {
      setOpen(true);
      return;
    }
    setLoading(true);
    setError(false);
    try {
      const reply = await fetch(agentUrl(project, agent, { item: cursor }), { cache: "no-store" });
      if (!reply.ok) throw new Error(String(reply.status));
      setFull(await reply.json());
      setOpen(true);
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  };
  return (
    <div className="min-w-0" data-chat-row={cursor}>
      <button type="button" disabled={loading} onClick={toggle} className="text-[12px] text-muted-foreground underline-offset-2 hover:underline">
        {loading ? "Loading output" : open ? "Show less" : error ? "Retry loading output" : item.output_truncated ? "Show all output" : "Show full message"}
      </button>
      {open && full && <pre className="mt-2 max-h-96 overflow-auto whitespace-pre-wrap break-words rounded-md bg-muted p-3 text-xs">{full.output ?? full.text}</pre>}
    </div>
  );
}
