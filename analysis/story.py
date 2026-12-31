"""The written highlights, misses and lessons. Numbers come from stats.build(); game facts are fixed history."""
from __future__ import annotations


def r(x): return "–".join(str(v) for v in (x if len(x) < 3 or x[2] else x[:2]))
def pct(x): return round(100 * x[0] / max(1, x[0] + x[1]))


def highlights(D):
    f, rec = D["facts"], D["rec"]
    w, u = f["wake"], f["ucla"]
    out = [
        dict(t="Wake Forest, all season", src="card", p=
             f"Our spread side went {r(f['wake_card'])} in Wake Forest games on the published cards. The Deacons beat the closing line by "
             f"{w['vk']:.0f} points a game, won the ACC, and climbed from #{w['pre']} in our preseason ratings to #{w['now']}."),
        dict(t="UCLA over Oregon, 17–15", src="card", p=
             f"The biggest upset on any published card: a 10-point underdog on the road. Our spread side went {r(f['ucla_card'])} in UCLA games "
             "on the published cards, before it all came apart in late November."),
        dict(t="Underdogs on Nov 14", src="card", p=
             "Texas 22–21 at LSU, Oklahoma 24–17 over Ole Miss, Texas Tech 52–27 at Oklahoma State. The market had the other team "
             "in all three when the card went out. That card went 6–5 against the market overall."),
        dict(t="Championship weekend", src="replay", p=
             f"Picked {f['title_su'][0]} of 10 title-game winners to the market's {f['title_fav'][0]}, and missed the margin by "
             f"{f['title_mae'][0]} points a game to its {f['title_mae'][1]}. One of the few slates where we out-predicted the closing line."),
    ]
    dogs = f["bowl_dogs"][:3]
    if len(dogs) >= 2:
        names = [f"{c['w']} {c['ws']}–{c['ls']} over {c['l']}" for c in dogs]
        out.append(dict(t="Bowl underdogs that won", src="replay", p=
                        f"{', '.join(names[:-1])} and {names[-1]} were all model picks the market had losing. "
                        f"All bowl picks against the market: {r(rec['bowl_dis'])}."))
    return out


def misses(D):
    f, rec = D["facts"], D["rec"]
    wk9 = next(w for w in D["weeks"] if w["lab"] == "Wk 9")
    conf = {c["c"]: c for c in D["conf"]}
    return [
        dict(t="UCLA at #1", src="card", p=
             f"We ranked the Bruins #1 on two straight cards while closing lines rated them about #{f['ucla_mkt']}. Then they lost at Michigan as our "
             f"{f['ucla_mich']}% pick, lost 45–10 at home to USC and lost the Big Ten title game. They're #{f['ucla']['now']} now."),
        dict(t="Betting against the market", src="card", p=
             f"When a published card took the underdog to win, it went {r(rec['card_dis'])}. Across the whole replay it's {r(rec['rep_dis'])} in FBS "
             f"games. One unit on each at the closing moneyline would have lost {abs(rec['dog_roi']):.0f}%." if rec["dog_roi"] < 0 else
             f"When a published card took the underdog to win, it went {r(rec['card_dis'])}. Across the whole replay it's {r(rec['rep_dis'])} in FBS games."),
        dict(t="Week 9", src="card", p=
             f"The worst card of the year: {f['wk9'][0][0]}–{f['wk9'][0][1]}–2 against the spread and {r(f['wk9'][1])} against the market. The replay's average miss "
             f"that week was {wk9['mae']} points to the market's {wk9['mmae']}."),
        dict(t="Near-locks that weren't", src="replay", p=
             f"FBS picks at 90% or higher should win {D['lock_said']}% of the time. They won {pct(D['locks'])}% ({r(D['locks'])}). Temple beat Memphis (98%), "
             "Western Michigan beat Michigan 13–12 (97%), and Georgia Tech beat Clemson 20–6 (95%)."),
        dict(t="Too high on the MAC and Big Ten", src="replay", p=
             f"In non-conference FBS games, MAC teams finished {abs(conf['MAC']['vm']):.0f} points a game worse than we projected and Big Ten teams "
             f"{abs(conf['Big Ten']['vm']):.0f} worse. Big 12 and SEC teams beat us by about {conf['Big 12']['vm']:.0f}. The market's misses were smaller in three of those four."
             if sum(abs(conf[c]["vk"]) < abs(conf[c]["vm"]) for c in ("MAC", "Big Ten", "Big 12", "SEC")) == 3 else
             f"In non-conference FBS games, MAC teams finished {abs(conf['MAC']['vm']):.0f} points a game worse than we projected and Big Ten teams "
             f"{abs(conf['Big Ten']['vm']):.0f} worse. Big 12 and SEC teams beat us by about {conf['Big 12']['vm']:.0f}."),
    ]


def verdict(D):
    b, se = D["blend"]["season"]
    o, _ = D["blend"]["opener"]
    card = D["tests"][4]
    sig = b - 1.96 * se > 0
    if sig:
        return ("Some edge showing", f"Knowing our number improves on the closing line by a measurable amount (weight {b:.2f} ± {se:.2f}).")
    return ("In spots, not overall",
            f"Once you know the closing line, our number adds almost nothing: the best blend gives it {max(0, b) * 100:.0f}% of the weight, give or take "
            f"{se * 100:.0f}. Against opening lines it earns {o * 100:.0f}%. After a card went out, the line moved our way {card['p']:.0f}% of the time it moved, "
            "a lean that could still be luck.")


def lessons(D):
    t0, t1, t2 = D["thirds"]
    e = D["facts"]["early_cards"]
    return [
        dict(t="Our numbers run too confident", p=
             f"Win odds assume game scores scatter by 14 points around our margin. This season's FBS results fit {D['sigma']} better. "
             + ("Every group above 60% won less often than we said." if all(c["won"] < c["said"] for c in D["cal"][1:]) else
                "Most groups above 60% won less often than we said.")),
        dict(t="Ratings spread too far apart after September", p=
             f"Through Week 4, actual margins ran {t0['sl']:.2f} times our predicted ones. In Weeks 5–9 that fell to {t1['sl']:.2f}, and since Week 10 it's {t2['sl']:.2f}. "
             f"The market held near 1.0 throughout ({t0['msl']:.2f}, {t1['msl']:.2f}, {t2['msl']:.2f})."),
        dict(t="The strong September is partly hindsight", p=
             f"The replay went {r(t0['ats'])} against the spread through Week 4, but the cards actually published in Weeks 3–4 went {r(e)}. The replay uses "
             "rosters and settings chosen later, so trust the results after Oct 25 most."),
        dict(t="No betting angle in the market", p=
             "Favorites, home teams, underdogs, totals and following line moves all land close enough to 50% to be chance."
             if max(abs(m["z"]) for m in D["market"]) < 2 else
             "One group below is far enough from 50% to notice, but with seven checked, that can happen by chance."),
    ]


def changes(D):
    return [
        f"Widen the scatter in the win odds from 14 to about {D['sigma']} points. The picks stay the same and the percentages get honest.",
        "Pull ratings back toward the middle as results pile up, so late-season margins stop running about 25% too wide.",
        "Add a cross-conference check, so a conference can't lift itself by playing itself.",
        "Keep publishing picks before kickoff. The only fair test is the one that can't be tuned afterward.",
    ]


def worst_note(D):
    t = D["worst"][0]
    way = "better than" if t["vm"] > 0 and t["vk"] > 0 else "worse than" if t["vm"] < 0 and t["vk"] < 0 else None
    tail = f" {t['t']} finished {way} both our number and the closing line on average." if way else ""
    return f"Our side lost {t['l']} of {t['w'] + t['l']} {t['t']} games.{tail}"
