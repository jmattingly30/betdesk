"""Daily news sweep for the Watchlist angles (J 2026-12-16: "the desk needs a daily news sweep for players/coaches leaving
and weather"). Free ESPN endpoints only, no key, no odds budget.

python3 models/angles/news.py            (run from the repo root; ~1 request per CFB postseason team + 3)

What it collects, for games in the next 21 days:
  CFB  every team in a bowl / CFP game: ESPN team news headlines from the last 45 days, sorted into
       coach   = the HEAD coach is leaving / fired / took another job / won't coach the game        (angle C13)
       qb      = a quarterback is out, ineligible, in the portal, opting out or named the starter    (angle C23)
       optout  = other players opting out or declaring for the draft                                (context for C11)
       Headlines are only CANDIDATES. Keyword matching can't tell "Wake Forest's coach left" from "Wake Forest hired
       Toledo's coordinator", so a flag built only from a headline is marked 'check' (verify), and becomes 'confirmed'
       when the team is listed in models/angles/confirm.json (J or a Claude thread adds it after reading the story).
  NFL  ESPN scoreboard forecast (temperature, conditions, indoor) for every game this week and the playoffs   (N09)
       ESPN league headlines that mention a QB resting / sitting / benched / starting                       (N16)
  CFB  the same scoreboard forecast for every bowl (display only; no CFB weather angle survived the screen).

Writes app/data/news_sweep.json (the desk reads it) and appends new headlines to models/angles/history/news_log.jsonl."""
import os, re, json, gzip, time, datetime as dt, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = f"{ROOT}/app/data/news_sweep.json"; LOG = f"{HERE}/history/news_log.jsonl"
API = 'https://site.api.espn.com/apis/site/v2/sports/football'
NOW = dt.datetime.now(dt.timezone.utc)

def get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'betdesk-news-sweep/1.0', 'Accept-Encoding': 'gzip'})
            with urllib.request.urlopen(req, timeout=30) as r:
                b = r.read()
                if b[:2] == b'\x1f\x8b': b = gzip.decompress(b)
                return json.loads(b)
        except Exception as e:
            if i == tries - 1: print('  fetch failed', url[:120], e); return None
            time.sleep(2 * (i + 1))

def ts(s):
    try: return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    except Exception: return None

# ---------------------------------------------------------------- headline rules ----
# A head-coach story: names the head coach role (or "won't coach" / interim) and a leaving word, and is not about a coordinator.
COACH_ROLE = re.compile(r"\b(head coach|HC|coach(?:ing)? (?:the )?(?:bowl|CFP|playoff)|won'?t coach|will not coach|not (?:be )?coach(?:ing)?|interim (?:head )?coach)\b", re.I)
COACH_LEAVE = re.compile(r"\b(leav\w*|left|depart\w*|hire[sd]?|hiring|named|takes|took|accept\w*|fired|firing|out as|resign\w*|steps? down|bolt\w*|to coach|replac\w*|interim|won'?t coach|will not coach|not (?:be )?coach\w*|join\w*)\b", re.I)
COORD = re.compile(r"\b(coordinator|OC|DC|assistant|position coach|special teams)\b", re.I)
QB = re.compile(r"\b(QB|quarterback)\b", re.I)
QB_NEWS = re.compile(r"\b(out|ruled out|ineligib\w*|eligib\w*|injur\w*|hurt|portal|transfer\w*|opt\w*[- ]out|opting out|skip\w*|declar\w*|start\w*|bench\w*|suspend\w*|questionable|doubtful|status|won'?t play|will play|to play|not play\w*|surgery|exits?)\b", re.I)
# not about the starter missing the game: a backup leaving, contracts, returns for next season, game recaps
QB_NOT = re.compile(r"\b(backup QB|backup quarterback|re-?signs?|returning (?:to|in|for) \w+ (?:for )?20\d\d|to return to|for 20\d\d|fifth year|accounts for|leads|guides|beats|blows out|rout|TDs?|touchdowns?|Heisman)\b", re.I)
OPTOUT = re.compile(r"\b(opt\w*[- ]out|opting out|declar\w* for (?:the )?(?:NFL )?draft|skip\w* (?:the )?bowl|won'?t play in (?:the )?bowl|enter\w* (?:the )?transfer portal)\b", re.I)
NFL_REST = re.compile(r"\b(rest\w*|sit\w*|benched|bench\w*|start\w*|won'?t play|will not play|ruled out|out|inactive|injur\w*|return\w*|status|questionable|doubtful|IR)\b", re.I)

def classify(text, sport):
    k = []
    if sport == 'CFB':
        if COACH_ROLE.search(text) and COACH_LEAVE.search(text) and not (COORD.search(text) and not re.search(r'head coach', text, re.I)): k.append('coach')
        if QB.search(text) and QB_NEWS.search(text) and not QB_NOT.search(text.split('. ')[0]): k.append('qb')
        if OPTOUT.search(text) and 'qb' not in k: k.append('optout')
    else:
        if QB.search(text) and NFL_REST.search(text): k.append('qb')
    return k

def coach_story(h, names):
    """this team's HEAD coach is leaving, from the headline alone: "<Team>'s <Name>" taken by another school
    ("Maryland names Western Michigan's Lance Taylor head coach"), "won't coach <Team>", or <Team> + coach + leaving word
    ("Louisiana Tech QB ... after coach leaves for New Mexico"). Coordinator moves don't count."""
    if COORD.search(h) and not re.search(r'head coach', h, re.I): return False
    if re.search(r'coach of the year', h, re.I): return False
    for n in names:
        N = re.escape(n)
        POS = N + r"(?:'s|’s)"
        if re.search(r"\b(hire[sd]?|hiring|names?|named|eyes|lands?|targets?|tabs|picks|poach\w*|zeroing in on|finalizing deal with|in talks with)\b[^.]{0,40}" + POS, h, re.I): return True
        if re.search(POS + r"\s+[A-Z][\w.'-]+(?:\s+[A-Z][\w.'-]+)?\s+(reaches|agrees|accepts|to become|leaving|leaves|left|headed|bound|set to|expected to (?:join|leave|become|take))\b", h): return True
        if re.search(r"\b(won'?t|will not|not|isn'?t|no longer)\s+(?:be\s+)?coach\w*\s+(?:\w+\s+){0,2}" + N, h, re.I): return True
        if re.search(r'\b' + N + r'\b', h) and re.search(r'\bcoach\b', h, re.I) and re.search(r"\b(fired|firing|resign\w*|steps? down|out as|leav\w*|left|depart\w*|parts? ways|bolts?)\b", h, re.I): return True
    return False

def art(a, kinds):
    link = ((a.get('links') or {}).get('web') or {}).get('href')
    return dict(t=a.get('published', '')[:16].replace('T', ' '), h=a.get('headline', ''), d=(a.get('description') or '')[:240], kinds=kinds, url=link)

# ---------------------------------------------------------------- scoreboards ----
def weather_of(e):
    c = e['competitions'][0]; w = e.get('weather') or c.get('weather') or {}
    v = c.get('venue') or {}
    return dict(temp=w.get('temperature'), cond=w.get('displayValue'), indoor=v.get('indoor'), venue=v.get('fullName'),
                city=((v.get('address') or {}).get('city')), state=((v.get('address') or {}).get('state')))

def done_of(e):
    return bool((((e.get('status') or {}).get('type')) or {}).get('completed'))

def teams_of(e):
    c = e['competitions'][0]; T = {}
    for t in c['competitors']:
        tm = t['team']; rec = next((r.get('summary') for r in t.get('records') or [] if r.get('type') == 'total'), None)
        T[t['homeAway']] = dict(id=tm.get('id'), name=tm.get('location') or tm.get('displayName'), abbr=tm.get('abbreviation'), full=tm.get('displayName'),
                                short=tm.get('shortDisplayName'), rec=rec, score=t.get('score'), winner=t.get('winner'))
    return T

def cfb_post():
    d = get(f"{API}/college-football/scoreboard?seasontype=3&groups=80&limit=200") or {}
    G = []
    for e in d.get('events') or []:
        k = ts(e.get('date'))
        if not k or k < NOW - dt.timedelta(hours=12) or k > NOW + dt.timedelta(days=21): continue
        c = e['competitions'][0]; notes = [n.get('headline') for n in c.get('notes') or [] if n.get('headline')]
        G.append(dict(id=e['id'], k=e['date'], note=notes[0] if notes else '', neutral=c.get('neutralSite'), done=done_of(e), **teams_of(e), wx=weather_of(e)))
    return G

def nfl_board():
    G = []
    for q in ('', '?seasontype=3'):
        d = get(f"{API}/nfl/scoreboard{q}") or {}
        for e in d.get('events') or []:
            k = ts(e.get('date'))
            if not k or k < NOW - dt.timedelta(hours=12): continue
            G.append(dict(id=e['id'], k=e['date'], done=done_of(e), neutral=e['competitions'][0].get('neutralSite'), season_type=(e.get('season') or {}).get('type'), week=(e.get('week') or {}).get('number', (d.get('week') or {}).get('number')),
                          note=' '.join(n.get('headline', '') for n in e['competitions'][0].get('notes') or []), **teams_of(e), wx=weather_of(e)))
    seen = set(); return [g for g in G if not (g['id'] in seen or seen.add(g['id']))]

def main():
    old = {}
    if os.path.exists(OUT):
        try: old = json.load(open(OUT))
        except Exception: old = {}
    out = dict(made=NOW.strftime('%Y-%m-%d %H:%M UTC'), src='ESPN team + league news, ESPN scoreboard forecasts (free)', cfb={}, nfl={}, games={'CFB': [], 'NFL': []}, errors=[])
    seen = {json.dumps([x.get('h'), x.get('t')]) for v in (old.get('cfb') or {}).values() for x in v.get('news') or []}
    new_log = []
    # ---- CFB: every postseason team ----
    cg = cfb_post(); out['games']['CFB'] = cg
    if not cg: out['errors'].append('CFB postseason scoreboard empty or failed')
    teams = {}
    for g in cg:
        for s in ('home', 'away'):
            t = g.get(s) or {}
            if t.get('id') and t['id'] not in teams: teams[t['id']] = t
    cut = NOW - dt.timedelta(days=45); cut_qb = NOW - dt.timedelta(days=18)   # QB/opt-out news older than ~the title games is stale
    for tid, t in teams.items():
        d = get(f"{API}/college-football/news?team={tid}&limit=50")
        if d is None: out['errors'].append(f"news {t['name']}"); continue
        keep = []
        for a in d.get('articles') or []:
            p = ts(a.get('published'))
            if not p or p < cut: continue
            text = f"{a.get('headline', '')}. {a.get('description') or ''}"
            k = classify(text, 'CFB')
            # player stories must be about THIS team: its name in the story and at most 4 teams tagged (drops Heisman races,
            # "twenty teams to watch" lists and the opponent's recap); a coach story may name the team only as the old employer
            ntm = sum(1 for c in a.get('categories') or [] if c.get('type') == 'team') // 2 or 1
            names = {x for x in (t.get('name'), t.get('short'), (t.get('full') or '').replace(t.get('name') or '', '').strip()) if x and len(x) > 2}
            about = any(re.search(r'\b' + re.escape(n) + r'\b', text) for n in names)
            k = [x for x in k if x != 'coach' and about and ntm <= 4 and p >= cut_qb]
            # QB story must name this team's QB in the headline ("Minnesota QB Drake Lindsey ...", "Texas Tech's QB ...")
            if 'qb' in k and not any(re.search(r'\b' + re.escape(n) + r"(?:'s|’s)?\s+(?:[\w-]+\s+){0,2}(QB|quarterback)", a.get('headline', '')) for n in names): k.remove('qb')
            if coach_story(a.get('headline', ''), names): k.insert(0, 'coach')
            if k: keep.append(art(a, k))
        keep.sort(key=lambda x: x['t'], reverse=True)
        out['cfb'][t['name']] = dict(id=tid, abbr=t.get('abbr'), full=t.get('full'), news=keep[:12],
                                     coach=sum('coach' in x['kinds'] for x in keep), qb=sum('qb' in x['kinds'] for x in keep), optout=sum('optout' in x['kinds'] for x in keep))
        for x in keep:
            j = json.dumps([x['h'], x['t']])
            if j not in seen: new_log.append(dict(sp='CFB', team=t['name'], **x))
        time.sleep(0.15)
    # ---- NFL: forecasts + QB headlines ----
    nb = nfl_board(); out['games']['NFL'] = nb
    d = get(f"{API}/nfl/news?limit=100") or {}
    abbrs = {}
    for g in nb:
        for s in ('home', 'away'):
            t = g.get(s) or {}
            if t.get('abbr'): abbrs[t['abbr']] = t
    for a in d.get('articles') or []:
        p = ts(a.get('published'))
        if not p or p < NOW - dt.timedelta(days=10): continue
        text = f"{a.get('headline', '')}. {a.get('description') or ''}"; k = classify(text, 'NFL')
        if not k: continue
        tms = [c.get('description') for c in a.get('categories') or [] if c.get('type') == 'team' and c.get('description')]
        for ab, t in abbrs.items():
            if t.get('full') in tms:
                out['nfl'].setdefault(ab, dict(full=t['full'], news=[]))['news'].append(art(a, k))
    for ab, v in out['nfl'].items():
        v['news'].sort(key=lambda x: x['t'], reverse=True); v['news'] = v['news'][:8]
        for x in v['news']:
            j = json.dumps([x['h'], x['t']])
            if j not in seen: new_log.append(dict(sp='NFL', team=ab, **x))
    json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
    if new_log:
        with open(LOG, 'a') as f:
            for x in new_log: f.write(json.dumps(dict(seen=out['made'], **x), ensure_ascii=False) + '\n')
    nc = sum(v['coach'] > 0 for v in out['cfb'].values()); nq = sum(v['qb'] > 0 for v in out['cfb'].values())
    print(f"news sweep: CFB {len(cg)} games, {len(teams)} teams ({nc} with head-coach stories, {nq} with QB stories); "
          f"NFL {len(nb)} games, {len(out['nfl'])} teams with QB stories; {len(new_log)} new headlines; errors {len(out['errors'])}")

if __name__ == '__main__':
    main()
