"""Rule cards (J 2026-12-18, stats-guide gap 2): before a rule is trusted, write down what it should earn and how many bets
it needs to prove it, then track it against that. Write-up: https://claude.ai/artifact/GtGqQFj25M8oe5g2ksqNiE

For every angle in angles.json (19 watchlist angles + A04e):
  REGISTERED once, then frozen (pre-registration: the plan can't be bent to fit later results)
    research_roi, se      measured ROI and its standard error (from the 95% range)
    tau                   how much true ROIs differ between ideas of this sport (selection_tau.json; step 5 estimates it)
    mu                    where an average idea of this sport lands (about -2%: most ideas don't beat the vig)
    planned_roi           research ROI shrunk for having been picked from many ideas: mu + (roi - mu) x tau^2 / (tau^2 + se^2)
                          (<= 0 means: after shrinkage we don't expect it to win; it stays a flag, no bet count can confirm it)
    price, s              typical price and the spread of one bet's result per unit at that price
    n50, n80              bets to reach t 2.33 at 50% / 80% power if the planned ROI is true
    old_bets_to_confirm   what angles.json said before (raw ROI, 50% power) - kept to show the difference
  LIVE, recomputed each run from history/track.json (paper tracking at the first price seen)
    n, units, roi, t_day (dates pooled), clv and its t_day, bets per week, date n80 is reached at that pace
    verdict: 'too early' (< n80 / 4) | 'on plan' | 'behind plan' (live ROI t_day vs planned <= -2) | 'reached n80'

python3 models/angles/cards.py [--reregister ANGLE]  -> models/angles/cards.json (frozen plans) + app/data/rule_cards.json"""
import json, os, sys, math, statistics, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(f"{HERE}/../.."); APP = f"{ROOT}/app/data"
sys.path.insert(0, f"{ROOT}/models/pricing/shared")
import evidence as EV
NOW = dt.datetime.now(dt.timezone.utc)
jl = lambda p, d=None: json.load(open(p)) if os.path.exists(p) else d
A = jl(f"{HERE}/angles.json")['angles']; TR = jl(f"{HERE}/history/track.json", {}) or {}
CARDS_F = f"{HERE}/cards.json"; CARDS = jl(CARDS_F, {}) or {}
TAU = jl(f"{ROOT}/models/pricing/shared/selection_tau.json", {}) or {}
TAU_DEFAULT = 0.0193    # all-sport tau (selection_tau.json "all") for a sport missing from the file

def register(k, a, live):
    r = a['research']; lo, hi = r['ci']; se = EV.se_from_ci(lo, hi)
    ts = TAU.get('sports', {}).get(a['sport'], {}); t = ts.get('tau', TAU_DEFAULT); mu = ts.get('mu', 0.0)
    pr = [x['first']['price'] for x in live if x.get('first', {}).get('price') is not None]
    price = statistics.median(pr) if a['market'] == 'ml' and pr else -110
    planned = EV.shrink(r['roi'], se, t, mu); s = EV.sd_unit(EV.dec(price), max(planned, 0))
    return dict(registered=NOW.strftime('%Y-%m-%d'), sport=a['sport'], market=a['market'], name=a.get('name') or a['rule'][:60],
                tier=a.get('tier', 'watchlist'), research_n=r['n'], research_roi=r['roi'], se=round(se, 4), tau=t, mu=mu,
                tau_src='selection_tau.json' if a['sport'] in TAU.get('sports', {}) else 'provisional default',
                planned_roi=round(planned, 4), price=price, s=round(s, 3),
                n50=EV.n_needed(planned, s, z_b=0), n80=EV.n_needed(planned, s), old_bets_to_confirm=r.get('bets_to_confirm'))

def live_stats(c, live):
    g = [x for x in live if 'units' in x]
    days = lambda xs: [x['k'][:10] for x in xs]
    out = dict(n=len(g), units=round(sum(x['units'] for x in g), 2), roi=round(sum(x['units'] for x in g) / len(g), 4) if g else None,
               roi_ev=EV.tstat([x['units'] for x in g], days(g)))
    cl = [x for x in g if x.get('clv_prob') is not None]
    out.update(clv=round(sum(x['clv_prob'] for x in cl) / len(cl), 4) if cl else None, clv_ev=EV.tstat([x['clv_prob'] for x in cl], days(cl)))
    # is the live record consistent with the plan? t of (live ROI - planned ROI) with the plan's spread per bet
    if g and c['planned_roi'] is not None and len(g) >= 2:
        out['t_vs_plan'] = round((out['roi'] - c['planned_roi']) / (c['s'] / math.sqrt(len(g))), 2)
    first = min((x['k'] for x in live), default=None)
    if first and g:
        wk = max((NOW - dt.datetime.fromisoformat(first.replace('Z', '+00:00'))).days / 7, 1)
        out['per_week'] = round(len(g) / wk, 1)
        if c['n80'] and out['per_week'] > 0:
            yrs = max(c['n80'] - len(g), 0) / out['per_week'] / 52.18
            # seasonal angles (bowls, playoffs) fire a few weeks a year, so this pace overstates them: read it as a rough bound
            out['n80_eta'] = 'more than 20 years at this pace' if yrs > 20 else (NOW + dt.timedelta(weeks=yrs * 52.18)).strftime('%Y-%m-%d')
    n80 = c['n80'] or 0
    out['verdict'] = ('no plan (planned ROI <= 0)' if not n80 else 'reached n80' if len(g) >= n80
                      else 'behind plan' if (out.get('t_vs_plan') or 0) <= -2 else 'too early' if len(g) < n80 / 4 else 'on plan')
    return out

def main():
    rereg = sys.argv[sys.argv.index('--reregister') + 1] if '--reregister' in sys.argv else None
    rows = []
    for k, a in A.items():
        live = [t for t in TR.values() if t['angle'] == k]
        if k not in CARDS or rereg in (k, 'ALL'): CARDS[k] = register(k, a, live)
        c = CARDS[k]; rows.append(dict(angle=k, **c, live=live_stats(c, live)))
    json.dump(CARDS, open(CARDS_F, 'w'), indent=1)
    json.dump(dict(made=NOW.strftime('%Y-%m-%d %H:%M UTC'),
                   note=('Each rule\'s plan is written once and frozen. planned ROI = research ROI shrunk for being picked from many ideas; '
                         'n80 = bets needed to show it at t 2.33 with 80% power. Live results are paper-tracked at the first price seen. '
                         't_vs_plan <= -2 = the live record is hard to square with the plan.'),
                   rows=rows), open(f"{APP}/rule_cards.json", 'w'), separators=(',', ':'))
    for r in rows:
        L = r['live']; roi = '-' if L['roi'] is None else f"{L['roi']:+.1%}"
        print(f"{r['angle']:11} plan {r['planned_roi']:+.1%} (research {r['research_roi']:+.1%}, tau {r['tau']}) n80 {r['n80']} (old {r['old_bets_to_confirm']}) | live {L['n']} {roi} t_day {L['roi_ev']['t_day']} {L['verdict']} {L.get('n80_eta', '')}")

if __name__ == '__main__':
    main()
