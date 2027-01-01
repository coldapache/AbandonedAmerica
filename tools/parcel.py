#!/usr/bin/env python3
"""Official-record lookup for ABNC rows: owner + assessment from county GIS.

Currently wired: Jefferson County, AL (jccgis.jccal.org Parcels MapServer).
Usage: python3 tools/parcel.py <STREET_KEYWORD> [street2 ...] [--city Birmingham]
Prints compact record lines from the official tax parcel layer.
"""
import json, sys, urllib.request, urllib.parse

LAYERS = {
    "AL-Jefferson": "https://jccgis.jccal.org/server/rest/services/Basemap/Parcels/MapServer/0",
}

def query(layer_url, where, limit=60, out_fields=None):
    out_fields = out_fields or "Bldg_Number,Street_Name,Street_Type,Street_Dir,OWNERNAME,AssdValue,PrevParcelTotal,GIS_ACRES,BLDG_IND,ParcelNo,CITY,NbhName,Property_City,ZIP,Remarks,Ownership"
    p = {"where": where, "outFields": out_fields, "f": "json",
         "returnGeometry": "false", "resultRecordCount": limit, "outSR": "4326"}
    with urllib.request.urlopen(layer_url + "/query?" + urllib.parse.urlencode(p), timeout=30) as r:
        return json.load(r).get("features", [])

def main():
    args = [a for a in sys.argv[1:] if a != "--apply"]
    for kw in args:
        if kw.startswith("--"): continue
        where = (f"(UPPER(STREET_Name) LIKE '%{kw.strip().upper().replace(chr(39),chr(39)*2)}%') "
                 f"OR UPPER(ADDR_APR) LIKE '%{kw.strip().upper().replace(chr(39),chr(39)*2)}%')")
        for name, layer in LAYERS.items():
            for f in query(layer, where):
                a = {k: (v.strip() if isinstance(v, str) else v) for k, v in f["attributes"].items()}
                if not a.get("Bldg_Number"): continue
                print(f"{a.get('Bldg_Number')} {a.get('Street_Name')} {a.get('Street_Type')} | "
                      f"{a.get('Property_City')} {a.get('ZIP')} | OWN: {a.get('OWNERNAME')} | "
                      f"ASSD: ${a.get('AssdValue', 0):,.0f} (land+imp prior ${a.get('PrevParcelTotal',0):,.0f}) | "
                      f"{a.get('GIS_ACRES')} ac | bldg:{a.get('BLDG_IND')} | PID {a.get('ParcelNo')} | "
                      f"{a.get('NbhName')} | remarks: {a.get('Remarks','')[:40]}")

if __name__ == "__main__":
    main()
