"use client";
/** @registry part-of="agent-cli-codex" */

import { cn } from "@/lib/knowns/utils";
import { PAD, headerShell, useCliLook, type HarnessHeaderProps, type CliWelcome } from "../agent-cli-core/agent-cli-core";

type Commands = NonNullable<CliWelcome["commands"]>;

// Greeting and commands are opt-in: the CLI opens on the name, the folder and the permissions line.
const CODEX_WELCOME: { version: string; permissions: string; commands: Commands } = {
  version: "v0.9.2",
  permissions: "workspace write",
  commands: [],
};

/** The codex-like opening: >_ with name and version, the folder, the permissions line; commands on request. */
export function CodexHeader({ agent, cwd, ...welcome }: HarnessHeaderProps) {
  const look = useCliLook("codex-like");
  const name = agent ?? "Agent";
  const shell = headerShell(look);
  const w = { ...CODEX_WELCOME, ...welcome };
  return shell(
    <div data-role="welcome" className={cn(PAD, "min-w-0 pt-3 pb-1")}>
      <p className="m-0 flex min-w-0 flex-wrap items-baseline gap-x-[1ch]">
        {welcome.logo ? (
          <span aria-hidden className="grid size-3.5 flex-none place-items-center self-center [&>*]:size-full [&_svg]:size-full">
            {welcome.logo}
          </span>
        ) : (
          <span aria-hidden className="flex-none text-[var(--cli-accent)]">
            {">_"}
          </span>
        )}
        <span className="font-bold">{w.product ?? name}</span>
        <span className="text-[var(--cli-muted)]">({w.version})</span>
      </p>
      {cwd && <p className="m-0 truncate pl-[3ch] text-[var(--cli-muted)]">{cwd}</p>}
      {w.permissions && (
        <p className="m-0 break-words">
          <span className="text-[var(--cli-muted)]">permissions:</span> <span className="font-bold text-[var(--cli-accent)]">{w.permissions}</span>
        </p>
      )}
      {w.headline && <p className="m-0 mt-[1.6em] break-words text-[var(--cli-accent)]">{w.headline}</p>}
      {w.subhead && <p className="m-0 mt-[1.6em] break-words text-[var(--cli-muted)]">{w.subhead}</p>}
      {w.commands.length > 0 && (
        <ul aria-label="Start commands" className="m-0 mt-[1.6em] list-none p-0">
          {w.commands.map((c) => (
            <li key={c.name} className="break-words">
              {c.name}
              {c.description && <span className="text-[var(--cli-muted)]"> - {c.description}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
