#!/usr/bin/env python3
"""Decide once which player pages stay in Google; writes data/index_keep.json (commit it).

A page is kept if ANY of:
  (a) 1+ visit to /teammates/p/<slug>.html on any day of hoopsmatic-seo-audit's data/traffic/daily.json
  (b) the player's own career has an award in seo_pages.KEEP_AWARDS (All-Time Database awards, via data/teammates.json)
  (c) the player is on an NBA roster this season (NBA.com player index, cdn.nba.com)
Run from the repo root:
  python scripts/make_index_keep.py --daily ../hoopsmatic-seo-audit/data/traffic/daily.json
"""
import argparse, json, os, sys, urllib.parse
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import seo_pages as sp

ap = argparse.ArgumentParser()
ap.add_argument("--daily", required=True)
ap.add_argument("--data", default="data/teammates.json")
ap.add_argument("--site", default="https://hoopsmatic.com/teammates")
ap.add_argument("--out", default="data/index_keep.json")
a = ap.parse_args()

players = json.load(open(a.data, encoding="utf-8"))["players"]
daily = json.load(open(a.daily, encoding="utf-8"))
visits = Counter()
for day, x in daily["days"].items():
    for path, vals in x.get("paths", {}).items():
        q = urllib.parse.unquote(path.split("?", 1)[0])
        if q.startswith("/teammates/p/"):
            visits[q.rstrip("/")] += vals[1] if isinstance(vals, list) and len(vals) > 1 else 0
print(f"traffic: {len(daily['days'])} days ({min(daily['days'])} to {max(daily['days'])}), "
      f"{sum(1 for v in visits.values() if v >= 1)} player pages with 1+ visit")

aw = sp.own_awards(players)
r = sp.fetch_current_rosters()
if r is None: sys.exit("rosters needed for the one-time decision")
label, names = r[0], r[1]
roster, miss = sp.match_roster(players, names)
print(f"roster {label}: {len(roster)} matched to our players, {len(miss)} not in our data (no page): {', '.join(sorted(miss))}")

rows = []; per = Counter(); kept = 0
for p in sorted(players, key=lambda p: p["slug"]):
    path = f'/teammates/p/{p["slug"]}.html'
    why = []
    if visits.get(path, 0) >= 1: why.append("visits")
    if aw.get(p["name"], set()) & sp.KEEP_AWARDS: why.append("awards")
    if p["name"] in roster: why.append("current roster")
    for w in why: per[w] += 1
    kept += bool(why)
    rows.append({"url": a.site + path[len("/teammates"):], "kept": bool(why),
                 "reason": ", ".join(why) if why else "no visits, no major award, not on a current roster"})
with open(a.out, "w", encoding="utf-8") as f:
    f.write("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n]\n")
print(f"kept {kept}, pruned {len(rows)-kept} of {len(rows)}; per rule (overlapping): {dict(per)}")
only = Counter(r["reason"] for r in rows if r["kept"])
print("kept by reason combination:", dict(only))
