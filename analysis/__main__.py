"""python -m analysis  ->  refresh the season report (season_report.html)"""
import json
import sys

from . import page, stats, story

sys.stdout.reconfigure(encoding="utf-8")
D = stats.build()
out = page.write(D)
print(f"[report] wrote {out} as of {D['asof']}; title game final: {D['done']}")
print("[fresh]", "; ".join(f"{g['a']} {g['as_']}, {g['h']} {g['hs']} (picked {g['pick']}: {'hit' if g['hit'] else 'miss'})" for g in D["fresh"]) or "no games in the last day")
for name, items in (("HIGHLIGHTS", story.highlights(D)), ("MISSES", story.misses(D)), ("LESSONS", story.lessons(D))):
    print(f"\n{name}")
    for i in items:
        print(f"- {i['t']}: {i['p']}")
print("\nAHEAD OF VEGAS:", *story.verdict(D))
print("RECORDS", json.dumps(D["rec"]))
