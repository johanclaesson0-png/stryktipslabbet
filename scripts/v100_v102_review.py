"""V100–V102: build inventory and evidence status, not a model or security certification."""
from datetime import datetime, timezone
from pathlib import Path
from scripts.collect import write_json
from scripts.v35_quality import read

FAMILIES = {
    "grund_och_historik": ("status.json","analysis-index.json","history/summary.json"),
    "kvalitet_och_drift": tuple(f"v{n}/latest.json" for n in (35,36,38,41,73,74,75,82,83,84,88,91,97,99)),
    "forskningskallor": tuple(f"v{n}/latest.json" for n in (46,47,48,52,53,54,55,56,57,58,59,60,90,92,95,96)),
    "evidens_och_experiment": tuple(f"v{n}/latest.json" for n in (40,42,43,44,45,51,63,64,65,66,67,68,69,70,71,72,85)),
}
def build(root,public,now):
    root,public=Path(root),Path(public)
    files={}
    for name,pattern in (("python_modules","scripts/*.py"),("test_modules","tests/test*.py"),
                         ("workflow_files",".github/workflows/*.yml"),("documentation","docs/*.md"),("html_pages","*.html")):
        files[name]=sum(p.is_file() for p in root.glob(pattern))
    reports={}
    for family,paths in FAMILIES.items():
        reports[family]={"listed":len(paths),"readable":sum(bool(read(public/p)) for p in paths),
                         "missing_or_empty":[p for p in paths if not read(public/p)]}
    inventory=read(public/"v43/latest.json")
    model=read(public/"v66/latest.json")
    models=model.get("models")
    prospect=[m for m in models if m.get("mode")=="prospective"] if isinstance(models,list) else None
    archived=read(public/"v99/latest.json")
    receipt=read(public/"v73/latest.json")
    actions=read(public/"v91/latest.json")
    history=read(public/"v72/latest.json")
    return {"schema":"v100-v102-review-v1","generated_at":now.isoformat(),
            "files":files,"reports":reports,
            "evidence":{"historical_result_draws":inventory.get("history_draws"),
                        "locked_odds_draws":inventory.get("counts",{}).get("locked_odds_streck"),
                        "verified_settled_draws":inventory.get("counts",{}).get("verified_settlement"),
                        "historical_diagnostic_matches":history.get("matches"),
                        "prospective_variants":len(prospect) if prospect is not None else None,
                        "variants_with_test_matches":sum(bool(m.get("matches")) for m in prospect) if prospect is not None else None,
                        "variants_with_adjusted_matches":sum(bool(m.get("adjusted_matches")) for m in prospect) if prospect is not None else None,
                        "v98_settled_draws":archived.get("settled_draws"),
                        "v73_remote_receipts":{k:v.get("remote") for k,v in receipt.get("families",{}).items()},
                        "actions_status":actions.get("status")},
            "priorities":["P0: Actual preclose receipts and intact archived source details",
                          "P0: Distinguish collector outcomes from successful workflow runs",
                          "P0: Public repository source rights",
                          "P1: Source freshness and aligned evidence contracts",
                          "P2: Measure duplicate computations before refactoring"],
            "roadmap":"docs/v100-v102-review-roadmap.md",
            "model_effect":0,"warning":"File and report presence is not model validation. Missing evidence is unknown. No line-by-line security audit."}

def publish(root,public,now):
    d=build(root,public,now)
    write_json(Path(public)/"v100/latest.json",d)
    return d

if __name__=="__main__":
    publish(Path("."),Path(".site/data"),datetime.now(timezone.utc))
