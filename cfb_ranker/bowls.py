"""Leave short-handed bowl games out of the ratings.

Opt-outs, the transfer portal and injuries mean some teams play their bowl without much of
the roster that earned their rating. A bowl outside the playoff is skipped for BOTH teams
when either one is missing `bowl_missing_max` or more regulars.

A regular recorded a stat in at least 65% of the team's earlier games and in at least one of
its last two. He is missing if he has no stat in the bowl. Offensive linemen rarely show up
in a box score, so they are not counted.
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

REGULAR_SHARE = 0.65
MIN_GAMES = 8     # earlier box scores needed to say who the regulars are
MIN_PLAYERS = 15  # a full box score lists about 30 players a side; fewer means it is incomplete
SUMMARY = "https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event="


def _is_bowl(g: dict, fbs: set[str]) -> bool:
    return bool(g.get("post")) and "Playoff" not in (g.get("note") or "") and g["home"] in fbs and g["away"] in fbs


def _fetch_box(gid: str) -> dict:
    """{"home": {player id: name}, "away": {...}} for everyone with a stat in the game."""
    from .loaders import _http_get
    d = json.loads(_http_get(SUMMARY + gid))
    side = {c["team"]["id"]: c["homeAway"] for c in d["header"]["competitions"][0]["competitors"]}
    box: dict = {"home": {}, "away": {}}
    for t in (d.get("boxscore") or {}).get("players", []):
        for cat in t["statistics"]:
            for a in cat["athletes"]:
                pid = str(a["athlete"].get("id") or "")
                if pid and not pid.startswith("-"):  # negative ids are team totals
                    box[side[t["team"]["id"]]][pid] = a["athlete"].get("displayName") or pid
    return box


def _box(g: dict, cache: Path) -> dict | None:
    f = cache / f"{g['id']}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    for i in range(3):
        try:
            box = _fetch_box(g["id"])
            break
        except Exception:  # noqa: BLE001
            time.sleep(1 + i)
    else:
        return None
    # ESPN keeps correcting a box score after the final whistle, so cache only older games
    if g["date"][:10] < f"{datetime.now(timezone.utc) - timedelta(days=2):%Y-%m-%d}":
        f.write_text(json.dumps(box), encoding="utf-8")
    return box


def missing_regulars(earlier: list[dict], bowl: dict) -> list[str]:
    """Names of regulars with no stat in the bowl. Each box is {player id: name}, oldest first."""
    seen: dict[str, int] = {}
    names: dict[str, str] = {}
    for box in earlier:
        for pid, name in box.items():
            seen[pid] = seen.get(pid, 0) + 1
            names[pid] = name
    return sorted(names[p] for p, n in seen.items()
                  if n >= REGULAR_SHARE * len(earlier) and any(p in b for b in earlier[-2:]) and p not in bowl)


def short_handed(games: list[dict], fbs: set[str], limit: int, cache_dir: Path, log=print) -> dict[str, dict]:
    """{game id: {"home": n, "away": n}} for bowls to skip. `games` are finals in kickoff order."""
    bowls = [g for g in games if _is_bowl(g, fbs)]
    if not bowls or not limit:
        return {}
    teams = {t for g in bowls for t in (g["home"], g["away"])}
    need = [g for g in games if g["home"] in teams or g["away"] in teams]
    cache = Path(cache_dir) / "box"
    cache.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(10) as ex:
        boxes = dict(zip((g["id"] for g in need), ex.map(lambda g: _box(g, cache), need)))

    full = lambda g, s: len((boxes[g["id"]] or {}).get(s, {})) >= MIN_PLAYERS
    skip: dict[str, dict] = {}
    for b in bowls:
        out = {}
        for s in ("home", "away"):
            t = b[s]
            played = [(g, "home" if g["home"] == t else "away") for g in need if t in (g["home"], g["away"])]
            earlier = [boxes[g["id"]][x] for g, x in played[:next(i for i, (g, _) in enumerate(played) if g is b)] if full(g, x)]
            if full(b, s) and len(earlier) >= MIN_GAMES:
                out[s] = len(missing_regulars(earlier, boxes[b["id"]][s]))
            else:
                log(f"[bowls] WARNING: not enough box scores to check {t}; its bowl still counts")
                out[s] = 0
        if max(out.values()) >= limit:
            skip[b["id"]] = out
            who = ", ".join(f"{b[s]} missing {out[s]}" for s in ("away", "home"))
            log(f"[bowls] skipped {b['away']}-{b['home']} ({who}; limit {limit})")
    return skip
