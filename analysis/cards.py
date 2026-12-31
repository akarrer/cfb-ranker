"""Published weekly cards (Weeks 3-11), pulled once from the graded report pages into cards.json."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = Path(__file__).with_name("cards.json")


def extract() -> list[dict]:
    out = []
    for w in range(3, 12):
        page = (ROOT / f"week{w}_results.html").read_text(encoding="utf-8")
        m = re.search(r"const (?:G|D)\s*=\s*", page)
        obj, _ = json.JSONDecoder().raw_decode(page[m.end():])
        rows = obj if isinstance(obj, list) else obj["G"]
        with open(ROOT / f"data/output/week{w}_picks.csv", encoding="utf-8-sig", newline="") as f:
            card = {(r["away"], r["home"]): r for r in csv.DictReader(f)}
        for c in rows:
            a, h = c.get("away", c.get("a")), c.get("home", c.get("h"))
            r = card.get((a, h), {})
            out.append(dict(
                week=w, away=a, home=h, away_score=c["as_"], home_score=c["hs"], ark=c["ark"], hrk=c["hrk"], fbs=c["fbs"],
                pick=c.get("su", c.get("pick")), hit=c.get("suhit", c.get("hit")), wp=c.get("wp"), close=c["close"],
                ats=c.get("ats"), ats_hit=c.get("atshit", c.get("ah")),
                # in weeks 6-9 "dis" marked featured games; "upset" is the against-the-market flag
                against=bool(c["upset"] if "upset" in c else c["dis"]),
                line=float(r["market_line"]) if r.get("market_line") else None,
                model=float(r["model_line"]) if r.get("model_line") else None))
    return out


def load() -> list[dict]:
    if not FILE.exists():
        FILE.write_text("[\n" + ",\n".join(json.dumps(c) for c in extract()) + "\n]\n", encoding="utf-8")
    return json.loads(FILE.read_text(encoding="utf-8"))
