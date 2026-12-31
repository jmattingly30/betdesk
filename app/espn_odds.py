"""DraftKings game lines from ESPN's free scoreboard (J 2026-12-03: "add the hourly ESPN check").

python3 espn_odds.py [CBB NBA NHL NFL CFB MLB]   -> data/odds/{SPORT}_espn.json (The Odds API event format, one book: draftkings)

ESPN's public scoreboard (site.api.espn.com, no key, no quota) carries DraftKings' current spread, total and moneyline with
prices, plus DraftKings' opening numbers, for every game it lists. It costs nothing, so the hourly workflow (tools/hourly.sh)
runs it every hour through the day: DraftKings openers reach the desk within the hour instead of at the next noon / night /
morning pull. export_slates.py and price.py (NHL) use these lines for games with no line yet, and swap the newer DraftKings
row into games that already have one (every other book keeps the price from its own pull).
Only games that have not started are kept. ESPN shows one book (DraftKings since ESPN BET closed), so this never replaces
the all-book Odds API pull, and it is not a second opinion on the price: it is DraftKings, sooner.
"""
import json, os, sys, time, urllib.request, datetime as dt
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__)); D = f'{HERE}/data/odds'
NOW = dt.datetime.now(dt.timezone.utc)
ET = ZoneInfo('America/New_York')
PATHS = dict(CBB=('basketball/mens-college-basketball', '&groups=50&limit=1000'), NBA=('basketball/nba', ''), NHL=('hockey/nhl', ''),
             NFL=('football/nfl', ''), CFB=('football/college-football', '&limit=400'), MLB=('baseball/mlb', ''))
DAYS = 3   # today and the next two days (US Eastern dates, as ESPN files them)
# NFL (2026-12-30, J: the desk lost Sunday's games): an NFL week runs Thursday to Monday and DraftKings posts every game of it on
# ESPN by Tuesday, so look 8 days ahead. When the Odds API credits or the OddsPapi requests run out, this is the only NFL line
# feed, and three days stopped at Saturday. Eight free requests an hour, no quota.
DAYS_BY = dict(NFL=8)

def get(url):
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30) as r: return json.loads(r.read())
        except Exception as ex:
            err = ex; time.sleep(2 * (i + 1))
    raise err

def am(x):
    """'+120' / '-110' / 'EVEN' / 'OFF' -> int American odds or None"""
    s = str(x or '').strip().upper()
    if s in ('EVEN', 'EV'): return 100
    try: return int(float(s))
    except ValueError: return None

def pt(x):
    """'+8.5' / 'o133.5' / 'u133.5' / 'PK' -> float or None"""
    s = str(x or '').strip().lower().lstrip('ou')
    if s in ('pk', 'pick'): return 0.0
    try: return float(s)
    except ValueError: return None

def cur(side):
    """the current price block (ESPN calls it 'close' until the game starts)"""
    return (side or {}).get('close') or (side or {}).get('current') or {}

def event(e):
    c = (e.get('competitions') or [{}])[0]
    if (e.get('status') or {}).get('type', {}).get('state') != 'pre': return None
    o = next((x for x in c.get('odds') or [] if 'draftkings' in str((x.get('provider') or {}).get('name', '')).lower()), None)
    if not o: return None
    t = {x.get('homeAway'): (x.get('team') or {}).get('displayName') for x in c.get('competitors') or []}
    h, a = t.get('home'), t.get('away')
    if not h or not a: return None
    mk = []
    ps, tot, ml = o.get('pointSpread') or {}, o.get('total') or {}, o.get('moneyline') or {}
    hs, as_ = cur(ps.get('home')), cur(ps.get('away'))
    if pt(hs.get('line')) is not None and am(hs.get('odds')) and am(as_.get('odds')):
        L = pt(hs.get('line'))
        mk.append(dict(key='spreads', outcomes=[dict(name=h, price=am(hs['odds']), point=L), dict(name=a, price=am(as_['odds']), point=-L)]))
    ov, un = cur(tot.get('over')), cur(tot.get('under'))
    if pt(ov.get('line')) is not None and am(ov.get('odds')) and am(un.get('odds')):
        T = pt(ov.get('line'))
        mk.append(dict(key='totals', outcomes=[dict(name='Over', price=am(ov['odds']), point=T), dict(name='Under', price=am(un['odds']), point=T)]))
    mh, ma = am(cur(ml.get('home')).get('odds')), am(cur(ml.get('away')).get('odds'))
    if mh and ma: mk.append(dict(key='h2h', outcomes=[dict(name=h, price=mh), dict(name=a, price=ma)]))
    if not mk: return None
    op = lambda m, s, f: (((o.get(m) or {}).get(s) or {}).get('open') or {}).get(f)
    return dict(id=f"espn:{e['id']}", espn_id=str(e['id']), sport_key='', commence_time=e['date'] if e['date'].count(':') == 2 else e['date'].replace('Z', ':00Z'),
                home_team=h, away_team=a, src='espn',
                # DraftKings' opening numbers as ESPN shows them (kept for opener research; the desk does not price them)
                open=dict(spread=pt(op('pointSpread', 'home', 'line')), total=pt(op('total', 'over', 'line')),
                          ml=[am(op('moneyline', 'home', 'odds')), am(op('moneyline', 'away', 'odds'))]),
                bookmakers=[dict(key='draftkings', title='DraftKings (ESPN)', last_update=NOW.isoformat(), markets=mk)])

def pull(sp):
    path, extra = PATHS[sp]; out, seen = [], set()
    d0 = NOW.astimezone(ET).date()
    for i in range(DAYS_BY.get(sp, DAYS)):
        day = (d0 + dt.timedelta(days=i)).strftime('%Y%m%d')
        js = get(f'https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?dates={day}{extra}')
        for e in js.get('events') or []:
            r = event(e)
            if r and r['id'] not in seen: seen.add(r['id']); r['sport_key'] = sp; out.append(r)
    return out

if __name__ == '__main__':
    todo = [s for s in sys.argv[1:] if s in PATHS] or list(PATHS)
    os.makedirs(D, exist_ok=True); bad = []
    for sp in todo:
        try: ev = pull(sp)
        except Exception as ex: print(sp, 'failed:', ex); bad.append(sp); continue
        if not ev: print(sp, 'no DraftKings lines on ESPN'); continue
        json.dump(dict(made=NOW.isoformat(), src='espn', books=['draftkings'], events=ev), open(f'{D}/{sp}_espn.json', 'w'), separators=(',', ':'))
        print(sp, len(ev), 'games with DraftKings lines from ESPN ->', f'data/odds/{sp}_espn.json')
    if bad and len(bad) == len(todo): sys.exit(1)
