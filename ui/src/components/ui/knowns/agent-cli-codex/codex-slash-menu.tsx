"use client";
/** @registry part-of="agent-cli-codex" */

import { cn } from "@/lib/knowns/utils";
import { Own, SlashOptions, useCliLook, type CliSlashMenuProps } from "../agent-cli-core/agent-cli-core";

/**
 * The codex-like slash menu, over the input: the highlighted row bold with ›, the names in a padded column and the
 * descriptions dim after them.
 */
export function CodexSlashMenu(props: Omit<CliSlashMenuProps, "preset" | "floating">) {
  const look = useCliLook("codex-like");
  const width = Math.max(...props.commands.map((c) => c.name.length + 1), 4) + 2;
  return (
    <Own look={look}>
      <SlashOptions
        {...props}
        className="mb-1.5"
        row={(c, on) => ({
          className: cn("gap-x-0", on && "font-bold"),
          children: (
            <>
              <span aria-hidden className="w-[2ch] flex-none select-none">{on ? "›" : " "}</span>
              <span className="flex-none truncate" style={{ width: `min(${width}ch, 45%)` }}>/{c.name}</span>
              {c.description && <span className={cn("min-w-0 truncate", !on && "text-[var(--cli-dim)]")}>{c.description}</span>}
            </>
          ),
        })}
      />
    </Own>
  );
}
