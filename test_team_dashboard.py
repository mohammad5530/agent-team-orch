import json
import unittest

import team
import test_team_logging


def chat_items(page):
    return [item for turn in page["turns"] for item in turn["messages"] + turn["entries"]]


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_team_logging.LoggingTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.agent = self.fixture.agent
        self.name = self.agent["name"]
        self.folder = team.agent_dir(self.name) / "turns"

    def request(self, **query):
        return team.api("/api/agent", dict(project=["sandbox"], name=[self.name],
                                         **{k: [v] for k, v in query.items()}))

    def write_turn(self, turn, count, output=""):
        started = turn * 1000
        team.atomic_write(self.folder / f"{turn:04d}.meta.json", json.dumps(dict(
            turn=turn, started=started, status="ok", messages=[dict(sender="lead", text=f"Brief {turn}")])))
        rows = [
            dict(ts=started + i + 1, event=dict(type="item.completed", item=dict(
                id=f"message-{i}", type="agent_message", text=f"Message {turn}/{i}")))
            for i in range(count)
        ]
        if output:
            rows.append(dict(ts=started + count + 1, event=dict(type="item.completed", item=dict(
                id="long-output", type="command_execution", command="fixture", aggregated_output=output))))
        team.atomic_write(self.folder / f"{turn:04d}.events.jsonl",
                          "".join(json.dumps(row) + "\n" for row in rows))

    def test_chat_pages_and_live_delta_preserve_every_row(self):
        output = "Tool output\n" * 30_000
        for turn in range(1, 9):
            self.write_turn(turn, 32, output if turn == 8 else "")
        latest = self.request(view="chat")
        self.assertEqual(len(chat_items(latest)), 40)
        self.assertLess(len(json.dumps(latest)), 200_000)
        tool = chat_items(latest)[-1]
        self.assertTrue(tool["output_truncated"])
        self.assertLess(len(tool["output"]), 2000)
        self.assertEqual(self.request(item=tool["cursor"])["output"], output.rstrip())
        self.assertEqual(len(self.request(turns="all")["turns"]), 8)
        self.assertEqual(len(self.request(turns="2")["turns"]), 2)

        loaded = chat_items(latest)
        before = latest["before"]
        while before:
            page = self.request(before=before)
            self.assertLessEqual(len(chat_items(page)), 40)
            self.assertLess(len(json.dumps(page)), 200_000)
            loaded = chat_items(page) + loaded
            self.assertNotEqual(page["before"], before)
            before = page["before"]
        self.assertEqual(len(loaded), 265)
        self.assertEqual(len({item["cursor"] for item in loaded}), 265)
        self.assertEqual(loaded[0]["text"], "Brief 1")
        self.assertIsNone(self.request(before="../outside"))

        self.write_turn(9, 1)
        after = self.request(view="chat")
        delta = team.chat_delta(latest, after)
        self.assertEqual([item["text"] for item in chat_items(delta)], ["Brief 9", "Message 9/0"])
        self.assertEqual(team.chat_delta(after, after)["turns"], [])

    def test_chat_can_fill_the_gap_after_a_burst(self):
        self.write_turn(1, 55)
        initial = self.request(view="chat")
        self.write_turn(1, 151)
        current = self.request(view="chat")
        delta = team.chat_delta(initial, current)
        self.assertEqual(delta["first"], "1:112")
        self.assertEqual(delta["last"], "1:151")
        self.assertEqual(len(chat_items(delta)), 40)

        cursor = delta["first"]
        seen = []
        while cursor and tuple(map(int, cursor.split(":"))) > (1, 55):
            page = self.request(before=cursor)
            seen[:0] = [int(item["cursor"].split(":")[1]) for item in chat_items(page)]
            cursor = page["before"]
        self.assertEqual([index for index in seen if index > 55], list(range(56, 112)))

    def test_chat_serialized_budget(self):
        self.write_turn(1, 1)
        path = self.folder / "0001.events.jsonl"
        rows = [dict(ts=1001+i, event=dict(type="item.completed", item=dict(
            id=str(i), type="agent_message", text="\u4e16" * 15_000))) for i in range(8)]
        team.atomic_write(path, "".join(json.dumps(row) + "\n" for row in rows))
        page = self.request(view="chat")
        self.assertLess(len(json.dumps(page)), 200_000)
        self.assertIsNotNone(page["before"])

    def test_graph_normalizes_legacy_and_new_nodes(self):
        team.graph_create("main", nodes=[dict(id="legacy")])
        graph = team.load_graph("main")
        graph["nodes"]["legacy"].pop("spec")
        team.save_graph(graph)
        for summary in (False, True):
            self.assertEqual(team.graph_view(graph, summary=summary)["nodes"][0]["spec"], "")
        team.graph_edit("main", lambda g: g["nodes"].update(new=dict(id="new")))
        node = team.load_graph("main")["nodes"]["new"]
        self.assertEqual(node["spec"], "")
        self.assertIsInstance(node["created"], (int, float))
        self.assertIsNone(node["hold"])
