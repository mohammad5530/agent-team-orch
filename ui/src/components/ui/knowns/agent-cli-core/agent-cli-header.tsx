"use client";
/** @registry part-of="agent-cli-core" */
/** What every harness header shares: the welcome props, the base defaults and the header surface. */

import type { ReactNode } from "react";
import { Own, type Look } from "./agent-cli-look";
import type { AgentCliPreset } from "./agent-cli-skins";

export interface CliWelcome {
  /** The product's name in the box. Default: the frame's `agent`. */
  product?: string;
  /** After the product name in the box's edge. */
  version?: string;
  /** Who is greeted. */
  user?: string;
  /** Under the model, in grey. */
  org?: string;
  tips?: string[];
  whatsNew?: string[];
  /** The launch card's news line and the line under it (grok-like). */
  headline?: string;
  subhead?: string;
  /** The launch card's actions, with their keys (grok-like). */
  menu?: { label: string; keys?: string; onSelect?: () => void }[];
  /** The large mark in the box. Default: the look's own launch mark (a pixel sprite, a dot grid), else the frame's `mark`. */
  logo?: ReactNode;
  /** The launch screen's start commands, with what they do and their keys (opencode-like); the toolsets and their
   * tools (hermes-like); the keys and what they do (pi-like). */
  commands?: { name: string; description?: string; keys?: string }[];
  /** The hermes-like MCP servers, with their transport as the description. */
  servers?: { name: string; description?: string }[];
  /** The hermes-like skills, grouped like the toolsets: "a, b, +3 more". */
  skills?: { name: string; description?: string }[];
  /** The codex-like permissions line under the folder. */
  permissions?: string;
  /** The provider after the model in the opencode-like launch box. */
  provider?: string;
  /** The branch after the folder on the opencode-like footer row. */
  branch?: string;
  /** A slow grey sweep across the grok-like mark, as the CLI shows at rest. Off by default; still under reduced motion. */
  shimmer?: boolean;
}

export const WELCOME: Required<Omit<CliWelcome, "logo" | "headline" | "subhead" | "menu" | "commands" | "shimmer" | "product" | "provider" | "branch" | "permissions" | "servers" | "skills">> = {
  version: "v0.9.2",
  user: "Mai",
  org: "Tallyhouse Labs",
  tips: ["Ask about a file, or describe the bug you see", "Type / to see what you can run here"],
  whatsNew: ["Plans can be edited before they run", "Long diffs fold their unchanged lines"],
};

export interface CliHeaderProps extends CliWelcome {
  /** The look. Inside a CliFrame, the frame's. */
  preset?: AgentCliPreset;
  /** Who is running: the header's name. */
  agent?: string;
  model?: string;
  cwd?: string;
  /** The small mark beside the name. Default: a terminal glyph. */
  mark?: ReactNode;
  /** The right side of a one-line header (grok-like): context used, a turn count. */
  meta?: ReactNode;
}

/** A named header's props: the CliHeader props without the look, which the header fixes. */
export type HarnessHeaderProps = Omit<CliHeaderProps, "preset">;

/** Wraps a header's markup in its own surface when it is used outside a frame. */
export function headerShell(look: Look & { framed: boolean }) {
  return function shell(node: ReactNode) {
    return (
      <Own look={look} className="p-0 pb-2">
        <div data-role="header" className="min-w-0">
          {node}
        </div>
      </Own>
    );
  };
}
