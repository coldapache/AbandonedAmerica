#!/usr/bin/env python3
"""loss-guard: refuse CSV commits that silently delete rows.

Compares the candidate CSV (working tree or --rev) against a reference
(default origin/main) by normalized address and reports deleted rows.
Exits 1 if deletions exceed --max-del (default 5) unless ALLOW_DELETIONS=N
env or --allow N is given with an explicit --reason.

Usage:
  tools/loss-guard.py                 # working tree vs origin/main
  tools/loss-guard.py --rev <ref>     # a git rev's CSV vs origin/main
  tools/loss-guard.py --allow 33 --reason 'evidence audit removed 33 unsupported Milwaukee rows'
Installed as pre-commit hook backstop (env ALLOW_DELETIONS=99 bypasses).
Incident reference: f775267 (2026-09-27) silently deleted 837 verified rows
across 20 cities during a 459-branch 'converge' mega-merge.
"""
import argparse, csv, io, os, re, subprocess, sys, collections

CSV_PATH = 'Abandoned America - Abandoned or Unused Properties.csv'
repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def norm(a): return re.sub(r'[^A-Z0-9]', '', a.upper())

def rows_from(blob):
    blob = blob.lstrip('\ufeff')
    return list(csv.DictReader(io.StringIO(blob)))

def load_rev(rev):
    r = subprocess.run(['git', 'show', f'{rev}:{CSV_PATH}'],
                       capture_output=True, cwd=repo)
    if r.returncode: sys.exit(f'cannot read {rev}:{CSV_PATH}: {r.stderr.decode()[:200]}')
    return rows_from(r.stdout.decode('utf-8', 'replace'))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rev')
    ap.add_argument('--ref', default='origin/main')
    ap.add_argument('--max-del', type=int, default=5)
    ap.add_argument('--allow', type=int)
    ap.add_argument('--reason')
    a = ap.parse_args()

    if a.rev:
        cand = load_rev(a.rev)
    else:
        p = os.path.join(repo, CSV_PATH)
        cand = rows_from(open(p, encoding='utf-8-sig').read())
    ref = load_rev(a.ref)
    cand_norm = {norm(r['address']) for r in cand}
    ref_rows = {norm(r['address']): r for r in ref}
    deleted = [r for k, r in ref_rows.items() if k not in cand_norm]
    verified = [r for r in deleted if (r.get('human_confirmed') or '').strip()
                or 'HUMAN CONFIRMED' in ((r.get('notes') or '') + (r.get('status') or '')).upper()]

    env_allow = os.environ.get('ALLOW_DELETIONS')
    allowed = a.allow if a.allow is not None else (int(env_allow) if env_allow else None)
    if allowed is not None: allowed = max(allowed, a.max_del)
    else: allowed = a.max_del
    if env_allow is not None: allowed = max(allowed, int(env_allow))

    city_ct = collections.Counter(f"{r['city'].strip()}, {r['state'].strip()}" for r in deleted)
    print(f'ref={a.ref} rows={len(ref)}  candidate rows={len(cand)}  deleted={len(deleted)} (verified: {len(verified)})')
    for k, v in city_ct.most_common(30):
        print(f'  {v:>4}  {k}')
    if verified:
        print('  VERIFIED rows deleted:')
        for r in verified[:20]:
            print(f'    {r["address"][:70]} [{r.get("human_confirmed")}]')
    if len(deleted) > allowed:
        print(f'REJECTED: {len(deleted)} deletions > allowed {allowed}. '
              'If intentional: rerun with --allow <N> --reason "..." or set ALLOW_DELETIONS.')
        if not a.reason and 'ALLOW_DELETIONS' not in os.environ:
            print('  no --reason supplied — refusing.')
        sys.exit(1)
    if deleted and not (a.reason or env_allow):
        print('WARN: deletions within allowance but no --reason recorded.')
    print('PASS')

if __name__ == '__main__':
    main()
