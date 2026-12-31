"""Season data for the season report: every Division I game with opening and closing lines.

Finals and their lines are cached in data/raw/season/ (git-ignored); only new games are fetched.
"""
from __future__ import annotations

import json
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "raw" / "season"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/football/college-football"
YEAR = 2026


def _get(url: str, tries: int = 4):
    for i in range(tries):
        try:
            # ESPN blocks browser-style user agents but allows curl's
            req = urllib.request.Request(url, headers={"User-Agent": "curl/8.4.0", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=45) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(1.5 * (i + 1))


def eastern(iso: str) -> datetime:
    """Kickoff in US Eastern (daylight time ended Nov 1, 2026)."""
    t = datetime.strptime(iso[:16], "%Y-%m-%dT%H:%M")
    return t - timedelta(hours=4 if iso[:16] < "2026-11-01T06:00" else 5)


def _num(s):
    if s in (None, "", "OFF"):
        return None
    if str(s).upper() in ("EVEN", "PK"):
        return 0.0
    m = re.search(r"-?\+?\d+(\.\d+)?", str(s))
    return float(m.group().replace("+", "")) if m else None


def _lines(eid: str) -> dict:
    """Home-side open/close spread, total and moneyline from the first book ESPN lists."""
    for p in _get(f"{ESPN}/summary?event={eid}").get("pickcenter", []) or []:
        if p.get("spread") is None:
            continue
        ps, tot, ml = p.get("pointSpread") or {}, p.get("total") or {}, p.get("moneyline") or {}
        pick = lambda d, side, when, key: ((d.get(side) or {}).get(when) or {}).get(key)
        return dict(
            book=(p.get("provider") or {}).get("name"),
            close=float(p["spread"]), open=_num(pick(ps, "home", "open", "line")),
            total=p.get("overUnder"), total_open=_num(pick(tot, "over", "open", "line")),
            ml_home=(p.get("homeTeamOdds") or {}).get("moneyLine"), ml_away=(p.get("awayTeamOdds") or {}).get("moneyLine"),
        )
    return {}


def load_games(log=print) -> list[dict]:
    """All games by kickoff (event id breaks ties), the same order the ranker applies results."""
    CACHE.mkdir(parents=True, exist_ok=True)
    plan = [(g, st, w) for st, weeks in ((2, range(1, 17)), (3, range(1, 6))) for g in (80, 81) for w in weeks]
    plan.sort(key=lambda p: (p[1], p[0]))
    with ThreadPoolExecutor(6) as ex:
        feeds = list(ex.map(lambda p: _get(
            f"{ESPN}/scoreboard?dates={YEAR}&seasontype={p[1]}&week={p[2]}&groups={p[0]}&limit=400"), plan))
    games, seen = [], set()
    for (grp, st, week), feed in zip(plan, feeds):
        for e in feed.get("events", []):
            if e["id"] in seen:
                continue
            seen.add(e["id"])
            c = e["competitions"][0]
            side = {x["homeAway"]: x for x in c["competitors"]}
            status = e["status"]["type"]
            if status.get("name") in ("STATUS_CANCELED", "STATUS_POSTPONED"):
                continue
            g = dict(id=e["id"], date=e["date"], week=week, post=st == 3, state=status["state"],
                     neutral=bool(c.get("neutralSite")), note=((c.get("notes") or [{}])[0].get("headline") or ""),
                     home=side["home"]["team"].get("location"), away=side["away"]["team"].get("location"))
            for s in ("home", "away"):
                try:
                    g[s + "_score"] = int(side[s].get("score"))
                except (TypeError, ValueError):
                    g[s + "_score"] = None
            games.append(g)

    games.sort(key=lambda g: (g["date"], g["id"]))

    def add_lines(g):
        f = CACHE / f"{g['id']}.json"
        if f.exists():
            g.update(json.loads(f.read_text(encoding="utf-8")))
            return 0
        ln = _lines(g["id"])
        if g["state"] == "post":
            f.write_text(json.dumps(ln), encoding="utf-8")
        g.update(ln)
        return 1

    want = [g for g in games if g["home"] != "TBD" and g["away"] != "TBD"]
    with ThreadPoolExecutor(10) as ex:
        fetched = sum(ex.map(add_lines, want))
    log(f"[data] {len(games)} games, {sum(g['state'] == 'post' for g in games)} final, {fetched} line lookups")
    return games
