#!/usr/bin/env python3
"""Shift #13: z20 aerial crosshair + labeled 2x2 montages for the 20 centroid-flagged Milwaukee rows."""
import csv, io, math, os, sys, urllib.request
from PIL import Image, ImageDraw, ImageFont

CSV = os.path.join(os.path.dirname(__file__), "..", "Abandoned America - Abandoned or Unused Properties.csv")
OUT = os.path.join(os.path.dirname(__file__), "gt13")
os.makedirs(OUT, exist_ok=True)

def latlon_px(lat, lon, z, x0, y0):
    n = 2**z
    fx = ((lon + 180) / 360 * n - x0) * 256
    lr = math.radians(lat)
    fy = ((1 - math.log(math.tan(lr) + 1/math.cos(lr)) / math.pi) / 2 * n - y0) * 256
    return fx, fy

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
    fx, fy = latlon_px(lat, lon, z, x0, y0)
    return canvas, span*256 + fx, span*256 + fy

rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
flag = [r for r in rows if r["state"]=="WI" and "confirm" in (r["notes"] or "").lower()
        and "imagery" in (r["notes"] or "").lower()]
print(len(flag), "flagged")
import re
def slug(a): return re.sub(r"[^a-z0-9]+","-",a.lower()).strip("-")[:50]
tiles = []
for i, r in enumerate(flag):
    img, cx, cy = mosaic(float(r["lat"]), float(r["lon"]), 20, 2)
    d = ImageDraw.Draw(img)
    # big crosshair: white ring + red cross
    d.ellipse([cx-28, cy-28, cx+28, cy+28], outline=(255,255,255), width=4)
    d.ellipse([cx-24, cy-24, cx+24, cy+24], outline=(255,0,0), width=3)
    d.line([cx-40, cy, cx+40, cy], fill=(255,0,0), width=4)
    d.line([cx, cy-40, cx, cy+40], fill=(255,0,0), width=4)
    d.rectangle([cx-3, cy-3, cx+3, cy+3], fill=(255,255,0))
    # crop 640x640 centered
    half=320
    left=max(0,min(img.width-2*half, cx-half)); top=max(0,min(img.height-2*half, cy-half))
    img=img.crop((left,top,left+2*half,top+2*half))
    ncr = half-(half-120)  # keep marker inside 640 crop if possible
    d = ImageDraw.Draw(img)
    d.text((10,10), f"GT{i:02d} {r['address'][:38]}", fill=(255,255,0),
           stroke_width=2, stroke_fill=(0,0,0))
    p = os.path.join(OUT, f"gt{i:02d}.jpg"); img.save(p, quality=88)
    tiles.append(p)
    print(p)
# 2x2 montages
lab = [Image.open(t) for t in tiles]
W,H = 640,640; L,H2 = W,H+34
import math as _m
for m in range(_m.ceil(len(lab)/4)):
    group = lab[m*4:m*4+4]
    canvas = Image.new("RGB",(2*L,2*H2),(20,20,20))
    f = ImageFont.load_default()
    for j,im in enumerate(group):
        x=(j%2)*L; y=(j//2)*H2
        canvas.paste(im,(x,y+34))
        ImageDraw.Draw(canvas).text((x+8,y+9), tiles[m*4+j].split("/")[-1], fill=(255,255,0), font=f)
    p=os.path.join(OUT,f"m{m:02d}.jpg"); canvas.save(p, quality=82); print(p)
