# AbandonedAmerica — Goal Tracking

Mission: identify abandoned / decayed / chronically-vacant / non-contributing properties across the US with every valuable detail (location, owner, assessment, sources). Baseline: 2,794 rows.

## Current baseline (gap-audit @ 2027-01-01)
- verified: 89 / 2793
- missing owner: 308 · assessment: 370 · source: 77
- coord collisions (≥2 addresses ~10m): 0
- assessment format violations: 0 · address dups: 0

## Queue (top unverified cities)
Richmond VA 198 · Paterson NJ 190 · St. Louis MO 149 · Reading PA 147 · Washington DC 143 · Milwaukee WI 142 (140 missing owner!) · Kansas City MO 139 · Detroit MI 134 · New Orleans LA 125 · Baltimore MD 122 · Indianapolis IN 122 · Pittsburgh PA 113 (13 missing assess) · Cleveland OH 112 (owner gap closed) · Philadelphia PA 93 · Trenton NJ 89 (5 missing owner)

## Standing cadence
- `abandoned-america-worker` (cron, every 2h): one unit of work per shift → CSV commit + PR → merge → shift log here → hygiene sweep.
- daily-hunt 2am: nationwide scour via tools/hunt-cursor.json. daily-digest 9am: audit + issues refresh.

## Shift log
_(shift #, unit of work, before→after counts, where next shift starts)_

- **Shift chat-1 (2027-01-01 ~13:15)** — coord-collision disambiguation: 65 collision groups → **0** (2,794→2,793 rows). Merged true dup (9457 Skaggston School Rd Knoxville/Mascot pair → one row, sources folded). 48 rows moved to real Nominatim geocodes (`tools/resolve-coords.py`, cache in tools/geocache.json); ~205 remaining block-snap rows interpolated along block bearing with `coords interpolated ... confirm position in imagery` notes — **these need imagery verification when SV batches hit those cities**. Next shift: SV batch Richmond/Paterson (interpolated coords there are now distinguishable) or Trenton NJ owner gap-fill (89).

- **Shift #1 (2027-01-01 12:32)** — Milwaukee WI owner backfill via county parcel API. New tool `tools/milwaukee-owners.py` (Milwaukee County Property Information FeatureServer on ArcGIS Online, `services2.arcgis.com/s1wgJQKbKJihhhaT/.../Milwaukee_County_Parcels_Property_Information_view/FeatureServer/58`; matched by HOUSENR + normalized street via ADDRESS LIKE). 140/140 owner-empty rows filled from official records (owners kept as county stores them, incl. truncated 30-char names). Sources already present, so only `owner` changed. Missing owner: 556 → 416. Verified count unchanged (89). First commit also tracks GOALS.md + refreshed gap-report.json.
  **Next shift:** either (b) SV verification batch — Richmond VA (198 unverified) or Paterson NJ (190, but note SV coverage gaps → aerial fallback caveat) — or (c) next owner gap-fill: Trenton NJ (89 missing owner; check Mercer County assessment search) or Cleveland OH (23; Cuyahoga County GIS). Milwaukee rows are now a good cluster-hunt seed set later (41st/Teutonia corridor, Mill Rd corridor).

- **Shift #2 (2027-01-01 13:20–14:10)** — Trenton NJ owner gap-fill via Mercer County MOD-IV. New tool `tools/trenton-owners.py` (Trenton City MapServer layer 4 on ags.civilsolutions.biz — layer 26 county-wide has owners redacted per Daniel's Law; layer 4 carries `M4_Owner`/`M4_NetTaxVal`). 82/89 matched by Parcel_HNUM+Parcel_HADD (abbrev street types — MOD-IV uses 'HAMPTON AVE' not 'AVENUE'); 12/14 Fountain Ave are one combined county parcel (CITY OF TRENTON) filled manually. 15 stale CSV assessments refreshed to current county NetTaxVal (Trenton revaluated). 5 rows notes-flagged `no parcel match in Mercer MOD-IV` (incl. 2-10 Asbury Pl range addr, Middle Rose St street absent). Also fixed `tools/validate-csv.py` crash (`warn` defaultdict called as function — it had been silently dying on first zip warning). Missing owner: 415 → **331**. PR #928 squash-merged. (Note: a mid-shift CSV corruption from passing dicts to csv.writer was caught by field-level diff audit and recovered from HEAD — always audit field diffs before commit.)
  **Next shift:** Cleveland OH owner gap-fill (23 missing; Cuyahoga County GIS) or SV verification batch Richmond VA (198 unverified; interpolated coords now distinguishable per chat-1) / Paterson NJ (190, aerial-fallback caveat). Trenton's 5 flagged rows + 15 assessment refreshes are SV-batch candidates.

- **Shift #3 (2027-01-01 14:12–14:20)** — Cleveland OH owner gap-fill via Cuyahoga County open data. New tool `tools/cuyahoga-owners.py` (public `CCFO/Parcel_Fabric_Taxparcels` FeatureServer on gis.cuyahogacounty.gov — the Open_Data_Parcels MapServer and MyPlace layers are token-gated, but this FeatureServer is open; keyed on the 8-digit Parcel PIN already in each row's notes). 23/23 matched, tax yr 2026, incl. second_owner folding and 4 blank assessments filled from `tax_assessed_total`. Field-diff audit: exactly 23 owner + 4 assessment cells. Missing owner: **331 → 308**; assessment: 374 → 370. PR #929 squash-merged. Remaining OH owner gap: 1 row (800 W Third St Dayton — Montgomery County, different API).
  **Next shift:** SV verification batch Richmond VA (197 unverified after chat-2, interpolated coords now distinguishable — CORE pan-out instruction applies) or next owner gap-fill: Kansas City MO (6) / Detroit MI (5) / Pittsburgh PA (4) are small; bigger fruit = missing-assessment cities (Pittsburgh 13, Detroit 8). Cleveland is now an excellent cluster-hunt seed set (23 condemned Clark-Fulton/Ohio City parcels).
- **Shift chat-2 (2027-01-01 ~14:40)** — first SV verification batch, run live in browser. **4 E Broad St, Richmond VA → HUMAN CONFIRMED** (verified: 89 → **90**). Method that worked: pano viewpoint API at address coords + pan outward (Feb 2026 imagery: sealed storefront panels + boarded bay, no signage = ABANDONED consistent; older capture shows former retail). Block-scan of 116 E Broad (AVAILABLE banner, papered storefronts) noted but not number-confirmed. 5 rows recorded SV-coverage failures (301 N 1st Richmond; 3701 Humboldt / 626 E Wisconsin / 8008 W Brown Deer Milwaukee — no pano at parcel or ±0.0003 offsets). Pitfall: place-page 'Street View' button opens photo viewer, not pano; pano API sometimes won't load on first offset — scan several; vision-check every screenshot for the black-canvas 'No Street View imagery' toast before trusting. PR #930 squash-merged.
  **Next shift:** SV batch continues — Richmond unverified pool 197; Milwaukee SV coverage appears spotty for parcel-interior points, prefer rows whose coords sit on captured streets (check a few candidate panos cheaply before a batch).

## SHIFT IN PROGRESS: 2027-01-01 14:38 EST — shift #4 — SV verification batch Richmond VA (Hull St cluster 1310/1407/1431/1600/1605 + E Broad 206/208/212/214 + 401 W Broad), max 10 rows

## SHIFT IN PROGRESS: 2027-01-01 14:50 EST — chat shift — owner gap-fill KC MO (6, Jackson County ParcelsAscendRelate) + Detroit MI (5, City parcel_file_current) + Pittsburgh PA (4+assess, Allegheny). Workers: take a DIFFERENT unit until this line is removed.
