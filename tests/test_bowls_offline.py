"""Offline check: a bowl is skipped only when a team is missing the limit, and playoff games never are."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cfb_ranker import bowls


def squad(team, n):
    return {f"{team}{i}": f"{team} {i}" for i in range(n)}


# regulars: 65% of earlier games AND one of the last two; "gone" left early, "sub" played once
early = [{**squad("A", 20), "gone": "gone"}] * 8 + [squad("A", 20), {**squad("A", 20), "sub": "sub"}]
assert bowls.missing_regulars(early, squad("A", 20)) == []
assert len(bowls.missing_regulars(early, squad("A", 11))) == 9


def skipped(playing, note="Test Bowl", box_size=None):
    games, boxes = [], {}
    for i in range(10):
        games.append(dict(id=f"r{i}", date=f"2020-09-{i + 1:02d}T00:00Z", home="A", away="B", post=False, note=""))
        boxes[f"r{i}"] = {"home": squad("A", 30), "away": squad("B", 30)}
    games.append(dict(id="bowl", date="2020-12-30T00:00Z", home="B", away="A", post=True, note=note))
    boxes["bowl"] = {"home": squad("B", 30), "away": squad("A", playing)}
    bowls._fetch_box = lambda gid: boxes[gid]
    with tempfile.TemporaryDirectory() as d:
        return bowls.short_handed(games, {"A", "B"}, 10, Path(d), log=lambda *_: None)


assert skipped(21) == {}                                         # 9 missing: counts
assert skipped(20) == {"bowl": {"home": 0, "away": 10}}          # 10 missing: skipped
assert skipped(20, "College Football Playoff Quarterfinal") == {}
assert skipped(3) == {}                                          # incomplete box score: counts, with a warning
print("BOWLS OK")
