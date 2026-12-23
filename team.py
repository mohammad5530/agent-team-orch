#!/usr/bin/env python3
"""team: run a team of coding agents (Codex, Claude and Antigravity) from one lead.

Works for any project. Each agent is a named, persistent thread. The lead
gives it work, the agent can ask the lead questions and send notes, and it
keeps its memory: the thread is resumed for every new message, and a small
memory file survives when the lead starts a fresh thread for it.

Projects
  team project add ID --root DIR [--name "Title"]   register a project
  team project list
  team project rules [ID]                           path of the project's rules file for agents
  team project set [ID] [--autopilot-creates-agents on|off] [--group-cap NAME=N]...
                   [--codex-tool-output-tokens N] [--codex-compact-tokens N] [--agent-env KEY=VALUE]...
  Pick the project with -p ID, the TEAM_PROJECT variable, or by standing inside its root.

Lead commands
  team spawn NAME --role "..." [--backend codex|claude|antigravity] [--cwd DIR] [--model M]
             [--effort E] [--sandbox MODE] [--network] [--add-dir DIR] [--mcp NAME]
             [--group G] [--worktree [BRANCH]] [--turn-timeout MIN]
             [--context FILE] [--context-from AGENT[:N]] [--image FILE]
             (--file BRIEF.md | TEXT | -)      create an agent and give it its first brief
  team send NAME (--file F | TEXT | -)         next message (queued if a turn is running);
                                               takes --context, --context-from and --image too
  team model NAME MODEL [--effort E]           switch an agent's model; it keeps its thread
  team answer NAME QID (--file F | TEXT | -) [--later]
  team rules NAME|--group G [--add TEXT | --file F | --clear]   rules for one agent or one group
  team limit NAME [--allow-path P] [--deny-path P] [--deny-command C] [--token-budget N]
                  [--max-turns N] [--on-breach flag|stop] [--clear]   what the tool holds it to
  team policy | team requests                  the owner's ceiling, and what waits for the owner
  team broadcast [--group G] (TEXT | --file F) the same message to every agent, or to one group
  team list [--group G]                        every agent and its state
  team status                                  one screen: agents, questions, specs, work graphs, tokens
  team inbox [--peek]                          unread questions, notes and finished turns
  team logs [server|runner|dag] [-n N] [-f]     tail the tool's diagnostic logs
  team wait [--timeout S]                      block until something arrives, print it, exit
  team log NAME [--turn N] [--all] [--verbose] readable transcript
  team last NAME                               the agent's last report
  team stop NAME                               stop the running turn
  team reset NAME                              next message starts a fresh thread (memory file kept)
  team set NAME [--model M] [--effort E] [--sandbox MODE] [--cwd DIR] [--role R] [--network on|off]
  team memory NAME [--add TEXT]                show or add to an agent's memory file
  team rm NAME                                 archive an agent
  team app [--port N] [--stop]                 open the dashboard in the browser (starts the server
                                               in the background if needed; builds the page once; if
                                               8790 cannot be used, picks a free port from 18790 on)
  team serve [--port 8790] [--read-only]       run the dashboard server in this terminal; its controls
                                               (answer, message, move specs and tasks) reach the lead's inbox
  team artifact add PATH [--name ID] [--note T]  a design, prototype or document (file or folder) to hand
                                               to agents with spawn/send/dag add --artifact ID; also list, show, rm
  team mcp                                     MCP server (stdio) with the same commands as tools;
                                               every agent gets it, `team mcp config` wires up a lead
  team skill show                              how a lead AI orchestrates a team with this tool
  team skill install [--dir PROJECT]           make that guide findable by Claude Code and Codex

Specs (OpenSpec, in the project's openspec/ folder; the lead and agents both use these)
  team spec init | list | show ID | validate [ID]
  team spec new|update ID [--title T] [--why TEXT] [--what TEXT]... [--capability CAP]...
                          [--task TEXT]... [--requirements FILE]
  team spec task ID TASK [--undo]              tick a task of a change (the board follows)
  team spec stage ID backlog|in_progress|in_review|in_qa|done|auto [--note TEXT]
  team spec assign ID AGENT | team spec claim ID
  team spec archive ID [--force]               lead or owner merges the requirements and archives the change
  team spec retire ID --note TEXT              lead or owner removes the change from the board without merging

Work graphs (a DAG of tasks with dependencies; -g GRAPH, default "main")
  team dag new [--title T] [--auto-accept] [--accept harness] [--file GRAPH.json | --from-spec CHANGE]
  team dag add NODE --title T [--desc TEXT] [--dep NODE]... [--agent NAME] [--spec CHANGE] [--exclusive]
               [--backend B --model M --effort E --sandbox S --role R --cwd DIR] [--retries N]
  team dag link FROM TO | unlink FROM TO | rm NODE | show [--summary | --all] | list | next
  team dag set NODE [--status S] [--note TEXT] [--result TEXT] [--agent NAME] [--exclusive | --no-exclusive]
  team dag set --accept harness|manual          set the graph's report acceptance mode
  team dag done NODE | retry NODE | skip NODE | claim NODE
  team dag start | pause                       autopilot: brief each task's agent when its
                                               dependencies are done; a finished turn moves it on

Agent commands (run by the agent inside its turn)
  team ask (TEXT | --file F | -) [--wait S]    ask the lead; prints the question id
  team note (TEXT | --file F | -)              progress note or finding
  team remember (TEXT | --file F | -)          save a durable fact to the agent's memory file
  team tell NAME (TEXT | --file F | -)         message a teammate directly; wakes it if idle
  team agents                                  who is on the team
  team whoami

State lives in AGENT_TEAM_HOME (default ~/.agent-team), outside every
repository, so worktrees and branch switches do not affect it.
"""
import argparse
import fnmatch
import json
import logging
import mimetypes
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from functools import lru_cache
from logging.handlers import RotatingFileHandler
from pathlib import Path

VERSION = "1.0"

TOOL_DIR = Path(__file__).resolve().parent
HOME = Path(os.environ.get("AGENT_TEAM_HOME") or (Path.home() / ".agent-team"))
PROJECTS = HOME / "projects"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")
SANDBOXES = ("read-only", "workspace-write", "danger-full-access")
BACKENDS = ("codex", "claude", "antigravity")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
DIRECT_EFFORTS = EFFORTS + ("persistent",)   # Codex's own mode for long work: only for a direct agent, never a team agent
DEFAULT_MAX_RUNNING = 3
QUIET_SECONDS = 120
# The board a spec change moves across, and what a task in a work graph can be.
STAGES = (("backlog", "Backlog"), ("in_progress", "In progress"), ("in_review", "In review"),
          ("in_qa", "In QA"), ("done", "Done"))
STAGE_IDS = tuple(s for s, _ in STAGES)
NODE_STATUS = ("pending", "running", "review", "done", "failed", "blocked", "skipped")
SPEC_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0

PROJECT = None          # current project id
AGENTS = None           # its agents folder
_request = threading.local()
ACTING = None           # "owner" while the dashboard server carries out something its user did
CONTROLS = True         # whether the dashboard may act at all (team serve --read-only turns it off)
RESERVED = ("owner", "lead", "autopilot")      # not agent names: they sign history and events

for _s in (sys.stdout, sys.stderr, sys.stdin):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


# ---------------------------------------------------------------- helpers

class Fail(SystemExit):
    """What `die` raises: an exit code for the command line, the message for callers that catch it."""

    def __init__(self, msg, code=2):
        super().__init__(code)
        self.msg = msg


def die(msg, code=2):
    print(f"team: {msg}", file=sys.stderr)
    raise Fail(msg, code)


def stamp(t=None):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t or time.time()))


def age(t):
    if not t:
        return "-"
    s = int(time.time() - t)
    if s < 90:
        return f"{s}s"
    if s < 5400:
        return f"{s // 60}m"
    if s < 172800:
        return f"{s // 3600}h"
    return f"{s // 86400}d"


def atomic_write(path, text, newline=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    with tmp.open("w", encoding="utf-8", newline=newline) as f:
        f.write(text)
    for _ in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:      # a reader has it open (Windows)
            time.sleep(0.05)
    os.replace(tmp, path)


def unlink_retry(path, tries=60):
    """Delete a file that readers may hold open for a moment (Windows refuses with WinError 32). gsa 8 Dec: a runner
    crashed deleting turn.active at the end of a finished turn, so the report was never filed on its task."""
    for _ in range(tries):
        try:
            path.unlink(missing_ok=True)
            return
        except PermissionError:
            time.sleep(0.05)
    path.unlink(missing_ok=True)


def write_same_newlines(path, text, atomic=False):
    """Rewrite a file in the project's repository without changing its line endings."""
    try:
        crlf = b"\r\n" in path.read_bytes()[:4096]
    except OSError:
        crlf = False
    newline = "\r\n" if crlf else "\n"
    if atomic:
        atomic_write(path, text, newline=newline)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline=newline) as f:
        f.write(text)


class locked:
    """A short lock across processes around one read-change-write of a state file."""

    # A lock is broken only when the process that holds it has died. Breaking it by age alone (20 s) let a second
    # writer in while a slow save of the 18 MB graph was still running: both saved, one change was lost, and a task
    # vanished and was briefed to its agent again (gsa, 6 Dec: read-mbr-person-apply). A lock with no readable holder
    # (an old-format file, or one whose holder had not written its id yet) still goes stale by age; any lock older than
    # max_hold is broken in case the holder's id was reused by another process.
    def __init__(self, path, stale_after=20, retry_permission=True, wait=10, max_hold=600):
        self.lock = path.with_name(path.name + ".lock")
        self.stale_after = stale_after
        self.retry_permission = retry_permission
        self.wait = wait
        self.max_hold = max_hold

    def _abandoned(self):
        try:
            age = time.time() - self.lock.stat().st_mtime
            holder = self.lock.read_text(encoding="utf-8").split()
        except (OSError, ValueError):
            return False
        if age > self.max_hold:
            return True
        if holder and holder[0].isdigit():
            return not pid_alive(int(holder[0]))
        return age > self.stale_after

    def __enter__(self):
        self.lock.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                try:
                    os.write(fd, f"{os.getpid()} {time.time():.3f}".encode("ascii"))
                finally:
                    os.close(fd)
                return self
            except (FileExistsError, PermissionError) as e:
                if isinstance(e, PermissionError) and not self.retry_permission:
                    raise
                try:                 # left behind by a process that died
                    if self._abandoned():
                        self.lock.unlink()
                except OSError:
                    pass
                if time.time() > deadline:
                    raise TimeoutError(f"could not lock {self.lock}")
                time.sleep(0.03)

    def __exit__(self, *exc):
        # On Windows a file cannot be deleted while another process has it open, and waiters read the holder's id
        # from it. A single failed unlink used to be ignored, which left the lock behind under a live pid that no
        # waiter would break until max_hold: runners crashed on TimeoutError and turn reports went unattached (gsa,
        # 6 Dec 23:18, builder-1). So the release retries, and only removes a lock this process still holds.
        deadline = time.time() + 5
        while True:
            try:
                holder = self.lock.read_text(encoding="utf-8").split()
                if holder and holder[0].isdigit() and int(holder[0]) != os.getpid():
                    return
                self.lock.unlink()
                return
            except FileNotFoundError:
                return
            except (OSError, ValueError):
                if time.time() > deadline:
                    diagnostic("lock", "lock release failed", level=logging.WARNING, lock=str(self.lock))
                    return
                time.sleep(0.02)


def actor():
    """Who is acting: the owner on the dashboard, the agent whose turn this is, or the lead."""
    return acting_as() or os.environ.get("TEAM_AGENT") or "lead"


def diagnostic_path(kind):
    base = HOME if kind == "server" else PROJECTS / current_project()
    return base / "logs" / f"{kind}.log"


def diagnostic(kind, event, *, level=logging.INFO, error=None, **fields):
    """Write metadata only. Exception arguments can contain tool input or output."""
    threshold = getattr(logging, os.environ.get("TEAM_LOG_LEVEL", "INFO").upper(), logging.INFO)
    if not isinstance(threshold, int):
        threshold = logging.INFO
    if level < threshold or (kind != "server" and current_project() is None):
        return
    if error is not None:
        fields["exception"] = type(error).__name__
        fields["traceback"] = [{"file": Path(frame.filename).name, "line": frame.lineno, "function": frame.name}
                               for frame in traceback.extract_tb(error.__traceback__)]
    path = diagnostic_path(kind)
    try:
        with locked(path):
            with_handler = RotatingFileHandler(path, maxBytes=5 * 1024 * 1024, backupCount=3,
                                               encoding="utf-8", delay=True)
            try:
                with_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
                record = logging.LogRecord(kind, level, "", 0, "%s %s", (event, json.dumps(fields)), None)
                with_handler.handle(record)
            finally:
                with_handler.close()
    except OSError:
        pass


def cmd_logs(args):
    from collections import deque
    if args.kind not in ("server", "runner", "dag"):
        die("choose a server, runner or dag log")
    if type(args.lines) is not int or args.lines < 0:
        die("log line count must be non-negative")
    if args.kind != "server" and current_project() is None:
        resolve_project(getattr(args, "project", None))
    path = diagnostic_path(args.kind)
    if not path.is_file():
        die(f"no {args.kind} log at {path}")
    try:
        with path.open("rb") as stream:
            for line in deque(stream, maxlen=args.lines):
                print(line.decode("utf-8", "replace").rstrip("\r\n"), flush=True)
            position = stream.tell()
            identity = os.fstat(stream.fileno()).st_ino
        until = time.monotonic() + args.wait_seconds if args.wait_seconds else None
        while args.follow and (until is None or time.monotonic() < until):
            time.sleep(0.25)
            try:
                with path.open("rb") as stream:
                    info = os.fstat(stream.fileno())
                    if info.st_ino != identity or info.st_size < position:
                        position, identity = 0, info.st_ino
                    stream.seek(position)
                    while line := stream.readline():
                        if not line.endswith(b"\n"):
                            break
                        position = stream.tell()
                        print(line.decode("utf-8", "replace").rstrip("\r\n"), flush=True)
            except FileNotFoundError:
                continue                     # rotation temporarily removes the current file
    except KeyboardInterrupt:
        pass
    except OSError:
        die(f"could not read {path}")


def read_json(path, default=None):
    for _ in range(5):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return default
        except (json.JSONDecodeError, PermissionError):
            time.sleep(0.05)
    return default


def read_text(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def pid_alive(pid):
    if not pid:
        return False
    if os.name == "nt":
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        h = k.OpenProcess(0x1000, False, int(pid))    # QUERY_LIMITED_INFORMATION
        if not h:                                     # "access denied" (5) means it exists: a sandboxed
            return ctypes.get_last_error() == 5       # agent may not look at the lead's processes
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259          # STILL_ACTIVE
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def kill_tree(pid):
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        try:
            os.killpg(int(pid), 15)
        except OSError:
            try:
                os.kill(int(pid), 15)
            except OSError:
                pass


def text_arg(args):
    if getattr(args, "raw", None) is not None:       # handed over by an MCP tool call
        t = str(args.raw)
    elif getattr(args, "file", None):
        t = Path(args.file).read_text(encoding="utf-8-sig")
    elif getattr(args, "text", None) == ["-"]:
        t = sys.stdin.read()
    else:
        t = " ".join(getattr(args, "text", None) or [])
    t = t.strip()
    if not t:
        die("no text given (pass TEXT, --file FILE, or - to read stdin)")
    return t


# ---------------------------------------------------------------- projects

def all_projects():
    out = []
    if PROJECTS.is_dir():
        for d in sorted(PROJECTS.iterdir()):
            p = read_json(d / "project.json")
            if p:
                out.append(p)
    return out


def use_project(pid):
    global PROJECT, AGENTS
    if not (PROJECTS / pid / "project.json").exists():
        die(f"no project {pid!r} (see: team project list)")
    agents = PROJECTS / pid / "agents"
    if hasattr(_request, "project"):
        _request.project, _request.agents = pid, agents
    else:
        PROJECT, AGENTS = pid, agents


def current_project():
    return getattr(_request, "project", PROJECT)


def current_agents():
    return getattr(_request, "agents", AGENTS)


def acting_as():
    return getattr(_request, "actor", ACTING)


def set_actor(role):
    global ACTING
    if hasattr(_request, "project"):
        _request.actor = role
    else:
        ACTING = role


def project_info():
    return read_json(PROJECTS / current_project() / "project.json") or {}


def autopilot_creates_agents(project):
    return project.get("autopilot_creates_agents", True)


def set_scheduling_options(project, creates_agents=None, group_caps=None):
    if creates_agents is not None:
        if not isinstance(creates_agents, bool):
            die("autopilot_creates_agents must be a boolean")
        project["autopilot_creates_agents"] = creates_agents
    if group_caps:
        caps = project.setdefault("group_caps", {})
        for name, cap in group_caps.items():
            if cap is None or cap == "off":          # remove the cap
                caps.pop(name, None)
                continue
            if not NAME_RE.fullmatch(name) or type(cap) is not int or cap < 0:
                die("group caps use NAME=N or NAME=off, where NAME is a group and N is a non-negative integer")
            caps[name] = cap                         # 0 holds the group: none of its turns start


def scheduling_options(project):
    return dict(autopilot_creates_agents=autopilot_creates_agents(project), group_caps=project.get("group_caps") or {})


def on_off(value):
    if value.lower() in ("on", "true"):
        return True
    if value.lower() in ("off", "false"):
        return False
    raise argparse.ArgumentTypeError("use on or off")


def cmd_project_scheduling(args):
    path = PROJECTS / current_project() / "project.json"
    with locked(path):
        p = project_info()
        set_scheduling_options(p, args.creates_agents, args.group_caps)
        if args.creates_agents is not None or args.group_caps:
            atomic_write(path, json.dumps(p, indent=2))
    print(json.dumps(scheduling_options(p), indent=2))


def rules_path():
    return PROJECTS / current_project() / "RULES.md"


def resolve_project(explicit):
    pid = explicit or os.environ.get("TEAM_PROJECT")
    if not pid:
        here = str(Path.cwd().resolve()).lower()
        best = None
        for p in all_projects():
            root = str(Path(p["root"]).resolve()).lower()
            if (here == root or here.startswith(root + os.sep)) and (not best or len(root) > len(best[1])):
                best = (p["id"], root)
        if best:
            pid = best[0]
        elif len(all_projects()) == 1:
            pid = all_projects()[0]["id"]
    if not pid:
        die("which project? pass -p ID, set TEAM_PROJECT, or run: team project add ID --root DIR")
    use_project(pid)


def cmd_project(args):
    if args.action == "list":
        ps = all_projects()
        if not ps:
            print("no projects yet (team project add ID --root DIR)")
        for p in ps:
            n = len(list((PROJECTS / p["id"] / "agents").glob("*/agent.json")))
            print(f"{p['id']:<20} {n} agents  {p['root']}")
        return
    if args.action == "add":
        if not args.id or not NAME_RE.match(args.id):
            die("project ids are lowercase letters, digits and dashes")
        root = Path(args.root or ".").resolve()
        if not root.is_dir():
            die(f"no such directory: {root}")
        d = PROJECTS / args.id
        if (d / "project.json").exists():
            die(f"project {args.id!r} already exists")
        atomic_write(d / "project.json", json.dumps(
            dict(id=args.id, name=args.name or args.id, root=str(root), created=time.time()), indent=2))
        (d / "agents").mkdir(parents=True, exist_ok=True)
        if not (d / "RULES.md").exists():
            shutil.copyfile(TOOL_DIR / "RULES.default.md", d / "RULES.md")
        print(f"project {args.id}: root {root}\nrules for its agents: {d / 'RULES.md'}")
        return
    if args.action == "rules":
        resolve_project(args.id or args.project)
        print(rules_path())
        return
    if args.action == "set":         # project-wide defaults for new agents
        resolve_project(args.id or args.project)
        caps = {}
        for entry in args.group_cap or []:
            name, _, number = entry.partition("=")
            if number == "off":
                caps[name] = "off"
                continue
            if not re.fullmatch(r"[0-9]+", number):
                die("group caps use NAME=N (0 holds the group) or NAME=off (no cap)")
            caps[name] = int(number)
        path = PROJECTS / current_project() / "project.json"
        with locked(path):
            p = project_info()
            set_scheduling_options(p, args.autopilot_creates_agents, caps)
            for backend, model in (("codex", args.default_model), ("claude", args.default_claude_model),
                                   ("antigravity", args.default_antigravity_model)):
                if model is not None:
                    p.setdefault("default_models", {})[backend] = model
            if args.default_effort:
                p["default_effort"] = args.default_effort
            if args.max_running:
                p["max_running"] = args.max_running
            if args.token_budget is not None:    # 0 lifts it
                p["token_budget"] = args.token_budget
            if args.turn_timeout is not None:    # minutes; 0 lifts it
                p["turn_timeout"] = args.turn_timeout
            if args.openspec_dir:
                p["openspec_dir"] = args.openspec_dir
            for entry in args.agent_env or []:
                key, eq, value = entry.partition("=")
                if not eq or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                    die("--agent-env takes KEY=VALUE (KEY= removes it)")
                if key.upper() in ("PATH", "TEAM_AGENT", "TEAM_PROJECT", "AGENT_TEAM_HOME", "GIT_CONFIG_GLOBAL"):
                    die(f"{key} is set by the tool itself")
                env_vars = p.setdefault("agent_env", {})
                if value:
                    env_vars[key] = value
                else:
                    env_vars.pop(key, None)
            for key, value in (("codex_tool_output_tokens", args.codex_tool_output_tokens),
                               ("codex_compact_tokens", args.codex_compact_tokens)):
                if value is not None:            # 0 goes back to Codex's own default
                    if value < 0:
                        die(f"--{key.replace('_', '-')} takes a number of tokens, 0 or more")
                    if value:
                        p[key] = value
                    else:
                        p.pop(key, None)
            if args.backends:            # e.g. "codex", or "codex,claude" to allow both again
                names = [b.strip() for b in args.backends.split(",") if b.strip()]
                if any(b not in BACKENDS for b in names):
                    die(f"backends are: {', '.join(BACKENDS)}")
                p["allowed_backends"] = names
            atomic_write(path, json.dumps(p, indent=2))
        result = {k: p.get(k) for k in ("id", "default_models", "default_effort", "max_running", "allowed_backends",
                                       "token_budget", "turn_timeout", "openspec_dir",
                                       "codex_tool_output_tokens", "codex_compact_tokens", "agent_env")}
        print(json.dumps(dict(result, **scheduling_options(p)), indent=2))


# ------------------------------------------------------------ agent state

def agent_dir(name):
    return current_agents() / name


def all_agents():
    out = []
    if current_agents() and current_agents().is_dir():
        for d in sorted(current_agents().iterdir()):
            a = read_json(d / "agent.json")
            if a:
                out.append(a)
    return out


def team_agents():
    """The agents the team's limits count: all but the direct ones (owner, 23 Dec)."""
    return [a for a in all_agents() if not a.get("direct")]


def load_agent(name):
    a = read_json(agent_dir(name) / "agent.json")
    if not a:
        die(f"no agent named {name!r} in project {current_project()} (see: team list)")
    return a


def save_agent(a):
    atomic_write(agent_dir(a["name"]) / "agent.json", json.dumps(a, indent=2))


def emit(name, kind, **data):
    """An event for the lead, written into the agent's own out/ folder."""
    d = agent_dir(name) / "out"
    d.mkdir(parents=True, exist_ok=True)
    ev = dict(kind=kind, agent=name, project=current_project(), ts=time.time(), **data)
    atomic_write(d / f"{time.time_ns()}-{kind}.json", json.dumps(ev, indent=2))
    return ev


def out_dirs():
    """Where events for the lead are written: one folder per agent, and one for the owner."""
    dirs = [d / "out" for d in current_agents().iterdir()] if current_agents().is_dir() else []
    return dirs + [PROJECTS / current_project() / "owner" / "out", graph_lead_out()]


def unread_events():
    evs = []
    for d in out_dirs():
        for f in d.glob("*.json"):
            ev = read_json(f)
            if ev:
                evs.append((f, ev))
    evs.sort(key=lambda x: x[1].get("ts", 0))
    return evs


def recent_events(limit=40):
    """Read and unread events, newest first (for the dashboard)."""
    files = []
    for d in out_dirs():
        files += [(f, True) for f in d.glob("*.json")]
        files += [(f, False) for f in (d / "read").glob("*.json")]
    def event_order(item):
        prefix = item[0].name.split("-", 1)[0]
        if prefix.isdecimal():
            return int(prefix)
        try:
            return item[0].stat().st_mtime_ns
        except OSError:
            return 0
    files.sort(key=event_order, reverse=True)
    out = []
    for f, unread in files[:limit]:
        ev = read_json(f)
        if ev:
            ev["unread"] = unread
            ev["text"] = (ev.get("text") or "")[:4000]
            out.append(ev)
    return out


def mark_read(files):
    for f in files:
        rd = f.parent / "read"
        rd.mkdir(exist_ok=True)
        try:
            os.replace(f, rd / f.name)
        except OSError:
            pass


def questions(name):
    """All questions an agent has asked: {qid: event}."""
    qs = {}
    d = agent_dir(name) / "out"
    for f in list(d.glob("*-question.json")) + list((d / "read").glob("*-question.json")):
        ev = read_json(f)
        if ev:
            qs[ev["qid"]] = ev
    return qs


def open_questions(name):
    ans = agent_dir(name) / "answers"
    return {q: ev for q, ev in questions(name).items() if not (ans / f"{q}.json").exists()}


def pending(name):
    return sorted((agent_dir(name) / "queue").glob("*.json"))


def runner_pid(name):
    lock = read_json(agent_dir(name) / "runner.lock")
    return lock["pid"] if lock and pid_alive(lock.get("pid")) else None


def active_turn(name):
    t = read_json(agent_dir(name) / "turn.active")
    return t if t and pid_alive(t.get("runner")) else None


def attach_graph_task(name, graph, node):
    path = agent_dir(name) / "turn.active"
    with locked(path):
        turn = active_turn(name)
        if not turn:
            die("submit the task result during an active turn")
        ref = dict(graph=graph, id=node["id"], attempt=node.get("attempts"))
        turn.setdefault("resumed_tasks", {})[f"{graph}/{node['id']}"] = ref
        atomic_write(path, json.dumps(turn))


def running_label(turn, quiet=0):
    elapsed = age(turn["started"])
    if quiet >= QUIET_SECONDS:
        elapsed += f", quiet {age(time.time() - quiet)}"
    return f"running turn {turn['turn']} ({elapsed})"


def state_of(a, show_quiet=False, *, dashboard=None):
    """(code, label): code is one of running, starting, pending, waiting, failed, stopped, idle."""
    name = a["name"]
    t = active_turn(name) if dashboard is None else dashboard[0]
    if t:
        quiet = running_activity(a, t)[0] if show_quiet else 0
        return "running", running_label(t, quiet)
    pid = runner_pid(name)
    if pid:
        held = read_json(agent_dir(name) / "turn.wait") or {}
        if held.get("runner") == pid:    # the runner waits for a turn slot: nothing is working yet
            group = a.get("group")
            return "pending", f"waiting for a slot in group {group}" if group else "waiting for a turn slot"
        return "starting", "starting"
    queued = pending(name) if dashboard is None else dashboard[1]
    if queued:
        return "pending", "message pending (no runner)"
    if open_questions(name) if dashboard is None else dashboard[2]:
        return "waiting", "waiting on lead"
    if a.get("last_status") in ("failed", "stopped"):
        return a["last_status"], a["last_status"]
    return "idle", "idle"


def enqueue(name, text, sender="lead", qid=None, context=None, images=None, node=None, artifacts=None):
    q = agent_dir(name) / "queue"
    q.mkdir(parents=True, exist_ok=True)
    msg = dict(text=text, sender=sender, ts=time.time())
    if qid:
        msg["qid"] = qid
    if context:
        msg["context"] = context          # [{label, text}]: background handed over with the message
    if images:
        msg["images"] = images            # absolute paths of pictures attached to the message
    if node:
        msg["node"] = node                # {graph, id}: this message is the brief of a work-graph task
    if artifacts:
        msg["artifacts"] = list(artifacts)    # ids of artifacts in the project; their pictures go along
        shots = []
        for i in artifacts:
            art = read_json(artifacts_dir() / i / "artifact.json") or {}
            shots += [x for x in [art.get("preview")] + list(art.get("images") or []) if x and Path(x).is_file()]
        msg["images"] = list(dict.fromkeys(list(msg.get("images") or []) + shots[:8]))
    atomic_write(q / f"{time.time_ns()}.json", json.dumps(msg, indent=2))


IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg")
CONTEXT_CAP = 60000


def delivery_lock(name, wait=10):
    return locked(agent_dir(name) / "delivery", retry_permission=False, wait=wait)


def waiting_answers(name):
    for path in sorted((agent_dir(name) / "answers").glob("Q*.json")):
        if re.fullmatch(r"Q[0-9]+", path.stem) and not path.with_suffix(".consumed").exists():
            answer = read_json(path)
            if answer:
                yield path, answer


def archive_message(path, prefix):
    done = path.parent / "done"
    done.mkdir(exist_ok=True)
    os.replace(path, done / f"{prefix}-{path.name}")


def plain_lead_message(msg, turn):
    return (msg.keys() == {"sender", "ts", "text"} and msg["sender"] == "lead"
            and msg["ts"] >= turn["started"])


def midturn_messages(name, turn):
    for path, answer in waiting_answers(name):
        yield path, answer["ts"], f"Answer from the lead to {path.stem}: {answer['text']}"
    for path in pending(name):
        msg = read_json(path) or {}
        if plain_lead_message(msg, turn):
            yield path, msg["ts"], f"Message from the lead: {msg['text']}"


def mark_delivered(path):
    if path.parent.name == "answers":
        atomic_write(path.with_suffix(".consumed"), stamp())
    else:
        archive_message(path, "delivered")


def acknowledge(path, ts, turn):
    try:
        mark_delivered(path)
    except PermissionError:
        # A read-only shell passes its acknowledgement through the runner's stdout markers.
        print_marker("delivered", folder=path.parent.name, file=path.name, ts=ts, turn=turn["turn"])


def print_agent_delivery(name, skip_answer=None):
    if not name or not active_turn(name):
        return

    def deliver():
        turn = active_turn(name)
        if turn:
            for path, ts, text in midturn_messages(name, turn):
                if (path, ts) == skip_answer:
                    continue
                acknowledge(path, ts, turn)
                print(f"\n{text}")

    try:
        with delivery_lock(name):
            deliver()
    except PermissionError:
        deliver()


def record_delivery_marker(name, data):
    folder, filename = data.get("folder"), data.get("file")
    patterns = {"answers": r"Q[0-9]+\.json", "queue": r"[0-9]+\.json"}
    if not isinstance(folder, str) or folder not in patterns or not isinstance(filename, str):
        return
    if not re.fullmatch(patterns[folder], filename):
        return
    turn = active_turn(name)
    if not turn or data.get("turn") != turn["turn"]:
        return
    path = agent_dir(name) / folder / filename
    with delivery_lock(name):
        msg = read_json(path) or {}
        if msg and msg.get("ts") == data.get("ts") and (folder == "answers" or plain_lead_message(msg, turn)):
            mark_delivered(path)


def gather_context(args):
    """--context FILE and --context-from AGENT[:N] as [{label, text}]."""
    out = []
    for f in getattr(args, "context", None) or []:
        p = Path(f).resolve()
        if not p.is_file():
            die(f"context file not found: {p}")
        t = p.read_text(encoding="utf-8-sig", errors="replace")
        if len(t) > CONTEXT_CAP:
            t = t[:CONTEXT_CAP] + f"\n… (cut here; the whole file is at {p})"
        out.append(dict(label=str(p), text=t))
    for spec in getattr(args, "context_from", None) or []:
        other, _, n = spec.partition(":")
        if not (agent_dir(other) / "agent.json").exists():
            die(f"--context-from: no agent named {other!r}")
        reports = sorted((agent_dir(other) / "turns").glob("*.last.md"))[-int(n or 1):]
        if not reports:
            die(f"--context-from: {other} has no finished turn yet")
        for r in reports:
            out.append(dict(label=f"Report from teammate {other}, turn {int(r.name[:4])}", text=read_text(r).strip()))
    return out


def gather_images(args):
    out = []
    for f in getattr(args, "image", None) or []:
        p = Path(f).resolve()
        if not p.is_file() or p.suffix.lower() not in IMAGE_EXT:
            die(f"not an image file: {p}")
        out.append(str(p))
    return out


def spawn_runner(name, env):
    cmd = [sys.executable, str(TOOL_DIR / "team.py"), "-p", current_project(), "_run", name]
    with open(agent_dir(name) / "runner.log", "ab") as log:
        kw = dict(stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd=str(HOME), env=env)
        if os.name == "nt":
            base = NO_WINDOW | 0x00000200                 # NEW_PROCESS_GROUP
            try:
                subprocess.Popen(cmd, creationflags=base | 0x01000000, **kw)   # BREAKAWAY_FROM_JOB
            except OSError as e:
                diagnostic("runner", "breakaway fallback", agent=name, pid=os.getpid(),
                           level=logging.WARNING, winerror=getattr(e, "winerror", None))
                subprocess.Popen(cmd, creationflags=base, **kw)
        else:
            subprocess.Popen(cmd, start_new_session=True, **kw)


def runner_hold(name):
    """The reason this agent may not be started now, or None. hold-runners.json in the project folder
    ({"reason": "...", "allow": ["agent"]}) keeps a paused team paused: a message still queues, but starts
    nobody except the agents listed and those the owner acts on from the dashboard."""
    hold = read_json(PROJECTS / current_project() / "hold-runners.json")
    if not hold or acting_as() == "owner" or name in (hold.get("allow") or []):
        return None
    return hold.get("reason") or "the team is paused"


def start_runner(name):
    """Start the detached process that runs the agent's turns."""
    if runner_pid(name):
        return
    if reason := runner_hold(name):
        diagnostic("runner", "not started: project on hold", agent=name, reason=reason)
        print(f"{name} is not started, the message waits: {reason}", file=sys.stderr)
        return
    env = dict(os.environ, AGENT_TEAM_HOME=str(HOME), TEAM_PROJECT=current_project())
    env.pop("TEAM_AGENT", None)      # the runner acts for nobody; each turn names its own agent
    if os.name == "nt":
        # Through a helper that exits at once, so the runner has no living parent: stopping whatever
        # started it together with its process tree (a lead's shell, the dashboard server, another
        # agent's turn) must not end this agent's turn with it.
        try:
            subprocess.run([sys.executable, str(TOOL_DIR / "team.py"), "-p", current_project(), "_detach", name],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           cwd=str(HOME), env=env, creationflags=NO_WINDOW, timeout=30)
            return
        except (OSError, subprocess.TimeoutExpired):
            pass
    spawn_runner(name, env)


# ----------------------------------------------------------------- prompts

def me(args):
    name = getattr(args, "as_agent", None) or os.environ.get("TEAM_AGENT")
    if not name:
        die("this command is for agents: TEAM_AGENT is not set (or pass --as NAME)")
    if not (agent_dir(name) / "agent.json").exists():
        die(f"no agent named {name!r} in project {current_project()}")
    return name


def direct_preamble(a):
    """The opening of a direct agent's thread: one agent, one bundle, briefed by the lead, no team around it."""
    memory = read_text(agent_dir(a["name"]) / "memory.md").strip()
    return f"""You are "{a['name']}", working on {project_info().get('name', current_project())}.
Role: {a.get('role') or 'builder'}
Working directory: {a['cwd']}

You work on your own, in one long thread, on one bundle of work from start to finish: read, plan, build,
test, review your own work, commit, report. The lead is another AI session. It briefs you, answers your
questions and checks the result. The owner, the person you both work for, can read this chat and may write
in it; a message marked as coming from the owner is from them directly, and what it says goes.

Before you act, say in a sentence what you are about to do, and say what you found when it matters: the
owner reads along. Carry on until the bundle is done. Do not stop to ask whether to continue.

{rules_text(a)}

## Talking to the lead

You have the tools of the `team` MCP server; the same commands work in your shell:

  team ask "your question"      A real question you cannot settle from the files. Carry on with other parts
                                meanwhile; the answer arrives with a later team result or as a message.
  team note "one line"          A progress note or a blocker. Send one at each finished part: messages that
                                wait for you are delivered with the result.
  team remember "a fact"        Saves a fact for a later thread: conventions, places, traps.

## Ending a turn

Your final message is your report. Say what is done, the commit, how you checked it with the results, what
you did not run or could not verify, and what is left. Plain sentences, no praise of the work.

## Your memory file

{memory or '(empty)'}

## Message from the lead
"""


def preamble(a):
    if a.get("direct"):
        return direct_preamble(a)
    name = a["name"]
    proj = project_info()
    memory = read_text(agent_dir(name) / "memory.md").strip()
    rules = rules_text(a)
    shim = TOOL_DIR / ("team.cmd" if os.name == "nt" else "team")
    mates = "\n".join(f"  {m['name']:<18} {m.get('role') or ''}" for m in all_agents()
                      if m["name"] != name and not m.get("direct")) or "  (none yet)"
    # Antigravity starts a shell command in the alphabetically first of its folders, which need not
    # be the working directory (the agent's own state folder is one of them, for its MCP tools).
    shell = ""
    if a.get("backend") == "antigravity" and a.get("sandbox") == "read-only":
        shell = ("\nYou are read-only here: you cannot write files, and your shell runs only commands that look, "
                 "such as cd, ls or Get-ChildItem, cat or Get-Content, grep, rg or Select-String, git status, "
                 "diff, log and show, and `team`. Anything else, and any redirect or pipe into another program, "
                 "is refused, and a refused action ends your turn on the spot. Start each shell command by "
                 "changing to your working directory.")
    elif a.get("backend") == "antigravity":
        shell = ("\nYour shell does not always start in your working directory: begin every shell command by "
                 "changing to it (`cd` or `Set-Location`), and give files by their full path.")
    return f"""You are "{name}", an agent on the {proj.get('name', current_project())} team.
Role: {a.get('role') or 'builder'}
Working directory: {a['cwd']}{shell}
Project root: {proj.get('root', '')}

The lead is another AI session. It briefs you, answers your questions and
checks your work itself before anything is recorded. The owner (the person
the team works for) mostly talks to the lead; a message marked as coming
from the owner is from them directly, and what it says goes. You keep this
thread: later messages arrive here, with everything above still in view.

{rules}

## Talking to the lead

Run these in your shell (the `team` command is on your PATH; if it is not
found, call "{shim}" instead):

  team ask "your question"      Records a question for the lead and prints its id (Q1, Q2 ...).
                                Use --wait 120 if the rest of this turn needs the answer.
                                Otherwise carry on and look for the answer in a later team result.
  team note "one line"          A progress note, a blocker, or a problem you found in
                                somebody else's work. Does not interrupt you.
  team remember "a fact"        Saves a durable fact to your memory file. Use it for things
                                you would need again if this thread were replaced by a new
                                one: where things are, conventions, traps you hit.

For long text write it to a file and pass --file PATH instead of quoting it.
Ask only real questions: something you cannot settle from the files, and
where a wrong guess would cost real rework. Never ask the owner anything.

## Talking to teammates

Other agents on this team right now (`team agents` prints the current list):

{mates}

  team tell NAME "message"      Sends a message straight to a teammate and wakes it if it is
                                idle. It arrives in its thread marked as coming from you; its
                                reply, if it sends one, arrives in yours as a later message.
                                The lead and the owner can read every such message.

Use it to hand over a result a teammate is waiting for, to ask who owns
something, or to warn of a change that affects their files. Do not use it
to hand your own work to somebody else, and do not chat: every message
costs the other agent a turn. Decisions still go to the lead.

## Specs and the work graph

This project may plan its work as OpenSpec changes (in `openspec/` at the
project root) and as a graph of tasks that depend on each other. The owner
watches both on a live dashboard, so keep them true while you work.

  team spec list                A board of the changes: backlog, in progress, in review, in QA, done.
  team spec show ID             One change: why, what, its tasks and the requirements it adds or changes.
  team spec task ID 1.2         Tick a task once it is really done (--undo unticks). The board follows.
  team spec stage ID in_review --note "what to look at"    Move a change on the board yourself.
  team dag show                 The work graph: every task, what it waits for, who has it.
  team dag set NODE --status blocked --note "why"          Say where a graph task of yours stands.

When your brief is a task of the work graph, finishing your turn with a
report is what completes it; the tasks that depend on it start by themselves.

The same commands exist as tools of the `team` MCP server (team_ask,
team_note, team_tell, spec_show, spec_task, dag_show, dag_update_node ...).
If your tool list has them, use them instead of the shell: they also work
where the shell is restricted.

## Ending a turn

Your final message is your report to the lead. Use these headings and
keep it short: **Done**, **Changed files**, **How to see or check it**
(the exact command, scene or file), **Not finished or not verified**,
**Questions and decisions** (ids of open questions; decisions for the
owner). Say plainly what you did not run or could not verify. If you are
blocked on a question, say so and stop; you will be resumed with the answer.

## Your memory file (from earlier threads)

{memory or '(empty)'}

## Message from the lead
"""


def message_block(msgs, questions_by_id, backend="codex"):
    parts = []
    for m in msgs:
        sender = m.get("sender", "lead")
        if m.get("qid"):
            q = questions_by_id.get(m["qid"], {}).get("text", "")
            body = (f"Answer from the lead to your question {m['qid']}"
                    + (f" (\"{q[:300]}\")" if q else "") + f":\n\n{m['text']}")
        elif sender == "owner":
            body = ("Message from the owner, the person this team works for, written on the dashboard "
                    f"(the lead can read it too):\n\n{m['text']}")
        elif sender != "lead":
            role = (read_json(agent_dir(sender) / "agent.json") or {}).get("role") or "teammate"
            body = (f"Message from your teammate \"{sender}\" ({role}), not from the lead:\n\n{m['text']}\n\n"
                    f"(The lead lets teammates message each other directly, and reads those messages. "
                    f"If a reply is needed, send it with `team tell {sender} \"...\"`; a decision still "
                    f"goes to the lead with `team ask`.)")
        else:
            body = m["text"]
        if m.get("context"):
            ctx = "\n\n".join(f"### {c['label']}\n\n{c['text']}" for c in m["context"])
            body = (f"## Context handed over by the lead\n\nBackground for the message below. "
                    f"Read it before you start; do not act on it by itself.\n\n{ctx}\n\n## The message\n\n{body}")
        arts = [x for x in (read_json(artifacts_dir() / i / "artifact.json") for i in m.get("artifacts") or []) if x]
        if arts:
            body += ("\n\n## Artifacts handed over\n\nReference material for the message above: a design, a "
                     "prototype or a document. Study it before you start.\n\n"
                     + "\n\n".join(artifact_block(x, backend) for x in arts))
        if m.get("images"):
            how = ("They are attached to this message." if backend == "codex"
                   else "Open each one with your file-reading tool before you answer.")
            body += "\n\nImages from the lead. " + how + "\n" + "\n".join(f"- {p}" for p in m["images"])
        parts.append(body)
    return "\n\n---\n\n".join(parts)


# ---------------------------------------------------------------- backends

def mcp_servers_in_codex_config():
    cfg = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"
    return sorted(set(re.findall(r"^\[mcp_servers\.([A-Za-z0-9_-]+)\]", read_text(cfg), re.M)))


def team_mcp(name):
    """How an agent's CLI starts this tool's MCP server (see cmd_mcp) for that agent."""
    if os.environ.get("TEAM_NO_MCP"):
        return None
    return dict(command=sys.executable, args=[str(TOOL_DIR / "team.py"), "mcp"],
                env=dict(TEAM_AGENT=name, TEAM_PROJECT=current_project(), AGENT_TEAM_HOME=str(HOME),
                         PYTHONIOENCODING="utf-8"))


DIRECT_COMPACT_TOKENS = 300_000      # owner, 23 Dec: a direct agent compacts its session at 300k
DIRECT_CONTEXT_WINDOW = 400_000
DIRECT_TOOL_OUTPUT_TOKENS = 25_000   # what a Claude session may read in one call; Codex's default cut long files short
DIRECT_DOC_MAX_BYTES = 262_144       # Codex stops at 32 KiB of project instructions unless told
DIRECT_DOC = "AGENTS.override.md"    # Codex reads this file in place of the folder's AGENTS.md


def for_agent(text, a):
    """The rules of direct agents are one file for all of them: {agent} in it stands for the agent's own name."""
    return text.replace("{agent}", a["name"])


def auto_review_policy():
    return read_text(group_rules_path("auto-review")).strip()


def review_flags(a):
    """How a command that needs to leave the sandbox is decided: refused, or for an agent the lead marked with `team set
    NAME --auto-review on` judged one by one by Codex's own reviewer, with the lead's limits from rules/auto-review.md
    (owner, 23 Dec: "Yes, allow it"). The sandbox itself stays on. Without the limits file nothing leaves it."""
    policy = for_agent(auto_review_policy(), a)
    if not (a.get("direct") and a.get("auto_review") and policy):
        return ["-c", 'approval_policy="never"']
    return ["-c", 'approval_policy="on-request"', "--approvals-reviewer", "auto-review",
            "-c", "auto_review.policy=" + json.dumps(policy, ensure_ascii=False)]


def write_direct_doc(a):
    """Give a direct Codex agent what a Claude session has in view all the time: the repository's CLAUDE.md in full, with
    AGENTS.md and the lead's rules for direct agents. Codex puts AGENTS.override.md into every request, also after a
    compaction, but reads neither CLAUDE.md nor files that AGENTS.md points to. (23 Dec: codex-1 had seen 16 of the 121
    rules in CLAUDE.md, because it had to open the file itself and the output was cut.) Git never sees the file."""
    cwd = Path(a["cwd"])
    claude = read_text(cwd / "CLAUDE.md").strip()
    if not a.get("direct") or not claude or not (cwd / ".git").exists():
        return False
    r = subprocess.run(["git", "-C", str(cwd), "rev-parse", "--git-path", "info/exclude"], capture_output=True, text=True)
    if r.returncode:
        return False
    exclude = Path(cwd, r.stdout.strip())
    if f"/{DIRECT_DOC}" not in read_text(exclude).splitlines():
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with open(exclude, "a", encoding="utf-8") as f:
            f.write(f"\n/{DIRECT_DOC}\n")
    parts = ["Generated by the team app at the start of every turn: do not edit or commit this file. It holds AGENTS.md, "
             "CLAUDE.md and your rules in full, so you need not open those files.",
             read_text(cwd / "AGENTS.md").strip(), claude, rules_text(a)]
    atomic_write(cwd / DIRECT_DOC, "\n\n---\n\n".join(x for x in parts if x) + "\n")
    return True


def codex_cmd(a, last_path, images=()):
    exe = os.environ.get("TEAM_CODEX_BIN") or shutil.which("codex")
    if not exe:
        raise RuntimeError("codex is not on PATH (set TEAM_CODEX_BIN)")
    roots = [str(agent_dir(a["name"]))] + list(a.get("add_dirs") or [])
    cfg = [
        # Options of their own since codex-cli 0.180; as -c settings they are deprecated and the summary is ignored on resume.
        "--effort", a.get("effort") or "medium", "--reasoning-summary", "detailed",
        # codex exec cannot answer approval prompts; a thread whose saved reviewer is a human (seen 13 Dec after a
        # restart, codex-cli 0.174) failed every turn with "configured to ask a human for approval". The sandbox
        # below still bounds what the agent can do.
        *review_flags(a),
        "-c", f'sandbox_mode="{a["sandbox"]}"',
        "-c", "sandbox_workspace_write.writable_roots=[" + ",".join(f"'{r}'" for r in roots) + "]",
        "-c", "sandbox_workspace_write.network_access=" + ("true" if a.get("network") else "false"),
    ]
    # Token cost: every model call resends the whole thread, and big tool outputs (test logs, diffs, file dumps) made
    # up most of it. A project can cap each output and compact the thread sooner (`team project set
    # --codex-tool-output-tokens N --codex-compact-tokens N`); unset, Codex's own defaults apply.
    # A direct agent works alone on a large bundle in one thread, like an interactive session: Codex's own defaults.
    proj = project_info() if PROJECT and not a.get("direct") else {}
    # Command rules the lead wrote for a direct agent (<cwd>/.codex/rules/*.rules) may let single commands out of the
    # sandbox. Codex reads them only in a trusted folder. The agent cannot change them: Codex keeps .codex read-only.
    if a.get("direct") and "." not in a["cwd"] and (Path(a["cwd"]) / ".codex" / "rules").is_dir():
        cfg += ["-c", f'projects.{str(Path(a["cwd"])).lower()}.trust_level="trusted"']
    if int(proj.get("codex_tool_output_tokens") or 0) > 0:
        cfg += ["-c", f"tool_output_token_limit={int(proj['codex_tool_output_tokens'])}"]
    if int(proj.get("codex_compact_tokens") or 0) > 0:
        cfg += ["-c", f"model_auto_compact_token_limit={int(proj['codex_compact_tokens'])}"]
    if a.get("direct"):
        # Codex compacts at 90% of the window it assumes, if that is lower than the limit asked for.
        cfg += ["-c", f"model_auto_compact_token_limit={DIRECT_COMPACT_TOKENS}",
                "-c", f"model_context_window={DIRECT_CONTEXT_WINDOW}",
                "-c", f"tool_output_token_limit={DIRECT_TOOL_OUTPUT_TOKENS}",
                "-c", f"project_doc_max_bytes={DIRECT_DOC_MAX_BYTES}"]
        write_direct_doc(a)
    # MCP servers in the owner's Codex config may reach production systems:
    # they are off for team agents unless the lead names them with --mcp.
    own = team_mcp(a["name"])
    for m in mcp_servers_in_codex_config():
        if m not in (a.get("mcp") or []) and not (own and m == "team"):
            cfg += ["-c", f"mcp_servers.{m}.enabled=false"]
        elif mcp_tool_names(a, m):   # the agent's allow-list narrows the server's tools further
            cfg += ["-c", f"mcp_servers.{m}.enabled_tools=[" + ",".join(json.dumps(t) for t in mcp_tool_names(a, m)) + "]"]
    if own:                          # JSON strings are valid TOML strings
        q = json.dumps
        cfg += ["-c", f"mcp_servers.team.command={q(own['command'])}",
                "-c", "mcp_servers.team.args=[" + ",".join(q(x) for x in own["args"]) + "]",
                "-c", "mcp_servers.team.env={" + ",".join(f"{k}={q(v)}" for k, v in own["env"].items()) + "}",
                # codex exec runs with approval "never": without this, every team tool call is refused
                # as "approval required" (seen with codex-cli 0.172).
                "-c", 'mcp_servers.team.default_tools_approval_mode="approve"']
        if a.get("test_db") and not a.get("ui_check"):
            cfg += ["-c", f"mcp_servers.team.tool_timeout_sec={TEST_DB_TIMEOUT + 60}"]
        if a.get("ui_check"):        # Codex gives an MCP tool call 60 seconds unless told; ui_check may take 15 minutes
            cfg += ["-c", f"mcp_servers.team.tool_timeout_sec={UI_CHECK_TIMEOUT + 60}"]
    common = ["--json", "--skip-git-repo-check", "-o", str(last_path)]
    if a.get("model"):
        common += ["-m", a["model"]]
    pics = [x for p in images for x in ("-i", p)]    # before the other flags: -i takes several values
    if a.get("thread_id"):
        return [exe, "exec", "resume", a["thread_id"]] + pics + common + cfg + ["-"]
    return [exe, "exec"] + pics + ["-C", a["cwd"]] + common + cfg + ["-"]


def claude_cmd(a, last_path):
    exe = os.environ.get("TEAM_CLAUDE_BIN") or shutil.which("claude")
    if not exe:
        raise RuntimeError("claude is not on PATH (set TEAM_CLAUDE_BIN)")
    cmd = [exe, "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
           "--add-dir", str(agent_dir(a["name"]))]
    for d in a.get("add_dirs") or []:
        cmd += ["--add-dir", d]
    if a.get("model"):
        cmd += ["--model", a["model"]]
    if artifacts_dir().is_dir():
        cmd += ["--add-dir", str(artifacts_dir())]
    own = team_mcp(a["name"])
    tools = ",mcp__team" if own else ""
    if own:
        cfg = agent_dir(a["name"]) / "mcp.json"
        atomic_write(cfg, json.dumps({"mcpServers": {"team": own}}, indent=2))
        cmd += ["--mcp-config", str(cfg)]
    # Claude Code has no OS sandbox here; the mode maps to its permission system.
    if a["sandbox"] == "read-only":
        cmd += ["--allowedTools", "Read,Grep,Glob,Bash(team:*)" + tools]
    elif a["sandbox"] == "workspace-write":
        cmd += ["--permission-mode", "acceptEdits", "--allowedTools", "Bash" + tools]
    else:
        cmd += ["--permission-mode", "bypassPermissions"]
    lim = a.get("limits") or {}
    block = [f"Bash({c}:*)" for c in lim.get("deny_commands") or []]
    for d in lim.get("deny_paths") or []:
        q = _limit_path(a, d)
        if _inside(q, a["cwd"]):
            rel = Path(os.path.relpath(q, a["cwd"])).as_posix()
            block += [f"{t}({rel + '/**' if q.is_dir() else rel})" for t in ("Edit", "Write", "MultiEdit")]
    if block:
        cmd += ["--disallowedTools", ",".join(block)]
    if a.get("thread_id"):
        cmd += ["--resume", a["thread_id"]]
    return cmd


AGY_EFFORT_RE = re.compile(r"-(low|medium|high|xhigh|max)$")     # Antigravity model ids may carry the level
# What a read-only Antigravity agent may run in its shell: commands that only look.
AGY_READ_COMMANDS = (
    "team", "cd", "Set-Location", "Push-Location", "Pop-Location", "pwd", "Get-Location", "ls", "dir",
    "Get-ChildItem", "tree", "cat", "type", "Get-Content", "head", "tail", "wc", "sort", "uniq",
    "Measure-Object", "Select-Object", "Sort-Object", "Select-String", "grep", "rg", "findstr", "Test-Path",
    "Get-Item", "Resolve-Path", "stat", "file", "which", "where", "Get-Command", "echo", "Write-Output")
AGY_READ_GIT = ("status", "diff", "log", "show", "branch", "ls-files", "blame", "rev-parse")


def agy_read_rule():
    """One allow rule for a read-only Antigravity agent: a chain (`;` or `|`) of commands that only
    look, none with a redirect, a subexpression, a script block or a variable. A plain prefix rule
    would not do: on Windows a command with a quoted argument has to match its rule exactly."""
    names = "|".join(re.escape(c) for c in AGY_READ_COMMANDS)
    git = r"git(?: -C (?:\"[^\"]*\"|'[^']*'|[^\s;|&<>`${}()]+))? (?:" + "|".join(AGY_READ_GIT) + ")"
    one = rf"(?:{names}|{git})(?:\s[^;|&<>`${{}}()]*)?"
    return rf"command(regex:(?i)^\s*{one}(?:\s*[;|]\s*{one})*\s*$)"


def mcp_tool_names(a, server):
    """The tools an agent may call on one MCP server (`team set NAME --mcp-tool SERVER/TOOL`); empty means all."""
    return [t.split("/", 1)[1] for t in a.get("mcp_tools") or [] if t.startswith(server + "/")]


def antigravity_cmd(a):
    """Headless Antigravity CLI: one prompt as a JSON line on stdin, events as JSON lines on stdout."""
    exe = os.environ.get("TEAM_AGY_BIN") or shutil.which("agy") or shutil.which("antigravity")
    if not exe:
        raise RuntimeError("the Antigravity CLI (agy) is not on PATH (set TEAM_AGY_BIN)")
    adir = agent_dir(a["name"])
    cmd = [exe, "--input-format", "stream-json", "--output-format", "stream-json", "--add-dir", str(adir)]
    for d in a.get("add_dirs") or []:
        cmd += ["--add-dir", d]
    if a.get("model"):
        cmd += ["--model", a["model"]]
    if a.get("effort") and a.get("model") and not AGY_EFFORT_RE.search(a["model"]):
        cmd += ["--effort", a["effort"]]
    # No OS sandbox is relied on here: the mode maps to Antigravity's permission rules, given for
    # this run only. In headless mode anything that would ask is refused, so what is not allowed
    # below does not happen.
    allow, deny = ["mcp(team/*)", "command(team)", f"read_file({artifacts_dir()})"], []
    allow += [f"read_file({d})" for d in a.get("read_dirs") or []]     # read, never write: deny rules below still apply
    for m in a.get("mcp") or []:     # the agent's own MCP servers, as --mcp gives Codex
        only = mcp_tool_names(a, m)  # with an allow-list (--mcp-tool), only those tools: headless refuses the rest
        allow += [f"mcp({m}/{t})" for t in only] if only else [f"mcp({m}/*)"]
    if a["sandbox"] == "read-only":
        allow.append(agy_read_rule())
        deny.append("write_file(*)")
    elif a["sandbox"] == "workspace-write":
        cmd += ["--mode", "accept-edits"]
        allow.append("command(*)")
        if a.get("network"):
            allow.append("read_url(*)")
    else:
        cmd.append("--dangerously-skip-permissions")
    lim = a.get("limits") or {}
    deny += [f"write_file({_limit_path(a, d)})" for d in lim.get("deny_paths") or []]
    for c in lim.get("deny_commands") or []:
        deny += [f"command({c})", "command(regex:(?is)^(.*[;&|]\\s*)?" + re.escape(c) + "(\\s.*)?$)"]
    settings = adir / "antigravity-settings.json"
    atomic_write(settings, json.dumps({"permissions": {"allow": allow, "deny": deny}, "showThinking": True}, indent=2))
    cmd += ["--settings", str(settings)]
    own = team_mcp(a["name"])
    if own:                          # a workspace folder's .agents/mcp_config.json is read at start
        atomic_write(adir / ".agents" / "mcp_config.json", json.dumps({"mcpServers": {"team": own}}, indent=2))
    if a.get("thread_id"):
        cmd += ["--conversation", a["thread_id"]]
    return cmd


def scan_event(backend, ev, st):
    """Pull thread id, usage, errors and the last message out of one raw event."""
    t = ev.get("type")
    if backend == "codex":
        if t == "thread.started" and ev.get("thread_id"):
            st["thread_id"] = ev["thread_id"]
        elif t == "turn.completed":
            st["usage"] = ev.get("usage") or {}
        elif t == "turn.failed":
            st["status"], st["error"] = "failed", json.dumps(ev.get("error") or ev)[:2000]
        elif t == "error":
            st["error"] = str(ev.get("message") or ev)[:2000]
        elif t == "item.completed" and (ev.get("item") or {}).get("type") == "agent_message":
            txt = (ev["item"].get("text") or "").strip()
            if txt:
                st["last"] = txt
    elif backend == "antigravity":
        k = ev.get("event")
        if k == "init" and ev.get("conversation_id"):
            st["thread_id"] = ev["conversation_id"]
        elif k == "step_update":
            su = ev.get("step_update") or {}
            if su.get("step_type") == "agent_response":
                said = st.setdefault("_said", {})
                i = su.get("step_index")
                said[i] = said.get(i, "") + (su.get("text_delta") or "")
                if said[i].strip():
                    st["last"] = said[i].strip()
        elif k == "result":
            r = ev.get("result") or {}
            u = r.get("usage") or {}
            st["usage"] = dict(input_tokens=u.get("input_tokens", 0) + u.get("cache_read_tokens", 0),
                               cached_input_tokens=u.get("cache_read_tokens", 0),
                               output_tokens=u.get("output_tokens", 0),
                               reasoning_output_tokens=u.get("thinking_tokens", 0))
            said = (r.get("response") or "").strip()
            if said:
                st["last"] = said
            denied = ", ".join(sorted({d.get("action", "?") for d in r.get("denied_actions") or []}))
            if r.get("status") not in (None, "SUCCESS"):
                st["status"], st["error"] = "failed", str(r.get("error") or r.get("status"))[:2000]
            elif denied and not said:
                st["status"] = "failed"
                st["error"] = (f"Antigravity stopped the turn: the agent tried something its permissions do not "
                               f"allow ({denied}), and a headless run cannot ask. A read-only Antigravity agent "
                               "may only run commands that look (ls, cat, grep, git status ...) and `team`. Send "
                               "it on with that in mind, or widen it: team set NAME --sandbox workspace-write.")
    else:
        if ev.get("session_id"):
            st["thread_id"] = ev["session_id"]
        if t == "assistant":
            for b in (ev.get("message") or {}).get("content") or []:
                if b.get("type") == "text" and b.get("text", "").strip():
                    st["last"] = b["text"].strip()
        elif t == "result":
            u = ev.get("usage") or {}
            st["usage"] = dict(
                input_tokens=u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0)
                + u.get("cache_creation_input_tokens", 0),
                cached_input_tokens=u.get("cache_read_input_tokens", 0),
                output_tokens=u.get("output_tokens", 0), cost_usd=ev.get("total_cost_usd") or 0)
            if ev.get("result"):
                st["last"] = str(ev["result"]).strip()
            if ev.get("is_error"):
                st["status"], st["error"] = "failed", str(ev.get("result") or ev.get("subtype"))[:2000]


# ------------------------------------------------------------------ runner

def reserve_turn(name, slot, held=None):
    """reserve_turn_locked, but a busy turn-slots lock means "no slot yet": the runner waits and asks again instead
    of dying (6 Dec: with ~35 agents polling, runners hit the 10 s lock deadline, crashed, and their agents stayed
    pending with a queued brief and no runner)."""
    if held is None:
        held = {}
    try:
        return reserve_turn_locked(name, slot, held)
    except TimeoutError:
        held.setdefault("since", time.time())
        held.update(reason="turn slot")
        return False


def reserve_turn_locked(name, slot, held=None):
    """Serialize admission, including runners that have not launched their backend yet.

    First come, first served: a free slot goes to the runners that have waited longest (their turn.wait `since`).
    A runner that just finished a turn asks again with a fresh `since`, so it cannot take the slot back from agents
    already waiting (3 Dec: busy builders kept every build slot and others waited for good)."""
    if held is None:
        held = {}
    held.setdefault("since", time.time())
    if load_agent(name).get("direct"):      # outside the team: takes no slot of it and waits for none
        atomic_write(slot, json.dumps(dict(runner=os.getpid(), group="")))
        return True
    with locked(PROJECTS / current_project() / "turn-slots"):
        p = project_info()
        caps = p.get("group_caps") or {}
        total_cap = int(os.environ.get("TEAM_MAX_RUNNING") or p.get("max_running", DEFAULT_MAX_RUNNING))
        group = load_agent(name).get("group") or ""
        group_cap = caps.get(group)
        groups = []
        waiters = []
        for a in team_agents():
            other = a["name"]
            if other == name:
                continue
            reservation = read_json(agent_dir(other) / "turn.slot") or {}
            if pid_alive(reservation.get("runner")):
                groups.append(reservation.get("group") or "")
            elif active_turn(other):
                groups.append(a.get("group") or "")
            waiting = read_json(agent_dir(other) / "turn.wait") or {}
            if pid_alive(waiting.get("runner")):
                try:
                    since = float(waiting.get("since"))
                except (TypeError, ValueError):
                    since = 0
                if since < held["since"]:
                    waiters.append(waiting.get("group") or a.get("group") or "")
        group_room = group_cap is None or group_cap - groups.count(group) > waiters.count(group)
        older_with_room = sum(caps.get(w) is None or groups.count(w) < caps.get(w) for w in waiters)
        total_room = total_cap - len(groups) > older_with_room
        if not total_room or not group_room:
            held.update(reason="group cap" if not group_room else "turn slot", group=group)
            return False
        atomic_write(slot, json.dumps(dict(runner=os.getpid(), group=group)))
        return True


MARK_RE = re.compile(r"@@TEAM:([A-Za-z0-9+/=]+)@@")


def print_marker(kind, **data):
    import base64
    import uuid
    payload = dict(kind=kind, id=uuid.uuid4().hex, data=data)
    print("@@TEAM:" + base64.b64encode(json.dumps(payload).encode()).decode() + "@@")


def agent_emit(name, kind, **data):
    """An agent-side event. A read-only sandbox cannot write the file, so the
    event is printed as a marker instead and the agent's runner, which reads
    every command's output, records it."""
    try:
        return emit(name, kind, **data)
    except OSError:
        print_marker(kind, **data)
        return None


def take_markers(name, line, seen):
    """Record the events an agent printed as markers (see agent_emit)."""
    import base64
    for m in MARK_RE.finditer(line):
        try:
            p = json.loads(base64.b64decode(m.group(1)))
        except (ValueError, json.JSONDecodeError):
            continue
        if p.get("id") in seen:
            continue
        seen.add(p.get("id"))
        if p["kind"] == "remember":
            with open(agent_dir(name) / "memory.md", "a", encoding="utf-8") as f:
                f.write(f"- {p['data'].get('text', '')} ({stamp()[:10]})\n")
        elif p["kind"] == "delivered":
            record_delivery_marker(name, p["data"])
        else:
            emit(name, p["kind"], **p["data"])


def deliver_tells(name):
    """Hand this agent's messages for teammates to them, and wake them."""
    out = agent_dir(name) / "out"
    for f in list(out.glob("*-tell.json")) + list((out / "read").glob("*-tell.json")):
        ev = read_json(f)
        if not ev or ev.get("delivered"):
            continue
        to = ev.get("to")
        if to and (agent_dir(to) / "agent.json").exists():
            enqueue(to, ev.get("text", ""), sender=name)
            start_runner(to)
            ev["delivered"] = time.time()
        else:
            ev["delivered"], ev["error"] = time.time(), "no such agent"
        try:
            atomic_write(f, json.dumps(ev, indent=2))
        except OSError:
            pass


def task_thread_key(node):
    """The thread a graph task belongs to. A fix round shares its task's thread: a node titled "Fix the gate
    conditions on X" (the lead's send-conditions rounds) belongs to X, and x-r2, x-r3 to x. A node with a `thread`
    field belongs to the thread it names: a bundle of several parts is one task with one thread, and a lane fix or a
    main merge made for the bundle's branch under another id carries thread=<bundle> to stay on it. A message's node
    is {graph, id, attempt}; a bare id is accepted too."""
    graph = None
    if isinstance(node, dict):
        graph, node = node.get("graph"), node.get("id")
    if not isinstance(node, str) or not node:
        return ""
    try:
        for g in all_graphs():
            if graph and g.get("id") != graph:
                continue
            n = (g.get("nodes") or {}).get(node)
            if n:
                named = n.get("thread")
                if isinstance(named, str) and named.strip():
                    return named.strip()
                m = re.match(r"Fix the gate conditions on (\S+)", n.get("title") or "")
                if m:
                    return task_thread_key(dict(graph=g.get("id"), id=m.group(1))) if m.group(1) != node else node
                break
    except Exception:            # a graph being rewritten: fall back to the name rule
        pass
    return re.sub(r"-r\d+$", "", node)


def starts_new_thread(a, task):
    """Whether this graph task gets a fresh thread. A direct agent keeps its one thread for good (owner, 23 Dec): it is
    its memory, and Codex compacts it when it gets long."""
    return bool(task and a.get("thread_id") and a.get("thread_task") and a["thread_task"] != task and not a.get("direct"))


def drops_lost_thread(a, error):
    """Whether a thread that cannot be resumed is given up. Not a direct agent's: the failure shows, the lead decides
    (`team reset`)."""
    return bool(a.get("thread_id") and "thread/resume failed" in (error or "") and not a.get("direct"))


def run_turn(name, files, msgs, answer_receipts=()):
    a = load_agent(name)
    adir = agent_dir(name)
    backend = a.get("backend", "codex")
    n = a.get("turns", 0) + 1
    tdir = adir / "turns"
    tdir.mkdir(exist_ok=True)
    while (read_json(tdir / f"{n:04d}.meta.json") or {}).get("ended"):
        n += 1
    base = tdir / f"{n:04d}"
    # A new graph task starts a fresh thread (owner, 4 Dec: lower token cost without lowering quality). A thread that
    # carried an agent across every task since it was spawned re-sent ~315k tokens of finished work on each model call,
    # against ~22k for a fresh one. The same task, its fix rounds (<task>-r2, -r3) and lead messages with no task keep
    # the thread; the brief, the rules and the agent's memory file carry what a new task needs.
    task = next((task_thread_key(m["node"]) for m in msgs if m.get("node")), "")
    if starts_new_thread(a, task):
        a.setdefault("past_threads", []).append(a["thread_id"])
        a["thread_id"] = None
        save_agent(a)
        diagnostic("runner", "fresh thread for a new task", agent=name, task=task, previous=a.get("thread_task"))
    if task and a.get("thread_task") != task:
        a["thread_task"] = task
        save_agent(a)
    fresh = not a.get("thread_id")
    body = message_block(msgs, questions(name), backend)
    sig = rules_sig(a)
    told = a.get("rules_seen")      # a thread from before rules were tracked: tell it if it has any of its own
    if not told and (a.get("limits") or read_text(agent_rules_path(name)).strip()
                     or (NAME_RE.match(a.get("group") or "") and read_text(group_rules_path(a["group"])).strip())):
        told = "never"
    if not fresh and told and told != sig:
        body = ("## Your rules changed\n\nThese replace the rules and limits you were given earlier in this thread. "
                "Keep to them from now on.\n\n" + rules_text(a) + "\n\n---\n\n" + body)
    prompt = (preamble(a) + "\n" if fresh else "") + body
    atomic_write(base.with_suffix(".prompt.md"), prompt)
    last_path = base.with_suffix(".last.md")
    started = time.time()
    images = [p for m in msgs for p in m.get("images") or [] if Path(p).is_file()]
    meta = dict(turn=n, started=started, fresh_thread=fresh, backend=backend,
                model=model_label(a), effort=effort_label(a),
                messages=[dict(sender=m.get("sender", "lead"), text=m["text"], qid=m.get("qid"), ts=m.get("ts"),
                               images=m.get("images") or [], node=m.get("node"),
                               artifacts=[dict(id=x["id"], title=x.get("title"), entry=x.get("entry"), count=x.get("count"),
                                               preview=bool(x.get("preview")))
                                          for x in (read_json(artifacts_dir() / i / "artifact.json") for i in m.get("artifacts") or []) if x],
                               context=[dict(label=c["label"], chars=len(c["text"]), text=c["text"][:20000])
                                        for c in m.get("context") or []])
                          for m in msgs])
    atomic_write(base.with_suffix(".meta.json"), json.dumps(meta, indent=2))

    env = dict(os.environ, TEAM_AGENT=name, TEAM_PROJECT=current_project(), AGENT_TEAM_HOME=str(HOME),
               TEAM_PYTHON=sys.executable,
               PATH=str(TOOL_DIR) + os.pathsep + os.environ.get("PATH", ""))
    for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"):
        env.pop(k, None)
    # Variables the project sets for every agent (`team project set --agent-env KEY=VALUE`), e.g. a ripgrep config
    # that caps long lines, so what a tool prints stays small without relying on each agent to ask for less.
    for k, v in (project_info().get("agent_env") or {}).items():
        env[str(k)] = str(v)
    # A sandbox may run commands as another OS user; git then refuses the
    # repository ("dubious ownership") unless these folders are marked safe.
    # Git honours safe.directory only from a global or system config (not from
    # -c or GIT_CONFIG_* variables), so the agent gets its own global config
    # that includes the owner's and adds the folders it works in.
    safe = sorted({Path(a["cwd"]).as_posix(), Path(project_info().get("root") or a["cwd"]).as_posix()})
    own = Path(os.environ.get("GIT_CONFIG_GLOBAL") or Path.home() / ".gitconfig")
    gitcfg = (f"[include]\n\tpath = {own.as_posix()}\n" if own.is_file() else "") + \
        "[safe]\n" + "".join(f"\tdirectory = {d}\n" for d in safe)
    # Outside the agent's own folder, which its sandbox may write: a config it could change (core.hooksPath, a filter)
    # would run its programs outside the sandbox at a commit that the automatic review let through.
    cfgfile = current_agents().parent / "gitconfigs" / name
    cfgfile.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(cfgfile, gitcfg)
    (adir / "gitconfig").unlink(missing_ok=True)
    env["GIT_CONFIG_GLOBAL"] = str(cfgfile)
    st = dict(status="ok", error="", usage={}, last="", thread_id=a.get("thread_id"))
    rc = None
    diagnostic("runner", "turn start", agent=name, pid=os.getpid(), turn=n, backend=backend)
    lim, breaches = a.get("limits") or {}, []
    try:
        dirty_before = dirty_files(a["cwd"])     # what was already changed, so the turn is not blamed for it
    except Exception:
        dirty_before = None
    seen_marks = set()
    reported_undefined_paths = set()
    turn_over = threading.Event()

    def courier():                  # teammates get this agent's messages while its turn is still running
        while not turn_over.wait(1.0):
            try:
                deliver_tells(name)
            except Exception:
                pass
    threading.Thread(target=courier, daemon=True).start()
    try:
        budget = int(project_info().get("token_budget") or 0)
        if budget and not a.get("direct"):
            spent = sum((x.get("usage") or {}).get(k, 0) for x in team_agents() for k in ("input_tokens", "output_tokens"))
            if spent >= budget:
                raise RuntimeError(f"the project's token budget is used up ({spent:,} of {budget:,} tokens). "
                                   f"Raise it with: team project set {current_project()} --token-budget N")
        mine = sum((a.get("usage") or {}).get(k, 0) for k in ("input_tokens", "output_tokens"))
        if lim.get("token_budget") and mine >= int(lim["token_budget"]):
            raise RuntimeError(f"{name} has used its token budget ({mine:,} of {int(lim['token_budget']):,} tokens). "
                               f"Raise it with: team limit {name} --token-budget N")
        if lim.get("max_turns") and a.get("turns", 0) >= int(lim["max_turns"]):
            raise RuntimeError(f"{name} has had its {int(lim['max_turns'])} turns. Raise it with: team limit {name} --max-turns N")
        payload = prompt
        if backend == "codex":
            cmd = codex_cmd(a, last_path, images)
        elif backend == "antigravity":
            cmd = antigravity_cmd(a)
            payload = json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"
        else:
            cmd = claude_cmd(a, last_path)
        with open(base.with_suffix(".stderr.txt"), "wb") as errf:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errf,
                                    cwd=a["cwd"], env=env, creationflags=NO_WINDOW,
                                    start_new_session=os.name != "nt")
            def turn_limit(agent):      # minutes; an agent's own 0 lifts the limit (it used to fall back to the project's)
                own = agent.get("turn_timeout")
                return float(own) if own is not None else float(project_info().get("turn_timeout") or 0)
            limit = turn_limit(a)
            clock = time.monotonic()   # not `started`: that is the turn's wall-clock start, shown and compared with file times

            def watchdog():             # a turn that hangs must not hold its place in the queue for ever
                wait = limit
                while not turn_over.wait(wait * 60) and proc.poll() is None:
                    # The owner may lift or raise the limit while the turn runs (18 Dec: ui-codex-2 near 120 minutes),
                    # so read the agent's setting again before stopping the turn.
                    try:
                        now = turn_limit(load_agent(name))
                    except Exception:
                        now = limit
                    spent = (time.monotonic() - clock) / 60
                    if now <= 0:
                        return
                    if now > spent + 0.5:
                        wait = now - spent
                        continue
                    st["status"], st["error"] = "failed", f"the turn was stopped after {now:g} minutes (turn timeout)"
                    kill_tree(proc.pid)
                    return
            if limit > 0:
                threading.Thread(target=watchdog, daemon=True).start()
            proc.stdin.write(payload.encode("utf-8"))
            proc.stdin.close()
            if answer_receipts:
                with delivery_lock(name):
                    for path, ts in answer_receipts:
                        if (read_json(path) or {}).get("ts") == ts:
                            mark_delivered(path)
            atomic_write(adir / "turn.active", json.dumps(
                dict(turn=n, started=started, pid=proc.pid, runner=os.getpid())))
            with open(base.with_suffix(".events.jsonl"), "a", encoding="utf-8") as evf:
                for raw in proc.stdout:
                    line = raw.decode("utf-8", "replace").strip()
                    if not line:
                        continue
                    try:
                        ev = json.loads(line)
                    except json.JSONDecodeError:
                        ev = {"type": "raw", "text": line}
                    evf.write(json.dumps({"ts": time.time(), "event": ev}) + "\n")
                    evf.flush()
                    if "@@TEAM:" in line:
                        take_markers(name, line, seen_marks)
                    for c in event_commands(backend, ev):
                        why = command_breach(a, c)
                        if why:
                            breaches.append(dict(kind="command", what=c[:400], why=why))
                            if lim.get("on_breach") == "stop" and st["status"] == "ok":
                                st["status"], st["error"] = "failed", f"The turn was stopped: {why}. It ran: {c[:300]}"
                                kill_tree(proc.pid)
                    for path in undefined_edit_paths(a, backend, ev):
                        key = os.path.normcase(path)
                        if key in reported_undefined_paths:
                            continue
                        reported_undefined_paths.add(key)
                        breaches.append(dict(kind="path", what=path, why=UNDEFINED_PATH_BREACH))
                        if lim.get("on_breach") == "stop" and st["status"] == "ok":
                            st["status"], st["error"] = "failed", f"The turn was stopped: {UNDEFINED_PATH_BREACH} ({path})"
                            kill_tree(proc.pid)
                    before = st["thread_id"]
                    scan_event(backend, ev, st)
                    if st["thread_id"] != before:
                        cur = load_agent(name)       # the lead may have changed the model meanwhile
                        cur["thread_id"] = st["thread_id"]
                        save_agent(cur)
            rc = proc.wait()
            proc.stdout.close()
        if rc != 0 and st["status"] == "ok":
            st["status"] = "failed"
            st["error"] = (st["error"] or read_text(base.with_suffix(".stderr.txt"))[-1500:]
                           or f"{backend} exited with code {rc}")
        # Codex cannot resume a thread whose rollout is gone (gsa, 5 Dec: "thread/resume failed: no rollout found for
        # thread id ..."; later "thread/resume failed: failed to read thread: thread-store internal error: failed to
        # read session metadata"). Every later turn would fail the same way, so drop the thread: the next turn starts fresh.
        if backend == "codex" and st["status"] == "failed" and drops_lost_thread(a, st["error"]):
            cur = load_agent(name)
            if cur.get("thread_id") == a["thread_id"]:
                cur.setdefault("past_threads", []).append(cur["thread_id"])
                cur["thread_id"] = None
                save_agent(cur)
    except Exception as e:          # CLI missing, bad cwd ...
        st["status"], st["error"] = "failed", f"{type(e).__name__}: {e}"
        diagnostic("runner", "turn exception", agent=name, turn=n, level=logging.ERROR, error=e)

    turn_over.set()
    try:
        deliver_tells(name)
    except Exception:
        pass
    status = "stopped" if rc != 0 and (adir / "stop.flag").exists() else st["status"]
    active = adir / "turn.active"
    refs = {f"{ref['graph']}/{ref['id']}": ref for m in msgs if (ref := m.get("node"))}
    with locked(active):
        refs.update((read_json(active) or {}).get("resumed_tasks") or {})
        unlink_retry(active)
    last_msg = read_text(last_path).strip() or st["last"]
    if last_msg and not last_path.exists():
        atomic_write(last_path, last_msg)

    changed = []
    try:                            # what the turn really changed on disk, whatever its report says
        changed = changed_files(a["cwd"], started, dirty_before)
        breaches.extend(b for b in turn_breaches(a, changed)
                        if os.path.normcase(b["what"]) not in reported_undefined_paths)
    except Exception as e:
        print(f"scope check of {name}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        diagnostic("runner", "scope check exception", agent=name, turn=n, level=logging.ERROR, error=e)

    def short(x):
        return os.path.relpath(x, a["cwd"]) if _inside(x, a["cwd"]) else x
    for b in breaches:
        if b["kind"] == "path":
            b["what"] = short(b["what"])

    meta.update(ended=time.time(), status=status, usage=st["usage"], error=st["error"],
                changed=[short(x) for x in changed][:300], breaches=breaches[:30], graph_tasks=list(refs.values()))
    atomic_write(base.with_suffix(".meta.json"), json.dumps(meta, indent=2))
    diagnostic("runner", "turn end", agent=name, pid=os.getpid(), turn=n, status=status,
               seconds=int(meta["ended"] - started), exit_code=rc)
    for nd in refs.values():
        try:
            dag_turn_done(nd["graph"], nd["id"], name, status, last_msg, n, st["error"], breaches,
                          attempt=nd.get("attempt"), advance=False)
        except Exception as e:
            diagnostic("runner", "task attachment exception", agent=name, turn=n, graph=nd["graph"], task=nd["id"],
                       level=logging.ERROR, error=e)

    a = load_agent(name)            # the thread id was saved during the turn
    a["turns"] = n
    a["last_status"] = status
    a["last_activity"] = time.time()
    a["rules_seen"] = sig
    a["last_breaches"] = breaches[:30]
    if breaches:
        a["breaches"] = a.get("breaches", 0) + len(breaches)
    tot = a.setdefault("usage", {})
    for k, v in st["usage"].items():
        if isinstance(v, (int, float)):
            tot[k] = tot.get(k, 0) + v
    save_agent(a)
    done = adir / "queue" / "done"
    done.mkdir(exist_ok=True)
    for f in files:
        try:
            os.replace(f, done / f"{n:04d}-{f.name}")
        except OSError:
            pass
    emit(name, "turn_done" if status == "ok" else "turn_" + status, turn=n,
         seconds=int(time.time() - started), usage=st["usage"], text=last_msg, error=st["error"],
         open_questions=sorted(open_questions(name)))
    if breaches:
        emit(name, "guard", turn=n, breaches=breaches[:30],
             text=f"{name} tripped {len(breaches)} of its limits in turn {n} (done, or tried and blocked): "
             + "; ".join(f"{b['what']} ({b['why']})" for b in breaches[:6]))
    if refs:
        dag_advance()
    return status


def next_turn_messages(name):
    """A queued message starts a turn. Any deferred answers ride along in that turn."""
    files, msgs, receipts = [], [], []
    with delivery_lock(name):
        answers = agent_dir(name) / "answers"
        for f in pending(name):
            m = read_json(f)
            if not m:
                continue
            if m.get("qid") and (answers / f"{m['qid']}.consumed").exists():
                archive_message(f, "consumed")
                continue
            files.append(f)
            msgs.append(m)
        if msgs:
            queued = {m.get("qid") for m in msgs}
            for path, answer in waiting_answers(name):
                if path.stem not in queued:
                    msgs.append(dict(answer, qid=path.stem, sender="lead"))
                receipts.append((path, answer["ts"]))
    return files, msgs, receipts


def cmd_run(args):
    name = args.name
    diagnostic("runner", "runner start", agent=name, pid=os.getpid())
    reason = "exception"
    try:
        reason = run_agent(name)
    except BaseException as e:
        diagnostic("runner", "runner exception", agent=name, pid=os.getpid(), level=logging.ERROR, error=e)
        raise
    finally:
        diagnostic("runner", "runner exit", agent=name, pid=os.getpid(), reason=reason)


DIRECT_IDLE_TURNS = 2                # a direct agent is sent on this often in a row without any change in its files
DIRECT_DONE = re.compile(r"^[\s*#`>_]*(READY|SAVED)\b")
DIRECT_GO_ON = """(Automatic message from the team app.) Your turn ended, but the bundle is not finished: a finished one ends \
with a report that starts with `READY:`. Go on now: read `.notes/state.md`, `git status`, and do the next step until the \
part is built, tested and committed; then its PART note and the next part. An unfinished draft or a failing test is no \
reason to end a turn, and work that is left is not a blocker. You are blocked only when nothing in the whole bundle can be \
done without an answer: then ask with `team ask` first and end with a report that starts with `BLOCKED:`."""


def work_fingerprint(cwd):
    """Changes whenever the agent's work does: its commit, or any changed or new file that git does not ignore."""
    import hashlib
    h = hashlib.sha1()
    for args in (["rev-parse", "HEAD"], ["diff", "HEAD"], ["ls-files", "-o", "--exclude-standard"]):
        r = subprocess.run(["git", "-C", str(cwd)] + args, capture_output=True, creationflags=NO_WINDOW)
        h.update(r.stdout)
    for rel in r.stdout.decode("utf-8", "replace").splitlines():
        try:
            st = (Path(cwd) / rel).stat()
            h.update(f"{rel} {st.st_size} {st.st_mtime_ns}".encode("utf-8"))
        except OSError:
            pass
    return h.hexdigest()


def send_on(name):
    """A direct agent that ends its turn in the middle of its bundle is sent on by itself, as a person would do with
    "go on" (owner, 23 Dec: it must be able to do long tasks). Not when it reports READY, waits for an answer (the word
    BLOCKED without an open question does not count: its first one listed only unfinished work) or has a message; and not again when its files stayed the same for DIRECT_IDLE_TURNS such turns."""
    a = load_agent(name)
    if not a.get("direct") or any((agent_dir(name) / "queue").glob("*.json")) or not (Path(a["cwd"]) / ".git").exists():
        return False
    last = read_text(agent_dir(name) / "turns" / f"{a.get('turns', 0):04d}.last.md")
    answered = agent_dir(name) / "answers"
    if DIRECT_DONE.match(last) or any(not (answered / f"{q}.json").exists() and not (answered / f"{q}.consumed").exists()
                                      for q in questions(name)):
        return False
    path = agent_dir(name) / "sent-on.json"
    old, now = read_json(path) or {}, work_fingerprint(a["cwd"])
    idle = old.get("idle", 0) + 1 if old.get("work") == now else 0
    if idle >= DIRECT_IDLE_TURNS:
        diagnostic("runner", "direct agent not sent on: no change in its files", agent=name, idle=idle)
        return False
    atomic_write(path, json.dumps(dict(work=now, idle=idle, ts=time.time())))
    enqueue(name, DIRECT_GO_ON)
    diagnostic("runner", "direct agent sent on", agent=name, idle=idle)
    return True


def run_agent(name):
    adir = agent_dir(name)
    lock = adir / "runner.lock"
    deadline = time.time() + 5
    while True:                      # one runner per agent
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, json.dumps({"pid": os.getpid(), "ts": time.time()}).encode())
            os.close(fd)
            break
        except FileExistsError:
            holder = read_json(lock) or {}
            if not pid_alive(holder.get("pid")):
                try:
                    lock.unlink()
                except OSError:
                    pass
                continue
            if time.time() > deadline:
                return "another runner owns the agent"
            time.sleep(0.3)
    try:
        (adir / "stop.flag").unlink(missing_ok=True)
        slot = adir / "turn.slot"
        while True:
            files, msgs, receipts = next_turn_messages(name)
            if not msgs:
                return "queue empty"
            held = {}
            while not (adir / "stop.flag").exists() and not reserve_turn(name, slot, held):
                # Held by a turn or group cap: say so, so the agent is not shown as working meanwhile.
                if not (adir / "turn.wait").exists():
                    atomic_write(adir / "turn.wait", json.dumps(dict(runner=os.getpid(), **held)))
                    diagnostic("runner", "waiting for turn", agent=name, pid=os.getpid(), **held)
                time.sleep(5)
            unlink_retry(adir / "turn.wait")
            if (adir / "stop.flag").exists():
                return "stopped before turn"
            try:
                status = run_turn(name, files, msgs, receipts)
            finally:
                unlink_retry(slot)
            if status != "ok":
                return f"turn {status}"
            send_on(name)
    finally:
        try:
            unlink_retry(adir / "turn.wait")
            unlink_retry(adir / "turn.slot")
            lock.unlink()
        except OSError:
            pass


# ----------------------------------------------------------- lead commands

def make_worktree(name, branch=None):
    """A git worktree of the project for one agent, outside the repository, on its own branch."""
    root = project_info()["root"]
    wt = PROJECTS / current_project() / "worktrees" / name
    if wt.exists():
        die(f"{wt} already exists; remove it (git worktree remove) or pass --cwd instead")
    wt.parent.mkdir(parents=True, exist_ok=True)
    branch = branch or f"team/{name}"
    git = ["git", "-C", root, "worktree", "add"]
    try:
        r = subprocess.run(git + ["-b", branch, str(wt)], capture_output=True, text=True, creationflags=NO_WINDOW)
        if r.returncode:             # the branch exists already: check it out there
            r = subprocess.run(git + [str(wt), branch], capture_output=True, text=True, creationflags=NO_WINDOW)
    except OSError as e:
        die(f"git is needed for --worktree: {e}")
    if r.returncode:
        die(f"could not create a worktree for {name}: {(r.stderr or r.stdout).strip()[-400:]}")
    return wt


def create_agent(name, text, backend="codex", role="", cwd=None, model=None, effort=None,
                 sandbox="workspace-write", network=False, add_dirs=(), mcp=(), group="", worktree=None,
                 turn_timeout=None, context=None, images=None, node=None, artifacts=None, rules=None, limits=None,
                 read_dirs=(), direct=False, mcp_tools=()):
    """Register an agent and give it its first brief. Dies with a message if it cannot."""
    if not NAME_RE.match(name or ""):
        die("agent names are lowercase letters, digits and dashes (max 31)")
    if name in RESERVED:
        die(f"{name!r} cannot be an agent's name")
    if backend not in BACKENDS:
        die(f"backends are: {', '.join(BACKENDS)}")
    if sandbox not in SANDBOXES:
        die(f"sandboxes are: {', '.join(SANDBOXES)}")
    adir = agent_dir(name)
    if (adir / "agent.json").exists():
        die(f"agent {name!r} already exists (team send {name} ..., or team rm {name})")
    proj = project_info()            # the project's defaults apply where the lead names no model or effort
    allowed = proj.get("allowed_backends")
    if allowed and backend not in allowed:
        die(f"project {current_project()} allows only these backends: {', '.join(allowed)} "
            f"(change with: team project set {current_project()} --backends ...)")
    if cwd and not Path(cwd).resolve().is_dir():
        die(f"working directory does not exist: {Path(cwd).resolve()}")
    read_dirs = [str(Path(d).resolve()) for d in (read_dirs or [])]
    for d in read_dirs:
        if not Path(d).is_dir():
            die(f"read-only folder does not exist: {d}")
    why = policy_refusal(sandbox, network, model or (proj.get("default_models") or {}).get(backend), new_agent=True,
                         direct=direct)
    if why:
        refuse_or_ask(why, f"{actor()} wants to start the agent {name} ({backend}, {sandbox}{', with network' if network else ''})",
                      dict(do="spawn", name=name, text=text, context=context, images=images, artifacts=artifacts, node=node,
                           options=dict(backend=backend, role=role, cwd=str(cwd) if cwd else None, model=model, effort=effort,
                                        sandbox=sandbox, network=bool(network), add_dirs=list(add_dirs or []), mcp=list(mcp or []),
                                        group=group, worktree=worktree, turn_timeout=turn_timeout, rules=rules, limits=limits,
                                        read_dirs=read_dirs, direct=bool(direct), mcp_tools=list(mcp_tools or []))))
    if worktree is not None:
        cwd = make_worktree(name, worktree or None)
    cwd = Path(cwd or proj["root"]).resolve()
    if not cwd.is_dir():
        die(f"working directory does not exist: {cwd}")
    adir.mkdir(parents=True, exist_ok=True)
    a = dict(name=name, role=role or "", backend=backend,
             model=model or (proj.get("default_models") or {}).get(backend) or "",
             effort=effort or proj.get("default_effort") or "medium", cwd=str(cwd), sandbox=sandbox,
             network=bool(network), add_dirs=[str(Path(d).resolve()) for d in (add_dirs or [])],
             mcp=list(mcp or []), group=group or "", thread_id=None, turns=0, created=time.time(),
             last_activity=time.time(), usage={})
    if worktree is not None:
        a["worktree"] = str(cwd)
    if turn_timeout:
        a["turn_timeout"] = turn_timeout
    if direct:                       # triggered by the lead alone: own rules, own tab, no time limit per turn
        a["direct"] = True
        a.setdefault("turn_timeout", 0)
    if limits:
        a["limits"] = limits
    if read_dirs:
        a["read_dirs"] = read_dirs
    if mcp_tools:
        a["mcp_tools"] = list(mcp_tools)
    save_agent(a)
    if rules and rules.strip():
        atomic_write(agent_rules_path(name), rules.strip() + "\n")
    (adir / "memory.md").touch()
    enqueue(name, text, context=context, images=images, node=node, artifacts=artifacts)
    start_runner(name)
    return a


def cmd_spawn(args):
    text = text_arg(args)
    context, images = gather_context(args), gather_images(args)
    arts = gather_artifacts(getattr(args, "artifact", None))
    g = lambda k: getattr(args, k, None)
    rules = "\n".join(([Path(g("rules")).read_text(encoding="utf-8-sig").strip()] if g("rules") else [])
                      + [f"- {r}" for r in g("rule") or []])
    limits = set_limits({}, add=dict(allow_paths=g("allow_path"), deny_paths=g("deny_path"), deny_commands=g("deny_command")),
                        token_budget=g("token_budget"), max_turns=g("max_turns"), on_breach=g("on_breach")).get("limits")
    a = create_agent(args.name, text, backend=args.backend, role=args.role, cwd=args.cwd, model=args.model,
                     effort=args.effort, sandbox=args.sandbox, network=args.network, add_dirs=args.add_dir,
                     mcp=args.mcp, group=args.group, worktree=args.worktree, turn_timeout=args.turn_timeout,
                     context=context, images=images, artifacts=arts, rules=rules, limits=limits,
                     read_dirs=g("read_dir"), direct=bool(g("direct")), mcp_tools=g("mcp_tool"))
    extra =(f", {len(context)} context item(s)" if context else "") + (f", {len(images)} image(s)" if images else "") \
        + (f", artifact(s) {', '.join(arts)}" if arts else "")
    print(f"spawned {a['name']} ({a['backend']}, {a['sandbox']}, cwd {a['cwd']}{extra}). Follow with: team wait")
    if not a.get("direct"):         # a direct agent takes no graph tasks, so it moves no graph
        dag_advance()


def keep_lead_word(agent, title, text):
    """A direct agent works for hours in one chat, and each compaction drops what the lead said: codex-3 asked an answered
    question again 17 minutes later (23 Dec). So every answer and message also goes into its notes, word for word."""
    if not agent.get("direct"):
        return
    path = Path(agent["cwd"]) / ".notes" / "lead-answers.md"
    try:
        path.parent.mkdir(exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"\n## {time.strftime('%d %b %H:%M')} {' '.join(title.split())[:160]}\n\n{text.strip()}\n")
    except OSError as e:                         # the message itself must still go out
        diagnostic("runner", "lead's words not kept in the notes", agent=agent["name"], reason=str(e))


def cmd_send(args):
    a = load_agent(args.name)
    arts = gather_artifacts(getattr(args, "artifact", None))
    context, images = gather_context(args), gather_images(args)
    text = text_arg(args)
    enqueue(args.name, text, context=context, images=images, artifacts=arts)
    keep_lead_word(a, "Message: " + text.strip().split("\n")[0], text)
    start_runner(args.name)
    t = active_turn(args.name)
    delivery = "delivered at its next team call or when it ends" if not (arts or context or images) else "delivered when it ends"
    print(f"queued for {args.name}" + (f" with artifact(s) {', '.join(arts)}" if arts else "")
          + (f" (turn {t['turn']} is running; {delivery})" if t else ""))


def cmd_broadcast(args):
    """The same message to every agent, or to every agent of one group."""
    text = text_arg(args)
    names = [a["name"] for a in all_agents() if not args.group or a.get("group") == args.group]
    if not names:
        die("no agents" + (f" in group {args.group!r}" if args.group else "") + " (see: team list)")
    for n in names:
        enqueue(n, text)
        start_runner(n)
    print(f"queued for {len(names)} agent(s): {', '.join(names)}")


def cmd_answer(args):
    name = args.name
    a = load_agent(name)
    qid = args.qid.strip().upper()
    if qid.isdigit():                       # "12" means Q12
        qid = f"Q{qid}"
    text = text_arg(args)
    answer = agent_dir(name) / "answers" / f"{qid}.json"
    later = getattr(args, "later", False)
    with delivery_lock(name):
        open_ids = sorted(open_questions(name))
        if qid not in open_ids:
            diagnostic("runner", "answer refused", agent=name, reason="question is not open",
                       qid=qid if re.fullmatch(r"Q[0-9]+", qid) else None, open_ids=open_ids)
            die(f"{name} has no open question {qid} (open: {', '.join(open_ids) or 'none'})")
        asked = str((open_questions(name).get(qid) or {}).get("text") or "").strip()
        for f in pending(name):
            if (read_json(f) or {}).get("qid") == qid:
                archive_message(f, "superseded")
        atomic_write(answer, json.dumps(dict(qid=qid, text=text, ts=time.time()), indent=2))
        answer.with_suffix(".consumed").unlink(missing_ok=True)
        if not later:
            enqueue(name, text, qid=qid)
    keep_lead_word(a, f"{qid}: {asked}", (f"You asked: {asked}\n\n" if asked else "") + f"Answer: {text.strip()}")
    log_answer_on_task(name, qid, text)
    diagnostic("runner", "answer recorded", agent=name, qid=qid, later=later)
    if later:
        print(f"answer to {qid} recorded for {name} without waking it")
        return
    start_runner(name)
    print(f"answer to {qid} sent to {name}")


def log_answer_on_task(name, qid, text):
    """Record an answer on its named blocker or the agent's current assignment."""
    with graph_lock():
        tasks = [(g, n) for g in all_graphs() for n in g["nodes"].values()
                 if n.get("agent") == name and n.get("status") in ("running", "blocked")]
        question = re.compile(rf"\b{re.escape(qid)}\b", re.I)
        matched = []
        for g, n in tasks:
            if n["status"] == "blocked":
                block = next((h for h in reversed(n.get("history") or []) if h["status"] != "note"), {})
                if block.get("status") == "blocked" and question.search(block.get("note") or ""):
                    matched.append((g, n))
        if not matched and (turn := active_turn(name)):
            meta = read_json(agent_dir(name) / "turns" / f"{turn['turn']:04d}.meta.json") or {}
            refs = [m.get("node") for m in meta.get("messages") or []]
            refs.extend((turn.get("resumed_tasks") or {}).values())
            assigned = {(ref["graph"], ref["id"]) for ref in refs if ref}
            matched = [(g, n) for g, n in tasks if (g["id"], n["id"]) in assigned]
        if not matched and len(tasks) == 1:
            matched = tasks
        changed = {}
        for g, n in matched:
            node_log(n, "note", f"Answer to {qid}: {text}", by="lead")
            changed[g["id"]] = g
        for g in changed.values():
            save_graph(g)


def fmt_usage(u):
    if not u:
        return "-"
    k = lambda v: f"{v / 1000:.0f}k" if v >= 1000 else str(int(v))
    return f"{k(u.get('input_tokens', 0))} in / {k(u.get('output_tokens', 0))} out"


def cmd_list(args):
    agents = all_agents()
    if not agents:
        print(f"no agents in {current_project()} yet (team spawn NAME --role ... TEXT)")
        return
    want = getattr(args, "group", None)
    if want:
        agents = [a for a in agents if a.get("group") == want]
    rows = [("NAME", "GROUP", "STATE", "TURNS", "BACKEND", "MODEL", "SANDBOX", "ACTIVE", "TOKENS", "OPEN Q", "ROLE")]
    for a in agents:
        rows.append((a["name"], a.get("group") or "-", state_of(a, show_quiet=True)[1], str(a.get("turns", 0)), a.get("backend", "codex"),
                     a.get("model") or "(default)", a["sandbox"], age(a.get("last_activity")),
                     fmt_usage(a.get("usage")), ",".join(sorted(open_questions(a["name"]))) or "-",
                     (a.get("role") or "")[:40]))
    w = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    for r in rows:
        print("  ".join(c.ljust(w[i]) for i, c in enumerate(r)).rstrip())


def indent(t, pad="  "):
    return "\n".join(pad + l for l in str(t).splitlines())


def print_event(ev):
    k, name = ev["kind"], ev["agent"]
    head = f"[{stamp(ev['ts'])}] {name}"
    if k == "question":
        print(f"{head} · QUESTION {ev['qid']}\n{indent(ev['text'])}\n  -> team answer {name} {ev['qid']} \"...\"")
    elif k == "note":
        print(f"{head} · note\n{indent(ev['text'])}")
    elif k == "tell":
        print(f"{head} -> {ev.get('to')} · message between agents\n{indent(ev.get('text', ''))}")
    elif k == "guard":
        print(f"{head} · GUARDRAIL" + (f" · turn {ev['turn']}" if ev.get("turn") else "") + f"\n{indent(ev.get('text', ''))}")
        for b in ev.get("breaches") or []:
            print(f"    - {b.get('kind')}: {b.get('what')}  ({b.get('why')})")
    elif k == "request":
        print(f"{head} · REQUEST {ev.get('id')} {ev.get('status')}\n{indent(ev.get('text', ''))}")
    elif k == "owner_note":
        print(f"{head} · NOTE FROM THE OWNER (sent from the dashboard)\n{indent(ev.get('text', ''))}")
    elif k == "owner_did":
        print(f"{head} · on the dashboard\n{indent(ev.get('text', ''))}")
    elif k == "spec":
        print(f"{head} · SPEC {ev.get('change')} -> {ev.get('stage')}\n{indent(ev.get('text', ''))}")
    elif k == "dag":
        print(f"{head} · GRAPH {ev.get('graph')} · task {ev.get('node')} -> {ev.get('status')}\n{indent(ev.get('text', ''))}")
    elif k.startswith("turn_"):
        label = {"turn_done": "DONE", "turn_failed": "FAILED", "turn_stopped": "STOPPED"}.get(k, k)
        extra = f" · open questions: {', '.join(ev['open_questions'])}" if ev.get("open_questions") else ""
        print(f"{head} · TURN {ev['turn']} {label} ({ev.get('seconds', 0)}s, {fmt_usage(ev.get('usage'))}){extra}")
        if ev.get("error") and k != "turn_done":
            print(indent("error: " + ev["error"]))
        if ev.get("text"):
            print(indent(ev["text"]))
    else:
        print(f"{head} · {k}\n{indent(json.dumps(ev))}")
    print()


def cmd_inbox(args):
    evs = unread_events()
    if not evs:
        print("inbox empty")
    for _, ev in evs:
        print_event(ev)
    if not args.peek:
        mark_read([f for f, _ in evs])
    busy = [a["name"] for a in all_agents() if runner_pid(a["name"])]
    if busy:
        print("still working: " + ", ".join(busy))


def cmd_wait(args):
    deadline = time.time() + args.timeout
    news = lambda: any(ev["kind"] != "tell" for _, ev in unread_events())   # teammates' chatter does not wake the lead
    while True:
        if news():
            time.sleep(1.5)          # let a burst land together
            cmd_inbox(argparse.Namespace(peek=False))
            return
        if not any(runner_pid(a["name"]) for a in all_agents()):
            time.sleep(1)
            if news():
                continue
            print("nothing is running and the inbox is empty")
            sys.exit(4)
        if time.time() > deadline:
            print(f"no news after {args.timeout}s; still working: "
                  + ", ".join(a["name"] for a in all_agents() if runner_pid(a["name"])))
            sys.exit(3)
        time.sleep(1)


# -------------------------------------------------------------- transcript

def _short(v, n=4000):
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + f"\n… (+{len(s) - n} characters)"


def entry_output(value, limit, mode):
    if mode is None:
        return {"output": _short(value, limit)}
    body = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    if mode == "full":
        return {"output": body}
    return {"output": _short(body, 1500), "output_truncated": len(body) > 1500}


# Codex runs a model's steps as small scripts: `exec` is the script around them, `wait` waits for one that still runs.
# What happens inside (commands, edits, MCP calls) comes as events of its own, so the wrapper itself says nothing
# (owner, 23 Dec: "I keep seeing Called tool_call({"tool": "exec"})"). One that failed is still shown.
CODEX_WRAPPERS = ("exec", "wait")


def codex_entries(recs, output_mode=None):
    out, by_id = [], {}
    for rec in recs:
        ev, ts = rec.get("event") or {}, rec.get("ts")
        t = ev.get("type")
        if t == "turn.failed":
            out.append(dict(ts=ts, kind="error", text=json.dumps(ev.get("error") or ev)))
            continue
        if t not in ("item.started", "item.updated", "item.completed"):
            continue
        it = ev.get("item") or {}
        it_t, done = it.get("type"), t == "item.completed"
        e = None
        if it_t == "agent_message":
            if (it.get("text") or "").strip():
                e = dict(kind="message", text=it["text"].strip())
        elif it_t == "reasoning":
            if (it.get("text") or "").strip():
                e = dict(kind="thinking", text=it["text"].strip())
        elif it_t == "command_execution":
            code = it.get("exit_code")
            e = dict(kind="command", command=it.get("command", ""),
                     exit_code=code, state="running" if not done else ("done" if code in (0, None) else "failed"),
                     **entry_output((it.get("aggregated_output") or "").rstrip(), 6000, output_mode))
        elif it_t == "file_change":
            e = dict(kind="edit", state="done" if done else "running",
                     changes=[dict(path=c.get("path", ""), kind=c.get("kind", "")) for c in it.get("changes") or []])
        elif it_t == "todo_list":
            e = dict(kind="todo", items=[dict(text=i.get("text", ""), done=bool(i.get("completed")))
                                         for i in it.get("items") or []])
        elif it_t == "web_search":
            e = dict(kind="search", text=it.get("query", ""))
        elif it_t == "mcp_tool_call":
            e = dict(kind="tool", name=f"{it.get('server', '')}.{it.get('tool', '')}",
                     args=_short(it.get("arguments") or "", 1500), state="running" if not done else ("failed" if it.get("error") else "done"),
                     **entry_output(it.get("result") or "", 3000, output_mode))
        elif it_t == "error":
            msg = str(it.get("message") or "")
            # Codex's own notices about its config and about a model switch are not errors.
            if "unrecognized configuration settings" not in msg and "session was recorded with model" not in msg:
                e = dict(kind="error", text=msg)
        elif it_t == "tool_call" and it.get("tool") in CODEX_WRAPPERS and not it.get("error") and it.get("status") != "failed":
            continue
        elif it_t:
            e = dict(kind="tool", name=it_t, args=_short({k: v for k, v in it.items() if k not in ("id", "type")}, 1500),
                     output="", state="done" if done else "running")
        if not e:
            continue
        if done:
            e["ended"] = ts
        iid = it.get("id")
        if iid and iid in by_id:
            by_id[iid].update(e)
        else:
            e["ts"] = ts
            out.append(e)
            if iid:
                by_id[iid] = e
    return out


def claude_entries(recs, output_mode=None):
    out, by_id = [], {}
    partial = {}                    # text and thinking still being written, by block index
    for rec in recs:
        ev, ts = rec.get("event") or {}, rec.get("ts")
        t = ev.get("type")
        content = (ev.get("message") or {}).get("content")
        if t == "stream_event":
            se = ev.get("event") or {}
            st, idx = se.get("type"), se.get("index")
            if st == "message_start":
                partial = {}
            elif st == "content_block_start":
                cb = se.get("content_block") or {}
                if cb.get("type") in ("text", "thinking"):
                    partial[idx] = dict(ts=ts, kind="message" if cb["type"] == "text" else "thinking",
                                        text=cb.get("text") or cb.get("thinking") or "", streaming=True)
            elif st == "content_block_delta" and idx in partial:
                d = se.get("delta") or {}
                partial[idx]["text"] += d.get("text") or d.get("thinking") or ""
            continue
        if t == "assistant" and isinstance(content, list):
            for b in content:           # the finished block replaces its streamed copy
                want = {"text": "message", "thinking": "thinking"}.get(b.get("type"))
                for i in sorted(partial):
                    if partial[i]["kind"] == want:
                        del partial[i]
                        break
        if t == "result":
            partial = {}
        if t == "assistant" and isinstance(content, list):
            for b in content:
                bt = b.get("type")
                if bt == "text" and b.get("text", "").strip():
                    out.append(dict(ts=ts, kind="message", text=b["text"].strip()))
                elif bt == "thinking" and b.get("thinking", "").strip():
                    out.append(dict(ts=ts, kind="thinking", text=b["thinking"].strip()))
                elif bt == "tool_use":
                    inp = b.get("input") or {}
                    if b.get("name") == "Bash":
                        e = dict(kind="command", command=inp.get("command", ""), output="", exit_code=None, state="running")
                    elif b.get("name") in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
                        e = dict(kind="edit", state="running",
                                 changes=[dict(path=inp.get("file_path", ""), kind=b["name"].lower())])
                    elif b.get("name") == "TodoWrite":
                        e = dict(kind="todo", items=[dict(text=i.get("content", ""), done=i.get("status") == "completed")
                                                     for i in inp.get("todos") or []])
                    else:
                        e = dict(kind="tool", name=b.get("name", ""), args=_short(inp, 1500), output="", state="running")
                    e["ts"] = ts
                    out.append(e)
                    by_id[b.get("id")] = e
        elif t == "user" and isinstance(content, list):
            for b in content:
                if b.get("type") == "tool_result" and b.get("tool_use_id") in by_id:
                    e = by_id[b["tool_use_id"]]
                    c = b.get("content")
                    if isinstance(c, list):
                        c = "\n".join(x.get("text", "") for x in c if isinstance(x, dict))
                    e["ended"] = ts
                    if e["kind"] != "todo":
                        e["state"] = "failed" if b.get("is_error") else "done"
                    if e["kind"] in ("command", "tool"):
                        e.update(entry_output(c or "", 6000, output_mode))
        elif t == "result" and ev.get("is_error"):
            out.append(dict(ts=ts, kind="error", text=str(ev.get("result") or ev.get("subtype"))))
    return out + [partial[i] for i in sorted(partial) if partial[i]["text"].strip()]


AGY_EDITS = ("write_file", "write_to_file", "replace_file_content", "multi_replace_file_content",
             "sed_file", "notebook_edit")


def antigravity_entries(recs, output_mode=None):
    out, by_step = [], {}
    for rec in recs:
        ev, ts = rec.get("event") or {}, rec.get("ts")
        k = ev.get("event")
        if k == "result":
            r = ev.get("result") or {}
            for e in out:
                e.pop("streaming", None)
            if r.get("status") not in (None, "SUCCESS"):
                out.append(dict(ts=ts, kind="error", text=str(r.get("error") or r.get("status"))))
            continue
        if k != "step_update":
            continue
        su = ev.get("step_update") or {}
        i, typ = su.get("step_index"), su.get("step_type")
        over = su.get("state") in ("DONE", "ERROR")
        e = by_step.get(i)
        if typ == "tool":
            info = su.get("tool_info") or {}
            name, par = su.get("tool_name") or info.get("name") or "tool", info.get("parameters") or {}
            if e is None:
                if name == "run_command":
                    e = dict(kind="command", command=par.get("CommandLine", ""), output="", exit_code=None, state="running")
                elif name in AGY_EDITS:
                    path = par.get("Path") or par.get("TargetFile") or par.get("AbsolutePath") or ""
                    e = dict(kind="edit", state="running", changes=[dict(path=path, kind=name)])
                elif name == "search_web":
                    e = dict(kind="search", text=str(par.get("query") or par.get("Query") or ""))
                else:
                    if name == "call_mcp_tool":
                        name = ".".join(str(x) for x in (par.get("ServerName"), par.get("ToolName")) if x) or name
                    e = dict(kind="tool", name=name, args=_short(par, 1500), output="", state="running")
                e["ts"] = ts
                by_step[i] = e
                out.append(e)
            if over:
                e["ended"] = ts
                err = (info.get("error") or {}).get("message") if isinstance(info.get("error"), dict) else info.get("error")
                text = str(info.get("output") or "")
                if e["kind"] == "command":
                    m = re.search(r"exited with code (-?\d+)", text)
                    code = int(m.group(1)) if m else None
                    body = text.split("Command output:\n", 1)[-1]
                    e.update(exit_code=code, state="failed" if err or code not in (0, None) else "done",
                             **entry_output(str(err or body).rstrip(), 6000, output_mode))
                elif e["kind"] == "tool":
                    e.update(state="failed" if err else "done", **entry_output(str(err or text), 3000, output_mode))
                elif e["kind"] == "edit":
                    e["state"] = "failed" if err else "done"
        elif typ in ("agent_response", "thinking", "planner_response"):
            if e is None:
                e = dict(ts=ts, kind="thinking" if typ == "thinking" else "message", text="", streaming=True)
                by_step[i] = e
                out.append(e)
            e["text"] += su.get("text_delta") or su.get("thinking_delta") or ""
            if over:
                e.pop("streaming", None)
    return [e for e in out if e["kind"] not in ("message", "thinking") or e["text"].strip()]


def event_records(lines):
    for line in lines:
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(rec, dict) and isinstance(rec.get("event"), dict):
            yield rec


def parse_turn_entries(recs, backend, output_mode=None):
    entries = {"codex": codex_entries, "antigravity": antigravity_entries}.get(backend, claude_entries)(recs, output_mode)
    for e in entries:
        if e.get("output") and "@@TEAM:" in e["output"]:
            e["output"] = MARK_RE.sub("(passed on by the team tool)", e["output"])
    return entries


def turn_entries(events_path, backend, output_mode=None):
    try:
        with events_path.open(encoding="utf-8", errors="replace") as stream:
            return parse_turn_entries(event_records(stream), backend, output_mode)
    except OSError:
        return []


def tail_event_batches(path, size):
    """Yield batches of complete JSONL records from the end, oldest first within each batch."""
    with path.open("rb") as f:
        fragments = []
        end = size
        while end:
            start = max(0, end - 32768)
            f.seek(start)
            first, *lines = f.read(end - start).split(b"\n")
            end = start
            if lines:
                lines[-1] += b"".join(reversed(fragments))
                fragments = []
            fragments.append(first)
            if not start:
                lines.insert(0, b"".join(reversed(fragments)))
            yield list(event_records(line.decode("utf-8", "replace") for line in lines))


def event_has_activity(rec, backend):
    ev = rec["event"]
    if backend == "codex":
        kind = (ev.get("item") or {}).get("type")
        if ev.get("type") == "item.updated" and kind not in ("agent_message", "reasoning"):
            return False
        if ev.get("type") in ("item.started", "item.updated", "item.completed") and kind == "reasoning":
            return True
    elif backend == "antigravity":
        step = ev.get("step_update") or {}
        if ev.get("event") == "step_update" and step.get("step_type") == "thinking":
            return True
    else:
        # Stream deltas and tool results can occur well after the block they refer to.
        if ev.get("type") == "stream_event":
            stream = ev.get("event") or {}
            block = stream.get("content_block") or {}
            delta = stream.get("delta") or {}
            return (block.get("type") in ("tool_use", "thinking", "redacted_thinking")
                    or bool(delta.get("thinking") or (delta.get("text") or "").strip()
                            or (block.get("text") or "").strip()))
        content = (ev.get("message") or {}).get("content")
        if isinstance(content, list):
            if ev.get("type") == "user":
                return any(b.get("type") == "tool_result" for b in content)
            if ev.get("type") == "assistant" and any(
                    b.get("type") in ("thinking", "redacted_thinking") for b in content):
                return True
    return any(e["kind"] != "error" for e in parse_turn_entries([rec], backend))


def event_token_usage(ev, backend):
    usage = ev.get("usage")
    if backend == "claude":
        stream = ev.get("event") or {}
        usage = usage or stream.get("usage") or (stream.get("message") or ev.get("message") or {}).get("usage")
    elif backend == "antigravity":
        usage = usage or (ev.get("result") or {}).get("usage")
    return {k: v for k, v in (usage or {}).items() if k.endswith("_tokens") and isinstance(v, (int, float))}


@lru_cache(maxsize=128)
def tail_activity(path, backend, size, mtime_ns):
    """Find the last progress and the latest transcript entry, reusing the result for an unchanged log."""
    latest, entry = None, None
    usage, resolved = {}, set()
    for batch in tail_event_batches(path, size):
        if entry is None:
            entries = parse_turn_entries(batch, backend)
            if entries:
                entry = entries[-1]
        for rec in reversed(batch):
            ts = rec.get("ts")
            if not isinstance(ts, (int, float)):
                continue
            if latest is None and event_has_activity(rec, backend):
                latest = ts
            # Walk equal samples backwards to the timestamp at which each counter changed.
            for key, value in event_token_usage(rec["event"], backend).items():
                if key in resolved:
                    continue
                if key in usage and usage[key][0] != value:
                    latest = max(latest or 0, usage.pop(key)[1])
                    resolved.add(key)
                else:
                    usage[key] = value, ts
            if latest is not None and ts <= latest and all(t <= latest for _, t in usage.values()):
                return latest, entry
    samples = [t for v, t in usage.values() if v]
    if latest is not None:
        samples.append(latest)
    return max(samples, default=None), entry


def running_activity(a, turn):
    path = agent_dir(a["name"]) / "turns" / f"{turn['turn']:04d}.events.jsonl"
    ts, entry = turn.get("started"), None
    try:
        st = path.stat()
        last, entry = tail_activity(path, a.get("backend", "codex"), st.st_size, st.st_mtime_ns)
        # No real progress yet (a turn that stalls at its first request): count from the turn's start,
        # not the file's mtime, which blank retries keep moving.
        ts = last if last is not None else (turn.get("started") or st.st_mtime)
    except OSError:
        pass
    now = time.time()
    return max(0, int(now - (ts if ts is not None else now))), entry


# Pictures an agent mentions: `in backticks`, in a Markdown link, or as a bare path.
_IMG = r"\.(?:png|jpe?g|gif|webp|bmp|svg)"
IMG_RE = re.compile(rf"`([^`\n]+?{_IMG})`|\(<([^>\n]+?{_IMG})>\)|\(([^()\s]+?{_IMG})\)"
                    rf"|((?:[A-Za-z]:[\\/]|[\\/.~\w])[^\s`\"'<>()|*?]*{_IMG})", re.I)


def _inside(p, root):
    try:
        root = str(Path(root).resolve()).lower()
        return os.path.commonpath([str(p).lower(), root]) == root
    except (ValueError, OSError):
        return False


def image_ok(a, path):
    """A picture the dashboard may show: an image file inside a folder the agent works in."""
    try:
        p = Path(path)
        p = (p if p.is_absolute() else Path(a["cwd"]) / p).resolve()
    except OSError:
        return None
    if p.suffix.lower() not in IMAGE_EXT or not p.is_file():
        return None
    roots = [a["cwd"], project_info().get("root") or a["cwd"], agent_dir(a["name"])] + list(a.get("add_dirs") or [])
    return p if any(_inside(p, r) for r in roots) else None


def find_images(text, a, limit=12):
    found = []
    for m in IMG_RE.finditer(text or ""):
        p = image_ok(a, next(g for g in m.groups() if g))
        if p and str(p) not in found:
            found.append(str(p))
            if len(found) >= limit:
                break
    return found


def agent_event_paths(name):
    directory = agent_dir(name) / "out"
    return list(directory.glob("*.json")) + list((directory / "read").glob("*.json"))


def agent_events(name, *, paths=None, start=None, end=None):
    """What the agent sent out during its turns: questions, notes and messages to teammates."""
    evs = []
    for f in agent_event_paths(name) if paths is None else paths:
        if start is not None:
            prefix = f.name.split("-", 1)[0]
            # New events have their epoch nanoseconds in the filename.
            # Allow for the time between creating the event and naming its file.
            if len(prefix) >= 18 and prefix.isdecimal() and int(prefix) / 1e9 < start:
                continue
        ev = read_json(f)
        if ev and ev.get("kind") in ("question", "note", "tell", "spec", "dag"):
            if start is None or start <= ev["ts"] < end:
                evs.append(ev)
    return sorted(evs, key=lambda e: e["ts"])


TOOL_PATH_RE = re.compile(r'"(?:Path|path|file_path|filePath|AbsolutePath|absolute_path|TargetFile|image_path|imagePath)"\s*:\s*"((?:[^"\\]|\\.)+)"')


UI_CHECK_SHOTS = 24                  # screenshots one ui_check run shows in the chat


def ui_check_images(output):
    """Screenshots a ui_check run made (owner 18 Dec: "make sure the screenshots that are taken by the UI agents ... are
    displayed in the chat too"). ui_check lists every PNG it created or changed under "PNG files created or changed in
    <clone>"; show those that still exist, failed runs included (a failing screenshot is the one worth seeing)."""
    text = str(output or "")
    try:
        doc = json.loads(text)
        if isinstance(doc, dict) and isinstance(doc.get("content"), list):
            text = "\n".join(str(c.get("text") or "") for c in doc["content"] if isinstance(c, dict))
    except (ValueError, TypeError):
        # the chat keeps a shortened copy of the output, so it is often cut-off JSON: read the text part as a string
        m = re.search(r'"text":\s*"((?:[^"\\]|\\.)*)', text)
        if m:
            text = re.sub(r"\\(.)", lambda x: {"n": "\n", "t": "\t"}.get(x.group(1), x.group(1)), m.group(1))
    out, listing = [], False
    for line in text.splitlines():
        if line.startswith("PNG files created or changed in "):
            listing = True
            continue
        if not listing:
            continue
        if not line.startswith("  ") or line.strip().startswith("..."):
            break
        try:
            q = Path(line.strip()).resolve()
        except OSError:
            continue
        if q.suffix.lower() in IMAGE_EXT and q.is_file() and str(q) not in out:
            out.append(str(q))
        if len(out) >= UI_CHECK_SHOTS:
            break
    return out


def tool_images(e):
    """Pictures a tool call opened: an image file named in its arguments (Read, read_file, view_image ...).
    The agent looked at them, wherever they are, so the chat shows them too."""
    if e.get("kind") != "tool":
        return []
    if str(e.get("name") or "").split(".")[-1] == "ui_check":
        return ui_check_images(e.get("output"))
    if e.get("state") == "failed":
        return []
    out = []
    for m in TOOL_PATH_RE.finditer(e.get("args") or ""):
        try:
            raw = json.loads(f'"{m.group(1)}"')
        except json.JSONDecodeError:
            continue
        if raw.startswith("file:///"):
            from urllib.parse import unquote
            raw = unquote(raw[8:] if os.name == "nt" else raw[7:])
        try:
            q = Path(raw).resolve()
        except OSError:
            continue
        if q.suffix.lower() in IMAGE_EXT and q.is_file() and str(q) not in out:
            out.append(str(q))
    return out


def entry_images(e, a):
    if e["kind"] == "message":
        return find_images(e.get("text"), a)
    if e["kind"] == "edit":
        return [str(p) for p in (image_ok(a, c["path"]) for c in e.get("changes") or []) if p]
    if e["kind"] == "tool":
        return tool_images(e)
    return []


_READ_IMAGES = {}                    # events file -> (mtime, size, the pictures its tool calls opened)


def read_by_agent(a, path, turns=40):
    """Whether one of the agent's recent turns opened this picture with a tool: then the chat may show it."""
    try:
        want = str(Path(path).resolve())
    except OSError:
        return False
    for mp in sorted((agent_dir(a["name"]) / "turns").glob("*.meta.json"))[-turns:]:
        ev = mp.parent / (mp.name[:-len(".meta.json")] + ".events.jsonl")
        try:
            st = ev.stat()
        except OSError:
            continue
        hit = _READ_IMAGES.get(str(ev))
        if not hit or hit[:2] != (st.st_mtime_ns, st.st_size):
            backend = (read_json(mp) or {}).get("backend") or a.get("backend", "codex")
            seen = {p for e in turn_entries(ev, backend) for p in tool_images(e)}
            hit = _READ_IMAGES[str(ev)] = (st.st_mtime_ns, st.st_size, seen)
        if want in hit[2]:
            return True
    return False


def transcript_turn(mp, meta, a, output_mode=None):
    stem = mp.name[:-len(".meta.json")]
    meta["entries"] = turn_entries(mp.parent / f"{stem}.events.jsonl", meta.get("backend") or a.get("backend", "codex"), output_mode)
    if output_mode is None:
        for e in meta["entries"]:
            if pics := entry_images(e, a):
                e["images"] = pics
        if meta.get("fresh_thread"):
            meta["full_prompt"] = read_text(mp.parent / f"{stem}.prompt.md")
    meta.setdefault("status", "running")


def transcript(name, turn=None, last=None):
    a = load_agent(name)
    tdir = agent_dir(name) / "turns"
    metas = sorted(tdir.glob("*.meta.json"))
    if last:
        metas = metas[-last:]
    turns = []
    for mp in metas:
        meta = read_json(mp) or {}
        if turn and meta.get("turn") != turn:
            continue
        transcript_turn(mp, meta, a)
        turns.append(meta)
    attach_turn_events(name, turns, agent_events(name))
    return turns


def attach_turn_events(name, turns, events):
    answers = agent_dir(name) / "answers"
    for ev in events:
        home = None
        for t in turns:
            if ev["ts"] >= t["started"] - 1:
                home = t
        if home is None:
            continue
        if ev["kind"] == "question":
            e = dict(kind="ask", qid=ev["qid"], text=ev["text"],
                     answer=(read_json(answers / f"{ev['qid']}.json") or {}).get("text"))
        elif ev["kind"] == "note":
            e = dict(kind="note", text=ev["text"])
        elif ev["kind"] in ("spec", "dag"):
            e = dict(kind="note", text=ev.get("text") or "", about=ev["kind"])
        else:
            e = dict(kind="tell", to=ev.get("to"), text=ev.get("text"), delivered=bool(ev.get("delivered")),
                     error=ev.get("error"))
        e["ts"] = ev["ts"]
        home["entries"].append(e)
    for t in turns:
        t["entries"].sort(key=lambda e: e.get("ts") or 0)


def entry_text(e, verbose=False):
    k = e["kind"]
    if k == "ask":
        return f"asked the lead {e.get('qid')}: {e.get('text', '')}"
    if k == "tell":
        return f"to {e.get('to')}: {e.get('text', '')}"
    if k == "command":
        o = e.get("output") or ""
        return f"$ {e['command']}   [{e['state']}, exit {e.get('exit_code')}]" + \
               ("\n" + (o if verbose else o[-600:]) if o else "")
    if k == "edit":
        return ", ".join(f"{c['kind']} {c['path']}" for c in e.get("changes") or [])
    if k == "todo":
        return "\n".join(("[x] " if i["done"] else "[ ] ") + i["text"] for i in e.get("items") or [])
    if k == "tool":
        return f"{e.get('name')} {e.get('args', '')}" + (f"\n{e['output'][-600:]}" if e.get("output") else "")
    return e.get("text", "")


def cmd_log(args):
    turns = transcript(args.name, args.turn)
    if not args.turn and not args.all:
        turns = turns[-2:]
    for t in turns:
        print(f"===== turn {t['turn']} · {stamp(t.get('started'))} · {t.get('status')}"
              f" · {fmt_usage(t.get('usage'))}")
        for m in t.get("messages") or []:
            who = f"lead (answer to {m['qid']})" if m.get("qid") else m.get("sender") or "lead"
            who += f" [+{len(m['context'])} context]" if m.get("context") else ""
            who += f" [+{len(m['images'])} image(s)]" if m.get("images") else ""
            print(f"\n>> {who}:\n{indent(m['text'])}")
        for e in t["entries"]:
            if e["kind"] == "thinking" and not args.verbose:
                continue
            print(f"\n[{time.strftime('%H:%M:%S', time.localtime(e['ts']))}] {e['kind']}:\n"
                  f"{indent(entry_text(e, args.verbose))}")
        print()


def cmd_last(args):
    load_agent(args.name)
    files = sorted((agent_dir(args.name) / "turns").glob("*.last.md"))
    print(read_text(files[-1]) if files else "(no finished turn yet)")


def cmd_stop(args):
    load_agent(args.name)
    adir = agent_dir(args.name)
    t = active_turn(args.name)
    (adir / "stop.flag").write_text(stamp(), encoding="utf-8")
    if t:
        kill_tree(t["pid"])
        # The runner closes the turn's files first. A message sent before it is gone would find it "running", start none,
        # and wait for ever (23 Dec: codex-1 stood still after a stop and a send in one line).
        end = time.time() + 15
        while runner_pid(args.name) and time.time() < end:
            time.sleep(0.2)
        print(f"stopped turn {t['turn']} of {args.name}")
    else:
        print(f"{args.name} has no running turn")


def need_idle(name):
    if runner_pid(name):
        die(f"{name} is working; wait for the turn or run: team stop {name}")


def cmd_reset(args):
    a = load_agent(args.name)
    need_idle(args.name)
    if a.get("thread_id"):
        a.setdefault("past_threads", []).append(a["thread_id"])
    a["thread_id"] = None
    save_agent(a)
    print(f"{args.name}: the next message starts a fresh thread (memory file kept)")


def cmd_set(args):
    """Change how an agent runs. It keeps its thread; the change applies from its next turn."""
    a = load_agent(args.name)
    want = {k: getattr(args, k) for k in ("model", "sandbox") if getattr(args, k, None) is not None}
    if getattr(args, "network", None) == "on":
        want["network"] = True
    why = policy_refusal(want.get("sandbox"), want.get("network"), want.get("model")) if want else None
    if why:
        refuse_or_ask(why, f"{actor()} wants to change {args.name}: " + ", ".join(f"{k} {v}" for k, v in want.items()),
                      dict(do="set", name=args.name, changes=want))
    was = (model_label(a), a.get("effort"))
    for k in ("model", "effort", "sandbox", "role", "group", "turn_timeout"):
        v = getattr(args, k, None)
        if v is not None:
            a[k] = v
    if getattr(args, "cwd", None):
        p = Path(args.cwd).resolve()
        if not p.is_dir():
            die(f"no such directory: {p}")
        a["cwd"] = str(p)
    if getattr(args, "network", None):
        a["network"] = args.network == "on"
    if getattr(args, "ui_check", None):
        # The ui_check MCP tool: fixed UI checks in the agent's own clone, outside its sandbox (cmd_ui_check).
        if args.ui_check == "on":
            ui_check_folder(a)
            a["ui_check"] = True
        else:
            a.pop("ui_check", None)
    if getattr(args, "effort", None) == "persistent" and not (a.get("direct") and a.get("backend", "codex") == "codex"):
        die("persistent effort is for a direct Codex agent")
    if getattr(args, "auto_review", None):
        if args.auto_review == "on":
            if not a.get("direct") or a.get("backend", "codex") != "codex":
                die("--auto-review is for a direct Codex agent")
            if not auto_review_policy():
                die(f"write the reviewer's limits first: {group_rules_path('auto-review')}")
            a["auto_review"] = True
        else:
            a.pop("auto_review", None)
    if getattr(args, "test_db", None):
        # The test_db MCP tool: the agent's own local test database, outside its sandbox (cmd_test_db).
        if args.test_db == "on":
            a["test_db"] = True
        else:
            a.pop("test_db", None)
    if getattr(args, "no_read_dirs", False):
        a.pop("read_dirs", None)
    for d in getattr(args, "read_dir", None) or []:
        # Folders the agent may read but not write. Codex already reads anywhere in its sandbox;
        # Antigravity refuses reads outside its workspace in headless mode unless a rule allows them.
        p = Path(d).resolve()
        if not p.is_dir():
            die(f"no such directory: {p}")
        if str(p) not in a.setdefault("read_dirs", []):
            a["read_dirs"].append(str(p))
    for m in getattr(args, "mcp", None) or []:
        # An MCP server the agent may use, as --mcp at spawn (Codex: from its config; Antigravity: its mcp_config.json).
        if m not in a.setdefault("mcp", []):
            a["mcp"].append(m)
    if getattr(args, "no_mcp_tools", False):
        a.pop("mcp_tools", None)
    for t in getattr(args, "mcp_tool", None) or []:
        # Narrow a server to named tools, for example read-only GitLab tools. Both backends enforce it.
        if "/" not in t or not t.split("/", 1)[1]:
            die(f"--mcp-tool takes SERVER/TOOL, not {t!r}")
        if t not in a.setdefault("mcp_tools", []):
            a["mcp_tools"].append(t)
    for d in getattr(args, "add_dir", None) or []:
        # Extra writable folders, as at spawn. A worktree's shared git folder lives outside the worktree,
        # so an agent that must commit in a worktree needs it here (Codex blocks it otherwise). A single file is
        # allowed too: a lock file in a folder whose other files the agent must not change.
        p = Path(d).resolve()
        if not p.exists():
            die(f"no such file or directory: {p}")
        if str(p) not in a.setdefault("add_dirs", []):
            a["add_dirs"].append(str(p))
    now = (model_label(a), a.get("effort"))
    if now != was:                   # shown in the agent's chat as "model switched"
        a.setdefault("model_changes", []).append(
            dict(ts=time.time(), model_from=was[0], model_to=now[0], effort_from=was[1], effort_to=now[1]))
    save_agent(a)
    print(json.dumps({k: a.get(k) for k in ("name", "role", "group", "backend", "model", "effort", "sandbox",
                                           "network", "cwd", "turn_timeout", "read_dirs", "mcp", "mcp_tools", "ui_check")},
                     indent=2))
    if active_turn(args.name):
        print("(a turn is running: the change applies from the next turn)")


def cmd_memory(args):
    load_agent(args.name)
    mem = agent_dir(args.name) / "memory.md"
    if args.add:
        with open(mem, "a", encoding="utf-8") as f:
            f.write(f"- {args.add.strip()} (lead, {stamp()[:10]})\n")
    print(read_text(mem) or "(empty)")


def cmd_rm(args):
    load_agent(args.name)
    need_idle(args.name)
    arch = PROJECTS / current_project() / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    shutil.move(str(agent_dir(args.name)), str(arch / f"{args.name}-{time.strftime('%Y%m%d-%H%M%S')}"))
    print(f"archived {args.name} under {arch}")


# ---------------------------------------------------------- agent commands

def cmd_ask(args):
    name = me(args)
    text = text_arg(args)
    qid = f"Q{len(questions(name)) + 1}"
    agent_emit(name, "question", qid=qid, text=text)
    print(f"{qid} recorded. The answer can arrive in a later team result or message.")
    if args.wait > 0:
        ans = agent_dir(name) / "answers" / f"{qid}.json"
        wait = min(args.wait, 120)
        deadline = time.monotonic() + wait

        def take_answer():
            a = read_json(ans)
            if a and not ans.with_suffix(".consumed").exists():
                turn = active_turn(name)
                if turn:
                    acknowledge(ans, a["ts"], turn)
                else:
                    mark_delivered(ans)
                args.delivered_answer = ans, a["ts"]
                print(f"\nAnswer from the lead to {qid}: {a['text']}")
                return True
            return False

        while time.monotonic() < deadline:
            try:
                with delivery_lock(name):
                    received = take_answer()
            except PermissionError:
                received = take_answer()
            if received:
                return
            time.sleep(1)
        print(f"No answer within {wait}s. It can arrive in a later team result or message.")


def cmd_note(args):
    name = me(args)
    agent_emit(name, "note", text=text_arg(args))
    print("noted")


def cmd_remember(args):
    name = me(args)
    text = text_arg(args)
    try:
        with open(agent_dir(name) / "memory.md", "a", encoding="utf-8") as f:
            f.write(f"- {text} ({stamp()[:10]})\n")
    except OSError:                  # read-only sandbox: the runner writes it
        import base64
        import uuid
        payload = dict(kind="remember", id=uuid.uuid4().hex, data=dict(text=text))
        print("@@TEAM:" + base64.b64encode(json.dumps(payload).encode()).decode() + "@@")
    print("saved to your memory file")


def cmd_tell(args):
    """Agent to agent: a message for a teammate, which wakes it if it is idle."""
    name = me(args)
    to = args.to
    if to == name:
        die("that is you; pick a teammate (team agents)")
    if not (agent_dir(to) / "agent.json").exists():
        die(f"no teammate named {to!r}. Team: " + ", ".join(a["name"] for a in all_agents() if a["name"] != name))
    text = text_arg(args)
    cap = int(project_info().get("max_tells_per_hour", 30))
    recent = [e for e in agent_events(name) if e["kind"] == "tell" and e["ts"] > time.time() - 3600]
    if len(recent) >= cap:
        die(f"you have sent {len(recent)} messages to teammates in the last hour (limit {cap}). "
            "Put this in your report to the lead instead.")
    agent_emit(name, "tell", to=to, text=text)
    print(f"sent to {to}. It is woken if idle; a reply, if any, arrives here as a later message.")


def cmd_agents(args):
    name = getattr(args, "as_agent", None) or os.environ.get("TEAM_AGENT")
    for a in all_agents():
        you = "  (you)" if a["name"] == name else ""
        print(f"{a['name']:<20} {state_of(a)[0]:<9} {a.get('role') or ''}{you}")


def cmd_whoami(args):
    a = load_agent(me(args))
    print(json.dumps({k: a.get(k) for k in ("name", "role", "backend", "cwd", "sandbox", "turns")}, indent=2))


# ------------------------------------------------------------------- specs
# OpenSpec: the project's openspec/ folder holds the specs (what the system does) and the
# changes proposed to them. Those files are the source of truth and any OpenSpec tool may edit
# them. This tool reads them, and keeps beside them (in its own state, never in the repository)
# where each change is on the board, who has it, and how it got there.

def spec_root():
    p = project_info()
    return Path(p.get("root") or ".") / (p.get("openspec_dir") or "openspec")


def _no_comments(t):
    return re.sub(r"<!--.*?-->", "", t or "", flags=re.S)


def md_section(text, title):
    """The body under `## title`, up to the next `## ` heading."""
    m = re.search(rf"^##\s+{re.escape(title)}\s*$(.*?)(?=^##\s|\Z)", text or "", flags=re.M | re.S | re.I)
    return _no_comments(m.group(1)).strip() if m else ""


def parse_requirements(text):
    """`### Requirement:` blocks with their `#### Scenario:` blocks."""
    out = []
    for chunk in re.split(r"^###\s+Requirement:\s*", text or "", flags=re.M)[1:]:
        chunk = re.split(r"^##\s", chunk, maxsplit=1, flags=re.M)[0]
        head, _, rest = chunk.partition("\n")
        bits = re.split(r"^####\s+Scenario:\s*", rest, flags=re.M)
        scenarios = []
        for s in bits[1:]:
            n, _, body = s.partition("\n")
            steps = [re.sub(r"^[-*]\s+", "", l.strip()) for l in _no_comments(body).splitlines() if l.strip()]
            scenarios.append(dict(name=n.strip(), steps=steps))
        out.append(dict(name=head.strip(), text=_no_comments(bits[0]).strip(), scenarios=scenarios))
    return out


def parse_delta(text):
    """A change's delta for one capability: the requirements it adds, changes, removes or renames."""
    ops = []
    bits = re.split(r"^##\s+(ADDED|MODIFIED|REMOVED|RENAMED)\s+Requirements\s*$", text or "", flags=re.M | re.I)
    for op, body in zip(bits[1::2], bits[2::2]):
        body = re.split(r"^##\s", body, maxsplit=1, flags=re.M)[0]
        op = op.upper()
        if op == "RENAMED":
            pairs = re.findall(r"FROM:\s*`?(?:#+\s*Requirement:\s*)?(.+?)`?\s*\n\s*[-*]?\s*TO:\s*`?(?:#+\s*Requirement:\s*)?(.+?)`?\s*$",
                               _no_comments(body), flags=re.M)
            reqs = [dict(name=f"{a} -> {b}", text="", scenarios=[]) for a, b in pairs]
        else:
            reqs = parse_requirements(body)
        ops.append(dict(op=op, requirements=reqs))
    return dict(purpose=md_section(text, "Purpose"), ops=ops)


TASK_RE = re.compile(r"^(\s*)[-*]\s+\[( |x|X)\]\s+(.*)$")


def parse_tasks(text):
    """tasks.md: `## group` headings and `- [ ] 1.2 text` lines. Each task keeps its line number."""
    groups, cur, count = [], None, 0
    for i, line in enumerate((text or "").splitlines()):
        h = re.match(r"^##\s+(.*)$", line)
        if h:
            cur = dict(title=_no_comments(h.group(1)).strip(), tasks=[])
            groups.append(cur)
            continue
        m = TASK_RE.match(line)
        if not m:
            continue
        if cur is None:
            cur = dict(title="", tasks=[])
            groups.append(cur)
        count += 1
        body = _no_comments(m.group(3)).strip()
        num = re.match(r"^(\d+(?:\.\d+)*)\.?\s+(.*)$", body)
        cur["tasks"].append(dict(id=num.group(1) if num else str(count), text=num.group(2) if num else body,
                                 done=m.group(2) != " ", line=i, depth=len(m.group(1).expandtabs(2)) // 2))
    groups = [g for g in groups if g["tasks"]]
    flat = [t for g in groups for t in g["tasks"]]
    return dict(groups=groups, total=len(flat), done=sum(1 for t in flat if t["done"]))


def spec_state_path(cid):
    return PROJECTS / current_project() / "specs" / f"{cid}.json"


def change_base(name):
    """An archived change's folder is dated: 2026-12-01-add-login."""
    return re.sub(r"^\d{4}-\d{2}-\d{2}-", "", name)


def _newest(d):
    newest = 0
    for root, _, files in os.walk(d):
        for f in files:
            try:
                newest = max(newest, os.stat(os.path.join(root, f)).st_mtime)
            except OSError:
                pass
    return newest


def read_change(d, archived=False, full=False):
    cid = d.name
    base = change_base(cid) if archived else cid
    proposal, design, tasks_md = (read_text(d / n) for n in ("proposal.md", "design.md", "tasks.md"))
    meta = read_text(d / ".openspec.yaml")
    tasks = parse_tasks(tasks_md)
    deltas, sd = [], d / "specs"
    if sd.is_dir():
        for f in sorted(sd.rglob("spec.md")):
            pd = parse_delta(read_text(f))
            item = dict(capability=f.parent.relative_to(sd).as_posix(),
                        counts={o["op"].lower(): len(o["requirements"]) for o in pd["ops"]})
            if full:
                item.update(purpose=pd["purpose"], ops=pd["ops"], text=read_text(f))
            deltas.append(item)
    state_file = spec_state_path(base)
    st = read_json(state_file, {}) or {}
    skip = bool(re.search(r"^skip_specs:\s*true", meta, re.M))
    if archived:
        stage, source = "done", "archived"
    elif st.get("stage") in STAGE_IDS:
        stage, source = st["stage"], "set"
    elif tasks["total"] and tasks["done"] >= tasks["total"]:
        stage, source = "in_review", "tasks"
    else:
        stage, source = ("in_progress" if tasks["done"] else "backlog"), "tasks"
    h1 = re.search(r"^#\s+(.+)$", _no_comments(proposal), re.M)
    title = re.sub(r"^(change|proposal)\s*:\s*", "", h1.group(1).strip(), flags=re.I) if h1 else ""
    if not title or title.lower() in ("proposal", "change proposal"):
        title = base.replace("-", " ").capitalize()
    created = re.search(r"^created:\s*(\S+)", meta, re.M)
    try:
        touched = max(_newest(d), state_file.stat().st_mtime if state_file.exists() else 0)
    except OSError:
        touched = _newest(d)
    out = dict(id=cid, name=base, title=title, why=md_section(proposal, "Why")[:700], archived=archived,
               stage=stage, stage_source=source, skip_specs=skip,
               draft=not (proposal.strip() and tasks["total"] and (deltas or skip)),
               has=dict(proposal=bool(proposal.strip()), design=bool(design.strip()),
                        tasks=bool(tasks["total"]), specs=bool(deltas)),
               tasks=dict(total=tasks["total"], done=tasks["done"]), deltas=deltas,
               assignee=st.get("assignee") or "", created=created.group(1) if created else "", updated=touched)
    if full:
        out.update(proposal=proposal, design=design, tasks_md=tasks_md, task_groups=tasks["groups"],
                   what=md_section(proposal, "What Changes"), impact=md_section(proposal, "Impact"),
                   history=(st.get("history") or [])[-60:], path=str(d))
    return out


def read_spec(f, base, full=False):
    text = read_text(f)
    reqs = parse_requirements(text)
    h1 = re.search(r"^#\s+(.+)$", _no_comments(text), re.M)
    sid = f.parent.relative_to(base).as_posix()
    try:
        touched = f.stat().st_mtime
    except OSError:
        touched = 0
    out = dict(id=sid, title=h1.group(1).strip() if h1 else sid, purpose=md_section(text, "Purpose")[:700],
               requirements=len(reqs), scenarios=sum(len(r["scenarios"]) for r in reqs), updated=touched)
    if full:
        out.update(items=reqs, text=text, path=str(f))
    return out


def specs_overview():
    """Everything the board shows: open and archived changes with their stage, and the specs."""
    root = spec_root()
    out = dict(initialized=root.is_dir(), root=str(root), cli=bool(shutil.which("openspec")),
               stages=[dict(id=s, label=l) for s, l in STAGES], changes=[], specs=[])
    if not root.is_dir():
        return out
    ch = root / "changes"
    if ch.is_dir():
        for d in sorted(ch.iterdir()):
            if d.is_dir() and d.name != "archive":
                out["changes"].append(read_change(d))
        arch = ch / "archive"
        if arch.is_dir():
            for d in sorted((x for x in arch.iterdir() if x.is_dir()), key=lambda x: x.name, reverse=True)[:60]:
                out["changes"].append(read_change(d, archived=True))
    spec_workers(out["changes"])
    base = root / "specs"
    touching = {}
    for c in out["changes"]:
        if not c["archived"]:
            for dl in c["deltas"]:
                touching.setdefault(dl["capability"], []).append(c["id"])
    if base.is_dir():
        for f in sorted(base.rglob("spec.md")):
            s = read_spec(f, base)
            s["changes"] = touching.get(s["id"], [])
            out["specs"].append(s)
    return out


def spec_workers(changes):
    """Who is on each open change: the agent that has it, agents with work-graph tasks for it, and
    agents that ticked its tasks or moved it. `active` means that agent is working on it this minute."""
    team = {a["name"]: a for a in all_agents()}
    turning = {n for n in team if active_turn(n)}
    tasks = {}
    for g in all_graphs():
        for n in g["nodes"].values():
            if n.get("spec") and n.get("agent"):
                tasks.setdefault(n["spec"], {}).setdefault(n["agent"], []).append(
                    dict(graph=g["id"], node=n["id"], title=n.get("title") or n["id"], state=node_state(g, n)))
    for c in changes:
        if c["archived"]:
            c["workers"] = []
            continue
        st = read_json(spec_state_path(c["name"]), {}) or {}
        who = {}
        if c["assignee"]:
            who[c["assignee"]] = dict(agent=c["assignee"], owner=True)
        for name, ts in (tasks.get(c["id"]) or {}).items():
            who.setdefault(name, dict(agent=name))["tasks"] = ts
        for h in st.get("history") or []:
            if h.get("by") in team and h["by"] not in RESERVED:
                w = who.setdefault(h["by"], dict(agent=h["by"]))
                w["touched"] = max(w.get("touched") or 0, h.get("ts") or 0)
        for name, w in who.items():
            running = [t for t in w.get("tasks") or [] if t["state"] == "running"]
            w["known"] = name in team
            w["backend"] = (team.get(name) or {}).get("backend") or ""
            # At it now: it is in a turn, and that turn is one of this change's tasks, or it has no
            # graph task for the change at all and owns it or touched it in the last quarter of an hour.
            w["active"] = name in turning and bool(
                running or (not w.get("tasks") and (w.get("owner") or time.time() - (w.get("touched") or 0) < 900)))
        c["workers"] = sorted(who.values(), key=lambda w: (not w["active"], not w.get("owner"), w["agent"]))
    return changes


def _spec_id_ok(sid):
    return bool(sid) and all(SPEC_ID_RE.fullmatch(x) and not (os.name == "nt" and x.endswith("."))
                             for x in sid.split("/"))


def spec_detail(kind, sid):
    """One change or one spec in full, for the dashboard and for `team spec show`."""
    root = spec_root()
    if not _spec_id_ok(sid):
        return None
    if kind == "spec":
        f = root / "specs" / sid / "spec.md"
        return read_spec(f, root / "specs", full=True) if f.is_file() else None
    if "/" in sid or sid == "archive":
        return None
    for d, arch in ((root / "changes" / sid, False), (root / "changes" / "archive" / sid, True)):
        if d.is_dir():
            return spec_workers([read_change(d, arch, full=True)])[0]
    return None


def specs_sig():
    """Changes whenever a file under openspec/ or a change's place on the board changes."""
    parts = []
    for base in (spec_root(), PROJECTS / current_project() / "specs"):
        for root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in (".git", "node_modules")]
            for f in files:
                try:
                    s = os.stat(os.path.join(root, f))
                    parts.append((root, f, s.st_mtime_ns, s.st_size))
                except OSError:
                    pass
    return hash(tuple(sorted(parts)))


def spec_set(cid, note="", seen=None, path=None, **changes):
    """Record where a change is on the board or who has it, with a line of history.
    `seen` is history only: a move that happened by itself, such as a stage that followed the tasks."""
    path = path or spec_state_path(cid)
    with locked(path):
        st = read_json(path, {}) or {}
        entry = dict(ts=time.time(), by=actor(), note=note or "", **(seen or {}))
        for k, v in changes.items():
            entry[k] = v if v is not None else "auto"
            if v is None:
                st.pop(k, None)
            else:
                st[k] = v
        st["history"] = (st.get("history") or [])[-200:] + [entry]
        atomic_write(path, json.dumps(st, indent=2))
    return st


def open_change(cid):
    d = spec_root() / "changes" / (cid or "")
    if (not _spec_id_ok(cid) or "/" in cid or cid.lower() == "archive" or not d.is_dir()
            or d.resolve() != d.parent.resolve() / cid):
        die(f"no open change {cid!r} under {spec_root() / 'changes'} (see: team spec list)")
    return d


def tell_lead(kind, **data):
    """An agent changed a spec or the work graph: it goes to the lead's inbox and on the feed."""
    if acting_as() == "owner":
        emit_owner(kind, **data)
        return
    name = os.environ.get("TEAM_AGENT")
    if name and (agent_dir(name) / "agent.json").exists():
        agent_emit(name, kind, **data)


def openspec_cli(*argv):
    """Run the OpenSpec CLI in the project root if it is installed: (exit code, output) or None."""
    exe = shutil.which("openspec")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, *argv], cwd=project_info()["root"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180, stdin=subprocess.DEVNULL,
                           creationflags=NO_WINDOW, env=dict(os.environ, NO_COLOR="1", CI="1"))
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, f"{type(e).__name__}: {e}"
    return r.returncode, re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", (r.stdout + "\n" + r.stderr)).strip()


def _steps(steps):
    out = []
    for s in steps or []:
        s = re.sub(r"^[-*]\s+", "", str(s).strip())
        out.append("- " + re.sub(r"^(WHEN|THEN|AND|GIVEN)\b", r"**\1**", s))
    return out


def delta_text(reqs, new_capability=True, purpose=""):
    """A delta spec file from requirements given as data: [{name, text, scenarios: [{name, steps}], op}]."""
    out = []
    if new_capability or purpose:
        out += ["## Purpose", "", purpose or "<!-- One or two sentences on what this capability is for. -->", ""]
    for op in ("ADDED", "MODIFIED", "REMOVED"):
        rs = [r for r in reqs if (r.get("op") or "ADDED").upper() == op]
        if not rs:
            continue
        out += [f"## {op} Requirements", ""]
        for r in rs:
            out += [f"### Requirement: {r.get('name') or 'Unnamed'}", (r.get("text") or "").strip(), ""]
            for s in r.get("scenarios") or []:
                out += [f"#### Scenario: {s.get('name') or 'Scenario'}"] + _steps(s.get("steps")) + [""]
    return "\n".join(out).rstrip() + "\n"


def spec_capabilities(capabilities, requirements):
    if not isinstance(requirements, (list, tuple)) or any(
            not isinstance(r, dict) for r in requirements):
        die("requirements must be a JSON array of requirement objects (see: spec_create)")
    caps = list(capabilities or [])
    caps.extend(r["capability"] for r in requirements if r.get("capability"))
    for c in caps:
        if not isinstance(c, str) or not _spec_id_ok(c):
            die(f"capability names are kebab-case paths such as user-auth or identity/user-auth, not {c!r}")
    return list(dict.fromkeys(caps))


def spec_capability_text(root, caps):
    new, modified = [], []
    for c in caps:
        if (root / "specs" / c / "spec.md").is_file():
            modified.append(f"- `{c}`: <!-- which requirements change -->")
        else:
            new.append(f"- `{c}`: <!-- what it covers -->")
    return "\n".join(["### New Capabilities", "\n".join(new) or "<!-- none -->", "",
                      "### Modified Capabilities", "\n".join(modified) or "<!-- none -->"])


def spec_tasks_text(tasks, previous=""):
    from collections import Counter
    done = Counter(t["text"] for g in parse_tasks(previous)["groups"] for t in g["tasks"] if t["done"])
    lines = ["# Tasks", "", "## 1. Implementation", ""]
    for i, text in enumerate(tasks, 1):
        task_text = _no_comments(text).strip()
        tick = done[task_text] > 0
        if tick:
            done[task_text] -= 1
        lines.append(f"- [{'x' if tick else ' '}] 1.{i} {text}")
    return "\n".join(lines) + "\n"


def spec_scaffold(cid, title="", why="", what=(), capabilities=(), tasks=(), requirements=()):
    """Create a change folder in the OpenSpec layout. Returns (folder, files written, what is still to write)."""
    root = spec_root()
    if not root.is_dir():
        die(f"{root} does not exist yet (run: team spec init)")
    if not cid or not re.match(r"^[a-z0-9][a-z0-9-]{0,60}$", cid) or cid == "archive":
        die("change ids are kebab-case: lowercase letters, digits and dashes (for example add-login)")
    d = root / "changes" / cid
    if d.exists():
        die(f"change {cid!r} already exists: {d}")
    reqs = requirements or []
    caps = spec_capabilities(capabilities, reqs)
    known = {c: (root / "specs" / c / "spec.md").is_file() for c in caps}
    written, todo = [], []

    def put(rel, text):
        write_same_newlines(d / rel, text)
        written.append(rel)
    put(".openspec.yaml", f"schema: spec-driven\ncreated: {time.strftime('%Y-%m-%d')}\n"
        + ("" if caps else "# skip_specs: true   # only when no requirement changes (refactor, tooling, docs)\n"))
    bullets = "\n".join(f"- {w}" for w in what) if what else "<!-- What will change. Mark breaking changes with **BREAKING**. -->"
    put("proposal.md", "\n".join([
        f"# {title or cid.replace('-', ' ').capitalize()}", "", "## Why", "",
        why or "<!-- One or two sentences: the problem or opportunity, and why now. -->", "",
        "## What Changes", "", bullets, "", "## Capabilities", "", spec_capability_text(root, caps), "",
        "## Impact", "", "<!-- Affected code, APIs, dependencies or systems. -->", ""]))
    if tasks:
        put("tasks.md", spec_tasks_text(tasks))
    else:
        todo.append("tasks.md (`## 1. Group` headings and `- [ ] 1.1 task` lines)")
    for c in caps:
        mine = [r for r in reqs if r.get("capability") == c or (not r.get("capability") and len(caps) == 1)]
        if mine:
            put(f"specs/{c}/spec.md", delta_text(mine, new_capability=not known[c]))
        else:
            todo.append(f"specs/{c}/spec.md (`## ADDED Requirements`, `### Requirement: name` with SHALL or MUST, "
                        "`#### Scenario: name` with **WHEN** and **THEN** lines)")
    if not caps:
        todo.append("specs/<capability>/spec.md for every capability whose behaviour changes "
                    "(or `skip_specs: true` in .openspec.yaml)")
    return d, written, todo


def spec_update(cid, title=None, why=None, what=None, capabilities=None, tasks=None, requirements=None):
    """Amend only the supplied parts of a change, leaving other Markdown in place."""
    d = open_change(cid)
    root = spec_root()
    before = read_change(d, full=True)
    requirements = [] if requirements is None else requirements
    declared = spec_capabilities(capabilities, requirements)
    caps = declared
    if not caps:
        caps = [dl["capability"] for dl in before["deltas"]]
        if not caps:
            caps = re.findall(r"^[ \t]*-\s+`([^`]+)`\s*:", md_section(before["proposal"], "Capabilities"), re.M)
    deltas = {}
    for r in requirements:
        c = r.get("capability") or (caps[0] if len(caps) == 1 else None)
        if not c or not _spec_id_ok(c):
            die("name a capability for each requirement, or supply a single capability for the change")
        if (r.get("op") or "ADDED").upper() not in ("ADDED", "MODIFIED", "REMOVED"):
            die("requirement operations must be ADDED, MODIFIED or REMOVED")
        deltas.setdefault(c, []).append(r)

    edits, fields = {}, []
    proposal = before["proposal"]
    if title is not None:
        proposal, count = re.subn(r"^#[ \t]+[^\n]*", lambda _: f"# {title}", proposal, count=1, flags=re.M)
        if not count:
            proposal = f"# {title}\n\n" + proposal
        fields.append("title")
    sections = {
        "Why": why,
        "What Changes": None if what is None else "\n".join(f"- {w}" for w in what),
        "Capabilities": None if capabilities is None else spec_capability_text(root, declared),
    }
    for heading, body in sections.items():
        if body is None:
            continue
        section = f"## {heading}\n\n{body.strip()}"
        pattern = rf"^##[ \t]+{re.escape(heading)}[ \t]*$.*?(?=^##[ \t]+|\Z)"
        proposal, count = re.subn(pattern, lambda m: section + ("\n\n" if m.end() < len(proposal) else "\n"),
                                  proposal, count=1, flags=re.M | re.S | re.I)
        if not count:
            proposal = (proposal.rstrip() + "\n\n" if proposal else "") + section + "\n"
        fields.append(heading)
    if proposal != before["proposal"]:
        edits[d / "proposal.md"] = proposal
    if tasks is not None:
        edits[d / "tasks.md"] = spec_tasks_text(tasks, before["tasks_md"])
        fields.append("tasks")
    for c, reqs in deltas.items():
        f = d / "specs" / c / "spec.md"
        edits[f] = delta_text(reqs, new_capability=not (root / "specs" / c / "spec.md").is_file(),
                              purpose=md_section(read_text(f), "Purpose"))
        fields.append(f"requirements for {c}")
    if not fields:
        die("supply proposal fields, tasks or requirements to: team spec update ID")

    previous = {}
    for f, body in edits.items():
        if not f.resolve().is_relative_to(d.resolve()):
            die(f"cannot update a path outside the change: {f}")
        if read_text(f) != body:
            previous[f] = f.read_bytes() if f.exists() else None
    if not previous:
        print(f"{cid} already matches the requested update")
        return

    writes = []
    try:
        for f in previous:
            write_same_newlines(f, edits[f], atomic=True)
            writes.append(f)
        now = read_change(d)
        stage = {"stage": before["stage"]} if now["stage"] != before["stage"] else {}
        note = "updated " + ", ".join(fields)
        probs = spec_problems(d)
        spec_set(cid, note=note, **stage)
    except OSError:
        for f in reversed(writes):
            if previous[f] is None:
                f.unlink()
            else:
                f.write_bytes(previous[f])
        raise
    print(f"{cid}: {note}")
    if probs:
        print("  still to address:\n" + "\n".join(f"    - {p}" for p in probs))
    tell_lead("spec", change=cid, stage=before["stage"], text=f"{cid}: {note}")


def spec_retire(cid, note):
    d = open_change(cid)
    if not note or not note.strip():
        die("usage: team spec retire CHANGE --note TEXT")
    retired = spec_root() / "retired"
    retired.mkdir(exist_ok=True)
    # Include the time so a reused id can be retired again on the same day.
    record = retired / f"{time.strftime('%Y-%m-%d')}-{time.time_ns()}-{cid}"
    state = spec_state_path(cid)
    record_state = state.parent / "retired" / f"{record.name}.json"
    record_state.parent.mkdir(parents=True, exist_ok=True)
    d.rename(record)
    moved = False
    try:
        if state.exists():
            state.rename(record_state)
            moved = True
        spec_set(cid, path=record_state, note=f"retired: {note.strip()}")
    except OSError:
        if moved:
            record_state.rename(state)
        record.rename(d)
        raise
    text = f"{cid} was retired: {note.strip()}"
    print(f"{text}\n  record: {record}\n  history: {record_state}")
    tell_lead("spec", change=cid, text=text)


def spec_tick(cid, task_id, done=True):
    """Tick or untick one task in a change's tasks.md, and let the board follow."""
    d = open_change(cid)
    f = d / "tasks.md"
    text = read_text(f)
    lines = text.split("\n")
    tasks = [t for g in parse_tasks(text)["groups"] for t in g["tasks"]]
    hit = [t for t in tasks if t["id"] == str(task_id).rstrip(".")]
    if not hit:
        die(f"{cid} has no task {task_id!r}. Its tasks: " + (", ".join(t["id"] for t in tasks) or "none (tasks.md is empty)"))
    t = hit[0]
    before = read_change(d)
    lines[t["line"]] = re.sub(r"\[( |x|X)\]", "[x]" if done else "[ ]", lines[t["line"]], count=1)
    write_same_newlines(f, "\n".join(lines))
    now = read_change(d)
    was, total, n = before["stage"], now["tasks"]["total"], now["tasks"]["done"]
    note = f"task {t['id']} {'ticked' if done else 'unticked'} ({n}/{total})"
    want = now["stage"]
    if before["stage_source"] == "set" and was in ("backlog", "in_progress", "in_review"):
        # Somebody placed it by hand: the ticks still carry it between these three stages.
        want = "in_review" if total and n >= total else ("in_progress" if n else was)
        if want != was:
            spec_set(cid, note=note, stage=want)
    elif want != was:                # it follows its tasks: only the history needs a line
        spec_set(cid, note=note, seen=dict(stage=want))
    if want != was and want == "in_review":
        tell_lead("spec", change=cid, stage=want, text=f"All {total} tasks of {cid} are ticked: it is ready for review.")
    return t, n, total, want


def spec_problems(d):
    """What is missing or malformed in a change, by the rules OpenSpec validates."""
    c = read_change(d, full=True)
    out = []
    if not c["has"]["proposal"]:
        out.append("proposal.md is missing or empty")
    else:
        for sec in ("Why", "What Changes"):
            if not md_section(c["proposal"], sec):
                out.append(f"proposal.md has no text under `## {sec}`")
    if not c["has"]["tasks"]:
        out.append("tasks.md has no `- [ ]` task lines")
    if not c["deltas"] and not c["skip_specs"]:
        out.append("no spec delta: write specs/<capability>/spec.md, or set `skip_specs: true` in .openspec.yaml "
                   "when no requirement changes")
    for dl in c["deltas"]:
        where = f"specs/{dl['capability']}/spec.md"
        if not dl["ops"]:
            out.append(f"{where} has no `## ADDED|MODIFIED|REMOVED|RENAMED Requirements` section")
        for op in dl["ops"]:
            if not op["requirements"]:
                out.append(f"{where}: `## {op['op']} Requirements` lists no `### Requirement:`")
            if op["op"] not in ("ADDED", "MODIFIED"):
                continue
            for r in op["requirements"]:
                if not re.search(r"\b(SHALL|MUST)\b", r["text"]):
                    out.append(f"{where}: requirement {r['name']!r} should say SHALL or MUST")
                if not r["scenarios"]:
                    out.append(f"{where}: requirement {r['name']!r} has no `#### Scenario:` (four hashes)")
                for s in r["scenarios"]:
                    words = " ".join(s["steps"]).upper()
                    if not (("WHEN" in words or "GIVEN" in words) and "THEN" in words):
                        out.append(f"{where}: scenario {s['name']!r} needs a WHEN (or GIVEN) step and a THEN step")
    return out


def stage_label(s):
    return dict(STAGES).get(s, s)


SPEC_CLOSE_TOOLS = {"spec_archive": "archive", "spec_retire": "retire"}


def spec_lead_only(action):
    return f"only the lead or owner can {action} a change. Ask the lead to {action} it."


def cmd_spec(args):
    act, names = args.action, args.names
    if os.environ.get("TEAM_AGENT") and act in SPEC_CLOSE_TOOLS.values():
        die(spec_lead_only(act))
    if (act in ("new", "update", "task", "stage", "assign", "claim", "archive", "retire")
            and names and SPEC_ID_RE.fullmatch(names[0])):
        # Serialize edits, task ticks and closing the same change. OpenSpec archive can take 180 seconds.
        with locked(spec_state_path(names[0]).with_suffix(".edit"), stale_after=200):
            return cmd_spec_action(args)
    return cmd_spec_action(args)


def cmd_spec_action(args):
    act, names = args.action, list(args.names or [])
    root = spec_root()
    if act == "init":
        if root.is_dir():
            print(f"already there: {root}")
            return
        if not project_info().get("openspec_dir"):
            r = openspec_cli("init", "--tools", "none", "--no-animation", ".")
            if r and r[0] == 0 and root.is_dir():
                print(f"created {root} with the OpenSpec CLI")
                return
        for sub in ("specs", "changes/archive"):
            (root / sub).mkdir(parents=True, exist_ok=True)
        write_same_newlines(root / "config.yaml", "schema: spec-driven\n")
        print(f"created {root} (specs/, changes/, config.yaml)")
        return
    if act == "list":
        o = specs_overview()
        if args.json:
            print(json.dumps(o, indent=2))
            return
        if not o["initialized"]:
            print(f"no openspec/ folder in this project yet ({root}). Create it with: team spec init")
            return
        for sid, label in STAGES:
            rows = [c for c in o["changes"] if c["stage"] == sid]
            if sid == "done":
                rows = rows[:8]
            print(f"{label} ({sum(1 for c in o['changes'] if c['stage'] == sid)})")
            for c in rows:
                t = c["tasks"]
                extra = (f"  @{c['assignee']}" if c["assignee"] else "") + ("  [draft: planning files missing]" if c["draft"] and not c["archived"] else "")
                print(f"  {c['id']:<34} {t['done']}/{t['total']} tasks  {c['title'][:60]}{extra}")
        print(f"Specs ({len(o['specs'])})")
        for s in o["specs"]:
            print(f"  {s['id']:<34} {s['requirements']} requirements, {s['scenarios']} scenarios"
                  + (f"  (being changed by {', '.join(s['changes'])})" if s["changes"] else ""))
        return
    if act == "show":
        if not names:
            die("which one? team spec show ID (see: team spec list)")
        kinds = [args.type] if args.type else ["change", "spec"]
        hit = next(((k, x) for k in kinds for x in [spec_detail(k, names[0])] if x), None)
        if not hit:
            die(f"no change or spec named {names[0]!r} (see: team spec list)")
        kind, x = hit
        if args.json:
            print(json.dumps(x, indent=2))
        elif kind == "spec":
            print(f"# Spec {x['id']} · {x['requirements']} requirements, {x['scenarios']} scenarios\n# {x['path']}\n\n{x['text']}")
        else:
            t = x["tasks"]
            print(f"# Change {x['id']} · {stage_label(x['stage'])} · {t['done']}/{t['total']} tasks"
                  + (f" · assigned to {x['assignee']}" if x["assignee"] else "") + f"\n# {x['path']}")
            for label, body in (("proposal.md", x["proposal"]), ("tasks.md", x["tasks_md"]), ("design.md", x["design"])):
                if body.strip():
                    print(f"\n----- {label}\n{body.strip()}")
            for dl in x["deltas"]:
                print(f"\n----- specs/{dl['capability']}/spec.md\n{dl['text'].strip()}")
            if x["draft"] and not x["archived"]:
                print("\n(draft: " + "; ".join(spec_problems(Path(x["path"]))[:6]) + ")")
        return
    if act in ("new", "update"):
        if not names:
            die(f"give the change an id: team spec {act} add-login --title ... --why ...")
        requirements = getattr(args, "requirements", None)
        if getattr(args, "requirements_file", None):
            try:
                requirements = json.loads(Path(args.requirements_file).read_text(encoding="utf-8-sig"))
            except (OSError, ValueError) as e:
                die(f"could not read requirements from {args.requirements_file}: {e}")
            if not isinstance(requirements, list):
                die("requirements must be a JSON array of requirement objects (see: spec_create)")
        if act == "update":
            if args.assign is not None:
                die("update preserves the assignee. Use: team spec assign CHANGE AGENT")
            return spec_update(names[0], title=args.title, why=args.why, what=args.what,
                               capabilities=args.capability, tasks=args.task, requirements=requirements)
        d, written, todo = spec_scaffold(names[0], title=args.title or "", why=args.why or "", what=args.what or [],
                                         capabilities=args.capability or [], tasks=args.task or [],
                                         requirements=requirements or [])
        if args.assign:
            spec_set(names[0], note="created", assignee=args.assign)
        print(f"created change {names[0]}: {d}\n  wrote: {', '.join(written)}")
        if todo:
            print("  still to write:\n" + "\n".join(f"    - {t}" for t in todo))
        print(f"Check it with: team spec validate {names[0]}")
        tell_lead("spec", change=names[0], stage="backlog", text=f"New change proposed: {names[0]}" + (f" ({args.title})" if args.title else ""))
        return
    if act == "task":
        if len(names) < 2:
            die("usage: team spec task CHANGE TASK_ID [--undo]   (task ids are in: team spec show CHANGE)")
        for tid in names[1:]:
            t, n, total, stage = spec_tick(names[0], tid, done=not args.undo)
            print(f"{'unticked' if args.undo else 'ticked'} {t['id']} {t['text'][:70]} · {names[0]} is at {n}/{total}, {stage_label(stage)}")
        return
    if act == "stage":
        if len(names) < 2 or names[1] not in STAGE_IDS + ("auto",):
            die(f"usage: team spec stage CHANGE {'|'.join(STAGE_IDS)}|auto [--note TEXT]")
        open_change(names[0])
        spec_set(names[0], note=args.note or "", stage=None if names[1] == "auto" else names[1])
        now = read_change(open_change(names[0]))
        print(f"{names[0]} is now: {stage_label(now['stage'])}" + (" (follows its tasks)" if names[1] == "auto" else ""))
        if names[1] == "done":
            print(f"Merge it into the specs and close it with: team spec archive {names[0]}")
        tell_lead("spec", change=names[0], stage=now["stage"],
                  text=f"{names[0]} moved to {stage_label(now['stage'])}" + (f": {args.note}" if args.note else ""))
        return
    if act in ("assign", "claim"):
        if not names or (act == "assign" and len(names) < 2):
            die("usage: team spec assign CHANGE AGENT (or - to clear) | team spec claim CHANGE")
        d = open_change(names[0])
        who = me(args) if act == "claim" else names[1]
        if who != "-" and not (agent_dir(who) / "agent.json").exists():
            die(f"no agent named {who!r} (see: team list)")
        changes = dict(assignee=None if who == "-" else who)
        if act == "claim" and read_change(d)["stage"] == "backlog":
            changes["stage"] = "in_progress"
        spec_set(names[0], note=args.note or ("claimed" if act == "claim" else ""), **changes)
        print(f"{names[0]}: " + ("nobody has it now" if who == "-" else f"{who} has it"))
        if act == "claim":
            tell_lead("spec", change=names[0], stage=read_change(d)["stage"], text=f"{who} took {names[0]}")
        return
    if act == "validate":
        if not root.is_dir():
            die(f"no openspec/ folder in this project yet ({root})")
        dirs = [open_change(names[0])] if names else \
            [d for d in sorted((root / "changes").iterdir()) if d.is_dir() and d.name != "archive"] if (root / "changes").is_dir() else []
        bad = 0
        for d in dirs:
            probs = spec_problems(d)
            bad += bool(probs)
            print(f"{d.name}: " + ("ok" if not probs else f"{len(probs)} problem(s)"))
            for x in probs:
                print(f"  - {x}")
        r = openspec_cli("validate", *(names[:1] or ["--changes"]), "--no-interactive") if dirs else None
        if r:
            print(f"\nopenspec validate (exit {r[0]}):\n{indent(r[1])}")
            bad += r[0] != 0
        if not dirs:
            print("no open changes")
        if bad:
            sys.exit(1)
        return
    if act == "archive":
        if not names:
            die("usage: team spec archive CHANGE")
        d = open_change(names[0])
        c, probs = read_change(d), spec_problems(d)
        left = c["tasks"]["total"] - c["tasks"]["done"]
        if (left or probs) and not getattr(args, "force", False):
            die(f"{names[0]} is not ready to archive: "
                + "; ".join(([f"{left} task(s) not ticked"] if left else []) + probs[:4])
                + ". Finish it, or archive it as it is with --force.")
        r = openspec_cli("archive", names[0], "-y")
        if r is None:
            die("archiving merges the change into openspec/specs and needs the OpenSpec CLI: npm install -g @fission-ai/openspec")
        print(r[1])
        if r[0] != 0 or (root / "changes" / names[0]).is_dir():
            die(f"openspec archive did not finish (exit {r[0]}); the change is still open")
        spec_set(names[0], note="archived", stage=None)
        tell_lead("spec", change=names[0], stage="done", text=f"{names[0]} was archived: its requirements are now in the specs")
        return
    if act == "retire":
        if not names:
            die("usage: team spec retire CHANGE --note TEXT")
        return spec_retire(names[0], args.note)
    die(f"unknown: team spec {act} (init, list, show, new, update, task, stage, assign, claim, validate, archive, retire)")


# ------------------------------------------------------------- work graphs
# A work graph is a DAG of tasks: each names what it depends on, who does it and, optionally, the
# spec change it implements. With autopilot on, a task is briefed to its agent the moment its
# dependencies are done, and the end of that agent's turn moves the task on.

SPAWN_KEYS = ("backend", "model", "effort", "sandbox", "role", "cwd", "network", "group", "worktree", "turn_timeout")


def graph_path(gid):
    return PROJECTS / current_project() / "graphs" / f"{gid}.json"


def graph_lock():
    # Graph edits queue behind each other (18 MB graph): wait longer than the default. Nothing that holds this lock may
    # wait long for another lock (see recover_graph_task), or two processes wait on each other.
    return locked(PROJECTS / current_project() / "graphs" / "schedule", wait=90)


def graph_lead_out():
    return PROJECTS / current_project() / "lead" / "out"


def all_graphs():
    d = PROJECTS / current_project() / "graphs"
    return [g for g in (read_json(f) for f in sorted(d.glob("*.json"))) if g] if d.is_dir() else []


def load_graph(gid):
    if not NAME_RE.match(gid or ""):
        die("work graph ids are lowercase letters, digits and dashes")
    g = read_json(graph_path(gid))
    if not g:
        die(f"no work graph {gid!r} in project {current_project()} (create it with: team dag new -g {gid} --title ...)")
    return g


def graph_edit(gid, fn):
    """Change a graph under its lock. `fn` gets the graph and may die; what it returns is returned."""
    with graph_lock():
        g = load_graph(gid)
        previous = set(g["nodes"])
        out = fn(g)
        for nid in g["nodes"].keys() - previous:
            node = g["nodes"][nid]
            node.setdefault("id", nid)   # a hand-added node without an id crashed harness_ready_owner (10 Dec)
            node.setdefault("spec", "")
            node.setdefault("created", time.time())
            node.setdefault("hold", None)
            if not isinstance(node["spec"], str) or not isinstance(node["created"], (int, float)):
                die(f"task {nid}: spec must be a string and created must be a timestamp")
            if node["hold"] is not None and not isinstance(node["hold"], str):
                die(f"task {nid}: hold must be a string or null")
        save_graph(g)
    return out


def save_graph(g):
    g["updated"] = time.time()
    atomic_write(graph_path(g["id"]), json.dumps(g, indent=2))


def node_state(g, n):
    """A pending task is `ready` when everything it depends on is done, `waiting` until then."""
    s = n.get("status") or "pending"
    if s != "pending":
        return s
    harness = g.get("accept") == "harness"
    rework = (n.get("harness") or {}).get("rework") if harness else None
    if rework and any((g["nodes"].get(r) or {}).get("status") == "running" for r in rework["reviews"]):
        return "waiting"
    deps = [g["nodes"].get(d) for d in n.get("deps") or []]
    if not all(d and d.get("status") in ("done", "skipped") for d in deps):
        return "waiting"
    if harness and n.get("agent") == "lead" and not harness_merge_ready(g, deps):
        return "waiting"
    return "ready"


def node_log(n, what, note="", by=None):
    n["history"] = (n.get("history") or [])[-60:] + [dict(ts=time.time(), by=by or actor(), status=what, note=note or "")]


def agent_set_block(n, name):
    blocker = None
    for entry in reversed(n.get("history") or []):
        if entry["status"] == "note":
            continue
        if entry["status"] != "blocked":
            break
        blocker = entry.get("by")
        if blocker in RESERVED:
            return False
    return blocker == name


def graph_cycle(nodes):
    """The tasks caught in a dependency cycle, or None."""
    left = {i: sum(1 for d in n.get("deps") or [] if d in nodes) for i, n in nodes.items()}
    users = {}
    for i, n in nodes.items():
        for d in n.get("deps") or []:
            users.setdefault(d, []).append(i)
    free = [i for i, k in left.items() if not k]
    while free:
        for u in users.get(free.pop(), []):
            left[u] -= 1
            if not left[u]:
                free.append(u)
    return sorted(i for i, k in left.items() if k) or None


def graph_node_view(g, n, agents, creates_agents):
    spec = n.get("spec")
    v = dict(n, state=node_state(g, n), spec=spec if isinstance(spec, str) else "")
    v.pop("harness", None)
    v.pop("harness_report", None)
    if g.get("accept") == "harness":
        summary = harness_summary(g, n)
        if summary:
            v["harness"] = summary
    if v["state"] == "ready":
        if n.get("agent") == "lead":
            v["ready_note"] = "ready for the lead"
        elif not creates_agents and n.get("agent") and n["agent"] not in agents:
            v["ready_note"] = "no agent yet"
    return v


GRAPH_SUMMARY_THRESHOLD = 150
GRAPH_NODE_FIELDS = ("id", "title", "deps", "state", "agent", "spec", "created", "started", "ended",
                     "exclusive", "stalled", "ready_note")


def graph_dashboard_node(g, n, agents, creates_agents):
    v = graph_node_view(g, n, agents, creates_agents)
    # Its turn should be running, but its agent has no runner: the process died or was killed.
    v["stalled"] = v["state"] == "running" and bool(n.get("agent")) and time.time() - (n.get("started") or 0) > 20 \
        and not runner_pid(n["agent"])
    return v


def graph_view(g, full=False, summary=False):
    nodes, counts = [], {}
    creates_agents = autopilot_creates_agents(project_info())
    agents = {a["name"] for a in all_agents()} if not creates_agents else set()
    for n in g["nodes"].values():
        v = graph_dashboard_node(g, n, agents, creates_agents)
        counts[v["state"]] = counts.get(v["state"], 0) + 1
        if summary:
            v = {k: v[k] for k in GRAPH_NODE_FIELDS if k in v}
        elif not full:
            v["result"] = (n.get("result") or "")[:2500]
            v["history"] = (n.get("history") or [])[-12:]
        nodes.append(v)
    return dict(id=g["id"], title=g.get("title") or g["id"], created=g.get("created"), updated=g.get("updated"),
                autopilot=bool(g.get("autopilot")), auto_accept=bool(g.get("auto_accept")), accept=g.get("accept"), nodes=nodes,
                counts=counts, total=len(nodes), done=counts.get("done", 0) + counts.get("skipped", 0))


def graphs_sig():
    d = PROJECTS / current_project() / "graphs"
    parts = []
    try:
        with os.scandir(d) as it:
            for e in it:
                if e.name.endswith(".json"):
                    s = e.stat()
                    parts.append((e.name, s.st_mtime_ns, s.st_size))
    except OSError:
        pass
    creates = autopilot_creates_agents(project_info())
    agents = tuple(sorted(a["name"] for a in all_agents())) if not creates else ()
    return hash((tuple(sorted(parts)), creates, agents))


def make_node(nid, title="", description="", deps=(), agent="", spawn=None, spec="", retries=0, artifacts=None,
              exclusive=False):
    if not NAME_RE.match(nid or ""):
        die(f"task ids are lowercase letters, digits and dashes (max 31), not {nid!r}")
    if exclusive is not None and not isinstance(exclusive, bool):
        die(f"task {nid}: exclusive must be a boolean")
    n = dict(id=nid, title=title or nid, description=description or "", deps=list(dict.fromkeys(deps or [])),
             status="pending", agent=agent or "", spec=spec or "", created=time.time(), attempts=0)
    sp = {k: v for k, v in (spawn or {}).items() if k in SPAWN_KEYS and v not in (None, "", [], False)}
    if sp.get("backend") and sp["backend"] not in BACKENDS:
        die(f"task {nid}: backends are {', '.join(BACKENDS)}")
    if sp.get("sandbox") and sp["sandbox"] not in SANDBOXES:
        die(f"task {nid}: sandboxes are {', '.join(SANDBOXES)}")
    if sp:
        n["spawn"] = sp
    if retries:
        n["retries"] = int(retries)
    if artifacts:
        n["artifacts"] = gather_artifacts(artifacts)
    if exclusive:
        n["exclusive"] = True
    return n


def graph_check(g):
    for n in g["nodes"].values():
        for d in n.get("deps") or []:
            if d not in g["nodes"]:
                die(f"task {n['id']} depends on {d!r}, which is not in the graph")
            if d == n["id"]:
                die(f"task {n['id']} cannot depend on itself")
    loop = graph_cycle(g["nodes"])
    if loop:
        die("that would make a cycle between: " + ", ".join(loop))


def graph_accept_mode(g, mode):
    if mode == "harness":
        g["accept"] = mode
    elif mode == "manual":
        g.pop("accept", None)
    elif mode is not None:
        die("graph acceptance mode must be harness or manual")


def graph_create(gid, title="", auto_accept=False, nodes=(), accept=None):
    if not NAME_RE.match(gid or ""):
        die("work graph ids are lowercase letters, digits and dashes")
    path = graph_path(gid)
    with graph_lock():
        if path.exists():
            die(f"work graph {gid!r} already exists (team dag show -g {gid})")
        g = dict(id=gid, title=title or gid, created=time.time(), updated=time.time(), autopilot=False,
                 auto_accept=bool(auto_accept), nodes={})
        graph_accept_mode(g, accept)
        for x in nodes or []:
            n = make_node(x.get("id"), x.get("title"), x.get("description") or x.get("desc"), x.get("deps"),
                          x.get("agent"), x.get("spawn") or {k: x[k] for k in SPAWN_KEYS if k in x},
                          x.get("spec"), x.get("retries") or 0, x.get("artifacts"), x.get("exclusive"))
            if n["id"] in g["nodes"]:
                die(f"two tasks are named {n['id']!r}")
            node_log(n, "pending", "created")
            g["nodes"][n["id"]] = n
        graph_check(g)
        atomic_write(path, json.dumps(g, indent=2))
    return g


def nodes_from_spec(cid):
    """One task per group of a change's tasks.md, each after the one before."""
    c = read_change(open_change(cid), full=True)
    if not c["task_groups"]:
        die(f"{cid} has no tasks yet (tasks.md)")
    out, prev = [], None
    for i, grp in enumerate(c["task_groups"], 1):
        title = re.sub(r"^\d+(\.\d+)*\.?\s*", "", grp["title"]) or f"Part {i}"
        body = "Tasks of this part (tick each when done: team spec task %s ID):\n" % cid + \
            "\n".join(f"- {t['id']} {t['text']}" for t in grp["tasks"])
        out.append(dict(id=f"{cid[:22].rstrip('-')}-{i}", title=title, description=body, deps=[prev] if prev else [], spec=cid))
        prev = out[-1]["id"]
    return out


HARNESS_SHA = re.compile(r"[0-9a-fA-F]{40}")
HARNESS_READY = ("READY", "REPO", "BRANCH", "HEAD", "BASE", "HANDOFF", "CHECKS")
HARNESS_VERDICT = ("VERDICT", "GATE", "PACKAGE", "HEAD", "BASE")


def harness_lines(report):
    lines = (report or "").strip().splitlines()
    if len(lines) > 2 and (opening := re.match(r"`{3,}|~{3,}", lines[0])):
        fence = opening[0]
        closing = lines[-1].strip()
        if closing.startswith(fence) and not closing.strip(fence[0]):
            lines = lines[1:-1]
    return [line.strip().strip("`*").strip() for line in lines]


def harness_fields(report, keys):
    """The block (READY: ... or VERDICT: ...) whose lines start with these keys in order. Agents often
    narrate before it, so it may start on any line; the last complete block wins."""
    lines = harness_lines(report)
    for start in reversed([i for i, line in enumerate(lines) if line.startswith(keys[0] + ":")]):
        fields = {}
        # Blank lines and a BRANCH line the key list does not name may sit between the fields.
        block = [line for line in lines[start:start + 3 * len(keys)]
                 if line and not (line.partition(":")[0] == "BRANCH" and "BRANCH" not in keys)]
        for pos, (key, line) in enumerate(zip(keys, block)):
            label, _, value = line.partition(":")
            label = {"TESTS": "CHECKS", "TEST": "CHECKS"}.get(label.strip(), label.strip())
            if (label == key and not value.strip() and pos == len(keys) - 1 and pos + 1 < len(block)
                    and not block[pos + 1].lstrip().startswith(("#", "*"))):
                # The last field's value may start on the next line ("CHECKS:" then the check lines).
                value = block[pos + 1]
            if label != key or not value.strip():
                break
            fields[key.lower()] = value.strip().strip("`").strip()
        if len(fields) == len(keys) and HARNESS_SHA.fullmatch(fields["head"]):
            fields["head"] = fields["head"].lower()
            return fields
    return None


def harness_gate(n):
    name = n.get("agent") or ""
    if re.match(r"^review-\d", name):
        return "fidelity"
    if re.match(r"^code-review-\d", name):
        return "quality"
    return None


def harness_target(g, n, report=None):
    deps = [g["nodes"][i] for i in n.get("deps") or [] if i in g["nodes"]]
    candidates = [dep for dep in deps if dep.get("agent") and dep["agent"] not in RESERVED]
    builds = [dep for dep in candidates if harness_ready(dep)]
    if not builds:
        # A sole assigned dependency is still the target before its READY is available.
        builds = candidates
    if len(builds) > 1:
        # Fix rounds wired as separate tasks: other gates are never the target; the round whose READY is
        # the verdict's HEAD is; otherwise, when every round shares one branch, the latest round is.
        builds = [b for b in builds if not harness_gate(b)] or builds
        verdict = harness_fields(n.get("result") if report is None else report, HARNESS_VERDICT)
        # A stored verdict names the target only while the gate is done. A gate reopened for a newer round (a main
        # merge as its own task, 7 Dec: cr-seed-mbr-add-stage was briefed with the old, approved HEAD) reviews the
        # latest round.
        if verdict and (report is not None or n.get("status") == "done"):
            same = [b for b in builds if (harness_ready(b) or {}).get("head") == verdict["head"]]
            if len(same) == 1:
                return same[0]
            if same and len({harness_ready(b)["branch"] for b in same}) == 1:
                return max(same, key=lambda b: b.get("ended") or 0)
        readies = [harness_ready(b) for b in builds]
        if all(readies) and len({r["branch"] for r in readies}) == 1:
            return max(builds, key=lambda b: b.get("ended") or 0)
    return builds[0] if len(builds) == 1 else None


def harness_ready(n, report=None):
    if not n.get("agent") or n["agent"] in RESERVED:
        return None
    ready = None
    if report is None:
        state = n.get("harness") or {}
        ready = state.get("ready")
        report = "" if state.get("ready_conflict") else n.get("result") or ""
    if not ready and "READY:" in report:
        ready = harness_fields(report, HARNESS_READY)
        if ready:
            ready["repo"] = harness_repo(ready["repo"])
    # 16 Dec 00:4x (lead): a READY record without "repo" (hand-written on a review task) raised KeyError here and
    # sync-branches crashed every pass from 22:48 to 00:37, so no READY head got its pre-review or lanes.
    return ready if ready and ready.get("repo") in ("core", "admin") else None


def harness_repo(repo):
    r"""Agents name the repository many ways (core, Gsa.Core, C:\Projects\Gsa.Core)."""
    name = re.split(r"[\\/]", (repo or "").strip().strip("`").rstrip("\\/"))[-1].lower()
    if name in ("core", "gsa.core") or name.startswith("gsa.core"):
        return "core"
    if name in ("admin", "gsa.admin.next") or name.startswith("gsa.admin"):
        return "admin"
    return repo


def harness_review_nodes(g, build):
    return [n for n in g["nodes"].values() if build["id"] in (n.get("deps") or []) and harness_gate(n)]


def harness_verdict(n, report):
    gate = harness_gate(n)
    fields = harness_fields(report, HARNESS_VERDICT)
    if (not gate or not fields or fields["gate"] != gate
            or fields["verdict"] not in ("approve", "conditions", "return")):
        return None
    return fields


def harness_merge_ready(g, deps):
    reviews = {}
    for n in deps:
        if (gate := harness_gate(n)) and (build := harness_target(g, n)):
            reviews.setdefault(build["id"], {}).setdefault(gate, []).append(n)
    for build_id, gates in reviews.items():
        if gates.keys() != {"fidelity", "quality"}:
            continue
        build = g["nodes"][build_id]
        ready = harness_ready(build)
        if build.get("status") != "done" or not ready:
            return False
        for nodes in gates.values():
            for n in nodes:
                verdict = harness_verdict(n, n.get("result"))
                if (n.get("status") != "done" or not verdict or verdict["verdict"] != "approve"
                        or verdict["head"] != ready["head"] or verdict["package"] != ready["ready"]):
                    return False
    return True


def harness_summary(g, n):
    gate = harness_gate(n)
    build = harness_target(g, n) if gate else n if harness_ready(n) else None
    if not build:
        return None
    state = build.get("harness") or {}
    verdicts = {key: {k: v for k, v in value.items() if k != "report"}
                for key, value in (state.get("verdicts") or {}).items() if not gate or key == gate}
    return dict(round=state.get("round", 1), verdicts=verdicts)


def harness_handoff(g, n):
    build = harness_target(g, n) if harness_gate(n) else None
    if build and (ready := harness_ready(build)):
        gate = harness_gate(n)
        last = ((build.get("harness") or {}).get("verdicts") or {}).get(gate)
        previous = last or harness_verdict(n, n.get("result"))
        note = f"Review package {ready['ready']} at HEAD {ready['head']} and report the {gate} VERDICT for that HEAD."
        if previous and previous["head"] != ready["head"]:
            note += f" Review only the change since the HEAD in your previous verdict, {previous['head']}."
        return note, []
    state = n.get("harness") or {}
    rework = state.get("rework")
    if rework:
        context = [dict(label=f"{gate.capitalize()} conditions at {verdict['head']}", text=verdict["report"])
                   for gate, verdict in state["verdicts"].items()
                   if verdict["head"] == rework["head"] and verdict["verdict"] == "conditions"]
        return "Fix these conditions on the same branch and report a new READY with the new HEAD.", context
    return "", []


def node_brief(g, n, harness_note=""):
    hist = n.get("history") or []
    runs = [i for i, h in enumerate(hist) if h.get("status") == "running"]
    # Open conditions from the tasks that review this one. A task sent back for them may start a fresh thread (one
    # per task), and `team dag show` lists a verdict's metadata only, so the findings travel in the brief (4 Dec:
    # builder-heavy-1 Q36 got the original brief again and had to ask the lead for the gate findings).
    conditions = []
    if len(runs) > 1 or n.get("attempts", 0) > 1:
        for d in (g.get("nodes") or {}).values():
            res = d.get("result") or ""
            if n["id"] not in (d.get("deps") or []) or d.get("status") in ("done", "skipped") \
                    or "VERDICT: conditions" not in res:
                continue
            text = res[res.find("VERDICT: conditions"):]
            cut = re.search(r"(?m)^#+\s*(Checks run|Not checked|Housekeeping)\b", text)
            text = (text[:cut.start()] if cut else text).strip()
            if len(text) > 4000:
                text = text[:4000].rstrip() + "\n[cut: the rest is on that task]"
            conditions += [f"Open conditions from `{d['id']}` ({d.get('agent') or '?'}), to fix in this round:", "", text, ""]
    # 9 Dec (owner, on parity-6's dashboard: "got the same duplicate ticket"): a fix round opened with the whole
    # original brief, so it read as the same task handed out twice. A fix round now says so first, puts the
    # conditions next, and keeps the original brief at the end for reference only.
    if conditions:
        lines = [f"FIX ROUND for task `{n['id']}` of the work graph \"{g.get('title') or g['id']}\" ({n['title']}). "
                 "This is not a new task: fix only the conditions below, on the same branch and worktree, "
                 "and report a new READY with the new HEAD.", ""]
    else:
        lines = [f"Task `{n['id']}` of the work graph \"{g.get('title') or g['id']}\": {n['title']}", ""]
    if n.get("description") and not conditions:
        lines += [n["description"].strip(), ""]
    if n.get("spec"):
        spec = f"It implements the OpenSpec change `{n['spec']}`. Read it first (`team spec show {n['spec']}`)"
        if g.get("accept") == "harness":
            spec += ". The spec keeper ticks the tasks after merge."
        else:
            spec += f" and tick its tasks as you finish them (`team spec task {n['spec']} TASK_ID`)."
        lines += [spec, ""]
    back = [(i, h) for i, h in enumerate(hist)
            if h.get("status") == "pending" and h.get("note") and h.get("by") in ("lead", "owner")]
    previous_brief = runs[-2] if len(runs) > 1 else -1      # the last one is this brief, logged just before it
    # A note left since the previous brief is always shown: a task put back after a pause or an outage keeps its
    # attempt count, so `attempts > 1` alone hid "continue from your worktree" (3 Dec).
    if back and (n.get("attempts", 0) > 1 or back[-1][0] > previous_brief):
        lines += [f"This task was sent back by the {back[-1][1]['by']} with this note: {back[-1][1]['note']}", ""]
    if harness_note:
        lines += [harness_note, ""]
    lines += conditions
    if conditions and n.get("description"):
        lines += ["Original brief, for reference only (already done except for the conditions above):", "",
                  n["description"].strip(), ""]
    flag = "" if g["id"] == "main" else f" -g {g['id']}"
    outcome = ("Finish this turn with the report required by the harness."
               if g.get("accept") == "harness"
               else "Finishing this turn with your report completes the task: the report is recorded on it and the "
                    "tasks that depend on it start.")
    lines += [outcome + " If you cannot finish, say so plainly in the report and mark the "
              f"task yourself: `team dag set {n['id']} --status blocked --note \"why\"{flag}`."]
    return "\n".join(lines)


def notify_ready_for_lead(g, n):
    out = graph_lead_out()
    # The same node keeps its identity after its inbox event moves to read/.
    name = f"{g['id']}.{n['id']}.{n.get('created', 0)}.json"
    if not (out / name).exists() and not (out / "read" / name).exists():
        ev = dict(kind="dag", agent="lead", project=current_project(), ts=time.time(), graph=g["id"], node=n["id"],
                  status="ready", text=f"{n['title']}: ready for the lead")
        atomic_write(out / name, json.dumps(ev, indent=2))


def is_external_agent(name):
    """Agents run outside the team (project setting external_agents: names or fnmatch patterns such as ui-*)."""
    try:
        patterns = project_info().get("external_agents") or []
    except Exception:
        return False
    return any(fnmatch.fnmatchcase(name, p) for p in patterns)


def recover_graph_task(g, n):
    name = n.get("agent")
    if not name or name in RESERVED or runner_pid(name) or active_turn(name):
        return
    adir = agent_dir(name)
    if is_external_agent(name):
        # A task held by a session the team does not run (a Claude desktop session) has no runner to lose.
        return
    active = read_json(adir / "turn.active") or {}
    if pid_alive(active.get("pid")):
        return
    started = n.get("started") or 0
    key = (g["id"], n["id"])
    for path in sorted((adir / "turns").glob("*.meta.json"), reverse=True):
        meta = read_json(path) or {}
        if (meta.get("started") or 0) < started:
            break
        refs = meta.get("graph_tasks")
        if refs is None:
            refs = [m.get("node") or {} for m in meta.get("messages") or []]
        ref = next((r for r in refs if (r.get("graph"), r.get("id")) == key
                    and r.get("attempt", n.get("attempts")) == n.get("attempts")), None)
        if meta.get("ended") and meta.get("status") and ref:
            report = read_text(path.with_name(path.name.replace(".meta.json", ".last.md")))
            if not report:
                events = path.with_name(path.name.replace(".meta.json", ".events.jsonl"))
                report = next((e["text"] for e in reversed(turn_entries(events, meta.get("backend") or "codex"))
                               if e["kind"] == "message"), "")
            res = {}
            record_task_result(g, n["id"], name, meta["status"], report, meta["turn"], meta.get("error") or "",
                               meta.get("breaches"), ref.get("attempt"), res)
            if res:
                # Save before removing any queued brief or reporting the recovery.
                save_graph(g)
                log_task_attachment(g["id"], n["id"], name, meta["turn"], res)
                if res.get("ready_conflict"):
                    notify_ready_conflict(g["id"], n["id"], name, res["note"])
                if res.get("blocked_build"):
                    emit(name, "dag", graph=g["id"], node=res["blocked_build"], status="blocked", text=res["reason"])
            break
    if n.get("status") == "running":
        if time.time() - started < 20:
            return                  # the detached runner may still be starting
        note = "agent's runner ended without a report"
        harness_reopen(n, note)
        save_graph(g)
        diagnostic("dag", "stale task recovered", graph=g["id"], task=n["id"], agent=name, note=note)
    # This runs under the graph lock: never wait long for the agent's delivery lock, whose holder may itself be
    # waiting for the graph lock (gsa 6 Dec: a runner held the graph lock 10 min this way). The stale brief is left for
    # the next pass instead.
    try:
        with delivery_lock(name, wait=2):
            for path in pending(name):
                ref = (read_json(path) or {}).get("node") or {}
                if (ref.get("graph"), ref.get("id")) == key:
                    archive_message(path, "recovered")
    except TimeoutError:
        diagnostic("dag", "recovered brief left for the next pass", graph=g["id"], task=n["id"], agent=name)


def reserve_graph_tasks(gid, only):
    with graph_lock():
        graphs = all_graphs()
        creates_agents = autopilot_creates_agents(project_info())
        agents = {a["name"]: a for a in all_agents()}
        running, ready = [], []
        deferred = {}
        waiting_slots = {}
        ready_count = 0
        for g in graphs:
            for n in g["nodes"].values():
                if n.get("status") == "running":
                    recover_graph_task(g, n)
        for g in graphs:
            for n in g["nodes"].values():
                state = node_state(g, n)
                who = n.get("agent")
                if state == "running":
                    running.append(n)
                    waiting = read_json(agent_dir(who) / "turn.wait") if who in agents else None
                    if waiting and pid_alive(waiting.get("runner")):
                        waiting_slots[f"{g['id']}/{n['id']}"] = dict(
                            agent=who, reason=waiting.get("reason") or "turn slot", group=agents[who].get("group") or "")
                if state != "ready":
                    continue
                selected = (g["id"] == gid and n["id"] == only) if only else g.get("autopilot")
                if selected:
                    ready_count += 1
                task = f"{g['id']}/{n['id']}"
                if who == "lead":
                    notify_ready_for_lead(g, n)
                    if selected:
                        deferred[task] = "ready for the lead"
                elif who not in RESERVED and (who in agents or creates_agents):
                    if g.get("autopilot") or (only and g["id"] == gid and n["id"] == only):
                        if who:
                            ready.append((g, n))
                        elif selected:
                            deferred[task] = "agent missing"
                elif selected:
                    deferred[task] = "agent missing"
        busy = {n.get("agent") for n in running}
        available = []
        for g, n in ready:
            if n.get("exclusive"):
                who = n["agent"]
                if who in busy or agents.get(who, {}).get("off"):
                    deferred[f"{g['id']}/{n['id']}"] = "agent busy"
                    continue
                if who in agents:
                    folder = agent_dir(who)
                    held = (read_json(folder / "turn.wait") or {}, read_json(folder / "turn.slot") or {})
                    if active_turn(who) or any(pid_alive(record.get("runner")) for record in held):
                        deferred[f"{g['id']}/{n['id']}"] = "agent busy"
                        continue
            available.append((g, n))
        ready = available

        # An exclusive task (a recording window, a Linux lane) runs alone among agents that write: read-only agents
        # (reviewers, researchers) build nothing, so they keep working while it waits for its turn and while it runs.
        writes = lambda n: agents.get(n.get("agent"), {}).get("sandbox") != "read-only"
        def defer_writers(reason):
            for g, n in ready:
                if (writes(n) or n.get("exclusive")) and (not only or (g["id"] == gid and n["id"] == only)):
                    deferred[f"{g['id']}/{n['id']}"] = reason

        writers = sorted({n["agent"] for n in running if n.get("agent") and writes(n)})
        if any(n.get("exclusive") for n in running):
            defer_writers("exclusive task running")
            ready = [(g, n) for g, n in ready if not writes(n) and not n.get("exclusive")]
        exclusive = next(((g, n) for g, n in ready if n.get("exclusive")), None)
        if exclusive:
            defer_writers("exclusive task waiting for writers: " + ", ".join(writers) if writers
                          else "exclusive task has priority")
            readers = [(g, n) for g, n in ready if not writes(n) and not n.get("exclusive")]
            ready = readers + ([] if any(writes(n) for n in running) else [exclusive])
        if only:
            ready = [(g, n) for g, n in ready if g["id"] == gid and n["id"] == only]

        # Started work first (18 Dec): a task an agent already worked on and that came back to it (a turn timeout, a
        # stopped turn, a fix round) is briefed before a fresh task for the same agent. Its work is often still
        # uncommitted in the agent's clone, and a fresh task there switches branches over it.
        ready.sort(key=lambda gn: 0 if gn[1].get("attempts") else 1)
        todo, changed = [], {}
        for g, n in ready:
            who = n["agent"]
            if who in busy:
                deferred[f"{g['id']}/{n['id']}"] = "agent busy"
                continue
            # An agent switched off (its backend's quota or account is out) is never briefed, also not when a gate
            # sends a task straight back to it; the task waits until the agent is switched on again.
            if agents.get(who, {}).get("off"):
                deferred[f"{g['id']}/{n['id']}"] = "agent switched off"
                continue
            deferred.pop(f"{g['id']}/{n['id']}", None)
            busy.add(who)
            n.update(status="running", started=time.time(), ended=None, attempts=n.get("attempts", 0) + 1)
            n.pop("error", None)
            n.pop("harness_report", None)
            node_log(n, "running", f"briefed {who}", by=actor() if only else "autopilot")
            changed[g["id"]] = g
            todo.append((g, n))
        for g in changed.values():
            save_graph(g)
        return todo, creates_agents, ready_count, deferred, waiting_slots


def dag_advance(gid=None, only=None):
    """Schedule across the project. Return the tasks briefed in the caller's graph."""
    todo, creates_agents, ready_count, deferred, waiting_slots = reserve_graph_tasks(gid, only)
    started, briefed = [], []
    for g, n in todo:
        nid, graph = n["id"], g["id"]
        context = [dict(label=f"Result of task {d} ({g['nodes'][d].get('title', d)})", text=g["nodes"][d]["result"])
                   for d in n.get("deps") or [] if (g["nodes"].get(d) or {}).get("result")]
        ref = dict(graph=graph, id=nid, attempt=n["attempts"])
        note = ""
        if g.get("accept") == "harness":
            note, review_context = harness_handoff(g, n)
            context.extend(review_context)
        brief = node_brief(g, n, note)
        try:
            if (agent_dir(n["agent"]) / "agent.json").exists():
                enqueue(n["agent"], brief, context=context, node=ref, artifacts=n.get("artifacts"))
                start_runner(n["agent"])
            elif creates_agents and autopilot_creates_agents(project_info()):
                sp = dict(n.get("spawn") or {})
                if sp.get("worktree") is True:
                    sp["worktree"] = ""
                create_agent(n["agent"], brief, context=context, node=ref, artifacts=n.get("artifacts"), **sp)
            else:
                def unreserve(current):
                    task = current["nodes"][nid]
                    if task.get("status") == "running" and task.get("started") == n["started"]:
                        task.update(status="pending", started=None, attempts=task["attempts"] - 1)
                        node_log(task, "pending", "agent unavailable", by="autopilot")
                graph_edit(graph, unreserve)
                deferred[f"{graph}/{nid}"] = "agent missing"
                continue
            briefed.append(f"{graph}/{nid}")
            if graph == gid:
                started.append(nid)
        except (SystemExit, OSError) as e:
            why = getattr(e, "msg", "") or "could not brief the agent"

            def fail(g2, nid=nid, why=why):
                n2 = g2["nodes"].get(nid)
                if n2:
                    n2.update(status="failed", error=why, ended=time.time())
                    node_log(n2, "failed", why, by="autopilot")
            graph_edit(graph, fail)
            deferred[f"{graph}/{nid}"] = "briefing failed"
    diagnostic("dag", "scheduling pass", graph=gid, ready=ready_count, briefed=briefed, deferred=deferred,
               waiting_slots=waiting_slots)
    diagnostic("dag", "scheduling scope", level=logging.DEBUG, graph=gid, task=only,
               autopilot_creates_agents=creates_agents)
    return started


def harness_reopen(n, note):
    n.update(status="pending", started=None, ended=None)
    n.pop("error", None)
    node_log(n, "pending", note, by="autopilot")


def harness_ready_owner(g, n, ready):
    """Find an existing owner when the task does not identify the package or its owner."""
    package, branch = ready["ready"], ready["branch"]
    owners = []
    for other in g["nodes"].values():
        accepted = (other.get("harness") or {}).get("ready")
        # .get: a READY the lead accepted by hand may lack a field (gsa 9 Dec: one such entry stopped every brief pass).
        if other.get("id") != n["id"] and accepted and (accepted.get("ready") == package or accepted.get("branch") == branch):
            owners.append(other["id"])
    if not owners:
        return None
    task_text = "\n".join(n.get(field) or "" for field in ("id", "title", "description"))
    names = "|".join(re.escape(name) for name in (package, branch, *owners))
    if not re.search(rf"(?<![\w])(?:{names})(?![\w])", task_text, re.IGNORECASE):
        return owners[0]
    return None


def harness_accept_build(g, n, ready, res=None):
    previous = harness_ready(n)
    state = n.setdefault("harness", {})
    # Reaccept reads the saved report, which alone cannot establish ownership.
    if not previous or (n.get("status") == "review" and not state.get("ready")):
        owner = harness_ready_owner(g, n, ready)
        if owner:
            state["ready_conflict"] = True
            if res is not None:
                res["ready_conflict"] = True
            return "review", (f"READY names package {ready['ready']} on branch {ready['branch']}, which task {owner} "
                              f"already owns. Report it on {owner} or its fix task, and send NOT READY if {n['id']} is unfinished.")
    rework = state.get("rework")
    if previous and ready["ready"] != previous["ready"] and all(ready[k] == previous[k] for k in ("repo", "branch")):
        # The same branch in the same repository is the same package, whatever name the agent gives it.
        ready["ready"] = previous["ready"]
    if previous and any(ready[k] != previous[k] for k in ("ready", "repo", "branch")):
        return "review", "READY changed the package, repository or branch"
    if rework and ready["head"] == rework["head"]:
        return "review", "fixing conditions requires a new READY HEAD"
    state.setdefault("round", 1)
    state["ready"] = ready
    state.pop("ready_conflict", None)
    state.pop("rework", None)
    if previous and previous["head"] != ready["head"]:
        state["round"] += 1
        for review in harness_review_nodes(g, n):
            if review.get("status") == "done":
                harness_reopen(review, f"review the changes at {ready['head']}")
    return "done", f"accepted READY at {ready['head']} (round {state['round']})"


def harness_roots(n, report):
    """The clones a report's SHAs may live in: the agent's own, the project root and the REPO line's sibling."""
    a = read_json(agent_dir(n["agent"]) / "agent.json") or {}
    roots = [r for r in [a.get("cwd"), *(a.get("add_dirs") or [])] if r and Path(r).is_dir()]
    # Agents that run outside the team (desktop sessions) have no clone here: try the project root and the
    # sibling folder the report's REPO line names (REPO: Gsa.Admin.Next -> <projects>/Gsa.Admin.Next).
    try:
        root = Path(project_info()["root"])
        roots.append(str(root))
        repo = re.search(r"^\W*REPO:\W*(\S+)", report, re.M)
        if repo:
            value = repo.group(1).strip("`").rstrip("\\/")
            # 20 Dec (gsa): design sessions write a path (REPO: C:\Projects\Gsa.Admin.Next\.claude\worktrees\x) or a
            # short name (REPO: admin) that is no folder's exact name, so every design READY was refused. Use the path
            # itself when it exists, then each part of it as a sibling, then a sibling clone whose name contains it.
            if Path(value).is_absolute() and Path(value).is_dir():
                roots.append(value)
            parts = [p for p in reversed(re.split(r"[\\/]", value)) if p]
            for name in parts:
                sibling = root.parent / name
                if sibling.is_dir() and sibling != root and str(sibling) not in roots:
                    roots.append(str(sibling))
            if parts and len(parts[0]) >= 3:
                key = parts[0].lower()
                for sibling in sorted(root.parent.iterdir()):
                    if (key in sibling.name.lower() and sibling != root and (sibling / ".git").exists()
                            and str(sibling) not in roots):
                        roots.append(str(sibling))
    except Exception:
        pass
    return roots


def harness_sha_resolves(roots, sha):
    for root in roots:
        try:
            out = subprocess.run(["git", "-C", root, "cat-file", "-e", sha + "^{commit}"],
                                 capture_output=True, timeout=20, creationflags=NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            continue
        if out.returncode == 0:
            return True
    return False


def harness_expand_shas(n, report):
    """Agents often send a short HEAD or BASE (8 or 12 characters). Expand one that names exactly one commit in the
    agent's own clone; a garbled SHA does not resolve and stays as it is, so the report still waits for the lead."""
    if not report or not n.get("agent") or not re.search(r"^\W*(?:HEAD|BASE):", report, re.M):
        return report
    roots = harness_roots(n, report)

    def resolves(sha):
        for root in roots:
            try:
                out = subprocess.run(["git", "-C", root, "cat-file", "-e", sha + "^{commit}"],
                                     capture_output=True, timeout=20, creationflags=NO_WINDOW)
            except (OSError, subprocess.SubprocessError):
                continue
            if out.returncode == 0:
                return True
        return False

    def expand(m):
        short = m.group(2)
        if len(short) == 40:
            # A full SHA with a typo in its tail (gsa 10 Dec: parity-3's READY named 42bae35acb9b5b81..., the commit is
            # 42bae35acb9b898e...): keep it when it resolves, otherwise expand its first 12 characters if they name
            # exactly one commit. Anything else stays as it is.
            if resolves(short):
                return m.group(0)
            short = short[:12]
        for root in roots:
            try:
                out = subprocess.run(["git", "-C", root, "rev-parse", "--verify", "-q", short + "^{commit}"],
                                     capture_output=True, text=True, timeout=20, creationflags=NO_WINDOW)
            except (OSError, subprocess.SubprocessError):
                continue
            full = out.stdout.strip().lower()
            if out.returncode == 0 and HARNESS_SHA.fullmatch(full) and full.startswith(short.lower()):
                return m.group(1) + full
        return m.group(0)
    return re.sub(r"^(\W*(?:HEAD|BASE):\W*)([0-9a-fA-F]{7,40})(?![0-9a-fA-F])", expand, report, flags=re.M)


def harness_same_package(build, ready, package, dependencies=()):
    """A verdict at the build's exact HEAD names the package by its READY name, its branch, the build task
    or the WP id in the handoff; any of these identifies the same package."""
    def bare(name):
        name = (name or "").strip().strip("`").lower()
        return name[3:] if name.startswith(("wp/", "wp-")) else name
    names = {ready["ready"], ready["branch"], build["id"], Path(ready.get("handoff") or "").stem}
    for dep in dependencies:
        previous = harness_ready(dep) if not harness_gate(dep) else None
        if previous and previous["branch"] == ready["branch"]:
            names.update((previous["ready"], Path(previous.get("handoff") or "").stem))
    return bare(package) in {bare(x) for x in names if x}


def harness_accept_review(g, n, report, res):
    build = harness_target(g, n, report)
    verdict = harness_verdict(n, report)
    ready = harness_ready(build) if build else None
    dependencies = [g["nodes"][dep] for dep in n.get("deps") or [] if dep in g["nodes"]]
    if verdict and ready and verdict["head"] == ready["head"] and harness_same_package(
            build, ready, verdict["package"], dependencies):
        verdict["package"] = ready["ready"]
    if not verdict or not ready or verdict["head"] != ready["head"] or verdict["package"] != ready["ready"]:
        return "review", "expected a VERDICT for this gate, package and current build HEAD"
    state = build.setdefault("harness", {})
    rework = state.get("rework")
    if build.get("status") not in ("done", "blocked") and not rework:
        return "review", "the build has no accepted READY for this review"
    state["ready"] = ready
    round_number = state.setdefault("round", 1)
    gate = verdict["gate"]
    decision = verdict["verdict"]
    state.setdefault("verdicts", {})[gate] = dict(verdict, round=round_number, report=report)
    note = f"{gate} verdict {decision} at {verdict['head']} (round {round_number})"
    if decision == "approve":
        return "done", note
    if build.get("status") == "blocked":
        return "blocked", note
    heads = state.setdefault("conditions_heads", [])
    if decision == "conditions" and verdict["head"] not in heads:
        heads.append(verdict["head"])
    if decision == "return" or len(heads) >= 2:
        reason = f"{note}. " + ("Second round of conditions. " if decision == "conditions" else "") + "Lead decision required."
        state.pop("rework", None)
        build.update(status="blocked", ended=time.time(), error=reason)
        node_log(build, "blocked", reason, by="autopilot")
        res.update(blocked_build=build["id"], reason=reason)
        return "blocked", note
    if not rework:
        reviews = [review["id"] for review in harness_review_nodes(g, build)]
        state["rework"] = dict(head=verdict["head"], reviews=reviews)
        harness_reopen(build, note)
    n.update(started=None, ended=None)
    return "pending", note


def harness_accept(g, n, report, res):
    if harness_gate(n):
        return harness_accept_review(g, n, report, res)
    if ready := harness_ready(n, report or ""):
        # gsa 15 Dec: apps-claims-management-1-2 was re-accepted at 4ab74e4fa0a71a7b..., a garbled HEAD (the commit
        # is 4ab74e4fa8aa3377...), and its code review could not find the commit. A HEAD that names no commit in
        # any clone waits for the lead.
        if n.get("agent") and not harness_sha_resolves(harness_roots(n, report or ""), ready["head"]):
            return "review", f"READY HEAD {ready['head']} is not a commit in the agent's clone or the project; send the exact HEAD"
        return harness_accept_build(g, n, ready, res)
    if re.match(r"^archaeology(?:-|$)", n.get("agent") or "") and re.match(r"\s*FACTS:[^\S\r\n]*\S", report or ""):
        return "done", "accepted FACTS report"
    first_line = next((line.strip() for line in (report or "").splitlines() if line.strip()), "")
    if re.match(r"^(?:\*\*\s*)?(?:NOT READY|BLOCKED)\b", first_line, re.I):
        return "blocked", first_line
    return "review", "waiting for the lead's check"


def record_task_result(g, nid, agent, status, report, turn, error, breaches, attempt, res):
    n = g["nodes"].get(nid)
    if not n:
        return
    harness = g.get("accept") == "harness"
    if n.get("agent") != agent or (attempt is not None and attempt != n.get("attempts")):
        return
    if turn <= (n.get("turn") or 0) and n.get("status") != "running":
        return
    n["turn"] = turn
    submitted = n.pop("harness_report", None) if harness else None
    result = submitted or report
    if n.get("status") != "running":         # the agent or the lead already moved it
        if result and not n.get("result"):
            n["result"] = result
        return
    n["ended"] = time.time()
    if status == "ok" and harness and not breaches:
        result = harness_expand_shas(n, result)
        n["status"], note = harness_accept(g, n, result, res)
        if n["status"] == "blocked":
            n["error"] = note
    elif status == "ok":
        n["status"] = "done" if g.get("auto_accept") and not breaches else "review"
        note = "turn finished" + ("" if n["status"] == "done" else "; waiting for the lead's check") \
            + (f"; it tripped {len(breaches)} of its limits, so it needs a look" if breaches else "")
    elif status != "stopped" and n.get("attempts", 1) <= int(n.get("retries") or 0):
        n["status"], note = "pending", f"turn {status}; retrying ({n.get('attempts', 1)} of {n.get('retries')} retries used)"
    else:
        n["status"], n["error"] = "failed", (error or f"the turn was {status}")[:1500]
        note = n["error"]
    if harness or result:
        n["result"] = result or ""
    node_log(n, n["status"], note, by=agent)
    res["note"] = note
    left = [x for x in g["nodes"].values() if x.get("status") not in ("done", "skipped")]
    res.update(status=n["status"], title=n.get("title") or nid, left=len(left), total=len(g["nodes"]),
               result_chars=len(result or ""))


def notify_ready_conflict(gid, nid, agent, note):
    emit(agent, "dag", graph=gid, node=nid, status="review", text=note)
    enqueue(agent, note)


def dag_turn_done(gid, nid, agent, status, report, turn, error="", breaches=None, attempt=None, advance=True):
    """Record a completed graph turn, then let autopilot work on newly ready tasks."""
    res = {}
    graph_edit(gid, lambda g: record_task_result(g, nid, agent, status, report, turn, error, breaches, attempt, res))
    if res:
        log_task_attachment(gid, nid, agent, turn, res)
        text = f"{res['title']}: {res['status']}" + (f". The whole graph is done ({res['total']} tasks)." if not res["left"] else "")
        if res.get("ready_conflict"):
            notify_ready_conflict(gid, nid, agent, res["note"])
        else:
            emit(agent, "dag", graph=gid, node=nid, status=res["status"], text=text)
        if res.get("blocked_build"):
            emit(agent, "dag", graph=gid, node=res["blocked_build"], status="blocked", text=res["reason"])
    if advance:
        dag_advance(gid)


def log_task_attachment(gid, nid, name, turn, res):
    # Failure notes can contain backend output. Harness notes come from the parser.
    note = res.get("note") or ""
    if res["status"] == "failed":
        note = "turn failed"
    diagnostic("dag", "task report attached", graph=gid, task=nid, agent=name, turn=turn,
               outcome=res["status"], note=note, result_chars=res["result_chars"])

DAG_STATE_ORDER = ("running", "review", "ready", "failed", "blocked", "waiting", "done", "skipped")


def dag_summary(v):
    areas = {}
    for n in v["nodes"]:
        spec = n.get("spec") or ""
        area = spec.split("-", 1)[0] if spec else ""
        groups = areas.setdefault(area, {"counts": {}, "changes": {}})
        change = groups["changes"].setdefault(spec, {})
        for counts in (groups["counts"], change):
            counts[n["state"]] = counts.get(n["state"], 0) + 1
    return dict({k: value for k, value in v.items() if k != "nodes"}, areas=[
        dict(area=area, counts=groups["counts"], changes=[
            dict(spec=spec, counts=counts) for spec, counts in sorted(groups["changes"].items())
        ]) for area, groups in sorted(areas.items())
    ])


def dag_show_text(v):
    acceptance = ("harness reports count as done" if v.get("accept") == "harness"
                  else "finished turns count as done" if v["auto_accept"] else "finished turns wait for the lead's check")
    lines = [f"{v['id']} · {v['title']} · {v['done']}/{v['total']} done · autopilot {'on' if v['autopilot'] else 'off'}"
             f" · {acceptance}"]
    if "areas" in v:
        rows = [("Area / spec change", v["counts"])]
        for a in v["areas"]:
            rows.append((a["area"] or "No spec change", a["counts"]))
            rows.extend((f"  {c['spec']}", c["counts"]) for c in a["changes"] if c["spec"])
        width = max(len(label) for label, _ in rows)
        lines.append(f"  {'Area / spec change':<{width}} " + " ".join(f"{s:>8}" for s in DAG_STATE_ORDER))
        lines.extend(f"  {label:<{width}} " + " ".join(f"{counts.get(s, 0):>8}" for s in DAG_STATE_ORDER)
                     for label, counts in [("Total", v["counts"])] + rows[1:])
        return "\n".join(lines)
    for n in sorted(v["nodes"], key=lambda n: (DAG_STATE_ORDER.index(n["state"]), n.get("created") or 0)):
        deps = f"  after {', '.join(n['deps'])}" if n.get("deps") else ""
        who = f"  @{n['agent']}" if n.get("agent") else ""
        spec = f"  spec:{n['spec']}" if n.get("spec") else ""
        lines.append(f"  {n['state']:<8} {n['id']:<26} {n['title'][:56]}{who}{deps}{spec}{dag_node_labels(n)}")
    return "\n".join(lines)


def dag_node_labels(n):
    labels = [n.get("ready_note"), "exclusive" if n.get("exclusive") else None]
    if harness := n.get("harness"):
        labels.append(f"round {harness['round']}")
        labels.extend(f"{gate} {v['verdict']} (round {v['round']}, {v['head'][:12]})"
                      for gate, v in sorted(harness["verdicts"].items()))
    return "".join(f" · {label}" for label in labels if label)


def cmd_dag(args):
    act, names, gid = args.action, list(args.names or []), args.graph or "main"
    if act == "set" and args.dep:
        die("team dag set does not accept --dep. Use team dag link DEP TASK [-g GRAPH].")

    def one(what="NODE"):
        if not names:
            die(f"usage: team dag {act} {what} [-g GRAPH]")
        return names[0]

    def after(text):
        print(text)
        started = dag_advance(gid)
        if started:
            print("autopilot briefed: " + ", ".join(started))

    if act == "list":
        gs = [graph_view(g) for g in all_graphs()]
        if args.json:
            print(json.dumps(gs, indent=2))
        elif not gs:
            print("no work graphs yet (team dag new --title ... , then team dag add NODE --title ...)")
        for v in gs if not args.json else []:
            c = v["counts"]
            print(f"{v['id']:<20} {v['done']}/{v['total']} done  running {c.get('running', 0)}  ready {c.get('ready', 0)}  "
                  f"review {c.get('review', 0)}  failed {c.get('failed', 0)}  autopilot {'on' if v['autopilot'] else 'off'}  {v['title']}")
        return
    if act == "new":
        nodes, title, accept = [], args.title, args.accept
        if args.file:
            spec = json.loads(Path(args.file).read_text(encoding="utf-8-sig"))
            nodes, title = spec.get("nodes") or [], title or spec.get("title")
            if spec.get("auto_accept"):
                args.auto_accept = True
            if accept is None:
                accept = spec.get("accept")
        if args.from_spec:
            nodes, title = nodes + nodes_from_spec(args.from_spec), title or f"Change {args.from_spec}"
        g = graph_create(gid, title or "", args.auto_accept, nodes, accept=accept)
        print(f"work graph {gid} created with {len(g['nodes'])} task(s). Add tasks with: team dag add NODE --title ... "
              f"[--dep NODE] [--agent NAME]; start it with: team dag start" + ("" if gid == "main" else f" -g {gid}"))
        dag_advance()
        return
    if act == "show":
        g = load_graph(gid)
        if names:
            n = g["nodes"].get(names[0]) or die(f"no task {names[0]!r} in graph {gid}")
            n = graph_node_view(g, n, {a["name"] for a in all_agents()}, autopilot_creates_agents(project_info()))
            if args.json:
                print(json.dumps(n, indent=2))
                return
            print(f"{n['id']} · {n['title']} · {n['state']}{dag_node_labels(n)}"
                  + (f" · @{n['agent']}" if n.get("agent") else ""))
            for k, label in (("deps", "after"), ("spec", "spec change"), ("description", "what"), ("error", "error"), ("result", "result")):
                if n.get(k):
                    v = ", ".join(n[k]) if isinstance(n[k], list) else n[k]
                    print(f"{label}:\n{indent(v)}" if "\n" in str(v) else f"{label}: {v}")
            for h in (n.get("history") or [])[-10:]:
                print(f"  {stamp(h['ts'])} {h['by']}: {h['status']}" + (f" ({h['note']})" if h.get("note") else ""))
            return
        if args.summary and args.all:
            die("team dag show: choose --summary or --all")
        # Keep the existing JSON format for scripts unless they explicitly request a summary.
        summary = args.summary or (not args.all and not args.json and len(g["nodes"]) > GRAPH_SUMMARY_THRESHOLD)
        v = graph_view(g, full=not summary, summary=summary)
        if summary:
            v = dag_summary(v)
        print(json.dumps(v, indent=2) if args.json else dag_show_text(v))
        return
    if act == "next":
        me_ = os.environ.get("TEAM_AGENT") or getattr(args, "as_agent", None)
        agents = {a["name"] for a in all_agents()}
        creates_agents = autopilot_creates_agents(project_info())
        found = False
        for g in ([load_graph(gid)] if args.graph else all_graphs()):
            for n in g["nodes"].values():
                v = graph_node_view(g, n, agents, creates_agents)
                s = v["state"]
                mine = not me_ or n.get("agent") in ("", None, me_)
                if mine and (s == "ready" or (s == "running" and me_ and n.get("agent") == me_)):
                    found = True
                    who = f"  @{n['agent']}" if n.get("agent") else "  (nobody has it)"
                    print(f"{g['id']}/{n['id']:<24} {s:<8} {n['title'][:60]}{who}{dag_node_labels(v)}")
        if not found:
            print("nothing is ready" + (" for you" if me_ else "") + " right now")
        return
    if act in ("start", "pause"):
        graph_edit(gid, lambda g: g.update(autopilot=act == "start"))
        if act == "pause":
            print(f"autopilot of {gid} is off: running tasks finish, nothing new is briefed")
            dag_advance()
            return
        g = load_graph(gid)
        loose = [n["id"] for n in g["nodes"].values() if not n.get("agent") and n.get("status") == "pending"]
        after(f"autopilot of {gid} is on" + (f" (no agent named for: {', '.join(loose)}; set one with team dag set NODE --agent NAME)" if loose else ""))
        return
    if act == "reaccept":
        # Run harness acceptance again on reports waiting in review, for example after a parser fix or
        # a build that was accepted by hand: the same rules as at turn end, so nothing is waved through.
        if os.environ.get("TEAM_AGENT"):
            die("reaccept is a lead command. Ask the lead.")
        want = set(args.names or [])
        done_ = []

        def fn(g):
            if g.get("accept") != "harness":
                die(f"graph {gid} does not use --accept harness")
            for n in g["nodes"].values():
                if (want and n["id"] not in want) or n.get("status") != "review":
                    continue
                res = {}
                n["result"] = harness_expand_shas(n, n.get("result") or "")
                status, note = harness_accept(g, n, n["result"], res)
                if status == "review":
                    done_.append((n["id"], "still review", note))
                    continue
                n["status"] = status
                n["ended"] = n.get("ended") or time.time()
                node_log(n, status, f"re-accepted by the lead: {note}", by="lead")
                done_.append((n["id"], status, note + (f"; {res['blocked_build']} blocked" if res.get("blocked_build") else "")))
            missing = want - set(g["nodes"])
            if missing:
                die(f"no task {', '.join(sorted(missing))} in graph {gid}")
        graph_edit(gid, fn)
        for nid, status, note in done_:
            diagnostic("dag", "reaccepted report", graph=gid, task=nid, outcome=status, note=note)
            print(f"{nid}: {status} ({note})")
        if not done_:
            print("no task in review" + (" among those named" if want else ""))
        dag_advance(gid)
        return
    if act == "add":
        nid = one()
        # 19 Dec (lead): "team dag add ID 'long brief' --agent X" stored an empty description and briefed the agent with
        # only the id; the second word was dropped without a word. Extra words are refused, never ignored.
        if len(names) > 1:
            die(f"team dag add takes one task id; got {len(names)} words. Pass the brief with --desc TEXT or --file PATH.")
        desc = Path(args.file).read_text(encoding="utf-8-sig").strip() if args.file else (args.desc or "")
        if args.spec:
            open_change(args.spec)
        spawn = {k: getattr(args, k, None) for k in SPAWN_KEYS}

        def fn(g):
            if nid in g["nodes"]:
                die(f"graph {gid} already has a task {nid!r}")
            n = make_node(nid, args.title, desc, args.dep, args.agent, spawn, args.spec, args.retries or 0,
                          args.artifact, args.exclusive)
            node_log(n, "pending", "created")
            g["nodes"][nid] = n
            graph_check(g)
        if not graph_path(gid).exists():
            graph_create(gid)
        graph_edit(gid, fn)
        after(f"added {nid} to {gid}" + (f" (after {', '.join(args.dep)})" if args.dep else ""))
        return
    if act in ("link", "unlink"):
        if len(names) < 2:
            die(f"usage: team dag {act} FROM TO   (TO depends on FROM)")
        a, b = names[0], names[1]

        def fn(g):
            for x in (a, b):
                if x not in g["nodes"]:
                    die(f"no task {x!r} in graph {gid}")
            deps = g["nodes"][b].setdefault("deps", [])
            if act == "link" and a not in deps:
                deps.append(a)
            if act == "unlink" and a in deps:
                deps.remove(a)
            graph_check(g)
        graph_edit(gid, fn)
        after(f"{b} now {'depends on' if act == 'link' else 'no longer depends on'} {a}")
        return
    if act == "rm":
        nid = one()

        def fn(g):
            if nid not in g["nodes"]:
                die(f"no task {nid!r} in graph {gid}")
            if g["nodes"][nid].get("status") == "running":
                die(f"{nid} is running; stop its agent first (team stop {g['nodes'][nid].get('agent')})")
            del g["nodes"][nid]
            for n in g["nodes"].values():
                if nid in (n.get("deps") or []):
                    n["deps"].remove(nid)
        graph_edit(gid, fn)
        after(f"removed {nid} from {gid}")
        return
    if act == "set" and args.accept is not None:
        if os.environ.get("TEAM_AGENT"):
            die("changing graph acceptance is a lead command. Ask the lead.")
        if names or any(getattr(args, k) is not None for k in
                        ("title", "agent", "result", "spec", "desc", "retries", "status", "exclusive", "note")):
            die("usage: team dag set --accept harness|manual [-g GRAPH]")
        graph_edit(gid, lambda g: graph_accept_mode(g, args.accept))
        after(f"graph {gid} acceptance: {args.accept}")
        return
    if act in ("set", "done", "retry", "skip", "claim"):
        nid = one()
        if args.exclusive is not None and not isinstance(args.exclusive, bool):
            die(f"task {nid}: exclusive must be a boolean")
        status = {"done": "done", "retry": "pending", "skip": "skipped", "claim": "running"}.get(act, args.status)
        if status and status not in NODE_STATUS:
            die(f"a task's status is one of: {', '.join(NODE_STATUS)}")
        who = me(args) if act == "claim" else None
        if args.agent and not NAME_RE.match(args.agent):
            die("agent names are lowercase letters, digits and dashes")
        res = {}

        def fn(g):
            n = g["nodes"].get(nid) or die(f"no task {nid!r} in graph {gid} (team dag show{'' if gid == 'main' else ' -g ' + gid})")
            name = os.environ.get("TEAM_AGENT")
            blocked = n.get("status") == "blocked"
            resumes = name and blocked and status in ("running", "done")
            # gsa 16 Dec: builder-4 set mbr-managed-deposit-r2 blocked (a question) 70 s after the lead had skipped it;
            # answering the question then requeued it and the duplicate ran again. A closed task stays closed.
            if name and status and n.get("status") in ("done", "skipped"):
                die(f"{nid} is {n['status']}; the lead closed it. Stop work on it and tell the lead if you think that is wrong.")
            if name and (blocked or status == "blocked"):
                if n.get("agent") != name:
                    die(f"{nid} is assigned to another agent. Ask the lead.")
                if blocked and (args.agent is not None or status not in (None, "blocked", "running", "done")
                                or (resumes and not agent_set_block(n, name))):
                    die(f"only the lead can move {nid} from this block")
            if resumes and status == "done" and not (args.result or "").strip():
                die("finishing a blocked task requires a result")
            if g.get("accept") == "harness" and status == "done" and name:
                if n.get("agent") != name or (n.get("status") != "running" and not resumes):
                    die("an agent can submit a harness report only for its own running or self-blocked task")
                if not (args.result or "").strip():
                    die("submit your harness report with --result or in your final response")
                attach_graph_task(name, gid, n)
                if resumes:
                    n.update(status="running", ended=None)
                    node_log(n, "running", args.note or "resumed after a self-set block")
                n["harness_report"] = args.result
                res["submitted"] = True
                return
            if act == "claim":
                s = node_state(g, n)
                if s != "ready":
                    die(f"{nid} is {s}, not ready" + (f" (it waits for {', '.join(n.get('deps') or [])})" if s == "waiting" else ""))
                if n.get("agent") and n["agent"] != who:
                    die(f"{nid} belongs to {n['agent']}")
                n["agent"] = who
            for k in ("title", "agent", "result", "spec"):
                if getattr(args, k, None) is not None:
                    n[k] = getattr(args, k)
            if args.desc is not None:
                n["description"] = args.desc
            if args.retries is not None:
                n["retries"] = args.retries
            if act == "set" and args.exclusive is not None:
                if args.exclusive:
                    n["exclusive"] = True
                else:
                    n.pop("exclusive", None)
            if status and status != n.get("status"):
                n["status"] = status
                if status == "running":
                    if resumes:
                        attach_graph_task(name, gid, n)
                        n["ended"] = None
                    else:
                        n.update(started=time.time(), ended=None, attempts=n.get("attempts", 0) + 1)
                elif status == "pending":
                    n.update(started=None, ended=None)
                    n.pop("error", None)
                else:
                    n["ended"] = time.time()
                if status == "failed" and args.note:
                    n["error"] = args.note
                node_log(n, status, args.note or "")
            elif blocked and status == "blocked" and not name:
                node_log(n, "blocked", args.note or "")
            elif args.note:
                node_log(n, "note" if blocked else n.get("status") or "pending", args.note)
            res.update(state=node_state(g, n), title=n.get("title") or nid)
        graph_edit(gid, fn)
        if res.get("submitted"):
            print(f"{nid}: report recorded for validation when the turn ends")
            return
        if status:
            tell_lead("dag", graph=gid, node=nid, status=res["state"],
                      text=f"{res['title']}: {res['state']}" + (f" ({args.note})" if args.note else ""))
        after(f"{nid} is {res['state']}")
        return
    die(f"unknown: team dag {act} (new, add, link, unlink, rm, set, done, retry, skip, claim, show, list, next, start, pause)")


def cmd_status(args):
    """One screen for the lead: who is doing what, what waits on it, where the specs and graphs stand."""
    p = project_info()
    ags = all_agents()
    states, running, groups = {}, [], {}
    for a in ags:
        s, label = state_of(a, show_quiet=True)
        states[s] = states.get(s, 0) + 1
        if s == "running":
            running.append((a["name"], label))
            group = a.get("group") or ""
            groups[group] = groups.get(group, 0) + 1
    words = dict(running="working", starting="starting", waiting="waiting on you", pending="message pending",
                 failed="failed", stopped="stopped", idle="idle")
    print(f"{p.get('name', current_project())} · {p.get('root', '')}")
    print(f"Agents: {len(ags)}" + "".join(f" · {n} {words.get(s, s)}" for s, n in sorted(states.items(), key=lambda x: -x[1])))
    for name, label in running:
        print(f"  {name}: {label}")
    for group, cap in sorted((p.get("group_caps") or {}).items()):
        print(f"Group {group}: {groups.get(group, 0)}/{cap} running")
    for a in ags:
        for q, ev in sorted(open_questions(a["name"]).items()):
            print(f"  question {a['name']} {q}: {ev['text'][:110]}")
    o = specs_overview()
    if o["initialized"]:
        print("Specs: " + " · ".join(f"{label} {sum(1 for c in o['changes'] if c['stage'] == sid)}" for sid, label in STAGES)
              + f" · {len(o['specs'])} specs")
    for g in all_graphs():
        v = graph_view(g)
        c = v["counts"]
        print(f"Graph {v['id']}: {v['done']}/{v['total']} done · running {c.get('running', 0)} · ready {c.get('ready', 0)} · "
              f"review {c.get('review', 0)} · failed {c.get('failed', 0)} · autopilot {'on' if v['autopilot'] else 'off'}")
        for n in v["nodes"]:
            if n["state"] in ("review", "failed", "blocked"):
                print(f"  {n['state']}: {n['id']} {n['title'][:70]}" + (f"  @{n['agent']}" if n.get("agent") else ""))
    tot = {}
    for a in ags:
        for k, v in (a.get("usage") or {}).items():
            if isinstance(v, (int, float)):
                tot[k] = tot.get(k, 0) + v
    budget = int(p.get("token_budget") or 0)
    print(f"Tokens: {fmt_usage(tot)}" + (f" · ${tot['cost_usd']:.2f}" if tot.get("cost_usd") else "")
          + (f" · budget {budget:,}" if budget else ""))


# -------------------------------------------------------------- guardrails
# Three layers. Rules are words: the project's, a group's, one agent's; an agent is given all
# three, and given them again when they change. Limits are checked by the tool: where an agent
# may write, what it may not run, how many tokens and turns it gets; each backend enforces what
# it can, and every turn is checked afterwards against what really changed on disk. Policy is
# the owner's: how far the lead may go without asking; anything beyond becomes a request the
# owner approves or refuses.

SANDBOX_RANK = {s: i for i, s in enumerate(SANDBOXES)}
LIMIT_LISTS = ("allow_paths", "deny_paths", "deny_commands")


def group_rules_path(group):
    return PROJECTS / current_project() / "rules" / f"{group}.md"


def agent_rules_path(name):
    return agent_dir(name) / "rules.md"


def limits_text(a):
    """An agent's limits in words, for its prompt."""
    lim = a.get("limits") or {}
    out = []
    if lim.get("allow_paths"):
        out.append("- You may create, change or delete files only under: " + ", ".join(f"`{p}`" for p in lim["allow_paths"]))
    if lim.get("deny_paths"):
        out.append("- Never create, change or delete: " + ", ".join(f"`{p}`" for p in lim["deny_paths"]))
    if lim.get("deny_commands"):
        out.append("- Never run: " + ", ".join(f"`{c}`" for c in lim["deny_commands"]))
    if lim.get("token_budget"):
        out.append(f"- You have a budget of {int(lim['token_budget']):,} tokens in total. Spend it on the task, not on exploring.")
    if lim.get("max_turns"):
        out.append(f"- You get at most {int(lim['max_turns'])} turns.")
    if out:
        out.append("- After every turn the tool compares what changed on disk and what you ran with these limits. "
                   "A breach is reported to the lead and the owner"
                   + (", and a forbidden command ends your turn on the spot." if lim.get("on_breach") == "stop" else "."))
        out.append("- If a limit stops you from doing the task, do not work around it: say so and ask the lead.")
    return "\n".join(out)


def rules_text(a):
    """Everything an agent is told to keep to: the project's rules, its group's, its own, its limits."""
    # A direct agent gets rules/direct.md in place of the team's workflow rules (the team's when that file is missing).
    direct = for_agent(read_text(group_rules_path("direct")).strip(), a) if a.get("direct") else ""
    parts = [direct or read_text(rules_path()).strip()]
    grp = "" if direct else a.get("group") or ""
    extra = read_text(group_rules_path(grp)).strip() if NAME_RE.match(grp) else ""
    if extra:
        parts.append(f"## Rules for the group \"{grp}\"\n\n{extra}")
    own = read_text(agent_rules_path(a["name"])).strip()
    if own:
        parts.append(f"## Rules for you alone\n\n{own}")
    lim = limits_text(a)
    if lim:
        parts.append(f"## Your limits\n\n{lim}")
    return "\n\n".join(p for p in parts if p)


def rules_sig(a):
    import hashlib
    return hashlib.sha1(rules_text(a).encode("utf-8")).hexdigest()[:16]


def _limit_path(a, p):
    p = Path(p)
    try:
        return (p if p.is_absolute() else Path(a["cwd"]) / p).resolve()
    except OSError:
        return Path(a["cwd"]) / p


UNDEFINED_PATH_BREACH = "file path contains a literal 'undefined' segment"


def undefined_path(path):
    return any(part.casefold() == "undefined" for part in Path(path).parts)


def undefined_edit_paths(a, backend, ev):
    """Codex file edits can report a bad path before the end-of-turn disk check."""
    if backend != "codex" or ev.get("type") not in ("item.started", "item.updated", "item.completed"):
        return
    item = ev.get("item") or {}
    if item.get("type") != "file_change":
        return
    for change in item.get("changes") or []:
        path = change.get("path")
        if isinstance(path, str) and undefined_path(path):
            yield str(_limit_path(a, path))


def path_breach(a, path):
    """Why an agent must not have changed this file, or None."""
    if undefined_path(path):
        return UNDEFINED_PATH_BREACH
    lim = a.get("limits") or {}
    for d in lim.get("deny_paths") or []:
        if _inside(path, _limit_path(a, d)):
            return f"it must not change {d}"
    allow = lim.get("allow_paths") or []
    if allow and not any(_inside(path, _limit_path(a, p)) for p in allow):
        return "it may only change " + ", ".join(allow)
    return None


def command_breach(a, command):
    """Why an agent must not have run this command, or None."""
    command = str(command)
    c = " ".join(command.split()).lower()
    git_calls = None
    for d in (a.get("limits") or {}).get("deny_commands") or []:
        prefix = [shell_value(word).lower() for word in SHELL_WORD_RE.findall(d)]
        if len(prefix) >= 2 and shell_program(prefix[0]) in ("git", "git.exe") and prefix[1] == "push":
            if git_calls is None:
                git_calls = [git_arguments(words[1:]) for words in shell_command_words(command)
                             if shell_program(words[0]) in ("git", "git.exe")]
            blocked_args = prefix[1:]
            if any(args[:len(blocked_args)] == blocked_args for args in git_calls):
                return f"it must not run `{d}`"
            continue
        want = " ".join(d.split()).lower()
        # 19 Dec (gsa archaeology-5, read-portal-logic-inventory stopped twice): "git merge-base" is a read-only
        # question about history and contains the text "git merge", so a handoff that recorded a merge-base check was
        # stopped as a merge. Only that one read-only command is set aside; every other "git merge..." still matches.
        if want == "git merge" and "git merge-base" in c and want not in c.replace("git merge-base", ""):
            continue
        # A plain substring gate: `& 'C:\tools\SqlPackage.exe'` has no word boundary before the name, so the program
        # check in denied_outside_search must see it.
        if want and want in c:
            if denied_outside_search(command, want):
                return f"it must not run `{d}`"
    # Git hooks are never bypassed or redirected, for every agent (9 Dec: builder-heavy-1 committed with a
    # core.hooksPath override, skipping the commit-msg hook). A deny_commands entry cannot catch this one, because
    # the setting is followed by '=' and a value, so it is checked here.
    if "core.hookspath" in c and hooks_path_changed(command):
        return "it must not set or override core.hooksPath"
    if re.search(r"(^|\s)--no-verify(\s|$)", c) and re.search(r"\bgit\b", c) and denied_outside_search(command, "--no-verify"):
        return "it must not skip git hooks with --no-verify"
    if re.search(r"\bteam\b", command, re.I):
        import contextlib
        import io
        for argv in shell_team_calls(command):
            # Use the real CLI parser so project flags, aliases and subcommands agree with the guard.
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                try:
                    args = parse_cli(argv)
                except SystemExit:
                    continue
            refusal = agent_command_refusal(args, a.get("name"), current_project())
            if refusal:
                return refusal + ". Ask the lead."
    return None


SEARCH_PROGRAMS = ("rg", "grep", "egrep", "fgrep", "findstr", "select-string", "sls", "ag")


def hooks_path_changed(command):
    """True when a command sets or overrides core.hooksPath. Reading it is allowed: builders check that it is unset
    (`git config --get core.hooksPath`). Checked on the text, segment by segment, because heavily quoted pwsh -Command
    lines are not split reliably into words (9 Dec: archaeology-6's read was refused inside a long quoted command).
    Refused: `core.hooksPath=` (git -c), and `config ... core.hooksPath <value>` without a read flag."""
    c = " ".join(str(command).split()).lower()
    for m in re.finditer(r"core\.hookspath", c):
        after = c[m.end():]
        if re.match(r"\s*=", after):
            return True
        start = max(c.rfind(x, 0, m.start()) for x in (";", "|", "&", "(", "{"))
        seg = c[start + 1:m.start()]
        if not re.search(r"\bconfig\b", seg):
            continue          # a mention: a search pattern, a message, a file read
        if re.search(r"(^|\s)(--get|--get-all|--get-regexp|-l|--list|--unset|--unset-all|--show-origin\s+--get)(\s|$)", seg):
            continue
        value = re.match(r"\s*['\"]?([^\s;|&'\")}]+)", after)
        if value and not value.group(1).startswith("-"):
            return True
    return False


def denied_outside_search(command, want):
    """True when a denied command shows up anywhere except as a search pattern.

    A reviewer checking that code never calls sqlcmd ran `rg -n "http|...|sqlcmd"` and the turn was stopped
    (gsa, 5 Dec). Text inside the arguments of a plain text search is a pattern, not a command, so those segments
    are left out; shell wrappers (pwsh -Command, bash -c) are skipped because their scripts are checked segment by
    segment. Everything else keeps the whole-word check, so `sqlcmd ...`, `& sqlcmd`, `iex "sqlcmd ..."` and
    `python -c "...sqlcmd..."` are still refused. A search with --pre (rg runs that program) is not a plain search.
    """
    pattern = r"(^|[\s;&|(\"'`])" + re.escape(want) + r"($|[\s;&|)\"'`])"
    want_words = want.split()
    # gsa 10 Dec: `Write-Output "..."` text and quoted -match / -like patterns are data too, unless the text can reach a
    # shell (piped into one, or run by $(...) / backticks); then they are checked like everything else.
    text_is_data = not TEXT_REACHES_SHELL_RE.search(" ".join(str(command).split()).lower())
    for words in shell_command_words(command):
        if words[0] == CODE_BODY:
            # Code run by python, node, ruby, perl or Rscript: refused when it names the tool and starts a process.
            if want in words[1].lower() and PROCESS_START_RE.search(words[1]):
                return True
            continue
        low = [shell_value(w).lower() for w in words]
        # Command position, by program name: `& 'C:\tools\SqlPackage.exe' /a:Publish`, `. .\sqlpackage.ps1`.
        named = low[1:] if low[0] == "." and len(low) > 1 else low
        program = re.split(r"[/\\]", named[0])[-1]
        if [re.sub(r"\.(exe|cmd|bat|com|ps1)$", "", program)] + named[1:len(want_words)] == want_words or \
                [program] + named[1:len(want_words)] == want_words:
            return True
        exe = shell_program(words[0]).removesuffix(".exe")
        if exe in ("pwsh", "powershell", "cmd", "sh", "bash", "zsh") and any(
                w in ("-c", "-lc", "-command", "/c", "/k") for w in low[1:]):
            continue
        if (exe in SEARCH_PROGRAMS or (exe == "git" and "grep" in low[1:3])) and not any(
                w == "--pre" or w.startswith("--pre=") for w in low):
            continue
        if text_is_data:
            quoted = [w[:1] in ("'", '"') for w in words]
            words = [w for i, w in enumerate(words)
                     if not (quoted[i] and i > 0 and (exe in TEXT_PROGRAMS or PATTERN_OPERATOR_RE.fullmatch(low[i - 1])))]
        if re.search(pattern, " ".join(" ".join(words).split()).lower()):
            return True
    return False


# Programs whose quoted arguments are text to print, and PowerShell operators whose quoted right side is a pattern or
# a value: `Where-Object { $_ -match 'dacfx|sqlpackage' }` names sqlpackage without running it.
TEXT_PROGRAMS = ("echo", "printf", "write-output", "write-host")
PATTERN_OPERATOR_RE = re.compile(r"-[ci]?(?:not)?(?:match|like|contains|in)|-[ci]?(?:eq|ne|replace|split)")
TEXT_REACHES_SHELL_RE = re.compile(
    r"\|\s*&?\s*['\"]?(?:[^\s'\"|;&]*[/\\])?(?:sh|bash|zsh|dash|ksh|pwsh|powershell|cmd|iex|invoke-expression)"
    r"(?:\.exe)?(?![\w.-])|(?:\$\(|`)\s*(?:echo|printf|write-output|write-host)\b")
# Programs that read a here-string or heredoc body as a script: its commands are checked. Fed to anything else
# (`cat <<EOF > a.txt`) the body is data.
SCRIPT_READERS = ("pwsh", "powershell", "cmd", "sh", "bash", "zsh", "dash", "ksh", "iex", "invoke-expression",
                  "invoke-command", "icm")
# Interpreters that run a body as code (`@'...'@ | python -`, `node - <<EOF`). The code may name a denied tool because it
# edits files that mention it (gsa 10 Dec), so the body breaches only when it also starts a process.
CODE_READER_RE = re.compile(r"py|python(?:\d+(?:\.\d+)?)?|node|ruby|perl|rscript")
PROCESS_START_RE = re.compile(
    r"subprocess|os\.system|os\.popen|popen|os\.exec|os\.spawn|pty\.|child_process|execsync|spawnsync|exec\(|"
    r"system\(|`|io\.popen|%x[({\[]|qx[({\[/]|process\.start|processstartinfo|ctypes", re.I)
# shell_command_words yields a code body fed to an interpreter as [CODE_BODY, body].
CODE_BODY = "\0code-body"
# A PowerShell here-string: @' or @" at the end of a line, closed by '@ or "@ at the start of a later line.
HERE_STRING_RE = re.compile(r"""@(['"])[ \t]*\r?\n(.*?)\r?\n[ \t]*\1@""", re.S)
HEREDOC_RE = re.compile(r"""(?<!<)<<(?!<)-?[ \t]*(['"]?)([A-Za-z_][\w.-]*)\1""")


def block_reader(text):
    """How a here-string or heredoc fed to this text is read: "shell" (run as commands), "code" (run by an interpreter
    such as python) or None (data). Any interpreter counts, not only `python -`, so an unclear case is still checked."""
    programs = [shell_program(w).removesuffix(".exe") for w in SHELL_WORD_RE.findall(text)
                if not re.fullmatch(r"[;\n|&(){}]+", w)]
    if any(p in SCRIPT_READERS or "scriptblock" in p for p in programs):
        return "shell"
    if any(CODE_READER_RE.fullmatch(p) for p in programs):
        return "code"
    return None


def _block_consumer_start(text, at):
    return max(text.rfind(x, 0, at) for x in (";", "|", "&", "\n", '"', "'", "{")) + 1


def split_data_blocks(command):
    """Take PowerShell here-strings and heredoc bodies out of a command, because they are text handed to a program
    (gsa 10 Dec: `pwsh -Command "@'<python editing C# that mentions sqlpackage>'@ | python -"` stopped the turn).
    Returns the command without them, and the bodies a shell reads as a script (`@'...'@ | pwsh -`, `iex @'...'@`,
    `bash <<EOF`), which the caller checks as commands, and the bodies an interpreter runs (`@'...'@ | python -`,
    `python - <<EOF`), which are checked as code. An unclosed block is left in place, so its text is checked."""
    scripts, code = [], []
    found = {"shell": scripts, "code": code}

    def here_string(m):
        line_end = command.find("\n", m.end())
        consumer = command[_block_consumer_start(command, m.start()):m.start()] + \
            command[m.end():len(command) if line_end < 0 else line_end]
        reader = block_reader(consumer)
        if reader:
            found[reader].append(m.group(2))
        return "''"

    command = HERE_STRING_RE.sub(here_string, command)
    out, pos, at = [], 0, 0
    while True:
        m = HEREDOC_RE.search(command, at)
        nl = command.find("\n", m.end()) if m else -1
        if nl < 0:
            break
        at = m.end()
        end = re.compile(r"^[ \t]*" + re.escape(m.group(2)) + r"[ \t]*\r?$", re.M).search(command, nl + 1)
        if not end:
            continue          # `1 << shift` in code, or an unclosed heredoc: left in place
        consumer = command[_block_consumer_start(command, m.start()):m.start()] + command[m.end():nl]
        reader = block_reader(consumer)
        if reader:
            found[reader].append(command[nl + 1:end.start()])
        out.append(command[pos:nl + 1])
        pos = at = end.end()
    out.append(command[pos:])
    return "".join(out), scripts, code


# A double-quoted word is read with an unrolled loop, falling back to the plain span up to the next quote, so each
# position can match only one way. The old form let a backslash match two alternatives and backtracked exponentially
# on long backslash runs with an escaped quote and no closing quote. Python's re holds the GIL while it backtracks, so
# the turn watchdog never ran and archaeology-5's turn hung for hours (gsa, 6 Dec).
# Quoted and bare pieces with no space between them are one word, as in the shell: parity-6's
# `-Command "rg ... | Where-Object {"'$_ -match '"'proof'}"` was split into three words, so its script was not
# unwrapped and a search for the word Sqlcmd in it stopped the turn (gsa, 10 Dec). A bare piece is one character per
# step, so the repeated group cannot backtrack over a long run of letters.
# A quote that is never closed runs to the end of the text, as the shell reads it (gsa 10 Dec: a -Command script with a
# spliced, unclosed quote lost the quote, so `-match` and its pattern were split apart and the pattern was read as a
# command). Such a command does not parse, so nothing in it runs.
SHELL_PIECE = r'''"[^"\\]*(?:\\.[^"\\]*)*"|"[^"]*"|"[^"]*\Z|'(?:''|[^'])*'|'[^']*\Z|[^\s;|&(){}"']'''
SHELL_WORD_RE = re.compile(r"(?:" + SHELL_PIECE + r")+|[;\n|&(){}]+")
SHELL_PIECE_RE = re.compile(SHELL_PIECE + r"""|["']""")


def shell_command_words(command, depth=0):
    """Yield command arguments for shell segments and common shell wrappers. Here-string and heredoc bodies are left
    out unless a shell reads them; a body an interpreter runs is yielded as [CODE_BODY, body] (split_data_blocks)."""
    command, scripts, code = split_data_blocks(command)
    for script in scripts:
        yield from shell_command_words(script, depth + 1)
    for body in code:
        yield [CODE_BODY, body]
    words = []
    for token in SHELL_WORD_RE.findall(command) + [";"]:
        if re.fullmatch(r"[;\n|&(){}]+", token):
            if words:
                yield from unwrap_command_words(words, depth)
                words = []
        else:
            words.append(token)


def shell_value(word):
    """The word with its quotes removed, piece by piece (`"a"'b'c` is `abc`; an unclosed `"a` is `a`)."""
    return "".join(p[1:-1] if len(p) >= 2 and p[0] in "'\"" and p[-1] == p[0] else p[1:] if p[:1] in ("'", '"')
                   else p for p in SHELL_PIECE_RE.findall(word))


def shell_program(word):
    return re.split(r"[/\\]", shell_value(word))[-1].lower()


def unwrap_command_words(words, depth):
    if shell_program(words[0]) in ("exec", "command", "call"):
        words = words[1:]
    if words and shell_program(words[0]) in ("env", "env.exe"):
        words = words[1:]
        while words and words[0].startswith("-"):
            option = words.pop(0)
            if option in ("-u", "--unset") and words:
                words.pop(0)
    while words and re.match(r"^\w+=", words[0]):
        words = words[1:]
    if not words:
        return
    yield words
    exe, rest = shell_program(words[0]), words[1:]
    if depth < 4 and exe.removesuffix(".exe") in ("pwsh", "powershell", "cmd", "sh", "bash", "zsh"):
        for i, word in enumerate(rest):
            if word.lower() in ("-c", "-lc", "-command", "/c", "/k") and i + 1 < len(rest):
                script = rest[i + 1:]
                if len(script) == 1:
                    script = [shell_value(script[0])]
                yield from shell_command_words(" ".join(script), depth + 1)
                break


def git_arguments(words):
    args = [shell_value(word).lower() for word in words]
    while args:
        option = args[0]
        if option in ("-c", "--git-dir", "--work-tree", "--namespace", "--config-env"):
            args = args[2:]
        elif option in ("--no-pager", "--paginate", "-p", "--no-optional-locks", "--no-replace-objects",
                        "--bare", "--literal-pathspecs", "--glob-pathspecs", "--noglob-pathspecs",
                        "--icase-pathspecs", "--no-lazy-fetch", "--no-advice") or option.startswith(
                ("--git-dir=", "--work-tree=", "--namespace=", "--config-env=", "--exec-path=", "--super-prefix=")):
            args = args[1:]
        else:
            break
    return args


def shell_team_calls(command):
    for words in shell_command_words(command):
        exe, rest = shell_program(words[0]), words[1:]
        if re.fullmatch(r"(?:py|python(?:\d+(?:\.\d+)?)?)(?:\.exe)?", exe):
            while rest and rest[0].startswith("-"):
                option = rest.pop(0)
                if option in ("-c", "-m"):
                    break
                if option in ("-W", "-X") and rest:
                    rest.pop(0)
            else:
                if rest and shell_program(rest[0]) == "team.py":
                    yield [shell_value(w) for w in rest[1:]]
        elif exe in ("team", "team.cmd", "team.py"):
            yield [shell_value(w) for w in rest]


def event_commands(backend, ev):
    """The shell commands one raw event of a turn starts."""
    if backend == "codex":
        it = ev.get("item") or {}
        return [it.get("command") or ""] if ev.get("type") == "item.started" and it.get("type") == "command_execution" else []
    if backend == "antigravity":
        su = ev.get("step_update") or {}
        if su.get("step_type") == "tool" and su.get("state") == "ACTIVE" and su.get("tool_name") == "run_command":
            return [((su.get("tool_info") or {}).get("parameters") or {}).get("CommandLine") or ""]
        return []
    if ev.get("type") == "assistant":
        return [(b.get("input") or {}).get("command") or "" for b in (ev.get("message") or {}).get("content") or []
                if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "Bash"]
    return []


def _git(cwd, *argv):
    try:
        r = subprocess.run(["git", "-C", str(cwd), *argv], capture_output=True, timeout=40, creationflags=NO_WINDOW)
        return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def dirty_files(cwd):
    """{absolute path: status} of what git sees as changed or new in a folder's repository, or None outside one."""
    top = _git(cwd, "rev-parse", "--show-toplevel")
    raw = _git(cwd, "status", "--porcelain", "-z", "-uall") if top else None
    if raw is None:
        return None
    out, bits, i = {}, raw.split("\0"), 0
    while i < len(bits):
        e = bits[i]
        i += 1
        if len(e) < 4:
            continue
        code, rel = e[:2], e[3:]
        if code[0] in "RC":          # a rename or copy: the next field is the old name
            if i < len(bits) and "D" not in code:
                out[str((Path(top.strip()) / bits[i]).resolve())] = "D "
            i += 1
        out[str((Path(top.strip()) / rel).resolve())] = code
    return out


def changed_files(cwd, since, before):
    """Files in an agent's folder that a turn changed: in a git repository, what became dirty or was
    touched since the turn began; elsewhere, files written since then."""
    now = dirty_files(cwd)
    out = []
    if now is not None:
        for p, code in now.items():
            if "D" in code:
                if "D" not in (before or {}).get(p, ""):
                    out.append(p)
                continue
            try:
                if os.stat(p).st_mtime >= since - 1 or p not in (before or {}):
                    out.append(p)
            except OSError:
                pass
        for p in before or {}:       # a new file that was never committed leaves no trace when it is deleted
            if p not in now and not os.path.exists(p):
                out.append(p)
        return sorted(out)
    seen = 0
    for root, dirs, files in os.walk(cwd):
        dirs[:] = [d for d in dirs if d not in ART_SKIP and d != ".venv"]
        for f in files:
            seen += 1
            if seen > 30000:
                return sorted(out)
            p = os.path.join(root, f)
            try:
                if os.stat(p).st_mtime >= since - 1:
                    out.append(str(Path(p).resolve()))
            except OSError:
                pass
    return sorted(out)


def turn_breaches(a, changed):
    """The limits a turn broke by what it changed on disk."""
    own = agent_dir(a["name"])
    out = []
    for p in changed:
        if _inside(p, own) and not undefined_path(p):
            continue
        why = path_breach(a, p)
        if why:
            out.append(dict(kind="path", what=p, why=why))
    return out


def policy():
    """How far the lead may go without asking the owner. Empty: no ceiling."""
    return read_json(PROJECTS / current_project() / "policy.json", {}) or {}


def policy_refusal(sandbox=None, network=False, model=None, new_agent=False, direct=False):
    """What the owner's policy does not allow in this, or None. The owner is not bound by it.
    A direct agent neither counts toward the number of agents nor is held back by it (owner, 23 Dec)."""
    if acting_as() == "owner":
        return None
    p = policy()
    cap = p.get("max_sandbox")
    if sandbox and cap in SANDBOX_RANK and SANDBOX_RANK.get(sandbox, 0) > SANDBOX_RANK[cap]:
        return f"the permissions `{sandbox}` (the owner allows up to `{cap}`)"
    if network and p.get("network") is False:
        return "network access"
    if model and p.get("models"):
        import fnmatch
        if not any(fnmatch.fnmatch(model, m) for m in p["models"]):
            return f"the model `{model}` (the owner allows: {', '.join(p['models'])})"
    if new_agent and not direct and p.get("max_agents") and len(team_agents()) >= int(p["max_agents"]):
        return f"more than {p['max_agents']} agents"
    return None


def requests_dir():
    return PROJECTS / current_project() / "requests"


def all_requests():
    d = requests_dir()
    out = [read_json(f) for f in d.glob("R*.json")] if d.is_dir() else []
    return sorted((r for r in out if r), key=lambda r: r.get("ts") or 0)


def file_request(why, summary, action):
    """Something the lead asked for that the policy does not allow: kept for the owner to decide."""
    d = requests_dir()
    d.mkdir(parents=True, exist_ok=True)
    with locked(d / "index"):
        rid = f"R{len(list(d.glob('R*.json'))) + 1}"
        req = dict(id=rid, why=why, summary=summary, action=action, by=actor(), ts=time.time(), status="pending")
        atomic_write(d / f"{rid}.json", json.dumps(req, indent=2))
    emit_owner("request", id=rid, status="pending", text=f"{summary}. The policy does not allow {why}.")
    return rid


def refuse_or_ask(why, summary, action):
    rid = file_request(why, summary, action)
    die(f"the owner's policy does not allow {why}. It is filed as request {rid}: the owner can approve or refuse it "
        f"on the dashboard, and you are told which. Do not work around it.")


def decide_request(rid, approve, note=""):
    """The owner's decision on a request. Approved: what was asked for is carried out now."""
    global ACTING
    path = requests_dir() / f"{(rid or '').upper()}.json"
    req = read_json(path)
    if not req:
        die(f"no request {rid!r} (see: team requests)")
    if req.get("status") != "pending":
        die(f"{req['id']} was already {req['status']}")
    done = ""
    if approve:
        act, was = req.get("action") or {}, acting_as()
        set_actor("owner")             # the owner's word: the policy does not bind it
        try:
            if act.get("do") == "spawn":
                create_agent(act["name"], act["text"], context=act.get("context"), images=act.get("images"),
                             artifacts=act.get("artifacts"), node=act.get("node"), **(act.get("options") or {}))
                done = f"{act['name']} is started"
            elif act.get("do") == "set":
                a = load_agent(act["name"])
                a.update(act.get("changes") or {})
                save_agent(a)
                done = f"{act['name']} is changed: " + ", ".join(f"{k} {v}" for k, v in (act.get("changes") or {}).items())
        finally:
            set_actor(was)
    req.update(status="approved" if approve else "refused", decided=time.time(), note=note or "", done=done)
    atomic_write(path, json.dumps(req, indent=2))
    emit_owner("request", id=req["id"], status=req["status"],
               text=f"The owner {req['status']} {req['id']} ({req['summary']})" + (f": {note}" if note else "")
               + (f". {done}." if done else ""))
    return req


def set_limits(a, add=None, clear=False, **values):
    """Change an agent's limits in place. Lists are added to; numbers and on_breach are replaced."""
    lim = {} if clear else dict(a.get("limits") or {})
    for k in LIMIT_LISTS:
        new = [str(x).strip() for x in (add or {}).get(k) or [] if str(x).strip()]
        if new:
            lim[k] = list(dict.fromkeys(list(lim.get(k) or []) + new))
    for k in ("token_budget", "max_turns"):
        if values.get(k) is not None:
            if int(values[k]) > 0:
                lim[k] = int(values[k])
            else:
                lim.pop(k, None)
    if values.get("on_breach") in ("flag", "stop"):
        lim["on_breach"] = values["on_breach"]
    a["limits"] = {k: v for k, v in lim.items() if v}
    if not a["limits"]:
        a.pop("limits")
    return a


def add_rule(name=None, group=None, text="", replace=False):
    """Add a line to (or replace) an agent's or a group's rules. Returns the file."""
    if group:
        if not NAME_RE.match(group):
            die("group names are lowercase letters, digits and dashes")
        path = group_rules_path(group)
    else:
        load_agent(name)
        path = agent_rules_path(name)
    old = "" if replace else read_text(path).rstrip()
    text = text.strip()
    line = text if replace or "\n" in text or text.startswith(("-", "#")) else f"- {text}"
    atomic_write(path, (old + "\n" if old else "") + line + "\n")
    return path


def cmd_rules(args):
    """Show or change the rules of one agent or one group. The project's own are in RULES.md."""
    who = args.name
    if not who and not args.group:
        die("usage: team rules NAME | --group G  [--add TEXT | --file F | --clear]   (project rules: team project rules)")
    text = None
    if args.file:
        text = Path(args.file).read_text(encoding="utf-8-sig")
    elif args.add:
        text = args.add
    if args.clear:
        path = group_rules_path(args.group) if args.group else agent_rules_path(who)
        path.unlink(missing_ok=True)
        print(f"cleared: {path}")
    elif text is not None:
        path = add_rule(who, args.group, text, replace=bool(args.file))
        tell_lead("guard", text=f"{actor()} changed the rules of " + (f"the group {args.group}" if args.group else who) + f": {text.strip()[:300]}")
        print(f"saved: {path}\nEach agent it concerns is given the new rules with its next message.")
    if args.group:
        print(f"# Rules for the group {args.group}\n\n" + (read_text(group_rules_path(args.group)).strip() or "(none)"))
    else:
        print(rules_text(load_agent(who)))


def cmd_limit(args):
    """Show or change what the tool holds one agent to."""
    a = load_agent(args.name)
    change = args.clear or any(getattr(args, k) for k in ("allow_path", "deny_path", "deny_command", "on_breach")) \
        or args.token_budget is not None or args.max_turns is not None
    if change:
        set_limits(a, add=dict(allow_paths=args.allow_path, deny_paths=args.deny_path, deny_commands=args.deny_command),
                   clear=args.clear, token_budget=args.token_budget, max_turns=args.max_turns, on_breach=args.on_breach)
        save_agent(a)
        tell_lead("guard", text=f"{actor()} changed the limits of {args.name}")
    print(json.dumps(a.get("limits") or {}, indent=2))
    if change:
        print("The agent is told with its next message. Paths and commands are enforced by its CLI where it can "
              "(Antigravity and Claude Code); on every backend each turn is checked afterwards.")


def cmd_policy(args):
    """The owner's ceiling on what the lead may grant. Only the owner changes it."""
    p = policy()
    change = any(v is not None for v in (args.max_sandbox, args.network, args.max_agents, args.models))
    if change:
        if not args.owner or os.environ.get("TEAM_AGENT"):
            die("the policy is the owner's. The owner sets it on the dashboard, or tells you the exact values and "
                "you pass them with --owner. Never change it on your own.")
        if args.max_sandbox:
            p["max_sandbox"] = args.max_sandbox
        if args.network:
            p["network"] = args.network == "on"
        if args.max_agents is not None:
            p["max_agents"] = args.max_agents or None
        if args.models is not None:
            p["models"] = [m.strip() for m in args.models.split(",") if m.strip()] or None
        p = {k: v for k, v in p.items() if v is not None}
        atomic_write(PROJECTS / current_project() / "policy.json", json.dumps(p, indent=2))
        emit_owner("owner_did", text="The policy was changed (--owner): " + json.dumps(p))
    print(json.dumps(p, indent=2) if p else "no policy: the lead may grant any permissions, any model, any number of agents")


def cmd_requests(args):
    """Requests waiting for the owner, and the owner's decisions."""
    act = args.action
    if act in ("approve", "deny"):
        if not args.owner or os.environ.get("TEAM_AGENT"):
            die("only the owner decides a request: on the dashboard, or by telling you to pass --owner")
        r = decide_request(args.id, act == "approve", args.note or "")
        print(f"{r['id']} {r['status']}" + (f": {r['done']}" if r.get("done") else ""))
        return
    rs = all_requests()
    if not rs:
        print("no requests")
    for r in rs[-30:]:
        print(f"{r['id']:<4} {r['status']:<9} {stamp(r['ts'])}  {r['summary']}  (not allowed: {r['why']})"
              + (f"  [{r['note']}]" if r.get("note") else ""))


# --------------------------------------------------------------- artifacts
# An artifact is a folder of files the lead hands to agents as reference: a design board with its
# notes, a prototype page, a document. A Claude artifact is saved to disk by the lead first (its
# Artifact tool reads it into a folder), then added here. The project keeps one copy; agents get
# the path, the text found in it, and a rendered picture of the page when a browser is installed.

ART_SKIP = {".git", "node_modules", "__pycache__", ".next", "dist"}
ART_MAX_FILES, ART_MAX_BYTES, ART_DIGEST = 600, 80 * 1024 * 1024, 14000
NOTE_KEYS = re.compile(r"note|text|title|label|comment|descr|caption|heading|content|body|name|copy|annotation", re.I)


def artifacts_dir():
    return PROJECTS / current_project() / "artifacts"


def all_artifacts():
    d = artifacts_dir()
    out = [read_json(x / "artifact.json") for x in sorted(d.iterdir())] if d.is_dir() else []
    return [a for a in out if a]


def load_artifact(aid):
    a = read_json(artifacts_dir() / aid / "artifact.json") if NAME_RE.match(aid or "") else None
    if not a:
        die(f"no artifact {aid!r} in project {current_project()} (see: team artifact list)")
    return a


def html_text(html):
    """(title, visible text, JSON blocks) of an HTML page, without running it."""
    from html.parser import HTMLParser

    class P(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.out, self.skip, self.title, self.in_title, self.json, self.in_json = [], 0, "", False, [], False

        def handle_starttag(self, tag, attrs):
            at = dict(attrs)
            if tag == "script" and "json" in (at.get("type") or ""):
                self.in_json = True
                self.json.append("")
            if tag in ("script", "style", "noscript", "template"):
                self.skip += 1
            elif tag == "title":
                self.in_title = True
            elif tag == "img" and at.get("alt"):
                self.out.append(f"[image: {at['alt']}]")
            elif tag in ("p", "div", "section", "article", "li", "tr", "br", "h1", "h2", "h3", "h4", "h5", "h6", "header", "footer"):
                self.out.append("\n" + ("#" * int(tag[1]) + " " if tag[0] == "h" and tag[1:].isdigit() else ""))

        def handle_endtag(self, tag):
            if tag in ("script", "style", "noscript", "template"):
                self.skip = max(0, self.skip - 1)
                self.in_json = False
            elif tag == "title":
                self.in_title = False

        def handle_data(self, data):
            if self.in_json:
                self.json[-1] += data
            elif self.in_title:
                self.title += data
            elif not self.skip and data.strip():
                self.out.append(data.strip() + " ")
    p = P()
    try:
        p.feed(html)
    except Exception:
        pass
    text = re.sub(r"[ \t]+\n", "\n", re.sub(r"\n{3,}", "\n\n", "".join(p.out))).strip()
    return p.title.strip(), text, p.json


def json_notes(obj, out, depth=0):
    """The words people wrote in a data file: titles, notes, labels, comments, in the order found."""
    if depth > 12 or len(out) > 400:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str):
                s = v.strip()
                if NOTE_KEYS.search(str(k)) and 1 < len(s) < 4000 and not s.startswith(("data:", "http", "#", "{")):
                    out.append(f"{k}: {s}")
            else:
                json_notes(v, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            json_notes(v, out, depth + 1)


def artifact_digest(files_dir, entry):
    """What is written in an artifact, as plain text an agent can read before it opens the files."""
    parts, title = [], ""
    names = sorted(p for p in files_dir.rglob("*") if p.is_file())
    names.sort(key=lambda p: (p.name != entry, p.suffix.lower() not in (".html", ".htm", ".md"), str(p)))
    for f in names:
        ext, rel = f.suffix.lower(), f.relative_to(files_dir).as_posix()
        if ext not in (".html", ".htm", ".md", ".txt", ".json") or f.stat().st_size > 4 * 1024 * 1024:
            continue
        raw = read_text(f)
        body = ""
        if ext in (".html", ".htm"):
            t, body, blocks = html_text(raw)
            title = title or t
            notes = []
            for b in blocks:
                try:
                    json_notes(json.loads(b), notes)
                except (json.JSONDecodeError, RecursionError):
                    pass
            body = (body + ("\n\nFrom the page's data:\n" + "\n".join(notes) if notes else "")).strip()
            if len(body) < 160:
                body += "\n(Most of this page is drawn by its script: read the source, and look at the picture.)"
        elif ext == ".json":
            notes = []
            try:
                json_notes(json.loads(raw), notes)
            except (json.JSONDecodeError, RecursionError):
                pass
            body = "\n".join(notes)
        else:
            body = raw.strip()
        if body.strip():
            parts.append(f"--- {rel}\n{body.strip()}")
        if sum(len(x) for x in parts) > ART_DIGEST:
            break
    text = "\n\n".join(parts)
    if len(text) > ART_DIGEST:
        text = text[:ART_DIGEST] + "\n… (cut here; the files have the rest)"
    return title, text


def find_browser():
    """A Chromium-based browser that can draw a page to a picture without a window, or None."""
    exe = os.environ.get("TEAM_BROWSER")
    if exe:
        return exe if Path(exe).is_file() else shutil.which(exe)
    for name in ("chrome", "google-chrome", "chromium", "chromium-browser", "msedge", "microsoft-edge"):
        if shutil.which(name):
            return shutil.which(name)
    roots = [os.environ.get(k) for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
    places = [Path(r) / sub for r in roots if r for sub in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe")]
    places += [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
               Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
               Path("/Applications/Chromium.app/Contents/MacOS/Chromium")]
    return next((str(p) for p in places if p.is_file()), None)


def render_page(html, png, width=1440, height=2200):
    """Draw an HTML file to a PNG with a headless browser. Best effort: False if it cannot."""
    exe = None if os.environ.get("TEAM_NO_RENDER") else find_browser()
    if not exe:
        return False
    import tempfile
    prof = tempfile.mkdtemp(prefix="team-render-")
    try:
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                        "--no-default-browser-check", "--disable-extensions", f"--user-data-dir={prof}",
                        f"--window-size={width},{height}", "--virtual-time-budget=5000",
                        f"--screenshot={png}", html.resolve().as_uri()],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=60, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        pass
    finally:
        shutil.rmtree(prof, ignore_errors=True)
    try:
        return png.stat().st_size > 0
    except OSError:
        return False


def artifact_add(src, name=None, title=None, note=None):
    """Copy a file or a folder into the project's artifacts and describe it. Returns its record."""
    if re.match(r"^https?://", str(src)):
        die("an artifact is added from files on disk. For a Claude artifact, read it with your Artifact tool "
            "first (it saves the page and its files into a folder), then pass that folder: team artifact add FOLDER")
    src = Path(src).resolve()
    if not src.exists():
        die(f"no such file or folder: {src}")
    aid = re.sub(r"[^a-z0-9]+", "-", (name or (src.stem if src.is_file() else src.name)).lower()).strip("-")[:31] or "artifact"
    if not NAME_RE.match(aid):
        die(f"artifact names are lowercase letters, digits and dashes, not {name!r}")
    dest = artifacts_dir() / aid
    old = read_json(dest / "artifact.json") or {}
    files = dest / "files"
    shutil.rmtree(files, ignore_errors=True)
    files.mkdir(parents=True, exist_ok=True)
    count = size = 0
    if src.is_file():
        shutil.copy2(src, files / src.name)
        count, size = 1, src.stat().st_size
    else:
        for root, dirs, names in os.walk(src):
            dirs[:] = [d for d in dirs if d not in ART_SKIP]
            for n in names:
                p = Path(root) / n
                try:
                    s = p.stat().st_size
                except OSError:
                    continue
                if count >= ART_MAX_FILES or size + s > ART_MAX_BYTES:
                    die(f"{src} is too big for an artifact (more than {ART_MAX_FILES} files or {ART_MAX_BYTES >> 20} MB): pass the folder that holds just the design")
                out = files / p.relative_to(src)
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, out)
                count, size = count + 1, size + s
    listed = sorted(p.relative_to(files).as_posix() for p in files.rglob("*") if p.is_file())
    if not listed:
        die(f"{src} holds no files")
    pages = [f for f in listed if f.lower().endswith((".html", ".htm"))]
    entry = next((f for f in pages if f.lower() in ("index.html", "index.htm")), None) or (pages[0] if pages else listed[0])
    found_title, text = artifact_digest(files, Path(entry).name)
    preview = dest / "preview.png"
    preview.unlink(missing_ok=True)
    drawn = bool(pages) and render_page(files / entry, preview)
    art = dict(id=aid, title=title or found_title or aid.replace("-", " ").capitalize(), note=note or old.get("note") or "",
               source=str(src), added=time.time(), version=int(old.get("version") or 0) + 1, by=actor(),
               path=str(files), entry=entry, files=listed[:200], count=count, bytes=size, text=text,
               preview=str(preview) if drawn else "",
               images=[str(files / f) for f in listed if f.lower().endswith(IMAGE_EXT)][:6])
    atomic_write(dest / "artifact.json", json.dumps(art, indent=2))
    return art


def gather_artifacts(specs):
    """--artifact values as artifact ids: a known id stays, a path is added to the project first."""
    out = []
    for s in specs or []:
        s = str(s)
        if NAME_RE.match(s) and (artifacts_dir() / s / "artifact.json").exists():
            out.append(s)
        else:
            out.append(artifact_add(s)["id"])
    return list(dict.fromkeys(out))


def artifact_block(art, backend="codex"):
    """What an agent is told about an artifact handed over with a message."""
    files = art.get("files") or []
    more = f", and {art['count'] - 12} more" if art.get("count", 0) > 12 else ""
    lines = [f"### Artifact: {art.get('title') or art['id']} (`{art['id']}`)", "",
             f"Folder: {art['path']}",
             f"Open first: {art.get('entry')}",
             "Files: " + ", ".join(files[:12]) + more]
    if art.get("preview"):
        lines.append("Picture of the page as a browser draws it (the top 2200 pixels at 1440 wide): " + art["preview"]
                     + (" (attached)" if backend == "codex" else " (open it with your file-reading tool)"))
    if art.get("note"):
        lines += ["", "Note from the lead: " + art["note"]]
    lines += ["", "This folder is reference material and is shared with the team: read it, do not change it. "
              "Copy what you need (markup, styles, images, exact text and colours) into your working directory."]
    if art.get("text"):
        lines += ["", "What is written in it:", "", art["text"]]
    return "\n".join(lines)


def cmd_artifact(args):
    act, names = args.action, list(args.names or [])
    if act == "add":
        if not names:
            die("usage: team artifact add FILE_OR_FOLDER [--name ID] [--title T] [--note TEXT]")
        a = artifact_add(names[0], name=args.name, title=args.title, note=args.note)
        print(f"artifact {a['id']} (version {a['version']}): {a['title']}\n  {a['count']} file(s), opens with {a['entry']}\n  folder: {a['path']}")
        print("  picture: " + (a["preview"] or "not drawn (no Chrome, Chromium or Edge found; set TEAM_BROWSER)"))
        print(f"Hand it to an agent with: team send NAME --artifact {a['id']} \"what to build from it\"")
        return
    if act == "list":
        arts = all_artifacts()
        if args.json:
            print(json.dumps([{k: v for k, v in a.items() if k != "text"} for a in arts], indent=2))
        elif not arts:
            print("no artifacts yet (team artifact add FILE_OR_FOLDER)")
        for a in arts if not args.json else []:
            print(f"{a['id']:<28} {a['count']:>4} file(s)  v{a['version']}  {a['title'][:60]}")
        return
    if act == "show":
        a = load_artifact(names[0] if names else "")
        print(json.dumps(a, indent=2) if args.json else artifact_block(a, "claude"))
        return
    if act == "rm":
        a = load_artifact(names[0] if names else "")
        shutil.rmtree(artifacts_dir() / a["id"], ignore_errors=True)
        print(f"removed artifact {a['id']}")
        return
    die(f"unknown: team artifact {act} (add, list, show, rm)")


# ------------------------------------------------------------ the owner acts
# The dashboard's controls. Whatever the owner does there goes to the lead's inbox, so `team wait`
# wakes the lead, and it wakes the agent it concerns: an answer or a message resumes that agent,
# giving a change to an agent briefs it, sending a task back briefs its agent again.

def emit_owner(kind, **data):
    """An event from the owner (the dashboard) for the lead."""
    d = PROJECTS / current_project() / "owner" / "out"
    d.mkdir(parents=True, exist_ok=True)
    ev = dict(kind=kind, agent="owner", project=current_project(), ts=time.time(), **data)
    atomic_write(d / f"{time.time_ns()}-{kind}.json", json.dumps(ev, indent=2))
    return ev


def wake_agent(name, text):
    """A message from the owner for one agent; it is resumed if idle. False if there is no such agent."""
    if not name or not (agent_dir(name) / "agent.json").exists():
        return False
    enqueue(name, text, sender="owner")
    start_runner(name)
    return True


def owner_act(action, a):
    """Carry out one thing the owner did on the dashboard. Returns (what happened, failed)."""
    s = lambda k: str(a.get(k) or "").strip()
    woke = []

    def agent(k="agent"):
        name = s(k)
        if not NAME_RE.match(name) or not (agent_dir(name) / "agent.json").exists():
            die(f"no agent named {name!r}")
        return name

    def need(*keys):
        missing = [k for k in keys if not s(k)]
        if missing:
            die("missing: " + ", ".join(missing))

    def run(fn, **kw):
        text, bad = mcp_run(fn, _ns(**kw))
        if bad:
            raise Fail(text)
        return text

    def done(text):
        return text + (f"\nWoke: {', '.join(dict.fromkeys(woke))}" if woke else ""), False

    def briefed(ids):
        """The agents behind the tasks that were just briefed."""
        nodes = (read_json(graph_path(g)) or {}).get("nodes") or {}
        return [(nodes.get(i) or {}).get("agent") or i for i in ids]

    g = s("graph") or "main"
    if action == "answer":
        need("qid", "text")
        name = agent()
        text = run(cmd_answer, name=name, qid=s("qid"), raw=s("text"))
        woke.append(name)
        emit_owner("owner_did", text=f"The owner answered {name}'s {s('qid').upper()}: {s('text')[:600]}")
        return done(text)
    if action == "send":
        need("text")
        name = agent()
        wake_agent(name, s("text"))
        woke.append(name)
        emit_owner("owner_did", text=f"The owner wrote to {name}: {s('text')[:600]}")
        return done(f"sent to {name}")
    if action == "stop":
        name = agent()
        text = run(cmd_stop, name=name)
        emit_owner("owner_did", text=f"The owner stopped {name}'s turn")
        return done(text)
    if action == "note":
        need("text")
        emit_owner("owner_note", text=s("text"))
        return done("The lead has it: it is in its inbox, and `team wait` hands it over.")
    if action == "spawn":
        need("name", "brief")
        if (s("sandbox") or "workspace-write") not in ("read-only", "workspace-write"):
            die("the dashboard starts read-only and workspace-write agents; wider permissions are the lead's to give")
        text = run(cmd_spawn, name=s("name"), raw=s("brief"), backend=s("backend") or "codex", role=s("role") or None,
                   model=s("model") or None, effort=s("effort") or None, sandbox=s("sandbox") or "workspace-write",
                   group=s("group") or None, worktree="" if a.get("worktree") else None)
        woke.append(s("name"))
        emit_owner("owner_did", text=f"The owner started the agent {s('name')} ({s('backend') or 'codex'}): {s('brief')[:400]}")
        return done(text)
    if action == "spec_stage":
        need("change", "stage")
        cid, stage, note = s("change"), s("stage"), s("note")
        owner = read_change(open_change(cid))["assignee"]
        text = run(cmd_spec, action="stage", names=[cid, stage], note=note or None)       # tells the lead
        if stage == "in_progress" and wake_agent(owner, (
                f"The owner moved the OpenSpec change `{cid}` to In progress" + (f", with this note: {note}" if note else "")
                + f". Read it (`team spec show {cid}`) and work on its open tasks; tick each one as you finish it.")):
            woke.append(owner)
        return done(text)
    if action == "spec_assign":
        need("change")
        cid, who = s("change"), s("agent") or "-"
        text = run(cmd_spec, action="assign", names=[cid, who], note=s("note") or None)
        emit_owner("spec", change=cid, stage=read_change(open_change(cid))["stage"],
                   text=f"The owner gave {cid} to {who}" if who != "-" else f"The owner took {cid} off its agent")
        if wake_agent(who if who != "-" else "", (
                f"The owner gave you the OpenSpec change `{cid}`" + (f", with this note: {s('note')}" if s("note") else "")
                + f". Read it first (`team spec show {cid}`), then work through its tasks and tick each one as you "
                f"finish it (`team spec task {cid} TASK_ID`). End your turn with your report.")):
            woke.append(who)
        return done(text)
    if action == "spec_task":
        need("change", "task")
        return done(run(cmd_spec, action="task", names=[s("change"), s("task")], undo=a.get("done") is False))
    if action in ("dag_done", "dag_skip", "dag_retry"):
        need("node")
        nid, note = s("node"), s("note")
        text = run(cmd_dag, action=action[4:], graph=g, names=[nid], note=note or None)   # tells the lead; autopilot goes on
        if action == "dag_retry":           # sent back: its agent is briefed again now, autopilot or not
            woke.extend(briefed(dag_advance(g, only=nid)))
        woke.extend(briefed(x for x in re.findall(r"autopilot briefed: (.*)", text) for x in x.split(", ")))
        return done(re.sub(r"\nautopilot briefed: .*", "", text))
    if action == "dag_brief":
        need("node")
        started = dag_advance(g, only=s("node"))
        if not started:
            die(f"{s('node')} cannot start: it needs to be ready (what it waits for is done) and to name an agent")
        woke.extend(briefed(started))
        emit_owner("dag", graph=g, node=s("node"), status="running", text=f"The owner started the task {s('node')}")
        return done(f"{s('node')} is briefed")
    if action == "dag_agent":
        need("node", "agent")
        text = run(cmd_dag, action="set", graph=g, names=[s("node")], agent=s("agent"))
        emit_owner("owner_did", text=f"The owner gave the task {s('node')} of the graph {g} to {s('agent')}")
        return done(text)
    if action == "dag_autopilot":
        text = run(cmd_dag, action="start" if a.get("on") else "pause", graph=g)
        emit_owner("owner_did", text=f"The owner turned the autopilot of {g} {'on' if a.get('on') else 'off'}")
        woke.extend(briefed(x for x in re.findall(r"autopilot briefed: (.*)", text) for x in x.split(", ")))
        return done(re.sub(r"\nautopilot briefed: .*", "", text))
    if action == "rule_add":
        need("text")
        who = s("group") or agent()
        add_rule(None if s("group") else who, s("group") or None, s("text"))
        emit_owner("guard", text=f"The owner added a rule for {'the group ' if s('group') else ''}{who}: {s('text')[:400]}")
        return done("Saved. It is handed over with the next message each agent gets.")
    if action == "policy_set":
        p = policy()
        if s("max_sandbox") in SANDBOXES:
            p["max_sandbox"] = s("max_sandbox")
        if a.get("max_sandbox") == "":
            p.pop("max_sandbox", None)
        if "network" in a:
            p["network"] = bool(a["network"])
        if "max_agents" in a:
            p["max_agents"] = int(a["max_agents"] or 0) or None
        p = {k: v for k, v in p.items() if v is not None}
        atomic_write(PROJECTS / current_project() / "policy.json", json.dumps(p, indent=2))
        emit_owner("owner_did", text="The owner set the policy: " + (", ".join(f"{k} {v}" for k, v in p.items()) or "no ceiling"))
        return done("The policy is set. What the lead asks for beyond it comes here as a request.")
    if action in ("request_approve", "request_deny"):
        need("id")
        r = decide_request(s("id"), action == "request_approve", s("note"))
        if r["status"] == "approved" and (r.get("action") or {}).get("do") == "spawn":
            woke.append(r["action"]["name"])
        return done(f"{r['id']} {r['status']}" + (f": {r['done']}" if r.get("done") else ""))
    die(f"unknown action {action!r}")


# --------------------------------------------------------------- ui checks
# Codex runs its agents in its Windows "unelevated" sandbox, where starting Chromium (Playwright) or esbuild (tsx) fails
# with spawn EPERM, so UI builders asked the lead for every screenshot (gsa, 17 Dec). The MCP server runs outside that
# sandbox; an agent the lead marks with `team set NAME --ui-check on` gets one tool, ui_check, that runs one of three
# fixed commands in the agent's own clone. Nothing from the call becomes a command: the check is an enum, a spec path
# and a title filter are validated and passed as single argv elements, and the folder is always the agent's own cwd.

UI_CHECK_ROOT = Path("C:/Projects/_wt")       # clones the checks may run in (owner, 17 Dec)
UI_CHECK_TIMEOUT = 15 * 60                    # seconds; the whole process tree is killed after it
UI_CHECKS = ("screenshots", "check_changed", "conventions", "ui_browser")
UI_SPEC_RE = re.compile(r"^[A-Za-z0-9_./-]+\.spec\.ts$")
UI_CONFIG_RE = re.compile(r"^playwright\.[a-z0-9-]+\.config\.ts$")
UI_GREP_RE = re.compile(r"^[A-Za-z0-9 _.,:()'-]{1,120}$")
UI_PNG_CHECKS = ("screenshots", "ui_browser")
UI_PNG_SKIP = {"node_modules", ".git", ".turbo", ".pnpm-store"}
UI_TAIL_LINES = 150


def ui_check_allowed(name):
    return bool((read_json(agent_dir(name) / "agent.json") or {}).get("ui_check"))


def ui_check_folder(a):
    """The agent's own clone: its cwd from agent.json, which must be UI_CHECK_ROOT/<agent name>.
    The agent folder is writable from the Codex sandbox, so an edited cwd must not reach another agent's clone."""
    root = UI_CHECK_ROOT.resolve()
    clone = Path(a.get("cwd") or "").resolve()
    if clone == root or root not in clone.parents:
        die(f"ui_check runs only in a clone under {root}; {a['name']} works in {clone}")
    if clone != (root / a["name"]).resolve():
        die(f"ui_check runs only in the agent's own clone, {root / a['name']}; {a['name']} works in {clone}")
    if not clone.is_dir():
        die(f"no such directory: {clone}")
    return clone


def ui_check_worktree(clone, name):
    """A task worktree inside the agent's own clone: <clone>/.worktrees/<name> (gsa ui-codex-1 Q50/Q51, 19 Dec: a builder
    whose root holds another package's changes works in a nested worktree, and ui_check could only run in the root).
    One plain folder name, no separators; it must resolve inside <clone>/.worktrees (no junction or link out) and be a
    git worktree, so it stays the agent's own clone."""
    if not name:
        return clone
    if not re.fullmatch(r"[A-Za-z0-9._-]+", name) or name in (".", ".."):
        die(f"worktree must be one folder name under .worktrees, such as admin-shell-1-1; got {name!r}")
    base = (clone / ".worktrees").resolve()
    folder = (clone / ".worktrees" / name).resolve()
    if folder.parent != base or base.parent != clone:
        die(f"worktree {name!r} must be a folder directly under {clone / '.worktrees'}")
    if not folder.is_dir() or not (folder / ".git").is_file():
        die(f"no git worktree at {folder}; ask the lead to create it")
    return folder


def ui_check_spec(clone, spec, under="apps/admin"):
    """A spec file under one package of the clone, as the relative path Playwright filters on."""
    s = str(spec)
    if not UI_SPEC_RE.fullmatch(s) or ".." in s or s.startswith(("/", "-")):
        die(f"spec must be a relative path under {under} ending in .spec.ts, not {s!r}")
    pkg = (clone / under).resolve()
    f = (pkg / s).resolve()
    if pkg not in f.parents or not f.is_file():
        die(f"no spec file {s} under {pkg}")
    return f.relative_to(pkg).as_posix()


def ui_check_config(clone, config):
    """A Playwright config file directly in apps/admin, such as playwright.notification.config.ts."""
    c = str(config)
    if not UI_CONFIG_RE.fullmatch(c):
        die(f"config must be a file name like playwright.<name>.config.ts, not {c!r}")
    if not (clone / "apps" / "admin" / c).is_file():
        die(f"no config file {c} in {clone / 'apps' / 'admin'}")
    return c


def ui_check_env(clone):
    """The server's environment without CI, with the clone's own tools/bin first on PATH when it has one: turbo
    looks for a pnpm binary on PATH, and the clone keeps its pnpm shim there. CI stays unset: these are local runs, and
    the project's Playwright configs only use the installed Chromium build (not a fresh download) outside CI."""
    env = {k: v for k, v in os.environ.items() if k.upper() != "CI"}
    shim = clone / "tools" / "bin"
    if shim.is_dir() and clone.resolve() in shim.resolve().parents:
        key = next((k for k in env if k.upper() == "PATH"), "PATH")
        env[key] = str(shim.resolve()) + (os.pathsep + env[key] if env.get(key) else "")
    return env


def corepack_cmd():
    """corepack as an argv prefix. On Windows, node runs corepack.js itself: corepack.cmd would pass the arguments
    through cmd.exe, which reads characters in them."""
    node = shutil.which("node")
    if node:
        js = Path(node).resolve().parent / "node_modules" / "corepack" / "dist" / "corepack.js"
        if js.is_file():
            return [node, str(js)]
    if os.name != "nt" and shutil.which("corepack"):
        return [shutil.which("corepack")]
    die("corepack was not found beside node on PATH")


def ui_check_command(check, clone, spec=None, grep=None, config=None):
    """The argv list and the folder for one check."""
    if check not in UI_CHECKS:
        die(f"check must be one of {', '.join(UI_CHECKS)}, not {check!r}")
    if check != "screenshots" and (grep or config):
        die("grep and config apply to screenshots only")
    if check not in ("screenshots", "ui_browser") and spec:
        die("spec applies to screenshots and ui_browser only")
    pnpm = corepack_cmd() + ["pnpm"]
    if check == "check_changed":
        # Only the packages changed since origin/main and the ones that depend on them (18 Dec: after a merge of main
        # every package missed the cache and the whole repo ran, 12+ minutes on a loaded laptop). The lane still runs
        # the full check before a merge.
        argv = pnpm + ["turbo", "run", "check", "--no-daemon", "--cache-dir=.turbo"]
        if subprocess.run(["git", "-C", str(clone), "rev-parse", "-q", "--verify", "origin/main^{commit}"],
                          capture_output=True, creationflags=NO_WINDOW).returncode == 0:
            argv.append("--filter=...[origin/main]")
        return argv, clone
    if check == "conventions":
        return pnpm + ["conventions"], clone
    if check == "ui_browser":         # packages/ui: "storybook build ... && playwright test"; pnpm appends the spec
        return pnpm + ["--filter", "@gsa/ui", "run", "test:browser"] + (
            [ui_check_spec(clone, spec, "packages/ui")] if spec else []), clone
    argv = pnpm + ["exec", "playwright", "test"]
    if config:
        argv.append(f"--config={ui_check_config(clone, config)}")
    if spec:
        argv.append(ui_check_spec(clone, spec))
    if grep:
        if not UI_GREP_RE.fullmatch(str(grep)):
            die("grep must be 1-120 letters, digits, spaces or _ . , : ( ) ' -")
        argv.append(f"--grep={grep}")
    return argv, clone / "apps" / "admin"


def ui_check_take_lock(path):
    """One run per agent: the lock holds the pid of the process running it. False while that process lives."""
    path.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            holder = read_text(path).split()
            if holder and holder[0].isdigit() and pid_alive(int(holder[0])):
                return False
            try:                     # left behind by a server that died
                path.unlink()
            except OSError:
                return False
            continue
        try:
            os.write(fd, f"{os.getpid()} {time.time():.3f}".encode("ascii"))
        finally:
            os.close(fd)
        return True
    return False


def changed_pngs(clone, since):
    out = []
    for d, dirs, files in os.walk(clone):
        dirs[:] = [x for x in dirs if x not in UI_PNG_SKIP]
        for f in files:
            if f.lower().endswith(".png"):
                p = Path(d) / f
                try:
                    if p.stat().st_mtime >= since:
                        out.append(str(p.resolve()))
                except OSError:
                    pass
    return sorted(out)


# ------------------------------------------------------------------ test_db
# A Codex sandbox cannot open Docker's pipe. Removing the sandbox for that (parity-4, 4 Dec) gives away far more than
# Docker, so an agent the lead marks with `team set NAME --test-db on` gets one tool instead (owner, 23 Dec: "allow
# codex to use docker"): it runs the project's test database tool on the agent's own local instance and nothing else.
# The database itself listens on a local port, which tests inside the sandbox can reach.
TEST_DB_ROOT = Path("C:/Projects/Gsa.Core")
TEST_DB_TOOL = TEST_DB_ROOT / "tools/vodb/src/Vodb.Cli/bin/Release/net10.0/vodb.exe"
TEST_DB_TIMEOUT = 10 * 60
TEST_DB_ACTIONS = ("create", "reset", "destroy", "query")


def test_db_command(name, action, profile=None, database=None, sql=None):
    """The fixed command line of one test_db call. The instance is always own-<agent>; nothing else can be named."""
    if action not in TEST_DB_ACTIONS:
        die(f"action must be one of {', '.join(TEST_DB_ACTIONS)}, not {action!r}")
    mine = f"own-{name}"
    if action == "create":
        profile = profile or "wave1,member-billing,member-calc-a,redis"
        if not re.fullmatch(r"[a-z0-9][a-z0-9:,-]*", profile):
            die("profile is a list such as wave1,member-billing,redis")
        return [str(TEST_DB_TOOL), "test-db", "create", "--profile", profile, "--id", mine, "--lease-minutes", "120"]
    if action != "query":
        return [str(TEST_DB_TOOL), "test-db", action, mine]
    if not re.match(r"\s*(select|with)\b", sql or "", re.I):
        die("query takes one SELECT")
    if not re.fullmatch(r"[a-z]+", database or "primary"):
        die("database is a name such as primary")
    return [str(TEST_DB_TOOL), "test-db", "query", mine, "--database", database or "primary", "--max-rows", "50", "--sql", sql]


def test_db_env_file(name):
    return str(Path(tempfile.gettempdir()) / "vodb-test" / f"own-{name}" / ".env.vodb")


def cmd_test_db(args):
    name = me(args)
    if not load_agent(name).get("test_db"):
        die(f"{name} may not run test_db (the lead turns it on with: team set {name} --test-db on)")
    argv = test_db_command(name, args.action, getattr(args, "profile", None), getattr(args, "database", None),
                           getattr(args, "sql", None))
    started = time.time()
    try:
        r = subprocess.run(argv, cwd=str(TEST_DB_ROOT), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=TEST_DB_TIMEOUT, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        die(f"test_db {args.action} was stopped at the {TEST_DB_TIMEOUT // 60}-minute limit")
    out = re.sub(r"(?i)((?:password|pwd)\s*=\s*)[^;\s\"]+", r"\1(hidden)", r.stdout.decode("utf-8", "replace")).strip()
    if args.action == "create" and r.returncode and "already exists" in out:
        # An agent that has lost the thread (a compacted session) asks again: its instance is there, so that is an answer, not a failure.
        print(f"own-{name} already exists and is yours: go on with it (VODB_ENV_FILE={test_db_env_file(name)}). "
              "Use reset for a fresh seed.")
        return
    print(f"test_db {args.action} own-{name}: exit code {r.returncode} after {time.time() - started:.1f}s")
    print(out[-6000:])
    if r.returncode:
        die(f"test_db {args.action} failed with exit code {r.returncode}")


def cmd_ui_check(args):
    name = me(args)
    a = load_agent(name)
    if not a.get("ui_check"):
        die(f"{name} may not run ui_check (the lead turns it on with: team set {name} --ui-check on)")
    clone = ui_check_worktree(ui_check_folder(a), getattr(args, "worktree", None))
    argv, folder = ui_check_command(args.check, clone, getattr(args, "spec", None), getattr(args, "grep", None),
                                    getattr(args, "config", None))
    env = ui_check_env(clone)
    if getattr(args, "dry_run", False):
        path = next((v for k, v in env.items() if k.upper() == "PATH"), "")
        print(json.dumps(dict(argv=argv, cwd=str(folder), path_first=path.split(os.pathsep)[0]), indent=2))
        return
    base = agent_dir(name) / "ui-check"
    lock = base / "run.lock"
    if not ui_check_take_lock(lock):
        die(f"a ui_check is already running for {name}; wait for it to finish")
    try:
        log = base / f"{time.strftime('%Y%m%d-%H%M%S')}-{args.check}.log"
        started, timed_out = time.time(), False
        with open(log, "wb") as f:
            f.write(f"$ {subprocess.list2cmdline(argv)}\n(in {folder})\n\n".encode("utf-8"))
            f.flush()
            # Output goes to the log, never to this process's stdout: in `team mcp` that is the protocol channel.
            proc = subprocess.Popen(argv, cwd=str(folder), env=env, stdin=subprocess.DEVNULL,
                                    stdout=f, stderr=subprocess.STDOUT, creationflags=NO_WINDOW,
                                    start_new_session=os.name != "nt")
            try:
                code = proc.wait(timeout=UI_CHECK_TIMEOUT)
            except subprocess.TimeoutExpired:
                timed_out = True
                kill_tree(proc.pid)
                try:
                    code = proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    code = proc.wait()
        seconds = time.time() - started
        pngs = changed_pngs(clone, started - 1) if args.check in UI_PNG_CHECKS else []
    finally:
        unlink_retry(lock)
    diagnostic("runner", "ui check", agent=name, check=args.check, exit_code=code, seconds=round(seconds, 1),
               timed_out=timed_out, pngs=len(pngs))
    lines = read_text(log).splitlines()
    print(f"ui_check {args.check}: exit code {code} after {seconds:.1f}s"
          + (f" (stopped at the {UI_CHECK_TIMEOUT // 60}-minute limit)" if timed_out else ""))
    print(f"full log: {log}")
    if args.check in UI_PNG_CHECKS:
        print(f"PNG files created or changed in {clone} ({len(pngs)}):" if pngs else "no PNG files were created or changed")
        for p in pngs[:200]:
            print(f"  {p}")
        if len(pngs) > 200:
            print(f"  ... and {len(pngs) - 200} more")
    print(f"--- last {min(len(lines), UI_TAIL_LINES)} of {len(lines)} lines ---")
    print("\n".join(lines[-UI_TAIL_LINES:]))
    if code != 0:
        die(f"ui_check {args.check} failed with exit code {code}")


# --------------------------------------------------------------------- mcp
# The same commands as tools, over the Model Context Protocol (stdio, one JSON-RPC message per
# line). Every agent's CLI is handed this server for its turns; a lead adds it to its own CLI
# (`team mcp config` prints how). With TEAM_AGENT set it serves that agent, otherwise the lead.

def _ns(**kw):
    """The arguments a command reads, as the command line would give them, with tool values on top."""
    base = dict(file=None, text=None, raw=None, as_agent=None, json=False, note=None, names=[], graph=None,
                title=None, desc=None, dep=None, agent=None, spec=None, retries=None, status=None, result=None,
                auto_accept=False, accept=None, exclusive=None, from_spec=None, type=None, why=None, what=None, capability=None, task=None,
                assign=None, undo=False, requirements=None, peek=False, add_dir=None, mcp=None, context=None,
                context_from=None, image=None, wait=0, turn=None, all=False, summary=False, verbose=False)
    base.update({k: None for k in SPAWN_KEYS})
    base.update(artifact=None, name=None, force=False, rules=None, rule=None, allow_path=None, deny_path=None,
                deny_command=None, token_budget=None, max_turns=None, on_breach=None, add=None, clear=False,
                max_sandbox=None, max_agents=None, models=None, owner=False, id=None)
    base.update(kw)
    return argparse.Namespace(**base)


def mcp_tools():
    S = lambda d, **x: dict({"type": "string", "description": d}, **x)
    A = lambda d, items=None: {"type": "array", "description": d, "items": items or {"type": "string"}}
    B = lambda d: {"type": "boolean", "description": d}
    I = lambda d: {"type": "integer", "description": d}
    G = S('Work graph id. Leave out for the default graph, "main".')
    run_as = dict(backend=S("Which CLI runs it.", enum=list(BACKENDS)), model=S("Model id for that CLI."),
                  effort=S("Thinking level.", enum=list(EFFORTS)), sandbox=S("Permissions.", enum=list(SANDBOXES)),
                  role=S("The agent's role, one line."), cwd=S("Working folder (default: the project root)."),
                  group=S("A label to group agents by, such as a squad or a feature."))
    req_item = {"type": "object", "properties": dict(
        capability=S("Capability the requirement belongs to, such as user-auth."),
        name=S("Requirement name."), text=S("The requirement, with SHALL or MUST."),
        op=S("ADDED (default), MODIFIED or REMOVED.", enum=["ADDED", "MODIFIED", "REMOVED"]),
        scenarios=A("Scenarios that prove it.", {"type": "object", "properties": dict(
            name=S("Scenario name."), steps=A('Steps, such as "WHEN the form is sent" and "THEN a session starts".'))}))}
    node_item = {"type": "object", "properties": dict(
        id=S("Task id: lowercase letters, digits, dashes."), title=S("What the task is, one line."),
        description=S("The brief its agent gets."), deps=A("Ids of the tasks that must be done first."),
        agent=S("Agent that does it, or lead for work the lead handles."),
        exclusive=B("Wait for the project's other graph tasks to finish and run alone."),
        spec=S("OpenSpec change it implements."), retries=I("Times to retry a failed turn."),
        artifacts=A("Artifacts its agent gets with the brief: ids, or paths."), **run_as), "required": ["id", "title"]}
    g = lambda a: a.get("graph") or "main"
    spawn_of = lambda a: {k: a.get(k) for k in SPAWN_KEYS}
    limit_props = dict(
        allow_paths=A("It may change files only under these paths (relative to its folder, or absolute)."),
        deny_paths=A("Files or folders it must not change."),
        deny_commands=A('Commands it must not run, such as "git push".'),
        token_budget=I("Tokens it may use in total (0: no limit)."), max_turns=I("Turns it may have in total (0: no limit)."),
        on_breach=S("A forbidden command is reported (flag, the default) or ends the turn (stop).", enum=["flag", "stop"]))
    limits_of = lambda a: dict(allow_path=a.get("allow_paths"), deny_path=a.get("deny_paths"), deny_command=a.get("deny_commands"),
                               token_budget=a.get("token_budget"), max_turns=a.get("max_turns"), on_breach=a.get("on_breach"))
    change_props = dict(id=S("Kebab-case change id, such as add-login."), title=S("Title."), why=S("Why it is needed."),
                        what_changes=A("What will change, one item each."), capabilities=A("Capabilities it adds or changes."),
                        tasks=A("Implementation tasks, in order."), requirements=A("Requirements with scenarios.", req_item))

    def change_call(action, a):
        return cmd_spec, _ns(action=action, names=[a["id"]], title=a.get("title"), why=a.get("why"),
                             what=a.get("what_changes"), capability=a.get("capabilities"), task=a.get("tasks"),
                             requirements=a.get("requirements"))

    def T(name, who, desc, props, required, call):
        return dict(name=name, who=who, description=desc, properties=props, required=required, call=call)

    return [
        # ---- an agent talking to the lead and to teammates
        T("team_ask", "agent", "Ask the lead a question you cannot settle from the files. Returns the question id. "
          "Use wait_seconds (up to 120) if the rest of the turn needs the answer. Otherwise carry on; "
          "the answer can arrive in a later team tool result.",
          dict(text=S("The question."), wait_seconds=I("Wait up to this long (max 120) for the answer before returning.")), ["text"],
          lambda a: (cmd_ask, _ns(raw=a["text"], wait=max(0, min(int(a.get("wait_seconds") or 0), 120))))),
        T("team_note", "agent", "Send the lead a short progress note, a blocker, or a problem found in somebody else's work.",
          dict(text=S("The note.")), ["text"], lambda a: (cmd_note, _ns(raw=a["text"]))),
        T("team_remember", "agent", "Save a durable fact to your memory file, which survives a fresh thread.",
          dict(text=S("The fact.")), ["text"], lambda a: (cmd_remember, _ns(raw=a["text"]))),
        T("team_tell", "agent", "Message a teammate directly; it is woken if idle. The lead can read it.",
          dict(to=S("Teammate's name."), text=S("The message.")), ["to", "text"],
          lambda a: (cmd_tell, _ns(to=a["to"], raw=a["text"]))),
        T("team_whoami", "agent", "Your name, role, folder and permissions on this team.", {}, [], lambda a: (cmd_whoami, _ns())),
        # Listed only for agents with "ui_check": true (see cmd_mcp); cmd_ui_check checks it again.
        T("ui_check", "agent", "Run a UI check in your own clone, outside your sandbox, where Chromium and esbuild can start. "
          "screenshots: `pnpm exec playwright test` in apps/admin; ui_browser: `pnpm --filter @gsa/ui run test:browser` "
          "(Storybook build, then Playwright in packages/ui); check_changed: `pnpm turbo run check` on the packages changed since origin/main and their dependents; conventions: "
          "`pnpm conventions`. The clone's tools/bin comes first on PATH. Takes up to 15 minutes, one at a time. Returns "
          "the exit code, the time, the last 150 lines, the full log's path and, for screenshots and ui_browser, the PNG "
          "files the run created or changed (open them to look).",
          dict(check=S("Which check.", enum=list(UI_CHECKS)),
               spec=S("screenshots and ui_browser: one spec file, relative to apps/admin (screenshots) or packages/ui "
                      "(ui_browser), such as e2e/members.spec.ts."),
               grep=S("screenshots only: run tests whose title matches this (letters, digits, spaces, _ . , : ( ) ' -)."),
               config=S("screenshots only: a Playwright config file in apps/admin, such as playwright.notification.config.ts."),
               worktree=S("Optional: run in your task worktree <your clone>/.worktrees/<this name> instead of the clone's "
                          "root, such as admin-shell-1-1. It needs its own installed node_modules.")),
          ["check"], lambda a: (cmd_ui_check, _ns(check=a["check"], spec=a.get("spec"), grep=a.get("grep"),
                                                  config=a.get("config"), worktree=a.get("worktree")))),
        # Listed only for agents with "test_db": true (see cmd_mcp); cmd_test_db checks it again.
        T("test_db", "agent", "Your own local test database (instance own-<your name>), run outside your sandbox because "
          "it needs Docker. create: makes it (a few minutes) and says where its settings file for VODB_ENV_FILE is; "
          "reset: back to the fresh seed; query: one SELECT, at most 50 rows; destroy: removes it, when you stop using it.",
          dict(action=S("What to do.", enum=list(TEST_DB_ACTIONS)),
               profile=S("create only: the seed, default wave1,member-billing,member-calc-a,redis."),
               database=S("query only: default primary."), sql=S("query only: one SELECT.")),
          ["action"], lambda a: (cmd_test_db, _ns(action=a["action"], profile=a.get("profile"),
                                                  database=a.get("database"), sql=a.get("sql")))),
        T("team_agents", "both", "Who is on the team: name, state and role.", {}, [], lambda a: (cmd_agents, _ns())),
        # ---- specs
        T("spec_list", "both", "The OpenSpec board: every change by stage (backlog, in progress, in review, in QA, done) "
          "with its task count and owner, and every spec.", {}, [], lambda a: (cmd_spec, _ns(action="list"))),
        T("spec_show", "both", "One change in full (proposal, tasks with their ids, design, requirement deltas) or one spec.",
          dict(id=S("Change id or spec id."), type=S("Only if a change and a spec share the id.", enum=["change", "spec"])), ["id"],
          lambda a: (cmd_spec, _ns(action="show", names=[a["id"]], type=a.get("type")))),
        T("spec_create", "both", "Propose a change: creates openspec/changes/<id>/ with proposal.md, and tasks.md and "
          "requirement deltas when given. Returns what is still to write.", change_props, ["id"],
          lambda a: change_call("new", a)),
        T("spec_update", "both", "Amend an open change. Replaces supplied proposal fields, the supplied task list, "
          "and the full delta for each capability represented in requirements. Keeps its stage, assignee and task ticks by text.",
          change_props, ["id"], lambda a: change_call("update", a)),
        T("spec_task", "both", "Tick (or untick) tasks of a change in its tasks.md. The board follows: the first tick moves "
          "the change to in progress, the last one to in review.",
          dict(change=S("Change id."), tasks=A('Task ids as shown by spec_show, such as "1.2".'), done=B("false to untick.")),
          ["change", "tasks"],
          lambda a: (cmd_spec, _ns(action="task", names=[a["change"]] + [str(t) for t in a["tasks"]], undo=a.get("done") is False))),
        T("spec_stage", "both", "Move a change on the board. `auto` lets it follow its tasks again.",
          dict(change=S("Change id."), stage=S("Where it is now.", enum=list(STAGE_IDS) + ["auto"]),
               note=S("Why, or what to look at.")), ["change", "stage"],
          lambda a: (cmd_spec, _ns(action="stage", names=[a["change"], a["stage"]], note=a.get("note")))),
        T("spec_claim", "agent", "Take a change: you become its owner, and it moves from backlog to in progress.",
          dict(change=S("Change id.")), ["change"], lambda a: (cmd_spec, _ns(action="claim", names=[a["change"]]))),
        T("spec_assign", "lead", "Say which agent owns a change.",
          dict(change=S("Change id."), agent=S('Agent name, or "-" for nobody.')), ["change", "agent"],
          lambda a: (cmd_spec, _ns(action="assign", names=[a["change"], a["agent"]]))),
        T("spec_validate", "both", "Check one change, or every open change, against the OpenSpec format.",
          dict(change=S("Change id; leave out for all.")), [],
          lambda a: (cmd_spec, _ns(action="validate", names=[a["change"]] if a.get("change") else []))),
        T("spec_archive", "lead", "Close a finished change: merge its requirement deltas into the specs and move it to the archive.",
          dict(change=S("Change id."), force=B("Archive it even with unticked tasks or missing requirements.")), ["change"],
          lambda a: (cmd_spec, _ns(action="archive", names=[a["change"]], force=bool(a.get("force"))))),
        T("spec_retire", "lead", "Move a change off the board to openspec/retired/ without merging its requirements.",
          dict(change=S("Change id."), note=S("Why it is being retired.")), ["change", "note"],
          lambda a: (cmd_spec, _ns(action="retire", names=[a["change"]], note=a["note"]))),
        T("spec_init", "lead", "Create the project's openspec/ folder.", {}, [], lambda a: (cmd_spec, _ns(action="init"))),
        T("artifact_list", "both", "The project's artifacts: designs, prototypes and documents handed to agents.", {}, [],
          lambda a: (cmd_artifact, _ns(action="list"))),
        T("artifact_show", "both", "One artifact: its folder, its files and the text written in it.",
          dict(id=S("Artifact id.")), ["id"], lambda a: (cmd_artifact, _ns(action="show", names=[a["id"]]))),
        # ---- work graphs
        T("dag_list", "both", "The project's work graphs with their progress.", {}, [], lambda a: (cmd_dag, _ns(action="list"))),
        T("dag_show", "both", "A work graph. Above 150 tasks, defaults to state counts by area and spec change. "
          "With `node`, one task in full (brief, result, history).",
          dict(graph=G, node=S("Task id."), summary=B("Show state counts by area and spec change."),
               all=B("List every task with its state, dependencies and agent.")), [],
          lambda a: (cmd_dag, _ns(action="show", graph=g(a), names=[a["node"]] if a.get("node") else [],
                                 summary=a.get("summary", False), all=a.get("all", False)))),
        T("dag_next", "both", "Tasks that can be started now (for an agent: its own and unassigned ones).", dict(graph=G), [],
          lambda a: (cmd_dag, _ns(action="next", graph=a.get("graph")))),
        T("dag_add_node", "both", "Add a task to a work graph. It starts when the tasks it depends on are done.",
          dict(node_item["properties"], graph=G), ["id", "title"],
          lambda a: (cmd_dag, _ns(action="add", graph=g(a), names=[a["id"]], title=a["title"], desc=a.get("description"),
                                  dep=a.get("deps"), agent=a.get("agent"), spec=a.get("spec"), retries=a.get("retries"),
                                  artifact=a.get("artifacts"), exclusive=a.get("exclusive"), **spawn_of(a)))),
        T("dag_update_node", "both", "Say where a task stands, or change it. An agent uses blocked or failed with a note; "
          "the lead uses done (accept), pending (retry) or skipped.",
          dict(node=S("Task id."), status=S("New status.", enum=list(NODE_STATUS)), note=S("A line for the task's history."),
               result=S("What came out of it."), agent=S("Agent that does it."), title=S("New title."),
               description=S("New brief."), exclusive=B("Set or clear exclusive scheduling."), graph=G), ["node"],
          lambda a: (cmd_dag, _ns(action="set", graph=g(a), names=[a["node"]], status=a.get("status"), note=a.get("note"),
                                  result=a.get("result"), agent=a.get("agent"), title=a.get("title"), desc=a.get("description"),
                                  exclusive=a.get("exclusive")))),
        T("dag_link", "both", "Make task `to` depend on task `from` (or remove that dependency).",
          {"from": S("Task that must be done first."), "to": S("Task that waits for it."), "remove": B("true to remove it."), "graph": G},
          ["from", "to"],
          lambda a: (cmd_dag, _ns(action="unlink" if a.get("remove") else "link", graph=g(a), names=[a["from"], a["to"]]))),
        T("dag_claim", "agent", "Take a ready task of a work graph: it becomes yours and running.",
          dict(node=S("Task id."), graph=G), ["node"], lambda a: (cmd_dag, _ns(action="claim", graph=g(a), names=[a["node"]]))),
        T("dag_create", "lead", "Create a work graph in one call, with its tasks and their dependencies. With `start`, "
          "autopilot briefs each task's agent as soon as its dependencies are done.",
          dict(graph=G, title=S("What the graph delivers."), nodes=A("The tasks.", node_item),
               auto_accept=B("true: a finished turn makes its task done. false (default): it waits for your check."),
               accept=S("Use harness report validation. Manual uses the auto_accept setting.", enum=["harness", "manual"]),
               from_spec=S("Make one task per task group of this OpenSpec change."), start=B("Turn autopilot on at once.")), [],
          lambda a: (_dag_create_tool, _ns(graph=g(a), title=a.get("title"), nodes=a.get("nodes") or [],
                                           auto_accept=bool(a.get("auto_accept")), accept=a.get("accept"), from_spec=a.get("from_spec"),
                                           start=bool(a.get("start"))))),
        T("dag_set_accept", "lead", "Set report acceptance for an existing graph.", dict(
          graph=G, accept=S("Harness reports or the graph's legacy acceptance setting.", enum=["harness", "manual"])), ["accept"],
          lambda a: (cmd_dag, _ns(action="set", graph=g(a), accept=a["accept"]))),
        T("dag_reaccept", "lead", "Run harness acceptance again on tasks waiting in review (all of them, or the named ones): "
          "a READY, VERDICT or FACTS report that failed to parse, or a build accepted by hand, goes through the same "
          "rules as at turn end, so conditions send the build back and approvals move the merge on.", dict(
          graph=G, nodes=S("Comma-separated task ids; empty for every task in review.")), [],
          lambda a: (cmd_dag, _ns(action="reaccept", graph=g(a),
                                  names=[x.strip() for x in (a.get("nodes") or "").split(",") if x.strip()]))),
        T("dag_start", "lead", "Turn a graph's autopilot on: ready tasks are briefed to their agents, and each finished turn "
          "starts what it unblocks.", dict(graph=G), [], lambda a: (cmd_dag, _ns(action="start", graph=g(a)))),
        T("dag_pause", "lead", "Turn autopilot off: running tasks finish, nothing new starts.", dict(graph=G), [],
          lambda a: (cmd_dag, _ns(action="pause", graph=g(a)))),
        T("dag_remove_node", "lead", "Remove a task from a graph.", dict(node=S("Task id."), graph=G), ["node"],
          lambda a: (cmd_dag, _ns(action="rm", graph=g(a), names=[a["node"]]))),
        # ---- the lead running the team
        T("team_project_scheduling", "lead", "Show or change the project's autopilot agent creation and group turn caps.",
          dict(autopilot_creates_agents=B("Whether autopilot may create missing agents."),
               group_caps={"type": "object", "description": "Group names mapped to caps. 0 holds the group (no turn starts); \"off\" removes the cap.",
                           "additionalProperties": {"type": "integer", "minimum": 0}}), [],
          lambda a: (cmd_project_scheduling, _ns(creates_agents=a.get("autopilot_creates_agents"), group_caps=a.get("group_caps")))),
        T("team_guide", "lead", "How to lead a team with these tools: the loop, briefs, specs, work graphs, artifacts, the "
          "owner's dashboard, what to do when something goes wrong. Read it once before you orchestrate.", {}, [],
          lambda a: (lambda ns: print(skill_text()), _ns())),
        T("team_status", "lead", "One screen: agents by state, open questions, the spec board, work graphs, tokens.", {}, [],
          lambda a: (cmd_status, _ns())),
        T("team_list", "lead", "Every agent with its state, model, permissions and tokens.", dict(group=S("Only this group.")), [],
          lambda a: (cmd_list, _ns(group=a.get("group")))),
        T("team_spawn", "lead", "Create an agent and give it its first brief.",
          dict(name=S("Agent name: lowercase letters, digits, dashes."), brief=S("The brief: goal, files to start from, "
               "what is out of scope, what done looks like, when to ask."), network=B("Allow network."),
               worktree=B("Give it its own git worktree of the project."),
               artifacts=A("Artifacts to hand over with the brief: ids, or paths of files or folders."),
               rules=A("Rules for this agent alone, one per item."), **limit_props, **run_as), ["name", "brief"],
          lambda a: (cmd_spawn, _ns(name=a["name"], raw=a["brief"], artifact=a.get("artifacts"), rule=a.get("rules"),
                                    **limits_of(a), **dict(
              spawn_of(a), backend=a.get("backend") or "codex", sandbox=a.get("sandbox") or "workspace-write",
              worktree="" if a.get("worktree") else None)))),
        T("team_rules", "lead", "Show the rules one agent works under, or add a rule for one agent or for a group. A changed "
          "rule is handed to each agent it concerns with its next message.",
          dict(name=S("Agent name."), group=S("Or a group name."), add=S("A rule to add."), clear=B("Remove its own rules.")), [],
          lambda a: (cmd_rules, _ns(name=a.get("name"), group=a.get("group"), add=a.get("add"), clear=bool(a.get("clear"))))),
        T("team_limits", "lead", "Show or change what the tool holds an agent to: where it may write, what it must not run, "
          "its token budget and its number of turns. Each turn is checked against them, and a breach is reported.",
          dict(name=S("Agent name."), clear=B("Drop its limits first."), **limit_props), ["name"],
          lambda a: (cmd_limit, _ns(name=a["name"], clear=bool(a.get("clear")), **limits_of(a)))),
        T("team_policy", "lead", "The owner's ceiling on what you may grant (permissions, network, models, number of agents). "
          "You cannot change it; what you ask for beyond it is filed as a request for the owner.", {}, [],
          lambda a: (cmd_policy, _ns(network=None))),
        T("team_requests", "lead", "Requests waiting for the owner's decision, and what the owner decided.", {}, [],
          lambda a: (cmd_requests, _ns(action="list"))),
        T("team_send", "lead", "Send a message. During a turn, a plain message arrives at the next team call or when the turn ends.",
          dict(name=S("Agent name."), text=S("The message."),
               artifacts=A("Artifacts to hand over with it: ids, or paths of files or folders.")), ["name", "text"],
          lambda a: (cmd_send, _ns(name=a["name"], raw=a["text"], artifact=a.get("artifacts")))),
        T("artifact_add", "lead", "Add a design, prototype or document to the project so agents can be handed it: a file or "
          "a folder on disk. For a Claude artifact, read it with your Artifact tool first (that saves its page and files "
          "into a folder) and pass that folder. Returns its id; a picture of the page is drawn when a browser is installed.",
          dict(path=S("File or folder."), name=S("Id for it: lowercase letters, digits, dashes."), title=S("Title."),
               note=S("What an agent should know about it: what to build from it, what to ignore.")), ["path"],
          lambda a: (cmd_artifact, _ns(action="add", names=[a["path"]], name=a.get("name"), title=a.get("title"), note=a.get("note")))),
        T("team_broadcast", "lead", "Send the same message to every agent, or to one group.",
          dict(text=S("The message."), group=S("Only this group.")), ["text"],
          lambda a: (cmd_broadcast, _ns(raw=a["text"], group=a.get("group")))),
        T("team_answer", "lead", "Answer an open question. If the id is closed or unknown, lists the agent's open ids. "
          "Use later to record an answer without waking the agent.",
          dict(name=S("Agent name."), qid=S("Question id, such as Q2."), text=S("The answer."),
               later=B("Deliver with the next team call or message, without starting a turn.")), ["name", "qid", "text"],
          lambda a: (cmd_answer, _ns(name=a["name"], qid=a["qid"], raw=a["text"], later=bool(a.get("later"))))),
        T("team_logs", "lead", "Read the dashboard, runner or scheduler diagnostics. Follow reads new lines for five seconds.",
          dict(kind=S("Log to read. Defaults to server.", enum=["server", "runner", "dag"]), lines=I("Number of recent lines."),
               follow=B("Include new lines for a short interval.")), [],
          lambda a: (cmd_logs, _ns(kind=a.get("kind") or "server", lines=a.get("lines", 20),
                                   follow=bool(a.get("follow")), wait_seconds=5))),
        T("team_inbox", "lead", "Unread questions, notes and finished turns.", dict(peek=B("true leaves them unread.")), [],
          lambda a: (cmd_inbox, _ns(peek=bool(a.get("peek"))))),
        T("team_wait", "lead", "Wait until an agent asks, notes, or finishes or fails a turn, then return what arrived.",
          dict(timeout_seconds=I("How long to wait (default 50, max 280).")), [],
          lambda a: (cmd_wait, _ns(timeout=max(1, min(int(a.get("timeout_seconds") or 50), 280))))),
        T("team_last", "lead", "An agent's last report.", dict(name=S("Agent name.")), ["name"],
          lambda a: (cmd_last, _ns(name=a["name"]))),
        T("team_log", "lead", "An agent's recent transcript: messages, commands, edits.",
          dict(name=S("Agent name."), turn=I("Only this turn.")), ["name"],
          lambda a: (cmd_log, _ns(name=a["name"], turn=a.get("turn")))),
        T("team_stop", "lead", "Stop an agent's running turn.", dict(name=S("Agent name.")), ["name"],
          lambda a: (cmd_stop, _ns(name=a["name"]))),
    ]


def _dag_create_tool(ns):
    nodes = list(ns.nodes) + (nodes_from_spec(ns.from_spec) if ns.from_spec else [])
    grp = graph_create(ns.graph, ns.title or (f"Change {ns.from_spec}" if ns.from_spec else ""), ns.auto_accept, nodes,
                       accept=ns.accept)
    print(f"work graph {ns.graph} created with {len(grp['nodes'])} task(s)")
    if ns.start:
        cmd_dag(_ns(action="start", graph=ns.graph))
    else:
        dag_advance()


def mcp_run(fn, ns, delivery_agent=None):
    """Run a command as a tool call: what it printed is the result."""
    import contextlib
    import io
    out, err, bad = io.StringIO(), io.StringIO(), False
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                fn(ns)
            finally:
                if delivery_agent:
                    print_agent_delivery(delivery_agent, getattr(ns, "delivered_answer", None))
    except Fail:
        bad = True
    except SystemExit:               # `wait` and `validate` say how it went in their exit code
        pass
    except Exception as e:
        bad = True
        err.write(f"{type(e).__name__}: {e}")
    text = "\n".join(x.strip() for x in (out.getvalue(), err.getvalue()) if x.strip())
    return text or "ok", bad


def cmd_mcp(args):
    py, me_ = sys.executable, str(TOOL_DIR / "team.py")
    if args.action == "config":
        print("Add the `team` MCP server to the CLI that leads the team (agents get it by themselves):\n")
        print(f'  Claude Code   claude mcp add team -- "{py}" "{me_}" mcp')
        print(f'  Codex         codex mcp add team -- "{py}" "{me_}" mcp')
        print(f'  Antigravity   agy mcp add team "{py}" "{me_}" mcp')
        print("\nOr as JSON, for any MCP client (TEAM_PROJECT picks the project when you have several):\n")
        print(json.dumps({"mcpServers": {"team": {"command": py, "args": [me_, "mcp"],
                                                   "env": {"TEAM_PROJECT": args.project or "<project id>"}}}}, indent=2))
        return
    role = "agent" if os.environ.get("TEAM_AGENT") else "lead"
    tools = {t["name"]: t for t in mcp_tools() if t["who"] in ("both", role)}
    if role == "agent":              # ui_check runs commands outside the agent's sandbox: only for agents marked for it
        try:
            resolve_project(None)
            allowed = ui_check_allowed(os.environ["TEAM_AGENT"])
        except Fail:
            allowed = False
        if not allowed:
            tools.pop("ui_check", None)
        me_ = read_json(agent_dir(os.environ["TEAM_AGENT"]) / "agent.json") if os.environ.get("TEAM_AGENT") else None
        if not (me_ or {}).get("test_db"):
            tools.pop("test_db", None)
    project_prop = {"type": "string", "description": "Project id, when you lead more than one project."}
    wire = sys.stdout
    try:
        wire.reconfigure(newline="\n")
    except Exception:
        pass

    trace = os.environ.get("TEAM_MCP_LOG")      # a file to record the conversation in, for debugging a client

    def note(way, text):
        if trace:
            with open(trace, "a", encoding="utf-8") as f:
                f.write(f"{stamp()} {way} {text[:4000]}\n")

    def send(msg):
        text = json.dumps(msg)
        note("<-", text)
        wire.write(text + "\n")
        wire.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        note("->", line)
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}})
            continue
        if not isinstance(req, dict):
            continue
        rid, method, params = req.get("id"), req.get("method"), req.get("params") or {}
        if method == "initialize":
            result = dict(protocolVersion=params.get("protocolVersion") or "2024-11-05", capabilities={"tools": {}},
                          serverInfo=dict(name="agent-team", version=VERSION),
                          instructions=("You are an agent on a team run by a lead. team_* tools reach the lead and "
                                        "teammates; spec_* tools read and update the project's OpenSpec changes; dag_* "
                                        "tools read and update its work graph." if role == "agent" else
                                        "You lead a team of coding agents. team_* tools run the agents, spec_* tools "
                                        "manage OpenSpec changes, dag_* tools manage work graphs with dependencies, "
                                        "artifact_* tools hand designs and documents to agents. Call team_guide once "
                                        "for the playbook, and team_status at the start of every session."))
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": [dict(name=t["name"], description=t["description"], inputSchema={
                "type": "object", "required": t["required"],
                "properties": dict(t["properties"], **({"project": project_prop} if role == "lead" else {}))})
                for t in tools.values()]}
        elif method == "tools/call":
            name = params.get("name")
            t, a = tools.get(name), params.get("arguments") or {}
            delivery_agent = os.environ["TEAM_AGENT"] if role == "agent" else None
            handled_delivery = False
            if not t:
                message = f"no tool named {name!r}"
                if role == "agent" and name in SPEC_CLOSE_TOOLS:
                    message = spec_lead_only(SPEC_CLOSE_TOOLS[name])
                result = {"content": [{"type": "text", "text": message}], "isError": True}
            else:
                missing = [k for k in t["required"] if a.get(k) in (None, "", [])]
                try:
                    if missing:
                        raise Fail("missing: " + ", ".join(missing))
                    if name != "team_logs" or a.get("kind") in ("runner", "dag"):
                        resolve_project(a.get("project") if role == "lead" else None)
                    fn, ns = t["call"](a)
                    handled_delivery = True
                    text, bad = mcp_run(fn, ns, delivery_agent)
                except Fail as e:
                    text, bad = e.msg, True
                except Exception as e:
                    text, bad = f"{type(e).__name__}: {e}", True
                result = {"content": [{"type": "text", "text": text}], "isError": bad}
            if delivery_agent and not handled_delivery:
                try:
                    resolve_project(None)
                except Fail:
                    pass
                else:
                    delivery, bad = mcp_run(print_agent_delivery, delivery_agent)
                    if delivery != "ok" and not bad:
                        result["content"][0]["text"] += "\n\n" + delivery
        elif method == "resources/list":
            result = {"resources": []}
        elif method == "resources/templates/list":
            result = {"resourceTemplates": []}
        elif method == "prompts/list":
            result = {"prompts": []}
        elif rid is None:            # a notification
            continue
        else:
            send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"unknown method {method}"}})
            continue
        if rid is not None:
            send({"jsonrpc": "2.0", "id": rid, "result": result})


# ------------------------------------------------------------------- skill

SKILL_MARK = ("<!-- agent-team:start -->", "<!-- agent-team:end -->")


def skill_text():
    t = read_text(TOOL_DIR / "skills" / "agent-team" / "SKILL.md")
    shim = TOOL_DIR / ("team.cmd" if os.name == "nt" else "team")
    return t.replace("{{TEAM_PY}}", str(TOOL_DIR / "team.py")).replace("{{TEAM}}", str(shim))


def cmd_skill(args):
    text = skill_text()
    if args.action == "show":
        print(text)
        return
    targets = []
    if args.dir:                     # one project: its own skill folder and a pointer in AGENTS.md
        root = Path(args.dir).resolve()
        if not root.is_dir():
            die(f"no such directory: {root}")
        targets.append(root / ".claude" / "skills" / "agent-team" / "SKILL.md")
        targets.append(root / ".agents" / "skills" / "agent-team" / "SKILL.md")       # Antigravity, and the shared layout
        pointer = "\n".join([
            SKILL_MARK[0], "# Agent team", "",
            "This project can be worked on by a team of AI agents (Codex, Claude Code and Antigravity) run by one "
            f"lead with the `team` CLI at `{TOOL_DIR}`.",
            "If you are asked to delegate, orchestrate or check on agents, to plan work as specs or as a task "
            "graph, or to hand a design to an agent, read the guide first: run "
            f"`python \"{TOOL_DIR / 'team.py'}\" skill show` (also at `.claude/skills/agent-team/SKILL.md` "
            "and `.agents/skills/agent-team/SKILL.md`).",
            "If you are one of the agents, your brief already tells you how to reach the lead.",
            SKILL_MARK[1], ""])
        ag = root / "AGENTS.md"
        old = read_text(ag)
        if SKILL_MARK[0] in old and SKILL_MARK[1] in old:
            a, b = old.index(SKILL_MARK[0]), old.index(SKILL_MARK[1]) + len(SKILL_MARK[1])
            new = old[:a] + pointer.strip() + old[b:]
        else:
            new = (old.rstrip() + "\n\n" if old.strip() else "") + pointer
        atomic_write(ag, new)
        print(f"wrote the agent-team section in {ag}")
    else:                            # this user: every Claude Code and Codex session on the machine
        targets.append(Path.home() / ".claude" / "skills" / "agent-team" / "SKILL.md")
        targets.append(Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "skills" / "agent-team" / "SKILL.md")
        if (Path.home() / ".gemini").is_dir():       # Antigravity (app, IDE and CLI) reads this one
            targets.append(Path.home() / ".gemini" / "config" / "skills" / "agent-team" / "SKILL.md")
    for t in targets:
        atomic_write(t, text)
        print(f"wrote {t}")
    print("New agent sessions will list the agent-team skill; running ones need a restart.")


# --------------------------------------------------------------- dashboard

def model_label(a):
    """The model an agent runs on, resolving the CLI's own default where the lead named none."""
    if a.get("model"):
        return a["model"]
    if a.get("backend", "codex") == "codex":
        cfg = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"
        m = re.search(r'^model\s*=\s*"([^"]+)"', read_text(cfg), re.M)
        return m.group(1) if m else "Codex default"
    return "Antigravity default" if a.get("backend") == "antigravity" else "Claude Code default"


def effort_label(a):
    """The thinking level, where the lead sets it apart from the model."""
    b = a.get("backend", "codex")
    if b == "codex" or (b == "antigravity" and a.get("model") and not AGY_EFFORT_RE.search(a["model"])):
        return a.get("effort") or ""
    return ""


def dashboard_stamp(path):
    try:
        stat = path.stat()
        return stat.st_mtime_ns, stat.st_size
    except OSError:
        return None


@lru_cache(maxsize=256)
def cached_dashboard_questions(directory, stamps):
    # Question events are immutable. The tool publishes events and answers by atomic rename.
    answers = directory / "answers"
    try:
        with os.scandir(answers) as entries:
            answered = {e.name for e in entries if e.name.endswith(".json")}
    except OSError:
        answered = set()
    questions = {}
    out = directory / "out"
    for folder in (out, out / "read"):
        try:
            with os.scandir(folder) as entries:
                paths = [e.path for e in entries if e.name.endswith("-question.json")]
        except OSError:
            continue
        for path in paths:
            event = read_json(Path(path))
            if event and f"{event['qid']}.json" not in answered:
                questions[event["qid"]] = event
    return questions


def dashboard_questions(name):
    directory = agent_dir(name)
    out = directory / "out"
    stamps = tuple(dashboard_stamp(path) for path in (out, out / "read", directory / "answers"))
    return cached_dashboard_questions(directory, stamps)


def api_agent_summary(a):
    name = a["name"]
    t = active_turn(name)
    quiet, entry = running_activity(a, t) if t else (None, None)
    queued = pending(name)
    waiting = dashboard_questions(name)
    code, label = ("running", running_label(t, quiet)) if t else state_of(a, dashboard=(t, queued, waiting))
    tdir = agent_dir(name) / "turns"
    latest = max(tdir.glob("*.meta.json"), default=None)
    task, now, node = "", "", None
    # When it last got a message or finished a turn. Commands running inside a
    # turn do not count, so a list sorted by this does not jump about.
    activity = a.get("created") or 0
    if latest:
        m = read_json(latest) or {}
        activity = max(activity, m.get("started") or 0, m.get("ended") or 0)
        msgs = m.get("messages") or []
        task = msgs[-1]["text"] if msgs else ""
        if t and m.get("turn") == t["turn"]:
            node = next((x.get("node") for x in msgs if x.get("node")), None)    # the graph task it works on
    if entry:
        text = entry.get("command") if entry["kind"] == "command" else entry_text(entry)
        now = dict(kind=entry["kind"], text=(text or "")[:300], since=entry.get("ts"),
                   running=entry.get("state") == "running" or bool(entry.get("streaming")))
    return dict(name=name, role=a.get("role"), backend=a.get("backend", "codex"),
                model=model_label(a), effort=effort_label(a), group=a.get("group") or "",
                worktree=a.get("worktree"), turn_timeout=a.get("turn_timeout"), quiet=quiet, node=node,
                direct=bool(a.get("direct")),
                sandbox=a["sandbox"],
                network=a.get("network"), cwd=a["cwd"], turns=a.get("turns", 0), state=code,
                state_label=label, turn_started=t["started"] if t else None, usage=a.get("usage") or {},
                created=a.get("created"), last_activity=a.get("last_activity"), activity=activity,
                task=task[:1200], now=now,
                limits=a.get("limits") or {}, rules_own=read_text(agent_rules_path(name)).strip(),
                rules_group=read_text(group_rules_path(a["group"])).strip() if NAME_RE.match(a.get("group") or "") else "",
                breaches=a.get("breaches", 0), last_breaches=a.get("last_breaches") or [],
                queued=len(queued), thread_id=a.get("thread_id"), add_dirs=a.get("add_dirs") or [],
                mcp=a.get("mcp") or [], model_changes=a.get("model_changes") or [],
                open_questions=[dict(qid=q, text=ev["text"], ts=ev["ts"])
                                for q, ev in sorted(waiting.items())])


def quiet_refresh_at(agents):
    """Send a fresh dashboard snapshot when a turn first goes quiet, even without new events."""
    remaining = min((QUIET_SECONDS - a["quiet"] for a in agents
                     if a["quiet"] is not None and a["quiet"] < QUIET_SECONDS), default=float("inf"))
    return time.monotonic() + remaining


def overview(hours=24):
    """The whole project on one page: fleet, spending, the last day's turns, specs, graphs, questions."""
    now = time.time()
    since = now - hours * 3600
    ags = all_agents()
    states, backends, groups, usage, turns, asked = {}, {}, {}, {}, [], []
    for a in ags:
        name = a["name"]
        live = active_turn(name)
        waiting = dashboard_questions(name)
        code = state_of(a, dashboard=(live, pending(name), waiting))[0]
        states[code] = states.get(code, 0) + 1
        backends[a.get("backend", "codex")] = backends.get(a.get("backend", "codex"), 0) + 1
        if a.get("group"):
            groups[a["group"]] = groups.get(a["group"], 0) + 1
        for k, v in (a.get("usage") or {}).items():
            if isinstance(v, (int, float)):
                usage[k] = usage.get(k, 0) + v
        for q, ev in waiting.items():
            asked.append(dict(agent=name, qid=q, text=ev["text"][:600], ts=ev["ts"]))
        try:
            with os.scandir(agent_dir(name) / "turns") as it:
                recent = sorted(e.path for e in it if e.name.endswith(".meta.json") and e.stat().st_mtime >= since)
        except OSError:
            recent = []
        for path in recent[-60:]:
            m = read_json(Path(path)) or {}
            if not m.get("started"):
                continue
            u = m.get("usage") or {}
            msgs = m.get("messages") or []
            status, ended = m.get("status") or "running", m.get("ended")
            if not ended and not (live and live.get("turn") == m.get("turn")):
                status, ended = "interrupted", m["started"]      # its runner is gone
            turns.append(dict(agent=name, backend=a.get("backend", "codex"), turn=m.get("turn"), started=m["started"],
                              ended=ended, status=status, tokens=u.get("input_tokens", 0) + u.get("output_tokens", 0),
                              node=next((x.get("node") for x in msgs if x.get("node")), None),
                              task=(msgs[-1].get("text") or "")[:200] if msgs else ""))
    turns.sort(key=lambda t: t["started"])
    o = specs_overview()
    p = project_info()
    return dict(now=now, hours=hours, agents=len(ags), states=states, backends=backends, groups=groups, usage=usage,
                turns=turns[-500:], questions=sorted(asked, key=lambda q: q["ts"]),
                specs=dict(initialized=o["initialized"], specs=len(o["specs"]),
                           stages=[dict(id=s, label=l, count=sum(1 for c in o["changes"] if c["stage"] == s)) for s, l in STAGES]),
                graphs=[{k: v for k, v in graph_view(g).items() if k != "nodes"} for g in all_graphs()],
                token_budget=int(p.get("token_budget") or 0), max_running=int(p.get("max_running") or DEFAULT_MAX_RUNNING))


def agent_sig(name, agent=None):
    """Track the mutable files and the active journal, without walking finished turns."""
    directory = agent_dir(name)
    a = agent if agent is not None else read_json(directory / "agent.json") or {}
    turn = active_turn(name)
    number = turn["turn"] if turn else a.get("turns") or 0
    paths = [
        directory / sub for sub in ("agent.json", "turn.active", "turn.wait", "runner.lock", "memory.md",
                                    "out", "out/read", "queue", "answers", "turns")
    ]
    if number:
        paths += [directory / "turns" / f"{number:04d}{suffix}" for suffix in (".meta.json", ".events.jsonl")]
    paths.append(agent_rules_path(name))
    if NAME_RE.fullmatch(a.get("group") or ""):
        paths.append(group_rules_path(a["group"]))
    return tuple(dashboard_stamp(path) for path in paths), bool(turn), bool(runner_pid(name))


def team_sig():
    project = PROJECTS / current_project()
    paths = [project / name for name in ("project.json", "policy.json", "RULES.md", "requests",
                                         "owner/out", "owner/out/read", "lead/out", "lead/out/read")]
    # Owner decisions replace request records. Include their file metadata as well as the directory.
    paths.extend(sorted(requests_dir().glob("R*.json")))
    return (tuple(dashboard_stamp(path) for path in paths),
            tuple((a["name"], agent_sig(a["name"], a)) for a in all_agents()))


CHAT_ROWS = 40
CHAT_BYTES = 200_000
CHAT_HEADER = ("turn", "started", "ended", "status", "backend", "model", "effort", "fresh_thread", "usage")


def chat_cursor(value):
    match = re.fullmatch(r"([1-9][0-9]{0,8}):([0-9]{1,9})", value)
    return tuple(map(int, match.groups())) if match else None


def chat_meta_paths(folder):
    paths = ((p.name.split(".", 1)[0], p) for p in folder.glob("*.meta.json"))
    return sorted((int(number), path) for number, path in paths if number.isdecimal())


def chat_rows(a, mp, meta, events, mode):
    transcript_turn(mp, meta, a, mode)
    attach_turn_events(a["name"], [meta], events)
    return [("messages", m) for m in meta.get("messages", [])] + [("entries", e) for e in meta["entries"]]


def dashboard_page(a, before=""):
    edge = chat_cursor(before) if before else None
    if before and edge is None:
        return None
    folder = agent_dir(a["name"]) / "turns"
    metas = chat_meta_paths(folder)
    event_paths = agent_event_paths(a["name"])
    page = []
    count, size = 0, 0
    older = first = None
    last = None
    end = float("inf")
    if edge:
        split = next((i for i, (number, _) in enumerate(metas) if number > edge[0]), len(metas))
        if split < len(metas):
            end = (read_json(metas[split][1]) or {}).get("started", float("inf")) - 1
        metas = metas[:split]
    for number, mp in reversed(metas):
        meta = read_json(mp)
        if not meta or "started" not in meta:
            continue
        header = {k: meta[k] for k in CHAT_HEADER if k in meta}
        header.update(turn=number, status=meta.get("status", "running"), entries=[], messages=[])
        if meta.get("error"):
            header["error"] = _short(meta["error"], 1000)
        if meta.get("changed"):
            header["changed"] = [_short(path, 300) for path in meta["changed"][:80]]
        if meta.get("breaches"):
            header["breaches"] = [
                dict(breach, what=_short(breach.get("what") or "", 300), why=_short(breach.get("why") or "", 300))
                for breach in meta["breaches"][:30]
            ]
        if len(json.dumps(header)) > 25_000:
            header.pop("changed", None)
            header.pop("breaches", None)
        # A cursor can start in the middle of a turn, including a running one.
        events = agent_events(a["name"], paths=event_paths, start=header["started"] - 1, end=end)
        rows = chat_rows(a, mp, meta, events, "preview")
        end = header["started"] - 1
        header_cost = len(json.dumps(header)) + 4
        ceiling = min(len(rows), edge[1]) if edge and edge[0] == number else len(rows)
        if not before and not page and not ceiling and header["status"] == "running":
            page.append(header)
            size += header_cost
        for index in range(ceiling - 1, -1, -1):
            kind, item = rows[index]
            key = f"{number}:{index}"
            item = dict(item, cursor=key)
            if kind == "entries" and (pics := entry_images(item, a)):
                item["images"] = pics
            cost = len(json.dumps(item)) + 2
            if cost > CHAT_BYTES // 2:
                # Keep a navigable preview even when a single message contains a large attachment or report.
                item = {k: item[k] for k in ("kind", "ts", "sender", "qid", "command", "name", "state", "cursor") if k in item}
                for field in ("text", "output", "command"):
                    if field in rows[index][1]:
                        item[field] = _short(rows[index][1][field], 1500)
                item["truncated"] = True
                cost = len(json.dumps(item)) + 2
            new_turn = not header["entries"] and not header["messages"]
            if count >= CHAT_ROWS or size + cost + (header_cost if new_turn else 0) > CHAT_BYTES - 100:
                older = first
                break
            if new_turn:
                page.append(header)
                size += header_cost
            header[kind].append(item)
            first = key
            if last is None:
                last = key
            count += 1
            size += cost
        if older:
            break
    for turn in page:
        turn["messages"].reverse()
        turn["entries"].reverse()
    return dict(turns=list(reversed(page)), before=older, first=first, last=last)


def dashboard_item(a, key):
    cursor = chat_cursor(key)
    if cursor is None:
        return None
    turn, index = cursor
    folder = agent_dir(a["name"]) / "turns"
    mp = folder / f"{turn:04d}.meta.json"
    meta = read_json(mp)
    if not meta or "started" not in meta:
        return None
    later = next((read_json(p) for number, p in chat_meta_paths(folder) if number > turn), None)
    end = later["started"] - 1 if later and "started" in later else float("inf")
    rows = chat_rows(a, mp, meta, agent_events(a["name"], start=meta["started"] - 1, end=end), "full")
    if index < len(rows):
        return dict(rows[index][1], cursor=key)
    return None


def chat_delta(previous, page):
    if previous is None:
        return page
    old = {item["cursor"]: item for turn in previous["turns"]
           for kind in ("messages", "entries") for item in turn[kind]}
    headers = {turn["turn"]: {k: v for k, v in turn.items() if k not in ("messages", "entries")}
               for turn in previous["turns"]}
    turns = []
    for turn in page["turns"]:
        header = {k: v for k, v in turn.items() if k not in ("messages", "entries")}
        changed = {kind: [item for item in turn[kind] if old.get(item["cursor"]) != item]
                   for kind in ("messages", "entries")}
        if any(changed.values()) or headers.get(turn["turn"]) != header:
            turns.append(dict(header, **changed))
    return dict(page, turns=turns, delta=True)


class DashboardSnapshots:
    """Share the latest build per project and feed. The lock only protects the cache maps."""

    def __init__(self):
        self.lock = threading.Lock()
        self.values = {}
        self.building = set()

    def get(self, key, signature, build, refresh=None, ttl=None):
        with self.lock:
            previous = self.values.get(key)
            if previous and previous[0] == signature and time.monotonic() < previous[2]:
                return previous[1]
            if key in self.building:
                return previous[1] if previous else None
            self.building.add(key)
        try:
            data = build()
            deadline = refresh(data) if refresh else time.monotonic() + ttl if ttl else float("inf")
            with self.lock:
                self.values[key] = (signature, data, deadline)
                if len(self.values) > 256:
                    del self.values[next(iter(self.values))]
            return data
        finally:
            with self.lock:
                self.building.remove(key)


def api(path, q):
    def one(k, d=""):
        return (q.get(k) or [d])[0]
    if path == "/api/projects":
        out = []
        for p in all_projects():
            use_project(p["id"])
            ags = all_agents()
            active = sum(1 for a in ags if active_turn(a["name"]) or
                         (runner_pid(a["name"]) and state_of(a, dashboard=(None, (), {}))[0] == "starting"))
            out.append(dict(p, agents=len(ags), running=active,
                            waiting=sum(len(dashboard_questions(a["name"])) for a in ags)))
        return out
    pid = one("project")
    if not NAME_RE.match(pid) or not (PROJECTS / pid / "project.json").exists():
        return None
    use_project(pid)
    if path == "/api/state":
        return dict(now=time.time(), project=dict(project_info(), rules=read_text(rules_path())), controls=CONTROLS,
                    policy=policy(), requests=[{k: v for k, v in r.items() if k != "action"} for r in all_requests()[-25:]],
                    agents=[api_agent_summary(a) for a in all_agents()], events=recent_events())
    if path == "/api/agent":
        name = one("name")
        if not NAME_RE.match(name) or not (agent_dir(name) / "agent.json").exists():
            return None
        a = load_agent(name)
        if one("item"):
            return dashboard_item(a, one("item"))
        if one("view") == "chat" or one("before"):
            return dashboard_page(a, one("before"))
        ans = agent_dir(name) / "answers"
        qs = [dict(qid=k, text=ev["text"], ts=ev["ts"], answer=(read_json(ans / f"{k}.json") or {}).get("text"))
              for k, ev in sorted(questions(name).items(), key=lambda kv: kv[1]["ts"])]
        if one("view") == "info":
            prompt = ""
            for mp in sorted((agent_dir(name) / "turns").glob("*.meta.json"), reverse=True):
                if (read_json(mp) or {}).get("fresh_thread"):
                    prompt = read_text(mp.with_name(mp.name.replace(".meta.json", ".prompt.md")))
                    break
            return dict(memory=read_text(agent_dir(name) / "memory.md"), questions=qs, full_prompt=prompt)
        n = one("turns", "8")
        return dict(now=time.time(), agent=api_agent_summary(a),
                    turns=transcript(name, last=None if n == "all" else int(n)),
                    total_turns=a.get("turns", 0), memory=read_text(agent_dir(name) / "memory.md"),
                    questions=qs)
    if path == "/api/specs":
        return specs_overview()
    if path == "/api/spec":
        return spec_detail(one("kind", "change"), one("id"))
    if path == "/api/graphs":
        return dict(graphs=[graph_view(g, summary=one("view") == "summary") for g in all_graphs()])
    if path == "/api/graph-task":
        gid, nid = one("graph"), one("node")
        g = read_json(graph_path(gid)) if NAME_RE.fullmatch(gid) else None
        n = g["nodes"].get(nid) if g else None
        if n is None:
            return None
        creates_agents = autopilot_creates_agents(project_info())
        agents = {a["name"] for a in all_agents()} if not creates_agents else set()
        return graph_dashboard_node(g, n, agents, creates_agents)
    if path == "/api/overview":
        return overview()
    if path == "/api/artifacts":
        return dict(artifacts=[{k: v for k, v in a.items() if k != "text"} for a in all_artifacts()])
    return None


def cmd_serve(args):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlparse, parse_qs, unquote
    global CONTROLS
    CONTROLS = not getattr(args, "read_only", False)
    dist = TOOL_DIR / "ui" / "dist"
    lock = threading.Lock()         # Serialize owner actions and their captured output.
    snapshots = DashboardSnapshots()
    stop = HOME / f"server-{os.getpid()}.stop"
    reason = "serve loop ended"

    def project_snapshot(kind, pid, build):
        if not NAME_RE.fullmatch(pid) or not (PROJECTS / pid / "project.json").is_file():
            return None
        use_project(pid)
        if kind == "state":
            signature = snapshots.get((pid, "team-signature", ""), None, team_sig, ttl=0.5)
            refresh = lambda state: quiet_refresh_at(state["agents"])
        else:
            signature = (graphs_sig(), tuple(sorted(a["name"] for a in all_agents() if active_turn(a["name"]))))
            refresh = None
        if signature is None:
            return build()
        result = snapshots.get((pid, kind, ""), signature, build, refresh)
        # A cold GET can build independently if a stream is already building this feed.
        return result if result is not None else build()

    class Server(ThreadingHTTPServer):
        daemon_threads = True

        def service_actions(self):
            nonlocal reason
            if stop.exists():
                reason = "team app --stop"
                raise KeyboardInterrupt

        def handle_error(self, request, address):
            diagnostic("server", "request exception", level=logging.ERROR, error=sys.exc_info()[1])

    class H(BaseHTTPRequestHandler):
        def handle(self):
            _request.project, _request.agents, _request.actor = None, None, None
            try:
                super().handle()
            finally:
                del _request.project, _request.agents, _request.actor

        def log_message(self, *a):
            pass

        def out(self, body, ctype, code=200, extra=()):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def stream(self, q):
            """Server-sent events: the team's state, and one agent's thread, pushed as they change."""
            pid = (q.get("project") or [""])[0]
            name = (q.get("agent") or [""])[0]
            if not NAME_RE.match(pid) or not (PROJECTS / pid / "project.json").exists():
                return self.out(b'{"error":"not found"}', "application/json", 404)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            want = {w for w in (q.get("want") or [""])[0].split(",") if w in ("specs", "graphs", "overview")}
            seen, slow = {}, 0.0
            beat = time.time()
            use_project(pid)

            def snapshot(kind, signature, build, refresh=None, agent=""):
                data = snapshots.get((pid, kind, agent), signature, build, refresh)
                if data is None or seen.get(kind) is data:
                    return None
                seen[kind] = data
                return data

            previous_page = None
            while True:
                try:
                    more = {}
                    # Flush the selected chat before building project-wide state.
                    if NAME_RE.fullmatch(name) and (agent_dir(name) / "agent.json").is_file():
                        turns = (q.get("turns") or [""])[0]
                        sig = agent_sig(name)

                        def agent_snapshot():
                            if turns:
                                return api("/api/agent", {"project": [pid], "name": [name], "turns": [turns]})
                            a = load_agent(name)
                            return dict(agent=api_agent_summary(a), total_turns=a.get("turns", 0),
                                        page=dashboard_page(a))

                        detail = snapshot("agent", (sig, turns), agent_snapshot,
                                          lambda data: quiet_refresh_at([data["agent"]]), agent=(name, turns))
                        if detail is not None:
                            if not turns:
                                page = detail["page"]
                                detail = dict(detail, page=chat_delta(previous_page, page))
                                previous_page = page
                            body = json.dumps(detail)
                            self.wfile.write(f"event: agent\ndata: {body}\n\n".encode())
                            self.wfile.flush()
                            beat = time.time()
                    tsig = snapshots.get((pid, "team-signature", ""), None, team_sig, ttl=0.5)
                    if tsig is not None:
                        more["state"] = snapshot("state", tsig, lambda: api("/api/state", {"project": [pid]}),
                                                 lambda state: quiet_refresh_at(state["agents"]))
                    if want and time.monotonic() - slow >= 1:
                        slow = time.monotonic()
                        ssig = specs_sig() if want & {"specs", "overview"} else None
                        gsig = graphs_sig()
                        busy = tuple(sorted(a["name"] for a in all_agents() if active_turn(a["name"])))
                        if "specs" in want:
                            more["specs"] = snapshot("specs", (ssig, gsig, busy), specs_overview)
                        if "graphs" in want:
                            more["graphs"] = snapshot("graphs", (gsig, busy),
                                                      lambda: api("/api/graphs", {"project": [pid], "view": ["summary"]}))
                        if "overview" in want and tsig is not None:
                            more["overview"] = snapshot("overview", (tsig, ssig, gsig), overview)
                    for kind, data in more.items():
                        if data is not None:
                            body = json.dumps(data)
                            self.wfile.write(f"event: {kind}\ndata: {body}\n\n".encode())
                            beat = time.time()
                except SystemExit:
                    return
                except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
                    if isinstance(e, (BrokenPipeError, ConnectionError)):
                        raise
                    diagnostic("server", "snapshot read failed", level=logging.DEBUG, error=e)
                if time.time() - beat > 15:
                    self.wfile.write(b": keep-alive\n\n")
                    beat = time.time()
                self.wfile.flush()
                time.sleep(0.4)

        def picture(self, q):
            """An image an agent made or was given, for the chat. Nothing else is served from disk."""
            pid, name, path = ((q.get(k) or [""])[0] for k in ("project", "agent", "path"))
            try:
                if not NAME_RE.match(pid) or not NAME_RE.match(name):
                    raise SystemExit
                use_project(pid)
                a = load_agent(name)
                p = image_ok(a, path)
                if not p:                 # or one the lead attached to a message
                    given = {str(Path(i).resolve()) for mp in (agent_dir(name) / "turns").glob("*.meta.json")
                             for m in (read_json(mp) or {}).get("messages") or [] for i in m.get("images") or []}
                    cand = Path(path).resolve()
                    p = cand if str(cand) in given and cand.is_file() and cand.suffix.lower() in IMAGE_EXT else None
                if not p and read_by_agent(a, path):         # or one it opened with a tool, wherever it is
                    cand = Path(path).resolve()
                    p = cand if cand.is_file() and cand.suffix.lower() in IMAGE_EXT else None
            except (SystemExit, OSError):
                p = None
            if not p:
                return self.out(b"not found", "text/plain", 404)
            ctype = "image/svg+xml" if p.suffix.lower() == ".svg" else (mimetypes.guess_type(p.name)[0] or "image/png")
            self.out(p.read_bytes(), ctype, extra=(("Content-Security-Policy", "sandbox; default-src 'none'; style-src 'unsafe-inline'"),))

        def artifact(self, path):
            """A file of an artifact, for the preview. Served as a sandboxed document: its scripts run
            without this site's origin, so a page somebody designed cannot use the controls below."""
            bits = [unquote(x) for x in path.split("/") if x]          # api, artifact, project, id, file...
            f = None
            if len(bits) >= 5 and NAME_RE.match(bits[2]) and NAME_RE.match(bits[3]):
                base = (PROJECTS / bits[2] / "artifacts" / bits[3]).resolve()
                cand = (base / "preview.png" if bits[4:] == ["preview.png"] else base / "files" / Path(*bits[4:])).resolve()
                if _inside(cand, base) and cand.is_file():
                    f = cand
            if not f:
                return self.out(b"not found", "text/plain", 404)
            ctype = "image/svg+xml" if f.suffix.lower() == ".svg" else (mimetypes.guess_type(f.name)[0] or "application/octet-stream")
            self.out(f.read_bytes(), ctype, extra=(("Content-Security-Policy", "sandbox allow-scripts"),
                                                   ("X-Content-Type-Options", "nosniff")))

        def trusted(self):
            """Only this dashboard's own page may act: a request from another site, or one that
            reached this server under another name, is refused."""
            mine = {f"127.0.0.1:{args.port}", f"localhost:{args.port}"}
            host, origin = self.headers.get("Host", ""), self.headers.get("Origin")
            if host not in mine or not self.headers.get("Content-Type", "").startswith("application/json"):
                return False
            if origin is not None and origin not in {f"http://{h}" for h in mine}:
                return False
            return self.headers.get("Sec-Fetch-Site", "same-origin") == "same-origin"

        def do_POST(self):
            u = urlparse(self.path)
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 < size <= 1_000_000:
                    self.close_connection = True
                    return self.out(b'{"ok":false,"text":"too large"}', "application/json", 413)
                body = self.rfile.read(size)        # read before answering, so a refusal is an answer, not a reset
                if u.path != "/api/act":
                    return self.out(b'{"error":"not found"}', "application/json", 404)
                if not CONTROLS:
                    diagnostic("server", "dashboard action refused", reason="read-only")
                    return self.out(b'{"ok":false,"text":"This dashboard was started read-only."}', "application/json", 403)
                if not self.trusted():
                    diagnostic("server", "dashboard action refused", reason="untrusted request")
                    return self.out(b'{"ok":false,"text":"refused"}', "application/json", 403)
                try:
                    req = json.loads(body.decode("utf-8"))
                    pid, action = str(req.get("project") or ""), str(req.get("action") or "")
                except (ValueError, AttributeError):
                    return self.out(b'{"ok":false,"text":"not JSON"}', "application/json", 400)
                log_dashboard_action(action, req)
                with lock:
                    set_actor("owner")
                    try:
                        if not NAME_RE.match(pid) or not (PROJECTS / pid / "project.json").exists():
                            raise Fail("no such project")
                        use_project(pid)
                        text, bad = owner_act(action, req)
                    except Fail as e:
                        text, bad = e.msg, True
                    except SystemExit:
                        text, bad = "that did not work", True
                    except Exception as e:
                        diagnostic("server", "dashboard action exception", level=logging.ERROR, error=e)
                        text, bad = f"{type(e).__name__}: {e}", True
                    finally:
                        set_actor(None)
                text = re.sub(r"^team: ", "", text or "", flags=re.M)
                self.out(json.dumps(dict(ok=not bad, text=text)).encode(), "application/json", 400 if bad else 200)
            except (BrokenPipeError, ConnectionError):
                pass

        def do_GET(self):
            u = urlparse(self.path)
            try:
                if u.path == "/api/stream":
                    return self.stream(parse_qs(u.query))
                if u.path == "/api/file":
                    return self.picture(parse_qs(u.query))
                if u.path.startswith("/api/artifact/"):
                    return self.artifact(u.path)
                if u.path.startswith("/api/"):
                    try:
                        query = parse_qs(u.query)
                        pid = (query.get("project") or [""])[0]
                        if u.path == "/api/state":
                            data = project_snapshot("state", pid, lambda: api(u.path, query))
                        elif u.path == "/api/graphs" and query.get("view") == ["summary"]:
                            data = project_snapshot("graphs", pid, lambda: api(u.path, query))
                        else:
                            data = api(u.path, query)
                    except SystemExit:
                        data = None
                    if data is None:
                        return self.out(b'{"error":"not found"}', "application/json", 404)
                    return self.out(json.dumps(data).encode(), "application/json")
                rel = u.path.lstrip("/") or "index.html"
                f = (dist / rel).resolve()
                if not str(f).startswith(str(dist.resolve())) or not f.is_file():
                    f = dist / "index.html"
                if not f.is_file():
                    return self.out(b"The dashboard is not built yet: run `npm install` and `npm run build` in ui/.",
                                    "text/plain", 503)
                self.out(f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")
            except (BrokenPipeError, ConnectionError):
                pass

    mimetypes.add_type("text/javascript", ".js")
    srv = None
    previous = {}

    def interrupt(signum, frame):
        nonlocal reason
        reason = signal.Signals(signum).name
        raise KeyboardInterrupt

    try:
        srv = Server(("127.0.0.1", args.port), H)
        port = srv.server_port
        diagnostic("server", "server start", pid=os.getpid(), port=port, version=VERSION)
        print(f"team dashboard: http://127.0.0.1:{port}  ({'with controls' if CONTROLS else 'read-only'}; Ctrl+C to stop)", flush=True)
        for p in all_projects():
            print(f"  {p['name']}: http://127.0.0.1:{port}/p/{p['id']}", flush=True)
        if threading.current_thread() == threading.main_thread():
            for sig in (signal.SIGINT, signal.SIGTERM):
                previous[sig] = signal.signal(sig, interrupt)
        srv.serve_forever()
    except KeyboardInterrupt:
        if reason == "serve loop ended":
            reason = "KeyboardInterrupt"
    except Exception as e:
        reason = type(e).__name__
        diagnostic("server", "server exception", pid=os.getpid(), port=args.port, level=logging.ERROR, error=e)
        raise
    finally:
        if srv:
            srv.server_close()
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        stop.unlink(missing_ok=True)
        diagnostic("server", "server shutdown", pid=os.getpid(), reason=reason)


def log_dashboard_action(action, req):
    actions = {"answer", "send", "stop", "note", "spawn", "spec_stage", "spec_assign", "spec_task",
               "dag_done", "dag_skip", "dag_retry", "dag_brief", "dag_agent", "dag_autopilot",
               "rule_add", "policy_set", "request_approve", "request_deny"}
    targets = {}
    for key in ("project", "agent", "name", "qid", "change", "graph", "node", "request", "id", "group"):
        value = req.get(key)
        if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}", value):
            targets[key] = value
    diagnostic("server", "dashboard action", action=action if action in actions else "unknown", target=targets)


def _dashboard_up(port):
    """True if our dashboard answers on the port, False if nothing does, None if something else does."""
    import socket
    import urllib.request
    with socket.socket() as s:
        s.settimeout(0.5)
        if s.connect_ex(("127.0.0.1", port)) != 0:
            return False
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/projects", timeout=3) as r:
            return True if isinstance(json.loads(r.read()), list) else None
    except Exception:
        return None


DEFAULT_PORT = 8790


def _port_bindable(port):
    """True if a server could listen on 127.0.0.1:port now. Windows can reserve a port range (Hyper-V, Docker,
    WinNAT: `netsh int ipv4 show excludedportrange protocol=tcp`), and binding a reserved port fails with
    WinError 10013 even though nothing listens there."""
    import socket
    try:
        with socket.socket() as s:
            s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False


def _app_port(args, pidfile):
    """The port `team app` uses. An explicit --port is used as given. Otherwise: the server `team app` already started
    (server.json), then 8790, then the first free port from 18790 on."""
    if args.port is not None:
        if not _dashboard_up(args.port) and not _port_bindable(args.port):
            die(f"port {args.port} cannot be used: another program holds it or the system reserved it; "
                f"pass another --port, or leave --port out to pick a free one")
        return args.port
    info = read_json(pidfile) or {}
    if pid_alive(info.get("pid")) and isinstance(info.get("port"), int) and _dashboard_up(info["port"]):
        return info["port"]
    if _dashboard_up(DEFAULT_PORT) or _port_bindable(DEFAULT_PORT):
        return DEFAULT_PORT
    for port in range(DEFAULT_PORT + 10000, DEFAULT_PORT + 10100):
        if _port_bindable(port):
            print(f"port {DEFAULT_PORT} cannot be used (another program holds it or the system reserved it); "
                  f"using {port}", flush=True)
            return port
    die(f"no free port for the dashboard near {DEFAULT_PORT} or {DEFAULT_PORT + 10000}; pass --port N")


def cmd_app(args):
    """Open the dashboard: start its server if it is not running, build the page once if needed."""
    import webbrowser
    pidfile = HOME / "server.json"
    port = None if args.stop else _app_port(args, pidfile)
    if args.stop:
        info = read_json(pidfile) or {}
        if pid_alive(info.get("pid")):
            stop = HOME / f"server-{info['pid']}.stop"
            atomic_write(stop, "")
            for _ in range(20):
                if not pid_alive(info["pid"]):
                    break
                time.sleep(0.15)
            else:
                kill_tree(info["pid"])
                stop.unlink(missing_ok=True)
                diagnostic("server", "server shutdown requested", pid=info["pid"], reason="forced by team app --stop")
            print("dashboard server stopped")
        else:
            print("no dashboard server started by `team app` is running")
        pidfile.unlink(missing_ok=True)
        return
    up = _dashboard_up(port)
    if up is None:
        die(f"port {port} is used by another program; pass --port N")
    if not up:
        ui = TOOL_DIR / "ui"
        if not (ui / "dist" / "index.html").exists():
            npm = shutil.which("npm")
            if not npm:
                die("the dashboard has not been built and npm is not installed (install Node 20+, then run this again)")
            print("Building the dashboard (first run only) ...", flush=True)
            for step in (["install", "--no-fund", "--no-audit"], ["run", "build"]):
                if subprocess.run([npm] + step, cwd=str(ui)).returncode != 0:
                    die("building the dashboard failed; see the output above")
        HOME.mkdir(parents=True, exist_ok=True)
        cmd = [sys.executable, str(TOOL_DIR / "team.py"), "serve", "--port", str(port)] + (["--read-only"] if args.read_only else [])
        kw = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=str(HOME))
        if os.name == "nt":
            try:
                proc = subprocess.Popen(cmd, creationflags=NO_WINDOW | 0x00000200 | 0x01000000, **kw)
            except OSError:
                proc = subprocess.Popen(cmd, creationflags=NO_WINDOW | 0x00000200, **kw)
        else:
            proc = subprocess.Popen(cmd, start_new_session=True, **kw)
        atomic_write(pidfile, json.dumps(dict(pid=proc.pid, port=port, started=time.time())))
        for _ in range(40):
            if _dashboard_up(port):
                break
            time.sleep(0.25)
        else:
            die(f"the server did not come up; see {diagnostic_path('server')}")
        print(f"dashboard server started (stop it with: team app --stop)")
    url = f"http://127.0.0.1:{port}" + (f"/p/{args.project}" if getattr(args, "project", None) else "")
    print(url)
    if not args.no_browser:
        webbrowser.open(url)


# -------------------------------------------------------------------- main

@lru_cache(maxsize=1)
def cli_parser():
    p = argparse.ArgumentParser(prog="team", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-p", "--project", help="project id")
    sub = p.add_subparsers(dest="cmd", required=True)

    def text_cmd(name, fn, agent_side=False):
        s = sub.add_parser(name)
        s.add_argument("text", nargs="*")
        s.add_argument("--file")
        if agent_side:
            s.add_argument("--as", dest="as_agent")
        s.set_defaults(fn=fn)
        return s

    s = sub.add_parser("project")
    s.add_argument("action", choices=("add", "list", "rules", "set"))
    s.add_argument("id", nargs="?")
    s.add_argument("--root")
    s.add_argument("--name")
    s.add_argument("--default-model", help="set: model for new Codex agents when the lead names none")
    s.add_argument("--default-claude-model", help="set: model for new Claude agents when the lead names none")
    s.add_argument("--default-antigravity-model", help="set: model for new Antigravity agents when the lead names none")
    s.add_argument("--default-effort", choices=EFFORTS)
    s.add_argument("--max-running", type=int, help="set: how many agents may run a turn at once")
    creation = s.add_mutually_exclusive_group()
    creation.add_argument("--autopilot-creates-agents", nargs="?", const=True, type=on_off,
                          help="set: whether autopilot creates missing agents (on or off, default on)")
    creation.add_argument("--no-autopilot-creates-agents", action="store_false", dest="autopilot_creates_agents")
    s.set_defaults(autopilot_creates_agents=None)
    s.add_argument("--group-cap", action="append", metavar="NAME=N",
                   help="set: cap concurrent turns in a group (repeatable, 0 removes a cap)")
    s.add_argument("--token-budget", type=int, help="set: stop starting turns once the project has used this many tokens (0: no limit)")
    s.add_argument("--turn-timeout", type=float, help="set: stop a turn that runs longer than this many minutes (0: no limit)")
    s.add_argument("--openspec-dir", help="set: the OpenSpec folder, relative to the project root (default: openspec)")
    s.add_argument("--codex-tool-output-tokens", type=int,
                   help="set: keep at most this many tokens of each tool output in a Codex agent's thread (0: Codex's default)")
    s.add_argument("--agent-env", action="append", metavar="KEY=VALUE",
                   help="set: an environment variable for every agent's turns (repeatable; KEY= removes it)")
    s.add_argument("--codex-compact-tokens", type=int,
                   help="set: compact a Codex agent's thread once it holds this many tokens (0: Codex's default)")
    s.add_argument("--backends", help="set: which backends may be used, e.g. codex or codex,claude")
    s.set_defaults(fn=cmd_project, no_project=True)

    s = sub.add_parser("spawn")
    s.add_argument("name")
    s.add_argument("text", nargs="*")
    s.add_argument("--file")
    s.add_argument("--role")
    s.add_argument("--backend", default="codex", choices=BACKENDS)
    s.add_argument("--cwd")
    s.add_argument("--model")
    s.add_argument("--effort", choices=EFFORTS)
    s.add_argument("--sandbox", default="workspace-write", choices=SANDBOXES)
    s.add_argument("--network", action="store_true", help="allow network inside the sandbox")
    s.add_argument("--add-dir", action="append", help="extra writable folder (repeatable)")
    s.add_argument("--read-dir", action="append", metavar="DIR",
                   help="a folder the agent may read but not write (repeatable; Antigravity needs it outside its workspace)")
    s.add_argument("--mcp", action="append", help="keep this MCP server from the Codex config enabled")
    s.add_argument("--mcp-tool", action="append", metavar="SERVER/TOOL",
                   help="allow only these tools of a server (repeatable)")
    s.add_argument("--group", help="a label to group agents by (a squad, a feature)")
    s.add_argument("--worktree", nargs="?", const="", metavar="BRANCH",
                   help="give the agent its own git worktree of the project (branch team/NAME unless named)")
    s.add_argument("--turn-timeout", type=float, metavar="MIN", help="stop a turn of this agent after this many minutes")
    s.add_argument("--direct", action="store_true",
                   help="an agent only the lead triggers: rules/direct.md in place of the team's rules, one long thread, no turn "
                        "limit, its own tab on the dashboard")
    s.add_argument("--rules", metavar="FILE", help="rules for this agent alone, on top of the project's and its group's")
    s.add_argument("--rule", action="append", metavar="TEXT", help="one rule for this agent alone (repeatable)")

    def limit_flags(s):
        s.add_argument("--allow-path", action="append", metavar="PATH", help="it may change files only here (repeatable)")
        s.add_argument("--deny-path", action="append", metavar="PATH", help="it must not change this file or folder (repeatable)")
        s.add_argument("--deny-command", action="append", metavar="CMD", help="it must not run this, e.g. \"git push\" (repeatable)")
        s.add_argument("--token-budget", type=int, metavar="N", help="tokens it may use in total (0: no limit)")
        s.add_argument("--max-turns", type=int, metavar="N", help="turns it may have in total (0: no limit)")
        s.add_argument("--on-breach", choices=("flag", "stop"), help="a forbidden command is reported (flag), or ends the turn (stop)")
    limit_flags(s)

    def handover(s):
        s.add_argument("--context", action="append", metavar="FILE",
                       help="a text file handed over as background with the message (repeatable)")
        s.add_argument("--context-from", action="append", metavar="AGENT[:N]",
                       help="hand over another agent's last report, or its last N (repeatable)")
        s.add_argument("--image", action="append", metavar="FILE", help="attach a picture (repeatable)")
        s.add_argument("--artifact", action="append", metavar="ID_OR_PATH",
                       help="hand over an artifact: a design, prototype or document as a file or folder, "
                            "or the id of one already added (repeatable)")
    handover(s)
    s.set_defaults(fn=cmd_spawn)

    s = sub.add_parser("send")
    s.add_argument("name")
    s.add_argument("text", nargs="*")
    s.add_argument("--file")
    handover(s)
    s.set_defaults(fn=cmd_send)
    s = sub.add_parser("rules", help="the rules of one agent or one group: show, --add TEXT, --file F, --clear")
    s.add_argument("name", nargs="?")
    s.add_argument("--group")
    s.add_argument("--add", metavar="TEXT")
    s.add_argument("--file", help="replace them with this file")
    s.add_argument("--clear", action="store_true")
    s.set_defaults(fn=cmd_rules)
    s = sub.add_parser("limit", help="what the tool holds one agent to: paths, commands, tokens, turns")
    s.add_argument("name")
    limit_flags(s)
    s.add_argument("--clear", action="store_true", help="drop its limits first")
    s.set_defaults(fn=cmd_limit)
    s = sub.add_parser("policy", help="the owner's ceiling on what the lead may grant (only the owner changes it)")
    s.add_argument("--max-sandbox", choices=SANDBOXES)
    s.add_argument("--network", choices=("on", "off"), help="whether the lead may give agents network access")
    s.add_argument("--max-agents", type=int)
    s.add_argument("--models", help="comma-separated patterns of models the lead may use, e.g. \"gpt-6.2-*,haiku\"")
    s.add_argument("--owner", action="store_true", help="the owner told you to make exactly this change")
    s.set_defaults(fn=cmd_policy)
    s = sub.add_parser("requests", help="what waits for the owner's decision; approve ID / deny ID are the owner's")
    s.add_argument("action", nargs="?", default="list", choices=("list", "approve", "deny"))
    s.add_argument("id", nargs="?")
    s.add_argument("--note")
    s.add_argument("--owner", action="store_true", help="the owner told you to decide this request this way")
    s.set_defaults(fn=cmd_requests)
    s = sub.add_parser("broadcast", help="the same message to every agent, or to one group")
    s.add_argument("text", nargs="*")
    s.add_argument("--file")
    s.add_argument("--group")
    s.set_defaults(fn=cmd_broadcast)
    s = sub.add_parser("model", help="switch the model (and thinking level) of an existing agent; it keeps its thread")
    s.add_argument("name")
    s.add_argument("model")
    s.add_argument("--effort", choices=EFFORTS)
    s.set_defaults(fn=cmd_set)
    s = sub.add_parser("answer")
    s.add_argument("name")
    s.add_argument("qid")
    s.add_argument("text", nargs="*")
    s.add_argument("--file")
    s.add_argument("--later", action="store_true", help="record the answer without waking the agent")
    s.set_defaults(fn=cmd_answer)

    s = sub.add_parser("list")
    s.add_argument("--group")
    s.set_defaults(fn=cmd_list)
    sub.add_parser("status", help="agents, questions, specs, work graphs and tokens on one screen").set_defaults(fn=cmd_status)
    s = sub.add_parser("inbox")
    s.add_argument("--peek", action="store_true")
    s.set_defaults(fn=cmd_inbox)
    s = sub.add_parser("logs", help="tail the tool's diagnostic logs")
    s.add_argument("kind", nargs="?", default="server", choices=("server", "runner", "dag"))
    s.add_argument("-n", "--lines", type=int, default=20)
    s.add_argument("-f", "--follow", action="store_true")
    s.set_defaults(fn=cmd_logs, no_project=True, wait_seconds=0)
    s = sub.add_parser("wait")
    s.add_argument("--timeout", type=int, default=3000)
    s.set_defaults(fn=cmd_wait)
    s = sub.add_parser("log")
    s.add_argument("name")
    s.add_argument("--turn", type=int)
    s.add_argument("--all", action="store_true")
    s.add_argument("--verbose", action="store_true")
    s.set_defaults(fn=cmd_log)
    for n, fn in (("last", cmd_last), ("stop", cmd_stop), ("reset", cmd_reset), ("rm", cmd_rm)):
        s = sub.add_parser(n)
        s.add_argument("name")
        s.set_defaults(fn=fn)
    s = sub.add_parser("set")
    s.add_argument("name")
    s.add_argument("--model")
    s.add_argument("--effort", choices=DIRECT_EFFORTS)
    s.add_argument("--sandbox", choices=SANDBOXES)
    s.add_argument("--cwd")
    s.add_argument("--role")
    s.add_argument("--group")
    s.add_argument("--turn-timeout", type=float, metavar="MIN")
    s.add_argument("--network", choices=("on", "off"))
    s.add_argument("--read-dir", action="append", metavar="DIR",
                   help="a folder the agent may read but not write (repeatable; Antigravity needs it outside its workspace)")
    s.add_argument("--no-read-dirs", action="store_true", help="remove every read-only folder")
    s.add_argument("--add-dir", action="append", metavar="DIR",
                   help="an extra writable folder (repeatable), for example a worktree's shared git folder so the agent can commit")
    s.add_argument("--mcp", action="append", metavar="NAME", help="let the agent use this MCP server (repeatable)")
    s.add_argument("--mcp-tool", action="append", metavar="SERVER/TOOL",
                   help="allow only these tools of a server (repeatable), for example gitlab/gitlab_get_commit for read-only use")
    s.add_argument("--no-mcp-tools", action="store_true", help="remove every tool allow-list")
    s.add_argument("--ui-check", choices=("on", "off"),
                   help="the ui_check MCP tool: Playwright screenshots and the admin checks in its clone, outside its sandbox")
    s.add_argument("--auto-review", choices=("on", "off"),
                   help="commands that need to leave the sandbox: each judged by Codex's reviewer with rules/auto-review.md "
                        "(direct Codex agents; off = refused)")
    s.add_argument("--test-db", choices=("on", "off"),
                   help="the test_db MCP tool: its own local test database, made and removed outside its sandbox")
    s.set_defaults(fn=cmd_set)
    s = sub.add_parser("memory")
    s.add_argument("name")
    s.add_argument("--add")
    s.set_defaults(fn=cmd_memory)
    s = sub.add_parser("spec", help="OpenSpec changes and specs: init, list, show, new, update, task, stage, assign, claim, validate, archive, retire")
    s.add_argument("action")
    s.add_argument("names", nargs="*")
    s.add_argument("--json", action="store_true")
    s.add_argument("--type", choices=("change", "spec"))
    s.add_argument("--title")
    s.add_argument("--why")
    s.add_argument("--what", action="append", help="new/update: one thing that changes (repeatable)")
    s.add_argument("--capability", action="append", help="new/update: a capability it adds or changes (repeatable)")
    s.add_argument("--task", action="append", help="new/update: an implementation task (repeatable)")
    s.add_argument("--requirements", dest="requirements_file", metavar="FILE",
                   help="new/update: a JSON array of requirements, with the same fields as spec_create")
    s.add_argument("--assign", metavar="AGENT", help="new: who owns it")
    s.add_argument("--undo", action="store_true", help="task: untick")
    s.add_argument("--force", action="store_true", help="archive: even with unticked tasks or missing requirements")
    s.add_argument("--note")
    s.add_argument("--as", dest="as_agent")
    s.set_defaults(fn=cmd_spec)
    s = sub.add_parser("dag", help="work graphs: new, add, link, unlink, rm, set, done, retry, skip, claim, show, list, next, start, pause")
    s.add_argument("action")
    s.add_argument("names", nargs="*")
    s.add_argument("-g", "--graph", help='graph id (default "main")')
    s.add_argument("--title")
    s.add_argument("--desc")
    s.add_argument("--file", help="add: the task's brief; new: a graph as JSON ({title, nodes: [{id, title, deps, agent, ...}]})")
    s.add_argument("--dep", action="append", help="add: a task that must be done first (repeatable)")
    s.add_argument("--agent", help="the agent that does the task")
    s.add_argument("--spec", help="the OpenSpec change the task implements")
    s.add_argument("--retries", type=int, help="times to retry a failed turn")
    s.add_argument("--status", choices=NODE_STATUS)
    s.add_argument("--note")
    s.add_argument("--result")
    s.add_argument("--auto-accept", action="store_true", help="new: a finished turn makes its task done without the lead's check")
    s.add_argument("--accept", choices=("harness", "manual"), help="new/set: graph report acceptance mode")
    s.add_argument("--exclusive", action=argparse.BooleanOptionalAction,
                   help="add/set: run this task alone across the project's work graphs")
    s.add_argument("--from-spec", metavar="CHANGE", help="new: one task per task group of this OpenSpec change")
    output = s.add_mutually_exclusive_group()
    output.add_argument("--summary", action="store_true", help="show: state counts by area and spec change")
    output.add_argument("--all", action="store_true", help="show: list every task, even in a large graph")
    s.add_argument("--json", action="store_true")
    s.add_argument("--as", dest="as_agent")
    s.add_argument("--backend", choices=BACKENDS, help="how to create the task's agent if it does not exist yet")
    s.add_argument("--model")
    s.add_argument("--effort", choices=EFFORTS)
    s.add_argument("--sandbox", choices=SANDBOXES)
    s.add_argument("--role")
    s.add_argument("--cwd")
    s.add_argument("--network", action="store_true")
    s.add_argument("--group")
    s.add_argument("--worktree", nargs="?", const=True, metavar="BRANCH")
    s.add_argument("--turn-timeout", type=float, metavar="MIN")
    s.add_argument("--artifact", action="append", metavar="ID_OR_PATH", help="add: an artifact its agent gets with the brief")
    s.set_defaults(fn=cmd_dag)
    s = sub.add_parser("artifact", help="designs, prototypes and documents to hand to agents: add, list, show, rm")
    s.add_argument("action")
    s.add_argument("names", nargs="*")
    s.add_argument("--name", help="add: its id (default: from the file or folder name)")
    s.add_argument("--title")
    s.add_argument("--note", help="add: what the agent should know about it")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_artifact)
    s = sub.add_parser("mcp", help="the MCP server with these commands as tools (stdio); `team mcp config` shows how to add it")
    s.add_argument("action", nargs="?", default="serve", choices=("serve", "config"))
    s.set_defaults(fn=cmd_mcp, no_project=True)
    s = sub.add_parser("skill")
    s.add_argument("action", choices=("show", "install"))
    s.add_argument("--dir", help="install into this project instead of the user's skill folders")
    s.set_defaults(fn=cmd_skill, no_project=True)
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=DEFAULT_PORT)
    s.add_argument("--read-only", action="store_true", help="a dashboard that only shows: no controls")
    s.set_defaults(fn=cmd_serve, no_project=True)
    s = sub.add_parser("app", help="open the dashboard, starting its server if needed")
    s.add_argument("--port", type=int, default=None,
                   help="default: the running dashboard's port, else 8790, else the first free port from 18790")
    s.add_argument("--stop", action="store_true", help="stop the server that `team app` started")
    s.add_argument("--read-only", action="store_true", help="start the dashboard without controls")
    s.add_argument("--no-browser", action="store_true")
    s.set_defaults(fn=cmd_app, no_project=True)

    s = text_cmd("ask", cmd_ask, agent_side=True)
    s.add_argument("--wait", type=int, default=0, help="seconds to wait for the answer")
    text_cmd("note", cmd_note, agent_side=True)
    text_cmd("remember", cmd_remember, agent_side=True)
    s = sub.add_parser("tell")
    s.add_argument("to")
    s.add_argument("text", nargs="*")
    s.add_argument("--file")
    s.add_argument("--as", dest="as_agent")
    s.set_defaults(fn=cmd_tell)
    s = sub.add_parser("agents")
    s.add_argument("--as", dest="as_agent")
    s.set_defaults(fn=cmd_agents)
    s = sub.add_parser("whoami")
    s.add_argument("--as", dest="as_agent")
    s.set_defaults(fn=cmd_whoami)
    s = sub.add_parser("ui-check", help="run a fixed UI check in an agent's clone (agents use the ui_check MCP tool)")
    s.add_argument("check", choices=UI_CHECKS)
    s.add_argument("--spec", help="screenshots or ui_browser: a spec file relative to apps/admin or packages/ui")
    s.add_argument("--grep", help="screenshots: a test title filter")
    s.add_argument("--config", help="screenshots: a Playwright config file in apps/admin")
    s.add_argument("--worktree", help="run in <clone>/.worktrees/<name> instead of the clone's root")
    s.add_argument("--as", dest="as_agent")
    s.add_argument("--dry-run", action="store_true", help="print the command and folder without running it")
    s.set_defaults(fn=cmd_ui_check)
    s = sub.add_parser("_run")
    s.add_argument("name")
    s.set_defaults(fn=cmd_run)
    s = sub.add_parser("_detach")
    s.add_argument("name")
    s.set_defaults(fn=lambda a: None if runner_pid(a.name) else spawn_runner(a.name, dict(os.environ)))

    return p


AGENT_ACTIONS = {
    "spec": {"list", "show", "new", "update", "task", "stage", "claim", "validate"},
    "dag": {"list", "show", "next", "add", "set", "link", "unlink", "claim"},
    "artifact": {"list", "show"},
    "mcp": {"serve"},
}


def agent_command_refusal(args, name, project):
    cmd = args.cmd
    action = getattr(args, "action", None)
    if args.project and args.project != project:
        return "selecting another project is a lead command"
    if getattr(args, "as_agent", None) not in (None, name):
        return "acting as another agent is a lead command"
    if cmd in ("ask", "note", "tell", "remember", "agents", "whoami"):
        return None
    if cmd in ("log", "last", "memory") and args.name == name and getattr(args, "add", None) is None:
        return None
    if cmd in AGENT_ACTIONS and action in AGENT_ACTIONS[cmd]:
        if cmd == "spec" and action == "new" and args.assign is not None:
            return "assigning a change is a lead command"
        if cmd == "dag":
            if args.accept is not None:
                return "changing graph acceptance is a lead command"
            if args.network or (action == "set" and (args.spec is not None or args.retries is not None)):
                return "those graph options are lead commands"
            if action == "claim" and any(getattr(args, k) is not None
                                         for k in ("title", "agent", "result", "spec", "desc", "retries")):
                return "editing a task while claiming it is a lead command"
        return None
    return f"team {cmd}" + (f" {action}" if action else "") + " is a lead command"


def parse_cli(argv=None):
    parser = cli_parser()
    args, rest = parser.parse_known_args(argv)
    if rest and args.cmd == "dag" and args.action == "reaccept" and all(NAME_RE.fullmatch(x) for x in rest):
        args.names.extend(rest)
    elif rest:
        parser.error("unrecognized arguments: " + " ".join(rest))
    return args


def main():
    args = parse_cli()
    name = os.environ.get("TEAM_AGENT")
    if not getattr(args, "no_project", False):
        if name:
            # Match agent MCP calls. Explicit project selection belongs to the lead.
            resolve_project(None)
        else:
            resolve_project(args.project)
    if not name or (args.cmd == "mcp" and args.action == "serve"):
        return args.fn(args)
    try:
        refusal = agent_command_refusal(args, name, current_project() or os.environ.get("TEAM_PROJECT"))
        if refusal:
            die(f"{refusal}. Ask the lead.")
        args.fn(args)
    finally:
        if current_project():
            print_agent_delivery(name, getattr(args, "delivered_answer", None))


if __name__ == "__main__":
    main()
