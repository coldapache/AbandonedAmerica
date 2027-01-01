#!/usr/bin/env python3
"""Backfill owner + official source for Milwaukee WI rows missing owner.

Source of truth: Milwaukee County Parcel Property Information view
(ArcGIS Online FeatureServer, services2.arcgis.com/s1wgJQKbKJihhhaT).
Queries by HOUSENR + normalized street match; emits a review CSV to
tools/out/milwaukee-owners.json. Apply with --apply (writes CSV in place,
fills owner only when empty; adds Assessment_URL as source when empty).
"""
import csv, json, os, re, sys, time, urllib.request, urllib.parse

CSV_PATH = "Abandoned America - Abandoned or Unused Properties.csv"
LAYER = "https://services2.arcgis.com/s1wgJQKbKJihhhaT/arcgis/rest/services/Milwaukee_County_Parcels_Property_Information_view/FeatureServer/58/query"
OUT = "tools/out/milwaukee-owners.json"

DIRS = {"N","S","E","W","NE","NW","SE","SW"}
TYPE_MAP = {"STREET":"ST","STRT":"ST","AVE":"AVE","AVENUE":"AVE","AV":"AVE","RD":"RD","ROAD":"RD",
            "DR":"DR","DRIVE":"DR","BLVD":"BLVD","BOULEVARD":"BLVD","PKWY":"PKWY","PKY":"PKWY",
            "PARKWAY":"PKWY","PL":"PL","PLACE":"PL","CT":"CT","COURT":"CT","LN":"LN","LANE":"LN",
            "TER":"TER","TERRACE":"TER","HWY":"HWY","HIGHWAY":"HWY","WY":"HWY","ALY":"ALY","ALLEY":"ALY",
            "WAY":"WAY","CIR":"CIR","CIRCLE":"CIR","TRL":"TRL","TRAIL":"TRL","BLDGT":"BLDG",
            "EXPY":"EXPY","FREY":"FREY","SQ":"SQ","ROW":"ROW","PATH":"PATH","RUN":"RUN","GLN":"GLN",
            "PLZ":"PLZ","MALL":"MALL","VIS":"VIS","VISN":"VISN","OVERLOOK":"OVC","OVC":"OVC","PASS":"PASS","BL":"BLVD"}
STOP = {"UNIT","#","APT","STE","SUITE","FL","FLOOR","RM","BLDG","BUILDING","LOT","LOTS","PH","AT"}

def parse_address(addr):
    """Return list of (housnr, dir, street_core). Handles '8460/8470 N 76th St'
    by taking the leading run of numeric tokens as the house-number list."""
    s = addr.split(",")[0].strip().upper()
    s = re.sub(r"[^0-9A-Z ]", " ", s)          # strip punctuation incl. slashes
    toks = s.split()
    housnrs, i = [], 0
    d = None
    while i < len(toks):
        if toks[i].isdigit():
            housnrs.append(int(toks[i])); i += 1
        elif toks[i] in DIRS and i + 1 < len(toks) and toks[i+1] not in DIRS:
            d = toks[i]; i += 1                 # directional inside the number run
        else:
            break
    if not housnrs: return []
    rest = toks[i:]
    # directional may sit before (already consumed) or after last number
    if rest and rest[0] in DIRS:
        d = rest.pop(0)
    # skip letter-suffix units like "5547 -A N 37th St" -> rest starts 'A'
    if len(rest) >= 2 and rest[0] not in DIRS and len(rest[0]) == 1 and rest[1] in DIRS:
        d = rest.pop(1); rest.pop(0)
    while rest and rest[-1] in STOP: rest.pop()
    rest = [t for t in rest if t not in STOP and not t.startswith("(")]
    core = " ".join(rest).strip(" ,")
    return [(n, d, core) for n in housnrs]

def norm_type(t):
    t = t.upper().strip(" .")
    return TYPE_MAP.get(t, t)

def norm_street(core):
    toks = core.upper().replace(".", " ").replace(",", " ").replace("-", " ").split()
    toks = [t for t in toks if t not in STOP and t != "#"]
    if toks and norm_type(toks[-1]) != toks[-1] or (toks and toks[-1] in TYPE_MAP):
        pass
    # last token is the type if it's a known type word
    if toks and toks[-1] in TYPE_MAP or (toks and norm_type(toks[-1]) in TYPE_MAP.values()):
        toks = toks[:-1]
    return " ".join(toks)

def county_match(row_parts, feat):
    a = feat["attributes"]
    if str(a.get("HOUSENR")) != str(row_parts[0]) and str(a.get("HouseNrHi") or "") != str(row_parts[0]):
        return False
    _, rd, core = row_parts
    cd = (a.get("STREETDIR") or "").upper().strip()
    cs = norm_street((a.get("STREETNAME") or "") + " " + (a.get("STREETTYPE") or ""))
    rs = norm_street(core)
    if rd and cd and rd != cd:
        return False
    return rs == cs and rs != ""

def core_name(core):
    """Street core minus trailing type token: 'BROWN DEER RD' -> 'BROWN DEER'."""
    toks = core.upper().replace(".", " ").split()
    toks = [t for t in toks if t not in STOP]
    if toks and (toks[-1] in TYPE_MAP or norm_type(toks[-1]) in TYPE_MAP.values()):
        toks = toks[:-1]
    return " ".join(toks)

def find_parcels(part):
    """Query county layer for a (housnr, dir, core) part, via ADDRESS LIKE."""
    num, d, core = part
    name = core_name(core).replace("'", "''")
    where = (f"UPPER(ADDRESS) LIKE '{num} {d} {name}%'" if d
             else f"UPPER(ADDRESS) LIKE '{num} {name}%'")
    feats = query(where)
    if not feats and d:
        feats = query(f"UPPER(ADDRESS) LIKE '{num} {name}%'")
    if not feats:
        feats = query(f"HOUSENR = {num}", result_count=60)
        feats = [f for f in feats if county_match(part, f)]
    return feats

def query(where, fields="TAXKEY,ADDRESS,HOUSENR,STREETDIR,STREETNAME,STREETTYPE,OWNERNAME1,OWNERNAME2,OWNERNAME3,MUNINAME,PAR_ZIP,Assessment_URL,RECORD_DATE", result_count=15):
    p = {"where": where, "outFields": fields, "f": "json", "resultRecordCount": result_count, "returnGeometry": "false"}
    req = urllib.request.Request(LAYER + "?" + urllib.parse.urlencode(p), headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            return json.load(urllib.request.urlopen(req, timeout=30)).get("features", [])
        except Exception as e:
            if attempt == 2: raise
            time.sleep(2)

def main():
    apply = "--apply" in sys.argv
    rows = list(csv.DictReader(open(CSV_PATH, encoding="utf-8-sig")))
    results, nohit, multi = [], [], []
    for i, r in enumerate(rows):
        if r["state"].strip().upper() != "WI" or not r["city"].strip().lower().startswith("milwaukee"):
            continue
        if (r["owner"] or "").strip():
            continue
        parts = parse_address(r["address"])
        if not parts:
            nohit.append((r["address"], "parse fail")); continue
        best = None
        for part in parts:
            feats = find_parcels(part)
            cand = [f for f in feats if county_match(part, f)]
            if len(cand) == 1:
                best = cand[0]["attributes"]; break
            elif len(cand) > 1:
                # disambiguate by dir/type already matched; take first, flag
                multi.append((r["address"], [c["attributes"]["ADDRESS"] for c in cand]))
                best = cand[0]["attributes"]; break
        if not best:
            nohit.append((r["address"], "no parcel match")); continue
        owner = " ".join(x.strip() for x in [best.get("OWNERNAME1"), best.get("OWNERNAME2"), best.get("OWNERNAME3")] if x and x.strip())
        results.append({"row": i, "address": r["address"], "owner": owner.upper(),
                        "county_address": best["ADDRESS"], "taxkey": best["TAXKEY"],
                        "munimame": best["MUNINAME"], "par_zip": best["PAR_ZIP"],
                        "source": best["Assessment_URL"], "rec_date": best.get("RECORD_DATE")})
        time.sleep(0.15)

    os.makedirs("tools/out", exist_ok=True)
    json.dump({"matched": results, "nohit": nohit, "ambiguous": multi}, open(OUT, "w"), indent=1)
    print(f"matched {len(results)} · nohit {len(nohit)} · ambiguous {len(multi)} -> {OUT}")
    for a, why in nohit: print("NOHIT:", a, "|", why)
    for a, cands in multi: print("MULTI:", a, "|", cands)
    for m in results:
        print("MATCH:", m["address"], "=>", m["owner"], "| county:", m["county_address"], "| zip", m["par_zip"])
        if m["munimame"] and m["munimame"].lower() != "milwaukee":
            print("   NOTE muni:", m["munimame"])

    if apply:
        for m in results:
            r = rows[m["row"]]
            if not (r["owner"] or "").strip():
                r["owner"] = m["owner"]
            if not (r["source"] or "").strip():
                r["source"] = m["source"]
        cols = ["address","lat","lon","city","state","zip","type","status","owner","assessment","link","source","notes","human_confirmed"]
        with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
        print("APPLIED.")

if __name__ == "__main__":
    main()
