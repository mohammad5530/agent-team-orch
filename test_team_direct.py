"""Direct agents: triggered by the lead alone, with their own rules, no team around them and no turn limit."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import team


class DirectAgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        for name, value in (("HOME", root), ("PROJECTS", root / "projects")):
            p = mock.patch.object(team, name, value)
            p.start()
            self.addCleanup(p.stop)
        folder = team.PROJECTS / "demo"
        (folder / "rules").mkdir(parents=True)
        (folder / "agents").mkdir()
        (folder / "project.json").write_text(json.dumps(dict(
            id="demo", name="Demo", root=str(root), turn_timeout=60, codex_tool_output_tokens=5000,
            codex_compact_tokens=160000)), encoding="utf-8")
        (folder / "rules.md").write_text("TEAM WORKFLOW RULES", encoding="utf-8")
        old = team.PROJECT, team.AGENTS
        self.addCleanup(lambda: (setattr(team, "PROJECT", old[0]), setattr(team, "AGENTS", old[1])))
        team.use_project("demo")
        for p in (mock.patch.object(team, "start_runner"), mock.patch.dict(os.environ, {"TEAM_CODEX_BIN": "codex"})):
            p.start()
            self.addCleanup(p.stop)

    def run_team(self, *argv):
        import contextlib, io, sys
        with mock.patch.object(sys, "argv", ["team.py", *argv]), contextlib.redirect_stdout(io.StringIO()):
            team.main()

    def spawn(self, name, **kw):
        return team.create_agent(name, "Hello", **kw)

    def direct_rules(self, text="DIRECT RULES"):
        team.group_rules_path("direct").write_text(text, encoding="utf-8")

    def test_a_direct_agent_gets_its_own_rules_and_no_team(self):
        self.direct_rules()
        self.spawn("builder-1", role="Team builder")
        text = team.preamble(self.spawn("codex-1", direct=True))
        self.assertIn("DIRECT RULES", text)
        self.assertNotIn("TEAM WORKFLOW RULES", text)
        self.assertNotIn("builder-1", text)

    def test_without_direct_rules_the_projects_rules_still_hold(self):
        self.assertIn("TEAM WORKFLOW RULES", team.preamble(self.spawn("codex-1", direct=True)))

    def test_team_agents_are_unchanged_and_do_not_see_a_direct_agent(self):
        self.direct_rules()
        self.spawn("codex-1", direct=True)
        a = self.spawn("builder-1")
        self.assertNotIn("direct", a)
        self.assertNotIn("turn_timeout", a)
        text = team.preamble(a)
        self.assertIn("TEAM WORKFLOW RULES", text)
        self.assertNotIn("codex-1", text)

    def test_limits_stay_and_the_projects_token_caps_do_not_apply(self):
        self.direct_rules()
        a = self.spawn("codex-1", direct=True, limits=dict(deny_commands=["git push"]))
        self.assertEqual(0, a["turn_timeout"])
        self.assertIn("Never run: `git push`", team.rules_text(a))
        self.assertNotIn("tool_output_token_limit=5000", " ".join(team.codex_cmd(a, "last.md")))
        self.assertIn("tool_output_token_limit=5000", " ".join(team.codex_cmd(self.spawn("builder-1"), "last.md")))

    def test_a_direct_agent_compacts_at_300k_in_a_window_that_allows_it(self):
        cmd = " ".join(team.codex_cmd(self.spawn("codex-1", direct=True), "last.md"))
        self.assertIn("model_auto_compact_token_limit=300000", cmd)
        self.assertNotIn("160000", cmd)
        self.assertGreater(team.DIRECT_CONTEXT_WINDOW * 0.9, team.DIRECT_COMPACT_TOKENS)

    def test_a_direct_agent_keeps_its_thread_when_a_new_task_or_a_failed_resume_comes(self):
        a = dict(thread_id="thread-1", thread_task="first")
        lost = "thread/resume failed: failed to read session metadata"
        self.assertTrue(team.starts_new_thread(a, "second"))
        self.assertTrue(team.drops_lost_thread(a, lost))
        a["direct"] = True
        self.assertFalse(team.starts_new_thread(a, "second"))
        self.assertFalse(team.drops_lost_thread(a, lost))

    def test_direct_agents_do_not_count_toward_the_owners_number_of_agents(self):
        team.atomic_write(team.PROJECTS / "demo" / "policy.json", json.dumps(dict(max_agents=1, max_sandbox="workspace-write")))
        with mock.patch.object(team, "acting_as", return_value="lead"):
            self.spawn("codex-1", direct=True)
            self.spawn("builder-1")
            self.assertEqual("more than 1 agents", team.policy_refusal(new_agent=True))
            self.assertIsNone(team.policy_refusal(new_agent=True, direct=True))
            self.assertIn("danger-full-access", team.policy_refusal(sandbox="danger-full-access", new_agent=True, direct=True))

    def test_direct_agents_take_no_turn_slot_of_the_team(self):
        project = team.PROJECTS / "demo" / "project.json"
        project.write_text(json.dumps(dict(json.loads(project.read_text(encoding="utf-8")), max_running=1)), encoding="utf-8")
        for name in ("codex-1", "codex-2", "builder-1", "builder-2"):
            self.spawn(name, direct=name.startswith("codex"))
        slot = lambda n: team.reserve_turn_locked(n, team.agent_dir(n) / "turn.slot")
        with mock.patch.dict(os.environ):
            os.environ.pop("TEAM_MAX_RUNNING", None)
            self.assertEqual([True, True, True, False], [slot(n) for n in ("codex-1", "builder-1", "codex-2", "builder-2")])

    def test_the_test_database_tool_reaches_only_the_agents_own_instance(self):
        for action in ("create", "reset", "destroy"):
            self.assertIn("own-codex-1", team.test_db_command("codex-1", action))
        cmd = team.test_db_command("codex-1", "query", sql="SELECT COUNT(*) FROM Member")
        self.assertEqual("SELECT COUNT(*) FROM Member", cmd[-1])
        for bad in (dict(action="qa-query"), dict(action="query", sql="DELETE FROM Member"), dict(action="query"),
                    dict(action="query", sql="SELECT 1", database="primary --context x"),
                    dict(action="create", profile="wave1 --id other")):
            with self.assertRaises(team.Fail):
                team.test_db_command("codex-1", **bad)

    def test_only_a_marked_agent_may_use_the_test_database_tool(self):
        a = self.spawn("codex-1", direct=True)
        with mock.patch.dict(os.environ, {"TEAM_AGENT": "codex-1"}), mock.patch.object(team.subprocess, "run") as run:
            with self.assertRaises(team.Fail):
                team.cmd_test_db(team._ns(action="destroy"))
            run.assert_not_called()
            a["test_db"] = True
            team.save_agent(a)
            run.return_value = mock.Mock(returncode=0, stdout=b"Server=127.0.0.1;Password=abc123;x")
            with mock.patch("builtins.print") as said:
                team.cmd_test_db(team._ns(action="create"))
            self.assertNotIn("abc123", str(said.call_args_list))

    def test_asking_again_for_a_database_that_exists_is_no_failure(self):
        a = self.spawn("codex-1", direct=True)
        a["test_db"] = True
        team.save_agent(a)
        with mock.patch.dict(os.environ, {"TEAM_AGENT": "codex-1"}), mock.patch.object(team.subprocess, "run") as run:
            run.return_value = mock.Mock(returncode=1, stdout=b"An instance named 'own-codex-1' already exists.")
            with mock.patch("builtins.print") as said:
                team.cmd_test_db(team._ns(action="create"))
        self.assertIn(".env.vodb", str(said.call_args_list))

    def test_the_mcp_tools_of_a_new_agent_can_be_narrowed(self):
        a = self.spawn("codex-1", direct=True, mcp=["gitlab"], mcp_tools=["gitlab/get_file"])
        self.assertEqual(["get_file"], team.mcp_tool_names(a, "gitlab"))

    def test_only_a_direct_agent_with_command_rules_gets_a_trusted_folder(self):
        near = tempfile.TemporaryDirectory(prefix="team-test-", dir=Path(team.__file__).parent)   # a path without a dot
        self.addCleanup(near.cleanup)
        cwd = Path(near.name) / "work"
        (cwd / ".codex" / "rules").mkdir(parents=True)
        self.assertIn("trust_level", " ".join(team.codex_cmd(self.spawn("codex-1", direct=True, cwd=str(cwd)), "last.md")))
        self.assertNotIn("trust_level", " ".join(team.codex_cmd(self.spawn("codex-2", direct=True), "last.md")))
        self.assertNotIn("trust_level", " ".join(team.codex_cmd(self.spawn("builder-1", cwd=str(cwd)), "last.md")))

    def test_a_direct_agent_has_the_whole_rule_book_in_view(self):
        import subprocess
        self.direct_rules()
        repo = Path(self.tmp.name) / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / "AGENTS.md").write_text("MAP", encoding="utf-8")
        (repo / "CLAUDE.md").write_text("RULE ONE\n" + "x" * 60000 + "\nLAST RULE", encoding="utf-8")
        a = self.spawn("codex-1", direct=True, cwd=str(repo))
        cmd = team.codex_cmd(a, Path("last.md"))
        team.codex_cmd(a, Path("last.md"))
        doc = (repo / team.DIRECT_DOC).read_text(encoding="utf-8")
        for part in ("MAP", "RULE ONE", "LAST RULE", "DIRECT RULES"):
            self.assertIn(part, doc)
        self.assertLess(len(doc.encode()), team.DIRECT_DOC_MAX_BYTES)
        self.assertIn(f"project_doc_max_bytes={team.DIRECT_DOC_MAX_BYTES}", cmd)
        self.assertIn(f"tool_output_token_limit={team.DIRECT_TOOL_OUTPUT_TOKENS}", cmd)
        status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True).stdout
        self.assertNotIn(team.DIRECT_DOC, status)
        self.assertEqual((repo / ".git/info/exclude").read_text(encoding="utf-8").count(team.DIRECT_DOC), 1)
        team.codex_cmd(self.spawn("builder-1", cwd=str(repo)), Path("last.md"))

    def test_commands_leave_the_sandbox_only_with_the_setting_and_the_limits(self):
        def flags(a):
            return " ".join(team.codex_cmd(a, Path("last.md")))
        never = 'approval_policy="never"'
        a = self.spawn("codex-1", direct=True)
        self.assertIn(never, flags(a))
        a["auto_review"] = True
        self.assertIn(never, flags(a))          # no limits written: nothing leaves the sandbox
        team.group_rules_path("auto-review").write_text('Refuse "push"\nand QA', encoding="utf-8")
        text = flags(a)
        self.assertNotIn(never, text)
        self.assertIn("--approvals-reviewer auto-review", text)
        self.assertIn('auto_review.policy="Refuse \\"push\\"\\nand QA"', text)
        self.assertIn('sandbox_mode="workspace-write"', text)
        self.assertIn("network_access=false", text)
        b = self.spawn("builder-1")
        b["auto_review"] = True
        self.assertIn(never, flags(b))

    def test_a_direct_agent_that_stops_half_way_is_sent_on_but_not_for_ever(self):
        import subprocess
        repo = Path(self.tmp.name) / "work"
        repo.mkdir()
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "base"], check=True)
        self.spawn("codex-1", direct=True, cwd=str(repo))
        d = team.agent_dir("codex-1")
        queue = d / "queue"

        def ends(text):
            for f in queue.glob("*.json"):
                f.unlink()
            a = team.load_agent("codex-1")
            a["turns"] = a.get("turns", 0) + 1
            team.save_agent(a)
            (d / "turns").mkdir(exist_ok=True)
            (d / "turns" / f"{a['turns']:04d}.last.md").write_text(text, encoding="utf-8")
            return team.send_on("codex-1")

        self.assertTrue(ends("The draft builds. Part a is incomplete."))
        self.assertIn("Go on now", json.loads(next(queue.glob("*.json")).read_text(encoding="utf-8"))["text"])
        self.assertFalse(team.send_on("codex-1"))       # a message is waiting already
        self.assertTrue(ends("NOT READY: part a is incomplete."))
        self.assertFalse(ends("Still not done."))       # nothing changed in its files: the brake
        (repo / "new.cs").write_text("class A;", encoding="utf-8")
        self.assertTrue(ends("I added a file."))
        self.assertFalse(ends("**READY: M9**"))
        (repo / "new.cs").write_text("class AB;", encoding="utf-8")
        self.assertTrue(ends("BLOCKED: the tests are unfinished"))      # no question asked: only unfinished work
        (repo / "new.cs").write_text("class ABC;", encoding="utf-8")
        with mock.patch.object(team, "questions", return_value={"Q1": {"text": "Which?"}}):
            self.assertFalse(ends("BLOCKED: every part needs the answer to Q1"))
        self.spawn("builder-1", cwd=str(repo))
        for f in (team.agent_dir("builder-1") / "queue").glob("*.json"):
            f.unlink()
        self.assertFalse(team.send_on("builder-1"))

    def test_the_persistent_mode_is_only_for_a_direct_agent(self):
        self.spawn("codex-1", direct=True)
        self.spawn("builder-1")
        self.run_team("set", "codex-1", "--effort", "persistent")
        self.assertIn("persistent", team.codex_cmd(team.load_agent("codex-1"), Path("last.md")))
        with self.assertRaises(SystemExit):
            self.run_team("set", "builder-1", "--effort", "persistent")
        self.assertNotEqual(team.load_agent("builder-1").get("effort"), "persistent")

    def test_a_team_agent_gets_no_generated_rule_book(self):
        repo = Path(self.tmp.name) / "plain"
        repo.mkdir()
        (repo / "CLAUDE.md").write_text("RULE", encoding="utf-8")
        team.codex_cmd(self.spawn("builder-1", cwd=str(repo)), Path("last.md"))
        self.assertFalse((repo / team.DIRECT_DOC).exists())

    def test_the_dashboard_is_told_which_agents_are_direct(self):
        self.spawn("codex-1", direct=True)
        self.spawn("builder-1")
        self.assertEqual({"codex-1": True, "builder-1": False},
                         {a["name"]: team.api_agent_summary(a)["direct"] for a in team.all_agents()})

    def test_the_script_around_codex_steps_is_not_shown_unless_it_failed(self):
        def ev(kind, **item):
            return dict(ts=1, event=dict(type="item." + kind, item=item))
        recs = [ev("started", id="a", type="tool_call", tool="exec"),
                ev("started", id="b", type="command_execution", command="git status", status="in_progress"),
                ev("completed", id="b", type="command_execution", command="git status", exit_code=0),
                ev("completed", id="a", type="tool_call", tool="exec"),
                ev("completed", id="c", type="tool_call", tool="wait"),
                ev("completed", id="d", type="tool_call", tool="exec", error="script error"),
                ev("completed", id="e", type="tool_call", tool="something_new")]
        got = team.codex_entries(recs)
        self.assertEqual(["command", "tool", "tool"], [e["kind"] for e in got])
        self.assertIn("script error", got[1]["args"])
        self.assertIn("something_new", got[2]["args"])

    def test_the_leads_words_are_kept_in_the_notes_of_a_direct_agent(self):
        repos = {n: Path(self.tmp.name) / n for n in ("codex-1", "builder-1")}
        for n, repo in repos.items():
            repo.mkdir()
            self.spawn(n, cwd=str(repo), **({"direct": True} if n == "codex-1" else {}))
        with mock.patch.object(team, "start_runner"), \
                mock.patch.object(team, "questions", return_value={"Q1": {"text": "Which setting?"}}):
            for n in repos:
                team.cmd_answer(team._ns(name=n, qid="Q1", text=["The named one."], file=None))
                team.cmd_send(team._ns(name=n, text=["Merge main later.\nNot now."], file=None))
        kept = (repos["codex-1"] / ".notes" / "lead-answers.md").read_text(encoding="utf-8")
        self.assertIn("Q1: Which setting?", kept)
        self.assertIn("Answer: The named one.", kept)
        self.assertIn("Message: Merge main later.", kept)
        self.assertIn("Not now.", kept)
        self.assertFalse((repos["builder-1"] / ".notes").exists())

    def test_the_shared_rules_name_the_agent_that_reads_them(self):
        self.direct_rules("Your database is `own-{agent}`.")
        team.group_rules_path("auto-review").write_text("Its clone is _wt/{agent}.", encoding="utf-8")
        for name in ("codex-1", "codex-2"):
            a = self.spawn(name, direct=True)
            a["auto_review"] = True
            self.assertIn(f"`own-{name}`", team.rules_text(a))
            self.assertIn(f"_wt/{name}.", " ".join(team.codex_cmd(a, Path("last.md"))))

    def test_a_paused_team_holds_a_direct_agent_unless_it_is_allowed(self):
        hold = team.PROJECTS / "demo" / "hold-runners.json"
        hold.write_text(json.dumps(dict(reason="paused", allow=[])), encoding="utf-8")
        self.assertEqual("paused", team.runner_hold("codex-1"))
        hold.write_text(json.dumps(dict(reason="paused", allow=["codex-1"])), encoding="utf-8")
        self.assertIsNone(team.runner_hold("codex-1"))
        self.assertEqual("paused", team.runner_hold("builder-1"))


if __name__ == "__main__":
    unittest.main()
