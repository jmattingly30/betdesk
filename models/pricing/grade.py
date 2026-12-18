"""Grade the price check (J 2026-11-25, desk simplification step 2). Reads history/priced.json.gz (every priced row, Pass
included: first snapshot = when the bet first showed, last = the last pregame snapshot, our stand-in for the close) and
grades each finished one at its FIRST line and price, the way J would have bet it.

  result   W / L / P at the first line; units at the first price (1 unit risked)
  clv      first price's payout x the books' no-vig chance at the last pregame snapshot - 1 (same line only; a line that moved
           shows clv_pts instead: points gained, games only)
  tclv     the same against the TRUE close (history/closes.json.gz from closes.py: OddsPapi's free price history at kickoff,
           Pinnacle-weighted no-vig at our first line); tclv_pts = points vs the main closing line (J 2026-12-04)
  buckets  rule_test  sp|stat|new or old: Bets under the 2026-12-07 per-stat prop rule vs the rule before it, same props
           staked     sp|market, rows first labelled Bet (feeds auto-demote: 50+ bets, ROI -5% or worse, CLV under +1%)
           label      sp|market|label
           conf       All|N and sp|N, the 1-5 confidence rating on Bets and Leans
           guard      guard|would_be (far, long, off_line, one_sided, far_proj) - J: grade what the guards hold back
           big_dog    sp|market|label for big underdogs
           timing     sp|market|open/close
  stated vs realized: mean EV we showed vs ROI, per bucket
  evidence units_ev / clv_ev / tclv_ev per bucket: sd per bet, t, t_day (bets on one date pooled) and days (J 2026-12-18).
           CLV wobbles far less than results, so its t reaches 2 in dozens of bets where results need hundreds

python3 models/pricing/grade.py -> models/pricing/history/grade.json + app/data/price_grades.json (the monitor reads it, step 3)
Finals: nflverse / sportsdataverse schedules (as models/grading/grade.py), NHL schedule, MLB finals history.
Props: player box scores through models/grading/grade.py results()."""
import json, os, sys, gzip, io, math, urllib.request, datetime as dt
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(f"{HERE}/../.."); APP = f"{ROOT}/app/data"
sys.path.insert(0, f"{ROOT}/models/grading"); sys.path.insert(0, f"{ROOT}/models/pricing/shared")
import grade as G          # models/grading/grade.py: finals(), fetch(), results() (its main is guarded)
import devig as DV
HF, OUT, CF = f"{HERE}/history/priced.json.gz", f"{HERE}/history/grade.json", f"{HERE}/history/closes.json.gz"
NHL_SCHED = 'https://github.com/sportsdataverse/sportsdataverse-data/releases/download/nhl_schedules/nhl_schedule_2027.parquet'
NOW = dt.datetime.now(dt.timezone.utc)

def nhl_finals():
    try:
        with urllib.request.urlopen(NHL_SCHED, timeout=90) as r: s = pd.read_parquet(io.BytesIO(r.read()))
    except Exception as e:
        print('NHL finals not available:', e); return {}
    s = s[s.game_state.isin(['OFF', 'FINAL'])]
    return {str(int(g)): (float(h), float(a)) for g, h, a in zip(s.game_id, s.home_score, s.away_score)}

def game_result(r, y):
    """W/L/P at the FIRST line for a game row; y = (home, away)"""
    yh, ya = y; f = r['first']; line = f['line']
    if r['market'] == 'spread': v = (yh - ya if r['side'] == 'home' else ya - yh) + line
    elif r['market'] == 'total': v = (yh + ya - line) if r['side'] == 'Over' else (line - yh - ya)
    else: v = (yh - ya) if r['side'] == 'home' else (ya - yh)
    return 'W' if v > 0 else 'L' if v < 0 else 'P'

def prop_result(r, RES):
    res = RES.get(r['sp'], {}); n = r['player'] + (' (G)' if r['sp'] == 'NHL' and r['stat'] == 'saves' else '')
    gk = (r.get('d') or '')[:10] if r['sp'] == 'NBA' else str(r['game'])
    v = res.get((gk, r['team'], n), {}).get(r['stat'])
    if v is None: return None, None
    L = r['first']['line']
    return ('P' if v == L else 'W' if (v > L) == (r['side'] == 'Over') else 'L'), v

def clv(r):
    """(price CLV, points CLV): first price vs the last pregame snapshot's fair chance at the same line"""
    f = r['first']
    if r.get('made') == f.get('made'): return None, None          # only one snapshot: no later market seen
    if r['line'] == f['line'] and r.get('fair') is not None:
        return round(DV.dec_from_am(f['price']) * r['fair'] - 1, 4), None
    if r['market'] in ('spread', 'total') and r['line'] is not None and f['line'] is not None:
        return None, pts(r, f['line'], r['line'])                # a later line we'd need to lay more / get less = we beat it
    return None, None

def pts(r, first, close):
    """points gained vs a later line: higher is better for a spread side and an Under, lower for an Over (fixed 2026-12-04:
    Overs had the sign flipped)"""
    return round((close - first) if r['side'] == 'Over' else (first - close), 2)

def true_close(r, T):
    """CLV against the real close (closes.py: OddsPapi's free price history at kickoff, Pinnacle/DraftKings/FanDuel) at the
    first line: (tclv, tclv_pts, close row)"""
    c = T.get(r['_k'])
    if not c: return None, None, None
    f = r['first']; tc = round(DV.dec_from_am(f['price']) * c['fair'] - 1, 4) if c.get('fair') else None
    tp = pts(r, f['line'], c['line']) if r['market'] in ('spread', 'total') and c.get('line') is not None and f.get('line') is not None else None
    return tc, tp, c

def tstat(xs, ds):
    """Evidence size for a list of per-bet values xs (CLV or units) with their game dates ds (J 2026-12-18, stats-guide gaps).
    sd = spread of one bet; t = mean / (sd / sqrt n), the plain t-stat; t_day = the same with bets on one date pooled
    (cluster-robust: bets on the same night share shocks, so they are not independent); days = number of dates.
    Read t_day first. |t_day| 2+ = unlikely to be luck for ONE pre-chosen bucket; after picking among many, ask for 3+."""
    x = np.array(xs, float); n = len(x)
    if n < 2: return dict(sd=None, t=None, t_day=None, days=len(set(ds)))
    m, sd = x.mean(), x.std(ddof=1)
    t = m / (sd / math.sqrt(n)) if sd > 0 else None
    g = {}
    for v, d in zip(x - m, ds): g[d] = g.get(d, 0.0) + v
    G = len(g); v_cl = sum(s * s for s in g.values()) / n ** 2 * (G / (G - 1)) if G > 1 else 0.0
    t_day = m / math.sqrt(v_cl) if v_cl > 0 else None
    r = lambda v: round(float(v), 2) if v is not None else None
    return dict(sd=round(float(sd), 4), t=r(t), t_day=r(t_day), days=G)

def agg(R):
    w, l, p = (sum(x['res'] == s for x in R) for s in 'WLP'); risk = w + l; u = sum(x['u'] for x in R)
    c = [x['clv'] for x in R if x['clv'] is not None]; cp = [x['clv_pts'] for x in R if x['clv_pts'] is not None]
    tc = [x['tclv'] for x in R if x.get('tclv') is not None]; tp = [x['tclv_pts'] for x in R if x.get('tclv_pts') is not None]
    return dict(n=len(R), w=w, l=l, p=p, units=round(u, 2), roi=round(u / risk, 4) if risk else None,
                ev=round(float(np.mean([x['ev'] for x in R])), 4), clv=round(float(np.mean(c)), 4) if c else None, nclv=len(c),
                clv_pts=round(float(np.mean(cp)), 2) if cp else None,
                # true close (closes.py): CLV vs the kickoff no-vig price, share that beat it, points vs the main closing line
                tclv=round(float(np.mean(tc)), 4) if tc else None, ntclv=len(tc), beat_tclose=round(sum(x > 0 for x in tc) / len(tc), 3) if tc else None,
                tclv_pts=round(float(np.mean(tp)), 2) if tp else None,
                # evidence size (J 2026-12-18): spread, t and date-clustered t for results, CLV and true-close CLV
                units_ev=tstat([x['u'] for x in R if x['res'] != 'P'], [x['d'] for x in R if x['res'] != 'P']),
                clv_ev=tstat(c, [x['d'] for x in R if x['clv'] is not None]),
                tclv_ev=tstat(tc, [x['d'] for x in R if x.get('tclv') is not None]))

def main():
    H = json.load(gzip.open(HF, 'rt')) if os.path.exists(HF) else {}
    if not H: print('no priced history yet'); return
    T = (json.load(gzip.open(CF, 'rt')) if os.path.exists(CF) else {}).get('rows') or {}   # true closes (closes.py)
    sps = {r['sp'] for r in H.values()}
    FIN = {sp: (nhl_finals() if sp == 'NHL' else G.finals(sp)) for sp in sps if sp in ('NFL', 'NBA', 'CFB', 'CBB', 'MLB', 'NHL')}
    RES = {}
    for sp in ('NFL', 'NBA', 'NHL'):
        if any(r['sp'] == sp and r['market'] == 'prop' for r in H.values()): RES[sp] = G.results(sp, G.fetch(sp))
    rows, pending = [], 0
    # auto-settle (J 2026-12-05): actual result per priced bet key, so the owner desk can settle a logged bet at the
    # line and price the person actually got (it settles from the actuals, not from our first-line W/L)
    SETTLE = {}
    for key, r in H.items():
        f = r.get('first') or {}
        if f.get('price') is None or f.get('line') is None and r['market'] != 'ml': continue
        if r['market'] == 'prop': res, act = prop_result(r, RES)
        else:
            y = FIN.get(r['sp'], {}).get(str(r['game'])); res, act = (game_result(r, y), list(y)) if y else (None, None)
        if act is not None and '|off_line' not in key and '|long' not in key and r['k'][:10] >= (NOW - dt.timedelta(days=21)).strftime('%Y-%m-%d'):
            SETTLE[key] = dict(act=act)
        if res is None:
            pending += dt.datetime.fromisoformat(r['k'].replace('Z', '+00:00')) > NOW - dt.timedelta(days=4); continue
        d = DV.dec_from_am(f['price']); u = {'W': d - 1, 'L': -1.0, 'P': 0.0}[res]; c, cp = clv(r)
        tc, tp, tr = true_close(dict(r, _k=key), T)
        rows.append(dict(key=key, sp=r['sp'], market=r['market'], stat=r.get('stat'), side=r['side'], d=r['k'][:10], label=f.get('label'),
                         would_be=f.get('would_be') or f.get('label'), guards=f.get('guards') or [], big_dog=bool(r.get('big_dog')), timing=f.get('timing'),
                         line=f['line'], price=f['price'], ours=f.get('ours'), fair=f.get('fair'), trusted=f.get('trusted'), trust=f.get('trust'),
                         ev=f.get('ev') or 0.0, conf=f.get('conf', r.get('conf')), close_fair=r.get('fair'), close_line=r.get('line'), close_ours=r.get('ours'),
                         res=res, act=act, u=round(u, 3), clv=c, clv_pts=cp, tclv=tc, tclv_pts=tp, tclose_fair=(tr or {}).get('fair'),
                         tclose_pin=(tr or {}).get('pin'), tclose_line=(tr or {}).get('line'), prev=f.get('prev')))
    B = {'staked': {}, 'label': {}, 'guard': {}, 'big_dog': {}, 'timing': {}, 'conf': {}, 'rule_test': {}}
    def add(kind, k, x): B[kind].setdefault(k, []).append(x)
    for x in rows:
        if x['label'] == 'Bet': add('staked', f"{x['sp']}|{x['market']}", x)
        add('label', f"{x['sp']}|{x['market']}|{x['label']}", x)
        for g in x['guards']:
            if x['would_be'] != 'Pass': add('guard', f"{g}|{x['would_be']}", x)
        if x['big_dog']: add('big_dog', f"{x['sp']}|{x['market']}|{x['would_be']}", x)
        if x['timing']: add('timing', f"{x['sp']}|{x['market']}|{x['timing']}", x)
        # old vs new prop rule (J 2026-12-07): the same props priced both ways; Bets under each rule, per stat and all together
        if x.get('prev'):
            for who, lab in (('new', x['label']), ('old', x['prev'].get('label'))):
                if lab == 'Bet': add('rule_test', f"{x['sp']}|{x['stat']}|{who}", x); add('rule_test', f"{x['sp']}|all|{who}", x)
        # confidence rating (J 2026-11-25): do 5s beat 3s? all sports together, then by sport; unstaked guarded rows left out
        if x['conf'] and not x['guards']: add('conf', f"All|{x['conf']}", x); add('conf', f"{x['sp']}|{x['conf']}", x)
    out = dict(made=NOW.strftime('%Y-%m-%d %H:%M UTC'), graded=len(rows), pending=pending,
               **{k: {kk: agg(v) for kk, v in sorted(d.items())} for k, d in B.items()})
    json.dump(out, open(OUT, 'w'), indent=1)
    # graded rows for the refit (trust needs every row with its snapshot chances) and the monitor
    json.dump(rows, gzip.open(f"{HERE}/history/graded.json.gz", 'wt'), separators=(',', ':'))
    json.dump(dict(out, rows=sorted(rows, key=lambda x: x['d'], reverse=True)[:400]), open(f"{APP}/price_grades.json", 'w'), separators=(',', ':'))
    json.dump(dict(made=NOW.strftime('%Y-%m-%d %H:%M UTC'), note='act = [home, away] final score for game bets, the stat value for props',
                   rows=SETTLE), open(f"{APP}/settled.json", 'w'), separators=(',', ':'))
    print('price check graded', len(rows), 'pending', pending, 'settle keys', len(SETTLE))
    for k, v in out['staked'].items(): print(' Bet', k, v)
    for k, v in out['guard'].items(): print(' guard', k, v)
    for k, v in out['rule_test'].items(): print(' rule test', k, v)

if __name__ == '__main__':
    main()
