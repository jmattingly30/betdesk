# Modeling rules

J's rules for every model in this repo, with the date J set each one. Read this before you change, test or propose a model.
If a rule here and something J says now disagree, J's newest words win, and this file gets updated in the same pull request.

This repo is public. Research results, betting ideas and odds data do not belong in this file.

## 1. What we are trying to do

- **Accuracy comes first** (2026-10-29). The first goal is to project the final result of a game or a player's stat line
  accurately. Beating the market is second. A model that predicts well but shows no betting edge is not a failure.
- **Project a score or a stat, then the chance** (2026-10-10). Every model predicts a number first. The win, cover or over
  chance comes from that number and its spread of outcomes. Use several factors together, not one stat.
- **Show our own number** (2026-10-18). Game cards show our model's score, not a blend with the betting line. The price check
  (`models/pricing`) compares our number with the market. It is a separate step, not a second model (2026-11-24).

## 2. How we grade

- **Yardstick** (2026-10-31): score projections are graded against closing **team totals**, and player projections against
  closing **stat lines**. Other measures are fine when they fit the question better (section 7).
- **Same games only.** When we compare our miss with the line's miss, both must cover exactly the same games.
- **Our number, unblended**, is the one that gets graded.
- **Report accuracy before betting results**, and give the number of games beside every result.
- **MAE** (mean absolute error) is the average size of the miss. If we project 24 and the team scores 30, that miss is 6.
  Lower is better.

## 3. What a projection is allowed to know

A projection may use only what was public **before the game started**, or before the bet time when we test bets.

- Starters, goalies, quarterbacks and line-ups: use the *expected* one from before the game. The player who actually played
  is an answer we did not have. This mistake has turned up in several sports' research, so check it first.
- Ratings must stop at the day before the game. A season-long rating includes the game being tested.
- Closing lines are for grading. They are not an input to a test that claims to bet at the opening line.
- Grade only projections logged before the start time.
- Do not guess at uncertain news (2026-11-24): no projection from rumours or unconfirmed reports. This is not an
  "Out only" rule (J 2026-12-30: "I never had a confirmed out rule"). Official statuses keep a chance of playing
  (models/injuries/scan.py). NBA chances are fitted on 2022-25 league reports: Doubtful 10%, Questionable 76%,
  Probable 97%. NFL chances are still hand-set.
- Check player and team names and injury facts before stating them (2026-10-18).

## 4. What a model change must pass

Set 2026-12-04, updated 2026-12-07. Do these **before** offering the change to J.

1. **Full live model.** Test inside everything that runs live, not a simplified version. Gains often vanish here.
2. **Placebo.** Shuffle the new input so it means nothing, then rerun. If the shuffled version helps as much, the gain is luck.
3. **Leave one season out.** Fit without one season, test on it, and repeat for each season. Report wins out of the number tried.
4. **Bootstrap.** Redraw the games at random many times to see how far the gain could move by luck. Redraw whole dates or
   weeks together, because games on the same night are not independent.
5. **Plain size.** State the gain in points per team score and as a percent of MAE. Call a tiny gain tiny. It can still go in
   (section 7).

Also:

- Write the idea down, with the reason it should work, before looking at results. Count every idea tried, including failures.
- Change one thing at a time, and adjust an existing model before building a new one (2026-10-10).
- Build only on ideas with full research behind them. One-pass checks go on a list of candidates (2026-11-16).
- **When all five pass, put it live.** Keep the old version running in the background for comparison (2026-12-07).
- J approves every change to a live model, to staking and to trust settings.

## 5. Sport rules

- **MLB run efficiency is not a bug** (2026-10-16). J's chain compares the runs a team really scores with the runs its hitting
  says it should score. A line-up with a great wOBA that keeps scoring little must not be projected to score a lot. Every MLB
  run model keeps this. The main MLB model is J's original chain (2026-10-19). Add to it only what the data proves (section 7).
  Before calling
  any of J's formulas wrong, ask what it is meant to measure.
- **Player props** (2026-10-17): compare a player only with games of similar workload, 75% to 133% of the expected minutes,
  snaps or ice time, from up to three seasons. Under three such games, show no flag.
- **College props** (2026-10-28): Colorado books do not offer them, so the desk skips CFB and CBB props.
- **Books** (2026-11-02): count every sportsbook legal in Colorado. There is no "my books" subset.
- **Football and matchups** (2026-10-10): study scheme and personnel on both sides, and keep coordinator changes separate from
  team changes.
- **Off the desk** (2026-11-11): tennis and soccer are held. Golf and cricket were dropped.

## 6. Names and versions

"Sport job Version N.N" (2026-12-05). A whole number is a new engine or a change that moves most projections. A decimal is
anything smaller. `README.md` has the details and `app/data/model_versions.json` is the list. "Model A" and "Model B" are retired.

## 7. How J settled four conflicts between rules (2026-12-23)

- **Tiny gains count** if they move us toward the goal of accurate projections. A gain still has to pass all five tests in
  section 4, because a tiny gain is also what luck looks like. Small gains can overlap, so test the whole group together
  before it goes live, not only one at a time.
- **Stacking inputs on a model is fine when the data proves it.** This includes J's MLB chain. The run-efficiency part of that
  chain stays (section 5).
- **Team totals are the main yardstick, not a hard rule for every test.** The point is the most accurate model we can build, so
  a test may use margin, game total or another measure that fits its question. Say which one before running it.
- **Name the next idea and keep going if it is good.** Do not wait for J, and do not hold back work to save usage unless J says
  usage is low. Merging a pull request and changing a live model, staking or trust still need J.
