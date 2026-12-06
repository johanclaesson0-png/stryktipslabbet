"""V58–V60: date audit, descriptive team strength and consolidated match evidence."""
from pathlib import Path
from scripts.v35_quality import timestamp,read
from scripts.v49_v51_experiment import prior_rows
from scripts.v59_strength import build_strength
from scripts.v46_v48_depth import team
from scripts.v52_v54_profiles import gaps
from scripts.v46_v48_depth import cache
from scripts.collect import write_json
from scripts.publish import valid_snapshot
from scripts.analyze import create_analysis
from scripts.v56_v57_match_review import index

def consolidated(base,comparison,review,strength,now):
    obs=timestamp(base["observed_at_utc"]);close=timestamp(base["reg_close_time"])
    if not obs or not close or not obs<=now<close:return []
    t=timestamp(comparison.get("generated_at"))
    ci=index(comparison) if comparison.get("schema")=="v57-match-comparison-v1" and comparison.get("draw_number")==base["draw_number"] and comparison.get("mode")=="current_preclose" and t==now else {}
    t=timestamp(review.get("generated_at"))
    ri=index(review) if review.get("schema")=="v38-v39-review-v1" and review.get("mode")=="prospective" and review.get("draw_number")==base["draw_number"] and review.get("source_snapshot_sha256")==base["source_snapshot_sha256"] and timestamp(review.get("observed_at"))==obs and timestamp(review.get("reg_close_time"))==close and t and obs<=t<=now else {}
    out=[]
    for m in base["matches"]:
        n=m["number"];p=m["p"];j=max(range(3),key=lambda j:p[j])
        c=ci.get(n,{});r=ri.get(n,{})
        if (c.get("home"),c.get("away"),c.get("market_p"))!=(m["home"],m["away"],p):c={}
        if (r.get("home"),r.get("away"),r.get("market_p"))!=(m["home"],m["away"],p):r={}
        lg=strength.get(c.get("league"),{});h=lg.get("teams",{}).get(team(m["home"]),{});a=lg.get("teams",{}).get(team(m["away"]),{})
        missing=list(c.get("gaps",[])) if c else ["match_comparison_missing"]
        if not r:missing.append("review_missing")
        else:missing.extend(r.get("gaps",[]))
        if h.get("rating") is None or a.get("rating") is None:missing.append("strength_missing")
        if h.get("recent_adjusted_form") is None or a.get("recent_adjusted_form") is None:missing.append("adjusted_form_missing")
        fav="1X2"[j]
        signals=[];counter=[]
        if j!=1:
            f,o=(h,a) if j==0 else (a,h)
            if f.get("rating") is not None and o.get("rating") is not None:
                d=round(f["rating"]-o["rating"],2)
                if d>=50:signals.append({"code":"elo_favorite_advantage","value":d,"source":"V59"})
                elif d<=-50:counter.append({"code":"elo_opponent_advantage","value":-d,"source":"V59"})
            if f.get("recent_adjusted_form") is not None and o.get("recent_adjusted_form") is not None:
                d=round(f["recent_adjusted_form"]-o["recent_adjusted_form"],4)
                if d>=.1:signals.append({"code":"adjusted_form_favorite_advantage","value":d,"source":"V59"})
                elif d<=-.1:counter.append({"code":"adjusted_form_opponent_advantage","value":-d,"source":"V59"})
        # Market/streck gap measures relative pricing, not independent evidence of a sporting upset.
        out.append({"number":n,"home":m["home"],"away":m["away"],"market_p":p,"favorite":fav,
                    "market_miss_probability":1-p[j],"market_draw_probability":p[1],
                    "favorite_crowd_gap_pp":round(m["streck"][j]-100*p[j],2),
                    "support":signals,"counter_evidence":counter,
                    "descriptive_indicators":r.get("flags",[]),"gaps":list(dict.fromkeys(missing)),
                    "strength":{"home":h or None,"away":a or None},
                    "warning":"Descriptive, correlated evidence; no new probability or betting action."})
    return out

def publish(data,public,now,research=None):
    data=Path(data);public=Path(public)
    groups,prov=prior_rows(data,now) if research is None else research;x=cache(data,"xg",now)
    audit=[];strength={}
    for league,g in groups.items():
        missing=gaps(g,x.get("rows",[]),league,now.date())
        audit.append({"league":league,"due":len(g["due"]),"known_results":len(set(g["known"])-g["conflicts"]),
                      "crosschecked_xg":len(g["verified"]),"date_corrections":g.get("date_reconciliation",[]),
                      "remaining_gaps":missing})
        strength[league]=build_strength(g,now.date())
    v58={"schema":"v58-date-audit-v1","generated_at":now.isoformat(),"leagues":audit,"model_effect":0,
         "warning":"Dates reconciled from agreeing sources, not assumed; original schedule unchanged. Missing xG remains unknown."}
    v59={"schema":"v59-strength-v1","generated_at":now.isoformat(),"leagues":strength,"model_effect":0,
         "warning":"Current descriptive ratings, not historical frozen forecasts; no cross-league comparison."}
    snap=read(public/"latest.json")
    v60={"schema":"v60-consolidated-v1","generated_at":now.isoformat(),"mode":"unavailable","matches":[],"model_effect":0}
    if valid_snapshot(snap,now):
        base=create_analysis(snap);close=timestamp(base["reg_close_time"])
        rows=consolidated(base,read(public/"v57"/"latest.json"),read(public/"v38"/"latest.json"),strength,now)
        v60.update(draw_number=base["draw_number"],source_snapshot_sha256=base["source_snapshot_sha256"],
                   observed_at=base["observed_at_utc"],reg_close_time=base["reg_close_time"],
                   mode="current_preclose" if now<close else "closed",matches=rows,
                   warning="Rule-based evidence review, not independent AI. No post-close reconstruction or model change.")
    for v,d in ((58,v58),(59,v59),(60,v60)):write_json(public/f"v{v}"/"latest.json",d)
    return v58,v59,v60
