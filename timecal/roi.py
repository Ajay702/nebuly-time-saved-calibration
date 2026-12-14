"""From calibrated per-task times to an ROI range per team.

Value = hours x hourly cost - AI spend; ROI = value / spend (Nebuly's published formula).

Two ways to put error bars on that total:
  * correlated (the right one): draw the calibration parameters (a, b, c and every class offset u_c) from their
    Laplace posterior, recompute every task's expected time under that draw, add the within-task noise. An error in
    b, c or u_c moves every task in the class together, so it does not shrink as the task count grows.
  * independent (the naive one): treat every task's error as its own coin flip and add variances. With 20,000 tasks
    the interval collapses to almost nothing, which is the overconfidence this module exists to avoid.

Tasks are grouped into bins of log raw estimate per class so a 2,000-draw Monte Carlo over 20,000 tasks stays fast.
"""
import math
import random

from . import stats
from .censored import OFF

BINS = 24
Z80 = 1.2815516


def _bin_keys(xs):
    lo, hi = min(xs), max(xs)
    w = (hi - lo) / BINS or 1.0
    return [min(int((x - lo) / w), BINS - 1) for x in xs]


def bin_members(org, fit):
    """Per class: list of interaction-index lists, one per non-empty bin, in the same order as bin_classes."""
    out = []
    for c in org["classes"]:
        keys = _bin_keys([math.log(r) - fit.x0 for r in c["raw"]])
        groups = {}
        for i, k in enumerate(keys):
            groups.setdefault(k, []).append(i)
        out.append([groups[k] for k in sorted(groups)])
    return out


def bin_classes(org, fit):
    """Per class: (xbar_centred, [(count, mean x_centred), ...]) with x centred at fit.x0, bins in key order."""
    out = []
    for c in org["classes"]:
        xs = [math.log(r) - fit.x0 for r in c["raw"]]
        xb = fit.class_x.get(c["name"], fit.x0 + sum(xs) / len(xs)) - fit.x0
        bins = {}
        for x, k in zip(xs, _bin_keys(xs)):
            n, s = bins.get(k, (0, 0.0))
            bins[k] = (n + 1, s + x)
        out.append((xb, [(bins[k][0], bins[k][1] / bins[k][0]) for k in sorted(bins)]))
    return out


def _class_mu0(th, ci, xb, u=None):
    """mu at x = xbar for a class: a + c * xbar + u."""
    if u is None:
        u = th[OFF + ci] if ci is not None else 0.0
    return th[0] + th[2] * xb + u


def _summ(xs):
    return {"p10": stats.quantile(xs, 0.1), "p50": stats.quantile(xs, 0.5), "p90": stats.quantile(xs, 0.9)}


def propagate(fit, org, draws=2000, seed=0):
    """Correlated-error Monte Carlo. Returns {team | 'Total': {'hours'|'value'|'roi': {p10, p50, p90}}}."""
    rng = random.Random(seed)
    binned = bin_classes(org, fit)
    L = stats.cholesky([row[:] for row in fit.cov])
    d = len(fit.theta)
    idx = [fit.index.get(c["name"]) for c in org["classes"]]
    teams = sorted(org["rates"])
    samples = {t: {"hours": [], "value": [], "roi": []} for t in teams + ["Total"]}
    spend_total = sum(org["spend"].values())
    s2 = fit.sigma ** 2
    for _ in range(draws):
        zs = [rng.gauss(0, 1) for _ in range(d)]
        th = [m + sum(L[i][k] * zs[k] for k in range(i + 1)) for i, m in enumerate(fit.theta)]
        minutes = {t: 0.0 for t in teams}
        for c, ci, (xb, bins) in zip(org["classes"], idx, binned):
            u = None if ci is not None else rng.gauss(0, fit.tau)  # class outside the fit: draw from population
            m0 = _class_mu0(th, ci, xb, u)
            mean = var = 0.0
            for n, x in bins:
                mu = m0 + th[1] * (x - xb)
                mean += n * math.exp(mu + 0.5 * s2)
                var += n * (math.exp(s2) - 1) * math.exp(2 * mu + s2)
            minutes[c["team"]] += mean + math.sqrt(var) * rng.gauss(0, 1)   # within-task noise (CLT)
        tot_h = tot_v = 0.0
        for t in teams:
            h = minutes[t] / 60.0
            v = h * org["rates"][t] - org["spend"][t]
            samples[t]["hours"].append(h); samples[t]["value"].append(v); samples[t]["roi"].append(v / org["spend"][t])
            tot_h += h; tot_v += v
        samples["Total"]["hours"].append(tot_h); samples["Total"]["value"].append(tot_v)
        samples["Total"]["roi"].append(tot_v / spend_total)
    return {t: {k: _summ(v) for k, v in s.items()} for t, s in samples.items()}


def independent(fit, org, z=Z80):
    """Naive interval: every task's error independent, normal approximation to the sum. Same keys as propagate()."""
    binned = bin_classes(org, fit)
    s2 = fit.sigma ** 2
    teams = sorted(org["rates"])
    mean = {t: 0.0 for t in teams}
    var = {t: 0.0 for t in teams}
    for c, (xb, bins) in zip(org["classes"], binned):
        for n, x in bins:
            raw = math.exp(x + fit.x0)
            m = fit.mu(raw, c["name"])
            v = fit.mu_var(raw, c["name"]) + s2
            mean[c["team"]] += n * math.exp(m + v / 2)
            var[c["team"]] += n * (math.exp(v) - 1) * math.exp(2 * m + v)
    out = {}
    for t in teams:
        m, sd = mean[t] / 60, math.sqrt(var[t]) / 60
        r, s = org["rates"][t], org["spend"][t]
        h = {"p10": m - z * sd, "p50": m, "p90": m + z * sd}
        val = {k: v * r - s for k, v in h.items()}
        out[t] = {"hours": h, "value": val, "roi": {k: v / s for k, v in val.items()}}
    spend = sum(org["spend"].values())
    hm, hsd = sum(mean.values()) / 60, math.sqrt(sum(var.values())) / 60
    vm = sum(mean[t] / 60 * org["rates"][t] for t in teams) - spend
    vsd = math.sqrt(sum(var[t] * org["rates"][t] ** 2 for t in teams)) / 60
    val = {"p10": vm - z * vsd, "p50": vm, "p90": vm + z * vsd}
    out["Total"] = {"hours": {"p10": hm - z * hsd, "p50": hm, "p90": hm + z * hsd}, "value": val,
                    "roi": {k: v / spend for k, v in val.items()}}
    return out


def value_gradient(fit, org, binned=None):
    """d(total value)/d(theta) at the fitted parameters, and the value itself."""
    binned = binned or bin_classes(org, fit)
    th = fit.theta
    s2 = fit.sigma ** 2
    g = [0.0] * len(th)
    total = 0.0
    for c, (xb, bins) in zip(org["classes"], binned):
        ci = fit.index.get(c["name"])
        rate = org["rates"][c["team"]] / 60.0
        m0 = _class_mu0(th, ci, xb)
        m = mb = 0.0
        for n, x in bins:
            e = n * math.exp(m0 + th[1] * (x - xb) + 0.5 * s2)
            m += e
            mb += e * (x - xb)
        total += rate * m
        g[0] += rate * m
        g[1] += rate * mb
        g[2] += rate * m * xb
        if ci is not None:
            g[OFF + ci] += rate * m
    return g, total - sum(org["spend"].values())


def delta_roi_sd(fit, org, binned=None, cov=None):
    """Delta-method sd of total ROI and its centre (fast stand-in for the Monte Carlo inside the labelling loop)."""
    cov = cov or fit.cov
    g, value = value_gradient(fit, org, binned)
    nz = [i for i, v in enumerate(g) if v]
    var = sum(g[i] * g[j] * cov[i][j] for i in nz for j in nz)
    spend = sum(org["spend"].values())
    return math.sqrt(max(var, 0.0)) / spend, value / spend


def class_means(fit, org, draws=800, seed=1):
    """Average calibrated minutes per task in each class: {p10, p50, p90} over posterior draws (correlated)."""
    rng = random.Random(seed)
    binned = bin_classes(org, fit)
    L = stats.cholesky([row[:] for row in fit.cov])
    d = len(fit.theta)
    s2 = fit.sigma ** 2
    per = [[] for _ in org["classes"]]
    for _ in range(draws):
        zs = [rng.gauss(0, 1) for _ in range(d)]
        th = [m + sum(L[i][k] * zs[k] for k in range(i + 1)) for i, m in enumerate(fit.theta)]
        for pos, (c, (xb, bins)) in enumerate(zip(org["classes"], binned)):
            ci = fit.index.get(c["name"])
            m0 = _class_mu0(th, ci, xb, None if ci is not None else rng.gauss(0, fit.tau))
            tot = sum(n * math.exp(m0 + th[1] * (x - xb) + 0.5 * s2) for n, x in bins)
            per[pos].append(tot / len(c["raw"]))
    return [_summ(v) for v in per]
