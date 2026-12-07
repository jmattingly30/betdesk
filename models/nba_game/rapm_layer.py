"""NBA game 2.3: box-prior offense/defense RAPM line-up layer (J 2026-12-07 "Build the rapm layer"; research thread
"Find unexplored model edges, NBA", write-up https://claude.ai/artifact/NXRckEKxXmhWGspMvMbwuE, scripts in
/mnt/project-files/edges-research/nba/).

What it does: rates every player twice, offense (o) and defense (d), in points per 100 possessions, from play-by-play
stints (ridge regression pulled toward a box-score estimate), then corrects tonight's projected score for WHO is available
tonight versus the line-ups the team has been playing:
    LO = 5 x sum(o_i m_i) / sum(m_i) over tonight's expected players (m_i = recent minutes), LD the same with d
    dO = LO - mean of the team's last 10 line-ups at tonight's ratings (the change), dD likewise
    shift(team) = k1 (dO_own - mean) + k2 (LO_own - mean) + k3 (dD_opp - mean) + k4 (LD_opp - mean), clipped to +-4
The k's and means are fit on 2017-18..2025-26 on the stack residual (rapm/coef.json, `fit-coef`), using the SAME
pre-game line-up rule as live (no hindsight): players available in one of the team's last two games, minus injury outs.
Centred features: no flat level change, only game-to-game differences.

Commands (run from the repo root):
  python3 models/nba_game/rapm_layer.py refit       monthly ratings refit (no-op if this month's fit exists): downloads this
                                                    season's ESPN pbp (sportsdataverse), rebuilds its stints, fits on the
                                                    1st of the month with 3 seasons back -> rapm/ratings.parquet
  python3 models/nba_game/rapm_layer.py stints SEASON PBP_PARQUET    rebuild one season's stints (rapm/stints_SEASON.parquet)
  python3 models/nba_game/rapm_layer.py fit-coef STACK_PARQUET HIST_RATINGS_PARQUET   refit k's on history (research data)
live.py calls shifts(slate) -> {game_id: (shift_home, shift_away, detail)}."""
import json, os, sys, datetime as dt, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); RD = f"{HERE}/rapm"; ROOT = os.path.normpath(f"{HERE}/../..")
BOX = f"{ROOT}/models/nba-player/data/player_games.parquet"
PBP_URL = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_nba_pbp/play_by_play_{y}.parquet"
LAM, HL, BACK = 1500.0, 365.0, 3 * 365     # research best (lambda 500-4000 and HL 1-2 seasons all within 0.05%)
ST = ['pts', 'fga', 'fta', 'fg3a', 'ast', 'tov', 'oreb', 'dreb', 'stl', 'blk', 'pf']
CD = "COACH'S DECISION"

# ---------------------------------------------------------------- stints (copied from models/nba_lineup/rapm.py, + possessions)
def stints_for(season, pbp_path, box):
    p = pd.read_parquet(pbp_path, columns=['game_id', 'sequence_number', 'type_text', 'period_number',
                        'start_game_seconds_remaining', 'scoring_play', 'score_value', 'athlete_id_1', 'athlete_id_2', 'athlete_id_3', 'season_type', 'text', 'shooting_play', 'team_id', 'home_team_id'])
    p = p[p.season_type.isin([2, 3])]
    p['game_id'] = p.game_id.astype(int); p['seq'] = pd.to_numeric(p.sequence_number, errors='coerce')
    t = p.text.fillna('').str.lower(); tt = p.type_text.fillna('').str.lower(); isft = tt.str.contains('free throw')
    fg = p.shooting_play.fillna(False).astype(bool) & ~isft; made = t.str.contains(' makes ')
    dd = pd.to_numeric(t.str.extract(r'(\d+)-foot')[0], errors='coerce'); three = t.str.contains('three point')
    rim = tt.str.contains('dunk|layup|tip|alley oop|putback') | (dd <= 4)
    zone = np.where(three, 'th', np.where(rim | dd.isna(), 'rim', np.where(dd <= 13, 'sh', 'mid')))
    LR = {}
    for zn, v in (('th', 3), ('rim', 2), ('sh', 2), ('mid', 2)):
        m_ = fg & (zone == zn); LR[zn] = v * (m_ & made).sum() / max(m_.sum(), 1)
    p['_xp'] = np.where(fg, pd.Series(zone, index=p.index).map(LR), 0.0) + np.where(isft & made, 1.0, 0.0)
    orb = tt.str.contains('offensive rebound') & ~t.str.contains('team'); to = tt.str.contains('turnover') | t.str.contains('turnover')
    p['_poss'] = fg.astype(float) - orb + to + 0.44 * isft; p['_fta'] = isft.astype(float)
    p = p.sort_values(['game_id', 'period_number', 'start_game_seconds_remaining', 'seq'], ascending=[True, True, False, True])
    bs = box[box.season == season]
    team_of = {(g, a): t for g, a, t in zip(bs.game_id, bs.pid, bs.team)}
    starters = bs[bs.starter.astype(bool)].groupby(['game_id', 'team']).pid.apply(list).to_dict()
    home_of = bs[bs.is_home.astype(bool)].groupby('game_id').team.first().to_dict()
    out = []
    for gid, g in p.groupby('game_id', sort=False):
        teams = [t for t in {team_of.get((gid, a)) for a in bs.pid[bs.game_id == gid]} if t]
        hm = home_of.get(gid)
        if len(teams) != 2 or hm is None or any(len(starters.get((gid, t), [])) != 5 for t in teams): continue
        aw = [t for t in teams if t != hm][0]
        typ = g.type_text.fillna('').values; per = g.period_number.values.astype(int); t0 = g.start_game_seconds_remaining.values.astype(float)
        a1, a2, a3 = g.athlete_id_1.values, g.athlete_id_2.values, g.athlete_id_3.values
        sv = pd.to_numeric(g.score_value, errors='coerce').fillna(0).values; sc = g.scoring_play.fillna(False).values.astype(bool)
        n = len(g)
        def aid(x): return int(x) if x == x and x is not None else None
        is_sub = np.array(['Substitution' in s for s in typ])
        on = {t: set(starters[(gid, t)]) for t in teams}
        st = {'last': t0[0] if n else 2880.0, 'pts': {hm: 0.0, aw: 0.0}, 'poss': {hm: 0.0, aw: 0.0}, 'xp': {hm: 0.0, aw: 0.0}, 'fta': {hm: 0.0, aw: 0.0}}
        tid = g.team_id.values; hid = g.home_team_id.values
        possv = g._poss.values; xpv = g._xp.values; ftav = g._fta.values
        def flush(now):
            dt = max(0.0, st['last'] - now)
            if dt > 0 and len(on[hm]) == 5 and len(on[aw]) == 5:
                out.append((gid, *sorted(on[hm]), *sorted(on[aw]), dt / 60, st['pts'][hm], st['pts'][aw], st['poss'][hm], st['poss'][aw], st['xp'][hm], st['xp'][aw], st['fta'][hm], st['fta'][aw]))
            for k in ('pts', 'poss', 'xp', 'fta'): st[k] = {hm: 0.0, aw: 0.0}
            st['last'] = now
        def period_start(k, start_idx):
            found = {t: [] for t in teams}; entered = set()
            for m in range(start_idx, n):
                if per[m] != k: break
                if is_sub[m]:
                    inn, outp = aid(a1[m]), aid(a2[m])
                    if outp is not None and outp not in entered:
                        t = team_of.get((gid, outp))
                        if t and outp not in found[t]: found[t].append(outp)
                    if inn is not None: entered.add(inn)
                    continue
                for q in (aid(a1[m]), aid(a2[m]), aid(a3[m])):
                    if q is None or q in entered: continue
                    t = team_of.get((gid, q))
                    if t and q not in found[t]: found[t].append(q)
            for t in teams:
                L = found[t][:5]
                for q in on[t]:
                    if len(L) >= 5: break
                    if q not in L and q not in entered: L.append(q)
                for q in on[t]:
                    if len(L) >= 5: break
                    if q not in L: L.append(q)
                on[t] = set(L)
        cur = 1
        for m in range(n):
            if per[m] != cur:
                flush(t0[m]); cur = per[m]; period_start(cur, m); st['last'] = t0[m]
            if is_sub[m]:
                flush(t0[m]); inn, outp = aid(a1[m]), aid(a2[m])
                t = team_of.get((gid, inn)) or team_of.get((gid, outp))
                if t:
                    on[t].discard(outp)
                    if inn is not None: on[t].add(inn)
                continue
            if sc[m]:
                x1 = aid(a1[m]); t = team_of.get((gid, x1))
                if t in st['pts']: st['pts'][t] += sv[m]
            if tid[m] == tid[m]:
                side = hm if tid[m] == hid[m] else aw
                st['poss'][side] += possv[m]; st['xp'][side] += xpv[m]; st['fta'][side] += ftav[m]
        flush(0.0 if n == 0 else min(t0[-1], st['last']))
    cols = ['game_id'] + [f'h{i}' for i in range(5)] + [f'a{i}' for i in range(5)] + ['min', 'pts_h', 'pts_a', 'poss_h', 'poss_a', 'xp_h', 'xp_a', 'fta_h', 'fta_a']
    return pd.DataFrame(out, columns=cols)



# ---------------------------------------------------------------- box-prior O/D RAPM fit for one date
def fit_month(S, box, fd):
    """S = stints (all seasons needed), box = player_games, fd = fit date (Timestamp, 1st of month). Uses stints and box
    rows strictly before fd, 3 seasons back, weights poss x 0.5^(age/HL). Returns DataFrame pid, fit_date, o, d, po, pd."""
    from scipy.sparse import csr_matrix, hstack
    from scipy.sparse.linalg import lsqr
    H = [f'h{i}' for i in range(5)]; A = [f'a{i}' for i in range(5)]
    off = np.r_[S[H].to_numpy(), S[A].to_numpy()]; dfn = np.r_[S[A].to_numpy(), S[H].to_numpy()]
    poss = np.r_[S.poss_h, S.poss_a]; pts = np.r_[S.pts_h, S.pts_a]; home = np.r_[np.ones(len(S)), np.zeros(len(S))]
    dates = np.r_[S.date, S.date].astype('datetime64[D]'); fd64 = np.datetime64(pd.Timestamp(fd).date())
    age = (fd64 - dates).astype(float); ok = (poss > 0.5) & (age > 0) & (age <= BACK)
    off, dfn, poss, pts, home, age = off[ok], dfn[ok], poss[ok], pts[ok], home[ok], age[ok]
    y = pts / poss * 100; w = poss * 0.5 ** (age / HL)
    P = np.unique(np.r_[off.ravel(), dfn.ravel()]); col = {p: i for i, p in enumerate(P)}; nP = len(P)
    oc = np.vectorize(col.get)(off); dc = np.vectorize(col.get)(dfn) + nP
    N = len(y); rows = np.repeat(np.arange(N), 10)
    X = hstack([csr_matrix((np.ones(N * 10), (rows, np.c_[oc, dc].ravel())), shape=(N, 2 * nP)), csr_matrix(home[:, None])]).tocsr()
    mu = np.average(y, weights=w); sw = np.sqrt(w); Xw = X.multiply(sw[:, None]).tocsr(); yc = y - mu
    beta = lsqr(Xw, yc * sw, damp=np.sqrt(LAM), atol=1e-7, btol=1e-7, iter_lim=2000)[0]
    b = box[box.played & (box['min'] > 0) & box.pid.isin(P)]
    bd = pd.to_datetime(b.date).values.astype('datetime64[D]'); ab = (fd64 - bd).astype(float); mb = (ab > 0) & (ab <= BACK)
    bp = b.pid.map(col).values[mb]; wb = 0.5 ** (ab[mb] / HL); bm = b['min'].values[mb]; BV = b[ST].values[mb]
    M = np.bincount(bp, weights=bm * wb, minlength=nP)
    R = np.column_stack([np.bincount(bp, weights=BV[:, j] * wb, minlength=nP) for j in range(len(ST))]) / np.maximum(M, 1)[:, None] * 36
    Z = np.column_stack([np.ones(nP), R, np.log1p(M)]); seen = M > 0
    wt = np.sqrt(np.bincount(oc.ravel(), minlength=nP)[:nP] + 1.0); pri = np.zeros(2 * nP)
    for sl in (slice(0, nP), slice(nP, 2 * nP)):
        c = np.linalg.lstsq(Z[seen] * wt[seen][:, None], beta[sl][seen] * wt[seen], rcond=None)[0]; pri[sl] = np.where(seen, Z @ c, 0.0)
    b2 = lsqr(Xw, (yc - X[:, :2 * nP] @ pri) * sw, damp=np.sqrt(LAM), atol=1e-7, btol=1e-7, iter_lim=2000)[0]
    o = pri[:nP] + b2[:nP]; d = pri[nP:] + b2[nP:2 * nP]
    sn = np.zeros(nP, bool); sn[np.unique(oc)] = True; sn |= seen
    return pd.DataFrame({'pid': P[sn].astype(np.int64), 'fit_date': pd.Timestamp(fd), 'o': o[sn], 'd': d[sn], 'po': pri[:nP][sn], 'pd': pri[nP:][sn]})

# ---------------------------------------------------------------- line-up features (one code path for history and live)
def prep_box(box):
    b = box[['game_id', 'pid', 'name', 'team', 'played', 'min', 'date', 'season', 'reason', 'did_not_play']].copy()
    b['date'] = pd.to_datetime(b.date).astype('datetime64[ns]')
    b['avail'] = b.played | (b.reason.fillna('') == CD)
    b['mv'] = np.where(b.played, b['min'].fillna(0), 0.0)
    b = b.sort_values(['pid', 'date', 'game_id'])
    # expected minutes before each game: mean over his last 10 AVAILABLE games (DNP coach's decision = 0)
    b['m10'] = b.where(b.avail).groupby(b.pid)['mv'].transform(lambda s: s.shift(1).rolling(10, min_periods=1).mean())
    b['m10'] = b.groupby('pid').m10.ffill().fillna(8.0)
    b['m_after'] = b.where(b.avail).groupby(b.pid)['mv'].transform(lambda s: s.rolling(10, min_periods=1).mean())   # state after the game
    b['m_after'] = b.groupby('pid').m_after.ffill().fillna(8.0)
    return b

class Ratings:
    def __init__(self, R):
        R = R.sort_values('fit_date'); self.g = {p: (x.fit_date.values.astype('datetime64[ns]'), x.o.values, x.d.values) for p, x in R.groupby('pid')}
    def at(self, pid, d):
        r = self.g.get(pid)
        if r is None: return 0.0, 0.0
        i = np.searchsorted(r[0], np.datetime64(d, 'ns'), side='right') - 1
        return (r[1][i], r[2][i]) if i >= 0 else (0.0, 0.0)
    def lv(self, pl, d):
        """pl = list of (pid, minutes); returns 5 x minutes-weighted (o, d)"""
        if not pl: return 0.0, 0.0
        w = np.array([m for _, m in pl], float); rr = np.array([self.at(p, d) for p, _ in pl])
        return tuple(5 * (rr * w[:, None]).sum(0) / w.sum()) if w.sum() > 0 else (0.0, 0.0)

def expected_group(tb, k, outs, mins):
    """tb = team's game rows (sorted, one entry per game: list of (pid, avail)); k = index of tonight; players available in one of
    the last two team games, minus outs; mins = {pid: expected minutes}"""
    cand = set()
    for j in (k - 1, k - 2):
        if j >= 0: cand |= {p for p, av in tb[j] if av}
    return [(p, mins.get(p, 8.0)) for p in sorted(cand - set(outs))]

def history_features(box, R):
    """per (game_id, team): LO, LD, dO, dD with the live pre-game rule. Tonight's injury outs = players listed for the team
    tonight as did-not-play for a reason other than coach's decision (what the injury report shows before tip)."""
    b = prep_box(box); RT = Ratings(R); out = []
    for t, g in b.sort_values(['date', 'game_id']).groupby('team'):
        games = g.groupby(['date', 'game_id'], sort=True)
        tb, keys, acts = [], [], []
        for (d, gid), x in games:
            keys.append((d, gid, x)); tb.append(list(zip(x.pid, x.avail))); acts.append([(p, m) for p, m, av in zip(x.pid, x.m10, x.avail) if av])
        for k, (d, gid, x) in enumerate(keys):
            outs = set(x.pid[~x.avail & x.did_not_play.fillna(False).astype(bool)])
            roster = set(x.pid)   # tonight's roster (known before tip): drops players traded or released since
            outs |= {p for j in (k - 1, k - 2) if j >= 0 for p, _ in tb[j] if p not in roster}
            mins = dict(zip(x.pid, x.m10))
            for j in (k - 1, k - 2):
                if j >= 0:
                    for p, m in zip(keys[j][2].pid, keys[j][2].m_after): mins.setdefault(p, m)
            grp = expected_group(tb, k, outs, mins)
            if k < 2 or len(grp) < 5:
                continue
            LO, LD = RT.lv(grp, d)
            bs = np.array([RT.lv(a, d) for a in acts[max(0, k - 10):k]]); bO, bD = bs.mean(0)
            out.append((gid, t, LO, LD, LO - bO, LD - bD))
    return pd.DataFrame(out, columns=['game_id', 'team', 'LO', 'LD', 'dO', 'dD'])

def _injury_outs():
    """{team: set(pid or lower-case name)} at p_play <= 0.25 from app/data/injuries.json (same rule as live_future_nba.py)"""
    try: dd = json.load(open(f"{ROOT}/app/data/injuries.json"))
    except Exception: return {}
    o = {}
    for t, rows in (dd.get("NBA") or {}).items():
        for r in rows:
            if r.get("p") is not None and r["p"] <= 0.25: o.setdefault(t, set()).add(r.get("pid") or str(r["n"]).lower())
    return o

def shifts(slate):
    """{game_id: (shift_home, shift_away, detail)} for upcoming games; {} if ratings or coefficients are missing."""
    try:
        C = json.load(open(f"{RD}/coef.json")); R = pd.read_parquet(f"{RD}/ratings.parquet")
    except Exception as e:
        print("rapm layer off:", e); return {}
    b = prep_box(pd.read_parquet(BOX)); b = b[b.season >= b.season.max() - 1]
    RT = Ratings(R); INJ = _injury_outs(); lastpos = b.sort_values(['date', 'game_id']).groupby('pid').tail(1)
    cur_team = dict(zip(lastpos.pid, lastpos.team)); cur_min = dict(zip(lastpos.pid, lastpos.m_after)); names = dict(zip(lastpos.pid, lastpos.name.astype(str).str.lower()))
    def team_vals(t, d):
        g = b[b.team == t].sort_values(['date', 'game_id'])
        keys = [x for _, x in g.groupby(['date', 'game_id'], sort=True)]
        if len(keys) < 2: return None
        tb = [list(zip(x.pid, x.avail)) for x in keys]; acts = [[(p, m) for p, m, av in zip(x.pid, x.m10, x.avail) if av] for x in keys]
        io = INJ.get(t, set())
        outs = {p for p, _ in tb[-1] + tb[-2] if p in io or names.get(p) in io or cur_team.get(p) != t}
        grp = expected_group(tb + [[]], len(tb), outs, cur_min)
        if len(grp) < 5: return None
        LO, LD = RT.lv(grp, d); bs = np.array([RT.lv(a, d) for a in acts[-10:]]); bO, bD = bs.mean(0)
        return dict(LO=LO, LD=LD, dO=LO - bO, dD=LD - bD, out=sorted(names.get(p, str(p)) for p, _ in tb[-1] if p in outs))
    k, mu, cap = C["k"], C["mean"], C["cap"]; res = {}
    for gm in slate:
        d = pd.Timestamp(gm["d"]); h, a = team_vals(gm["h"], d), team_vals(gm["a"], d)
        if not h or not a: continue
        f = lambda own, opp: k[0] * (own["dO"] - mu[0]) + k[1] * (own["LO"] - mu[1]) + k[2] * (opp["dD"] - mu[2]) + k[3] * (opp["LD"] - mu[3])
        sh, sa = float(np.clip(f(h, a), -cap, cap)), float(np.clip(f(a, h), -cap, cap))
        res[gm["id"]] = (sh, sa, {"h": {x: round(v, 2) for x, v in h.items() if x != "out"}, "a": {x: round(v, 2) for x, v in a.items() if x != "out"}})
    return res

# ---------------------------------------------------------------- commands
def refit(force=False):
    today = pd.Timestamp(dt.datetime.now(dt.timezone(dt.timedelta(hours=-7))).date()); fd = today.replace(day=1)
    rp = f"{RD}/ratings.parquet"; R = pd.read_parquet(rp) if os.path.exists(rp) else None
    if R is not None and (R.fit_date == fd).any() and not force:
        print("rapm ratings already fit for", fd.date()); return
    box = pd.read_parquet(BOX); season = int(box.season.max())
    import urllib.request, tempfile
    tmp = os.path.join(tempfile.gettempdir(), f"nba_pbp_{season}.parquet")
    urllib.request.urlretrieve(PBP_URL.format(y=season), tmp)
    s = stints_for(season, tmp, box[box.played]); s['season'] = season
    s = s.merge(box[['game_id', 'date']].drop_duplicates('game_id'), on='game_id'); s.to_parquet(f"{RD}/stints_{season}.parquet")
    S = pd.concat([pd.read_parquet(f"{RD}/stints_{y}.parquet") for y in range(season - 3, season + 1) if os.path.exists(f"{RD}/stints_{y}.parquet")], ignore_index=True)
    print("stints", len(S), "this season", len(s), "through", str(s.date.max())[:10])
    new = fit_month(S, box, fd)
    R = pd.concat([R[R.fit_date != fd], new]) if R is not None else new
    R = R[R.fit_date >= fd - pd.DateOffset(months=12)]   # keep a year of monthly fits (baselines use only the latest)
    R.to_parquet(rp); print("rapm ratings fit", fd.date(), len(new), "players, sd o %.2f d %.2f" % (new.o.std(), new.d.std()))

def fit_coef(stack_path, ratings_path):
    """k's on history: OLS of the stack's team-score residual on [dO_own, LO_own, dD_opp, LD_opp] with an intercept; LOSO report."""
    p = pd.read_parquet(stack_path); box = pd.read_parquet(BOX); R = pd.read_parquet(ratings_path)
    F = history_features(box[box.season >= 2016], R).drop_duplicates(['game_id', 'team']).set_index(['game_id', 'team'])
    F.to_parquet(os.path.join(__import__("tempfile").gettempdir(), "nba_rapm_history_features.parquet"))
    ko = list(zip(p.game_id, p.home)) + list(zip(p.game_id, p.away)); kp = list(zip(p.game_id, p.away)) + list(zip(p.game_id, p.home))
    X = np.column_stack([F.reindex(ko)[['dO', 'LO']].values, F.reindex(kp)[['dD', 'LD']].values])
    r = np.r_[p.act_h - p.pred_h, p.act_a - p.pred_a]; s = np.r_[p.season, p.season]; ok = ~np.isnan(X).any(1)
    X, r, s = X[ok], r[ok], s[ok]; mu = X.mean(0)
    A = np.column_stack([np.ones(len(r)), X - mu]); b = np.linalg.lstsq(A, r, rcond=None)[0]
    lo = {}; e0 = e1 = 0.0
    for y in np.unique(s):
        te = s == y; bb = np.linalg.lstsq(A[~te], r[~te], rcond=None)[0]
        a0 = np.abs(r[te] - r[~te].mean()); a1 = np.abs(r[te] - A[te] @ bb); lo[int(y)] = round(100 * (a1.mean() / a0.mean() - 1), 3); e0 += a0.sum(); e1 += a1.sum()
    C = dict(k=[round(float(x), 4) for x in b[1:]], mean=[round(float(x), 4) for x in mu], cap=4.0, lam=LAM, hl_days=HL,
             fit="2017-18..2025-26 stack residual (models/rebuild/basketball stack + component fix), pre-game line-up rule, OLS with intercept (intercept dropped live)",
             loso_pct_by_season=lo, loso_pct=round(100 * (e1 / e0 - 1), 3), n_team_games=int(len(r)), made=str(dt.date.today()))
    json.dump(C, open(f"{RD}/coef.json", "w"), indent=1); print(json.dumps(C, indent=1))

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "refit"
    if cmd == "refit": refit("--force" in sys.argv)
    elif cmd == "stints":
        y = int(sys.argv[2]); box = pd.read_parquet(BOX); s = stints_for(y, sys.argv[3], box[box.played]); s['season'] = y
        s.merge(box[['game_id', 'date']].drop_duplicates('game_id'), on='game_id').to_parquet(f"{RD}/stints_{y}.parquet"); print(y, len(s))
    elif cmd == "fit-coef": fit_coef(sys.argv[2], sys.argv[3])
