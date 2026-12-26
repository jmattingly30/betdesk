"""Run a proposed change on a saved day, and on odd days made from it, before it merges (J 2026-12-24, workflow review stage 3).

python3 tools/test_day.py [--base origin/main] [--report report.md] [--only normal,no_games]

It makes two throwaway copies of the repo: "before" (where the branch left main) and "after" (the last commit on this branch;
uncommitted edits are not tested). Both get the job data of one saved Saturday with NFL, NBA, CBB and CFB games, taken from git
history, and the clock is set to that morning. Then it runs the steps that project and price games, and reports:
  - steps that crash after the change but not before (exit 1), and crashes that main already has (listed, exit 0)
  - every projection and every Bet/Lean/Pass that moved on the normal day (listed, never a failure: a model change should move them)
The steps can't reach the internet and no key is passed on, so it can't spend odds credits. The odd days are in ODD below.

The NBA and NHL prop steps use free public files, downloaded first and cut back to the saved morning.
Not covered: NFL props with games on (only their empty days), NHL and MLB projections, the slate export and grading, which download more.
When a file's layout changes on purpose, move SAVED to a newer morning-chain commit."""
import argparse, collections, glob, json, os, shutil, subprocess, sys, tempfile, threading, time, urllib.request, datetime as dt
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVED, SAVED_DAY = '3725e022', '2026-12-19'   # morning chain, Saturday 06:45 MST
SPORTS = ('NFL', 'NBA', 'CBB', 'CFB')
V4 = 'models/rebuild/football/cfb_gap/live'
STEPS = [  # (name, folder, command), in the order of tools/morning.sh
    ('NHL props', 'models/nhl-player', ['python3', 'project.py', '{dl}', '{dl}/nhl_props.json', '2']),
    ('NBA props data', 'models/nba-player', ['python3', 'build_dataset.py', '{dl}', '.']),
    ('NBA props', '.', ['python3', 'app/export_nba_props.py', '{date}', '{dl}/nba_props.json', '--dl', '{dl}', '--days', '1']),
    ('NHL props averages', '.', ['python3', 'app/add_recent.py', 'NHL', '{dl}/nhl_props.json']),
    ('NBA props averages', '.', ['python3', 'app/add_recent.py', 'NBA', '{dl}/nba_props.json']),
    ('NFL props', '.', ['python3', 'app/export_nfl_props.py', '{dl}', '2026', 'reg', '{dl}/nfl_props.json']),   # only on days with no games
    ('NFL props averages', '.', ['python3', 'app/add_recent.py', 'NFL', '{dl}/nfl_props.json']),
    ('line tools', '.', ['python3', 'app/line_tools.py']),
    ('CBB projection', '.', ['python3', 'models/cbb_game/live.py']),
    ('NFL projection', '.', ['python3', 'models/nfl_game/live.py']),
    ('NBA projection', '.', ['python3', 'models/nba_game/live.py']),
    ('CFB ratings', V4, ['python3', 'cfb_live.py']),
    ('CFB projection', '.', ['python3', 'models/cfb_game/live.py']),
    ('projections export', '.', ['python3', 'app/export_projections.py']),
    ('watch the sim', '.', ['python3', 'models/sims/build.py', 'NBA', 'CBB', 'NFL', 'CFB']),
    ('parlays', '.', ['python3', 'models/parlay/suggest.py']),
    ('promos', '.', ['python3', 'models/promo/promo.py']),
    ('price check', '.', ['python3', 'models/pricing/price.py']),
    ('width check', '.', ['python3', 'models/pricing/width.py']),
    ('crossed games', '.', ['python3', 'tools/drop_crossed_games.py']),
    ('data check', '.', ['python3', 'tools/check_data.py']),
]

# Loaded by every Python step, so that nothing reaches the internet.
SITE = '''
import socket as _s
def _no(*a, **k): raise OSError("test_day: no internet in this test")
_s.socket.connect = _no; _s.create_connection = _no; _s.getaddrinfo = _no
# a script that downloads a file gets the copy already in its download folder
import os as _o, urllib.request as _u
def _have(url, path, *a, **k):
    if not _o.path.exists(path): _no()
    return path, None
_u.urlretrieve = _have
'''
# Loaded by every Node step. Chromium is very slow under faketime and sometimes dies, so the browser starts without it and the
# page's own clock is moved instead.
NODE = '''
const M = require('module'), load = M._load, now = Date.now();
const shift = t => { const D = Date, d = t - D.now(); window.Date = class extends D { constructor(...a) { a.length ? super(...a) : super(D.now() + d); } static now() { return D.now() + d; } }; };
M._load = function (name) {
  const m = load.apply(this, arguments);
  if (!/playwright$/.test(name) || !m.chromium || m.chromium.testDay) return m;
  const c = m.chromium, launch = c.launch.bind(c); c.testDay = true;
  c.launch = async o => {
    const env = { ...process.env }; delete env.LD_PRELOAD; delete env.FAKETIME; delete env.NODE_OPTIONS;
    const b = await launch({ ...o, env }), ctx = b.newContext.bind(b);
    b.newContext = async x => { const k = await ctx(x); await k.addInitScript(shift, now); return k; };
    return b;
  };
  return m;
};
'''
# The clock is set with faketime (sudo apt-get install faketime). Replacing datetime inside Python crashed the simulator step.
FAKETIME = next(iter(glob.glob('/usr/lib/*/faketime/libfaketime.so.1')), None)


def git(*a, cwd=ROOT): return subprocess.run(['git', *a], cwd=cwd, check=True, capture_output=True, text=True).stdout


# ---- the free public files the prop steps download, cut back to the saved day ----
SDV = 'https://github.com/sportsdataverse/sportsdataverse-data/releases/download/'
SOURCES = {'nhl_pb': SDV + 'nhl_player_boxscores/player_box_2027.parquet', 'sched_2027': SDV + 'nhl_schedules/nhl_schedule_2027.parquet',
           'games': 'https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv',
           'sched': SDV + 'espn_nba_schedules/nba_schedule_2027.parquet',
           'rosters': 'https://raw.githubusercontent.com/sportsdataverse/hoopR-nba-data/main/nba/rosters/parquet/rosters_2027.parquet',
           **{f'nba_pb_{y}': f'{SDV}espn_nba_player_boxscores/player_box_{y}.parquet' for y in range(2015, 2028)}}
PROP_STEPS = ('NHL props', 'NBA props data', 'NBA props', 'NHL props averages', 'NBA props averages', 'NFL props', 'NFL props averages')


def fetch(folder, day):
    """Download SOURCES once and drop everything the saved morning could not have known. Raises if a download fails."""
    import pandas as pd
    for x in ('nhl', 'nba', 'nfl'): os.makedirs(f'{folder}/{x}')

    def get(kv):
        name, url = kv; to = f"{folder}/{'nhl/' if name in ('nhl_pb', 'sched_2027') else 'nba/'}{name.replace('nba_', '').replace('nhl_pb', 'pb_2027')}.parquet"
        if name == 'games': to = f'{folder}/nfl/games.csv'
        for wait in (5, 20, 60, None):
            try: urllib.request.urlretrieve(url, to); return
            except OSError:
                if wait is None: raise
                time.sleep(wait)
    with ThreadPoolExecutor(6) as ex: list(ex.map(get, SOURCES.items()))
    for f in (f'{folder}/nhl/pb_2027.parquet', f'{folder}/nba/pb_2027.parquet'):
        d = pd.read_parquet(f); d[d.game_date.astype(str).str[:10] < day].to_parquet(f)
    f = f'{folder}/nhl/sched_2027.parquet'; d = pd.read_parquet(f)
    d.loc[d.game_date.astype(str).str[:10] >= day, 'game_state'] = 'FUT'; d.to_parquet(f)


# ---- the odd days: each edits the saved inputs of one copy ----
class Data:
    def __init__(s, copy, dl): s.copy, s.dl = copy, dl

    def edit(s, path, fn):
        p = os.path.join(s.copy, path); d = json.load(open(p)); d = fn(d) or d
        with open(p, 'w') as fh: json.dump(d, fh)

    def slates(s, fn):
        def go(d):
            for sp in SPORTS: d[sp]['games'] = fn(sp, d[sp]['games'])
        s.edit('app/data/game_slates.json', go)

    def schedules(s, fn):
        """fn(schedule, day column, [home column, away column]) for the NHL and NBA prop schedules, if they were downloaded."""
        if not s.dl: return
        import pandas as pd
        for f, day, teams in (('nhl/sched_2027', 'game_date', ['home_team_abbr', 'away_team_abbr']), ('nba/sched', 'date', ['home_abbreviation', 'away_abbreviation'])):
            p = f'{s.dl}/{f}.parquet'; fn(pd.read_parquet(p), day, teams).to_parquet(p)

    def nfl_done(s):
        """Every NFL game has a result, as after the last regular-season game."""
        if not s.dl: return
        import pandas as pd
        p = f'{s.dl}/nfl/games.csv'; g = pd.read_csv(p); g['result'] = g.result.fillna(3); g['home_score'] = g.home_score.fillna(23); g['away_score'] = g.away_score.fillna(20); g.to_csv(p, index=False)


def played_only(d, day, teams): return d[d[day].astype(str).str[:10] < SAVED_DAY]


def no_games(D):
    """No sport has a game: the slate, the CBB and CFB model inputs and the CFB schedule probe are all empty."""
    D.slates(lambda sp, g: [])
    D.edit('app/data/cbb_v2.json', lambda d: d.update(games={}))
    D.edit(f'{V4}/probe.json', lambda d: d.update(games=[]))
    D.edit('app/data/cfb_usage.json', lambda d: d.update(games=[]))
    D.schedules(played_only); D.nfl_done()


def undecided(D):
    """Each sport has a tournament game with one team not known yet ("TBD"), and no line."""
    def add(sp, games):
        g = dict(games[-1], id=f'9990{SPORTS.index(sp)}', h='TBD'); g.pop('ln', None)
        return games + [g]
    D.slates(add)

    def add_row(d, day, teams):
        import pandas as pd
        # NBA times are UTC, so a game before noon UTC belongs to the evening before
        new = d[d[day].astype(str) >= SAVED_DAY + 'T12'].sort_values(day).head(1).copy()
        for c in teams: new[c] = 'TBD'
        for c in ('id', 'game_id'):
            if c in new: new[c] = new[c].iloc[0] + 900000
        return pd.concat([d, new], ignore_index=True)
    D.schedules(add_row)


def no_lines(D):
    """Games are on, but no book has posted a price."""
    D.slates(lambda sp, games: [{k: v for k, v in g.items() if k != 'ln'} for g in games])


def season_over(D):
    """Every game on file has already been played and nothing new is scheduled (the clock is 30 days later)."""
    D.schedules(played_only); D.nfl_done()


ODD = collections.OrderedDict(no_games=no_games, undecided=undecided, no_lines=no_lines, season_over=season_over)
LATER = {'season_over': 30 * 86400}
# slow steps are left out of the days that give them nothing new to trip on
SKIP = {'watch the sim': ('no_lines', 'season_over'), 'parlays': ('undecided', 'no_lines', 'season_over'), 'promos': ('undecided', 'no_lines', 'season_over'),
        **{s: ('normal', 'undecided', 'no_lines') if s.startswith('NFL') else ('no_lines',) for s in PROP_STEPS}}


# ---- copies ----
def job_files():
    """Files the data jobs wrote in the ten days up to the saved day (public/ is copied from app/data, so it is left out)."""
    end = dt.datetime.fromisoformat(git('show', '-s', '--format=%cI', SAVED).strip())
    out = git('log', SAVED, '--author=betdesk-bot', f'--since={(end - dt.timedelta(days=10)).isoformat()}', '--name-only', '--format=')
    have = set(git('ls-tree', '-r', '--name-only', SAVED).splitlines())
    return sorted(f for f in set(out.split('\n')) if f in have and not f.startswith('public/')), end.timestamp()


def make_copy(dest, ref, files):
    git('worktree', 'add', '--detach', dest, ref)
    for i in range(0, len(files), 200): git('checkout', SAVED, '--', *files[i:i + 200], cwd=dest)


def run_day(copy, day, now, site, dl, last=None):
    """The steps for one day in one copy, stopping after step `last` -> {step: None if it finished, else the end of its output}."""
    if day in ODD: ODD[day](Data(copy, dl))
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'LANG', 'TMPDIR', 'NODE_PATH') if k in os.environ}   # no keys
    clock = dt.datetime.fromtimestamp(now + LATER.get(day, 0), dt.timezone.utc)
    env.update(PYTHONPATH=site, NODE_OPTIONS=f'--require {site}/clock.js', PYTHONHASHSEED='0', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', TZ='UTC', LD_PRELOAD=FAKETIME, FAKETIME_DONT_FAKE_MONOTONIC='1',   # faking that clock too makes steps 4x slower
               FAKETIME=f'@{clock:%Y-%m-%d %H:%M:%S}')
    out = {}
    names = [x[0] for x in STEPS]
    for name, folder, cmd in STEPS[:names.index(last) + 1 if last else None]:
        if day in SKIP.get(name, ()): continue
        if name in PROP_STEPS:
            if not dl: continue
            cmd = [c.format(dl=f"{dl}/{name[:3].lower()}", date=f'{clock:%Y-%m-%d}') for c in cmd]
        if not os.path.exists(os.path.join(copy, folder, cmd[1])): continue   # the step is new or was removed
        t0 = time.monotonic()
        try:
            r = subprocess.run(cmd, cwd=os.path.join(copy, folder), env=env, capture_output=True, text=True, timeout=600)
            out[name] = None if r.returncode == 0 else '\n'.join((r.stdout + r.stderr).strip().split('\n')[-6:])
        except subprocess.TimeoutExpired: out[name] = 'still running after 10 minutes'
        if name.endswith('averages') and not out[name]: shutil.copy(cmd[-1], os.path.join(copy, 'app/data'))   # the later steps read it
        print(f'{time.monotonic() - t0:4.0f} s  {os.path.basename(copy)}: {name}', file=sys.stderr, flush=True)
    return out


def read(copy, name):
    try: return json.load(open(os.path.join(copy, 'app', 'data', name)))
    except (OSError, ValueError): return {}


def scores(copy):
    return {(sp, i): (g['A'], f"{g['a']} at {g['h']}") for sp in SPORTS
            for i, g in (read(copy, f'{sp.lower()}_game.json').get('games') or {}).items() if g.get('A')}


def props(dl):
    """Every projected player's average for each stat, from the files the NBA and NHL prop steps wrote."""
    out = {}
    for sp in ('nba', 'nhl'):
        try: P = json.load(open(f'{dl}/{sp}/{sp}_props.json'))['players']
        except (OSError, ValueError, KeyError): continue
        for p in P: out[sp, p['n'], p['t'], p['d']] = {k: v['m'] for k, v in p['s'].items()}
    return out


def calls(copy):
    """Every priced bet -> its call (Bet, Lean or Pass)."""
    P = read(copy, 'priced_bets.json')
    return {tuple(str(r.get(k)) for k in ('sp', 'game', 'gid', 'market', 'side', 'player', 'stat', 'line')): r['label']
            for r in (P.get('bets') or []) + (P.get('guarded') or [])}


def compare(before, after):
    L = []
    b, a = before['scores'], after['scores']; both = [k for k in b if k in a]
    for sp in SPORTS:
        ids = [k for k in both if k[0] == sp]
        mv = sorted(((max(abs(a[k][0][x] - b[k][0][x]) for x in ('hs', 'as')), k) for k in ids), reverse=True)
        mv = [m for m in mv if m[0] > 0.005]
        L.append(f'- {sp}: {len(ids)} games compared, {len(mv)} moved' + (f', largest {mv[0][0]:.2f} points ({b[mv[0][1]][1]})' if mv else ''))
        only = sum(k[0] == sp for k in b) + sum(k[0] == sp for k in a) - 2 * len(ids)
        if only: L.append(f'  - {only} games are in only one copy')
    b, a = before['props'], after['props']; both = [k for k in b if k in a]; mv = [k for k in both if a[k] != b[k]]
    if b or a: L.append(f'- NBA and NHL props: {len(both)} players compared, {len(mv)} changed; {len(b) + len(a) - 2 * len(both)} are in only one copy')
    b, a = before['calls'], after['calls']; both = [k for k in b if k in a]
    ch = collections.Counter(f'{b[k]} to {a[k]}' for k in both if a[k] != b[k])
    L.append(f'- Price check: {len(both)} bets compared, {sum(ch.values())} changed call' + (' (' + ', '.join(f'{n} {c}' for c, n in ch.most_common()) + ')' if ch else '')
             + (f'; {len(b) + len(a) - 2 * len(both)} are in only one copy' if len(b) + len(a) != 2 * len(both) else ''))
    return L


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--base', default='origin/main'); ap.add_argument('--report'); ap.add_argument('--only')
    o = ap.parse_args(); days = [d for d in ['normal', *ODD] if not o.only or d in o.only.split(',')]
    if not FAKETIME: sys.exit('test_day needs faketime: sudo apt-get install faketime')
    base = git('merge-base', o.base, 'HEAD').strip(); files, now = job_files()
    changed = set(git('diff', '--name-only', base, 'HEAD').split('\n'))
    tmp = tempfile.mkdtemp(prefix='test_day_'); site = os.path.join(tmp, 'site'); os.mkdir(site)
    open(os.path.join(site, 'sitecustomize.py'), 'w').write(SITE); open(os.path.join(site, 'clock.js'), 'w').write(NODE)
    # a job-written file that this branch also edits (such as trust.json) is taken from the branch and from main, not the saved day
    files = [f for f in files if f not in changed]; refs = {'before': (base, files), 'after': ('HEAD', files)}; R = {'before': {}, 'after': {}}; lock = threading.Lock()
    public, note = f'{tmp}/public', ''
    try: fetch(public, SAVED_DAY)
    except Exception as e: public, note = None, f'**The NBA and NHL prop steps were skipped: a download failed ({e!r}).**'

    def one(job):
        which, day, last = job; copy = f'{tmp}/{which}-{day}'
        with lock: make_copy(copy, *refs[which])   # git allows one checkout at a time
        try:
            dl = shutil.copytree(public, f'{copy}-dl') if public else None
            R[which][day] = run_day(copy, day, now, site, dl, last)
            if day == 'normal': R[which].update(scores=scores(copy), calls=calls(copy), props=props(dl))
        finally:
            with lock: git('worktree', 'remove', '--force', copy)
    try:
        with ThreadPoolExecutor(os.cpu_count() or 2) as ex:
            list(ex.map(one, ([('before', 'normal', None)] if 'normal' in days else []) + [('after', d, None) for d in days]))
            # a day that crashed is run on main too, to see whether the change caused it
            crashed = {d: [n for n, err in R['after'][d].items() if err] for d in days if d != 'normal'}
            list(ex.map(one, [('before', d, c[-1]) for d, c in crashed.items() if c]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True); git('worktree', 'prune')

    new, old = [], []
    for d in days:
        for step, err in R['after'][d].items():
            if err: (old if R['before'][d].get(step) else new).append((d, step, err))
    L = ['## Test day', '', f'Saved day: {dt.datetime.fromtimestamp(now, dt.timezone.utc):%Y-%m-%d %H:%M} UTC. Days run: {", ".join(days)}. '
         f'Steps: {len(R["after"][days[0]])}.', '']
    if note: L += [note, '']
    L.append(f'**New crashes: {len(new)}.**' if new else '**No new crashes.**')
    for t, rows in (('', new), (f'Crashes that main already has: {len(old)}', old)):
        if rows and t: L += ['', t]
        for d, step, err in rows: L += ['', f'- `{d}` day, step "{step}":', '```', err, '```']
    if 'normal' in days:
        L += ['', '**What moved on the normal day**', '', *compare(R['before'], R['after'])]
        if not R['after']['scores'] or not R['after']['calls']: L += ['', '**Nothing to compare: the normal day wrote no projections or no priced bets.**']; new.append(None)
    text = '\n'.join(L) + '\n'; print(text)
    if o.report: open(o.report, 'a').write(text)
    return 1 if new else 0


if __name__ == '__main__': sys.exit(main())
