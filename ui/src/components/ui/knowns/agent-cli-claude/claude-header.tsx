"use client";
/** @registry part-of="agent-cli-claude" */

import { cn } from "@/lib/knowns/utils";
import { PAD, PixelSprite, WELCOME, headerShell, useCliLook, type HarnessHeaderProps } from "../agent-cli-core/agent-cli-core";

/** The claude-like opening: the sprite beside name and version, model and folder; the welcome box with user, tips or whatsNew. */
export function ClaudeHeader({ agent, model, cwd, ...welcome }: HarnessHeaderProps) {
  const look = useCliLook("claude-like");
  const name = agent ?? "Agent";
  const shell = headerShell(look);
  const w = { ...WELCOME, ...welcome };
  // The CLI opens on three lines beside its sprite; the full welcome box is for a greeting, tips or news you pass.
  const boxed = Boolean(welcome.user || welcome.tips || welcome.whatsNew);
  if (!boxed) {
    return shell(
      <div data-role="welcome" className={cn(PAD, "flex min-w-0 items-center gap-[2ch] pt-3 pb-1")}>
        {welcome.logo ? (
          <span aria-hidden className="grid size-9 flex-none place-items-center text-[var(--cli-accent)] [&>*]:size-full [&_svg]:size-full">
            {welcome.logo}
          </span>
        ) : (
          <PixelSprite scale={2.2} className="text-[var(--cli-accent)]" />
        )}
        <div className="min-w-0">
          <p className="m-0 truncate">
            <span className="font-bold">{w.product ?? name}</span> <span className="text-[var(--cli-muted)]">{w.version}</span>
          </p>
          {model && <p className="m-0 truncate text-[var(--cli-muted)]">{[model, welcome.org ?? "Studio plan"].join(" · ")}</p>}
          {cwd && <p className="m-0 truncate text-[var(--cli-muted)]">{cwd}</p>}
        </div>
      </div>
    );
  }
  return shell(
    <div className={cn(PAD, "pt-2.5 pb-1")}>
      <fieldset data-role="welcome" className="m-0 min-w-0 rounded-[6px] border border-[var(--cli-frame)] px-3 pt-1 pb-3.5 @[34rem]:px-4">
        <legend className="max-w-full truncate px-2 text-[var(--cli-accent)]">
          {name} <span className="text-[var(--cli-muted)]">{w.version}</span>
        </legend>
        <div className="grid min-w-0 gap-4 @[34rem]:grid-cols-[minmax(0,1fr)_1px_minmax(0,1.1fr)]">
          <div className="flex min-w-0 flex-col items-center gap-2 py-1 text-center">
            <p className="m-0 font-semibold">Welcome back {w.user}!</p>
            {welcome?.logo ? (
              <span aria-hidden className="my-1.5 grid size-10 place-items-center text-[var(--cli-accent)] [&>*]:size-full [&_svg]:size-full">
                {welcome.logo}
              </span>
            ) : (
              <PixelSprite className="my-1.5 text-[var(--cli-accent)]" />
            )}
            <div className="min-w-0 space-y-0.5 break-words text-[var(--cli-muted)]">
              {model && <p className="m-0">{model}</p>}
              {w.org && <p className="m-0">{w.org}</p>}
              {cwd && <p className="m-0">{cwd}</p>}
            </div>
          </div>
          <div aria-hidden className="hidden bg-[var(--cli-frame)]/40 @[34rem]:block" />
          <div className="min-w-0 space-y-1">
            <p className="m-0 font-semibold text-[var(--cli-accent)]">Tips for getting started</p>
            {w.tips.map((t) => (
              <p key={t} className="m-0 truncate">
                {t}
              </p>
            ))}
            <div aria-hidden className="my-1.5 h-px bg-[var(--cli-frame)]" />
            <p className="m-0 font-semibold text-[var(--cli-accent)]">What&apos;s new</p>
            {w.whatsNew.map((t) => (
              <p key={t} className="m-0 truncate">
                {t}
              </p>
            ))}
            <p className="m-0 truncate text-[var(--cli-muted)] italic">/release-notes for more</p>
          </div>
        </div>
      </fieldset>
    </div>
  );
}
