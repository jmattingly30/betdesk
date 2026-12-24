"""Run a proposed change on a saved day, and on odd days made from it, before it merges (J 2026-12-24, workflow review stage 3).

python3 tools/test_day.py [--base origin/main] [--report report.md] [--only normal,no_games]

It makes two throwaway copies of the repo: "before" (where the branch left main) and "after" (the last commit on this branch;
uncommitted edits are not tested). Both get the job data of one saved Saturday with NFL, NBA, CBB and CFB games, taken from git
history, and the clock is set to that morning. Then it runs the steps that project and price games, and reports:
  - steps that crash after the change but not before (exit 1), and crashes that main already has (listed, exit 0)
  - every projection and every Bet/Lean/Pass that moved on the normal day (listed, never a failure: a model change should move them)
Nothing can reach the internet and no key is passed on, so it can't spend odds credits. The odd days are in ODD below.

Not covered: anything that downloads its inputs (the player-prop exporters, NHL and MLB projections, the slate export, grading).
When a file's layout changes on purpose, move SAVED to a newer morning-chain commit."""
import argparse, collections, glob, json, os, shutil, subprocess, sys, tempfile, threading, datetime as dt
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVED = '3725e022'   # morning chain, Saturday 2026-12-19 06:45 MST
SPORTS = ('NFL', 'NBA', 'CBB', 'CFB')
V4 = 'models/rebuild/football/cfb_gap/live'
STEPS = [  # (name, folder, command), in the order of tools/morning.sh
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
'''
# The clock is set with faketime (sudo apt-get install faketime). Replacing datetime inside Python crashed the simulator step.
FAKETIME = next(iter(glob.glob('/usr/lib/*/faketime/libfaketime.so.1')), None)


def git(*a, cwd=ROOT): return subprocess.run(['git', *a], cwd=cwd, check=True, capture_output=True, text=True).stdout


# ---- the odd days: each edits the saved inputs of one copy ----
class Data:
    def __init__(s, copy): s.copy = copy

    def edit(s, path, fn):
        p = os.path.join(s.copy, path); d = json.load(open(p)); d = fn(d) or d
        with open(p, 'w') as fh: json.dump(d, fh)

    def slates(s, fn):
        def go(d):
            for sp in SPORTS: d[sp]['games'] = fn(sp, d[sp]['games'])
        s.edit('app/data/game_slates.json', go)


def no_games(D):
    """No sport has a game: the slate, the CBB and CFB model inputs and the CFB schedule probe are all empty."""
    D.slates(lambda sp, g: [])
    D.edit('app/data/cbb_v2.json', lambda d: d.update(games={}))
    D.edit(f'{V4}/probe.json', lambda d: d.update(games=[]))
    D.edit('app/data/cfb_usage.json', lambda d: d.update(games=[]))


def undecided(D):
    """Each sport has a tournament game with one team not known yet ("TBD"), and no line."""
    def add(sp, games):
        g = dict(games[-1], id=f'9990{SPORTS.index(sp)}', h='TBD'); g.pop('ln', None)
        return games + [g]
    D.slates(add)


def no_lines(D):
    """Games are on, but no book has posted a price."""
    D.slates(lambda sp, games: [{k: v for k, v in g.items() if k != 'ln'} for g in games])


def season_over(D):
    """Every game on file has already been played and nothing new is scheduled (the clock is 30 days later)."""


ODD = collections.OrderedDict(no_games=no_games, undecided=undecided, no_lines=no_lines, season_over=season_over)
LATER = {'season_over': 30 * 86400}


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


def run_day(copy, day, now, site):
    """All steps for one day in one copy -> {step: None if it finished, else the end of its output}."""
    if day in ODD: ODD[day](Data(copy))
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'LANG', 'TMPDIR') if k in os.environ}   # no keys
    clock = dt.datetime.fromtimestamp(now + LATER.get(day, 0), dt.timezone.utc)
    env.update(PYTHONPATH=site, PYTHONHASHSEED='0', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', TZ='UTC', LD_PRELOAD=FAKETIME, FAKETIME=f'@{clock:%Y-%m-%d %H:%M:%S}')
    out = {}
    for name, folder, cmd in STEPS:
        if not os.path.exists(os.path.join(copy, folder, cmd[1])): continue   # the step is new or was removed
        try:
            r = subprocess.run(cmd, cwd=os.path.join(copy, folder), env=env, capture_output=True, text=True, timeout=600)
            out[name] = None if r.returncode == 0 else '\n'.join((r.stdout + r.stderr).strip().split('\n')[-6:])
        except subprocess.TimeoutExpired: out[name] = 'still running after 10 minutes'
    return out


def read(copy, name):
    try: return json.load(open(os.path.join(copy, 'app', 'data', name)))
    except (OSError, ValueError): return {}


def scores(copy):
    return {(sp, i): (g['A'], f"{g['a']} at {g['h']}") for sp in SPORTS
            for i, g in (read(copy, f'{sp.lower()}_game.json').get('games') or {}).items() if g.get('A')}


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
    open(os.path.join(site, 'sitecustomize.py'), 'w').write(SITE)
    # a job-written file that this branch also edits (such as trust.json) is taken from the branch and from main, not the saved day
    files = [f for f in files if f not in changed]; refs = {'before': (base, files), 'after': ('HEAD', files)}; R = {'before': {}, 'after': {}}; lock = threading.Lock()

    def one(job):
        which, day = job; copy = f'{tmp}/{which}-{day}'
        with lock: make_copy(copy, *refs[which])   # git allows one checkout at a time
        try:
            R[which][day] = run_day(copy, day, now, site)
            if day == 'normal': R[which]['scores'], R[which]['calls'] = scores(copy), calls(copy)
        finally:
            with lock: git('worktree', 'remove', '--force', copy)
    try:
        with ThreadPoolExecutor(os.cpu_count() or 2) as ex:
            list(ex.map(one, ([('before', 'normal')] if 'normal' in days else []) + [('after', d) for d in days]))
            # a day that crashed is run on main too, to see whether the change caused it
            list(ex.map(one, [('before', d) for d in days if d != 'normal' and any(R['after'][d].values())]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True); git('worktree', 'prune')

    new, old = [], []
    for d in days:
        for step, err in R['after'][d].items():
            if err: (old if R['before'][d].get(step) else new).append((d, step, err))
    L = ['## Test day', '', f'Saved day: {dt.datetime.fromtimestamp(now, dt.timezone.utc):%Y-%m-%d %H:%M} UTC. Days run: {", ".join(days)}. '
         f'Steps per day: {len(R["after"][days[0]])}.', '']
    L.append(f'**{len(new)} new crashes.**' if new else '**No new crashes.**')
    for t, rows in (('', new), (f'{len(old)} crashes that main already has:', old)):
        if rows and t: L += ['', t]
        for d, step, err in rows: L += ['', f'- `{d}` day, step "{step}":', '```', err, '```']
    if 'normal' in days:
        L += ['', '**What moved on the normal day**', '', *compare(R['before'], R['after'])]
        if not R['after']['scores'] or not R['after']['calls']: L += ['', '**Nothing to compare: the normal day wrote no projections or no priced bets.**']; new.append(None)
    text = '\n'.join(L) + '\n'; print(text)
    if o.report: open(o.report, 'a').write(text)
    return 1 if new else 0


if __name__ == '__main__': sys.exit(main())
