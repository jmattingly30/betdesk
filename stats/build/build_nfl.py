"""Build the NFL half of the stats site: one JSON per player, a search index and season leaderboards.

Inputs (never committed; see stats/README.md):
  APV_DIR  folder with the APV engine outputs (default /mnt/project-files/apv)
           apv_nfl_all_players.csv           one row per player-season (every position, 1999+)
           APV_line_leaderboards_nfl.xlsx    'All seasons' sheet: regular (line out) vs line dependent values, offense 2016+
  PBP_DIR  nflverse play-by-play parquet files pbp_{season}.parquet (default /tmp/apv/nfl);
           missing seasons are downloaded from the nflverse release.
Output: stats/site/data/nfl/ (git-ignored)
  index.json             [[pid, name, pos, last team, first season, last season], ...]
  leaders/{season}.json  every player-season row with percentiles, for the leaderboard page
  p/{pid}.json           player page data

Rules this follows (J, 2026-12-04):
  - every shaded value is a league percentile within the same position and season (qualified pool);
  - the regular APV+ / APAR / APV Total are the line-out versions; 'line dependent' keeps the line's share;
  - play maps exist for NFL only.
"""
import json, os, sys, math, urllib.request
from pathlib import Path
import numpy as np, pandas as pd

APV_DIR = Path(os.environ.get('APV_DIR', '/mnt/project-files/apv'))
PBP_DIR = Path(os.environ.get('PBP_DIR', '/tmp/apv/nfl'))
OUT = Path(__file__).resolve().parents[1] / 'site' / 'data' / 'nfl'
MAP_FROM = int(os.environ.get('MAP_FROM', 2016))      # first season with play maps (keeps player files small)
PBP_URL = 'https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{y}.parquet'

OFF = ['QB', 'RB', 'WR', 'TE']
# qualified pools for percentiles (same as the mockups)
def qualified(pos, season, games, volume):
    v = 0 if pd.isna(volume) else volume
    if pos == 'QB': return v >= 150
    if pos == 'RB': return v >= 60
    if pos == 'WR': return v >= (30 if season == 2026 else 40)
    if pos == 'TE': return v >= 20
    return games >= 7

def pct(pool, v, lower=False):
    """Share of the pool below v, 0-100 (lower=True: smaller is better)."""
    if v is None or (isinstance(v, float) and math.isnan(v)) or pool is None or len(pool) == 0: return None
    a = np.asarray(pool, float); a = a[~np.isnan(a)]
    if not len(a): return None
    return int(round(((a > v) if lower else (a < v)).mean() * 100))

def r(v, d=1):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), d)

def pbp(y):
    f = PBP_DIR / f'pbp_{y}.parquet'
    if not f.exists():
        PBP_DIR.mkdir(parents=True, exist_ok=True)
        print('downloading pbp', y); urllib.request.urlretrieve(PBP_URL.format(y=y), f)
    cols = ['game_id', 'season_type', 'week', 'posteam', 'defteam', 'home_team', 'play_type', 'pass', 'qb_dropback', 'sack', 'qb_spike', 'qb_scramble',
            'passer_player_id', 'receiver_player_id', 'rusher_player_id', 'pass_location', 'air_yards', 'yards_after_catch', 'complete_pass', 'interception',
            'touchdown', 'td_team', 'run_location', 'run_gap', 'yards_gained', 'epa', 'success', 'cpoe']
    p = pd.read_parquet(f, columns=cols)
    return p[(p.season_type == 'REG') & p.epa.notna()]

# ---------------------------------------------------------------- season table
def load_players():
    A = pd.read_csv(APV_DIR / 'apv_nfl_all_players.csv')
    L = pd.read_excel(APV_DIR / 'APV_line_leaderboards_nfl.xlsx', 'All seasons').rename(columns={
        'APV+': 'ld_apvp', 'APV+ (line out)': 'lo_apvp', 'APAR': 'ld_apar', 'APAR (line out)': 'lo_apar', 'APV Total': 'ld_tot', 'APV Total (line out)': 'lo_tot'})
    A = A.merge(L[['season', 'name', 'team', 'ld_apvp', 'lo_apvp', 'ld_apar', 'lo_apar', 'ld_tot', 'lo_tot']], on=['season', 'name', 'team'], how='left')
    split = A.lo_apvp.notna()
    # regular = line out where the split exists, otherwise the one value we have (defense, pre-2016)
    A['apvp'] = np.where(split, A.lo_apvp, A.APVp); A['apar_r'] = np.where(split, A.lo_apar, A.apar)
    A['tot'] = A.lo_tot
    A['q'] = [qualified(p, s, g, v) for p, s, g, v in zip(A.pos_group, A.season, A.games, A.volume)]
    return A

def pbp_rates(seasons):
    """Per player-season box rates from play-by-play: QB, receiving, rushing."""
    rows = []
    for y in seasons:
        p = pbp(y)
        db = p[(p.qb_dropback == 1) & p.passer_player_id.notna()]
        g = db.groupby('passer_player_id').agg(db_n=('epa', 'size'), epa_db=('epa', 'mean'), succ_db=('success', 'mean'), sack_rate=('sack', 'mean'), cpoe=('cpoe', 'mean'))
        att = p[(p['pass'] == 1) & (p.sack != 1) & p.passer_player_id.notna() & (p.qb_spike != 1)]
        g2 = att.groupby('passer_player_id').agg(adot=('air_yards', 'mean'), ypa=('yards_gained', lambda s: s.where(att.loc[s.index, 'complete_pass'] == 1, 0).sum() / max(1, len(s))))
        q = g.join(g2).reset_index().rename(columns={'passer_player_id': 'pid'})
        t = p[(p['pass'] == 1) & p.receiver_player_id.notna() & (p.sack != 1)]
        h = t.groupby('receiver_player_id').agg(tgt=('epa', 'size'), epa_tgt=('epa', 'mean'), catch=('complete_pass', 'mean'),
            ypt=('yards_gained', lambda s: s.where(t.loc[s.index, 'complete_pass'] == 1, 0).sum() / max(1, len(s))), adot_t=('air_yards', 'mean')).reset_index().rename(columns={'receiver_player_id': 'pid'})
        ru = p[(p.play_type == 'run') & p.rusher_player_id.notna() & (p.qb_scramble != 1)]
        k = ru.groupby('rusher_player_id').agg(car=('epa', 'size'), epa_car=('epa', 'mean'), succ_car=('success', 'mean'), ypc=('yards_gained', 'mean')).reset_index().rename(columns={'rusher_player_id': 'pid'})
        m = q.merge(h, on='pid', how='outer').merge(k, on='pid', how='outer'); m['season'] = y
        rows.append(m)
    return pd.concat(rows, ignore_index=True)

# stat sets shown per position: (key, label, decimals, lower_is_better)
VALUE = [('apvp', 'APV+', 1, False), ('ld_apvp', 'Line dependent APV+', 1, False), ('apar_r', 'APAR', 1, False), ('ld_apar', 'Line dependent APAR', 1, False), ('tot', 'APV Total', 1, False), ('ld_tot', 'Line dependent APV Total', 1, False)]
PROD = {
    'QB': [('epa_db', 'EPA per dropback', 3, False), ('succ_db', 'Success rate', 3, False), ('cpoe', 'CPOE', 1, False), ('ypa', 'Yards per attempt', 1, False), ('adot', 'Avg depth of throw', 1, False), ('sack_rate', 'Sack rate', 3, True)],
    'WR': [('epa_tgt', 'EPA per target', 3, False), ('ypt', 'Yards per target', 1, False), ('catch', 'Catch rate', 3, False), ('adot_t', 'Avg depth of target', 1, False)],
    'RB': [('epa_car', 'EPA per carry', 3, False), ('succ_car', 'Rush success rate', 3, False), ('ypc', 'Yards per carry', 1, False), ('epa_tgt', 'EPA per target', 3, False)],
    'DEF': [('tkl_pg', 'Tackles per game', 2, False), ('tfl_pg', 'TFL per game', 2, False), ('sacks_pg', 'Sacks per game', 2, False), ('qb_hits_pg', 'QB hits per game', 2, False),
            ('pbu_pg', 'Passes defended per game', 2, False), ('ints_pg', 'INTs per game', 2, False), ('run_stops_pg', 'Run stops per game', 2, False)],
}
PROD['TE'] = PROD['WR']
def prod_set(pos): return PROD.get(pos, PROD['DEF'])

def build_table(A, R):
    A = A.merge(R, on=['season', 'pid'], how='left')
    for c in ['tkl', 'tfl', 'sacks', 'pbu', 'ints']: A[c + '_pg'] = A[c] / A.games
    rows = {}
    for (s, pos), g in A.groupby(['season', 'pos_group']):
        pool = g[g.q]
        keys = VALUE + prod_set(pos)
        for rr in g.itertuples():
            d = {'season': int(s), 'team': rr.team, 'pos': pos, 'games': int(rr.games), 'vol': None if pd.isna(rr.volume) else int(rr.volume), 'q': bool(rr.q)}
            for k, _, dec, low in keys:
                v = getattr(rr, k)
                d[k] = r(v, dec); d[k + '_p'] = pct(pool[k].values, v, low) if not pd.isna(v) else None
            rows[(rr.pid, int(s), rr.team)] = d
    return rows

# ---------------------------------------------------------------- play maps
SIDE = {'left': 0, 'middle': 1, 'right': 2}
RUNGAPS = [('left', 'end'), ('left', 'tackle'), ('left', 'guard'), ('middle', None), ('right', 'guard'), ('right', 'tackle'), ('right', 'end')]
def band(a): return np.select([a >= 20, a >= 10, a >= 0], [0, 1, 2], 3)
def gap(loc, g): return RUNGAPS.index((loc, None if loc == 'middle' else (g if isinstance(g, str) else 'guard')))

def play_maps(seasons, want):
    """want: {(pid, season)}. Returns {(pid, season): {'pass': [...], 'run': [...], 'zp': [12], 'zr': [7]}}.
    pass row [side, air, yac, kind(0 catch 1 TD 2 inc 3 INT), label]; run row [gap, yds, td, label]; zones = [value, n, pct]."""
    out = {}
    for y in seasons:
        p = pbp(y)
        T = p[(p['pass'] == 1) & p.pass_location.notna() & p.air_yards.notna() & (p.sack != 1) & (p.qb_spike != 1)].copy()
        T['side'] = T.pass_location.map(SIDE); T['d'] = band(T.air_yards.values); T['zone'] = T.d * 3 + T.side
        Rn = p[(p.play_type == 'run') & p.run_location.notna() & p.rusher_player_id.notna() & (p.qb_scramble != 1)].copy()
        Rn['zone'] = [gap(a, b) for a, b in zip(Rn.run_location, Rn.run_gap)]
        # league pools: EPA per play by zone among players with 5+ plays there
        pools = {}
        for role, D, idc in [('qb', T, 'passer_player_id'), ('rec', T, 'receiver_player_id'), ('run', Rn, 'rusher_player_id')]:
            z = D.groupby([idc, 'zone']).epa.agg(['mean', 'size']).reset_index(); z = z[z['size'] >= 5]
            pools[role] = {k: g['mean'].values for k, g in z.groupby('zone')}
        for (pid, s), roles in want.items():
            if s != y: continue
            m = {}
            for role in roles:
                if role in ('qb', 'rec'):
                    idc = 'passer_player_id' if role == 'qb' else 'receiver_player_id'; d = T[T[idc] == pid]
                    rows = []
                    for x in d.itertuples():
                        comp = x.complete_pass == 1; td = comp and x.touchdown == 1 and x.td_team == x.posteam
                        k = 1 if td else 3 if x.interception == 1 else 0 if comp else 2
                        opp = x.defteam
                        lab = f"W{int(x.week)} {'vs' if x.home_team == x.posteam else '@'} {opp}: {['Catch', 'Touchdown', 'Incomplete', 'Interception'][k]}, {int(x.air_yards)} air yds" + (f" + {int(x.yards_after_catch)} after catch" if comp and not pd.isna(x.yards_after_catch) else '')
                        rows.append([int(x.side), int(x.air_yards), int(x.yards_after_catch) if comp and not pd.isna(x.yards_after_catch) else 0, k, lab])
                    zs = []
                    for z in range(12):
                        g = d[d.zone == z]; v = g.epa.mean() if len(g) else None
                        zs.append([r(v, 2), len(g), pct(pools[role].get(z), v) if len(g) >= 5 else None])
                    m['pass'] = rows; m['zp'] = zs; m['passRole'] = role
                else:
                    d = Rn[Rn.rusher_player_id == pid]
                    rows = []
                    for x in d.itertuples():
                        td = x.touchdown == 1 and x.td_team == x.posteam
                        lab = f"W{int(x.week)} {'vs' if x.home_team == x.posteam else '@'} {x.defteam}: {int(x.yards_gained)}-yd run{', TD' if td else ''}"
                        rows.append([int(x.zone), int(x.yards_gained), 1 if td else 0, lab])
                    zs = []
                    for z in range(7):
                        g = d[d.zone == z]; v = g.epa.mean() if len(g) else None
                        zs.append([r(v, 2), len(g), pct(pools['run'].get(z), v) if len(g) >= 5 else None])
                    m['run'] = rows; m['zr'] = zs
            out[(pid, s)] = m
    return out

# ---------------------------------------------------------------- main
def main():
    A = load_players()
    seasons = sorted(A.season.unique())
    last = int(max(seasons))
    R = pbp_rates([s for s in seasons if s >= 2006])
    table = build_table(A, R)
    OUT.mkdir(parents=True, exist_ok=True); (OUT / 'p').mkdir(exist_ok=True); (OUT / 'leaders').mkdir(exist_ok=True)

    # who gets maps: offense players with real volume, MAP_FROM onward
    want = {}
    for x in A[(A.season >= MAP_FROM) & A.pos_group.isin(OFF)].itertuples():
        roles = []
        if x.pos_group == 'QB' and (x.pass_n or 0) >= 20: roles.append('qb')
        if x.pos_group in ('WR', 'TE', 'RB') and (x.rec_n or 0) >= 5: roles.append('rec')
        if x.pos_group == 'RB' and (x.rush_n or 0) >= 10: roles.append('run')
        if roles: want[(x.pid, int(x.season))] = roles
    maps = play_maps([s for s in seasons if s >= MAP_FROM], want)

    index = []
    for pid, g in A.sort_values('season').groupby('pid'):
        top = g.iloc[-1]
        pos = top.pos_group
        pg = {'pid': pid, 'name': top.full_name if isinstance(top.full_name, str) else top['name'], 'pos': pos, 'college': top.college if isinstance(top.college, str) else None,
              'draft': None if pd.isna(top.draft_number) else int(top.draft_number), 'rookie': None if pd.isna(top.rookie_year) else int(top.rookie_year),
              'espn': None if pd.isna(top.espn_id) else int(top.espn_id),
              'value': [[k, l] for k, l, _, _ in VALUE], 'prod': {}, 'seasons': [], 'maps': {}}
        for x in g.itertuples():
            row = table[(pid, int(x.season), x.team)]
            pg['seasons'].append(row); pg['prod'].setdefault(row['pos'], [[k, l, d, lo] for k, l, d, lo in prod_set(row['pos'])])
            mp = maps.get((pid, int(x.season)))
            if mp: pg['maps'][str(int(x.season))] = mp
        (OUT / 'p' / f'{pid}.json').write_text(json.dumps(pg, separators=(',', ':')))
        index.append([pid, pg['name'], pos, top.team, int(g.season.min()), int(g.season.max())])
    (OUT / 'index.json').write_text(json.dumps(index, separators=(',', ':')))

    for s in seasons:
        rows = []
        for x in A[A.season == s].itertuples():
            t = table[(x.pid, int(s), x.team)]
            rows.append([x.pid, x.full_name if isinstance(x.full_name, str) else x.name, t['pos'], t['team'], t['games'], t['vol'], int(t['q'])] +
                        [t[k] for k, *_ in VALUE] + [t[k + '_p'] for k, *_ in VALUE])
        (OUT / 'leaders' / f'{int(s)}.json').write_text(json.dumps({'season': int(s), 'cols': ['pid', 'name', 'pos', 'team', 'games', 'vol', 'q'] + [k for k, *_ in VALUE] + [k + '_p' for k, *_ in VALUE],
                                                                    'labels': {k: l for k, l, *_ in VALUE}, 'rows': rows}, separators=(',', ':')))
    (OUT / 'meta.json').write_text(json.dumps({'seasons': [int(s) for s in seasons], 'last': last, 'mapFrom': MAP_FROM}))
    print('players', len(index), 'maps', len(maps), 'seasons', seasons[0], '-', last)

if __name__ == '__main__':
    main()
