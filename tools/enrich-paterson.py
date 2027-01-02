#!/usr/bin/env python3
"""enrich-paterson.py — re-join Paterson NJ rows against the city's LIVE
Registered Vacant & Abandoned Properties (RAP) list.
Sources (keyless, fetched 2027-01-02):
  current: https://www.patersonnj.gov/DocumentCenter/View/427/Registered-Vacant-and-Abandoned-Properties-RAP-List  (PDF: Violation Id / Block/Lot / Address / Status)
  legacy:  https://www.patersonnj.gov/DocumentCenter/View/283/2020-Listing-of-Vacant-and-Abandoned-Properties       (xlsx: RAP NO./WARD/BLOCK/LOT/ADDRESS/OWNER, 920 rows)
Rows whose RAP id appears in the CURRENT list w/ status Open get a dated
registry-open stamp (T2). Owner gaps filled from legacy list (dated note).
Idempotent. Usage: --dry | --apply"""
import csv, datetime, os, re, sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(BASE, 'Abandoned America - Abandoned or Unused Properties.csv')
SCRATCH = os.path.expanduser('~/.hermes/profiles/abandoned-america/cache/scratch')
PDF = os.path.join(SCRATCH, 'rap_current.pdf')
XLSX = os.path.join(SCRATCH, 'rap2020.xlsx')
CUR_URL = 'https://www.patersonnj.gov/DocumentCenter/View/427/Registered-Vacant-and-Abandoned-Properties-RAP-List'
LEG_URL = 'https://www.patersonnj.gov/DocumentCenter/View/283/2020-Listing-of-Vacant-and-Abandoned-Properties'

def fetch():
    import urllib.request
    for url, dest in ((CUR_URL, PDF), (LEG_URL, XLSX)):
        if not os.path.exists(dest):
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            open(dest, 'wb').write(urllib.request.urlopen(req, timeout=120).read())

def load_current():
    from pypdf import PdfReader
    m = {}
    for page in PdfReader(PDF).pages:
        for line in (page.extract_text() or '').splitlines():
            g = re.match(r'\s*(RAP\d+)\s+([\d.]+)\s+([\d.]+)\s+(.+?)\s{2,}(Open|Closed|[A-Za-z]+)\s*$', line)
            if g: m[g.group(1)] = (g.group(2).rstrip('.'), g.group(3).rstrip('.'), g.group(4).strip(), g.group(5))
    return m

def load_legacy():
    import openpyxl
    m = {}
    for r in openpyxl.load_workbook(XLSX).active.iter_rows(min_row=2, values_only=True):
        if r[0]: m[str(r[0]).strip()] = {'addr': r[5], 'owner': r[6]}
    return m

def main():
    apply = '--apply' in sys.argv
    fetch(); cur = load_current(); leg = load_legacy()
    print(f'current live list: {len(cur)} entries | legacy 2020 list: {len(leg)}')
    rows = list(csv.DictReader(open(DB, encoding='utf-8-sig')))
    fields = list(rows[0].keys())
    today = datetime.date.today().isoformat()
    stamped = owner_fill = no_match = 0; unmatched = []
    for r in rows:
        if (r.get('city') or '').strip() != 'Paterson': continue
        notes = r.get('notes') or ''
        m = re.search(r'RAP(\d+)', notes) or re.search(r'RAP(\d+)', (r.get('source') or ''))
        rid = ('RAP' + m.group(1)) if m else None
        hit = cur.get(rid) if rid else None
        if hit:
            blk, lot, addr, status = hit
            if status.lower() == 'open':
                stamp = (f"Paterson RAP list verified {today}: {rid} status {status.upper()} "
                         f"(block {blk} lot {lot}, '{addr}') on city's live RAP registry")
                if f'Paterson RAP list verified {today}' not in notes:
                    r['notes'] = (notes + '; ' if notes else '') + stamp
                    stamped += 1
        elif rid:
            unmatched.append(rid); no_match += 1
        else:
            unmatched.append('(no RAP id)'); no_match += 1
        old = leg.get(rid) if rid else None
        if old and old.get('owner') and not (r.get('owner') or '').strip():
            r['owner'] = str(old['owner']).title().rstrip(',')
            r['notes'] = (r['notes'] + '; ' if (r['notes'] or '') else '') + \
                f"owner per city RAP listing (2020 vintage list, legacy join)"
            owner_fill += 1
    print(f'stamped: {stamped} | owner fills: {owner_fill} | no match: {no_match}')
    print('unmatched sample:', unmatched[:12])
    if apply:
        import io
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=fields, lineterminator='\n')
        w.writeheader(); w.writerows(rows)
        with open(DB, 'wb') as fh:
            fh.write(b'\xef\xbb\xbf' + buf.getvalue().encode())
        print('applied.')

if __name__ == '__main__':
    main()
