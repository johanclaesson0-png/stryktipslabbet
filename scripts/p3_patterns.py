#!/usr/bin/env python3
"""Mönsteranalys av insamlad historik. Utforskande; ändrar inga vikter.

Källor (läses lokalt, rådata sparas inte):
  TipsAudit Public Track Record, TIPSAUDIT LLC, CC BY 4.0 (urval av matcher)
  XG Mind Data Engine, doi:10.7910/DVN/IJ84J8, CC BY 4.0 (utgivarens uppgift)
  Repositoryts femårsarkiv och officiella utdelningar.
"""
import argparse, csv, json, math
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

from scripts.p2_strength_backtest import fit, predict, clustered_ci

Y = {"1": 0, "X": 1, "2": 2}


def proportional(o):
    q = 1 / np.asarray(o)
    return q / q.sum()


def power(o):
    q = 1 / np.asarray(o)
    k = brentq(lambda k: (q ** k).sum() - 1, .5, 3)
    return q ** k


def shin(o):
    q = 1 / np.asarray(o)
    s = q.sum()
    if s <= 1:
        return q / s
    f = lambda z: (np.sqrt(z * z + 4 * (1 - z) * q * q / s) - z).sum() / (2 * (1 - z)) - 1
    z = brentq(f, 0, .4)
    return (np.sqrt(z * z + 4 * (1 - z) * q * q / s) - z) / (2 * (1 - z))


METHODS = {"proportionell": proportional, "power": power, "shin": shin}


def score(p, y):
    onehot = np.eye(3)[y]
    return ((p - onehot) ** 2).sum(1), -np.log(np.clip(p[np.arange(len(y)), y], 1e-12, 1))


def paired(a, b, weeks):
    d = a - b
    return {"mean": round(float(d.mean()), 5), "ci95": [round(v, 5) for v in clustered_ci(d, weeks)]}


def residual(p, hit):
    n = len(p)
    se = math.sqrt(float((p * (1 - p)).sum())) / n
    r = float(hit.mean() - p.mean())
    return {"n": n, "predicted": round(float(p.mean()), 3), "observed": round(float(hit.mean()), 3),
            "z": round(r / se, 2)}


def odds_patterns(path):
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["result"] not in Y or r["void_reason"] or r["teams_reversed_after_logging"] == "1":
                continue
            try:
                op = [float(r[f"pin_open_{s}"]) for s in ("home", "draw", "away")]
                cl = [float(r[f"pin_close_{s}"]) for s in ("home", "draw", "away")]
            except ValueError:
                continue
            if min(op + cl) <= 1:
                continue
            rows.append((r["kickoff_utc"][:10], r["league"], r["country"], Y[r["result"]], op, cl))
    rows.sort()
    days = [r[0] for r in rows]
    weeks = [tuple(date.fromisoformat(d).isocalendar())[:2] for d in days]
    y = np.array([r[3] for r in rows])
    P = {(t, m): np.array([fn(r[i]) for r in rows]) for t, i in (("open", 4), ("close", 5)) for m, fn in METHODS.items()}
    S = {k: score(v, y) for k, v in P.items()}
    p, o = P["close", "proportionell"], P["open", "proportionell"]
    cut = days[int(len(days) * .6)]
    early = np.array([d < cut for d in days])
    out = {"matches": len(rows), "from": days[0], "to": days[-1], "confirm_from": cut,
           "scores": {f"{t}_{m}": {"brier": round(float(b.mean()), 5), "log_loss": round(float(l.mean()), 5)} for (t, m), (b, l) in S.items()},
           "close_minus_open_brier": paired(S["close", "proportionell"][0], S["open", "proportionell"][0], weeks),
           "power_minus_proportional_logloss": paired(S["close", "power"][1], S["close", "proportionell"][1], weeks),
           "shin_minus_proportional_logloss": paired(S["close", "shin"][1], S["close", "proportionell"][1], weeks)}
    flat, hit = p.ravel(), (np.eye(3)[y]).ravel()
    edges = [0, .1, .2, .25, .3, .4, .5, .6, .7, .8, 1.01]
    out["calibration_all_signs"] = [{"from": a, **residual(flat[(flat >= a) & (flat < b)], hit[(flat >= a) & (flat < b)])}
                                    for a, b in zip(edges, edges[1:]) if ((flat >= a) & (flat < b)).sum() > 30]
    fav = p.argmax(1)
    idx = np.arange(len(y))
    move = p[idx, fav] - o[idx, fav]
    favhit = fav == y

    def split(sel, prob, event):
        return {name: residual(prob[sel & part], event[sel & part]) for name, part in
                (("alla", np.ones(len(y), bool)), ("hitta", early), ("bekrafta", ~early)) if (sel & part).sum() > 20}

    pf = p[idx, fav]
    out["movement_residual_vs_close"] = {
        "favorit_stärkt_3pp": split(move >= .03, pf, favhit),
        "favorit_försvagad_3pp": split(move <= -.03, pf, favhit),
        "stilla": split(np.abs(move) < .01, pf, favhit)}
    out["movement_vs_open"] = {
        "favorit_stärkt_3pp": residual(o[idx, fav][move >= .03], favhit[move >= .03]),
        "favorit_försvagad_3pp": residual(o[idx, fav][move <= -.03], favhit[move <= -.03])}
    draw = y == 1
    even = np.abs(p[:, 0] - p[:, 2]) < .08
    out["draws"] = {"alla": split(np.ones(len(y), bool), p[:, 1], draw), "jämna_matcher": split(even, p[:, 1], draw),
                    "klar_favorit_60": split(pf >= .6, p[:, 1], draw)}
    out["home_fav_60"] = split((pf >= .6) & (fav == 0), pf, favhit)
    out["away_fav_50"] = split((pf >= .5) & (fav == 2), pf, favhit)
    england = np.array([r[2] == "England" for r in rows])
    nordic = np.array([r[2] in ("Sweden", "Norway") for r in rows])
    out["england"] = {"fav": split(england, pf, favhit), "draw": split(england, p[:, 1], draw)}
    out["sweden_norway"] = {"fav": split(nordic, pf, favhit), "draw": split(nordic, p[:, 1], draw)}
    leagues = np.array([r[1] for r in rows])
    persist = []
    for lg, n in Counter(leagues.tolist()).items():
        a, b = (leagues == lg) & early, (leagues == lg) & ~early
        if a.sum() >= 40 and b.sum() >= 25:
            persist.append([float(draw[a].mean() - p[a, 1].mean()), float(draw[b].mean() - p[b, 1].mean()),
                            float(favhit[a].mean() - pf[a].mean()), float(favhit[b].mean() - pf[b].mean())])
    arr = np.array(persist)
    out["league_persistence"] = {"leagues": len(arr), "draw_residual_correlation": round(float(np.corrcoef(arr[:, 0], arr[:, 1])[0, 1]), 3),
                                 "favourite_residual_correlation": round(float(np.corrcoef(arr[:, 2], arr[:, 3])[0, 1]), 3)}
    return out


def xg_patterns(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        raw = list(csv.DictReader(f))
    ms = []
    for r in raw:
        try:
            ms.append((date.fromisoformat(r["match_date"]), r["home_team"], r["away_team"], r["league"],
                       int(r["home_score"]), int(r["away_score"]), float(r["xg_home"]), float(r["xg_away"])))
        except ValueError:
            continue
    ms = sorted(set(ms))
    rating, hist, feats = defaultdict(lambda: 1500.0), defaultdict(list), []
    i = 0
    while i < len(ms):
        j = i
        while j < len(ms) and ms[j][0] == ms[i][0]:
            j += 1
        for d, h, a, lg, hg, ag, xh, xa in ms[i:j]:
            if len(hist[h]) >= 8 and len(hist[a]) >= 8 and lg != "Friendlies":
                def form(t):
                    q = hist[t][-20:]
                    w = np.array([.93 ** k for k in range(len(q))][::-1])
                    v = np.array(q)
                    return (v * w[:, None]).sum(0) / w.sum()
                fh, fa = form(h), form(a)  # mål för, mål emot, xG för, xG emot
                elo = (rating[h] + 65 - rating[a]) / 400
                goals = (fh[0] - fh[1]) - (fa[0] - fa[1])
                xgd = (fh[2] - fh[3]) - (fa[2] - fa[3])
                luck = ((fh[0] - fh[1]) - (fh[2] - fh[3])) - ((fa[0] - fa[1]) - (fa[2] - fa[3]))
                total = (fh[2] + fh[3] + fa[2] + fa[3]) / 2 - 2.6
                feats.append((d, lg, 0 if hg > ag else 1 if hg == ag else 2, elo, goals, xgd, luck, total))
        for d, h, a, lg, hg, ag, xh, xa in ms[i:j]:
            diff = (rating[h] + 65 - rating[a]) / 400
            step = 18 * math.sqrt(max(1, abs(hg - ag))) * ((1 if hg > ag else .5 if hg == ag else 0) - 1 / (1 + 10 ** -diff))
            rating[h] += step
            rating[a] -= step
            hist[h].append((hg, ag, xh, xa))
            hist[a].append((ag, hg, xa, xh))
        i = j
    y = np.array([f[2] for f in feats])
    base = np.array([[1, f[3], abs(f[3]), f[3] ** 2] for f in feats])
    col = lambda k: np.array([f[k] for f in feats])[:, None]
    models = {"elo": base, "elo+målskillnad": np.hstack([base, col(4)]), "elo+xG": np.hstack([base, col(5)]),
              "elo+xG+tur": np.hstack([base, col(5), col(6)]), "elo+xG+målnivå": np.hstack([base, col(5), col(7)])}
    edges = [date(2024, 7, 1), date(2025, 1, 1), date(2025, 7, 1), date(2026, 1, 1), date(2026, 7, 1), date(2027, 1, 1)]
    dates = [f[0] for f in feats]
    preds, order = defaultdict(list), []
    for a, b in zip(edges, edges[1:]):
        tr = np.array([d < a for d in dates])
        te = np.array([a <= d < b for d in dates])
        if te.any():
            order.extend(np.flatnonzero(te))
            for name, x in models.items():
                preds[name].append(predict(x[te], fit(x[tr], y[tr])))
    order = np.array(order)
    weeks = [tuple(dates[k].isocalendar())[:2] for k in order]
    S = {name: score(np.vstack(v), y[order]) for name, v in preds.items()}
    return {"source_matches": len(ms), "test_matches": len(order), "test_from": "2024-07-01",
            "models": {name: {"brier": round(float(b.mean()), 5), "vs_elo": paired(b, S["elo"][0], weeks),
                              "vs_goaldiff": paired(b, S["elo+målskillnad"][0], weeks)} for name, (b, l) in S.items()}}


def coupon_patterns(data):
    with open(Path(data) / "history" / "stryktipset-five-years.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    rounds = defaultdict(list)
    for r in rows:
        rounds[int(r["draw_number"])].append(r)
    order = sorted(rounds)
    xs = np.array([sum(r["outcome"] == "X" for r in rounds[n]) for n in order])
    total_x = sum(r["outcome"] == "X" for r in rows) / len(rows)
    months = defaultdict(list)
    for r in rows:
        months[int(r["date"][5:7])].append(r["outcome"])
    after = lambda cond: [float(xs[i + 1]) for i in range(len(xs) - 1) if cond(xs[i])]
    out = {"rounds": len(order), "draws_per_coupon": {"mean": round(float(xs.mean()), 2), "variance": round(float(xs.var()), 2),
                                                      "variance_if_independent": round(13 * total_x * (1 - total_x), 2)},
           "next_coupon_draws_after": {"högst_2": round(float(np.mean(after(lambda v: v <= 2))), 2),
                                       "minst_5": round(float(np.mean(after(lambda v: v >= 5))), 2)},
           "correlation_consecutive_draw_counts": round(float(np.corrcoef(xs[:-1], xs[1:])[0, 1]), 3),
           "by_month": {m: {"n": len(v), "1": round(v.count("1") / len(v), 3), "X": round(v.count("X") / len(v), 3),
                            "2": round(v.count("2") / len(v), 3)} for m, v in sorted(months.items())}}
    pools = json.loads((Path(data) / "history" / "official_pools.json").read_text(encoding="utf-8"))["draws"]
    pay = [(d["outcome"].count("X"), d["outcome"].count("1"), d["classes"]["13"]["payout_per_row_kr"],
            d["classes"]["13"]["winners"]) for d in pools.values()]

    def table(key, groups):
        res = {}
        for label, cond in groups:
            sel = [p for p in pay if cond(p[key])]
            paid = [p[2] for p in sel if p[3] > 0]
            res[label] = {"rounds": len(sel), "no_13_winner": sum(p[3] == 0 for p in sel),
                          "median_13_kr": int(np.median(paid)) if paid else None}
        return res

    out["payout_13_by_home_wins"] = table(1, [("0–3", lambda v: v <= 3), ("4–5", lambda v: 4 <= v <= 5),
                                             ("6–7", lambda v: 6 <= v <= 7), ("8+", lambda v: v >= 8)])
    out["payout_13_by_draws"] = table(0, [("0–2", lambda v: v <= 2), ("3–4", lambda v: 3 <= v <= 4), ("5+", lambda v: v >= 5)])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("odds_csv")
    ap.add_argument("xg_csv")
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="data/research/p3-patterns.json")
    a = ap.parse_args()
    out = {"odds": odds_patterns(a.odds_csv), "xg": xg_patterns(a.xg_csv), "coupons": coupon_patterns(a.data),
           "sha256": {k: __import__("hashlib").sha256(Path(v).read_bytes()).hexdigest() for k, v in (("odds", a.odds_csv), ("xg", a.xg_csv))}}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for k in ("odds", "xg", "coupons"):
        print(k, json.dumps(out[k], ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
