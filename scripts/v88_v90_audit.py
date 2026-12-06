"""V88/V90: descriptive operational audit; no model inputs or recommendations."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import math
from scripts.collect import write_json
from scripts.publish import valid_snapshot
from scripts.v35_quality import read, timestamp

GAMES = {"stryktipset": 13, "europatipset": 13, "topptipset": 8}

def valid_other(d, game, now, allow_partial=False):
    t, close = timestamp(d.get("observed_at_utc")), timestamp(d.get("reg_close_time"))
    if (d.get("schema") != "stryktipslabbet-other-game-v16" or d.get("game") != game
        or type(d.get("draw_number")) is not int or d["draw_number"] <= 0
        or not t or not close or t >= close or t > now):
        return False
    n = GAMES[game]
    ms = d.get("matches")
    if not isinstance(ms, list) or len(ms) != n or not all(isinstance(m, dict) for m in ms):
        return False
    if {m.get("number") for m in ms if type(m.get("number")) is int} != set(range(1, n+1)):
        return False
    for m in ms:
        if not all(isinstance(m.get(k), str) and m[k].strip() for k in ("home", "away")):
            return False
        if m["home"].strip()==m["away"].strip():return False
        start=timestamp(m.get("match_start"))
        if m.get("match_start") and (not start or start<=t):return False
        for key in ("odds", "streck"):
            v = m.get(key)
            if key=="odds" and v is None and allow_partial:continue
            if not isinstance(v, list) or len(v) != 3 or not all(type(x) in (float,int) and math.isfinite(x) for x in v):
                return False
            if key == "odds" and not all(1 < x < 10000 for x in v):
                return False
            if key == "streck" and not (all(0 <= x <= 100 for x in v) and 98.9 <= sum(v) <= 101.1):
                return False
    return True

def minutes(delta):
    return round(delta.total_seconds()/60, 1)

def summarize_draw(files, game, now):
    valid, invalid = [], 0
    complete_times=set();partial_times=set()
    for path in files:
        d = read(path)
        ok = valid_snapshot(d, now) if game == "stryktipset" else valid_other(d, game, now, allow_partial=True)
        if not ok or str(d.get("draw_number")) != path.parent.name:
            invalid += 1
            continue
        observed=timestamp(d["observed_at_utc"])
        valid.append((observed, timestamp(d["reg_close_time"])))
        if game=="stryktipset" or valid_other(d,game,now):complete_times.add(observed)
        else:partial_times.add(observed)
    if not valid:
        return {"status": "no_valid_observations", "invalid_files": invalid}
    closes = {c for _, c in valid}
    if len(closes) != 1:
        return {"status": "conflicting_close_times", "invalid_files": invalid}
    close = closes.pop()
    times = sorted({t for t, _ in valid})
    start = close - timedelta(hours=2)
    end = close - timedelta(minutes=30)
    window = [t for t in times if start <= t <= end]
    day = [t for t in times if close-t <= timedelta(hours=24)]
    gaps = [minutes(b-a) for a,b in zip(day,day[1:])]
    return {"status": "closed" if now >= close else "open",
            "close": close.isoformat(), "first": times[0].isoformat(),
            "last": times[-1].isoformat(), "distinct_observations": len(times),
            "invalid_files": invalid, "window_observations": len(window),
            "complete_odds_observations":len(complete_times),
            "fixture_only_observations":len(partial_times-complete_times),
            "complete_odds_window_observations":sum(start<=t<=end for t in complete_times),
            "window_state": "observed" if window else "not_due" if now < start else "in_progress" if now <= end else "no_archived_observation",
            "last_24h_max_internal_gap_minutes": max(gaps, default=None),
            "minutes_last_to_close": minutes(close-times[-1]) if now >= close else None,
            "minutes_since_last": minutes(now-times[-1]) if now < close else None}

def audit(data, public, now):
    data, public = Path(data), Path(public)
    games = {}
    for game in GAMES:
        root = data/"snapshots" if game == "stryktipset" else data/"other_games"/game/"snapshots"
        dirs = sorted((p for p in root.glob("*") if p.is_dir() and p.name.isdigit()),
                      key=lambda p: int(p.name), reverse=True)[:12]
        games[game] = [{"draw_number": int(p.name), **summarize_draw(p.glob("*.json"), game, now)} for p in dirs]
    return {"schema": "v88-observation-audit-v1", "generated_at": now.isoformat(),
            "games": games, "archive_receipt": read(public/"v73"/"latest.json"),
            "warning": "Archived observations only; absent files do not establish failed cron or provider. Draws without any archive are invisible. Internal gaps exclude the unobserved edges.",
            "model_effect": 0}

def coverage(public, now, data=None):
    public = Path(public)
    xg = read(public/"v47"/"latest.json")
    english = read(public/"v48"/"latest.json")
    quality = read(public/"v35"/"latest.json")
    rows = quality.get("rows", [])
    cups = {}
    if data is not None:
        from scripts.v53_cup_load import observations
        _, cups = observations(Path(data), now)
    return {"schema": "v90-coverage-inventory-v1", "generated_at": now.isoformat(),
            "draw_number": quality.get("draw_number"), "draw_phase": quality.get("phase"),
            "xg": {"source_time": xg.get("fetched_at"), "reported_leagues": xg.get("leagues", {}),
                   "teams_with_five_recent_xg": xg.get("teams_with_five_recent_xg", {})},
            "english_results": {"season": english.get("season"), "leagues": english.get("leagues", [])},
            "team_and_form": [r for r in rows if isinstance(r,dict) and r.get("name") in
                ("Matchfakta", "Formmodell", "Truppunderlag V34", "API-Football")],
            "cup_coverage": cups,
            "warning": "Inventory of existing reports, not independent source verification. Empty or stale coverage is unknown; historical xG is not preclose evidence.",
            "model_effect": 0}

def publish(data, public, now):
    public = Path(public)
    write_json(public/"v88"/"latest.json", audit(data, public, now))
    write_json(public/"v90"/"latest.json", coverage(public, now, data))

if __name__ == "__main__":
    publish(Path("data"), Path(".site/data"), datetime.now(timezone.utc))
