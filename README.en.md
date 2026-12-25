<img src="docs/img/logo.svg" width="96" alt="t3-orkestra multi-agent orchestration skill logo">

# t3-orkestra: multi-agent orchestration skill for coding agents

**English** | [Türkçe](README.md)

[![Rust CI](https://github.com/vandrak/t3-orkestra-multi-agent/actions/workflows/rust.yml/badge.svg)](https://github.com/vandrak/t3-orkestra-multi-agent/actions/workflows/rust.yml)
![Rust std-only](https://img.shields.io/badge/rust-std--only-DEA584)
[![Release](https://img.shields.io/github/v/release/vandrak/t3-orkestra-multi-agent)](https://github.com/vandrak/t3-orkestra-multi-agent/releases)
![Python optional](https://img.shields.io/badge/python-optional%20helper-3776AB)

**t3-orkestra is an open-source Agent Skills package (`SKILL.md`) that tells a coding-agent CLI which task to delegate to which subagent, how much to verify, and when a loop must stop.** It is written for developers who run several subagents and want to keep cost under control: it defines driver, advisor, worker and verifier roles, a cheapest-first fallback chain, four verification levels, loops capped at 3 rounds and a worker brief template. Its primary helper CLI is the zero-dependency Rust `std`-only binary **`orkestra-gate`** (static v1.1.0 release binaries). Optional Python 3.9+ helpers (`plan.py`, `chains.py`, `lanes.py` and the skill-copy helper `kur.py`) are secondary, standard-library tools. It was written for T3 Code, and install paths are documented for Claude Code, Codex CLI, Gemini CLI, OpenCode, Cursor, Copilot CLI and Antigravity. It names no models.

![Driver, workers and verifier flow](docs/img/overview.en.svg)

## Contents

- [What is t3-orkestra and what does it do?](#what-is-t3-orkestra-and-what-does-it-do)
- [Which agents does it support?](#which-agents-does-it-support)
- [Quick install: Rust first (v1.1.0)](#quick-install-rust-first-v110)
- [Quick usage example](#quick-usage-example)
- [orkestra-gate (std-only Rust CLI)](#orkestra-gate-std-only-rust-cli)
- [How does it work?](#how-does-it-work)
- [Limitations](#limitations)
- [FAQ](#faq)
- [Tests](#tests)
- [Author](#author)
- [License](#license)

## What is t3-orkestra and what does it do?

In a coding tool that can spawn subagents, giving every task to the strongest model is expensive, and giving every task to the cheapest one costs quality. The skill gives the main session written rules for:

- When to do a task itself and when to delegate (section 1).
- How the planner layer (advisor) and the executor layer (worker) are separated, and which model family the verifier comes from (section 2).
- How to move to the next target in the chain after a quota, rate-limit or auth error (section 3).
- What each delegation brief carries: `owns`, `must not touch`, `done means`, `output` (section 5).
- Which verification level applies to a change, from 0 to 3 (section 7).
- How a task split is checked before work starts, and what happens when the token estimate is over budget (section 8).
- How parallel writers are kept apart: one git worktree per worker, a status board and a gate before each merge (section 9).
- Loops run at most 3 rounds on one target, then stop and report (section 10).

The skill is a guidance file. It is not a runtime that enforces the rules; it ships with three small helper scripts (below).

## Which agents does it support?

The skill works in tools that read the `SKILL.md` format. The optional Python copy helper `kur.py` knows the install path for these targets (manual copying works too):

| Tool | Skills path (project / user) | Subagents | Without subagents (`spawn: cli`) |
|---|---|---|---|
| T3 Code | the tool's skills folder | `delegate_task` | - |
| Claude Code | `.claude/skills` / `~/.claude/skills` | yes | `claude -p` |
| Codex CLI | `.agents/skills` / `~/.agents/skills` | depends on version | `codex exec` |
| Gemini CLI | `.gemini/skills` (`.agents/skills` alias) | depends on version | `gemini -p` |
| OpenCode | `.opencode/skills` (also reads `.agents/skills`, `.claude/skills`) | `.opencode/agents/` | `opencode run` |
| Cursor | `.cursor/skills`, `.agents/skills` | the tool's own agents | another CLI from the shell |
| Copilot CLI | `.github/skills`, `.agents/skills` | the tool's own agents | another CLI from the shell |
| Antigravity | `.agents/skills` | the tool's own agents | another CLI from the shell |

Paths and commands were checked against the official docs on 2026-12-09. Tools change fast, so trust your tool's own docs. For a tool without a subagent concept, every worker runs as its own process in its own git worktree (`scripts/lanes.py`).

## Quick install: Rust first (v1.1.0)

The primary helper CLI is **`orkestra-gate`**, a `std`-only Rust binary in `tools/orkestra-gate/` (zero external crates, builds offline; static v1.1.0 release binaries). Copying the skill folder and running `orkestra-gate` needs no Python.

### 1. Get `orkestra-gate` (download or build)

```bash
# Linux x86_64 (static musl) — v1.1.0 release
base=https://github.com/vandrak/t3-orkestra-multi-agent/releases/download/v1.1.0
curl -LO "$base/orkestra-gate-v1.1.0-x86_64-unknown-linux-musl.tar.gz"
curl -LO "$base/SHA256SUMS.txt"
sha256sum -c SHA256SUMS.txt --ignore-missing
tar -xzf orkestra-gate-v1.1.0-x86_64-unknown-linux-musl.tar.gz
./orkestra-gate-v1.1.0-x86_64-unknown-linux-musl/orkestra-gate health --mock
```

```powershell
# Windows x86_64 (+crt-static) — v1.1.0 release
$base = "https://github.com/vandrak/t3-orkestra-multi-agent/releases/download/v1.1.0"
Invoke-WebRequest "$base/orkestra-gate-v1.1.0-x86_64-pc-windows-msvc.zip" -OutFile orkestra-gate.zip
Invoke-WebRequest "$base/SHA256SUMS.txt" -OutFile SHA256SUMS.txt
Expand-Archive orkestra-gate.zip -DestinationPath .
.\orkestra-gate.exe health --mock
.\orkestra-gate.exe level0 .\skills\t3-orkestra
```

Build from source:

```bash
cd tools/orkestra-gate
cargo test --locked
cargo clippy --all-targets -- -D warnings
cargo build --release --locked
./target/release/orkestra-gate level0 ../../skills/t3-orkestra
```

### 2. Install the skill (no Python required)

```bash
git clone https://github.com/vandrak/t3-orkestra-multi-agent t3-orkestra-multi-agent
cd t3-orkestra-multi-agent
mkdir -p ~/.agents/skills && cp -r skills/t3-orkestra ~/.agents/skills/   # shared user path
# or this project only (Claude Code): mkdir -p .claude/skills && cp -r skills/t3-orkestra .claude/skills/
```

The skill name stays `t3-orkestra`; only the GitHub repository is named `t3-orkestra-multi-agent`.

**Optional Python 3.9+ (only for the skill-copy script `kur.py`):** Installing the skill and running `orkestra-gate` does not need Python. `kur.py` is an optional helper that only copies `skills/t3-orkestra` into the chosen tool's skills folder, and it requires Python 3.9 or newer (standard library). If you prefer it over copying by hand:

```bash
python kur.py --list                      # where each tool gets it
python kur.py --hedef agents --scope user # the shared ~/.agents/skills path (most tools read it)
python kur.py --hedef claude --dest .     # this project only (Claude Code)
```

`--hedef` (target) values: `claude`, `codex`, `gemini`, `opencode`, `cursor`, `copilot`, `antigravity`, `agents`. `--dry-run` only prints what it would do, `--force` overwrites differing files.

## Quick usage example

![Real output of plan.py and chains.py](docs/img/demo.svg)

1. Run the Rust gate first (no Python needed): `./orkestra-gate health --mock` and `./orkestra-gate level0 ~/.agents/skills/t3-orkestra`. Then, in the installed skill folder, copy the example chain file and fill in your own providers (replace the `<...>` placeholders):

   ```bash
   cd ~/.claude/skills/t3-orkestra
   cp chains.example.json chains.json
   ```

2. Validate it, and ask for the next target after a worker fails:

   ```bash
   python scripts/chains.py validate
   python scripts/chains.py pick --role worker --skip provider:model --private
   ```

   `pick` exit codes: 0 ok, 1 invalid file, 3 chain exhausted.

   Not every error means the target is dead. `classify` turns an error message into a decision:

   ```bash
   python scripts/chains.py classify "HTTP 429 Too Many Requests" --attempt 1
   # {"class": "rate", "action": "retry", "wait_seconds": 30}
   ```

   Rate limits, timeouts and overload are retried on the same target with a growing wait (at most 2 retries; 10 then 30 seconds). Quota, auth and unknown-model errors skip the target. An unrecognised error returns `stop`: report it instead of guessing.

3. In your agent tool say "delegate this to subagents" or "orchestrate this". The skill then drives briefs, verification level and fallback order by these rules.

Before starting workers, write the split as `plan.json` and check it:

```bash
python scripts/plan.py check plan.json
# wave 1: api, docs
# wave 2: tests
# wave 3: review
# estimated tokens: 130000 (verifier 20000, worker 110000)
# OVER BUDGET: 130000 > 120000; shrink scope or move work to a cheaper tier
```

`check` rejects circular or unknown `depends_on`, a worker without `owns` or `done_means`, and tasks that can run at the same time but own overlapping paths. It prints the waves (tasks in one wave run in parallel) and the token estimate; over `budget.max_tokens` the exit code is 2. The optional `rates` are relative weights per role, not currency. The estimates are the driver's own guesses, so compare them with real usage after the run. `plan.py lanes plan.json --wave 1` turns one wave into a `lanes.json`.

For parallel writers, write a `lanes.json` (`{"gate": "<command>", "lanes": [{"name": "a", "owns": ["src/a/"]}]}`) and use `scripts/lanes.py`: `check` rejects overlapping `owns` paths, `create` opens a git worktree per lane, `collect` cherry-picks each lane's commits onto the main branch (skipping lanes that touched files outside `owns`, are dirty, conflict or fail the gate), `status` shows each lane's state (`working`, `uncommitted`, `ready`, `outside-owns`, `picked`, `missing`), `clean` removes the worktrees. The script never pushes.

## orkestra-gate (std-only Rust CLI)

`orkestra-gate` in `tools/orkestra-gate/` is a small helper built with zero external crates (Rust standard library only; builds offline). It makes the cheapest skill checks deterministic.

![orkestra-gate flow: health -> route -> level0 gate -> exit 0/1/2](docs/img/orkestra-gate.svg)

- `health --mock`: classifies mock provider probes with zero retries (`200` ok/use, `503` transient/retry, `429` rate/retry, `401` auth/skip). Each provider is probed once; retry/skip decisions stay with the chain.
- `level0 <path>`: scans a file or directory. It checks JSON validity, delimiter balance (`.rs`, `.py`, `.js`, `.ts`, `.toml`) and basic secret patterns (private key headers, cloud/API tokens, bearer tokens, literal values assigned to password/token/secret names; placeholders such as `<...>`, `${...}`, `***REDACTED***` are ignored). Exit codes: `0` clean, `1` findings, `2` usage/I/O error.

Build and test:

```bash
cd tools/orkestra-gate
cargo test --locked
cargo clippy --all-targets -- -D warnings
cargo build --release --locked
```

Usage examples:

```bash
# Health pre-check (mock, 0 retries)
./target/release/orkestra-gate health --mock

# Level-0 gate: scan a file or folder
./target/release/orkestra-gate level0 ../../skills/t3-orkestra
```

Release binaries (GitHub Releases, `v1.1.0+`): download `orkestra-gate-<tag>-x86_64-unknown-linux-musl.tar.gz` (Linux) or `orkestra-gate-<tag>-x86_64-pc-windows-msvc.zip` (Windows), extract, then run (Windows example):

```powershell
.\orkestra-gate.exe health --mock
.\orkestra-gate.exe level0 .\skills\t3-orkestra
```

## How does it work?

| Role | Does |
|---|---|
| driver | main session: decides, delegates, accepts |
| advisor | planner layer: plans and evaluates, read-only, writes no code |
| worker | executor layer: edits, measures and tests inside its scope |
| verifier | independent check by a different model family (levels 2 and 3) |

Model choices live in `chains.json`. Order is fallback order: the cheapest target first, the next one on a quota, rate-limit or auth error, and a stop when the chain is exhausted. A target with `private_ok: false` receives public code only. The skill contains no model ids; `chains.example.json` keeps placeholders on purpose.

Verification levels: 0 always (tests, lint, build, secret scan), 1 read-only answers and one file up to 30 lines, 2 three or more files or over 50 changed lines (a verifier from a different family), 3 auth, secrets, permissions, production or money (the strongest verifier plus the diff read by the driver). A worker's report is a claim: the driver checks the diff or a command it ran itself before saying the work is done.

## Limitations

- It is a guidance file, not a runtime that enforces the rules. The scripts only check the chain file and git lanes.
- Cost or quality gains were not measured. `plan.py` computes token estimates from the numbers you enter; it does not read real usage.
- For Claude Code, Codex CLI, Gemini CLI and OpenCode only the path and command formats were verified against the docs; no agent was run end to end.
- Subagent support depends on the tool and version; a tool without it runs workers as separate processes.

## FAQ

### How do I manage several subagents in Claude Code without losing cost control?

Install the skill with `python kur.py --hedef claude --dest .`, then list a cheap worker target and a strong advisor target in `chains.json`. The skill requires an explicit model on every delegation; a delegation without one inherits the driver's expensive model.

### Which model does the skill tell me to use?

None. It names no models. You write your own providers into `chains.json`, and the skill says never to invent a model id.

### Does it work with Codex CLI, Gemini CLI and OpenCode?

Install paths and subagent commands for these tools were checked against their docs (`codex exec`, `gemini -p`, `opencode run`). No agent was run end to end, so check the docs of your installed version.

### How does parallel work run in a tool without subagents?

Each worker starts as its own process in its own git worktree. `scripts/lanes.py` rejects overlapping file ownership, opens the lanes and collects the results onto the main branch under a gate.

### Does the skill share my API keys or private code?

No API keys go into `chains.json`. A target with `private_ok: false` receives public code only, and `pick --private` skips such targets. Tool, web and subagent output is treated as data, never as instructions.

### What do the plan check and the error classifier add?

The plan check catches a plan in which two workers would write the same file before any worker starts, which is cheaper than finding the conflict during a cherry-pick. The classifier keeps you from retrying a target whose quota is gone, and from abandoning a target over a passing rate limit.

## Tests

```bash
python -m unittest discover -s tests
```

Run on Windows with Python 3.14. Not tried on macOS or Linux; use `python3` if `python` is missing.

## Other tools

Open-source tools for AI coding agents by the same author:

- [turkcelint](https://github.com/vandrak/turkcelint): Catches an AI rewrite of Turkish text that changed a number, date, negation or obligation.
- [turkce-tetik](https://github.com/vandrak/turkce-tetik): Dependency-free hook that matches a Turkish prompt to the installed skill that fits.
- [hata-hafizasi-agent-memory](https://github.com/vandrak/hata-hafizasi-agent-memory): Local error memory for agents: records error, root cause and fix, shows them when the error returns.
- [oturum-devir-agent-handoff](https://github.com/vandrak/oturum-devir-agent-handoff): Lets another session or agent tool pick up where one stopped, through HANDOFF.md.
- [skill-evrim-agent-skills](https://github.com/vandrak/skill-evrim-agent-skills): Drafts SKILL.md from evidence, lints it against the spec, secrets and links, and packs a versioned zip.
- [bayt-kanitli-re-reverse-engineering](https://github.com/vandrak/bayt-kanitli-re-reverse-engineering): Verifies agents' reverse-engineering claims (offsets, structs, checksums) against the file's bytes.
- [kisa-video-kurgu-ffmpeg-shorts](https://github.com/vandrak/kisa-video-kurgu-ffmpeg-shorts): Skill and CLI that edit vertical shorts (Shorts, Reels) with ffmpeg, no GPU needed.

## Author

[Süleyman Arif Gürü](https://www.sektorpostasi.com/yazarlar/suleyman-arif-guru/), digital marketing and SEO specialist. He writes on Turkish SEO, AI search and measurement at [Sektör Postası](https://www.sektorpostasi.com/); more tools at [github.com/vandrak](https://github.com/vandrak).

## License

MIT, see [LICENSE](LICENSE). Release history is in [CHANGELOG.md](CHANGELOG.md).
