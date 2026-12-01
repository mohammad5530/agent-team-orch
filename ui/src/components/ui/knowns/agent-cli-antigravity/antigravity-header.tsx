"use client";
/** @registry part-of="agent-cli-antigravity" */

import { cn } from "@/lib/knowns/utils";
import { AntigravityBlockMark, PAD, headerShell, useCliLook, type HarnessHeaderProps } from "../agent-cli-core/agent-cli-core";

const ANTIGRAVITY_WELCOME = {
  version: "1.4.2",
  org: "alex@knowns-ui.com (Pro)",
  headline: "Introducing Gemini 4 Neon",
  subhead: "Our best balance of speed and cost. Pick it from the /model menu.",
};

/** The antigravity-like launch screen: the half-block mark beside product and version, account, model and folder; a news rail. */
export function AntigravityHeader({ agent, model, cwd, ...welcome }: HarnessHeaderProps) {
  const look = useCliLook("antigravity-like");
  const name = agent ?? "Agent";
  const shell = headerShell(look);
  const w = { ...ANTIGRAVITY_WELCOME, ...welcome };
  return shell(
    <div data-role="welcome" className={cn(PAD, "flex min-w-0 flex-col gap-[1.6em] pt-3.5 pb-1")}>
      {/* Wide, the five-row mark sits beside the four text lines as the CLI prints it; narrow, above them. */}
      <div className="flex min-w-0 flex-col gap-[1.6em] @[34rem]:flex-row @[34rem]:items-center @[34rem]:gap-[3ch]">
        {w.logo ? (
          <span aria-hidden className="grid size-12 flex-none place-items-center [&>*]:size-full [&_svg]:size-full">
            {w.logo}
          </span>
        ) : (
          <AntigravityBlockMark className="h-[8em] w-[12ch]" />
        )}
        <div className="min-w-0">
        <p className="m-0 font-bold break-words text-[var(--cli-accent)]">
          {w.product ?? `${name} CLI`} {w.version}
        </p>
        <div className="text-[var(--cli-muted)]">
          {w.org && <p className="m-0 truncate">{w.org}</p>}
          {model && <p className="m-0 truncate">{model}</p>}
          {cwd && <p className="m-0 truncate">{cwd}</p>}
        </div>
        </div>
      </div>
      {w.headline && (
        // The rail is the ┃ the CLI prints, one per line, not a border.
        <div className="grid min-w-0 grid-cols-[2ch_minmax(0,1fr)]">
          <span aria-hidden className="row-span-3 flex flex-col text-[var(--cli-news,var(--cli-warn))]">
            <span>┃</span>
            {w.subhead && <span>┃</span>}
            <span>┃</span>
          </span>
          <p className="m-0 truncate font-bold">{w.headline}</p>
          {w.subhead && <p className="m-0 truncate">{w.subhead}</p>}
          <p className="m-0 text-[var(--cli-muted)]">esc to dismiss</p>
        </div>
      )}
    </div>
  );
}
