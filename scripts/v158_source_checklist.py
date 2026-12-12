"""V158: source checklist. A timestamp, a report and coverage are distinct."""
from datetime import timedelta
from pathlib import Path
from scripts.v35_quality import read,timestamp
from scripts.form_quality import form_status

NAMES={"market":"Svenska Spel – odds och streck","form":"Ordinarie lagform",
       "results":"Championship – resultatarkiv","alternative":"Alternativa ligaresultat (forskning)",
       "xg":"xG (forskning)","squad":"Spelare, frånvaro och startelvor",
       "experts":"Expertunderlag","cups":"Cupmatcher och belastning"}
REQUIRED=tuple(NAMES)

def row(key,state="unknown",count=None,total=None,fetched=None,checked=None,detail="Verifierat underlag saknas.",unit="lag",attempt=None,attempted_at=None):
    return {"id":key,"name":NAMES[key],"state":state,"count":count,"total":total,"unit":unit,
            "recorded_fetch_at":fetched,"checked_at":checked,"detail":detail,"latest_attempt":attempt,"latest_attempt_at":attempted_at}

def clock(value,now):
    t=timestamp(value)
    return t.isoformat() if t and t<=now else None

def attempt_evidence(doc,now,allowed=("ok","failed","started")):
    """A provider attempt clock is not the cached document's fetch clock."""
    t=clock(doc.get("attempted_at"),now)
    state=doc.get("status")
    if not t or state not in allowed:return {"latest_attempt":None,"latest_attempt_at":None}
    return {"latest_attempt":state,"latest_attempt_at":t}

def exact_matches(records,snap):
    if not isinstance(records,list) or len(records)!=13:return False
    if not all(isinstance(m,dict) and type(m.get("number")) is int for m in records):return False
    return {m["number"]:(m.get("home"),m.get("away")) for m in records}=={m["number"]:(m.get("home"),m.get("away")) for m in snap["matches"]}

def form_row(public,snap,now):
    d=read(Path(public)/"form/features"/f'{snap["draw_number"]}.json')
    obs=timestamp(snap["observed_at_utc"]);close=timestamp(snap["reg_close_time"]);made=timestamp(d.get("created_at_utc"))
    if not (d.get("schema")=="stryktipslabbet-team-form-v1" and d.get("draw_number")==snap["draw_number"] and
            d.get("source_snapshot_sha256")==snap["sha256"] and timestamp(d.get("source_observed_at_utc"))==obs and
            timestamp(d.get("reg_close_time"))==close and made and obs<=made<=now and made<close and
            d.get("cutoff_date_exclusive")==obs.date().isoformat() and exact_matches(d.get("matches"),snap)):
        return row("form",total=26)
    states=[form_status(m.get(side+"_form"),obs.date().isoformat())["state"] for m in d["matches"] for side in ("home","away")]
    n=states.count("current")
    return row("form","complete" if n==26 else "partial" if n else "stale" if "stale" in states else "missing",
               n,26,checked=made.isoformat(),detail=f"{states.count('stale')} lag med gammal form. Minst fem matcher, senaste 1–21 dagar före observationen. Källornas individuella hämtningstider är inte styrkta här.")

def build(data,public,snap,source,op,now):
    rows={key:row(key) for key in REQUIRED}
    obs=timestamp(snap.get("observed_at_utc"));close=timestamp(snap.get("reg_close_time"))
    if not obs or not close or obs>now or obs>=close or now>=close or source.get("status")!="preclose":
        return {"schema":"v158-source-checklist-v1","status":"not_current","rows":list(rows.values()),"all_complete":False}
    checked=clock(source.get("generated_at"),now)
    age=(now-obs).total_seconds()/60;limit=120 if close-now>timedelta(days=1) else 60
    col=op.get("collectors",{}).get("stryktipset",{});rc=source.get("collection_receipts",{}).get("stryktipset",{})
    start,end=timestamp(col.get("started_at")),timestamp(col.get("completed_at"))
    state=col.get("status","not_reported")
    same=bool(op.get("run_id") and op.get("run_attempt") and op["run_id"]==source.get("run_id") and op["run_attempt"]==source.get("run_attempt") and start and end and start<=end<=now)
    saved=same and state=="saved" and rc.get("collector_status")==state and rc.get("status")=="observations_match_run_window" and start<=obs<=end
    reused=same and state=="throttled" and rc.get("collector_status")==state and obs<=start
    market="stale" if age>limit else "complete" if saved or reused else "error" if same and state in ("fetch_error","error","rejected") else "unknown"
    rows["market"]=row("market",market,13,13,obs.isoformat(),checked,"Ny observation verifierad i körningens tidsfönster." if saved else "Tidigare giltig observation återanvänd; ingen ny hämtning i denna körning." if reused else "Ny hämtning är inte styrkt i senaste körningens kvittens.",unit="matcher",attempt=state if same else "not_reported",attempted_at=start.isoformat() if same else None)
    rows["form"]=form_row(public,snap,now)
    ch=source.get("championship",{});primary=ch.get("primary_archive",{});n=primary.get("teams_with_recent_result")
    primary_doc=read(Path(data)/"form/leagues"/ch.get("season","unknown")/"en.2.json")
    rows["results"]=row("results","partial" if type(n) is int and n>0 else "stale" if primary.get("status")=="stale" else "unknown",n if type(n) is int else None,24,clock(primary_doc.get("fetched_at_utc"),now),checked,
        "Antal lag med konfliktfritt resultat senaste 21 dagarna; inte verifierad fullständig resultattäckning.")
    receipt=read(Path(data)/"form/fetch_receipts"/ch.get("season","unknown")/"en.2.json")
    if receipt.get("schema")=="v167-league-fetch-receipt-v1" and receipt.get("league")=="en.2" and receipt.get("season")==ch.get("season"):
        rows["results"].update(attempt_evidence(receipt,now,("updated","unchanged","rejected","failed","started")))
        if rows["results"]["latest_attempt"]=="rejected":
            rows["results"]["detail"]+=" Senaste JSON-filen underkänd; tidigare källdata bevarade."
        elif rows["results"]["latest_attempt"]=="unchanged":
            rows["results"]["detail"]+=" Senaste JSON-hämtning gav inga nya resultat."
    alt=read(Path(data)/"v55/candidate.json");st=read(Path(data)/"v55/status.json");a=ch.get("alternative_candidate",{});n=a.get("due_with_score");total=ch.get("due_fixtures")
    rows["alternative"]=row("alternative","research" if type(n) is int and n>0 else "unknown",n if type(n) is int else None,total if type(total) is int else None,clock(alt.get("fetched_at"),now),checked,
        "Championship: passerade schemapositioner med kandidatresultat. Inte produktionsgodkänd; källrättigheter återstår.",unit="matcher")
    rows["alternative"].update(attempt_evidence(st,now))
    records=source.get("matches")
    sides=[]
    if exact_matches(records,snap):
        for m in records:
            ss=m.get("sides")
            if not isinstance(ss,list) or len(ss)!=2 or not all(isinstance(x,dict) and x.get("side") in ("home","away") and x.get("team")==m[x["side"]] for x in ss) or {x["side"] for x in ss}!={"home","away"}:
                sides=[];break
            sides.extend(ss)
    if len(sides)==26:
        recent=sum(x.get("xg",{}).get("status")=="observed_unverified" for x in sides)
        squad=sum(x.get("players",{}).get("status")=="observed_unverified" for x in sides)
        cup=sum(x.get("cup",{}).get("status")=="observed_unverified" for x in sides)
        xg=read(Path(data)/"v46_v48/xg.json")
        rows["xg"]=row("xg","research" if recent else "stale" if any(x.get("xg",{}).get("status")=="stale" for x in sides) else "missing",recent,26,clock(xg.get("fetched_at"),now),checked,"Lag med nyliga observerade xG-uppgifter; full täckning och publiceringstid är inte verifierade.")
        rows["squad"]=row("squad","partial" if squad else "missing",squad,26,checked=checked,detail="Lag med observerad rapport. Okänd frånvaro betyder inte skadefri; ingen hämtningstid styrkt i denna rapport.")
        rows["cups"]=row("cups","partial" if cup else "unknown",cup,26,checked=checked,detail="Lag med positiva cupobservationer; frånvaro av observation bevisar inte att inga cupmatcher spelats.")
    rows["xg"].update(attempt_evidence(read(Path(data)/"v46_v48/xg.status.json"),now))
    cs=read(Path(data)/"v53/status.json")
    rows["cups"].update(attempt_evidence(cs,now,("checked","failed","started")))
    if rows["cups"]["latest_attempt"]=="checked":
        competitions=cs.get("competitions")
        expected=("fa_cup","efl_cup","ucl","uel","uecl")
        if isinstance(competitions,dict) and set(competitions)==set(expected) and all(isinstance(competitions[k],dict) for k in expected):
            states=[competitions[k].get("status") for k in expected]
            good=states.count("ok")
            missing=states.count("not_uniquely_listed")
            failed=states.count("failed")
            rows["cups"]["detail"]+=f" Senaste katalogkontroll: {good}/5 tävlingar hämtade, {missing} ej entydigt identifierade, {failed} hämtningsfel. Övriga okända."
    h=read(Path(public)/"v35/latest.json")
    if h.get("schema")=="v35-data-quality-v1" and h.get("draw_number")==snap["draw_number"] and timestamp(h.get("observed_at"))==obs and timestamp(h.get("reg_close_time"))==close and clock(h.get("generated_at"),now):
        access=[x for x in h.get("rows",[]) if isinstance(x,dict) and x.get("name")=="API-Football"]
        if len(access)==1 and access[0].get("state")=="missing":
            rows["squad"]["detail"]+=" API-Football: nyckel eller publiceringsgodkännande saknas; ingen aktivering gjord."
        experts=[x for x in h.get("rows",[]) if isinstance(x,dict) and x.get("name")=="Expertunderlag V33"]
        if len(experts)==1:
            e=experts[0]
            rows["experts"]=row("experts","missing" if e.get("state")=="missing" else "partial",checked=h["generated_at"],detail=str(e.get("detail",""))+" Ingen separat lyckad hämtning styrkt här.")
    from scripts.v178_expert_measurements import SCHEMA as EXPERT_SCHEMA, SOURCE as EXPERT_SOURCE, retired_catalog
    d=read(Path(data)/"v178"/"experts"/f'{snap["draw_number"]}.json')
    if d.get("schema")==EXPERT_SCHEMA and d.get("draw_number")==snap["draw_number"] and timestamp(d.get("reg_close_time"))==close and d.get("source_terms")==EXPERT_SOURCE:
        records=d.get("matches",[])
        # Revalidate measurement clocks and counts before reporting coverage.
        if isinstance(records,list) and len(records)<=13 and all(isinstance(r,dict) and type(r.get("number")) is int and 1<=r["number"]<=13 and clock(r.get("checked_at"),now) and timestamp(r["checked_at"])<close and type(r.get("observations")) is int and r["observations"]>=0 and isinstance(r.get("counts"),dict) and set(r["counts"])=={"1","X","2"} and all(type(v) is int and v>=0 for v in r["counts"].values()) and sum(r["counts"].values())==r["observations"] for r in records) and len({r["number"] for r in records})==len(records):
            fresh=[r for r in records if now-timestamp(r["checked_at"])<=timedelta(hours=3)]
            positive=[r for r in fresh if r["observations"]>0]
            current=sum(r["observations"] for r in positive)
            old=sum(r["observations"] for r in records)
            state="partial" if positive else "stale" if old else "missing"
            if d.get("status") in ("access_blocked","provider_error","catalog_retired") and not positive:state="error"
            rows["experts"]=row("experts",state,len(positive),13,clock(d.get("last_success_at"),now),checked,
                f"Forecast Record: {current} aktuella arkiverade resultatobservationer över {len(positive)}/13 matcher. Senast kända totalt {old}. {len(fresh)} matchkällor kontrollerade inom tre timmar. Ingen individuell tipsåtergivning, oberoende originalgranskning eller modellpåverkan. Källa: forecastrecord.com/api/.",
                unit="matcher",attempt="ok" if d.get("status")=="reviewed_all" else "failed" if d.get("status") in ("access_blocked","provider_error","catalog_retired") else "started" if d.get("status")=="attempt_started" else "checked",attempted_at=clock(d.get("latest_attempt_at"),now))
    retired=retired_catalog(Path(data)/"v178"/"experts",now)
    if retired and rows["experts"]["state"]!="partial":
        rows["experts"]=row("experts","error",0,13,checked=checked,
            detail="Forecast Records katalog är avvecklad (HTTP 410). Senaste faktiska kontroll: "+retired["checked_at"]+". Automatisk omhämtning pausad tills fungerande ersättningskälla verifierats. Ingen ny expertobservation styrkt.",unit="matcher",attempt="failed",attempted_at=retired["checked_at"])
    return {"schema":"v158-source-checklist-v1","status":"current_check","rows":list(rows.values()),
            "all_complete":all(r["state"]=="complete" for r in rows.values()),
            "warning":"Komplett betyder endast verifierad täckning enligt angiven kontroll. Forskningskällor och okända områden kan aldrig räknas som kompletta."}
