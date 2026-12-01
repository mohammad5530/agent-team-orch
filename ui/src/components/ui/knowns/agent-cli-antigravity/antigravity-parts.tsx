"use client";
/** @registry part-of="agent-cli-antigravity" */
/** The parts of the antigravity-like look that are the shared grammar in this look: each fixes its preset, so it reads as the antigravity-like look inside a AntigravitySession or on its own. */

import { CliDiff, CliMessage, CliPermission, CliPrompt, CliStatus, CliThinking, CliTodos, type CliDiffProps, type CliMessageProps, type CliPermissionProps, type CliPromptProps, type CliStatusProps, type CliThinkingProps, type CliTodosProps } from "../agent-cli-core/agent-cli-core";
import { AntigravitySlashMenu } from "./antigravity-slash-menu";

/** A line of the conversation. The same as <CliMessage preset="antigravity-like" />. */
export function AntigravityMessage(props: Omit<CliMessageProps, "preset">) {
  return <CliMessage {...props} preset="antigravity-like" />;
}

/** The thinking line. The same as <CliThinking preset="antigravity-like" />. */
export function AntigravityThinking(props: Omit<CliThinkingProps, "preset">) {
  return <CliThinking {...props} preset="antigravity-like" />;
}

/** A change as numbered, tinted rows in a frame. The same as <CliDiff preset="antigravity-like" />. */
export function AntigravityDiff(props: Omit<CliDiffProps, "preset">) {
  return <CliDiff {...props} preset="antigravity-like" />;
}

/** The todo list. The same as <CliTodos preset="antigravity-like" />. */
export function AntigravityTodos(props: Omit<CliTodosProps, "preset">) {
  return <CliTodos {...props} preset="antigravity-like" />;
}

/** The approval list. The same as <CliPermission preset="antigravity-like" />. */
export function AntigravityPermission(props: Omit<CliPermissionProps, "preset">) {
  return <CliPermission {...props} preset="antigravity-like" />;
}

/** The input between two rules. With the AntigravitySlashMenu; otherwise <CliPrompt preset="antigravity-like" />. */
export function AntigravityPrompt(props: Omit<CliPromptProps, "preset">) {
  return <CliPrompt menu={AntigravitySlashMenu} {...props} preset="antigravity-like" />;
}

/** The status line. The same as <CliStatus preset="antigravity-like" />. */
export function AntigravityStatus(props: Omit<CliStatusProps, "preset">) {
  return <CliStatus {...props} preset="antigravity-like" />;
}
