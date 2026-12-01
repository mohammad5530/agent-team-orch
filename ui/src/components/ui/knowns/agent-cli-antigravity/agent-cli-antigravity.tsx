"use client";
/** @registry name="agent-cli-antigravity" type="ui" title="Antigravity-like CLI" description="The antigravity-like look of Agent CLI as its own parts (AntigravityHeader, AntigravityMessage, AntigravityThinking, AntigravityTool, AntigravityDiff, AntigravityTodos, AntigravityPermission, AntigravityPrompt, AntigravityStatus, AntigravityMark) Each part fixes its look, so it reads the same inside AntigravitySession (agent-cli-antigravity-session) or on its own." */
/** Antigravity: the header, the parts and the session of the antigravity-like look. */

export { AntigravityHeader } from "./antigravity-header";
export * from "./antigravity-parts";
export { AntigravitySlashMenu } from "./antigravity-slash-menu";
export { AntigravityTool, type AntigravityToolProps } from "./antigravity-tool";
export { AntigravityMark } from "./antigravity-mark";
