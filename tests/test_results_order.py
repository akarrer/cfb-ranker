"""Offline check: results come back by kickoff, whatever order ESPN lists them in."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cfb_ranker import loaders


def event(eid, date, away, home):
    side = lambda where, team: {"homeAway": where, "team": {"location": team}, "score": "7"}
    return {"id": eid, "date": date, "status": {"type": {"state": "post"}},
            "competitions": [{"competitors": [side("home", home), side("away", away)]}]}


feed = json.dumps({"events": [event("3", "2026-12-31T00:30Z", "Miami", "Utah"), event("2", "2026-12-20T00:30Z", "Texas Tech", "Miami"),
                              event("1", "2026-12-20T00:30Z", "A", "B"), event("4", "2026-08-29T16:00Z", "C", "D")]})
loaders._http_get = lambda url, timeout=30: feed
games = loaders.load_results_espn(2026, Path("."), log=lambda *_: None)
assert [g["away"] for g in games] == ["C", "A", "Texas Tech", "Miami"], games
assert "kickoff" not in games[0]
print("ORDER OK")
