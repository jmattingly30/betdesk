"""Check app/data/model_versions.json (J's naming rule, 2026-12-05).

Run after editing the file: python3 tools/check_versions.py
Every model-changing PR updates this file in the same PR (whole number = new engine or a change that moves most
projections; decimal = anything smaller, numbered in order; builds that never went live are marked challenger)."""
import json, os, re, sys
p = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app', 'data', 'model_versions.json')
D = json.load(open(p)); bad = []
for m in D['models'] + D['tools']:
    seen = set(); live = [v['v'] for v in m['versions'] if v['status'] == 'live']
    if len(live) > 1: bad.append(f"{m['id']}: more than one live version {live}")
    if m.get('live') != (live[0] if live else None): bad.append(f"{m['id']}: 'live' field does not match")
    for v in m['versions']:
        if not re.fullmatch(r'\d+\.\d+', v['v']): bad.append(f"{m['id']} {v['v']}: not N.N")
        if v['v'] in seen: bad.append(f"{m['id']} {v['v']}: duplicate")
        seen.add(v['v'])
        for k in ('subtitle', 'was', 'date', 'change', 'status'):
            if not v.get(k): bad.append(f"{m['id']} {v['v']}: missing {k}")
        if v.get('challenger') and v['status'] == 'live': bad.append(f"{m['id']} {v['v']}: a live version is not a challenger")
print('\n'.join(bad) or f"ok: {len(D['models'])} models, {len(D['tools'])} tools")
sys.exit(1 if bad else 0)
