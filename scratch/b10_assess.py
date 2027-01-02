#!/usr/bin/env python3
"""Shift #22: re-extract assessments — last numeric cell in latest-year row = Total (header: Year|Code|Building|Yard|Land|Category|Total, no $ prefix)."""
import json, os, re, sys, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "mk_enrich_10.json")
ASSESS = "https://assessments.milwaukee.gov"

def http(url):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.read()
        except Exception as e:
            print(f"retry {i+1}: {e}", file=sys.stderr); time.sleep(4)
    return None

d = json.load(open(OUT))
for p, e in d.items():
    acct = e.get("acct")
    if not acct or e.get("assess"): continue
    html = http(f"{ASSESS}/g_previous.asp?AccountNumber={acct}&Card=1")
    if not html: print(p, "FETCH FAIL"); continue
    txt = html.decode("utf-8", "ignore")
    best = None
    for row in re.finditer(r"<tr[^>]*>.*?</tr>", txt, re.S | re.I):
        r = row.group(0)
        yrs = re.findall(r"\b(20\d\d)\b", r)
        if not yrs: continue
        cells = re.sub(r"<[^>]+>", "|", r)
        nums = re.findall(r"\b\d{1,3}(?:,\d{3})+\b", cells)
        if not nums: continue
        yr = max(int(y) for y in yrs)
        tot = int(nums[-1].replace(",", ""))
        if best is None or yr > best[0]: best = (yr, tot)
    if best:
        e["assess_year"], e["assess"] = best
        print(p, "->", best, flush=True)
    else:
        print(p, "STILL NONE", flush=True)
    time.sleep(1)
payload = json.dumps(d, indent=1)
open(OUT + ".tmp", "w").write(payload); os.replace(OUT + ".tmp", OUT)
print("done")
