"""V85–V87: inventory of the built public site, evidence and audit backlog.
Presence of a report is not validation of its model or source rights."""
from pathlib import Path
from scripts.v35_quality import read
from scripts.collect import write_json

GROUPS={
 "drift_och_kvalitet":(35,36,38,41,73,74,75,82,83,84),
 "historisk_evidens":(40,42,43,45,64,65,66,67,68,69,70,71,72),
 "kallor_och_lagprofiler":(46,47,48,52,53,54,55,56,57,58,59,60,80,81),
 "frysta_experiment":(44,51,63)
}

def build(public,now):
    public=Path(public)
    reports=[]
    for group,versions in GROUPS.items():
        for v in versions:
            f=public/f"v{v}"/"latest.json"
            d=read(f)
            reports.append({"version":v,"group":group,"present":bool(d.get("schema")),
                            "schema":d.get("schema"),"bytes":f.stat().st_size if f.is_file() else 0})
    inventory=read(public/"v43"/"latest.json")
    reg=read(public/"v66"/"latest.json");models=reg.get("models",[])
    source=read(public/"v52"/"latest.json")
    cup=read(public/"v53"/"latest.json")
    quality=read(public/"v35"/"latest.json")
    archive=read(public/"v73"/"latest.json")
    h=read(public/"v82"/"latest.json")
    prospect=[m for m in models if m.get("mode")=="prospective"]
    evidence={"historical_outcome_draws":inventory.get("history_draws"),
              "locked_odds_draws":inventory.get("counts",{}).get("locked_odds_streck"),
              "verified_settled_draws":inventory.get("counts",{}).get("verified_settlement"),
              "prospective_variants":len(prospect),"variants_with_test_matches":sum(bool(m.get("matches")) for m in prospect),
              "variants_with_adjusted_matches":sum(bool(m.get("adjusted_matches")) for m in prospect)}
    sources=[
        {"source":"Svenska Spel","role":"official market observations/results","limitation":"Observation schedule is not continuous"},
        {"source":"OpenFootball","role":"CC0 league history and schedule","limitation":"May lag actual fixture dates/results"},
        {"source":"OpenLigaDB","role":"ODbL result alternative and cup discovery","limitation":"Cup completeness not established"},
        {"source":"Sean Elvidge","role":"CC BY declared result compilation","limitation":"Upstream independence and third-party rights not established"},
        {"source":"XG Mind","role":"CC BY declared research xG","limitation":"Model provenance and upstream rights not independently verified"},
        {"source":"TipsAudit","role":"CC BY declared historical selected odds","limitation":"Not timed coupon observations"},
        {"source":"API-Football / ForecastRecord","role":"Optional licensed player/expert inputs","limitation":"Publication gates retained; configured key is not permission"}
    ]
    findings=[
        {"id":"P0-archive","priority":"P0","state":"awaiting_real_round","detail":"Verify actual new preclose archive and remote receipts for all three families; no backfill."},
        {"id":"P0-collection","priority":"P0","state":"measure","detail":"Investigate scheduled workflow and provider availability against actual observed gaps; cron does not prove execution."},
        {"id":"P1-source-clock","priority":"P1","state":"open","detail":"Some legacy source caches timestamp request start rather than completion. Audit fetch completion and archive provenance before interpreting prospective availability."},
        {"id":"P1-rights","priority":"P1","state":"open","detail":"Review public repository source rights and attribution separately from Pages allowlist. Do not enable restricted sources without approval."},
        {"id":"P1-coverage","priority":"P1","state":"open","detail":"Complete xG and cup/player coverage only where sources and permissions qualify. Missing data remains unknown."},
        {"id":"P2-cohort","priority":"P2","state":"open","detail":"Compare prospective variants on identical snapshots and actually adjusted subsets; avoid claiming improvement from baseline-only rows."},
        {"id":"P2-duplicate","priority":"P2","state":"implemented","detail":"Share one current research reconciliation across V51/V52/V57/V58/V63/V64 in one publish build; keep freeze cutoff computations separate."},
        {"id":"P2-ui","priority":"P2","state":"implemented","detail":"Explicit title grid areas; regression checks width, row count and status placement in Chromium and WebKit."}
    ]
    return {"schema":"v85-v87-project-audit-v1","generated_at":now.isoformat(),"model_effect":0,
            "reports":reports,"report_groups":len(GROUPS),"present_reports":sum(x["present"] for x in reports),
            "listed_reports":len(reports),"evidence":evidence,"models":models,"sources":sources,
            "league_coverage":[{k:x.get(k) for k in ("league","due","known_results","crosschecked_xg","conflicts")} for x in source.get("leagues",[])],
            "cup_coverage":cup.get("coverage",{}),"quality_checks":[{"name":x.get("name"),"state":x.get("state")} for x in quality.get("rows",[])],
            "archive_state":{k:x.get("state") for k,x in archive.get("families",{}).items()},
            "observations":{"draw":h.get("draw_number"),"count":h.get("observations"),"largest_gap_hours":h.get("largest_gap_hours")},
            "findings":findings,"warning":"Inventory of selected current report families, not a line-by-line security audit. No automatic changes to models or source permissions."}

def publish(public,now):
    p=Path(public);d=build(p,now);write_json(p/"v85"/"latest.json",d);return d
