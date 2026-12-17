"""Engångshämtning av historiska omgångar (öppningsodds + folkstreck + resultat) från Svenska Spels
publika API, för PRIVAT statistisk analys. Råfilen publiceras aldrig; workflowet krypterar den.
Skriver endast en CSV (--out) och en täckningssammanfattning utan matchdata på stdout."""
import argparse, csv, json, time, collections
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

BASE = "https://api.spela.svenskaspel.se/draw/1/stryktipset"
UA = "Stryktipslabbet-research/1.0 (privat statistik; manuell engangskorning)"
FIELDS = ["draw", "close", "event", "match_start", "home", "away", "league", "country", "status",
          "ft_home", "ft_away", "so1", "sox", "so2", "sk1", "skx", "sk2", "ref1", "refx", "ref2",
          "dist_date", "ref_date", "tio1", "tiox", "tio2", "net_sale", "draw_state"]

def num(v):
    if v in (None, ""): return ""
    return str(v).replace(",", ".")

def get(path):
    req = Request(BASE + path, headers={"Accept": "application/json", "User-Agent": UA})
    with urlopen(req, timeout=30) as r:
        return json.load(r)

def fulltime(ev):
    for r in (ev.get("match") or {}).get("result") or []:
        if r.get("sportEventResultType") == "Fulltime":
            return r.get("home", ""), r.get("away", "")
    return "", ""

def rows_for(n):
    d = get(f"/draws/{n}").get("draw") or {}
    for ev in d.get("drawEvents") or []:
        m = ev.get("match") or {}
        parts = {p.get("type"): p for p in m.get("participants") or []}
        so = ev.get("startOdds") or {}
        sf = ev.get("svenskaFolket") or {}
        tio = ev.get("tioTidningarsTips") or {}
        fh, fa = fulltime(ev)
        lg = m.get("league") or {}
        yield {"draw": n, "close": d.get("regCloseTime"), "event": ev.get("eventNumber"),
               "match_start": m.get("matchStart"),
               "home": (parts.get("home") or {}).get("name"), "away": (parts.get("away") or {}).get("name"),
               "league": lg.get("name"), "country": (lg.get("country") or {}).get("name"),
               "status": m.get("status"), "ft_home": fh, "ft_away": fa,
               "so1": num(so.get("one")), "sox": num(so.get("x")), "so2": num(so.get("two")),
               "sk1": sf.get("one", ""), "skx": sf.get("x", ""), "sk2": sf.get("two", ""),
               "ref1": sf.get("refOne", ""), "refx": sf.get("refX", ""), "ref2": sf.get("refTwo", ""),
               "dist_date": sf.get("date", ""), "ref_date": sf.get("refDate", ""),
               "tio1": tio.get("one", ""), "tiox": tio.get("x", ""), "tio2": tio.get("two", ""),
               "net_sale": num(d.get("currentNetSale")), "draw_state": d.get("drawState")}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, default=4631)
    ap.add_argument("--end", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sleep", type=float, default=0.6)
    a = ap.parse_args()
    cov = collections.defaultdict(lambda: collections.Counter())
    failed = []
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, FIELDS); w.writeheader()
        for n in range(a.start, a.end + 1):
            try:
                rows = list(rows_for(n))
            except (HTTPError, URLError, ValueError, TimeoutError) as e:
                failed.append((n, type(e).__name__, getattr(e, "code", ""))); time.sleep(a.sleep); continue
            for r in rows:
                w.writerow(r)
                y = (r["close"] or "")[:4]
                cov[y]["matcher"] += 1
                cov[y]["startodds"] += bool(r["so1"] and r["sox"] and r["so2"])
                cov[y]["streck"] += bool(r["sk1"] != "" and r["skx"] != "" and r["sk2"] != "")
                cov[y]["resultat"] += bool(r["ft_home"] != "")
            time.sleep(a.sleep)
    print("TACKNING per år (antal matcher):")
    for y in sorted(cov): print(y, dict(cov[y]))
    print("misslyckade omgångar:", len(failed), failed[:20])

if __name__ == "__main__":
    main()
