"""V52/V54: exact result gap inventory and descriptive team profiles.
No current profile is used to reconstruct earlier forecasts.
"""
from datetime import datetime,timezone,date
from pathlib import Path
from scripts.v49_v51_experiment import prior_rows,team_form,league_load
from scripts.v53_cup_load import observations,cup_load
from scripts.collect import write_json
from scripts.v35_quality import read
from scripts.v46_v48_depth import cache,team

def gaps(group,xg_rows,league,day):
    ix={(m["date"],m["home"],m["away"]):m for m in xg_rows if m["league"]==league}
    out=[]
    for k in sorted(group["due"]):
        state=[]
        if k in group["conflicts"]:state.append("result_conflict")
        elif k not in group["known"]:state.append("result_missing")
        if k not in ix:state.append("xg_record_missing")
        elif k not in group["verified"]:state.append("xg_result_not_crosschecked")
        elif ix[k].get("xg_home") is None or ix[k].get("xg_away") is None:state.append("xg_value_missing")
        if state:out.append({"date":k[0],"home":k[1],"away":k[2],"issues":state,
                             "days_ago":(day-date.fromisoformat(k[0])).days})
    return out

def window(group,keys,name):
    known=[k for k in keys if k in group["known"] and k not in group["conflicts"]]
    result={"scheduled":len(keys),"confirmed":len(known),"missing":len(keys)-len(known),
            "complete":len(keys)==5 and len(known)==5,
            "latest":keys[0][0] if keys else None,"goals_for":None,"goals_against":None,
            "points_per_match":None,"wins":None,"draws":None,"losses":None,"clean_sheets":None,
            "xg":None,"xga":None,"xg_matches":0,"trend":None}
    gf=[];ga=[];xgs=[]
    for k in known:
        h,a=group["known"][k];f,g=(h,a) if k[1]==name else (a,h)
        gf.append(f);ga.append(g)
        row=group["verified"].get(k)
        if row and row.get("xg_home") is not None and row.get("xg_away") is not None:
            xgs.append((row["xg_home"],row["xg_away"]) if k[1]==name else (row["xg_away"],row["xg_home"]))
    result["xg_matches"]=len(xgs)
    # Strict windows, no partial aggregates presented as five-match form.
    if result["complete"]:
        w=sum(f>g for f,g in zip(gf,ga));d=sum(f==g for f,g in zip(gf,ga))
        result.update(goals_for=sum(gf),goals_against=sum(ga),points_per_match=round((3*w+d)/5,3),
                      wins=w,draws=d,losses=5-w-d,clean_sheets=sum(g==0 for g in ga))
        if len(xgs)==5:
            diffs=[x-a for x,a in xgs]
            result.update(xg=round(sum(x for x,a in xgs)/5,3),xga=round(sum(a for x,a in xgs)/5,3),
                          trend=round(sum(diffs[:2])/2-sum(diffs[2:])/3,3))
    return result

def profile(group,name,day,cups):
    keys=sorted([k for k in group["due"] if name in k[1:]],reverse=True)
    windows={"overall":window(group,keys[:5],name),
             "home":window(group,[k for k in keys if k[1]==name][:5],name),
             "away":window(group,[k for k in keys if k[2]==name][:5],name)}
    for w in windows.values():
        w["age_days"]=(day-date.fromisoformat(w["latest"])).days if w["latest"] else None
        w["fresh_21d"]=w["age_days"] is not None and 0<w["age_days"]<=21
    observed=cup_load(cups,name,day,group["due"])
    league=league_load(group,name,day)
    return {"team":name,"windows":windows,"league_load":league,"cup_load":observed,
            "verified_recent_xg":team_form(group,name,day) is not None,
            "model_effect":0}

def publish(data,public,now,research=None):
    data=Path(data);public=Path(public)
    groups,prov=prior_rows(data,now) if research is None else research;xg=cache(data,"xg",now)
    cups,cup_coverage=observations(data,now)
    report=[];profiles={}
    for league,g in groups.items():
        missing=gaps(g,xg.get("rows",[]),league,now.date())
        profiles[league]=[profile(g,t,now.date(),cups) for t in sorted(g["teams"])]
        report.append({"league":league,"due":len(g["due"]),"known_results":len(set(g["known"])-g["conflicts"]),
                       "alternative_added":g.get("alternative_added",0),"alternative_source":g.get("alternative_source"),
                       "official_added":g.get("official_added",0),"official_evidence":g.get("official_evidence",[]),"v55_result_source":g.get("v55_result_source",{}),
                       "crosschecked_xg":len(g["verified"]),"conflicts":len(g["conflicts"]),
                       "gap_count":len(missing),"recent_gaps":sum(r["days_ago"]<=21 for r in missing),"gaps":missing})
    r={"schema":"v52-result-reconciliation-v1","generated_at":now.isoformat(),"leagues":report,
       "model_effect":0,"warning":"Exact league fixture match. Missing xG stays unknown; result agreement is not independent xG validation."}
    c={"schema":"v53-cup-load-v1","generated_at":now.isoformat(),"coverage":cup_coverage,
       "source_status":read(data/"v53"/"status.json"),"observations":len(cups),"model_effect":0,
       "warning":"OpenLigaDB ODbL 1.0; observed cup matches only. No completeness or true rest inferred."}
    p={"schema":"v54-team-profiles-v1","generated_at":now.isoformat(),"xg_source":prov,"leagues":profiles,
       "model_effect":0,"warning":"Current descriptive league profiles, not archived predictions. Five-match windows; no imputation. Cup counts are incomplete."}
    for v,d in ((52,r),(53,c),(54,p)):write_json(public/f"v{v}"/"latest.json",d)
    return r,c,p
