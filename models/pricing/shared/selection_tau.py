"""How much do true ROIs really differ between betting ideas, per sport? (J 2026-12-18, stats-guide gap 4)

From the six-sport edge analysis idea log (every idea tested, kept or not, n >= 30): each idea has a measured ROI and a
standard error se (from its 95% range). The spread of measured ROIs = real differences (tau^2) + noise (se^2).
DerSimonian-Laird random-effects estimate:
    w_i = 1 / se_i^2,  mu = sum(w roi) / sum(w),  Q = sum(w (roi - mu)^2)
    tau^2 = max(0, (Q - (k - 1)) / (sum w - sum w^2 / sum w))
mu = where an average idea lands (about -2%: most ideas don't beat the vig). A new rule's planned ROI is then
    mu + (roi - mu) x tau^2 / (tau^2 + se^2)
tau is floored at TAU_FLOOR: a tau of 0 would say no idea can ever differ from the average, which no sample of ~130
overlapping ideas can prove. Sports with no idea log yet (NHL, MLB) use the all-sport value until theirs lands.
Caveat: ideas overlap (one idea's bets are often a subset of another's), so the k ideas are not independent draws; tau
is a rough scale, not a precise number.

python3 models/pricing/shared/selection_tau.py <idea_log.csv>  -> models/pricing/shared/selection_tau.json"""
import sys, json, os, datetime as dt
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); TAU_FLOOR = 0.01

def dl(g):
    se = (g.ci_hi - g.ci_lo) / 3.92; w = 1 / se ** 2; mu = float(np.average(g.roi, weights=w))
    Q = float((w * (g.roi - mu) ** 2).sum()); k = len(g)
    t2 = max(0.0, (Q - (k - 1)) / float(w.sum() - (w ** 2).sum() / w.sum()))
    return dict(k=k, mu=round(mu, 4), tau_raw=round(t2 ** 0.5, 4), tau=round(max(t2 ** 0.5, TAU_FLOOR), 4), median_se=round(float(se.median()), 4))

def main(path):
    d = pd.read_csv(path); d = d[d.n.notna() & d.ci_lo.notna() & d.ci_hi.notna() & d.roi.notna() & (d.n >= 30) & (d.ci_hi > d.ci_lo)]
    S = {sp: dl(g) for sp, g in d.groupby('sport')}; A = dl(d)
    for sp in ('NHL', 'MLB'):
        if sp not in S: S[sp] = dict(A, source='all-sport value (no idea log yet)')
    out = dict(made=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC'), source=os.path.basename(path), floor=TAU_FLOOR,
               note='planned ROI = mu + (roi - mu) x tau^2 / (tau^2 + se^2). See selection_tau.py for the method and caveats.',
               all=A, sports=S)
    json.dump(out, open(f"{HERE}/selection_tau.json", 'w'), indent=1)
    for sp, v in sorted(S.items()): print(sp, v)
    print('all', A)

if __name__ == '__main__':
    main(sys.argv[1])
