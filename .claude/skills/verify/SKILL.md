---
name: verify
description: Prove that a change to a projection, price check, grading or data script works before saying it does. Use before opening or updating a pull request that touches models/, app/*.py or tools/, and whenever J asks if a model change is right.
---

# Verify a change

Show evidence, not confidence. Do the steps that fit the change, then report with the template at the end.

## 1. Say what should happen

Before running anything, write one line: which sports should move, by about how much, and which must not move at all.
A refactor should move nothing.

## 2. Run the standing checks

Run the commands under "Checks" in `CLAUDE.md`. Run the MLB tests when `models/mlb/` changed.

## 3. Compare projections before and after

Commit your change on the branch first. Then make two throwaway copies, so that your working folder stays clean:

```
V=$(mktemp -d)
git fetch origin main
git worktree add --detach $V/before $(git merge-base origin/main HEAD)
git worktree add --detach $V/after HEAD
for s in cbb nfl nba cfb; do for x in before after; do
  (cd $V/$x && python3 models/${s}_game/live.py > $V/$x-$s.log 2>&1 || echo "FAILED $x $s, see $V/$x-$s.log") &
done; done; wait
python3 .claude/skills/verify/compare.py $V/before $V/after
```

It takes about a minute, uses saved inputs and calls no odds API. Read any FAILED line before trusting the table: a failed run
leaves the old file in place.

- Always compare with a fresh `before` run. The file already in `app/data` can differ by a point or two with no code change,
  because its inputs have moved since.
- Look at the largest moves by hand. Can you explain each one?
- This covers only the last step, `live.py`. **"0 moved" proves nothing if you changed a ratings script further back**, because
  `live.py` reads that script's saved output. Rerun the script in both copies first (`tools/morning.sh` shows the order), and
  confirm its output file changed. Two cases need care:
  - CBB ratings: run `models/rebuild/basketball/cbb_live/refresh_cbb.sh` in both copies. It takes about 25 minutes and downloads
    data. `live_cbb.py` alone falls back to preseason ratings, so check that its log says "in-season".
  - CFB ratings (`models/rebuild/football/cfb_gap/live/`): the scripts have the project folder's path written in them, so from a
    cloud session they read and write the old copy. Do not run them there. Say the change is untested.
- NHL and MLB are not covered. `models/nhl_game/live.py <scratch folder>` downloads data and simulates, so expect small random
  differences. For MLB, use its tests and `models/mlb/parity.py`.

Clean up: `git worktree remove --force $V/before; git worktree remove --force $V/after`.

## 4. Try the awkward days

For code that reads a schedule, try it with no games, a team listed as TBD, a missing price, and a missing input file.
Do this in the `after` copy by editing its data files. The script should finish and say what it skipped.

## 5. If projections are meant to improve

Matching code is not proof of a better model. Run all five tests in section 4 of `docs/MODELING.md`. First check that nothing in
the test knew the result early (section 3 there): actual starters, season-long ratings and closing lines are the usual leaks.

`projection_test.py` in the CBB and NBA folders has the project folder's path written in it, so in a cloud session it can read
old data or fail. Check the path before trusting its numbers.

## 6. Report

```
Expected: <from step 1>
Checks: <command: result>
Projections: <sport: games compared, moved, largest move>
Awkward days: <tried: result>
Accuracy: <five tests, or "not claimed">
Not tested: <what, and why>
```

Never leave out "Not tested". If a check failed, put that first.
