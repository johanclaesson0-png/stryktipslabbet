"""Engångstest av API-Football-planens historik + frånvaro inför omgång 4984.
Max ~20 anrop. Loggar ENDAST antal/booleaner; spelaruppgifter skrivs till probe.json som krypteras."""
import json, os, sys, urllib.parse, urllib.request
KEY = os.environ.get("APIFOOTBALL_KEY", "").strip()
if not KEY: sys.exit("nyckel saknas")
calls = 0
def get(ep, **p):
    global calls
    calls += 1
    url = "https://v3.football.api-sports.io/" + ep + "?" + urllib.parse.urlencode(p)
    req = urllib.request.Request(url, headers={"x-apisports-key": KEY, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.load(r)
    err = d.get("errors")
    return d.get("response") or [], (list(err.keys()) if isinstance(err, dict) else err) or None, (err if isinstance(err, dict) else None)
out = {"seasons": {}, "current": {}}
st, e, _ = get("status")
acct = st if isinstance(st, dict) else {}
print("PLAN:", (acct.get("subscription") or {}).get("plan"), "anrop idag:", (acct.get("requests") or {}).get("current"), "/", (acct.get("requests") or {}).get("limit_day"))
for y in (2021, 2022, 2023, 2024, 2025, 2026):
    fx, err, emsg = get("fixtures", league=39, season=y)
    fin = [f for f in fx if (f.get("fixture") or {}).get("status", {}).get("short") == "FT"]
    rec = {"fixtures": len(fx), "finished": len(fin), "error": err, "error_text": emsg}
    if y in (2022, 2024) and fin:
        fid = fin[len(fin) // 2]["fixture"]["id"]
        lu, e1, m1 = get("fixtures/lineups", fixture=fid)
        inj, e2, m2 = get("injuries", fixture=fid)
        rec.update(lineup_teams=len(lu), lineup_starters=sum(len(t.get("startXI") or []) for t in lu), injuries=len(inj), lu_err=e1, inj_err=e2)
        out["seasons"][str(y) + "_sample"] = {"lineups": lu, "injuries": inj}
    print("SÄSONG", y, {k: v for k, v in rec.items() if k != "error_text"}, "fel:", emsg)
    out["seasons"][str(y)] = rec
for lg in (39, 40, 41, 42):
    fx, err, emsg = get("fixtures", league=lg, season=2026, date="2026-12-19")
    inj, e2, m2 = get("injuries", league=lg, season=2026, date="2026-12-19")
    print("4984 liga", lg, "matcher", len(fx), "frånvaroposter", len(inj), "fel:", emsg, m2)
    out["current"][str(lg)] = {"fixtures": fx, "injuries": inj}
print("ANROP TOTALT:", calls)
json.dump(out, open("probe.json", "w"), ensure_ascii=False)
