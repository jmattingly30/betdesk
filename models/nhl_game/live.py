"""Daily NHL sim: refresh this season from play-by-play, rate teams and goalies, simulate the next games and log them.
Usage: python3 live.py <scratch dir> [days ahead, default 1]
Reads data/hist.parquet + data/sums.json (finished seasons, see hist.py). Downloads this season's play-by-play and schedule.
Writes app/data/nhl_game.json (latest slate) and appends history/log.jsonl. A game is logged only before its start time ("k"),
so the grader never sees a row made after puck drop. Starting goalie = the team's most used goalie of its last 10 games."""
import sys, os, json, glob, subprocess, datetime as dt, urllib.request, time, numpy as np, pandas as pd
from scipy.optimize import least_squares
from scipy.stats import poisson
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import lib, sim
SA = os.path.abspath(f"{HERE}/../..")


def _ver(mid):
    """Version stamp for logged rows (models/versions.py); never breaks a run."""
    try:
        import importlib.util as _iu
        _s = _iu.spec_from_file_location("model_versions_stamp", f"{HERE}/../versions.py")
        _m = _iu.module_from_spec(_s); _s.loader.exec_module(_m)
        return _m.stamp(mid)
    except Exception:
        return None
VER = _ver("nhl_game")
B = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
FILE_YEAR = 2027; SEASON = FILE_YEAR - 1      # file year = the year the season ends; season label = start year
NSIM = 4000


def fetch(url, path, tries=4):
    for i in range(tries):
        try: return urllib.request.urlretrieve(url, path)
        except Exception as e:
            if i < tries - 1: time.sleep(2 ** (i + 1))
            elif os.path.exists(path): print(f"::warning::download failed ({e}); using the existing copy:", path, flush=True)
            else: raise


def noviG(a, b):
    f = lambda x: 100 / (x + 100) if x > 0 else -x / (100 - x)
    pa, pb = f(a), f(b); return pa / (pa + pb)


def market(path):
    """Team goals the market implies, from the moneyline and the game total (Pinnacle if listed, else the median book).
    Our odds pulls carry no team-total market, so this is the line we grade beside."""
    out = {}
    try: ev = json.load(open(path))["events"]
    except Exception: return out
    for e in ev:
        got = {}
        for bk in e.get("bookmakers", []):
            m = {x["key"]: x["outcomes"] for x in bk.get("markets", [])}
            try:
                pr = {o["name"]: o["price"] for o in m["h2h"]}; ov = {o["name"]: o for o in m["totals"]}
                got[bk["key"]] = (noviG(pr[e["home_team"]], pr[e["away_team"]]), float(ov["Over"]["point"]), noviG(ov["Over"]["price"], ov["Under"]["price"]))
            except Exception: continue
        if not got: continue
        if "pinnacle" in got: p, L, q = got["pinnacle"]
        else:
            v = list(got.values()); L = float(np.median([x[1] for x in v])); p = float(np.median([x[0] for x in v]))
            q = float(np.median([x[2] for x in v if x[1] == L] or [0.5]))
        k = np.arange(16)
        def res(x):      # regulation scores are Poisson; a tie adds one goal to the winner; pushes are refunded
            J = np.outer(poisson.pmf(k, x[0]), poisson.pmf(k, x[1])); tot = k[:, None] + k[None, :] + np.eye(16)
            return [np.tril(J, -1).sum() + 0.5 * np.trace(J) - p, (J * (tot > L)).sum() / max(1 - (J * (tot == L)).sum(), 1e-9) - q]
        x = least_squares(res, [L / 2, L / 2], bounds=(0.8, 7)).x
        J = np.outer(poisson.pmf(k, x[0]), poisson.pmf(k, x[1])); tie = np.trace(J)
        out[(e["home_team"], e["away_team"], e["commence_time"][:10])] = {"lh": round(float(x[0] + tie / 2), 2), "la": round(float(x[1] + tie / 2), 2), "lt": L, "lp": round(p, 3), "lo": round(q, 3)}
    return out


def main():
    SP = sys.argv[1]; AHEAD = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    dl, ev = f"{SP}/nhlsim_dl", f"{SP}/nhlsim_ev"; os.makedirs(dl, exist_ok=True); os.makedirs(ev, exist_ok=True)
    fetch(f"{B}/nhl_pbp_full/play_by_play_{FILE_YEAR}.parquet", f"{dl}/pbp_{FILE_YEAR}.parquet")
    fetch(f"{B}/nhl_schedules/nhl_schedule_{FILE_YEAR}.parquet", f"{SP}/nhlsim_sched.parquet")
    subprocess.run([sys.executable, f"{HERE}/prep_events.py", dl, ev], check=True, capture_output=True)
    s = pd.read_parquet(f"{ev}/shots.parquet"); t = pd.read_parquet(f"{ev}/segs.parquet")
    s = s[s.season == SEASON]; t = t[t.season == SEASON]
    hist = pd.read_parquet(f"{HERE}/data/hist.parquet"); S = json.load(open(f"{HERE}/data/sums.json"))
    ng = s.game_id.nunique()
    for name, tab in lib.sums(s, t).items(): S[name].update(tab)
    bases = {SEASON: lib.base_of(lib.pool(S, SEASON, prev_w=max(0.0, 1 - ng / 656)))}      # last season fades out by mid-season
    TG = pd.concat([hist[hist.season < SEASON], lib.team_games(s, t, bases)], ignore_index=True).sort_values(["season", "game_id"])
    _, state, gstate, last = lib.rate(TG)
    cur = TG[TG.season == SEASON]
    usual = {tm: d.goalie.dropna().tail(10).mode().iat[0] for tm, d in cur.groupby("team") if d.goalie.notna().any()}
    sch = pd.read_parquet(f"{SP}/nhlsim_sched.parquet"); sch = sch[sch.game_type == "R"].copy()
    sch["k"] = pd.to_datetime(sch.game_time, utc=True); sch["date"] = pd.to_datetime(sch.game_date)
    now = pd.Timestamp.now(tz="UTC")
    today = pd.Timestamp(now.tz_convert("America/New_York").date())
    up = sch[~sch.game_state.isin(["OFF", "FINAL"]) & (sch.k > now) & (sch.date <= today + pd.Timedelta(days=AHEAD))].sort_values("k")
    played = pd.concat([sch[["date", "home_team_abbr"]].rename(columns={"home_team_abbr": "team"}), sch[["date", "away_team_abbr"]].rename(columns={"away_team_abbr": "team"})])
    yest = set(zip(played.team, played.date + pd.Timedelta(days=1)))       # (team, date) pairs that are a second night
    up = up[up.home_team_abbr.isin(state) & up.away_team_abbr.isin(state)].reset_index(drop=True)
    made = now.isoformat(timespec="seconds"); rows = []
    if len(up):
        rt = lambda col: pd.DataFrame([{**lib.now_rating(tm, SEASON, state, last), "gk": lib.goalie_rating(usual.get(tm), gstate)} for tm in up[col]])
        g = pd.DataFrame({"game_id": up.game_id, "season": SEASON,
                          "b2b_h": [float((h, d) in yest) for h, d in zip(up.home_team_abbr, up.date)],
                          "b2b_a": [float((a, d) in yest) for a, d in zip(up.away_team_abbr, up.date)]})
        G = lib.frame(g, rt("home_team_abbr"), rt("away_team_abbr"))
        seed = int(now.timestamp()) % 100000
        o0 = sim.run(G, lib.sim_base(bases), {**lib.PARAMS, "dist": 1}, N=NSIM, seed=seed)     # NHL game 3.0 (kept in the background)
        o, lu, ver = o0, None, VER
        try:      # NHL game 3.1 (J 2026-12-08): skater-rating line-up layer, see rapm_layer.py; falls back to 3.0 if it fails
            import rapm_layer as RL
            C = RL.coef(); det = RL.shifts(SP, set(up.home_team_abbr) | set(up.away_team_abbr), cur_path=f"{dl}/pbp_{FILE_YEAR}.parquet")
            lu = [(RL.team_shift(det, h, a, C), RL.team_shift(det, a, h, C)) for h, a in zip(up.home_team_abbr, up.away_team_abbr)]
            G["lu_h"] = [1 + s_[0] / (float(p_) * C["elasticity"]) for s_, p_ in zip(lu, o0.pred_h)]
            G["lu_a"] = [1 + s_[1] / (float(p_) * C["elasticity"]) for s_, p_ in zip(lu, o0.pred_a)]
            o = sim.run(G, lib.sim_base(bases), {**lib.PARAMS, "dist": 1}, N=NSIM, seed=seed)      # same random numbers: only the layer differs
            print("NHL 3.1 layer:", sum(t in det for t in set(up.home_team_abbr) | set(up.away_team_abbr)), "teams rated, shifts",
                  [round(x, 2) for p_ in lu for x in p_], flush=True)
        except Exception as e:
            print("::warning::NHL RAPM layer failed, publishing NHL game 3.0:", repr(e), flush=True); lu = None; ver = "nhl_game@3.0"
        mk = market(f"{SA}/app/data/odds/NHL.json")
        for i, r in up.iterrows():
            x = o.iloc[i]
            row = {"id": str(int(r.game_id)), "made": made, "ver": ver, "k": r.k.isoformat(timespec="seconds"), "d": str(r.game_date)[:10], "h": r.home_team_abbr, "a": r.away_team_abbr,
                   "hs": round(float(x.pred_h), 2), "as": round(float(x.pred_a), 2), "pw": round(float(x.p_home), 3), "pot": round(float(x.p_ot), 3),
                   "dh": [round(float(v), 4) for v in x.dist_h], "da": [round(float(v), 4) for v in x.dist_a],
                   "dt": [round(float(v), 4) for v in x.dist_t], "pl": [round(float(x.p_h2), 3), round(float(x.p_a2), 3)],
                   "b2b": [int(G.b2b_h[i]), int(G.b2b_a[i])], "gk": [usual.get(r.home_team_abbr), usual.get(r.away_team_abbr)]}
            if lu is not None:     # the layer's goal shift, and NHL game 3.0's numbers for the background grade
                x0 = o0.iloc[i]; row["lu"] = [round(lu[i][0], 3), round(lu[i][1], 3)]
                row["b"] = {"ver": "nhl_game@3.0", "hs": round(float(x0.pred_h), 2), "as": round(float(x0.pred_a), 2), "pw": round(float(x0.p_home), 3)}
            m = mk.get((f"{r.home_team_name}", f"{r.away_team_name}", str(r.k)[:10]))
            if m is None:      # odds feed uses full names ("New York Rangers"); match on the city / place part
                for (hn, an, d_), v in mk.items():
                    if d_ == r.k.isoformat()[:10] and hn.startswith(_plain(r.home_team_name)) and an.startswith(_plain(r.away_team_name)): m = v
            if m: row.update(m)
            rows.append(row)
    os.makedirs(f"{HERE}/history", exist_ok=True)
    with open(f"{HERE}/history/log.jsonl", "a") as f:
        for r in rows: f.write(json.dumps({k_: v for k_, v in r.items() if k_ not in ("dh", "da", "dt")}) + "\n")
    # Bet Desk full day (J 2026-11-06): games that started in the last 30 h stay on the desk with their last pre-game row and the final
    out_rows = rows + started_rows(f"{SA}/app/data/nhl_game.json", sch, now, {r["id"] for r in rows})
    try: grade = json.load(open(f"{HERE}/history/grade.json"))
    except Exception: grade = None
    json.dump({"made": made, "ver": VER, "season": SEASON, "games_rated": int(ng), "rest_mult": lib.REST_MULT, "games": out_rows, "grade": grade},
              open(f"{SA}/app/data/nhl_game.json", "w"))


def started_rows(path, sch, now, skip, hours=30):
    """Rows from the previous nhl_game.json whose game has started (within `hours`), kept as they were before puck drop,
    with the final score once the schedule has it (fs = [home, away])."""
    try: old = json.load(open(path)).get("games", [])
    except Exception: return []
    fin = {str(int(g)): [int(h), int(a)] for g, h, a, st in zip(sch.game_id, sch.home_score, sch.away_score, sch.game_state)
           if st in ("OFF", "FINAL") and pd.notna(h) and pd.notna(a)}
    out = []
    for r in old:
        k = pd.Timestamp(r["k"])
        if r["id"] in skip or k > now or (now - k).total_seconds() > hours * 3600: continue
        if r["id"] in fin: r["fs"] = fin[r["id"]]
        out.append(r)
    return out
    print("NHL sim:", len(rows), "games,", sum("lh" in r for r in rows), "with a line,", sum(sum(r["b2b"]) for r in rows), "teams on a second night", flush=True)


def _plain(name):
    import unicodedata
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()


if __name__ == "__main__":
    main()
