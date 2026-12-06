"""Verify the deployed public report belongs to the exact Actions run."""
import json,os,time
from datetime import datetime,timezone
from pathlib import Path
from urllib.request import Request,urlopen

BASE="https://johanclaesson0-png.github.io/stryktipslabbet/data/"
REPORTS={"v112/latest.json":"v108-v112-operational-integrity-v1","v122/latest.json":"v113-v122-source-quality-v1"}

def match(d,schema,run,attempt):
    return isinstance(d,dict) and bool(run and attempt) and d.get("schema")==schema and str(d.get("run_id"))==str(run) and str(d.get("run_attempt"))==str(attempt)

def verify(run,attempt,reader,tries=6,pause=time.sleep):
    results={}
    for i in range(tries):
        for path,schema in REPORTS.items():
            try:
                d=reader(path,run,attempt)
                results[path]={"status":"verified" if match(d,schema,run,attempt) else "different_run_or_schema"}
            except (OSError,ValueError,TypeError):
                results[path]={"status":"unavailable"}
        if all(r["status"]=="verified" for r in results.values()):break
        if i+1<tries:pause(10)
    return {"schema":"v114-publication-receipt-v1","checked_at":datetime.now(timezone.utc).isoformat(),"run_id":run,"run_attempt":attempt,"reports":results,
            "status":"verified" if all(r["status"]=="verified" for r in results.values()) else "not_verified",
            "warning":"Confirms public report identity at check time only, not preclose publication or complete collection."}

def fetch(path,run,attempt):
    url=BASE+path+"?run="+run+"&attempt="+attempt+"&check="+str(time.time_ns())
    req=Request(url,headers={"Cache-Control":"no-cache","User-Agent":"Stryktipslabbet-publication-check"})
    with urlopen(req,timeout=12) as res:
        if res.geturl()!=url:raise ValueError("unexpected redirect")
        raw=res.read(4_000_001)
        if len(raw)>4_000_000:raise ValueError("oversized")
        return json.loads(raw)

if __name__=="__main__":
    d=verify(os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_RUN_ATTEMPT"],fetch)
    Path("publication-receipt.json").write_text(json.dumps(d,indent=2),encoding="utf-8")
    print(json.dumps(d))
    if d["status"]!="verified":raise SystemExit(1)
