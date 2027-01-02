#!/usr/bin/env python3
"""Shift #22 batch 10 step 4: append 16 rows to CSV (LF endings, utf-8-sig, keyed-safe append)."""
import csv, json, os, re

ROOT = "/Users/micah/AbandonedAmerica"
CSV = os.path.join(ROOT, "Abandoned America - Abandoned or Unused Properties.csv")
EN = json.load(open("/Users/micah/AbandonedAmerica/scratch/mk_enrich_10.json"))
ORDER = [b["PARCELNBR"] for b in json.load(open("/Users/micah/AbandonedAmerica/scratch/b10_batch.json"))]

# aerial verdicts from z21 parcel-overlay screening 2027-01-02
VERD = {
 "4030001000": ("standing", "gray-shingled hip/gable house fills parcel; centroid on roof"),
 "4331217000": ("standing", "light-gray/white gable-roof house inside parcel boundary; centroid on roof"),
 "3630372100": ("standing", "dark-gray shingled house at parcel N portion; centroid on yard S of structure"),
 "3100160100": ("conflict", "NO main dwelling on parcel; only weathered shed/garage at NW corner, E half informal vehicle parking + debris piles; records show $54,500 improvements"),
 "3123225000": ("standing", "gray-shingled hip/gable house; centroid on roof"),
 "1920616000": ("standing", "dark-charcoal hip-roof house at parcel E portion; centroid on yard W of structure"),
 "2851004110": ("standing", "large flat dark-roofed structure fills parcel; centroid on roof"),
 "3490010000": ("standing", "light-gray shingled gable-roof building inside polygon; centroid on roof"),
 "3512802000": ("standing", "dark low-slope-roofed building fills corner parcel; centroid on roof"),
 "2710431100": ("standing", "large flat gray-roofed building on parcel W portion; centroid on side yard/fence line E; area centroid outside non-convex parcel, interior point used"),
 "3100350100": ("standing", "light-gray shingled hip-roof house at parcel SW portion; centroid on yard E of structure"),
 "2822203000": ("standing", "gray/tan shingled hip/gable house fills narrow lot; centroid on roof"),
 "2830438110": ("standing", "multi-structure complex (flat dark roof + gray shingled gables) on parcel E half; centroid on open yard W"),
 "3470813000": ("standing", "dark-gray shingled hip/cross-gable house on triangular (diagonal-street) parcel; centroid on roof"),
 "3251435000": ("conflict", "open dirt/grass lot; two derelict outbuildings at SW corner (one flat roof with large hole, one dark roof partially collapsed); no full-size dwelling; records show $71,500 improvements"),
 "2081109000": ("standing", "gray-shingled hip-roof house at parcel S portion; centroid on yard N of structure"),
}

def fmt_addr(a):
    a = a.replace("/", "-")
    a = re.sub(r"\bAV\b", "Ave", a); a = re.sub(r"\bBL\b", "Blvd", a); a = re.sub(r"\bST\b", "St", a)
    a = a.replace("MC KINLEY", "McKinley")
    parts = []
    for w in a.split():
        if re.fullmatch(r"\d+(TH|ST|ND|RD)", w): w = w[:-2].lower() + w[-2:].lower()
        elif re.fullmatch(r"\d+", w): pass
        elif w.upper() in ("N","S","E","W"): w = w.upper()
        elif w.upper() in ("AVE","BLVD","ST"): pass
        else: w = w.capitalize()
        parts.append(w)
    a = " ".join(parts)
    a = re.sub(r"(\d)(St|Nd|Rd|Th)(?=[ ,]|$)", lambda m: m.group(1)+m.group(2).lower(), a)
    a = a.replace("45Th","45th").replace("23Rd","23rd").replace("12Th","12th").replace("36Th","36th").replace("21St","21st").replace("11Th","11th")
    return a

rows = list(csv.reader(open(CSV, encoding="utf-8-sig")))
header = rows[0]
existing_parcels = {m.group(1) for r in rows for cell in r for m in [re.search(r"Parcel (\d{10})", cell or "")] if m}

new = []
for p in ORDER:
    assert p not in existing_parcels, f"dup parcel {p}"
    e = EN[p]; reg = e["registry"]
    verdict, desc = VERD[p]
    lat = round(e["lat"], 6); lon = round(e["lon"], 6)
    opened = reg["opened"].split(" ")[0]
    assess = f"${e['assess']:,}"
    addr = fmt_addr(reg["addr"]) + ", Milwaukee, WI " + reg["zip"]
    notes = (f"Parcel {p}; opened {opened}; Tracked by Milwaukee DNS as vacant building; "
             f"assessed {e['assess']:,} (2026 CAMA total); zero demolition permits on account {e['acct']} as of 2027-01-02; "
             f"z21 parcel-overlay aerial 2027-01-02: ")
    if verdict == "standing":
        notes += f"{desc}; standing"
    else:
        notes += f"imagery-vs-records conflict — {desc}; confirm vs city demolition records before status change; SV/field check owed"
    new.append([addr, f"{lat:.6f}", f"{lon:.6f}", "Milwaukee", "WI", reg["zip"], "RESIDENTIAL", "VACANT",
                e["owner"].upper(), assess,
                f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={lat},{lon}",
                "https://data.milwaukee.gov/dataset/accelavacantbuilding", notes, ""])
    print("ADD:", addr)

# write full CSV: BOM + LF (csv.writer with newline='' then CRLF strip)
out = rows + new
import io
buf = io.StringIO()
w = csv.writer(buf, quoting=csv.QUOTE_MINIMAL)
w.writerows(out)
payload = "\ufeff" + buf.getvalue().replace("\r\n", "\n")
open(CSV, "wb").write(payload.encode("utf-8"))
print("rows now:", len(out) - 1)
