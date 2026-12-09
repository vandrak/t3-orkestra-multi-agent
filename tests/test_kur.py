import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
PATHS = {"claude": ".claude/skills", "codex": ".agents/skills", "gemini": ".gemini/skills",
         "opencode": ".opencode/skills", "cursor": ".cursor/skills", "copilot": ".github/skills",
         "antigravity": ".agents/skills", "agents": ".agents/skills"}


class KurTest(unittest.TestCase):
    def test_every_target_gets_skill_and_scripts(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            for target, rel in PATHS.items():
                dest = Path(tmp) / target
                dest.mkdir()
                out = subprocess.run([sys.executable, str(ROOT / "kur.py"), "--hedef", target, "--dest", str(dest)],
                                     capture_output=True, text=True, encoding="utf-8",
                                     env={**os.environ, "KUR_HOME": str(home)})
                self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
                skill = dest / rel / "t3-orkestra"
                for name in ("SKILL.md", "chains.example.json", "scripts/chains.py", "scripts/lanes.py"):
                    self.assertTrue((skill / name).exists(), f"{target}: {name}")

    def test_user_scope_and_dry_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {**os.environ, "KUR_HOME": tmp}
            subprocess.run([sys.executable, str(ROOT / "kur.py"), "--hedef", "agents", "--scope", "user", "--dry-run"],
                           env=env, capture_output=True)
            self.assertEqual(list(Path(tmp).iterdir()), [])
            subprocess.run([sys.executable, str(ROOT / "kur.py"), "--hedef", "agents", "--scope", "user"],
                           env=env, capture_output=True)
            self.assertTrue((Path(tmp) / ".agents/skills/t3-orkestra/SKILL.md").exists())

    def test_agents_md_mentions_helpers(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("lanes.py", text)
        self.assertIn("chains.py", text)


if __name__ == "__main__":
    unittest.main()
