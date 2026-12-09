import json
import re
import unittest
from pathlib import Path

SKILL = Path(__file__).parents[1] / "skills/t3-orkestra"
TARGET_KEYS = {"tool", "spawn", "providerInstanceId", "model", "options", "private_ok"}
TOOLS = {"claude-code", "codex", "gemini-cli", "opencode", "cursor", "copilot-cli", "antigravity", "t3-code"}
PLACEHOLDER = re.compile(r"<[^<>]+>")
EFFORTS = {"low", "medium", "high"}


def load():
    return json.loads((SKILL / "chains.example.json").read_text(encoding="utf-8"))


class ChainsTest(unittest.TestCase):
    def test_example_matches_the_skill(self):
        chains = load()
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        roles = [key for key in chains if not key.startswith("_")]
        self.assertEqual(roles, ["worker", "advisor", "verifier"])
        for role in roles:
            self.assertIn(f"| {role} |", text)
            for target in chains[role]:
                self.assertEqual(set(target), TARGET_KEYS)
                self.assertTrue(target["model"].startswith("<"), "example must not name real models")

    def test_every_role_has_a_non_empty_chain(self):
        chains = load()
        for role in ("worker", "advisor", "verifier"):
            self.assertIsInstance(chains[role], list)
            self.assertGreaterEqual(len(chains[role]), 1, role)

    def test_target_field_types(self):
        for role, targets in load().items():
            if role.startswith("_"):
                continue
            for target in targets:
                self.assertIsInstance(target["providerInstanceId"], str)
                self.assertIsInstance(target["model"], str)
                self.assertIsInstance(target["options"], dict)
                self.assertIsInstance(target["private_ok"], bool)
                effort = target["options"].get("effort")
                if effort is not None:
                    self.assertIn(effort, EFFORTS, "effort above high is only on explicit request")

    def test_ids_are_placeholders_not_real_names(self):
        for role, targets in load().items():
            if role.startswith("_"):
                continue
            for target in targets:
                for field in ("providerInstanceId", "model"):
                    self.assertRegex(target[field], r"^<[^<>]+>$", f"{role}.{field} must be a <placeholder>")

    def test_tool_and_spawn_fields(self):
        for role, targets in load().items():
            if role.startswith("_"):
                continue
            for target in targets:
                self.assertIn(target["tool"], TOOLS)
                self.assertIn(target["spawn"], {"native", "cli"})

    def test_skill_body_is_tool_neutral_and_has_the_orchestration_rules(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for needle in ("explicit model", "planner layer", "external sources:", "long commands:", "continue message",
                       "worktree", "scripts/lanes.py", "scripts/chains.py"):
            self.assertIn(needle, text)
        for word in ("Task tool", "run_in_background", "SendMessage"):
            self.assertNotIn(word, text, "Claude-specific tool names belong in a table, not the rules")

    def test_comment_tells_to_replace_placeholders(self):
        comment = load()["_comment"]
        self.assertIn("chains.json", comment)
        self.assertTrue(PLACEHOLDER.search(comment))

    def test_skill_references_existing_files_and_sections(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("chains.example.json", text)
        self.assertIn("private_ok", text)
        self.assertIn("When something fails", text)
        self.assertIn("on error:", text)


if __name__ == "__main__":
    unittest.main()
