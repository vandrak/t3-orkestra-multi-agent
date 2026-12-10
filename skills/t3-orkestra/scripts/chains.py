#!/usr/bin/env python3
"""Validate chains.json and pick the next fallback target. Standard library only.

  python chains.py validate [--file chains.json] [--allow-placeholders]
  python chains.py pick --role worker [--skip provider:model ...] [--private]
  python chains.py classify "<error text>" [--attempt N]
Exit codes: 0 ok, 1 invalid, 3 chain exhausted.

`classify` turns an error message into a fallback decision: transient errors (rate limit, timeout, overload)
are retried on the same target with a growing wait, up to MAX_RETRIES times; quota, auth and unknown-model
errors skip the target for the rest of the task; anything else stops and reports.
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROLES = ("worker", "advisor", "verifier")
KEYS = {"tool", "spawn", "providerInstanceId", "model", "options", "private_ok"}
TOOLS = ("claude-code", "codex", "gemini-cli", "opencode", "cursor", "copilot-cli", "antigravity", "t3-code")
SPAWN = ("native", "cli")
EFFORTS = ("low", "medium", "high")
PLACEHOLDER = re.compile(r"<[^<>]+>")
# Non-interactive entry points of tools that have no subagent tool of their own (spawn: "cli").
CLI_LAUNCH = {
    "claude-code": ["claude", "-p"],
    "codex": ["codex", "exec"],
    "gemini-cli": ["gemini", "-p"],
    "opencode": ["opencode", "run"],
}


MAX_RETRIES = 2
# first match wins; order matters (a "quota exceeded" text can also say "429")
ERROR_CLASSES = (
    ("auth", "skip", re.compile(r"unauthori[sz]ed|\b401\b|\b403\b|invalid api key|authentication|permission denied|not logged in", re.I)),
    ("quota", "skip", re.compile(r"quota|insufficient[_ ]credits?|billing|usage limit|credit balance|out of credits", re.I)),
    ("model", "skip", re.compile(r"model (?:not found|does not exist|unavailable)|unknown model|unsupported model", re.I)),
    ("rate", "retry", re.compile(r"rate[- ]?limit|\b429\b|too many requests|retry[- ]after", re.I)),
    ("transient", "retry", re.compile(r"timed? ?out|timeout|overloaded|\b50[0234]\b|temporarily unavailable|connection (?:reset|refused)|stall", re.I)),
)


def classify(text, attempt=0):
    """Fallback decision for one error: {class, action: retry|skip|stop, wait_seconds}."""
    for name, action, pattern in ERROR_CLASSES:
        if pattern.search(text):
            if action == "retry":
                if attempt >= MAX_RETRIES:
                    return {"class": name, "action": "skip", "wait_seconds": 0, "reason": "retries used up"}
                return {"class": name, "action": "retry", "wait_seconds": 10 * 3 ** attempt}
            return {"class": name, "action": "skip", "wait_seconds": 0}
    return {"class": "other", "action": "stop", "wait_seconds": 0}


def load(path):
    file = Path(path) if path else HERE.parent / "chains.json"
    if not file.exists():
        sys.exit(f"missing: {file} (copy chains.example.json to chains.json and fill it)")
    try:
        return json.loads(file.read_text(encoding="utf-8-sig"))
    except ValueError as error:
        sys.exit(f"invalid JSON in {file}: {error}")


def validate(chains, allow_placeholders=False):
    problems, warnings = [], []
    if not isinstance(chains, dict):
        return ["top level must be an object"], warnings
    for role in ROLES:
        targets = chains.get(role)
        if not isinstance(targets, list) or not targets:
            problems.append(f"{role}: needs a non-empty list")
            continue
        for index, target in enumerate(targets):
            where = f"{role}[{index}]"
            if not isinstance(target, dict):
                problems.append(f"{where}: must be an object")
                continue
            if set(target) != KEYS:
                problems.append(f"{where}: keys must be exactly {sorted(KEYS)}")
                continue
            if target["tool"] not in TOOLS:
                problems.append(f"{where}: tool must be one of {', '.join(TOOLS)}")
            if target["spawn"] not in SPAWN:
                problems.append(f"{where}: spawn must be native or cli")
            elif target["spawn"] == "cli" and target["tool"] not in CLI_LAUNCH:
                problems.append(f"{where}: no known non-interactive command for {target['tool']}")
            if not isinstance(target["options"], dict):
                problems.append(f"{where}: options must be an object")
            elif target["options"].get("effort", "low") not in EFFORTS:
                problems.append(f"{where}: effort above high is only on explicit user request")
            if not isinstance(target["private_ok"], bool):
                problems.append(f"{where}: private_ok must be true or false")
            for field in ("providerInstanceId", "model"):
                value = target[field]
                if not isinstance(value, str) or not value.strip():
                    problems.append(f"{where}.{field}: must be a non-empty string")
                elif PLACEHOLDER.search(value) and not allow_placeholders:
                    problems.append(f"{where}.{field}: still a placeholder ({value})")
    workers = {t.get("providerInstanceId") for t in chains.get("worker", []) if isinstance(t, dict)}
    verifiers = {t.get("providerInstanceId") for t in chains.get("verifier", []) if isinstance(t, dict)}
    if workers and verifiers and verifiers <= workers:
        warnings.append("verifier: every verifier provider is also a worker provider; level 2 needs another model family")
    return problems, warnings


def pick(chains, role, skip=(), private=False):
    for target in chains.get(role, []):
        if f"{target['providerInstanceId']}:{target['model']}" in skip:
            continue
        if private and not target["private_ok"]:
            continue
        return target
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--file", default=None, help="default: chains.json next to SKILL.md")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("validate")
    check.add_argument("--allow-placeholders", action="store_true", help="accept <...> values (for the example file)")
    chosen = sub.add_parser("pick", help="first target of the role's chain that is not skipped")
    chosen.add_argument("--role", choices=ROLES, required=True)
    chosen.add_argument("--skip", nargs="*", default=[], help="providerInstanceId:model of targets that failed")
    chosen.add_argument("--private", action="store_true", help="the task carries private code: only private_ok targets")
    sort = sub.add_parser("classify", help="decide retry, skip or stop for one error message")
    sort.add_argument("text")
    sort.add_argument("--attempt", type=int, default=0, help="how many times this target already failed with a transient error")
    args = parser.parse_args(argv)
    if args.command == "classify":
        print(json.dumps(classify(args.text, args.attempt)))
        return 0
    chains = load(args.file)
    problems, warnings = validate(chains, getattr(args, "allow_placeholders", False))
    if args.command == "validate" or problems:
        for line in problems + [f"warn: {w}" for w in warnings]:
            print(line)
        if not problems and args.command == "validate":
            print("ok")
        return 1 if problems else 0
    target = pick(chains, args.role, args.skip, args.private)
    if target is None:
        print(f"exhausted: no usable {args.role} target left; stop and report, do not switch to an unlisted provider")
        return 3
    result = dict(target)
    if target["spawn"] == "cli":
        result["launch"] = CLI_LAUNCH[target["tool"]]
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
