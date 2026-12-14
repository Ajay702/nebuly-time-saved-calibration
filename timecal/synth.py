"""Synthetic enterprise: one month of AI usage with true task times known by construction.

40 task classes (the AEI tasks in data/aei_tasks.json, eight per team). For each simulated org:
  * the class's true mean time is the AEI public mean times exp(delta_c), delta_c ~ N(0, 0.35^2): every org differs
    from the public average, and that difference is what calibration has to find;
  * a task's true log-time varies around its class by N(0, 0.6^2);
  * the raw judge is compressed and biased, as published (Anthropic: compressed; METR: usually too long):
        log raw = log 30 + 0.5 * (log true - log 30) + 0.25 + v_c + e,   v_c ~ N(0, 0.3^2), e ~ N(0, 0.35^2)
    v_c is a per-class error shared by every task in the class, so it does not average away;
  * a human timing is reported only as a range (timesheet-style buckets in LABEL_CUTS).
"""
import math
import random

from . import aei

N_INTERACTIONS = 20000
LABEL_CUTS = [5, 15, 30, 60, 120, 240, 480]  # minutes
LOG_CUTS = [math.log(c) for c in LABEL_CUTS]
RATES = {"Engineering": 95.0, "Data & analytics": 85.0, "Marketing & sales": 70.0, "Finance & legal": 90.0,
         "Operations & support": 48.0}
SEATS = {"Engineering": 450, "Data & analytics": 180, "Marketing & sales": 300, "Finance & legal": 170,
         "Operations & support": 400}
SEAT_COST = 60.0        # $/seat/month
USAGE_COST = 0.25       # $/interaction (tokens)
JUDGE = {"pivot": math.log(30.0), "slope": 0.5, "bias": 0.25, "class_sd": 0.3, "noise_sd": 0.35}
WITHIN_SD = 0.6
ORG_SHIFT_SD = 0.35


def bucket(minutes):
    """Timesheet range that contains `minutes`, as (lo, hi) minutes with None for an open end."""
    lo = None
    for c in LABEL_CUTS:
        if minutes < c:
            return (lo, c)
        lo = c
    return (lo, None)


def make_org(seed, n=N_INTERACTIONS, tasks=None):
    rng = random.Random(seed)
    tasks = tasks or aei.load()
    weights = [math.exp(rng.gauss(0, 1.0)) for _ in tasks]
    tot = sum(weights)
    counts = [max(20, int(round(n * w / tot))) for w in weights]
    classes = []
    for t, k in zip(tasks, counts):
        delta = rng.gauss(0, ORG_SHIFT_SD)
        true_mean = t["mean"] * 60.0 * math.exp(delta)
        m = math.log(true_mean) - 0.5 * WITHIN_SD ** 2
        v = rng.gauss(0, JUDGE["class_sd"])
        true, raw = [], []
        for _ in range(k):
            y = rng.gauss(m, WITHIN_SD)
            r = JUDGE["pivot"] + JUDGE["slope"] * (y - JUDGE["pivot"]) + JUDGE["bias"] + v + rng.gauss(0, JUDGE["noise_sd"])
            true.append(math.exp(y))
            raw.append(max(1.0, round(math.exp(r))))   # judges answer in whole minutes
        classes.append({"name": t["task"], "team": t["team"], "raw": raw, "true": true,
                        "aei": {"mean": t["mean"] * 60, "lo": t["lo"] * 60, "hi": t["hi"] * 60},
                        "true_class_mean": true_mean})
    spend = {team: SEATS[team] * SEAT_COST for team in RATES}
    for c in classes:
        spend[c["team"]] += USAGE_COST * len(c["raw"])
    return {"seed": seed, "classes": classes, "rates": dict(RATES), "spend": spend}


def true_totals(org):
    """Realised hours, value and ROI by team and in total (what an oracle would report)."""
    return _totals(org, lambda c: sum(c["true"]))


def raw_totals(org):
    return _totals(org, lambda c: sum(c["raw"]))


def flat_totals(org, minutes=15.0):
    return _totals(org, lambda c: minutes * len(c["raw"]))


def _totals(org, minutes_of):
    out = {}
    for c in org["classes"]:
        team = out.setdefault(c["team"], {"minutes": 0.0})
        team["minutes"] += minutes_of(c)
    res = {}
    tot_h = tot_v = tot_s = 0.0
    for team, d in out.items():
        h = d["minutes"] / 60.0
        s = org["spend"][team]
        v = h * org["rates"][team] - s
        res[team] = {"hours": h, "value": v, "roi": v / s}
        tot_h += h; tot_v += v; tot_s += s
    res["Total"] = {"hours": tot_h, "value": tot_v, "roi": tot_v / tot_s}
    return res
