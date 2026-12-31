"""Fills season_template.html with the computed stats."""
from __future__ import annotations

import json
from pathlib import Path

from . import story

ROOT = Path(__file__).resolve().parent.parent


def write(D: dict) -> Path:
    head, text = story.verdict(D)
    data = {k: v for k, v in D.items() if k not in ("title", "facts")}
    data |= dict(hi=story.highlights(D), lo=story.misses(D), lessons=story.lessons(D), changes=story.changes(D), worst_note=story.worst_note(D), verdict=[head, text])
    html = Path(__file__).with_name("season_template.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    out = ROOT / "season_report.html"
    out.write_text(html.replace("__DATA__", payload), encoding="utf-8")
    return out
