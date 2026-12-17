from unittest import TestCase
from sdlc.engine import ROOT, load
from tools.score import score


class Scoring(TestCase):
    def test_incomplete_and_failed_trials(self):
        tasks = load(ROOT / "evaluations/scenarios.json")
        observations = [dict(task=t["task"], checks=[True]*len(t["pass"]), trace="fixture")
                        for t in tasks]
        self.assertEqual(score(tasks, observations)["passed"], len(tasks))
        observations[0]["checks"][0] = False
        self.assertEqual(score(tasks, observations)["failed"], [1])
        with self.assertRaises(ValueError):
            score(tasks, observations[1:])
