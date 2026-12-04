// Formula reference for formulas.html. Keep in step with glossary.js and the APV engine.
export const FORMULAS = [
 {
  "section": "Play value",
  "rows": [
   {
    "name": "Expected points",
    "formula": "EP(state) = average next score in the half from that down, distance, field position, time, score and timeouts. College: our own gradient-boosted model fit on 2014-21 plays. NFL: nflverse expected points."
   },
   {
    "name": "Play value",
    "formula": "V = points on the play + EP(after) − EP(before), with the sign flipped when the ball changes hands."
   },
   {
    "name": "Luck removed",
    "formula": "Every fumble and interception is replaced by the average value of all fumbles or interceptions from that part of the field, so recoveries and returns don't count. College values are capped at ±4 points (X4); NFL values are uncapped."
   }
  ]
 },
 {
  "section": "Team stats",
  "rows": [
   {
    "name": "aEPA per drive",
    "formula": "Fit for every team at once (KenPom style): game value per drive = average + home + offense rating + opponent defense rating. A ridge keeps small samples near average (25 drives). Each season the FBS (or NFL) average is set to 0."
   },
   {
    "name": "Offense APV+",
    "formula": "100 × (league points per drive + offense aEPA per drive) / league points per drive"
   },
   {
    "name": "Defense APV-",
    "formula": "100 × (league points per drive + defense aEPA per drive allowed) / league points per drive (lower is better)"
   },
   {
    "name": "Team APV+",
    "formula": "(Offense APV+ + 200 − Defense APV-) / 2"
   },
   {
    "name": "Game APV (team)",
    "formula": "offense aEPA per drive that game × drives − defense aEPA per drive that game × drives faced. Each game's aEPA = EPA per drive − the opponent's season rating, shifted so the season averages match the team's ratings."
   },
   {
    "name": "Game APV+ (team)",
    "formula": "Team APV+ formula applied to one game's offense and defense aEPA per drive."
   },
   {
    "name": "Team APAR",
    "formula": "Season: sum of the players' APAR. Game: game APV + (season APAR − season APV) / games."
   },
   {
    "name": "Rolling Team APV+",
    "formula": "Team APV+ from the drive-weighted aEPA of all games to date (and of the last 4)."
   }
  ]
 },
 {
  "section": "Player stats",
  "rows": [
   {
    "name": "Expected value of a play",
    "formula": "League average for that play type (run or pass) + home field + the opponent's season-to-date rating against that play type."
   },
   {
    "name": "Offensive credit",
    "formula": "play value − expected value. Targeted passes: 50% QB, 50% receiver (the receiver carries none of an interception; the QB keeps half). Untargeted passes and sacks: QB. Carries: runner. NFL role slopes: receiving ×1.1, rushing ×1.35, passing ×1.2."
   },
   {
    "name": "Defensive credit",
    "formula": "expected value − play value. Stops are split among the named tacklers, sacks go to the sackers, and breakups, interceptions and forced fumbles go to the named defender. NFL: a tackle after a gain earns 0 (safeties exempt)."
   },
   {
    "name": "Shrinkage",
    "formula": "Each role's value is pulled toward the league rate by n / (n + k), with k = play-to-play variance / true-talent variance (college: passes 203, carries 146, targets 128)."
   },
   {
    "name": "APV+",
    "formula": "100 + 15 × (value per game − position average) / position standard deviation, same season. NFL EDGE and IDL: half play credit, half QB hits per game. Safeties and corners add run stops per game (45% and 25%)."
   },
   {
    "name": "APAR",
    "formula": "season value − replacement rate × plays. Replacement rate = value per play of non-starting QBs, 3rd+ running backs and 5th+ receivers; per game for part-time defenders."
   },
   {
    "name": "APV Total",
    "formula": "Sum of play credit + return value (0.0675 × return yards over the season average for that kick + 0.7 per return TD)."
   },
   {
    "name": "APV pts",
    "formula": "Sum of raw play credit in a game or split, before shrinkage."
   }
  ]
 },
 {
  "section": "Regular vs line dependent",
  "rows": [
   {
    "name": "Offensive line credit",
    "formula": "Pass protection: each dropback the line earns the league value gap between clean and pressured dropbacks × (league pressure rate − pressured). Run blocking: line yards on designed runs (losses ×1.2, 0-4 yards full, 5-10 half, 11+ none) × that season's value per line yard. College uses a joint fit of line, runner and defense."
   },
   {
    "name": "Regular APV+, APAR, APV Total",
    "formula": "The line takes half of its measured credit out of the QB, receiver and rusher on each play, and the player stats are recomputed (APV+ rescaled within position and season)."
   },
   {
    "name": "Line dependent versions",
    "formula": "The same stats with that half left with the player."
   }
  ]
 },
 {
  "section": "Box-score and tracking stats",
  "rows": [
   {
    "name": "Success rate",
    "formula": "plays with EPA > 0 / plays"
   },
   {
    "name": "Explosive (big) play rate",
    "formula": "(passes of 20+ yards + runs of 10+) / plays"
   },
   {
    "name": "CPOE",
    "formula": "completion % − expected completion % (nflfastR model)"
   },
   {
    "name": "aDOT",
    "formula": "air yards / targets (or attempts)"
   },
   {
    "name": "Target share",
    "formula": "player targets / team targets"
   },
   {
    "name": "Sack rate",
    "formula": "sacks / dropbacks"
   },
   {
    "name": "Missed tackle rate",
    "formula": "missed tackles / (tackles + missed tackles)"
   },
   {
    "name": "Percentile",
    "formula": "share of the qualified pool (same position and season, or all teams that season) with a lower value × 100. For stats where lower is better (APV-, EPA allowed, sack rate allowed) the scale is flipped."
   }
  ]
 }
];
