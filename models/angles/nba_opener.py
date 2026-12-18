"""A04e, the NBA opener-total edge (NBA edge analysis 2026-12-18, https://claude.ai/artifact/QyuE28dS9JPf7baXEKUM6h).

Rule: regular season; our model's game total is 3+ points from the DraftKings OPENING total, and that opener is above the 80th
percentile of this season's opening totals so far. Side = the model's side. It works only at the opening number: graded at the
closing number the same picks break even. Used by models/pricing/price.py (J 2026-12-18: while a Colorado book offers the
opener or better, the pick is a Bet with confidence 3, overriding the price check's trust shrink and far check; the override
was tested in models/angles/README.md) and by models/angles/flags.py (the flag and paper tracking).

Free: ESPN core odds (one request per upcoming game) and the ESPN scoreboard (this season's openers, cached)."""
import os, json, gzip, time, datetime as dt, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
CORE = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba'
GAP, TOP, MIN_N, FALLBACK = 3.0, 0.80, 50, 235.0          # 235 = the research's fixed 2021-25 cut (+9.5%)
# stake: Kelly (desk's quarter Kelly) on the LOW end of the research's 95% range (+3.9% ROI), not the +10.1% centre
ROI_LOW, CONF = 0.039, 3
_cache = {}

def _get(url):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'betdesk-angles/1.0', 'Accept-Encoding': 'gzip'})
            with urllib.request.urlopen(req, timeout=30) as r:
                b = r.read(); return json.loads(gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b)
        except Exception as e:
            if i == 2: print('  fetch failed', url[:100], e); return None
            time.sleep(2 * (i + 1))

def _am(z):
    try: return float(str((z or {}).get('american')).replace('EVEN', '100'))
    except Exception: return None

def season(now): return now.year + 1 if now.month >= 8 else now.year   # named by the year it ends (2026-27 = 2027)

def opener(gid):
    """ESPN core odds for one game: DraftKings (else first book) open + current total with prices; cached per run"""
    gid = str(gid)
    if gid in _cache: return _cache[gid]
    d = _get(f"{CORE}/events/{gid}/competitions/{gid}/odds") or {}
    it = sorted(d.get('items') or [], key=lambda x: (x.get('provider') or {}).get('name') != 'DraftKings'); res = None
    for x in it:
        o, c = x.get('open') or {}, x.get('current') or {}
        To = _am(o.get('total'))
        if To is None: continue
        res = dict(book=(x.get('provider') or {}).get('name'), To=To, po=_am(o.get('over')), pu=_am(o.get('under')),
                   Tc=x.get('overUnder'), oc=_am(c.get('over')), uc=_am(c.get('under'))); break
    _cache[gid] = res; return res

def threshold(now):
    """80th percentile of this season's regular-season opening totals seen so far (cache data/nba_openers_<season>.json, filled
    up to 25 scoreboard days and 120 games a run; 235 until 50 games are in). The research ranked each game within its whole
    season, which knows the future; live can only use games already opened, so early in a season the cut is rougher."""
    if 'thr' in _cache: return _cache['thr']
    S = season(now); f = f"{HERE}/data/nba_openers_{S}.json"
    try: c = json.load(open(f))
    except Exception: c = {}
    c.setdefault('days', []); c.setdefault('open', {})
    day, today, calls = dt.date(S - 1, 10, 15), now.date(), 0
    while day < today and calls < 25:
        k = day.strftime('%Y%m%d')
        if k not in c['days']:
            sb = _get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={k}&limit=100"); calls += 1
            if sb is None: break
            for e in sb.get('events') or []:
                if (e.get('season') or {}).get('type') == 2 and str(e['id']) not in c['open']: c['open'][str(e['id'])] = None
            c['days'].append(k)
        day += dt.timedelta(days=1)
    todo = [g for g, v in c['open'].items() if v is None][:120]
    for g in todo:
        o = opener(g); c['open'][g] = o['To'] if o else -1
    if calls or todo: json.dump(c, open(f, 'w'), separators=(',', ':'))
    T = sorted(v for v in c['open'].values() if v and v > 0)
    if len(T) < MIN_N: r = (FALLBACK, len(T))
    else:
        i = TOP * (len(T) - 1); lo = int(i); r = (T[lo] + (T[min(lo + 1, len(T) - 1)] - T[lo]) * (i - lo), len(T))
    _cache['thr'] = r; return r

def edge(gid, model_total, now):
    """None, or dict(side, opener, gap, threshold, n_thr): the A04e pick for this game (before checking a book still offers it)"""
    if model_total is None: return None
    o = opener(gid)
    if not o: return None
    thr, n = threshold(now)
    if o['To'] <= thr: return None
    gap = model_total - o['To']
    if abs(gap) < GAP: return None
    return dict(side='Over' if gap > 0 else 'Under', opener=o, gap=round(gap, 1), model_total=round(model_total, 1), threshold=round(thr, 1), n_thr=n)

def live_ok(side, opener_total, line):
    """the opening number or better for this side is still on offer (Under: same or higher total; Over: same or lower)"""
    return line is not None and (line >= opener_total if side == 'Under' else line <= opener_total)
