#!/usr/bin/env python3
"""Efteranalys av omgångar med frysta förhandsodds: marknad mot folkstreck.

Läser data/analysis/<n>.json (fryst före spelstopp) och data/results/<n>.json.
Endast utforskande. Inga vikter ändras.
"""
import argparse, json, math, random
from pathlib import Path

SIGNS = "1X2"


def rows(data, draws):
    out = []
    for n in draws:
        a = json.loads((Path(data) / "analysis" / f"{n}.json").read_text(encoding="utf-8"))
        r = json.loads((Path(data) / "results" / f"{n}.json").read_text(encoding="utf-8"))
        if not a["observed_at_utc"] < a["reg_close_time"]:
            raise ValueError(f"{n}: analysen är inte fryst före spelstopp")
        if len(r["outcome"]) != 13 or len(a["matches"]) != 13:
            raise ValueError(f"{n}: ofullständig omgång")
        for m, o in zip(a["matches"], r["outcome"]):
            total = sum(m["streck"])
            out.append({"draw": n, "number": m["number"], "p": m["p"],
                        "crowd": [s / total for s in m["streck"]], "y": SIGNS.index(o)})
    return out


def brier(p, y):
    return sum((v - (i == y)) ** 2 for i, v in enumerate(p))


def logloss(p, y):
    return -math.log(max(p[y], 1e-12))


def interval(diffs, seed=1, reps=10000):
    rng = random.Random(seed)
    n = len(diffs)
    means = sorted(sum(rng.choices(diffs, k=n)) / n for _ in range(reps))
    return means[int(.025 * reps)], means[int(.975 * reps)]


def summarise(rs):
    fav = [max(range(3), key=lambda i: m["p"][i]) for m in rs]
    pairs = list(zip(rs, fav))

    def group(cond):
        sel = [(m, f) for m, f in pairs if cond(m, f)]
        return {"n": len(sel), "won": sum(m["y"] == f for m, f in sel),
                "expected": round(sum(m["p"][f] for m, f in sel), 2)}

    diff = [brier(m["crowd"], m["y"]) - brier(m["p"], m["y"]) for m in rs]
    lo, hi = interval(diff)
    return {
        "matches": len(rs),
        "favourites": group(lambda m, f: True),
        "overbet_10pp": group(lambda m, f: m["crowd"][f] - m["p"][f] >= .10),
        "not_overbet_10pp": group(lambda m, f: m["crowd"][f] - m["p"][f] < .10),
        "under_50": group(lambda m, f: m["p"][f] < .5),
        "draws": {"observed": sum(m["y"] == 1 for m in rs),
                  "expected": round(sum(m["p"][1] for m in rs), 2)},
        "market": {"brier": round(sum(brier(m["p"], m["y"]) for m in rs) / len(rs), 4),
                   "log_loss": round(sum(logloss(m["p"], m["y"]) for m in rs) / len(rs), 4)},
        "crowd": {"brier": round(sum(brier(m["crowd"], m["y"]) for m in rs) / len(rs), 4),
                  "log_loss": round(sum(logloss(m["crowd"], m["y"]) for m in rs) / len(rs), 4)},
        "crowd_minus_market_brier": {"mean": round(sum(diff) / len(diff), 4),
                                     "ci95": [round(lo, 4), round(hi, 4)]},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--draws", type=int, nargs="+", default=[4979, 4980, 4981, 4982, 4983])
    a = ap.parse_args()
    rs = rows(a.data, a.draws)
    out = {"all": summarise(rs)}
    out["per_draw"] = {n: summarise([m for m in rs if m["draw"] == n]) for n in a.draws}
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
