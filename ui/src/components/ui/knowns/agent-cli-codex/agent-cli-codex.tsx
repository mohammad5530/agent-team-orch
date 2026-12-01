"use client";
/** @registry name="agent-cli-codex" type="ui" title="Codex-like CLI" description="The codex-like look of Agent CLI as its own parts (CodexHeader, CodexMessage, CodexExec, CodexWorking, CodexDiff, CodexPermissions, CodexPrompt, CodexStatus) Each part fixes its look, so it reads the same inside CodexSession (agent-cli-codex-session) or on its own." */
/** Codex: the header, the parts and the session of the codex-like look. */

export { CodexHeader } from "./codex-header";
export * from "./codex-parts";
export { CodexSlashMenu } from "./codex-slash-menu";
export { CodexExec, shellWords } from "./codex-exec";
