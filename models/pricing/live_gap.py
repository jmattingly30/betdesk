"""Are we as accurate live as the back-tests said we should be? One check a week per sport, shown on the Monitor page.

  gap     our average miss minus the line's average miss on the same games, in points. +0.30 = we miss by 0.30 more.
  usual   the back-test's gap in the same 21 days of past seasons. Early weeks are always harder, so the time of year matters.
  z       (live gap - usual gap) / wobble, where wobble = sqrt(se^2 + spread^2)
            se      how far luck alone could move a gap from this many games (each date counts as one lump of luck)
            spread  how much the usual gap really differs from season to season, plus how unsure we are of its average
          z = 2 means the live gap is two typical wobbles worse than usual.

"Look closer" above z = 2 and "alert" above z = 3, for margins and totals. `--build` prints how often each would have gone off
in past seasons, when nothing was known to be wrong. Being better than usual never warns.

Limits: the live line is the last one our desk saved, not an official close, and the back-tests are of the main model, without
small layers added later (for example NBA 2.3's line-up layer).

python3 models/pricing/live_gap.py            prints every week of this season
python3 models/pricing/live_gap.py --build    rebuilds usual_gap.json from the back-tests. Once a season, before it starts.
  CBB needs models/rebuild/basketball/data/ablate_full_cbb.parquet, which is only in the archive (see Traps in CLAUDE.md)."""
import datetime as dt, json, math, os, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(f'{HERE}/../..')
USUAL = f'{HERE}/usual_gap.json'
DAYS = 21
MIN_GAMES = {'CBB': 100, 'NBA': 60, 'NFL': 30}
MIN_SEASONS = 5             # past seasons needed to know what is usual
LOOK, ALERT = 2.0, 3.0


def season_start(day): return dt.date(day.year - (day.month < 7), 7, 1)      # every season here starts after July 1


def day_no(day): return (day - season_start(day)).days


def gaps(our_home, our_away, line_home, line_away, home, away):
    """(margin gap, total gap) of one game"""
    margin, total = home - away, home + away
    return (abs(our_home - our_away - margin) - abs(line_home - line_away - margin),
            abs(our_home + our_away - total) - abs(line_home + line_away - total))


def average(games, end, col):
    """(games, average gap, se) for the DAYS days before `end`. games = [(date, margin gap, total gap)]"""
    days = defaultdict(list)
    for g in games:
        if end - dt.timedelta(days=DAYS) <= g[0] < end: days[g[0]].append(g[col])
    n, k = sum(map(len, days.values())), len(days)
    if k < 2: return n, None, None
    mean = sum(map(sum, days.values())) / n
    lumps = sum((sum(v) - mean * len(v)) ** 2 for v in days.values())
    return n, mean, math.sqrt(lumps * k / (k - 1)) / n


def usual_for(past):
    """[usual gap, spread] from past seasons' (games, average, se)"""
    k = len(past); mean = sum(p[1] for p in past) / k
    var = sum((p[1] - mean) ** 2 for p in past) / (k - 1)
    real = max(var - sum(p[2] ** 2 for p in past) / k, 0)      # take out the part of the spread that is only luck
    return mean, math.sqrt(real + var / k)


def compare(live, usual):
    wobble = math.sqrt(live[2] ** 2 + usual[1] ** 2)
    return dict(gap=round(live[1], 2), usual=round(usual[0], 2), high=round(usual[0] + LOOK * wobble, 2), z=round((live[1] - usual[0]) / wobble, 1))


def level(z): return 'alert' if z > ALERT else 'look' if z > LOOK else 'ok'


def weekly(rows, today=None):
    """This season's Monday checks, oldest first. rows = monitor.py's accuracy rows."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    table = json.load(open(USUAL))['sports']; out = []
    for sport, days in table.items():
        games = []
        for sp, d, *r in rows:
            if sp != sport or not d or None in r[:6]: continue
            day = dt.date.fromisoformat(d[:10])
            if day >= season_start(today): games.append((day, *gaps(*r[:6])))
        if not games: continue
        first = min(g[0] for g in games); monday = first + dt.timedelta(days=7 - first.weekday())
        while monday <= today:
            usual = days.get(str(day_no(monday))); live = [average(games, monday, c) for c in (1, 2)]
            if usual and live[0][0] >= MIN_GAMES[sport] and live[0][1] is not None:
                m, t = compare(live[0], usual['margin']), compare(live[1], usual['total'])
                out.append(dict(sport=sport, week=monday.isoformat(), games=live[0][0], margin=m, total=t, status=level(max(m['z'], t['z']))))
            monday += dt.timedelta(days=7)
    return out


def message(r):
    worst = max(('margin', 'total'), key=lambda k: r[k]['z']); x = r[worst]
    return (f"our {worst}s missed by {abs(x['gap']):.2f} points a game {'more' if x['gap'] > 0 else 'less'} than the line did, in the 3 weeks before {r['week']}. "
            f"Usual at this time of year is {x['usual']:.2f}, and up to {x['high']:.2f} could be luck")


# ---------------- once a season: what is usual, from the back-tests
def backtests():
    """{sport: {season's first calendar year: [(date, margin gap, total gap)]}}"""
    import pandas as pd
    sys.path.insert(0, f'{ROOT}/models/cbb_game'); from lib import v2_frame
    bb, fb = f'{ROOT}/models/rebuild/basketball/data', f'{ROOT}/models/rebuild/football/data'
    cbb = v2_frame(); cbb['h'], cbb['a'] = (cbb.v2_t + cbb.v2_m) / 2, (cbb.v2_t - cbb.v2_m) / 2
    nba = pd.read_parquet(f'{bb}/stack_nba.parquet').merge(
        pd.read_parquet(f'{ROOT}/models/nba_lineup/data/games.parquet', columns=['game_id', 'close', 'total_close']), on='game_id')
    nfl = pd.read_parquet(f'{fb}/stack_nfl.parquet')
    out = {}
    for sport, g, cols, since in (('CBB', cbb, ('h', 'a', 'line_margin', 'line_total'), 2014), ('NBA', nba, ('pred_h', 'pred_a', 'close', 'total_close'), 2014),
                                  ('NFL', nfl, ('pred_h', 'pred_a', 'line_margin', 'line_total'), 2012)):
        g = g.dropna(subset=[*cols, 'act_h', 'act_a']); seasons = defaultdict(list)
        for d, h, a, m, t, ah, aa in zip(pd.to_datetime(g.date).dt.date, *(g[c] for c in cols), g.act_h, g.act_a):
            seasons[season_start(d).year].append((d, *gaps(h, a, (t + m) / 2, (t - m) / 2, ah, aa)))
        this = season_start(dt.date.today()).year                 # never compare a season with itself
        out[sport] = {y: v for y, v in seasons.items() if since <= y < this and len(v) >= 4 * MIN_GAMES[sport]}
    return out


def build():
    out = {}
    for sport, seasons in backtests().items():
        days, tests = {}, []
        for w in range(366):
            past = {}
            for y, games in seasons.items():
                end = dt.date(y, 7, 1) + dt.timedelta(days=w); v = [average(games, end, c) for c in (1, 2)]
                if v[0][0] >= MIN_GAMES[sport] and v[0][1] is not None: past[y] = v
            if len(past) < MIN_SEASONS: continue
            days[w] = {k: [round(x, 3) for x in usual_for([v[i] for v in past.values()])] for i, k in enumerate(('margin', 'total'))}
            for y, v in past.items():                           # each past season against the others
                rest = [p for q, p in past.items() if q != y]
                tests.append((y, w, max(compare(v[i], usual_for([p[i] for p in rest]))['z'] for i in (0, 1))))
        out[sport] = days
        for name, cut in (('look closer', LOOK), ('alert', ALERT)):
            hit = {(y, w) for y, w, z in tests if z > cut}; spells = sum((y, w - 7) not in hit for y, w in hit) / 7      # / 7: the check runs on one weekday, all 7 are tried here
            print(f'{sport} {name}: {len(hit) / len(tests):.1%} of past weeks, {spells / len(seasons):.2f} separate warnings a season ({len(seasons)} seasons)')
    json.dump(dict(made=dt.date.today().isoformat(), note='key = days since July 1; [usual gap, spread]', sports=out), open(USUAL, 'w'), separators=(',', ':'))


if __name__ == '__main__':
    if '--build' in sys.argv: build()
    for r in weekly(json.load(open(f'{ROOT}/app/data/monitor.json'))['accuracy']['rows']):
        print(f"{r['sport']} {r['week']} {r['games']:4d} games | " + ' | '.join(f"{k} {r[k]['gap']:+.2f} usual {r[k]['usual']:+.2f} z {r[k]['z']:+.1f}" for k in ('margin', 'total')) + f" | {r['status']}")
