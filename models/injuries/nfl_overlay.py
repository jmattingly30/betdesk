"""ESPN confirmed outs for the NFL game model (J 2026-12-04: Purdy/Skattebo news must reach the game score before kickoff).

The NFL game score (app/export_games.py: qb_change.depth_starters + injury_test.current) and the NFL sim
(rebuild/shadow/shadow.py) read the nflverse injury report, which updates about once a day (~07:00 UTC) and has no game
statuses until Friday's final report. The ESPN scan (models/injuries/scan.py -> app/data/injuries.json) runs on the
morning, noon, night and Sunday 9 am runs. This adds ESPN's Out and Doubtful players to this week's nflverse rows, so
the same rule the models were fitted on (Out or Doubtful on the report counts; Questionable does not) sees the latest
news. Injured Reserve / suspension are not added: those players are off the weekly report and already out of the
ratings, as in the fit. Nothing is ever taken off the nflverse report.

overlay(inj, week) -> the nflverse injuries frame plus/with ESPN Out/Doubtful rows for that week (gsis ids from the
nflverse players table by ESPN id; ESPN's own name where no id matches). If injuries.json is missing or over 36 hours
old, inj comes back unchanged."""
import os, json, datetime
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(f'{HERE}/../..')
INJ_JSON = f'{ROOT}/app/data/injuries.json'
PLAYERS_URL = 'https://github.com/nflverse/nflverse-data/releases/download/players/players.parquet'
MAX_AGE_H = 36
STATUSES = ('Out', 'Doubtful')


def espn_outs(path=INJ_JSON):
    """[{team, espn_id, name, pos, status}] for ESPN Out/Doubtful NFL entries (manual.json rows the scan merged count too)."""
    if not os.path.exists(path): return []
    d = json.load(open(path))
    try:
        made = datetime.datetime.strptime(d['made'], '%Y-%m-%d %H:%M UTC').replace(tzinfo=datetime.timezone.utc)
    except Exception: return []
    if datetime.datetime.now(datetime.timezone.utc) - made > datetime.timedelta(hours=MAX_AGE_H):
        print('ESPN overlay: injuries.json is', d['made'], '(over 36 h old), not used'); return []
    out = []
    for team, rows in (d.get('NFL') or {}).items():
        for r in rows:
            st = r.get('st') or ''
            if st not in STATUSES and not (r.get('src') == 'manual' and r.get('p') is not None and r['p'] <= 0.25): continue
            out.append(dict(team=team, espn_id=r.get('pid'), name=r.get('n'), pos=r.get('pos'), status='Doubtful' if st == 'Doubtful' else 'Out'))
    return out


def _players(cache_dir):
    f = f'{cache_dir}/players.parquet'
    if not os.path.exists(f) or os.path.getmtime(f) < __import__('time').time() - 7 * 86400:
        try:
            import urllib.request; os.makedirs(cache_dir, exist_ok=True); urllib.request.urlretrieve(PLAYERS_URL, f)
        except Exception as e: print('ESPN overlay: players table download failed', e)
    if not os.path.exists(f): return {}
    p = pd.read_parquet(f, columns=['gsis_id', 'display_name', 'espn_id', 'position']).dropna(subset=['espn_id', 'gsis_id'])
    return {int(float(e)): (g, n, pos) for e, g, n, pos in zip(p.espn_id, p.gsis_id, p.display_name, p.position)}


POS = {'OT': 'T', 'OL': 'T', 'DL': 'DT', 'EDGE': 'DE', 'PK': 'K'}   # ESPN -> nflverse report spellings


def overlay(inj, week, cache_dir='/tmp/claude-0/nfldl', path=INJ_JSON, quiet=False):
    rows = espn_outs(path)
    if not rows or week is None: return inj
    ids = _players(cache_dir)
    inj = inj.copy(); wk = inj.week == week; added, changed = [], []
    for r in rows:
        g, nm, pos = ids.get(int(r['espn_id']), (None, r['name'], None)) if r.get('espn_id') else (None, r['name'], None)
        pos = POS.get(r['pos'], r['pos']) or pos
        hit = wk & inj.team.eq(r['team']) & ((inj.gsis_id.eq(g)) if g else inj.full_name.eq(nm))
        if hit.any():
            cur = inj.loc[hit, 'report_status'].iloc[0]
            if cur in STATUSES: continue
            inj.loc[hit, 'report_status'] = r['status']; changed.append(f"{r['team']} {nm} {cur if isinstance(cur, str) else 'no status'} -> {r['status']}")
        else:
            new = {c: None for c in inj.columns}
            new.update(season=int(inj.season.max()) if len(inj) else None, week=week, team=r['team'], gsis_id=g, full_name=nm,
                       position=pos, report_status=r['status'])
            for c in ('game_type', 'season_type'):
                if c in inj.columns: new[c] = 'REG'
            inj = pd.concat([inj, pd.DataFrame([new])], ignore_index=True); added.append(f"{r['team']} {nm} {r['status']}")
            wk = inj.week == week
    if not quiet: print(f'ESPN overlay week {week}: {len(changed)} status updates, {len(added)} added', (changed + added)[:40])
    return inj
