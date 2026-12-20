import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import team


# A stand-in for `corepack`: it records its arguments and folder, writes a screenshot, and prints many lines.
STUB = r'''
import json, os, sys, pathlib
args = sys.argv[1:]
pathlib.Path(os.environ["UI_STUB_RECORD"]).write_text(json.dumps(dict(args=args, cwd=os.getcwd(), ci=os.environ.get("CI"),
                                                                   path=os.environ.get("PATH", ""))))
shot = pathlib.Path(os.getcwd()) / "test-results" / "members" / "page.png"
shot.parent.mkdir(parents=True, exist_ok=True)
shot.write_bytes(b"\x89PNG\r\n\x1a\n")
for i in range(200):
    print(f"line {i}")
sys.exit(int(os.environ.get("UI_STUB_EXIT", "0")))
'''


class UiCheckTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix=".team-test-", dir=Path.cwd())
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        home = self.root / "state"
        projects = home / "projects"
        agents = projects / "sandbox" / "agents"
        self.wt = self.root / "_wt"
        self.clone = self.wt / "ui-1"
        self.spec_dir = self.clone / "apps" / "admin" / "e2e"
        self.spec_dir.mkdir(parents=True)
        (self.spec_dir / "members.spec.ts").write_text("// fixture\n", encoding="utf-8")
        (self.clone / "apps" / "admin" / "playwright.notification.config.ts").write_text("// fixture\n", encoding="utf-8")
        self.ui_spec_dir = self.clone / "packages" / "ui" / "browser"
        self.ui_spec_dir.mkdir(parents=True)
        (self.ui_spec_dir / "button.spec.ts").write_text("// fixture\n", encoding="utf-8")
        (self.clone / "keep.png").write_bytes(b"old")
        os.utime(self.clone / "keep.png", (1_000_000, 1_000_000))
        self.env = dict(os.environ, AGENT_TEAM_HOME=str(home), TEAM_PROJECT="sandbox")
        for key in ("TEAM_AGENT", "TEAM_MCP_LOG"):
            self.env.pop(key, None)
        scope = patch.multiple(team, HOME=home, PROJECTS=projects, PROJECT="sandbox", AGENTS=agents,
                               UI_CHECK_ROOT=self.wt)
        scope.start()
        self.addCleanup(scope.stop)
        self.cli("project", "add", "sandbox", "--root", str(self.clone))
        team.save_agent(dict(name="ui-1", cwd=str(self.clone), backend="codex", sandbox="workspace-write",
                             turns=0, ui_check=True))
        (self.wt / "plain-1").mkdir()
        team.save_agent(dict(name="plain-1", cwd=str(self.wt / "plain-1"), backend="codex", sandbox="workspace-write", turns=0))
        self.stub = self.root / "stub.py"
        self.stub.write_text(STUB, encoding="utf-8")
        self.record = self.root / "record.json"

    def cli(self, *args, **kwargs):
        env = kwargs.pop("env", self.env)
        return subprocess.run([sys.executable, "-B", str(team.TOOL_DIR / "team.py"), *args],
                              env=env, text=True, encoding="utf-8", capture_output=True, check=True, **kwargs).stdout

    def set(self, *args):
        with contextlib.redirect_stdout(io.StringIO()):
            team.cmd_set(team.parse_cli(["set", *args]))

    def mcp(self, agent, *requests):
        env = dict(self.env, TEAM_AGENT=agent, PYTHONIOENCODING="utf-8")
        lines = "".join(json.dumps(dict(jsonrpc="2.0", id=i, **r)) + "\n" for i, r in enumerate(requests, 1))
        return [json.loads(x)["result"] for x in self.cli("mcp", input=lines, env=env).splitlines() if x.strip()]

    def run_check(self, check="screenshots", name="ui-1", **kw):
        out, err = io.StringIO(), io.StringIO()
        ns = team._ns(as_agent=name, check=check, spec=kw.pop("spec", None), grep=kw.pop("grep", None), **kw)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            team.cmd_ui_check(ns)
        return out.getvalue()

    # ---- who may call it

    def test_tool_is_hidden_and_refused_without_the_flag(self):
        listed, called = self.mcp("plain-1", dict(method="tools/list"),
                                  dict(method="tools/call", params=dict(name="ui_check", arguments=dict(check="conventions"))))
        self.assertNotIn("ui_check", [t["name"] for t in listed["tools"]])
        self.assertTrue(called["isError"])
        self.assertIn("no tool named 'ui_check'", called["content"][0]["text"])
        with self.assertRaises(team.Fail) as err:
            self.run_check("conventions", name="plain-1")
        self.assertIn("may not run ui_check", err.exception.msg)

    def test_worktree_must_be_a_git_worktree_directly_under_the_clones_worktrees(self):
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as d:
            clone = pathlib.Path(d).resolve() / "ui-1"
            (clone / ".worktrees" / "task-1").mkdir(parents=True)
            (clone / ".worktrees" / "task-1" / ".git").write_text("gitdir: x")
            (clone / ".worktrees" / "plain").mkdir()
            self.assertEqual(team.ui_check_worktree(clone, None), clone)
            self.assertEqual(team.ui_check_worktree(clone, "task-1"), clone / ".worktrees" / "task-1")
            for bad in ("../ui-2", "..", "a/b", "a\\b", "plain", "missing"):
                with self.assertRaises(SystemExit, msg=bad):
                    team.ui_check_worktree(clone, bad)

    def test_tool_is_listed_for_a_flagged_agent_without_a_folder_input(self):
        listed, = self.mcp("ui-1", dict(method="tools/list"))
        tool = next(t for t in listed["tools"] if t["name"] == "ui_check")
        schema = tool["inputSchema"]
        self.assertEqual(schema["required"], ["check"])
        # "worktree" is one folder name under the agent's own <clone>/.worktrees, checked by ui_check_worktree.
        self.assertEqual(set(schema["properties"]), {"check", "spec", "grep", "config", "worktree"})
        self.assertEqual(schema["properties"]["check"]["enum"],
                         ["screenshots", "check_changed", "conventions", "ui_browser"])
        lead, = json.loads("[" + self.cli("mcp", input=json.dumps(dict(jsonrpc="2.0", id=1, method="tools/list")) + "\n")
                           .strip() + "]")
        self.assertNotIn("ui_check", [t["name"] for t in lead["result"]["tools"]])

    def test_set_turns_the_flag_on_and_off_and_codex_gets_a_longer_tool_timeout(self):
        with self.assertRaises(subprocess.CalledProcessError) as err:     # the real root: this clone is not under it
            self.cli("set", "plain-1", "--ui-check", "on")
        self.assertIn("runs only in a clone under", err.exception.stderr)
        self.set("plain-1", "--ui-check", "on")
        self.assertTrue(team.load_agent("plain-1")["ui_check"])
        with patch.dict(os.environ, TEAM_CODEX_BIN=sys.executable, CODEX_HOME=str(self.root)):
            cmd = team.codex_cmd(team.load_agent("plain-1"), self.root / "last.txt")
        self.assertIn(f"mcp_servers.team.tool_timeout_sec={team.UI_CHECK_TIMEOUT + 60}", cmd)
        self.set("plain-1", "--ui-check", "off")
        self.assertNotIn("ui_check", team.load_agent("plain-1"))
        with patch.dict(os.environ, TEAM_CODEX_BIN=sys.executable, CODEX_HOME=str(self.root)):
            cmd = team.codex_cmd(team.load_agent("plain-1"), self.root / "last.txt")
        self.assertFalse([x for x in cmd if "tool_timeout_sec" in x])

    # ---- input validation and the folder

    def test_spec_validation(self):
        self.assertEqual(team.ui_check_spec(self.clone, "e2e/members.spec.ts"), "e2e/members.spec.ts")
        self.assertEqual(team.ui_check_spec(self.clone, "./e2e/members.spec.ts"), "e2e/members.spec.ts")
        for bad in ("../ui-1/apps/admin/e2e/members.spec.ts", "e2e/../e2e/members.spec.ts", "/e2e/members.spec.ts",
                    str(self.spec_dir / "members.spec.ts"), "C:/x/members.spec.ts", "e2e/members.ts",
                    "e2e/members.spec.tsx", "--config=x.spec.ts", "e2e/members spec.spec.ts", "e2e/missing.spec.ts",
                    "e2e\\members.spec.ts", "e2e/members.spec.ts;calc"):
            with self.subTest(spec=bad), self.assertRaises(team.Fail):
                team.ui_check_spec(self.clone, bad)

    def test_grep_validation_and_options_for_other_checks(self):
        argv, _ = team.ui_check_command("screenshots", self.clone, grep="Member list (dark), page 2")
        self.assertEqual(argv[-1], "--grep=Member list (dark), page 2")
        for bad in ("a&b", "a|b", 'say "hi"', "%PATH%", "x" * 121, "", "a\nb", "a^b"):
            with self.subTest(grep=bad), self.assertRaises(team.Fail):
                team.ui_check_command("screenshots", self.clone, grep=bad or "\x00")
        with self.assertRaises(team.Fail):
            team.ui_check_command("conventions", self.clone, spec="e2e/members.spec.ts")
        with self.assertRaises(team.Fail):
            team.ui_check_command("rm -rf", self.clone)

    def test_ui_browser_runs_the_ui_package_script_with_a_spec_under_packages_ui(self):
        argv, folder = team.ui_check_command("ui_browser", self.clone)
        self.assertEqual(argv[-5:], ["pnpm", "--filter", "@gsa/ui", "run", "test:browser"])
        self.assertEqual(folder, self.clone)
        argv, _ = team.ui_check_command("ui_browser", self.clone, spec="browser/button.spec.ts")
        self.assertEqual(argv[-6:], ["pnpm", "--filter", "@gsa/ui", "run", "test:browser", "browser/button.spec.ts"])
        for bad in ("e2e/members.spec.ts", "../../apps/admin/e2e/members.spec.ts", "/browser/button.spec.ts",
                    "browser/button.ts", "--config=x.spec.ts"):
            with self.subTest(spec=bad), self.assertRaises(team.Fail):
                team.ui_check_command("ui_browser", self.clone, spec=bad)
        for extra in (dict(grep="Button"), dict(config="playwright.notification.config.ts")):
            with self.subTest(extra=extra), self.assertRaises(team.Fail):
                team.ui_check_command("ui_browser", self.clone, **extra)
        with self.assertRaises(team.Fail):        # admin specs are not ui specs
            team.ui_check_spec(self.clone, "e2e/members.spec.ts", "packages/ui")

    def test_ui_browser_returns_new_pngs(self):
        with _Stub(self):
            out = self.run_check("ui_browser", spec="browser/button.spec.ts")
        rec = json.loads(self.record.read_text(encoding="utf-8"))
        self.assertEqual(rec["args"], ["pnpm", "--filter", "@gsa/ui", "run", "test:browser", "browser/button.spec.ts"])
        self.assertEqual(Path(rec["cwd"]).resolve(), self.clone.resolve())
        self.assertIn(str((self.clone / "test-results" / "members" / "page.png").resolve()), out)
        self.assertNotIn("keep.png", out)

    def test_screenshots_config(self):
        argv, _ = team.ui_check_command("screenshots", self.clone, spec="e2e/members.spec.ts",
                                        config="playwright.notification.config.ts")
        self.assertEqual(argv[-5:], ["exec", "playwright", "test", "--config=playwright.notification.config.ts",
                                     "e2e/members.spec.ts"])
        for bad in ("playwright.config.ts", "playwright.missing.config.ts", "../playwright.notification.config.ts",
                    "e2e/playwright.notification.config.ts", "playwright.Notification.config.ts",
                    "playwright.notification.config.js", "--config=playwright.notification.config.ts",
                    str(self.clone / "apps" / "admin" / "playwright.notification.config.ts")):
            with self.subTest(config=bad), self.assertRaises(team.Fail):
                team.ui_check_command("screenshots", self.clone, config=bad)
        for check in ("conventions", "check_changed"):
            with self.subTest(check=check), self.assertRaises(team.Fail):
                team.ui_check_command(check, self.clone, config="playwright.notification.config.ts")
        out = json.loads(self.run_check("screenshots", config="playwright.notification.config.ts", dry_run=True))
        self.assertEqual(out["argv"][-1], "--config=playwright.notification.config.ts")

    def test_clone_tools_bin_comes_first_on_path(self):
        with _Stub(self):
            self.run_check("check_changed")
        first = json.loads(self.record.read_text(encoding="utf-8"))["path"].split(os.pathsep)[0]
        self.assertNotEqual(Path(first or ".").resolve(), (self.clone / "tools" / "bin").resolve())
        shim = self.clone / "tools" / "bin"
        shim.mkdir(parents=True)
        with _Stub(self):
            self.run_check("check_changed")
        path = json.loads(self.record.read_text(encoding="utf-8"))["path"].split(os.pathsep)
        self.assertEqual(Path(path[0]), shim.resolve())
        self.assertIn(os.environ["PATH"].split(os.pathsep)[0], path[1:])
        out = json.loads(self.run_check("conventions", dry_run=True))
        self.assertEqual(Path(out["path_first"]), shim.resolve())
        env = team.ui_check_env(self.wt / "plain-1")         # another folder: its own tools/bin only, none here
        self.assertNotIn(str(shim.resolve()), next(v for k, v in env.items() if k.upper() == "PATH"))

    def test_folder_is_the_agents_cwd_and_must_be_under_the_clone_root(self):
        out = json.loads(self.run_check("screenshots", spec="e2e/members.spec.ts", dry_run=True))
        self.assertEqual(Path(out["cwd"]), (self.clone / "apps" / "admin").resolve())
        self.assertEqual(out["argv"][-4:], ["exec", "playwright", "test", "e2e/members.spec.ts"])
        self.assertEqual(Path(json.loads(self.run_check("conventions", dry_run=True))["cwd"]), self.clone.resolve())
        self.assertEqual(json.loads(self.run_check("check_changed", dry_run=True))["argv"][-6:],
                         ["pnpm", "turbo", "run", "check", "--no-daemon", "--cache-dir=.turbo"])
        for cwd in (self.root, self.wt):
            a = team.load_agent("ui-1")
            a["cwd"] = str(cwd)
            team.save_agent(a)
            with self.subTest(cwd=cwd), self.assertRaises(team.Fail) as err:
                self.run_check("conventions", dry_run=True)
            self.assertIn("runs only in a clone under", err.exception.msg)
        other = self.wt / "ui-2"
        other.mkdir()
        a = team.load_agent("ui-1")
        a["cwd"] = str(other)
        team.save_agent(a)
        with self.assertRaises(team.Fail) as err:
            self.run_check("conventions", dry_run=True)
        self.assertIn("own clone", err.exception.msg)

    # ---- running it

    def test_argv_list_without_a_shell(self):
        calls = []

        class Proc:
            pid = 1

            def __init__(self, argv, **kw):
                calls.append((argv, kw))

            def wait(self, timeout=None):
                return 0

        with patch("team.subprocess.Popen", Proc):
            self.run_check("screenshots", spec="e2e/members.spec.ts", grep="Members")
        argv, kw = calls[0]
        self.assertIsInstance(argv, list)
        self.assertFalse(kw.get("shell"))
        self.assertEqual(argv[-5:], ["exec", "playwright", "test", "e2e/members.spec.ts", "--grep=Members"])
        self.assertEqual(Path(kw["cwd"]), (self.clone / "apps" / "admin").resolve())
        self.assertNotIn("CI", kw["env"])
        self.assertIs(kw["stdin"], subprocess.DEVNULL)
        self.assertNotIn(kw["stdout"], (None, sys.stdout))

    def test_run_returns_tail_log_and_new_pngs(self):
        with _Stub(self):
            out = self.run_check("screenshots", spec="e2e/members.spec.ts")
        rec = json.loads(self.record.read_text(encoding="utf-8"))
        self.assertEqual(rec["args"], ["pnpm", "exec", "playwright", "test", "e2e/members.spec.ts"])
        self.assertEqual(Path(rec["cwd"]).resolve(), (self.clone / "apps" / "admin").resolve())
        self.assertIsNone(rec["ci"])
        self.assertIn("ui_check screenshots: exit code 0", out)
        shot = (self.clone / "apps" / "admin" / "test-results" / "members" / "page.png").resolve()
        self.assertIn(str(shot), out)
        self.assertNotIn("keep.png", out)
        self.assertIn("line 199", out)
        self.assertNotIn("line 49\n", out)
        log = Path(next(x for x in out.splitlines() if x.startswith("full log: "))[len("full log: "):])
        self.assertEqual(log.parent, team.agent_dir("ui-1") / "ui-check")
        self.assertTrue(log.name.endswith("-screenshots.log"))
        self.assertIn("line 0", log.read_text(encoding="utf-8"))
        self.assertFalse((team.agent_dir("ui-1") / "ui-check" / "run.lock").exists())
        logged = (team.PROJECTS / "sandbox" / "logs" / "runner.log").read_text(encoding="utf-8")
        self.assertIn('ui check {"agent": "ui-1", "check": "screenshots", "exit_code": 0', logged)

    def test_failed_check_is_an_error_with_its_output(self):
        with _Stub(self, exit_code=3), self.assertRaises(team.Fail) as err:
            self.run_check("conventions")
        self.assertIn("exit code 3", err.exception.msg)

    def test_mcp_call_runs_the_check(self):
        with _Stub(self, exit_code=3):
            text, bad = team.mcp_run(team.cmd_ui_check, team._ns(as_agent="ui-1", check="conventions"))
        self.assertTrue(bad)
        self.assertIn("exit code 3", text)
        self.assertIn("line 199", text)

    def test_timeout_kills_the_process_tree(self):
        class Proc:
            pid = 4242
            waits = []

            def __init__(self, argv, **kw):
                pass

            def wait(self, timeout=None):
                Proc.waits.append(timeout)
                if len(Proc.waits) == 1:
                    raise subprocess.TimeoutExpired("x", timeout)
                return 1

        with patch("team.subprocess.Popen", Proc), patch("team.kill_tree") as kill, self.assertRaises(team.Fail):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                team.cmd_ui_check(team._ns(as_agent="ui-1", check="conventions"))
        kill.assert_called_once_with(4242)
        self.assertEqual(Proc.waits[0], team.UI_CHECK_TIMEOUT)
        self.assertIn("15-minute limit", out.getvalue())

    def test_second_run_is_refused_while_one_runs(self):
        lock = team.agent_dir("ui-1") / "ui-check" / "run.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text(f"{os.getpid()} 0", encoding="utf-8")
        with patch("team.subprocess.Popen") as popen, self.assertRaises(team.Fail) as err:
            self.run_check("conventions")
        self.assertIn("already running", err.exception.msg)
        popen.assert_not_called()
        self.assertTrue(lock.exists())
        lock.write_text("999999999 0", encoding="utf-8")       # its holder is gone
        with _Stub(self):
            self.assertIn("exit code 0", self.run_check("conventions"))
        self.assertFalse(lock.exists())


class _Stub:
    """Points corepack at STUB for one run."""

    def __init__(self, test, exit_code=0):
        self.scope = contextlib.ExitStack()
        self.test, self.exit_code = test, exit_code

    def __enter__(self):
        self.scope.enter_context(patch("team.corepack_cmd", return_value=[sys.executable, "-B", str(self.test.stub)]))
        self.scope.enter_context(patch.dict(os.environ, UI_STUB_RECORD=str(self.test.record),
                                            UI_STUB_EXIT=str(self.exit_code)))
        return self

    def __exit__(self, *exc):
        return self.scope.__exit__(*exc)


class UiCheckChatPictures(unittest.TestCase):
    """Owner 18 Dec: the screenshots a ui_check run takes are shown in the agent's chat."""

    def test_listed_pngs_become_chat_pictures(self):
        with tempfile.TemporaryDirectory() as d:
            shots = [Path(d) / "dark.png", Path(d) / "default.png"]
            for p in shots:
                p.write_bytes(b"\x89PNG")
            text = ("ui_check ui_browser: exit code 1 after 9.0s\nfull log: x.log\n"
                    f"PNG files created or changed in {d} (3):\n"
                    + "".join(f"  {p}\n" for p in shots) + f"  {Path(d) / 'gone.png'}\n--- last 2 of 2 lines ---\nboom")
            full = json.dumps({"content": [{"type": "text", "text": text}]})
            for output in (full, full[:len(full) - 30] + "\n… (+99 characters)"):   # whole, and the chat's cut-off copy
                for state in ("done", "failed"):
                    e = dict(kind="tool", name="team.ui_check", args='{"check": "ui_browser"}', state=state, output=output)
                    self.assertEqual(team.tool_images(e), [str(p.resolve()) for p in shots])

    def test_other_checks_and_tools_unchanged(self):
        e = dict(kind="tool", name="team.ui_check", args="{}", state="done",
                 output=json.dumps({"content": [{"type": "text", "text": "ui_check check_changed: exit code 0"}]}))
        self.assertEqual(team.tool_images(e), [])
        self.assertEqual(team.tool_images(dict(kind="tool", name="shell", args="{}", state="failed", output="")), [])


if __name__ == "__main__":
    unittest.main()
