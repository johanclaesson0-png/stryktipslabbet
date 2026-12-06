"""V103–105: exact remote archive receipt. Not independent cryptographic timestamping."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import os, subprocess
from scripts.collect import write_json
from scripts.v35_quality import read,timestamp
from scripts.v97_v99_evidence import valid_archive
from scripts.v73_v75_readiness import remote_blob

def verify(root,public,now=None,clock=None,reader=None,commit=None):
    root,public=Path(root).resolve(),Path(public)
    clock=clock or (lambda:datetime.now(timezone.utc));now=now or clock()
    snap=read(public/"latest.json")
    n=snap.get("draw_number");close=timestamp(snap.get("reg_close_time"))
    d={"schema":"v103-archive-receipt-v1","draw_number":n,"generated_at":now.isoformat(),
       "status":"unavailable","run_id":os.getenv("GITHUB_RUN_ID"),"model_effect":0,
       "warning":"Exact bytes read from remote main; not independent cryptographic timestamping. Later verification cannot prove earlier publication."}
    if type(n) is not int or not close:return d
    target=root/"data/v98/archive"/f"{n}.json"
    if not target.is_file():
        d["status"]="no_local_archive";return d
    a=read(target)
    candidates=sorted((root/"data/snapshots"/str(n)).glob("*.json"))
    source=next((p for p in candidates if valid_archive(a,read(p),now)),None)
    if source is None or timestamp(a.get("reg_close_time"))!=close:
        d["status"]="invalid_local_archive";return d
    try:
        if commit is None:
            subprocess.run(["git","fetch","--no-tags","origin","main"],cwd=root,check=True,timeout=30,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            commit=subprocess.check_output(["git","rev-parse","FETCH_HEAD"],cwd=root,text=True,timeout=10).strip()
        if not isinstance(commit,str) or len(commit)!=40 or any(c not in "0123456789abcdef" for c in commit):
            raise ValueError("invalid commit")
        fetch=reader or (lambda p:remote_blob(root,commit,p))
        ab,sb=fetch(target),fetch(source)
        checked=clock()
        d.update(remote_commit=commit,checked_at=checked.isoformat(),
                 frozen_at=a["frozen_at"],reg_close_time=a["reg_close_time"])
        if ab!=target.read_bytes() or sb!=source.read_bytes():
            d["status"]="mismatch";return d
        d.update(status="verified_before_close" if timestamp(a["frozen_at"])<=checked<close else "verified_after_close" if checked>=close else "invalid_clock",
                 archive_file_sha256=sha256(ab).hexdigest(),snapshot_file_sha256=sha256(sb).hexdigest())
    except (OSError,ValueError,subprocess.SubprocessError):
        d["status"]="remote_unavailable"
    return d

def publish(root,public,now,remote=False):
    public=Path(public)
    report=verify(root,public,now) if remote else {"schema":"v103-archive-receipt-v1","generated_at":now.isoformat(),"status":"not_checked","model_effect":0}
    write_json(public/"v103/latest.json",report)
    return report

if __name__=="__main__":
    publish(Path("."),Path(".site/data"),datetime.now(timezone.utc),remote=True)
