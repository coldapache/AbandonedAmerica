#!/usr/bin/env python3
"""Fill owner + assessment for Cuyahoga County OH rows from the county's public
Parcel_Fabric_Taxparcels FeatureServer (CCFO open data mirror of MyPLACE).

Keyed on the 8-digit `Parcel NNNNNNNN` token already present in our notes.
Owner = parcel_owner (+ second_owner if present). Assessment = tax_assessed_total
(current tax year). Usage: python3 tools/cuyahoga-owners.py [--apply]
"""
import csv, json, os, re, sys, time, urllib.request, urllib.parse

CSV = "Abandoned America - Abandoned or Unused Properties.csv"
URL = ("https://gis.cuyahogacounty.gov/server/rest/services/CCFO/"
       "Parcel_Fabric_Taxparcels/FeatureServer/0/query")
FIELDS = ("parcel_id,parcel_owner,second_owner,par_addr_all,parcel_city,"
          "parcel_zip,tax_assessed_total,tax_market_total,cur_tax_year")
PIN_RE = re.compile(r"Parcel\s+(\d{8})\b", re.I)


def query(where):
    p = {"where": where, "outFields": FIELDS, "f": "json", "returnGeometry": "false",
         "resultRecordCount": 1000}
    req = urllib.request.Request(URL + "?" + urllib.parse.urlencode(p),
                                 headers={"User-Agent": "abandoned-america-research"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get("features", [])


def money(v):
    if v is None:
        return ""
    return "${:,.0f}".format(float(v))


def main():
    apply = "--apply" in sys.argv
    with open(CSV, newline="", encoding="utf-8-sig") as f:
        rdr = csv.DictReader(f)
        rows = list(rdr)
        fields = rdr.fieldnames or []

    targets = {}  # pin -> row index
    for i, r in enumerate(rows):
        if r["state"].upper() != "OH" or (r.get("owner") or "").strip():
            continue
        m = PIN_RE.search(r.get("notes") or "")
        if m:
            targets.setdefault(m.group(1), i)

    print(f"{len(targets)} owner-empty OH rows with parcel pins")
    recs = {}
    pins = list(targets)
    for j in range(0, len(pins), 100):
        chunk = pins[j:j+100]
        where = "parcel_id IN (" + ",".join("'%s'" % p for p in chunk) + ")"
        for feat in query(where):
            recs[feat["attributes"]["parcel_id"]] = feat["attributes"]
        time.sleep(1.1)

    changed = 0
    for pin, i in sorted(targets.items()):
        r = rows[i]
        a = recs.get(pin)
        if not a:
            print(f"NO MATCH {pin}: {r['address']}")
            continue
        owner = (a.get("parcel_owner") or "").strip()
        if a.get("second_owner"):
            owner = (owner + " & " + a["second_owner"].strip()).strip(" &")
        assess = money(a.get("tax_assessed_total"))
        if not owner:
            print(f"NO OWNER {pin}: {r['address']} (county record blank)")
            continue
        addr_ok = r["address"].split(",")[0].strip().upper().split(" ")[0] == \
                  (a.get("par_addr_all") or "").split()[0]
        print(f"{r['address']:35s} -> {owner:40s} | {assess:>12s} | "
              f"taxyr {int(a.get('cur_tax_year') or 0)} | addr{'OK' if addr_ok else 'CHECK: ' + (a.get('par_addr_all') or '')}")
        r["owner"] = owner.upper()
        if assess and not (r.get("assessment") or "").strip():
            r["assessment"] = assess
        changed += 1

    print(f"would change {changed}/{len(targets)} rows")
    if not apply:
        return
    with open(CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)
    print("applied")


if __name__ == "__main__":
    main()
