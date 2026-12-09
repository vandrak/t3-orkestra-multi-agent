import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).parents[1] / "skills/t3-orkestra"
CHAINS = SKILL / "scripts/chains.py"
LANES = SKILL / "scripts/lanes.py"
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}


def run(script, *args, cwd=None):
    return subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", cwd=cwd, env=ENV)


def git(repo, *args):
    out = subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args], capture_output=True,
                         text=True, encoding="utf-8", env=ENV)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def target(**over):
    base = {"tool": "codex", "spawn": "cli", "providerInstanceId": "p1", "model": "m1", "options": {}, "private_ok": True}
    return {**base, **over}


class ChainsScriptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.file = Path(self.tmp.name) / "chains.json"

    def write(self, chains):
        self.file.write_text(json.dumps(chains), encoding="utf-8")

    def good(self):
        return {"worker": [target(), target(providerInstanceId="p2", model="m2", private_ok=False)],
                "advisor": [target(tool="claude-code", spawn="native", providerInstanceId="p3", model="m3")],
                "verifier": [target(tool="gemini-cli", providerInstanceId="p4", model="m4")]}

    def test_example_validates_only_with_placeholders_allowed(self):
        example = SKILL / "chains.example.json"
        self.assertEqual(run(CHAINS, "--file", example, "validate", "--allow-placeholders").returncode, 0)
        refused = run(CHAINS, "--file", example, "validate")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("still a placeholder", refused.stdout)

    def test_valid_file_and_each_kind_of_error(self):
        self.write(self.good())
        self.assertEqual(run(CHAINS, "--file", self.file, "validate").stdout.strip(), "ok")
        cases = [
            (lambda c: c["worker"][0].update(tool="vim"), "tool must be one of"),
            (lambda c: c["worker"][0].update(spawn="fork"), "spawn must be"),
            (lambda c: c["worker"][0].update(tool="cursor", spawn="cli"), "no known non-interactive command"),
            (lambda c: c["worker"][0]["options"].update(effort="max"), "effort above high"),
            (lambda c: c["worker"][0].update(private_ok="yes"), "private_ok"),
            (lambda c: c["worker"][0].update(model=""), "non-empty string"),
            (lambda c: c["worker"][0].pop("tool"), "keys must be exactly"),
            (lambda c: c.update(advisor=[]), "advisor: needs a non-empty list"),
        ]
        for mutate, message in cases:
            with self.subTest(message=message):
                chains = self.good()
                mutate(chains)
                self.write(chains)
                out = run(CHAINS, "--file", self.file, "validate")
                self.assertEqual(out.returncode, 1)
                self.assertIn(message, out.stdout)

    def test_same_provider_verifier_warns(self):
        chains = self.good()
        chains["verifier"] = [target(providerInstanceId="p1", model="other")]
        self.write(chains)
        out = run(CHAINS, "--file", self.file, "validate")
        self.assertEqual(out.returncode, 0)
        self.assertIn("warn: verifier", out.stdout)

    def test_pick_walks_the_chain_and_reports_exhaustion(self):
        self.write(self.good())
        first = json.loads(run(CHAINS, "--file", self.file, "pick", "--role", "worker").stdout)
        self.assertEqual((first["model"], first["launch"]), ("m1", ["codex", "exec"]))
        second = json.loads(run(CHAINS, "--file", self.file, "pick", "--role", "worker", "--skip", "p1:m1").stdout)
        self.assertEqual(second["model"], "m2")
        private = json.loads(run(CHAINS, "--file", self.file, "pick", "--role", "worker", "--private").stdout)
        self.assertEqual(private["model"], "m1")
        done = run(CHAINS, "--file", self.file, "pick", "--role", "worker", "--skip", "p1:m1", "p2:m2")
        self.assertEqual(done.returncode, 3)
        self.assertIn("exhausted", done.stdout)
        none_private = run(CHAINS, "--file", self.file, "pick", "--role", "verifier", "--private", "--skip", "p4:m4")
        self.assertEqual(none_private.returncode, 3)

    def test_native_target_has_no_launch_and_missing_file_is_clear(self):
        self.write(self.good())
        advisor = json.loads(run(CHAINS, "--file", self.file, "pick", "--role", "advisor").stdout)
        self.assertNotIn("launch", advisor)
        missing = run(CHAINS, "--file", Path(self.tmp.name) / "nope.json", "validate")
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("copy chains.example.json", missing.stderr)

    def test_invalid_json_is_reported_not_crashed(self):
        self.file.write_text("{oops", encoding="utf-8")
        out = run(CHAINS, "--file", self.file, "validate")
        self.assertNotIn("Traceback", out.stderr)
        self.assertIn("invalid JSON", out.stderr)


class LanesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.repo = root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        for rel in ("a/one.txt", "b/two.txt", "shared.txt"):
            path = self.repo / rel
            path.parent.mkdir(exist_ok=True)
            path.write_text("base\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        self.spec_file = root / "lanes.json"
        self.spec = {"gate": f'"{sys.executable}" -c "import sys; sys.exit(0)"',
                     "lanes": [{"name": "la", "owns": ["a/"]}, {"name": "lb", "owns": ["b/"]}]}
        self.save()
        self.dir = root / "lanes"

    def save(self):
        self.spec_file.write_text(json.dumps(self.spec), encoding="utf-8")

    def lanes(self, command, *extra):
        return run(LANES, command, self.spec_file, "--repo", self.repo, "--dir", self.dir, *extra)

    def commit_in(self, lane, rel, text):
        worktree = self.dir / lane
        (worktree / rel).parent.mkdir(exist_ok=True)
        (worktree / rel).write_text(text, encoding="utf-8")
        git(worktree, "add", "-A")
        git(worktree, "commit", "-q", "-m", f"{lane} work")

    def test_check_detects_overlap_bad_names_and_escapes(self):
        self.spec["lanes"].append({"name": "lc", "owns": ["a/sub/file.txt"]})
        self.save()
        out = run(LANES, "check", self.spec_file)
        self.assertEqual(out.returncode, 1)
        self.assertIn("overlap: la owns a/ and lc owns a/sub/file.txt", out.stdout)
        self.spec["lanes"] = [{"name": "../x", "owns": ["a"]}, {"name": "ok", "owns": ["../etc"]}]
        self.save()
        out = run(LANES, "check", self.spec_file)
        self.assertIn("name must match", out.stdout)
        self.assertIn("must be relative", out.stdout)
        self.spec["lanes"] = [{"name": "x", "owns": ["a"]}, {"name": "y", "owns": ["ab"]}]
        self.save()
        self.assertEqual(run(LANES, "check", self.spec_file).stdout.strip(), "ok")  # "a" vs "ab" are not nested

    def test_create_collect_picks_each_lane_and_clean_removes(self):
        self.assertEqual(self.lanes("create").returncode, 0)
        self.assertTrue((self.dir / "la" / "a/one.txt").exists())
        self.commit_in("la", "a/one.txt", "from a\n")
        self.commit_in("lb", "b/two.txt", "from b\n")
        out = self.lanes("collect")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual((self.repo / "a/one.txt").read_text(encoding="utf-8"), "from a\n")
        self.assertEqual((self.repo / "b/two.txt").read_text(encoding="utf-8"), "from b\n")
        self.assertEqual(git(self.repo, "rev-list", "--count", "HEAD"), "3")
        self.assertEqual(self.lanes("clean").returncode, 0)
        self.assertFalse((self.dir / "la").exists())

    def test_files_outside_owns_are_not_picked(self):
        self.lanes("create")
        self.commit_in("la", "b/two.txt", "sneaky\n")
        out = self.lanes("collect")
        self.assertEqual(out.returncode, 1)
        self.assertIn("la: SKIP touched files outside owns: b/two.txt", out.stdout)
        self.assertEqual((self.repo / "b/two.txt").read_text(encoding="utf-8"), "base\n")

    def test_uncommitted_and_empty_lanes_are_skipped(self):
        self.lanes("create")
        (self.dir / "la" / "a/one.txt").write_text("dirty\n", encoding="utf-8")
        out = self.lanes("collect")
        self.assertIn("la: SKIP uncommitted changes", out.stdout)
        self.assertIn("lb: SKIP no commits", out.stdout)
        self.assertEqual(self.lanes("clean").returncode, 1)  # dirty lane kept without --force
        self.assertEqual(self.lanes("clean", "--force").returncode, 0)

    def test_failing_gate_undoes_only_that_pick(self):
        self.spec["gate"] = f'"{sys.executable}" -c "import pathlib,sys; sys.exit(1 if pathlib.Path(\'b/two.txt\').read_text()==\'bad\\n\' else 0)"'
        self.save()
        self.lanes("create")
        self.commit_in("la", "a/one.txt", "good\n")
        self.commit_in("lb", "b/two.txt", "bad\n")
        out = self.lanes("collect")
        self.assertEqual(out.returncode, 1)
        self.assertIn("la: picked 1 commit(s)", out.stdout)
        self.assertIn("lb: GATE FAILED, pick undone", out.stdout)
        self.assertEqual((self.repo / "a/one.txt").read_text(encoding="utf-8"), "good\n")
        self.assertEqual((self.repo / "b/two.txt").read_text(encoding="utf-8"), "base\n")

    def test_conflict_is_aborted_and_reported(self):
        self.lanes("create")
        self.commit_in("la", "a/one.txt", "lane\n")
        (self.repo / "a/one.txt").write_text("driver\n", encoding="utf-8")
        git(self.repo, "commit", "-q", "-am", "driver change")
        out = self.lanes("collect")
        self.assertIn("la: CONFLICT", out.stdout)
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        self.assertEqual((self.repo / "a/one.txt").read_text(encoding="utf-8"), "driver\n")

    def test_dirty_driver_tree_refuses(self):
        self.lanes("create")
        (self.repo / "shared.txt").write_text("mine\n", encoding="utf-8")
        out = self.lanes("collect")
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("not clean", out.stderr)


if __name__ == "__main__":
    unittest.main()
