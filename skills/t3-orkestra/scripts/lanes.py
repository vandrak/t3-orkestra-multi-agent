#!/usr/bin/env python3
"""Parallel write lanes with git worktrees: one worktree per lane, one commit per lane, the driver cherry-picks.

  python lanes.py check   lanes.json
  python lanes.py create  lanes.json [--repo .] [--dir ../<repo>-lanes]
  python lanes.py collect lanes.json [--repo .]
  python lanes.py status  lanes.json [--repo .] [--dir ...] [--json]
  python lanes.py clean   lanes.json [--repo .] [--dir ...] [--force]

lanes.json: {"gate": "<command>", "lanes": [{"name": "a", "owns": ["src/a/", "docs/a.md"]}, ...]}
Standard library only. Never pushes, never touches files outside the repo and the lanes folder.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,40}$")


def git(repo, *args, check=True):
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8")
    if check and out.returncode:
        sys.exit(f"git {' '.join(args)} failed: {(out.stderr or out.stdout).strip()}")
    return out


def load(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        sys.exit(f"cannot read {path}: {error}")
    return data


def parts(entry):
    return PurePosixPath(entry.replace("\\", "/").strip("/")).parts


def overlaps(first, second):
    a, b = parts(first), parts(second)
    return a[:len(b)] == b or b[:len(a)] == a


def validate(spec):
    problems = []
    lanes = spec.get("lanes") if isinstance(spec, dict) else None
    if not isinstance(lanes, list) or not lanes:
        return ["lanes: needs a non-empty list"]
    names = set()
    for index, lane in enumerate(lanes):
        name = lane.get("name") if isinstance(lane, dict) else None
        if not isinstance(name, str) or not NAME.match(name):
            problems.append(f"lane {index}: name must match {NAME.pattern}")
            continue
        if name in names:
            problems.append(f"{name}: duplicate name")
        names.add(name)
        owns = lane.get("owns")
        if not isinstance(owns, list) or not owns or not all(isinstance(o, str) and o.strip() for o in owns):
            problems.append(f"{name}: owns needs a non-empty list of paths")
            continue
        for entry in owns:
            if PurePosixPath(entry.replace("\\", "/")).is_absolute() or ".." in parts(entry) or re.match(r"^[A-Za-z]:", entry):
                problems.append(f"{name}: owns path must be relative and inside the repo: {entry}")
    if not problems:
        for i, first in enumerate(lanes):
            for second in lanes[i + 1:]:
                for a in first["owns"]:
                    for b in second["owns"]:
                        if overlaps(a, b):
                            problems.append(f"overlap: {first['name']} owns {a} and {second['name']} owns {b}")
    return problems


def lanes_dir(repo, explicit):
    repo = Path(repo).resolve()
    return Path(explicit).resolve() if explicit else repo.parent / f"{repo.name}-lanes"


def base_sha(repo, spec):
    return git(repo, "rev-parse", "--verify", spec.get("base") or "HEAD").stdout.strip()


def cmd_check(args):
    problems = validate(load(args.spec))
    print("\n".join(problems) or "ok")
    return 1 if problems else 0


def cmd_create(args):
    spec = load(args.spec)
    problems = validate(spec)
    if problems:
        print("\n".join(problems))
        return 1
    sha, folder = base_sha(args.repo, spec), lanes_dir(args.repo, args.dir)
    for lane in spec["lanes"]:
        target = folder / lane["name"]
        if target.exists():
            print(f"exists: {target}")
            continue
        git(args.repo, "worktree", "add", "--detach", str(target), sha)
        print(f"lane {lane['name']}: {target} (base {sha[:10]})")
    return 0


def changed_files(worktree, sha):
    out = git(worktree, "diff", "--name-only", f"{sha}..HEAD").stdout.split()
    return [f for f in out if f]


def inside(path, owns):
    return any(parts(path)[:len(parts(o))] == parts(o) for o in owns)


def cmd_collect(args):
    spec = load(args.spec)
    problems = validate(spec)
    if problems:
        print("\n".join(problems))
        return 1
    repo, sha, folder = Path(args.repo), base_sha(args.repo, spec), lanes_dir(args.repo, args.dir)
    if git(repo, "status", "--porcelain").stdout.strip():
        sys.exit("refused: the driver's working tree is not clean; commit or stash your own changes first")
    status = 0
    for lane in spec["lanes"]:
        name, worktree = lane["name"], folder / lane["name"]
        if not worktree.exists():
            print(f"{name}: SKIP no worktree at {worktree}")
            status = 1
            continue
        if git(worktree, "status", "--porcelain").stdout.strip():
            print(f"{name}: SKIP uncommitted changes in the lane; the worker must commit once when done")
            status = 1
            continue
        commits = git(worktree, "rev-list", "--reverse", f"{sha}..HEAD").stdout.split()
        if not commits:
            print(f"{name}: SKIP no commits")
            status = 1
            continue
        outside = [f for f in changed_files(worktree, sha) if not inside(f, lane["owns"])]
        if outside:
            print(f"{name}: SKIP touched files outside owns: {', '.join(outside)}")
            status = 1
            continue
        before = git(repo, "rev-parse", "HEAD").stdout.strip()
        pick = git(repo, "cherry-pick", *commits, check=False)
        if pick.returncode:
            git(repo, "cherry-pick", "--abort", check=False)
            print(f"{name}: CONFLICT {(pick.stderr or pick.stdout).strip().splitlines()[-1] if (pick.stderr or pick.stdout).strip() else ''}")
            status = 1
            continue
        gate = spec.get("gate")
        if gate:
            ran = subprocess.run(gate, shell=True, cwd=str(repo), capture_output=True, text=True, encoding="utf-8",
                                 errors="replace")
            if ran.returncode:
                git(repo, "reset", "--hard", before)  # drops only the commits picked just now
                tail = "\n".join((ran.stdout + ran.stderr).strip().splitlines()[-10:])
                print(f"{name}: GATE FAILED, pick undone\n{tail}")
                status = 1
                continue
        print(f"{name}: picked {len(commits)} commit(s)")
    return status


def lane_state(repo, sha, folder, lane):
    worktree = folder / lane["name"]
    if not worktree.exists():
        return {"lane": lane["name"], "state": "missing", "commits": 0, "dirty": False, "outside": []}
    commits = git(worktree, "rev-list", "--reverse", f"{sha}..HEAD").stdout.split()
    dirty = bool(git(worktree, "status", "--porcelain").stdout.strip())
    outside = [f for f in changed_files(worktree, sha) if not inside(f, lane["owns"])]
    picked = False
    if commits:
        # a cherry-pick has a new hash, so ask git for patch-id equivalents ("-" = already on the driver's branch)
        marks = git(repo, "cherry", "HEAD", commits[-1], check=False).stdout.split("\n")
        picked = all(line.startswith("-") for line in marks if line.strip())
    if outside:
        state = "outside-owns"
    elif dirty:
        state = "uncommitted"
    elif not commits:
        state = "working"
    elif picked:
        state = "picked"
    else:
        state = "ready"
    return {"lane": lane["name"], "state": state, "commits": len(commits), "dirty": dirty, "outside": outside}


def cmd_status(args):
    spec = load(args.spec)
    problems = validate(spec)
    if problems:
        print("\n".join(problems))
        return 1
    repo, folder = Path(args.repo), lanes_dir(args.repo, args.dir)
    sha = base_sha(args.repo, spec)
    rows = [lane_state(repo, sha, folder, lane) for lane in spec["lanes"]]
    if args.json:
        print(json.dumps(rows, ensure_ascii=False))
    else:
        print(f"{'lane':<20} {'state':<13} commits")
        for row in rows:
            extra = f"  outside: {', '.join(row['outside'])}" if row["outside"] else ""
            print(f"{row['lane']:<20} {row['state']:<13} {row['commits']}{extra}")
    return 0


def cmd_clean(args):
    spec = load(args.spec)
    folder = lanes_dir(args.repo, args.dir)
    status = 0
    for lane in spec.get("lanes", []):
        worktree = folder / str(lane.get("name"))
        if not worktree.exists():
            continue
        flags = ["--force"] if args.force else []
        out = git(args.repo, "worktree", "remove", *flags, str(worktree), check=False)
        if out.returncode:
            print(f"{lane['name']}: kept ({(out.stderr or out.stdout).strip()}); use --force to drop uncommitted work")
            status = 1
        else:
            print(f"{lane['name']}: removed")
    return status


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "create", "collect", "status", "clean"):
        item = sub.add_parser(name)
        item.add_argument("spec")
        if name != "check":
            item.add_argument("--repo", default=".")
            item.add_argument("--dir", default=None, help="lanes folder (default: ../<repo>-lanes)")
        if name == "clean":
            item.add_argument("--force", action="store_true")
        if name == "status":
            item.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    return globals()["cmd_" + args.command](args)


if __name__ == "__main__":
    sys.exit(main())
