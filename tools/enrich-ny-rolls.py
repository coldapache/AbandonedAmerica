#!/usr/bin/env python3
"""enrich-ny-rolls.py — fill owner + official assessment for NY rows from the
NYS statewide assessment roll (data.ny.gov 7vem-aaz7, free, no auth, 2025 roll).
Assessment column gets the official `assessment_total` only where currently
empty; full market value + SBL go in a dated note. Join: street number +
normalized street name (suffixes stripped both sides) within city.
Usage: --dry (default) | --apply"""
import csv, datetime, io, json, os, re, sys, urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(BASE, 'Abandoned America - Abandoned or Unused Properties.csv')
CACHE = os.path.expanduser('~/.hermes/profiles/abandoned-america/cache/scratch')
API = 'https://data.ny.gov/api/resource/7vem-aaz7.json'
COLS = ('roll_year,parcel_address_number,parcel_address_street,parcel_address_suff,'
        'primary_owner_first_name,primary_owner_last_name,additional_owner_1_first,'
        'additional_owner_1_last_name,assessment_total,full_market_value,property_class,'
        'print_key_code,municipality_name')
CITIES = ['Buffalo', 'Rochester', 'Albany']
SUFFIXES = {'ST','AVE','RD','DR','BLVD','PL','LN','TER','CT','PKWY','SQ','WY','HWY','CIR','PKY','ALY','WAY','PIKE'}
DIRS = {'N','S','E','W','NE','NW','SE','SW'}

def norm(s):
    s = re.sub(r'[^A-Z0-9]', ' ', (s or '').upper())
    s = re.sub(r'\bNORTH\b','N',s); s = re.sub(r'\bSOUTH\b','S',s)
    s = re.sub(r'\bEAST\b','E',s); s = re.sub(r'\bWEST\b','W',s)
    s = re.sub(r'\bNORTHEAST\b','NE',s); s = re.sub(r'\bNORTHWEST\b','NW',s)
    s = re.sub(r'\bSOUTHEAST\b','SE',s); s = re.sub(r'\bSOUTHWEST\b','SW',s)
    s = re.sub(r'\bSAINT\b','ST',s)
    return ' '.join(s.split())

def strip_sfx(toks):
    # strip only TRAILING suffix tokens (so 'St Paul St' -> 'ST PAUL', not 'PAUL')
    while toks and toks[-1] in SUFFIXES and len(toks) > 1:
        toks = toks[:-1]
    return ' '.join(toks)

def key_of(num, street, suff=''):
    toks = norm(street + ' ' + suff).split()
    return (num.strip().upper(), strip_sfx(toks))

def fetch(city):
    p = os.path.join(CACHE, f'nyroll_{city}.jsonl')
    if not os.path.exists(p):
        rows, offset = [], 0
        while True:
            url = f"{API}?$select={COLS}&$where=municipality_name='{city}'&$limit=50000&$offset={offset}"
            page = json.loads(urllib.request.urlopen(url, timeout=600).read())
            rows.extend(page)
            if len(page) < 50000: break
            offset += 50000
        with open(p, 'w') as fh:
            for r in rows: fh.write(json.dumps(r) + '\n')
    return p

def main():
    apply = '--apply' in sys.argv
    db_rows = list(csv.DictReader(open(DB, encoding='utf-8-sig')))
    fields = list(db_rows[0].keys())
    today = datetime.date.today().isoformat()

    rmap = {}
    for city in CITIES:
        n = 0
        for line in open(fetch(city)):
            r = json.loads(line)
            k = key_of(r.get('parcel_address_number',''), r.get('parcel_address_street',''),
                       r.get('parcel_address_suff') or '')
            if k[0] and k[1] and k not in rmap:
                rmap[k] = r; n += 1
        print(f'{city} roll unique keys: {n}', flush=True)

    matched = filled_owner = filled_assess = 0
    misses = []
    for r in db_rows:
        if r['state'] != 'NY' or r['city'] not in CITIES: continue
        m = re.match(r'\s*(\d+[A-Z]?)[\s\-]*(.*)', r['address'] or '')
        if not m: misses.append((r['address'],'no house no')); continue
        num = m.group(1).upper()
        rest = m.group(2).partition(',')[0]  # drop ", city, state zip" junk
        toks = [t for t in norm(rest).split() if t not in DIRS and not t[:1].isdigit()]
        street = strip_sfx(toks)
        hit = rmap.get((num, street))
        if not hit:
            rng = re.match(r'\s*(\d+[A-Z]?\s*[\-–]\s*\d+[A-Z]?)', r['address'])
            if rng:  # roll may store the range itself as the number
                hit = rmap.get((rng.group(1).upper().replace(' ',''), street))
        if not hit:
            m2 = re.match(r'\s*\d+[\s\-]*(\d+[A-Z]?)[\s\-]*(.*)', rest)
            if m2:  # address range: try second number too
                hit = rmap.get((m2.group(1).upper(), strip_sfx([t for t in norm(m2.group(2)).split() if t not in DIRS and not t[:1].isdigit()])))
        if not hit and toks:
            first = strip_sfx([t for t in toks[:1]])  # roll may hold first word only
            hit = rmap.get((num, first))
        if not hit:
            misses.append((r['address'], f'{num}|{street}')); continue
        matched += 1
        owner = ' '.join(x for x in (hit.get('primary_owner_first_name'), hit.get('primary_owner_last_name'),
                                     hit.get('additional_owner_1_last_name')) if x and x.upper() not in ('NOT AVAILABLE',''))
        owner = re.sub(r'\s+', ' ', owner).strip()
        if owner and not (r.get('owner') or '').strip():
            r['owner'] = owner; filled_owner += 1
        at, fmv = int(hit.get('assessment_total') or 0), int(hit.get('full_market_value') or 0)
        if at > 0 and not (r.get('assessment') or '').strip():
            r['assessment'] = f'${at:,}'; filled_assess += 1
        note = (f"NY assessment roll {hit.get('roll_year','')} ({hit.get('municipality_name','')} SBL "
                f"{hit.get('print_key_code','')}, class {hit.get('property_class','')}): official assessed ${at:,}, "
                f"full market ${fmv:,}; verified {today}")
        if f"SBL {hit.get('print_key_code','')}" not in (r.get('notes') or ''):
            r['notes'] = ((r.get('notes') or '') + '; ' if (r.get('notes') or '') else '') + note
    print(f'matched {matched} | owners filled {filled_owner} | assessments filled {filled_assess} | misses {len(misses)}')
    print('sample misses:', misses[:10])
    if apply and matched:
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=fields, lineterminator='\n')
        w.writeheader(); w.writerows(db_rows)
        with open(DB, 'wb') as fh:
            fh.write(b'\xef\xbb\xbf' + buf.getvalue().encode())
        print('applied.')

if __name__ == '__main__':
    main()
