"""NBA game 2.4: lets the closing totals of PAST games, and rest, correct tonight's projected total.

Our total and the closing line disagreed by 3.6 points a game, and in 2018-2026 none of that disagreement showed up in the
results. The market saw injuries and pace changes that our ratings were slow to see. Tonight's line is never used.

  1. Every team carries a number: how many points its games' closing totals sit above or below the league's. After each day,
        error = closing total - (league + home number + away number)
        both teams' numbers move by k x error, and the league number by km x error. A new season keeps `carry` of each number.
  2. memory = league + home number + away number: the total the market would probably post tonight.
  3. shift = w_mem x (memory - our total - mean) + w_b2b x (teams on a back-to-back - mean) + w_long x (teams with 3+ days off - mean)
     Half goes to each team, so margins don't move. The means keep the average total where it was.

market_memory.json holds k, km, carry (chosen on 2015-2019) and the weights and means (fitted on 2018-2026, regular season).
Tested walk-forward on 2020-2026: total miss -0.18 points a game (95% range -0.23 to -0.12), better in 7 of 7 seasons.

python3 models/nba_game/market_memory.py      prints every team's number today"""
import datetime as dt, json, os
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(f"{HERE}/../..")
C = json.load(open(f"{HERE}/market_memory.json"))


def past_lines():
    """[(date, season, home, away, closing total)], oldest first: the saved archive, then the last total our desk saw before each game."""
    G = pd.read_parquet(f"{ROOT}/models/nba_lineup/data/games.parquet", columns=["game_id", "season", "date", "home", "away", "total_close"])
    G = G[(G.season >= 2014) & G.total_close.notna()].assign(date=lambda x: pd.to_datetime(x.date).dt.strftime("%Y-%m-%d")).sort_values(["date", "game_id"])
    rows = list(zip(G.date, G.season.astype(int), G.home, G.away, G.total_close.astype(float))); archive_end = G.date.max(); seen = {}
    for line in open(f"{HERE}/history/runs.jsonl"):        # rows are only written before tip-off, so the last one is the latest line
        try: r = json.loads(line)
        except ValueError: continue
        total = ((r.get("B") or {}).get("total") or {}).get("market")
        if total is not None and r["d"] > archive_end: seen[r["id"]] = (r["d"], season_of(r["d"]), r["h"], r["a"], float(total))
    return rows + sorted(seen.values())


def season_of(day): d = dt.date.fromisoformat(day); return d.year + (d.month >= 8)


class Memory:
    """Feed it days in order; `expect` gives the total the market would probably post."""
    def __init__(self, lines):
        self.lines, self.i, self.team, self.league, self.season = lines, 0, {}, lines[0][4] if lines else None, None

    def _season(self, s):
        if s != self.season: self.team = {t: v * C["carry"] for t, v in self.team.items()}; self.season = s

    def before(self, day):
        """Learn from every game played before `day`."""
        while self.i < len(self.lines) and self.lines[self.i][0] < day:
            today = self.lines[self.i][0]; games = []
            while self.i < len(self.lines) and self.lines[self.i][0] == today: games.append(self.lines[self.i]); self.i += 1
            self._season(games[0][1])
            for h, a, e in [(h, a, total - self.expect(h, a)) for _, _, h, a, total in games]:
                self.team[h] = self.team.get(h, 0) + C["k"] * e; self.team[a] = self.team.get(a, 0) + C["k"] * e; self.league += C["km"] * e
        self._season(season_of(day)); return self

    def expect(self, home, away): return self.league + self.team.get(home, 0) + self.team.get(away, 0)


def shifts(games):
    """games = [(id, date, home, away, our total, home days since last game, away days)] -> {id: points to add to our total}"""
    mem, out, w, mean = Memory(past_lines()), {}, C["w"], C["mean"]
    if not mem.lines: return out
    for gid, day, h, a, ours, rest_h, rest_a in sorted(games, key=lambda g: g[1]):
        x = dict(b2b=(rest_h <= 1) + (rest_a <= 1), long=(rest_h >= 3) + (rest_a >= 3), mem=mem.before(day).expect(h, a) - ours)
        out[gid] = sum(w[c] * (x[c] - mean[c]) for c in w)
    return out


if __name__ == "__main__":
    m = Memory(past_lines()).before(dt.date.today().isoformat()); print(f"league {m.league:.1f}, {len(m.lines)} past lines, newest {m.lines[-1][0]}")
    for t, v in sorted(m.team.items(), key=lambda z: -z[1]): print(f"  {t} {v:+.1f}")
