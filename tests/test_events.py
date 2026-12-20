"""File-backed event operations and compatibility with existing saves."""
import json
import tempfile
import unittest
from pathlib import Path

from backend.errors import ApiError
from backend.events import Events
from backend.tournament import create_tournament


class EventsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "tournaments.json"
        self.payload = {"name": "测试赛", "teams": [{"name": n} for n in "ABCD"], "rounds_total": 2}

    def test_migration_once(self):
        legacy = self.path.with_name("tournament.json")
        legacy.write_text(json.dumps(create_tournament(self.payload)), encoding="utf-8")
        events = Events(self.path, legacy)
        self.assertEqual(events.state()["tournament"]["id"], 1)
        self.assertEqual(events.create(self.payload)["id"], 2)
        events.delete(1)
        self.assertEqual([e["id"] for e in Events(self.path, legacy).summaries()], [2])

    def test_round_commit_and_rollback(self):
        events = Events(self.path)
        self.assertIsNone(events.state()["tournament"])
        created = events.create(self.payload)
        results = [{"table": n, "result": "home", "delta": 4} for n in (1, 2)]
        events.update_round(created["id"], results)
        before = self.path.read_bytes()
        with self.assertRaises(ApiError):
            events.update_round(created["id"], results[:1])
        self.assertEqual(self.path.read_bytes(), before)
        events.update_round(created["id"], advance=True)
        self.assertEqual(Events(self.path).summaries()[0]["round"], 2)
