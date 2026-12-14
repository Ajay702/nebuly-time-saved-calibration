"""Evaluation harness. Writes results/metrics.json (headline numbers) and results/report.json (everything the UI draws).

    python3 -m timecal.eval            # full run (about 15 minutes, no model calls: judge answers are cached)
    python3 -m timecal.eval --quick    # small seeds/repeats, used by the check command; writes results/quick/

Parts:
  1. SWE-bench Verified, 5-fold CV: raw judge vs bucket truth, calibration with 25/50/100 labels, interval coverage.
  2. Synthetic enterprise, 200 orgs: calibrated ROI p10-p90 vs the true ROI, against naive independent-error bands.
  3. Active labelling vs random: labels needed to halve the ROI interval.
  4. One worked org for the UI: headline ROI, per-team table, AEI public-prior check, the next tasks to time.
"""
import json
import math
import os
import random
import sys
import time

from . import active, censored, conformal, judge, roi, stats, swebench, synth
from .llm import ROOT

LEVELS = (0.8, 0.95)


# ---- 1. SWE-bench --------------------------------------------------------------------------------------------------

def _labels(tasks, raw):
    out = []
    for t, r in zip(tasks, raw):
        _, lo, hi = swebench.BUCKETS[swebench.BUCKET_INDEX[t["bucket"]]]
        out.append(censored.Label(r, t["repo"], lo, hi))
    return out


def _point_metrics(pred_minutes, tasks):
    b = [swebench.bucket_of(p) == swebench.BUCKET_INDEX[t["bucket"]] for p, t in zip(pred_minutes, tasks)]
    e = [abs(math.log(p) - math.log(swebench.REPRESENTATIVE[swebench.BUCKET_INDEX[t["bucket"]]]))
         for p, t in zip(pred_minutes, tasks)]
    return b, e


def swebench_eval(quick):
    tasks = swebench.load()
    raw, src = judge.estimates(tasks)
    labels = _labels(tasks, raw)
    classes = sorted({t["repo"] for t in tasks})
    cx = {}
    for t, r in zip(tasks, raw):
        cx.setdefault(t["repo"], []).append(math.log(r))
    cx = {k: stats.mean(v) for k, v in cx.items()}
    x0 = stats.mean(math.log(r) for r in raw)

    def fit_fn(labs):
        return censored.fit(labs, classes, class_x=cx, x0=x0)

    # raw judge vs truth
    by_bucket = []
    for i, (name, lo, hi) in enumerate(swebench.BUCKETS):
        v = sorted(r for r, t in zip(raw, tasks) if t["bucket"] == name)
        by_bucket.append({"bucket": swebench.SHORT[i], "lo": lo, "hi": hi, "n": len(v),
                          "p10": stats.quantile(v, 0.1), "p50": stats.quantile(v, 0.5), "p90": stats.quantile(v, 0.9)})
    first3 = by_bucket[:3]
    compression = (math.log(first3[2]["p50"]) - math.log(first3[0]["p50"])) / \
                  (math.log(swebench.REPRESENTATIVE[2]) - math.log(swebench.REPRESENTATIVE[0]))
    pooled = [censored.Label(r, "all", *swebench.BUCKETS[swebench.BUCKET_INDEX[t["bucket"]]][1:])
              for r, t in zip(raw, tasks)]
    slope_raw = censored.fit(pooled, tau=0.03).b

    # 5-fold CV
    rng = random.Random(11)
    order = list(range(len(tasks)))
    rng.shuffle(order)
    folds = [order[i::5] for i in range(5)]
    sizes = [25, 50, 100]
    repeats = 2 if quick else 12
    acc = {n: {} for n in sizes}   # n -> task -> list of per-repeat dicts
    for fi, test in enumerate(folds):
        pool = [i for i in order if i not in set(test)]
        for n in sizes:
            for rep in range(repeats):
                r2 = random.Random(1000 * fi + 10 * n + rep)
                train = r2.sample(pool, n)
                conf = conformal.calibrate([labels[i] for i in train], fit_fn, seed=rep)
                for i in test:
                    lab = labels[i]
                    m, sd = conf.fit.predictive(raw[i], lab.cls)
                    rec = {"pred": math.exp(m)}
                    for lvl in LEVELS:
                        for mond in (False, True):
                            q = conf.q(lvl, lab.cls if mond else None)
                            pl, pu = m - q * sd, m + q * sd
                            ins, ov, ex = conformal.coverage_terms(lab.lo, lab.hi, pl, pu, m, sd)
                            key = f"{int(lvl * 100)}{'m' if mond else ''}"
                            rec[key] = (ins, ov, ex, math.exp(pu - pl))
                    acc[n].setdefault(i, []).append(rec)

    def summarise(n):
        ids = sorted(acc[n])
        preds = [math.exp(stats.mean(math.log(r["pred"]) for r in acc[n][i])) for i in ids]
        ts = [tasks[i] for i in ids]
        hit, err = _point_metrics(preds, ts)
        # per task, averaged over repeats, then bootstrap over tasks
        hit_rep = [stats.mean(float(swebench.bucket_of(r["pred"]) == swebench.BUCKET_INDEX[tasks[i]["bucket"]])
                              for r in acc[n][i]) for i in ids]
        err_rep = [stats.mean(abs(math.log(r["pred"]) - math.log(
            swebench.REPRESENTATIVE[swebench.BUCKET_INDEX[tasks[i]["bucket"]]])) for r in acc[n][i]) for i in ids]
        out = {"n_labels": n, "bucket_acc": stats.mean(hit_rep), "bucket_acc_ci": stats.bootstrap_ci(hit_rep, seed=n),
               "log_mae": stats.mean(err_rep), "log_mae_ci": stats.bootstrap_ci(err_rep, seed=n + 1)}
        for key in ("80", "80m", "95", "95m"):
            ins = [stats.mean(float(r[key][0]) for r in acc[n][i]) for i in ids]
            ov = [stats.mean(float(r[key][1]) for r in acc[n][i]) for i in ids]
            ex = [stats.mean(r[key][2] for r in acc[n][i]) for i in ids]
            wid = sorted(r[key][3] for i in ids for r in acc[n][i])
            out["cov" + key] = {"inside": stats.mean(ins), "overlap": stats.mean(ov), "expected": stats.mean(ex),
                                "expected_ci": stats.bootstrap_ci(ex, seed=7), "median_width_x": stats.quantile(wid, 0.5)}
        return out, preds, ids

    calib = {}
    preds50 = None
    for n in sizes:
        calib[n], preds, ids = summarise(n)
        if n == 50:
            preds50 = dict(zip(ids, preds))
        if n == 100:
            preds100 = dict(zip(ids, preds))
    flat_hit, flat_err = _point_metrics([15.0] * len(tasks), tasks)
    raw_hit, raw_err = _point_metrics(raw, tasks)
    base = {
        "flat": {"bucket_acc": stats.mean(map(float, flat_hit)), "bucket_acc_ci": stats.bootstrap_ci(list(map(float, flat_hit))),
                 "log_mae": stats.mean(flat_err), "log_mae_ci": stats.bootstrap_ci(flat_err)},
        "raw": {"bucket_acc": stats.mean(map(float, raw_hit)), "bucket_acc_ci": stats.bootstrap_ci(list(map(float, raw_hit))),
                "log_mae": stats.mean(raw_err), "log_mae_ci": stats.bootstrap_ci(raw_err)},
    }
    # paired difference calibrated(50) - raw, bootstrap over tasks
    ids = sorted(preds50)
    _, cal_err = _point_metrics([preds50[i] for i in ids], [tasks[i] for i in ids])
    diff = [c - raw_err[i] for c, i in zip(cal_err, ids)]
    slope_cal = censored.fit([censored.Label(preds50[i], "all", *swebench.BUCKETS[swebench.BUCKET_INDEX[tasks[i]["bucket"]]][1:])
                              for i in ids], tau=0.03).b

    # per-task view for the UI (n=100 calibrated, one full-data conformal for intervals)
    full_conf = conformal.calibrate(labels, fit_fn, seed=3)
    points, misses = [], []
    for i, t in enumerate(tasks):
        lo, med, hi = full_conf.interval(raw[i], t["repo"], 0.8)
        points.append({"id": t["id"], "b": swebench.BUCKET_INDEX[t["bucket"]], "raw": raw[i],
                       "cal": round(preds100[i], 1)})
        tb = swebench.BUCKET_INDEX[t["bucket"]]
        pb = swebench.bucket_of(preds100[i])
        if abs(pb - tb) >= 1:
            misses.append({"id": t["id"], "repo": t["repo"], "title": t["title"], "truth": swebench.SHORT[tb],
                           "raw": raw[i], "cal": round(preds100[i], 1), "gap": abs(pb - tb), "lines": t["added"] + t["removed"]})
    misses.sort(key=lambda m: (-m["gap"], -abs(math.log(m["cal"]) - math.log(swebench.REPRESENTATIVE[swebench.SHORT.index(m["truth"])]))))
    example = None
    best = -1.0
    for i, t in enumerate(tasks):  # the clearest correction: raw in the wrong bucket, calibrated in the right one
        tb = swebench.BUCKET_INDEX[t["bucket"]]
        if src[i] != "judge" or tb not in (0, 2) or swebench.bucket_of(raw[i]) == tb or swebench.bucket_of(preds100[i]) != tb:
            continue
        lo, med, hi = full_conf.interval(raw[i], t["repo"], 0.8)
        score = abs(math.log(raw[i]) - math.log(preds100[i])) + (0.5 if tb == 2 else 0.0)
        if score > best:
            best = score
            example = {"id": t["id"], "repo": t["repo"], "title": t["title"], "truth": swebench.SHORT[tb],
                       "raw": raw[i], "cal": round(preds100[i], 1), "lo80": round(lo, 1), "hi80": round(hi, 1),
                       "files": t["files"], "lines": t["added"] + t["removed"]}
    return {
        "n_tasks": len(tasks), "judge_source": {"judge": src.count("judge"), "fallback": src.count("fallback")},
        "judge_model": "Claude Sonnet (claude CLI, cached)", "by_bucket": by_bucket,
        "compression_slope": compression, "slope_raw": slope_raw, "slope_cal": slope_cal,
        "baselines": base, "calibrated": [calib[n] for n in sizes],
        "mae_diff_50_vs_raw": stats.mean(diff), "mae_diff_50_vs_raw_ci": stats.bootstrap_ci(diff),
        "repeats": repeats, "points": points, "misses": misses[:8], "n_misses_100": len(misses), "example": example,
        "fitted_all": {"sigma": full_conf.fit.sigma, "tau": full_conf.fit.tau, "b": full_conf.fit.b, "c": full_conf.fit.c},
    }


# ---- 2-4. synthetic enterprise --------------------------------------------------------------------------------------

def _org_setup(org):
    cx = {c["name"]: stats.mean(math.log(r) for r in c["raw"]) for c in org["classes"]}
    return cx, stats.mean(cx.values()), [c["name"] for c in org["classes"]]


def _label(c, i):
    return censored.Label(c["raw"][i], c["name"], *synth.bucket(c["true"][i]))


def _random_labels(org, n, rng):
    allt = [(p, i) for p, c in enumerate(org["classes"]) for i in range(len(c["raw"]))]
    return rng.sample(allt, n)


def roi_coverage(quick):
    seeds = 20 if quick else 200
    n_labels = 50
    hit = naive = 0
    rel = {"flat": [], "raw": [], "cal": []}
    widths = []
    for seed in range(seeds):
        org = synth.make_org(10_000 + seed)
        cx, x0, names = _org_setup(org)
        picks = _random_labels(org, n_labels, random.Random(seed))
        f = censored.fit([_label(org["classes"][p], i) for p, i in picks], names, class_x=cx, x0=x0)
        p = roi.propagate(f, org, draws=300 if quick else 1000, seed=seed)["Total"]["roi"]
        q = roi.independent(f, org)["Total"]["roi"]
        truth = synth.true_totals(org)["Total"]["roi"]
        hit += p["p10"] <= truth <= p["p90"]
        naive += q["p10"] <= truth <= q["p90"]
        rel["cal"].append(abs(p["p50"] / truth - 1))
        rel["raw"].append(abs(synth.raw_totals(org)["Total"]["roi"] / truth - 1))
        rel["flat"].append(abs(synth.flat_totals(org)["Total"]["roi"] / truth - 1))
        widths.append((p["p90"] - p["p10"]) / p["p50"])
    return {"orgs": seeds, "labels": n_labels,
            "coverage": hit / seeds, "coverage_ci": stats.wilson(hit, seeds),
            "naive_coverage": naive / seeds, "naive_coverage_ci": stats.wilson(naive, seeds),
            "median_rel_width": stats.quantile(widths, 0.5),
            "abs_err": {k: {"median": stats.quantile(v, 0.5), "ci": stats.bootstrap_ci(v, stat=lambda xs: stats.quantile(xs, 0.5))}
                        for k, v in rel.items()}}


def labelling_curve(quick):
    seeds = 6 if quick else 60
    start, step, stop = 10, 10, 150 if not quick else 90
    curves = {"active": [], "random": []}
    needed = {"active": [], "random": []}
    for seed in range(seeds):
        org = synth.make_org(20_000 + seed)
        cx, x0, names = _org_setup(org)
        members = None
        init = _random_labels(org, start, random.Random(seed))
        for strat in ("active", "random"):
            rng = random.Random(seed * 7 + (1 if strat == "random" else 2))
            chosen = list(init)
            taken = set(chosen)
            f = censored.fit([_label(org["classes"][p], i) for p, i in chosen], names, class_x=cx, x0=x0)
            if members is None:
                members = roi.bin_members(org, f)
            sd0, centre = roi.delta_roi_sd(f, org)
            w0 = 2 * roi.Z80 * sd0
            curve = [(start, 1.0)]
            n_half = None
            while len(chosen) < stop:
                if strat == "random":
                    pool = [(p, i) for p, c in enumerate(org["classes"]) for i in range(len(c["raw"])) if (p, i) not in taken]
                    new = rng.sample(pool, step)
                else:
                    room = {}
                    for p, bins in enumerate(members):
                        for j, idx in enumerate(bins):
                            room[(p, j)] = sum(1 for i in idx if (p, i) not in taken)
                    new = []
                    for p, j, _ in active.select(f, org, step, synth.LOG_CUTS, room):
                        left = [i for i in members[p][j] if (p, i) not in taken and (p, i) not in new]
                        new.append((p, rng.choice(left)))
                for pi in new:
                    taken.add(pi)
                chosen += new
                f = censored.fit([_label(org["classes"][p], i) for p, i in chosen], names, class_x=cx, x0=x0)
                sd, _ = roi.delta_roi_sd(f, org)
                rel = 2 * roi.Z80 * sd / w0
                curve.append((len(chosen), rel))
                if n_half is None and rel <= 0.5:
                    n_half = len(chosen)
            curves[strat].append(curve)
            needed[strat].append(n_half if n_half is not None else stop + step)
    xs = [n for n, _ in curves["active"][0]]

    def band(strat):
        out = []
        for k, n in enumerate(xs):
            v = [c[k][1] for c in curves[strat]]
            out.append({"n": n, "p25": stats.quantile(v, 0.25), "p50": stats.quantile(v, 0.5), "p75": stats.quantile(v, 0.75)})
        return out

    pairs = list(zip(needed["active"], needed["random"]))
    saving = [1 - a / r for a, r in pairs]
    ratio_of_means = lambda ps: 1 - stats.mean(a for a, _ in ps) / stats.mean(r for _, r in ps)
    return {"seeds": seeds, "start": start, "step": step, "stop": stop,
            "active": band("active"), "random": band("random"),
            "labels_to_halve": {k: {"median": stats.quantile(v, 0.5), "mean": stats.mean(v)} for k, v in needed.items()},
            "censored_at": stop + step,
            "saving_mean": stats.mean(saving), "saving_mean_ci": stats.bootstrap_ci(saving),
            "saving_of_means": ratio_of_means(pairs), "saving_ci": stats.bootstrap_ci(pairs, stat=ratio_of_means),
            "needed": needed}


def worked_org(quick):
    org = synth.make_org(42)
    cx, x0, names = _org_setup(org)
    rng = random.Random(42)
    truth = synth.true_totals(org)
    out = {"interactions": sum(len(c["raw"]) for c in org["classes"]), "classes": len(org["classes"]),
           "rates": org["rates"], "spend": org["spend"], "true": truth, "raw": synth.raw_totals(org),
           "flat": synth.flat_totals(org), "by_labels": []}
    picks = _random_labels(org, 100, rng)
    for n in (25, 50, 100):
        f = censored.fit([_label(org["classes"][p], i) for p, i in picks[:n]], names, class_x=cx, x0=x0)
        out["by_labels"].append({"n": n, "corr": roi.propagate(f, org, draws=500 if quick else 2000, seed=n),
                                 "naive": roi.independent(f, org)})
        if n == 50:
            f50 = f
    # AEI public prior check (50 labels)
    cm = roi.class_means(f50, org, draws=200 if quick else 800)
    aei_rows = []
    for c, q in zip(org["classes"], cm):
        a = c["aei"]
        outside = q["p90"] < a["lo"] or q["p10"] > a["hi"]
        aei_rows.append({"task": c["name"], "team": c["team"], "n": len(c["raw"]), "labels": f50.labels_per_class[c["name"]],
                         "aei": a, "cal": q, "raw_mean": stats.mean(c["raw"]),
                         "true_mean": stats.mean(c["true"]), "flag": outside,
                         "truth_outside": stats.mean(c["true"]) < a["lo"] or stats.mean(c["true"]) > a["hi"]})
    # next tasks to time (after the 50 labels)
    members = roi.bin_members(org, f50)
    taken = set(picks[:50])
    room = {(p, j): sum(1 for i in idx if (p, i) not in taken) for p, bins in enumerate(members) for j, idx in enumerate(bins)}
    nxt = {}
    for p, j, share in active.select(f50, org, 10, synth.LOG_CUTS, room):
        c = org["classes"][p]
        raws = [c["raw"][i] for i in members[p][j]]
        row = nxt.setdefault(c["name"], {"task": c["name"], "team": c["team"], "picks": 0, "share": 0.0,
                                         "raw_lo": min(raws), "raw_hi": max(raws),
                                         "labels_so_far": f50.labels_per_class[c["name"]], "volume": len(c["raw"])})
        row["picks"] += 1
        row["share"] += share
        row["raw_lo"] = min(row["raw_lo"], min(raws))
        row["raw_hi"] = max(row["raw_hi"], max(raws))
    nxt = sorted(nxt.values(), key=lambda r: -r["share"])
    # what timing those 10 would do to the interval, and what 10 random ones would do (expected, from the model)
    sd_before, _ = roi.delta_roi_sd(f50, org)
    out.update({"aei": aei_rows, "next": nxt, "next_total_share": sum(r["share"] for r in nxt), "fit50": {"b": f50.b, "c": f50.c, "sigma": f50.sigma, "tau": f50.tau},
                "sd_before": sd_before})
    return out


def main():
    quick = "--quick" in sys.argv
    if "--only-labelling" in sys.argv:  # refresh one part of an existing full run
        path = os.path.join(ROOT, "results", "report.json")
        res = json.load(open(path))
        res["labelling"] = labelling_curve(False)
        json.dump(res, open(path, "w"), indent=1, default=float)
        lb = res["labelling"]
        print(lb["labels_to_halve"], lb["saving_of_means"], lb["saving_ci"])
        return
    t0 = time.time()
    res = {"quick": quick}
    print("SWE-bench Verified ...", flush=True); res["swebench"] = swebench_eval(quick)
    print("ROI coverage ...", flush=True); res["coverage"] = roi_coverage(quick)
    print("labelling curve ...", flush=True); res["labelling"] = labelling_curve(quick)
    print("worked org ...", flush=True); res["org"] = worked_org(quick)
    res["seconds"] = round(time.time() - t0, 1)
    sw, cv, lb = res["swebench"], res["coverage"], res["labelling"]
    c50 = sw["calibrated"][1]
    metrics = {
        "swebench_bucket_acc": {"flat_15min": sw["baselines"]["flat"]["bucket_acc"], "raw_judge": sw["baselines"]["raw"]["bucket_acc"],
                                "calibrated_50": c50["bucket_acc"], "calibrated_50_ci": c50["bucket_acc_ci"]},
        "swebench_log_mae": {"flat_15min": sw["baselines"]["flat"]["log_mae"], "raw_judge": sw["baselines"]["raw"]["log_mae"],
                             "calibrated_50": c50["log_mae"], "calibrated_50_ci": c50["log_mae_ci"]},
        "swebench_calibration_slope": {"raw": sw["slope_raw"], "calibrated_50": sw["slope_cal"]},
        "swebench_cov80_50": c50["cov80"], "roi_coverage_80": cv["coverage"], "roi_coverage_80_ci": cv["coverage_ci"],
        "roi_naive_coverage_80": cv["naive_coverage"], "labels_to_halve": lb["labels_to_halve"],
        "labelling_saving": lb["saving_of_means"], "labelling_saving_ci": lb["saving_ci"], "seconds": res["seconds"],
    }
    out_dir = os.path.join(ROOT, "results", "quick" if quick else "")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "report.json"), "w") as f:
        json.dump(res, f, indent=1, default=float)
    with open(os.path.join(out_dir, "metrics.json"), "w") as f:
        json.dump(metrics, f, indent=1)
    print(json.dumps(metrics, indent=1))


if __name__ == "__main__":
    main()
