"""V52: reuse already archived official raw scores, never infer scores from signs."""
from pathlib import Path
from hashlib import sha256
import json,re
from scripts.v35_quality import timestamp,read
from scripts.v46_v48_depth import team
from scripts.collect import parse_result
from scripts.publish import valid_snapshot,valid_result

def extract(raw,official,snap,now):
    n=official.get("draw_number");seen=timestamp(official.get("observed_at_utc"))
    close=timestamp(snap.get("reg_close_time"))
    if not seen or not close or not valid_snapshot(snap,now) or snap.get("draw_number")!=n or not valid_result(official,{n:close},now):return []
    if sha256(raw).hexdigest()!=official.get("sha256"):return []
    try:
        doc=json.loads(raw);parsed=parse_result(doc,n,seen)
        if parsed["outcome"]!=official["outcome"] or parsed["payouts"]!=official["payouts"] or doc["result"].get("cancelled") is not False:return []
        matches={m["number"]:m for m in snap["matches"]};out=[]
        for e in doc["result"]["events"]:
            m=matches[e["eventNumber"]]
            if e.get("cancelled") is not False or e.get("participantType")!="Team":continue
            pp=e.get("participants",[])
            if len(pp)!=2 or {p.get("type") for p in pp}!={"home","away"}:continue
            names={p["type"]:team(p["name"]) for p in pp}
            if names!={s:team(m[s]) for s in ("home","away")}:continue
            kick=timestamp(m.get("match_start"));score=e.get("outcomeScore") or {}
            h,a=score.get("home"),score.get("away")
            if not kick or not close<=kick<seen or kick.date()>=now.date() or type(h) is not int or type(a) is not int or not 0<=h<=30 or not 0<=a<=30:continue
            sign="1" if h>a else "2" if a>h else "X"
            if sign!=e.get("outcome") or sign!=official["outcome"][m["number"]-1]:continue
            out.append({"date":kick.date().isoformat(),"home":names["home"],"away":names["away"],
                        "score":(h,a),"draw":n,"position":m["number"],"match_id":e.get("matchId"),
                        "raw_sha256":official["sha256"],"observed_at":seen.isoformat(),
                        "scheduled_kickoff":kick.isoformat()})
        return out
    except (ValueError,TypeError,KeyError,AttributeError):return []

def official_scores(data,now):
    data=Path(data);out=[]
    for f in (data/"results").glob("*.json"):
        official=read(f);n=official.get("draw_number");h=official.get("sha256","")
        seen=timestamp(official.get("observed_at_utc"))
        if type(n) is not int or f.stem!=str(n) or not re.fullmatch(r"[a-f0-9]{64}",h) or not seen or seen>now:continue
        # Current-season and recent results only. Bound archive traversal.
        y=now.year if now.month>=7 else now.year-1
        if seen.year<y or seen.date()<now.date().replace(year=now.year,month=7,day=1) and now.month>=7:continue
        snapshots=[s for p in (data/"snapshots"/str(n)).glob("*.json") if valid_snapshot(s:=read(p),now)]
        if not snapshots:continue
        s=max(snapshots,key=lambda d:timestamp(d["observed_at_utc"]))
        raw=data/"raw_results"/(str(n)+"-"+h[:12]+".json")
        try:
            if raw.stat().st_size>2_000_000:continue
            out.extend(extract(raw.read_bytes(),official,s,now))
        except OSError:continue
    return out
