"""Verify the deployed public report belongs to the exact Actions run."""
import json,os,time,hashlib
from datetime import datetime,timezone
from pathlib import Path
from urllib.request import Request,urlopen

BASE="https://johanclaesson0-png.github.io/stryktipslabbet/data/"
REPORTS={"v112/latest.json":"v108-v112-operational-integrity-v1","v122/latest.json":"v113-v122-source-quality-v1","v150/latest.json":"v150-stable-release-v1"}

def match(d,schema,run,attempt):
    return isinstance(d,dict) and bool(run and attempt) and d.get("schema")==schema and str(d.get("run_id"))==str(run) and str(d.get("run_attempt"))==str(attempt)

def verify(run,attempt,reader,tries=6,pause=time.sleep,asset_reader=None):
    results={};assets={};release=None
    for i in range(tries):
        for path,schema in REPORTS.items():
            try:
                d=reader(path,run,attempt)
                ok=match(d,schema,run,attempt)
                results[path]={"status":"verified" if ok else "different_run_or_schema"}
                if path=="v150/latest.json":release=d if ok else None
            except (OSError,ValueError,TypeError):
                results[path]={"status":"unavailable"}
        assets=check_assets(release,asset_reader) if asset_reader is not None else {}
        if all(r["status"]=="verified" for r in results.values()) and (asset_reader is None or assets and all(v=="verified" for v in assets.values())):break
        if i+1<tries:pause(10)
    return {"schema":"v114-publication-receipt-v1","checked_at":datetime.now(timezone.utc).isoformat(),"run_id":run,"run_attempt":attempt,"reports":results,
            "assets":assets,"status":"verified" if all(r["status"]=="verified" for r in results.values()) and (asset_reader is None or assets and all(v=="verified" for v in assets.values())) else "not_verified",
            "warning":"Confirms public report identity at check time only, not preclose publication or complete collection."}

ASSETS=("index.html","matcher.html","laboratorium.html","veckans-analys.html","data/v112/latest.json","data/v122/latest.json")

def check_assets(release,reader):
    files=release.get("files",{}) if isinstance(release,dict) else {}
    out={}
    for path in ASSETS:
        entry=files.get(path) if isinstance(files,dict) else None
        if not isinstance(entry,dict):out[path]="missing_manifest_entry";continue
        try:
            raw=reader(path)
            out[path]="verified" if len(raw)==entry.get("bytes") and hashlib.sha256(raw).hexdigest()==entry.get("sha256") else "hash_mismatch"
        except (OSError,ValueError,TypeError):out[path]="unavailable"
    return out

def fetch_asset(path):
    if path not in ASSETS:raise ValueError("unexpected path")
    url=BASE.removesuffix("data/")+path+"?check="+str(time.time_ns())
    with urlopen(Request(url,headers={"Cache-Control":"no-cache","User-Agent":"Stryktipslabbet-release-check"}),timeout=10) as res:
        if res.geturl()!=url:raise ValueError("unexpected redirect")
        raw=res.read(8_000_001)
        if len(raw)>8_000_000:raise ValueError("oversized")
        return raw

def fetch(path,run,attempt):
    url=BASE+path+"?run="+run+"&attempt="+attempt+"&check="+str(time.time_ns())
    req=Request(url,headers={"Cache-Control":"no-cache","User-Agent":"Stryktipslabbet-publication-check"})
    with urlopen(req,timeout=12) as res:
        if res.geturl()!=url:raise ValueError("unexpected redirect")
        raw=res.read(4_000_001)
        if len(raw)>4_000_000:raise ValueError("oversized")
        return json.loads(raw)

if __name__=="__main__":
    d=verify(os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_RUN_ATTEMPT"],fetch,tries=3,asset_reader=fetch_asset)
    Path("publication-receipt.json").write_text(json.dumps(d,indent=2),encoding="utf-8")
    print(json.dumps(d))
    if d["status"]!="verified":raise SystemExit(1)
