import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

import team


BSL = chr(92)


class LoggingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix=".team-test-", dir=Path.cwd())
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        project = self.root / "workspace"
        project.mkdir()
        home = self.root / "state"
        projects = home / "projects"
        agents = projects / "sandbox" / "agents"
        self.env = dict(os.environ, AGENT_TEAM_HOME=str(home), TEAM_PROJECT="sandbox")
        for key in ("TEAM_AGENT", "TEAM_MCP_LOG"):
            self.env.pop(key, None)
        scope = patch.multiple(team, HOME=home, PROJECTS=projects, PROJECT="sandbox", AGENTS=agents)
        scope.start()
        self.addCleanup(scope.stop)
        self.cli("project", "add", "sandbox", "--root", str(project))
        self.cli("project", "set", "--autopilot-creates-agents", "off", "--group-cap", "arch=0")
        self.agent = dict(name="archaeology-1", cwd=str(project), backend="codex", sandbox="read-only",
                          turns=0, model="fixture", group="arch")
        team.save_agent(self.agent)

    def cli(self, *args, **kwargs):
        env = kwargs.pop("env", self.env)
        return subprocess.run([sys.executable, "-B", str(team.TOOL_DIR / "team.py"), *args],
                              env=env, text=True, encoding="utf-8", capture_output=True, check=True, **kwargs).stdout

    def graph(self, *nodes):
        team.graph_create("main", accept="harness", nodes=nodes)

    def running(self, nid, name="archaeology-1", since=None):
        team.graph_edit("main", lambda g: g["nodes"][nid].update(
            status="running", started=since or time.time() - 120, attempts=1, agent=name))

    def node(self, nid):
        return team.load_graph("main")["nodes"][nid]

    def run_stub(self, *args, lose_attachment=False):
        script = ("import json,subprocess,sys; sys.stdin.read(); "
                  "args=json.loads(sys.argv[2]); "
                  "subprocess.run([sys.executable,'-B',sys.argv[1],*args],check=True) if args else None; "
                  "print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':'FACTS: 1'}}))")
        cmd = [sys.executable, "-B", "-c", script, str(team.TOOL_DIR / "team.py"), json.dumps(args)]
        files, msgs, receipts = team.next_turn_messages(self.agent["name"])
        with patch("team.codex_cmd", return_value=cmd), patch.dict(os.environ, self.env, clear=True):
            if lose_attachment:
                with patch("team.dag_turn_done", side_effect=RuntimeError("fixture private text")), patch("team.dag_advance"):
                    return team.run_turn(self.agent["name"], files, msgs, receipts)
            return team.run_turn(self.agent["name"], files, msgs, receipts)

    def test_git_push_limit_ignores_search_arguments(self):
        agent = dict(self.agent, limits=dict(deny_commands=["git push"]))
        for command in (
                "rg -n 'def (shell|git_command|command_breach)|shell_command_words|git push' "
                "team.py test_team_logging.py skills/agent-team/SKILL.md",
                '''pwsh -NoProfile -Command "rg -n -i 'git merge|git push' agent.json"''',
                '''powershell.exe -Command "Select-String -Pattern 'git push' -Path agent.json"''',
                """cmd.exe /c findstr /i /c:"git merge|git push" agent.json""",
                'grep -n "git push" agent.json',
                'rg -n git push agent.json',
                'git log -S "git push"',
                'echo git push'):
            with self.subTest(command=command):
                self.assertIsNone(team.command_breach(agent, command))

    def test_git_push_limit_matches_invoked_git_subcommand(self):
        agent = dict(self.agent, limits=dict(deny_commands=["git push"]))
        for command in (
                "git push origin",
                "GIT.EXE push",
                '''pwsh -NoProfile -Command "git -C 'work tree' push origin"''',
                r'''pwsh -Command '& "C:\Program Files\Git\bin\git.exe" push' ''',
                'cmd.exe /c "git.exe push origin"',
                'cmd.exe /c "git.exe --bare push origin"',
                "cmd /c git push",
                '''pwsh -Command "rg -i 'git push' agent.json; git push"'''):
            with self.subTest(command=command):
                self.assertIn("it must not run", team.command_breach(agent, command))

    def test_a_denied_word_in_a_search_pattern_is_not_a_command(self):
        # gsa 5 Dec: a reviewer grepping for sqlcmd was stopped as if it had run it.
        agent = {"name": "x", "limits": {"deny_commands": ["sqlcmd", "Invoke-Sqlcmd"]}}
        for command in ('''pwsh -Command 'rg -n "http|Invoke-WebRequest|sqlcmd" src' ''',
                        'Get-Content a.cs | Select-String -Pattern "sqlcmd"', "git grep -n Invoke-Sqlcmd"):
            with self.subTest(command=command):
                self.assertIsNone(team.command_breach(agent, command))
        for command in ("sqlcmd -S x", "pwsh -Command 'rg -n sqlcmd; sqlcmd -S x'", 'iex "sqlcmd -S x"',
                        '''python -c "import subprocess; subprocess.run(['sqlcmd'])"''', "rg --pre sqlcmd foo",
                        "rg foo | Invoke-Sqlcmd -Query x"):
            with self.subTest(command=command):
                self.assertIn("it must not run", team.command_breach(agent, command))

    def test_joined_quote_pieces_are_one_word(self):
        # gsa 10 Dec: parity-6 spliced quotes inside a pwsh -Command script; the pieces were split into three words, the
        # script was not unwrapped, and a search for the word Sqlcmd stopped the turn.
        agent = {"name": "x", "limits": {"deny_commands": ["sqlcmd"]}}
        search = ('"pwsh.exe" -Command "rg -n \'docker|Sqlcmd\' a.cs; Get-ChildItem . -Name | '
                  'Where-Object {"\'$_ -match \'"\'scratch|proof\'}"')
        self.assertIsNone(team.command_breach(agent, search))
        self.assertEqual(team.shell_value('"a"\'b\'c'), "abc")
        for command in (search.replace("Get-ChildItem . -Name", "sqlcmd -S x"), "s\"ql\"cmd -S x; sqlcmd -Q 1",
                        '"pwsh" -Command "x"\'; sqlcmd -S y\''):
            with self.subTest(command=command):
                self.assertIn("it must not run", team.command_breach(agent, command))

    def test_a_denied_word_in_text_or_a_pattern_is_not_a_command(self):
        # gsa 10 Dec: two turns were stopped for naming sqlpackage without running it: a -match pattern in a pwsh
        # -Command script (quotes spliced bash-style), and a here-string of Python piped to python.
        agent = {"name": "x", "limits": {"deny_commands": ["sqlpackage"]}}
        pwsh = '"C:' + BSL + 'Program Files' + BSL + 'PowerShell' + BSL + '7' + BSL + 'pwsh.exe"'
        listing = ' -Command \'Get-ChildItem -Directory -Name -LiteralPath "$env:USERPROFILE/.nuget/packages" | ' \
                  'Where-Object { $_ -match \''
        script = ("import pathlib\np = pathlib.Path('src/Deploy.cs')\n"
                  "p.write_text(p.read_text().replace('RunSqlPackage()', 'Publish()').replace('sqlpackage', 'dacfx'))\n"
                  "print('sqlpackage removed')")
        for command in (
                pwsh + listing + '"\'dacfx|sqlpackage\' }\'',                    # as reported, quote left open
                pwsh + listing + '"\'"\'dacfx|sqlpackage\'"\'"\' }\'',           # the full '"'"' splice
                pwsh + ' -Command "@\'\n' + script + '\n\'@ | python -"',
                "pwsh -Command '@\"\n" + script.replace("'", "'\"'\"'") + "\n\"@ | python -'",
                "python - <<'EOF'\n" + script + "\nEOF",
                "bash -lc \"python - <<'EOF'\n" + script.replace("'", "") + "\nEOF\n\"",
                "cat > note.txt <<EOF\nsqlpackage /a:Publish\nEOF",
                'Write-Output "sqlpackage is not installed"',
                "echo 'run sqlpackage later'",
                "Get-ChildItem | Where-Object { $_.Name -like '*sqlpackage*' }",
                "pwsh -Command \"Get-Content a.cs | Where-Object { $_ -notmatch 'sqlpackage' }\""):
            with self.subTest(command=command):
                self.assertIsNone(team.command_breach(agent, command))
        for command in (
                "sqlpackage /Action:Publish /SourceFile:a.dacpac",
                'pwsh -Command "sqlpackage /a:Extract"',
                '''pwsh -Command "& 'C:''' + BSL + 'tools' + BSL + '''sqlpackage.exe' /a:Publish"''',
                "& 'C:" + BSL + "Program Files" + BSL + "SqlPackage" + BSL + "SqlPackage.exe' /a:Publish",
                "cmd /c sqlpackage /a:Publish",
                "Get-Item x | sqlpackage",
                ". ./sqlpackage.ps1",
                "@'\nsqlpackage /a:Publish\n'@ | pwsh -Command -",
                "iex @'\nsqlpackage /a:Publish\n'@",
                "bash <<EOF\nsqlpackage /a:Publish\nEOF",
                "cat <<'EOF' | sh\nsqlpackage /a:Publish\nEOF",
                "python - <<EOF\nprint(1)\nEOF\nsqlpackage /a:Publish",
                "python - <<EOF\nsqlpackage /a:Publish",                       # unclosed heredoc: still checked
                "echo sqlpackage /a:Publish",
                'echo "sqlpackage /a:Publish" | bash',
                '$(echo "sqlpackage") /a:Publish',
                'Get-ChildItem | Where-Object { $_ -match "x" }; sqlpackage /a:Publish',
                # A body run by an interpreter is code: it breaches when it names the tool and starts a process.
                pwsh + ' -Command "@\'\nimport subprocess\nsubprocess.run([\'sqlpackage\', \'/a:Publish\'])\n\'@ | python -"',
                "python - <<EOF\nimport os\nos.system('sqlpackage /a:x')\nEOF",
                "node - <<'EOF'\nrequire('child_process').execSync('sqlpackage /a:x')\nEOF",
                "@'\nsystem(\"sqlpackage /a:x\")\n'@ | perl -"):
            with self.subTest(command=command):
                self.assertIn("it must not run", team.command_breach(agent, command))

    def test_a_quoted_search_with_long_backslash_runs_is_split_quickly(self):
        # gsa 6 Dec: archaeology-5 ran this pwsh-wrapped rg (names changed); the old quoted-word regex backtracked for
        # hours while holding the GIL, so the turn hung and its watchdog never fired.
        command = '"C:\\\\Program Files\\\\PowerShell\\\\7\\\\pwsh.exe" -Command "rg -n -i --glob \'*.cs\' \\"add.?in|table|prog|interface|repository|commissio2\\" C:\\\\Projects\\\\_legacy\\\\APIXX\\\\src\\\\APIXX\\\\Domain\\\\Record.cs C:\\\\Projects\\\\_legacy\\\\APIXX\\\\src\\\\APIXX\\\\Controllers\\\\Record*.cs C:\\\\Projects\\\\_legacy\\\\APIXX\\\\src\\\\APIXX\\\\Repositories\\\\Record*.cs C:\\\\Projects\\\\_legacy\\\\APIXX\\\\src\\\\APIXX.Domain\\\\Record*.cs C:\\\\Projects\\\\_legacy\\\\APIXX\\\\src\\\\APIXX.Domain\\\\Tables.cs"'
        agent = {"name": "x", "limits": {"deny_commands": ["git push", "sqlcmd"]}}
        started = time.monotonic()
        self.assertIsNone(team.command_breach(agent, command))
        self.assertLess(time.monotonic() - started, 2)
        self.assertEqual(team.SHELL_WORD_RE.findall('rg "C:' + BSL + 'dir' + BSL + '" x'), ['rg', '"C:' + BSL + 'dir' + BSL + '"', 'x'])

    def test_a_lock_held_by_a_live_process_is_never_broken_by_age(self):
        # gsa 6 Dec: a slow graph save held the lock past 20 s, a second writer broke it, and one change was lost.
        path = Path(self.root) / "state.json"
        lock = path.with_name("state.json.lock")
        old = time.time() - 120
        lock.write_text(f"{os.getpid()} {old}", encoding="utf-8")
        os.utime(lock, (old, old))
        with self.assertRaises(TimeoutError):
            with team.locked(path, wait=0.3):
                pass
        self.assertTrue(lock.exists())
        dead = subprocess.Popen([sys.executable, "-c", "pass"]); dead.wait()
        lock.write_text(f"{dead.pid} {time.time()}", encoding="utf-8")
        with team.locked(path, wait=2):
            self.assertEqual(lock.read_text(encoding="utf-8").split()[0], str(os.getpid()))
        self.assertFalse(lock.exists())
        lock.write_text("", encoding="utf-8")
        os.utime(lock, (old, old))
        with team.locked(path, wait=2):
            pass
        lock.write_text(f"{os.getpid()} {old}", encoding="utf-8")
        ancient = time.time() - 4000
        os.utime(lock, (ancient, ancient))
        with team.locked(path, wait=2):
            pass

    def test_a_lock_release_survives_a_reader_and_leaves_another_holders_lock(self):
        # gsa 6 Dec 23:18: a waiter had the lock file open to read its holder, the holder's single unlink failed
        # quietly, and the lock stayed behind under a live pid until max_hold.
        path = Path(self.root) / "state.json"
        lock = path.with_name("state.json.lock")
        real_unlink, calls = Path.unlink, []

        def flaky(self_, *a, **k):
            calls.append(1)
            if len(calls) == 1:
                raise PermissionError("in use")
            return real_unlink(self_, *a, **k)

        with patch.object(Path, "unlink", flaky):
            with team.locked(path, wait=2):
                pass
        self.assertFalse(lock.exists())
        self.assertEqual(len(calls), 2)
        with team.locked(path, wait=2):
            lock.write_text(f"{os.getpid() + 1} {time.time()}", encoding="utf-8")
        self.assertTrue(lock.exists())
        lock.unlink()

    def test_team_calls_still_parse_through_shell_wrappers(self):
        command = '''pwsh -Command "python -B team.py dag show; team note 'team status'"'''
        self.assertEqual(list(team.shell_team_calls(command)), [["dag", "show"], ["note", "team status"]])

    def test_undefined_write_is_a_breach_in_edit_events_and_disk_changes(self):
        name = self.agent["name"]
        edited = "undefined/src/edit.cs"
        shell_write = "nested/UNDEFINED/src/shell.cs"
        ordinary = ("not-undefined/src/ok.cs", "src/undefined.txt")
        paths = [edited, shell_write, *ordinary]
        item = dict(id="edit", type="file_change", changes=[
            dict(kind="add", path=f) for f in (edited, *ordinary)])
        events = [dict(type="item.started", item=item), dict(type="item.completed", item=item),
                  dict(type="item.completed", item=dict(type="agent_message", text="FACTS: done"))]
        script = """
import json, sys
from pathlib import Path
sys.stdin.read()
for value in json.loads(sys.argv[1]):
    path = Path(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("fixture", encoding="utf-8")
print(sys.argv[2])
"""
        command = [sys.executable, "-B", "-c", script, json.dumps(paths), "\n".join(map(json.dumps, events))]
        self.graph(*(dict(id=mode, agent=name) for mode in ("flag", "stop")))
        for mode, turn_status, task_status in (("flag", "ok", "review"), ("stop", "failed", "failed")):
            with self.subTest(mode=mode):
                team.save_agent(dict(team.load_agent(name), limits=dict(on_breach=mode)))
                self.running(mode, name)
                team.enqueue(name, "Test the guard", node=dict(graph="main", id=mode, attempt=1))
                files, msgs, receipts = team.next_turn_messages(name)
                with patch("team.codex_cmd", return_value=command), patch("team.kill_tree") as stop, \
                        patch.dict(os.environ, self.env, clear=True):
                    self.assertEqual(team.run_turn(name, files, msgs, receipts), turn_status)
                self.assertEqual(stop.call_count, int(mode == "stop"))
                self.assertEqual(self.node(mode)["status"], task_status)
                breaches = team.load_agent(name)["last_breaches"]
                self.assertCountEqual([Path(b["what"]).as_posix() for b in breaches], [edited, shell_write])
                self.assertTrue(all(b["kind"] == "path" and b["why"] == team.UNDEFINED_PATH_BREACH for b in breaches))

    def test_task_of_an_external_agent_is_not_recovered(self):
        # 6 Dec: UI teams run as Claude desktop sessions; the graph reopened their running tasks every pass.
        self.graph(dict(id="drawn", agent="ui-design-2"), dict(id="gone", agent="writer"))
        info = team.project_info()
        team.atomic_write(team.PROJECTS / team.current_project() / "project.json", json.dumps(dict(info, external_agents=["ui-*"])))
        self.running("drawn", "ui-design-2")
        self.running("gone", "writer")
        team.graph_edit("main", lambda g: g.update(autopilot=True))
        team.dag_advance("main")
        self.assertEqual(self.node("drawn")["status"], "running")
        self.assertEqual(self.node("gone")["status"], "pending")

    def test_stale_writer_recovers_and_live_writer_is_preserved(self):
        self.graph(dict(id="stale", agent="writer"), dict(id="live", agent="live"),
                   dict(id="record", agent="archaeology-1", exclusive=True))
        team.save_agent(dict(self.agent, name="live", sandbox="workspace-write"))
        self.running("stale", "writer")
        self.running("live", "live")
        team.atomic_write(team.agent_dir("live") / "runner.lock", json.dumps(dict(pid=os.getpid())))
        team.graph_edit("main", lambda g: g.update(autopilot=True))
        self.assertEqual(team.dag_advance("main"), [])
        self.assertEqual(self.node("stale")["status"], "pending")
        self.assertEqual(self.node("live")["status"], "running")
        self.assertEqual(self.node("record")["status"], "pending")
        log = self.cli("logs", "dag", "-n", "5")
        self.assertIn("agent's runner ended without a report", log)
        self.assertIn("exclusive task waiting for writers: live", log)
        self.assertIn("agent missing", log)
        team.agent_dir("live").joinpath("runner.lock").unlink()
        with patch("team.start_runner"):
            self.assertEqual(team.dag_advance("main"), ["record"])

    def exclusive_graph(self, *other_nodes):
        for name in ("recorder", "writer"):
            team.save_agent(dict(self.agent, name=name, sandbox="workspace-write", group="build"))
        self.graph(dict(id="record", agent="recorder", exclusive=True),
                   dict(id="write", agent="writer"),
                   dict(id="read", agent=self.agent["name"]),
                   *other_nodes)
        team.graph_edit("main", lambda g: g.update(autopilot=True))

    def assert_exclusive_dispatch(self, expected, deferred_task, reason):
        with patch("team.start_runner"):
            briefed = team.dag_advance("main")
        self.assertCountEqual(briefed, expected)
        self.assertEqual(self.node(deferred_task)["status"], "pending")
        log = self.cli("logs", "dag", "-n", "5")
        self.assertIn(f'"main/{deferred_task}": "{reason}"', log)

    def test_ready_exclusive_with_busy_agent_leaves_writers_running(self):
        self.exclusive_graph(dict(id="current", agent="recorder"))
        self.running("current", "recorder")
        team.atomic_write(team.agent_dir("recorder") / "runner.lock", json.dumps(dict(pid=os.getpid())))
        self.assert_exclusive_dispatch(["write", "read"], "record", "agent busy")
        self.assertEqual(self.node("current")["status"], "running")

    def test_ready_exclusive_with_free_agent_takes_priority_over_writers(self):
        self.exclusive_graph()
        self.assert_exclusive_dispatch(["record", "read"], "write", "exclusive task has priority")

    def test_running_exclusive_still_defers_writers(self):
        self.exclusive_graph()
        self.running("record", "recorder")
        team.atomic_write(team.agent_dir("recorder") / "runner.lock", json.dumps(dict(pid=os.getpid())))
        self.assert_exclusive_dispatch(["read"], "write", "exclusive task running")
        self.assertEqual(self.node("record")["status"], "running")

    def test_ready_exclusive_with_agent_off_leaves_writers_running(self):
        self.exclusive_graph()
        team.save_agent(dict(team.load_agent("recorder"), off=True))
        self.assert_exclusive_dispatch(["write", "read"], "record", "agent busy")

    def test_ready_exclusive_with_agent_waiting_for_slot_leaves_writers_running(self):
        self.exclusive_graph()
        team.atomic_write(team.agent_dir("recorder") / "turn.wait",
                          json.dumps(dict(runner=os.getpid(), reason="group cap")))
        self.assert_exclusive_dispatch(["write", "read"], "record", "agent busy")

    def test_completed_turn_survives_lost_attachment(self):
        self.graph(dict(id="reading", agent=self.agent["name"]))
        self.running("reading")
        team.enqueue(self.agent["name"], "private brief", node=dict(graph="main", id="reading", attempt=1))
        self.assertEqual(self.run_stub(lose_attachment=True), "ok")
        self.assertEqual(self.node("reading")["status"], "running")
        team.dag_advance("main")
        self.assertEqual(self.node("reading")["status"], "done")
        self.assertEqual(self.node("reading")["result"].strip(), "FACTS: 1")
        log = self.cli("logs", "runner", "-n", "10")
        self.assertIn("turn start", log)
        self.assertIn('"exit_code": 0', log)
        self.assertIn('"traceback"', log)
        self.assertNotIn("fixture private text", log)
        self.assertNotIn("private brief", log)
        self.assertIn("task report attached", self.cli("logs", "dag"))

    def test_new_task_starts_a_fresh_thread_and_fix_rounds_keep_it(self):
        self.graph(dict(id="reading", agent=self.agent["name"]), dict(id="reading-r2", agent=self.agent["name"]),
                   dict(id="other-fix", agent=self.agent["name"], title="Fix the gate conditions on reading"))
        name = self.agent["name"]
        team.save_agent(dict(team.load_agent(name), thread_id="T-old", thread_task="earlier-task"))
        self.running("reading")
        team.enqueue(name, "brief", node=dict(graph="main", id="reading", attempt=1))
        self.run_stub()
        a = team.load_agent(name)
        self.assertEqual(a.get("past_threads"), ["T-old"])
        self.assertIsNone(a.get("thread_id"))
        self.assertEqual(a["thread_task"], "reading")
        for fix in ("reading-r2", "other-fix"):                  # fix rounds share the task's thread
            with self.subTest(fix=fix):
                team.save_agent(dict(team.load_agent(name), thread_id="T-keep"))
                self.running(fix)
                team.enqueue(name, "fix brief", node=dict(graph="main", id=fix, attempt=1))
                self.run_stub()
                a = team.load_agent(name)
                self.assertEqual(a["thread_id"], "T-keep")
                self.assertEqual(a.get("past_threads"), ["T-old"])
        team.enqueue(name, "a lead message with no task")         # no node: the thread is kept
        self.run_stub()
        self.assertEqual(team.load_agent(name)["thread_id"], "T-keep")

    def test_a_named_thread_keeps_one_thread_across_task_ids(self):
        # A bundle is one task with one thread; a lane fix made for its branch under another id names that thread.
        name = self.agent["name"]
        self.graph(dict(id="area-bundle", agent=name), dict(id="lanefix-area-bundle", agent=name),
                   dict(id="lanefix-other", agent=name), dict(id="blank", agent=name))
        named = {"area-bundle": "area-bundle", "lanefix-area-bundle": "area-bundle", "blank": "  "}
        team.graph_edit("main", lambda g: [g["nodes"][k].update(thread=v) for k, v in named.items()])
        self.assertEqual(team.task_thread_key(dict(graph="main", id="lanefix-area-bundle")), "area-bundle")
        self.assertEqual(team.task_thread_key(dict(graph="main", id="blank")), "blank")
        team.save_agent(dict(team.load_agent(name), thread_id="T-bundle", thread_task="area-bundle"))
        for task in ("area-bundle", "lanefix-area-bundle"):
            with self.subTest(task=task):
                self.running(task)
                team.enqueue(name, "brief", node=dict(graph="main", id=task, attempt=1))
                self.run_stub()
                a = team.load_agent(name)
                self.assertEqual(a["thread_id"], "T-bundle")
                self.assertEqual(a["thread_task"], "area-bundle")
                self.assertFalse(a.get("past_threads"))
        self.running("lanefix-other")                             # no thread named: a new task, a fresh thread
        team.enqueue(name, "brief", node=dict(graph="main", id="lanefix-other", attempt=1))
        self.run_stub()
        a = team.load_agent(name)
        self.assertEqual(a.get("past_threads"), ["T-bundle"])
        self.assertIsNone(a.get("thread_id"))
        self.assertEqual(a["thread_task"], "lanefix-other")

    def test_a_finished_turn_reports_how_long_it_took(self):
        team.enqueue(self.agent["name"], "Proceed")
        self.run_stub()
        took = [ev["seconds"] for _, ev in team.unread_events() if "seconds" in ev]
        self.assertTrue(took)
        self.assertTrue(all(0 <= s < 300 for s in took), took)

    def test_answer_turn_can_finish_a_self_blocked_task(self):
        self.graph(dict(id="reading", agent=self.agent["name"]))
        self.running("reading")
        agent_env = dict(self.env, TEAM_AGENT=self.agent["name"])
        self.cli("dag", "set", "reading", "--status", "blocked", "--note", "Waiting", env=agent_env)
        team.enqueue(self.agent["name"], "Proceed", qid="Q1")
        self.assertEqual(self.run_stub("dag", "set", "reading", "--status", "done", "--result", "FACTS: 2"), "ok")
        self.assertEqual(self.node("reading")["status"], "done")
        self.assertEqual(self.node("reading")["result"], "FACTS: 2")

    def test_answer_refuses_closed_and_unknown_ids(self):
        name = self.agent["name"]
        for qid in ("Q7", "Q8"):
            team.emit(name, "question", qid=qid, text="Fixture question")
        self.assertIn("answer to Q7 recorded", self.cli("answer", name, "q7", "Original answer", "--later"))
        for qid in ("Q7", "Q99"):
            with self.subTest(qid=qid), self.assertRaises(subprocess.CalledProcessError) as err:
                self.cli("answer", name, qid, "Replacement answer")
            self.assertEqual(err.exception.returncode, 2)
            self.assertIn(f"has no open question {qid} (open: Q8)", err.exception.stderr)
        answers = team.agent_dir(name) / "answers"
        self.assertEqual(team.read_json(answers / "Q7.json")["text"], "Original answer")
        self.assertFalse((answers / "Q99.json").exists())
        self.assertEqual(set(team.open_questions(name)), {"Q8"})
        self.assertEqual(team.pending(name), [])
        rpc = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(
            name="team_answer", arguments=dict(name=name, qid="Q7", text="Replacement answer")))
        reply = json.loads(self.cli("mcp", input=json.dumps(rpc) + "\n"))["result"]
        self.assertTrue(reply["isError"])
        self.assertIn("open: Q8", reply["content"][0]["text"])
        log = self.cli("logs", "runner")
        self.assertIn("answer refused", log)
        self.assertNotIn("Original answer", log)
        self.assertNotIn("Replacement answer", log)

    def test_answer_is_visible_in_current_task_history_through_dag_show(self):
        name = self.agent["name"]
        self.graph(dict(id="waiting-task", agent=name), dict(id="other-task", agent=name))
        self.running("waiting-task")
        self.running("other-task")
        team.atomic_write(team.agent_dir(name) / "runner.lock", json.dumps(dict(pid=os.getpid())))
        env = dict(self.env, TEAM_AGENT=name, PYTHONIOENCODING="utf-8")
        self.cli("dag", "set", "waiting-task", "--status", "blocked", "--note", "BLOCKED ON Q33", env=env)
        team.emit(name, "question", qid="Q33", text="Do I keep the current implementation?")
        team.emit(name, "question", qid="Q34", text="Is this the new scope?")
        other = self.node("other-task")
        self.cli("answer", name, "Q33", "Keep the implementation.\nPreserve the existing check.", "--later")
        self.assertEqual(self.node("other-task"), other)
        task = self.node("waiting-task")
        self.assertEqual(task["status"], "blocked")
        self.assertTrue(team.agent_set_block(task, name))
        self.assertEqual(task["history"][-1]["by"], "lead")

        request = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(
            name="dag_show", arguments=dict(node="waiting-task")))
        result = json.loads(self.cli("mcp", input=json.dumps(request) + "\n", env=env))["result"]
        self.assertFalse(result["isError"])
        self.assertIn("lead: note (Answer to Q33: Keep the implementation.\nPreserve the existing check.)",
                      result["content"][0]["text"])

        active = team.agent_dir(name) / "turn.active"
        meta = team.agent_dir(name) / "turns" / "0001.meta.json"
        team.atomic_write(active, json.dumps(dict(turn=1, runner=os.getpid(), started=time.time())))
        team.atomic_write(meta, json.dumps(dict(messages=[dict(node=dict(graph="main", id="other-task"))])))
        self.cli("answer", name, "Q34", "Use the new scope.", "--later")
        self.assertEqual(self.node("other-task")["history"][-1]["note"], "Answer to Q34: Use the new scope.")
        self.assertEqual(self.node("waiting-task"), task)

    def test_reaccept_accepts_names_before_and_after_graph_option(self):
        self.graph(dict(id="one", agent=self.agent["name"]), dict(id="two", agent=self.agent["name"]))
        def reset(g):
            for n in g["nodes"].values():
                n.update(status="review", result="FACTS: 1")
        for args in (("-g", "main", "one", "two"), ("one", "two", "-g", "main")):
            team.graph_edit("main", reset)
            out = self.cli("dag", "reaccept", *args)
            self.assertIn("one: done", out)
            self.assertIn("two: done", out)

    def test_harness_accepts_reviews_of_a_docs_agent_build(self):
        builder = "agy-docs-1"
        self.graph(dict(id="docs", agent=builder),
                   dict(id="facts", agent=self.agent["name"]),
                   dict(id="fidelity", agent="review-1", deps=["facts", "docs"]),
                   dict(id="quality", agent="code-review-1", deps=["docs"]),
                   dict(id="merge", agent="lead", deps=["fidelity", "quality"]))
        head = "1" * 40
        base = "2" * 40
        self.running("facts")
        team.dag_turn_done("main", "facts", self.agent["name"], "ok", "FACTS: 1", 1)
        self.running("docs", builder)
        ready = (f"READY: WP-docs-001\nREPO: core\nBRANCH: docs\nHEAD: {head}\nBASE: {base}\n"
                 "HANDOFF: work/handoffs/WP-docs-001.md\nCHECKS: fixture -> passed")
        team.dag_turn_done("main", "docs", builder, "ok", ready, 1)
        self.assertEqual(self.node("docs")["status"], "done")

        # A build already accepted by the lead may only have its saved result.
        team.graph_edit("main", lambda graph: graph["nodes"]["docs"].pop("harness"))
        for gate, agent in (("fidelity", "review-1"), ("quality", "code-review-1")):
            self.running(gate, agent)
            verdict = f"VERDICT: approve\nGATE: {gate}\nPACKAGE: WP-docs-001\nHEAD: {head}\nBASE: {base}"
            team.dag_turn_done("main", gate, agent, "ok", verdict, 1)
            self.assertEqual(self.node(gate)["status"], "done")

        graph = team.load_graph("main")
        self.assertEqual(team.node_state(graph, graph["nodes"]["merge"]), "ready")
        self.assertEqual(set(self.node("docs")["harness"]["verdicts"]), {"fidelity", "quality"})
        log = self.cli("logs", "dag", "-n", "20")
        self.assertIn(f"accepted READY at {head}", log)
        self.assertIn(f"fidelity verdict approve at {head}", log)
        self.assertIn(f"quality verdict approve at {head}", log)

    def test_harness_build_unfinished_reports_are_blocked(self):
        name = self.agent["name"]
        reports = (
            ("ready", "READY: fixture-package\nREPO: core\nBRANCH: main\nHEAD: " + "1" * 40
             + "\nBASE: " + "2" * 40 + "\nHANDOFF: work/handoffs/fixture.md\nCHECKS: passed", "done", None,
             "accepted READY at " + "1" * 40 + " (round 1)"),
            ("not-ready", "NOT READY: test lane still running\nMore detail", "blocked",
             "NOT READY: test lane still running", "NOT READY: test lane still running"),
            ("blocked", "BLOCKED: waiting on the recording\nMore detail", "blocked",
             "BLOCKED: waiting on the recording", "BLOCKED: waiting on the recording"),
            ("bold-blocked", "  **BLOCKED: waiting for the lead**\nMore detail", "blocked",
             "**BLOCKED: waiting for the lead**", "**BLOCKED: waiting for the lead**"),
            ("plain", "The recording is still in progress.\nMore detail", "review",
             None, "waiting for the lead's check"),
        )
        self.graph(*[dict(id=task, agent=name) for task, *_ in reports])
        for task, report, expected_status, expected_error, expected_note in reports:
            with self.subTest(task=task):
                self.running(task, name)
                team.dag_turn_done("main", task, name, "ok", report, 1, advance=False)
                node = self.node(task)
                self.assertEqual(node["status"], expected_status)
                self.assertEqual(node.get("error"), expected_error)
                self.assertEqual(node["history"][-1]["note"], expected_note)

    def report_ready(self, task, package, branch, turn=1):
        name = self.agent["name"]
        head, base = "1" * 40, "2" * 40
        report = (f"READY: {package}\nREPO: core\nBRANCH: {branch}\nHEAD: {head}\nBASE: {base}\n"
                  "HANDOFF: work/handoffs/fixture.md\nCHECKS: passed")
        self.running(task, name)
        team.dag_turn_done("main", task, name, "ok", report, turn, advance=False)

    def test_harness_refuses_another_tasks_package_or_branch(self):
        name = self.agent["name"]
        self.graph(*[dict(id=task, agent=name) for task in ("insurer", "records", "package-only", "branch-only")])
        self.report_ready("insurer", "insurance-package", "wp/insurance-branch")
        for task, package, branch in (
                ("records", "insurance-package", "wp/insurance-branch"),
                ("package-only", "insurance-package", "wp/new-branch"),
                ("branch-only", "new-package", "wp/insurance-branch")):
            with self.subTest(task=task):
                self.report_ready(task, package, branch)
                node = self.node(task)
                self.assertEqual(node["status"], "review")
                self.assertNotIn("ready", node["harness"])
                self.assertIsNone(team.harness_ready(node))
                note = node["history"][-1]["note"]
                self.assertIn(f"READY names package {package} on branch {branch}, which task insurer already owns", note)
                self.assertIn("NOT READY", note)
                self.assertEqual(team.read_json(team.pending(name)[-1])["text"], note)
                self.assertTrue(any(event["text"] == note for _, event in team.unread_events()))
                self.assertIn("still review", self.cli("dag", "reaccept", task))
        self.report_ready("records", "record-package", "wp/record-branch", turn=2)
        corrected = self.node("records")
        self.assertEqual(corrected["status"], "done")
        self.assertEqual(team.harness_ready(corrected)["ready"], "record-package")
        self.assertNotIn("ready_conflict", corrected["harness"])

    def test_harness_accepts_fix_task_that_names_the_package(self):
        name = self.agent["name"]
        self.graph(dict(id="insurer", agent=name),
                   dict(id="fix-round", agent=name, description="Fix gate conditions for INSURANCE-PACKAGE."))
        self.report_ready("insurer", "insurance-package", "wp/insurance-branch")
        self.report_ready("fix-round", "insurance-package", "wp/insurance-branch")
        self.assertEqual(self.node("fix-round")["status"], "done")
        self.assertEqual(self.node("fix-round")["harness"]["ready"]["ready"], "insurance-package")
        self.assertEqual(team.pending(name), [])

    def test_harness_accepts_new_package_and_keeps_its_ready_on_later_conflict(self):
        name = self.agent["name"]
        self.graph(dict(id="insurer", agent=name), dict(id="records", agent=name))
        self.report_ready("insurer", "insurance-package", "wp/insurance-branch")
        self.report_ready("records", "record-package", "wp/record-branch")
        self.assertEqual(self.node("records")["status"], "done")
        accepted = self.node("records")["harness"]["ready"]
        self.assertEqual(accepted["ready"], "record-package")
        self.report_ready("records", "insurance-package", "wp/insurance-branch", turn=2)
        node = self.node("records")
        self.assertEqual(node["status"], "review")
        self.assertEqual(node["history"][-1]["note"], "READY changed the package, repository or branch")
        self.assertEqual(node["harness"]["ready"], accepted)

    def test_harness_accepts_fenced_ready_and_verdict(self):
        builder, reviewer = "builder-heavy-1", "review-1"
        self.graph(dict(id="build", agent=builder),
                   dict(id="review", agent=reviewer, deps=["build"]))
        head, base = "1" * 40, "2" * 40
        ready = (f"READY: WP-fixture-001\nREPO: core\nBRANCH: fixture\nHEAD: {head}\nBASE: {base}\n"
                 "HANDOFF: work/handoffs/WP-fixture-001.md\nCHECKS: fixture -> passed")
        verdict = f"VERDICT: approve\nGATE: fidelity\nPACKAGE: WP-fixture-001\nHEAD: {head}\nBASE: {base}"
        for task, agent, report in (("build", builder, ready), ("review", reviewer, verdict)):
            with self.subTest(task=task):
                fenced = f"\n```text\n{report}\n```\n"
                self.assertEqual(team.harness_lines(fenced), report.splitlines())
                self.running(task, agent)
                team.dag_turn_done("main", task, agent, "ok", fenced, 1)
                self.assertEqual(self.node(task)["status"], "done")
                self.assertEqual(self.node(task)["result"], fenced)
        self.assertEqual(self.node("build")["harness"]["verdicts"]["fidelity"]["head"], head)

    def test_a_busy_turn_slot_lock_means_wait_not_crash(self):
        held = {}
        with patch.object(team, "reserve_turn_locked", side_effect=TimeoutError("could not lock turn-slots.lock")):
            self.assertFalse(team.reserve_turn("archaeology-6", None, held))
        self.assertEqual(held["reason"], "turn slot")
        self.assertIn("since", held)

    def test_harness_reads_checks_value_on_the_next_line(self):
        head, base = "1" * 40, "2" * 40
        report = (f"READY: WP-fixture-001  \nREPO: Gsa.Core  \nBRANCH: wp/fixture  \nHEAD: {head}  \n"
                  f"BASE: {base}  \nHANDOFF: work/handoffs/WP-fixture-001.md  \nCHECKS:  \n"
                  "`ready-check: 0 problem(s)`  \n`all: 0 error(s)`\n\n### Done\n")
        fields = team.harness_fields(report, ["READY", "REPO", "HEAD", "BASE", "HANDOFF", "CHECKS"])
        self.assertIsNotNone(fields)
        self.assertEqual(fields["checks"], "ready-check: 0 problem(s)")
        self.assertIsNone(team.harness_fields(report.replace("`ready-check: 0 problem(s)`  \n`all: 0 error(s)`", ""),
                                              ["READY", "REPO", "HEAD", "BASE", "HANDOFF", "CHECKS"]))

    def test_full_harness_verdict_is_stored_and_delivered(self):
        builder, reviewer = "agy-docs-1", "review-1"
        team.save_agent(dict(self.agent, name=builder))
        self.agent = dict(self.agent, name=reviewer)
        team.save_agent(self.agent)
        self.graph(dict(id="docs", agent=builder), dict(id="fidelity", agent=reviewer, deps=["docs"]))
        head, base = "1" * 40, "2" * 40
        ready = (f"READY: WP-docs-001\nREPO: core\nBRANCH: docs\nHEAD: {head}\nBASE: {base}\n"
                 "HANDOFF: work/handoffs/WP-docs-001.md\nCHECKS: fixture -> passed")
        self.running("docs", builder)
        team.dag_turn_done("main", "docs", builder, "ok", ready, 1)
        header = f"VERDICT: conditions\nGATE: fidelity\nPACKAGE: WP-docs-001\nHEAD: {head}\nBASE: {base}\n"
        last_condition = "\nC2. Keep the compatibility condition at the end."
        verdict = header + "x" * (16_000 - len(header) - len(last_condition)) + last_condition
        self.running("fidelity", reviewer)
        team.enqueue(reviewer, "Review docs", node=dict(graph="main", id="fidelity", attempt=1))
        self.assertEqual(self.run_stub("dag", "set", "fidelity", "--status", "done", "--result", verdict), "ok")

        task = json.loads(self.cli("dag", "show", "fidelity", "--json"))
        graph = json.loads(self.cli("dag", "show", "--json"))
        self.assertEqual(self.node("fidelity")["result"], verdict)
        self.assertEqual(task["result"], verdict)
        self.assertEqual(next(n for n in graph["nodes"] if n["id"] == "fidelity")["result"], verdict)

        team.graph_edit("main", lambda graph: graph.update(autopilot=True))
        with patch("team.start_runner"):
            self.assertEqual(team.dag_advance("main"), ["docs"])
        _, msgs, _ = team.next_turn_messages(builder)
        self.assertEqual(msgs[0]["context"][0]["text"], verdict)
        self.assertIn(last_condition, team.message_block(msgs, {}))
        log = self.cli("logs", "dag")
        self.assertIn("fidelity verdict conditions", log)
        self.assertIn('"result_chars": 16000', log)
        self.assertNotIn(last_condition.strip(), log)

    def test_group_wait_label_and_runner_events(self):
        adir = team.agent_dir(self.agent["name"])
        team.atomic_write(adir / "runner.lock", json.dumps(dict(pid=os.getpid())))
        team.atomic_write(adir / "turn.wait", json.dumps(dict(runner=os.getpid(), reason="group cap")))
        self.assertIn("waiting for a slot in group arch", self.cli("list"))
        adir.joinpath("runner.lock").unlink()
        adir.joinpath("turn.wait").unlink()
        team.enqueue(self.agent["name"], "fixture")
        def pause(_):
            team.atomic_write(adir / "stop.flag", "")
        with patch("team.reserve_turn", side_effect=lambda name, slot, held: held.update(reason="group cap", group="arch")), \
                patch("team.time.sleep", side_effect=pause):
            team.cmd_run(team._ns(name=self.agent["name"]))
        log = self.cli("logs", "runner")
        for s in ("runner start", "waiting for turn", "group cap", "runner exit", "stopped before turn"):
            self.assertIn(s, log)

    def test_dag_set_dep_refuses_before_changing_task_status(self):
        self.graph(dict(id="build", agent=self.agent["name"]),
                   dict(id="gate", agent="review-1"))
        self.cli("dag", "set", "gate", "--status", "blocked")
        before = self.node("gate")
        with self.assertRaises(subprocess.CalledProcessError) as refused:
            self.cli("dag", "set", "gate", "--dep", "build", "--status", "pending")
        self.assertEqual(refused.exception.returncode, 2)
        self.assertIn("Use team dag link DEP TASK", refused.exception.stderr)
        self.assertEqual(self.node("gate"), before)

        self.cli("dag", "link", "build", "gate")
        self.cli("dag", "set", "gate", "--status", "pending")
        graph = team.load_graph("main")
        self.assertEqual(team.node_state(graph, graph["nodes"]["gate"]), "waiting")

    def test_brief_shows_a_lead_note_left_since_the_previous_brief(self):
        g = dict(id="migration", title="Migration")
        hist = [dict(status="pending", by="lead", note="created"),
                dict(status="running", by="autopilot", note="briefed b"),
                dict(status="failed", by="b", note="403"),
                dict(status="pending", by="lead", note="continue from your worktree as it is"),
                dict(status="running", by="autopilot", note="briefed b")]
        n = dict(id="t1", title="T", attempts=1, history=hist)
        self.assertIn("continue from your worktree as it is", team.node_brief(g, n))
        n["history"] = [dict(status="running", by="autopilot", note="briefed b")]      # a first brief: no note
        self.assertNotIn("sent back", team.node_brief(g, n))
        n["history"] = hist[:4] + [dict(status="running", by="autopilot", note="briefed b"),
                                   dict(status="done", by="b"), dict(status="running", by="autopilot", note="briefed b")]
        self.assertNotIn("continue from your worktree", team.node_brief(g, n))

    def test_turn_slots_admit_older_waiter_before_newer_caller(self):
        self.cli("project", "set", "--max-running", "1", "--group-cap", "arch=2")
        old_name, new_name = "builder-old", "builder-new"
        team.save_agent(dict(self.agent, name=old_name))
        team.save_agent(dict(self.agent, name=new_name))
        old_wait = team.agent_dir(old_name) / "turn.wait"
        team.atomic_write(old_wait, json.dumps(dict(runner=os.getpid(), since=time.time() - 60, group="arch")))
        with patch("team.pid_alive", side_effect=lambda pid: pid == os.getpid()):
            newer = {}
            self.assertFalse(team.reserve_turn(new_name, team.agent_dir(new_name) / "turn.slot", newer))
            self.assertEqual(newer["reason"], "turn slot")
            since = newer["since"]
            self.assertFalse(team.reserve_turn(new_name, team.agent_dir(new_name) / "turn.slot", newer))
            self.assertEqual(newer["since"], since)
            self.assertTrue(team.reserve_turn(old_name, team.agent_dir(old_name) / "turn.slot", {}))
            self.assertFalse(team.reserve_turn(new_name, team.agent_dir(new_name) / "turn.slot", {}))
        team.agent_dir(old_name).joinpath("turn.slot").unlink()
        old_wait.unlink()

        dead_wait = team.agent_dir(old_name) / "turn.wait"
        team.atomic_write(dead_wait, json.dumps(dict(runner=987654321, since=time.time() - 60, group="arch")))
        with patch("team.pid_alive", side_effect=lambda pid: pid == os.getpid()):
            self.assertTrue(team.reserve_turn(new_name, team.agent_dir(new_name) / "turn.slot", {}))
        team.agent_dir(new_name).joinpath("turn.slot").unlink()
        dead_wait.unlink()

    @unittest.skipUnless(os.name == "nt", "Windows job flags")
    def test_windows_breakaway_refusal_is_logged(self):
        with patch("team.subprocess.Popen", side_effect=[PermissionError("private error text"), object()]) as spawn:
            team.spawn_runner(self.agent["name"], self.env)
        self.assertTrue(spawn.call_args_list[0].kwargs["creationflags"] & 0x01000000)
        self.assertFalse(spawn.call_args_list[1].kwargs["creationflags"] & 0x01000000)
        log = self.cli("logs", "runner")
        self.assertIn("breakaway fallback", log)
        self.assertNotIn("private error text", log)

    def test_rotation_keeps_three_backups(self):
        handler = team.RotatingFileHandler
        def small_file(path, **kwargs):
            return handler(path, **dict(kwargs, maxBytes=200))
        with patch("team.RotatingFileHandler", side_effect=small_file):
            for i in range(15):
                team.diagnostic("runner", "fixture", agent=self.agent["name"], index=i)
        path = team.diagnostic_path("runner")
        self.assertEqual(sorted(p.name for p in path.parent.glob("runner.log*")),
                         ["runner.log", "runner.log.1", "runner.log.2", "runner.log.3"])
        self.assertIn('"index": 14', self.cli("logs", "runner", "-n", "1"))

    def test_server_logs_metadata_and_shutdown(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        proc = subprocess.Popen([sys.executable, "-B", str(team.TOOL_DIR / "team.py"), "serve", "--port", str(port)],
                                env=self.env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            line = proc.stdout.readline()
            url = line.split()[2]
            data = json.dumps(dict(project="sandbox", action="note", text="private message body")).encode()
            req = urllib.request.Request(url + "/api/act", data=data, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=5) as response:
                self.assertTrue(json.load(response)["ok"])
            team.atomic_write(team.HOME / "server.json", json.dumps(dict(pid=proc.pid)))
            self.assertIn("dashboard server stopped", self.cli("app", "--stop"))
            self.assertEqual(proc.wait(timeout=5), 0)
            log = self.cli("logs", "server", "-n", "10")
            for s in ("server start", '"version"', "dashboard action", '"action": "note"', "server shutdown", "team app --stop"):
                self.assertIn(s, log)
            self.assertNotIn("private message body", log)
            rpc = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(
                name="team_logs", arguments=dict(kind="server", lines=1)))
            self.assertIn("server shutdown", self.cli("mcp", input=json.dumps(rpc) + "\n"))
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.communicate(timeout=5)


class HarnessTargetTests(unittest.TestCase):
    """7 Dec: a gate reopened after a main-merge fix task was briefed with the old, already approved HEAD."""

    def graph(self, gate_status):
        def build(i, head, ended):
            return {"id": i, "agent": "parity-3", "status": "done", "ended": ended,
                    "harness": {"ready": {"ready": "pkg", "repo": "core", "branch": "wp/pkg", "head": head}}}
        old, new = "a" * 40, "b" * 40
        gate = {"id": "cr-pkg", "agent": "code-review-4", "status": gate_status, "deps": ["pkg", "fix-pkg-main"],
                "result": f"VERDICT: approve\nGATE: quality\nPACKAGE: pkg\nHEAD: {old}\nBASE: cccccccccccccccccccccccccccccccccccccccc\n"}
        return {"nodes": {"pkg": build("pkg", old, 1), "fix-pkg-main": build("fix-pkg-main", new, 2), "cr-pkg": gate}}, old, new

    def test_a_reopened_gate_targets_the_latest_round(self):
        g, _, new = self.graph("pending")
        self.assertEqual(team.harness_target(g, g["nodes"]["cr-pkg"])["harness"]["ready"]["head"], new)

    def test_a_done_gate_keeps_the_build_its_verdict_names(self):
        g, old, _ = self.graph("done")
        self.assertEqual(team.harness_target(g, g["nodes"]["cr-pkg"])["harness"]["ready"]["head"], old)

    def branch_alias_graph(self):
        head, base = "e" * 40, "a" * 40
        def build(nid, sha, ended, branch="wp/current", package="current", handoff=None):
            return dict(id=nid, agent="builder-1", status="done", ended=ended, harness=dict(
                ready=dict(ready=package, repo="core", branch=branch, head=sha, handoff=handoff)))
        nodes = {
            "original": build("original", base, 1, package="WP-original",
                              handoff="work/handoffs/WP-member-015.md"),
            "fix": build("fix", head, 2, handoff="work/handoffs/WP-member-015.md"),
            "lane-fix": build("lane-fix", head, 3),
            "recording": build("recording", "b" * 40, 4, branch="wp/recording", package="recording",
                               handoff="work/handoffs/recording-only.md"),
        }
        nodes["gate"] = dict(id="gate", agent="review-2", status="review", deps=list(nodes))
        report = f"VERDICT: approve\nGATE: fidelity\nPACKAGE: WP-member-015\nHEAD: {head}\nBASE: {base}"
        return dict(nodes=nodes), report

    def test_matching_head_on_one_branch_uses_latest_ended_dependency(self):
        g, report = self.branch_alias_graph()
        self.assertEqual(team.harness_target(g, g["nodes"]["gate"], report)["id"], "lane-fix")
        g["nodes"]["lane-fix"]["harness"]["ready"]["branch"] = "wp/another"
        self.assertIsNone(team.harness_target(g, g["nodes"]["gate"], report))

    def test_review_accepts_same_branch_package_and_handoff_aliases(self):
        for package in ("WP-member-015", "WP-original"):
            for agent, gate in (("review-2", "fidelity"), ("code-review-2", "quality")):
                with self.subTest(package=package, gate=gate):
                    g, report = self.branch_alias_graph()
                    n = g["nodes"]["gate"]
                    n["agent"] = agent
                    report = report.replace("WP-member-015", package).replace("fidelity", gate)
                    self.assertEqual(team.harness_accept_review(g, n, report, {})[0], "done")
                    self.assertEqual(g["nodes"]["lane-fix"]["harness"]["verdicts"][gate]["package"], "current")

    def test_review_aliases_keep_gate_decision_and_exact_head_checks(self):
        for old, new in (("WP-member-015", "recording-only"), ("WP-member-015", "unknown"),
                         ("GATE: fidelity", "GATE: quality"), ("VERDICT: approve", "VERDICT: maybe"),
                         ("HEAD: " + "e" * 40, "HEAD: " + "f" * 40)):
            with self.subTest(replacement=new):
                g, report = self.branch_alias_graph()
                self.assertEqual(team.harness_accept_review(g, g["nodes"]["gate"], report.replace(old, new), {})[0],
                                 "review")


class ExpandShaTests(unittest.TestCase):
    """10 Dec: parity-3's READY named a full HEAD with a typo in its tail, so both gates' verdicts could not match."""

    def test_a_full_sha_with_a_wrong_tail_is_corrected_from_its_prefix(self):
        with tempfile.TemporaryDirectory(prefix=".team-test-", dir=Path.cwd()) as repo:
            git = ["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
            subprocess.run(git[:3] + ["init", "-q"], check=True)
            subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "x"], check=True)
            head = subprocess.run(git[:3] + ["rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            wrong = head[:12] + ("0" if head[12] != "0" else "1") * 28
            unknown = ("f" if head[0] != "f" else "e") * 40
            with patch.object(team, "read_json", return_value={"cwd": repo}), \
                    patch.object(team, "agent_dir", return_value=Path(repo)), \
                    patch.object(team, "project_info", side_effect=Exception("no project")):
                n = {"agent": "parity-3"}
                self.assertEqual(team.harness_expand_shas(n, f"READY: pkg\nHEAD: {wrong}\n"), f"READY: pkg\nHEAD: {head}\n")
                self.assertEqual(team.harness_expand_shas(n, f"HEAD: {head}\n"), f"HEAD: {head}\n")
                self.assertEqual(team.harness_expand_shas(n, f"HEAD: {unknown}\n"), f"HEAD: {unknown}\n")
                self.assertEqual(team.harness_expand_shas(n, f"HEAD: {head[:8]}\n"), f"HEAD: {head}\n")


if __name__ == "__main__":
    unittest.main()
