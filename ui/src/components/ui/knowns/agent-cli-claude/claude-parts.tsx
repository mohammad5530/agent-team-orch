"use client";
/** @registry part-of="agent-cli-claude" */
/** The parts of the claude-like look that are the shared grammar in this look: each fixes its preset, so it reads as the claude-like look inside a ClaudeSession or on its own. */

import { CliDiff, CliMessage, CliPermission, CliPrompt, CliStatus, CliThinking, CliTodos, CliToolCall, type CliDiffProps, type CliMessageProps, type CliPermissionProps, type CliPromptProps, type CliStatusProps, type CliThinkingProps, type CliTodosProps, type CliToolCallProps } from "../agent-cli-core/agent-cli-core";
import { ClaudeSlashMenu } from "./claude-slash-menu";

/** A line of the conversation: the shaded user row, the ⏺ agent text. The same as <CliMessage preset="claude-like" />. */
export function ClaudeMessage(props: Omit<CliMessageProps, "preset">) {
  return <CliMessage {...props} preset="claude-like" />;
}

/** The thinking line, then how long it thought. The same as <CliThinking preset="claude-like" />. */
export function ClaudeThinking(props: Omit<CliThinkingProps, "preset">) {
  return <CliThinking {...props} preset="claude-like" />;
}

/** A tool call: Name(args) with the result on a ⎿ line. The same as <CliToolCall preset="claude-like" />. */
export function ClaudeToolCall(props: Omit<CliToolCallProps, "preset">) {
  return <CliToolCall {...props} preset="claude-like" />;
}

/** The todo list, ◻ ◼ ✔. The same as <CliTodos preset="claude-like" />. */
export function ClaudeTodoList(props: Omit<CliTodosProps, "preset">) {
  return <CliTodos {...props} preset="claude-like" />;
}

/** A change as numbered, tinted rows in a frame. The same as <CliDiff preset="claude-like" />. */
export function ClaudeDiff(props: Omit<CliDiffProps, "preset">) {
  return <CliDiff {...props} preset="claude-like" />;
}

/** The permission frame: the question and the numbered choices. The same as <CliPermission preset="claude-like" />. */
export function ClaudePermission(props: Omit<CliPermissionProps, "preset">) {
  return <CliPermission {...props} preset="claude-like" />;
}

/** The input between two rules. With the ClaudeSlashMenu; otherwise <CliPrompt preset="claude-like" />. */
export function ClaudePrompt(props: Omit<CliPromptProps, "preset">) {
  return <CliPrompt menu={ClaudeSlashMenu} {...props} preset="claude-like" />;
}

/** The status rows under the input: segments right, then the mode line. The same as <CliStatus preset="claude-like" />. */
export function ClaudeStatus(props: Omit<CliStatusProps, "preset">) {
  return <CliStatus {...props} preset="claude-like" />;
}
