#!/usr/bin/env python3
"""Gap audit for the Abandoned America database.

Reports:
  1. Field-completeness gaps (owner / assessment / source / human_confirmed)
  2. Assessment format violations ($ + thousands separators required)
  3. Near-duplicate addresses (normalized) and shared-coordinate collisions
  4. Per-city queue ranked by unverified volume, written to tools/gap-report.json

Usage: python3 tools/gap-audit.py [--fix-assess] [--fix-dup ADDRESS_SUBSTR MERGE_INTO_SUBSTR]
"""
import csv, json, re, sys, os

CSV_PATH = os.path.join(os.path.dirname(__file__), "..", "Abandoned America - Abandoned or Unused Properties.csv")
OUT = os.path.join(os.path.dirname(__file__), "gap-report.json")

def blank(r, f): return not (r.get(f) or "").strip()

def norm_addr(a):
    a = a.lower()
    a = re.sub(r",\s*[^,]+,?\s*\d{5}.*$", "", a)          # strip trailing city/state/zip
    a = re.sub(r"[\.,]", "", a)
    for full, ab in [("street","st"),("avenue","ave"),("drive","dr"),("road","rd"),
                     ("boulevard","blvd"),("place","pl"),("lane","ln"),("north","n"),
                     ("south","s"),("east","e"),("west","w")]:
        a = re.sub(rf"\b{full}\b", ab, a)
    return " ".join(a.split())

def load():
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f)), f

def audit(rows):
    rep = {"total": len(rows)}
    rep["verified"] = sum(1 for r in rows if not blank(r, "human_confirmed"))
    for f in ("owner", "assessment", "source"):
        rep[f"missing_{f}"] = sum(1 for r in rows if blank(r, f))

    badfmt = [i for i, r in enumerate(rows)
              if r["assessment"].strip() and not re.match(r"^\$[\d,]+$", r["assessment"].strip())]
    rep["assessment_format_violations"] = len(badfmt)

    # normalized address duplicates (within same city+state)
    key = lambda r: (norm_addr(r["address"]), r["city"].strip().lower(), r["state"].strip().upper())
    groups = {}
    for i, r in enumerate(rows):
        groups.setdefault(key(r), []).append(i)
    rep["address_dups"] = [
        {"count": len(ix), "addresses": [rows[i]["address"] for i in ix],
         "coords": [(rows[i]["lat"], rows[i]["lon"]) for i in ix]}
        for k, ix in groups.items() if len(ix) > 1
    ]

    # shared-coordinate collisions (4dp ~ 10 m) with different normalized addresses
    cgroups = {}
    for i, r in enumerate(rows):
        try: ck = (round(float(r["lat"]), 4), round(float(r["lon"]), 4))
        except ValueError: continue
        cgroups.setdefault(ck, set()).add(norm_addr(r["address"]))
    rep["coord_collisions"] = sorted(
        [{"coord": list(k), "distinct_addresses": len(v)} for k, v in cgroups.items() if len(v) > 1],
        key=lambda d: -d["distinct_addresses"])
    return rep

def city_queue(rows):
    q = {}
    for r in rows:
        c = f'{r["city"].strip()}, {r["state"].strip().upper()}'
        d = q.setdefault(c, {"total": 0, "verified": 0, "missing_owner": 0,
                             "missing_assessment": 0, "missing_source": 0})
        d["total"] += 1
        if not blank(r, "human_confirmed"): d["verified"] += 1
        if blank(r, "owner"): d["missing_owner"] += 1
        if blank(r, "assessment"): d["missing_assessment"] += 1
        if blank(r, "source"): d["missing_source"] += 1
    # rank: most unverified first
    ranked = sorted(q.items(), key=lambda kv: -(kv[1]["total"] - kv[1]["verified"]))
    return [{"city": c, **d, "unverified": d["total"] - d["verified"]} for c, d in ranked]

def fix_assessments(rows):
    n = 0
    for r in rows:
        a = r["assessment"].strip()
        if a and not re.match(r"^\$[\d,]+$", a):
            digits = re.sub(r"[^\d]", "", a)
            if digits:
                r["assessment"] = "$" + format(int(digits), ",")
                n += 1
    return n

def save(rows):
    fieldnames = ["address","lat","lon","city","state","zip","type","status","owner",
                  "assessment","link","source","notes","human_confirmed"]
    with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader(); w.writerows(rows)

if __name__ == "__main__":
    rows, _ = load()
    if "--fix-assess" in sys.argv:
        n = fix_assessments(rows); save(rows)
        print(f"fixed {n} assessment formats")
    rep = audit(rows)
    rep["city_queue"] = city_queue(rows)
    with open(OUT, "w") as f: json.dump(rep, f, indent=1)
    print(json.dumps({k: v for k, v in rep.items() if k != "city_queue"}, indent=1))
    print(f"\nTop 15 unverified cities:")
    for c in rep["city_queue"][:15]:
        print(f'  {c["unverified"]:4d} unverified / {c["total"]:4d}  {c["city"]}  '
              f'(owner-{c["missing_owner"]}, assess-{c["missing_assessment"]}, src-{c["missing_source"]})')
    print(f"\nreport -> {OUT}")
