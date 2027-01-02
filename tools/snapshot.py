#!/usr/bin/env python3
"""snapshot: dated safety copies of the master CSV, outside the repo.

Run at end of every shift (worker instruction) and by the daily hunt.
Keeps newest KEEP snapshots; a full `git bundle` of main is written weekly.

  tools/snapshot.py           # CSV copy; every 7th snapshot also bundles repo
  KEEP=30 tools/snapshot.py
"""
import datetime, glob, os, subprocess, sys

repo = '/Users/micah/AbandonedAmerica'
CSV = os.path.join(repo, 'Abandoned America - Abandoned or Unused Properties.csv')
BACKUP = os.path.expanduser('~/.hermes/profiles/abandoned-america/cache/db_backups')
KEEP = int(os.environ.get('KEEP', '60'))

os.makedirs(BACKUP, exist_ok=True)
now = datetime.datetime.now()
stamp = now.strftime('%Y-%m-%d_%H%M%S')
dst = os.path.join(BACKUP, f'abandoned-america_{stamp}.csv')
src = open(CSV, 'rb').read()
open(dst, 'wb').write(src)
n_rows = src.count(b'\n')
print(f'snapshot {dst} ({len(src)} bytes, {n_rows - 1} lines incl header)')

files = sorted(glob.glob(os.path.join(BACKUP, 'abandoned-america_*.csv')))
old = files[:-KEEP]
for f in old:
    os.remove(f)
if old:
    print(f'pruned {len(old)} old snapshots (keep {KEEP})')

# weekly bundle
weekdir = os.path.join(BACKUP, 'bundles')
os.makedirs(weekdir, exist_ok=True)
wk = now.strftime('%G-W%V')
bundle = os.path.join(weekdir, f'main-{wk}.bundle')
if not os.path.exists(bundle):
    r = subprocess.run(['git', 'bundle', 'create', bundle, 'main'],
                       cwd=repo, capture_output=True, text=True)
    print('weekly bundle', bundle, 'ok' if r.returncode == 0 else r.stderr[:200])
