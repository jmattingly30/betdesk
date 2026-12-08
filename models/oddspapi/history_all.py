"""Full odds history for research (J 2026-12-07, wagering edge threads): every settled game since 2026-01-13 in all six
sports, every Colorado-legal book OddsPapi carries plus Pinnacle, EVERY pre-game price change (not just open/close).

Runs in GitHub Actions (.github/workflows/odds-history.yml), unattended, in chunks of up to ~5.5 h, resuming from the
state kept in the Actions cache. Each chunk uploads its new data as a private run file (artifact "odds-history-<run id>"), never committed: the repo is
public and the data is OddsPapi's. Get them with tools/get_odds_history.sh.

Cost: /historical-odds is FREE for settled games but takes at most 3 books per call and one call every ~5 s per key.
Each call takes ~20 s to download, so up to W calls are in flight at once with their STARTS spaced GAP seconds apart
(the rate the free plan allows). Fixture lists are billable: one call per tournament, refreshed every 3 days.
Books a sport never prices (no prices in its first 40 games) are dropped for that sport to save calls.

Shared key: the job pauses while any "Bet Desk ..." workflow run is in progress or queued (the morning/noon/night
sweeps and the 4:30 am closing-line pull use the same OddsPapi key).

Order (J 2026-12-07): pass 1 = each sport's CURRENT season (newest first) in the order CBB, CFB, NHL, NFL, NBA, so every
sport's research thread gets usable data early; pass 2 = January-June 2026 for the same sports; MLB (2026 season) last.

STATE (small, kept in the Actions cache): per sport fixtures.json, meta.json, done_g<k>.txt (fixture ids pulled per group).
OUT (this chunk's data only; the workflow uploads it as artifact "odds-history-<run id>"): <OUT>/<lg>/g<k>_<run>.jsonl.gz
(k = book group), one line per fixture:
  {fid, start, p1, p2, t (tournament), books: {book: {marketId: {outcomeId: {playerId: [[iso time, price, limit, active], ...]}}}}}
Only pre-game prices; consecutive repeats (same price and active flag) dropped; alt lines never priced between 1.40 and 3.00
are dropped (moneylines always kept). Market ids -> names: op/markets.json.
  python3 models/oddspapi/history_all.py STATE_DIR OUT_DIR MINUTES
"""
import urllib.request, urllib.parse, urllib.error
import os, sys, json, gzip, time, threading, subprocess, datetime as dt
from concurrent.futures import ThreadPoolExecutor

KEY = os.environ['ODDSPAPI_API_KEY']; BASE = 'https://api.oddspapi.io/v4'
STATE, OUT, MINUTES = sys.argv[1], sys.argv[2], float(sys.argv[3])
RUN = os.environ.get('GITHUB_RUN_ID', 'local')
END = time.time() + MINUTES * 60
GAP, W = 5.3, 4
SINCE = '2026-01-13'
LEAGUES = [('cbb', [648, 28370]), ('cfb', [27653]), ('nhl', [234]), ('nfl', [31]), ('nba', [132]), ('mlb', [109])]
SEASON_START = {'cbb': '2026-10-01', 'cfb': '2026-08-01', 'nhl': '2026-09-15', 'nfl': '2026-08-01', 'nba': '2026-10-01', 'mlb': '2026-03-01'}
GROUPS = [['pinnacle', 'draftkings', 'fanduel'], ['betmgm', 'caesars', 'espnbet'], ['fanatics', 'betrivers', 'hardrockbet'], ['bet365', 'circasports', 'betonline.ag']]
PROBE = 40
ts = lambda s: dt.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
now = time.time()


def get(path, **q):
    """GET with retries. Uses urllib (the same client the desk's op_live.py uses successfully from GitHub runners);
    falls back to curl. Prints the first network error of each call so a failed run says why."""
    q['apiKey'] = KEY
    url = BASE + path + '?' + urllib.parse.urlencode(q, safe=',')
    last = ''
    for i in range(4):
        code, body = None, ''
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'betdesk-research/1.0', 'Accept': 'application/json'})
            with urllib.request.urlopen(req, timeout=120) as r: code, body = r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            code, body = e.code, (e.read() or b'').decode(errors='replace')
        except Exception as e:
            last = f'urllib {type(e).__name__}: {e}'
            r = subprocess.run(['curl', '-sS', '--max-time', '120', '-w', '\n%{http_code}', url], capture_output=True, text=True)
            b, _, c = r.stdout.rpartition('\n')
            if c not in ('000', ''): code, body = int(c), b
            else: last += f' | curl: {r.stderr.strip()[:200]}'
        if code == 200:
            try: return json.loads(body)
            except ValueError: last = 'bad json'
        elif code == 429: time.sleep(10 * (i + 1)); continue
        elif code == 404: return {'_error': 404}
        elif code is not None: return {'_error': code, 'body': body[:200]}
        time.sleep(10 * (i + 1))
    print('network error', path, last.replace(KEY, '***')[:300], flush=True)
    return {'_error': 'net'}


def desk_busy():
    """True while a Bet Desk workflow run (they share the OddsPapi key) is in progress or queued."""
    try:
        for st in ('in_progress', 'queued'):
            out = subprocess.run(['gh', 'api', f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs?status={st}&per_page=50",
                                  '--jq', '[.workflow_runs[] | select(.name | startswith("Bet Desk"))] | length'], capture_output=True, text=True, timeout=30)
            if out.stdout.strip() not in ('', '0'): return True
    except Exception: pass
    return False


_busy = {'t': 0, 'v': False}
def wait_desk():
    while True:
        if time.time() - _busy['t'] > 60: _busy['v'] = desk_busy(); _busy['t'] = time.time()
        if not _busy['v']: return
        time.sleep(60)


class FixtureError(Exception):
    pass


def fixtures(lg, tids):
    path = f'{STATE}/{lg}/fixtures.json'
    if os.path.exists(path) and now - os.path.getmtime(path) < 3 * 86400: return json.load(open(path))
    F, bad = [], []
    for t in tids:
        d = get('/fixtures', tournamentId=t)
        if isinstance(d, list): F += d
        else: bad.append(t); print(lg, t, 'fixture list error', str(d)[:200], flush=True)
        time.sleep(GAP)
    if F and not bad: json.dump(F, open(path, 'w')); return F
    if os.path.exists(path): return json.load(open(path))
    if bad: raise FixtureError(f'{lg}: no fixture list for tournaments {bad}')
    return F


ML = {str(m['marketId']) for m in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'op', 'markets.json')))
      if m['marketName'].startswith('Winner') or m.get('marketType') in ('1x2', 'moneyline')}
NEAR = (1.4, 3.0)   # keep a line (market x player) only if some price on it was ever in this range: drops far alt-line ladders


def slim(h, start):
    out = {}
    for b, v in (h.get('bookmakers') or {}).items():
        bm = {}
        for mid, m in (v.get('markets') or {}).items():
            by_pid = {}
            for oid, o in (m.get('outcomes') or {}).items():
                for pid, hist in (o.get('players') or {}).items():
                    q, last = [], None
                    for x in sorted(hist, key=lambda x: x['createdAt']):
                        if ts(x['createdAt']) >= start: break
                        k = (x.get('price'), int(x.get('active', True)))
                        if k != last: q.append([x['createdAt'], x.get('price'), x.get('limit'), k[1]]); last = k
                    if q: by_pid.setdefault(pid, {})[oid] = q
            outs = {}
            for pid, oo in by_pid.items():
                near = mid in ML or any(NEAR[0] <= (y[1] or 0) <= NEAR[1] for q in oo.values() for y in q)
                if near:
                    for oid, q in oo.items(): outs.setdefault(oid, {})[pid] = q
            if outs: bm[mid] = outs
        if bm: out[b] = bm
    return out


TOTAL = [0]


def run_league(lg, tids, phase, ks=(0, 1, 2, 3)):
    os.makedirs(f'{STATE}/{lg}', exist_ok=True)
    F = [f for f in fixtures(lg, tids) if f.get('statusId') == 2 and SINCE <= f['startTime'] and ts(f['startTime']) < now - 6 * 3600]
    cur = SEASON_START[lg]
    F = [f for f in F if (f['startTime'] >= cur) == (phase == 'current') or lg == 'mlb']
    F.sort(key=lambda f: -ts(f['startTime']))   # newest first
    meta_p = f'{STATE}/{lg}/meta.json'
    meta = json.load(open(meta_p)) if os.path.exists(meta_p) else {'seen': {}, 'priced': {}, 'dropped': []}
    todo = []
    for k, grp in enumerate(GROUPS):
        if k not in ks: continue
        p = f'{STATE}/{lg}/done_g{k}.txt'
        done = set(open(p).read().split()) if os.path.exists(p) else set()
        todo += [(k, f) for f in F if f['fixtureId'] not in done]
    todo.sort(key=lambda kf: (-ts(kf[1]['startTime']), kf[0]))
    TOTAL[0] += len(F)
    print(lg, phase, 'groups', list(ks), 'fixtures', len(F), 'calls left', len(todo), 'dropped groups', meta['dropped'], flush=True)
    lk, wl = threading.Lock(), threading.Lock(); nxt = [0.0]; n = [0]

    nop = f'{STATE}/{lg}/noodds.txt'
    noodds = set(open(nop).read().split()) if os.path.exists(nop) else set()

    def job(kf, skip=False):
        k, f = kf
        if time.time() > END or k in meta['dropped']: return
        if skip:   # the first group already got 404 (OddsPapi has no odds for this game at all): record it without a call
            h = {'_error': 404, 'skipped': True}
            return _save(k, f, h)
        with lk:
            wait_desk()
            w = nxt[0] - time.time()
            if w > 0: time.sleep(w)
            nxt[0] = time.time() + GAP
        if time.time() > END: return
        grp = [b for b in GROUPS[k]]
        h = get('/historical-odds', fixtureId=f['fixtureId'], bookmakers=','.join(grp))
        return _save(k, f, h)

    def _save(k, f, h):
        rec = {'fid': f['fixtureId'], 'start': f['startTime'], 'p1': f.get('participant1Name'), 'p2': f.get('participant2Name'), 't': f.get('tournamentId')}
        if '_error' in h:
            if h['_error'] in ('net', 429) or (isinstance(h['_error'], int) and h['_error'] >= 500): return   # retry next chunk
            rec['err'] = h
        else: rec['books'] = slim(h, ts(f['startTime']))
        with wl:
            os.makedirs(f'{OUT}/{lg}', exist_ok=True)
            with gzip.open(f'{OUT}/{lg}/g{k}_{RUN}.jsonl.gz', 'at') as fh: fh.write(json.dumps(rec, separators=(',', ':')) + '\n')
            with open(f'{STATE}/{lg}/done_g{k}.txt', 'a') as fh: fh.write(f['fixtureId'] + '\n')
            s = meta['seen'].setdefault(str(k), 0) + 1; meta['seen'][str(k)] = s
            if rec.get('books'): meta['priced'][str(k)] = meta['priced'].get(str(k), 0) + 1
            if k > 0 and s >= PROBE and not meta['priced'].get(str(k)) and k not in meta['dropped']:
                meta['dropped'].append(k); print(lg, 'group', GROUPS[k], 'never priced in', s, 'games: dropped', flush=True)
            json.dump(meta, open(meta_p, 'w'))
            n[0] += 1
            if n[0] % 100 == 0: print(lg, n[0], f['startTime'], time.strftime('%H:%M:%S'), flush=True)
            if h.get('_error') == 404 and not h.get('skipped') and f['fixtureId'] not in noodds:
                noodds.add(f['fixtureId'])
                with open(nop, 'a') as fh: fh.write(f['fixtureId'] + '\n')
        return h.get('_error')

    # one worker per game, groups in order: a 404 on the first call means no odds anywhere, so the other groups are skipped
    # (2026-12-08: ~53% of CBB listings are 404, and each used to cost 4 calls of ~5.3 s)
    by_fx = {}
    for k, f in todo: by_fx.setdefault(f['fixtureId'], []).append((k, f))

    def fx_job(items):
        for kf in sorted(items, key=lambda x: x[0]):
            if time.time() > END: return
            job(kf, skip=kf[1]["fixtureId"] in noodds)

    with ThreadPoolExecutor(W) as ex: list(ex.map(fx_job, list(by_fx.values())))
    left = sum(1 for k, f in todo if k not in meta['dropped']) - n[0]
    print(lg, 'pulled', n[0], 'left', max(left, 0), flush=True)
    return left <= 0


if __name__ == '__main__':
    all_done = True
    # J 2026-12-08 (option on the card): Pinnacle/DK/FD (group 0) for every sport first, then the other 9 books
    base = [(lg, t, 'current') for lg, t in LEAGUES if lg != 'mlb'] + [(lg, t, 'older') for lg, t in LEAGUES if lg != 'mlb'] + [('mlb', [109], 'all')]
    plan = [(lg, t, ph, (0,)) for lg, t, ph in base] + [(lg, t, ph, (1, 2, 3)) for lg, t, ph in base]
    for lg, tids, phase, ks in plan:
        if time.time() > END: all_done = False; break
        try: ok = run_league(lg, tids, phase, ks)
        except FixtureError as e:
            # an empty or failed fixture list is NOT "done": stop this piece without the DONE flag (exit 3 = retry later)
            print('STOP:', e, '- not marking done; the next piece or the cron retries', flush=True); sys.exit(3)
        if not ok: all_done = False; break
    if all_done and TOTAL[0] == 0:
        print('STOP: zero settled fixtures across every sport - something is wrong, not marking done', flush=True); sys.exit(3)
    if all_done: open(f'{STATE}/DONE', 'w').write(dt.datetime.utcnow().isoformat())
    print('all done' if all_done else 'more to pull next chunk', flush=True)
