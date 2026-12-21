---
name: agent-team
description: "Lead a team of AI coding agents (OpenAI Codex, Claude Code, Google Antigravity) with the team CLI or its MCP tools. Covers briefing and checking agents, planning work as OpenSpec changes on a board, running work graphs of dependent tasks on autopilot, handing designs and Claude artifacts to agents, and working with the owner through a live dashboard with controls. Use when asked to delegate or orchestrate work across agents, plan or track specs, build or run a task graph, hand a design to an agent, check on agents, answer an agent's question, or open the team dashboard."
---

# agent-team: lead a team of coding agents

You are the **lead**: the one session that plans the work, briefs the
agents, checks what they deliver and reports to the owner. The **owner**
is the person the team works for. **Agents** are named, persistent threads
of Codex, Claude Code or Antigravity; each takes briefs, can ask you
questions, sends notes, and reports when its turn ends.

The tool is one Python file with no dependencies:

```
{{TEAM}}            # this is `team` below; on PATH inside agents' shells
```

Run it as `python "{{TEAM_PY}}" <command>` (or `team <command>` where the
folder is on PATH). `team --help` lists every command; `team skill show`
prints this guide. Every command is also an MCP tool (see "MCP tools").

## The pieces

| Piece | What it is | Commands |
| --- | --- | --- |
| Project | A folder the team works in, with its own agents, rules and state | `team project ...`, `-p ID` |
| Agent | A named thread on one backend, with a role, a folder and permissions | `spawn`, `send`, `answer`, `wait`, `list`, `log`, `stop` |
| Spec change | What to build and why: a proposal, tasks, and requirements with scenarios (OpenSpec files in the project) | `team spec ...` |
| Work graph | Who does what in which order: tasks with dependencies, briefed to agents by autopilot | `team dag ...` |
| Artifact | A design, prototype or document an agent builds from | `team artifact ...`, `--artifact` |
| Guardrails | Rules in words, limits the tool checks, and the owner's ceiling on you | `team rules`, `team limit`, `team policy`, `team requests` |
| Dashboard | Everything live in the browser, with controls for the owner | `team app` |

## Start

```bash
team project add my-project --root /path/to/repo --name "My Project"   # once per project
team project rules my-project      # path of RULES.md: the standing rules every agent is given. Edit it.
team project set my-project --default-model MODEL --default-effort medium --max-running 4
team status                        # one screen: agents, open questions, spec board, graphs, tokens
team app                           # opens the dashboard (http://127.0.0.1:8790, or a free port from 18790)
```

Pick the project with `-p ID` (before the command), the `TEAM_PROJECT`
variable, or by standing inside the project's root. Begin every session
with `team status` and `team inbox`: the team may have moved, and the
owner may have acted, since you last looked.

Every model call resends the agent's whole thread, so a long thread full of
test logs and diffs is where the tokens go. For Codex agents,
`team project set ID --codex-tool-output-tokens 5000 --codex-compact-tokens 160000`
keeps at most that much of each tool output and compacts the thread once it
reaches that size (0 goes back to Codex's defaults). It applies from each
agent's next turn.

`team project set ID --agent-env KEY=VALUE` (repeatable; `KEY=` removes it)
sets a variable for every agent's turns. Use it to keep tool output small
without relying on each agent: `RIPGREP_CONFIG_PATH` pointing at a ripgrep
config with `--max-columns=400 --max-columns-preview` (every match is still
listed), `NO_COLOR=1` (no colour codes in captured output), `DOTNET_NOLOGO=1`.

## Choose how to run the work

| The request | Do this |
| --- | --- |
| One contained task ("fix this", "review that") | Brief one agent and run the loop below |
| A feature whose behaviour should be written down and checked | Write a **spec change**, let agents tick its tasks, take it through review and QA, archive it |
| Several tasks, some in parallel, some waiting on others | Build a **work graph** and start its autopilot; you check each task as it comes to review |
| A feature that is both | A spec change for the what, a work graph for the who and when: `team dag new --from-spec CHANGE`, or tasks with `--spec CHANGE` |
| "Build this design" (a board, a prototype, a Claude artifact) | Add it as an **artifact** and hand it over with the brief or the graph task |
| Many agents | Groups, a worktree per writing agent, a turn cap, a token budget ("Running a large team") |
| An agent that must stay inside a boundary | Rules for it alone, and limits the tool checks ("Guardrails") |

## The loop

1. **Brief.** Write the brief to a file and spawn the agent:

   ```bash
   team spawn server-1 --role "Server builder" --model MODEL --effort high --worktree --file brief.md
   ```

   A good brief has: the goal in two sentences; the files to start from;
   what is out of scope; what done looks like, as a check the agent can
   run; when to stop and ask. Point at files instead of pasting them.

2. **Wait without blocking yourself.** Run `team wait` as a *background*
   command. It exits, printing what arrived, as soon as an agent asks a
   question, sends a note, finishes or fails a turn, moves a spec or a
   graph task, or the owner does something on the dashboard. That exit is
   how you are woken. Start it again after you have handled what it
   printed. (`team inbox` prints the same without waiting;
   `team inbox --peek` leaves it unread.)

3. **Handle what arrived.**
   - A question: `team answer server-1 Q2 "..."`. The agent may still be
     working and can receive the answer in its next team command or tool
     result. Use `team answer server-1 Q2 "..." --later` or
     `team_answer` with `later: true` to record an answer without starting
     a turn. It will also ride along with the next message that starts a turn.
     If the question ID is closed or unknown, the command lists the agent's
     open question IDs. Answers to questions about a current graph task
     also appear in its history in `team dag show NODE` and `dag_show`.
   - A finished turn: the report is printed. **A report is not proof.**
     Run the check it names, read the diff, open the output. Then
     `team send server-1 "next piece, or the fix list"` (same thread, full
     memory), or leave the agent idle.
   - A failed turn: `team log server-1` shows what happened. `team send`
     retries in the same thread; `team reset` first for a clean one.
   - Something signed `owner`: see "The owner and the dashboard".

4. **Look when you need detail.** `team status`, `team list`,
   `team log NAME [--turn N] [--all] [--verbose]`, `team last NAME`.

## A feature from idea to done

The whole path once, for "add login", with two builders and a reviewer:

```bash
# 1. What: a spec change. The proposal and tasks now; an agent writes the requirements.
team spec init                                   # once per project
team spec new add-login --title "Add login" --why "Users cannot sign in." \
     --what "A login form" --what "Session cookies" --capability user-auth \
     --task "Session API" --task "Login form" --task "End-to-end test"
team spawn analyst --sandbox workspace-write --role "Spec writer" \
     "Write the requirement deltas of the OpenSpec change add-login (team spec show add-login tells you what is missing). Then run: team spec validate add-login"
team wait                                        # then read it: team spec show add-login

# 2. Who and when: a work graph whose tasks implement the change. The form has a design to build from.
team artifact add designs/login-board --name login-board --note "The notes on the board are requirements."
team dag new -g login --title "Ship login"
team dag add api -g login --title "Session API" --agent server-1 --backend codex --worktree \
     --spec add-login --desc "Build the session endpoints in server/. Done: the tests in server/tests pass."
team dag add form -g login --title "Login form" --agent web-1 --backend antigravity --worktree \
     --spec add-login --artifact login-board --desc "Build the form from the design. Done: it matches the board."
team dag add e2e -g login --title "End-to-end test" --dep api --dep form --agent tester --backend claude \
     --sandbox read-only --desc "Walk the flow and report what breaks. Change nothing."
team dag start -g login                          # api and form are briefed now, in parallel

# 3. Check each task as it comes to review (team wait tells you).
team dag show -g login
team last server-1                               # its report; then run its check yourself
team dag done api -g login                       # accepted: e2e starts once form is accepted too
team dag retry form -g login --note "The error state is missing"   # sent back: web-1 is briefed again

# 4. Close the change.
team spec stage add-login in_qa --note "Graph done; test pass next"
team spec stage add-login done
team spec archive add-login                      # merges its requirements into openspec/specs
```

Tell the owner where to watch: `/p/<project>/-/specs` and
`/p/<project>/-/graph/login`.

## Handing things to an agent

A new agent knows nothing you have not given it. `spawn` and `send` take:

| Option | What the agent receives |
| --- | --- |
| `--file BRIEF.md`, or the text | The message |
| `--context FILE` (repeatable) | The file's text as background, above the message |
| `--context-from AGENT[:N]` (repeatable) | Another agent's last report, or its last N |
| `--image FILE` (repeatable) | A picture. Codex receives it attached; the others are told the path |
| `--artifact ID_OR_PATH` (repeatable) | A design, prototype or document: see below |

### Artifacts: designs, prototypes, documents

An artifact is a folder of files an agent builds from. The project keeps
one copy; any number of agents and graph tasks can be handed it.

```bash
team artifact add path/to/folder-or-file --name pricing-board \
     --note "Build exactly this page. The yellow notes are requirements."
team send web-1 --artifact pricing-board "Build pricing.html from the artifact."
team dag add pricing --title "Build the pricing page" --agent web-1 --artifact pricing-board
team artifact list                               # also: show ID, rm ID
```

With the message the agent gets: the folder's path, which file to open
first, the text found in the files (headings, notes, labels, also from
the page's JSON data), and a picture of the page as a browser draws it
(needs Chrome, Chromium or Edge on the machine; `TEAM_BROWSER` names
another). `--artifact` also takes a path and adds it on the way. Adding
the same name again replaces the copy; agents are handed the current one.

**A Claude artifact** (one you published, or a claude.ai artifact link the
owner gives you, such as a design board with notes) lives behind the
owner's sign-in, so agents cannot open the link. Save it to disk first:

1. With your Artifact tool, list its files (`action: "list"`,
   `scope: "files"`, its `url`), then read them (`action: "read"`, the
   `url`, and `paths` with every file listed, `index.html` included). The
   result names the folder they were saved in.
2. `team artifact add THAT_FOLDER --name ID --note "what to build from it, what to ignore"`.
3. Hand it over with `--artifact ID`, and say in the brief what done looks
   like: which page or component, where it goes, which notes are binding.

If you wrote the page yourself and still have the file, pass that file.
Check the result against the artifact yourself: ask the agent to put a
screenshot path in its report (pictures in an agent's folders show in its
chat).

## How an agent runs

| Option | Meaning |
| --- | --- |
| `--backend codex` (default) | `codex exec`, resumed with `codex exec resume`. A real OS sandbox |
| `--backend claude` | Headless Claude Code (`claude -p`, resumed with `--resume`). No OS sandbox: the mode maps to its permission system |
| `--backend antigravity` | Headless Antigravity CLI (`agy`, resumed with `--conversation`). `agy models` lists its models; an id such as `gemini-4-neon-high` already carries the thinking level. No OS sandbox: the mode maps to its permission rules, and anything not allowed **ends the turn**, because a headless run cannot ask |
| `--sandbox read-only` | Reviewers and researchers. No file writes. On Antigravity the shell runs only commands that look (`ls`, `cat`, `grep`, `git status` ...) and `team` |
| `--sandbox workspace-write` (default) | May write in its folder, its state folder and `--add-dir` folders. Codex also blocks `.git`, so the agent cannot commit: you review and commit. Under Claude and Antigravity this is accept-edits plus any shell command |
| `--sandbox danger-full-access` | No limits. Needed for editors, device builds, GUI tools. Ask the owner first |
| `--network` | Network inside the Codex sandbox (off by default) |
| `--mcp NAME` | Keep one MCP server from the owner's Codex config (Antigravity: from its `mcp_config.json`). All are off by default, because they may reach production systems. Add one later with `team set NAME --mcp NAME`. To allow only some of a server's tools, for example read-only GitLab, add `team set NAME --mcp-tool SERVER/TOOL` once per tool (`--no-mcp-tools` clears the list): Codex gets them as the server's `enabled_tools`, and Antigravity as one permission rule per tool, so a headless run refuses every other tool |
| `--model`, `--effort` | Fit the model to the task: the strongest only for hard work, a cheaper one for routine and bulk work. Never leave it to the CLI's own default. Project defaults: `team project set ID --default-model M --default-claude-model M --default-antigravity-model M --default-effort E` |
| `--worktree [BRANCH]` | Its own git worktree of the project (branch `team/NAME` unless named), outside the repository |
| `--cwd DIR`, `--add-dir DIR` | Another working folder; extra writable folders |
| `--read-dir DIR` | A folder the agent may read but not write. Antigravity needs it for anything outside its workspace, because a headless run refuses those reads. Change later with `team set NAME --read-dir DIR` or `--no-read-dirs` |
| `--group NAME` | A label for a squad or a feature |
| `--turn-timeout MIN` | Stops a turn of this agent that runs longer |

- `team model NAME MODEL [--effort E]` moves a thread to another model; it
  keeps its thread and memory. `team set NAME ...` changes sandbox,
  folder, role, group or network the same way. Both apply from the next turn.
- `team project set ID --backends codex,claude,antigravity` says which
  backends a project may use.
- **Pausing a team.** Put `hold-runners.json` in the project's state folder
  (`{"reason": "...", "allow": ["agent"]}`). Messages still queue, but start
  nobody except the agents in `allow` and those the owner acts on from the
  dashboard. Turns already running finish. Delete the file to resume.
- **Memory.** Every `send` and `answer` resumes the same thread. Durable
  facts go in the agent's memory file (`team remember` by the agent,
  `team memory NAME --add "..."` by you), which a new thread is given.
  Long threads cost more each turn: for a new piece of work,
  `team reset NAME` (keeps the memory file), then `team send`.
  Work-graph tasks do this by themselves: a turn for a different graph task
  starts a fresh thread (the old one goes to `past_threads`). The same
  task, its fix rounds (`TASK-r2`, or a task titled "Fix the gate
  conditions on TASK") and messages that name no task keep the thread. So
  put everything a task needs in its brief, not in an earlier conversation.
  A task briefed again carries the open conditions (`VERDICT: conditions`)
  of the tasks that depend on it, so a fix round starts with the findings.
- **Agents talk to each other** with `team tell NAME "..."`, which wakes
  the teammate. You see it in your inbox, but it does not wake you. Say in
  the brief who an agent may need. Each agent may send 30 such messages an hour.
- Inside a turn an agent has `team ask`, `note`, `remember`, `tell`,
  `agents`, `whoami`, and the agent actions for `spec`, `dag` and
  `artifact`. It can read its own transcripts, last report and memory.
  `team inbox` and `team status` belong to the lead. It ends each turn with a report under
  fixed headings: Done, Changed files, How to see or check it, Not
  finished or not verified, Questions and decisions.

## Guardrails

Three layers. You write the first two; the third binds you.

**Rules are words.** Every agent is given the project's rules (`RULES.md`,
`team project rules`), the rules of its group, and its own. Use them for
conventions and scope: how to work, what to leave alone, who to ask.

```bash
team rules web-1 --add "Do not add dependencies without asking."
team rules --group web --add "Never edit files under server/."
team rules web-1                                # everything it works under, limits included
team spawn web-2 --rule "Ask before touching the router." --rules extra-rules.md --file brief.md
```

A rule you change reaches each agent it concerns with its next message,
also in a thread that is already running. It does not wake an idle agent.

**Limits are checked by the tool.** Use them for what must hold even if
the agent ignores its instructions.

```bash
team limit web-1 --allow-path src/web --allow-path docs   # it may change files only there
team limit web-1 --deny-path src/web/vendor              # and never this
team limit web-1 --deny-command "git push" --deny-command "npm publish" --on-breach stop
team limit web-1 --token-budget 2000000 --max-turns 20    # 0 lifts either
team limit web-1                                          # show; --clear starts over
```

The same options work on `team spawn`. What each one does:

| Limit | How it is held |
| --- | --- |
| `--deny-path`, `--deny-command` | Refused by the CLI itself on Claude Code and Antigravity. Codex has no such rule: there it is checked, not prevented |
| `--allow-path` | No CLI can enforce "only here" on its own. Give a Codex agent a narrow folder (`--cwd`, `--worktree`) when it must be prevented |
| every path limit | **After each turn the tool compares what changed on disk** in the agent's folder with its limits, whatever its report says |
| literal `undefined` in a write path | Always flagged as a breach. When Codex reports the edit during the turn, `--on-breach stop` stops the turn |
| `--deny-command` | Every command of a turn is read from its stream as it starts. `--on-breach stop` ends the turn at the first one; the default reports it |
| `--token-budget`, `--max-turns` | A turn does not start once it is used up |

For a `--deny-command "git push"` limit, the runner checks the executable and
subcommand, including inside PowerShell and cmd wrappers. Search patterns
and other arguments that mention the command are treated as text.

A tripped limit (done, or tried and blocked) is a `GUARDRAIL` line in your
inbox, wakes your `team wait`, shows on the agent's chat and the Overview
page, and sends its graph task to review even in an auto-accept graph.
Read what happened (`team log NAME`), undo what should not stand, and
tighten the brief, the rule or the folder. The check sees the agent's own
folder; two agents sharing one checkout can be blamed for each other's
files, which is one more reason for a worktree each. Each turn's record
also lists the files it really changed, next to what its report claims.

**Policy is the owner's ceiling on you**: the widest permissions you may
give, whether agents get network, which models, how many agents.
`team policy` shows it. When you ask for more (`spawn` or `set` beyond
it), the command fails and is **filed as a request**; the owner approves
or refuses it on the dashboard, and `REQUEST R3 approved` or `refused`
arrives in your inbox. An approved request is carried out by itself: do
not run the command again. Never change the policy or decide a request
yourself; `--owner` on those commands is for when the owner tells you the
exact change to make. `team requests` lists what is waiting.

## Specs: what to build (OpenSpec)

The project's `openspec/` folder holds **specs** (what the system does, as
requirements with scenarios) and **changes** (a proposal, tasks, and the
requirements it adds, changes or removes). They are standard OpenSpec
files; any OpenSpec tool can read and write them. The board on top puts
every change in one of: backlog, in progress, in review, in QA, done.

```bash
team spec list                                  # the board, and the specs
team spec show add-login                        # proposal, tasks with ids, requirement deltas
team spec new ID --title T --why TEXT [--what TEXT]... [--capability CAP]... [--task TEXT]... [--assign AGENT]
team spec validate [ID]                         # format check (also runs `openspec validate` if installed)
team spec assign ID AGENT                       # who has it ("-" for nobody); agents can `team spec claim ID`
team spec task ID 1.2 [--undo]                  # tick a task
team spec stage ID backlog|in_progress|in_review|in_qa|done|auto [--note TEXT]
team spec update ID --why "Revised reason" --task "First task" --task "Second task"
team spec archive ID [--force]                  # lead or owner merges and archives (needs the openspec CLI)
team spec retire ID --note "Superseded by another change"
```

- A change's stage **follows its tasks** until somebody places it by hand:
  nothing ticked is backlog, some is in progress, all is in review. In QA
  and done are set by hand; `auto` hands it back to the tasks. Archiving
  is what really finishes a change.
- You are told when a change reaches review. Review means: read the diff
  against the requirements and scenarios, not against the report.
- A change marked **draft** is missing planning files: a proposal with Why
  and What Changes, tasks, and at least one requirement delta
  (`specs/<capability>/spec.md` with `## ADDED Requirements`,
  `### Requirement:` using SHALL or MUST, and `#### Scenario:` with WHEN
  and THEN). `team spec validate` says what is missing.
- The `spec_create` MCP tool takes requirements and scenarios as data, so
  a whole valid change can be created in one call.
- Use `spec_update` with the same fields as `spec_create` to amend an open
  change. Supply only the proposal fields and capability deltas you want
  to replace. For each capability in `requirements`, send its complete
  delta. The CLI accepts the same requirement objects as a JSON array
  via `--requirements FILE` on `new` or `update`. When changing tasks,
  supply the whole list. The update keeps the stage, assignee and ticks
  for tasks with the same text. Run `team spec validate ID` to check the
  result.
- Ask the lead to archive or retire a change. Only the lead and owner
  can do either. Retiring removes the change from the board and keeps
  its files under `openspec/retired/` without merging the requirements.
- The board shows who is on each change: the agent that has it, agents
  with graph tasks for it, agents that ticked its tasks, and who is
  working on it this minute.
- The board reads the project root's `openspec/`. An agent in its own
  worktree should use the `team spec` commands rather than edit its copy.

## Work graphs: who does what, in which order

A work graph is a DAG of tasks. Each task names what must be done first,
the agent that does it and, optionally, the change it implements and the
artifacts it needs. The default graph is `main`; `-g ID` names another.

```bash
team dag new [-g ID] --title T [--auto-accept] [--accept harness] [--file graph.json | --from-spec CHANGE]
team dag add NODE --title T [--desc TEXT | --file BRIEF.md] [--dep NODE]... [--agent NAME] [--spec CHANGE] [--exclusive]
             [--artifact ID]... [--retries N] [--backend B --model M --effort E --sandbox S --role R --worktree]
team dag link FROM TO | unlink FROM TO | rm NODE
team dag show [-g ID] [--summary | --all]
team dag show NODE [-g ID] | team dag list | team dag next
team dag start | pause                          # autopilot
team dag done NODE | retry NODE [--note TEXT] | skip NODE
team dag set NODE [--status S] [--agent NAME] [--note TEXT] [--result TEXT] [--exclusive | --no-exclusive]
team dag set --accept harness|manual [-g ID]
```

- **Autopilot** briefs each task that is ready (everything it depends on
  is done) to its agent, with the reports of the tasks before it as
  context. By default it creates missing agents from the task's run options.
  Use `team project set ID --autopilot-creates-agents off` to let the lead
  stage the rollout and configure the agents' limits with `team spawn`.
  A task with a missing agent stays ready and is briefed once the lead
  spawns the agent. The lead can also set this through `team_project_scheduling`.
- Use `team dag link DEP TASK` to add a dependency to an existing task.
  The `--dep` option is for `dag add`.
- Assign a task to `lead` for work the lead handles. When dependencies clear,
  the task appears once in the lead's inbox. Close it with
  `team dag set NODE --status done --result "..."`.
- Add `--exclusive` on `team dag add` or set `exclusive: true` through MCP
  or graph JSON. A ready exclusive task takes priority once its assigned
  agent is free, switched on, and clear of any turn-slot wait. Autopilot
  lets running writers finish and holds new writers until the exclusive
  task finishes. Read-only tasks can run alongside it.
- **A finished turn moves the task on**: to `review`, where you check it
  and `team dag done NODE` it, which starts what it unblocks; or
  `team dag retry NODE --note "what is wrong"`, which briefs its agent
  again with your note. A graph created with `--auto-accept` skips the
  check. A failed turn makes the task `failed` (after `--retries N`).
- Use `--accept harness` or `accept: "harness"` in graph JSON or
  `dag_create` for the harness review loop. Use `dag_set_accept` or
  `team dag set --accept harness` on an existing graph. Harness mode
  accepts the prescribed READY, VERDICT and FACTS blocks at turn end.
  The build's assigned agent reports READY with the full HEAD. Link each
  review directly to its build task. If a review has several assigned
  dependencies, a single dependency with a valid READY identifies the
  build. Reviewers must name their gate, package and current build HEAD.
  The block may follow narration or sit in a code fence; the last complete
  block in the report counts. A missing or invalid block waits for the lead.
  A first READY that claims another task’s package or branch waits in review unless the task names the package, branch, or owning task.
  `team dag reaccept -g GRAPH [NODE...]` (MCP `dag_reaccept`, lead only) runs the
  same acceptance again on tasks waiting in review, for example after an
  agent fixed its block or the tool's parser changed: conditions send the
  build back, approvals move the merge on, anything still invalid stays. Set the mode to
  `manual` to restore the graph's `auto_accept` behavior.
- `team dag show NODE --json` returns the full saved task result.
- On conditions, the builder receives the full verdict and reports a new
  READY from the same branch. Each gate with a prior verdict reviews the
  changes since its own previous HEAD. The merge can move forward when
  both gates approve the new HEAD. A second round of conditions or any
  return blocks the package for the lead. `dag show` and the graph task
  details show the round and latest gate verdicts.
- States: waiting, ready, running, review, done, failed, blocked, skipped.
  Agents report `blocked` themselves with a note; `skip` leaves a task out
  and lets its dependents start.
- Above 150 tasks, `team dag show -g ID` shows state counts by area and spec
  change. Use `--summary` on a graph of any size or `--all` to list each task.
  `dag_show` takes the corresponding `summary` and `all` options. Pass a
  task ID to read its brief, result and history.
- A whole graph in one go: `team dag new --file graph.json` with
  `{"title", "auto_accept", "nodes": [{"id", "title", "description",
  "deps", "agent", "backend", "model", "sandbox", "role", "spec",
  "artifacts", "retries", "exclusive"}]}`, or the `dag_create` MCP tool with the same
  shape. Cycles are refused.
- Write each task's description as a brief: it is all its agent gets,
  besides the results of the tasks before it.
- Keep graphs small enough to check: accept tasks as they arrive rather
  than letting a queue of unchecked work build up, and use
  `--auto-accept` only for work a later task verifies.

## The owner and the dashboard

Agent Chat and Terminal start with the latest messages. Scroll to the top
to load earlier messages. In Chat, expand the tool group and the individual
call to find **Show all output** for a truncated result.

`team app` opens the dashboard, starting its server in the background if
needed (`team serve` runs it in the foreground; `--read-only` removes the
controls). It uses port 8790; when Windows has reserved that port or another
program holds it, it picks the first free port from 18790 and prints the
address, and later `team app` calls find the running server again. It is live. Every page has its own address; give the owner the
links:

| Page | Address | Shows |
| --- | --- | --- |
| Overview | `/p/<project>/-/overview` | The fleet, every agent's turns on one time axis, tokens per hour, open questions, spec and graph progress |
| Agents | `/p/<project>/<agent>` | An agent's chat: messages, narration, commands with output, questions, reports, pictures, artifacts handed over; its prompts, memory and a terminal view |
| Specs | `/p/<project>/-/specs` | The board of changes by stage, with who is on each; a change opens with its tasks, requirements, scenarios and history |
| Graph | `/p/<project>/-/graph/<graph>` | Progress and dependencies by area on large graphs, with drill-down to changes and tasks |

Graph opens on task cards through 150 tasks. Above that, click an area,
then a spec change, to see its tasks. The area's name comes from the first
segment of the spec change ID. Tasks without a spec are under **No spec
change**. Follow a dependency stub to its task, and use the breadcrumbs
to go back up. Select a task to read its brief, result and history. Use
**Show its chain** to see dependencies and dependents within two steps,
and **Widen chain** to expand the view.
Area views wrap long dependency columns into compact columns of changes.
Each graph level opens at the top left at 100%. Scroll to see more or
click **Fit** to zoom out, with a 70% minimum.

**Now** groups running, ready and blocked tasks by state with the newest
changes first and a separate list of tasks ready for the lead. **Table**
shows the same tasks and filters as the graph in a scrollable table.
Filter by state, agent, change, or text in the task ID or title. Copy the
page address to share your filters and current view.

**The owner acts there too.** Everything the owner does is in your inbox,
signed `owner`, and ends your `team wait` like any other news:

| The owner | What happens |
| --- | --- |
| writes **Tell the lead** | `NOTE FROM THE OWNER` in your inbox. Treat it as an instruction |
| answers an agent's question | The agent is resumed with the answer; you are told what was answered |
| writes to an agent | The agent gets it as a message from the owner and wakes; you are told |
| starts an agent, stops a turn | Done at once; you are told |
| moves a change on the board | The stage is set; moving it to In progress wakes the agent that has it |
| gives a change to an agent | That agent is briefed to read the change and work through its tasks |
| ticks a task | As `team spec task` |
| adds a rule for an agent or a group | It reaches each agent with its next message; you are told |
| sets the policy, approves or refuses a request | An approved request is carried out at once; you are told either way |
| accepts, skips or sends back a graph task | As `team dag done / skip / retry`; a task sent back is briefed to its agent again at once, with the owner's note |
| starts a task, or the autopilot | The task's agent is briefed |

Agents are told that a message from the owner outranks yours. After the
owner has acted, read the inbox before you send the next brief: do not
undo it, and do not answer a question the owner already answered. The
dashboard cannot grant `danger-full-access` or network access; those stay
with you and the owner's word.

## MCP tools

`team mcp` is an MCP server (stdio) with the same commands as tools.

- **You, the lead**: add it to your own CLI once; `team mcp config` prints
  the command for Claude Code, Codex and Antigravity. Then everything here
  is a tool call: `team_status`, `team_project_scheduling`, `team_spawn`, `team_send`, `team_answer`,
  `team_wait`, `team_inbox`, `team_last`, `team_log`, `team_stop`,
  `team_broadcast`, `spec_list`, `spec_show`, `spec_create`, `spec_update`,
  `spec_task`, `spec_stage`, `spec_assign`, `spec_validate`, `spec_archive`, `spec_retire`,
  `dag_create`, `dag_add_node`, `dag_update_node`, `dag_link`, `dag_show`,
  `dag_start`, `dag_pause`, `artifact_add`, `artifact_list`,
  `artifact_show`, `team_rules`, `team_limits`, `team_policy`,
  `team_requests`, and `team_guide` (this guide). `team_spawn` takes rules
  and limits too. Pass `project` when you
  lead more than one. `team_wait` returns after at most 280 seconds; call
  it again.
- **Agents get it by themselves** on every backend, as the server `team`,
  with the agent's tools (`team_ask`, `team_note`, `team_tell`,
  `spec_show`, `spec_update`, `spec_task`, `dag_show`, `dag_update_node` ...). An agent
  whose CLI does not list them (some Claude Code builds do not load MCP
  tools in headless mode) uses the shell commands; both do the same.
  Use `team_ask` with `wait_seconds` (up to 120), or `team ask --wait 120`,
  when the rest of the turn depends on the answer. Otherwise carry on and
  look for the answer in a later team result.
- **UI builders on Codex** cannot start Chromium or esbuild inside Codex's
  Windows sandbox. `team set NAME --ui-check on` gives such an agent the
  `ui_check` tool (`check`: `screenshots` with optional `spec`, `grep` and
  `config`, `ui_browser` with optional `spec`, `check_changed` (only the
  packages changed since origin/main and their dependents; the lane runs
  the full check), `conventions`), run outside the sandbox in its own clone,
  `C:/Projects/_wt/<agent name>`; it returns the output tail, the log and
  the new screenshots. `team ui-check CHECK --as NAME --dry-run` shows the
  command it would run.

## Running a large team

- Group agents (`--group`), read `team status` instead of every inbox
  line, message many at once with `team broadcast [--group G] "..."`.
- Give every writing agent `--worktree`, so no two edit the same checkout.
  You merge the branches (`team/NAME`) after you have checked them.
- Let a work graph carry the order and the hand-overs instead of your
  memory; one graph per feature keeps each small.
- Raise `max_running` only as far as you can check the results.
- Set group turn caps with `team project set ID --group-cap build=3 --group-cap review=4`.
  Runners wait for both a project slot and a group slot. `team status`
  shows running counts against each cap. Use `--group-cap NAME=0` to hold a group (no new turn starts, for example while an exclusive lane runs) and `--group-cap NAME=off` to remove a cap.
- Cap the spend and the hangs: `team project set ID --token-budget N`
  stops new turns once the project has used N tokens (0 lifts it);
  `--turn-timeout MIN` stops a turn that runs too long.
- Use cheap models for bulk and routine tasks, a strong one for the hard
  ones and for the reviewer.

## When something goes wrong

### Logs

Use `team logs server -n 30`, `team logs runner -n 30`, or
`team logs dag -n 30`. Add `-f` to follow new entries. The MCP tool
`team_logs` can follow for five seconds. The server log is under
`AGENT_TEAM_HOME/logs/`. Runner and scheduler logs are under the
project's `logs/` folder. Each keeps three rotated files. Set
`TEAM_LOG_LEVEL=DEBUG` before starting the tool for more detail.

The scheduler records why ready tasks are waiting. If a runner disappears,
the next scheduling pass checks for a completed turn before retrying the task.
An agent can submit a result for its own running or self-blocked task
during a later turn, including a turn started by an answer.

After two minutes without a command or tool starting or finishing, a reasoning
item, a non-blank message, or a token usage change, `team list` and
`team status` show how long the running turn has been quiet. Check
`team log NAME`, then use `team stop NAME` and resend if the turn has stalled,
or run `team reset NAME` before resending if the thread has grown very large.

| What you see | What to do |
| --- | --- |
| `TURN n FAILED` | `team log NAME`. Fix the cause (a missing file, a wrong model id, a permission), then `team send NAME "..."`; `team reset NAME` first if the thread is confused |
| An Antigravity turn "stopped: its permissions do not allow" | It tried something its sandbox forbids. If it was reading a folder outside its workspace, `team set NAME --read-dir DIR`. Otherwise tell it what to avoid, or `team set NAME --sandbox workspace-write` |
| `GUARDRAIL` in the inbox: an agent tripped a limit | `team log NAME`. If something changed that should not have, undo it or have it undone; then tighten the rule, the limit or the folder. Do not accept its task until you have looked |
| "has used its token budget" or "has had its N turns" | Decide whether it has earned more: `team limit NAME --token-budget N` (or `--max-turns N`), then `team send` |
| "the owner's policy does not allow ..." | It is filed as a request. Wait for the owner's decision in the inbox; do not retry it another way |
| A graph task `failed` | Read its error (`team dag show NODE`), fix the cause, `team dag retry NODE --note "..."` |
| A graph task `blocked` | The agent says why in the note. Answer it, change the task, or give it to another agent (`team dag set NODE --agent NAME`), then `retry` |
| A task marked running whose agent is gone ("Agent gone" on the graph) | Its turn died. `team dag retry NODE` briefs it again |
| `message pending (no runner)` in `team list` | The agent's process ended with a message unread. Any `team send NAME "carry on"` starts it again |
| `waiting for a <group> slot` in `team list` | Its runner is alive but held: the group's cap (`--group-cap NAME=N`, 0 holds it) or the project's turn limit is full, or an exclusive task runs. It starts by itself when a slot frees; nothing is working meanwhile, so the dashboard shows it as pending, not with a spinner |
| A question nobody answered | `team status` lists them. An agent with an open question is not working on the part that depends on it |
| "The project's token budget is used up" | Ask the owner, then `team project set ID --token-budget N` |
| A turn that runs for ever | `team stop NAME`; set `--turn-timeout` |
| Two agents changed the same files | Stop one, give each its own worktree, and decide which change stands |
| A change sits in the wrong column | `team spec stage ID STAGE`, or `auto` to follow its tasks again |
| `spec archive` refuses | It names what is open: unticked tasks, missing requirements. Finish them (`team spec validate ID`), or pass `--force` when the owner wants it closed as it is. The openspec CLI must be installed |

## Rules for the lead

- One agent, one job, one folder. Do not start more agents than you can
  check.
- A report is a claim. Before a task is done or a change moves to QA, run
  the check yourself, or have a read-only reviewer agent run it and read
  its evidence.
- Spending, production access, pushes and `danger-full-access` are the
  owner's decisions; ask first. Where the owner has set a policy, the tool
  asks for you: let the request run its course.
- Give an agent the narrowest folder, permissions and budget that let it
  do its job. Put what must not happen in a limit, not only in the brief.
- Never put secrets in a brief, an answer, a note, an artifact or the
  rules file.
- Keep the board and the graph true: they are what the owner watches.
- Stop a runaway turn with `team stop NAME`. Retire an agent with
  `team rm NAME` (it is archived, not deleted).

## Good to know

- A plain lead message sent during a turn is delivered at the next team call
  or when the turn ends. Messages carrying graph tasks or attachments follow
  the normal queue. To interrupt, use `team stop NAME`, then `team send`.
- State lives in `~/.agent-team` (or `AGENT_TEAM_HOME`), outside every
  repository: worktrees and branch switches do not touch it.
- Codex reasoning summaries appear only if the model provider returns
  them. Antigravity does not stream its thinking in headless mode.
- An Antigravity agent's shell may start in another folder than its
  working directory; agents are told to change to it first.
- On Windows give long text with `--file` or `-` (stdin); shell quoting
  mangles multi-line arguments.
- `team skill install` puts this guide in the skill folders of Claude
  Code, Codex and Antigravity; `team skill install --dir PROJECT` puts it
  in one project. Run it again after the tool is updated.
