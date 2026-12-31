"""The NBA's official injury report (J 2026-12-31, news sweep step 4). Used by scan.py for the NBA; ESPN stays the fallback.

The league posts a PDF every 15 minutes on game days at
  https://ak-static.cms.nba.com/referee/injury/Injury-Report_YYYY-MM-DD_HH_MMPM.pdf   (Eastern time in the name)
latest() steps back from now in 15-minute slots until one loads. The time printed in the report's header is the time
used: before 2025-12-22 the file names ran 30 minutes early (hourly files), and old reports are only read by research.

Chances of playing by official status (FIT), fitted on 61,690 rotation player-games of 2022-23 to 2024-25 against box
scores, the latest report 90 minutes before tip (sports-research news-sweep-2026-12/nba_report, J chose 2026-12-31):
  Out 0.2% -> 0, Doubtful 9.7% -> 0.10, Questionable 75.6% -> 0.76, Probable 96.8% -> 0.97, Available 95.5% -> plays.
These replace the hand-set 25% / 50% / 90%.

parse() returns the report time, the rows for each team's next game, the teams whose next-game report is in, and the
teams whose next game is still "NOT YET SUBMITTED" (scan.py keeps ESPN's entries for those). Needs pdfplumber (requirements.txt)."""
import io, re, time, datetime as dt, unicodedata, urllib.error, urllib.request
from zoneinfo import ZoneInfo

URL = 'https://ak-static.cms.nba.com/referee/injury/Injury-Report_{:%Y-%m-%d}_{}.pdf'
ET = ZoneInfo('America/New_York')
FIT = {'Out': 0.0, 'Doubtful': 0.10, 'Questionable': 0.76, 'Probable': 0.97, 'Available': None}
STATUSES = tuple(FIT)
# official team names -> the ESPN codes scan.py and the NBA models use
TEAM = {'Atlanta Hawks': 'ATL', 'Boston Celtics': 'BOS', 'Brooklyn Nets': 'BKN', 'Charlotte Hornets': 'CHA', 'Chicago Bulls': 'CHI',
        'Cleveland Cavaliers': 'CLE', 'Dallas Mavericks': 'DAL', 'Denver Nuggets': 'DEN', 'Detroit Pistons': 'DET',
        'Golden State Warriors': 'GS', 'Houston Rockets': 'HOU', 'Indiana Pacers': 'IND', 'LA Clippers': 'LAC',
        'Los Angeles Clippers': 'LAC', 'Los Angeles Lakers': 'LAL', 'Memphis Grizzlies': 'MEM', 'Miami Heat': 'MIA',
        'Milwaukee Bucks': 'MIL', 'Minnesota Timberwolves': 'MIN', 'New Orleans Pelicans': 'NO', 'New York Knicks': 'NY',
        'Oklahoma City Thunder': 'OKC', 'Orlando Magic': 'ORL', 'Philadelphia 76ers': 'PHI', 'Phoenix Suns': 'PHX',
        'Portland Trail Blazers': 'POR', 'Sacramento Kings': 'SAC', 'San Antonio Spurs': 'SA', 'Toronto Raptors': 'TOR',
        'Utah Jazz': 'UTAH', 'Washington Wizards': 'WSH'}
COLS = ('Game Date', 'Game Time', 'Matchup', 'Team', 'Player Name', 'Current Status', 'Reason')


def key(s):
    """Name key that ignores accents, punctuation and Jr./III, so 'Jokic, Nikola' meets ESPN's 'Nikola Jokić'."""
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z]', '', re.sub(r'\b(jr|sr|ii|iii|iv|v)\b\.?', '', s))


def flip(n):
    """'Jackson Jr., Jaren' -> 'Jaren Jackson Jr.'"""
    a, _, b = n.partition(','); return f'{b.strip()} {a.strip()}'.strip()


def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (betdesk injury scan)'})
    for i in range(3):      # one dropped connection should not flip every team to ESPN and back
        try:
            with urllib.request.urlopen(req, timeout=20) as r: return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404) or i == 2: raise
        except OSError:
            if i == 2: raise
        time.sleep(2)


def latest(now=None, back_h=12):
    """(pdf bytes, url) of the newest report posted in the last back_h hours, or (None, None)."""
    t = (now or dt.datetime.now(dt.timezone.utc)).astimezone(ET).replace(second=0, microsecond=0)
    t -= dt.timedelta(minutes=t.minute % 15)
    for _ in range(back_h * 4):
        u = URL.format(t, t.strftime('%I_%M%p'))
        try: return fetch(u), u
        except urllib.error.HTTPError as e:
            if e.code not in (403, 404): raise      # a slot with no report answers 403 or 404; anything else is a real failure
            t -= dt.timedelta(minutes=15)
    return None, None


def parse(pdf_bytes):
    """(report time as UTC 'YYYY-MM-DDTHH:MM', [rows], set of teams whose report is in, set of teams not yet submitted).
    Reads each page's words with their x positions and cuts them into the header's columns."""
    import pdfplumber
    rep, rows, teams, nys = None, [], set(), set()
    cur = {'team': None, 'tip': None, 'date': None}; edges = None      # later pages reuse page 1's columns
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            words = page.extract_words(x_tolerance=1.5)
            lines = {}
            for w in words: lines.setdefault(round(w['top'] / 3), []).append(w)
            for _, ws in sorted(lines.items()):
                ws.sort(key=lambda w: w['x0']); text = ' '.join(w['text'] for w in ws)
                m = re.search(r'Injury Report: (\d\d/\d\d/\d\d) (\d\d:\d\d [AP]M)', text)
                if m:
                    rep = dt.datetime.strptime(m.group(1) + ' ' + m.group(2), '%m/%d/%y %I:%M %p').replace(tzinfo=ET)
                    continue
                if 'Player' in text and 'Status' in text and 'Matchup' in text:
                    g = [w['x0'] for w in ws if w['text'] == 'Game']           # "Game Date" and "Game Time"
                    xs = {w['text']: w['x0'] for w in ws}
                    edges = [x - 3 for x in (g[0], g[1], xs['Matchup'], xs['Team'], xs['Player'], xs['Current'], xs['Reason'])]
                    continue
                if not edges: continue
                col = ['' for _ in COLS]
                for w in ws:
                    i = max(j for j, e in enumerate(edges) if w['x0'] >= e) if w['x0'] >= edges[0] else 0
                    col[i] = (col[i] + ' ' + w['text']).strip()
                gd, gt, _, tm, pl, st, rs = col
                if re.match(r'\d\d/\d\d/\d{4}', gd): cur['date'] = gd
                if re.match(r'\d\d:\d\d', gt):
                    h, mi = map(int, gt[:5].split(':')); h = h + 12 if h < 11 else h          # game times are all p.m. but noon
                    d0 = dt.datetime.strptime(cur['date'], '%m/%d/%Y') if cur['date'] else None
                    cur['tip'] = d0.replace(hour=h, minute=mi, tzinfo=ET) if d0 else None
                if tm:
                    code = TEAM.get(tm) or next((v for k, v in TEAM.items() if k.startswith(tm)), None)
                    if code: cur['team'] = code
                tip = cur['tip'].astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M') if cur['tip'] else None
                if 'NOT YET SUBMITTED' in text.upper():
                    if cur['team']: nys.add((cur['team'], tip))
                    continue
                if st in STATUSES and pl and ',' in pl and cur['team']:
                    teams.add((cur['team'], tip))
                    rows.append(dict(team=cur['team'], raw=pl, n=flip(pl), st=st, reason=rs[:200], tip=tip))
    if not rep or not edges or not (teams or nys):       # a changed layout must fail loudly, so scan.py falls back to ESPN
        raise ValueError(f'report layout not understood (header time {rep}, columns {bool(edges)}, teams {len(teams | nys)})')
    when = rep.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M')
    # a report spans today and tomorrow: use each team's NEXT game only, and only if that game's report is submitted
    nxt = {}
    for tm, tip in teams | nys:
        if tip and when and tip <= when: continue          # already started when this report came out: look at the game after it
        nxt[tm] = min(nxt.get(tm, tip or '9'), tip or '9')
    done = {tm for tm, tip in nxt.items() if (tm, tip) not in nys}
    rows = [r for r in rows if r['team'] in done and (r['tip'] or '9') == nxt[r['team']]]
    return when, rows, done, {tm for tm in nxt if tm not in done}
