"""Step 5 of J's naming rule (2026-12-05): a PR that changes model code must say which version it makes.

Run by .github/workflows/versions.yml on every pull request (or by hand):
    BASE=origin/main PR_BODY="..." python3 tools/check_version_bump.py
Passes when
  - no model code changed (data files, history, docs and READMEs never count), or
  - app/data/model_versions.json changed in the same PR (a new version entry for each model touched), or
  - the PR body has a line "Version: none - <reason>" (e.g. a refactor that moves no projection, an override list update).
Model code = .py/.js/.gs/.sh files under the `code` paths each model lists in model_versions.json."""
import json, os, re, subprocess, sys
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
VF = 'app/data/model_versions.json'
CODE_EXT = ('.py', '.js', '.gs', '.sh')
SKIP = re.compile(r'(^|/)(history|data|uploads|tests?)/|README|\.md$')


def changed(base):
    out = subprocess.run(['git', 'diff', '--name-only', f'{base}...HEAD'], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [f for f in out.split('\n') if f]


def owners(path, D):
    hit = []
    for m in D['models'] + D['tools']:
        for c in m.get('code') or []:
            c = c.rstrip('/')
            if '/' in c and not c.startswith('app/data') and (path == c or path.startswith(c + '/')):
                hit.append(f"{m['name']} ({m['id']})"); break
    return hit


def main():
    base = os.environ.get('BASE', 'origin/main'); body = os.environ.get('PR_BODY') or ''
    D = json.load(open(os.path.join(ROOT, VF)))
    files = changed(base)
    touched = {}
    for f in files:
        if not f.endswith(CODE_EXT) or SKIP.search(f): continue
        for o in owners(f, D): touched.setdefault(o, []).append(f)
    if not touched:
        print('ok: no model code changed'); return 0
    print('Model code changed:'); [print(f'  {o}: {", ".join(fs)}') for o, fs in sorted(touched.items())]
    if VF in files:
        print(f'ok: {VF} updated in this PR (check the new version entry covers each model above)'); return 0
    m = re.search(r'^\s*Version:\s*none\s*[-:–—]\s*(\S.*)$', body, re.I | re.M)
    if m:
        print(f'ok: PR says no new version: {m.group(1).strip()}'); return 0
    print(f'\nFAIL: add the new version to {VF} (whole number = new engine or most projections move; decimal = anything '
          f'smaller, next in order), or put a line "Version: none - <reason>" in the PR description.')
    return 1


if __name__ == '__main__':
    sys.exit(main())
