"use client";
/** @registry part-of="agent-cli-core" */
/** The look a part draws in: the nearest CliFrame's, else its own surface with the look's tokens. */

import { createContext, useContext, type ReactNode } from "react";
import { cn } from "@/lib/knowns/utils";
import { SKINS, TOKENS, type AgentCliPreset, type Skin } from "./agent-cli-skins";

export interface Look {
  preset: AgentCliPreset;
  skin: Skin;
  /** Replay time, for spinners and blinking; 0 when still. */
  t: number;
}

export const LookContext = createContext<Look | null>(null);

/** The look a part draws in: its frame's, else the given preset. */
export function useCliLook(preset?: AgentCliPreset): Look & { framed: boolean } {
  const ctx = useContext(LookContext);
  if (ctx && !preset) return { ...ctx, framed: true };
  const p = preset ?? ctx?.preset ?? "neutral";
  return { preset: p, skin: SKINS[p], t: ctx?.t ?? 0, framed: Boolean(ctx) && ctx?.preset === p };
}

/** The look tokens, hoisted once into the document head. */
export function Tokens() {
  return (
    <style href="kn-agent-cli" precedence="default">
      {TOKENS}
    </style>
  );
}

export const SURFACE = "@container min-w-0 bg-[var(--cli-bg)] font-mono text-[12px] leading-[1.6] text-[var(--cli-fg)] @[34rem]:text-[13px]";
export const PAD = "px-3 @[34rem]:px-4";

/** A part outside a frame: its own surface, so it still reads as the look. */
export function Own({ look, children, className }: { look: ReturnType<typeof useCliLook>; children: ReactNode; className?: string }) {
  if (look.framed) return <>{children}</>;
  return (
    <LookContext.Provider value={look}>
      <Tokens />
      <div data-slot="agent-cli" data-preset={look.preset} className={cn(SURFACE, "rounded-[var(--cli-input-radius)] p-3", className)}>
        {children}
      </div>
    </LookContext.Provider>
  );
}
