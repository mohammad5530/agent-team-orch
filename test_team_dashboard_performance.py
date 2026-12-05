import concurrent.futures
import json
import os
import threading
import unittest
from unittest.mock import patch

import team
import test_team_logging


class DashboardPerformanceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_team_logging.LoggingTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()

    def test_questions_are_cached_until_an_answer_is_published(self):
        name = self.fixture.agent["name"]
        team.emit(name, "question", qid="Q1", text="A scratch question")
        self.assertIn("Q1", team.dashboard_questions(name))
        with patch("team.read_json", side_effect=AssertionError("question was reread")):
            self.assertIn("Q1", team.dashboard_questions(name))
        answer = team.agent_dir(name) / "answers" / "Q1.json"
        team.atomic_write(answer, json.dumps({"text": "Answered"}))
        self.assertEqual(team.dashboard_questions(name), {})
        team.emit(name, "question", qid="Q2", text="A second question")
        self.assertEqual(set(team.dashboard_questions(name)), {"Q2"})

    def test_project_and_owner_context_are_thread_local(self):
        self.fixture.cli("project", "add", "other", "--root", self.fixture.agent["cwd"])
        projects = threading.Barrier(2)
        def receive(pid, role):
            team._request.project = team._request.agents = team._request.actor = None
            try:
                team.use_project(pid)
                team.set_actor(role)
                projects.wait(timeout=3)
                return team.current_project(), team.current_agents().parent.name, team.acting_as()
            finally:
                del team._request.project, team._request.agents, team._request.actor
        with concurrent.futures.ThreadPoolExecutor() as pool:
            left = pool.submit(receive, "sandbox", "owner")
            right = pool.submit(receive, "other", None)
            self.assertEqual(left.result(timeout=5), ("sandbox", "sandbox", "owner"))
            self.assertEqual(right.result(timeout=5), ("other", "other", None))

    def test_slow_graph_build_does_not_block_state_snapshot(self):
        cache = team.DashboardSnapshots()
        entered, finish = threading.Event(), threading.Event()
        def slow():
            entered.set()
            if not finish.wait(5):
                raise TimeoutError("test gate")
            return {"nodes": []}
        with concurrent.futures.ThreadPoolExecutor() as pool:
            graph = pool.submit(cache.get, "graphs", 1, slow)
            try:
                self.assertTrue(entered.wait(2))
                state = pool.submit(cache.get, "state", 1, lambda: {"agents": []})
                self.assertEqual(state.result(timeout=2), {"agents": []})
                self.assertIsNone(cache.get("graphs", 1, self.fail))
            finally:
                finish.set()
            value = graph.result(timeout=2)
            self.assertIs(cache.get("graphs", 1, self.fail), value)
