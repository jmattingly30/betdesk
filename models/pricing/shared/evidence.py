"""Evidence-size math shared by the grader, the rule cards and the edge harness (J 2026-12-18, stats-guide gaps).
Write-up with every formula explained: https://claude.ai/artifact/GtGqQFj25M8oe5g2ksqNiE

  tstat(xs, ds)        mean / standard error, plain and with bets on one date pooled (cluster-robust)
  sd_unit(d, roi)      spread of one bet's result per unit staked at decimal price d and true ROI roi
  n_needed(roi, s)     bets for a one-sided test at z_a (2.33 = 1%) with power z_b (0.84 = 80%; 0 = the guide's 50%)
  shrink(roi, se, tau, mu) empirical-Bayes pull of a measured ROI toward the average idea for being picked from many ideas
  cluster_boot(...)    bootstrap that resamples whole dates, not single bets"""
import math, random
import numpy as np

Z_A, Z_B = 2.33, 0.84

def tstat(xs, ds):
    """sd = spread of one bet; t = mean / (sd / sqrt n); t_day = the same with bets on one date pooled (same-night bets share
    shocks, so they are not independent); days = number of dates. Read t_day first."""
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

def dec(am): return 1 + (am / 100 if am > 0 else 100 / -am)

def sd_unit(d, roi=0.0):
    """win pays d - 1, loss -1; win chance q = (1 + roi) / d; sd = d x sqrt(q (1 - q)). -110 at roi 0: 0.955"""
    q = min(max((1 + roi) / d, 1e-6), 1 - 1e-6)
    return d * math.sqrt(q * (1 - q))

def n_needed(roi, s, z_a=Z_A, z_b=Z_B):
    """n = ((z_a + z_b) x s / roi)^2; None if roi <= 0 (a rule we don't expect to win can't be confirmed)"""
    return None if roi is None or roi <= 0 else math.ceil(((z_a + z_b) * s / roi) ** 2)

def se_from_ci(lo, hi): return (hi - lo) / 3.92          # a 95% range is mean +/- 1.96 se

def shrink(roi, se, tau, mu=0.0):
    """posterior mean with a normal prior centred on mu (where an average idea lands; selection_tau.json, about -2%) and
    spread tau (how much true ROIs really differ between ideas): mu + (roi - mu) x tau^2 / (tau^2 + se^2)"""
    if roi is None or se is None or tau is None: return None
    w = tau ** 2 / (tau ** 2 + se ** 2) if tau > 0 else 0.0
    return mu + (roi - mu) * w

def cluster_boot(xs, ds, stat=np.mean, B=2000, seed=7):
    """resample whole dates with replacement; returns (2.5%, 50%, 97.5%) of stat. Same-date bets stay together."""
    by = {}
    for x, d in zip(xs, ds): by.setdefault(d, []).append(x)
    keys = list(by); rng = random.Random(seed); out = []
    for _ in range(B):
        pick = [x for k in (rng.choice(keys) for _ in keys) for x in by[k]]
        out.append(float(stat(np.array(pick, float))))
    return tuple(float(v) for v in np.percentile(out, [2.5, 50, 97.5]))
