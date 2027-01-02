#!/usr/bin/env python3
"""est-value.py — add a clearly-tagged market ballpark to rows lacking an official
assessment (user directive 2027-01-02: "even if we have a ballpark figure for
sq ft / $ in that locality we should be able to reverse engineer a tax value").

Method: est = ZIP-level median Listing Price/SqFt x median SqFt (realtor.com
RDC_Inventory_Core_Metrics_Zip, monthly, free S3 CSV, no auth). Fallbacks:
county-level file, then state-level file. The official `assessment` column is
NEVER written — estimates go in notes as `EST-VALUE <date>: ...` so they can
never be mistaken for tax records. Idempotent: skips rows already EST-VALUE'd
or having an official assessment.

Usage: python3 tools/est-value.py            # dry-run, prints coverage
       python3 tools/est-value.py --apply    # writes notes into the CSV
"""
import csv, datetime, io, json, os, sys, time, urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(BASE, 'Abandoned America - Abandoned or Unused Properties.csv')
CACHE = os.path.expanduser('~/.hermes/profiles/abandoned-america/cache/scratch')
S3 = 'https://econdata.s3-us-west-2.amazonaws.com/Reports/Core/RDC_Inventory_Core_Metrics_{}.csv'

def load(kind):
    p = os.path.join(CACHE, f'rdc_{kind.lower()}.csv')
    if not os.path.exists(p) or os.path.getmtime(p) < os.time() - 30*86400:
        urllib.request.urlretrieve(S3.format(kind), p)
    rows = list(csv.DictReader(open(p)))
    latest = max(r['month_date_yyyymm'] for r in rows)
    return rows, latest

def f(x):
    try: return float(x)
    except (TypeError, ValueError): return None

def main():
    apply = '--apply' in sys.argv
    zips, month = load('Zip')
    zmap = {r['postal_code']: r for r in zips if r['month_date_yyyymm'] == month}
    # county file is keyed by county name + state; build (state, county) -> row
    ctys, _ = load('County')
    cmap = {(r['state'], r['county_name'].lower()): r
            for r in ctys if r['month_date_yyyymm'] == max(x['month_date_yyyymm'] for x in ctys)}
    # state-level fallback
    stats, _ = load('State')
    smonth = max(r['month_date_yyyymm'] for r in stats)
    smap = {r['state']: r for r in stats if r['month_date_yyyymm'] == smonth}

    with open(DB, encoding='utf-8-sig', newline='') as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys())

    today = datetime.date.today().isoformat()
    n_official = n_est = n_skip = n_nodata = 0
    for r in rows:
        notes = r.get('notes') or ''
        if (r.get('assessment') or '').strip():
            n_official += 1; continue
        if 'EST-VALUE' in notes:
            n_skip += 1; continue
        z = (r.get('zip') or '').strip()[:5]
        src = zmap.get(z)
        lvl = 'ZIP'
        if not src or not f(src.get('median_listing_price_per_square_foot')):
            src = None; lvl = None
        if src is None:
            # no county column in our rows; use state fallback
            src = smap.get(r['state'].strip()); lvl = 'state'
        if src is None:
            n_nodata += 1; continue
        psf = f(src.get('median_listing_price_per_square_foot'))
        sf = f(src.get('median_square_feet'))
        if not psf:
            n_nodata += 1; continue
        if sf:
            est = psf * sf
            basis = f"{int(sf):,}sf x ${psf:,.0f}/sf"
        else:
            est = f(src.get('median_listing_price'))
            basis = f"median list ${f(src.get('median_listing_price')):,.0f}"
        if not est:
            n_nodata += 1; continue
        r['notes'] = (notes + '; ' if notes else '') + (
            f"EST-VALUE {today}: ~${round(est,-3):,.0f} market ballpark ({lvl} "
            f"{z or r['state']}: {basis}, realtor.com {month[:4]}-{month[4:]}; "
            f"vacant/distressed condition typically -15..-30%; NOT an official tax assessment)")
        n_est += 1

    print(f"official assessment already present: {n_official}")
    print(f"existing EST-VALUE notes (idempotent skip): {n_skip}")
    print(f"would add estimates now: {n_est} | no market data at all: {n_nodata}")
    if apply and n_est:
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=fields, lineterminator='\n')
        w.writeheader(); w.writerows(rows)
        with open(DB, 'wb') as fh:
            fh.write(b'\xef\xbb\xbf' + buf.getvalue().encode('utf-8'))
        print('applied.')
    elif n_est:
        print('dry-run; re-run with --apply')

if __name__ == '__main__':
    main()
