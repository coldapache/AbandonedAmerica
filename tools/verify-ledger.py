#!/usr/bin/env python3
"""verify-ledger.py — the single source of truth for "what STILL needs
verification vs what is good", so no property gets reviewed twice.

Tiers (best evidence wins):
  T1 HUMAN        — HUMAN CONFIRMED marker in human_confirmed/notes/status.
                    User/SV verdict: NEVER re-review, never delete silently.
  T2 REGISTRY     — dated official open-vacancy-registry stamp (<=7 days old)
  T3 FIELD        — imagery / GROUND-TRUTHED / city records check / news note
  T4 NEEDS        — everything else: needs verification

Commands:
  (no flags)      regenerate scratch/verify_ledger.json + print city summary
  --check-tags    diff working tree vs origin/main for NEW human tags that are
                  not yet committed; print them and exit 1 if any found.
                  Run at the START of every worker shift (harvest step).
  --next [N]      print N rows still T4 NEEDS in the top-priority city
                  (cluster-first: biggest T4 backlog that already has T1-T3 work)
"""
import csv, datetime, io, json, os, re, subprocess, sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(BASE, 'Abandoned America - Abandoned or Unused Properties.csv')
OUT = os.path.join(BASE, 'scratch', 'verify_ledger.json')
PAT_HUMAN = re.compile(r'HUMAN\s*CONFIRMED', re.I)
PAT_REG = re.compile(r'(?:registry-open|registry) verified (\d{4}-\d{2}-\d{2})'
                     r'|verified live (\d{4}-\d{2}-\d{2})'
                     r'|(?:Registry|Registry verification) verification (\d{4}-\d{2}-\d{2})'
                     r'|Registry verification (\d{4}-\d{2}-\d{2})'
                     r'|violation live (\d{4}-\d{2}-\d{2})'
                     r'|registry ACTIVE (\d{4}-\d{2}-\d{2})', re.I)
PAT_FIELD = re.compile(r'GROUND-TRUTHED|imagery|city records check|registry-open|assessor \d{4} roll|assessment roll|vac-bldg-yr \d{4}|PLUTO|news', re.I)

def key(r): return f"{r.get('address','')}|{r.get('city','')}|{r.get('state','')}"

def classify(r, today):
    for c in ('human_confirmed', 'notes', 'status'):
        if PAT_HUMAN.search(r.get(c) or ''): return 'T1_HUMAN'
    m = PAT_REG.search(r.get('notes') or '')
    if m:
        try:
            datestr = next(g for g in m.groups() if g)
            age = (today - datetime.date.fromisoformat(datestr)).days
            if age <= 7: return 'T2_REGISTRY'
        except ValueError: pass
    if PAT_FIELD.search(r.get('notes') or ''): return 'T3_FIELD'
    return 'T4_NEEDS'

def load(path):
    return list(csv.DictReader(open(path, encoding='utf-8-sig')))

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ''
    today = datetime.date.today()
    if mode == '--check-tags':
        wt = load(DB)
        om = io.StringIO(subprocess.run(
            ['git', '-C', BASE, 'show', 'HEAD:Abandoned America - Abandoned or Unused Properties.csv'],
            capture_output=True).stdout.decode('utf-8-sig'))
        old = {key(r): r for r in csv.DictReader(om)}
        fresh = []
        for r in wt:
            o = old.get(key(r))
            if o is None:
                if any(PAT_HUMAN.search(r.get(c) or '') for c in ('human_confirmed','notes','status')):
                    fresh.append((key(r), 'NEW ROW already human-tagged'))
                continue
            for c in ('human_confirmed', 'notes', 'status'):
                if PAT_HUMAN.search(r.get(c) or '') and not PAT_HUMAN.search(o.get(c) or ''):
                    fresh.append((key(r), f'NEW TAG in {c}')); break
        if fresh:
            print(f'!! {len(fresh)} uncommitted human tag(s) in working tree — RESCUE before touching the CSV:')
            for k, why in fresh: print('  ', k, '—', why)
            sys.exit(1)
        print('no uncommitted human tags'); sys.exit(0)

    rows = load(DB)
    ledger, by_city = {}, {}
    for r in rows:
        t = classify(r, today)
        ledger[key(r)] = t
        by_city.setdefault((r.get('city'), r.get('state')), {'T1':0,'T2':0,'T3':0,'T4':0})
        by_city[(r.get('city'), r.get('state'))][t[:2]] += 1
    json.dump({'generated': today.isoformat(), 'rows': len(rows),
               'tier_counts': {t: sum(1 for v in ledger.values() if v == t)
                               for t in ('T1_HUMAN','T2_REGISTRY','T3_FIELD','T4_NEEDS')},
               'by_city': {f'{c}, {s}': d for (c, s), d in sorted(by_city.items())},
               'ledger': ledger}, open(OUT, 'w'), indent=1)
    tc = json.load(open(OUT))['tier_counts']
    print(f"{len(rows)} rows | " + ' | '.join(f'{k}: {v}' for k, v in tc.items()))
    worst = sorted(by_city.items(), key=lambda x: -x[1]['T4'])[:12]
    print('biggest still-needs backlogs:')
    for (c, s), d in worst:
        if d['T4'] >= 10: print(f"  {c}, {s}: {d['T4']} need | good {d['T1']+d['T2']+d['T3']}")

    if mode == '--next':
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 16
        worst_c = next((c for (c, s), d in worst if d['T4'] >= 10), None)
        print('\nnext batch candidates:', worst_c)
        shown = 0
        for r in rows:
            if ledger[key(r)] == 'T4_NEEDS' and r.get('city') == worst_c and shown < n:
                print(f"  {r['address']} | {r.get('status')} | {r.get('type')}")
                shown += 1
if __name__ == '__main__':
    main()
