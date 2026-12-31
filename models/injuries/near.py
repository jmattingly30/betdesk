"""Which leagues need a re-projection now, after an injury scan (J 2026-12-30, news sweep steps 2 and 3).

python3 models/injuries/near.py            (run from the repo root, right after models/injuries/scan.py)

Reads the status changes the scan just found (app/data/injuries.json 'changes') and ESPN's free scoreboard for today and
tomorrow. Prints one line per league that has a changed player on a team whose game has not started and starts soon:
  NBA  within 4 hours   (the 15-20 min rescans before tip: 17% of NBA changes used to land after our last scan)
  NFL  within 2 hours   (the inactives list, posted 90 min before kickoff: 46% of NFL outs used to be missed)
The line reads "REPROJECT NBA" or "REPROJECT NFL"; tools/news.sh greps for it. Nothing printed = nothing to do.
A failed scoreboard fetch prints nothing for that league (the next run tries again), so it never breaks a run."""
import os, json, datetime as dt, urllib.request
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
API = 'https://site.api.espn.com/apis/site/v2/sports/{}/scoreboard?dates={}'
LEAGUE = {'NBA': ('basketball/nba', 4.0), 'NFL': ('football/nfl', 2.0)}
FIX = {'NFL': {'WSH': 'WAS', 'LAR': 'LA'}}     # scan.py writes nflverse codes for the NFL
NOW = dt.datetime.now(dt.timezone.utc)


def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'betdesk-news/1.0'})
    with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)


def soon_teams(lg):
    """{team code: start time} for games not started yet that start within the league's window."""
    path, hours = LEAGUE[lg]; out = {}
    days = {(NOW - dt.timedelta(hours=7) + dt.timedelta(days=k)).strftime('%Y%m%d') for k in (0, 1)}   # Denver today + tomorrow
    for d in sorted(days):
        for e in get(API.format(path, d)).get('events', []):
            k = dt.datetime.fromisoformat(e['date'].replace('Z', '+00:00'))
            state = ((e.get('status') or {}).get('type') or {}).get('state')
            if state != 'pre' or not (NOW <= k <= NOW + dt.timedelta(hours=hours)): continue
            for c in e['competitions'][0]['competitors']:
                a = c['team']['abbreviation']; out[FIX.get(lg, {}).get(a, a)] = k
    return out


def main():
    try: doc = json.load(open(f'{ROOT}/app/data/injuries.json'))
    except Exception as e: print('no injury scan to read:', e); return
    for lg in LEAGUE:
        ch = [c for c in doc.get('changes', []) if c.get('lg') == lg]
        if not ch: continue
        try: soon = soon_teams(lg)
        except Exception as e: print(f'{lg}: scoreboard fetch failed ({e}); not re-projecting this run'); continue
        hit = [c for c in ch if c['team'] in soon]
        print(f'{lg}: {len(ch)} status changes, {len(hit)} on teams playing within {LEAGUE[lg][1]:.0f} h')
        for c in hit: print(f"  {c['team']} {c['n']}: {c['from']} -> {c['to']} (game {soon[c['team']]:%H:%M} UTC)")
        if hit: print('REPROJECT', lg)


if __name__ == '__main__':
    main()
