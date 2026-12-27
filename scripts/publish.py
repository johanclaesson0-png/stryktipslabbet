#!/usr/bin/env python3
"""Generate a minimal public GitHub Pages site from validated, time-stamped data.

The Pages artifact excludes raw API responses, Python sources, private exports,
test fixtures, and internal snapshots. This script never invents live data.
"""
from datetime import datetime, timezone
from pathlib import Path
import csv
import json
import math
import shutil
import os

LIVE = "stryktipslabbet-live-snapshot-v7"
RESULT = "stryktipslabbet-result-v7"


def instant(value):
    v = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if v.tzinfo is None:
        raise ValueError("Tidszon saknas")
    return v.astimezone(timezone.utc)


def valid_snapshot(d, now):
    if not isinstance(d, dict) or d.get("schema") != LIVE:
        return False
    try:
        ts, close = instant(d["observed_at_utc"]), instant(d["reg_close_time"])
        if ts >= close or ts > now:
            return False
        n = d["draw_number"]
        if type(n) is not int or n <= 0:
            return False
        ms = d["matches"]
        if len(ms) != 13 or sorted(m["number"] for m in ms) != list(range(1, 14)):
            return False
        for m in ms:
            if not all(isinstance(m.get(k), str) and m[k].strip() for k in ("home", "away")):
                return False
            for typ in ("odds", "streck"):
                v = m.get(typ)
                if not isinstance(v, list) or len(v) != 3:
                    return False
                if not all(type(x) in (int, float) and math.isfinite(x) for x in v):
                    return False
                if typ == "odds" and not all(1 < x < 10000 for x in v):
                    return False
                if typ == "streck" and (not all(0 <= x <= 100 for x in v) or not 98.9 <= sum(v) <= 101.1):
                    return False
        return True
    except (KeyError, ValueError, TypeError, OverflowError):
        return False


def valid_result(d, closes, now):
    if not isinstance(d, dict) or d.get("schema") != RESULT:
        return False
    try:
        n, when = d["draw_number"], instant(d["observed_at_utc"])
        if type(n) is not int or n not in closes or when < closes[n] or when > now:
            return False
        out = d["outcome"]
        if len(out) != 13 or any(c not in "1X2" for c in out):
            return False
        p = d["payouts"]
        return all(type(p.get(str(i))) in (int, float) and math.isfinite(p[str(i)])
                   and 0 <= p[str(i)] < 1e10 for i in (10, 11, 12, 13))
    except (KeyError, ValueError, TypeError, OverflowError):
        return False


def main(test_now=None):
    root = Path(".")
    dest = Path(".site")
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "data").mkdir(parents=True)
    shutil.copy2(root / "index.html", dest / "index.html")
    # Isolated V173 device test: static code only, never provider data or credentials.
    if (root/"privat-test.html").is_file():
        shutil.copy2(root/"privat-test.html",dest/"privat-test.html")
    shutil.copy2(root / "matcher.html", dest / "matcher.html")
    shutil.copy2(root / "laboratorium.html", dest / "laboratorium.html")
    shutil.copy2(root / "status.html", dest / "status.html")
    shutil.copy2(root / "veckans-analys.html", dest / "veckans-analys.html")
    shutil.copy2(root / "fordjupning.html", dest / "fordjupning.html")
    shutil.copy2(root / "spela-sjalv.html", dest / "spela-sjalv.html")
    shutil.copy2(root / "spikvakt.html", dest / "spikvakt.html")
    shutil.copy2(root / "datadjup.html", dest / "datadjup.html")
    shutil.copy2(root / "marknad-och-form.html", dest / "marknad-och-form.html")
    shutil.copy2(root / "spelvarde-och-spelformer.html", dest / "spelvarde-och-spelformer.html")
    shutil.copy2(root / "spelarpaverkan.html", dest / "spelarpaverkan.html")
    shutil.copy2(root / "manuell-spelarkoll.html", dest / "manuell-spelarkoll.html")
    shutil.copy2(root / "historiskt-api.html", dest / "historiskt-api.html")
    shutil.copy2(root / "v19-beslutsstudio.html", dest / "v19-beslutsstudio.html")
    shutil.copy2(root / "v20-pottanalys.html", dest / "v20-pottanalys.html")
    shutil.copy2(root / "v21-verklig-pott.html", dest / "v21-verklig-pott.html")
    shutil.copy2(root / "v22-radoptimering.html", dest / "v22-radoptimering.html")
    shutil.copy2(root / "v23-matchanalys.html", dest / "v23-matchanalys.html")
    shutil.copy2(root / "v24-expertbarometer.html", dest / "v24-expertbarometer.html")

    if (root/"v28-experiment.html").is_file():
        shutil.copy2(root/"v28-experiment.html",dest/"v28-experiment.html")

    shutil.copy2(root/"infor-spelstopp.html",dest/"infor-spelstopp.html")
    shutil.copy2(root/"truppkoll.html",dest/"truppkoll.html")
    shutil.copy2(root/"skrallsystem.html",dest/"skrallsystem.html")

    # Only validated aggregate market-audit counters go into public Pages.
    # Never copy feed records, raw player responses, or unreviewed credentials.
    audited = root / "data" / "market_audit" / "latest.json"
    if audited.exists():
        try:
            src = json.loads(audited.read_text(encoding="utf-8"))
            counters = ("frozen_market_draws", "with_official_settlement",
                        "with_verifiable_preclose_player_feed",
                        "evaluated_draws", "evaluated_matches")
            if (src.get("schema") == "stryktipslabbet-verified-market-player-audit-v18"
                and all(type(src.get(key)) is int and src[key]>=0 for key in counters)):
                allowed = ("schema", "generated_at_utc", "status") + counters + (
                    "brier_market", "brier_player", "logloss_market", "logloss_player")
                public = {key:src.get(key) for key in allowed}
                destination = dest / "data" / "market_audit"
                destination.mkdir(parents=True, exist_ok=True)
                (destination / "latest.json").write_text(
                    json.dumps(public, ensure_ascii=False, indent=2), encoding="utf-8")
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pass

    # Version 19: publish only source-validated Svenska Spel-derived decision
    # comparisons and aggregate evaluation outcomes. Never publish any raw
    # API-Football injuries/players, even if a local file contains them.
    from scripts.v19_decision import original_ok as valid_v19_origin
    evidence_path = root/"data"/"v19"/"evidence.json"
    try:
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        if (evidence.get("schema") == "stryktipslabbet-evidence-gate-v19"
            and isinstance(evidence.get("factors"), list)):
            safe_keys=("factor","label","status","eligible_for_review",
                       "matched_draws","matched_matches","baseline_brier",
                       "factor_brier","baseline_logloss","factor_logloss",
                       "baseline_top1","factor_top1","brier_gain_ci95",
                       "system_rounds","system_deltas")
            safe_factors=[{k:r.get(k) for k in safe_keys}
                          for r in evidence["factors"]
                          if isinstance(r,dict) and r.get("factor") in ("form","value")]
            safe_factors.append({
                "factor":"player","label":"Spelarfrånvaro utöver odds",
                "status":"Ej publicerad – källrättigheter och förhandstester krävs",
                "eligible_for_review":False,"matched_draws":0,
                "matched_matches":0})
            public_evidence={
                "schema":"stryktipslabbet-evidence-gate-v19",
                "generated_at_utc":evidence["generated_at_utc"],
                "coverage":evidence.get("coverage",{}),
                "factors":safe_factors,
                "policy":evidence.get("policy",{}),
                "no_automatic_activation":True}
            target=dest/"data"/"v19"
            target.mkdir(parents=True,exist_ok=True)
            (target/"evidence.json").write_text(
                json.dumps(public_evidence,ensure_ascii=False,indent=2),encoding="utf-8")
    except (KeyError,TypeError,ValueError,OSError,json.JSONDecodeError):
        pass

    decision_path=root/"data"/"v19"/"decision.json"
    try:
        decision=json.loads(decision_path.read_text(encoding="utf-8"))
        if decision.get("schema")=="stryktipslabbet-decision-studio-v19":
            close=instant(decision["reg_close_time"])
            observed=instant(decision["observed_at_utc"])
            now_v19=datetime.now(timezone.utc)
            if observed<=instant(decision["created_at_utc"])<=now_v19<close:
                draw=decision["draw_number"]
                base=json.loads((root/"data"/"analysis"/f"{draw}.json").read_text(encoding="utf-8"))
                source=None
                for p in (root/"data"/"snapshots"/str(draw)).glob("*.json"):
                    candidate=json.loads(p.read_text(encoding="utf-8"))
                    if (candidate.get("observed_at_utc")==observed.isoformat()
                        and candidate.get("sha256")==decision.get("source_snapshot_sha256")):
                        source=candidate
                        break
                if source is not None and valid_v19_origin(source,base,now_v19):
                    # No player feed or player-derived proposals are part of
                    # this output. Match fields come from matched market data.
                    if (len(decision.get("matches",[]))==13 and
                        all(m["number"]==b["number"] and
                            m["home"]==b["home"] and m["away"]==b["away"]
                            for m,b in zip(decision["matches"],base["matches"]))):
                        keep=("schema","draw_number","observed_at_utc",
                              "reg_close_time","created_at_utc","status",
                              "models_available","factor_evidence","matches",
                              "systems","review_order","warnings")
                        public={k:decision.get(k) for k in keep}
                        folder=dest/"data"/"v19"
                        folder.mkdir(parents=True,exist_ok=True)
                        (folder/"decision.json").write_text(
                            json.dumps(public,ensure_ascii=False,indent=2),encoding="utf-8")
    except (KeyError,TypeError,ValueError,OSError,OverflowError,json.JSONDecodeError):
        pass

    # V20: public provider-free hypothetical payout scenarios only while a
    # verified pre-close market snapshot remains open. Never show 'live'
    # turnover based on guessed values or export simulated individual rows.
    try:
        from scripts.v20_payout_simulator import (
            SCHEMA as V20_SCHEMA, TURNOVERS as V20_TURNOVERS,
            CROWD_MULTIPLIERS as V20_CROWD_MULTIPLIERS,
        )
        sim_path=root/"data"/"v20"/"simulator.json"
        sim=json.loads(sim_path.read_text(encoding="utf-8"))
        check_now=datetime.now(timezone.utc)
        if sim.get("schema")==V20_SCHEMA and sim.get("scenarios"):
            draw=sim["draw_number"]
            observed=instant(sim["observed_at_utc"])
            close=instant(sim["reg_close_time"])
            created=instant(sim["generated_at_utc"])
            if (type(draw) is int and observed<=created<=check_now<close
                and sim.get("assumptions",{}).get("turnover")=="ILLUSTRATIVE; not actual draw turnover"
                and sim.get("assumptions",{}).get("guarantee_and_jackpot","").startswith("EXCLUDED")
                and set((r["assumed_turnover_kr"],r["crowd_winner_multiplier"])
                        for r in sim["scenarios"]) ==
                    {(t,m) for t in V20_TURNOVERS for m in V20_CROWD_MULTIPLIERS}):
                base=json.loads((root/"data"/"analysis"/f"{draw}.json").read_text(encoding="utf-8"))
                raw=None
                for source_path in (root/"data"/"snapshots"/str(draw)).glob("*.json"):
                    candidate=json.loads(source_path.read_text(encoding="utf-8"))
                    if (candidate.get("observed_at_utc")==sim["observed_at_utc"]
                        and candidate.get("sha256")==sim["source_snapshot_sha256"]):
                        raw=candidate;break
                if raw is not None and valid_v19_origin(raw,base,check_now):
                    solo=json.loads((root/"data"/"personal"/f"{draw}.json").read_text(encoding="utf-8"))
                    from scripts.solo import validate as v20_valid_solo
                    if (v20_valid_solo(solo,base)
                        and all(len(s["budgets"])==2 and
                            {b["budget"] for b in s["budgets"]}=={100,1800} and
                            all(b["exact_cost"]==
                                (solo["systems"][0]["cost"] if b["budget"]==100
                                 else base["systems"][0]["cost"])
                                and len(b["strategies"])==5
                                and all(math.prod(len(x) for x in strategy["choices"])
                                        ==b["exact_cost"] for strategy in b["strategies"])
                                for b in s["budgets"])
                            for s in sim["scenarios"])):
                        allowed=("schema","draw_number","observed_at_utc",
                                 "reg_close_time","generated_at_utc","draw_status",
                                 "observed_turnover_so_far_kr","sales_observed_at_utc",
                                 "simulation_draws","assumptions","scenarios",
                                 "upsets","warnings")
                        public={k:sim.get(k) for k in allowed}
                        target=dest/"data"/"v20"
                        target.mkdir(parents=True,exist_ok=True)
                        (target/"simulator.json").write_text(
                            json.dumps(public,ensure_ascii=False,indent=2),
                            encoding="utf-8")
    except (KeyError,ValueError,TypeError,OSError,OverflowError,json.JSONDecodeError):
        pass

    # V21: publish public, AFTER-CLOSE official aggregate settlements. Do not
    # mix with a reconstructed preclose market snapshot or expose raw responses.
    try:
        from scripts.v21_calibration import SCHEMA as V21_SCHEMA
        source=root/"data"/"v21"/"calibration.json"
        doc=json.loads(source.read_text(encoding="utf-8"))
        past=doc["historical_actuals"]
        future=doc["prospective_model_check"]
        recent=doc["recent_verified_draws"]
        count=past["draws_with_official_turnover_winners"]
        if (doc.get("schema")==V21_SCHEMA
            and type(count) is int and 0<=count<=10000
            and type(future.get("prospective_draws_with_preclose_streck_and_official_winners")) is int
            and isinstance(recent,list) and len(recent)<=6
            and all(type(x.get("turnover_kr")) is int and
                    100000<=x["turnover_kr"]<=500000000 and
                    isinstance(x.get("source_url"),str) and
                    x["source_url"].startswith(
                     "https://api.spela.svenskaspel.se/draw/1/stryktipset/draws/")
                    for x in recent)):
            safe_future={
                "prospective_draws_with_preclose_streck_and_official_winners":
                    future["prospective_draws_with_preclose_streck_and_official_winners"],
                "correctly_frozen_v20_strategy_draws":
                    future["correctly_frozen_v20_strategy_draws"],
                "class_error":future["class_error"],
            }
            clean={"schema":V21_SCHEMA,
                   "generated_at_utc":doc["generated_at_utc"],
                   "historical_actuals":past,
                   "prospective_model_check":safe_future,
                   "recent_verified_draws":recent,
                   "status":doc["status"],"warnings":doc["warnings"]}
            target=dest/"data"/"v21"
            target.mkdir(parents=True,exist_ok=True)
            (target/"calibration.json").write_text(
                json.dumps(clean,ensure_ascii=False,indent=2),encoding="utf-8")
    except (OSError,ValueError,TypeError,KeyError,OverflowError,json.JSONDecodeError):
        pass

    now = test_now if test_now is not None else datetime.now(timezone.utc)
    status = {
        "schema": "stryktipslabbet-public-status-v8",
        "generated_at_utc": now.isoformat(),
        "snapshot_available": False,
        "snapshot_usable_now": False,
        "latest_observed_at_utc": None,
        "latest_draw_number": None,
        "reg_close_time": None,
        "results_published": 0,
        "note": "Inga garanterade liveuppgifter; kontrollera tidsstämplarna."
    }

    latest = root / "data" / "latest.json"
    if latest.exists():
        try:
            snap = json.loads(latest.read_text(encoding="utf-8"))
            if valid_snapshot(snap, now):
                shutil.copy2(latest, dest / "data" / "latest.json")
                status.update({
                    "snapshot_available": True,
                    "latest_observed_at_utc": snap["observed_at_utc"],
                    "latest_draw_number": snap["draw_number"],
                    "reg_close_time": snap["reg_close_time"],
                    "snapshot_usable_now": instant(snap["reg_close_time"]) > now
                })
        except (OSError, json.JSONDecodeError):
            pass

    closes = {}
    source_snapshots = {}
    for p in (root / "data" / "snapshots").glob("*/*.json"):
        try:
            snap = json.loads(p.read_text(encoding="utf-8"))
            if valid_snapshot(snap, now):
                closes[snap["draw_number"]] = instant(snap["reg_close_time"])
                prior = source_snapshots.get(snap["draw_number"])
                if prior is None or instant(snap["observed_at_utc"]) > instant(prior["observed_at_utc"]):
                    source_snapshots[snap["draw_number"]] = snap
        except (OSError, json.JSONDecodeError):
            pass
    good = []
    for p in (root / "data" / "results").glob("*.json"):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if valid_result(data, closes, now):
                good.append((data["draw_number"], p))
        except (OSError, json.JSONDecodeError):
            pass
    for n, p in sorted(good)[-30:]:
        folder = dest / "data" / "results"
        folder.mkdir(exist_ok=True)
        shutil.copy2(p, folder / (str(n) + ".json"))
    status["results_published"] = min(len(good), 30)

    # Publicera bara analyser som bevisligen byggts från exakt de arkiverade
    # uppgifterna före spelstopp. Tillåt inte importerade efterhandsodds.
    def approved_analysis(a):
        try:
            if not isinstance(a, dict) or a.get("schema") != "stryktipslabbet-frozen-analysis-v1":
                return False
            if a.get("model_version") != "market-no-vig-v1" or a.get("budget_limit") != 1800:
                return False
            n = a["draw_number"]
            src = source_snapshots.get(n)
            if not src or a["observed_at_utc"] != src["observed_at_utc"]:
                return False
            if a["reg_close_time"] != src["reg_close_time"] or a.get("source_snapshot_sha256") != src.get("sha256"):
                return False
            if len(a["matches"]) != 13 or len(a["systems"]) != 3:
                return False
            for m, orig in zip(a["matches"], sorted(src["matches"], key=lambda row: row["number"])):
                if (m["number"] != orig["number"] or m["home"] != orig["home"] or m["away"] != orig["away"] or
                    m["odds"] != orig["odds"] or m["streck"] != orig["streck"]):
                    return False
                p = [1.0/x for x in orig["odds"]]
                total = sum(p)
                if len(m["p"]) != 3 or any(abs(m["p"][i] - p[i]/total) > .000001 for i in range(3)):
                    return False
            for system in a["systems"]:
                c = system["choices"]
                if len(c) != 13 or any(not isinstance(s, str) or not s or
                                       "".join(t for t in "1X2" if t in s) != s for s in c):
                    return False
                if system["cost"] != math.prod(len(s) for s in c) or not 1 <= system["cost"] <= 1800:
                    return False
                if not 0 < system["p13_estimate"] <= 1:
                    return False
            return True
        except (KeyError, TypeError, ValueError, ZeroDivisionError, OverflowError):
            return False

    report_index = []
    verified_result_draws = {n for n, _ in good}
    for p in (root / "data" / "analysis").glob("*.json"):
        try:
            item = json.loads(p.read_text(encoding="utf-8"))
            if approved_analysis(item):
                report_index.append(item)
        except (OSError, json.JSONDecodeError):
            pass
    report_index.sort(key=lambda a: a["draw_number"], reverse=True)
    for item in report_index[:52]:
        n = item["draw_number"]
        source = root / "data" / "analysis" / (str(n) + ".json")
        destination = dest / "data" / "analysis" / (str(n) + ".json")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    public_rounds = []
    for item in report_index[:52]:
        n = item["draw_number"]
        settlement_file = root / "data" / "settlements" / (str(n) + ".json")
        paid = False
        if n in verified_result_draws and settlement_file.exists():
            try:
                settled = json.loads(settlement_file.read_text(encoding="utf-8"))
                official = json.loads((root / "data" / "results" / (str(n) + ".json")).read_text(encoding="utf-8"))
                if (settled.get("schema") == "stryktipslabbet-settlement-v1" and
                    settled.get("draw_number") == n and
                    settled.get("forecast_observed_at_utc") == item["observed_at_utc"] and
                    settled.get("outcome") == official.get("outcome") and
                    settled.get("payouts") == official.get("payouts") and
                    settled.get("source_snapshot_sha256") == item.get("source_snapshot_sha256") and
                    len(settled.get("systems", [])) == 3):
                    target = dest / "data" / "settlements" / (str(n) + ".json")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(settlement_file, target)
                    paid = True
            except (OSError, ValueError, KeyError, json.JSONDecodeError):
                pass
        public_rounds.append({
            "draw_number": n,
            "observed_at_utc": item["observed_at_utc"],
            "reg_close_time": item["reg_close_time"],
            "settled": paid,
            "current": instant(item["reg_close_time"]) > now,
        })

    # V33: separately labelled current scenarios, using only V31 machine review
    # and the approved latest market snapshot. Never use legacy V24 picks here.
    try:
        from scripts.v33_submission import compare as v33_compare
        from scripts.v25_history import read as v33_read
        if status["snapshot_usable_now"]:
            current=next(x for x in report_index if x["draw_number"]==status["latest_draw_number"] and x["observed_at_utc"]==status["latest_observed_at_utc"])
            doc=v33_read(root/"data"/"v31"/"prospective_review.json")
            from scripts.v35_expert_refresh import select_review
            doc=select_review(root/"data",current,doc)
            out=dest/"data"/"v33"/"latest.json"
            payload=v33_compare(current,doc,now)
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
    except (StopIteration,KeyError,ValueError,TypeError,OSError):
        pass

    # V34 publishes only matched, pre-cutoff manual facts and explicitly
    # permission-approved provider facts. No changes to V33 probabilities.
    try:
        from scripts.v34_team_news import build as v34_build
        from scripts.v25_history import read as v34_read
        if status["snapshot_usable_now"]:
            n=status["latest_draw_number"]
            current=next(x for x in report_index if x["draw_number"]==n and x["observed_at_utc"]==status["latest_observed_at_utc"])
            snap=v34_read(root/"data"/"latest.json")
            manual=v34_read(root/"data"/"v34"/"manual"/f"{n}.json")
            provider=v34_read(root/"data"/"v34"/"provider"/f"{n}.json") if os.getenv("PLAYER_DATA_PUBLICATION_APPROVED")=="1" else None
            payload=v34_build(current,snap,manual,provider,now)
            out=dest/"data"/"v34"/"latest.json"
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
    except (StopIteration,KeyError,ValueError,TypeError,OSError):
        pass

    # 100-kronorssystem publiceras bara när de kan jämföras med en redan
    # godkänd förhandsanalys. Ingen utbetalning gissas eller rekonstrueras.
    base_by_draw = {a["draw_number"]: a for a in report_index}
    for row in public_rounds:
        n = row["draw_number"]
        solo_source = root / "data" / "personal" / (str(n) + ".json")
        solo_valid = False
        solo_settled = False
        try:
            original = base_by_draw[n]
            solo = json.loads(solo_source.read_text(encoding="utf-8"))
            if (solo.get("schema") == "stryktipslabbet-personal-100-v1" and
                solo.get("model_version") == original["model_version"] and
                solo.get("draw_number") == n and
                solo.get("original_observed_at_utc") == original["observed_at_utc"] and
                solo.get("source_snapshot_sha256") == original.get("source_snapshot_sha256") and
                solo.get("reg_close_time") == original["reg_close_time"] and
                solo.get("max_budget") == 100 and
                len(solo["systems"]) == 3):
                solo_valid = True
                for s in solo["systems"]:
                    selections = s["choices"]
                    if (len(selections) != 13 or
                        any(not c or any(x not in "1X2" for x in c) or len(set(c)) != len(c) for c in selections)):
                        solo_valid = False
                        break
                    costs = math.prod(len(c) for c in selections)
                    if costs != s["cost"] or not 1 <= costs <= 100:
                        solo_valid = False
                        break
                    p13 = math.prod(
                        sum(m["p"]["1X2".index(x)] for x in c)
                        for m, c in zip(original["matches"], selections)
                    )
                    if abs(p13 - s["probability_all_13"]) > 0.000001:
                        solo_valid = False
                        break
            if solo_valid:
                path = dest / "data" / "personal" / (str(n) + ".json")
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(solo_source, path)
                if n in verified_result_draws:
                    original_result = json.loads(
                        (root / "data" / "results" / (str(n) + ".json")).read_text(encoding="utf-8"))
                    payout_file = root / "data" / "personal_settlements" / (str(n) + ".json")
                    if payout_file.exists():
                        record = json.loads(payout_file.read_text(encoding="utf-8"))
                        if (record.get("schema") == "stryktipslabbet-personal-settlement-v1" and
                            record.get("draw_number") == n and
                            record.get("source_snapshot_sha256") == original.get("source_snapshot_sha256") and
                            record.get("source_observed_at_utc") == original["observed_at_utc"] and
                            record.get("outcome") == original_result["outcome"] and
                            record.get("payouts") == original_result["payouts"] and
                            len(record.get("systems", [])) == 3):
                            target = dest / "data" / "personal_settlements" / (str(n) + ".json")
                            target.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(payout_file, target)
                            solo_settled = True
        except (OSError, ValueError, TypeError, KeyError, ZeroDivisionError, json.JSONDecodeError):
            pass
        row["personal_available"] = solo_valid
        row["personal_settled"] = solo_settled

    # Enbart offentlig sammanfattning av den kronologiska äldre Elo-modellen.
    # Den nya oddsmodellen får inte ärva det äldre testets resultat.
    path = root / "data" / "2024-2026-elo-100kr-jamforelse.csv"
    if path.exists():
        with path.open("r", encoding="utf-8", newline="") as f:
            history = list(csv.DictReader(f, delimiter=";"))
        if len(history) >= 100:
            budgets = {}
            for budget in (100, 1800):
                suffix = str(budget)
                budgets[suffix] = {
                    "spent": sum(int(r["cost"+suffix]) for r in history),
                    "rounds_with_10_or_more": sum(
                        any(int(r["n"+str(k)+"_"+suffix]) > 0 for k in (10, 11, 12, 13))
                        for r in history
                    ),
                    "rows_13": sum(int(r["n13_"+suffix]) for r in history),
                    "rows_12": sum(int(r["n12_"+suffix]) for r in history),
                    "rows_11": sum(int(r["n11_"+suffix]) for r in history),
                    "rows_10": sum(int(r["n10_"+suffix]) for r in history),
                    "expected_13": round(sum(float(r["p13_"+suffix]) for r in history), 6),
                }
            public_history = {
                "schema": "stryktipslabbet-solo-elo-history-v1",
                "model": "experimentell historisk Elo, inte dagens oddsmodell",
                "n_rounds": len(history),
                "from": history[0]["date"], "to": history[-1]["date"],
                "budgets": budgets,
                "note": "Utdelningar för alla 105 omgångar är inte fullständigt verifierade; tabellen visar träffar, inte avkastning."
            }
            (dest / "data" / "solo-history.json").write_text(
                json.dumps(public_history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    status["personal_100_analyses_published"] = sum(bool(r["personal_available"]) for r in public_rounds)
    status["personal_100_settlements_published"] = sum(bool(r["personal_settled"]) for r in public_rounds)


    # Publicera Spikvakt enbart om den kan byggas om från *samma* tidsfrysta
    # förhandskupong och modellversion. Ingen modell skapas bakåt i tiden.
    from scripts.spikvakt import validate as validate_spikvakt, SETTLED as SPIKVAKT_SETTLED
    from scripts.solo import validate as validate_personal
    guard_count = guard_settled_count = 0
    for row in public_rounds:
        n = row["draw_number"]
        row["guard_available"] = False
        row["guard_settled"] = False
        if not row.get("personal_available"):
            continue
        base_path = root / "data" / "analysis" / (str(n) + ".json")
        solo_path = root / "data" / "personal" / (str(n) + ".json")
        guard_path = root / "data" / "spikvakt" / (str(n) + ".json")
        try:
            base = json.loads(base_path.read_text(encoding="utf-8"))
            solo = json.loads(solo_path.read_text(encoding="utf-8"))
            guard = json.loads(guard_path.read_text(encoding="utf-8"))
            if not validate_personal(solo, base) or not validate_spikvakt(guard, base, solo):
                continue
            target = dest / "data" / "spikvakt" / (str(n) + ".json")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(guard_path, target)
            row["guard_available"] = True
            guard_count += 1
            payout_file = root / "data" / "spikvakt_settlements" / (str(n) + ".json")
            if n in verified_result_draws and payout_file.exists():
                paid = json.loads(payout_file.read_text(encoding="utf-8"))
                official = json.loads(
                    (root / "data" / "results" / (str(n) + ".json")).read_text(encoding="utf-8"))
                if (paid.get("schema") == SPIKVAKT_SETTLED and
                    paid.get("version") == guard["version"] and
                    paid.get("draw_number") == n and
                    paid.get("source_observed_at_utc") == base["observed_at_utc"] and
                    paid.get("report_created_at_utc") == guard["created_at_utc"] and
                    paid.get("source_snapshot_sha256") == base.get("source_snapshot_sha256") and
                    paid.get("result_sha256") == official.get("sha256") and
                    paid.get("result_outcome") == official["outcome"] and
                    len(paid.get("budgets", [])) == 2):
                    dest_result = dest / "data" / "spikvakt_settlements" / (str(n) + ".json")
                    dest_result.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(payout_file, dest_result)
                    row["guard_settled"] = True
                    guard_settled_count += 1
        except (KeyError, ValueError, TypeError, OSError, json.JSONDecodeError):
            continue
    status["spikvakt_analyses_published"] = guard_count
    status["spikvakt_settlements_published"] = guard_settled_count


    # Publicera endast verifierad aggregerad femårshistorik, INTE råa
    # ligakällor eller påstådda historiska förhandsodds.
    hpath = root / "data" / "history" / "summary.json"
    try:
        history = json.loads(hpath.read_text(encoding="utf-8"))
        if (history.get("schema") == "stryktipslabbet-five-years-v1" and
            200 <= history.get("rounds", 0) <= 400 and
            history["matches"] == history["rounds"] * 13 and
            len(history.get("archive", [])) == history["rounds"] and
            sum(history["outcomes"].get(s, 0) for s in "1X2") == history["matches"] and
            all(len(r.get("matches", [])) == 13 and
                len(r.get("outcome", "")) == 13 for r in history["archive"])):
            folder = dest / "data" / "history"
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copy2(hpath, folder / "summary.json")
            status["historical_draws"] = history["rounds"]
            status["historical_matches"] = history["matches"]
            status["historical_verified_payouts"] = history.get("official_payout_draws", 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
        pass

    # Enriched pre-close form only: same recorded source observation as the
    # public 1X2 analysis. Source league cache remains private to the build.
    form_count = 0
    for row in public_rounds:
        n = row["draw_number"]
        row["form_available"] = False
        original = base_by_draw.get(n)
        path = root / "data" / "form" / "features" / (str(n) + ".json")
        if not original or not path.exists():
            continue
        try:
            form = json.loads(path.read_text(encoding="utf-8"))
            created = instant(form["created_at_utc"])
            observed = instant(original["observed_at_utc"])
            if (form.get("schema") != "stryktipslabbet-team-form-v1" or
                form.get("draw_number") != n or
                form.get("source_observed_at_utc") != original["observed_at_utc"] or
                form.get("reg_close_time") != original["reg_close_time"] or
                form.get("source_snapshot_sha256") != original.get("source_snapshot_sha256") or
                not observed <= created < instant(original["reg_close_time"]) or
                form.get("cutoff_date_exclusive") != observed.date().isoformat() or
                len(form.get("matches", [])) != 13):
                continue
            if any((m["number"] != orig["number"] or m["home"] != orig["home"] or
                    m["away"] != orig["away"] or m["market_p"] != orig["p"] or
                    m["streck"] != orig["streck"])
                   for m, orig in zip(form["matches"], original["matches"])):
                continue
            path_out = dest / "data" / "form" / "features" / (str(n) + ".json")
            path_out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, path_out)
            row["form_available"] = True
            form_count += 1
            status["league_files_read"] = max(status.get("league_files_read",0),
                                               form.get("league_files_read",0))
        except (ValueError, TypeError, KeyError, OSError, json.JSONDecodeError):
            pass
    status["enriched_form_rounds"] = form_count


    # Versions 13 and 14: publish only cryptographically linked, reproducible,
    # pre-close observations. Unverified after-the-fact data is never backdated.
    from scripts.market_moves import (history_for as market_history,
                                      validate as validate_moves)
    from scripts.feature_model import (validate as validate_v14,
                                       SETTLEMENT as V14_SETTLEMENT)
    moves_count = model_count = model_settled_count = 0
    evaluated = []
    for row in public_rounds:
        n = row["draw_number"]
        row["moves_available"] = False
        row["v14_available"] = False
        row["v14_settled"] = False
        original = base_by_draw.get(n)
        if original is None:
            continue
        market_source = root / "data" / "market_moves" / (str(n) + ".json")
        if market_source.exists():
            try:
                obj = json.loads(market_source.read_text(encoding="utf-8"))
                history = market_history(root / "data", original, now)
                if len(history) >= 2 and validate_moves(obj, original, history):
                    target = dest / "data" / "market_moves" / (str(n) + ".json")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(market_source, target)
                    row["moves_available"] = True
                    moves_count += 1
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
                pass
        if not row.get("form_available") or not row.get("personal_available"):
            continue
        model_source = root / "data" / "form_model" / (str(n) + ".json")
        try:
            obj = json.loads(model_source.read_text(encoding="utf-8"))
            form = json.loads(
                (root / "data" / "form" / "features" / (str(n) + ".json")).read_text(encoding="utf-8"))
            personal = json.loads(
                (root / "data" / "personal" / (str(n) + ".json")).read_text(encoding="utf-8"))
            if not validate_v14(obj, original, personal, form):
                continue
            target = dest / "data" / "form_model" / (str(n) + ".json")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(model_source, target)
            row["v14_available"] = True
            model_count += 1

            settled_file = root / "data" / "form_model_settlements" / (str(n) + ".json")
            if not row["settled"] or not settled_file.exists() or n not in verified_result_draws:
                continue
            paid = json.loads(settled_file.read_text(encoding="utf-8"))
            official = json.loads(
                (root / "data" / "results" / (str(n) + ".json")).read_text(encoding="utf-8"))
            if (paid.get("schema") != V14_SETTLEMENT or
                paid.get("model_version") != obj["model_version"] or
                paid.get("draw_number") != n or
                paid.get("source_observed_at_utc") != obj["source_observed_at_utc"] or
                paid.get("report_created_at_utc") != obj["created_at_utc"] or
                paid.get("source_snapshot_sha256") != obj.get("source_snapshot_sha256") or
                paid.get("form_sha256") != obj["form_sha256"] or
                paid.get("official_result_sha256") != official.get("sha256") or
                paid.get("outcome") != official["outcome"] or
                paid.get("payouts") != official["payouts"] or
                paid.get("n") != 13 or
                len(paid.get("budgets", [])) != 2):
                continue
            target_result = dest / "data" / "form_model_settlements" / (str(n) + ".json")
            target_result.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(settled_file, target_result)
            row["v14_settled"] = True
            model_settled_count += 1
            evaluated.append(paid)
        except (OSError, ValueError, TypeError, KeyError, ZeroDivisionError, json.JSONDecodeError):
            pass
    status["market_movement_rounds"] = moves_count
    status["experimental_form_rounds"] = model_count
    status["experimental_form_settled_rounds"] = model_settled_count

    # Progress begins ONLY with genuinely prospective, dated experiments.
    # No historical Elo or screenshot results are counted as live v14 proof.
    if evaluated:
        scores = {"market_brier_sum": 0., "form_brier_sum": 0.,
                  "market_log_loss_sum": 0., "form_log_loss_sum": 0.}
        for entry in evaluated:
            for name in scores:
                scores[name] += float(entry["forecast_scores"][name])
        n = sum(entry["n"] for entry in evaluated)
        scoreboard = {
            "schema": "stryktipslabbet-form-model-progress-v1",
            "model_version": "form-overlay-preregistered-2026-11-13-v14",
            "settled_rounds": len(evaluated),
            "match_signs_scored": n,
            "brier_market": round(scores["market_brier_sum"]/n, 6),
            "brier_form": round(scores["form_brier_sum"]/n, 6),
            "log_loss_market": round(scores["market_log_loss_sum"]/n, 6),
            "log_loss_form": round(scores["form_log_loss_sum"]/n, 6),
            "note": "Bara frysta framtidsprognoser; lottade matcher ännu inte exkluderade och få omgångar ger osäker jämförelse.",
        }
        (dest / "data" / "form-model-progress.json").write_text(
            json.dumps(scoreboard, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


    # V15: compare probability mass with simplified crowd popularity, NEVER
    # present a calculated payout when actual pool/field information is missing.
    from scripts.pool_value import validate as validate_pool, SETTLED as POOL_SETTLED
    from scripts.other_games import (
        SCHEMA as OTHER_SCHEMA, CATEGORIES, distribution as other_distribution
    )
    v15_count = v15_settled = v16_count = player_count = 0
    for row in public_rounds:
        n = row["draw_number"]
        row["pool_value_available"] = False
        row["pool_value_settled"] = False
        row["player_report_available"] = False
        base = base_by_draw.get(n)
        if base is None:
            continue
        solo = root / "data" / "personal" / (str(n)+".json")
        source = root / "data" / "pool_value" / (str(n)+".json")
        if row.get("personal_available") and source.exists() and solo.exists():
            try:
                personal = json.loads(solo.read_text(encoding="utf-8"))
                obj = json.loads(source.read_text(encoding="utf-8"))
                if validate_pool(obj, base, personal):
                    target = dest / "data" / "pool_value" / (str(n)+".json")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, target)
                    row["pool_value_available"] = True
                    v15_count += 1
                    settled_source = root / "data" / "pool_value_settlements" / (str(n)+".json")
                    if n in verified_result_draws and settled_source.exists():
                        paid = json.loads(settled_source.read_text(encoding="utf-8"))
                        official = json.loads(
                            (root / "data" / "results" / (str(n)+".json")).read_text(encoding="utf-8"))
                        if (paid.get("schema") == POOL_SETTLED and paid.get("draw_number") == n and
                            paid.get("source_snapshot_sha256") == obj.get("source_snapshot_sha256") and
                            paid.get("report_created_at_utc") == obj["created_at_utc"] and
                            paid.get("official_result_sha256") == official.get("sha256") and
                            paid.get("outcome") == official["outcome"] and
                            paid.get("payouts") == official["payouts"] and
                            len(paid.get("budget_results", [])) == 2):
                            out = dest / "data" / "pool_value_settlements" / (str(n)+".json")
                            out.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(settled_source, out)
                            row["pool_value_settled"] = True
                            v15_settled += 1
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
                pass
        # No injury information is invented: unknown is an explicit status.
        report_path = root / "data" / "player_reports" / "analysis" / (str(n)+".json")
        if report_path.exists():
            try:
                report = json.loads(report_path.read_text(encoding="utf-8"))
                created = instant(report["created_at_utc"])
                observed = instant(base["observed_at_utc"])
                if (report.get("schema") != "stryktipslabbet-player-availability-v1" or
                    report.get("draw_number") != n or
                    report.get("source_observed_at_utc") != base["observed_at_utc"] or
                    report.get("source_snapshot_sha256") != base.get("source_snapshot_sha256") or
                    not observed <= created < instant(base["reg_close_time"]) or
                    len(report.get("matches", [])) != 13):
                    continue
                if any((r["number"] != x["number"] or
                        r["home"]["team"] != x["home"] or
                        r["away"]["team"] != x["away"])
                       for r, x in zip(report["matches"], base["matches"])):
                    continue
                target = dest / "data" / "player_reports" / "analysis" / (str(n)+".json")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(report_path, target)
                row["player_report_available"] = True
                player_count += 1
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
                pass
    status["v15_analyses_published"] = v15_count
    status["v15_settlements_published"] = v15_settled
    status["player_reports_published"] = player_count

    # V16 products stay completely separate from Stryktipset and each other.
    # No guessed prize class or unknown product gets published.
    for game, config in CATEGORIES.items():
        path = root / "data" / "other_games" / game / "latest.json"
        try:
            original = json.loads(path.read_text(encoding="utf-8"))
            n = original["draw_number"]
            a = json.loads((root/"data"/"other_games"/game/"analysis"/(str(n)+".json"))
                           .read_text(encoding="utf-8"))
            when = instant(a["created_at_utc"])
            obs = instant(original["observed_at_utc"])
            if (original.get("schema") != OTHER_SCHEMA or original.get("game") != game or
                len(original.get("matches", [])) != config["matches"] or
                a.get("schema") != "stryktipslabbet-other-game-analysis-v16" or
                a.get("game") != game or a["draw_number"] != n or
                a.get("observed_at_utc") != original["observed_at_utc"] or
                a.get("source_snapshot_sha256") != original["source_snapshot_sha256"] or
                a.get("reg_close_time") != original["reg_close_time"] or
                not obs <= when < instant(original["reg_close_time"]) or
                a["matches"] != original["matches"] or
                original.get("with_valid_odds") != sum(m["p"] is not None for m in original["matches"]) or
                a.get("complete_odds") != all(m["p"] is not None for m in original["matches"]) or
                len(a.get("systems", [])) != ((2 if config["matches"] == 8 else 4)
                                               if a["complete_odds"] else 0)):
                continue
            valid = True
            for s in a["systems"]:
                choices = s["choices"]
                rows = math.prod(len(c) for c in choices)
                p_all = math.prod(sum(m["p"]["1X2".index(x)] for x in c)
                    for m,c in zip(original["matches"],choices))
                if (len(choices) != config["matches"] or
                    any(not c or any(ch not in "1X2" for ch in c) or len(set(c))!=len(c)
                        for c in choices) or
                    rows != s["cost"] or not 1 <= rows <= s["budget_limit"] or
                    abs(p_all - s["estimated_all_correct"]) > 1e-6):
                    valid = False
                    break
            if not valid:
                continue
            target = dest / "data" / "other_games" / game
            target.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target / "latest.json")
            output=target/"analysis"/(str(n)+".json")
            output.parent.mkdir(parents=True,exist_ok=True)
            (output).write_text(json.dumps(a,ensure_ascii=False,indent=2)+"\n",
                                encoding="utf-8")
            v16_count += 1
        except (OSError, KeyError, ValueError, TypeError, ZeroDivisionError,
                OverflowError, json.JSONDecodeError):
            continue
    status["v16_other_games_live"] = v16_count
    # Official future results for separately validated products. Never invent
    # Topptipset 8-right or Europatipset 10–13-right distributions.
    validated_other_results = 0
    for game, config in CATEGORIES.items():
        source = root / "data" / "other_games" / game
        for path in sorted((source / "settlements").glob("*.json"))[-20:]:
            try:
                n = int(path.stem)
                report = json.loads(path.read_text(encoding="utf-8"))
                original = json.loads((source/"analysis"/path.name).read_text(encoding="utf-8"))
                outcome_doc = json.loads((source/"results"/path.name).read_text(encoding="utf-8"))
                if (report.get("schema") != "stryktipslabbet-other-game-settlement-v16" or
                    report.get("game") != game or report.get("draw_number") != n or
                    original.get("schema") != "stryktipslabbet-other-game-analysis-v16" or
                    original.get("game") != game or original.get("draw_number") != n or
                    report.get("source_snapshot_sha256") != original.get("source_snapshot_sha256") or
                    report.get("observed_at_utc") != original.get("observed_at_utc") or
                    report.get("official_result_sha256") != outcome_doc.get("sha256") or
                    report.get("outcome") != outcome_doc.get("outcome") or
                    report.get("payouts") != outcome_doc.get("payouts") or
                    len(report.get("systems", [])) != len(original.get("systems", [])) or
                    len(outcome_doc.get("outcome", "")) != config["matches"] or
                    set(outcome_doc.get("payouts",{})) !=
                        set(str(i) for i in config["outcome_prizes"])):
                    continue
                if not instant(original["created_at_utc"]) < instant(original["reg_close_time"]):
                    continue
                if instant(outcome_doc["observed_at_utc"]) < instant(original["reg_close_time"]):
                    continue
                path_out = dest / "data" / "other_games" / game / "settlements" / path.name
                path_out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, path_out)
                validated_other_results += 1
            except (ValueError, TypeError, KeyError, OSError, json.JSONDecodeError):
                continue
    status["v16_officially_settled"] = validated_other_results


    # Deeper match context, from results strictly older than the odds snapshot.
    # This is NOT fed back into the odds/form models without a future trial.
    from scripts.match_insights import validate as validate_match_insights
    deep_count = 0
    for row in public_rounds:
        n = row["draw_number"]
        row["match_insights_available"] = False
        base = base_by_draw.get(n)
        path = root / "data" / "match_insights" / (str(n) + ".json")
        if base is None or not path.exists():
            continue
        try:
            deep = json.loads(path.read_text(encoding="utf-8"))
            if not validate_match_insights(deep, base):
                continue
            target = dest / "data" / "match_insights" / (str(n) + ".json")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            row["match_insights_available"] = True
            deep_count += 1
        except (KeyError, ValueError, TypeError, OSError, json.JSONDecodeError):
            continue
    status["match_insights_published"] = deep_count

    # Independently reviewed official player news may be checked *after* the
    # last frozen odds snapshot. Publish only as NEWS, never as model input.
    from scripts.player_availability import verify_report
    reviewed_reports = root / "data" / "player_reports" / "verified.json"
    status["current_verified_player_news"] = 0
    try:
        source = json.loads(reviewed_reports.read_text(encoding="utf-8"))
        candidates = source.get("reports", [])
        applicable = source.get("applicable_draw_numbers", [])
        if (source.get("schema") == "stryktipslabbet-reviewed-player-news-v1"
            and isinstance(candidates, list) and isinstance(applicable, list)
            and all(type(n) is int for n in applicable)):
            good_news = [r for r in candidates if verify_report(r, now)]
            active = [n for n in applicable if n in base_by_draw]
            if good_news and active:
                report = {
                    "schema": "stryktipslabbet-reviewed-player-news-public-v1",
                    "reviewed_at_utc": source["reviewed_at_utc"],
                    "applicable_draw_numbers": active,
                    "reports": good_news,
                    "not_model_input": True,
                    "note": "Efterhandskontrollerade officiella truppnyheter. Kan vara nyare än frysta oddsen och påverkar inte modellen."
                }
                target = dest / "data" / "player_reports" / "recent_verified.json"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
                status["current_verified_player_news"] = len(good_news)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        pass

    from scripts.player_impact import build as rebuild_player_impact
    # V17: only publish a strictly checked, pre-close, licence-approved report.
    # The public site never receives the provider key or raw JSON responses.
    status["player_impact_published"] = False
    if os.getenv("PLAYER_DATA_PUBLICATION_APPROVED") == "1":
        for source in sorted((root / "data" / "player_impact").glob("*.json"), reverse=True):
            try:
                report = json.loads(source.read_text(encoding="utf-8"))
                n = report["draw_number"]
                original = base_by_draw.get(n)
                feed_source = root / "data" / "player_feed" / (str(n) + ".json")
                feed = json.loads(feed_source.read_text(encoding="utf-8"))
                if (report.get("schema") != "stryktipslabbet-player-impact-v17"
                    or not original or feed.get("publication_reviewed") is not True
                    or report["source_snapshot_sha256"] != original.get("source_snapshot_sha256")
                    or report["source_observed_at_utc"] != original["observed_at_utc"]
                    or report["reg_close_time"] != original["reg_close_time"]
                    or report["provider_collected_at_utc"] != feed["collected_at_utc"]
                    or len(report["matches"]) != 13):
                    continue
                collected = instant(report["provider_collected_at_utc"])
                made = instant(report["created_at_utc"])
                close = instant(original["reg_close_time"])
                observed = instant(original["observed_at_utc"])
                if not (observed <= made < close and collected <= made < close
                        and 0 <= (made - collected).total_seconds() <= 36*3600):
                    continue
                if any(
                    a["number"] != b["number"] or a["home"] != b["home"]
                    or a["away"] != b["away"] or a["market_p"] != b["p"]
                    for a,b in zip(report["matches"], original["matches"])
                ):
                    continue
                personal_source=root/"data"/"personal"/(str(n)+".json")
                personal=(json.loads(personal_source.read_text(encoding="utf-8"))
                          if personal_source.exists() else None)
                # Reproduce all figures and scenario systems, not just metadata.
                expected=rebuild_player_impact(original,feed,created=made,personal=personal)
                if expected != report:
                    continue
                target = dest / "data" / "player_impact" / "latest.json"
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                status["player_impact_published"] = True
                break
            except (OSError, ValueError, TypeError, KeyError, OverflowError, json.JSONDecodeError):
                continue

    # V22: only current, source-matched, pre-close hypothetical comparisons.
    from scripts.v22_rows import valid_report as valid_v22_report
    try:
        n = status["latest_draw_number"]
        base = base_by_draw[n]
        path = root / "data" / "v22" / (str(n)+".json")
        report = json.loads(path.read_text(encoding="utf-8"))
        if approved_analysis(base) and valid_v22_report(report,base,now):
            target=dest/"data"/"v22"/path.name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(path,target)
    except (KeyError,TypeError,ValueError,OSError,json.JSONDecodeError):
        pass

    # V23: source-linked manual context and hypothetical V22 row payouts.
    from scripts.v23_rows_payout import SCHEMA as V23_SCHEMA, validate_context
    try:
        n=status["latest_draw_number"]
        base=base_by_draw[n]
        if approved_analysis(base) and now<instant(base["reg_close_time"]):
            v22_path=dest/"data"/"v22"/(str(n)+".json")
            v22=json.loads(v22_path.read_text(encoding="utf-8"))
            source=root/"data"/"v23"/(str(n)+".json")
            report=json.loads(source.read_text(encoding="utf-8"))
            if (report["schema"]==V23_SCHEMA and report["hypothetical"] is True
                and report["draw_number"]==n and report["observed_at_utc"]==base["observed_at_utc"]
                and report["reg_close_time"]==base["reg_close_time"]
                and report["source_snapshot_sha256"]==base["source_snapshot_sha256"]
                and report["v22_created_at_utc"]==v22["created_at_utc"]
                and instant(base["observed_at_utc"])<=instant(report["created_at_utc"])<=now
                and len(report["scenarios"])==9
                and [(s["id"],s["cost"]) for s in report["comparisons"]]==[(s["id"],s["cost"]) for s in v22["systems"]]):
                target=dest/"data"/"v23"/source.name
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(source,target)
                cpath=root/"data"/"v23_context"/source.name
                ctx=json.loads(cpath.read_text(encoding="utf-8"))
                if validate_context(ctx,base) and report["context_review_date"]==ctx["review_date"]:
                    target=dest/"data"/"v23_context"/source.name
                    target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(cpath,target)
    except (KeyError,TypeError,ValueError,OSError,json.JSONDecodeError):
        pass

    # V24: publish only attributable validated expert observations.
    from scripts.v24_experts import validate_panel, summarize, settle as v24_settle
    try:
        panel_path=root/"data"/"v24"/"panel.json"
        panel=validate_panel(json.loads(panel_path.read_text(encoding="utf-8")))
        target=dest/"data"/"v24"
        (target/"reports").mkdir(parents=True,exist_ok=True)
        shutil.copy2(panel_path,target/"panel.json")
        reports=[]
        for path in sorted((root/"data"/"v24"/"reports").glob("*.json"),reverse=True):
            try:
                n=int(path.stem)
                base=base_by_draw[n]
                r=json.loads(path.read_text(encoding="utf-8"))
                created=instant(r["created_at_utc"])
                if created>now or not approved_analysis(base):continue
                # Historical and live reports must match the original frozen odds
                # and the exact observation set available at report creation.
                if r["market_observed_at"]!=base["observed_at_utc"]:continue
                doc=json.loads((root/"data"/"v24_inputs"/path.name).read_text(encoding="utf-8"))
                if summarize(base,doc,panel,created)!=r:continue
                shutil.copy2(path,target/"reports"/path.name)
                reports.append({"draw_number":n,"mode":r["mode"]})
                # Separate community aggregate, not additive expert identities.
                from scripts.v28_shadow import community_rows, preview
                from scripts.v25_history import read as v25_read
                community=v25_read(root/"data"/"v24"/"community"/path.name)
                accepted_community=community_rows(community,r,now)
                if accepted_community:
                    out=target/"community"/path.name
                    out.parent.mkdir(parents=True,exist_ok=True)
                    safe={**community,"matches":list(accepted_community.values())}
                    out.write_text(json.dumps(safe,ensure_ascii=False,indent=2),encoding="utf-8")
                if r["mode"]=="prospective":
                    try:
                        form=v25_read(root/"data"/"form_model"/path.name)
                        shadow=preview(r,base,form,community,now)
                        out=dest/"data"/"v28"/path.name
                        out.parent.mkdir(parents=True,exist_ok=True)
                        out.write_text(json.dumps(shadow,ensure_ascii=False,indent=2),encoding="utf-8")
                    except (KeyError,TypeError,ValueError,OSError):
                        pass
                if r["mode"]=="prospective" and n in verified_result_draws:
                    official=json.loads((root/"data"/"results"/path.name).read_text(encoding="utf-8"))
                    scored=v24_settle(r,official)
                    out=target/"settlements"/path.name
                    out.parent.mkdir(parents=True,exist_ok=True)
                    out.write_text(json.dumps(scored,ensure_ascii=False,indent=2),encoding="utf-8")
            except (OSError,KeyError,ValueError,TypeError,OverflowError,json.JSONDecodeError):
                continue
        (target/"index.json").write_text(json.dumps({"reports":reports},ensure_ascii=False,indent=2),encoding="utf-8")
    except (KeyError,TypeError,ValueError,OSError,json.JSONDecodeError):
        pass

    # V25 historical audit is an explicitly retrospective/experimental aggregate.
    try:
        from scripts.v25_history import evaluate as v25_evaluate
        audit=v25_evaluate(root/"data")
        out=dest/"data"/"v25"/"audit.json"
        out.parent.mkdir(parents=True,exist_ok=True)
        out.write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding="utf-8")
    except (KeyError,TypeError,ValueError,OSError):
        pass

    manifest = {
        "schema": "stryktipslabbet-public-analysis-index-v1",
        "generated_at_utc": now.isoformat(),
        "draws": public_rounds,
        "model_version": "market-no-vig-v1",
    }
    (dest / "data" / "analysis-index.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    status["automatic_analyses_published"] = len(public_rounds)
    status["automatic_settlements_published"] = sum(d["settled"] for d in public_rounds)

    (dest / "data" / "status.json").write_text(
        json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # V35 checks only the validated output; no change to forecast inputs.
    from scripts.v35_quality import write as v35_write
    v35_write(dest / "data", now,
              os.getenv("APIFOOTBALL_KEY_CONFIGURED", "").lower() == "true",
              os.getenv("PLAYER_DATA_PUBLICATION_APPROVED") == "1")
    from scripts.v36_v37_quality import publish_quality
    publish_quality(root / "data", dest / "data", now, source_snapshots, verified_result_draws)
    from scripts.v38_v39_review import publish as publish_review
    publish_review(dest / "data", root / "data", now, verified_result_draws)
    from scripts.v40_learning import publish as publish_learning
    publish_learning(root / "data", dest / "data", now, verified_result_draws)
    from scripts.v41_cycle import publish as publish_cycle
    publish_cycle(dest / "data", root / "data", now, verified_result_draws)
    from scripts.v42_validation import publish as publish_validation
    publish_validation(root / "data", dest / "data", now, verified_result_draws)
    from scripts.v43_inventory import publish as publish_inventory
    publish_inventory(root / "data", dest / "data", now, verified_result_draws)
    from scripts.v45_evaluation import publish as publish_prospective
    publish_prospective(root / "data", dest / "data", now, verified_result_draws)
    from scripts.v46_v48_depth import publish as publish_depth
    publish_depth(root / "data", dest / "data", now)
    # V86: one immutable-by-convention research input for this build only.
    from scripts.v49_v51_experiment import prior_rows
    research = prior_rows(root / "data", now)
    from scripts.v49_v51_experiment import publish as publish_combined
    publish_combined(root / "data", dest / "data", now, verified_result_draws, research=research)
    from scripts.v52_v54_profiles import publish as publish_profiles
    publish_profiles(root / "data", dest / "data", now, research=research)
    from scripts.v56_v57_match_review import publish as publish_match_review
    publish_match_review(root / "data", dest / "data", now, research=research)
    from scripts.v58_v60_review import publish as publish_strength
    publish_strength(root / "data", dest / "data", now, research=research)
    from scripts.v61_v63_outcomes import publish as publish_outcomes
    publish_outcomes(root / "data", dest / "data", now, verified_result_draws, research=research)
    from scripts.v64_v66_review import publish as publish_register
    publish_register(root / "data", dest / "data", now, verified_result_draws, research=research)
    from scripts.v67_v69_sensitivity import publish as publish_sensitivity
    publish_sensitivity(root / "data", dest / "data", now, verified_result_draws)
    from scripts.v70_v72_evidence import publish as publish_evidence
    publish_evidence(root / "data", dest / "data", now, verified_result_draws)
    from scripts.v73_v75_readiness import publish as publish_readiness
    publish_readiness(root / "data", dest / "data", now, verified_result_draws)
    from scripts.v80_v81_round import publish as publish_round
    publish_round(root / "data", dest / "data", now)
    from scripts.v82_v84_brief import publish as publish_brief
    publish_brief(root / "data", dest / "data", now)
    from scripts.v85_v87_audit import publish as publish_audit
    publish_audit(dest / "data", now)
    from scripts.v88_v90_audit import publish as publish_data_integrity
    publish_data_integrity(root / "data", dest / "data", now)
    from scripts.v91_actions_evidence import publish as publish_actions_evidence
    publish_actions_evidence(dest / "data", now)
    register = root / "docs" / "v92-source-register.json"
    if register.is_file():
        target = dest / "data" / "v92" / "latest.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(register, target)
    from scripts.v95_v96_coverage import publish as publish_football_coverage
    publish_football_coverage(root / "data", dest / "data", now)
    from scripts.v97_v99_evidence import publish as publish_availability
    publish_availability(root / "data", dest / "data", now)
    from scripts.v100_v102_review import publish as publish_project_review
    publish_project_review(root, dest / "data", now)
    from scripts.v103_archive_receipt import publish as publish_receipt
    publish_receipt(root, dest / "data", now)
    from scripts.v108_v112_operations import publish as publish_operations
    publish_operations(root, dest / "data", now)
    from scripts.v113_v122_quality import publish as publish_source_quality
    publish_source_quality(root / "data", dest / "data", now)
    from scripts.v123_v150_release import publish as publish_release
    publish_release(root, dest / "data", now)
    print("Publika filer:", [str(p.relative_to(dest)) for p in dest.rglob("*") if p.is_file()])


if __name__ == "__main__":
    main()
