"""ESPN team id -> the name the desk uses for that team. Rebuild with: python3 models/news/teams.py  (about once a season)

Pro leagues use short codes (BAL), MLB the full name, colleges ESPN's "location" (Michigan). ESPN spells a few codes differently."""
import json, os
from espn import get, LEAGUES
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'teams.json')
FIX = {'NFL': {'WSH': 'WAS', 'LAR': 'LA'}, 'NHL': {'TB': 'TBL', 'NJ': 'NJD', 'LA': 'LAK', 'SJ': 'SJS', 'UTAH': 'UTA'}}
FIELD = {'MLB': 'displayName', 'CFB': 'location', 'CBB': 'location'}

if __name__ == '__main__':
    out = {}
    for sp, path in LEAGUES.items():
        d = get(f'{path}/teams?limit=1000')
        T = [t['team'] for t in d['sports'][0]['leagues'][0]['teams']]
        out[sp] = {str(t['id']): FIX.get(sp, {}).get(t[FIELD.get(sp, 'abbreviation')], t[FIELD.get(sp, 'abbreviation')]) for t in T}
        print(sp, len(out[sp]))
    json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False, sort_keys=True)
