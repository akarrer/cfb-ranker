"""Walk-forward replay: before each slate, rate every team from earlier results only, then predict."""
from __future__ import annotations

import contextlib
import io
import math
from datetime import datetime, timedelta

from cfb_ranker import bowls, cli, loaders, ranker, results as resmod

from .data import eastern

SIGMA = 14.0


def win_prob(margin: float) -> float:
    return 0.5 * (1 + math.erf(margin / (SIGMA * math.sqrt(2))))


def slate_of(g: dict) -> str:
    """Regular season: ESPN week (week 0 split out). Postseason: one slate per Eastern day."""
    et = eastern(g["date"])
    if g["post"] or g["week"] >= 15:
        day = et - timedelta(hours=5)  # a midnight kickoff belongs to the night before
        return f"P{day:%Y%m%d}"
    if g["week"] == 1 and et < datetime(2026, 9, 1):
        return "W00"
    return f"W{g['week']:02d}"


class Model:
    """Loads rosters once; `rate(results, week)` returns {team: rating}."""

    def __init__(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.teams = cli._load_teams(refresh=False)
            self.games, self.returning = cli._apply_optional_inputs(self.teams)
        self.names = [t.name for t in self.teams]
        self.div = {t.name: t.division for t in self.teams}
        self.conf = {t.name: t.conference for t in self.teams}
        self.weights = {**ranker.DEFAULT_WEIGHTS, **cli._load_weights()}
        self._base: dict = {}

    def base(self, week: int) -> dict[str, float]:
        """Ratings before any results. Only the week's weights change them, so cache on those."""
        w = self.weights
        key = (round(ranker.talent_shift(week, w), 4), round(ranker.sos_weight_factor(week, w), 4))
        if key not in self._base:
            ts = ranker.rank(self.teams, w, games=self.games, returning=self.returning, week=week,
                             log=lambda *_: None)
            self._base[key] = {t.name: t.rating for t in ts}
        return self._base[key]

    def rate(self, results: list[dict], week: int) -> dict[str, float]:
        w = self.weights
        return resmod.apply_results(self.base(week), results, k=w["results_k"], mov_cap=w["results_mov_cap"],
                                    wl_k=w["results_wl_k"], sigma=w["results_sigma"], loss_mult=w["results_loss_mult"])[0]


def resolve(games: list[dict], names: list[str]) -> None:
    for g, (h, a) in zip(games, loaders.match_games_to_ea([(g["home"], g["away"]) for g in games], names)):
        g["home"], g["away"] = h, a
    loaders.apply_result_overrides(games, cli.INPUT / "result_overrides.csv", log=lambda *_: None)


def predict(g: dict, r: dict) -> float | None:
    if g["home"] not in r or g["away"] not in r:
        return None
    return r[g["home"]] - r[g["away"]] + (0.0 if g["neutral"] else resmod.HFA)


def replay(games: list[dict], model: Model):
    """Returns (graded games, upcoming games, {slate: ratings before it}, ratings now)."""
    resolve(games, model.names)
    finals = [g for g in games if g["state"] == "post" and g["home_score"] is not None and g["away_score"] is not None]
    # every game is still predicted and graded; short-handed bowls just don't move the ratings
    fbs = {t for t, d in model.div.items() if d == "FBS"}
    short = bowls.short_handed(finals, fbs, model.weights["bowl_missing_max"], cli.RAW)
    for g in finals:
        g["short"] = short.get(g["id"])
    counted = [g for g in finals if not g["short"]]
    slates: dict[str, list] = {}
    for g in games:
        g["slate"] = slate_of(g)
        slates.setdefault(g["slate"], []).append(g)
    before, graded, upcoming = {}, [], []
    wk = lambda s: 15 if s[0] == "P" else int(s[1:])
    now = model.rate(counted, 15)
    for s in sorted(slates, key=lambda s: min(g["date"] for g in slates[s])):
        start = min(g["date"] for g in slates[s])
        prior = [g for g in counted if g["date"] < start]
        r = before[s] = model.rate(prior, wk(s))
        for g in slates[s]:
            m = predict(g, r)
            if m is None:
                continue
            g["margin"] = m
            g["fbs"] = model.div[g["home"]] == "FBS" and model.div[g["away"]] == "FBS"
            (graded if g in finals else upcoming).append(g)
    return graded, upcoming, before, now
