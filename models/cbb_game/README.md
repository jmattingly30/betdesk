# CBB projection + price check (J 2026-11-02, CBB first on the projection + tiers system)

> **Name (J 2026-12-05 naming rule, `app/data/model_versions.json`):** CBB game Version 2.4 (live): v2 stack with own-roster preseason. 2.1-2.4 live here (was "CBB Model A + Model B"; 2.0 = CBB v2 in `models/rebuild/basketball/cbb_live`). The A/B/C tiers below are Price check 2.0/2.1 (retired: the desk prices every game through `models/pricing`, Price check 3.2). Folder renamed 2026-12-05 from `models/cbb_ab`.
Doc: https://claude.ai/artifact/KKp8zU6M1g8V8wrzG2xTC4
- lib.py: v2 history frame, end-game terms, possession sim (sim_game) anchored to projection means.
- projection_test.py -> projection_test.json: end-game shift on mean totals (net negative, not used), v2 vs implied closing team totals.
- projection_sim_test.py -> projection_sim_test.json: sim shape vs normal on closing lines (no gain).
- tiers_test.py -> tiers_test.json: tier rules, month-CV on 2026 DK opener; 'live' = coefficients used by live.py.
  Needs /tmp/f_cbb_open.parquet: run research/model-b-confidence-2026-11/cbb.py first.
- live.py -> app/data/cbb_game.json (+ history/runs.jsonl). Run after live_cbb.py and export_slates.py.
- grade.py -> history/grade.json (ESPN finals).
