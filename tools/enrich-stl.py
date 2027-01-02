#!/usr/bin/env python3
"""enrich-stl.py — enrich St. Louis CITY rows from the official assessor's
annual parcel CSV (static.stlouis-mo.gov/open-data/assessor/Parcels-CSV-1997-Current.zip,
2025.csv, keyless). Fills owner + official assessment; notes carry parcel no,
zoning and the assessor's official VACBLDGYR (year building went vacant).
Idempotent. Usage: --dry | --apply"""
import csv, datetime, io, os, re, sys, zipfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(BASE, 'Abandoned America - Abandoned or Unused Properties.csv')
CACHE = os.path.expanduser('~/.hermes/profiles/abandoned-america/cache/scratch')
ROLL = os.path.join(CACHE, 'stl_2025.csv')
ZIPURL = 'https://static.stlouis-mo.gov/open-data/assessor/Parcels-CSV-1997-Current.zip'
SUFFIXES = {'ST','AVE','RD','DR','BLVD','PL','LN','TER','CT','PKWY','SQ','WY','HWY','CIR','PKY','ALY','WAY','PIKE'}
DIRS = {'N','S','E','W','NE','NW','SE','SW'}

def norm(s):
    s = re.sub(r'[^A-Z0-9]', ' ', (s or '').upper())
    for w, ab in (('NORTH','N'),('SOUTH','S'),('EAST','E'),('WEST','W'),
                  ('NORTHEAST','NE'),('NORTHWEST','NW'),('SOUTHEAST','SE'),('SOUTHWEST','SW'),
                  ('SAINT','ST'),('AVENUE','AVE'),('STREET','ST'),('ROAD','RD'),('DRIVE','DR'),
                  ('BOULEVARD','BLVD')):
        s = re.sub(rf'\b{w}\b', ab, s)
    return ' '.join(s.split())

def street_key(toks):
    while toks and toks[-1] in SUFFIXES and len(toks) > 1: toks = toks[:-1]
    return ' '.join(t for t in toks if t not in DIRS)

def load_roll():
    if not os.path.exists(ROLL):
        import urllib.request
        zp = os.path.join(CACHE, 'stl_parcels.zip')
        if not os.path.exists(zp):
            urllib.request.urlretrieve(ZIPURL, zp)
        with zipfile.ZipFile(zp) as z:
            open(ROLL, 'wb').write(z.read('parcels_csv_1997-2025/2025.csv'))
    m = {}
    with open(ROLL, encoding='latin-1') as fh:
        for r in csv.DictReader(fh):
            num = (r.get('ADDRNUM') or '').strip()
            sk = street_key(norm(r.get('STREETNAME','')).split())
            if num and sk:
                k = (num, sk)
                if k not in m: m[k] = r
    return m

def main():
    apply = '--apply' in sys.argv
    roll = load_roll()
    rows = list(csv.DictReader(open(DB, encoding='utf-8-sig')))
    fields = list(rows[0].keys())
    today = datetime.date.today().isoformat()
    matched = fo = fa = novac = 0; misses = []
    for r in rows:
        if not ((r.get('city') or '').strip().lower().startswith('saint louis')
                or (r.get('city') or '').strip().lower().startswith('st. louis')):
            continue
        m = re.match(r'\s*(\d+[A-Z]?)\s+(.*)', r['address'])
        if not m: continue
        rest = m.group(2).partition(',')[0]
        toks = [t for t in norm(rest).split() if not t[:1].isdigit()]
        hit = roll.get((m.group(1).upper(), street_key(toks)))
        if not hit:
            misses.append(r['address']); continue
        matched += 1
        owner = (hit.get('OWNERNAME') or '').strip()
        if owner and owner.upper() not in ('NULL','') and not (r.get('owner') or '').strip():
            r['owner'] = owner.title(); fo += 1
        try: tot = int(float(hit['ASMTTOTAL']))
        except Exception: tot = 0
        if tot > 0 and not (r.get('assessment') or '').strip():
            r['assessment'] = f'${tot:,}'; fa += 1
        try: vy = int(float(hit.get('VACBLDGYR') or 0))
        except Exception: vy = 0
        if vy > 1900: novac += 1
        note = (f"STL assessor 2025 roll (parcel {hit.get('CITYBLOCK','')}/{hit.get('PARCEL','')}, "
                f"zoning {hit.get('ZONING1','')}, vac-bldg-yr {vy or 'n/a'}); verified {today}")
        if 'STL assessor 2025 roll' not in (r.get('notes') or ''):
            r['notes'] = ((r.get('notes') or '') + '; ' if (r.get('notes') or '') else '') + note
    print(f'matched {matched} | owners {fo} | assessments {fa} | rows with official VACBLDGYR {novac} | misses {len(misses)}')
    print('sample misses:', misses[:8])
    if apply:
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=fields, lineterminator='\n')
        w.writeheader(); w.writerows(rows)
        with open(DB, 'wb') as fh:
            fh.write(b'\xef\xbb\xbf' + buf.getvalue().encode())
        print('applied.')

if __name__ == '__main__':
    main()
