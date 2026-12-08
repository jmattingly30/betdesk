"""Referee crew total update (J 2026-12-07: "build and fully implement sooner, keep the old version in the background").

Research (edges-research/cbb, Dec 2026): a crew's free-throw tendency moves the total and neither our model nor the closing
total has it. Each referee's rating = the sum of his games' free-throw attempts above that season's average, over this season
and the two before, divided by (games + 150) so a referee with few games stays near zero. Crew = the three ratings added up.
Total shift = k x crew, k = 0.464 (least squares on our model's total misses 2015-26; vs the closing total k = 0.477, positive
in all 10 seasons, so the market misses it too). Live 2026-27 games: total MAE -0.66%; history -0.2%, 14/14 seasons.
ESPN lists the crew about 15-30 minutes before tip (none 45+ minutes out on 2026-12-07), so this runs every 10 minutes on
game days (.github/workflows/crew.yml) and the desk re-projects a game when its crew appears.

python3 models/cbb_game/crew.py update   # log finished games (FTA + officials) for this season's ratings; once a day is enough
python3 models/cbb_game/crew.py near     # crews for games starting soon -> crew/today.json; exit 0, prints CHANGED when new
Files: crew/ratings.json (k, shrink, past seasons' per-referee sums; seeded from 2013-26 history), crew/season.json (this
season's finished games, built by `update`), crew/today.json (game id -> crew + shift; read by live.py, shown on the desk)."""
import json, os, sys, urllib.request, datetime as dt, concurrent.futures as cf

HERE = os.path.dirname(os.path.abspath(__file__)); C = f"{HERE}/crew"; ROOT = os.path.abspath(f"{HERE}/../..")
APP = os.environ.get("APP_DATA", f"{ROOT}/app/data")
CORE = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball/events/{0}/competitions/{0}/officials"
SUMM = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event={0}"
NOW = dt.datetime.now(dt.timezone.utc)
WIN_BEFORE, WIN_AFTER = 75, 10    # look for crews from 75 min before tip until 10 min after

def jl(p, d=None):
    try: return json.load(open(p))
    except Exception: return d
def jw(p, o): json.dump(o, open(p, "w"), separators=(",", ":"))
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r: return json.load(r)
def ts(k):
    try: return dt.datetime.fromisoformat(str(k).replace("Z", "+00:00"))
    except Exception: return None
def season_of(d):   # season named by the year it ends (Nov 2026 -> 2027)
    return d.year + 1 if d.month >= 7 else d.year

def officials(gid):
    try: return [(str(i["id"]), i.get("fullName") or i.get("displayName")) for i in get(CORE.format(gid)).get("items", []) if i.get("id")]
    except Exception: return None

def fta(gid):
    try:
        n = 0
        for t in get(SUMM.format(gid))["boxscore"]["teams"]:
            v = next(s["displayValue"] for s in t["statistics"] if s.get("name") == "freeThrowsMade-freeThrowsAttempted")
            n += int(v.split("-")[1])
        return n
    except Exception: return None

def update():
    """add finished games (desk finals = the D1 games we project) to crew/season.json; fold last season into ratings at rollover"""
    cur = season_of(NOW - dt.timedelta(hours=7)); R = jl(f"{C}/ratings.json"); S = jl(f"{C}/season.json") or {"season": cur, "games": {}}
    if S["season"] != cur:   # new season: last season's per-referee sums join the ratings, seasons older than 2 back drop off
        ref = R["refs"]; G = S["games"]; m = sum(v[0] for v in G.values()) / max(len(G), 1)
        for gid, (f, ids, _) in G.items():
            for r in ids:
                x = ref.setdefault(r, {}).setdefault(str(S["season"]), [0.0, 0]); x[0] = round(x[0] + f - m, 2); x[1] += 1
        for r in ref.values():
            for s in [s for s in r if s.isdigit() and int(s) < cur - R["seasons_back"]]: r.pop(s)
        jw(f"{C}/ratings.json", R); S = {"season": cur, "games": {}}
    F = jl(f"{ROOT}/models/cbb_game/history/finals.json", {}) or {}
    start = f"{cur - 1}-11-01"
    todo = [g for g, v in F.items() if v.get("d", "") >= start and g not in S["games"] and v.get("h") is not None]
    def one(g): return g, fta(g), officials(g)
    with cf.ThreadPoolExecutor(12) as ex:
        for g, f, o in ex.map(one, todo):
            if f and o: S["games"][g] = [f, [i for i, _ in o], [n for _, n in o]]
    S["made"] = NOW.strftime("%Y-%m-%d %H:%M UTC"); jw(f"{C}/season.json", S)
    print(f"crew update: season {cur}, {len(todo)} new finals checked, {len(S['games'])} games logged")

def rating_fn():
    R = jl(f"{C}/ratings.json"); S = jl(f"{C}/season.json") or {"games": {}}; G = S["games"]
    m = sum(v[0] for v in G.values()) / len(G) if G else 0.0
    tot = {r: [sum(v[0] for s, v in x.items() if s.isdigit()), sum(v[1] for s, v in x.items() if s.isdigit())] for r, x in R["refs"].items()}
    for f, ids, _ in G.values():
        for r in ids:
            t = tot.setdefault(r, [0.0, 0]); t[0] += f - m; t[1] += 1
    K = R["K"]
    return (lambda r: (tot[r][0] / (tot[r][1] + K)) if r in tot else 0.0), R["k"], {r: tot[r][1] for r in tot}

def near():
    if not os.path.exists(f"{C}/season.json") or (jl(f"{C}/season.json") or {}).get("made", "")[:10] < (NOW - dt.timedelta(hours=7)).strftime("%Y-%m-%d"):
        update()
    rate, k, ngames = rating_fn()
    T = jl(f"{C}/today.json", {}) or {}
    T = {g: v for g, v in T.items() if (ts(v.get("k")) or NOW) > NOW - dt.timedelta(hours=36)}   # keep ~a day and a half
    slate = (jl(f"{APP}/game_slates.json", {}) or {}).get("CBB", {}).get("games") or []
    V = (jl(f"{APP}/cbb_v2.json", {}) or {}).get("games") or {}
    want = []
    for g in slate:
        gid, k_ = str(g["id"]), ts(g.get("k"))
        if gid not in V or not k_: continue
        mins = (k_ - NOW).total_seconds() / 60
        if -WIN_AFTER <= mins <= WIN_BEFORE and len((T.get(gid) or {}).get("ids") or []) < 3: want.append((gid, g))
    changed = 0
    with cf.ThreadPoolExecutor(8) as ex:
        for (gid, g), o in zip(want, ex.map(lambda w: officials(w[0]), want)):
            if not o: continue
            ids = [i for i, _ in o]
            if (T.get(gid) or {}).get("ids") == ids: continue
            crew = sum(rate(i) for i in ids); shift = round(k * crew, 2)
            T[gid] = dict(k=g.get("k"), h=g.get("h"), a=g.get("a"), ids=ids, refs=[n for _, n in o], games=[ngames.get(i, 0) for i in ids],
                          rating=[round(rate(i), 2) for i in ids], crew=round(crew, 2), shift=shift, seen=NOW.strftime("%Y-%m-%d %H:%M UTC"))
            changed += 1
            print(f"  {g.get('a')} @ {g.get('h')}: {', '.join(n for _, n in o)} -> total {shift:+.2f}")
    jw(f"{C}/today.json", T)
    print(f"crew near: {len(want)} game(s) in the window, {changed} new crew(s)")
    if changed: print("CHANGED")

if __name__ == "__main__":
    {"update": update, "near": near}[sys.argv[1] if len(sys.argv) > 1 else "near"]()
