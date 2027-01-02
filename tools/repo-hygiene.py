#!/usr/bin/env python3
"""Repo hygiene auditor: PRs, branches, worktrees. Default = report; --apply = act.

Safe actions on --apply:
- close + delete branch for open PRs whose commits are fully on main
- delete remote branches fully merged into main (unless a live open PR uses them)
- delete LOCAL branches merged into main
- git fetch --prune + git worktree prune
Uncertain items (unmerged stale branches, extra worktrees) are only REPORTED.
"""
import subprocess, json, sys, os, datetime

REPO = "coldapache/AbandonedAmerica"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
APPLY = "--apply" in sys.argv

def sh(*args):
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True)

def ghj(*args):
    r = sh("gh", *args, "-R", REPO)
    try: return json.loads(r.stdout)
    except Exception: return []

def main():
    sh("git", "fetch", "--prune", "origin")
    sh("git", "worktree", "prune")
    actions, reports = [], []

    prs = ghj("pr", "list", "--state", "all", "--limit", "500",
              "--json", "number,title,state,headRefName,updatedAt")
    open_prs   = [p for p in prs if p["state"] == "OPEN"]
    merged_prs = [p for p in prs if p["state"] == "MERGED"]
    closed_prs = [p for p in prs if p["state"] == "CLOSED"]

    def remote_exists(b):
        return sh("git", "rev-parse", "--verify", f"origin/{b}").returncode == 0

    live_heads = {p["headRefName"] for p in open_prs}

    # 1. Open PRs whose branch is fully merged into main -> close + delete
    for p in open_prs:
        b = p["headRefName"]
        if remote_exists(b) and sh("git", "merge-base", "--is-ancestor", f"origin/{b}", "origin/main").returncode == 0:
            actions.append(("close merged-into-main PR", f"#{p['number']} {p['title']}"))
            if APPLY:
                sh("gh", "pr", "close", str(p["number"]), "-R", REPO,
                   "--comment", "Commits already on main — closing in repo hygiene sweep.")
                sh("git", "push", "origin", "--delete", b)

    # 2. Remote branches fully merged into main -> delete
    merged_rb = [b.replace("origin/", "") for b in
                 sh("git", "branch", "-r", "--merged", "origin/main").stdout.split()
                 if b.startswith("origin/") and b not in ("origin/main", "origin/HEAD")]
    for b in merged_rb:
        if b in live_heads: continue
        actions.append(("delete merged remote branch", b))
        if APPLY: sh("git", "push", "origin", "--delete", b)

    # 3. Remote branches of closed PRs, unmerged -> report (never auto-delete work)
    for p in closed_prs:
        b = p["headRefName"]
        if b in live_heads or b in merged_rb: continue
        if remote_exists(b):
            reports.append(("unmerged remote branch (closed PR)", b))

    # 4. Local branches merged into main -> delete
    for b in sh("git", "branch", "--merged", "main").stdout.split():
        if b in ("main", "*"): continue
        actions.append(("delete local merged branch", b))
        if APPLY: sh("git", "branch", "-D", b)

    # 5. Local unmerged branches -> report with age
    for b in sh("git", "branch", "--no-merged", "main").stdout.split():
        ct = sh("git", "log", "-1", "--format=%ct", b)
        days = (datetime.datetime.now().timestamp() - float(ct.stdout or 0)) / 86400 if ct.returncode == 0 else -1
        reports.append((f"unmerged local branch ({days:.0f}d old)", b))

    # 6. Extra worktrees -> report
    wt = sh("git", "worktree", "list").stdout.strip().splitlines()
    if len(wt) > 1:
        reports.append((f"{len(wt)-1} extra worktrees", "; ".join(wt[1:])))

    print(f"{'APPLIED' if APPLY else 'PLAN'}: {len(actions)} safe actions, {len(reports)} for review")
    for kind, x in actions: print(f"  [{'x' if APPLY else '-'}] {kind}: {x}")
    for kind, x in reports: print(f"  [?] {kind}: {x}")
    print(f"PRs: {len(open_prs)} open / {len(merged_prs)} merged / {len(closed_prs)} closed")

if __name__ == "__main__":
    main()
