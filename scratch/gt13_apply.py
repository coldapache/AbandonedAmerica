#!/usr/bin/env python3
"""Shift #13: record ground-truth verdicts into notes. Idempotent appends."""
import csv, io, os

DB = "Abandoned America - Abandoned or Unused Properties.csv"
rows = list(csv.DictReader(open(DB, encoding="utf-8-sig")))
fields = list(rows[0].keys())

STANDING = {
 "3212 N Achilles": "structure confirmed at centroid",
 "2918 W Galena": "structure confirmed at centroid",
 "2433 W Michigan St": "structure confirmed at centroid",
 "6312 W Leon": "house stands on parcel WEST of centroid (centroid on E roof edge)",
 "5076 N 24th Pl": "single-story bldg stands on parcel (centroid at bldg corner)",
 "2718 N 46th": "structure confirmed at centroid",
 "216 N Water": "large flat-roof commercial bldg confirmed at point; MIXED USE type stands",
 "3252 N 35th": "small roofed outbuilding/shed AT centroid; possible main bldg behind frontage",
}
CONFLICT = ["4554-A N 49th","7124 W Cody","2916 W Michigan","2417/2419 N 25th","4441 N 53rd",
            "4716 N 36th","3204 N 14th St","4272 N 48th","3760 N 28th","3232/3234 N 6th",
            "2974 N 14th St","1626 N 24th Pl"]
# NOTE: CONFLICT keys must be MORE specific than STANDING keys sharing the house number
# (3204 N 14th vs 3252 N Achilles was fine, but '2974 N 14th'/'3204 N 14th' collide on 'N 14th'
#  and '3252 N 35th' in STANDING vs nothing — dict iteration order made '3252 N Achilles' lose
#  to nothing here; the real prior failure: use full distinctive street tokens, never number-only.)
CONFLICT_NOTE = ("; imagery-vs-records conflict: parcel OPEN (no structure) in 2027-01-01 z21 aerial ground-truth "
                 "but city registry + nonzero improvements + zero demo permits — kept VACANT, "
                 "confirm vs city demolition records before any reclass")
STAND_PREFIX = "GROUND-TRUTH 2027-01-01 z20/z21 aerial: "

n_st=n_cf=0
for r in rows:
    if r["state"]!="WI": continue
    addr = r["address"]
    notes = r["notes"] or ""
    for key, det in STANDING.items():
        if key in addr and "GROUND-TRUTH" not in notes:
            r["notes"] = (notes + "; " if notes else "") + STAND_PREFIX + det
            n_st += 1
            break
    else:
        for key in CONFLICT:
            if key in addr and "imagery-vs-records conflict" not in notes:
                r["notes"] = (notes + "; " if notes else "") + CONFLICT_NOTE
                n_cf += 1
                break

print("standing noted:", n_st, "conflict noted:", n_cf)
assert n_st==8 and n_cf==12, (n_st, n_cf)

buf = io.StringIO()
w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
w.writeheader()
for r in rows: w.writerow(r)
data = buf.getvalue().encode("utf-8-sig")
assert b"\r\n" not in data
open(DB,"wb").write(data)
print("written", len(rows), "rows")
