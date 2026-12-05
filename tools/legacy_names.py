"""Old -> new folder and file names (J 2026-12-05, model naming rollout step 6).

The repo renamed its model folders to job names (models/nfl_ab -> models/nfl_game, models/model-b -> models/pricing/shared,
models/team-strength -> models/team_ratings, ...) and the data files named after them (app/data/nfl_ab.json -> nfl_game.json,
model_a.json -> projections.json). The Claude project folder (/mnt/project-files/sports-analytics) still uses the old names, so
tools/sync_from_project.sh goes through this file: it reads each repo file from its OLD project path and rewrites old paths in
the copied text, so a sync can never bring an old name back.

    python3 tools/legacy_names.py sync <project dir>     # step 1 + 2 of sync_from_project.sh
    python3 tools/legacy_names.py check                  # list old names still in repo code (exit 1 if any)
"""
import os, re, subprocess, sys, shutil

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
# repo (new) path prefix -> project folder (old) path prefix
FOLDERS = [('models/nfl_game', 'models/nfl_ab'), ('models/cbb_game', 'models/cbb_ab'), ('models/nba_game', 'models/nba_ab'),
           ('models/cfb_game', 'models/cfb_ab'), ('models/nhl_game', 'models/nhl_sim'), ('models/tennis_match', 'models/tennis_ab'),
           ('models/pricing/shared', 'models/model-b'), ('models/cfb_epa_ratings', 'models/cfb-v3'), ('models/cfb_ppa_j', 'models/cfb-v2'),
           ('models/cbb_tempo', 'models/cbb'), ('models/nba_lineup', 'models/nba-team'), ('models/team_ratings', 'models/team-strength')]
DATA = [('nfl_game', 'nfl_ab'), ('cbb_game', 'cbb_ab'), ('nba_game', 'nba_ab'), ('cfb_game', 'cfb_ab'), ('nhl_game', 'nhl_sim'),
        ('tennis_match', 'tennis_ab'), ('projections', 'model_a')]
FILES = [('projection_sim_test', 'model_a_sim_test'), ('projection_test', 'model_a_test'), ('tiers_test', 'model_b_test'),
         ('export_projections', 'export_model_a')]
# text rewrites, old -> new (paths only; prose such as "team-strength model" or research/model-b-confidence-2026-11 is left)
RULES = [(r'models/model-b(?![-\w])', 'models/pricing/shared'), (r"'\.\.', 'model-b'", "'..', 'pricing', 'shared'"),
         (r'\.\./model-b(?![-\w])', '../pricing/shared'), (r'(?<![-\w/])model-b/', 'pricing/shared/'),
         (r'(?<![A-Za-z0-9])(nfl|cbb|nba|cfb)_ab(?![A-Za-z0-9])', r'\1_game'), (r'(?<![A-Za-z0-9])tennis_ab(?![A-Za-z0-9])', 'tennis_match'),
         (r'(?<![A-Za-z0-9])nhl_sim(?![A-Za-z0-9])', 'nhl_game'), (r'(?<![\w-])cfb-v3(?![\w-])', 'cfb_epa_ratings'),
         (r'models/cfb-v2(?![\w-])', 'models/cfb_ppa_j'), (r'models/cbb(?![\w-])', 'models/cbb_tempo'),
         (r'(models/|\.\./|\')nba-team(?![\w-])', r'\1nba_lineup'), (r'(models/|\.\./|\')team-strength(?![\w-])', r'\1team_ratings'),
         (r'(\}/|\.\./|["\'])nba-team(?=/)', r'\1nba_lineup'), (r'(\}/|\.\./|["\'])team-strength(?=/)', r'\1team_ratings'),
         (r'(\}/|\.\./|["\'])cbb(?=/)', r'\1cbb_tempo'),
         (r'(\}/|\.\./)cbb(?=["\'])', r'\1cbb_tempo'),
         (r'model_a_sim_test', 'projection_sim_test'), (r'model_a_test', 'projection_test'), (r'model_b_test', 'tiers_test'),
         (r'model_a\.json', 'projections.json'), (r'export_model_a', 'export_projections')]
KEEP_OLD = ('archive/', 'app/line_tools.py')   # archive/pre-audit-2026-10-09 keeps the old folder names on disk
TEXT_EXT = ('.py', '.js', '.sh', '.md', '.html', '.yml', '.yaml', '.toml', '.gs', '.txt', '.R')


def to_old(f):
    """Repo path -> the project folder's path for the same file."""
    for n, o in FOLDERS:
        if f == n or f.startswith(n + '/'): f = o + f[len(n):]; break
    d, b = os.path.split(f)
    for n, o in FILES: b = b.replace(n, o)
    for n, o in DATA:
        if d == 'app/data' and b == f'{n}.json': b = f'{o}.json'
    return os.path.join(d, b) if d else b


def rewrite(text, path=''):
    if path.startswith(KEEP_OLD): return text
    for a, b in RULES: text = re.sub(a, b, text)
    return text


def sync(P):
    """Code + model files the repo tracks (step 1) and newer app/data json (step 2), read from their old project paths."""
    n = 0
    files = subprocess.run(['git', 'ls-files', 'app', 'models', 'op', 'archive'], cwd=ROOT, capture_output=True, text=True).stdout.split('\n')
    for f in filter(None, files):
        if f.startswith('app/data/'): continue
        s = os.path.join(P, to_old(f)); r = os.path.join(ROOT, f)
        if not os.path.isfile(s): continue
        if f.endswith(TEXT_EXT):
            try: new = rewrite(open(s).read(), f)
            except UnicodeDecodeError: new = None
            if new is not None:
                if not os.path.exists(r) or open(r).read() != new: open(r, 'w').write(new); n += 1; print('updated', f)
                continue
        if not os.path.exists(r) or open(s, 'rb').read() != open(r, 'rb').read(): shutil.copyfile(s, r); n += 1; print('updated', f)
    for d in ('app/data', 'app/data/odds', 'app/data/odds/op'):
        src = os.path.join(P, d)
        if not os.path.isdir(src): continue
        for b in sorted(os.listdir(src)):
            if not b.endswith('.json'): continue
            nb = next((f'{nw}.json' for nw, o in DATA if d == 'app/data' and b == f'{o}.json'), b)
            f = f'{d}/{nb}'; s = os.path.join(src, b); r = os.path.join(ROOT, f)
            last = subprocess.run(['git', 'log', '-1', '--format=%ct', '--', f], cwd=ROOT, capture_output=True, text=True).stdout.strip() or '0'
            if os.path.getmtime(s) > int(last) and (not os.path.exists(r) or open(s, 'rb').read() != open(r, 'rb').read()):
                os.makedirs(os.path.dirname(r), exist_ok=True); shutil.copyfile(s, r); print('data', f)
    print('updated', n, 'tracked files')


def check():
    bad = []
    files = subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True, text=True).stdout.split('\n')
    for f in files:
        if not f.endswith(('.py', '.js', '.sh', '.yml', '.html')) or f.startswith(KEEP_OLD + ('public/',)) or '/history/' in f: continue
        if f in ('tools/legacy_names.py', 'tools/ci.sh', 'tools/sync_from_project.sh'): continue   # these name the old files on purpose
        t = open(os.path.join(ROOT, f)).read()
        if rewrite(t, f) != t: bad.append(f)
    print('\n'.join(bad) or 'ok: no old folder or file names in code')
    return 1 if bad else 0


if __name__ == '__main__':
    if sys.argv[1:2] == ['sync']: sync(sys.argv[2])
    elif sys.argv[1:2] == ['check']: sys.exit(check())
    else: print(__doc__)
