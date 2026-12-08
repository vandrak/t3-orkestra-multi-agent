import json
import unittest
from pathlib import Path

SKILL = Path(__file__).parents[1] / "skills/t3-orkestra"


class ChainsTest(unittest.TestCase):
    def test_example_matches_the_skill(self):
        chains = json.loads((SKILL / "chains.example.json").read_text(encoding="utf-8"))
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        roles = [key for key in chains if not key.startswith("_")]
        self.assertEqual(roles, ["worker", "advisor", "verifier"])
        for role in roles:
            self.assertIn(f"| {role} |", text)
            for target in chains[role]:
                self.assertEqual(set(target), {"providerInstanceId", "model", "options", "private_ok"})
                self.assertTrue(target["model"].startswith("<"), "example must not name real models")


if __name__ == "__main__":
    unittest.main()
