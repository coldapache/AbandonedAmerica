#!/usr/bin/env python3
"""Shift #13 step 3: aerial z21 with county parcel polygon overlay for flagged rows."""
import csv, io, json, math, os, sys, urllib.request, urllib.parse
from PIL import Image, ImageDraw

CSV = os.path.join(os.path.dirname(__file__), "..", "Abandoned America - Abandoned or Unused Properties.csv")
OUT = os.path.join(os.path.dirname(__file__), "gt13", "ov")
os.makedirs(OUT, exist_ok=True)
L58 = "https://services2.arcgis.com/s1wgJQKbKJihhhaT/arcgis/rest/services/Milwaukee_County_Parcels_Property_Information_view/FeatureServer/58/query"

rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
import re
tg = ["4554-A N 49th","3252 N 35th","7124 W Cody","2916 W Michigan","2417/2419 N 25th",
      "6312 W Leon","4441 N 53rd","4716 N 36th","3204 N 14th","5076 N 24th Pl",
      "4272 N 48th","3760 N 28th","3232/3234 N 6th","2974 N 14th","1626 N 24th Pl"]
sel = [r for r in rows if r["state"]=="WI" and any(t in r["address"] for t in tg)]
def parcel_of(r):
    m = re.search(r"Parcel (\d+)", r["notes"] or "")
    return m.group(1) if m else None

# find parcel id field
meta = json.load(urllib.request.urlopen(L58.replace("/query","") + "?f=json", timeout=30))
pfields = [f["name"] for f in meta["fields"] if "PARCEL" in f["name"].upper()]
print("parcel fields:", pfields)
PF = "PARCEL_KEY"

def fetch_geom(pnum):
    p = {"where": f"{PF} = '{pnum}'", "outFields": PF, "f": "json", "returnGeometry": "true", "outSR": "4326"}
    d = json.load(urllib.request.urlopen(L58 + "?" + urllib.parse.urlencode(p), timeout=30))
    if d.get("error"): print("ERR", d["error"].get("message","")[:100]); return None
    fs = d.get("features", [])
    return fs[0]["geometry"] if fs else None

def mosaic(lat, lon, z, span):
    n = 2**z
    x0 = int((lon + 180) / 360 * n)
    lr = math.radians(lat)
    y0 = int((1 - math.log(math.tan(lr) + 1/math.cos(lr)) / math.pi) / 2 * n)
    size = 256 * (2*span + 1)
    canvas = Image.new("RGB", (size, size), (128,128,128))
    for dx in range(-span, span+1):
        for dy in range(-span, span+1):
            url = (f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/"
                   f"MapServer/tile/{z}/{y0+dy}/{x0+dx}")
            try:
                with urllib.request.urlopen(url, timeout=15) as r:
                    canvas.paste(Image.open(io.BytesIO(r.read())).convert("RGB"),
                                 ((dx+span)*256, (dy+span)*256))
            except Exception as e:
                print("tile fail", e, file=sys.stderr)
    fx = ((lon + 180) / 360 * n - x0) * 256
    lr = math.radians(lat)
    fy = ((1 - math.log(math.tan(lr) + 1/math.cos(lr)) / math.pi) / 2 * n - y0) * 256
    return canvas, span*256 + fx, span*256 + fy, n, x0, y0

def px(lon, lat, n, x0, y0):
    fx = (lon + 180) / 360 * n - x0
    lr = math.radians(lat)
    fy = (1 - math.log(math.tan(lr) + 1/math.cos(lr)) / math.pi) / 2 * n - y0
    return fx*256, fy*256

import time
out=[]
for i, r in enumerate(sel):
    pn = parcel_of(r)
    if not pn: print("no parcel id", r["address"]); continue
    g = fetch_geom(pn); time.sleep(1.2)
    lat, lon = float(r["lat"]), float(r["lon"])
    img, cx, cy, n, x0, y0 = mosaic(lat, lon, 21, 2)
    d = ImageDraw.Draw(img)
    if g:
        for ring in (g["rings"] if "rings" in g else [g.get("paths",[[]])[0]]):
            pts = [px(lo, la, n, x0, y0) for lo, la in ring]
            d.line(pts + [pts[0]], fill=(0,255,255), width=3)
        d.text((cx+18, cy-34), f"parcel {pn}", fill=(0,255,255), stroke_width=2, stroke_fill=(0,0,0))
    else:
        d.text((cx+18, cy-34), "GEOM MISS", fill=(255,0,0))
    half=384
    left=max(0,min(img.width-2*half, cx-half)); top=max(0,min(img.height-2*half, cy-half))
    img=img.crop((left,top,left+2*half,top+2*half))
    ncx,ncy=cx-left,cy-top
    d=ImageDraw.Draw(img)
    d.ellipse([ncx-14,ncy-14,ncx+14,ncy+14], outline=(255,255,255), width=3)
    d.line([ncx-22,ncy,ncx+22,ncy], fill=(255,0,0), width=3)
    d.line([ncx,ncy-22,ncx,ncy+22], fill=(255,0,0), width=3)
    d.text((8,8), f"OV{i:02d} {r['address'][:36]}", fill=(255,255,0), stroke_width=2, stroke_fill=(0,0,0))
    img=img.resize((480,480))
    p=os.path.join(OUT,f"ov{i:02d}.jpg"); img.save(p, quality=78); out.append((p,r["address"],pn))
    print(p, r["address"], pn)
