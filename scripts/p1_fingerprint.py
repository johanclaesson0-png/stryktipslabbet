#!/usr/bin/env python3
"""Matchfingeravtryck: ett förhandsblad och ett separat facitblad per omgång.

pre  = endast underlag skapat före spelstopp. Byggaren vägrar annat.
post = officiellt utfall, kopplat på match-id. Läses aldrig av pre-byggaren.
Okänt skrivs som null med status, aldrig som noll.
"""
import argparse, hashlib, json
from datetime import datetime
from pathlib import Path

PRE = "stryktipslabbet-fingerprint-pre-v1"
POST = "stryktipslabbet-fingerprint-post-v1"
UNKNOWN_LAYERS = ("xg", "absences", "lineups", "team_value", "new_manager", "rotation")


def when(value):
    t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("Tidszon saknas")
    return t


def optional(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def match_id(draw, number, home, away):
    raw = f"{draw}|{number}|{home}|{away}".casefold()
    return f"{draw}-{number:02d}-{hashlib.sha256(raw.encode()).hexdigest()[:8]}"


def build_pre(data, draw):
    data = Path(data)
    a = json.loads((data / "analysis" / f"{draw}.json").read_text(encoding="utf-8"))
    close = when(a["reg_close_time"])
    if not when(a["observed_at_utc"]) < close:
        raise ValueError("Oddsobservationen är inte före spelstopp")
    layers, status = {}, {}
    for name, path, stamp in (
            ("form", data / "form" / "features" / f"{draw}.json", "created_at_utc"),
            ("moves", data / "market_moves" / f"{draw}.json", "created_at_utc"),
            ("experts", data / "v181" / "coverage" / f"{draw}.json", "checked_at")):
        doc = optional(path)
        if doc is None:
            status[name] = "missing"
        elif not doc.get(stamp) or not when(doc[stamp]) < close:
            status[name] = "rejected_not_before_close"
        else:
            layers[name] = {m["number"]: m for m in doc["matches"]}
            status[name] = "present"
    rows = []
    for m in a["matches"]:
        n = m["number"]
        row = {"match_id": match_id(draw, n, m["home"], m["away"]), "number": n,
               "home": m["home"], "away": m["away"], "odds": m["odds"],
               "streck": m["streck"], "market_p": m["p"], "form": None,
               "moves": None, "experts": None,
               **{key: None for key in UNKNOWN_LAYERS}}
        for name, layer in layers.items():
            other = layer.get(n)
            if other is None:
                continue
            if (other.get("home"), other.get("away")) != (m["home"], m["away"]):
                raise ValueError(f"Matchidentiteten skiljer i lagret {name}, match {n}")
            if name == "form":
                row["form"] = {"coverage": other["coverage"], "home": other.get("home_quality"),
                               "away": other.get("away_quality"), "home_last10": other["home_form"]["last10"],
                               "away_last10": other["away_form"]["last10"]}
            elif name == "moves":
                obs = other["observations"]
                row["moves"] = {"observations": len(obs), "first_at": obs[0]["at_utc"],
                                "delta_p": [round(b - c, 6) for b, c in zip(obs[-1]["p"], obs[0]["p"])]}
            else:
                row["experts"] = {"unique_humans": other["human_experts"]}
        rows.append(row)
    return {"schema": PRE, "draw_number": draw, "observed_at_utc": a["observed_at_utc"],
            "reg_close_time": a["reg_close_time"], "layer_status": status,
            "unavailable_layers": list(UNKNOWN_LAYERS), "matches": rows}


def build_post(data, pre):
    r = json.loads((Path(data) / "results" / f"{pre['draw_number']}.json").read_text(encoding="utf-8"))
    if r["draw_number"] != pre["draw_number"] or len(r["outcome"]) != len(pre["matches"]):
        raise ValueError("Facit hör inte till förhandsbladet")
    if not when(r["observed_at_utc"]) > when(pre["reg_close_time"]):
        raise ValueError("Facit observerat före spelstopp")
    return {"schema": POST, "draw_number": pre["draw_number"], "observed_at_utc": r["observed_at_utc"],
            "matches": [{"match_id": m["match_id"], "outcome": o} for m, o in zip(pre["matches"], r["outcome"])]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="data/research/fingerprint")
    ap.add_argument("draws", type=int, nargs="+")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for draw in a.draws:
        pre = build_pre(a.data, draw)
        docs = [("pre", pre)]
        if (Path(a.data) / "results" / f"{draw}.json").exists():
            docs.append(("post", build_post(a.data, pre)))
        for kind, doc in docs:
            (out / f"{draw}.{kind}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(draw, pre["layer_status"], sum(bool(m["form"] and m["form"]["coverage"] == "båda") for m in pre["matches"]), "form båda")


if __name__ == "__main__":
    main()
