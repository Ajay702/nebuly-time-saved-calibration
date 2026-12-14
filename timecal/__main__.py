"""Command line.

    python3 -m timecal calibrate --tasks tasks.csv --labels timed.csv --teams teams.csv [--out out/]
    python3 -m timecal example [--out examples/]     # writes a small synthetic org in that format

tasks.csv : id, class, team, raw_minutes          (one row per interaction; raw_minutes = the uncalibrated estimate)
timed.csv : id, lo_minutes, hi_minutes            (a human timing as a range; leave an end blank if open,
                                                   or give the same number twice for an exact time)
teams.csv : team, hourly_rate, ai_spend           (per period)

Writes out/tasks_calibrated.csv (per task: calibrated mean, median, 80% range) and out/summary.json (fit, hours,
value and ROI p10/p50/p90 per team and overall, and the next tasks worth timing).
"""
import argparse
import csv
import json
import math
import os
import random

from . import active, censored, conformal, roi, stats, synth


def _read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def _num(v):
    v = (v or "").strip()
    return float(v) if v else None


def calibrate(args):
    tasks = _read(args.tasks)
    timed = {r["id"]: r for r in _read(args.labels)}
    teams = {r["team"]: r for r in _read(args.teams)}
    classes = {}
    for t in tasks:
        c = classes.setdefault(t["class"], {"name": t["class"], "team": t["team"], "raw": [], "ids": []})
        c["raw"].append(float(t["raw_minutes"]))
        c["ids"].append(t["id"])
    org = {"classes": list(classes.values()),
           "rates": {k: float(v["hourly_rate"]) for k, v in teams.items()},
           "spend": {k: float(v["ai_spend"]) for k, v in teams.items()}}
    cx = {c["name"]: stats.mean(math.log(r) for r in c["raw"]) for c in org["classes"]}
    x0 = stats.mean(cx.values())
    names = [c["name"] for c in org["classes"]]
    by_id = {t["id"]: t for t in tasks}
    labels = []
    for tid, r in timed.items():
        t = by_id.get(tid)
        if t is None:
            raise SystemExit(f"timed task {tid!r} is not in {args.tasks}")
        labels.append(censored.Label(float(t["raw_minutes"]), t["class"], _num(r["lo_minutes"]), _num(r["hi_minutes"])))
    if len(labels) < 10:
        raise SystemExit("need at least 10 timed tasks")

    def fit_fn(labs):
        return censored.fit(labs, names, class_x=cx, x0=x0)

    conf = conformal.calibrate(labels, fit_fn, seed=args.seed)
    fit = conf.fit
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "tasks_calibrated.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "class", "team", "raw_minutes", "calibrated_mean", "calibrated_median", "lo80", "hi80"])
        for t in tasks:
            raw = float(t["raw_minutes"])
            lo, med, hi = conf.interval(raw, t["class"], 0.8)
            w.writerow([t["id"], t["class"], t["team"], raw, round(fit.mean_minutes(raw, t["class"]), 1), round(med, 1),
                        round(lo, 1), round(hi, 1)])
    band = roi.propagate(fit, org, draws=args.draws, seed=args.seed)
    members = roi.bin_members(org, fit)
    timed_ids = set(timed)
    room, pools = {}, {}
    for p, bins in enumerate(members):
        for j, idx in enumerate(bins):
            free = [i for i in idx if org["classes"][p]["ids"][i] not in timed_ids]
            room[(p, j)] = len(free)
            pools[(p, j)] = free
    rng = random.Random(args.seed)
    nxt = []
    for p, j, share in active.select(fit, org, args.next, synth.LOG_CUTS if args.cuts is None else
                                     [math.log(float(c)) for c in args.cuts.split(",")], room):
        i = rng.choice(pools[(p, j)])
        pools[(p, j)].remove(i)
        c = org["classes"][p]
        nxt.append({"id": c["ids"][i], "class": c["name"], "team": c["team"], "raw_minutes": c["raw"][i],
                    "variance_share": round(share, 4)})
    summary = {"timed_tasks": len(labels), "interactions": len(tasks),
               "fit": {"within_slope_b": fit.b, "between_slope_c": fit.c, "sigma": fit.sigma, "tau": fit.tau},
               "roi": band, "next_to_time": nxt}
    with open(os.path.join(args.out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    t = band["Total"]
    print(f"{len(labels)} timed tasks, {len(tasks)} interactions")
    print(f"hours returned p10/p50/p90: {t['hours']['p10']:,.0f} / {t['hours']['p50']:,.0f} / {t['hours']['p90']:,.0f}")
    print(f"ROI            p10/p50/p90: {t['roi']['p10']:.1f}x / {t['roi']['p50']:.1f}x / {t['roi']['p90']:.1f}x")
    print("time next:", ", ".join(n["id"] for n in nxt))
    print("wrote", os.path.join(args.out, "tasks_calibrated.csv"), "and summary.json")


def example(args):
    org = synth.make_org(42, n=4000)
    os.makedirs(args.out, exist_ok=True)
    rows, k = [], 0
    for c in org["classes"]:
        for raw, true in zip(c["raw"], c["true"]):
            rows.append((f"t{k:05d}", c["name"], c["team"], raw, true))
            k += 1
    with open(os.path.join(args.out, "tasks.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "class", "team", "raw_minutes"])
        w.writerows(r[:4] for r in rows)
    with open(os.path.join(args.out, "timed.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "lo_minutes", "hi_minutes"])
        for r in random.Random(1).sample(rows, 50):
            lo, hi = synth.bucket(r[4])
            w.writerow([r[0], lo or "", hi or ""])
    with open(os.path.join(args.out, "teams.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["team", "hourly_rate", "ai_spend"])
        for t in sorted(org["rates"]):
            w.writerow([t, org["rates"][t], round(org["spend"][t] / 5, 2)])  # a 4,000-interaction org: a fifth of the seats
    print("wrote", args.out)


def main():
    ap = argparse.ArgumentParser(prog="timecal")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calibrate")
    c.add_argument("--tasks", required=True)
    c.add_argument("--labels", required=True)
    c.add_argument("--teams", required=True)
    c.add_argument("--out", default="out")
    c.add_argument("--next", type=int, default=10)
    c.add_argument("--cuts", help="comma-separated minute boundaries of the ranges people time in (default 5,15,...,480)")
    c.add_argument("--draws", type=int, default=2000)
    c.add_argument("--seed", type=int, default=0)
    e = sub.add_parser("example")
    e.add_argument("--out", default="examples")
    a = ap.parse_args()
    (calibrate if a.cmd == "calibrate" else example)(a)


if __name__ == "__main__":
    main()
