"""Do our game margins and totals look like the market's? Needs no results, so it can warn before a season's first games.

On 2026-11-02 half of the CBB model gave every team a league-average roster. Its margins came out far too small, and nobody
noticed for two weeks. This check would have warned that morning.

  width  points our margin moves per point of the market's margin: sum(market x ours) / sum(market x market).
         1.00 = as wide as the market. 0.60 = when the market says 20, we say about 12.
  total  our game total minus the market's, on average.

Each has a 95% range, found by redrawing the games at random many times. It alerts only when the WHOLE range is outside the
normal band, so a few odd games can't set it off. A warning means "look at this", not "the model is wrong".

python3 models/pricing/width.py [YYYY-MM-DD]     prints the check as it stood on that day (default today, UTC)"""
import datetime as dt, json, os, sys
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SPORTS = {'NFL': 'nfl_game', 'NBA': 'nba_game', 'CBB': 'cbb_game', 'CFB': 'cfb_game'}
DAYS = 7                    # newest saved projection of every game from the last 7 days
MIN_GAMES = 20
WIDTH_BAND = (0.80, 1.20)
TOTAL_BAND = (-3.0, 3.0)    # points


def newest_rows(path, day):
    """{game id: its newest row with a market spread} from the DAYS days ending on `day`."""
    first = (day - dt.timedelta(days=DAYS - 1)).isoformat()
    games = {}
    if not os.path.exists(path): return games
    for line in open(path):
        try: r = json.loads(line)
        except ValueError: continue
        if not first <= r.get('t', '')[:10] <= day.isoformat(): continue
        market = ((r.get('B') or {}).get('spread') or {}).get('market')
        if market is None or not r.get('A') or None in r['A']: continue
        games[r['id']] = r
    return games


def with_range(stat, x, reps=1000):
    """The value of `stat` and its 95% range from redrawing the rows of x."""
    rng = np.random.default_rng(7)
    draws = [stat(x[rng.integers(0, len(x), len(x))]) for _ in range(reps)]
    return [round(float(v), 2) for v in (stat(x), *np.percentile(draws, [2.5, 97.5]))]


def outside(value, band): return value[2] < band[0] or value[1] > band[1]


def check(day=None):
    """One dict per sport: games, width and total as [value, low, high], and a list of alerts."""
    day = day or dt.datetime.now(dt.timezone.utc).date()
    out = []
    for sport, folder in SPORTS.items():
        rows = newest_rows(f'{ROOT}/models/{folder}/history/runs.jsonl', day).values()
        margins = np.array([(r['B']['spread']['market'], r['A'][0] - r['A'][1]) for r in rows], float).reshape(-1, 2)
        totals = np.array([sum(r['A']) - r['B']['total']['market'] for r in rows if (r['B'].get('total') or {}).get('market') is not None], float)
        s = dict(sport=sport, games=len(margins), width=None, total=None, alerts=[])
        if len(margins) >= MIN_GAMES and margins[:, 0].any():
            s['width'] = with_range(lambda x: (x[:, 0] * x[:, 1]).sum() / max((x[:, 0] ** 2).sum(), 1e-9), margins)
            if outside(s['width'], WIDTH_BAND):
                s['alerts'].append(f"margins are {s['width'][0]:.2f} as wide as the market's (normal {WIDTH_BAND[0]:.2f} to {WIDTH_BAND[1]:.2f})")
        if len(totals) >= MIN_GAMES:
            s['total'] = with_range(np.mean, totals)
            if outside(s['total'], TOTAL_BAND):
                s['alerts'].append(f"totals are {s['total'][0]:+.1f} points from the market's (normal within {TOTAL_BAND[1]:.0f})")
        out.append(s)
    return out


if __name__ == '__main__':
    day = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else None
    for s in check(day):
        print(f"{s['sport']:4s} {s['games']:4d} games | width {s['width']} | total {s['total']} | {'; '.join(s['alerts']) or 'ok' if s['games'] >= MIN_GAMES else 'too few games'}")
