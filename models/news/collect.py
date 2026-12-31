"""Hourly team news for every sport on the desk (2026-12-31): ESPN headlines and roster moves. Free, no key.

python3 models/news/collect.py

Shown on the game page as information only. It never changes a projection, a price or a Bet label: tested 2026-12-31, NHL
roster moves added nothing to the game model, and the other kinds have no saved history to test on yet. That is the second job
here: history/YYYY-MM.jsonl records when each item was FIRST SEEN (`seen`), which is the only honest clock for a later
test, because ESPN dates roster moves by day without a time (and its older NHL dates run 5 days early).

Kept: headlines tagged with one or two teams whose words fit a kind below, and every NFL/NBA/NHL/MLB roster move.
Dropped: recaps, videos, rankings, odds stories. `maybe` marks wording that is not settled ("expected to", "sources", "could").
Not covered: ESPN returns at most 50 items per league, so college basketball news between 11:40 pm and 7:40 am can scroll off.
Injury STATUSES are not here (models/injuries does NBA and NFL), except the NHL list, which nothing else shows."""
import datetime as dt, glob, hashlib, json, os, re, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from espn import get, LEAGUES
import nhl_out
OUT = os.path.join(HERE, '..', '..', 'app', 'data', 'team_news.json'); HIST = os.path.join(HERE, 'history')
MOVES = ('NFL', 'NBA', 'NHL', 'MLB')          # ESPN has no college roster moves
SHOW_DAYS, PER_TEAM = 5, 6
R = lambda s: re.compile(s, re.I)
# first match wins
KINDS = [
    ('suspension', R(r"\b(suspend\w*|suspension|ineligible|banned|dismissed from|kicked off)\b")),
    ('coach', R(r"\b((head )?coach|OC|DC|coordinator|play-?call\w*|interim)\b.*\b(fire[ds]?|firing|hire[ds]?|hiring|resign\w*|retire[ds]?|leav\w+|out|named|replac\w+|takes over|interim|steps? down)\b|"
                r"\b(fire[ds]?|firing|hire[ds]?|hiring|names?|replac\w+|parts? ways)\b.*\b(coach|OC|DC|coordinator|play-?call\w*|manager)\b|\bplay-?calling\b")),
    ('leaving', R(r"\b(transfer portal|enter\w* (the )?portal|to transfer|opt\w*[- ]out|opting out|(declar\w+|enter\w*) .*\bdraft|miss\w* .*\bbowl|skip\w* .*\bbowl)\b")),
    ('trade', R(r"\b(trade[ds]?|traded|acquire[ds]?|acquiring|deal(t)? to)\b")),
    ('return', R(r"\b(returns?|returning|activated?|activates|reinstate[ds]?|cleared|back in|off (the )?injury report|season debut|full go|available for|will play|to play)\b")),
    ('out', R(r"\b(rul\w+ out|out (for|vs|against|at|indefinitely|\d)|won'?t play|sit(s|ting)? out|miss(es|ing)?|sidelined|injured reserve|injured list|IR|IL|surgery|season-ending|torn|rest(ed|ing)?|scratch\w*|inactive|hurts?|leaves game|questionable|doubtful|day-to-day)\b")),
    ('starter', R(r"\b(start(s|er|ing)?|bench(ed|es|ing)?|named .*\bQB|depth chart|lineup|first[- ]team)\b")),
    ('signing', R(r"\b(sign(s|ed|ing)?|waive[ds]?|release[ds]?|claim(s|ed)?|elevated?|recall(s|ed)?|assign(s|ed)?|option(s|ed)?|loan(s|ed)?|call(s|ed)? up|designated|contract)\b"))]
NOT_NEWS = R(r"\b(odds|fantasy|power rankings|mock draft|best bets?|picks|predictions?|awards?|MVP|Heisman|fined|sued|Hall of Fame|uniforms?|where to watch|schedule)\b")
MAYBE = R(r"\b(could|may|might|sources?|report(s|edly)?|rumou?rs?|expect\w*|consider\w*|weigh\w*|plans? to|likely|candidate\w*|intention|speculation)\b")

def kind(text):
    return next((k for k, r in KINDS if r.search(text)), None)

def headline(sp, a):
    if a.get('type') != 'HeadlineNews': return None
    h = (a.get('headline') or '').strip(); ids = sorted({str(c['teamId']) for c in a.get('categories') or [] if c.get('type') == 'team' and c.get('teamId')})
    k = kind(h)
    if not h or not k or not 1 <= len(ids) <= 2 or NOT_NEWS.search(h): return None
    return dict(id=f"{sp}:h{a.get('id')}", sp=sp, src='headline', kind=k, teams=ids, h=h, t=a.get('published'), maybe=bool(MAYBE.search(h)),
                url=((a.get('links') or {}).get('web') or {}).get('href'))

def move(sp, x):
    tid, d = str((x.get('team') or {}).get('id') or ''), (x.get('description') or '').strip()
    if not tid or not d: return None
    k = kind(d)          # one entry often mixes moves (one player to IR, another back), so it is labelled only when it is clear
    return dict(id=f"{sp}:m{hashlib.sha1(f'{tid}|{d}|{x.get('date')}'.encode()).hexdigest()[:12]}", sp=sp, src='move', kind=k if k in ('suspension', 'trade') else 'signing', teams=[tid], h=d, t=(x.get('date') or '')[:10], maybe=False)

def load(now):
    rows = []
    for f in sorted(glob.glob(f'{HIST}/*.jsonl'))[-2:]:
        for line in open(f):
            try: rows.append(json.loads(line))
            except ValueError: pass                      # a half-written line from a bad merge must not stop the job
    return rows

def main():
    now = dt.datetime.now(dt.timezone.utc); stamp = now.strftime('%Y-%m-%dT%H:%MZ'); old = (now - dt.timedelta(days=7)).strftime('%Y-%m-%d')
    names = json.load(open(f'{HERE}/teams.json')); rows = load(now); seen = {r['id'] for r in rows}; first = not rows
    jobs = [(sp, 'news', p + '/news?limit=50') for sp, p in LEAGUES.items()] + [(sp, 'moves', LEAGUES[sp] + '/transactions?limit=100') for sp in MOVES] + [('NHL', 'injuries', LEAGUES['NHL'] + '/injuries')]
    with ThreadPoolExecutor(4) as ex: got = list(ex.map(lambda j: get(j[2]), jobs))
    new, feeds, nhl = [], {}, {}
    for (sp, what, _), d in zip(jobs, got):
        L = None if d is None else d.get({'news': 'articles', 'moves': 'transactions', 'injuries': 'injuries'}[what]) or []
        feeds[f'{sp} {what}'] = 'failed' if L is None else len(L)
        if not L: continue
        if what == 'injuries': nhl = nhl_out.notes(d, names['NHL'])[1]; continue
        for x in L:
            r = headline(sp, x) if what == 'news' else move(sp, x)
            if r and r['id'] not in seen and (r['t'] or '') >= old:
                seen.add(r['id']); new.append(dict(r, seen=stamp, **({'first_run': True} if first else {})))
    if new:
        os.makedirs(HIST, exist_ok=True)
        with open(f"{HIST}/{now:%Y-%m}.jsonl", 'a') as f:
            for r in new: f.write(json.dumps(r, ensure_ascii=False) + '\n')
    cut = (now - dt.timedelta(days=SHOW_DAYS)).strftime('%Y-%m-%d'); T = {}
    for r in sorted(rows + new, key=lambda r: r['t'] or '', reverse=True):
        if (r['t'] or '') < cut: continue
        for i in r['teams']:
            n = names.get(r['sp'], {}).get(i); L = T.setdefault(r['sp'], {}).setdefault(n, []) if n else None
            if L is not None and len(L) < PER_TEAM and all(q['h'] != r['h'] for q in L): L.append({k: r[k] for k in ('h', 't', 'kind', 'src', 'seen', 'maybe', 'url') if r.get(k)})
    if not nhl and os.path.exists(OUT):                  # injury feed down: keep the last list and its time
        try: o = json.load(open(OUT)); nhl, nhl_at = o.get('nhl_injuries') or {}, o.get('nhl_at')
        except ValueError: nhl_at = None
    else: nhl_at = stamp
    json.dump(dict(made=stamp, feeds=feeds, teams=T, nhl_injuries=nhl, nhl_at=nhl_at), open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
    print(f"team news: {len(new)} new, {sum(len(v) for v in T.values())} teams with news; feeds {feeds}")
    if all(v == 'failed' for v in feeds.values()): sys.exit('every ESPN feed failed')

if __name__ == '__main__': main()
