"use client";
/** @registry part-of="agent-cli-codex" */
/** The parts of the codex-like look that are the shared grammar in this look: each fixes its preset, so it reads as the codex-like look inside a CodexSession or on its own. */

import { CliDiff, CliMessage, CliPermission, CliPrompt, CliStatus, CliWorking, type CliDiffProps, type CliMessageProps, type CliPermissionProps, type CliPromptProps, type CliStatusProps, type CliWorkingProps } from "../agent-cli-core/agent-cli-core";
import { CodexSlashMenu } from "./codex-slash-menu";

/** A line of the conversation: › and the user's words, then the agent's text plain. The same as <CliMessage preset="codex-like" />. */
export function CodexMessage(props: Omit<CliMessageProps, "preset">) {
  return <CliMessage {...props} preset="codex-like" />;
}

/** The bold Working line with its time. The same as <CliWorking preset="codex-like" />. */
export function CodexWorking(props: Omit<CliWorkingProps, "preset">) {
  return <CliWorking {...props} preset="codex-like" />;
}

/** A change as coloured rows. The same as <CliDiff preset="codex-like" />. */
export function CodexDiff(props: Omit<CliDiffProps, "preset">) {
  return <CliDiff {...props} preset="codex-like" />;
}

/** The approval list: the question and the numbered choices. The same as <CliPermission preset="codex-like" />. */
export function CodexPermissions(props: Omit<CliPermissionProps, "preset">) {
  return <CliPermission {...props} preset="codex-like" />;
}

/** The input on a tinted band. With the CodexSlashMenu; otherwise <CliPrompt preset="codex-like" />. */
export function CodexPrompt(props: Omit<CliPromptProps, "preset">) {
  return <CliPrompt menu={CodexSlashMenu} {...props} preset="codex-like" />;
}

/** The status row under the input. The same as <CliStatus preset="codex-like" />. */
export function CodexStatus(props: Omit<CliStatusProps, "preset">) {
  return <CliStatus {...props} preset="codex-like" />;
}
