#!/usr/bin/env python3
"""Build aerial imagery mosaics from Esri World Imagery for property records.

Usage: python3 tools/aerial.py <address_substring> [zoom]   # single record
       python3 tools/aerial.py --batch <city> <state> <limit> [zoom]

Writes JPEG mosaics to ../aerials/<slug>.jpg (3x3 tiles stitched).
No API key required.
"""
import csv, io, math, os, re, sys, urllib.request
from PIL import Image

HERE = os.path.dirname(__file__)
CSV_PATH = os.path.join(HERE, "..", "Abandoned America - Abandoned or Unused Properties.csv")
OUT_DIR = os.path.join(HERE, "..", "aerials")

def deg2tile(lat, lon, z):
    n = 2**z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.log(math.tan(math.radians(lat)) + 1/math.cos(math.radians(lat))) / math.pi) / 2 * n)
    return x, y

def tile(lat, lon, z):
    x, y = deg2tile(lat, lon, z)
    return x, y

def mosaic(lat, lon, z=19, span=1):
    x0, y0 = tile(lat, lon, z)
    size = 256 * (2*span + 1)
    canvas = Image.new("RGB", (size, size))
    for dx in range(-span, span+1):
        for dy in range(-span, span+1):
            url = (f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/"
                   f"MapServer/tile/{z}/{y0+dy}/{x0+dx}")
            try:
                with urllib.request.urlopen(url, timeout=15) as r:
                    img = Image.open(io.BytesIO(r.read()))
                canvas.paste(img.convert("RGB"), ((dx+span)*256, (dy+span)*256))
            except Exception as e:
                print(f"tile fail {y0+dy}/{x0+dx}: {e}", file=sys.stderr)
    # crop so the target point is centered
    fx = ((lon + 180) / 360 * 2**z - x0) * 256
    lat_rad = math.radians(lat)
    fy = ((1 - math.log(math.tan(lat_rad) + 1/math.cos(lat_rad)) / math.pi) / 2 * 2**z - y0) * 256
    cx, cy = span*256 + fx, span*256 + fy
    half = 256  # 512x512 centered crop
    left = max(0, min(size - 2*half, cx - half))
    top  = max(0, min(size - 2*half, cy - half))
    return canvas.crop((left, top, left + 2*half, top + 2*half))

def slug(addr):
    return re.sub(r"[^a-z0-9]+", "-", addr.lower()).strip("-")[:60]

def records(match, city=None, state=None, limit=None):
    rows = list(csv.DictReader(open(CSV_PATH, encoding="utf-8-sig")))
    out = []
    for r in rows:
        if city and r["city"].strip().lower() != city.lower(): continue
        if state and r["state"].strip().upper() != state.upper(): continue
        if match and match.lower() not in r["address"].lower(): continue
        out.append(r)
        if limit and len(out) >= limit: break
    return out

if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    a = sys.argv[1:]
    if a and a[0] == "--batch":
        city, state, limit, zoom = a[1], a[2], int(a[3]), int(a[4]) if len(a) > 4 else 19
        recs = records(None, city, state, limit)
    else:
        recs = records(a[0], limit=1)
        zoom = int(a[1]) if len(a) > 1 else 19
    for r in recs:
        img = mosaic(float(r["lat"]), float(r["lon"]), zoom)
        p = os.path.join(OUT_DIR, slug(r["address"]) + ".jpg")
        img.save(p, quality=90)
        print(p)
