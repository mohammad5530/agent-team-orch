export type AgentCliPreset = "neutral" | "claude-like" | "codex-like" | "grok-like" | "opencode-like" | "antigravity-like" | "hermes-like" | "pi-like";

export const PRESETS: AgentCliPreset[] = ["neutral", "claude-like", "codex-like", "grok-like", "opencode-like", "antigravity-like", "hermes-like", "pi-like"];

export interface Skin {
  /** legend: a framed box, the name set into its top edge; card: a framed box with model and directory rows;
   * status: one line, directory left and context right; bar: a tinted top bar; launch: a mark, the product and a news
   * rail; panel: a rounded box, the title centred in its edge, the model and folder beside the toolsets; compact: the
   * name and version, then a line of keys. */
  header: "legend" | "card" | "status" | "bar" | "launch" | "panel" | "compact";
  /** row: a full-width tinted row; plain: the glyph and the text; rail: a tinted row with an accent edge. */
  user: "row" | "plain" | "rail";
  /** call: Name(args) with the result on a hooked line; exec: verb and target on one line; line: a quiet verb and a
   * coloured target, a card while it runs; plain: a dot, the name and the target; icon: a quiet row with an icon
   * per tool, or a tinted panel when it has output; block: a full-width tinted block, its tint by state. */
  tool: "call" | "exec" | "line" | "plain" | "icon" | "block";
  /** Before a tool row, coloured by state; empty for the neutral dot. */
  bullet: string;
  /** Before a tool's result line. */
  result: string;
  /** Before the agent's own text; null for none, "" for the neutral dot. */
  say: string | null;
  /** Before a finished thought. */
  thought: string;
  /** The prompt glyph in the input and the echo. */
  prompt: string;
  /** rules: a line above and below; surface: a tinted band with no border; box: a bordered box; rail: a tinted band
   * with an accent edge, and the mode and model on a line under the text. */
  input: "rules" | "surface" | "box" | "rail";
  /** The model and mode sit in the input's bottom edge. */
  inputLegend: boolean;
  /** Where the slash menu opens: a floating box over the input, or a list in line above or below it. */
  menu: "popup" | "above" | "below";
  /** The highlighted menu row carries the pointer. */
  menuPointer: boolean;
  /** frame: a box with the title in its edge; list: a plain numbered list; gutter: an edge line at the left; box: a
   * bordered panel; chips: a tinted panel with an accent edge and the choices as chips in a footer. */
  permission: "frame" | "list" | "gutter" | "box" | "chips";
  /** A box permission leads with the look's question, in the warning colour, over the title. */
  boxQuestion?: boolean;
  /** Choices read as radios: (●) and (○). */
  radios: boolean;
  /** The highlighted choice's pointer. */
  pointer: string;
  /** framed: a box of numbered rows; box: framed with a header row; text: coloured text only; gutter: an edge line. */
  diff: "framed" | "box" | "text" | "gutter";
  /** line: hints left, segments right; lead: segments left, hints right; bar: a tinted bar with the mode as a badge;
   * plain: segments only, from the left, with the hints on a row under them; stack: segments right, then the hints (the
   * mode line) on a row of their own. */
  status: "line" | "lead" | "bar" | "plain" | "stack";
  /** Under the header bar, the launch screen: a block-letter wordmark, the version and the start commands. */
  wordmark?: boolean;
  /** An exec row's target sits in brackets: "Ran (make test)". */
  argParens?: boolean;
  /** The mode leads the status line with this glyph, coloured, instead of sitting with the segments. */
  modeGlyph?: string;
  spinner: readonly string[];
  todo: readonly [pending: string, active: string, done: string];
  words: {
    thinking: (s: string) => string;
    thought: (s: string) => string;
    /** The busy line. */
    working: string;
    /** Muted text after the busy line; `s` is the time so far. */
    workingHint: (s: string) => string;
    todos: string;
    question: (tool: string) => string;
    choices: (tool: string) => [string, string, string];
    /** The keys under a permission prompt. */
    permissionHint: string;
    hints: string;
    /** The input's placeholder when none is passed; `agent` is who is running. */
    placeholder?: (agent: string) => string;
    /** A finished diff's one line summary. */
    changed: (path: string, added: number, removed: number) => string;
  };
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
const isShell = (tool: string) => /^(bash|shell|run|exec)$/i.test(tool);

const BASE_WORDS: Skin["words"] = {
  thinking: (s) => `Thinking ${s}`,
  thought: (s) => `Thought for ${s}`,
  working: "Working",
  workingHint: (s) => s,
  todos: "Plan",
  question: () => "Go ahead?",
  choices: (tool) => ["Allow once", `Allow ${tool || "this tool"} for the rest of the session`, "Deny, and say what to do instead"],
  permissionHint: "1-3 pick · ↑↓ move · enter choose · esc deny",
  hints: "enter send · / commands",
  changed: (path, a, r) => `${path}: ${plural(a, "line", "lines")} added, ${r} removed`,
};

const BRAILLE = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"];

export const SKINS: Record<AgentCliPreset, Skin> = {
  neutral: {
    header: "bar",
    user: "row",
    tool: "plain",
    bullet: "",
    result: "└",
    say: "",
    thought: "∴",
    prompt: "›",
    input: "box",
    inputLegend: false,
    menu: "popup",
    menuPointer: false,
    permission: "box",
    radios: false,
    pointer: "›",
    diff: "box",
    status: "line",
    spinner: ["◜", "◠", "◝", "◞", "◡", "◟"],
    todo: ["○", "◔", "●"],
    words: BASE_WORDS,
  },
  "claude-like": {
    header: "legend",
    user: "row",
    tool: "call",
    bullet: "⏺",
    result: "⎿",
    say: "⏺",
    thought: "∴",
    prompt: "❯",
    input: "rules",
    inputLegend: false,
    menu: "below",
    menuPointer: true,
    permission: "frame",
    radios: false,
    pointer: "❯",
    diff: "framed",
    status: "stack",
    modeGlyph: "⏵⏵",
    spinner: ["·", "✢", "✳", "✶", "✻", "✽", "✻", "✶", "✳", "✢"],
    todo: ["◻", "◼", "✔"],
    words: {
      ...BASE_WORDS,
      thinking: (s) => `Thinking… (${s})`,
      working: "Working…",
      workingHint: (s) => `(${s} · esc to stop)`,
      todos: "Todos",
      question: (tool) => (isShell(tool) ? "Run this command?" : "Go ahead with this?"),
      choices: (tool) => ["Yes", `Yes, and allow ${tool || "this tool"} for this session`, "No, and tell the agent what to do instead"],
      permissionHint: "enter to choose · esc to say no",
      hints: "? for shortcuts",
      placeholder: () => 'Try "how do I log an error?"',
      changed: (path, a, r) => `Changed ${path}: ${plural(a, "addition", "additions")}, ${plural(r, "removal", "removals")}`,
    },
  },
  "codex-like": {
    header: "card",
    user: "plain",
    tool: "exec",
    bullet: "•",
    result: "└",
    say: "•",
    thought: "•",
    prompt: "›",
    input: "surface",
    inputLegend: false,
    menu: "above",
    menuPointer: true,
    permission: "list",
    radios: false,
    pointer: "›",
    diff: "text",
    status: "plain",
    spinner: ["•", "◦"],
    todo: ["□", "■", "✔"],
    words: {
      ...BASE_WORDS,
      thinking: (s) => `Thinking (${s})`,
      workingHint: (s) => `(${s} • esc to interrupt)`,
      todos: "Updated plan",
      question: (tool) => (isShell(tool) ? "Run this command?" : `Let ${tool || "the tool"} make this change?`),
      choices: (tool) => ["Yes, this time", `Yes, and stop asking about ${tool || "this tool"}`, "No, say what to do instead"],
      permissionHint: "enter to confirm · esc to say no",
      hints: "← for agents · ? for shortcuts",
      placeholder: (agent) => `Ask ${agent || "the agent"} to do anything`,
      changed: (path, a, r) => `${path} (+${a} -${r})`,
    },
  },
  "grok-like": {
    header: "status",
    user: "plain",
    tool: "line",
    bullet: "◆",
    result: "↳",
    say: null,
    thought: "◆",
    prompt: "❯",
    input: "box",
    inputLegend: true,
    menu: "above",
    menuPointer: true,
    permission: "gutter",
    radios: true,
    pointer: "❯",
    diff: "gutter",
    status: "line",
    spinner: BRAILLE,
    todo: ["○", "◐", "●"],
    words: {
      ...BASE_WORDS,
      thinking: (s) => `Thinking… (${s})`,
      working: "Waiting for the model…",
      todos: "Tasks",
      question: () => "Allow this?",
      choices: (tool) => ["Yes, go ahead", `Yes, and allow ${tool || "this tool"} from now on`, "No, and give new instructions"],
      permissionHint: "1-3:pick │ enter:choose │ esc:say no",
      hints: "Shift+Tab:mode │ /:commands │ Esc:stop",
      changed: (path, a, r) => `${path}  +${a} -${r}`,
    },
  },
  "opencode-like": {
    header: "bar",
    wordmark: true,
    user: "rail",
    tool: "icon",
    bullet: "",
    result: "",
    say: null,
    thought: "∴",
    prompt: "",
    input: "rail",
    inputLegend: false,
    menu: "popup",
    menuPointer: false,
    permission: "chips",
    radios: false,
    pointer: "▸",
    diff: "box",
    status: "line",
    spinner: ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"],
    todo: ["[ ]", "[•]", "[✓]"],
    words: {
      ...BASE_WORDS,
      thought: (s) => `Thought ${s}`,
      todos: "# Todos",
      question: () => "Permission required",
      choices: () => ["Allow once", "Always allow", "Reject"],
      permissionHint: "⇆ select · enter confirm",
      hints: "tab agents · ctrl+p commands",
      changed: (path, a, r) => `${path}  +${a} -${r}`,
    },
  },
  "antigravity-like": {
    header: "launch",
    user: "plain",
    tool: "exec",
    argParens: true,
    bullet: "●",
    result: "└",
    say: null,
    thought: "∴",
    prompt: ">",
    input: "rules",
    inputLegend: false,
    menu: "below",
    menuPointer: true,
    permission: "list",
    radios: false,
    pointer: ">",
    diff: "framed",
    status: "line",
    spinner: ["⣾", "⣽", "⣻", "⢿", "⡿", "⣟", "⣯", "⣷"],
    todo: ["○", "◐", "●"],
    words: {
      ...BASE_WORDS,
      thinking: (s) => `Thinking... ${s}`,
      working: "Generating...",
      workingHint: () => "esc to cancel",
      todos: "Plan",
      question: (tool) => (isShell(tool) ? "Run this command?" : "Accept this file edit?"),
      choices: (tool) => (isShell(tool) ? ["Yes, run command", "Yes, and always allow in this conversation", "No, cancel"] : ["Yes, accept this change", "Yes, and auto-approve file edits", "No, reject this change"]),
      permissionHint: "↑/↓ Navigate · enter Confirm · esc to cancel",
      hints: "? for shortcuts",
      placeholder: () => "Auto mode: edits & safe commands auto-approved (shift+tab to cycle)",
      changed: (path, a, r) => `${path} (+${a} -${r})`,
    },
  },
  "hermes-like": {
    header: "panel",
    user: "plain",
    tool: "plain",
    bullet: "┊",
    result: "└",
    say: null,
    thought: "▸",
    prompt: "❯",
    input: "rules",
    inputLegend: false,
    menu: "below",
    menuPointer: false,
    permission: "box",
    boxQuestion: true,
    radios: false,
    pointer: "❯",
    diff: "framed",
    status: "lead",
    spinner: BRAILLE,
    todo: ["[ ]", "[>]", "[x]"],
    words: {
      ...BASE_WORDS,
      thinking: (s) => `Thinking ${s}`,
      thought: (s) => `Thought for ${s}`,
      working: "pondering…",
      workingHint: (s) => `· ${s}`,
      todos: "Todo",
      question: () => "⚠ Dangerous command",
      choices: () => ["Allow once", "Allow for this session", "Deny"],
      permissionHint: "↑/↓ select · enter confirm · 1-3 quick pick · esc deny",
      hints: "/ commands · @ files · ! shell",
      changed: (path, a, r) => `${path}  +${a} -${r}`,
    },
  },
  "pi-like": {
    header: "compact",
    user: "row",
    tool: "block",
    bullet: "",
    result: "",
    say: null,
    thought: "",
    prompt: "",
    input: "rules",
    inputLegend: false,
    menu: "below",
    menuPointer: false,
    permission: "list",
    radios: false,
    pointer: "→",
    diff: "text",
    status: "plain",
    spinner: BRAILLE,
    todo: ["○", "◐", "✓"],
    words: {
      ...BASE_WORDS,
      thinking: () => "Thinking...",
      thought: (s) => `Thought for ${s}`,
      working: "Working",
      workingHint: () => "(escape to interrupt)",
      todos: "Todos",
      question: (tool) => (isShell(tool) ? "Dangerous command. Allow?" : "Allow this change?"),
      choices: () => ["Yes", "Yes, for this session", "No"],
      permissionHint: "↑↓ navigate · enter select · escape cancel",
      hints: "",
      changed: (path, a, r) => `${path}  +${a} -${r}`,
    },
  },
};

/** What an exec-style row says for a tool: "Ran", "Read", "Edited"; anything else is "Called Tool(args)". */
export function toolVerb(tool: string): { verb: string; called: boolean } {
  const t = tool.toLowerCase();
  if (isShell(t)) return { verb: "Ran", called: false };
  if (t === "read" || t === "view" || t === "open") return { verb: "Read", called: false };
  if (t === "edit" || t === "update" || t === "patch" || t === "multiedit") return { verb: "Edited", called: false };
  if (t === "write" || t === "create") return { verb: "Wrote", called: false };
  if (t === "search" || t === "grep" || t === "glob" || t === "find" || t === "list") return { verb: "Searched", called: false };
  if (t === "fetch" || t === "webfetch") return { verb: "Fetched", called: false };
  return { verb: "Called", called: true };
}

/*
 * Tokens per look, light and dark. Each preset sets the colours its CLI is seen in; the neutral one follows the site.
 * arg: a tool's arguments or target; say: the agent's text; dim: rules, brackets and line numbers; ask: a permission
 * prompt's edge; menu: the highlighted slash command; model and cwd: the status line's own colours.
 * The grok-like mark's sweep (opt-in, still under reduced motion) loops on its own period, --cli-shimmer-period: it
 * matches the CLI's resting mark, so the motion guard's loop rule covers it.
 */
export const TOKENS = `
[data-slot="agent-cli"]{--cli-bg:var(--card);--cli-fg:var(--card-foreground);--cli-say:var(--cli-fg);--cli-muted:var(--muted-foreground);--cli-dim:color-mix(in oklab,var(--muted-foreground) 65%,var(--card));--cli-border:var(--border);--cli-head:color-mix(in oklab,var(--muted) 45%,var(--card));--cli-accent:var(--foreground);--cli-arg:var(--cli-muted);--cli-user:color-mix(in oklab,var(--muted) 70%,var(--card));--cli-user-fg:var(--cli-fg);--cli-panel:color-mix(in oklab,var(--muted) 40%,var(--card));--cli-input-bg:transparent;--cli-input-border:var(--border);--cli-frame:var(--border);--cli-ask:var(--cli-warn);--cli-menu:var(--cli-accent);--cli-model:var(--cli-muted);--cli-cwd:var(--cli-muted);--cli-radius:14px;--cli-input-radius:10px;--cli-dot:9999px;--cli-ok:oklch(0.56 0.13 155);--cli-err:oklch(0.56 0.19 25);--cli-warn:oklch(0.62 0.14 70);--cli-add:oklch(0.52 0.13 150);--cli-del:oklch(0.53 0.17 25);--cli-add-bg:color-mix(in oklab,oklch(0.7 0.16 150) 14%,transparent);--cli-del-bg:color-mix(in oklab,oklch(0.68 0.18 25) 12%,transparent);--cli-hunk:var(--cli-muted);--cli-sel:color-mix(in oklab,var(--cli-accent) 12%,transparent);--cli-badge-fg:var(--background)}
.dark [data-slot="agent-cli"]{--cli-ok:oklch(0.76 0.13 155);--cli-err:oklch(0.72 0.16 25);--cli-warn:oklch(0.8 0.13 80);--cli-add:oklch(0.78 0.13 150);--cli-del:oklch(0.74 0.15 25);--cli-add-bg:color-mix(in oklab,oklch(0.7 0.16 150) 16%,transparent);--cli-del-bg:color-mix(in oklab,oklch(0.68 0.18 25) 16%,transparent)}
[data-slot="agent-cli"][data-preset="claude-like"]{--cli-bg:#ffffff;--cli-fg:#24283b;--cli-say:#24283b;--cli-muted:#6b6f80;--cli-dim:#9a9eae;--cli-border:#e3e4ea;--cli-head:#ffffff;--cli-accent:#c2603f;--cli-frame:#c2603f;--cli-arg:#1f7fa8;--cli-user:#eeeeef;--cli-user-fg:#111111;--cli-panel:#f6f6f7;--cli-input-border:#a8a8a8;--cli-ask:#c2603f;--cli-menu:#2b6cb0;--cli-radius:8px;--cli-input-radius:0px;--cli-ok:#2f8a52;--cli-err:#c94159;--cli-warn:#b7791f;--cli-add:#2f8a52;--cli-del:#c94159;--cli-add-bg:rgba(47,138,82,.12);--cli-del-bg:rgba(201,65,89,.11);--cli-sel:rgba(194,96,63,.1)}
.dark [data-slot="agent-cli"][data-preset="claude-like"]{--cli-bg:#1a1a1a;--cli-fg:#c0caf5;--cli-say:#c0caf5;--cli-muted:#8b8fa3;--cli-dim:#565f89;--cli-border:#2a2a2e;--cli-head:#1a1a1a;--cli-accent:#cd694a;--cli-frame:#cd694a;--cli-arg:#7dcfff;--cli-user:#3a3a3a;--cli-user-fg:#ffffff;--cli-panel:#202022;--cli-input-border:#808080;--cli-ask:#cd694a;--cli-menu:#afd7ff;--cli-ok:#4ea96f;--cli-err:#f7768e;--cli-warn:#e0af68;--cli-add:#4ea96f;--cli-del:#f7768e;--cli-add-bg:rgba(78,169,111,.1);--cli-del-bg:rgba(247,118,142,.12);--cli-sel:rgba(205,105,74,.12)}
[data-slot="agent-cli"][data-preset="codex-like"]{--cli-cmd:#1f5fbf;--cli-op:#0f766e;--cli-bg:#ffffff;--cli-fg:#1b1b1b;--cli-say:#333333;--cli-muted:#6e6e6e;--cli-dim:#9a9a9a;--cli-border:#d6d6d6;--cli-head:#ffffff;--cli-accent:#0e7490;--cli-frame:#c8c8c8;--cli-arg:#0e7490;--cli-user:transparent;--cli-user-fg:#1b1b1b;--cli-panel:#f1f1f1;--cli-input-border:transparent;--cli-input-bg:#ececec;--cli-ask:#0e7490;--cli-menu:#1b1b1b;--cli-model:#8a6d1f;--cli-cwd:#2f7a3a;--cli-radius:6px;--cli-input-radius:0px;--cli-ok:#2f8a52;--cli-err:#c94159;--cli-warn:#a86a12;--cli-add:#2f7a3a;--cli-del:#b83a3a;--cli-hunk:#8a6d1f;--cli-sel:transparent}
.dark [data-slot="agent-cli"][data-preset="codex-like"]{--cli-cmd:#89b4fa;--cli-op:#94e2d5;--cli-bg:#1a1a1a;--cli-fg:#ededed;--cli-say:#c9c9c9;--cli-muted:#7a7a7a;--cli-dim:#565656;--cli-border:#2a2a2a;--cli-head:#1a1a1a;--cli-accent:#5cc2e0;--cli-frame:#3a3a3a;--cli-arg:#5cc2e0;--cli-user-fg:#ededed;--cli-panel:#232323;--cli-input-bg:#353535;--cli-ask:#f6e2b7;--cli-menu:#ededed;--cli-model:#f6e2b7;--cli-cwd:#abdfa7;--cli-ok:#4ea96f;--cli-err:#f7768e;--cli-warn:#e0af68;--cli-add:#abdfa7;--cli-del:#f2a0a0;--cli-hunk:#f6e2b7}
[data-slot="agent-cli"][data-preset="grok-like"]{--cli-bg:#fbfbfb;--cli-fg:#1c1c1e;--cli-say:#2a2a2d;--cli-muted:#6c6c72;--cli-dim:#9a9aa0;--cli-border:#dcdce0;--cli-head:#fbfbfb;--cli-accent:#1c1c1e;--cli-frame:#9a9aa0;--cli-arg:#2f5fd0;--cli-user:transparent;--cli-user-fg:#1c1c1e;--cli-panel:#f1f1f3;--cli-input-border:#8a8a92;--cli-input-bg:#fbfbfb;--cli-ask:#9a9aa0;--cli-menu:#1c1c1e;--cli-radius:4px;--cli-input-radius:2px;--cli-dot:0px;--cli-ok:#118a2c;--cli-err:#c81e1e;--cli-warn:#8a7400;--cli-add:#118a2c;--cli-del:#c81e1e;--cli-sel:transparent;--cli-news:#a86a12;--cli-mark-a:#4a4a4f;--cli-mark-b:#b8b8be}
.dark [data-slot="agent-cli"][data-preset="grok-like"]{--cli-bg:#1a1a1a;--cli-fg:#e1e1e1;--cli-say:#cfcfd2;--cli-muted:#8b8b90;--cli-dim:#6c6c6c;--cli-border:#2f2f33;--cli-head:#1a1a1a;--cli-accent:#ffffff;--cli-frame:#808080;--cli-arg:#8db0ff;--cli-user-fg:#e8e8e8;--cli-panel:#202022;--cli-input-border:#505058;--cli-input-bg:#1a1a1a;--cli-ask:#808080;--cli-menu:#e1e1e1;--cli-ok:#00ff00;--cli-err:#ff4d4d;--cli-warn:#ffff00;--cli-add:#00ff00;--cli-del:#ff4d4d;--cli-news:#e0af68;--cli-mark-a:#616161;--cli-mark-b:#d4d4d4}
[data-slot="agent-cli"][data-preset="opencode-like"]{--cli-bg:#ffffff;--cli-fg:#1a1a1a;--cli-say:#1a1a1a;--cli-muted:#8a8a8a;--cli-dim:#a0a0a0;--cli-border:#d4d4d4;--cli-head:#fafafa;--cli-accent:#3b7dd8;--cli-frame:#b8b8b8;--cli-arg:#3d9a57;--cli-user:#fafafa;--cli-user-fg:#1a1a1a;--cli-panel:#fafafa;--cli-input-border:#3b7dd8;--cli-input-bg:#f5f5f5;--cli-ask:#3b7dd8;--cli-menu:#3b7dd8;--cli-model:#8a8a8a;--cli-cwd:#8a8a8a;--cli-radius:4px;--cli-input-radius:0px;--cli-dot:0px;--cli-ok:#3d9a57;--cli-err:#d1383d;--cli-warn:#d68c27;--cli-add:#1e725c;--cli-del:#c53b53;--cli-add-bg:#d5e5d5;--cli-del-bg:#f7d8db;--cli-hunk:#595959;--cli-sel:#f5f5f5;--cli-badge-fg:#ffffff}
.dark [data-slot="agent-cli"][data-preset="opencode-like"]{--cli-bg:#0a0a0a;--cli-fg:#eeeeee;--cli-say:#eeeeee;--cli-muted:#808080;--cli-dim:#606060;--cli-border:#3c3c3c;--cli-head:#141414;--cli-accent:#fab283;--cli-frame:#484848;--cli-arg:#7fd88f;--cli-user:#141414;--cli-user-fg:#eeeeee;--cli-panel:#141414;--cli-input-border:#fab283;--cli-input-bg:#141414;--cli-ask:#fab283;--cli-menu:#fab283;--cli-model:#808080;--cli-cwd:#808080;--cli-ok:#7fd88f;--cli-err:#e06c75;--cli-warn:#f5a742;--cli-add:#4fd6be;--cli-del:#c53b53;--cli-add-bg:#20303b;--cli-del-bg:#37222c;--cli-hunk:#8f8f8f;--cli-sel:#1e1e1e;--cli-badge-fg:#0a0a0a}
[data-slot="agent-cli"][data-preset="antigravity-like"]{--cli-bg:#ffffff;--cli-fg:#1f2328;--cli-say:#1f2328;--cli-muted:#6e7781;--cli-dim:#8c959f;--cli-border:#d0d7de;--cli-head:#ffffff;--cli-accent:#2457c5;--cli-frame:#d0d7de;--cli-arg:#57606a;--cli-user:transparent;--cli-user-fg:#1f4fb8;--cli-panel:#f6f8fa;--cli-input-border:#8c959f;--cli-input-bg:transparent;--cli-ask:#2457c5;--cli-menu:#2457c5;--cli-model:#8c959f;--cli-cwd:#6e7781;--cli-verb:#9a6700;--cli-prompt:#2457c5;--cli-news:#9a6700;--cli-radius:6px;--cli-input-radius:0px;--cli-dot:9999px;--cli-ok:#1a7f37;--cli-err:#cf222e;--cli-warn:#9a6700;--cli-add:#1a7f37;--cli-del:#cf222e;--cli-add-bg:#dafbe1;--cli-del-bg:#ffebe9;--cli-hunk:#6e7781;--cli-sel:transparent}
.dark [data-slot="agent-cli"][data-preset="antigravity-like"]{--cli-bg:#16181d;--cli-fg:#d0d0d0;--cli-say:#d0d0d0;--cli-muted:#8a8a8a;--cli-dim:#5f5f5f;--cli-border:#2c2f36;--cli-head:#16181d;--cli-accent:#6f8dff;--cli-frame:#3a3d44;--cli-arg:#bcbcbc;--cli-user-fg:#5f87ff;--cli-panel:#1d2026;--cli-input-border:#4e4e4e;--cli-ask:#6f8dff;--cli-menu:#6f8dff;--cli-model:#6c6c6c;--cli-cwd:#8a8a8a;--cli-verb:#d7af5f;--cli-prompt:#6f8dff;--cli-news:#d7af5f;--cli-ok:#5faf5f;--cli-err:#d75f5f;--cli-warn:#d7af5f;--cli-add:#87d787;--cli-del:#ff8787;--cli-add-bg:rgba(95,135,95,.45);--cli-del-bg:rgba(175,95,95,.4);--cli-hunk:#8a8a8a}
[data-slot="agent-cli"][data-preset="hermes-like"]{--cli-bg:#ffffff;--cli-fg:#3d2f13;--cli-say:#3d2f13;--cli-muted:#8a6a1c;--cli-dim:#a3967a;--cli-border:#e6dcc9;--cli-head:#ffffff;--cli-accent:#956e00;--cli-frame:#a56628;--cli-arg:#7a5a12;--cli-user:transparent;--cli-user-fg:#8e6b13;--cli-panel:#faf6ee;--cli-input-border:#a56628;--cli-input-bg:transparent;--cli-ask:#a56628;--cli-menu:#867000;--cli-model:#867000;--cli-cwd:#8a6a1c;--cli-prompt:#956e00;--cli-radius:6px;--cli-input-radius:0px;--cli-dot:9999px;--cli-ok:#367e39;--cli-err:#c14240;--cli-warn:#956115;--cli-add:#1b5e20;--cli-del:#b71c1c;--cli-add-bg:#dcf5dc;--cli-del-bg:#f8dede;--cli-hunk:#8a6a1c;--cli-sel:#f1e7d6}
.dark [data-slot="agent-cli"][data-preset="hermes-like"]{--cli-bg:#101014;--cli-fg:#ffffd7;--cli-say:#ffffd7;--cli-muted:#af8700;--cli-dim:#87875f;--cli-border:#2a2a33;--cli-head:#101014;--cli-accent:#ffaf00;--cli-frame:#d7875f;--cli-arg:#d7af87;--cli-user-fg:#ffaf00;--cli-panel:#1a1a2e;--cli-input-border:#878787;--cli-ask:#d7875f;--cli-menu:#ffd700;--cli-model:#ffd700;--cli-cwd:#af8700;--cli-prompt:#ffaf00;--cli-ok:#87af87;--cli-err:#ff6b6b;--cli-warn:#ff8c00;--cli-add:#87d787;--cli-del:#ff8787;--cli-add-bg:rgba(135,215,135,.14);--cli-del-bg:rgba(255,135,135,.14);--cli-hunk:#af8700;--cli-sel:#333355}
[data-slot="agent-cli"][data-preset="pi-like"]{--cli-bg:#f7f6f6;--cli-fg:#3b3f41;--cli-say:#3b3f41;--cli-muted:#677176;--cli-dim:#879095;--cli-border:#d9dcde;--cli-head:#f7f6f6;--cli-accent:#7459b4;--cli-frame:#3d8eb3;--cli-arg:#7459b4;--cli-user:#dfe7ec;--cli-user-fg:#3b3f41;--cli-panel:#e4e5e6;--cli-input-border:#c2c8ca;--cli-input-bg:transparent;--cli-ask:#8f6802;--cli-menu:#7459b4;--cli-model:#677176;--cli-cwd:#677176;--cli-radius:6px;--cli-input-radius:0px;--cli-dot:9999px;--cli-ok:#337e58;--cli-err:#c8253d;--cli-warn:#8f6802;--cli-add:#337e58;--cli-del:#c8253d;--cli-hunk:#677176;--cli-sel:#dfe7ec;--cli-tool-run:#e4e5e6;--cli-tool-ok:#dee9e1;--cli-tool-err:#eee2e1}
.dark [data-slot="agent-cli"][data-preset="pi-like"]{--cli-bg:#21252c;--cli-fg:#dee0e1;--cli-say:#dee0e1;--cli-muted:#9da5a9;--cli-dim:#7e888e;--cli-border:#3a4045;--cli-head:#21252c;--cli-accent:#a798d7;--cli-frame:#5fa8cc;--cli-arg:#a798d7;--cli-user:#213b49;--cli-user-fg:#dee0e1;--cli-panel:#34383a;--cli-input-border:#6c767b;--cli-ask:#cd9a22;--cli-menu:#a798d7;--cli-model:#9da5a9;--cli-cwd:#9da5a9;--cli-ok:#68b78d;--cli-err:#ea7f81;--cli-warn:#cd9a22;--cli-add:#68b78d;--cli-del:#ea7f81;--cli-hunk:#9da5a9;--cli-sel:#213b49;--cli-tool-run:#34383a;--cli-tool-ok:#254131;--cli-tool-err:#5b282a}
[data-slot="agent-cli"]{--cli-mark-a:var(--cli-dim);--cli-mark-b:var(--cli-muted)}
[data-slot="agent-cli"] [data-cli-shimmer]{--cli-shimmer-period:2.8s}
@keyframes kn-cli-shimmer{to{transform:translate(218.4px,86.4px)}}
@media (prefers-reduced-motion:no-preference){[data-slot="agent-cli"] [data-cli-shimmer]{animation:kn-cli-shimmer var(--cli-shimmer-period) linear infinite}}
`;
