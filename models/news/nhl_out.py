"""Take NHL players who can't play off the props list (2026-12-31).

python3 models/news/nhl_out.py        prints CHANGED when the list changed

models/nhl-player/project.py lists everyone who dressed in a team's last game, so a player hurt or suspended since then keeps
his projection. ESPN's free injury feed knows better. A player comes off only when all three hold:
  1. ESPN has him Out, on Injured Reserve or Suspended. Day-To-Day stays on: he often plays.
  2. That note is dated on or after the last game he dressed for (`lg`, written by project.py). An older note is stale: he has played since.
  3. Team, first initial, last name and position group all match, and only one listed player fits. (Vancouver has had two E. Petterssons.)
Rows taken off are kept whole under "held" in the same file and go straight back when ESPN clears the player. If the feed
fails or comes back empty, nothing changes. This is a clean-up, not a model change: nobody else's projection moves."""
import datetime as dt, json, os, sys, unicodedata
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from espn import get, LEAGUES
FILE = os.path.join(HERE, '..', '..', 'app', 'data', 'nhl_props.json')
OUT = {'Out': 'Out', 'Injured Reserve': 'IR', 'Suspension': 'Suspended'}

def plain(s): return unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower().strip()
def group(pos): return 'G' if pos == 'G' else 'D' if pos in ('D', 'LD', 'RD') else 'F'
def espn_key(team, a): return team, plain(a.get('firstName'))[:1], plain(a.get('lastName')), group((a.get('position') or {}).get('abbreviation'))
def desk_key(p):
    first, _, last = p['n'].replace(' (G)', '').partition(' ')
    return p['t'], plain(first)[:1], plain(last), group(p['p'])
def day(stamp):   # the US Eastern date of ESPN's UTC time, to compare with NHL game dates
    try: return dt.datetime.fromisoformat(stamp.replace('Z', '+00:00')).astimezone(ZoneInfo('America/New_York')).date().isoformat()
    except (ValueError, AttributeError): return ''

def notes(feed, teams):
    """{key: {n, st, date}} for players who can't play; every status for the page is in all_"""
    N, all_ = {}, {}
    for t in feed.get('injuries') or []:
        team = teams.get(str(t.get('id')))
        for i in t.get('injuries') or []:
            a = i.get('athlete') or {}
            if not team or not a.get('lastName'): continue
            all_.setdefault(team, []).append(dict(n=a.get('displayName'), st=i.get('status'), date=i.get('date')))
            if i.get('status') in OUT: N[espn_key(team, a)] = dict(st=OUT[i['status']], date=i.get('date') or '')
    return N, all_

def apply(J, N):
    """J with players in N moved from players to held, and everyone else moved back"""
    P = list(J.get('players') or []) + [{k: v for k, v in p.items() if k not in ('out', 'outAt')} for p in J.get('held') or []]
    count = {}
    for p in P: count[desk_key(p) + (p.get('g'),)] = count.get(desk_key(p) + (p.get('g'),), 0) + 1
    play, held = [], []
    for p in P:
        x = N.get(desk_key(p)); ok = x and p.get('lg') and day(x['date']) >= p['lg'] and count[desk_key(p) + (p.get('g'),)] == 1
        (held if ok else play).append(dict(p, out=x['st'], outAt=x['date']) if ok else p)
    return dict(J, players=play, held=held)

def main():
    if not os.path.exists(FILE): print('no nhl_props.json'); return
    J = json.load(open(FILE))
    if not J.get('players') and not J.get('held'): print('no NHL players listed'); return
    feed = get(LEAGUES['NHL'] + '/injuries')
    if not feed or not feed.get('injuries'): print('NHL injury feed empty or down: list left as it was'); return
    N, _ = notes(feed, json.load(open(os.path.join(HERE, 'teams.json')))['NHL'])
    if not N: print('no Out / IR / Suspended players in the feed: list left as it was'); return
    K = apply(J, N); names = lambda d: {(p['n'], p['t'], p.get('g')) for p in d.get('held') or []}
    off, back = names(K) - names(J), names(J) - names(K)
    print(f"NHL list: {len(K['players'])} players, {len(K['held'])} held out: " + ', '.join(f"{p['n']} {p['t']} {p['out']}" for p in K['held']))
    if off or back:
        json.dump(K, open(FILE, 'w'), separators=(',', ':'), allow_nan=False)
        print('CHANGED', 'off:', sorted(off), 'back:', sorted(back))

if __name__ == '__main__': main()
