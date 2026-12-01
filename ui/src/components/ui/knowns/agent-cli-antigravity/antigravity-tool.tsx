"use client";
/** @registry part-of="agent-cli-antigravity" */

import { CliToolCall, type CliToolCallProps } from "../agent-cli-core/agent-cli-core";

export interface AntigravityToolProps extends Omit<CliToolCallProps, "preset"> {
  /** Show the output under the row. Off by default: the CLI folds it and says how to open it. */
  expanded?: boolean;
}

/** An antigravity-like run: ● and the bold verb, the target in brackets, and the output folded behind "(ctrl+o to expand)". */
export function AntigravityTool({ expanded, output, ...props }: AntigravityToolProps) {
  const folded = Boolean(output) && !expanded;
  return (
    <CliToolCall
      {...props}
      output={folded ? undefined : output}
      renderArgs={(args) => (
        <>
          ({args})
          {folded && <span className="text-[var(--cli-dim)]"> (ctrl+o to expand)</span>}
        </>
      )}
      preset="antigravity-like"
    />
  );
}
