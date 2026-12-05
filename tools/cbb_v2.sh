#!/bin/bash
# CBB v2 refresh on its own (morning chain B5, then the CBB steps that read it), for re-running after a failed morning.
source "$(dirname "$0")/ci.sh"; setup_paths
step "B5 CBB v2 (in-season ratings refresh + live_cbb)" bash models/rebuild/basketball/cbb_live/refresh_cbb.sh
step "C4d CBB projection + tiers" bash -c "python3 models/cbb_game/live.py && python3 models/cbb_game/grade.py"
step "C4c projections export" python3 app/export_projections.py
step "C4h Watch the sim" python3 models/sims/build.py CBB
publish; commit "CBB v2 refresh" || echo "commit" >> "$FAILS"; finish
