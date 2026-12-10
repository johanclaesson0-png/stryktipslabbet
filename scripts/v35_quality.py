"""V35: audit the actual validated Pages output, never alter forecasts."""
import json
from datetime import datetime, timezone
from pathlib import Path

def read(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}

def timestamp(value):
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo is not None else None
    except (AttributeError, TypeError, ValueError):
        return None

def build(data, now, key_configured=False, publication_approved=False):
    data = Path(data)
    snapshot = read(data / "latest.json")
    n = snapshot.get("draw_number")
    obs = timestamp(snapshot.get("observed_at_utc"))
    close = timestamp(snapshot.get("reg_close_time"))
    matches = snapshot.get("matches")
    valid = (type(n) is int and n > 0 and obs is not None and close is not None
             and obs <= now and obs < close and isinstance(matches, list)
             and len(matches) == 13 and all(isinstance(m, dict) for m in matches)
             and {m.get("number") for m in matches} == set(range(1,14))
             and isinstance(snapshot.get("sha256"), str) and bool(snapshot["sha256"]))
    rows = []
    def add(name, state, detail):
        rows.append({"name": name, "state": state, "detail": detail})
    threshold = 120 if close and (close-now).total_seconds() > 86400 else 60
    age = round((now-obs).total_seconds()/60) if obs else None
    phase = "open" if valid and now < close else "closed" if valid else "unknown"
    if not valid:
        add("Grunddata", "missing", "Ingen komplett verifierad publicerad kupong")
    else:
        add("Grunddata", "closed" if phase == "closed" else "stale" if age > threshold else "ok",
            "13/13 matcher; observationens ålder: %d min" % age)
    for name, folder in (("Grundanalys","analysis"),("Personlig analys","personal"),
                         ("Spikvakten","spikvakt"),("Oddsrörelser","market_moves"),
                         ("Matchfakta","match_insights"),("Formmodell","form_model"),
                         ("Streckvärdesunderlag","pool_value")):
        d = read(data / folder / ("%s.json" % n)) if valid else {}
        source = timestamp(d.get("source_observed_at_utc") or d.get("original_observed_at_utc") or d.get("observed_at_utc"))
        aligned = (valid and d.get("draw_number") == n and source == obs
                   and d.get("source_snapshot_sha256") == snapshot["sha256"]
                   and timestamp(d.get("reg_close_time")) == close)
        add(name, "closed" if aligned and phase == "closed" else
            "stale" if aligned and age > threshold else "ok" if aligned else
            "missing" if not d else "mismatch",
            "Samma observation som grunddata" if aligned else
            "Saknas i publiceringen" if not d else "Fel omgång, källtid eller källhash")
    # V36: a matching file/hash does not establish usable form.
    if valid:
        deep=read(data/"match_insights"/f"{n}.json")
        records=deep.get("matches")
        expected={m["number"]:(m.get("home"),m.get("away")) for m in matches}
        aligned_deep=(deep.get("draw_number")==n and deep.get("source_snapshot_sha256")==snapshot["sha256"]
                      and timestamp(deep.get("source_observed_at_utc"))==obs
                      and timestamp(deep.get("reg_close_time"))==close
                      and isinstance(records,list) and len(records)==13
                      and all(isinstance(m,dict) and type(m.get("number")) is int for m in records))
        if aligned_deep:
            actual={m["number"]:(m.get("home"),m.get("away")) for m in records}
            aligned_deep=actual==expected and all(all(isinstance(t,str) and t.strip() for t in pair) for pair in expected.values())
        usable=0
        if aligned_deep:
            for m in records:
                for side in ("home","away"):
                    f=m.get(side+"_facts")
                    if not isinstance(f,dict) or f.get("team")!=m[side]:continue
                    days=f.get("days_since_last_match_at_observation");recent=f.get("last10_matches")
                    if type(days) is int and 0<days<=21 and isinstance(recent,list) and len(recent)>=5:
                        usable+=1
        if usable<26:
            for row in rows:
                if row["name"] in ("Matchfakta","Formmodell") and row["state"] in ("ok","closed","stale"):
                    if row["state"]=="ok":row["state"]="partial"
                    row["detail"]+=f"; {usable}/26 lag med minst fem registrerade matcher och senaste match högst 21 dagar gammal; se V36"
    def current(name):
        d = read(data / name / "latest.json")
        return d if valid and d.get("draw_number") == n and timestamp(d.get("market_observed_at")) == obs and timestamp(d.get("reg_close_time")) == close and timestamp(d.get("generated_at")) is not None and obs <= timestamp(d["generated_at"]) <= now and timestamp(d["generated_at"]) < close else {}
    expert = current("v33")
    count = expert.get("expert_eligible_matches",0)
    count = count if type(count) is int and 0 <= count <= 13 else 0
    add("Expertunderlag V33", "closed" if phase == "closed" else "ok" if count == 13 else "partial" if count else "missing",
        "%d/13 matcher med minst två publicistgrupper; experimentellt" % count)
    team = current("v34")
    sides = [s for m in team.get("matches",[]) if isinstance(m,dict)
             for s in m.get("sides",{}).values() if isinstance(s,dict)]
    covered = sum(bool(s.get("lineup") or s.get("absences")) for s in sides)
    confirmed = sum(isinstance(s.get("lineup"),dict) and s["lineup"].get("status")=="confirmed" for s in sides)
    add("Truppunderlag V34", "closed" if phase == "closed" else "ok" if covered == 26 else "partial" if covered else "missing",
        "%d/26 lag med rapport; %d bekräftade elvor. Okänt är inte skadefritt." % (covered, confirmed))
    add("API-Football", "configured" if key_configured and publication_approved else "missing",
        "Nyckel och publiceringstillstånd konfigurerade; åtkomst ej verifierad" if key_configured and publication_approved else
        "Nyckel eller publiceringstillstånd saknas")
    return {"schema":"v35-data-quality-v1","generated_at":now.isoformat(),
            "draw_number":n if valid else None,"observed_at":obs.isoformat() if valid else None,
            "reg_close_time":close.isoformat() if valid else None,"phase":phase,
            "stale_after_minutes":threshold,"rows":rows,
            "publication":"Byggkontroll; livepublicering ej verifierad"}

def write(data, now, key_configured=False, publication_approved=False):
    target = Path(data)/"v35"/"latest.json"
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(build(data, now, key_configured, publication_approved),
                                 ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
