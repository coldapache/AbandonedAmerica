#!/usr/bin/env python3
"""Shift #22 batch 10 step 2: enrich 16 parcels — layer-58 owner+geometry (corrected origin-translated
shoelace centroid + ray-cast PIP gate), CAMA assessment via SearchParcel, permit scan DEMO/CONDEMN.
Safe incremental output: build dict fully, write tmp + os.replace at end (no mid-run truncation)."""
import csv, io, json, os, re, sys, time, urllib.request, urllib.parse
from urllib.parse import urlencode

HERE = os.path.dirname(os.path.abspath(__file__))
BATCH = json.load(open(os.path.join(HERE, "b10_batch.json")))
OUT = os.path.join(HERE, "mk_enrich_10.json")
L58 = "https://services2.arcgis.com/s1wgJQKbKJihhhaT/arcgis/rest/services/Milwaukee_County_Parcels_Property_Information_view/FeatureServer/58/query"
ASSESS = "https://assessments.milwaukee.gov"

def http(url, data=None, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url,
                data=urlencode(data).encode() if data else None,
                headers={"User-Agent": "Mozilla/5.0"})
            if data: req.add_header("Content-Type", "application/x-www-form-urlencoded")
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.read()
        except Exception as e:
            print(f"retry {i+1} {url[:80]}: {e}", file=sys.stderr)
            time.sleep(4)
    return None

def ring_centroid(ring):
    # origin-translated shoelace (shift #20 fix)
    ox, oy = ring[0][0], ring[0][1]
    A = cx = cy = 0.0
    n = len(ring)
    for i in range(n - 1):
        x1, y1 = ring[i][0]-ox, ring[i][1]-oy
        x2, y2 = ring[i+1][0]-ox, ring[i+1][1]-oy
        cr = x1*y2 - x2*y1
        A += cr; cx += (x1+x2)*cr; cy += (y1+y2)*cr
    A *= 0.5
    if abs(A) < 1e-14: return None
    return (ox + cx/(6*A), oy + cy/(6*A))

def point_in_poly(pt, ring):
    x, y = pt
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]; xj, yj = ring[j]
        if ((yi > y) != (yj > y)) and (x < (xj-xi)*(y-yi)/(yj-yi+1e-30)+xi):
            inside = not inside
        j = i
    return inside

def outer_ring(geom):
    rings = geom.get("rings") or []
    return rings[0] if rings else None

def get_layer58(parcel):
    q = {"where": f"TAXKEY='{parcel}'", "outFields": "OWNERNAME1,ADDRESS,PAR_ZIP",
         "outSR": "4326", "returnGeometry": "true", "f": "json"}
    raw = http(L58 + "?" + urlencode(q))
    if not raw: return None
    d = json.loads(raw)
    if "error" in d: print("L58 err", d["error"].get("message")[:60], file=sys.stderr); return None
    fs = d.get("features") or []
    return fs[0] if fs else None

def cama_account(parcel):
    body = {"SearchSubmitted": "Y", "SearchParcel": parcel}
    html = http(ASSESS + "/SearchResults.asp", data=body)
    if not html: return None
    m = re.search(rb"Summary\.asp\?AccountNumber=(\d+)", html)
    return m.group(1).decode() if m else None

def cama_assessment(acct):
    html = http(f"{ASSESS}/g_previous.asp?AccountNumber={acct}&Card=1")
    if not html: return None
    txt = html.decode("utf-8", "ignore")
    # latest-year row's last $ column; Code column is non-numeric mixed-case
    best = None
    for row in re.finditer(r"<tr>(?:(?!</tr>).)*?</tr>", txt, re.S):
        r = row.group(0)
        yrs = re.findall(r"20\d\d", r)
        if not yrs: continue
        dollars = re.findall(r"\$([\d,]+)", re.sub(r"<[^>]+>", "|", r))
        if not dollars: continue
        yr = max(int(y) for y in yrs)
        val = int(dollars[-1].replace(",", ""))
        best = (yr, val) if (best is None or yr > best[0]) else best
    return best

def permits_demo(acct):
    html = http(f"{ASSESS}/g_permits.asp?AccountNumber={acct}&Card=1")
    if not html: return None
    txt = html.decode("utf-8", "ignore").upper()
    return bool(re.search(r"DEMOL|CONDEMN", txt))

out = {}
for i, r in enumerate(BATCH):
    p = r["PARCELNBR"]
    e = {"registry": {"addr": r["ADDRFULLLINE"], "lu": r["LANDUSE"], "vi": r["VALUEIMPROVED"],
                      "zip": r["ZipCode"], "opened": r["DATEOPENED"]}}
    f = get_layer58(p)
    if f:
        a = f["attributes"]
        e["owner"] = (a.get("OWNERNAME1") or "").strip()
        e["l58_addr"] = (a.get("ADDRESS") or "").strip()
        ring = outer_ring(f.get("geometry", {}))
        if ring:
            c = ring_centroid(ring)
            e["pip"] = bool(c) and point_in_poly(c, ring)
            if c:
                lon, lat = c  # ring order (x,y) = (lon,lat); range-guard both orders
                if not (24 <= lat <= 49.5 and -125 <= lon <= -66.5):
                    lat, lon = lon, lat
                    e["coord_swap_corrected"] = True
                if 24 <= lat <= 49.5 and -125 <= lon <= -66.5:
                    e["lat"], e["lon"] = lat, lon
                else:
                    e["lat"] = e["lon"] = None
    else:
        e["owner"] = ""; e["pip"] = False
    acct = cama_account(p)
    e["acct"] = acct
    if acct:
        ba = cama_assessment(acct)
        if ba: e["assess_year"], e["assess"] = ba
        dm = permits_demo(acct)
        e["demo_permit"] = dm
    time.sleep(1)
    out[p] = e
    # safe incremental write: build payload, tmp + os.replace
    payload = json.dumps(out, indent=1)
    open(OUT + ".tmp", "w").write(payload); os.replace(OUT + ".tmp", OUT)
    print(f"{i+1}/16 {p} | owner={e.get('owner','')[:28]!r} pip={e.get('pip')} "
          f"lat={e.get('lat')} lon={e.get('lon')} assess={e.get('assess')} demo={e.get('demo_permit')}", flush=True)

bad = [p for p, e in out.items() if not e.get("pip") or e.get("lat") is None or e.get("demo_permit")]
print("DONE. PIP/coord/demo issues:", bad)
