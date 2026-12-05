"""Model version stamps (J 2026-12-05 naming rule, rollout step 3).

Reads app/data/model_versions.json and gives:
  stamp("nfl_game")             -> "nfl_game@2.4"  (the version live now; None if unknown)
  at("nfl_game", "2026-11-20")  -> "nfl_game@2.3"  (the version that was live on that date)
Never raises: a missing or broken file returns None so model runs never stop over a label.
Writers load it with load() below or importlib (models/ is not a package)."""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "..", "app", "data", "model_versions.json")
_MV = None
LINEAGE = {"live", "superseded", "retired"}


def _load():
    global _MV
    if _MV is None:
        try:
            with open(PATH) as fh:
                _MV = json.load(fh)
        except Exception:
            _MV = {}
    return _MV


def _model(mid):
    mv = _load()
    for m in (mv.get("models") or []) + (mv.get("tools") or []):
        if m.get("id") == mid:
            return m
    return None


def stamp(mid):
    """Version live now, as 'id@N.N'."""
    try:
        m = _model(mid)
        if not m:
            return None
        for v in m.get("versions") or []:
            if v.get("status") == "live":
                return f"{mid}@{v['v']}"
    except Exception:
        pass
    return None


def at(mid, d):
    """Version that was live on date d (YYYY-MM-DD): latest dated lineage version on or before d."""
    try:
        m = _model(mid)
        if not m or not d:
            return None
        d = str(d)[:10]
        best = None
        for v in m.get("versions") or []:
            if v.get("challenger") or v.get("status") not in LINEAGE:
                continue
            vd = str(v.get("date") or "")[:10]
            if vd and vd <= d and (best is None or vd >= best[0]):
                best = (vd, v["v"])
        return f"{mid}@{best[1]}" if best else None
    except Exception:
        return None
