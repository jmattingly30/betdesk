"""Player props vs the closing line, rebuilt every morning for free (J 2026-12-04: "implement both", item 2).

python3 models/pricing/props_close.py -> app/data/props_vs_close.json (the full desk's report card, Models > summary)

Before: models/oddspapi/props_vs_close.py built this once from a Jan-Oct backtest and saved OddsPapi snapshots; the file
had not changed since 2026-10-28. Now it comes from the price check's own graded props (history/graded.json.gz, written by
grade.py each morning), so it grows every day at no cost. Same layout the desk reads: by = [{sp, stat, n, ll_ours,
ll_book, bets_over, beat_close_over, clv_over, bets_under, beat_close_under, clv_under}].

  n          graded props (one per player, stat, line and game; pushes left out)
  ll_ours    log loss of our chance at the line we first saw (lower = better)
  ll_book    log loss of the books' no-vig chance at kickoff at that same line: the true close (closes.py, Pinnacle-weighted)
             where we have it, else our last pregame snapshot when the line had not moved
  bets_*     props our own number had at 5%+ EV at the first price (the old file's "would have flagged at the open")
  beat_close share of those whose first price beat the close; clv_* = mean CLV (true close first, else the snapshot)
A sport and stat with fewer than MIN_N graded props keeps the old backtest row (src 'backtest') until it has enough.
"""
import json, os, gzip, math, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(f"{HERE}/../.."); OUT = f"{ROOT}/app/data/props_vs_close.json"
GF = f"{HERE}/history/graded.json.gz"
MIN_N, EV_MIN = 50, 0.05
NOW = dt.datetime.now(dt.timezone.utc)

def dec(a): return 1 + (a / 100 if a > 0 else 100 / -a)
def ll(p, y): p = min(max(p, 1e-6), 1 - 1e-6); return -math.log(p if y else 1 - p)
def mean(x): return round(sum(x) / len(x), 4) if x else None

def summary(R):
    """one row of the desk table from graded prop rows"""
    pairs = []
    for r in R:
        book = r.get('tclose_fair')
        if book is None and r.get('close_line') == r.get('line'): book = r.get('close_fair')
        if r.get('ours') is None or book is None: continue
        y = r['res'] == 'W'; pairs.append((ll(r['ours'], y), ll(book, y)))
    out = dict(n=len(R), ll_ours=mean([a for a, _ in pairs]), ll_book=mean([b for _, b in pairs]), n_ll=len(pairs))
    for side in ('Over', 'Under'):
        B = [r for r in R if r['side'] == side and r.get('ours') is not None and r['ours'] * dec(r['price']) - 1 >= EV_MIN]
        c = [r['tclv'] if r.get('tclv') is not None else r.get('clv') for r in B]; c = [x for x in c if x is not None]
        lo = side.lower()
        out[f'bets_{lo}'] = len(B); out[f'beat_close_{lo}'] = round(sum(x > 0 for x in c) / len(c), 3) if c else None; out[f'clv_{lo}'] = mean(c)
    return out

def main():
    old = json.load(open(OUT)) if os.path.exists(OUT) else {}
    # the Jan-Oct backtest rows are kept inside the file (once) as the fallback for thin sports and stats
    back = old.get('backtest') if 'backtest' in old else [dict(r, src='backtest') for r in old.get('by') or []]
    bwin = old.get('backtest_window') or old.get('window')
    G = json.load(gzip.open(GF, 'rt')) if os.path.exists(GF) else []
    P = [r for r in G if r.get('market') == 'prop' and r.get('res') in ('W', 'L')]
    seen, U = set(), []
    for r in sorted(P, key=lambda r: r['side'] != 'Over'):   # one row per prop: the Over when both sides were priced
        k = r['key'].rsplit('|', 1)[0] if r['key'].endswith(('|Over', '|Under')) else r['key']
        if k not in seen: seen.add(k); U.append(r)
    live = {}
    for r in U:
        live.setdefault((r['sp'], 'All'), []).append(r); live.setdefault((r['sp'], r.get('stat')), []).append(r)
    # the snapshot-row stats were picked one per prop; the bets columns need both sides, so they use every graded row
    both = {}
    for r in P: both.setdefault((r['sp'], 'All'), []).append(r); both.setdefault((r['sp'], r.get('stat')), []).append(r)
    rows, used_back = [], 0
    keys = sorted(set(live) | {(b['sp'], b['stat']) for b in back}, key=lambda k: (k[0], k[1] != 'All', k[1] or ''))
    for sp, stat in keys:
        R = live.get((sp, stat)) or []
        if len(R) >= MIN_N:
            s = summary(R); s.update({k: v for k, v in summary(both[(sp, stat)]).items() if k.startswith(('bets_', 'beat_', 'clv_'))})
            rows.append(dict(sp=sp, stat=stat, src='live', **s))
        else:
            b = next((x for x in back if x['sp'] == sp and x['stat'] == stat), None)
            if b: rows.append(dict(b, src='backtest', live_n=len(R))); used_back += 1
    d = [r['d'] for r in U]
    json.dump(dict(made=NOW.strftime('%Y-%m-%dT%H:%M+00:00'),
                   window=f"{min(d)}..{max(d)}" if d else '', backtest_window=bwin,
                   note=(f"Live: the price check's graded props ({len(U)} so far), our chance at the first line we saw vs the books' "
                         f"no-vig close at kickoff (Pinnacle, DraftKings, FanDuel from OddsPapi's free history; last pregame snapshot "
                         f"where that is missing). Sport/stat with under {MIN_N} graded props: the {bwin} backtest row ({used_back} rows)."),
                   by=rows, backtest=back), open(OUT, 'w'), separators=(',', ':'))
    print('props vs close:', len(U), 'graded props |', sum(r['src'] == 'live' for r in rows), 'live rows,', used_back, 'backtest rows')

if __name__ == '__main__':
    main()
