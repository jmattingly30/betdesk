"""Compare projected scores in two copies of the repo (see SKILL.md, step 3).

python3 .claude/skills/verify/compare.py <before> <after> [sport ...]     default: cbb nfl nba cfb
Reads app/data/<sport>_game.json in each copy. Prints games compared, how many moved, and the largest moves.
Exit 1 if a file cannot be read or the two copies share no games, because then nothing was compared."""
import json, os, sys

SPORTS = ('cbb', 'nfl', 'nba', 'cfb')


def load(root, sport):
    with open(os.path.join(root, 'app', 'data', f'{sport}_game.json')) as fh:
        return json.load(fh)['games']


def main(argv):
    if len(argv) < 2:
        print(__doc__); return 2
    before, after = argv[:2]; bad = 0
    for sport in argv[2:] or SPORTS:
        try: b, a = load(before, sport), load(after, sport)
        except (OSError, ValueError, KeyError) as e:
            print(f'{sport}: cannot read ({e!r})'); bad = 1; continue
        both = [k for k in b if k in a]; only = len(b) + len(a) - 2 * len(both)
        if not both:
            print(f'{sport}: nothing compared ({len(b)} games before, {len(a)} after)'); bad = 1; continue
        moves = []
        for k in both:
            x, y = b[k]['A'], a[k]['A']
            dh, da = y['hs'] - x['hs'], y['as'] - x['as']
            if abs(dh) > 0.005 or abs(da) > 0.005:
                moves.append((max(abs(dh), abs(da)), f"{b[k]['a']} {x['as']:.1f} to {y['as']:.1f} @ {b[k]['h']} {x['hs']:.1f} to {y['hs']:.1f}"))
        moves.sort(reverse=True)
        print(f"{sport}: {len(both)} games compared, {len(moves)} moved, largest {moves[0][0] if moves else 0:.2f} points"
              + (f', {only} games in only one copy' if only else ''))
        for _, text in moves[:5]: print('   ', text)
    return bad


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
