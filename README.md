# agent-team

Run a team of AI coding agents (OpenAI Codex, Claude Code and Google
Antigravity) from one lead session, for any project, and watch them work.

- **Named, persistent agents.** Each agent is a thread that is resumed
  for every new message, plus a memory file that survives a fresh thread.
- **Two-way.** The lead briefs agents; agents ask questions, send notes
  and report. The lead is woken when something arrives.
- **Visible.** A local dashboard shows every agent's status, task,
  prompts, thinking, commands, edits, questions and memory, live.
- **Context, pictures, model switching.** Hand a new agent files, another
  agent's report or images with its brief; move a running thread to
  another model without losing it.
- **Agents talk to each other.** `team tell` sends a teammate a message
  and wakes it; both chats and the lead's inbox show it.
- **Live.** The dashboard is pushed every change as it happens: text as
  it arrives, a timer on every running command, pictures in the chat.
  Every project and agent chat has its own link (`/p/<project>/<agent>`).
- **Specs on a board.** The project's [OpenSpec](https://github.com/Fission-AI/OpenSpec)
  changes move live across backlog, in progress, in review, in QA and
  done, as agents tick their tasks; each opens with its proposal, tasks,
  requirements and scenarios.
- **Work graphs.** Plan tasks with dependencies as a DAG. Autopilot
  briefs each task's agent the moment what it waits for is done, and a
  finished turn moves it on. The graph is drawn live, coloured by state.
- **Controls.** From the dashboard the owner answers questions, writes to
  an agent or to the lead, starts and stops agents, drags a change to
  another column, gives it to an agent, and accepts or sends back graph
  tasks. Each action wakes the agent it concerns and lands in the lead's
  inbox.
- **Guardrails.** Rules per project, group and agent, handed over again
  when they change. Limits the tool checks: where an agent may write, what
  it must not run, its token budget and turn count; every turn is compared
  with what really changed on disk. A policy sets how far the lead may go;
  anything beyond it waits for the owner's approval on the dashboard.
- **Artifacts.** Hand an agent a design board, a prototype or a document
  (`--artifact`): it gets the files, the notes as text, and a picture of
  the page. Claude artifacts are saved to a folder by the lead first.
- **MCP tools.** `team mcp` serves every command as a tool. Agents get it
  by themselves; a lead adds it once (`team mcp config`).
- **Built for many agents.** Groups, broadcast, a git worktree per agent,
  a cap on concurrent turns, a token budget, turn timeouts, and an
  overview page with the whole fleet on one time axis.
- **Project-agnostic.** Register any folder as a project; each project
  has its own agents and its own standing rules.

## Requirements

Python 3.9+ (standard library only); at least one of the `codex`,
`claude` and `agy` (Antigravity) CLIs on PATH; Node 20+ once, to build
the dashboard. The `openspec` CLI is optional: specs work without it,
`team spec archive` and the stricter validation use it.

## Open the dashboard

Double-click **`Agent Team.cmd`** (Windows), or run `python team.py app`
anywhere. It starts the dashboard server in the background if it is not
already running, builds the page the first time, and opens it in your
browser. `python team.py app --stop` stops the server.

## Quick start

```bash
python team.py project add demo --root /path/to/repo
python team.py -p demo spawn builder --role "Builder" "Add a --version flag to cli.py and run the tests."
python team.py -p demo wait                           # prints questions, notes and finished turns
python team.py app                                    # opens http://127.0.0.1:8790 (or a free port from 18790 if 8790 is taken)
```

Plan bigger work as specs and a graph:

```bash
python team.py -p demo spec init
python team.py -p demo spec new add-login --title "Add login" --why "Users cannot sign in." --capability user-auth --task "Build the form"
python team.py -p demo dag new --title "Ship login"
python team.py -p demo dag add api --title "Session API" --agent server-1 --spec add-login
python team.py -p demo dag add ui  --title "Login form" --agent web-1 --backend antigravity --dep api
python team.py -p demo dag start                      # autopilot: briefs agents as tasks become ready
python team.py -p demo status
```

Put this folder on PATH to type `team ...` instead of `python team.py ...`.

`python team.py --help` lists every command. The full guide for a lead
AI is `skills/agent-team/SKILL.md`; install it for your agents with
`python team.py skill install`.

## How it works

`team spawn` and `team send` queue a message and start a small detached
runner for that agent. The runner calls `codex exec --json`,
`claude -p --output-format stream-json` or
`agy --output-format stream-json`, resuming the agent's thread,
records every event, and writes an event for the lead when the turn ends.
Inside its turn the agent has `team ask`, `team note` and `team remember`,
which write to its own folder in `~/.agent-team`; `team wait` and
`team inbox` on the lead's side collect them. The dashboard reads the
same files through a read-only JSON API.

Codex agents run in Codex's own sandbox (`--sandbox`), with the MCP
servers from your Codex config switched off unless you name them.
Claude Code and Antigravity have no OS sandbox here; the mode maps to
their permission systems. Every agent is also given this tool's own MCP
server for its turns.

**`ui_check` (MCP tool, UI builders only).** Codex's Windows sandbox
cannot start Chromium or esbuild (`spawn EPERM`), so an agent marked with
`team set NAME --ui-check on` gets one extra tool that the MCP server
runs outside the sandbox, in the agent's own clone (its `cwd`, which must
be under `C:/Projects/_wt/`). Input: `check` (`screenshots`: `corepack
pnpm exec playwright test` in `apps/admin`, with optional `spec`, a
`*.spec.ts` path under `apps/admin`, `grep`, a title filter, and
`config`, a `playwright.<name>.config.ts` file in `apps/admin`;
`ui_browser`: `corepack pnpm --filter @gsa/ui run test:browser` at the
clone root, with optional `spec` under `packages/ui`; `check_changed`:
`corepack pnpm turbo run check --no-daemon --cache-dir=.turbo`;
`conventions`: `corepack pnpm conventions`). Fixed argv, no shell,
`CI` unset (local runs), the clone's own `tools/bin` first on `PATH` when it exists, one
run per agent, 15-minute limit (process tree killed). It returns the exit
code, the time, the last 150 lines, the log under the agent's `ui-check/`
folder and, for `screenshots` and `ui_browser`, the PNG files the run
created or changed. Other agents do not see the tool. The lead
can run the same check with `team ui-check CHECK --as NAME [--dry-run]`.

Specs are plain OpenSpec files in the project's `openspec/` folder; where
a change is on the board, and the work graphs, are kept with the rest of
the state. The lead and the agents write through the CLI or the MCP
tools, the owner through the dashboard's controls, and the pages follow
within a second.

The server listens on 127.0.0.1 only. Its one writing endpoint accepts
requests from the dashboard's own page and refuses any other site;
artifact pages are shown boxed in, without access to the dashboard.
`team serve --read-only` (or `team app --read-only`) starts it without
controls.

The dashboard is built with [Knowns UI](https://knowns-ui.com) and
[Arc UI](https://uiarc.dev) (their free, MIT components).
