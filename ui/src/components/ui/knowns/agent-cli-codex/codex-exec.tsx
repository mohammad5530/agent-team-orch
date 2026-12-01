"use client";
/** @registry part-of="agent-cli-codex" */

import { CliToolCall, type CliToolCallProps } from "../agent-cli-core/agent-cli-core";

const OPERATOR = /^(&&|\|\||\||;|>>?|<)$/;

/** A shell line as the codex-like look colours it: each command word blue, the operators between them teal. */
export function shellWords(line: string) {
  let lead = true;
  return line.split(/(\s+)/).map((w, i) => {
    if (!w.trim()) return w;
    if (OPERATOR.test(w)) {
      lead = true;
      return (
        <span key={i} className="text-[var(--cli-op)]">
          {w}
        </span>
      );
    }
    const cmd = lead;
    lead = false;
    return cmd ? (
      <span key={i} className="text-[var(--cli-cmd)]">
        {w}
      </span>
    ) : (
      <span key={i} className="text-[var(--cli-fg)]">
        {w}
      </span>
    );
  });
}

/**
 * A codex-like run: the state dot, the bold verb (Ran, Read, Edited) and the target, a shell command coloured word by
 * word, then the output under └. Any tool works; a shell tool gets the coloured command.
 */
export function CodexExec(props: Omit<CliToolCallProps, "preset">) {
  const shell = /^(bash|shell|run|exec)$/i.test(props.tool);
  return <CliToolCall renderArgs={shell ? shellWords : undefined} {...props} preset="codex-like" />;
}
