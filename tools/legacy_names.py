"""Old -> new folder and file names (J 2026-12-05, model naming rollout step 6).

The repo renamed its model folders to job names (models/nfl_ab -> models/nfl_game, models/model-b -> models/pricing/shared,
models/team-strength -> models/team_ratings, ...) and the data files named after them (app/data/nfl_ab.json -> nfl_game.json,
model_a.json -> projections.json). The Claude project folder still uses the old
names. It is an archive now: the script that copied it over this repo was removed 2026-12-24. This file keeps the map for reading
older notes, and checks that no old name comes back.

    python3 tools/legacy_names.py check                  # list old names still in repo code (exit 1 if any)
"""
import os, re, subprocess, sys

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


def rewrite(text, path=''):
    if path.startswith(KEEP_OLD): return text
    for a, b in RULES: text = re.sub(a, b, text)
    return text


def check():
    bad = []
    files = subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True, text=True).stdout.split('\n')
    for f in files:
        if not f.endswith(('.py', '.js', '.sh', '.yml', '.html')) or f.startswith(KEEP_OLD + ('public/',)) or '/history/' in f: continue
        if f in ('tools/legacy_names.py', 'tools/ci.sh'): continue   # these name the old files on purpose
        t = open(os.path.join(ROOT, f)).read()
        if rewrite(t, f) != t: bad.append(f)
    print('\n'.join(bad) or 'ok: no old folder or file names in code')
    return 1 if bad else 0


if __name__ == '__main__':
    if sys.argv[1:2] == ['check']: sys.exit(check())
    else: print(__doc__)
