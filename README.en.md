<img src="docs/img/logo.svg" width="96" alt="t3-orkestra logo">

# t3-orkestra

**A skill that decides which task to delegate, how much to verify and when a loop must stop.**

[Türkçe](README.md)

Role chains (driver, advisor, worker, verifier), cheapest-first fallback, 4 verification levels, loops capped at 3 rounds and a worker brief template. Written for T3 Code and usable in other tools that can spawn subagents. It names no models.

![Driver → Workers → Verifier](docs/img/overview.en.svg)

## Install

Copy `skills/t3-orkestra` into your agent's skill folder:

```bash
git clone https://github.com/vandrak/t3-orkestra
mkdir -p ~/.claude/skills ~/.agents/skills
cp -r t3-orkestra/skills/t3-orkestra ~/.claude/skills/    # Claude Code
cp -r t3-orkestra/skills/t3-orkestra ~/.agents/skills/    # agents reading ~/.agents/skills (e.g. Codex)
```

Windows PowerShell:

```powershell
git clone https://github.com/vandrak/t3-orkestra
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
Copy-Item -Recurse t3-orkestra\skills\t3-orkestra "$HOME\.claude\skills\"
```

Then say "split this across agents".

Requirements: An agent tool with subagent support.

## Configure

In the installed folder, copy the example and fill in your own providers:

```bash
cd ~/.claude/skills/t3-orkestra
cp chains.example.json chains.json
```

Order is fallback order. A target with `private_ok: false` receives public code only. Do not put API keys in `chains.json`.

## Limits

- It is an instruction file, not a runtime that enforces the rules.
- No cost or quality gain has been measured.
- Not tested end to end outside T3 Code.

## Tests

```bash
python -m unittest discover -s tests
```

Run on Windows with Python 3.14. Not tried on macOS or Linux; use `python3` if `python` is missing.

## License

MIT
