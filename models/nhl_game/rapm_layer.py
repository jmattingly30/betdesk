"""NHL game 3.1: skater-rating (RAPM) line-up layer (J 2026-12-08 "Yes go ahead"; research thread "Find unexplored model
edges, NHL", write-up https://claude.ai/artifact/9McRztrkxvxkWLMpVkNcTY, scripts in /mnt/project-files/edges-research/nhl/,
r2_rapm.py + r2_lineup.py + r2_close.py; the build-test scripts are in /mnt/project-files/edges-research/nhl/build_3_1/).

What it does, in plain words:
  1. Rates every skater twice from 5-on-5 play-by-play: offence (how much expected-goal (xG) rate his team creates with him
     on the ice) and defence (how much it allows), in xG per 60 minutes, holding the other nine skaters fixed (ridge
     regression = "RAPM", regularised plus-minus). Older games count less (half-life one season). Refit once a month.
  2. Before a game, values each team's line-up: the skaters who dressed in its LAST game, each weighted by his usual share
     of 5-on-5 ice time.  LV = sum(rating x share) / 5.  DELTA = LV minus the average of the team's last 10 line-ups valued
     at today's ratings (= who is in or out compared with recent games).
  3. Shift on a team's projected goals = B_DELTA x (own offence DELTA + opponent defence DELTA)
                                       + B_LEVEL x (own offence LV + opponent defence LV), clipped to +-0.6 goals.
     B's were fit by least squares on 2021-22 .. Dec 2026 sim residuals with the SAME last-game line-up rule (no hindsight).
  4. live.py turns the shift into a scoring multiplier on that team (like the back-to-back rest step) and re-runs the sim,
     so win chance, totals and every goal distribution move together. Version 3.0 (no layer) is still simulated and logged
     beside it (row key "b") and graded in grade.py, so the old version keeps a live report card.

Commands (from the repo root):
  python3 models/nhl_game/rapm_layer.py refit [scratch] [--force]   monthly ratings (no-op if this month's fit exists):
        downloads 4 seasons of play-by-play (sportsdataverse), fits ridge on 5v5 stints -> rapm/ratings.json
live.py calls shifts(scratch, teams) -> {team: detail} and team_shift(details, team, opp)."""
import json, os, sys, time, urllib.request, datetime as dt, numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); RD = f"{HERE}/rapm"
B = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/nhl_pbp_full/play_by_play_{y}.parquet"
LAM, HL, SEASONS = 300.0, 365.0, 4        # research best: lambda 300 (100 and 3000 slightly worse), half-life one season
CAP = 0.6                                 # max shift in goals for one team (history max 0.56)
H = [f"home_on_{i}_id" for i in range(1, 8)]; A = [f"away_on_{i}_id" for i in range(1, 8)]


def file_year(now=None):
    """sportsdataverse names a season by the year it ends: 2026-27 -> 2027 (new season from September)."""
    now = now or dt.date.today(); return now.year + 1 if now.month >= 9 else now.year


def fetch(y, scratch, max_age_h=None):
    os.makedirs(f"{scratch}/nhlsim_dl", exist_ok=True); p = f"{scratch}/nhlsim_dl/pbp_{y}.parquet"
    if os.path.exists(p) and (max_age_h is None or time.time() - os.path.getmtime(p) < max_age_h * 3600): return p
    for i in range(4):
        try: urllib.request.urlretrieve(B.format(y=y), p); return p
        except Exception as e:
            if i == 3:
                if os.path.exists(p): print("::warning::pbp download failed, using old copy", p, e); return p
                raise
            time.sleep(2 ** (i + 1))


def _load(path, cols):
    d = pd.read_parquet(path, columns=cols).reset_index(drop=True)
    for c in ["game_id", "season_type", "game_date", "home_abbr", "away_abbr"]:
        if c in d: d[c] = d[c].ffill()      # CHANGE rows carry no game id; rows are in game order
    return d


# ------------------------------------------------------------------ 1. ratings (ridge on 5v5 stints; research r2_rapm.py)
def stints(path):
    d = _load(path, ["event_type", "game_id", "season_type", "period", "game_seconds", "event_team_type", "xg", "home_goalie_id", "away_goalie_id", "game_date"] + H + A)
    d = d[d.season_type.isin(["R", "P"]) & (d.period <= 3)].copy()
    d["dt"] = (d.groupby(["game_id", "period"]).game_seconds.shift(-1) - d.game_seconds).clip(0, 200).fillna(0)
    hs = d[H].notna().sum(axis=1); as_ = d[A].notna().sum(axis=1)
    d = d[(hs == 5) & (as_ == 5) & d.home_goalie_id.notna() & d.away_goalie_id.notna()]
    shot = d.event_type.isin(["SHOT", "GOAL", "MISSED_SHOT"]) & d.xg.notna()
    d["xh"] = np.where(shot & (d.event_team_type == "home"), d.xg, 0.0); d["xa"] = np.where(shot & (d.event_team_type == "away"), d.xg, 0.0)
    hp = np.sort(d[H].fillna(0).values.astype(np.int64), axis=1)[:, 2:]; ap = np.sort(d[A].fillna(0).values.astype(np.int64), axis=1)[:, 2:]
    key = pd.DataFrame(np.column_stack([hp, ap]), columns=[f"h{i}" for i in range(5)] + [f"a{i}" for i in range(5)])
    key["game_id"] = d.game_id.values; key["date"] = pd.to_datetime(d.game_date.values); key["dt"] = d.dt.values; key["xh"] = d.xh.values; key["xa"] = d.xa.values
    agg = key.groupby(["game_id", "date"] + [f"h{i}" for i in range(5)] + [f"a{i}" for i in range(5)], as_index=False)[["dt", "xh", "xa"]].sum()
    return agg[agg.dt > 0]


def fit(S, month):
    """Ridge fit on all stints before `month` (a Timestamp). Returns {player: [off, def, weighted hours]} and the home term.
    y = xG per 60 of the attacking side; one row per stint per attacking side; offence columns for the attackers, defence
    columns for the defenders (+ = allows more), weight = seconds x 0.5^(age / 365 days)."""
    import scipy.sparse as sp
    from scipy.sparse.linalg import spsolve
    S = S[S.date < month]
    hc = [f"h{i}" for i in range(5)]; ac = [f"a{i}" for i in range(5)]
    players = np.unique(S[hc + ac].values); players = players[players > 0]; NP = len(players)
    hi = np.searchsorted(players, S[hc].values); ai = np.searchsorted(players, S[ac].values); n = len(S)
    rows = np.repeat(np.arange(2 * n), 10)
    cols = np.concatenate([np.column_stack([hi, ai + NP]), np.column_stack([ai, hi + NP])]).ravel()
    X = sp.csr_matrix((np.ones(len(cols)), (rows, cols)), shape=(2 * n, 2 * NP + 1)).tolil(); X[:n, 2 * NP] = 1; X = X.tocsr()
    dts = np.concatenate([S.dt.values, S.dt.values]); y = np.concatenate([S.xh.values, S.xa.values]) / dts * 3600
    dates = np.concatenate([S.date.values, S.date.values])
    age = (np.datetime64(month) - dates).astype("timedelta64[D]").astype(float)
    w = dts * 0.5 ** (age / HL) / 3600
    ybar = np.average(y, weights=w)
    M = (X.T @ sp.diags(w) @ X) + LAM / 3600 * 60 * sp.eye(2 * NP + 1)
    b = spsolve(M.tocsc(), X.T @ (w * (y - ybar)))
    seen = np.asarray(X.T @ w)[:NP]
    return {str(int(p)): [round(float(o), 5), round(float(d_), 5), round(float(h), 1)] for p, o, d_, h in zip(players, b[:NP], b[NP:2 * NP], seen)}, float(b[-1])


def refit(scratch="/tmp", force=False):
    month = pd.Timestamp(dt.date.today().replace(day=1))
    try: old = json.load(open(f"{RD}/ratings.json"))
    except Exception: old = {}
    if old.get("month") == str(month.date()) and not force:
        print("NHL RAPM ratings already fit for", old["month"]); return
    fy = file_year(); S = pd.concat([stints(fetch(y, scratch, 12)) for y in range(fy - SEASONS + 1, fy + 1)], ignore_index=True)
    P, home = fit(S, month)
    os.makedirs(RD, exist_ok=True)
    json.dump({"month": str(month.date()), "made": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "lam": LAM, "hl_days": HL,
               "seasons": [fy - SEASONS + 1, fy], "stints": len(S), "home": round(home, 4), "players": P}, open(f"{RD}/ratings.json", "w"))
    print(f"NHL RAPM ratings {month.date()}: {len(P)} skaters from {len(S)} stints, home {home:+.3f} xG/60")


# ------------------------------------------------------------------ 2. line-ups (research r2_onice.py + r2_lineup.py 'prev')
def player_games(path):
    """One row per skater-game: team, 5v5 seconds, and his share of the team's 5v5 time. Goalies dropped."""
    cols = ["event_type", "game_id", "season_type", "period", "game_seconds", "home_goalie_id", "away_goalie_id", "home_abbr", "away_abbr", "game_date"] + H + A
    d = _load(path, cols)
    d = d[d.season_type.isin(["R", "P"]) & (d.period <= 4)].copy()
    d["dt"] = (d.groupby(["game_id", "period"]).game_seconds.shift(-1) - d.game_seconds).clip(0, 200).fillna(0)
    hs = d[H].notna().sum(1); as_ = d[A].notna().sum(1)
    d["st5"] = (hs == 5) & (as_ == 5) & d.home_goalie_id.notna() & d.away_goalie_id.notna()
    gk = set(pd.concat([d.home_goalie_id, d.away_goalie_id]).dropna().astype(np.int64))
    rows = []
    for side in ("home", "away"):
        for i in range(1, 8):
            c = f"{side}_on_{i}_id"; m = d[c].notna()
            x = pd.DataFrame({"game_id": d.game_id[m].values, "date": d.game_date[m].values, "team": d[f"{side}_abbr"][m].values,
                              "player": d[c][m].astype(np.int64).values, "dt": d.dt[m].values, "toi5": (d.dt * d.st5)[m].values})
            rows.append(x.groupby(["game_id", "date", "team", "player"], as_index=False)[["dt", "toi5"]].sum())
    P = pd.concat(rows).groupby(["game_id", "date", "team", "player"], as_index=False).sum()
    P = P[(P.dt > 0) & ~P.player.isin(gk)]
    T5 = P.groupby(["game_id", "team"]).toi5.transform("sum") / 5
    P["share"] = (P.toi5 / T5.replace(0, np.nan)).fillna(0.13)
    P["date"] = pd.to_datetime(P.date)
    return P


def lineup_state(P):
    """Walk the games in order (as the research did). Returns (expected share per skater, last 10 line-ups per team)."""
    exp, hist = {}, {}
    P = P.sort_values(["date", "game_id"])
    for gid, x in P.groupby("game_id", sort=False):
        for tm, y in x.groupby("team"):
            pl = y.player.tolist(); es = np.array([exp.get(p, 0.13) for p in pl]); es = es / es.sum() * 5
            hist.setdefault(tm, []).append((pl, es)); hist[tm] = hist[tm][-10:]
        for p, s0 in zip(x.player, x.share): exp[p] = 0.8 * exp.get(p, s0) + 0.2 * s0
    return exp, hist


def shifts(scratch, teams, cur_path=None):
    """{team: dict(lv_f, lv_a, d_f, d_a, n)} for each team in `teams`, from the ratings file and this + last season's pbp.
    Line-up = the skaters in the team's last game (the tested no-hindsight rule)."""
    R = json.load(open(f"{RD}/ratings.json")); RP = R["players"]
    rt = lambda p: RP.get(str(int(p)), (0.0, 0.0, 0))[:2]
    fy = file_year()
    paths = [fetch(fy - 1, scratch, 24 * 30), cur_path or fetch(fy, scratch, 6)]
    exp, hist = lineup_state(pd.concat([player_games(p) for p in paths], ignore_index=True))
    out = {}
    for tm in teams:
        Hs = hist.get(tm)
        if not Hs: continue
        pl = Hs[-1][0]; es = np.array([exp.get(p, 0.13) for p in pl]); es = es / es.sum() * 5
        Rn = np.array([rt(p) for p in pl])
        lv_f, lv_a = float((Rn[:, 0] * es).sum() / 5), float((Rn[:, 1] * es).sum() / 5)
        bf = [float((np.array([rt(p) for p in ppl])[:, 0] * ees).sum() / 5) for ppl, ees in Hs]
        ba = [float((np.array([rt(p) for p in ppl])[:, 1] * ees).sum() / 5) for ppl, ees in Hs]
        out[tm] = dict(lv_f=lv_f, lv_a=lv_a, d_f=lv_f - float(np.mean(bf)), d_a=lv_a - float(np.mean(ba)), n=len(pl), rated=int(sum(str(int(p)) in RP for p in pl)))
    return out


def coef():
    return json.load(open(f"{RD}/coef.json"))


def team_shift(det, team, opp, C=None):
    """Goals added to `team`'s projection against `opp` (0 if either line-up is unknown)."""
    C = C or coef(); a, b = det.get(team), det.get(opp)
    if not a or not b: return 0.0
    s = C["b_delta"] * (a["d_f"] + b["d_a"]) + C["b_level"] * (a["lv_f"] + b["lv_a"])
    return float(np.clip(s, -CAP, CAP))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "refit":
        args = [a for a in sys.argv[2:] if not a.startswith("--")]
        refit(args[0] if args else os.environ.get("RUNNER_TEMP", "/tmp"), "--force" in sys.argv)
    else: print(__doc__)
