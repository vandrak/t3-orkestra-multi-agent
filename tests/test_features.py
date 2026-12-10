import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_scripts import CHAINS, LANES, SKILL, git, run

PLAN = SKILL / "scripts/plan.py"


def task(name, **over):
    base = {"id": name, "role": "worker", "owns": [f"src/{name}/"], "depends_on": [], "est_tokens": 1000,
            "done_means": "python -m unittest"}
    return {**base, **over}


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.file = Path(self.tmp.name) / "plan.json"

    def check(self, spec, *extra):
        self.file.write_text(json.dumps(spec), encoding="utf-8")
        return run(PLAN, "check", self.file, *extra)

    def test_valid_plan_prints_waves_and_tokens(self):
        spec = {"tasks": [task("a"), task("b"), task("c", depends_on=["a", "b"], owns=["src/a/"])]}
        out = self.check(spec)
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertIn("wave 1: a, b", out.stdout)
        self.assertIn("wave 2: c", out.stdout)
        self.assertIn("estimated tokens: 3000", out.stdout)

    def test_parallel_overlap_is_rejected_but_ordered_overlap_is_fine(self):
        out = self.check({"tasks": [task("a", owns=["src/"]), task("b", owns=["src/b/x.py"])]})
        self.assertEqual(out.returncode, 1)
        self.assertIn("parallel overlap", out.stdout)
        ordered = self.check({"tasks": [task("a", owns=["src/"]), task("b", owns=["src/b/x.py"], depends_on=["a"])]})
        self.assertEqual(ordered.returncode, 0, ordered.stdout)

    def test_overlap_through_a_chain_of_dependencies_is_ordered(self):
        spec = {"tasks": [task("a", owns=["lib/"]), task("b", depends_on=["a"]),
                          task("c", depends_on=["b"], owns=["lib/x.py"])]}
        self.assertEqual(self.check(spec).returncode, 0)

    def test_each_kind_of_error(self):
        cases = [
            ([task("a"), task("a")], "duplicate id"),
            ([task("a", role="boss")], "role must be one of"),
            ([task("a", depends_on=["zzz"])], "unknown task"),
            ([task("a", depends_on=["b"]), task("b", depends_on=["a"])], "circular"),
            ([task("a", owns=[])], "needs owns"),
            ([task("a", done_means="")], "needs done_means"),
            ([task("a", est_tokens=-5)], "est_tokens"),
            ([task("a", depends_on=["a"])], "depends on itself"),
        ]
        for tasks, message in cases:
            with self.subTest(message=message):
                out = self.check({"tasks": tasks})
                self.assertEqual(out.returncode, 1)
                self.assertIn(message, out.stdout)

    def test_budget_cap_and_rates(self):
        spec = {"budget": {"max_tokens": 1400, "rates": {"worker": 1, "advisor": 5}},
                "tasks": [task("a"), task("p", role="advisor", owns=[], est_tokens=500, done_means="")]}
        out = self.check(spec)
        self.assertEqual(out.returncode, 2)
        self.assertIn("OVER BUDGET", out.stdout)
        spec["budget"]["max_tokens"] = 1500
        spec["tasks"][1]["est_tokens"] = 400
        out = self.check(spec, "--json")
        data = json.loads(out.stdout)
        self.assertEqual(out.returncode, 0)
        self.assertEqual(data["tokens"], 1400)
        self.assertEqual(data["weighted"], 3.0)

    def test_lanes_command_feeds_lanes_check(self):
        self.file.write_text(json.dumps({"tasks": [task("a"), task("b"), task("v", role="verifier", owns=[],
                                                                           depends_on=["a", "b"])]}), encoding="utf-8")
        out = run(PLAN, "lanes", self.file)
        self.assertEqual(out.returncode, 0, out.stderr)
        spec = json.loads(out.stdout)
        self.assertEqual([lane["name"] for lane in spec["lanes"]], ["a", "b"])
        lanes_file = Path(self.tmp.name) / "lanes.json"
        lanes_file.write_text(out.stdout, encoding="utf-8")
        self.assertEqual(run(LANES, "check", lanes_file).stdout.strip(), "ok")


class ClassifyTest(unittest.TestCase):
    def classify(self, text, attempt=0):
        out = run(CHAINS, "classify", text, "--attempt", attempt)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_transient_errors_retry_with_growing_wait_then_skip(self):
        first = self.classify("HTTP 429 Too Many Requests")
        second = self.classify("HTTP 429 Too Many Requests", 1)
        self.assertEqual((first["class"], first["action"]), ("rate", "retry"))
        self.assertGreater(second["wait_seconds"], first["wait_seconds"])
        self.assertEqual(self.classify("request timed out", 2)["action"], "skip")

    def test_quota_auth_and_model_errors_skip_at_once(self):
        self.assertEqual(self.classify("You exceeded your current quota (429)")["class"], "quota")
        self.assertEqual(self.classify("401 Unauthorized: invalid API key")["class"], "auth")
        self.assertEqual(self.classify("model not found: x")["action"], "skip")

    def test_unknown_error_stops(self):
        self.assertEqual(self.classify("segfault in the editor")["action"], "stop")


class LaneStatusTest(unittest.TestCase):
    def test_status_follows_a_lane_from_working_to_picked(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            (repo / "a").mkdir()
            (repo / "a/x.txt").write_text("1", encoding="utf-8")
            git(repo, "add", ".")
            git(repo, "commit", "-q", "-m", "base")
            spec = Path(tmp) / "lanes.json"
            spec.write_text(json.dumps({"lanes": [{"name": "one", "owns": ["a/"]}, {"name": "two", "owns": ["b/"]}]}),
                            encoding="utf-8")
            self.assertEqual(run(LANES, "create", spec, "--repo", repo).returncode, 0)

            def states():
                out = run(LANES, "status", spec, "--repo", repo, "--json")
                self.assertEqual(out.returncode, 0, out.stderr)
                return {row["lane"]: row["state"] for row in json.loads(out.stdout)}

            self.assertEqual(states(), {"one": "working", "two": "working"})
            lane = Path(tmp) / "repo-lanes" / "one"
            (lane / "a/x.txt").write_text("2", encoding="utf-8")
            self.assertEqual(states()["one"], "uncommitted")
            git(lane, "commit", "-qam", "lane one")
            self.assertEqual(states()["one"], "ready")
            other = Path(tmp) / "repo-lanes" / "two"
            (other / "elsewhere.txt").write_text("x", encoding="utf-8")
            git(other, "add", ".")
            git(other, "commit", "-qm", "wrong place")
            self.assertEqual(states()["two"], "outside-owns")
            self.assertEqual(run(LANES, "collect", spec, "--repo", repo).returncode, 1)
            self.assertEqual(states()["one"], "picked")


if __name__ == "__main__":
    unittest.main()
