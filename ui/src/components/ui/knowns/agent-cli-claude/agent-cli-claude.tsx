"use client";
/** @registry name="agent-cli-claude" type="ui" title="Claude-like CLI" description="The claude-like look of Agent CLI as its own parts (ClaudeHeader, ClaudeMessage, ClaudeThinking, ClaudeToolCall, ClaudeTodoList, ClaudeDiff, ClaudePermission, ClaudePrompt, ClaudeStatus) Each part fixes its look, so it reads the same inside ClaudeSession (agent-cli-claude-session) or on its own." */
/** Claude: the header, the parts and the session of the claude-like look. */

export { ClaudeHeader } from "./claude-header";
export * from "./claude-parts";
export { ClaudeSlashMenu } from "./claude-slash-menu";
