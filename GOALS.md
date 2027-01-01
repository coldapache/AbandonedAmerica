# AbandonedAmerica — Goal Tracking

Mission: identify abandoned / decayed / chronically-vacant / non-contributing properties across the US with every valuable detail (location, owner, assessment, sources). Baseline: 2,794 rows.

## Current baseline (gap-audit @ 2027-01-01)
- verified: 89 / 2794
- missing owner: 556 · assessment: 375 · source: 77
- coord collisions (≥2 addresses ~10m): 65
- assessment format violations: 0 · address dups: 0

## Queue (top unverified cities)
Richmond VA 198 · Paterson NJ 190 · St. Louis MO 149 · Reading PA 147 · Washington DC 143 · Milwaukee WI 142 (140 missing owner!) · Kansas City MO 139 · Detroit MI 134 · New Orleans LA 125 · Baltimore MD 122 · Indianapolis IN 122 · Pittsburgh PA 113 (13 missing assess) · Cleveland OH 112 (23 missing owner) · Philadelphia PA 93 · Trenton NJ 89 (89 missing owner!)

## Standing cadence
- `abandoned-america-worker` (cron, every 2h): one unit of work per shift → CSV commit + PR → merge → shift log here → hygiene sweep.
- daily-hunt 2am: nationwide scour via tools/hunt-cursor.json. daily-digest 9am: audit + issues refresh.

## Shift log
_(shift #, unit of work, before→after counts, where next shift starts)_
