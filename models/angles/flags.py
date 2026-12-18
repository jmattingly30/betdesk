"""Watchlist angle flags (J 2026-12-16: "send all the watchlist edges to the desk as things to flag").

python3 models/angles/flags.py [nflverse games.csv]     (run from the repo root, after models/angles/news.py and price.py)

2026-12-18 (J: "Push that to the bet desk"): also A04e, the NBA opener-total edge, the one Confirmed idea of the NBA edge
analysis. It is opener-only: shown only while a book still offers the opening total or better, tracked at that number.

The 19 Watchlist ideas from the CFB + NFL postseason screen (models/angles/angles.json, with the research numbers) are
checked against every upcoming CFB / NFL game the price check sees (app/data/priced_bets.json). A flag is attention only:
it never changes a label, stake or confidence 1-5, because none of these ideas passed the 10% false-discovery cut.

Status of a flag:
  on         the rule is met from data (schedule, lines, talent, records, forecast, projected starting QB, desk pick)
  check      the rule rests on a news headline the sweep found; read it before acting (keyword matching is not proof)
  confirmed  a 'check' flag whose team is listed in models/angles/confirm.json, or whose headline says it outright
             ("Jake Dickert won't coach Wake Forest in CFP")

Paper tracking: every flag is written to models/angles/history/track.json the first time it appears, with the best
Colorado line and price at that moment, then its last pregame line (for closing line value, CLV) and the final result.
Graded at the FIRST price seen, 1 unit, like the research. Results by angle and status go into angle_flags.json.

Writes app/data/angle_flags.json (the desk reads it)."""
import os, sys, re, json, datetime as dt, urllib.request, gzip, time
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__)); APP = f"{ROOT}/app/data"
NOW = dt.datetime.now(dt.timezone.utc)
API = 'https://site.api.espn.com/apis/site/v2/sports/football'
def jl(p, d=None):
    try: return json.load(open(p))
    except Exception: return d
def ts(s):
    try: return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    except Exception: return None
def get(url):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'betdesk-angles/1.0', 'Accept-Encoding': 'gzip'})
            with urllib.request.urlopen(req, timeout=30) as r:
                b = r.read(); return json.loads(gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b)
        except Exception as e:
            if i == 2: print('  fetch failed', url[:100], e); return None
            time.sleep(2 * (i + 1))
def dec(a): a = float(a); return 1 + a / 100 if a > 0 else 1 + 100 / -a

A = jl(f"{HERE}/angles.json")['angles']
P = jl(f"{APP}/priced_bets.json", {})
NS = jl(f"{APP}/news_sweep.json", {}) or {}
CONF = jl(f"{HERE}/confirm.json", {}) or {}
TRACK_F = f"{HERE}/history/track.json"; TR = jl(TRACK_F, {}) or {}
SEASON = NOW.year if NOW.month >= 6 else NOW.year - 1

# ---------------------------------------------------------------- prices on the desk's game row ----
# books[name] = [home spread, home price, away price, total, over price, under price, home ML, away ML]
def best(g, market, side):
    """best Colorado price for this side AT the desk's consensus line (the line most books show), so a flag isn't
    tracked at an off-market half point bought with extra juice; moneylines = best price"""
    li, pi, sg = {('spread', 'home'): (0, 1, 1), ('spread', 'away'): (0, 2, -1), ('total', 'Over'): (3, 4, 1), ('total', 'Under'): (3, 5, 1),
                  ('ml', 'home'): (None, 6, 1), ('ml', 'away'): (None, 7, 1)}[(market, side)]
    rows = []
    for b, x in (g.get('books') or {}).items():
        if b == 'Pinnacle' or len(x) <= pi or x[pi] is None: continue
        if li is not None and x[li] is None: continue
        rows.append((b, None if li is None else sg * x[li], x[pi]))
    if not rows: return None
    if li is not None:
        from collections import Counter
        c = Counter(r[1] for r in rows); top = max(c.values()); cons = [L for L, n in c.items() if n == top]
        ref = (g.get('spread') if market == 'spread' else g.get('total'))
        ref = None if ref is None else (sg * ref if market == 'spread' else ref)
        L0 = min(cons, key=lambda L: abs(L - ref)) if ref is not None else cons[0]
        rows = [r for r in rows if r[1] == L0]
    b, L, pr = max(rows, key=lambda r: dec(r[2]))
    return dict(line=L, price=pr, book=b)

def pin_line(g, market, side):
    x = (g.get('books') or {}).get('Pinnacle')
    if not x: return None
    if market == 'spread': return None if x[0] is None else (x[0] if side == 'home' else -x[0])
    if market == 'total': return x[3]
    return x[6] if side == 'home' else x[7]

def desk_picks(sp, gid):
    """the desk's Bet / Lean rows for this game (the research 'model picks' = the desk rule, Lean or better)"""
    R = (P.get('bets') or []) + (P.get('started_bets') or [])
    return [r for r in R if r.get('sp') == sp and str(r.get('gid') or r.get('game')) == str(gid) and r.get('market') != 'prop' and r.get('label') in ('Bet', 'Lean')]

# ---------------------------------------------------------------- CFB inputs ----
TAL = None
def talent(name):
    global TAL
    if TAL is None:
        t = pd.read_csv(f"{ROOT}/data/cfbd/cfbd_talent.csv"); t = t[t.season == t.season.max()]
        TAL = {norm(n): v for n, v in zip(t.team, t.talent)}
    for n in alias(name):
        if norm(n) in TAL: return TAL[norm(n)]
    return None
def norm(n): return re.sub(r'[^a-z0-9]', '', str(n).lower().replace('&', 'and').replace('state', 'st'))
ALIAS = {'App State': ['Appalachian State'], 'UConn': ['Connecticut'], 'Miami': ['Miami'], 'Miami (OH)': ['Miami (OH)', 'Miami OH'],
         'Hawai\'i': ['Hawaii'], 'UMass': ['Massachusetts'], 'Southern Miss': ['Southern Mississippi'], 'UL Monroe': ['Louisiana Monroe'],
         'Sam Houston': ['Sam Houston State'], 'San José State': ['San Jose State'], 'Florida International': ['FIU']}
def alias(n): return [n] + ALIAS.get(n, [])

def cg_results():
    """this season's conference title games (ESPN, Dec 1-10): ids, teams, winners. Cached once all are final."""
    f = f"{HERE}/data/cfb_cg_{SEASON}.json"; c = jl(f)
    if c and c.get('final'): return c
    E = []   # ESPN refuses date ranges with groups=80 (HTTP 400), so one request per day
    for day in range(1, 11): E += (get(f"{API}/college-football/scoreboard?dates={SEASON}12{day:02d}&groups=80&limit=100") or {}).get('events') or []
    G = []
    for e in E:
        co = e['competitions'][0]; notes = ' '.join(n.get('headline', '') for n in co.get('notes') or [])
        if 'Championship' not in notes or (e.get('season') or {}).get('type') != 2: continue
        T = {t['homeAway']: dict(id=t['team']['id'], name=t['team'].get('location'), winner=t.get('winner'), score=t.get('score')) for t in co['competitors']}
        G.append(dict(id=e['id'], k=e['date'], note=notes, done=bool(e['status']['type'].get('completed')), **T))
    if not G: return c or dict(games=[], final=False)
    c = dict(games=G, final=all(g['done'] for g in G) and NOW.month == 12 and NOW.day > 10)
    json.dump(c, open(f, 'w'), indent=1); return c

def reg_meeting(cg):
    """C07: result of the regular-season meeting between the two title-game teams (ESPN team schedule, 1 request)"""
    d = get(f"{API}/college-football/teams/{cg['home']['id']}/schedule?season={SEASON}") or {}
    for e in d.get('events') or []:
        if e.get('id') == cg['id'] or (e.get('seasonType') or {}).get('type') != 2: continue
        co = e['competitions'][0]; ids = {t['team']['id']: t for t in co['competitors']}
        if cg['away']['id'] in ids and cg['home']['id'] in ids and co.get('status', {}).get('type', {}).get('completed', True):
            return 'home' if ids[cg['home']['id']].get('winner') else 'away'
    return None

# ---------------------------------------------------------------- NFL inputs ----
WARM = {'MIA', 'TB', 'JAX', 'LAC', 'LA', 'ARI', 'NO', 'ATL', 'HOU', 'DAL', 'DET', 'IND', 'LV', 'SF', 'MIN'}   # nfl_build.py: warm city or dome/closed home roof
ESPN2NV = {'WSH': 'WAS', 'LAR': 'LA'}
def nv(ab): return ESPN2NV.get(ab, ab)

def coach_po(csv):
    """N11: playoff games coached before today, per current head coach (nflverse games.csv). Cached for runs without the csv."""
    f = f"{HERE}/data/nfl_coach_po.json"
    if csv and os.path.exists(csv):
        g = pd.read_csv(csv, usecols=['season', 'game_type', 'home_team', 'away_team', 'home_coach', 'away_coach', 'gameday', 'result'])
        po = g[(g.game_type != 'REG') & g.result.notna()]
        cnt = pd.concat([po.home_coach, po.away_coach]).value_counts().to_dict()
        cur = g[(g.season == g.season.max()) & (g.game_type == 'REG')].sort_values('gameday')
        coach = {}
        for r in cur.itertuples(): coach[r.home_team] = r.home_coach; coach[r.away_team] = r.away_coach
        c = dict(made=NOW.strftime('%Y-%m-%d'), teams={t: [ch, int(cnt.get(ch, 0))] for t, ch in coach.items()})
        json.dump(c, open(f, 'w'), indent=1); return c
    return jl(f, {'teams': {}})

def wpct(rec):
    try:
        p = [int(x) for x in str(rec).split('-')]; w, l, t = (p + [0, 0, 0])[:3]
        return (w + 0.5 * t) / (w + l + t) if w + l + t else None
    except Exception: return None

# ---------------------------------------------------------------- flagging ----
def flag(out, ang, g, market, side, why, status='on', news=None, pick=None):
    a = A[ang]; team = g['h'] if side == 'home' else g['a'] if side == 'away' else side
    b = best(g, market, side) if pick is None else dict(line=pick.get('line'), price=pick.get('price'), book=pick.get('book_name'))
    out.append(dict(angle=ang, sp=g['sp'], gid=str(g['id']), matchup=f"{g['a']} @ {g['h']}", k=g['k'], market=market, side=side, team=team,
                    status=status, why=why, rule=a['rule'], caveat=a['caveat'], leak=a.get('leak', False), news=news or [],
                    line=(b or {}).get('line'), price=(b or {}).get('price'), book=(b or {}).get('book'), pin=pin_line(g, market, side)))

def news_for(team, kind):
    v = (NS.get('cfb') or {}).get(team) or {}
    return [x for x in v.get('news') or [] if kind in x['kinds']]

def confirmed(kind, team):
    for x in CONF.get(kind) or []:
        if x.get('team') == team and (not x.get('until') or x['until'] >= NOW.strftime('%Y-%m-%d')): return x
    return None

def cfb_flags(out):
    G = [g for g in P.get('games') or [] if g.get('sp') == 'CFB']
    post = {str(x['id']): x for x in (NS.get('games') or {}).get('CFB') or []}
    cg = cg_results(); cgid = {str(x['id']): x for x in cg.get('games') or []}
    losers = {(x['away'] if x['home'].get('winner') else x['home'])['name'] for x in cg.get('games') or [] if x.get('done')}
    for g in G:
        e = post.get(str(g['id'])); c = cgid.get(str(g['id']))
        if c and not c.get('done'):          # ---- conference championship ----
            for r in desk_picks('CFB', g['id']):
                if r['market'] in ('spread', 'ml'):
                    flag(out, 'C02sp' if r['market'] == 'spread' else 'C02ml', g, r['market'], r['side'], f"Desk {r['label']} in a conference title game", pick=r)
            m = reg_meeting(c)
            if m: flag(out, 'C07', g, 'spread', 'away' if m == 'home' else 'home', f"Rematch: {g['a'] if m == 'home' else g['h']} lost the regular-season meeting")
            continue
        if not e: continue                   # not a bowl / CFP game
        cfp = bool(re.search(r'Playoff|National Championship', e.get('note') or ''))
        for r in desk_picks('CFB', g['id']):
            if r['market'] == 'ml': flag(out, 'C01ml_real', g, 'ml', r['side'], f"Desk {r['label']} moneyline in {e.get('note') or 'a bowl'}", pick=r)
        if not cfp:
            th, ta = talent(g['h']), talent(g['a'])
            if th and ta and th != ta:
                lo = 'home' if th < ta else 'away'
                flag(out, 'C11', g, 'spread', lo, f"{g[lo[0]]} talent {min(th, ta):.0f} vs {max(th, ta):.0f} (247 team talent, {SEASON})")
            elif not (th and ta): print('  no talent for', g['h'] if not th else '', g['a'] if not ta else '')
        lh, la = g['h'] in losers, g['a'] in losers
        if lh != la: flag(out, 'C18', g, 'spread', 'away' if lh else 'home', f"{g['h'] if lh else g['a']} lost its conference title game")
        for kind, ang in (('coach', 'C13'), ('qb', 'C23')):
            hit = {}
            for s, t in (('home', g['h']), ('away', g['a'])):
                n = news_for(t, kind); cf = confirmed('coach_left' if kind == 'coach' else 'backup_qb', t)
                said = [x for x in n if kind == 'coach' and re.search(r"(won'?t|will not|not) (?:be )?coach", x['h'], re.I)]
                if cf or said or n: hit[s] = ('confirmed' if (cf or said) else 'check', n[:4], cf)
            for s, (st, n, cf) in hit.items():
                other = 'away' if s == 'home' else 'home'
                if other in hit and hit[other][0] == st: continue      # both sides hit at the same status: no side
                t = g['h'] if s == 'home' else g['a']
                why = (f"{t}: {cf.get('why')}" if cf else f"{t}: " + n[0]['h']) if (cf or n) else t
                flag(out, ang, g, 'spread', other, ('Head coach leaving: ' if kind == 'coach' else 'QB news: ') + why, status=st, news=n)

def nfl_flags(out):
    G = [g for g in P.get('games') or [] if g.get('sp') == 'NFL']
    board = {}
    for x in (NS.get('games') or {}).get('NFL') or []:
        board[(nv(x['away']['abbr']), nv(x['home']['abbr']))] = x
    QC = (jl(f"{ROOT}/models/team_ratings/nfl/qb_change.json", {}) or {}).get('upcoming') or {}
    CP = (coach_po(sys.argv[1] if len(sys.argv) > 1 else None) or {}).get('teams') or {}
    for g in G:
        parts = str(g['id']).split('_'); wk = int(parts[1]) if len(parts) == 4 and parts[1].isdigit() else None
        e = board.get((g['a'], g['h'])) or {}
        po = e.get('season_type') == 3 or (wk or 0) >= 19
        rnd = ({1: 'WC', 2: 'DIV', 3: 'CON', 5: 'SB'}.get(e.get('week')) if e.get('season_type') == 3 else {19: 'WC', 20: 'DIV', 21: 'CON', 22: 'SB'}.get(wk)) if po else None
        late = not po and (wk or 0) >= 17
        sp = g.get('spread')     # home handicap: negative = home favourite
        dog = None if sp in (None, 0) else ('home' if sp > 0 else 'away')
        if po:
            if rnd == 'WC' and dog: flag(out, 'N02', g, 'spread', dog, 'Wild Card underdog')
            if rnd == 'SB' and dog: flag(out, 'N05', g, 'spread', dog, 'Super Bowl underdog')
            if rnd != 'SB' and dog == 'home': flag(out, 'N06', g, 'spread', 'home', f"Home underdog in the playoffs ({g['h']} +{sp})")
            if rnd == 'WC': flag(out, 'N13WC', g, 'total', 'Under', 'Wild Card under')
            if rnd == 'SB': flag(out, 'N13SB', g, 'total', 'Under', 'Super Bowl under')
            wx = e.get('wx') or {}
            if wx.get('indoor') is False and wx.get('temp') is not None and wx['temp'] <= 35 and ((g['h'] in WARM) != (g['a'] in WARM)):
                w = 'home' if g['h'] in WARM else 'away'
                flag(out, 'N09', g, 'spread', 'away' if w == 'home' else 'home', f"Forecast {wx['temp']}°F outdoors; {g[w[0]]} is a dome/warm team")
            ch, ca = CP.get(g['h']), CP.get(g['a'])
            if ch and ca:
                if ch[1] >= 5 and ca[1] == 0: flag(out, 'N11', g, 'spread', 'home', f"{ch[0]} {ch[1]} playoff games vs {ca[0]} 0")
                if ca[1] >= 5 and ch[1] == 0: flag(out, 'N11', g, 'spread', 'away', f"{ca[0]} {ca[1]} playoff games vs {ch[0]} 0")
        if late:
            hit = False
            q = QC.get(str(g['id']))
            if q and (q[0] == 1) != (q[1] == 1):
                s = 'home' if q[0] == 1 else 'away'; hit = True
                flag(out, 'N16', g, 'spread', 'away' if s == 'home' else 'home', f"{g[s[0]]} projected to start {q[2] if s == 'home' else q[3]} after the usual starter played last week")
            wh, wa = wpct((e.get('home') or {}).get('rec')), wpct((e.get('away') or {}).get('rec'))
            if wh is not None and wa is not None:
                if wh <= 0.4 and wa >= 0.5: flag(out, 'N17', g, 'spread', 'home', f"{g['h']} {e['home']['rec']} vs {g['a']} {e['away']['rec']}"); hit = True
                if wa <= 0.4 and wh >= 0.5: flag(out, 'N17', g, 'spread', 'away', f"{g['a']} {e['away']['rec']} vs {g['h']} {e['home']['rec']}"); hit = True
            for r in desk_picks('NFL', g['id']):
                if r['market'] != 'spread': continue
                flag(out, 'N19all', g, 'spread', r['side'], f"Desk {r['label']} spread, week {wk}", pick=r)
                if hit: flag(out, 'N19', g, 'spread', r['side'], f"Desk {r['label']} spread in a resting-QB / eliminated-team game", pick=r)

# ---------------------------------------------------------------- NBA opener total (A04e, J 2026-12-18) ----
# NBA edge analysis (https://claude.ai/artifact/QyuE28dS9JPf7baXEKUM6h): our model's total 3+ points from the OPENING total,
# in games whose opening total is in the top fifth of the season's openers, made +10.1% over 979 bets (8 of 8 seasons up,
# 2025-26 held out +9.3%). It only works at the opener: graded at the closing number the same picks break even.
# So the flag shows only while some Colorado book still offers the opening number or better, and is tracked at that number.
# Openers = ESPN's recorded DraftKings open (the research source); one ESPN core request per upcoming game.
CORE = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba'
NBA_SEASON = NOW.year + 1 if NOW.month >= 8 else NOW.year          # season named by the year it ends (2026-27 = 2027)
GAP, TOP, MIN_N, FALLBACK = 3.0, 0.80, 50, 235.0                     # 235 = the research's fixed 2021-25 cut (+9.5%)
def am(z):
    try: return float(str((z or {}).get('american')).replace('EVEN', '100'))
    except Exception: return None
def nba_open(gid):
    """ESPN core odds for one game: DraftKings (else first book) open + current total with prices"""
    d = get(f"{CORE}/events/{gid}/competitions/{gid}/odds") or {}
    it = d.get('items') or []
    it = sorted(it, key=lambda x: (x.get('provider') or {}).get('name') != 'DraftKings')
    for x in it:
        o, c = x.get('open') or {}, x.get('current') or {}
        To = am(o.get('total'))
        if To is None: continue
        return dict(book=(x.get('provider') or {}).get('name'), To=To, po=am(o.get('over')), pu=am(o.get('under')),
                    Tc=x.get('overUnder'), oc=am(c.get('over')), uc=am(c.get('under')))
    return None

def nba_threshold():
    """80th percentile of this season's regular-season opening totals seen so far (cache models/angles/data/nba_openers_<season>.json,
    filled a few days at a time from ESPN; 235 until 50 games are in). The research ranked a game within its whole season,
    which knows the future; the live flag can only use games already opened, so early in the season the cut is rougher."""
    f = f"{HERE}/data/nba_openers_{NBA_SEASON}.json"; c = jl(f, {}) or {}
    c.setdefault('days', []); c.setdefault('open', {})
    start = dt.date(NBA_SEASON - 1, 10, 15); today = NOW.date(); day = start; calls = 0
    while day < today and calls < 25:                                  # at most 25 scoreboard days and 120 games a run
        k = day.strftime('%Y%m%d')
        if k not in c['days']:
            sb = get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={k}&limit=100"); calls += 1
            if sb is None: break
            for e in sb.get('events') or []:
                if (e.get('season') or {}).get('type') == 2 and str(e['id']) not in c['open']: c['open'][str(e['id'])] = None
            c['days'].append(k)
        day += dt.timedelta(days=1)
    todo = [g for g, v in c['open'].items() if v is None][:120]
    for g in todo:
        o = nba_open(g); c['open'][g] = o['To'] if o else -1
    if calls or todo: json.dump(c, open(f, 'w'), separators=(',', ':'))
    T = sorted(v for v in c['open'].values() if v and v > 0)
    if len(T) < MIN_N: return FALLBACK, len(T)
    return float(pd.Series(T).quantile(TOP)), len(T)

def nba_flags(out):
    G = [g for g in P.get('games') or [] if g.get('sp') == 'NBA' and ts(g.get('k')) and ts(g['k']) > NOW and not g.get('fs')]
    if not G: return
    M = jl(f"{ROOT}/app/data/nba_game.json", {}) or {}
    made = ts(str(M.get('made', '')).replace(' UTC', '+00:00'))
    if not made or NOW - made > dt.timedelta(hours=30): print('  NBA model older than 30 h: no A04e flags'); return
    thr, nthr = nba_threshold()
    for g in G:
        m = ((M.get('games') or {}).get(str(g['id'])) or {}).get('A') or {}
        if m.get('hs') is None or m.get('as') is None: continue
        mt = m['hs'] + m['as']
        o = nba_open(g['id'])
        if not o or o['To'] <= thr: continue
        gap = mt - o['To']
        if abs(gap) < GAP: continue
        side = 'Over' if gap > 0 else 'Under'
        # still live = a Colorado book offers the opening number or better for this side (Under: total >= opener, Over: <=)
        ok = lambda L: L is not None and (L >= o['To'] if side == 'Under' else L <= o['To'])
        pi = 4 if side == 'Over' else 5; rows = []
        for b, x in (g.get('books') or {}).items():
            if b == 'Pinnacle' or len(x) <= pi or x[pi] is None or not ok(x[3]): continue
            rows.append((b, x[3], x[pi]))
        if not rows: continue                                          # opener gone everywhere: no flag (the edge is opener-only)
        # prefer the opening number itself (the research graded that line), then the better number, then best price
        b, L, pr = max(rows, key=lambda r: (r[1] == o['To'], dec(r[2])))
        moved = '' if o['Tc'] in (None, o['To']) else f"; DraftKings now {o['Tc']}"
        opp = [r for r in desk_picks('NBA', g['id']) if r['market'] == 'total' and r['side'] != side]
        why = (f"Model total {mt:.1f} vs opening total {o['To']:g} ({o['book']}{moved}): {abs(gap):.1f} pts {'over' if gap > 0 else 'under'}. "
               f"Opener is in this season's top fifth (above {thr:.1f}, from {nthr} games). Still available: {side} {L:g} at {b}."
               + (f" The desk's price check has the {opp[0]['side']} ({opp[0]['label']}): different rule, read both." if opp else ''))
        out.append(dict(angle='A04e', sp='NBA', gid=str(g['id']), matchup=f"{g['a']} @ {g['h']}", k=g['k'], market='total', side=side, team=side,
                        status='on', why=why, rule=A['A04e']['rule'], caveat=A['A04e']['caveat'], leak=False, news=[], tier='confirmed', opener_only=True,
                        opener=dict(total=o['To'], book=o['book'], over=o['po'], under=o['pu']), model_total=round(mt, 1), gap=round(gap, 1), threshold=round(thr, 1),
                        line=L, price=pr, book=b, pin=pin_line(g, 'total', side)))

# ---------------------------------------------------------------- tracking ----
def tkey(f): return f"{f['angle']}|{f['sp']}|{f['gid']}|{f['market']}|{f['side']}"
STATUS_RANK = {'check': 0, 'on': 1, 'confirmed': 2}
def track(flags, games):
    made = NOW.strftime('%Y-%m-%d %H:%M UTC')
    for f in flags:
        k = tkey(f); t = TR.get(k)
        snap = dict(t=made, line=f['line'], price=f['price'], book=f['book'], pin=f['pin'])
        if t is None:
            if f['price'] is None: continue
            TR[k] = t = dict(angle=f['angle'], sp=f['sp'], gid=f['gid'], matchup=f['matchup'], k=f['k'], market=f['market'], side=f['side'],
                             team=f['team'], status=f['status'], why=f['why'], first=snap)
        if ts(t['k']) and ts(t['k']) > NOW:
            if f['price'] is not None: t['last'] = snap
            if STATUS_RANK[f['status']] > STATUS_RANK.get(t['status'], 0): t['status'] = f['status']; t['upgraded'] = made
    # grade: finals from the desk's started games (fs = [home, away]) or the ESPN boards in the news sweep
    fin = {(g['sp'], str(g['id'])): g['fs'] for g in games if g.get('fs')}
    for x in (NS.get('games') or {}).get('CFB') or []:
        if x.get('done'): fin.setdefault(('CFB', str(x['id'])), [int(x['home']['score']), int(x['away']['score'])])
    for x in (NS.get('games') or {}).get('NFL') or []:
        if x.get('done'):
            gid = next((str(g['id']) for g in games if g['sp'] == 'NFL' and g['a'] == nv(x['away']['abbr']) and g['h'] == nv(x['home']['abbr'])), None)
            if gid: fin.setdefault(('NFL', gid), [int(x['home']['score']), int(x['away']['score'])])
    for t in TR.values():
        if 'result' in t: continue
        fs = fin.get((t['sp'], t['gid']))
        if not fs: continue
        h, a = fs; f0 = t['first']
        if t['market'] == 'spread': v = (h - a if t['side'] == 'home' else a - h) + f0['line']
        elif t['market'] == 'total': v = (h + a - f0['line']) * (1 if t['side'] == 'Over' else -1)
        else: v = (h - a) * (1 if t['side'] == 'home' else -1)
        res = 'W' if v > 0 else 'L' if v < 0 else 'P'
        t['final'] = [h, a]; t['result'] = res; t['units'] = round(dec(f0['price']) - 1 if res == 'W' else -1.0 if res == 'L' else 0.0, 3)
        L = t.get('last') or f0
        if t['market'] in ('spread', 'total') and f0['line'] is not None and L.get('line') is not None:
            t['clv_pts'] = round((f0['line'] - L['line']) * (1 if t['market'] == 'spread' or t['side'] == 'Under' else -1), 2)
        elif t['market'] == 'ml' and L.get('price') is not None:
            t['clv_prob'] = round(1 / dec(L['price']) - 1 / dec(f0['price']), 4)
    json.dump(TR, open(TRACK_F, 'w'), indent=0, separators=(',', ':'))

def record():
    R = {}
    for t in TR.values():
        for key in (t['angle'], f"{t['angle']}|{t['status']}"):
            r = R.setdefault(key, dict(n=0, w=0, l=0, p=0, units=0.0, clv=[], open=0))
            if 'result' not in t: r['open'] += 1; continue
            r['n'] += 1; r[t['result'].lower()] += 1; r['units'] += t['units']
            if t.get('clv_pts') is not None and t['angle'] != 'A04e': r['clv'].append(t['clv_pts'])   # A04e: opener-only, CLV is not its yardstick
    for r in R.values():
        c = r.pop('clv'); r['units'] = round(r['units'], 2); r['roi'] = round(r['units'] / (r['w'] + r['l']), 3) if r['w'] + r['l'] else None
        r['clv_pts'] = round(sum(c) / len(c), 2) if c else None; r['beat_close'] = round(sum(x > 0 for x in c) / len(c), 3) if c else None
    return R

def main():
    out = []
    try: cfb_flags(out)
    except Exception as e: print('CFB angles failed:', repr(e)); out.append(None)
    try: nfl_flags(out)
    except Exception as e: print('NFL angles failed:', repr(e)); out.append(None)
    try: nba_flags(out)
    except Exception as e: print('NBA angles failed:', repr(e)); out.append(None)
    ok = None not in out; out = [f for f in out if f]
    games = P.get('games') or []
    upcoming = [f for f in out if ts(f['k']) and ts(f['k']) > NOW - dt.timedelta(hours=12)]
    track(upcoming, games)
    wx = {}
    for sp in ('CFB', 'NFL'):
        for x in (NS.get('games') or {}).get(sp) or []:
            w = x.get('wx') or {}
            if w.get('temp') is not None or w.get('indoor'): wx[f"{sp}|{x['home']['abbr']}|{x['away']['abbr']}|{x['k'][:10]}"] = w
    teams = {}
    for f in upcoming:
        if f['sp'] == 'CFB':
            for t in f['matchup'].split(' @ '):
                v = (NS.get('cfb') or {}).get(t)
                if v and v.get('news'): teams[t] = v['news'][:6]
    J = dict(made=NOW.strftime('%Y-%m-%d %H:%M UTC'), ok=ok, about=jl(f"{HERE}/angles.json")['about'], report=jl(f"{HERE}/angles.json")['report'],
             news_made=NS.get('made'), angles=A, record=record(), flags=upcoming, news=teams,
             weather={f"{x['sp']}|{x['id']}": x.get('wx') for x in []})
    # weather per desk game (NFL by team pair, CFB by ESPN id)
    W = {}
    for g in games:
        if g.get('sp') == 'CFB':
            x = next((y for y in (NS.get('games') or {}).get('CFB') or [] if str(y['id']) == str(g['id'])), None)
        elif g.get('sp') == 'NFL':
            x = next((y for y in (NS.get('games') or {}).get('NFL') or [] if nv(y['away']['abbr']) == g['a'] and nv(y['home']['abbr']) == g['h']), None)
        else: continue
        if x and x.get('wx'): W[f"{g['sp']}|{g['id']}"] = x['wx']
    J['weather'] = W
    json.dump(J, open(f"{APP}/angle_flags.json", 'w'), separators=(',', ':'), ensure_ascii=False)
    from collections import Counter
    print(f"angle flags: {len(upcoming)} ({dict(Counter(f['angle'] for f in upcoming))}); statuses {dict(Counter(f['status'] for f in upcoming))}; "
          f"tracked {len(TR)}, graded {sum('result' in t for t in TR.values())}; weather {len(W)} games")
    if not ok: sys.exit(1)

if __name__ == '__main__':
    main()
