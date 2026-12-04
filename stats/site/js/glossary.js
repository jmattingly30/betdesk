// Stat glossary shown at the bottom of every page. Keep in step with formulas.html.
export const GLOSSARY = [
 {
  "term": "APV",
  "def": "Adjusted Play Value. What each play was worth in points, compared with what an average player or team would produce in the same spot against the same opponent, with fumble and interception luck taken out."
 },
 {
  "term": "APV+",
  "def": "A player's APV per game scaled within his position and season: 100 = average, every 15 points = one standard deviation. The offensive line's share of each play is removed, so it measures the player alone. For teams, see Team APV+."
 },
 {
  "term": "Line dependent APV+",
  "def": "APV+ with the offensive line's share left in: the player keeps the credit his line earned on his plays. Offense only."
 },
 {
  "term": "APAR",
  "def": "APV Above Replacement. Season value minus what a replacement-level player (a backup QB, a 3rd running back, a 5th receiver, a part-time defender) would produce in the same plays. Line share removed."
 },
 {
  "term": "Line dependent APAR",
  "def": "APAR with the offensive line's share left in."
 },
 {
  "term": "APV Total",
  "def": "Season total of play credit plus returns in points, with no position scaling and no replacement line. Line share removed."
 },
 {
  "term": "Line dependent APV Total",
  "def": "APV Total with the offensive line's share left in."
 },
 {
  "term": "APV pts",
  "def": "Raw credit earned in one game or split, before the season-level shrinkage that APV+ and APAR use. Good for comparing games, not seasons."
 },
 {
  "term": "Team APV+",
  "def": "(Offense APV+ + 200 − Defense APV-) / 2. 100 = average team."
 },
 {
  "term": "Offense APV+",
  "def": "Points per drive the offense adds above an average offense, against an average defense, scaled so 100 = average (like wRC+)."
 },
 {
  "term": "Defense APV-",
  "def": "The same for points allowed per drive. Lower is better, like ERA-; 90 = allows 10% less than average."
 },
 {
  "term": "aEPA per drive",
  "def": "Adjusted value per drive behind Offense APV+ and Defense APV-: luck taken out, schedule adjusted."
 },
 {
  "term": "Team APAR",
  "def": "The sum of its players' APAR. By game: that game's team APV plus the season gap between the roster and replacement level."
 },
 {
  "term": "Rolling APV+",
  "def": "APV+ using only games played up to that week (solid) and over the last 4 games (dashed). The last point equals the season number."
 },
 {
  "term": "EPA",
  "def": "Expected points added: the change in expected points from before a play to after it."
 },
 {
  "term": "Success rate",
  "def": "Share of plays with positive EPA."
 },
 {
  "term": "Explosive / big play",
  "def": "A pass that gains 20+ yards or a run that gains 10+."
 },
 {
  "term": "Net EPA per play",
  "def": "Offense EPA per play minus defense EPA per play allowed."
 },
 {
  "term": "CPOE",
  "def": "Completion percentage over expected, from the nflfastR completion-probability model."
 },
 {
  "term": "aDOT",
  "def": "Average depth of target: air yards per pass attempt or target."
 },
 {
  "term": "YAC",
  "def": "Yards after the catch."
 },
 {
  "term": "YAC over expected",
  "def": "YAC minus the YAC Next Gen Stats expects from where and how the ball was caught."
 },
 {
  "term": "Separation",
  "def": "Average yards between the receiver and the nearest defender when the ball arrives (Next Gen Stats)."
 },
 {
  "term": "Target share / air yards share",
  "def": "Share of the team's targets or air yards that went to this player."
 },
 {
  "term": "Catch rate, yards per target, first down rate",
  "def": "Catches, yards and first downs per target."
 },
 {
  "term": "Sack rate",
  "def": "Sacks per dropback (taken by an offense, made by a defense)."
 },
 {
  "term": "Pressures, hurries, knockdowns, QB hits",
  "def": "Pressures, hurries and knockdowns come from Pro Football Reference charting; QB hits from the NFL play-by-play."
 },
 {
  "term": "TFL",
  "def": "Tackle for loss."
 },
 {
  "term": "Missed tackle rate",
  "def": "Missed tackles divided by tackle attempts (Pro Football Reference)."
 },
 {
  "term": "Late and close",
  "def": "4th quarter or overtime with the score within 8."
 },
 {
  "term": "Percentile",
  "def": "Share of qualified players (same position, same season) or teams (same season) this value beats. Red = high, white = average, blue = low. Every shaded cell on the site is a league percentile."
 }
];
