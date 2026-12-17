#!/usr/bin/env python3
"""Kronologiskt test: tillför form, vila, målmiljö eller inbördes möten något
utöver lagstyrka (Elo) i engelska nivå 1-4?

Data: English Football League Data, compiled and maintained by Sean Elvidge,
https://github.com/seanelvidge/England-football-results (CC BY 4.0).
CSV-filen läses lokalt och sparas inte i repositoryt. Endast aggregat skrivs ut.
Inga historiska odds finns: detta testar INTE modellen mot marknaden.
Modellvariablerna bygger enbart på matcher före matchdagen. Träning sker på
tidigare säsonger och test på nästa.
"""
import argparse, csv, json, math
from collections import defaultdict, deque
from datetime import date
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

SIGNS = "1X2"
HOME_ADV, K = 65.0, 18.0


def load(path, first="2000/2001"):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["Season"] >= first and r["Expunged"] == "0"]
    out = [{"date": date.fromisoformat(r["Date"]), "season": r["Season"], "tier": int(r["Tier"]),
            "home": r["HomeTeam"], "away": r["AwayTeam"],
            "hg": int(r["hGoal"]), "ag": int(r["aGoal"])} for r in rows]
    out.sort(key=lambda m: (m["date"], m["home"]))
    return out


def features(matches):
    """Lägg förhandsvariabler på varje match. Samma dags matcher uppdateras
    först när hela dagen har beräknats."""
    rating, hist, venue, h2h = {}, defaultdict(lambda: deque(maxlen=10)), defaultdict(lambda: deque(maxlen=5)), defaultdict(lambda: deque(maxlen=6))
    i = 0
    while i < len(matches):
        j = i
        while j < len(matches) and matches[j]["date"] == matches[i]["date"]:
            j += 1
        for m in matches[i:j]:
            h, a = m["home"], m["away"]
            for t in (h, a):
                rating.setdefault(t, 1500.0 - 100 * (m["tier"] - 1))
            d = (rating[h] + HOME_ADV - rating[a]) / 400
            hh, ah, hv, av = hist[h], hist[a], venue[(h, "h")], venue[(a, "a")]

            def ppg(q, n):
                q = list(q)[-n:]
                return sum(x[1] for x in q) / len(q) if q else 1.35

            def rest(q):
                return min((m["date"] - q[-1][0]).days, 14) if q else 7

            goals = [x[2] for x in hh] + [x[2] for x in ah]
            draws = [x[1] == 1 for x in hh] + [x[1] == 1 for x in ah]
            meet = h2h[frozenset((h, a))]
            m["f"] = {
                "elo": [d, abs(d), d * d, float(m["tier"] == 2), float(m["tier"] == 3), float(m["tier"] == 4)],
                "form": [ppg(hh, 5) - ppg(ah, 5), ppg(hh, 10) - ppg(ah, 10)],
                "venue": [ppg(hv, 5) - ppg(av, 5)],
                "rest": [(rest(hh) - rest(ah)) / 7],
                "goals": [(sum(goals) / len(goals) if goals else 2.6) - 2.6,
                          (sum(draws) / len(draws) if draws else .26) - .26],
                "h2h": [sum((w == h) - (w == a) for w in meet) / 6],
            }
            m["rating_diff"] = d
            m["y"] = 0 if m["hg"] > m["ag"] else 1 if m["hg"] == m["ag"] else 2
        for m in matches[i:j]:
            h, a = m["home"], m["away"]
            exp = 1 / (1 + 10 ** (-m["rating_diff"]))
            score = (1, .5, 0)[m["y"]]
            step = K * math.sqrt(max(1, abs(m["hg"] - m["ag"]))) * (score - exp)
            rating[h] += step
            rating[a] -= step
            total = m["hg"] + m["ag"]
            hp, ap = (3, 0) if m["y"] == 0 else (1, 1) if m["y"] == 1 else (0, 3)
            for t, pts in ((h, hp), (a, ap)):
                hist[t].append((m["date"], pts, total))
            venue[(h, "h")].append((m["date"], hp, total))
            venue[(a, "a")].append((m["date"], ap, total))
            h2h[frozenset((h, a))].append(h if m["y"] == 0 else a if m["y"] == 2 else None)
        i = j
    return matches


def design(ms, groups):
    return np.array([[1.0] + [v for g in groups for v in m["f"][g]] for m in ms])


def fit(x, y, l2=1.0):
    n, k = x.shape
    onehot = np.eye(3)[y]

    def loss(w):
        w = w.reshape(k, 3)
        z = x @ w
        z -= z.max(1, keepdims=True)
        logp = z - np.log(np.exp(z).sum(1, keepdims=True))
        grad = x.T @ (np.exp(logp) - onehot) + l2 * w
        return -(onehot * logp).sum() + .5 * l2 * (w * w).sum(), grad.ravel()

    return minimize(loss, np.zeros(k * 3), jac=True, method="L-BFGS-B",
                    options={"maxiter": 500}).x.reshape(k, 3)


def predict(x, w):
    z = x @ w
    z -= z.max(1, keepdims=True)
    p = np.exp(z)
    return p / p.sum(1, keepdims=True)


def clustered_ci(diff, clusters, reps=2000, seed=1):
    """Bootstrap över matchveckor, så att samma helg hålls ihop."""
    ids = {c: i for i, c in enumerate(sorted(set(clusters)))}
    s, n = np.zeros(len(ids)), np.zeros(len(ids))
    for d, c in zip(diff, clusters):
        s[ids[c]] += d
        n[ids[c]] += 1
    pick = np.random.default_rng(seed).integers(0, len(ids), (reps, len(ids)))
    means = s[pick].sum(1) / n[pick].sum(1)
    return [float(np.quantile(means, .025)), float(np.quantile(means, .975))]


MODELS = {
    "elo": ["elo"], "elo+form": ["elo", "form"], "elo+hemma_borta": ["elo", "venue"],
    "elo+vila": ["elo", "rest"], "elo+målmiljö": ["elo", "goals"], "elo+inbördes": ["elo", "h2h"],
    "elo+allt": ["elo", "form", "venue", "rest", "goals", "h2h"],
}


def backtest(matches, first_test="2015/2016"):
    seasons = sorted({m["season"] for m in matches})
    tests = [s for s in seasons if s >= first_test]
    preds = {name: [] for name in [*MODELS, "basfrekvens"]}
    test_rows = []
    for season in tests:
        train = [m for m in matches if "2002/2003" <= m["season"] < season]
        test = [m for m in matches if m["season"] == season]
        y = np.array([m["y"] for m in train])
        for name, groups in MODELS.items():
            preds[name].extend(predict(design(test, groups), fit(design(train, groups), y)))
        base = {t: np.bincount([m["y"] for m in train if m["tier"] == t], minlength=3) for t in (1, 2, 3, 4)}
        preds["basfrekvens"].extend(base[m["tier"]] / base[m["tier"]].sum() for m in test)
        test_rows.extend(test)
    return test_rows, {k: np.array(v) for k, v in preds.items()}


def report(matches):
    rows, preds = backtest(matches)
    y = np.array([m["y"] for m in rows])
    onehot = np.eye(3)[y]
    weeks = [tuple(m["date"].isocalendar())[:2] for m in rows]
    br = {k: ((p - onehot) ** 2).sum(1) for k, p in preds.items()}
    ll = {k: -np.log(np.clip(p[np.arange(len(y)), y], 1e-12, 1)) for k, p in preds.items()}
    seasons = np.array([m["season"] for m in rows])
    out = {"test_matches": len(rows), "test_seasons": sorted(set(seasons.tolist())), "models": {}}
    for k in preds:
        d = br[k] - br["elo"]
        out["models"][k] = {
            "brier": round(float(br[k].mean()), 5), "log_loss": round(float(ll[k].mean()), 5),
            "brier_minus_elo": round(float(d.mean()), 5),
            "ci95": [round(v, 5) for v in clustered_ci(d, weeks)],
            "seasons_better_than_elo": int(sum(d[seasons == s].mean() < 0 for s in set(seasons.tolist()))),
        }
    p = preds["elo"]
    fav = p.argmax(1)
    pf, hit = p.max(1), fav == y

    def bins(score, event, edges):
        res = []
        for lo, hi in zip(edges, edges[1:]):
            sel = (score >= lo) & (score < hi)
            if sel.any():
                res.append({"from": lo, "to": hi, "n": int(sel.sum()),
                            "predicted": round(float(score[sel].mean()), 3),
                            "observed": round(float(event[sel].mean()), 3)})
        return res

    out["favourite_calibration"] = bins(pf, hit, [0, .4, .45, .5, .55, .6, .7, 1.01])
    out["draw_calibration"] = bins(p[:, 1], y == 1, [0, .2, .23, .25, .27, .29, 1.01])
    out["by_tier"] = {t: {"n": sum(m["tier"] == t for m in matches if m["season"] >= "2015/2016"),
                          **{SIGNS[i]: round(sum(m["y"] == i for m in matches if m["tier"] == t and m["season"] >= "2015/2016")
                                             / sum(m["tier"] == t for m in matches if m["season"] >= "2015/2016"), 3) for i in range(3)}}
                      for t in (1, 2, 3, 4)}
    by = defaultdict(list)
    for m in matches:
        if m["season"] >= "2015/2016":
            by[m["season"]].append(m["y"])
    out["by_season"] = {s: {"n": len(v), **{SIGNS[i]: round(v.count(i) / len(v), 3) for i in range(3)}} for s, v in sorted(by.items())}
    return out, rows, preds


# Uttryckliga kortnamn i kupongarkivet; ingen suddig namnmatchning.
SHORT = {"rotherham": "rotherham united", "stockport": "stockport county", "bradford": "bradford city",
         "wycombe": "wycombe wanderers", "exeter": "exeter city", "burton": "burton albion",
         "shrewsbury": "shrewsbury town", "mansfield": "mansfield town", "fleetwood": "fleetwood town",
         "salford": "salford city", "doncaster": "doncaster rovers", "tranmere": "tranmere rovers",
         "newport": "newport county", "accrington": "accrington stanley", "crewe": "crewe alexandra",
         "cheltenham": "cheltenham town", "carlisle": "carlisle united", "colchester": "colchester united",
         "forest green": "forest green rovers", "hartlepool": "hartlepool united", "sutton": "sutton united",
         "sutton utd": "sutton united", "oldham": "oldham athletic"}


def coupon_link(matches, coupon_csv, rows, preds):
    """Koppla Stryktipsets engelska femårsmatcher till division och prognos."""
    from scripts.league_history import key_team
    from scripts.v37_alternative import canonical
    def name(value):
        key = canonical(value)
        return SHORT.get(key, key)

    index = defaultdict(list)
    for i, m in enumerate(rows):
        index[(name(m["home"]), name(m["away"]))].append(i)
    with open(coupon_csv, encoding="utf-8", newline="") as f:
        eng = [r for r in csv.DictReader(f) if r["country"] == "England"]
    linked, seen = [], 0
    for r in eng:
        d = date.fromisoformat(r["date"])
        hit = [i for i in index.get((name(r["team_home"]), name(r["team_away"])), [])
               if 0 <= (rows[i]["date"] - d).days <= 4
               and (str(rows[i]["hg"]), str(rows[i]["ag"])) == (r["score_home"], r["score_away"])]
        if len(hit) == 1:
            linked.append(hit[0])
    y = np.array([rows[i]["y"] for i in linked])
    p = preds["elo"][linked]
    res = {"english_coupon_matches": len(eng), "linked_league_matches": len(linked), "by_tier": {}}
    for t in (1, 2, 3, 4):
        sel = np.array([rows[i]["tier"] == t for i in linked])
        if sel.any():
            res["by_tier"][t] = {"n": int(sel.sum()), "draw_rate": round(float((y[sel] == 1).mean()), 3),
                                 "elo_fav_predicted": round(float(p[sel].max(1).mean()), 3),
                                 "elo_fav_observed": round(float((p[sel].argmax(1) == y[sel]).mean()), 3)}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", help="lokal League_Results.csv")
    ap.add_argument("--coupons", default="data/history/stryktipset-five-years.csv")
    ap.add_argument("--out")
    a = ap.parse_args()
    matches = features(load(a.csv))
    out, rows, preds = report(matches)
    out["coupon_history"] = coupon_link(matches, a.coupons, rows, preds)
    out["source"] = {"credit": "English Football League Data, compiled and maintained by Sean Elvidge",
                     "license": "CC BY 4.0", "last_match": max(m["date"] for m in matches).isoformat(),
                     "sha256": __import__("hashlib").sha256(Path(a.csv).read_bytes()).hexdigest()}
    text = json.dumps(out, ensure_ascii=False, indent=1)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
