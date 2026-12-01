"""Index-or-prune rule and the server-side text for player pages (used by build_teammates.py).

KEEP RULE (decided once in data/index_keep.json by scripts/make_index_keep.py; future builds apply (b) and (c)):
  (a) the page had 1+ visit in hoopsmatic-seo-audit's data/traffic/daily.json (all days of the file)
  (b) the player won one of KEEP_AWARDS in his own career. Source: the HoopsMatic All-Time Database awards
      file, carried in data/teammates.json (a player's own awards are the "a" list wherever he appears as a
      teammate; every roster has other players, so every award season shows up)
  (c) the player is on an NBA roster this season (NBA.com's player index on cdn.nba.com, no key)
A page is kept if index_keep.json says so OR (b) OR (c) holds at build time. Pruned pages get
<meta name="robots" content="noindex, follow"> and leave the sitemap; they keep working and keep their links.
"""
import datetime, hashlib, html, json, re, unicodedata, urllib.request
from collections import defaultdict

KEEP_AWARDS = {"All-Star", "All-NBA First Team", "All-NBA Second Team", "All-NBA Third Team",
               "Most Valuable Player", "Finals MVP", "Defensive Player of the Year",
               "Rookie of the Year", "Sixth Man of the Year", "Most Improved Player"}
ROBOTS_NOINDEX = '<meta name="robots" content="noindex, follow">'
HM = "https://hoopsmatic.com"

# ---------------------------------------------------------------- franchise names by season
# Season = end year (1997 = 1996-97). Each data abbreviation is the franchise's current code; the name it
# carried that season comes from this table. "slug" is the franchise page on hoopsmatic.com/standings/.
FRANCHISES = {
    "ATL": ("hawks", [(1951, "Tri-Cities Blackhawks"), (1955, "Milwaukee Hawks"), (1968, "St. Louis Hawks"), (9999, "Atlanta Hawks")]),
    "BOS": ("celtics", [(9999, "Boston Celtics")]),
    "BKN": ("nets", [(1977, "New York Nets"), (2012, "New Jersey Nets"), (9999, "Brooklyn Nets")]),
    "CHA": ("hornets", [(2002, "Charlotte Hornets"), (2014, "Charlotte Bobcats"), (9999, "Charlotte Hornets")]),
    "CHI": ("bulls", [(9999, "Chicago Bulls")]),
    "CLE": ("cavaliers", [(9999, "Cleveland Cavaliers")]),
    "DAL": ("mavericks", [(9999, "Dallas Mavericks")]),
    "DEN": ("nuggets", [(9999, "Denver Nuggets")]),
    "DET": ("pistons", [(1957, "Fort Wayne Pistons"), (9999, "Detroit Pistons")]),
    "GSW": ("warriors", [(1962, "Philadelphia Warriors"), (1971, "San Francisco Warriors"), (9999, "Golden State Warriors")]),
    "HOU": ("rockets", [(1971, "San Diego Rockets"), (9999, "Houston Rockets")]),
    "IND": ("pacers", [(9999, "Indiana Pacers")]),
    "LAC": ("clippers", [(1978, "Buffalo Braves"), (1984, "San Diego Clippers"), (9999, "Los Angeles Clippers")]),
    "LAL": ("lakers", [(1960, "Minneapolis Lakers"), (9999, "Los Angeles Lakers")]),
    "MEM": ("grizzlies", [(2001, "Vancouver Grizzlies"), (9999, "Memphis Grizzlies")]),
    "MIA": ("heat", [(9999, "Miami Heat")]),
    "MIL": ("bucks", [(9999, "Milwaukee Bucks")]),
    "MIN": ("timberwolves", [(9999, "Minnesota Timberwolves")]),
    "NOP": ("pelicans", [(2005, "New Orleans Hornets"), (2007, "New Orleans/Oklahoma City Hornets"), (2013, "New Orleans Hornets"), (9999, "New Orleans Pelicans")]),
    "NYK": ("knicks", [(9999, "New York Knicks")]),
    "OKC": ("thunder", [(2008, "Seattle SuperSonics"), (9999, "Oklahoma City Thunder")]),
    "ORL": ("magic", [(9999, "Orlando Magic")]),
    "PHI": ("76ers", [(1963, "Syracuse Nationals"), (9999, "Philadelphia 76ers")]),
    "PHX": ("suns", [(9999, "Phoenix Suns")]),
    "POR": ("trail-blazers", [(9999, "Portland Trail Blazers")]),
    "SAC": ("kings", [(1957, "Rochester Royals"), (1972, "Cincinnati Royals"), (1975, "Kansas City-Omaha Kings"), (1985, "Kansas City Kings"), (9999, "Sacramento Kings")]),
    "SAS": ("spurs", [(9999, "San Antonio Spurs")]),
    "TOR": ("raptors", [(9999, "Toronto Raptors")]),
    "UTA": ("jazz", [(1979, "New Orleans Jazz"), (9999, "Utah Jazz")]),
    "WAS": ("wizards", [(1962, "Chicago Packers"), (1963, "Chicago Zephyrs"), (1973, "Baltimore Bullets"), (1974, "Capital Bullets"), (1997, "Washington Bullets"), (9999, "Washington Wizards")]),
}
# Defunct franchises: no HoopsMatic team page, so their names are plain text.
DEFUNCT = {"AND": "Anderson Packers", "BAL": "Baltimore Bullets", "CHS": "Chicago Stags", "CLR": "Cleveland Rebels",
           "DTF": "Detroit Falcons", "INO": "Indianapolis Olympians", "INJ": "Indianapolis Jets",
           "PIT": "Pittsburgh Ironmen", "PRO": "Providence Steamrollers", "STB": "St. Louis Bombers",
           "TOH": "Toronto Huskies", "WSC": "Washington Capitols", "SHE": "Sheboygan Red Skins",
           "WAT": "Waterloo Hawks", "DNN": "Denver Nuggets"}

def team_name(abbr, year):
    if abbr in FRANCHISES:
        for last, name in FRANCHISES[abbr][1]:
            if year <= last: return name
    return DEFUNCT.get(abbr, abbr)

def team_link(abbr, year):
    """'<a href=hoopsmatic.com/standings/...>Seattle SuperSonics</a>' or plain text for defunct teams."""
    name = html.escape(team_name(abbr, year))
    if abbr in FRANCHISES:
        return f'<a href="{HM}/standings/{FRANCHISES[abbr][0]}">{name}</a>'
    return name

def season(y):
    return f"{y-1}-{str(y)[-2:]}"

def season_range(ys):
    ys = sorted(set(ys))
    if len(ys) == 1: return season(ys[0])
    return f"{season(ys[0])} to {season(ys[-1])}"

def num(x):
    x = round(x, 3)
    return str(int(x)) if x == int(x) else (f"{x:.3f}".rstrip("0").rstrip("."))

# ---------------------------------------------------------------- keep rule
def name_key(s):
    s = re.sub(r"\s*\(\d{4}\)\s*$", "", s)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[.'’`]", "", s)
    return " ".join(w for w in re.split(r"[^a-z0-9]+", s) if w and w not in {"jr", "sr", "ii", "iii", "iv"})

def own_awards(players):
    """{player name: set of his own awards} from every teammate's detail."""
    out = defaultdict(set)
    for p in players:
        for s in p["detail"]:
            for m in s["mates"]:
                out[m["n"]].update(m["a"])
    return out

# NBA.com's current player index (same feed and headers as garbage-time's update_teams.py): every player
# on an NBA roster right now, with team, position, height and draft year. No key.
NBA_PLAYER_INDEX = "https://cdn.nba.com/static/json/staticData/playerIndex.json"
NBA_HEADERS = {"Referer": "https://www.nba.com/", "Origin": "https://www.nba.com", "Accept": "application/json"}
ROSTER_CACHE = "data/current_rosters.json"
POSITIONS = {"G": "guard", "F": "forward", "C": "center", "G-F": "guard-forward", "F-G": "forward-guard",
             "F-C": "forward-center", "C-F": "center-forward"}

def season_label(day):
    """'2026-27' for any date from August 2026 to July 2027."""
    y = day.year if day.month >= 8 else day.year - 1
    return "%d-%02d" % (y, (y + 1) % 100)

def _nba_json(url):
    """cdn.nba.com answers browsers only; garbage-time reads it with curl_cffi, so do the same when installed."""
    try:
        from curl_cffi import requests as creq
        r = creq.get(url, headers=NBA_HEADERS, impersonate="chrome", timeout=60)
        if r.status_code != 200: raise RuntimeError(f"HTTP {r.status_code}")
        return r.json()
    except ImportError:
        req = urllib.request.Request(url, headers={**NBA_HEADERS, "User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read())

def _bio(r):
    """Stable facts from NBA.com's player index row: name, position, height, draft year (empty when missing)."""
    dy = r.get("DRAFT_YEAR")
    return {"id": str(r.get("PERSON_ID", "")), "name": f'{r.get("PLAYER_FIRST_NAME") or ""} {r.get("PLAYER_LAST_NAME") or ""}'.strip(),
            "pos": POSITIONS.get(r.get("POSITION") or "", ""), "ht": r.get("HEIGHT") or "",
            "draft": str(dy) if dy and str(dy).isdigit() else ""}

def bio_text(b):
    """'X is a 6-5 guard. He was drafted in 2019.' Only the parts NBA.com's index gave; '' if none."""
    if not b or not (b.get("pos") or b.get("ht")): s = ""
    else:
        what = " ".join(x for x in (b.get("ht"), b.get("pos") or "player") if x)
        s = f'{html.escape(b["name"])} is a {html.escape(what)}.'
    if b and b.get("draft"): s += f' He was drafted in {b["draft"]}.'
    return s.strip()

def fetch_current_rosters(cache=ROSTER_CACHE):
    """(season label, [player names], {team code: [bio dicts]}) for this season from NBA.com's player index.
    A successful fetch is saved to data/current_rosters.json (commit it); if NBA.com can't be reached, that file is used."""
    teams = {}; label = season_label(datetime.datetime.now(datetime.timezone.utc).date())
    try:
        rs = _nba_json(NBA_PLAYER_INDEX)["resultSets"][0]
        for row in (dict(zip(rs["headers"], x)) for x in rs["rowSet"]):
            if row.get("ROSTER_STATUS") and row.get("TEAM_ABBREVIATION"):
                teams.setdefault(row["TEAM_ABBREVIATION"], []).append(_bio(row))
        n = sum(len(v) for v in teams.values())
        if n < 300: raise RuntimeError(f"only {n} players in the index")   # a broken feed must not empty rule (c)
        teams = {k: sorted(v, key=lambda b: b["name"]) for k, v in sorted(teams.items())}
        with open(cache, "w", encoding="utf-8") as f:
            json.dump({"_about": "Players on an NBA roster now, from NBA.com's player index (cdn.nba.com). "
                                 "Written by seo_pages.fetch_current_rosters; the fallback when NBA.com can't be reached.",
                       "season": label, "fetched": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
                       "teams": teams}, f, ensure_ascii=False, indent=0)
    except Exception as e:
        try:
            c = json.load(open(cache, encoding="utf-8")); label, teams = c["season"], c["teams"]
            print(f"Current rosters not fetched ({e}); using {cache} ({label}, fetched {c.get('fetched')})")
        except Exception:
            print(f"Current rosters not fetched ({e}) and no {cache}; rule (c) uses data/index_keep.json only")
            return None
    names = [b["name"] for v in teams.values() for b in v]
    print(f"Current rosters ({label}): {len(names)} players")
    return label, names, teams

# Roster names spelled differently from the stats data (same player).
ROSTER_ALIASES = {"Dennis Schroder": "Dennis Schroeder", "Dennis Schröder": "Dennis Schroeder", "Herbert Jones": "Herb Jones", "Nic Claxton": "Nicolas Claxton",
                  "Santi Aldama": "Santiago Aldama", "Svi Mykhailiuk": "Sviatoslav Mykhailiuk",
                  "Bub Carrington": "Carlton Carrington", "Ronald Holland II": "Ron Holland",
                  "David Jones Garcia": "David Jones"}

def match_roster(players, roster_names):
    """{player name in our data} for the roster names; same-name players go to the one with the latest season."""
    by_key = defaultdict(list)
    for p in players: by_key[name_key(p["name"])].append(p)
    hit, miss = set(), []
    for n in roster_names:
        n = ROSTER_ALIASES.get(n, n)
        cands = [p for p in by_key.get(name_key(n), []) if p["years"] and p["years"][-1] >= 2015]
        if cands: hit.add(max(cands, key=lambda p: p["years"][-1])["name"])
        else: miss.append(n)
    return hit, miss

def decide(players, site, keep_file=None, roster=None):
    """{slug: (kept, reason)}. keep_file: {url: bool} from data/index_keep.json (rule (a) frozen there);
    roster: set of player names on a roster this season (None = not available)."""
    aw = own_awards(players); out = {}
    for p in players:
        url = f'{site}/p/{p["slug"]}.html'
        if keep_file and keep_file.get(url) and keep_file[url].get("kept"):
            out[p["slug"]] = (True, keep_file[url]["reason"])
        elif aw.get(p["name"], set()) & KEEP_AWARDS:
            out[p["slug"]] = (True, "awards")
        elif roster is not None and p["name"] in roster:
            out[p["slug"]] = (True, "current roster")
        else:
            out[p["slug"]] = (False, keep_file[url]["reason"] if keep_file and url in keep_file else "no visits, no major award, not on a current roster")
    return out

# ---------------------------------------------------------------- page text for kept pages
def page_facts(p):
    """Structured facts for the server-side text (all from the player's own data)."""
    agg = {}
    for s in p["detail"]:
        for m in s["mates"]:
            a = agg.setdefault(m["n"], {"n": m["n"], "p": 0.0, "years": set(), "teams": []})
            a["p"] += m["p"]; a["years"].add(s["y"])
            if (s["t"], s["y"]) not in a["teams"]: a["teams"].append((s["t"], s["y"]))
    mates = sorted(agg.values(), key=lambda a: (-a["p"], a["n"]))
    seasons = sorted(p["detail"], key=lambda s: (-s["pts"], s["y"], s["t"]))
    return mates, seasons

def _teams_text(pairs):
    """Distinct team names in order, each linked once (first season it appears)."""
    seen = []; out = []
    for t, y in sorted(pairs, key=lambda x: x[1]):
        nm = team_name(t, y)
        if nm in seen: continue
        seen.append(nm); out.append(team_link(t, y))
    if len(out) <= 2: return " and ".join(out)
    return ", ".join(out[:-1]) + " and " + out[-1]

def player_link(name, slugs):
    s = slugs.get(name); e = html.escape(name)
    return f'<a href="{s}.html">{e}</a>' if s else e

def mate_line(a, slugs):
    n = len(a["years"])
    return (f'{num(a["p"])} points over {n} {"season" if n == 1 else "seasons"} together in which '
            f'{html.escape(a["n"])} won an award ({season_range(a["years"])}), with the {_teams_text(a["teams"])}.')

def season_line(s, slugs, limit=4):
    ms = s["mates"][:limit]
    names = ", ".join(f'{player_link(m["n"], slugs)} ({num(m["p"])})' for m in ms)
    more = len(s["mates"]) - len(ms)
    extra = f", plus {more} more" if more > 0 else ""
    return (f'{season(s["y"])}, {team_link(s["t"], s["y"])}: {num(s["pts"])} points from '
            f'{names}{extra}.')

def summary(p, slugs, total_players):
    """1-2 sentences, one of 8 phrasings picked by a stable hash of the slug."""
    mates, seasons = page_facts(p)
    P = html.escape(p["name"]); S = num(p["score"]); R = p["rank"]; N = p["seasons"]
    yrs = p["years"]; span = season_range(yrs) if yrs else ""
    if not mates:
        return (f'{P} played {N} {"season" if N == 1 else "seasons"} ({span}) without a teammate who won an award that year, '
                f'so the Teammates Score is 0.')
    K = len(mates); t1 = mates[0]; T1 = player_link(t1["n"], slugs); x1 = num(t1["p"])
    n1 = len(t1["years"]); n1s = f'{n1} {"season" if n1 == 1 else "seasons"}'
    b = seasons[0]; Yb = season(b["y"]); Tb = team_link(b["t"], b["y"]); xb = num(b["pts"])
    t2 = mates[1] if K > 1 else None
    T2 = player_link(t2["n"], slugs) if t2 else ""; x2 = num(t2["p"]) if t2 else ""
    pct = round(100 * (t1["p"] + (t2["p"] if t2 else 0)) / p["score"]) if p["score"] else 0
    k = int(hashlib.md5(p["slug"].encode()).hexdigest(), 16) % 8
    if k == 0:
        return (f"{P}'s most valuable teammate was {T1}, worth {x1} points over {n1s} together. "
                f"In all, {K} award-winning {'teammate adds' if K == 1 else 'teammates add'} up to a Teammates Score of {S}, #{R} all time.")
    if k == 1:
        return (f"Across {N} {'season' if N == 1 else 'seasons'} ({span}), {P} shared a roster with {K} "
                f"{'teammate' if K == 1 else 'teammates'} who won an award that year, led by {T1} at {x1} points. "
                f"That help totals {S} points, which ranks #{R}.")
    if k == 2:
        return (f"{T1} gave {P} more teammate value than anyone else: {x1} points in {n1s}. "
                f"By this measure, {P}'s best year was {Yb} with the {Tb}, at {xb} points.")
    if k == 3 and t2:
        return (f"{P} ranks #{R} of {total_players} players with a Teammates Score of {S}. "
                f"The biggest shares came from {T1} and {T2}, who account for {pct}% of it together.")
    if k == 4:
        return (f"The {Tb} of {Yb} gave {P} the strongest supporting cast of his career, worth {xb} points. "
                f"Over all {N} {'season' if N == 1 else 'seasons'}, {T1} stands out at {x1} points.")
    if k == 5 and t2:
        return (f"{P} played with {K} award winners in {N} {'season' if N == 1 else 'seasons'}. "
                f"{T1} leads the list with {x1} points, followed by {T2} with {x2}.")
    if k == 6:
        return (f"Of {P}'s {S} Teammates Score points, {x1} came from {T1}. "
                f"The total ranks #{R} of {total_players} players, over {N} {'season' if N == 1 else 'seasons'} from {span}.")
    return (f"Measured by teammates' accolades, {P}'s strongest year was {Yb}, worth {xb} points with the {Tb}. "
            f"The career total of {S} ranks #{R} all time, with {T1} the top contributor.")

def helped_index(players):
    """{award winner: [{n: teammate, p: points he added to that teammate's score, years, teams}]}, biggest first."""
    out = defaultdict(dict)
    for p in players:
        for s in p["detail"]:
            for m in s["mates"]:
                a = out[m["n"]].setdefault(p["name"], {"n": p["name"], "p": 0.0, "years": set(), "teams": []})
                a["p"] += m["p"]; a["years"].add(s["y"])
                if (s["t"], s["y"]) not in a["teams"]: a["teams"].append((s["t"], s["y"]))
    return {k: sorted(v.values(), key=lambda a: (-a["p"], a["n"])) for k, v in out.items()}

def helped_text(name, helped, slugs, limit=8):
    """One sentence on the teammates this player's own awards counted for, or '' if none."""
    rows = [a for a in helped.get(name, []) if a["p"] > 0]
    if not rows: return ""
    tot = num(sum(a["p"] for a in rows)); top = rows[:limit]
    parts = [f'{player_link(a["n"], slugs)} ({num(a["p"])} in {season_range(a["years"])}, {_teams_text(a["teams"])})' for a in top]
    lst = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    who = html.escape(name)
    return (f"{who}'s own awards count toward the scores of {len(rows)} "
            f"{'teammate' if len(rows) == 1 else 'teammates'}, {tot} points in all. "
            f"The largest amounts went to {lst}." if len(rows) > 1 else
            f"{who}'s own awards count toward one teammate's score: {lst}.")

def rosters_index(players):
    """{(year, team): set of every player on that roster}, complete for any team-season with an award winner
    (each of his teammates carries that season in his detail, and he is named in theirs)."""
    out = defaultdict(set)
    for p in players:
        for s in p["detail"]:
            out[(s["y"], s["t"])].add(p["name"])
            for m in s["mates"]: out[(s["y"], s["t"])].add(m["n"])
    return out

def roster_line(p, s, rosters, scores, slugs):
    """'Also on that roster: X (score), ...' for one season, minus the player and the award winners already named."""
    named = {m["n"] for m in s["mates"][:4]} | {p["name"]}
    rest = sorted(rosters.get((s["y"], s["t"]), set()) - named, key=lambda n: (-scores.get(n, 0), n))
    if not rest: return ""
    return "Also on that roster: " + ", ".join(f'{player_link(n, slugs)} ({num(scores.get(n, 0))})' for n in rest) + "."

AWARD_ORDER = ["Most Valuable Player", "Finals MVP", "Defensive Player of the Year", "All-NBA First Team",
               "All-NBA Second Team", "All-NBA Third Team", "All-Star", "All-Defensive First Team",
               "All-Defensive Second Team", "Rookie of the Year", "Sixth Man of the Year", "Most Improved Player",
               "All-Star MVP", "All-Rookie First Team", "All-Rookie Second Team"]

def awards_count(players):
    """{player: {award: seasons}} for his own awards (one per season)."""
    seen = defaultdict(set)
    for p in players:
        for s in p["detail"]:
            for m in s["mates"]:
                for a in m["a"]: seen[(m["n"], a)].add(s["y"])
    out = defaultdict(dict)
    for (n, a), ys in seen.items(): out[n][a] = len(ys)
    return out

def honors_text(p, awards):
    c = awards.get(p["name"])
    if not c: return ""
    parts = [f"{c[a]}× {a}" for a in AWARD_ORDER if c.get(a)]
    return f'{html.escape(p["name"])}\'s own honors: {", ".join(parts)}.'

def neighbors_text(p, by_rank, slugs, k=3):
    rows = [by_rank[r] for r in range(p["rank"] - k, p["rank"] + k + 1) if r != p["rank"] and r in by_rank]
    if not rows: return ""
    lst = ", ".join(f'#{q["rank"]} {player_link(q["name"], slugs)} ({num(q["score"])} in {q["seasons"]} '
                    f'{"season" if q["seasons"] == 1 else "seasons"})' for q in rows)
    return f'Next to {html.escape(p["name"])} on the all-time Teammates Score list: {lst}.'

def quiet_seasons_text(p):
    award = {s["y"] for s in p["detail"]}
    quiet = [y for y in p["years"] if y not in award]
    if not quiet or not award: return ""
    n = len(quiet)
    return (f'{html.escape(p["name"])} also played {n} {"season" if n == 1 else "seasons"} without a teammate who won '
            f'an award that year: {", ".join(season(y) for y in quiet)}.')

_RECENT = {}
def _current_link(n, slugs, scores):
    """Link a name from this season's roster only to a recent player's page (never a same-name player from the past)."""
    t = _RECENT.get(name_key(ROSTER_ALIASES.get(n, n)))
    return f'<a href="{t}.html">{html.escape(n)}</a> ({num(scores.get(t, 0))})' if t else html.escape(n)

def set_recent(players):
    _RECENT.clear()
    for p in sorted(players, key=lambda p: p["years"][-1] if p["years"] else 0):
        if p["years"] and p["years"][-1] >= 2015: _RECENT[name_key(p["name"])] = p["slug"]

def current_text(p, current, slugs, scores):
    """This season's roster (NBA.com) for a player on one: team and every rostermate, linked when they have a page."""
    if not current: return ""
    label, teams = current
    for code, names in teams.items():
        hit = [b for b in names if _RECENT.get(name_key(ROSTER_ALIASES.get(b["name"], b["name"]))) == p["slug"]]
        if hit:
            others = [b["name"] for b in names if b not in hit]
            lst = ", ".join(_current_link(n, slugs, scores) for n in others)
            yr = int(label[:4]) + 1 if label and label[:4].isdigit() else 9999
            bio = bio_text(hit[0])
            return (f'{bio + " " if bio else ""}{html.escape(p["name"])} is on the {label} {team_link(code, yr)} roster with {lst} '
                    f'(career Teammates Scores in parentheses).')
    return ""

def kept_text(p, slugs, total_players, helped, n_mates=5, n_seasons=3, ctx=None):
    """Plain data for the page (also hashed for <lastmod>): summary, best teammates, best seasons, teammates helped."""
    mates, seasons = page_facts(p)
    return {"summary": summary(p, slugs, total_players),
            "mate_lines": {a["n"]: mate_line(a, slugs) for a in mates[:n_mates]},
            "seasons": [season_line(s, slugs) for s in seasons[:n_seasons]],
            "helped": helped_text(p["name"], helped, slugs),
            **(extra_text(p, seasons[:n_seasons], slugs, ctx) if ctx else {})}

def extra_text(p, top_seasons, slugs, ctx):
    return {"rosters": [roster_line(p, s, ctx["rosters"], ctx["scores"], slugs) for s in top_seasons],
            "quiet": quiet_seasons_text(p),
            "current": current_text(p, ctx.get("current"), slugs, ctx["slug_scores"]),
            "honors": honors_text(p, ctx["awards"]),
            "neighbors": neighbors_text(p, ctx["by_rank"], slugs)}
