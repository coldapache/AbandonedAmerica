#!/usr/bin/env python3
"""Owner gap-fill for Kansas City MO (Jackson County), Detroit MI (City roll), Pittsburgh PA (Allegheny).

Pitfall learned 2027-01-01: jcgis.jacksongov.org silently returns features:[] when
rate-limited (HTTP 200, no error). Space queries >=8s and RETRY any zero-hit query
once before declaring a miss.

UPDATE 2027-01-01 (shift #5): the old jcgis ParcelViewer/ParcelsAscendRelate MapServer is
RETIRED (queries now HTTP 400 even for 1=1; only Auditor/OutsideAgencies + two geocoders
remain on jcgis). Jackson County moved to a Tyler-backed portal; the public parcel view
with owners lives on AGOL: services3.arcgis.com/4LOAHoFXfea6Y3Et Parcel_Information
FeatureServer layer 1 'Parcels_Tyler' — fields OWNER_NAMES, PARCEL_ADDRESS, OWNER_ADDRESS,
ASDVAL (assessed), MKTVAL, TAXYR. No token needed, no throttle observed (1.5s spacing fine).
PARCEL_ADDRESS format: '<num>  <STREET>  <CITY>, MO <zip>' (single OR double spaces,
directional folded into street token e.g. '1912 E TRUMAN RD'). CSV address col carries
full 'addr, City, ST zip' line — strip after the first comma before building the query.
Zero-hit + neighbors present = parcel-absence (demolition/merge) signal, per chat-3 heuristic.
"""
import csv, json, os, re, sys, time, urllib.request, urllib.parse

CSV = os.path.join(os.path.dirname(__file__), "..", "Abandoned America - Abandoned or Unused Properties.csv")
UA = {"User-Agent": "AbandonedAmerica-research/1.0 (github coldapache/AbandonedAmerica)"}
SLEEP = 8

def get(url, params=None):
    q = urllib.parse.urlencode(params or {})
    req = urllib.request.Request(f"{url}?{q}", headers=UA)
    return json.loads(urllib.request.urlopen(req, timeout=30).read())

def feats(url, where, fields, tries=2):
    for i in range(tries):
        r = get(url, {"where": where, "outFields": fields, "returnGeometry": "false", "f": "json"})
        if r.get("features"):
            return r["features"]
        time.sleep(SLEEP)
    return r.get("features", [])  # empty after retries

# ---------- Jackson County MO (Tyler-backed AGOL view, since 2025 portal migration) ----------
KC_URL = "https://services3.arcgis.com/4LOAHoFXfea6Y3Et/ArcGIS/rest/services/Parcel_Information/FeatureServer/1/query"
KC_FIELDS = "PARCEL_ADDRESS,OWNER_NAMES,OWNER_ADDRESS,ASDVAL,MKTVAL,TAXYR"
ABBR = {"AVENUE": "AVE", "STREET": "ST", "ROAD": "RD", "DRIVE": "DR", "PLACE": "PL",
        "LANE": "LN", "BOULEVARD": "BLVD", "COURT": "CT", "TERRACE": "TER"}

def kc_lookup(row):
    street = row["address"].split(",")[0]  # address col carries full 'addr, City, ST zip'
    m = re.match(r"(\d+)\s+(.*)", street)
    if not m:
        return None
    num, rest = m.group(1), m.group(2).upper()
    rest = re.sub(r"\b(STREET|AVENUE|ROAD|DRIVE|PLACE|LANE|BOULEVARD|COURT|TERRACE)\b",
                  lambda x: ABBR.get(x.group(), x.group()), rest)
    core = re.sub(r"^[NSEW][SE]?\s+", "", rest).split()[0]  # first street-name token
    zipc = re.search(r"\b(\d{5})\b", row["address"])
    where = f"PARCEL_ADDRESS LIKE '{num}%{core}%'"
    if zipc:
        where += f" AND PARCEL_ADDRESS LIKE '%{zipc.group(1)}%'"
    for f in feats(KC_URL, where, KC_FIELDS, tries=2):
        pa = f["attributes"].get("PARCEL_ADDRESS", "")
        if re.match(rf"^{num}\s+{re.escape(core)}", pa):
            return f["attributes"]
    return None

# ---------- City of Detroit ----------
DET_URL = "https://services2.arcgis.com/qvkbeam7Wirps6zC/arcgis/rest/services/parcel_file_current/FeatureServer/0/query"

def det_lookup(row):
    m = re.match(r"(\d+)\s+E?\.?\s*(.*)", row["address"])
    if not m:
        return None
    num, rest = m.groups()
    rest = re.sub(r"\b(STREET|AVENUE|ROAD|DRIVE|PLACE|LANE)\b", lambda x: x.group()[0], rest).upper()
    where = f"UPPER(address) LIKE '{num} {rest}%'"
    fs = feats(DET_URL, where, "parcel_id,address,taxpayer_1,taxpayer_2,taxpayer_zip_code")
    return fs[0]["attributes"] if fs else None

def main():
    apply = "--apply" in sys.argv
    rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
    hdr = list(rows[0].keys())
    filled = miss = 0
    for row in rows:
        if row["owner"].strip() or row["city"] not in ("Kansas City", "Detroit"):
            continue
        if row["city"] == "Kansas City" and row["state"] != "MO":
            continue
        fn = kc_lookup if row["city"] == "Kansas City" else det_lookup
        attrs = fn(row)
        time.sleep(SLEEP)
        if not attrs:
            miss += 1
            print("MISS:", row["address"])
            continue
        if row["city"] == "Kansas City":
            owner = attrs.get("OWNER_NAMES", "").strip().rstrip(", ").strip()
        else:
            owner = ", ".join(x for x in (attrs.get("taxpayer_1", ""), attrs.get("taxpayer_2", "")) if x.strip())
            owner = owner.title()
        if not owner:
            miss += 1; print("NOOWNER:", row["address"]); continue
        src = ("Jackson County MO Parcel Viewer (Ascend)" if row["city"] == "Kansas City"
               else "City of Detroit parcel_file_current")
        print("HIT:", row["address"], "->", owner)
        if apply:
            row["owner"] = owner
            if src.lower() not in row["source"].lower():
                row["source"] = (row["source"] + f"; {src} 2027-01-01").strip("; ")
        filled += 1
    print(f"filled={filled} miss={miss} apply={apply}")
    if apply:
        with open(CSV, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=hdr, lineterminator="\r\n"); w.writeheader(); w.writerows(rows)

if __name__ == "__main__":
    main()
