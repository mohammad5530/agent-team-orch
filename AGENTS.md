# agent-team

A project-agnostic tool for running a team of AI coding agents (OpenAI
Codex, Claude Code and Google Antigravity) from one lead session, with
OpenSpec changes on a board, work graphs with dependencies, an MCP server
for the lead and the agents, and a live dashboard.

- **Using it to orchestrate a team:** read `skills/agent-team/SKILL.md`
  (or run `python team.py skill show`). That is the guide for a lead AI:
  projects, briefs, the wait loop, answering questions, memory, sandboxes.
- **Making that guide findable elsewhere:** `python team.py skill install`
  writes it to the user's Claude Code, Codex and Antigravity skill folders;
  `python team.py skill install --dir PROJECT` writes it into one project
  (`.claude/skills/agent-team/`, `.agents/skills/agent-team/`, plus a
  section in its `AGENTS.md`). The `team_guide` MCP tool returns the same
  text. When a command, an option or a dashboard control changes, change
  the guide in the same piece of work, check that its examples still run,
  and install it again.

## Working on this repository

| Path | What |
| --- | --- |
| `team.py` | The whole tool: CLI, the per-agent runner, the three backends (`codex`, `claude`, `antigravity`), specs (`team spec`, reads the project's `openspec/`), work graphs (`team dag`), the MCP server (`team mcp`), the dashboard's JSON API and static server. Python 3.9+, standard library only |
| `team`, `team.cmd` | Shell shims so `team <command>` works in bash and in PowerShell or cmd |
| `Agent Team.cmd` | The launcher: double-click to open the dashboard (`team app`: starts the server in the background if needed, builds the page once, opens the browser) |
| `RULES.default.md` | Rules copied into each new project as its `RULES.md` |
| `skills/agent-team/SKILL.md` | The lead's guide. `{{TEAM}}` and `{{TEAM_PY}}` are filled in on show and install |
| `ui/` | The dashboard: Vite, React 19, Tailwind v4. Pages: `Overview.tsx`, the agents view in `App.tsx` with `Chat.tsx` and `Transcript.tsx`, `Specs.tsx`, `Graph.tsx`; the controls in `Controls.tsx`; shared bits in `kit.tsx`, types and the live stream in `api.ts`. Parts come from two shadcn registries, neither hand-edited: Knowns UI (`ui/src/components/ui/knowns`) and Arc UI (`ui/src/components/arc`). `ui/AGENTS.md` covers both |

- State is never in this folder: it lives in `~/.agent-team` (or
  `AGENT_TEAM_HOME`), one folder per project, one per agent; a project
  also has `graphs/` (work graphs), `specs/` (where each OpenSpec change
  is on the board; the changes themselves are files in the project's own
  `openspec/` folder), `artifacts/` (designs and documents handed to
  agents), `owner/` (what the owner did on the dashboard, for the lead's
  inbox), `rules/` (group rules), `policy.json` and `requests/` (the
  owner's ceiling and what waits for the owner) and `worktrees/`.
- Guardrails have three layers, and a change must keep them apart: rules
  are text for the agent (`rules_text`), limits are checked by the tool
  (`path_breach`, `command_breach`, the scope check at the end of
  `run_turn`), policy binds the lead (`policy_refusal`, requests). A limit
  must never rest on the agent's word alone, and nothing an agent or the
  lead can call may change the policy or decide a request without the
  owner (`ACTING == "owner"`, or the explicit `--owner` flag).
- Every lead command that is useful to an agent or to a lead AI is also an
  MCP tool: add new ones to `mcp_tools()` beside the command. A tool call
  runs the command and returns what it printed, so commands must print
  their result and fail with `die`.
- After changing `ui/src`, run `npm run build` in `ui/`; `team serve`
  serves `ui/dist`. `npm run dev` proxies `/api` to a running `team serve`.
- Keep `team.py` dependency-free and working on Windows, macOS and Linux.
- Check a change with a real agent in a throwaway project, and with
  `AGENT_TEAM_HOME` pointing at a scratch folder so live projects are not
  touched: `team project add sandbox --root <empty dir>`, then
  `team -p sandbox spawn ...`. Try each backend you touched.
- The dashboard reads through `GET /api/...` and acts through one endpoint,
  `POST /api/act`, which only carries out the fixed list of actions in
  `owner_act()`. Keep it that way: a new control is a new action there,
  never a second writing endpoint and never a generic "run this command".
  Every action must tell the lead (`emit_owner` or `tell_lead`) and wake
  the agent it concerns. `H.trusted()` refuses requests that do not come
  from the dashboard's own page; artifact files are served with a
  `sandbox` policy so a page somebody designed cannot use the controls.
  Do not loosen either, and do not let the dashboard grant
  `danger-full-access` or network access.
