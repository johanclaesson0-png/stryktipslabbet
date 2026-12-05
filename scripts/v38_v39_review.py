"""V38/V39 first stage: independent review perspectives, deterministic evidence.
Not independent AI agents. No probabilities or systems changed.
"""
import json, math
from datetime import datetime, timezone, timedelta
from pathlib import Path
from scripts.v35_quality import read,timestamp
from scripts.collect import write_json
SCHEMA="v38-v39-review-v1"
RULES="v39-descriptive-2026-12-05-v1"
SIGNS="1X2"

def aligned(doc,base,obs,close,now,time_keys):
    t=next((timestamp(doc.get(k)) for k in time_keys if doc.get(k)),None)
    created=timestamp(doc.get("created_at_utc"))
    return (doc.get("draw_number")==base["draw_number"] and t==obs
            and timestamp(doc.get("reg_close_time"))==close
            and doc.get("source_snapshot_sha256")==base["source_snapshot_sha256"]
            and created is not None and obs<=created<=now and created<close)

def by_number(doc,key="matches"):
    return {m["number"]:m for m in doc.get(key,[]) if isinstance(m,dict) and type(m.get("number")) is int}

def same(row,m):
    return row if (row.get("home"),row.get("away"))==(m["home"],m["away"]) else {}

def review(base, quality, insights, moves, experts, team_news, now):
    obs=timestamp(base["observed_at_utc"]);close=timestamp(base["reg_close_time"])
    if not obs or not close or not obs<=now or not obs<close:raise ValueError("invalid cutoff")
    if len(base["matches"])!=13 or {m["number"] for m in base["matches"]}!=set(range(1,14)):raise ValueError("invalid fixture count")
    qtime=timestamp(quality.get("generated_at"))
    qok=(quality.get("draw_number")==base["draw_number"] and quality.get("source_snapshot_sha256")==base["source_snapshot_sha256"]
         and timestamp(quality.get("observed_at"))==obs and timestamp(quality.get("reg_close_time"))==close
         and quality.get("mode")=="prospective" and qtime and obs<=qtime<=now and qtime<close)
    ix=by_number(insights) if aligned(insights,base,obs,close,now,("source_observed_at_utc",)) else {}
    mx=by_number(moves) if aligned(moves,base,obs,close,now,("observed_at_utc",)) else {}
    qx=by_number(quality) if qok else {}
    def current(d):
        t=timestamp(d.get("generated_at"))
        return d.get("draw_number")==base["draw_number"] and timestamp(d.get("market_observed_at"))==obs and timestamp(d.get("reg_close_time"))==close and t and obs<=t<=now and t<close
    ex=by_number(experts,"rows") if current(experts) else {}
    tx=by_number(team_news) if current(team_news) else {}
    out=[]
    for m in base["matches"]:
        n=m["number"];p=m["p"];streck=m["streck"]
        if len(p)!=3 or len(streck)!=3 or not all(math.isfinite(x) and 0<x<1 for x in p) or abs(sum(p)-1)>1e-5:raise ValueError("invalid probabilities")
        favorite=max(range(3),key=lambda j:p[j])
        i=same(ix.get(n,{}),m);mv=same(mx.get(n,{}),m);e=same(ex.get(n,{}),m);t=same(tx.get(n,{}),m)
        q=qx.get(n,{})
        if (q.get("home",{}).get("team"),q.get("away",{}).get("team"))!=(m["home"],m["away"]):q={}
        gaps=list(q.get("issues",[])) if q else ["Ingen tidsfryst V36-innehållsgranskning"]
        if not mv:gaps.append("Verifierad oddsrörelse saknas")
        if not e or e.get("groups",0)<2:gaps.append("Expertunderlag otillräckligt")
        if not t:gaps.append("Truppuppgifter och startelvor ej verifierade")
        if not i.get("head_to_head_last5"):gaps.append("Inbördes möten ej verifierade eller inga hittade")
        for side in ("home","away"):
            facts=i.get(side+"_facts",{});age=facts.get("days_since_last_match_at_observation")
            if type(age) is not int or not 0<age<=21 or len(facts.get("last10_matches",[]))<5:
                gaps.append(f"{m[side]}: fryst form saknas eller är för gammal")
        gaps=list(dict.fromkeys(gaps))
        roles=[]; flags=[]
        def role(name,source,notes):
            roles.append({"role":name,"source":source,"observations":notes or ["Otillräckligt verifierat underlag"]})
        def flag(code,source,detail):
            flags.append({"code":code,"source":source,"detail":detail})
        role("Datagranskare","V36",gaps or ["Inga rapporterade informationsluckor"])
        edge=streck[favorite]-100*p[favorite]
        role("Marknadsanalytiker","analysis + market_moves",[f"Favorittecken {SIGNS[favorite]}: {100*p[favorite]:.1f}%; streckavvikelse {edge:+.1f} pp"])
        if favorite!=1 and p[favorite]>=.5 and 1-p[favorite]>=.4:
            flag("favorite_miss_ge40","analysis","Minst 40 % marknadsrisk för utebliven favoritseger")
        if favorite!=1 and edge>=5:
            flag("crowd_over_5","analysis","Favoritstreck minst 5 pp över oddssannolikheten; ej bevisad skrällsignal")
        if mv:
            dp=mv.get("market_delta_pp",[]);ds=mv.get("streck_delta_pp",[])
            if len(dp)==3 and len(ds)==3 and favorite!=1 and ds[favorite]-dp[favorite]>=15:
                flag("crowd_market_divergence","market_moves","Streckökning överstiger marknadsrörelse med minst 15 pp")
        stats=[]
        # Require fresh and sufficient original match facts, not reconstructed post-close form.
        for side in ("home","away"):
            facts=i.get(side+"_facts",{});rows=facts.get("last10_matches",[])[:5]
            age=facts.get("days_since_last_match_at_observation")
            if len(rows)==5 and type(age) is int and 0<age<=21 and all(row.get("date","9999")<obs.date().isoformat() for row in rows):
                draws=sum(row.get("outcome")=="O" for row in rows)
                wins=sum(row.get("outcome")=="V" for row in rows)
                stats.append(f"{m[side]}: {draws}/5 kryss, {wins}/5 segrar i registrerade matcher")
                if draws>=3:flag("recent_draws_"+side,"match_insights",f"{m[side]}: minst 3 kryss i 5 färska registrerade matcher")
            else:stats.append(f"{m[side]}: otillräcklig eller gammal form; ingen formbaserad riskjustering")
        role("Statistiker","match_insights",stats)
        h2h=i.get("head_to_head_last5",[])
        hist=[]
        if h2h and favorite!=1:
            from scripts.league_history import key_team
            fav=key_team(m["home"] if favorite==0 else m["away"])
            nonwins=0;valid=0
            for row in h2h:
                if row.get("date","9999")>=obs.date().isoformat():continue
                h,a=key_team(row["home"]),key_team(row["away"])
                if fav not in (h,a):continue
                valid+=1;gf,ga=(row["home_goals"],row["away_goals"]) if h==fav else (row["away_goals"],row["home_goals"])
                nonwins+=gf<=ga
            hist=[f"Favoriten utan seger i {nonwins}/{valid} registrerade inbördes möten"]
            if valid>=4 and nonwins>=4:flag("h2h_nonwins","match_insights","Minst 4 inbördes möten utan favoritseger; litet historiskt urval")
        role("Historiker","match_insights",hist)
        sides=t.get("sides",{})
        role("Fotbollsanalytiker","V34",[f"{m[s]}: {len(sides.get(s,{}).get('absences',[]))} frånvarorapporter; startelva "+("rapporterad" if sides.get(s,{}).get("lineup") else "okänd") for s in ("home","away")] if t else [])
        role("Expertgranskare","V33",[f"{e.get('groups',0)} publicistgrupper; experimentellt underlag"] if e else [])
        role("Skrällgranskare","analysis + match_insights + market_moves",[f"{f['code']}: {f['detail']}" for f in flags])
        role("Kritiker","review",["Streckavvikelse är inte en kalibrerad skrällrisk.","Gemensamma datakällor räknas inte som oberoende bevis.","Saknat underlag är inte en signal om att favoriten förlorar."]+gaps)
        role("Huvudanalytiker","review",[f"{len(flags)} beskrivande indikatorer; {len(gaps)} rapporterade luckor. Ingen automatisk sannolikhetsändring."])
        out.append({"number":n,"home":m["home"],"away":m["away"],"market_p":p,"favorite":SIGNS[favorite],
                    "market_miss_probability":round(1-p[favorite],9),"market_draw_probability":p[1],
                    "crowd_edge_pp":round(edge,2),"flags":flags,"gaps":gaps,"roles":roles})
    return {"schema":SCHEMA,"rules":RULES,"draw_number":base["draw_number"],"source_snapshot_sha256":base["source_snapshot_sha256"],
            "observed_at":obs.isoformat(),"reg_close_time":close.isoformat(),"generated_at":now.isoformat(),
            "mode":"prospective" if now<close else "retrospective_diagnostic","matches":out,
            "model_effect":0,"review_engine":"deterministic_roles_v1","warning":"Regelbaserade granskningsroller, inte oberoende AI-agenter eller kalibrerad skrällmodell."}

def evaluation(archives,results):
    seen=set(); buckets={}
    # Prefer the last prospectively archived report in each draw.
    for d in sorted(archives,key=lambda x:x.get("generated_at",""),reverse=True):
        n=d.get("draw_number");r=results.get(n,{})
        if d.get("schema")!=SCHEMA or d.get("rules")!=RULES or d.get("mode")!="prospective" or n in seen:continue
        obs=timestamp(d.get("observed_at"));t=timestamp(d.get("generated_at"));close=timestamp(d.get("reg_close_time"));rt=timestamp(r.get("observed_at_utc"))
        outcome=r.get("outcome","")
        if not obs or not t or not close or not rt or not obs<=t<close<=rt or r.get("draw_number")!=n or len(outcome)!=13 or any(s not in SIGNS for s in outcome):continue
        if len(d.get("matches",[]))!=13 or {m["number"] for m in d["matches"]}!=set(range(1,14)):continue
        seen.add(n)
        for m in d["matches"]:
            if m["favorite"]=="X":continue
            actual=outcome[m["number"]-1]
            for code in {"all_non_draw_favorites",*(f["code"] for f in m["flags"])}:
                b=buckets.setdefault(code,{"n":0,"miss":0,"draw":0,"expected_miss":0.0})
                b["n"]+=1;b["miss"]+=actual!=m["favorite"];b["draw"]+=actual=="X";b["expected_miss"]+=m["market_miss_probability"]
    return {"draws":len(seen),"buckets":buckets,"selection":"latest archived prospective review per draw","warning":"Descriptive, no causal or calibrated predictive claim; small samples unreliable."}

def publish(public_data,source_data,now,verified_draws):
    p=Path(public_data);source=Path(source_data)
    snap=read(p/"latest.json");n=snap.get("draw_number")
    base=read(p/"analysis"/f"{n}.json")
    target=p/"v38"/"latest.json"
    try:
        if base.get("source_snapshot_sha256")!=snap.get("sha256") or base.get("observed_at_utc")!=snap.get("observed_at_utc"):raise ValueError("snapshot mismatch")
        report=review(base,read(p/"v36"/"latest.json"),read(p/"match_insights"/f"{n}.json"),
                      read(p/"market_moves"/f"{n}.json"),read(p/"v33"/"latest.json"),read(p/"v34"/"latest.json"),now)
    except (ValueError,TypeError,KeyError,AttributeError):
        report={"schema":SCHEMA,"mode":"unavailable","matches":[],"warning":"Ingen verifierad rapport"}
    write_json(target,report)
    archives=[read(f) for f in (source/"v38"/"archive").glob("*.json")]
    results={n:read(source/"results"/f"{n}.json") for n in verified_draws}
    write_json(p/"v38"/"evaluation.json",evaluation(archives,results))
    return report

def freeze(public_data,source_data,now):
    d=read(Path(public_data)/"v38"/"latest.json")
    t=timestamp(d.get("generated_at"));close=timestamp(d.get("reg_close_time"))
    if d.get("schema")==SCHEMA and d.get("mode")=="prospective" and t and close and t<=now<close:
        target=Path(source_data)/"v38"/"archive"/f'{d["draw_number"]}.json'
        if not target.exists():write_json(target,d)
        # Bounded final-window archive, updated only before cutoff and only
        # when strictly newer. The first report is never overwritten.
        if close-now<=timedelta(hours=2):
            final=target.with_name(f'{d["draw_number"]}-final.json')
            old=timestamp(read(final).get("generated_at"))
            if not old or t>old:write_json(final,d)

if __name__=="__main__":
    freeze(Path(".site/data"),Path("data"),datetime.now(timezone.utc))
