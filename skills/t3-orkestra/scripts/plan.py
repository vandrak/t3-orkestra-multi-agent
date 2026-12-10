#!/usr/bin/env python3
"""Check a task-split plan before any worker starts, and estimate its cost. Standard library only.

  python plan.py check plan.json [--json]
  python plan.py lanes plan.json            # print a lanes.json for scripts/lanes.py (worker tasks of one wave)

plan.json:
  {"budget": {"max_tokens": 400000, "rates": {"worker": 1, "advisor": 5, "verifier": 3}},
   "tasks": [{"id": "api", "role": "worker", "owns": ["src/api/"], "depends_on": [],
              "est_tokens": 60000, "done_means": "python -m unittest tests.test_api"}]}

`check` rejects: unknown roles, duplicate ids, unknown or circular depends_on, a worker without owns or
done_means, and two tasks that can run at the same time yet own overlapping paths. It prints the execution
waves (tasks of one wave may run in parallel) and the estimated token total. `rates` are relative weights
(any unit); with them the report also gives a weighted cost. Over `max_tokens` the exit code is 2.
Exit codes: 0 ok, 1 invalid plan, 2 over budget.
"""
import argparse
import json
import sys
from pathlib import Path

from lanes import overlaps

ROLES = ("worker", "advisor", "verifier")


def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        sys.exit(f"cannot read {path}: {error}")


def waves(tasks):
    """Topological layers; returns (layers, leftover ids that sit on a cycle)."""
    remaining = {t["id"]: set(t.get("depends_on") or []) for t in tasks}
    layers = []
    while remaining:
        ready = sorted(i for i, deps in remaining.items() if not deps & set(remaining))
        if not ready:
            return layers, sorted(remaining)
        layers.append(ready)
        for i in ready:
            del remaining[i]
    return layers, []


def ancestors(tasks):
    direct = {t["id"]: set(t.get("depends_on") or []) for t in tasks}
    found = {}

    def walk(task_id, seen=()):
        if task_id in found:
            return found[task_id]
        out = set()
        for parent in direct.get(task_id, ()):
            if parent in seen or parent not in direct:
                continue
            out |= {parent} | walk(parent, seen + (task_id,))
        found[task_id] = out
        return out

    for task_id in direct:
        walk(task_id)
    return found


def check(spec):
    """Returns (problems, report)."""
    problems = []
    tasks = spec.get("tasks") if isinstance(spec, dict) else None
    if not isinstance(tasks, list) or not tasks:
        return ["tasks: needs a non-empty list"], {}
    ids = set()
    for index, task in enumerate(tasks):
        if not isinstance(task, dict) or not isinstance(task.get("id"), str) or not task["id"].strip():
            problems.append(f"task {index}: needs a string id")
            continue
        name = task["id"]
        if name in ids:
            problems.append(f"{name}: duplicate id")
        ids.add(name)
        if task.get("role") not in ROLES:
            problems.append(f"{name}: role must be one of {', '.join(ROLES)}")
        tokens = task.get("est_tokens", 0)
        if not isinstance(tokens, int) or isinstance(tokens, bool) or tokens < 0:
            problems.append(f"{name}: est_tokens must be a non-negative integer")
        deps = task.get("depends_on", [])
        if not isinstance(deps, list) or not all(isinstance(d, str) for d in deps):
            problems.append(f"{name}: depends_on must be a list of ids")
        owns = task.get("owns", [])
        if not isinstance(owns, list) or not all(isinstance(o, str) and o.strip() for o in owns):
            problems.append(f"{name}: owns must be a list of paths")
        if task.get("role") == "worker":
            if not owns:
                problems.append(f"{name}: a worker needs owns")
            if not str(task.get("done_means", "")).strip():
                problems.append(f"{name}: a worker needs done_means (the command that must pass)")
    if problems:
        return problems, {}
    for task in tasks:
        for dep in task.get("depends_on", []):
            if dep not in ids:
                problems.append(f"{task['id']}: depends_on unknown task {dep}")
            elif dep == task["id"]:
                problems.append(f"{task['id']}: depends on itself")
    if problems:
        return problems, {}
    layers, cyclic = waves(tasks)
    if cyclic:
        return [f"circular depends_on among: {', '.join(cyclic)}"], {}
    before = ancestors(tasks)
    for i, first in enumerate(tasks):
        for second in tasks[i + 1:]:
            if first["id"] in before[second["id"]] or second["id"] in before[first["id"]]:
                continue
            for a in first.get("owns", []):
                for b in second.get("owns", []):
                    if overlaps(a, b):
                        problems.append(f"parallel overlap: {first['id']} owns {a} and {second['id']} owns {b}; "
                                        f"add depends_on or split the paths")
    budget = spec.get("budget") or {}
    rates = budget.get("rates") or {}
    total = sum(t.get("est_tokens", 0) for t in tasks)
    per_role = {}
    for t in tasks:
        per_role[t["role"]] = per_role.get(t["role"], 0) + t.get("est_tokens", 0)
    report = {"waves": layers, "tokens": total, "tokens_by_role": per_role}
    if rates:
        report["weighted"] = round(sum(per_role[r] * rates.get(r, 1) for r in per_role) / 1000, 1)
        report["weighted_unit"] = "thousand tokens x rate"
    cap = budget.get("max_tokens")
    if cap is not None:
        if not isinstance(cap, int) or isinstance(cap, bool) or cap <= 0:
            problems.append("budget.max_tokens must be a positive integer")
        else:
            report["max_tokens"] = cap
            report["over_budget"] = total > cap
    return problems, report


def cmd_check(args):
    problems, report = check(load(args.plan))
    if args.json:
        print(json.dumps({"problems": problems, **report}, ensure_ascii=False))
    else:
        for line in problems:
            print(line)
        for number, layer in enumerate(report.get("waves", []), 1):
            print(f"wave {number}: {', '.join(layer)}")
        if report:
            roles = ", ".join(f"{r} {n}" for r, n in sorted(report["tokens_by_role"].items()))
            print(f"estimated tokens: {report['tokens']} ({roles})")
            if "weighted" in report:
                print(f"weighted: {report['weighted']} ({report['weighted_unit']})")
            if report.get("over_budget"):
                print(f"OVER BUDGET: {report['tokens']} > {report['max_tokens']}; shrink scope or move work to a cheaper tier")
        if not problems and not report.get("over_budget"):
            print("ok")
    if problems:
        return 1
    return 2 if report.get("over_budget") else 0


def cmd_lanes(args):
    spec = load(args.plan)
    problems, report = check(spec)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    layer = report["waves"][args.wave - 1] if 0 < args.wave <= len(report["waves"]) else None
    if layer is None:
        print(f"no wave {args.wave}", file=sys.stderr)
        return 1
    by_id = {t["id"]: t for t in spec["tasks"]}
    lanes = [{"name": i, "owns": by_id[i]["owns"]} for i in layer if by_id[i]["role"] == "worker"]
    out = {"gate": args.gate, "lanes": lanes}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("check")
    one.add_argument("plan")
    one.add_argument("--json", action="store_true")
    two = sub.add_parser("lanes")
    two.add_argument("plan")
    two.add_argument("--wave", type=int, default=1)
    two.add_argument("--gate", default="python -m unittest discover -s tests")
    args = parser.parse_args(argv)
    return {"check": cmd_check, "lanes": cmd_lanes}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
