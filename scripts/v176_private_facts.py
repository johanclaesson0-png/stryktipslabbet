"""Private local report: no CI, public web, logs or repository output."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
from scripts.v175_pitch_probe import Client, probe, as_time

def save_local(report, folder, repo):
    folder=folder.resolve()
    repo=repo.resolve()
    if folder==repo or repo in folder.parents:
        raise ValueError("private output must be outside repository")
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    if os.name=="posix" and folder.stat().st_mode & 0o077:
        raise ValueError("private output directory permissions")
    fd,path=tempfile.mkstemp(prefix=".facts-",suffix=".tmp",dir=folder)
    dest=folder/("draw-"+str(report["draw_number"])+".json")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(report,f,ensure_ascii=False,allow_nan=False)
        os.replace(path,dest)
    finally:
        if os.path.exists(path):os.unlink(path)
    return dest

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--outdir",default="data",help="read-only official input directory")
    args=parser.parse_args()
    if any(os.getenv(k) for k in ("CI","GITHUB_ACTIONS")):
        raise SystemExit("Local-only tool: not permitted in CI.")
    key=os.getenv("PITCHAPI_KEY")
    if not key or os.getenv("PITCHAPI_RESEARCH_APPROVED")!="1":
        raise SystemExit("Local key and explicit private-use approval required.")
    try:
        snap=json.loads((Path(args.outdir)/"latest.json").read_text())
        rows=[];now=datetime.now(timezone.utc)
        counts=probe(snap,Client(key),now,private_rows=rows)
        done=datetime.now(timezone.utc)
        if done>=as_time(snap["reg_close_time"]) or counts["matched_fixtures"]==0:
            raise ValueError("no valid preclose report")
        report={"schema":"v176-private-matchfacts-v1","draw_number":snap["draw_number"],
                "source":"PitchAPI","source_url":"https://pitchapi.dev/",
                "market_observed_at":snap["observed_at_utc"],"reg_close_time":snap["reg_close_time"],
                "collected_at":counts["completed_at"],"coverage":counts,"matches":rows,
                "warning":"Observed shot xG is not proof of complete events. Predicted lineups are not confirmed; unknown absences are not healthy. No model effect."}
        save_local(report,Path.home()/".stryktipslabbet-private",Path(__file__).resolve().parents[1])
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
        raise SystemExit("Private report unavailable; no new verified report written.") from None
    print("Private local report saved outside repository; no values logged.")
if __name__=="__main__":main()
