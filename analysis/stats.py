"""Everything the season report shows, computed from the replay and the published cards."""
from __future__ import annotations

import json
import math
import statistics as st
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import cards as cardmod
from .data import eastern, load_games
from .replay import Model, replay, win_prob

LOG = Path(__file__).with_name("picks_log.json")
FROZEN = "2026-10-25"  # rosters last refreshed Oct 24, weights Oct 7: everything after is a clean test


def act(g): return g["home_score"] - g["away_score"]
def hit(g): return (g["margin"] > 0) == (act(g) > 0)
def mean(xs): xs = list(xs); return st.mean(xs) if xs else 0.0
def mae(xs, f): return mean(abs(f(g) - act(g)) for g in xs)
def zscore(w, l): n = w + l; return (w - n / 2) / math.sqrt(n / 4) if n else 0.0


def against(g):
    """The model picks the closing underdog to win."""
    return g["close"] != 0 and (g["margin"] > 0) != (g["close"] < 0)


def spread(xs, line="close", side=None):
    """W-L-P of a side against a line. side(g) > 0 takes the home team; default is the model's side."""
    side = side or (lambda g: g["margin"] + g[line])
    w = l = p = 0
    for g in xs:
        c, s = act(g) + g[line], side(g)
        if s == 0:
            continue
        if c == 0:
            p += 1
        elif (c > 0) == (s > 0):
            w += 1
        else:
            l += 1
    return [w, l, p]


def share(w, l):
    """Win share with a 95% Wilson interval, in percent."""
    n = w + l
    if not n:
        return dict(w=0, l=0, p=0, lo=0, hi=0)
    p, z = w / n, 1.96
    mid = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return dict(w=w, l=l, p=round(100 * p, 1), lo=round(100 * (mid - half), 1), hi=round(100 * (mid + half), 1))


def slope(xs, ys):
    b = sum(a * c for a, c in zip(xs, ys)) / sum(a * a for a in xs)
    s2 = sum((c - b * a) ** 2 for a, c in zip(xs, ys)) / (len(xs) - 1)
    return round(b, 2), round(math.sqrt(s2 / sum(a * a for a in xs)), 2)


def market_ratings(xs):
    """Team ratings implied by closing lines (ridge least squares)."""
    r = defaultdict(float)
    for _ in range(250):
        num, den = defaultdict(float), defaultdict(lambda: 0.5)
        for g in xs:
            m = -g["close"] - (0 if g["neutral"] else 2.5)
            num[g["home"]] += m + r[g["away"]]; den[g["home"]] += 1
            num[g["away"]] += r[g["home"]] - m; den[g["away"]] += 1
        r = defaultdict(float, {t: num[t] / den[t] for t in num})
    mu = mean(r.values())
    return {t: v - mu for t, v in r.items()}


def ml_profit(ml, won): return ((ml / 100 if ml > 0 else 100 / -ml) if won else -1.0)


def log_picks(upcoming, rk, now_iso):
    """Keep the last pick made before each kickoff, so picks from this report can be graded as published."""
    log = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else {}
    for g in upcoming:
        if g["state"] == "pre":
            log[g["id"]] = dict(at=now_iso, away=g["away"], home=g["home"], date=g["date"], margin=round(g["margin"], 2),
                                line=g.get("close"))
    LOG.write_text(json.dumps(log, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return log


def build(now=None) -> dict:
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    games = load_games()
    model = Model()
    graded, upcoming, before, cur = replay(games, model)
    ranks = lambda r: {t: i for i, t in enumerate(sorted((t for t in r if model.div[t] == "FBS"), key=lambda t: -r[t]), 1)}
    rk_pre, rk_now = ranks(before["W00"]), ranks(cur)
    rk_at = {s: ranks(r) for s, r in before.items()}
    F = [g for g in graded if g["fbs"] and g.get("close") is not None]
    Z = [g for g in F if g["date"] > FROZEN]
    P = [g for g in F if g["slate"][0] == "P"]
    C = cardmod.load()
    log = log_picks(upcoming, rk_now, now.strftime("%Y-%m-%dT%H:%MZ"))
    wl = lambda xs: [sum(xs), len(xs) - sum(xs)]
    D: dict = {}

    # ---- records
    cw = lambda xs, k: [sum(c[k] is True for c in xs), sum(c[k] is False for c in xs)]
    favs = [g for g in F if g["close"] != 0]
    logged = [(g, log[g["id"]]) for g in graded if g["id"] in log]
    D["rec"] = dict(
        su=wl([hit(g) for g in graded]), fsu=wl([hit(g) for g in F]), fav=wl([(g["close"] < 0) == (act(g) > 0) for g in favs]),
        ats=spread(F), n=len(graded), mae=round(mae(F, lambda g: g["margin"]), 1), mmae=round(mae(F, lambda g: -g["close"]), 1),
        card_su=cw(C, "hit"), card_ats=cw(C, "ats_hit") + [sum(c["ats"] is not None and c["ats_hit"] is None and c["close"] is not None for c in C)],
        card_dis=cw([c for c in C if c["against"]], "hit"), rep_dis=wl([hit(g) for g in F if against(g)]),
        bowl=wl([hit(g) for g in P]), bowl_fav=wl([(g["close"] < 0) == (act(g) > 0) for g in P if g["close"]]), bowl_ats=spread(P),
        bowl_dis=wl([hit(g) for g in P if against(g)]),
        logged=wl([(l["margin"] > 0) == (act(g) > 0) for g, l in logged]))
    dogs = [g for g in F if against(g) and g.get("ml_home") and g.get("ml_away")]
    prof = [ml_profit(g["ml_home"] if g["margin"] > 0 else g["ml_away"], hit(g)) for g in dogs]
    D["rec"]["dog_roi"], D["rec"]["dog_n"] = round(100 * mean(prof), 1), len(prof)

    # ---- by week
    slates = defaultdict(list)
    for g in F:
        slates[g["slate"] if g["slate"][0] == "W" else "Bowls"].append(g)
    cweek = {w: [c for c in C if c["week"] == w] for w in range(3, 12)}
    D["weeks"] = []
    for s in sorted(slates, key=lambda s: (s == "Bowls", s)):
        xs = slates[s]
        n = None if s == "Bowls" else int(s[1:])
        D["weeks"].append(dict(
            lab="Bowls" if n is None else ("Titles" if n == 14 else f"Wk {n}"), n=len(xs), su=wl([hit(g) for g in xs]), ats=spread(xs),
            mae=round(mae(xs, lambda g: g["margin"]), 1), mmae=round(mae(xs, lambda g: -g["close"]), 1),
            card=(cw(cweek[n], "ats_hit") if n in cweek else None)))

    # ---- ahead of the market? six tests, 50% = no edge
    opened = [g for g in F if g.get("open") is not None]
    toward = lambda xs, line, model: wl([(g["close"] < line(g)) == (model(g) > 0) for g in xs if g["close"] != line(g) and model(g)])
    from_open = toward(opened, lambda g: g["open"], lambda g: g["margin"] + g["open"])
    timed = [c for c in C if c["line"] is not None and c["model"] is not None and c["close"] is not None and c["model"] != c["line"]]
    from_card = wl([(c["close"] < c["line"]) == (c["model"] < c["line"]) for c in timed if c["close"] != c["line"]])
    # published picks whose line then moved 3+ points, toward our number or away from it
    move = lambda c: (c["line"] - c["close"]) * (1 if c["line"] > c["model"] else -1)
    big = [c for c in timed if c["fbs"] and abs(move(c)) >= 3]
    ours = lambda c: c["home"] if c["model"] < c["line"] else c["away"]
    D["moves"] = dict(toward=sum(move(c) > 0 for c in big), away=sum(move(c) < 0 for c in big), rows=[
        dict(wk=c["week"], t=ours(c), o=c["away"] if ours(c) == c["home"] else c["home"], pts=abs(move(c)),
             a=c["line"] if ours(c) == c["home"] else -c["line"], b=c["close"] if ours(c) == c["home"] else -c["close"],
             score=f'{max(c["home_score"], c["away_score"])}–{min(c["home_score"], c["away_score"])}',
             won=(c["home_score"] > c["away_score"]) == (ours(c) == c["home"]),
             cov=(c["home_score"] - c["away_score"] + c["line"]) * (1 if ours(c) == c["home"] else -1) > 0)
        for c in sorted(big, key=lambda c: -move(c)) if move(c) > 0][:8])
    wk = lambda g: 15 if g["slate"][0] == "P" else int(g["slate"][1:])
    early = market_ratings([g for g in F if 6 <= wk(g) <= 9])
    late = market_ratings([g for g in F if wk(g) >= 12])
    mid = {t: v for t, v in before["W10"].items() if model.div[t] == "FBS"}
    mu = mean(mid.values())
    gap = {t: mid[t] - mu - early[t] for t in mid if t in early and t in late}
    came = wl([gap[t] * (late[t] - early[t]) > 0 for t in gap if abs(gap[t]) >= 5])
    a, z = spread(F), spread(Z)
    D["tests"] = [
        dict(t="Spread picks, published cards", s="Weeks 3–11, graded on the closing line", **share(*D["rec"]["card_ats"][:2])),
        dict(t="Spread picks, full replay", s="FBS games, today's model", **share(*a[:2])),
        dict(t="Spread picks since Oct 25", s="Replay with nothing tuned afterward", **share(*z[:2])),
        dict(t="Line moved our way from the opener", s="Openers are often days older than our ratings", **share(*from_open)),
        dict(t="Line moved our way after the card", s="Same moment for both: the fair version", **share(*from_card)),
        dict(t="Market came around on a team", s="5+ point rating gaps at Nov 1, checked after Nov 15", **share(*came)),
    ]
    D["blend"] = dict(season=slope([g["margin"] + g["close"] for g in F], [act(g) + g["close"] for g in F]),
                      opener=slope([g["margin"] + g["open"] for g in opened], [act(g) + g["open"] for g in opened]))

    # ---- calls against the market that won
    pub = {(c["away"], c["home"]): c for c in C}
    calls = []
    for g in F:
        c = pub.get((g["away"], g["home"])) if wk(g) in range(3, 12) else None
        live = log.get(g["id"])
        if c:
            ok = c["against"] and c["hit"] and c["close"] and (c["pick"] == c["home"]) == (c["close"] > 0)
            src, prob = "card", c["wp"]
        elif live:
            ok, src, prob = against(g) and hit(g) and (live["margin"] > 0) == (g["margin"] > 0), "report", None
        else:
            ok, src, prob = against(g) and hit(g), "replay", None
        if ok:
            win, lose = (g["home"], g["away"]) if act(g) > 0 else (g["away"], g["home"])
            calls.append(dict(d=f"{eastern(g['date']):%b} {eastern(g['date']).day}", w=win, l=lose, ws=max(g["home_score"], g["away_score"]),
                              ls=min(g["home_score"], g["away_score"]), pts=abs(g["close"]), src=src))
    calls.sort(key=lambda c: (c["src"] == "replay", -c["pts"]))
    D["calls"] = [c for c in calls if c["src"] != "replay"][:8] + [c for c in calls if c["src"] == "replay" and c["pts"] >= 4][:8]

    # ---- teams
    T = defaultdict(list)
    for g in F:
        for s, sg in (("home", 1), ("away", -1)):
            c, e = act(g) + g["close"], g["margin"] + g["close"]
            T[g[s]].append((sg * (act(g) - g["margin"]), sg * c, None if c == 0 or e == 0 else (c > 0) == (e > 0)))
    teams = [dict(t=t, n=len(x), vm=round(mean(y[0] for y in x), 1), vk=round(mean(y[1] for y in x), 1),
                  w=sum(y[2] is True for y in x), l=sum(y[2] is False for y in x), pre=rk_pre[t], now=rk_now[t]) for t, x in T.items()]
    D["best"] = sorted(teams, key=lambda r: (-(r["w"] - r["l"]), -abs(r["vk"])))[:6]
    D["worst"] = sorted(teams, key=lambda r: (r["w"] - r["l"], -abs(r["vk"])))[:6]
    team = {r["t"]: r for r in teams}
    card_team = lambda t: cw([c for c in C if t in (c["away"], c["home"]) and c["ats"]], "ats_hit")

    # ---- probabilities
    D["cal"] = []
    for lo, hi in ((50, 60), (60, 70), (70, 80), (80, 90), (90, 101)):
        x = [(win_prob(abs(g["margin"])), hit(g)) for g in F if lo <= 100 * win_prob(abs(g["margin"])) < hi]
        if x:
            D["cal"].append(dict(b=f"{lo}–{min(hi, 100)}%", n=len(x), said=round(100 * mean(a for a, _ in x)), won=round(100 * mean(b for _, b in x))))
    loss = lambda s: -mean(math.log(max(1e-9, 0.5 * (1 + math.erf((1 if act(g) > 0 else -1) * g["margin"] / (s * math.sqrt(2)))))) for g in F)
    third = [("Weeks 0–4", [g for g in F if wk(g) <= 4]), ("Weeks 5–9", [g for g in F if 5 <= wk(g) <= 9]), ("Week 10 on", [g for g in F if wk(g) >= 10])]
    D["thirds"] = [dict(t=t, n=len(x), ats=spread(x), sl=slope([g["margin"] for g in x], [act(g) for g in x])[0],
                        msl=slope([-g["close"] for g in x], [act(g) for g in x])[0],
                        gap=round(mae(x, lambda g: g["margin"]) - mae(x, lambda g: -g["close"]), 1)) for t, x in third]
    D["sigma"] = min(range(12, 27), key=loss)
    locks = [g for g in F if win_prob(abs(g["margin"])) >= 0.9]
    D["locks"] = wl([hit(g) for g in locks])
    D["lock_said"] = round(100 * mean(win_prob(abs(g["margin"])) for g in locks))

    # ---- conferences, non-conference FBS games
    conf = defaultdict(list)
    for g in F:
        if model.conf[g["home"]] != model.conf[g["away"]]:
            for s, sg in (("home", 1), ("away", -1)):
                conf[model.conf[g[s]]].append((sg * (act(g) - g["margin"]), sg * (act(g) + g["close"])))
    D["conf"] = sorted((dict(c=c, n=len(x), vm=round(mean(y[0] for y in x), 1), se=round(st.stdev(y[0] for y in x) / math.sqrt(len(x)), 1),
                             vk=round(mean(y[1] for y in x), 1), w=sum(y[1] > 0 for y in x), l=sum(y[1] < 0 for y in x))
                        for c, x in conf.items() if len(x) >= 20 and c != "Independent"), key=lambda r: -r["vm"])

    # ---- market-wide trends
    home = [g for g in F if not g["neutral"]]
    tot = [(g["home_score"] + g["away_score"], g["total"]) for g in F if g.get("total")]
    tr = [("Favorites", spread(F, side=lambda g: -g["close"])), ("Home teams", spread(home, side=lambda g: 1)),
          ("Home underdogs", spread([g for g in home if g["close"] > 0], side=lambda g: 1)),
          ("Road underdogs", spread([g for g in home if g["close"] < 0], side=lambda g: -1)),
          ("21-point favorites", spread([g for g in F if abs(g["close"]) >= 21], side=lambda g: -g["close"])),
          ("Follow a 3+ point line move", spread([g for g in opened if abs(g["open"] - g["close"]) >= 3], side=lambda g: g["open"] - g["close"])),
          ("Overs", [sum(a > b for a, b in tot), sum(a < b for a, b in tot), sum(a == b for a, b in tot)])]
    D["market"] = [dict(t=t, r=r, p=share(r[0], r[1])["p"], z=round(zscore(r[0], r[1]), 1)) for t, r in tr]

    # ---- rankings
    D["top"] = [dict(r=i, t=t, c=model.conf[t], v=round(cur[t], 1), pre=rk_pre[t]) for t, i in rk_now.items() if i <= 25]
    mv = sorted(rk_now, key=lambda t: rk_now[t] - rk_pre[t])
    D["short"] = [dict(a=g["away"], h=g["home"], an=g["short"]["away"], hn=g["short"]["home"]) for g in graded if g.get("short")]
    D["short_max"] = model.weights["bowl_missing_max"]
    D["up"] = [dict(t=t, a=rk_pre[t], b=rk_now[t]) for t in mv[:6]]
    D["down"] = [dict(t=t, a=rk_pre[t], b=rk_now[t]) for t in mv[::-1][:6]]

    # ---- playoff and bowls
    row = lambda g: dict(
        id=g["id"], d=g["date"], day=f"{eastern(g['date']):%a %b} {eastern(g['date']).day}", a=g["away"], h=g["home"], as_=g["away_score"], hs=g["home_score"],
        note=g["note"].replace("College Football Playoff", "CFP"), pick=g["home"] if g["margin"] > 0 else g["away"], by=round(abs(g["margin"]), 1),
        wp=round(100 * win_prob(abs(g["margin"]))), close=g.get("close"),
        ark=rk_at.get(g["slate"], rk_now).get(g["away"]), hrk=rk_at.get(g["slate"], rk_now).get(g["home"]),
        dis=g.get("close") is not None and against(g))
    D["next"] = [dict(row(g), live=g["state"] == "in", ark=rk_now.get(g["away"]), hrk=rk_now.get(g["home"]))
                 for g in sorted(upcoming, key=lambda g: g["date"]) if g["fbs"]]
    full = lambda g: dict(row(g), hit=hit(g), ah=None if act(g) + g["close"] == 0 or g["margin"] + g["close"] == 0 else (act(g) + g["close"] > 0) == (g["margin"] + g["close"] > 0))
    D["games"] = [dict(full(g), w=("Bowl" if g["slate"][0] == "P" else f"Wk {wk(g)}")) for g in sorted(F, key=lambda g: g["date"], reverse=True)]
    cut = (now - timedelta(hours=28)).strftime("%Y-%m-%dT%H:%M")
    D["fresh"] = [full(g) for g in sorted(P, key=lambda g: g["date"]) if g["date"] > cut]
    title = [g for g in games if "National Championship" in g["note"] and "Semifinal" not in g["note"]]
    D["title"] = title[0] if title else None
    D["done"] = bool(title and title[0]["state"] == "post")
    # semifinal and title slots with teams still to be decided
    D["tbd"] = [dict(has=next((t for t in (g["home"], g["away"]) if t != "TBD"), ""), day=f"{eastern(g['date']):%a %b} {eastern(g['date']).day}", note=g["note"].replace("College Football Playoff", "CFP"))
                for g in sorted(games, key=lambda g: g["date"]) if "TBD" in (g["home"], g["away"]) and g["state"] == "pre"]

    # ---- facts the story uses
    titles = [g for g in F if g["slate"] == "W14"]
    ucla = {f"{g['away']}@{g['home']}": g for g in F}
    D["facts"] = dict(
        wake=team["Wake Forest"], wake_card=card_team("Wake Forest"), ucla=team["UCLA"], ucla_card=card_team("UCLA"),
        ucla_mkt=sorted(early, key=lambda t: -early[t]).index("UCLA") + 1,
        ucla_mich=round(100 * win_prob(abs(ucla["UCLA@Michigan"]["margin"]))),
        title_su=wl([hit(g) for g in titles]), title_fav=wl([(g["close"] < 0) == (act(g) > 0) for g in titles]),
        title_mae=[round(mae(titles, lambda g: g["margin"]), 1), round(mae(titles, lambda g: -g["close"]), 1)],
        wk9=[cw(cweek[9], "ats_hit"), cw([c for c in cweek[9] if c["against"]], "hit")],
        bowl_dogs=[c for c in calls if any(g["slate"][0] == "P" and {g["home"], g["away"]} == {c["w"], c["l"]} for g in P)],
        early_cards=cw([c for c in C if c["week"] in (3, 4)], "ats_hit"))
    et = now - timedelta(hours=5)
    mt = now - timedelta(hours=7)
    D["asof"] = f"{mt:%B} {mt.day}, {mt:%Y}, {mt.hour % 12 or 12}:{mt:%M} {'am' if mt.hour < 12 else 'pm'} Mountain"
    return D
