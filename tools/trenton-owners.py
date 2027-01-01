#!/usr/bin/env python3
"""Fill owner (+ assessment cross-check) for Trenton NJ rows from Mercer County
MOD-IV parcel records exposed on the Trenton City MapServer (layer 4 "House
Address", joined parcel + M4 tax-list attributes — includes M4_Owner).

Endpoint: https://ags.civilsolutions.biz/server/rest/services/myiDV/Trenton/MapServer/4
Match: Parcel_HNUM == house number AND Parcel_HADD == normalized street.

Usage:
  python3 tools/trenton-owners.py            # dry run, prints matches/misses
  python3 tools/trenton-owners.py --apply    # writes owner into CSV
"""
import csv, json, re, sys, time, urllib.request, urllib.parse

CSV_PATH = "Abandoned America - Abandoned or Unused Properties.csv"
L4 = "https://ags.civilsolutions.biz/server/rest/services/myiDV/Trenton/MapServer/4"
FIELDS = ("Parcel_HNUM,Parcel_HADD,Parcel_PAMS_PIN,M4_Owner,M4_NetTaxVal,"
          "M4_ParcelAddress,M4_Street,M4_CityState,M4_Zip,M4_YearConst,"
          "M4_BldgDesc,M4_PropertyClass,M4_TaxDelCode,M4_UniqueID")

# MOD-IV stores abbreviated street types; normalize full words TO the short form.
TYPE_MAP = {
    "AVENUE": "AVE", "STREET": "ST", "ROAD": "RD", "DRIVE": "DR", "LANE": "LN",
    "BOULEVARD": "BLVD", "PLACE": "PL", "COURT": "CT", "TERRACE": "TER",
    "PARKWAY": "PKWY", "ALLEY": "ALY", "PIKE": "PIKE", "CIRCLE": "CIR",
    "HIGHWAY": "HWY", "SQUARE": "SQ", "EXPRESSWAY": "EXPY", "TRAIL": "TRL",
    "GLEN": "GLN", "GROVE": "GRV", "PLAZA": "PLZ",
}

def norm_street(st):
    st = st.upper().strip()
    st = re.sub(r"[.,]", " ", st)
    st = re.sub(r"\s+", " ", st).strip()
    # letter suffix on house number side handled separately; here strip unit after '#' etc.
    toks = st.split()
    if toks:
        last = toks[-1]
        if last in TYPE_MAP:
            toks[-1] = TYPE_MAP[last]
        st = " ".join(toks)
    return st

def parse_addr(addr):
    """'10 Hampton Ave, Trenton, NJ 08609' -> ('10', 'HAMPTON AVENUE')"""
    first = addr.split(",")[0].strip()
    m = re.match(r"^(\d+)([A-Z])?\s+(.*)$", first.upper())
    if not m:
        return None, None
    num, suffix, rest = m.groups()
    # keep letter suffix attached like MOD-IV usually stores (e.g. '10A')? store both
    num_full = num + (suffix if suffix else "")
    return num_full, norm_street(rest)

def query(where, n=100):
    p = {"where": where, "outFields": FIELDS, "f": "json",
         "returnGeometry": "false", "resultRecordCount": n}
    url = L4 + "/query?" + urllib.parse.urlencode(p)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                d = json.load(r)
            if "error" in d:
                raise RuntimeError(d["error"]["message"])
            return d.get("features", [])
        except Exception as e:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))

def main():
    apply = "--apply" in sys.argv
    rows = list(csv.DictReader(open(CSV_PATH, encoding="utf-8-sig")))
    idx = [i for i, r in enumerate(rows)
           if r["city"].strip().lower() == "trenton" and r["state"] == "NJ"
           and not r["owner"].strip()]
    print(f"{len(idx)} Trenton NJ rows missing owner")

    # group by (num, street) to avoid duplicate queries
    updates = {}   # row index -> (owner, netval, pin)
    misses = []
    cache = {}
    for k, i in enumerate(idx):
        num, street = parse_addr(rows[i]["address"])
        if not num:
            misses.append((i, rows[i]["address"], "unparsed"))
            continue
        key = (num, street)
        if key not in cache:
            where = f"UPPER(Parcel_HADD)='{street.replace(chr(39), chr(39)*2)}' AND Parcel_HNUM='{num}'"
            feats = query(where)
            if not feats:  # try with/without letter suffix separated
                m2 = re.match(r"^(\d+)([A-Z])$", num)
                if m2:
                    where = (f"UPPER(Parcel_HADD)='{street.replace(chr(39), chr(39)*2)}' "
                             f"AND (Parcel_HNUM='{m2.group(1)}{m2.group(2)}' OR Parcel_HNUM='{m2.group(1)}')")
                    feats = query(where)
            cache[key] = feats
            time.sleep(0.6)
        feats = cache[key]
        if not feats:
            misses.append((i, rows[i]["address"], "no parcel match"))
            continue
        # prefer lead lot (no Addlots2 / RecordLeadLot blank); take first with owner
        rec = None
        for f in feats:
            a = f["attributes"]
            if a.get("M4_Owner"):
                rec = a
                break
        if rec is None:
            rec = feats[0]["attributes"]
        owner = (rec.get("M4_Owner") or "").strip()
        if not owner:
            misses.append((i, rows[i]["address"], "empty owner in records"))
            continue
        netval = rec.get("M4_NetTaxVal") or ""
        try:
            netval = int(netval)
        except ValueError:
            netval = None
        updates[i] = (owner, netval, rec.get("Parcel_PAMS_PIN") or rec.get("M4_UniqueID"))

    print(f"matched: {len(updates)}  missed: {len(misses)}")
    for i, addr, why in misses:
        print("MISS", addr, "|", why)
    # assessment cross-check report
    mism = 0
    for i, (owner, netval, pin) in updates.items():
        cur = rows[i]["assessment"].strip()
        if netval and cur:
            cur_n = int(re.sub(r"[^\d]", "", cur) or 0)
            if abs(cur_n - netval) > 1:
                mism += 1
                print(f"ASSESS DIFF {rows[i]['address']}: csv={cur_n} county={netval}")
    print("assessment mismatches vs county:", mism)

    if apply:
        n_assess = 0
        for i, (owner, netval, pin) in updates.items():
            rows[i]["owner"] = owner.upper()
            if netval and rows[i]["assessment"].strip():
                cur_n = int(re.sub(r"[^\d]", "", rows[i]["assessment"]) or 0)
                if abs(cur_n - netval) > 1:
                    rows[i]["assessment"] = f"${netval:,}"
                    n_assess += 1
        hdr = list(rows[0].keys())
        with open(CSV_PATH, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=hdr)
            w.writeheader()
            w.writerows(rows)
        print(f"APPLIED: {len(updates)} owners, {n_assess} assessments refreshed to county MOD-IV values")

if __name__ == "__main__":
    main()
