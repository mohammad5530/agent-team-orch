"use client";
/** @registry part-of="agent-cli-antigravity" */

import { cn } from "@/lib/knowns/utils";
import { Own, SlashOptions, useCliLook, type CliSlashMenuProps } from "../agent-cli-core/agent-cli-core";

/**
 * The antigravity-like slash menu, under the input: the highlighted row in the accent with >, the descriptions dim,
 * "↓ N more" when the list runs on, and the keys under it.
 */
export function AntigravitySlashMenu(props: Omit<CliSlashMenuProps, "preset" | "floating">) {
  const look = useCliLook("antigravity-like");
  return (
    <Own look={look}>
      <SlashOptions
        {...props}
        className="mt-1.5"
        row={(c, on) => ({
          className: cn("gap-x-[2ch]", on && "text-[var(--cli-menu)]"),
          children: (
            <>
              <span className="w-[min(30ch,45%)] flex-none truncate">
                <span aria-hidden className="select-none">{on ? "> " : "  "}</span>/{c.name}
              </span>
              {c.description && <span className="min-w-0 truncate text-[var(--cli-dim)]">{c.description}</span>}
            </>
          ),
        })}
        footer={({ end, count }) => (
          <>
            {end < count && <p className="m-0 pl-[3ch] text-[var(--cli-dim)]">↓ {count - end} more</p>}
            <p className="m-0 mt-[1.6em] pl-[2ch] text-[var(--cli-dim)]">
              <span className="font-bold text-[var(--cli-menu)]">↑/↓</span> Navigate · <span className="font-bold text-[var(--cli-menu)]">enter</span> Select ·{" "}
              <span className="font-bold text-[var(--cli-menu)]">tab</span> Complete
            </p>
          </>
        )}
      />
    </Own>
  );
}
