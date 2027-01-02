#!/usr/bin/env python3
"""enrich-queue.py — rank rows that need MORE INFORMATION (user directive 2027-01-02:
"we need to web scrap/search or otherwise explore and identify every building with
more information"). Scores each row by information gaps and groups by city so a
shift can pick one city and fully condense it (cluster-first).

Output: scratch/enrich_queue.json  {generated, total_rows, cities:[{city,state,
score,gaps:{...},worst:[addresses]}]}
Score: no_owner 3, no_assessment 3, no_source 2, no evidence note 2, empty lat/lng 2.
Evidence note = any of the dated proof phrases (registry-open verified / imagery /
GROUND-TRUTHED / HUMAN CONFIRMED / city records check)."""
import csv, json, os, re, datetime

DB = os.path.join(os.path.dirname(__file__), '..', 'Abandoned America - Abandoned or Unused Properties.csv')
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scratch', 'enrich_queue.json')

EVID = re.compile(r'registry-open verified|imagery|GROUND-TRUTHED|HUMAN CONFIRMED|city records check', re.I)

def main():
    with open(DB, encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    cities = {}
    for r in rows:
        key = (r['city'].strip(), r['state'].strip())
        g = {'no_owner': 0, 'no_assessment': 0, 'no_source': 0, 'no_evidence': 0, 'no_coords': 0}
        if not (r.get('owner') or '').strip(): g['no_owner'] += 1
        if not (r.get('assessment') or '').strip(): g['no_assessment'] += 1
        if not (r.get('source') or '').strip(): g['no_source'] += 1
        if not EVID.search(r.get('notes') or ''): g['no_evidence'] += 1
        try:
            lat = float(r.get('lat') or r.get('latitude') or 0)
            lng = float(r.get('lng') or r.get('lon') or r.get('longitude') or 0)
            if not (-90 <= lat <= 90) or not (-180 <= lng <= -30): g['no_coords'] += 1
        except ValueError:
            g['no_coords'] += 1
        score = 3*g['no_owner'] + 3*g['no_assessment'] + 2*g['no_source'] + 2*g['no_evidence'] + 2*g['no_coords']
        c = cities.setdefault(key, {'score': 0, 'gaps': {k: 0 for k in g}, 'rows': 0, 'worst': []})
        c['score'] += score; c['rows'] += 1
        for k in g: c['gaps'][k] += g[k]
        if score >= 6: c['worst'].append((score, r['address']))
    out = {'generated': datetime.date.today().isoformat(), 'total_rows': len(rows), 'cities': []}
    for (c, s), v in sorted(cities.items(), key=lambda kv: -kv[1]['score']):
        out['cities'].append({'city': c, 'state': s, 'score': v['score'], 'rows': v['rows'],
                              'gaps': v['gaps'],
                              'worst': [a for _, a in sorted(v['worst'], reverse=True)[:15]]})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w') as f:
        json.dump(out, f, indent=1)
    for cty in out['cities'][:10]:
        print(f"{cty['city']}, {cty['state']}: rows={cty['rows']} score={cty['score']} gaps={cty['gaps']}")

if __name__ == '__main__':
    main()
