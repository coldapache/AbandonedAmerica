#!/usr/bin/env python3
"""Shift #13 step 2: z21 parcel close-ups for centroid-CLEARANCE/UNCLEAR rows."""
import csv, io, math, os, sys, urllib.request
from PIL import Image, ImageDraw, ImageFont

CSV = os.path.join(os.path.dirname(__file__), "..", "Abandoned America - Abandoned or Unused Properties.csv")
OUT = os.path.join(os.path.dirname(__file__), "gt13", "close")
os.makedirs(OUT, exist_ok=True)
import re
def slug(a): return re.sub(r"[^a-z0-9]+","-",a.lower()).strip("-")[:50]

TARGETS = ["4554-A N 49th","3252 N 35th","7124 W Cody","2916 W Michigan","2417/2419 N 25th",
           "6312 W Leon","4441 N 53rd","4716 N 36th","3204 N 14th","5076 N 24th Pl",
           "4272 N 48th","3760 N 28th","3232/3234 N 6th","2974 N 14th","1626 N 24th Pl"]

rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
sel = [r for r in rows if r["state"]=="WI" and any(t in r["address"] for t in TARGETS)]
assert len(sel)==len(TARGETS), (len(sel), len(TARGETS))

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
                print(f"tile fail {y0+dy}/{x0+dx}: {e}", file=sys.stderr)
    fx = ((lon + 180) / 360 * n - x0) * 256
    lr = math.radians(lat)
    fy = ((1 - math.log(math.tan(lr) + 1/math.cos(lr)) / math.pi) / 2 * n - y0) * 256
    return canvas, span*256 + fx, span*256 + fy

tiles=[]
for i, r in enumerate(sel):
    img, cx, cy = mosaic(float(r["lat"]), float(r["lon"]), 21, 2)  # 1280px, ~2.4m/px z21
    half=384
    left=max(0,min(img.width-2*half, cx-half)); top=max(0,min(img.height-2*half, cy-half))
    img=img.crop((left,top,left+2*half,top+2*half))
    ncx, ncy = cx-left, cy-top
    d = ImageDraw.Draw(img)
    d.ellipse([ncx-16, ncy-16, ncx+16, ncy+16], outline=(255,255,255), width=3)
    d.line([ncx-24, ncy, ncx+24, ncy], fill=(255,0,0), width=3)
    d.line([ncx, ncy-24, ncx, ncy+24], fill=(255,0,0), width=3)
    d.rectangle([ncx-2, ncy-2, ncx+2, ncy+2], fill=(255,255,0))
    d.text((8,8), f"C{i:02d} {r['address'][:36]}", fill=(255,255,0), stroke_width=2, stroke_fill=(0,0,0))
    p = os.path.join(OUT, f"c{i:02d}.jpg"); img.save(p, quality=88); tiles.append(p)
    print(p, r["address"])

import math as _m
f = ImageFont.load_default()
W,H=768,768; HB=30
for m in range(_m.ceil(len(tiles)/4)):
    group = tiles[m*4:m*4+4]
    canvas = Image.new("RGB",(2*(W+4),2*(H+HB+4)),(15,15,15))
    d=ImageDraw.Draw(canvas)
    for j,t in enumerate(group):
        x=(j%2)*(W+4); y=(j//2)*(H+HB+4)
        canvas.paste(Image.open(t),(x+2,y+HB+2))
        d.text((x+6,y+8), os.path.basename(t), fill=(255,255,0), font=f)
    p=os.path.join(OUT,f"cm{m:02d}.jpg"); canvas.save(p, quality=80); print(p)
