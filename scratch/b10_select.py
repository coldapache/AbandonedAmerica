#!/usr/bin/env python3
"""Shift #22 batch 10 step 1: resolve accelavacantbuilding resource, download, dedupe vs CSV, pick next 16."""
import csv, json, re, os, urllib.request, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(HERE, "..", "Abandoned America - Abandoned or Unused Properties.csv")
OUT = os.path.join(HERE, "b10_batch.json")

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()

# 1. resolve resource UUID via package_search (package_show 409s per shift #21)
q = urllib.parse.quote("accelavacantbuilding")
res = json.loads(get(f"https://data.milwaukee.gov/api/3/action/package_search?q={q}&rows=5"))
pkg = None
for p in res["result"]["results"]:
    for rr in p["resources"]:
        if "vacant" in (rr.get("name") or "").lower() or "vacant" in (rr.get("url") or "").lower():
            pkg = p; resource = rr; break
    if pkg: break
print("package:", pkg["name"], "| resource:", resource["id"], resource.get("format"))

data = open(os.path.join(HERE,"b10_registry.csv"), encoding="utf-8-sig").read().replace("\r\n","\n").replace("\r","\n")
reg = list(csv.DictReader(__import__("io").StringIO(data)))
print("registry rows:", len(reg))

# 2. existing Milwaukee keys from CSV: parcel tokens + normalized addresses
rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
mil = [r for r in rows if (r["state"] or "").strip().upper() == "WI"]
def norm_addr(a):
    a = (a or "").lower()
    a = re.sub(r"[.,]", " ", a)
    a = re.sub(r"\bst\b|street", " st ", a); a = re.sub(r"\bave\b|\bav\b|avenue", " ave ", a)
    a = re.sub(r"\bn\b|\bs\b|\be\b|\bw\b", lambda m: " "+m.group(0)+" ", a)
    return re.sub(r"\s+", " ", a).strip()
seen_parcel = set()
seen_addr = set()
for r in mil:
    for tok in re.findall(r"Parcel\s+([0-9A-Z\-]+)", r["notes"] or "", re.I):
        seen_parcel.add(tok.upper().replace("-", ""))
    seen_addr.add(norm_addr(r["address"]))
    # also split '2977/2979 ST' style entries
    m = re.match(r"(\d+)[- ](\d+)\s+(.*)", r["address"])
    if m:
        seen_addr.add(norm_addr(m.group(1)+" "+m.group(3)))
        seen_addr.add(norm_addr(m.group(2)+" "+m.group(3)))

def reg_addr(r):
    return (r.get("ADDRFULLLINE") or "").strip()

# 3. filter LU 88xx with nonzero VALUEIMPROVED, exclude vacant-lot LU 8880, dedupe
cands = []
for r in reg:
    lu = (r.get("LANDUSE") or "").strip()
    if not lu.startswith("88") or lu == "8880": continue
    try: vi = float(r.get("VALUEIMPROVED") or 0)
    except: vi = 0
    if vi <= 0: continue
    p = (r.get("PARCELNBR") or "").strip().upper().replace("-", "")
    if not p or p in seen_parcel: continue
    ra = norm_addr(reg_addr(r))
    if ra in seen_addr: continue
    cands.append(r)
print("unseen LU-88xx candidates:", len(cands))

# sort by DATEOPENED ascending (same cursor convention as prior batches)
cands.sort(key=lambda r: (r.get("DATEOPENED") or "9999", r.get("PARCELNBR") or ""))
batch = cands[:16]
for r in batch:
    print(r["PARCELNBR"], "|", reg_addr(r), "|", r.get("DATEOPENED"), "| LU", r.get("LANDUSE"),
          "| VI $", r.get("VALUEIMPROVED"), "| zip", r.get("ZipCode"))
json.dump(batch, open(OUT, "w"), indent=1)
print("wrote", OUT)
