"""Aktuella engelska ligaresultat (nivå 1-4) för lagformen.

English Football League Data, compiled and maintained by Sean Elvidge,
https://github.com/seanelvidge/England-football-results (CC BY 4.0).
Licensen gäller sammanställningen, inte eventuella tredjepartsrättigheter.
Publicering i lagformen godkänd av projektägaren 2026-12-17.
Endast innevarande säsongs resultatfakta sparas.
"""
from datetime import timedelta
from pathlib import Path
from urllib.request import Request, urlopen

from scripts.collect import write_json
from scripts.v35_quality import read, timestamp
from scripts.v55_results import URL, REFERENCE, CREDIT, LICENSE, parse

SCHEMA = "stryktipslabbet-form-elvidge-v1"
SOURCE = "English Football League Data, Sean Elvidge (CC BY 4.0)"
LEAGUES = ("en.1", "en.2", "en.3", "en.4")
MAX_AGE = timedelta(days=3)
REFRESH_AFTER = timedelta(hours=12)


def season_of(now):
    year = now.year if now.month >= 7 else now.year - 1
    return f"{year}-{str(year + 1)[-2:]}"


def path(data):
    return Path(data) / "form" / "elvidge_current.json"


def refresh(data, now, opener=urlopen):
    old = read(path(data))
    last = timestamp(old.get("fetched_at"))
    if last and now - last < REFRESH_AFTER and old.get("season") == season_of(now):
        return False
    try:
        req = Request(URL, headers={"User-Agent": "Stryktipslabbet (noncommercial research)"})
        with opener(req, timeout=45) as res:
            if res.geturl() != URL:
                raise ValueError("redirect")
            raw = res.read(32_000_001)
        if len(raw) > 32_000_000:
            raise ValueError("oversized")
        doc = parse(raw, now, tiers=("1", "2", "3", "4"))
        write_json(path(data), {**doc, "schema": SCHEMA, "season": season_of(now)})
        print("Ligaform (Elvidge):", len(doc["rows"]), "matcher")
        return True
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        print("Ligaform (Elvidge) kunde inte hämtas:", type(exc).__name__, str(exc)[:120])
        return False


def current(data, now, primary, key_team):
    """Returnera {liga: matcher} för ligor där källan får ersätta den ordinarie.

    Spärr per liga: varje redan känd match måste finnas med samma datum och
    resultat. Annars behålls den ordinarie källan för den ligan.
    """
    doc = read(path(data))
    fetched = timestamp(doc.get("fetched_at"))
    if (doc.get("schema") != SCHEMA or doc.get("source") != REFERENCE
            or doc.get("license") != LICENSE or doc.get("season") != season_of(now)
            or not fetched or not timedelta(0) <= now - fetched <= MAX_AGE):
        return {}
    out = {}
    for league in LEAGUES:
        rows = []
        for r in doc.get("rows", []):
            if r.get("league") != league or r["date"] >= now.date().isoformat():
                continue
            rows.append({"date": r["date"], "home": key_team(r["home"]), "away": key_team(r["away"]),
                         "home_goals": r["score"][0], "away_goals": r["score"][1],
                         "source": "Elvidge"})
        index = {(m["home"], m["away"]): (m["date"], m["home_goals"], m["away_goals"]) for m in rows}
        known = [m for m in primary.get(league, [])]
        if len(rows) >= 20 and len(index) == len(rows) and all(
                index.get((key_team(m["home"]), key_team(m["away"])))
                == (m["date"], m["home_goals"], m["away_goals"]) for m in known):
            out[league] = rows
        elif rows:
            print("Ligaform (Elvidge) spärrad på grund av avvikelse:", league)
    return out
