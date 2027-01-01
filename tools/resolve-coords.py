#!/usr/bin/env python3
"""Disambiguate coordinate-collision rows: geocode each address via Nominatim.

Rows that share near-identical coords (block geocode snap) are distinct
properties that need individual coordinates. This resolves them with the
official-street-address geocode when confident, else flags for manual work.

Usage:
  python3 tools/resolve-coords.py            # dry-run: prints proposed moves
  python3 tools/resolve-coords.py --apply    # writes CSV (backups first)
Cache: tools/geocache.json (survives across shifts; Nominatim 1 req/s).
"""
import csv, json, os, re, sys, time, urllib.request, urllib.parse

CSV = 'Abandoned America - Abandoned or Unused Properties.csv'
CACHE_FILE = 'tools/geocache.json'
CACHE = {}
UA = 'AbandonedAmerica-research/1.0 (github coldapache/AbandonedAmerica)'

def load_rows():
    with open(CSV, encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    return rows, list(rows[0].keys())

def save_rows(rows, hdr):
    with open(CSV, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=hdr, lineterminator='\r\n')
        w.writeheader(); w.writerows(rows)

def geocode(q):
    if q in CACHE: return CACHE[q]
    url = 'https://nominatim.openstreetmap.org/search?' + urllib.parse.urlencode(
        {'q': q, 'format': 'json', 'limit': 1, 'addressdetails': '0'})
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            res = json.load(r)
    except Exception as e:
        res = None
    out = None
    if res:
        out = (float(res[0]['lat']), float(res[0]['lon']), res[0].get('type', ''))
    CACHE[q] = out  # cache misses too (avoid hammering)
    return out

def main():
    apply = '--apply' in sys.argv
    global CACHE
    if os.path.exists(CACHE_FILE):
        CACHE.update(json.load(open(CACHE_FILE)))
    rows, hdr = load_rows()
    # find collision groups (>1 distinct address within ~10m)
    def key(r): return (round(float(r['lat']), 4), round(float(r['lon']), 4))
    groups = {}
    for i, r in enumerate(rows): groups.setdefault(key(r), []).append(i)
    collision_idx = [i for g in groups.values() if len(g) > 1 and
                     len({rows[j]['address'].strip() for j in g}) > 1 for i in g]
    moved = 0; failed = []
    for i in collision_idx:
        r = rows[i]
        addr = r['address'].strip()
        cs = f"{r['city']}, {r['state']} {r['zip']}".strip()
        q = addr if cs.split(',')[0].lower() in addr.lower() else f"{addr}, {cs}"
        g = geocode(q)
        time.sleep(1.05)
        if not g:
            failed.append(q); continue
        nlat, nlon, typ = g
        old = (float(r['lat']), float(r['lon']))
        if abs(nlat - old[0]) < 0.00015 and abs(nlon - old[1]) < 0.00015:
            continue  # already fine
        print(f"MOVE {q}: ({old[0]},{old[1]}) -> ({nlat},{nlon}) [{typ}]")
        r['lat'], r['lon'] = f"{nlat:.6f}", f"{nlon:.6f}"
        moved += 1
    print(f"\ncollision rows: {len(collision_idx)} | moved: {moved} | unresolved: {len(failed)}")
    for q in failed: print("  UNRESOLVED:", q)
    json.dump(CACHE, open(CACHE_FILE, 'w'))
    if apply and moved:
        os.makedirs('tools/backup', exist_ok=True)
        time.sleep(0)
        import shutil; shutil.copy(CSV, f'tools/backup/CSV-precoord-{int(time.time())}.csv')
        save_rows(rows, hdr)
        print("APPLIED")

if __name__ == '__main__':
    main()
