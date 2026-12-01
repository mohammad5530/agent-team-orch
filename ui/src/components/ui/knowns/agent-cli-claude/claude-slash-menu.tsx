"use client";
/** @registry part-of="agent-cli-claude" */

import { cn } from "@/lib/knowns/utils";
import { Own, SlashOptions, useCliLook, type CliSlashMenuProps } from "../agent-cli-core/agent-cli-core";

/**
 * The claude-like slash menu, under the input: the highlighted row in the menu colour with ❯, the rest grey, the
 * description in a second column (the highlighted one wraps, the rest cut), and "↓ N more" when the list runs on.
 */
export function ClaudeSlashMenu(props: Omit<CliSlashMenuProps, "preset" | "floating">) {
  const look = useCliLook("claude-like");
  return (
    <Own look={look}>
      <SlashOptions
        {...props}
        className="mt-1.5"
        row={(c, on) => ({
          className: cn("grid grid-cols-[2ch_minmax(0,16ch)_minmax(0,1fr)] gap-x-[2ch] @[34rem]:grid-cols-[2ch_minmax(0,28ch)_minmax(0,1fr)]", on ? "text-[var(--cli-menu)]" : "text-[var(--cli-muted)]"),
          children: (
            <>
              <span aria-hidden className="select-none">{on ? "❯" : " "}</span>
              <span className="truncate">/{c.name}</span>
              {c.description && <span className={on ? "break-words" : "truncate"}>{c.description}</span>}
            </>
          ),
        })}
        footer={({ end, count }) => end < count && <p className="m-0 pl-[4ch] text-[var(--cli-muted)]">↓ {count - end} more</p>}
      />
    </Own>
  );
}
