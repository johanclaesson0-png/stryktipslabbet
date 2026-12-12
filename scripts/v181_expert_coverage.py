"""V181: count verified human identities once per match, independent of market type.
Only existing source-reviewed, prospective V24 inputs; no new publication rights.
"""
import argparse
from datetime import datetime,timezone
from pathlib import Path
import unicodedata
from scripts.v24_experts import accepted,validate_panel
from scripts.v35_expert_refresh import validate
from scripts.v25_history import read,instant
from scripts.collect import write_json

TARGET=200
SCHEMA="v181-human-expert-coverage-v1"

def identity(row):
    # Same displayed person across registry aliases is not a second expert.
    return "".join(c for c in unicodedata.normalize("NFKC",row["name"]).casefold() if c.isalnum())

def coverage(base,snap,panel,doc,now):
    close,_=validate(base,snap,now)
    rows=[]
    if doc is not None and doc.get("mode")=="prospective":
        rows=accepted(doc,base,panel,now)
    by=[]
    for m in sorted(base["matches"],key=lambda x:x["number"]):
        group=[r for r in rows if r["number"]==m["number"]]
        humans=[r for r in group if r["kind"]=="human"]
        ids={identity(r) for r in humans}-{""}
        by.append({"number":m["number"],"home":m["home"],"away":m["away"],
                   "human_experts":len(ids),"human_result":len({identity(r) for r in humans if r["type"]=="result"}-{""}),
                   "human_first":len({identity(r) for r in humans if r["type"]=="first"}-{""}),
                   "human_system":len({identity(r) for r in humans if r["type"]=="system"}-{""}),
                   "other_sources":len({r["id"] for r in group if r["kind"]!="human"}),
                   "remaining":max(0,TARGET-len(ids))})
    return {"schema":SCHEMA,"draw_number":base["draw_number"],"reg_close_time":close.isoformat(),
            "checked_at":now.isoformat(),"source_snapshot_sha256":snap["sha256"],
            "target_per_match":TARGET,"total_target":13*TARGET,
            "registered_human_candidates":len({identity(x) for x in panel.values() if x["kind"]=="human"}-{""}),
            "accepted_v24_observations":len(rows),"unique_human_observations":sum(x["human_experts"] for x in by),
            "complete_matches":sum(x["remaining"]==0 for x in by),
            "coverage_target_met":all(x["remaining"]==0 for x in by),
            "matches":by,"warning":"Existing source-reviewed V24 inputs only. Counts are not proof of independently verified source rights or automatic source retrieval. Human market types overlap. No model effect."}

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--outdir",default="data");args=parser.parse_args()
    data=Path(args.outdir);now=datetime.now(timezone.utc)
    snap=read(data/"latest.json")
    if not snap:return
    n=snap["draw_number"];base=read(data/"analysis"/f"{n}.json")
    try:
        if now>=instant(snap["reg_close_time"]):return
        report=coverage(base,snap,validate_panel(read(data/"v24/panel.json")),read(data/"v24_inputs"/f"{n}.json"),now)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        print("V181: no valid prospective audit");return
    if datetime.now(timezone.utc)>=instant(snap["reg_close_time"]):return
    write_json(data/"v181"/"coverage"/f"{n}.json",report)
    print("V181 human observations",report["unique_human_observations"],"complete matches",report["complete_matches"],"/13")
if __name__=="__main__":main()
