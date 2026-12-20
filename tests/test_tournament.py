"""Regression checks for round editing, pairing and completion."""
import unittest

from backend.tournament import ApiError, advance_round, create_tournament, save_results, standings


class TournamentTest(unittest.TestCase):
    def setUp(self):
        self.state = create_tournament({
            "name": "积分赛",
            "rounds_total": 2,
            "teams": [{"name": name} for name in "ABCD"],
        })
        self.rounds = self.state["tournament"]["rounds"]
        self.results = [
            {"table": 1, "result": "home", "delta": 4},
            {"table": 2, "result": "draw", "delta": 0},
        ]

    def test_invalid_results_leave_whole_round_unchanged(self):
        with self.assertRaises(ApiError):
            advance_round(self.state)
        self.results[1]["delta"] = 3
        with self.assertRaises(ApiError):
            save_results(self.state, self.results)
        self.assertTrue(all(m["result"] is None for m in self.rounds[0]["matches"]))

    def test_edit_then_finish(self):
        save_results(self.state, self.results)
        self.assertEqual(standings(self.state)[0]["name"], "A")
        self.results[0]["result"] = "away"
        save_results(self.state, self.results)
        self.assertEqual(standings(self.state)[0]["name"], "B")
        advance_round(self.state)
        self.assertEqual(len(self.rounds), 2)
        pairs = {frozenset([m["home"], m["away"]]) for r in self.rounds for m in r["matches"]}
        self.assertEqual(len(pairs), 4)
        save_results(self.state, self.results)
        advance_round(self.state)
        self.assertEqual(self.state["tournament"]["status"], "finished")
        with self.assertRaises(ApiError):
            save_results(self.state, self.results)
        with self.assertRaises(ApiError):
            advance_round(self.state)
