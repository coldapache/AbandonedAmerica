#!/usr/bin/env python3
"""Shift #22 batch 10 step 3: z21 parcel-polygon-overlay aerials (corrected px() +SPAN) + labeled 2x2 montages."""
import io, json, math, os, sys, time, urllib.request, urllib.parse
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "b10_overlay")
os.makedirs(OUT, exist_ok=True)
EN = json.load(open(os.path.join(HERE, "mk_enrich_10.json")))
L58 = "https://services2.arcgis.com/s1wgJQKbKJihhhaT/arcgis/rest/services/Milwaukee_County_Parcels_Property_Information_view/FeatureServer/58/query"
Z, SPAN, HALF = 21, 3, 640

def http(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.read()
        except Exception as e:
            print(f"retry {i+1} {url[-40:]}: {e}", file=sys.stderr); time.sleep(3)
    return None

def geo(parcel):
    q = {"where": f"TAXKEY='{parcel}'", "outFields": "OBJECTID", "outSR": "4326",
         "returnGeometry": "true", "f": "json"}
    raw = http(L58 + "?" + urllib.parse.urlencode(q))
    d = json.loads(raw)
    fs = d.get("features") or []
    return fs[0]["geometry"]["rings"][0] if fs else None

def lonlat_px(lat, lon, x0, y0, n):
    # mandatory (lon+180)/360 scaling; px in mosaic = tile_px + SPAN*256
    fx = ((lon + 180) / 360 * n - x0) * 256 + SPAN * 256
    lr = math.radians(lat)
    fy = ((1 - math.log(math.tan(lr) + 1 / math.cos(lr)) / math.pi) / 2 * n - y0) * 256 + SPAN * 256
    return fx, fy

for parcel, e in EN.items():
    lat, lon = e["lat"], e["lon"]
    n = 2 ** Z
    x0 = int((lon + 180) / 360 * n); lr = math.radians(lat)
    y0 = int((1 - math.log(math.tan(lr) + 1 / math.cos(lr)) / math.pi) / 2 * n)
    size = 256 * (2 * SPAN + 1)
    canvas = Image.new("RGB", (size, size), (128, 128, 128))
    fails = 0
    for dx in range(-SPAN, SPAN + 1):
        for dy in range(-SPAN, SPAN + 1):
            raw = http(f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{Z}/{y0+dy}/{x0+dx}")
            if raw:
                canvas.paste(Image.open(io.BytesIO(raw)).convert("RGB"), ((dx+SPAN)*256, (dy+SPAN)*256))
            else:
                fails += 1
    ring = geo(parcel)
    draw = ImageDraw.Draw(canvas)
    if ring:
        pts = [lonlat_px(lat_y, lon_x, x0, y0, n) for lon_x, lat_y in ring]
        draw.line(pts + pts[:1], fill=(0, 255, 255), width=6)
    cx, cy = lonlat_px(lat, lon, x0, y0, n)
    r = 22
    draw.ellipse([cx-r, cy-r, cx+r, cy+r], outline=(255, 0, 0), width=5)
    draw.line([cx-r-10, cy, cx+r+10, cy], fill=(255, 0, 0), width=4)
    draw.line([cx, cy-r-10, cx, cy+r+10], fill=(255, 0, 0), width=4)
    addr = e["registry"]["addr"]
    font = ImageFont.load_default()
    tag = f"{parcel} {addr}"
    draw.rectangle([5, 5, 5 + 7*len(tag) + 10, 25], fill=(0, 0, 0))
    draw.text((10, 8), tag, fill=(255, 255, 0), font=font)
    # crop ±HALF around crosshair
    x1 = max(0, int(cx) - HALF); x2 = min(size, int(cx) + HALF)
    y1 = max(0, int(cy) - HALF); y2 = min(size, int(cy) + HALF)
    crop = canvas.crop((x1, y1, x2, y2))
    crop.save(os.path.join(OUT, f"{parcel}.png"))
    print(parcel, "tiles_fail:", fails, "crosshair", int(cx), int(cy), "size", crop.size, flush=True)

# 2x2 labeled montages
keys = list(EN.keys())
mfont = ImageFont.load_default()
for mi in range(0, len(keys), 4):
    grp = keys[mi:mi+4]
    tiles = [Image.open(os.path.join(OUT, f"{k}.png")) for k in grp]
    W = max(t.width for t in tiles); H = max(t.height for t in tiles)
    M = Image.new("RGB", (W*2, H*2), (0, 0, 0))
    for i, (k, t) in enumerate(zip(grp, tiles)):
        M.paste(t, ((i%2)*W, (i//2)*H))
    M.save(os.path.join(OUT, f"montage_{mi//4+1}.png"))
print("montages:", (len(keys)+3)//4)
