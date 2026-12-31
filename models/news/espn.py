"""ESPN's free JSON feeds: one small fetch helper shared by the scripts in this folder. No key, no odds budget."""
import gzip, json, time, urllib.request
API = 'https://site.api.espn.com/apis/site/v2/sports/'
LEAGUES = {'NFL': 'football/nfl', 'NBA': 'basketball/nba', 'NHL': 'hockey/nhl', 'MLB': 'baseball/mlb',
           'CFB': 'football/college-football', 'CBB': 'basketball/mens-college-basketball'}

def get(path, tries=3):
    """The parsed reply, or None after three failures (the caller must treat None as 'unknown', never as 'no news')."""
    for i in range(tries):
        try:
            req = urllib.request.Request(API + path, headers={'User-Agent': 'betdesk-news-sweep/1.0', 'Accept-Encoding': 'gzip'})
            with urllib.request.urlopen(req, timeout=30) as r: b = r.read()
            return json.loads(gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b)
        except Exception as e:
            if i == tries - 1: print('  fetch failed', path, e); return None
            time.sleep(2 * (i + 1))
