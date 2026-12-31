"""True closing lines from OddsPapi's FREE price history (J 2026-12-04: "implement both", item 3).

python3 models/pricing/closes.py   -> models/pricing/history/closes.json.gz (read by grade.py)

Why: the price check's own "close" is our last pregame snapshot (the last pull before the game, often hours early, and
only the books that pull carried). OddsPapi's /historical-odds is free for FINISHED games (its free plan stopped serving
it for upcoming games on 2026-11-20) and holds every price change, so once a game is over we can read each book's last
price before kickoff: the real close. One call per game covers Pinnacle, DraftKings and FanDuel (3 books per call, the
most the endpoint takes); no billed requests.

Which games: every priced row (history/priced.json.gz) that carries an OddsPapi fixture id ('op': export_slates.py tags
slate games from the live pull; props carry their props file's id; NHL from NHL_live.json), started 4 h to 10 days ago,
not fetched yet. Each fixture is fetched once.

What it keeps, per priced-history key (same key as priced.json.gz), all at the row's FIRST line and side (the way J would
have bet it): fair = sharp-weighted no-vig chance at kickoff across the books with that exact line two-sided (Pinnacle
counts most, devig.consensus), pin = Pinnacle's alone, books = which books had it, line = the main closing line for our
side (Pinnacle, else DraftKings, else FanDuel; spreads and totals only). Props: two-sided Over/Under (or Yes/No) at the
same line, matched by player name (op/players.json, names from the live pulls) and stat.
Runs nightly after the games finish (worker: 04:30 Denver, tools/closes.sh); a run stops starting new games after
CLOSES_MIN minutes (default 30: one rate-limited game can take 18 more, and the job is stopped at 50) and the rest wait for the next night."""
import json, os, sys, gzip, time, re, unicodedata, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(f"{HERE}/../.."); APP = f"{ROOT}/app"
sys.path.insert(0, APP); sys.path.insert(0, f"{ROOT}/models/pricing/shared")
import op_live as O    # call(), main_lines(), props(), NAMES, GAP, LOCK (importing runs no pulls)
import devig as DV

HF, OUT = f"{HERE}/history/priced.json.gz", f"{HERE}/history/closes.json.gz"
NOW = dt.datetime.now(dt.timezone.utc)
BOOKS = ['pinnacle', 'draftkings', 'fanduel']
OUR = {'pinnacle': 'pinnacle', 'draftkings': 'draftkings', 'fanduel': 'fanduel'}
MIN_AGO_H, MAX_AGO_D, KEEP_D = 4, 10, 120
VER = 2   # 2: NHL prop names ('M. Schaefer') matched by initial; fixtures fetched by v1 are fetched once more for rows still open
DEADLINE = float(os.environ.get('CLOSES_MIN') or 30) * 60; T0 = time.time()
PO_MAP = {'NFL': {'Pass Yards': 'pass_yds', 'Pass Attempts': 'pass_att', 'Pass Completions': 'cmp', 'TD Passes': 'pass_td', 'Rush Yards': 'rush_yds',
                  'Rush Attempts': 'carries', 'Receiving Yards': 'rec_yds', 'Receptions': 'rec', 'To Score TD': 'td'},
          'NBA': {'Points': 'pts', 'Rebounds': 'reb', 'Assists': 'ast', '3 Point FG': 'fg3m', 'Points + Assists + Rebounds': 'pra', 'Steals': 'stl',
                  'Blocks': 'blk', 'Turnovers': 'tov'},
          'NHL': {'Shots On Goal': 'sog', 'Points': 'points', 'Goals': 'goals', 'Anytime Goal Scorer': 'goals', 'Assists': 'assists', 'Blocks': 'blk',
                  'Saves': 'saves'}}   # same map as price.py PO_MAP

def ts(s): return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))

def norm(n):
    s = unicodedata.normalize('NFD', str(n).lower()); s = ''.join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[.'’,-]", ' ', s); s = re.sub(r'\b(jr|sr|ii|iii|iv|v)\b', '', s); return re.sub(r'\s+', ' ', s).strip()

def init(n):
    w = norm(n).split(' '); return w[0][0] + ' ' + ' '.join(w[1:]) if len(w) > 1 else w[0]

def trunc(book, t):
    """the book's prices as they stood at time t (ISO): each price history cut to its last entry at or before t"""
    mk = {}
    for mid, m in (book.get('markets') or {}).items():
        oc = {}
        for oid, o in (m.get('outcomes') or {}).items():
            pl = {}
            for pid, h in (o.get('players') or {}).items():
                h = [x for x in h or [] if (x.get('createdAt') or '9')[:19] <= t]
                if h: pl[pid] = [max(h, key=lambda x: x['createdAt'])]
            if pl: oc[oid] = dict(players=pl)
        if oc: mk[mid] = dict(outcomes=oc)
    return dict(markets=mk)

def rungs(book, M):
    """{kind: {hcap: {outcome: decimal}}} for game markets, active prices only (book already cut at kickoff)"""
    out = {'h2h': {}, 'spreads': {}, 'totals': {}}
    for mid, m in book['markets'].items():
        info = M.get(mid)
        if not info or info[1] not in O.NAMES: continue
        kind, hcap, names = O.NAMES[info[1]], float(info[2] or 0), info[5]
        for oid, o in m['outcomes'].items():
            h = (o.get('players') or {}).get('0') or []
            if h and h[-1].get('active') and h[-1].get('price', 0) > 1: out[kind].setdefault(hcap, {})[names.get(oid, oid)] = h[-1]['price']
    return out

def game_pair(R, r, L):
    """[our side, other side] decimal prices at line L, or None. p1 = OddsPapi participant 1 (home unless op_flip)."""
    m, side = r['market'], r['side']
    if m == 'total':
        x = R['totals'].get(float(L)) or {}; a, b = x.get(side), x.get('Under' if side == 'Over' else 'Over')
    else:
        p1 = (side == 'home') != bool(r.get('op_flip'))
        if m == 'spread': x = R['spreads'].get(float(L) if p1 else -float(L)) or {}
        else: x = next(iter(R['h2h'].values()), {})
        a, b = (x.get('1'), x.get('2')) if p1 else (x.get('2'), x.get('1'))
    return [a, b] if a and b else None

def main_line(book, M, r, sp):
    """the book's main closing line for our side (spreads, totals)"""
    kind = {'spread': 'spreads', 'total': 'totals'}.get(r['market'])
    if not kind: return None
    mk = next((x for x in O.main_lines(book, M, '1', '2', sp) if x['key'] == kind), None)
    if not mk: return None
    if kind == 'totals': return mk['outcomes'][0]['point']
    p1 = (r['side'] == 'home') != bool(r.get('op_flip')); return mk['outcomes'][0 if p1 else 1]['point']

def prop_index(book, M, names, sp):
    """{(player, stat, line): [over, under] decimal} at kickoff, two-sided rows only"""
    out = {}
    for pid, stat, pt, sd, _ in O.props(book, M):
        st = PO_MAP.get(sp, {}).get(stat)
        n = names.get(pid)
        if not st or not n: continue
        o, u = sd.get('Over', sd.get('Yes')), sd.get('Under', sd.get('No'))
        if o is None or u is None: continue
        L = 0.5 if 'Yes' in sd else float(pt)
        pr = [DV.dec_from_am(o), DV.dec_from_am(u)]
        out[(norm(n), st, L)] = pr; out.setdefault((init(n), st, L), pr)   # NHL rows name players 'M. Schaefer'
    return out

def fixture(fid, R, M, names):
    """fetch one finished game's free price history and close every priced row on it; {history key: close}"""
    h = O.call('/historical-odds', fixtureId=fid, bookmakers=','.join(BOOKS)); time.sleep(O.GAP)
    bk = h.get('bookmakers') or {}
    if not bk: return {}
    out = {}
    kick = min(R, key=lambda kr: kr[1]['k'])[1]['k']
    cut = {b: trunc(v, ts(kick).strftime('%Y-%m-%dT%H:%M:%S')) for b, v in bk.items()}
    G = {b: rungs(v, M) for b, v in cut.items()}
    P = None
    for key, r in R:
        f = r.get('first') or {}; L = f.get('line'); sp = r['sp']
        if r['market'] == 'prop':
            if P is None: P = {b: prop_index(v, M, names, sp) for b, v in cut.items()}
            if L is None: continue
            pr = {OUR.get(b, b): x.get((norm(r['player']), r['stat'], float(L))) or x.get((init(r['player']), r['stat'], float(L))) for b, x in P.items()}
            pr = {b: (p if r['side'] == 'Over' else p[::-1]) for b, p in pr.items() if p}
            line = None
        else:
            if r['market'] != 'ml' and L is None: continue
            pr = {OUR.get(b, b): game_pair(Rg, r, L) for b, Rg in G.items()}; pr = {b: p for b, p in pr.items() if p}
            line = next((x for x in (main_line(cut[b], M, r, sp) for b in BOOKS if b in cut) if x is not None), None)
        c = DV.consensus(pr) if pr else None
        pin = DV.power(pr['pinnacle'])[0] if 'pinnacle' in pr else None
        if c or line is not None:
            out[key] = dict(fx=fid, k=r['k'], fair=round(c[0], 4) if c else None, pin=round(pin, 4) if pin else None, books=sorted(pr), line=line)
    return out

def main():
    if not O.KEY: sys.exit('ODDSPAPI_API_KEY not set')
    H = json.load(gzip.open(HF, 'rt')) if os.path.exists(HF) else {}
    C = json.load(gzip.open(OUT, 'rt')) if os.path.exists(OUT) else {'rows': {}, 'fixtures': {}}
    M = json.load(gzip.open(f"{APP}/data/op_markets.json.gz", 'rt'))
    try: names = json.load(open(f"{APP}/data/odds/op/players.json"))['ids']
    except (OSError, ValueError, KeyError): names = {}
    lo, hi = NOW - dt.timedelta(days=MAX_AGO_D), NOW - dt.timedelta(hours=MIN_AGO_H)
    todo = {}
    for key, r in H.items():
        if not r.get('op') or key in C['rows'] or not r.get('k'): continue
        if r['op'] in C['fixtures'] and C['fixtures'][r['op']].get('v', 1) >= VER: continue   # fetched by this version already
        if lo <= ts(r['k']) <= hi: todo.setdefault(r['op'], []).append((key, r))
    print('closing lines: games to fetch', len(todo), '| rows', sum(len(v) for v in todo.values()), flush=True)
    n = got = 0
    for fid, R in sorted(todo.items(), key=lambda kv: min(r['k'] for _, r in kv[1])):
        if time.time() - T0 > DEADLINE: print('deadline reached;', len(todo) - n, 'games wait for the next run'); break
        for _ in range(10):   # a live sweep (op_live.py) holds the key: let it finish first
            try: L = json.load(open(O.LOCK))
            except (OSError, ValueError): break
            if L.get('owner') != 'op_live' or ts(L['until']) < dt.datetime.now(dt.timezone.utc): break
            print('op_live holds the key; waiting'); time.sleep(60)
        try: rows = fixture(fid, R, M, names)
        except Exception as ex:
            print('skipping', fid, type(ex).__name__, ex)
            if 'RESTRICTED' in str(ex): break
            if 'REQUEST_LIMIT_EXCEEDED' in str(ex):   # nothing is marked fetched, so the next runs pick these games up (10 days)
                print('::warning::closing lines: OddsPapi monthly requests used up;', len(todo) - n, 'games wait for the next run'); break
            continue
        C['rows'].update(rows); C['fixtures'][fid] = dict(made=NOW.isoformat(timespec='minutes'), n=len(rows), v=VER); n += 1; got += len(rows)
    old = (NOW - dt.timedelta(days=KEEP_D)).isoformat()
    C['rows'] = {k: v for k, v in C['rows'].items() if v.get('k', '9') >= old}
    C['fixtures'] = {k: v for k, v in C['fixtures'].items() if v.get('made', '9') >= old}
    C['made'] = NOW.isoformat(timespec='minutes')
    os.makedirs(os.path.dirname(OUT), exist_ok=True); json.dump(C, gzip.open(OUT, 'wt'), separators=(',', ':'))
    print('closing lines:', n, 'games fetched (free),', got, 'rows closed | stored', len(C['rows']))

if __name__ == '__main__':
    main()
