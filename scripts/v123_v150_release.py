"""V123–V150: consolidated release evidence. No prediction changes.
A report is a build inventory, not a proof of source truth or live deployment.
"""
from collections import Counter
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
from time import perf_counter
import os,json
from scripts.collect import write_json
from scripts.v35_quality import timestamp
from scripts.v114_publication_check import match

# Canonical reporting ownership: preserve old outputs for consumers.
REPORTS={
 "inventory":("v43/latest.json","v43-evidence-inventory-v1"),
 "models":("v66/latest.json","v66-model-register-v1"),
 "weekly":("v75/latest.json","v75-weekly-evaluation-v1"),
 "archive":("v73/latest.json","v73-archive-integrity-v1"),
 "information_archive":("v99/latest.json","v99-availability-evaluation-v1"),
 "information_receipt":("v103/latest.json","v103-archive-receipt-v1"),
 "operations":("v112/latest.json","v108-v112-operational-integrity-v1"),
 "sources":("v122/latest.json","v113-v122-source-quality-v1"),
 "review":("v100/latest.json","v100-v102-review-v1"),
}
GROUPS={
 "evidence":[43,66,72,85,100,150],
 "quality":[35,74,90,93,97,122],
 "history":[40,64,67,70,71,75],
 "operations":[73,88,91,103,112,114,150],
}
PUBLIC_FILES=("index.html","matcher.html","laboratorium.html","veckans-analys.html",
              "data/v112/latest.json","data/v122/latest.json")

def integer(v):
    return v if type(v) is int and v>=0 else None

class ReportReader:
    """One bounded read per canonical path per report build; no global cache."""
    def __init__(self,root):
        self.root=Path(root);self.cache={};self.reads=0;self.hits=0;self.bytes=0
    def get(self,name):
        path,schema=REPORTS[name]
        if path in self.cache:
            self.hits+=1;return self.cache[path]
        self.reads+=1
        try:
            with (self.root/path).open("rb") as f:raw=f.read(8_000_001)
            self.bytes+=len(raw)
            if len(raw)>8_000_000:raise ValueError("oversized")
            doc=json.loads(raw)
            if not isinstance(doc,dict) or doc.get("schema")!=schema:doc={}
        except (OSError,ValueError,TypeError):doc={}
        self.cache[path]=doc
        return doc

def evidence(reader):
    inventory=reader.get("inventory")
    rows=inventory.get("draws")
    cohorts=None
    if isinstance(rows,list) and all(isinstance(r,dict) and type(r.get("draw")) is int for r in rows):
        by={}
        for r in rows:
            n=r["draw"]
            if n in by:break
            by[n]=r
        else:
            cohorts={k:sorted(n for n,r in by.items() if r.get(field) is True) for k,field in (
                ("historical_results","result_archive"),("locked_odds","locked_odds_streck"),
                ("verified_settlements","verified_settlement"),("matched_insights","matched_insights"),
                ("matched_movement","matched_movement"))}
    return {"draw_cohorts":cohorts,"counts":{k:len(v) for k,v in cohorts.items()} if cohorts is not None else None,
            "settled_without_locked_odds":sorted(set(cohorts["verified_settlements"])-set(cohorts["locked_odds"])) if cohorts is not None else None,
            "warning":"Different populations; do not infer missing odds from result archive or combine overlapping cohorts."}

def models(reader):
    doc=reader.get("models")
    if not isinstance(doc.get("models"),list):return None
    out=[]
    for r in doc["models"]:
        if not isinstance(r,dict):continue
        n=integer(r.get("matches"));a=integer(r.get("adjusted_matches"));d=integer(r.get("adjusted_draws"));mode=r.get("mode")
        eligible=mode=="prospective" and n is not None and a is not None and d is not None and n>=a>=300 and d>=30 and r.get("state")=="manual_review_only"
        state="manual_review_only" if eligible else "separate_retrospective" if mode=="retrospective" else "unknown" if n is None or a is None or a>n else "no_test_data" if n==0 else "baseline_only" if a==0 else "insufficient_evidence"
        out.append({"version":r.get("version"),"name":r.get("name"),"mode":mode,"matches":n,"adjusted_matches":a,
                    "adjusted_draws":d,"state":state,"automatic_promotion":False})
    return out

def weekly(reader):
    d=reader.get("weekly")
    if not isinstance(d.get("weeks"),list):return None
    return [{"week":w.get("week"),"settled_draws":integer(w.get("settled_draws")),
             "shared_snapshot_draws":integer(w.get("shared_snapshot_draws"))} for w in d["weeks"] if isinstance(w,dict)]

def archive(reader):
    a=reader.get("archive");b=reader.get("information_receipt")
    fam=a.get("families",{})
    return {"draw_number":a.get("draw_number"),"phase":a.get("phase"),
            "families":{k:{"state":v.get("state"),"remote":v.get("remote")} for k,v in fam.items() if isinstance(v,dict)},
            "information_draw":b.get("draw_number"),"information_receipt":b.get("status","not_checked"),
            "settled_information_draws":integer(reader.get("information_archive").get("settled_draws")),
            "warning":"Current receipt only; past receipt retention is limited. No retroactive proof."}

def manifest(site):
    site=Path(site);rows={}
    for rel in PUBLIC_FILES:
        p=site/rel
        try:
            raw=p.read_bytes()
            rows[rel]={"bytes":len(raw),"sha256":sha256(raw).hexdigest()}
        except OSError:rows[rel]=None
    return rows

def build(root,public,now):
    started=perf_counter();root,public=Path(root),Path(public)
    reader=ReportReader(public)
    inventory=evidence(reader);ms=models(reader);weeks=weekly(reader);ar=archive(reader)
    op=reader.get("operations");sources=reader.get("sources")
    review=reader.get("review")
    # Repeat access deliberately uses the same canonical reader, without recomputing producers.
    statuses={name:bool(reader.get(name)) for name in REPORTS}
    files=manifest(public.parent)
    run=op.get("run_id");attempt=op.get("run_attempt")
    aligned=match(sources,REPORTS["sources"][1],run,attempt)
    return {"schema":"v150-stable-release-v1","version":150,"generated_at":now.isoformat(),
            "run_id":run,"run_attempt":attempt,"model_effect":0,
            "report_inventory":statuses,"report_groups":GROUPS,"evidence":inventory,"models":ms,"weekly_cohorts":weeks,"archive":ar,
            "source_quality":{"status":sources.get("status","unavailable"),"championship":sources.get("championship",{}),
                              "same_run_as_operations":aligned},
            "files":files,"architecture_inventory":review.get("files",{}),
            "measurement":{"canonical_reads":reader.reads,"cache_hits":reader.hits,"bytes_read":reader.bytes,
                           "report_build_ms":round((perf_counter()-started)*1000,3),
                           "scope":"V150 aggregation only, no measured speedup of legacy producers"},
            "release_checks":{"required_reports_present":all(statuses.values()),"selected_files_present":all(v is not None for v in files.values()),
                              "run_reports_aligned":aligned,"live_http_verified":None,
                              "new_model_approved":False,"rights_review_complete":False},
            "limitations":["No new source rights or official club IDs verified.","No model superiority claim; adjusted matches and draw cohorts must be observed prospectively.",
                           "No independent proof of preclose publication from a postdeploy check.","No legacy report removed; producer refactoring requires measured equivalence."],
            "warning":"Build status is not deployment status. Manual review threshold is not proof of model improvement."}

def publish(root,public,now):
    d=build(root,public,now);write_json(Path(public)/"v150/latest.json",d);return d

if __name__=="__main__":
    publish(Path("."),Path(".site/data"),datetime.now(timezone.utc))
