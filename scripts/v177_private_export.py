"""Explicit, encrypted-only private export; no plain report or key is written."""
import json,os,subprocess
from datetime import datetime,timezone
from pathlib import Path
from scripts.v175_pitch_probe import Client,probe,as_time

def main():
    if os.getenv("PITCHAPI_RESEARCH_APPROVED")!="1" or not os.getenv("PITCHAPI_KEY") or not os.getenv("RECIPIENT_PUBLIC_KEY"):
        raise SystemExit("Private-use approval, provider key and recipient public key required.")
    if os.getenv("GITHUB_REF")!="refs/heads/main" or os.getenv("GITHUB_EVENT_NAME")!="workflow_dispatch":
        raise SystemExit("Trusted manual main workflow only.")
    root=Path(__file__).resolve().parents[1]
    folder=Path(os.environ["RUNNER_TEMP"]).resolve()
    if folder==root or root in folder.parents:
        raise SystemExit("Refusing repository output.")
    dest=folder/"v177-private-envelope.json"
    try:
        # Never pass the provider key to the encryption subprocess.
        env={k:os.environ[k] for k in ("PATH","RECIPIENT_PUBLIC_KEY") if k in os.environ}
        cmd=["node",str(root/"scripts/v177_seal.mjs")]
        subprocess.run(cmd+["--validate"],env=env,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        snap=json.loads((root/"data/latest.json").read_text())
        rows=[];now=datetime.now(timezone.utc)
        counts=probe(snap,Client(os.environ["PITCHAPI_KEY"]),now,private_rows=rows)
        done=datetime.now(timezone.utc)
        if done>=as_time(snap["reg_close_time"]) or counts["matched_fixtures"]!=13 or len(rows)!=13:
            raise ValueError("unverified coupon")
        report={"schema":"v176-private-matchfacts-v1","draw_number":snap["draw_number"],"source":"PitchAPI",
                "source_url":"https://pitchapi.dev/","market_observed_at":snap["observed_at_utc"],
                "reg_close_time":snap["reg_close_time"],"collected_at":counts["completed_at"],"coverage":counts,"matches":rows,
                "warning":"Observed shot xG is not proof of complete events. Predicted lineups are not confirmed; unknown absences are not healthy. No model effect."}
        subprocess.run(cmd+["--seal",str(dest)],input=json.dumps(report,ensure_ascii=False,allow_nan=False).encode(),env=env,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        print(json.dumps({"status":"encrypted_only","draw_number":snap["draw_number"],"matched_fixtures":counts["matched_fixtures"],"form_teams":counts["form_teams"],"xg_teams":counts["xg_teams_five_games"],"named_lineup_teams":sum(row.get(side+"_lineup") is not None for row in rows for side in ("home","away")),"calls":counts["calls"]}))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError,subprocess.SubprocessError):
        raise SystemExit("Private export failed; no report values logged.") from None
if __name__=="__main__":main()
